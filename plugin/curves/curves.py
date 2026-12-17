#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""===========================================================================
 SuperMrWang · 曲线 / Curves
 ---------------------------------------------------------------------------
 菜单     SuperMrWang → Curves → <空间> → LAB / LCh / HSV / HSB / HSI / HSY /
          CMYK / LCh Pull（UI 与算子成对）…
 过程     lb-plugin-curves-lab / -lch / -hsv / -hsb / -hsi / -hsy / -cmyk /
          -lchpull
 算子     lb:lab-curves / lb:lch-curves / lb:hsv-curves / lb:hsb-curves /
          lb:hsi-curves / lb:hsy-curves / lb:cmyk-curves / lb:lch-pull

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
import cairo                                    # noqa: E402  底板渐变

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
    ('lb-plugin-curves-hsb', 'hsb'),
    ('lb-plugin-curves-hsi', 'hsi'),
    ('lb-plugin-curves-hsy', 'hsy'),
    ('lb-plugin-curves-cmyk', 'cmyk'),
    ('lb-plugin-curves-lchpull', 'lchpull'),
]

# ---- 过程名 ↔ 空间 ------------------------------------------------------
#
# 一个空间一个过程名。对话框里没有缩略图：原图层上已经插着临时副本、
# 主画布跟着拖，缩略图只是同一份信息的第二份拷贝。
PROC2SPACE = dict(PROCS)

# 每个空间各自的工具子菜单：UI 和它驱动的算子（lb:lab-curves 等）收在同一个
# 子菜单里，打开是一对。路径必须和 tools/set_menu_group.py 的 SUBMENU 一致。
CURVE_MENU = {
    'lab': 'Curves/Lab/LAB Curves',
    'lch': 'Curves/LCh/LCh Curves',
    'lchpull': 'Curves/LCh/LCh Pull',
    'hsv': 'Curves/HSV/HSV Curves',
    'hsb': 'Curves/HSB/HSB Curves',
    'hsi': 'Curves/HSI/HSI Curves',
    'hsy': 'Curves/HSY/HSY Curves',
    'cmyk': 'Curves/CMYK/CMYK Curves',
}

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
GRAPH_NP = 480         # 画布的下限（小屏 / 拿不到显示器时用这个）
NP_CANVAS_MIN = 220    # 画布下限：220 见方再小抓点就挤了；
                       # 450 会把这一个家族顶到 649 高，比别家高出一截
NP_CANVAS_MAX = 1000   # 再大就只是空放大：1000 px 里曲线和抓点已经够用
NP_MARGIN_W = 24       # 左右留给窗口边框/阴影
GPAD = 9               # 画布内边距：端点画在 0/1 上，不留边会被框裁掉半个圆
HIT = 12               # 抓点的半径（px）
DEBOUNCE_MS = 45       # 拖动时画布同步的去抖间隔（越大越省，越小越跟手）

TILE_SIDE_3 = 220      # 平铺视图：3 个通道排一行，每格边长
TILE_SIDE_2 = 232      # 4 个通道（CMYK）排 2×2
GRID_CHOICES = (4, 8, 10, 16)   # 网格分格：4×4 / 8×8 / 10×10 / 16×16
GRID_DEFAULT = 10               # 默认 10×10，和 PS 的曲线图一致
HIST_EDGE = 384                 # 直方图最多读这么多像素的缩略
PICK_THUMB = 480                # 取色预览缩略图长边
PICK_SNAP = 0.01                # 新点离已有点这么近就不再重复加（横轴 0…1）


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


def np_strip_w(side):
    """色相条的宽度：跟着画布走，但至少留出右边几个数值框。

    色相条短了在深绿/深蓝那一段点不准，长了会把右边 ΔL/ΔC/Δh 挤出去；
    下限 340（原来写死的值），上限 = 画布宽 - 300（数值框那一片的最小宽度）。
    """
    return int(min(float(side), max(PULL_STRIP_W, side - 300.0)))


def np_canvas_side(dlg, garea, side, area=None):
    """画布该多大：让**整个对话框**落在「屏幕可用区高度的一半」里。

    高度不再按整屏算——十个家族的弹窗统一成半屏高（lb_style.FIT_FRACTION），
    曲线上限跟着这条走，否则画布 request 撑到 700 多，窗口比别的家族高出一半。

    除画布以外的高度（标题、预设行、通道行、底栏、以及 LCh Pull 那两张
    参数卡）是变量——字体、主题、翻译文案都会改它。所以先量一遍首选尺寸，
    再拿目标高度减掉「画布以外的部分」，不写死系数。

    量两次：画布变宽会让色相条跟着变宽，宽度会再动一点，第二遍就收敛。
    """
    wa = area or PG.monitor_workarea(dlg) or PG.workarea()
    target_h = int(round(float(wa[1]) * ST.FIT_FRACTION))
    for _ in range(2):
        garea.set_size_request(side, side)
        mn, nat = dlg.get_preferred_size()
        chrome_w = max(0, nat.width - side)
        # 画布以外的固定部分（预设行 / 通道行 / 数值框 / 底栏）实测在 200~240
        # 之间。窗口还没 map 时 get_preferred_size 只算到一半，量出来可能只有
        # 40 多——照着算会把画布放得过大，整个框比别的家族高出一截。给个下限
        # 兜住，宁可画布小一点。
        # 用**最小**高度：屏幕矮的时候窗口能不能压到目标，卡的是 min 不是 nat
        chrome_h = max(0, mn.height - side, 200)
        room = min(wa[0] - chrome_w - NP_MARGIN_W,
                   target_h - chrome_h)
        want = int(min(NP_CANVAS_MAX, room))
        print("DBG side=%s nat=%s chrome_h=%s room=%s" % (side, nat.height, chrome_h, room))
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


def _lerp3(a, b, t):
    return (a[0] + (b[0] - a[0]) * t,
            a[1] + (b[1] - a[1]) * t,
            a[2] + (b[2] - a[2]) * t)


def _ramp_rgb(ramp, t):
    """分量渐变取色：与分量色阶的直方图 / 输出条同一套配色。
    t = 0 是渐变起点（右下 (1, 0)，最小端），t = 1 是终点（左上 (0, 1)，最大端）。"""
    t = max(0.0, min(1.0, float(t)))
    if ramp == 'a':
        if t < 0.5:
            return _lerp3((0.20, 0.66, 0.24), (0.52, 0.52, 0.52), t * 2.0)
        return _lerp3((0.52, 0.52, 0.52), (0.90, 0.30, 0.90),
                      (t - 0.5) * 2.0)
    if ramp == 'b':
        if t < 0.5:
            return _lerp3((0.22, 0.40, 0.90), (0.52, 0.52, 0.52), t * 2.0)
        return _lerp3((0.52, 0.52, 0.52), (0.94, 0.88, 0.22),
                      (t - 0.5) * 2.0)
    if ramp == 'sat':
        return _lerp3((0.55, 0.55, 0.55), _hue_rgb(0.0), t)
    # CMYK 的彩墨通道和 PS 一样走互补色渐变：起点（右下）是补色，中点中性灰，
    # 终点（左上）是墨色本身；K 的补色是白，所以白→黑不变。
    if ramp == 'cyan':
        if t < 0.5:
            return _lerp3((0.90, 0.18, 0.16), (0.52, 0.52, 0.52), t * 2.0)
        return _lerp3((0.52, 0.52, 0.52), (0.0, 0.72, 0.90), (t - 0.5) * 2.0)
    if ramp == 'magenta':
        if t < 0.5:
            return _lerp3((0.20, 0.70, 0.22), (0.52, 0.52, 0.52), t * 2.0)
        return _lerp3((0.52, 0.52, 0.52), (0.90, 0.16, 0.60), (t - 0.5) * 2.0)
    if ramp == 'yellow':
        if t < 0.5:
            return _lerp3((0.22, 0.32, 0.90), (0.52, 0.52, 0.52), t * 2.0)
        return _lerp3((0.52, 0.52, 0.52), (0.96, 0.84, 0.10), (t - 0.5) * 2.0)
    if ramp == 'ink':
        return _lerp3((1.0, 1.0, 1.0), (0.09, 0.09, 0.10), t)
    return (t, t, t)


# 每个空间的每个分量 → 底板渐变。渐变轴走另一条对角线：起点右下 (1, 0)
# 是最小端，终点左上 (0, 1) 是最大端（数据坐标，y 向上）。
# 色相类（环）分量横轴就是色相，铺水平的彩虹；LCh Pull 三条曲线的横轴都是
# 色相，所以三条一样。
CURVE_RAMP = {
    ('lab', 'L'): 'gray', ('lab', 'a'): 'a', ('lab', 'b'): 'b',
    ('lch', 'L'): 'gray', ('lch', 'C'): 'sat', ('lch', 'h'): 'hue',
    ('hsv', 'H'): 'hue', ('hsv', 'S'): 'sat', ('hsv', 'V'): 'gray',
    ('hsb', 'H'): 'hue', ('hsb', 'S'): 'sat', ('hsb', 'B'): 'gray',
    ('hsi', 'H'): 'hue', ('hsi', 'S'): 'sat', ('hsi', 'I'): 'gray',
    ('hsy', 'H'): 'hue', ('hsy', 'S'): 'sat', ('hsy', 'Y'): 'gray',
    ('cmyk', 'C'): 'cyan', ('cmyk', 'M'): 'magenta',
    ('cmyk', 'Y'): 'yellow', ('cmyk', 'K'): 'ink',
    ('lchpull', 'L'): 'hue', ('lchpull', 'C'): 'hue', ('lchpull', 'h'): 'hue',
}


def _ramp_of(space, part):
    return CURVE_RAMP.get((space, part), 'gray')


# 曲线主线颜色：调哪个分量就用哪个分量的代表色（和 PS 一样，青 / 品红 / 黄
# 各用本色，明度 / 色相 / 黑版这些中性分量用白）。比底板墨色略亮一档，加上
# 深色衬底，在渐变的两头都立得住。
CURVE_LINE = {
    ('lab', 'L'): (0.96, 0.96, 0.96),
    ('lab', 'a'): (1.00, 0.50, 0.90),      # 绿↔品红轴：品红端
    ('lab', 'b'): (1.00, 0.90, 0.30),      # 蓝↔黄轴：黄端
    ('lch', 'L'): (0.96, 0.96, 0.96),
    ('lch', 'C'): (1.00, 0.58, 0.26),      # 彩度：橙红
    ('lch', 'h'): (0.96, 0.96, 0.96),
    ('hsv', 'H'): (0.96, 0.96, 0.96),
    ('hsv', 'S'): (1.00, 0.58, 0.26),
    ('hsv', 'V'): (0.96, 0.96, 0.96),
    ('hsb', 'H'): (0.96, 0.96, 0.96),
    ('hsb', 'S'): (1.00, 0.58, 0.26),
    ('hsb', 'B'): (0.96, 0.96, 0.96),
    ('hsi', 'H'): (0.96, 0.96, 0.96),
    ('hsi', 'S'): (1.00, 0.58, 0.26),
    ('hsi', 'I'): (0.96, 0.96, 0.96),
    ('hsy', 'H'): (0.96, 0.96, 0.96),
    ('hsy', 'S'): (1.00, 0.58, 0.26),
    ('hsy', 'Y'): (0.96, 0.96, 0.96),
    ('cmyk', 'C'): (0.42, 0.94, 1.00),
    ('cmyk', 'M'): (1.00, 0.44, 0.84),
    ('cmyk', 'Y'): (1.00, 0.92, 0.32),
    ('cmyk', 'K'): (0.92, 0.92, 0.94),
    ('lchpull', 'L'): (0.96, 0.96, 0.96),
    ('lchpull', 'C'): (1.00, 0.58, 0.26),
    ('lchpull', 'h'): (0.96, 0.96, 0.96),
}


def _line_of(space, part):
    return CURVE_LINE.get((space, part), (0.96, 0.96, 0.96))


# 直方图：每个空间读哪种 babl 格式、单位→属性量程的系数、分量顺序与量程。
# 走 babl 的目标格式，和分量色阶的直方图同一条路：Lab 的 D50 白点、CMYK 的
# 分色口径都在 babl 里，自己从 RGB 转必然对不上算子。
_HIST_SPEC = {
    'lab': ('CIE Lab alpha float', (1.0, 1.0, 1.0),
            (('L', 0.0, 100.0), ('a', -128.0, 127.0), ('b', -128.0, 127.0))),
    'lch': ('CIE LCH(ab) alpha float', (1.0, 1.0, 1.0),
            (('L', 0.0, 100.0), ('C', 0.0, 132.0), ('h', 0.0, 360.0))),
    'hsv': ('HSVA float', (360.0, 100.0, 100.0),
            (('H', 0.0, 360.0), ('S', 0.0, 100.0), ('V', 0.0, 100.0))),
    'hsb': ('HSVA float', (360.0, 100.0, 100.0),
            (('H', 0.0, 360.0), ('S', 0.0, 100.0), ('B', 0.0, 100.0))),
    # HSI / HSY 没有 babl 格式：格式写 None，直方图与取色走下面
    # _rgb_to_components() 的直接计算（与 common/color-levels.h 同公式）。
    'hsi': (None, (360.0, 100.0, 100.0),
            (('H', 0.0, 360.0), ('S', 0.0, 100.0), ('I', 0.0, 100.0))),
    'hsy': (None, (360.0, 100.0, 100.0),
            (('H', 0.0, 360.0), ('S', 0.0, 100.0), ('Y', 0.0, 100.0))),
    'cmyk': ('CMYK float', (100.0, 100.0, 100.0, 100.0),
             (('C', 0.0, 100.0), ('M', 0.0, 100.0),
              ('Y', 0.0, 100.0), ('K', 0.0, 100.0))),
}


def _rgb_to_components(space, r, g, b):
    """RGB 0…1 → HSI / HSY 的物理分量 [H°, S%, I%|Y%]。

    公式与 common/color-levels.h 的 lb_cl_rgb_to_hsi / lb_cl_rgb_to_hsy
    完全一致；只在没有 babl 格式的两个空间上用。
    """
    if space == 'hsi':
        tot = r + g + b
        i = tot / 3.0
        mn = min(r, g, b)
        c = max(r, g, b) - mn
        if i <= 1e-9 or c <= 1e-9:
            return [0.0, 0.0, i * 100.0]
        s = 1.0 - mn / i
        num = 0.5 * ((r - g) + (r - b))
        den = _math.sqrt((r - g) ** 2 + (r - b) * (g - b))
        if den <= 1e-9:
            h = 0.0
        else:
            theta = _math.degrees(_math.acos(max(-1.0, min(1.0, num / den))))
            h = theta if b <= g else 360.0 - theta
        h = h % 360.0
        return [h, s * 100.0, i * 100.0]
    # hsy
    mx = max(r, g, b)
    mn = min(r, g, b)
    c = mx - mn
    y = max(0.0, min(1.0, 0.30 * r + 0.59 * g + 0.11 * b))
    if c <= 1e-9:
        h = 0.0
    elif mx == r:
        h = 60.0 * _math.fmod((g - b) / c, 6.0)
    elif mx == g:
        h = 60.0 * ((b - r) / c + 2.0)
    else:
        h = 60.0 * ((r - g) / c + 4.0)
    h = h % 360.0
    return [h, c * 100.0, y * 100.0]


def _norm_hist(bins):
    """分桶计数 → 0…1（最高柱 = 1）；全空返回 None。"""
    mx = max(bins) if bins else 0
    if mx <= 0:
        return None
    return [float(b) / float(mx) for b in bins]


def _space_hists(drawable, space):
    """按当前空间读图层像素，算每个分量的 256 桶直方图（归一化到 0…1）。

    LCh Pull 三条曲线的横轴都是色相，三条共用同一张色相直方图。读不到
    （无图层 / 缺 numpy）返回 {}，底板只是不画剪影，不影响曲线编辑。"""
    if drawable is None:
        return {}
    try:
        import numpy as np
        key = 'lch' if space == PULL_SPACE else space
        fmt, scale, comps = _HIST_SPEC[key]
        if fmt is None:
            # HSI / HSY：读 RGB 浮点，按 color-levels.h 的公式向量化算分量
            w, h, data = MI.read_drawable_format(
                drawable, "R'G'B'A float", HIST_EDGE)
            arr = np.frombuffer(data, dtype='<f4').reshape(h * w, 4)
            r, g, b = arr[:, 0], arr[:, 1], arr[:, 2]
            if space == 'hsi':
                i = (r + g + b) / 3.0
                mn = np.minimum(np.minimum(r, g), b)
                mx = np.maximum(np.maximum(r, g), b)
                c = mx - mn
                s = np.where(i > 1e-9, 1.0 - mn / np.maximum(i, 1e-9), 0.0)
                num = 0.5 * ((r - g) + (r - b))
                den = np.sqrt((r - g) ** 2 + (r - b) * (g - b))
                theta = np.degrees(np.arccos(
                    np.clip(num / np.where(den > 1e-9, den, 1.0), -1.0, 1.0)))
                hh = np.where(b <= g, theta, 360.0 - theta)
                hh = np.where((i <= 1e-9) | (c <= 1e-9), 0.0, hh)
                hh = np.mod(hh, 360.0)
                vals_list = [hh, np.clip(s, 0.0, 1.0) * 100.0,
                             np.clip(i, 0.0, 1.0) * 100.0]
            else:
                mx = np.maximum(np.maximum(r, g), b)
                mn = np.minimum(np.minimum(r, g), b)
                c = mx - mn
                safe = np.where(c > 1e-9, c, 1.0)
                hh = np.where(
                    mx == r, 60.0 * np.mod((g - b) / safe, 6.0),
                    np.where(mx == g, 60.0 * ((b - r) / safe + 2.0),
                             60.0 * ((r - g) / safe + 4.0)))
                hh = np.where(c <= 1e-9, 0.0, np.mod(hh, 360.0))
                yy = np.clip(0.30 * r + 0.59 * g + 0.11 * b, 0.0, 1.0)
                vals_list = [hh, np.clip(c, 0.0, 1.0) * 100.0, yy * 100.0]
            out = {}
            for i2, (name, lo, hi) in enumerate(comps):
                nb = _norm_hist(np.histogram(
                    vals_list[i2], bins=256, range=(lo, hi))[0].tolist())
                if nb is not None:
                    out[name] = nb
            return out
        w, h, data = MI.read_drawable_format(drawable, fmt, HIST_EDGE)
        arr = np.frombuffer(data, dtype='<f4')
        n = max(1, len(arr) // max(1, w * h))
        arr = arr.reshape(h * w, n)
        out = {}
        if space == PULL_SPACE:
            hue = arr[:, 2] * scale[2]
            bins = _norm_hist(np.histogram(
                hue, bins=256, range=(0.0, 360.0))[0].tolist())
            if bins is not None:
                for name, _ring in CM.SPACES[space]['parts']:
                    out[name] = bins
            return out
        for i, (name, lo, hi) in enumerate(comps):
            if i >= n:
                break
            vals = arr[:, i] * scale[i]
            nb = _norm_hist(np.histogram(
                vals, bins=256, range=(lo, hi))[0].tolist())
            if nb is not None:
                out[name] = nb
        return out
    except Exception:
        return {}


# ---- 取色器：像素 / 颜色 → 当前空间的分量 → 曲线横坐标 ---------------------

def _unpack_floats(raw, n):
    import struct
    n = max(0, min(int(n), len(raw) // 4))
    if n <= 0:
        return []
    return list(struct.unpack('<%df' % n, raw[:4 * n]))


def _read_pixel_bytes(drawable, fmt, x, y):
    rect = Gegl.Rectangle.new(int(x), int(y), 1, 1)
    raw = drawable.get_buffer().get(rect, 1.0, fmt, Gegl.AbyssPolicy.NONE)
    return bytes(bytearray(raw))


def _pixel_components(space, drawable, x, y):
    """读图层在 (x, y) 的像素，返回当前空间各分量的物理值。"""
    key = 'lch' if space == PULL_SPACE else space
    fmt, scale, comps = _HIST_SPEC[key]
    if fmt is None:
        raw = _read_pixel_bytes(drawable, "R'G'B'A float", x, y)
        vals = _unpack_floats(raw, 3)
        if len(vals) < 3:
            raise ValueError("pixel too short")
        return _rgb_to_components(space, vals[0], vals[1], vals[2])
    raw = _read_pixel_bytes(drawable, fmt, x, y)
    vals = _unpack_floats(raw, min(len(raw) // 4, len(comps)))
    return [vals[i] * scale[i] for i in range(len(vals))]


def _pixel_rgb(drawable, x, y):
    raw = _read_pixel_bytes(drawable, "R'G'B'A u8", x, y)
    if len(raw) < 3:
        raise ValueError("pixel too short")
    return raw[0], raw[1], raw[2]


def _color_components(space, rgb):
    """RGB 0…255 → 当前空间各分量的物理值（babl 换算，和直方图同口径）。"""
    key = 'lch' if space == PULL_SPACE else space
    fmt, scale, comps = _HIST_SPEC[key]
    if fmt is None:
        return _rgb_to_components(space, rgb[0] / 255.0, rgb[1] / 255.0,
                                  rgb[2] / 255.0)
    try:
        gi.require_version('Babl', '0.1')
        from gi.repository import Babl
        c = Gegl.Color.new("rgb(%.6f, %.6f, %.6f)" % (
            rgb[0] / 255.0, rgb[1] / 255.0, rgb[2] / 255.0))
        raw = bytes(c.get_bytes(Babl.format(fmt)).get_data())
        vals = _unpack_floats(raw, min(len(raw) // 4, len(comps)))
        return [vals[i] * scale[i] for i in range(len(vals))]
    except Exception:
        return None


def _part_x(space, part, phys):
    """分量物理值 → 曲线横坐标（0…1）与显示用读数。"""
    comps = _HIST_SPEC['lch' if space == PULL_SPACE else space][2]
    names = [c[0] for c in comps]
    if space == PULL_SPACE:
        i = names.index('h')
        v = phys[i] if i < len(phys) else 0.0
        return min(max(v / 360.0, 0.0), 1.0), 'hue', v
    i = names.index(part)
    v = phys[i] if i < len(phys) else 0.0
    lo, hi = comps[i][1], comps[i][2]
    x = (v - lo) / (hi - lo) if hi != lo else 0.0
    return min(max(x, 0.0), 1.0), part, v


def _format_part_value(space, part, value):
    if space == PULL_SPACE or part in ('h', 'H'):
        return "%.0f°" % value
    if space in ('cmyk', 'hsi', 'hsy') or part in ('S', 'V', 'B', 'I', 'Y'):
        return "%.0f%%" % value
    return "%.1f" % value


def _grid(cr, s, ring, ramp=None, hist=None, grid_n=GRID_DEFAULT):
    """底板 + 直方图 + 网格。底板按分量铺渐变：轴从右下 (1, 0) 的最小端走到
    左上 (0, 1) 的最大端（色相是水平彩虹），曲线偏离对角线后，身后的底色直接
    告诉你输出落在哪。直方图（当前分量的像素分布）以中灰剪影压在渐变上、曲线
    之下；网格按 grid_n 分格（默认 10×10，和 PS 一致）。没有渐变时退回平灰。"""
    _round_path(cr, 0, 0, s, s, 8.0)
    cr.set_source_rgb(*GRAPH_BG)
    cr.fill()

    cr.save()
    _round_path(cr, 0, 0, s, s, 8.0)
    cr.clip()

    if ramp:
        if ramp == 'hue':
            grad = cairo.LinearGradient(0, 0, s, 0)
            for k in range(13):
                r, g, b = _hue_rgb(k * 30.0)
                grad.add_color_stop_rgb(k / 12.0, r, g, b)
            cr.set_source(grad)
            cr.paint_with_alpha(0.58)       # 压暗一档，浅色曲线仍立得住
        else:
            # 屏幕坐标 y 向下：右下 (s, s) 是数据坐标 (1, 0) 起点，左上 (0, 0)
            # 是 (0, 1) 终点；把原来的渐变轴顺时针转 90°。
            grad = cairo.LinearGradient(s, s, 0, 0)
            grad.add_color_stop_rgb(0.0, *_ramp_rgb(ramp, 0.0))
            if ramp in ('a', 'b', 'sat', 'cyan', 'magenta', 'yellow'):
                grad.add_color_stop_rgb(0.5, *_ramp_rgb(ramp, 0.5))
            grad.add_color_stop_rgb(1.0, *_ramp_rgb(ramp, 1.0))
            cr.set_source(grad)
            cr.paint()

    # 直方图剪影（PS 式）：从底边往上长，最高柱顶到画布上方 94%。
    # 中灰半透明：深色端看得见、浅色端也看得见，网格和曲线画在它上面。
    if hist:
        cr.move_to(0, s)
        step = s / float(len(hist))
        for i, v in enumerate(hist):
            cr.line_to((i + 0.5) * step, s - min(1.0, v) * s * 0.94)
        cr.line_to(s, s)
        cr.close_path()
        cr.set_source_rgba(0.5, 0.5, 0.5, 0.38)
        cr.fill_preserve()
        cr.set_line_width(1.0)
        cr.set_source_rgba(0.5, 0.5, 0.5, 0.52)
        cr.stroke()

    # 网格线用中灰：在深色底上是浅线、在浅色底上是暗线，两头都看得见。
    # 分格多（10 / 16）时压淡一点，免得盖住直方图和曲线。
    n_grid = max(2, int(grid_n or GRID_DEFAULT))
    ga = 0.26 if n_grid >= 10 else 0.34
    cr.set_line_width(1.0)
    for i in range(1, n_grid):
        cr.set_source_rgba(0.5, 0.5, 0.5, ga)
        pos = i * s / float(n_grid)
        cr.move_to(pos, 0); cr.line_to(pos, s)
        cr.move_to(0, pos); cr.line_to(s, pos)
        cr.stroke()

    # 参考线：普通分量画对角线；色相画中轴（0.5 = 不偏）。暗衬 + 亮芯，
    # 横跨渐变的两头都不丢。
    cr.set_dash([3, 5])
    for lw, a in ((1.8, 0.26), (1.0, 0.46)):
        cr.set_line_width(lw)
        if lw > 1.2:
            cr.set_source_rgba(0.0, 0.0, 0.0, a)
        else:
            cr.set_source_rgba(1.0, 1.0, 1.0, a)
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

    # 细边：浅色渐变那头顶在白色卡片上会糊在一起，改用深色细边
    _round_path(cr, 0.5, 0.5, s - 1.0, s - 1.0, 8.0)
    cr.set_line_width(1.0)
    cr.set_source_rgba(0.0, 0.0, 0.0, 0.28)
    cr.stroke()


def _curve_path(cr, s, lut):
    cr.move_to(0, s - lut[0] * s)
    n = len(lut)
    for i in range(1, n, 4):
        cr.line_to(i * s / (n - 1.0), s - lut[i] * s)
    cr.line_to(s, s - lut[-1] * s)


def draw_graph(cr, s, points, lut, ring, accent=(0.96, 0.96, 0.96), ramp=None,
               hist=None, grid_n=GRID_DEFAULT):
    _grid(cr, s, ring, ramp, hist, grid_n)

    _curve_path(cr, s, lut)
    # 渐变底板上主线碰到同色端会糊：先描一道深色衬底再上主线
    cr.set_line_width(4.6)
    cr.set_source_rgba(0.0, 0.0, 0.0, 0.42)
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
        if ev.button != 1:                  # 中键/右键不拖色相
            return False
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


def build_dialog(procedure, config, image, drawable, space):
    """建出对话框但**不 run()**：无头回归直接调 ctx['refresh']()。

    一块画布，没有缩略图：画布本身跟着拖动变，对话框只放曲线与参数。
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
    dlg.set_title(_(CM.SPACES[space]['title']))
    dlg.add_button(_("_Cancel"), Gtk.ResponseType.CANCEL)
    dlg.add_button(_("_Apply"), Gtk.ResponseType.OK)
    dlg.set_default_response(Gtk.ResponseType.OK)
    # 整块就是一块画布：允许拉大窗口，画布跟着长。
    dlg.set_resizable(True)
    # 换屏要连画布一起重算，自己管；别让 lb_style 再按窗口高改一遍
    dlg._lb_follows = True
    # 和别的弹窗同一套皮：.lb-dialog 让按钮/输入框的规则生效
    dlg.get_style_context().add_class('lb-dialog')
    # 只有这一个家族传不了 adaptive：它可拉大是画布在用（见上面注释），
    # 尺寸统一和换屏都由本函数自己接线，lb_style 只负责给它开局高度
    ST._style_action_buttons(dlg)

    outer = Gtk.Box.new(Gtk.Orientation.VERTICAL, 10)
    outer.set_border_width(14)
    dlg.get_content_area().add(outer)

    top = Gtk.Box.new(Gtk.Orientation.HORIZONTAL, 12)
    outer.add(top)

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
    # 标题行：空间徽标 + 标题 +（有预设时）预设下拉，同占一行，不额外吃高度
    _badge_txt = 'PULL' if space == PULL_SPACE else space.upper()
    head_row = ST.header(_badge_txt, _("Curves"))
    right.add(head_row)

    combo_preset = None
    space_presets = [p for p in (PD.PRESETS if PD else [])
                     if p.get('space') == space]
    if space_presets:
        gap_h = Gtk.Box.new(Gtk.Orientation.HORIZONTAL, 0)
        gap_h.set_hexpand(True)
        head_row.add(gap_h)
        pre_row = Gtk.Box.new(Gtk.Orientation.HORIZONTAL, 8)
        pre_row.set_valign(Gtk.Align.CENTER)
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
        combo_preset.set_tooltip_text(
            _("Start from a preset, then keep editing by hand"))
        pre_row.add(combo_preset)
        head_row.add(pre_row)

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

    chk_tile = Gtk.CheckButton.new_with_label(_("Tile all channels"))
    chk_tile.set_tooltip_text(
        _("Show every channel's curve at once; uncheck to edit one channel "
          "at a time"))
    chan_row.add(chk_tile)

    chan_row.add(_label(_("Grid"), dim=True))
    grid_combo = Gtk.ComboBoxText.new()
    for _gn in GRID_CHOICES:
        grid_combo.append(str(_gn), "%d×%d" % (_gn, _gn))
    grid_combo.set_active_id(str(GRID_DEFAULT))
    grid_combo.set_tooltip_text(
        _("Grid size: how many cells the graph is divided into"))
    chan_row.add(grid_combo)

    pick_btn = Gtk.ToggleButton.new_with_label(_("Pick"))
    pick_btn.get_style_context().add_class('lb-ghost')
    pick_btn.set_tooltip_text(
        _("Sample colours with GIMP's Color Picker (O) on the canvas and "
          "add them to the curve"))
    chan_row.add(pick_btn)

    preview_btn = Gtk.ToggleButton.new_with_label(_("Preview"))
    preview_btn.get_style_context().add_class('lb-ghost')
    preview_btn.set_tooltip_text(
        _("Show or hide the preview thumbnail; click a colour in it to add "
          "its point to the curve"))
    chan_row.add(preview_btn)

    reset = Gtk.Button.new_with_label(_("Reset"))
    reset.get_style_context().add_class('lb-ghost')
    reset.set_tooltip_text(_("Reset this channel to a straight line"))
    chan_row.add(reset)
    right.add(chan_row)

    garea = Gtk.DrawingArea.new()
    # 初始画布不能给 GRAPH_NP(480)：那是「占满整屏」时代的默认值，450 的
    # request 会把窗口的最小高度顶到 700 多，后面就算把画布算小了，窗口也
    # 缩不回来（Gtk 窗口不会自己减小到 min 以下之外）。先按统一高度减掉
    # 固定部分给个初值，map 之后 on_first_map 再精确算一遍。
    _wa = PG.monitor_workarea(None) or PG.workarea()
    gside = max(NP_CANVAS_MIN,
                min(GRAPH_NP, int(round(float(_wa[1]) * ST.FIT_FRACTION)) - 330))
    garea.set_size_request(gside, gside)
    garea.set_can_focus(True)
    # size_request 当下限用，画布随窗口一起长：geom() 取分配区里最大的
    # 正方形并居中，所以窗口拉大了画面就跟着大，不会被裁成一条
    garea.set_hexpand(True)
    garea.set_vexpand(True)
    garea.add_events(Gdk.EventMask.BUTTON_PRESS_MASK |
                     Gdk.EventMask.BUTTON_RELEASE_MASK |
                     Gdk.EventMask.POINTER_MOTION_MASK)
    right.add(garea)

    # 平铺视图：所有通道各一块小画布，同时看得见、都能直接点/拖/右键删点。
    # 默认隐藏，勾「平铺所有通道」才换上来；取消勾选回到原来的单画布。
    tile_box = Gtk.Grid.new()
    tile_box.set_row_spacing(8)
    tile_box.set_column_spacing(10)
    tile_box.set_halign(Gtk.Align.CENTER)
    tile_areas = []
    _n_parts = len(parts)
    _tcols = _n_parts if _n_parts <= 3 else 2
    _tside = TILE_SIDE_3 if _tcols == 3 else TILE_SIDE_2
    for ti, (name, ring) in enumerate(parts):
        if space == PULL_SPACE:
            _suffix = _("  (by hue)")
        else:
            _suffix = _("  (hue shift)") if ring else ""
        cell = Gtk.Box.new(Gtk.Orientation.VERTICAL, 4)
        cell.add(_label(name + _suffix, bold=True, xalign=0.0))
        tarea = Gtk.DrawingArea.new()
        tarea.set_size_request(_tside, _tside)
        tarea.set_can_focus(True)
        tarea.add_events(Gdk.EventMask.BUTTON_PRESS_MASK |
                         Gdk.EventMask.BUTTON_RELEASE_MASK |
                         Gdk.EventMask.POINTER_MOTION_MASK)
        cell.add(tarea)
        tile_box.attach(cell, ti % _tcols, ti // _tcols, 1, 1)
        tile_areas.append({'area': tarea, 'part': name, 'ring': ring,
                           'index': ti})
    right.add(tile_box)
    tile_box.show_all()
    tile_box.set_no_show_all(True)
    tile_box.hide()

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
    # 两行短句：底栏左边是提示、右边是输出方式，第一行太长会被挤成三行
    hint_text = "%s\n%s" % (
        _("Click to add · drag to bend · right-click to remove"),
        _("Preview samples a thumbnail · Pick follows GIMP's picker (O)"))
    hint = _label(hint_text, dim=True, cls='lb-hint')
    hint.set_hexpand(True)
    # 不换行：带 wrap 的 Label 最小高度按「极窄宽度下折几行」算，实测 156 px
    # （自然高度才 26），把整个对话框的最低高度顶到 642，画布怎么算都压不下来。
    # 两行文本在 56 字符里排得下，外层真不够时用省略号收尾。
    hint.set_line_wrap(False)
    try:
        from gi.repository import Pango
        hint.set_ellipsize(Pango.EllipsizeMode.END)
    except Exception:
        pass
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

    # 画布先给下限，真正的尺寸等窗口 map 之后按屏幕可用区算（见下面的
    # fit_canvas）——没显示的对话框 get_preferred_size() 只报自己的边框
    # 34×34，量不出内容有多高。
    if pull.get('strip') is not None:
        pull['strip'].set_size_request(np_strip_w(gside), PULL_STRIP_H)

    ctx = {
        'dlg': dlg, 'state': state, 'space': space, 'op': op,
        'chan': 0, 'drag': None, 'pending': False, 'upgrade': False,
        'syncing': False,
        'gside': gside,
        'garea': garea, 'live': None,
        'tile_mode': False, 'tile_chk': chk_tile, 'tile_box': tile_box,
        'tiles': tile_areas, 'drag_tile': None,
        'grid_n': GRID_DEFAULT, 'grid_combo': grid_combo,
        'hists': _space_hists(drawable, space),
        'combo': combo, 'combo_out': combo_out, 'config': config,
        'reset_btn': reset, 'pick_btn': pick_btn, 'preview_btn': preview_btn,
        'preset': combo_preset, 'presets': space_presets,
        'pull': pull,
        'limit': lambda: (dict(pull['limit']) if space == PULL_SPACE else None),
        'text': lambda: CM.format_set(
            {n: state[n] for n, _r in parts}),
    }

    # -- 取色器：左侧预览卡（默认隐藏，点 Pick 才展开）--------------------------
    def on_draw_swatch(_area, cr):
        w = _area.get_allocated_width()
        h = _area.get_allocated_height()
        if w <= 1 or h <= 1:
            w, h = _area.get_size_request()
            w = max(1, w if w > 1 else 18)
            h = max(1, h if h > 1 else 18)
        rgb = ctx.get('pick_rgb')
        _round_path(cr, 0.5, 0.5, w - 1.0, h - 1.0, 3.0)
        if rgb is None:
            cr.set_source_rgba(0.5, 0.5, 0.5, 0.22)
        else:
            cr.set_source_rgb(rgb[0] / 255.0, rgb[1] / 255.0,
                              rgb[2] / 255.0)
        cr.fill_preserve()
        cr.set_source_rgba(0.0, 0.0, 0.0, 0.35)
        cr.set_line_width(1.0)
        cr.stroke()
        return False

    pick_card = _card(Gtk, 8)
    pick_card.add(_sect(_("Pick from image")))
    pick_area = Gtk.DrawingArea.new()
    pick_area.set_size_request(gside, gside)
    pick_area.set_hexpand(True)
    pick_area.set_vexpand(True)
    pick_area.add_events(Gdk.EventMask.BUTTON_PRESS_MASK)
    pick_card.add(pick_area)
    pick_info_row = Gtk.Box.new(Gtk.Orientation.HORIZONTAL, 8)
    pick_swatch = Gtk.DrawingArea.new()
    pick_swatch.set_size_request(18, 18)
    pick_swatch.set_valign(Gtk.Align.CENTER)
    pick_swatch.connect('draw', on_draw_swatch)
    pick_info_row.add(pick_swatch)
    pick_info = _label(_("Pick a colour to add a point"), dim=True,
                       cls='lb-hint')
    pick_info.set_hexpand(True)
    pick_info_row.add(pick_info)
    pick_card.add(pick_info_row)
    pick_card.add(_label(
        _("Click the preview, or press Pick and use GIMP's Color Picker (O) "
          "on the canvas"),
        dim=True, cls='lb-hint'))
    pick_card.show_all()
    pick_card.set_no_show_all(True)
    pick_card.hide()
    top.pack_start(pick_card, False, False, 0)
    ctx.update({
        'pick_mode': False, 'preview_open': False,
        'pick_card': pick_card, 'pick_area': pick_area,
        'pick_swatch': pick_swatch, 'pick_info': pick_info,
        'pick_marks': [], 'pick_rgb': None, 'pick_thumb': None,
        'pick_timer': None, 'pick_fg': None,
    })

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
        return False

    def schedule():
        if ctx['pending']:
            return
        ctx['pending'] = True
        GLib.timeout_add(DEBOUNCE_MS, refresh_preview)

    def redraw_graph():
        garea.queue_draw()
        for t in tile_areas:
            t['area'].queue_draw()

    # -- 取色器：预览取色 + 跟 GIMP 取色器（前景色）联动 ------------------------
    def update_pick_info(text, rgb=None):
        if rgb is not None:
            ctx['pick_rgb'] = rgb
            pick_swatch.queue_draw()
        pick_info.set_markup(
            "<span size='small' alpha='62%%'>%s</span>"
            % GLib.markup_escape_text(text))

    def pick_reset_info():
        ctx['pick_rgb'] = None
        update_pick_info(_("Pick a colour to add a point"))
        if ctx.get('pick_area') is not None:
            pick_area.queue_draw()

    def load_pick_thumb():
        if ctx.get('pick_thumb') is not None:
            return ctx['pick_thumb']
        thumb = {}
        try:
            tw, th, data = MI.read_drawable_format(
                drawable, "R'G'B'A u8", PICK_THUMB)
            if tw > 0 and th > 0 and len(data) >= tw * th * 4:
                thumb = {'w': tw, 'h': th, 'data': data, 'pb': None,
                         'scaled': None, 'scaled_size': None}
        except Exception:
            thumb = {}
        ctx['pick_thumb'] = thumb
        return thumb

    def pick_thumb_pixbuf():
        thumb = load_pick_thumb()
        if not thumb:
            return None
        if thumb.get('pb') is None:
            try:
                gi.require_version('GdkPixbuf', '2.0')
                from gi.repository import GdkPixbuf
                thumb['pb'] = GdkPixbuf.Pixbuf.new_from_bytes(
                    GLib.Bytes.new(thumb['data']),
                    GdkPixbuf.Colorspace.RGB, True, 8,
                    thumb['w'], thumb['h'], thumb['w'] * 4)
            except Exception:
                thumb['pb'] = False
        return thumb.get('pb') or None

    def pick_geom():
        aw = pick_area.get_allocated_width()
        ah = pick_area.get_allocated_height()
        if aw <= 1 or ah <= 1:
            aw = ah = max(1, pick_area.get_size_request()[0],
                          int(ctx.get('gside') or 0))
        side = float(max(1, min(aw, ah)))
        x0 = (aw - side) / 2.0
        y0 = (ah - side) / 2.0
        pad = 6.0
        inner = max(1.0, side - 2 * pad)
        thumb = ctx.get('pick_thumb') or {}
        tw, th = thumb.get('w', 0), thumb.get('h', 0)
        if tw > 0 and th > 0:
            sc = min(inner / float(tw), inner / float(th))
            iw, ih = tw * sc, th * sc
            ix = x0 + pad + (inner - iw) / 2.0
            iy = y0 + pad + (inner - ih) / 2.0
        else:
            ix = iy = iw = ih = 0.0
        return x0, y0, side, ix, iy, iw, ih

    def on_draw_pick(_area, cr):
        x0, y0, side, ix, iy, iw, ih = pick_geom()
        _round_path(cr, x0, y0, side, side, 8.0)
        cr.set_source_rgb(*GRAPH_BG)
        cr.fill()
        thumb = load_pick_thumb()
        pb = pick_thumb_pixbuf() if thumb else None
        if pb is not None and iw > 0 and ih > 0:
            try:
                gi.require_version('GdkPixbuf', '2.0')
                from gi.repository import GdkPixbuf
                sw = max(1, int(round(iw)))
                sh = max(1, int(round(ih)))
                if (thumb.get('scaled') is None or
                        thumb.get('scaled_size') != (sw, sh)):
                    thumb['scaled'] = pb.scale_simple(
                        sw, sh, GdkPixbuf.InterpType.BILINEAR)
                    thumb['scaled_size'] = (sw, sh)
                if thumb.get('scaled') is not None:
                    cr.save()
                    _round_path(cr, x0, y0, side, side, 8.0)
                    cr.clip()
                    Gdk.cairo_set_source_pixbuf(cr, thumb['scaled'], ix, iy)
                    cr.paint()
                    cr.restore()
            except Exception:
                pass
        _round_path(cr, x0 + 0.5, y0 + 0.5, side - 1.0, side - 1.0, 8.0)
        cr.set_line_width(1.0)
        cr.set_source_rgba(0.0, 0.0, 0.0, 0.28)
        cr.stroke()
        if iw > 0 and ih > 0:
            part = parts[ctx['chan']][0]
            W = max(1, drawable.get_width())
            H = max(1, drawable.get_height())
            for m in ctx.get('pick_marks', []):
                if m.get('part') != part:
                    continue
                px = ix + (m['sx'] + 0.5) / float(W) * iw
                py = iy + (m['sy'] + 0.5) / float(H) * ih
                cr.arc(px, py, 5.5, 0, 6.2832)
                cr.set_source_rgba(0.0, 0.0, 0.0, 0.75)
                cr.set_line_width(2.4)
                cr.stroke()
                cr.arc(px, py, 5.5, 0, 6.2832)
                cr.set_source_rgba(1.0, 1.0, 1.0, 0.95)
                cr.set_line_width(1.4)
                cr.stroke()
        return False

    def pick_add(part, x, rgb, sx=None, sy=None):
        """在 part 曲线上横坐标 x 处加一个点，纵坐标取当前曲线的值。"""
        x = min(max(float(x), 0.0), 1.0)
        pts = state[part]
        near = None
        for i, (px, _py) in enumerate(pts):
            if abs(px - x) < PICK_SNAP:
                near = i
                break
        added = False
        full = False
        if near is None:
            if len(pts) < CM.MAX_POINTS:
                lut, _id = CM.build(pts)
                idx = int(round(x * (CM.LUT_N - 1)))
                y = lut[max(0, min(CM.LUT_N - 1, idx))]
                pts.append((x, y))
                pts.sort(key=lambda p: p[0])
                mark_custom()
                redraw_graph()
                schedule()
                added = True
            else:
                y = None
                full = True
        else:
            y = pts[near][1]
        if sx is not None and sy is not None:
            ctx.setdefault('pick_marks', []).append(
                {'part': part, 'sx': int(sx), 'sy': int(sy), 'rgb': rgb})
            if len(ctx['pick_marks']) > 64:
                ctx['pick_marks'] = ctx['pick_marks'][-64:]
            pick_area.queue_draw()
        return {'part': part, 'x': x, 'y': y, 'rgb': rgb,
                'added': added, 'full': full}

    def pick_status(res, label_part, value, rgb):
        if res.get('full'):
            txt = _("Point limit reached (32)")
        else:
            txt = "%s %s  ·  #%02X%02X%02X" % (
                _("hue") if label_part == 'hue' else label_part,
                _format_part_value(space, label_part
                                   if label_part != 'hue' else 'h', value),
                rgb[0], rgb[1], rgb[2])
        update_pick_info(txt, rgb)
        res['text'] = txt
        res['value'] = value
        return res

    def pick_at_pixel(sx, sy):
        part = parts[ctx['chan']][0]
        W = max(1, drawable.get_width())
        H = max(1, drawable.get_height())
        sx = int(min(max(int(sx), 0), W - 1))
        sy = int(min(max(int(sy), 0), H - 1))
        try:
            phys = _pixel_components(space, drawable, sx, sy)
            x, label_part, value = _part_x(space, part, phys)
        except Exception:
            return None
        try:
            rgb = _pixel_rgb(drawable, sx, sy)
        except Exception:
            rgb = (0, 0, 0)
        res = pick_add(part, x, rgb, sx, sy)
        res['label_part'] = label_part
        return pick_status(res, label_part, value, rgb)

    def pick_from_rgb(rgb):
        part = parts[ctx['chan']][0]
        phys = _color_components(space, rgb)
        if phys is None:
            return None
        x, label_part, value = _part_x(space, part, phys)
        res = pick_add(part, x, rgb)
        res['label_part'] = label_part
        return pick_status(res, label_part, value, rgb)

    def on_pick_press(_area, ev):
        if ev.button != 1:
            return False
        thumb = load_pick_thumb()
        if not thumb:
            return True
        x0, y0, side, ix, iy, iw, ih = pick_geom()
        if iw <= 0 or ih <= 0:
            return True
        if not (ix <= ev.x < ix + iw and iy <= ev.y < iy + ih):
            return True
        tx = int((ev.x - ix) / iw * thumb['w'])
        ty = int((ev.y - iy) / ih * thumb['h'])
        tx = min(max(tx, 0), thumb['w'] - 1)
        ty = min(max(ty, 0), thumb['h'] - 1)
        W = max(1, drawable.get_width())
        H = max(1, drawable.get_height())
        sx = min(max(int((tx + 0.5) * W / float(thumb['w'])), 0), W - 1)
        sy = min(max(int((ty + 0.5) * H / float(thumb['h'])), 0), H - 1)
        pick_at_pixel(sx, sy)
        return True

    def poll_fg():
        ctx['pick_timer'] = None
        if not ctx.get('pick_mode'):
            return False
        try:
            rgba = Gimp.context_get_foreground().get_rgba()
            key = (round(rgba.red, 4), round(rgba.green, 4),
                   round(rgba.blue, 4))
        except Exception:
            key = None
            rgba = None
        if key is not None and key != ctx.get('pick_fg'):
            first = ctx.get('pick_fg') is None
            ctx['pick_fg'] = key
            if not first:
                rgb = (int(round(rgba.red * 255)),
                       int(round(rgba.green * 255)),
                       int(round(rgba.blue * 255)))
                pick_from_rgb(rgb)
        if ctx.get('pick_mode'):
            ctx['pick_timer'] = GLib.timeout_add(140, poll_fg)
        return False

    def set_preview_open(on):
        """Preview 按钮：只管缩略预览卡的展开/收起，不碰画布取色模式。"""
        on = bool(on)
        if bool(ctx.get('preview_open')) == on:
            return
        ctx['preview_open'] = on
        if on:
            load_pick_thumb()
            pick_card.set_visible(True)
            pick_area.queue_draw()
        else:
            pick_card.hide()
        b = ctx.get('preview_btn')
        if b is not None and bool(b.get_active()) != on:
            b.set_active(on)
        GLib.idle_add(force_fit)

    def set_pick_mode(on):
        """Pick 按钮：只管盯 GIMP 前景色（画布取色器），不展开预览卡。"""
        on = bool(on)
        if bool(ctx.get('pick_mode')) == on:
            return
        ctx['pick_mode'] = on
        if on:
            try:
                rgba = Gimp.context_get_foreground().get_rgba()
                ctx['pick_fg'] = (round(rgba.red, 4), round(rgba.green, 4),
                                  round(rgba.blue, 4))
            except Exception:
                ctx['pick_fg'] = None
            if ctx.get('pick_timer') is None:
                ctx['pick_timer'] = GLib.timeout_add(140, poll_fg)
        else:
            if ctx.get('pick_timer') is not None:
                try:
                    GLib.source_remove(ctx['pick_timer'])
                except Exception:
                    pass
                ctx['pick_timer'] = None
        b = ctx.get('pick_btn')
        if b is not None and bool(b.get_active()) != on:
            b.set_active(on)

    def on_destroy(_w):
        ctx['pick_mode'] = False
        ctx['preview_open'] = False
        if ctx.get('pick_timer') is not None:
            try:
                GLib.source_remove(ctx['pick_timer'])
            except Exception:
                pass
            ctx['pick_timer'] = None

    pick_btn.connect('toggled', lambda b: set_pick_mode(b.get_active()))
    preview_btn.connect('toggled', lambda b: set_preview_open(b.get_active()))
    pick_area.connect('draw', on_draw_pick)
    pick_area.connect('button-press-event', on_pick_press)
    dlg.connect('destroy', on_destroy)
    ctx['set_pick'] = set_pick_mode
    ctx['set_preview'] = set_preview_open
    ctx['pick_pixel'] = pick_at_pixel
    ctx['pick_from_rgb'] = pick_from_rgb
    ctx['poll_fg'] = poll_fg
    ctx['pick_geom'] = pick_geom
    ctx['pick_reset_info'] = pick_reset_info

    def geom(area):
        """画布可以用多大：取分配尺寸里最大的正方形，居中。"""
        aw, ah = area.get_allocated_width(), area.get_allocated_height()
        side = float(max(gside, min(aw, ah)))
        return (aw - side) / 2.0, (ah - side) / 2.0, side - 2 * GPAD

    def on_draw_graph(_area, cr):
        lut, _id = CM.build(current())
        x0, y0, side = geom(garea)
        name = parts[ctx['chan']][0]
        cr.translate(x0 + GPAD, y0 + GPAD)
        draw_graph(cr, side, current(), lut, ring_of(ctx['chan']),
                   accent=_line_of(space, name),
                   ramp=_ramp_of(space, name),
                   hist=ctx['hists'].get(name),
                   grid_n=ctx.get('grid_n', GRID_DEFAULT))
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
        if ev.button != 1:                  # 右键已处理，中键等不当作加点
            return False
        if idx is None:
            x, y = to_data(ev.x, ev.y)
            pts.append((x, y))
            pts.sort(key=lambda p: p[0])
            idx = min(range(len(pts)), key=lambda i: abs(pts[i][0] - x))
            mark_custom()
        ctx['drag'] = idx
        ctx['drag_tile'] = None
        garea.grab_focus()
        redraw_graph()
        return True

    def on_motion(_area, ev):
        if ctx['drag'] is None or ctx.get('drag_tile') is not None:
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
        if ctx.get('drag_tile') is None:
            ctx['drag'] = None
        return True

    def on_chan(_combo):
        ctx['chan'] = combo.get_active()
        if ctx.get('pick_info') is not None:
            pick_reset_info()
        redraw_graph()

    def on_grid(_combo):
        try:
            ctx['grid_n'] = int(_combo.get_active_id() or GRID_DEFAULT)
        except Exception:
            ctx['grid_n'] = GRID_DEFAULT
        redraw_graph()

    def on_reset(_btn):
        if ctx.get('tile_mode'):
            for name, ring in parts:
                state[name] = CM.default_points(ring)
        else:
            state[parts[ctx['chan']][0]] = CM.default_points(
                ring_of(ctx['chan']))
        mark_custom()
        ctx['pick_marks'] = []
        if ctx.get('pick_info') is not None:
            pick_reset_info()
        redraw_graph(); schedule()

    garea.connect('draw', on_draw_graph)
    garea.connect('button-press-event', on_press)
    garea.connect('motion-notify-event', on_motion)
    garea.connect('button-release-event', on_release)
    combo.connect('changed', on_chan)
    grid_combo.connect('changed', on_grid)
    if combo_preset is not None:
        combo_preset.connect('changed', on_preset)
    reset.connect('clicked', on_reset)

    # -- 平铺视图的绘制与编辑：每个小卡各管自己的通道 --------------------------
    def tile_geom(area):
        aw, ah = area.get_allocated_width(), area.get_allocated_height()
        if aw <= 1 or ah <= 1:
            # 窗口还没重新分配（首次切换的同一帧 / 无 WM 的批处理环境）：
            # 先按请求尺寸算几何，点下去不会把 1px 当画布宽。
            aw = ah = max(1, area.get_size_request()[0])
        s = float(max(1, min(aw, ah)))
        return (aw - s) / 2.0, (ah - s) / 2.0, max(1.0, s - 2 * GPAD)

    def tile_hit(ti, mx, my):
        t = tile_areas[ti]
        pts = state[t['part']]
        x0, y0, side = tile_geom(t['area'])
        best, bd = None, HIT * HIT
        for i, (x, y) in enumerate(pts):
            dx = x0 + GPAD + x * side - mx
            dy = y0 + GPAD + (1.0 - y) * side - my
            d = dx * dx + dy * dy
            if d <= bd:
                best, bd = i, d
        return best

    def tile_to_data(ti, mx, my):
        x0, y0, side = tile_geom(tile_areas[ti]['area'])
        return (min(max((mx - x0 - GPAD) / side, 0.0), 1.0),
                min(max(1.0 - (my - y0 - GPAD) / side, 0.0), 1.0))

    def draw_tile(ti):
        t = tile_areas[ti]

        def on_draw(_area, cr):
            pts = state[t['part']]
            lut, _id = CM.build(pts)
            x0, y0, side = tile_geom(t['area'])
            cr.translate(x0 + GPAD, y0 + GPAD)
            draw_graph(cr, side, pts, lut, t['ring'],
                       accent=_line_of(space, t['part']),
                       ramp=_ramp_of(space, t['part']),
                       hist=ctx['hists'].get(t['part']),
                       grid_n=ctx.get('grid_n', GRID_DEFAULT))
            return False
        return on_draw

    def make_tile_press(ti):
        def on_tile_press(area, ev):
            pts = state[tile_areas[ti]['part']]
            idx = tile_hit(ti, ev.x, ev.y)
            if ev.button == 3:
                if idx is not None and 0 < idx < len(pts) - 1:
                    pts.pop(idx)
                    mark_custom()
                    redraw_graph(); schedule()
                return True
            if ev.button != 1:
                return False
            if idx is None:
                x, y = tile_to_data(ti, ev.x, ev.y)
                pts.append((x, y))
                pts.sort(key=lambda p: p[0])
                idx = min(range(len(pts)), key=lambda i: abs(pts[i][0] - x))
                mark_custom()
            ctx['chan'] = ti
            ctx['drag'] = idx
            ctx['drag_tile'] = ti
            if ctx.get('pick_info') is not None:
                pick_reset_info()
            area.grab_focus()
            redraw_graph()
            return True
        return on_tile_press

    def on_tile_motion(area, ev, ti):
        if ctx.get('drag') is None or ctx.get('drag_tile') != ti:
            return False
        pts = state[tile_areas[ti]['part']]
        i = ctx['drag']
        mark_custom()
        x, y = tile_to_data(ti, ev.x, ev.y)
        # 端点锁在 0 / 1 上，只许上下动；中间点夹在左右邻居之间，防止折回
        if i <= 0:
            x = 0.0
        elif i >= len(pts) - 1:
            x = 1.0
        else:
            lo = pts[i - 1][0] + 1e-3
            hi = pts[i + 1][0] - 1e-3
            x = min(max(x, lo), hi)
        pts[i] = (x, y)
        redraw_graph()
        schedule()
        return True

    def on_tile_release(_area, _ev, ti):
        if ctx.get('drag_tile') == ti:
            ctx['drag'] = None
            ctx['drag_tile'] = None
        return True

    for _ti, _t in enumerate(tile_areas):
        _t['area'].connect('draw', draw_tile(_ti))
        _t['area'].connect('button-press-event', make_tile_press(_ti))
        _t['area'].connect('motion-notify-event',
                           lambda a, ev, i=_ti: on_tile_motion(a, ev, i))
        _t['area'].connect('button-release-event',
                           lambda a, ev, i=_ti: on_tile_release(a, ev, i))

    ctx['refresh'] = refresh_preview
    ctx['text_fn'] = ctx['text']

    def fit_canvas(area=None):
        """按可用区把画布放到能放的最大，色相条跟着变宽。返回新的边长。"""
        new = np_canvas_side(dlg, garea, ctx['gside'], area)
        if new != ctx['gside']:
            ctx['gside'] = new
            if pull.get('strip') is not None:
                pull['strip'].set_size_request(np_strip_w(new), PULL_STRIP_H)
            if ctx.get('pick_area') is not None:
                pick_area.set_size_request(new, new)
        return new

    def apply_fit():
        np_resize_to_fit(dlg, garea)
        return False

    def force_fit():
        """首次显示：直接收到首选尺寸。

        np_resize_to_fit 故意「只放大不缩小」（用户把框拉大过，换屏重算时
        不该缩回去）。可第一次 map 时分配值可能是初始 request 定出来的
        649，比真实需要的 523 高——不强制收一次，画布就永远多出 126px 空白。
        """
        nat = dlg.get_preferred_size()[1]
        dlg.resize(nat.width, nat.height)
        return False

    def set_tile_mode(on):
        """平铺所有通道 / 回到单通道画布（默认保持原状）。"""
        on = bool(on)
        ctx['tile_mode'] = on
        if on:
            garea.hide()
            combo.set_sensitive(False)
            tile_box.set_visible(True)
            reset.set_tooltip_text(
                _("Reset every channel to a straight line"))
        else:
            tile_box.hide()
            garea.show()
            combo.set_sensitive(True)
            combo.set_active(ctx['chan'])
            reset.set_tooltip_text(
                _("Reset this channel to a straight line"))
        redraw_graph()
        GLib.idle_add(force_fit)

    ctx['set_tile'] = set_tile_mode
    chk_tile.connect('toggled', lambda b: set_tile_mode(b.get_active()))

    def on_screen_change(_win, _ev):
        """拖到另一块屏：按新屏的可用区重算画布，窗口跟着长。

        FollowMonitor 给的是预览长边，不是画布边长，所以这里自己盯
        configure-event，只在「换了显示器」时算一次（屏内拖动不理）。
        换到更小的屏时画布的 request 会变小，得靠 force_fit 把窗口收回去
        ——np_resize_to_fit 只放大不缩小。
        """
        wa = PG.monitor_workarea(dlg)
        if wa is None or wa == ctx.get('wa'):
            return False
        ctx['wa'] = wa
        fit_canvas(wa)
        GLib.idle_add(force_fit)
        return False

    ctx['wa'] = PG.monitor_workarea(dlg)

    def on_first_map(_win):
        # 第一次显示出来：这时首选尺寸才是真的，量一次、放一次
        if ctx.get('fitted'):
            return False
        ctx['fitted'] = True
        fit_canvas()
        GLib.idle_add(force_fit)
        return False

    dlg.connect('map', on_first_map)
    dlg.connect('configure-event', on_screen_change)
    refresh_preview()          # 首帧：让预览立刻有东西
    return dlg, ctx


def show_dialog(procedure, config, image, drawable, space):
    dlg, ctx = build_dialog(procedure, config, image, drawable, space)
    # GTK3 里控件默认不显示，`dlg.run()` 只 show 对话框自己，不会递归 show 子控件
    # —— 少了这一句，弹出来就只有一个标题栏加「取消/应用」，正文整块是空的。
    dlg.show_all()
    try:
        gi.require_version('GimpUi', '3.0')
        from gi.repository import GimpUi
        GimpUi.init(procedure.get_name())
        ST.window_transient(dlg, procedure.get_name())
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
        return [name for name, _s in PROCS]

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
        procedure.add_menu_path("<Image>/SuperMrWang/" + CURVE_MENU[space])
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
                    procedure, config, image, drawable, space)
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
