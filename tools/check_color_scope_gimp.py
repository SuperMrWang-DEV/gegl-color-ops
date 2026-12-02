#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Color Scope 的端到端检查 —— 要在 GIMP 里跑，不开界面：

    "D:/fastsoftware/GIMP 3/bin/gimp-console-3.2.exe" -i \
        --batch-interpreter=python-fu-eval \
        -b "exec(open(r'.../tools/check_color_scope_gimp.py').read())" \
        -b "Gimp.quit()"

验证三件事：
  1. 过程注册上了（插件能被 GIMP 发现）
  2. 非交互调用能跑通，并在图上多出一个 600×600 的图层
  3. 那个图层不是空白（真的画了点云）

注意：不要在这里 new Gimp.PlugIn —— 那会让 GIMP abort，只能查 PDB。
"""

import gi

gi.require_version('Gimp', '3.0')
gi.require_version('Gegl', '0.4')
from gi.repository import Gimp, Gegl     # noqa: E402

_ok = 0


def ck(cond, msg):
    global _ok
    if not cond:
        raise AssertionError(msg)
    _ok += 1


def main():
    pdb = Gimp.get_pdb()
    ck(pdb.lookup_procedure('lb-plugin-color-scope') is not None,
       'lb-plugin-color-scope is not in the PDB — the plug-in was not '
       'picked up from plug-ins/color-scope')

    img = Gimp.Image.new(160, 120, Gimp.ImageBaseType.RGB)
    layer = Gimp.Layer.new(img, 'bg', 160, 120, Gimp.ImageType.RGBA_IMAGE,
                           100.0, Gimp.LayerMode.NORMAL)
    img.insert_layer(layer, None, 0)

    Gimp.context_set_foreground(Gegl.Color.new('rgb(0.85, 0.55, 0.20)'))
    layer.fill(Gimp.FillType.FOREGROUND)

    before = len(img.get_layers())
    proc = pdb.lookup_procedure('lb-plugin-color-scope')
    cfg = proc.create_config()
    cfg.set_property('image', img)
    cfg.set_core_object_array('drawables', [layer])
    cfg.set_property('count', 4)
    cfg.set_property('view', '')
    res = proc.run(cfg)
    status = res.index(0)
    ck(status == Gimp.PDBStatusType.SUCCESS,
       'run_procedure failed: %r' % (res,))
    ck(len(img.get_layers()) == before + 1,
       'expected one new layer, got %d' % len(img.get_layers()))

    top = img.get_layers()[0]
    ck(top.get_width() == 600 and top.get_height() == 600,
       'the layer should be 600x600, got %dx%d' % (
           top.get_width(), top.get_height()))

    # 中间那一小块必须有点东西；全黑说明画布根本没画上去
    buf = top.get_buffer().get(Gegl.Rectangle.new(280, 280, 40, 40), 1.0,
                               "R'G'B'A u8", Gegl.AbyssPolicy.NONE)
    raw = bytes(bytearray(buf))
    ck(len(raw) == 40 * 40 * 4, 'unexpected buffer size')
    ck(max(raw) > 0, 'the rendered layer is blank')
    ck(raw[3] == 255, 'the layer must be opaque')

    print('GIMP-CHECK OK  %d assertions  layers=%d  top=%s' % (
        _ok, len(img.get_layers()), top.get_name()))


main()
