#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""===========================================================================
 SuperMrWang · 黑白 —— GIMP 3 Python 插件
 ---------------------------------------------------------------------------
 purpose   经典图像编辑器「黑白」（Black & White）调整图层：六个色相滑块
           （红 / 黄 / 绿 / 青 / 蓝 / 洋红）加权转灰，外加可选的着色。
           the classic editor's Black & White: six hue sliders weight the
           grey conversion, with an optional tint.

 menu      SuperMrWang → Color → 黑白（UI）
           图层右键 → SuperMrWang → Color → 黑白（UI）

 usage     选一个图层（或它的蒙版），点菜单项，在对话框里挑一个预设当起点，
           再拖滑块微调：

             预设      默认值 / 蓝色滤镜 / 较暗 / 绿色滤镜 / 高对比度蓝色滤镜 /
                       高对比度红色滤镜 / 红外线 / 较亮 / 最黑 / 最白 /
                       中灰密度 / 红色滤镜 / 黄色滤镜 / 自定
             六个滑块  −200…300，与 经典图像编辑器 的百分比同刻度
             色调      勾上才着色：颜色 + 强度（0 = 纯黑白，1 = 全量着色）

           图层上挂的是**非破坏滤镜**：图层面板的滤镜列表里双击就能改参数、
           眼睛图标可以随时关掉。蒙版 / 通道没有滤镜栈（GIMP 3 实测：往蒙版
           append 一条滤镜，API 不报错但渲染不受影响），所以直接写像素，
           靠撤销退回。

 note      算子是本项目自己的 lb:rgb-domain-grayscale：GIMP 3 没有等价的单步
           调整，自带的「去色」只有明度 / 亮度 / 平均值三条路，给不了六色
           滑块。着色算法按 bw-cal/ 的黑盒标定实现——不是「灰度 × 颜色」，
           而是编码域 SetLum 平移 + 撞到立方体边界后收缩，18 组色相 × 饱和度
           逐码吻合。

           预设数值的来路：只有「默认值」是 Adobe 公开的原始值
           （40/60/40/60/20/80）。其余 12 个 Adobe 从未公开滑杆数值，这里按
           通道混合器里**公开的**滤镜系数换算过来——单色权重 = 该通道的系数，
           复色权重 = 两个通道之和（红+黄 = 橙那一对），再用「最黑 / 最白 /
           中灰密度」三个模型边界补齐。所以预设是「同一滤镜意图的等价起点」，
           不保证与某个具体版本逐位相同；挑完预设再拖滑块才是日常用法。

           预览用 _shared/op_preview.py：第一次把图层缩一份下来，之后改参数
           只重跑一遍 buffer-source → 算子，440px 十几毫秒，滑块跟得住手。

 license   GPL-3.0-or-later，见工程根目录 LICENSE
 ==========================================================================="""

import os
import sys

import gi
gi.require_version('Gimp', '3.0')
gi.require_version('Gegl', '0.4')
from gi.repository import Gimp, GLib, GObject, Gegl    # noqa: E402

# 插件进程是独立的，不调用这一步的话创建 Gegl.Node 会直接段错误
# （在 python-eval 里跑同一段代码不会，所以很容易漏）。
Gegl.init()

# 共享模块在 plugin/_shared/ 下：仓库里是 ../_shared，安装后是 ./_shared
_HERE = os.path.dirname(os.path.abspath(__file__))
for _cand in (os.path.join(_HERE, '_shared'),
              os.path.normpath(os.path.join(_HERE, '..', '_shared'))):
    if os.path.isdir(_cand):
        sys.path.insert(0, _cand)
        break
from lb_i18n import _            # noqa: E402  自有 gettext 域 + 语言取自 GLib
import lb_style as ST            # noqa: E402
import np_variant as NPV         # noqa: E402  带预览 / 无预览两个入口的命名
import op_preview as OPV         # noqa: E402
import preview_geom as PG   # noqa: E402  预览按当前屏算尺寸
import live_canvas as LC    # noqa: E402  无预览版：主画布跟着滑块实时变

OP = 'lb:rgb-domain-grayscale'

PREVIEW_EDGE = PG.edge(440)   # 4K 屏约 914，1920 屏保持 440
DRAG_EDGE = min(460, max(300, int(PREVIEW_EDGE * 0.682)))   # 草稿同步放大，封顶保住跟手
DEBOUNCE = 45
FULL_DELAY = 260

# 六个滑块的顺序就是 经典图像编辑器 对话框里那一排
CHANNELS = [
    ('red', _("Reds")),
    ('yellow', _("Yellows")),
    ('green', _("Greens")),
    ('cyan', _("Cyans")),
    ('blue', _("Blues")),
    ('magenta', _("Magentas")),
]

DEFAULT_VALUES = (40, 60, 40, 60, 20, 80)

# 预设：(nick, 标签, 六个值)。数值来路见文件头 note：
#   · 默认值 = 经典图像编辑器 原始值
#   · 红 / 绿 / 蓝 / 黄滤镜 = 通道混合器公开的滤镜系数换算
#     （w_单色 = 该通道，w_复色 = 两个通道之和）
#   · 红外线 = 通道混合器「红外线」的 −70 / 200 / −30 走同一套换算
#   · 高对比度两支 = 主通道推得更狠、互补通道压到负值
#   · 较亮 / 较暗 = 六项整体 ±20
#   · 最黑 / 最白 / 中灰密度 = 模型的三个边界（全 −200 / 全 300 / 全 0）
PRESETS = [
    ('default', _("Default"), DEFAULT_VALUES),
    ('blue-filter', _("Blue Filter"), (0, 40, 60, 100, 100, 0)),
    ('darker', _("Darker"), (20, 40, 20, 40, 0, 60)),
    ('green-filter', _("Green Filter"), (0, 100, 100, 100, 0, 0)),
    ('hc-blue-filter', _("High Contrast Blue Filter"),
     (-50, 0, 40, 120, 150, -50)),
    ('hc-red-filter', _("High Contrast Red Filter"),
     (150, 100, -20, -50, -50, 50)),
    ('infrared', _("Infrared"), (-70, 130, 200, 170, -30, -100)),
    ('lighter', _("Lighter"), (60, 80, 60, 80, 40, 100)),
    ('max-black', _("Maximum Black"), (-200, -200, -200, -200, -200, -200)),
    ('max-white', _("Maximum White"), (300, 300, 300, 300, 300, 300)),
    ('neutral-density', _("Neutral Density"), (0, 0, 0, 0, 0, 0)),
    ('red-filter', _("Red Filter"), (100, 100, 0, 0, 0, 100)),
    ('yellow-filter', _("Yellow Filter"), (34, 100, 66, 66, 0, 34)),
    ('custom', _("Custom"), None),
]

PRESET_NICKS = [k for k, _lab, _v in PRESETS]


def preset_values(key):
    for k, _lab, vals in PRESETS:
        if k == key:
            return vals
    return None


def match_preset(vals):
    """六个数对得上哪个预设就返回 nick，对不上算「自定」。"""
    rounded = [int(round(float(v))) for v in vals]
    for k, _lab, v in PRESETS:
        if v and [int(round(x)) for x in v] == rounded:
            return k
    return 'custom'


# ---- 状态 -------------------------------------------------------------------

def default_state():
    st = dict((k, float(v)) for (k, _lab), v in zip(CHANNELS, DEFAULT_VALUES))
    st.update(tint=False, tint_color='#E0D4B2', tint_strength=1.0)
    return st


def state_from_args(config):
    st = default_state()
    for k, _lab in CHANNELS:
        try:
            st[k] = float(config.get_property(k))
        except Exception:
            pass
    try:
        st['tint'] = bool(config.get_property('tint-enabled'))
        st['tint_strength'] = float(config.get_property('tint-strength'))
        hexv = OPV.colour_hex(config.get_property('tint-color'))
        if hexv:
            st['tint_color'] = hexv
    except Exception:
        pass
    return st


def apply_preset(st, key):
    vals = preset_values(key)
    if vals is None:
        return False
    for (k, _lab), v in zip(CHANNELS, vals):
        st[k] = float(v)
    return True


# ---- 动作 / the action ------------------------------------------------------

def props_of(st):
    p = dict((k, float(st[k])) for k, _lab in CHANNELS)
    p['tint-enabled'] = bool(st['tint'])
    p['tint-strength'] = float(st['tint_strength'])
    try:
        p['tint-color'] = Gegl.Color.new(st['tint_color'])
    except Exception:
        pass
    return p


def apply_state(image, drawable, st):
    """图层挂非破坏滤镜；蒙版 / 通道直接写像素。"""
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
            filt = Gimp.DrawableFilter.new(drawable, OP, _("Black & White"))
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
    """建对话框但不 run()：无头回归直接调 ctx['refresh']() 验证预览变了。

    compact=True 走「无预览」那条路：左边整张预览卡不要，窗口只剩参数栏。
    滑块、预设、输出结果全是同一份代码。
    """
    gi.require_version('Gtk', '3.0')
    gi.require_version('Gdk', '3.0')
    from gi.repository import Gtk, Gdk, GdkPixbuf

    st = dict(st0)
    ST.install_css()

    dlg = Gtk.Dialog.new()
    dlg.set_title(NPV.title(_("Black & White"), compact))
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
    title.set_markup("<b>%s</b>" % GLib.markup_escape_text(_("Black & White")))
    head.add(title)
    hint = ST.label(_("six hue weights · optional tint"), dim=True)
    hint.set_valign(Gtk.Align.END)
    head.add(hint)
    outer.add(head)

    body = Gtk.Box.new(Gtk.Orientation.HORIZONTAL, 12)
    outer.add(body)

    # -- 左：预览 -------------------------------------------------------------
    # 无预览版整块不要：这张缩略图和主画布是同一份信息，去掉之后窗口只剩
    # 参数栏，滑块拖动也不用再逐帧算一遍算子。
    left = left_head = parea = note = None
    cmp = None
    if not compact:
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
        pw, ph = OPV.fit(drawable.get_width(), drawable.get_height(),
                         PREVIEW_EDGE)
        parea.set_size_request(pw, ph)
        # 卡片被右栏拉高时让画面居中，不然下面漏一块背景
        parea.set_valign(Gtk.Align.CENTER)
        left.add(parea)

        note = ST.label(_('Sliders run −200…300, the same scale as the classic '
                          'editor. Presets are starting points — drag from '
                          'there.'),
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

    # 预设
    prow = Gtk.Box.new(Gtk.Orientation.HORIZONTAL, 8)
    right.add(prow)
    plab = Gtk.Label.new(_("Preset"))
    plab.set_xalign(0.0)
    plab.set_size_request(44, -1)
    prow.add(plab)
    combo = Gtk.ComboBoxText.new()
    combo.set_hexpand(True)
    for k, _lab, _v in PRESETS:
        combo.append(k, _lab)
    prow.add(combo)

    # 六个滑块
    right.add(ST.sect(_("Colors")))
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

    def update_combo():
        sync['busy'] = True
        combo.set_active_id(match_preset([st[k] for k, _lab in CHANNELS]))
        sync['busy'] = False

    def set_val(key, val, src=None):
        val = max(-200.0, min(300.0, float(val)))
        st[key] = val
        sync['busy'] = True
        if src is not scales.get(key) and key in scales:
            scales[key].set_value(val)
        if src is not nums.get(key) and key in nums:
            nums[key].set_value(val)
        sync['busy'] = False
        update_combo()
        schedule()

    def on_scale(scale, key):
        if sync['busy']:
            return
        set_val(key, scale.get_value(), src=scale)
        full_later()

    def on_num(key):
        if sync['busy']:
            return
        set_val(key, nums[key].get_value(), src=nums[key])
        full_later()

    def slider_row(key, name):
        row = Gtk.Box.new(Gtk.Orientation.HORIZONTAL, 10)
        lab = Gtk.Label.new(name)
        lab.set_xalign(0.0)
        lab.set_size_request(52, -1)
        row.add(lab)

        scale = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL,
                                         -200, 300, 1)
        scale.set_draw_value(False)
        scale.set_hexpand(True)
        scale.set_size_request(180, -1)
        try:
            scale.add_mark(0, Gtk.PositionType.TOP, None)
        except Exception:
            pass
        scale.set_value(st[key])
        row.add(scale)

        field = ST.num(-200, 300, 1, st[key], 4)
        row.add(field)

        scales[key] = scale
        nums[key] = field
        scale.connect('value-changed', on_scale, key)
        field._on_change = (lambda k=key: on_num(k))
        return row

    rows = Gtk.Box.new(Gtk.Orientation.VERTICAL, 4)
    for key, name in CHANNELS:
        rows.add(slider_row(key, name))
    right.add(rows)

    # 色调
    right.add(ST.sect(_("Tint")))
    trow = Gtk.Box.new(Gtk.Orientation.HORIZONTAL, 8)
    right.add(trow)

    tcheck = Gtk.CheckButton.new_with_label(_("Tint"))
    tcheck.set_active(bool(st['tint']))
    trow.add(tcheck)

    cbtn = Gtk.ColorButton.new_with_rgba(OPV.rgba_of(st['tint_color']))
    cbtn.set_title(_("Tint Color"))
    trow.add(cbtn)

    def on_tint(_w):
        st['tint'] = tcheck.get_active()
        cbtn.set_sensitive(st['tint'])
        strength.set_sensitive(st['tint'])
        schedule()
        full_later()

    tcheck.connect('toggled', on_tint)

    def on_color(_b):
        st['tint_color'] = OPV.colour_hex(cbtn.get_rgba()) or st['tint_color']
        schedule()
        full_later()

    cbtn.connect('color-set', on_color)

    srow = Gtk.Box.new(Gtk.Orientation.HORIZONTAL, 10)
    right.add(srow)
    sl = Gtk.Label.new(_("Strength"))
    sl.set_xalign(0.0)
    sl.set_size_request(52, -1)
    srow.add(sl)
    strength = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 0, 100, 1)
    strength.set_draw_value(False)
    strength.set_hexpand(True)
    strength.set_value(st['tint_strength'] * 100.0)
    srow.add(strength)
    snum = ST.num(0, 100, 1, st['tint_strength'] * 100.0, 4)
    srow.add(snum)

    def on_strength(scale):
        if sync['busy']:
            return
        v = scale.get_value()
        st['tint_strength'] = max(0.0, min(1.0, v / 100.0))
        sync['busy'] = True
        snum.set_value(v)
        sync['busy'] = False
        schedule()
        full_later()

    strength.connect('value-changed', on_strength)
    snum._on_change = (lambda: on_strength(strength))

    # 底部：重置
    foot = Gtk.Box.new(Gtk.Orientation.HORIZONTAL, 8)
    right.add(foot)
    gap = Gtk.Box.new(Gtk.Orientation.HORIZONTAL, 0)
    gap.set_hexpand(True)
    foot.add(gap)
    reset = Gtk.Button.new_with_label(_("Reset"))
    ST.ghost(reset)
    foot.add(reset)

    def on_reset(*_a):
        for (k, _lab), v in zip(CHANNELS, DEFAULT_VALUES):
            st[k] = float(v)
        st['tint'] = False
        st['tint_strength'] = 1.0
        sync['busy'] = True
        for k, _lab in CHANNELS:
            scales[k].set_value(st[k])
            nums[k].set_value(st[k])
        strength.set_value(100)
        snum.set_value(100)
        tcheck.set_active(False)
        cbtn.set_sensitive(False)
        strength.set_sensitive(False)
        sync['busy'] = False
        update_combo()
        schedule()
        full_later()

    reset.connect('clicked', on_reset)

    def on_preset(_c):
        if sync['busy']:
            return
        key = combo.get_active_id()
        if not key or key == 'custom':
            return
        if apply_preset(st, key):
            sync['busy'] = True
            for k, _lab in CHANNELS:
                scales[k].set_value(st[k])
                nums[k].set_value(st[k])
            sync['busy'] = False
            schedule()
            full_later()

    combo.connect('changed', on_preset)

    # -- 预览刷新 -------------------------------------------------------------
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
                Gimp.message('black-white live: %s' % exc)
                ctx['live'] = None
        if pv is None:
            return False
        try:
            w, h, rgba = pv.render(props_of(st))
            ctx['pixbuf'] = OPV.pixbuf(rgba, w, h)
        except Exception as exc:
            Gimp.message('black-white preview: %s' % exc)
            return False
        parea.queue_draw()
        return False

    ctx['refresh'] = refresh
    if compact:
        # 只在无预览版开实时：带预览版已经有缩略图，主画布再算一遍纯属浪费
        ctx['live'] = LC.attach(image, drawable, OP, lambda: props_of(st))
    ctx['state'] = st
    ctx['scales'] = scales
    ctx['nums'] = nums
    ctx['combo'] = combo
    ctx['set_val'] = set_val

    cbtn.set_sensitive(bool(st['tint']))
    strength.set_sensitive(bool(st['tint']))
    update_combo()
    def on_monitor_edge(new_full):
        # 对话框被拖到另一块屏：重设画布尺寸并按新尺寸重出全尺寸预览
        if parea is None:
            return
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

class BlackWhitePlugin(Gimp.PlugIn):

    def do_set_i18n(self, procname):
        return True, 'gegl-color-ops', None

    def do_query_procedures(self):
        # 两个入口：带预览的照旧，另一个同参数但不跑缩略图
        return NPV.variants('lb-plugin-black-white')

    def do_create_procedure(self, name):
        procedure = Gimp.ImageProcedure.new(
            self, name, Gimp.PDBProcType.PLUGIN, self.run, None)
        procedure.set_image_types("RGB*, GRAY*")
        procedure.set_sensitivity_mask(Gimp.ProcedureSensitivityMask.DRAWABLE |
                                       Gimp.ProcedureSensitivityMask.DRAWABLES)
        procedure.set_attribution("SuperMrWang", "SuperMrWang", "2026")

        compact = NPV.is_nopreview(name)
        procedure.set_menu_label(
            NPV.label(_("Black & White (UI)..."), compact))
        procedure.add_menu_path("<Image>/SuperMrWang/Color/Look")
        procedure.add_menu_path("<Layers>/SuperMrWang/Color/Look")

        procedure.set_documentation(
            _("Six hue sliders (red, yellow, green, cyan, blue, magenta) weight "
              "the grey conversion, with optional tinting: the classic editor's "
              "Black & White. Attached as a non-destructive filter on layers; "
              "written into pixels on masks and channels."),
            _("Per-hue weighted desaturation with optional tint, attached as a "
              "non-destructive drawable filter."), name)

        preset = Gimp.Choice.new()
        for i, (nick, lab, _v) in enumerate(PRESETS):
            preset.add(nick, i, lab, lab)
        procedure.add_choice_argument(
            "preset", _("Preset"),
            _("A named starting point. 'Custom' keeps the six values below; "
              "the other entries override them with the preset's values."),
            preset, 'custom', GObject.ParamFlags.READWRITE)

        for key, lab in CHANNELS:
            procedure.add_double_argument(
                key, lab,
                _("Weight for this hue family, same −200…300 scale as the "
                  "classic editor (40 = 0.4)."),
                -200.0, 300.0, DEFAULT_VALUES[[k for k, _n in CHANNELS]
                                              .index(key)],
                GObject.ParamFlags.READWRITE)
        procedure.add_boolean_argument(
            "tint_enabled", _("Tint"),
            _("Colour the result with the tint colour."),
            False, GObject.ParamFlags.READWRITE)
        procedure.add_color_argument(
            "tint_color", _("Tint Color"),
            _("Colour used for tinting."),
            False, Gegl.Color.new("#E0D4B2"), GObject.ParamFlags.READWRITE)
        procedure.add_double_argument(
            "tint_strength", _("Tint Strength"),
            _("0 = pure black and white, 1 = full tint."),
            0.0, 1.0, 1.0, GObject.ParamFlags.READWRITE)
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

        # 脚本走 preset 时以预设为准：显式给了 preset 就按它算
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
            Gimp.message("black-white: %s" % exc)
            return procedure.new_return_values(
                Gimp.PDBStatusType.EXECUTION_ERROR, GLib.Error(str(exc)))


if __name__ == '__main__':
    Gimp.main(BlackWhitePlugin.__gtype__, sys.argv)
