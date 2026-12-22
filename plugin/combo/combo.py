#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""===========================================================================
 SuperMrWang · Combo —— GIMP 常用操作一键面板（TK9 Combo 风格）
 ---------------------------------------------------------------------------
 purpose   把日常修图最常点的 GIMP 操作收进一个面板：图层、选区、蒙版、
           变换、图像，共 30 个按钮；点击即作用于当前图像 / 当前图层，
           每步一个 undo group，可用 Ctrl+Z 回退。
 menu      SuperMrWang → Tools → Combo…
 usage     选一个栅格图层 → 菜单项 → 点按钮；面板不关闭，可连续点。
           PDB 的 action 参数可用同样名字做非交互调用。
 note      1. 所有写操作都包在 image.undo_group_start/end 里，结束刷显示。
           2. 按钮只接受顶层图层；图层组先在 GIMP 里合并再用。
           3. 没有内置「撤销」按钮：GIMP 自己的 Ctrl+Z 能逐步回退这些
              分组后的操作。
 license   GPL-3.0-or-later，见工程根目录 LICENSE
 ==========================================================================="""

import os as _os
import sys as _sys

import gi
gi.require_version('Gimp', '3.0')
gi.require_version('Gtk', '3.0')
from gi.repository import Gimp, GLib, GObject, Gtk

_here = _os.path.dirname(_os.path.abspath(__file__))
for _cand in (_os.path.join(_here, '_shared'),
              _os.path.normpath(_os.path.join(_here, '..', '_shared'))):
    if _os.path.isdir(_cand) and _cand not in _sys.path:
        _sys.path.append(_cand)

try:
    from lb_i18n import _                       # noqa: F811
except Exception:
    def _(message):
        return GLib.dgettext(None, message)

import lb_style as ST                           # noqa: E402

PROC_NAME = 'lb-plugin-combo'

# (分组标题, [(key, 按钮文字, 提示), ...])
ACTION_GROUPS = (
    (_("Layer"), [
        ('duplicate-layer', _("Duplicate layer"),
         _("Copy the current layer and place it above")),
        ('merge-down', _("Merge down"),
         _("Merge the current layer into the one below")),
        ('merge-visible', _("Merge visible"),
         _("Merge all visible layers into one")),
        ('flatten', _("Flatten image"),
         _("Flatten the image onto the background colour")),
        ('new-layer', _("New transparent layer"),
         _("Add a transparent layer at the top of the image")),
        ('layer-to-image', _("Layer to image size"),
         _("Resize the layer to cover the whole canvas")),
        ('crop-layer-to-selection', _("Crop layer to selection"),
         _("Shrink the layer to the active selection")),
        ('delete-layer', _("Delete layer"),
         _("Remove the current layer (disabled for the last layer)")),
    ]),
    (_("Selection"), [
        ('select-all', _("Select all"), _("Select the whole image")),
        ('select-none', _("Select none"), _("Clear the selection")),
        ('selection-invert', _("Invert selection"),
         _("Swap selected and unselected pixels")),
        ('feather', _("Feather 8 px"), _("Feather the selection by 8 px")),
        ('grow', _("Grow 4 px"), _("Grow the selection by 4 px")),
        ('shrink', _("Shrink 4 px"), _("Shrink the selection by 4 px")),
        ('save-selection', _("Selection to channel"),
         _("Save the active selection as a new channel")),
    ]),
    (_("Mask"), [
        ('mask-white', _("Add white mask"),
         _("Add an all-white layer mask (nothing hidden)")),
        ('mask-black', _("Add black mask"),
         _("Add an all-black layer mask (everything hidden)")),
        ('mask-selection', _("Add selection mask"),
         _("Turn the active selection into a layer mask")),
        ('mask-apply', _("Apply mask"),
         _("Bake the mask into the layer pixels and remove it")),
        ('mask-discard', _("Delete mask"),
         _("Discard the layer mask without changing pixels")),
        ('mask-toggle', _("Show / hide mask"),
         _("Toggle mask display without changing pixels")),
    ]),
    (_("Transform"), [
        ('rotate-90', _("Rotate 90° CW"),
         _("Rotate the current layer 90 degrees clockwise")),
        ('rotate-180', _("Rotate 180°"),
         _("Rotate the current layer 180 degrees")),
        ('flip-h', _("Flip horizontal"),
         _("Mirror the layer left to right")),
        ('flip-v', _("Flip vertical"),
         _("Mirror the layer top to bottom")),
    ]),
    (_("Image"), [
        ('duplicate-image', _("Duplicate image"),
         _("Open a copy of the current image in a new window")),
        ('crop-image-to-selection', _("Crop image to selection"),
         _("Crop the canvas to the active selection")),
        ('autocrop', _("Auto-crop image"),
         _("Crop the canvas to the non-background content")),
        ('resize-to-layers', _("Fit canvas to layers"),
         _("Resize the canvas so all layers fit")),
        ('copy-visible', _("Copy visible"),
         _("Copy the merged visible pixels to the clipboard")),
    ]),
)

ACTION_KEYS = tuple(k for _t, items in ACTION_GROUPS for k, _l, _d in items)


def _layer_of(image, drawable):
    """只接受当前图像的顶层栅格图层，避免误操作图层组。"""
    if not isinstance(drawable, Gimp.Layer):
        return None, _("Select a raster layer first")
    try:
        layers = image.get_layers()
    except Exception:
        layers = []
    if drawable not in layers:
        return None, _("Use a top-level layer (merge the group first)")
    return drawable, None


def _select(image, layer):
    if layer is not None:
        try:
            image.set_selected_layers([layer])
        except Exception:
            pass


def _sel_rect(image):
    """返回 (x1, y1, w, h)；bounds 的头两项是 success / non_empty。"""
    ok, non_empty, x1, y1, x2, y2 = image.get_selection().bounds(image)
    if not ok or not non_empty or x2 <= x1 or y2 <= y1:
        return None
    return x1, y1, x2 - x1, y2 - y1


def _apply_action(image, drawable, key):
    """执行一个动作，返回 (成功?, 状态文字)。不做 undo 分组。"""
    if key not in ACTION_KEYS:
        return False, _("Unknown action: %s") % key

    # 选区动作不需要图层；其余动作都要一个顶层图层。
    need_layer = not key in ('select-all', 'select-none', 'selection-invert',
                             'feather', 'grow', 'shrink', 'save-selection',
                             'flatten', 'merge-visible', 'duplicate-image',
                             'crop-image-to-selection', 'autocrop',
                             'resize-to-layers', 'copy-visible')
    lay = None
    if need_layer:
        lay, err = _layer_of(image, drawable)
        if err:
            return False, err

    if key == 'duplicate-layer':
        new = lay.copy()
        new.set_name(lay.get_name() + _(" copy"))
        pos = image.get_item_position(lay)
        image.insert_layer(new, lay.get_parent(), pos)
        _select(image, new)
    elif key == 'merge-down':
        pos = image.get_item_position(lay)
        if pos >= len(image.get_layers()) - 1:
            return False, _("No layer below to merge into")
        merged = image.merge_down(lay, Gimp.MergeType.EXPAND_AS_NECESSARY)
        _select(image, merged)
    elif key == 'merge-visible':
        merged = image.merge_visible_layers(Gimp.MergeType.CLIP_TO_IMAGE)
        _select(image, merged)
    elif key == 'flatten':
        _select(image, image.flatten())
    elif key == 'new-layer':
        base = image.get_base_type()
        if base == Gimp.ImageBaseType.RGB:
            itype = Gimp.ImageType.RGBA_IMAGE
        elif base == Gimp.ImageBaseType.GRAY:
            itype = Gimp.ImageType.GRAYA_IMAGE
        else:
            return False, _("Only RGB / grayscale images are supported")
        new = Gimp.Layer.new(image, _("New layer"), image.get_width(),
                             image.get_height(), itype, 100.0,
                             Gimp.LayerMode.NORMAL)
        image.insert_layer(new, None, 0)
        _select(image, new)
    elif key == 'layer-to-image':
        lay.resize_to_image_size()
    elif key == 'crop-layer-to-selection':
        rect = _sel_rect(image)
        if rect is None:
            return False, _("No active selection")
        x, y, w, h = rect
        _ok_off, ox, oy = lay.get_offsets()
        nx1, ny1 = max(x, ox), max(y, oy)
        nx2, ny2 = min(x + w, ox + lay.get_width()), \
                   min(y + h, oy + lay.get_height())
        if nx2 <= nx1 or ny2 <= ny1:
            return False, _("Selection does not intersect the layer")
        # GIMP 的 resize 偏移是「旧原点在新框里的位置」，方向与图层新偏移相反
        lay.resize(nx2 - nx1, ny2 - ny1, ox - nx1, oy - ny1)
    elif key == 'delete-layer':
        if len(image.get_layers()) <= 1:
            return False, _("Cannot delete the only layer")
        nxt = image.get_layers()[min(1, len(image.get_layers()) - 1)]
        image.remove_layer(lay)
        _select(image, nxt)
    elif key == 'select-all':
        Gimp.Selection.all(image)
    elif key == 'select-none':
        Gimp.Selection.none(image)
    elif key == 'selection-invert':
        Gimp.Selection.invert(image)
    elif key == 'feather':
        Gimp.Selection.feather(image, 8.0)
    elif key == 'grow':
        Gimp.Selection.grow(image, 4)
    elif key == 'shrink':
        Gimp.Selection.shrink(image, 4)
    elif key == 'save-selection':
        if image.get_selection().is_empty(image):
            return False, _("No active selection")
        image.get_selection().save(image)
    elif key in ('mask-white', 'mask-black', 'mask-selection'):
        if lay.get_mask() is not None:
            return False, _("Layer already has a mask")
        kind = {'mask-white': Gimp.AddMaskType.WHITE,
                'mask-black': Gimp.AddMaskType.BLACK,
                'mask-selection': Gimp.AddMaskType.SELECTION}[key]
        lay.add_mask(lay.create_mask(kind))
    elif key in ('mask-apply', 'mask-discard'):
        if lay.get_mask() is None:
            return False, _("Layer has no mask")
        mode = (Gimp.MaskApplyMode.APPLY if key == 'mask-apply'
                else Gimp.MaskApplyMode.DISCARD)
        lay.remove_mask(mode)
    elif key == 'mask-toggle':
        if lay.get_mask() is None:
            return False, _("Layer has no mask")
        lay.set_show_mask(not bool(lay.get_show_mask()))
    elif key in ('rotate-90', 'rotate-180'):
        kind = (Gimp.RotationType.DEGREES90 if key == 'rotate-90'
                else Gimp.RotationType.DEGREES180)
        transformed = lay.transform_rotate_simple(kind, True, 0.0, 0.0)
        _select(image, transformed)
    elif key in ('flip-h', 'flip-v'):
        kind = (Gimp.OrientationType.HORIZONTAL if key == 'flip-h'
                else Gimp.OrientationType.VERTICAL)
        transformed = lay.transform_flip_simple(kind, True, 0.0)
        _select(image, transformed)
    elif key == 'duplicate-image':
        new = image.duplicate()
        try:
            Gimp.Display.new(new)
        except Exception:
            pass
    elif key == 'crop-image-to-selection':
        rect = _sel_rect(image)
        if rect is None:
            return False, _("No active selection")
        x, y, w, h = rect
        image.crop(w, h, x, y)
    elif key == 'autocrop':
        image.autocrop()
    elif key == 'resize-to-layers':
        image.resize_to_layers()
    elif key == 'copy-visible':
        if not Gimp.edit_copy_visible(image):
            return False, _("Nothing to copy")
    return True, _("Done: %s") % dict(
        (k, l) for _t, items in ACTION_GROUPS for k, l, _d in items)[key]


def run_action(image, drawable, key):
    """执行并包一层 undo group；返回 (成功?, 状态文字)。"""
    try:
        image.undo_group_start()
    except Exception:
        pass
    try:
        ok, msg = _apply_action(image, drawable, key)
    except Exception as exc:
        ok, msg = False, _("%s failed: %s") % (key, exc)
    finally:
        try:
            image.undo_group_end()
        except Exception:
            pass
        try:
            Gimp.displays_flush()
        except Exception:
            pass
    return ok, msg


def build_dialog(proc_name=None, image=None, drawable=None):
    """建按钮面板但不 run()：无头回归直接调 ctx['run_action']。"""
    ST.install_css()
    dlg = Gtk.Dialog.new()
    dlg.get_style_context().add_class('lb-dialog')
    dlg.set_title(_("Combo"))
    dlg.add_button(_("_Close"), Gtk.ResponseType.CLOSE)
    try:
        ST._style_action_buttons(dlg, adaptive=True)
    except Exception:
        pass
    box = dlg.get_content_area()
    box.add(ST.header("CB", _("Combo"),
                      _("One-click GIMP actions on the current image / layer")))
    hint = ST.label(_("Click a button to act on the current layer; "
                      "every step is one undo group."), cls='lb-dim')
    box.add(hint)

    ctx = {'image': image, 'drawable': drawable, 'buttons': {},
           'last': [None, None]}
    status = ST.label("", cls='lb-dim')
    ctx['status'] = status

    def do(key):
        ok, msg = run_action(image, drawable, key)
        ctx['last'] = [ok, msg]
        status.set_label(msg)
        return ok

    ctx['run_action'] = do

    for title, items in ACTION_GROUPS:
        card = ST.card(8)
        card.add(ST.sect(title))
        grid = Gtk.Grid.new()
        grid.set_column_homogeneous(True)
        grid.set_row_spacing(6)
        grid.set_column_spacing(6)
        for idx, (key, label, tip) in enumerate(items):
            btn = Gtk.Button.new_with_label(label)
            btn.set_tooltip_text(tip)
            btn.connect('clicked', lambda *_a, k=key: do(k))
            grid.attach(btn, idx % 3, idx // 3, 1, 1)
            ctx['buttons'][key] = btn
        card.add(grid)
        box.add(card)

    box.add(status)
    dlg.set_default_size(690, 820)
    return dlg, ctx


def show_dialog(procedure, image, drawable):
    dlg, _ctx = build_dialog(procedure.get_name() if procedure else None,
                             image, drawable)
    dlg.show_all()                      # GTK3：run() 不会递归显示子控件
    ST.attach_dialog(dlg, PROC_NAME)
    try:
        response = dlg.run()
    finally:
        dlg.destroy()
    return response != Gtk.ResponseType.CANCEL


class ComboPlugin(Gimp.PlugIn):

    def do_set_i18n(self, procname):
        return True, 'gegl-color-ops', None

    def do_query_procedures(self):
        return [PROC_NAME]

    def do_create_procedure(self, name):
        procedure = Gimp.ImageProcedure.new(
            self, name, Gimp.PDBProcType.PLUGIN, self.run, None)
        procedure.set_image_types('RGB* GRAY*')
        procedure.set_sensitivity_mask(Gimp.ProcedureSensitivityMask.DRAWABLE)
        procedure.set_menu_label(_("Combo…"))
        procedure.set_documentation(
            _("One-click panel of common GIMP layer / selection / mask / "
              "transform / image actions"),
            _("A TK9-Combo-style panel: click a button to run a common GIMP "
              "action on the current top-level layer; each action is one "
              "undo group. The same actions can be called non-interactively."),
            name)
        procedure.set_attribution('SuperMrWang', 'SuperMrWang', '2026')
        procedure.add_string_argument(
            'action', _("Action"), _("Action key, e.g. duplicate-layer"),
            '', GObject.ParamFlags.READWRITE)
        procedure.add_menu_path('<Image>/SuperMrWang/Tools/Combo')
        return procedure

    def run(self, procedure, run_mode, image, drawables, config, data):
        if image is None:
            return procedure.new_return_values(
                Gimp.PDBStatusType.CALLING_ERROR,
                GLib.Error(_("No image open")))
        drawable = drawables[0] if drawables else None
        try:
            if run_mode == Gimp.RunMode.INTERACTIVE:
                if not show_dialog(procedure, image, drawable):
                    return procedure.new_return_values(
                        Gimp.PDBStatusType.CANCEL, None)
                return procedure.new_return_values(
                    Gimp.PDBStatusType.SUCCESS, None)
            action = config.get_property('action') or ''
            if action not in ACTION_KEYS:
                return procedure.new_return_values(
                    Gimp.PDBStatusType.CALLING_ERROR,
                    GLib.Error(_("Unknown action: %s") % action))
            ok, msg = run_action(image, drawable, action)
            if not ok:
                return procedure.new_return_values(
                    Gimp.PDBStatusType.EXECUTION_ERROR, GLib.Error(msg))
            return procedure.new_return_values(
                Gimp.PDBStatusType.SUCCESS, None)
        except Exception as exc:
            return procedure.new_return_values(
                Gimp.PDBStatusType.EXECUTION_ERROR, GLib.Error(str(exc)))


if __name__ == '__main__':
    Gimp.main(ComboPlugin.__gtype__, _sys.argv)
