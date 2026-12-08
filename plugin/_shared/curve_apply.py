#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""===========================================================================
 SuperMrWang · 曲线滤镜的挂载 / attach a curve filter to a drawable
 ---------------------------------------------------------------------------
 曲线有两张嘴：对话框（自己拖）和预设菜单（点一下就套）。两条路必须落到
 **同一个算子、同一条滤镜**上，否则用户点完预设再打开对话框，会看到一张
 空白的对角线，然后一拖就把预设覆盖掉——两条曲线叠在同一个图层上还互相
 打架。

 所以「找滤镜 / 读曲线 / 写曲线」这三件事只在这里写一遍。curves.py 与
 curves-presets 都 import 这一份。

 为什么是活滤镜不是烘焙：原像素一个字节不动，重开对话框能把曲线读回来接
 着改，按 Ctrl+Z 撤得掉，也不会把用户的分层压平。要落到像素是对话框里
 那个「烘焙进本层」按钮的事，不该由预设替他决定。

 Two front ends, one operator and one filter. If the preset wrote to a
 different filter than the dialog looks for, clicking a preset and then
 opening the dialog would show a blank diagonal and the first drag would
 silently overwrite the preset. Hence this module.

 license  GPL-3.0-or-later，见工程根目录 LICENSE
 ============================================================================"""

import gi
gi.require_version('Gimp', '3.0')
from gi.repository import Gimp          # noqa: E402

try:
    from lb_i18n import _               # noqa: F811
except Exception:
    def _(s):
        return s

OUTPUT_FILTER = 'filter'
OUTPUT_REPLACE = 'replace'

FILTER_NAME = _("Curves")


def find_filter(drawable, op):
    """图层上有没有这个算子的滤镜；没有返回 None（不是抛错）。"""
    try:
        for filt in drawable.get_filters():
            if filt.get_operation_name() == op:
                return filt
    except Exception:
        pass
    return None


def load_curves(drawable, op):
    """读回已经挂在图层上的曲线串。读不到返回 None。"""
    filt = find_filter(drawable, op)
    if filt is None:
        return None
    try:
        return filt.get_config().get_property('curves') or ''
    except Exception:
        return None


def apply_curves(drawable, op, curves_str, output=OUTPUT_FILTER, limit=None):
    """把曲线串写到滤镜栈上。output=replace 时顺便烘焙进像素。

    limit 是 {算子属性名: 浮点}（只有 lchpull 有），一次写进同一份配置里——
    门槛和曲线必须同进同退，否则重开对话框时曲线还在、门槛丢了。

    已有同算子的滤镜就地改，不再 append：append 第二条不会报错，而是两条
    叠着算，画面上是「曲线套曲线」，用户完全看不出发生了什么。
    """
    filt = find_filter(drawable, op)
    fresh = filt is None
    if fresh:
        filt = Gimp.DrawableFilter.new(drawable, op, FILTER_NAME)
    cfg = filt.get_config()
    cfg.set_property('curves', curves_str)
    for key, val in (limit or {}).items():
        cfg.set_property(key, float(val))
    filt.update()
    if fresh:
        drawable.append_filter(filt)
    if output == OUTPUT_REPLACE:
        drawable.merge_filter(filt)
        return None
    return filt


def load_limit(drawable, op, default):
    """从图层上已有的滤镜读回门槛。读不到就用 default 的一份拷贝。"""
    out = dict(default)
    filt = find_filter(drawable, op)
    if filt is None:
        return out
    cfg = filt.get_config()
    for key in out:
        try:
            out[key] = float(cfg.get_property(key))
        except Exception:
            pass
    return out
