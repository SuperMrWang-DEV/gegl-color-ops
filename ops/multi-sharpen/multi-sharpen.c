/* ===========================================================================
 * SuperMrWang · GEGL 算子 / GEGL Operation
 * ---------------------------------------------------------------------------
 * id         lb:multi-sharpen
 * menu       Three-Scale Sharpen
 * purpose    三尺度锐化：把锐化拆成三档频率分别给量——细节（0.8 px）、结构
 *            （3 px）、大对比（24 px）。一档半径管不了全部：小半径只能救镜头
 *            软掉的那条边，大半径动的是局部对比而不是锐度，中间那档是「看起来
 *            清晰」的真正来源。Bruce Fraser 的锐化工作流就是这么分的；PS 里
 *            要做三遍 USM、各建一个图层、各调不透明度，GIMP 里连概念都没有。
 *            Three-scale sharpening splits the job into three frequency bands:
 *            detail at 0.8 px, structure at 3 px and large contrast at 24 px.
 *            One radius cannot do all three — a small radius only restores the
 *            edge the lens softened, a large one moves local contrast rather
 *            than sharpness, and the middle band is where "looks crisp" actually
 *            comes from. Photoshop needs three USM passes on three layers with
 *            three opacities; GIMP does not even have the idea.
 * algorithm  设 V = max(R,G,B)（HSV 的明度），三个半径 r₁ r₂ r₃、三个量 a₁ a₂ a₃：
 *              V' = V + Σ aᵢ·(V − blur(V, rᵢ))
 *              RGB' = RGB · (V' / V)
 *            三档是加性的，所以「a₂ = 0」等价于关掉那一档，不会互相干扰；
 *            也正因为加性，把 a₃ 开大会把 a₁ 的过冲一起放大，这是它的代价。
 *            按 V 缩放而不是逐通道加 delta，是因为三通道乘同一个系数时 HSV 的
 *            色相与饱和度逐位不变（只有 V 动），彩色边缘不会出彩边——和
 *            lb:k-sharpen 是同一套机制，那边用的是 K = 1 − V。
 *            With V = max(R,G,B) and three radii/amounts, V' takes the sum of
 *            the three unsharp terms and RGB is scaled by V'/V. The bands are
 *            additive, so an amount of 0 switches that band off without touching
 *            the others — and also means a big a₃ amplifies a₁'s overshoot,
 *            which is the price. Scaling by V instead of adding a delta per
 *            channel keeps HSV hue and saturation bit-exact (only V moves), so
 *            coloured edges cannot fringe. Same mechanism as lb:k-sharpen,
 *            which uses K = 1 − V.
 * type       GeglOperationAreaFilter（要邻域，按 128 行一条带算）
 * reference  Bruce Fraser & Jeff Schewe, "Real World Image Sharpening" — the
 *            three-pass detail / structure / local-contrast workflow.
 * license    GPL-3.0-or-later，见工程根目录 LICENSE
 *            GPL-3.0-or-later, see LICENSE at the project root
 * ======================================================================== */

#include "config.h"
#include <glib/gi18n-lib.h>
#include <math.h>
#include <string.h>

#ifdef GEGL_PROPERTIES

property_double (detail_radius, _("Detail radius"), 0.8)
    description (_("Radius of the finest band, in pixels. Below about 1 px it "
                   "only touches the one-pixel edge the lens or the resample "
                   "softened; that is exactly what capture sharpening wants."))
    value_range (0.3, 4.0)
    ui_gamma (2.0)

property_double (detail_amount, _("Detail amount"), 100.0)
    description (_("How much of the finest band gets added back, in percent."))
    value_range (0.0, 300.0)
    ui_range (0.0, 200.0)
    ui_meta ("unit", "percent")

property_double (structure_radius, _("Structure radius"), 3.0)
    description (_("Radius of the middle band, in pixels. This is the band that "
                   "makes a picture read as crisp at normal viewing size — "
                   "texture, pores, fabric. It is also the band that produces "
                   "visible halos if pushed too hard."))
    value_range (1.0, 20.0)
    ui_gamma (2.0)

property_double (structure_amount, _("Structure amount"), 40.0)
    description (_("How much of the middle band gets added back, in percent. "
                   "0 leaves the band out entirely, which is what you want on a "
                   "portrait where texture is the enemy."))
    value_range (0.0, 300.0)
    ui_range (0.0, 150.0)
    ui_meta ("unit", "percent")

property_double (contrast_radius, _("Large radius"), 24.0)
    description (_("Radius of the coarsest band, in pixels. This one is local "
                   "contrast, not sharpness: it deepens the shading between a "
                   "face and its background rather than making any edge crisper. "
                   "Keep it well above the structure radius or the two bands "
                   "overlap and the halo doubles."))
    value_range (4.0, 200.0)
    ui_gamma (2.0)

property_double (contrast_amount, _("Large amount"), 0.0)
    description (_("How much of the coarse band gets added back, in percent. "
                   "0 is the default: most images want detail and structure, and "
                   "a coarse pass is a separate creative decision (clarity), not "
                   "part of sharpening."))
    value_range (0.0, 200.0)
    ui_range (0.0, 100.0)
    ui_meta ("unit", "percent")

property_int (threshold, _("Threshold"), 0)
    description (_("Differences smaller than this many 8-bit steps are left "
                   "alone in every band, so flat areas and film grain do not get "
                   "amplified. 0 sharpens everything."))
    value_range (0, 255)

#else

#define GEGL_OP_AREA_FILTER
#define GEGL_OP_NAME     lb_multi_sharpen
#define GEGL_OP_C_SOURCE multi-sharpen.c
#include "gegl-op.h"

#define BAND_ROWS 128
#define LB_SCALES 3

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

/* σ ≤ 4 用真高斯（3σ 核），更大退化为三次盒式 —— 和 lb:k-sharpen 同一套，
 * 因为三次盒式在 σ ≥ 4 时的误差已经低于 8 位量化步长，而代价与半径无关。
 * Real gaussian up to σ = 4, triple box beyond: the error is below one 8-bit
 * step there, and the cost stops depending on the radius. */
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

static gfloat
max_sigma (GeglProperties *o)
{
  gfloat s = (gfloat) MAX (o->detail_radius, 0.3);

  s = MAX (s, (gfloat) MAX (o->structure_radius, 1.0));
  s = MAX (s, (gfloat) MAX (o->contrast_radius, 4.0));
  return s;
}

static void
prepare (GeglOperation *operation)
{
  GeglProperties          *o  = GEGL_PROPERTIES (operation);
  GeglOperationAreaFilter *af = GEGL_OPERATION_AREA_FILTER (operation);
  gint                     pad = pad_for (max_sigma (o));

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
  gfloat          sigma[LB_SCALES];
  gfloat          amount[LB_SCALES];
  gfloat          thr = (gfloat) (o->threshold / 255.0);
  gfloat          smax = max_sigma (o);
  gint            pad = pad_for (smax);
  const GeglRectangle *src_bb;
  GeglRectangle   bb;
  gint            yb, s;

  sigma[0]  = (gfloat) MAX (o->detail_radius, 0.3);
  sigma[1]  = (gfloat) MAX (o->structure_radius, 1.0);
  sigma[2]  = (gfloat) MAX (o->contrast_radius, 4.0);
  amount[0] = (gfloat) (o->detail_amount / 100.0);
  amount[1] = (gfloat) (o->structure_amount / 100.0);
  amount[2] = (gfloat) (o->contrast_amount / 100.0);

  if (amount[0] == 0.0f && amount[1] == 0.0f && amount[2] == 0.0f)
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
      gfloat       *in, *res, *vpl, *acc, *bl, *s1, *s2;
      gint          y, x;

      if (pw <= 0 || ph <= 0)
        continue;

      in  = g_new (gfloat, (gsize) pw * ph * 4);
      res = g_new (gfloat, (gsize) w * bh * 4);
      vpl = g_new (gfloat, (gsize) pw * ph);
      acc = g_new (gfloat, (gsize) pw * ph);
      bl  = g_new (gfloat, (gsize) pw * ph);
      s1  = g_new (gfloat, (gsize) pw * ph);
      s2  = g_new (gfloat, (gsize) pw * ph);

      gegl_buffer_get (input, &prect, 1.0, fmt, in,
                       GEGL_AUTO_ROWSTRIDE, GEGL_ABYSS_NONE);

      /* alpha 先原样透传 */
      for (y = 0; y < bh; y++)
        memcpy (res + (gsize) y * w * 4,
                in + (gsize) ((oy + y) * pw + ox) * 4,
                (gsize) w * 4 * sizeof (gfloat));

      /* V = max(R,G,B)：HSV 的明度，也是三通道的公共亮度骨架 */
      for (y = 0; y < ph; y++)
        {
          for (x = 0; x < pw; x++)
            {
              const gfloat *p = in + (gsize) ((gsize) y * pw + x) * 4;

              vpl[(gsize) y * pw + x] = MAX (p[0], MAX (p[1], p[2]));
            }
        }

      memcpy (acc, vpl, sizeof (gfloat) * (gsize) pw * ph);

      /* 三档累加：acc = V + Σ aᵢ·(V − blur(V, rᵢ)) */
      for (s = 0; s < LB_SCALES; s++)
        {
          if (amount[s] == 0.0f)
            continue;

          blur_plane (vpl, bl, s1, s2, pw, ph, sigma[s]);

          for (y = 0; y < ph * pw; y++)
            {
              gfloat d = vpl[y] - bl[y];

              if (fabsf (d) <= thr)
                continue;                    /* 平坦处不动 */
              acc[y] += amount[s] * d;
            }
        }

      for (y = 0; y < bh; y++)
        {
          for (x = 0; x < w; x++)
            {
              gint    i = (oy + y) * pw + (ox + x);
              gfloat  v0 = vpl[i];
              gfloat  v1 = acc[i];
              gfloat  scale;
              gfloat *q = res + (gsize) ((gsize) y * w + x) * 4;

              v1 = CLAMP (v1, 0.0f, 1.0f);

              /* 分母太小就跳过：那已经是纯黑附近，缩放比会炸成噪声。 */
              if (v0 < (1.0f / 255.0f))
                continue;

              scale = CLAMP (v1 / v0, 0.25f, 4.0f);

              q[0] = CLAMP (q[0] * scale, 0.0f, clamp_hi ? 1.0f : 1.0e9f);
              q[1] = CLAMP (q[1] * scale, 0.0f, clamp_hi ? 1.0f : 1.0e9f);
              q[2] = CLAMP (q[2] * scale, 0.0f, clamp_hi ? 1.0f : 1.0e9f);
            }
        }

      gegl_buffer_set (output, &outr, 0, fmt, res, GEGL_AUTO_ROWSTRIDE);

      g_free (in);
      g_free (res);
      g_free (vpl);
      g_free (acc);
      g_free (bl);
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
    "name",        "lb:multi-sharpen",
    "title",       _("Three-Scale Sharpen"),
    "description", _("Sharpen in three frequency bands at once: detail (0.8 px), "
                     "structure (3 px) and large contrast (24 px). Each band has "
                     "its own amount, and the work happens on max(R,G,B), so hue "
                     "and saturation never move."),
    "categories",  "generic",
    "gimp:menu-path",  "<Image>/SuperMrWang/Sharpen",
    "gimp:menu-label", _("Three-Scale Sharpen"),
    NULL);
}

#endif
