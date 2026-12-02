#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""超级色板的配色回归 —— 不需要 GIMP、不需要 GTK。

    python tools/check_super_palette.py

验的是「同一色系」这件事到底有没有做到：色相有没有跑、明度有没有真的一路
变暗、彩度是不是跟着基色走、生成的色有没有掉出色域。这些都不是视觉能可靠
判断的（尤其暗端两格差 1 个色相时肉眼看不出来），必须用数说。
"""

import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, 'plugin', '_shared'))

import palette_math as PM                                # noqa: E402

_ok = 0
_where = ''


def ck(cond, msg):
    global _ok
    if not cond:
        raise AssertionError('%s: %s' % (_where, msg))
    _ok += 1


def near(a, b, tol=1e-4):
    return abs(a - b) <= tol


def hue_diff(a, b):
    """两个色相角之间的最短距离（0..180）。"""
    d = abs((a - b) % 360.0)
    return min(d, 360.0 - d)


def case(name):
    global _where
    _where = name


# ---- 色值工具 ---------------------------------------------------------------

def check_hex():
    case('hex')
    ck(PM.hex_of((62, 107, 138)) == '#3E6B8A', 'hex 应大写补零')
    ck(PM.hex_of((0, 0, 0)) == '#000000', '纯黑')
    ck(PM.hex_of((255, 255, 255)) == '#FFFFFF', '纯白')
    ck(PM.parse_hex('#3E6B8A') == (62, 107, 138), 'parse 带 #')
    ck(PM.parse_hex('3e6b8a') == (62, 107, 138), 'parse 不带 #，小写')
    ck(PM.parse_hex('#3E6B8AFF') == (62, 107, 138), '八位忽略 alpha')
    ck(PM.parse_hex('#XYZ') is None, '非法输入返回 None')
    ck(PM.parse_hex('') is None, '空串返回 None')
    ck(PM.parse_hex(None) is None, 'None 返回 None')

    for rgb in ((0, 0, 0), (255, 255, 255), (12, 200, 7), (62, 107, 138)):
        ck(PM.parse_hex(PM.hex_of(rgb)) == rgb, 'hex 往返 %s' % (rgb,))


def check_clamp():
    case('clamp8')
    ck(PM.clamp8(-3) == 0, '负数夹到 0')
    ck(PM.clamp8(300) == 255, '超界夹到 255')
    ck(PM.clamp8(127.5) == 128, '四舍五入')
    ck(PM.rgb8((0.0, 0.5, 1.0)) == (0, 128, 255), 'rgb8 换算')
    ck(PM.to_rgb01((255, 0, 51)) == (1.0, 0.0, 0.2), 'to_rgb01')


# ---- Lab / LCh --------------------------------------------------------------

def check_lch():
    case('lch')
    l, c, h = PM.lch_of((255, 0, 0))
    ck(near(l, 53.24, 0.05), '纯红 L* = 53.24，实得 %.2f' % l)
    ck(near(c, 104.55, 0.1), '纯红 C* = 104.55，实得 %.2f' % c)
    ck(near(h, 40.0, 0.1), '纯红 h = 40°，实得 %.2f' % h)

    l, c, h = PM.lch_of((255, 255, 255))
    ck(near(l, 100.0, 0.05), '白 L* = 100')
    ck(c < 0.02, '白的 C* 应为 0')

    l, c, h = PM.lch_of((0, 0, 0))
    ck(l < 0.05, '黑 L* = 0')

    # LCh → RGB 往返：中低彩度的色应该能原样回来
    for rgb in ((62, 107, 138), (194, 65, 12), (124, 58, 237), (90, 120, 40)):
        L, C, H = PM.lch_of(rgb)
        back = PM.lch_to_rgb8(L, C, H)
        for i in range(3):
            ck(abs(back[i] - rgb[i]) <= 1,
               'LCh 往返 %s 第 %d 通道差 %d' % (rgb, i, abs(back[i] - rgb[i])))


def check_gamut():
    case('gamut')
    # 最大彩度点必须真的在色域内；再加一点就该出界
    for light, hue in ((50.0, 40.0), (50.0, 254.5), (70.0, 120.0),
                       (30.0, 300.0), (85.0, 90.0)):
        c = PM.max_chroma(light, hue)
        ck(c > 0.0, 'L%.0f h%.0f 的最大彩度应为正' % (light, hue))
        ck(PM.in_gamut(light, c, hue),
           '最大彩度点应在色域内 L%.0f h%.0f C%.2f' % (light, hue, c))
        ck(not PM.in_gamut(light, c + 1.5, hue),
           'C+1.5 应出界 L%.0f h%.0f C%.2f' % (light, hue, c))

    # 明度两端的彩度上限必须收窄，否则阶梯两端会裁成死白死黑
    ck(PM.max_chroma(95.0, 40.0) < PM.max_chroma(50.0, 40.0),
       '亮端最大彩度应小于中间')
    ck(PM.max_chroma(15.0, 40.0) < PM.max_chroma(50.0, 40.0),
       '暗端最大彩度应小于中间')

    # L=0 / 100 是奇点，不能崩：彩度只能是 0
    ck(PM.max_chroma(0.0, 40.0) < 0.5, 'L*0 最大彩度应接近 0')
    ck(PM.max_chroma(100.0, 40.0) < 0.5, 'L*100 最大彩度应接近 0')


def check_relative():
    case('relative chroma')
    low = PM.parse_hex('#3E6B8A')        # 低饱和
    high = PM.parse_hex('#C2410C')       # 高饱和
    rl, rh = PM.relative_chroma(low), PM.relative_chroma(high)
    ck(rl < rh, '低饱和基色的相对彩度应小于高饱和（%.2f vs %.2f）' % (rl, rh))
    ck(0.0 <= rl <= 1.0 and 0.0 <= rh <= 1.0, '相对彩度应在 0..1')

    # 灰色基色：相对彩度接近 0，靠 floor 兜到 0.25，不然整排没有色相
    ck(near(PM.relative_chroma((128, 128, 128)), 0.25, 1e-9),
       '中灰基色应落到 floor=0.25')
    ck(PM.relative_chroma((0, 0, 0)) >= 0.25, '纯黑也应有下限')
    ck(PM.relative_chroma((255, 255, 255)) >= 0.25, '纯白也应有下限')

    # 低饱和基色生成的色板，彩度不该比基色艳太多
    pal = PM.build(low, 16, 'mono')
    top = max(item['lch'][1] for item in pal)
    base_c = PM.lch_of(low)[1]
    ck(top < base_c * 1.45,
       '低饱和基色的色板最艳一格不该超过基色 1.45 倍（%.1f vs %.1f）'
       % (top, base_c))

    # 关键不变量：中间一格的「相对彩度」必须等于基色的相对彩度 × SAT_MAX。
    # 只比绝对值抓不住 bug —— 把 rel 写死成 1.0 时，低饱和基色的最艳格
    # 只是「比基色艳一点」，绝对值比不出来；相对彩度一比就露。
    for rgb in (low, high):
        item = PM.build(rgb, 16, 'mono')[3]
        _l, c, h = item['lch']
        got = c / PM.max_chroma(_l, h)
        want = PM.relative_chroma(rgb) * PM.SAT_MAX
        ck(abs(got - want) < 0.06,
           '相对彩度应跟随基色：%s 实得 %.2f 期望 %.2f' % (rgb, got, want))


# ---- 布局 -------------------------------------------------------------------

def check_layout():
    case('layout')
    for n in (4, 8, 16, 24, 32, 48):
        cols, rows = PM.geometry(n)
        ck(cols * rows >= n, 'n=%d 行×列应容得下' % n)
        ck(cols * rows - n < cols, 'n=%d 空位应小于一行' % n)
        ck(cols == 8 or n < 8, 'n=%d 列数应为 8' % n)

    pal = PM.build((62, 107, 138), 16, 'mono')
    ck(len(pal) == 16, '应生成 16 格，实得 %d' % len(pal))
    ck(len({item['hex'] for item in pal}) == 16, '16 格不应重色')
    ck([item['row'] for item in pal] == [0] * 8 + [1] * 8, '行主序排列')
    ck([item['col'] for item in pal] == list(range(8)) * 2, '列号 0..7')

    # 每行的明度必须单调下降（左亮右暗）
    for row in (0, 1):
        ls = [item['lab'][0] for item in pal if item['row'] == row]
        for i in range(1, len(ls)):
            ck(ls[i] < ls[i - 1] - 3.0,
               '第 %d 行第 %d 格应更暗（%.1f → %.1f）' % (row, i, ls[i - 1], ls[i]))

    # 亮端 / 暗端要落在设计的区间里
    ck(88.0 <= pal[0]['lab'][0] <= 96.0, '最亮一格 L* 应 ~94')
    ck(20.0 <= pal[7]['lab'][0] <= 28.0, '最暗一格 L* 应 ~24')


def check_colour_family():
    case('family')
    base = PM.parse_hex('#3E6B8A')
    _l, _c, base_h = PM.lch_of(base)

    # 单色：色相不许跑（彩度太低的格子色相没意义，跳过）
    for item in PM.build(base, 16, 'mono'):
        if item['lch'][1] > 12.0:
            ck(hue_diff(item['lch'][2], base_h) < 3.0,
               '单色模式色相跑偏 %.1f°（%s）'
               % (hue_diff(item['lch'][2], base_h), item['hex']))

    # 单色的两行只有浓淡之差，色相同一
    mono = PM.build(base, 16, 'mono')
    for a, b in zip(mono[:8], mono[8:]):
        ck(hue_diff(a['lch'][2], b['lch'][2]) < 3.0 or
           a['lch'][1] < 12.0 or b['lch'][1] < 12.0,
           '单色两行应同色相 %s / %s' % (a['hex'], b['hex']))
    ck(max(i['lch'][1] for i in mono[:8]) >
       max(i['lch'][1] for i in mono[8:]),
       '第一行应比第二行浓')

    # 类似色：三行色相有序展开
    ana = PM.build(base, 24, 'analogous')
    hs = [ana[r * 8 + 3]['lch'][2] for r in range(3)]
    ck(hue_diff(hs[1], base_h) < 1.0, '类似色中间一行应就是基色相')
    ck(6.0 < hue_diff(hs[0], hs[1]) < 26.0, '类似色行距应温和')
    ck(6.0 < hue_diff(hs[2], hs[1]) < 26.0, '类似色行距应温和')

    # 两行时步长必须够大：±8° 在蓝紫上肉眼分不出，等于白给一行
    ana2 = PM.build(base, 16, 'analogous')
    d2 = hue_diff(ana2[3]['lch'][2], ana2[11]['lch'][2])
    ck(d2 > 20.0, '类似色两行应看得出差别（>20°，实得 %.1f°）' % d2)

    # 互补：第二行是基色 +180°
    comp = PM.build(base, 16, 'complement')
    h2 = comp[8 + 3]['lch'][2]
    ck(near(hue_diff(h2, base_h), 180.0, 3.0),
       '互补色第二行应差 180°（实得 %.1f°）' % hue_diff(h2, base_h))

    # 三角：三行各差 120°
    tri = PM.build(base, 24, 'triad')
    hs = [tri[r * 8 + 3]['lch'][2] for r in range(3)]
    ck(near(hue_diff(hs[1], hs[0]), 120.0, 3.0), '三角第二行差 120°')
    ck(near(hue_diff(hs[2], hs[0]), 120.0, 3.0), '三角第三行差 120°')

    # 每种模式都必须只返回合法 8 位色
    for mode in PM.MODES:
        for item in PM.build(base, 32, mode):
            ck(all(0 <= v <= 255 for v in item['rgb']), '%s 色值超界' % mode)
            ck(len(item['hex']) == 7 and item['hex'][0] == '#', 'hex 格式')


def check_edges():
    case('edges')
    for rgb in ((0, 0, 0), (255, 255, 255), (128, 128, 128),
                (255, 0, 0), (0, 0, 255), (1, 254, 3)):
        for mode in PM.MODES:
            pal = PM.build(rgb, 16, mode)
            ck(len(pal) == 16, '边界色 %s 也应出 16 格' % (rgb,))
            for item in pal:
                ck(all(0 <= v <= 255 for v in item['rgb']),
                   '边界色 %s 生成越界' % (rgb,))

    # 确定性：同样的输入必须给出同样的色板（否则每次点菜单颜色都在跳）
    a = [i['hex'] for i in PM.build((62, 107, 138), 16, 'mono')]
    b = [i['hex'] for i in PM.build((62, 107, 138), 16, 'mono')]
    ck(a == b, '配色应确定性')

    # 非法模式退回单色，不抛异常
    pal = PM.build((62, 107, 138), 16, 'nonsense')
    ck(len(pal) == 16, '未知模式应退回单色')

    # count 越界要夹住
    ck(len(PM.build((62, 107, 138), 1, 'mono')) >= 2, 'count 下限 2')
    ck(len(PM.build((62, 107, 138), 999, 'mono')) <= 48, 'count 上限 48')


def check_helpers():
    case('helpers')
    # 必须是 #hex 而不是 rgb()：Gegl 的 rgb() 走线性空间，颜色会整档变亮
    s = PM.gimp_colour((62, 107, 138))
    ck(s == '#3E6B8A', 'gimp_colour 应输出 #hex，实得 %r' % s)
    ck(PM.parse_hex(s) == (62, 107, 138), 'gimp_colour 往返')
    ck(not s.startswith('rgb('), 'gimp_colour 不能用 rgb() 形式')

    item = PM.build((62, 107, 138), 16, 'mono')[5]
    text = PM.summary(item)
    ck(item['hex'] in text, 'summary 应含色值')
    ck('L*' in text and 'C*' in text, 'summary 应含 Lab 信息')
    ck(item['name'] and item['name'] in text, 'summary 应含色名')

    # 色名不该是空串或问号
    for it in PM.build((62, 107, 138), 16, 'mono'):
        ck(it['name'] and it['name'] != '?', '色名缺失')

    # colour_name 要能独立调用（面板顶部基色那一行用它）
    ck(PM.colour_name((62, 107, 138)) == PM.build((62, 107, 138), 8)[0]['name'] or
       PM.colour_name((62, 107, 138)) in
       [i['name'] for i in PM.build((62, 107, 138), 16)],
       'colour_name 应给出同一套色名')
    ck(isinstance(PM.colour_name((255, 0, 0)), str), 'colour_name 返回字符串')


def check_modes_declared():
    case('modes')
    ck(PM.MODES == ('mono', 'analogous', 'complement', 'triad'), '模式清单')
    for key in PM.MODES:
        ck(key in PM.MODE_LABELS and PM.MODE_LABELS[key], '模式 %s 缺标签' % key)
    ck(PM.row_hues(30.0, 'mono', 4) == [30.0] * 4, '单色四行同色相')
    ck(len(PM.row_sats('mono', 4)) == 4, '浓淡表长度')
    ck(PM.row_sats('mono', 4)[0] == 1.0, '第一行最浓')
    ck(PM.row_sats('mono', 4)[-1] < 0.6, '最后一行最淡')
    ck(PM.row_sats('triad', 3) == [1.0, 1.0, 1.0], '三角模式彩度统一')
    ck(len(PM.lightness_ramp(8)) == 8, '明度阶梯长度')
    ck(PM.lightness_ramp(8)[0] > PM.lightness_ramp(8)[-1], '明度阶梯递减')


# ---- 入口 -------------------------------------------------------------------

def main(argv):
    for fn in (check_hex, check_clamp, check_lch, check_gamut,
               check_relative, check_layout, check_colour_family,
               check_edges, check_helpers, check_modes_declared):
        fn()
    print('OK  %d assertions' % _ok)
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
