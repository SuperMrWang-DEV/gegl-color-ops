#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""===========================================================================
 SuperMrWang · 可选颜色（九组 C/M/Y/K） —— GIMP 3 Python 插件
 ---------------------------------------------------------------------------
 purpose   经典图像编辑器的「可选颜色」：红/黄/绿/青/蓝/洋红/白/中性/黑
           九组色域各自记一套 C/M/Y/K，同时作用，切换组不丢值。
           GEGL 侧本来就是这么实现的（lb:cmyk-primary-correction，36 个
           独立属性），但自动参数框会把 36 个滑块一次全摊开——纵向长度是
           原版对话框的三倍多，改一个颜色要滚半屏。
           这里补的是界面：一次只看一组，四个滑块 + 一个色带选择器，
           和原版一个形状。
           The classic editor's Selective Color: nine ranges (red, yellow,
           green, cyan, blue, magenta, white, neutral, black), each keeping
           its own C/M/Y/K and all acting at once. The operation already
           models that faithfully with 36 properties; what it lacked was a
           dialog that shows one range at a time instead of 36 sliders.

 menu      SuperMrWang → Color → 可选颜色

 usage     选一个栅格图层 → 菜单项。左边是预览，右边挑色带（红/黄/绿/青/
           蓝/洋红/白/中性/黑九块，改过的格子上有个小点），下面四个滑块：
           青色 / 洋红 / 黄色 / 黑色，范围 −100…+100。
           「相对」按原墨量比例增减，「绝对」按百分比硬加减——和原版一致。
           结果挂成可重编辑的实时滤镜，重开对话框会读回上次的数值。

 note     1. 九组是同时叠加的，不是「选中哪组只改哪组」——切组只影响你正在
              改的那一套，别的组只要非零就一直在起作用。
           2. 预览是「复制图层 → 挂滤镜 → 烘焙 → 读像素」，拖动时先出 300px
              的草稿，停手 220ms 后再补全尺寸，和曲线对话框同一套两级策略。
           3. 回归：tools/check_cmyk_primary.py 守着「九组全零必须逐字节
              等于原图」和「滑块与数值框双向同步」这两条。

 license   GPL-3.0-or-later，见工程根目录 LICENSE
 ==========================================================================="""

import sys

import gi
gi.require_version('Gimp', '3.0')
from gi.repository import Gimp, GLib, GObject

import cairo                                    # noqa: E402  自绘色块用

import os as _os
import sys as _sys

_here = _os.path.dirname(_os.path.abspath(__file__))
for _cand in (_os.path.join(_here, '_shared'),
              _os.path.normpath(_os.path.join(_here, '..', '_shared'))):
    if _os.path.isdir(_cand) and _cand not in _sys.path:
        _sys.path.append(_cand)

try:
    from lb_i18n import _                       # noqa: F811
except Exception:                               # helper 不在：保持可用，只是不翻译
    def _(message):
        return GLib.dgettext(None, message)

import lb_style as ST                           # noqa: E402
import np_variant as NPV     # noqa: E402  带预览 / 无预览两个入口的命名
import preview_geom as PG   # noqa: E402  预览按当前屏算尺寸
import live_canvas as LC    # noqa: E402  无预览版：主画布跟着滑块实时变
import mask_io as MI                            # noqa: E402


# ---- 常量 -------------------------------------------------------------------

OP = 'lb:cmyk-primary-correction'
PROC_NAME = 'lb-plugin-cmyk-primary-correction'

# 顺序与算子一致：红 / 黄 / 绿 / 青 / 蓝 / 洋红 / 白 / 中性 / 黑
# 色块颜色只给选择器上色用，不是算法的一部分
RANGES = [
    ('reds',     '红色',   '#C8443F'),
    ('yellows',  '黄色',   '#C9A227'),
    ('greens',   '绿色',   '#3E8F5B'),
    ('cyans',    '青色',   '#2C8E9C'),
    ('blues',    '蓝色',   '#3A66B8'),
    ('magentas', '洋红色', '#A44BA8'),
    ('whites',   '白色',   '#E4E4E6'),
    ('neutrals', '中性色', '#9AA0A6'),
    ('blacks',   '黑色',   '#3B3B40'),
]

# 四个滑块的顺序与英文缩写，和原版一致
RANGE_NAME = {key: name for key, name, _c in RANGES}

CHANNELS = [
    ('cyan',    '青色', 'C'),
    ('magenta', '洋红', 'M'),
    ('yellow',  '黄色', 'Y'),
    ('black',   '黑色', 'K'),
]

OUTPUT_FILTER = 'filter'
OUTPUT_REPLACE = 'replace'

PREVIEW_EDGE = PG.edge(460)   # 4K 屏约 955，1920 屏保持 460
DRAG_EDGE = min(460, max(340, int(PREVIEW_EDGE * 0.739)))   # 草稿同步放大，封顶保住跟手
DRAG_DEBOUNCE = 45     # 拖动时的合并间隔（ms）
FULL_DELAY = 220       # 停手多久后补一张全尺寸

CHIP_W, CHIP_H = 206, 144      # 九宫格画布
CHIP_GAP = 6
CHIP_R = 7


# ---- 状态 -------------------------------------------------------------------

def blank_state():
    st = {key: {ch: 0.0 for ch, _n, _s in CHANNELS} for key, _n, _c in RANGES}
    st['absolute'] = False
    return st


def _prop(key, ch):
    return '%s_%s' % (key, ch)


def read_state(cfg):
    """从 GEGL 配置读回 36 个值 + 绝对模式。缺属性就当 0，不炸。"""
    st = blank_state()
    for key, _n, _c in RANGES:
        for ch, _cn, _s in CHANNELS:
            try:
                st[key][ch] = float(cfg.get_property(_prop(key, ch)))
            except Exception:
                pass
    try:
        st['absolute'] = bool(cfg.get_property('absolute'))
    except Exception:
        pass
    return st


def state_props(st):
    """状态 → {算子属性名: 值}。写滤镜与实时画布共用这一份映射。"""
    out = {}
    for key, _n, _c in RANGES:
        for ch, _cn, _s in CHANNELS:
            out[_prop(key, ch)] = float(st[key][ch])
    out['absolute'] = bool(st.get('absolute'))
    return out


def write_state(cfg, st):
    """把状态写进 GEGL 配置。36 个属性一次写完，缺一个结果就不对。"""
    for key, val in state_props(st).items():
        cfg.set_property(key, val)


def format_state(st):
    """状态 → 一串文本，给非交互模式用：`a 0|reds 0 0 0 0|yellows ...`。"""
    out = ['a %d' % (1 if st.get('absolute') else 0)]
    for key, _n, _c in RANGES:
        vals = ' '.join(str(int(round(st[key][ch]))) for ch, _cn, _s in CHANNELS)
        out.append('%s %s' % (key, vals))
    return '|'.join(out)


def parse_state(text):
    """`format_state` 的反向。读不懂的段落直接跳过，保持默认 0。"""
    st = blank_state()
    for part in (text or '').split('|'):
        bits = part.split()
        if not bits:
            continue
        if bits[0] == 'a' and len(bits) > 1:
            st['absolute'] = bits[1] not in ('0', 'False', 'false')
            continue
        if bits[0] not in st or len(bits) < 5:
            continue
        for i, (ch, _cn, _s) in enumerate(CHANNELS):
            try:
                st[bits[0]][ch] = max(-100.0, min(100.0, float(bits[i + 1])))
            except ValueError:
                pass
    return st


def is_identity(st):
    """九组全零 = 什么都不该改。回归拿它判「开关关死要逐字节相等」。"""
    return not st.get('absolute') and all(
        abs(st[key][ch]) < 1e-9
        for key, _n, _c in RANGES for ch, _cn, _s in CHANNELS)


# ---- 滤镜 -------------------------------------------------------------------

def find_filter(drawable):
    try:
        for filt in drawable.get_filters():
            if filt.get_operation_name() == OP:
                return filt
    except Exception:
        pass
    return None


def load_state(drawable):
    """图层上已有滤镜 → 状态；没有就全零。重开对话框能接着改。"""
    filt = find_filter(drawable)
    if filt is None:
        return None
    try:
        return read_state(filt.get_config())
    except Exception:
        return None


def apply_state(drawable, st, output=OUTPUT_FILTER):
    filt = find_filter(drawable)
    fresh = filt is None
    if fresh:
        filt = Gimp.DrawableFilter.new(drawable, OP, _('可选颜色'))
    write_state(filt.get_config(), st)
    filt.update()
    if fresh:
        drawable.append_filter(filt)
    if output == OUTPUT_REPLACE:
        drawable.merge_filter(filt)
        return None
    return filt


def _fit(w, h, edge):
    if w >= h:
        return max(1, edge), max(1, int(round(h * edge / float(w))))
    return max(1, int(round(w * edge / float(h)))), max(1, edge)


def preview_rgba(image, drawable, st, edge=PREVIEW_EDGE):
    """复制图层 → 缩放 → 挂滤镜 → 烘焙 → 读像素 → 删副本。

    整段关 undo：临时图层不该进用户的历史。像素读取走 mask_io，和别的
    预览共用一份实现。
    """
    pw, ph = _fit(drawable.get_width(), drawable.get_height(), edge)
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
        filt = Gimp.DrawableFilter.new(tmp, OP, 'cmyk preview')
        write_state(filt.get_config(), st)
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


# ---- 九宫格选择器 -----------------------------------------------------------

def _hex_rgb(text):
    text = text.lstrip('#')
    return tuple(int(text[i:i + 2], 16) / 255.0 for i in (0, 2, 4))


def _luma(rgb):
    return 0.2126 * rgb[0] + 0.7152 * rgb[1] + 0.0722 * rgb[2]


def _draw_chips(cr, st, cur):
    """画 3×3 色块。选中的加一圈亮边，改过的右上角一点。

    文字用 cairo 的 toy 字体接口，但**必须点名中文字族**：写 'Sans' 时
    fontconfig 给的是一套没有中日韩字形的拉丁字体，且 cairo 这条路径不做
    fallback，九个格子会全是方框。'Microsoft YaHei' 在 Windows 上必有。
    """
    cw = (CHIP_W - CHIP_GAP * 4) / 3.0
    chh = (CHIP_H - CHIP_GAP * 4) / 3.0
    for i, (key, name, colour) in enumerate(RANGES):
        row, col = divmod(i, 3)
        x = CHIP_GAP + col * (cw + CHIP_GAP)
        y = CHIP_GAP + row * (chh + CHIP_GAP)
        rgb = _hex_rgb(colour)
        light = _luma(rgb) > 0.55

        ST.round_path(cr, x, y, cw, chh, CHIP_R)
        cr.set_source_rgb(*rgb)
        cr.fill()

        # 深色/浅色底都要有边界，否则白色块在深底上看不出是一块
        cr.set_line_width(1.0)
        cr.set_source_rgba(1, 1, 1, 0.10 if not light else 0.22)
        cr.stroke()

        cr.select_font_face('Microsoft YaHei',
                            cairo.FONT_SLANT_NORMAL,
                            cairo.FONT_WEIGHT_NORMAL)
        cr.set_font_size(11.0)
        ext = cr.text_extents(name)
        if light:
            cr.set_source_rgba(0, 0, 0, 0.76)
        else:
            cr.set_source_rgba(1, 1, 1, 0.90)
        cr.move_to(x + (cw - ext.width) / 2.0 - ext.x_bearing,
                   y + chh / 2.0 + ext.height / 2.0)
        cr.show_text(name)

        if key == cur:
            ST.round_path(cr, x - 1.0, y - 1.0, cw + 2.0, chh + 2.0, CHIP_R + 1)
            cr.set_line_width(2.0)
            cr.set_source_rgba(1, 1, 1, 0.92)
            cr.stroke()

        touched = any(abs(st[key][ch]) > 1e-9 for ch, _cn, _s in CHANNELS)
        if touched:
            cr.arc(x + cw - 7.0, y + 7.0, 3.0, 0, 6.2832)
            if light:
                cr.set_source_rgba(0, 0, 0, 0.62)
            else:
                cr.set_source_rgba(1, 1, 1, 0.95)
            cr.fill()


def _chip_hit(x, y):
    """画布坐标 → 色块序号；点空隙返回 None。"""
    cw = (CHIP_W - CHIP_GAP * 4) / 3.0
    chh = (CHIP_H - CHIP_GAP * 4) / 3.0
    for i in range(9):
        row, col = divmod(i, 3)
        cx = CHIP_GAP + col * (cw + CHIP_GAP)
        cy = CHIP_GAP + row * (chh + CHIP_GAP)
        if cx <= x <= cx + cw and cy <= y <= cy + chh:
            return i
    return None


# ---- 对话框 -----------------------------------------------------------------

def build_dialog(procedure, config, image, drawable, compact=False):
    """建对话框但不 run()：无头回归直接调 ctx['refresh']() 验证预览变了。

    compact=True = 无预览版：预览卡整块不要，参数与结果完全一致。
    """
    gi.require_version('Gtk', '3.0')
    gi.require_version('Gdk', '3.0')
    from gi.repository import Gtk, Gdk

    st = load_state(drawable)
    if st is None:
        st = parse_state(config.get_property('params') or '')
    cur = {'key': RANGES[0][0]}

    ST.install_css()

    dlg = Gtk.Dialog.new()
    dlg.set_title(NPV.title(_('可选颜色'), compact))
    dlg.add_button(_('_Cancel'), Gtk.ResponseType.CANCEL)
    dlg.add_button(_('_Apply'), Gtk.ResponseType.OK)
    dlg.set_default_response(Gtk.ResponseType.OK)
    dlg.set_resizable(False)
    dlg.get_style_context().add_class('lb-dialog')
    ST._style_action_buttons(dlg)

    outer = Gtk.Box.new(Gtk.Orientation.VERTICAL, 12)
    outer.set_border_width(16)
    dlg.get_content_area().add(outer)

    head = Gtk.Box.new(Gtk.Orientation.HORIZONTAL, 10)
    title = Gtk.Label.new()
    title.set_markup("<b>%s</b>" % GLib.markup_escape_text(_('可选颜色')))
    head.add(title)
    hint = ST.label(_('九组色域各自记忆 · 同时生效'), dim=True)
    hint.set_valign(Gtk.Align.END)
    head.add(hint)
    outer.add(head)

    body = Gtk.Box.new(Gtk.Orientation.HORIZONTAL, 12)
    outer.add(body)

    left = left_head = parea = note = None
    # 无预览版整块不要：缩略图和主画布是同一份信息，去掉之后窗口只剩
    # 参数栏，拖滑块也不用再逐帧重跑一遍算子。
    if not compact:
        # -- 左：预览 -------------------------------------------------------------
        left = ST.card(8)
        left_head = Gtk.Box.new(Gtk.Orientation.HORIZONTAL, 8)
        left_head.add(ST.sect(_('预览')))
        size_lbl = ST.label('%d × %d' % (drawable.get_width(),
                                         drawable.get_height()),
                            dim=True, xalign=1.0)
        size_lbl.set_hexpand(True)
        left_head.add(size_lbl)
        left.add(left_head)

        parea = Gtk.DrawingArea.new()
        pw, ph = _fit(drawable.get_width(), drawable.get_height(), PREVIEW_EDGE)
        parea.set_size_request(pw, ph)
        # 卡片被右栏拉高时让画面居中：空白上下对称，读起来还是「一块预览区」，
        # 而不是下面漏了一大块背景
        parea.set_valign(Gtk.Align.CENTER)
        left.add(parea)

        note = ST.label(_('相对：按原有墨量的百分比增减。\n'
                          '绝对：直接按百分比加减。'), dim=True)
        note.set_line_wrap(True)
        note.set_max_width_chars(30)
        note.set_valign(Gtk.Align.END)
        left.add(note)
        body.add(left)

    ctx = {'state': st, 'cur': cur, 'pixbuf': None, 'pending': False,
           'upgrade': False, 'parea': parea, 'compact': bool(compact), 'live': None}

    def on_draw(w, cr):
        pb = ctx['pixbuf']
        if pb is None:
            cr.set_source_rgb(*ST.GRAPH_BG)
            cr.paint()
            return False
        # 拖动中出的是 220px 草稿，比画布小；不缩放就贴在左上角，
        # 右下留一块黑。放大到画布尺寸，糊一点正好是「先糊后清」的第一档。
        aw, ah = w.get_allocated_width(), w.get_allocated_height()
        if (pb.get_width(), pb.get_height()) != (aw, ah):
            from gi.repository import GdkPixbuf
            pb = pb.scale_simple(aw, ah, GdkPixbuf.InterpType.BILINEAR)
        from gi.repository import Gdk
        Gdk.cairo_set_source_pixbuf(cr, pb, 0, 0)
        cr.paint()
        return False

    if parea is not None:
        parea.connect('draw', on_draw)

    # -- 右：控制 -------------------------------------------------------------
    right = ST.card(10)
    right.set_hexpand(True)
    body.add(right)

    top = Gtk.Box.new(Gtk.Orientation.HORIZONTAL, 12)
    right.add(top)

    chips = Gtk.DrawingArea.new()
    chips.set_size_request(CHIP_W, CHIP_H)
    chips.add_events(Gdk.EventMask.BUTTON_PRESS_MASK)
    top.add(chips)

    def on_chips(_w, cr):
        _draw_chips(cr, st, cur['key'])
        return False

    chips.connect('draw', on_chips)

    info = Gtk.Box.new(Gtk.Orientation.VERTICAL, 6)
    info.set_valign(Gtk.Align.CENTER)
    info.add(ST.sect(_('当前色带')))
    cur_lbl = Gtk.Label.new()
    cur_lbl.set_xalign(0.0)
    info.add(cur_lbl)
    stat_lbl = ST.label('', dim=True)
    info.add(stat_lbl)
    top.add(info)

    # 四个滑块行。scales / nums 在下面填，供切组时回填。
    scales, nums = {}, {}
    sync = {'busy': False}

    def schedule():
        if ctx['pending']:
            return
        ctx['pending'] = True
        GLib.timeout_add(DRAG_DEBOUNCE, lambda: refresh(DRAG_EDGE))

    def full_later():
        if ctx['upgrade']:
            return False
        ctx['upgrade'] = True
        GLib.timeout_add(FULL_DELAY, lambda: refresh(PREVIEW_EDGE, full=True))
        return False

    def set_val(ch, val, src=None):
        val = max(-100.0, min(100.0, float(val)))
        st[cur['key']][ch] = val
        sync['busy'] = True
        if src is not scales.get(ch) and ch in scales:
            scales[ch].set_value(val)
        if src is not nums.get(ch) and ch in nums:
            nums[ch].set_value(val)
        sync['busy'] = False
        update_status()
        chips.queue_draw()
        schedule()

    def on_scale(scale, ch):
        if sync['busy']:
            return
        set_val(ch, scale.get_value(), src=scale)
        full_later()

    def on_num(ch):
        if sync['busy']:
            return
        set_val(ch, nums[ch].get_value(), src=nums[ch])
        full_later()

    def slider_row(ch, name, abbr):
        row = Gtk.Box.new(Gtk.Orientation.HORIZONTAL, 10)
        lab = Gtk.Label.new(name)
        lab.set_xalign(0.0)
        lab.set_size_request(44, -1)
        row.add(lab)

        scale = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL,
                                         -100, 100, 1)
        scale.set_draw_value(False)
        scale.set_hexpand(True)
        scale.set_size_request(180, -1)
        # 中点（0）画一条细线，一眼看出改的是加还是减
        try:
            scale.add_mark(0, Gtk.PositionType.TOP, None)
        except Exception:
            pass
        row.add(scale)

        field = ST.num(-100, 100, 1, st[cur['key']][ch], 4)
        row.add(field)

        unit = ST.label('%', dim=True)
        unit.set_size_request(14, -1)
        row.add(unit)

        scales[ch] = scale
        nums[ch] = field
        scale.connect('value-changed', on_scale, ch)
        field._on_change = (lambda c=ch: on_num(c))
        scale.set_tooltip_text(_('%s（%s）') % (name, abbr))
        return row

    rows = Gtk.Box.new(Gtk.Orientation.VERTICAL, 4)
    for ch, name, abbr in CHANNELS:
        rows.add(slider_row(ch, name, abbr))
    right.add(rows)

    # 底排：相对/绝对 + 两个重置
    foot = Gtk.Box.new(Gtk.Orientation.HORIZONTAL, 8)
    right.add(foot)

    rel = Gtk.RadioButton.new_with_label(None, _('相对'))
    abs_btn = Gtk.RadioButton.new_with_label_from_widget(rel, _('绝对'))
    rel.set_active(not st['absolute'])
    abs_btn.set_active(st['absolute'])
    foot.add(rel)
    foot.add(abs_btn)

    def on_mode(_b):
        st['absolute'] = abs_btn.get_active()
        schedule()

    rel.connect('toggled', on_mode)
    abs_btn.connect('toggled', on_mode)

    gap = Gtk.Box.new(Gtk.Orientation.HORIZONTAL, 0)
    gap.set_hexpand(True)
    foot.add(gap)

    def reset_group():
        for ch, _cn, _s in CHANNELS:
            st[cur['key']][ch] = 0.0
        sync['busy'] = True
        for ch, _cn, _s in CHANNELS:
            scales[ch].set_value(0)
            nums[ch].set_value(0)
        sync['busy'] = False
        update_status()
        chips.queue_draw()
        refresh(PREVIEW_EDGE, full=True)

    def reset_all():
        for key, _n, _c in RANGES:
            for ch, _cn, _s in CHANNELS:
                st[key][ch] = 0.0
        st['absolute'] = False
        rel.set_active(True)
        reset_group()

    b1 = Gtk.Button.new_with_label(_('重置这组'))
    ST.ghost(b1)
    b1.connect('clicked', lambda *_a: reset_group())
    foot.add(b1)

    b2 = Gtk.Button.new_with_label(_('全部重置'))
    ST.ghost(b2)
    b2.connect('clicked', lambda *_a: reset_all())
    foot.add(b2)

    # -- 联动 -----------------------------------------------------------------
    def update_status():
        n = sum(1 for ch, _cn, _s in CHANNELS
                if abs(st[cur['key']][ch]) > 1e-9)
        name = RANGE_NAME[cur['key']]
        cur_lbl.set_markup("<span size='large' weight='bold'>%s</span>"
                           % GLib.markup_escape_text(name))
        stat_lbl.set_text(_('未改动') if n == 0
                          else _('已改 %d 项') % n)

    def show_group():
        key = cur['key']
        sync['busy'] = True
        for ch, _cn, _s in CHANNELS:
            scales[ch].set_value(st[key][ch])
            nums[ch].set_value(st[key][ch])
        sync['busy'] = False
        abs_btn.set_active(bool(st['absolute']))
        rel.set_active(not st['absolute'])
        update_status()
        chips.queue_draw()

    def on_chip(_w, ev):
        if ev.button != 1:
            return False
        idx = _chip_hit(ev.x, ev.y)
        if idx is None:
            return False
        cur['key'] = RANGES[idx][0]
        show_group()
        return True

    chips.connect('button-press-event', on_chip)

    def refresh(edge=PREVIEW_EDGE, full=False):
        ctx['pending'] = False
        if full:
            ctx['upgrade'] = False
        # 无预览版：缩略图没有了，但主画布要跟着走（副本层上同步参数）
        live = ctx['live']
        if live is not None and live.get('layer') is not None:
            try:
                LC.sync(live, state_props(st))
            except Exception as exc:
                Gimp.message('cmyk live: %s' % exc)
                ctx['live'] = None
        if parea is None:      # 无预览版：连像素都不读
            return False
        try:
            w, h, rgba = preview_rgba(image, drawable, st, edge)
            ctx['pixbuf'] = _pixbuf(rgba, w, h)
        except Exception as exc:
            Gimp.message('selective color preview: %s' % exc)
            return False
        parea.queue_draw()
        return False

    ctx['refresh'] = refresh
    if compact:
        # 只在无预览版开实时：带预览版已有缩略图，再算一遍纯属浪费
        ctx['live'] = LC.attach(image, drawable, OP, lambda: state_props(st))
    ctx['text'] = lambda: format_state(st)
    ctx['state'] = st
    # 回归用的把手：改一个滑块，看另一边的数值框有没有跟着动
    ctx['set_val'] = set_val
    ctx['scales'] = scales
    ctx['nums'] = nums
    ctx['show_group'] = show_group

    show_group()
    def on_monitor_edge(new_full):
        if parea is None:
            return
        # 对话框被拖到另一块屏：重设画布尺寸并按新尺寸重出全尺寸预览
        pw, ph = _fit(drawable.get_width(), drawable.get_height(), new_full)
        parea.set_size_request(pw, ph)
        GLib.idle_add(lambda: refresh(new_full, full=True))

    if parea is not None:
        PG.FollowMonitor(dlg, 460, on_monitor_edge)
        GLib.idle_add(lambda: refresh(PREVIEW_EDGE, full=True))
    return dlg, ctx


def show_dialog(procedure, config, image, drawable, compact=False):
    dlg, ctx = build_dialog(procedure, config, image, drawable,
                            compact=compact)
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
    text = ctx['text']()
    st = ctx['state']
    dlg.destroy()
    if not ok:
        return False, None, None
    config.set_property('params', text)
    return True, text, st


# ---- 过程注册 ---------------------------------------------------------------

class SelectiveColorPlugin(Gimp.PlugIn):

    def do_set_i18n(self, procname):
        return True, 'gegl-color-ops', None

    def do_query_procedures(self):
        # 两个入口：带预览的照旧，另一个同参数但不跑缩略图
        return NPV.variants(PROC_NAME)

    def do_create_procedure(self, name):
        procedure = Gimp.ImageProcedure.new(
            self, name, Gimp.PDBProcType.PLUGIN, self.run, None)
        procedure.set_image_types('RGB*')
        procedure.set_sensitivity_mask(Gimp.ProcedureSensitivityMask.DRAWABLE)
        compact = NPV.is_nopreview(name)
        procedure.set_menu_label(NPV.label(_('可选颜色（UI）'), compact))
        procedure.set_documentation(
            _('Selective Color: nine ranges, each with its own C/M/Y/K'),
            _('Nine colour ranges (red, yellow, green, cyan, blue, magenta, '
              'white, neutral, black) each keep a separate C/M/Y/K set; all '
              'of them act at once. The dialog shows one range at a time, '
              'the way the classic editor does.'),
            name)
        procedure.set_attribution('SuperMrWang', 'SuperMrWang', '2026')

        procedure.add_string_argument(
            'params', _('Parameters'),
            _('Nine C/M/Y/K sets as "a 0|reds 0 0 0 0|yellows ...|blacks ..."; '
              'used only when the plug-in runs non-interactively.'),
            '', GObject.ParamFlags.READWRITE)

        out = Gimp.Choice.new()
        out.add(OUTPUT_FILTER, 0, _('Live filter (re-editable)'),
                _('Attach the result as a live filter: pixels stay untouched '
                  'and re-running the dialog reads the values back'))
        out.add(OUTPUT_REPLACE, 1, _('Bake into this layer'),
                _('Write the result into the layer pixels'))
        procedure.add_choice_argument(
            'output', _('Output'), _('Where the result goes'),
            out, OUTPUT_FILTER, GObject.ParamFlags.READWRITE)

        procedure.add_menu_path('<Image>/SuperMrWang/Color/Look')
        return procedure

    def run(self, procedure, run_mode, image, drawables, config, data):
        if image is None or not drawables:
            return procedure.new_return_values(
                Gimp.PDBStatusType.CALLING_ERROR,
                GLib.Error(_('No image or no layer selected')))
        drawable = drawables[0]
        try:
            if run_mode == Gimp.RunMode.INTERACTIVE:
                ok, text, st = show_dialog(
                    procedure, config, image, drawable,
                    compact=NPV.is_nopreview(procedure.get_name()))
                if not ok:
                    return procedure.new_return_values(
                        Gimp.PDBStatusType.CANCEL, None)
                output = config.get_property('output') or OUTPUT_FILTER
            else:
                text = config.get_property('params') or ''
                st = parse_state(text)
                output = config.get_property('output') or OUTPUT_FILTER
                if is_identity(st):
                    return procedure.new_return_values(
                        Gimp.PDBStatusType.SUCCESS, GLib.Error())

            apply_state(drawable, st, output)
            return procedure.new_return_values(
                Gimp.PDBStatusType.SUCCESS, GLib.Error())
        except Exception as exc:
            import traceback
            traceback.print_exc()
            Gimp.message('selective color: %s' % exc)
            return procedure.new_return_values(
                Gimp.PDBStatusType.EXECUTION_ERROR, GLib.Error(str(exc)))


if __name__ == '__main__':
    Gimp.main(SelectiveColorPlugin.__gtype__, _sys.argv)
