#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""不开 GIMP，直接把 Color Scope 画成一张 PNG —— 调色板、点的密度、标签
避让这些「只能看」的东西，靠它来回试。

用 GIMP 自带的解释器跑（它有 cairo 和 gi）：

    "D:/fastsoftware/GIMP 3/bin/python.exe" tools/scope_preview.py \
        build/demo-ai/00-main.png out.png [count] [yaw,pitch,zoom]

回归测试也在用它的 read_rgba()：两个脚本都读同一张图，像素必须一致。
"""

import importlib.util
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, 'plugin', '_shared'))


def load_plugin():
    """按文件路径加载插件模块（文件名带连字符，import 语句用不了）。"""
    path = os.path.join(ROOT, 'plugin', 'color-scope', 'color-scope.py')
    spec = importlib.util.spec_from_file_location('lb_color_scope', path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def read_rgba(path):
    """PNG/JPG → (w, h, 紧凑 RGBA)。GdkPixbuf 的 rowstride 可能带填充，要压平。"""
    from gi.repository import GdkPixbuf
    pb = GdkPixbuf.Pixbuf.new_from_file(path)
    if pb.get_n_channels() != 4:
        pb = pb.add_alpha(False, 0, 0, 0)
    w, h = pb.get_width(), pb.get_height()
    data = bytes(pb.get_pixels())
    rs = pb.get_rowstride()
    if rs != w * 4:
        data = b"".join(data[y * rs:y * rs + w * 4] for y in range(h))
    return w, h, data


def main(argv):
    if len(argv) < 2:
        print(__doc__)
        return 2
    sys.path.insert(0, os.path.join(ROOT, 'tools'))
    import cairo

    src = argv[1]
    out = argv[2] if len(argv) > 2 else os.path.join(ROOT, 'outputs',
                                                     'scope-preview.png')
    count = int(argv[3]) if len(argv) > 3 else 6
    view = argv[4] if len(argv) > 4 else ""

    mod = load_plugin()
    yaw, pitch, zoom = mod._parse_view(view)
    w, h, rgba = read_rgba(src)
    pts, cols, n = mod.analyse(rgba, w, h, count)
    ctx = mod.make_context(pts, cols, k=count, yaw=yaw, pitch=pitch, zoom=zoom)

    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, mod.CANVAS, mod.CANVAS)
    cr = cairo.Context(surf)
    mod._scene(cr, mod.CANVAS, mod.CANVAS, ctx)
    surf.write_to_png(out)
    print("%d points · %d clusters · %dx%d source -> %s" % (
        n, len(ctx["palette"]), w, h, out))
    for e in ctx["palette"]:
        print("   %-6s %5.1f%%" % (e["name"], e["share"] * 100.0))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
