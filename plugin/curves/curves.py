#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""===========================================================================
 SuperMrWang · 曲线 / Curves
 ---------------------------------------------------------------------------
 菜单     SuperMrWang → Curves → LAB / LCh / HSV / CMYK / LCh Pull…
 过程     lb-plugin-curves-lab / -lch / -hsv / -cmyk / -lchpull
 算子     lb:lab-curves / lb:lch-curves / lb:hsv-curves / lb:cmyk-curves
          / lb:lch-pull

 LCh Pull 是同一个对话框的第五个空间，但曲线的含义不同：那个空间的三条
 曲线横轴**都是色相**，纵轴是偏移（0.5 = 不动），所以它上面多一行「牵引」
 ——在色相条上点一个中心、填三个位移和一个窗口宽度，点「加入」就把一个
 高斯窗口同时写进三条曲线。曲线仍然是可编辑的结果，牵引只是写入方式。
 再下一行是「限制」：彩度区间 × 明度区间，各自带柔化，决定哪些像素准变。
 曲线管「这个色相怎么变」，限制管「这个色相里谁准变」，两件事分开。

 LCh Pull is the fifth space of the same dialog, but its three curves share
 ONE x axis (hue) and their y axis is an offset. That space therefore gets an
 extra "Pull" row: pick a hue centre, set three offsets and a window width,
 click Add, and one Gaussian lands on all three curves at once. Under it sits
 a "Limit" row — a chroma range and a lightness range with feathers — which
 decides which pixels are allowed to change at all.

 对话框是曲线的编辑界面，算子才是干活的那一层。对话框只做三件事：把控制点
 画出来、让用户拖、把结果写成算子认的字符串挂到图层滤镜栈上。像素计算一行
 都不在 Python 里——所以对话框里看到的曲线和最终结果必然一致（两边同算法，
 见 _shared/curve_math.py 与 common/curve.h 的对拍）。

 The dialog only edits control points and writes the string the operator
 understands; not a single pixel is computed in Python, so what the graph
 shows and what the filter does cannot drift apart.

 三个坑（都在代码里绕开了）：
 · 预览要多挂一条临时图层再烘焙。GEGL 滤镜是显示层，直接读 drawable 拿到
   的是**没有滤镜**的原始像素；必须 merge_filter 之后才读得到结果。
 · 临时图层会进 undo 历史，用 undo_disable/enable 包住，否则用户按一次
   撤销只撤掉了看不见的预览层。
 · 色相分量是**偏移曲线**（0.5 = 不偏），不是对角线。画对角线就成了整体
   旋转 + 接缝，见 common/curve.h 的说明。

 license  GPL-3.0-or-later，见工程根目录 LICENSE
 ============================================================================"""

import math as _math
import os as _os
import sys as _sys

import gi
gi.require_version('Gimp', '3.0')
gi.require_version('Gegl', '0.4')
from gi.repository import Gimp, GLib, GObject, Gegl          # noqa: E402

_here = _os.path.dirname(_os.path.abspath(__file__))
for _cand in (_here,
              _os.path.join(_here, '_shared'),
              _os.path.normpath(_os.path.join(_here, '..', '_shared')),
              # 预设表在源码树里是 curves/presets/curves-presets/，装到 GIMP
              # 之后是平级的 plug-ins/curves-presets/（install-plugin.sh 把
              # curves/<空间>/<插件>/ 一律按 basename 平铺），而单插件包和整包
              # 又把它放在 presets/curves-presets/ 下。四处都试一遍：
              _os.path.join(_here, 'presets', 'curves-presets'),
              _os.path.normpath(_os.path.join(_here, '..', 'curves-presets')),
              _os.path.normpath(_os.path.join(_here, '..', 'presets',
                                              'curves-presets'))):
    if _os.path.isdir(_cand) and _cand not in _sys.path:
        _sys.path.append(_cand)

try:
    from lb_i18n import _                       # noqa: F811
except Exception:
    def _(s):
        return s

import curve_apply as CA                       # noqa: E402  滤镜挂载（与预设共用）
import curve_math as CM                        # noqa: E402
import mask_io as MI                           # noqa: E402
import preview_geom as PG                      # noqa: E402  预览按当前屏算尺寸

# 预设表是可选依赖：装漏了（或只拷了 curves.py 一个文件）不该让曲线对话框
# 打不开——没有预设表就只是没有那个下拉框。presets_data 不 import gi，
# 所以这里 import 它不会拖进第二条 GIMP 启动路径。
try:
    import presets_data as PD                  # noqa: E402
except Exception:                              # pragma: no cover
    PD = None

PROCS = [
    ('lb-plugin-curves-lab', 'lab'),
    ('lb-plugin-curves-lch', 'lch'),
    ('lb-plugin-curves-hsv', 'hsv'),
    ('lb-plugin-curves-cmyk', 'cmyk'),
    ('lb-plugin-curves-lchpull', 'lchpull'),
]

# ---- 无预览变体 / the no-preview variants -------------------------------
#
# 菜单里每个空间再来一份「NoPreview」：同一套曲线、同一套实时画布同步，
# 只是不要对话框里那张缩略图。原图层上已经插着临时副本、主画布跟着拖，
# 缩略图是第二份相同的信息 —— 拿掉它，对话框从两栏缩成一块画布，
# 在窄屏和小笔记本上更好放。算子、参数、结果完全一致，只是界面不同。
#
# Same curves, same live canvas sync, minus the thumbnail. The canvas already
# follows every drag (live_begin inserts a temp copy above the layer), so the
# preview image was a second copy of the same information.
NP_SUFFIX = '-nopreview'
NOPREVIEW = [(name + NP_SUFFIX, space) for name, space in PROCS]
PROC2SPACE = dict(PROCS + NOPREVIEW)


def is_nopreview(name):
    return (name or '').endswith(NP_SUFFIX)

PULL_SPACE = 'lchpull'     # 带「吸管牵引」的那个空间 / the space with pulls
PULL_STRIP_W = 340         # 色相条宽度 / hue strip width
PULL_STRIP_H = 24

PRESET_CUSTOM = 'custom'   # 预设下拉的「自己拖」项 / the hand-edited entry


def _is_preset_sep(model, it, _data=None):
    """ComboBoxText 的空文本行当分隔线用（GTK 没有 append_separator）。"""
    try:
        return (model.get_value(it, 1) or '') == ''
    except Exception:
        return False

LIVE_LAYER_NAME = '__curves_live_canvas__'   # 临时预览层，退出对话框一定删掉
PREVIEW_EDGE = PG.edge(560)   # 4K 屏约 1163，1920 屏保持 560
GRAPH = 380            # 曲线画布边长：曲线要能看出过冲和折点的位置
GRAPH_NP = 480         # 无预览版画布的下限（小屏 / 拿不到显示器时用这个）
NP_CANVAS_MIN = 360    # 屏幕实在太矮时的硬底线：放得下比画布大更重要
NP_CANVAS_MAX = 1000   # 再大就只是空放大：1000 px 里曲线和抓点已经够用
NP_MARGIN_W = 24       # 左右留给窗口边框/阴影
NP_MARGIN_H = 48       # 上下留给标题栏和任务栏余量，别让窗口被顶出屏
GPAD = 9               # 画布内边距：端点画在 0/1 上，不留边会被框裁掉半个圆
HIT = 12               # 抓点的半径（px）
DEBOUNCE_MS = 45       # 拖动时预览的去抖间隔（越大越省，越小越跟手）
DRAG_EDGE = min(460, max(300, int(PREVIEW_EDGE * 0.536)))   # 草稿同步放大，封顶保住跟手
FULL_DELAY_MS = 220    # 停手多久之后补一张全尺寸预览


# ---- 图层与滤镜 -------------------------------------------------------------
#
# 找滤镜 / 读曲线 / 写曲线这三件事在 _shared/curve_apply.py 里只写一遍：
# 预设菜单也往同一批算子上挂滤镜，两条路必须是同一份实现，否则点完预设再
# 打开对话框会看到空白对角线，一拖就把预设盖掉。这里 import 进来，模块级
# 的名字（find_filter / apply_curves / OUTPUT_FILTER）保持原样，回归不受影响。

from curve_apply import (apply_curves, find_filter, load_curves,   # noqa: E402
                         OUTPUT_FILTER, OUTPUT_REPLACE)


def load_limit(drawable, op):
    """从图层上已有的滤镜读回门槛。读不到就返回默认值。"""
    return CA.load_limit(drawable, op, CM.LIMIT_DEFAULT)


def _sync_live_layer(image, layer, op, curves_str, limit=None):
    """把临时预览层上的曲线滤镜同步到当前参数。

    copy() 会把原图层的滤镜一起带过来，所以先找再建：原图层本来就有同一条
    曲线滤镜时只改它的参数，绝不叠第二条（应用时走的也是 find_filter）。
    """
    image.undo_disable()
    try:
        filt = find_filter(layer, op)
        fresh = filt is None
        if fresh:
            filt = Gimp.DrawableFilter.new(layer, op, "curves live")
        cfg = filt.get_config()
        cfg.set_property('curves', curves_str)
        for key, val in (limit or {}).items():
            cfg.set_property(key, float(val))
        filt.update()
        if fresh:
            layer.append_filter(filt)
        return filt
    finally:
        image.undo_enable()


def live_begin(image, drawable, op, curves_str, limit=None):
    """原图层上方插一条临时副本，让主画布跟着曲线实时变。

    插的是副本不是给原图层挂滤镜：这一版 GIMP 没有 remove_filter，一旦挂上
    就撤不掉了。副本可以直接 remove_layer，取消时原图一个字节都不会变。
    创建/删除都包在 undo_disable 里，用户撤销历史里不该出现这层。
    """
    parent = None
    try:
        parent = drawable.get_parent()
    except Exception:
        pass
    try:
        pos = max(0, image.get_item_position(drawable))
    except Exception:
        pos = 0
    try:
        active = image.get_active_layer()
    except Exception:
        active = None

    layer = None
    image.undo_disable()
    try:
        layer = drawable.copy()
        image.insert_layer(layer, parent, pos)   # 同 idx 插 = 压在原图层上方
        layer.set_name(LIVE_LAYER_NAME)
    finally:
        image.undo_enable()

    _sync_live_layer(image, layer, op, curves_str, limit)
    try:
        Gimp.displays_flush()
    except Exception:
        pass
    return {'image': image, 'layer': layer, 'op': op, 'active': active}


def live_sync(state, curves_str, limit=None):
    if state is None or state.get('layer') is None:
        return
    _sync_live_layer(state['image'], state['layer'], state['op'],
                     curves_str, limit)
    try:
        Gimp.displays_flush()
    except Exception:
        pass


def live_end(state):
    """退出对话框：删掉临时层，恢复原来的活动图层。"""
    if not state:
        return
    image, layer = state['image'], state.get('layer')
    if layer is not None:
        image.undo_disable()
        try:
            image.remove_layer(layer)
        except Exception:
            pass
        finally:
            image.undo_enable()
        # 去抖的定时器可能还挂着：对话框关了、拖动的最后一帧还没到。不把
        # 这里清空，那一帧会拿已经删掉的图层去 _sync_live_layer，GIMP 报
        # 「invalid ID for argument drawable」并弹一条 message。
        state['layer'] = None
    active = state.get('active')
    if active is not None:
        try:
            image.set_active_layer(active)
        except Exception:
            pass
    try:
        Gimp.displays_flush()
    except Exception:
        pass


def _fit(w, h, edge):
    if w >= h:
        return max(1, edge), max(1, int(round(h * edge / float(w))))
    return max(1, int(round(w * edge / float(h)))), max(1, edge)


def np_strip_w(side):
    """无预览版色相条的宽度：跟着画布走，但至少留出右边几个数值框。

    色相条短了在深绿/深蓝那一段点不准，长了会把右边 ΔL/ΔC/Δh 挤出去；
    下限 340（原来写死的值），上限 = 画布宽 - 300（数值框那一片的最小宽度）。
    """
    return int(min(float(side), max(PULL_STRIP_W, side - 300.0)))


def np_canvas_side(dlg, garea, side, area=None):
    """无预览版画布该多大：按窗口所在屏的可用区，把窗口塞满但不顶出屏。

    除画布以外的高度（标题、预设行、通道行、底栏、以及 LCh Pull 那两张
    参数卡）是变量——字体、主题、翻译文案都会改它。所以先量一遍首选尺寸，
    再拿可用区减掉「画布以外的部分」，不写死系数。

    量两次：画布变宽会让色相条跟着变宽，宽度会再动一点，第二遍就收敛。
    """
    wa = area or PG.monitor_workarea(dlg) or PG.workarea()
    for _ in range(2):
        garea.set_size_request(side, side)
        nat = dlg.get_preferred_size()[1]
        chrome_w = max(0, nat.width - side)
        chrome_h = max(0, nat.height - side)
        room = min(wa[0] - chrome_w - NP_MARGIN_W,
                   wa[1] - chrome_h - NP_MARGIN_H)
        want = int(min(NP_CANVAS_MAX, room))
        if want < GRAPH_NP:
            # 屏幕矮（1366×768 这类）：宁可画布小一点也别把按钮顶到屏外
            want = int(max(NP_CANVAS_MIN, want))
        if want == side:
            break
        side = want
    garea.set_size_request(side, side)
    return side


def np_resize_to_fit(dlg, garea):
    """画布换尺寸后把窗口也撑到新的首选尺寸（只放大，不缩小到用户手动的大小以下）。"""
    nat = dlg.get_preferred_size()[1]
    try:
        aw, ah = dlg.get_allocated_width(), dlg.get_allocated_height()
    except Exception:
        aw, ah = 0, 0
    dlg.resize(max(aw, nat.width), max(ah, nat.height))


def preview_rgba(image, drawable, op, curves_str, edge=PREVIEW_EDGE,
                 limit=None):
    """复制图层 → 挂滤镜 → 烘焙 → 读像素 → 删副本。

    滤镜是显示层，不烘焙读到的还是原像素，所以 merge_filter 这一步不能省。
    整段关掉 undo：临时图层不该出现在用户的历史里。

    limit 必须一起写：只把曲线挂上去、门槛留默认的话，预览和「应用」出来的
    结果会不一样——这正是最容易被忽略的那类不一致。
    """
    pw, ph = _fit(drawable.get_width(), drawable.get_height(), edge)
    tmp = None
    image.undo_disable()
    try:
        tmp = drawable.copy()
        image.insert_layer(tmp, None, 0)
        # 先在 C 里缩到预览尺寸再挂滤镜：整幅复制 + 整幅烘焙，4000×6000 要几秒；
        # 缩完只在几十万像素上算，滤镜那一步可以忽略。缩放本身是毫秒级。
        if (tmp.get_width(), tmp.get_height()) != (pw, ph):
            try:
                tmp.scale(pw, ph, False)
            except Exception:
                pass
        # copy() 会把原图层已有的滤镜带过来；重开对话框时只改那条，
        # 不然同一条曲线叠两遍，缩略图和画布/应用结果就会对不上。
        filt = find_filter(tmp, op)
        fresh = filt is None
        if fresh:
            filt = Gimp.DrawableFilter.new(tmp, op, "curves preview")
        cfg = filt.get_config()
        cfg.set_property('curves', curves_str)
        for key, val in (limit or {}).items():
            cfg.set_property(key, float(val))
        filt.update()
        if fresh:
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


# ---- 视觉层 -----------------------------------------------------------------
#
# 卡片、小节标题、数值框、Cairo 圆角全在 _shared/lb_style.py 里，整个工程
# 共用一份。这里只做转发，调用点保持原名，别的空间不用改。

import lb_style as ST                          # noqa: E402


def _install_css(*_a, **_kw):
    ST.install_css()


_round_path = ST.round_path
GRAPH_BG = ST.GRAPH_BG


def _label(*a, **kw):
    return ST.label(*a, **kw)


def _sect(text):
    return ST.sect(text)


def _card(_Gtk, spacing=10):
    return ST.card(spacing)


def _spin(_Gtk, lo, hi, step, val, width=3):
    return ST.num(lo, hi, step, val, width)


# ---- 自绘：一张曲线 ---------------------------------------------------------

def _hue_rgb(h):
    """色相角 → RGB（S=0.82、L=0.55），只给色相条和刻度上色用。"""
    h = h % 360.0
    s, l = 0.82, 0.55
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


def _grid(cr, s, ring):
    """底板 + 网格。原来是一整块 0.20 的平灰，现在收成圆角面板 + 细边，
    和外面的卡片对得上；色相空间再沿底边标出度数。"""
    _round_path(cr, 0, 0, s, s, 8.0)
    cr.set_source_rgb(*GRAPH_BG)
    cr.fill()

    cr.save()
    _round_path(cr, 0, 0, s, s, 8.0)
    cr.clip()

    cr.set_line_width(1.0)
    for i in range(1, 4):
        cr.set_source_rgba(1, 1, 1, 0.065)
        cr.move_to(i * s / 4.0, 0); cr.line_to(i * s / 4.0, s)
        cr.move_to(0, i * s / 4.0); cr.line_to(s, i * s / 4.0)
        cr.stroke()

    # 参考线：普通分量画对角线；色相画中轴（0.5 = 不偏）
    cr.set_source_rgba(1, 1, 1, 0.22)
    cr.set_dash([3, 5])
    if ring:
        cr.move_to(0, s * 0.5); cr.line_to(s, s * 0.5)
    else:
        cr.move_to(0, s); cr.line_to(s, 0)
    cr.stroke()
    cr.set_dash([])

    # 色相空间：底边一条色相带 + 每 60° 一格刻度（0 红 / 120 绿 / 240 蓝）
    if ring:
        # 往里缩 3px：贴着圆角画会被裁成锯齿
        hh, m = 7.0, 3.0
        span = max(1.0, s - 2 * m)
        for px in range(int(m), int(s - m)):
            r, g, b = _hue_rgb((px - m) * 360.0 / span)
            cr.set_source_rgba(r, g, b, 0.85)
            cr.rectangle(px, s - hh - m, 1, hh)
            cr.fill()
        cr.set_source_rgba(1, 1, 1, 0.45)
        cr.set_line_width(1.0)
        for k in range(7):
            x = m + span * k / 6.0
            cr.move_to(x, s - hh - m); cr.line_to(x, s - hh - m - 4)
            cr.stroke()

    cr.restore()

    # 细边：让面板和卡片之间有个交代，不然边缘糊在一起
    _round_path(cr, 0.5, 0.5, s - 1.0, s - 1.0, 8.0)
    cr.set_line_width(1.0)
    cr.set_source_rgba(1, 1, 1, 0.10)
    cr.stroke()


def _curve_path(cr, s, lut):
    cr.move_to(0, s - lut[0] * s)
    n = len(lut)
    for i in range(1, n, 4):
        cr.line_to(i * s / (n - 1.0), s - lut[i] * s)
    cr.line_to(s, s - lut[-1] * s)


def draw_graph(cr, s, points, lut, ring, accent=(0.95, 0.78, 0.25)):
    _grid(cr, s, ring)

    _curve_path(cr, s, lut)
    cr.set_line_width(6.0)
    cr.set_source_rgba(accent[0], accent[1], accent[2], 0.15)
    cr.stroke_preserve()
    cr.set_line_width(2.0)
    cr.set_source_rgb(*accent)
    cr.stroke()

    # 控制点：实心点 + 一圈同色描边，比空心中空圆环在深底上更清楚，
    # 也不会因为点密就连成一串珠子
    for cx, cy in ((x * s, s - y * s) for x, y in points):
        cr.arc(cx, cy, 4.2, 0, 6.2832)
        cr.set_source_rgb(0.09, 0.09, 0.10)
        cr.fill_preserve()
        cr.set_line_width(1.6)
        cr.set_source_rgba(accent[0], accent[1], accent[2], 0.95)
        cr.stroke()


def _pull_row(Gtk, Gdk, state, pull, on_change, strip_w=None):
    """吸管牵引：色相条 + ΔL / ΔC / Δh + 窗口宽度 + 加入 / 清除。

    牵引进到 pull['list']，每次都从列表**重算**三条曲线（不是往上叠），
    所以连点两次"加入"不会累加，清除也能一次归零。

    排成两行而不是一行：色相条要够长才点得准，四个数值框要够松才看得清，
    挤在一行里只能二选一。两行之后每行只有一个视觉任务，扫一眼就知道
    「先选色相，再定三个位移」。
    """
    card = _card(Gtk, 10)
    card.add(_sect(_("Pull")))

    line1 = Gtk.Box.new(Gtk.Orientation.HORIZONTAL, 10)
    line1.set_valign(Gtk.Align.CENTER)

    strip = Gtk.DrawingArea.new()
    strip.set_size_request(strip_w or PULL_STRIP_W, PULL_STRIP_H)
    strip.set_valign(Gtk.Align.CENTER)
    strip.set_tooltip_text(_("Click to pick the hue centre of the pull"))
    strip.add_events(Gdk.EventMask.BUTTON_PRESS_MASK |
                     Gdk.EventMask.POINTER_MOTION_MASK)

    hue_lbl = _label("", bold=True, cls='lb-big')
    hue_lbl.set_width_chars(5)
    hue_lbl.set_xalign(0.0)

    def draw_strip(area, cr):
        w = area.get_allocated_width()
        h = area.get_allocated_height()
        # 每段单独 fill：cairo 的 fill 用的是"当前"颜色填整条累积路径，
        # 攒完 180 段再一次 fill，整条会被最后一段的颜色盖成单色。
        cr.save()
        _round_path(cr, 0, 0, w, h, 5.0)
        cr.clip()
        n = 180
        for i in range(n):
            cr.set_source_rgb(*_hue_rgb(i * 360.0 / n))
            cr.rectangle(w * i / float(n), 0, w / float(n) + 1.5, h)
            cr.fill()
        # 选中位置压一道暗影，让标记线在浅黄上也立得住
        x = w * (pull['h0'] / 360.0)
        cr.set_source_rgba(0.0, 0.0, 0.0, 0.22)
        cr.rectangle(x - 5.0, 0, 10.0, h)
        cr.fill()
        cr.restore()

        # 标记：细白线 + 顶部小三角，比原来一根竖线更像"游标"
        cr.save()
        cr.set_source_rgba(0.0, 0.0, 0.0, 0.35)
        cr.rectangle(x - 1.5, 0, 3.0, h)
        cr.fill()
        cr.set_source_rgb(1.0, 1.0, 1.0)
        cr.rectangle(x - 0.5, 0, 1.0, h)
        cr.fill()
        cr.move_to(x, h * 0.42)
        cr.line_to(x - 4.0, 1.0)
        cr.line_to(x + 4.0, 1.0)
        cr.close_path()
        cr.fill()
        cr.restore()

        # 圆角 + 细边，跟卡片同一套语言
        _round_path(cr, 0.5, 0.5, w - 1.0, h - 1.0, 5.0)
        cr.set_source_rgba(0.0, 0.0, 0.0, 0.35)
        cr.set_line_width(1.0)
        cr.stroke()
        return False

    def pick(area, ev):
        w = max(1, area.get_allocated_width())
        pull['h0'] = min(max(ev.x / float(w), 0.0), 1.0) * 360.0
        hue_lbl.set_text("%d°" % int(round(pull['h0'])))
        area.queue_draw()
        return True

    strip.connect('draw', draw_strip)
    strip.connect('button-press-event', pick)

    def on_realize(area):
        win = area.get_window()
        if win is not None:
            win.set_cursor(Gdk.Cursor.new_from_name(
                Gdk.Display.get_default(), "crosshair"))

    # 十字光标只在 realize 时设一次：挂在 motion 上等于每次移动都造一个
    # Gdk.Cursor 对象，拖色相条时会白白吃 CPU
    strip.connect('realize', on_realize)
    line1.add(strip)
    line1.add(hue_lbl)

    tail = Gtk.Box.new(Gtk.Orientation.HORIZONTAL, 10)
    tail.set_hexpand(True)
    tail.set_halign(Gtk.Align.END)      # 盒子会撑开，但子控件默认仍贴左
    line1.add(tail)

    line2 = Gtk.Box.new(Gtk.Orientation.HORIZONTAL, 22)
    fields = (('dL', "ΔL", -50, 50, 1, _("Lightness shift in L* units")),
              ('dC', "ΔC%", -80, 80, 5,
               _("Chroma change in percent, relative to the pixel's own "
                 "chroma")),
              ('dh', "Δh°", -60, 60, 5, _("Hue rotation in degrees")),
              ('sigma', "σ°", 5, 90, 5,
               _("Half-width of the Gaussian window, in degrees of hue")))
    for key, text, lo, hi, step, tip in fields:
        cell = Gtk.Box.new(Gtk.Orientation.HORIZONTAL, 7)
        cell.set_valign(Gtk.Align.CENTER)
        cell.add(_label(text, dim=True, xalign=0.0))
        sp = _spin(Gtk, lo, hi, step, pull[key], width=3)
        sp.set_tooltip_text(tip)
        cell.add(sp)
        line2.add(cell)
        pull['spins'][key] = sp

    def rebuild():
        pts = CM.pull_curves(pull['list'])
        for name in ('L', 'C', 'h'):
            state[name] = pts[name]
        on_change()

    def sync_hue():
        """色相中心变了（点条 / 套预设）：标签和游标一起跟上。"""
        hue_lbl.set_text("%d°" % int(round(pull['h0'])))
        strip.queue_draw()

    def on_add(_btn):
        hue_lbl.set_text("%d°" % int(round(pull['h0'])))
        for k in ('dL', 'dC', 'dh', 'sigma'):
            pull[k] = pull['spins'][k].get_value()
        pull['list'].append((pull['h0'], pull['sigma'],
                             pull['dL'], pull['dC'], pull['dh']))
        rebuild()

    def on_clear(_btn):
        pull['list'] = []
        rebuild()

    add = Gtk.Button.new_with_label(_("Add"))
    add.set_tooltip_text(_("Write the window into all three curves"))
    add.get_style_context().add_class('suggested-action')
    add.connect('clicked', on_add)

    clear = Gtk.Button.new_with_label(_("Clear"))
    clear.get_style_context().add_class('lb-ghost')
    clear.connect('clicked', on_clear)

    tail.add(_label(_("one window → L · C · h"), dim=True, xalign=1.0))
    tail.add(add)
    tail.add(Gtk.Separator.new(Gtk.Orientation.VERTICAL))
    tail.add(clear)

    card.add(line1)
    card.add(line2)

    # 给回归脚本留个抓手：能按名字点到按钮和数值框，不必去猜控件树
    pull['add'], pull['clear'], pull['box'] = add, clear, card
    pull['rebuild'], pull['sync_hue'] = rebuild, sync_hue
    pull['strip'] = strip        # 画布变大时色相条要跟着变宽（见 np_canvas_side）

    hue_lbl.set_text("%d°" % int(round(pull['h0'])))
    return card


def _limit_row(Gtk, pull, on_change):
    """参数化门槛：彩度区间 × 明度区间，各自带柔化宽度。

    曲线说「这个色相怎么变」，这一行说「这个色相里哪些像素准变」。默认值
    （彩度 6…150 / 柔化 5、明度 0…100 / 柔化 0）就是「除了中性灰都放行」，
    跟算子原来的行为一致。
    """
    card = _card(Gtk, 10)
    head = Gtk.Box.new(Gtk.Orientation.HORIZONTAL, 8)
    head.add(_sect(_("Limit")))
    note = _label(_("only pixels inside these ranges are touched"),
                  dim=True, xalign=0.0)
    head.add(note)
    gap = Gtk.Box.new(Gtk.Orientation.HORIZONTAL, 0)
    gap.set_hexpand(True)
    head.add(gap)

    def on_defaults(_btn):
        for prop, val in CM.LIMIT_DEFAULT.items():
            pull['limit'][prop] = val
            if prop in pull['limit_spins']:
                pull['limit_spins'][prop].set_value(val)   # 会回调 on_spin
        on_change()

    defaults = Gtk.Button.new_with_label(_("Defaults"))
    defaults.get_style_context().add_class('lb-ghost')
    defaults.set_tooltip_text(_("Back to 6–150 / 0–100: the neutral greys "
                                "are skipped, everything else is free"))
    defaults.connect('clicked', on_defaults)
    head.add(defaults)
    card.add(head)

    def on_spin(*_a):
        for prop, sp in pull['limit_spins'].items():
            pull['limit'][prop] = sp.get_value()
        on_change()

    # 两行三列，而不是一行六个框：一行排下来，「哪个是哪个」全靠 ± 和 –
    # 两个小符号区分，读起来费力。分两行之后彩度和明度各占一行，
    # 列还对得齐，扫一眼就知道每一格的含义。
    grid = Gtk.Grid.new()
    grid.set_row_spacing(8)
    grid.set_column_spacing(6)

    tips = (_("Lower end of the range the pull applies to"),
            _("Upper end of the range the pull applies to"),
            _("Fade width outside the range; 0 is a hard edge"))

    for r, (key, text, lo, hi) in enumerate(
            (('c', _("Chroma"), 0.0, 150.0),
             ('l', _("Lightness"), 0.0, 100.0))):
        name = _label(text, dim=True, xalign=0.0)
        name.set_size_request(84, -1)
        grid.attach(name, 0, r, 1, 1)

        props = dict(CM.LIMIT_KEYS)[key]
        for i, prop in enumerate(props):
            col = 1 + i * 2
            if i:                       # 第 2、3 个框前面各加一个符号
                mark = _label("–" if i == 1 else "±", dim=True)
                mark.set_tooltip_text(tips[2] if i == 2 else "")
                grid.attach(mark, col - 1, r, 1, 1)
            sp = _spin(Gtk, lo, hi, 1, pull['limit'][prop], width=3)
            sp.set_tooltip_text(tips[i])
            sp._on_change = on_spin
            pull['limit_spins'][prop] = sp
            grid.attach(sp, col, r, 1, 1)

    card.add(grid)

    # 给回归脚本留抓手
    pull['limit_box'] = card
    return card


def build_dialog(procedure, config, image, drawable, space, compact=False):
    """建出对话框但**不 run()**：无头回归直接调 ctx['refresh']() 验证预览变了。

    compact=True 走「无预览」那条路：左边那张缩略图整块不要，画布给大一点。
    其余一切（实时画布副本、曲线、输出方式、牵引与门槛）都是同一份代码——
    两个变体只是同一功能的两种界面，不该各写一遍。
    """
    gi.require_version('Gtk', '3.0')
    gi.require_version('Gdk', '3.0')
    from gi.repository import Gtk, Gdk

    op = CM.SPACES[space]['op']
    parts = CM.SPACES[space]['parts']

    # 从图层上已有的滤镜读回，重开对话框能接着改
    text = load_curves(drawable, op) or (config.get_property('curves') or '')
    state = CM.parse_set(space, text)

    # 牵引的状态。spins 由 _pull_row 填，list 里每条是
    # (h0, sigma, dL, dC, dh)，曲线永远是从这个列表重算出来的。
    # limit 是参数化门槛的当前值（算子属性名 → 浮点），limit_spins 由
    # _limit_row 填。
    lv = dict(CM.LIMIT_DEFAULT)
    if space == PULL_SPACE:
        if find_filter(drawable, op) is not None:
            lv = load_limit(drawable, op)      # 重开对话框：接着上次的门槛改
        else:
            lv = CM.parse_limit(config.get_property('limit') or '')
    pull = {'h0': 55.0, 'sigma': 25.0, 'dL': 0.0, 'dC': 20.0, 'dh': -10.0,
            'list': [], 'spins': {}, 'limit': lv, 'limit_spins': {}}

    _install_css(Gtk, Gdk)

    dlg = Gtk.Dialog.new()
    title = _(CM.SPACES[space]['title'])
    if compact:
        title = "%s — %s" % (title, _("No Preview"))
    dlg.set_title(title)
    dlg.add_button(_("_Cancel"), Gtk.ResponseType.CANCEL)
    dlg.add_button(_("_Apply"), Gtk.ResponseType.OK)
    dlg.set_default_response(Gtk.ResponseType.OK)
    # 无预览版没有缩略图那栏，整块就是一块画布：允许拉大窗口，画布跟着长。
    # 带预览的版本两栏已经按屏算过尺寸，再让用户拉会把缩略图拉变形。
    dlg.set_resizable(bool(compact))
    # 和别的弹窗同一套皮：.lb-dialog 让按钮/输入框的规则生效
    dlg.get_style_context().add_class('lb-dialog')
    ST._style_action_buttons(dlg)

    outer = Gtk.Box.new(Gtk.Orientation.VERTICAL, 12)
    outer.set_border_width(16)
    dlg.get_content_area().add(outer)

    top = Gtk.Box.new(Gtk.Orientation.HORIZONTAL, 12)
    outer.add(top)

    # 左：预览卡片。标题和尺寸放在卡片头上，图本身不再套一层 Gtk.Frame
    # ——Frame 在深色主题里是"凹槽"质感，跟旁边的卡片打架。
    # 无预览版整块跳过：画布本身就在跟着动，这张图是重复信息。
    parea = None
    full = PG.edge(560)   # 种子值；对话框 show 出来后 FollowMonitor 会按它所在的屏重算
    if not compact:
        left = _card(Gtk, 8)
        head_row = Gtk.Box.new(Gtk.Orientation.HORIZONTAL, 8)
        head_row.add(_sect(_("Preview")))
        size_lbl = _label("%d × %d" % (drawable.get_width(),
                                       drawable.get_height()),
                          dim=True, xalign=1.0)
        size_lbl.set_hexpand(True)
        head_row.add(size_lbl)
        left.add(head_row)

        parea = Gtk.DrawingArea.new()
        pw, ph = _fit(drawable.get_width(), drawable.get_height(), full)
        parea.set_size_request(pw, ph)
        left.add(parea)
        top.add(left)

    # 右：曲线卡片。通道选择器挪到卡片头上，跟预览卡的标题同一高度；
    # 画布是正方形，多出来的高度靠整列居中吸收，而不是把画布拉成长条
    # （拉长会让曲线只剩中间一小块，四周全是暗边）。
    right = _card(Gtk, 8)
    right.set_hexpand(True)
    top.add(right)

    # 预设下拉：和 Curves → Presets 菜单里那 26 条是**同一张表**（presets_data.py），
    # 这里只列当前空间用得上的那几条（Lab 13 / LCh 6 / LCh Pull 7）。
    # 选了就整套替换控制点——PS 的 Preset 也是这个语义；之后再自己拖，
    # 下拉会退回 Custom，不会假装还挂着原预设。
    combo_preset = None
    space_presets = [p for p in (PD.PRESETS if PD else [])
                     if p.get('space') == space]
    if space_presets:
        pre_row = Gtk.Box.new(Gtk.Orientation.HORIZONTAL, 8)
        pre_row.add(_label(_("Preset"), dim=True))
        combo_preset = Gtk.ComboBoxText.new()
        combo_preset.append(PRESET_CUSTOM, _("Custom"))
        prev_group = None
        for p in space_presets:
            if prev_group is not None and p['group'] != prev_group:
                # 分组之间留一条空行（GTK 的 row separator）：13 条平铺下来
                # 影调和偏色混在一起，扫一眼分不出来
                combo_preset.append('', '')
            combo_preset.append(p['key'], p['label'])
            prev_group = p['group']
        combo_preset.set_row_separator_func(_is_preset_sep, None)
        combo_preset.set_active_id(PRESET_CUSTOM)
        combo_preset.set_size_request(210, -1)
        combo_preset.set_hexpand(True)
        combo_preset.set_tooltip_text(
            _("Start from a preset, then keep editing by hand"))
        pre_row.add(combo_preset)
        right.add(pre_row)

    chan_row = Gtk.Box.new(Gtk.Orientation.HORIZONTAL, 8)
    chan_row.add(_sect(_("Curves")))
    gap = Gtk.Box.new(Gtk.Orientation.HORIZONTAL, 0)
    gap.set_hexpand(True)
    chan_row.add(gap)
    combo = Gtk.ComboBoxText.new()
    for name, ring in parts:
        if space == PULL_SPACE:
            # 这个空间三条曲线的横轴都是色相，标「按色相」才不会误解成
            # 「查自己的值」
            suffix = _("  (by hue)")
        else:
            suffix = _("  (hue shift)") if ring else ""
        combo.append(name, name + suffix)
    combo.set_active(0)
    # 给个下限：LAB 的通道名只有一个字母「L」，不限宽时下拉会缩成一小截
    combo.set_size_request(150, -1)
    chan_row.add(combo)

    reset = Gtk.Button.new_with_label(_("Reset"))
    reset.get_style_context().add_class('lb-ghost')
    reset.set_tooltip_text(_("Reset this channel to a straight line"))
    chan_row.add(reset)
    right.add(chan_row)

    garea = Gtk.DrawingArea.new()
    gside = GRAPH_NP if compact else GRAPH
    garea.set_size_request(gside, gside)
    garea.set_can_focus(True)
    if compact:
        # size_request 当下限用，画布随窗口一起长：geom() 取分配区里最大的
        # 正方形并居中，所以窗口拉大了画面就跟着大，不会被裁成一条
        garea.set_hexpand(True)
        garea.set_vexpand(True)
    garea.add_events(Gdk.EventMask.BUTTON_PRESS_MASK |
                     Gdk.EventMask.BUTTON_RELEASE_MASK |
                     Gdk.EventMask.POINTER_MOTION_MASK)
    right.add(garea)

    # 牵引与门槛：各占一张卡。它们一次写三条曲线 / 决定谁准变，逻辑上都
    # 不属于"某一个通道"，所以放在两栏下面单独成区，而不是塞进曲线卡里。
    if space == PULL_SPACE:
        outer.add(_pull_row(Gtk, Gdk, state, pull,
                            lambda: (redraw_graph(), schedule()),
                            strip_w=np_strip_w(gside)))
        outer.add(_limit_row(Gtk, pull, lambda: schedule()))

    # 底栏：左侧提示，右侧输出方式
    outer.add(Gtk.Separator.new(Gtk.Orientation.HORIZONTAL))
    bottom = Gtk.Box.new(Gtk.Orientation.HORIZONTAL, 12)
    outer.add(bottom)

    if space == PULL_SPACE:
        hint_text = _("Pick a hue, drag the three offsets, Add — the window "
                      "lands on all three curves at once and you can keep "
                      "editing them by hand")
    else:
        hint_text = _("Click to add a point · drag to bend · right-click "
                      "a point to remove it")
    if compact:
        # 两行短句：底栏左边是提示、右边是输出方式，第一行太长会被挤成三行
        hint_text = "%s\n%s" % (
            _("Click to add · drag to bend · right-click to remove"),
            _("No thumbnail — the canvas itself is the preview"))
    hint = _label(hint_text, dim=True, cls='lb-hint')
    hint.set_hexpand(True)
    hint.set_line_wrap(True)
    hint.set_max_width_chars(56)
    hint.set_valign(Gtk.Align.CENTER)
    bottom.add(hint)

    out_row = Gtk.Box.new(Gtk.Orientation.HORIZONTAL, 8)
    out_row.set_valign(Gtk.Align.CENTER)
    out_row.add(_label(_("Output"), dim=True))
    combo_out = Gtk.ComboBoxText.new()
    combo_out.append(OUTPUT_FILTER, _("Live filter (re-editable)"))
    combo_out.append(OUTPUT_REPLACE, _("Bake into this layer"))
    combo_out.set_active_id(config.get_property('output') or OUTPUT_FILTER)
    combo_out.set_size_request(230, -1)
    out_row.add(combo_out)
    bottom.add(out_row)

    # 无预览版：画布先给下限，真正的尺寸等窗口 map 之后按屏幕可用区算
    # （见下面的 fit_canvas）——没显示的对话框 get_preferred_size() 只报
    # 自己的边框 34×34，量不出内容有多高。
    if compact and pull.get('strip') is not None:
        pull['strip'].set_size_request(np_strip_w(gside), PULL_STRIP_H)

    ctx = {
        'dlg': dlg, 'state': state, 'space': space, 'op': op,
        'chan': 0, 'drag': None, 'pending': False, 'upgrade': False,
        'compact': bool(compact), 'syncing': False,
        'gside': gside,
        'edge': full, 'full': full,
        'pixbuf': None, 'parea': parea, 'garea': garea, 'live': None,
        'combo': combo, 'combo_out': combo_out, 'config': config,
        'preset': combo_preset, 'presets': space_presets,
        'pull': pull,
        'limit': lambda: (dict(pull['limit']) if space == PULL_SPACE else None),
        'text': lambda: CM.format_set(
            {n: state[n] for n, _r in parts}),
    }
    # -- 预设：一条下拉换整套控制点 --------------------------------------------
    #
    # 与菜单里的预设是同一张表、同一个算子参数，区别只是这里还能接着拖。
    # 选预设 = 整套替换（不是叠加）：PS 里换 Preset 也是这个行为，叠加会让
    # 「再点一次」变成不可预期的两倍效果。
    def mark_custom():
        """用户开始手改：下拉退回 Custom，别假装还挂着原预设。"""
        if combo_preset is None or ctx.get('syncing'):
            return
        if combo_preset.get_active_id() == PRESET_CUSTOM:
            return
        ctx['syncing'] = True
        combo_preset.set_active_id(PRESET_CUSTOM)
        ctx['syncing'] = False

    def apply_preset(pid):
        """pid → 状态。真的应用了返回 True（回归脚本走这个入口）。"""
        if PD is None or not pid or pid == PRESET_CUSTOM:
            return False
        preset = PD.BY_KEY.get(pid)
        if preset is None or preset.get('space') != space:
            return False
        if space == PULL_SPACE:
            h0, sigma, dL, dC, dh = preset['pull']
            # 牵引是一次高斯写三条曲线：换成预设等于清掉旧列表、只留这一条，
            # 否则连点两个预设会把两个窗口叠在一张图上
            pull['list'] = [(h0, sigma, dL, dC, dh)]
            pull['h0'] = h0
            for key, val in (('sigma', sigma), ('dL', dL),
                             ('dC', dC), ('dh', dh)):
                pull[key] = val
                sp = pull['spins'].get(key)
                if sp is not None:
                    sp.set_value(val)
            if pull.get('sync_hue'):
                pull['sync_hue']()
            for prop, val in (PD.preset_limit(preset) or {}).items():
                pull['limit'][prop] = val
                sp = pull['limit_spins'].get(prop)
                if sp is not None:
                    sp.set_value(val)
            if pull.get('rebuild'):
                pull['rebuild']()        # 重算 L / C / h 三条曲线并推画布
            else:
                redraw_graph()
                schedule()
        else:
            state.update(CM.parse_set(space, PD.preset_text(preset)))
            redraw_graph()
            schedule()
        return True

    def on_preset(_combo):
        if ctx.get('syncing'):
            return
        apply_preset(combo_preset.get_active_id())

    ctx['apply_preset'] = apply_preset
    ctx['mark_custom'] = mark_custom

    # 开对话框就把画布也接上：拖曲线时主画布和左边缩略图走同一串参数，
    # 不再是「左边动了、图上要等确定才动」。失败也不能挡住对话框。
    try:
        ctx['live'] = live_begin(image, drawable, op, ctx['text'](),
                                 ctx['limit']())
    except Exception as exc:
        ctx['live'] = None
        Gimp.message("curves live canvas: %s" % exc)

    def ring_of(idx):
        return parts[idx][1]

    def current():
        return state[parts[ctx['chan']][0]]

    # -- 预览：去抖，避免每个 motion 都复制一次图层
    def refresh_preview():
        ctx['pending'] = False
        try:
            if ctx['live'] is not None:
                live_sync(ctx['live'], ctx['text'](), ctx['limit']())
        except Exception as exc:
            ctx['live'] = None
            Gimp.message("curves live canvas: %s" % exc)
        if compact:
            # 无预览版到此为止：画布已经跟着动了，缩略图那一步整段跳过
            # （省掉一次复制图层 + 缩放 + 烘焙，拖动时那才是真开销）
            return False
        try:
            w, h, rgba = preview_rgba(image, drawable, op, ctx['text'](),
                                      edge=ctx['edge'], limit=ctx['limit']())
            ctx['pixbuf'] = _pixbuf(rgba, w, h)
        except Exception as exc:
            Gimp.message("curves preview: %s" % exc)
            return False
        parea.queue_draw()
        # 拖动中先出一张低清图，停手后再补一张全尺寸的——和 hexsian 的
        # draft solve 同一个套路：帧率靠降分辨率买，精度最后补。
        if ctx['edge'] < ctx['full'] and not ctx['upgrade']:
            ctx['upgrade'] = True
            GLib.timeout_add(FULL_DELAY_MS, upgrade_preview)
        return False

    def upgrade_preview():
        ctx['upgrade'] = False
        if ctx['pending']:
            return False                    # 用户又动了，交给那一趟出图
        ctx['edge'] = ctx['full']
        refresh_preview()
        return False

    def schedule():
        # 每次改动都先按拖动分辨率出图（无预览版用不上，别去碰 edge）
        if not compact:
            ctx['edge'] = ctx['drag_edge']
        if ctx['pending']:
            return
        ctx['pending'] = True
        GLib.timeout_add(DEBOUNCE_MS, refresh_preview)

    def redraw_graph():
        garea.queue_draw()

    def geom(area):
        """画布可以用多大：取分配尺寸里最大的正方形，居中。"""
        aw, ah = area.get_allocated_width(), area.get_allocated_height()
        side = float(max(gside, min(aw, ah)))
        return (aw - side) / 2.0, (ah - side) / 2.0, side - 2 * GPAD

    def on_draw_graph(_area, cr):
        lut, _id = CM.build(current())
        x0, y0, side = geom(garea)
        cr.translate(x0 + GPAD, y0 + GPAD)
        draw_graph(cr, side, current(), lut, ring_of(ctx['chan']))
        return False

    def on_draw_preview(_area, cr):
        # 底色和曲线画布用同一块板：两个取景框看起来才是一对
        w = _area.get_allocated_width()
        h = _area.get_allocated_height()
        _round_path(cr, 0, 0, w, h, 8.0)
        cr.set_source_rgb(*GRAPH_BG)
        cr.fill()

        pb = ctx['pixbuf']
        if pb is not None:
            from gi.repository import Gdk
            cr.save()
            _round_path(cr, 0, 0, w, h, 8.0)
            cr.clip()
            # 拖动中是 DRAG_EDGE=300 的草稿，停手后才换成 PREVIEW_EDGE=560。
            # 按 pixbuf 原尺寸居中画的话，一开始拖整张预览就缩成一半、松手
            # 又弹回满格——五个空间共用这个对话框，所以全都跟着跳。
            # 等比放大到画布再画：尺寸恒定，只是先糊后清；不拉伸，避免
            # allocated 尺寸与请求比例不一致时把图拽变形。
            scale = min(w / float(pb.get_width()), h / float(pb.get_height()))
            sw, sh = pb.get_width() * scale, pb.get_height() * scale
            cr.translate((w - sw) / 2.0, (h - sh) / 2.0)
            cr.scale(scale, scale)
            Gdk.cairo_set_source_pixbuf(cr, pb, 0, 0)
            cr.paint()
            cr.restore()
        return False

    # -- 鼠标：加点 / 拖点 / 右键删点
    def hit_index(mx, my):
        pts = current()
        x0, y0, side = geom(garea)
        best, bd = None, HIT * HIT
        for i, (x, y) in enumerate(pts):
            dx = x0 + GPAD + x * side - mx
            dy = y0 + GPAD + (1.0 - y) * side - my
            d = dx * dx + dy * dy
            if d <= bd:
                best, bd = i, d
        return best

    def to_data(mx, my):
        x0, y0, side = geom(garea)
        return (min(max((mx - x0 - GPAD) / side, 0.0), 1.0),
                min(max(1.0 - (my - y0 - GPAD) / side, 0.0), 1.0))

    def on_press(_area, ev):
        pts = current()
        idx = hit_index(ev.x, ev.y)
        if ev.button == 3:
            if idx is not None and 0 < idx < len(pts) - 1:
                pts.pop(idx)
                mark_custom()
                redraw_graph(); schedule()
            return True
        if idx is None:
            x, y = to_data(ev.x, ev.y)
            pts.append((x, y))
            pts.sort(key=lambda p: p[0])
            idx = min(range(len(pts)), key=lambda i: abs(pts[i][0] - x))
            mark_custom()
        ctx['drag'] = idx
        garea.grab_focus()
        redraw_graph()
        return True

    def on_motion(_area, ev):
        if ctx['drag'] is None:
            return False
        pts = current()
        i = ctx['drag']
        mark_custom()
        x, y = to_data(ev.x, ev.y)
        # 端点锁在 0 / 1 上，只许上下动；中间点夹在左右邻居之间，防止折回
        if i == 0:
            x = 0.0
        elif i == len(pts) - 1:
            x = 1.0
        else:
            lo = pts[i - 1][0] + 1e-3
            hi = pts[i + 1][0] - 1e-3
            x = min(max(x, lo), hi)
        pts[i] = (x, y)
        redraw_graph()
        schedule()
        return True

    def on_release(_area, _ev):
        ctx['drag'] = None
        return True

    def on_chan(_combo):
        ctx['chan'] = combo.get_active()
        redraw_graph()

    def on_reset(_btn):
        state[parts[ctx['chan']][0]] = CM.default_points(ring_of(ctx['chan']))
        mark_custom()
        redraw_graph(); schedule()

    garea.connect('draw', on_draw_graph)
    if parea is not None:
        parea.connect('draw', on_draw_preview)
    garea.connect('button-press-event', on_press)
    garea.connect('motion-notify-event', on_motion)
    garea.connect('button-release-event', on_release)
    combo.connect('changed', on_chan)
    if combo_preset is not None:
        combo_preset.connect('changed', on_preset)
    reset.connect('clicked', on_reset)

    def on_monitor_edge(new_full):
        """对话框被拖到另一块屏：按新屏重算预览画布与草稿尺寸。

        尺寸在插件进程启动时按指针所在屏算，用户随后把对话框拖到 4K 屏时
        不会自己更新——这就是「拖过去还是很小」。configure-event 一检测到
        所在显示器变了，就换 full / drag_edge、重设画布、重出全尺寸图。
        """
        ctx['full'] = new_full
        ctx['drag_edge'] = min(460, max(300, int(new_full * 0.536)))
        ctx['edge'] = new_full
        if parea is None:
            return
        pw, ph = _fit(drawable.get_width(), drawable.get_height(), new_full)
        parea.set_size_request(pw, ph)
        # 让 GTK 先应用新的 size_request，再重画，避免按旧 allocated 尺寸画
        GLib.idle_add(refresh_preview)

    ctx['refresh'] = refresh_preview
    ctx['text_fn'] = ctx['text']
    ctx['drag_edge'] = DRAG_EDGE

    def fit_canvas(area=None):
        """按可用区把画布放到能放的最大，色相条跟着变宽。返回新的边长。"""
        new = np_canvas_side(dlg, garea, ctx['gside'], area)
        if new != ctx['gside']:
            ctx['gside'] = new
            if pull.get('strip') is not None:
                pull['strip'].set_size_request(np_strip_w(new), PULL_STRIP_H)
        return new

    def apply_fit():
        np_resize_to_fit(dlg, garea)
        return False

    def on_compact_monitor(_win, _ev):
        """无预览版拖到另一块屏：按新屏的可用区重算画布，窗口跟着长。

        FollowMonitor 给的是预览长边，不是画布边长，所以这里自己盯
        configure-event，只在「换了显示器」时算一次（屏内拖动不理）。
        """
        wa = PG.monitor_workarea(dlg)
        if wa is None or wa == ctx.get('wa'):
            return False
        ctx['wa'] = wa
        fit_canvas(wa)
        GLib.idle_add(apply_fit)
        return False

    if parea is not None:
        PG.FollowMonitor(dlg, 560, on_monitor_edge)
    elif compact:
        ctx['wa'] = PG.monitor_workarea(dlg)

        def on_first_map(_win):
            # 第一次显示出来：这时首选尺寸才是真的，量一次、放一次
            if ctx.get('fitted'):
                return False
            ctx['fitted'] = True
            fit_canvas()
            GLib.idle_add(apply_fit)
            return False

        dlg.connect('map', on_first_map)
        dlg.connect('configure-event', on_compact_monitor)
    refresh_preview()          # 首帧：让预览立刻有东西
    return dlg, ctx


def show_dialog(procedure, config, image, drawable, space, compact=False):
    dlg, ctx = build_dialog(procedure, config, image, drawable, space,
                            compact=compact)
    # GTK3 里控件默认不显示，`dlg.run()` 只 show 对话框自己，不会递归 show 子控件
    # —— 少了这一句，弹出来就只有一个标题栏加「取消/应用」，正文整块是空的。
    dlg.show_all()
    try:
        gi.require_version('GimpUi', '3.0')
        from gi.repository import GimpUi
        GimpUi.init(procedure.get_name())
        GimpUi.window_set_transient(dlg)
    except Exception:
        pass
    try:
        response = dlg.run()
    finally:
        # 无论点应用、取消还是直接关窗，临时预览层都必须走掉
        live_end(ctx.get('live'))
    from gi.repository import Gtk
    ok = (response == Gtk.ResponseType.OK)
    text = ctx['text']()
    lim = ctx['limit']()
    output = ctx['combo_out'].get_active_id() or OUTPUT_FILTER
    dlg.destroy()
    if not ok:
        return False, None, None, None
    config.set_property('curves', text)
    config.set_property('output', output)
    if lim is not None:
        config.set_property('limit', CM.format_limit(lim))
    return True, text, output, (CM.format_limit(lim) if lim is not None else '')


# ---- 过程注册 ---------------------------------------------------------------

def _add_arguments(procedure):
    procedure.add_string_argument(
        "curves", _("Curves"),
        _("Control points per component, as \"L 0,0 0.3,0.2 1,1|a 0,0 1,1\". "
          "The hue component of LCh and HSV is an offset curve: 0.5 means no "
          "shift, a flat line at another height rotates the whole ring."),
        "", GObject.ParamFlags.READWRITE)
    out = Gimp.Choice.new()
    out.add(OUTPUT_FILTER, 0, _("Live filter (re-editable)"),
            _("Attach the curves as a live filter: pixels stay untouched and "
              "re-running the dialog reads them back"))
    out.add(OUTPUT_REPLACE, 1, _("Bake into this layer"),
            _("Write the result into the layer pixels"))
    procedure.add_choice_argument(
        "output", _("Output"), _("Where the result goes"),
        out, OUTPUT_FILTER, GObject.ParamFlags.READWRITE)
    procedure.add_string_argument(
        "limit", _("Limit"),
        _("Only used by LCh Pull: the parametric gate that decides which "
          "pixels may change, as \"c 6 150 5|l 0 100 0\" — a chroma range and "
          "a lightness range, each with a feather width. An empty string "
          "means the default (everything except near-neutral pixels)."),
        "", GObject.ParamFlags.READWRITE)


class CurvesPlugin(Gimp.PlugIn):

    def do_set_i18n(self, procname):
        return True, 'gegl-color-ops', None

    def do_query_procedures(self):
        return [name for name, _s in PROCS + NOPREVIEW]

    def do_create_procedure(self, name):
        space = PROC2SPACE.get(name)
        if space is None:
            return None
        procedure = Gimp.ImageProcedure.new(
            self, name, Gimp.PDBProcType.PLUGIN, self.run, None)
        procedure.set_image_types("RGB*")
        procedure.set_sensitivity_mask(Gimp.ProcedureSensitivityMask.DRAWABLE)
        title = _(CM.SPACES[space]['title'])
        # 菜单名带 UI：同一套算子也能被脚本直接调用（lb:lab-curves 等），
        # 不加后缀在 PDB 浏览器和菜单里会是两个一模一样的功能名。
        # NoPreview 版再加一个后缀：两个变体在 PDB 里也必须是两个不同的名字。
        if is_nopreview(name):
            procedure.set_menu_label('%s NoPreview (UI)' % title)
            procedure.set_documentation(
                _("Curves per component in the %s space, without the built-in "
                  "thumbnail" % space.upper()),
                _("Same editor and same live canvas sync as the regular entry, "
                  "just without the preview picture inside the dialog — the "
                  "image window is the preview."),
                name)
        else:
            procedure.set_menu_label('%s (UI)' % title)
            procedure.set_documentation(
                _("Free-form curves per component in the %s space"
                  % space.upper()),
                _("Drag the curve to remap one component; the picture updates "
                  "as you drag. The hue component is an offset curve, so a "
                  "flat line rotates the whole hue ring without a seam."),
                name)
        procedure.set_attribution("SuperMrWang", "SuperMrWang", "2026")
        _add_arguments(procedure)
        procedure.add_menu_path("<Image>/SuperMrWang/Curves/RGB")
        return procedure

    def run(self, procedure, run_mode, image, drawables, config, data):
        if image is None or not drawables:
            return procedure.new_return_values(
                Gimp.PDBStatusType.CALLING_ERROR,
                GLib.Error(_("No image or no layer selected")))
        drawable = drawables[0]
        space = PROC2SPACE[procedure.get_name()]
        op = CM.SPACES[space]['op']
        try:
            if run_mode == Gimp.RunMode.INTERACTIVE:
                ok, text, output, limit = show_dialog(
                    procedure, config, image, drawable, space,
                    compact=is_nopreview(procedure.get_name()))
                if not ok:
                    return procedure.new_return_values(
                        Gimp.PDBStatusType.CANCEL, None)
            else:
                text = config.get_property('curves') or ''
                output = config.get_property('output') or OUTPUT_FILTER
                limit = config.get_property('limit') or ''

            if not (text or '').strip():
                return procedure.new_return_values(
                    Gimp.PDBStatusType.SUCCESS, GLib.Error())

            apply_curves(drawable, op, text, output,
                         limit=(CM.parse_limit(limit)
                                if space == PULL_SPACE else None))
            return procedure.new_return_values(
                Gimp.PDBStatusType.SUCCESS, GLib.Error())
        except Exception as exc:
            import traceback
            traceback.print_exc()
            Gimp.message("curves: %s" % exc)
            return procedure.new_return_values(
                Gimp.PDBStatusType.EXECUTION_ERROR, GLib.Error(str(exc)))


if __name__ == '__main__':
    Gimp.main(CurvesPlugin.__gtype__, _sys.argv)
