/* ===========================================================================
 * SuperMrWang · GEGL 算子 / GEGL Operation
 * ---------------------------------------------------------------------------
 * id         lb:replace-color
 * menu       替换颜色 / Replace Color
 * purpose    复刻 Photoshop「替换颜色」：先按取样颜色的相似度（模糊度）圈出
 *            一片颜色，再只对这片颜色做色相 / 饱和度 / 明度调整。和
 *            「色相/饱和度」的固定八段不同，这里选区的中心是任意取样色，
 *            边缘由模糊度决定软过渡。做成非破坏的活滤镜。
 *            Photoshop-style Replace Color: build a soft selection around an
 *            arbitrary sampled colour (fuzziness) and shift hue / saturation /
 *            lightness only inside that selection.
 * algorithm  1. 取样色与像素都先按 sRGB EOTF 解码、转 XYZ(D65) 再转 CIELAB，
 *               在 Lab 里算 ΔE76 距离（感知均匀，灰阶也适用）。
 *            2. 模糊度 f∈[0,200] 映射成半径 tol = 2 + 0.40·f（Lab 单位），
 *               内半径 inner = 0.30·tol：d ≤ inner 全选，inner…tol 之间用
 *               smoothstep 软过渡，d ≥ tol 不选。f=0 时只选中几乎同色的像素。
 *            3. 选中权重 w 内的像素转 HSL：h += hue/360（环绕）、
 *               s *= (1 + saturation/100)（钳 0..1）、
 *               l 向白（lightness>0）或向黑（<0）按比例移动
 *               l += (lightness/100)·(1−l) 或 ·l。
 *            4. 按 w·strength 与原像素线性混合；alpha 原样保留。
 *            hue/sat/light 全为 0 时输出逐字节等于输入。
 * type       GeglOperationPointFilter（逐像素 / per-pixel）
 * reference  Photoshop Image → Adjustments → Replace Color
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

property_double (sample_g, _("Sample colour green"), 0.30)
    value_range (0.0, 1.0)
    description (_("Green of the sampled colour, sRGB-encoded (0..1)"))

property_double (sample_b, _("Sample colour blue"), 0.25)
    value_range (0.0, 1.0)
    description (_("Blue of the sampled colour, sRGB-encoded (0..1)"))

property_double (fuzziness, _("Fuzziness"), 40.0)
    value_range (0.0, 200.0)
    description (_("How far from the sampled colour the selection reaches "
                   "(0 = only near-identical colours, 200 = very wide)"))

property_double (hue, _("Hue shift (degrees)"), 0.0)
    value_range (-180.0, 180.0)
    description (_("Rotate the hue of the selected colours, in degrees"))

property_double (saturation, _("Saturation"), 0.0)
    value_range (-100.0, 100.0)
    description (_("Scale saturation of the selected colours (-100 = grey, "
                   "+100 = double)"))

property_double (lightness, _("Lightness"), 0.0)
    value_range (-100.0, 100.0)
    description (_("Move lightness of the selected colours towards black "
                   "(-100) or white (+100)"))

property_double (strength, _("Strength"), 1.0)
    value_range (0.0, 1.0)
    description (_("Blend the replacement back towards the source"))

#else

#define GEGL_OP_POINT_FILTER
#define GEGL_OP_NAME     lb_replace_color
#define GEGL_OP_C_SOURCE replace-color.c

#include "gegl-op.h"

#define RC_EPS 1e-7

typedef struct {
  gdouble lab[3];        /* 取样色的 Lab / sample in Lab */
  gdouble tol;           /* 外半径 / outer radius in Lab units */
  gdouble inner;         /* 内半径 / full-weight radius */
  gdouble hue_shift;     /* 0..1 色相环上的偏移 / fraction of a turn */
  gdouble sat_scale;     /* 1 + saturation/100 */
  gdouble light;         /* -1..1 */
  gdouble strength;
} RcParams;

static inline gdouble
clampd(gdouble x, gdouble lo, gdouble hi)
{
  return x < lo ? lo : (x > hi ? hi : x);
}

static inline gdouble
srgb_to_lin(gdouble c)
{
  c = clampd(c, 0.0, 1.0);
  return c <= 0.04045 ? c / 12.92 : pow((c + 0.055) / 1.055, 2.4);
}

/* sRGB(0..1, 感知编码) → CIELAB D65 */
static void
rgb_to_lab(const gdouble rgb[3], gdouble lab[3])
{
  const gdouble r = srgb_to_lin(rgb[0]);
  const gdouble g = srgb_to_lin(rgb[1]);
  const gdouble b = srgb_to_lin(rgb[2]);

  const gdouble X = 0.4124564 * r + 0.3575761 * g + 0.1804375 * b;
  const gdouble Y = 0.2126729 * r + 0.7151522 * g + 0.0721750 * b;
  const gdouble Z = 0.0193339 * r + 0.1191920 * g + 0.9503041 * b;

  const gdouble xn = 0.95047, yn = 1.0, zn = 1.08883;
  const gdouble e = 216.0 / 24389.0;   /* (6/29)^3 */
  const gdouble k = 841.0 / 108.0;     /* 1/(3*(6/29)^2) */

  gdouble fx = X / xn, fy = Y / yn, fz = Z / zn;
  fx = fx > e ? cbrt(fx) : k * fx + 4.0 / 29.0;
  fy = fy > e ? cbrt(fy) : k * fy + 4.0 / 29.0;
  fz = fz > e ? cbrt(fz) : k * fz + 4.0 / 29.0;

  lab[0] = 116.0 * fy - 16.0;
  lab[1] = 500.0 * (fx - fy);
  lab[2] = 200.0 * (fy - fz);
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

  if (d > RC_EPS) {
    const gdouble den = 1.0 - fabs(2.0 * l - 1.0);
    s = den > RC_EPS ? d / den : 0.0;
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

  if (s <= RC_EPS) {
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
rc_params_init(RcParams *p, const gdouble sample[3], gdouble fuzziness,
               gdouble hue, gdouble saturation, gdouble lightness,
               gdouble strength)
{
  gdouble s[3] = { clampd(sample[0], 0.0, 1.0),
                   clampd(sample[1], 0.0, 1.0),
                   clampd(sample[2], 0.0, 1.0) };

  rgb_to_lab(s, p->lab);
  p->tol = 2.0 + 0.40 * clampd(fuzziness, 0.0, 200.0);
  p->inner = 0.30 * p->tol;
  p->hue_shift = clampd(hue, -180.0, 180.0) / 360.0;
  p->sat_scale = 1.0 + clampd(saturation, -100.0, 100.0) / 100.0;
  p->light = clampd(lightness, -100.0, 100.0) / 100.0;
  p->strength = clampd(strength, 0.0, 1.0);
}

/* 选区权重：inner 内 1，tol 外 0，中间 smoothstep。 */
static inline gdouble
rc_weight(const RcParams *p, const gdouble lab[3])
{
  const gdouble dl = lab[0] - p->lab[0];
  const gdouble da = lab[1] - p->lab[1];
  const gdouble db = lab[2] - p->lab[2];
  const gdouble d = sqrt(dl * dl + da * da + db * db);

  if (d <= p->inner)
    return 1.0;
  if (d >= p->tol)
    return 0.0;
  {
    const gdouble t = (d - p->inner) / (p->tol - p->inner);
    return 1.0 - t * t * (3.0 - 2.0 * t);
  }
}

/* 单个像素：src 为 sRGB 0..1，out 写回替换后的 sRGB 0..1。 */
static void
rc_pixel(const RcParams *p, const gdouble src[3], gdouble out[3])
{
  gdouble lab[3], w, hsl[3], adj[3], k;

  rgb_to_lab(src, lab);
  w = rc_weight(p, lab);
  k = w * p->strength;
  if (k <= 0.0) {
    out[0] = src[0]; out[1] = src[1]; out[2] = src[2];
    return;
  }

  rgb_to_hsl(src, hsl);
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
  RcParams p;
  gdouble sr, sg, sb, fuzziness, hue, saturation, lightness, strength;
  const Babl *fmt;
  gint stride;
  gfloat *in_line, *out_line;

  if (!roi || roi->width <= 0 || roi->height <= 0)
    return TRUE;

  g_object_get(G_OBJECT(op),
               "sample-r", &sr,
               "sample-g", &sg,
               "sample-b", &sb,
               "fuzziness", &fuzziness,
               "hue", &hue,
               "saturation", &saturation,
               "lightness", &lightness,
               "strength", &strength,
               NULL);

  {
    gdouble sample[3] = { sr, sg, sb };
    rc_params_init(&p, sample, fuzziness, hue, saturation, lightness,
                   strength);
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

      if (p.strength > 0.0) {
        rc_pixel(&p, src, out);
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
    "name",            "lb:replace-color",
    "title",           _("Replace Color"),
    "description",     _("Photoshop-style Replace Color: a soft Lab selection "
                         "around a sampled colour (fuzziness) with hue, "
                         "saturation and lightness shifts, as a live filter"),
    "gimp:menu-path",  "<Image>/SuperMrWang/Color/Grade/Replace Color",
    "gimp:menu-label", _("Replace Color"),
    NULL);
}

#endif
