#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""===========================================================================
 SuperMrWang · 色彩均衡器（darktable Color Equalizer 风格） —— GIMP 3 插件
 ---------------------------------------------------------------------------
 purpose   darktable 的 Color Equalizer：横轴是色相，三条长条上下堆叠，底图
           各画各的（对照 darktable colorequal.c：色相条斜向彩虹、饱和度条
           竖向灰→彩、明度条竖向黑→亮），每条上有 8 个等距节点，分别拖
           色相 / 饱和度 / 明度；节点
           位置滑块把 8 个节点一起左右挪，压到任意一个色相上。
           算子侧不需要新内核：lb:lch-pull 本来就是「同一个色相，三条按
           色相索引的偏移曲线分别改明度 / 彩度 / 色相」，这里只是把它包装
           成均衡器的形状，并把 8 个节点映射回三条周期曲线。
           The darktable Color Equalizer layout: three stacked strips over a
           hue-rainbow backdrop, eight equally spaced nodes per strip for
           hue / saturation / lightness, plus a node-placement slider that
           slides all eight together. The kernel is the existing
           lb:lch-pull operator — three hue-indexed offset curves for
           lightness, chroma and hue — so no new C module is needed.

 menu      SuperMrWang → Color/Hue → 色彩均衡器（UI）…

 usage     选一个栅格图层 → 菜单项。三条长条从上到下是色相 / 饱和度 / 明度：
           左键拖节点上下改值，右键点节点归零；底部「节点位置」整组平移；
           「取色」打开取色模式后用 GIMP 画布吸管点一个颜色，自动把
           「节点位置」挪到让某个节点正好压住这个色相（LCh 色相，着色指示
           线画在三条长条上）；「全部重置」清空。每次改动立刻在主画布上
           预览（临时副本层），点「应用」挂成可重新编辑的活滤镜；
           「写入本层」则合并进像素。

 note     1. 结果落在 CIE LCh(ab)（D50），不是 darktable 的 dt UCS HSB：
              色相是偏移角 ±180°、饱和度是乘性 ×0.2…×1.8、明度是加性
              ±50 L*。中性灰（C* < 6 渐入）不参与，色相噪声不会乱跳。
           2. 节点之间是周期 Fritsch–Carlson 单调三次插值，0°/360° 无缝，
              节点之间不会冒出新的峰。
           3. 状态存在图层寄生数据 + 滤镜曲线上；重开对话框读回上次数值。
              如果图层上已有曲线插件写的 lb:lch-pull 滤镜，会尝试按默认
              节点色相读回它的曲线，接着改同一个滤镜。
           4. 回归：tools/check_color_equalizer.py（纯 Python 数学）与
              tools/check_color_equalizer_gimp.py（真 GIMP 对话框 / 滤镜）。

 license   GPL-3.0-or-later，见工程根目录 LICENSE
 ==========================================================================="""

import os as _os
import sys as _sys

import gi
gi.require_version('Gimp', '3.0')
from gi.repository import Gimp, GLib, GObject  # noqa: E402

import cairo                                    # noqa: E402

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
import live_canvas as LC                        # noqa: E402
import equalizer_math as EM                     # noqa: E402


# ---- 常量 -------------------------------------------------------------------

OP = 'lb:lch-pull'
PROC_NAME = 'lb-plugin-color-equalizer'
FILTER_NAME = 'Color Equalizer'
STATE_PARASITE = 'supermrwang-color-equalizer'
_PARASITE_FLAGS = 1 | 2          # PERSISTENT | UNDOABLE

OUTPUT_FILTER = 'filter'
OUTPUT_REPLACE = 'replace'
DRAG_MS = 45
PICK_POLL_MS = 140            # 盯 GIMP 前景色（画布吸管）的轮询间隔
PICK_MIN_C = 2.0              # C* 低于这个按中性灰处理：色相不可靠，不挪节点

STRIP_W = 560
STRIP_H = 96
PAD_Y = 9.0
PAD_X = 9.0
NODE_R = 5.2

# 三条长条：内部键、标题、量程说明、值的显示格式
STRIP_SPECS = [
    ('h', _('色相'), _('−180° … +180°')),
    ('s', _('饱和度'), _('−100 … +100 %  ·  ×0.2 … ×1.8')),
    ('l', _('明度'), _('−50 … +50 L*')),
]

# 取整名字：按最近色相给节点一个可读的名字（只用于悬停 / 取色读数）。
# 角度是 CIE LCh(ab) 色相角（纯红 40.8°、黄 99.6°、绿 134.4°、蓝 301.4°），
# 不是 HSV 的 0° / 60° / 120° / 240°。
_HUE_NAMES = [
    (0.0, _('玫红')), (41.0, _('红')), (59.0, _('橙')), (98.0, _('黄')),
    (120.0, _('黄绿')), (138.0, _('绿')), (196.0, _('青')),
    (255.0, _('天蓝')), (299.0, _('蓝')), (315.0, _('紫')),
    (330.0, _('洋红')),
]


# ---- 小工具 -----------------------------------------------------------------

def _hue_name(hue):
    hue = float(hue) % 360.0
    best, bd = _('红'), 1e9
    for h, name in _HUE_NAMES:
        d = abs(((hue - h + 180.0) % 360.0) - 180.0)
        if d < bd:
            best, bd = name, d
    return best


def _fmt_value(kind, value):
    if kind == 'h':
        return '%+d°' % int(round(value))
    if kind == 's':
        return '%+d%%' % int(round(value))
    return '%+g L*' % (round(float(value) * 2.0) / 2.0)


def _hue_rgb(hue, light=68.0, chroma=58.0):
    """色相角 → 底图 / 节点用的 sRGB。轴是 LCh 色相，颜色也按 LCh 取，
    这样取色指示线、节点圆点和它代表的真实像素颜色在同一列。"""
    return EM.lch_to_rgb(light, chroma, float(hue) % 360.0)


def _hue_to_x(hue, width):
    span = max(1.0, width - 2.0 * PAD_X)
    return PAD_X + (float(hue) % 360.0) / 360.0 * span


def _x_to_hue(x, width):
    span = max(1.0, width - 2.0 * PAD_X)
    return ((float(x) - PAD_X) / span) * 360.0


def _set_font(cr, size, bold=False):
    cr.select_font_face(
        'Microsoft YaHei', cairo.FONT_SLANT_NORMAL,
        cairo.FONT_WEIGHT_BOLD if bold else cairo.FONT_WEIGHT_NORMAL)
    cr.set_font_size(size)


# 底图缓存：每个 (kind, w, h) 只画一次，拖动节点时直接贴图。
_BG_CACHE = {}
_BG_COLS = 120            # 横向色相采样列（约 4.5 px 一列，列内竖向线性渐变）
_BG_STOPS = 13            # 竖向渐变停靠点（色相条 30° 一档，正好覆盖整圈）


def _bg_surface(kind, width, height):
    """按 darktable 的规则生成一条长条的底图（缓存成 ImageSurface）。

    色相条：斜向彩虹，竖向把色相整圈转一圈；
    饱和度条：横向色相 × 竖向彩度（底边中性灰 → 顶边高彩度）；
    明度条：横向色相 × 竖向亮度（底边黑 → 顶边亮）。
    列内用竖向 LinearGradient 过渡，列与列之间按色相角 3° 左右衔接。
    """
    w = max(60, int(round(width)))
    h = max(40, int(round(height)))
    key = (kind, w, h)
    surf = _BG_CACHE.get(key)
    if surf is not None:
        return surf
    if len(_BG_CACHE) >= 12:
        _BG_CACHE.clear()
    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, w, h)
    cr = cairo.Context(surf)
    cols = max(24, min(_BG_COLS, w))
    col_w = w / float(cols)
    for i in range(cols):
        hue = _x_to_hue((i + 0.5) * col_w, w)
        grad = cairo.LinearGradient(0.0, 0.0, 0.0, float(h))
        for j in range(_BG_STOPS):
            t = j / float(_BG_STOPS - 1)          # 0 = 顶边 → 1 = 底边
            r, g, b = EM.strip_bg_rgb(kind, hue, 1.0 - t)
            grad.add_color_stop_rgb(t, r, g, b)
        cr.set_source(grad)
        cr.rectangle(i * col_w, 0.0, col_w + 1.0, float(h))
        cr.fill()
    surf.flush()
    _BG_CACHE[key] = surf
    return surf


# ---- 自绘：一条长条 ---------------------------------------------------------

def _draw_strip(cr, width, height, kind, state, active_id=None,
                hot_id=None, pick_hue=None):
    """底图（按 kind 不同）+ 网格 + 周期曲线 + 8 个节点；active/hot 是高亮节点序号。

    pick_hue 非 None 时在对应色相画一条竖直取色指示线（白线 + 黑边）。
    """
    width = max(60.0, float(width))
    height = max(40.0, float(height))

    # 圆角裁剪
    cr.save()
    ST.round_path(cr, 0.5, 0.5, width - 1.0, height - 1.0, 9.0)
    cr.clip()

    # 底图：色相斜彩虹 / 饱和度竖向灰→彩 / 明度竖向黑→亮，各画各的
    cr.set_source_surface(_bg_surface(kind, width, height), 0.0, 0.0)
    cr.paint()

    # 轻微压暗，白线才立得住
    cr.set_source_rgba(0.02, 0.02, 0.04, 0.10)
    cr.rectangle(0.0, 0.0, width, height)
    cr.fill()

    # 水平网格：中线（不动）稍亮
    for frac, alpha in ((0.25, 0.13), (0.5, 0.30), (0.75, 0.13)):
        cr.set_source_rgba(0.0, 0.0, 0.0, alpha)
        cr.set_line_width(1.0)
        cr.move_to(0.0, height * frac)
        cr.line_to(width, height * frac)
        cr.stroke()

    # 垂直网格：每个节点一列
    hs = EM.node_hues(state)
    for hue in hs:
        x = _hue_to_x(hue, width)
        cr.set_source_rgba(0.0, 0.0, 0.0, 0.16)
        cr.set_line_width(1.0)
        cr.move_to(x, 0.0)
        cr.line_to(x, height)
        cr.stroke()

    # 曲线：按像素取样，阴影 + 白色主线
    def _trace():
        steps = max(24, int(width / 2.0))
        first = True
        for k in range(steps + 1):
            x = k / float(steps) * width
            hue = _x_to_hue(x, width)
            y = EM.y_from_value(kind, EM.value_at(state, kind, hue),
                                height, PAD_Y)
            if first:
                cr.move_to(x, y)
                first = False
            else:
                cr.line_to(x, y)
        cr.set_line_join(cairo.LINE_JOIN_ROUND)
        cr.set_line_cap(cairo.LINE_CAP_ROUND)

    cr.set_source_rgba(0.0, 0.0, 0.0, 0.36)
    cr.set_line_width(4.2)
    _trace()
    cr.stroke()

    cr.set_source_rgba(1.0, 1.0, 1.0, 0.96)
    cr.set_line_width(2.2)
    _trace()
    cr.stroke()

    # 取色指示线：吸管取到的色相落在长条哪一列
    if pick_hue is not None:
        px = _hue_to_x(pick_hue, width)
        cr.set_source_rgba(0.0, 0.0, 0.0, 0.55)
        cr.set_line_width(3.6)
        cr.move_to(px, 2.0)
        cr.line_to(px, height - 2.0)
        cr.stroke()
        cr.set_source_rgba(1.0, 1.0, 1.0, 0.95)
        cr.set_line_width(1.8)
        cr.move_to(px, 2.0)
        cr.line_to(px, height - 2.0)
        cr.stroke()

    # 节点
    vals = state.get(kind) or [0.0] * EM.N_NODES
    for i, hue in enumerate(hs):
        x = _hue_to_x(hue, width)
        y = EM.y_from_value(kind, vals[i], height, PAD_Y)
        is_active = (active_id is not None and i == active_id)
        is_hot = (hot_id is not None and i == hot_id)
        r = NODE_R + (1.6 if is_active else (0.9 if is_hot else 0.0))

        cr.arc(x, y, r + 2.0, 0.0, 6.2831853)
        cr.set_source_rgba(0.0, 0.0, 0.0, 0.35)
        cr.fill()

        nr, ng, nb = _hue_rgb(hue, 74.0, 66.0)
        cr.arc(x, y, r, 0.0, 6.2831853)
        cr.set_source_rgb(nr, ng, nb)
        cr.fill_preserve()
        cr.set_source_rgba(1.0, 1.0, 1.0, 1.0 if (is_active or is_hot) else 0.88)
        cr.set_line_width(2.4 if is_active else 1.8)
        cr.stroke()

        if is_active:
            # 数值小牌：贴着节点，越界时翻到上下另一侧
            text = _fmt_value(kind, vals[i])
            _set_font(cr, 11.0, bold=True)
            ext = cr.text_extents(text)
            bw = ext.width + 14.0
            bh = 20.0
            bx = max(4.0, min(width - bw - 4.0, x - bw * 0.5))
            by = y - bh - 11.0
            if by < 3.0:
                by = y + 11.0
            ST.round_path(cr, bx, by, bw, bh, 6.0)
            cr.set_source_rgba(0.07, 0.07, 0.10, 0.86)
            cr.fill()
            cr.set_source_rgba(1.0, 1.0, 1.0, 0.96)
            cr.move_to(bx + (bw - ext.width) * 0.5 - ext.x_bearing,
                       by + bh * 0.5 + ext.height * 0.5 - 1.0)
            cr.show_text(text)

    cr.restore()

    # 外框
    ST.round_path(cr, 0.5, 0.5, width - 1.0, height - 1.0, 9.0)
    cr.set_source_rgba(0.0, 0.0, 0.0, 0.28)
    cr.set_line_width(1.0)
    cr.stroke()


# ---- 状态与滤镜 -------------------------------------------------------------

def find_filter(drawable):
    """图层上的 lb:lch-pull 滤镜（包括曲线插件建的）。"""
    try:
        for filt in drawable.get_filters():
            if filt.get_operation_name() == OP:
                return filt
    except Exception:
        pass
    return None


def _read_parasite(drawable):
    try:
        par = Gimp.Item.get_parasite(drawable, STATE_PARASITE)
    except Exception:
        return None
    if par is None:
        return None
    try:
        return bytes(par.get_data()).decode('utf-8', 'replace')
    except Exception:
        return None


def remember_state(drawable, text):
    try:
        Gimp.Item.attach_parasite(
            drawable,
            Gimp.Parasite.new(STATE_PARASITE, _PARASITE_FLAGS,
                              text.encode('utf-8')))
        return True
    except Exception:
        return False


def load_state(drawable, config=None):
    """重开对话框接着改：寄生数据 > 图层上的曲线 > 上次的参数串 > 全零。"""
    text = _read_parasite(drawable)
    if text:
        return EM.parse_state(text)
    filt = find_filter(drawable)
    if filt is not None:
        try:
            ct = filt.get_config().get_property('curves')
            if ct:
                return EM.parse_curves(ct)
        except Exception:
            pass
    if config is not None:
        try:
            p = config.get_property('params')
            if p:
                return EM.parse_state(p)
        except Exception:
            pass
    return EM.blank_state()


def apply_state(drawable, st, output=OUTPUT_FILTER):
    """把状态写进图层：挂/更新 lb:lch-pull 活滤镜，并记下状态。"""
    filt = find_filter(drawable)
    identity = EM.is_identity(st)
    if identity and filt is None:
        return None
    fresh = filt is None
    if fresh:
        filt = Gimp.DrawableFilter.new(drawable, OP, _(FILTER_NAME))
    props = EM.state_props(st)
    cfg = filt.get_config()
    for key, val in props.items():
        try:
            cfg.set_property(key, val)
        except Exception:
            pass
    filt.update()
    if fresh:
        drawable.append_filter(filt)
    remember_state(drawable, EM.format_state(st))
    if output == OUTPUT_REPLACE:
        drawable.merge_filter(filt)
        return None
    return filt


# ---- 对话框 -----------------------------------------------------------------

def build_dialog(procedure, config, image, drawable):
    """建对话框但不 run()：回归直接调 ctx['set_node'] / ctx['set_pos']。"""
    gi.require_version('Gtk', '3.0')
    gi.require_version('Gdk', '3.0')
    from gi.repository import Gtk, Gdk

    st = load_state(drawable, config)
    ST.install_css()

    dlg = Gtk.Dialog.new()
    dlg.set_title(_('色彩均衡器'))
    dlg.add_button(_('_Cancel'), Gtk.ResponseType.CANCEL)
    dlg.add_button(_('_Apply'), Gtk.ResponseType.OK)
    dlg.set_default_response(Gtk.ResponseType.OK)
    dlg.get_style_context().add_class('lb-dialog')
    ST._style_action_buttons(dlg, adaptive=True)

    outer = Gtk.Box.new(Gtk.Orientation.VERTICAL, 10)
    outer.set_border_width(14)
    dlg.get_content_area().add(outer)

    outer.add(ST.header(
        "EQUALIZER", _('色彩均衡器'),
        _('8 个等距节点 · 按色相调色相 / 饱和度 / 明度')))

    card = ST.card(10)
    card.set_hexpand(True)
    outer.add(card)

    ctx = {'state': st, 'pending': False, 'live': None, 'strips': {}}
    pick = {'mode': False, 'fg': None, 'timer': None,
            'hue': None, 'node': None, 'chroma': None}

    def schedule():
        if ctx['pending']:
            return
        ctx['pending'] = True
        GLib.timeout_add(DRAG_MS, lambda: refresh())

    def refresh(full=False):
        ctx['pending'] = False
        live = ctx['live']
        if live is not None and live.get('layer') is not None:
            try:
                LC.sync(live, EM.state_props(st))
            except Exception as exc:
                Gimp.message('color equalizer live: %s' % exc)
                ctx['live'] = None
        return False

    # -- 三条长条 -------------------------------------------------------------
    strips = {}
    for kind, title, rng in STRIP_SPECS:
        col = Gtk.Box.new(Gtk.Orientation.VERTICAL, 4)
        cap = Gtk.Box.new(Gtk.Orientation.HORIZONTAL, 8)
        cap.add(ST.label(title, bold=True))
        cap.add(ST.label(rng, dim=True))
        state_lbl = ST.label('', dim=True)
        state_lbl.set_hexpand(True)
        state_lbl.set_xalign(1.0)
        cap.add(state_lbl)
        reset_btn = Gtk.Button.new_with_label(_('归零'))
        ST.ghost(reset_btn)
        reset_btn.set_tooltip_text(_('这一条 8 个节点全部回到 0'))
        cap.add(reset_btn)
        col.add(cap)

        area = Gtk.DrawingArea.new()
        area.set_size_request(STRIP_W, STRIP_H)
        area.set_hexpand(True)
        area.add_events(Gdk.EventMask.BUTTON_PRESS_MASK |
                        Gdk.EventMask.BUTTON_RELEASE_MASK |
                        Gdk.EventMask.POINTER_MOTION_MASK |
                        Gdk.EventMask.LEAVE_NOTIFY_MASK)
        area.set_tooltip_text(
            _('左键拖动节点改值 · 右键点节点归零'))
        col.add(area)
        card.add(col)

        sv = {'kind': kind, 'area': area, 'caption': state_lbl,
              'hot': None, 'drag': None, 'reset': reset_btn}
        strips[kind] = sv
        ctx['strips'][kind] = sv

        def _update_caption(k=kind):
            s = strips[k]
            vals = st[k]
            active = s['drag'] if s['drag'] is not None else s['hot']
            if active is None and pick['mode']:
                active = pick['node']
            if active is not None:
                hue = EM.node_hues(st)[active]
                s['caption'].set_text(
                    '%s %d°  ·  %s' % (_hue_name(hue), int(round(hue)) % 360,
                                       _fmt_value(k, vals[active])))
            else:
                n = sum(1 for v in vals if abs(v) > 1e-9)
                s['caption'].set_text(
                    _('未改动') if n == 0 else (_('%d / 8 个节点已改') % n))

        sv['update_caption'] = _update_caption

        def _on_draw(w, cr, k=kind):
            svk = strips[k]
            active = svk['drag'] if svk['drag'] is not None else svk['hot']
            if active is None and pick['mode']:
                active = pick['node']
            _draw_strip(cr, w.get_allocated_width(),
                        w.get_allocated_height(), k, st,
                        active_id=active,
                        pick_hue=pick['hue'] if pick['mode'] else None)
            return False

        def _hit(w, x):
            width = max(1.0, float(w.get_allocated_width()))
            idx, _d = EM.hit_node(st, _x_to_hue(x, width))
            # 命中阈值：横向 16 px 内
            _i, deg = EM.hit_node(st, _x_to_hue(x, width))
            px = deg / 360.0 * max(1.0, width - 2.0 * PAD_X)
            return idx if px <= 16.0 else None

        def _set_from_y(k, idx, y, h):
            st[k][idx] = EM.value_from_y(k, y, h, PAD_Y)
            strips[k]['update_caption']()
            strips[k]['area'].queue_draw()
            schedule()

        def _on_press(w, ev, k=kind):
            svk = strips[k]
            idx = _hit(w, ev.x)
            if ev.button == 3:
                if idx is not None:
                    st[k][idx] = 0.0
                    svk['update_caption']()
                    svk['area'].queue_draw()
                    schedule()
                    return True
                return False
            if ev.button != 1 or idx is None:
                return False
            svk['drag'] = idx
            svk['hot'] = None
            _set_from_y(k, idx, ev.y, w.get_allocated_height())
            return True

        def _on_move(w, ev, k=kind):
            svk = strips[k]
            if svk['drag'] is not None:
                _set_from_y(k, svk['drag'], ev.y, w.get_allocated_height())
                return True
            hot = _hit(w, ev.x)
            if hot != svk['hot']:
                svk['hot'] = hot
                svk['update_caption']()
                svk['area'].queue_draw()
            return False

        def _on_release(w, ev, k=kind):
            svk = strips[k]
            if svk['drag'] is not None:
                svk['drag'] = None
                svk['update_caption']()
                svk['area'].queue_draw()
                schedule()
                return True
            return False

        def _on_leave(w, ev, k=kind):
            svk = strips[k]
            if svk['hot'] is not None:
                svk['hot'] = None
                svk['update_caption']()
                svk['area'].queue_draw()
            return False

        def _on_reset(_b, k=kind):
            st[k] = [0.0] * EM.N_NODES
            strips[k]['hot'] = None
            strips[k]['drag'] = None
            strips[k]['update_caption']()
            strips[k]['area'].queue_draw()
            schedule()

        area.connect('draw', _on_draw)
        area.connect('button-press-event', _on_press)
        area.connect('motion-notify-event', _on_move)
        area.connect('button-release-event', _on_release)
        area.connect('leave-notify-event', _on_leave)
        reset_btn.connect('clicked', _on_reset)

    # -- 节点位置 + 全部重置 ---------------------------------------------------
    sep = Gtk.Separator.new(Gtk.Orientation.HORIZONTAL)
    card.add(sep)

    pos_row = Gtk.Box.new(Gtk.Orientation.HORIZONTAL, 10)
    card.add(pos_row)
    pos_row.add(ST.label(_('节点位置'), bold=True))

    pos_scale = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL,
                                         -EM.PLACEMENT, EM.PLACEMENT, 0.5)
    pos_scale.set_draw_value(False)
    pos_scale.set_hexpand(True)
    pos_scale.set_size_request(260, -1)
    pos_scale.set_tooltip_text(
        _('把 8 个节点一起左右平移，压到想调的色相上；数值跟着节点走'))
    try:
        pos_scale.add_mark(0.0, Gtk.PositionType.BOTTOM, None)
    except Exception:
        pass
    pos_row.add(pos_scale)

    pos_lbl = ST.label('', dim=True)
    pos_lbl.set_size_request(52, -1)
    pos_lbl.set_xalign(0.5)
    pos_row.add(pos_lbl)

    pick_btn = Gtk.ToggleButton.new_with_label(_('取色'))
    ST.ghost(pick_btn)
    pick_btn.set_tooltip_text(
        _('用 GIMP 画布吸管取一个颜色：自动把「节点位置」挪到让一个节点'
          '正好压住这个色相，并在三条长条上画出取色指示线'))
    pos_row.add(pick_btn)

    reset_all_btn = Gtk.Button.new_with_label(_('全部重置'))
    ST.ghost(reset_all_btn)
    reset_all_btn.set_tooltip_text(_('三条曲线 24 个节点全部归零，节点位置回到 0°'))
    pos_row.add(reset_all_btn)

    sync = {'busy': False}

    def update_pos_lbl():
        p = round(float(st['pos']) * 10.0) / 10.0
        if abs(p) < 1e-9:
            p = 0.0
        txt = '%+.1f' % p
        if txt.endswith('.0'):
            txt = txt[:-2]
        pos_lbl.set_text(txt + '°')

    def redraw_all():
        for sv in strips.values():
            sv['area'].queue_draw()

    def update_captions():
        for sv in strips.values():
            sv['update_caption']()

    def set_pos(val, src=None):
        try:
            val = float(val)
        except (TypeError, ValueError):
            val = 0.0
        st['pos'] = max(-EM.PLACEMENT, min(EM.PLACEMENT, val))
        if src is not pos_scale:
            sync['busy'] = True
            pos_scale.set_value(st['pos'])
            sync['busy'] = False
        update_pos_lbl()
        redraw_all()
        update_captions()
        schedule()

    def on_pos(scale):
        if sync['busy']:
            return
        set_pos(scale.get_value())

    pos_scale.connect('value-changed', on_pos)

    def reset_all():
        EM.reset_all(st)
        sync['busy'] = True
        pos_scale.set_value(st['pos'])
        sync['busy'] = False
        update_pos_lbl()
        redraw_all()
        update_captions()
        schedule()

    reset_all_btn.connect('clicked', lambda *_a: reset_all())

    # 底栏提示
    base_hint = _('拖节点改值 · 右键归零 · 拖「节点位置」整体平移 · '
                  '点「取色」自动对齐吸管色 · 应用后是图层上的活滤镜')
    hint = ST.label(base_hint, dim=True, cls='lb-hint')
    hint.set_hexpand(True)
    outer.add(hint)

    # -- 取色：GIMP 画布吸管 → LCh 色相 → 自动选节点位置 -----------------------
    def set_hint(text):
        hint.set_text(text)

    def pick_hint():
        return _('取色：用 GIMP 画布吸管点一个颜色，自动把节点位置挪到'
                 '让节点压住该色相')

    def pick_clear():
        pick['hue'] = None
        pick['node'] = None
        pick['chroma'] = None
        redraw_all()
        update_captions()
        set_hint(pick_hint() if pick['mode'] else base_hint)

    def pick_from_rgb(rgb):
        """吸管取到的 sRGB 颜色：算 LCh(ab) 色相，挪 offset 让节点压住它。"""
        try:
            r, g, b = (float(rgb[0]) / 255.0, float(rgb[1]) / 255.0,
                       float(rgb[2]) / 255.0)
        except (TypeError, ValueError, IndexError):
            return None
        lum, chroma, hue = EM.rgb_to_lch(r, g, b)
        if chroma < PICK_MIN_C:
            pick['hue'] = None
            pick['node'] = None
            pick['chroma'] = chroma
            redraw_all()
            update_captions()
            set_hint(_('取色：中性灰（C* %.1f）· 色相不可靠，节点位置未动')
                     % chroma)
            return {'hue': None, 'chroma': chroma, 'pos': st['pos'],
                    'node': None, 'neutral': True}
        pos_old = st['pos']
        pos, idx = EM.align_hue(st, hue)
        pick['hue'] = hue
        pick['chroma'] = chroma
        pick['node'] = idx
        sync['busy'] = True
        pos_scale.set_value(st['pos'])
        sync['busy'] = False
        update_pos_lbl()
        redraw_all()
        update_captions()
        schedule()
        moved = '' if abs(pos - pos_old) < 1e-9 else _('（原 %+g°）') % pos_old
        set_hint(_('取色：%s %d° · C* %.0f → 节点位置 %+g°%s，节点 %d 已对齐')
                 % (_hue_name(hue), int(round(hue)) % 360, chroma,
                    round(st['pos'] * 10.0) / 10.0, moved, idx + 1))
        return {'hue': hue, 'chroma': chroma, 'pos': st['pos'], 'node': idx,
                'neutral': False}

    def poll_fg():
        pick['timer'] = None
        if not pick['mode']:
            return False
        try:
            rgba = Gimp.context_get_foreground().get_rgba()
            key = (round(rgba.red, 4), round(rgba.green, 4),
                   round(rgba.blue, 4))
            rgb = (int(round(rgba.red * 255)), int(round(rgba.green * 255)),
                   int(round(rgba.blue * 255)))
        except Exception:
            key, rgb = None, None
        if key is not None and key != pick['fg']:
            first = pick['fg'] is None
            pick['fg'] = key
            if not first and rgb is not None:
                pick_from_rgb(rgb)
        if pick['mode']:
            pick['timer'] = GLib.timeout_add(PICK_POLL_MS, poll_fg)
        return False

    def set_pick(on):
        """取色开关：打开后盯 GIMP 前景色（画布吸管），关掉清掉指示线。"""
        on = bool(on)
        if pick['mode'] == on:
            if bool(pick_btn.get_active()) != on:
                pick_btn.set_active(on)
            return
        pick['mode'] = on
        if on:
            try:
                rgba = Gimp.context_get_foreground().get_rgba()
                pick['fg'] = (round(rgba.red, 4), round(rgba.green, 4),
                              round(rgba.blue, 4))
            except Exception:
                pick['fg'] = None
            pick['hue'] = None
            pick['node'] = None
            pick['chroma'] = None
            set_hint(pick_hint())
            if pick['timer'] is None:
                pick['timer'] = GLib.timeout_add(PICK_POLL_MS, poll_fg)
        else:
            if pick['timer'] is not None:
                try:
                    GLib.source_remove(pick['timer'])
                except Exception:
                    pass
                pick['timer'] = None
            pick['fg'] = None
            pick['hue'] = None
            pick['node'] = None
            pick['chroma'] = None
            set_hint(base_hint)
        redraw_all()
        update_captions()
        if bool(pick_btn.get_active()) != on:
            pick_btn.set_active(on)

    pick_btn.connect('toggled', lambda b: set_pick(b.get_active()))

    def on_destroy(_w):
        if pick['timer'] is not None:
            try:
                GLib.source_remove(pick['timer'])
            except Exception:
                pass
            pick['timer'] = None
        pick['mode'] = False

    dlg.connect('destroy', on_destroy)

    # -- 上下文把手 ------------------------------------------------------------
    def set_node(kind, idx, value):
        EM.set_node(st, kind, int(idx), value)
        strips[kind]['update_caption']()
        strips[kind]['area'].queue_draw()
        schedule()

    def drag_node(kind, idx, y, height=None):
        h = height if height is not None else STRIP_H
        _set = EM.value_from_y(kind, y, h, PAD_Y)
        set_node(kind, idx, _set)

    ctx['set_node'] = set_node
    ctx['set_pos'] = set_pos
    ctx['reset_all'] = reset_all
    ctx['text'] = lambda: EM.format_state(st)
    ctx['refresh'] = refresh
    ctx['set_node_from_y'] = drag_node
    ctx['pos_scale'] = pos_scale
    ctx['pos_lbl'] = pos_lbl
    ctx['hint'] = hint
    ctx['base_hint'] = base_hint
    ctx['pick'] = pick
    ctx['pick_btn'] = pick_btn
    ctx['set_pick'] = set_pick
    ctx['pick_from_rgb'] = pick_from_rgb
    ctx['pick_clear'] = pick_clear

    update_pos_lbl()
    update_captions()
    ctx['live'] = LC.attach(image, drawable, OP,
                            lambda: EM.state_props(st))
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

class ColorEqualizerPlugin(Gimp.PlugIn):

    def do_set_i18n(self, procname):
        return True, 'gegl-color-ops', None

    def do_query_procedures(self):
        return [PROC_NAME]

    def do_create_procedure(self, name):
        procedure = Gimp.ImageProcedure.new(
            self, name, Gimp.PDBProcType.PLUGIN, self.run, None)
        procedure.set_image_types('RGB*')
        procedure.set_sensitivity_mask(Gimp.ProcedureSensitivityMask.DRAWABLE)
        procedure.set_menu_label(_('色彩均衡器（UI）'))
        procedure.set_documentation(
            _('Color Equalizer: hue / saturation / lightness nodes by hue'),
            _('Eight equally spaced nodes over a hue-rainbow backdrop for '
              'hue rotation, saturation and lightness, plus a node-placement '
              'slider. Backed by lb:lch-pull; changes preview live and land '
              'as an editable layer filter.'),
            name)
        procedure.set_attribution('SuperMrWang', 'SuperMrWang', '2026')

        procedure.add_string_argument(
            'params', _('Parameters'),
            _('State string "pos=0|h=…|s=…|l=…" with eight comma-separated '
              'node values per strip; used only when the plug-in runs '
              'non-interactively.'),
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
            '<Image>/SuperMrWang/Color/Hue/Color-Equalizer')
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
                st = EM.parse_state(text)
                output = config.get_property('output') or OUTPUT_FILTER

            apply_state(drawable, st, output)
            return procedure.new_return_values(
                Gimp.PDBStatusType.SUCCESS, GLib.Error())
        except Exception as exc:
            import traceback
            traceback.print_exc()
            Gimp.message('color equalizer: %s' % exc)
            return procedure.new_return_values(
                Gimp.PDBStatusType.EXECUTION_ERROR, GLib.Error(str(exc)))


if __name__ == '__main__':
    Gimp.main(ColorEqualizerPlugin.__gtype__, _sys.argv)
