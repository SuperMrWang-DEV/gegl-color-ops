#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""把 Color Scope 对话框真的显示出来，停几秒让外部截屏，然后自己退出。

为什么需要它：check_scope_dialog.py 验的是「离屏渲染有没有内容」，和屏幕上
Gtk.DrawingArea 的 draw 回调是两条路。用户报「只有一个空对话框」，说明后者
没跑通，只能真的开个窗口看一眼。

    LB_SCOPE_ROOT=... LB_SCOPE_SHOW=1 \
    gimp-console-3.2.exe -i --batch-interpreter=python-fu-eval \
        -b "exec(open(r'.../tools/show_scope_gui.py').read())"
"""

import os
import sys

ROOT = os.environ.get('LB_SCOPE_ROOT') or ''
if not os.path.isdir(os.path.join(ROOT, 'plugin')):
    ROOT = os.getcwd()
sys.path.insert(0, os.path.join(ROOT, 'plugin', '_shared'))

SECONDS = float(os.environ.get('LB_SCOPE_SHOW', '12'))


def main():
    import gi
    gi.require_version('Gimp', '3.0')
    gi.require_version('Gegl', '0.4')
    gi.require_version('Gtk', '3.0')
    from gi.repository import Gimp, Gegl, Gtk, GLib

    import importlib.util
    path = os.path.join(ROOT, 'plugin', 'color-scope', 'color-scope.py')
    spec = importlib.util.spec_from_file_location('lb_color_scope', path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)

    img = None
    layer = None
    src = os.environ.get('LB_SCOPE_SRC')
    if src and os.path.exists(src):
        from gi.repository import Gio
        img = Gimp.file_load(Gimp.RunMode.NONINTERACTIVE,
                             Gio.File.new_for_path(src))
        layers = img.get_layers()
        if layers:
            layer = layers[0]
            img.set_selected_layers([layer])
    if img is None:
        img = Gimp.Image.new(240, 180, Gimp.ImageBaseType.RGB)
        layer = Gimp.Layer.new(img, 'bg', 240, 180, Gimp.ImageType.RGB_IMAGE,
                               100.0, Gimp.LayerMode.NORMAL)
        img.insert_layer(layer, None, 0)
        Gimp.context_set_foreground(Gegl.Color.new('rgb(0.80, 0.45, 0.18)'))
        layer.fill(Gimp.FillType.FOREGROUND)
        img.set_selected_layers([layer])

    pdb = Gimp.get_pdb()
    proc = pdb.lookup_procedure('lb-plugin-color-scope')
    cfg = proc.create_config()
    cfg.set_property('image', img)
    cfg.set_core_object_array('drawables', [layer])
    cfg.set_property('count', 5)
    cfg.set_property('view', '')

    dlg, ctx = mod.build_dialog(cfg, img, layer, 240, 180)

    def probe():
        # 窗口真的进主循环之后，看画布到底有没有被分配尺寸、draw 有没有被调。
        print('PROBE allocated=%dx%d draws=%d'
              % (mod.DEBUG['area_w'], mod.DEBUG['area_h'],
                 mod.DEBUG['draws']), flush=True)

    # 不要在这里 show_all()：插件本体必须自己把内容区显示出来，否则真实调用
    # 路径（Gtk.Dialog.run 只 show 窗口）就是一个空壳。探针调了 show_all 会
    # 把那个 bug 盖掉 —— 之前正是这么漏掉的。
    print('SHOWN', flush=True)
    GLib.timeout_add(int(SECONDS * 1000 / 3), probe)
    GLib.timeout_add(int(SECONDS * 1000), Gtk.main_quit)
    Gtk.main()
    print('CLOSED draws=%d' % mod.DEBUG['draws'], flush=True)


main()
