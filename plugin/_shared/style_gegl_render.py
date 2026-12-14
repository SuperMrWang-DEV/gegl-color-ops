# -*- coding: utf-8 -*-
"""用 lb:layer-style 算子同步渲染一张预览（对话框缩略图用）。

和最终挂到图层上的滤镜是**同一个算子、同一份属性**，所以预览和结果逐像素
一致 —— 这正是单滤镜架构的要点。纯 GEGL 图（buffer-source → op → blit），
不经过 GIMP 图层栈，也不开后台线程：C 算子本身够快，主线程同步算一帧即可。

用法：
    import style_gegl_render as GR
    data = GR.render_rgba_bytes(rgba, w, h, props)   # -> R'G'B'A u8 bytes
"""
import gi

gi.require_version('Gegl', '0.4')
from gi.repository import Gegl               # noqa: E402

Gegl.init()   # babl_format() 必须先初始化，否则 babl_fatal

try:
    from lb_i18n import _                     # noqa: F401
except Exception:
    def _(s):
        return s

OP = "lb:layer-style"
FMT = "R'G'B'A float"          # 算子按 float 算；进出都用 float 避免 8 位往返
FMT_U8 = "R'G'B'A u8"


def _coerce(node, key, val):
    """按 pspec 类型落 GEGL 属性。

    颜色：style_to_props 给的是 '#RRGGBB' 字符串，但裸 Gegl.Node 的
    set_property 收不了 gchararray→GeglColor（静默忽略、退回算子默认色，
    设蓝色却渲染成红色）。必须先转成 Gegl.Color 对象再设。

    Gimp 的 DrawableFilter config 同样解析不了字符串（2026-12 实测：外发光
    设红色，滤镜里读回仍是算子默认的黄色），所以插件落地那条路
    （layer-style.py 的 _put_prop）也做了同样的转换。
    """
    try:
        if isinstance(val, str) and val.startswith("#"):
            node.set_property(key, Gegl.Color.new(val))
        else:
            node.set_property(key, val)
    except Exception:
        pass


def render_float(rgba, w, h, props):
    """rgba: (h,w,4) float32 0..1 ndarray；props: 属性名→值。返回 float 数组。"""
    import numpy as np

    src = Gegl.Buffer.new(FMT, 0, 0, w, h)
    rect = Gegl.Rectangle.new(0, 0, w, h)
    src.set(rect, FMT, np.ascontiguousarray(rgba, dtype='float32').tobytes())

    root = Gegl.Node.new()
    nsrc = root.create_child("gegl:buffer-source")
    nsrc.set_property("buffer", src)
    node = root.create_child(OP)
    for k, v in (props or {}).items():
        _coerce(node, k, v)
    nsrc.connect_to("output", node, "input")

    out = Gegl.Buffer.new(FMT, 0, 0, w, h)
    node.blit_buffer(out, rect, 0.0, Gegl.AbyssPolicy.NONE)
    raw = out.get(rect, 1.0, FMT, Gegl.AbyssPolicy.NONE)
    return np.frombuffer(bytes(bytearray(raw)), dtype='float32').reshape(h, w, 4)


def render_rgba_bytes(rgba, w, h, props):
    """同上，返回 R'G'B'A u8 bytes（对话框 pixbuf 用）。"""
    import numpy as np

    out = render_float(rgba, w, h, props)
    a = np.clip(out * np.float32(255.0) + np.float32(0.5), 0, 255)
    return a.astype(np.uint8).tobytes()
