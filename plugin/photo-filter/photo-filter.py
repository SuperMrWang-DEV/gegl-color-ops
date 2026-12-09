#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""===========================================================================
 SuperMrWang · 照片滤镜 —— GIMP 3 Python 插件
 ---------------------------------------------------------------------------
 purpose   经典图像编辑器「照片滤镜」（Photo Filter）：把一层滤镜色按密度叠到
           画面上，模拟镜头前插一片彩色滤镜。18 个预设 + 自定颜色。
           the classic editor's Photo Filter: warm / cool / colour filters with
           density and preserve-luminosity, 18 presets plus a custom colour.

 menu      SuperMrWang → Color → 照片滤镜（UI）
           图层右键 → SuperMrWang → Color → 照片滤镜（UI）

 usage     选一个图层，点菜单项：

             预设      加温滤镜 85 / 81、冷却滤镜 80 / 82、红橙黄绿青蓝紫洋红、
                       深褐 / 深红 / 深蓝 / 深祖母绿 / 深黄 / 水下 / 自定
             颜色      挑预设会填进颜色框；自己改颜色就落回「自定」
             密度      1–100%，默认 25%（PS 的默认值）
             保留明度  默认勾上，画面不会整体变暗（PS 默认也勾）

           图层上是非破坏滤镜；蒙版 / 通道直接写像素。

 note      算子是本项目自己的 lb:xyz-multiply（ops/xyz-multiply）：线性化
           sRGB → Bradford 转到 D50 XYZ → 逐通道乘 k = (1−d) + d·(滤镜/W50)
           → 转回编码值，需要时再做 SetLum。三步都在同一个标准白点上算，
           与 photo-filter-cal/ 里 PS 实测的 12 档灰阶 + 6 档彩色逐码对齐。

           预设色值：85 号加温与 80 号冷却是教程里公开且被反复引用的实测色
           （#EC8A00 / #006DFF）；其余按同名滤镜的常规色取值——PS 没有公开
           它们的 RGB，所以预设只是「同一滤镜意图的起点」，颜色框随时可改。

 license   GPL-3.0-or-later，见工程根目录 LICENSE
 ==========================================================================="""

import os
import sys

import gi
gi.require_version('Gimp', '3.0')
gi.require_version('Gegl', '0.4')
from gi.repository import Gimp, GLib, GObject, Gegl    # noqa: E402

Gegl.init()

_HERE = os.path.dirname(os.path.abspath(__file__))
for _cand in (os.path.join(_HERE, '_shared'),
              os.path.normpath(os.path.join(_HERE, '..', '_shared'))):
    if os.path.isdir(_cand):
        sys.path.insert(0, _cand)
        break
from lb_i18n import _            # noqa: E402
import lb_style as ST            # noqa: E402
import np_variant as NPV         # noqa: E402  带预览 / 无预览两个入口的命名
import op_preview as OPV         # noqa: E402
import preview_geom as PG   # noqa: E402  预览按当前屏算尺寸
import live_canvas as LC    # noqa: E402  无预览版：主画布跟着滑块实时变

OP = 'lb:xyz-multiply'

PREVIEW_EDGE = PG.edge(440)   # 4K 屏约 914，1920 屏保持 440
DRAG_EDGE = min(460, max(300, int(PREVIEW_EDGE * 0.682)))   # 草稿同步放大，封顶保住跟手
DEBOUNCE = 45
FULL_DELAY = 260

DENSITY_DEFAULT = 25          # PS 照片滤镜的默认密度就是 25%
PRESETS = [
    ('warm-85', _("Warming Filter (85)"), '#EC8A00'),
    ('warm-81', _("Warming Filter (81)"), '#EBB400'),
    ('cool-80', _("Cooling Filter (80)"), '#006DFF'),
    ('cool-82', _("Cooling Filter (82)"), '#00A8FF'),
    ('red', _("Red"), '#D40000'),
    ('orange', _("Orange"), '#F08000'),
    ('yellow', _("Yellow"), '#FFD400'),
    ('green', _("Green"), '#00A000'),
    ('cyan', _("Cyan"), '#00B0C0'),
    ('blue', _("Blue"), '#0040D0'),
    ('violet', _("Violet"), '#8000C0'),
    ('magenta', _("Magenta"), '#E000A0'),
    ('sepia', _("Sepia"), '#AC7A4F'),
    ('deep-red', _("Deep Red"), '#8B0000'),
    ('deep-blue', _("Deep Blue"), '#00008B'),
    ('deep-emerald', _("Deep Emerald"), '#007060'),
    ('deep-yellow', _("Deep Yellow"), '#8B7500'),
    ('underwater', _("Underwater"), '#0090C0'),
    ('custom', _("Custom"), None),
]

HEX_OF = dict((k, h) for k, _lab, h in PRESETS)


def default_state():
    return {'preset': 'warm-85', 'color': HEX_OF['warm-85'],
            'density': float(DENSITY_DEFAULT), 'preserve': True}


def state_from_args(config):
    st = default_state()
    try:
        hexv = OPV.colour_hex(config.get_property('color'))
        if hexv:
            st['color'] = hexv
        st['density'] = float(config.get_property('density'))
        st['preserve'] = bool(config.get_property('preserve-luminosity'))
        st['preset'] = config.get_property('preset') or 'custom'
    except Exception:
        pass
    return st


def match_preset(hexv):
    up = str(hexv or '').upper()
    for k, _lab, h in PRESETS:
        if h and h.upper() == up:
            return k
    return 'custom'


def props_of(st):
    dark = max(0.0, min(1.0, float(st['density']) / 100.0))
    return {'overlay-color': Gegl.Color.new(st['color']),
            'opacity': dark,
            'preserve-luminosity': bool(st['preserve'])}


def apply_state(image, drawable, st):
    if drawable is None:
        raise RuntimeError(_("Nothing to work on: no drawable."))
    if drawable.is_group():
        raise RuntimeError(
            _("A layer group has no pixels of its own; pick a raster layer or "
              "its mask."))

    props = props_of(st)
    is_layer = isinstance(drawable, Gimp.Layer)
    image.undo_group_start()
    try:
        if is_layer:
            filt = Gimp.DrawableFilter.new(drawable, OP, _("Photo Filter"))
            cfg = filt.get_config()
            for k, v in props.items():
                cfg.set_property(k, v)
            filt.update()
            drawable.append_filter(filt)
        else:
            filt = None
            OPV.bake(drawable, OP, props)
        try:
            image.set_selected_layers([drawable])
        except Exception:
            pass
    finally:
        image.undo_group_end()
    Gimp.displays_flush()
    return filt


# ---- 对话框 -----------------------------------------------------------------

def build_dialog(image, drawable, st0, compact=False):
    """compact=True = 无预览版：预览卡整块不要，参数与结果完全一致。"""
    gi.require_version('Gtk', '3.0')
    gi.require_version('Gdk', '3.0')
    from gi.repository import Gtk, Gdk, GdkPixbuf

    st = dict(st0)
    ST.install_css()

    dlg = Gtk.Dialog.new()
    dlg.set_title(NPV.title(_("Photo Filter"), compact))
    dlg.add_button(_("_Cancel"), Gtk.ResponseType.CANCEL)
    dlg.add_button(_("_Apply"), Gtk.ResponseType.OK)
    dlg.set_default_response(Gtk.ResponseType.OK)
    dlg.set_resizable(False)
    dlg.get_style_context().add_class('lb-dialog')
    ST._style_action_buttons(dlg)

    outer = Gtk.Box.new(Gtk.Orientation.VERTICAL, 12)
    outer.set_border_width(16)
    dlg.get_content_area().add(outer)

    head = Gtk.Box.new(Gtk.Orientation.HORIZONTAL, 10)
    title = Gtk.Label.new()
    title.set_markup("<b>%s</b>" % GLib.markup_escape_text(_("Photo Filter")))
    head.add(title)
    hint = ST.label(_("a colour filter in front of the lens"), dim=True)
    hint.set_valign(Gtk.Align.END)
    head.add(hint)
    outer.add(head)

    body = Gtk.Box.new(Gtk.Orientation.HORIZONTAL, 12)
    outer.add(body)

    left = left_head = parea = note = None
    # 无预览版整块不要：缩略图和主画布是同一份信息，去掉之后窗口只剩
    # 参数栏，拖滑块也不用再逐帧算一遍算子。
    if not compact:
        # -- 左：预览 -------------------------------------------------------------
        left = ST.card(8)
        left_head = Gtk.Box.new(Gtk.Orientation.HORIZONTAL, 8)
        left_head.add(ST.sect(_("Preview")))
        size_lbl = ST.label('%d × %d' % (drawable.get_width(),
                                         drawable.get_height()),
                            dim=True, xalign=1.0)
        size_lbl.set_hexpand(True)
        left_head.add(size_lbl)
        left.add(left_head)

        parea = Gtk.DrawingArea.new()
        pw, ph = OPV.fit(drawable.get_width(), drawable.get_height(), PREVIEW_EDGE)
        parea.set_size_request(pw, ph)
        parea.set_valign(Gtk.Align.CENTER)
        left.add(parea)

        note = ST.label(_('Density is how much of the filter colour is mixed in. '
                          'Preserve luminosity keeps the image from getting darker.'),
                        dim=True)
        note.set_line_wrap(True)
        note.set_max_width_chars(30)
        note.set_valign(Gtk.Align.END)
        left.add(note)
        body.add(left)

    ctx = {'pixbuf': None, 'pending': False, 'upgrade': False,
           'parea': parea, 'compact': bool(compact), 'live': None}
    pv = (OPV.OpPreview(image, drawable, OP, PREVIEW_EDGE)
          if (not compact and OPV.previewable(drawable)) else None)
    cmp = (OPV.SplitCompare(pv, lambda: ctx['pixbuf'],
                            labels=(_('原图'), _('效果')))
           if pv is not None else None)
    if cmp is not None:
        left_head.add(cmp.button())
        ctx['cmp'] = cmp

    def on_draw(w, cr):
        pb = ctx['pixbuf']
        if pb is None:
            cr.set_source_rgb(*ST.GRAPH_BG)
            cr.paint()
            return False
        if cmp is not None and cmp.active:
            # 分屏：左原图 / 右效果，拖动分割线看差异
            cmp.draw(cr, w, pb)
            return False
        # 按画布尺寸缩放着画，而不是重新造一张缩好的 pixbuf：
        # 布局过程中 draw 可能先在小尺寸上发生一次，重采样结果就被固化下来，
        # 后面再也没人重画（离屏截图里就是「图像只有一半大」）。
        # 拖动中出的是低分辨率草稿，这里放大正好是第一档「先糊后清」。
        aw, ah = w.get_allocated_width(), w.get_allocated_height()
        cr.save()
        cr.scale(aw / float(pb.get_width()), ah / float(pb.get_height()))
        Gdk.cairo_set_source_pixbuf(cr, pb, 0, 0)
        cr.paint()
        cr.restore()
        return False

    if parea is not None:
        parea.connect('draw', on_draw)
        if cmp is not None:
            cmp.connect(parea)
        # 尺寸一变就重画：布局期间可能先在小尺寸上画过一次，
        # 不补这一下，离屏截图 / 首帧会停在「图只有一半大」。
        parea.connect('size-allocate', lambda *_a: parea.queue_draw())

    # -- 右：控制 -------------------------------------------------------------
    right = ST.card(10)
    right.set_hexpand(True)
    body.add(right)

    prow = Gtk.Box.new(Gtk.Orientation.HORIZONTAL, 8)
    right.add(prow)
    plab = Gtk.Label.new(_("Filter"))
    plab.set_xalign(0.0)
    plab.set_size_request(56, -1)
    prow.add(plab)
    combo = Gtk.ComboBoxText.new()
    combo.set_hexpand(True)
    for k, lab, _h in PRESETS:
        combo.append(k, lab)
    prow.add(combo)

    crow = Gtk.Box.new(Gtk.Orientation.HORIZONTAL, 8)
    right.add(crow)
    clab = Gtk.Label.new(_("Color"))
    clab.set_xalign(0.0)
    clab.set_size_request(56, -1)
    crow.add(clab)
    cbtn = Gtk.ColorButton.new_with_rgba(OPV.rgba_of(st['color']))
    cbtn.set_title(_("Filter Color"))
    crow.add(cbtn)
    hex_lbl = ST.label(st['color'], dim=True)
    crow.add(hex_lbl)

    right.add(ST.sect(_("Density")))
    drow = Gtk.Box.new(Gtk.Orientation.HORIZONTAL, 10)
    right.add(drow)
    scale = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 0, 100, 1)
    scale.set_draw_value(False)
    scale.set_hexpand(True)
    scale.set_size_request(180, -1)
    drow.add(scale)
    field = ST.num(0, 100, 1, st['density'], 4)
    drow.add(field)
    drow.add(ST.label('%', dim=True))

    preserve = Gtk.CheckButton.new_with_label(_("Preserve luminosity"))
    preserve.set_active(bool(st['preserve']))
    right.add(preserve)

    foot = Gtk.Box.new(Gtk.Orientation.HORIZONTAL, 8)
    right.add(foot)
    gap = Gtk.Box.new(Gtk.Orientation.HORIZONTAL, 0)
    gap.set_hexpand(True)
    foot.add(gap)
    reset = Gtk.Button.new_with_label(_("Reset"))
    ST.ghost(reset)
    foot.add(reset)

    sync = {'busy': False}

    def schedule():
        if ctx['pending']:
            return
        ctx['pending'] = True
        GLib.timeout_add(DEBOUNCE, lambda: refresh(DRAG_EDGE))

    def full_later():
        if ctx['upgrade']:
            return False
        ctx['upgrade'] = True
        GLib.timeout_add(FULL_DELAY, lambda: refresh(PREVIEW_EDGE, full=True))
        return False

    def sync_color_widgets():
        sync['busy'] = True
        cbtn.set_rgba(OPV.rgba_of(st['color']))
        hex_lbl.set_text(st['color'].upper())
        sync['busy'] = False

    def set_density(v):
        st['density'] = max(0.0, min(100.0, float(v)))

    def on_scale(_s):
        if sync['busy']:
            return
        set_density(scale.get_value())
        sync['busy'] = True
        field.set_value(st['density'])
        sync['busy'] = False
        schedule()
        full_later()

    def on_num():
        if sync['busy']:
            return
        set_density(field.get_value())
        sync['busy'] = True
        scale.set_value(st['density'])
        sync['busy'] = False
        schedule()
        full_later()

    scale.connect('value-changed', on_scale)
    field._on_change = (lambda: on_num())

    def on_color(_b):
        if sync['busy']:
            return
        st['color'] = OPV.colour_hex(cbtn.get_rgba()) or st['color']
        st['preset'] = match_preset(st['color'])
        sync['busy'] = True
        combo.set_active_id(st['preset'])
        hex_lbl.set_text(st['color'].upper())
        sync['busy'] = False
        schedule()
        full_later()

    cbtn.connect('color-set', on_color)

    def on_preset(_c):
        if sync['busy']:
            return
        key = combo.get_active_id()
        if not key or key == 'custom':
            return
        hexv = HEX_OF.get(key)
        if hexv:
            st['color'] = hexv
            st['preset'] = key
            sync_color_widgets()
            schedule()
            full_later()

    combo.connect('changed', on_preset)

    def on_preserve(_w):
        st['preserve'] = preserve.get_active()
        schedule()
        full_later()

    preserve.connect('toggled', on_preserve)

    def on_reset(*_a):
        d = default_state()
        st.update(d)
        sync['busy'] = True
        scale.set_value(st['density'])
        field.set_value(st['density'])
        combo.set_active_id(st['preset'])
        preserve.set_active(st['preserve'])
        sync['busy'] = False
        sync_color_widgets()
        schedule()
        full_later()

    reset.connect('clicked', on_reset)

    def refresh(edge=DRAG_EDGE, full=False):
        ctx['pending'] = False
        if full:
            ctx['upgrade'] = False
        # 无预览版：缩略图没有了，但主画布要跟着走（副本层上同步参数）
        live = ctx['live']
        if live is not None and live.get('layer') is not None:
            try:
                LC.sync(live, props_of(st))
            except Exception as exc:
                Gimp.message('photo-filter live: %s' % exc)
                ctx['live'] = None
        if pv is None:
            return False
        try:
            w, h, rgba = pv.render(props_of(st))
            ctx['pixbuf'] = OPV.pixbuf(rgba, w, h)
        except Exception as exc:
            Gimp.message('photo-filter preview: %s' % exc)
            return False
        parea.queue_draw()
        return False

    ctx['refresh'] = refresh
    if compact:
        # 只在无预览版开实时：带预览版已有缩略图，再算一遍纯属浪费
        ctx['live'] = LC.attach(image, drawable, OP, lambda: props_of(st))
    ctx['state'] = st
    ctx['scale'] = scale
    ctx['num'] = field
    ctx['combo'] = combo
    ctx['color'] = cbtn
    ctx['preserve'] = preserve

    sync['busy'] = True
    scale.set_value(st['density'])
    field.set_value(st['density'])
    combo.set_active_id(st['preset'] if st['preset'] in HEX_OF
                        else match_preset(st['color']))
    sync['busy'] = False
    sync_color_widgets()
    def on_monitor_edge(new_full):
        if parea is None:
            return
        # 对话框被拖到另一块屏：重设画布尺寸并按新尺寸重出全尺寸预览
        pw, ph = OPV.fit(drawable.get_width(), drawable.get_height(), new_full)
        parea.set_size_request(pw, ph)
        if pv is not None:
            pv.edge = new_full
            pv.buffer = None   # 让 OpPreview 按新尺寸重建源缓冲
        GLib.idle_add(lambda: refresh(new_full, full=True))

    if parea is not None:
        PG.FollowMonitor(dlg, 440, on_monitor_edge)
        GLib.idle_add(lambda: refresh(PREVIEW_EDGE, full=True))
    return dlg, ctx


def show_dialog(procedure, image, drawable, st0, compact=False):
    dlg, ctx = build_dialog(image, drawable, st0, compact=compact)
    dlg.show_all()
    try:
        gi.require_version('GimpUi', '3.0')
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
    st = ctx['state']
    dlg.destroy()
    return ok, st


# ---- 过程注册 ---------------------------------------------------------------

class PhotoFilterPlugin(Gimp.PlugIn):

    def do_set_i18n(self, procname):
        return True, 'gegl-color-ops', None

    def do_query_procedures(self):
        # 两个入口：带预览的照旧，另一个同参数但不跑缩略图
        return NPV.variants('lb-plugin-photo-filter')

    def do_create_procedure(self, name):
        procedure = Gimp.ImageProcedure.new(
            self, name, Gimp.PDBProcType.PLUGIN, self.run, None)
        procedure.set_image_types("RGB*, GRAY*")
        procedure.set_sensitivity_mask(Gimp.ProcedureSensitivityMask.DRAWABLE |
                                       Gimp.ProcedureSensitivityMask.DRAWABLES)
        procedure.set_attribution("SuperMrWang", "SuperMrWang", "2026")

        compact = NPV.is_nopreview(name)
        procedure.set_menu_label(NPV.label(_("Photo Filter (UI)..."), compact))
        procedure.add_menu_path("<Image>/SuperMrWang/Color/Look")
        procedure.add_menu_path("<Layers>/SuperMrWang/Color/Look")

        procedure.set_documentation(
            _("Simulates a colour filter in front of the lens: a filter colour "
              "multiplied into the image, density as opacity, with optional "
              "preserve-luminosity. The classic editor's Photo Filter."),
            _("Filter colour + density + preserve luminosity, attached as a "
              "non-destructive drawable filter."), name)

        preset = Gimp.Choice.new()
        for i, (nick, lab, _h) in enumerate(PRESETS):
            preset.add(nick, i, lab, lab)
        procedure.add_choice_argument(
            "preset", _("Preset"),
            _("Named filter colour. 'Custom' uses the colour argument."),
            preset, 'warm-85', GObject.ParamFlags.READWRITE)

        procedure.add_color_argument(
            "color", _("Filter Color"),
            _("The colour of the filter."),
            False, Gegl.Color.new("#EC8A00"), GObject.ParamFlags.READWRITE)
        procedure.add_double_argument(
            "density", _("Density"),
            _("How much of the filter colour is mixed in, in percent."),
            0.0, 100.0, float(DENSITY_DEFAULT), GObject.ParamFlags.READWRITE)
        procedure.add_boolean_argument(
            "preserve_luminosity", _("Preserve Luminosity"),
            _("Keep the original luminance, so the image does not get darker."),
            True, GObject.ParamFlags.READWRITE)
        return procedure

    def run(self, procedure, run_mode, image, drawables, config, data):
        if image is None or not drawables:
            return procedure.new_return_values(
                Gimp.PDBStatusType.CALLING_ERROR,
                GLib.Error(_("Select a layer or one of its masks.")))

        st = state_from_args(config)
        if run_mode == Gimp.RunMode.INTERACTIVE:
            ok, st = show_dialog(procedure, image, drawables[0], st,
                                 compact=NPV.is_nopreview(
                                     procedure.get_name()))
            if not ok:
                return procedure.new_return_values(
                    Gimp.PDBStatusType.CANCEL, None)
        else:
            try:
                key = config.get_property('preset')
            except Exception:
                key = 'custom'
            if key and key != 'custom' and HEX_OF.get(key):
                st['color'] = HEX_OF[key]
                st['preset'] = key

        try:
            apply_state(image, drawables[0], st)
            return procedure.new_return_values(
                Gimp.PDBStatusType.SUCCESS, GLib.Error())
        except Exception as exc:
            Gimp.message("photo-filter: %s" % exc)
            return procedure.new_return_values(
                Gimp.PDBStatusType.EXECUTION_ERROR, GLib.Error(str(exc)))


if __name__ == '__main__':
    Gimp.main(PhotoFilterPlugin.__gtype__, sys.argv)
