/* ===========================================================================
 * SuperMrWang · GEGL 算子 / GEGL Operation
 * ---------------------------------------------------------------------------
 * id         lb:chroma-denoise
 * menu       Chroma Denoise
 * purpose    把「亮度噪点」和「彩色噪点」分开处理 —— 这是高 ISO 照片真正的
 *           降噪方式。彩色噪点（红绿斑、紫边块）要用大半径、只在色度上抹；
 *           亮度噪点要用小半径、保边地抹。两者混在一起做，要么彩斑去不掉，
 *           要么细节全糊。
 *           Separate luminance and chroma denoising — what high-ISO photos need.
 * input      任意格式，内部转 babl "CIE Lab alpha float"（D50）；alpha 不参与。
 * algorithm  色度（a/b）：L 引导的 guided filter（He 2010）。
 *             1. mean_I / mean_p / corr_I / corr_Ip   ← 半径 R 的方框均值
 *             2. a = cov(I,p) / (var(I) + eps)，b = mean_p − a·mean_I
 *             3. q = mean(a)·I + mean(b)（再来一次方框均值）
 *           引导图是 L，所以 a/b 的平滑**不会跨亮度边缘**——红蓝交界处不会
 *           串出一条脏色边，这是普通大半径高斯糊 a/b 做不到的。
 *           亮度（L）：sigma 滤波（Lee 1983），只平均和中心像素接近的邻居。
 *           方框均值走前缀和式滑动窗，O(1) 每像素，半径随便开多大。
 * precision 统一在 float32 里算，写回时由 GEGL 转回缓冲格式。
 * type       GeglOperationAreaFilter（向外扩 2R + r_luma）
 * used-by    GIMP 里作为普通 GEGL 滤镜调用
 * reference  Adobe Camera Raw「细节 → 减少杂色」的亮度/颜色两个滑块；
 *            He, Sun & Tang, Guided Image Filtering, ECCV 2010
 * license    GPL-3.0-or-later，见工程根目录 LICENSE
 *            GPL-3.0-or-later, see LICENSE at the project root
 * ======================================================================== */

#include "config.h"
#include <glib/gi18n-lib.h>
#include <math.h>
#include <string.h>

#ifdef GEGL_PROPERTIES

property_double (chroma_strength, _("Chroma strength"), 70.0)
    description (_("How much colour speckle is removed. This is the slider that "
                   "kills red and green blotches on high-ISO shots."))
    value_range (0.0, 100.0)

property_int (chroma_radius, _("Chroma radius"), 8)
    description (_("Neighbourhood radius for colour. Colour noise is coarse, so "
                   "this wants to be much larger than the luminance radius."))
    value_range (1, 40)
    ui_range (2, 24)

property_double (chroma_edge, _("Chroma edge protection"), 30.0)
    description (_("How strongly colour smoothing is held back at luminance "
                   "edges. Raise it if edges start bleeding colour."))
    value_range (0.0, 100.0)

property_double (luma_strength, _("Luma strength"), 0.0)
    description (_("Luminance noise removal. Left at 0 by default: colour noise "
                   "is usually the ugly half, and luminance smoothing costs "
                   "detail."))
    value_range (0.0, 100.0)

property_int (luma_radius, _("Luma radius"), 2)
    description (_("Neighbourhood radius for luminance. Small radii keep grain "
                   "structure; large radii flatten it."))
    value_range (1, 5)

property_double (luma_detail, _("Luma preserve detail"), 20.0)
    description (_("Shrinks the luminance averaging threshold so fine texture "
                   "survives."))
    value_range (0.0, 100.0)

#else

#define GEGL_OP_AREA_FILTER
#define GEGL_OP_NAME     lb_chroma_denoise
#define GEGL_OP_C_SOURCE chroma-denoise.c
#include "gegl-op.h"

#define BAND_ROWS 96

/* 邻域算子的输出尺寸必须与输入一致。The output must stay the size of input. */
static GeglRectangle
get_bounding_box (GeglOperation *operation)
{
  GeglRectangle *in = gegl_operation_source_get_bounding_box (operation, "input");
  if (in)
    return *in;
  return *GEGL_RECTANGLE (0, 0, 0, 0);
}

/* 一次完整的方框均值：先横后竖，滑动窗，O(1) 每像素。
 * 边界按 clamp 处理 —— 只在 pad 区有偏差，输出区不受影响。
 * One full box mean, sliding window in both directions. */
static void
box_mean (const gfloat *src, gfloat *dst, gfloat *tmp,
          gint w, gint h, gint r)
{
  const gdouble inv = 1.0 / (gdouble) (2 * r + 1);
  gint          x, y, i;

  for (y = 0; y < h; y++)
    {
      const gfloat *row = src + (gsize) y * w;
      gfloat       *out = tmp + (gsize) y * w;
      gdouble       acc = 0.0;

      for (i = -r; i <= r; i++)
        acc += row[CLAMP (i, 0, w - 1)];

      for (x = 0; x < w; x++)
        {
          out[x] = (gfloat) (acc * inv);
          acc -= row[CLAMP (x - r, 0, w - 1)];
          acc += row[CLAMP (x + r + 1, 0, w - 1)];
        }
    }

  for (x = 0; x < w; x++)
    {
      gdouble acc = 0.0;

      for (i = -r; i <= r; i++)
        acc += tmp[(gsize) CLAMP (i, 0, h - 1) * w + x];

      for (y = 0; y < h; y++)
        {
          dst[(gsize) y * w + x] = (gfloat) (acc * inv);
          acc -= tmp[(gsize) CLAMP (y - r, 0, h - 1) * w + x];
          acc += tmp[(gsize) CLAMP (y + r + 1, 0, h - 1) * w + x];
        }
    }
}

static void
prepare (GeglOperation *operation)
{
  GeglProperties          *o  = GEGL_PROPERTIES (operation);
  GeglOperationAreaFilter *af = GEGL_OPERATION_AREA_FILTER (operation);
  gint                     cr = CLAMP (o->chroma_radius, 1, 40);
  gint                     lr = CLAMP (o->luma_radius, 1, 5);
  /* guided filter 是两层方框串联，色度要 2·cr；亮度 sigma 只要 lr。 */
  gint                     pad = MAX (2 * cr, lr);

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
  gint                 cr = CLAMP (o->chroma_radius, 1, 40);
  gint                 lr = CLAMP (o->luma_radius, 1, 5);
  gdouble              cw = CLAMP (o->chroma_strength, 0.0, 100.0) / 100.0;
  gdouble              lw = CLAMP (o->luma_strength, 0.0, 100.0) / 100.0;
  /* eps 是方差阈值：L 的量程 0–100，eps=20..320 对应「标准差 4.5..18 以内算同质」 */
  gfloat               eps = (gfloat) (20.0 + 3.0 * CLAMP (o->chroma_edge, 0.0, 100.0));
  /* L 的量程是 0–100，不是 0–1：阈值也要按 100 给，否则 |ΔL|/lt 一下就爆表，
   * 邻居全被排除，亮度降噪等于没开。 */
  gfloat               lt = (gfloat) (30.0 * lw);
  const GeglRectangle *src_bb;
  GeglRectangle        bb;
  gint                 yb;

  lt *= (gfloat) (1.0 - 0.8 * CLAMP (o->luma_detail, 0.0, 100.0) / 100.0);
  if (lt < 1e-6f)
    lt = 1e-6f;

  src_bb = gegl_operation_source_get_bounding_box (operation, "input");
  bb = src_bb ? *src_bb : *gegl_buffer_get_extent (input);

  for (yb = result->y; yb < result->y + result->height; yb += BAND_ROWS)
    {
      gint          bh = MIN (BAND_ROWS, result->y + result->height - yb);
      gint          w = result->width;
      gint          pad = MAX (2 * cr, lr);
      gint          py0 = MAX (bb.y, yb - pad);
      gint          py1 = MIN (bb.y + bb.height, yb + bh + pad);
      gint          px0 = MAX (bb.x, result->x - pad);
      gint          px1 = MIN (bb.x + bb.width, result->x + result->width + pad);
      gint          ph = py1 - py0, pw = px1 - px0;
      gint          ox = result->x - px0, oy = yb - py0;
      GeglRectangle prect = { px0, py0, pw, ph };
      GeglRectangle outr  = { result->x, yb, w, bh };
      gfloat       *in, *res;
      gsize         n;
      gint          x, y, i;

      if (pw <= 0 || ph <= 0)
        continue;

      n   = (gsize) pw * ph;
      in  = g_new (gfloat, n * 4);
      res = g_new (gfloat, (gsize) w * bh * 4);

      gegl_buffer_get (input, &prect, 1.0, fmt, in,
                       GEGL_AUTO_ROWSTRIDE, GEGL_ABYSS_NONE);

      /* ---- 亮度 L：sigma 滤波（保边邻域平均） ---- */
      if (lw > 0.0)
        {
          for (y = 0; y < bh; y++)
            for (x = 0; x < w; x++)
              {
                gint    cx = ox + x, cy = oy + y;
                gfloat *ctr = in + (gsize) (cy * pw + cx) * 4;
                gdouble acc = 0.0, wsum = 0.0;
                gint    dy, dx;

                for (dy = -lr; dy <= lr; dy++)
                  {
                    gint qy = CLAMP (cy + dy, 0, ph - 1);
                    for (dx = -lr; dx <= lr; dx++)
                      {
                        gint    qx = CLAMP (cx + dx, 0, pw - 1);
                        gfloat  v = in[(gsize) (qy * pw + qx) * 4];
                        gfloat  d = fabsf (v - ctr[0]) / lt;
                        gfloat  ww = 1.0f - d * d;

                        if (ww <= 0.0f)
                          continue;
                        acc += ww * v;
                        wsum += ww;
                      }
                  }
                if (wsum > 0.0)
                  ctr[0] = (gfloat) (ctr[0] + lw * (acc / wsum - ctr[0]));
              }
        }

      /* ---- 色度 a/b：L 引导的 guided filter ---- */
      if (cw > 0.0)
        {
          gfloat *I   = g_new (gfloat, n);
          gfloat *p   = g_new (gfloat, n);
          gfloat *tmp = g_new (gfloat, n);
          gfloat *mI  = g_new (gfloat, n);
          gfloat *mp  = g_new (gfloat, n);
          gfloat *cI  = g_new (gfloat, n);
          gfloat *cIp = g_new (gfloat, n);
          gfloat *va  = g_new (gfloat, n);
          gfloat *ab  = g_new (gfloat, n);
          gint    ch;

          for (i = 0; i < (gint) n; i++)
            {
              I[i] = in[(gsize) i * 4];
              cI[i] = I[i] * I[i];
            }
          box_mean (I, mI, tmp, pw, ph, cr);
          box_mean (cI, va, tmp, pw, ph, cr);   /* va 先存 mean(I²) */

          for (ch = 1; ch <= 2; ch++)
            {
              for (i = 0; i < (gint) n; i++)
                {
                  p[i]   = in[(gsize) i * 4 + ch];
                  cIp[i] = I[i] * p[i];
                }
              box_mean (p,  mp,  tmp, pw, ph, cr);
              box_mean (cIp, cI, tmp, pw, ph, cr);   /* cI 复用为 mean(I·p) */

              /* a = cov / (var + eps)，b = mean_p − a·mean_I */
              for (i = 0; i < (gint) n; i++)
                {
                  gfloat var = va[i] - mI[i] * mI[i];
                  gfloat cov = cI[i] - mI[i] * mp[i];
                  gfloat a   = cov / (var + eps);

                  ab[i] = a;
                  cIp[i] = mp[i] - a * mI[i];   /* 复用 cIp 存 b */
                }
              box_mean (ab,  p,   tmp, pw, ph, cr);   /* mean_a */
              box_mean (cIp, mp,  tmp, pw, ph, cr);   /* mean_b */

              for (i = 0; i < (gint) n; i++)
                {
                  gfloat q = p[i] * I[i] + mp[i];
                  gfloat v = in[(gsize) i * 4 + ch];

                  in[(gsize) i * 4 + ch] = (gfloat) (v + cw * (q - v));
                }
            }

          g_free (I);  g_free (p);   g_free (tmp);
          g_free (mI); g_free (mp);  g_free (cI);
          g_free (cIp); g_free (va); g_free (ab);
        }

      /* 只拷结果区（含 alpha），其余带宽是给邻域用的 */
      for (y = 0; y < bh; y++)
        memcpy (res + (gsize) y * w * 4,
                in + (gsize) ((oy + y) * pw + ox) * 4,
                (gsize) w * 4 * sizeof (gfloat));

      gegl_buffer_set (output, &outr, 0, fmt, res, GEGL_AUTO_ROWSTRIDE);

      g_free (in);
      g_free (res);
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
    "name",        "lb:chroma-denoise",
    "title",       _("Chroma Denoise"),
    "description", _("Separates colour noise from luminance noise: a/b are "
                     "smoothed over a large radius with the luminance channel "
                     "as guide, so colour speckle disappears without bleeding "
                     "across edges. Luminance gets its own edge-preserving pass."),
    "categories",  "generic",
    "gimp:menu-path",  "<Image>/SuperMrWang/Noise",
    "gimp:menu-label", _("Chroma Denoise"),
    NULL);
}

#endif
