#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""分离色调数学层回归（纯 Python，无需 GIMP）。"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__))), "plugin", "_shared"))

import split_tone_math as ST

COUNT = [0]
FAILED = [0]


def ok(name, cond, detail=None):
    COUNT[0] += 1
    if cond:
        print("ok  %s" % name)
    else:
        FAILED[0] += 1
        print("FAIL %s  %r" % (name, detail))


def close(a, b, eps=1e-6):
    return abs(a - b) <= eps


print("[1] 分带权重")
ok("Rec709 亮度：纯红 0.2126", close(ST.luma(1, 0, 0), 0.2126, 1e-4))
ok("Rec709 亮度：纯绿 0.7152", close(ST.luma(0, 1, 0), 0.7152, 1e-4))
ok("Rec709 亮度：纯蓝 0.0722", close(ST.luma(0, 0, 1), 0.0722, 1e-4))
ok("黑亮度 0", close(ST.luma(0, 0, 0), 0.0))
ok("白亮度 1", close(ST.luma(1, 1, 1), 1.0))
ok("smooth_step 起点 0", close(ST.smooth_step(0.2, 0.4, 0.2), 0.0))
ok("smooth_step 中点 0.5", close(ST.smooth_step(0.2, 0.4, 0.3), 0.5))
ok("smooth_step 终点 1", close(ST.smooth_step(0.2, 0.4, 0.4), 1.0))

s1, s2, f = ST.splits(balance=0.0, blending=50.0)
ok("默认分界 0.30 / 0.70", close(s1, 0.30) and close(s2, 0.70), (s1, s2))
ok("blending 50 → feather 0.125", close(f, 0.125), f)
_, _, f0 = ST.splits(balance=0.0, blending=0.0)
ok("blending 0 → 硬分界", close(f0, 0.0), f0)
s1p, s2p, _ = ST.splits(balance=100.0, blending=50.0)
ok("balance +100 → 分界左移 0.25",
   close(s1p, 0.05) and close(s2p, 0.45), (s1p, s2p))
s1n, s2n, _ = ST.splits(balance=-100.0, blending=50.0)
ok("balance -100 → 分界右移 0.25",
   close(s1n, 0.55) and close(s2n, 0.95), (s1n, s2n))

w_sh, w_hi = ST.band_weights(0.05)
ok("暗像素：全阴影权重", close(w_sh, 1.0) and close(w_hi, 0.0), (w_sh, w_hi))
w_sh, w_hi = ST.band_weights(0.95)
ok("亮像素：全高光权重", close(w_sh, 0.0) and close(w_hi, 1.0), (w_sh, w_hi))
w_sh, w_hi = ST.band_weights(0.5)
ok("中灰：两带都退 0", close(w_sh, 0.0) and close(w_hi, 0.0), (w_sh, w_hi))

_, hi_base = ST.band_weights(0.50, balance=0.0)
_, hi_pos = ST.band_weights(0.50, balance=50.0)
ok("balance 正 → 同一中灰拿到更多高光", hi_pos > hi_base, (hi_base, hi_pos))
_, hi_hard = ST.band_weights(0.75, blending=0.0)
_, hi_soft = ST.band_weights(0.75, blending=100.0)
ok("blending 大 → 高光带上缘更软", hi_soft < hi_hard, (hi_hard, hi_soft))

print("[2] 染色")
r, g, b = 0.2, 0.2, 0.2
ok("sat 0 → 恒等", ST.tint_at(210, 0, r, g, b) == (r, g, b))
rr, gg, bb = ST.tint_at(0, 100, r, g, b)
ok("红轮盘：R 到 V、G/B 被压掉",
   close(rr, b, 1e-6) and gg < g and bb < b, (rr, gg, bb))
rr, gg, bb = ST.tint_at(240, 100, r, g, b)
ok("蓝轮盘：B 到 V、R 被压掉",
   close(bb, b, 1e-6) and rr < r, (rr, gg, bb))
rr, gg, bb = ST.tint_at(210, 60, 0.5, 0.5, 0.5)
ok("同明度染色：V 不变",
   close(max(rr, gg, bb), 0.5, 1e-6), (rr, gg, bb))
rr, gg, bb = ST.tint_at(180, 100, 1.0, 0.0, 0.0)
ok("互补色混合 → 去饱和（G 抬起来）", gg > 0.4, (rr, gg, bb))

print("[3] 单像素分离色调")
out = ST.split_tone_pixel(0.1, 0.1, 0.1, 210, 80, 30, 80)
ok("暗像素被染蓝", out[2] > out[0] + 0.05, out)
out = ST.split_tone_pixel(0.9, 0.9, 0.9, 210, 80, 30, 80)
ok("亮像素被染橙", out[0] > out[2] + 0.05, out)
out = ST.split_tone_pixel(0.1, 0.1, 0.1, 210, 80, 30, 80)
ok("暗像素：高光色没有反向混入", out[2] >= out[0], out)
for L in (0.05, 0.2, 0.5, 0.8, 0.95):
    same = ST.split_tone_pixel(L, L, L, 210, 0, 30, 0)
    ok("两个 sat 为 0 → L=%.2f 恒等" % L,
       all(close(v, L, 1e-6) for v in same), same)
out = ST.split_tone_pixel(0.2, 0.2, 0.2, 210, 80, 30, 80)
ok("明度结构保持：染色后 V ≈ 原 V",
   close(max(out), 0.2, 0.02), out)

print("[4] 整图")
w = h = 8
ramp = ST.gray_ramp(w, h)
out = ST.split_tone(ramp, w, h, 210, 80, 30, 80)
ok("尺寸不变", len(out) == len(ramp), len(out))
ok("alpha 全保留",
   all(out[i * 4 + 3] == ramp[i * 4 + 3] for i in range(w * h)))
ok("左端（近黑）偏蓝", out[1 * 4 + 2] > out[1 * 4],
   (out[1 * 4], out[1 * 4 + 2]))
ok("右端（亮）偏橙",
   out[(w - 1) * 4] > out[(w - 1) * 4 + 2],
   (out[(w - 1) * 4], out[(w - 1) * 4 + 2]))
ident = ST.split_tone(ramp, w, h, 210, 0, 30, 0)
ok("零强度整图恒等", ident == ramp)
ok("饱和度为负被夹到 0",
   ST.split_tone(ramp, w, h, 210, -50, 30, -50) == ramp)

print("\n%d checks, %d failed" % (COUNT[0], FAILED[0]))
sys.exit(1 if FAILED[0] else 0)
