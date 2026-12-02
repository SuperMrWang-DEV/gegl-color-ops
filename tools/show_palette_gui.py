#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""把超级色板真的显示出来，点两下，截张图，然后自己退出。

为什么不能只靠 check_super_palette_gimp.py：那份只验「色板数学 → 图层像素」，
不经过 GTK。用户要的是一个**能点**的面板，所以这里必须开真窗口：

    LB_PALETTE_ROOT=... gimp-console-3.2.exe -i \
        --batch-interpreter=python-fu-eval \
        -b "exec(open(r'.../tools/show_palette_gui.py').read())"

探针只做三件事：等窗口画出来 → 往色块上发一个真的 button-press 事件 →
把前景色读回来比对。事件是走 Gtk 信号的，命中测试、颜色换算、上下文写入
都会被真正执行一遍。
"""

import os
import sys

ROOT = os.environ.get('LB_PALETTE_ROOT') or os.getcwd()
if not os.path.isdir(os.path.join(ROOT, 'plugin')):
    raise SystemExit('LB_PALETTE_ROOT 指向仓库根目录')


def main():
    import importlib.util

    import gi
    gi.require_version('Gimp', '3.0')
    gi.require_version('Gegl', '0.4')
    gi.require_version('Gtk', '3.0')
    gi.require_version('Gdk', '3.0')
    from gi.repository import Gimp, Gegl, Gtk, Gdk, GLib

    path = os.path.join(ROOT, 'plugin', 'super-palette', 'super-palette.py')
    spec = importlib.util.spec_from_file_location('lb_super_palette', path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)

    img = Gimp.Image.new(320, 240, Gimp.ImageBaseType.RGB)
    layer = Gimp.Layer.new(img, 'bg', 320, 240, Gimp.ImageType.RGBA_IMAGE,
                           100.0, Gimp.LayerMode.NORMAL)
    img.insert_layer(layer, None, 0)
    Gimp.context_set_foreground(Gegl.Color.new('#3E6B8A'))

    mode = os.environ.get('LB_PALETTE_MODE') or 'mono'
    count = int(os.environ.get('LB_PALETTE_COUNT') or 16)
    base = mod.PM.parse_hex(os.environ.get('LB_PALETTE_BASE') or '#3E6B8A')

    win = mod.open_panel(img, layer, base_rgb=base, mode=mode, count=count)

    pal = mod.PM.build(base, count, mode)
    out = os.environ.get('LB_PALETTE_PNG') or os.path.join(
        ROOT, 'outputs', 'super-palette-%s.png' % mode)

    def find_area(widget):
        if isinstance(widget, Gtk.DrawingArea):
            return widget
        if isinstance(widget, Gtk.Container):
            for child in widget.get_children():
                hit = find_area(child)
                if hit is not None:
                    return hit
        return None

    def report():
        area = find_area(win)
        alloc = area.get_allocation() if area else None
        size = win.get_size()
        print('PROBE window=%dx%d area=%s visible=%s' % (
            size.width, size.height,
            ('%dx%d' % (alloc.width, alloc.height)) if alloc else 'none',
            win.get_visible()), flush=True)
        return False

    def click(col):
        """往第 col 个色块上发一个真事件。"""
        area = find_area(win)
        x = 14 + col * (52 + 4) + 26
        y = 14 + 26
        ev = Gdk.Event.new(Gdk.EventType.BUTTON_PRESS)
        ev.button = 1
        ev.x, ev.y = x, y
        ev.window = area.get_window()
        area.emit('button-press-event', ev)
        print('PROBE click col=%d at %d,%d' % (col, x, y), flush=True)

    def after_click():
        want = tuple(pal[3 if count > 3 else 0]['rgb'])
        got = mod.current_foreground_rgb8()
        print('PROBE fg want=%s got=%s %s' % (
            want, got, 'OK' if got == want else 'MISMATCH'), flush=True)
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

    GLib.timeout_add(400, report)
    GLib.timeout_add(700, lambda: (click(3), False)[1])
    GLib.timeout_add(1000, after_click)
    GLib.timeout_add(1300, snap)
    GLib.timeout_add(2200, Gtk.main_quit)
    Gtk.main()
    print('PROBE closed', flush=True)


main()
