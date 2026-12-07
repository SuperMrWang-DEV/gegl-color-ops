/* ===========================================================================
 * SuperMrWang · GEGL 算子 / GEGL Operation
 * ---------------------------------------------------------------------------
 * id         lb:min-mid-max
 * menu       Min / Mid / Max
 * purpose    把每个像素的三个通道按大小排成 max / mid / min 三段，输出其中一段，
 *            或输出两段加权之和。黑白调整图层那套「三段分解」的通用原语。
 *            Sort each pixel's three channels into max / mid / min and emit one
 *            of the three segments, or a weighted sum of the two gaps. This is
 *            the general primitive behind the Black & White decomposition.
 * algorithm  排序后 gray = min + (mid-min)·w1 + (max-mid)·w2，逐像素，无邻域。
 *            w1=w2=1 → max（= HSV 的 V）；w1=w2=0.5 → (max+min)/2（= HSL 的 L）；
 *            w1=w2=0 → min。四个中间量都能单独取出（见 mode）。
 *            After sorting, gray = min + (mid-min)·w1 + (max-mid)·w2, per pixel
 *            with no neighbourhood. w1=w2=1 gives max (= HSV V), w1=w2=0.5
 *            gives (max+min)/2 (= HSL L), w1=w2=0 gives min. Each intermediate
 *            quantity can also be read out on its own via mode.
 * note       不是 lb:max-min —— 那个吃两张图取大取小（变亮/变暗），这个只吃
 *            单张图、在像素内部对三个通道排序。名字相似，用途无关。
 *            NOT lb:max-min: that one takes two images and picks per pixel
 *            (lighten/darken). This one takes one image and sorts the three
 *            channels inside a pixel. Similar name, unrelated job.
 * type       GeglOperationPointFilter（逐像素 / per-pixel）
 * reference  R、G、B 排序后按段加权（等价于 HSV 的 V、HSL 的 L 之间的一条轴）
 *            Sorted-channel weighting; a single axis spanning HSV V and HSL L
 * license    GPL-3.0-or-later，见工程根目录 LICENSE
 *            GPL-3.0-or-later, see LICENSE at the project root
 * ======================================================================== */

#include "config.h"
#include <glib/gi18n-lib.h>
#include <math.h>

#ifdef GEGL_PROPERTIES

/* 输出哪一段。value 就是 max，单独留一个名字，是因为它是最常用的那个
 * （HSV 的明度、屏幕混合的 V）。
 * Which segment to emit. `value` is just max under another name — it keeps its
 * own entry because it is the one people reach for (HSV value, screen blending). */
enum_start (lb_mmm_mode)
  enum_value (LB_MMM_VALUE, "value", "Value (max)")
  enum_value (LB_MMM_MIN,   "min",   "Minimum")
  enum_value (LB_MMM_MID,   "mid",   "Middle")
  enum_value (LB_MMM_SPAN,  "span",  "Span (max-min)")
  enum_value (LB_MMM_MIX,   "mix",   "Weighted mix")
enum_end (LbMmmMode)

property_enum (mode, _("Output"), LbMmmMode, lb_mmm_mode, LB_MMM_VALUE)
  description (_("Which segment of the sorted channels to output: the maximum, "
                 "the minimum, the middle value, the span between max and min, "
                 "or a weighted mix of the two gaps."))

/* 两个系数只在 mix 模式下生效。-2..3 与黑白插件的滑块同量程：负值是让该段反向
 * 贡献（压低而不是抬高），超过 1 是放大。
 * The two weights only apply in mix mode. The -2..3 range matches the Black &
 * White sliders: negative reverses a segment's contribution, above 1 amplifies. */
property_double (w_mid_min, _("Mid - min weight"), 0.5)
  value_range (-2.0, 3.0)
  ui_range (-2.0, 2.0)
  ui_steps (0.01, 0.1)
  description (_("Weight of the (mid - min) gap in mix mode. 0.5 with the other "
                 "weight also 0.5 gives (max + min) / 2, which is HSL lightness."))

property_double (w_max_mid, _("Max - mid weight"), 0.5)
  value_range (-2.0, 3.0)
  ui_range (-2.0, 2.0)
  ui_steps (0.01, 0.1)
  description (_("Weight of the (max - mid) gap in mix mode. 1.0 with the other "
                 "weight also 1.0 gives max, which is HSV value."))

#else

#define GEGL_OP_POINT_FILTER
#define GEGL_OP_NAME     lb_min_mid_max
#define GEGL_OP_C_SOURCE min-mid-max.c

#include "gegl-op.h"

/* 感知（非线性）格式：与 lb:rgb-domain-grayscale 同域，两边的数才可比。
 * Perceptual (non-linear) format: same domain as lb:rgb-domain-grayscale so
 * numbers from the two operations line up. */
static const Babl *
perceptual_format (GeglOperation *op)
{
  return babl_format_with_space ("R~G~B~A float",
                                 gegl_operation_get_source_space (op, "input"));
}

static void
prepare (GeglOperation *operation)
{
  gegl_operation_set_format (operation, "input", perceptual_format(operation));
  gegl_operation_set_format (operation, "output", perceptual_format(operation));
}

static gboolean
process (GeglOperation       *operation,
         GeglBuffer          *input,
         GeglBuffer          *output,
         const GeglRectangle *roi,
         gint                 level)
{
  if (!roi || roi->width == 0 || roi->height == 0)
    return TRUE;

  gint    mode;
  gdouble w1, w2;

  g_object_get (G_OBJECT (operation),
                "mode",      &mode,
                "w_mid_min", &w1,
                "w_max_mid", &w2,
                NULL);

  const gfloat a1f = (gfloat) w1;
  const gfloat a2f = (gfloat) w2;

  gint n_pixels = roi->width * roi->height;
  gfloat *in_data  = g_new (gfloat, n_pixels * 4);
  gfloat *out_data = g_new (gfloat, n_pixels * 4);

  gegl_buffer_get (input, roi, 1.0,
                   perceptual_format (operation),
                   in_data,
                   GEGL_AUTO_ROWSTRIDE,
                   GEGL_ABYSS_NONE);

  for (gint i = 0; i < n_pixels; i++)
    {
      gint idx = i * 4;
      gfloat v0 = in_data[idx + 0];
      gfloat v1 = in_data[idx + 1];
      gfloat v2 = in_data[idx + 2];
      gfloat t, y;

      /* 三个通道降序排，只需要值、不需要记住哪个通道是哪个：本算子不看色相。
       * Sort the three channels descending. Only the values matter — this
       * operation deliberately has no idea which channel is which. */
      if (v0 < v1) { t = v0; v0 = v1; v1 = t; }
      if (v0 < v2) { t = v0; v0 = v2; v2 = t; }
      if (v1 < v2) { t = v1; v1 = v2; v2 = t; }
      /* v0 = max, v1 = mid, v2 = min */

      switch (mode)
        {
        case LB_MMM_MIN:  y = v2; break;
        case LB_MMM_MID:  y = v1; break;
        case LB_MMM_SPAN: y = v0 - v2; break;
        case LB_MMM_MIX:
          /* 三段相加恰好等于 max（当两个系数都是 1），所以这条轴天然通向 V；
           * 各取 0.5 落在 (max+min)/2 就是 HSL 的 L。
           * The three pieces sum to exactly max when both weights are 1, so the
           * axis ends at V; both at 0.5 lands on (max+min)/2, HSL's L. */
          y = v2 + (v1 - v2) * a1f + (v0 - v1) * a2f;
          break;
        case LB_MMM_VALUE:
        default:          y = v0; break;
        }

      y = CLAMP (y, 0.0f, 1.0f);

      out_data[idx + 0] = y;
      out_data[idx + 1] = y;
      out_data[idx + 2] = y;
      out_data[idx + 3] = in_data[idx + 3];
    }

  gegl_buffer_set (output, roi, 0,
                   perceptual_format (operation),
                   out_data,
                   GEGL_AUTO_ROWSTRIDE);

  g_free (in_data);
  g_free (out_data);
  return TRUE;
}

static void
gegl_op_class_init (GeglOpClass *klass)
{
  GeglOperationClass       *op_class  = GEGL_OPERATION_CLASS (klass);
  GeglOperationFilterClass *filter_cl = GEGL_OPERATION_FILTER_CLASS (klass);

  op_class->prepare = prepare;
  filter_cl->process = process;

  gegl_operation_class_set_keys (op_class,
    "name",            "lb:min-mid-max",
    "title",           _("Min / Mid / Max"),
    "description",     _("Sort the three channels of each pixel into max, mid and "
                         "min, then output one segment (max = HSV value), the span "
                         "between them, or a weighted mix of the two gaps. This is "
                         "the primitive behind the Black & White decomposition, not "
                         "a two-image composite (see lb:max-min for that)."),
    "gimp:menu-path",  "<Image>/SuperMrWang/Tone",
    "gimp:menu-label", _("Min / Mid / Max"),
    NULL);
}

#endif /* GEGL_PROPERTIES */
