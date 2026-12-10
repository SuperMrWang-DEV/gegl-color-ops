#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""===========================================================================
 SuperMrWang · 分量色阶通用对话框（PS 版式）
 ---------------------------------------------------------------------------
 purpose   lb:lab-levels / lb:lch-levels / lb:hsl-levels / lb:hsb-levels /
           lb:hsi-levels / lb:hsy-levels / lb:cmyk-levels 这七支算子长得一模
           一样：N 个分量，每个分量五个参数（输入黑 / 输入白 / gamma / 输出黑
           / 输出白）。差别只在分量个数、标签、量程和「直方图数据从哪个色彩
           空间取」。所以对话框只写一份，各插件只交一份 spec。

           版式照 PS 的 Levels：Preset / Channel 两个下拉在顶部，Input Levels
           三个框压在直方图上，Output Levels 两个框压在渐变条上，改值靠拖直
           方图下面的三个三角和渐变条两端的三角——没有滑块。

 note      量程必须逐字段照抄算子的 value_range。GEGL 对超出 value_range 的
           属性是**整条丢弃、回默认值**，不是钳位：把 LAB 的 L 输入黑写成
           100（上限 95）会让整条滤镜参数失效，界面上看着改了、画面没动。

           直方图走 babl 的目标格式（buffer.get(fmt)），不拿 RGB 自己转：
           Lab 的 D50 白点、CMYK 的分色口径都在 babl 里，自己转必然对不上
           算子。HSI / HSY 没有 babl 格式，用 numpy 照 common/color-levels.h
           的公式算（余弦色相 / 六扇区 + Rec.601）。

 license   GPL-3.0-or-later，见工程根目录 LICENSE
 ==========================================================================="""

import math
import os
import sys

import gi
gi.require_version('Gimp', '3.0')
gi.require_version('Gegl', '0.4')
import cairo                                    # noqa: E402
from gi.repository import Gimp, GLib, GObject, Gegl    # noqa: E402

Gegl.init()

_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)
from lb_i18n import _            # noqa: E402
import lb_style as ST            # noqa: E402
import np_variant as NPV         # noqa: E402
import op_preview as OPV         # noqa: E402
import preview_geom as PG        # noqa: E402
import live_canvas as LC         # noqa: E402
import mask_io as MI             # noqa: E402

HIST_EDGE = 384        # 直方图最多读这么多像素的缩略
HIST_H = 152
OUT_H = 26
DEBOUNCE = 45
FULL_DELAY = 260

FIVE = ('in_black', 'in_white', 'gamma', 'out_black', 'out_white')
UI_IN = ('in_black', 'gamma', 'in_white')      # 直方图上方三个框，左→右
UI_OUT = ('out_black', 'out_white')

FIELD_LABEL = {
    'in_black': _("Input black"),
    'gamma': _("Input grey"),
    'in_white': _("Input white"),
    'out_black': _("Output black"),
    'out_white': _("Output white"),
}

# 属性名模板：所有七支算子都是 <prefix>_<key>
def attr(prefix, key):
    return '%s_%s' % (prefix, key)


# ---- spec 构造 ---------------------------------------------------------------

def linear(p, label, lo, hi, ramp='gray'):
    """一个线性分量：五个字段同一量程。"""
    rng = dict((k, (float(lo), float(hi))) for k in FIVE)
    rng['gamma'] = (0.1, 4.0)
    d = dict((k, float(lo)) for k in FIVE)
    d['in_white'] = float(hi)
    d['out_white'] = float(hi)
    d['gamma'] = 1.0
    return {'p': p, 'label': label, 'ramp': ramp, 'rng': rng, 'def': d}


def axis(p, label, ramp, lo=-128.0, hi=127.0):
    """Lab 的 a / b：输入黑上限 120、输入白下限 -120，与算子一致。"""
    rng = {'in_black': (lo, 120.0), 'in_white': (-120.0, hi),
           'gamma': (0.1, 4.0),
           'out_black': (lo, hi), 'out_white': (lo, hi)}
    d = {'in_black': lo, 'in_white': hi, 'gamma': 1.0,
         'out_black': lo, 'out_white': hi}
    return {'p': p, 'label': label, 'ramp': ramp, 'rng': rng, 'def': d}


def lightness_lab(p='L', label=None):
    """Lab 的 L：输入黑上限 95、输入白下限 5，照抄 value_range。"""
    label = label or _("Lightness")
    rng = {'in_black': (0.0, 95.0), 'in_white': (5.0, 100.0),
           'gamma': (0.1, 4.0),
           'out_black': (0.0, 100.0), 'out_white': (0.0, 100.0)}
    d = {'in_black': 0.0, 'in_white': 100.0, 'gamma': 1.0,
         'out_black': 0.0, 'out_white': 100.0}
    return {'p': p, 'label': label, 'ramp': 'gray', 'rng': rng, 'def': d}


# ---- 直方图 ----------------------------------------------------------------

# babl 格式 + 从 babl 单位到属性单位的系数
_FMT = {
    'lab': ('CIE Lab alpha float', (1.0, 1.0, 1.0)),
    'lch': ('CIE LCH(ab) alpha float', (1.0, 1.0, 1.0)),
    'hsl': ('HSLA float', (360.0, 100.0, 100.0)),
    'hsv': ('HSVA float', (360.0, 100.0, 100.0)),
    'cmyk': ('CMYK float', (100.0, 100.0, 100.0, 100.0)),
}


def _bins(vals, lo, hi):
    import numpy as np
    return np.histogram(vals, bins=256, range=(lo, hi))[0].tolist()


def _hist_babl(data, w, h, scale, spec):
    import numpy as np
    arr = np.frombuffer(data, dtype='<f4')
    n = max(1, len(arr) // (w * h))
    arr = arr.reshape(h * w, n)
    out = {}
    for i, c in enumerate(spec['comps']):
        if i >= n:                     # 通道用完了（CMYK 没有 alpha，四个都要）
            break
        lo, hi = c['rng']['in_black']
        out[c['p']] = _bins(arr[:, i] * scale[i], lo, hi)
    return out


def _hsy_hue(r, g, b, mx, c):
    import numpy as np
    safe = np.maximum(c, 1e-9)
    h = np.where(mx == r, 60.0 * np.mod((g - b) / safe, 6.0),
                 np.where(mx == g, 60.0 * ((b - r) / safe + 2.0),
                          60.0 * ((r - g) / safe + 4.0)))
    h = np.mod(h, 360.0)
    return np.where(c > 1e-9, h, 0.0)


def _hist_polar(drawable, space, spec):
    """HSI / HSY 没有 babl 格式，照 color-levels.h 的公式从 RGB 算。"""
    import numpy as np
    w, h, data = MI.read_drawable_rgba(drawable, HIST_EDGE)
    a = (np.frombuffer(data, dtype=np.uint8).reshape(-1, 4)[:, :3]
         .astype(np.float32) / 255.0)
    r, g, b = a[:, 0], a[:, 1], a[:, 2]
    mx = np.max(a, axis=1)
    mn = np.min(a, axis=1)
    c = mx - mn
    with np.errstate(divide='ignore', invalid='ignore'):
        if space == 'hsi':
            ii = (r + g + b) / 3.0
            sat = np.where(ii > 1e-9, 1.0 - mn / np.maximum(ii, 1e-9), 0.0)
            num = 0.5 * ((r - g) + (r - b))
            den = np.sqrt((r - g) ** 2 + (r - b) * (g - b))
            ratio = np.divide(num, den, out=np.zeros_like(num), where=den > 1e-9)
            theta = np.degrees(np.arccos(np.clip(ratio, -1.0, 1.0)))
            hue = np.where(b <= g, theta, 360.0 - theta)
            hue = np.where(c > 1e-9, hue, 0.0)
            comps = {'H': hue, 'S': sat * 100.0, 'I': ii * 100.0}
        else:
            luma = np.clip(0.30 * r + 0.59 * g + 0.11 * b, 0.0, 1.0)
            comps = {'H': _hsy_hue(r, g, b, mx, c),
                     'S': np.clip(c, 0.0, 1.0) * 100.0,
                     'Y': luma * 100.0}
    out = {}
    for comp in spec['comps']:
        vals = comps.get(comp['p'])
        if vals is None:
            continue
        lo, hi = comp['rng']['in_black']
        out[comp['p']] = _bins(vals, lo, hi)
    return out


def read_hist(spec, drawable):
    space = spec['hist']
    try:
        if space in ('hsi', 'hsy'):
            return _hist_polar(drawable, space, spec)
        fmt, scale = _FMT[space]
        w, h, data = MI.read_drawable_format(drawable, fmt, HIST_EDGE)
        return _hist_babl(data, w, h, scale, spec)
    except Exception as exc:
        Gimp.message("%s histogram: %s" % (spec['op'], exc))
        return None


def auto_endpoints(bins, lo, hi, low_pct=0.005, high_pct=0.995):
    """按百分点给黑白场：0.5% / 99.5%，和经典编辑器的 Auto 同义。"""
    total = sum(bins)
    if total <= 0:
        return lo, hi
    span = float(hi - lo)

    def at(frac):
        need = total * frac
        acc = 0
        for i, c in enumerate(bins):
            acc += c
            if acc >= need:
                return lo + span * i / 255.0
        return hi

    a, b = at(low_pct), at(high_pct)
    if b <= a:
        return lo, hi
    return a, b


# ---- 手柄换算 ---------------------------------------------------------------

def mid_of(ib, iw, gamma):
    if iw - ib < 1e-6:
        return ib
    return ib + (iw - ib) * (0.5 ** max(0.1, min(4.0, gamma)))


def gamma_from_mid(mid, ib, iw):
    if iw - ib < 1e-6:
        return 1.0
    r = max(0.02, min(0.98, (mid - ib) / (iw - ib)))
    return max(0.1, min(4.0, -math.log(r) / math.log(2.0)))


# ---- 预设 ------------------------------------------------------------------

def presets_for(comp):
    """按这个分量的量程给一套预设。Default 复位全部分量，其余只改当前。"""
    rng = comp['rng']
    d = comp['def']

    def frac(key, f):
        a, b = rng[key]
        return a + (b - a) * f

    def base(**kw):
        p = dict(d)
        p.update(kw)
        return p

    return [
        # Default 给的是实值：match_preset 靠值认条目，第三项留 None 的话
        # 下拉永远显示 Custom。apply_preset 里另有「Default 复位全部分量」
        # 的特判，不靠这张表。
        ('default', _("Default"), dict(d)),
        ('lighten', _("Lighten Midtones"), base(gamma=1.2)),
        ('darken', _("Darken Midtones"), base(gamma=0.85)),
        ('contrast', _("More Contrast"),
         base(in_black=frac('in_black', 0.025),
              in_white=frac('in_white', 0.975))),
        ('strong', _("Strong Contrast"),
         base(in_black=frac('in_black', 0.08),
              in_white=frac('in_white', 0.92))),
        ('fade', _("Faded Film"),
         base(out_black=frac('out_black', 0.11),
              out_white=frac('out_white', 0.89))),
        ('custom', _("Custom"), None),
    ]


def match_preset(presets, vals):
    r = [round(float(v), 2) for v in vals]
    for nick, _lab, v in presets:
        if v and [round(float(v[k]), 2) for k in FIVE] == r:
            return nick
    return 'custom'


# ---- 状态 ------------------------------------------------------------------

def default_state(spec):
    return dict((c['p'], dict(c['def'])) for c in spec['comps'])


def state_from_args(spec, config):
    st = default_state(spec)
    for c in spec['comps']:
        for k in FIVE:
            lo, hi = c['rng'][k]
            try:
                v = float(config.get_property(attr(c['p'], k)))
                st[c['p']][k] = max(lo, min(hi, v))
            except Exception:
                pass
    return st


def props_of(spec, st):
    """所有分量的五个字段一次给全——缺一个，滤镜就沿用默认值。"""
    p = {}
    for c in spec['comps']:
        for k in FIVE:
            p[attr(c['p'], k)] = float(st[c['p']][k])
    return p


def apply_preset(spec, st, nick, prefix=None):
    if nick in (None, 'custom'):
        return False
    if nick == 'default':
        for c in spec['comps']:
            st[c['p']] = dict(c['def'])
        return True
    for c in spec['comps']:
        if c['p'] != prefix:
            continue
        for item in presets_for(c):
            if item[0] == nick and item[2]:
                st[c['p']].update(item[2])
                return True
    return False


# ---- 应用 ------------------------------------------------------------------

def apply_state(spec, image, drawable, st):
    if drawable is None:
        raise RuntimeError(_("Nothing to work on: no drawable."))
    if drawable.is_group():
        raise RuntimeError(
            _("A layer group has no pixels of its own; pick a raster layer or "
              "its mask."))

    props = props_of(spec, st)
    image.undo_group_start()
    try:
        if isinstance(drawable, Gimp.Layer):
            filt = LC.find_filter(drawable, spec['op'])
            fresh = filt is None
            if fresh:
                filt = Gimp.DrawableFilter.new(drawable, spec['op'],
                                               spec['title'])
            cfg = filt.get_config()
            for k, v in props.items():
                cfg.set_property(k, v)
            filt.update()
            if fresh:
                drawable.append_filter(filt)
        else:
            OPV.bake(drawable, spec['op'], props)
        try:
            image.set_selected_layers([drawable])
        except Exception:
            pass
    finally:
        image.undo_group_end()
    Gimp.displays_flush()


# ---- 渐变条配色 -------------------------------------------------------------

def _lerp3(a, b, t):
    return (a[0] + (b[0] - a[0]) * t,
            a[1] + (b[1] - a[1]) * t,
            a[2] + (b[2] - a[2]) * t)


def ramp_rgb(ramp, t, hue=0.0):
    t = max(0.0, min(1.0, float(t)))
    if ramp == 'hue':
        return _hsv(t * 360.0, 1.0, 1.0)
    if ramp == 'a':
        if t < 0.5:
            return _lerp3((0.20, 0.66, 0.24), (0.52, 0.52, 0.52), t * 2.0)
        return _lerp3((0.52, 0.52, 0.52), (0.90, 0.30, 0.90), (t - 0.5) * 2.0)
    if ramp == 'b':
        if t < 0.5:
            return _lerp3((0.22, 0.40, 0.90), (0.52, 0.52, 0.52), t * 2.0)
        return _lerp3((0.52, 0.52, 0.52), (0.94, 0.88, 0.22), (t - 0.5) * 2.0)
    if ramp == 'sat':
        return _lerp3((0.55, 0.55, 0.55), _hsv(hue, 1.0, 0.92), t)
    if ramp == 'cyan':
        return _lerp3((1.0, 1.0, 1.0), (0.0, 0.72, 0.90), t)
    if ramp == 'magenta':
        return _lerp3((1.0, 1.0, 1.0), (0.90, 0.16, 0.60), t)
    if ramp == 'yellow':
        return _lerp3((1.0, 1.0, 1.0), (0.96, 0.84, 0.10), t)
    if ramp == 'ink':
        return _lerp3((1.0, 1.0, 1.0), (0.09, 0.09, 0.10), t)
    return (t, t, t)


def _hsv(h, s, v):
    h = h % 360.0 / 60.0
    i = int(h) % 6
    f = h - int(h)
    p, q, u = v * (1 - s), v * (1 - s * f), v * (1 - s * (1 - f))
    return [(v, u, p), (q, v, p), (p, v, u),
            (p, q, v), (u, p, v), (v, p, q)][i]


# ---- 对话框 ----------------------------------------------------------------

def build_dialog(spec, image, drawable, st0, compact=False):
    gi.require_version('Gtk', '3.0')
    gi.require_version('Gdk', '3.0')
    from gi.repository import Gtk, Gdk, GdkPixbuf

    st = default_state(spec)
    for c in spec['comps']:
        st[c['p']].update(dict(st0.get(c['p'], c['def'])))
    ST.install_css()

    comps = spec['comps']
    title = spec['title']

    dlg = Gtk.Dialog.new()
    dlg.set_title(NPV.title(title, compact))
    dlg.add_button(_("_Cancel"), Gtk.ResponseType.CANCEL)
    dlg.add_button(_("_Apply"), Gtk.ResponseType.OK)
    dlg.set_default_response(Gtk.ResponseType.OK)
    dlg.set_resizable(False)
    dlg.get_style_context().add_class('lb-dialog')
    ST._style_action_buttons(dlg)

    outer = Gtk.Box.new(Gtk.Orientation.VERTICAL, 12)
    outer.set_border_width(16)
    dlg.get_content_area().add(outer)

    body = Gtk.Box.new(Gtk.Orientation.HORIZONTAL, 12)
    outer.add(body)

    # -- 左：预览 -------------------------------------------------------------
    parea = None
    left_head = None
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
        edge = PG.edge(440)
        pw, ph = OPV.fit(drawable.get_width(), drawable.get_height(), edge)
        parea.set_size_request(pw, ph)
        parea.set_valign(Gtk.Align.CENTER)
        left.add(parea)

        note = ST.label(_('The histogram shows the current component. Auto sets '
                          'the black and white points at the 0.5% and 99.5% '
                          'marks.'), dim=True)
        note.set_line_wrap(True)
        note.set_max_width_chars(30)
        note.set_valign(Gtk.Align.END)
        left.add(note)
        body.add(left)

    ctx = {'pixbuf': None, 'pending': False, 'upgrade': False,
           'parea': parea, 'compact': bool(compact), 'live': None,
           'group': comps[0]['p'], 'hist': None, 'spec': spec}

    pv = (OPV.OpPreview(image, drawable, spec['op'], PG.edge(440))
          if (not compact and OPV.previewable(drawable)) else None)
    cmp = (OPV.SplitCompare(pv, lambda: ctx['pixbuf'],
                            labels=(_('原图'), _('效果')))
           if pv is not None else None)
    if cmp is not None and left_head is not None:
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
    right = ST.card(10)
    right.set_hexpand(True)
    body.add(right)

    nums = {}
    drag = {'in': None, 'out': None, 'hot': None}

    def comp_of(prefix):
        for c in comps:
            if c['p'] == prefix:
                return c
        return comps[0]

    def lab_row(text):
        b = Gtk.Box.new(Gtk.Orientation.HORIZONTAL, 6)
        lab = Gtk.Label.new(text)
        lab.set_xalign(0.0)
        lab.set_size_request(84, -1)
        b.add(lab)
        return b

    def make_presets(prefix):
        return presets_for(comp_of(prefix))

    # 1) Preset
    prow = lab_row(_("Preset"))
    combo_preset = Gtk.ComboBoxText.new()
    combo_preset.set_hexpand(True)
    prow.add(combo_preset)
    right.add(prow)

    # 2) Channel（分量）
    crow = lab_row(_("Channel"))
    combo_ch = Gtk.ComboBoxText.new()
    combo_ch.set_hexpand(True)
    for c in comps:
        combo_ch.append(c['p'], c['label'])
    combo_ch.set_active_id(comps[0]['p'])
    crow.add(combo_ch)
    right.add(crow)

    # 3) Input Levels：黑 / 灰 / 白
    irow = lab_row(_("Input Levels"))
    for key in UI_IN:
        lo, hi = comp_of(ctx['group'])['rng'][key]
        f = ST.num(lo, hi, 0.01 if key == 'gamma' else 1.0,
                   st[ctx['group']][key], 6 if key == 'gamma' else 5)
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
    def draw_hist(w, cr):
        aw, ah = w.get_allocated_width(), w.get_allocated_height()
        cr.set_source_rgb(0.12, 0.12, 0.13)
        cr.rectangle(0, 0, aw, ah)
        cr.fill()

        g = ctx['group']
        comp = comp_of(g)
        hist = ctx['hist']
        bins = (hist or {}).get(g) or []
        peak = max(bins) if bins else 0
        if peak > 0:
            cur0 = st[g]
            hue0 = 0.0
            for c in comps:
                if c['ramp'] == 'hue':
                    hue0 = cur0.get(c['p'], 0.0)
                    break
            bw = aw / 256.0
            base = ah - 1
            ramp = comp['ramp']
            if ramp == 'gray':
                cr.set_source_rgba(0.78, 0.78, 0.80, 0.85)
            for i, c in enumerate(bins):
                h = (float(c) / peak) ** 0.5 * (ah - 16)
                if h < 0.6:
                    continue
                cr.rectangle(i * bw, base - h, max(bw, 1.0), h)
                if ramp != 'gray':
                    # 每根柱子按自己的位置取色：H 是彩虹，a/b 是绿→品红、
                    # 蓝→黄，CMYK 是白→墨，一眼能看出分布落在哪个色区。
                    # 必须逐柱 fill——cairo 一次 fill 只用最后一个 source，
                    # 攒完路径再 fill 会把整片刷成同一色。
                    r, gg, b = ramp_rgb(ramp, i / 255.0, hue0)
                    cr.set_source_rgba(r, gg, b, 0.85)
                    cr.fill()
            if ramp == 'gray':
                cr.fill()

        cur = st[g]
        lo, hi = comp['rng']['in_black']
        span = float(hi - lo) or 1.0
        ib, iw = cur['in_black'], cur['in_white']
        mid = mid_of(ib, iw, cur['gamma'])

        def x_of(v):
            return max(0.0, min(1.0, (v - lo) / span)) * aw

        for x, col, dash in ((x_of(ib), (0.95, 0.95, 0.95), False),
                             (x_of(mid), (0.70, 0.70, 0.72), True),
                             (x_of(iw), (0.95, 0.95, 0.95), False)):
            cr.set_source_rgba(*col, 0.9 if not dash else 0.7)
            cr.set_line_width(1.0)
            if dash:
                cr.set_dash([3, 3])
            cr.move_to(x + 0.5, 0)
            cr.line_to(x + 0.5, ah)
            cr.stroke()
            cr.set_dash([])

        def handle(x, fill, edge, hot=False):
            hh, hw = (12 if hot else 10), 6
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
        handle(x_of(ib), (0.06, 0.06, 0.07), (0.95, 0.95, 0.95),
               hot == 'in_black')
        handle(x_of(mid), (0.55, 0.55, 0.57), (0.20, 0.20, 0.22),
               hot == 'gamma')
        handle(x_of(iw), (0.96, 0.96, 0.96), (0.10, 0.10, 0.12),
               hot == 'in_white')

        cr.set_source_rgba(1, 1, 1, 0.16)
        cr.set_line_width(1)
        cr.rectangle(0.5, 0.5, aw - 1, ah - 1)
        cr.stroke()
        return False

    harea.connect('draw', draw_hist)
    harea.connect('size-allocate', lambda *_a: harea.queue_draw())

    sync = {'busy': False}

    def update_combo():
        sync['busy'] = True
        presets = make_presets(ctx['group'])
        if not combo_preset.get_model() or combo_preset.get_active_id() is None:
            for nick, lab, _v in presets:
                combo_preset.append(nick, lab)
        vals = [st[ctx['group']][k] for k in FIVE]
        combo_preset.set_active_id(match_preset(presets, vals))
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

    def set_val(key, val, src=None):
        comp = comp_of(ctx['group'])
        lo, hi = comp['rng'][key]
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

    # 4) Output Levels
    orow = lab_row(_("Output Levels"))
    for key in UI_OUT:
        lo, hi = comp_of(ctx['group'])['rng'][key]
        f = ST.num(lo, hi, 1.0, st[ctx['group']][key], 5)
        nums[key] = f
        if key == 'out_black':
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

    def draw_out(w, cr):
        aw, ah = w.get_allocated_width(), w.get_allocated_height()
        bar_h = max(6, ah - 12)
        cr.set_source_rgb(0.12, 0.12, 0.13)
        cr.rectangle(0, 0, aw, ah)
        cr.fill()

        comp = comp_of(ctx['group'])
        cur = st[ctx['group']]
        hue = 0.0
        for c in comps:
            if c['ramp'] == 'hue':
                hue = cur.get(c['p'], 0.0)
                break
        steps = 96
        bw = aw / float(steps)
        for i in range(steps):
            r, g, b = ramp_rgb(comp['ramp'], (i + 0.5) / steps, hue)
            cr.set_source_rgb(r, g, b)
            cr.rectangle(i * bw, 0, bw + 1, bar_h)
            cr.fill()

        lo, hi = comp['rng']['out_black']
        span = float(hi - lo) or 1.0

        def x_of(v):
            return max(0.0, min(1.0, (v - lo) / span)) * aw

        def tri(v, fill, edge, is_hot):
            x = x_of(v)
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

        hot = drag['hot']
        tri(cur['out_black'], (0.06, 0.06, 0.07), (0.95, 0.95, 0.95),
            hot == 'out_black')
        tri(cur['out_white'], (0.96, 0.96, 0.96), (0.10, 0.10, 0.12),
            hot == 'out_white')

        cr.set_source_rgba(1, 1, 1, 0.16)
        cr.set_line_width(1)
        cr.rectangle(0.5, 0.5, aw - 1, bar_h - 1)
        cr.stroke()
        return False

    # -- 手柄拖动 -------------------------------------------------------------
    def x_of_value(v, w, key):
        comp = comp_of(ctx['group'])
        lo, hi = comp['rng'][key]
        aw = max(1, w.get_allocated_width())
        return max(0.0, min(1.0, (v - lo) / float(hi - lo or 1))) * aw

    def value_at(w, x, key):
        comp = comp_of(ctx['group'])
        lo, hi = comp['rng'][key]
        aw = max(1, w.get_allocated_width())
        return lo + max(0.0, min(1.0, x / float(aw))) * (hi - lo)

    def in_handles():
        cur = st[ctx['group']]
        return (('in_black', cur['in_black']),
                ('gamma', mid_of(cur['in_black'], cur['in_white'],
                                 cur['gamma'])),
                ('in_white', cur['in_white']))

    def out_handles():
        cur = st[ctx['group']]
        return (('out_black', cur['out_black']),
                ('out_white', cur['out_white']))

    def nearest(handles, w, x, key):
        best, bd = None, 1e9
        for k, v in handles:
            d = abs(x_of_value(v, w, key) - x)
            if d < bd:
                best, bd = k, d
        return best, bd

    def apply_in(w, key, x):
        v = value_at(w, x, 'in_black')
        cur = st[ctx['group']]
        if key == 'in_black':
            set_val('in_black', min(v, cur['in_white'] - 1.0))
        elif key == 'in_white':
            set_val('in_white', max(v, cur['in_black'] + 1.0))
        else:
            set_val('gamma', gamma_from_mid(v, cur['in_black'],
                                            cur['in_white']))

    def set_hot(key):
        if key != drag['hot']:
            drag['hot'] = key
            harea.queue_draw()
            oarea.queue_draw()

    def on_hist_press(w, ev):
        if ev.button != 1:
            return False
        key, _d = nearest(in_handles(), w, ev.x, 'in_black')
        drag['in'] = key
        apply_in(w, key, ev.x)
        return True

    def on_hist_motion(w, ev):
        if drag['in'] is not None:
            apply_in(w, drag['in'], ev.x)
            return True
        key, d = nearest(in_handles(), w, ev.x, 'in_black')
        set_hot(key if d <= 10 else None)
        return False

    def on_hist_release(_w, _ev):
        if drag['in'] is not None:
            drag['in'] = None
            full_later()
            return True
        return False

    def on_out_press(w, ev):
        if ev.button != 1:
            return False
        key, _d = nearest(out_handles(), w, ev.x, 'out_black')
        drag['out'] = key
        set_val(key, value_at(w, ev.x, 'out_black'))
        return True

    def on_out_motion(w, ev):
        if drag['out'] is not None:
            set_val(drag['out'], value_at(w, ev.x, 'out_black'))
            return True
        key, d = nearest(out_handles(), w, ev.x, 'out_black')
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

    # -- 自动 / 复位 ----------------------------------------------------------
    brow = Gtk.Box.new(Gtk.Orientation.HORIZONTAL, 8)
    btn_auto = Gtk.Button.new_with_label(_("Auto"))
    btn_auto.set_tooltip_text(
        _("Set the black and white points at the 0.5% and 99.5% marks of this "
          "component."))
    brow.add(btn_auto)
    btn_reset = Gtk.Button.new_with_label(_("Reset"))
    brow.add(btn_reset)
    fill_sp = Gtk.Box.new(Gtk.Orientation.HORIZONTAL, 0)
    fill_sp.set_hexpand(True)
    brow.add(fill_sp)
    right.add(brow)

    def push_group():
        comp = comp_of(ctx['group'])
        cur = st[ctx['group']]
        sync['busy'] = True
        for key in FIVE:
            lo, hi = comp['rng'][key]
            v = max(lo, min(hi, float(cur[key])))
            if key in nums:
                # 量程随分量变：换到 a/b 时框的范围要先换，再灌值
                try:
                    nums[key]._lo, nums[key]._hi = float(lo), float(hi)
                except Exception:
                    pass
                nums[key].set_value(v)
        sync['busy'] = False
        update_combo()
        harea.queue_draw()
        oarea.queue_draw()

    def on_channel(_c):
        ctx['group'] = combo_ch.get_active_id() or comps[0]['p']
        push_group()
        schedule()

    def on_preset(_c):
        if sync['busy']:
            return
        key = combo_preset.get_active_id()
        if not key or key == 'custom':
            return
        if apply_preset(spec, st, key, ctx['group']):
            push_group()
            schedule()
            full_later()

    def on_auto(_b):
        hist = ctx['hist']
        if not hist:
            return
        comp = comp_of(ctx['group'])
        lo, hi = comp['rng']['in_black']
        a, b = auto_endpoints(hist.get(ctx['group']) or [], lo, hi)
        st[ctx['group']]['in_black'] = a
        st[ctx['group']]['in_white'] = b
        st[ctx['group']]['gamma'] = 1.0
        push_group()
        schedule()
        full_later()

    def on_reset(_b):
        if len(comps) == 1 or ctx['group'] == comps[0]['p']:
            for c in comps:
                st[c['p']] = dict(c['def'])
        else:
            st[ctx['group']] = dict(comp_of(ctx['group'])['def'])
        push_group()
        schedule()
        full_later()

    combo_ch.connect('changed', on_channel)
    combo_preset.connect('changed', on_preset)
    btn_auto.connect('clicked', on_auto)
    btn_reset.connect('clicked', on_reset)

    ctx['set_val'] = set_val
    ctx['state'] = st
    ctx['combo_ch'] = combo_ch
    ctx['combo_preset'] = combo_preset
    ctx['harea'] = harea
    ctx['oarea'] = oarea
    ctx['nums'] = nums
    ctx['drag'] = drag
    ctx['apply_in'] = apply_in
    ctx['nearest_in'] = lambda x: nearest(in_handles(), harea, x,
                                          'in_black')[0]
    ctx['nearest_out'] = lambda x: nearest(out_handles(), oarea, x,
                                           'out_black')[0]

    # -- 预览刷新 -------------------------------------------------------------
    def refresh(full=False):
        ctx['pending'] = False
        if full:
            ctx['upgrade'] = False
        live = ctx['live']
        if live is not None and live.get('layer') is not None:
            try:
                LC.sync(live, props_of(spec, st))
            except Exception as exc:
                Gimp.message('%s live: %s' % (spec['op'], exc))
                ctx['live'] = None
        if pv is None:
            return False
        try:
            w, h, rgba = pv.render(props_of(spec, st))
            ctx['pixbuf'] = OPV.pixbuf(rgba, w, h)
        except Exception as exc:
            Gimp.message('%s preview: %s' % (spec['op'], exc))
            return False
        parea.queue_draw()
        return False

    ctx['refresh'] = refresh
    if compact:
        ctx['live'] = LC.attach(image, drawable, spec['op'],
                                lambda: props_of(spec, st))

    def on_monitor_edge(new_full):
        if parea is None:
            return
        pw, ph = OPV.fit(drawable.get_width(), drawable.get_height(), new_full)
        parea.set_size_request(pw, ph)
        if pv is not None:
            pv.edge = new_full
            pv.buffer = None
        GLib.idle_add(lambda: refresh(full=True))

    if parea is not None:
        PG.FollowMonitor(dlg, 440, on_monitor_edge)

    ctx['hist'] = read_hist(spec, drawable)
    # 预设下拉的条目按第一个分量建一次，换分量时只换选中项
    for nick, lab, _v in make_presets(comps[0]['p']):
        combo_preset.append(nick, lab)
    push_group()
    if parea is not None:
        GLib.idle_add(lambda: refresh(full=True))
    harea.queue_draw()
    return dlg, ctx


def show_dialog(spec, procedure, image, drawable, st0, compact=False):
    dlg, ctx = build_dialog(spec, image, drawable, st0, compact=compact)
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
        LC.end(ctx.get('live'))
        ctx['live'] = None
    st = ctx['state']
    dlg.destroy()
    return ok, st


# ---- 插件基类 ---------------------------------------------------------------

class LevelsBase(Gimp.PlugIn):
    """七支插件共用：子类只给 SPEC。"""

    SPEC = None

    def do_set_i18n(self, procname):
        return True, 'gegl-color-ops', None

    def do_query_procedures(self):
        return NPV.variants(self.SPEC['proc'])

    def do_create_procedure(self, name):
        spec = self.SPEC
        procedure = Gimp.ImageProcedure.new(
            self, name, Gimp.PDBProcType.PLUGIN, self.run, None)
        procedure.set_image_types("RGB*, GRAY*")
        procedure.set_sensitivity_mask(Gimp.ProcedureSensitivityMask.DRAWABLE |
                                       Gimp.ProcedureSensitivityMask.DRAWABLES)
        procedure.set_attribution("SuperMrWang", "SuperMrWang", "2026")

        compact = NPV.is_nopreview(name)
        procedure.set_menu_label(NPV.label(spec['menu'], compact))
        procedure.add_menu_path("<Image>/SuperMrWang/Color/Grade")
        procedure.add_menu_path("<Layers>/SuperMrWang/Color/Grade")

        procedure.set_documentation(spec['doc'], spec['blurb'], name)

        preset = Gimp.Choice.new()
        for i, (nick, lab, _v) in enumerate(presets_for(spec['comps'][0])):
            preset.add(nick, i, lab, lab)
        procedure.add_choice_argument(
            "preset", _("Preset"),
            _("A named starting point for the current component. 'Custom' "
              "keeps the values below; 'Default' resets every component."),
            preset, 'custom', GObject.ParamFlags.READWRITE)

        for c in spec['comps']:
            for k in FIVE:
                lo, hi = c['rng'][k]
                procedure.add_double_argument(
                    attr(c['p'], k), "%s / %s" % (c['label'], FIELD_LABEL[k]),
                    _("Levels for the %s component.") % c['label'],
                    lo, hi, c['def'][k], GObject.ParamFlags.READWRITE)
        return procedure

    def run(self, procedure, run_mode, image, drawables, config, data):
        spec = self.SPEC
        if image is None or not drawables:
            return procedure.new_return_values(
                Gimp.PDBStatusType.CALLING_ERROR,
                GLib.Error(_("Select a layer or one of its masks.")))

        st = state_from_args(spec, config)
        if run_mode == Gimp.RunMode.INTERACTIVE:
            ok, st = show_dialog(spec, procedure, image, drawables[0], st,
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
            apply_preset(spec, st, key, spec['comps'][0]['p'])

        try:
            apply_state(spec, image, drawables[0], st)
            return procedure.new_return_values(
                Gimp.PDBStatusType.SUCCESS, GLib.Error())
        except Exception as exc:
            Gimp.message("%s: %s" % (spec['op'], exc))
            return procedure.new_return_values(
                Gimp.PDBStatusType.EXECUTION_ERROR, GLib.Error(str(exc)))
