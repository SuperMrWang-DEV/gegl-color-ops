/* ===========================================================================
 * SuperMrWang · GEGL 算子 / GEGL Operation
 * ---------------------------------------------------------------------------
 * id         lb:hsy-dual
 * menu       HSY Dual Extract
 * purpose    HSY 分量曲线工作流的提取器：把一张图拆成「R = 彩度、G = 亮度、
 *            B = 色相/360」的数据图，一张图同时携带三个分量
 *            Extractor for the HSY component-curve workflow: turns an image
 *            into a data image with R = chroma, G = luma, B = hue/360.
 * input      R'G'B'A float（滤镜栈的编码域缓冲）
 * output     R'G'B'A float，数值是数据不是颜色；alpha 恒为 1
 * algorithm  H 与 HSV / HSL 用同一个六扇区参数角，S 就是裸彩度 C = max−min，
 *            Y = 0.30R + 0.59G + 0.11B（Rec.601）。换算在
 *            common/color-levels.h 的 lb_cl_rgb_to_hsy 里，与 lb:hsy-levels、
 *            lb:component-observe 的 HSY 那一列同一份代码。
 *            Same six-sector hue as HSV, S is the raw chroma, Y is Rec.601.
 * type       GeglOperationFilter（逐像素，无 aux）
 * note       为什么 Y 要单列：HSV 的 V = max 只关心最亮的那个通道，一片
 *            100% 红和一片 100% 黄在 V 上完全一样；Y 是加权和，黄比红亮。
 *            这两者在观察和调色上是两件事，所以 HSY 的曲线和 HSV 的曲线
 *            不通用。彩度 S 也是裸值，不像 HSV 的 S = C/V 会被 V 除一遍。
 *            V = max ignores how bright the colour is; Y does not.
 * license    GPL-3.0-or-later，见工程根目录 LICENSE
 * ======================================================================== */

#include "config.h"
#include <glib/gi18n-lib.h>
#include <math.h>

#ifdef GEGL_PROPERTIES

/* 无可调参数：本算子只做重排，所有调整都在后续的曲线里。
 * No parameters: the adjustment happens in the curves that follow. */

#else

#define GEGL_OP_FILTER
#define GEGL_OP_NAME     lb_hsy_dual
#define GEGL_OP_C_SOURCE hsy-dual.c
#include "gegl-op.h"
#include "color-levels.h"      /* lb_cl_rgb_to_hsy，与 lb:hsy-levels 同源 */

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
  gfloat     *in_line;
  gint        y;

  if (width <= 0 || roi->height <= 0)
    return TRUE;

  in_line = g_new (gfloat, (gsize) width * 4);

  for (y = 0; y < roi->height; y++)
    {
      GeglRectangle row = { roi->x, roi->y + y, width, 1 };
      gint          x;

      gegl_buffer_get (in_buf, &row, 1.0, fin, in_line,
                       GEGL_AUTO_ROWSTRIDE, GEGL_ABYSS_NONE);

      for (x = 0; x < width; x++)
        {
          gfloat h, s, yy;

          lb_cl_rgb_to_hsy (in_line[x * 4 + 0], in_line[x * 4 + 1],
                            in_line[x * 4 + 2], &h, &s, &yy);

          in_line[x * 4 + 0] = s;                 /* 彩度   */
          in_line[x * 4 + 1] = yy;                /* 亮度   */
          in_line[x * 4 + 2] = h / 360.0f;        /* 色相   */
          in_line[x * 4 + 3] = 1.0f;              /* 分量层一律不透明 */
        }

      gegl_buffer_set (out_buf, &row, 0, fin, in_line, GEGL_AUTO_ROWSTRIDE);
    }

  g_free (in_line);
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
    "name",            "lb:hsy-dual",
    "title",           _("HSY Dual Extract"),
    "categories",      "color",
    "description",     _("Pack HSY chroma, luma and hue into one data image "
                         "(R=S, G=Y, B=H/360) for curve editing"),
    "gimp:menu-path",  "<Image>/SuperMrWang/Curves/HSY/HSY Split Curves",
    "gimp:menu-label", _("HSY Dual Extract"),
    NULL);
}

#endif
