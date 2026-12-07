# -*- coding: utf-8 -*-
"""lb:min-mid-max 回归：排序三段分解 vs 独立实现，逐像素比对。

    "D:/fastsoftware/GIMP 3/bin/gimp-console-3.2.exe" -i -c -d -f \\
        --batch-interpreter=python-fu-eval \\
        -b "exec(open(r'<repo>/tools/check_min_mid_max.py').read())" --quit

为什么基准是 Python 侧的独立实现：被测代码在 C 里用三次比较交换排序，这里用
sorted() 排，两条路径没有任何共享代码。而且这个算子的定义是纯函数式的
（一个像素进、一个像素出，不看邻域），暴力实现不需要近似。

最要紧的一组断言是「和 lb:rgb-domain-grayscale 对得上」：黑白那支的六个滑块
全 100 时 gray = max、全 0 时 gray = min、全 50 时 gray = (max+min)/2，正好是
本算子的 (1,1) / (0,0) / (0.5,0.5)。三条都过，才说明这个原语真的托住了黑白。

覆盖：
  · 五个模式（value / min / mid / span / mix）对七种固定色
  · mix 的四个端点：全 1 → max、全 0 → min、各 0.5 → (max+min)/2、1/0 → mid
  · 随机图 64×48 五种模式逐像素
  · alpha 原样保留
  · 与 lb:rgb-domain-grayscale 三档滑块交叉验证
  · 系数 -2 / 3（超范围）只 clamp，不产生 NaN
  · 灰阶输入对 mix 系数的免疫（三段差全 0）
  · 默认 mode 是 value
"""

import array
import math
import os
import sys

import gi

gi.require_version('Gegl', '0.4')
from gi.repository import Gegl

Gegl.init()

OP = 'lb:min-mid-max'
BW = 'lb:rgb-domain-grayscale'
FMT = "R'G'B'A float"

PASS = 0
FAIL = 0

# float32 走 babl 转一趟（R'G'B'A float → 算子内部格式 → 回来）会掉几位，
# 实测 7e-7 量级；留到 5e-6 才不会在别的机器上偶发。
TOL = 5e-6


def report(label, ok, detail=""):
    global PASS, FAIL
    if ok:
        PASS += 1
        print("  PASS  %-52s %s" % (label, detail), flush=True)
    else:
        FAIL += 1
        print("  FAIL  %-52s %s" % (label, detail), flush=True)


# ---- 造图 ------------------------------------------------------------------

CHIPS = [
    ("red",    1.0, 0.0, 0.0),
    ("yellow", 1.0, 1.0, 0.0),
    ("cyan",   0.0, 1.0, 1.0),
    ("gray",   0.5, 0.5, 0.5),
    ("black",  0.0, 0.0, 0.0),
    ("white",  1.0, 1.0, 1.0),
    ("teal",   0.2, 0.6, 0.55),
]


def lcg(n, seed=7919, lo=0.0, hi=1.0):
    v = seed
    out = []
    for _ in range(n):
        v = (1103515245 * v + 12345) & 0x7FFFFFFF
        out.append(lo + (hi - lo) * ((v >> 8) % 4096) / 4095.0)
    return out


def random_px(w, h, seed=7919, alpha=False):
    n = w * h
    rs = lcg(n, seed)
    gs = lcg(n, seed + 1)
    bs = lcg(n, seed + 2)
    as_ = lcg(n, seed + 3) if alpha else [1.0] * n
    return [[rs[i], gs[i], bs[i], as_[i]] for i in range(n)]


# ---- 期望值 / independent reference ---------------------------------------

def expect_one(p, mode, w1, w2):
    mx, md, mn = sorted(p[:3], reverse=True)
    if mode == 'value':
        y = mx
    elif mode == 'min':
        y = mn
    elif mode == 'mid':
        y = md
    elif mode == 'span':
        y = mx - mn
    else:
        y = mn + (md - mn) * w1 + (mx - md) * w2
    y = min(max(y, 0.0), 1.0)
    return [y, y, y, p[3]]


def expect(px, mode, w1=0.5, w2=0.5):
    return [expect_one(p, mode, w1, w2) for p in px]


# ---- 跑算子 ----------------------------------------------------------------

def bytes_of(px):
    a = array.array('f')
    for p in px:
        a.extend(p)
    return a.tobytes()


def px_of(data):
    a = array.array('f')
    a.frombytes(data)
    return [list(a[i * 4:(i + 1) * 4]) for i in range(len(a) // 4)]


def run_op(px, w, h, op=OP, **props):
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


def maxdiff(a, b):
    m = 0.0
    for pa, pb in zip(a, b):
        for i in range(4):
            d = abs(pa[i] - pb[i])
            if d > m:
                m = d
    return m


# ---- 用例 ------------------------------------------------------------------

def case_chips():
    """七种固定色 × 四个读模式。"""
    px = [[r, g, b, 1.0] for _n, r, g, b in CHIPS]
    w, h = len(px), 1
    for mode in ('value', 'min', 'mid', 'span'):
        got = run_op(px, w, h, mode=mode)
        want = expect(px, mode)
        d = maxdiff(got, want)
        report("固定色 / %s" % mode, d <= TOL, "maxdiff %.2e" % d)

    # 单独把几个容易看错的点钉住
    got = run_op([[1.0, 1.0, 0.0, 1.0]], 1, 1, mode='mid')
    report("纯黄的 mid 是 1（R=G 都是 max）", abs(got[0][0] - 1.0) <= TOL,
           "%.4f" % got[0][0])
    got = run_op([[0.2, 0.6, 0.55, 1.0]], 1, 1, mode='span')
    report("teal 的 span = 0.40", abs(got[0][0] - 0.40) <= TOL,
           "%.4f" % got[0][0])
    got = run_op([[0.5, 0.5, 0.5, 1.0]], 1, 1, mode='span')
    report("灰的 span 是 0", abs(got[0][0]) <= TOL, "%.4f" % got[0][0])


def case_mix_ends():
    """mix 的四个端点。"""
    px = [[r, g, b, 1.0] for _n, r, g, b in CHIPS]
    w, h = len(px), 1

    ends = [
        ("全 1 → max",        1.0, 1.0, lambda mx, md, mn: mx),
        ("全 0 → min",        0.0, 0.0, lambda mx, md, mn: mn),
        ("各 0.5 → (max+min)/2", 0.5, 0.5, lambda mx, md, mn: (mx + mn) / 2),
        ("1 / 0 → mid",       1.0, 0.0, lambda mx, md, mn: md),
    ]
    for label, w1, w2, fn in ends:
        got = run_op(px, w, h, mode='mix', w_mid_min=w1, w_max_mid=w2)
        bad = []
        for i, (_n, r, g, b) in enumerate(CHIPS):
            mx, md, mn = sorted([r, g, b], reverse=True)
            want = fn(mx, md, mn)
            if abs(got[i][0] - want) > 1e-6:
                bad.append("%s %.4f≠%.4f" % (_n, got[i][0], want))
        report("mix %s" % label, not bad, "; ".join(bad[:3]))


def case_random():
    """随机图，五种模式逐像素。"""
    w, h = 64, 48
    px = random_px(w, h)
    for mode in ('value', 'min', 'mid', 'span', 'mix'):
        got = run_op(px, w, h, mode=mode, w_mid_min=0.35, w_max_mid=0.8)
        want = expect(px, mode, 0.35, 0.8)
        d = maxdiff(got, want)
        report("随机 %dx%d / %s" % (w, h, mode), d <= TOL,
               "maxdiff %.2e" % d)


def case_alpha():
    w, h = 32, 16
    px = random_px(w, h, seed=4242, alpha=True)
    got = run_op(px, w, h, mode='mix', w_mid_min=1.0, w_max_mid=1.0)
    d = max(abs(got[i][3] - px[i][3]) for i in range(len(px)))
    report("alpha 原样保留", d <= TOL, "maxdiff %.2e" % d)


def case_vs_black_white():
    """和 lb:rgb-domain-grayscale 交叉验证：三个滑块档位对上三个系数档位。"""
    w, h = 64, 48
    px = random_px(w, h, seed=1234)

    pairs = [
        ("滑块全 100 = value(1,1)", 100.0, 'value', 1.0, 1.0),
        ("滑块全 0 = min(0,0)",      0.0, 'min',   0.0, 0.0),
        ("滑块全 50 = mix(.5,.5)",  50.0, 'mix',   0.5, 0.5),
    ]
    for label, slider, mode, w1, w2 in pairs:
        bw = run_op(px, w, h, op=BW,
                    red=slider, yellow=slider, green=slider,
                    cyan=slider, blue=slider, magenta=slider,
                    tint_enabled=False)
        mine = run_op(px, w, h, mode=mode, w_mid_min=w1, w_max_mid=w2)
        d = maxdiff(bw, mine)
        report("黑白交叉：%s" % label, d <= TOL, "maxdiff %.2e" % d)


def case_clamp():
    """系数超范围只 clamp。"""
    px = [[0.8, 0.3, 0.1, 1.0]]
    got = run_op(px, 1, 1, mode='mix', w_mid_min=-2.0, w_max_mid=-2.0)
    ok = all(math.isfinite(got[0][i]) for i in range(4)) and got[0][0] == 0.0
    report("系数 -2 → 钳到 0、无 NaN", ok, "%.4f" % got[0][0])

    got = run_op(px, 1, 1, mode='mix', w_mid_min=3.0, w_max_mid=3.0)
    ok = all(math.isfinite(got[0][i]) for i in range(4)) and got[0][0] == 1.0
    report("系数 3 → 钳到 1、无 NaN", ok, "%.4f" % got[0][0])


def case_grey_immunity():
    """灰阶输入对 mix 系数免疫：三段差全 0，输出恒等于原值。"""
    n = 64
    px = [[i / (n - 1.0), ] * 3 + [1.0] for i in range(n)]
    for w1, w2 in ((0.0, 0.0), (0.5, 0.5), (1.0, 1.0), (2.5, -1.5)):
        got = run_op(px, n, 1, mode='mix', w_mid_min=w1, w_max_mid=w2)
        d = max(abs(got[i][0] - px[i][0]) for i in range(n))
        report("灰阶免疫（%.1f, %.1f）" % (w1, w2), d <= TOL,
               "maxdiff %.2e" % d)


def case_default_mode():
    px = [[0.9, 0.4, 0.1, 1.0]]
    got = run_op(px, 1, 1)
    report("不传 mode 时默认 value(max)", abs(got[0][0] - 0.9) <= TOL,
           "%.4f" % got[0][0])


def main():
    print("=" * 72)
    print("lb:min-mid-max 回归")
    print("=" * 72)

    for fn in (case_chips, case_mix_ends, case_random, case_alpha,
               case_vs_black_white, case_clamp, case_grey_immunity,
               case_default_mode):
        fn()

    print("-" * 72)
    print("PASS %d  FAIL %d" % (PASS, FAIL))
    return 0 if FAIL == 0 else 1


if __name__ == "__main__":
    main()
