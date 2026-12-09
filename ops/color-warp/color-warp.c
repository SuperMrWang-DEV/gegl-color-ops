/* ===========================================================================
 * SuperMrWang · GEGL 算子 / GEGL Operation
 * ---------------------------------------------------------------------------
 * id         lb:color-warp
 * menu       Colour Warp
 * purpose    在 Lab 空间里推颜色：选一个颜色当起点、另一个当终点，滑杆把
 *            起点色推向终点色，附近颜色像云一样被一起带走，远处的颜色按
 *            「蔓延」跟一部分——0 是纯局部云团，100 是整幅等量平移。
 *            Push colours through Lab space: pick a colour as the start and
 *            another as the end, and a slider carries the first towards the
 *            second. Nearby colours follow like a cloud; distant ones trail
 *            along by whatever Spread leaves them, from nothing at 0 to an
 *            equal shift everywhere at 100.
 * input      R'G'B'A float（sRGB 编码值），alpha 原样透传
 *            R'G'B'A float, alpha passes straight through
 * output     R'G'B'A float
 * algorithm  每个像素先转 Lab。设源色 S、目标色 T，权重
 *            w = s + (1−s)·exp(−(ΔE(C,S)/σ)^p)，w 在 C = S 处为 1。
 *            两种搬法 / two ways to carry the colour:
 *              平移 Shift    C' = C + w·α(T−S)：整族颜色等量平移，彼此之间的
 *                            关系不变，渐变原样搬走。
 *              收敛 Converge C' = C + w·α(T−C)：每个颜色各走自己到目标的那一
 *                            段比例，颜色族向 T 收拢，渐变被压缩。
 *            amount = 100 时起点色在两种模式下都精确落在终点色上；远处落到
 *            s（「随动范围」），s = 100 时平移模式是整幅等量偏移，收敛模式是
 *            整幅一起朝 T 插值（α = 1 时整幅变成目标色）。
 *            ΔE 取 Lab 欧氏距离（ΔE76），三个轴一起算：同色相但明度差得远的
 *            像素不会被卷进来。这是它和「色相/饱和度」「色彩范围」最本质的区别
 *            ——那两个按色相或通道区间圈人，这个按三维距离。
 *            Each pixel goes to Lab. With source S, target T, the weight is
 *            w = s + (1−s)·exp(−(ΔE(C,S)/σ)^p), and w is 1 at C = S. Two ways
 *            to carry the colour: Shift moves everything by the same vector,
 *            C' = C + w·α(T−S), so the family keeps its internal spacing and
 *            the gradient is translated as a block; Converge walks each colour
 *            its own fraction of the way to T, C' = C + w·α(T−C), so the family
 *            collapses towards T and the gradient is squeezed. At Amount 100 the
 *            start colour lands exactly on the target in both. Far away the
 *            weight settles at s ("Follow range"); at 100 Shift is a plain
 *            offset of the whole picture, Converge interpolates the whole
 *            picture towards T (all of it becomes T when α = 1). ΔE is plain
 *            Euclidean distance in Lab over all three axes, which is what
 *            separates this from Hue/Saturation and from a colour-range
 *            selection: those key on hue or on channel intervals, this keys on
 *            3-D proximity.
 * type       GeglOperationPointFilter（逐像素 / per-pixel）
 * note       σ 远小于 |T−S| 时两种模式都会折返：源色被精确搬到 T，而它旁边
 *            的颜色只走了一部分，落在源色和 T 之间的那些颜色就被「超过」了，
 *            渐变被压成硬边。折返阈值 α·(1−s) < 1.166·σ/|T−S|，与模式无关；
 *            把「随动范围」开大能推迟它，因为远处也在动、梯度被摊平了。
 *            收敛的差别在方向上：位移朝 T，任何颜色都不会越过 T，所以远处
 *            偏亮的颜色会被拉回来，而不是像平移那样被推得更亮、撞上色域上限。
 *            断言在 tools/check_color_warp.py 里。
 *            In both modes a σ much smaller than |T−S| folds the map: the source
 *            colour is carried exactly onto T while its neighbours only move part
 *            of the way, so colours between the two get overtaken and the
 *            gradient is squashed into a hard seam. The threshold is
 *            α·(1−s) < 1.166·σ/|T−S| regardless of mode; raising Follow range
 *            pushes it out, because distant colours move too and the gradient is
 *            spread over more room. What Converge changes is the direction: the
 *            shift points at T, so no colour passes it, and distant bright
 *            colours get pulled back instead of being pushed further out of gamut
 *            the way Shift pushes them. Asserted in tools/check_color_warp.py.
 * license    GPL-3.0-or-later，见工程根目录 LICENSE
 *            GPL-3.0-or-later, see LICENSE at the project root
 * ======================================================================== */

#include "config.h"
#include <glib/gi18n-lib.h>
#include <math.h>
#include <string.h>

#ifdef GEGL_PROPERTIES

property_color (source, _("Source colour"), "#b0202a")
    description (_("The colour that travels. Pick it off the image with the "
                   "eyedropper in the colour dialog."))

property_color (target, _("Target colour"), "#2f6fa8")
    description (_("Where that colour ends up. At Amount 100 the source colour "
                   "lands exactly here, and everything near it has been dragged "
                   "along by a fraction of the same shift."))

property_double (amount, _("Amount"), 100.0)
    description (_("How far the source colour travels towards the target, in "
                   "percent. 100 puts it exactly on the target; past 100 it "
                   "overshoots, which is sometimes what you want for a push."))
    value_range (0.0, 150.0)
    ui_range (0.0, 150.0)
    ui_gamma (1.4)

property_boolean (converge, _("Converge"), FALSE)
    description (_("Off: every colour moves by the same vector, so the family "
                   "keeps its internal spacing and the gradient is translated "
                   "as a block. On: every colour walks its own fraction of the "
                   "way to the target instead, so the family collapses towards "
                   "it and the gradient between it and its neighbours is "
                   "squeezed. The difference shows up away from the source: "
                   "Shift pushes a bright colour even brighter and can clip it "
                   "against the edge of the gamut, Converge pulls it back "
                   "towards the target instead. At Amount 100 with Follow range "
                   "100 the whole picture becomes the target colour."))

property_double (radius, _("Cloud radius"), 12.0)
    description (_("Radius of the cloud core, as a Lab distance (ΔE76). Inside "
                   "it colours move almost as much as the source itself; past "
                   "it the weight falls off, but never to zero unless Follow "
                   "range is 0. Raise it to take in a wider family of colours, "
                   "lower it to key on one narrow tone."))
    value_range (0.5, 80.0)
    ui_range (1.0, 40.0)
    ui_gamma (1.6)

property_double (reach, _("Follow range"), 40.0)
    description (_("How far across the colour space the shift follows. 0 is the "
                   "source colour alone: everything else stays put. 100 is the "
                   "whole frame: in Shift mode every colour moves by the same "
                   "vector, a plain Lab offset; in Converge mode every colour "
                   "travels the same fraction of the way to the target. In "
                   "between, colours near the source take the full ride and "
                   "distant ones take this fraction of it, so the picture reads "
                   "as one cloud being dragged rather than a patch being "
                   "repainted."))
    value_range (0.0, 100.0)
    ui_range (0.0, 100.0)
    ui_gamma (1.2)

property_double (falloff, _("Falloff"), 2.0)
    description (_("Shape of the edge of the cloud. 2 is a gaussian: soft, "
                   "cloud-like. Higher keeps a plateau in the middle and drops "
                   "off sharply at the rim; 1 leaves a long tail, which blends "
                   "more gently but reaches further than the radius suggests."))
    value_range (0.5, 8.0)
    ui_range (1.0, 6.0)
    ui_steps (1, 10)

property_boolean (keep_lightness, _("Keep lightness"), FALSE)
    description (_("Move only a and b, leaving L alone: the colour shifts, the "
                   "shading does not. The weight still uses the full 3-D "
                   "distance, so a much darker or lighter version of the source "
                   "colour stays out of the cloud."))

#else

#define GEGL_OP_POINT_FILTER
#define GEGL_OP_NAME     lb_color_warp
#define GEGL_OP_C_SOURCE color-warp.c
#include "gegl-op.h"

#define LB_L_MAX    100.0f
#define LB_L_MIN      0.0f
#define LB_AB_MIN  (-128.0f)
#define LB_AB_MAX   127.0f

/* 权重小到这个地步就不用算了：exp(−30) ≈ 9e-14，位移在 8 位图上不到 1/255。 */
#define LB_W_EPS    (1.0e-9f)
#define LB_R2_CUT   (30.0f)

/* 一次处理多少像素：Lab 暂存按块分配，不按整幅。 */
#define LB_CHUNK    (65536)

static inline gfloat
clampf (gfloat v, gfloat lo, gfloat hi)
{
  if (!isfinite (v))
    return lo;
  return v < lo ? lo : (v > hi ? hi : v);
}

/* ---- 色彩转换 / colour conversion --------------------------------------
 * 源色和像素走同一条 babl 管道，所以「起点色落在终点色上」是逐位成立的，
 * 不会因为两条转换路径的舍入差出半个码。
 * The source colour and the pixels share one babl path, so "the start colour
 * lands on the end colour" holds bit for bit instead of drifting by a code
 * value between two conversion routes.
 */
static gsize       fish_once = 0;
static const Babl *fish_rgb2lab = NULL;
static const Babl *fish_lab2rgb = NULL;

static void
make_fish (void)
{
  fish_rgb2lab = babl_fish ("R'G'B'A float", "CIE Lab float");
  fish_lab2rgb = babl_fish ("CIE Lab float", "R'G'B'A float");
}

static void
ensure_fish (void)
{
  if (g_once_init_enter (&fish_once))
    {
      make_fish ();
      g_once_init_leave (&fish_once, 1);
    }
}

static void
prepare (GeglOperation *operation)
{
  gegl_operation_set_format (operation, "input",  babl_format ("R'G'B'A float"));
  gegl_operation_set_format (operation, "output", babl_format ("R'G'B'A float"));
}

/* 颜色 → Lab。走 RGBA 再转，是为了和像素用同一条 fish。 */
static void
colour_to_lab (GeglColor *c, const Babl *fish, gfloat lab[3])
{
  gfloat px[4] = { 0.0f, 0.0f, 0.0f, 1.0f };

  lab[0] = lab[1] = lab[2] = 0.0f;
  if (!c)
    return;

  gegl_color_get_pixel (c, babl_format ("R'G'B'A float"), px);
  babl_process (fish, px, lab, 1);
}

/* 权重 w = s + (1−s)·exp(−(ΔE/σ)^p)，在 C = S 处为 1。
 * 远到高斯那一段已经是 1e-9 以下时只剩全局底数，省掉一个 exp —— 绝大多数
 * 像素走这条分支。
 * The weight w = s + (1−s)·exp(−(ΔE/σ)^p), 1 at C = S. Far enough that the
 * gaussian part is below 1e-9 only the floor is left, which skips the exp for
 * the vast majority of pixels. */
static inline gfloat
cloud_weight (gfloat r2, gfloat sigma, gfloat inv2, gfloat p,
              gfloat floor_w, gfloat rest)
{
  if (r2 * inv2 > LB_R2_CUT)
    return floor_w;

  if (r2 <= 1.0e-12f)
    return 1.0f;                    /* 就是起点色本身 / the start colour */

  if (p == 2.0f)
    return floor_w + rest * expf (-r2 * inv2);   /* 高斯：不用 sqrt、pow */

  return floor_w + rest * expf (-powf (sqrtf (r2) / sigma, p));
}

/* 平移：整族颜色等量搬走，内部间距不变，渐变原样搬家。
 * Shift: the whole family moves by one vector, so its internal spacing and the
 * gradient around it are translated rather than rescaled. */
static void
warp_shift (gfloat *lab, glong m, const gfloat src[3], const gfloat disp[3],
            gfloat sigma, gfloat inv2, gfloat p, gfloat floor_w, gfloat rest)
{
  glong i;

  for (i = 0; i < m; i++)
    {
      gfloat *q  = lab + i * 3;
      gfloat  dl = q[0] - src[0];
      gfloat  da = q[1] - src[1];
      gfloat  db = q[2] - src[2];
      gfloat  w  = cloud_weight (dl * dl + da * da + db * db,
                                 sigma, inv2, p, floor_w, rest);

      if (w < LB_W_EPS)
        continue;

      q[0] = clampf (q[0] + w * disp[0], LB_L_MIN,  LB_L_MAX);
      q[1] = clampf (q[1] + w * disp[1], LB_AB_MIN, LB_AB_MAX);
      q[2] = clampf (q[2] + w * disp[2], LB_AB_MIN, LB_AB_MAX);
    }
}

/* 收敛：每个颜色各走自己到目标的那一段比例，颜色族向 T 收拢，渐变被压缩。
 * 这是朝 T 的线性插值，位移随距离单调，所以不会像平移那样折返。
 * Converge: every colour walks its own fraction of the way to the target, so
 * the family collapses towards T and the gradient is squeezed. It is a linear
 * interpolation, monotonic in distance, so unlike Shift it cannot fold. */
static void
warp_converge (gfloat *lab, glong m, const gfloat src[3], const gfloat dst[3],
               gfloat a, gboolean keep_l, gfloat sigma, gfloat inv2, gfloat p,
               gfloat floor_w, gfloat rest)
{
  glong i;

  for (i = 0; i < m; i++)
    {
      gfloat *q  = lab + i * 3;
      gfloat  dl = q[0] - src[0];
      gfloat  da = q[1] - src[1];
      gfloat  db = q[2] - src[2];
      gfloat  w  = cloud_weight (dl * dl + da * da + db * db,
                                 sigma, inv2, p, floor_w, rest);
      gfloat  t;

      if (w < LB_W_EPS)
        continue;

      t = w * a;                 /* 朝目标插值的比例 / fraction of the way to T */

      if (!keep_l)
        q[0] = clampf (q[0] + t * (dst[0] - q[0]), LB_L_MIN,  LB_L_MAX);
      q[1] = clampf (q[1] + t * (dst[1] - q[1]), LB_AB_MIN, LB_AB_MAX);
      q[2] = clampf (q[2] + t * (dst[2] - q[2]), LB_AB_MIN, LB_AB_MAX);
    }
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
  const Babl *fish_in, *fish_out;
  gfloat      src[3], dst[3], disp[3];
  gfloat      d, sigma, inv2, p, a, s, rest;
  gfloat     *lab;
  glong       i, off;

  if (n_pixels <= 0)
    return TRUE;

  ensure_fish ();
  fish_in  = fish_rgb2lab;
  fish_out = fish_lab2rgb;

  colour_to_lab (o->source, fish_in, src);
  colour_to_lab (o->target, fish_in, dst);

  d = sqrtf ((dst[0] - src[0]) * (dst[0] - src[0]) +
             (dst[1] - src[1]) * (dst[1] - src[1]) +
             (dst[2] - src[2]) * (dst[2] - src[2]));

  /* 源色就是目标色（或者滑杆在 0）：没有可搬的东西，原样透传。
   * Source equals target, or Amount is 0: nothing to move, pass through. */
  a = (gfloat) CLAMP (o->amount, 0.0, 150.0) * 0.01f;
  if (d < 1.0e-3f || a <= 0.0f)
    {
      memcpy (out, in, (gsize) n_pixels * 4 * sizeof (gfloat));
      return TRUE;
    }

  sigma = (gfloat) MAX (o->radius, 0.5);
  inv2  = 1.0f / (sigma * sigma);
  p     = (gfloat) CLAMP (o->falloff, 0.5, 8.0);

  /* 随动范围：整幅每个颜色都至少走这么多比例，远处不再是 0。0 只剩源色
   * 自己动，100 整幅一起走（平移是全图等量偏移，收敛是全图朝目标插值）。
   * The floor: every colour in the image takes at least this fraction of the
   * shift, so nothing sits still far from the source. 0 leaves only the source
   * colour moving; 100 takes the whole frame along, as a plain offset in Shift
   * mode or as an interpolation towards the target in Converge mode. */
  s    = (gfloat) CLAMP (o->reach, 0.0, 100.0) * 0.01f;
  rest = 1.0f - s;

  disp[0] = (dst[0] - src[0]) * a;
  disp[1] = (dst[1] - src[1]) * a;
  disp[2] = (dst[2] - src[2]) * a;
  if (o->keep_lightness)
    disp[0] = 0.0f;

  lab = g_new (gfloat, (gsize) MIN (n_pixels, LB_CHUNK) * 3);

  /* 分块：GIMP 有时一次把整幅交进来，2400 万像素 × 3 个 float 就是 288 MB。
   * 一块 64K 像素，Lab 暂存 768 KB，和整幅多大无关。
   * Chunked: GIMP can hand over the whole image at once, and 24 Mpx × 3 floats
   * is 288 MB. A 64K-pixel chunk needs 768 KB regardless of image size. */
  for (off = 0; off < n_pixels; off += LB_CHUNK)
    {
      glong m = MIN (LB_CHUNK, n_pixels - off);

      babl_process (fish_in, in + off * 4, lab, m);

      if (o->converge)
        warp_converge (lab, m, src, dst, a, o->keep_lightness,
                       sigma, inv2, p, s, rest);
      else
        warp_shift (lab, m, src, disp, sigma, inv2, p, s, rest);

      babl_process (fish_out, lab, out + off * 4, m);
    }

  g_free (lab);

  for (i = 0; i < n_pixels; i++)
    {
      /* Lab 能表示的色域比 sRGB 宽，推出去的颜色会落在显示范围外。
       * 夹回 0…1，和 lb:lab-compose 的处理一致。 */
      out[i * 4 + 0] = clampf (out[i * 4 + 0], 0.0f, 1.0f);
      out[i * 4 + 1] = clampf (out[i * 4 + 1], 0.0f, 1.0f);
      out[i * 4 + 2] = clampf (out[i * 4 + 2], 0.0f, 1.0f);
      out[i * 4 + 3] = in[i * 4 + 3];   /* alpha 原样带过去 */
    }

  return TRUE;
}

static void
gegl_op_class_init (GeglOpClass *klass)
{
  GeglOperationClass            *oclass = GEGL_OPERATION_CLASS (klass);
  GeglOperationPointFilterClass *fclass = GEGL_OPERATION_POINT_FILTER_CLASS (klass);

  oclass->prepare = prepare;
  fclass->process = process;

  gegl_operation_class_set_keys (oclass,
    "name",            "lb:color-warp",
    "title",           _("Colour Warp"),
    "categories",      "color",
    "description",     _("Push colours through Lab space: a slider carries the "
                         "source colour to the target, nearby colours follow "
                         "like a cloud and Follow range decides how much of the "
                         "shift the rest of the picture gets. Converge pulls "
                         "the family onto the target instead of moving it as a "
                         "block."),
    "gimp:menu-path",  "<Image>/SuperMrWang/Color/Grade",
    "gimp:menu-label", _("Colour Warp"),
    NULL);
}

#endif
