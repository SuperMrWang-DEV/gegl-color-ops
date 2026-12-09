/* ===========================================================================
 * SuperMrWang · GEGL 算子 / GEGL Operation
 * ---------------------------------------------------------------------------
 * id         lb:k-sharpen
 * menu       K Channel Sharpen
 * purpose    K 版锐化：只锐化 CMYK 的黑版，不碰颜色。PS 的 USM 是三个通道
 *            各锐各的，彩色边缘三个通道的过冲量不一致，就会出现彩边；K 通道
 *            是三个通道的公共暗部，锐化它等于只改明暗骨架，色相和饱和度一个
 *            码都不动。Dan Margulis 在《Photoshop LAB 色阶》里反复讲这一条，
 *            国内几乎没人提，GIMP 里也没有等价物。
 *            Sharpen the K plate only, never the colour. Photoshop's Unsharp
 *            Mask runs on each channel separately, so a coloured edge overshoots
 *            by different amounts in R, G and B and picks up a fringe. K is the
 *            darkness the three channels share; sharpening it moves the
 *            luminance skeleton and leaves hue and saturation bit-for-bit
 *            alone. Dan Margulis makes this argument at length; GIMP has no
 *            equivalent, and almost nobody in the Chinese scene mentions it.
 * algorithm  K = 1 − max(R,G,B)（朴素 CMYK 分色的黑版）。对 K 做 USM：
 *            K' = K + amount·(K − blur(K))，再按 K 的比例把 RGB 缩回去：
 *                RGB' = RGB · (1 − K') / (1 − K)
 *            因为 max(RGB) 恰好等于 1 − K，缩放后新的最大值正好是 1 − K'，
 *            两边自洽。缩放不改变 HSV 的色相与饱和度（只有 V 跟着走），
 *            这就是「没有彩边」的数学原因。
 *            K = 1 − max(R,G,B), the black plate of a naive CMYK split. USM on
 *            K gives K', and RGB is scaled by (1−K')/(1−K). Since max(RGB) is
 *            exactly 1−K, the new maximum lands on 1−K' — the two sides stay
 *            consistent. Scaling encoded RGB leaves HSV hue and saturation
 *            untouched (only V moves), which is the mathematical reason there is
 *            no fringe.
 *            K' 只夹在 [0,1]，不做邻域限幅：在阶跃边缘，原值本来就是局部极值，
 *            按邻域夹会把锐化整条抹掉（试过，边缘一个码都不动）。过冲只能靠
 *            amount 与 threshold 收。好在过冲只走明度，不会出彩边。
 *            K' is clamped to [0,1] and nothing else. Clamping it into the 3×3
 *            neighbourhood — the usual halo trick — wipes out the sharpening
 *            entirely at a step edge, because the original value there already
 *            is the local extreme. Overshoot is controlled by amount and
 *            threshold instead, and it only ever shows as brightness.
 * type       GeglOperationAreaFilter（要邻域，按 128 行一条带算）
 * reference  Dan Margulis, "Photoshop LAB Color" — sharpen the K plate.
 * license    GPL-3.0-or-later，见工程根目录 LICENSE
 *            GPL-3.0-or-later, see LICENSE at the project root
 * ======================================================================== */

#include "config.h"
#include <glib/gi18n-lib.h>
#include <math.h>
#include <string.h>

#ifdef GEGL_PROPERTIES

property_double (radius, _("Radius"), 1.0)
    description (_("Radius of the unsharp mask, in pixels. 0.8–1.5 is the "
                   "capture-sharpening range: it restores the edge the lens "
                   "softened. 3 and up is local contrast, not sharpness."))
    value_range (0.3, 100.0)
    ui_range (0.3, 20.0)
    ui_gamma (2.0)

property_double (amount, _("Amount"), 100.0)
    description (_("How much of the difference gets added back, in percent. "
                   "100 is the classic setting; past 200 the K plate starts to "
                   "posterise."))
    value_range (0.0, 300.0)
    ui_range (0.0, 200.0)
    ui_meta ("unit", "percent")

property_int (threshold, _("Threshold"), 0)
    description (_("Differences smaller than this many 8-bit steps are left "
                   "alone, so flat areas and film grain do not get amplified. "
                   "0 sharpens everything."))
    value_range (0, 255)

#else

#define GEGL_OP_AREA_FILTER
#define GEGL_OP_NAME     lb_k_sharpen
#define GEGL_OP_C_SOURCE k-sharpen.c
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

static void
prepare (GeglOperation *operation)
{
  GeglProperties          *o  = GEGL_PROPERTIES (operation);
  GeglOperationAreaFilter *af = GEGL_OPERATION_AREA_FILTER (operation);
  gint                     pad = pad_for ((gfloat) MAX (o->radius, 0.3));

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
  const Babl     *src_fmt = gegl_operation_get_source_format (operation, "input");
  const gchar    *src_name = src_fmt ? babl_get_name (src_fmt) : "";
  gboolean        clamp_hi = (g_strrstr (src_name, "u8") != NULL ||
                              g_strrstr (src_name, "u16") != NULL);
  gfloat          sigma = (gfloat) MAX (o->radius, 0.3);
  gfloat          amount = (gfloat) (o->amount / 100.0);
  gfloat          thr = (gfloat) (o->threshold / 255.0);
  gint            pad = pad_for (sigma);
  const GeglRectangle *src_bb;
  GeglRectangle   bb;
  gint            yb;

  if (amount == 0.0f)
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
      gfloat       *in, *res, *kpl, *kb, *s1, *s2;
      gint          y, x;

      if (pw <= 0 || ph <= 0)
        continue;

      in   = g_new (gfloat, (gsize) pw * ph * 4);
      res  = g_new (gfloat, (gsize) w * bh * 4);
      kpl  = g_new (gfloat, (gsize) pw * ph);
      kb   = g_new (gfloat, (gsize) pw * ph);
      s1   = g_new (gfloat, (gsize) pw * ph);
      s2   = g_new (gfloat, (gsize) pw * ph);

      gegl_buffer_get (input, &prect, 1.0, fmt, in,
                       GEGL_AUTO_ROWSTRIDE, GEGL_ABYSS_NONE);

      /* alpha 先原样透传 */
      for (y = 0; y < bh; y++)
        memcpy (res + (gsize) y * w * 4,
                in + (gsize) ((oy + y) * pw + ox) * 4,
                (gsize) w * 4 * sizeof (gfloat));

      /* K = 1 − max(R,G,B)：三个通道的公共暗部 */
      for (y = 0; y < ph; y++)
        {
          for (x = 0; x < pw; x++)
            {
              const gfloat *p = in + (gsize) ((gsize) y * pw + x) * 4;
              gfloat m = MAX (p[0], MAX (p[1], p[2]));

              kpl[(gsize) y * pw + x] = 1.0f - m;
            }
        }

      blur_plane (kpl, kb, s1, s2, pw, ph, sigma);

      for (y = 0; y < bh; y++)
        {
          for (x = 0; x < w; x++)
            {
              gint    i = (oy + y) * pw + (ox + x);
              gfloat  k0 = kpl[i];
              gfloat  d = k0 - kb[i];
              gfloat  k1, denom, scale;
              gfloat *q = res + (gsize) ((gsize) y * w + x) * 4;

              if (fabsf (d) <= thr)
                continue;                       /* 平坦处原样保留 */

              k1 = CLAMP (k0 + amount * d, 0.0f, 1.0f);

              /* RGB' = RGB · (1 − K') / (1 − K)。分母太小就跳过：那已经
               * 是纯黑附近，缩放比会炸成噪声。
               * Scale by (1−K')/(1−K); skip when the denominator is tiny. */
              denom = 1.0f - k0;
              if (denom < (1.0f / 255.0f))
                continue;

              scale = (1.0f - k1) / denom;
              scale = CLAMP (scale, 0.25f, 4.0f);

              q[0] = CLAMP (q[0] * scale, 0.0f, clamp_hi ? 1.0f : 1.0e9f);
              q[1] = CLAMP (q[1] * scale, 0.0f, clamp_hi ? 1.0f : 1.0e9f);
              q[2] = CLAMP (q[2] * scale, 0.0f, clamp_hi ? 1.0f : 1.0e9f);
            }
        }

      gegl_buffer_set (output, &outr, 0, fmt, res, GEGL_AUTO_ROWSTRIDE);

      g_free (in);
      g_free (res);
      g_free (kpl);
      g_free (kb);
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
    "name",        "lb:k-sharpen",
    "title",       _("K Channel Sharpen"),
    "description", _("Sharpen the black plate only: K = 1 − max(R,G,B) gets the "
                     "unsharp mask, then RGB is scaled by (1−K')/(1−K). Hue and "
                     "saturation survive untouched, so coloured edges never "
                     "pick up a fringe."),
    "categories",  "generic",
    "gimp:menu-path",  "<Image>/SuperMrWang/Sharpen",
    "gimp:menu-label", _("K Channel Sharpen"),
    NULL);
}

#endif
