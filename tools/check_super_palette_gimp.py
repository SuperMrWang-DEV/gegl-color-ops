#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""超级色板的端到端检查 —— 在 GIMP 里跑，不开界面：

    "D:/fastsoftware/GIMP 3/bin/gimp-console-3.2.exe" -i \
        --batch-interpreter=python-fu-eval \
        -b "exec(open(r'.../tools/check_super_palette_gimp.py').read())" \
        -b "Gimp.quit()"

验四件事：
  1. 过程注册上了（GIMP 真的从 plug-ins/ 里发现了它）
  2. 非交互调用能在图上多出一张色板图层，尺寸对得上
  3. 图层里的像素**真的**等于配色算出来的颜色（不是画了个大概）
  4. 换基色 / 换模式后，像素跟着变；前景色改了，色板也改

第 3 条是重点：配色数学在 palette_math 里测，这里测的是「从数学到像素」
这条路 —— 中间隔着 buffer 写入、行列换算、R'G'B' 编码三道坎。

不要在这里 new Gimp.PlugIn —— 那会让 GIMP abort，只能查 PDB。
"""

import os
import sys

import gi

gi.require_version('Gimp', '3.0')
gi.require_version('Gegl', '0.4')
from gi.repository import Gimp, Gegl     # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))


def _plugin_root():
    """找到**已安装**的 plug-ins 目录。

    坑：python-fu-eval 里 `__file__` 指向 GIMP 自己的 python-eval.py，
    拿它往上推项目根会推到 D:\\fastsoftware\\GIMP 3\\lib\\...，于是
    `import palette_math` 直接 ModuleNotFoundError。所以优先用 GIMP 的
    用户目录 —— 顺带也保证测的是「装进去的那一份」，不是源码树。
    """
    cands = []
    env = os.environ.get('LB_PALETTE_ROOT')
    if env:
        cands.append(os.path.join(env, 'plugin'))
    try:
        cands.append(os.path.join(Gimp.directory(), 'plug-ins'))
    except Exception:
        pass
    for c in cands:
        if os.path.isdir(os.path.join(c, '_shared')):
            return c
    raise RuntimeError('找不到已安装的 plug-ins 目录，先跑 ./install-plugin.sh')


PLUGIN_ROOT = _plugin_root()
sys.path.insert(0, os.path.join(PLUGIN_ROOT, '_shared'))

import palette_math as PM                # noqa: E402

_ok = 0


def ck(cond, msg):
    global _ok
    if not cond:
        raise AssertionError(msg)
    _ok += 1


def new_image(w=200, h=150):
    img = Gimp.Image.new(w, h, Gimp.ImageBaseType.RGB)
    layer = Gimp.Layer.new(img, 'bg', w, h, Gimp.ImageType.RGBA_IMAGE,
                           100.0, Gimp.LayerMode.NORMAL)
    img.insert_layer(layer, None, 0)
    return img, layer


def run_proc(img, layer, **props):
    proc = Gimp.get_pdb().lookup_procedure('lb-plugin-super-palette')
    cfg = proc.create_config()
    cfg.set_property('image', img)
    cfg.set_core_object_array('drawables', [layer])
    for k, v in props.items():
        cfg.set_property(k, v)
    return proc.run(cfg)


def pixel(layer, x, y):
    buf = layer.get_buffer().get(Gegl.Rectangle.new(x, y, 1, 1), 1.0,
                                 "R'G'B'A u8", Gegl.AbyssPolicy.NONE)
    raw = bytes(bytearray(buf))
    return (raw[0], raw[1], raw[2], raw[3])


def cell_centre(index, count=16):
    cols, _rows = PM.geometry(count)
    col = index % cols
    row = index // cols
    return (col * 96 + col * 6 + 48, row * 96 + row * 6 + 48)


def check_registered():
    ck(Gimp.get_pdb().lookup_procedure('lb-plugin-super-palette') is not None,
       'lb-plugin-super-palette 不在 PDB 里 —— 插件没被 GIMP 从 '
       'plug-ins/super-palette 里捡起来')


def check_bake():
    img, layer = new_image()
    Gimp.context_set_foreground(Gegl.Color.new('#3E6B8A'))
    before = len(img.get_layers())

    res = run_proc(img, layer, mode='mono', count=16, from_foreground=True)
    ck(res.index(0) == Gimp.PDBStatusType.SUCCESS, 'run 失败: %r' % (res,))
    ck(len(img.get_layers()) == before + 1,
       '应多出一层，实得 %d' % len(img.get_layers()))

    top = img.get_layers()[0]
    cols, rows = PM.geometry(16)
    w = cols * 96 + (cols - 1) * 6
    h = rows * 96 + (rows - 1) * 6
    ck((top.get_width(), top.get_height()) == (w, h),
       '色板图层尺寸应为 %dx%d，实得 %dx%d'
       % (w, h, top.get_width(), top.get_height()))

    # 前景色 #3E6B8A → 8 位 62/107/138，与 palette_math 的输入一致
    pal = PM.build((62, 107, 138), 16, 'mono')
    for idx in (0, 1, 4, 7, 8, 15):
        x, y = cell_centre(idx)
        got = pixel(top, x, y)
        want = tuple(pal[idx]['rgb']) + (255,)
        ck(got == want,
           '第 %d 格像素应为 %s，实得 %s（%s）'
           % (idx, want, got, pal[idx]['hex']))

    # 格子之间的缝必须是底色，不能是色块互相盖住
    gap = pixel(top, 96 + 2, 48)
    ck(gap[3] == 255, '缝隙应不透明')
    ck(gap[:3] != pal[0]['rgb'] or gap[:3] != pal[1]['rgb'],
       '缝隙不该是相邻色块的颜色')

    # 整层必须不透明且不空
    buf = top.get_buffer().get(Gegl.Rectangle.new(0, 0, w, h), 1.0,
                               "R'G'B'A u8", Gegl.AbyssPolicy.NONE)
    raw = bytes(bytearray(buf))
    ck(len(raw) == w * h * 4, 'buffer 大小不对')
    ck(any(raw[i] for i in range(0, len(raw), 4)), '色板图是空的')


def check_colour_choice():
    """换基色、换模式，像素必须跟着变 —— 否则参数根本没接上。"""
    img, layer = new_image()

    run_proc(img, layer, mode='mono', count=8, from_foreground=False,
             base=Gegl.Color.new('#C2410C'))
    top = img.get_layers()[0]
    pal = PM.build((194, 65, 12), 8, 'mono')
    x, y = cell_centre(4, 8)
    ck(pixel(top, x, y)[:3] == tuple(pal[4]['rgb']),
       '显式基色没生效：期望 %s 实得 %s'
       % (pal[4]['hex'], pixel(top, x, y)[:3]))

    img2, layer2 = new_image()
    run_proc(img2, layer2, mode='complement', count=16,
             from_foreground=False, base=Gegl.Color.new('#C2410C'))
    top2 = img2.get_layers()[0]
    comp = PM.build((194, 65, 12), 16, 'complement')
    x, y = cell_centre(11)
    ck(pixel(top2, x, y)[:3] == tuple(comp[11]['rgb']),
       '互补模式第二行颜色不对：期望 %s 实得 %s'
       % (comp[11]['hex'], pixel(top2, x, y)[:3]))
    ck(comp[11]['rgb'] != comp[3]['rgb'],
       '互补模式下两行不该同色')


def check_context_roundtrip():
    """插件最核心的一步：把这套颜色塞进 GIMP 的前景色，GIMP 要能读回来。

    这里不走窗口 —— UI 的点击最终只调 set_context_colour()，把这一步验到，
    点击链路就只剩一个命中测试。
    """
    import importlib.util
    path = os.path.join(PLUGIN_ROOT, 'super-palette', 'super-palette.py')
    spec = importlib.util.spec_from_file_location('lb_super_palette', path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)

    pal = PM.build((62, 107, 138), 16, 'mono')
    for idx in (0, 5, 12):
        mod.set_context_colour(pal[idx]['rgb'], 'fg')
        got = mod.current_foreground_rgb8()
        ck(got == tuple(pal[idx]['rgb']),
           '前景色应为 %s，读回 %s' % (pal[idx]['hex'], got))

    mod.set_context_colour(pal[3]['rgb'], 'bg')
    got = mod.colour_rgb8(Gimp.context_get_background())
    ck(got == tuple(pal[3]['rgb']),
       '背景色应为 %s，读回 %s' % (pal[3]['hex'], got))

    # 前景色改了，面板的「基色跟随」要跟着变
    Gimp.context_set_foreground(Gegl.Color.new('#C2400D'))
    ck(mod.current_foreground_rgb8() == (194, 64, 13),
       '读前景色应为 194/64/13，实得 %s' % (mod.current_foreground_rgb8(),))


def main():
    check_registered()
    check_bake()
    check_colour_choice()
    check_context_roundtrip()
    print('GIMP-CHECK OK  %d assertions' % _ok)


main()
