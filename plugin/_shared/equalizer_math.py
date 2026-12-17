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
