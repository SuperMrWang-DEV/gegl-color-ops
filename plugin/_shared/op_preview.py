#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""===========================================================================
 SuperMrWang · 算子直写像素 / bake an operation into pixels
 ---------------------------------------------------------------------------
 purpose   蒙版 / 通道没有滤镜栈，只能把算子算进像素；这里就是那条路。
           Masks and channels have no filter stack, so an operation has to be
           computed straight into the pixels — that is what bake() does.

 usage     op_preview.bake(drawable, 'lb:rgb-domain-grayscale', {'red': 40})
           hexv = op_preview.colour_hex(color)

 note      图层走 Gimp.DrawableFilter；蒙版 / 通道往 buffer 上挂滤镜不报错
           但 get_filters() 恒空（实测 3.2.8），所以这里走临时 GEGL 图。
           Layers use a drawable filter; masks and channels need the GEGL graph.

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
