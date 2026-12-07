/* ===========================================================================
 * SuperMrWang · GEGL 算子 / GEGL Operation
 * ---------------------------------------------------------------------------
 * id         lb:dither
 * menu       Dither
 * purpose    把连续色调压成少量色阶，用点阵的疏密骗过眼睛。弗洛伊德-斯坦伯格
 *            误差扩散是主角，另外还给 Atkinson（老 Mac）与几种更「柔」或
 *            更「硬」的扩散核，以及 Bayer 有序抖动与纯阈值做对照。
 *            Compresses continuous tone into a few levels so that dot density
 *            is read as tone. Floyd-Steinberg is the headline; Atkinson and a
 *            few other kernels are here for different grain, plus Bayer
 *            ordered dithering and a plain threshold for comparison.
 * algorithm  逐像素扫描，量化到 levels 级，把误差按核权重甩给还没处理的邻居：
 *              · 弗洛伊德-斯坦伯格  7/16 右，3/16 左下，5/16 下，1/16 右下
 *              · Atkinson           6 × 1/8，同行给到 x+2，还漏 1/4（高对比）
 *              · Sierra Lite        2/4 右，1/4 左下，1/4 下
 *              · Burkes / Stucki / Jarvis-Judice-Ninke  两行或三行的宽核
 *            Bayer 与阈值不用扩散：阈值取自 4×4 / 8×8 有序矩阵，没有方向性
 *            的「斜纹」，但会出现规则的十字纹。
 *            Scan order is raster; serpentine flips every other row so the
 *            FS diagonal worm does not line up into visible stripes.
 *            误差在 sRGB 编码值上扩散（与 Photoshop、与所有教程一致）。
 *            按物理光强扩散会让 50% 灰只剩 21.6% 的白点，整幅发闷 ——
 *            GEGL 自带的 gegl:dither 就是这个行为。想要那种结果可开 linear。
 *            Diffusion runs in sRGB-encoded values, like Photoshop and every
 *            tutorial. Diffusing in linear light turns 50% grey into 21.6%
 *            white dots and the whole image goes muddy; that is what
 *            gegl:dither does. Tick linear to get that behaviour instead.
 * type       GeglOperationFilter（误差扩散跨行串行依赖，不能按 tile 并行）
 *            The error buffer carries across rows, so a tile-parallel pass
 *            would leave seams. The whole buffer is rendered once and cached,
 *            then tiles are copied out of the cache.
 * reference  R. Floyd, L. Steinberg, "An Adaptive Algorithm for Spatial
 *            Greyscale", Proc. SID 17(2):75-77, 1976
 * license    GPL-3.0-or-later，见工程根目录 LICENSE
 *            GPL-3.0-or-later, see LICENSE at the project root
 * ======================================================================== */

#include "config.h"
#include <glib/gi18n-lib.h>
#include <math.h>
#include <string.h>

#ifdef GEGL_PROPERTIES

enum_start (lb_dither_algorithm)
  enum_value (LB_DITHER_FS,        "floyd-steinberg", "Floyd–Steinberg")
  enum_value (LB_DITHER_ATKINSON,  "atkinson",        "Atkinson")
  enum_value (LB_DITHER_SIERRA,    "sierra-lite",     "Sierra Lite")
  enum_value (LB_DITHER_BURKES,    "burkes",          "Burkes")
  enum_value (LB_DITHER_STUCKI,    "stucki",          "Stucki")
  enum_value (LB_DITHER_JARVIS,    "jarvis",          "Jarvis–Judice–Ninke")
  enum_value (LB_DITHER_BAYER4,    "bayer-4",         "Bayer 4×4")
  enum_value (LB_DITHER_BAYER8,    "bayer-8",         "Bayer 8×8")
  enum_value (LB_DITHER_RANDOM,    "random",          "White Noise")
  enum_value (LB_DITHER_THRESHOLD, "threshold",       "Threshold")
enum_end (LbDitherAlgorithm)

enum_start (lb_dither_mode)
  enum_value (LB_DITHER_GREY,    "grey",    "Grey")
  enum_value (LB_DITHER_DUOTONE, "duotone", "Duotone")
  enum_value (LB_DITHER_RGB,     "rgb",     "Colour")
enum_end (LbDitherMode)

property_enum (algorithm, _("Algorithm"), LbDitherAlgorithm, lb_dither_algorithm,
               LB_DITHER_FS)
    description (_("Error diffusion kernels differ in how far they carry the "
                   "error. Floyd–Steinberg is the reference; Atkinson drops a "
                   "quarter of it and goes hard and high contrast, like the "
                   "original Macintosh. Bayer and Threshold do not diffuse at "
                   "all and give a regular pattern."))

property_int (levels, _("Levels per channel"), 2)
    description (_("Tones per channel after quantising. 2 is pure black and "
                   "white; 4 gives the four-tone look of early newsprint."))
    value_range (2, 16)
    ui_range (2, 8)

property_enum (mode, _("Output"), LbDitherMode, lb_dither_mode, LB_DITHER_GREY)
    description (_("Grey dithers luminance and writes it to all three "
                   "channels. Duotone maps the same ramp from black to the ink "
                   "colour. Colour dithers each channel on its own and keeps "
                   "the hue."))

property_color (ink, _("Ink colour"), "#d94f2b")
    description (_("Second colour of the duotone ramp. Ignored in the other "
                   "two modes."))
    ui_meta ("visible", "mode {duotone}")

property_double (strength, _("Diffusion"), 100.0)
    description (_("How much of the quantisation error is passed on. Below "
                   "100% the image keeps less texture and drifts towards the "
                   "nearest tone; above 100% it gets grainier."))
    value_range (0.0, 150.0)
    ui_range (0.0, 150.0)
    ui_meta ("unit", "percent")

property_boolean (serpentine, _("Serpentine scan"), TRUE)
    description (_("Reverse every other row. Stops Floyd–Steinberg's diagonal "
                   "error trail from lining up into visible stripes."))

property_boolean (linear, _("Diffuse in linear light"), FALSE)
    description (_("Physically correct but visually darker: a 50% grey patch "
                   "comes out as 21.6% white dots, because sRGB 50% is only "
                   "21.6% of the light. Off matches Photoshop."))

property_int (seed, _("Seed"), 1)
    description (_("Only used by White Noise. Same seed, same speckle."))
    value_range (0, 999999)


#else

#define GEGL_OP_FILTER
#define GEGL_OP_NAME     lb_dither
#define GEGL_OP_C_SOURCE dither.c
#include "gegl-op.h"

/* GEGL 的 properties 结构只放 property_* 宏，装不下缓存这种运行时状态。
 * 挂到 GObject 的 qdata 上，对象销毁时自动释放。 */
typedef struct
{
  GeglBuffer   *cache;
  GeglRectangle rect;
  gint          level;
  gint          algorithm;
  gint          levels;
  gint          mode;
  gint          serpentine;
  gint          linear;
  gint          seed;
  gdouble       strength;
  gfloat        ink[4];
  gboolean      valid;
  GMutex        lock;
} DitherState;

static GQuark state_quark = 0;

static void
state_free (gpointer p)
{
  DitherState *st = p;

  if (st->cache)
    g_object_unref (st->cache);
  g_mutex_clear (&st->lock);
  g_free (st);
}

static DitherState *
state_for (GeglOperation *operation)
{
  DitherState *st = g_object_get_qdata (G_OBJECT (operation), state_quark);

  if (!st)
    {
      st = g_new0 (DitherState, 1);
      g_object_set_qdata_full (G_OBJECT (operation), state_quark, st,
                               state_free);
    }
  return st;
}

/* ---------------------------------------------------------------- 扩散核 --- */

typedef struct
{
  gint   dx;
  gint   dy;
  gfloat w;
} Tap;

typedef struct
{
  gfloat self;          /* 同行下一个像素（dx = +1, dy = 0） */
  gint   ntaps;
  Tap    taps[12];      /* dy = 0 是同行更远的像素；dy >= 1 是后续行 */
} Kernel;

/* 同行的 dx = +1 由 self 处理；Atkinson 的 x+2 放在 taps 里当 dy = 0 */
static const Kernel KERNELS[] = {
  /* Floyd–Steinberg: 7/16 右，3/16 左下，5/16 下，1/16 右下 */
  { 7.0f / 16.0f, 3, { { -1, 1, 3.0f / 16.0f },
                       {  0, 1, 5.0f / 16.0f },
                       {  1, 1, 1.0f / 16.0f } } },
  /* Atkinson: 六份 1/8，总和 3/4，剩下的 1/4 直接丢掉 */
  { 1.0f / 8.0f, 5, { {  2, 0, 1.0f / 8.0f },
                       { -1, 1, 1.0f / 8.0f },
                       {  0, 1, 1.0f / 8.0f },
                       {  1, 1, 1.0f / 8.0f },
                       {  0, 2, 1.0f / 8.0f } } },
  /* Sierra Lite: 2/4 右，1/4 左下，1/4 下 */
  { 2.0f / 4.0f, 2, { { -1, 1, 1.0f / 4.0f },
                       {  0, 1, 1.0f / 4.0f } } },
  /* Burkes: 两行，X 8 4 / 2 4 8 4 2，总 32 */
  { 8.0f / 32.0f, 6, { {  2, 0,  4.0f / 32.0f },
                       { -2, 1,  2.0f / 32.0f },
                       { -1, 1,  4.0f / 32.0f },
                       {  0, 1,  8.0f / 32.0f },
                       {  1, 1,  4.0f / 32.0f },
                       {  2, 1,  2.0f / 32.0f } } },
  /* Stucki: X 8 4 / 2 4 8 4 2 / 1 2 4 2 1，总 42 */
  { 8.0f / 42.0f, 10, { {  2, 0,  4.0f / 42.0f },
                        { -2, 1,  2.0f / 42.0f },
                        { -1, 1,  4.0f / 42.0f },
                        {  0, 1,  8.0f / 42.0f },
                        {  1, 1,  4.0f / 42.0f },
                        {  2, 1,  2.0f / 42.0f },
                        { -2, 2,  1.0f / 42.0f },
                        { -1, 2,  2.0f / 42.0f },
                        {  0, 2,  4.0f / 42.0f },
                        {  1, 2,  2.0f / 42.0f },
                        {  2, 2,  1.0f / 42.0f } } },
  /* Jarvis–Judice–Ninke: X 7 5 / 3 5 7 5 3 / 1 3 5 3 1，总 48 */
  { 7.0f / 48.0f, 11, { {  2, 0,  5.0f / 48.0f },
                        { -2, 1,  3.0f / 48.0f },
                        { -1, 1,  5.0f / 48.0f },
                        {  0, 1,  7.0f / 48.0f },
                        {  1, 1,  5.0f / 48.0f },
                        {  2, 1,  3.0f / 48.0f },
                        { -2, 2,  1.0f / 48.0f },
                        { -1, 2,  3.0f / 48.0f },
                        {  0, 2,  5.0f / 48.0f },
                        {  1, 2,  3.0f / 48.0f },
                        {  2, 2,  1.0f / 48.0f } } },
};

/* 4×4 与 8×8 的 Bayer 阈值矩阵，值域 0..n²-1 */
static const gint BAYER4[16] = {
   0,  8,  2, 10,
  12,  4, 14,  6,
   3, 11,  1,  9,
  15,  7, 13,  5
};

static const gint BAYER8[64] = {
   0, 32,  8, 40,  2, 34, 10, 42,
  48, 16, 56, 24, 50, 18, 58, 26,
  12, 44,  4, 36, 14, 46,  6, 38,
  60, 28, 52, 20, 62, 30, 54, 22,
   3, 35, 11, 43,  1, 33,  9, 41,
  51, 19, 59, 27, 49, 17, 57, 25,
  15, 47,  7, 39, 13, 45,  5, 37,
  63, 31, 55, 23, 61, 29, 53, 21
};

/* ---------------------------------------------------------------- 工具 --- */

static inline gfloat
quantise (gfloat v, gint levels)
{
  gfloat step = 1.0f / (gfloat) (levels - 1);
  gfloat q    = floorf (v / step + 0.5f) * step;
  return CLAMP (q, 0.0f, 1.0f);
}

/* 有序抖动：v 落在第几档由阈值 t（0..1）决定
 * Ordered dithering: the threshold t decides which side of the boundary v
 * falls on. t = 0.5 degenerates to plain rounding. */
static inline gfloat
quantise_threshold (gfloat v, gfloat t, gint levels)
{
  gfloat step = 1.0f / (gfloat) (levels - 1);
  gfloat q    = floorf (v / step + t) * step;
  return CLAMP (q, 0.0f, 1.0f);
}

/* sRGB 编码值上的亮度权重（Rec. 709，与 PS 的灰度一致） */
static inline gfloat
luma (const gfloat *p)
{
  return 0.2126f * p[0] + 0.7152f * p[1] + 0.0722f * p[2];
}

static void
read_ink (GeglColor *c, const Babl *fmt, gfloat out[4])
{
  gfloat px[4] = { 1.0f, 1.0f, 1.0f, 1.0f };

  out[0] = out[1] = out[2] = out[3] = 1.0f;
  if (!c)
    return;

  gegl_color_get_pixel (c, fmt, px);
  out[0] = px[0];
  out[1] = px[1];
  out[2] = px[2];
}

/* ------------------------------------------------------- 误差扩散主循环 --- */

/* 一行一行扫，误差写进三个滚动缓冲：
 *   r0  本行还没走到的像素（上一行传下来的 + 本行刚甩过去的）
 *   r1  下一行
 *   r2  下下行（Atkinson / Burkes / Stucki / Jarvis 会用到）
 * 每行结束把三个指针往下滚一格。
 */
static void
run_diffusion (const gfloat    *buf,
               gfloat          *out,
               gint             w,
               gint             h,
               const Kernel    *k,
               gint             levels,
               gfloat           strength,
               gboolean         serpentine,
               gint             mode,
               const gfloat    *ink)
{
  gfloat *r0 = g_new0 (gfloat, (gsize) (w + 2) * 3);
  gfloat *r1 = g_new0 (gfloat, (gsize) (w + 2) * 3);
  gfloat *r2 = g_new0 (gfloat, (gsize) (w + 2) * 3);
  gint    y;

  for (y = 0; y < h; y++)
    {
      const gfloat *row = buf + (gsize) y * w * 4;
      gfloat       *o   = out + (gsize) y * w * 4;
      gint          dir = (serpentine && (y & 1)) ? -1 : 1;
      gint          i;

      for (i = 0; i < w; i++)
        {
          gint x = (dir > 0) ? i : (w - 1 - i);

          if (mode == LB_DITHER_RGB)
            {
              gint c;

              for (c = 0; c < 3; c++)
                {
                  gfloat v   = CLAMP (row[x * 4 + c] + r0[(x + 1) * 3 + c], -1.0f, 2.0f);
                  gfloat q   = quantise (v, levels);
                  gfloat err = (v - q) * strength;
                  gint   t;

                  o[x * 4 + c] = q;

                  for (t = 0; t < k->ntaps; t++)
                    {
                      gint   xx = x + dir * k->taps[t].dx;
                      gfloat *dst;

                      if (xx < 0 || xx >= w)
                        continue;
                      dst = (k->taps[t].dy == 0) ? r0
                          : (k->taps[t].dy == 1) ? r1 : r2;
                      dst[(xx + 1) * 3 + c] += err * k->taps[t].w;
                    }

                  {
                    gint xx = x + dir;

                    if (xx >= 0 && xx < w)
                      r0[(xx + 1) * 3 + c] += err * k->self;
                  }
                }
            }
          else
            {
              gfloat v   = CLAMP (luma (row + x * 4) + r0[(x + 1) * 3], -1.0f, 2.0f);
              gfloat q   = quantise (v, levels);
              gfloat err = (v - q) * strength;
              gint   t;

              if (mode == LB_DITHER_GREY)
                {
                  o[x * 4 + 0] = q;
                  o[x * 4 + 1] = q;
                  o[x * 4 + 2] = q;
                }
              else
                {
                  o[x * 4 + 0] = q * ink[0];
                  o[x * 4 + 1] = q * ink[1];
                  o[x * 4 + 2] = q * ink[2];
                }

              for (t = 0; t < k->ntaps; t++)
                {
                  gint   xx = x + dir * k->taps[t].dx;
                  gfloat *dst;

                  if (xx < 0 || xx >= w)
                    continue;
                  dst = (k->taps[t].dy == 0) ? r0
                      : (k->taps[t].dy == 1) ? r1 : r2;
                  dst[(xx + 1) * 3] += err * k->taps[t].w;
                }

              {
                gint xx = x + dir;

                if (xx >= 0 && xx < w)
                  r0[(xx + 1) * 3] += err * k->self;
              }
            }

          o[x * 4 + 3] = row[x * 4 + 3];
        }

      /* 滚一行：r0 ← r1 ← r2 ← 旧的 r0（清空） */
      {
        gfloat *tmp = r0;
        r0 = r1;
        r1 = r2;
        r2 = tmp;
        memset (r2, 0, sizeof (gfloat) * (gsize) (w + 2) * 3);
      }
    }

  g_free (r0);
  g_free (r1);
  g_free (r2);
}

/* ------------------------------------------------------- 有序 / 阈值 ---- */

static void
run_ordered (const gfloat *buf,
             gfloat       *out,
             gint          w,
             gint          h,
             gint          algorithm,
             gint          levels,
             gint          seed,
             gint          mode,
             const gfloat *ink)
{
  GRand *rnd = g_rand_new_with_seed (seed ? (guint32) seed : 1u);
  gint   y;

  for (y = 0; y < h; y++)
    {
      const gfloat *row = buf + (gsize) y * w * 4;
      gfloat       *o   = out + (gsize) y * w * 4;
      gint          x;

      for (x = 0; x < w; x++)
        {
          gfloat t;

          if (algorithm == LB_DITHER_BAYER4)
            t = (BAYER4[(y & 3) * 4 + (x & 3)] + 0.5f) / 16.0f;
          else if (algorithm == LB_DITHER_BAYER8)
            t = (BAYER8[(y & 7) * 8 + (x & 7)] + 0.5f) / 64.0f;
          else if (algorithm == LB_DITHER_RANDOM)
            t = (gfloat) g_rand_double (rnd);
          else
            t = 0.5f;

          if (mode == LB_DITHER_RGB)
            {
              gint c;

              for (c = 0; c < 3; c++)
                o[x * 4 + c] = quantise_threshold (row[x * 4 + c], t, levels);
            }
          else
            {
              gfloat q = quantise_threshold (luma (row + x * 4), t, levels);
              gint   c;

              for (c = 0; c < 3; c++)
                o[x * 4 + c] = (mode == LB_DITHER_GREY) ? q : q * ink[c];
            }

          o[x * 4 + 3] = row[x * 4 + 3];
        }
    }

  g_rand_free (rnd);
}

/* ------------------------------------------------------------- 整幅渲染 --- */

static void
render_whole (GeglOperation       *operation,
              GeglBuffer          *input,
              const Babl          *fmt,
              const GeglRectangle *rect,
              DitherState         *st)
{
  GeglProperties *o = GEGL_PROPERTIES (operation);
  gsize           n = (gsize) rect->width * rect->height * 4;
  gfloat         *buf = g_new (gfloat, n);
  gfloat         *out = g_new (gfloat, n);
  gfloat          ink[4];

  gegl_buffer_get (input, rect, 1.0, fmt, buf, GEGL_AUTO_ROWSTRIDE,
                   GEGL_ABYSS_NONE);

  read_ink (o->ink, fmt, ink);

  if (o->algorithm >= LB_DITHER_BAYER4)
    {
      run_ordered (buf, out, rect->width, rect->height, o->algorithm,
                   o->levels, o->seed, o->mode, ink);
    }
  else
    {
      gint k = (gint) o->algorithm;

      if (k < 0 || k >= (gint) G_N_ELEMENTS (KERNELS))
        k = 0;
      run_diffusion (buf, out, rect->width, rect->height, &KERNELS[k],
                     o->levels, (gfloat) (o->strength / 100.0),
                     o->serpentine, o->mode, ink);
    }

  if (st->cache && !gegl_rectangle_equal (&st->rect, rect))
    {
      g_object_unref (st->cache);
      st->cache = NULL;
    }

  if (!st->cache)
    st->cache = gegl_buffer_new (rect, fmt);

  gegl_buffer_set (st->cache, rect, 0, fmt, out, GEGL_AUTO_ROWSTRIDE);

  st->rect       = *rect;
  st->algorithm  = (gint) o->algorithm;
  st->levels     = o->levels;
  st->mode       = (gint) o->mode;
  st->serpentine = o->serpentine ? 1 : 0;
  st->linear     = o->linear ? 1 : 0;
  st->seed       = o->seed;
  st->strength   = o->strength;
  st->ink[0]     = ink[0];
  st->ink[1]     = ink[1];
  st->ink[2]     = ink[2];
  st->ink[3]     = ink[3];

  g_free (buf);
  g_free (out);
}

/* 参数指纹：任何一个变了都要重画整幅 */
static gboolean
cache_matches (DitherState         *st,
               GeglProperties      *o,
               const GeglRectangle *rect,
               gint                 level,
               const gfloat         ink[4])
{
  if (!st->valid || !st->cache)
    return FALSE;
  if (st->level != level)
    return FALSE;
  if (!gegl_rectangle_equal (&st->rect, rect))
    return FALSE;
  if (st->algorithm  != (gint) o->algorithm)            return FALSE;
  if (st->levels     != o->levels)                      return FALSE;
  if (st->mode       != (gint) o->mode)                 return FALSE;
  if (st->serpentine != (o->serpentine ? 1 : 0))        return FALSE;
  if (st->linear     != (o->linear ? 1 : 0))            return FALSE;
  if (st->seed       != o->seed)                        return FALSE;
  if (fabs (st->strength - o->strength) > 1e-9)         return FALSE;
  if (fabs (st->ink[0] - ink[0]) > 1e-6)                return FALSE;
  if (fabs (st->ink[1] - ink[1]) > 1e-6)                return FALSE;
  if (fabs (st->ink[2] - ink[2]) > 1e-6)                return FALSE;
  return TRUE;
}

/* ---------------------------------------------------------------- GEGL --- */

static void
prepare (GeglOperation *operation)
{
  GeglProperties *o = GEGL_PROPERTIES (operation);
  const Babl     *fmt = o->linear ? babl_format ("RGBA float")
                                  : babl_format ("R'G'B'A float");
  DitherState    *st;

  gegl_operation_set_format (operation, "input", fmt);
  gegl_operation_set_format (operation, "output", fmt);

  /* 参数或输入变了，整幅缓存作废 */
  st = state_for (operation);
  g_mutex_lock (&st->lock);
  st->valid = FALSE;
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
  const Babl          *fmt = o->linear ? babl_format ("RGBA float")
                                       : babl_format ("R'G'B'A float");
  const GeglRectangle *bb = gegl_operation_source_get_bounding_box (operation,
                                                                    "input");
  GeglRectangle        whole;
  DitherState         *st = state_for (operation);
  gfloat               ink[4];
  gfloat              *buf;

  /* 误差扩散要看到整幅，缓存键里的 rect 就是整幅而不是这一块 tile。
   * level > 0 时 result 已经是缩放后的坐标，包围盒同样要缩。 */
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

  /* result 必须整个落在 whole 里，否则说明上游给的包围盒不可信 */
  {
    GeglRectangle inter;

    if (!gegl_rectangle_intersect (&inter, &whole, result) ||
        inter.width != result->width || inter.height != result->height)
      whole = *result;
  }

  read_ink (o->ink, fmt, ink);

  g_mutex_lock (&st->lock);

  if (!cache_matches (st, o, &whole, level, ink))
    {
      render_whole (operation, input, fmt, &whole, st);
      st->level = level;
      st->valid = TRUE;
    }

  buf = g_new (gfloat, (gsize) result->width * result->height * 4);
  gegl_buffer_get (st->cache, result, 1.0, fmt, buf, GEGL_AUTO_ROWSTRIDE,
                   GEGL_ABYSS_NONE);
  gegl_buffer_set (output, result, 0, fmt, buf, GEGL_AUTO_ROWSTRIDE);
  g_free (buf);

  g_mutex_unlock (&st->lock);

  return TRUE;
}

static void
gegl_op_class_init (GeglOpClass *klass)
{
  GeglOperationClass       *oclass = GEGL_OPERATION_CLASS (klass);
  GeglOperationFilterClass *fclass = GEGL_OPERATION_FILTER_CLASS (klass);

  state_quark = g_quark_from_static_string ("lb-dither-state");

  oclass->prepare = prepare;
  fclass->process = process;

  gegl_operation_class_set_keys (oclass,
    "name",        "lb:dither",
    "title",       _("Dither"),
    "description", _("Quantise to a few levels and scatter the error, so a "
                     "stipple of dots reads as continuous tone. Floyd–"
                     "Steinberg, Atkinson, Sierra, Burkes, Stucki, Jarvis, "
                     "Bayer 4×4/8×8 and plain threshold."),
    "categories",  "generic",
    "gimp:menu-path",  "<Image>/SuperMrWang/Pixel",
    "gimp:menu-label", _("Dither"),
    NULL);
}

#endif
