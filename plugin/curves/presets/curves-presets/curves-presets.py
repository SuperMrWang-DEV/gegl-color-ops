#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""===========================================================================
 SuperMrWang · 曲线预设 / Curve presets
 ---------------------------------------------------------------------------
 菜单     SuperMrWang → Curves → Presets → Tone / Split tone / Hue / By hue
 过程     lb-plugin-curves-preset-<key>（26 个，一个预设一个过程）
 算子     复用 lb:lab-curves / lb:lch-curves / lb:lch-pull

 曲线对话框给你任意形状，代价是每次都得从对角线开始拖。可真正每天要用的
 形状就那么二十来个：S 曲线、褪色、青橙、天空加深。这个插件把它们写成表，
 点一下直接挂到图层上。

 为什么是活滤镜不是烘焙：和对话框一样，原像素不动，按 Ctrl+Z 撤得掉，点完
 再打开曲线对话框能接着微调（`curve_apply.find_filter` 找的是同一条滤镜）。
 要落到像素是对话框里那个「烘焙进本层」的事，不该由预设替他决定。

 四条曲线族的区别（这也是「特殊曲线」到底有几条）：
 · 普通曲线（Lab L/a/b、LCh L/C、HSV S/V、CMYK）：横轴查**自己的值**。
 · 色相曲线（LCh h、HSV H）：横轴是色相，纵轴是**偏移**，0.5 = 不转。
 · LCh Pull（三条）：横轴都是色相，纵轴是明度偏移 / 彩度倍率 / 色相旋转，
   三条同时按同一个色相窗口动——这才是「按色相转成颜色」。

 这个文件只做 GIMP 那层胶水（注册 26 个过程、拼菜单）；预设本身在
 presets_data.py，那边不 import gi，纯 Python 回归能直接跑。

 license  GPL-3.0-or-later，见工程根目录 LICENSE
 ============================================================================"""

import os as _os
import sys as _sys

import gi
gi.require_version('Gimp', '3.0')
from gi.repository import Gimp, GLib                     # noqa: E402

_here = _os.path.dirname(_os.path.abspath(__file__))
for _cand in (_here,
              _os.path.join(_here, '_shared'),
              _os.path.normpath(_os.path.join(_here, '..', '_shared')),
              _os.path.normpath(_os.path.join(_here, '..', '..', '_shared')),
              _os.path.normpath(_os.path.join(_here, '..', '..', '..', '_shared'))):
    if _os.path.isdir(_cand) and _cand not in _sys.path:
        _sys.path.append(_cand)

try:
    from lb_i18n import _                       # noqa: F811
except Exception:
    def _(s):
        return s

import curve_apply as CA                       # noqa: E402
import curve_math as CM                        # noqa: E402
import presets_data as PD                      # noqa: E402

PROC_PREFIX = 'lb-plugin-curves-preset-'
MENU_ROOT = '<Image>/SuperMrWang/Curves/Presets'
MENU_LAYERS = '<Layers>/SuperMrWang/Curves/Presets'

PROC_NAMES = [PROC_PREFIX + p['key'] for p in PD.PRESETS]
BY_PROC = dict((PROC_PREFIX + p['key'], p) for p in PD.PRESETS)


class CurvesPresetsPlugin(Gimp.PlugIn):
    def do_set_i18n(self, name):
        return False, '', ''

    def do_query_procedures(self):
        return list(PROC_NAMES)

    def do_create_procedure(self, name):
        preset = BY_PROC.get(name)
        if preset is None:
            return None
        procedure = Gimp.ImageProcedure.new(
            self, name, Gimp.PDBProcType.PLUGIN, self.run, None)
        procedure.set_image_types("RGB*")
        procedure.set_sensitivity_mask(Gimp.ProcedureSensitivityMask.DRAWABLE)
        procedure.set_menu_label(preset['label'])
        procedure.set_documentation(
            _("Apply the “%s” curve preset to the selected layer") % preset['label'],
            _("Writes the preset onto the layer as a live curve filter, the "
              "same filter the Curves dialog edits, so it can be tweaked "
              "afterwards and undone with Ctrl+Z."),
            name)
        procedure.set_attribution("SuperMrWang", "SuperMrWang", "2026")
        group = PD.group_label(preset['group'])
        procedure.add_menu_path('%s/%s' % (MENU_ROOT, group))
        procedure.add_menu_path('%s/%s' % (MENU_LAYERS, group))
        return procedure

    def run(self, procedure, run_mode, image, drawables, config, data):
        if image is None or not drawables:
            return procedure.new_return_values(
                Gimp.PDBStatusType.CALLING_ERROR,
                GLib.Error(_("No image or no layer selected")))
        preset = BY_PROC.get(procedure.get_name())
        if preset is None:
            return procedure.new_return_values(
                Gimp.PDBStatusType.CALLING_ERROR,
                GLib.Error(_("Unknown preset")))
        drawable = drawables[0]
        op = CM.SPACES[preset['space']]['op']
        try:
            CA.apply_curves(drawable, op, PD.preset_text(preset),
                            CA.OUTPUT_FILTER, PD.preset_limit(preset))
            return procedure.new_return_values(
                Gimp.PDBStatusType.SUCCESS, GLib.Error())
        except Exception as exc:
            import traceback
            traceback.print_exc()
            Gimp.message("curves preset: %s" % exc)
            return procedure.new_return_values(
                Gimp.PDBStatusType.EXECUTION_ERROR, GLib.Error(str(exc)))


if __name__ == '__main__':
    Gimp.main(CurvesPresetsPlugin.__gtype__, _sys.argv)
