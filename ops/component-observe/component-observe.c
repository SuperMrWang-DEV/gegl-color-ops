/* ===========================================================================
 * SuperMrWang · GEGL 算子 / GEGL Operation
 * ---------------------------------------------------------------------------
 * id         lb:component-observe
 * menu       Component Observe
 * purpose    把一个颜色要素摊成一张能直接看的图：色相、饱和度、明度各出一张
 *            灰度，或者把色相+饱和度留着、明度拍平出一张彩色「颜色」图。
 *            给 plugin/observe 的四条菜单项当后端，也可以直接挂在图层滤镜
 *            上当观察层用。
 *            Turn one colour component into an image you can actually look at:
 *            a grey hue / saturation / lightness map, or a colour map with the
 *            hue and saturation kept and the lightness flattened. Backs the
 *            four Observe menu items.
 * algorithm  先按 space 把像素拆成 (h, s, v)：
 *              HSV   h = 参数角, s = C/V,      v = max
 *              HSL   h = 参数角, s = C/(1−|2L−1|), v = (max+min)/2
 *              HSI   h = 余弦角, s = 1 − min/I, v = (R+G+B)/3
 *              HSY   h = 参数角, s = C,        v = 0.30R+0.59G+0.11B
 *            这四组公式取自《色点移动的基本原理及 PS 实现》附录「综合色阶与
 *            色相、饱和度、明度的关系」一表，和 GIMP / babl 的 HSL、HSV 口径
 *            一致；HSY 的 Y 用 Rec.601 系数，与文章一致。
 *            The four (h, s, v) definitions follow the table in the source
 *            article's appendix; HSY uses Rec.601 luma.
 *
 *            component 决定输出哪一张：
 *              hue         h/360，按彩度淡入淡出到 50% 灰
 *              saturation  s
 *              value       v
 *              color       HSL(h, s, color-lightness) —— 彩色
 *
 *            色相层必须按彩度淡出：灰区的色相角是 0/0 的噪声，不淡出就会在
 *            头发、暗背景里成片跳黑跳白（文章第 3 页那张「色相」图正是这个
 *            副作用，作者在第五章把它归到「无效终点平面」）。这里用
 *            smoothstep(0, hue-fade, max−min) 把中性色拉回 50% 灰，彩度够的
 *            地方原样通过。
 *            The hue map fades to 50% grey where chroma vanishes, otherwise
 *            the 0/0 hue angle turns hair and shadows into solid black or
 *            white blocks — the same artefact visible in the source article.
 *
 * note       色相是环形量，映射到 0…1 的灰度必然在红色处断开：h 略小于 1
 *            是白、略大于 0 是黑，同一块红会一半白一半黑。这是把环摊成线的
 *            固有代价，不是 bug；要看色相连续性请用「饱和度图」配合看。
 *            Hue is circular, so a linear grey ramp must tear at red.
 * type       GeglOperationFilter（逐像素，无邻域）
 * reference  《色点移动的基本原理及 PS 实现》古镇遗韵 2023，第一章第 3 节与
 *            附录表；观察层这个用法在修图圈以「分离通道 / 观察层」流传。
 * license    GPL-3.0-or-later，见工程根目录 LICENSE
 *            GPL-3.0-or-later, see LICENSE at the project root
 * ======================================================================== */

#include "config.h"
#include <glib/gi18n-lib.h>
#include <math.h>

#ifdef GEGL_PROPERTIES

enum_start (lb_co_space)
  enum_value (CO_SPACE_HSV, "hsv", "HSV (V = max)")
  enum_value (CO_SPACE_HSL, "hsl", "HSL (L = mid)")
  enum_value (CO_SPACE_HSI, "hsi", "HSI (I = mean)")
  enum_value (CO_SPACE_HSY, "hsy", "HSY (Y = luma)")
enum_end (LbCoSpace)

property_enum (space, _("Space"), LbCoSpace, lb_co_space, CO_SPACE_HSV)
    description (_("Which hue-class space the components are read in. Hue and "
                   "saturation differ between them: HSV's S is C/V, HSL's is "
                   "C/(1-|2L-1|), HSI's is 1-min/I, HSY's is the raw chroma C. "
                   "Hue is the same angle for HSV, HSL and HSY; HSI uses the "
                   "cosine definition and differs by up to 1.1 degrees."))

enum_start (lb_co_component)
  enum_value (CO_COMP_HUE,        "hue",        "Hue")
  enum_value (CO_COMP_SATURATION, "saturation", "Saturation")
  enum_value (CO_COMP_VALUE,      "value",      "Lightness")
  enum_value (CO_COMP_COLOR,      "color",      "Colour (light removed)")
enum_end (LbCoComponent)

property_enum (component, _("Component"), LbCoComponent, lb_co_component,
               CO_COMP_HUE)
    description (_("What the output shows. Hue, Saturation and Lightness give a "
                   "grey map of that one component; Colour keeps hue and "
                   "saturation and replaces lightness with a fixed value, so it "
                   "reads as 'the image with the light taken out'."))

property_double (hue_fade, _("Hue fade at grey"), 0.12)
    description (_("Chroma below which the hue map fades to 50% grey. The hue "
                   "angle of a neutral pixel is 0/0: without the fade, hair and "
                   "shadows break into solid black and white blocks. 0 keeps the "
                   "raw angle (and the artefact), 0.3 fades almost everything "
                   "but the most saturated colours."))
    value_range (0.0, 0.5)
    ui_range (0.0, 0.30)

property_double (color_lightness, _("Colour map lightness"), 0.5)
    description (_("The flat HSL lightness used by Colour mode. At 0.5 the "
                   "output is the most saturated version of the image's hue and "
                   "saturation; lower it for a darker colour map."))
    value_range (0.05, 0.95)

#else

#define GEGL_OP_FILTER
#define GEGL_OP_NAME     lb_component_observe
#define GEGL_OP_C_SOURCE component-observe.c
#include "gegl-op.h"

/* ---- 小工具 -------------------------------------------------------------- */

static inline gfloat
co_smoothstep (gfloat e0, gfloat e1, gfloat x)
{
  gfloat t;

  if (e1 <= e0)
    return x >= e1 ? 1.0f : 0.0f;

  t = CLAMP ((x - e0) / (e1 - e0), 0.0f, 1.0f);
  return t * t * (3.0f - 2.0f * t);
}

/* HSV / HSL / HSY 的色相角：六扇区参数角，0° 红。
 * The channel-ratio hue shared by HSV, HSL and HSY. */
static inline gfloat
co_hue_ratio (gfloat r, gfloat g, gfloat b, gfloat mx, gfloat c)
{
  gfloat h;

  if (c <= 1.0e-6f)
    return 0.0f;

  if (mx == r)
    h = 60.0f * fmodf ((g - b) / c, 6.0f);
  else if (mx == g)
    h = 60.0f * ((b - r) / c + 2.0f);
  else
    h = 60.0f * ((r - g) / c + 4.0f);

  if (h < 0.0f)
    h += 360.0f;

  return h;
}

/* HSI 的色相角：余弦定义，与参数角最多差 1.117°。
 * HSI's cosine hue; it is not the same angle as the channel-ratio one. */
static inline gfloat
co_hue_cosine (gfloat r, gfloat g, gfloat b, gfloat c)
{
  const gfloat R2D = 57.29577951308232f;
  gfloat num, den, theta;

  if (c <= 1.0e-6f)
    return 0.0f;

  num = 0.5f * ((r - g) + (r - b));
  den = sqrtf ((r - g) * (r - g) + (r - b) * (g - b));

  if (den <= 1.0e-6f)
    return 0.0f;

  theta = acosf (CLAMP (num / den, -1.0f, 1.0f)) * R2D;

  return (b <= g) ? theta : 360.0f - theta;
}

/* HSL → RGB，标准 colorsys 公式。 */
static inline void
co_hsl_to_rgb (gfloat h_deg, gfloat s, gfloat l,
               gfloat *r, gfloat *g, gfloat *b)
{
  gfloat h, q, p, t[3];
  gint   i;

  h_deg = fmodf (fmodf (h_deg, 360.0f) + 360.0f, 360.0f);
  h = h_deg / 360.0f;

  if (s <= 0.0f)
    {
      *r = *g = *b = l;
      return;
    }

  q = (l < 0.5f) ? (l * (1.0f + s)) : (l + s - l * s);
  p = 2.0f * l - q;

  t[0] = h + 1.0f / 3.0f;
  t[1] = h;
  t[2] = h - 1.0f / 3.0f;

  for (i = 0; i < 3; i++)
    {
      gfloat tt = t[i];
      gfloat v;

      if (tt < 0.0f) tt += 1.0f;
      if (tt > 1.0f) tt -= 1.0f;

      if (tt < 1.0f / 6.0f)
        v = p + (q - p) * 6.0f * tt;
      else if (tt < 0.5f)
        v = q;
      else if (tt < 2.0f / 3.0f)
        v = p + (q - p) * (2.0f / 3.0f - tt) * 6.0f;
      else
        v = p;

      if (i == 0)      *r = v;
      else if (i == 1) *g = v;
      else             *b = v;
    }
}

/* ---- GEGL 入口 ----------------------------------------------------------- */

static void
prepare (GeglOperation *op)
{
  /* 色相 / 饱和度 / 明度都在编码（感知）域定义，声明 R'G'B'A float 让 babl
   * 把 32 位线性图的输入转成编码值再算；输出同样交回 babl 转图层格式。
   * The hue-class components are defined in the encoded domain, so babl
   * converts linear float input for us. */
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
  const Babl *fmt = babl_format ("R'G'B'A float");
  gint    space, comp;
  gdouble fade, cl;

  if (!roi || roi->width <= 0 || roi->height <= 0)
    return TRUE;

  g_object_get (G_OBJECT (op),
                "space",           &space,
                "component",       &comp,
                "hue-fade",        &fade,
                "color-lightness", &cl,
                NULL);

  fade = CLAMP (fade, 0.0, 0.5);
  cl   = CLAMP (cl, 0.05, 0.95);

  {
    gint   w      = roi->width;
    gfloat *in    = g_new (gfloat, (gsize) w * 4);
    gfloat *out   = g_new (gfloat, (gsize) w * 4);
    gint    y;

    for (y = 0; y < roi->height; y++)
      {
        GeglRectangle row = { roi->x, roi->y + y, w, 1 };
        gint x;

        gegl_buffer_get (in_buf, &row, 1.0, fmt, in,
                         GEGL_AUTO_ROWSTRIDE, GEGL_ABYSS_NONE);

        for (x = 0; x < w; x++)
          {
            gfloat r = in[x * 4 + 0];
            gfloat g = in[x * 4 + 1];
            gfloat b = in[x * 4 + 2];
            gfloat a = in[x * 4 + 3];
            gfloat mx, mn, c, h, s, v;

            if (a <= 0.0f)
              {
                out[x * 4 + 0] = 0.0f;
                out[x * 4 + 1] = 0.0f;
                out[x * 4 + 2] = 0.0f;
                out[x * 4 + 3] = 0.0f;
                continue;
              }

            mx = MAX (r, MAX (g, b));
            mn = MIN (r, MIN (g, b));
            c  = mx - mn;

            switch (space)
              {
              case CO_SPACE_HSL:
                {
                  gfloat l = 0.5f * (mx + mn);
                  gfloat d = 1.0f - fabsf (2.0f * l - 1.0f);

                  h = co_hue_ratio (r, g, b, mx, c);
                  s = (d > 1.0e-6f) ? c / d : 0.0f;
                  v = l;
                  break;
                }

              case CO_SPACE_HSI:
                {
                  gfloat i = (r + g + b) / 3.0f;

                  h = co_hue_cosine (r, g, b, c);
                  s = (i > 1.0e-6f) ? 1.0f - mn / i : 0.0f;
                  v = i;
                  break;
                }

              case CO_SPACE_HSY:
                /* HSY 的饱和度就是彩度 C，不再归一化；Y 用 Rec.601
                 * HSY's saturation is the raw chroma; Y is Rec.601 luma */
                h = co_hue_ratio (r, g, b, mx, c);
                s = c;
                v = 0.30f * r + 0.59f * g + 0.11f * b;
                break;

              case CO_SPACE_HSV:
              default:
                h = co_hue_ratio (r, g, b, mx, c);
                s = (mx > 1.0e-6f) ? c / mx : 0.0f;
                v = mx;
                break;
              }

            s = CLAMP (s, 0.0f, 1.0f);
            v = CLAMP (v, 0.0f, 1.0f);

            if (comp == CO_COMP_COLOR)
              {
                gfloat rr, gg, bb;
                /* 输出是 HSL 语义，色相用参数角：HSI 的余弦角要换回来
                 * The output is HSL, so use the channel-ratio angle even
                 * when the components were read in HSI. */
                gfloat hh = (space == CO_SPACE_HSI)
                            ? co_hue_ratio (r, g, b, mx, c) : h;

                co_hsl_to_rgb (hh, s, (gfloat) cl, &rr, &gg, &bb);

                out[x * 4 + 0] = rr;
                out[x * 4 + 1] = gg;
                out[x * 4 + 2] = bb;
                out[x * 4 + 3] = a;
              }
            else
              {
                gfloat o;

                if (comp == CO_COMP_HUE)
                  {
                    gfloat w = co_smoothstep (0.0f, (gfloat) fade, c);

                    o = 0.5f + w * (h / 360.0f - 0.5f);
                  }
                else if (comp == CO_COMP_SATURATION)
                  o = s;
                else
                  o = v;

                o = CLAMP (o, 0.0f, 1.0f);

                out[x * 4 + 0] = o;
                out[x * 4 + 1] = o;
                out[x * 4 + 2] = o;
                out[x * 4 + 3] = a;
              }
          }

        gegl_buffer_set (out_buf, &row, 0, fmt, out, GEGL_AUTO_ROWSTRIDE);
      }

    g_free (in);
    g_free (out);
  }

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
    "name",            "lb:component-observe",
    "title",           _("Component Observe"),
    "description",     _("Turn one colour component into a viewable image: a "
                         "grey hue / saturation / lightness map, or a colour map "
                         "with the lightness flattened. Backs the Observe menu."),
    "categories",      "generic",
    "gimp:menu-path",  "<Image>/SuperMrWang/Component",
    "gimp:menu-label", _("Component Observe"),
    NULL);
}

#endif
