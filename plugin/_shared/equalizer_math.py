#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""===========================================================================
 SuperMrWang · 色彩均衡器数学内核 / color equalizer math
 ---------------------------------------------------------------------------
 purpose   darktable Color Equalizer 那套「三条按色相起伏的均衡曲线」的
           纯 Python 内核：8 个等距节点 × 色相 / 饱和度 / 明度，节点整体
           平移，周期单调三次插值，再把三条曲线采样成 lb:lch-pull 的曲线串。
           不依赖 GIMP / GTK，UI（plugin/color-equalizer）与回归共用这一份。

 mapping   节点 i 的色相 = (i·45° + 平移) mod 360°。三条曲线的纵轴都是
           「不动 = 0.5」的偏移曲线（见 ops/lch-pull/lch-pull.c）：
             l 明度   节点值 −50…+50 L*   → y = 0.5 + v/100
             s 饱和度 节点值 −100…+100 %   → y = 0.5 + v/200（×0.2 … ×1.8）
             h 色相   节点值 −180…+180°    → y = 0.5 + v/360
           darktable 在 dt UCS HSB / 引导滤波里做这件事；这里落在 CIE
           LCh(ab) D50，复用 lb:lch-pull 的逐像素查表与彩度/明度门槛。

 interpolation
           节点之间走周期 Fritsch–Carlson（PCHIP）Hermite：每段单调，
           不会在节点之间冒出新峰；首尾用模 8 的邻居求斜率，0°/360°
           接缝天然连续。对外写成 25 个采样点（每 15° 一点），正好放进
           common/curve.h 的 32 点上限，再由算子自己插值一遍。

 license   GPL-3.0-or-later，见工程根目录 LICENSE
 ==========================================================================="""
import math

N_NODES = 8
STEP_DEG = 360.0 / N_NODES          # 45°
PLACEMENT = STEP_DEG / 2.0          # 节点整体左右最多挪半格（±22.5°）
SPAN = {'h': 180.0, 's': 100.0, 'l': 50.0}
STEP = {'h': 1.0, 's': 1.0, 'l': 0.5}
KINDS = ('h', 's', 'l')

# 曲线串里每段的名字，与 lb:lch-pull 的 lch_names 一致
CURVE_NAME = {'l': 'L', 's': 'C', 'h': 'h'}
# y = 0.5 + v / CURVE_DIV[kind]
CURVE_DIV = {'l': 100.0, 's': 200.0, 'h': 360.0}
CURVE_ORDER = ('l', 's', 'h')
N_SAMPLES = 25                      # 每 15° 一个点，首尾都含


def blank_state():
    """全零：三条曲线都是中线，节点位置 0°。"""
    return {'pos': 0.0,
            'h': [0.0] * N_NODES,
            's': [0.0] * N_NODES,
            'l': [0.0] * N_NODES}


def clamp_val(kind, v):
    span = SPAN[kind]
    try:
        v = float(v)
    except (TypeError, ValueError):
        return 0.0
    if math.isnan(v) or math.isinf(v):
        return 0.0
    return max(-span, min(span, v))


def set_node(state, kind, index, value):
    state[kind][int(index) % N_NODES] = clamp_val(kind, value)
    return state


def reset_all(state):
    blank = blank_state()
    state.update(blank)
    return state


def is_identity(state):
    """三条曲线的 24 个值全是 0 = 什么都不该改（平移单独不算效果）。"""
    if not state:
        return True
    return all(abs(float(v)) < 1e-9
               for k in KINDS for v in state.get(k, []))


def node_hues(state):
    """8 个节点当前的色相角（0…360），平移后整体绕环滑动。"""
    pos = float(state.get('pos', 0.0))
    return [((i * STEP_DEG + pos) % 360.0) for i in range(N_NODES)]


def _pchip_slopes(vals):
    """周期 PCHIP 斜率（每格 45°，斜率为「每个节点间隔的值变化」）。

    相邻两段异号或有一段为零 → 斜率 0（极值点平台，不越过节点值）；
    同号 → 两割线斜率的调和平均，这是 Fritsch–Carlson 在均匀步长下的形式。
    """
    n = len(vals)
    d = [vals[(i + 1) % n] - vals[i] for i in range(n)]
    out = []
    for i in range(n):
        a = d[(i - 1) % n]
        b = d[i]
        if a * b <= 0.0:
            out.append(0.0)
        else:
            out.append(2.0 * a * b / (a + b))
    return out


def value_at(state, kind, hue):
    """某条曲线在色相 hue（0…360）上的节点值（界面单位）。"""
    vals = state.get(kind) or [0.0] * N_NODES
    pos = float(state.get('pos', 0.0))
    t = ((float(hue) - pos) % 360.0) / STEP_DEG
    i = int(math.floor(t)) % N_NODES
    u = t - math.floor(t)
    if u < 1e-12:
        return float(vals[i])
    j = (i + 1) % N_NODES
    m = _pchip_slopes(vals)
    v0, v1 = float(vals[i]), float(vals[j])
    m0, m1 = m[i], m[j]
    u2 = u * u
    u3 = u2 * u
    h00 = 2.0 * u3 - 3.0 * u2 + 1.0
    h10 = u3 - 2.0 * u2 + u
    h01 = -2.0 * u3 + 3.0 * u2
    h11 = u3 - u2
    return h00 * v0 + h10 * m0 + h01 * v1 + h11 * m1


def curve_y(kind, value):
    """节点值 → 偏移曲线纵轴（0.5 = 不动）。"""
    y = 0.5 + float(value) / CURVE_DIV[kind]
    return max(0.0, min(1.0, y))


def curve_value(kind, y):
    """偏移曲线纵轴 → 节点值。"""
    return (float(y) - 0.5) * CURVE_DIV[kind]


def sample_curve(state, kind, n=N_SAMPLES):
    """把周期曲线采样成 n 个 (x, y)，x 从 0 到 1，首尾相等。"""
    n = max(2, int(n))
    pts = []
    for k in range(n):
        x = k / float(n - 1)
        hue = x * 360.0
        pts.append((x, curve_y(kind, value_at(state, kind, hue))))
    # 首尾都收在 0.5 附近时保证精确相等（数学上已经相等，防浮点尾巴）
    pts[-1] = (pts[-1][0], pts[0][1])
    return pts


def curves_string(state):
    """三条偏移曲线 → lb:lch-pull 的 curves 字符串。"""
    segs = []
    for kind in CURVE_ORDER:
        pts = sample_curve(state, kind)
        body = ' '.join('%.6f,%.6f' % (x, y) for x, y in pts)
        segs.append('%s %s' % (CURVE_NAME[kind], body))
    return '|'.join(segs)


def state_props(state):
    """状态 → lb:lch-pull 的属性字典（写滤镜与实时画布共用）。"""
    return {
        'curves': curves_string(state),
        # 彩度 / 明度门槛保持算子默认：中性灰的色相是噪声，不能让它吃偏移。
        'chroma_low': 6.0,
        'chroma_high': 150.0,
        'chroma_feather': 5.0,
        'light_low': 0.0,
        'light_high': 100.0,
        'light_feather': 0.0,
    }


def format_state(state):
    """状态 → 一串文本（参数字符串 / 图层寄生数据共用）。"""
    parts = ['pos=%g' % float(state.get('pos', 0.0))]
    for kind in KINDS:
        vals = state.get(kind) or [0.0] * N_NODES
        parts.append('%s=%s' % (kind, ','.join('%g' % float(v)
                                               for v in vals[:N_NODES])))
    return '|'.join(parts)


def _parse_values(text):
    vals = []
    for tok in (text or '').replace(',', ' ').split():
        try:
            vals.append(float(tok))
        except ValueError:
            break
        if len(vals) >= N_NODES:
            break
    vals += [0.0] * (N_NODES - len(vals))
    return vals


def parse_state(text):
    """format_state 的反向；读不懂的段跳过，坏值归零，一切夹回合法范围。"""
    state = blank_state()
    for part in (text or '').split('|'):
        if '=' not in part:
            continue
        key, _, val = part.partition('=')
        key = key.strip().lower()
        if key == 'pos':
            try:
                pos = float(val)
            except ValueError:
                pos = 0.0
            state['pos'] = max(-PLACEMENT, min(PLACEMENT, pos))
        elif key in KINDS:
            raw = _parse_values(val)
            state[key] = [clamp_val(key, v) for v in raw]
    return state


def eval_curve_points(body, x):
    """在一段 "x,y x,y …" 的控制点串上线性取值（用于读回旧滤镜）。"""
    pts = []
    for tok in (body or '').split():
        if ',' not in tok:
            continue
        a, _, b = tok.partition(',')
        try:
            pts.append((float(a), float(b)))
        except ValueError:
            continue
    if not pts:
        return 0.5
    pts.sort()
    x = max(0.0, min(1.0, float(x)))
    if x <= pts[0][0]:
        return pts[0][1]
    if x >= pts[-1][0]:
        return pts[-1][1]
    for i in range(1, len(pts)):
        x0, y0 = pts[i - 1]
        x1, y1 = pts[i]
        if x <= x1:
            if x1 - x0 < 1e-12:
                return y1
            u = (x - x0) / (x1 - x0)
            return y0 + (y1 - y0) * u
    return pts[-1][1]


def parse_curves(text):
    """从 lb:lch-pull 的曲线串读回 8 个节点（平移按 0° 估）。

    给「图层上已有曲线插件写的 lb:lch-pull 滤镜」一条接手的路：在默认节点
    色相上各取一个读数，换算回界面单位。自己写的滤镜另有寄生数据保精确
    状态，这条只在没有寄生数据时兜底。
    """
    state = blank_state()
    segs = {}
    for part in (text or '').split('|'):
        raw = part.strip()
        if not raw:
            continue
        bits = raw.split(None, 1)
        head = bits[0].strip()
        if ',' in head:
            # 没有名字的旧串：整段都是控制点，按 L / C / h 顺序回退
            if len(segs) < 3:
                segs[CURVE_ORDER[len(segs)]] = raw
            continue
        if len(bits) != 2:
            continue
        name, body = head, bits[1]
        up = name.upper()
        if up == 'L':
            segs['l'] = body
        elif up == 'C':
            segs['s'] = body
        elif up == 'H':
            segs['h'] = body
        elif len(segs) < 3:
            segs[CURVE_ORDER[len(segs)]] = body
    for kind, body in segs.items():
        vals = []
        for i in range(N_NODES):
            x = (i * STEP_DEG % 360.0) / 360.0
            y = eval_curve_points(body, x)
            vals.append(clamp_val(kind, curve_value(kind, y)))
        state[kind] = vals
    return state


def hit_node(state, hue):
    """离给定色相最近的节点（环形距离）。返回 (index, 度数距离)。"""
    hs = node_hues(state)
    best, bd = 0, 1e9
    for i, nh in enumerate(hs):
        d = abs(((nh - float(hue) + 180.0) % 360.0) - 180.0)
        if d < bd:
            best, bd = i, d
    return best, bd


def y_from_value(kind, value, height, pad=9.0):
    """节点值 → 长条画布里的 y 像素坐标。"""
    span = SPAN[kind]
    usable = max(1.0, float(height) - 2.0 * pad)
    v = max(-span, min(span, float(value)))
    return float(height) * 0.5 - (v / span) * (usable * 0.5)


def value_from_y(kind, y, height, pad=9.0):
    """长条画布里的 y 像素坐标 → 节点值（按步长取整、夹在量程内）。"""
    span = SPAN[kind]
    usable = max(1.0, float(height) - 2.0 * pad)
    v = (float(height) * 0.5 - float(y)) / (usable * 0.5) * span
    v = max(-span, min(span, v))
    step = STEP[kind]
    v = round(v / step) * step
    return max(-span, min(span, v))


# ---- 取色：sRGB → CIE LCh(ab) D50 色相，节点对齐 ---------------------------
#
# 算子 lb:lch-pull 落在 babl 的 "CIE LCH(ab) alpha float"（D50）上，所以
# 「取一个颜色 → 把某个节点压到这个颜色上」得用同一套 LCh 色相，而不是
# 界面底图那圈 HSV 彩虹。sRGB 先线性化，再乘 Lindbloom 的 sRGB→XYZ(D50)
# 矩阵（Bradford 适应），最后 Lab 极坐标取 atan2(b, a)。
# babl / darktable 的转换矩阵与此只在末位有差异（实测 < 0.1°）。

_SRGB_D50 = (
    (0.4360747, 0.3850649, 0.1430804),
    (0.2225045, 0.7168786, 0.0606169),
    (0.0139322, 0.0971045, 0.7141733),
)
_D50_WHITE = (0.9642, 1.0, 0.8249)
_LAB_E = 216.0 / 24389.0
_LAB_K = 24389.0 / 27.0


def _srgb_to_linear(c):
    c = max(0.0, min(1.0, float(c)))
    if c <= 0.04045:
        return c / 12.92
    return ((c + 0.055) / 1.055) ** 2.4


def _lab_f(t):
    if t > _LAB_E:
        return t ** (1.0 / 3.0)
    return (_LAB_K * t + 16.0) / 116.0


def rgb_to_lch(r, g, b):
    """sRGB (0…1，0=黑 1=白) → (L*, C*, h°)，与 babl 的 CIE LCH(ab) 同口径。"""
    rl, gl, bl = (_srgb_to_linear(v) for v in (r, g, b))
    x = _SRGB_D50[0][0] * rl + _SRGB_D50[0][1] * gl + _SRGB_D50[0][2] * bl
    y = _SRGB_D50[1][0] * rl + _SRGB_D50[1][1] * gl + _SRGB_D50[1][2] * bl
    z = _SRGB_D50[2][0] * rl + _SRGB_D50[2][1] * gl + _SRGB_D50[2][2] * bl
    fx = _lab_f(x / _D50_WHITE[0])
    fy = _lab_f(y / _D50_WHITE[1])
    fz = _lab_f(z / _D50_WHITE[2])
    L = 116.0 * fy - 16.0
    a = 500.0 * (fx - fy)
    bb = 200.0 * (fy - fz)
    C = math.hypot(a, bb)
    h = math.degrees(math.atan2(bb, a)) % 360.0
    return L, C, h


def placement_for_hue(hue):
    """自动选偏移：把某个节点正好压到 hue 上的唯一 pos ∈ [−22.5°, 22.5°)。

    节点在 pos + i·45°，所以 pos ≡ hue (mod 45°)；在半个步长的区间里
    只有一个解。hue = 22.5° 这种边界取 −22.5°（与 +22.5° 几何上同一组
    节点位置，节点序号保持连续）。
    """
    half = STEP_DEG / 2.0
    pos = ((float(hue) % 360.0 + half) % STEP_DEG) - half
    if pos >= half - 1e-9:
        pos = -half
    pos = round(pos, 4)
    return 0.0 if abs(pos) < 1e-9 else pos


def aligned_node(hue, pos):
    """平移 pos 下，正好压在 hue 上的节点序号（0…7）。"""
    t = ((float(hue) - float(pos)) % 360.0) / STEP_DEG
    return int(round(t)) % N_NODES


def align_hue(state, hue):
    """把状态里的 pos 挪到让一个节点压住 hue；返回 (pos, 节点序号)。"""
    pos = placement_for_hue(hue)
    state['pos'] = pos
    return pos, aligned_node(hue, pos)


# 反向矩阵 = _SRGB_D50 的逆（XYZ D50 → 线性 sRGB），用来给长条底图与节点上色：
# 色相轴的 x 坐标是 LCh 色相角，底图颜色也按同一个角取 LCh → sRGB，吸管取色
# 的指示线与节点才能压在视觉上同色的色带上。
_SRGB_D50_INV = (
    (3.1338564, -1.6168668, -0.4906148),
    (-0.9787686, 1.9161416, 0.0334541),
    (0.0719452, -0.2289913, 1.4052427),
)


def _linear_to_srgb(c):
    c = max(0.0, min(1.0, c))
    if c <= 0.0031308:
        return c * 12.92
    return 1.055 * (c ** (1.0 / 2.4)) - 0.055


def lch_to_rgb(L, C, h):
    """(L*, C*, h°) → sRGB (0…1)；以色域裁剪收尾（LCh 高彩度落在 sRGB 外）。"""
    a = C * math.cos(math.radians(h))
    bb = C * math.sin(math.radians(h))
    fy = (L + 16.0) / 116.0
    fx = fy + a / 500.0
    fz = fy - bb / 200.0

    def inv_f(t):
        t3 = t * t * t
        return t3 if t3 > _LAB_E else (116.0 * t - 16.0) / _LAB_K

    X = _D50_WHITE[0] * inv_f(fx)
    Y = _D50_WHITE[1] * inv_f(fy)
    Z = _D50_WHITE[2] * inv_f(fz)
    rl = _SRGB_D50_INV[0][0] * X + _SRGB_D50_INV[0][1] * Y + _SRGB_D50_INV[0][2] * Z
    gl = _SRGB_D50_INV[1][0] * X + _SRGB_D50_INV[1][1] * Y + _SRGB_D50_INV[1][2] * Z
    bl = _SRGB_D50_INV[2][0] * X + _SRGB_D50_INV[2][1] * Y + _SRGB_D50_INV[2][2] * Z
    return _linear_to_srgb(rl), _linear_to_srgb(gl), _linear_to_srgb(bl)


# ---- 长条底图：三条各画各的（照 darktable Color Equalizer 的 dt UCS HSB）------
#
# darktable src/iop/colorequal.c 的 _init_graph_backgrounds()：像素 (x 色相,
# y 竖向 0=底 1=顶) 取 dt UCS 的 HSB：
#   色相    (hue − (y−0.5)·360°, S_max, 0.65)   竖向把色相整圈转一圈（斜向彩虹）
#   饱和度  (hue, S_max·y, 0.65)                竖向彩度 0 → 满（中性灰 → 彩）
#   明度    (hue, S_max, 1.25·0.65·y)           竖向黑 → 亮（顶端比底色亮 25%）
# S_max = get_minimum_saturation(gamut_LUT, 0.2, 1)：sRGB 色域边界在色相环上
# 最窄处的饱和度（实算 ≈ 0.1146）；每个像素再经 gamut_map_HSB 软限幅。
# HSB → JCH → xyY → XYZ(D65) → 线性 sRGB → sRGB 的公式与常量逐字取自 darktable
# common/colorspaces_inline_conversions.h 与 darktable_ucs_22_helpers.h。
# 我们横轴是 CIE LCh 色相角，所以另建 LCh 色相 → dt UCS 色相 的对照表，
# 让同一列渲染出的颜色 LCh 色相正好等于横轴刻度（取色指示线、节点对得上）。

_UCS_UF = (0.167171472114775, -0.150959086409163, 0.940254742367256)
_UCS_VF = (0.141299802443708, -0.155185060382272, 1.0)
_UCS_OFF = (-0.00801531300850582, -0.00843312433578007, -0.0256325967652889)
_UCS_FAC = (1.39656225667, 1.4513954287)
_UCS_HALF = (1.49217352929, 1.52488637914)
_UCS_M_SRGB = ((3.2404542, -1.5371385, -0.4985314),
               (-0.9692660, 1.8760108, 0.0415560),
               (0.0556434, -0.2040259, 1.0572252))
_UCS_EXP = 1.33654221029386
_UCS_CHROMA_K = 15.932993652962535
_UCS_L_EXP = 0.6523997524738018
_UCS_C_EXP = 0.6007557017508491
_UCS_M_EXP = 0.8322850678616855
_UCS_BRIGHT = 0.65                      # darktable SLIDER_BRIGHTNESS
_UCS_BRIGHT_TOP = 1.25 * _UCS_BRIGHT    # 明度条顶边
_UCS_TABLES = {}


def _ucs_uv_prime(x, y):
    """xyY 的色品坐标 (x, y) → dt UCS 的 (U'*, V'*)（同 xyY_to_dt_UCS_UV）。"""
    xf = (-0.783941002840055, 0.745273540913283, 0.318707282433486)
    yf = (0.277512987809202, -0.205375866083878, 2.16743692732158)
    of = (0.153836578598858, -0.165478376301988, 0.291320554395942)
    uvd = [xf[c] * x + yf[c] * y + of[c] for c in range(3)]
    div = uvd[2] if uvd[2] >= 0.0 else min(-1e-30, uvd[2])
    uvd = (uvd[0] / div, uvd[1] / div)
    us = [_UCS_FAC[c] * uvd[c] / (abs(uvd[c]) + _UCS_HALF[c]) for c in range(2)]
    return (-1.124983854323892 * us[0] - 0.980483721769325 * us[1],
            1.86323315098672 * us[0] + 1.971853092390862 * us[1])


def _ucs_gamut_lut():
    """sRGB 色域边界在 dt UCS 色相环上的色度上限（M²，每 1° 一格，5 点平滑）。"""
    rim = ((0.64, 0.33), (0.30, 0.60), (0.15, 0.06))     # sRGB 三原色 xy
    raw = [0.0] * 360
    for a, b in ((rim[0], rim[1]), (rim[1], rim[2]), (rim[2], rim[0])):
        for i in range(721):
            t = i / 720.0
            u0, u1 = _ucs_uv_prime(a[0] + (b[0] - a[0]) * t,
                                   a[1] + (b[1] - a[1]) * t)
            hue = math.atan2(u1, u0)
            k = int(round(359 * (hue + math.pi) / (2.0 * math.pi))) % 360
            m2 = u0 * u0 + u1 * u1
            if m2 > raw[k]:
                raw[k] = m2
    return [sum(raw[(k + d) % 360] for d in (-2, -1, 0, 1, 2)) / 5.0
            for k in range(360)]


def _ucs_gamut_sat(lut, hue_rad, sat, bright):
    """gamut_map_HSB：亮度不变，把饱和度软限幅到色域边界内。"""
    chroma = sat * bright
    j = bright / (chroma ** _UCS_EXP + 1.0) if bright > 0.0 else 0.0
    x = 360.0 * (hue_rad + math.pi) / (2.0 * math.pi)
    xp = math.floor(x)
    xn = math.ceil(x)
    xi = int(xp) % 360
    xii = int(xn) % 360
    m2 = lut[xi]
    if xn != xp:
        m2 += (x - xp) * (lut[xii] - lut[xi]) / (xn - xp)
    max_c = _UCS_CHROMA_K * (j ** _UCS_L_EXP) * (m2 ** _UCS_C_EXP)
    b_b = j * (max_c ** _UCS_EXP + 1.0)
    s_b = max_c / b_b if b_b > 0.0 else 0.0
    thr = 0.8 * s_b
    if sat > thr:
        norm = s_b - thr
        if norm > 0.0:
            sat = thr + (1.0 - math.exp(-(sat - thr) / norm)) * norm
        else:
            sat = s_b
    return sat


def _ucs_hsb_to_rgb(hue_rad, sat, bright, lut=None):
    """dt UCS 的 HSB → sRGB（0…1）；对应 darktable _build_dt_UCS_HSB_gradients。"""
    if bright <= 0.0:
        return (0.0, 0.0, 0.0)
    if lut is not None:
        sat = _ucs_gamut_sat(lut, hue_rad, sat, bright)
    chroma = sat * bright
    j = bright / (chroma ** _UCS_EXP + 1.0)
    l_star = min(max(j, 0.0), 2.09885)
    m = 0.0
    if l_star > 0.0 and chroma > 0.0:
        m = (chroma / (_UCS_CHROMA_K * (l_star ** _UCS_L_EXP))) ** _UCS_M_EXP
    up = m * math.cos(hue_rad)
    vp = m * math.sin(hue_rad)
    us0 = -5.037522385190711 * up - 2.504856328185843 * vp
    us1 = 4.760029407436461 * up + 2.874012963239247 * vp
    uv = [-_UCS_HALF[c] * u / (abs(u) - _UCS_FAC[c])
          for c, u in ((0, us0), (1, us1))]
    xyd = [_UCS_UF[c] * uv[0] + _UCS_VF[c] * uv[1] + _UCS_OFF[c]
           for c in range(3)]
    div = xyd[2] if xyd[2] >= 0.0 else min(-1e-30, xyd[2])
    x = xyd[0] / div
    y = xyd[1] / div
    yy = (1.12426773749357 * l_star / (2.098883786377 - l_star)) ** 1.5831518565279648
    if y != 0.0:
        xx = yy * x / y
        zz = yy * (1.0 - x - y) / y
    else:
        xx = zz = 0.0
    lin = [_UCS_M_SRGB[i][0] * xx + _UCS_M_SRGB[i][1] * yy
           + _UCS_M_SRGB[i][2] * zz for i in range(3)]
    out = []
    for v in lin:
        v = min(max(v, 0.0), 1.0)
        out.append(12.92 * v if v <= 0.0031308
                   else 1.055 * (v ** (1.0 / 2.4)) - 0.055)
    return (out[0], out[1], out[2])


def _ucs_tables():
    if _UCS_TABLES:
        return _UCS_TABLES
    lut = _ucs_gamut_lut()
    m2min = min(lut)
    smax = ((_UCS_CHROMA_K * (0.2 ** _UCS_L_EXP) * (m2min ** _UCS_C_EXP))
            / (0.2 * ((_UCS_CHROMA_K * (0.2 ** _UCS_L_EXP)
                       * (m2min ** _UCS_C_EXP)) ** _UCS_EXP + 1.0)))
    # dt UCS 色相 → 渲染颜色的 LCh 色相（解卷绕，单调），反查即得对照表
    pts = []
    prev = None
    for k in range(721):
        h = -180.0 + k * 0.5
        r, g, b = _ucs_hsb_to_rgb(math.radians(h), smax, _UCS_BRIGHT, lut)
        lh = rgb_to_lch(r, g, b)[2]
        if prev is not None:
            while lh < prev - 180.0:
                lh += 360.0
            while lh > prev + 180.0:
                lh -= 360.0
        prev = lh
        pts.append((lh, h))
    _UCS_TABLES.update(lut=lut, s_max=smax, pts=pts)
    return _UCS_TABLES


def _ucs_hue_rad(hue_lch):
    """横轴 CIE LCh 色相角（度）→ 渲染用的 dt UCS 色相角（弧度）。"""
    d = _ucs_tables()
    h = float(hue_lch) % 360.0
    pts = d['pts']
    h0 = pts[0][0]
    h1 = pts[-1][0]
    while h < h0:
        h += 360.0
    while h > h1:
        h -= 360.0
    lo, hi = 0, len(pts) - 1
    while hi - lo > 1:
        mid = (lo + hi) // 2
        if pts[mid][0] <= h:
            lo = mid
        else:
            hi = mid
    (xa, ha), (xb, hb) = pts[lo], pts[hi]
    t = 0.0 if xb == xa else (h - xa) / (xb - xa)
    return math.radians(ha + (hb - ha) * t)


def strip_bg_rgb(kind, hue, y):
    """长条底图在 (LCh 色相角 hue, 纵向 y) 的 sRGB 颜色（0…1）；y=0 底边、1 顶边。

    照 darktable _init_graph_backgrounds()：色相条斜向彩虹、饱和度条竖向
    灰→彩、明度条竖向黑→亮。
    """
    hue = float(hue) % 360.0
    y = max(0.0, min(1.0, float(y)))
    d = _ucs_tables()
    if kind == 'h':
        hh = hue - (y - 0.5) * 360.0
        return _ucs_hsb_to_rgb(_ucs_hue_rad(hh), d['s_max'], _UCS_BRIGHT,
                               d['lut'])
    if kind == 's':
        return _ucs_hsb_to_rgb(_ucs_hue_rad(hue), d['s_max'] * y,
                               _UCS_BRIGHT, d['lut'])
    return _ucs_hsb_to_rgb(_ucs_hue_rad(hue), d['s_max'],
                           _UCS_BRIGHT_TOP * y, d['lut'])
