#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""===========================================================================
 SuperMrWang · HSL 八段色相 —— GIMP 3 Python 插件
 ---------------------------------------------------------------------------
 purpose   给「RAW 编辑器风格」的 HSL 面板补一层界面：红、橙、黄、绿、青、
           蓝、紫、洋红八个色相段，每段各自调 色相 / 饱和度 / 明度，段间由
           羽化平滑过渡，低于饱和度下限的灰像素不参与。
           算子 lb:hsl-bands 本来就有 24 个调整值 + 两个全局参数，但自动
           参数框会把 26 个属性一次全摊开，纵向是原版面板的好几倍。这里
           一次只看一段、三个滑块，加一条会跟着变的色相带。
           A dialog for the RAW-editor style HSL panel: eight hue bands (red,
           orange, yellow, green, cyan, blue, purple, magenta), each with its
           own hue / saturation / luminance shift, feathered across band
           edges, with a saturation floor that leaves greys alone.

 menu      SuperMrWang → Color/Hue → HSL 8 Bands → HSL 8 Bands（UI）…

 usage     选一个栅格图层 → 菜单项。顶部八个色块挑一段（改过的那格右上角
           有个小点），下面三个滑块：色相、饱和度、明度，都是 −100…+100。
           中间色相带：上带原色相，下带是当前参数算出来的结果，段间羽化越
           大，下带过渡越软；选中的那段在缝隙里有一条横杠标出范围。
           底下「全局」两个滑块：羽化（段间过渡宽度）与饱和度下限（灰像素
           跳过阈值）。结果挂成可重新编辑的实时滤镜，重开对话框读回上次的
           数值；打开期间主画布跟着实时变。

 note     1. 八段同时叠加：切段只影响你正在改的那一段，别的段只要非零就
              一直在起作用。
           2. 算法按 8bit sRGB 伽马域推导，算子用感知格式（R~G~B~A float）；
              色相带下带用与算子同一套 HSV 公式逐点算，不是近似。
           3. 回归：tools/check_hsl_bands_ui.py 守着「全零必须逐字节等于原图」
              「三个滑块与数值框双向同步」「切段不丢值」「色相带取样与算子
              同源（真像素对拍）」「重开读回」这几条。

 license   GPL-3.0-or-later，见工程根目录 LICENSE
 ==========================================================================="""

import os as _os
import sys as _sys

import gi
gi.require_version('Gimp', '3.0')
from gi.repository import Gimp, GLib, GObject

import cairo                                    # noqa: E402  自绘色块与色相带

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
import live_canvas as LC    # noqa: E402  主画布跟着滑块实时变


# ---- 常量 -------------------------------------------------------------------

OP = 'lb:hsl-bands'
PROC_NAME = 'lb-plugin-hsl-bands'

# 顺序与算子、与 RAW 编辑器的八色面板一致。色块颜色只给选择器上色用。
BANDS = [
    ('red',     '红',   '#C8443F'),
    ('orange',  '橙',   '#D97A2B'),
    ('yellow',  '黄',   '#C9A227'),
    ('green',   '绿',   '#3E8F5B'),
    ('cyan',    '青',   '#2C8E9C'),
    ('blue',    '蓝',   '#3A66B8'),
    ('purple',  '紫',   '#7A4FB5'),
    ('magenta', '洋红', '#A44BA8'),
]
BAND_KEYS = [key for key, _n, _c in BANDS]
BAND_NAME = {key: name for key, name, _c in BANDS}

# 色相段区间（H 取 0…1），与 ops/hsl-bands/hsl-bands.c 的 ranges[] 逐字一致。
# 红色跨 0；紫 / 洋红由原紫段 0.78–0.92 对半拆开。
BAND_RANGE = {
    'red':     (0.92, 0.08),
    'orange':  (0.08, 0.18),
    'yellow':  (0.18, 0.28),
    'green':   (0.28, 0.48),
    'cyan':    (0.48, 0.62),
    'blue':    (0.62, 0.78),
    'purple':  (0.78, 0.85),
    'magenta': (0.85, 0.92),
}


def _band_centre(key):
    """色相段中心（H 0…1）。跨 0 的红色取 0。"""
    start, end = BAND_RANGE[key]
    if start > end:
        return ((start + end + 1.0) * 0.5) % 1.0
    return (start + end) * 0.5


BAND_CENTRE = {key: _band_centre(key) for key in BAND_KEYS}

# 三个滑块：属性后缀、界面名、单位、界面跨度。
# 算子侧三个值本来就是 −100…100，界面直接沿用，不做换算。
CHANNELS = [
    ('hue', '色相',   '',  100),
    ('sat', '饱和度', '%', 100),
    ('lum', '明度',   '%', 100),
]
SPANS = {ch: span for ch, _n, _u, span in CHANNELS}

# 全局参数：状态键 = GEGL 属性名
FEATHER = 'hue_feather'
SATMIN = 'saturation_min'
FEATHER_MAX = 50.0
SATMIN_MAX = 100.0
FEATHER_DEFAULT = 12.0
GLOBALS = [
    (FEATHER, '羽化',     '',  FEATHER_MAX),
    (SATMIN,  '饱和度下限', '%', SATMIN_MAX),
]

OUTPUT_FILTER = 'filter'
OUTPUT_REPLACE = 'replace'

DRAG_DEBOUNCE = 45     # 拖动时的合并间隔（ms）
FULL_DELAY = 220       # 停手多久后补一张全尺寸

ROW_W = 340            # 右栏自绘画布宽度（选择器与色相带同宽）
CHIP_H = 44
CHIP_PAD = 4
CHIP_GAP = 4
CHIP_R = 7

BAND_H = 48            # 两条色带 + 顶部刻度 + 选中段范围横杠
BAND_TAG = 8           # 色相带顶部刻度区高度
BAR_H = 15             # 单条色带高度（上：原色相，下：调整后）
BAR_GAP = 9            # 两条带之间的缝，选中段的范围横杠在这里
BAR_TOP = BAND_TAG + 1
BAR2_TOP = BAR_TOP + BAR_H + BAR_GAP


# ---- 状态 -------------------------------------------------------------------
#
# 状态结构与算子属性一一对应：{hue_feather, saturation_min, red:{hue,sat,lum}, …}。
# 三个通道都是 −100…100，全局两个值分别 0…50 与 0…100，读写只做钳位。

def blank_state():
    st = {FEATHER: FEATHER_DEFAULT, SATMIN: 0.0}
    for key in BAND_KEYS:
        st[key] = {ch: 0.0 for ch, _n, _u, _s in CHANNELS}
    return st


def _prop(key, ch):
    """色相段键 + 通道后缀 → GEGL 属性名（red + hue → red_hue）。"""
    return '%s_%s' % (key, ch)


def read_state(cfg):
    """从 GEGL 配置读回 24 个调整值 + 两个全局值。缺属性就用默认。"""
    st = blank_state()
    for name, lo, hi in ((FEATHER, 0.0, FEATHER_MAX),
                         (SATMIN, 0.0, SATMIN_MAX)):
        try:
            raw = float(cfg.get_property(name))
        except Exception:
            continue
        if raw == raw:                      # NaN 不要
            st[name] = max(lo, min(hi, raw))
    for key in BAND_KEYS:
        for ch, _cn, _u, span in CHANNELS:
            try:
                raw = float(cfg.get_property(_prop(key, ch)))
            except Exception:
                continue
            st[key][ch] = max(-float(span), min(float(span), raw))
    return st


def state_props(st):
    """状态 → {算子属性名: 值}。写滤镜与实时画布共用这一份映射。"""
    out = {
        FEATHER: max(0.0, min(FEATHER_MAX, float(st[FEATHER]))),
        SATMIN: max(0.0, min(SATMIN_MAX, float(st[SATMIN]))),
    }
    for key in BAND_KEYS:
        for ch, _cn, _u, span in CHANNELS:
            val = float(st[key][ch])
            out[_prop(key, ch)] = max(-float(span), min(float(span), val))
    return out


def write_state(cfg, st):
    """把状态写进 GEGL 配置。24 个调整值 + 2 个全局值，缺一个结果都不对。"""
    for key, val in state_props(st).items():
        cfg.set_property(key, val)


def format_state(st):
    """状态 → 一串文本，给非交互模式用：`f 12 0|red 0 0 0|orange 0 0 0|…`。"""
    out = ['f %g %g' % (round(float(st[FEATHER]), 3),
                        round(float(st[SATMIN]), 3))]
    for key in BAND_KEYS:
        vals = [str(int(round(st[key][ch]))) for ch, _cn, _u, _s in CHANNELS]
        out.append('%s %s' % (key, ' '.join(vals)))
    return '|'.join(out)


def parse_state(text):
    """`format_state` 的反向。读不懂的段落直接跳过，保持默认。"""
    st = blank_state()
    for part in (text or '').split('|'):
        bits = part.split()
        if not bits:
            continue
        if bits[0] == 'f':
            try:
                st[FEATHER] = max(0.0, min(FEATHER_MAX, float(bits[1])))
            except (IndexError, ValueError):
                pass
            try:
                st[SATMIN] = max(0.0, min(SATMIN_MAX, float(bits[2])))
            except (IndexError, ValueError):
                pass
            continue
        key = bits[0]
        if key not in BAND_RANGE:
            continue
        for i, (ch, _cn, _u, span) in enumerate(CHANNELS):
            try:
                v = float(bits[i + 1])
            except (IndexError, ValueError):
                continue
            st[key][ch] = max(-float(span), min(float(span), v))
    return st


def is_identity(st):
    """24 个调整值全零 = 什么都不该改。回归拿它判「全零要逐字节相等」。

    两个全局值不算：没有非零调整时，算子把每个像素原样透传，羽化与
    饱和度下限在哪都不影响输出。
    """
    return all(abs(st[key][ch]) < 1e-9
               for key in BAND_KEYS for ch, _cn, _u, _s in CHANNELS)


def touched_bands(st):
    """非零的段名列表。"""
    return [key for key in BAND_KEYS
            if any(abs(st[key][ch]) > 1e-9
                   for ch, _cn, _u, _s in CHANNELS)]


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
    """图层上已有滤镜 → 状态；没有就 None。重开对话框能接着改。"""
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
        filt = Gimp.DrawableFilter.new(drawable, OP, _('HSL 八段色相'))
    write_state(filt.get_config(), st)
    filt.update()
    if fresh:
        drawable.append_filter(filt)
    if output == OUTPUT_REPLACE:
        drawable.merge_filter(filt)
        return None
    return filt


# ---- 颜色与算子同源的数学 ---------------------------------------------------

def _hex_rgb(text):
    text = text.lstrip('#')
    return tuple(int(text[i:i + 2], 16) / 255.0 for i in (0, 2, 4))


def _luma(rgb):
    return 0.2126 * rgb[0] + 0.7152 * rgb[1] + 0.0722 * rgb[2]


def _rgb_to_hsv(r, g, b):
    """与 ops/hsl-bands/hsl-bands.c 的 rgb_to_hsv() 同式。"""
    cmax = max(r, g, b)
    cmin = min(r, g, b)
    delta = cmax - cmin
    v = cmax
    s = delta / cmax if cmax > 0.0 else 0.0
    h = 0.0
    if delta > 0.0:
        if cmax == r:
            h = (g - b) / delta
        elif cmax == g:
            h = 2.0 + (b - r) / delta
        else:
            h = 4.0 + (r - g) / delta
        h /= 6.0
        if h < 0.0:
            h += 1.0
    return h, s, v


def _hsv_to_rgb(h, s, v):
    """与 hsl-bands.c 的 hsv_to_rgb() 同式。"""
    c = v * s
    x = c * (1.0 - abs((h * 6.0) % 2.0 - 1.0))
    m = v - c
    if h < 1.0 / 6.0:
        r, g, b = c, x, 0.0
    elif h < 2.0 / 6.0:
        r, g, b = x, c, 0.0
    elif h < 3.0 / 6.0:
        r, g, b = 0.0, c, x
    elif h < 4.0 / 6.0:
        r, g, b = 0.0, x, c
    elif h < 5.0 / 6.0:
        r, g, b = x, 0.0, c
    else:
        r, g, b = c, 0.0, x
    return r + m, g + m, b + m


def _smooth_step(val, a, b):
    """与 C 侧 smooth_step() 同式：a == b 退化为阶跃，避免除零。"""
    if b <= a:
        return 0.0 if val <= a else 1.0
    if val <= a:
        return 0.0
    if val >= b:
        return 1.0
    t = (val - a) / (b - a)
    return t * t * (3.0 - 2.0 * t)


def _hue_weight(h, start, end, feather):
    """环形色相区间权重（支持跨 0 的红色），与 C 的 get_hue_weight() 同式。"""
    f = feather * 0.01
    if start > end:
        w_right = _smooth_step(h, start - f, start)
        w_left = 1.0 - _smooth_step(h, end, end + f)
        w = w_right + w_left
    else:
        inn = _smooth_step(h, start - f, start)
        out = _smooth_step(h, end, end + f)
        w = inn * (1.0 - out)
    return max(0.0, min(1.0, w))


def band_weights(hue_deg, st):
    """某个色相角（0…360）上八个色相段的权重。"""
    h = (hue_deg % 360.0) / 360.0
    feat = float(st[FEATHER])
    return [_hue_weight(h, BAND_RANGE[key][0], BAND_RANGE[key][1], feat)
            for key in BAND_KEYS]


def apply_hsv(rgb, st, sat_mask=1.0):
    """把一个 RGB 像素按算子同一套公式走一遍：色相带下带、回归对拍都走这里。

    与 C 的 process() 逐行对应：s 以 orig_s 为基准、按段权重插值；h 与 v
    在结果上累加；权重低于 0.001 的段跳过；最后钳位再转回 RGB。
    """
    r, g, b = rgb
    if sat_mask < 0.001:
        return (r, g, b)
    h, s, v = _rgb_to_hsv(r, g, b)
    orig_h, orig_s = h, s
    feat = float(st[FEATHER])
    for key in BAND_KEYS:
        start, end = BAND_RANGE[key]
        w = _hue_weight(orig_h, start, end, feat) * sat_mask
        if w < 0.001:
            continue
        h += st[key]['hue'] * 0.0015 * w
        s_mult = 1.0 + st[key]['sat'] * 0.01
        s = orig_s * (1.0 - w) + s * s_mult * w
        v += st[key]['lum'] * 0.005 * w
    h = h % 1.0
    s = max(0.0, min(1.0, s))
    v = max(0.0, min(1.0, v))
    return _hsv_to_rgb(h, s, v)


def _band_pixel(hue_deg, st):
    """色相带下带在某个角度上的颜色：纯色相像素过一遍算子公式。

    上带是纯色相本身，下带就是它经过当前八段参数后的结果——和画布上
    高饱和像素会变成的颜色同源。
    """
    rgb = _hsv_to_rgb((hue_deg % 360.0) / 360.0, 1.0, 1.0)
    return apply_hsv(rgb, st, 1.0)


# ---- 自绘：色块选择器 -------------------------------------------------------

def _chip_rect(i):
    cw = (ROW_W - CHIP_PAD * 2 - CHIP_GAP * 7) / 8.0
    x = CHIP_PAD + i * (cw + CHIP_GAP)
    return x, CHIP_PAD, cw, CHIP_H - CHIP_PAD * 2


def _draw_chips(cr, st, cur):
    """八个色块：红 / 橙 / 黄 / 绿 / 青 / 蓝 / 紫 / 洋红。

    选中的加一圈亮边，改过的右上角一点。文字用 cairo 的 toy 字体接口，
    必须点名中文字族，否则拉丁字族没有中日韩字形，格子里全是方框。
    """
    for i, (key, name, colour) in enumerate(BANDS):
        x, y, cw, chh = _chip_rect(i)
        rgb = _hex_rgb(colour)
        light = _luma(rgb) > 0.55

        ST.round_path(cr, x, y, cw, chh, CHIP_R)
        cr.set_source_rgb(*rgb)
        cr.fill()

        cr.set_line_width(1.0)
        cr.set_source_rgba(1, 1, 1, 0.10 if not light else 0.22)
        ST.round_path(cr, x, y, cw, chh, CHIP_R)
        cr.stroke()

        cr.select_font_face('Microsoft YaHei',
                            cairo.FONT_SLANT_NORMAL,
                            cairo.FONT_WEIGHT_NORMAL)
        cr.set_font_size(11.0)
        ext = cr.text_extents(name)
        ty = y + chh / 2.0 + ext.height / 2.0
        if light:
            cr.set_source_rgba(0, 0, 0, 0.76)
        else:
            cr.set_source_rgba(1, 1, 1, 0.92)
        cr.move_to(x + (cw - ext.width) / 2.0 - ext.x_bearing, ty)
        cr.show_text(name)

        if key == cur:
            ST.round_path(cr, x - 1.0, y - 1.0, cw + 2.0, chh + 2.0, CHIP_R + 1)
            cr.set_line_width(2.0)
            cr.set_source_rgba(1, 1, 1, 0.92)
            cr.stroke()

        # 改过的小点只在「没选中」的格子上画：选中的那格已经有白色描边
        touched = any(abs(st[key][ch]) > 1e-9
                      for ch, _cn, _u, _s in CHANNELS)
        if touched and key != cur:
            cr.arc(x + cw - 7.0, y + 7.0, 2.8, 0, 6.2832)
            if light:
                cr.set_source_rgba(0, 0, 0, 0.62)
            else:
                cr.set_source_rgba(1, 1, 1, 0.95)
            cr.fill()


def _chip_hit(x, y):
    """画布坐标 → 色块序号；点空隙返回 None。"""
    for i in range(len(BANDS)):
        cx, cy, cw, chh = _chip_rect(i)
        if cx <= x <= cx + cw and cy <= y <= cy + chh:
            return i
    return None


# ---- 自绘：色相带 -----------------------------------------------------------

def _draw_bar(cr, x, y, w, h, colour_at):
    """一条色带：逐像素取色，圆角裁剪。"""
    cr.save()
    ST.round_path(cr, x, y, w, h, 3)
    cr.clip()
    for px in range(int(w)):
        r, g, b = colour_at(px * 360.0 / max(1.0, w))
        cr.set_source_rgb(r, g, b)
        cr.rectangle(x + px, y, 1.0, h)
        cr.fill()
    cr.restore()


def _draw_band(cr, w, h, st, cur_key):
    """两条色带 + 八个段中心刻度 + 选中段的范围横杠。

    上带是原色相（纯 HSV 色环），下带是当前八段参数按算子公式算出来的
    结果。选中哪段，段中心刻度就更亮，两条带之间的缝隙里还有一条横杠
    标出这一段的色相区间——跨 0 的红色分两截画。
    刻度与横杠用「深色垫底 + 白色前景」：卡片底色随主题明暗变化，单色
    在浅色主题下会整片消失。
    """
    _draw_bar(cr, 0, BAR_TOP, w, BAR_H,
              lambda hue: _hsv_to_rgb((hue % 360.0) / 360.0, 1.0, 1.0))
    _draw_bar(cr, 0, BAR2_TOP, w, BAR_H, lambda hue: _band_pixel(hue, st))

    # 两条带的边框
    for y in (BAR_TOP, BAR2_TOP):
        ST.round_path(cr, 0.5, y + 0.5, w - 1.0, BAR_H - 1.0, 3)
        cr.set_line_width(1.0)
        cr.set_source_rgba(0.0, 0.0, 0.0, 0.16)
        cr.stroke()

    # 八个段中心刻度：当前选中的那个更亮、更大
    for key in BAND_KEYS:
        cx = w * BAND_CENTRE[key]
        sel = (key == cur_key)
        tw = 3.6 if sel else 2.4
        th = 6.4 if sel else 4.8
        base = BAND_TAG - 1.0
        for grow, rgba in ((1.4, (0.0, 0.0, 0.0, 0.42)),
                           (0.0, (1.0, 1.0, 1.0, 0.96 if sel else 0.72))):
            cr.move_to(cx, base + grow * 0.5)
            cr.line_to(cx - tw - grow, base - th - grow * 0.5)
            cr.line_to(cx + tw + grow, base - th - grow * 0.5)
            cr.close_path()
            cr.set_source_rgba(*rgba)
            cr.fill()

    if cur_key not in BAND_RANGE:
        return
    start, end = BAND_RANGE[cur_key]
    spans = [(start, end)] if start <= end else [(start, 1.0), (0.0, end)]
    mid = (BAR_TOP + BAR_H + BAR2_TOP) / 2.0
    for a, b in spans:
        x0, x1 = w * a, w * b
        if x1 - x0 < 2.0:
            continue
        x0 += 0.5
        x1 -= 0.5
        # 深色垫底 + 白色横杠，两种主题都看得见
        for lw, rgba, dy in ((4.0, (0.0, 0.0, 0.0, 0.38), 0.0),
                             (2.0, (1.0, 1.0, 1.0, 0.96), 0.0)):
            cr.set_source_rgba(*rgba)
            cr.set_line_width(lw)
            cr.move_to(x0, mid + dy)
            cr.line_to(x1, mid + dy)
            cr.stroke()
        for xx in (x0, x1):
            for lw, rgba in ((3.2, (0.0, 0.0, 0.0, 0.38)),
                             (1.4, (1.0, 1.0, 1.0, 0.96))):
                cr.set_source_rgba(*rgba)
                cr.set_line_width(lw)
                cr.move_to(xx, mid - 3.5)
                cr.line_to(xx, mid + 3.5)
                cr.stroke()


# ---- 对话框 -----------------------------------------------------------------

def build_dialog(procedure, config, image, drawable):
    """建对话框但不 run()：无头回归直接调 ctx['set_val'] / ctx['refresh']()。"""
    gi.require_version('Gtk', '3.0')
    gi.require_version('Gdk', '3.0')
    from gi.repository import Gtk, Gdk

    st = load_state(drawable)
    if st is None:
        st = parse_state(config.get_property('params') or '')
    cur = {'key': BAND_KEYS[0]}

    ST.install_css()

    dlg = Gtk.Dialog.new()
    dlg.set_title(_('HSL 八段色相'))
    dlg.add_button(_('_Cancel'), Gtk.ResponseType.CANCEL)
    dlg.add_button(_('_Apply'), Gtk.ResponseType.OK)
    dlg.set_default_response(Gtk.ResponseType.OK)
    dlg.get_style_context().add_class('lb-dialog')
    ST._style_action_buttons(dlg, adaptive=True)   # 换屏跟随，边框锁住

    outer = Gtk.Box.new(Gtk.Orientation.VERTICAL, 12)
    outer.set_border_width(16)
    dlg.get_content_area().add(outer)

    outer.add(ST.header("HSL 8", _('HSL 八段色相'),
                        _('八个色相段各自调 色相 / 饱和度 / 明度 · 段间羽化过渡')))

    card = ST.card(9)
    card.set_hexpand(True)
    outer.add(card)

    ctx = {'state': st, 'cur': cur, 'pending': False,
           'upgrade': False, 'live': None}

    chips = Gtk.DrawingArea.new()
    chips.set_size_request(ROW_W, CHIP_H)
    chips.add_events(Gdk.EventMask.BUTTON_PRESS_MASK)
    card.add(chips)

    def on_chips(_w, cr):
        _draw_chips(cr, st, cur['key'])
        return False

    chips.connect('draw', on_chips)

    scales, nums = {}, {}
    gscales, gnums = {}, {}
    sync = {'busy': False}

    def schedule():
        if ctx['pending']:
            return
        ctx['pending'] = True
        GLib.timeout_add(DRAG_DEBOUNCE, lambda: refresh())

    def full_later():
        if ctx['upgrade']:
            return False
        ctx['upgrade'] = True
        GLib.timeout_add(FULL_DELAY, lambda: refresh(full=True))
        return False

    def update_status():
        key = cur['key']
        n = sum(1 for ch, _cn, _u, _s in CHANNELS
                if abs(st[key][ch]) > 1e-9)
        name = BAND_NAME[key]
        if n == 0:
            txt = _('%s · 未改动') % name
        else:
            txt = _('%s · 已改 %d 项') % (name, n)
        stat_lbl.set_text(txt)

    def set_val(ch, val, src=None):
        span = float(SPANS[ch])
        val = max(-span, min(span, float(val)))
        st[cur['key']][ch] = val
        sync['busy'] = True
        if src is not scales.get(ch) and ch in scales:
            scales[ch].set_value(val)
        if src is not nums.get(ch) and ch in nums:
            nums[ch].set_value(val)
        sync['busy'] = False
        update_status()
        chips.queue_draw()
        band.queue_draw()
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

    def make_row(name, lo, hi, step, val, width, unit, on_change):
        row = Gtk.Box.new(Gtk.Orientation.HORIZONTAL, 10)
        lab = Gtk.Label.new(name)
        lab.set_xalign(0.0)
        lab.set_size_request(60, -1)
        row.add(lab)

        scale = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL,
                                         lo, hi, step)
        scale.set_draw_value(False)
        scale.set_hexpand(True)
        scale.set_size_request(180, -1)
        if lo < 0:
            # 中点（0）画一条细线，一眼看出改的是加还是减
            try:
                scale.add_mark(0, Gtk.PositionType.TOP, None)
            except Exception:
                pass
        row.add(scale)

        field = ST.num(lo, hi, step, val, width)
        row.add(field)

        unit_lbl = ST.label(unit, dim=True)
        unit_lbl.set_size_request(12, -1)
        row.add(unit_lbl)

        def _scale_cb(sc):
            if sync['busy']:
                return
            on_change(sc.get_value(), sc)

        def _field_cb():
            if sync['busy']:
                return
            on_change(field.get_value(), field)

        scale.connect('value-changed', _scale_cb)
        field._on_change = _field_cb
        return row, scale, field

    rows = Gtk.Box.new(Gtk.Orientation.VERTICAL, 3)
    for ch, name, unit, span in CHANNELS:
        row, sc, fd = make_row(name, -span, span, 1, st[cur['key']][ch],
                               4, unit,
                               lambda v, s, c=ch: (set_val(c, v, src=s),
                                                   full_later()))
        scales[ch] = sc
        nums[ch] = fd
        rows.add(row)
    card.add(rows)

    # 色相带：上带原色相、下带调完的结果；选中段在缝隙里标出范围。
    card.add(ST.sect(_('色相带')))
    band = Gtk.DrawingArea.new()
    band.set_size_request(ROW_W, BAND_H)
    band.set_tooltip_text(_('上带：原色相；下带：当前参数算出的结果。'
                            '段间羽化越大，过渡越软'))
    card.add(band)

    def on_band(_w, cr):
        _draw_band(cr, ROW_W, BAND_H, st, cur['key'])
        return False

    band.connect('draw', on_band)

    # 全局：羽化与饱和度下限
    card.add(ST.sect(_('全局')))
    grows = Gtk.Box.new(Gtk.Orientation.VERTICAL, 3)

    def set_global(name, val, src=None):
        hi = FEATHER_MAX if name == FEATHER else SATMIN_MAX
        val = max(0.0, min(float(hi), float(val)))
        st[name] = val
        sync['busy'] = True
        if src is not gscales.get(name) and name in gscales:
            gscales[name].set_value(val)
        if src is not gnums.get(name) and name in gnums:
            gnums[name].set_value(val)
        sync['busy'] = False
        band.queue_draw()
        schedule()

    for name, label, unit, hi in GLOBALS:
        step = 1
        row, sc, fd = make_row(label, 0.0, hi, step, st[name], 4, unit,
                               lambda v, s, n=name: (set_global(n, v, src=s),
                                                     full_later()))
        gscales[name] = sc
        gnums[name] = fd
        grows.add(row)
    # 滑块初值来自状态（重开对话框时要把上次的羽化 / 饱和度下限摆回原位）
    sync['busy'] = True
    for name, _l, _u, _hi in GLOBALS:
        gscales[name].set_value(st[name])
    sync['busy'] = False
    card.add(grows)

    # 底排：状态 + 两个重置
    foot = Gtk.Box.new(Gtk.Orientation.HORIZONTAL, 8)
    card.add(foot)

    stat_lbl = ST.label('', dim=True)
    stat_lbl.set_hexpand(True)
    foot.add(stat_lbl)

    def reset_band():
        key = cur['key']
        for ch, _cn, _u, _s in CHANNELS:
            st[key][ch] = 0.0
        sync['busy'] = True
        for ch, _cn, _u, _s in CHANNELS:
            scales[ch].set_value(0)
            nums[ch].set_value(0)
        sync['busy'] = False
        update_status()
        chips.queue_draw()
        band.queue_draw()
        schedule()

    def reset_all():
        for key in BAND_KEYS:
            for ch, _cn, _u, _s in CHANNELS:
                st[key][ch] = 0.0
        st[FEATHER] = FEATHER_DEFAULT
        st[SATMIN] = 0.0
        sync['busy'] = True
        for ch, _cn, _u, _s in CHANNELS:
            scales[ch].set_value(0)
            nums[ch].set_value(0)
        gscales[FEATHER].set_value(FEATHER_DEFAULT)
        gnums[FEATHER].set_value(FEATHER_DEFAULT)
        gscales[SATMIN].set_value(0)
        gnums[SATMIN].set_value(0)
        sync['busy'] = False
        update_status()
        chips.queue_draw()
        band.queue_draw()
        schedule()

    b1 = Gtk.Button.new_with_label(_('重置这段'))
    ST.ghost(b1)
    b1.connect('clicked', lambda *_a: reset_band())
    foot.add(b1)

    b2 = Gtk.Button.new_with_label(_('全部重置'))
    ST.ghost(b2)
    b2.connect('clicked', lambda *_a: reset_all())
    foot.add(b2)

    # -- 联动 -----------------------------------------------------------------
    def show_band():
        key = cur['key']
        sync['busy'] = True
        for ch, _cn, _u, _s in CHANNELS:
            scales[ch].set_value(st[key][ch])
            nums[ch].set_value(st[key][ch])
        sync['busy'] = False
        update_status()
        chips.queue_draw()
        band.queue_draw()

    def on_chip(_w, ev):
        if ev.button != 1:
            return False
        idx = _chip_hit(ev.x, ev.y)
        if idx is None:
            return False
        cur['key'] = BAND_KEYS[idx]
        show_band()
        return True

    chips.connect('button-press-event', on_chip)

    def refresh(full=False):
        ctx['pending'] = False
        if full:
            ctx['upgrade'] = False
        # 主画布要跟着走：副本层上同步参数
        live = ctx['live']
        if live is not None and live.get('layer') is not None:
            try:
                LC.sync(live, state_props(st))
            except Exception as exc:
                Gimp.message('hsl bands live: %s' % exc)
                ctx['live'] = None
        return False

    ctx['refresh'] = refresh
    ctx['live'] = LC.attach(image, drawable, OP, lambda: state_props(st))
    ctx['text'] = lambda: format_state(st)
    ctx['set_val'] = set_val
    ctx['set_global'] = set_global
    ctx['scales'] = scales
    ctx['nums'] = nums
    ctx['gscales'] = gscales
    ctx['gnums'] = gnums
    ctx['show_band'] = show_band
    ctx['reset_band'] = reset_band
    ctx['reset_all'] = reset_all
    ctx['stat_lbl'] = stat_lbl

    show_band()
    return dlg, ctx


def show_dialog(procedure, config, image, drawable):
    dlg, ctx = build_dialog(procedure, config, image, drawable)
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
    text = ctx['text']()
    st = ctx['state']
    dlg.destroy()
    if not ok:
        return False, None, None
    config.set_property('params', text)
    return True, text, st


# ---- 过程注册 ---------------------------------------------------------------

class HslBandsPlugin(Gimp.PlugIn):

    def do_set_i18n(self, procname):
        return True, 'gegl-color-ops', None

    def do_query_procedures(self):
        return [PROC_NAME]

    def do_create_procedure(self, name):
        procedure = Gimp.ImageProcedure.new(
            self, name, Gimp.PDBProcType.PLUGIN, self.run, None)
        procedure.set_image_types('RGB*')
        procedure.set_sensitivity_mask(Gimp.ProcedureSensitivityMask.DRAWABLE)
        procedure.set_menu_label(_('HSL 8 Bands（UI）'))
        procedure.set_documentation(
            _('HSL 8 Bands: eight hue bands, each with H/S/L'),
            _('Eight hue bands (red, orange, yellow, green, cyan, blue, '
              'purple, magenta), each with its own hue, saturation and '
              'luminance shift; adjacent bands cross-fade with a feather '
              'width, and a saturation floor leaves greys alone. The dialog '
              'shows one band at a time, with a hue strip that previews the '
              'combined result.'),
            name)
        procedure.set_attribution('SuperMrWang', 'SuperMrWang', '2026')

        procedure.add_string_argument(
            'params', _('Parameters'),
            _('State string "f 12 0|red 0 0 0|orange 0 0 0|..." with the '
              'feather and saturation floor first, then eight hue / '
              'saturation / luminance triples; used only when the plug-in '
              'runs non-interactively.'),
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

        procedure.add_menu_path(
            '<Image>/SuperMrWang/Color/Hue/HSL 8 Bands')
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
                    procedure, config, image, drawable)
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
            Gimp.message('hsl bands: %s' % exc)
            return procedure.new_return_values(
                Gimp.PDBStatusType.EXECUTION_ERROR, GLib.Error(str(exc)))


if __name__ == '__main__':
    Gimp.main(HslBandsPlugin.__gtype__, _sys.argv)
