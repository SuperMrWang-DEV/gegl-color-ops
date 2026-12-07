#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""质感还原的纯数学层（无 GIMP 依赖，可在 CI 上断言）。

磨完皮的皮肤是平的，看起来像塑料。质感还原把磨皮前的细纹理按一张蒙版
叠回去：幅度小的毛孔/细纹保留，幅度大的痘印/斑点压掉，于是皮肤有质感
而瑕疵不会跟着回来。

关键语义：
    detail_amplitude()  每像素的「细节幅度」= 原图与自身模糊的最大通道差；
    texture_mask()      幅度 < pore 全保留（1），> protect 全压掉（0），
                        中间 smoothstep 过渡；再乘肤色选区得到最终蒙版。

所有输入都是 8 位紧排 RGBA；幅度/蒙版为 0…1 浮点 list。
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


# ---- 细节幅度 ---------------------------------------------------------------

def detail_amplitude(rgba, w, h, radius=2):
    """每像素的细节幅度（0…1）。

    对 RGB 三通道各自做盒式模糊，取 |原通道 − 模糊通道| 的最大值。
    用最大值而不是亮度差，红痘这类色度瑕疵才不会被亮度平均掉。
    """
    if CS is None:
        raise RuntimeError("channel_smooth_math is unavailable")
    r = max(1, int(radius))
    n = w * h
    if len(rgba) < n * 4:
        raise ValueError("short RGBA buffer")
    amps = [0.0] * n
    for c in range(3):
        ch = [rgba[i * 4 + c] / 255.0 for i in range(n)]
        ref = CS.box_blur(ch, w, h, r)
        for i in range(n):
            d = abs(ch[i] - ref[i])
            if d > amps[i]:
                amps[i] = d
    return amps


# ---- 质感蒙版 ---------------------------------------------------------------

def smoothstep(t):
    t = clamp(t)
    return t * t * (3.0 - 2.0 * t)


def texture_mask(amps, pore=0.035, protect=0.15, softness=0.5):
    """细节幅度 → 质感蒙版（0…1）。

    幅度 <= pore：保留（1）；幅度 >= protect：压掉（0）；中间按 softness
    平滑过渡。softness 只改变过渡曲线的位置，不改变两个端点。
    """
    pore = clamp(pore)
    protect = max(pore + 1e-4, clamp(protect))
    softness = clamp(softness)
    # softness 越大，过渡越靠近 pore（更早开始压），保留的毛孔略少。
    split = pore + (protect - pore) * (0.75 - 0.5 * softness)
    lo = pore + (split - pore) * 0.25
    hi = split + (protect - split) * 0.75
    lo = max(pore, min(lo, hi - 1e-4))
    out = []
    for a in amps:
        if a <= lo:
            out.append(1.0)
        elif a >= hi:
            out.append(0.0)
        else:
            out.append(1.0 - smoothstep((a - lo) / (hi - lo)))
    return out


def combine_mask(texture, skin=None):
    """质感蒙版 × 肤色选区；skin 为 None 时只返回质感蒙版。"""
    if skin is None:
        return list(texture)
    if len(skin) != len(texture):
        raise ValueError("texture and skin masks differ in length")
    return [t * clamp(s) for t, s in zip(texture, skin)]


def mask_to_bytes(mask):
    """0…1 浮点蒙版 → 8 位灰度字节。"""
    return bytes(int(clamp(v) * 255.0 + 0.5) for v in mask)


def stats(mask):
    """(最大值, 均值, 覆盖率>0.5)"""
    if not mask:
        return 0.0, 0.0, 0.0
    hi = max(mask)
    mean = sum(mask) / len(mask)
    painted = sum(1 for v in mask if v > 0.5) / float(len(mask))
    return hi, mean, painted
