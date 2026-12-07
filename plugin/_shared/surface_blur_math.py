#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""===========================================================================
 SuperMrWang · 表面磨皮（双边滤波 / 保边磨皮）的纯数学层（不 import gi，可普通 Python 测）
 ---------------------------------------------------------------------------
 干什么   表面磨皮就是 PS 的 Surface Blur 那一类：普通高斯会把边缘一起抹掉，
           双边滤波给邻居的权重同时取决于「离得多近」和「颜色多像」，颜色差大的
           邻居几乎不参与，于是平坦皮肤被抹平、眉毛眼睛的发际边缘留住。GEGL
           对应 gegl:bilateral-filter（blur-radius + edge-preservation），这也是
           GIMP 3 里唯一能挂进非破坏滤镜栈的保边算子（gaussian-blur-selective
           能 new 但 append 后 GIMP 不接纳）。

 为什么还有这一层   GIMP 侧的模糊由 GEGL 算子做，这里写一个同语义的参考实现，
           专门在无 GIMP 的 CI 上断言「保边语义对了」：低对比度被平滑、强边缘
           保留、边缘保护拉满时恒等、关掉保护时边缘被抹平、alpha 原样、
           肤色选区挡住背景。它不追求和 GEGL 逐像素一致，追求参数方向一致：
           edge-preservation 越大 → 颜色差惩罚越重 → 越保边。

 单位     像素 0…1 浮点；8 位量化只在出口做一次；半径以像素计。

 license   GPL-3.0-or-later，见工程根目录 LICENSE
 ==========================================================================="""

import math

import smart_smooth_math as SM


def clamp(v, lo=0.0, hi=1.0):
    return lo if v < lo else (hi if v > hi else v)


def bilateral_blur(rgba, w, h, radius=4, preserve=8.0):
    """双边滤波：权重 = 空间高斯 × 颜色相似度高斯。

    preserve 对应 GEGL 的 edge-preservation（0…100）：
      · 越大 → 颜色 sigma 越小 → 颜色差惩罚越重 → 越保边；
      · 0 → 颜色 sigma → ∞，退化成普通空间模糊，边缘会被抹平。
    radius 控制空间 sigma（= radius/2），0 时只有中心像素参与 → 恒等。
    alpha 不参与比较，也原样写回。
    """
    n = w * h
    r = max(0, int(radius))
    sd = max(0.5, r / 2.0)
    pv = max(0.0, float(preserve))
    sr = 255.0 / pv if pv > 0.0 else 1e12       # 颜色 sigma（8 位码）
    two_sd2 = 2.0 * sd * sd
    two_sr2 = 2.0 * sr * sr
    out = bytearray(rgba)
    for y in range(h):
        for x in range(w):
            j = (y * w + x) * 4
            cr, cg, cb = rgba[j], rgba[j + 1], rgba[j + 2]
            wsum = 0.0
            ar = ag = ab = 0.0
            for dy in range(-r, r + 1):
                yy = y + dy
                if yy < 0:
                    yy = 0
                elif yy >= h:
                    yy = h - 1
                for dx in range(-r, r + 1):
                    xx = x + dx
                    if xx < 0:
                        xx = 0
                    elif xx >= w:
                        xx = w - 1
                    ws = math.exp(-(dx * dx + dy * dy) / two_sd2)
                    if ws < 1e-4:
                        continue
                    k = (yy * w + xx) * 4
                    dr = rgba[k] - cr
                    dg = rgba[k + 1] - cg
                    db = rgba[k + 2] - cb
                    diff2 = dr * dr + dg * dg + db * db
                    wt = ws * math.exp(-diff2 / two_sr2)
                    if wt < 1e-6:
                        continue
                    ar += rgba[k] * wt
                    ag += rgba[k + 1] * wt
                    ab += rgba[k + 2] * wt
                    wsum += wt
            if wsum > 0.0:
                out[j] = int(round(ar / wsum))
                out[j + 1] = int(round(ag / wsum))
                out[j + 2] = int(round(ab / wsum))
    return bytes(out)


def luma(rgba, n=None):
    if n is None:
        n = len(rgba) // 4
    return [clamp((0.299 * rgba[i * 4] + 0.587 * rgba[i * 4 + 1] +
                   0.114 * rgba[i * 4 + 2]) / 255.0) for i in range(n)]


def grad_energy(px, w, h):
    """平均一阶梯度：平滑后应下降，保边处应基本保持。"""
    y = luma(px, w * h)
    total, cnt = 0.0, 0
    for yy in range(h - 1):
        for xx in range(w - 1):
            i = yy * w + xx
            total += abs(y[i] - y[i + 1]) + abs(y[i] - y[i + w])
            cnt += 2
    return total / cnt if cnt else 0.0


def skin_mask(rgba, w, h, strictness=0.5):
    """复用智能磨皮的 YCrCb 肤色选区，给表面模糊当「只磨皮肤」蒙版。"""
    return SM.skin_mask(rgba, w, h, strictness=strictness)


def mask_to_bytes(mask):
    return SM.mask_to_bytes(mask)


def blend_by_mask(base, smoothed, mask, n=None):
    return SM.blend_by_mask(base, smoothed, mask, n)


def stats(mask):
    return SM.stats(mask)
