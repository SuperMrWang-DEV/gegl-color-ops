#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""===========================================================================
 SuperMrWang · 色阶 —— GIMP 3 Python 插件（套壳对话框）
 ---------------------------------------------------------------------------
 purpose   给 lb:levels 算子做一份自己的对话框，版式照 PS 的 Levels 摆：
           最上面 Preset / Channel 两个下拉，Input Levels 三个框（黑 / 灰 /
           白）压在直方图上，Output Levels 两个框压在渐变条上。**没有滑块**
           ——改值靠拖直方图下面那三个三角、或者拖渐变条两端，和 PS 一样。

 menu      SuperMrWang → Color → Grade → 色阶（UI）…
           SuperMrWang → Color → Grade → 色阶（UI）… — 无预览

 usage     选一个图层（或它的蒙版），挑通道（合成 / 红 / 绿 / 蓝），然后：

             直方图下的黑三角    输入黑，这个值以下全变黑（色阶左端）
             直方图下的灰三角    输入灰，中间调 gamma，往左拖提亮
             直方图下的白三角    输入白，这个值以上全变白（色阶右端）
             渐变条左端三角      输出黑，黑场映射到哪（调到 255 就是负片）
             渐变条右端三角      输出白，白场映射到哪（默认 255）

           点直方图任意位置，最近的那个三角会跳过来——和 PS 一样。三个框也
           能直接输入数字。直方图上的三条竖线就是当前的黑场 / 灰点 / 白场；
           换通道时直方图、三个框、渐变条一起跟着换。「自动」按 0.5% / 99.5%
           百分点定黑场白场，和经典编辑器里那个 Auto 是同一个意思。

 note      合成通道和三个单通道是四组独立参数，同一次调整里按
           「先合成、后单通道」的顺序作用——与 PS 的 Levels 一致。图层上挂
           非破坏滤镜，蒙版 / 通道没有滤镜栈，直接写像素。

           无预览版：左边那张缩略图整块去掉，主画布靠临时副本实时跟随
           （live_canvas），直方图保留——它是编辑对象，不是预览。
           the no-preview entry drops the thumbnail but keeps the histogram:
           the canvas follows each drag through a temp copy above the layer.

 license   GPL-3.0-or-later，见工程根目录 LICENSE
 ==========================================================================="""

import math
import os
import sys

import gi
gi.require_version('Gimp', '3.0')
gi.require_version('Gegl', '0.4')
import cairo                                    # noqa: E402  直方图底部渐变
from gi.repository import Gimp, GLib, GObject, Gegl    # noqa: E402

Gegl.init()

# 共享模块在 plugin/_shared/ 下：仓库里是 ../_shared，安装后是 ./_shared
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
import preview_geom as PG        # noqa: E402
import live_canvas as LC         # noqa: E402  无预览版：主画布跟着滑块实时变
import mask_io as MI             # noqa: E402  直方图要读像素

OP = 'lb:levels'
PROC = 'lb-plugin-levels'

PREVIEW_EDGE = PG.edge(440)
DRAG_EDGE = min(460, max(300, int(PREVIEW_EDGE * 0.682)))
DEBOUNCE = 45
FULL_DELAY = 260

HIST_EDGE = 512        # 直方图最多读这么多像素的缩略
HIST_H = 152           # 直方图画布高（PS 的直方图也占大半个对话框）
OUT_H = 26             # 输出渐变条 + 下方两个三角

# 四组参数：合成通道在算子里的属性名前缀是空的
GROUPS = [
    ('comp', '', _("Composite")),
    ('red', 'red_', _("Red")),
    ('green', 'green_', _("Green")),
    ('blue', 'blue_', _("Blue")),
]
GROUP_LABEL = dict((k, lab) for k, _p, lab in GROUPS)
GROUP_PREFIX = dict((k, p) for k, p, _lab in GROUPS)

# 每个字段：(key, 标签, 下限, 上限, 步进, 小数位)
# 标签与算子属性用同一批 msgid，翻译不必再写一遍
FIELDS = [
    ('in_low', _("Input black"), 0.0, 255.0, 1, 0),
    ('in_gamma', _("Input grey"), 0.1, 4.0, 0.01, 2),
    ('in_high', _("Input white"), 0.0, 255.0, 1, 0),
    ('out_low', _("Output black"), 0.0, 255.0, 1, 0),
    ('out_high', _("Output white"), 0.0, 255.0, 1, 0),
]
FIELD_OF = dict((f[0], f) for f in FIELDS)

DEFAULTS = {'in_low': 0.0, 'in_gamma': 1.0, 'in_high': 255.0,
            'out_low': 0.0, 'out_high': 255.0}

# 预设：(nick, 标签, 五个值)。全部作用于**当前通道**；Default 例外，四组一起复位
PRESETS = [
    ('default', _("Default"), (0.0, 1.0, 255.0, 0.0, 255.0)),
    ('lighten', _("Lighten Midtones"), (0.0, 1.2, 255.0, 0.0, 255.0)),
    ('darken', _("Darken Midtones"), (0.0, 0.85, 255.0, 0.0, 255.0)),
    ('contrast', _("More Contrast"), (6.0, 1.0, 249.0, 0.0, 255.0)),
    ('strong', _("Strong Contrast"), (20.0, 1.0, 235.0, 0.0, 255.0)),
    ('film-black', _("Film Black"), (12.0, 1.0, 250.0, 0.0, 255.0)),
    ('fade', _("Faded Film"), (0.0, 1.0, 255.0, 28.0, 232.0)),
    ('invert', _("Invert Output"), (0.0, 1.0, 255.0, 255.0, 0.0)),
    ('custom', _("Custom"), None),
]
PRESET_NICKS = [k for k, _lab, _v in PRESETS]


def preset_values(key):
    for k, _lab, vals in PRESETS:
        if k == key:
            return vals
    return None


def match_preset(vals):
    """五个数对得上哪个预设就返回 nick，对不上算「自定」。"""
    r = [round(float(v), 2) for v in vals]
    for k, _lab, v in PRESETS:
        if v and [round(float(x), 2) for x in v] == r:
            return k
    return 'custom'


def group_values(st, group):
    return [st[group][f[0]] for f in FIELDS]


def apply_preset(st, key, group='comp'):
    vals = preset_values(key)
    if vals is None:
        return False
    targets = [g for g, _p, _l in GROUPS] if key == 'default' else [group]
    for g in targets:
        for (k, _lab, _lo, _hi, _step, _d), v in zip(FIELDS, vals):
            st[g][k] = float(v)
    return True


# ---- 状态 -------------------------------------------------------------------

def default_state():
    return dict((g, dict(DEFAULTS)) for g, _p, _l in GROUPS)


def state_from_args(config):
    st = default_state()
    for g, prefix, _lab in GROUPS:
        for k, _lab2, lo, hi, _step, _d in FIELDS:
            try:
                v = float(config.get_property(prefix + k))
                st[g][k] = max(lo, min(hi, v))
            except Exception:
                pass
    return st


def props_of(st):
    """四组 × 五个字段 = 20 个属性一次给全——缺一个，滤镜沿用默认值。"""
    p = {}
    for g, prefix, _lab in GROUPS:
        for k, _lab2, _lo, _hi, _step, _d in FIELDS:
            p[prefix + k] = float(st[g][k])
    return p


# ---- 直方图 -----------------------------------------------------------------

def hist_all(rgba):
    """RGBA 字节 → 四条 256 桶直方图（合成按 Rec.601 亮度）。"""
    n = 256
    comp, rs, gs, bs = [0] * n, [0] * n, [0] * n, [0] * n
    total = len(rgba) // 4
    stride = 1 if total <= 400000 else 2
    for i in range(0, total, stride):
        o = i * 4
        r = rgba[o]
        g = rgba[o + 1]
        b = rgba[o + 2]
        rs[r] += 1
        gs[g] += 1
        bs[b] += 1
        comp[(r * 299 + g * 587 + b * 114) // 1000] += 1
    return {'comp': comp, 'red': rs, 'green': gs, 'blue': bs}


def build_hist(image, drawable):
    """读一张缩略图算直方图。蒙版没有 copy()，就直接读它的 buffer。"""
    try:
        return hist_all(MI.read_drawable_rgba(drawable, HIST_EDGE)[2])
    except Exception:
        pass
    try:
        w, h = drawable.get_width(), drawable.get_height()
        raw = drawable.get_buffer().get(Gegl.Rectangle.new(0, 0, w, h), 1.0,
                                        "R'G'B'A u8", Gegl.AbyssPolicy.NONE)
        return hist_all(bytes(bytearray(raw)))
    except Exception as exc:
        Gimp.message("levels histogram: %s" % exc)
        return None


def auto_endpoints(bins, low_pct=0.005, high_pct=0.995):
    """按百分点给黑场白场：0.5% 与 99.5%，和经典编辑器的 Auto 同义。"""
    total = sum(bins)
    if total <= 0:
        return 0.0, 255.0
    lo_need = total * low_pct
    hi_need = total * high_pct
    acc = 0
    lo = 0
    for i, c in enumerate(bins):
        acc += c
        if acc >= lo_need:
            lo = i
            break
    acc = 0
    hi = 255
    for i, c in enumerate(bins):
        acc += c
        if acc >= hi_need:
            hi = i
            break
    if hi <= lo:
        return 0.0, 255.0
    return float(lo), float(hi)


# ---- 手柄换算 / handle geometry ---------------------------------------------

def mid_of(lo, hi, gamma):
    """灰点在手柄上的位置：mid = lo + (hi-lo)·0.5^gamma。

    gamma > 1 时 0.5^gamma < 0.5，灰点靠左——和 PS 一样，中间三角往左拖变亮。
    """
    if hi - lo < 1e-6:
        return lo
    return lo + (hi - lo) * (0.5 ** max(0.1, min(4.0, gamma)))


def gamma_from_mid(mid, lo, hi):
    """上面那个式子的反解：拖到哪儿就算出对应 gamma。"""
    if hi - lo < 1e-6:
        return 1.0
    r = max(0.02, min(0.98, (mid - lo) / (hi - lo)))
    return max(0.1, min(4.0, -math.log(r) / math.log(2.0)))


# ---- 动作 / the action ------------------------------------------------------

def apply_state(image, drawable, st):
    """图层挂非破坏滤镜；蒙版 / 通道直接写像素。"""
    if drawable is None:
        raise RuntimeError(_("Nothing to work on: no drawable."))
    if drawable.is_group():
        raise RuntimeError(
            _("A layer group has no pixels of its own; pick a raster layer or "
              "its mask."))

    props = props_of(st)
    image.undo_group_start()
    try:
        if isinstance(drawable, Gimp.Layer):
            # 复用已有滤镜：色阶叠两条会连着做两次映射，再改一次就等于
            # 把上一次的结果又压了一遍，和用户在对话框里看到的完全不是一回事
            filt = LC.find_filter(drawable, OP)
            fresh = filt is None
            if fresh:
                filt = Gimp.DrawableFilter.new(drawable, OP, _("Levels"))
            cfg = filt.get_config()
            for k, v in props.items():
                cfg.set_property(k, v)
            filt.update()
            if fresh:
                drawable.append_filter(filt)
        else:
            OPV.bake(drawable, OP, props)
        try:
            image.set_selected_layers([drawable])
        except Exception:
            pass
    finally:
        image.undo_group_end()
    Gimp.displays_flush()


# ---- 对话框 -----------------------------------------------------------------

def build_dialog(image, drawable, st0, compact=False):
    """建对话框但不 run()：无头回归直接调 ctx['refresh']() 验证预览变了。

    compact=True 走「无预览」那条路：左边整张预览卡不要，直方图留在右栏顶部。
    滑块、通道、预设、输出结果全是同一份代码。
    """
    gi.require_version('Gtk', '3.0')
    gi.require_version('Gdk', '3.0')
    from gi.repository import Gtk, Gdk, GdkPixbuf

    st = default_state()
    for g, _p, _l in GROUPS:
        st[g].update(dict(st0.get(g, DEFAULTS)))
    ST.install_css()

    dlg = Gtk.Dialog.new()
    dlg.set_title(NPV.title(_("Levels"), compact))
    dlg.add_button(_("_Cancel"), Gtk.ResponseType.CANCEL)
    dlg.add_button(_("_Apply"), Gtk.ResponseType.OK)
    dlg.set_default_response(Gtk.ResponseType.OK)
    dlg.set_resizable(False)
    dlg.get_style_context().add_class('lb-dialog')
    ST._style_action_buttons(dlg)

    outer = Gtk.Box.new(Gtk.Orientation.VERTICAL, 12)
    outer.set_border_width(16)
    dlg.get_content_area().add(outer)

    # PS 的 Levels 没有额外标题行：窗口标题已经写着 Levels，进来第一眼
    # 就是 Preset / Channel 两个下拉
    body = Gtk.Box.new(Gtk.Orientation.HORIZONTAL, 12)
    outer.add(body)

    # -- 左：预览 -------------------------------------------------------------
    left = left_head = parea = note = None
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
        parea.set_valign(Gtk.Align.CENTER)
        left.add(parea)

        note = ST.label(_('The histogram shows the current channel. Auto sets '
                          'the black and white points at the 0.5% and 99.5% '
                          'marks.'),
                        dim=True)
        note.set_line_wrap(True)
        note.set_max_width_chars(30)
        note.set_valign(Gtk.Align.END)
        left.add(note)
        body.add(left)

    ctx = {'pixbuf': None, 'pending': False, 'upgrade': False,
           'parea': parea, 'compact': bool(compact), 'live': None,
           'group': 'comp', 'hist': None}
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
            cmp.draw(cr, w, pb)
            return False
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
        parea.connect('size-allocate', lambda *_a: parea.queue_draw())

    # -- 右：控制（PS 版式）---------------------------------------------------
    # PS 的 Levels 没有滑块：数值框直接压在直方图 / 渐变条上，改值靠拖下面
    # 那三个三角。这里照抄这个关系，控件顺序就是眼睛看到的顺序。
    right = ST.card(10)
    right.set_hexpand(True)
    body.add(right)

    nums = {}
    # 拖动手柄的状态：in / out 各记一个正在拖的键，hot 是鼠标悬停的那个
    drag = {'in': None, 'out': None, 'hot': None}

    def lab_row(text):
        """一行「标签 + 若干控件」，标签列宽固定，几行的框才对得齐。"""
        b = Gtk.Box.new(Gtk.Orientation.HORIZONTAL, 6)
        lab = Gtk.Label.new(text)
        lab.set_xalign(0.0)
        lab.set_size_request(84, -1)
        b.add(lab)
        return b

    # 1) Preset（PS 把它放在最上面）
    prow = lab_row(_("Preset"))
    combo_preset = Gtk.ComboBoxText.new()
    combo_preset.set_hexpand(True)
    for k, lab, _v in PRESETS:
        combo_preset.append(k, lab)
    combo_preset.set_active_id('default')
    prow.add(combo_preset)
    right.add(prow)

    # 2) Channel
    crow = lab_row(_("Channel"))
    combo_ch = Gtk.ComboBoxText.new()
    combo_ch.set_hexpand(True)
    for g, _p, lab in GROUPS:
        combo_ch.append(g, lab)
    combo_ch.set_active_id('comp')
    crow.add(combo_ch)
    right.add(crow)

    # 3) Input Levels：黑 / 灰 / 白三个框，等宽并排压在直方图上
    irow = lab_row(_("Input Levels"))
    for key, _name, lo, hi, step, digits in FIELDS[:3]:
        f = ST.num(lo, hi, step, st[ctx['group']][key], 5 if digits else 6)
        f.set_hexpand(True)
        irow.add(f)
        nums[key] = f
    right.add(irow)

    harea = Gtk.DrawingArea.new()
    harea.set_size_request(360, HIST_H)
    harea.set_hexpand(True)
    harea.add_events(Gdk.EventMask.BUTTON_PRESS_MASK |
                     Gdk.EventMask.BUTTON_RELEASE_MASK |
                     Gdk.EventMask.POINTER_MOTION_MASK)
    right.add(harea)

    # -- 直方图绘制 -----------------------------------------------------------
    TINT = {'comp': (0.78, 0.78, 0.80),
            'red': (0.85, 0.42, 0.42),
            'green': (0.42, 0.76, 0.46),
            'blue': (0.45, 0.56, 0.88)}

    def draw_hist(w, cr):
        aw, ah = w.get_allocated_width(), w.get_allocated_height()
        cr.set_source_rgb(0.12, 0.12, 0.13)
        cr.rectangle(0, 0, aw, ah)
        cr.fill()

        g = ctx['group']
        hist = ctx['hist']
        if hist:
            bins = hist.get(g) or []
            peak = max(bins) if bins else 0
            if peak > 0:
                r, gg, b = TINT.get(g, TINT['comp'])
                cr.set_source_rgba(r, gg, b, 0.85)
                bw = aw / 256.0
                base = ah - 1
                for i, c in enumerate(bins):
                    # 开方压一下：直方图的长尾会把主体挤成一条线
                    h = (float(c) / peak) ** 0.5 * (ah - 16)
                    if h < 0.6:
                        continue
                    cr.rectangle(i * bw, base - h, max(bw, 1.0), h)
                cr.fill()

        cur = st[ctx['group']]
        lo, hi = cur['in_low'], cur['in_high']
        if lo > hi:
            lo, hi = hi, lo
        mid = mid_of(lo, hi, cur['in_gamma'])

        def x_of(v):
            return max(0.0, min(1.0, v / 255.0)) * aw

        # 黑场 / 白场各一条实线，灰点一条虚线——PS 里也是这么区分
        for x, col, dash in ((x_of(lo), (0.95, 0.95, 0.95), False),
                             (x_of(mid), (0.70, 0.70, 0.72), True),
                             (x_of(hi), (0.95, 0.95, 0.95), False)):
            cr.set_source_rgba(*col, 0.9 if not dash else 0.7)
            cr.set_line_width(1.0)
            if dash:
                cr.set_dash([3, 3])
            cr.move_to(x + 0.5, 0)
            cr.line_to(x + 0.5, ah)
            cr.stroke()
            cr.set_dash([])

        # 三个手柄：黑场 / 灰点 / 白场。竖线在两端时几乎看不见，这三个
        # 小三角才是「点在哪儿」的读数——和 PS 同一个位置，而且真的能拖
        def handle(x, fill, edge, hot=False):
            hh, hw = (12 if hot else 10), 6
            # 端点（0 / 255）不许半截出框：居中会掉一半，就往里收半个柄宽
            x = max(hw, min(aw - hw, x))
            cr.move_to(x - hw, ah)
            cr.line_to(x + hw, ah)
            cr.line_to(x, ah - hh)
            cr.close_path()
            cr.set_source_rgb(*fill)
            cr.fill_preserve()
            cr.set_source_rgba(*edge, 1.0 if hot else 0.9)
            cr.set_line_width(1.0)
            cr.stroke()

        hot = drag['hot']
        handle(x_of(lo), (0.06, 0.06, 0.07), (0.95, 0.95, 0.95),
               hot == 'in_low')
        handle(x_of(mid), (0.55, 0.55, 0.57), (0.20, 0.20, 0.22),
               hot == 'in_gamma')
        handle(x_of(hi), (0.96, 0.96, 0.96), (0.10, 0.10, 0.12),
               hot == 'in_high')

        cr.set_source_rgba(1, 1, 1, 0.16)
        cr.set_line_width(1)
        cr.rectangle(0.5, 0.5, aw - 1, ah - 1)
        cr.stroke()
        return False

    harea.connect('draw', draw_hist)
    harea.connect('size-allocate', lambda *_a: harea.queue_draw())

    # -- 五根滑块 -------------------------------------------------------------
    sync = {'busy': False}

    def update_combo():
        sync['busy'] = True
        combo_preset.set_active_id(match_preset(group_values(st, ctx['group'])))
        sync['busy'] = False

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

    def set_val(key, val, src=None):
        _k, _lab, lo, hi, _step, _d = FIELD_OF[key]
        val = max(lo, min(hi, float(val)))
        st[ctx['group']][key] = val
        sync['busy'] = True
        if src is not nums.get(key) and key in nums:
            nums[key].set_value(val)
        sync['busy'] = False
        update_combo()
        schedule()
        harea.queue_draw()
        oarea.queue_draw()

    def on_num(key):
        if sync['busy']:
            return
        set_val(key, nums[key].get_value(), src=nums[key])
        full_later()

    # -- Output Levels：两个框压在渐变条上 ------------------------------------
    orow = lab_row(_("Output Levels"))
    for key, _name, lo, hi, step, _digits in (FIELDS[3], FIELDS[4]):
        f = ST.num(lo, hi, step, st[ctx['group']][key], 4)
        nums[key] = f
        if key == 'out_low':
            orow.add(f)
            spacer = Gtk.Box.new(Gtk.Orientation.HORIZONTAL, 0)
            spacer.set_hexpand(True)
            orow.add(spacer)
        else:
            orow.add(f)
    right.add(orow)

    for key in nums:
        nums[key]._on_change = (lambda k=key: on_num(k))

    oarea = Gtk.DrawingArea.new()
    oarea.set_size_request(360, OUT_H)
    oarea.set_hexpand(True)
    oarea.add_events(Gdk.EventMask.BUTTON_PRESS_MASK |
                     Gdk.EventMask.BUTTON_RELEASE_MASK |
                     Gdk.EventMask.POINTER_MOTION_MASK)
    right.add(oarea)

    # -- 输出渐变条：固定黑→白，两端三角表示 out_low / out_high --------------
    def draw_out(w, cr):
        aw, ah = w.get_allocated_width(), w.get_allocated_height()
        bar_h = max(6, ah - 12)
        cr.set_source_rgb(0.12, 0.12, 0.13)
        cr.rectangle(0, 0, aw, ah)
        cr.fill()

        grad = cairo.LinearGradient(0, 0, aw, 0)
        grad.add_color_stop_rgb(0.0, 0.0, 0.0, 0.0)
        grad.add_color_stop_rgb(1.0, 1.0, 1.0, 1.0)
        cr.set_source(grad)
        cr.rectangle(0, 0, aw, bar_h)
        cr.fill()

        cur = st[ctx['group']]
        hot = drag['hot']

        def tri(v, fill, edge, is_hot):
            x = max(0.0, min(1.0, v / 255.0)) * aw
            hh, hw = (11 if is_hot else 9), 6
            x = max(hw, min(aw - hw, x))
            cr.move_to(x - hw, bar_h + hh)
            cr.line_to(x + hw, bar_h + hh)
            cr.line_to(x, bar_h)
            cr.close_path()
            cr.set_source_rgb(*fill)
            cr.fill_preserve()
            cr.set_source_rgba(*edge, 1.0 if is_hot else 0.9)
            cr.set_line_width(1.0)
            cr.stroke()

        tri(cur['out_low'], (0.06, 0.06, 0.07), (0.95, 0.95, 0.95),
            hot == 'out_low')
        tri(cur['out_high'], (0.96, 0.96, 0.96), (0.10, 0.10, 0.12),
            hot == 'out_high')

        cr.set_source_rgba(1, 1, 1, 0.16)
        cr.set_line_width(1)
        cr.rectangle(0.5, 0.5, aw - 1, bar_h - 1)
        cr.stroke()
        return False

    # -- 手柄拖动：点哪儿最近就抓哪个，和 PS 一样 -----------------------------
    def x_of(v, w):
        aw = max(1, w.get_allocated_width())
        return max(0.0, min(1.0, v / 255.0)) * aw

    def value_of(w, x):
        aw = max(1, w.get_allocated_width())
        return max(0.0, min(255.0, x / float(aw) * 255.0))

    def in_handles():
        cur = st[ctx['group']]
        lo, hi = cur['in_low'], cur['in_high']
        if lo > hi:
            lo, hi = hi, lo
        return (('in_low', lo),
                ('in_gamma', mid_of(lo, hi, cur['in_gamma'])),
                ('in_high', hi))

    def nearest(handles, w, x):
        best, bd = None, 1e9
        for k, v in handles:
            d = abs(x_of(v, w) - x)
            if d < bd:
                best, bd = k, d
        return best, bd

    def apply_in(w, key, x):
        v = value_of(w, x)
        cur = st[ctx['group']]
        if key == 'in_low':
            # 黑场不许越过白场：PS 里两个三角会互相顶住
            set_val('in_low', min(v, cur['in_high'] - 1.0))
        elif key == 'in_high':
            set_val('in_high', max(v, cur['in_low'] + 1.0))
        else:
            set_val('in_gamma',
                    gamma_from_mid(v, cur['in_low'], cur['in_high']))

    def set_hot(key):
        if key != drag['hot']:
            drag['hot'] = key
            harea.queue_draw()
            oarea.queue_draw()

    def on_hist_press(w, ev):
        if ev.button != 1:
            return False
        key, _d = nearest(in_handles(), w, ev.x)
        drag['in'] = key
        apply_in(w, key, ev.x)
        return True

    def on_hist_motion(w, ev):
        if drag['in'] is not None:
            apply_in(w, drag['in'], ev.x)
            return True
        key, d = nearest(in_handles(), w, ev.x)
        set_hot(key if d <= 10 else None)
        return False

    def on_hist_release(_w, _ev):
        if drag['in'] is not None:
            drag['in'] = None
            full_later()
            return True
        return False

    def out_handles():
        cur = st[ctx['group']]
        return (('out_low', cur['out_low']), ('out_high', cur['out_high']))

    def on_out_press(w, ev):
        if ev.button != 1:
            return False
        key, _d = nearest(out_handles(), w, ev.x)
        drag['out'] = key
        set_val(key, value_of(w, ev.x))
        return True

    def on_out_motion(w, ev):
        if drag['out'] is not None:
            set_val(drag['out'], value_of(w, ev.x))
            return True
        key, d = nearest(out_handles(), w, ev.x)
        set_hot(key if d <= 10 else None)
        return False

    def on_out_release(_w, _ev):
        if drag['out'] is not None:
            drag['out'] = None
            full_later()
            return True
        return False

    harea.connect('button-press-event', on_hist_press)
    harea.connect('motion-notify-event', on_hist_motion)
    harea.connect('button-release-event', on_hist_release)
    oarea.connect('draw', draw_out)
    oarea.connect('size-allocate', lambda *_a: oarea.queue_draw())
    oarea.connect('button-press-event', on_out_press)
    oarea.connect('motion-notify-event', on_out_motion)
    oarea.connect('button-release-event', on_out_release)

    # -- 自动 / 复位（PS 放在左下角）------------------------------------------
    brow = Gtk.Box.new(Gtk.Orientation.HORIZONTAL, 8)
    btn_auto = Gtk.Button.new_with_label(_("Auto"))
    btn_auto.set_tooltip_text(
        _("Set the black and white points at the 0.5% and 99.5% marks of this "
          "channel."))
    brow.add(btn_auto)

    btn_reset = Gtk.Button.new_with_label(_("Reset"))
    brow.add(btn_reset)

    fill_sp = Gtk.Box.new(Gtk.Orientation.HORIZONTAL, 0)
    fill_sp.set_hexpand(True)
    brow.add(fill_sp)
    right.add(brow)

    def push_group():
        """把当前通道的值灌进控件（换通道 / 复位 / 预设之后都走这里）。"""
        cur = st[ctx['group']]
        sync['busy'] = True
        for key, _name, lo, hi, _step, _d in FIELDS:
            v = max(lo, min(hi, float(cur[key])))
            if key in nums:
                nums[key].set_value(v)
        sync['busy'] = False
        update_combo()
        harea.queue_draw()
        oarea.queue_draw()

    def on_channel(_c):
        g = combo_ch.get_active_id() or 'comp'
        ctx['group'] = g
        push_group()
        schedule()

    def on_preset(_c):
        if sync['busy']:
            return
        key = combo_preset.get_active_id()
        if not key or key == 'custom':
            return
        if apply_preset(st, key, ctx['group']):
            push_group()
            schedule()
            full_later()

    def on_auto(_b):
        hist = ctx['hist']
        if not hist:
            return
        lo, hi = auto_endpoints(hist.get(ctx['group']) or [])
        st[ctx['group']]['in_low'] = lo
        st[ctx['group']]['in_high'] = hi
        st[ctx['group']]['in_gamma'] = 1.0
        push_group()
        schedule()
        full_later()

    def on_reset(_b):
        if ctx['group'] == 'comp':
            for g, _p, _l in GROUPS:
                st[g] = dict(DEFAULTS)
        else:
            st[ctx['group']] = dict(DEFAULTS)
        push_group()
        schedule()
        full_later()

    combo_ch.connect('changed', on_channel)
    combo_preset.connect('changed', on_preset)
    btn_auto.connect('clicked', on_auto)
    btn_reset.connect('clicked', on_reset)

    # 回归用的把手：改一个字段，看另一边的数值框有没有跟着动
    ctx['set_val'] = set_val
    ctx['state'] = st
    ctx['combo_ch'] = combo_ch
    ctx['combo_preset'] = combo_preset
    ctx['harea'] = harea
    ctx['oarea'] = oarea
    ctx['nums'] = nums
    ctx['drag'] = drag
    ctx['apply_in'] = apply_in      # 回归直接调它，等于拖了一下手柄
    ctx['nearest_in'] = lambda x: nearest(in_handles(), harea, x)[0]
    ctx['nearest_out'] = lambda x: nearest(out_handles(), oarea, x)[0]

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
                Gimp.message('levels live: %s' % exc)
                ctx['live'] = None
        if pv is None:
            return False
        try:
            w, h, rgba = pv.render(props_of(st))
            ctx['pixbuf'] = OPV.pixbuf(rgba, w, h)
        except Exception as exc:
            Gimp.message('levels preview: %s' % exc)
            return False
        parea.queue_draw()
        return False

    ctx['refresh'] = refresh
    if compact:
        # 只在无预览版开实时：带预览版已经有缩略图，主画布再算一遍纯属浪费
        ctx['live'] = LC.attach(image, drawable, OP, lambda: props_of(st))

    def on_monitor_edge(new_full):
        if parea is None:
            return
        pw, ph = OPV.fit(drawable.get_width(), drawable.get_height(), new_full)
        parea.set_size_request(pw, ph)
        if pv is not None:
            pv.edge = new_full
            pv.buffer = None
        GLib.idle_add(lambda: refresh(new_full, full=True))

    if parea is not None:
        PG.FollowMonitor(dlg, 440, on_monitor_edge)

    ctx['hist'] = build_hist(image, drawable)
    push_group()
    if parea is not None:
        GLib.idle_add(lambda: refresh(PREVIEW_EDGE, full=True))
    harea.queue_draw()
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

class LevelsPlugin(Gimp.PlugIn):

    def do_set_i18n(self, procname):
        return True, 'gegl-color-ops', None

    def do_query_procedures(self):
        # 两个入口：带预览的照旧，另一个同参数但不跑缩略图
        return NPV.variants(PROC)

    def do_create_procedure(self, name):
        procedure = Gimp.ImageProcedure.new(
            self, name, Gimp.PDBProcType.PLUGIN, self.run, None)
        procedure.set_image_types("RGB*, GRAY*")
        procedure.set_sensitivity_mask(Gimp.ProcedureSensitivityMask.DRAWABLE |
                                       Gimp.ProcedureSensitivityMask.DRAWABLES)
        procedure.set_attribution("SuperMrWang", "SuperMrWang", "2026")

        compact = NPV.is_nopreview(name)
        procedure.set_menu_label(NPV.label(_("Levels (UI)..."), compact))
        procedure.add_menu_path("<Image>/SuperMrWang/Color/Grade")
        procedure.add_menu_path("<Layers>/SuperMrWang/Color/Grade")

        procedure.set_documentation(
            _("Component levels with a histogram: per-channel input black, "
              "grey and white, then output black and white. The composite "
              "group runs first, then each single channel, like the classic "
              "four-group model. Attached as a non-destructive filter on "
              "layers; written into pixels on masks and channels."),
            _("Histogram-driven levels for the composite and the three colour "
              "channels."), name)

        preset = Gimp.Choice.new()
        for i, (nick, lab, _v) in enumerate(PRESETS):
            preset.add(nick, i, lab, lab)
        procedure.add_choice_argument(
            "preset", _("Preset"),
            _("A named starting point for the current channel. 'Custom' keeps "
              "the values below; 'Default' resets all four groups."),
            preset, 'custom', GObject.ParamFlags.READWRITE)

        for g, prefix, glab in GROUPS:
            for key, flab, lo, hi, _step, _d in FIELDS:
                procedure.add_double_argument(
                    prefix + key, "%s / %s" % (glab, flab),
                    _("Levels for the %s channel, same 0–255 scale as the "
                      "operator.") % glab,
                    lo, hi, DEFAULTS[key], GObject.ParamFlags.READWRITE)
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
            apply_preset(st, key, 'comp')

        try:
            apply_state(image, drawables[0], st)
            return procedure.new_return_values(
                Gimp.PDBStatusType.SUCCESS, GLib.Error())
        except Exception as exc:
            Gimp.message("levels: %s" % exc)
            return procedure.new_return_values(
                Gimp.PDBStatusType.EXECUTION_ERROR, GLib.Error(str(exc)))


if __name__ == '__main__':
    Gimp.main(LevelsPlugin.__gtype__, sys.argv)
