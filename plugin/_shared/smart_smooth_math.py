#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""===========================================================================
 SuperMrWang · 智能磨皮（肤色选区）的纯数学层（不 import gi，可在普通 Python 里测）
 ---------------------------------------------------------------------------
 干什么   先认出「哪里是皮肤」，再决定「皮肤上哪里需要磨」。两步各自独立：

           1. 肤色选区   YCrCb 色度范围 + 亮度下限 + 红唇/暗部保护。
                         用 YCrCb 而不是 RGB：肤色在 Cr/Cb 平面上聚成一团，
                         亮度 Y 单独处理，阴影里的皮肤不会因为是暗的就漏掉。
           2. 纹理蒙版   亮度/蓝通道相对低频参考的局部偏差 → 磨皮强度；
                         再用更宽尺度的亮度差做「五官护栏」，眉毛、眼睛、
                         发际线这类大边缘不跟着磨。

 和蓝通道磨皮的区别   蓝通道那支只找「比周围暗」的痘印；这里肤色选区先把
           背景、衣服、天空排除，再同时抓偏暗和偏亮的局部纹理，所以更直观，
           也更容易在脸以外的地方完全不动。

 单位     像素一律 0…1 浮点；8 位量化只在出口做一次。半径以像素计。

 license   GPL-3.0-or-later，见工程根目录 LICENSE
 ==========================================================================="""

import channel_smooth_math as CS


def clamp(v, lo=0.0, hi=1.0):
    return lo if v < lo else (hi if v > hi else v)


def smoothstep(t):
    t = clamp(t)
    return t * t * (3.0 - 2.0 * t)


def band(v, lo, hi, soft):
    """软边带的区间指示：区间内 ≈1，区间外 ≈0，边界平滑过渡。"""
    if soft <= 0.0:
        return 1.0 if lo <= v <= hi else 0.0
    return smoothstep((v - lo) / soft) * smoothstep((hi - v) / soft)


def rgb_to_ycrcb(rgba, n=None):
    """RGBA 紧排字节 → (Y, Cr, Cb)，三者都归一化到 0…1。"""
    if n is None:
        n = len(rgba) // 4
    y = [0.0] * n
    cr = [0.0] * n
    cb = [0.0] * n
    for i in range(n):
        j = i * 4
        r = rgba[j] / 255.0
        g = rgba[j + 1] / 255.0
        b = rgba[j + 2] / 255.0
        y[i] = clamp(0.299 * r + 0.587 * g + 0.114 * b)
        cr[i] = clamp(0.5 * r - 0.419 * g - 0.081 * b + 0.5)
        cb[i] = clamp(-0.169 * r - 0.331 * g + 0.5 * b + 0.5)
    return y, cr, cb


def skin_mask(rgba, w, h, strictness=0.5, lip_guard=0.8):
    """肤色选区（0…1）。strictness 越大范围越窄，只留下最典型的肤色。

    默认范围（strictness=0.5）大约是 Cr 0.51…0.74、Cb 0.275…0.525，
    灰度、蓝天、绿叶都在团外。红唇靠 R−G / R−B 的差值单独压下去，
    眉毛/眼睛这类深色靠亮度下限排除。
    """
    n = w * h
    y, cr, cb = rgb_to_ycrcb(rgba, n)
    s = clamp(strictness)
    cr_lo = 0.49 + 0.04 * s
    cr_hi = 0.77 - 0.06 * s
    cb_lo = 0.25 + 0.05 * s
    cb_hi = 0.55 - 0.05 * s
    y_min = 0.15 + 0.09 * s
    soft = 0.035
    lg = clamp(lip_guard)

    out = [0.0] * n
    for i in range(n):
        j = i * 4
        r = rgba[j] / 255.0
        g = rgba[j + 1] / 255.0
        b = rgba[j + 2] / 255.0
        m = band(cr[i], cr_lo, cr_hi, soft) * band(cb[i], cb_lo, cb_hi, soft)
        m *= smoothstep((y[i] - y_min) / 0.06)
        red = max(r - g, r - b)
        m *= 1.0 - lg * smoothstep((red - 0.30) / 0.12)
        out[i] = clamp(m)
    return out


def _ramp(v, threshold, gain, softness):
    if v <= threshold:
        return 0.0
    a = clamp((v - threshold) * gain)
    sf = clamp(softness)
    if sf > 0.0:
        a = a * (1.0 - sf) + (a * a * (3.0 - 2.0 * a)) * sf
    return clamp(a)


def texture_mask(rgba, w, h, radius=6, threshold=0.035, gain=3.0,
                 softness=0.5, preserve=0.8):
    """局部纹理 → 磨皮强度（0…1），带五官护栏。

    暗斑和亮斑都抓：亮度相对低频的偏差取绝对值，蓝通道额外偏向「比周围暗」。
    更宽尺度的亮度差用来识别大边缘；preserve 越大，眉毛/眼睛/发际线越不被磨。
    """
    n = w * h
    y, _cr, cb = rgb_to_ycrcb(rgba, n)
    r = max(1, int(radius))
    low_y = CS.box_blur(y, w, h, r)
    low_b = CS.box_blur(cb, w, h, r)
    wide_y = CS.box_blur(y, w, h, r * 3)
    pv = clamp(preserve)

    out = [0.0] * n
    for i in range(n):
        d = abs(low_y[i] - y[i])
        dark_blue = max(0.0, low_b[i] - cb[i]) * 1.2
        if dark_blue > d:
            d = dark_blue
        a = _ramp(d, threshold, gain, softness)
        if a > 0.0 and pv > 0.0:
            edge = _ramp(abs(low_y[i] - wide_y[i]), 0.05, 8.0, 0.5)
            a *= 1.0 - pv * edge
        out[i] = clamp(a)
    return out


def smart_mask(rgba, w, h, radius=6, threshold=0.035, gain=3.0,
               softness=0.5, strictness=0.5, preserve=0.8,
               lip_guard=0.8):
    """最终蒙版：皮肤选区 × 纹理强度。皮肤外恒为 0。"""
    skin = skin_mask(rgba, w, h, strictness, lip_guard)
    tex = texture_mask(rgba, w, h, radius, threshold, gain,
                       softness, preserve)
    return [skin[i] * tex[i] for i in range(w * h)]


def mask_to_bytes(mask):
    return CS.mask_to_bytes(mask)


def stats(mask):
    return CS.stats(mask)


def blend_by_mask(base, smoothed, mask, n=None):
    return CS.blend_by_mask(base, smoothed, mask, n)


def smooth(rgba, w, h, radius=6, threshold=0.035, gain=3.0,
           softness=0.5, strictness=0.5, preserve=0.8,
           lip_guard=0.8):
    """一步到位：蒙版 + 按蒙版混回的 RGBA，供回归脚本断言。"""
    mask = smart_mask(rgba, w, h, radius, threshold, gain, softness,
                      strictness, preserve, lip_guard)
    smoothed = CS.smooth_rgb(rgba, w, h, radius)
    return mask, blend_by_mask(rgba, smoothed, mask, w * h)
