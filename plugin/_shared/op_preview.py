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
