#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""===========================================================================
 SuperMrWang · 色相 / 饱和度（六色环区间 + 全图） —— GIMP 3 Python 插件
 ---------------------------------------------------------------------------
 purpose   经典图像编辑器的「色相 / 饱和度」：全图一套 H/S/L，另外红、黄、
           绿、青、蓝、洋红六个色环区间各记一套，改哪组只影响落在该色相
           附近的像素，七组同时叠加。
           GEGL 侧本来就是这么实现的（lb:hue-saturation，45 个属性），但
           自动参数框会把它们一次全摊开：七组 × 三个滑块，再加六组各四个
           范围边界，纵向长度是原版对话框的好几倍。
           这里补的是界面：一次只看一组、三个滑块，加两条色带和四个边界
           三角，和原版一个形状。
           The classic Hue/Saturation dialog: one global H/S/L set plus six
           hue ranges (red, yellow, green, cyan, blue, magenta), each keeping
           its own values and all acting at once. The operation already
           models that with 45 properties; what it lacked was a dialog that
           shows one range at a time, with the two bands and four boundary
           triangles of the classic editor.

 menu      SuperMrWang → Color → 色相/饱和度

 usage     选一个栅格图层 → 菜单项。左边是预览，右边先挑一组（全图 / 红 /
           黄 / 绿 / 青 / 蓝 / 洋红，改过的那格右上角有个小点），下面三个
           滑块：色相 −180…+180 度、饱和度 −100…+100、明度 −100…+100。
           底部两条色带：上带是原色相，下带是调完的结果；中间四个三角定义
           该组的影响范围——实心内三角是「完全受影响」的起止，半透明外三角
           是羽化到 0 的边界，左右各一对，和原版一致。
           结果挂成可重新编辑的实时滤镜，重新打开对话框时会读回上次的数值。

 note     1. 七组是同时叠加的，不是「选中哪组只改哪组」——切组只影响你正在
              改的那一套，别的组只要非零就一直在起作用。
           2. 中性灰（饱和度≈0）不参与色相偏移，否则灰阶会被染上颜色。
           3. 预览是「复制图层 → 挂滤镜 → 烘焙 → 读像素」，拖动时先出草稿，
              停手后再补全尺寸，和曲线、可选颜色两个对话框同一套两级策略。
           4. 回归：tools/check_hue_saturation_ui.py 守着「全零必须逐字节
              等于原图」「三个滑块与数值框双向同步」「切组不丢值」这几条。
           5. 明度与饱和度走 PS 的公式（common/hue-sat.h，与 basic / range-basic
              共用一份）：明度逐通道向白 / 黑插值、饱和度相对缩放。朴素加法
              （s+ds、l+dl）会把纯红 +50 明度推成白、−50 推成黑，中等饱和
              −50 直接推成灰，三处都和 PS 对不上。
              Lightness and saturation use Photoshop's formulas, not plain
              addition: lightness lerps toward white/black per channel, and
              saturation scales relatively.

 license   GPL-3.0-or-later，见工程根目录 LICENSE
 ==========================================================================="""

import os as _os
import sys as _sys

import gi
gi.require_version('Gimp', '3.0')
from gi.repository import Gimp, GLib, GObject

import cairo                                    # noqa: E402  自绘色块与色相环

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

OP = 'lb:hue-saturation'
PROC_NAME = 'lb-plugin-hue-saturation'

MASTER = 'master'          # 全图那一套：属性名不带前缀

# 顺序与算子、与原版的通道下拉一致。色块颜色只给选择器上色用。
RANGES = [
    (MASTER,    '全图', '#33333A'),
    ('red',     '红',   '#C8443F'),
    ('yellow',  '黄',   '#C9A227'),
    ('green',   '绿',   '#3E8F5B'),
    ('cyan',    '青',   '#2C8E9C'),
    ('blue',    '蓝',   '#3A66B8'),
    ('magenta', '洋红', '#A44BA8'),
]

RANGE_KEYS = [key for key, _n, _c in RANGES if key != MASTER]
RANGE_NAME = {key: name for key, name, _c in RANGES}

# 三个滑块：属性名、界面名、单位、界面跨度。
# 算子侧 hue 是度数，饱和度 / 明度是 −1…1；界面统一按 −100…100 显示。
CHANNELS = [
    ('hue',        '色相',   '°', 180),
    ('saturation', '饱和度', '%', 100),
    ('lightness',  '明度',   '%', 100),
]
SPANS = {ch: span for ch, _n, _u, span in CHANNELS}

OUTPUT_FILTER = 'filter'
OUTPUT_REPLACE = 'replace'

PREVIEW_EDGE = PG.edge(460)   # 4K 屏约 955，1920 屏保持 460
DRAG_EDGE = min(460, max(340, int(PREVIEW_EDGE * 0.739)))   # 草稿同步放大，封顶保住跟手
DRAG_DEBOUNCE = 45     # 拖动时的合并间隔（ms）
FULL_DELAY = 220       # 停手多久后补一张全尺寸

ROW_W = 340            # 右栏自绘画布宽度（选择器与色相环同宽）
CHIP_H = 44
CHIP_PAD = 4
CHIP_GAP = 4
CHIP_R = 7

BAND_H = 46            # 两条色带 + 中间四个三角 + 顶部刻度
BAND_TAG = 7           # 色相带顶部刻度区高度
BAR_H = 13             # 单条色带高度（上：原色相，下：调整后）
BAR_GAP = 9            # 两条带之间的缝，四个三角和竖线在这里
BAR_TOP = BAND_TAG + 1
BAR2_TOP = BAR_TOP + BAR_H + BAR_GAP

# 每个色带的四个边界，默认就是原版红组的 345–15 / 315–45：内 ±15 全量，
# 外 ±45 降到 0。存在状态里（界面单位：度），读写只在 read/write_state 里换算。
RANGE_DEFAULT = {'in_l': 15.0, 'in_r': 15.0, 'out_l': 45.0, 'out_r': 45.0}
RANGE_KEYS_EDGE = ('in_l', 'in_r', 'out_l', 'out_r')
TRI_W = 6.0            # 三角半宽（像素）
TRI_H = 7.0            # 三角高
TRI_HIT = 7.0          # 命中半径（像素）


# ---- 状态 -------------------------------------------------------------------
#
# 状态里存「界面单位」：色相 −180…180，饱和度 / 明度 −100…100，四个范围
# 边界 0…179 度。换算只在 read_state / write_state 两个函数里做，界面代码
# 不用记算子那边的 −1…1。

def blank_state():
    st = {key: {ch: 0.0 for ch, _n, _u, _s in CHANNELS} for key, _n, _c in RANGES}
    for key in RANGE_KEYS:
        st[key].update(RANGE_DEFAULT)
    return st


def _prop(key, ch):
    """状态键 → GEGL 属性名。全图那组不带前缀。"""
    return ch if key == MASTER else '%s_%s' % (key, ch)


def read_state(cfg):
    """从 GEGL 配置读回 21 个值 + 六个色带的四个边界。缺属性就用默认。"""
    st = blank_state()
    for key, _n, _c in RANGES:
        for ch, _cn, _u, _s in CHANNELS:
            try:
                raw = float(cfg.get_property(_prop(key, ch)))
            except Exception:
                continue
            st[key][ch] = raw if ch == 'hue' else raw * 100.0
    for key in RANGE_KEYS:
        for edge in RANGE_KEYS_EDGE:
            try:
                st[key][edge] = float(cfg.get_property(_prop(key, edge)))
            except Exception:
                pass
    return st


def state_props(st):
    """状态 → {算子属性名: 值}。写滤镜与实时画布共用这一份映射。"""
    out = {}
    for key, _n, _c in RANGES:
        for ch, _cn, _u, _s in CHANNELS:
            val = float(st[key][ch])
            out[_prop(key, ch)] = val if ch == 'hue' else val / 100.0
    for key in RANGE_KEYS:
        for edge in RANGE_KEYS_EDGE:
            out[_prop(key, edge)] = float(st[key].get(edge,
                                                      RANGE_DEFAULT[edge]))
    return out


def write_state(cfg, st):
    """把状态写进 GEGL 配置。21 个值 + 24 个边界，缺一个结果都不对。"""
    for key, val in state_props(st).items():
        cfg.set_property(key, val)


def format_state(st):
    """状态 → 一串文本，给非交互模式用：`m 0 0 0|red 0 0 0 15 15 45 45|…`。"""
    out = []
    for key, _n, _c in RANGES:
        vals = [str(int(round(st[key][ch]))) for ch, _cn, _u, _s in CHANNELS]
        if key != MASTER:
            vals += [str(int(round(st[key].get(e, RANGE_DEFAULT[e]))))
                     for e in RANGE_KEYS_EDGE]
        out.append('%s %s' % (key, ' '.join(vals)))
    return '|'.join(out)


def parse_state(text):
    """`format_state` 的反向。读不懂的段落直接跳过，保持默认。

    老串（`o 25|red 0 0 0`）还留着一条退路：没有边界字段的组按老语义换算成
    「内 0 / 外 60×(1+过渡)」——等价于原来的三角权重，旧脚本照样能跑。
    """
    st = blank_state()
    legacy = {'overlap': None, 'ranges': set()}
    for part in (text or '').split('|'):
        bits = part.split()
        if not bits:
            continue
        if bits[0] == 'o' and len(bits) > 1:
            try:
                legacy['overlap'] = max(0.0, min(100.0, float(bits[1])))
            except ValueError:
                pass
            continue
        if bits[0] not in st:
            continue
        key = bits[0]
        for i, (ch, _cn, _u, span) in enumerate(CHANNELS):
            try:
                v = float(bits[i + 1])
            except (IndexError, ValueError):
                continue
            st[key][ch] = max(-float(span), min(float(span), v))
        if key != MASTER and len(bits) >= 8:
            for i, edge in enumerate(RANGE_KEYS_EDGE):
                try:
                    st[key][edge] = max(0.0, min(179.0, float(bits[4 + i])))
                except (IndexError, ValueError):
                    pass
            legacy['ranges'].add(key)

    if legacy['overlap'] is not None:
        hw = 60.0 * (1.0 + legacy['overlap'] / 100.0)
        for key in RANGE_KEYS:
            if key not in legacy['ranges']:
                st[key].update({'in_l': 0.0, 'in_r': 0.0,
                                'out_l': hw, 'out_r': hw})
    return st


def is_identity(st):
    """21 个值全零 = 什么都不该改。回归拿它判「全零要逐字节相等」。

    范围边界不算：没有非零调整时，算子自己会走 memcpy 分支，边界在哪
    都不影响输出。
    """
    return all(abs(st[key][ch]) < 1e-9
               for key, _n, _c in RANGES for ch, _cn, _u, _s in CHANNELS)


def has_range_values(st):
    return any(abs(st[key][ch]) > 1e-9
               for key in RANGE_KEYS for ch, _cn, _u, _s in CHANNELS)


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
        filt = Gimp.DrawableFilter.new(drawable, OP, _('色相/饱和度'))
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
        filt = Gimp.DrawableFilter.new(tmp, OP, 'hue preview')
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


# ---- 颜色 -------------------------------------------------------------------

def _hex_rgb(text):
    text = text.lstrip('#')
    return tuple(int(text[i:i + 2], 16) / 255.0 for i in (0, 2, 4))


def _luma(rgb):
    return 0.2126 * rgb[0] + 0.7152 * rgb[1] + 0.0722 * rgb[2]


def _hsl_rgb(h, s, l):
    """HSL → RGB。只在自绘里用（色块文字对比度、色相环上色）。"""
    h = h % 360.0
    s = max(0.0, min(1.0, s))
    l = max(0.0, min(1.0, l))
    if s <= 1e-6:
        return (l, l, l)
    c = (1.0 - abs(2.0 * l - 1.0)) * s
    x = c * (1.0 - abs((h / 60.0) % 2.0 - 1.0))
    m = l - c / 2.0
    if h < 60.0:
        r, g, b = c, x, 0.0
    elif h < 120.0:
        r, g, b = x, c, 0.0
    elif h < 180.0:
        r, g, b = 0.0, c, x
    elif h < 240.0:
        r, g, b = 0.0, x, c
    elif h < 300.0:
        r, g, b = x, 0.0, c
    else:
        r, g, b = c, 0.0, x
    return (r + m, g + m, b + m)


def _hue_rgb(h):
    """色相角 → 饱和的颜色，给色块和色相环上色。"""
    return _hsl_rgb(h, 0.82, 0.55)


def _rgb_hsl(r, g, b):
    """RGB → HSL，与 ops/hue-saturation 的 rgb_to_hsl 同式。"""
    mx, mn = max(r, g, b), min(r, g, b)
    delta, sum_ = mx - mn, mx + mn
    h = s = 0.0
    l = sum_ * 0.5
    if delta > 1e-6 and sum_ > 1e-6:
        s = delta / sum_ if l <= 0.5 else delta / (2.0 - sum_)
        if mx == r:
            h = (g - b) / delta + (6.0 if g < b else 0.0)
        elif mx == g:
            h = (b - r) / delta + 2.0
        else:
            h = (r - g) / delta + 4.0
        h *= 60.0
    return h % 360.0, max(0.0, min(1.0, s)), max(0.0, min(1.0, l))


def _ps_apply(rgb, dh, ds, dl):
    """与 common/hue-sat.h 同一套：明度混白黑 → 色相 → 饱和度相对缩放。

    色带下条必须用这套，否则预览里「变白了」而画布上只是变亮，正好把
    这次要修的差异又画回去。
    """
    r, g, b = rgb
    if dl != 0.0:
        t = max(-1.0, min(1.0, dl))

        def mix(c):
            return c + t * (1.0 - c) if t > 0.0 else c * (1.0 + t)

        r, g, b = mix(r), mix(g), mix(b)
    h, s, l = _rgb_hsl(r, g, b)
    h = (h + dh) % 360.0
    x = max(-1.0, min(1.0, ds))
    if x >= 1.0:
        s = 1.0 if s > 0.0 else 0.0
    elif x > 0.0:
        s = min(1.0, s / (1.0 - x))
    elif x < 0.0:
        s = max(0.0, s * (1.0 + x))
    return _hsl_rgb(h, s, l)


def _band_weight(hue, centre, ed):
    """一个色带的梯形权重，和 hue-saturation.c 的 band_weight() 同一套。

    in 是「完全受影响」的内半径，out 是羽化到 0 的外半径；d 先折算到
    (−180, 180]，跨 0° 的色带（红组）才对。**不归一化**：原版允许相邻色带
    重叠，重叠处两套调整同时生效。
    """
    d = (hue - centre + 180.0) % 360.0 - 180.0
    if d < 0.0:
        d = -d
        if d <= ed['in_l']:
            return 1.0
        if d >= ed['out_l']:
            return 0.0
        return (ed['out_l'] - d) / max(1e-3, ed['out_l'] - ed['in_l'])
    if d <= ed['in_r']:
        return 1.0
    if d >= ed['out_r']:
        return 0.0
    return (ed['out_r'] - d) / max(1e-3, ed['out_r'] - ed['in_r'])


def _hue_weights(hue, st):
    """六个色带在该角度上的权重（不归一化，重叠处可以相加 >1）。"""
    return [_band_weight(hue, i * 60.0, st[key])
            for i, key in enumerate(RANGE_KEYS)]


# ---- 自绘：色块选择器 -------------------------------------------------------

def _chip_rect(i):
    cw = (ROW_W - CHIP_PAD * 2 - CHIP_GAP * 6) / 7.0
    x = CHIP_PAD + i * (cw + CHIP_GAP)
    return x, CHIP_PAD, cw, CHIP_H - CHIP_PAD * 2


def _draw_chips(cr, st, cur):
    """七个色块：全图 + 六个色环区间。选中的加一圈亮边，改过的右上角一点。

    文字用 cairo 的 toy 字体接口，但**必须点名中文字族**：写 'Sans' 时
    fontconfig 给的是一套没有中日韩字形的拉丁字体，且 cairo 这条路径不做
    fallback，格子里的字会全是方框。'Microsoft YaHei' 在 Windows 上必有。
    """
    for i, (key, name, colour) in enumerate(RANGES):
        x, y, cw, chh = _chip_rect(i)
        rgb = _hex_rgb(colour)
        light = _luma(rgb) > 0.55

        ST.round_path(cr, x, y, cw, chh, CHIP_R)
        cr.set_source_rgb(*rgb)
        cr.fill()

        if key == MASTER:
            # 全图那格：底部一条色相环，暗示「所有色相都归它管」
            cr.save()
            ST.round_path(cr, x, y, cw, chh, CHIP_R)
            cr.clip()
            for px in range(int(cw)):
                r, g, b = _hue_rgb(px * 360.0 / max(1.0, cw))
                cr.set_source_rgba(r, g, b, 0.92)
                cr.rectangle(x + px, y + chh - 6, 1, 6)
                cr.fill()
            cr.restore()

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
        if key == MASTER:
            ty -= 3.0           # 给底部那条色相环让位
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

        # 改过的小点只在「没选中」的格子上画：选中的那格已经有白色描边，
        # 两个白东西叠在同一个角上，看着像边框缺了个口
        touched = any(abs(st[key][ch]) > 1e-9 for ch, _cn, _u, _s in CHANNELS)
        if touched and key != cur:
            cr.arc(x + cw - 8.0, y + 8.0, 3.0, 0, 6.2832)
            if light:
                cr.set_source_rgba(0, 0, 0, 0.62)
            else:
                cr.set_source_rgba(1, 1, 1, 0.95)
            cr.fill()


def _chip_hit(x, y):
    """画布坐标 → 色块序号；点空隙返回 None。"""
    for i in range(len(RANGES)):
        cx, cy, cw, chh = _chip_rect(i)
        if cx <= x <= cx + cw and cy <= y <= cy + chh:
            return i
    return None


# ---- 自绘：调整后的色相环 ---------------------------------------------------

def _band_pixel(hue, st):
    """某个角度上，六个区间叠加之后的实际颜色。

    这就是原版下面那条带子：每个色带按自己的边界权重把 H/S/L 偏移叠上去，
    再走与算子相同的 PS 公式（明度混白黑、饱和度相对缩放）。用朴素加法
    画出来会和画布对不上——那正是这次要修的东西。
    """
    dh = st[MASTER]['hue']
    ds = st[MASTER]['saturation'] / 100.0
    dl = st[MASTER]['lightness'] / 100.0

    if has_range_values(st):
        w = _hue_weights(hue, st)
        for i, key in enumerate(RANGE_KEYS):
            wi = w[i]
            if wi <= 0.0:
                continue
            dh += wi * st[key]['hue']
            ds += wi * st[key]['saturation'] / 100.0
            dl += wi * st[key]['lightness'] / 100.0

    return _ps_apply(_hue_rgb(hue), dh, ds, dl)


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


def _draw_tri(cr, x, base, up, colour, alpha, filled=True):
    """一个滑块：朝上/朝下的小三角。

    内边界实心、外边界空心：外三角是「羽化到 0」的位置，空心更像一条界线；
    半透明实心落在浅色带上几乎看不见，空心有 1.2 px 描边，红橙带上也清楚。
    """
    if up:
        cr.move_to(x, base - TRI_H)
        cr.line_to(x - TRI_W, base)
        cr.line_to(x + TRI_W, base)
    else:
        cr.move_to(x, base + TRI_H)
        cr.line_to(x - TRI_W, base)
        cr.line_to(x + TRI_W, base)
    cr.close_path()
    if filled:
        cr.set_source_rgba(colour[0], colour[1], colour[2], alpha)
        cr.fill()
    else:
        cr.set_line_width(1.3)
        cr.set_source_rgba(colour[0], colour[1], colour[2], max(alpha, 0.85))
        cr.stroke()


def _draw_band(cr, w, h, st, cur_key, fg=(1.0, 1.0, 1.0), hot=None):
    """两条色带 + 四个边界三角 + 六个中心刻度。

    上面一条是原色相（固定），下面一条是当前参数算完的结果——原版就是这个
    结构。四个三角骑在两条带中间：内三角（实心）标「完全受影响」的起止，
    外三角（半透明）标羽化到 0 的起止，左右各一对。
    fg 是主题前景色，深浅主题都能看见；hot 是正在拖的那个边界名。
    """
    _draw_bar(cr, 0, BAR_TOP, w, BAR_H, lambda hue: _hue_rgb(hue))
    _draw_bar(cr, 0, BAR2_TOP, w, BAR_H, lambda hue: _band_pixel(hue, st))

    # 两条带的边框
    for y in (BAR_TOP, BAR2_TOP):
        ST.round_path(cr, 0.5, y + 0.5, w - 1.0, BAR_H - 1.0, 3)
        cr.set_line_width(1.0)
        cr.set_source_rgba(fg[0], fg[1], fg[2], 0.14)
        cr.stroke()

    # 六个色带中心：当前选中的那个更亮
    for i, key in enumerate(RANGE_KEYS):
        cx = w * (i * 60.0) / 360.0
        sel = (key == cur_key)
        cr.set_source_rgba(fg[0], fg[1], fg[2], 0.95 if sel else 0.45)
        tw = 3.4 if sel else 2.4
        cr.move_to(cx, BAND_TAG - 1.0)
        cr.line_to(cx - tw, BAND_TAG - 6.0 + (1.0 if sel else 0.0))
        cr.line_to(cx + tw, BAND_TAG - 6.0 + (1.0 if sel else 0.0))
        cr.close_path()
        cr.fill()

    if cur_key == MASTER:
        return          # 全图没有范围，不画三角

    centre = RANGE_KEYS.index(cur_key) * 60.0
    ed = st[cur_key]
    # 内三角实心、贴在上带底边朝上；外三角半透明、贴在下带顶边朝下。
    # 上下错开是有意的：红组跨 0° 时四个三角挤在两端，同一水平线上会叠成一坨。
    marks = (('in_l', -ed['in_l'], 0.94, True),
             ('out_l', -ed['out_l'], 0.85, False),
             ('in_r', ed['in_r'], 0.94, True),
             ('out_r', ed['out_r'], 0.85, False))
    for name, delta, alpha, above in marks:
        x = w * ((centre + delta) % 360.0) / 360.0
        if name == hot:
            alpha = 1.0
        # 一条竖线贯穿缝隙，指出边界的准确角度；三角只是一只手柄
        cr.set_source_rgba(fg[0], fg[1], fg[2], 0.55)
        cr.set_line_width(1.0)
        cr.move_to(x + 0.5, BAR_TOP + BAR_H)
        cr.line_to(x + 0.5, BAR2_TOP)
        cr.stroke()
        if above:
            _draw_tri(cr, x, BAR_TOP + BAR_H, True, fg, alpha, filled=True)
        else:
            _draw_tri(cr, x, BAR2_TOP, False, fg, alpha, filled=False)


def _band_hit(x, w, st, key):
    """画布坐标 → 命中的边界名；没命中返回 None。

    左右内/外四个三角可能挤在一起，取离得最近的那个；同距时优先外三角
    （它更细，不优先就永远点不到）。
    """
    if key == MASTER:
        return None
    centre = RANGE_KEYS.index(key) * 60.0
    ed = st[key]
    best, best_d = None, TRI_HIT + 0.01
    for name, delta in (('in_l', -ed['in_l']), ('out_l', -ed['out_l']),
                        ('in_r', ed['in_r']), ('out_r', ed['out_r'])):
        tx = w * ((centre + delta) % 360.0) / 360.0
        d = abs(x - tx)
        if d < best_d - 1e-9 or (abs(d - best_d) < 1e-9 and
                                 name.startswith('out')):
            best, best_d = name, d
    return best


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
    cur = {'key': MASTER}

    ST.install_css()

    dlg = Gtk.Dialog.new()
    dlg.set_title(NPV.title(_('色相/饱和度'), compact))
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
    title.set_markup("<b>%s</b>" % GLib.markup_escape_text(_('色相 / 饱和度')))
    head.add(title)
    hint = ST.label(_('全图 + 六个色环区间，各自记忆 · 同时生效'), dim=True)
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
        # 卡片被右栏拉高时让画面居中：空白上下对称，读起来还是「一块预览区」
        parea.set_valign(Gtk.Align.CENTER)
        left.add(parea)

        note = ST.label(_('色相转色相环、饱和度按比例缩放、\n'
                          '明度向白/黑混合；中性灰不参与\n'
                          '色相偏移，不会被染色。'), dim=True)
        note.set_line_wrap(True)
        note.set_max_width_chars(28)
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
        # 拖动中出的是草稿，比画布小；不缩放就贴在左上角、右下留一块黑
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
    right = ST.card(9)
    right.set_hexpand(True)
    body.add(right)

    chips = Gtk.DrawingArea.new()
    chips.set_size_request(ROW_W, CHIP_H)
    chips.add_events(Gdk.EventMask.BUTTON_PRESS_MASK)
    right.add(chips)

    def on_chips(_w, cr):
        _draw_chips(cr, st, cur['key'])
        return False

    chips.connect('draw', on_chips)

    # 三个滑块行。scales / nums 在下面填，供切组时回填。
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

    def slider_row(ch, name, unit, span):
        row = Gtk.Box.new(Gtk.Orientation.HORIZONTAL, 10)
        lab = Gtk.Label.new(name)
        lab.set_xalign(0.0)
        lab.set_size_request(48, -1)
        row.add(lab)

        scale = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL,
                                         -span, span, 1)
        scale.set_draw_value(False)
        scale.set_hexpand(True)
        scale.set_size_request(180, -1)
        # 中点（0）画一条细线，一眼看出改的是加还是减
        try:
            scale.add_mark(0, Gtk.PositionType.TOP, None)
        except Exception:
            pass
        row.add(scale)

        field = ST.num(-span, span, 1, st[cur['key']][ch], 4)
        row.add(field)

        unit_lbl = ST.label(unit, dim=True)
        unit_lbl.set_size_request(12, -1)
        row.add(unit_lbl)

        scales[ch] = scale
        nums[ch] = field
        scale.connect('value-changed', on_scale, ch)
        field._on_change = (lambda c=ch: on_num(c))
        return row

    rows = Gtk.Box.new(Gtk.Orientation.VERTICAL, 3)
    for ch, name, unit, span in CHANNELS:
        rows.add(slider_row(ch, name, unit, span))
    right.add(rows)

    # 色相带：上带原色相、下带调完的结果。四个三角改影响范围——原版的结构，
    # 内三角（实心）是「完全受影响」，外三角（半透明）是羽化到 0 的边界。
    right.add(ST.sect(_('色相范围')))
    band = Gtk.DrawingArea.new()
    band.set_size_request(ROW_W, BAND_H)
    band.add_events(Gdk.EventMask.BUTTON_PRESS_MASK |
                    Gdk.EventMask.BUTTON_RELEASE_MASK |
                    Gdk.EventMask.POINTER_MOTION_MASK)
    band.set_tooltip_text(_('拖动带上的三角：实心改完全受影响的起止，'
                            '半透明改羽化边界；左右各一对'))
    right.add(band)

    range_lbl = ST.label('', dim=True)
    right.add(range_lbl)

    drag = {'edge': None, 'hot': None}

    def update_range_lbl():
        key = cur['key']
        if key == MASTER:
            range_lbl.set_text(_('全图 · 没有色相范围'))
            return
        ed = st[key]
        # 用相对中心的正负角度，别写「左/右」——红组中心在 0°，它的「左」
        # 边界其实画在色带最右端，写左右正好把人绕晕
        range_lbl.set_text(_('范围 −%g°…+%g°，羽化到 −%g°…+%g°')
                           % (ed['in_l'], ed['in_r'],
                              ed['out_l'], ed['out_r']))

    def on_band(w, cr):
        # 刻度跟主题走：浅色主题下白三角会整片消失
        try:
            c = w.get_style_context().get_color()
            fg = (c.red, c.green, c.blue)
        except Exception:
            fg = (1.0, 1.0, 1.0)
        _draw_band(cr, ROW_W, BAND_H, st, cur['key'], fg,
                   drag['edge'] or drag['hot'])
        return False

    def apply_edge(x):
        key = cur['key']
        ed = st[key]
        centre = RANGE_KEYS.index(key) * 60.0
        angle = x * 360.0 / ROW_W
        delta = (angle - centre + 180.0) % 360.0 - 180.0
        e = drag['edge']
        if e == 'in_l':
            ed['in_l'] = max(0.0, min(ed['out_l'], -delta))
        elif e == 'out_l':
            ed['out_l'] = max(ed['in_l'], min(179.0, -delta))
        elif e == 'in_r':
            ed['in_r'] = max(0.0, min(ed['out_r'], delta))
        elif e == 'out_r':
            ed['out_r'] = max(ed['in_r'], min(179.0, delta))
        update_range_lbl()
        band.queue_draw()
        schedule()

    def on_band_press(_w, ev):
        if ev.button != 1 or cur['key'] == MASTER:
            return False
        which = _band_hit(ev.x, ROW_W, st, cur['key'])
        if which is None:
            return False
        drag['edge'] = which
        apply_edge(ev.x)
        return True

    def on_band_move(_w, ev):
        if drag['edge']:
            apply_edge(ev.x)
            return True
        hot = _band_hit(ev.x, ROW_W, st, cur['key'])
        if hot != drag['hot']:
            drag['hot'] = hot
            band.queue_draw()
        return False

    def on_band_release(_w, _ev):
        if drag['edge']:
            drag['edge'] = None
            band.queue_draw()
            full_later()
            return True
        return False

    band.connect('draw', on_band)
    band.connect('button-press-event', on_band_press)
    band.connect('motion-notify-event', on_band_move)
    band.connect('button-release-event', on_band_release)

    # 底排：两个重置
    foot = Gtk.Box.new(Gtk.Orientation.HORIZONTAL, 8)
    right.add(foot)

    stat_lbl = ST.label('', dim=True)
    stat_lbl.set_hexpand(True)
    foot.add(stat_lbl)

    def reset_group():
        key = cur['key']
        for ch, _cn, _u, _s in CHANNELS:
            st[key][ch] = 0.0
        if key != MASTER:
            st[key].update(RANGE_DEFAULT)
        sync['busy'] = True
        for ch, _cn, _u, _s in CHANNELS:
            scales[ch].set_value(0)
            nums[ch].set_value(0)
        sync['busy'] = False
        update_status()
        update_range_lbl()
        chips.queue_draw()
        band.queue_draw()
        refresh(PREVIEW_EDGE, full=True)

    def reset_all():
        for key, _n, _c in RANGES:
            for ch, _cn, _u, _s in CHANNELS:
                st[key][ch] = 0.0
            if key != MASTER:
                st[key].update(RANGE_DEFAULT)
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
        n = sum(1 for ch, _cn, _u, _s in CHANNELS
                if abs(st[cur['key']][ch]) > 1e-9)
        name = RANGE_NAME[cur['key']]
        if n == 0:
            txt = _('%s · 未改动') % name
        else:
            txt = _('%s · 已改 %d 项') % (name, n)
        stat_lbl.set_text(txt)

    def show_group():
        key = cur['key']
        sync['busy'] = True
        for ch, _cn, _u, _s in CHANNELS:
            scales[ch].set_value(st[key][ch])
            nums[ch].set_value(st[key][ch])
        sync['busy'] = False
        update_status()
        update_range_lbl()
        chips.queue_draw()
        band.queue_draw()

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
                Gimp.message('hue live: %s' % exc)
                ctx['live'] = None
        if parea is None:      # 无预览版：连像素都不读
            return False
        try:
            w, h, rgba = preview_rgba(image, drawable, st, edge)
            ctx['pixbuf'] = _pixbuf(rgba, w, h)
        except Exception as exc:
            Gimp.message('hue/saturation preview: %s' % exc)
            return False
        parea.queue_draw()
        return False

    ctx['refresh'] = refresh
    if compact:
        # 只在无预览版开实时：带预览版已有缩略图，再算一遍纯属浪费
        ctx['live'] = LC.attach(image, drawable, OP, lambda: state_props(st))
    ctx['text'] = lambda: format_state(st)
    # 回归用的把手：改一个滑块，看另一边的数值框有没有跟着动
    def _set_edge(name, val):
        st[cur['key']][name] = float(val)
        update_range_lbl()
        band.queue_draw()

    ctx['set_val'] = set_val
    ctx['set_edge'] = _set_edge
    ctx['hit_edge'] = lambda x: _band_hit(x, ROW_W, st, cur['key'])
    ctx['apply_edge'] = apply_edge
    ctx['drag'] = drag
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

class HueSaturationPlugin(Gimp.PlugIn):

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
        procedure.set_menu_label(NPV.label(_('色相/饱和度（UI）'), compact))
        procedure.set_documentation(
            _('Hue/Saturation: one global set plus six hue ranges'),
            _('One global H/S/L set plus six hue ranges (red, yellow, green, '
              'cyan, blue, magenta), each keeping its own values; all of them '
              'act at once. The dialog shows one range at a time, the way the '
              'classic editor does.'),
            name)
        procedure.set_attribution('SuperMrWang', 'SuperMrWang', '2026')

        procedure.add_string_argument(
            'params', _('Parameters'),
            _('One global and six per-range H/S/L sets plus four boundaries '
              'each, as "m 0 0 0|red 0 0 0 15 15 45 45|..."; used only when '
              'the plug-in runs non-interactively. The older "o N|..." form is '
              'still accepted and converted to a zero inner span with outer = '
              '60*(1+N/100).'),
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

        procedure.add_menu_path('<Image>/SuperMrWang/Color/Hue')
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
            Gimp.message('hue/saturation: %s' % exc)
            return procedure.new_return_values(
                Gimp.PDBStatusType.EXECUTION_ERROR, GLib.Error(str(exc)))


if __name__ == '__main__':
    Gimp.main(HueSaturationPlugin.__gtype__, _sys.argv)
