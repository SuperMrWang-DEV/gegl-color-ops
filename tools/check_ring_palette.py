#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""环形色板的配色回归 —— 不需要 GIMP、不需要 GTK。

    python tools/check_ring_palette.py           # 用 numpy 加速的路径
    python tools/check_ring_palette.py --pure    # 强制纯 Python

验的是「环」这件事到底有没有做到：

  · 极坐标是不是真的互逆（点画在哪、点回去是不是同一个角度与彩度）；
  · 旋转是不是真的把所有色相一起推过去（差一个不齐就是拖动时点会散开）；
  · 五种色系是不是各自守住了自己的明度 / 彩度 / 色相范围
    （马卡龙淡淡的一圈、莫兰迪全灰、单色一条线、三角差 120°）；
  · 同一色相的多个点是不是被排版到不同的位置上（不然叠成一团，点不到）。

这些都不是肉眼能可靠判断的 —— 旋转差 3° 看不出来，彩度差 8 也看不出来。
"""

import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, 'plugin', '_shared'))

import ring_math as RM                                   # noqa: E402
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
    d = abs((a - b) % 360.0)
    return min(d, 360.0 - d)


def case(name):
    global _where
    _where = name


BASE = PM.parse_hex('#3E6B8A')          # 雾蓝，a* 为负、h≈255°
GEO = RM.geometry(400)


# ---- 极坐标 ----------------------------------------------------------------

def check_geometry():
    case('geometry')
    g = RM.geometry(400, inner=0.5, pad=20)
    ck(near(g['cx'], 200) and near(g['cy'], 200), '中心应在画布中心')
    ck(near(g['r_out'], 180), 'r_out = 半宽 - pad')
    ck(near(g['r_in'], 90), 'r_in = r_out × inner')
    ck(g['r_in'] < g['r_out'], '内孔必须小于外径')

    ck(near(RM.radius_at(GEO, 0.0), GEO['r_in']), '彩度 0 落在内孔边缘')
    ck(near(RM.radius_at(GEO, 1.0), GEO['r_out']), '彩度 1 落在外缘')
    # 伽马压缩（1.6 > 1）：低彩度只占内圈窄边，半彩度落在环带 1/3 处，
    # 于是环面上大部分面积是「看得出来是颜色」的
    mid = (RM.radius_at(GEO, 0.5) - GEO['r_in']) / (GEO['r_out'] - GEO['r_in'])
    ck(0.25 < mid < 0.45, '半彩度应压在内侧（实得 %.2f）' % mid)
    q = (RM.radius_at(GEO, 0.8) - GEO['r_in']) / (GEO['r_out'] - GEO['r_in'])
    ck(q > 0.62, '八成彩度应已到环带外侧（实得 %.2f）' % q)

    vals = [RM.radius_at(GEO, f) for f in (0.0, 0.2, 0.4, 0.6, 0.8, 1.0)]
    ck(all(b > a for a, b in zip(vals, vals[1:])), '半径必须随彩度严格递增')


def check_inverse():
    case('inverse')
    # screen_of ↔ polar_of 必须互逆，否则点画在 A 处、点回去却是 B
    for ang in (0.0, 37.0, 90.0, 180.0, 271.5, 359.0):
        for frac in (0.0, 0.15, 0.5, 0.82, 1.0):
            x, y = RM.screen_of(ang, frac, GEO)
            a2, f2 = RM.polar_of(x, y, GEO)
            ck(hue_diff(ang, a2) < 0.02,
               '角度往返 %.1f → %.1f' % (ang, a2))
            ck(near(frac, f2, 2e-3), '彩度往返 %.3f → %.3f' % (frac, f2))

    # 屏幕 y 向下：数学角 90° 应该在上方（y 更小）
    x, y = RM.screen_of(90.0, 0.5, GEO)
    ck(near(x, GEO['cx'], 1e-6) and y < GEO['cy'], '90° 应在正上方')

    x, y = RM.screen_of(0.0, 1.0, GEO)
    ck(x > GEO['cx'] and near(y, GEO['cy'], 1e-6), '0° 应在正右方')


def check_on_ring():
    case('on_ring')
    x, y = RM.screen_of(210.0, 0.5, GEO)
    ck(RM.on_ring(x, y, GEO), '环带中间应命中')
    ck(not RM.on_ring(GEO['cx'], GEO['cy'], GEO), '圆心不该命中（那是内孔）')
    ck(RM.on_ring(GEO['cx'], GEO['cy'], GEO, tol=GEO['r_in'] + 2),
       '容差放宽到内孔半径时圆心应命中')
    x, y = RM.screen_of(0.0, 1.0, GEO)
    ck(RM.on_ring(x + 4, y, GEO), '外缘外 4px 应在容差内')
    ck(not RM.on_ring(x + 40, y, GEO), '外缘外 40px 不该命中')


# ---- 环上取色 ---------------------------------------------------------------

def check_ring_colour():
    case('ring_colour')
    # 角度就是色相：把颜色转回 LCh，色相要对上
    for ang in (0.0, 45.0, 120.0, 200.0, 300.0, 359.0):
        rgb = RM.ring_colour(ang, 1.0, 62.0)
        lch = PM.lch_of(rgb)
        ck(hue_diff(ang, lch[2]) < 3.0,
           '环上 %.0f° 的色相应是 %.0f°（实得 %.1f°）' % (ang, ang, lch[2]))

    # 半径就是彩度：0 处必须接近中性
    grey = RM.ring_colour(120.0, 0.0, 62.0)
    glch = PM.lch_of(grey)
    ck(glch[1] < 1.5, '内缘应是中性灰（C*=%.2f）' % glch[1])
    ck(abs(glch[0] - 62.0) < 1.5, '内缘明度应等于环明度')

    # 外缘彩度必须明显大于内缘
    hot = PM.lch_of(RM.ring_colour(120.0, 1.0, 62.0))
    ck(hot[1] > 20.0, '外缘彩度应饱和（实得 %.1f）' % hot[1])

    # 外缘不能撞出色域：转回 Lab 的彩度要贴近目标
    for ang in range(0, 360, 30):
        rgb = RM.ring_colour(float(ang), 1.0, 62.0)
        lch = PM.lch_of(rgb)
        target = PM.max_chroma(62.0, float(ang)) * RM.SAT_MAX
        ck(abs(lch[1] - target) < 2.0,
           '外缘 %.0f° 应贴着色域边界（%.1f vs %.1f）'
           % (ang, lch[1], target))

    # 明度可调
    dark = PM.lch_of(RM.ring_colour(250.0, 0.8, 35.0))
    light = PM.lch_of(RM.ring_colour(250.0, 0.8, 85.0))
    ck(dark[0] < 40 and light[0] > 80, '环明度应跟随参数')


def check_base_from_ring():
    case('base_from_ring')
    rgb = RM.base_from_ring(120.0, 0.85, 62.0)
    ck(tuple(rgb) == tuple(RM.ring_colour(120.0, 0.85, 62.0)),
       'base_from_ring 就是环上取色')
    # 点到最内圈时别取到近乎中性灰 —— 那是中心基色块的地盘
    inner = RM.base_from_ring(120.0, 0.02, 62.0)
    ck(tuple(inner) == tuple(RM.ring_colour(120.0, 0.10, 62.0)),
       '彩度过低时应抬到 0.10，避免取到灰')


# ---- 色系 -------------------------------------------------------------------

def check_macaron():
    case('macaron')
    fam = RM.build(BASE, 'macaron', 12)
    ck(len(fam) == 12, '应有 12 个颜色')
    for it in fam:
        ck(70.0 <= it['light'] <= 88.0, '马卡龙明度应在 70..88（%.1f）' % it['light'])
        ck(it['chroma'] < 50.0, '马卡龙彩度应偏低（C*=%.1f）' % it['chroma'])
    # 色相绕满一圈且均匀
    gaps = [hue_diff(fam[i]['hue'], fam[(i + 1) % 12]['hue']) for i in range(12)]
    ck(max(gaps) - min(gaps) < 1.0, '马卡龙色相应均匀绕圈')
    ck(abs(gaps[0] - 30.0) < 0.6, '12 色时相邻应差 30°')
    # 明度有起伏（不然一圈一个模样，像工厂色卡）
    lights = [it['light'] for it in fam]
    ck(max(lights) - min(lights) > 8.0, '马卡龙明度应绕圈起伏')


def check_morandi():
    case('morandi')
    fam = RM.build(BASE, 'morandi', 12)
    for it in fam:
        ck(46.0 <= it['light'] <= 72.0, '莫兰迪明度应居中（%.1f）' % it['light'])
        ck(it['chroma'] < 22.0, '莫兰迪彩度应极低（C*=%.1f）' % it['chroma'])
    # 比马卡龙暗、比马卡龙不艳
    mac = RM.build(BASE, 'macaron', 12)
    ck(sum(i['light'] for i in fam) / 12 <
       sum(i['light'] for i in mac) / 12, '莫兰迪应比马卡龙暗')
    ck(sum(i['chroma'] for i in fam) / 12 <
       sum(i['chroma'] for i in mac) / 12, '莫兰迪应比马卡龙灰')


def check_mono():
    case('mono')
    fam = RM.build(BASE, 'mono', 12)
    h0 = fam[0]['hue']
    for it in fam:
        ck(hue_diff(it['hue'], h0) < 0.01, '单色模式的色相必须完全一致')
    lights = [it['light'] for it in fam]
    ck(all(a > b for a, b in zip(lights, lights[1:])), '单色应按明度严格递减')
    ck(lights[0] > 88 and lights[-1] < 32, '单色应覆盖很宽的明度')
    # 同一色相：屏幕位置必须被排版开，否则 12 个点叠成一根棒
    pts = [RM.screen_of(it['draw_hue'], it['draw_radius'], GEO) for it in fam]
    for i in range(len(pts) - 1):
        d = math.hypot(pts[i][0] - pts[i + 1][0], pts[i][1] - pts[i + 1][1])
        ck(d > 9.0, '单色相邻点应分开（第 %d 个只差 %.1fpx）' % (i, d))


def check_analogous():
    case('analogous')
    fam = RM.build(BASE, 'analogous', 12)
    hues = sorted(it['hue'] for it in fam)
    span = hues[-1] - hues[0]
    ck(abs(span - 46.0) < 0.8, '类似色应展开 46°（实得 %.1f）' % span)
    # 每个点都该在这一段里
    for it in fam:
        ck(hue_diff(it['hue'], fam[0]['hue']) <= 47.0, '点跑出类似色区间了')


def check_triad():
    case('triad')
    fam = RM.build(BASE, 'triad', 12)
    groups = {}
    for it in fam:
        key = round(it['hue']) % 360
        groups.setdefault(key, []).append(it)
    ck(len(groups) == 3, '三角色应有 3 个色相（实得 %d）' % len(groups))
    keys = sorted(groups)
    for i in range(3):
        d = hue_diff(keys[i], keys[(i + 1) % 3])
        ck(abs(d - 120.0) < 1.2, '三色相应两两差 120°（实得 %.1f）' % d)
    for key, g in groups.items():
        ck(len(g) == 4, '每组应有 4 个颜色（实得 %d）' % len(g))


# ---- 旋转 -------------------------------------------------------------------

def check_rotation():
    case('rotation')
    fam0 = RM.build(BASE, 'macaron', 12, rot=0.0)
    fam40 = RM.build(BASE, 'macaron', 12, rot=40.0)
    for a, b in zip(fam0, fam40):
        ck(abs(((b['hue'] - a['hue']) % 360.0) - 40.0) < 1e-6,
           '旋转 40° 后每个色相都该 +40')

    fam360 = RM.build(BASE, 'macaron', 12, rot=360.0)
    for a, b in zip(fam0, fam360):
        ck(hue_diff(a['hue'], b['hue']) < 1e-6, '旋转 360° 应回到原位')
        ck(a['hex'] == b['hex'], '旋转 360° 后颜色应完全相同')

    fam_neg = RM.build(BASE, 'macaron', 12, rot=-30.0)
    for a, b in zip(fam0, fam_neg):
        ck(abs(((b['hue'] - a['hue']) % 360.0) - 330.0) < 1e-6,
           '负旋转应按环形处理')

    # 旋转不改变明度分布 —— 转的是色相，不是明暗
    l0 = sorted(i['light'] for i in fam0)
    l1 = sorted(i['light'] for i in fam40)
    ck(all(abs(a - b) < 0.01 for a, b in zip(l0, l1)), '旋转不该动明度')


def check_chroma_scale():
    case('chroma')
    fam1 = RM.build(BASE, 'macaron', 12, chroma=1.0)
    fam0 = RM.build(BASE, 'macaron', 12, chroma=0.5)
    for a, b in zip(fam1, fam0):
        ck(b['chroma'] < a['chroma'], '彩度系数 0.5 应更灰')
        ck(b['chroma'] > a['chroma'] * 0.30, '别把颜色压成灰')
    # 半径（相对彩度）应跟着缩
    ck(fam0[3]['radius'] < fam1[3]['radius'], '更灰的点应更靠内')


def check_light_shift():
    case('light_shift')
    fam0 = RM.build(BASE, 'macaron', 12)
    fam12 = RM.build(BASE, 'macaron', 12, light_shift=12.0)
    for a, b in zip(fam0, fam12):
        ck(b['light'] > a['light'] + 6.0, '明度偏移应把整组提亮')
        ck(hue_diff(a['hue'], b['hue']) < 1e-6, '提亮不该动色相')


# ---- 排版与边界 -------------------------------------------------------------

def check_spread_layout():
    case('spread')
    # 马卡龙的色相各不相同 → 保持原位，别被排版逻辑推走
    fam = RM.build(BASE, 'macaron', 12)
    for it in fam:
        ck(near(it['draw_hue'], it['hue'], 1e-6), '不同色相的点不该被扇开')
        ck(near(it['draw_radius'], it['radius'], 1e-6), '不同色相的点半径不该改')

    # 单色全同色相 → 必须被推开
    mono = RM.build(BASE, 'mono', 12)
    ck(len({round(i['draw_hue'], 2) for i in mono}) == 12, '12 个点应有 12 个不同位置')
    radii = [i['draw_radius'] for i in mono]
    ck(all(a < b for a, b in zip(radii, radii[1:])), '排版后半径应严格递增')

    # 三角色每组内部推开，但组的中心角度不变
    tri = RM.build(BASE, 'triad', 12)
    groups = {}
    for it in tri:
        groups.setdefault(round(it['hue']) % 360, []).append(it)
    for key, g in groups.items():
        ck(len({round(i['draw_hue'], 2) for i in g}) == len(g), '组内位置应互不相同')
        mean = sum(i['draw_hue'] for i in g) / len(g)
        ck(hue_diff(mean, key) < 0.6, '组内扇开应对称（均值仍在该色相上）')


def check_points_in_band():
    case('band')
    for mode in RM.MODES:
        for n in (8, 12, 16, 24):
            fam = RM.build(BASE, mode, n)
            for it in fam:
                ck(0.0 <= it['draw_radius'] <= 1.0001,
                   '%s/%d 的点跑出环带（r=%.3f）' % (mode, n, it['draw_radius']))
                ck(0.0 <= it['draw_hue'] < 360.0,
                   '%s/%d 的角度越界（%.1f）' % (mode, n, it['draw_hue']))
                x, y = RM.screen_of(it['draw_hue'], it['draw_radius'], GEO)
                dist = math.hypot(x - GEO['cx'], y - GEO['cy'])
                ck(GEO['r_in'] - 1 <= dist <= GEO['r_out'] + 1,
                   '%s/%d 的点画到了环外' % (mode, n))


def check_hit():
    case('hit')
    fam = RM.build(BASE, 'macaron', 12)
    for it in fam:
        x, y = RM.screen_of(it['draw_hue'], it['draw_radius'], GEO)
        idx = RM.nearest_index(fam, x, y, GEO)
        ck(idx == it['index'], '点自己身上应命中自己（%d → %d）' % (it['index'], idx))
    # 点在远处不该乱命中
    ck(RM.nearest_index(fam, GEO['cx'], GEO['cy'], GEO) == -1, '圆心不该命中任何点')

    # 单色模式 12 个点都点得到（排版后不重叠）
    mono = RM.build(BASE, 'mono', 12)
    missed = 0
    for it in mono:
        x, y = RM.screen_of(it['draw_hue'], it['draw_radius'], GEO)
        if RM.nearest_index(mono, x, y, GEO) != it['index']:
            missed += 1
    ck(missed == 0, '单色模式有 %d 个点被邻居挡住' % missed)


# ---- 杂项 -------------------------------------------------------------------

def check_edges():
    case('edges')
    for bad in ('', 'nope', None):
        fam = RM.build(BASE, bad or 'macaron', 12)
        ck(len(fam) == 12, '未知模式应回退到马卡龙')
    ck(len(RM.build(BASE, 'macaron', 2)) == 2, '最少 2 色不该崩')
    ck(len(RM.build(BASE, 'macaron', 999)) == 48, '上限应截到 48')
    ck(len(RM.build((255, 255, 255), 'macaron', 12)) == 12, '纯白基色不该崩')
    ck(len(RM.build((0, 0, 0), 'morandi', 12)) == 12, '纯黑基色不该崩')

    for it in RM.build((255, 255, 255), 'macaron', 12):
        ck(0 <= it['rgb'][0] <= 255, '色值必须落在 0..255')
    ck(RM.default_light('macaron') > RM.default_light('morandi'),
       '马卡龙的默认环明度应更高')


def check_deterministic():
    case('deterministic')
    a = RM.build(BASE, 'macaron', 16, rot=17.0, chroma=1.1, light_shift=3.0)
    b = RM.build(BASE, 'macaron', 16, rot=17.0, chroma=1.1, light_shift=3.0)
    ck([i['hex'] for i in a] == [i['hex'] for i in b], '同样输入必须同样输出')
    ck([i['draw_hue'] for i in a] == [i['draw_hue'] for i in b], '排版也要确定')


def check_declared():
    case('declared')
    ck(len(RM.MODES) == 5, '应声明五种色系')
    for mode in RM.MODES:
        ck(mode in RM.MODE_LABELS, '%s 缺中文标签' % mode)
        ck(mode in RM.SPECS, '%s 缺形状定义' % mode)
    ck(RM.DEFAULT_COUNT in RM.COUNTS, '默认数量应在可选档位里')
    ck(len(RM.ring_bands(62.0, 12)) == 12, '环带采样数应等于步数')
    for a0, a1, cols in RM.ring_bands(62.0, 8):
        ck(a1 > a0, '环带角度应递增')
        ck(len(cols) == len(RM.RING_STOPS), '每段应给全部 stop')


def main(argv):
    if '--pure' in argv:
        os.environ['LB_NO_NUMPY'] = '1'
    for fn in (check_geometry, check_inverse, check_on_ring, check_ring_colour,
               check_base_from_ring, check_macaron, check_morandi, check_mono,
               check_analogous, check_triad, check_rotation,
               check_chroma_scale, check_light_shift, check_spread_layout,
               check_points_in_band, check_hit, check_edges,
               check_deterministic, check_declared):
        fn()
    print('OK  %d assertions' % _ok)
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
