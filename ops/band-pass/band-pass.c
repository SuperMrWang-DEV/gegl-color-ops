/* ===========================================================================
 * SuperMrWang · GEGL 算子 / GEGL Operation
 * ---------------------------------------------------------------------------
 * id         lb:band-pass
 * menu       Band Pass
 * purpose    只留一段空间频率，其余全砍掉。给「频率分离」做中间层：低频糊、
 *            高频锐，中间那圈才是皮肤纹理和毛孔所在的尺度。Affinity 把它
 *            做成独立滤镜并给了频率/带宽两个滑杆；PS 只有「高反差保留」，
 *            GIMP 什么都没有，要自己拿两个高斯相减。
 *            Keep one band of spatial frequencies and drop the rest. This is
 *            the middle layer of a frequency separation: the low side is
 *            smooth, the high side is sharp, and the band in between is where
 *            skin texture lives. Affinity ships it as a filter with frequency
 *            and bandwidth sliders; Photoshop only has High Pass, and GIMP
 *            has nothing — you subtract two gaussians by hand.
 * algorithm  两条高斯：σ_centre = 60/f（f 是「频率」，越大越细），
 *            s = 2^(bandwidth/2)，σ_low = σ_centre/s、σ_high = σ_centre·s。
 *            带通 = G(σ_low) − G(σ_high)，也就是「比 1/σ_high 高、比
 *            1/σ_low 低」的那一段。bandwidth 每加 1 大约多一个倍频程。
 *            σ ≤ 4 用真高斯核，更大退化成三次盒式（O(n)，半径无关）。
 *            Two gaussians: σ_centre = 60/f (higher f means finer), then
 *            σ_low = σ_centre/s and σ_high = σ_centre·s. The band is
 *            G(σ_low) − G(σ_high). Each unit of bandwidth adds roughly one
 *            octave. σ ≤ 4 uses a true gaussian kernel, larger radii fall
 *            back to three box passes.
 *            band    输出 0.5 + 带通，灰底中间调，拿来当高频层叠上去
 *            blur    输出 G(σ_low)，也就是被砍掉的那一侧
 *            sharpen 输出 原图 + 带通 × 强度，一步到位的锐化
 * type       GeglOperationAreaFilter（要邻域，按 128 行一条带算）
 * reference  Affinity Photo → Filters → Sharpen → Band Pass
 * license    GPL-3.0-or-later，见工程根目录 LICENSE
 *            GPL-3.0-or-later, see LICENSE at the project root
 * ======================================================================== */

#include "config.h"
#include <glib/gi18n-lib.h>
#include <math.h>
#include <string.h>

#ifdef GEGL_PROPERTIES

enum_start (lb_band_pass_mode)
  enum_value (LB_BP_BAND,    "band",    "Band (grey)")
  enum_value (LB_BP_BLUR,    "blur",    "Blur (low side)")
  enum_value (LB_BP_SHARPEN, "sharpen", "Sharpen (in place)")
enum_end (LbBandPassMode)

property_double (frequency, _("Frequency"), 6.0)
    description (_("Spatial frequency of the band centre: higher keeps finer "
                   "detail, lower keeps coarser shading. Internally the radius "
                   "is 60/f pixels, so 6 is a 10 px band — fine skin texture. "
                   "This is the number you tune when you set up a frequency "
                   "separation."))
    value_range (1.0, 200.0)
    ui_range (1.5, 60.0)
    ui_gamma (2.0)

property_double (bandwidth, _("Bandwidth"), 1.0)
    description (_("Width of the band in octaves. 1 keeps roughly a factor of "
                   "two above and below the centre; 0.25 is a very narrow band "
                   "that isolates one texture scale; 4 takes in almost "
                   "everything between the low and high side."))
    value_range (0.1, 4.0)
    ui_range (0.1, 3.0)

property_enum (mode, _("Output"), LbBandPassMode, lb_band_pass_mode,
               LB_BP_BAND)
    description (_("Band gives the isolated band on mid grey — stack it with "
                   "Overlay or Linear Light to sharpen. Blur gives the low "
                   "side that the band was cut from. Sharpen adds the band "
                   "back to the original in one step."))

property_double (strength, _("Strength"), 100.0)
    description (_("Multiplier on the band, in percent. Ignored by Blur."))
    value_range (0.0, 300.0)
    ui_range (0.0, 200.0)
    ui_meta ("unit", "percent")

#else

#define GEGL_OP_AREA_FILTER
#define GEGL_OP_NAME     lb_band_pass
#define GEGL_OP_C_SOURCE band-pass.c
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

/* 模糊半径对应的外扩量。σ≤4 是 3σ，更大的走盒式半径。 */
static gint
pad_for (gfloat sigma)
{
  if (sigma <= 4.0f)
    return (gint) ceil (3.0 * sigma) + 1;
  return (gint) lround ((sqrt (4.0 * sigma * sigma + 1.0) - 1.0) / 2.0) + 1;
}

static void
prepare (GeglOperation *operation)
{
  GeglProperties          *o  = GEGL_PROPERTIES (operation);
  GeglOperationAreaFilter *af = GEGL_OPERATION_AREA_FILTER (operation);
  gdouble                  s  = pow (2.0, CLAMP (o->bandwidth, 0.1, 4.0) * 0.5);
  gdouble                  sig_c = CLAMP (60.0 / MAX (o->frequency, 0.5), 0.6, 60.0);
  gfloat                   hi = (gfloat) (sig_c * s);
  gint                     pad = pad_for (hi);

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
  gdouble         s = pow (2.0, CLAMP (o->bandwidth, 0.1, 4.0) * 0.5);
  gdouble         sig_c = CLAMP (60.0 / MAX (o->frequency, 0.5), 0.6, 60.0);
  gfloat          sig_lo = (gfloat) MAX (sig_c / s, 0.6);
  gfloat          sig_hi = (gfloat) MAX (sig_c * s, 0.6);
  gfloat          k = (gfloat) (o->strength / 100.0);
  gint            pad = pad_for (sig_hi);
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
      gfloat       *in, *res, *plane, *lo, *hi, *s1, *s2;
      gint          c, y, x;

      if (pw <= 0 || ph <= 0)
        continue;

      in    = g_new (gfloat, (gsize) pw * ph * 4);
      res   = g_new (gfloat, (gsize) w * bh * 4);
      plane = g_new (gfloat, (gsize) pw * ph);
      lo    = g_new (gfloat, (gsize) pw * ph);
      hi    = g_new (gfloat, (gsize) pw * ph);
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

          blur_plane (plane, lo, s1, s2, pw, ph, sig_lo);
          blur_plane (plane, hi, s1, s2, pw, ph, sig_hi);

          for (y = 0; y < bh; y++)
            {
              for (x = 0; x < w; x++)
                {
                  gint   i = (oy + y) * pw + (ox + x);
                  gfloat v = plane[i];
                  gfloat band = lo[i] - hi[i];
                  gfloat out;

                  if (o->mode == LB_BP_BLUR)
                    out = lo[i];
                  else if (o->mode == LB_BP_SHARPEN)
                    out = v + k * band;
                  else
                    out = 0.5f + k * band;

                  /* band 模式的灰底是给人看的，永远夹在 0..1；
                   * sharpen 模式跟 USM 一样只在整数格式上夹上界。 */
                  if (out < 0.0f) out = 0.0f;
                  if (o->mode == LB_BP_BAND || clamp_hi)
                    if (out > 1.0f) out = 1.0f;

                  res[(gsize) ((gsize) y * w + x) * 4 + c] = out;
                }
            }
        }

      gegl_buffer_set (output, &outr, 0, fmt, res, GEGL_AUTO_ROWSTRIDE);

      g_free (in);
      g_free (res);
      g_free (plane);
      g_free (lo);
      g_free (hi);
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
    "name",        "lb:band-pass",
    "title",       _("Band Pass"),
    "description", _("Keep one band of spatial frequencies: frequency picks the "
                     "centre radius, bandwidth the width in octaves. Band for "
                     "the isolated band on mid grey, Blur for the low side, "
                     "Sharpen to add it back in place."),
    "categories",  "generic",
    "gimp:menu-path",  "<Image>/SuperMrWang/Sharpen",
    "gimp:menu-label", _("Band Pass"),
    NULL);
}

#endif
