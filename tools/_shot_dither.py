# -*- coding: utf-8 -*-
"""给 lb:dither 出一张 1:1 对照图（一次性脚本）。

    "D:/fastsoftware/GIMP 3/bin/gimp-console-3.2.exe" -i -d -f \\
        --batch-interpreter=python-fu-eval \\
        -b "exec(open(r'<repo>/tools/_shot_dither.py').read())" --quit
"""

import os

from gi.repository import Gimp, Gio, Gegl

ROOT = r"C:/Users/Administrator/WorkBuddy/2026-11-10-21-12-59/SuperMrWang"
SRC = r"D:/fastsoftware/GIMP 3/share/gimp/3.0/images/gimp-splash.png"
OUTDIR = os.path.join(ROOT, "outputs", "dither")

CROP = 360
OX, OY = 600, 300

CASES = [
    ("Original",        "原图，无滤镜",                None),
    ("Floyd–Steinberg", "2 级，经典误差扩散",           {"algorithm": "floyd-steinberg"}),
    ("Atkinson",        "2 级，丢 1/4 误差，硬颗粒",     {"algorithm": "atkinson"}),
    ("Bayer 8×8",       "2 级，有序抖动，规则网点",      {"algorithm": "bayer-8"}),
    ("Levels = 4",      "4 级，报刊四色阶",             {"algorithm": "floyd-steinberg",
                                                       "levels": 4}),
    ("Duotone",         "2 级，黑 → 朱红",              {"algorithm": "floyd-steinberg",
                                                       "mode": "duotone",
                                                       "ink": "#d94f2b"}),
]


def render(props, out):
    img = Gimp.file_load(Gimp.RunMode.NONINTERACTIVE,
                         Gio.File.new_for_path(SRC))
    img.crop(CROP, CROP, OX, OY)
    lay = img.get_layers()[0]

    if props:
        f = Gimp.DrawableFilter.new(lay, "lb:dither", "shot")
        cfg = f.get_config()
        for k, v in props.items():
            if k == "ink":
                cfg.set_property(k, Gegl.Color.new(v))
            else:
                cfg.set_property(k, v)
        lay.append_filter(f)
        f.update()

    Gimp.file_save(Gimp.RunMode.NONINTERACTIVE, img,
                   Gio.File.new_for_path(out), None)
    Gimp.Image.delete(img)


def sheet(cells, out, cols=3):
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
    cr.show_text("SuperMrWang · Dither")
    cr.select_font_face("Microsoft YaHei", 0, 0)
    cr.set_font_size(13)
    cr.set_source_rgb(0.55, 0.58, 0.64)
    cr.move_to(pad, pad + 48)
    cr.show_text("1:1 裁切，未缩放 —— 抖动必须这样看")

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
    os.makedirs(OUTDIR, exist_ok=True)
    cells = []
    for i, (name, sub, props) in enumerate(CASES):
        png = os.path.join(OUTDIR, "_cell_%d.png" % i)
        render(props, png)
        cells.append((name, sub, CROP, CROP, png))
        print("  格", i, name)

    sheet(cells, os.path.join(OUTDIR, "sheet.png"), cols=3)


main()
