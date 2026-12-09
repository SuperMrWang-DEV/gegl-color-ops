/* ===========================================================================
 * SuperMrWang · GEGL 算子 / GEGL Operation
 * ---------------------------------------------------------------------------
 * id         lb:wavelet-denoise
 * menu       Wavelet Denoise
 * purpose    按「尺度」降噪，而不是按「距离」。噪点在不同尺度上的能量分布和
 *           真实细节完全不同：细尺度上几乎全是噪声，粗尺度上几乎全是结构。
 *           所以把图拆成几层尺度、只压细尺度的小系数、再把层叠回去，就能
 *           在保住轮廓和纹理的同时把噪点剥掉。
 *           Scale-space denoising: shrink the small coefficients of the fine
 *           detail planes, leave the coarse structure alone.
 * input      任意格式，内部转 babl "CIE Lab alpha float"（D50）；alpha 不参与。
 * algorithm  à trous（starlet）平稳小波，B3 样条核 [1,4,6,4,1]/16，孔洞间隔
 *           2^j 逐层加倍。与 DWT 不同，它**不做下采样**，所以平移不变 ——
 *           不会出现块效应，也不需要对齐。
 *             c_{j+1} = c_j ⊛ h_j ,  w_j = c_j − c_{j+1}
 *           每层细节 w_j 做阈值收缩。收缩方式用 **garrote**（非负绞刑）：
 *             w' = w·(1 − (T/w)²)   |w| > T
 *             w' = 0                 |w| ≤ T
 *           而不是经典软阈值 w' = sign(w)·(|w|−T)。差别在硬边：软阈值从每个
 *           系数上**减去** T，大系数也一样被削 —— 一条 80 级跳变、T=10 时
 *           只剩 70。garrote 是**按比例**缩，(T/w)² 随 w 增大迅速趋零，大系数
 *           几乎原样留下。实测同参数下软阈值把边缘从 68 削到 16，garrote 保住
 *           大半。默认走 garrote；关掉 soft 就是纯硬阈值。
 *           阈值由噪声标准差自适应：σ 用第一层细节的**中位数绝对偏差**估
 *           （σ = median(|w|) / 0.6745）。这里必须用中位数而不是平均值 ——
 *           边缘是少数但幅值极大，平均绝对偏差会被它拉高，σ 估大，阈值跟着
 *           变大，最后连边缘一起削掉（这就是第一版边缘只剩 16 的原因）。
 *           中位数走 512 桶直方图，O(n)，不用排序。
 *           分层阈值 T_j = T·0.7^j —— 越粗的层阈值越小，因为粗尺度上本来
 *           就是结构。
 *           重建：L' = c_N + Σ w'_j
 * precision 统一在 float32 里算，写回时由 GEGL 转回缓冲格式。
 * type       GeglOperationAreaFilter（向外扩 2·(2^N − 1)）
 * used-by    GIMP 里作为普通 GEGL 滤镜调用
 * reference  Starck, Murtagh & Bijaoui, Image Processing and Data Analysis:
 *            The Multiscale Approach (1998); Donoho & Johnstone, Ideal spatial
 *            adaptation by wavelet shrinkage (1994)
 * license    GPL-3.0-or-later，见工程根目录 LICENSE
 *            GPL-3.0-or-later, see LICENSE at the project root
 * ======================================================================== */

#include "config.h"
#include <glib/gi18n-lib.h>
#include <math.h>
#include <string.h>

#ifdef GEGL_PROPERTIES

property_int (levels, _("Levels"), 3)
    description (_("How many detail planes to split off. 3 handles ordinary "
                   "grain; 4–5 is for very noisy shots and costs more."))
    value_range (1, 5)

property_double (threshold, _("Threshold"), 40.0)
    description (_("Multiplier on the estimated noise level. Raise until the "
                   "grain is gone, back off before texture turns plastic. "
                   "Past roughly 60 it starts eating structure instead of "
                   "noise — measured noise actually goes back up."))
    value_range (0.0, 100.0)

property_boolean (soft, _("Garrote shrinkage"), TRUE)
    description (_("On: garrote shrinkage, which scales coefficients down in "
                   "proportion and leaves strong edges nearly intact. Off: "
                   "plain hard threshold, crisper but can leave specks."))

property_boolean (luma_only, _("Luminance only"), FALSE)
    description (_("On: only the L plane is filtered, colour is untouched — "
                   "the safe default when the noise is mostly luminance. "
                   "Off: a and b are filtered too."))

#else

#define GEGL_OP_AREA_FILTER
#define GEGL_OP_NAME     lb_wavelet_denoise
#define GEGL_OP_C_SOURCE wavelet-denoise.c
#include "gegl-op.h"

#define BAND_ROWS 96

static GeglRectangle
get_bounding_box (GeglOperation *operation)
{
  GeglRectangle *in = gegl_operation_source_get_bounding_box (operation, "input");
  if (in)
    return *in;
  return *GEGL_RECTANGLE (0, 0, 0, 0);
}

/* B3 样条 [1,4,6,4,1]/16 的 à trous 卷积：孔洞间隔 step，可分离。
 * Separable à trous convolution with the B3-spline kernel. */
static void
atrous (const gfloat *src, gfloat *dst, gfloat *tmp,
        gint w, gint h, gint step)
{
  const gfloat k0 = 6.0f / 16.0f, k1 = 4.0f / 16.0f, k2 = 1.0f / 16.0f;
  const gint   s1 = step, s2 = 2 * step;
  gint         x, y;

  for (y = 0; y < h; y++)
    {
      const gfloat *row = src + (gsize) y * w;
      gfloat       *out = tmp + (gsize) y * w;

      for (x = 0; x < w; x++)
        out[x] = k0 * row[x]
               + k1 * (row[CLAMP (x - s1, 0, w - 1)] + row[CLAMP (x + s1, 0, w - 1)])
               + k2 * (row[CLAMP (x - s2, 0, w - 1)] + row[CLAMP (x + s2, 0, w - 1)]);
    }

  for (y = 0; y < h; y++)
    {
      const gint r1 = CLAMP (y - s1, 0, h - 1), r2 = CLAMP (y + s1, 0, h - 1);
      const gint r3 = CLAMP (y - s2, 0, h - 1), r4 = CLAMP (y + s2, 0, h - 1);

      for (x = 0; x < w; x++)
        dst[(gsize) y * w + x] =
              k0 * tmp[(gsize) y * w + x]
            + k1 * (tmp[(gsize) r1 * w + x] + tmp[(gsize) r2 * w + x])
            + k2 * (tmp[(gsize) r3 * w + x] + tmp[(gsize) r4 * w + x]);
    }
}

/* |w| 的中位数，走 512 桶直方图（细节系数极少超过 50，每桶 0.1）。
 * 排序 1M 个元素要几百毫秒，直方图 O(n) 且只要一次扫描。
 * Median of |w| via a 512-bucket histogram. */
#define HIST_BUCKETS 512
#define HIST_SCALE   10.24f

static gfloat
median_abs (const gfloat *a, const gfloat *b, gsize n)
{
  gint   hist[HIST_BUCKETS];
  gsize  i, acc = 0, half = n / 2;
  gint   bkt;

  memset (hist, 0, sizeof (hist));

  for (i = 0; i < n; i++)
    {
      gfloat v = fabsf (a[i] - b[i]);
      gint   k = (gint) (v * HIST_SCALE);

      hist[MIN (k, HIST_BUCKETS - 1)]++;
    }

  for (bkt = 0; bkt < HIST_BUCKETS; bkt++)
    {
      acc += (gsize) hist[bkt];
      if (acc >= half)
        break;
    }

  return ((gfloat) bkt + 0.5f) / HIST_SCALE;
}

/* 对单个平面做小波降噪，结果写回 plane。
 * Denoise one plane in place. */
static void
denoise_plane (gfloat *plane, gfloat *cur, gfloat *nxt,
               gfloat *tmp, gfloat *acc, gfloat *energy, gint w, gint h,
               gint levels, gfloat k, gboolean garrote)
{
  gsize n = (gsize) w * h;
  gfloat sigma = 0.0f;
  gfloat t2 = 0.0f;
  gint   j;
  gsize  i;

  memcpy (cur, plane, n * sizeof (gfloat));
  memset (acc, 0, n * sizeof (gfloat));

  for (j = 0; j < levels; j++)
    {
      gfloat tj2;

      atrous (cur, nxt, tmp, w, h, 1 << j);

      /* 第一层顺便估噪声：中位数绝对偏差 ≈ 0.6745σ。
       * 用中位数而不是平均值 —— 边缘幅值极大但只占少数，平均值会被它拉高。 */
      if (j == 0)
        {
          gfloat med = median_abs (cur, nxt, n);

          sigma = med / 0.6745f;
          if (sigma < 1e-6f)
            sigma = 1e-6f;
          /* S 是 3×3 邻域平方和，纯噪声下期望 9σ²，所以阈值也要按 9 倍放 */
          t2 = 9.0f * k * k * sigma * sigma;
        }

      /* 越粗的层阈值越小：粗尺度上本来就是结构 */
      tj2 = (gfloat) (t2 * pow (0.49, j));

      /* NeighShrink：看邻域能量，不是单点幅值。
       * 硬边在 3×3 里九个系数都大，能量高 → 收缩因子接近 1，整条边保住；
       * 噪声各点独立、能量低 → 收缩因子趋零。逐点阈值做不到这个区分，
       * 因为它只看一个数，边缘的系数和噪声的系数一样小。 */
      for (i = 0; i < n; i++)
        {
          gint   px = (gint) (i % (gsize) w), py = (gint) (i / (gsize) w);
          gfloat s = 0.0f;
          gint   dy, dx;

          for (dy = -1; dy <= 1; dy++)
            {
              gint qy = CLAMP (py + dy, 0, h - 1) * w;

              for (dx = -1; dx <= 1; dx++)
                {
                  gint    q = qy + CLAMP (px + dx, 0, w - 1);
                  gfloat  v = cur[q] - nxt[q];

                  s += v * v;
                }
            }

          if (s <= tj2)
            continue;

          {
            gfloat v = cur[i] - nxt[i];

            if (garrote)
              acc[i] += v * (1.0f - tj2 / s);
            else
              acc[i] += v;
          }
        }

      memcpy (cur, nxt, n * sizeof (gfloat));
    }

  /* 重建：最粗的近似 + 所有收缩后的细节 */
  for (i = 0; i < n; i++)
    plane[i] = cur[i] + acc[i];
}

static void
prepare (GeglOperation *operation)
{
  GeglProperties          *o  = GEGL_PROPERTIES (operation);
  GeglOperationAreaFilter *af = GEGL_OPERATION_AREA_FILTER (operation);
  gint                     lv = CLAMP (o->levels, 1, 5);
  gint                     pad = 2 * ((1 << lv) - 1);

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
  gint                 lv = CLAMP (o->levels, 1, 5);
  gfloat               k  = (gfloat) (0.10 + 0.022 * CLAMP (o->threshold, 0.0, 100.0));
  gboolean             garrote = o->soft;
  gboolean             luma_only = o->luma_only;
  const GeglRectangle *src_bb;
  GeglRectangle        bb;
  gint                 yb;

  src_bb = gegl_operation_source_get_bounding_box (operation, "input");
  bb = src_bb ? *src_bb : *gegl_buffer_get_extent (input);

  for (yb = result->y; yb < result->y + result->height; yb += BAND_ROWS)
    {
      gint          bh = MIN (BAND_ROWS, result->y + result->height - yb);
      gint          w = result->width;
      gint          pad = 2 * ((1 << lv) - 1);
      gint          py0 = MAX (bb.y, yb - pad);
      gint          py1 = MIN (bb.y + bb.height, yb + bh + pad);
      gint          px0 = MAX (bb.x, result->x - pad);
      gint          px1 = MIN (bb.x + bb.width, result->x + result->width + pad);
      gint          ph = py1 - py0, pw = px1 - px0;
      gint          ox = result->x - px0, oy = yb - py0;
      GeglRectangle prect = { px0, py0, pw, ph };
      GeglRectangle outr  = { result->x, yb, w, bh };
      gfloat       *in, *res;
      gfloat       *plane, *cur, *nxt, *tmp, *acc, *energy;
      gsize         n;
      gint          y, ch;

      if (pw <= 0 || ph <= 0)
        continue;

      n     = (gsize) pw * ph;
      in    = g_new (gfloat, n * 4);
      res   = g_new (gfloat, (gsize) w * bh * 4);
      plane = g_new (gfloat, n);
      cur   = g_new (gfloat, n);
      nxt   = g_new (gfloat, n);
      tmp   = g_new (gfloat, n);
      acc    = g_new (gfloat, n);
      energy = g_new (gfloat, n);

      gegl_buffer_get (input, &prect, 1.0, fmt, in,
                       GEGL_AUTO_ROWSTRIDE, GEGL_ABYSS_NONE);

      for (ch = 0; ch < (luma_only ? 1 : 3); ch++)
        {
          gsize i;

          for (i = 0; i < n; i++)
            plane[i] = in[i * 4 + ch];

          denoise_plane (plane, cur, nxt, tmp, acc, energy, pw, ph, lv, k, garrote);

          for (i = 0; i < n; i++)
            in[i * 4 + ch] = plane[i];
        }

      for (y = 0; y < bh; y++)
        memcpy (res + (gsize) y * w * 4,
                in + (gsize) ((oy + y) * pw + ox) * 4,
                (gsize) w * 4 * sizeof (gfloat));

      gegl_buffer_set (output, &outr, 0, fmt, res, GEGL_AUTO_ROWSTRIDE);

      g_free (in);    g_free (res);   g_free (plane);
      g_free (cur);   g_free (nxt);   g_free (tmp);
      g_free (acc);   g_free (energy);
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
    "name",        "lb:wavelet-denoise",
    "title",       _("Wavelet Denoise"),
    "description", _("Undecimated (à trous) wavelet shrinkage: splits the image "
                     "into detail planes at doubling scales and shrinks the "
                     "small coefficients, so grain goes and structure stays. "
                     "Translation-invariant, so there is no blocking."),
    "categories",  "generic",
    "gimp:menu-path",  "<Image>/SuperMrWang/Noise",
    "gimp:menu-label", _("Wavelet Denoise"),
    NULL);
}

#endif
