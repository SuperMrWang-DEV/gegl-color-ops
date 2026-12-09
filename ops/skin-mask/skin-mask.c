/* ===========================================================================
 * SuperMrWang · GEGL 算子 / GEGL Operation
 * ---------------------------------------------------------------------------
 * id         lb:skin-mask
 * menu       Skin Mask (R−G)
 * purpose    通道差做皮肤蒙版：皮肤的 R 永远高于 G，差多少跟「红得透不透」有关，
 *            跟明暗几乎无关——所以 R−G 在脸上是一整片连续的高值，连鼻影、下巴
 *            底下的暗部都在里面。按颜色选（色彩范围、按色相选）在暗部会漏掉，
 *            因为暗部像素的色相和彩度都被压扁了；R−G 不会。
 *            Skin has more red than green, and the gap follows how translucent
 *            the skin is rather than how bright it is. So R−G reads as one
 *            continuous high field across a face, including the shadow under the
 *            nose and the jaw. Colour-range selection leaks there, because a
 *            shadow's hue and chroma are both squashed; R−G does not care.
 * algorithm  主信号 d = R − G（编码值），m = clamp(d / sensitivity, 0, 1)。
 *            再加一道 Lab 色相窗，排掉同样 R>G 但不在皮肤色相上的东西
 *            （橙色水果、偏品红的布料）：
 *              hue = atan2(b, a)，w_hue = clamp(1 − (Δhue/hue_width)², 0, 1)
 *            低彩度处色相角是噪声（灰区的 a、b 都在 0 附近乱跳），所以色相窗
 *            按彩度淡入：
 *              w = 1 − smoothstep(2, 10, chroma)·(1 − w_hue)
 *            mask = m·w，最后按 softness 做盒式模糊，边缘才不会有台阶。
 *            The signal is d = R − G scaled by sensitivity, gated by a Lab hue
 *            window so that things which are also red-dominant but not skin
 *            (orange fruit, magenta fabric) fall out. The hue gate fades in with
 *            chroma, because in a grey area the hue angle is pure noise. The
 *            result is box-blurred by softness so the edge has no stair-steps.
 * note       红衣服和皮肤在 Lab 里是邻居（纯红 hue ≈ 40°，皮肤 ≈ 50°），色相窗
 *            分不开它们。这个算子不打算假装能分：它是给「已经大致圈好人」的
 *            场合做精细蒙版的，不是自动抠人。要分开就叠一个手画选区。
 *            Red cloth and skin are neighbours in Lab (pure red sits near hue
 *            40°, skin near 50°), and no hue window separates them. This
 *            operator does not pretend to: it refines a mask where the subject
 *            is already roughly isolated, it does not find people on its own.
 * type       GeglOperationAreaFilter（柔化要邻域，按 128 行一条带算）
 * reference  R−G 通道差做肤色蒙版是修图圈的常识配方，常见于「计算」命令
 *            （Image → Calculations, R 减 G）。
 *            The R−G channel difference as a skin mask is retouching folklore,
 *            usually done with Image → Calculations.
 * license    GPL-3.0-or-later，见工程根目录 LICENSE
 *            GPL-3.0-or-later, see LICENSE at the project root
 * ======================================================================== */

#include "config.h"
#include <glib/gi18n-lib.h>
#include <math.h>
#include <string.h>

#define BAND_ROWS 128

#ifdef GEGL_PROPERTIES

property_double (sensitivity, _("Sensitivity"), 0.18)
    description (_("How big a red-minus-green gap counts as full skin, in "
                   "encoded units where 1.0 is 255. Pale skin sits around "
                   "0.10–0.15, tanned or flushed skin at 0.25 and up. Lower it "
                   "to pull more of the face in, raise it to keep only the "
                   "strongest skin."))
    value_range (0.02, 0.60)
    ui_range (0.04, 0.40)
    ui_gamma (1.6)

property_double (hue_center, _("Hue centre"), 48.0)
    description (_("Centre of the Lab hue window, in degrees. Skin sits around "
                   "45–55°; the window is there to drop orange fruit and magenta "
                   "fabric, which are also red-dominant."))
    value_range (0.0, 120.0)
    ui_meta ("unit", "degree")

property_double (hue_width, _("Hue width"), 30.0)
    description (_("Half-width of the hue window, in degrees. 0 disables the "
                   "hue gate entirely and leaves a plain R−G mask; wider keeps "
                   "more skin tones but lets more non-skin through."))
    value_range (0.0, 90.0)
    ui_meta ("unit", "degree")

property_double (softness, _("Softness"), 2.0)
    description (_("Box blur radius applied to the finished mask, in pixels. A "
                   "hard mask shows stair-steps when it is used for a local "
                   "correction; 1–4 px is enough at normal viewing size."))
    value_range (0.0, 40.0)
    ui_gamma (2.0)

property_boolean (invert, _("Invert"), FALSE)
    description (_("Output the complement: everything that is not skin. Handy "
                   "for protecting the skin while grading everything else."))

#else

#define GEGL_OP_AREA_FILTER
#define GEGL_OP_NAME     lb_skin_mask
#define GEGL_OP_C_SOURCE skin-mask.c
#include "gegl-op.h"

/* 蒙版在 Lab 里算色相，所以每次调用要转一遍；fish 缓存在 prepare 里建。
 * 源格式必须带 alpha：babl_process 按 fish 的源格式决定步长，写 R'G'B'
 * （3 通道）却喂 RGBA 缓冲，它会把每 3 个 float 当一个像素，整幅错位。
 * The mask needs a Lab hue, so each call converts; the fish is cached. The
 * source format must carry alpha: babl_process steps by the fish's source
 * format, so a 3-channel R'G'B' reading an RGBA buffer walks off by one float
 * per pixel and the whole image is misaligned. */
static const Babl *fish_rgb2lab = NULL;

static void
ensure_fish (void)
{
  if (!fish_rgb2lab)
    fish_rgb2lab = babl_fish (babl_format ("R'G'B'A float"),
                              babl_format ("CIE Lab alpha float"));
}

static void
box_h (const gfloat *src, gfloat *dst, gint pw, gint ph, gint r)
{
  gint y, x;
  gfloat inv = 1.0f / (gfloat) (2 * r + 1);

  for (y = 0; y < ph; y++)
    {
      const gfloat *s = src + (gsize) y * pw;
      gfloat       *d = dst + (gsize) y * pw;
      gdouble       sum = 0.0;

      for (x = -r; x <= r; x++)
        sum += s[CLAMP (x, 0, pw - 1)];

      for (x = 0; x < pw; x++)
        {
          d[x] = (gfloat) (sum * inv);
          sum += s[MIN (x + r + 1, pw - 1)] - s[MAX (x - r, 0)];
        }
    }
}

static void
box_v (const gfloat *src, gfloat *dst, gint pw, gint ph, gint r)
{
  gint x, y;
  gfloat inv = 1.0f / (gfloat) (2 * r + 1);

  for (x = 0; x < pw; x++)
    {
      gdouble sum = 0.0;

      for (y = -r; y <= r; y++)
        sum += src[(gsize) CLAMP (y, 0, ph - 1) * pw + x];

      for (y = 0; y < ph; y++)
        {
          dst[(gsize) y * pw + x] = (gfloat) (sum * inv);
          sum += src[(gsize) MIN (y + r + 1, ph - 1) * pw + x]
               - src[(gsize) MAX (y - r, 0) * pw + x];
        }
    }
}

static void
prepare (GeglOperation *operation)
{
  GeglProperties          *o  = GEGL_PROPERTIES (operation);
  GeglOperationAreaFilter *af = GEGL_OPERATION_AREA_FILTER (operation);
  gint                     pad = (gint) ceil (MAX (o->softness, 0.0)) + 1;

  ensure_fish ();

  af->left = af->right = af->top = af->bottom = pad;

  gegl_operation_set_format (operation, "input", babl_format ("R'G'B'A float"));
  gegl_operation_set_format (operation, "output", babl_format ("R'G'B'A float"));
}

static GeglRectangle
get_bounding_box (GeglOperation *operation)
{
  GeglRectangle *in = gegl_operation_source_get_bounding_box (operation, "input");

  if (in)
    return *in;
  return *GEGL_RECTANGLE (0, 0, 0, 0);
}

static gboolean
process (GeglOperation       *operation,
         GeglBuffer          *input,
         GeglBuffer          *output,
         const GeglRectangle *result,
         gint                 level)
{
  GeglProperties *o = GEGL_PROPERTIES (operation);
  const Babl     *fmt = babl_format ("R'G'B'A float");
  gfloat          sens = (gfloat) CLAMP (o->sensitivity, 0.02, 0.60);
  gfloat          hcen = (gfloat) CLAMP (o->hue_center, 0.0, 120.0);
  gfloat          hwid = (gfloat) CLAMP (o->hue_width, 0.0, 90.0);
  gint            sr   = (gint) lround (MAX (o->softness, 0.0));
  gint            pad  = sr + 1;
  const GeglRectangle *src_bb;
  GeglRectangle   bb;
  gint            yb;

  src_bb = gegl_operation_source_get_bounding_box (operation, "input");
  bb = src_bb ? *src_bb : *gegl_buffer_get_extent (input);

  for (yb = result->y; yb < result->y + result->height; yb += BAND_ROWS)
    {
      gint          bh = MIN (BAND_ROWS, result->y + result->height - yb);
      gint          w = result->width;
      gint          py0 = MAX (bb.y, yb - pad);
      gint          py1 = MIN (bb.y + bb.height, yb + bh + pad);
      gint          px0 = MAX (bb.x, result->x - pad);
      gint          px1 = MIN (bb.x + bb.width, result->x + result->width + pad);
      gint          ph = py1 - py0, pw = px1 - px0;
      gint          ox = result->x - px0, oy = yb - py0;
      GeglRectangle prect = { px0, py0, pw, ph };
      GeglRectangle outr  = { result->x, yb, w, bh };
      gfloat       *in, *lab, *m, *tmp;
      gint          y, x;

      if (pw <= 0 || ph <= 0)
        continue;

      in  = g_new (gfloat, (gsize) pw * ph * 4);
      lab = g_new (gfloat, (gsize) pw * ph * 4);
      m   = g_new (gfloat, (gsize) pw * ph);
      tmp = g_new (gfloat, (gsize) pw * ph);

      gegl_buffer_get (input, &prect, 1.0, fmt, in,
                       GEGL_AUTO_ROWSTRIDE, GEGL_ABYSS_NONE);
      babl_process (fish_rgb2lab, in, lab, (gint) ((gsize) pw * ph));

      for (y = 0; y < ph; y++)
        {
          for (x = 0; x < pw; x++)
            {
              gsize   i = (gsize) y * pw + x;
              gfloat *l = lab + i * 4;
              gfloat  a = l[1], b = l[2];
              gfloat  chroma = sqrtf (a * a + b * b);
              gfloat  wgt = 1.0f;
              gfloat  d;

              /* 色相窗：只在有彩度的地方生效，灰区的角度是噪声 */
              if (hwid > 0.5f && chroma > 1.0f)
                {
                  gfloat hue = (gfloat) (atan2 (b, a) * 57.29577951308232);
                  gfloat dh  = hue - hcen;
                  gfloat t, wh;

                  while (dh > 180.0f)  dh -= 360.0f;
                  while (dh < -180.0f) dh += 360.0f;

                  t  = dh / hwid;
                  wh = CLAMP (1.0f - t * t, 0.0f, 1.0f);

                  /* 彩度淡入：2 以下完全不管色相，10 以上完全按色相 */
                  if (chroma < 10.0f)
                    {
                      gfloat f = CLAMP ((chroma - 2.0f) / 8.0f, 0.0f, 1.0f);

                      f = f * f * (3.0f - 2.0f * f);   /* smoothstep */
                      wh = 1.0f - f * (1.0f - wh);
                    }
                  wgt = wh;
                }

              /* 主信号：R − G */
              d = in[i * 4] - in[i * 4 + 1];
              m[i] = CLAMP (d / sens, 0.0f, 1.0f) * wgt;
            }
        }

      if (sr > 0)
        {
          box_h (m, tmp, pw, ph, sr);
          box_v (tmp, m, pw, ph, sr);
        }

      /* 一次性写回：逐像素 buffer_set 会把整条带拆成 w×bh 次调用。 */
      {
        gfloat *res = g_new (gfloat, (gsize) w * bh * 4);

        for (y = 0; y < bh; y++)
          {
            for (x = 0; x < w; x++)
              {
                gsize   si = (gsize) (oy + y) * pw + (ox + x);
                gsize   di = (gsize) y * w + x;
                gfloat  v  = m[si];

                if (o->invert)
                  v = 1.0f - v;

                res[di * 4 + 0] = v;
                res[di * 4 + 1] = v;
                res[di * 4 + 2] = v;
                res[di * 4 + 3] = in[si * 4 + 3];
              }
          }

        gegl_buffer_set (output, &outr, 0, fmt, res, GEGL_AUTO_ROWSTRIDE);
        g_free (res);
      }

      g_free (in);
      g_free (lab);
      g_free (m);
      g_free (tmp);
    }

  return TRUE;
}

static void
gegl_op_class_init (GeglOpClass *klass)
{
  GeglOperationClass       *oclass = GEGL_OPERATION_CLASS (klass);
  GeglOperationFilterClass *fclass = GEGL_OPERATION_FILTER_CLASS (klass);

  oclass->prepare          = prepare;
  oclass->get_bounding_box = get_bounding_box;
  fclass->process          = process;

  gegl_operation_class_set_keys (oclass,
    "name",        "lb:skin-mask",
    "title",       _("Skin Mask (R−G)"),
    "description", _("A skin mask built from the red-minus-green gap, gated by a "
                     "Lab hue window and softened: one continuous field across a "
                     "face, including the shadows that a colour-range selection "
                     "would leak."),
    "categories",  "generic",
    "gimp:menu-path",  "<Image>/SuperMrWang/Mask",
    "gimp:menu-label", _("Skin Mask (R−G)"),
    NULL);
}

#endif
