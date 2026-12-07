#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""===========================================================================
 SuperMrWang · 高反差保留锐化（High-pass Sharpen）—— GIMP 3 Python 插件
 ---------------------------------------------------------------------------
 purpose  经典 PS 锐化收尾：复制一层 → 高反差保留（高通，只留局部突变）→
           叠加 / 柔光混合 → 蒙版控制只锐哪里。比 USM 更稳——只推边缘的
           局部反差，平坦区一分不动，不会把噪点和皮肤纹理一起抬起来。

           GIMP 侧结构（自上而下）：

              高反差保留锐化            组，穿透混合（带 alpha 时自动建组）
                └─ 锐化（高通 + 蒙版）    原图副本 + gegl:high-pass 滤镜
                                          模式 = 叠加 / 柔光
                                          蒙版默认 = 1 − 肤色选区
              原图层（不动，可隐藏）

           高通用 gegl:high-pass（contrast=2，输出 0.5 + 原图 − 模糊），
           配 Overlay / Softlight 混合：高通层是纯中灰 0.5 时叠加结果恒等于
           底图，只有偏离中灰的边缘被推反差。这是「平坦区不动」的来源。

 note      蒙版默认是「非皮肤」：皮肤已经磨过皮，再锐会把毛孔痘印重新拽
           回来，所以只锐五官、发丝、衣服。参数里的「保护皮肤」关掉就变
           整层锐化（全白蒙版）。蒙版和滤镜都可继续用画笔 / 图层面板编辑。

           半径越小保留的细节越细（1–2 px 锐发丝睫毛，3–5 px 锐轮廓）。
           不透明度 = 锐化强度，过高会出白边光晕，通常 30–70%。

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
    import smart_smooth_math as SS
    import highpass_sharpen_math as HS
    _IMPORT_ERROR = None
except Exception as _exc:
    RP = None
    SS = None
    HS = None
    _IMPORT_ERROR = _exc


PROC = 'lb-plugin-highpass-sharpen'
PROC_LABEL = _("High-pass Sharpen")


def sharpen(image, base, radius=2.0, softlight=False, protect_skin=True,
            strictness=0.5, make_group=True):
    """建一张锐化层：原图副本 + 高通滤镜 + 叠加混合 + 可编辑蒙版。"""
    if base is None:
        raise RuntimeError(_("Nothing to sharpen: no layer."))
    if base.is_group():
        raise RuntimeError(
            _("A layer group has no pixels of its own; pick a raster layer "
              "(right-click the group, then Merge Group)."))
    if RP is None or SS is None or HS is None:
        raise RuntimeError(_("Shared retouch helpers are missing: %s") % _IMPORT_ERROR)
    radius = min(20.0, max(0.5, float(radius)))
    strictness = min(1.0, max(0.0, float(strictness)))

    w, h, data = RP.layer_pixels(base)
    sw, sh = RP.work_size(w, h)
    small = RP.scale_rgba(data, w, h, sw, sh) if (sw, sh) != (w, h) else data

    if protect_skin:
        skin = SS.skin_mask(small, sw, sh, strictness)
        mask = HS.invert_mask(skin)
    else:
        mask = [1.0] * (sw * sh)
    mask_bytes = HS.mask_to_bytes(mask)
    if (sw, sh) != (w, h):
        mask_bytes = RP.scale_gray(mask_bytes, sw, sh, w, h)
    hi, mean, painted = HS.stats(mask)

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
            host = RP.new_group(image, _("High-pass Sharpen"), parent, position)

        lay = RP.layer_from_pixels(image, _("Sharpen (high pass + mask)"),
                                   w, h, data, host, 0,
                                   mode=(Gimp.LayerMode.SOFTLIGHT if softlight
                                         else Gimp.LayerMode.OVERLAY),
                                   opaque=opaque)
        filt = Gimp.DrawableFilter.new(lay, "gegl:high-pass",
                                       _("High pass (high contrast)"))
        cfg = filt.get_config()
        cfg.set_property("std-dev", float(radius))
        cfg.set_property("contrast", 2.0)
        filt.update()
        lay.append_filter(filt)

        m = lay.create_mask(Gimp.AddMaskType.BLACK)
        if m is None:
            raise RuntimeError(_("Could not create the layer mask."))
        RP.write_mask_pixels(m, w, h, mask_bytes)
        lay.add_mask(m)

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
        msg = _("High-pass Sharpen is set up: a copy of the layer with a high-pass filter in %s mode and an editable mask. Flat areas are untouched; only edges gain local contrast.") % (
            _("Soft light") if softlight else _("Overlay"))
        if protect_skin:
            msg += _("\nMask: non-skin only (smoothed skin is protected). Peak %d/255.")
            msg = msg % int(round(hi * 255))
        else:
            msg += _("\nMask: whole layer. Paint black to protect any area.")
        if auto_group:
            msg += _("\n(The layer has transparency, so it went into a group to preserve it.)")
        Gimp.message(msg)
    except Exception:
        pass
    return host or lay


# ---- 程序包装 / procedure wrapper ------------------------------------------

class HighpassSharpenPlugin(Gimp.PlugIn):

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

        procedure.set_menu_label(_("High-pass Sharpen"))
        procedure.add_menu_path("<Image>/SuperMrWang/Retouch/Classic")
        procedure.add_menu_path("<Layers>/SuperMrWang/Retouch/Classic")

        procedure.set_documentation(
            _("Classic high-pass sharpening: a duplicate layer with a high-pass filter in overlay or soft-light mode, masked to sharpen edges without touching flat areas or smoothed skin."),
            _("One click builds a masked sharpening layer: detail edges get local contrast, flat areas stay untouched."),
            name)
        procedure.add_double_argument(
            "radius", _("Detail radius (px)"),
            """Size of the retained detail: smaller (1–2 px) sharpens hairs and lashes, larger (3–5 px) sharpens contours.""",
            0.5, 20.0, 2.0, GObject.ParamFlags.READWRITE)
        procedure.add_boolean_argument(
            "softlight", _("Use soft light"),
            _("Soft light is gentler than overlay; use it on delicate skin or when the effect looks harsh."),
            False, GObject.ParamFlags.READWRITE)
        procedure.add_boolean_argument(
            "protect-skin", _("Protect skin (non-skin only)"),
            _("Masks the sharpening with the inverse of a YCrCb skin selection, so smoothed skin keeps its softness and only eyes, hair and clothes are sharpened."),
            True, GObject.ParamFlags.READWRITE)
        procedure.add_double_argument(
            "strictness", _("Skin strictness"),
            _("How narrow the skin selection is (used only when Protect skin is on)."),
            0.0, 1.0, 0.5, GObject.ParamFlags.READWRITE)
        procedure.add_boolean_argument(
            "group", _("Put in a layer group"),
            _("Puts the sharpening layer into a pass-through group."),
            True, GObject.ParamFlags.READWRITE)
        return procedure

    def run(self, procedure, run_mode, image, drawables, config, data):
        if len(drawables) != 1:
            raise RuntimeError(_("Select exactly one layer."))
        if RP is None or SS is None or HS is None:
            raise RuntimeError(_("Shared retouch helpers are missing: %s") % _IMPORT_ERROR)
        if not _dialog_run(procedure, run_mode, config):
            return procedure.new_return_values(Gimp.PDBStatusType.CANCEL, None)
        sharpen(image, drawables[0],
                config.get_property("radius"),
                config.get_property("softlight"),
                config.get_property("protect-skin"),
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
    Gimp.main(HighpassSharpenPlugin.__gtype__, sys.argv)
