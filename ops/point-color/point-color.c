/* ===========================================================================
 * SuperMrWang · GEGL 算子 / GEGL Operation
 * ---------------------------------------------------------------------------
 * id         lb:point-color
 * menu       点颜色 / Point Color
 * purpose    复刻 RAW 编辑器「点颜色」（Point Color）：吸管取一个颜色，按
 *            色相 / 饱和度 / 明度三条独立范围圈出画面里同气质的一片颜色，
 *            只对这片颜色做色相 / 饱和度 / 明度偏移。和「替换颜色」的
 *            Lab 球形选区不同，这里的选区是 HSL 三个轴各自的梯形窗口，
 *            每条轴单独放宽 / 收紧。做成非破坏的活滤镜。
 *            RAW-editor Point Color: pick one colour, select similar pixels
 *            with independent hue / saturation / lightness range windows, and
 *            shift hue / saturation / lightness only inside that selection.
 * algorithm  1. 取样色与像素都转到 sRGB 编码域的 HSL（h 0..1, s 0..1, l 0..1）。
 *            2. 每条轴按范围 r∈[0,100] 定外半宽：色相 outer_h = 0.5·(0.04 +
 *               0.96·r/100)（整圈的一半 = 0.5），饱和度 / 明度 outer = 0.04 +
 *               0.96·r/100；内半宽 inner = outer·(1 − 平滑度/100)。距离 ≤ inner
 *               满权重，≥ outer 为 0，中间 smoothstep。色相距离走环形最短差。
 *               取样色近乎灰（s < 0.02）时色相轴不参与筛选。
 *            3. 总权重 w = w_h · w_s · w_l；选中像素在 HSL 里：
 *               h += shift_hue·0.005（±100 → ±半圈）、
 *               s *= 1 + shift_sat/100（钳 0..1）、
 *               l 向白（正）或向黑（负）按比例移动。
 *            4. 按 w·amount 与原像素线性混合；alpha 原样保留。
 *               三项偏移全 0 或 amount 为 0 时输出逐字节等于输入。
 * type       GeglOperationPointFilter（逐像素 / per-pixel）
 * reference  RAW editor Point Color (Color Mixer panel)
 * license    GPL-3.0-or-later，见工程根目录 LICENSE
 * ======================================================================== */

#include "config.h"
#include <glib/gi18n-lib.h>
#include <math.h>
#include <string.h>

#ifdef GEGL_PROPERTIES

property_double (sample_r, _("Sample colour red"), 0.90)
    value_range (0.0, 1.0)
    description (_("Red of the sampled colour, sRGB-encoded (0..1)"))

property_double (sample_g, _("Sample colour green"), 0.35)
    value_range (0.0, 1.0)
    description (_("Green of the sampled colour, sRGB-encoded (0..1)"))

property_double (sample_b, _("Sample colour blue"), 0.25)
    value_range (0.0, 1.0)
    description (_("Blue of the sampled colour, sRGB-encoded (0..1)"))

property_double (range_hue, _("Hue range"), 30.0)
    value_range (0.0, 100.0)
    description (_("How far around the sampled hue the selection reaches "
                   "(0 = narrow, 100 = the whole hue circle)"))

property_double (range_sat, _("Saturation range"), 60.0)
    value_range (0.0, 100.0)
    description (_("How far around the sampled saturation the selection "
                   "reaches (0 = narrow, 100 = all saturations)"))

property_double (range_light, _("Lightness range"), 50.0)
    value_range (0.0, 100.0)
    description (_("How far around the sampled lightness the selection "
                   "reaches (0 = narrow, 100 = all lightness)"))

property_double (smoothness, _("Smoothness"), 50.0)
    value_range (0.0, 100.0)
    description (_("Edge softness of the selection (0 = hard box, "
                   "100 = the whole window fades out)"))

property_double (shift_hue, _("Hue shift"), 0.0)
    value_range (-100.0, 100.0)
    description (_("Rotate hue of the selected colours (-100..100 maps to "
                   "-180..+180 degrees)"))

property_double (shift_sat, _("Saturation shift"), 0.0)
    value_range (-100.0, 100.0)
    description (_("Scale saturation of the selected colours (-100 = grey, "
                   "+100 = double)"))

property_double (shift_light, _("Lightness shift"), 0.0)
    value_range (-100.0, 100.0)
    description (_("Move lightness of the selected colours towards black "
                   "(-100) or white (+100)"))

property_double (amount, _("Amount"), 1.0)
    value_range (0.0, 1.0)
    description (_("Blend the shifted colours back towards the source"))

#else

#define GEGL_OP_POINT_FILTER
#define GEGL_OP_NAME     lb_point_color
#define GEGL_OP_C_SOURCE point-color.c

#include "gegl-op.h"

#define PC_EPS 1e-7

typedef struct {
  gdouble hs, ss, ls;    /* 取样色的 HSL / sample in HSL */
  gdouble outer_h, inner_h;
  gdouble outer_s, inner_s;
  gdouble outer_l, inner_l;
  gdouble hue_shift;     /* 0..1 色相环上的偏移 / fraction of a turn */
  gdouble sat_scale;     /* 1 + shift_sat/100 */
  gdouble light;         /* -1..1 */
  gdouble amount;
  gboolean gray_sample;  /* 取样色几乎无彩：色相轴不参与筛选 */
} PcParams;

static inline gdouble
clampd(gdouble x, gdouble lo, gdouble hi)
{
  return x < lo ? lo : (x > hi ? hi : x);
}

/* sRGB(0..1) → HSL（h 0..1, s 0..1, l 0..1） */
static void
rgb_to_hsl(const gdouble rgb[3], gdouble hsl[3])
{
  const gdouble r = clampd(rgb[0], 0.0, 1.0);
  const gdouble g = clampd(rgb[1], 0.0, 1.0);
  const gdouble b = clampd(rgb[2], 0.0, 1.0);
  const gdouble mx = MAX(r, MAX(g, b));
  const gdouble mn = MIN(r, MIN(g, b));
  const gdouble d = mx - mn;
  const gdouble l = 0.5 * (mx + mn);
  gdouble h = 0.0, s = 0.0;

  if (d > PC_EPS) {
    const gdouble den = 1.0 - fabs(2.0 * l - 1.0);
    s = den > PC_EPS ? d / den : 0.0;
    if (mx == r)
      h = (g - b) / d + (g < b ? 6.0 : 0.0);
    else if (mx == g)
      h = (b - r) / d + 2.0;
    else
      h = (r - g) / d + 4.0;
    h /= 6.0;
  }
  hsl[0] = h;
  hsl[1] = clampd(s, 0.0, 1.0);
  hsl[2] = l;
}

static inline gdouble
hue_channel(gdouble p, gdouble q, gdouble t)
{
  if (t < 0.0) t += 1.0;
  if (t > 1.0) t -= 1.0;
  if (t < 1.0 / 6.0) return p + (q - p) * 6.0 * t;
  if (t < 0.5)       return q;
  if (t < 2.0 / 3.0) return p + (q - p) * (2.0 / 3.0 - t) * 6.0;
  return p;
}

/* HSL（h 0..1, s 0..1, l 0..1）→ sRGB(0..1) */
static void
hsl_to_rgb(const gdouble hsl[3], gdouble rgb[3])
{
  gdouble h = hsl[0] - floor(hsl[0]);
  const gdouble s = clampd(hsl[1], 0.0, 1.0);
  const gdouble l = clampd(hsl[2], 0.0, 1.0);

  if (s <= PC_EPS) {
    rgb[0] = rgb[1] = rgb[2] = l;
    return;
  }
  const gdouble q = l < 0.5 ? l * (1.0 + s) : l + s - l * s;
  const gdouble p = 2.0 * l - q;
  rgb[0] = hue_channel(p, q, h + 1.0 / 3.0);
  rgb[1] = hue_channel(p, q, h);
  rgb[2] = hue_channel(p, q, h - 1.0 / 3.0);
}

static void
pc_params_init(PcParams *p, const gdouble sample[3], gdouble range_hue,
               gdouble range_sat, gdouble range_light, gdouble smoothness,
               gdouble shift_hue, gdouble shift_sat, gdouble shift_light,
               gdouble amount)
{
  gdouble s[3] = { clampd(sample[0], 0.0, 1.0),
                   clampd(sample[1], 0.0, 1.0),
                   clampd(sample[2], 0.0, 1.0) };
  gdouble hsl[3], soft;

  rgb_to_hsl(s, hsl);
  p->hs = hsl[0];
  p->ss = hsl[1];
  p->ls = hsl[2];

  soft = clampd(smoothness, 0.0, 100.0) / 100.0;
  p->outer_h = 0.5 * (0.04 + 0.96 * clampd(range_hue, 0.0, 100.0) / 100.0);
  p->outer_s = 0.04 + 0.96 * clampd(range_sat, 0.0, 100.0) / 100.0;
  p->outer_l = 0.04 + 0.96 * clampd(range_light, 0.0, 100.0) / 100.0;
  p->inner_h = p->outer_h * (1.0 - soft);
  p->inner_s = p->outer_s * (1.0 - soft);
  p->inner_l = p->outer_l * (1.0 - soft);

  p->hue_shift = clampd(shift_hue, -100.0, 100.0) * 0.005;
  p->sat_scale = 1.0 + clampd(shift_sat, -100.0, 100.0) / 100.0;
  p->light = clampd(shift_light, -100.0, 100.0) / 100.0;
  p->amount = clampd(amount, 0.0, 1.0);
  p->gray_sample = p->ss < 0.02;
}

/* 单轴梯形窗口：inner 内 1，outer 外 0，中间 smoothstep。 */
static inline gdouble
pc_window(gdouble d, gdouble inner, gdouble outer)
{
  if (d <= inner)
    return 1.0;
  if (d >= outer)
    return 0.0;
  {
    const gdouble t = (d - inner) / (outer - inner);
    return 1.0 - t * t * (3.0 - 2.0 * t);
  }
}

static inline gdouble
pc_weight(const PcParams *p, const gdouble hsl[3])
{
  gdouble dh = fabs(hsl[0] - p->hs);
  gdouble w, ws, wl;

  if (dh > 0.5)
    dh = 1.0 - dh;
  w = p->gray_sample ? 1.0 : pc_window(dh, p->inner_h, p->outer_h);
  if (w <= 0.0)
    return 0.0;
  ws = pc_window(fabs(hsl[1] - p->ss), p->inner_s, p->outer_s);
  if (ws <= 0.0)
    return 0.0;
  wl = pc_window(fabs(hsl[2] - p->ls), p->inner_l, p->outer_l);
  return w * ws * wl;
}

/* 单个像素：src 为 sRGB 0..1，out 写回偏移后的 sRGB 0..1。 */
static void
pc_pixel(const PcParams *p, const gdouble src[3], gdouble out[3])
{
  gdouble hsl[3], adj[3], w, k;

  rgb_to_hsl(src, hsl);
  w = pc_weight(p, hsl);
  k = w * p->amount;
  if (k <= 0.0) {
    out[0] = src[0]; out[1] = src[1]; out[2] = src[2];
    return;
  }

  hsl[0] += p->hue_shift;
  hsl[1] = clampd(hsl[1] * p->sat_scale, 0.0, 1.0);
  if (p->light >= 0.0)
    hsl[2] = hsl[2] + p->light * (1.0 - hsl[2]);
  else
    hsl[2] = hsl[2] + p->light * hsl[2];
  hsl[2] = clampd(hsl[2], 0.0, 1.0);
  hsl_to_rgb(hsl, adj);

  out[0] = clampd(src[0] + (adj[0] - src[0]) * k, 0.0, 1.0);
  out[1] = clampd(src[1] + (adj[1] - src[1]) * k, 0.0, 1.0);
  out[2] = clampd(src[2] + (adj[2] - src[2]) * k, 0.0, 1.0);
}

static const Babl *
perceptual_format(GeglOperation *op)
{
  return babl_format_with_space("R~G~B~A float",
                                gegl_operation_get_source_space(op, "input"));
}

static void
prepare(GeglOperation *op)
{
  gegl_operation_set_format(op, "input",  perceptual_format(op));
  gegl_operation_set_format(op, "output", perceptual_format(op));
}

static gboolean
process(GeglOperation       *op,
        GeglBuffer          *in_buf,
        GeglBuffer          *out_buf,
        const GeglRectangle *roi,
        gint                 level)
{
  PcParams p;
  gdouble sr, sg, sb, range_hue, range_sat, range_light, smoothness;
  gdouble shift_hue, shift_sat, shift_light, amount;
  const Babl *fmt;
  gint stride;
  gfloat *in_line, *out_line;

  if (!roi || roi->width <= 0 || roi->height <= 0)
    return TRUE;

  g_object_get(G_OBJECT(op),
               "sample-r", &sr,
               "sample-g", &sg,
               "sample-b", &sb,
               "range-hue", &range_hue,
               "range-sat", &range_sat,
               "range-light", &range_light,
               "smoothness", &smoothness,
               "shift-hue", &shift_hue,
               "shift-sat", &shift_sat,
               "shift-light", &shift_light,
               "amount", &amount,
               NULL);

  {
    gdouble sample[3] = { sr, sg, sb };
    pc_params_init(&p, sample, range_hue, range_sat, range_light,
                   smoothness, shift_hue, shift_sat, shift_light, amount);
  }

  fmt = perceptual_format(op);
  stride = roi->width * 4;
  in_line  = g_new(gfloat, stride);
  out_line = g_new(gfloat, stride);

  for (gint y = 0; y < roi->height; y++) {
    GeglRectangle row = { roi->x, roi->y + y, roi->width, 1 };
    gegl_buffer_get(in_buf, &row, 1.0f, fmt, in_line,
                    GEGL_AUTO_ROWSTRIDE, GEGL_ABYSS_NONE);

    for (gint x = 0; x < roi->width; x++) {
      gint q = x * 4;
      gdouble src[3] = { clampd(in_line[q + 0], 0.0, 1.0),
                         clampd(in_line[q + 1], 0.0, 1.0),
                         clampd(in_line[q + 2], 0.0, 1.0) };
      gdouble out[3] = { src[0], src[1], src[2] };

      if (p.amount > 0.0) {
        pc_pixel(&p, src, out);
      }
      out_line[q + 0] = (gfloat) out[0];
      out_line[q + 1] = (gfloat) out[1];
      out_line[q + 2] = (gfloat) out[2];
      out_line[q + 3] = in_line[q + 3];
    }

    gegl_buffer_set(out_buf, &row, 0, fmt, out_line, GEGL_AUTO_ROWSTRIDE);
  }

  g_free(in_line);
  g_free(out_line);
  return TRUE;
}

static void
gegl_op_class_init(GeglOpClass *klass)
{
  GeglOperationClass       *oclass = GEGL_OPERATION_CLASS(klass);
  GeglOperationFilterClass *fclass = GEGL_OPERATION_FILTER_CLASS(klass);

  oclass->prepare = prepare;
  fclass->process = process;

  gegl_operation_class_set_keys(oclass,
    "name",            "lb:point-color",
    "title",           _("Point Color"),
    "description",     _("RAW-editor Point Color: select colours by independent "
                         "hue / saturation / lightness range windows around a "
                         "sampled colour, then shift hue, saturation and "
                         "lightness only inside the selection, as a live filter"),
    "gimp:menu-path",  "<Image>/SuperMrWang/Color/Grade/Point Color",
    "gimp:menu-label", _("Point Color"),
    NULL);
}

#endif
