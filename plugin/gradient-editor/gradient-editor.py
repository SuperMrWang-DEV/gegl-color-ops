#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""===========================================================================
 SuperMrWang · 渐变编辑器 —— GIMP 3 Python 插件
 ---------------------------------------------------------------------------
 purpose   GIMP 自带的渐变编辑器（停靠对话框里点「新建」再拖色标）实在难用。
           这支插件照 Photoshop 的「渐变编辑器」做了一套独立的渐变编辑窗口：
             · 下方一排颜色标：单击渐变色带下半直接加一个，按住拖动改位置，
               双击打开取色器，右键 / Delete 删除
             · 上方一排不透明度标：单击色带上半加一个，拖动改位置，
               选中后在下面拖「不透明度」滑块
             · 顶部大预览条（棋盘格衬底，半透明渐变看得见）
             · 从 GIMP 自带的渐变列表载入一条当起点，或者按当前前景色/背景色
               新建；「反转」
             · 「保存到 GIMP 渐变列表」：写进用户渐变目录
               (<GIMP 配置目录>/gradients/<名字>.ggr) 的原生 GIMP Gradient
               文件，调 Gimp.gradients_refresh() 刷新，并设为当前上下文渐变
               —— 之后 GIMP 自己的渐变对话框 / 渐变工具里立刻就能选到它

 menu      SuperMrWang → Tools → 渐变编辑器…

 note     1. 内核在 plugin/_shared/gradient_edit.py（纯 Python，不 import gi）：
              colors [(pos, (r,g,b))] 与 alphas [(pos, a)] 两套标，各自线性
              插值；写 .ggr 时取并集位置，每点算出 sRGB RGBA，相邻点之间
              是一段线性 RGBA 段。GIMP 的 .ggr 行格式：
              left mid right r0 g0 b0 a0 r1 g1 b1 a1 type coloring ltype rtype
           2. 同名渐变保存时先按文件里的 `Name:` 字段反查现有 .ggr（用户那批
              「无标题.ggr」的文件名和名字并不一致），找到就覆盖那个文件，
              这样才是「改原来的渐变」而不是多出一条重名的。
           3. 颜色从 GIMP 渐变采样用 get_rgba_with_space()（get_rgba() 是线性
              光）；保存后立刻刷新渐变列表并把新渐变设为当前上下文渐变。
           4. 回归：tools/check_gradient_editor_ui.py。

 license   GPL-3.0-or-later，见工程根目录 LICENSE
 ==========================================================================="""

import os as _os
import sys as _sys

import gi
gi.require_version('Gimp', '3.0')
from gi.repository import Gimp, GLib, GObject

import cairo                                    # noqa: E402  自绘渐变条与色标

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
import gradient_edit as GE                      # noqa: E402

PROC_NAME = 'lb-plugin-gradient-editor'
GRAD_SAMPLES = 64

# 画布布局（像素）
ED_W = 520
ED_H = 150
BAR_X = 26
BAR_W = ED_W - 2 * BAR_X
BAR_TOP = 46
BAR_H = 58
BAR_BOTTOM = BAR_TOP + BAR_H
COL_Y = 122             # 颜色标中心
OPA_Y = 28              # 不透明度标中心
HALF = 12.0             # 命中半径（像素）
PREVIEW_H = 42
PREVIEW_W = ED_W


# ---- 状态串 -----------------------------------------------------------------
#
# `ge1|<名称>|<颜色标>|<不透明度标>`
#   颜色标 `0:r,g,b;1:r,g,b`，不透明度标 `0:a;1:a`（位置 0..1、通道 0..1）

def format_state(doc):
    cs = ';'.join('%.4f:%.4f,%.4f,%.4f' % (p, c[0], c[1], c[2])
                  for p, c in doc.colors)
    al = ';'.join('%.4f:%.4f' % (p, a) for p, a in doc.alphas)
    name = (doc.name or '').replace('|', ' ').replace('\n', ' ')
    return 'ge1|%s|%s|%s' % (name, cs, al)


def parse_state(text):
    """状态串 → GradientDoc；读不懂的返回 None。"""
    parts = (text or '').split('|')
    if len(parts) < 4 or parts[0] != 'ge1':
        return None
    name = parts[1].strip() or GE.DEFAULT_NAME
    colors = []
    for seg in parts[2].split(';'):
        bits = seg.split(':')
        if len(bits) != 2:
            continue
        try:
            p = float(bits[0])
            rgb = [float(x) for x in bits[1].split(',')]
        except ValueError:
            continue
        if len(rgb) == 3:
            colors.append((p, tuple(rgb)))
    alphas = []
    for seg in parts[3].split(';'):
        bits = seg.split(':')
        if len(bits) != 2:
            continue
        try:
            alphas.append((float(bits[0]), float(bits[1])))
        except ValueError:
            continue
    if len(colors) < 2:
        return None
    return GE.GradientDoc(name, colors, alphas or [(0.0, 1.0), (1.0, 1.0)])


# ---- GIMP 渐变读取 ----------------------------------------------------------

def _rgba_of(colour):
    try:
        rgba = colour.get_rgba_with_space()
    except Exception:
        rgba = colour.get_rgba()
    return (float(rgba.red), float(rgba.green),
            float(rgba.blue), float(rgba.alpha))


def list_gradients():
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


def sample_rgba(grad, n=GRAD_SAMPLES):
    """Gimp.Gradient → [(pos, r, g, b, a)]（sRGB 编码值，含 alpha）。"""
    try:
        cols = grad.get_uniform_samples(int(n), False)
    except Exception:
        cols = grad.get_uniform_samples(int(n))
    cnt = len(cols)
    out = []
    for i, c in enumerate(cols):
        r, g, b, a = _rgba_of(c)
        out.append(((i / float(cnt - 1)) if cnt > 1 else 0.0, r, g, b, a))
    return out


def doc_from_gradient(grad):
    return GE.from_samples(sample_rgba(grad), name=grad.get_name())


def new_doc(name=None):
    """新渐变：当前前景色 → 当前背景色（取不到就黑白），不透明。"""
    try:
        fg = _rgba_of(Gimp.context_get_foreground())[:3]
        bg = _rgba_of(Gimp.context_get_background())[:3]
    except Exception:
        fg, bg = (0.0, 0.0, 0.0), (1.0, 1.0, 1.0)
    return GE.GradientDoc(name or _('Untitled'),
                          [(0.0, fg), (1.0, bg)],
                          [(0.0, 1.0), (1.0, 1.0)])


def gradient_dir():
    return _os.path.join(Gimp.directory(), 'gradients')


# ---- 自绘 -------------------------------------------------------------------

def _draw_checker(cr, x, y, w, h, cell=8.0, dark=0.62, light=0.80):
    cr.save()
    cr.rectangle(x, y, w, h)
    cr.clip()
    cr.set_source_rgb(light, light, light)
    cr.paint()
    cr.set_source_rgb(dark, dark, dark)
    row = 0
    yy = y
    while yy < y + h:
        col = 0
        xx = x
        while xx < x + w:
            if (row + col) % 2:
                cr.rectangle(xx, yy, cell, cell)
                cr.fill()
            col += 1
            xx += cell
        row += 1
        yy += cell
    cr.restore()


def _paint_gradient(cr, x, y, w, h, doc):
    """在 (x, y, w, h) 里铺渐变（含 alpha）；调用方负责裁剪。"""
    pat = cairo.LinearGradient(x, 0, x + w, 0)
    for p, r, g, b, a in doc.rgba_points():
        pat.add_color_stop_rgba(p, r, g, b, a)
    cr.rectangle(x, y, w, h)
    cr.set_source(pat)
    cr.fill()


def _draw_preview(cr, doc, w=PREVIEW_W, h=PREVIEW_H):
    rad = 8.0
    _draw_checker(cr, 0.0, 0.0, w, h, 8.0)
    cr.save()
    ST.round_path(cr, 0.5, 0.5, w - 1.0, h - 1.0, rad)
    cr.clip()
    _paint_gradient(cr, 0.0, 0.0, w, h, doc)
    cr.restore()
    ST.round_path(cr, 0.5, 0.5, w - 1.0, h - 1.0, rad)
    cr.set_line_width(1.0)
    cr.set_source_rgba(0.0, 0.0, 0.0, 0.30)
    cr.stroke()


def _draw_handle(cr, x, y, rgba, selected, half=6.5, checker=False):
    """画一个色标小方块：选中时外面套黑白双环（深浅主题都看得清）。"""
    r, g, b, a = rgba
    if selected:
        cr.rectangle(x - half - 3.5, y - half - 3.5,
                     2 * half + 7.0, 2 * half + 7.0)
        cr.set_line_width(4.0)
        cr.set_source_rgba(0.0, 0.0, 0.0, 0.75)
        cr.stroke()
        cr.rectangle(x - half - 3.5, y - half - 3.5,
                     2 * half + 7.0, 2 * half + 7.0)
        cr.set_line_width(1.8)
        cr.set_source_rgba(1.0, 1.0, 1.0, 0.95)
        cr.stroke()
    cr.rectangle(x - half, y - half, 2 * half, 2 * half)
    if checker:
        cr.save()
        cr.rectangle(x - half, y - half, 2 * half, 2 * half)
        cr.clip()
        _draw_checker(cr, x - half, y - half, 2 * half, 2 * half, 4.0)
        cr.rectangle(x - half, y - half, 2 * half, 2 * half)
        cr.set_source_rgba(r, g, b, a)
        cr.fill()
        cr.restore()
    else:
        cr.set_source_rgb(r, g, b)
        cr.fill()
    cr.rectangle(x - half, y - half, 2 * half, 2 * half)
    cr.set_line_width(3.0)
    cr.set_source_rgba(0.0, 0.0, 0.0, 0.80)
    cr.stroke()
    cr.rectangle(x - half, y - half, 2 * half, 2 * half)
    cr.set_line_width(1.0)
    cr.set_source_rgba(1.0, 1.0, 1.0, 0.85)
    cr.stroke()


def _draw_editor(cr, doc, sel):
    w, h = ED_W, ED_H
    cr.save()
    cr.set_operator(cairo.OPERATOR_CLEAR)
    cr.paint()
    cr.restore()
    # 色带（棋盘格 → 渐变 → 边框）
    _draw_checker(cr, BAR_X, BAR_TOP, BAR_W, BAR_H, 8.0)
    _paint_gradient(cr, BAR_X, BAR_TOP, BAR_W, BAR_H, doc)
    cr.rectangle(BAR_X, BAR_TOP, BAR_W, BAR_H)
    cr.set_line_width(1.0)
    cr.set_source_rgba(0.0, 0.0, 0.0, 0.35)
    cr.stroke()

    # 颜色标（下方）：小三角指向色带 + 色块
    sel_kind, sel_idx = (sel[0], sel[1]) if sel else (None, -1)
    for i, (p, rgb) in enumerate(doc.colors):
        x = BAR_X + p * BAR_W
        chosen = sel_kind == 'color' and sel_idx == i
        cr.move_to(x, BAR_BOTTOM + 1.0)
        cr.line_to(x - 5.0, COL_Y - 6.0)
        cr.line_to(x + 5.0, COL_Y - 6.0)
        cr.close_path()
        cr.set_source_rgb(rgb[0], rgb[1], rgb[2])
        cr.fill_preserve()
        cr.set_line_width(1.0)
        cr.set_source_rgba(0.0, 0.0, 0.0, 0.45)
        cr.stroke()
        _draw_handle(cr, x, COL_Y, (rgb[0], rgb[1], rgb[2], 1.0), chosen)

    # 不透明度标（上方）：小三角 + 棋盘格白块
    for i, (p, a) in enumerate(doc.alphas):
        x = BAR_X + p * BAR_W
        chosen = sel_kind == 'alpha' and sel_idx == i
        rgb = doc.color_at(p)
        cr.move_to(x, BAR_TOP - 1.0)
        cr.line_to(x - 5.0, OPA_Y + 6.0)
        cr.line_to(x + 5.0, OPA_Y + 6.0)
        cr.close_path()
        cr.set_source_rgb(0.95, 0.95, 0.95)
        cr.fill_preserve()
        cr.set_line_width(1.0)
        cr.set_source_rgba(0.0, 0.0, 0.0, 0.45)
        cr.stroke()
        _draw_handle(cr, x, OPA_Y, (rgb[0], rgb[1], rgb[2], a), chosen,
                     checker=True)
    return False


# ---- 对话框 -----------------------------------------------------------------

def build_dialog(config, image=None, drawable=None):
    """建对话框但不 run()：真窗口与无头回归共用同一份 ctx。"""
    gi.require_version('Gtk', '3.0')
    gi.require_version('Gdk', '3.0')
    from gi.repository import Gtk, Gdk, Pango

    raw = ''
    try:
        raw = config.get_property('params') or ''
    except Exception:
        raw = ''
    init = parse_state(raw) if raw.strip() else None
    if init is None:
        init = new_doc()
    doc = init

    cur = {'busy': False, 'saved': False}
    ctx = {'doc': doc, 'selected': ['color', len(doc.colors) - 1],
           'drag': None, 'grads': [], 'grad_names': [],
           'grad_dir': gradient_dir, 'saved_path': None}

    ST.install_css()

    dlg = Gtk.Dialog.new()
    dlg.set_title(_('渐变编辑器'))
    dlg.add_button(_('关闭'), Gtk.ResponseType.CANCEL)
    dlg.get_style_context().add_class('lb-dialog')

    outer = Gtk.Box.new(Gtk.Orientation.VERTICAL, 12)
    outer.set_border_width(16)
    dlg.get_content_area().add(outer)

    outer.add(ST.header('GRADIENT EDITOR', _('渐变编辑器'),
                        _('拖色标做渐变 · 直接存进 GIMP 原生渐变列表')))

    card = ST.card(9)
    card.set_hexpand(True)
    outer.add(card)

    # -- 名称 / 新建 ----------------------------------------------------------
    row = Gtk.Box.new(Gtk.Orientation.HORIZONTAL, 8)
    lab = ST.label(_('名称'))
    lab.set_size_request(46, -1)
    row.add(lab)
    name_entry = Gtk.Entry.new()
    name_entry.set_text(doc.name)
    name_entry.set_hexpand(True)
    name_entry.set_placeholder_text(_('渐变名字（保存时就是文件名）'))
    row.add(name_entry)
    new_btn = Gtk.Button.new_with_label(_('新建'))
    ST.ghost(new_btn)
    new_btn.set_tooltip_text(_('按当前前景色 → 背景色新建一条不透明渐变'))
    row.add(new_btn)
    rev_btn = Gtk.Button.new_with_label(_('反转'))
    ST.ghost(rev_btn)
    rev_btn.set_tooltip_text(_('把渐变左右反过来'))
    row.add(rev_btn)
    card.add(row)

    # -- 从 GIMP 渐变载入 ------------------------------------------------------
    row = Gtk.Box.new(Gtk.Orientation.HORIZONTAL, 8)
    lab = ST.label(_('载入'))
    lab.set_size_request(46, -1)
    row.add(lab)
    combo = Gtk.ComboBoxText.new()
    combo.set_hexpand(True)
    combo.set_tooltip_text(_('从 GIMP 渐变列表里挑一条当起点（采样 64 点）'))
    row.add(combo)
    card.add(row)

    # -- 预览 -----------------------------------------------------------------
    card.add(ST.sect(_('预览')))
    preview = Gtk.DrawingArea.new()
    preview.set_size_request(PREVIEW_W, PREVIEW_H)
    card.add(preview)

    # -- 可编辑色带 -----------------------------------------------------------
    card.add(ST.sect(_('色标（下方颜色 · 上方不透明度）')))
    area = Gtk.DrawingArea.new()
    area.set_size_request(ED_W, ED_H)
    area.set_can_focus(True)
    area.add_events(Gdk.EventMask.BUTTON_PRESS_MASK |
                    Gdk.EventMask.BUTTON_RELEASE_MASK |
                    Gdk.EventMask.POINTER_MOTION_MASK |
                    Gdk.EventMask.BUTTON1_MOTION_MASK |
                    Gdk.EventMask.KEY_PRESS_MASK)
    card.add(area)

    # -- 选中色标的编辑面板 ---------------------------------------------------
    panel = Gtk.Box.new(Gtk.Orientation.VERTICAL, 6)

    # 位置
    prow = Gtk.Box.new(Gtk.Orientation.HORIZONTAL, 8)
    plab = ST.label(_('位置'))
    plab.set_size_request(56, -1)
    prow.add(plab)
    pos_scale = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 0.0, 100.0, 1.0)
    pos_scale.set_draw_value(False)
    pos_scale.set_hexpand(True)
    pos_scale.set_size_request(200, -1)
    prow.add(pos_scale)
    pos_num = ST.num(0.0, 100.0, 1.0, 0.0, 4)
    prow.add(pos_num)
    ul = ST.label('%', dim=True)
    ul.set_size_request(12, -1)
    prow.add(ul)
    panel.add(prow)

    # 颜色（只对颜色标显示）
    color_row = Gtk.Box.new(Gtk.Orientation.HORIZONTAL, 8)
    clab = ST.label(_('颜色'))
    clab.set_size_request(56, -1)
    color_row.add(clab)
    c_btn = Gtk.ColorButton.new()
    c_btn.set_use_alpha(False)
    c_btn.set_title(_('选择色标颜色'))
    color_row.add(c_btn)
    hex_entry = Gtk.Entry.new()
    hex_entry.set_width_chars(9)
    hex_entry.set_max_length(9)
    hex_entry.set_tooltip_text(_('十六进制色值，如 #ff8800，回车生效'))
    color_row.add(hex_entry)

    # 不透明度（只对不透明度标显示）
    alpha_row = Gtk.Box.new(Gtk.Orientation.HORIZONTAL, 8)
    alab = ST.label(_('不透明度'))
    alab.set_size_request(56, -1)
    alpha_row.add(alab)
    a_scale = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 0.0, 100.0, 1.0)
    a_scale.set_draw_value(False)
    a_scale.set_hexpand(True)
    a_scale.set_size_request(200, -1)
    alpha_row.add(a_scale)
    a_num = ST.num(0.0, 100.0, 1.0, 100.0, 4)
    alpha_row.add(a_num)
    ul2 = ST.label('%', dim=True)
    ul2.set_size_request(12, -1)
    alpha_row.add(ul2)
    # 颜色行与不透明度行放在 Stack 里：show_all() 不会把两行同时翻出来
    stack = Gtk.Stack.new()
    stack.add_named(color_row, 'color')
    stack.add_named(alpha_row, 'alpha')
    panel.add(stack)

    # 选中信息 + 删除
    drow = Gtk.Box.new(Gtk.Orientation.HORIZONTAL, 8)
    sel_lbl = ST.label('', dim=True)
    sel_lbl.set_hexpand(True)
    drow.add(sel_lbl)
    del_btn = Gtk.Button.new_with_label(_('删除色标'))
    ST.ghost(del_btn)
    drow.add(del_btn)
    panel.add(drow)
    card.add(panel)

    hint = ST.label(
        _('点色带下半加颜色标 · 点上半加不透明度标 · 拖动改位置 · 双击颜色标改色 · 右键或 Delete 删选中'),
        dim=True)
    hint.set_line_wrap(True)
    hint.set_max_width_chars(72)
    card.add(hint)

    # -- 底栏：状态 + 保存 -----------------------------------------------------
    foot = Gtk.Box.new(Gtk.Orientation.HORIZONTAL, 8)
    status_lbl = ST.label('', dim=True)
    status_lbl.set_hexpand(True)
    status_lbl.set_ellipsize(Pango.EllipsizeMode.END)
    foot.add(status_lbl)
    save_btn = Gtk.Button.new_with_label(_('保存到 GIMP 渐变列表'))
    save_btn.get_style_context().add_class('lb-primary')
    save_btn.set_tooltip_text(_('写入 GIMP 用户渐变目录的原生 .ggr 文件并刷新渐变列表'))
    foot.add(save_btn)
    card.add(foot)

    # -- 工具 -----------------------------------------------------------------
    def set_status(text):
        status_lbl.set_text(text)

    def x_to_pos(x):
        return max(0.0, min(1.0, (float(x) - BAR_X) / float(BAR_W)))

    def pos_to_x(p):
        return BAR_X + float(p) * BAR_W

    def redraw():
        preview.queue_draw()
        area.queue_draw()

    def hit_test(x, y):
        t = x_to_pos(x)
        tol = HALF / float(BAR_W)
        if abs(y - COL_Y) <= 14.0:
            i = GE.hit_stop(doc.colors, t, tol)
            if i >= 0:
                return ('color', i)
        if abs(y - OPA_Y) <= 14.0:
            i = GE.hit_stop(doc.alphas, t, tol)
            if i >= 0:
                return ('alpha', i)
        return None

    def valid_sel():
        sel = ctx.get('selected')
        if not sel:
            return None
        kind, idx = sel[0], sel[1]
        if kind == 'color' and 0 <= idx < len(doc.colors):
            return sel
        if kind == 'alpha' and 0 <= idx < len(doc.alphas):
            return sel
        return None

    def sync_panel():
        """把选中色标的数值灌进面板控件（置灰端点、切颜色/不透明度行）。"""
        cur['busy'] = True
        sel = valid_sel()
        if sel is None:
            sel_lbl.set_text(_('点选一个色标，或点色带加一个'))
            for w in (pos_scale, pos_num, a_scale, a_num, c_btn, hex_entry,
                      del_btn):
                w.set_sensitive(False)
            stack.set_visible_child_name('color')
            cur['busy'] = False
            return
        kind, idx = sel
        if kind == 'color':
            p, rgb = doc.colors[idx]
            internal = 0 < idx < len(doc.colors) - 1
            stack.set_visible_child_name('color')
            sel_lbl.set_text(_('颜色标 %d / %d') % (idx + 1, len(doc.colors)))
            rgba = Gdk.RGBA()
            rgba.red, rgba.green, rgba.blue, rgba.alpha = (
                rgb[0], rgb[1], rgb[2], 1.0)
            c_btn.set_rgba(rgba)
            hex_entry.set_text(GE.rgb_to_hex(rgb))
            hex_entry.set_sensitive(True)
            c_btn.set_sensitive(True)
            del_btn.set_label(_('删除色标'))
            del_btn.set_sensitive(internal)
        else:
            p, a = doc.alphas[idx]
            internal = 0 < idx < len(doc.alphas) - 1
            stack.set_visible_child_name('alpha')
            sel_lbl.set_text(_('不透明度标 %d / %d') % (idx + 1, len(doc.alphas)))
            a_scale.set_value(a * 100.0)
            a_num.set_value(a * 100.0)
            a_scale.set_sensitive(True)
            a_num.set_sensitive(True)
            del_btn.set_label(_('删除不透明度标'))
            del_btn.set_sensitive(internal)
        pos_scale.set_value(p * 100.0)
        pos_num.set_value(p * 100.0)
        pos_scale.set_sensitive(bool(internal))
        pos_num.set_sensitive(bool(internal))
        cur['busy'] = False

    def set_selected(kind, idx):
        ctx['selected'] = [kind, idx]
        sync_panel()
        redraw()

    # -- 动作 -----------------------------------------------------------------
    def reverse_doc():
        doc.reverse()
        set_selected('color', 0)
        set_status(_('已反转'))

    def replace_doc(new):
        doc.name = new.name
        doc.colors = list(new.colors)
        doc.alphas = list(new.alphas)
        cur['busy'] = True
        name_entry.set_text(doc.name)
        cur['busy'] = False
        ctx['selected'] = ['color', len(doc.colors) - 1]
        sync_panel()
        redraw()

    def reset_new():
        replace_doc(new_doc())
        set_status(_('新渐变：前景色 → 背景色'))

    def refresh_gradient_list(select_name=None):
        cur['busy'] = True
        combo.remove_all()
        grads = list_gradients()
        ctx['grads'] = grads
        names = []
        for g in grads:
            try:
                names.append(g.get_name() or '')
            except Exception:
                names.append('')
        ctx['grad_names'] = names
        for i, nm in enumerate(names):
            combo.append(str(i), nm)
        if select_name and select_name in names:
            combo.set_active_id(str(names.index(select_name)))
        else:
            combo.set_active(-1)
        cur['busy'] = False

    def load_gradient_by_name(name):
        names = ctx.get('grad_names') or []
        if name not in names:
            return False
        g = ctx['grads'][names.index(name)]
        try:
            nd = doc_from_gradient(g)
        except Exception as exc:
            set_status(_('载入失败：%s') % exc)
            return False
        replace_doc(nd)
        set_status(_('已载入「%s」：%d 个颜色标 / %d 个不透明度标')
                   % (name, len(doc.colors), len(doc.alphas)))
        return True

    def delete_selected():
        sel = valid_sel()
        if sel is None:
            return False
        kind, idx = sel
        if kind == 'color':
            if not doc.remove_color(idx):
                set_status(_('两端的色标不能删除'))
                return False
            idx = min(idx, len(doc.colors) - 1)
        else:
            if not doc.remove_alpha(idx):
                set_status(_('两端的不透明度标不能删除'))
                return False
            idx = min(idx, len(doc.alphas) - 1)
        set_selected(kind, idx)
        set_status(_('已删除'))
        return True

    def set_doc_color(rgb):
        sel = valid_sel()
        if sel is None or sel[0] != 'color':
            return False
        if not doc.set_color(sel[1], rgb):
            return False
        sync_panel()
        redraw()
        return True

    def set_doc_alpha(a):
        sel = valid_sel()
        if sel is None or sel[0] != 'alpha':
            return False
        if not doc.set_alpha(sel[1], a):
            return False
        sync_panel()
        redraw()
        return True

    def move_selected(pct):
        sel = valid_sel()
        if sel is None:
            return False
        kind, idx = sel
        p = max(0.0, min(100.0, float(pct))) / 100.0
        ok = doc.move_color(idx, p) if kind == 'color' else doc.move_alpha(idx, p)
        sync_panel()
        redraw()
        return ok

    def pick_color(idx):
        """双击颜色标：打开 GTK 取色对话框。"""
        if idx < 0 or idx >= len(doc.colors):
            return
        rgb = doc.colors[idx][1]
        chooser = Gtk.ColorChooserDialog.new(_('选择色标颜色'), None)
        chooser.set_use_alpha(False)
        try:
            chooser.set_transient_for(dlg)
        except Exception:
            pass
        rgba = Gdk.RGBA()
        rgba.red, rgba.green, rgba.blue, rgba.alpha = (
            rgb[0], rgb[1], rgb[2], 1.0)
        chooser.set_rgba(rgba)
        try:
            resp = chooser.run()
            if resp == Gtk.ResponseType.OK:
                col = chooser.get_rgba()
                doc.set_color(idx, (col.red, col.green, col.blue))
                sync_panel()
                redraw()
        finally:
            chooser.destroy()

    def do_save():
        name = GE.clean_name(name_entry.get_text(), default=_('Untitled'))
        name_entry.set_text(name)
        gdir = ctx['grad_dir']()
        try:
            path = GE.save_gradient(doc, gdir, name)
        except Exception as exc:
            set_status(_('保存失败：%s') % exc)
            return False
        saved_to_real = False
        try:
            saved_to_real = (_os.path.abspath(gdir) ==
                             _os.path.abspath(gradient_dir()))
        except Exception:
            saved_to_real = False
        if saved_to_real:
            try:
                Gimp.gradients_refresh()
                for g in Gimp.gradients_get_list(''):
                    if g.get_name() == name:
                        try:
                            Gimp.context_set_gradient(g)
                        except Exception:
                            pass
                        break
                refresh_gradient_list(select_name=name)
            except Exception as exc:
                set_status(_('已写文件，但刷新渐变列表失败：%s') % exc)
                ctx['saved_path'] = path
                cur['saved'] = True
                return True
        ctx['saved_path'] = path
        cur['saved'] = True
        set_status(_('已保存到 GIMP 渐变列表：%s') % _os.path.basename(path))
        return True

    # -- 绘制回调 -------------------------------------------------------------
    def on_preview(_w, cr):
        _draw_preview(cr, doc)
        return False

    def on_editor(_w, cr):
        return _draw_editor(cr, doc, ctx.get('selected'))

    preview.connect('draw', on_preview)
    area.connect('draw', on_editor)

    # -- 鼠标 / 键盘事件（走真实 GTK 事件链；回归里用 Gdk.EventButton 发） ------
    def on_press(w, ev):
        if ev.button == 3:
            # 右键先于 button != 1 返回：只删命中的那个标，不误触发加标/拖拽
            if ev.type == Gdk.EventType.BUTTON_PRESS:
                h = hit_test(ev.x, ev.y)
                if h:
                    set_selected(h[0], h[1])
                    return delete_selected()
                return False
            return False
        if ev.button != 1:
            return False
        if ev.type == Gdk.EventType._2BUTTON_PRESS:
            h = hit_test(ev.x, ev.y)
            if h:
                set_selected(h[0], h[1])
                if h[0] == 'color':
                    ctx['pick_color'](h[1])
                return True
            return True
        if ev.type != Gdk.EventType.BUTTON_PRESS:
            return True
        h = hit_test(ev.x, ev.y)
        if h:
            set_selected(h[0], h[1])
            ctx['drag'] = [h[0], h[1]]
            return True
        if (BAR_X <= ev.x <= BAR_X + BAR_W and
                BAR_TOP - 12 <= ev.y <= BAR_BOTTOM + 12):
            t = x_to_pos(ev.x)
            if ev.y < BAR_TOP + BAR_H * 0.42:
                idx = doc.add_alpha(t)
                kind = 'alpha'
                set_status(_('已添加不透明度标'))
            else:
                idx = doc.add_color(t)
                kind = 'color'
                set_status(_('已添加颜色标'))
            set_selected(kind, idx)
            ctx['drag'] = [kind, idx]
            redraw()
            return True
        return False

    def on_motion(w, ev):
        d = ctx.get('drag')
        if not d:
            return False
        kind, idx = d
        t = x_to_pos(ev.x)
        if kind == 'color':
            doc.move_color(idx, t)
        else:
            doc.move_alpha(idx, t)
        sync_panel()
        redraw()
        return True

    def on_release(w, ev):
        if ctx.get('drag'):
            ctx['drag'] = None
            return True
        return False

    def on_key(w, ev):
        try:
            key = ev.keyval
        except Exception:
            return False
        if key in (Gdk.KEY_Delete, Gdk.KEY_BackSpace):
            return delete_selected()
        return False

    area.connect('button-press-event', on_press)
    area.connect('motion-notify-event', on_motion)
    area.connect('button-release-event', on_release)
    area.connect('key-press-event', on_key)

    # -- 控件回调 -------------------------------------------------------------
    def on_name(_e):
        if cur['busy']:
            return
        txt = GE.clean_name(name_entry.get_text(), default='')
        if txt:
            doc.name = txt

    name_entry.connect('changed', on_name)

    def on_pos_scale(_s):
        if cur['busy']:
            return
        move_selected(pos_scale.get_value())

    def on_pos_num(*_a):
        if cur['busy']:
            return
        move_selected(pos_num.get_value())

    pos_scale.connect('value-changed', on_pos_scale)
    pos_num._on_change = on_pos_num

    def on_color_btn(_b):
        if cur['busy']:
            return
        c = c_btn.get_rgba()
        if set_doc_color((c.red, c.green, c.blue)):
            set_status(_('颜色已改：%s') % GE.rgb_to_hex((c.red, c.green, c.blue)))

    c_btn.connect('color-set', on_color_btn)

    def on_hex(_e):
        rgb = GE.hex_to_rgb(hex_entry.get_text())
        if rgb is None:
            sync_panel()
            set_status(_('十六进制色值读不懂（要 #rrggbb）'))
            return
        if set_doc_color(rgb):
            set_status(_('颜色已改：%s') % GE.rgb_to_hex(rgb))

    hex_entry.connect('activate', on_hex)
    hex_entry.connect('focus-out-event', lambda *_a: (on_hex(None), False)[1])

    def on_a_scale(_s):
        if cur['busy']:
            return
        set_doc_alpha(a_scale.get_value() / 100.0)

    def on_a_num(*_a):
        if cur['busy']:
            return
        set_doc_alpha(a_num.get_value() / 100.0)

    a_scale.connect('value-changed', on_a_scale)
    a_num._on_change = on_a_num

    def on_del(_b):
        delete_selected()

    del_btn.connect('clicked', on_del)

    def on_reverse(_b):
        reverse_doc()

    def on_new(_b):
        reset_new()

    def on_save(_b):
        do_save()

    def on_combo(_c):
        if cur['busy']:
            return
        idx = combo.get_active()
        names = ctx.get('grad_names') or []
        if 0 <= idx < len(names):
            load_gradient_by_name(names[idx])

    combo.connect('changed', on_combo)

    new_btn.connect('clicked', on_new)
    rev_btn.connect('clicked', on_reverse)
    save_btn.connect('clicked', on_save)

    # -- 初始填充 -------------------------------------------------------------
    refresh_gradient_list()
    sync_panel()
    set_status(_('选一个色标开始编辑，或点色带添加新的'))

    ctx.update({
        'dlg': dlg, 'cur': cur, 'name_entry': name_entry, 'combo': combo,
        'preview': preview, 'area': area, 'pos_scale': pos_scale,
        'pos_num': pos_num, 'color_row': color_row, 'c_btn': c_btn,
        'hex_entry': hex_entry, 'stack': stack, 'alpha_row': alpha_row,
        'a_scale': a_scale,
        'a_num': a_num, 'sel_lbl': sel_lbl, 'del_btn': del_btn,
        'save_btn': save_btn, 'new_btn': new_btn, 'rev_btn': rev_btn,
        'status_lbl': status_lbl, 'hint': hint,
        'hit_test': hit_test, 'x_to_pos': x_to_pos, 'pos_to_x': pos_to_x,
        'set_selected': set_selected, 'sync_panel': sync_panel,
        'delete_selected': delete_selected, 'reverse': reverse_doc,
        'reset_new': reset_new, 'load_gradient_by_name': load_gradient_by_name,
        'refresh_gradient_list': refresh_gradient_list,
        'set_color': set_doc_color, 'set_alpha': set_doc_alpha,
        'move_selected': move_selected, 'pick_color': pick_color,
        'save': do_save, 'replace_doc': replace_doc,
        'redraw': redraw, 'text': lambda: format_state(doc),
        'set_status': set_status,
    })
    return dlg, ctx


def show_dialog(procedure, config, image=None, drawable=None):
    dlg, ctx = build_dialog(config, image, drawable)
    dlg.show_all()
    try:
        gi.require_version('GimpUi', '3.0')
        from gi.repository import GimpUi
        GimpUi.init(procedure.get_name())
        ST.window_transient(dlg, procedure.get_name())
    except Exception:
        pass
    try:
        dlg.run()
    finally:
        pass
    saved = bool(ctx['cur'].get('saved'))
    text = ctx['text']()
    dlg.destroy()
    return saved, text, ctx


# ---- 过程注册 ---------------------------------------------------------------

class GradientEditorPlugin(Gimp.PlugIn):

    def do_set_i18n(self, procname):
        return True, 'gegl-color-ops', None

    def do_query_procedures(self):
        return [PROC_NAME]

    def do_create_procedure(self, name):
        procedure = Gimp.ImageProcedure.new(
            self, name, Gimp.PDBProcType.PLUGIN, self.run, None)
        procedure.set_image_types('RGB*')
        procedure.set_sensitivity_mask(Gimp.ProcedureSensitivityMask.DRAWABLE)
        procedure.set_menu_label(_('渐变编辑器…'))
        procedure.set_documentation(
            _('渐变编辑器：Photoshop 风格的色标编辑，存进 GIMP 原生渐变列表'),
            _('A Photoshop-style gradient editor: drag colour stops below the bar '
              'and opacity stops above it, load a GIMP gradient as a starting '
              'point, then save the result as a native .ggr file into GIMP\'s '
              'user gradients folder and refresh the gradient list.'),
            name)
        procedure.set_attribution('SuperMrWang', 'SuperMrWang', '2026')

        procedure.add_string_argument(
            'params', _('Parameters'),
            _('State string "ge1|name|0:r,g,b;1:r,g,b|0:a;1:a"; used only when '
              'the plug-in runs non-interactively (saves the gradient).'),
            '', GObject.ParamFlags.READWRITE)
        procedure.add_menu_path('<Image>/SuperMrWang/Tools')
        return procedure

    def run(self, procedure, run_mode, image, drawables, config, data):
        try:
            if run_mode == Gimp.RunMode.INTERACTIVE:
                saved, text, _ctx = show_dialog(
                    procedure, config, image,
                    drawables[0] if drawables else None)
                if not saved:
                    return procedure.new_return_values(
                        Gimp.PDBStatusType.CANCEL, None)
                config.set_property('params', text)
                return procedure.new_return_values(
                    Gimp.PDBStatusType.SUCCESS, GLib.Error())
            text = config.get_property('params') or ''
            if text.strip():
                doc = parse_state(text)
                if doc is None:
                    return procedure.new_return_values(
                        Gimp.PDBStatusType.CALLING_ERROR,
                        GLib.Error(_('params 不是合法的渐变状态串')))
                GE.save_gradient(doc, gradient_dir())
                try:
                    Gimp.gradients_refresh()
                except Exception:
                    pass
            return procedure.new_return_values(
                Gimp.PDBStatusType.SUCCESS, GLib.Error())
        except Exception as exc:
            import traceback
            traceback.print_exc()
            Gimp.message('gradient editor: %s' % exc)
            return procedure.new_return_values(
                Gimp.PDBStatusType.EXECUTION_ERROR, GLib.Error(str(exc)))


if __name__ == '__main__':
    Gimp.main(GradientEditorPlugin.__gtype__, _sys.argv)
