/* ===========================================================================
 * SuperMrWang · GEGL 算子 / GEGL Operation
 * ---------------------------------------------------------------------------
 * id         lb:gradient-map
 * menu       Gradient Map
 * purpose    把像素的明度映射到一条任意渐变色带上，等价于 GIMP 自带的
 *            「渐变映射」，但作为 GEGL 滤镜挂在图层上、参数存进 XCF——
 *            非破坏性、随时可改、可叠加。
 *            Maps pixel luminance through an arbitrary colour ramp, the
 *            non-destructive counterpart of GIMP's Gradient Map: a GEGL
 *            filter on the layer, parameters saved in the XCF.
 * algorithm  渐变色标串 "pos:r,g,b;pos:r,g,b;..."（pos 与 sRGB 编码通道均
 *            为 0..1）在 prepare() 里解析一次并按位置排序缓存；每个像素先
 *            按 source 取标量 t（luma = Rec.709 在 sRGB 域加权；lab = CIELAB
 *            L* 除以 100；avg = 三通道平均），reverse 时取 1-t，再在色标间线性
 *            （或 smoothstep）插值得到映射色，最后按 strength 与原像素混合。
 *            alpha 原样保留。
 * type       GeglOperationPointFilter（逐像素 / per-pixel）
 * reference  GIMP 3 自带的渐变映射 + GIMP 渐变系统
 *            GIMP 3's built-in Gradient Map + the GIMP gradient system
 * license    GPL-3.0-or-later，见工程根目录 LICENSE
 *            GPL-3.0-or-later, see LICENSE at the project root
 * ======================================================================== */

#include "config.h"
#include <glib/gi18n-lib.h>
#include <math.h>
#include <stdio.h>
#include <string.h>

#ifdef GEGL_PROPERTIES

property_string (stops, _("Colour Stops"), "")
    description (_("Colour stops as 'pos:r,g,b;pos:r,g,b;...' with position "
                   "and sRGB-encoded channels in 0..1; empty = black to white"))

property_enum (source, _("Luminance Source"), GmSource, gm_source_enum,
               GM_SOURCE_LUMA)
    description (_("How the scalar fed to the ramp is computed from RGB"))

enum_start (gm_source_enum)
  enum_value (GM_SOURCE_LUMA, "luma", N_("Luminance (Rec.709)"))
  enum_value (GM_SOURCE_LAB,  "lab",  N_("Lab L*"))
  enum_value (GM_SOURCE_AVG,  "avg",  N_("RGB average"))
enum_end (GmSource)

property_enum (interp, _("Interpolation"), GmInterp, gm_interp_enum,
               GM_INTERP_LINEAR)
    description (_("How colours are blended between two adjacent stops"))

enum_start (gm_interp_enum)
  enum_value (GM_INTERP_LINEAR, "linear", N_("Linear"))
  enum_value (GM_INTERP_SMOOTH, "smooth", N_("Smooth"))
enum_end (GmInterp)

property_boolean (reverse, _("Reverse"), FALSE)
    description (_("Map highlights to the dark end of the ramp"))

property_double (strength, _("Strength"), 1.0)
    value_range (0.0, 1.0)
    ui_range (0.0, 1.0)
    description (_("Blend the mapped colour back towards the source"))

#else

#define GEGL_OP_POINT_FILTER
#define GEGL_OP_NAME     lb_gradient_map
#define GEGL_OP_C_SOURCE gradient-map.c

#include "gegl-op.h"

/* 解析后的色标表：每个色标 4 个 double（pos, r, g, b），按 pos 升序。
 * Parsed stop table: 4 doubles per stop (pos, r, g, b), sorted by pos. */
typedef struct {
  gint    n;
  gdouble *v;
} GmStops;

static void
gm_stops_free(gpointer p)
{
  GmStops *st = p;
  if (st) {
    g_free(st->v);
    g_free(st);
  }
}

static gint
gm_stop_cmp(gconstpointer a, gconstpointer b)
{
  gdouble pa = ((const gdouble *) a)[0];
  gdouble pb = ((const gdouble *) b)[0];
  return (pa < pb) ? -1 : (pa > pb) ? 1 : 0;
}

static GmStops *
gm_stops_parse(const gchar *text)
{
  GmStops *st = g_new0(GmStops, 1);
  GArray *arr = g_array_new(FALSE, FALSE, sizeof(gdouble) * 4);

  if (text && *text) {
    gchar **parts = g_strsplit(text, ";", -1);
    for (gint i = 0; parts[i] && (gint) arr->len < 512; i++) {
      gchar *s = g_strstrip(parts[i]);
      gchar *colon, *end = NULL;
      gchar **rgb;
      gdouble pos, r, g, b;

      if (!*s)
        continue;
      colon = strchr(s, ':');
      if (!colon)
        continue;
      *colon = '\0';
      pos = g_ascii_strtod(s, &end);
      if (end == s)
        continue;
      rgb = g_strsplit(colon + 1, ",", -1);
      if (g_strv_length(rgb) == 3) {
        gchar *e1 = NULL, *e2 = NULL, *e3 = NULL;
        r = g_ascii_strtod(rgb[0], &e1);
        g = g_ascii_strtod(rgb[1], &e2);
        b = g_ascii_strtod(rgb[2], &e3);
        if (e1 != rgb[0] && e2 != rgb[1] && e3 != rgb[2]) {
          gdouble t[4] = { CLAMP(pos, 0.0, 1.0),
                           CLAMP(r, 0.0, 1.0),
                           CLAMP(g, 0.0, 1.0),
                           CLAMP(b, 0.0, 1.0) };
          g_array_append_vals(arr, t, 1);
        }
      }
      g_strfreev(rgb);
    }
    g_strfreev(parts);
  }

  /* 没有色标（或全解析失败）→ 默认黑白渐变，和 GIMP 自带渐变映射一致。
   * No stops (or all unparsable) -> default black-to-white, same as GIMP's
   * built-in gradient map. */
  if (arr->len == 0) {
    gdouble d[2][4] = { { 0.0, 0.0, 0.0, 0.0 },
                        { 1.0, 1.0, 1.0, 1.0 } };
    g_array_append_vals(arr, d, 2);
  }

  g_array_sort(arr, gm_stop_cmp);
  /* GArray 的 len 是「元素个数」（每个元素 4 个 double），不是 double 数。
   * GArray's len counts elements (4 doubles each), not doubles. */
  st->n = (gint) arr->len;
  st->v = g_new(gdouble, arr->len * 4);
  memcpy(st->v, arr->data, arr->len * sizeof(gdouble) * 4);
  g_array_free(arr, TRUE);
  return st;
}

/* 在色标间求值。t 会被钳到 0..1；相邻色标位置相同按阶跃处理（取后者）。
 * Evaluate the ramp at t. Equal positions behave as a hard step (later stop
 * wins). */
static inline void
gm_eval(const GmStops *st, gdouble t, gboolean smooth,
        gdouble *r, gdouble *g, gdouble *b)
{
  const gdouble *v;
  gint last, lo, hi;

  if (!st || st->n <= 0) {
    *r = *g = *b = CLAMP(t, 0.0, 1.0);
    return;
  }

  t = CLAMP(t, 0.0, 1.0);
  v = st->v;
  last = st->n - 1;

  if (t <= v[0]) {
    *r = v[1]; *g = v[2]; *b = v[3];
    return;
  }
  if (t >= v[4 * last]) {
    *r = v[4 * last + 1];
    *g = v[4 * last + 2];
    *b = v[4 * last + 3];
    return;
  }

  lo = 0;
  hi = last;
  while (hi - lo > 1) {
    gint mid = (lo + hi) >> 1;
    if (v[4 * mid] <= t)
      lo = mid;
    else
      hi = mid;
  }

  {
    gdouble p0 = v[4 * lo];
    gdouble p1 = v[4 * hi];
    gdouble u = (p1 > p0) ? (t - p0) / (p1 - p0) : 1.0;
    gint a = 4 * lo;
    gint c = 4 * hi;

    if (smooth)
      u = u * u * (3.0 - 2.0 * u);
    *r = v[a + 1] + (v[c + 1] - v[a + 1]) * u;
    *g = v[a + 2] + (v[c + 2] - v[a + 2]) * u;
    *b = v[a + 3] + (v[c + 3] - v[a + 3]) * u;
  }
}

static inline gdouble
srgb_to_linear(gdouble c)
{
  return (c <= 0.04045) ? c / 12.92 : pow((c + 0.055) / 1.055, 2.4);
}

/* CIELAB L* 除以 100（D65 白点，从 sRGB 编码值出发）
 * CIELAB L* / 100 from an sRGB-encoded triple. */
static inline gdouble
lab_lightness(gdouble r, gdouble g, gdouble b)
{
  gdouble R = srgb_to_linear(r);
  gdouble G = srgb_to_linear(g);
  gdouble B = srgb_to_linear(b);
  gdouble Y = 0.2126729 * R + 0.7151522 * G + 0.0721750 * B;
  const gdouble e = 216.0 / 24389.0;   /* (6/29)^3 */
  const gdouble k = 24389.0 / 27.0;
  gdouble fy = (Y > e) ? cbrt(Y) : (k * Y + 16.0) / 116.0;
  return CLAMP((116.0 * fy - 16.0) / 100.0, 0.0, 1.0);
}

/* 感知（非线性）格式：亮度公式按 sRGB 伽马域推导，必须拿伽马值。
 * Perceptual (non-linear) format: the luminance maths assumes sRGB-encoded
 * values, so babl must not hand us linear light. */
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
  gint source, interp;
  gboolean reverse;
  gdouble strength;
  gchar *text = NULL;
  GmStops *stops;
  const Babl *fmt;
  gint stride;
  gfloat *in_line, *out_line;

  if (!roi || roi->width <= 0 || roi->height <= 0)
    return TRUE;

  /* 色标串在 process() 里读并解析成局部表：每个 tile 一次，几微秒；不用
   * 跨线程共享的缓存，属性改了立即生效。lch-pull 的 curves 也是这么做的。
   * Parse the stops string per call into a local table (no shared cache
   * across GEGL's worker threads; property changes apply immediately). */
  g_object_get(G_OBJECT(op), "stops", &text, NULL);
  stops = gm_stops_parse(text);
  g_free(text);

  g_object_get(G_OBJECT(op),
               "source", &source,
               "interp", &interp,
               "reverse", &reverse,
               "strength", &strength,
               NULL);

  fmt = perceptual_format(op);
  strength = CLAMP(strength, 0.0, 1.0);

  stride = roi->width * 4;
  in_line  = g_new(gfloat, stride);
  out_line = g_new(gfloat, stride);

  for (gint y = 0; y < roi->height; y++) {
    GeglRectangle row = { roi->x, roi->y + y, roi->width, 1 };
    gegl_buffer_get(in_buf, &row, 1.0f, fmt, in_line,
                    GEGL_AUTO_ROWSTRIDE, GEGL_ABYSS_NONE);

    for (gint x = 0; x < roi->width; x++) {
      gint p = x * 4;
      gfloat r = in_line[p + 0];
      gfloat g = in_line[p + 1];
      gfloat b = in_line[p + 2];
      gfloat a = in_line[p + 3];
      gdouble t, mr, mg, mb;

      if (source == GM_SOURCE_LAB)
        t = lab_lightness(r, g, b);
      else if (source == GM_SOURCE_AVG)
        t = (r + g + b) / 3.0;
      else
        t = 0.2126 * r + 0.7152 * g + 0.0722 * b;

      if (reverse)
        t = 1.0 - t;

      gm_eval(stops, t, interp == GM_INTERP_SMOOTH, &mr, &mg, &mb);

      out_line[p + 0] = (gfloat) (r + (mr - r) * strength);
      out_line[p + 1] = (gfloat) (g + (mg - g) * strength);
      out_line[p + 2] = (gfloat) (b + (mb - b) * strength);
      out_line[p + 3] = a;
    }

    gegl_buffer_set(out_buf, &row, 0, fmt, out_line, GEGL_AUTO_ROWSTRIDE);
  }

  g_free(in_line);
  g_free(out_line);
  gm_stops_free(stops);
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
    "name",            "lb:gradient-map",
    "title",           _("Gradient Map"),
    "description",     _("Map luminance through an arbitrary colour ramp "
                         "(gradient) as a live, non-destructive filter"),
    "gimp:menu-path",  "<Image>/SuperMrWang/Color/Look/Gradient Map",
    "gimp:menu-label", _("Gradient Map"),
    NULL);
}

#endif
