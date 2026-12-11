#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""===========================================================================
 SuperMrWang · 直方图观察 / Histogram Scope —— GIMP 3 Python 插件
 ---------------------------------------------------------------------------
 purpose   同一张图，切到九个色彩空间看它的分布。不是「画一条直方图」那么
           简单——RGB 里挤成一团的两块颜色，到 Lab 的 a* 轴上可能是分开的；
           HSL 里 L 全堆在 50% 附近，换到 HSV 就散开了。这些差别靠眼睛看原图
           看不出来，靠一条直方图也看不出来，得能当场换空间。

 九个空间
           RGB / HSV / HSL / HSI / HSY / Lab / LCh / XYZ / CMYK

           RGB、Lab、LCh、XYZ、HSL、HSV、CMYK 走 babl 的目标格式读缩略像素，
           白点、ICC、gamma 口径都在 babl 里，和算子同一条路。HSI / HSY 没有
           babl 格式，用 common/color-levels.h 的公式从 RGB 算。

 取色联动
           鼠标在直方图上移动 → 那一桶里是哪些像素 → 它们的平均色。底部按
           分量各给一个色块和占比：Lab 的 L*=54 那一桶平均是什么颜色、占了
           多少像素，直接读得出来。点一下锁住，再点取消。

 显示模式
           叠加：所有分量画在同一片区域，共享纵轴（能比相对大小）
           分栏：每个分量一条横带，各自归一化（能看清各自形状）
           色相通道用彩虹填充；Lab 的 a*/b* 用绿→品红 / 蓝→黄。

 为什么纵轴要按空间独立归一化
           九个空间的上限差了三个数量级（RGB 0…255、Lab L 0…100、XYZ 白
           0.8249）。统一刻度的话，切空间时柱子「变矮」不是数据变了，是刻度
           换了。叠加模式共享纵轴是为了能比大小，分栏模式各自归一化是为了
           看形状——两种需求本来就冲突，所以做成开关。

 尺寸
           高度跟其他对话框一样取屏幕的 1/2（lb_style.fit_dialog），宽度由
           内容撑开。可拉伸。

 license   GPL-3.0-or-later，见工程根目录 LICENSE
 ==========================================================================="""

import os
import sys

import gi
gi.require_version('Gimp', '3.0')
gi.require_version('Gtk', '3.0')
gi.require_version('Gdk', '3.0')
gi.require_version('Gegl', '0.4')
import cairo                                              # noqa: E402
from gi.repository import Gimp, Gtk, Gdk, GLib, GObject, Gegl   # noqa: E402

_HERE = os.path.dirname(os.path.abspath(__file__))
for _cand in (os.path.join(_HERE, '_shared'),
              os.path.normpath(os.path.join(_HERE, '..', '_shared'))):
    if os.path.isdir(_cand) and _cand not in sys.path:
        sys.path.append(_cand)

import lb_style as ST                    # noqa: E402
import lb_i18n as I18N                   # noqa: E402
import mask_io as MI                     # noqa: E402
import hist_space as HS                  # noqa: E402

_ = I18N._

PROC = 'lb-plugin-histogram-scope'
SAMPLE_EDGE = 512          # 采样缩略的长边：26 万像素，够稳又不卡
MIN_W = 680
HIST_MIN_H = 230
PICK_H = 50                    # 两行：取色/提示 + 空间说明
# 分栏每带的目标高度。半屏（516）装不下三带 ×86 + 画布 pad，所以比别的
# 调色框多留一截；CMYK 四带再多一带的高度和多一行的统计，在 wanted_height 里加。
EXTRA_H = 104
SPLIT_BAND_H = 86
PAD_T, PAD_B = 6.0, 18.0

RESP_INSERT = 1

BG = (0.100, 0.105, 0.115)
INK = (0.92, 0.94, 0.96)


# ---- 数值格式 ---------------------------------------------------------------

def fmt_num(v, span):
    """按量纲挑小数位：RGB 给 1 位够用，XYZ 给 1 位就全成 0.0 了。"""
    span = abs(float(span))
    if span > 200.0:
        return '%.0f' % v
    if span >= 100.0:
        return '%.1f' % v
    if span >= 10.0:
        return '%.2f' % v
    if span >= 1.0:
        return '%.3f' % v
    return '%.4f' % v


def _show_clipped(cr, text, max_w):
    """在当前 pen 位置画文字，超出 max_w 就截断加省略号。

    cairo 没有 Gtk.Label 的 ellipsize，底部说明又必须待在单行（第二行只有
    9px 高，换行会盖住取色条）。按字符逐个量，第一次超宽就退一格加「…」。
    """
    if cr.text_extents(text).width <= max_w:
        cr.show_text(text)
        return
    ell = '\u2026'
    ell_w = cr.text_extents(ell).width
    out = ''
    for ch in text:
        if cr.text_extents(out + ch).width + ell_w > max_w:
            break
        out += ch
    cr.show_text(out + ell)


def _thumb3(raw, w, h):
    """RGBA u8 → 三通道。取色只认 RGB，第四通道在这里剥掉，下游不用猜步长。"""
    if HS.have_numpy():
        import numpy as np
        a = np.frombuffer(raw, dtype=np.uint8).reshape(-1, 4)
        return a[:, :3].copy()
    out = bytearray(w * h * 3)
    for i in range(w * h):
        out[i * 3:i * 3 + 3] = raw[i * 4:i * 4 + 3]
    return bytes(out)


# ---- 采样 -------------------------------------------------------------------

def take(drawable, key):
    """读一次缩略，同时拿到 RGB（取色用）和目标空间的分量。

    两件事共用同一份缩略，这是「桶里的像素」和「那个像素的颜色」能对上的
    前提。分两次读即使尺寸相同，重采样也不保证逐像素一致。
    """
    sp = HS.space(key)
    fmts = ["R'G'B'A u8"]
    if sp['fmt']:
        fmts.append(sp['fmt'])
    data, w, h = MI.read_drawable_formats(drawable, fmts, SAMPLE_EDGE)

    thumb = _thumb3(data["R'G'B'A u8"], w, h)
    if sp['fmt']:
        comps = HS.parse_babl(key, data[sp['fmt']], w, h)
    else:
        comps = HS.comps_from_rgb(key, thumb, w, h)

    bins, stats = {}, {}
    for c in sp['comps']:
        name, _label, lo, hi, col = c
        vals = comps.get(name)
        if vals is None:
            continue
        bins[name] = HS.histogram(vals, lo, hi)
        # 色相是环形量：线性均值会把 0° 和 359° 平均成 180°（正好反色）。
        stats[name] = HS.stats(vals, lo, hi, circular=(col == 'rainbow'))
    return {'w': w, 'h': h, 'thumb': thumb, 'comps': comps,
            'bins': bins, 'stats': stats, 'key': key}


# ---- 绘图 -------------------------------------------------------------------

def _smooth(bins):
    """显示用的 5 点滑动平均（权重 1-2-3-2-1）。

    采样只有 26 万像素，稀疏区间里经常出现「1 个像素、旁边 0」的孤立尖刺，
    画出来像故障而不像分布。CMYK 更明显：ICC 转换把值量化到有限几级，
    曲线本身就是锯齿。平滑只影响画法，统计和取色一律用原始计数。
    """
    n = len(bins)
    if n == 0:
        return bins
    w = (1, 2, 3, 2, 1)
    out = [0.0] * n
    for i in range(n):
        acc = 0.0
        for k, wt in zip((-2, -1, 0, 1, 2), w):
            j = min(n - 1, max(0, i + k))
            acc += bins[j] * wt
        out[i] = acc / 9.0
    return out


def _band(cr, x0, y0, w, h, snap, comp, ctx, shared_peak, active,
          overlay=False):
    """画一个分量的一条横带。"""
    name, label, lo, hi, col = comp
    raw = snap['bins'].get(name) or []
    if not raw:
        return
    bins = _smooth(raw)
    peak = shared_peak or (max(bins) or 1)
    bw = w / float(HS.BINS)
    base = y0 + h - 1

    # 基线：没有它，稀疏区间看起来像浮在半空的碎片
    cr.set_source_rgba(1, 1, 1, 0.10)
    cr.set_line_width(1.0)
    cr.move_to(x0, base + 0.5)
    cr.line_to(x0 + w, base + 0.5)
    cr.stroke()

    if col == 'rainbow':
        # 色相通道逐柱取色。cairo 一次 fill 只用最后一个 source，攒完路径
        # 再 fill 会把整片刷成同一种颜色，所以必须逐柱 fill。
        for i, cnt in enumerate(bins):
            if cnt <= 0:
                continue
            hh = (float(cnt) / peak) ** 0.5 * (h - 2)
            if hh < 0.5:
                continue
            cr.rectangle(i * bw, base - hh, max(bw, 1.0), hh)
            r, g, b = HS.hue_rgb(i / 255.0)
            cr.set_source_rgba(r, g, b, 0.78)
            cr.fill()
    else:
        for i, cnt in enumerate(bins):
            if cnt <= 0:
                continue
            hh = (float(cnt) / peak) ** 0.5 * (h - 2)
            if hh < 0.5:
                continue
            cr.rectangle(i * bw, base - hh, max(bw, 1.0), hh)
        # 叠加模式三条曲线压在一起，0.55 的不透明度会混成一片浑浊的黄褐；
        # 降到 0.40 再加一道顶部描边，既能看出体积又能分清是谁。
        cr.set_source_rgba(col[0], col[1], col[2], 0.40 if overlay else 0.58)
        cr.fill()
        if overlay:
            cr.set_source_rgba(col[0], col[1], col[2], 0.95)
            cr.set_line_width(1.2)
            cr.move_to(x0, base)
            for i, cnt in enumerate(bins):
                hh = (float(cnt) / peak) ** 0.5 * (h - 2) if cnt > 0 else 0.0
                cr.line_to(x0 + (i + 0.5) * bw, base - hh)
            cr.stroke()

    b = ctx.get('lock')
    if b is None:
        b = ctx.get('bin')
    if active and b is not None and 0 <= b < HS.BINS:
        x = x0 + (b + 0.5) * bw
        cr.set_source_rgba(1, 1, 1, 0.34)
        cr.set_line_width(1.0)
        cr.move_to(x, y0)
        cr.line_to(x, y0 + h)
        cr.stroke()
        if bins[b] > 0:
            hh = (float(bins[b]) / peak) ** 0.5 * (h - 2)
            cr.set_source_rgba(1, 1, 1, 0.20)
            cr.rectangle(x0 + b * bw, base - hh, max(bw, 1.0), hh)
            cr.fill()


def draw_view(cr, W, H, ctx):
    """整块面板的画法。屏幕上的 draw 回调和「插入为图层」共用这一个函数，
    所以插进去的图和看到的一定一致。"""
    cr.set_source_rgb(*BG)
    cr.rectangle(0, 0, W, H)
    cr.fill()

    snap = ctx.get('snap')
    if not snap:
        cr.set_source_rgba(*INK, 0.5)
        cr.select_font_face('Sans', cairo.FONT_SLANT_NORMAL,
                            cairo.FONT_WEIGHT_NORMAL)
        cr.set_font_size(11)
        cr.move_to(12, H / 2.0)
        cr.show_text(_("Nothing sampled yet."))
        return

    sp = HS.space(snap['key'])
    comps = sp['comps']
    pad_t, pad_b = 6.0, 18.0
    gh = max(20.0, H - pad_t - pad_b)

    if ctx['mode'] == 'split':
        n = len(comps)
        band = gh / n
        for i, c in enumerate(comps):
            active = True
            if ctx.get('bin') is not None or ctx.get('lock') is not None:
                active = (ctx.get('band') == i)
            _band(cr, 0, pad_t + i * band, W, band, snap, c, ctx, None, active)
            if i:
                cr.set_source_rgba(1, 1, 1, 0.07)
                cr.set_line_width(1.0)
                cr.move_to(0, pad_t + i * band)
                cr.line_to(W, pad_t + i * band)
                cr.stroke()
            # 通道名贴在带子左上角，分栏时没有它不知道哪条是谁
            cr.set_source_rgba(*INK, 0.55)
            cr.select_font_face('Sans', cairo.FONT_SLANT_NORMAL,
                                cairo.FONT_WEIGHT_BOLD)
            cr.set_font_size(10)
            cr.move_to(6, pad_t + i * band + 13)
            cr.show_text(_(c[1]))
            # 每带的量纲不一样（L* 0…100、a* −128…127），只在最底下标一个
            # 会把三条带都说成 0…100。
            if band > 42:
                cr.set_source_rgba(*INK, 0.34)
                cr.select_font_face('Sans', cairo.FONT_SLANT_NORMAL,
                                    cairo.FONT_WEIGHT_NORMAL)
                cr.set_font_size(9)
                cr.move_to(6, pad_t + i * band + 26)
                cr.show_text('%s \u2026 %s' % (
                    fmt_num(c[2], c[3] - c[2]),
                    fmt_num(c[3], c[3] - c[2])))
    else:
        peak = 1
        for c in comps:
            bins = snap['bins'].get(c[0]) or []
            if bins:
                peak = max(peak, max(bins))
        for c in comps:
            _band(cr, 0, pad_t, W, gh, snap, c, ctx, peak, True, overlay=True)

    # 横轴：叠加模式下三个分量量纲不同（L* 0…100、a* −128…127），共享一条
    # 横轴只能标相对位置，标某个分量的具体数字会把另外两条也说成那个量程。
    # 实际值在统计表里；分栏模式每带已经各自标过，这里不重复。
    if ctx['mode'] != 'split':
        cr.set_source_rgba(*INK, 0.42)
        cr.select_font_face('Sans', cairo.FONT_SLANT_NORMAL,
                            cairo.FONT_WEIGHT_NORMAL)
        cr.set_font_size(9)
        cr.move_to(5, H - 5)
        cr.show_text('0%')
        txt = '100%'
        ext = cr.text_extents(txt)
        cr.move_to(W - ext.width - 5, H - 5)
        cr.show_text(txt)

    # 外框
    cr.set_source_rgba(1, 1, 1, 0.14)
    cr.set_line_width(1.0)
    cr.rectangle(0.5, 0.5, W - 1, H - 1)
    cr.stroke()


def _pick_bin(x, W):
    b = int(x / max(1.0, W) * HS.BINS)
    return max(0, min(HS.BINS - 1, b))


PICK_ROW2_Y = 39
PICK_ROW1_H = 30           # 第一行（色块+读数）占用的高度，第二行从这往下


def _hue_mean_hidden(snap, sp):
    """色相均值是否被抑制。判据必须跟 _fmt_mean 一致：stats 里的 mean
    始终是数值（环形合向量算出来的），抑制是在显示层按合向量长度 r 做的。"""
    for c in sp['comps']:
        s = snap['stats'].get(c[0]) or {}
        if s.get('circular') and (s.get('r') or 0.0) < MEAN_R_MIN:
            return True
    return False


def draw_pick(cr, W, H, ctx):
    """底部两行：第一行取色（色块 + 读数 + 占比），第二行空间说明。

    空间说明原来是一个独立 Gtk.Label，跟取色条之间还有 6px 间距，且它
    自然宽会把窗口撑到 1000+。并进同一个 DrawingArea 后省掉一整行，高度
    还给直方图；「hue mean omitted」也放这里，表格右侧不用再留 260px。
    """
    cr.set_source_rgb(*BG)
    cr.rectangle(0, 0, W, H)
    cr.fill()

    snap = ctx.get('snap')
    sp = HS.space(snap['key']) if snap else None

    # 第二行：空间说明。色相均值被抑制时补一句，免得读者以为算不出来。
    if sp is not None:
        note_y = PICK_ROW2_Y
        cr.select_font_face('Sans', cairo.FONT_SLANT_NORMAL,
                            cairo.FONT_WEIGHT_NORMAL)
        cr.set_font_size(9)
        cr.set_source_rgba(*INK, 0.58)
        # 色相均值被抑制时改用短句，不拼接：HSV/HSL 的空间说明本身就快占满
        # 一行，再拼一句会被右边缘截断。抑制是更重要的信息，优先显示它。
        note = (_("hue mean omitted: pixels spread around the circle; "
                  "SD still tells how far they are spread")
                if _hue_mean_hidden(snap, sp) else _(sp['note']))
        cr.move_to(8, note_y)
        _show_clipped(cr, note, W - 16)

    b = ctx.get('lock')
    if b is None:
        b = ctx.get('bin')
    if not snap or b is None:
        cr.set_source_rgba(*INK, 0.58)
        cr.select_font_face('Sans', cairo.FONT_SLANT_NORMAL,
                            cairo.FONT_WEIGHT_NORMAL)
        cr.set_font_size(10)
        cr.move_to(8, 21)
        cr.show_text(_("Hover the histogram to read the colour of a bin."))
        return


    # 鼠标每动一格都要重算「这一桶里是哪些像素」，26 万次比较 × 分量数。
    # 桶号没变就直接用上一次的结果——移动时绝大多数帧都在同一个桶里。
    cache = ctx.get('pick_cache')
    if cache is not None and cache[0] == b:
        rows = cache[1]
    else:
        n_px = float(max(1, snap['w'] * snap['h']))
        span = _space_span(sp)
        rows = []
        for c in sp['comps']:
            name, label, lo, hi, _col = c
            vals = snap['comps'].get(name)
            if vals is None:
                continue
            idx = HS.bin_indices(vals, lo, hi, b)
            cnt = len(idx)
            rgb = HS.mean_rgb(snap['thumb'], idx) if cnt else None
            rows.append((_(label),
                         lo + (hi - lo) * (b + 0.5) / HS.BINS,
                         span,
                         100.0 * cnt / n_px,
                         rgb))
        ctx['pick_cache'] = (b, rows)

    x = 8.0
    cr.select_font_face('Sans', cairo.FONT_SLANT_NORMAL,
                        cairo.FONT_WEIGHT_NORMAL)
    cr.set_font_size(10)
    for label, val, span, pct, rgb in rows:
        # 色块。没有像素时画空格子而不是黑色——黑色是合法颜色，会把
        # 「这一桶是空的」伪装成「这一桶是黑的」。
        if rgb is not None:
            cr.set_source_rgb(rgb[0] / 255.0, rgb[1] / 255.0, rgb[2] / 255.0)
            cr.rectangle(x, 8, 18, 18)
            cr.fill()
        cr.set_source_rgba(1, 1, 1, 0.22)
        cr.set_line_width(1.0)
        cr.rectangle(x + 0.5, 8.5, 17, 17)
        cr.stroke()
        x += 24

        txt = '%s %s  %.1f%%' % (label, fmt_num(val, span), pct)
        cr.set_source_rgba(*INK, 0.86 if rgb is not None else 0.40)
        cr.move_to(x, 21)
        cr.show_text(txt)
        x += cr.text_extents(txt).width + 16
        if x > W - 40:
            break


# ---- 统计表 -----------------------------------------------------------------

STATS_ROW_H = 19
STATS_TOP = 28
STATS_PAD_L = 10
STATS_PAD_R = 10
# 六列铺满整行。色相均值的说明不再占右侧 260px（只有 HSV/HSL 用得上，
# 其余七个空间那块全空着），挪到底部取色条的第二行跟空间说明并排。
STATS_COL_WEIGHTS = (0.62, 1.18, 1.18, 1.00, 0.92, 1.00)
STATS_TITLES = ('', 'mean', 'med', 'SD', '5%', '95%')


def wanted_height(base, n_comp):
    """本面板的目标高度：半屏基准 + 分栏额外高 + 多出来的分量。

    别的调色框严格半屏；这里分栏要够三/四条带画曲线，所以多留 EXTRA_H。
    CMYK 四分量比三分量多一带曲线和一行统计，再补一份。
    """
    extra_bands = max(0, int(n_comp) - 3)
    return int(base) + EXTRA_H + extra_bands * (SPLIT_BAND_H + STATS_ROW_H)


def _stats_cols(W):
    """按面板实际宽度分配列宽，返回 (标题, 左边界, 右边界) 列表。

    不用 Label + 空格对齐：Pango 会把连续空格折成一个，%-8s 补出来的列就塌了；
    换成 U+00A0 之后又会在 monospace span 里丢掉中间的数字（都实测过）。
    cairo 画就没有这些规则，坐标是多少就是多少。

    左边留 10px：从 x=0 起画的话，字形左侧的 bearing 会落到 clip 外面，
    R/G/B 只剩右半边（真机截图上「G」看着像个残缺的 C）。
    """
    usable = max(320.0, float(W) - STATS_PAD_L - STATS_PAD_R)
    total = sum(STATS_COL_WEIGHTS)
    out = []
    x = float(STATS_PAD_L)
    for title, weight in zip(STATS_TITLES, STATS_COL_WEIGHTS):
        x1 = x + usable * weight / total
        out.append((title, x, x1))
        x = x1
    return out

# 合向量长度低于这个值就不报色相均值。r 是「像素在环上有多集中」：r=1 是
# 全同一个色相，r=0 是摊满整圈。0.35 大约对应 SD 83°——超过这个角度，
# 「平均方向」已经是几个峰的残差，报出来会指到一个画面里根本不存在的颜色
# （实测：一张橙色为主、掺了蓝色的照片报出 324° 品红）。
MEAN_R_MIN = 0.35


def _space_span(sp):
    """整个空间共用的小数位基准：取各分量里最窄的量程。

    按分量各算各的会出现「L* 50.7 / a* 13 / b* 10」这种一行里小数位不齐的
    情况，看着像数据有问题。同一个空间统一一套精度，齐整比省两个字符重要。
    """
    return min(abs(float(hi) - float(lo)) for _n, _l, lo, hi, _c in sp['comps'])


def _fmt_opt(v, span):
    """None 显示成「—」。色相的中位数/分位数在环上没有定义，不能编一个数。"""
    return '\u2014' if v is None else fmt_num(v, span)


def _fmt_mean(s, span):
    """色相均值：分布太散时同样显示「—」。

    环形均值只在有主方向时才有意义。多峰互相抵消后 atan2 仍会给出一个
    角度，但它描述的是残差不是画面，所以按合向量长度截断。
    """
    if s.get('circular') and (s.get('r') or 0.0) < MEAN_R_MIN:
        return None
    return _fmt_opt(s['mean'], span)


def draw_stats(cr, W, H, ctx):
    cr.set_source_rgb(*BG)
    cr.rectangle(0, 0, W, H)
    cr.fill()
    snap = ctx.get('snap')
    if not snap:
        return
    sp = HS.space(snap['key'])
    cr.select_font_face('Monospace', cairo.FONT_SLANT_NORMAL,
                        cairo.FONT_WEIGHT_NORMAL)
    cr.set_font_size(10)

    cols = _stats_cols(W)
    for title, x0, _x1 in cols:
        if not title:
            continue
        cr.set_source_rgba(*INK, 0.50)
        cr.move_to(x0, STATS_TOP - 13)
        cr.show_text(title)

    y = STATS_TOP
    span = _space_span(sp)
    for c in sp['comps']:
        name, label, lo, hi, _col = c
        s = snap['stats'].get(name)
        if not s:
            continue
        mean_txt = _fmt_mean(s, span)
        vals = [_(label),
                mean_txt, _fmt_opt(s['median'], span),
                _fmt_opt(s['std'], span), _fmt_opt(s['p05'], span),
                _fmt_opt(s['p95'], span)]
        for (title, x0, x1), v in zip(cols, vals):
            if not v:
                continue
            if title:
                ext = cr.text_extents(v)
                cr.move_to(x1 - ext.width, y)
                cr.set_source_rgba(*INK, 0.88)
            else:
                cr.move_to(x0, y)
                cr.set_source_rgba(*INK, 0.80)
            cr.show_text(v)
        y += STATS_ROW_H

    # 「—」的解释挪到底部取色条第二行（draw_pick）。表格六列现在铺满整行，
    # 右侧没有空位了；而那块地方七个空间原本都空着，为它留 260px 不值。

# ---- 对话框 -----------------------------------------------------------------

def build_dialog(image, drawable, key='lab'):
    dlg = Gtk.Dialog.new()
    dlg.set_title(_("Histogram Scope"))
    dlg.add_button(_("Insert as layer"), RESP_INSERT)
    dlg.add_button(_("Close"), Gtk.ResponseType.CLOSE)
    dlg.set_default_response(Gtk.ResponseType.CLOSE)

    area = dlg.get_content_area()
    # 所有内容先进一个 Box，最后整块交给 ST.skin_dialog 收进卡片。直接往
    # content area 里塞散件的话，贴皮拿不到「一块内容」，只能退回裸 GTK 表单。
    body = Gtk.Box.new(Gtk.Orientation.VERTICAL, 6)
    area.add(body)

    top = Gtk.Box.new(Gtk.Orientation.HORIZONTAL, 8)
    body.add(top)

    top.add(Gtk.Label.new(_("Space")))
    combo_space = Gtk.ComboBoxText.new()
    for s in HS.SPACES:
        combo_space.append(s['key'], _(s['title']))
    combo_space.set_active_id(key)
    top.add(combo_space)

    top.add(Gtk.Label.new(_("Layout")))
    combo_mode = Gtk.ComboBoxText.new()
    combo_mode.append('overlay', _("Overlay"))
    combo_mode.append('split', _("Split"))
    combo_mode.set_active_id('overlay')
    top.add(combo_mode)

    btn_refresh = Gtk.Button.new_with_label(_("Refresh"))
    top.pack_end(btn_refresh, False, False, 0)

    hist = Gtk.DrawingArea.new()
    hist.set_size_request(MIN_W, HIST_MIN_H)
    hist.set_hexpand(True)
    hist.set_vexpand(True)
    hist.add_events(Gdk.EventMask.BUTTON_PRESS_MASK |
                    Gdk.EventMask.POINTER_MOTION_MASK |
                    Gdk.EventMask.LEAVE_NOTIFY_MASK)
    body.add(hist)

    stats_area = Gtk.DrawingArea.new()
    stats_area.set_hexpand(True)
    body.add(stats_area)

    pick = Gtk.DrawingArea.new()
    pick.set_size_request(MIN_W, PICK_H)
    pick.set_hexpand(True)
    body.add(pick)

    ctx = {'snap': None, 'key': key, 'mode': 'overlay',
           'bin': None, 'lock': None, 'band': 0, 'pick_cache': None,
           'insert': None, 'redraw': None, 'inserted': 0}

    def resample():
        try:
            ctx['snap'] = take(drawable, ctx['key'])
        except Exception as exc:
            ctx['snap'] = None
            Gimp.message('histogram-scope: %s' % exc)
        ctx['pick_cache'] = None
        sp = HS.space(ctx['key'])
        # 统计区的高度跟着分量数走（CMYK 四行、其余三行），不然 CMYK 会被
        # 裁掉一行，或者三行的空间留一条空白。
        stats_area.set_size_request(
            -1, STATS_TOP + len(sp['comps']) * STATS_ROW_H + 4)
        hist.queue_draw()
        pick.queue_draw()
        stats_area.queue_draw()

    def on_space(_w):
        ctx['key'] = combo_space.get_active_id() or 'lab'
        ctx['bin'] = None
        ctx['lock'] = None
        resample()
        # CMYK 四分量比其余多一带曲线 + 一行统计，切过去要加高，否则第四
        # 行统计和第四条带被挤掉。refit 是纯函数算目标高 + 只改高度的回调，
        # 由 build_dialog 注入（要用 dlg 和屏幕可用区）。
        if ctx.get('refit'):
            ctx['refit'](len(HS.space(ctx['key'])['comps']))

    def on_mode(_w):
        ctx['mode'] = combo_mode.get_active_id() or 'overlay'
        hist.queue_draw()

    def band_at(y, ah):
        if ctx['mode'] != 'split' or not ctx['snap']:
            return 0
        n = len(HS.space(ctx['snap']['key'])['comps'])
        pad_t, pad_b = 6.0, 18.0
        gh = max(20.0, ah - pad_t - pad_b)
        return max(0, min(n - 1, int((y - pad_t) / max(1.0, gh / n))))

    def on_motion(w, ev):
        aw = w.get_allocated_width()
        ah = w.get_allocated_height()
        ctx['bin'] = _pick_bin(ev.x, aw)
        ctx['band'] = band_at(ev.y, ah)
        w.queue_draw()
        pick.queue_draw()
        return False

    def on_leave(w):
        ctx['bin'] = None
        w.queue_draw()
        pick.queue_draw()
        return False

    def on_press(w, ev):
        aw = w.get_allocated_width()
        b = _pick_bin(ev.x, aw)
        ctx['lock'] = None if ctx['lock'] == b else b
        ctx['bin'] = b
        ctx['band'] = band_at(ev.y, w.get_allocated_height())
        w.queue_draw()
        pick.queue_draw()
        return True

    combo_space.connect('changed', on_space)
    combo_mode.connect('changed', on_mode)
    btn_refresh.connect('clicked', lambda _w: resample())
    hist.connect('draw', lambda w, cr: draw_view(
        cr, w.get_allocated_width(), w.get_allocated_height(), ctx) or False)
    hist.connect('size-allocate', lambda *_a: hist.queue_draw())
    hist.connect('motion-notify-event', on_motion)
    hist.connect('leave-notify-event', on_leave)
    hist.connect('button-press-event', on_press)
    pick.connect('draw', lambda w, cr: draw_pick(
        cr, w.get_allocated_width(), w.get_allocated_height(), ctx) or False)
    pick.connect('size-allocate', lambda *_a: pick.queue_draw())
    stats_area.connect('draw', lambda w, cr: draw_stats(
        cr, w.get_allocated_width(), w.get_allocated_height(), ctx) or False)

    def insert():
        # 窗口没显示时 allocated 是 1，不能直接拿它建图层，否则插进去的是
        # 一个 1×1 的点。退回最小尺寸。
        aw = max(MIN_W, hist.get_allocated_width() or 0)
        ah = max(HIST_MIN_H, hist.get_allocated_height() or 0)
        surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, aw, ah)
        draw_view(cairo.Context(surf), aw, ah, ctx)
        surf.flush()
        src = surf.get_data()
        stride = surf.get_stride()
        raw = bytearray(aw * ah * 4)
        for y in range(ah):
            off = y * stride
            raw[y * aw * 4:(y + 1) * aw * 4] = src[off:off + aw * 4]
        out = bytearray(aw * ah * 4)
        out[0::4] = raw[2::4]          # cairo 的 ARGB32 在小端是 BGRA
        out[1::4] = raw[1::4]
        out[2::4] = raw[0::4]
        out[3::4] = b'\xff' * (aw * ah)

        sp = HS.space(ctx['key'])
        layer = Gimp.Layer.new(image, _("Histogram · %s") % _(sp['title']),
                               aw, ah, Gimp.ImageType.RGBA_IMAGE, 100.0,
                               Gimp.LayerMode.NORMAL)
        image.insert_layer(layer, None, 0)
        layer.get_buffer().set(Gegl.Rectangle.new(0, 0, aw, ah),
                               "R'G'B'A u8", bytes(out))
        ctx['inserted'] = ctx.get('inserted', 0) + 1
        Gimp.displays_flush()

    # 「插入」不关窗：用户可能换个空间再插一张。所以插入动作挂到 ctx 上，
    # 由 show_dialog 的循环调用，而不是在 response 里顺手做——response 里做
    # 的话，循环再 run 一次会显得像没反应，而且插入和关窗两条路会各写一遍。
    def redraw():
        hist.queue_draw()
        pick.queue_draw()

    ctx['redraw'] = redraw
    ctx['insert'] = insert

    dlg.set_resizable(True)

    # 本面板高度策略：半屏基准 + EXTRA_H（分栏三带）+ 多出来的分量。传给
    # fit_dialog / follow_monitor，换屏时也按这个算，不会掉回纯半屏。
    n0 = len(HS.space(key)['comps'])
    def height_fn(wa, _n=[n0]):
        return wanted_height(ST._target_height(wa), _n[0])

    # fit_dialog 必须在 skin_dialog 之前：贴皮里的 _style_action_buttons
    # 也会调一次，而它是幂等的（第二次返回 None）。放在后面就永远拿不到
    # 高度，set_default_size 那行不会执行，面板一直被内容顶着。
    h = ST.fit_dialog(dlg, height_fn=height_fn)
    ST.skin_dialog(dlg, body)
    # 宽度自己定：fit_dialog 给的是 -1（内容自然宽），九个空间的统计行长度
    # 和说明文字差得远，按内容算出来 584…1024 都有，切空间时窗口会跳。
    if h:
        dlg.set_default_size(MIN_W, h)

    # 注册换屏跟随，用本面板的高度策略（fit_dialog 只定开局，不装跟随）。
    ST.follow_monitor(dlg, height_fn=height_fn)

    # 切空间时 CMYK 四分量要加高。refit 只改高度（宽度锁 MIN_W），改前先
    # note_own_resize 登记，免得被 follow_monitor 当成用户拖边框。
    def refit(n_comp):
        _n[0] = n_comp
        wa = ST.screen_workarea(dlg)
        target = height_fn(wa)
        if target is None:
            return
        ST.note_own_resize(dlg, target)
        try:
            dlg.resize(MIN_W, int(target))
        except Exception:
            pass
    ctx['refit'] = refit
    resample()
    return dlg, ctx


def show_dialog(image, drawable, key='lab'):
    dlg, ctx = build_dialog(image, drawable, key)
    dlg.show_all()
    try:
        gi.require_version('GimpUi', '3.0')
        from gi.repository import GimpUi
        GimpUi.init(PROC)
        GimpUi.window_set_transient(dlg)
    except Exception:
        pass
    try:
        # 插入图层不关窗：用户可能换个空间再插一张，所以要把「插入」当成
        # 一次普通动作继续跑循环，只有关闭才真的退出。
        while True:
            resp = dlg.run()
            if resp == RESP_INSERT:
                try:
                    ctx['insert']()
                except Exception as exc:
                    Gimp.message('histogram-scope: %s' % exc)
                continue
            break
    finally:
        dlg.destroy()
    return ctx


# ---- 过程注册 ---------------------------------------------------------------

class HistogramScopePlugin(Gimp.PlugIn):

    def do_set_i18n(self, procname):
        return True, 'gegl-color-ops', None

    def do_query_procedures(self):
        return [PROC]

    def do_create_procedure(self, name):
        procedure = Gimp.ImageProcedure.new(
            self, name, Gimp.PDBProcType.PLUGIN, self.run, None)
        procedure.set_image_types("RGB*")
        procedure.set_sensitivity_mask(Gimp.ProcedureSensitivityMask.DRAWABLE)
        procedure.set_menu_label(_("Histogram Scope..."))
        procedure.set_documentation(
            "Read the distribution of a picture in nine colour spaces, and "
            "see what colour a histogram bin actually is",
            "一张图，九个空间：RGB、HSV、HSL、HSI、HSY、Lab、LCh、XYZ、CMYK。"
            "Lab、LCh、XYZ、HSL、HSV、CMYK 走 babl 的目标格式读缩略像素，白点、"
            "ICC、gamma 口径和滤镜同一条路；HSI / HSY 没有 babl 格式，用和色阶"
            "算子同一份公式从 RGB 算。鼠标停在某一桶上，底部读出那批像素的平均色"
            "和占比，点一下锁住。色相走环形统计，中位数和分位数在环上没有定义。",
            name)
        procedure.set_attribution("SuperMrWang", "SuperMrWang", "2026")
        procedure.add_string_argument(
            "space", _("Space"),
            _("Which space to sample when there is no dialog: rgb, hsv, hsl, "
              "hsi, hsy, lab, lch, xyz or cmyk."),
            "lab", GObject.ParamFlags.READWRITE)
        procedure.add_menu_path("<Image>/SuperMrWang/Observe")
        procedure.add_menu_path("<Layers>/SuperMrWang/Observe")
        return procedure

    def run(self, procedure, run_mode, image, drawables, config, data):
        if image is None or not drawables:
            return procedure.new_return_values(
                Gimp.PDBStatusType.CALLING_ERROR,
                GLib.Error(_("No image or no layer selected")))
        drawable = drawables[0]
        if drawable.is_group():
            return procedure.new_return_values(
                Gimp.PDBStatusType.CALLING_ERROR,
                GLib.Error(_("A layer group has no pixels of its own; pick a "
                             "raster layer.")))

        key = (config.get_property("space") or 'lab').lower()
        if key not in HS.BY_KEY:
            key = 'lab'

        try:
            if run_mode == Gimp.RunMode.INTERACTIVE:
                ctx = show_dialog(image, drawable, key)
                # 观察面板本身不改图。一次都没「插入为图层」就等于什么都没做，
                # 返回 CANCEL，免得在撤销栈里留一条空记录；插过才算 SUCCESS。
                status = (Gimp.PDBStatusType.SUCCESS if ctx.get('inserted')
                          else Gimp.PDBStatusType.CANCEL)
                return procedure.new_return_values(status, GLib.Error())

            # 非交互：不出窗口，直接把统计和直方图当图层插进去
            snap = take(drawable, key)
            sp = HS.space(key)
            parts = []
            for c in sp['comps']:
                s = snap['stats'].get(c[0])
                if s:
                    parts.append('%s %.2f' % (_(c[1]), s['mean']))
            Gimp.message(_("Histogram (%s): %s") % (_(sp['title']),
                                                    ', '.join(parts)))
            return procedure.new_return_values(
                Gimp.PDBStatusType.SUCCESS, GLib.Error())
        except Exception as exc:
            Gimp.message('histogram-scope: %s' % exc)
            return procedure.new_return_values(
                Gimp.PDBStatusType.EXECUTION_ERROR, GLib.Error(str(exc)))


if __name__ == '__main__':
    Gimp.main(HistogramScopePlugin.__gtype__, sys.argv)
