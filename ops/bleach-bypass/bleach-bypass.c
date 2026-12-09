/* ===========================================================================
 * SuperMrWang · GEGL 算子 / GEGL Operation
 * ---------------------------------------------------------------------------
 * id         lb:bleach-bypass
 * menu       Bleach Bypass
 * purpose    漂白：把一张去色的副本叠回原图，颜色被抽掉、影调被压硬，像冲洗
 *            时跳过了漂白这一步，银盐留在片基上。电影里常用来做脏、硬、冷的
 *            战争片质感（《拯救大兵瑞恩》《七宗罪》都有）。PS 里要复制图层 →
 *            去色 → 叠加 → 调不透明度，四步，而且没法回头改。
 *            Bleach bypass skips the bleach step in film processing, so the
 *            silver stays in the emulsion: colour drains away and the tone
 *            curve hardens. Cinematographers use it for a dirty, cold, high
 *            contrast look. In Photoshop it is duplicate / desaturate / set
 *            blend to Overlay / tune opacity — four steps, none of them live.
 * algorithm  设原色 c、去色副本 g、强度 k = strength/100：
 *              g  = (max(c) + min(c)) / 2          ← PS 的「去色」命令
 *              gd = c + desat·(g − c)              ← 去饱和到 desat 比例
 *              m  = overlay(c, gd)                 ← 副本叠回原图
 *              out = c + k·(m − c)
 *            overlay(b,s) = b<0.5 ? 2bs : 1−2(1−b)(1−s)，W3C 合成规范。
 *            注意 overlay(b,b) ≠ b：副本和原图相同时它本身就在提对比，所以
 *            desat = 0 不是恒等变换，而是「自叠加」。真正逐位透传的是 k = 0。
 *            g 取 (max+min)/2 而不是 luma，是因为 PS 的「去色」命令就是
 *            HSL 的 L，这个流程是从那个命令长出来的；换成 luma 会偏绿一档，
 *            和所有教程的截图对不上。
 *            **overlay 的褪色集中在高光。** 三个通道都 < 0.5 时两支都走
 *            2bs，out_max/out_min = max/min 严格不变——暗部的颜色一点不褪。
 *            三个通道都 > 0.5 时走 screen 支，比值被拉向 1，饱和掉下来。跨越
 *            0.5 时看 max+min：正好等于 1（灰度 0.5）严格不变，偏离越多变得越多。
 *            所以「去色副本 + 叠加」的观感是「对比变硬、高光发白、暗部留色」，
 *            这正是漂白工艺的样子——银盐堆在高光里。要整体褪色是另一步，
 *            那就是 saturation 参数。
 *            With c the original, g the desaturated copy and k = strength/100,
 *            the copy is mixed to the desat ratio, blended back with overlay and
 *            then interpolated by k. overlay(b,b) is not b — it already raises
 *            contrast — so desat 0 is "self-overlay", not identity; only k = 0
 *            is a bit-exact pass-through. g uses (max+min)/2 because that is
 *            Photoshop's Desaturate command, and this recipe grew out of it.
 *            Overlay loses chroma mainly in the highlights: with all three
 *            channels below 0.5 both branches are 2bs, so out_max/out_min is
 *            exactly max/min and a dark colour keeps every bit of its
 *            saturation. With all three above 0.5 the screen branch pulls the
 *            ratio towards 1 and chroma falls. Across 0.5 it depends on
 *            max+min: exactly 1 is untouched, and the further from 1 the more it
 *            moves. That is why the look reads as "harder contrast, blown
 *            highlights, dark colour intact" — which is what the real process
 *            does, silver piling up in the highlights. Fading the whole frame is
 *            a separate step, and it is the saturation parameter.
 * type       GeglOperationPointFilter（逐像素，分块处理）
 * reference  跳过漂白的胶片工艺；数字配方见任何一本电影调色书。
 *            The skipped-bleach process; the digital recipe is in every
 *            colour-grading book.
 * license    GPL-3.0-or-later，见工程根目录 LICENSE
 *            GPL-3.0-or-later, see LICENSE at the project root
 * ======================================================================== */

#include "config.h"
#include <glib/gi18n-lib.h>
#include <math.h>
#include <string.h>

/* 一次处理多少像素：GIMP 可能一次把整幅交进来，24 Mpx × 4 float 就是 384 MB。
 * Chunked: GIMP can hand over the whole image, and 24 Mpx × 4 floats is 384 MB. */
#define LB_CHUNK (65536)

#ifdef GEGL_PROPERTIES

enum_start (lb_bleach_mode)
  enum_value (LB_BLEACH_OVERLAY, "overlay", "Overlay (the standard)")
  enum_value (LB_BLEACH_HARD,    "hard",    "Hard light (harder)")
  enum_value (LB_BLEACH_SOFT,    "soft",    "Soft light (gentler)")
enum_end (LbBleachMode)

property_double (desaturate, _("Desaturate"), 100.0)
    description (_("How far the copy is pulled towards grey before it is blended "
                   "back, in percent. 100 is the classic bleach bypass: the copy "
                   "is fully neutral, so all the colour left in the result comes "
                   "from the original half of the blend. Lower values keep some "
                   "of the copy's colour and read as a softer, more colourful "
                   "version of the look."))
    value_range (0.0, 100.0)
    ui_range (0.0, 100.0)
    ui_meta ("unit", "percent")

property_double (strength, _("Strength"), 100.0)
    description (_("How much of the blended result lands, in percent. 0 is a "
                   "bit-exact pass-through, 100 is the full effect, past 100 "
                   "pushes it further into a poster-like wash."))
    value_range (0.0, 200.0)
    ui_range (0.0, 150.0)
    ui_meta ("unit", "percent")

property_enum (mode, _("Blend"), LbBleachMode, lb_bleach_mode, LB_BLEACH_OVERLAY)
    description (_("How the desaturated copy is laid back over the original. "
                   "Overlay is the classic bleach bypass. Hard light is the same "
                   "curve applied the other way round, so it bites harder and "
                   "crushes the shadows sooner. Soft light is the gentle version: "
                   "the colour drains but the contrast barely moves."))

property_double (saturation, _("Final saturation"), 75.0)
    description (_("Pull the finished result back towards grey, in percent. The "
                   "blend on its own only fades the highlights — a colour whose "
                   "channels all sit below 0.5 keeps its saturation exactly — so "
                   "this is the step that washes the whole frame out. 100 leaves "
                   "the blend untouched, 0 is fully neutral."))
    value_range (0.0, 100.0)
    ui_range (0.0, 100.0)
    ui_meta ("unit", "percent")

property_double (contrast, _("Extra contrast"), 0.0)
    description (_("An extra S-curve on top of the blend, in percent. Bleach "
                   "bypass already hardens the tone through the overlay; this is "
                   "for when it is not enough. 0 leaves the blend alone."))
    value_range (0.0, 100.0)
    ui_meta ("unit", "percent")

#else

#define GEGL_OP_POINT_FILTER
#define GEGL_OP_NAME     lb_bleach_bypass
#define GEGL_OP_C_SOURCE bleach-bypass.c
#include "gegl-op.h"

static inline gfloat
overlay_one (gfloat b, gfloat s)
{
  return (b < 0.5f) ? (2.0f * b * s) : (1.0f - 2.0f * (1.0f - b) * (1.0f - s));
}

static inline gfloat
soft_one (gfloat b, gfloat s)
{
  /* W3C 柔光：s<=0.5 走 b−(1−2s)·b·(1−b)，否则 b+(2s−1)·(D(b)−b)。 */
  if (s <= 0.5f)
    return b - (1.0f - 2.0f * s) * b * (1.0f - b);

  {
    gfloat d = (b <= 0.25f) ? ((16.0f * b - 12.0f) * b + 4.0f) * b
                            : sqrtf (b);

    return b + (2.0f * s - 1.0f) * (d - b);
  }
}

static inline gfloat
blend_one (gfloat b, gfloat s, gint mode)
{
  switch (mode)
    {
    case LB_BLEACH_HARD:  return overlay_one (s, b);   /* hard light 就是反过来的 overlay */
    case LB_BLEACH_SOFT:  return soft_one (b, s);
    default:              return overlay_one (b, s);
    }
}

static void
prepare (GeglOperation *operation)
{
  gegl_operation_set_format (operation, "input",  babl_format ("R'G'B'A float"));
  gegl_operation_set_format (operation, "output", babl_format ("R'G'B'A float"));
}

static gboolean
process (GeglOperation       *operation,
         void                *in_buf,
         void                *out_buf,
         glong                n_pixels,
         const GeglRectangle *roi,
         gint                 level)
{
  GeglProperties *o = GEGL_PROPERTIES (operation);
  gfloat * GEGL_ALIGNED in  = in_buf;
  gfloat * GEGL_ALIGNED out = out_buf;
  gfloat  desat = (gfloat) CLAMP (o->desaturate, 0.0, 100.0) * 0.01f;
  gfloat  sat   = (gfloat) CLAMP (o->saturation, 0.0, 100.0) * 0.01f;
  gfloat  k     = (gfloat) CLAMP (o->strength, 0.0, 200.0) * 0.01f;
  gfloat  ck    = (gfloat) CLAMP (o->contrast, 0.0, 100.0) * 0.01f;
  gint    mode  = o->mode;
  glong   i;

  if (n_pixels <= 0)
    return TRUE;

  /* strength 是总开关：拉到 0 就是「这个效果关掉」，连带着降饱和和附加对比
   * 一起停，否则滑块归零画面还在变，没法用。
   * Strength is the master switch: at 0 the whole effect is off, including the
   * final desaturation and the extra contrast — otherwise the slider sits at
   * zero while the picture still moves. */
  if (k <= 0.0f)
    {
      memcpy (out, in, (gsize) n_pixels * 4 * sizeof (gfloat));
      return TRUE;
    }

  for (i = 0; i < n_pixels; i++)
    {
      const gfloat *p = in + i * 4;
      gfloat       *q = out + i * 4;
      gfloat        mx = MAX (p[0], MAX (p[1], p[2]));
      gfloat        mn = MIN (p[0], MIN (p[1], p[2]));
      gfloat        g  = 0.5f * (mx + mn);      /* PS 的「去色」= HSL 的 L */
      gfloat        r[3];
      gint          c;

      for (c = 0; c < 3; c++)
        {
          gfloat v  = p[c];
          gfloat gd = v + desat * (g - v);      /* 去饱和到 desat 比例 */
          gfloat m  = blend_one (v, gd, mode);

          r[c] = v + k * (m - v);
        }

      /* 整体降饱和：overlay 只管对比，褪色是这一步的事 */
      if (sat < 1.0f)
        {
          gfloat gm = 0.5f * (MAX (r[0], MAX (r[1], r[2])) +
                              MIN (r[0], MIN (r[1], r[2])));

          for (c = 0; c < 3; c++)
            r[c] = gm + sat * (r[c] - gm);
        }

      for (c = 0; c < 3; c++)
        {
          gfloat v = r[c];

          /* 附加 S 曲线：smoothstep 是标准的三次 S，端点导数为 0，不会削顶。 */
          if (ck > 0.0f)
            {
              gfloat s = v * v * (3.0f - 2.0f * v);

              v += ck * (s - v);
            }

          q[c] = CLAMP (v, 0.0f, 1.0f);
        }

      q[3] = p[3];
    }

  return TRUE;
}

static void
gegl_op_class_init (GeglOpClass *klass)
{
  GeglOperationClass            *oclass = GEGL_OPERATION_CLASS (klass);
  GeglOperationPointFilterClass *pclass = GEGL_OPERATION_POINT_FILTER_CLASS (klass);

  oclass->prepare = prepare;
  pclass->process = process;

  gegl_operation_class_set_keys (oclass,
    "name",        "lb:bleach-bypass",
    "title",       _("Bleach Bypass"),
    "description", _("Lay a desaturated copy back over the original: contrast "
                     "hardens and the colour drains out, the look of film "
                     "processed without its bleach step. Strength 0 is a "
                     "bit-exact pass-through."),
    "categories",  "generic",
    "gimp:menu-path",  "<Image>/SuperMrWang/Color/Look",
    "gimp:menu-label", _("Bleach Bypass"),
    NULL);
}

#endif
