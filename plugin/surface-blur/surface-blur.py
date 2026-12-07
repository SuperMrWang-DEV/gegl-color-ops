#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""===========================================================================
 SuperMrWang · 表面磨皮（Surface Blur / 保边模糊）—— GIMP 3 Python 插件
 ---------------------------------------------------------------------------
 purpose  经典「表面模糊」：普通高斯会把边缘一起抹掉，双边滤波给邻居的权重
           同时取决于「离得多近」和「颜色多像」，颜色差大的邻居几乎不参与，
           平坦皮肤被抹平、眉毛眼睛的发际边缘留住。这就是 PS 的 Surface Blur
           那一类，GEGL 里对应 gegl:bilateral-filter（GIMP 3 中唯一能挂进
           非破坏滤镜栈的保边算子）。

           和另外三种磨皮的区别：
             · 通道磨皮 / 智能磨皮：先算一张「哪里要磨」的蒙版再高斯；
             · 表面磨皮：靠算子本身保边，不需要找瑕疵，整块皮肤一起推平，
               更适合大面积均匀化、收毛孔，对边缘天然友好。

 usage     选中一个栅格图层 → 菜单项。生成结构（自上而下）：

              表面磨皮                    组，穿透混合（带 alpha 时自动建组）
                └─ 表面模糊（蒙版）        原图副本 + 保边模糊滤镜 + 可编辑蒙版
              原图层（不动，可隐藏）

 note      蒙版默认用 YCrCb 肤色选区（只磨皮肤、背景不动），可切「整层」关掉。
           蒙版在长边 ≤ 512 的工作尺寸上算再放大；双边滤波本身是 GEGL 算子，
           在图层面板的滤镜里改半径和「边缘保护」即可。数学层见
           _shared/surface_blur_math.py，可在无 GIMP 的 CI 上断言保边语义。

 license   GPL-3.0-or-later，见工程根目录 LICENSE
 ==========================================================================="""

import sys

import gi
gi.require_version('Gimp', '3.0')
from gi.repository import Gimp, GLib, GObject

import os as _os
import sys as _sys

_here = _os.path.dirname(_os.path.abspath(__file__))
for _cand in (_os.path.join(_here, '_shared'),
              _os.path.normpath(_os.path.join(_here, '..', '_shared'))):
    if _os.path.isdir(_cand) and _cand not in _sys.path:
        _sys.path.append(_cand)
try:
    from lb_i18n import _          # noqa: F811
except Exception:
    def _(message):
        return GLib.dgettext(None, message)

try:
    import retouch_prep as RP
    import surface_blur_math as SB
    _IMPORT_ERROR = None
except Exception as _exc:
    RP = None
    SB = None
    _IMPORT_ERROR = _exc


PROC = 'lb-plugin-surface-blur'
PROC_LABEL = _("Surface Blur (edge-preserving)")


# ---- 动作 / the action ------------------------------------------------------

def surface_blur(image, base, radius=6.0, preserve=8.0, skin_only=True,
                 strictness=0.5, make_group=True):
    """建一张磨皮层：原图副本 + 保边模糊滤镜 + 可编辑蒙版。"""
    if base is None:
        raise RuntimeError(_("Nothing to work on: no layer."))
    if base.is_group():
        raise RuntimeError(
            _("A layer group has no pixels of its own; pick a raster layer "
              "(right-click the group, then Merge Group)."))
    if RP is None or SB is None:
        raise RuntimeError(_("Shared retouch helpers are missing: %s") % _IMPORT_ERROR)
    radius = min(40.0, max(0.5, float(radius)))
    preserve = min(100.0, max(0.0, float(preserve)))
    strictness = min(1.0, max(0.0, float(strictness)))

    w, h, data = RP.layer_pixels(base)

    if skin_only:
        sw, sh = RP.work_size(w, h)                 # 长边 ≤ 512
        small = RP.scale_rgba(data, w, h, sw, sh)
        mask_small = SB.skin_mask(small, sw, sh, strictness)
        mask_bytes = SB.mask_to_bytes(mask_small)
        if (sw, sh) != (w, h):
            mask_bytes = RP.scale_gray(mask_bytes, sw, sh, w, h)
        hi, mean, painted = SB.stats(mask_small)
    else:
        mask_bytes = b"\xff" * (w * h)              # 整层：全白蒙版
        hi, mean, painted = 1.0, 1.0, 1.0

    parent = base.get_parent()
    position = RP.item_position(image, base)
    opaque = False
    try:
        opaque = bool(base.has_alpha())
    except Exception:
        pass

    auto_group = False
    if not make_group and opaque:
        make_group = True
        auto_group = True

    image.undo_group_start()
    try:
        host = None
        if make_group:
            host = RP.new_group(image, _("Surface Blur"), parent, position)

        lay = RP.layer_from_pixels(image, _("Surface blur (masked)"), w, h,
                                   data, host, 0, opaque=opaque)
        filt = Gimp.DrawableFilter.new(lay, "gegl:bilateral-filter",
                                       _("Surface blur (edge-preserving)"))
        cfg = filt.get_config()
        cfg.set_property("blur-radius", float(radius))
        cfg.set_property("edge-preservation", float(preserve))
        filt.update()
        lay.append_filter(filt)

        mask = lay.create_mask(Gimp.AddMaskType.BLACK)
        if mask is None:
            raise RuntimeError(_("Could not create the layer mask."))
        RP.write_mask_pixels(mask, w, h, mask_bytes)
        lay.add_mask(mask)
        RP.link_alpha_mask(image, base, host)

        try:
            image.set_selected_layers([lay])
            lay.set_edit_mask(True)
        except Exception:
            pass
    finally:
        image.undo_group_end()

    Gimp.displays_flush()
    try:
        msg = _("Surface Blur is set up: a copy of the layer with a bilateral (edge-preserving) blur and an editable mask. Flat skin is evened out while strong edges stay sharp.")
        if skin_only:
            msg += _("\nMask: skin only (background protected). Peak %d/255, mean %d/255.")
        else:
            msg += _("\nMask: whole layer. Paint black to protect any area.")
        msg = msg % (int(round(hi * 255)), int(round(mean * 255))) if skin_only else msg
        if auto_group:
            msg += _("\n(The layer has transparency, so it went into a group to preserve it.)")
        Gimp.message(msg)
    except Exception:
        pass
    return host or lay


# ---- 程序包装 / procedure wrapper ------------------------------------------

class SurfaceBlurPlugin(Gimp.PlugIn):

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
        procedure.set_attribution("SuperMrWang", "SuperMrWang", "2026")

        procedure.set_menu_label(_("Surface Blur (edge-preserving)"))
        procedure.add_menu_path("<Image>/SuperMrWang/Retouch/Classic")
        procedure.add_menu_path("<Layers>/SuperMrWang/Retouch/Classic")

        procedure.set_documentation(
            _("Edge-preserving skin smoothing: a bilateral blur evens out flat skin while keeping strong edges, the classic Surface Blur. The filter and the editable mask both stay live."),
            _("One click builds a masked, edge-preserving blur layer for even skin without smearing features."),
            name)
        procedure.add_double_argument(
            "radius", _("Blur radius (px)"),
            _("Radius of the bilateral blur. Larger evens out broader skin tone variation, at some cost in detail."),
            0.5, 40.0, 6.0, GObject.ParamFlags.READWRITE)
        procedure.add_double_argument(
            "preserve", _("Edge protection"),
            _("How strongly colour differences block the blur (0…100). Larger keeps harder edges and pores; 0 blurs across everything like a plain Gaussian."),
            0.0, 100.0, 8.0, GObject.ParamFlags.READWRITE)
        procedure.add_boolean_argument(
            "skin-only", _("Skin only (protect background)"),
            _("Masks the blur with a YCrCb skin selection so only skin is smoothed and the background stays untouched. Turn off to affect the whole layer."),
            True, GObject.ParamFlags.READWRITE)
        procedure.add_double_argument(
            "strictness", _("Skin strictness"),
            _("How narrow the skin selection is (used only when Skin only is on). Raise it if the background gets smoothed."),
            0.0, 1.0, 0.5, GObject.ParamFlags.READWRITE)
        procedure.add_boolean_argument(
            "group", _("Put in a layer group"),
            _("Puts the smoothing layer into a pass-through group named Surface Blur; useful when the layer has transparency."),
            True, GObject.ParamFlags.READWRITE)
        return procedure

    def run(self, procedure, run_mode, image, drawables, config, data):
        if len(drawables) != 1:
            raise RuntimeError(_("Select exactly one layer."))
        if RP is None or SB is None:
            raise RuntimeError(_("Shared retouch helpers are missing: %s") % _IMPORT_ERROR)
        if not _dialog_run(procedure, run_mode, config):
            return procedure.new_return_values(Gimp.PDBStatusType.CANCEL, None)
        surface_blur(image, drawables[0],
                     config.get_property("radius"),
                     config.get_property("preserve"),
                     config.get_property("skin-only"),
                     config.get_property("strictness"),
                     config.get_property("group"))
        return procedure.new_return_values(Gimp.PDBStatusType.SUCCESS, None)


def _dialog_run(procedure, run_mode, config):
    try:
        import lb_dialog as _dialog
        return _dialog.run_dialog(procedure, run_mode, config)
    except Exception:
        return True


if __name__ == '__main__':
    Gimp.main(SurfaceBlurPlugin.__gtype__, sys.argv)
