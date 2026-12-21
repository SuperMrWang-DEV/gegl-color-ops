#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""===========================================================================
 SuperMrWang · 渐变映射 —— GIMP 3 Python 插件
 ---------------------------------------------------------------------------
 purpose   给 GIMP 的「渐变映射」补一个非破坏性的版本：GIMP 自带的渐变映射
           是直接写进像素的，这个插件把 lb:gradient-map 算子挂成可重新编
           辑的活滤镜，并且直接读取 GIMP 自己的渐变列表（gradients_get_list）
           ——自带渐变、用户渐变、当前上下文渐变都能选。
           A non-destructive Gradient Map: GIMP's built-in one is destructive;
           this dialog attaches the lb:gradient-map operation as a live filter
           and reads GIMP's own gradient list directly.

 menu      SuperMrWang → Color/Look → Gradient Map → Gradient Map（UI）…

 usage     选一个栅格图层 → 菜单项。列表里挑一个渐变（每行带小色带预览），
           下面的参数：亮度来源（Rec.709 亮度 / Lab L* / RGB 平均）、插值
           （线性 / 平滑）、强度 0…100%、反转。打开期间主画布跟着实时变；
           应用后挂成活滤镜，重开对话框读回上次的渐变与参数，也可写入本层。
           渐变被采样成 64 点色标、去掉共线的中间点，直接存进算子属性
           `stops`（随 XCF 保存，不依赖渐变名字是否还在）。

 note     1. 色标串格式：`pos:r,g,b;pos:r,g,b;…`，pos 与 sRGB 编码通道都在
              0…1；与算子 ops/gradient-map 的解析逐字对应。
           2. 渐变采样用 Gradient.get_uniform_samples(64, False)，读颜色必须
              用 get_rgba_with_space()（get_rgba() 是线性光，会暗一档）。
           3. 预览条用与算子相同的色标线性插值绘制；重开时按色标反查渐变名
              （71 个渐变逐个采样比对，容差 3e-3），找不到就显示「已保存的
              色标」。
           4. 回归：tools/check_gradient_map_ui.py 守着「列表读得到、选中
              渐变写进状态」「强度 0 等于原图」「真像素与算子对拍 ≤3 码」
              「重开读回」「状态串往返」这几条。

 license   GPL-3.0-or-later，见工程根目录 LICENSE
 ==========================================================================="""

import os as _os
import sys as _sys

import gi
gi.require_version('Gimp', '3.0')
from gi.repository import Gimp, GLib, GObject

import cairo                                    # noqa: E402  自绘渐变条

_here = _os.path.dirname(_os.path.abspath(__file__))
for _cand in (_os.path.join(_here, '_shared'),
              _os.path.normpath(_os.path.join(_here, '..', '_shared'))):
    if _os.path.isdir(_cand) and _cand not in _sys.path:
        _sys.path.append(_cand)

try:
    from lb_i18n import _                       # noqa: F811
except Exception:                               # helper 不在：保持可用，只是不翻译
    def _(message):
        return GLib.dgettext(None, message)

import lb_style as ST                           # noqa: E402
import live_canvas as LC    # noqa: E402  主画布跟着选择实时变


# ---- 常量 -------------------------------------------------------------------

OP = 'lb:gradient-map'
PROC_NAME = 'lb-plugin-gradient-map'

GRAD_SAMPLES = 64       # 每个渐变采样多少点（再压缩掉共线点）
COMPACT_EPS = 1e-3      # 去掉中间色标的共线容差

OUTPUT_FILTER = 'filter'
OUTPUT_REPLACE = 'replace'

DRAG_DEBOUNCE = 45     # 拖动时的合并间隔（ms）
FULL_DELAY = 220       # 停手多久后补一张全尺寸

# 枚举值与 GEGL 属性值的对应（enum_start 里的声明顺序）
SOURCES = [
    ('luma', '亮度（Rec.709）'),
    ('lab',  'Lab L*'),
    ('avg',  'RGB 平均'),
]
INTERPS = [
    ('linear', '线性'),
    ('smooth', '平滑'),
]
SOURCE_INDEX = {key: i for i, (key, _n) in enumerate(SOURCES)}
INTERP_INDEX = {key: i for i, (key, _n) in enumerate(INTERPS)}
SOURCE_NAME = {key: name for key, name in SOURCES}
INTERP_NAME = {key: name for key, name in INTERPS}

DEFAULT_STOPS = [(0.0, 0.0, 0.0, 0.0), (1.0, 1.0, 1.0, 1.0)]

ROW_W = 420            # 卡片内控件的统一宽度
LIST_H = 172           # 渐变列表滚动区高度
PREVIEW_H = 36         # 当前渐变大预览条高度
STRIP_W = 84           # 列表每行的小预览条
STRIP_H = 18


# ---- 状态 -------------------------------------------------------------------
#
# 状态：{name, stops, source, interp, reverse, strength}
#   name     渐变名（只用于列表选中与状态文字；真正参与渲染的是 stops）
#   stops    [(pos, r, g, b), …]，pos 与 sRGB 0..1
#   source   'luma' / 'lab' / 'avg'
#   interp   'linear' / 'smooth'
#   reverse  bool
#   strength 0..1

def blank_state():
    return {
        'name': '',
        'stops': list(DEFAULT_STOPS),
        'source': 'luma',
        'interp': 'linear',
        'reverse': False,
        'strength': 1.0,
    }


# ---- 色标串 ---------------------------------------------------------------

def format_stops(stops):
    """色标列表 → 算子属性串：`0:0,0,0;1:1,1,1`。"""
    return ';'.join('%.4f:%.4f,%.4f,%.4f' % (p, r, g, b)
                    for p, r, g, b in stops)


def parse_stops(text):
    """算子属性串 → 色标列表（按位置升序，越界钳到 0..1）。读不懂的段跳过。"""
    out = []
    for part in (text or '').split(';'):
        bits = part.strip().split(':')
        if len(bits) != 2:
            continue
        try:
            pos = float(bits[0])
            rgb = [float(x) for x in bits[1].split(',')]
        except ValueError:
            continue
        if len(rgb) != 3:
            continue
        out.append((max(0.0, min(1.0, pos)),
                    max(0.0, min(1.0, rgb[0])),
                    max(0.0, min(1.0, rgb[1])),
                    max(0.0, min(1.0, rgb[2]))))
    out.sort(key=lambda s: s[0])
    return out


def compact_stops(stops, eps=COMPACT_EPS):
    """去掉落在相邻两色标线性插值上的中间点：64 点采样 → 拐点 + 两端。

    线性渐变只剩 2 个色标，复杂渐变保留真正的拐点；渲染结果误差 < eps。
    """
    if len(stops) <= 2:
        return list(stops)
    out = [stops[0]]
    for i in range(1, len(stops) - 1):
        p0, r0, g0, b0 = out[-1]
        p2, r2, g2, b2 = stops[i + 1]
        p1, r1, g1, b1 = stops[i]
        if p2 > p0:
            u = (p1 - p0) / (p2 - p0)
            err = max(abs(r0 + (r2 - r0) * u - r1),
                      abs(g0 + (g2 - g0) * u - g1),
                      abs(b0 + (b2 - b0) * u - b1))
            if err < eps:
                continue
        out.append(stops[i])
    out.append(stops[-1])
    return out


def eval_stops(stops, t, smooth=False):
    """在色标间求值（与算子 gm_eval 同一套线性 / smoothstep 插值）。"""
    t = max(0.0, min(1.0, float(t)))
    if not stops:
        return (t, t, t)
    if t <= stops[0][0]:
        return tuple(stops[0][1:4])
    if t >= stops[-1][0]:
        return tuple(stops[-1][1:4])
    for i in range(len(stops) - 1):
        p0 = stops[i][0]
        p1 = stops[i + 1][0]
        if p0 <= t <= p1:
            u = 0.0 if p1 <= p0 else (t - p0) / (p1 - p0)
            if smooth:
                u = u * u * (3.0 - 2.0 * u)
            return tuple(stops[i][k] + (stops[i + 1][k] - stops[i][k]) * u
                         for k in (1, 2, 3))
    return tuple(stops[-1][1:4])


def stops_close(a, b, eps=3e-3):
    """两份色标是否近似相等（用于重开时按色标反查渐变名）。"""
    if len(a) != len(b):
        return False
    for x, y in zip(a, b):
        if abs(x[0] - y[0]) > 1e-3:
            return False
        if max(abs(x[1] - y[1]), abs(x[2] - y[2]), abs(x[3] - y[3])) > eps:
            return False
    return True


# ---- GIMP 渐变读取 ----------------------------------------------------------

def _rgba_of(colour):
    """Gegl.Color → (r, g, b, a) sRGB 编码 0..1。

    必须用 get_rgba_with_space()：get_rgba() 是线性光，乘 255 会暗一档。
    """
    try:
        rgba = colour.get_rgba_with_space()
    except Exception:
        rgba = colour.get_rgba()
    return (float(rgba.red), float(rgba.green),
            float(rgba.blue), float(rgba.alpha))


def sample_gradient(grad, n=GRAD_SAMPLES, reverse=False):
    """Gimp.Gradient → 色标列表（sRGB 0..1，alpha 忽略，保留原图 alpha）。"""
    try:
        cols = grad.get_uniform_samples(int(n), bool(reverse))
    except Exception:
        cols = grad.get_uniform_samples(int(n))
    stops = []
    cnt = len(cols)
    for i, c in enumerate(cols):
        r, g, b, _a = _rgba_of(c)
        pos = (i / float(cnt - 1)) if cnt > 1 else 0.0
        stops.append((pos, r, g, b))
    return stops


def list_gradients():
    """GIMP 的渐变列表（自带 + 用户），按名字排序；读不到返回空表。"""
    try:
        grads = Gimp.gradients_get_list('')
    except Exception:
        grads = []
    out = []
    for g in grads or []:
        try:
            if g is not None and g.is_valid():
                out.append(g)
        except Exception:
            continue
    out.sort(key=lambda g: (g.get_name() or '').lower())
    return out


def current_gradient_name():
    try:
        g = Gimp.context_get_gradient()
        return g.get_name() if g is not None else None
    except Exception:
        return None


def gradient_stops(grad):
    """渐变 → 压缩后的色标。采样失败返回 None。"""
    try:
        stops = compact_stops(sample_gradient(grad))
    except Exception:
        return None
    return stops or None


def state_for_gradient(grad, name=None):
    st = blank_state()
    if grad is not None:
        stops = gradient_stops(grad)
        if stops:
            st['stops'] = stops
        try:
            st['name'] = name or grad.get_name()
        except Exception:
            st['name'] = name or ''
    return st


def default_state():
    """默认状态：当前上下文渐变（Gimp.context_get_gradient）；拿不到用列表第一个。"""
    name = current_gradient_name()
    grads = list_gradients()
    grad = None
    if name:
        for g in grads:
            if g.get_name() == name:
                grad = g
                break
    if grad is None and grads:
        grad = grads[0]
    return state_for_gradient(grad, name)


def match_gradient(stops, grads):
    """按色标反查渐变名：重开对话框时把列表选中项对回去。返回名字或 ''。"""
    for g in grads:
        s = gradient_stops(g)
        if s and stops_close(s, stops):
            try:
                return g.get_name()
            except Exception:
                pass
    return ''


# ---- 状态 ↔ 算子属性 --------------------------------------------------------

def _enum_nick(cfg, key, index_map, default):
    """读 enum 属性：PyGObject 可能给 nick 字符串，也可能给整数。"""
    try:
        v = cfg.get_property(key)
    except Exception:
        return default
    if isinstance(v, str):
        return v if v in index_map else default
    for nick, idx in index_map.items():
        if idx == v:
            return nick
    return default


def read_state(cfg):
    st = blank_state()
    try:
        stops = parse_stops(cfg.get_property('stops') or '')
        if stops:
            st['stops'] = stops
    except Exception:
        pass
    st['source'] = _enum_nick(cfg, 'source', SOURCE_INDEX, 'luma')
    st['interp'] = _enum_nick(cfg, 'interp', INTERP_INDEX, 'linear')
    try:
        raw = float(cfg.get_property('strength'))
        if raw == raw:
            st['strength'] = max(0.0, min(1.0, raw))
    except Exception:
        pass
    try:
        st['reverse'] = bool(cfg.get_property('reverse'))
    except Exception:
        pass
    return st


def state_props(st):
    """状态 → {算子属性名: 值}。写滤镜与实时画布共用这一份映射。"""
    # GEGL 的 property_enum 在 GIMP 3 里暴露成字符串属性（gchararray），
    # 写的就是 nick 本身；写整数会被静默忽略。
    return {
        'stops': format_stops(st['stops']),
        'source': st['source'] if st['source'] in SOURCE_INDEX else 'luma',
        'interp': st['interp'] if st['interp'] in INTERP_INDEX else 'linear',
        'reverse': bool(st['reverse']),
        'strength': max(0.0, min(1.0, float(st['strength']))),
    }


def write_state(cfg, st):
    for key, val in state_props(st).items():
        cfg.set_property(key, val)


def format_state(st):
    """状态 → 一串文本（非交互模式用）：`g luma linear 1 0|渐变名|0:0,0,0;1:1,1,1`。"""
    head = 'g %s %s %g %d' % (st['source'], st['interp'],
                              round(float(st['strength']), 4),
                              1 if st['reverse'] else 0)
    name = (st.get('name') or '').replace('|', ' ').replace('\n', ' ')
    return '%s|%s|%s' % (head, name, format_stops(st['stops']))


def parse_state(text):
    """`format_state` 的反向。读不懂的部分保持默认。"""
    st = blank_state()
    parts = (text or '').split('|')
    head = parts[0].split()
    if len(head) >= 5 and head[0] == 'g':
        if head[1] in SOURCE_INDEX:
            st['source'] = head[1]
        if head[2] in INTERP_INDEX:
            st['interp'] = head[2]
        try:
            st['strength'] = max(0.0, min(1.0, float(head[3])))
        except ValueError:
            pass
        st['reverse'] = head[4] not in ('0', 'false', 'False')
    if len(parts) >= 2:
        st['name'] = parts[1].strip()
    if len(parts) >= 3:
        stops = parse_stops(parts[2])
        if stops:
            st['stops'] = stops
    return st


def is_identity(st):
    """强度 0 = 什么都不改（回归拿它判「逐字节等于原图」）。"""
    return float(st['strength']) <= 1e-9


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
    """图层上已有滤镜 → 状态（顺带按色标反查渐变名）；没有就 None。"""
    filt = find_filter(drawable)
    if filt is None:
        return None
    try:
        st = read_state(filt.get_config())
    except Exception:
        return None
    try:
        name = match_gradient(st['stops'], list_gradients())
        if name:
            st['name'] = name
    except Exception:
        pass
    return st


def apply_state(drawable, st, output=OUTPUT_FILTER):
    filt = find_filter(drawable)
    fresh = filt is None
    if fresh:
        filt = Gimp.DrawableFilter.new(drawable, OP, _('渐变映射'))
    write_state(filt.get_config(), st)
    filt.update()
    if fresh:
        drawable.append_filter(filt)
    if output == OUTPUT_REPLACE:
        drawable.merge_filter(filt)
        return None
    return filt


# ---- 自绘：渐变条 -----------------------------------------------------------

def _draw_strip(cr, w, h, stops, radius=6):
    """把色标画成一条圆角渐变条（与算子相同的线性插值）。"""
    if w <= 1 or h <= 1:
        return
    ST.round_path(cr, 0.5, 0.5, w - 1.0, h - 1.0, radius)
    cr.clip()
    pat = cairo.LinearGradient(0, 0, w, 0)
    for pos, r, g, b in stops:
        pat.add_color_stop_rgb(max(0.0, min(1.0, float(pos))),
                               max(0.0, min(1.0, float(r))),
                               max(0.0, min(1.0, float(g))),
                               max(0.0, min(1.0, float(b))))
    cr.set_source(pat)
    cr.paint()
    cr.reset_clip()
    ST.round_path(cr, 0.5, 0.5, w - 1.0, h - 1.0, radius)
    cr.set_line_width(1.0)
    cr.set_source_rgba(0.0, 0.0, 0.0, 0.28)
    cr.stroke()


# ---- 对话框 -----------------------------------------------------------------

def build_dialog(procedure, config, image, drawable):
    """建对话框但不 run()：无头回归直接调 ctx 里的函数。"""
    gi.require_version('Gtk', '3.0')
    gi.require_version('Gdk', '3.0')
    from gi.repository import Gtk, Pango

    raw = config.get_property('params') or ''
    st = load_state(drawable)
    if st is None:
        st = parse_state(raw) if raw.strip() else default_state()
    cur = {'name': st.get('name') or '', 'busy': False}

    grads = list_gradients()
    rows = {}           # name -> (row, grad, stops)
    row_name = {}       # row -> name

    ST.install_css()

    dlg = Gtk.Dialog.new()
    dlg.set_title(_('渐变映射'))
    dlg.add_button(_('_Cancel'), Gtk.ResponseType.CANCEL)
    dlg.add_button(_('_Apply'), Gtk.ResponseType.OK)
    dlg.set_default_response(Gtk.ResponseType.OK)
    dlg.get_style_context().add_class('lb-dialog')
    ST._style_action_buttons(dlg, adaptive=True)   # 换屏跟随，边框锁住

    outer = Gtk.Box.new(Gtk.Orientation.VERTICAL, 12)
    outer.set_border_width(16)
    dlg.get_content_area().add(outer)

    outer.add(ST.header("GRADIENT MAP", _('渐变映射'),
                        _('把明度映射到 GIMP 渐变上 · 非破坏性活滤镜')))

    card = ST.card(9)
    card.set_hexpand(True)
    outer.add(card)

    ctx = {'state': st, 'cur': cur, 'pending': False,
           'upgrade': False, 'live': None, 'grads': grads}

    # -- 渐变列表 -------------------------------------------------------------
    card.add(ST.sect(_('GIMP 渐变')))

    sw = Gtk.ScrolledWindow.new()
    sw.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
    sw.set_size_request(ROW_W, LIST_H)
    sw.set_shadow_type(Gtk.ShadowType.IN)
    listbox = Gtk.ListBox.new()
    listbox.set_selection_mode(Gtk.SelectionMode.SINGLE)
    listbox.set_activate_on_single_click(True)
    sw.add(listbox)
    card.add(sw)

    for g in grads:
        try:
            name = g.get_name() or ''
        except Exception:
            continue
        stops = gradient_stops(g) or list(DEFAULT_STOPS)
        row = Gtk.ListBoxRow.new()
        box = Gtk.Box.new(Gtk.Orientation.HORIZONTAL, 8)
        box.set_border_width(3)
        strip = Gtk.DrawingArea.new()
        strip.set_size_request(STRIP_W, STRIP_H)

        def on_strip(_w, cr, _stops=stops):
            _draw_strip(cr, STRIP_W, STRIP_H, _stops, radius=4)
            return False

        strip.connect('draw', on_strip)
        box.add(strip)
        lab = Gtk.Label.new(name)
        lab.set_xalign(0.0)
        lab.set_ellipsize(Pango.EllipsizeMode.END)
        lab.set_hexpand(True)
        box.add(lab)
        row.add(box)
        listbox.add(row)
        rows[name] = (row, g, stops)
        row_name[row] = name

    # -- 当前渐变预览 ---------------------------------------------------------
    card.add(ST.sect(_('当前渐变')))
    preview = Gtk.DrawingArea.new()
    preview.set_size_request(ROW_W, PREVIEW_H)
    preview.set_tooltip_text(_('当前选中渐变按算子同一套色标插值画出的预览'))
    card.add(preview)

    def on_preview(_w, cr):
        _draw_strip(cr, ROW_W, PREVIEW_H, st['stops'], radius=8)
        return False

    preview.connect('draw', on_preview)

    # -- 参数 -----------------------------------------------------------------
    card.add(ST.sect(_('参数')))
    sync = {'busy': False}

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

    def update_status():
        name = st.get('name') or _('已保存的色标')
        txt = _('%s · %d 个色标') % (name, len(st['stops']))
        if st['strength'] < 0.999:
            txt += _(' · 强度 %d%%') % int(round(st['strength'] * 100))
        if st['reverse']:
            txt += _(' · 反转')
        stat_lbl.set_text(txt)

    # 两个下拉
    def make_combo(label, items, active):
        row = Gtk.Box.new(Gtk.Orientation.HORIZONTAL, 10)
        lab = Gtk.Label.new(label)
        lab.set_xalign(0.0)
        lab.set_size_request(60, -1)
        row.add(lab)
        combo = Gtk.ComboBoxText.new()
        for key, name in items:
            combo.append(key, _(name))
        combo.set_active_id(active)
        combo.set_hexpand(True)
        row.add(combo)
        return row, combo

    src_row, src_combo = make_combo(_('亮度来源'), SOURCES, st['source'])
    card.add(src_row)
    int_row, int_combo = make_combo(_('插值'), INTERPS, st['interp'])
    card.add(int_row)

    # 强度滑块（界面 0…100%，状态 0…1）
    srow = Gtk.Box.new(Gtk.Orientation.HORIZONTAL, 10)
    slab = Gtk.Label.new(_('强度'))
    slab.set_xalign(0.0)
    slab.set_size_request(60, -1)
    srow.add(slab)
    s_scale = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 0.0, 100.0, 1.0)
    s_scale.set_draw_value(False)
    s_scale.set_hexpand(True)
    s_scale.set_size_request(180, -1)
    s_scale.set_value(st['strength'] * 100.0)   # 重开时滑块要停在读回的位置
    srow.add(s_scale)
    s_num = ST.num(0.0, 100.0, 1.0, st['strength'] * 100.0, 4)
    srow.add(s_num)
    unit_lbl = ST.label('%', dim=True)
    unit_lbl.set_size_request(12, -1)
    srow.add(unit_lbl)
    card.add(srow)

    # 反转
    rev_chk = Gtk.CheckButton.new_with_label(_('反转（高光映射到暗端）'))
    rev_chk.set_active(bool(st['reverse']))
    card.add(rev_chk)

    # -- 状态与重置 -----------------------------------------------------------
    foot = Gtk.Box.new(Gtk.Orientation.HORIZONTAL, 8)
    card.add(foot)
    stat_lbl = ST.label('', dim=True)
    stat_lbl.set_hexpand(True)
    foot.add(stat_lbl)

    # -- 交互 -----------------------------------------------------------------
    def apply_gradient(name):
        if name not in rows:
            return False
        stops = rows[name][2]
        st['stops'] = list(stops)
        st['name'] = name
        cur['name'] = name
        update_status()
        preview.queue_draw()
        schedule()
        return True

    def on_row_selected(_lb, row):
        if cur.get('busy') or row is None:
            return
        name = row_name.get(row)
        if not name or name == cur['name']:
            return
        apply_gradient(name)

    listbox.connect('row-selected', on_row_selected)

    def select_gradient(name):
        if name not in rows:
            return False
        cur['busy'] = True
        listbox.select_row(rows[name][0])
        cur['busy'] = False
        return apply_gradient(name)

    def set_source(nick, src=None):
        if nick not in SOURCE_INDEX:
            return
        st['source'] = nick
        sync['busy'] = True
        if src is not src_combo:
            src_combo.set_active_id(nick)
        sync['busy'] = False
        schedule()

    def set_interp(nick, src=None):
        if nick not in INTERP_INDEX:
            return
        st['interp'] = nick
        sync['busy'] = True
        if src is not int_combo:
            int_combo.set_active_id(nick)
        sync['busy'] = False
        schedule()

    def set_strength(pct, src=None):
        pct = max(0.0, min(100.0, float(pct)))
        st['strength'] = pct / 100.0
        sync['busy'] = True
        if src is not s_scale:
            s_scale.set_value(pct)
        if src is not s_num:
            s_num.set_value(pct)
        sync['busy'] = False
        update_status()
        schedule()

    def set_reverse(flag, src=None):
        st['reverse'] = bool(flag)
        sync['busy'] = True
        if src is not rev_chk:
            rev_chk.set_active(bool(flag))
        sync['busy'] = False
        update_status()
        schedule()

    def on_combo(_c, which):
        if sync['busy']:
            return
        if which == 'source':
            v = src_combo.get_active_id()
            if v:
                set_source(v, src=src_combo)
        else:
            v = int_combo.get_active_id()
            if v:
                set_interp(v, src=int_combo)

    src_combo.connect('changed', on_combo, 'source')
    int_combo.connect('changed', on_combo, 'interp')

    def on_scale(_s):
        if sync['busy']:
            return
        set_strength(s_scale.get_value(), src=s_scale)
        full_later()

    def on_num(*_a):
        if sync['busy']:
            return
        set_strength(s_num.get_value(), src=s_num)
        full_later()

    s_scale.connect('value-changed', on_scale)
    s_num._on_change = on_num

    def on_reverse(_c):
        if sync['busy']:
            return
        set_reverse(rev_chk.get_active(), src=rev_chk)

    rev_chk.connect('toggled', on_reverse)

    def reset():
        d = default_state()
        st.update(d)
        cur['name'] = st.get('name') or ''
        sync['busy'] = True
        src_combo.set_active_id(st['source'])
        int_combo.set_active_id(st['interp'])
        s_scale.set_value(st['strength'] * 100.0)
        s_num.set_value(st['strength'] * 100.0)
        rev_chk.set_active(bool(st['reverse']))
        sync['busy'] = False
        cur['busy'] = True
        if cur['name'] in rows:
            listbox.select_row(rows[cur['name']][0])
        else:
            listbox.unselect_all()
        cur['busy'] = False
        update_status()
        preview.queue_draw()
        schedule()

    reset_btn = Gtk.Button.new_with_label(_('重置为当前渐变'))
    ST.ghost(reset_btn)
    reset_btn.connect('clicked', lambda *_a: reset())
    foot.add(reset_btn)

    # -- 初始选中 -------------------------------------------------------------
    if cur['name'] in rows:
        cur['busy'] = True
        listbox.select_row(rows[cur['name']][0])
        cur['busy'] = False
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
                Gimp.message('gradient map live: %s' % exc)
                ctx['live'] = None
        return False

    ctx['refresh'] = refresh
    ctx['live'] = LC.attach(image, drawable, OP, lambda: state_props(st))
    ctx['text'] = lambda: format_state(st)
    ctx['rows'] = rows
    ctx['listbox'] = listbox
    ctx['preview'] = preview
    ctx['stat_lbl'] = stat_lbl
    ctx['select_gradient'] = select_gradient
    ctx['apply_gradient'] = apply_gradient
    ctx['set_source'] = set_source
    ctx['set_interp'] = set_interp
    ctx['set_strength'] = set_strength
    ctx['set_reverse'] = set_reverse
    ctx['reset'] = reset
    ctx['src_combo'] = src_combo
    ctx['int_combo'] = int_combo
    ctx['s_scale'] = s_scale
    ctx['s_num'] = s_num
    ctx['rev_chk'] = rev_chk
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
        # 无论点应用、取消还是直接关窗，临时预览层都必须走掉
        LC.end(ctx.get('live'))
        ctx['live'] = None      # 关窗后残留的去抖不许再碰控件
    text = ctx['text']()
    st = ctx['state']
    dlg.destroy()
    if not ok:
        return False, None, None
    config.set_property('params', text)
    return True, text, st


# ---- 过程注册 ---------------------------------------------------------------

class GradientMapPlugin(Gimp.PlugIn):

    def do_set_i18n(self, procname):
        return True, 'gegl-color-ops', None

    def do_query_procedures(self):
        return [PROC_NAME]

    def do_create_procedure(self, name):
        procedure = Gimp.ImageProcedure.new(
            self, name, Gimp.PDBProcType.PLUGIN, self.run, None)
        procedure.set_image_types('RGB*')
        procedure.set_sensitivity_mask(Gimp.ProcedureSensitivityMask.DRAWABLE)
        procedure.set_menu_label(_('Gradient Map（UI）'))
        procedure.set_documentation(
            _('Gradient Map: non-destructive map through a GIMP gradient'),
            _('Reads GIMP\'s own gradient list, samples the selected gradient '
              'into colour stops and attaches lb:gradient-map as a live, '
              're-editable filter. Choose the luminance source (Rec.709, Lab '
              'L*, RGB average), interpolation, strength and reverse. The '
              'stops are stored in the filter itself, so the result survives '
              'in the XCF even if the gradient is later removed.'),
            name)
        procedure.set_attribution('SuperMrWang', 'SuperMrWang', '2026')

        procedure.add_string_argument(
            'params', _('Parameters'),
            _('State string "g luma linear 1 0|gradient name|0:0,0,0;1:1,1,1" '
              'with the source, interpolation, strength and reverse flag '
              'first, then the gradient name and the sampled colour stops; '
              'used only when the plug-in runs non-interactively.'),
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
            '<Image>/SuperMrWang/Color/Look/Gradient Map')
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
            Gimp.message('gradient map: %s' % exc)
            return procedure.new_return_values(
                Gimp.PDBStatusType.EXECUTION_ERROR, GLib.Error(str(exc)))


if __name__ == '__main__':
    Gimp.main(GradientMapPlugin.__gtype__, _sys.argv)
