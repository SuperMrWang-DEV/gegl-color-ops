#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""===========================================================================
 SuperMrWang · 曲线数学（Python 侧）/ curve maths, Python side
 ---------------------------------------------------------------------------
 purpose   曲线对话框要画出「和算子实际算出来一模一样的曲线」，所以这里按
           common/curve.h 逐个函数复刻一遍：同样的 Fritsch–Carlson 切线
           限制、同样的 LUT 长度、同样的端点补齐规则。
           The dialog has to draw exactly the curve the operator computes, so
           every rule from common/curve.h is mirrored here: the same
           Fritsch–Carlson tangent limiting, the same LUT length, the same
           rule for filling in the ends.

           两边是同算法的两份实现，不是一份实现的两个包装。tools/check_curves.py
           里有一组对拍：把同一串控制点喂给 C 算子（gegl 跑一遍）和这里的
           lut()，逐点比，差超过 1 码就算回归失败。改任何一侧都必须同时改另一侧。
           These are two implementations of one algorithm, not two wrappers
           around one. check_curves.py cross-checks them point by point.

 尺度      全部归一化到 0…1。物理量与归一化之间的换算由调用方负责（算子里
           是 L 0…100 / C 0…132 / h 0…360；babl 的 HSVA 与 CMYKA 本身就是
           0…1）。
           Everything is normalised to 0…1; the operator maps physical ranges.
 license   GPL-3.0-or-later，见工程根目录 LICENSE
 ============================================================================"""

import math

MAX_POINTS = 32
LUT_N = 1024

# 分量定义：名字 → (是否环形, 默认曲线)
# 环形的默认是「水平中线」（0.5 = 不偏），普通分量默认是对角线
SPACES = {
    'lab':  {'op': 'lb:lab-curves',  'title': 'LAB Curves',
             'parts': [('L', False), ('a', False), ('b', False)]},
    'lch':  {'op': 'lb:lch-curves',  'title': 'LCh Curves',
             'parts': [('L', False), ('C', False), ('h', True)]},
    'hsv':  {'op': 'lb:hsv-curves',  'title': 'HSV Curves',
             'parts': [('H', True), ('S', False), ('V', False)]},
    'hsb':  {'op': 'lb:hsb-curves',  'title': 'HSB Curves',
             'parts': [('H', True), ('S', False), ('B', False)]},
    'hsi':  {'op': 'lb:hsi-curves',  'title': 'HSI Curves',
             'parts': [('H', True), ('S', False), ('I', False)]},
    'hsy':  {'op': 'lb:hsy-curves',  'title': 'HSY Curves',
             'parts': [('H', True), ('S', False), ('Y', False)]},
    'cmyk': {'op': 'lb:cmyk-curves', 'title': 'CMYK Curves',
             'parts': [('C', False), ('M', False), ('Y', False), ('K', False)]},
    # 三条曲线的横轴都是**色相**（不是各自的量），纵轴都是偏移（0.5 = 不动）。
    # 三个都标 ring：默认是水平中线，跟色相那条的约定一致。
    # 与 'lch' 的区别：那里第 i 条曲线查第 i 个分量自己，这里三条查同一个
    # 色相。所以是另一个算子，不能混用。
    'lchpull': {'op': 'lb:lch-pull', 'title': 'LCh Pull',
                'parts': [('L', True), ('C', True), ('h', True)]},
}


def default_points(ring):
    """环形分量的恒等是一条 y=0.5 的水平线；普通分量是对角线。"""
    if ring:
        return [(0.0, 0.5), (1.0, 0.5)]
    return [(0.0, 0.0), (1.0, 1.0)]


def _clamp01(v):
    return 0.0 if v < 0.0 else (1.0 if v > 1.0 else v)


def _hermite(x, x0, x1, y0, y1, m0, m1):
    h = x1 - x0
    if h <= 0:
        return y1
    t = (x - x0) / h
    t2 = t * t
    t3 = t2 * t
    return ((2 * t3 - 3 * t2 + 1) * y0 + (t3 - 2 * t2 + t) * h * m0 +
            (-2 * t3 + 3 * t2) * y1 + (t3 - t2) * h * m1)


def build(points):
    """控制点 → LUT。points 会自动排序、去重（同 x 留后一个）、补端点。

    返回 (lut, identity)。identity 的含义和 C 侧一致：普通分量表示 y==x，
    环形分量表示全程 0.5（零偏移）。
    """
    pts = [(float(x), _clamp01(float(y))) for x, y in points if x is not None]
    pts.sort(key=lambda p: p[0])

    # 同 x 只留最后一个：x 重复会让段长为 0，切线与 LUT 都没定义
    dedup = []
    for x, y in pts:
        if dedup and abs(x - dedup[-1][0]) < 1e-9:
            dedup[-1] = (x, y)
        else:
            dedup.append((x, y))
    pts = dedup[:MAX_POINTS]

    if len(pts) < 2:
        pts = default_points(False)
        return [i / (LUT_N - 1) for i in range(LUT_N)], True

    # 端点补齐：首点不在 0 就补 (0,0)，末点不在 1 就补 (1,1)
    if pts[0][0] > 1e-9 and len(pts) < MAX_POINTS:
        pts.insert(0, (0.0, 0.0))
    if pts[-1][0] < 1.0 - 1e-9 and len(pts) < MAX_POINTS:
        pts.append((1.0, 1.0))

    # 对角线 → 恒等快路径
    if all(abs(y - x) < 1e-9 for x, y in pts):
        return [i / (LUT_N - 1) for i in range(LUT_N)], True

    n = len(pts)
    d = []
    for i in range(n - 1):
        h = pts[i + 1][0] - pts[i][0]
        d.append((pts[i + 1][1] - pts[i][1]) / h if h > 1e-12 else 0.0)

    m = [0.0] * n
    m[0] = d[0]
    m[n - 1] = d[n - 2]
    for i in range(1, n - 1):
        m[i] = 0.5 * (d[i - 1] + d[i])

    # Fritsch–Carlson 限制：切线对夹进半径 3·|割线| 的圆
    for i in range(n - 1):
        if abs(d[i]) < 1e-12:
            m[i] = m[i + 1] = 0.0
            continue
        a = m[i] / d[i]
        b = m[i + 1] / d[i]
        # 圆判据比的是平方，把负号吃掉了。切线跟割线反号时（先降后升的
        # 局部窗口——按色相定向那批曲线全是这个形状）α²+β² 可能远小于 9，
        # 而插值在谷底先冲出去再拐回来：实测 310° 的去饱和窗口在 311° 处
        # 掉到 0.0977，比两侧控制点（0.1012 / 0.1227）都低。Fritsch–Carlson
        # 的前提本来就是 α、β 非负，所以先单独钳一次。
        if a < 0.0:
            m[i] = 0.0
            a = 0.0
        if b < 0.0:
            m[i + 1] = 0.0
            b = 0.0
        s = a * a + b * b
        if s > 9.0:
            t = 3.0 / (s ** 0.5)
            m[i] = t * a * d[i]
            m[i + 1] = t * b * d[i]

    lut = []
    seg = 0
    for i in range(LUT_N):
        v = i / (LUT_N - 1)
        while seg < n - 2 and v > pts[seg + 1][0]:
            seg += 1
        lut.append(_clamp01(_hermite(v, pts[seg][0], pts[seg + 1][0],
                                     pts[seg][1], pts[seg + 1][1],
                                     m[seg], m[seg + 1])))

    lut[0] = _clamp01(pts[0][1])
    lut[-1] = _clamp01(pts[-1][1])
    return lut, False


def sample(lut, v):
    """按 LUT 线性插值，v 归一到 0…1。"""
    v = _clamp01(v)
    t = v * (LUT_N - 1)
    i = int(t)
    if i >= LUT_N - 1:
        return lut[LUT_N - 1]
    f = t - i
    return lut[i] * (1.0 - f) + lut[i + 1] * f


def sample_offset(lut, v):
    """环形分量的偏移采样：偏移量夹 ±0.5 后按模 1 折回。"""
    d = sample(lut, v) - 0.5
    d = -0.5 if d < -0.5 else (0.5 if d > 0.5 else d)
    v += d
    if v < 0.0:
        v += 1.0
    elif v >= 1.0:
        v -= 1.0
    return v


def format_points(points):
    """控制点列表 → 算子认的串："0,0 0.25,0.22 1,1"。"""
    return " ".join("%.5f,%.5f" % (x, y) for x, y in points)


def parse_points(text):
    """算子认的串 → 控制点列表。坏 token 跳过，与 C 侧一致。"""
    out = []
    for tok in (text or "").replace("\t", " ").split():
        if "," not in tok:
            continue
        a, b = tok.split(",", 1)
        try:
            x, y = float(a), float(b)
        except ValueError:
            continue
        out.append((_clamp01(x), _clamp01(y)))
    out.sort(key=lambda p: p[0])
    return out


def format_set(curves):
    """{分量名: [点]} → 整串："L ...|a ...|b ..."。"""
    return "|".join("%s %s" % (name, format_points(pts))
                    for name, pts in curves.items() if pts)


def parse_set(space, text):
    """整串 → {分量名: [点]}，缺的分量给默认曲线。"""
    parts = [n for n, _ring in SPACES[space]['parts']]
    rings = dict(SPACES[space]['parts'])
    got = {}
    order = []
    for i, seg in enumerate((text or "").split("|")):
        seg = seg.strip()
        if not seg:
            continue
        head, _, body = seg.partition(" ")
        if "," in head:                    # 没有名字，整段都是点
            name, body = (parts[i] if i < len(parts) else parts[0]), seg
        elif head in parts:
            name = head
        else:
            name = parts[i] if i < len(parts) else parts[0]
        got[name] = parse_points(body)
        order.append(name)

    out = {}
    for name in parts:
        out[name] = got.get(name) or default_points(rings[name])
    return out


# ---- 牵引（吸管取色 → 三条曲线）/ eyedropper pull → three curves -----------
#
# 一条"牵引"就是五个数：h0 色相中心、sigma 窗口半宽（度）、dL 明度偏移
# （L* 单位）、dC 彩度相对变化（%）、dh 色相旋转（度）。窗口是高斯，按
# **环形**距离衰减，所以跨过 0°/360° 的牵引也能正确落到两侧，曲线在接缝
# 处天然连续（t=0 和 t=1 的权重相等）。
#
# 三个跨度必须与 ops/lch-pull/lch-pull.c 里的 PULL_*_SPAN 一致：
#   L*: 曲线纵轴 0.5 → 偏移 0，满格 1.0 → +50 L*      （span 100）
#   C : 0.5 → ×1.0，满格上/下 → ×1.8 / ×0.2           （span 1.6）
#   h : 0.5 → 0°，满格上/下 → ±180°                    （span 360）

PULL_L_SPAN = 100.0
PULL_C_SPAN = 1.6
PULL_H_SPAN = 360.0
PULL_SAMPLES = 25          # 每 15° 一个控制点，正好 25 个（上限 32）


def hue_distance(a, b):
    """两个色相角之间的最短环形距离（度，0…180）。"""
    d = abs((a - b) % 360.0)
    return 360.0 - d if d > 180.0 else d


def pull_weight(hue, h0, sigma):
    """高斯窗口。sigma 是半宽（度），必须 > 0。"""
    if sigma <= 1e-6:
        return 1.0 if hue_distance(hue, h0) < 1e-6 else 0.0
    d = hue_distance(hue, h0) / sigma
    return math.exp(-0.5 * d * d)


def pull_curves(pulls, samples=PULL_SAMPLES):
    """[牵引] → {'L': [...], 'C': [...], 'h': [...]} 三条曲线的控制点。

    空列表返回三条恒等（水平中线 0.5），也就是"什么都不动"。
    """
    pts = {'L': [], 'C': [], 'h': []}
    for i in range(samples):
        t = i / float(samples - 1)
        hue = t * 360.0
        dl = dc = dh = 0.0
        for (h0, sigma, p_l, p_c, p_h) in pulls:
            w = pull_weight(hue, h0, sigma)
            dl += p_l * w
            dc += p_c * w
            dh += p_h * w
        pts['L'].append((t, _clamp01(0.5 + dl / PULL_L_SPAN)))
        pts['C'].append((t, _clamp01(0.5 + (dc / 100.0) / PULL_C_SPAN)))
        pts['h'].append((t, _clamp01(0.5 + dh / PULL_H_SPAN)))
    return pts


# ---- 参数化门槛（只管 lchpull 空间）-----------------------------------------
#
# 三条曲线说的是「这个色相怎么变」，门槛说的是「这个色相里哪些像素才准变」：
# 彩度区间 × 明度区间，各自带柔化宽度。默认值（彩度 6…150、柔化 5）正好
# 退化成算子里原来那道「中性灰豁免」，所以旧参数的结果不变。
#
# 串格式与曲线一致，四段极简的 `名 值 值 值`，用 | 分隔：
#     c 6 150 5|l 0 100 0
# 只写一段也可以，缺的段用默认值补，这样手写配置不至于被拒。
# 名字 → 算子属性名。顺序也是界面上从左到右的顺序。

LIMIT_KEYS = [
    ('c', ('chroma-low', 'chroma-high', 'chroma-feather')),
    ('l', ('light-low', 'light-high', 'light-feather')),
]

LIMIT_DEFAULT = {
    'chroma-low': 6.0,
    'chroma-high': 150.0,
    'chroma-feather': 5.0,
    'light-low': 0.0,
    'light-high': 100.0,
    'light-feather': 0.0,
}


def parse_limit(text):
    """串 → {算子属性名: 浮点}，缺的/坏的值回落到默认。"""
    out = dict(LIMIT_DEFAULT)
    names = dict((k, v) for k, v in LIMIT_KEYS)
    for seg in (text or '').split('|'):
        seg = seg.strip()
        if not seg:
            continue
        bits = seg.replace(',', ' ').split()
        if not bits or bits[0] not in names:
            continue
        vals = bits[1:4]
        for i, prop in enumerate(names[bits[0]]):
            if i < len(vals):
                try:
                    out[prop] = float(vals[i])
                except ValueError:
                    pass
    return out


def format_limit(vals):
    """{算子属性名: 浮点} → 串。整数值不带小数点，读起来短一点。"""
    def num(v):
        return ('%d' % int(round(v))) if abs(v - round(v)) < 1e-9 else '%.1f' % v

    segs = []
    for key, props in LIMIT_KEYS:
        try:
            segs.append('%s %s' % (key, ' '.join(num(float(vals[p]))
                                                 for p in props)))
        except KeyError:
            segs.append('%s %s' % (key, ' '.join(num(LIMIT_DEFAULT[p])
                                                 for p in props)))
    return '|'.join(segs)


def limit_is_identity(vals):
    """门槛是否等于「全都放行」。界面用它把 hint 从「有门槛」切回默认说明。"""
    return all(abs(float(vals.get(k, LIMIT_DEFAULT[k])) - LIMIT_DEFAULT[k]) < 1e-9
               for k in LIMIT_DEFAULT)
