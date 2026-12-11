#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Histogram Scope 的数学回归 —— 不需要 GIMP。

    python tools/check_hist_space.py          # 有 numpy 的快路
    python tools/check_hist_space.py --pure   # 强制走纯 Python 慢路

两条路都要过：GIMP 自带解释器装了 numpy，但别人克隆下来不一定有。
收尾写 `OK  N assertions`，和 run_plugin_checks 的 COUNT_RE 对得上。

断言里的量纲不是抄公式抄来的，是在 GIMP 3.2 里用纯红 / 中灰 / 纯白三个
色块实测出来的（tools/_space_probe.py 就是干这个的）。Lab 的 54.29 和 XYZ
的 0.9642 都是 babl 的真实输出，所以这里拿它们当基准，而不是自己再算一遍
—— 自己算的那套 D65 矩阵和 babl 的 D50 PCS 对不上，测了也白测。
"""

import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, 'plugin', '_shared'))

import hist_space as HS                                  # noqa: E402

_ok = 0
_where = ''


def ck(cond, msg):
    global _ok
    if cond:
        _ok += 1
        return
    print('FAIL  [%s] %s' % (_where, msg))
    raise SystemExit(1)


def near(a, b, tol=1e-3):
    return abs(float(a) - float(b)) <= tol


def f4(*vals):
    return struct.pack('<%df' % len(vals), *vals)


def u8(*vals):
    return struct.pack('<%dB' % len(vals), *vals)


# 实测的三个样本：纯红 / 中灰 128 / 纯白
RED = (255, 0, 0)
GRAY = (128, 128, 128)
WHITE = (255, 255, 255)


# ---- 空间表 -----------------------------------------------------------------

def check_table():
    global _where
    _where = 'table'
    keys = [s['key'] for s in HS.SPACES]
    ck(keys == ['rgb', 'hsv', 'hsl', 'hsi', 'hsy', 'lab', 'lch', 'xyz', 'cmyk'],
       'nine spaces, in device → perceptual → print order')
    ck(len(set(keys)) == len(keys), 'no duplicate keys')
    for s in HS.SPACES:
        ck(len(s['comps']) in (3, 4), '%s has 3 or 4 components' % s['key'])
        for c in s['comps']:
            name, label, lo, hi, col = c
            ck(hi > lo, '%s/%s has a positive range' % (s['key'], name))
            ck(col == 'rainbow' or (len(col) == 3 and
                                    all(0.0 <= v <= 1.0 for v in col)),
               '%s/%s colour is drawable' % (s['key'], name))
        # babl 格式：只有 hsi / hsy 允许为空
        ck((s['fmt'] is None) == (s['key'] in ('hsi', 'hsy')),
           '%s: only HSI/HSY skip babl' % s['key'])
    # 每个空间的量纲差异必须真的存在，否则这个模块没必要存在
    xyz = HS.space('xyz')
    ck(near(xyz['comps'][0][3], 0.9642) and near(xyz['comps'][2][3], 0.8249),
       'XYZ upper bounds are the D50 white, not 1.0')
    lab = HS.space('lab')
    ck(lab['comps'][1][2] < 0.0 < lab['comps'][1][3],
       'Lab a* range straddles zero')


# ---- babl 解析 ---------------------------------------------------------------

def check_rgb():
    global _where
    _where = 'rgb'
    data = u8(255, 0, 0, 255, 128, 128, 128, 255, 255, 255, 255, 255)
    c = HS.parse_babl('rgb', data, 3, 1)
    ck(sorted(c) == ['b', 'g', 'r'], 'RGB yields r/g/b')
    ck(list(c['r']) == [255.0, 128.0, 255.0], 'R channel')
    ck(list(c['g']) == [0.0, 128.0, 255.0], 'G channel')
    ck(list(c['b']) == [0.0, 128.0, 255.0], 'B channel')
    ck(len(c['r']) == 3, 'one value per pixel')


def check_lab():
    global _where
    _where = 'lab'
    # 实测：红 54.29/80.81/69.90，灰 53.59/0/0，白 100/0/0
    data = f4(54.29, 80.81, 69.90, 1.0,
              53.59, 0.0, 0.0, 1.0,
              100.0, 0.0, 0.0, 1.0)
    c = HS.parse_babl('lab', data, 3, 1)
    ck(near(c['l'][0], 54.29, 1e-2), 'L of pure red')
    ck(near(c['a'][0], 80.81, 1e-2), 'a* of pure red (magenta side)')
    ck(near(c['b'][0], 69.90, 1e-2), 'b* of pure red (yellow side)')
    ck(near(c['a'][1], 0.0, 1e-4), 'a* of neutral grey is zero')
    ck(near(c['l'][2], 100.0, 1e-4), 'L of white')
    # alpha 不能被当成第四个色彩分量
    ck('alpha' not in c and len(c) == 3, 'alpha is dropped, not a component')


def check_polar_scale():
    global _where
    _where = 'polar-scale'
    # babl 给的是 0…1，属性给的是 0…360 / 0…100，scale 表负责这一步
    hsl = HS.parse_babl('hsl', f4(0.0, 1.0, 0.5, 1.0,
                                  0.0, 0.0, 0.502, 1.0,
                                  0.0, 0.0, 1.0, 1.0), 3, 1)
    ck(near(hsl['s'][0], 100.0, 1e-3), 'HSL S 0…1 → 0…100')
    ck(near(hsl['l'][0], 50.0, 1e-3), 'HSL L of pure red is 50%')
    ck(near(hsl['l'][1], 50.2, 1e-3), 'HSL L of mid grey is 50.2%')
    ck(near(hsl['l'][2], 100.0, 1e-3), 'HSL L of white')
    hsv = HS.parse_babl('hsv', f4(0.0, 1.0, 1.0, 1.0), 1, 1)
    ck(near(hsv['v'][0], 100.0, 1e-3), 'HSV V of pure red is 100%')


def check_xyz():
    global _where
    _where = 'xyz'
    # 实测：白 = 0.9642 / 1.0 / 0.8249（D50），红 = 0.436 / 0.2225 / 0.01392
    c = HS.parse_babl('xyz', f4(0.436, 0.2225, 0.01392, 1.0,
                                0.9642, 1.0, 0.8249, 1.0), 2, 1)
    ck(near(c['x'][1], 0.9642, 1e-4), 'X of white is the D50 X, not 1.0')
    ck(near(c['z'][1], 0.8249, 1e-4), 'Z of white is the D50 Z, not 1.0')
    ck(near(c['y'][1], 1.0, 1e-4), 'Y of white is 1.0')
    # 白色必须落在 X 的窗口里，不能被裁掉
    xsp = HS.space('xyz')['comps'][0]
    ck(c['x'][1] <= xsp[3] + 1e-6, 'white fits inside the X window')


def check_cmyk():
    global _where
    _where = 'cmyk'
    # CMYK float 是 4 个色彩通道、没有 alpha；值依赖 GIMP 里的 ICC 配置
    c = HS.parse_babl('cmyk', f4(0.0, 1.0, 1.0, 0.0,
                                 0.0, 0.0, 0.0, 0.0), 2, 1)
    ck(sorted(c) == ['c', 'k', 'm', 'y'], 'four plates, no alpha')
    ck(near(c['m'][0], 100.0, 1e-3) and near(c['k'][1], 0.0, 1e-3),
       'plates scale to 0…100')


# ---- 直方图 / 统计 -----------------------------------------------------------

def check_histogram():
    global _where
    _where = 'histogram'
    vals = [0.0, 0.5, 0.5, 1.0]
    h = HS.histogram(vals, 0.0, 1.0, bins=4)
    ck(h == [1, 0, 2, 1], 'four bins over 0…1, endpoints included')
    ck(sum(h) == 4, 'nothing lost inside the window')

    # 越界样本丢掉，不 clamp 到末桶
    h2 = HS.histogram([-1.0, 0.5, 2.0], 0.0, 1.0, bins=4)
    ck(sum(h2) == 1, 'out-of-range samples are dropped, not clamped')

    # 空输入不能炸
    ck(HS.histogram([], 0.0, 1.0, bins=4) == [0, 0, 0, 0], 'empty is all zeros')

    # Lab a*：0 在中间
    h3 = HS.histogram([0.0], -128.0, 127.0, bins=256)
    mid = h3.index(max(h3))
    ck(127 <= mid <= 129, 'Lab a* zero lands in the middle bin')


def check_stats():
    global _where
    _where = 'stats'
    s = HS.stats([0.0, 1.0, 2.0, 3.0, 4.0], 0.0, 4.0)
    ck(near(s['mean'], 2.0), 'mean')
    ck(near(s['median'], 2.0), 'median')
    ck(near(s['p05'], 0.2, 1e-6), '5% percentile')
    ck(near(s['p95'], 3.8, 1e-6), '95% percentile')
    ck(near(s['out'], 0.0), 'nothing out of range')

    s2 = HS.stats([-5.0, 1.0, 9.0], 0.0, 4.0)
    ck(near(s2['out'], 2.0 / 3.0, 1e-6), 'out-of-range fraction')

    s3 = HS.stats([], 0.0, 1.0)
    ck(s3['n'] == 0 and s3['mean'] == 0.0, 'empty stats are safe')


def check_pick():
    global _where
    _where = 'pick'
    vals = [0.0, 0.1, 0.5, 0.9, 1.0]
    idx = HS.bin_indices(vals, 0.0, 1.0, 3, bins=4)   # 0.75…1.0
    ck(list(idx) == [3, 4], 'last bin includes the right endpoint')

    idx2 = HS.bin_indices(vals, 0.0, 1.0, 0, bins=4)  # 0.0…0.25
    ck(list(idx2) == [0, 1], 'first bin excludes the right edge')

    # 三个像素：红 / 绿 / 蓝
    rgb = [255, 0, 0, 0, 255, 0, 0, 0, 255]
    ck(HS.mean_rgb(rgb, [0]) == (255, 0, 0), 'picks the red pixel')
    ck(HS.mean_rgb(rgb, [0, 1]) == (128, 128, 0), 'averages two pixels')
    ck(HS.mean_rgb(rgb, []) is None, 'empty pick is None, not black')


# ---- HSI / HSY ---------------------------------------------------------------

def check_polar_from_rgb():
    global _where
    _where = 'polar-from-rgb'
    rgb = [255, 0, 0, 128, 128, 128, 255, 255, 255]
    hsi = HS.comps_from_rgb('hsi', rgb, 3, 1)
    ck(near(hsi['h'][0], 0.0, 1e-3), 'HSI hue of red is 0')
    ck(near(hsi['s'][0], 100.0, 1e-3), 'HSI saturation of red is 100')
    ck(near(hsi['i'][0], 100.0 / 3.0, 1e-2), 'HSI intensity of red is 33.3')
    ck(near(hsi['s'][1], 0.0, 1e-3), 'HSI saturation of grey is 0')
    ck(near(hsi['i'][2], 100.0, 1e-3), 'HSI intensity of white is 100')

    hsy = HS.comps_from_rgb('hsy', rgb, 3, 1)
    ck(near(hsy['y'][0], 30.0, 1e-3), 'HSY luma of red is 30 (Rec.601)')
    ck(near(hsy['y'][1], 50.2, 1e-2), 'HSY luma of mid grey is 50.2')
    ck(near(hsy['y'][2], 100.0, 1e-3), 'HSY luma of white is 100')

    # 绿和蓝的色相：六扇区应该给 120 / 240
    gb = HS.comps_from_rgb('hsy', [0, 255, 0, 0, 0, 255], 2, 1)
    ck(near(gb['h'][0], 120.0, 1e-3), 'six-sector hue of green is 120')
    ck(near(gb['h'][1], 240.0, 1e-3), 'six-sector hue of blue is 240')


def check_hue_ramp():
    global _where
    _where = 'hue-ramp'
    ck(HS.hue_rgb(0.0) == (1.0, 0.0, 0.0), 'hue 0 is red')
    ck(HS.hue_rgb(1.0 / 3.0)[1] == 1.0, 'hue 1/3 is green')
    ck(HS.hue_rgb(2.0 / 3.0)[2] == 1.0, 'hue 2/3 is blue')
    ck(HS.hue_rgb(1.0) == HS.hue_rgb(0.0), 'hue wraps at 1.0')


# ---- 两条路一致 --------------------------------------------------------------

def check_parity():
    global _where
    _where = 'parity'
    if not HS.have_numpy():
        print('· 没有 numpy，跳过两路对拍')
        return

    data = f4(54.29, 80.81, 69.90, 1.0, 53.59, 0.0, 0.0, 1.0)
    fast = HS.parse_babl('lab', data, 2, 1)

    rgb = [255, 0, 0, 128, 128, 128, 255, 255, 255]
    hsi_fast = HS.comps_from_rgb('hsi', rgb, 3, 1)
    hsy_fast = HS.comps_from_rgb('hsy', rgb, 3, 1)
    h_fast = HS.histogram([0.1, 0.5, 0.5, 0.9], 0.0, 1.0, bins=8)
    s_fast = HS.stats([0.1, 0.5, 0.5, 0.9], 0.0, 1.0)

    HS._np = None
    try:
        slow = HS.parse_babl('lab', data, 2, 1)
        hsi_slow = HS.comps_from_rgb('hsi', rgb, 3, 1)
        hsy_slow = HS.comps_from_rgb('hsy', rgb, 3, 1)
        h_slow = HS.histogram([0.1, 0.5, 0.5, 0.9], 0.0, 1.0, bins=8)
        s_slow = HS.stats([0.1, 0.5, 0.5, 0.9], 0.0, 1.0)
    finally:
        import numpy
        HS._np = numpy

    for k in ('l', 'a', 'b'):
        for i in range(2):
            ck(near(fast[k][i], slow[k][i], 1e-4),
               'parse_babl %s[%d] agrees across paths' % (k, i))
    for k in ('h', 's', 'i'):
        for i in range(3):
            ck(near(hsi_fast[k][i], hsi_slow[k][i], 1e-3),
               'HSI %s[%d] agrees across paths' % (k, i))
    for k in ('h', 's', 'y'):
        for i in range(3):
            ck(near(hsy_fast[k][i], hsy_slow[k][i], 1e-3),
               'HSY %s[%d] agrees across paths' % (k, i))
    ck(h_fast == h_slow, 'histogram agrees across paths')
    for k in ('mean', 'median', 'std', 'p05', 'p95', 'out'):
        ck(near(s_fast[k], s_slow[k], 1e-4),
           'stats %s agrees across paths' % k)


def check_circular():
    global _where
    _where = 'circular'
    # 350° 和 10° 在环上相邻，线性平均会给出 180°（正好反色）。
    s = HS.stats([350.0, 10.0], 0.0, 360.0, circular=True)
    ck(abs(s['mean']) < 1e-3 or abs(s['mean'] - 360.0) < 1e-3,
       'circular mean of 350 and 10 is 0, not 180')
    ck(s['median'] is None and s['p05'] is None and s['p95'] is None,
       'circular stats leave median and percentiles undefined')
    ck(s['std'] < 20.0, 'two nearby hues have a small circular spread')
    ck(s.get('circular') is True, 'circular flag is set')

    # 同两个值走线性：必须是 180，证明开关真的改了算法
    lin = HS.stats([350.0, 10.0], 0.0, 360.0)
    ck(abs(lin['mean'] - 180.0) < 1e-6, 'linear mean is still 180')
    ck(lin['median'] is not None, 'linear stats keep the median')

    # 正对面两个色相：合向量长度为 0，标准差不能变成 nan 或负数
    opp = HS.stats([0.0, 180.0], 0.0, 360.0, circular=True)
    ck(opp['std'] >= 0.0 and opp['std'] == opp['std'],
       'opposite hues do not produce nan')

    # 全部同一个色相：离散度 0，均值就是它
    same = HS.stats([90.0, 90.0, 90.0], 0.0, 360.0, circular=True)
    ck(abs(same['mean'] - 90.0) < 1e-3, 'identical hues average to themselves')
    ck(same['std'] < 1e-3, 'identical hues have zero spread')

    # 合向量长度要一并返回，面板靠它决定「均值该不该显示」。
    ck(abs(same['r'] - 1.0) < 1e-6, 'identical hues give r = 1')
    ck(opp['r'] < 1e-6, 'opposite hues give r = 0')
    ck(lin.get('r') is None, 'linear stats carry no r')

    # 摊满整圈：合向量长度接近 0，均值方向是残差、不是主色。
    # 这是真实照片上踩到的——橙色为主掺一点蓝，报出了 324° 品红。
    ring = [float(d) for d in range(0, 360, 10)]
    spread = HS.stats(ring, 0.0, 360.0, circular=True)
    ck(spread['r'] < 0.05, 'a full ring has r near zero')

    # 两峰各占三成、中间零星：r 低于面板阈值，均值应被抑制
    multi = ([20.0] * 30) + ([220.0] * 30) + ([60.0, 140.0, 300.0])
    mm = HS.stats(multi, 0.0, 360.0, circular=True)
    ck(mm['r'] < 0.35, 'two dominant peaks leave r below the mean cutoff')


# ---- 入口 -------------------------------------------------------------------

def main(argv):
    if '--pure' in argv:
        HS._np = None
        print('· 强制纯 Python 路径（无 numpy）')
    else:
        print('· numpy: %s' % ('yes' if HS.have_numpy() else 'no'))

    for fn in (check_table, check_rgb, check_lab, check_polar_scale, check_xyz,
               check_cmyk, check_histogram, check_stats, check_circular,
               check_pick, check_polar_from_rgb, check_hue_ramp, check_parity):
        fn()

    print('OK  %d assertions' % _ok)
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
