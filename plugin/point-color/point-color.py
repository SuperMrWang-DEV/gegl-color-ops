#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""===========================================================================
 SuperMrWang · 点颜色 / Point Color —— GIMP 3 Python 插件
 ---------------------------------------------------------------------------
 purpose   复刻 RAW 编辑器「点颜色」（Point Color / Color Mixer）：吸管取一个
           颜色，按 色相 / 饱和度 / 明度 三条独立范围圈出画面里同气质的一片
           颜色，只对这片颜色做 色相 / 饱和度 / 明度 偏移。做成非破坏的活
           滤镜，重开可读回。
           RAW-editor Point Color as a live, re-editable GIMP filter: pick a
           colour, select similar pixels with independent hue / saturation /
           lightness range windows, then shift hue / saturation / lightness
           only inside that selection.
 menu      SuperMrWang → Color/Grade → Point Color → 点颜色（UI）…
 usage     选一个栅格图层 → 菜单项。点色块选（或在取色器里吸）取样色；
           拖三条「范围」看选区宽窄与边缘软硬；拖「调整」看结果；上方色带
           显示「取样色 → 结果色」。打开期间主画布实时变，应用后挂成活滤镜。
 note      1. 算子 ops/point-color/point-color.c（lb:point-color）：取样色与
              像素转到 sRGB 编码域 HSL；每条轴按范围 r∈[0,100] 定外半宽
              （色相 0.5·(0.04+0.96·r/100)，饱和度 / 明度 0.04+0.96·r/100），
              内半宽 = 外半宽·(1 − 平滑度/100)，距离内满权重、外为 0、中间
              smoothstep；色相距离走环形最短差；取样色近乎灰时色相轴不参与。
              总权重三轴相乘；选中像素 HSL 里 h += shift_hue·0.005、
              s *= 1 + shift_sat/100、明度向白/黑按比例移动；按 权重×数量
              与原像素线性混合，alpha 原样。
           2. 同一套公式在 C 与这里的 Python（eval_pixel 等）各一份，
              回归里真像素对拍 ≤2 码。
           3. 状态串：`p1 sample_r sample_g sample_b range_hue range_sat
              range_light smoothness shift_hue shift_sat shift_light amount`，
              非交互模式用它写参数。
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

OP = 'lb:point-color'
PROC_NAME = 'lb-plugin-point-color'

OUTPUT_FILTER = 'filter'
OUTPUT_REPLACE = 'replace'

DRAG_DEBOUNCE = 45
FULL_DELAY = 220

ROW_W = 430
SWATCH_H = 52

PARAM_KEYS = ('sample_r', 'sample_g', 'sample_b',
              'range_hue', 'range_sat', 'range_light', 'smoothness',
              'shift_hue', 'shift_sat', 'shift_light', 'amount')

# 状态键 → 算子属性名（GEGL 的带连字符属性名）
PROP_OF = {
    'sample_r': 'sample-r',
    'sample_g': 'sample-g',
    'sample_b': 'sample-b',
    'range_hue': 'range-hue',
    'range_sat': 'range-sat',
    'range_light': 'range-light',
    'smoothness': 'smoothness',
    'shift_hue': 'shift-hue',
    'shift_sat': 'shift-sat',
    'shift_light': 'shift-light',
    'amount': 'amount',
}

BOUNDS = {
    'sample_r': (0.0, 1.0),
    'sample_g': (0.0, 1.0),
    'sample_b': (0.0, 1.0),
    'range_hue': (0.0, 100.0),
    'range_sat': (0.0, 100.0),
    'range_light': (0.0, 100.0),
    'smoothness': (0.0, 100.0),
    'shift_hue': (-100.0, 100.0),
    'shift_sat': (-100.0, 100.0),
    'shift_light': (-100.0, 100.0),
    'amount': (0.0, 1.0),
}

DEFAULTS = {
    'sample_r': 0.90,
    'sample_g': 0.35,
    'sample_b': 0.25,
    'range_hue': 30.0,
    'range_sat': 60.0,
    'range_light': 50.0,
    'smoothness': 50.0,
    'shift_hue': 0.0,
    'shift_sat': 0.0,
    'shift_light': 0.0,
    'amount': 1.0,
}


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
    """状态 → 一串文本：`p1 sample_r ... amount`。"""
    vals = ['%.6g' % float(_norm_state(st)[k]) for k in PARAM_KEYS]
    return 'p1 ' + ' '.join(vals)


def parse_state(text):
    """`format_state` 的反向。读不懂的项保持默认，越界钳位。"""
    st = blank_state()
    parts = (text or '').split()
    if len(parts) >= 1 + len(PARAM_KEYS) and parts[0] == 'p1':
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
    """三项偏移都为 0，或数量为 0 → 输出等于输入。"""
    s = _norm_state(st)
    return (float(s['amount']) <= 1e-9 or
            (abs(float(s['shift_hue'])) <= 1e-9 and
             abs(float(s['shift_sat'])) <= 1e-9 and
             abs(float(s['shift_light'])) <= 1e-9))


# ---- 数学内核（与 ops/point-color/point-color.c 逐式对应） ------------------

def rgb_to_hsl(rgb):
    r = _clampf(rgb[0], 0.0, 1.0)
    g = _clampf(rgb[1], 0.0, 1.0)
    b = _clampf(rgb[2], 0.0, 1.0)
    mx = max(r, g, b)
    mn = min(r, g, b)
    d = mx - mn
    l = 0.5 * (mx + mn)
    h = 0.0
    s = 0.0
    if d > 1e-7:
        den = 1.0 - abs(2.0 * l - 1.0)
        s = d / den if den > 1e-7 else 0.0
        if mx == r:
            h = (g - b) / d + (6.0 if g < b else 0.0)
        elif mx == g:
            h = (b - r) / d + 2.0
        else:
            h = (r - g) / d + 4.0
        h /= 6.0
    return (h, _clampf(s, 0.0, 1.0), l)


def _hue_channel(p, q, t):
    if t < 0.0:
        t += 1.0
    if t > 1.0:
        t -= 1.0
    if t < 1.0 / 6.0:
        return p + (q - p) * 6.0 * t
    if t < 0.5:
        return q
    if t < 2.0 / 3.0:
        return p + (q - p) * (2.0 / 3.0 - t) * 6.0
    return p


def hsl_to_rgb(hsl):
    h = hsl[0] - _math.floor(hsl[0])
    s = _clampf(hsl[1], 0.0, 1.0)
    l = _clampf(hsl[2], 0.0, 1.0)
    if s <= 1e-7:
        return (l, l, l)
    q = l * (1.0 + s) if l < 0.5 else l + s - l * s
    p = 2.0 * l - q
    return (_hue_channel(p, q, h + 1.0 / 3.0),
            _hue_channel(p, q, h),
            _hue_channel(p, q, h - 1.0 / 3.0))


def axis_window(d, inner, outer):
    """单轴梯形窗口：inner 内 1，outer 外 0，中间 smoothstep。"""
    if d <= inner:
        return 1.0
    if d >= outer:
        return 0.0
    t = (d - inner) / (outer - inner)
    return 1.0 - t * t * (3.0 - 2.0 * t)


def _params(st):
    s = _norm_state(st)
    shsl = rgb_to_hsl((s['sample_r'], s['sample_g'], s['sample_b']))
    soft = s['smoothness'] / 100.0
    oh = 0.5 * (0.04 + 0.96 * s['range_hue'] / 100.0)
    os_ = 0.04 + 0.96 * s['range_sat'] / 100.0
    ol = 0.04 + 0.96 * s['range_light'] / 100.0
    return {
        'hs': shsl[0], 'ss': shsl[1], 'ls': shsl[2],
        'outer_h': oh, 'inner_h': oh * (1.0 - soft),
        'outer_s': os_, 'inner_s': os_ * (1.0 - soft),
        'outer_l': ol, 'inner_l': ol * (1.0 - soft),
        'hue_shift': s['shift_hue'] * 0.005,
        'sat_scale': 1.0 + s['shift_sat'] / 100.0,
        'light': s['shift_light'] / 100.0,
        'amount': s['amount'],
        'gray_sample': shsl[1] < 0.02,
    }


def selection_weight(hsl, st):
    """HSL 颜色对当前取样 / 范围的选区权重 0..1（与 C 的 pc_weight 同式）。"""
    p = _params(st)
    dh = abs(hsl[0] - p['hs'])
    if dh > 0.5:
        dh = 1.0 - dh
    w = 1.0 if p['gray_sample'] else axis_window(dh, p['inner_h'],
                                                  p['outer_h'])
    if w <= 0.0:
        return 0.0
    ws = axis_window(abs(hsl[1] - p['ss']), p['inner_s'], p['outer_s'])
    if ws <= 0.0:
        return 0.0
    wl = axis_window(abs(hsl[2] - p['ls']), p['inner_l'], p['outer_l'])
    return w * ws * wl


def adjust_hsl(rgb, shift_hue, shift_sat, shift_light):
    """把 sRGB 颜色按 色相偏移（-100..100）/ 饱和度 / 明度（-100..100）调整。"""
    hsl = list(rgb_to_hsl(rgb))
    hsl[0] += _clampf(shift_hue, -100.0, 100.0) * 0.005
    hsl[1] = _clampf(hsl[1] * (1.0 + _clampf(shift_sat, -100.0, 100.0) / 100.0),
                     0.0, 1.0)
    light = _clampf(shift_light, -100.0, 100.0) / 100.0
    if light >= 0.0:
        hsl[2] = hsl[2] + light * (1.0 - hsl[2])
    else:
        hsl[2] = hsl[2] + light * hsl[2]
    hsl[2] = _clampf(hsl[2], 0.0, 1.0)
    return hsl_to_rgb(hsl)


def result_color(st):
    """取样色经过当前三项偏移后的结果色（界面色带用）。"""
    s = _norm_state(st)
    sample = (s['sample_r'], s['sample_g'], s['sample_b'])
    return adjust_hsl(sample, s['shift_hue'], s['shift_sat'],
                      s['shift_light'])


def eval_pixel(st, rgb):
    """单个像素的偏移结果（sRGB 0..1），与 C 的 pc_pixel 同式。"""
    s = _norm_state(st)
    src = (_clampf(rgb[0], 0.0, 1.0),
           _clampf(rgb[1], 0.0, 1.0),
           _clampf(rgb[2], 0.0, 1.0))
    if s['amount'] <= 0.0:
        return src
    w = selection_weight(rgb_to_hsl(src), s)
    k = w * s['amount']
    if k <= 0.0:
        return src
    adj = adjust_hsl(src, s['shift_hue'], s['shift_sat'], s['shift_light'])
    return tuple(_clampf(src[i] + (adj[i] - src[i]) * k, 0.0, 1.0)
                 for i in range(3))


def rgb_to_hex(rgb):
    vals = []
    for c in rgb[:3]:
        v = int(round(_clampf(c, 0.0, 1.0) * 255.0))
        vals.append('%02X' % v)
    return '#' + ''.join(vals)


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
        filt = Gimp.DrawableFilter.new(drawable, OP, _("Point Color"))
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


# ---- 自绘：取样色 → 结果色 色带 --------------------------------------------

def _draw_swatch(cr, w, h, st, fg=(0.9, 0.9, 0.9)):
    """左边取样色，右边结果色，中间箭头；块内写十六进制色值。"""
    if w <= 8 or h <= 8:
        return
    s = _norm_state(st)
    sample = (s['sample_r'], s['sample_g'], s['sample_b'])
    result = result_color(st)

    cr.set_source_rgba(fg[0], fg[1], fg[2], 0.05)
    ST.round_path(cr, 0.5, 0.5, w - 1.0, h - 1.0, 7)
    cr.fill()

    pad = 10.0
    gap = 46.0
    bw = (w - 2.0 * pad - gap) / 2.0
    bh = h - 2.0 * pad
    y = pad

    def block(x, rgb):
        cr.set_source_rgb(rgb[0], rgb[1], rgb[2])
        ST.round_path(cr, x, y, bw, bh, 5)
        cr.fill_preserve()
        cr.set_source_rgba(fg[0], fg[1], fg[2], 0.25)
        cr.set_line_width(1.0)
        cr.stroke()
        lum = 0.2126 * rgb[0] + 0.7152 * rgb[1] + 0.0722 * rgb[2]
        tc = (0.06, 0.06, 0.06) if lum > 0.55 else (0.96, 0.96, 0.96)
        try:
            cr.select_font_face('Sans')
            cr.set_font_size(9.0)
            txt = rgb_to_hex(rgb)
            ext = cr.text_extents(txt)
            cr.set_source_rgba(tc[0], tc[1], tc[2], 0.92)
            cr.move_to(x + (bw - ext.x_advance) * 0.5,
                       y + (bh + ext.height) * 0.5 - 1.0)
            cr.show_text(txt)
        except Exception:
            pass

    block(pad, sample)
    block(pad + bw + gap, result)

    # 箭头
    ax = pad + bw + gap * 0.5
    ay = y + bh * 0.5
    cr.set_source_rgba(fg[0], fg[1], fg[2], 0.55)
    cr.set_line_width(1.6)
    cr.move_to(ax - 10.0, ay)
    cr.line_to(ax + 8.0, ay)
    cr.stroke()
    cr.move_to(ax + 2.0, ay - 4.0)
    cr.line_to(ax + 9.0, ay)
    cr.line_to(ax + 2.0, ay + 4.0)
    cr.stroke()


# ---- 对话框 -----------------------------------------------------------------

SLIDER_SPECS = [
    # key, 标签, UI lo, UI hi, 步长, 小数位, UI 缩放, 单位, 分组
    ('range_hue', 'Hue range', 0.0, 100.0, 1.0, 0, 1.0, '', 'range'),
    ('range_sat', 'Saturation range', 0.0, 100.0, 1.0, 0, 1.0, '', 'range'),
    ('range_light', 'Lightness range', 0.0, 100.0, 1.0, 0, 1.0, '', 'range'),
    ('smoothness', 'Smoothness', 0.0, 100.0, 1.0, 0, 1.0, '', 'range'),
    ('shift_hue', 'Hue shift', -100.0, 100.0, 1.0, 0, 1.0, '', 'shift'),
    ('shift_sat', 'Saturation shift', -100.0, 100.0, 1.0, 0, 1.0, '', 'shift'),
    ('shift_light', 'Lightness shift', -100.0, 100.0, 1.0, 0, 1.0, '',
     'shift'),
    ('amount', 'Amount', 0.0, 100.0, 1.0, 0, 100.0, '%', 'shift'),
]


def build_dialog(procedure, config, image, drawable):
    """建对话框但不 run()：无头回归直接调 ctx 里的函数。"""
    gi.require_version('Gtk', '3.0')
    gi.require_version('Gdk', '3.0')
    from gi.repository import Gtk, Gdk

    raw = config.get_property('params') or ''
    st = load_state(drawable)
    if st is None:
        st = parse_state(raw) if raw.strip() else default_state()

    sync = {'busy': False}

    ST.install_css()

    dlg = Gtk.Dialog.new()
    dlg.set_title(_("Point Color"))
    dlg.add_button(_("_Cancel"), Gtk.ResponseType.CANCEL)
    dlg.add_button(_("_Apply"), Gtk.ResponseType.OK)
    dlg.set_default_response(Gtk.ResponseType.OK)
    dlg.get_style_context().add_class('lb-dialog')
    ST._style_action_buttons(dlg, adaptive=True)

    outer = Gtk.Box.new(Gtk.Orientation.VERTICAL, 10)
    outer.set_border_width(16)
    dlg.get_content_area().add(outer)

    outer.add(ST.header("POINT COLOR", _("Point Color"),
                        _("Pick a colour · select by H/S/L ranges · "
                          "shift inside")))

    card = ST.card(8)
    card.set_hexpand(True)
    outer.add(card)

    ctx = {'state': st, 'pending': False, 'upgrade': False, 'live': None}

    # -- 取样色 --------------------------------------------------------------
    card.add(ST.sect(_("Sample colour")))
    srow = Gtk.Box.new(Gtk.Orientation.HORIZONTAL, 10)
    card.add(srow)
    slbl = Gtk.Label.new(_("Sample colour"))
    slbl.set_xalign(0.0)
    slbl.set_size_request(62, -1)
    srow.add(slbl)
    color_btn = Gtk.ColorButton.new()
    color_btn.set_use_alpha(False)
    color_btn.set_tooltip_text(
        _("Pick a colour (the chooser has an eyedropper to sample the canvas)"))
    srow.add(color_btn)
    hex_lbl = ST.label('', dim=True)
    srow.add(hex_lbl)

    # -- 色带 ----------------------------------------------------------------
    swatch = Gtk.DrawingArea.new()
    swatch.set_size_request(ROW_W, SWATCH_H)
    swatch.set_tooltip_text(
        _("Left: sampled colour; right: that colour after the current shifts"))
    card.add(swatch)

    def on_swatch(_w, cr):
        fg = (0.85, 0.85, 0.85)
        try:
            col = swatch.get_style_context().get_color(
                swatch.get_state_flags())
            fg = (float(col.red), float(col.green), float(col.blue))
        except Exception:
            pass
        _draw_swatch(cr, ROW_W, SWATCH_H, st, fg)
        return False

    swatch.connect('draw', on_swatch)

    # -- 参数 ----------------------------------------------------------------
    scales = {}
    nums = {}
    for group, title in (('range', _("Range")), ('shift', _("Shift"))):
        card.add(ST.sect(title))
        for key, label, lo, hi, step, digits, mul, unit, grp in SLIDER_SPECS:
            if grp != group:
                continue
            row = Gtk.Box.new(Gtk.Orientation.HORIZONTAL, 10)
            lab = Gtk.Label.new(_(label))
            lab.set_xalign(0.0)
            lab.set_size_request(110, -1)
            row.add(lab)
            sc = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, lo, hi,
                                          step)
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
        s = _norm_state(st)
        sample = (s['sample_r'], s['sample_g'], s['sample_b'])
        res = result_color(s)
        txt = _("%s → %s · H%d S%d L%d") % (
            rgb_to_hex(sample), rgb_to_hex(res),
            int(round(s['range_hue'])), int(round(s['range_sat'])),
            int(round(s['range_light'])))
        if is_identity(s):
            txt = _("%s · unchanged") % rgb_to_hex(sample)
        elif float(s['amount']) < 0.999:
            txt += _(" · amount %d%%") % int(round(float(s['amount']) * 100))
        stat_lbl.set_text(txt)
        hex_lbl.set_text(rgb_to_hex(sample))

    def sync_color_btn():
        rgba = Gdk.RGBA()
        rgba.red = float(st['sample_r'])
        rgba.green = float(st['sample_g'])
        rgba.blue = float(st['sample_b'])
        rgba.alpha = 1.0
        sync['busy'] = True
        try:
            color_btn.set_rgba(rgba)
        finally:
            sync['busy'] = False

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
        swatch.queue_draw()
        update_status()

    def _slider_mul(key):
        for s in SLIDER_SPECS:
            if s[0] == key:
                return s[6]
        return 1.0

    def set_slider_ui(key, value):
        """把状态值同步到滑块 / 数值框（不触发回调）。"""
        mul = _slider_mul(key)
        v = float(value) * mul
        sync['busy'] = True
        scales[key].set_value(v)
        nums[key].set_value(v)
        sync['busy'] = False

    def sync_all_widgets():
        for key, *_rest in SLIDER_SPECS:
            set_slider_ui(key, st[key])
        sync_color_btn()

    def set_param(key, value, src=None):
        if key not in BOUNDS:
            return False
        lo, hi = BOUNDS[key]
        st[key] = _clampf(value, lo, hi)
        if key in ('sample_r', 'sample_g', 'sample_b'):
            sync_color_btn()
        else:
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

    def set_sample(rgb):
        """一次写入取样色的三个分量（取色按钮 / 回归用）。"""
        st['sample_r'] = _clampf(rgb[0], 0.0, 1.0)
        st['sample_g'] = _clampf(rgb[1], 0.0, 1.0)
        st['sample_b'] = _clampf(rgb[2], 0.0, 1.0)
        sync_color_btn()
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

    for key, _label, _lo, _hi, _step, _dig, mul, _u, _g in SLIDER_SPECS:
        scales[key].connect('value-changed', _make_on_scale(key, mul))
        nums[key]._on_change = _make_on_num(key, mul)

    def on_color_set(_btn):
        if sync['busy']:
            return
        rgba = color_btn.get_rgba()
        set_sample((rgba.red, rgba.green, rgba.blue))

    color_btn.connect('color-set', on_color_set)

    reset_btn = Gtk.Button.new_with_label(_("Reset"))
    ST.ghost(reset_btn)
    reset_btn.set_tooltip_text(
        _("Back to defaults (sample red, ranges 30 / 60 / 50, smoothness 50, "
          "shifts 0, amount 100%)"))
    reset_btn.connect('clicked', lambda *_a: reset())
    foot.add(reset_btn)

    sync_color_btn()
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
                Gimp.message('point-color live: %s' % exc)
                ctx['live'] = None
        return False

    ctx['refresh'] = refresh
    ctx['live'] = LC.attach(image, drawable, OP, lambda: state_props(st))
    ctx['text'] = lambda: format_state(st)
    ctx['swatch'] = swatch
    ctx['scales'] = scales
    ctx['nums'] = nums
    ctx['stat_lbl'] = stat_lbl
    ctx['color_btn'] = color_btn
    ctx['hex_lbl'] = hex_lbl
    ctx['set_param'] = set_param
    ctx['set_sample'] = set_sample
    ctx['reset'] = reset
    ctx['result_color'] = lambda: result_color(st)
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

class PointColorPlugin(Gimp.PlugIn):

    def do_set_i18n(self, procname):
        return True, 'gegl-color-ops', None

    def do_query_procedures(self):
        return [PROC_NAME]

    def do_create_procedure(self, name):
        procedure = Gimp.ImageProcedure.new(
            self, name, Gimp.PDBProcType.PLUGIN, self.run, None)
        procedure.set_image_types('RGB*')
        procedure.set_sensitivity_mask(Gimp.ProcedureSensitivityMask.DRAWABLE)
        procedure.set_menu_label(_("Point Color (UI)…"))
        procedure.set_documentation(
            _("Point Color: select colours by hue / saturation / lightness "
              "range windows around a sampled colour and shift them"),
            _("RAW-editor-style Point Color as a live, re-editable filter. "
              "Pick a sample colour, set the hue / saturation / lightness "
              "ranges and smoothness, then shift hue, saturation and "
              "lightness only inside the selection; the swatch shows "
              "sample → result and the canvas updates live."),
            name)
        procedure.set_attribution('SuperMrWang', 'SuperMrWang', '2026')

        procedure.add_string_argument(
            'params', _("Parameters"),
            _("State string \"p1 sample_r sample_g sample_b range_hue "
              "range_sat range_light smoothness shift_hue shift_sat "
              "shift_light amount\"; used only when the plug-in runs "
              "non-interactively."),
            '', GObject.ParamFlags.READWRITE)

        out = Gimp.Choice.new()
        out.add(OUTPUT_FILTER, 0, _("Live filter (re-editable)"),
                _("Attach the result as a live filter: pixels stay untouched "
                  "and re-running the dialog reads the values back"))
        out.add(OUTPUT_REPLACE, 1, _("Bake into this layer"),
                _("Write the result into the layer pixels"))
        procedure.add_choice_argument(
            'output', _("Output"), _("Where the result goes"),
            out, OUTPUT_FILTER, GObject.ParamFlags.READWRITE)

        procedure.add_menu_path(
            '<Image>/SuperMrWang/Color/Grade/Point Color')
        return procedure

    def run(self, procedure, run_mode, image, drawables, config, data):
        if image is None or not drawables:
            return procedure.new_return_values(
                Gimp.PDBStatusType.CALLING_ERROR,
                GLib.Error(_("No image or no layer selected")))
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
            Gimp.message('point-color: %s' % exc)
            return procedure.new_return_values(
                Gimp.PDBStatusType.EXECUTION_ERROR, GLib.Error(str(exc)))


if __name__ == '__main__':
    Gimp.main(PointColorPlugin.__gtype__, _sys.argv)
