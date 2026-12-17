#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""===========================================================================
 SuperMrWang · 中性灰磨皮 —— GIMP 3 Python 插件
 ---------------------------------------------------------------------------
 purpose   一次点击加一张 50% 中性灰图层，混合模式柔光。中性灰在柔光下对
           底图是恒等变换——什么都不改；拿白色软画笔在灰层上涂就是提亮、
           拿黑色涂就是压暗。皮肤的不平靠这一点点加减推平，原图像素一个
           都没动，随时可以整层删掉重来。
           A 50% grey layer in Soft Light: identity on the backdrop, so white
           strokes dodge and black strokes burn without touching the pixels
           underneath.

 menu      SuperMrWang → Retouch → Neutral Grey → 中性灰磨皮 (Neutral Grey)
           图层右键 → SuperMrWang → Retouch → Neutral Grey → 中性灰磨皮

 usage     选中一个栅格图层 → 菜单项。生成的结构（自上而下）：

              中性灰磨皮                    组，穿透混合（带 alpha 时组上还有蒙版）
                ├─ 1 · 中性灰（白提亮/黑压暗） 模式 = 柔光，整层 50% 灰
                └─ 原图层（不动，可以隐藏）

           刚建好时灰层是纯 0.5 灰，柔光叠上去与原图逐像素相同。开始修：

             1. 点中「1 · 中性灰」这一层；
             2. 柔边画笔，不透明度 5–15%，流量 10–30%；
             3. 白色涂＝提亮（推平暗斑、眼袋），黑色涂＝压暗（收一收高光、
                压住油光）。涂过头就用 50% 灰（#808080）盖回去。

 note      为什么是柔光而不是叠加：柔光在 0.5 处是恒等映射，且斜率平缓，
           一两笔的改动落在几个码以内，适合反复叠加微调；叠加模式在 0.5 处
           虽然也恒等，但斜率是 2 倍，同样力度下手重一倍、更容易出色斑。

           图层用 0.5 的编码值填充（8 位图上就是 128），不是 Lab 中灰：
           Lab 的 L*=50 换算到 sRGB 是 0.46 左右，柔光叠上去会把整张图压暗
           一点点，起不到「什么都不改」的作用。

           带 alpha 的图会自动分组：灰层本身铺满图层范围，组蒙版用原图
           alpha 把透明区域切掉，不会把抠图的边缘涂实。

 license   GPL-3.0-or-later，见工程根目录 LICENSE
 ==========================================================================="""

import array
import sys

import gi
gi.require_version('Gimp', '3.0')
gi.require_version('Gegl', '0.4')
from gi.repository import Gimp, GLib, GObject, Gegl


# 多语言：查自己的域（gegl-color-ops），语言取自 GIMP 界面设置。
# helper 在 plugin/_shared/ 下；装成单文件时退回 GIMP 默认域。
import os as _os
import sys as _sys

_here = _os.path.dirname(_os.path.abspath(__file__))
for _cand in (_os.path.join(_here, '_shared'),
              _os.path.normpath(_os.path.join(_here, '..', '_shared'))):
    if _os.path.isdir(_cand) and _cand not in _sys.path:
        _sys.path.append(_cand)
try:
    from lb_i18n import _          # noqa: F811
except Exception:                  # helper 不在：保持可用，只是不翻译
    def _(message):
        return GLib.dgettext(None, message)

import lb_dialog as _dialog


MID_GREY = 0.5


# ---- 公共小工具 / helpers ---------------------------------------------------

def _item_position(image, item, fallback=0):
    try:
        proc = Gimp.get_pdb().lookup_procedure('gimp-image-get-item-position')
        cfg = proc.create_config()
        cfg.set_property('image', image)
        cfg.set_property('item', item)
        return proc.run(cfg).index(1)
    except Exception:
        return fallback


def _link_alpha_mask(image, base, host):
    """把原图层的 alpha 变成整组的蒙版。"""
    if host is None:
        return False
    try:
        if not base.has_alpha():
            return False
    except Exception:
        return False

    saved = None
    try:
        if not Gimp.Selection.is_empty(image):
            saved = Gimp.Selection.save(image)
    except Exception:
        saved = None

    try:
        image.select_item(Gimp.ChannelOps.REPLACE, base)
        mask = host.create_mask(Gimp.AddMaskType.SELECTION)
        if mask is None:
            return False
        host.add_mask(mask)
        return True
    except Exception:
        return False
    finally:
        try:
            if saved is not None:
                image.select_item(Gimp.ChannelOps.REPLACE, saved)
                image.remove_channel(saved)
            else:
                Gimp.Selection.none(image)
        except Exception:
            pass


def _fill_grey(layer):
    """把整层写成 0.5 编码灰（8 位图即 128），不走上下文的前景色。

    必须走 shadow buffer 这一条路：`get_buffer()` 是图层自己的 tile 存储，
    改完即便 flush + update，界面上的投影和图层缩略图仍可能停在「新建
    图层的空内容」上——一张「中性灰」在画布上显示成一块黑，导出却是对的。
    GIMP 3 只保证 shadow → merge_shadow 会正确失效投影，blend / ai-inpaint
    / retouch_prep 都走这条，这里原来漏了（不带 AI 的这一支和 AI 版长相
    不一样，就出在这里）。
    Must go through the shadow buffer: poking `get_buffer()` directly leaves
    the projection (and the layer thumbnail) showing the empty new layer, i.e.
    a black block on screen while the export is correct."""
    w, h = layer.get_width(), layer.get_height()
    rect = Gegl.Rectangle.new(0, 0, w, h)
    if layer.has_alpha():
        px = array.array('f', [MID_GREY, MID_GREY, MID_GREY, 1.0]) * (w * h)
        fmt = "R'G'B'A float"
    else:
        px = array.array('f', [MID_GREY, MID_GREY, MID_GREY]) * (w * h)
        fmt = "R'G'B' float"
    shadow = layer.get_shadow_buffer()
    shadow.set(rect, fmt, px.tobytes())
    # 不 flush 的话 merge_shadow 读到的还是空 backend（GIMP 3 的坑）
    # Without flush, merge_shadow still sees an empty backend (GIMP 3 trap)
    shadow.flush()
    layer.merge_shadow(True)
    layer.update(0, 0, w, h)


# ---- 动作 / the action ------------------------------------------------------

def neutral_grey(image, base, make_group=True):
    """在原图层上方加一张 50% 灰的柔光层；恒等时结果 = 原图。"""
    if base is None:
        raise RuntimeError(_("Nothing to work on: no layer."))
    if base.is_group():
        raise RuntimeError(
            _("A layer group has no pixels of its own; pick a raster layer (right-click the group, then Merge Group)."))

    parent = base.get_parent()
    position = _item_position(image, base)
    w, h = base.get_width(), base.get_height()
    try:
        ok, ox, oy = base.get_offsets()
        if not ok:
            ox = oy = 0
    except Exception:
        ox = oy = 0

    auto_group = False
    if not make_group:
        try:
            if base.has_alpha():
                make_group = True
                auto_group = True
        except Exception:
            pass

    image.undo_group_start()
    try:
        host = None
        if make_group:
            host = Gimp.GroupLayer.new(image, _("Neutral Grey"))
            host.set_mode(Gimp.LayerMode.PASS_THROUGH)
            image.insert_layer(host, parent, position)

        itype = (Gimp.ImageType.RGBA_IMAGE if base.has_alpha()
                 else Gimp.ImageType.RGB_IMAGE)
        lay = Gimp.Layer.new(image, _("1 · Neutral grey (white dodges, black burns)"),
                             w, h, itype, 100.0, Gimp.LayerMode.SOFTLIGHT)
        image.insert_layer(lay, host, 0)
        lay.set_offsets(ox, oy)
        _fill_grey(lay)

        _link_alpha_mask(image, base, host)

        try:
            image.set_selected_layers([lay])
        except Exception:
            pass
    finally:
        image.undo_group_end()

    Gimp.displays_flush()
    try:
        msg = _("Neutral Grey is set up: a 50% grey soft-light layer that currently leaves the image identical. Click the layer and paint with a soft brush (opacity 5–15%): white lightens, black darkens, and #808080 paints over the overshoot.")
        if auto_group:
            msg += _("\n(This image has transparency, so the layers went into a group automatically: the group mask preserves it.)")
        Gimp.message(msg)
    except Exception:
        pass
    return host or lay


# ---- 程序包装 / procedure wrapper ------------------------------------------

class NeutralGreyPlugin(Gimp.PlugIn):

    def do_set_i18n(self, procname):
        return True, 'gegl-color-ops', None

    def do_query_procedures(self):
        return ['lb-plugin-neutral-grey']

    def do_create_procedure(self, name):
        procedure = Gimp.ImageProcedure.new(
            self, name, Gimp.PDBProcType.PLUGIN, self.run, None)
        procedure.set_image_types("RGB*")
        procedure.set_sensitivity_mask(Gimp.ProcedureSensitivityMask.DRAWABLE |
                                       Gimp.ProcedureSensitivityMask.DRAWABLES)
        procedure.set_attribution("SuperMrWang", "SuperMrWang", "2026")

        procedure.set_menu_label(_("Neutral Grey"))
        procedure.add_menu_path("<Image>/SuperMrWang/Retouch/Neutral Grey")
        procedure.add_menu_path("<Layers>/SuperMrWang/Retouch/Neutral Grey")

        procedure.set_documentation(
            _("Neutral Grey: adds a 50% grey soft-light layer that is pixel-identical to the original when untouched. Paint white to lighten and black to darken, going over the skin until it evens out."),
            _("Neutral grey dodge & burn: a 50% grey Soft Light layer, identity "
              "on the backdrop; paint white to lighten, black to darken."), name)
        procedure.add_boolean_argument(
            "group", _("Put in a layer group"),
            _("Puts the grey layer into a pass-through group named Neutral Grey; turn it off to stack it directly above the original layer."),
            True, GObject.ParamFlags.READWRITE)
        return procedure

    def run(self, procedure, run_mode, image, drawables, config, data):
        if len(drawables) != 1:
            raise RuntimeError(_("Select exactly one layer."))
        if not _dialog.run_dialog(procedure, run_mode, config):
            return procedure.new_return_values(
                Gimp.PDBStatusType.CANCEL, None)
        neutral_grey(image, drawables[0], config.get_property("group"))
        return procedure.new_return_values(Gimp.PDBStatusType.SUCCESS, None)


if __name__ == '__main__':
    Gimp.main(NeutralGreyPlugin.__gtype__, sys.argv)
