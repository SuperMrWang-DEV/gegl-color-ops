/* ===========================================================================
 * SuperMrWang · 色相/饱和度的共用公式 / shared Hue-Saturation maths
 * ---------------------------------------------------------------------------
 * purpose   三个算子共用同一套像素公式，避免「改一处、另两处漂移」：
 *             lb:hue-saturation        六色带版（对话框挂的就是它）
 *             lb:hue-saturation-basic  全图三滑杆版
 *             lb:hue-range-basic       单色族版
 *
 *           规范来源：tools/ref_hue_sat_basic.py（用户给定代码的逐字转录 +
 *           浮点版）。明度与饱和度这两个公式就是「PS 行为」与「朴素 HSL
 *           加法」的分界线：
 *
 *             明度  正：c + t(1-c)   向白插值（screen 中性灰）
 *                   负：c(1+t)       向黑插值（multiply 中性灰）
 *             饱和度 正：s/(1-x)      双曲放大，x=1 时极限为满饱和
 *                   负：s(1+x)       线性收缩，x=-1 时归零
 *
 *           朴素做法（s+ds、l+dl）在明度上会把纯红 +50 直接推成白、-50
 *           推成黑；饱和度负值会把中等饱和直接推成灰。两者都与 PS 不符。
 *           The naive s+ds / l+dl forms turn pure red into white at +50
 *           lightness and into black at -50, and flatten mid saturation to
 *           grey at -50; both disagree with Photoshop. These two functions
 *           are where the difference lives.
 *
 * note      头文件里的函数都带 hs_ 前缀，`static inline`，每个 .c 各自
 *           内联一份，没有链接期符号。
 *
 * license   GPL-3.0-or-later，见工程根目录 LICENSE
 * =========================================================================== */
#ifndef LB_HUE_SAT_H
#define LB_HUE_SAT_H

#include <math.h>
#include <glib.h>

static inline gfloat
hs_wrap_degrees (gfloat d)
{
  d = fmodf (d, 360.0f);
  if (d < 0.0f)
    d += 360.0f;
  return d;
}

/* HSL 的色相分段插值，与 colorsys.hls_to_rgb 同式
 * Hue sector interpolation, same as colorsys.hls_to_rgb. */
static inline gfloat
hs_hue_channel (gfloat m1, gfloat m2, gfloat h)
{
  if (h < 0.0f)
    h += 360.0f;
  else if (h >= 360.0f)
    h -= 360.0f;

  if (h < 60.0f)
    return m1 + (m2 - m1) * h / 60.0f;
  if (h < 180.0f)
    return m2;
  if (h < 240.0f)
    return m1 + (m2 - m1) * (240.0f - h) / 60.0f;
  return m1;
}

/* 感知 RGB（[0,1]）→ H∈[0,360)、S/L∈[0,1]；chroma 可为 NULL。
 * Perceptual RGB -> HSL. chroma (max-min) may be NULL. */
static inline void
hs_rgb_to_hsl (gfloat r, gfloat g, gfloat b,
               gfloat *hue, gfloat *sat, gfloat *lig, gfloat *chroma)
{
  gfloat max   = MAX (r, MAX (g, b));
  gfloat min   = MIN (r, MIN (g, b));
  gfloat delta = max - min;
  gfloat sum   = max + min;
  gfloat h = 0.0f, s = 0.0f, l = sum * 0.5f;

  if (delta > 1.0e-6f && sum > 1.0e-6f)
    {
      if (l <= 0.5f)
        s = delta / sum;
      else
        s = delta / (2.0f - sum);

      if (max == r)
        h = (g - b) / delta + (g < b ? 6.0f : 0.0f);
      else if (max == g)
        h = (b - r) / delta + 2.0f;
      else
        h = (r - g) / delta + 4.0f;

      h *= 60.0f;
    }

  *hue = hs_wrap_degrees (h);
  *sat = CLAMP (s, 0.0f, 1.0f);
  *lig = CLAMP (l, 0.0f, 1.0f);
  if (chroma)
    *chroma = delta;
}

static inline void
hs_hsl_to_rgb (gfloat h, gfloat s, gfloat l,
               gfloat *r, gfloat *g, gfloat *b)
{
  if (s <= 1.0e-6f)
    {
      *r = *g = *b = l;
      return;
    }

  {
    gfloat m2 = (l <= 0.5f) ? l * (1.0f + s) : l + s - l * s;
    gfloat m1 = 2.0f * l - m2;

    *r = hs_hue_channel (m1, m2, h + 120.0f);
    *g = hs_hue_channel (m1, m2, h);
    *b = hs_hue_channel (m1, m2, h - 120.0f);
  }
}

/* 明度：与中性灰做 screen / multiply。展开后就是向白 / 向黑插值。
 *  t = +1 → 全白，t = -1 → 全黑，两端都落在合法色域内。
 * Lightness: screen / multiply against a neutral grey, i.e. a lerp toward
 * white / black. t = +1 gives white, t = -1 gives black. */
static inline gfloat
hs_apply_lightness (gfloat c, gfloat t)
{
  if (t > 0.0f)
    return c + t * (1.0f - c);
  if (t < 0.0f)
    return c * (1.0f + t);
  return c;
}

/* 饱和度：x>0 走 s/(1-x)（双曲放大），x<0 走 s(1+x)（线性收缩）。
 *  x=+1 在原式里是除零；极限为 +inf 再钳到 1，故取「s>0 即满饱和」。
 * Saturation: s/(1-x) for x>0 (hyperbolic), s(1+x) for x<0 (linear).
 * x=+1 divides by zero in the original; its limit is full saturation. */
static inline gfloat
hs_scale_saturation (gfloat s, gfloat x)
{
  if (x >= 1.0f)
    return (s > 0.0f) ? 1.0f : 0.0f;
  if (x > 0.0f)
    return MIN (1.0f, s / (1.0f - x));
  if (x < 0.0f)
    return MAX (0.0f, s * (1.0f + x));
  return s;
}

#endif /* LB_HUE_SAT_H */
