/* ===========================================================================
 * SuperMrWang · GEGL 算子 / GEGL Operation
 * ---------------------------------------------------------------------------
 * id         lb:nlm-denoise
 * menu       Non-local Means Denoise
 * purpose    降噪最强的一档。普通邻域滤波只信「离得近的像素」，可噪点是随机
 *           的、离得近不等于长得像。非局部均值反过来：在全图搜「长得像」的
 *           小块（patch），按相似度加权平均。砖墙、草地、头发这种重复纹理
 *           会被大量相似块互相平均，噪点掉得干净而纹理还在。
 *           Non-local means: average similar patches found anywhere in the
 *           search window, not just nearby pixels.
 * input      任意格式，内部转 babl "CIE Lab alpha float"（D50）；alpha 不参与。
 * algorithm  Buades, Coll & Morel (2005)。对每个像素 p，在半径 S 的搜索窗里
 *           遍历 q，算 patch（半径 P）的平均平方差：
 *              d²(p,q) = Σ_{k∈patch} (L(p+k) − L(q+k))² / |patch|
 *           权重 w = exp(−d²/h²)，输出 Σw·I(q) / Σw。patch 距离只走 L 通道
 *           （感知亮度已经足够判相似，省三分之二的算力），加权平均对 L/a/b
 *           一起做，所以色度噪点也一起被抹。
 *           h 由 strength 映射；距离超过 8h² 的 q 提前终止，不参与。
 *           exp 走 256 项查表 + 线性插值 —— 直接调 expf 会把 7 亿次调用变成
 *           几十秒，查表后是几秒。
 * precision 统一在 float32 里算，写回时由 GEGL 转回缓冲格式。
 * type       GeglOperationAreaFilter（向外扩 S + P）
 * used-by    GIMP 里作为普通 GEGL 滤镜调用
 * note       这是本组里最慢的算子：耗时约按 (2S+1)²·(2P+1)² 增长。预览时把
 *           strength 调好再放大看，或者用 wavelet-denoise 先粗降一遍。
 * reference  Buades, Coll & Morel, A Non-Local Algorithm for Image Denoising,
 *            CVPR 2005
 * license    GPL-3.0-or-later，见工程根目录 LICENSE
 *            GPL-3.0-or-later, see LICENSE at the project root
 * ======================================================================== */

#include "config.h"
#include <glib/gi18n-lib.h>
#include <math.h>
#include <string.h>

#ifdef GEGL_PROPERTIES

property_double (strength, _("Strength"), 35.0)
    description (_("Filtering parameter h. Higher averages more aggressively "
                   "and starts to smear fine texture."))
    value_range (0.0, 100.0)

property_int (patch_radius, _("Patch radius"), 1)
    description (_("Half-size of the compared patch. 1 compares 3×3 blocks "
                   "(fast); 2 compares 5×5 and matches structure more reliably."))
    value_range (1, 2)

property_int (search_radius, _("Search radius"), 4)
    description (_("How far to look for similar patches. Cost grows with the "
                   "square of this."))
    value_range (2, 8)

property_boolean (luma_only, _("Luminance only"), FALSE)
    description (_("On: only the L plane is written back, a/b stay untouched. "
                   "Useful when you want to keep the colour noise intact for a "
                   "separate chroma pass."))

#else

#define GEGL_OP_AREA_FILTER
#define GEGL_OP_NAME     lb_nlm_denoise
#define GEGL_OP_C_SOURCE nlm-denoise.c
#include "gegl-op.h"

#define BAND_ROWS 48
#define NLUT      256
#define NLUT_MAX  8.0f

/* exp(−x) 的查表，x 截断到 [0, 8]。静态初始化一次。
 * Lookup table for exp(−x); x clamped to [0, 8]. */
static gfloat    nlm_lut[NLUT + 1];
static gboolean  nlm_lut_ready = FALSE;

static void
ensure_lut (void)
{
  gint i;

  if (nlm_lut_ready)
    return;
  for (i = 0; i <= NLUT; i++)
    nlm_lut[i] = expf (-NLUT_MAX * (gfloat) i / (gfloat) NLUT);
  nlm_lut_ready = TRUE;
}

static inline gfloat
lut_exp (gfloat x)
{
  gfloat t;

  if (x <= 0.0f)
    return 1.0f;
  if (x >= NLUT_MAX)
    return 0.0f;

  t = x * ((gfloat) NLUT / NLUT_MAX);
  {
    gint   i = (gint) t;
    gfloat f = t - (gfloat) i;

    return nlm_lut[i] * (1.0f - f) + nlm_lut[i + 1] * f;
  }
}

static GeglRectangle
get_bounding_box (GeglOperation *operation)
{
  GeglRectangle *in = gegl_operation_source_get_bounding_box (operation, "input");
  if (in)
    return *in;
  return *GEGL_RECTANGLE (0, 0, 0, 0);
}

/* patch 平均平方差。cut 是提前终止阈值（已经超了就不用算完）。
 * Mean squared patch distance, with early bail-out. */
static inline gfloat
patch_dist (const gfloat *L, gint w, gint h,
            gint px, gint py, gint qx, gint qy, gint P, gfloat cut)
{
  gdouble acc = 0.0;
  gint    dx, dy;

  for (dy = -P; dy <= P; dy++)
    {
      const gint ay = CLAMP (py + dy, 0, h - 1) * w;
      const gint by = CLAMP (qy + dy, 0, h - 1) * w;

      for (dx = -P; dx <= P; dx++)
        {
          gfloat d = L[ay + CLAMP (px + dx, 0, w - 1)]
                   - L[by + CLAMP (qx + dx, 0, w - 1)];
          acc += (gdouble) d * d;
        }

      if (acc > cut)
        return (gfloat) acc;
    }

  return (gfloat) (acc / (gdouble) ((2 * P + 1) * (2 * P + 1)));
}

static void
prepare (GeglOperation *operation)
{
  GeglProperties          *o  = GEGL_PROPERTIES (operation);
  GeglOperationAreaFilter *af = GEGL_OPERATION_AREA_FILTER (operation);
  gint                     S  = CLAMP (o->search_radius, 2, 8);
  gint                     P  = CLAMP (o->patch_radius, 1, 2);
  gint                     pad = S + P;

  af->left = af->right = af->top = af->bottom = pad;

  gegl_operation_set_format (operation, "input",  babl_format ("CIE Lab alpha float"));
  gegl_operation_set_format (operation, "output", babl_format ("CIE Lab alpha float"));
}

static gboolean
process (GeglOperation       *operation,
         GeglBuffer          *input,
         GeglBuffer          *output,
         const GeglRectangle *result,
         gint                 level)
{
  GeglProperties      *o  = GEGL_PROPERTIES (operation);
  const Babl          *fmt = babl_format ("CIE Lab alpha float");
  gint                 S  = CLAMP (o->search_radius, 2, 8);
  gint                 P  = CLAMP (o->patch_radius, 1, 2);
  /* h 映射得比线性更缓：h 一过 20 左右，跨边缘的 patch 距离 d² 也被压到
   * 与 h² 同量级，边缘两侧的块开始互相平均，画面从「降噪」变成「抹平」。 */
  gfloat               h  = (gfloat) (1.0 + 0.28 * CLAMP (o->strength, 0.0, 100.0));
  gfloat               h2 = h * h;
  gfloat               cut = 8.0f * h2;
  gboolean             luma_only = o->luma_only;
  const GeglRectangle *src_bb;
  GeglRectangle        bb;
  gint                 yb;

  ensure_lut ();

  src_bb = gegl_operation_source_get_bounding_box (operation, "input");
  bb = src_bb ? *src_bb : *gegl_buffer_get_extent (input);

  for (yb = result->y; yb < result->y + result->height; yb += BAND_ROWS)
    {
      gint          bh = MIN (BAND_ROWS, result->y + result->height - yb);
      gint          w = result->width;
      gint          pad = S + P;
      gint          py0 = MAX (bb.y, yb - pad);
      gint          py1 = MIN (bb.y + bb.height, yb + bh + pad);
      gint          px0 = MAX (bb.x, result->x - pad);
      gint          px1 = MIN (bb.x + bb.width, result->x + result->width + pad);
      gint          ph = py1 - py0, pw = px1 - px0;
      gint          ox = result->x - px0, oy = yb - py0;
      GeglRectangle prect = { px0, py0, pw, ph };
      GeglRectangle outr  = { result->x, yb, w, bh };
      gfloat       *in, *res, *L;
      gsize         n;
      gint          x, y, i, ch;

      if (pw <= 0 || ph <= 0)
        continue;

      n   = (gsize) pw * ph;
      in  = g_new (gfloat, n * 4);
      res = g_new (gfloat, (gsize) w * bh * 4);
      L   = g_new (gfloat, n);

      gegl_buffer_get (input, &prect, 1.0, fmt, in,
                       GEGL_AUTO_ROWSTRIDE, GEGL_ABYSS_NONE);

      for (i = 0; i < (gint) n; i++)
        L[i] = in[(gsize) i * 4];

      for (y = 0; y < bh; y++)
        {
          for (x = 0; x < w; x++)
            {
              gint    cx = ox + x, cy = oy + y;
              gfloat *ctr = in + (gsize) (cy * pw + cx) * 4;
              gdouble sum[3] = { 0.0, 0.0, 0.0 };
              gdouble wsum = 0.0;
              gint    dy, dx, c;

              for (dy = -S; dy <= S; dy++)
                {
                  gint qy = CLAMP (cy + dy, 0, ph - 1);

                  for (dx = -S; dx <= S; dx++)
                    {
                      gint    qx = CLAMP (cx + dx, 0, pw - 1);
                      gfloat  d2, wt;
                      gfloat *q;

                      if (dx == 0 && dy == 0)
                        {
                          /* 中心块权重按最大值算，保证不会被邻居压没 */
                          for (c = 0; c < 3; c++)
                            sum[c] += ctr[c];
                          wsum += 1.0;
                          continue;
                        }

                      d2 = patch_dist (L, pw, ph, cx, cy, qx, qy, P, cut);
                      wt = lut_exp (d2 / h2);
                      if (wt < 1e-4f)
                        continue;

                      q = in + (gsize) (qy * pw + qx) * 4;
                      for (c = 0; c < 3; c++)
                        sum[c] += (gdouble) wt * q[c];
                      wsum += wt;
                    }
                }

              for (c = 0; c < (luma_only ? 1 : 3); c++)
                res[(gsize) ((gsize) y * w + x) * 4 + c] =
                    (gfloat) (sum[c] / wsum);
              if (luma_only)
                {
                  res[(gsize) ((gsize) y * w + x) * 4 + 1] = ctr[1];
                  res[(gsize) ((gsize) y * w + x) * 4 + 2] = ctr[2];
                }
              res[(gsize) ((gsize) y * w + x) * 4 + 3] = ctr[3];
            }
        }

      gegl_buffer_set (output, &outr, 0, fmt, res, GEGL_AUTO_ROWSTRIDE);

      g_free (in);
      g_free (res);
      g_free (L);
    }

  return TRUE;
}

static void
gegl_op_class_init (GeglOpClass *klass)
{
  GeglOperationClass       *oclass = GEGL_OPERATION_CLASS (klass);
  GeglOperationFilterClass *fclass = GEGL_OPERATION_FILTER_CLASS (klass);

  oclass->prepare          = prepare;
  oclass->get_bounding_box = get_bounding_box;
  fclass->process          = process;

  gegl_operation_class_set_keys (oclass,
    "name",        "lb:nlm-denoise",
    "title",       _("Non-local Means Denoise"),
    "description", _("Non-local means: every pixel is replaced by a weighted "
                     "average of patches that look like its own, wherever they "
                     "are in the search window. Keeps repeated texture (bricks, "
                     "grass, hair) while removing grain. Slow by design."),
    "categories",  "generic",
    "gimp:menu-path",  "<Image>/SuperMrWang/Noise",
    "gimp:menu-label", _("Non-local Means Denoise"),
    NULL);
}

#endif
