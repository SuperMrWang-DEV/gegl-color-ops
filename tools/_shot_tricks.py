# -*- coding: utf-8 -*-
"""给 Tricks 六个配方出一张对照图（一次性脚本）。

    "D:/fastsoftware/GIMP 3/bin/gimp-console-3.2.exe" -i -d -f \\
        --batch-interpreter=python-fu-eval \\
        -b "exec(open(r'<repo>/tools/_shot_tricks.py').read())" --quit
"""

import os
import sys
import importlib.util

import gi

gi.require_version('Gimp', '3.0')
from gi.repository import Gimp, Gio

ROOT = r"C:/Users/Administrator/WorkBuddy/2026-11-10-21-12-59/SuperMrWang"
SRC = r"D:/fastsoftware/GIMP 3/share/gimp/3.0/images/gimp-splash.png"
OUTDIR = os.path.join(ROOT, "outputs", "tricks")


def load_module():
    path = os.path.join(ROOT, "plugin", "tricks", "tricks.py")
    spec = importlib.util.spec_from_file_location("tricks_shot", path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules["tricks_shot"] = mod
    spec.loader.exec_module(mod)
    return mod


def render(m, recipe, out):
    img = Gimp.file_load(Gimp.RunMode.NONINTERACTIVE,
                         Gio.File.new_for_path(SRC))
    base = img.get_layers()[0]
    recipe["apply"](img, base, m.default_state(recipe))
    img.merge_visible_layers(Gimp.MergeType.CLIP_TO_IMAGE)
    w = img.get_width()
    if w > 600:
        img.scale(600, max(1, round(img.get_height() * 600.0 / w)))
    Gimp.file_save(Gimp.RunMode.NONINTERACTIVE, img,
                   Gio.File.new_for_path(out), None)
    w = img.get_width()
    h = img.get_height()
    Gimp.Image.delete(img)
    print("  已导出", out, w, h)
    return w, h


def sheet(cells, out, cols=3):
    """cols 列拼图，每格上方一条标题。"""
    import cairo

    cw, ch = cells[0][2], cells[0][3]
    title_h = 34
    pad, gap, head = 24, 16, 56
    rows = (len(cells) + cols - 1) // cols
    W = pad * 2 + cw * cols + gap * (cols - 1)
    H = pad * 2 + head + (ch + title_h) * rows + gap * (rows - 1)

    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, W, H)
    cr = cairo.Context(surf)
    cr.set_source_rgb(0.09, 0.09, 0.11)
    cr.paint()

    cr.select_font_face("Microsoft YaHei", 0, 1)
    cr.set_font_size(22)
    cr.set_source_rgb(0.93, 0.93, 0.95)
    cr.move_to(pad, pad + 26)
    cr.show_text("SuperMrWang · Tricks")
    cr.select_font_face("Microsoft YaHei", 0, 0)
    cr.set_font_size(13)
    cr.set_source_rgb(0.55, 0.58, 0.64)
    cr.move_to(pad, pad + 48)
    cr.show_text("一个配方 = 一叠带实时滤镜的图层，原图不动")

    for i, (name, sub, w, h, png) in enumerate(cells):
        cx = pad + (i % cols) * (cw + gap)
        cy = pad + head + (i // cols) * (ch + title_h + gap)
        cr.select_font_face("Microsoft YaHei", 0, 1)
        cr.set_font_size(15)
        cr.set_source_rgb(0.88, 0.90, 0.94)
        cr.move_to(cx, cy + 20)
        cr.show_text(name)
        ext = cr.text_extents(name)
        cr.select_font_face("Microsoft YaHei", 0, 0)
        cr.set_font_size(12)
        cr.set_source_rgb(0.52, 0.55, 0.62)
        cr.move_to(cx + ext.width + 10, cy + 20)
        cr.show_text(sub)

        img_surf = cairo.ImageSurface.create_from_png(png)
        cr.set_source_surface(img_surf, cx, cy + title_h)
        cr.paint()
        cr.set_source_rgba(1, 1, 1, 0.08)
        cr.set_line_width(1)
        cr.rectangle(cx - 0.5, cy + title_h - 0.5, cw + 1, ch + 1)
        cr.stroke()

    surf.write_to_png(out)
    print("  对照图", out)


def main():
    m = load_module()
    os.makedirs(OUTDIR, exist_ok=True)

    # 原图先单独导一份，拼图第一格用
    img = Gimp.file_load(Gimp.RunMode.NONINTERACTIVE,
                         Gio.File.new_for_path(SRC))
    orig = os.path.join(OUTDIR, "_orig.png")
    w0 = img.get_width()
    if w0 > 600:
        img.scale(600, max(1, round(img.get_height() * 600.0 / w0)))
    Gimp.file_save(Gimp.RunMode.NONINTERACTIVE, img,
                   Gio.File.new_for_path(orig), None)
    w, h = img.get_width(), img.get_height()
    Gimp.Image.delete(img)

    cells = [("原图", "600 × 400", w, h, orig)]
    for r in m.RECIPES:
        png = os.path.join(OUTDIR, "%s.png" % r["key"])
        iw, ih = render(m, r, png)
        cells.append((r["title"], r["key"], iw, ih, png))

    sheet(cells, os.path.join(OUTDIR, "sheet.png"))
    print("PASS")


main()
