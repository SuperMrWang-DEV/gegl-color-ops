#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""不开 GIMP，直接把环形色板画成一张 PNG —— 环面的明度、点的位置、
方块条的排布这些「只能看」的东西，靠它来回试。

用 GIMP 自带的解释器跑（它有 cairo 和 gi）：

    "D:/fastsoftware/GIMP 3/bin/python.exe" tools/ring_preview.py \
        --mode macaron --count 12 --rot 0 --out outputs/ring.png
"""

import importlib.util
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, 'plugin', '_shared'))


def load_plugin():
    """按文件路径加载插件模块（文件名带连字符，import 语句用不了）。"""
    path = os.path.join(ROOT, 'plugin', 'ring-palette', 'ring-palette.py')
    spec = importlib.util.spec_from_file_location('lb_ring_palette', path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def main(argv):
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument('--base', default='#3E6B8A')
    ap.add_argument('--mode', default='macaron')
    ap.add_argument('--count', type=int, default=12)
    ap.add_argument('--rot', type=float, default=0.0)
    ap.add_argument('--chroma', type=float, default=1.0)
    ap.add_argument('--light-shift', type=float, default=0.0)
    ap.add_argument('--out', default=os.path.join(ROOT, 'outputs', 'ring.png'))
    args = ap.parse_args(argv)

    mod = load_plugin()
    base = mod.PM.parse_hex(args.base) or (62, 107, 138)
    path, family = mod.render_png(
        args.out, base, mode=args.mode, count=args.count, rot=args.rot,
        chroma=args.chroma, light_shift=args.light_shift)
    print('WROTE %s  %d colours' % (path, len(family)))
    for item in family:
        print('  h%6.1f  L%4.1f  r%.2f  %s  %s' % (
            item['hue'], item['light'], item['radius'], item['hex'],
            item['name']))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
