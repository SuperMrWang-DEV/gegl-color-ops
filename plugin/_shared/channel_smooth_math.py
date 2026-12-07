#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""===========================================================================
 SuperMrWang · 通道磨皮的纯数学层（不 import gi，可在普通 Python 里测）
 ---------------------------------------------------------------------------
 干什么   经典「蓝通道磨皮」的像素数学，拆成两件可断言的事：

           1. 瑕疵蒙版   在蓝通道上找局部突变（痘印、斑点），做成一张灰度：
                         平坦皮肤=黑（不磨），突变处=白（磨）。
           2. 磨皮结果   把原图的 RGB 做低通平滑，再按蒙版把平滑值混回去。

 原理     人皮肤在蓝通道上的反差最大：红斑、痘印、毛孔在蓝通道里比红/绿
           通道明显得多。经典做法就是复制蓝通道、高斯模糊、用「计算/差值」
           求出「哪里比周围暗一截」，把那里选出来磨。这里用盒式模糊近似
           高斯——三遍盒式 ≈ 高斯，且每遍 O(像素数)，不随半径增长。

 为什么单独一层   和 retouch_math 一样：这里一行 GIMP API 都没有，CI 上
           无显卡无 GIMP 就能断言「平坦处不磨、突变处磨、恒等半径还原原图」。

 单位     像素一律 0…1 浮点；8 位量化只在出口做一次。蓝通道取自 0…255
           的 RGBA 字节；本模块的所有半径以像素计。

 license   GPL-3.0-or-later，见工程根目录 LICENSE
 ==========================================================================="""

import math


def clamp(v, lo=0.0, hi=1.0):
    return lo if v < lo else (hi if v > hi else v)


# ---- 通道提取 ---------------------------------------------------------------

def blue_channel(rgba, n=None):
    """RGBA 8 位紧排字节 → 蓝通道（0…1 浮点）。"""
    if n is None:
        n = len(rgba) // 4
    out = [0.0] * n
    for i in range(n):
        out[i] = rgba[i * 4 + 2] / 255.0
    return out


# ---- 盒式模糊（三遍 ≈ 高斯，O(像素数)）--------------------------------------

def box_blur(vals, w, h, radius=2, passes=3):
    """二维盒式模糊（先横后竖，边界夹取）。radius 以像素计。"""
    if radius <= 0 or w <= 0 or h <= 0:
        return list(vals)
    cur = list(vals)
    r = int(radius)
    for _ in range(passes):
        cur = _blur_axis(cur, w, h, r, horizontal=True)
        cur = _blur_axis(cur, w, h, r, horizontal=False)
    return cur


def _blur_axis(vals, w, h, r, horizontal):
    out = [0.0] * (w * h)
    span = 2 * r + 1
    if horizontal:
        for y in range(h):
            base = y * w
            acc = 0.0
            for k in range(-r, r + 1):
                acc += vals[base + (0 if k < 0 else (w - 1 if k > w - 1 else k))]
            for x in range(w):
                out[base + x] = acc / span
                i_out = x - r
                i_in = x + r + 1
                acc -= vals[base + (0 if i_out < 0 else i_out)]
                acc += vals[base + (w - 1 if i_in > w - 1 else i_in)]
    else:
        for x in range(w):
            acc = 0.0
            for k in range(-r, r + 1):
                acc += vals[(0 if k < 0 else (h - 1 if k > h - 1 else k)) * w + x]
            for y in range(h):
                out[y * w + x] = acc / span
                i_out = y - r
                i_in = y + r + 1
                acc -= vals[(0 if i_out < 0 else i_out) * w + x]
                acc += vals[(h - 1 if i_in > h - 1 else i_in) * w + x]
    return out


# ---- 瑕疵蒙版 ---------------------------------------------------------------

def blemish_mask(blue, w, h, radius=6, threshold=0.035, gain=3.0,
                 softness=0.5):
    """蓝通道 → 瑕疵蒙版（0…1 浮点）。

    蒙版值 = 「蓝通道比它周围的低频参考暗多少」。痘印/斑点处蓝通道突然变暗，
    差值大 → 蒙版亮 → 那里磨皮；平坦皮肤差值≈0 → 黑 → 不动。

    radius     低频参考的模糊半径；越大，认定「突变」的尺度越大。
    threshold  死区：小于它当噪声，不涂（8 位约 9 码）。
    gain       差值放大倍数；越大蒙版越白、磨得越狠。
    softness   两端柔化：0=线性，1=最强 smoothstep（两端更顺、不生硬）。
    """
    low = box_blur(blue, w, h, radius)
    out = [0.0] * (w * h)
    lo = float(threshold)
    sf = clamp(softness)
    for i in range(w * h):
        d = low[i] - blue[i]          # 正值=这里比周围暗（瑕疵）
        if d <= lo:
            out[i] = 0.0
            continue
        a = clamp((d - lo) * gain)
        if sf > 0.0:
            # smoothstep 与线性单调混合，值域仍在 0…1，便于断言。
            s = a * a * (3.0 - 2.0 * a)
            a = a * (1.0 - sf) + s * sf
        out[i] = a
    return out


def mask_to_bytes(mask):
    """0…1 浮点蒙版 → 8 位灰度字节。"""
    return bytearray(int(round(clamp(v) * 255.0)) for v in mask)


# ---- 磨皮结果 ---------------------------------------------------------------

def smooth_rgb(rgba, w, h, radius=6):
    """对 R/G/B 各自盒式模糊，返回 RGBA 字节（alpha 原样保留）。"""
    n = w * h
    r = box_blur([rgba[i * 4] / 255.0 for i in range(n)], w, h, radius)
    g = box_blur([rgba[i * 4 + 1] / 255.0 for i in range(n)], w, h, radius)
    b = box_blur([rgba[i * 4 + 2] / 255.0 for i in range(n)], w, h, radius)
    out = bytearray(rgba)
    for i in range(n):
        j = i * 4
        out[j] = int(round(clamp(r[i]) * 255.0))
        out[j + 1] = int(round(clamp(g[i]) * 255.0))
        out[j + 2] = int(round(clamp(b[i]) * 255.0))
    return bytes(out)


def blend_by_mask(base, smoothed, mask, n=None):
    """按蒙版把平滑图混回原图：蒙版 0 保留原图，1 全用平滑图。"""
    if n is None:
        n = len(base) // 4
    out = bytearray(base)
    for i in range(n):
        a = clamp(mask[i])
        if a <= 0.0:
            continue
        j = i * 4
        if a >= 1.0:
            out[j:j + 3] = smoothed[j:j + 3]
            continue
        ia = 1.0 - a
        out[j] = int(round(base[j] * ia + smoothed[j] * a))
        out[j + 1] = int(round(base[j + 1] * ia + smoothed[j + 1] * a))
        out[j + 2] = int(round(base[j + 2] * ia + smoothed[j + 2] * a))
    return bytes(out)


def smooth(rgba, w, h, radius=6, threshold=0.035, gain=3.0, softness=0.5):
    """一步到位：原图 → 蒙版 + 磨皮后 RGBA。供插件与回归共用。"""
    blue = blue_channel(rgba, w * h)
    mask = blemish_mask(blue, w, h, radius, threshold, gain, softness)
    smoothed = smooth_rgb(rgba, w, h, radius)
    out = blend_by_mask(rgba, smoothed, mask, w * h)
    return mask, out


def stats(mask):
    """调试/自检：蒙版最大值、均值、被涂像素占比（>0.5）。"""
    if not mask:
        return 0.0, 0.0, 0.0
    hi = max(mask)
    mean = sum(mask) / len(mask)
    painted = sum(1 for v in mask if v > 0.5) / len(mask)
    return hi, mean, painted
