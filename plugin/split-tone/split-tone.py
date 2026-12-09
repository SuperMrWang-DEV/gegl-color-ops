#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""===========================================================================
 SuperMrWang · 分离色调 / Split Toning
 ---------------------------------------------------------------------------
 菜单     SuperMrWang → Color → Grade → 分离色调…
 过程     lb-plugin-split-tone
 算子     lb:color-grading（只开放阴影 / 高光两个轮盘）

 Lightroom「分离色调」面板的核心：暗部染一个色、亮部染另一个色，中间
 平滑过渡。典型配方是暗部蓝青 + 高光暖橙 —— 电影感的来源。

   阴影色相/强度  只作用在暗部（Rec.709 亮度 < 分界 0.30）；
   高光色相/强度  只作用在亮部（亮度 > 分界 0.70）；
   平衡           两条分界一起平移，正 = 高光范围扩大；
   过渡           分界软硬度，越大越自然。

 算子按「同明度染色」：tint = HSV(轮盘色相, 1, 当前 V)，混入比例 t =
 Sat/100 × 带权重。所以染色不改明暗结构，黑仍是黑、白仍是白；互补色
 方向混合会自然去饱和（掺灰），不会绕色相 ring 翻转。

 三个必须记住的点：

 · 色相是 0…360 的角度、强度是 0…100 的百分比，平衡是 -100…100；
   这四项直接写进算子的 shadow-*/high-* 属性，预览与成品同一段代码。
 · 中间调与全局轮盘固定为 0（分离色调只要两个轮盘）。想三级调色请用
   Color → Grade 的「色彩分级」插件（若已装）或直接改算子属性。
 · 纯黑/纯白染不上色：同明度染色的 V=0/1 决定了它只能是黑/白，这是
   正确语义，不是 bug。

 license  GPL-3.0-or-later，见工程根目录 LICENSE
 ==========================================================================="""

import json
import os as _os
import sys as _sys

import gi
gi.require_version('Gimp', '3.0')
gi.require_version('GimpUi', '3.0')
gi.require_version('Gtk', '3.0')
from gi.repository import Gimp, GLib, GObject, Gtk                # noqa: E402

_here = _os.path.dirname(_os.path.abspath(__file__))
for _cand in (_os.path.join(_here, '_shared'),
              _os.path.normpath(_os.path.join(_here, '..', '_shared'))):
    if _os.path.isdir(_cand) and _cand not in _sys.path:
        _sys.path.append(_cand)

try:
    from lb_i18n import _                       # noqa: F811
except Exception:
    def _(s):
        return s

import mask_io as MI                           # noqa: E402
import np_variant as NPV        # noqa: E402  两个入口的命名
import preview_geom as PG                      # noqa: E402
import live_canvas as LC    # noqa: E402  无预览版：主画布跟着滑块实时变

PROC = 'lb-plugin-split-tone'
OP = 'lb:color-grading'

OUTPUT_FILTER = 'filter'
OUTPUT_REPLACE = 'replace'
OUTPUT_NEW = 'new'

PREVIEW_EDGE = PG.edge(560)
DEBOUNCE_MS = 80

# 只开放分离色调的四个旋钮 + 平衡/过渡；其余算子属性保持中性。
DEFAULTS = {
    'shadow-hue': 210.0,
    'shadow-sat': 0.0,
    'high-hue': 30.0,
    'high-sat': 0.0,
    'balance': 0.0,
    'blending': 50.0,
}

NEUTRAL = {
    'global-hue': 0.0, 'global-sat': 0.0, 'global-lum': 0.0,
    'mid-hue': 0.0, 'mid-sat': 0.0, 'mid-lum': 0.0,
    'shadow-lum': 0.0, 'high-lum': 0.0,
}


# ---- 滤镜 -------------------------------------------------------------------

def find_filter(drawable):
    try:
        for filt in drawable.get_filters():
            if filt.get_operation_name() == OP:
                return filt
    except Exception:
        pass
    return None


def load_settings(drawable):
    out = dict(DEFAULTS)
    filt = find_filter(drawable)
    if filt is None:
        return out
    try:
        cfg = filt.get_config()
        for key in DEFAULTS:
            out[key] = cfg.get_property(key)
    except Exception:
        pass
    return out


def apply_settings(drawable, settings, output=OUTPUT_FILTER):
    filt = find_filter(drawable)
    fresh = filt is None
    if fresh:
        filt = Gimp.DrawableFilter.new(drawable, OP, _("分离色调"))
    cfg = filt.get_config()
    for key, val in settings.items():
        if key in DEFAULTS:
            cfg.set_property(key, val)
    for key, val in NEUTRAL.items():
        cfg.set_property(key, val)
    filt.update()
    if fresh:
        drawable.append_filter(filt)
    if output == OUTPUT_REPLACE:
        drawable.merge_filter(filt)
        return None
    return filt


# ---- 预览 -------------------------------------------------------------------

def _fit(w, h, edge):
    if w >= h:
        return max(1, edge), max(1, int(round(h * edge / float(w))))
    return max(1, int(round(w * edge / float(h)))), max(1, edge)


def preview_rgba(image, drawable, settings, edge=PREVIEW_EDGE):
    src_w, src_h = drawable.get_width(), drawable.get_height()
    pw, ph = _fit(src_w, src_h, edge)
    tmp = None
    image.undo_disable()
    try:
        tmp = drawable.copy()
        image.insert_layer(tmp, None, 0)
        if (tmp.get_width(), tmp.get_height()) != (pw, ph):
            try:
                tmp.scale(pw, ph, False)
            except Exception:
                pass
        filt = Gimp.DrawableFilter.new(tmp, OP, "split tone preview")
        cfg = filt.get_config()
        for key, val in settings.items():
            if key in DEFAULTS:
                cfg.set_property(key, val)
        for key, val in NEUTRAL.items():
            cfg.set_property(key, val)
        filt.update()
        tmp.append_filter(filt)
        try:
            tmp.merge_filter(filt)
        except Exception:
            pass
        return MI.read_drawable_rgba(tmp, edge, exact=(pw, ph))
    finally:
        try:
            if tmp is not None:
                image.remove_layer(tmp)
        except Exception:
            pass
        image.undo_enable()


def _pixbuf(rgba, w, h):
    from gi.repository import GdkPixbuf
    return GdkPixbuf.Pixbuf.new_from_bytes(
        GLib.Bytes.new(bytes(rgba)), GdkPixbuf.Colorspace.RGB, True, 8,
        w, h, w * 4)


# ---- 对话框 -----------------------------------------------------------------

def _slider(grid, row, title, lo, hi, step, digits=0):
    label = Gtk.Label(label=title, xalign=0.0)
    label.set_size_request(124, -1)
    adj = Gtk.Adjustment(value=0.0, lower=lo, upper=hi,
                         step_increment=step, page_increment=step * 10)
    sc = Gtk.Scale(orientation=Gtk.Orientation.HORIZONTAL, adjustment=adj)
    sc.set_digits(digits)
    sc.set_hexpand(True)
    sc.set_value_pos(Gtk.PositionType.RIGHT)
    sc.set_size_request(290, -1)
    grid.attach(label, 0, row, 1, 1)
    grid.attach(sc, 1, row, 1, 1)
    return sc


def _grid(top=6):
    g = Gtk.Grid(row_spacing=6, column_spacing=10,
                 margin_start=12, margin_end=12,
                 margin_top=top, margin_bottom=6)
    g.set_column_homogeneous(False)
    return g


def _hint(grid, row, markup):
    lab = Gtk.Label(xalign=0.0)
    lab.set_line_wrap(True)
    lab.set_markup(markup)
    lab.get_style_context().add_class('dim-label')
    grid.attach(lab, 0, row, 2, 1)
    return lab


def build_dialog(procedure, config, image, drawable, compact=False):
    """搭界面但不 run()，便于无头环境截图验收。"""
    settings = load_settings(drawable)

    dlg = Gtk.Dialog(title=NPV.title(_("分离色调"), compact))
    dlg.set_default_size(950, -1)
    if compact:
        dlg.set_default_size(480, -1)   # 只剩参数栏，不必留预览的位置
    dlg.set_modal(True)
    dlg.set_keep_above(True)
    dlg.add_button(_("取消"), Gtk.ResponseType.CANCEL)
    okb = dlg.add_button(_("应用"), Gtk.ResponseType.OK)
    okb.get_style_context().add_class('suggested-action')

    outer = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=14)
    outer.set_border_width(10)
    dlg.get_content_area().add(outer)

    left = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
    left.set_size_request(440, -1)
    outer.pack_start(left, False, False, 0)

    f1 = Gtk.Frame(label=_("阴影 · 暗部染色"))
    g1 = _grid(8)
    sh_h = _slider(g1, 0, _("色相 °"), 0, 360, 1, digits=0)
    sh_s = _slider(g1, 1, _("强度 %"), 0, 100, 1, digits=0)
    _hint(g1, 2, _("经典配方：210° 蓝青。强度 0 = 不染；\n"
                   "纯黑染不上色（同明度染色，V=0 只能是黑）。"))
    f1.add(g1)
    left.pack_start(f1, False, False, 0)

    f2 = Gtk.Frame(label=_("高光 · 亮部染色"))
    g2 = _grid(8)
    hi_h = _slider(g2, 0, _("色相 °"), 0, 360, 1, digits=0)
    hi_s = _slider(g2, 1, _("强度 %"), 0, 100, 1, digits=0)
    _hint(g2, 2, _("经典配方：30° 暖橙。和阴影色互补时画面最电影；\n"
                   "同明度染色不改明暗结构，纯白仍是白。"))
    f2.add(g2)
    left.pack_start(f2, False, False, 0)

    f3 = Gtk.Frame(label=_("分界 · 过渡"))
    g3 = _grid(8)
    bal = _slider(g3, 0, _("平衡"), -100, 100, 1, digits=0)
    blen = _slider(g3, 1, _("过渡 %"), 0, 100, 1, digits=0)
    _hint(g3, 2, _("平衡为正 = 高光范围扩大（分界左移）；\n"
                   "过渡越大，两带之间越柔和，50 左右接近 Lightroom。"))
    f3.add(g3)
    left.pack_start(f3, False, False, 0)

    right = None

    # 无预览版整块不要：窗口只剩左边的参数栏和下面的输出方式，拖滑块
    # 不用逐帧重跑一遍算子——大图上这一项一次就是几十毫秒。
    parea = None
    if not compact:
        right = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        outer.pack_start(right, True, True, 0)

        parea = Gtk.DrawingArea()
        _pw, _ph = _fit(drawable.get_width(), drawable.get_height(), PREVIEW_EDGE)
        parea.set_size_request(_pw, _ph)
        dlg.set_default_size(min(PREVIEW_EDGE + 380, PG.workarea()[0] - 80), -1)
        parea.set_hexpand(True)
        parea.set_vexpand(True)
        right.pack_start(parea, True, True, 0)

    outrow = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
    outrow.pack_start(Gtk.Label(label=_("输出"), xalign=0.0), False, False, 0)
    combo_out = Gtk.ComboBoxText()
    combo_out.append(OUTPUT_FILTER, _("非破坏滤镜（可再改）"))
    combo_out.append(OUTPUT_REPLACE, _("覆盖当前图层"))
    combo_out.append(OUTPUT_NEW, _("复制到新图层"))
    combo_out.set_active_id(OUTPUT_FILTER)
    outrow.pack_start(combo_out, True, True, 0)
    reset = Gtk.Button(label=_("重置"))
    outrow.pack_start(reset, False, False, 0)
    if compact:
        # 没有预览栏了，输出方式贴着参数栏放，别留一块空的右边
        left.pack_start(outrow, False, False, 0)
    else:
        right.pack_start(outrow, False, False, 0)

    ctx = {'rgba': None, 'w': 0, 'h': 0, 'timer': 0,
           'parea': parea, 'compact': bool(compact), 'live': None}

    def values():
        return {
            'shadow-hue': float(sh_h.get_value()),
            'shadow-sat': float(sh_s.get_value()),
            'high-hue': float(hi_h.get_value()),
            'high-sat': float(hi_s.get_value()),
            'balance': float(bal.get_value()),
            'blending': float(blen.get_value()),
        }

    def push_values(src):
        sh_h.set_value(float(src.get('shadow-hue', 210.0)))
        sh_s.set_value(float(src.get('shadow-sat', 0.0)))
        hi_h.set_value(float(src.get('high-hue', 30.0)))
        hi_s.set_value(float(src.get('high-sat', 0.0)))
        bal.set_value(float(src.get('balance', 0.0)))
        blen.set_value(float(src.get('blending', 50.0)))

    def draw_preview(_area, cr):
        alloc = parea.get_allocation()
        cr.set_source_rgb(0.16, 0.16, 0.17)
        cr.paint()
        rgba, w, h = ctx['rgba'], ctx['w'], ctx['h']
        if not rgba or not w or not h:
            return False
        scale = min((alloc.width - 16) / float(w),
                    (alloc.height - 16) / float(h))
        scale = max(scale, 0.01)
        dw, dh = w * scale, h * scale
        x = (alloc.width - dw) * 0.5
        y = (alloc.height - dh) * 0.5
        from gi.repository import Gdk
        pb = _pixbuf(rgba, w, h)
        cr.save()
        cr.translate(x, y)
        cr.scale(scale, scale)
        Gdk.cairo_set_source_pixbuf(cr, pb, 0.0, 0.0)
        cr.paint()
        cr.restore()
        cr.set_source_rgba(1, 1, 1, 0.22)
        cr.set_line_width(1)
        cr.rectangle(x + 0.5, y + 0.5, dw - 1, dh - 1)
        cr.stroke()
        return False

    def refresh_preview():
        # 无预览版：缩略图没有了，但主画布要跟着走（副本层上同步参数）
        live = ctx['live']
        if live is not None and live.get('layer') is not None:
            try:
                LC.sync(live, values())
            except Exception as exc:
                Gimp.message('split-tone live: %s' % exc)
                ctx['live'] = None
        if parea is None:      # 无预览版：连像素都不读
            return
        try:
            w, h, rgba = preview_rgba(image, drawable, values(), edge=ctx['edge'])
            ctx.update({'rgba': rgba, 'w': w, 'h': h})
        except Exception as exc:
            import traceback
            traceback.print_exc()
            Gimp.message("split-tone preview: %s" % exc)
        parea.queue_draw()

    def do_refresh():
        ctx['timer'] = 0
        refresh_preview()
        return False

    def schedule(*_a):
        if ctx['timer']:
            GLib.source_remove(ctx['timer'])
        ctx['timer'] = GLib.timeout_add(DEBOUNCE_MS, do_refresh)

    def on_reset(_btn):
        push_values(DEFAULTS)
        schedule()

    for sc in (sh_h, sh_s, hi_h, hi_s, bal, blen):
        sc.connect('value-changed', schedule)
    reset.connect('clicked', on_reset)
    if parea is not None:
        parea.connect('draw', draw_preview)

    push_values(settings)
    ctx['values'] = values
    ctx['combo_out'] = combo_out

    def on_monitor_edge(new_full):
        if parea is None:
            return
        ctx['edge'] = new_full
        pw, ph = _fit(drawable.get_width(), drawable.get_height(), new_full)
        parea.set_size_request(pw, ph)
        wa = PG.monitor_workarea(dlg.get_window())
        dlg.set_default_size(min(new_full + 380, wa[0] - 80) if wa else -1, -1)
        GLib.idle_add(refresh_preview)

    ctx['edge'] = PREVIEW_EDGE
    if parea is not None:
        PG.FollowMonitor(dlg, 560, on_monitor_edge)
    ctx['refresh'] = refresh_preview
    if compact:
        # 只在无预览版开实时：带预览版已有缩略图，再算一遍纯属浪费
        ctx['live'] = LC.attach(image, drawable, OP, lambda: values())
    if parea is not None:
        refresh_preview()
    return dlg, ctx


def show_dialog(procedure, config, image, drawable, compact=False):
    dlg, ctx = build_dialog(procedure, config, image, drawable, compact=compact)
    dlg.show_all()
    try:
        from gi.repository import GimpUi
        GimpUi.init(procedure.get_name())
        GimpUi.window_set_transient(dlg)
    except Exception:
        pass
    try:
        ok = bool(dlg.run())
    finally:
        # 无论点应用、取消还是直接关窗，临时预览层都必须走掉
        LC.end(ctx.get('live'))
        ctx['live'] = None      # 关窗后残留的去抖不许再碰控件
    settings = ctx['values']()
    output = ctx['combo_out'].get_active_id() if 'combo_out' in ctx else None
    dlg.destroy()
    if not ok:
        return False, None, None
    return True, settings, output


# ---- 过程注册 ---------------------------------------------------------------

def _add_arguments(procedure):
    procedure.add_string_argument(
        "settings", _("Settings"),
        _("JSON object with split-tone properties: shadow-hue, shadow-sat, "
          "high-hue, high-sat, balance, blending. The dialog writes exactly "
          "this string, so a script can replay it verbatim."),
        "{}", GObject.ParamFlags.READWRITE)
    out = Gimp.Choice.new()
    out.add(OUTPUT_FILTER, 0, _("Live filter (re-editable)"),
            _("Attach as a live filter; re-running the dialog reads the values back"))
    out.add(OUTPUT_REPLACE, 1, _("Bake into this layer"),
            _("Write the result into the layer pixels"))
    out.add(OUTPUT_NEW, 2, _("Duplicate to a new layer"),
            _("Bake into a copy above the original, leaving it untouched"))
    procedure.add_choice_argument(
        "output", _("Output"), _("Where the result goes"),
        out, OUTPUT_FILTER, GObject.ParamFlags.READWRITE)


def _parse_settings(text):
    data = dict(DEFAULTS)
    try:
        raw = json.loads(text or '{}')
        if isinstance(raw, dict):
            for key, val in raw.items():
                if key in DEFAULTS:
                    data[key] = val
    except Exception:
        pass
    return data


class SplitTonePlugin(Gimp.PlugIn):

    def do_set_i18n(self, procname):
        return True, 'gegl-color-ops', None

    def do_query_procedures(self):
        # 两个入口：带预览的照旧，另一个同参数但不跑缩略图
        return NPV.variants(PROC)

    def do_create_procedure(self, name):
        procedure = Gimp.ImageProcedure.new(
            self, name, Gimp.PDBProcType.PLUGIN, self.run, None)
        procedure.set_image_types("RGB*, GRAY*")
        procedure.set_sensitivity_mask(Gimp.ProcedureSensitivityMask.DRAWABLE)
        compact = NPV.is_nopreview(name)
        procedure.set_menu_label(NPV.label(_("分离色调（UI）…"), compact))
        procedure.set_documentation(
            _("Split toning: tint shadows and highlights separately"),
            _("Tint the dark and light parts of a photo with two independent "
              "colour wheels; a balance slider shifts the split and a blending "
              "slider softens the transition. Both tints keep the original "
              "lightness structure."),
            name)
        procedure.set_attribution("SuperMrWang", "SuperMrWang", "2026")
        _add_arguments(procedure)
        procedure.add_menu_path("<Image>/SuperMrWang/Color/Grade")
        procedure.add_menu_path("<Layers>/SuperMrWang/Color/Grade")
        return procedure

    def run(self, procedure, run_mode, image, drawables, config, data):
        if image is None or not drawables:
            return procedure.new_return_values(
                Gimp.PDBStatusType.CALLING_ERROR,
                GLib.Error(_("没有图层 / no layer selected")))
        drawable = drawables[0]
        if not isinstance(drawable, Gimp.Layer):
            return procedure.new_return_values(
                Gimp.PDBStatusType.CALLING_ERROR,
                GLib.Error(_("请选一个像素图层（不是通道 / 路径）")))

        try:
            if run_mode == Gimp.RunMode.INTERACTIVE:
                ok, settings, output = show_dialog(
                    procedure, config, image, drawable,
                    compact=NPV.is_nopreview(procedure.get_name()))
                if not ok:
                    return procedure.new_return_values(
                        Gimp.PDBStatusType.CANCEL, None)
            else:
                settings = _parse_settings(config.get_property('settings'))
                output = config.get_property('output') or OUTPUT_FILTER

            if output == OUTPUT_NEW:
                target = drawable.copy()
                image.insert_layer(target, None, 0)
                apply_settings(target, settings, OUTPUT_REPLACE)
            else:
                apply_settings(drawable, settings, output)

            return procedure.new_return_values(
                Gimp.PDBStatusType.SUCCESS, GLib.Error())
        except Exception as exc:
            import traceback
            traceback.print_exc()
            Gimp.message("split-tone: %s" % exc)
            return procedure.new_return_values(
                Gimp.PDBStatusType.EXECUTION_ERROR, GLib.Error(str(exc)))


if __name__ == '__main__':
    Gimp.main(SplitTonePlugin.__gtype__, _sys.argv)
