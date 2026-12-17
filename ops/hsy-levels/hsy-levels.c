/* ===========================================================================
 * SuperMrWang · GEGL 算子 / GEGL Operation
 * ---------------------------------------------------------------------------
 * id         lb:hsy-levels
 * menu       HSY Levels
 * purpose    HSY 三个分量各自设输入 / 输出黑白场与伽马
 *            Independent input/output black-white points and gamma for H, S (chroma) and Y (luma).
 * algorithm  H 与 HSV / HSL 同一个六扇区参数角，S 是裸彩度 C = max−min，
 *            Y = 0.30R + 0.59G + 0.11B（Rec.601）。逆变换是闭式的：由 H 定
 *            扇区与中间通道插值，m = Y − C·(w_max + w_mid·t) 解出黑场再铺开
 *            三个通道。H 环形映射，S/Y 线性。曲线把数据推出色域时按 sRGB 裁。
 *            Closed-form HSY: hue is the six-sector angle, S the raw chroma,
 *            Y Rec.601 luma. Hue maps around the ring; S and Y are linear.
 * type       GeglOperationFilter（需整块区域 / whole-region）
 * reference  《色点移动的基本原理及 PS 实现》附录的第四个色相类空间：
 *            Y 用 Rec.601 而不是 max，暗部与纯色的读数与 HSV 差很多
 * license    GPL-3.0-or-later，见工程根目录 LICENSE
 * ======================================================================== */

#include "config.h"
#include <glib/gi18n-lib.h>
#include <math.h>

#ifdef GEGL_PROPERTIES

property_double (h_in_black, _("H input black (deg)"), 0.0)
    description (_("Start of the hue ring: measured clockwise from here to the white point."))
    value_range (0.0, 360.0)
    ui_range (0.0, 360.0)

property_double (h_in_white, _("H input white (deg)"), 360.0)
    description (_("End of the hue ring: hues outside the main arc wrap around by the remaining arc length."))
    value_range (0.0, 360.0)
    ui_range (0.0, 360.0)

property_double (h_gamma, _("H Gamma"), 1.0)
    description (_("Hue distribution inside the main arc: >1 pushes toward black, <1 toward white."))
    value_range (0.10, 4.0)
    ui_range (0.20, 2.5)

property_double (h_out_black, _("H output black (deg)"), 0.0)
    description (_("Start of the output hue ring; the arc length follows the output black/white difference."))
    value_range (0.0, 360.0)
    ui_range (0.0, 360.0)

property_double (h_out_white, _("H output white (deg)"), 360.0)
    description (_("End of the output hue ring; coinciding with the black point is treated as a full turn (pure hue rotation)."))
    value_range (0.0, 360.0)
    ui_range (0.0, 360.0)

property_double (s_in_black, _("S input black (%)"), 0.0)
    description (_("Chroma input black: values below it are clamped to the output black point."))
    value_range (0.0, 100.0)
    ui_range (0.0, 100.0)

property_double (s_in_white, _("S input white (%)"), 100.0)
    description (_("Chroma input white: values above it are lifted to the output white point."))
    value_range (0.0, 100.0)
    ui_range (0.0, 100.0)

property_double (s_gamma, _("S Gamma"), 1.0)
    description (_("Chroma midtones: >1 lightens the midtones, <1 darkens them."))
    value_range (0.10, 4.0)
    ui_range (0.20, 2.5)

property_double (s_out_black, _("S output black (%)"), 0.0)
    description (_("Chroma output black; swap it with the output white to invert."))
    value_range (0.0, 100.0)
    ui_range (0.0, 100.0)

property_double (s_out_white, _("S output white (%)"), 100.0)
    description (_("Chroma output white."))
    value_range (0.0, 100.0)
    ui_range (0.0, 100.0)

property_double (y_in_black, _("Y input black (%)"), 0.0)
    description (_("Luma input black: values below it are clamped to the output black point."))
    value_range (0.0, 100.0)
    ui_range (0.0, 100.0)

property_double (y_in_white, _("Y input white (%)"), 100.0)
    description (_("Luma input white: values above it are lifted to the output white point."))
    value_range (0.0, 100.0)
    ui_range (0.0, 100.0)

property_double (y_gamma, _("Y Gamma"), 1.0)
    description (_("Luma midtones: >1 lightens the midtones, <1 darkens them."))
    value_range (0.10, 4.0)
    ui_range (0.20, 2.5)

property_double (y_out_black, _("Y output black (%)"), 0.0)
    description (_("Luma output black; swap it with the output white to invert."))
    value_range (0.0, 100.0)
    ui_range (0.0, 100.0)

property_double (y_out_white, _("Y output white (%)"), 100.0)
    description (_("Luma output white."))
    value_range (0.0, 100.0)
    ui_range (0.0, 100.0)

#else

#define GEGL_OP_FILTER
#define GEGL_OP_NAME     lb_hsy_levels
#define GEGL_OP_C_SOURCE hsy-levels.c
#include "gegl-op.h"
#include "color-levels.h"

/* H 用参数角、S 是裸彩度、Y 是 Rec.601；换算与 LUT 都在
 * common/color-levels.h 里，与 lb:hsy-dual / lb:hsy-compose 同一份代码。 */
static void
prepare (GeglOperation *op)
{
  gegl_operation_set_format (op, "input",  babl_format ("R'G'B'A float"));
  gegl_operation_set_format (op, "output", babl_format ("R'G'B'A float"));
}

static gboolean
process (GeglOperation       *op,
         GeglBuffer          *in_buf,
         GeglBuffer          *out_buf,
         const GeglRectangle *roi,
         gint                 level)
{
  gdouble p[3 * 5];

  g_object_get (G_OBJECT (op),
                "h-in-black",  &p[0 * 5 + LB_CL_IB],
                "h-in-white",  &p[0 * 5 + LB_CL_IW],
                "h-gamma",     &p[0 * 5 + LB_CL_G],
                "h-out-black", &p[0 * 5 + LB_CL_OB],
                "h-out-white", &p[0 * 5 + LB_CL_OW],
                "s-in-black",  &p[1 * 5 + LB_CL_IB],
                "s-in-white",  &p[1 * 5 + LB_CL_IW],
                "s-gamma",     &p[1 * 5 + LB_CL_G],
                "s-out-black", &p[1 * 5 + LB_CL_OB],
                "s-out-white", &p[1 * 5 + LB_CL_OW],
                "y-in-black",  &p[2 * 5 + LB_CL_IB],
                "y-in-white",  &p[2 * 5 + LB_CL_IW],
                "y-gamma",     &p[2 * 5 + LB_CL_G],
                "y-out-black", &p[2 * 5 + LB_CL_OB],
                "y-out-white", &p[2 * 5 + LB_CL_OW],
                 NULL);

  return lb_cl_process_hsy (in_buf, out_buf, roi, p);
}

static void
gegl_op_class_init (GeglOpClass *klass)
{
  GeglOperationClass       *oclass = GEGL_OPERATION_CLASS (klass);
  GeglOperationFilterClass *fclass = GEGL_OPERATION_FILTER_CLASS (klass);

  oclass->prepare = prepare;
  fclass->process = process;

  gegl_operation_class_set_keys (oclass,
    "name",            "lb:hsy-levels",
    "title",           _("HSY Levels"),
    "categories",      "color",
    "description",     _("Independent levels for H, S (chroma) and Y (luma) channels"),
    "gimp:menu-path",  "<Image>/SuperMrWang/Levels/HSY Levels",
    "gimp:menu-label", _("HSY Levels"),
    NULL);
}

#endif
