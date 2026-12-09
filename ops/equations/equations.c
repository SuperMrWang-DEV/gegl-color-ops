/* ===========================================================================
 * SuperMrWang · GEGL 算子 / GEGL Operation
 * ---------------------------------------------------------------------------
 * id         lb:equations
 * menu       Equations
 * purpose    给每个像素写公式。四个通道各一个表达式，能引用 r/g/b/a、坐标
 *            x/y、整幅尺寸 w/h、归一化坐标 u/v，可以调 sin/cos/floor/clamp/
 *            mix/step/smoothstep/noise/fbm 等 31 个函数。这是 Affinity Photo
 *            独有的 Equations 滤镜——PS 与 GIMP 都没有等价物（GIMP 的
 *            Script-Fu 是给整幅图写脚本，不是给单个像素写公式）。
 *            Write a formula per pixel. One expression per channel, with
 *            access to r/g/b/a, the pixel coordinates x/y, the image size
 *            w/h, normalised u/v, and 31 functions. This is Affinity Photo's
 *            Equations filter, which neither Photoshop nor GIMP has: GIMP's
 *            Script-Fu scripts the whole image, not each pixel.
 * algorithm  表达式在 prepare/process 里编译成 RPN 栈指令（common/expr.h），
 *            之后逐像素只是一次数组遍历 + 一个 switch。常数进独立池，指令
 *            8 字节，栈深 48。
 *            编译失败不改变像素——整幅原样透传，并把错误记在 GIMP 的警告里。
 *            四个通道各编各的；Alpha 留空表示保持原值。
 *            Expressions compile to RPN once, then each pixel is one array
 *            walk and a switch. A failed compile passes the image through
 *            untouched and logs the error instead of writing garbage.
 *            默认在 sRGB 编码值上算（0..1 与滑杆读数一致，与 Affinity 一致）；
 *            linear 开关切到线性光，给线性工作流用。
 *            Works on sRGB-encoded values by default, like Affinity; the
 *            linear switch evaluates in linear light instead.
 * type       GeglOperationFilter（逐像素，但读 x/y 所以不是 point filter）
 *            Per-pixel, but it reads x/y, so it is not a point filter.
 * reference  Affinity Photo → Filters → Distort → Equations
 * license    GPL-3.0-or-later，见工程根目录 LICENSE
 *            GPL-3.0-or-later, see LICENSE at the project root
 * ======================================================================== */

#include "config.h"
#include <glib/gi18n-lib.h>
#include <math.h>

#include "expr.h"

#ifdef GEGL_PROPERTIES

enum_start (lb_equations_space)
  enum_value (LB_EQ_ENCODED, "encoded", "sRGB")
  enum_value (LB_EQ_LINEAR,  "linear",  "Linear")
enum_end (LbEquationsSpace)

property_string (expr_r, _("Red"), "r")
    description (_("Formula for the red channel. Available: r g b a (this "
                   "pixel, 0–1), x y (pixel coordinates), w h (image size), "
                   "u v (normalised 0–1), seed. Functions: abs floor ceil "
                   "round trunc sign sqrt exp log log10 sin cos tan asin acos "
                   "atan atan2 pow min max mod step clamp mix smoothstep if "
                   "fract noise cell fbm turb. Constants pi and e."))

property_string (expr_g, _("Green"), "g")
    description (_("Formula for the green channel, same vocabulary as Red."))

property_string (expr_b, _("Blue"), "b")
    description (_("Formula for the blue channel, same vocabulary as Red."))

property_string (expr_a, _("Alpha"), "")
    description (_("Formula for the alpha channel. Leave empty to keep the "
                   "original alpha — most edits should not touch it."))

property_enum (space, _("Evaluate in"), LbEquationsSpace, lb_equations_space,
               LB_EQ_ENCODED)
    description (_("sRGB evaluates the encoded values, so r = 0.5 is the grey "
                   "the colour picker calls 128 and the numbers match what you "
                   "see. Linear evaluates light intensity: mixing two colours "
                   "with mix() then matches a physical blend, but 0.5 is a much "
                   "darker grey than it looks."))

property_boolean (clamp, _("Clamp to 0–1"), TRUE)
    description (_("Keep results inside the displayable range. Turn it off "
                   "when you are writing to a 32-bit float image and want the "
                   "overshoot to survive."))

#else

#define GEGL_OP_FILTER
#define GEGL_OP_NAME     lb_equations
#define GEGL_OP_C_SOURCE equations.c
#include "gegl-op.h"

/* 编译结果挂在 GObject 的 qdata 上，对象销毁时自动释放。
 *
 * 为什么要一把锁、而且要在 prepare 里建：GEGL 按 tile 多线程调 process，
 * 两个线程同时 g_object_set_qdata_full 会各建一份、后写的覆盖先写的，
 * 先建的那份指针立刻悬空 —— 实测 200×200 的图偶尔段错误、300×300 反而
 * 正常，纯看线程调度。改成 prepare 里建好、锁住编译，process 只读。 */
typedef struct
{
  gchar   *src[4];
  LbExpr   ex[4];
  gboolean ok[4];
  gboolean built;
  gchar    err[160];
  GMutex   lock;
} EqState;

static GQuark state_quark = 0;

static void
state_free (gpointer p)
{
  EqState *st = p;
  gint     i;

  for (i = 0; i < 4; i++)
    {
      lb_expr_free (&st->ex[i]);
      g_free (st->src[i]);
    }
  g_mutex_clear (&st->lock);
  g_free (st);
}

static EqState *
state_for (GeglOperation *operation)
{
  EqState *st = g_object_get_qdata (G_OBJECT (operation), state_quark);

  if (!st)
    {
      st = g_new0 (EqState, 1);
      g_mutex_init (&st->lock);
      g_object_set_qdata_full (G_OBJECT (operation), state_quark, st,
                               state_free);
    }
  return st;
}

/* 四条表达式与上次编译的是否一致。字符串比较比编译便宜得多，而 GEGL 会在
 * 参数没变的情况下反复调 process（每个 tile 一次）。 */
static gboolean
same_sources (EqState *st, GeglProperties *o)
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
build (EqState *st, GeglProperties *o)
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

      st->ok[i] = lb_expr_compile (&st->ex[i], src[i]);

      /* 空串是「这一路不动」，不算错误；非空却编译失败才要留话。 */
      if (!st->ok[i] && src[i] && *src[i] && !st->err[0])
        g_strlcpy (st->err, st->ex[i].err, sizeof (st->err));
    }

  st->built = TRUE;

  if (st->err[0])
    g_warning ("lb:equations: %s", st->err);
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
  const Babl     *fmt = (o->space == LB_EQ_LINEAR)
                          ? babl_format ("RGBA float")
                          : babl_format ("R'G'B'A float");
  EqState        *st  = state_for (operation);

  gegl_operation_set_format (operation, "input", fmt);
  gegl_operation_set_format (operation, "output", fmt);

  /* 编译放在这里：prepare 在渲染开始前跑一次，process 只管读。
   * 参数一变 GEGL 会重新 prepare，所以不会用到过期的表达式。 */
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
  const Babl          *fmt = (o->space == LB_EQ_LINEAR)
                               ? babl_format ("RGBA float")
                               : babl_format ("R'G'B'A float");
  EqState             *st = state_for (operation);
  const GeglRectangle *bb;
  GeglRectangle        whole;
  gfloat              *buf;
  LbExprCtx            ctx;
  gdouble              inv_w, inv_h;
  gint                 x, y, w, h;

  if (!result || result->width <= 0 || result->height <= 0)
    return TRUE;

  /* 正常情况 prepare 已经建好；没建就是上游没走 prepare，原样透传。 */
  if (!st->built)
    return TRUE;

  /* 没有任何一条表达式能编译 —— 原样透传，一个像素都不动。 */
  if (!st->ok[0] && !st->ok[1] && !st->ok[2] && !st->ok[3])
    return TRUE;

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

  buf = g_new (gfloat, (gsize) result->width * result->height * 4);
  gegl_buffer_get (input, result, 1.0, fmt, buf, GEGL_AUTO_ROWSTRIDE,
                   GEGL_ABYSS_NONE);

  for (y = 0; y < result->height; y++)
    {
      for (x = 0; x < result->width; x++)
        {
          gfloat *px = buf + ((gsize) y * result->width + x) * 4;
          gint    ax = result->x + x;
          gint    ay = result->y + y;

          ctx.v[LB_V_R] = px[0];
          ctx.v[LB_V_G] = px[1];
          ctx.v[LB_V_B] = px[2];
          ctx.v[LB_V_A] = px[3];
          ctx.v[LB_V_X] = ax;
          ctx.v[LB_V_Y] = ay;
          ctx.v[LB_V_W] = w;
          ctx.v[LB_V_H] = h;
          ctx.v[LB_V_U] = (ax + 0.5) * inv_w;
          ctx.v[LB_V_V] = (ay + 0.5) * inv_h;
          ctx.v[LB_V_SEED] = 0.0;

          if (st->ok[0])
            px[0] = finish (lb_expr_eval (&st->ex[0], &ctx), clamp);
          if (st->ok[1])
            px[1] = finish (lb_expr_eval (&st->ex[1], &ctx), clamp);
          if (st->ok[2])
            px[2] = finish (lb_expr_eval (&st->ex[2], &ctx), clamp);
          if (st->ok[3])
            px[3] = finish (lb_expr_eval (&st->ex[3], &ctx), clamp);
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

  state_quark = g_quark_from_static_string ("lb-equations-state");

  oclass->prepare = prepare;
  fclass->process = process;

  gegl_operation_class_set_keys (oclass,
    "name",        "lb:equations",
    "title",       _("Equations"),
    "description", _("Write a formula per channel: r/g/b/a, coordinates x/y, "
                     "size w/h, 31 functions from sin to fbm. Affinity "
                     "Photo's Equations, which neither Photoshop nor GIMP "
                     "has."),
    "categories",  "generic",
    "gimp:menu-path",  "<Image>/SuperMrWang/Pixel",
    "gimp:menu-label", _("Equations"),
    NULL);
}

#endif
