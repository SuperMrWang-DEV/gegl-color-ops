#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""===========================================================================
 SuperMrWang · 环形色板的配色数学 / ring maths for the Ring Palette
 ---------------------------------------------------------------------------
 purpose   一个 360° 色相环，环上每一处都是一个颜色；在环上取一个基色，
           沿色相铺开一整套「同气质」的颜色（马卡龙 / 莫兰迪 / 单色 …），
           再把这套颜色按「色相 = 角度、彩度 = 半径」摆回环上，于是旋转
           整圈就等于换了一整套色系。
           纯计算，不 import GIMP，也不 import GTK —— 配色规则必须能脱离
           GIMP 单独跑、单独验。

 为什么是「极坐标」而不是格子
           格子色板表达不了「色相是一圈」这件事。色相本来就是环形的：
           350° 和 10° 是邻居。极坐标把 h 放到角度、把 C* 放到半径，于是
             · 同一个色系在环上的分布一眼可见（扇形 / 圆环 / 一条射线）；
             · 旋转 = 所有色相 +Δ，色系整体绕圈滑动，h 的环形拓扑天然成立，
               不需要在各模式里各写一遍取模。

 半径为什么是「相对彩度」
           直接拿 C* 当半径不行：sRGB 在黄色方向能到 C*≈100，蓝色方向只有
           60，同一个半径在黄区会撞出色域、在蓝区又不够艳。所以半径用
           C* ÷ 该 (L*, h) 下的最大 C*，0 是中性灰、1 是这条色相线的边界。
           环的外圈画的正是 max C*，所以「点落在哪一圈」和「它有多艳」
           永远是同一件事。

 色系是怎么定义的
           macaron    全色相均分，L* 76~90、C* 只有两三成 —— 粉彩，绕圈一个
                      明度起伏，首尾接得上，转起来像一圈糖
           morandi    同样绕圈，但 L* 50~68、C* 一成上下 —— 灰调、低饱和
           mono       色相固定，半径从外往内（浓→淡），明度从亮到暗
           analogous  色相挤在 46° 内，一圈展开成一整套和谐色
           triad      三个色相 120° 等分，每段内部再走明度阶梯
 ============================================================================"""

import math

import palette_math as PM

MODES = ('macaron', 'morandi', 'mono', 'analogous', 'triad')

MODE_LABELS = {
    'macaron': '马卡龙（粉彩 · 全色相）',
    'morandi': '莫兰迪（灰调 · 低饱和）',
    'mono': '单色（同色相 · 浓淡）',
    'analogous': '类似色（相邻色相）',
    'triad': '三角色（120° 三等分）',
}

MODE_BLURB = {
    'macaron': '高明度 + 低彩度，色相绕一圈均匀铺开，转一下就换一套糖色',
    'morandi': '中明度 + 极低彩度，整圈都蒙着一层灰',
    'mono': '色相不动，只走明度与彩度 —— 一条从内到外的射线',
    'analogous': '色相挤在 46° 里，最像「一个色系」的一档',
    'triad': '三个色相互为 120°，主色 / 辅色 / 点缀',
}

COUNTS = (8, 12, 16, 24)
DEFAULT_COUNT = 12

SAT_MAX = 0.94          # 外圈彩度上限：贴死边界会在 8 位量化后出色带
MIN_CFRAC = 0.06        # 内圈别真的到 0，否则点会糊在中心的灰里

# 半径映射的伽马。线性映射时灰白占掉环带一半面积，环看着像「粉彩饼」；
# 用 0.62 的凹曲线，低彩度挤到内圈很窄的一条，外圈才是主角。
# 关键是半径和彩度必须互逆（radius_at / polar_of 用同一对数），
# 否则点会从它自己的颜色上滑开。
RADIAL_GAMMA = 1.60

# 每个色系的形状。light 是 (最暗, 最亮)，cfrac 是占该色相最大彩度的比例。
SPECS = {
    'macaron': dict(light=(72.0, 86.0), cfrac=(0.40, 0.58), ring=True),
    'morandi': dict(light=(50.0, 68.0), cfrac=(0.10, 0.20), ring=True),
    'mono': dict(light=(26.0, 92.0), cfrac=(0.18, 0.92), ring=False),
    'analogous': dict(light=(46.0, 84.0), cfrac=(0.48, 0.86), ring=False,
                      span=46.0),
    'triad': dict(light=(42.0, 78.0), cfrac=(0.58, 0.90), ring=False),
}


def clamp(v, lo, hi):
    return lo if v < lo else (hi if v > hi else v)


def default_light(mode):
    """该色系默认的环明度 = 它自己明度区间的中点。

    环面的明暗跟着色系走：选马卡龙，环整个亮起来；选莫兰迪，环沉下去。
    这样「点在哪里」和「出来多亮」不会各说各话。
    """
    spec = SPECS.get(mode) or SPECS['macaron']
    lo, hi = spec['light']
    return (lo + hi) * 0.5


def normalise(angle):
    """角度归一到 [0, 360)。"""
    return float(angle) % 360.0


def lerp(a, b, t):
    return a + (b - a) * t


# ---- 环 ---------------------------------------------------------------------

def geometry(size, inner=0.46, pad=18.0):
    """画布边长 → 环的几何量。返回 dict(cx, cy, r_out, r_in, size)。

    inner 是内孔占外半径的比例：0.46 时环带宽度约是外半径的一半，
    内孔还留得下中心那块「当前色」圆。
    """
    size = float(size)
    r_out = max(8.0, size * 0.5 - pad)
    return {
        'size': size,
        'cx': size * 0.5,
        'cy': size * 0.5,
        'r_out': r_out,
        'r_in': r_out * inner,
    }


def radius_at(geo, frac):
    """相对彩度 0..1 → 像素半径（伽马压缩，低彩度只占内圈窄边）。"""
    f = clamp(frac, 0.0, 1.0) ** RADIAL_GAMMA
    return geo['r_in'] + (geo['r_out'] - geo['r_in']) * f


def frac_at(geo, x, y):
    """屏幕坐标 → 相对彩度（radius_at 的逆）。可以越界，由调用方判断。"""
    dist = math.hypot(x - geo['cx'], geo['cy'] - y)
    span = geo['r_out'] - geo['r_in']
    if span <= 1e-9:
        return 0.0
    u = (dist - geo['r_in']) / span
    if u <= 0.0:
        return 0.0
    return u ** (1.0 / RADIAL_GAMMA)


def screen_of(angle, frac, geo):
    """(色相角, 相对彩度) → 屏幕坐标。数学角 0° 指右、逆时针为正，屏幕 y 向下。"""
    rad = math.radians(angle)
    r = radius_at(geo, frac)
    return (geo['cx'] + r * math.cos(rad),
            geo['cy'] - r * math.sin(rad))


def polar_of(x, y, geo):
    """屏幕坐标 → (角度 0..360, 相对彩度)。半径可以越界，由调用方判断。"""
    dx = x - geo['cx']
    dy = geo['cy'] - y
    ang = math.degrees(math.atan2(dy, dx)) % 360.0
    dist = math.hypot(dx, dy)
    span = geo['r_out'] - geo['r_in']
    u = 0.0 if span <= 1e-9 else (dist - geo['r_in']) / span
    if u <= 0.0:
        frac = 0.0
    elif u >= 1.0:
        frac = u ** (1.0 / RADIAL_GAMMA) if u > 0 else 1.0
    else:
        frac = u ** (1.0 / RADIAL_GAMMA)
    return ang, frac


def on_ring(x, y, geo, tol=9.0):
    """点是否落在环带（含一点容差）上。按几何半径判断，别用彩度 ——
    彩度经过伽马，边界不再是 1。"""
    dist = math.hypot(x - geo['cx'], geo['cy'] - y)
    return geo['r_in'] - tol <= dist <= geo['r_out'] + tol


def ring_colour(angle, frac, light):
    """环上某处是什么颜色。角度 = 色相，frac = 相对彩度，light = 该环的明度。

    这就是「在环上取色」的全部定义 —— 点击取色、绘制环面、放色系点，
    三处共用它，所以点一定落在它自己那个颜色上。
    """
    hue = normalise(angle)
    light = clamp(float(light), 4.0, 98.0)
    chroma = PM.max_chroma(light, hue) * SAT_MAX * clamp(frac, 0.0, 1.0)
    return PM.lch_to_rgb8(light, chroma, hue)


RING_STOPS = (0.05, 0.28, 0.52, 0.76, 1.0)


def ring_bands(light, steps=180):
    """环面绘制用的采样：每段一个 (a0, a1, [5 个色])。

    径向 5 段插值比「整段一个纯色」平滑得多，又比逐像素省得多。stop 的位置
    是**几何**半径比例，颜色按 frac = p**(1/gamma) 取 —— 和 radius_at 互逆，
    于是环面看起来的颜色，就是那个半径上「该有的彩度」。
    """
    out = []
    for i in range(steps):
        a0 = i * 360.0 / steps
        a1 = (i + 1) * 360.0 / steps
        mid = (a0 + a1) * 0.5
        cols = [ring_colour(mid, p ** (1.0 / RADIAL_GAMMA), light)
                for p in RING_STOPS]
        out.append((a0, a1, cols))
    return out


# ---- 色系 -------------------------------------------------------------------

def _hues(mode, base_hue, count, rot):
    """每个点落在哪个色相上。"""
    if mode in ('macaron', 'morandi') or SPECS.get(mode, {}).get('ring'):
        return [base_hue + rot + 360.0 * i / count for i in range(count)]
    if mode == 'mono':
        return [base_hue + rot] * count
    if mode == 'analogous':
        span = SPECS['analogous']['span']
        if count <= 1:
            return [base_hue + rot]
        return [base_hue + rot + span * (i / (count - 1.0) - 0.5)
                for i in range(count)]
    if mode == 'triad':
        return [base_hue + rot + 120.0 * (i % 3) for i in range(count)]
    return [base_hue + rot] * count


def _lights(mode, count):
    """每个点的明度。绕圈的模式用余弦起伏（首尾接得上），线性模式用阶梯。"""
    spec = SPECS.get(mode) or SPECS['mono']
    lo, hi = spec['light']
    if count <= 1:
        return [(lo + hi) * 0.5]
    if spec.get('ring'):
        out = []
        for i in range(count):
            wave = 0.5 - 0.5 * math.cos(2.0 * math.pi * i / count)
            out.append(lerp(lo, hi, wave))
        return out
    return [lerp(hi, lo, i / (count - 1.0)) for i in range(count)]


def _cfracs(mode, count):
    """每个点占「该色相最大彩度」的比例，也就是它在环上的半径。"""
    spec = SPECS.get(mode) or SPECS['mono']
    lo, hi = spec['cfrac']
    if count <= 1:
        return [hi]
    if spec.get('ring'):
        # 轻微起伏：整圈一个模样会显得像工厂色卡，起伏一点才有手调味
        return [lerp(lo, hi, 0.5 - 0.5 * math.cos(2.0 * math.pi * i / count
                                                   + 1.1))
                for i in range(count)]
    return [lerp(hi, lo, i / (count - 1.0)) for i in range(count)]


def build(base_rgb, mode='macaron', count=DEFAULT_COUNT, rot=0.0,
          chroma=1.0, light_shift=0.0):
    """基色 → 一整套颜色，附带它在环上的极坐标。

    rot          整圈旋转角（度）。所有色相一起 +rot，于是整套色系沿环滑动。
    chroma       整体彩度系数（0.5 = 更灰，1.4 = 更艳）。它同时也缩放半径，
                 所以点在环上会往内/往外挪 —— 视觉上「这套颜色更淡了」。
    light_shift  整体明度偏移（L* 单位），滚轮调亮/调暗用。

    每项：{'index','hue','light','cfrac','radius','chroma','rgb','hex','lab',
           'lch','name'}
    """
    mode = mode if mode in MODES else 'macaron'
    n = int(max(2, min(48, int(count or DEFAULT_COUNT))))
    _l0, _c0, base_hue = PM.lch_of(base_rgb)
    rot = float(rot or 0.0)
    chroma = float(chroma if chroma is not None else 1.0)
    shift = float(light_shift or 0.0)

    hues = _hues(mode, base_hue, n, rot)
    lights = [clamp(v + shift, 6.0, 96.0) for v in _lights(mode, n)]
    cfracs = _cfracs(mode, n)

    out = []
    for i in range(n):
        hue = normalise(hues[i])
        light = lights[i]
        cf = max(MIN_CFRAC, cfracs[i])
        # 真实彩度：先封顶到色域内可用的最大值，再乘系数
        chroma_abs = PM.max_chroma(light, hue) * SAT_MAX * clamp(cf * chroma,
                                                                 0.0, 1.0)
        rgb = PM.lch_to_rgb8(light, chroma_abs, hue)
        lab = PM.lab_of(rgb)
        real = PM.lch_of(rgb)
        # 半径跟着「实际落到多少彩度」走，而不是标称值 —— 量化之后
        # 半径和颜色必须还是同一件事，否则点会从环上滑出去
        top = PM.max_chroma(real[0], real[2]) * SAT_MAX
        radius = 0.0 if top <= 1e-6 else clamp(real[1] / top, 0.0, 1.0)
        out.append({
            'index': i,
            'hue': hue,
            'light': light,
            'cfrac': cf,
            'radius': radius,
            'chroma': real[1],
            'rgb': rgb,
            'hex': PM.hex_of(rgb),
            'lab': lab,
            'lch': real,
            'name': PM.colour_name(rgb),
        })

    _spread_same_hue(out)
    return out


def _spread_same_hue(family):
    """同一色相的点（mono 整条、triad 每组）在环上会叠成一团黑棒。

    半径按彩度走，而这几个点的彩度本来就很接近，怎么调都重叠。所以绘制
    位置单独算一份：组内沿半径均匀铺开、角度轻微扇开，一串点变成一条斜排
    的项链，每个都点得到。**数据不动** —— hue / radius / rgb 还是原样，
    只是多出 draw_hue / draw_radius 两个给画和命中测试用的字段。
    """
    groups = {}
    for item in family:
        groups.setdefault(round(item['hue']) % 360, []).append(item)

    for _key, group in groups.items():
        k = len(group)
        if k <= 1:
            for item in group:
                item['draw_hue'] = item['hue']
                item['draw_radius'] = item['radius']
            continue
        # 交错：偶数个偏左、奇数个偏右，相邻两点直接差 2×half。
        # 线性扇开时相邻只差 2×half/k，k=12 时不到 2°，环带内弧长 3px，
        # 十二颗珠子挤成一条竖线。交错之后相邻差 12°，一眼能数清。
        half = min(6.0, 1.2 + 0.45 * k)
        for j, item in enumerate(group):
            t = j / (k - 1.0)
            # 几何位置均匀：先按 (0.22..0.98) 线性铺，再换回彩度坐标，
            # 这样 radius_at 出来的像素间距是均匀的
            geo_u = 0.22 + 0.76 * t
            swing = half if j % 2 == 0 else -half
            item['draw_hue'] = normalise(item['hue'] + swing
                                         + 0.8 * (t - 0.5))
            item['draw_radius'] = geo_u ** RADIAL_GAMMA


def nearest_index(family, x, y, geo, slack=11.0):
    """命中测试：离得最近的那个色系点。-1 表示没点中。"""
    best, best_d = -1, slack * slack
    for item in family:
        px, py = screen_of(item.get('draw_hue', item['hue']),
                           item.get('draw_radius', item['radius']), geo)
        d = (px - x) ** 2 + (py - y) ** 2
        if d <= best_d:
            best, best_d = item['index'], d
    return best


def base_from_ring(angle, frac, light):
    """在环上点一下 → 新的基色。frac 夹到可见范围，别让中心那块灰被选中。"""
    return ring_colour(angle, clamp(frac, 0.10, 1.0), light)


def summary(item):
    l, c, h = item['lch']
    return '%s   L*%.0f  C*%.0f  h%.0f°   %s' % (
        item['hex'], l, c, h, item['name'])


def mode_of_index(count):
    """占位：给 UI 算布局用的分列数（底部方块条一行 6 个）。"""
    n = int(max(2, min(48, int(count or DEFAULT_COUNT))))
    return 6 if n > 6 else n
