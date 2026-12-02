#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""把环形色板真的显示出来，点几下、拖一圈，截张图，然后自己退出。

为什么不能只靠 check_ring_palette_gimp.py：那份验的是「配色数学 → 图层
像素」，不经过 GTK。用户要的是一个**能点、能拖**的环，所以这里必须开真窗口：

    LB_RING_ROOT=... gimp-console-3.2.exe -i \
        --batch-interpreter=python-fu-eval \
        -b "exec(open(r'.../tools/show_ring_gui.py').read())"

探针只做三件事：等窗口画出来 → 往环和方块上发真事件 → 把前景色 / 旋转角
读回来比对。事件走 Gtk 信号，命中测试、颜色换算、上下文写入都会真跑一遍。
"""

import math
import os
import sys

ROOT = os.environ.get('LB_RING_ROOT') or os.getcwd()
if not os.path.isdir(os.path.join(ROOT, 'plugin')):
    raise SystemExit('LB_RING_ROOT 指向仓库根目录')


def main():
    import importlib.util

    import gi
    gi.require_version('Gimp', '3.0')
    gi.require_version('Gegl', '0.4')
    gi.require_version('Gtk', '3.0')
    gi.require_version('Gdk', '3.0')
    from gi.repository import Gimp, Gegl, Gtk, Gdk, GLib

    path = os.path.join(ROOT, 'plugin', 'ring-palette', 'ring-palette.py')
    spec = importlib.util.spec_from_file_location('lb_ring_palette', path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)

    img = Gimp.Image.new(320, 240, Gimp.ImageBaseType.RGB)
    layer = Gimp.Layer.new(img, 'bg', 320, 240, Gimp.ImageType.RGBA_IMAGE,
                           100.0, Gimp.LayerMode.NORMAL)
    img.insert_layer(layer, None, 0)
    Gimp.context_set_foreground(Gegl.Color.new('#3E6B8A'))

    mode = os.environ.get('LB_RING_MODE') or 'macaron'
    count = int(os.environ.get('LB_RING_COUNT') or 12)
    rot0 = float(os.environ.get('LB_RING_ROT') or 0.0)
    base = mod.PM.parse_hex(os.environ.get('LB_RING_BASE') or '#3E6B8A')

    win = mod.open_panel(img, layer, base_rgb=base, mode=mode, count=count)
    state = mod._PANEL.get('state') or {}
    if rot0:
        state['rot'] = rot0
        state['family'] = mod.RM.build(state['base'], state['mode'],
                                       state['count'], rot=rot0)
        for a in find_areas(win):
            a.queue_draw()

    out = os.environ.get('LB_RING_PNG') or os.path.join(
        ROOT, 'outputs', 'ring-window-%s.png' % mode)

    def find_areas(widget, acc=None):
        acc = [] if acc is None else acc
        if isinstance(widget, Gtk.DrawingArea):
            acc.append(widget)
        if isinstance(widget, Gtk.Container):
            for child in widget.get_children():
                find_areas(child, acc)
        return acc

    def report():
        areas = find_areas(win)
        size = win.get_size()
        print('PROBE window=%dx%d areas=%s visible=%s' % (
            size.width, size.height,
            [('%dx%d' % (a.get_allocation().width,
                         a.get_allocation().height)) for a in areas],
            win.get_visible()), flush=True)
        print('PROBE family=%d sizes=%s' % (
            len(state.get('family') or []),
            [(int(i['rgb'][0]), int(i['rgb'][1]), int(i['rgb'][2]))
             for i in (state.get('family') or [])][:3]), flush=True)
        return False

    def ring_area():
        return find_areas(win)[0]

    def sw_area():
        return find_areas(win)[1]

    def geo():
        return mod.RM.geometry(mod.RING_SIZE, pad=mod.PAD)

    def click_swatch(idx):
        area = sw_area()
        cols, rows, cell = mod.swatch_layout(len(state['family']),
                                             mod.RING_SIZE)
        c, r = idx % cols, idx // cols
        x = c * (cell + mod.SQ_GAP) + cell * 0.5
        y = r * (cell + mod.SQ_GAP) + cell * 0.5
        ev = Gdk.Event.new(Gdk.EventType.BUTTON_PRESS)
        ev.button = 1
        ev.x, ev.y = x, y
        ev.window = area.get_window()
        area.emit('button-press-event', ev)
        print('PROBE click swatch idx=%d at %.0f,%.0f' % (idx, x, y), flush=True)

    def check_swatch():
        want = tuple(state['family'][2]['rgb']) if len(state['family']) > 2 else None
        got = mod.current_foreground_rgb8()
        print('PROBE swatch fg want=%s got=%s %s' % (
            want, got, 'OK' if got == want else 'MISMATCH'), flush=True)
        return False

    def click_ring():
        area = ring_area()
        g = geo()
        x, y = mod.RM.screen_of(120.0, 0.85, g)
        ev = Gdk.Event.new(Gdk.EventType.BUTTON_PRESS)
        ev.button = 1
        ev.x, ev.y = x, y
        ev.window = area.get_window()
        area.emit('button-press-event', ev)
        ev2 = Gdk.Event.new(Gdk.EventType.BUTTON_RELEASE)
        ev2.button = 1
        ev2.x, ev2.y = x, y
        ev2.window = area.get_window()
        area.emit('button-release-event', ev2)
        print('PROBE click ring at %.0f,%.0f' % (x, y), flush=True)

    def check_ring():
        want = mod.RM.base_from_ring(120.0, 0.85, mod.RING_LIGHT)
        got = tuple(state['base'])
        near = all(abs(a - b) <= 1 for a, b in zip(want, got))
        print('PROBE ring base want=%s got=%s %s' % (
            want, got, 'OK' if near else 'MISMATCH'), flush=True)
        return False

    def drag_ring():
        """在环上按住拖 40° —— 整套色系的色相应该一起转过去。"""
        area = ring_area()
        g = geo()
        x0, y0 = mod.RM.screen_of(60.0, 0.70, g)
        ev = Gdk.Event.new(Gdk.EventType.BUTTON_PRESS)
        ev.button = 1
        ev.x, ev.y = x0, y0
        ev.window = area.get_window()
        area.emit('button-press-event', ev)

        before = [item['hue'] for item in state['family']]
        for step in range(1, 9):
            ang = 60.0 + 5.0 * step
            x, y = mod.RM.screen_of(ang, 0.70, g)
            mev = Gdk.Event.new(Gdk.EventType.MOTION_NOTIFY)
            mev.x, mev.y = x, y
            mev.window = area.get_window()
            area.emit('motion-notify-event', mev)
        rev = Gdk.Event.new(Gdk.EventType.BUTTON_RELEASE)
        rev.button = 1
        rev.x, rev.y = x, y
        rev.window = area.get_window()
        area.emit('button-release-event', rev)

        after = [item['hue'] for item in state['family']]
        deltas = [(a - b) % 360.0 for a, b in zip(after, before)]
        print('PROBE drag rot=%.1f delta_med=%.1f deltas=%s' % (
            state['rot'], sorted(deltas)[len(deltas) // 2],
            ['%.1f' % d for d in deltas[:4]]), flush=True)
        print('PROBE drag %s' % (
            'OK' if abs(sorted(deltas)[len(deltas) // 2] - 40.0) < 1.5
            else 'MISMATCH'), flush=True)
        return False

    def snap():
        try:
            gdkwin = win.get_window()
            w, h = gdkwin.get_width(), gdkwin.get_height()
            pb = Gdk.pixbuf_get_from_window(gdkwin, 0, 0, w, h)
            os.makedirs(os.path.dirname(out), exist_ok=True)
            pb.savev(out, 'png', [], [])
            print('PROBE shot %s %dx%d' % (out, w, h), flush=True)
        except Exception as exc:
            print('PROBE shot FAIL %s' % exc, flush=True)
        return False

    # 顺序有讲究：**先截图再折腾**。交互测试会把基色改成环上取到的那一格，
    # 而且拖动会把旋转角改成 40°，截图就成了「被点过的样子」——四张对照图
    # 会全是同一个绿，看不出模式差异。
    GLib.timeout_add(500, report)
    GLib.timeout_add(800, snap)
    GLib.timeout_add(1100, lambda: (click_swatch(2), False)[1])
    GLib.timeout_add(1400, check_swatch)
    GLib.timeout_add(1700, lambda: (click_ring(), False)[1])
    GLib.timeout_add(2000, check_ring)
    GLib.timeout_add(2300, lambda: (drag_ring(), False)[1])
    GLib.timeout_add(3000, Gtk.main_quit)
    Gtk.main()
    print('PROBE closed', flush=True)


main()
