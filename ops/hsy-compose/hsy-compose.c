/* ===========================================================================
 * SuperMrWang · GEGL 算子 / GEGL Operation
 * ---------------------------------------------------------------------------
 * id         lb:hsy-compose
 * menu       HSY Compose
 * purpose    HSY 分量曲线工作流的合成器：把「R = 彩度、G = 亮度、
 *            B = 色相/360」的数据图还原成真实颜色
 *            Composer for the HSY component-curve workflow.
 * input      R'G'B'A float，数值是数据（lb:hsy-dual 的输出）。alpha 被忽略，
 *            输出恒不透明
 * output     R'G'B'A float，sRGB 编码值
 * algorithm  闭式逆变换，见 common/color-levels.h 的 lb_cl_hsy_to_rgb：
 *            由 H 定扇区与中间通道的插值 t，由 (C, Y) 解出黑场 m，
 *            m = Y − C·(w_max + w_mid·t)，再按扇区铺开三个通道。
 *            因为 Rec.601 三个权重之和是 1，m 与 Y 是严格一一对应，
 *            恒等往返逐位还原（实测 ≤1 码）。
 *            Closed-form inverse: luma weights sum to one, so m ↔ Y is a
 *            bijection and the identity round trip is exact.
 * type       GeglOperationFilter（逐像素，无 aux）
 * note       「R 是彩度、G 是亮度」是硬约定：本算子无法分辨输入是一张数据图
 *            还是一张普通照片。挂错地方会把照片当数据解释。
 *            The channel layout is a hard contract; feed it data, not photos.
 * license    GPL-3.0-or-later，见工程根目录 LICENSE
 * ======================================================================== */

#include "config.h"
#include <glib/gi18n-lib.h>
#include <math.h>

#ifdef GEGL_PROPERTIES

/* 无可调参数：调整在输入的那三条曲线上完成。
 * No parameters: the adjustment happens in the curves upstream. */

#else

#define GEGL_OP_FILTER
#define GEGL_OP_NAME     lb_hsy_compose
#define GEGL_OP_C_SOURCE hsy-compose.c
#include "gegl-op.h"
#include "color-levels.h"      /* lb_cl_hsy_to_rgb，与 lb:hsy-levels 同源 */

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
  const Babl *fin   = babl_format ("R'G'B'A float");
  const gint  width = roi->width;
  gfloat     *data_line;
  gint        y;

  if (width <= 0 || roi->height <= 0)
    return TRUE;

  data_line = g_new (gfloat, (gsize) width * 4);

  for (y = 0; y < roi->height; y++)
    {
      GeglRectangle row = { roi->x, roi->y + y, width, 1 };
      gint          x;

      gegl_buffer_get (in_buf, &row, 1.0, fin, data_line,
                       GEGL_AUTO_ROWSTRIDE, GEGL_ABYSS_NONE);

      for (x = 0; x < width; x++)
        {
          gfloat r, g, b;

          /* 曲线可以把数据推到 0…1 之外；lb_cl_hsy_to_rgb 自己会夹 S、Y，
           * 色相走 wrap360，黑场 m 夹在 [0, 1−C]（色域边界）。
           * Curves may push data past 0..1; the converter clamps internally. */
          lb_cl_hsy_to_rgb (data_line[x * 4 + 2] * 360.0f,   /* H */
                            data_line[x * 4 + 0],            /* S */
                            data_line[x * 4 + 1],            /* Y */
                            &r, &g, &b);

          data_line[x * 4 + 0] = r;
          data_line[x * 4 + 1] = g;
          data_line[x * 4 + 2] = b;
          data_line[x * 4 + 3] = 1.0f;
        }

      gegl_buffer_set (out_buf, &row, 0, fin, data_line, GEGL_AUTO_ROWSTRIDE);
    }

  g_free (data_line);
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
    "name",            "lb:hsy-compose",
    "title",           _("HSY Compose"),
    "categories",      "color",
    "description",     _("Turn the data image (R=S, G=Y, B=H/360) back into "
                         "real HSY colour"),
    "gimp:menu-path",  "<Image>/SuperMrWang/Curves/HSY/HSY Split Curves",
    "gimp:menu-label", _("HSY Compose"),
    NULL);
}

#endif
