#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""===========================================================================
 SuperMrWang · 主画布实时跟随 / live canvas for the no-preview variants
 ---------------------------------------------------------------------------
 「无预览」版插件去掉了对话框里的缩略图，但那不等于只能盲调：把参数直接
 挂到原图层上方的一条临时副本上，主画布就会跟着滑块每一帧变。这个模块是
 那件事的唯一实现，八个套壳插件共用（curves 有自己的版本，语义相同）。

 为什么是副本而不是给原图层挂滤镜：
   这一版 GIMP 没有 remove_filter，滤镜一旦挂到原图层就撤不掉。副本可以
   直接 remove_layer，关窗（包括取消）之后原图一个字节都不变。

 用法（三行，都在对话框里）：
   ctx['live'] = LC.attach(image, drawable, OP, lambda: props_of(st))
   ...refresh 里...  LC.sync(ctx['live'], props_of(st))
   ...show_dialog 收尾... LC.end(ctx.get('live'))

 任何一步失败都只让画布不实时，绝不让对话框打不开：attach 捕获异常返回
 None，后续 sync/end 见到 None 直接跳过。

 license   GPL-3.0-or-later，见工程根目录 LICENSE
 ==========================================================================="""

import gi

gi.require_version('Gimp', '3.0')
from gi.repository import Gimp          # noqa: E402
from gi.repository import GObject       # noqa: E402

LIVE_LAYER_NAME = '__lb_live_canvas__'   # 临时副本层的名字，便于事后排查

_FLOATS = tuple(t for t in (getattr(GObject, 'TYPE_DOUBLE', None),
                            getattr(GObject, 'TYPE_FLOAT', None)) if t)
_INTS = tuple(t for t in (getattr(GObject, 'TYPE_INT', None),
                          getattr(GObject, 'TYPE_INT64', None),
                          getattr(GObject, 'TYPE_LONG', None)) if t)


def find_filter(drawable, op):
    """图层上有没有这个算子的滤镜；没有返回 None（不抛错）。"""
    try:
        for filt in drawable.get_filters():
            if filt.get_operation_name() == op:
                return filt
    except Exception:
        pass
    return None


def _put(cfg, key, val):
    """按属性的 GType 落值。

    各插件给的 dict 是「算子属性名 → Python 值」，但同一个值可能是 int、
    float、str、bool、Gegl.Color。GEGL 的配置对象对类型很挑（半径给 40.0
    会被当非法），所以先问 pspec 要类型再转，转不了的按原值试一次。
    """
    spec = None
    try:
        spec = cfg.find_property(key)
    except Exception:
        pass
    try:
        if spec is None:
            cfg.set_property(key, val)
            return
        vt = spec.value_type
        if vt == GObject.TYPE_STRING:
            cfg.set_property(key, str(val))
        elif vt == GObject.TYPE_BOOLEAN:
            cfg.set_property(key, bool(val))
        elif vt in _FLOATS:
            cfg.set_property(key, float(val))
        elif vt in _INTS:
            cfg.set_property(key, int(round(float(val))))
        else:
            # 枚举（Choice）、Gegl.Color、字符串枚举…原样交出去
            cfg.set_property(key, val)
    except Exception:
        try:
            cfg.set_property(key, val)
        except Exception:
            pass


def sync(state, props):
    """把最新参数写到副本层的滤镜上，主画布随即重画。"""
    if not state or state.get('layer') is None:
        return
    image, layer = state['image'], state['layer']
    image.undo_disable()
    try:
        # copy() 会把原图层的滤镜一起带过来：能复用就只改参数，绝不叠第二条
        filt = find_filter(layer, state['op'])
        fresh = filt is None
        if fresh:
            filt = Gimp.DrawableFilter.new(layer, state['op'], "live canvas")
        cfg = filt.get_config()
        for key, val in (props or {}).items():
            _put(cfg, key, val)
        filt.update()
        if fresh:
            layer.append_filter(filt)
        state['filter'] = filt
    finally:
        image.undo_enable()
    try:
        Gimp.displays_flush()      # 不刷这一下主画布要等下次重绘
    except Exception:
        pass


def begin(image, drawable, op, props):
    """原图层上方插一条临时副本并挂上滤镜。失败返回 None。"""
    parent = None
    try:
        parent = drawable.get_parent()
    except Exception:
        pass
    try:
        pos = max(0, image.get_item_position(drawable))
    except Exception:
        pos = 0
    # 3.2 里 Image 没有 get_active_layer（只有 get_selected_layers），记一份
    # 选区，关窗时还回去；拿不到就算了，不影响画布本身
    try:
        active = list(image.get_selected_layers() or [])
    except Exception:
        active = []

    layer = None
    image.undo_disable()
    try:
        layer = drawable.copy()
        image.insert_layer(layer, parent, pos)   # 同 idx 插 = 压在原图层上方
        layer.set_name(LIVE_LAYER_NAME)
    except Exception:
        layer = None
    finally:
        image.undo_enable()

    if layer is None:
        return None
    state = {'image': image, 'layer': layer, 'op': op, 'active': active,
             'filter': None}
    try:
        sync(state, props)
    except Exception:
        end(state)
        return None
    return state


def attach(image, drawable, op, props_of):
    """begin 的安全壳：只在真正的图层上开，报错不挡对话框。"""
    try:
        if not isinstance(drawable, Gimp.Layer):
            return None            # 通道 / 选区蒙版没有 copy→图层这条路
        return begin(image, drawable, op, props_of())
    except Exception as exc:
        try:
            Gimp.message("live canvas: %s" % exc)
        except Exception:
            pass
        return None


def end(state):
    """退出对话框：删掉临时层，恢复原来的活动图层。"""
    if not state:
        return
    image, layer = state['image'], state.get('layer')
    # 先断掉引用：去抖定时器可能还挂着，那一帧会拿已删的层去 sync
    state['layer'] = None
    if layer is None:
        return
    image.undo_disable()
    try:
        image.remove_layer(layer)
    except Exception:
        pass
    finally:
        image.undo_enable()
    try:
        if state.get('active'):
            image.set_selected_layers(state['active'])
    except Exception:
        pass
    try:
        Gimp.displays_flush()
    except Exception:
        pass
