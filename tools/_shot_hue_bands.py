# -*- coding: utf-8 -*-
"""临时：色相/饱和度对话框截图（全图 + 红组），验两条带与四个三角。"""
import importlib.util
import locale
import os
import sys
import time

for _loc in ("Chinese_China.936", "zh_CN.UTF-8", "zh_CN"):
    try:
        locale.setlocale(locale.LC_ALL, _loc)
        break
    except locale.Error:
        continue

import gi
gi.require_version('Gimp', '3.0')
gi.require_version('Gtk', '3.0')
from gi.repository import Gimp, Gio, Gtk

ROOT = r"C:\Users\Administrator\WorkBuddy\2026-11-10-21-12-59\SuperMrWang"
OUT = r"C:\Users\Administrator\WorkBuddy\2026-11-10-21-12-59\outputs"
CARD = os.path.join(ROOT, "tools", "_testcard.png")
sys.path.insert(0, os.path.join(ROOT, "plugin", "_shared"))
sys.path.insert(0, os.path.join(ROOT, "plugin", "hue-saturation"))


class Cfg(object):
    def get_property(self, name):
        return None


def pump(rounds=30, delay=0.02):
    for _ in range(rounds):
        while Gtk.events_pending():
            Gtk.main_iteration()
        time.sleep(delay)


def save(dlg, name):
    import cairo
    dlg.show_all()
    pump(30)
    w, h = dlg.get_allocated_width(), dlg.get_allocated_height()
    surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, w, h)
    cr = cairo.Context(surface)
    cr.set_source_rgb(0.965, 0.965, 0.973)
    cr.paint()
    dlg.draw(cr)
    surface.write_to_png(os.path.join(OUT, name))
    print("saved", name, w, h)


def zoom(path, name, x, y, w, h, s=3):
    import cairo
    src = cairo.ImageSurface.create_from_png(path)
    dst = cairo.ImageSurface(cairo.FORMAT_ARGB32, w * s, h * s)
    cr = cairo.Context(dst)
    cr.scale(s, s)
    cr.set_source_surface(src, -x, -y)
    cr.paint()
    dst.write_to_png(os.path.join(OUT, name))
    print("zoom", name)


def main():
    Gtk.init([])
    spec = importlib.util.spec_from_file_location(
        "hue", os.path.join(ROOT, "plugin", "hue-saturation",
                            "hue-saturation.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)

    img = Gimp.Image.new(960, 640, Gimp.ImageBaseType.RGB)
    layer = Gimp.file_load_layer(Gimp.RunMode.NONINTERACTIVE, img,
                                 Gio.File.new_for_path(CARD))
    img.insert_layer(layer, None, 0)

    dlg, ctx = mod.build_dialog(None, Cfg(), img, layer)
    save(dlg, "hue-bands-master.png")

    ctx['cur']['key'] = 'red'
    ctx['show_group']()
    ctx['set_val']('hue', 20)
    ctx['set_val']('saturation', -25)
    ctx['set_edge']('in_l', 10)
    ctx['set_edge']('out_l', 38)
    ctx['set_edge']('in_r', 18)
    ctx['set_edge']('out_r', 55)
    pump(10)
    ctx['refresh'](460, full=True)
    save(dlg, "hue-bands-red.png")
    zoom(os.path.join(OUT, "hue-bands-red.png"),
         "hue-bands-red-zoom.png", 528, 252, 346, 46, 3)
    dlg.destroy()
    img.delete()


main()
