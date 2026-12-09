/* ===========================================================================
 * SuperMrWang · GEGL 算子 / GEGL Operation
 * ---------------------------------------------------------------------------
 * id         lb:procedural-texture
 * menu       Procedural Texture
 * purpose    不用画、用公式长出一张纹理。跟 Equations 共用同一个表达式引擎，
 *            但这里不吃输入像素——四个通道的公式从坐标算起，结果直接写满
 *            整幅。fbm/turb 给云和石头，cell 给马赛克和砖，noise 给沙。
 *            Grow a texture from a formula instead of painting one. Same
 *            expression engine as Equations, but the input pixels are
 *            ignored: the four channels are computed from coordinates alone.
 *            This is Affinity Photo's Procedural Texture; PS has Clouds and
 *            Fibers, GIMP has noise generators, neither lets you write the
 *            function.
 * algorithm  x = 像素横坐标 / scale，y 同理 —— scale 就是「多少个像素算一个
 *            纹理单位」，调大特征变大。u/v 仍是 0..1 的归一化坐标，w/h 是
 *            像素尺寸。seed 直接进噪声的格点哈希，所以换 seed 是换一张完全
 *            不同的纹理，而不是平移。
 *            x = pixel_x / scale, likewise y: scale is how many pixels make
 *            one texture unit. seed goes into the noise hash, so changing it
 *            gives a different texture rather than a shifted one.
 *            先算 RGB 再算 A，A 默认常数 1（不透明）。
 * type       GeglOperationFilter（忽略输入，覆写输出）
 * reference  Affinity Photo → Filters → Colours → Procedural Texture
 * license    GPL-3.0-or-later，见工程根目录 LICENSE
 *            GPL-3.0-or-later, see LICENSE at the project root
 * ======================================================================== */

#include "config.h"
#include <glib/gi18n-lib.h>
#include <math.h>

#include "expr.h"

#ifdef GEGL_PROPERTIES

enum_start (lb_tex_space)
  enum_value (LB_TEX_ENCODED, "encoded", "sRGB")
  enum_value (LB_TEX_LINEAR,  "linear",  "Linear")
enum_end (LbTexSpace)

property_string (expr_r, _("Red"), "mix(0.15, 0.85, fbm(x, y))")
    description (_("Formula for the red channel. x and y are pixel "
                   "coordinates divided by Scale; u and v are 0–1 across the "
                   "image. noise/cell/fbm/turb give you the randomness."))

property_string (expr_g, _("Green"), "mix(0.15, 0.85, fbm(x, y))")
    description (_("Formula for the green channel."))

property_string (expr_b, _("Blue"), "mix(0.15, 0.85, fbm(x, y))")
    description (_("Formula for the blue channel. Identical expressions on "
                   "all three give a grey texture; offset the coordinates to "
                   "get colour variation."))

property_string (expr_a, _("Alpha"), "1")
    description (_("Formula for the alpha channel. 1 is opaque. Use "
                   "smoothstep() on a noise field for a torn edge."))

property_double (scale, _("Scale"), 100.0)
    description (_("How many pixels make one texture unit. Larger values zoom "
                   "the texture in — the same formula covers the image with "
                   "fewer, bigger blobs."))
    value_range (1.0, 4000.0)
    ui_range (10.0, 500.0)
    ui_gamma (2.0)

property_int (seed, _("Seed"), 0)
    description (_("Shifts the noise lattice. A different seed is a different "
                   "texture, not a moved one."))
    value_range (0, 9999)

property_enum (space, _("Evaluate in"), LbTexSpace, lb_tex_space,
               LB_TEX_ENCODED)
    description (_("sRGB evaluates the encoded values, so 0.5 is mid grey. "
                   "Linear evaluates light intensity, which is what you want "
                   "when the texture feeds a physical blend."))

property_boolean (clamp, _("Clamp to 0–1"), TRUE)
    description (_("Keep results inside the displayable range. Turn it off for "
                   "32-bit float work where the overshoot matters."))

#else

#define GEGL_OP_FILTER
#define GEGL_OP_NAME     lb_procedural_texture
#define GEGL_OP_C_SOURCE procedural-texture.c
#include "gegl-op.h"

/* 与 lb:equations 同一套：qdata 存编译结果，prepare 里建、加锁编译，
 * process 只读。GEGL 按 tile 多线程调 process，边读边重建会踩到已释放的
 * 指令数组（200×200 偶尔段错误、300×300 反而正常）。 */
typedef struct
{
  gchar   *src[4];
  LbExpr   ex[4];
  gboolean ok[4];
  gboolean built;
  gchar    err[160];
  GMutex   lock;
} TexState;

static GQuark state_quark = 0;

static void
state_free (gpointer p)
{
  TexState *st = p;
  gint      i;

  for (i = 0; i < 4; i++)
    {
      lb_expr_free (&st->ex[i]);
      g_free (st->src[i]);
    }
  g_mutex_clear (&st->lock);
  g_free (st);
}

static TexState *
state_for (GeglOperation *operation)
{
  TexState *st = g_object_get_qdata (G_OBJECT (operation), state_quark);

  if (!st)
    {
      st = g_new0 (TexState, 1);
      g_mutex_init (&st->lock);
      g_object_set_qdata_full (G_OBJECT (operation), state_quark, st,
                               state_free);
    }
  return st;
}

static gboolean
same_sources (TexState *st, GeglProperties *o)
{
  if (!st->built)
    return FALSE;
  if (g_strcmp0 (st->src[0], o->expr_r) != 0) return FALSE;
  if (g_strcmp0 (st->src[1], o->expr_g) != 0) return FALSE;
  if (g_strcmp0 (st->src[2], o->expr_b) != 0) return FALSE;
  if (g_strcmp0 (st->src[3], o->expr_a) != 0) return FALSE;
  return TRUE;
}

static void
build (TexState *st, GeglProperties *o)
{
  const gchar *src[4];
  gint         i;

  if (same_sources (st, o))
    return;

  src[0] = o->expr_r;
  src[1] = o->expr_g;
  src[2] = o->expr_b;
  src[3] = o->expr_a;

  st->err[0] = '\0';

  for (i = 0; i < 4; i++)
    {
      lb_expr_free (&st->ex[i]);
      g_free (st->src[i]);
      st->src[i] = g_strdup (src[i]);
      st->ok[i]  = lb_expr_compile (&st->ex[i], src[i]);

      if (!st->ok[i] && src[i] && *src[i] && !st->err[0])
        g_strlcpy (st->err, st->ex[i].err, sizeof (st->err));
    }

  st->built = TRUE;

  if (st->err[0])
    g_warning ("lb:procedural-texture: %s", st->err);
}

static inline gfloat
finish (gdouble v, gboolean clamp)
{
  if (isnan (v) || isinf (v))
    return 0.0f;
  if (clamp)
    return (gfloat) CLAMP (v, 0.0, 1.0);
  return (gfloat) v;
}

static void
prepare (GeglOperation *operation)
{
  GeglProperties *o   = GEGL_PROPERTIES (operation);
  const Babl     *fmt = (o->space == LB_TEX_LINEAR)
                          ? babl_format ("RGBA float")
                          : babl_format ("R'G'B'A float");
  TexState       *st  = state_for (operation);

  gegl_operation_set_format (operation, "input", fmt);
  gegl_operation_set_format (operation, "output", fmt);

  g_mutex_lock (&st->lock);
  build (st, o);
  g_mutex_unlock (&st->lock);
}

static gboolean
process (GeglOperation       *operation,
         GeglBuffer          *input,
         GeglBuffer          *output,
         const GeglRectangle *result,
         gint                 level)
{
  GeglProperties      *o = GEGL_PROPERTIES (operation);
  gboolean             clamp = o->clamp;
  const Babl          *fmt = (o->space == LB_TEX_LINEAR)
                               ? babl_format ("RGBA float")
                               : babl_format ("R'G'B'A float");
  TexState            *st = state_for (operation);
  const GeglRectangle *bb;
  GeglRectangle        whole;
  gfloat              *buf;
  LbExprCtx            ctx;
  gdouble              inv_w, inv_h, inv_scale;
  gint                 x, y, w, h;

  if (!result || result->width <= 0 || result->height <= 0)
    return TRUE;

  /* prepare 里已经编译好；没编就是上游没走 prepare，输出全透明。 */
  if (!st->built)
    {
      buf = g_new0 (gfloat, (gsize) result->width * result->height * 4);
      gegl_buffer_set (output, result, 0, fmt, buf, GEGL_AUTO_ROWSTRIDE);
      g_free (buf);
      return TRUE;
    }

  /* 一条都编译不出来就没有纹理可长，输出全透明，而不是留下上一帧的残影 */
  if (!st->ok[0] && !st->ok[1] && !st->ok[2] && !st->ok[3])
    {
      buf = g_new0 (gfloat, (gsize) result->width * result->height * 4);
      gegl_buffer_set (output, result, 0, fmt, buf, GEGL_AUTO_ROWSTRIDE);
      g_free (buf);
      return TRUE;
    }

  bb = gegl_operation_source_get_bounding_box (operation, "input");
  if (bb && bb->width > 0 && bb->height > 0)
    {
      whole = *bb;
      if (level > 0)
        {
          gint s = 1 << level;

          whole.x      >>= level;
          whole.y      >>= level;
          whole.width   = MAX (1, (whole.width  + s - 1) >> level);
          whole.height  = MAX (1, (whole.height + s - 1) >> level);
        }
    }
  else
    {
      whole = *result;
    }

  w = MAX (1, whole.width);
  h = MAX (1, whole.height);
  inv_w = 1.0 / (gdouble) w;
  inv_h = 1.0 / (gdouble) h;
  inv_scale = 1.0 / MAX (1.0, o->scale);

  buf = g_new (gfloat, (gsize) result->width * result->height * 4);

  for (y = 0; y < result->height; y++)
    {
      for (x = 0; x < result->width; x++)
        {
          gfloat *px = buf + ((gsize) y * result->width + x) * 4;
          gint    ax = result->x + x;
          gint    ay = result->y + y;

          ctx.v[LB_V_R] = 0.0;
          ctx.v[LB_V_G] = 0.0;
          ctx.v[LB_V_B] = 0.0;
          ctx.v[LB_V_A] = 1.0;
          ctx.v[LB_V_X] = (ax + 0.5) * inv_scale;
          ctx.v[LB_V_Y] = (ay + 0.5) * inv_scale;
          ctx.v[LB_V_W] = w;
          ctx.v[LB_V_H] = h;
          ctx.v[LB_V_U] = (ax + 0.5) * inv_w;
          ctx.v[LB_V_V] = (ay + 0.5) * inv_h;
          ctx.v[LB_V_SEED] = (gdouble) o->seed;

          px[0] = st->ok[0] ? finish (lb_expr_eval (&st->ex[0], &ctx), clamp) : 0.0f;
          px[1] = st->ok[1] ? finish (lb_expr_eval (&st->ex[1], &ctx), clamp) : 0.0f;
          px[2] = st->ok[2] ? finish (lb_expr_eval (&st->ex[2], &ctx), clamp) : 0.0f;
          px[3] = st->ok[3] ? finish (lb_expr_eval (&st->ex[3], &ctx), clamp) : 1.0f;
        }
    }

  gegl_buffer_set (output, result, 0, fmt, buf, GEGL_AUTO_ROWSTRIDE);
  g_free (buf);

  return TRUE;
}

static void
gegl_op_class_init (GeglOpClass *klass)
{
  GeglOperationClass       *oclass = GEGL_OPERATION_CLASS (klass);
  GeglOperationFilterClass *fclass = GEGL_OPERATION_FILTER_CLASS (klass);

  state_quark = g_quark_from_static_string ("lb-procedural-texture-state");

  oclass->prepare = prepare;
  fclass->process = process;

  gegl_operation_class_set_keys (oclass,
    "name",        "lb:procedural-texture",
    "title",       _("Procedural Texture"),
    "description", _("Grow a texture from a formula: noise, cell, fbm and "
                     "turb over the pixel coordinates, one expression per "
                     "channel. Affinity Photo's Procedural Texture."),
    "categories",  "generic",
    "gimp:menu-path",  "<Image>/SuperMrWang/Pixel",
    "gimp:menu-label", _("Procedural Texture"),
    NULL);
}

#endif
