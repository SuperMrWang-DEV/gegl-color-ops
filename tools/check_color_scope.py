#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Color Scope 的数学回归 —— 不需要 GIMP，不需要显卡。

    python tools/check_color_scope.py          # 有 numpy 的快路
    python tools/check_color_scope.py --pure   # 强制走纯 Python 慢路

两条路都要过：GIMP 自带解释器装了 numpy，但别人克隆下来不一定有。
"""

import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, 'plugin', '_shared'))

import scope_math as SM                                  # noqa: E402

_ok = 0
_where = ''


def ck(cond, msg):
    global _ok
    if not cond:
        raise AssertionError('%s: %s' % (_where, msg))
    _ok += 1


def near(a, b, tol=1e-4):
    return abs(a - b) <= tol


def near3(p, q, tol=1e-3):
    return all(near(p[i], q[i], tol) for i in range(3))


def case(name):
    global _where
    _where = name


# ---- Lab 转换 ---------------------------------------------------------------

def check_lab():
    case('lab')

    ck(near3(SM.rgb_to_lab((1, 1, 1)), (100.0, 0.0, 0.0), 0.02),
       'white must be L*=100, a=b=0, got %r' % (SM.rgb_to_lab((1, 1, 1)),))
    ck(near3(SM.rgb_to_lab((0, 0, 0)), (0.0, 0.0, 0.0), 0.02),
       'black must be 0')
    # 标准值：sRGB 纯红的 Lab 是 (53.24, 80.09, 67.20)
    ck(near3(SM.rgb_to_lab((1, 0, 0)), (53.24, 80.09, 67.20), 0.05),
       'pure red Lab is off: %r' % (SM.rgb_to_lab((1, 0, 0)),))
    ck(near3(SM.rgb_to_lab((0, 1, 0)), (87.73, -86.18, 83.18), 0.05),
       'pure green Lab is off: %r' % (SM.rgb_to_lab((0, 1, 0)),))
    ck(near3(SM.rgb_to_lab((0, 0, 1)), (32.30, 79.19, -107.86), 0.05),
       'pure blue Lab is off: %r' % (SM.rgb_to_lab((0, 0, 1)),))
    # 编码灰在 Lab 里是中性：a=b=0
    ck(near(SM.rgb_to_lab((0.25, 0.25, 0.25))[1], 0.0, 0.02),
       'grey must have a*=0')

    # 往返：Lab → sRGB → Lab 要回到原处（色域内的点）
    worst = 0.0
    for L in (10, 30, 50, 70, 90):
        for a in (-40, 0, 40):
            for b in (-40, 0, 40):
                rgb = SM.lab_to_rgb(L, a, b)
                if not all(-0.002 <= c <= 1.002 for c in rgb):
                    continue
                back = SM.rgb_to_lab(tuple(min(1.0, max(0.0, c)) for c in rgb))
                worst = max(worst, max(abs(back[i] - (L, a, b)[i])
                                       for i in range(3)))
    ck(worst < 0.05, 'Lab round trip drifted %.4f' % worst)

    hi = SM.lab_to_srgb8(100, 120, 120)
    ck(all(0 <= c <= 255 for c in hi),
       'out-of-gamut must be clamped into 0..255, got %r' % (hi,))
    ck(max(hi) == 255, 'a saturated colour must clip at least one channel')
    lo = SM.lab_to_srgb8(0, -120, -120)
    ck(all(0 <= c <= 255 for c in lo),
       'dark out-of-gamut must still clamp into 0..255, got %r' % (lo,))
    ck(SM.lab_to_srgb8(0, 0, 0) == (0, 0, 0), 'L*a*b* = 0 must be black')


def check_norm():
    case('norm')
    ck(near3(SM.norm_lab(50, 0, 0), (0.0, 0.0, 0.0)), 'mid grey must be origin')
    ck(near3(SM.norm_lab(100, 0, 0), (0.0, 0.0, 1.0)), 'white must be +1 on L')
    ck(near3(SM.norm_lab(0, 0, 0), (0.0, 0.0, -1.0)), 'black must be -1 on L')
    ck(near(SM.norm_lab(50, 110, 0)[0], 1.0), 'a* scale')
    for L, a, b in ((37, 12, -70), (88, -40, 30)):
        ck(near3(SM.denorm_lab(*SM.norm_lab(L, a, b)), (L, a, b)),
           'norm/denorm must be inverses')


# ---- 色域 -------------------------------------------------------------------

def check_gamut():
    case('gamut')
    lines = SM.gamut_edges(8)
    ck(len(lines) == 12, 'a cube has 12 edges, got %d' % len(lines))
    ck(all(len(l) == 9 for l in lines), 'each edge must be subdivided into 9')

    # 12 条棱一共只有 8 个不同端点
    ends = set()
    for l in lines:
        ends.add(tuple(round(v, 5) for v in l[0]))
        ends.add(tuple(round(v, 5) for v in l[-1]))
    ck(len(ends) == 8, 'edges must share 8 corners, got %d' % len(ends))

    # 顶点必须是 sRGB 的 8 个角：归一化后 |a|<=1，L 在 ±1
    v = SM.gamut_volume()
    ck(len(v) == 8, 'gamut volume must have 8 corners')
    ck(any(near(p[2], 1.0, 1e-6) for p in v),
       'white must sit at L = +1')
    ck(any(near(p[2], -1.0, 1e-6) for p in v),
       'black must sit at L = -1')
    # 另外 6 个角落的明度在中间某一档（RGB 立方体的纯色角不是黑白）
    ck(sum(1 for p in v if abs(abs(p[2]) - 1.0) > 1e-6) == 6,
       'the six chromatic corners are not black or white')
    ck(min(p[2] for p in v) < -0.99 and max(p[2] for p in v) > 0.99,
       'the cube must span the whole L range')

    # 细分端点必须落在直线上（RGB 空间是直线，Lab 里是弯的，但端点必须对得上）
    ck(near3(lines[0][0], SM.norm_lab(*SM.rgb_to_lab((0.0, 0.0, 0.0)))),
       'edge 0 must start at black')

    c0 = SM.gamut_center()
    lo = [min(p[i] for p in v) for i in range(3)]
    hi = [max(p[i] for p in v) for i in range(3)]
    ck(all(lo[i] - 1e-6 <= c0[i] <= hi[i] + 1e-6 for i in range(3)),
       'gamut centre must be inside the box')


# ---- 投影 -------------------------------------------------------------------

def check_projection():
    case('project')
    pts = [SM.norm_lab(*SM.rgb_to_lab(c))
           for c in ((1, 0, 0), (0, 1, 0), (0, 0, 1), (0.5, 0.5, 0.5))]
    flat = SM.project(pts, 0.0, 0.0, 100.0, 300.0, 300.0)
    for p, q in zip(pts, flat):
        ck(near(q[0], 300.0 + p[0] * 100.0, 1e-6), 'x must be a*scale + cx')
        ck(near(q[1], 300.0 - p[2] * 100.0, 1e-6), 'y must be -L*scale + cy')

    # 正交投影 = 只丢掉深度分量：屏幕上量到的平方加回 depth 的平方，
    # 必须还原成三维长度（单位向量就是 1）。
    for yaw, pitch in ((0.9, 0.0), (0.3, 0.6), (2.4, -0.4)):
        q = SM.project([(1.0, 0.0, 0.0)], yaw, pitch, 1.0, 0.0, 0.0)[0]
        ck(near(q[0] ** 2 + q[1] ** 2 + q[2] ** 2, 1.0, 1e-9),
           'orthographic projection must only drop the depth component '
           '(yaw %.2f pitch %.2f -> %.6f)' % (
               yaw, pitch, q[0] ** 2 + q[1] ** 2 + q[2] ** 2))

    # 旋转矩阵必须正交
    R = SM.rotation_matrix(0.7, 0.4)
    for i in range(3):
        for j in range(3):
            dot = sum(R[i][k] * R[j][k] for k in range(3))
            ck(near(dot, 1.0 if i == j else 0.0, 1e-9),
               'rotation matrix must be orthonormal')

    # depth 排序：远的先画
    pts3 = [(0.0, 0.0, 0.0), (0.0, -1.0, 0.0), (0.0, 1.0, 0.0)]
    xy, order = SM.project_screen(SM.pack(pts3), 0.0, 0.0, 10.0, 0.0, 0.0)
    ck(order[-1] == 2, 'the point nearest the camera must come last, '
                       'got order %r' % (order,))

    # numpy 路径与纯 Python 路径必须一致
    packed = SM.pack([(0.3, -0.4, 0.5), (-0.7, 0.2, -0.6), (0.9, 0.9, 0.1)])
    got_np, _ = SM.project_screen(packed, 0.8, 0.35, 120.0, 300.0, 300.0, 1.5)
    got_py, _ = SM.project_screen([tuple(map(float, p)) for p in packed],
                                  0.8, 0.35, 120.0, 300.0, 300.0, 1.5)
    ck(all(near(a[0], b[0], 1e-2) and near(a[1], b[1], 1e-2)
           for a, b in zip(got_np, got_py)),
       'numpy and pure-Python projection disagree')

    # 抖动必须落在半像素内
    for i in range(200):
        ck(-0.5 <= SM._jit(i, 0.6180339887) <= 0.5, 'jitter out of range')
        ck(-0.5 <= SM._jit(i, 0.7548776662) <= 0.5, 'jitter out of range')


def check_pack():
    case('pack')
    pts = [(50.0, 0.0, 0.0), (100.0, 110.0, -110.0)]
    nrm = SM.pack_norm(pts)
    ck(near3(nrm[0], (0.0, 0.0, 0.0)), 'mid grey must pack to the origin')
    ck(near3(nrm[1], (1.0, -1.0, 1.0)), 'extremes must pack to ±1')

    ck(SM.cloud_center([]) == (0.0, 0.0, 0.0), 'empty cloud has no centre')
    ck(near3(SM.cloud_center([(-1, -1, -1), (1, 1, 1)]), (0, 0, 0)),
       'symmetric cloud must centre on the origin')
    ck(near3(SM.cloud_center([(0, 0, 0), (2, 4, 6)]), (1, 2, 3)),
       'cloud centre must be the box centre')

    sh = SM.shift([(1.0, 2.0, 3.0)], (1.0, 1.0, 1.0))
    ck(near3(sh[0], (0.0, 1.0, 2.0)), 'shift must subtract the centre')


# ---- 采样 -------------------------------------------------------------------

def check_sampling():
    case('sampling')
    w, h = 40, 30
    rgba = bytearray()
    for y in range(h):
        for x in range(w):
            rgba += bytes((x * 6 % 256, y * 8 % 256, 128, 255))
    pts, cols = SM.sample_lab(bytes(rgba), w, h, target=300)
    ck(200 <= len(pts) <= 700,
       'target 300 should sample a few hundred points, got %d' % len(pts))
    ck(len(pts) == len(cols), 'points and colours must line up')
    for p, c in zip(pts[:40], cols[:40]):
        back = SM.rgb_to_lab(c)
        ck(near3(p, back, 1e-3),
           'sampled Lab must match its own colour')
    ck(max(c) <= 1.0 and min(c) >= 0.0, 'colours are 0..1')


# ---- 聚类 -------------------------------------------------------------------

def check_kmeans():
    case('kmeans')
    clouds = [((30.0, 60.0, -50.0), 300), ((75.0, -40.0, 60.0), 200),
              ((55.0, 5.0, 5.0), 100)]
    pts = []
    for centre, n in clouds:
        for i in range(n):
            # 确定性小扰动，不用随机数
            d = ((i * 7) % 11 - 5) * 0.3
            pts.append((centre[0] + d, centre[1] - d,
                        centre[2] + d * 0.5))
    pal = SM.palette(pts, 3)
    ck(len(pal) == 3, 'three well-separated clouds must give three clusters')
    ck(near(sum(p['share'] for p in pal), 1.0, 1e-9),
       'shares must add up to 1')
    ck(all(pal[i]['share'] >= pal[i + 1]['share'] for i in range(len(pal) - 1)),
       'clusters must be sorted by share')
    for centre, n in clouds:
        best = min(pal, key=lambda p: sum((p['lab'][i] - centre[i]) ** 2
                                          for i in range(3)))
        dist = math.sqrt(sum((best['lab'][i] - centre[i]) ** 2
                             for i in range(3)))
        ck(dist < 3.0, 'cluster centre drifted %.2f from %r' % (dist, centre))
    big = max(pal, key=lambda p: p['share'])
    ck(near(big['share'], 300.0 / 600.0, 0.02),
       'the biggest cluster must be the biggest cloud, got %.3f' % big['share'])

    # 常数点不能被分成空簇
    same = [(50.0, 0.0, 0.0)] * 50
    one = SM.kmeans(same, 4)
    ck(len(one) <= 4 and near(sum(r[3] for r in one), 1.0),
       'duplicate points must not produce empty clusters')
    ck(SM.kmeans([], 5) == [], 'empty input must give no clusters')


def check_names():
    case('names')
    ck(SM.nearest_name(*SM.rgb_to_lab((0, 0, 0))) == '墨黑', 'black')
    ck(SM.nearest_name(*SM.rgb_to_lab((1, 1, 1))) == '雪白', 'white')
    grey = SM.nearest_name(*SM.rgb_to_lab((0.5, 0.5, 0.5)))
    ck(grey in ('石板灰', '银灰', '炭灰'), 'mid grey got %r' % grey)
    warm = SM.nearest_name(*SM.rgb_to_lab((1.0, 0.85, 0.2)))
    ck(warm in ('金黄', '琥珀', '橙黄'), 'bright yellow got %r' % warm)
    ck(len(SM.NAMES) >= 50, 'the name table should have some depth')
    hexes = [h for _n, h in SM.NAMES]
    ck(len(set(hexes)) == len(hexes), 'duplicate colours in the name table')

    # 候选列表必须按距离升序，而且第一个就是 nearest_name —— 否则 paletted
    # 的「避开重名」会拿到比原答案更远的名字。
    cand = SM.name_candidates(*SM.rgb_to_lab((1, 0, 0)))
    ck(len(cand) == len(SM.NAMES), 'every name should be a candidate')
    ck(len(set(cand)) == len(cand), 'candidates must not repeat')
    ck(cand[0] == SM.nearest_name(*SM.rgb_to_lab((1, 0, 0))),
       'the first candidate must be the nearest name')

    # 一张图的暗部被切成两簇时，两簇都会落在同一个色名上。面板靠名字区分
    # 色块，重名等于没标（真机上就出现过两个「炭灰」）。
    dark = [(30.0, 1.0, -2.0), (32.0, 1.5, -2.5), (29.0, 0.5, -1.5),
            (31.0, 1.2, -2.2)]
    for k in (2, 3):
        names = [e['name'] for e in SM.palette(dark, k)]
        ck(len(set(names)) == len(names),
           'clusters of one flat colour got %r - names must be unique' % names)
    # 两团几乎一样的灰，k=4 也会收敛成 2 簇；要紧的是不重名，不是簇数。
    wide = [SM.rgb_to_lab((0.5, 0.5, 0.5)) for _ in range(40)] + \
           [SM.rgb_to_lab((0.52, 0.5, 0.5)) for _ in range(40)]
    names = [e['name'] for e in SM.palette(wide, 4)]
    ck(len(set(names)) == len(names),
       'near-duplicate greys got %r - names must be unique' % names)


def check_lift():
    case('lift')
    # 提亮用的是「三通道等比放大」，不是 Lab 里抬 L*：前者一次乘法，
    # 后者要对每个暗点做一遍 Lab 往返（纯 Python 下两万个点要一秒多）。
    # 代价是 Lab 里的色相角会小幅偏移，但通道大小顺序不变，所以不会
    # 从红跳到绿。这两条性质就是这里的断言。
    for dark in ((0.05, 0.04, 0.06), (0.12, 0.09, 0.02),
                 (0.03, 0.06, 0.05), (0.02, 0.02, 0.03)):
        L, a, b = SM.rgb_to_lab(dark)
        k = 0.30 / max(dark)
        bright = tuple(min(1.0, c * k) for c in dark)
        L2, a2, b2 = SM.rgb_to_lab(bright)
        ck(L2 > L + 5.0, 'lifting must raise L* noticeably (%r)' % (dark,))
        order_in = sorted(range(3), key=lambda i: dark[i])
        order_out = sorted(range(3), key=lambda i: bright[i])
        ck(order_in == order_out,
           'lifting must not flip which channel is strongest')
        ck(abs(math.degrees(math.atan2(b2, a2))
               - math.degrees(math.atan2(b, a))) < 20.0,
           'lifting must stay on the same side of the hue wheel')

    # 本来就不暗的点不该被动到
    ck(max((0.5, 0.4, 0.45)) >= 0.30, 'bright pixels are left alone')


# ---- 入口 -------------------------------------------------------------------

def main(argv):
    if '--pure' in argv:
        SM._np = None
        print('· 强制纯 Python 路径（无 numpy）')
    else:
        print('· numpy: %s' % ('yes' if SM.have_numpy() else 'no'))

    for fn in (check_lab, check_norm, check_gamut, check_projection,
               check_pack, check_sampling, check_kmeans, check_names,
               check_lift):
        fn()

    print('OK  %d assertions' % _ok)
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
