# -*- coding: utf-8 -*-
"""给 lb:min-mid-max 出一张五模式对比图（一次性脚本）。

    "D:/fastsoftware/GIMP 3/bin/gimp-console-3.2.exe" -i -c -d -f \\
        --batch-interpreter=python-fu-eval \\
        -b "exec(open(r'<repo>/tools/_shot_min_mid_max.py').read())" --quit
"""

import os
import sys

import gi

gi.require_version('Gegl', '0.4')
gi.require_version('GdkPixbuf', '2.0')
gi.require_version('Gdk', '3.0')
from gi.repository import Gegl, GdkPixbuf, GLib, Gdk

import cairo

ROOT = r"C:/Users/Administrator/WorkBuddy/2026-11-10-21-12-59/SuperMrWang"
SRC = os.path.join(ROOT, "build", "demo-ai", "00-main.png")
SPLASH = r"D:/fastsoftware/GIMP 3/share/gimp/3.0/images/gimp-splash.png"
OUTDIR = os.path.join(ROOT, "outputs", "min-mid-max")
OUT = os.path.join(OUTDIR, "modes.png")
OUT2 = os.path.join(OUTDIR, "modes-nebula.png")

FMT = "R'G'B'A u8"
Gegl.init()


def load(path, crop=None):
    pb = GdkPixbuf.Pixbuf.new_from_file(path)
    if crop:
        pb = pb.new_subpixbuf(*crop)
    if not pb.get_has_alpha():
        pb = pb.add_alpha(False, 0, 0, 0)
    w, h, rs = pb.get_width(), pb.get_height(), pb.get_rowstride()
    raw = pb.get_pixels()
    if rs != w * 4:
        buf = bytearray(w * h * 4)
        for y in range(h):
            buf[y * w * 4:(y + 1) * w * 4] = raw[y * rs:y * rs + w * 4]
        raw = bytes(buf)
    return raw, w, h


def run(raw, w, h, **props):
    b = Gegl.Buffer.new(FMT, 0, 0, w, h)
    b.set(Gegl.Rectangle.new(0, 0, w, h), FMT, raw)

    root = Gegl.Node.new()
    src = root.create_child("gegl:buffer-source")
    src.set_property("buffer", b)
    op = root.create_child("lb:min-mid-max")
    for k, v in props.items():
        op.set_property(k.replace("_", "-"), v)
    src.connect_to("output", op, "input")

    out = Gegl.Buffer.new(FMT, 0, 0, w, h)
    op.blit_buffer(out, Gegl.Rectangle.new(0, 0, w, h), 0,
                   Gegl.AbyssPolicy.NONE)
    return out.get(Gegl.Rectangle.new(0, 0, w, h), 1.0, FMT,
                   Gegl.AbyssPolicy.NONE)


def to_pixbuf(raw, w, h, tw, th):
    pb = GdkPixbuf.Pixbuf.new_from_bytes(GLib.Bytes.new(raw),
                                         GdkPixbuf.Colorspace.RGB, True,
                                         8, w, h, w * 4)
    return pb.scale_simple(tw, th, GdkPixbuf.InterpType.BILINEAR)


def main():
    render(SRC, OUT, None, "lb:min-mid-max —— 一张图切五段")
    # 星云那张右上角有 GIMP 水印，裁掉上部；再取 3:2 免得被格子压扁
    render(SPLASH, OUT2, (158, 230, 1275, 850),
           "同一套拆分，落在真实画面上")


def render(src, out, crop, title):
    raw, w, h = load(src, crop)
    print("%s 源图 %dx%d" % (os.path.basename(src), w, h))

    cases = [
        ("原图", None),
        ("value（max）= HSV 的 V", dict(mode="value")),
        ("mid · 中间通道", dict(mode="mid")),
        ("min · 最暗通道", dict(mode="min")),
        ("span = max − min", dict(mode="span")),
        ("mix 0.5 / 0.5 = HSL 的 L", dict(mode="mix", w_mid_min=0.5,
                                          w_max_mid=0.5)),
    ]

    TW, TH = 268, 179
    COLX = [26, 326]
    ROWY = [72, 288, 504]
    W, H = 620, 724

    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, W, H)
    cr = cairo.Context(surf)
    cr.set_source_rgb(1, 1, 1)
    cr.paint()

    cr.select_font_face("Microsoft YaHei", 0, 1)
    cr.set_font_size(15)
    cr.set_source_rgb(0.09, 0.09, 0.11)
    cr.move_to(26, 40)
    cr.show_text(title)

    for i, (label, props) in enumerate(cases):
        cx = COLX[i % 2]
        cy = ROWY[i // 2]
        if props is None:
            pix = to_pixbuf(raw, w, h, TW, TH)
        else:
            data = run(raw, w, h, **props)
            pix = to_pixbuf(data, w, h, TW, TH)

        cr.save()
        cr.translate(cx, cy)
        Gdk.cairo_set_source_pixbuf(cr, pix, 0, 0)
        cr.paint()
        cr.restore()

        cr.set_line_width(0.5)
        cr.set_source_rgb(0.82, 0.82, 0.84)
        cr.rectangle(cx + 0.25, cy + 0.25, TW - 0.5, TH - 0.5)
        cr.stroke()

        cr.select_font_face("Microsoft YaHei", 0, 0)
        cr.set_font_size(12)
        cr.set_source_rgb(0.25, 0.25, 0.28)
        cr.move_to(cx, cy + TH + 17)
        cr.show_text(label)

    os.makedirs(os.path.dirname(out), exist_ok=True)
    surf.write_to_png(out)
    print("已写入 %s" % out)


main()
