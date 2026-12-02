#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""===========================================================================
 SuperMrWang · 超级色板的配色数学 / palette maths for the Super Palette
 ---------------------------------------------------------------------------
 purpose   给一个基色，生成一整套「同一色系」的颜色。纯计算，不碰 GIMP、
           不碰 GTK —— 这样配色规则可以单独跑、单独验，出问题不用开 GIMP。

 为什么在 Lab 里做
           RGB 里调明暗会跑色相（蓝加白变紫、红压暗变棕），画阴影时最明显。
           Lab 把「亮度 L*」「彩度 C*」「色相 h」拆成三个独立的量，沿 L* 走
           就是真正的同色系明暗阶梯，色相一个字都不动。

 为什么彩度要按色域封顶
           固定 C* 走一遍明度，亮端和暗端的颜色会撞出 sRGB 边界，被裁成
           死白 / 死黑，阶梯最后两格糊成一片。这里对每个 (L*, h) 二分求出
           色域内能取到的最大 C*，再乘一个比例 —— 亮端暗端自然收窄，中间
           最饱和，和眼睛对「同一个颜色的深浅」的预期一致。

 三种排布
           色板按网格摆：**列 = 明度阶梯**（左亮右暗），**行 = 变体**。
             mono        行只改彩度（浓 / 中 / 淡），色相不动 —— 最好用的一档
             analogous   行是相邻色相（±8°/±16°），一整套和谐色
             complement  行是基色与它的补色，对比强烈
             triad       行是 120° 三等分的三个色相
 ============================================================================"""

import math

import scope_math as SM

MODES = ('mono', 'analogous', 'complement', 'triad')
MODE_LABELS = {
    'mono': '单色（同色相 · 浓淡）',
    'analogous': '类似色（相邻色相）',
    'complement': '互补色（基色 + 补色）',
    'triad': '三角色（120° 三等分）',
}

SAT_MAX = 0.94          # 彩度上限：贴着色域边界会在 8 位量化后出现色带
L_HI = 94.0             # 明度阶梯最亮一格的 L*
L_LO = 24.0             # 最暗一格（再暗色相就看不出来了）

_cache = {}


def clamp8(v):
    return 0 if v < 0 else (255 if v > 255 else int(round(v)))


def rgb8(rgb):
    """三个 0..1 的浮点 → 0..255 的整数三元组。"""
    return tuple(clamp8(c * 255.0) for c in rgb)


def hex_of(c):
    """(r,g,b) 0..255 → '#RRGGBB'（大写，和 GIMP 色值框一致）。"""
    return '#%02X%02X%02X' % (int(c[0]), int(c[1]), int(c[2]))


def parse_hex(text):
    """'#3E6B8A' / '3e6b8a' / '#3E6B8AFF' → (r,g,b)；解析不了返回 None。"""
    s = str(text or '').strip().lstrip('#')
    if len(s) not in (6, 8):
        return None
    try:
        return (int(s[0:2], 16), int(s[2:4], 16), int(s[4:6], 16))
    except ValueError:
        return None


def to_rgb01(c):
    return (c[0] / 255.0, c[1] / 255.0, c[2] / 255.0)


def lab_of(c):
    """(r,g,b) 0..255 → (L*, a*, b*)。"""
    return SM.rgb_to_lab(to_rgb01(c))


def lch_of(c):
    """(r,g,b) → (L*, C*, h°)。h 在 0..360，a* 正 / b* 正为第一象限。"""
    light, a, b = lab_of(c)
    return (light, math.hypot(a, b), math.degrees(math.atan2(b, a)) % 360.0)


def lch_to_rgb8(light, chroma, hue):
    """(L*, C*, h°) → 0..255 sRGB（超色域的部分由 lab_to_srgb8 裁掉）。"""
    rad = math.radians(hue)
    return SM.lab_to_srgb8(light, chroma * math.cos(rad), chroma * math.sin(rad))


def in_gamut(light, chroma, hue, tol=1e-6):
    rad = math.radians(hue)
    rgb = SM.lab_to_rgb(light, chroma * math.cos(rad), chroma * math.sin(rad))
    return all(-tol <= c <= 1.0 + tol for c in rgb)


def max_chroma(light, hue, hi=180.0, steps=18):
    """该 (L*, h) 在 sRGB 里能达到的最大 C*。二分，18 步约 0.0007 精度。

    结果按 (L, h) 缓存：单色模式里每一行共用同一组色相，8 个明度会被
    反复问 2~4 次，缓存省掉一半以上的换算。
    """
    key = (round(light, 3), round(hue, 2))
    hit = _cache.get(key)
    if hit is not None:
        return hit
    if in_gamut(light, hi, hue):
        _cache[key] = hi
        return hi
    lo = 0.0
    for _ in range(steps):
        mid = (lo + hi) * 0.5
        if in_gamut(light, mid, hue):
            lo = mid
        else:
            hi = mid
    _cache[key] = lo
    return lo


def row_hues(base_hue, mode, rows):
    """每一行的目标色相。行数决定展开幅度 —— 两行时别摊太开，否则不像
    「同一个色系」，更像四张不相干的图。"""
    rows = max(1, int(rows))
    if mode in ('mono', None, ''):
        return [base_hue % 360.0] * rows
    if mode == 'analogous':
        # 行少的时候步长要大一点：两行 ±8° 在蓝/紫上几乎看不出差别，
        # 看起来像作者偷懒复制了两行。行多才收窄，否则整排跳到别的色系去。
        step = {1: 0.0, 2: 28.0, 3: 18.0}.get(rows, 16.0)
        k0 = (rows - 1) / 2.0
        return [base_hue + (r - k0) * step for r in range(rows)]
    if mode == 'complement':
        # 前一半基色、后一半补色；奇数行的落单那一行给个 +30° 的暖/冷变体，
        # 免得和第一行完全重复（重复的一行没有任何信息量）。
        out = []
        for r in range(rows):
            if r < rows / 2.0:
                out.append(base_hue)
            elif r < rows / 2.0 + 1 and rows % 2 == 1:
                out.append(base_hue + 30.0)
            else:
                out.append(base_hue + 180.0)
        return out
    if mode == 'triad':
        offsets = (0.0, 120.0, 240.0)
        return [base_hue + offsets[r % 3] for r in range(rows)]
    return [base_hue % 360.0] * rows


def row_sats(mode, rows):
    """每一行的彩度比例。

    单色模式靠彩度分行：整体最浓的一行当主色，往下是灰调，画阴影、铺底色
    都用得上。其它模式的色相已经分开了，彩度统一拉满（SAT_MAX 封顶）。
    """
    rows = max(1, int(rows))
    if mode not in ('mono', None, ''):
        return [1.0] * rows
    if rows == 1:
        return [1.0]
    # 1.0 → 0.5 均匀，行数越多越细
    return [1.0 - 0.5 * r / (rows - 1.0) for r in range(rows)]


def lightness_ramp(cols, hi=L_HI, lo=L_LO):
    """一行的明度阶梯，左亮右暗。线性即可 —— L* 本身就是感知均匀的。"""
    cols = max(1, int(cols))
    if cols == 1:
        return [hi]
    return [hi + (lo - hi) * c / (cols - 1.0) for c in range(cols)]


def relative_chroma(base_rgb, floor=0.25):
    """基色的「相对彩度」= C* / 该明度色相下的最大 C*。

    这一步是整套色板好不好看的关键。只看色相、彩度拉满的话，选一个灰蓝
    会得到一排荧光蓝 —— 用户认不出这是「同一个颜色」。按基色的相对彩度
    等比缩放，浅灰蓝就整排浅灰蓝，荧光色就整排荧光色。

    floor 是下限：基色接近中灰时相对彩度接近 0，整排会变成灰阶、看不出
    色系。留 25% 让色相还能认出来；真要纯灰用单色模式的最后一档。
    """
    light, chroma, hue = lch_of(base_rgb)
    top = max_chroma(light, hue)
    rel = 0.0 if top <= 1e-6 else chroma / top
    return max(floor, min(1.0, rel))


def build(base_rgb, count=16, mode='mono', cols=0):
    """基色 → 色板。返回 list[dict]，按「行主序」排列（先左到右，再下一行）。

    每项：{'rgb': (r,g,b), 'hex': '#RRGGBB', 'lab': (L,a,b), 'lch': (L,C,h),
           'name': 中文色名, 'row': r, 'col': c}
    """
    n = max(2, min(48, int(count or 16)))
    if cols and int(cols) > 0:
        cols = min(int(cols), n)
    else:
        cols = 8 if n >= 8 else n
    rows = int(math.ceil(n / float(cols)))
    if rows * cols != n:                      # 不是整数行就按列数收一下
        cols = int(math.ceil(n / float(rows)))

    _light, _chroma, base_hue = lch_of(base_rgb)
    rel = relative_chroma(base_rgb)
    hues = row_hues(base_hue, mode, rows)
    sats = row_sats(mode, rows)
    lights = lightness_ramp(cols)

    out = []
    for r in range(rows):
        for c in range(cols):
            if len(out) >= n:
                break
            light = lights[c]
            chroma = max_chroma(light, hues[r]) * sats[r] * rel * SAT_MAX
            rgb = lch_to_rgb8(light, chroma, hues[r])
            lab = lab_of(rgb)
            out.append({
                'rgb': rgb,
                'hex': hex_of(rgb),
                'lab': lab,
                'lch': lch_of(rgb),
                'name': SM.nearest_name(*lab),
                'row': r,
                'col': c,
            })
    return out


def colour_name(rgb8_tuple):
    """(r,g,b) → 最近的中文色名。scope_math 里那张表管命名，这里只做包装，
    免得插件到处 import 两个模块。"""
    return SM.nearest_name(*lab_of(rgb8_tuple))


def geometry(count, cols=0):
    """返回 (cols, rows)，供界面排格子用。"""
    n = max(2, int(count or 16))
    if cols and int(cols) > 0:
        cols = min(int(cols), n)
    else:
        cols = 8 if n >= 8 else n
    rows = int(math.ceil(n / float(cols)))
    if rows * cols != n:
        cols = int(math.ceil(n / float(rows)))
    return cols, rows


def gimp_colour(rgb8_tuple):
    """→ Gegl.Color 能解析的 '#RRGGBB'。

    **别写成 'rgb(0.243,...)'。** Gegl 的默认空间是线性 RGB，`rgb()` 里的
    数字被当成线性坐标存：给 0.243 进去，显示出来是 sRGB 的 0.53（135），
    整整亮一档，色板成了另一套颜色。'#RRGGBB' 按 sRGB 编码解析，配
    get_rgba_with_space() 读回来才是原值，两头一致。
    """
    return hex_of(rgb8_tuple)


def summary(item):
    """状态栏用的一行文字：色值 + Lab + 色名。"""
    l, a, b = item['lab']
    c, h = item['lch'][1], item['lch'][2]
    return '%s   L*%.0f  C*%.0f  h%.0f°   %s' % (
        item['hex'], l, c, h, item['name'])
