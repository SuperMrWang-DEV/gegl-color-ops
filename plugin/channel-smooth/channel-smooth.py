#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""===========================================================================
 SuperMrWang · 蓝通道磨皮 —— GIMP 3 Python 插件
 ---------------------------------------------------------------------------
 purpose   经典「通道磨皮」：用蓝通道找瑕疵，自动磨掉痘印斑点，皮肤平坦处
           一点不动。生成一张可编辑的「磨皮层」——挂非破坏高斯模糊滤镜，
           再挂一张蒙版：瑕疵处白（磨），平坦皮肤黑（不磨）。

           人皮肤在蓝通道上反差最大：痘印、色斑、毛孔在蓝通道里比红/绿明显
           得多。经典流程是「复制蓝通道 → 高斯模糊 → 计算差值 → 选出突变处
           磨皮」。本插件把这一串封装成一次点击，且全程非破坏：

              磨皮层 = 原图副本 + 高斯模糊(半径可调) + 蒙版(瑕疵处白)

           半径在图层面板的滤镜里改，蒙版可以用画笔修——想哪里多磨、哪里
           留毛孔，直接画。

 usage     选中一个栅格图层 → 菜单项。生成结构（自上而下）：

              蓝通道磨皮          组，穿透混合（带 alpha 时自动建组）
                └─ 磨皮（蒙版）    原图副本，高斯模糊滤镜 + 瑕疵蒙版
              原图层（不动，可隐藏）

 note      蒙版在工作分辨率（长边 ≤ 512）上算再放大：蒙版本身是低频的，
           512 上算完放大边缘反而更顺，而 4000×6000 上直接跑盒式模糊要
           几十秒。数学层见 _shared/channel_smooth_math.py，可在无 GIMP 的
           CI 上断言：平坦处不磨、突变处磨。

           和「高低频磨皮」的区别：高低频搭两张层靠手工涂，适合精修；
           通道磨皮是自动找出瑕疵一次磨好，适合快速批量。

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
    import channel_smooth_math as CM
    _IMPORT_ERROR = None
except Exception as _exc:
    RP = None
    CM = None
    _IMPORT_ERROR = _exc


PROC = 'lb-plugin-channel-smooth'
PROC_LABEL = _("Channel Smooth (blue channel)")


# ---- 动作 / the action ------------------------------------------------------

def channel_smooth(image, base, radius=6.0, detect=6.0, threshold=0.035,
                   gain=3.0, softness=0.5, make_group=True):
    """建一张磨皮层：原图副本 + 非破坏模糊滤镜 + 瑕疵蒙版。"""
    if base is None:
        raise RuntimeError(_("Nothing to work on: no layer."))
    if base.is_group():
        raise RuntimeError(
            _("A layer group has no pixels of its own; pick a raster layer "
              "(right-click the group, then Merge Group)."))
    if RP is None or CM is None:
        raise RuntimeError(_("Shared retouch helpers are missing: %s") % _IMPORT_ERROR)
    radius = min(40.0, max(0.2, float(radius)))
    detect = min(40, max(1, int(round(float(detect)))))
    threshold = min(0.5, max(0.0, float(threshold)))
    gain = min(12.0, max(0.2, float(gain)))

    w, h, data = RP.layer_pixels(base)
    sw, sh = RP.work_size(w, h)                 # 长边 ≤ 512
    small = RP.scale_rgba(data, w, h, sw, sh)
    blue = CM.blue_channel(small, sw * sh)
    mask_small = CM.blemish_mask(blue, sw, sh, detect, threshold, gain, softness)
    mask_bytes = CM.mask_to_bytes(mask_small)
    if (sw, sh) != (w, h):
        mask_bytes = RP.scale_gray(mask_bytes, sw, sh, w, h)
    hi, mean, painted = CM.stats(mask_small)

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
            host = RP.new_group(image, _("Channel Smooth"), parent, position)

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
        msg = _("Channel Smooth is set up: a blurred copy of the layer with a mask painted where the blue channel breaks. Flat skin stays untouched; blemishes are smoothed. Edit the blur radius in the layer's filters, or paint the mask to fine-tune.")
        msg += _("\nMask: peak %d/255, mean %d/255, %.1f%% of pixels touched.") % (
            int(round(hi * 255)), int(round(mean * 255)), painted * 100.0)
        if auto_group:
            msg += _("\n(The layer has transparency, so it went into a group to preserve it.)")
        Gimp.message(msg)
    except Exception:
        pass
    return host or lay


# ---- 程序包装 / procedure wrapper ------------------------------------------

class ChannelSmoothPlugin(Gimp.PlugIn):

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

        procedure.set_menu_label(_("Channel Smooth (blue channel)"))
        procedure.add_menu_path("<Image>/SuperMrWang/Retouch/Classic")
        procedure.add_menu_path("<Layers>/SuperMrWang/Retouch/Classic")

        procedure.set_documentation(
            _("Blue-channel skin smoothing: finds blemishes from local breaks in the blue channel, blurs a copy of the layer and masks it so flat skin stays sharp. Both the blur radius and the mask remain editable."),
            _("One click builds a masked blur layer that smooths blemishes while leaving flat skin untouched."),
            name)
        procedure.add_double_argument(
            "radius", _("Smoothing radius (px)"),
            _("Standard deviation of the gaussian blur on the smoothing layer. Larger smooths more broadly."),
            0.2, 40.0, 6.0, GObject.ParamFlags.READWRITE)
        procedure.add_int_argument(
            "detect", _("Blemish scale (px)"),
            _("Radius used to detect local breaks in the blue channel. Larger treats wider spots as blemishes."),
            1, 40, 6, GObject.ParamFlags.READWRITE)
        procedure.add_double_argument(
            "threshold", _("Noise threshold"),
            _("Blue-channel differences below this are ignored as noise (8-bit about 9 levels at 0.035)."),
            0.0, 0.5, 0.035, GObject.ParamFlags.READWRITE)
        procedure.add_double_argument(
            "gain", _("Mask strength"),
            _("How strongly blemish differences are amplified into the mask. Larger smooths harder."),
            0.2, 12.0, 3.0, GObject.ParamFlags.READWRITE)
        procedure.add_boolean_argument(
            "group", _("Put in a layer group"),
            _("Puts the smoothing layer into a pass-through group named Channel Smooth; useful when the layer has transparency."),
            True, GObject.ParamFlags.READWRITE)
        return procedure

    def run(self, procedure, run_mode, image, drawables, config, data):
        if len(drawables) != 1:
            raise RuntimeError(_("Select exactly one layer."))
        if RP is None or CM is None:
            raise RuntimeError(_("Shared retouch helpers are missing: %s") % _IMPORT_ERROR)
        if not _dialog_run(procedure, run_mode, config):
            return procedure.new_return_values(Gimp.PDBStatusType.CANCEL, None)
        channel_smooth(image, drawables[0],
                       config.get_property("radius"),
                       config.get_property("detect"),
                       config.get_property("threshold"),
                       config.get_property("gain"),
                       0.5,
                       config.get_property("group"))
        return procedure.new_return_values(Gimp.PDBStatusType.SUCCESS, None)


def _dialog_run(procedure, run_mode, config):
    try:
        import lb_dialog as _dialog
        return _dialog.run_dialog(procedure, run_mode, config)
    except Exception:
        return True


if __name__ == '__main__':
    Gimp.main(ChannelSmoothPlugin.__gtype__, sys.argv)
