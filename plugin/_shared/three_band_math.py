#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""三频分离的纯数学层（无 GIMP 依赖，可在 CI 上断言）。

把图像拆成三段，三层用两次「颗粒合并」叠回去严格等于原图：

    L 低频 = 模糊(原图, r_large)            大色块 / 整体色调
    M 中频 = 0.5 + 模糊(原图, r_mid) − L    明暗起伏 / 光影结构
    H 高频 = 0.5 + 原图 − 模糊(原图, r_mid) 毛孔 / 痘印 / 细纹

    L + M + H = 原图 + 1
    颗粒合并(a,b) = a + b − 0.5，叠两次正好减 1，于是回到原图。

低频管颜色、中频管光影、高频管细节——比双频多一层，能单独修「哪里亮
哪里暗」而不动颜色和毛孔。

输入是 8 位紧排 RGBA；输出三个 0…1 浮点 list（每像素 3 个通道）。
"""

import os as _os
import sys as _sys

_here = _os.path.dirname(_os.path.abspath(__file__))
if _here not in _sys.path:
    _sys.path.append(_here)

try:
    import channel_smooth_math as CS
except Exception:                                  # pragma: no cover
    CS = None


def clamp(v, lo=0.0, hi=1.0):
    return lo if v < lo else (hi if v > hi else v)


def blur_channels(rgba, w, h, radius):
    """三通道各自盒式模糊 → 三个 0…1 浮点 list。"""
    if CS is None:
        raise RuntimeError("channel_smooth_math is unavailable")
    r = max(1, int(radius))
    n = w * h
    if len(rgba) < n * 4:
        raise ValueError("short RGBA buffer")
    out = []
    for c in range(3):
        ch = [rgba[i * 4 + c] / 255.0 for i in range(n)]
        out.append(CS.box_blur(ch, w, h, r))
    return out


def three_bands(rgba, w, h, r_large=24.0, r_mid=6.0, skin=None):
    """返回 (low, mid, high)：每个是 n*3 的 0…1 浮点 list。

    r_large 必须明显大于 r_mid，否则中频几乎是平的。

    skin 是每像素 0…1 选区；非皮肤处三段退化为「原图 / 中灰 / 中灰」，
    合成仍是原图——这样只分频皮肤、背景一点不动且恒等严格成立。
    """
    if r_mid >= r_large:
        raise ValueError("r_mid must be smaller than r_large")
    n = w * h
    large = blur_channels(rgba, w, h, r_large)
    midref = blur_channels(rgba, w, h, r_mid)

    low = [0.0] * (n * 3)
    mid = [0.0] * (n * 3)
    high = [0.0] * (n * 3)
    for i in range(n):
        m = skin[i] if skin is not None else 1.0
        m = clamp(m)
        for c in range(3):
            k = i * 3 + c
            src = rgba[i * 4 + c] / 255.0
            lo, mr = large[c][i], midref[c][i]
            low[k] = m * lo + (1.0 - m) * src
            mid[k] = m * clamp(0.5 + mr - lo) + (1.0 - m) * 0.5
            high[k] = m * clamp(0.5 + src - mr) + (1.0 - m) * 0.5
    return low, mid, high


def recombine(low, mid, high):
    """两次颗粒合并：low + mid + high − 1，等价于原图（0…1）。"""
    return [clamp(low[i] + mid[i] + high[i] - 1.0)
            for i in range(len(low))]


def recombine_error(low, mid, high, rgba):
    """与原图的最大通道误差（0…1）。"""
    n = len(low) // 3
    worst = 0.0
    for i in range(n):
        for c in range(3):
            got = clamp(low[i * 3 + c] + mid[i * 3 + c] +
                        high[i * 3 + c] - 1.0)
            want = rgba[i * 4 + c] / 255.0
            d = abs(got - want)
            if d > worst:
                worst = d
    return worst


def band_energy(band, n):
    """平均绝对偏离中灰：中频/高频应小（围绕中灰），低频是彩色图不适用。"""
    return sum(abs(band[i] - 0.5) for i in range(len(band))) / float(n)


def grad_energy_band(band, w, h):
    """频带梯度能量：低频最小、高频最大。"""
    total, n = 0.0, 0
    for y in range(h - 1):
        for x in range(w - 1):
            i = (y * w + x) * 3
            total += abs(band[i] - band[i + 3]) + abs(band[i] - band[i + w * 3])
            n += 2
    return total / n


def bands_to_rgba(bands, n):
    """n*3 浮点 list → 8 位紧排 RGBA（alpha=255）。"""
    out = bytearray()
    for i in range(n):
        for c in range(3):
            out.append(int(clamp(bands[i * 3 + c]) * 255.0 + 0.5))
        out.append(255)
    return bytes(out)
