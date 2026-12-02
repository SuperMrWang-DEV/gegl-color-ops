#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""量一下「Lab 调完导出体积暴涨」到底涨在哪一步。

做法：同一张图跑三种情况，把结果像素读回内存，用同一个 PNG 编码器
（PIL, optimize）写成文件后比字节数。导出用外部编码器是为了排除 GIMP
导出选项（位深、压缩级别）的干扰 —— 只看像素本身的熵变了多少。

    1. baseline   原图，什么都不做
    2. identity   lb:lab-levels 全默认（恒等），纯往返
    3. adjust     真实调整（抬对比 + 轻微加饱和）

    LB_MEASURE_ROOT=... gimp-console-3.2.exe -i \
        --batch-interpreter=python-fu-eval \
        -b "exec(open(r'.../tools/measure_lab_export.py').read())"
"""

import os
import sys

ROOT = os.environ.get('LB_MEASURE_ROOT') or ''
if not os.path.isdir(os.path.join(ROOT, 'tools')):
    ROOT = os.getcwd()

SRC = os.environ.get('LB_MEASURE_SRC') or 'P:/AppData/Local/Temp/mtn_small.jpg'
OUT = os.environ.get('LB_MEASURE_OUT') or 'P:/AppData/Local/Temp/measure'
OP = 'lb:lab-levels'

os.makedirs(OUT, exist_ok=True)


def png_size_and_save(rgba, w, h, name):
    """RGBA u8 → RGB PNG，返回字节数。同一个编码器、同一组参数。"""
    sys.path.insert(0, os.path.join(ROOT, 'tools'))
    from PIL import Image
    rgb = Image.frombytes('RGBA', (w, h), rgba).convert('RGB')
    path = os.path.join(OUT, name)
    rgb.save(path, optimize=True)
    size = os.path.getsize(path)

    # 顺手量一下「平坦区噪声」：天空那种大片渐变里，相邻像素差 1 的比例。
    # 熵解释不了的时候，这个数能解释 —— 差值分布一变，LZ 就压不动了。
    px = rgb.tobytes()
    diff1 = 0
    total = 0
    for y in range(0, h, 4):
        row = y * w * 3
        for x in range(1, w, 4):
            i = row + x * 3
            same = abs(px[i] - px[i - 3]) <= 1 and \
                abs(px[i + 1] - px[i - 2]) <= 1 and \
                abs(px[i + 2] - px[i - 1]) <= 1
            total += 1
            diff1 += 1 if same else 0
    return size, diff1 / float(total or 1)


def pixels(layer):
    w, h = layer.get_width(), layer.get_height()
    buf = layer.get_buffer()
    rect = buf.get_extent()
    raw, _n = buf.get(rect, "R'G'B'A u8")
    return w, h, bytes(bytearray(raw))


def apply_op(image, layer, **params):
    """在副本图层上挂 lb:lab-levels 并烘焙，返回新图层（原图层不动）。"""
    import gi
    gi.require_version('Gimp', '3.0')
    from gi.repository import Gimp

    w, h, data = pixels(layer)
    img = Gimp.Image.new(w, h, Gimp.ImageBaseType.RGB)
    lay = Gimp.Layer.new(img, "m", w, h, Gimp.ImageType.RGBA_IMAGE,
                         100.0, Gimp.LayerMode.NORMAL)
    img.insert_layer(lay, None, 0)
    from gi.repository import Gegl
    lay.get_buffer().set(Gegl.Rectangle.new(0, 0, w, h), "R'G'B'A u8", data)
    lay.get_buffer().flush()

    filt = Gimp.DrawableFilter.new(lay, OP, "lab measure")
    cfg = filt.get_config()
    for k, v in params.items():
        cfg.set_property(k.replace('_', '-'), v)
    filt.update()
    lay.append_filter(filt)
    lay.merge_filter(filt)
    w2, h2, out = pixels(lay)
    img.delete()
    return w2, h2, out


def main():
    import gi
    gi.require_version('Gimp', '3.0')
    from gi.repository import Gimp, Gio

    img = Gimp.file_load(Gimp.RunMode.NONINTERACTIVE,
                         Gio.File.new_for_path(SRC))
    layer = img.get_layers()[0]
    print('PRECISION before: %s' % img.get_precision(), flush=True)
    print('FORMAT before:    %s' % layer.get_buffer().get_format().get_encoding(),
          flush=True)

    w, h, base = pixels(layer)
    size, flat = png_size_and_save(base, w, h, '1-baseline.png')
    print('RESULT baseline %dx%d  %8d bytes  flat-same %.3f'
          % (w, h, size, flat), flush=True)

    w2, h2, ident = apply_op(img, layer)
    s2, f2 = png_size_and_save(ident, w2, h2, '2-identity.png')
    print('RESULT identity %dx%d  %8d bytes  flat-same %.3f   (x%.2f)'
          % (w2, h2, s2, f2, s2 / float(size)), flush=True)

    changed = sum(1 for i in range(0, len(base), 4) if base[i] != ident[i])
    print('RESULT identity changed R on %d / %d px (%.2f%%)'
          % (changed, len(base) // 4, 100.0 * changed / (len(base) // 4)),
          flush=True)

    w3, h3, adj = apply_op(img, layer,
                           L_in_black=8.0, L_in_white=96.0, L_gamma=0.92,
                           a_in_white=112.0, b_in_white=112.0)
    s3, f3 = png_size_and_save(adj, w3, h3, '3-adjust.png')
    print('RESULT adjust   %dx%d  %8d bytes  flat-same %.3f   (x%.2f)'
          % (w3, h3, s3, f3, s3 / float(size)), flush=True)

    print('MEASURE-DONE', flush=True)


main()
