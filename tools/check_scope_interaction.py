#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Color Scope 的交互回归：拖拽旋转、滚轮缩放、双击复位。

为什么单独一个脚本：GIMP 的 GUI 没法在批处理里点鼠标，但「拖 100 px 转
多少度」「俯角会不会翻过去」这些是纯数学，能断言；剩下真正需要窗口的那
部分（GTK 信号名、Gdk 枚举）在这里一并核对，缺一个插件在真机上就是死的。

用 GIMP 自带的解释器跑（要 gi / cairo）：

    "D:/fastsoftware/GIMP 3/bin/python.exe" tools/check_scope_interaction.py
"""

import importlib.util
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, 'plugin', '_shared'))
sys.path.insert(0, HERE)

PASS = [0]


def ck(cond, msg):
    if not cond:
        raise AssertionError(msg)
    PASS[0] += 1


def near(a, b, tol=1e-9):
    return abs(a - b) <= tol


def load_plugin():
    path = os.path.join(ROOT, 'plugin', 'color-scope', 'color-scope.py')
    spec = importlib.util.spec_from_file_location('lb_color_scope', path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def case(name):
    print('  [%s]' % name)


# ---------------------------------------------------------------- GTK 契约 --

def check_gtk(mod):
    case('gtk')
    import gi
    gi.require_version('Gtk', '3.0')
    gi.require_version('Gdk', '3.0')
    from gi.repository import Gtk, Gdk, GObject

    ck(Gtk.get_major_version() == 3,
       'plugin is written for GTK 3, runtime is %d' % Gtk.get_major_version())

    # 这五个信号少一个，对应的手势就是死的：拖不动、滚不动、画不出来。
    for sig in ('draw', 'button-press-event', 'button-release-event',
                'motion-notify-event', 'scroll-event'):
        ck(GObject.signal_lookup(sig, Gtk.DrawingArea) != 0,
           'Gtk.DrawingArea has no %r signal' % sig)

    # 双击复位靠 _2BUTTON_PRESS 判定；PyGObject 对以数字开头的枚举成员
    # 会加前导下划线，写成 DOUBLE_BUTTON_PRESS 反而 AttributeError。
    ck(hasattr(Gdk.EventType, '_2BUTTON_PRESS'),
       'Gdk.EventType._2BUTTON_PRESS missing')
    ck(hasattr(Gdk.ScrollDirection, 'SMOOTH'),
       'Gdk.ScrollDirection.SMOOTH missing (smooth scrolling path dead)')


# ------------------------------------------------------------------- 旋转 --

def check_turn(mod):
    case('turn')
    yaw, pitch = 0.75, 0.0

    # 横向拖动只动 yaw，纵向只动 pitch。
    y2, p2 = mod.turn(yaw, pitch, 100.0, 0.0)
    ck(near(y2, yaw + 100.0 * mod.DRAG_SENS),
       'dx must map to yaw linearly, got %r' % (y2,))
    ck(near(p2, pitch), 'horizontal drag must not change pitch')

    y3, p3 = mod.turn(yaw, pitch, 0.0, -100.0)
    ck(near(y3, yaw), 'vertical drag must not change yaw')
    ck(near(p3, pitch - 100.0 * mod.DRAG_SENS),
       'dy must map to pitch linearly, got %r' % (p3,))

    # 俯角必须夹住：翻过 ±90° 会转到色域框背后，轴向标签全反。
    _, p = mod.turn(0.0, 0.0, 0.0, +9999.0)
    ck(near(p, mod.PITCH_LIMIT),
       'pitch must clamp at +%r, got %r' % (mod.PITCH_LIMIT, p))
    _, p = mod.turn(0.0, 0.0, 0.0, -9999.0)
    ck(near(p, -mod.PITCH_LIMIT),
       'pitch must clamp at -%r, got %r' % (mod.PITCH_LIMIT, p))

    # 夹住之后往回拖要能立刻脱离边界（不能粘住）。
    _, p = mod.turn(0.0, mod.PITCH_LIMIT, 0.0, -50.0)
    ck(p < mod.PITCH_LIMIT, 'pitch must leave the clamp when dragged back')

    # yaw 不夹：绕一圈是合法的，夹了就转不满。
    y4, _ = mod.turn(0.0, 0.0, 1e6, 0.0)
    ck(y4 > 2 * math.pi, 'yaw must be unbounded so full turns are possible')

    # 拖满 500 px 大约转 344°，手感对得上参考图那种「一划就转过去」。
    y5, _ = mod.turn(1.0, 0.0, 500.0, 0.0)
    deg = math.degrees(y5 - 1.0)
    ck(300.0 < deg < 380.0, 'full-width drag should turn ~340 deg, got %.0f'
       % deg)


def check_zoom(mod):
    case('zoom')
    z = 1.0
    z2 = mod.zoom_by(z, True)
    ck(z2 > z, 'wheel up must zoom in')
    ck(near(z2, mod.ZOOM_STEP), 'one notch = ZOOM_STEP, got %r' % (z2,))

    # 一格进、一格出必须回到原位。用 0.91 乘而不是 1/1.10 就会慢慢跑偏。
    ck(near(mod.zoom_by(z2, False), 1.0, 1e-12),
       'one notch in then out must return to the original zoom')

    ck(near(mod.zoom_by(mod.ZOOM_MAX, True), mod.ZOOM_MAX),
       'zoom must clamp at ZOOM_MAX')
    ck(near(mod.zoom_by(mod.ZOOM_MIN, False), mod.ZOOM_MIN),
       'zoom must clamp at ZOOM_MIN')

    # 连续滚 40 格还在范围内（不会变成 0 或 ∞）。
    z = 1.0
    for _ in range(40):
        z = mod.zoom_by(z, True)
    ck(near(z, mod.ZOOM_MAX), '40 notches up must stop at ZOOM_MAX, got %r'
       % (z,))
    for _ in range(80):
        z = mod.zoom_by(z, False)
    ck(near(z, mod.ZOOM_MIN), '80 notches down must stop at ZOOM_MIN, got %r'
       % (z,))


# ------------------------------------------------------------------- 投影 --

def check_reproject(mod):
    case('reproject')
    sys.path.insert(0, HERE)
    import scope_preview as P
    import cairo

    src = os.path.join(ROOT, 'build', 'demo-ai', '00-main.png')
    if not os.path.exists(src):
        print('    (skip: %s not found)' % src)
        return
    w, h, rgba = P.read_rgba(src)
    pts, cols, _n = mod.analyse(rgba, w, h, 5)
    ctx = mod.make_context(pts, cols, k=5)

    base = [tuple(p) for p in ctx['xy']]
    ck(len(base) == len(pts), 'every point must get a screen position')

    # 旋转 30°：几乎所有点都要移动。若 reproject 忘了传某个参数（比如抖动
    # 或 zoom），画面会画在旧位置，这里就会红。
    ctx['yaw'] += math.radians(30)
    mod.reproject(ctx)
    moved = sum(1 for a, b in zip(base, ctx['xy'])
                if abs(a[0] - b[0]) > 0.5 or abs(a[1] - b[1]) > 0.5)
    ck(moved > len(base) * 0.9,
       'rotating 30 deg must move ~all points, moved %d/%d'
       % (moved, len(base)))

    # 转回原角度应该回到原位（确定性，不随机）。
    ctx['yaw'] -= math.radians(30)
    mod.reproject(ctx)
    back = max(max(abs(a[0] - b[0]), abs(a[1] - b[1]))
               for a, b in zip(base, ctx['xy']))
    ck(back < 1e-3, 'same angle must give the same pixels, max drift %.4f'
       % back)

    # 松手之后（fast=False）和拖动中（fast=True）的坐标必须一致，否则手一
    # 松开点云会整片跳一下。
    ctx['pitch'] += 0.2
    mod.reproject(ctx)
    a_pts = [tuple(p) for p in ctx['xy']]
    for fast in (True, False):
        surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, mod.CANVAS, mod.CANVAS)
        mod._scene(cairo.Context(surf), mod.CANVAS, mod.CANVAS, ctx, fast)
    ck([tuple(p) for p in ctx['xy']] == a_pts,
       '_scene must not mutate the projected positions')

    # 缩放两倍，点云的屏幕包围盒要明显变大（但仍在画布附近）。
    ctx['zoom'] = 2.0
    mod.reproject(ctx)
    xs = [p[0] for p in ctx['xy']]
    span2 = max(xs) - min(xs)
    ctx['zoom'] = 1.0
    mod.reproject(ctx)
    xs = [p[0] for p in ctx['xy']]
    span1 = max(xs) - min(xs)
    ck(span2 > span1 * 1.7,
       'zoom 2x must roughly double the spread, %.0f -> %.0f'
       % (span1, span2))


def check_visibility(mod):
    """轴线/刻度必须真的比背景亮一截。

    用户报「只有一个对话框、看不到坐标系」，根因就是轴的不透明度只有 0.26，
    在深色底上根本读不出来 —— 而所有数学断言都是绿的。所以这里不看断言看
    像素。

    注意别用「全图最亮像素 vs 中位数」：抗锯齿会把线中心画到接近满不透明度，
    0.26 也照样能过（试过）。必须在轴线上定点取，和旁边 28 px 的纯背景比。
    """
    case('visibility')
    import cairo

    W = 320
    pts = [(0.0, 0.0, 0.0)] * 4
    ctx = mod.make_context(pts, [(0.5, 0.5, 0.5)] * 4, k=3, size=W)

    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, W, W)
    cr = cairo.Context(surf)
    mod._bg(cr, W, W)
    scale, cx, cy = mod._view(W, W, 1.0)
    mod._draw_axes(cr, ctx, scale, cx, cy)
    surf.flush()

    raw = bytes(surf.get_data())
    stride = surf.get_stride()

    def lum_at(x, y):
        """取 (x, y) 附近 3×3 的最大亮度 —— 抵消抗锯齿把线画在亚像素上的问题。"""
        best = 0.0
        for dy in (-1, 0, 1):
            for dx in (-1, 0, 1):
                px = int(round(x + dx))
                py = int(round(y + dy))
                if not (0 <= px < W and 0 <= py < W):
                    continue
                i = py * stride + px * 4
                v = (raw[i] + raw[i + 1] + raw[i + 2]) / 3.0 / 255.0
                if v > best:
                    best = v
        return best

    # 沿 L* 轴取 0.72 处（避开原点那个三轴交点），和同一水平位置外移 28 px
    # 的纯背景比较。
    worst = 1.0
    for p, q, label, _side in ctx['axes']:
        if label != 'L*':
            continue
        a = mod.SM.project([p, q], ctx['yaw'], ctx['pitch'], scale, cx, cy)
        x = a[0][0] + (a[1][0] - a[0][0]) * 0.72
        y = a[0][1] + (a[1][1] - a[0][1]) * 0.72
        on_axis = lum_at(x, y)
        bg = lum_at(x + 28, y)
        worst = min(worst, on_axis - bg)
    ck(worst > 0.25,
       'the L* axis is only %.3f brighter than the background next to it - it '
       'reads as an empty panel' % worst)

    # 刻度得真的画出来：轴线上应有多段明暗交替，数一下亮点数。
    bright = 0
    for p, q, label, _s in ctx['axes']:
        if label != 'L*':
            continue
        a = mod.SM.project([p, q], ctx['yaw'], ctx['pitch'], scale, cx, cy)
        for k in range(1, 40):
            t = k / 40.0
            if lum_at(a[0][0] + (a[1][0] - a[0][0]) * t,
                      a[0][1] + (a[1][1] - a[0][1]) * t) - lum_at(
                          a[0][0] + (a[1][0] - a[0][0]) * t + 26,
                          a[0][1] + (a[1][1] - a[0][1]) * t) > 0.25:
                bright += 1
    ck(bright > 30, 'the axis line is missing along most of its length '
                    '(%d/39 samples visible)' % bright)

    ck(mod.AXIS[0] > 0.6, 'axis colour is too dark to show on the background')


def main():
    mod = load_plugin()
    print('Color Scope interaction check')
    check_gtk(mod)
    check_turn(mod)
    check_zoom(mod)
    check_reproject(mod)
    check_visibility(mod)
    print('INTERACTION-CHECK OK %d assertions' % PASS[0])
    return 0


if __name__ == '__main__':
    sys.exit(main())
