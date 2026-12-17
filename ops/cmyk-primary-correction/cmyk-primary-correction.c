/* ===========================================================================
 * SuperMrWang · GEGL 算子 / GEGL Operation
 * ---------------------------------------------------------------------------
 * id         lb:cmyk-primary-correction
 * menu       CMYK Primary
 * purpose    经典图像编辑器 可选颜色：红/黄/绿/青/蓝/品红/白/中性/黑九组各自独立记忆
 *            C/M/Y/K
 *            the classic editor Selective Color: nine ranges (red, yellow, green, cyan, blue,
 *            magenta, white, neutral, black), each keeping its own C/M/Y/K
 *            values.
 * algorithm  RGB → CMYK；九组色域分别算权重，逐像素把九组偏移同时叠加，支持绝
 *            对 / 相对两种模式，灰阶不受影响
 *            RGB -> CMYK. All nine ranges are weighted per pixel and their
 *            offsets are summed simultaneously; absolute and relative modes
 *            are supported and greys are left untouched.
 * type       GeglOperationPointFilter（逐像素 / per-pixel）
 * reference  经典图像编辑器「可选颜色」(Selective Color)
 *            the classic editor Selective Color
 * license    GPL-3.0-or-later，见工程根目录 LICENSE
 *            GPL-3.0-or-later, see LICENSE at the project root
 * ======================================================================== */

#include "config.h"
#include <glib/gi18n-lib.h>
#include <math.h>

#ifdef GEGL_PROPERTIES

/* ---- 全局选项 / global options ----------------------------------------- */

property_boolean (absolute, _("Absolute Mode"), FALSE)
    description (_("the classic editor 'Absolute' checkbox: 100 means a hard +100% ink step "
                   "instead of a relative one"))

/* ---- 九组色域各自一份 C/M/Y/K / nine ranges, one set each --------------
 * 经典图像编辑器的「可选颜色」有 9 个页签，各存一套 C/M/Y/K；切换页签不会丢掉别组的
 * 数值，而且九组同时作用。这里用 36 个独立属性如实还原该行为。
 * the classic editor Selective Color keeps one C/M/Y/K set per tab: switching tabs never
 * drops another tab's values and all nine act at once. 36 separate
 * properties reproduce that faithfully.
 * 顺序与 经典图像编辑器 一致：红 / 黄 / 绿 / 青 / 蓝 / 品红 / 白 / 中性 / 黑
 * Order matches the classic editor: red, yellow, green, cyan, blue, magenta, white,
 * neutral, black.
 */

property_double (reds_cyan,    _("Reds – Cyan"),    0.0)
    value_range (-100.0, 100.0)
property_double (reds_magenta, _("Reds – Magenta"), 0.0)
    value_range (-100.0, 100.0)
property_double (reds_yellow,  _("Reds – Yellow"),  0.0)
    value_range (-100.0, 100.0)
property_double (reds_black,   _("Reds – Black"),   0.0)
    value_range (-100.0, 100.0)

property_double (yellows_cyan,    _("Yellows – Cyan"),    0.0)
    value_range (-100.0, 100.0)
property_double (yellows_magenta, _("Yellows – Magenta"), 0.0)
    value_range (-100.0, 100.0)
property_double (yellows_yellow,  _("Yellows – Yellow"),  0.0)
    value_range (-100.0, 100.0)
property_double (yellows_black,   _("Yellows – Black"),   0.0)
    value_range (-100.0, 100.0)

property_double (greens_cyan,    _("Greens – Cyan"),    0.0)
    value_range (-100.0, 100.0)
property_double (greens_magenta, _("Greens – Magenta"), 0.0)
    value_range (-100.0, 100.0)
property_double (greens_yellow,  _("Greens – Yellow"),  0.0)
    value_range (-100.0, 100.0)
property_double (greens_black,   _("Greens – Black"),   0.0)
    value_range (-100.0, 100.0)

property_double (cyans_cyan,    _("Cyans – Cyan"),    0.0)
    value_range (-100.0, 100.0)
property_double (cyans_magenta, _("Cyans – Magenta"), 0.0)
    value_range (-100.0, 100.0)
property_double (cyans_yellow,  _("Cyans – Yellow"),  0.0)
    value_range (-100.0, 100.0)
property_double (cyans_black,   _("Cyans – Black"),   0.0)
    value_range (-100.0, 100.0)

property_double (blues_cyan,    _("Blues – Cyan"),    0.0)
    value_range (-100.0, 100.0)
property_double (blues_magenta, _("Blues – Magenta"), 0.0)
    value_range (-100.0, 100.0)
property_double (blues_yellow,  _("Blues – Yellow"),  0.0)
    value_range (-100.0, 100.0)
property_double (blues_black,   _("Blues – Black"),   0.0)
    value_range (-100.0, 100.0)

property_double (magentas_cyan,    _("Magentas – Cyan"),    0.0)
    value_range (-100.0, 100.0)
property_double (magentas_magenta, _("Magentas – Magenta"), 0.0)
    value_range (-100.0, 100.0)
property_double (magentas_yellow,  _("Magentas – Yellow"),  0.0)
    value_range (-100.0, 100.0)
property_double (magentas_black,   _("Magentas – Black"),   0.0)
    value_range (-100.0, 100.0)

property_double (whites_cyan,    _("Whites – Cyan"),    0.0)
    value_range (-100.0, 100.0)
property_double (whites_magenta, _("Whites – Magenta"), 0.0)
    value_range (-100.0, 100.0)
property_double (whites_yellow,  _("Whites – Yellow"),  0.0)
    value_range (-100.0, 100.0)
property_double (whites_black,   _("Whites – Black"),   0.0)
    value_range (-100.0, 100.0)

property_double (neutrals_cyan,    _("Neutrals – Cyan"),    0.0)
    value_range (-100.0, 100.0)
property_double (neutrals_magenta, _("Neutrals – Magenta"), 0.0)
    value_range (-100.0, 100.0)
property_double (neutrals_yellow,  _("Neutrals – Yellow"),  0.0)
    value_range (-100.0, 100.0)
property_double (neutrals_black,   _("Neutrals – Black"),   0.0)
    value_range (-100.0, 100.0)

property_double (blacks_cyan,    _("Blacks – Cyan"),    0.0)
    value_range (-100.0, 100.0)
property_double (blacks_magenta, _("Blacks – Magenta"), 0.0)
    value_range (-100.0, 100.0)
property_double (blacks_yellow,  _("Blacks – Yellow"),  0.0)
    value_range (-100.0, 100.0)
property_double (blacks_black,   _("Blacks – Black"),   0.0)
    value_range (-100.0, 100.0)

#else

#define GEGL_OP_POINT_FILTER
#define GEGL_OP_NAME     lb_cmyk_primary_correction
#define GEGL_OP_C_SOURCE cmyk-primary-correction.c

#include "gegl-op.h"
#include <math.h>

/* ---- 九组色域 / the nine ranges ---------------------------------------- */

typedef enum
{
  SEC_REDS = 0,
  SEC_YELLOWS,
  SEC_GREENS,
  SEC_CYANS,
  SEC_BLUES,
  SEC_MAGENTAS,
  SEC_WHITES,
  SEC_NEUTRALS,
  SEC_BLACKS,
  SEC_COUNT
} SectionId;

/* 只留非零的分组，顺序照 SectionId
 * only the groups with a non-zero value, in SectionId order */
typedef struct
{
  gint   n;
  gint   family[SEC_COUNT];
  gfloat ink[SEC_COUNT][4];   /* 0=C 1=M 2=Y 3=K, -1..1 */
} Settings;

/* ---- 单像素 RGB 分解 / per-pixel RGB components ------------------------- */

typedef struct
{
  gfloat r, g, b;
  gfloat max_val, mid_val, min_val;
  gint   max_idx, mid_idx, min_idx;   /* 0=红 1=绿 2=蓝 */
} RgbInfo;

static inline gfloat
clampf (gfloat v, gfloat low, gfloat high)
{
  return v < low ? low : (v > high ? high : v);
}

/* 单通道修正量，对应 经典图像编辑器 的 selectiveColorChannel
 * per-channel delta, mirrors the classic editor's selectiveColorChannel.
 * c 必须已经钳到 0..1：公式的界限 -c .. 1-c 就是这么来的 */
static inline gfloat
channel_delta (gfloat c, gfloat range, gboolean is_abs,
               gfloat arg, gfloat karg)
{
  gfloat m    = is_abs ? 1.0f : (1.0f - c);
  gfloat base = ((-1.0f - arg) * karg - arg) * m;

  return clampf (base, -c, 1.0f - c) * range;
}

/* 分解像素 RGB：排序后记下 max/mid/min 和各自索引
 * sort the pixel into max/mid/min, keep the indices */
static void
split_rgb (gfloat r, gfloat g, gfloat b, RgbInfo *info)
{
  info->r = r;
  info->g = g;
  info->b = b;

  gfloat vals[3] = { r, g, b };
  gint   idxs[3] = { 0, 1, 2 };

  for (gint i = 0; i < 2; i++)
    {
      for (gint j = 0; j < 2 - i; j++)
        {
          if (vals[j] > vals[j + 1])
            {
              gfloat tv = vals[j]; vals[j] = vals[j + 1]; vals[j + 1] = tv;
              gint   ti = idxs[j]; idxs[j] = idxs[j + 1]; idxs[j + 1] = ti;
            }
        }
    }
  info->min_val = vals[0]; info->min_idx = idxs[0];
  info->mid_val = vals[1]; info->mid_idx = idxs[1];
  info->max_val = vals[2]; info->max_idx = idxs[2];
}

/* 像素落在某个色域的权重 0~1
 * weight 0..1 of this pixel for one range */
static gfloat
calc_weight_range (const RgbInfo *rgb, gint section)
{
  gfloat range = 0.0f;
  gfloat r = rgb->r, g = rgb->g, b = rgb->b;
  gfloat maxv = rgb->max_val, midv = rgb->mid_val, minv = rgb->min_val;
  gint   maxi = rgb->max_idx, mini = rgb->min_idx;

  switch (section)
  {
    case SEC_REDS:      if (maxi == 0) range = maxv - midv; break;
    case SEC_GREENS:    if (maxi == 1) range = maxv - midv; break;
    case SEC_BLUES:     if (maxi == 2) range = maxv - midv; break;

    case SEC_CYANS:     if (mini == 0) range = midv - minv; break;
    case SEC_MAGENTAS:  if (mini == 1) range = midv - minv; break;
    case SEC_YELLOWS:   if (mini == 2) range = midv - minv; break;

    case SEC_WHITES:
      if (r > 0.5f && g > 0.5f && b > 0.5f)
        range = 2.0f * minv - 1.0f;
      break;

    case SEC_BLACKS:
      if (r < 0.5f && g < 0.5f && b < 0.5f)
        range = 1.0f - 2.0f * maxv;
      break;

    case SEC_NEUTRALS:
      if (!((r == 0.0f && g == 0.0f && b == 0.0f) ||
            (r == 1.0f && g == 1.0f && b == 1.0f)))
        range = 1.0f - (fabsf (maxv - 0.5f) + fabsf (minv - 0.5f));
      break;

    default:
      range = 0.0f;
  }
  return clampf (range, 0.0f, 1.0f);
}

/* ---- 读参数：编译期直取字段，不拼字符串、不走 g_object_get ------------ */

static void
settings_get (GeglProperties *o, Settings *s)
{
  const gdouble v[SEC_COUNT][4] = {
    { o->reds_cyan,     o->reds_magenta,     o->reds_yellow,     o->reds_black     },
    { o->yellows_cyan,  o->yellows_magenta,  o->yellows_yellow,  o->yellows_black  },
    { o->greens_cyan,   o->greens_magenta,   o->greens_yellow,   o->greens_black   },
    { o->cyans_cyan,    o->cyans_magenta,    o->cyans_yellow,    o->cyans_black    },
    { o->blues_cyan,    o->blues_magenta,    o->blues_yellow,    o->blues_black    },
    { o->magentas_cyan, o->magentas_magenta, o->magentas_yellow, o->magentas_black },
    { o->whites_cyan,   o->whites_magenta,   o->whites_yellow,   o->whites_black   },
    { o->neutrals_cyan, o->neutrals_magenta, o->neutrals_yellow, o->neutrals_black },
    { o->blacks_cyan,   o->blacks_magenta,   o->blacks_yellow,   o->blacks_black   },
  };
  gint f, c;

  s->n = 0;

  for (f = 0; f < SEC_COUNT; f++)
    {
      gboolean any = FALSE;

      for (c = 0; c < 4; c++)
        if (v[f][c] != 0.0)
          any = TRUE;

      if (!any)
        continue;

      s->family[s->n] = f;
      for (c = 0; c < 4; c++)
        s->ink[s->n][c] = (gfloat) (CLAMP (v[f][c], -100.0, 100.0) / 100.0);
      s->n++;
    }
}

/* ---- 色彩空间：公式按 8bit 伽马域推导，必须拿伽马值 ------------------- */

static const Babl *
perceptual_format (GeglOperation *op)
{
  return babl_format_with_space ("R~G~B~A float",
                                 gegl_operation_get_source_space (op, "input"));
}

static void
prepare (GeglOperation *op)
{
  gegl_operation_set_format (op, "input",  perceptual_format (op));
  gegl_operation_set_format (op, "output", perceptual_format (op));
}

/* ---- 逐像素：0..1 之外的值只影响权重，原样透传 ------------------------ */

static gboolean
process (GeglOperation       *operation,
         void                *in_buf,
         void                *out_buf,
         glong                n_pixels,
         const GeglRectangle *roi,
         gint                 level)
{
  GeglProperties *o = GEGL_PROPERTIES (operation);
  const gfloat   *in = in_buf;
  gfloat         *out = out_buf;
  gboolean        absolute = o->absolute;
  Settings        s;
  glong           i;

  (void) roi;
  (void) level;

  settings_get (o, &s);

  for (i = 0; i < n_pixels; i++)
    {
      gfloat  v[3], c[3], d[3] = { 0.0f, 0.0f, 0.0f };
      RgbInfo rgb_info;
      gint    j, k;

      for (k = 0; k < 3; k++)
        {
          v[k] = isnan (in[k]) ? 0.0f : in[k];
          c[k] = clampf (v[k], 0.0f, 1.0f);
        }

      split_rgb (c[0], c[1], c[2], &rgb_info);

      for (j = 0; j < s.n; j++)
        {
          gfloat        w = calc_weight_range (&rgb_info, s.family[j]);
          const gfloat *ink;

          if (w <= 0.0f)
            continue;

          ink = s.ink[j];
          for (k = 0; k < 3; k++)
            d[k] += channel_delta (c[k], w, absolute, ink[k], ink[3]);
        }

      /* 不钳回 0..1：九组权重之和 <= 1 时结果本来就在区间内；超过的是浮点图
       * 本来就有的高光或负值，钳掉等于丢数据
       * not clamped back: with the weights summing to <= 1 the result already
       * lands in 0..1; anything beyond is a float image's own highlight or
       * negative value, and clamping would throw it away */
      out[0] = v[0] + d[0];
      out[1] = v[1] + d[1];
      out[2] = v[2] + d[2];
      out[3] = isnan (in[3]) ? 0.0f : in[3];

      in += 4;
      out += 4;
    }

  return TRUE;
}

/* 九组全零：把输入对象直接挂到输出，一个像素都不算 */
static gboolean
operation_process (GeglOperation        *operation,
                   GeglOperationContext *context,
                   const gchar          *output_prop,
                   const GeglRectangle  *result,
                   gint                  level)
{
  GeglProperties *o = GEGL_PROPERTIES (operation);
  Settings        s;

  (void) level;

  settings_get (o, &s);

  if (s.n == 0)
    {
      gpointer in = gegl_operation_context_get_object (context, "input");

      if (in)
        gegl_operation_context_take_object (context, "output",
                                           g_object_ref (G_OBJECT (in)));
      return TRUE;
    }

  return GEGL_OPERATION_CLASS (gegl_op_parent_class)->process (
    operation, context, output_prop, result,
    gegl_operation_context_get_level (context));
}

static void
gegl_op_class_init (GeglOpClass *klass)
{
  GeglOperationClass            *oclass = GEGL_OPERATION_CLASS (klass);
  GeglOperationPointFilterClass *pclass = GEGL_OPERATION_POINT_FILTER_CLASS (klass);

  oclass->prepare        = prepare;
  oclass->process        = operation_process;
  oclass->opencl_support = FALSE;
  pclass->process        = process;

  gegl_operation_class_set_keys (oclass,
    "name",            "lb:cmyk-primary-correction",
    "title",           _("CMYK Primary Correction"),
    "description",     _("the classic editor Selective Color: 9 color ranges each keep their own C/M/Y/K "
                         "and all apply at once, absolute/relative mode"),
    "gimp:menu-path",  "<Image>/SuperMrWang/Color/Look/CMYK Primary",
    "gimp:menu-label", _("CMYK Primary"),
    NULL);
}

#endif
