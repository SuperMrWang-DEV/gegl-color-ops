/* ===========================================================================
 * SuperMrWang · GEGL 算子 / GEGL Operation
 * ---------------------------------------------------------------------------
 * id         lb:orton
 * menu       Orton Glow
 * purpose    奥顿效果：一张模糊的亮拷贝叠在原件上，高光溢出来，暗部抬起来，
 *            画面像蒙了一层雾光。1980 年代 Michael Orton 在暗房里把同一张
 *            幻灯片拍一张过曝、一张欠曝再叠起来；数字版就是把模糊副本用
 *            滤色叠上去。PS 里要自己复制图层、高斯模糊、改混合模式、调不透明度，
 *            GIMP 里连这个流程都没有名字。
 *            The Orton effect: a blurred bright copy laid over the original, so
 *            highlights bloom and shadows lift into a haze. Michael Orton did it
 *            in the darkroom in the 1980s by stacking an over- and an
 *            under-exposed slide; digitally it is a blurred copy screened over
 *            the original. In Photoshop that is duplicate / blur / change blend
 *            mode / tune opacity. This project already had a one-click recipe
 *            (plugin/tricks) that also caps the white point first; this operator
 *            is the same geometry as a live filter, with the cap exposed.
 * algorithm  设原值 a、模糊值 b（σ = radius，先乘 cap）、强度 k = strength/100，
 *            先按模式求混合值 m(a,b)，再线性插值 out = a + k·(m − a)。
 *              screen  m = a + b − ab      → out = a + k·b·(1−a)
 *              soft    W3C 柔光公式        → 抬得温和，保留对比
 *              multiply m = a·b            → 压暗的雾，做阴沉调子
 *            screen 的闭式很干净：输出等于「把 a 朝 1 推 k·b 那么多」，
 *            所以 k = 1、b = 1 时全白，k = 0 时逐位不变。
 *            cap 是压白点：模糊副本先乘这个系数再叠。cap = 100 时滤色会把
 *            整段暗部一起抬起来（这就是奥顿发灰的来源）；暗房版把那张模糊
 *            底片欠曝，相当于 60–80，高光照样溢出但暗部留在原地。
 *            With a the original, b the blurred copy (scaled by cap) and
 *            k = strength/100, the blend m(a,b) is computed per mode and then
 *            out = a + k·(m − a). For screen that collapses to
 *            out = a + k·b·(1−a): push a towards white by k·b. So k = 0 is a
 *            bit-exact pass-through. cap under-exposes the blurred copy before
 *            the blend — at 100 Screen lifts the whole shadow range (that is the
 *            milky look); the darkroom version used roughly 60–80, which blooms
 *            the highlights while the shadows stay put.
 * type       GeglOperationAreaFilter（要邻域，按 128 行一条带算）
 * reference  Michael Orton, darkroom sandwich print; the digital recipe is
 *            "duplicate → gaussian blur → screen" in every retouching book.
 * license    GPL-3.0-or-later，见工程根目录 LICENSE
 *            GPL-3.0-or-later, see LICENSE at the project root
 * ======================================================================== */

#include "config.h"
#include <glib/gi18n-lib.h>
#include <math.h>
#include <string.h>

#ifdef GEGL_PROPERTIES

enum_start (lb_orton_mode)
  enum_value (LB_ORTON_SCREEN, "screen",   "Screen (glow)")
  enum_value (LB_ORTON_SOFT,   "soft",     "Soft light (gentle)")
  enum_value (LB_ORTON_MULT,   "multiply", "Multiply (haze)")
enum_end (LbOrtonMode)

property_double (radius, _("Radius"), 24.0)
    description (_("Blur radius of the copy that gets laid over the original, "
                   "in pixels. The Orton look wants a big radius — roughly a "
                   "thirtieth of the short side, so 20–40 px on a 1000 px "
                   "image. Small radii read as a sharpening halo, not as glow."))
    value_range (0.5, 500.0)
    ui_range (1.0, 160.0)
    ui_gamma (1.6)

property_double (strength, _("Strength"), 55.0)
    description (_("How much of the blended copy ends up in the result, in "
                   "percent. 0 is a bit-exact pass-through, 100 is the full "
                   "blend, past 100 pushes it further for a poster-like wash."))
    value_range (0.0, 200.0)
    ui_range (0.0, 150.0)
    ui_meta ("unit", "percent")

property_enum (mode, _("Blend"), LbOrtonMode, lb_orton_mode, LB_ORTON_SCREEN)
    description (_("Screen lifts highlights and blooms them — the classic "
                   "look. Soft light keeps local contrast while still hazing "
                   "the shadows. Multiply darkens instead, which turns the same "
                   "recipe into a moody, dirty haze."))

property_double (cap, _("Highlight cap"), 100.0)
    description (_("Scale the blurred copy down before it is blended, in "
                   "percent of full. 100 is the raw recipe, and Screen then "
                   "lifts the whole shadow range — that is the milky look. The "
                   "darkroom version under-exposed the blurred frame, which is "
                   "roughly 60–80 here: the highlights still bloom but the "
                   "shadows stay where they were."))
    value_range (20.0, 100.0)
    ui_meta ("unit", "percent")

#else

#define GEGL_OP_AREA_FILTER
#define GEGL_OP_NAME     lb_orton
#define GEGL_OP_C_SOURCE orton.c
#include "gegl-op.h"

#define BAND_ROWS 128

/* ---- 盒式模糊：滑动窗口，代价与半径无关 -------------------------------- */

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

/* ---- 真高斯核：σ 小时用它，边缘更准 ------------------------------------ */

static gfloat *
gauss_kernel (gfloat sigma, gint *radius)
{
  gint    r = MAX (1, (gint) ceil (3.0 * sigma));
  gfloat *k = g_new (gfloat, 2 * r + 1);
  gdouble sum = 0.0;
  gint    i;

  for (i = -r; i <= r; i++)
    {
      gdouble v = exp (-(gdouble) i * i / (2.0 * sigma * sigma));

      k[i + r] = (gfloat) v;
      sum += v;
    }
  for (i = 0; i < 2 * r + 1; i++)
    k[i] = (gfloat) (k[i] / sum);

  *radius = r;
  return k;
}

static void
conv_h (const gfloat *src, gfloat *dst, gint pw, gint ph,
        const gfloat *k, gint kr)
{
  gint y, x, i;

  for (y = 0; y < ph; y++)
    {
      const gfloat *s = src + (gsize) y * pw;
      gfloat       *d = dst + (gsize) y * pw;

      for (x = 0; x < pw; x++)
        {
          gdouble acc = 0.0;

          for (i = -kr; i <= kr; i++)
            acc += s[CLAMP (x + i, 0, pw - 1)] * k[i + kr];
          d[x] = (gfloat) acc;
        }
    }
}

static void
conv_v (const gfloat *src, gfloat *dst, gint pw, gint ph,
        const gfloat *k, gint kr)
{
  gint x, y, i;

  for (y = 0; y < ph; y++)
    {
      gfloat *d = dst + (gsize) y * pw;

      for (x = 0; x < pw; x++)
        {
          gdouble acc = 0.0;

          for (i = -kr; i <= kr; i++)
            acc += src[(gsize) CLAMP (y + i, 0, ph - 1) * pw + x] * k[i + kr];
          d[x] = (gfloat) acc;
        }
    }
}

static void
blur_plane (const gfloat *src, gfloat *dst, gfloat *s1, gfloat *s2,
            gint pw, gint ph, gfloat sigma)
{
  if (sigma <= 0.05f)
    {
      memcpy (dst, src, sizeof (gfloat) * (gsize) pw * ph);
      return;
    }

  if (sigma <= 4.0f)
    {
      gint    kr;
      gfloat *k = gauss_kernel (sigma, &kr);

      conv_h (src, s1, pw, ph, k, kr);
      conv_v (s1, dst, pw, ph, k, kr);
      g_free (k);
      return;
    }

  /* 三次盒式 ≈ 高斯：(2r+1)² = 4σ²+1 */
  {
    gint r = MAX (1, (gint) lround ((sqrt (4.0 * sigma * sigma + 1.0) - 1.0) / 2.0));

    box_h (src, s1, pw, ph, r);
    box_h (s1, s2, pw, ph, r);
    box_h (s2, s1, pw, ph, r);
    box_v (s1, s2, pw, ph, r);
    box_v (s2, s1, pw, ph, r);
    box_v (s1, dst, pw, ph, r);
  }
}

static gint
pad_for (gfloat sigma)
{
  if (sigma <= 4.0f)
    return (gint) ceil (3.0 * sigma) + 1;
  return (gint) lround ((sqrt (4.0 * sigma * sigma + 1.0) - 1.0) / 2.0) + 1;
}

/* ---- 三种混合 ---------------------------------------------------------- */

/* W3C / PDF 的 soft-light，a 是基色、b 是混合色。
 * 与 screen 相比它对 0.5 附近几乎不动，所以叠完不会整体发灰。 */
static gfloat
soft_light (gfloat a, gfloat b)
{
  if (b <= 0.5f)
    return a - (1.0f - 2.0f * b) * a * (1.0f - a);

  {
    gfloat d = (a <= 0.25f) ? ((16.0f * a - 12.0f) * a + 4.0f) * a
                            : sqrtf (MAX (a, 0.0f));
    return a + (2.0f * b - 1.0f) * (d - a);
  }
}

static gfloat
blend (gfloat a, gfloat b, gint mode)
{
  switch (mode)
    {
    case LB_ORTON_SOFT:
      return soft_light (a, b);

    case LB_ORTON_MULT:
      return a * b;

    default:                                  /* LB_ORTON_SCREEN */
      return a + b - a * b;
    }
}

static void
prepare (GeglOperation *operation)
{
  GeglProperties          *o  = GEGL_PROPERTIES (operation);
  GeglOperationAreaFilter *af = GEGL_OPERATION_AREA_FILTER (operation);
  gint                     pad = pad_for ((gfloat) MAX (o->radius, 0.5));

  af->left = af->right = af->top = af->bottom = pad;

  gegl_operation_set_format (operation, "input", babl_format ("R'G'B'A float"));
  gegl_operation_set_format (operation, "output", babl_format ("R'G'B'A float"));
}

/* 邻域算子的输出尺寸必须与输入一致：area filter 的默认 bbox 会按 pad 外扩，
 * 滤镜不该把画布撑大。 */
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
  const Babl     *src_fmt = gegl_operation_get_source_format (operation, "input");
  const gchar    *src_name = src_fmt ? babl_get_name (src_fmt) : "";
  gboolean        clamp_hi = (g_strrstr (src_name, "u8") != NULL ||
                              g_strrstr (src_name, "u16") != NULL);
  gfloat          sigma = (gfloat) MAX (o->radius, 0.5);
  gfloat          k = (gfloat) (o->strength / 100.0);
  gfloat          cap = (gfloat) CLAMP (o->cap, 20.0, 100.0) * 0.01f;
  gint            pad = pad_for (sigma);
  const GeglRectangle *src_bb;
  GeglRectangle   bb;
  gint            yb;

  /* 强度为 0 时整幅原样透传，连模糊都不用算。 */
  if (k == 0.0f)
    {
      gegl_buffer_copy (input, result, GEGL_ABYSS_NONE, output, result);
      return TRUE;
    }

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
      gfloat       *in, *res, *plane, *blur, *s1, *s2;
      gint          c, y, x;

      if (pw <= 0 || ph <= 0)
        continue;

      in    = g_new (gfloat, (gsize) pw * ph * 4);
      res   = g_new (gfloat, (gsize) w * bh * 4);
      plane = g_new (gfloat, (gsize) pw * ph);
      blur  = g_new (gfloat, (gsize) pw * ph);
      s1    = g_new (gfloat, (gsize) pw * ph);
      s2    = g_new (gfloat, (gsize) pw * ph);

      gegl_buffer_get (input, &prect, 1.0, fmt, in,
                       GEGL_AUTO_ROWSTRIDE, GEGL_ABYSS_NONE);

      /* alpha 先原样透传 */
      for (y = 0; y < bh; y++)
        memcpy (res + (gsize) y * w * 4,
                in + (gsize) ((oy + y) * pw + ox) * 4,
                (gsize) w * 4 * sizeof (gfloat));

      for (c = 0; c < 3; c++)
        {
          for (y = 0; y < ph; y++)
            for (x = 0; x < pw; x++)
              plane[(gsize) y * pw + x] = in[(gsize) ((gsize) y * pw + x) * 4 + c];

          blur_plane (plane, blur, s1, s2, pw, ph, sigma);

          for (y = 0; y < bh; y++)
            {
              for (x = 0; x < w; x++)
                {
                  gint   i = (oy + y) * pw + (ox + x);
                  gfloat a = plane[i];
                  gfloat b = blur[i] * cap;
                  gfloat m = blend (a, b, o->mode);
                  gfloat out = a + k * (m - a);

                  if (out < 0.0f) out = 0.0f;
                  if (clamp_hi && out > 1.0f) out = 1.0f;

                  res[(gsize) ((gsize) y * w + x) * 4 + c] = out;
                }
            }
        }

      gegl_buffer_set (output, &outr, 0, fmt, res, GEGL_AUTO_ROWSTRIDE);

      g_free (in);
      g_free (res);
      g_free (plane);
      g_free (blur);
      g_free (s1);
      g_free (s2);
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
    "name",        "lb:orton",
    "title",       _("Orton Glow"),
    "description", _("Lay a blurred copy over the original: Screen blooms the "
                     "highlights, Soft light keeps local contrast, Multiply "
                     "turns it into a dark haze. Radius sets how far the glow "
                     "spreads, Strength how much of it lands."),
    "categories",  "generic",
    "gimp:menu-path",  "<Image>/SuperMrWang/Color/Look",
    "gimp:menu-label", _("Orton Glow"),
    NULL);
}

#endif
