#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""与 sandbranch/gegl-adjustments 的逐点对账 / cross-check against adj:*

    "D:/fastsoftware/GIMP 3/bin/python.exe" tools/check_cross_sandbranch.py

为什么要有这个脚本
  对方（github.com/sandbranch/gegl-adjustments）把 Photoshop 的四支调整做成
  了 GEGL 算子，其中两支和我们正面撞车：黑白的六色权重、Blend If 的拆分滑块。
  两边都自称按 PS 的公开公式实现，那就不能靠「看起来一样」——把对方的 C 代码
  逐行翻成 Python，和我们的算子对同一批像素，差值算到小数点后 6 位。

  对方是 LGPL-3+，本工程 GPL-3+，互相看公式没有授权问题；这里只复刻数学，
  没有抄代码结构。

对账范围

  A. lb:rgb-domain-grayscale  vs  adj:black-and-white 的 bw_gray()
     Mark Ransom 在 Stack Overflow 上公布的 PS 黑白公式（对方注释里写明来源）。
     做法：排序取 max/mid/min，按最小通道决定色相族。我们按「max + mid 的
     通道组合」选权重——两条路径的排序方式不同，结果必须逐点相同。

  B. lb:channel-range-to-alpha  vs  adj:blend-if 的 range_factor()
     四个滑块（黑低/黑高/白低/白高）+ 线性过渡。对方多两样东西：gray/R/G/B
     四通道因子相乘、Smooth（smoothstep）。这两样我们没有，脚本把差异量出来
     并断言「它确实存在」，免得以后误以为已经对齐。

  C. 已知差距（断言它们存在，作为 v2 的待办清单）
     · 灰权重 0.299/0.587/0.114（Rec.601）vs 对方的 0.3/0.59/0.11
     · 单通道 vs 四通道相乘
     · 只线性，没有 smoothstep
     · NaN 不归零

判据
  浮点经 babl 转一趟掉 7e-7 量级（见 check_min_mid_max.py 的注释），
  逻辑等价的断言用 5e-6；数学上本就不同的差（灰权重、NaN）只记录数值，
  断言「非零」而不是「小于阈值」。
"""

import array
import math
import os
import sys

import gi

gi.require_version('Gegl', '0.4')
from gi.repository import Gegl

Gegl.init()

BW = 'lb:rgb-domain-grayscale'
RA = 'lb:channel-range-to-alpha'
FMT = "R'G'B'A float"

PASS = 0
FAIL = 0
TOL = 5e-6

# 对方的灰权重（blend-if.c: 0.3 R + 0.59 G + 0.11 B）
REF_LUMA = (0.3, 0.59, 0.11)
# 我们的（channel-range-to-alpha.c: 0.299 / 0.587 / 0.114）
OUR_LUMA = (0.299, 0.587, 0.114)


def report(label, ok, detail=""):
    global PASS, FAIL
    if ok:
        PASS += 1
        print("  PASS  %-48s %s" % (label, detail), flush=True)
    else:
        FAIL += 1
        print("  FAIL  %-48s %s" % (label, detail), flush=True)


def note(label, detail=""):
    print("  ..    %-48s %s" % (label, detail), flush=True)


# ---- 跑算子（与 check_min_mid_max.py 同一套） ------------------------------

def bytes_of(px):
    a = array.array('f')
    for p in px:
        a.extend(p)
    return a.tobytes()


def px_of(data):
    a = array.array('f')
    a.frombytes(data)
    return [list(a[i * 4:(i + 1) * 4]) for i in range(len(a) // 4)]


def run_op(px, w, h, op, **props):
    buf = Gegl.Buffer.new(FMT, 0, 0, w, h)
    buf.set(Gegl.Rectangle.new(0, 0, w, h), FMT, bytes_of(px))

    root = Gegl.Node.new()
    src = root.create_child("gegl:buffer-source")
    src.set_property("buffer", buf)
    node = root.create_child(op)
    for k, v in props.items():
        node.set_property(k.replace('_', '-'), v)
    src.connect_to("output", node, "input")

    out = Gegl.Buffer.new(FMT, 0, 0, w, h)
    node.blit_buffer(out, Gegl.Rectangle.new(0, 0, w, h), 0,
                     Gegl.AbyssPolicy.NONE)
    return px_of(out.get(Gegl.Rectangle.new(0, 0, w, h), 1.0, FMT,
                         Gegl.AbyssPolicy.NONE))


# ---- A. 对方的黑白公式（逐行翻自 black-and-white.c 的 bw_gray） -------------

def ref_bw_gray(w, r, g, b):
    """w = (red, yellow, green, cyan, blue, magenta)，全部 0..1。

    对方在数据进循环前做了 sane()（NaN→0、钳到 ±ADJ_BW_LIMIT），这里只对
    有限值负责；NaN 的情形单独在 C 段测。
    """
    mn = min(r, min(g, b))
    mx = max(r, max(g, b))
    rr, gg, bb = r - mn, g - mn, b - mn

    if rr == 0.0:                     # 最小的是红 → 青、绿、蓝
        s = min(gg, bb)
        gray = mn + s * w[3] + (gg - s) * w[2] + (bb - s) * w[4]
    elif gg == 0.0:                   # 最小的是绿 → 洋红、红、蓝
        s = min(rr, bb)
        gray = mn + s * w[5] + (rr - s) * w[0] + (bb - s) * w[4]
    else:                             # 最小的是蓝 → 黄、红、绿
        s = min(rr, gg)
        gray = mn + s * w[1] + (rr - s) * w[0] + (gg - s) * w[2]

    # 对方是 CLAMP(gray, MIN(0, mn), MAX(1, mx))：0..1 之外跟着像素自己的
    # 范围走，不硬钳。我们的算子钳 0..1，所以这组用例只喂 0..1 的像素。
    return min(max(gray, min(0.0, mn)), max(1.0, mx))


# ---- B. 对方的 Blend If 因子（逐行翻自 blend-if.c 的 fade / range_factor） ---

def ref_fade(t, smooth=False):
    t = 0.0 if t < 0.0 else (1.0 if t > 1.0 else t)
    return t * t * (3.0 - 2.0 * t) if smooth else t


def ref_range_factor(v, b0, b1, w0, w1, smooth=False):
    """四个滑块已按 MIN/MAX 排过序（对方 range_set 干的活）。"""
    f = 1.0
    if b1 > 0.0:                                  # black_cut
        if b1 > b0:
            f *= ref_fade((v - b0) / (b1 - b0), smooth)
        elif v < b0:
            f = 0.0
    if w0 < 255.0:                                # white_cut
        if w1 > w0:
            f *= ref_fade((w1 - v) / (w1 - w0), smooth)
        elif v > w1:
            f = 0.0
    return f


# ---- 像素池 ----------------------------------------------------------------

CHIPS = [
    ("red",    1.0, 0.0, 0.0),
    ("yellow", 1.0, 1.0, 0.0),
    ("green",  0.0, 1.0, 0.0),
    ("cyan",   0.0, 1.0, 1.0),
    ("blue",   0.0, 0.0, 1.0),
    ("magenta", 1.0, 0.0, 1.0),
    ("grey",   0.5, 0.5, 0.5),
    ("black",  0.0, 0.0, 0.0),
    ("white",  1.0, 1.0, 1.0),
    ("teal",   0.2, 0.6, 0.55),
    ("skin",   0.75, 0.55, 0.45),
]


def lcg(n, seed=7919, lo=0.0, hi=1.0):
    v = seed
    out = []
    for _ in range(n):
        v = (1103515245 * v + 12345) & 0x7FFFFFFF
        out.append(lo + (hi - lo) * ((v >> 8) % 4096) / 4095.0)
    return out


def rand_px(n, seed=7919):
    rs, gs, bs = lcg(n, seed), lcg(n, seed + 1), lcg(n, seed + 2)
    return [[rs[i], gs[i], bs[i], 1.0] for i in range(n)]


def maxdiff(a, b, comps=4):
    m = 0.0
    for pa, pb in zip(a, b):
        for i in range(comps):
            d = abs(pa[i] - pb[i])
            if d > m:
                m = d
    return m


# ---- A. 黑白 ----------------------------------------------------------------

WEIGHT_SETS = [
    ("默认 40/60/40/60/20/80", (40, 60, 40, 60, 20, 80)),
    ("全 100（→ max）",         (100, 100, 100, 100, 100, 100)),
    ("全 0（→ min）",           (0, 0, 0, 0, 0, 0)),
    ("只有红 100",              (100, 0, 0, 0, 0, 0)),
    ("只有黄 100",              (0, 100, 0, 0, 0, 0)),
    ("只有青 100",              (0, 0, 0, 100, 0, 0)),
    ("红 −70 / 绿 200 / 蓝 −30（红外）", (-70, 0, 200, 0, -30, 0)),
]


def case_black_white():
    print("\nA. lb:rgb-domain-grayscale  ×  adj:black-and-white（Ransom 公式）")

    px = [[r, g, b, 1.0] for _n, r, g, b in CHIPS]
    w, h = len(px), 1

    for label, vals in WEIGHT_SETS:
        got = run_op(px, w, h, BW,
                     red=float(vals[0]), yellow=float(vals[1]),
                     green=float(vals[2]), cyan=float(vals[3]),
                     blue=float(vals[4]), magenta=float(vals[5]))
        want = []
        ww = [v / 100.0 for v in vals]
        for i, (_n, r, g, b) in enumerate(CHIPS):
            gray = min(max(ref_bw_gray(ww, r, g, b), 0.0), 1.0)
            want.append([gray, gray, gray, 1.0])
        d = maxdiff(got, want, 3)
        report("固定色 / %s" % label, d <= TOL, "maxdiff %.2e" % d)

    # 随机像素：六组权重里最容易出分歧的那个
    rnd = rand_px(256)
    got = run_op(rnd, 256, 1, BW, red=40.0, yellow=60.0, green=40.0,
                 cyan=60.0, blue=20.0, magenta=80.0)
    ww = [0.40, 0.60, 0.40, 0.60, 0.20, 0.80]
    want = []
    for p in rnd:
        gray = min(max(ref_bw_gray(ww, p[0], p[1], p[2]), 0.0), 1.0)
        want.append([gray, gray, gray, 1.0])
    d = maxdiff(got, want, 3)
    report("随机 256 色 / 默认权重", d <= TOL, "maxdiff %.2e" % d)

    # 低饱和的边界：对方 PLAN 里记着 Ransom 与 Kuckir 两条公式在低饱和色上
    # 不一致，所以这一排像素最值得钉住
    low = []
    for eps in (0.0, 1e-4, 1e-3, 0.01, 0.05):
        low += [[0.5, 0.5, 0.5 + eps, 1.0], [0.5, 0.5 - eps, 0.5, 1.0],
                [0.5 + eps, 0.5, 0.5, 1.0]]
    got = run_op(low, len(low), 1, BW, red=40.0, yellow=60.0, green=40.0,
                 cyan=60.0, blue=20.0, magenta=80.0)
    want = []
    for p in low:
        gray = min(max(ref_bw_gray(ww, p[0], p[1], p[2]), 0.0), 1.0)
        want.append([gray, gray, gray, 1.0])
    d = maxdiff(got, want, 3)
    report("低饱和边界（±1e-4 … ±0.05）", d <= TOL, "maxdiff %.2e" % d)


# ---- B. Blend If -----------------------------------------------------------

CASES = [
    # (名字, 通道, l1, l2, r1, r2)
    ("默认（恒等）",       "gray",  0, 0, 255, 255),
    ("黑滑块单侧 64",      "gray", 64, 64, 255, 255),
    ("黑滑块拆分 32–96",   "gray", 32, 96, 255, 255),
    ("白滑块单侧 200",     "gray",  0, 0, 200, 200),
    ("白滑块拆分 160–220", "gray",  0, 0, 160, 220),
    ("双侧拆分",           "gray", 20, 80, 160, 230),
    ("红通道 40–120",      "red",  40, 120, 255, 255),
    ("蓝通道白侧 128–192", "blue",  0, 0, 128, 192),
]


def case_blend_if():
    print("\nB. lb:channel-range-to-alpha  ×  adj:blend-if（range_factor）")

    px = [[r, g, b, 1.0] for _n, r, g, b in CHIPS] + rand_px(200, 4242)
    w, h = len(px), 1

    for label, ch, l1, l2, r1, r2 in CASES:
        got = run_op(px, w, h, RA, channel=ch,
                     l1=float(l1), l2=float(l2), r1=float(r1), r2=float(r2))

        # 我方灰用 Rec.601；先按 Rec.601 复刻对方逻辑，证明「除了灰权重，
        # 其余逐点相同」；再按对方的 0.3/0.59/0.11 算一遍，量出灰权重的差。
        bad601, badref = 0, 0
        d601, dref = 0.0, 0.0
        for i, p in enumerate(px):
            x = {"gray": sum(c * v for c, v in zip(OUR_LUMA, p[:3])) * 255.0,
                 "red": p[0] * 255.0, "green": p[1] * 255.0,
                 "blue": p[2] * 255.0}[ch]
            b0, b1 = min(l1, l2) / 255.0, max(l1, l2) / 255.0
            w0, w1_ = min(r1, r2) / 255.0, max(r1, r2) / 255.0
            want = ref_range_factor(x / 255.0, b0, b1, w0, w1_)
            dd = abs(got[i][3] - want)
            d601 = max(d601, dd)
            if dd > TOL:
                bad601 += 1

            if ch == "gray":
                xr = sum(c * v for c, v in zip(REF_LUMA, p[:3])) * 255.0
                wantr = ref_range_factor(xr / 255.0, b0, b1, w0, w1_)
                dr = abs(got[i][3] - wantr)
                dref = max(dref, dr)
                if dr > TOL:
                    badref += 1

        report("逻辑等价 / %s（Rec.601 灰）" % label, bad601 == 0,
               "maxdiff %.2e" % d601)
        if ch == "gray":
            note("  同上，换成对方 0.3/0.59/0.11 灰", "差 %d 像素，最大 %.4f"
                 % (badref, dref))

    # 端点的开闭：对方的 help 原文是「拖到 235 时，比 235 亮的排除在外」，
    # 也就是滑块自己的那个值仍然保留。这里避开 64 / 200 这两个精确值——float32
    # 存 200/255 再乘回 255 会得到 200.000004，边界上翻不翻全看这一位舍入，
    # 测它没有意义。
    edge = [[64 / 255.0, 64 / 255.0, 64 / 255.0, 1.0],
            [63 / 255.0, 63 / 255.0, 63 / 255.0, 1.0],
            [65 / 255.0, 65 / 255.0, 65 / 255.0, 1.0],
            [199 / 255.0, 199 / 255.0, 199 / 255.0, 1.0],
            [201 / 255.0, 201 / 255.0, 201 / 255.0, 1.0]]
    got = run_op(edge, 5, 1, RA, channel="gray",
                 l1=64.0, l2=64.0, r1=200.0, r2=200.0)
    report("端点开闭 / 64 与 199 保留、63 与 201 隐藏",
           abs(got[0][3] - 1.0) <= TOL and abs(got[1][3]) <= TOL
           and abs(got[2][3] - 1.0) <= TOL and abs(got[3][3] - 1.0) <= TOL
           and abs(got[4][3]) <= TOL,
           "%.3f %.3f %.3f %.3f %.3f" % tuple(g[3] for g in got))


# ---- C. 已知差距：断言「它确实存在」 ---------------------------------------

def case_known_gaps():
    print("\nC. 已知差距（这些断言守的是 v2 的待办，不是正确性）")

    # C1 多通道相乘：对方 gray + R + G + B 四个因子连乘；我们一次只有一个
    # channel，要多通道就挂四条滤镜。属性表里没有「同时用几个通道」的开关。
    op = Gegl.Node.new().create_child(RA)
    names = [p.get_name() for p in op.list_properties()]
    has_rgb_mix = any(n in names for n in ("channels", "use-red", "use-gray"))
    report("C1 我们只有单通道（无四通道乘积开关）", not has_rgb_mix,
           "属性：%s" % ",".join(sorted(n for n in names
                                       if n not in ("name", "parent"))))

    # C2 Smooth：对方有 fade = linear / smoothstep 两档
    report("C2 我们没有 smoothstep 档（只有线性）",
           "smooth" not in names and "fade" not in names)

    # C3 灰权重：同一条灰上，两组系数给出的 alpha 不同（最大 0.77/255 ≈ 0.3%）
    v = 100.0 / 255.0
    a601 = ref_range_factor(v, 96 / 255.0, 104 / 255.0, 1.0, 1.0)
    # 用 0.3 权重反解一个「显示值相同、但三通道不同」的像素
    p = [0.6, 0.4, 0.2]
    x601 = sum(c * q for c, q in zip(OUR_LUMA, p)) * 255.0
    xref = sum(c * q for c, q in zip(REF_LUMA, p)) * 255.0
    report("C3 灰权重不同（0.299 vs 0.3）", abs(x601 - xref) > 0.1,
           "同色 %.2f vs %.2f（%.2f 码）" % (x601, xref, abs(x601 - xref)))

    # C4 NaN：对方 sane() 把 NaN 当 0 亮度 → 滑块不动时 alpha 不变（1.0）；
    # 我们没处理，NaN 顺着 luminance() 进比较式，两个区间判断都不成立，
    # 落到「不是 1」的分支 → CLAMP 之后是 0.0，像素直接全透明。
    got = run_op([[float('nan'), 0.5, 0.5, 1.0]], 1, 1, RA, channel="gray",
                 l1=0.0, l2=0.0, r1=255.0, r2=255.0)
    a = got[0][3]
    ref = ref_range_factor(0.0, 0.0, 0.0, 1.0, 1.0)     # NaN 当 0 亮度 → 1.0
    report("C4 NaN 落到 0（全透明），对方当 0 亮度保留",
           abs(a - ref) > 0.5, "alpha = %.3f，对方 %.3f" % (a, ref))


def main():
    case_black_white()
    case_blend_if()
    case_known_gaps()
    print("\n" + "-" * 72)
    print("PASS %d  FAIL %d" % (PASS, FAIL))
    if FAIL:
        sys.exit(1)


main()
