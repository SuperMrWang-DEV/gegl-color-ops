#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""===========================================================================
 SuperMrWang · 算子预览 / operation preview
 ---------------------------------------------------------------------------
 purpose   给自绘对话框做「真预览」：把目标图层缩到预览尺寸，挂上本项目的
           内置算子，烘焙，拿回 RGBA 交给 GdkPixbuf。
           A real preview for hand-drawn dialogs: shrink the target layer, run
           one of this project's operations on it, bake, and hand RGBA back to
           GdkPixbuf.

 usage     pv = OpPreview(image, drawable, 'lb:rgb-domain-grayscale', edge=440)
           w, h, rgba = pv.render({'red': 40, 'yellow': 60, ...})
           image_widget.set_from_pixbuf(op_preview.pixbuf(rgba, w, h))

 note      为什么不像别的插件那样每次「复制图层 → 缩放 → 挂滤镜 → 烘焙」：
           那条路每一步都要在 GIMP 里新建一个整幅图层，4000px 的图上拖一次
           滑块就是几百毫秒。这里只在**第一次**做一遍，把缩放后的像素留成
           一块 GEGL 缓冲；之后每次改参数只跑一遍 buffer-source → 算子，
           320×240 十几毫秒，滑块才跟得住手。
           The first render pays for one scaled copy; later parameter changes
           only re-run the op on a plain GEGL buffer.

 license   GPL-3.0-or-later，见工程根目录 LICENSE
 ==========================================================================="""

import os
import sys

import gi
gi.require_version('Gegl', '0.4')
from gi.repository import Gegl, Gimp

Gegl.init()

_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)

import mask_io as MI           # noqa: E402

try:
    from lb_i18n import _      # noqa: F811
except Exception:
    def _(s):
        return s

FMT = "R'G'B'A u8"


def fit(w, h, edge):
    """按长边缩到 edge，比例不变。"""
    if w >= h:
        return max(1, int(edge)), max(1, int(round(h * edge / float(w))))
    return max(1, int(round(w * edge / float(h)))), max(1, int(edge))


def pixbuf(rgba, w, h):
    """RGBA 字节 → GdkPixbuf（8 位，带 alpha）。"""
    from gi.repository import GdkPixbuf
    return GdkPixbuf.Pixbuf.new_from_bytes(
        GLib_Bytes(rgba), GdkPixbuf.Colorspace.RGB, True, 8, w, h, w * 4)


def GLib_Bytes(data):
    """GLib.Bytes 包一层：单独拎出来方便无头回归里替换。"""
    from gi.repository import GLib
    return GLib.Bytes.new(bytes(data))


def colour_hex(colour):
    """Gegl.Color → '#RRGGBB'（sRGB 8 位）。

    **必须用 get_rgba_with_space()，不能用 get_rgba()。** 同一个颜色对象，
    `Gegl.Color.new('#C2410C')` 的 get_rgba() 返回线性光坐标，乘 255 会得到
    一张暗红；get_rgba_with_space() 才回到 sRGB。
    """
    try:
        rgba = colour.get_rgba_with_space()
    except Exception:
        try:
            rgba = colour.get_rgba()
        except Exception:
            return None
    return '#%02X%02X%02X' % (int(round(rgba.red * 255.0)),
                              int(round(rgba.green * 255.0)),
                              int(round(rgba.blue * 255.0)))


def rgba_of(hex_text):
    """'#RRGGBB' → Gdk.RGBA（颜色按钮收这一种）。"""
    from gi.repository import Gdk
    c = Gdk.RGBA()
    if not c.parse(str(hex_text)):
        c.parse('#FFFFFF')
    return c


def canvas_pixbuf(rgba, w, h, cw, ch):
    """把预览缩放到画布尺寸（拖动中出的是低分辨率草稿）。"""
    pb = pixbuf(rgba, w, h)
    if (w, h) == (cw, ch):
        return pb
    from gi.repository import GdkPixbuf
    return pb.scale_simple(cw, ch, GdkPixbuf.InterpType.BILINEAR)


class OpPreview(object):
    """一个图层 + 一个算子 = 可以反复重算的预览。"""

    def __init__(self, image, drawable, op, edge=440):
        self.image = image
        self.drawable = drawable
        self.op = op
        self.edge = int(edge)
        self.width = self.height = 0
        self.buffer = None      # 缩放后的源缓冲（只建一次）
        self.source_rgba = None  # 同一份像素的 bytes 形式，供原图半屏用
        self.rect = None
        self.cache_key = None

    # -- 源缓冲 --------------------------------------------------------------
    def source_ready(self):
        try:
            return self.buffer is not None
        except Exception:
            return False

    def _build_source(self):
        """缩一份像素下来 → 建 GEGL 缓冲。

        缩放走 mask_io 的「临时图层 + gimp-layer-scale」（毫秒级，Python 里自己
        插值 4000px 要几十秒），整段关 undo：临时图层不该进用户的历史。
        """
        dw, dh = self.drawable.get_width(), self.drawable.get_height()
        pw, ph = fit(dw, dh, self.edge)
        self.image.undo_disable()
        try:
            w, h, rgba = MI.read_drawable_rgba(self.drawable, max(pw, ph),
                                               exact=(pw, ph))
        finally:
            self.image.undo_enable()

        self.width, self.height = w, h
        self.rect = Gegl.Rectangle.new(0, 0, w, h)
        buf = Gegl.Buffer.new(FMT, 0, 0, w, h)
        buf.set(self.rect, FMT, rgba)
        self.buffer = buf
        # 同一份像素留一份 Python bytes：分屏对比画「原图」半边时直接用，
        # 不必再跑一遍 GEGL 图，也不必再碰图层。
        self.source_rgba = bytes(rgba)
        return True

    # -- 渲染 ----------------------------------------------------------------
    def render(self, props):
        """按给定算子参数渲一遍，返回 (w, h, RGBA 字节)；失败抛异常。

        目标不是图层（蒙版 / 通道）时由调用方自己决定不调这个函数 ——
        蒙版没有自己的颜色空间，预览会误导人。
        """
        if self.buffer is None:
            self._build_source()

        root = Gegl.Node.new()
        src = root.create_child("gegl:buffer-source")
        src.set_property("buffer", self.buffer)
        node = root.create_child(self.op)
        for k, v in (props or {}).items():
            try:
                node.set_property(k, v)
            except Exception:
                pass          # 算子升级后多/少一个属性不该把预览弄崩
        src.connect_to("output", node, "input")

        out = Gegl.Buffer.new(FMT, 0, 0, self.width, self.height)
        # 第三个参数是 blit 的缩放档位，**必须给 0.0**（= 原尺寸）。
        # 给 1.0 时只写进左上角四分之一：64×48 的图只回 32×12 行，
        # 预览就变成了「小图贴左上角、右下全空」。
        node.blit_buffer(out, self.rect, 0.0, Gegl.AbyssPolicy.NONE)
        data = out.get(self.rect, 1.0, FMT, Gegl.AbyssPolicy.NONE)
        return self.width, self.height, data

    # -- 原图（分屏对比用） --------------------------------------------------
    def original(self):
        """返回未过算子的预览像素 (w, h, RGBA bytes)，与 render() 同尺寸。

        和 render() 共用同一份 source buffer：第一次调用会建源缓冲，之后
        只是把那份 bytes 交出去，不重跑 GEGL、不碰图层，所以拖动分屏线时
        原图半边零成本。
        """
        if self.buffer is None:
            self._build_source()
        return self.width, self.height, self.source_rgba


# ---- 原图 / 效果 分屏对比 ---------------------------------------------------

def draw_compare(cr, w, h, result, original, split=0.5, labels=None):
    """在 Cairo 上下文里画「左原图 / 右效果」分屏，返回分割线像素 x。

    result / original 是等尺寸的 (w, h, RGBA bytes)；调用方负责在建好
    GdkPixbuf 后传入。分割线本身带一个握把，表示可拖动。
    """
    from gi.repository import Gdk
    split = min(0.95, max(0.05, float(split)))
    cut = int(round(w * split))

    cr.save()
    # 左：原图。pixbuf 是预览尺寸，必须缩放到绘图区实际分配尺寸，
    # 否则只贴左上角一小块（和单图预览里 cr.scale 那一步是同一个坑）。
    if original is not None and cut > 0:
        cr.save()
        cr.rectangle(0, 0, cut, h)
        cr.clip()
        cr.scale(w / float(original.get_width()),
                 h / float(original.get_height()))
        Gdk.cairo_set_source_pixbuf(cr, original, 0, 0)
        cr.paint()
        cr.restore()
    # 右：效果
    if result is not None and cut < w:
        cr.save()
        cr.rectangle(cut, 0, w - cut, h)
        cr.clip()
        cr.scale(w / float(result.get_width()),
                 h / float(result.get_height()))
        Gdk.cairo_set_source_pixbuf(cr, result, 0, 0)
        cr.paint()
        cr.restore()

    # 分割线 + 握把
    cr.set_source_rgba(1, 1, 1, 0.92)
    cr.set_line_width(2)
    cr.move_to(cut + 0.5, 0)
    cr.line_to(cut + 0.5, h)
    cr.stroke()
    hy = h * 0.5
    cr.set_source_rgba(0, 0, 0, 0.45)
    cr.rectangle(cut - 9, hy - 15, 18, 30)
    cr.fill()
    cr.set_source_rgba(1, 1, 1, 0.92)
    cr.rectangle(cut - 7, hy - 13, 14, 26)
    cr.fill()
    cr.set_source_rgba(0, 0, 0, 0.72)
    for dx in (-3, 0, 3):
        cr.rectangle(cut + dx - 0.5, hy - 5, 1, 10)
        cr.fill()

    if labels:
        cr.set_font_size(12)
        for text, x in ((labels[0], 8), (labels[1], cut + 8)):
            if not text:
                continue
            cr.set_source_rgba(0, 0, 0, 0.55)
            cr.rectangle(x - 4, 6, 13 * len(text) + 8, 22)
            cr.fill()
            cr.set_source_rgba(1, 1, 1, 0.95)
            cr.move_to(x, 21)
            cr.show_text(text)
    cr.restore()
    return cut


class SplitCompare(object):
    """给 OpPreview 对话框用的分屏对比控制器（状态 + 鼠标拖动）。

    用法（对话框里）：

        cmp = OPV.SplitCompare(pv, lambda: ctx['pixbuf'], labels=(_('原图'), _('效果')))
        preview_head.add(cmp.button())      # 开关放进预览卡片标题栏
        cmp.connect(parea)                  # 绑定拖动

        def on_draw(w, cr):
            ...
            if cmp.active:
                cmp.draw(cr, w, ctx['pixbuf'])
                return False
            # 原来的单图绘制

    开关关闭时完全不插入绘制路径，原来的预览行为一字不改。
    """

    def __init__(self, preview, result_pixbuf, labels=None, split=0.5):
        self.preview = preview
        self.result_pixbuf = result_pixbuf
        self.labels = labels
        self.split = split
        self.active = False
        self.dragging = False
        self._button = None

    def button(self):
        """返回一个 ToggleButton「对比」，按下去切分屏。"""
        from gi.repository import Gtk
        if self._button is None:
            self._button = Gtk.ToggleButton(label=_("对比"))
            self._button.set_tooltip_text(
                _("按住并左右拖动分割线，看原图 / 效果的分界"))
            self._button.connect('toggled', self._on_toggled)
        return self._button

    def _on_toggled(self, btn):
        self.active = btn.get_active()
        parent = btn.get_parent()
        area = None
        if parent is not None:
            # 按钮和绘图区在同一个卡片里，向上找包含它的 Box
            top = parent.get_toplevel()
            for w in self._walk(top):
                if hasattr(w, 'get_allocation') and hasattr(w, 'queue_draw') \
                        and getattr(w, '_lb_compare_area', False):
                    area = w
                    break
        if area is not None:
            area.queue_draw()

    @staticmethod
    def _walk(widget):
        if widget is None:
            return
        yield widget
        if hasattr(widget, 'get_children'):
            for child in widget.get_children():
                for x in SplitCompare._walk(child):
                    yield x

    def connect(self, area):
        """让绘图区能拖动分屏线；只在这里设置事件掩码。"""
        from gi.repository import Gdk
        area._lb_compare_area = True
        area.set_events(area.get_events()
                        | Gdk.EventMask.BUTTON_PRESS_MASK
                        | Gdk.EventMask.BUTTON1_MOTION_MASK
                        | Gdk.EventMask.BUTTON_RELEASE_MASK)
        area.connect('button-press-event', self._on_press)
        area.connect('motion-notify-event', self._on_motion)
        area.connect('button-release-event', self._on_release)
        return area

    def _on_press(self, area, event):
        if not self.active:
            return False
        self.dragging = True
        self._move(area, event)
        return True

    def _on_motion(self, area, event):
        if not self.dragging:
            return False
        self._move(area, event)
        return True

    def _on_release(self, area, event):
        if not self.dragging:
            return False
        self.dragging = False
        return True

    def _move(self, area, event):
        aw = area.get_allocated_width()
        if aw <= 0:
            return
        self.split = min(0.95, max(0.05, event.x / float(aw)))
        area.queue_draw()

    def draw(self, cr, area, result=None):
        """画分屏。area 为 Gtk.DrawingArea，result 为当前效果 Pixbuf。"""
        aw = area.get_allocated_width()
        ah = area.get_allocated_height()
        if aw <= 0 or ah <= 0:
            return
        w, h, rgba = self.preview.original()
        original = pixbuf(rgba, w, h) if rgba else None
        if result is None:
            result = self.result_pixbuf()
        # draw_compare 内部按 (0,0,w,h) 画；调用方的 on_draw 已经做过
        # cr.scale 把预览像素铺满画布，所以这里先把那个变换撤掉。
        cr.save()
        cr.identity_matrix()
        draw_compare(cr, aw, ah, result, original, self.split, self.labels)
        cr.restore()


def previewable(drawable):
    """只有图层能做预览；蒙版 / 通道 / 图层组返回 False。"""
    try:
        return isinstance(drawable, Gimp.Layer) and not drawable.is_group()
    except Exception:
        return False


def _flat_format(drawable):
    """蒙版 / 通道只有一张平面；图层按 RGBA 走。"""
    try:
        if isinstance(drawable, Gimp.LayerMask):
            return "Y float"
    except Exception:
        pass
    if isinstance(drawable, Gimp.Channel):
        return "Y float"
    return "R'G'B'A float"


def bake(drawable, op, props):
    """把算子直接算进像素（蒙版 / 通道没有滤镜栈时用这条路）。

    GIMP 3 的滤镜栈只作用于图层：往蒙版上 append 一条滤镜，API 不报错，但
    get_filters() 始终为空、渲染也不受影响（实测 3.2.8）。蒙版本来就是
    「滤镜一挂即写死」的语义，所以这里老实走一遍临时 GEGL 图再写回缓冲。
    """
    buf = drawable.get_buffer()
    w, h = drawable.get_width(), drawable.get_height()
    _, ox, oy = drawable.get_offsets()
    rect = Gegl.Rectangle.new(ox, oy, w, h)
    fmt = _flat_format(drawable)

    src = Gegl.Buffer.new(fmt, ox, oy, w, h)
    src.set(rect, fmt, buf.get(rect, 1.0, fmt, Gegl.AbyssPolicy.NONE))

    root = Gegl.Node.new()
    node_src = root.create_child("gegl:buffer-source")
    node_src.set_property("buffer", src)
    node = root.create_child(op)
    for k, v in (props or {}).items():
        try:
            node.set_property(k, v)
        except Exception:
            pass
    node_src.connect_to("output", node, "input")

    out = Gegl.Buffer.new(fmt, ox, oy, w, h)
    node.blit_buffer(out, rect, 0.0, Gegl.AbyssPolicy.NONE)

    buf.set(rect, fmt, out.get(rect, 1.0, fmt, Gegl.AbyssPolicy.NONE))
    buf.flush()
    drawable.update(ox, oy, w, h)
