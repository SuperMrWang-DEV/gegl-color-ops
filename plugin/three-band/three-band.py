#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""===========================================================================
 SuperMrWang · 三频分离（Three-band Separation）—— GIMP 3 Python 插件
 ---------------------------------------------------------------------------
 purpose  双频把图拆成「低频影调 + 高频细节」，三频再多拆一层中频：
             L 低频 = 高斯模糊(原图, r_large)             大色块 / 整体色调
             M 中频 = 0.5 + 高斯模糊(原图, r_mid) − L     明暗起伏 / 光影
             H 高频 = 0.5 + 原图 − 高斯模糊(原图, r_mid)  毛孔 / 痘印 / 细纹
           三层用两次「颗粒合并」叠回去严格等于原图。修光影时只动中频层：
           中性灰打底 + 白笔提亮、黑笔压暗，颜色和毛孔都不受影响——比高低频
           更精细，专治「色块对了但光影脏」。

 usage     选中一个栅格图层 → 菜单项。生成结构（自上而下）：

              三频分离                    组，穿透混合（带 alpha 时自动建组）
                ├─ 3 · 高频（细节）        颗粒合并
                ├─ 2 · 中频（光影）        颗粒合并 · 中性灰打底
                ├─ 1 · 低频（色调）        正常
                └─ 原图层（不动，可隐藏）

 note      三层都是可编辑像素层（不是滤镜）：中频层用中性灰画笔直接修光影
           是三频分离的核心用法，比非破坏滤镜更顺手。改分频半径请重新运行
           插件。蒙版默认用 YCrCb 肤色选区时，非皮肤处三段退化为
           「原图 / 中灰 / 中灰」，合成仍严格等于原图；可切整层。

           中频层在中灰附近浮动：单独看是一片灰，这是正常的，它只在颗粒
           合并模式里与另外两层合成彩色。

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
    import three_band_math as TB
    _IMPORT_ERROR = None
except Exception as _exc:
    RP = None
    SS = None
    TB = None
    _IMPORT_ERROR = _exc


PROC = 'lb-plugin-three-band'
PROC_LABEL = _("Three-band Separation")


def separate(image, base, r_large=24.0, r_mid=6.0, skin_only=True,
             strictness=0.5, make_group=True):
    """拆成低频 / 中频 / 高频三层；恒等时三层合成 = 原图。"""
    if base is None:
        raise RuntimeError(_("Nothing to split: no layer."))
    if base.is_group():
        raise RuntimeError(
            _("A layer group has no pixels of its own; pick a raster layer "
              "(right-click the group, then Merge Group)."))
    if RP is None or SS is None or TB is None:
        raise RuntimeError(_("Shared retouch helpers are missing: %s") % _IMPORT_ERROR)
    r_large = min(100.0, max(2.0, float(r_large)))
    r_mid = min(r_large - 0.5, max(0.5, float(r_mid)))

    w, h, data = RP.layer_pixels(base)
    sw, sh = RP.work_size(w, h)
    small = RP.scale_rgba(data, w, h, sw, sh) if (sw, sh) != (w, h) else data

    skin = SS.skin_mask(small, sw, sh, strictness) if skin_only else None
    bands = TB.three_bands(small, sw, sh, r_large, r_mid, skin)
    err = TB.recombine_error(bands[0], bands[1], bands[2], small)

    if (sw, sh) != (w, h):
        rgba = [RP.scale_rgba(TB.bands_to_rgba(b, sw * sh), sw, sh, w, h)
                for b in bands]
    else:
        rgba = [TB.bands_to_rgba(b, sw * sh) for b in bands]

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
            host = RP.new_group(image, _("Three-band Separation"),
                                parent, position)

        specs = (
            (_("1 · Low (tone)"), Gimp.LayerMode.NORMAL, rgba[0]),
            (_("2 · Mid (light & shade)"), Gimp.LayerMode.GRAIN_MERGE, rgba[1]),
            (_("3 · High (detail)"), Gimp.LayerMode.GRAIN_MERGE, rgba[2]),
        )
        layers = []
        for name, mode, pixels in specs:
            lay = RP.layer_from_pixels(image, name, w, h, pixels, host, 0,
                                       mode=mode, opaque=opaque)
            layers.append(lay)

        RP.link_alpha_mask(image, base, host)

        try:
            image.set_selected_layers([layers[1]])
        except Exception:
            pass
    finally:
        image.undo_group_end()

    Gimp.displays_flush()
    try:
        msg = _("Three-band Separation is set up: low (tone), mid (light and shade) and high (detail). Paint the mid layer with a soft grey brush to fix light and shade without touching colour or pores; the three layers still recombine to the original.")
        msg += _("\nSplit radii: %g px / %g px. Recombination error: %.1f/255.")
        msg = msg % (r_large, r_mid, err * 255.0)
        if auto_group:
            msg += _("\n(The layer has transparency, so it went into a group to preserve it.)")
        Gimp.message(msg)
    except Exception:
        pass
    return host or layers[1]


# ---- 程序包装 / procedure wrapper ------------------------------------------

class ThreeBandPlugin(Gimp.PlugIn):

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

        procedure.set_menu_label(_("Three-band Separation"))
        procedure.add_menu_path("<Image>/SuperMrWang/Retouch/Classic")
        procedure.add_menu_path("<Layers>/SuperMrWang/Retouch/Classic")

        procedure.set_documentation(
            _("Split an image into low (tone), mid (light and shade) and high (detail) bands that recombine to the original. Paint the neutral-grey mid layer to fix lighting without touching colour or pores."),
            _("One click builds three editable bands: tone, light and shade, and detail."),
            name)
        procedure.add_double_argument(
            "r-large", _("Tone radius (px)"),
            _("Large blur radius. Sets the boundary between low and mid: larger pushes more into the tone layer."),
            2.0, 100.0, 24.0, GObject.ParamFlags.READWRITE)
        procedure.add_double_argument(
            "r-mid", _("Detail radius (px)"),
            _("Smaller blur radius. Sets the boundary between mid and high: smaller leaves more fine detail in the high layer."),
            0.5, 50.0, 6.0, GObject.ParamFlags.READWRITE)
        procedure.add_boolean_argument(
            "skin-only", _("Skin only (protect background)"),
            _("Masks the split with a YCrCb skin selection so only skin is separated; the background still recombines to the original exactly."),
            True, GObject.ParamFlags.READWRITE)
        procedure.add_double_argument(
            "strictness", _("Skin strictness"),
            _("How narrow the skin selection is (used only when Skin only is on)."),
            0.0, 1.0, 0.5, GObject.ParamFlags.READWRITE)
        procedure.add_boolean_argument(
            "group", _("Put in a layer group"),
            _("Puts the three bands into a pass-through group named Three-band Separation."),
            True, GObject.ParamFlags.READWRITE)
        return procedure

    def run(self, procedure, run_mode, image, drawables, config, data):
        if len(drawables) != 1:
            raise RuntimeError(_("Select exactly one layer."))
        if RP is None or SS is None or TB is None:
            raise RuntimeError(_("Shared retouch helpers are missing: %s") % _IMPORT_ERROR)
        if not _dialog_run(procedure, run_mode, config):
            return procedure.new_return_values(Gimp.PDBStatusType.CANCEL, None)
        separate(image, drawables[0],
                 config.get_property("r-large"),
                 config.get_property("r-mid"),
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
    Gimp.main(ThreeBandPlugin.__gtype__, sys.argv)
