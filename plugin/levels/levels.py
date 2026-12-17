#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""===========================================================================
 SuperMrWang · 色阶 —— GIMP 3 Python 插件（套壳对话框）
 ---------------------------------------------------------------------------
 purpose   给 lb:levels 算子做一份自己的对话框，版式照 PS 的 Levels 摆：
           最上面 Preset / Channel 两个下拉，Input Levels 三个框（黑 / 灰 /
           白）压在直方图上，Output Levels 两个框压在渐变条上。**没有滑块**
           ——改值靠拖直方图下面那三个三角、或者拖渐变条两端，和 PS 一样。

 menu      SuperMrWang → Levels → Levels → 色阶（UI）…
           SuperMrWang → Levels → Levels → 色阶（UI）…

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

           没有缩略图：主画布靠临时副本实时跟随，对话框只放参数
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
import op_preview as OPV         # noqa: E402  bake：蒙版上直接写像素
import live_canvas as LC         # noqa: E402  主画布跟着滑块实时变
import mask_io as MI             # noqa: E402  直方图要读像素

OP = 'lb:levels'
PROC = 'lb-plugin-levels'

DEBOUNCE = 45
FULL_DELAY = 260

HIST_EDGE = 512        # 直方图最多读这么多像素的缩略
HIST_H = 152           # 直方图画布高（PS 的直方图也占大半个对话框）
OUT_H = 26             # 输出渐变条 + 下方两个三角

TILE_W = 272           # 平铺视图：每个通道小卡的宽
TILE_HIST_H = 120
TILE_OUT_H = 22
TILE_COLS = 2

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


def load_state(drawable):
    """图层上已有色阶滤镜时读回它的参数；没有返回 None。

    重开对话框（菜单再点一次，或「以插件界面编辑」）拿这个做初始值。
    不读回的话控件退回默认值，一点应用就把上次调好的参数覆盖了。
    """
    try:
        filt = LC.find_filter(drawable, OP)
        if filt is None:
            return None
        return state_from_args(filt.get_config())
    except Exception:
        return None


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

def build_dialog(image, drawable, st0):
    """建对话框但不 run()：无头回归直接调 ctx['apply_in'] / ctx['drag']。

    没有缩略图：效果直接落在主画布的实时副本上，对话框只放直方图与参数。
    """
    gi.require_version('Gtk', '3.0')
    gi.require_version('Gdk', '3.0')
    from gi.repository import Gtk, Gdk, GdkPixbuf

    st = default_state()
    for g, _p, _l in GROUPS:
        st[g].update(dict(st0.get(g, DEFAULTS)))
    ST.install_css()

    dlg = Gtk.Dialog.new()
    dlg.set_title(_("Levels"))
    dlg.add_button(_("_Cancel"), Gtk.ResponseType.CANCEL)
    dlg.add_button(_("_Apply"), Gtk.ResponseType.OK)
    dlg.set_default_response(Gtk.ResponseType.OK)
    dlg.get_style_context().add_class('lb-dialog')
    ST._style_action_buttons(dlg, adaptive=True)   # 换屏跟随，边框锁住

    outer = Gtk.Box.new(Gtk.Orientation.VERTICAL, 12)
    outer.set_border_width(16)
    dlg.get_content_area().add(outer)

    outer.add(ST.header("LEVELS", _("Levels"),
                        _("input / output black, gray and white points")))
    body = Gtk.Box.new(Gtk.Orientation.HORIZONTAL, 12)
    outer.add(body)

    ctx = {'pending': False, 'upgrade': False, 'live': None,
           'group': 'comp', 'hist': None, 'tile_mode': False}

    # -- 右：控制（PS 版式）---------------------------------------------------
    # PS 的 Levels 没有滑块：数值框直接压在直方图 / 渐变条上，改值靠拖下面
    # 那三个三角。这里照抄这个关系，控件顺序就是眼睛看到的顺序。
    right = ST.card(10)
    right.set_hexpand(True)
    body.add(right)

    nums = {}
    # 拖动手柄的状态：in / out 各记一个正在拖的键，hot 是鼠标悬停的那个
    drag = {'in': None, 'out': None, 'hot': None}
    # 平铺视图自己的拖动 / 悬停状态；group 记哪个小卡在手柄上
    tile_drag = {'in': None, 'out': None, 'hot': None, 'group': None}
    tile_areas = []

    def redraw_all():
        for a in tile_areas:
            try:
                a.queue_draw()
            except Exception:
                pass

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

    # 2) Channel + 平铺开关
    crow = lab_row(_("Channel"))
    combo_ch = Gtk.ComboBoxText.new()
    combo_ch.set_hexpand(True)
    for g, _p, lab in GROUPS:
        combo_ch.append(g, lab)
    combo_ch.set_active_id('comp')
    crow.add(combo_ch)
    chk_tile = Gtk.CheckButton.new_with_label(_("Tile all channels"))
    chk_tile.set_tooltip_text(
        _("Show every channel's histogram side by side; leave unchecked to "
          "view one channel at a time"))
    crow.add(chk_tile)
    right.add(crow)

    # 单通道视图 / 平铺视图二选一：两套都建好，切换只动可见性，默认单通道
    single_box = Gtk.Box.new(Gtk.Orientation.VERTICAL, 10)
    right.add(single_box)

    # 3) Input Levels：黑 / 灰 / 白三个框，等宽并排压在直方图上
    irow = lab_row(_("Input Levels"))
    for key, _name, lo, hi, step, digits in FIELDS[:3]:
        f = ST.num(lo, hi, step, st[ctx['group']][key], 5 if digits else 6)
        f.set_hexpand(True)
        irow.add(f)
        nums[key] = f
    single_box.add(irow)

    harea = Gtk.DrawingArea.new()
    harea.set_size_request(360, HIST_H)
    harea.set_hexpand(True)
    harea.add_events(Gdk.EventMask.BUTTON_PRESS_MASK |
                     Gdk.EventMask.BUTTON_RELEASE_MASK |
                     Gdk.EventMask.POINTER_MOTION_MASK)
    single_box.add(harea)
    tile_areas.append(harea)

    # -- 直方图绘制 -----------------------------------------------------------
    TINT = {'comp': (0.78, 0.78, 0.80),
            'red': (0.85, 0.42, 0.42),
            'green': (0.42, 0.76, 0.46),
            'blue': (0.45, 0.56, 0.88)}

    def draw_hist_for(w, cr, g, tile=False):
        aw, ah = w.get_allocated_width(), w.get_allocated_height()
        cr.set_source_rgb(0.12, 0.12, 0.13)
        cr.rectangle(0, 0, aw, ah)
        cr.fill()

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

        cur = st[g]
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

        if tile:
            hot = (tile_drag['hot']
                   if tile_drag.get('group') == g else None)
        else:
            hot = drag['hot']
        handle(x_of(lo), (0.06, 0.06, 0.07), (0.95, 0.95, 0.95),
               hot == 'in_low')
        handle(x_of(mid), (0.55, 0.55, 0.57), (0.20, 0.20, 0.22),
               hot == 'in_gamma')
        handle(x_of(hi), (0.96, 0.96, 0.96), (0.10, 0.10, 0.12),
               hot == 'in_high')

        if tile and ctx['group'] == g:
            cr.set_source_rgba(0.40, 0.62, 0.95, 0.95)
            cr.set_line_width(2.0)
            cr.rectangle(1.0, 1.0, aw - 2.0, ah - 2.0)
            cr.stroke()
        else:
            cr.set_source_rgba(1, 1, 1, 0.16)
            cr.set_line_width(1)
            cr.rectangle(0.5, 0.5, aw - 1, ah - 1)
            cr.stroke()
        return False

    def draw_hist(w, cr):
        return draw_hist_for(w, cr, ctx['group'])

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
        GLib.timeout_add(DEBOUNCE, lambda: refresh())

    def full_later():
        if ctx['upgrade']:
            return False
        ctx['upgrade'] = True
        GLib.timeout_add(FULL_DELAY, lambda: refresh(full=True))
        return False

    def set_val(key, val, src=None, group=None):
        g = group or ctx['group']
        _k, _lab, lo, hi, _step, _d = FIELD_OF[key]
        val = max(lo, min(hi, float(val)))
        st[g][key] = val
        sync['busy'] = True
        if g == ctx['group'] and src is not nums.get(key) and key in nums:
            nums[key].set_value(val)
        sync['busy'] = False
        if g == ctx['group']:
            update_combo()
        redraw_all()
        update_tile_labels()
        schedule()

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
    single_box.add(orow)

    for key in nums:
        nums[key]._on_change = (lambda k=key: on_num(k))

    oarea = Gtk.DrawingArea.new()
    oarea.set_size_request(360, OUT_H)
    oarea.set_hexpand(True)
    oarea.add_events(Gdk.EventMask.BUTTON_PRESS_MASK |
                     Gdk.EventMask.BUTTON_RELEASE_MASK |
                     Gdk.EventMask.POINTER_MOTION_MASK)
    single_box.add(oarea)
    tile_areas.append(oarea)

    # -- 输出渐变条：固定黑→白，两端三角表示 out_low / out_high --------------
    def draw_out_for(w, cr, g, tile=False):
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

        cur = st[g]
        if tile:
            hot = (tile_drag['hot']
                   if tile_drag.get('group') == g else None)
        else:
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

    def draw_out(w, cr):
        return draw_out_for(w, cr, ctx['group'])

    # -- 手柄拖动：点哪儿最近就抓哪个，和 PS 一样 -----------------------------
    def x_of(v, w):
        aw = max(1, w.get_allocated_width())
        return max(0.0, min(1.0, v / 255.0)) * aw

    def value_of(w, x):
        aw = max(1, w.get_allocated_width())
        return max(0.0, min(255.0, x / float(aw) * 255.0))

    def in_handles(group=None):
        cur = st[group or ctx['group']]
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

    def apply_in(w, key, x, group=None):
        g = group or ctx['group']
        v = value_of(w, x)
        cur = st[g]
        if key == 'in_low':
            # 黑场不许越过白场：PS 里两个三角会互相顶住
            set_val('in_low', min(v, cur['in_high'] - 1.0), group=g)
        elif key == 'in_high':
            set_val('in_high', max(v, cur['in_low'] + 1.0), group=g)
        else:
            set_val('in_gamma',
                    gamma_from_mid(v, cur['in_low'], cur['in_high']), group=g)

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

    def out_handles(group=None):
        cur = st[group or ctx['group']]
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

    # -- 平铺视图：合成 / 红 / 绿 / 蓝 四张小卡同时摊开 ------------------------
    tile_box = Gtk.Box.new(Gtk.Orientation.VERTICAL, 10)
    tcols = min(TILE_COLS, len(GROUPS)) or 1
    tgrid = Gtk.Grid.new()
    tgrid.set_row_spacing(10)
    tgrid.set_column_spacing(10)
    tiles = {}

    def tile_label_text(g):
        cur = st[g]

        def fv(key):
            if key == 'in_gamma':
                return '%.2f' % cur[key]
            return '%d' % round(cur[key])
        return "In %s · %s · %s    Out %s · %s" % (
            fv('in_low'), fv('in_gamma'), fv('in_high'),
            fv('out_low'), fv('out_high'))

    def update_tile_labels():
        for g, t in tiles.items():
            t['readout'].set_text(tile_label_text(g))

    def select_tile(g):
        if ctx['group'] != g:
            combo_ch.set_active_id(g)

    def tile_set_hot(g, key):
        if key is None:
            if tile_drag['group'] == g and tile_drag['hot'] is not None:
                tile_drag['hot'] = None
                redraw_all()
            return
        if tile_drag['group'] != g or tile_drag['hot'] != key:
            tile_drag['group'] = g
            tile_drag['hot'] = key
            redraw_all()

    def make_tile(g):
        cell = ST.card(6)
        cell.set_hexpand(True)
        head = Gtk.Label.new()
        head.set_markup("<b>%s</b>" %
                        GLib.markup_escape_text(GROUP_LABEL[g]))
        head.set_xalign(0.0)
        cell.add(head)

        th = Gtk.DrawingArea.new()
        th.set_size_request(TILE_W, TILE_HIST_H)
        th.set_hexpand(True)
        th.add_events(Gdk.EventMask.BUTTON_PRESS_MASK |
                      Gdk.EventMask.BUTTON_RELEASE_MASK |
                      Gdk.EventMask.POINTER_MOTION_MASK)
        to = Gtk.DrawingArea.new()
        to.set_size_request(TILE_W, TILE_OUT_H)
        to.set_hexpand(True)
        to.add_events(Gdk.EventMask.BUTTON_PRESS_MASK |
                      Gdk.EventMask.BUTTON_RELEASE_MASK |
                      Gdk.EventMask.POINTER_MOTION_MASK)
        readout = ST.label("", dim=True, xalign=0.0)
        cell.add(th)
        cell.add(to)
        cell.add(readout)

        def th_draw(w, cr):
            return draw_hist_for(w, cr, g, tile=True)

        def to_draw(w, cr):
            return draw_out_for(w, cr, g, tile=True)

        def th_press(w, ev):
            if ev.button != 1:
                return False
            select_tile(g)
            key, _d = nearest(in_handles(g), w, ev.x)
            tile_drag['in'] = key
            tile_drag['group'] = g
            tile_drag['hot'] = key
            apply_in(w, key, ev.x, group=g)
            return True

        def th_motion(w, ev):
            if tile_drag['in'] is not None and tile_drag['group'] == g:
                apply_in(w, tile_drag['in'], ev.x, group=g)
                return True
            key, d = nearest(in_handles(g), w, ev.x)
            tile_set_hot(g, key if d <= 10 else None)
            return False

        def th_release(_w, _ev):
            if tile_drag['in'] is not None and tile_drag['group'] == g:
                tile_drag['in'] = None
                full_later()
                return True
            return False

        def to_press(w, ev):
            if ev.button != 1:
                return False
            select_tile(g)
            key, _d = nearest(out_handles(g), w, ev.x)
            tile_drag['out'] = key
            tile_drag['group'] = g
            tile_drag['hot'] = key
            set_val(key, value_of(w, ev.x), group=g)
            return True

        def to_motion(w, ev):
            if tile_drag['out'] is not None and tile_drag['group'] == g:
                set_val(tile_drag['out'], value_of(w, ev.x), group=g)
                return True
            key, d = nearest(out_handles(g), w, ev.x)
            tile_set_hot(g, key if d <= 10 else None)
            return False

        def to_release(_w, _ev):
            if tile_drag['out'] is not None and tile_drag['group'] == g:
                tile_drag['out'] = None
                full_later()
                return True
            return False

        th.connect('draw', th_draw)
        th.connect('size-allocate', lambda *_a: th.queue_draw())
        th.connect('button-press-event', th_press)
        th.connect('motion-notify-event', th_motion)
        th.connect('button-release-event', th_release)
        to.connect('draw', to_draw)
        to.connect('size-allocate', lambda *_a: to.queue_draw())
        to.connect('button-press-event', to_press)
        to.connect('motion-notify-event', to_motion)
        to.connect('button-release-event', to_release)
        tile_areas.extend([th, to])
        tiles[g] = {'hist': th, 'out': to, 'readout': readout, 'box': cell}
        return cell

    for i, (g, _p, _l) in enumerate(GROUPS):
        tgrid.attach(make_tile(g), i % tcols, i // tcols, 1, 1)
    tile_box.add(tgrid)
    right.add(tile_box)
    # 先 show_all 再打 no_show_all：否则 show_dialog 的 dlg.show_all() 会把
    # 平铺区也摊开，默认就不再是原来的单通道版式了。
    single_box.show_all()
    single_box.set_no_show_all(True)
    tile_box.show_all()
    tile_box.set_no_show_all(True)
    tile_box.hide()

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
        redraw_all()
        update_tile_labels()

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

    def on_tile_toggle(btn):
        on = bool(btn.get_active())
        ctx['tile_mode'] = on
        single_box.set_visible(not on)
        tile_box.set_visible(on)
        redraw_all()
        update_tile_labels()

        def refit():
            nat = dlg.get_preferred_size()[1]
            aw, ah = dlg.get_allocated_width(), dlg.get_allocated_height()
            dlg.resize(max(aw, nat.width), max(ah, nat.height))
            return False
        GLib.idle_add(refit)

    combo_ch.connect('changed', on_channel)
    combo_preset.connect('changed', on_preset)
    btn_auto.connect('clicked', on_auto)
    btn_reset.connect('clicked', on_reset)
    chk_tile.connect('toggled', on_tile_toggle)

    # 回归用的把手：改一个字段，看另一边的数值框有没有跟着动
    ctx['set_val'] = set_val
    ctx['state'] = st
    ctx['combo_ch'] = combo_ch
    ctx['combo_preset'] = combo_preset
    ctx['harea'] = harea
    ctx['oarea'] = oarea
    ctx['nums'] = nums
    ctx['drag'] = drag
    ctx['tile_chk'] = chk_tile
    ctx['tile_box'] = tile_box
    ctx['single_box'] = single_box
    ctx['tiles'] = tiles
    ctx['tile_drag'] = tile_drag
    ctx['set_tile'] = on_tile_toggle
    ctx['apply_in'] = apply_in      # 回归直接调它，等于拖了一下手柄
    ctx['nearest_in'] = lambda x: nearest(in_handles(), harea, x)[0]
    ctx['nearest_out'] = lambda x: nearest(out_handles(), oarea, x)[0]

    # -- 实时刷新（主画布上的副本层）------------------------------------------
    def refresh(full=False):
        ctx['pending'] = False
        if full:
            ctx['upgrade'] = False
        live = ctx['live']
        if live is not None and live.get('layer') is not None:
            try:
                LC.sync(live, props_of(st))
            except Exception as exc:
                Gimp.message('levels live: %s' % exc)
                ctx['live'] = None
        return False

    ctx['refresh'] = refresh
    ctx['live'] = LC.attach(image, drawable, OP, lambda: props_of(st))

    ctx['hist'] = build_hist(image, drawable)
    push_group()
    harea.queue_draw()
    return dlg, ctx


def show_dialog(procedure, image, drawable, st0):
    dlg, ctx = build_dialog(image, drawable, st0)
    dlg.show_all()
    try:
        gi.require_version('GimpUi', '3.0')
        from gi.repository import GimpUi
        GimpUi.init(procedure.get_name())
        ST.window_transient(dlg, procedure.get_name())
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
        return [PROC]

    def do_create_procedure(self, name):
        procedure = Gimp.ImageProcedure.new(
            self, name, Gimp.PDBProcType.PLUGIN, self.run, None)
        procedure.set_image_types("RGB*, GRAY*")
        procedure.set_sensitivity_mask(Gimp.ProcedureSensitivityMask.DRAWABLE |
                                       Gimp.ProcedureSensitivityMask.DRAWABLES)
        procedure.set_attribution("SuperMrWang", "SuperMrWang", "2026")

        procedure.set_menu_label(_("Levels (UI)..."))
        procedure.add_menu_path("<Image>/SuperMrWang/Levels/Levels")
        procedure.add_menu_path("<Layers>/SuperMrWang/Levels/Levels")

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
            st = load_state(drawables[0]) or st
            ok, st = show_dialog(procedure, image, drawables[0], st)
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
