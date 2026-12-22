#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""===========================================================================
 SuperMrWang · 对话框皮肤 / dialog skin
 ---------------------------------------------------------------------------
 purpose   把插件弹窗从「系统表单」收拾成「面板」。整个工程只有一处定义，
           所有弹窗共用同一份 CSS、同一套控件工厂，外观不会各走各的。

           分两路：
           1) 自绘对话框（curves / blend / color-scope / …）直接调 card()、
              sect()、label()、num() 拼界面；
           2) 自动生成的参数框（GimpUi.ProcedureDialog）调
              skin_procedure_dialog()，在它 fill() 之后做一次「贴皮」——
              把参数控件收进一张卡片、统一数值框与按钮，不改控件本身。

 design    参照 hexsian 的 gimp-mesh-warp：他一行 CSS 都没写好看，来自
           「一块大画布 + 少量成组的原生控件」，细节全在 Cairo 里画。这里
           反过来用最小代价买最大效果——先用布局减控件，再用 CSS 收边角，
           而不是给每个控件刷漆。

           2026-12 视觉刷新：卡片加圆角 12px + 轻阴影，按钮/下拉/输入框统一
           8px 圆角与 120ms 过渡，选中态（checked）用主题强调色淡染 + 描边，
           主按钮用强调色渐变；标题/空间徽标走 .lb-title / .lb-badge。
           全部颜色仍取主题变量，浅色/深色主题通用。

           颜色一律取 @theme_fg_color 的 alpha，浅色主题下不会翻车（写死
           #2b2b2b 在浅色主题里就是一块脏斑）。
 ==========================================================================="""

import math as _math

_CSS_DONE = []

_CSS = """
/* ---- 对话框底色与卡片：现代浅浮雕面板，颜色全部取自主题，明暗主题通用 ---- */
.lb-dialog {
  background-color: @theme_bg_color;
  color: @theme_fg_color;
}

.lb-card {
  background-color: mix(@theme_bg_color, @theme_fg_color, 0.04);
  border: 1px solid alpha(@theme_fg_color, 0.085);
  border-radius: 12px;
  padding: 12px;
  box-shadow: 0 1px 2px alpha(#000000, 0.07), 0 6px 16px alpha(#000000, 0.04);
}
.lb-hint { font-size: 11px; color: alpha(@theme_fg_color, 0.60); }
.lb-dim  { color: alpha(@theme_fg_color, 0.62); }
.lb-sect { color: alpha(@theme_fg_color, 0.58); }

/* 标题区与空间徽标 */
.lb-title { font-size: 15px; font-weight: 700; color: @theme_fg_color; }
.lb-subtitle { font-size: 11px; color: alpha(@theme_fg_color, 0.58); }
.lb-badge {
  font-size: 10px; font-weight: 700;
  padding: 2px 9px; min-height: 18px; border-radius: 999px;
  background-color: alpha(@theme_selected_bg_color, 0.14);
  border: 1px solid alpha(@theme_selected_bg_color, 0.34);
  color: @theme_selected_bg_color;
}

/* ---- 数值框 ---- */
entry.lb-num {
  min-height: 22px; border-radius: 8px; padding: 2px 4px;
  background-color: alpha(@theme_fg_color, 0.045);
  border: 1px solid alpha(@theme_fg_color, 0.11);
  font-size: 12px; font-weight: 600;
  box-shadow: none;
  transition: border-color 120ms ease, box-shadow 120ms ease;
}
entry.lb-num:focus {
  border-color: alpha(@theme_selected_bg_color, 0.80);
  box-shadow: 0 0 0 2px alpha(@theme_selected_bg_color, 0.20);
}

/* ---- 按钮：圆角 + 轻过渡 + 选中态用主题强调色 ---- */
.lb-dialog button {
  background-image: none; box-shadow: none;
  background-color: mix(@theme_bg_color, @theme_fg_color, 0.065);
  border: 1px solid alpha(@theme_fg_color, 0.11);
  color: @theme_fg_color;
  border-radius: 8px; padding: 3px 12px; min-height: 22px;
  transition: background-color 120ms ease, border-color 120ms ease,
              box-shadow 120ms ease;
}
.lb-dialog button:hover {
  background-color: mix(@theme_bg_color, @theme_fg_color, 0.12);
  border-color: alpha(@theme_fg_color, 0.18);
}
.lb-dialog button:active {
  background-color: mix(@theme_bg_color, @theme_fg_color, 0.17);
}
.lb-dialog button:checked {
  background-color: alpha(@theme_selected_bg_color, 0.16);
  border-color: alpha(@theme_selected_bg_color, 0.60);
}
.lb-dialog button:checked:hover {
  background-color: alpha(@theme_selected_bg_color, 0.24);
}
.lb-dialog button:disabled {
  background-color: transparent;
  border-color: alpha(@theme_fg_color, 0.07);
  color: alpha(@theme_fg_color, 0.40);
}
.lb-dialog button.lb-ghost {
  background-color: transparent;
  border-color: alpha(@theme_fg_color, 0.14);
  color: alpha(@theme_fg_color, 0.86);
}
.lb-dialog button.lb-ghost:hover {
  background-color: alpha(@theme_fg_color, 0.07);
  border-color: alpha(@theme_fg_color, 0.20);
}
.lb-dialog button.lb-ghost:checked {
  background-color: alpha(@theme_selected_bg_color, 0.16);
  border-color: alpha(@theme_selected_bg_color, 0.60);
  color: @theme_fg_color;
}
.lb-dialog button.lb-ghost:checked:hover {
  background-color: alpha(@theme_selected_bg_color, 0.24);
}
.lb-dialog button.lb-primary {
  background-image: linear-gradient(to bottom,
      shade(@theme_selected_bg_color, 1.08),
      shade(@theme_selected_bg_color, 0.94));
  color: @theme_selected_fg_color;
  border-color: shade(@theme_selected_bg_color, 0.80);
  box-shadow: 0 1px 2px alpha(#000000, 0.20);
  font-weight: 600;
}
.lb-dialog button.lb-primary:hover {
  background-image: linear-gradient(to bottom,
      shade(@theme_selected_bg_color, 1.14),
      shade(@theme_selected_bg_color, 1.00));
}
.lb-dialog button.lb-primary:active {
  background-image: none;
  background-color: shade(@theme_selected_bg_color, 0.92);
}

/* ---- 下拉框：和按钮同一圆角与留白 ---- */
.lb-dialog combobox button,
.lb-dialog combobox button.combo {
  padding: 3px 9px; min-height: 22px; border-radius: 8px;
  background-color: mix(@theme_bg_color, @theme_fg_color, 0.05);
  border: 1px solid alpha(@theme_fg_color, 0.11);
  box-shadow: none;
}
.lb-dialog combobox button:hover,
.lb-dialog combobox button.combo:hover {
  background-color: mix(@theme_bg_color, @theme_fg_color, 0.10);
  border-color: alpha(@theme_fg_color, 0.18);
}
.lb-dialog combobox arrow {
  min-width: 12px; min-height: 12px;
  color: alpha(@theme_fg_color, 0.62);
}
.lb-dialog combobox button:checked {
  background-color: alpha(@theme_selected_bg_color, 0.14);
  border-color: alpha(@theme_selected_bg_color, 0.55);
}

/* ---- 输入框 ---- */
.lb-dialog entry {
  min-height: 20px; padding: 2px 8px; border-radius: 8px;
  background-color: alpha(@theme_fg_color, 0.045);
  border: 1px solid alpha(@theme_fg_color, 0.11);
  box-shadow: none;
  transition: border-color 120ms ease, box-shadow 120ms ease;
}
.lb-dialog entry:focus {
  border-color: alpha(@theme_selected_bg_color, 0.80);
  box-shadow: 0 0 0 2px alpha(@theme_selected_bg_color, 0.20);
}
.lb-dialog spinbutton { min-height: 24px; border-radius: 8px; }
.lb-dialog spinbutton entry { min-height: 20px; font-size: 12px; font-weight: 600; }

/* ---- 勾选/单选：轻量化，圆角小方块 + 强调色选中态 ---- */
.lb-dialog checkbutton, .lb-dialog radiobutton {
  background-image: none; background-color: transparent;
  box-shadow: none; border: none; padding: 1px 0; min-height: 0;
}
.lb-dialog checkbutton label, .lb-dialog radiobutton label { background: none; }
.lb-dialog checkbutton check {
  min-width: 15px; min-height: 15px; border-radius: 4px;
  background-image: none;
  background-color: mix(@theme_bg_color, @theme_fg_color, 0.04);
  border: 1px solid alpha(@theme_fg_color, 0.28);
  box-shadow: none;
}
.lb-dialog checkbutton check:hover {
  border-color: alpha(@theme_fg_color, 0.48);
}
.lb-dialog checkbutton check:checked {
  background-color: @theme_selected_bg_color;
  border-color: @theme_selected_bg_color;
  color: @theme_selected_fg_color;
}
/* 单选组的外框收成一条细线，别用「凹槽」质感 */
.lb-dialog frame > border { border-radius: 9px; border-color: alpha(@theme_fg_color, 0.10); }

/* 参数标签压暗一档，值保持原亮度——一行里就有了主次 */
.lb-card > box > label,
.lb-card > .horizontal > label {
  color: alpha(@theme_fg_color, 0.72);
  font-size: 12px;
}
"""


def install_css():
    """样式表只挂一次：add_provider_for_screen 是累加的，重开对话框时
    再挂一遍就会越叠越厚，最后同一段 CSS 被应用十几次。"""
    if _CSS_DONE:
        return
    import gi
    gi.require_version('Gtk', '3.0')
    gi.require_version('Gdk', '3.0')
    from gi.repository import Gtk, Gdk
    _CSS_DONE.append(True)
    try:
        prov = Gtk.CssProvider()
        prov.load_from_data(_CSS.encode('utf-8'))
        scr = Gdk.Screen.get_default()
        if scr is not None:
            Gtk.StyleContext.add_provider_for_screen(
                scr, prov, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
    except Exception:
        # 解析失败不该让对话框打不开：退回原生观感而已
        _CSS_DONE.clear()


# ---- Cairo 小工具 -----------------------------------------------------------

GRAPH_BG = (0.105, 0.105, 0.118)


def round_path(cr, x, y, w, h, r):
    r = min(r, w / 2.0, h / 2.0)
    cr.new_sub_path()
    cr.arc(x + w - r, y + r, r, -_math.pi / 2.0, 0.0)
    cr.arc(x + w - r, y + h - r, r, 0.0, _math.pi / 2.0)
    cr.arc(x + r, y + h - r, r, _math.pi / 2.0, _math.pi)
    cr.arc(x + r, y + r, r, _math.pi, 1.5 * _math.pi)
    cr.close_path()


# ---- 控件工厂 ---------------------------------------------------------------

def label(text, bold=False, dim=False, xalign=0.0, cls=None):
    """带点层次的标签。GTK 里没有现成的「小节标题」样式，用 Pango 标记最省事。"""
    import gi
    gi.require_version('Gtk', '3.0')
    from gi.repository import Gtk, GLib
    lbl = Gtk.Label.new()
    esc = GLib.markup_escape_text(text)
    if bold:
        lbl.set_markup("<b>%s</b>" % esc)
    elif dim:
        lbl.set_markup("<span size='small' alpha='62%%'>%s</span>" % esc)
    else:
        lbl.set_text(text)
    lbl.set_xalign(xalign)
    if cls:
        lbl.get_style_context().add_class(cls)
    return lbl


def sect(text):
    """小节标题：小号、加粗、加字距、压到 55% 亮度。

    它正是「表单」和「面板」的分界线——每组控件有了名字，才不再是十几个
    散落的数值框。
    """
    import gi
    gi.require_version('Gtk', '3.0')
    from gi.repository import Gtk, GLib
    lbl = Gtk.Label.new()
    lbl.set_markup("<span size='small' weight='bold' letter_spacing='1200'>%s</span>"
                   % GLib.markup_escape_text(text.upper()))
    lbl.set_xalign(0.0)
    lbl.get_style_context().add_class('lb-sect')
    return lbl


def card(spacing=10):
    """一块卡片。CSS 负责底色/圆角/内边距，这里只负责有这个名字。"""
    import gi
    gi.require_version('Gtk', '3.0')
    from gi.repository import Gtk
    box = Gtk.Box.new(Gtk.Orientation.VERTICAL, spacing)
    box.get_style_context().add_class('lb-card')
    return box


def header(badge, title, hint=None, spacing=10):
    """统一标题行：徽标 + 标题（+ 可选说明），所有插件弹窗共用。

    返回一个水平 Gtk.Box，调用方可以继续往里 add 控件（比如曲线对话框把
    预设下拉接在同一行）。徽标走 .lb-badge，标题走 .lb-title，说明走
    .lb-hint——和曲线对话框的头部是同一套视觉语言。
    """
    import gi
    gi.require_version('Gtk', '3.0')
    from gi.repository import Gtk
    row = Gtk.Box.new(Gtk.Orientation.HORIZONTAL, spacing)
    if badge:
        row.add(label(str(badge), bold=True, cls='lb-badge'))
    if title:
        row.add(label(title, bold=True, cls='lb-title'))
    if hint:
        h = label(hint, cls='lb-hint')
        h.set_valign(Gtk.Align.CENTER)
        row.add(h)
    return row


def ghost(button):
    """把按钮刷成低调样式（用于 Reset / Clear / Defaults 这类次要动作）。"""
    button.get_style_context().add_class('lb-ghost')
    return button


_NUMFIELD = []


def num_cls():
    """自定义数值框。

    为什么不用 Gtk.SpinButton：它内部那对 −/+ 是主题自己画的，CSS 选择器
    碰不到（试过 `spinbutton.lb-num button`，完全不匹配），于是每个框左边
    一大块空白、数字贴左，四个框排一排就像计算器键盘。换成 Gtk.Entry 自己
    做一个：数字居中、滚轮 / ↑↓ / 按住上下拖都能改，双击可以直接输。
    """
    if _NUMFIELD:
        return _NUMFIELD[0]

    import gi
    gi.require_version('Gtk', '3.0')
    gi.require_version('Gdk', '3.0')
    from gi.repository import Gtk, Gdk

    class NumField(Gtk.Entry):
        __gtype_name__ = 'LbNumField'

        def __init__(self, lo, hi, step, val, width=3, digits=None):
            Gtk.Entry.__init__(self)
            self._lo, self._hi = float(lo), float(hi)
            self._step = float(step) or 1.0
            self._digits = digits
            self._val = min(max(float(val), self._lo), self._hi)
            self._busy = False
            self._drag = None
            self._on_change = None
            self.set_width_chars(width)
            self.set_max_width_chars(width + 1)
            self.set_alignment(0.5)
            self.get_style_context().add_class('lb-num')
            self._sync()
            self.connect('changed', self._on_typed)
            self.connect('activate', self._on_commit)
            self.connect('focus-out-event', self._on_focus_out)
            self.connect('scroll-event', self._on_scroll)
            self.connect('key-press-event', self._on_key)
            self.connect('button-press-event', self._on_press)
            self.connect('motion-notify-event', self._on_motion)
            self.connect('button-release-event', self._on_release)

        # -- 值 -------------------------------------------------------------
        def _fmt(self, v):
            if self._digits is not None:
                return ("%.*f" % (int(self._digits), v))
            if abs(self._step - round(self._step)) < 1e-9:
                return "%d" % int(round(v))
            return ("%.2f" % v).rstrip('0').rstrip('.')

        def _sync(self):
            self._busy = True
            self.set_text(self._fmt(self._val))
            self._busy = False

        def _apply(self, v, notify=True):
            v = min(max(float(v), self._lo), self._hi)
            changed = abs(v - self._val) > 1e-9
            self._val = v
            self._sync()
            if changed and notify and self._on_change is not None:
                self._on_change()
            return changed

        def get_value(self):
            return self._val

        def set_value(self, v):
            self._apply(float(v))

        # -- 输入 -----------------------------------------------------------
        def _on_typed(self, _w):
            if self._busy:
                return
            try:
                self._val = min(max(float(self.get_text().replace(',', '.')),
                                    self._lo), self._hi)
            except ValueError:
                return                      # 输了一半（"-" / ""）先不管
            if self._on_change is not None:
                self._on_change()

        def _on_commit(self, *_a):
            self._sync()                    # 回车 / 失焦时把越界值写回正常格式
            return False

        def _on_focus_out(self, *_a):
            self._sync()
            return False

        # -- 滚轮 / 方向键 ---------------------------------------------------
        def _bump(self, n):
            self._apply(self._val + n * self._step)

        def _on_scroll(self, _w, ev):
            if ev.direction == Gdk.ScrollDirection.UP:
                self._bump(1)
            elif ev.direction == Gdk.ScrollDirection.DOWN:
                self._bump(-1)
            else:
                return False
            return True

        def _on_key(self, _w, ev):
            if ev.keyval in (Gdk.KEY_Up, Gdk.KEY_KP_Up):
                self._bump(1)
                return True
            if ev.keyval in (Gdk.KEY_Down, Gdk.KEY_KP_Down):
                self._bump(-1)
                return True
            return False

        # -- 按住上下拖 -----------------------------------------------------
        def _on_press(self, _w, ev):
            if ev.button != 1:
                return False
            self._drag = (ev.y_root, self._val, False)
            return False                    # 不吃掉，单击仍能选中/输入

        def _on_motion(self, w, ev):
            if self._drag is None:
                return False
            y0, v0, active = self._drag
            dy = y0 - ev.y_root
            if not active and abs(dy) < 5:
                return False
            self._drag = (y0, v0, True)
            try:
                w.set_cursor(Gdk.Cursor.new_from_name(w.get_display(),
                                                      "ns-resize"))
            except Exception:
                pass
            mult = 5 if ev.state & Gdk.ModifierType.SHIFT_MASK else 1
            self._apply(v0 + int(round(dy / 4.0)) * self._step * mult)
            return True                     # 拖动时不要再顺带选中文字

        def _on_release(self, w, _ev):
            was = self._drag is not None and self._drag[2]
            self._drag = None
            if was:
                try:
                    w.set_cursor(Gdk.Cursor.new_from_name(w.get_display(),
                                                          "text"))
                except Exception:
                    pass
            return False

    _NUMFIELD.append(NumField)
    return NumField


def num(lo, hi, step, val, width=3, digits=None):
    """造一个数值框。digits 指定固定小数位（如缩放 1.000 用 3 位）。"""
    return num_cls()(lo, hi, step, val, width, digits)


# ---- 自动生成的参数框：贴皮 -------------------------------------------------

# 内部属性：GIMP 的上下文参数（run-mode / image / drawables）和插件之间传
# 状态的串。它们不是给用户填的——露在参数框里，用户看到的是一个
# 「Run interactively」下拉和一条 30 字符的空文本框，第一印象就成了乱。
HIDDEN_PARAMS = {
    'run-mode', 'image', 'drawables', 'procedure',
    'curves', 'limit', 'settings', 'mesh', 'pins', 'planes', 'stairs',
    'style', 'view', 'control-points', 'params',
}


def _GTypeNone():
    import gi
    gi.require_version('GObject', '2.0')
    from gi.repository import GObject
    return GObject.TYPE_NONE


def hide_internal_params(dlg, config, extra=()):
    """把内部属性从参数框里摘掉。

    extra 是调用方额外要藏的属性名（个别插件的串想藏但不在通用表里）。
    失败就当没这回事——藏错一个参数的代价，比整个对话框打不开小得多。
    """
    names = set(HIDDEN_PARAMS) | set(extra or ())
    try:
        props = [p.get_name() for p in config.list_properties()]
    except Exception:
        return
    for name in props:
        if name not in names:
            continue
        try:
            w = dlg.get_widget(name, _GTypeNone())
        except Exception:
            continue
        if w is None:
            continue
        try:
            w.hide()
        except Exception:
            pass
        try:
            # no_show_all 防止后面的 show_all 又把它翻出来
            w.set_no_show_all(True)
        except Exception:
            pass


def _is_action_box(w):
    try:
        return 'dialog-action-box' in w.get_style_context().list_classes()
    except Exception:
        return False


def _is_settings_box(w):
    """Load/Save Settings 那一行（两个按钮的 GtkButtonBox）。"""
    import gi
    gi.require_version('Gtk', '3.0')
    from gi.repository import Gtk
    return isinstance(w, Gtk.ButtonBox)


def skin_procedure_dialog(dlg, label_width=104, badge=None, title=None,
                          hint=None):
    """给 GimpUi.ProcedureDialog 贴一层皮。

    结构是固定的（GIMP 3.2 实测）：内容区是竖排 GtkBox，每个参数一个
    `GimpLabelXxxWidget`，最后是 Load/Save Settings 的按钮行，动作区
    单独一个带 `dialog-action-box` 类的盒子。

    做法：把参数控件原样搬进一张卡片（不重建、不改它们的配置绑定），
    再把标签压到统一宽度、动作按钮分主次。控件本身一个都没换，所以
    ProcedureDialog 自己的取值/回写逻辑完全不受影响。可选传 badge /
    title / hint 时，在卡片上方补一行统一的标题行（徽标 + 标题）。
    """
    install_css()
    _mark_dialog(dlg)

    import gi
    gi.require_version('Gtk', '3.0')
    from gi.repository import Gtk

    body = dlg.get_content_area()
    if body is None:
        return False

    params = [c for c in body.get_children()
              if not _is_action_box(c) and not _is_settings_box(c)]
    if not params:
        return False

    for child in params:
        body.remove(child)

    head_title = title
    if head_title is None:
        try:
            head_title = dlg.get_title()
        except Exception:
            head_title = None
    if head_title:
        try:
            body.pack_start(header(badge or "TOOL", head_title, hint),
                            False, False, 0)
        except Exception:
            pass

    box = card(8)
    for child in params:
        # 复选框/单选按钮不能 hexpand：一铺满整行，GIMP 主题会给它画一条
        # 通栏底色，三行勾选排下来像三条横幅。
        if isinstance(child, Gtk.ToggleButton):
            child.set_hexpand(False)
            child.set_halign(Gtk.Align.START)
        else:
            child.set_hexpand(True)
        box.add(child)
        # 标签统一宽度：不然「提示词」和「数量」两行的控件左边缘差出一截
        try:
            first = child.get_children()[0]
            if isinstance(first, Gtk.Label):
                first.set_size_request(label_width, -1)
                first.set_xalign(0.0)
        except Exception:
            pass
    body.pack_start(box, False, False, 0)
    box.show()
    # 注意：这里**不能**逐个 child.show()。隐藏掉的内部参数带着
    # no_show_all，直接 show() 会把它又翻出来；让原 visible 标志决定。

    _style_action_buttons(dlg)
    return True


def _walk_buttons(w):
    import gi
    gi.require_version('Gtk', '3.0')
    from gi.repository import Gtk
    out = []
    stack = [w]
    while stack:
        cur = stack.pop()
        if isinstance(cur, Gtk.Button):
            out.append(cur)
        if isinstance(cur, Gtk.Container):
            stack.extend(cur.get_children())
    return out


def _win_front(dlg):
    """Windows：把刚显示的插件对话框抬到最前（不抢键盘焦点）。

    **不能用 `GimpUi.window_set_transient()` 代替**：GIMP 3.2.8 的 Win32 实现
    在窗口 map 时装一个 WinEvent 钩子，一旦前台切到别的进程就
    `ShowWindow(SW_HIDE)` 把所有插件窗口藏起来——实测调用过它的进程里，
    连之后新建的 Gtk 顶层窗口 `IsWindowVisible` 都是 0（不是「藏在 GIMP 主窗
    后面」，是真的被隐藏）。对话框因此永远看不见，插件卡在 `dlg.run()`。

    所以这里自己做 GIMP 本来想做的事：`ShowWindow(SW_SHOW)` +
    `SetWindowPos(HWND_TOPMOST, SWP_NOACTIVATE)`。进程内按标题找 gdk 顶层窗
    （同进程 pid + gdkWindowToplevel 类名），找不到就静默跳过（无头环境没有
    HWND，不影响回归）。
    """
    try:
        import ctypes
        import ctypes.wintypes as _wt
        import os as _os2
        u = ctypes.windll.user32
        # 显式 argtypes：不然不写 argtypes 时 `SetWindowPos(h, -1, …)` 的 -1
        # 会被按 32 位 int 传给 HWND 形参，调用成功返回 1 但窗口不是 TOPMOST
        # （实测 exstyle 停在 0x100，topmost=0）。
        u.EnumWindows.argtypes = [ctypes.c_void_p, _wt.LPARAM]
        u.ShowWindow.argtypes = [_wt.HWND, ctypes.c_int]
        u.ShowWindow.restype = _wt.BOOL
        u.SetWindowPos.argtypes = [_wt.HWND, _wt.HWND, ctypes.c_int,
                                   ctypes.c_int, ctypes.c_int, ctypes.c_int,
                                   _wt.UINT]
        u.SetWindowPos.restype = _wt.BOOL
        pid = _os2.getpid()
        try:
            title = dlg.get_title() or ''
        except Exception:
            title = ''
        hits = []
        cbtype = ctypes.WINFUNCTYPE(ctypes.c_bool, _wt.HWND, _wt.LPARAM)

        def _cb(hwnd, _lp):
            p = _wt.DWORD()
            u.GetWindowThreadProcessId(hwnd, ctypes.byref(p))
            if p.value != pid:
                return True
            cls = ctypes.create_unicode_buffer(64)
            u.GetClassNameW(hwnd, cls, 64)
            if not cls.value.startswith('gdkWindowToplevel'):
                return True
            buf = ctypes.create_unicode_buffer(256)
            u.GetWindowTextW(hwnd, buf, 256)
            hits.append((buf.value == title, hwnd))
            return True

        u.EnumWindows(cbtype(_cb), 0)
        exact = [h for ok, h in hits if ok]
        chosen = exact or [h for _ok, h in hits[-1:]]
        for h in chosen:
            u.ShowWindow(h, 5)                 # SW_SHOW
            # HWND_TOPMOST=-1, SWP_NOSIZE|SWP_NOMOVE|SWP_NOACTIVATE=0x13
            u.SetWindowPos(h, _wt.HWND(-1), 0, 0, 0, 0, 0x13)
    except Exception:
        pass


def attach_dialog(dlg, proc_name='lb-plugin'):
    """初始化 GimpUi，显示自绘对话框并确保它在最前。

    调用顺序：`GimpUi.init()`（主题/图标环境，之后建窗也正常）→
    `show_all()` → `present()` → Windows 上再做一次置顶（`_win_front`）。

    坑：**不要调 `GimpUi.window_set_transient()`**。在 Windows 的 GIMP 3.2.8
    上它会让窗口（以及该进程之后的所有顶层窗口）变成不可见，插件停在
    `dlg.run()`，用户看到的就是「插件界面一直不出现」。X11/Wayland/macOS
    上它才是真正的 transient，所以只在非 Windows 上调。
    拿不到 GimpUi 时静默跳过（无头回归仍然可以 build_dialog）。
    """
    import os as _os
    is_win = (_os.name == 'nt')
    try:
        import gi
        gi.require_version('GimpUi', '3.0')
        from gi.repository import GimpUi
        GimpUi.init(proc_name)
        if not is_win:
            try:
                GimpUi.window_set_transient(dlg)
            except Exception:
                pass
    except Exception:
        pass
    try:
        dlg.show_all()
    except Exception:
        pass
    try:
        dlg.present()
    except Exception:
        pass
    if is_win:
        _win_front(dlg)
    return dlg


def window_transient(dlg, proc_name='lb-plugin'):
    """老调用点专用：在非 Windows 上等价于 `GimpUi.window_set_transient`，
    Windows 上不挂 transient（会让窗口不可见，见 `attach_dialog` 说明），
    改成置顶。

    原先各插件 show_dialog 里的
        GimpUi.init(...); GimpUi.window_set_transient(dlg)
    把后一句换成 `ST.window_transient(dlg, proc_name)` 即可；init 留着无害。
    """
    import os as _os3
    if _os3.name == 'nt':
        _win_front(dlg)
        return
    try:
        import gi
        gi.require_version('GimpUi', '3.0')
        from gi.repository import GimpUi
        GimpUi.init(proc_name)
        GimpUi.window_set_transient(dlg)
    except Exception:
        pass


def _mark_dialog(dlg):
    """给对话框打上 .lb-dialog：CSS 里凡是「改外观」的规则都收在这个前缀里，
    免得同一条选择器把 GIMP 主窗口的按钮也一起改了。"""
    try:
        dlg.get_style_context().add_class('lb-dialog')
    except Exception:
        pass


FIT_FRACTION = 0.5      # 对话框统一高度 = 屏幕可用区高度的这一份
FIT_MIN_H = 220         # 再小的屏幕也留这点高，别把按钮压没


def screen_workarea(dlg=None):
    """窗口所在显示器的可用区 (w, h)，扣掉任务栏 / 面板。

    自己算而不用 preview_geom：那份是给「预览画布贴到屏幕四分之一」用的，
    带启动缓存；这里要的是「窗口当前在哪块屏」。也少一个模块依赖——每个
    插件包带的 _shared 文件是白名单，多拉一个模块多一个漏打包的机会。
    """
    try:
        import gi
        gi.require_version('Gdk', '3.0')
        from gi.repository import Gdk
        display = Gdk.Display.get_default()
        if display is None:
            return None
        mon = None
        if dlg is not None:
            try:
                win = dlg.get_window()
                if win is not None:
                    mon = display.get_monitor_at_window(win)
            except Exception:
                mon = None
        if mon is None:
            mon = display.get_primary_monitor() or display.get_monitor(0)
        if mon is None:
            return None
        a = mon.get_workarea()
        return (a.width, a.height)
    except Exception:
        return None


def _target_height(wa, frac=None, height_fn=None):
    """这块屏该给多高：默认可用区 × frac 再夹下限。

    height_fn(wa) 可选，给高度策略特殊的面板用（直方图面板要在半屏之上
    加分栏带的高度、CMYK 再多一带）。传了就以它为准，frac 忽略。
    """
    if not wa:
        return None
    if height_fn is not None:
        try:
            return int(height_fn(wa))
        except Exception:
            pass
    h = int(round(float(wa[1]) * (FIT_FRACTION if frac is None else frac)))
    return max(FIT_MIN_H, h)


def fit_dialog(dlg, frac=None, height_fn=None):
    """把对话框统一成「屏幕可用区高度的 frac 倍」，宽度交给内容。

    为什么按屏幕而不是按内容：每个家族的控件行数不一样（色阶两条通道行、
    曲线一条预设行 + 通道行、可选颜色九组色带），按内容算出来高矮差一大截，
    并排看像三个软件的窗口。统一成一个高度，切家族时眼睛不用重新找按钮。

    宽度写 -1 表示「按内容自然宽度」，不强行拉宽——色阶、可选颜色的右栏
    本来就窄，拉宽只会让滑块变长、数值框离得远。

    只定开局尺寸：要不要允许拖边框、换屏跟不跟随，见 adapt_size()。
    画布类工具（网格变形、色彩范围这些）故意不调那个，它们的控件是按固定
    尺寸摆的，拉大只会多出空白。

    幂等：贴皮路径会多次经过同一个 dlg，不能每次都改一遍尺寸。
    """
    if getattr(dlg, '_lb_fitted', False):
        return None
    dlg._lb_fitted = True
    wa = screen_workarea(dlg)
    if not wa:
        return None
    try:
        h = _target_height(wa, frac, height_fn)
        dlg.set_default_size(-1, h)
        return h
    except Exception:
        return None


def adapt_size(dlg, frac=None, resizable=False):
    """调色家族的对话框：统一开局高度，换屏时按新屏重算。

    边框默认锁住。拉大色阶、可选颜色这种纯参数框，控件宽度不会跟着变，
    只会在下面多出一片空白——试过放开，看起来像没画完。曲线是例外，它
    整块是一张画布，拉大真的有用，所以那边自己 set_resizable(True) 并
    自己管换屏（`_lb_follows`），不走这里。

    画布类工具（网格变形、木偶变形、色彩范围）连这里都不进：它们的控件
    按固定尺寸摆位，尺寸不需要跟屏幕走。
    """
    try:
        dlg.set_resizable(bool(resizable))
    except Exception:
        pass
    fit_dialog(dlg, frac)
    return follow_monitor(dlg, frac)


def _follow_step(st, wa, w, h, frac=None, height_fn=None):
    """换屏跟随的决策：要改尺寸就返回 (w, h)，否则 None。

    决策单独抽出来，是因为真窗口管理器没法在回归里模拟——把「换屏、
    人手改过、自己刚 resize 的那一帧」三种输入喂给它就能验。

    st: {'wa': 上次所在屏的可用区, 'h': 上次认可的高度,
         'pending': 自己刚 resize 的目标高, 'user': 人手改过}
    """
    if st['user']:
        return None
    # 我们自己 resize 出来的那一帧：认掉，别当成「人手改过」
    if st['pending'] is not None:
        # 窗口有最小尺寸（内容比目标高）时 WM 不会照单给，以实际为准，
        # 也不算人手改——不然换个更矮的屏就永久停掉跟随了
        st['pending'] = None
        st['h'] = h
        # 继续往下走：这一帧如果落在新屏上，st['wa'] 已经更新过，会直接返回
    if st['h'] is None:
        # 第一次真的显示出来：以实际高度为准（内容自然高可能比目标大）
        st['h'] = h
        if wa:
            st['wa'] = wa
        return None
    if h != st['h']:
        # 人手拖过边框，或者窗口管理器改了尺寸 —— 让着人，之后不再动
        st['user'] = True
        return None
    if wa is None or wa == st['wa']:
        return None
    st['wa'] = wa
    target = _target_height(wa, frac, height_fn)
    if target is None or target == h:
        return None
    st['h'] = target
    st['pending'] = target
    return (w, target)


def follow_monitor(dlg, frac=None, height_fn=None):
    """拖到另一块屏：按新屏的可用区重设高度，宽度不动。

    高度是像素不是比例——不重算的话，从 1080p 屏拖到 768p 屏，窗口还是
    516 高，底部按钮就滑到屏幕外了。这里盯 configure-event，只在「换了屏
    且新屏可用区不一样」时动一次，屏内拖动一律不理。

    三条克制规则，免得跟人手抢：用户拖过边框就不再自动改；自己 resize
    也会回到 configure-event，用 pending 认一下；新目标跟当前一样就不动。

    曲线有自己的换屏逻辑（它要重算画布，不只改窗口高），调用前把
    `_lb_follows` 置 True 就能跳过这里。
    """
    if getattr(dlg, '_lb_follows', False):
        return False
    dlg._lb_follows = True
    try:
        import gi
        gi.require_version('Gtk', '3.0')
        from gi.repository import GLib
    except Exception:
        return False

    st = {'wa': screen_workarea(dlg), 'h': None, 'pending': None, 'user': False}
    dlg._lb_follow_st = st

    def resize(win, w, h):
        try:
            win.resize(int(w), int(h))
        except Exception:
            pass
        return False

    def on_configure(win, ev):
        act = _follow_step(st, screen_workarea(win), ev.width, ev.height,
                           frac, height_fn)
        if act is not None:
            GLib.idle_add(resize, win, act[0], act[1])
        return False

    try:
        dlg.connect('configure-event', on_configure)
        return True
    except Exception:
        return False


def note_own_resize(dlg, h):
    """登记一次「自己人改的高度」：外部主动 resize 前调，别让跟随误判成人手拖。

    直方图面板切空间时 CMYK 要多一带高度，要主动 resize；不登记的话
    follow_monitor 会把那帧 configure-event 当成用户拖边框，永久停掉换屏跟随。
    """
    st = getattr(dlg, '_lb_follow_st', None)
    if st is None:
        return False
    st['pending'] = int(h)
    st['h'] = int(h)
    return True


def _style_action_buttons(dlg, adaptive=False):
    """动作区按钮分主次：带 `default` 类的那个实心，其余 ghost。

    两个坑：
    · 不能按文字判断——按钮名随界面语言变（OK / 确定 / 应用…）；
    · 也不能按 get_receives_default()——GIMP 把动作区里的按钮**全都**设成
      receives_default=True，六个按钮会一起变成实心蓝块。

    顺手把尺寸统一掉：所有自绘对话框都会经过这里，与其在二十个文件里各加
    一行，不如在唯一必经的路上收口。

    adaptive=True 时只多两件事：换屏按新屏重算高度、边框锁住（纯参数框
    拉大只会多出空白）。曲线不在这一档——它自己 set_resizable(True)、
    自己盯显示器，因为它的尺寸由画布决定。
    """
    import gi
    gi.require_version('Gtk', '3.0')
    from gi.repository import Gtk
    try:
        cand = dlg.get_action_area().get_children()
    except Exception:
        cand = []
    for btn in cand:
        try:
            if not isinstance(btn, Gtk.Button):
                continue
            ctx = btn.get_style_context()
            ctx.add_class('lb-primary' if ctx.has_class('default')
                          else 'lb-ghost')
        except Exception:
            pass
    if adaptive:
        adapt_size(dlg)
    else:
        fit_dialog(dlg)


def skin_panel(dlg, panel, pad=12):
    """把对话框的主面板本身变成一张卡片（横向双栏的那种布局用这个）。

    这四个工具（color-scope / mesh-warp / puppet-warp / vanishing-point）
    本来就只往 content_area 里塞一个 Box，所以不用 reparent，直接刷 class：
    少一次容器搬运，少一处能出错的地方。
    """
    install_css()
    _mark_dialog(dlg)
    body = dlg.get_content_area()
    try:
        body.set_border_width(pad)
        if panel is not body:
            panel.set_border_width(0)
    except Exception:
        pass
    try:
        panel.get_style_context().add_class('lb-card')
    except Exception:
        pass
    _style_action_buttons(dlg)
    return True


def skin_dialog(dlg, content=None, pad=14, spacing=10):
    """给手搭的 Gtk.Dialog 贴皮（blend / color-scope / layer-style 这些）。

    content 是对话框里那块主控件（通常是个 Gtk.Grid 或 Box）。它会被收进
    一张卡片里——控件和信号一个都不动，只是换个父容器。

    动作区按「有没有 grab_default」分主次。GimpUi 的按钮文字随语言变，
    所以不按文字判断。
    """
    install_css()
    _mark_dialog(dlg)

    import gi
    gi.require_version('Gtk', '3.0')
    from gi.repository import Gtk

    body = dlg.get_content_area()
    body.set_border_width(pad)

    if content is not None:
        try:
            if content.get_parent() is body:
                body.remove(content)
            holder = card(spacing)
            holder.add(content)
            body.pack_start(holder, False, False, 0)
            holder.show_all()
        except Exception:
            pass

    try:
        area = dlg.get_action_area()
        cand = area.get_children()
    except Exception:
        cand = _walk_buttons(dlg)

    _style_action_buttons(dlg)
    return True
