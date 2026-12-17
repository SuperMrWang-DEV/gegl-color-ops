#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""===========================================================================
 SuperMrWang · 超级色板 / Super Palette —— GIMP 3 Python 插件
 ---------------------------------------------------------------------------
 purpose   一个**开着不关**的取色面板。选一个基色，它立刻给出同一色系的
           一整套颜色（默认 16 格：8 档明度 × 2 档浓淡）；点哪一格，GIMP 的
           前景色就变成哪一格 —— 画笔、填充、渐变、色相/饱和度全都跟着走。

           不弹模态框、不占着 GIMP：窗口是独立常驻的，点菜单只把它提到前面。
           画图时放在旁边，随时点一下就换色。

 为什么不做成「一次生成一张色板图」
           PS 的色板面板之所以好用，是因为它一直在那儿 —— 换色不用重新打开
           一个对话框、不用重跑一次算子。所以这里走的是非模态窗口 + 单例：
           窗口建好就留在 GIMP 里，再次点菜单只是 present()。

 三种点击
           左键        → 前景色（画笔色）
           右键        → 背景色（橡皮 / 渐变末端 / 填充底色）
           Shift+左键  → 复制 #RRGGBB 到剪贴板

 色系
           单色       同色相，行只改浓淡 —— 最常用，画明暗、铺底色
           类似色     相邻色相，一整套和谐色
           互补色     基色 + 补色，做对比
           三角色     120° 三等分

 非交互调用（脚本 / 批处理）
           pdb.lb-plugin-super-palette(image, drawable, mode, count,
                                       from_foreground, base)
           不给窗口，直接在图像最上面插一张色板图 —— 每格 96px，方便拿去
           做参考图、发配色方案、或者当回归测试的取样目标。

 note      配色算法全在 _shared/palette_math.py（纯 Python，不开 GIMP 也能测）。
           这里只管画和点。
 ============================================================================"""

import os
import sys as _sys
import time

import gi

gi.require_version('Gimp', '3.0')
gi.require_version('Gegl', '0.4')
from gi.repository import Gimp, GObject, GLib, Gegl   # noqa: E402

_HERE = os.path.dirname(os.path.abspath(__file__))
for _cand in (os.path.join(_HERE, '..', '_shared'),
              os.path.join(_HERE, '_shared')):
    _cand = os.path.normpath(_cand)
    if os.path.isdir(_cand) and _cand not in _sys.path:
        _sys.path.insert(0, _cand)

import palette_math as PM                            # noqa: E402
import lb_style as ST                                # noqa: E402
from lb_i18n import _                                # noqa: E402


PROC = 'lb-plugin-super-palette'

CELL = 52               # 色块边长（像素）
GAP = 5                 # 色块间距：留缝才看得出是「一格一格」的
PAD = 14                # 面板内边距

COUNTS = (8, 16, 24, 32)

# 色板图（非交互）用的格子尺寸，比屏幕上的大，导出去能直接看
BAKE_CELL = 96
BAKE_GAP = 6
BAKE_BG = (26, 28, 32)

# 单例：窗口关了要能重新打开，所以只能挂在模块上
_PANEL = {'win': None, 'loop': None, 'closed_at': 0.0}

# 窗口刚关掉这段时间内又被调起，判定为「关闭前一秒排队进来的那次点击」。
# 详见 open_panel() 里的注释。
STALE_AFTER_CLOSE = 0.5


# ---- 绘制 -------------------------------------------------------------------

def _round_rect(cr, x, y, w, h, r):
    r = min(r, w * 0.5, h * 0.5)
    cr.new_sub_path()
    cr.arc(x + w - r, y + r, r, -1.5707963, 0)
    cr.arc(x + w - r, y + h - r, r, 0, 1.5707963)
    cr.arc(x + r, y + h - r, r, 1.5707963, 3.1415926)
    cr.arc(x + r, y + r, r, 3.1415926, 4.7123890)
    cr.close_path()


def scene_size(cols, rows, cell=CELL, gap=GAP, pad=PAD):
    """色板区的像素尺寸。窗口和离屏预览共用，避免两边算出不同的高度。"""
    return (pad * 2 + cols * cell + max(0, cols - 1) * gap,
            pad * 2 + rows * cell + max(0, rows - 1) * gap)


def _scene(cr, pal, cols, rows, hover=-1, chosen=-1,
           cell=CELL, gap=GAP, pad=PAD):
    """把色板画到 cr 上。**窗口和预览都调这一个函数** —— color-scope 那次
    预览好好的、真窗口空白，就是因为两边各画了一套。"""
    for i, item in enumerate(pal):
        x = pad + item['col'] * (cell + gap)
        y = pad + item['row'] * (cell + gap)
        r, g, b = item['rgb']
        _round_rect(cr, x, y, cell, cell, 5.0)
        cr.set_source_rgb(r / 255.0, g / 255.0, b / 255.0)
        cr.fill()
        # 1px 暗边：浅色主题下白缝和浅色块几乎同色，不描边就看不出格子
        _round_rect(cr, x + 0.5, y + 0.5, cell - 1.0, cell - 1.0, 4.5)
        cr.set_source_rgba(0.0, 0.0, 0.0, 0.12)
        cr.set_line_width(1.0)
        cr.stroke()

    # 描边单独一轮：先画所有块再画框，否则相邻块的填充会盖住上一块的边
    for i in (chosen, hover):
        if i is None or i < 0 or i >= len(pal):
            continue
        item = pal[i]
        x = pad + item['col'] * (cell + gap)
        y = pad + item['row'] * (cell + gap)
        if i == chosen:
            _round_rect(cr, x + 1.0, y + 1.0, cell - 2.0, cell - 2.0, 4.5)
            cr.set_source_rgba(1, 1, 1, 0.95)
            cr.set_line_width(2.4)
            cr.stroke()
        else:
            _round_rect(cr, x - 0.5, y - 0.5, cell + 1.0, cell + 1.0, 5.5)
            cr.set_source_rgba(1, 1, 1, 0.55)
            cr.set_line_width(1.6)
            cr.stroke()


def render_png(path, base_rgb, count=16, mode='mono', chosen=-1,
               cell=CELL, gap=GAP, pad=PAD, bg=(18, 19, 22)):
    """离屏出图。给文档、给检查脚本，也给「不想开 GIMP 就想看看」的时候。"""
    import cairo
    import scope_math as _SM   # noqa: F401  (确保 _shared 已就位)

    pal = PM.build(base_rgb, count, mode)
    cols, rows = PM.geometry(count)
    w, h = scene_size(cols, rows, cell, gap, pad)
    surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, w, h)
    cr = cairo.Context(surface)
    cr.set_source_rgb(bg[0] / 255.0, bg[1] / 255.0, bg[2] / 255.0)
    cr.rectangle(0, 0, w, h)
    cr.fill()
    _scene(cr, pal, cols, rows, hover=-1, chosen=chosen,
           cell=cell, gap=gap, pad=pad)
    surface.write_to_png(path)
    return path, pal


# ---- 行为 -------------------------------------------------------------------

def _pdb(name, **props):
    proc = Gimp.get_pdb().lookup_procedure(name)
    if proc is None:
        return None
    cfg = proc.create_config()
    for k, v in props.items():
        cfg.set_property(k, v)
    return proc.run(cfg)


def set_context_colour(rgb8_tuple, which='fg'):
    """把颜色塞进 GIMP 的上下文。返回 True 表示成功。

    `which='bg'` 走背景色。GIMP 3 的 Python 绑定不保证两个都有同名方法，
    背景色留一条 PDB 退路。
    """
    colour = Gegl.Color.new(PM.gimp_colour(rgb8_tuple))
    if which == 'bg':
        try:
            Gimp.context_set_background(colour)
            return True
        except Exception:
            return _pdb('gimp-context-set-background', color=colour) is not None
    Gimp.context_set_foreground(colour)
    return True


def colour_rgb8(colour):
    """Gegl.Color → 8 位 sRGB。

    **必须用 get_rgba_with_space()，不能用 get_rgba()。** 同一个颜色对象，
    `Gegl.Color.new('#C2410C')` 的 get_rgba() 返回 0.539/0.053/0.004 ——
    那是线性光坐标，不是我们看到的颜色（0.761/0.255/0.047）。乘 255 会得到
    一张暗红，整块色板跟着跑偏。get_rgba_with_space() 才回到 sRGB 编码值。
    """
    try:
        rgba = colour.get_rgba_with_space()
    except Exception:
        rgba = colour.get_rgba()
    return (int(round(rgba.red * 255.0)),
            int(round(rgba.green * 255.0)),
            int(round(rgba.blue * 255.0)))


def current_foreground_rgb8():
    return colour_rgb8(Gimp.context_get_foreground())


def save_gimp_palette(pal, label='Super Palette'):
    """存成 GIMP 色板（本次会话可见，色板对话框里能直接选）。

    GIMP 3 没有公开的 palette-save PDB，`gimp-palette-new` 建的色板只活在
    内存里，重启会没。所以按钮写成「存为色板（本次会话）」，不骗人。
    """
    name = '%s %s' % (label, time.strftime('%H%M%S'))
    res = _pdb('gimp-palette-new', name=name)
    palette = None
    if isinstance(res, tuple) and len(res) > 1:
        vals = res[1]
        if isinstance(vals, (list, tuple)) and vals:
            palette = vals[0]
    if palette is None:
        return None
    for item in pal:
        _pdb('gimp-palette-add-entry', palette=palette,
             entry_name='%s %s' % (item['hex'], item['name']),
             color=Gegl.Color.new(PM.gimp_colour(item['rgb'])))
    _pdb('gimp-palette-set-columns', palette=palette, columns=8)
    return name


def bake_layer(image, pal, cols, rows,
               cell=BAKE_CELL, gap=BAKE_GAP, bg=BAKE_BG):
    """把色板写成一张图层（非交互模式用）。色块之间留深灰缝，方便数格子。"""
    w = cols * cell + max(0, cols - 1) * gap
    h = rows * cell + max(0, rows - 1) * gap
    layer = Gimp.Layer.new(image, _("Super Palette"), w, h,
                           Gimp.ImageType.RGBA_IMAGE, 100.0,
                           Gimp.LayerMode.NORMAL)
    image.insert_layer(layer, None, 0)

    data = bytearray([bg[0], bg[1], bg[2], 255] * (w * h))
    for item in pal:
        x0 = item['col'] * (cell + gap)
        y0 = item['row'] * (cell + gap)
        r, g, b = item['rgb']
        row = bytes([r, g, b, 255]) * cell
        for y in range(y0, y0 + cell):
            start = (y * w + x0) * 4
            data[start:start + cell * 4] = row

    buf = layer.get_buffer()
    buf.set(Gegl.Rectangle.new(0, 0, w, h), "R'G'B'A u8", bytes(data))
    buf.flush()
    return layer


# ---- 面板 -------------------------------------------------------------------

def build_panel(base_rgb, mode='mono', count=16):
    """建一个非模态窗口。调用方负责 show_all() 并持有引用。"""
    gi.require_version('Gtk', '3.0')
    gi.require_version('Gdk', '3.0')
    from gi.repository import Gtk, Gdk

    state = {
        'base': tuple(base_rgb),
        'mode': mode if mode in PM.MODES else 'mono',
        'count': count if count in COUNTS else 16,
        'pal': [],
        'cols': 8,
        'rows': 2,
        'hover': -1,
        'chosen': -1,
        'guard': False,
        'toast_id': 0,
    }

    ST.install_css()
    win = Gtk.Window.new(Gtk.WindowType.TOPLEVEL)
    win.set_title(_("超级色板"))
    win.set_border_width(12)
    win.set_resizable(False)
    win.set_keep_above(False)
    win.set_skip_taskbar_hint(False)
    win.get_style_context().add_class('lb-dialog')

    box = ST.card(9)
    win.add(box)

    box.pack_start(ST.header("PALETTE", _("超级色板"),
                             _("基色 · 模式 · 色数")),
                   False, False, 0)

    # -- 基色行 ------------------------------------------------------------
    top = Gtk.Box.new(Gtk.Orientation.HORIZONTAL, 9)
    box.pack_start(top, False, False, 0)

    picker = Gtk.ColorButton.new()
    picker.set_use_alpha(False)
    picker.set_size_request(46, 30)
    top.pack_start(picker, False, False, 0)

    base_label = Gtk.Label.new('')
    base_label.set_xalign(0.0)
    top.pack_start(base_label, False, False, 0)

    take = Gtk.Button.new_with_label(_("取当前前景色"))
    take.set_tooltip_text(_("Use the current GIMP foreground colour as the base "
                            "colour of the palette."))
    top.pack_end(take, False, False, 0)

    # -- 模式行 ------------------------------------------------------------
    row2 = Gtk.Box.new(Gtk.Orientation.HORIZONTAL, 9)
    box.pack_start(row2, False, False, 0)

    mode_box = Gtk.ComboBoxText.new()
    for key in PM.MODES:
        mode_box.append(key, _(PM.MODE_LABELS[key]))
    row2.pack_start(mode_box, True, True, 0)

    count_box = Gtk.ComboBoxText.new()
    for n in COUNTS:
        count_box.append(str(n), _("%d 色") % n)
    count_box.set_size_request(110, -1)
    row2.pack_start(count_box, False, False, 0)

    save_btn = Gtk.Button.new_with_label(_("存为色板"))
    save_btn.set_tooltip_text(_("Create a GIMP palette from these colours, "
                                "visible in the Palettes dialog for this "
                                "session. Rename or export it there if you want "
                                "to keep it."))
    row2.pack_end(save_btn, False, False, 0)

    # -- 色板区 ------------------------------------------------------------
    area = Gtk.DrawingArea.new()
    area.add_events(Gdk.EventMask.BUTTON_PRESS_MASK |
                    Gdk.EventMask.POINTER_MOTION_MASK |
                    Gdk.EventMask.LEAVE_NOTIFY_MASK)
    box.pack_start(area, False, False, 0)

    status = Gtk.Label.new('')
    status.set_xalign(0.0)
    status.set_ellipsize(3)          # Pango.EllipsizeMode.END
    status.set_width_chars(48)
    box.pack_start(status, False, False, 0)

    toast = Gtk.Label.new('')
    toast.set_xalign(0.0)
    toast.set_ellipsize(3)
    toast.set_width_chars(48)
    box.pack_start(toast, False, False, 0)

    hint = Gtk.Label.new(_("左键 → 前景色 · 右键 → 背景色 · Shift+左键 → 复制色值"))
    hint.set_xalign(0.0)
    hint.set_line_wrap(True)
    hint.set_max_width_chars(52)
    box.pack_start(hint, False, False, 0)

    # -- 逻辑 --------------------------------------------------------------
    def show_toast(text, seconds=2.2):
        if state['toast_id']:
            GLib.source_remove(state['toast_id'])
            state['toast_id'] = 0
        toast.set_text(text)

        def clear():
            toast.set_text('')
            state['toast_id'] = 0
            return False

        state['toast_id'] = GLib.timeout_add(int(seconds * 1000), clear)

    def refresh_status():
        idx = state['hover'] if state['hover'] >= 0 else state['chosen']
        if 0 <= idx < len(state['pal']):
            status.set_text(PM.summary(state['pal'][idx]))
        elif state['pal']:
            status.set_text(_("基色 %s · %d 色") % (
                PM.hex_of(state['base']), len(state['pal'])))

    def relayout():
        cols, rows = PM.geometry(state['count'])
        w, h = scene_size(cols, rows)
        state['cols'], state['rows'] = cols, rows
        area.set_size_request(w, h)
        # 窗口 resizable=False 时，尺寸变化要显式触发一次自然尺寸重算
        try:
            win.resize(1, 1)
        except Exception:
            pass
        area.queue_draw()

    def rebuild():
        state['pal'] = PM.build(state['base'], state['count'], state['mode'])
        state['cols'], state['rows'] = PM.geometry(state['count'])
        state['hover'] = -1
        state['chosen'] = -1
        relayout()
        refresh_status()

    def set_base(rgb, quiet=False):
        state['base'] = tuple(rgb)
        state['guard'] = True
        picker.set_rgba(Gdk.RGBA(red=rgb[0] / 255.0, green=rgb[1] / 255.0,
                                 blue=rgb[2] / 255.0, alpha=1.0))
        state['guard'] = False
        base_label.set_text('%s   %s' % (PM.hex_of(rgb),
                                         PM.colour_name(rgb)))
        if not quiet:
            rebuild()

    def hit_test(x, y):
        cell, gap, pad = CELL, GAP, PAD
        for i, item in enumerate(state['pal']):
            cx = pad + item['col'] * (cell + gap)
            cy = pad + item['row'] * (cell + gap)
            if cx <= x < cx + cell and cy <= y < cy + cell:
                return i
        return -1

    def on_draw(_area, cr):
        _scene(cr, state['pal'], state['cols'], state['rows'],
               state['hover'], state['chosen'])

    def on_motion(_area, ev):
        i = hit_test(ev.x, ev.y)
        if i != state['hover']:
            state['hover'] = i
            refresh_status()
            area.queue_draw()
        return False

    def on_leave(_area, _ev):
        if state['hover'] != -1:
            state['hover'] = -1
            refresh_status()
            area.queue_draw()
        return False

    def on_press(_area, ev):
        if ev.button not in (1, 3):         # 右键=设背景色，中键等不处理
            return False
        i = hit_test(ev.x, ev.y)
        if i < 0 or i >= len(state['pal']):
            return False
        item = state['pal'][i]
        state['chosen'] = i
        shift = bool(ev.state & Gdk.ModifierType.SHIFT_MASK)
        if shift:
            clip = Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD)
            clip.set_text(item['hex'], -1)
            clip.store()
            show_toast(_("已复制 %s") % item['hex'])
        elif ev.button == 3:
            set_context_colour(item['rgb'], 'bg')
            show_toast(_("背景色 → %s  %s") % (item['hex'], item['name']))
        else:
            set_context_colour(item['rgb'], 'fg')
            show_toast(_("前景色 → %s  %s") % (item['hex'], item['name']))
        refresh_status()
        area.queue_draw()
        return True

    def on_mode(widget):
        if state['guard']:
            return
        state['mode'] = widget.get_active_id() or 'mono'
        rebuild()

    def on_count(widget):
        if state['guard']:
            return
        try:
            n = int(widget.get_active_id() or 16)
        except ValueError:
            n = 16
        state['count'] = n
        rebuild()

    def on_pick(widget):
        if state['guard']:
            return
        rgba = widget.get_rgba()
        set_base((int(round(rgba.red * 255.0)),
                  int(round(rgba.green * 255.0)),
                  int(round(rgba.blue * 255.0))))

    def on_take(_btn):
        try:
            rgb = current_foreground_rgb8()
        except Exception as exc:
            show_toast(str(exc))
            return
        set_base(rgb)
        show_toast(_("基色已取自当前前景色。"))

    def on_save(_btn):
        name = save_gimp_palette(state['pal'])
        if name:
            show_toast(_("已存为色板「%s」（本次会话可见）") % name)
        else:
            show_toast(_("GIMP 没能建出色板。"))

    area.connect('draw', on_draw)
    area.connect('motion-notify-event', on_motion)
    area.connect('leave-notify-event', on_leave)
    area.connect('button-press-event', on_press)
    mode_box.connect('changed', on_mode)
    count_box.connect('changed', on_count)
    picker.connect('color-set', on_pick)
    take.connect('clicked', on_take)
    save_btn.connect('clicked', on_save)

    mode_box.set_active_id(state['mode'])
    count_box.set_active_id(str(state['count']))
    set_base(state['base'], quiet=True)
    state['pal'] = PM.build(state['base'], state['count'], state['mode'])
    state['cols'], state['rows'] = PM.geometry(state['count'])
    w, h = scene_size(state['cols'], state['rows'])
    area.set_size_request(w, h)
    refresh_status()

    win.set_default_size(w + 24, -1)
    return win


def open_panel(image=None, drawable=None, base_rgb=None, mode='mono',
               count=16, block=False):
    """单例打开。已经开着就提到前面 —— 再次点菜单不该多出第二个面板。

    **block=True 是给插件用的，而且必须是 True。**
    GIMP 3 里每个插件是独立进程，`run()` 一返回，GIMP 就把这个进程收掉：
    窗口不再收事件、不再重绘，紧接着整块消失 —— 用户看到的就是「闪一下
    就没了」。所以面板必须在 run() 里活着：show_all() 之后进一个嵌套主
    循环，窗口被销毁时退出，run() 才返回。

    嵌套循环期间 PDB 照样通（读前景色、设前景色、建色板都验证过），因为
    libgimp 的协议收发就走默认主上下文，被这个循环一并驱动。

    窗口是独立的，GIMP 主界面不会因为这里阻塞 —— 两个进程。
    """
    win = _PANEL.get('win')
    if win is not None:
        try:
            if win.get_visible():
                win.present()
                return win
        except Exception:
            pass
        _PANEL['win'] = None

    # 面板关掉的那一瞬间，如果菜单被点过，GIMP 会把那次调用排在 run() 后面；
    # 等我们的循环退出、run() 返回，它立刻又调一次 —— 于是「关掉→自己弹回来」。
    # 关掉后极短时间内进来的调用一律当排队的那次，直接不理会。
    if time.monotonic() - _PANEL.get('closed_at', 0.0) < STALE_AFTER_CLOSE:
        return None

    if base_rgb is None:
        try:
            base_rgb = current_foreground_rgb8()
        except Exception:
            base_rgb = (62, 107, 138)
    win = build_panel(base_rgb, mode=mode, count=count)

    def _gone(*_a):
        _PANEL['win'] = None
        _PANEL['closed_at'] = time.monotonic()

    win.connect('destroy', _gone)
    _PANEL['win'] = win
    try:                                     # 非 Windows 挂 transient；Windows 显示后置顶
        import gi as _gi
        _gi.require_version('GimpUi', '3.0')
        from gi.repository import GimpUi as _GU
        _GU.init(PROC)
    except Exception:
        pass
    win.show_all()
    win.present()
    import lb_style as _LBS
    _LBS.window_transient(win, PROC)

    if block:
        loop = GLib.MainLoop()
        win.connect('destroy', lambda *_a: loop.quit())
        _PANEL['loop'] = loop
        try:
            loop.run()
        finally:
            _PANEL['loop'] = None
    return win


# ---- 非交互：直接把色板做成图层 ---------------------------------------------

def build_baked(image, base_rgb, mode='mono', count=16):
    pal = PM.build(base_rgb, count, mode)
    cols, rows = PM.geometry(count)
    return bake_layer(image, pal, cols, rows)


# ---- 注册 -------------------------------------------------------------------

class SuperPalettePlugin(Gimp.PlugIn):

    def do_set_i18n(self, procname):
        return True, 'gegl-color-ops', None

    def do_query_procedures(self):
        return [PROC]

    def do_create_procedure(self, name):
        procedure = Gimp.ImageProcedure.new(
            self, name, Gimp.PDBProcType.PLUGIN, self.run, None)
        procedure.set_image_types("RGB*")
        procedure.set_sensitivity_mask(
            Gimp.ProcedureSensitivityMask.DRAWABLE |
            Gimp.ProcedureSensitivityMask.DRAWABLES)

        try:
            choice = Gimp.Choice.new()
            for idx, key in enumerate(PM.MODES):
                choice.add(key, idx, _(PM.MODE_LABELS[key]), "")
            procedure.add_choice_argument(
                "mode", _("Colour family"),
                _("mono keeps the hue and varies lightness and chroma; the "
                  "others spread the hue around the colour wheel."),
                choice, "mono", GObject.ParamFlags.READWRITE)
        except Exception:
            procedure.add_string_argument(
                "mode", _("Colour family (mono / analogous / complement / triad)"),
                _("mono keeps the hue and varies lightness and chroma."),
                "mono", GObject.ParamFlags.READWRITE)

        procedure.add_int_argument(
            "count", _("Colours"),
            _("How many swatches to generate. The panel offers 8/16/24/32; "
              "scripts may pass anything from 4 to 48."),
            4, 48, 16, GObject.ParamFlags.READWRITE)

        procedure.add_boolean_argument(
            "from_foreground", _("Base on the foreground colour"),
            _("Use GIMP's current foreground colour. Turn this off to pass an "
              "explicit base colour instead."),
            True, GObject.ParamFlags.READWRITE)

        procedure.add_color_argument(
            "base", _("Base colour"),
            _("Used only when \"Base on the foreground colour\" is off."),
            False, Gegl.Color.new("#3E6B8A"), GObject.ParamFlags.READWRITE)

        procedure.set_menu_label(_("超级色板…"))
        procedure.add_menu_path("<Image>/SuperMrWang/Tools")
        procedure.set_attribution("SuperMrWang", "SuperMrWang", "2026")
        procedure.set_documentation(
            _("超级色板：常驻取色面板。选一个基色，铺出一整套同色系颜色 —— "
              "8 档明度 × 2 档浓淡。点色块即设为 GIMP 前景色，右键设为背景色，"
              "Shift+左键复制色值。窗口开着就一直能用，再次点菜单只是把它"
              "提到前面。"),
            _("常驻取色面板：给一个基色，出一整套同色系的颜色，点一下就换前景色。"),
            name)
        return procedure

    def run(self, procedure, run_mode, image, drawables, config, data):
        if image is None:
            return procedure.new_return_values(
                Gimp.PDBStatusType.CALLING_ERROR,
                GLib.Error(_("No image")))

        mode = config.get_property('mode') or 'mono'
        if mode not in PM.MODES:
            mode = 'mono'
        count = int(config.get_property('count') or 16)

        try:
            if config.get_property('from_foreground'):
                base = current_foreground_rgb8()
            else:
                base = colour_rgb8(config.get_property('base'))
        except Exception:
            base = (62, 107, 138)

        try:
            # 非交互 = 批处理：不建窗口，直接出一张色板图，方便脚本和回归
            if run_mode == Gimp.RunMode.NONINTERACTIVE:
                layer = build_baked(image, base, mode=mode, count=count)
                Gimp.displays_flush()
                Gimp.message(_("Super Palette: %d colours on “%s”.") % (
                    count, layer.get_name()))
                return procedure.new_return_values(
                    Gimp.PDBStatusType.SUCCESS, GLib.Error())

            open_panel(image, None, base_rgb=base, mode=mode, count=count,
                       block=True)
            return procedure.new_return_values(
                Gimp.PDBStatusType.SUCCESS, GLib.Error())
        except Exception as exc:
            Gimp.message("super-palette: %s" % exc)
            return procedure.new_return_values(
                Gimp.PDBStatusType.EXECUTION_ERROR, GLib.Error(str(exc)))


if __name__ == '__main__':
    Gimp.main(SuperPalettePlugin.__gtype__, _sys.argv)
