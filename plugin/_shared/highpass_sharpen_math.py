#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""高反差保留锐化的纯数学层（无 GIMP 依赖，可在 CI 上断言）。

经典 PS 手法：复制一层 → 高反差保留（高通，只留局部突变）→ 叠加 /
柔光混合 → 用蒙版控制只锐哪里。GIMP 侧用 gegl:high-pass（contrast=2，
输出 0.5 + 原图 − 模糊）配 Gimp.LayerMode.OVERLAY / SOFTLIGHT。

核心恒等：高通层是纯中灰 0.5 时，叠加结果与底图逐像素相同——平坦区
没有高频，锐化不该改动它；只有边缘（高通偏离中灰处）才被推对比度。

蒙版默认保护皮肤：皮肤已经磨过皮，再锐化会把毛孔痘印重新拽回来，所以
蒙版用「1 − 肤色选区」——只锐五官、发丝、衣服这些非皮肤区域。

输入 8 位紧排 RGBA；输出 0…1 浮点 list（每像素 3 通道）。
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


def highpass_detail(rgba, w, h, radius=2):
    """每像素高通值 H = 0.5 + (原图 − 模糊)，0…1，n*3 list。

    三通道各自盒式模糊；radius 越小保留的细节越细。
    """
    if CS is None:
        raise RuntimeError("channel_smooth_math is unavailable")
    r = max(1, int(radius))
    n = w * h
    if len(rgba) < n * 4:
        raise ValueError("short RGBA buffer")
    out = [0.0] * (n * 3)
    for c in range(3):
        ch = [rgba[i * 4 + c] / 255.0 for i in range(n)]
        ref = CS.box_blur(ch, w, h, r)
        for i in range(n):
            out[i * 3 + c] = clamp(0.5 + ch[i] - ref[i])
    return out


def overlay(base, blend):
    """经典 Overlay（编码值）：blend=0.5 时恒等于 base。"""
    if base < 0.5:
        return clamp(2.0 * base * blend)
    return clamp(1.0 - 2.0 * (1.0 - base) * (1.0 - blend))


def softlight(base, blend):
    """经典 Soft Light（W3C 版）：blend=0.5 时恒等于 base，比 overlay 柔和。"""
    if blend <= 0.5:
        return clamp(base - (1.0 - 2.0 * blend) * base * (1.0 - base))
    return clamp(base + (2.0 * blend - 1.0) *
                 ((base ** 0.5 if base > 0.25 else
                   (16.0 * base - 12.0) * base + 3.0 * base) - base))


def sharpen(src, detail, strength=1.0, mask=None, mode="overlay"):
    """按蒙版与强度把高通层的对比度推回底图。

    src/detail 都是 n*3 的 0…1 list；mask 是每像素 0…1（None = 全 1）；
    strength 0…1。返回 n*3 输出。
    """
    n = len(src) // 3
    if len(detail) != n * 3:
        raise ValueError("src and detail differ in length")
    if mask is not None and len(mask) != n:
        raise ValueError("mask length != pixel count")
    strength = clamp(strength)
    fn = softlight if mode == "softlight" else overlay
    out = [0.0] * (n * 3)
    for i in range(n):
        m = mask[i] if mask is not None else 1.0
        amt = clamp(m) * strength
        for c in range(3):
            k = i * 3 + c
            b = src[k]
            out[k] = b + amt * (fn(b, detail[k]) - b)
    return out


def invert_mask(mask):
    """肤色选区 → 保护蒙版（锐化非皮肤）。"""
    return [1.0 - clamp(v) for v in mask]


def grad_energy(band, w, h):
    """平均梯度能量，用于断言「锐化后边缘更强、平坦区不变」。"""
    total, n = 0.0, 0
    for y in range(h - 1):
        for x in range(w - 1):
            i = (y * w + x) * 3
            total += abs(band[i] - band[i + 3]) + abs(band[i] - band[i + w * 3])
            n += 2
    return total / n if n else 0.0


def rgb_energy(band, n):
    return sum(band[i * 3 + c] for i in range(n) for c in range(3)) / float(n * 3)


def mask_to_bytes(mask):
    """0…1 蒙版 → 8 位灰度字节。"""
    return bytes(int(clamp(v) * 255.0 + 0.5) for v in mask)


def stats(mask):
    """(最大值, 均值, 覆盖率>0.5)"""
    if not mask:
        return 0.0, 0.0, 0.0
    return (max(mask), sum(mask) / float(len(mask)),
            sum(1 for v in mask if v > 0.5) / float(len(mask)))


def to_rgba(band, n):
    out = bytearray()
    for i in range(n):
        for c in range(3):
            out.append(int(clamp(band[i * 3 + c]) * 255.0 + 0.5))
        out.append(255)
    return bytes(out)


def src_to_bands(rgba, n):
    return [rgba[i * 4 + c] / 255.0 for i in range(n) for c in range(3)]
