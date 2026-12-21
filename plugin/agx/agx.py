#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""===========================================================================
 SuperMrWang · AgX 色调映射 —— GIMP 3 Python 插件
 ---------------------------------------------------------------------------
 purpose   把 Blender / darktable AgX 风格的场景色调映射做成 GIMP 的非破坏
           性活滤镜：原色内缩 → 对数曝光 + S 型曲线（toe / 线性段 /
           shoulder）→ 饱和度 / 保留色相 → 原色外扩。高光平滑褪色，不会
           出现逐通道曲线常见的「原色硬偏」（Notorious 6）。
           An AgX-inspired tone mapper (after Blender's AgX and darktable's
           AgX module) attached as a live, re-editable GIMP filter.
 menu      SuperMrWang → Color/Look → AgX → AgX（UI）…
 usage     选一个栅格图层 → 菜单项。四个预设（AgX Base / Punchy / Smooth /
           Neutral）一键起步；滑块调曝光、对比度、白点 / 黑点 EV、饱和度、
           保留色相、原色内缩、强度；上方曲线图画的是当前参数下真实的
           色调曲线。打开期间主画布实时变，应用后挂成活滤镜，重开读回。
 note      1. 算子 ops/agx/agx.c（lb:agx）：输入感知 sRGB → 线性 → 乘
              2^exposure → 乘内缩矩阵（Blender AgX Log inset，按 primaries
              插值）→ 逐通道 log2 曝光归一 → 缩放 sigmoid 曲线 → 饱和度 →
              pow(·, 2.2) → 混回内缩时的色相 → 乘外套矩阵（内缩之逆）→
              sRGB 编码 → 按 strength 混合。alpha 不动。
           2. 曲线公式在 C（ops/agx/agx.c）与这里（_curve_params /
              curve_at / eval_pixel）各一份，回归里真像素对拍 ≤3 码。
           3. 状态串：`a1 exposure white_ev black_ev contrast toe_power
              shoulder_power saturation preserve_hue primaries strength`，
              非交互模式用它写参数；toe / shoulder power 不进对话框，但
              随状态串与活滤镜保留。
 license   GPL-3.0-or-later，见工程根目录 LICENSE
 ==========================================================================="""

import math as _math
import os as _os
import sys as _sys

import gi
gi.require_version('Gimp', '3.0')
from gi.repository import Gimp, GLib, GObject

import cairo                                    # noqa: E402

_here = _os.path.dirname(_os.path.abspath(__file__))
for _cand in (_os.path.join(_here, '_shared'),
              _os.path.normpath(_os.path.join(_here, '..', '_shared'))):
    if _os.path.isdir(_cand) and _cand not in _sys.path:
        _sys.path.append(_cand)

try:
    from lb_i18n import _                       # noqa: F811
except Exception:
    def _(message):
        return GLib.dgettext(None, message)

import lb_style as ST                           # noqa: E402
import live_canvas as LC                        # noqa: E402


# ---- 常量 -------------------------------------------------------------------

OP = 'lb:agx'
PROC_NAME = 'lb-plugin-agx'

OUTPUT_FILTER = 'filter'
OUTPUT_REPLACE = 'replace'

DRAG_DEBOUNCE = 45
FULL_DELAY = 220

ROW_W = 430
CURVE_H = 168

EPS = 1e-6
MIDGRAY = 0.18
GAMMA = 2.2
PIVOT_OUT = 0.18

# Blender AgX Log 的 inset 矩阵（行序，行和恒为 1）——与 ops/agx/agx.c 同值
AGX_INSET = (
    (0.856627153315983, 0.0951212405381588, 0.0482516061458583),
    (0.137318972929847, 0.761241990602591,  0.101439036467562),
    (0.11189821299995,  0.0767994186031903, 0.811302368396859),
)

PARAM_KEYS = ('exposure', 'white_ev', 'black_ev', 'contrast',
              'toe_power', 'shoulder_power', 'saturation',
              'preserve_hue', 'primaries', 'strength')

# 状态键 → 算子属性名（GEGL 的带连字符属性名；GObject 也认下划线）
PROP_OF = {
    'exposure': 'exposure',
    'white_ev': 'white-ev',
    'black_ev': 'black-ev',
    'contrast': 'contrast',
    'toe_power': 'toe-power',
    'shoulder_power': 'shoulder-power',
    'saturation': 'saturation',
    'preserve_hue': 'preserve-hue',
    'primaries': 'primaries',
    'strength': 'strength',
}

BOUNDS = {
    'exposure': (-6.0, 6.0),
    'white_ev': (0.5, 10.0),
    'black_ev': (-16.0, -0.5),
    'contrast': (0.5, 10.0),
    'toe_power': (0.5, 8.0),
    'shoulder_power': (0.5, 8.0),
    'saturation': (0.0, 3.0),
    'preserve_hue': (0.0, 1.0),
    'primaries': (0.0, 1.0),
    'strength': (0.0, 1.0),
}

DEFAULTS = {
    'exposure': 0.0,
    'white_ev': 2.5,
    'black_ev': -8.0,
    'contrast': 2.4,
    'toe_power': 1.5,
    'shoulder_power': 1.5,
    'saturation': 1.0,
    'preserve_hue': 0.6,
    'primaries': 1.0,
    'strength': 1.0,
}

# 四个预设：只改影调 / 色彩参数，强度保持用户当前值
PRESETS = [
    ('base', 'AgX Base', {
        'exposure': 0.0, 'white_ev': 2.5, 'black_ev': -8.0,
        'contrast': 2.4, 'toe_power': 1.5, 'shoulder_power': 1.5,
        'saturation': 1.0, 'preserve_hue': 0.6, 'primaries': 1.0,
    }),
    ('punchy', 'Punchy', {
        'exposure': 0.08, 'white_ev': 2.5, 'black_ev': -8.0,
        'contrast': 3.4, 'toe_power': 1.5, 'shoulder_power': 1.5,
        'saturation': 1.15, 'preserve_hue': 0.5, 'primaries': 1.0,
    }),
    ('smooth', 'Smooth', {
        'exposure': 0.0, 'white_ev': 2.5, 'black_ev': -8.0,
        'contrast': 2.0, 'toe_power': 1.5, 'shoulder_power': 1.5,
        'saturation': 1.0, 'preserve_hue': 1.0, 'primaries': 0.35,
    }),
    ('neutral', 'Neutral', {
        'exposure': 0.0, 'white_ev': 2.5, 'black_ev': -8.0,
        'contrast': 2.6, 'toe_power': 1.5, 'shoulder_power': 1.5,
        'saturation': 1.0, 'preserve_hue': 0.0, 'primaries': 0.0,
    }),
]
PRESET_MAP = {k: params for k, _label, params in PRESETS}


# ---- 状态 -------------------------------------------------------------------

def _clampf(x, lo, hi):
    try:
        x = float(x)
    except (TypeError, ValueError):
        return lo
    if x != x:              # NaN
        return lo
    return lo if x < lo else hi if x > hi else x


def _norm_state(st):
    """把状态里每个键钳到量程（未知键忽略、缺键补默认）。"""
    out = dict(DEFAULTS)
    for k in PARAM_KEYS:
        if k in st:
            lo, hi = BOUNDS[k]
            out[k] = _clampf(st[k], lo, hi)
    return out


def blank_state():
    return dict(DEFAULTS)


def format_state(st):
    """状态 → 一串文本：`a1 exposure white_ev black_ev contrast toe shoulder
    saturation preserve_hue primaries strength`。"""
    vals = ['%.6g' % float(_norm_state(st)[k]) for k in PARAM_KEYS]
    return 'a1 ' + ' '.join(vals)


def parse_state(text):
    """`format_state` 的反向。读不懂的项保持默认，越界钳位。"""
    st = blank_state()
    parts = (text or '').split()
    if len(parts) >= 1 + len(PARAM_KEYS) and parts[0] == 'a1':
        for k, tok in zip(PARAM_KEYS, parts[1:]):
            try:
                st[k] = float(tok)
            except ValueError:
                pass
    return _norm_state(st)


def read_state(cfg):
    """从滤镜 config 读状态（属性读不到 / 非数字就保留默认）。"""
    st = blank_state()
    for k in PARAM_KEYS:
        try:
            v = cfg.get_property(PROP_OF[k])
            st[k] = float(v)
        except Exception:
            pass
    return _norm_state(st)


def state_props(st):
    """状态 → {算子属性名: 值}。写滤镜与实时画布共用这一份映射。"""
    s = _norm_state(st)
    return {PROP_OF[k]: float(s[k]) for k in PARAM_KEYS}


def write_state(cfg, st):
    for key, val in state_props(st).items():
        cfg.set_property(key, val)


def is_identity(st):
    return float(st.get('strength', 1.0)) <= 1e-9


def match_preset(st):
    """状态（忽略 strength）与哪个预设一致；都不一致返回 ''。"""
    for key, _label, params in PRESETS:
        if all(abs(float(st.get(k, DEFAULTS[k])) - float(v)) <= 5e-4
               for k, v in params.items()):
            return key
    return ''


# ---- 数学内核（与 ops/agx/agx.c 逐式对应） ---------------------------------

def srgb_to_lin(c):
    c = _clampf(c, 0.0, 1.0)
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def lin_to_srgb(c):
    c = _clampf(c, 0.0, 1.0)
    return c * 12.92 if c <= 0.0031308 else 1.055 * (c ** (1.0 / 2.4)) - 0.055


def mat3_inverse(m):
    a, b, c = m[0]
    d, e, f = m[1]
    g, h, i = m[2]
    det = a * (e * i - f * h) - b * (d * i - f * g) + c * (d * h - e * g)
    if abs(det) < 1e-12:
        det = -1e-12 if det < 0 else 1e-12
    idt = 1.0 / det
    return (
        ((e * i - f * h) * idt, -(b * i - c * h) * idt, (b * f - c * e) * idt),
        (-(d * i - f * g) * idt, (a * i - c * g) * idt, -(a * f - c * d) * idt),
        ((d * h - e * g) * idt, -(a * h - b * g) * idt, (a * e - b * d) * idt),
    )


def mat3_mul_vec(m, v):
    return (m[0][0] * v[0] + m[0][1] * v[1] + m[0][2] * v[2],
            m[1][0] * v[0] + m[1][1] * v[1] + m[1][2] * v[2],
            m[2][0] * v[0] + m[2][1] * v[1] + m[2][2] * v[2])


def rgb_to_hsv(rgb):
    r = max(rgb[0], 0.0)
    g = max(rgb[1], 0.0)
    b = max(rgb[2], 0.0)
    mx = max(r, g, b)
    mn = min(r, g, b)
    d = mx - mn
    h = 0.0
    if d > EPS:
        if mx == r:
            h = (g - b) / d
        elif mx == g:
            h = 2.0 + (b - r) / d
        else:
            h = 4.0 + (r - g) / d
        h /= 6.0
        if h < 0.0:
            h += 1.0
    return (h, d / mx if mx > EPS else 0.0, mx)


def hsv_to_rgb(hsv):
    h = hsv[0] - _math.floor(hsv[0])
    s = _clampf(hsv[1], 0.0, 1.0)
    v = hsv[2]
    hh = h * 6.0
    i = int(_math.floor(hh))
    f = hh - i
    p = v * (1.0 - s)
    q = v * (1.0 - s * f)
    t = v * (1.0 - s * (1.0 - f))
    return (((v, t, p), (q, v, p), (p, v, t),
             (p, q, v), (t, p, v), (v, p, q))[i % 6])


def lerp_hue(original, processed, mix):
    d = processed - original
    d -= _math.floor(d + 0.5)
    h = original + (1.0 - mix) * d
    return h - _math.floor(h)


def _sigmoid(x, power):
    return x / (1.0 + x ** power) ** (1.0 / power)


def _scaled_sigmoid(x, scale, slope, power, tx, ty):
    return scale * _sigmoid(slope * (x - tx) / scale, power) + ty


def _calc_scale(lx, ly, tx, ty, slope, power):
    projected = max(EPS, slope * max(EPS, lx - tx))
    actual = max(EPS, ly - ty)
    base = max(EPS, actual ** (-power) - projected ** (-power))
    return min(1e9, base ** (-1.0 / power))


def curve_params(st):
    """由状态算出曲线 / 矩阵常数（与 C 的 agx_params_init 同式）。"""
    s = _norm_state(st)
    white_ev = _clampf(s['white_ev'], 0.5, 10.0)
    black_ev = _clampf(s['black_ev'], -16.0, -0.5)
    if white_ev - black_ev < 0.5:
        black_ev = white_ev - 0.5
    rng = white_ev - black_ev
    p = {
        'range': rng,
        'black_ev': black_ev,
        'exposure': s['exposure'],
        'saturation': s['saturation'],
        'preserve_hue': s['preserve_hue'],
        'strength': s['strength'],
        'pivot_x': _clampf(-black_ev / rng, EPS, 1.0 - EPS),
        'pivot_y': PIVOT_OUT ** (1.0 / GAMMA),
        'target_black': 0.0,
        'target_white': 1.0,
    }
    slope = max(0.01, _clampf(s['contrast'], 0.1, 10.0) * (rng / 16.5))
    p['slope'] = slope
    p['toe_power'] = max(0.5, s['toe_power'])
    p['toe_tx'] = p['pivot_x']
    p['toe_ty'] = p['pivot_y']
    p['toe_scale'] = -_calc_scale(1.0, 1.0 - p['target_black'],
                                  1.0 - p['toe_tx'], 1.0 - p['toe_ty'],
                                  slope, p['toe_power'])
    ramp = max(EPS, p['toe_ty'] - p['target_black'])
    p['need_convex_toe'] = (ramp / p['toe_tx']) > slope
    p['toe_fb_power'] = slope * p['toe_tx'] / ramp
    p['toe_fb_coef'] = ramp / (p['toe_tx'] ** p['toe_fb_power'])

    p['sh_power'] = max(0.5, s['shoulder_power'])
    p['sh_tx'] = p['pivot_x']
    p['sh_ty'] = p['pivot_y']
    p['sh_scale'] = _calc_scale(1.0, p['target_white'],
                                p['sh_tx'], p['sh_ty'], slope, p['sh_power'])
    ramp = max(EPS, p['target_white'] - p['sh_ty'])
    p['need_concave_shoulder'] = (ramp / (1.0 - p['sh_tx'])) > slope
    p['sh_fb_power'] = slope * (1.0 - p['sh_tx']) / ramp
    p['sh_fb_coef'] = ramp / ((1.0 - p['sh_tx']) ** p['sh_fb_power'])
    p['intercept'] = p['toe_ty'] - slope * p['toe_tx']

    k = _clampf(s['primaries'], 0.0, 1.0)
    m_in = tuple(tuple((1.0 if r == c else 0.0) * (1.0 - k) + k * AGX_INSET[r][c]
                       for c in range(3)) for r in range(3))
    p['m_in'] = m_in
    p['m_out'] = mat3_inverse(m_in)
    return p


def curve_at(p, x):
    """曲线：x∈0..1（对数曝光归一）→ 线性输出 0..1。"""
    x = _clampf(x, 0.0, 1.0)
    if x < p['toe_tx']:
        if p['need_convex_toe']:
            r = p['target_black'] + max(0.0, p['toe_fb_coef'] *
                                        (max(x, 0.0) ** p['toe_fb_power']))
        else:
            r = _scaled_sigmoid(x, p['toe_scale'], p['slope'], p['toe_power'],
                                p['toe_tx'], p['toe_ty'])
    elif x <= p['sh_tx']:
        r = p['slope'] * x + p['intercept']
    else:
        if p['need_concave_shoulder']:
            r = p['target_white'] - max(0.0, p['sh_fb_coef'] *
                                        (max(1.0 - x, 0.0) ** p['sh_fb_power']))
        else:
            r = _scaled_sigmoid(x, p['sh_scale'], p['slope'], p['sh_power'],
                                p['sh_tx'], p['sh_ty'])
    return _clampf(r, p['target_black'], p['target_white'])


def curve_encoded(p, x):
    """曲线的 gamma 编码纵轴值（线性输出的 1/gamma 次方），画图用。"""
    return max(0.0, curve_at(p, x)) ** (1.0 / GAMMA)


def log_encode(c, p):
    rel = max(EPS, c / MIDGRAY)
    v = (_math.log2(max(rel, 0.0)) - p['black_ev']) / p['range']
    return _clampf(v, 0.0, 1.0)


def eval_pixel(st, rgb):
    """完整像素管线（r,g,b 是 sRGB 编码 0..1），返回编码后的 (r,g,b)。"""
    p = curve_params(st) if 'pivot_x' not in st else st
    src = tuple(_clampf(c, 0.0, 1.0) for c in rgb)
    ex = 2.0 ** p['exposure']
    lin = tuple(srgb_to_lin(c) * ex for c in src)
    in3 = mat3_mul_vec(p['m_in'], lin)
    hsv0 = rgb_to_hsv(in3) if p['preserve_hue'] > 0.0 else None
    tmp = [curve_at(p, log_encode(c, p)) for c in in3]
    luma = 0.2126 * tmp[0] + 0.7152 * tmp[1] + 0.0722 * tmp[2]
    tmp = [luma + p['saturation'] * (c - luma) for c in tmp]
    tmp = [max(c, 0.0) ** GAMMA for c in tmp]
    if p['preserve_hue'] > 0.0:
        hsv1 = rgb_to_hsv(tmp)
        hsv1 = (lerp_hue(hsv0[0], hsv1[0], p['preserve_hue']), hsv1[1], hsv1[2])
        tmp = hsv_to_rgb(hsv1)
    enc = mat3_mul_vec(p['m_out'], tmp)
    out = tuple(lin_to_srgb(_clampf(c, 0.0, 1.0)) for c in enc)
    if p['strength'] <= 0.0:
        return src
    return tuple(src[k] + (out[k] - src[k]) * p['strength'] for k in range(3))


# ---- 滤镜 -------------------------------------------------------------------

def find_filter(drawable):
    try:
        for filt in drawable.get_filters():
            if filt.get_operation_name() == OP:
                return filt
    except Exception:
        pass
    return None


def load_state(drawable):
    filt = find_filter(drawable)
    if filt is None:
        return None
    try:
        return read_state(filt.get_config())
    except Exception:
        return None


def apply_state(drawable, st, output=OUTPUT_FILTER):
    filt = find_filter(drawable)
    fresh = filt is None
    if fresh:
        filt = Gimp.DrawableFilter.new(drawable, OP, _('AgX 色调映射'))
    write_state(filt.get_config(), st)
    filt.update()
    if fresh:
        drawable.append_filter(filt)
    if output == OUTPUT_REPLACE:
        drawable.merge_filter(filt)
        return None
    return filt


def default_state():
    return blank_state()


# ---- 自绘：曲线图 -----------------------------------------------------------

def _draw_curve(cr, w, h, st, fg=(0.9, 0.9, 0.9)):
    """画当前参数下的 AgX 色调曲线（x：对数曝光 0..1；y：编码输出 0..1）。"""
    if w <= 8 or h <= 8:
        return
    fr, fgg, fb = fg[0], fg[1], fg[2]
    pad_l, pad_r, pad_t, pad_b = 10.0, 10.0, 8.0, 18.0
    x0, y0 = pad_l, pad_t
    pw, ph = w - pad_l - pad_r, h - pad_t - pad_b
    if pw <= 4 or ph <= 4:
        return

    cr.set_source_rgba(fr, fgg, fb, 0.05)
    ST.round_path(cr, 0.5, 0.5, w - 1.0, h - 1.0, 7)
    cr.fill()

    # 网格：横 4 等分、纵 4 等分（编码纵轴）
    cr.set_line_width(1.0)
    for k in range(1, 4):
        cr.set_source_rgba(fr, fgg, fb, 0.08)
        yy = y0 + ph * k / 4.0
        cr.move_to(x0, yy)
        cr.line_to(x0 + pw, yy)
        cr.stroke()
        xx = x0 + pw * k / 4.0
        cr.move_to(xx, y0)
        cr.line_to(xx, y0 + ph)
        cr.stroke()

    p = curve_params(st)
    # 18% 中灰参考线（编码 0.18^(1/2.2) ≈ 0.46）
    mid = PIVOT_OUT ** (1.0 / GAMMA)
    y_mid = y0 + ph * (1.0 - mid)
    cr.set_source_rgba(fr, fgg, fb, 0.16)
    cr.set_dash([3.0, 3.0])
    cr.move_to(x0, y_mid)
    cr.line_to(x0 + pw, y_mid)
    cr.stroke()
    cr.set_dash([])

    # 曲线
    pts = []
    n = 129
    for i in range(n):
        x = i / float(n - 1)
        yy = curve_encoded(p, x)
        pts.append((x0 + x * pw, y0 + (1.0 - yy) * ph))
    cr.set_source_rgba(fr, fgg, fb, 0.92)
    cr.set_line_width(1.8)
    cr.move_to(*pts[0])
    for pt in pts[1:]:
        cr.line_to(*pt)
    cr.stroke()

    # 枢轴点
    px = x0 + p['pivot_x'] * pw
    py = y_mid
    cr.set_source_rgba(fr, fgg, fb, 0.95)
    cr.arc(px, py, 3.2, 0.0, 2.0 * _math.pi)
    cr.fill()
    cr.set_source_rgba(fr, fgg, fb, 0.35)
    cr.arc(px, py, 5.2, 0.0, 2.0 * _math.pi)
    cr.set_line_width(1.0)
    cr.stroke()

    # 文字：左右为黑 / 白点 EV，底部中间 18%
    try:
        cr.select_font_face('Sans')
        cr.set_font_size(8.5)
        cr.set_source_rgba(fr, fgg, fb, 0.55)
        lo_txt = _('黑 %+.1f EV') % p['black_ev']
        hi_txt = _('白 %+.1f EV') % (p['black_ev'] + p['range'])
        base_y = h - 5.0
        cr.move_to(x0 + 1.0, base_y)
        cr.show_text(lo_txt)
        hi_w = cr.text_extents(hi_txt).x_advance
        cr.move_to(x0 + pw - hi_w - 1.0, base_y)
        cr.show_text(hi_txt)
        mid_w = cr.text_extents('18%').x_advance
        cr.move_to(px - mid_w - 5.0, y_mid - 4.0)
        cr.show_text('18%')
    except Exception:
        pass


# ---- 对话框 -----------------------------------------------------------------

SLIDER_SPECS = [
    # key, 标签, UI lo, UI hi, 步长, 小数位, UI 缩放, 单位
    ('exposure', '曝光', -4.0, 4.0, 0.05, 2, 1.0, 'EV'),
    ('contrast', '对比度', 0.5, 8.0, 0.05, 2, 1.0, ''),
    ('white_ev', '白点', 0.5, 8.0, 0.1, 1, 1.0, 'EV'),
    ('black_ev', '黑点', -12.0, -1.0, 0.1, 1, 1.0, 'EV'),
    ('saturation', '饱和度', 0.0, 200.0, 1.0, 0, 100.0, '%'),
    ('preserve_hue', '保留色相', 0.0, 100.0, 1.0, 0, 100.0, '%'),
    ('primaries', '原色内缩', 0.0, 100.0, 1.0, 0, 100.0, '%'),
    ('strength', '强度', 0.0, 100.0, 1.0, 0, 100.0, '%'),
]


def build_dialog(procedure, config, image, drawable):
    """建对话框但不 run()：无头回归直接调 ctx 里的函数。"""
    gi.require_version('Gtk', '3.0')
    gi.require_version('Gdk', '3.0')
    from gi.repository import Gtk

    raw = config.get_property('params') or ''
    st = load_state(drawable)
    if st is None:
        st = parse_state(raw) if raw.strip() else default_state()

    cur = {'busy': False}
    sync = {'busy': False}

    ST.install_css()

    dlg = Gtk.Dialog.new()
    dlg.set_title(_('AgX 色调映射'))
    dlg.add_button(_('_Cancel'), Gtk.ResponseType.CANCEL)
    dlg.add_button(_('_Apply'), Gtk.ResponseType.OK)
    dlg.set_default_response(Gtk.ResponseType.OK)
    dlg.get_style_context().add_class('lb-dialog')
    ST._style_action_buttons(dlg, adaptive=True)

    outer = Gtk.Box.new(Gtk.Orientation.VERTICAL, 10)
    outer.set_border_width(16)
    dlg.get_content_area().add(outer)

    outer.add(ST.header("AGX", _('AgX 色调映射'),
                        _('原色内缩 → 对数曝光 + S 曲线 → 保色相 → 外扩 · 非破坏性')))

    card = ST.card(8)
    card.set_hexpand(True)
    outer.add(card)

    ctx = {'state': st, 'cur': cur, 'pending': False, 'upgrade': False,
           'live': None}

    # -- 预设 ----------------------------------------------------------------
    card.add(ST.sect(_('预设')))
    prow = Gtk.Box.new(Gtk.Orientation.HORIZONTAL, 6)
    card.add(prow)
    preset_btns = {}
    for key, label, _params in PRESETS:
        btn = Gtk.Button.new_with_label(label)
        ST.ghost(btn)
        btn.set_tooltip_text(_('把影调 / 色彩参数切到 %s 预设（强度不变）') % label)
        prow.add(btn)
        preset_btns[key] = btn

    # -- 曲线图 --------------------------------------------------------------
    card.add(ST.sect(_('色调曲线')))
    curve = Gtk.DrawingArea.new()
    curve.set_size_request(ROW_W, CURVE_H)
    curve.set_tooltip_text(_('当前参数下的真实曲线：横轴对数曝光（黑点→白点），纵轴编码输出；圆点是 18% 枢轴'))
    card.add(curve)

    def on_curve(_w, cr):
        fg = (0.85, 0.85, 0.85)
        try:
            col = curve.get_style_context().get_color(
                curve.get_state_flags())
            fg = (float(col.red), float(col.green), float(col.blue))
        except Exception:
            pass
        _draw_curve(cr, ROW_W, CURVE_H, st, fg)
        return False

    curve.connect('draw', on_curve)

    # -- 参数 ----------------------------------------------------------------
    card.add(ST.sect(_('参数')))
    scales = {}
    nums = {}
    for key, label, lo, hi, step, digits, mul, unit in SLIDER_SPECS:
        row = Gtk.Box.new(Gtk.Orientation.HORIZONTAL, 10)
        lab = Gtk.Label.new(_(label))
        lab.set_xalign(0.0)
        lab.set_size_request(62, -1)
        row.add(lab)
        sc = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, lo, hi, step)
        sc.set_draw_value(False)
        sc.set_hexpand(True)
        sc.set_size_request(170, -1)
        sc.set_value(float(st[key]) * mul)
        row.add(sc)
        nm = ST.num(lo, hi, step, float(st[key]) * mul, 6 if digits else 4)
        row.add(nm)
        if unit:
            ul = ST.label(unit, dim=True)
            ul.set_size_request(18, -1)
            row.add(ul)
        card.add(row)
        scales[key] = sc
        nums[key] = nm

    # -- 状态与重置 -----------------------------------------------------------
    foot = Gtk.Box.new(Gtk.Orientation.HORIZONTAL, 8)
    card.add(foot)
    stat_lbl = ST.label('', dim=True)
    stat_lbl.set_hexpand(True)
    foot.add(stat_lbl)

    def update_status():
        pk = match_preset(st)
        name = _('自定义')
        for k, label, _params in PRESETS:
            if k == pk:
                name = label
                break
        txt = _('%s · 对比度 %.2f · 曝光 %+.2f EV') % (
            name, float(st['contrast']), float(st['exposure']))
        if float(st['strength']) < 0.999:
            txt += _(' · 强度 %d%%') % int(round(float(st['strength']) * 100))
        stat_lbl.set_text(txt)

    def schedule():
        if ctx['pending']:
            return
        ctx['pending'] = True
        GLib.timeout_add(DRAG_DEBOUNCE, lambda: refresh())

    def full_later():
        if ctx['upgrade']:
            return False
        ctx['upgrade'] = True
        GLib.timeout_add(FULL_DELAY, lambda: refresh(full=True))
        return False

    def redraw():
        curve.queue_draw()
        update_status()

    def set_slider_ui(key, value):
        """把状态值同步到滑块 / 数值框（不触发回调）。"""
        spec = [s for s in SLIDER_SPECS if s[0] == key]
        if not spec:
            return
        _k, _l, _lo, _hi, _st, _d, mul, _u = spec[0]
        v = float(value) * mul
        sync['busy'] = True
        scales[key].set_value(v)
        nums[key].set_value(v)
        sync['busy'] = False

    def sync_all_widgets():
        for key, *_rest in SLIDER_SPECS:
            set_slider_ui(key, st[key])

    def _slider_mul(key):
        for s in SLIDER_SPECS:
            if s[0] == key:
                return s[6]
        return 1.0

    def set_param(key, value, src=None):
        if key not in BOUNDS:
            return False
        lo, hi = BOUNDS[key]
        st[key] = _clampf(value, lo, hi)
        mul = _slider_mul(key)
        sync['busy'] = True
        if src is not scales.get(key):
            scales[key].set_value(float(st[key]) * mul)
        if src is not nums.get(key):
            nums[key].set_value(float(st[key]) * mul)
        sync['busy'] = False
        redraw()
        schedule()
        return True

    def apply_preset(key):
        if key not in PRESET_MAP:
            return False
        st.update(PRESET_MAP[key])
        sync_all_widgets()
        redraw()
        schedule()
        return True

    def reset():
        st.update(blank_state())
        sync_all_widgets()
        redraw()
        schedule()

    # 滑块 / 数值框事件
    def _make_on_scale(key, mul):
        def on_scale(_s):
            if sync['busy']:
                return
            set_param(key, scales[key].get_value() / mul, src=scales[key])
            full_later()
        return on_scale

    def _make_on_num(key, mul):
        def on_num(*_a):
            if sync['busy']:
                return
            set_param(key, nums[key].get_value() / mul, src=nums[key])
            full_later()
        return on_num

    for key, _label, _lo, _hi, _step, _dig, mul, _u in SLIDER_SPECS:
        scales[key].connect('value-changed', _make_on_scale(key, mul))
        nums[key]._on_change = _make_on_num(key, mul)

    for key, btn in preset_btns.items():
        btn.connect('clicked', lambda _b, k=key: apply_preset(k))

    reset_btn = Gtk.Button.new_with_label(_('重置'))
    ST.ghost(reset_btn)
    reset_btn.set_tooltip_text(_('回到 AgX Base 默认参数（强度 100%）'))
    reset_btn.connect('clicked', lambda *_a: reset())
    foot.add(reset_btn)

    update_status()

    # -- 实时画布 -------------------------------------------------------------
    def refresh(full=False):
        ctx['pending'] = False
        if full:
            ctx['upgrade'] = False
        live = ctx['live']
        if live is not None and live.get('layer') is not None:
            try:
                LC.sync(live, state_props(st))
            except Exception as exc:
                Gimp.message('agx live: %s' % exc)
                ctx['live'] = None
        return False

    ctx['refresh'] = refresh
    ctx['live'] = LC.attach(image, drawable, OP, lambda: state_props(st))
    ctx['text'] = lambda: format_state(st)
    ctx['curve'] = curve
    ctx['scales'] = scales
    ctx['nums'] = nums
    ctx['stat_lbl'] = stat_lbl
    ctx['preset_btns'] = preset_btns
    ctx['set_param'] = set_param
    ctx['apply_preset'] = apply_preset
    ctx['reset'] = reset
    return dlg, ctx


def show_dialog(procedure, config, image, drawable):
    dlg, ctx = build_dialog(procedure, config, image, drawable)
    dlg.show_all()
    try:
        gi.require_version('GimpUi', '3.0')
        from gi.repository import GimpUi
        GimpUi.init(procedure.get_name())
        ST.window_transient(dlg, procedure.get_name())
    except Exception:
        pass
    try:
        ok = bool(dlg.run())
    finally:
        LC.end(ctx.get('live'))
        ctx['live'] = None
    text = ctx['text']()
    st = ctx['state']
    dlg.destroy()
    if not ok:
        return False, None, None
    config.set_property('params', text)
    return True, text, st


# ---- 过程注册 ---------------------------------------------------------------

class AgxPlugin(Gimp.PlugIn):

    def do_set_i18n(self, procname):
        return True, 'gegl-color-ops', None

    def do_query_procedures(self):
        return [PROC_NAME]

    def do_create_procedure(self, name):
        procedure = Gimp.ImageProcedure.new(
            self, name, Gimp.PDBProcType.PLUGIN, self.run, None)
        procedure.set_image_types('RGB*')
        procedure.set_sensitivity_mask(Gimp.ProcedureSensitivityMask.DRAWABLE)
        procedure.set_menu_label(_('AgX（UI）…'))
        procedure.set_documentation(
            _('AgX tone mapping: primaries inset, log exposure + S-curve'),
            _('Attaches lb:agx as a live, re-editable filter. Presets '
              '(AgX Base / Punchy / Smooth / Neutral), exposure, contrast, '
              'white/black EV, saturation, hue preservation, primaries '
              'insetting and strength; the curve plot shows the real tone '
              'curve for the current settings.'),
            name)
        procedure.set_attribution('SuperMrWang', 'SuperMrWang', '2026')

        procedure.add_string_argument(
            'params', _('Parameters'),
            _('State string "a1 exposure white_ev black_ev contrast '
              'toe_power shoulder_power saturation preserve_hue primaries '
              'strength"; used only when the plug-in runs non-interactively.'),
            '', GObject.ParamFlags.READWRITE)

        out = Gimp.Choice.new()
        out.add(OUTPUT_FILTER, 0, _('Live filter (re-editable)'),
                _('Attach the result as a live filter: pixels stay untouched '
                  'and re-running the dialog reads the values back'))
        out.add(OUTPUT_REPLACE, 1, _('Bake into this layer'),
                _('Write the result into the layer pixels'))
        procedure.add_choice_argument(
            'output', _('Output'), _('Where the result goes'),
            out, OUTPUT_FILTER, GObject.ParamFlags.READWRITE)

        procedure.add_menu_path(
            '<Image>/SuperMrWang/Color/Look/AgX')
        return procedure

    def run(self, procedure, run_mode, image, drawables, config, data):
        if image is None or not drawables:
            return procedure.new_return_values(
                Gimp.PDBStatusType.CALLING_ERROR,
                GLib.Error(_('No image or no layer selected')))
        drawable = drawables[0]
        try:
            if run_mode == Gimp.RunMode.INTERACTIVE:
                ok, text, st = show_dialog(
                    procedure, config, image, drawable)
                if not ok:
                    return procedure.new_return_values(
                        Gimp.PDBStatusType.CANCEL, None)
                output = config.get_property('output') or OUTPUT_FILTER
            else:
                text = config.get_property('params') or ''
                st = parse_state(text) if text.strip() else default_state()
                output = config.get_property('output') or OUTPUT_FILTER

            apply_state(drawable, st, output)
            return procedure.new_return_values(
                Gimp.PDBStatusType.SUCCESS, GLib.Error())
        except Exception as exc:
            import traceback
            traceback.print_exc()
            Gimp.message('agx: %s' % exc)
            return procedure.new_return_values(
                Gimp.PDBStatusType.EXECUTION_ERROR, GLib.Error(str(exc)))


if __name__ == '__main__':
    Gimp.main(AgxPlugin.__gtype__, _sys.argv)
