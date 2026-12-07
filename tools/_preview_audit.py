# -*- coding: utf-8 -*-
"""临时探针：把十个带图片预览的对话框都搭出来，量一下预览画布到底多大。

    "D:/fastsoftware/GIMP 3/bin/gimp-console-3.2.exe" -i -c -d -f \
        --batch-interpreter=python-fu-eval \
        -b "exec(open(r'<repo>/tools/_preview_audit.py').read())" --quit

只读不写仓库：截图落到 outputs/preview-audit/，控制台打印一张表。
"""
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
OUT = os.path.join(os.path.dirname(ROOT), "outputs", "preview-audit")
CARD = os.path.join(ROOT, "tools", "_testcard.png")
sys.path.insert(0, os.path.join(ROOT, "plugin", "_shared"))
for _d in ("layer-style", "puppet-warp", "mesh-warp", "vanishing-point",
           "refine-mask", "curves", "cmyk-primary-correction",
           "hue-saturation", "clarity-dehaze", "lens-correction"):
    sys.path.insert(0, os.path.join(ROOT, "plugin", _d))


class Cfg(object):
    def __init__(self, **kw):
        self.kw = kw

    def get_property(self, name):
        return self.kw.get(name)

    def set_property(self, name, value):
        self.kw[name] = value


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def pump(rounds=25, delay=0.02):
    for _ in range(rounds):
        while Gtk.events_pending():
            Gtk.main_iteration()
        time.sleep(delay)


def walk(w, out):
    if isinstance(w, Gtk.DrawingArea):
        out.append(w)
    if isinstance(w, Gtk.Container):
        for c in w.get_children():
            walk(c, out)
    return out


def save_dialog(dlg, slug):
    import cairo
    dlg.show_all()
    pump(30)
    w = dlg.get_allocated_width()
    h = dlg.get_allocated_height()
    if w < 200 or h < 100:
        nw = max(dlg.get_preferred_width())
        nh = max(dlg.get_preferred_height())
        dlg.resize(nw, nh)
        pump(14)
        w, h = dlg.get_allocated_width(), dlg.get_allocated_height()
    surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, w, h)
    cr = cairo.Context(surface)
    cr.set_source_rgb(0.965, 0.965, 0.973)
    cr.paint()
    dlg.draw(cr)
    os.makedirs(OUT, exist_ok=True)
    path = os.path.join(OUT, slug + ".png")
    surface.write_to_png(path)
    return path, w, h


def make_image():
    img = Gimp.Image.new(960, 640, Gimp.ImageBaseType.RGB)
    layer = Gimp.file_load_layer(Gimp.RunMode.NONINTERACTIVE, img,
                                 Gio.File.new_for_path(CARD))
    img.insert_layer(layer, None, 0)
    return img, layer


def main():
    Gtk.init([])
    img, layer = make_image()
    rows = []

    def run(slug, fn):
        try:
            dlg = fn()
            path, dw, dh = save_dialog(dlg, slug)
            areas = walk(dlg, [])
            info = []
            for a in areas:
                aw, ah = a.get_allocated_width(), a.get_allocated_height()
                info.append("%dx%d" % (aw, ah))
            big = max(areas, key=lambda a: a.get_allocated_width() *
                      a.get_allocated_height(), default=None)
            if big is not None:
                bw, bh = big.get_allocated_width(), big.get_allocated_height()
            else:
                bw = bh = 0
            rows.append((slug, dw, dh, bw, bh, len(areas), path))
            print("OK   %-24s dlg %4dx%-4d  preview %4dx%-4d  areas=%d"
                  % (slug, dw, dh, bw, bh, len(areas)))
            print("     all areas: %s" % ", ".join(info))
            dlg.destroy()
            pump(4)
        except Exception as exc:
            import traceback
            traceback.print_exc()
            print("FAIL %-24s %s: %s" % (slug, type(exc).__name__, exc))

    def curves():
        m = load("aud_cur", os.path.join(ROOT, "plugin", "curves",
                                         "curves.py"))
        return m.build_dialog(None, Cfg(), img, layer, "lab")[0]

    def cmyk():
        m = load("aud_cmyk", os.path.join(ROOT, "plugin",
                                          "cmyk-primary-correction",
                                          "cmyk-primary-correction.py"))
        return m.build_dialog(None, Cfg(), img, layer)[0]

    def hue():
        m = load("aud_hue", os.path.join(ROOT, "plugin", "hue-saturation",
                                         "hue-saturation.py"))
        return m.build_dialog(None, Cfg(), img, layer)[0]

    def clarity():
        m = load("aud_clar", os.path.join(ROOT, "plugin", "clarity-dehaze",
                                          "clarity-dehaze.py"))
        return m.build_dialog(None, Cfg(), img, layer)[0]

    def lens():
        m = load("aud_lens", os.path.join(ROOT, "plugin", "lens-correction",
                                          "lens-correction.py"))
        return m.build_dialog(None, Cfg(), img, layer)[0]

    def ls():
        m = load("aud_ls", os.path.join(ROOT, "plugin", "layer-style",
                                        "layer-style.py"))
        return m.build_dialog(Cfg(), img, layer, 960, 640)[0]

    def warp():
        m = load("aud_warp", os.path.join(ROOT, "plugin", "puppet-warp",
                                          "puppet-warp.py"))
        return m.build_dialog(Cfg(), img, layer, 960, 640)[0]

    def mesh():
        m = load("aud_mesh", os.path.join(ROOT, "plugin", "mesh-warp",
                                          "mesh-warp.py"))
        return m.build_dialog(Cfg(), img, layer, 960, 640)[0]

    def vp():
        m = load("aud_vp", os.path.join(ROOT, "plugin", "vanishing-point",
                                        "vanishing-point.py"))
        return m.build_dialog(Cfg(), img, layer, 960, 640)[0]

    def refine():
        import mask_io as MI
        m = load("aud_ref", os.path.join(ROOT, "plugin", "refine-mask",
                                         "refine-mask.py"))
        img.select_ellipse(Gimp.ChannelOps.REPLACE, 370, 120, 320, 380)
        w, h, mask, _src = MI.current_mask(img, 0)
        cfg = Cfg(radius=2.0, smart=False, smooth=1.0, feather=1.5,
                  contrast=20.0, shift=-3.0, decontaminate=30.0,
                  output="mask", **{"work-size": 0})
        return m.build_dialog(cfg, img, layer, w, h, mask)[0]

    for slug, fn in [("curves", curves), ("cmyk", cmyk), ("hue", hue),
                     ("clarity", clarity), ("lens", lens),
                     ("layer-style", ls), ("puppet-warp", warp),
                     ("mesh-warp", mesh), ("vanishing-point", vp),
                     ("refine", refine)]:
        run(slug, fn)

    print("\n%-24s %8s %8s %8s %8s %6s" %
          ("slug", "dlg_w", "dlg_h", "prev_w", "prev_h", "areas"))
    for r in rows:
        print("%-24s %8d %8d %8d %8d %6d" % r[:6])
    img.delete()


main()
