/* ===========================================================================
 * SuperMrWang · GEGL 算子 / GEGL Operation
 * ---------------------------------------------------------------------------
 * id         lb:lch-pull
 * menu       LCh Pull
 * purpose    按色相取值的三条偏移曲线：同一个色相，一次给出「明度偏多少、
 *            彩度乘多少、色相转多少」。曲线工具的「吸管牵引」写出来的就是
 *            这个算子的参数。
 *            Three offset curves indexed by hue: for one hue, how much to
 *            move lightness, scale chroma and rotate hue. This is what the
 *            eyedropper-pull widget writes.
 * algorithm  在 babl "CIE LCH(ab) alpha float"（D50）上，用像素自己的色相
 *            h/360 去查三条曲线（都是偏移曲线，纵轴 0.5 = 不动）：
 *
 *              L' = L + (y_L − 0.5) · 100        → ±50 L*
 *              C' = C · (1 + (y_C − 0.5) · 1.6)   → ×0.2 … ×1.8
 *              h' = wrap(h + (y_h − 0.5) · 360)   → ±180°
 *
 *            为什么跟 lb:lch-curves 不共用一个算子：那个算子三条曲线的横轴
 *            分别是 L、C、h 自己（第 i 条曲线查自己的值）；这里三条曲线的
 *            横轴都是色相。两者是不同的映射，硬塞进一个算子会让「通道 = 红」
 *            这样的既有约定失去意义。
 *            Why not reuse lb:lch-curves: there each curve's x axis is the
 *            component it maps; here every curve's x axis is hue. Different
 *            mapping, so a separate operator keeps the old one honest.
 *
 *            三个刻意的选择：
 *            ① 彩度是乘性，不是加性。加性会把 C≈0 的中性灰也加出颜色，
 *               而乘性对灰天然是零作用，不需要额外的饱和度门槛。
 *            ② 色相位移跳过中性像素（C ≤ 1e-4）：那里色相是噪声，转它只会
 *               得到随机角度。明度和彩度照常作用（C 乘任何数还是 ≈0）。
 *            ③ 明度是加性。L* 是感知均匀的，加 10 就是加 10，与当前明度
 *               无关，这正是拖「压暗 8」想要的结果。
 *            ④ 整条牵引还乘一道彩度门槛（C* < 6 不生效）。中性灰的色相是
 *               噪声，不加门槛就会随机落进某个窗口、被莫名其妙改了明度，
 *               整片背景忽明忽暗。这条是实测出来的，不是先验。
 *            ⑤ 门槛不是一个开关，是一对**参数化区间**：彩度区间 + 明度区间，
 *               每个区间带柔化宽度，两者相乘。这样「高饱和的蓝加彩度、中低
 *               饱和的蓝不动」「只压叶子的亮部、暗部别动」都不用再开第二条
 *               曲线或第二张二维表——同一个色相窗口，按彩度/明度切一刀就行。
 *               这是 darktable 用「多实例 + 参数化蒙版」解决的那件事，在这里
 *               压在算子内部，代价是两个 CLAMP。
 *               The gate is a pair of parametric ranges (chroma and lightness,
 *               each with a feather), multiplied together. That covers "only
 *               the saturated blues" and "only the bright leaves" without a
 *               2D table.
 * ------------------------------------------------------------------------ */

#include "config.h"
#include <glib/gi18n-lib.h>
#include <math.h>

#ifdef GEGL_PROPERTIES

property_string (curves, _("Curves"), "")
  description (_("Three offset curves indexed by hue, as "
                 "\"L 0,0.5 1,0.5|C 0,0.5 1,0.5|h 0,0.5 1,0.5\". On the "
                 "vertical axis 0.5 means no change: for L it spans ±50 L*, "
                 "for C it is a multiplier from 0.2 to 1.8, for h it spans "
                 "±180°. An omitted component stays unchanged. The dialog "
                 "writes this string and reads it back, so the adjustment "
                 "stays editable."))

property_double (chroma_low, _("Chroma from"), 6.0)
  value_range (0.0, 150.0)
  description (_("Chroma range the pull applies to, in C* units. The default "
                 "of 6 keeps near-neutral pixels out: their hue is numerical "
                 "noise, so a pull window would hit them at random and make "
                 "flat grey areas flicker. Raise it to leave the low-chroma "
                 "colours alone."))

property_double (chroma_high, _("Chroma to"), 150.0)
  value_range (0.0, 150.0)
  description (_("Upper end of the chroma range."))

property_double (chroma_feather, _("Chroma softness"), 5.0)
  value_range (0.0, 40.0)
  description (_("Width of the fade outside the chroma range, in C* units. "
                 "Zero gives a hard edge."))

property_double (light_low, _("Lightness from"), 0.0)
  value_range (0.0, 100.0)
  description (_("Lightness range the pull applies to, in L* units. Narrow it "
                 "to touch only the highlights or only the shadows of a hue."))

property_double (light_high, _("Lightness to"), 100.0)
  value_range (0.0, 100.0)
  description (_("Upper end of the lightness range."))

property_double (light_feather, _("Lightness softness"), 0.0)
  value_range (0.0, 40.0)
  description (_("Width of the fade outside the lightness range, in L* "
                 "units. Zero gives a hard edge."))

#else

#define GEGL_OP_FILTER
#define GEGL_OP_NAME     lb_lch_pull
#define GEGL_OP_C_SOURCE lch-pull.c
#include "gegl-op.h"

#include "curve.h"

#define LCH_L_LO    0.0f
#define LCH_L_HI  100.0f
#define LCH_H_LO    0.0f
#define LCH_H_HI  360.0f

/* 纵轴上 0.5 的一格代表多少物理量 / what one unit of the offset means */
#define PULL_L_SPAN  100.0f    /* 明度 ±50 L* */
#define PULL_C_SPAN    1.6f    /* 彩度乘数 0.2 … 1.8 */
#define PULL_H_SPAN  360.0f    /* 色相 ±180° */

/* 低于这个彩度就不动色相：那是噪声角度 / below this the hue is noise */
#define PULL_C_EPS   1e-4f

/* 彩度门槛的默认下限（C* 从 1 到 6 淡入）。
 *
 * 没有它，中性灰会被"随机改"：灰的色相是数值噪声，落在窗口里就吃到
 * 明度偏移，于是整片背景忽明忽暗、还随重算次数变化。门槛让灰彻底豁免，
 * 代价是 C* < 6 的近中性色也跟着不动——这恰恰是要的，那里彩度本来就看
 * 不出来，动了只会脏。
 * Default lower bound of the chroma gate. */
#define PULL_C_GATE  6.0f

/* 区间带：区间内为 1，两端各向 f 宽度线性淡出。
 *
 * 默认值（彩度 6…150、柔化 5）退化成原来的「C* 从 1 到 6 淡入」，所以旧结果
 * 逐字节不变——回归脚本里有一条专门对拍这个。
 * 柔化 0 时不能除零，给一个极小的分母就是硬边。
 * Band: 1 inside [lo, hi], linear ramp of width f outside. */
static inline gfloat
pull_band (gfloat v, gfloat lo, gfloat hi, gfloat f)
{
  const gfloat d = MAX (f, 1e-4f);
  const gfloat rise = CLAMP ((v - (lo - f)) / d, 0.0f, 1.0f);
  const gfloat fall = CLAMP (((hi + f) - v) / d, 0.0f, 1.0f);
  return MIN (rise, fall);
}

static const gchar *const lch_names[3] = { "L", "C", "h" };

static inline gfloat
lch_norm (gfloat v, gfloat lo, gfloat hi)
{
  return CLAMP ((v - lo) / (hi - lo), 0.0f, 1.0f);
}

/* 取曲线在色相 t 上的**纵轴读数**（0.5 = 不动）。
 *
 * 不能用 lb_curve_offset_at：那个函数返回的是「偏移之后的结果」（identity
 * 时直接返回输入值 v01），拿它再乘一次跨度就等于把偏移算了两遍。也不能直接
 * 用 lb_curve_at：它对 identity 返回 v01（普通曲线的语义是 y == x），而这里
 * identity 的含义是「零偏移」，要的是 0.5。
 * Read the curve's vertical value at hue t (0.5 = no change). Not
 * lb_curve_offset_at (it returns the shifted result, and identity means "pass
 * through"), and not lb_curve_at (identity returns the input for an ordinary
 * curve, while here identity means zero shift). */
static inline gfloat
pull_at (const LbCurve *c, gfloat t)
{
  if (c->identity)
    return 0.5f;
  return lb_curve_at (c, t);
}

static void
prepare (GeglOperation *op)
{
  gegl_operation_set_format (op, "input",  babl_format ("CIE LCH(ab) alpha float"));
  gegl_operation_set_format (op, "output", babl_format ("CIE LCH(ab) alpha float"));
}

static gboolean
process (GeglOperation       *op,
         GeglBuffer          *in_buf,
         GeglBuffer          *out_buf,
         const GeglRectangle *roi,
         gint                 level)
{
  LbCurve curves[3];
  gchar  *text = NULL;
  gdouble c_lo, c_hi, c_f, l_lo, l_hi, l_f;

  if (!roi || roi->width <= 0 || roi->height <= 0)
    return TRUE;

  /* 三条都是偏移曲线：水平中线 = 不动
   * All three are offset curves: a flat line at 0.5 means no change. */
  lb_curve_offset_default (&curves[0]);
  lb_curve_offset_default (&curves[1]);
  lb_curve_offset_default (&curves[2]);

  g_object_get (G_OBJECT (op), "curves", &text, NULL);
  lb_curve_parse_set (curves, 3, lch_names, text ? text : "");
  g_free (text);

  /* 读成 gdouble 再降到 gfloat：GEGL 的 double 属性就是 double，直接塞进
   * gfloat 变量会让 -Wfloat-conversion 报警。 */
  g_object_get (G_OBJECT (op),
                "chroma-low", &c_lo, "chroma-high", &c_hi,
                "chroma-feather", &c_f,
                "light-low", &l_lo, "light-high", &l_hi,
                "light-feather", &l_f, NULL);

  const Babl *fmt    = babl_format ("CIE LCH(ab) alpha float");
  gint        stride = roi->width * 4;
  gfloat     *in_line  = g_new (gfloat, stride);
  gfloat     *out_line = g_new (gfloat, stride);

  const gboolean flat = curves[0].identity && curves[1].identity &&
                        curves[2].identity;

  for (gint y = 0; y < roi->height; y++)
  {
    GeglRectangle row_rect = { roi->x, roi->y + y, roi->width, 1 };

    gegl_buffer_get (in_buf, &row_rect, 1.0f, fmt,
                     in_line, GEGL_AUTO_ROWSTRIDE, GEGL_ABYSS_NONE);

    if (flat)
    {
      memcpy (out_line, in_line, sizeof (gfloat) * stride);
    }
    else
    {
      for (gint x = 0; x < roi->width; x++)
      {
        gint   px = x * 4;
        gfloat L  = in_line[px + 0];
        gfloat C  = in_line[px + 1];
        gfloat h  = in_line[px + 2];
        gfloat a  = in_line[px + 3];

        if (a <= 0.0f)
        {
          out_line[px + 0] = L;
          out_line[px + 1] = C;
          out_line[px + 2] = h;
          out_line[px + 3] = 0.0f;
          continue;
        }

        /* 三条曲线共用同一个自变量：像素自己的色相
         * One shared independent variable: the pixel's own hue. */
        const gfloat t = lch_norm (h, LCH_H_LO, LCH_H_HI);

        /* 参数化门槛：彩度区间 × 明度区间，各自带柔化。默认值退化成原来的
         * 中性灰豁免，见 PULL_C_GATE。
         * Parametric gate: chroma band × lightness band. */
        const gfloat gate =
            pull_band (C, (gfloat) c_lo, (gfloat) c_hi, (gfloat) c_f) *
            pull_band (L, (gfloat) l_lo, (gfloat) l_hi, (gfloat) l_f);

        /* 整条被切掉时直接原样输出：省掉三次曲线查表，也让门槛的边界
         * 严格等于「不动」而不是「差一点点」。 */
        if (gate <= 0.0f)
        {
          out_line[px + 0] = L;
          out_line[px + 1] = C;
          out_line[px + 2] = h;
          out_line[px + 3] = a;
          continue;
        }

        const gfloat dl = (pull_at (&curves[0], t) - 0.5f) * PULL_L_SPAN
                          * gate;
        const gfloat mc = 1.0f + (pull_at (&curves[1], t) - 0.5f)
                                 * PULL_C_SPAN * gate;
        const gfloat dh = (pull_at (&curves[2], t) - 0.5f) * PULL_H_SPAN
                          * gate;

        out_line[px + 0] = CLAMP (L + dl, LCH_L_LO, LCH_L_HI);
        out_line[px + 1] = MAX (0.0f, C * mc);

        if (C > PULL_C_EPS)
        {
          gfloat nh = h + dh;
          /* 折回 0…360；用 fmodf 而不是取模运算是为了让负角度也落回来
           * Wrap into 0…360; fmodf keeps negative angles in range too. */
          nh = fmodf (nh, 360.0f);
          if (nh < 0.0f)
            nh += 360.0f;
          out_line[px + 2] = nh;
        }
        else
        {
          out_line[px + 2] = h;
        }

        out_line[px + 3] = a;
      }
    }

    gegl_buffer_set (out_buf, &row_rect, 0, fmt,
                     out_line, GEGL_AUTO_ROWSTRIDE);
  }

  g_free (in_line);
  g_free (out_line);
  return TRUE;
}

static void
gegl_op_class_init (GeglOpClass *klass)
{
  GeglOperationClass       *oclass = GEGL_OPERATION_CLASS (klass);
  GeglOperationFilterClass *fclass = GEGL_OPERATION_FILTER_CLASS (klass);

  oclass->prepare = prepare;
  fclass->process = process;

  gegl_operation_class_set_keys (oclass,
    "name",            "lb:lch-pull",
    "title",           _("LCh Pull"),
    "categories",      "color",
    "description",     _("Three offset curves indexed by hue: one look-up "
                         "gives a lightness shift, a chroma multiplier and a "
                         "hue rotation for that hue"),
    "gimp:menu-path",  "<Image>/SuperMrWang/Curves/LCh/LCh Pull",
    "gimp:menu-label", _("LCh Pull"),
    NULL);
}

#endif
