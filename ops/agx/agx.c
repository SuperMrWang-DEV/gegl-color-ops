/* ===========================================================================
 * SuperMrWang · GEGL 算子 / GEGL Operation
 * ---------------------------------------------------------------------------
 * id         lb:agx
 * menu       AgX
 * purpose    把线性场景光按 AgX 的显示变换压进显示动态范围——灵感来自
 *            Blender 的 AgX（T. J. Sobotka 等）与 darktable 的 AgX 模块：
 *            原色内缩（inset）→ 逐通道对数曝光 + S 型曲线（toe / 线性段 /
 *            shoulder）→ 饱和度 / 色相保护 → 外扩（outset）。高光平滑褪色、
 *            不会出现逐通道曲线常见的「原色硬偏」。
 *            AgX-inspired tone mapping: primaries inset, per-channel log
 *            exposure + scaled-sigmoid curve (toe / linear / shoulder),
 *            look saturation & hue preservation, primaries outset.
 * algorithm  输入是 GIMP 的感知 sRGB（R~G~B~A float）：先按 sRGB EOTF 解码成
 *            线性 RGB，乘 2^exposure；再乘内缩矩阵（Blender AgX Log 的
 *            Rec.2020 inset 矩阵，按 primaries 在单位阵与全量之间插值），
 *            记下内缩后的色相。
 *            逐通道：x = (log2(max(c/0.18, eps)) - black_ev) / (white_ev -
 *            black_ev)，钳到 0..1 后送进三段曲线（见 agx_curve）：x < 枢纽
 *            走缩放的 sigmoid（或幂函数回退）做 toe，枢纽附近是斜率
 *            contrast·range/16.5 的直线，枢纽以上是 shoulder。曲线输出的
 *            是「编码」值（y 轴 gamma 固定 2.2），再按 look 的饱和度调整、
 *            pow(·, gamma) 线性化，最后按 preserve_hue 混回内缩时的色相。
 *            乘以 (内缩矩阵)^-1 外扩，sRGB 编码；按 strength 与原图混合。
 *            alpha 原样保留。
 * type       GeglOperationPointFilter（逐像素 / per-pixel）
 * reference  Blender AgX (OCIO AgX Log inset matrix) / darktable AgX module
 * license    GPL-3.0-or-later，见工程根目录 LICENSE
 * ======================================================================== */

#include "config.h"
#include <glib/gi18n-lib.h>
#include <math.h>
#include <string.h>

#ifdef GEGL_PROPERTIES

property_double (exposure, _("Exposure (EV)"), 0.0)
    value_range (-6.0, 6.0)
    description (_("Input exposure shift in stops applied before tone mapping"))

property_double (white_ev, _("White relative exposure (EV)"), 2.5)
    value_range (0.5, 10.0)
    description (_("Input level mapped to white, in stops above 18% mid-grey"))

property_double (black_ev, _("Black relative exposure (EV)"), -8.0)
    value_range (-16.0, -0.5)
    description (_("Input level mapped to black, in stops relative to 18% mid-grey"))

property_double (contrast, _("Contrast"), 2.4)
    value_range (0.5, 10.0)
    description (_("Slope of the tone curve around the pivot"))

property_double (toe_power, _("Toe power"), 1.5)
    value_range (0.5, 8.0)
    description (_("How quickly contrast rolls off into the shadows"))

property_double (shoulder_power, _("Shoulder power"), 1.5)
    value_range (0.5, 8.0)
    description (_("How quickly contrast rolls off into the highlights"))

property_double (saturation, _("Saturation"), 1.0)
    value_range (0.0, 3.0)
    description (_("Post tone-mapping saturation (0 = monochrome)"))

property_double (preserve_hue, _("Preserve hue"), 0.6)
    value_range (0.0, 1.0)
    description (_("How much of the pre-curve hue is restored after tone mapping"))

property_double (primaries, _("Primaries insetting"), 1.0)
    value_range (0.0, 1.0)
    description (_("Strength of the AgX primaries inset/outset (0 = plain per-channel curve)"))

property_double (strength, _("Strength"), 1.0)
    value_range (0.0, 1.0)
    description (_("Blend the AgX result back towards the source"))

#else

#define GEGL_OP_POINT_FILTER
#define GEGL_OP_NAME     lb_agx
#define GEGL_OP_C_SOURCE agx.c

#include "gegl-op.h"

#define AGX_EPS       1e-6
#define AGX_MIDGRAY   0.18
#define AGX_GAMMA     2.2
#define AGX_PIVOT_OUT 0.18

/* Blender AgX Log 的 inset 矩阵（Rec.2020 原色内缩 + 旋转，行和恒为 1，灰轴
 * 不动）。这里直接用在 sRGB 线性工作空间上，外扩矩阵取其逆。
 * Blender AgX Log inset matrix (row-major, row sums = 1 so greys stay put).
 * Applied directly to the linear sRGB working space; the outset is its inverse. */
static const gdouble AGX_INSET[3][3] = {
  { 0.856627153315983, 0.0951212405381588, 0.0482516061458583 },
  { 0.137318972929847, 0.761241990602591,  0.101439036467562  },
  { 0.11189821299995,  0.0767994186031903, 0.811302368396859  }
};

typedef struct {
  gdouble range;              /* white_ev - black_ev */
  gdouble black_ev;
  gdouble pivot_x;
  gdouble pivot_y;            /* gamma-encoded pivot output */
  gdouble slope;
  gdouble intercept;
  gdouble target_black, target_white;
  gdouble toe_tx, toe_ty, toe_power, toe_scale;
  gdouble sh_tx, sh_ty, sh_power, sh_scale;
  gdouble toe_fb_power, toe_fb_coef;
  gdouble sh_fb_power, sh_fb_coef;
  gboolean need_convex_toe, need_concave_shoulder;
  gdouble saturation;
  gdouble preserve_hue;
  gdouble exposure;
  gdouble strength;
  gdouble m_in[3][3];
  gdouble m_out[3][3];
} AgxParams;

static inline gdouble
clampd(gdouble x, gdouble lo, gdouble hi)
{
  return x < lo ? lo : (x > hi ? hi : x);
}

/* ---- sRGB 传递函数 / transfer functions ---------------------------------- */

static inline gdouble
srgb_to_lin(gdouble c)
{
  c = clampd(c, 0.0, 1.0);
  return c <= 0.04045 ? c / 12.92 : pow((c + 0.055) / 1.055, 2.4);
}

static inline gdouble
lin_to_srgb(gdouble c)
{
  c = clampd(c, 0.0, 1.0);
  return c <= 0.0031308 ? c * 12.92 : 1.055 * pow(c, 1.0 / 2.4) - 0.055;
}

/* ---- 3x3 矩阵 / matrices ------------------------------------------------- */

static void
mat3_inverse(const gdouble m[3][3], gdouble inv[3][3])
{
  gdouble a = m[0][0], b = m[0][1], c = m[0][2];
  gdouble d = m[1][0], e = m[1][1], f = m[1][2];
  gdouble g = m[2][0], h = m[2][1], i = m[2][2];
  gdouble det = a * (e * i - f * h) - b * (d * i - f * g) + c * (d * h - e * g);
  gdouble id;

  if (fabs(det) < 1e-12)
    det = det < 0 ? -1e-12 : 1e-12;
  id = 1.0 / det;

  inv[0][0] =  (e * i - f * h) * id;
  inv[0][1] = -(b * i - c * h) * id;
  inv[0][2] =  (b * f - c * e) * id;
  inv[1][0] = -(d * i - f * g) * id;
  inv[1][1] =  (a * i - c * g) * id;
  inv[1][2] = -(a * f - c * d) * id;
  inv[2][0] =  (d * h - e * g) * id;
  inv[2][1] = -(a * h - b * g) * id;
  inv[2][2] =  (a * e - b * d) * id;
}

static inline void
mat3_mul_vec(const gdouble m[3][3], const gdouble v[3], gdouble out[3])
{
  out[0] = m[0][0] * v[0] + m[0][1] * v[1] + m[0][2] * v[2];
  out[1] = m[1][0] * v[0] + m[1][1] * v[1] + m[1][2] * v[2];
  out[2] = m[2][0] * v[0] + m[2][1] * v[1] + m[2][2] * v[2];
}

/* ---- HSV（线性 RGB 上，h 归一化到 0..1）/ on linear RGB, h in 0..1 ------- */

static void
rgb_to_hsv(const gdouble rgb[3], gdouble hsv[3])
{
  gdouble r = fmax(rgb[0], 0.0), g = fmax(rgb[1], 0.0), b = fmax(rgb[2], 0.0);
  gdouble mx = fmax(r, fmax(g, b));
  gdouble mn = fmin(r, fmin(g, b));
  gdouble d = mx - mn, h = 0.0;

  if (d > AGX_EPS) {
    if (mx == r)
      h = (g - b) / d;
    else if (mx == g)
      h = 2.0 + (b - r) / d;
    else
      h = 4.0 + (r - g) / d;
    h /= 6.0;
    if (h < 0.0)
      h += 1.0;
  }
  hsv[0] = h;
  hsv[1] = mx > AGX_EPS ? d / mx : 0.0;
  hsv[2] = mx;
}

static void
hsv_to_rgb(const gdouble hsv[3], gdouble rgb[3])
{
  gdouble h = hsv[0] - floor(hsv[0]);
  gdouble s = clampd(hsv[1], 0.0, 1.0);
  gdouble v = hsv[2];
  gdouble hh = h * 6.0;
  gint i = (gint) floor(hh);
  gdouble f = hh - i;
  gdouble p = v * (1.0 - s);
  gdouble q = v * (1.0 - s * f);
  gdouble t = v * (1.0 - s * (1.0 - f));

  switch (i % 6) {
    case 0: rgb[0] = v; rgb[1] = t; rgb[2] = p; break;
    case 1: rgb[0] = q; rgb[1] = v; rgb[2] = p; break;
    case 2: rgb[0] = p; rgb[1] = v; rgb[2] = t; break;
    case 3: rgb[0] = p; rgb[1] = q; rgb[2] = v; break;
    case 4: rgb[0] = t; rgb[1] = p; rgb[2] = v; break;
    default: rgb[0] = v; rgb[1] = p; rgb[2] = q; break;
  }
}

static inline gdouble
lerp_hue(gdouble original, gdouble processed, gdouble mix)
{
  gdouble d = processed - original;
  gdouble h;

  d -= floor(d + 0.5);           /* shortest distance on the hue circle */
  h = original + (1.0 - mix) * d;
  return h - floor(h);
}

/* ---- AgX 曲线（移植自 darktable AgX 的缩放 sigmoid 形式）/ tone curve ---- */

static inline gdouble
agx_sigmoid(gdouble x, gdouble power)
{
  return x / pow(1.0 + pow(x, power), 1.0 / power);
}

static inline gdouble
agx_scaled_sigmoid(gdouble x, gdouble scale, gdouble slope, gdouble power,
                   gdouble tx, gdouble ty)
{
  return scale * agx_sigmoid(slope * (x - tx) / scale, power) + ty;
}

static gdouble
agx_scale(gdouble limit_x, gdouble limit_y, gdouble tx, gdouble ty,
          gdouble slope, gdouble power)
{
  gdouble projected = fmax(AGX_EPS, slope * fmax(AGX_EPS, limit_x - tx));
  gdouble actual = fmax(AGX_EPS, limit_y - ty);
  gdouble base = fmax(AGX_EPS, pow(actual, -power) - pow(projected, -power));

  return fmin(1e9, pow(base, -1.0 / power));
}

static inline gdouble
agx_curve(gdouble x, const AgxParams *p)
{
  gdouble r;

  if (x < p->toe_tx) {
    if (p->need_convex_toe)
      r = p->target_black + fmax(0.0, p->toe_fb_coef * pow(fmax(x, 0.0), p->toe_fb_power));
    else
      r = agx_scaled_sigmoid(x, p->toe_scale, p->slope, p->toe_power,
                             p->toe_tx, p->toe_ty);
  } else if (x <= p->sh_tx) {
    r = p->slope * x + p->intercept;
  } else {
    if (p->need_concave_shoulder)
      r = p->target_white - fmax(0.0, p->sh_fb_coef * pow(fmax(1.0 - x, 0.0), p->sh_fb_power));
    else
      r = agx_scaled_sigmoid(x, p->sh_scale, p->slope, p->sh_power,
                             p->sh_tx, p->sh_ty);
  }
  return clampd(r, p->target_black, p->target_white);
}

static inline gdouble
agx_log_encode(gdouble c, const AgxParams *p)
{
  gdouble rel = fmax(AGX_EPS, c / AGX_MIDGRAY);
  gdouble v = (log2(fmax(rel, 0.0)) - p->black_ev) / p->range;

  return clampd(v, 0.0, 1.0);
}

/* 由属性算出整条曲线的常数（每个 process() 一次）。 */
static void
agx_params_init(AgxParams *p,
                gdouble exposure, gdouble white_ev, gdouble black_ev,
                gdouble contrast, gdouble toe_power, gdouble shoulder_power,
                gdouble saturation, gdouble preserve_hue, gdouble primaries,
                gdouble strength)
{
  gdouble k, ramp;

  white_ev = clampd(white_ev, 0.5, 10.0);
  black_ev = clampd(black_ev, -16.0, -0.5);
  if (white_ev - black_ev < 0.5)
    black_ev = white_ev - 0.5;

  p->range = white_ev - black_ev;
  p->black_ev = black_ev;
  p->exposure = clampd(exposure, -6.0, 6.0);
  p->saturation = clampd(saturation, 0.0, 3.0);
  p->preserve_hue = clampd(preserve_hue, 0.0, 1.0);
  p->strength = clampd(strength, 0.0, 1.0);

  p->pivot_x = clampd(-black_ev / p->range, AGX_EPS, 1.0 - AGX_EPS);
  p->pivot_y = pow(AGX_PIVOT_OUT, 1.0 / AGX_GAMMA);
  p->target_black = 0.0;
  p->target_white = 1.0;

  /* 斜率：contrast 以 16.5 EV 的 AgX 默认范围为基准换算到当前范围，
   * gamma 固定 2.2 时它与 darktable 的 gamma 补偿值相同。 */
  p->slope = fmax(0.01, clampd(contrast, 0.1, 10.0) * (p->range / 16.5));

  /* toe：默认线性段从枢轴开始（linear ratio = 0） */
  p->toe_power = fmax(0.5, toe_power);
  p->toe_tx = p->pivot_x;
  p->toe_ty = p->pivot_y;
  p->toe_scale = -agx_scale(1.0, 1.0 - p->target_black,
                            1.0 - p->toe_tx, 1.0 - p->toe_ty,
                            p->slope, p->toe_power);
  ramp = fmax(AGX_EPS, p->toe_ty - p->target_black);
  p->need_convex_toe = (ramp / p->toe_tx) > p->slope;
  p->toe_fb_power = p->slope * p->toe_tx / ramp;
  p->toe_fb_coef = ramp / pow(p->toe_tx, p->toe_fb_power);

  /* shoulder */
  p->sh_power = fmax(0.5, shoulder_power);
  p->sh_tx = p->pivot_x;
  p->sh_ty = p->pivot_y;
  p->sh_scale = agx_scale(1.0, p->target_white,
                          p->sh_tx, p->sh_ty, p->slope, p->sh_power);
  ramp = fmax(AGX_EPS, p->target_white - p->sh_ty);
  p->need_concave_shoulder = (ramp / (1.0 - p->sh_tx)) > p->slope;
  p->sh_fb_power = p->slope * (1.0 - p->sh_tx) / ramp;
  p->sh_fb_coef = ramp / pow(1.0 - p->sh_tx, p->sh_fb_power);

  p->intercept = p->toe_ty - p->slope * p->toe_tx;

  /* 内缩矩阵按 primaries 在单位阵与全量间插值，外扩取其逆 */
  k = clampd(primaries, 0.0, 1.0);
  for (gint r = 0; r < 3; r++)
    for (gint c = 0; c < 3; c++)
      p->m_in[r][c] = (r == c ? 1.0 : 0.0) * (1.0 - k) + k * AGX_INSET[r][c];
  mat3_inverse(p->m_in, p->m_out);
}

static inline void
agx_pixel(gdouble *rgb, const AgxParams *p)
{
  gdouble lin[3], in3[3], tmp[3], enc[3], hsv0[3];
  gdouble ex = exp2(p->exposure);
  gdouble luma;

  for (gint k = 0; k < 3; k++)
    lin[k] = srgb_to_lin(clampd(rgb[k], 0.0, 1.0)) * ex;

  mat3_mul_vec(p->m_in, lin, in3);

  if (p->preserve_hue > 0.0)
    rgb_to_hsv(in3, hsv0);

  for (gint k = 0; k < 3; k++) {
    gdouble x = agx_log_encode(in3[k], p);
    tmp[k] = agx_curve(x, p);
  }

  /* look：饱和度（在 gamma 编码域里绕亮度收放，和 darktable 一致） */
  luma = 0.2126 * tmp[0] + 0.7152 * tmp[1] + 0.0722 * tmp[2];
  for (gint k = 0; k < 3; k++)
    tmp[k] = luma + p->saturation * (tmp[k] - luma);

  /* 线性化 */
  for (gint k = 0; k < 3; k++)
    tmp[k] = pow(fmax(tmp[k], 0.0), AGX_GAMMA);

  /* 还原色相 */
  if (p->preserve_hue > 0.0) {
    gdouble hsv1[3];

    rgb_to_hsv(tmp, hsv1);
    hsv1[0] = lerp_hue(hsv0[0], hsv1[0], p->preserve_hue);
    hsv_to_rgb(hsv1, tmp);
  }

  mat3_mul_vec(p->m_out, tmp, enc);
  for (gint k = 0; k < 3; k++)
    rgb[k] = lin_to_srgb(clampd(enc[k], 0.0, 1.0));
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
  AgxParams p;
  gdouble exposure, white_ev, black_ev, contrast, toe_power, shoulder_power;
  gdouble saturation, preserve_hue, primaries, strength;
  const Babl *fmt;
  gint stride;
  gfloat *in_line, *out_line;

  if (!roi || roi->width <= 0 || roi->height <= 0)
    return TRUE;

  g_object_get(G_OBJECT(op),
               "exposure", &exposure,
               "white-ev", &white_ev,
               "black-ev", &black_ev,
               "contrast", &contrast,
               "toe-power", &toe_power,
               "shoulder-power", &shoulder_power,
               "saturation", &saturation,
               "preserve-hue", &preserve_hue,
               "primaries", &primaries,
               "strength", &strength,
               NULL);

  agx_params_init(&p, exposure, white_ev, black_ev, contrast,
                  toe_power, shoulder_power, saturation, preserve_hue,
                  primaries, strength);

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

      if (p.strength > 0.0) {
        agx_pixel(out, &p);
        for (gint k = 0; k < 3; k++)
          out[k] = src[k] + (out[k] - src[k]) * p.strength;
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
    "name",            "lb:agx",
    "title",           _("AgX Tone Mapping"),
    "description",     _("AgX-inspired tone mapping: primaries inset, log "
                         "exposure, scaled-sigmoid curve and look controls "
                         "as a live, non-destructive filter"),
    "gimp:menu-path",  "<Image>/SuperMrWang/Color/Look/AgX",
    "gimp:menu-label", _("AgX"),
    NULL);
}

#endif
