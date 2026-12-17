#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""===========================================================================
 SuperMrWang · 背景橡皮擦（按颜色擦背景，一次擦整层）—— GIMP 3 Python 插件
 ---------------------------------------------------------------------------
 purpose   把「和背景颜色接近」的像素擦成透明，主体留下。相当于 PS 的背景
           橡皮擦，但**没有那支笔**——GIMP 3.2 的 Python 绑定里没有任何工具
           注册 API（dir(Gimp) 里 register_* 一个都没有），所以只能在整层或
           选区上算一次。换掉笔之后有个额外好处：判断「哪片算背景」用的是
           全局连通性，而不是笔尖附近，主体内部恰好同色的地方（白衬衫上的
           扣子、眼睛高光）不会被擦穿。

 menu      SuperMrWang → Mask → 背景橡皮擦…

 usage     选中图层 → 菜单 → 调容差/软边 → 确定。
           三种输出：擦掉像素（写 alpha）、图层蒙版（非破坏）、只做选区。

 note      三个坑：
           1. **不要用「选区 + 删除」自己实现软边**。羽化出来的软边是按像素
              糊的，主体边缘会跟着糊；这里的软边是按**颜色差**给渐变，主体
              边界不动，只有「像背景」的程度在变。
           2. **连通判据要用软边外沿**。只判容差以内的话，渐变带会被硬切成
              台阶，反而在主体边上留一圈擦不掉的灰边。
           3. **擦像素交给 gimp-drawable-edit-clear**，不要在 Python 里乘
              alpha：clear 对软选区做的就是 alpha *= (1 - sel)，C 速度，而且
              和图层原有透明度自动复合。

 license   GPL-3.0-or-later，见工程根目录 LICENSE
 ==========================================================================="""

import os as _os
import sys as _sys
import time

import gi
gi.require_version('Gimp', '3.0')
gi.require_version('Gegl', '0.4')
from gi.repository import Gimp, Gegl, GLib, GObject

_here = _os.path.dirname(_os.path.abspath(__file__))
for _cand in (_os.path.join(_here, '_shared'),
              _os.path.normpath(_os.path.join(_here, '..', '_shared'))):
    if _os.path.isdir(_cand) and _cand not in _sys.path:
        _sys.path.append(_cand)

import lb_style as ST                          # noqa: E402
import preview_geom as PG                      # noqa: E402

try:
    from lb_i18n import _          # noqa: F811
except Exception:                  # helper 不在：保持可用，只是不翻译
    def _(message):
        return GLib.dgettext(None, message)

import mask_io as MI                           # noqa: E402
import key_math as KM                          # noqa: E402
import refine_math as RM                       # noqa: E402  只用 compose_preview

PROC = 'lb-plugin-bg-eraser'

SAMPLE_AUTO = 'auto'
SAMPLE_FG = 'fg'

OUT_PIXELS = 'pixels'
OUT_MASK = 'mask'
OUT_SELECTION = 'selection'

PREVIEW_EDGE = PG.edge(600)

DEFAULT_TOLERANCE = KM.DEFAULT_TOLERANCE
DEFAULT_SOFTNESS = KM.DEFAULT_SOFTNESS
DEFAULT_PROTECT = KM.DEFAULT_PROTECT
AUTO_WORK = 1600          # 没有 numpy 时的默认工作尺寸


# ---- 颜色小工具 -------------------------------------------------------------

def _colour_rgb8(colour):
    """Gegl.Color → (r, g, b) 0..255。

    必须用 get_rgba_with_space()：get_rgba() 给的是线性光坐标，乘 255 会得到
    一张暗得多的颜色（同一个 #C2410C 会读成暗红）。
    """
    try:
        rgba = colour.get_rgba_with_space()
    except Exception:                                   # noqa: BLE001
        rgba = colour.get_rgba()
    return (int(round(rgba.red * 255.0)),
            int(round(rgba.green * 255.0)),
            int(round(rgba.blue * 255.0)))


def _hex(rgb):
    return '#%02X%02X%02X' % (int(rgb[0]), int(rgb[1]), int(rgb[2]))


def _fmt_size(w, h):
    return '%d×%d' % (int(w), int(h))


def _auto_work(long_edge):
    """0 = 自动：有 numpy 就原分辨率，没有就压到 1600（纯 Python 每百万像素约 0.5 s）。"""
    if KM.has_numpy():
        return 0
    return min(int(long_edge), AUTO_WORK)


# ---- 主流程 ----------------------------------------------------------------

def erase_background(image, drawable, tolerance=DEFAULT_TOLERANCE,
                     softness=DEFAULT_SOFTNESS, contiguous=True,
                     protect=DEFAULT_PROTECT, sample=SAMPLE_AUTO,
                     output=OUT_PIXELS, work_size=0, on_tick=None):
    """读图层 → 算保留 alpha → 落成选区 → 按 output 输出。返回 info。"""
    t0 = time.time()
    lw, lh = drawable.get_width(), drawable.get_height()
    if lw < 2 or lh < 2:
        raise RuntimeError(_("The layer is empty — nothing to erase"))

    work = int(work_size or 0)
    if work <= 0:
        work = _auto_work(max(lw, lh))
    if work <= 0 or work > max(lw, lh):
        work = 0                                  # 0 = 原分辨率

    w, h, rgba = MI.read_drawable_rgba(drawable, work or max(lw, lh))
    if on_tick:
        on_tick()

    fg = _colour_rgb8(Gimp.context_get_foreground())
    bg = fg if sample == SAMPLE_FG else None
    alpha, info = KM.key_alpha(
        rgba, w, h, bg=bg, tolerance=float(tolerance),
        softness=float(softness), contiguous=bool(contiguous),
        fg=fg if float(protect) > 0 else None, protect=float(protect))
    if on_tick:
        on_tick()

    if info["erased_ratio"] <= 0.0005:
        raise RuntimeError(
            _("Nothing matched the background colour (%s). Raise the "
              "tolerance, or switch the sample source to \"Foreground "
              "colour\" and pick the colour you want gone.")
            % _hex(info["background"]))

    ok, ox, oy = drawable.get_offsets()
    if not ok:
        ox = oy = 0

    # alpha 是「保留多少」。擦像素要的是「擦哪里」，所以先取反再当选区：
    # clear 对软选区做的就是 alpha *= (1 - sel)，sel = 255 - keep 正好等于
    # alpha *= keep/255。蒙版和选区则直接用 keep（白 = 保留）。
    keep_sel = alpha
    erase_sel = KM.invert_alpha(alpha)
    MI.selection_from_mask(
        image, erase_sel if output == OUT_PIXELS else keep_sel, w, h,
        size=(lw, lh), offset=(ox, oy))
    if on_tick:
        on_tick()

    baked = False
    if output == OUT_PIXELS:
        # 没有 alpha 通道的图层，clear 不会变透明——它会把选中的地方**填成
        # 背景色**（实测：一张 RGB_IMAGE 图层擦完变成一片纯色，看起来像插件
        # 把背景刷成了绿色）。先补上 alpha 再擦。
        if not drawable.has_alpha():
            drawable.add_alpha()
        MI.pdb('gimp-drawable-edit-clear', drawable=drawable)
        MI.pdb('gimp-selection-none', image=image)
    elif output == OUT_MASK:
        old = drawable.get_mask()
        if old is not None:
            # 已有蒙版：先烘进 alpha（外观不变），否则 add_mask 会失败
            drawable.remove_mask(Gimp.MaskApplyMode.APPLY)
            baked = True
        mask_obj = drawable.create_mask(Gimp.AddMaskType.SELECTION)
        if mask_obj is None:
            raise RuntimeError(_("Could not create a layer mask from the "
                                 "selection"))
        drawable.add_mask(mask_obj)
        MI.pdb('gimp-selection-none', image=image)
    # OUT_SELECTION：什么都不做，选区留着给下一步用

    info.update({"work": (w, h), "layer": (lw, lh), "output": output,
                 "baked_existing_mask": baked,
                 "seconds": round(time.time() - t0, 2)})
    return info


# ---- 对话框 ----------------------------------------------------------------

def _scale_row(box, label, lo, hi, step, value, digits=0):
    """一行滑杆：左边名字 + 右边数值。返回 Gtk.Scale。"""
    from gi.repository import Gtk
    row = Gtk.Box.new(Gtk.Orientation.HORIZONTAL, 8)
    name = Gtk.Label.new(label)
    name.set_xalign(0.0)
    name.set_size_request(104, -1)
    scale = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, lo, hi, step)
    scale.set_digits(digits)
    scale.set_value(value)
    scale.set_draw_value(True)
    scale.set_hexpand(True)
    row.add(name)
    row.add(scale)
    box.add(row)
    return scale


def _combo_row(box, label, items, active):
    from gi.repository import Gtk
    row = Gtk.Box.new(Gtk.Orientation.HORIZONTAL, 8)
    name = Gtk.Label.new(label)
    name.set_xalign(0.0)
    name.set_size_request(104, -1)
    combo = Gtk.ComboBoxText.new()
    for key, text in items:
        combo.append(key, text)
    combo.set_active_id(active)
    combo.set_hexpand(True)
    row.add(name)
    row.add(combo)
    box.add(row)
    return combo


def build_dialog(config, image, drawable):
    """建出对话框，返回 (dlg, ctx)。**故意不 run()**：无头回归可以直接调
    ctx["render"] 验证预览真的画出来了。"""
    from gi.repository import Gtk, GdkPixbuf

    lw, lh = drawable.get_width(), drawable.get_height()
    pw, ph, prgba = MI.read_drawable_rgba(drawable, PREVIEW_EDGE)

    dlg = Gtk.Dialog.new()
    dlg.set_title(_("Background Eraser"))
    dlg.add_button(_("_Cancel"), Gtk.ResponseType.CANCEL)
    dlg.add_button(_("_Apply"), Gtk.ResponseType.OK)
    dlg.set_default_response(Gtk.ResponseType.OK)

    area = dlg.get_content_area()
    area.set_spacing(6)

    outer = Gtk.Box.new(Gtk.Orientation.HORIZONTAL, 12)
    wrap = Gtk.Box.new(Gtk.Orientation.VERTICAL, 10)
    wrap.add(ST.header("ERASER", _("Background Eraser"),
                       _("brush over the background to remove it")))
    wrap.add(outer)
    area.add(wrap)
    ST.skin_panel(dlg, wrap)

    # ---- 左：预览 ----
    left = Gtk.Box.new(Gtk.Orientation.VERTICAL, 6)
    frame = Gtk.Frame.new()
    preview = Gtk.Image.new()
    frame.add(preview)
    left.add(frame)
    mode_row = Gtk.Box.new(Gtk.Orientation.HORIZONTAL, 4)
    left.add(mode_row)
    buttons = {}
    first = None
    for key, label in (("checker", _("Checker")), ("white", _("White")),
                       ("red", _("Red overlay"))):
        btn = Gtk.RadioButton.new_with_label_from_widget(first, label)
        if first is None:
            first = btn
        buttons[key] = btn
        mode_row.add(btn)
    outer.add(left)

    # ---- 右：参数 ----
    right = Gtk.Box.new(Gtk.Orientation.VERTICAL, 4)
    right.set_size_request(330, -1)
    outer.add(right)

    sample = _combo_row(right, _("Sample"), [
        (SAMPLE_AUTO, _("Auto (median of the borders)")),
        (SAMPLE_FG, _("Foreground colour")),
    ], config.get_property('sample') or SAMPLE_AUTO)
    sample.set_tooltip_text(_(
        "Auto reads a median colour from a thin band along the four borders — "
        "a stray sleeve or a strand of hair will not drag it away. Foreground "
        "colour is what you pick with the eyedropper, for when the background "
        "is not uniform"))

    s_tol = _scale_row(right, _("Tolerance"), 0, 100, 1,
                       config.get_property('tolerance'))
    s_tol.set_tooltip_text(_(
        "How far a pixel may sit from the background colour and still be "
        "erased. The number is roughly a per-channel difference, so 22 means "
        "\"within 22 levels on each channel\""))
    s_soft = _scale_row(right, _("Soft edge"), 0, 100, 1,
                        config.get_property('softness'))
    s_soft.set_tooltip_text(_(
        "Width of the colour ramp above the tolerance, in the same units. "
        "This is not feathering: the subject outline does not move, only how "
        "\"background-like\" a pixel is"))

    contiguous = Gtk.CheckButton.new_with_label(
        _("Only erase what touches the border"))
    contiguous.set_active(bool(config.get_property('contiguous')))
    contiguous.set_tooltip_text(_(
        "On: only the background connected to the canvas border is erased, so "
        "a background-coloured spot inside the subject (a white button on a "
        "white shirt) survives. Off: erase every matching pixel"))
    right.add(contiguous)

    s_guard = _scale_row(right, _("Protect"), 0, 100, 1,
                         config.get_property('protect'))
    s_guard.set_tooltip_text(_(
        "Pixels close to the foreground colour are kept no matter what. "
        "0 turns it off"))

    output = _combo_row(right, _("Output"), [
        (OUT_PIXELS, _("Erase the pixels")),
        (OUT_MASK, _("Layer mask (non-destructive)")),
        (OUT_SELECTION, _("Selection only (subject)")),
    ], config.get_property('output') or OUT_PIXELS)

    note = Gtk.Label.new("")
    note.set_xalign(0.0)
    note.set_line_wrap(True)
    note.set_size_request(320, -1)
    right.add(note)

    state = {"id": 0}

    def values():
        return {"tolerance": s_tol.get_value(),
                "softness": s_soft.get_value(),
                "protect": s_guard.get_value(),
                "contiguous": contiguous.get_active(),
                "sample": sample.get_active_id() or SAMPLE_AUTO,
                "output": output.get_active_id() or OUT_PIXELS}

    def render(*_a):
        state["id"] = 0
        mode = "checker"
        for key, btn in buttons.items():
            if btn.get_active():
                mode = key
                break
        v = values()
        t0 = time.time()
        try:
            fg = _colour_rgb8(Gimp.context_get_foreground())
            bg = fg if v["sample"] == SAMPLE_FG else None
            alpha, info = KM.key_alpha(
                prgba, pw, ph, bg=bg, tolerance=v["tolerance"],
                softness=v["softness"], contiguous=v["contiguous"],
                fg=fg if v["protect"] > 0 else None, protect=v["protect"])
            composed = RM.compose_preview(prgba, alpha, pw, ph, mode)
            pix = GdkPixbuf.Pixbuf.new_from_bytes(
                GLib.Bytes.new(composed), GdkPixbuf.Colorspace.RGB,
                True, 8, pw, ph, pw * 4)
            preview.set_from_pixbuf(pix)
            note.set_text(_("Preview %s · layer %s · background %s\n"
                            "%.1f%% erased · %.0f ms%s") % (
                _fmt_size(pw, ph), _fmt_size(lw, lh), _hex(info["background"]),
                100.0 * info["erased_ratio"], (time.time() - t0) * 1000.0,
                "" if info["numpy"] else _(" · no numpy, preview is coarse")))
        except Exception as exc:                        # noqa: BLE001
            note.set_text(_("Preview failed: %s") % exc)
        return False

    def schedule(*_a):
        if state["id"]:
            GLib.source_remove(state["id"])
        state["id"] = GLib.timeout_add(90, render)

    for widget in (s_tol, s_soft, s_guard):
        widget.connect("value-changed", schedule)
    contiguous.connect("toggled", schedule)
    sample.connect("changed", schedule)
    output.connect("changed", schedule)
    for btn in buttons.values():
        btn.connect("toggled", schedule)

    render()
    area.show_all()
    return dlg, {"render": render, "values": values, "note": note,
                 "preview": preview, "dialog": dlg, "state": state,
                 "scales": (s_tol, s_soft, s_guard), "buttons": buttons,
                 "contiguous": contiguous, "sample": sample,
                 "output": output}


def show_dialog(procedure, config, image, drawable):
    """弹窗。True = 应用（参数已写回 config）。"""
    try:
        dlg, ctx = build_dialog(config, image, drawable)
        from gi.repository import Gtk
    except Exception as exc:                            # noqa: BLE001
        Gimp.message(_("This build of GIMP has no GTK — running with the "
                       "current values. (%s)") % exc)
        return True

    ST.attach_dialog(dlg, PROC)      # 挂到 GIMP 主窗口，别藏在它后面
    resp = dlg.run()
    if ctx["state"]["id"]:
        GLib.source_remove(ctx["state"]["id"])
    if resp != Gtk.ResponseType.OK:
        dlg.destroy()
        return False

    v = ctx["values"]()
    config.set_property("tolerance", float(v["tolerance"]))
    config.set_property("softness", float(v["softness"]))
    config.set_property("protect", float(v["protect"]))
    config.set_property("contiguous", bool(v["contiguous"]))
    config.set_property("sample", v["sample"])
    config.set_property("output", v["output"])
    dlg.destroy()
    return True


# ---- 过程注册 --------------------------------------------------------------

def _add_arguments(procedure):
    procedure.add_double_argument(
        "tolerance", _("Tolerance"),
        _("How far a pixel may sit from the background colour and still be "
          "erased; roughly a per-channel difference"), 0.0, 100.0,
        DEFAULT_TOLERANCE, GObject.ParamFlags.READWRITE)
    procedure.add_double_argument(
        "softness", _("Soft edge"),
        _("Width of the colour ramp above the tolerance. Not a feather: the "
          "subject outline does not move"), 0.0, 100.0, DEFAULT_SOFTNESS,
        GObject.ParamFlags.READWRITE)
    procedure.add_double_argument(
        "protect", _("Protect foreground colour"),
        _("Keep pixels close to the foreground colour no matter what; 0 turns "
          "it off"), 0.0, 100.0, DEFAULT_PROTECT, GObject.ParamFlags.READWRITE)
    procedure.add_boolean_argument(
        "contiguous", _("Only erase what touches the border"),
        _("On: only the background connected to the canvas border is erased, "
          "so a background-coloured spot inside the subject survives"), True,
        GObject.ParamFlags.READWRITE)
    sample = Gimp.Choice.new()
    sample.add(SAMPLE_AUTO, 0, _("Auto (median of the borders)"),
               _("Read the background colour from a thin band along the four "
                 "borders, per channel median"))
    sample.add(SAMPLE_FG, 1, _("Foreground colour"),
               _("Use the current foreground colour as the background to erase"))
    procedure.add_choice_argument(
        "sample", _("Sample"), _("Where the background colour comes from"),
        sample, SAMPLE_AUTO, GObject.ParamFlags.READWRITE)
    out = Gimp.Choice.new()
    out.add(OUT_PIXELS, 0, _("Erase the pixels"),
            _("Clear the background to transparency on the current layer"))
    out.add(OUT_MASK, 1, _("Layer mask (non-destructive)"),
            _("Add a layer mask instead of touching pixels"))
    out.add(OUT_SELECTION, 2, _("Selection only"),
            _("Select the part that is kept (the subject). Invert the "
              "selection to get the background instead"))
    procedure.add_choice_argument(
        "output", _("Output"), _("What to do with the result"), out,
        OUT_PIXELS, GObject.ParamFlags.READWRITE)
    procedure.add_int_argument(
        "work-size", _("Working size"),
        _("Long edge the colour test runs at, then scaled back with C code. "
          "0 = auto: full resolution when numpy is installed, 1600 otherwise"),
        0, 8000, 0, GObject.ParamFlags.READWRITE)


class BgEraserPlugin(Gimp.PlugIn):

    def do_set_i18n(self, procname):
        return True, 'gegl-color-ops', None

    def do_query_procedures(self):
        return [PROC]

    def do_create_procedure(self, name):
        procedure = Gimp.ImageProcedure.new(
            self, name, Gimp.PDBProcType.PLUGIN, self.run, None)
        procedure.set_image_types("RGB*")
        procedure.set_sensitivity_mask(Gimp.ProcedureSensitivityMask.DRAWABLE |
                                       Gimp.ProcedureSensitivityMask.DRAWABLES)
        procedure.set_menu_label(_("Background Eraser"))
        procedure.set_documentation(
            _("Erase a plain background by colour: tolerance, soft colour "
              "ramp, border-connected only, protect foreground"),
            _("The algorithm of Photoshop's Background Eraser without the "
              "brush — GIMP 3 plug-ins cannot register tools. Runs once over "
              "the whole layer or the current selection, with a live preview."),
            name)
        procedure.set_attribution("SuperMrWang", "SuperMrWang", "2026")
        _add_arguments(procedure)
        procedure.add_menu_path("<Image>/SuperMrWang/Mask")
        return procedure

    def run(self, procedure, run_mode, image, drawables, config, data):
        if image is None or not drawables:
            return procedure.new_return_values(
                Gimp.PDBStatusType.CALLING_ERROR,
                GLib.Error(_("No image or no layer selected")))
        drawable = drawables[0]
        if drawable.is_group():
            return procedure.new_return_values(
                Gimp.PDBStatusType.CALLING_ERROR,
                GLib.Error(_("A layer group has no pixels — pick a raster "
                             "layer")))
        try:
            if run_mode == Gimp.RunMode.INTERACTIVE:
                if not show_dialog(procedure, config, image, drawable):
                    return procedure.new_return_values(
                        Gimp.PDBStatusType.CANCEL, None)
            image.undo_group_start()
            try:
                info = erase_background(
                    image, drawable,
                    tolerance=config.get_property('tolerance'),
                    softness=config.get_property('softness'),
                    contiguous=config.get_property('contiguous'),
                    protect=config.get_property('protect'),
                    sample=config.get_property('sample'),
                    output=config.get_property('output'),
                    work_size=config.get_property('work-size'),
                    on_tick=Gimp.progress_pulse)
            finally:
                image.undo_group_end()

            msg = _("Erased %.1f%% of %s (background %s) in %.1f s.") % (
                100.0 * info["erased_ratio"], _fmt_size(*info["work"]),
                _hex(info["background"]), info["seconds"])
            if info["baked_existing_mask"]:
                msg += " " + _("The old layer mask was applied to the alpha "
                               "first.")
            if not info["numpy"]:
                msg += " " + _("No numpy: run tools/install_gimp_numpy.py for "
                               "full-resolution speed.")
            Gimp.message(msg)
            return procedure.new_return_values(
                Gimp.PDBStatusType.SUCCESS, GLib.Error())
        except Exception as exc:                        # noqa: BLE001
            Gimp.message("bg-eraser: %s" % exc)
            return procedure.new_return_values(
                Gimp.PDBStatusType.EXECUTION_ERROR, GLib.Error(str(exc)))


if __name__ == '__main__':
    Gimp.main(BgEraserPlugin.__gtype__, _sys.argv)
