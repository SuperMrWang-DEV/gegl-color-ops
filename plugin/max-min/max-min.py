#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""===========================================================================
 SuperMrWang · 最大值 / 最小值 —— GIMP 3 Python 插件
 ---------------------------------------------------------------------------
 purpose   形态学的膨胀与腐蚀，也就是 Photoshop「滤镜 → 其它 → 最大值 /
           最小值」的等价物：每个像素取邻域内最大（最大值）或最小值
           （最小值）。最大值把亮区往外推、吞掉暗处的小点；最小值反过来
           收亮区、啃掉残留的白边。
           Morphological dilate / erode — Photoshop's Maximum / Minimum.

 menu      SuperMrWang → Mask → Max-Min → 最大值 / 最小值（UI）
           图层右键 → SuperMrWang → Mask → Max-Min → 最大值 / 最小值（UI）

 usage     选一个图层或图层蒙版，点菜单项，在对话框里选：

             模式      最大值（膨胀） / 最小值（腐蚀）
             半径      1–100 像素，r=1 即 3×3，边缘向外长一圈
             形状      方形（方窗） / 圆形（圆盘）
             影响 alpha 默认关：PS 同样不动图层透明度

           在图层上，结果是**非破坏**的：以 GEGL 滤镜的形式挂在图层上，在
           图层面板的滤镜列表里双击就能改参数、眼睛图标可以随时关掉。
           蒙版和通道没有滤镜栈（GIMP 3 实测：往蒙版 append 一条滤镜，API
           不报错但渲染不受影响），所以这两类目标是直接写像素，靠撤销退回。

 note      GIMP 3.2 已经不带这个功能了：gegl:dilate / gegl:erode 属于
           GEGL 的 workshop 算子，官方 Windows 构建没有编译进来，
           plug-in-dilate / plug-in-erode 也在 2.10 之后移除。所以这里用的是
           本项目自己的算子 lb:max-min（ops/max-min），不是转调原生。

           为什么不做色彩管理：PS 的这两个滤镜同样是直接对通道值取极值，
           不换算到线性光。跟着它的语义走，彩色图上才会得到一样的偏色。
           逐通道独立运算，所以红蓝交界处会出现 PS 上熟悉的那种紫边。

           单色蒙版 / 通道是这两个滤镜最合适的用法：蒙版只有一张灰度平面，
           取极值就是纯粹的「扩边 / 收边」，不会有任何偏色。

           性能：方窗可分离，3MP 图 r=1 与 r=100 都只要几十毫秒；圆盘
           不能分离，代价随半径线性增长（3MP、r=100 约 1.2 秒）。

 license   GPL-3.0-or-later，见工程根目录 LICENSE
 ==========================================================================="""

import array
import os
import sys

import gi
gi.require_version('Gimp', '3.0')
gi.require_version('Gegl', '0.4')
from gi.repository import Gimp, GLib, GObject, Gegl

# 插件进程是独立的，不调用这一步的话创建 Gegl.Node 会直接段错误
# （在 python-eval 里跑同一段代码不会，所以很容易漏）。
Gegl.init()

# 多语言 helper 在 plugin/_shared/ 下：仓库里是 ../_shared，安装后是 ./_shared
_HERE = os.path.dirname(os.path.abspath(__file__))
for _cand in (os.path.join(_HERE, '_shared'),
              os.path.normpath(os.path.join(_HERE, '..', '_shared'))):
    if os.path.isdir(_cand):
        sys.path.insert(0, _cand)
        break
from lb_i18n import _           # noqa: E402  自有 gettext 域 + 语言取自 GLib

import lb_dialog as _dialog

OP = 'lb:max-min'


MODES = [
    ('maximum', _("Maximum (dilate: bright areas grow)")),
    ('minimum', _("Minimum (erode: bright areas shrink)")),
]

SHAPES = [
    ('square', _("Square ((±r, ±r) window)")),
    ('round', _("Round (disc of radius r)")),
]


# ---- 动作 / the action ------------------------------------------------------

def find_filter(drawable):
    """图层上已有的 max-min 滤镜；没有返回 None。"""
    try:
        for filt in drawable.get_filters():
            if filt.get_operation_name() == OP:
                return filt
    except Exception:
        pass
    return None


def load_state(drawable):
    """图层上已有 max-min 滤镜时读回它的参数；没有返回 None。

    重开对话框（菜单再点一次，或「以插件界面编辑」）拿这个做初始值。
    不读回的话控件退回默认值，一点应用就把上次调好的参数覆盖了。
    """
    filt = find_filter(drawable)
    if filt is None:
        return None
    try:
        cfg = filt.get_config()
        return {
            'mode': cfg.get_property('mode') or 'maximum',
            'radius': int(cfg.get_property('radius') or 1),
            'shape': cfg.get_property('shape') or 'square',
            'affect_alpha': bool(cfg.get_property('affect-alpha')),
        }
    except Exception:
        return None


def _props(mode, radius, shape, affect_alpha):
    return {'mode': mode, 'radius': int(radius), 'shape': shape,
            'affect-alpha': bool(affect_alpha)}


def _apply_to_mask(drawable, props):
    """蒙版 / 通道：直接算完写回像素。

    GIMP 3 的滤镜栈只作用于图层：往蒙版上 append 一条滤镜，API 不报错，
    但 get_filters() 始终为空，渲染也不受影响（实测 3.2.8）。蒙版在 GIMP
    里本来就是「滤镜一挂即写死」的语义，所以这里老实走一遍临时 GEGL 图，
    结果写回缓冲。格式取 Y float，8 位蒙版往返仍是同一字节。
    Masks carry no filter stack in GIMP 3, so bake the result instead.
    """
    buf = drawable.get_buffer()
    w, h = drawable.get_width(), drawable.get_height()
    _, ox, oy = drawable.get_offsets()
    rect = Gegl.Rectangle.new(ox, oy, w, h)
    fmt = "Y float"

    src = Gegl.Buffer.new(fmt, ox, oy, w, h)
    src.set(rect, fmt, buf.get(rect, 1.0, fmt, Gegl.AbyssPolicy.NONE))

    root = Gegl.Node.new()
    node_src = root.create_child("gegl:buffer-source")
    node_src.set_property("buffer", src)
    node = root.create_child(OP)
    for k, v in props.items():
        node.set_property(k, v)
    node_src.connect_to("output", node, "input")

    out = Gegl.Buffer.new(fmt, ox, oy, w, h)
    node.blit_buffer(out, rect, 0, Gegl.AbyssPolicy.NONE)

    buf.set(rect, fmt, out.get(rect, 1.0, fmt, Gegl.AbyssPolicy.NONE))
    buf.flush()
    drawable.update(ox, oy, w, h)


def _apply_to_layer(drawable, props, label):
    """图层：挂一条非破坏滤镜，参数随时可改、可关掉。已有同算子就改同一条。"""
    filt = find_filter(drawable)
    fresh = filt is None
    if fresh:
        try:
            filt = Gimp.DrawableFilter.new(drawable, OP, label)
        except Exception:
            raise RuntimeError(
                _("The lb:max-min operation is missing; install the module from "
                  "dist/ first."))
    cfg = filt.get_config()
    for k, v in props.items():
        cfg.set_property(k, v)
    filt.update()
    if fresh:
        drawable.append_filter(filt)
    return filt


def max_min(image, drawable, mode='maximum', radius=1, shape='square',
            affect_alpha=False):
    """图层挂滤镜；蒙版 / 通道直接写像素。"""
    if drawable is None:
        raise RuntimeError(_("Nothing to work on: no drawable."))
    if drawable.is_group():
        raise RuntimeError(
            _("A layer group has no pixels of its own; pick a raster layer or "
              "its mask."))

    props = _props(mode, radius, shape, affect_alpha)
    label = _("Maximum") if mode == 'maximum' else _("Minimum")
    is_layer = isinstance(drawable, Gimp.Layer)

    image.undo_group_start()
    try:
        if is_layer:
            filt = _apply_to_layer(drawable, props, label)
        else:
            filt = None
            _apply_to_mask(drawable, props)
        try:
            image.set_selected_layers([drawable])
        except Exception:
            pass
    finally:
        image.undo_group_end()

    Gimp.displays_flush()
    try:
        shape_txt = _("Square") if shape == 'square' else _("Round")
        if is_layer:
            msg = _('Added "%(label)s": radius %(radius)d, %(shape)s. This is a '
                    'non-destructive filter — double-click it in the layer\'s '
                    'filter list to change the parameters, or use the eye icon '
                    'to switch it off.') % dict(label=label, radius=radius,
                                                shape=shape_txt)
        else:
            msg = _('Applied "%(label)s" to the %(target)s: radius %(radius)d, '
                    '%(shape)s. Masks and channels have no filter stack, so the '
                    'result was written into the pixels (undo reverts it).') % dict(
                        label=label, radius=radius, shape=shape_txt,
                        target=_("mask") if isinstance(drawable, Gimp.LayerMask)
                        else _("channel"))
        Gimp.message(msg)
    except Exception:
        pass
    return filt


# ---- 程序包装 / procedure wrapper ------------------------------------------

class MaxMinPlugin(Gimp.PlugIn):

    def do_set_i18n(self, procname):
        return True, 'gegl-color-ops', None

    def do_query_procedures(self):
        return ['lb-plugin-max-min']

    def do_create_procedure(self, name):
        procedure = Gimp.ImageProcedure.new(
            self, name, Gimp.PDBProcType.PLUGIN, self.run, None)
        procedure.set_image_types("RGB*, GRAY*")
        procedure.set_sensitivity_mask(Gimp.ProcedureSensitivityMask.DRAWABLE |
                                       Gimp.ProcedureSensitivityMask.DRAWABLES)
        procedure.set_attribution("SuperMrWang", "SuperMrWang", "2026")

        procedure.set_menu_label(_("Maximum / Minimum (UI)..."))
        procedure.add_menu_path("<Image>/SuperMrWang/Mask/Max-Min")
        procedure.add_menu_path("<Layers>/SuperMrWang/Mask/Max-Min")

        procedure.set_documentation(
            _("Morphological maximum (dilate) and minimum (erode): each pixel "
              "takes the largest or smallest value in its neighbourhood. "
              "Maximum grows the edges and removes dark specks; minimum shrinks "
              "them and removes bright specks. Attached as a non-destructive "
              "filter on layers; written into pixels on masks and channels."),
            _("Morphological maximum (dilate) and minimum (erode) over a "
              "square or round neighbourhood, attached as a non-destructive "
              "drawable filter."), name)

        mode = Gimp.Choice.new()
        for i, (nick, label) in enumerate(MODES):
            mode.add(nick, i, label, label)
        procedure.add_choice_argument(
            "mode", _("Mode"), _("Maximum is dilate, minimum is erode."),
            mode, 'maximum', GObject.ParamFlags.READWRITE)

        procedure.add_int_argument(
            "radius", _("Radius"),
            _("Neighbourhood radius in pixels. r=1 is a 3×3 window and grows "
              "the edge outward by one pixel."),
            1, 100, 1, GObject.ParamFlags.READWRITE)

        shape = Gimp.Choice.new()
        for i, (nick, label) in enumerate(SHAPES):
            shape.add(nick, i, label, label)
        procedure.add_choice_argument(
            "shape", _("Shape"),
            _("Square is a square window; round is a disc (Photoshop's "
              "Preserve: Squareness / Roundness)."),
            shape, 'square', GObject.ParamFlags.READWRITE)

        procedure.add_boolean_argument(
            "affect_alpha", _("Affect alpha"),
            _("Leave off to keep alpha untouched (Photoshop does not change "
              "layer opacity either)."),
            False, GObject.ParamFlags.READWRITE)
        return procedure

    def run(self, procedure, run_mode, image, drawables, config, data):
        if image is None or not drawables:
            return procedure.new_return_values(
                Gimp.PDBStatusType.CALLING_ERROR,
                GLib.Error(_("Select a layer or one of its masks.")))
        # 交互重开：图层上已经有 max-min 滤镜时把参数读回来当对话框初始值
        # （脚本非交互调用仍以显式传入的参数为准，不被旧滤镜覆盖）
        if run_mode == Gimp.RunMode.INTERACTIVE:
            loaded = load_state(drawables[0])
            if loaded:
                try:
                    config.set_property('mode', loaded['mode'])
                    config.set_property('radius', loaded['radius'])
                    config.set_property('shape', loaded['shape'])
                    config.set_property('affect_alpha', loaded['affect_alpha'])
                except Exception:
                    pass
        if not _dialog.run_dialog(procedure, run_mode, config):
            return procedure.new_return_values(
                Gimp.PDBStatusType.CANCEL, None)
        try:
            max_min(image, drawables[0],
                    config.get_property('mode') or 'maximum',
                    config.get_property('radius') or 1,
                    config.get_property('shape') or 'square',
                    config.get_property('affect_alpha'))
            return procedure.new_return_values(
                Gimp.PDBStatusType.SUCCESS, GLib.Error())
        except Exception as exc:
            Gimp.message("max-min: %s" % exc)
            return procedure.new_return_values(
                Gimp.PDBStatusType.EXECUTION_ERROR, GLib.Error(str(exc)))


if __name__ == '__main__':
    Gimp.main(MaxMinPlugin.__gtype__, sys.argv)
