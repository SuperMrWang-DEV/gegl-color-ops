#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""===========================================================================
 SuperMrWang · Color Scope（Lab 空间点云示波器）—— GIMP 3 Python 插件
 ---------------------------------------------------------------------------
 purpose   把一张图的所有像素搬到 CIELAB 里，画成一团会转的三维点云。横竖
           两件事一眼就能看出来：

             · 这张图到底占了色域的哪一块（是不是全挤在中间那条灰轴上）
             · 是哪几个颜色撑起了画面（聚类 + 占比，直接给百分比）

           点云按深度排序后半透明叠加，密集处自然变亮 —— 参考图里那种
           「云」的质感就是这么来的，不是加滤镜。

 三种用法
           1. 菜单打开，拖着转着看，看完点「取消」什么都不改
           2. 点「插入为图层」，把当前视角的这张图作为新图层盖上去（做视频
              素材、做对比图都方便）
           3. 非交互调用，给 count / view，直接出图：
              (python-eval 或脚本) pdb.lb-plugin-color-scope(image, drawable,
                                   6, "-0.62,0.30")

 为什么色域边界是个歪盒子
           sRGB 立方体的 8 个顶点转到 Lab 之后不再是立方体：明度走立方根，
           色度轴缩放也不一样，于是变成上宽下窄的斜盒子。照着画出来才对，
           画成一个正方体反而假。

 交互
           左键拖 = 旋转 · 滚轮 = 缩放 · 双击 = 复位视角
           拖动时按 1/3 抽稀画点保帧率，松手后补一帧全量。
 ============================================================================"""

import math
import os
import sys as _sys
import time

import gi

gi.require_version('Gimp', '3.0')
gi.require_version('Gegl', '0.4')
from gi.repository import Gimp, GObject, GLib, Gegl   # noqa: E402

_HERE = os.path.dirname(os.path.abspath(__file__))
for _cand in (os.path.join(_HERE, '..', '_shared'),
              os.path.join(_HERE, '_shared')):
    _cand = os.path.normpath(_cand)
    if os.path.isdir(_cand) and _cand not in _sys.path:
        _sys.path.insert(0, _cand)

import lb_style as ST                          # noqa: E402

import scope_math as SM                              # noqa: E402
from lb_i18n import _                                # noqa: E402
import mask_io as MI                                 # noqa: E402


PROC = 'lb-plugin-color-scope'

CANVAS = 600            # 画布是方的：正方形在视频里最好摆
PANEL_W = 236
SAMPLE_EDGE = 480       # 取色用的缩略图长边（够 20 万像素，又不至于慢）
DOT = 2.1               # 点的边长（像素）
DOT_ALPHA = 0.22        # 单点不透明度；靠叠加出密度
JITTER = 1.5            # 亚像素抖动幅度，打散规则网格（见 scope_math._jit）

# 现场诊断：draw 回调被调了几次、画布实际分配多大、有没有异常。只在真窗口
# 里才有意义 —— 离屏渲染走的是 _scene，不经过 draw。
DEBUG = {'draws': 0, 'area_w': -1, 'area_h': -1, 'error': ''}

BG = (0.055, 0.066, 0.078)
GAMUT = (0.56, 0.64, 0.73)
AXIS = (0.78, 0.83, 0.89)
INK = (0.92, 0.95, 0.98)

# 视角：a* 朝左、b* 朝右、L* 朝上 —— 和参考图同一个姿式。
# 推导：屏幕横坐标 x1 = a·cos(yaw) + b·sin(yaw)。a* 标签贴在 a 的负端，
# 要让它落在左边，需要 -cos(yaw) < 0 即 cos > 0；b* 贴正端要落在右边，
# 需要 sin > 0。两者交集是 yaw ∈ (0, π/2)，越大纵深越斜。0.75 rad ≈ 43°。
DEFAULT_YAW = 0.75
DEFAULT_PITCH = 0.42

# 三条轴：L* 竖直，a* 绿–品红，b* 蓝–黄。标签贴在正端（a* 贴负端，因为
# a 为负才是绿色那边，参考图也是把 "a*" 放在绿色一侧）。
_AXES = (
    ((0.0, 0.0, -1.10), (0.0, 0.0, 1.10), 'L*', 'max'),
    ((-1.24, 0.0, 0.0), (1.24, 0.0, 0.0), 'a*', 'min'),
    ((0.0, -1.24, 0.0), (0.0, 1.24, 0.0), 'b*', 'max'),
)


# ---- 文字 -------------------------------------------------------------------
# GIMP 3 的 typelib 里**没有 PangoCairo**（只有 Pango 和 cairo 两个孤立的命名
# 空间，中间那座桥没打包）。所以布局文字这条路走不通，只能用 cairo 的 toy API。
# 它不自动做字形 fallback，所以字体族名要挑一个本身带汉字的；找不到时
# fontconfig 会退到默认 sans，Linux/macOS 上一般也能显示。
# 想换字体：设环境变量 LB_SCOPE_FONT。

import cairo as _cairo                                 # noqa: E402

FONT = os.environ.get('LB_SCOPE_FONT', 'Microsoft YaHei')


def _text(cr, x, y, s, size, rgb, anchor='start', bold=False, shadow=True):
    """写一行字，带描边。

    只偏移一点画「假阴影」在彩色点云上是不够的 —— 底色本身就是一团团
    亮点，字会糊进去。改成沿字形路径描一圈黑边再填色，压在什么背景上都
    清楚。
    """
    cr.select_font_face(FONT, _cairo.FONT_SLANT_NORMAL,
                        _cairo.FONT_WEIGHT_BOLD if bold
                        else _cairo.FONT_WEIGHT_NORMAL)
    cr.set_font_size(size)
    ext = cr.text_extents(s)
    dx = 0.0
    if anchor == 'middle':
        dx = -(ext.width / 2.0 + ext.x_bearing)
    elif anchor == 'end':
        dx = -(ext.width + ext.x_bearing)
    cr.move_to(x + dx, y)
    if shadow:
        cr.text_path(s)
        cr.set_source_rgba(0.02, 0.03, 0.04, 0.88)
        # 描边宽度必须跟字号走，而且不能超过字号的 ~12%：11.5 px 的标签配
        # 0.22 倍（2.5 px）黑边，中文笔画会被吃光，只剩一团墨点。
        cr.set_line_width(max(1.0, size * 0.11))
        cr.set_line_join(_cairo.LINE_JOIN_ROUND)
        cr.stroke_preserve()
        cr.set_source_rgba(rgb[0], rgb[1], rgb[2],
                           rgb[3] if len(rgb) > 3 else 1.0)
        cr.fill()
    else:
        cr.set_source_rgba(rgb[0], rgb[1], rgb[2],
                           rgb[3] if len(rgb) > 3 else 1.0)
        cr.show_text(s)
    return ext.width


# ---- 视角 -------------------------------------------------------------------

def _view(w, h, zoom):
    scale = min(w, h) * 0.375 * zoom
    return scale, w * 0.5, h * 0.5


# ---- 交互 -------------------------------------------------------------------
# 拖拽和缩放本来直接写在事件闭包里，结果测不到。提到模块级之后，回归脚本
# 可以直接断言「拖 100 px 转多少度」「俯角不会翻过去」，而事件处理只剩
# 取坐标这一步。

DRAG_SENS = 0.012       # 每像素多少弧度；横向拖满 500 px ≈ 343°
PITCH_LIMIT = 1.45      # ±83°，再大就会钻进色域框里、轴向也反了
ZOOM_MIN, ZOOM_MAX = 0.55, 2.4
ZOOM_STEP = 1.10        # 每格滚轮；退一格是 1/1.10 而不是 0.91，来回滚能回到原位
WHEEL_SIGN = 1.0        # 方向反了改 -1.0（Windows 上 delta_y 为负是向上）


def turn(yaw, pitch, dx, dy):
    """鼠标位移 → 新的 (yaw, pitch)。俯角夹在 ±PITCH_LIMIT 之间。"""
    p = pitch + dy * DRAG_SENS
    if p > PITCH_LIMIT:
        p = PITCH_LIMIT
    elif p < -PITCH_LIMIT:
        p = -PITCH_LIMIT
    return yaw + dx * DRAG_SENS, p


def zoom_by(zoom, up):
    """滚轮一格 → 新缩放比，夹在 [ZOOM_MIN, ZOOM_MAX]。"""
    z = zoom * (ZOOM_STEP if up else (1.0 / ZOOM_STEP))
    if z > ZOOM_MAX:
        z = ZOOM_MAX
    elif z < ZOOM_MIN:
        z = ZOOM_MIN
    return z


# ---- 绘制 -------------------------------------------------------------------

def _bg(cr, w, h):
    """深色底 + 一点中心亮晕。

    纯平涂在 600×600 的窗口里看着像「一块没画东西的黑」，加个很淡的径向
    渐变，画面才像一台示波器、不像坏掉的空面板。
    """
    cr.set_source_rgb(*BG)
    cr.paint()
    pat = _cairo.RadialGradient(w * 0.5, h * 0.46, 8.0,
                                w * 0.5, h * 0.52, w * 0.80)
    pat.add_color_stop_rgba(0.0, 0.13, 0.15, 0.19, 0.60)
    pat.add_color_stop_rgba(1.0, 0.03, 0.035, 0.045, 0.0)
    cr.set_source(pat)
    cr.paint()


def _draw_gamut(cr, ctx, scale, cx, cy):
    # 0.52 太淡，实机和深色背景混成一片、看着像没画。0.72 才读得出「盒子」。
    cr.set_line_width(1.25)
    cr.set_dash([5.0, 4.5])
    cr.set_source_rgba(GAMUT[0], GAMUT[1], GAMUT[2], 0.80)
    for line in ctx["gamut"]:
        pts = SM.project(line, ctx["yaw"], ctx["pitch"], scale, cx, cy)
        cr.move_to(pts[0][0], pts[0][1])
        for q in pts[1:]:
            cr.line_to(q[0], q[1])
        cr.stroke()
    cr.set_dash([])


def _draw_ticks(cr, a0, a1, count, length=4.5, alpha=0.42):
    """在一条轴（屏幕空间的两端）上打等距短刻度。

    没有刻度的三根细线在深底上只像划痕，读不出「这是坐标系」。刻度画在屏幕
    空间、垂直于该轴即可 —— 不必真的投影到 3D 法平面，示意性已经够。
    """
    dx, dy = a1[0] - a0[0], a1[1] - a0[1]
    span = math.hypot(dx, dy)
    if span < 1e-6:
        return
    nx, ny = -dy / span, dx / span
    cr.set_line_width(1.0)
    cr.set_source_rgba(AXIS[0], AXIS[1], AXIS[2], alpha)
    for i in range(count + 1):
        t = i / float(count)
        x = a0[0] + dx * t
        y = a0[1] + dy * t
        cr.move_to(x - nx * length, y - ny * length)
        cr.line_to(x + nx * length, y + ny * length)
        cr.stroke()


def _draw_axes(cr, ctx, scale, cx, cy):
    # 原值 0.26 —— 在货真价实的窗口里几乎看不见，用户第一反应是「没有坐标系」。
    # 轴 0.46，刻度 0.34，层级分明又不会压过点云。
    cr.set_line_width(1.3)
    cr.set_source_rgba(AXIS[0], AXIS[1], AXIS[2], 0.52)
    ticks = []
    for p, q, label, side in ctx["axes"]:
        a = SM.project([p, q], ctx["yaw"], ctx["pitch"], scale, cx, cy)
        cr.move_to(a[0][0], a[0][1])
        cr.line_to(a[1][0], a[1][1])
        cr.stroke()
        # L* 跨 100 级，每 0.1（10 级）一格；a*/b* 各 4 格。
        ticks.append((a, 10 if label == 'L*' else 4))
    for a, n in ticks:
        _draw_ticks(cr, a[0], a[1], n)


def _draw_axis_labels(cr, ctx, scale, cx, cy):
    """轴名最后画：先画的会被色块和点云盖住，b* 尤其容易被挤到后面去。"""
    for p, q, label, side in ctx["axes"]:
        a = SM.project([p, q], ctx["yaw"], ctx["pitch"], scale, cx, cy)
        tip = a[1] if side == 'max' else a[0]
        _text(cr, tip[0] + 7, tip[1] - 15, label, 13.0,
              (INK[0], INK[1], INK[2], 0.9), 'start', bold=True)


def _draw_points(cr, ctx, w, h, fast):
    xy = ctx["xy"]
    order = ctx["order"]
    cols = ctx["cols"]
    if not xy:
        return
    step = 3 if fast else 1
    cr.set_line_width(0)
    for i in range(0, len(xy), step):
        sx, sy = xy[i]
        if sx < 0.0 or sy < 0.0 or sx > w or sy > h:
            continue
        r, g, b = cols[order[i]]
        cr.set_source_rgba(r, g, b, DOT_ALPHA)
        cr.rectangle(sx - DOT * 0.5, sy - DOT * 0.5, DOT, DOT)
        cr.fill()


def _place_labels(spots, w, h, bw=50, bh=64):
    """给每个色块找位置：优先原地，挤不下就一圈圈往外找。

    以前是「撞了就往下推」，遇到整张图饱和都很低的情况（簇全挤在 L* 轴上）
    会推成一条竖线、末端还出画。放射式之后，挤的时候会散开，再配引线反而
    更像标注。

    实测六个色块里常有俩挤在角落（如「卡其」和「芥末」），八个方向、半径到
    156 px 不够用，退化成原位置直接压住。所以方向加到 16 个、半径放到 280，
    并且找不到空位时**挑重叠最少的那个候选**，而不是一律回原地。

    spots 里的每项是 [x, y]，函数会就地补上 [x, y]，即最终位置。
    """
    dirs = [(0.0, 0.0)] + [(math.cos(math.radians(a)) * 1.0,
                            math.sin(math.radians(a)) * 0.92)
                           for a in range(0, 360, 22)]
    placed = []
    for item in sorted(spots, key=lambda s: s[1]):
        x0, y0 = item[0], item[1]
        best = None
        best_hits = 10 ** 6
        for r in (0, 24, 50, 78, 110, 146, 186, 232, 280):
            for dx, dy in dirs:
                if r == 0 and (dx or dy):
                    continue
                x, y = x0 + dx * r, y0 + dy * r * 0.92
                if not (bw * 0.5 + 4 <= x <= w - bw * 0.5 - 4):
                    continue
                if not (bh * 0.5 + 4 <= y <= h - bh * 0.5 - 4):
                    continue
                hits = sum(1 for p in placed
                           if abs(p[0] - x) < bw and abs(p[1] - y) < bh)
                if hits == 0:
                    best = (x, y)
                    best_hits = 0
                    break
                if hits < best_hits:
                    best_hits = hits
                    best = (x, y)
            if best_hits == 0:
                break
        if best is None:
            best = (x0, y0)
        placed.append(best)
        item.extend(best)
    return spots


def _draw_swatches(cr, ctx, w, h, scale, cx, cy):
    entries = ctx["palette"]
    if not entries:
        return
    spots = []
    for e in entries:
        p = SM.project([SM.norm_lab(*e["lab"])], ctx["yaw"], ctx["pitch"],
                       scale, cx, cy)[0]
        spots.append([p[0], p[1]])
    _place_labels(spots, w, h)

    for e, sp in zip(entries, spots):
        x0, y0, x, y = sp
        if abs(x - x0) > 6.0 or abs(y - y0) > 6.0:
            cr.set_line_width(0.8)
            cr.set_source_rgba(0.85, 0.89, 0.94, 0.30)
            cr.move_to(x0, y0)
            cr.line_to(x, y)
            cr.stroke()

        bw = bh = 28.0
        r, g, b = [c / 255.0 for c in e["srgb"]]
        cr.set_source_rgba(r, g, b, 0.96)
        _round_rect(cr, x - bw / 2, y - bh / 2, bw, bh, 6)
        cr.fill()
        cr.set_source_rgba(1.0, 1.0, 1.0, 0.5)
        cr.set_line_width(1.0)
        _round_rect(cr, x - bw / 2, y - bh / 2, bw, bh, 6)
        cr.stroke()

        if ctx["show_names"]:
            _text(cr, x, y + bh / 2 + 13, e["name"], 11.5,
                  (INK[0], INK[1], INK[2], 0.95), 'middle', bold=True)
            _text(cr, x, y + bh / 2 + 26, "%.1f%%" % (e["share"] * 100.0), 10.5,
                  (INK[0], INK[1], INK[2], 0.72), 'middle')


def _round_rect(cr, x, y, w, h, r):
    r = min(r, w * 0.5, h * 0.5)
    cr.new_sub_path()
    cr.arc(x + w - r, y + r, r, -math.pi * 0.5, 0)
    cr.arc(x + w - r, y + h - r, r, 0, math.pi * 0.5)
    cr.arc(x + r, y + h - r, r, math.pi * 0.5, math.pi)
    cr.arc(x + r, y + r, r, math.pi, math.pi * 1.5)
    cr.close_path()


def _scene(cr, w, h, ctx, fast=False):
    _bg(cr, w, h)
    scale, cx, cy = _view(w, h, ctx["zoom"])
    if ctx["show_gamut"]:
        _draw_gamut(cr, ctx, scale, cx, cy)
    # 轴要压在点云之上：照片一密，先画的轴会被糊没，于是又变成「一个空框」。
    # 顺序 = 色域（包围点云，在底下）→ 点云 → 轴 → 色块 → 轴名。
    _draw_points(cr, ctx, w, h, fast)
    _draw_axes(cr, ctx, scale, cx, cy)
    if ctx["palette"]:
        _draw_swatches(cr, ctx, w, h, scale, cx, cy)
    _draw_axis_labels(cr, ctx, scale, cx, cy)


# ---- 主计算 -----------------------------------------------------------------

def analyse(rgba, w, h, k):
    """RGBA → (点云, 颜色, 归一化点数)。不涉及绘制，测试可以直接调。"""
    pts, cols = SM.sample_lab(rgba, w, h, target=SM.DEFAULT_POINTS)
    return pts, cols, len(pts)


def _lift(cols, floor=0.30, cap=2.6):
    """把过暗的点提亮到看得见，保持色相。

    照片里的暗部本来是纯黑，压在深色画布上就是「什么都没画」。参考图里
    左下那团深青绿也是这么处理过的：提亮一点点，看得出是青绿，又不会假。
    等比缩放三通道（不改色相），倍率封顶 cap —— 否则一张整体偏暗的图会被
    拉成一片灰。
    """
    out = []
    for c in cols:
        m = c[0] if c[0] > c[1] else c[1]
        if c[2] > m:
            m = c[2]
        if m >= floor:
            out.append(tuple(c))
            continue
        k = min(cap, floor / m) if m > 1e-4 else cap
        out.append((min(1.0, c[0] * k), min(1.0, c[1] * k),
                    min(1.0, c[2] * k)))
    return out


def reproject(ctx, size=CANVAS):
    """按 ctx 当前的 yaw/pitch/zoom 重新投影。

    必须在 make_context 和拖动后的 render 里走同一个函数：抖动 JITTER 少
    传一次，点云就立刻从散点退回规则条纹（采样网格的摩尔纹）。这个 bug
    只在「拖完松手」时才看得见 —— 因为拖动中是 fast 模式，画得稀。
    """
    s, cx, cy = _view(size, size, ctx["zoom"])
    ctx["xy"], ctx["order"] = SM.project_screen(
        ctx["packed"], ctx["yaw"], ctx["pitch"], s, cx, cy, JITTER)
    return ctx


def make_context(pts, cols, k=6, yaw=DEFAULT_YAW, pitch=DEFAULT_PITCH,
                 zoom=1.0, size=CANVAS):
    """点云 + 颜色 → 一个画得出来的 ctx。

    对话框、非交互调用、离线预览三处共用，免得视角/投影的算法在三份代码
    里各写一遍，然后慢慢长歪。
    """
    # 视图对准色域包围盒的中心，而不是 Lab 原点：sRGB 的体积在 Lab 里
    # 并不以 (50,0,0) 为中心，对着原点看，点云会整体偏到右上角。
    c0 = SM.gamut_center()
    nrm = SM.pack_norm(pts)
    # 视图中心 = 色域中心与点云包围盒中心的中点。只用色域中心的话，整体
    # 偏青或偏黄的图会缩在角落；只用点云中心的话，色域框又会流出画外。
    cc = SM.cloud_center(nrm)
    mid = tuple((c0[i] + cc[i]) * 0.5 for i in range(3))
    ctx = {
        "pts": pts,
        "packed": SM.shift(nrm, mid),
        "cols": _lift(cols),
        "gamut": [SM.shift(line, mid) for line in SM.gamut_edges(8)],
        "axes": [(SM.shift([p], mid)[0], SM.shift([q], mid)[0], lab, side)
                 for p, q, lab, side in _AXES],
        "yaw": yaw,
        "pitch": pitch,
        "zoom": zoom,
        "k": int(k),
        "size": size,
        "show_gamut": True,
        "show_names": True,
        "palette": SM.palette(pts, int(k)),
        "pal_dirty": False,
        "xy": [],
        "order": [],
        "id": 0,
    }
    return reproject(ctx, size)


# ---- 对话框 -----------------------------------------------------------------

def fit_canvas(geo_w, geo_h):
    """按屏幕可用区域给出画布边长。

    写死 600 在 1366×768 的笔记本上会顶到任务栏：窗口比屏幕还高，Win32 会
    把标题栏推到屏幕外、画布下半截被裁掉 —— 用户看到的就是「一个空对话框」。
    留 210 px 给标题栏、提示语和按钮，留给画布的最少 380。
    """
    room = min(geo_w - PANEL_W - 96, geo_h - 210)
    return int(max(380, min(CANVAS, room)))


def _screen_size():
    try:
        from gi.repository import Gdk
        disp = Gdk.Display.get_default()
        if disp is None:
            return 1920, 1080
        mon = disp.get_primary_monitor() or disp.get_monitor(0)
        if mon is None:
            return 1920, 1080
        g = mon.get_geometry()
        if g.width > 0 and g.height > 0:
            return g.width, g.height
    except Exception:
        pass
    return 1920, 1080


def build_dialog(config, image, drawable, w, h):
    gi.require_version('Gtk', '3.0')
    from gi.repository import Gtk, Gdk

    t0 = time.time()
    pw, ph, rgba = MI.read_drawable_rgba(drawable, SAMPLE_EDGE)
    pts, cols, n = analyse(rgba, pw, ph, 6)
    sample_s = time.time() - t0

    canvas = fit_canvas(*_screen_size())
    ctx = make_context(pts, cols, k=int(config.get_property("count") or 6),
                       size=canvas)

    dlg = Gtk.Dialog.new()
    dlg.set_title(_("Color Scope (Lab point cloud)"))
    dlg.add_button(_("_Cancel"), Gtk.ResponseType.CANCEL)
    dlg.add_button(_("Insert as Layer"), Gtk.ResponseType.OK)
    dlg.set_default_response(Gtk.ResponseType.OK)
    dlg.set_resizable(False)

    outer = Gtk.Box.new(Gtk.Orientation.HORIZONTAL, 12)
    wrap = Gtk.Box.new(Gtk.Orientation.VERTICAL, 10)
    wrap.add(ST.header("SCOPE", _("Color Scope (Lab point cloud)"),
                       _("read the colour distribution of the layer")))
    wrap.add(outer)
    dlg.get_content_area().add(wrap)
    ST.skin_panel(dlg, wrap)

    left = Gtk.Box.new(Gtk.Orientation.VERTICAL, 6)
    frame = Gtk.Frame.new()
    area = Gtk.DrawingArea.new()
    area.set_size_request(canvas, canvas)
    area.set_can_focus(True)
    area.add_events(Gdk.EventMask.BUTTON_PRESS_MASK |
                    Gdk.EventMask.BUTTON_RELEASE_MASK |
                    Gdk.EventMask.POINTER_MOTION_MASK |
                    Gdk.EventMask.SCROLL_MASK)
    frame.add(area)
    left.add(frame)
    hint = Gtk.Label.new(_("Drag to rotate · scroll to zoom · double-click "
                           "to reset. The dashed box is the edge of the sRGB "
                           "gamut; the swatches sit where each colour cluster "
                           "actually is."))
    hint.set_xalign(0.0)
    hint.set_line_wrap(True)
    hint.set_max_width_chars(56)
    left.add(hint)
    outer.add(left)

    right = Gtk.Box.new(Gtk.Orientation.VERTICAL, 6)
    right.set_size_request(PANEL_W, -1)
    outer.add(right)

    title = Gtk.Label.new("")
    title.set_xalign(0.0)
    title.set_markup("<b>%s</b>" % GLib.markup_escape_text(_("Clusters")))
    right.add(title)

    krow = Gtk.Box.new(Gtk.Orientation.HORIZONTAL, 8)
    klabel = Gtk.Label.new(_("Count"))
    klabel.set_xalign(0.0)
    krow.pack_start(klabel, False, False, 0)
    spin = Gtk.SpinButton.new_with_range(3, 10, 1)
    spin.set_value(ctx["k"])
    krow.pack_end(spin, False, False, 0)
    right.add(krow)

    chk_gamut = Gtk.CheckButton.new_with_label(_("Show the sRGB gamut"))
    chk_gamut.set_active(True)
    right.add(chk_gamut)

    chk_names = Gtk.CheckButton.new_with_label(_("Label the swatches"))
    chk_names.set_active(True)
    right.add(chk_names)

    reset = Gtk.Button.new_with_label(_("Reset the view"))
    right.add(reset)

    sep = Gtk.Separator.new(Gtk.Orientation.HORIZONTAL)
    right.add(sep)

    note = Gtk.Label.new("")
    note.set_xalign(0.0)
    note.set_line_wrap(True)
    note.set_max_width_chars(30)
    note.set_text(_("%d points from %s\nsampled in %.2f s") % (
        n, "%d×%d" % (pw, ph), sample_s))
    right.add(note)

    # -- 计算 --------------------------------------------------------------
    def render():
        ctx["id"] = 0
        reproject(ctx, ctx.get('size') or CANVAS)
        if ctx["pal_dirty"]:
            t = time.time()
            ctx["palette"] = SM.palette(ctx["pts"], ctx["k"])
            ctx["pal_dirty"] = False
            ctx["pal_ms"] = (time.time() - t) * 1000.0
        area.queue_draw()
        return False

    def schedule(delay=0):
        if ctx["id"]:
            GLib.source_remove(ctx["id"])
        ctx["id"] = GLib.timeout_add(delay, render)

    # -- 画 ----------------------------------------------------------------
    def draw(area, cr):
        # 现场排查用：draw 到底有没有被调到、画布分配了多大。值挂在模块级
        # DEBUG 上，不参与绘制逻辑。
        DEBUG['draws'] += 1
        w = area.get_allocated_width()
        h = area.get_allocated_height()
        DEBUG['area_w'] = w
        DEBUG['area_h'] = h
        # 按「实际分配到的」尺寸画，而不是写死 CANVAS：高 DPI 或窗口被压时
        # 两者会不一样，写死会让点云和轴错位。投影必须跟着同一个 size 重算，
        # 否则 _scene 里的 _view 和 ctx 里的坐标用的是两个比例。
        size = min(w, h) if w > 0 and h > 0 else CANVAS
        if size != ctx.get('size'):
            ctx['size'] = size
            reproject(ctx, size)
        if w != h:
            cr.save()
            cr.translate((w - size) * 0.5, (h - size) * 0.5)
        try:
            _scene(cr, size, size, ctx, ctx.get("fast", False))
        except Exception as exc:          # 别让异常把整帧吞掉、只剩空白
            DEBUG['error'] = '%s: %s' % (type(exc).__name__, exc)
            print('[color-scope] draw failed: %s' % DEBUG['error'],
                  file=_sys.stderr, flush=True)
        if w != h:
            cr.restore()
        return False

    def on_press(_area, ev):
        if ev.button != 1:                  # 右键/中键不启动拖拽旋转
            return False
        if ev.type == Gdk.EventType._2BUTTON_PRESS:
            ctx["yaw"], ctx["pitch"], ctx["zoom"] = (
                DEFAULT_YAW, DEFAULT_PITCH, 1.0)
            ctx["fast"] = False
            schedule(0)
            return True
        ctx["drag"] = (ev.x, ev.y)
        ctx["fast"] = True
        return True

    def on_release(_area, ev):
        ctx["drag"] = None
        if ctx.get("fast"):
            ctx["fast"] = False
            schedule(120)
        return True

    def on_motion(_area, ev):
        d = ctx.get("drag")
        if not d:
            return False
        ctx["drag"] = (ev.x, ev.y)
        ctx["yaw"], ctx["pitch"] = turn(ctx["yaw"], ctx["pitch"],
                                        ev.x - d[0], ev.y - d[1])
        schedule(0)
        return True

    def on_scroll(_area, ev):
        up = ev.direction == Gdk.ScrollDirection.UP
        if ev.direction == Gdk.ScrollDirection.SMOOTH:
            up = ev.delta_y * WHEEL_SIGN < 0
        ctx["zoom"] = zoom_by(ctx["zoom"], up)
        schedule(0)
        return True

    def on_k(_s):
        ctx["k"] = int(spin.get_value())
        ctx["pal_dirty"] = True
        schedule(0)

    def on_flag(_b):
        ctx["show_gamut"] = chk_gamut.get_active()
        ctx["show_names"] = chk_names.get_active()
        schedule(0)

    def on_reset(_b):
        ctx["yaw"], ctx["pitch"], ctx["zoom"] = (
            DEFAULT_YAW, DEFAULT_PITCH, 1.0)
        schedule(0)

    area.connect("draw", draw)
    area.connect("button-press-event", on_press)
    area.connect("button-release-event", on_release)
    area.connect("motion-notify-event", on_motion)
    area.connect("scroll-event", on_scroll)
    spin.connect("value-changed", on_k)
    chk_gamut.connect("toggled", on_flag)
    chk_names.connect("toggled", on_flag)
    reset.connect("clicked", on_reset)

    render()
    # 必须自己 show_all：GTK3 的控件默认不可见，`Gtk.Dialog.run()` 只 show 窗口
    # 本身（外加它自带的操作按钮），不会递归显示后加进来的内容区。少了这一句，
    # 用户看到的就是一个只有「取消 / Insert as Layer」两条按钮的空壳对话框 ——
    # 画布、簇面板、提示语全都不占位，窗口自然缩成按钮那么大。
    dlg.show_all()
    return dlg, ctx


def show_dialog(config, image, drawable, w, h):
    """True = 用户点了「插入为图层」。"""
    try:
        dlg, ctx = build_dialog(config, image, drawable, w, h)
        from gi.repository import Gtk
    except Exception as exc:
        Gimp.message(_("The dialog needs GTK (%s). Run it without a dialog "
                       "by passing count and view.") % exc)
        return False, None

    ST.attach_dialog(dlg, PROC)      # 挂到 GIMP 主窗口，别藏在它后面
    resp = dlg.run()
    if ctx["id"]:
        GLib.source_remove(ctx["id"])
    ok = resp == Gtk.ResponseType.OK
    if ok:
        config.set_property("count", int(ctx["k"]))
        config.set_property("view", "%.4f,%.4f,%.4f" % (
            ctx["yaw"], ctx["pitch"], ctx["zoom"]))
    dlg.destroy()
    return ok, (ctx if ok else None)


# ---- 输出图层 ---------------------------------------------------------------

def render_surface(ctx, size=CANVAS):
    """把当前视角画到离屏 surface，返回 RGBA 字节（alpha 已丢弃，恒为 255）。

    必须按目标 size 重新投影：对话框里画布可能是 480（小屏自适应），导出图层
    固定 600，直接拿 480 的屏幕坐标画 600 的图会整体偏移。
    """
    ctx = dict(ctx)
    ctx['size'] = size
    reproject(ctx, size)
    surf = _cairo.ImageSurface(_cairo.FORMAT_ARGB32, size, size)
    cr = _cairo.Context(surf)
    _scene(cr, size, size, ctx)
    surf.flush()
    src = surf.get_data()
    out = bytearray(size * size * 4)
    out[0::4] = src[2::4]
    out[1::4] = src[1::4]
    out[2::4] = src[0::4]
    out[3::4] = b"\xff" * (size * size)
    return bytes(out)


def insert_layer(image, ctx, name=None):
    size = CANVAS
    raw = render_surface(ctx, size)
    layer = Gimp.Layer.new(image, name or _("Color Scope"), size, size,
                           Gimp.ImageType.RGBA_IMAGE, 100.0,
                           Gimp.LayerMode.NORMAL)
    image.insert_layer(layer, None, 0)
    layer.get_buffer().set(Gegl.Rectangle.new(0, 0, size, size),
                           "R'G'B'A u8", raw)
    return layer


# ---- 过程注册 --------------------------------------------------------------

def _add_arguments(procedure):
    procedure.add_int_argument(
        "count", _("Clusters"), _("How many colour clusters to pull out"),
        3, 10, 6, GObject.ParamFlags.READWRITE)
    procedure.add_string_argument(
        "view", _("View"),
        _("Camera as \"yaw,pitch,zoom\" in radians (zoom optional). Empty = "
          "the default three-quarter view. Only used when there is no "
          "dialog, so a script can reproduce a particular angle."),
        "", GObject.ParamFlags.READWRITE)


def _parse_view(text):
    parts = [p for p in (text or "").replace(' ', '').split(',') if p]
    try:
        yaw = float(parts[0]) if len(parts) > 0 else DEFAULT_YAW
        pitch = float(parts[1]) if len(parts) > 1 else DEFAULT_PITCH
        zoom = float(parts[2]) if len(parts) > 2 else 1.0
        return yaw, max(-1.45, min(1.45, pitch)), max(0.55, min(2.4, zoom))
    except (ValueError, IndexError):
        return DEFAULT_YAW, DEFAULT_PITCH, 1.0


class ColorScopePlugin(Gimp.PlugIn):

    def do_set_i18n(self, procname):
        return True, 'gegl-color-ops', None

    def do_query_procedures(self):
        return [PROC]

    def do_create_procedure(self, name):
        procedure = Gimp.ImageProcedure.new(
            self, name, Gimp.PDBProcType.PLUGIN, self.run, None)
        procedure.set_image_types("RGB*")
        procedure.set_sensitivity_mask(Gimp.ProcedureSensitivityMask.DRAWABLE)
        procedure.set_menu_label(_("Color Scope (Lab Point Cloud)"))
        procedure.set_documentation(
            _("See every pixel of the picture as a point in CIELAB, plus the "
              "handful of colours that actually carry it"),
            _("Each pixel becomes a point at (a*, b*, L*) and the sRGB gamut "
              "is drawn as the dashed box around them — which is why that box "
              "looks skewed: a cube in RGB is not a cube in Lab. Points are "
              "drawn far-to-near with low alpha, so density shows up as "
              "brightness. k-means then groups the cloud and each group is "
              "labelled with its nearest common colour name and its share of "
              "the pixels."),
            name)
        procedure.set_attribution("SuperMrWang", "SuperMrWang", "2026")
        _add_arguments(procedure)
        procedure.add_menu_path("<Image>/SuperMrWang/Observe")
        return procedure

    def run(self, procedure, run_mode, image, drawables, config, data):
        if image is None or not drawables:
            return procedure.new_return_values(
                Gimp.PDBStatusType.CALLING_ERROR,
                GLib.Error(_("No image or no layer selected")))
        drawable = drawables[0]
        try:
            w, h = drawable.get_width(), drawable.get_height()
            ctx = None
            if run_mode == Gimp.RunMode.INTERACTIVE:
                ok, ctx = show_dialog(config, image, drawable, w, h)
                if not ok or ctx is None:
                    return procedure.new_return_values(
                        Gimp.PDBStatusType.CANCEL, None)
            if ctx is None:
                pw, ph, rgba = MI.read_drawable_rgba(drawable, SAMPLE_EDGE)
                k = int(config.get_property("count") or 6)
                pts, cols, _n = analyse(rgba, pw, ph, k)
                yaw, pitch, zoom = _parse_view(config.get_property("view"))
                ctx = make_context(pts, cols, k=k, yaw=yaw, pitch=pitch,
                                   zoom=zoom)

            layer = insert_layer(image, ctx)
            Gimp.displays_flush()
            Gimp.message(_("Color Scope: %d clusters on “%s”.") % (
                len(ctx["palette"]), layer.get_name()))
            return procedure.new_return_values(
                Gimp.PDBStatusType.SUCCESS, GLib.Error())
        except Exception as exc:
            Gimp.message("color-scope: %s" % exc)
            return procedure.new_return_values(
                Gimp.PDBStatusType.EXECUTION_ERROR, GLib.Error(str(exc)))


if __name__ == '__main__':
    Gimp.main(ColorScopePlugin.__gtype__, _sys.argv)
