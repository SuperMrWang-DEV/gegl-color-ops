#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""===========================================================================
 SuperMrWang · 质感还原（Texture Restore）—— GIMP 3 Python 插件
 ---------------------------------------------------------------------------
 purpose  磨完皮的皮肤太平，像塑料。质感还原把磨皮前的细纹理叠回去：幅度
           小的毛孔/细纹保留，幅度大的痘印/斑点压掉——皮肤有质感，瑕疵不
           跟着回来。这是高低频之后最常用的一步「防塑料脸」。

           一次点击搭好两层（自上而下）：

              质感还原                    组，穿透混合（带 alpha 时自动建组）
                ├─ 3 · 质感（细纹理）      模式 = 颗粒合并，不透明度 = 质感量
                │                          蒙版 = 幅度筛选 × 肤色选区
                ├─ 2 · 磨皮（影调）        原图副本 + 高斯模糊 + 肤色蒙版
                └─ 原图层（不动，可隐藏）

           合成关系（编码值，0…1）：

              磨皮层 L = 高斯模糊(原图, radius)
              质感层 H = 0.5 + (原图 − 高通参考(原图, detail))
              颗粒合并(H, L) = L + (原图 − 模糊_detail)

           detail 远小于 radius，所以叠回来的只是细纹理，磨平的大色块不会
           回来。质感层不透明度 = texture/100，0 就是纯磨皮，100 就是全细节。
           蒙版再做一次筛选：幅度 <= pore 的毛孔全留，>= protect 的瑕疵全压。

 note      磨皮层和高通层都是非破坏滤镜，参数可在图层面板随时改；两张蒙版
           都能用画笔继续修。数学层在 _shared/texture_restore_math.py，
           可在无 GIMP 的 CI 上断言「毛孔留、瑕疵压」的语义。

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
    import texture_restore_math as TR
    _IMPORT_ERROR = None
except Exception as _exc:
    RP = None
    SS = None
    TR = None
    _IMPORT_ERROR = _exc


PROC = 'lb-plugin-texture-restore'
PROC_LABEL = _("Texture Restore (anti-plastic)")


def restore(image, base, radius=6.0, detail=2.0, texture=35.0,
            pore=0.035, protect=0.15, skin_only=True, strictness=0.5,
            make_group=True):
    """建「磨皮层 + 质感层」两张可编辑图层；返回组（或质感层）。"""
    if base is None:
        raise RuntimeError(_("Nothing to work on: no layer."))
    if base.is_group():
        raise RuntimeError(
            _("A layer group has no pixels of its own; pick a raster layer "
              "(right-click the group, then Merge Group)."))
    if RP is None or SS is None or TR is None:
        raise RuntimeError(_("Shared retouch helpers are missing: %s") % _IMPORT_ERROR)

    radius = min(40.0, max(0.5, float(radius)))
    detail = min(10.0, max(0.5, float(detail)))
    texture = min(100.0, max(0.0, float(texture)))
    pore = min(0.2, max(0.0, float(pore)))
    protect = min(1.0, max(pore + 0.01, float(protect)))
    strictness = min(1.0, max(0.0, float(strictness)))

    w, h, data = RP.layer_pixels(base)
    sw, sh = RP.work_size(w, h)
    small = RP.scale_rgba(data, w, h, sw, sh) if (sw, sh) != (w, h) else data

    if skin_only:
        skin = SS.skin_mask(small, sw, sh, strictness)
    else:
        skin = None

    amps = TR.detail_amplitude(small, sw, sh, detail)
    tex = TR.texture_mask(amps, pore, protect)
    tex = TR.combine_mask(tex, skin)
    low = list(skin) if skin is not None else [1.0] * (sw * sh)

    if (sw, sh) != (w, h):
        tex_bytes = RP.scale_gray(TR.mask_to_bytes(tex), sw, sh, w, h)
        low_bytes = RP.scale_gray(TR.mask_to_bytes(low), sw, sh, w, h)
    else:
        tex_bytes = TR.mask_to_bytes(tex)
        low_bytes = TR.mask_to_bytes(low)
    hi, mean, painted = TR.stats(tex)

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
            host = RP.new_group(image, _("Texture Restore"), parent, position)

        low_lay = RP.layer_from_pixels(image, _("2 · Smooth (tone)"), w, h,
                                       data, host, 0, opaque=opaque)
        RP.append_blur(low_lay, radius,
                       label=_("Gaussian blur (smooth skin)"))
        m = low_lay.create_mask(Gimp.AddMaskType.BLACK)
        if m is None:
            raise RuntimeError(_("Could not create the layer mask."))
        RP.write_mask_pixels(m, w, h, low_bytes)
        low_lay.add_mask(m)

        tex_lay = RP.layer_from_pixels(image, _("3 · Texture (fine detail)"),
                                       w, h, data, host, 0,
                                       mode=Gimp.LayerMode.GRAIN_MERGE,
                                       opaque=opaque)
        RP.append_highpass(tex_lay, detail,
                           label=_("High pass (fine texture)"))
        tex_lay.set_opacity(float(texture))
        m2 = tex_lay.create_mask(Gimp.AddMaskType.BLACK)
        if m2 is None:
            raise RuntimeError(_("Could not create the layer mask."))
        RP.write_mask_pixels(m2, w, h, tex_bytes)
        tex_lay.add_mask(m2)

        RP.link_alpha_mask(image, base, host)

        try:
            image.set_selected_layers([tex_lay])
            tex_lay.set_edit_mask(True)
        except Exception:
            pass
    finally:
        image.undo_group_end()

    Gimp.displays_flush()
    try:
        msg = _("Texture Restore is set up: a smoothed layer with a grain-merge texture layer on top at %g%% opacity. Pores come back, large blemishes stay suppressed.") % texture
        msg += _("\nTexture mask: peak %d/255, mean %d/255, %.0f%% of pixels keep detail.")
        msg = msg % (int(round(hi * 255)), int(round(mean * 255)),
                     painted * 100.0)
        if auto_group:
            msg += _("\n(The layer has transparency, so it went into a group to preserve it.)")
        Gimp.message(msg)
    except Exception:
        pass
    return host or tex_lay


# ---- 程序包装 / procedure wrapper ------------------------------------------

class TextureRestorePlugin(Gimp.PlugIn):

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

        procedure.set_menu_label(_("Texture Restore (anti-plastic)"))
        procedure.add_menu_path("<Image>/SuperMrWang/Retouch/Classic")
        procedure.add_menu_path("<Layers>/SuperMrWang/Retouch/Classic")

        procedure.set_documentation(
            _("Restore fine texture after smoothing: adds a grain-merge texture layer over the smooth layer, masked so pores come back but large blemishes stay suppressed. The blur, the high-pass filter and both masks stay editable."),
            _("One click adds a masked fine-texture layer over a smoothed layer to avoid a plastic look."),
            name)
        procedure.add_double_argument(
            "radius", _("Smoothing radius (px)"),
            _("Gaussian blur of the smooth layer. Larger removes more skin tone variation."),
            0.5, 40.0, 6.0, GObject.ParamFlags.READWRITE)
        procedure.add_double_argument(
            "detail", _("Detail radius (px)"),
            """Radius of the fine texture. Keep it well below the smoothing radius: only detail finer than this is added back.""",
            0.5, 10.0, 2.0, GObject.ParamFlags.READWRITE)
        procedure.add_double_argument(
            "texture", _("Texture amount"),
            _("Opacity of the texture layer (0…100). 0 is pure smoothing, 100 restores all fine detail."),
            0.0, 100.0, 35.0, GObject.ParamFlags.READWRITE)
        procedure.add_double_argument(
            "pore", _("Pore detail ceiling"),
            _("Detail amplitude below this is kept in full (0…0.2). Raise it to bring back coarser texture."),
            0.0, 0.2, 0.035, GObject.ParamFlags.READWRITE)
        procedure.add_double_argument(
            "protect", _("Blemish cutoff"),
            _("Detail amplitude above this is suppressed (0…1). Lower it if blemishes come back with the texture."),
            0.0, 1.0, 0.15, GObject.ParamFlags.READWRITE)
        procedure.add_boolean_argument(
            "skin-only", _("Skin only (protect background)"),
            _("Masks both layers with a YCrCb skin selection so only skin is smoothed and textured."),
            True, GObject.ParamFlags.READWRITE)
        procedure.add_double_argument(
            "strictness", _("Skin strictness"),
            _("How narrow the skin selection is (used only when Skin only is on)."),
            0.0, 1.0, 0.5, GObject.ParamFlags.READWRITE)
        procedure.add_boolean_argument(
            "group", _("Put in a layer group"),
            _("Puts both layers into a pass-through group named Texture Restore."),
            True, GObject.ParamFlags.READWRITE)
        return procedure

    def run(self, procedure, run_mode, image, drawables, config, data):
        if len(drawables) != 1:
            raise RuntimeError(_("Select exactly one layer."))
        if RP is None or SS is None or TR is None:
            raise RuntimeError(_("Shared retouch helpers are missing: %s") % _IMPORT_ERROR)
        if not _dialog_run(procedure, run_mode, config):
            return procedure.new_return_values(Gimp.PDBStatusType.CANCEL, None)
        restore(image, drawables[0],
                config.get_property("radius"),
                config.get_property("detail"),
                config.get_property("texture"),
                config.get_property("pore"),
                config.get_property("protect"),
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
    Gimp.main(TextureRestorePlugin.__gtype__, sys.argv)
