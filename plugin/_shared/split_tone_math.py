#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""分离色调数学层（纯 Python，无 GIMP 依赖，可在 CI 上断言）。

严格对齐 ops/color-grading/color-grading.c 的语义：

 · 亮度带：Rec.709 伽马域亮度 L = 0.2126R + 0.7152G + 0.0722B；
   split1 = 0.30 - shift, split2 = 0.70 - shift,
   shift  = balance × 0.0025（正 = 分界左移 = 高光范围扩大）；
   feather = blending × 0.0025；
   w_sh = 1 - smoothstep(L, split1±feather), w_hi = smoothstep(L, split2±feather)。
 · 染色：t = Sat/100 × w；tint = HSV(hue, 1, V_当前)（保持明度结构）；
   rgb = rgb·(1-t) + tint·t。不做色相插值 —— 互补色方向混合自然去饱和。

只暴露阴影轮盘/高光轮盘（分离色调的两个滑块对），中间调轮盘与全局轮盘在
插件里固定为 0；这里同样只处理这两个，保证数学层和算子逐像素一致。
"""

from math import floor


def clamp(v, lo=0.0, hi=1.0):
    return lo if v < lo else (hi if v > hi else v)


def smooth_step(edge0, edge1, x):
    if edge1 <= edge0:
        return 1.0 if x >= edge1 else 0.0
    t = clamp((x - edge0) / (edge1 - edge0))
    return t * t * (3.0 - 2.0 * t)


def luma(r, g, b):
    """Rec.709 伽马域亮度，与 C 算子同一组系数。"""
    return clamp(0.2126 * r + 0.7152 * g + 0.0722 * b)


def splits(balance=0.0, blending=50.0):
    """返回 (split1, split2, feather)。balance 正 → 两条分界一起左移。"""
    feather = clamp(blending, 0.0, 100.0) * 0.0025
    shift = clamp(balance, -100.0, 100.0) * 0.0025
    return 0.30 - shift, 0.70 - shift, feather


def band_weights(l, balance=0.0, blending=50.0):
    """返回 (w_shadow, w_high)，中间调权重 = 1 - 两者。"""
    s1, s2, f = splits(balance, blending)
    w_sh = 1.0 - smooth_step(s1 - f, s1 + f, l)
    w_hi = smooth_step(s2 - f, s2 + f, l)
    return w_sh, w_hi


def rgb_to_hsv(r, g, b):
    cmax = max(r, g, b)
    cmin = min(r, g, b)
    delta = cmax - cmin
    v = cmax
    s = delta / cmax if cmax > 0.0 else 0.0
    h = 0.0
    if delta > 0.0:
        if cmax == r:
            h = (g - b) / delta
        elif cmax == g:
            h = 2.0 + (b - r) / delta
        else:
            h = 4.0 + (r - g) / delta
        h /= 6.0
        if h < 0.0:
            h += 1.0
    return h, s, v


def hsv_to_rgb(h, s, v):
    """对齐 C 算子的 hsv_to_rgb：h ∈ [0,1)，s/v ∈ [0,1]。"""
    c = v * s
    x = c * (1.0 - abs((h * 6.0) % 2.0 - 1.0))
    m = v - c
    if h < 1.0 / 6.0:
        r, g, b = c, x, 0.0
    elif h < 2.0 / 6.0:
        r, g, b = x, c, 0.0
    elif h < 3.0 / 6.0:
        r, g, b = 0.0, c, x
    elif h < 4.0 / 6.0:
        r, g, b = 0.0, x, c
    elif h < 5.0 / 6.0:
        r, g, b = x, 0.0, c
    else:
        r, g, b = c, 0.0, x
    return r + m, g + m, b + m


def tint_at(hue_deg, sat, r, g, b):
    """往像素里混入「同明度的轮盘纯色」，sat 为 0…100。"""
    h, _s, v = rgb_to_hsv(r, g, b)
    tr, tg, tb = hsv_to_rgb((hue_deg / 360.0) % 1.0, 1.0, v)
    t = clamp(sat, 0.0, 100.0) * 0.01
    return (r * (1.0 - t) + tr * t,
            g * (1.0 - t) + tg * t,
            b * (1.0 - t) + tb * t)


def split_tone_pixel(r, g, b, sh_hue, sh_sat, hi_hue, hi_sat,
                     balance=0.0, blending=50.0):
    """单个像素：先阴影轮盘后高光轮盘，与 C 的 apply_wheel 顺序一致。"""
    l = luma(r, g, b)
    w_sh, w_hi = band_weights(l, balance, blending)
    if w_sh >= 0.001:
        r, g, b = _wheel(r, g, b, sh_hue, sh_sat, w_sh)
    if w_hi >= 0.001:
        r, g, b = _wheel(r, g, b, hi_hue, hi_sat, w_hi)
    return clamp(r), clamp(g), clamp(b)


def _wheel(r, g, b, hue_deg, sat, w):
    """带权重的一个轮盘：t = Sat/100 × w，染向同明度轮盘色。"""
    if w < 0.001:
        return r, g, b
    h, _s, v = rgb_to_hsv(r, g, b)
    tr, tg, tb = hsv_to_rgb((hue_deg / 360.0) % 1.0, 1.0, v)
    t = clamp(sat, 0.0, 100.0) * 0.01 * w
    if t < 0.001:
        return r, g, b
    return (r * (1.0 - t) + tr * t,
            g * (1.0 - t) + tg * t,
            b * (1.0 - t) + tb * t)


def split_tone(rgba, w, h, sh_hue, sh_sat, hi_hue, hi_sat,
               balance=0.0, blending=50.0):
    """整幅图：rgba 为 0…255 的 RGBA bytes，返回同尺寸 RGBA bytes。"""
    out = bytearray(len(rgba))
    for i in range(w * h):
        p = i * 4
        r, g, b = (rgba[p] / 255.0, rgba[p + 1] / 255.0,
                   rgba[p + 2] / 255.0)
        nr, ng, nb = split_tone_pixel(r, g, b, sh_hue, sh_sat, hi_hue,
                                      hi_sat, balance, blending)
        out[p] = int(round(nr * 255.0))
        out[p + 1] = int(round(ng * 255.0))
        out[p + 2] = int(round(nb * 255.0))
        out[p + 3] = rgba[p + 3]
    return bytes(out)


def gray_ramp(w=8, h=8):
    """从黑到白的横向灰阶，用来看分界位置。"""
    px = bytearray()
    for y in range(h):
        for x in range(w):
            v = int(round(255.0 * x / float(max(1, w - 1))))
            px.extend((v, v, v, 255))
    return bytes(px)
