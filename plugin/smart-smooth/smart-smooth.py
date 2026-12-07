#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""===========================================================================
 SuperMrWang · 智能磨皮（肤色选区）—— GIMP 3 Python 插件
 ---------------------------------------------------------------------------
 purpose  经典「智能磨皮」：先用 YCrCb 认出皮肤，再只在皮肤上找局部纹理
           突变，生成一张带蒙版的磨皮层。背景、衣服、天空完全不动；眉毛、
           眼睛、发际线靠大边缘护栏保留。

           和蓝通道磨皮的分工：
             · 蓝通道磨皮只找「比周围暗」的痘印 → 快、准、偏斑；
             · 智能磨皮先认肤色再抓纹理 → 更直观、整张脸都均匀，
               但参数多两个（肤色严格度、五官保护）。

 usage     选中一个栅格图层 → 菜单项。生成结构（自上而下）：

              智能磨皮                  组，穿透混合（带 alpha 时自动建组）
                └─ 磨皮（蒙版）          原图副本 + 高斯模糊滤镜 + 皮肤蒙版
              原图层（不动，可隐藏）

 note      蒙版在长边 ≤ 512 的工作尺寸上算完再放大；数学层见
           _shared/smart_smooth_math.py，可在无 GIMP 的 CI 上断言：
           皮肤外恒等、皮肤内生效、五官护栏有效。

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
    import smart_smooth_math as SM
    _IMPORT_ERROR = None
except Exception as _exc:
    RP = None
    SM = None
    _IMPORT_ERROR = _exc


PROC = 'lb-plugin-smart-smooth'
PROC_LABEL = _("Smart Skin Smooth")


# ---- 动作 / the action ------------------------------------------------------

def smart_smooth(image, base, radius=6.0, threshold=0.035, gain=3.0,
                 skin=0.5, preserve=0.8, make_group=True):
    """建一张磨皮层：原图副本 + 非破坏模糊滤镜 + 肤色纹理蒙版。"""
    if base is None:
        raise RuntimeError(_("Nothing to work on: no layer."))
    if base.is_group():
        raise RuntimeError(
            _("A layer group has no pixels of its own; pick a raster layer "
              "(right-click the group, then Merge Group)."))
    if RP is None or SM is None:
        raise RuntimeError(_("Shared retouch helpers are missing: %s") % _IMPORT_ERROR)
    radius = min(40.0, max(0.2, float(radius)))
    threshold = min(0.5, max(0.0, float(threshold)))
    gain = min(12.0, max(0.2, float(gain)))
    skin = min(1.0, max(0.0, float(skin)))
    preserve = min(1.0, max(0.0, float(preserve)))

    w, h, data = RP.layer_pixels(base)
    sw, sh = RP.work_size(w, h)                 # 长边 ≤ 512
    small = RP.scale_rgba(data, w, h, sw, sh)
    mask_small = SM.smart_mask(small, sw, sh, radius=radius,
                               threshold=threshold, gain=gain,
                               softness=0.5, strictness=skin,
                               preserve=preserve)
    mask_bytes = SM.mask_to_bytes(mask_small)
    if (sw, sh) != (w, h):
        mask_bytes = RP.scale_gray(mask_bytes, sw, sh, w, h)
    hi, mean, painted = SM.stats(mask_small)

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
            host = RP.new_group(image, _("Smart Skin Smooth"), parent, position)

        lay = RP.layer_from_pixels(image, _("Smooth (masked)"), w, h, data,
                                   host, 0, opaque=opaque)
        RP.append_blur(lay, radius, _("Gaussian blur (skin smoothing)"))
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
        msg = _("Smart Skin Smooth is set up: a blurred copy with a mask painted only on skin texture. Background, eyes and lips stay untouched; paint the mask to fine-tune.")
        msg += _("\nMask: peak %d/255, mean %d/255, %.1f%% of pixels touched.") % (
            int(round(hi * 255)), int(round(mean * 255)), painted * 100.0)
        if auto_group:
            msg += _("\n(The layer has transparency, so it went into a group to preserve it.)")
        Gimp.message(msg)
    except Exception:
        pass
    return host or lay


# ---- 程序包装 / procedure wrapper ------------------------------------------

class SmartSmoothPlugin(Gimp.PlugIn):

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

        procedure.set_menu_label(_("Smart Skin Smooth"))
        procedure.add_menu_path("<Image>/SuperMrWang/Retouch/Classic")
        procedure.add_menu_path("<Layers>/SuperMrWang/Retouch/Classic")

        procedure.set_documentation(
            _("Skin-selective smoothing: detects skin in YCrCb, finds local texture breaks on it, then blurs a copy of the layer through an editable mask. Skin outside the selection and large features such as eyes stay untouched."),
            _("One click builds a masked blur layer that smooths skin texture while leaving background and features alone."),
            name)
        procedure.add_double_argument(
            "radius", _("Smoothing radius (px)"),
            _("Standard deviation of the gaussian blur on the smoothing layer. Larger smooths more broadly."),
            0.2, 40.0, 6.0, GObject.ParamFlags.READWRITE)
        procedure.add_double_argument(
            "threshold", _("Texture threshold"),
            _("Local differences below this are treated as skin tone, not texture (8-bit about 9 levels at 0.035)."),
            0.0, 0.5, 0.035, GObject.ParamFlags.READWRITE)
        procedure.add_double_argument(
            "gain", _("Mask strength"),
            _("How strongly skin texture is amplified into the mask. Larger smooths harder."),
            0.2, 12.0, 3.0, GObject.ParamFlags.READWRITE)
        procedure.add_double_argument(
            "skin", _("Skin strictness"),
            _("0 accepts a wide range of skin tones, 1 keeps only the most typical tones. Raise it if the background gets smoothed."),
            0.0, 1.0, 0.5, GObject.ParamFlags.READWRITE)
        procedure.add_double_argument(
            "preserve", _("Feature protection"),
            _("How strongly large edges such as eyebrows, eyes and the hairline are protected from smoothing."),
            0.0, 1.0, 0.8, GObject.ParamFlags.READWRITE)
        procedure.add_boolean_argument(
            "group", _("Put in a layer group"),
            _("Puts the smoothing layer into a pass-through group named Smart Skin Smooth; useful when the layer has transparency."),
            True, GObject.ParamFlags.READWRITE)
        return procedure

    def run(self, procedure, run_mode, image, drawables, config, data):
        if len(drawables) != 1:
            raise RuntimeError(_("Select exactly one layer."))
        if RP is None or SM is None:
            raise RuntimeError(_("Shared retouch helpers are missing: %s") % _IMPORT_ERROR)
        if not _dialog_run(procedure, run_mode, config):
            return procedure.new_return_values(Gimp.PDBStatusType.CANCEL, None)
        smart_smooth(image, drawables[0],
                     config.get_property("radius"),
                     config.get_property("threshold"),
                     config.get_property("gain"),
                     config.get_property("skin"),
                     config.get_property("preserve"),
                     config.get_property("group"))
        return procedure.new_return_values(Gimp.PDBStatusType.SUCCESS, None)


def _dialog_run(procedure, run_mode, config):
    try:
        import lb_dialog as _dialog
        return _dialog.run_dialog(procedure, run_mode, config)
    except Exception:
        return True


if __name__ == '__main__':
    Gimp.main(SmartSmoothPlugin.__gtype__, sys.argv)
