/* ===========================================================================
 * SuperMrWang · GEGL 算子 / GEGL Operation
 * ---------------------------------------------------------------------------
 * id         lb:hsy-curves
 * menu       HSY Curves
 * purpose    HSY 三通道各自一条曲线（色相用偏移曲线），直接计算
 *            One curve per HSY component; hue uses an offset curve, computed
 *            directly in RGB.
 * algorithm  babl 没有 HSY，算子在 R'G'B'A float 上逐像素直接算：
 *            RGB → HSY（H 六扇区参数角，S = max − min 裸彩度，Y = 0.30R +
 *            0.59G + 0.11B）→ 三条曲线查表（H 走偏移曲线，S / Y 线性）→
 *            HSY → RGB。转换复用 common/color-levels.h 的 lb_cl_rgb_to_hsy /
 *            lb_cl_hsy_to_rgb，与 lb:hsy-levels 同一套口径。
 *            babl has no HSY, so this op converts per pixel on R'G'B'A float
 *            using the same lb_cl_rgb_to_hsy / lb_cl_hsy_to_rgb as
 *            lb:hsy-levels, applies the three curves and converts back.
 * note       彩度为 0（无彩色）的像素色相无意义，色相曲线不作用在它们身上。
 *            Hue is meaningless at zero chroma, so the hue curve skips those
 *            pixels.
 * type       GeglOperationFilter（需整块区域 / whole-region）
 * license    GPL-3.0-or-later，见工程根目录 LICENSE
 *            GPL-3.0-or-later, see LICENSE at the project root
 * ======================================================================== */

#include "config.h"
#include <glib/gi18n-lib.h>
#include <math.h>

#ifdef GEGL_PROPERTIES

property_string (curves, _("Curves"), "")
  description (_("Control points for the H, S and Y components, as "
                 "\"H 0,0.5 1,0.5|S 0,0 0.5,0.55 1,1|Y 0,0 1,1\". "
                 "The hue curve is an offset curve: 0.5 on the vertical axis "
                 "means no shift. An omitted component stays unchanged. The "
                 "interactive dialog writes this string and reads it back, so "
                 "the adjustment stays editable."))

#else

#define GEGL_OP_FILTER
#define GEGL_OP_NAME     lb_hsy_curves
#define GEGL_OP_C_SOURCE hsy-curves.c
#include "gegl-op.h"

#include "curve.h"
#include "color-levels.h"

static const gchar *const hsy_names[3] = { "H", "S", "Y" };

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
  LbCurve curves[3];
  gchar  *text = NULL;

  if (!roi || roi->width <= 0 || roi->height <= 0)
    return TRUE;

  /* 数组顺序是 H / S / Y：色相走偏移曲线，另外两条是普通曲线
   * The array is ordered H / S / Y: hue uses an offset curve. */
  lb_curve_offset_default (&curves[0]);
  lb_curve_identity (&curves[1]);
  lb_curve_identity (&curves[2]);

  g_object_get (G_OBJECT (op), "curves", &text, NULL);
  lb_curve_parse_set (curves, 3, hsy_names, text ? text : "");
  g_free (text);

  const Babl *fmt    = babl_format ("R'G'B'A float");
  gint        stride = roi->width * 4;
  gfloat     *in_line  = g_new (gfloat, stride);
  gfloat     *out_line = g_new (gfloat, stride);

  for (gint y = 0; y < roi->height; y++)
  {
    GeglRectangle row_rect = { roi->x, roi->y + y, roi->width, 1 };

    gegl_buffer_get (in_buf, &row_rect, 1.0f, fmt,
                     in_line, GEGL_AUTO_ROWSTRIDE, GEGL_ABYSS_NONE);

    if (curves[0].identity && curves[1].identity && curves[2].identity)
    {
      memcpy (out_line, in_line, sizeof (gfloat) * stride);
    }
    else
    {
      for (gint x = 0; x < roi->width; x++)
      {
        gint   px = x * 4;
        gfloat a  = in_line[px + 3];
        gfloat h, s, yy, r, g, b;

        if (a <= 0.0f)
        {
          out_line[px + 0] = in_line[px + 0];
          out_line[px + 1] = in_line[px + 1];
          out_line[px + 2] = in_line[px + 2];
          out_line[px + 3] = 0.0f;
          continue;
        }

        lb_cl_rgb_to_hsy (in_line[px + 0], in_line[px + 1], in_line[px + 2],
                          &h, &s, &yy);

        /* 无彩色（S=0）没有色相，别给它随机换一个角
         * Grey has no hue; do not hand it a random angle. */
        if (s > 1e-4f)
          h = lb_curve_offset_at (&curves[0], h / 360.0f) * 360.0f;
        s  = lb_curve_at (&curves[1], CLAMP (s, 0.0f, 1.0f));
        yy = lb_curve_at (&curves[2], CLAMP (yy, 0.0f, 1.0f));

        lb_cl_hsy_to_rgb (h, s, yy, &r, &g, &b);

        out_line[px + 0] = r;
        out_line[px + 1] = g;
        out_line[px + 2] = b;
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
    "name",            "lb:hsy-curves",
    "title",           _("HSY Curves"),
    "categories",      "color",
    "description",     _("Free-form curves for hue, chroma and Rec.601 luma, "
                         "computed directly in RGB; the hue curve shifts the "
                         "ring without a seam"),
    "gimp:menu-path",  "<Image>/SuperMrWang/Curves/HSY/HSY Curves",
    "gimp:menu-label", _("HSY Curves"),
    NULL);
}

#endif
