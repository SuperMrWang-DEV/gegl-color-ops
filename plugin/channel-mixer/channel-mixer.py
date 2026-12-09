#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""===========================================================================
 SuperMrWang · 通道混合器 —— GIMP 3 Python 插件
 ---------------------------------------------------------------------------
 purpose   经典图像编辑器「通道混合器」（Channel Mixer）：每路输出通道由 R/G/B
           三源加权相加，另带一个常数偏移；勾上「单色」就变成一组系数转灰。
           the classic editor's Channel Mixer: each output channel is a weighted
           sum of R/G/B plus a constant, with a Monochrome switch.

 menu      SuperMrWang → Color → 通道混合器（UI）
           图层右键 → SuperMrWang → Color → 通道混合器（UI）

 usage     选一个图层，点菜单项。对话框里：

             预设      默认值 / 红外线 / 蓝色滤镜 / 绿色滤镜 / 橙色滤镜 /
                       红色滤镜 / 黄色滤镜 / 自定
             单色      勾上就把三路系数合成一组转灰（PS 的「单色」）
             输出通道  红 / 绿 / 蓝（单色时禁用）
             三个滑块  −200…200 %
             常数      −200…200 %
             总计      三个系数之和；> 100% 时标红（PS 同样在这里给警告）

           图层上挂的是非破坏滤镜；蒙版 / 通道直接写像素。

 note      算子是本项目自己的 lb:channel-mixer-plus（GEGL 官方 channel-mixer
           补了每通道常数、去掉了 preserve luminosity）。六个单色预设的数值
           取自 Adobe 官方帮助中心公开的那张表，不是估的：

             红外线           红 −70 / 绿 +200 / 蓝 −30
             蓝色滤镜          红 0 / 绿 0 / 蓝 100
             绿色滤镜          红 0 / 绿 100 / 蓝 0
             橙色滤镜          红 50 / 绿 50 / 蓝 0
             红色滤镜          红 100 / 绿 0 / 蓝 0
             黄色滤镜          红 34 / 绿 66 / 蓝 0

           所以这几个预设是**逐位对齐** PS 的；自己拖滑块之后会落回「自定」。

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

OP = 'lb:channel-mixer-plus'

PREVIEW_EDGE = PG.edge(440)   # 4K 屏约 914，1920 屏保持 440
DRAG_EDGE = min(460, max(300, int(PREVIEW_EDGE * 0.682)))   # 草稿同步放大，封顶保住跟手
DEBOUNCE = 45
FULL_DELAY = 260

OUTS = [('r', _("Red")), ('g', _("Green")), ('b', _("Blue"))]
SOURCES = [('r', _("Red"), _("Red source"), 0),
           ('g', _("Green"), _("Green source"), 1),
           ('b', _("Blue"), _("Blue source"), 2)]

# Adobe 官方帮助中心那张表（百分比）
MONO_DEFAULT = (33, 33, 34)

PRESETS = [
    ('default', _("Default"), None),
    ('infrared', _("Infrared"), (-70, 200, -30)),
    ('blue-filter', _("Blue Filter"), (0, 0, 100)),
    ('green-filter', _("Green Filter"), (0, 100, 0)),
    ('orange-filter', _("Orange Filter"), (50, 50, 0)),
    ('red-filter', _("Red Filter"), (100, 0, 0)),
    ('yellow-filter', _("Yellow Filter"), (34, 66, 0)),
    ('custom', _("Custom"), None),
]


# ---- 状态 -------------------------------------------------------------------

def default_state():
    return {
        'mono': False,
        'mono_vals': [float(v) for v in MONO_DEFAULT],
        'mono_off': 0.0,
        'mtx': {'r': [100.0, 0.0, 0.0],
                'g': [0.0, 100.0, 0.0],
                'b': [0.0, 0.0, 100.0]},
        'offs': {'r': 0.0, 'g': 0.0, 'b': 0.0},
    }


def state_from_args(config):
    st = default_state()
    try:
        st['mono'] = bool(config.get_property('monochrome'))
        for i, k in enumerate(('mono-r', 'mono-g', 'mono-b')):
            st['mono_vals'][i] = float(config.get_property(k)) * 100.0
        st['mono_off'] = float(config.get_property('mono-offset')) * 100.0
        for out, _lab in OUTS:
            for i, src in enumerate(('r', 'g', 'b')):
                prop = '%s%s-gain' % (out, src)
                st['mtx'][out][i] = float(config.get_property(prop)) * 100.0
            st['offs'][out] = float(config.get_property('%s-offset' % out)) * 100.0
    except Exception:
        pass
    return st


def apply_preset(st, key):
    """默认值 = 三路各归各位；其余六个 = 单色 + 那组系数。"""
    if key == 'custom':
        return False
    if key == 'default':
        d = default_state()
        st.update(d)
        return True
    vals = dict((k, v) for k, _lab, v in PRESETS).get(key)
    if not vals:
        return False
    st['mono'] = True
    st['mono_vals'] = [float(v) for v in vals]
    st['mono_off'] = 0.0
    return True


def match_preset(st):
    if not st['mono']:
        d = default_state()
        same = all(abs(st['mtx'][o][i] - d['mtx'][o][i]) < 0.5
                   for o, _l in OUTS for i in range(3))
        same = same and all(abs(st['offs'][o]) < 0.5 for o, _l in OUTS)
        return 'default' if same else 'custom'
    for k, _lab, vals in PRESETS:
        if not vals:
            continue
        if (abs(st['mono_off']) < 0.5
                and all(abs(a - float(b)) < 0.5
                        for a, b in zip(st['mono_vals'], vals))):
            return k
    return 'custom'


# ---- 动作 -------------------------------------------------------------------

def props_of(st):
    if st['mono']:
        return {
            'monochrome': True,
            'mono-r': st['mono_vals'][0] / 100.0,
            'mono-g': st['mono_vals'][1] / 100.0,
            'mono-b': st['mono_vals'][2] / 100.0,
            'mono-offset': st['mono_off'] / 100.0,
        }
    p = {'monochrome': False}
    for out, _lab in OUTS:
        for i, src in enumerate(('r', 'g', 'b')):
            p['%s%s-gain' % (out, src)] = st['mtx'][out][i] / 100.0
        p['%s-offset' % out] = st['offs'][out] / 100.0
    return p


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
            filt = Gimp.DrawableFilter.new(drawable, OP, _("Channel Mixer"))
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

    st = {'mono': st0['mono'],
          'mono_vals': list(st0['mono_vals']),
          'mono_off': st0['mono_off'],
          'mtx': dict((k, list(v)) for k, v in st0['mtx'].items()),
          'offs': dict(st0['offs'])}
    cur = {'out': 'r'}
    ST.install_css()

    dlg = Gtk.Dialog.new()
    dlg.set_title(NPV.title(_("Channel Mixer"), compact))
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
    title.set_markup("<b>%s</b>" % GLib.markup_escape_text(_("Channel Mixer")))
    head.add(title)
    hint = ST.label(_("each output channel is a weighted sum of R/G/B"), dim=True)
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

        note = ST.label(_('Keep the three coefficients near 100% in total — above '
                          'that the image gets brighter and highlights may clip.'),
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
    plab = Gtk.Label.new(_("Preset"))
    plab.set_xalign(0.0)
    plab.set_size_request(56, -1)
    prow.add(plab)
    combo = Gtk.ComboBoxText.new()
    combo.set_hexpand(True)
    for k, lab, _v in PRESETS:
        combo.append(k, lab)
    prow.add(combo)

    mono = Gtk.CheckButton.new_with_label(_("Monochrome"))
    mono.set_active(bool(st['mono']))
    right.add(mono)

    orow = Gtk.Box.new(Gtk.Orientation.HORIZONTAL, 8)
    right.add(orow)
    olab = Gtk.Label.new(_("Output"))
    olab.set_xalign(0.0)
    olab.set_size_request(56, -1)
    orow.add(olab)
    ocombo = Gtk.ComboBoxText.new()
    ocombo.set_hexpand(True)
    for k, lab in OUTS:
        ocombo.append(k, lab)
    ocombo.set_active_id('r')
    orow.add(ocombo)

    right.add(ST.sect(_("Source channels")))
    rows = Gtk.Box.new(Gtk.Orientation.VERTICAL, 4)
    right.add(rows)

    total_lbl = ST.label('', dim=True)
    right.add(total_lbl)

    scales, nums = {}, {}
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

    def vals():
        """当前在编辑的那一组三个数 + 常数。"""
        if st['mono']:
            return st['mono_vals'], 'mono_off'
        return st['mtx'][cur['out']], cur['out'] + 'offs'

    def get_off():
        if st['mono']:
            return st['mono_off']
        return st['offs'][cur['out']]

    def set_off(v):
        v = max(-200.0, min(200.0, float(v)))
        if st['mono']:
            st['mono_off'] = v
        else:
            st['offs'][cur['out']] = v

    def update_total():
        if st['mono']:
            tot = sum(st['mono_vals'])
        else:
            tot = sum(st['mtx'][cur['out']])
        warn = tot > 100.5
        total_lbl.set_markup(
            "<span size='small' alpha='62%%'>%s</span>"
            % GLib.markup_escape_text(_("Total %.0f%%") % tot))
        if warn:
            total_lbl.set_markup(
                "<span size='small' weight='bold' foreground='#D9534F'>"
                "%s</span>" % GLib.markup_escape_text(
                    _("Total %.0f%% — over 100%%, highlights may clip") % tot))

    def update_combo():
        sync['busy'] = True
        combo.set_active_id(match_preset(st))
        sync['busy'] = False

    def set_val(idx, val, src=None):
        val = max(-200.0, min(200.0, float(val)))
        vals()[0][idx] = val
        sync['busy'] = True
        if idx in scales:
            scales[idx].set_value(val)
        if idx in nums:
            nums[idx].set_value(val)
        sync['busy'] = False
        update_total()
        update_combo()
        schedule()

    def on_scale(scale, idx):
        if sync['busy']:
            return
        set_val(idx, scale.get_value(), src=scale)
        full_later()

    def on_num(idx):
        if sync['busy']:
            return
        set_val(idx, nums[idx].get_value(), src=nums[idx])
        full_later()

    def on_off_scale(scale):
        if sync['busy']:
            return
        v = scale.get_value()
        set_off(v)
        sync['busy'] = True
        off_num.set_value(v)
        sync['busy'] = False
        update_combo()
        schedule()
        full_later()

    def on_off_num():
        if sync['busy']:
            return
        v = off_num.get_value()
        set_off(v)
        sync['busy'] = True
        off_scale.set_value(v)
        sync['busy'] = False
        update_combo()
        schedule()
        full_later()

    for i, (_k, lab, row_lab, _idx) in enumerate(SOURCES):
        row = Gtk.Box.new(Gtk.Orientation.HORIZONTAL, 10)
        name = Gtk.Label.new(row_lab)
        name.set_xalign(0.0)
        name.set_size_request(76, -1)
        row.add(name)

        scale = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL,
                                         -200, 200, 1)
        scale.set_draw_value(False)
        scale.set_hexpand(True)
        scale.set_size_request(160, -1)
        try:
            scale.add_mark(0, Gtk.PositionType.TOP, None)
        except Exception:
            pass
        row.add(scale)

        field = ST.num(-200, 200, 1, 0, 4)
        row.add(field)

        scales[i] = scale
        nums[i] = field
        scale.connect('value-changed', on_scale, i)
        field._on_change = (lambda k=i: on_num(k))
        rows.add(row)

    # 常数
    orow2 = Gtk.Box.new(Gtk.Orientation.HORIZONTAL, 10)
    right.add(orow2)
    clay = Gtk.Label.new(_("Constant"))
    clay.set_xalign(0.0)
    clay.set_size_request(76, -1)
    orow2.add(clay)
    off_scale = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, -200, 200, 1)
    off_scale.set_draw_value(False)
    off_scale.set_hexpand(True)
    off_scale.set_size_request(160, -1)
    try:
        off_scale.add_mark(0, Gtk.PositionType.TOP, None)
    except Exception:
        pass
    orow2.add(off_scale)
    off_num = ST.num(-200, 200, 1, 0, 4)
    orow2.add(off_num)
    off_scale.connect('value-changed', on_off_scale)
    off_num._on_change = (lambda: on_off_num())

    # 底部：重置
    foot = Gtk.Box.new(Gtk.Orientation.HORIZONTAL, 8)
    right.add(foot)
    gap = Gtk.Box.new(Gtk.Orientation.HORIZONTAL, 0)
    gap.set_hexpand(True)
    foot.add(gap)
    reset = Gtk.Button.new_with_label(_("Reset"))
    ST.ghost(reset)
    foot.add(reset)

    def show_group():
        vals3 = vals()[0]
        sync['busy'] = True
        for i in range(3):
            scales[i].set_value(vals3[i])
            nums[i].set_value(vals3[i])
        off_scale.set_value(get_off())
        off_num.set_value(get_off())
        sync['busy'] = False
        update_total()

    def on_reset(*_a):
        d = default_state()
        st['mono'] = False
        st['mono_vals'] = list(d['mono_vals'])
        st['mono_off'] = 0.0
        st['mtx'] = d['mtx']
        st['offs'] = d['offs']
        mono.set_active(False)
        ocombo.set_active_id('r')
        cur['out'] = 'r'
        ocombo.set_sensitive(True)
        show_group()
        update_combo()
        schedule()
        full_later()

    reset.connect('clicked', on_reset)

    def on_mono(_w):
        st['mono'] = mono.get_active()
        ocombo.set_sensitive(not st['mono'])
        show_group()
        update_combo()
        schedule()
        full_later()

    mono.connect('toggled', on_mono)

    def on_out(_c):
        if sync['busy'] or st['mono']:
            return
        cur['out'] = ocombo.get_active_id() or 'r'
        show_group()

    ocombo.connect('changed', on_out)

    def on_preset(_c):
        if sync['busy']:
            return
        key = combo.get_active_id()
        if not key or key == 'custom':
            return
        apply_preset(st, key)
        mono.set_active(bool(st['mono']))
        ocombo.set_sensitive(not st['mono'])
        show_group()
        schedule()
        full_later()

    combo.connect('changed', on_preset)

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
                Gimp.message('channel-mixer live: %s' % exc)
                ctx['live'] = None
        if pv is None:
            return False
        try:
            w, h, rgba = pv.render(props_of(st))
            ctx['pixbuf'] = OPV.pixbuf(rgba, w, h)
        except Exception as exc:
            Gimp.message('channel-mixer preview: %s' % exc)
            return False
        parea.queue_draw()
        return False

    ctx['refresh'] = refresh
    if compact:
        # 只在无预览版开实时：带预览版已有缩略图，再算一遍纯属浪费
        ctx['live'] = LC.attach(image, drawable, OP, lambda: props_of(st))
    ctx['state'] = st
    ctx['scales'] = scales
    ctx['nums'] = nums
    ctx['combo'] = combo
    ctx['mono'] = mono
    ctx['show_group'] = show_group

    ocombo.set_sensitive(not st['mono'])
    show_group()
    update_combo()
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

class ChannelMixerPlugin(Gimp.PlugIn):

    def do_set_i18n(self, procname):
        return True, 'gegl-color-ops', None

    def do_query_procedures(self):
        # 两个入口：带预览的照旧，另一个同参数但不跑缩略图
        return NPV.variants('lb-plugin-channel-mixer')

    def do_create_procedure(self, name):
        procedure = Gimp.ImageProcedure.new(
            self, name, Gimp.PDBProcType.PLUGIN, self.run, None)
        procedure.set_image_types("RGB*, GRAY*")
        procedure.set_sensitivity_mask(Gimp.ProcedureSensitivityMask.DRAWABLE |
                                       Gimp.ProcedureSensitivityMask.DRAWABLES)
        procedure.set_attribution("SuperMrWang", "SuperMrWang", "2026")

        compact = NPV.is_nopreview(name)
        procedure.set_menu_label(NPV.label(_("Channel Mixer (UI)..."), compact))
        procedure.add_menu_path("<Image>/SuperMrWang/Color/Look")
        procedure.add_menu_path("<Layers>/SuperMrWang/Color/Look")

        procedure.set_documentation(
            _("Each output channel is a weighted sum of the R/G/B sources plus a "
              "constant. Monochrome folds the three outputs into one grey mix. "
              "Attached as a non-destructive filter on layers; written into "
              "pixels on masks and channels."),
            _("Per-output-channel mixing matrix with a constant offset and a "
              "monochrome mode."), name)

        preset = Gimp.Choice.new()
        for i, (nick, lab, _v) in enumerate(PRESETS):
            preset.add(nick, i, lab, lab)
        procedure.add_choice_argument(
            "preset", _("Preset"),
            _("Named starting point. 'Custom' keeps the values below."),
            preset, 'custom', GObject.ParamFlags.READWRITE)

        procedure.add_boolean_argument(
            "monochrome", _("Monochrome"),
            _("Produce a greyscale image from one set of coefficients."),
            False, GObject.ParamFlags.READWRITE)

        for key, lab in (('mono-r', _("Red")), ('mono-g', _("Green")),
                         ('mono-b', _("Blue"))):
            procedure.add_double_argument(
                key, lab, _("Monochrome contribution (1.0 = 100%)."),
                -2.0, 2.0, 0.33, GObject.ParamFlags.READWRITE)
        procedure.add_double_argument(
            "mono_offset", _("Monochrome Offset"),
            _("Constant added to the monochrome value."),
            -1.0, 1.0, 0.0, GObject.ParamFlags.READWRITE)

        for out, olab in OUTS:
            for src, slab, _row, _i in SOURCES:
                procedure.add_double_argument(
                    '%s%s_gain' % (out, src),
                    _("%(src)s in the %(out)s channel")
                    % dict(src=slab, out=olab),
                    _("Source contribution for this output channel "
                      "(1.0 = 100%)."),
                    -2.0, 2.0, 1.0 if out == src else 0.0,
                    GObject.ParamFlags.READWRITE)
            procedure.add_double_argument(
                '%s_offset' % out,
                _("%(out)s Offset") % dict(out=olab),
                _("Constant added to this output channel."),
                -1.0, 1.0, 0.0, GObject.ParamFlags.READWRITE)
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

        try:
            key = config.get_property('preset')
        except Exception:
            key = 'custom'
        if key and key != 'custom':
            apply_preset(st, key)

        try:
            apply_state(image, drawables[0], st)
            return procedure.new_return_values(
                Gimp.PDBStatusType.SUCCESS, GLib.Error())
        except Exception as exc:
            Gimp.message("channel-mixer: %s" % exc)
            return procedure.new_return_values(
                Gimp.PDBStatusType.EXECUTION_ERROR, GLib.Error(str(exc)))


if __name__ == '__main__':
    Gimp.main(ChannelMixerPlugin.__gtype__, sys.argv)
