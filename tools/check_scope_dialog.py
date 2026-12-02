#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Color Scope 对话框的构造测试：把 build_dialog 真的跑一遍，但不显示。

交互回归（check_scope_interaction.py）只验数学和信号名；这里补的是「对话框
能不能建起来」——Gtk 控件名、信号 connect、首帧 render、取样缩图，任何一步
写错，用户点菜单时会直接崩在小窗外面（GIMP 只弹一句 Python-Fu 错误）。

不调用 dlg.run()，所以不会卡住批处理；也不 show，所以不需要显示器。

    "D:/fastsoftware/GIMP 3/bin/python.exe" gimp-console-3.2.exe -i \
        --batch-interpreter=python-fu-eval \
        -b "exec(open(r'.../tools/check_scope_dialog.py').read())" \
        -b "Gimp.quit()"
"""

import os
import sys

# 这个脚本是用 exec(open(...).read()) 塞进 GIMP 的 python-fu-eval 里的，
# 那个环境里 __file__ 指向 GIMP 自己的 plug-ins 目录，推导出来的 ROOT 是
# 错的。所以优先吃 LB_SCOPE_ROOT，其次试 __file__，最后退回当前目录。
ROOT = os.environ.get('LB_SCOPE_ROOT') or ''
if not os.path.isdir(os.path.join(ROOT, 'plugin')):
    try:
        _here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        ROOT = _here if os.path.isdir(os.path.join(_here, 'plugin')) else ''
    except NameError:
        ROOT = ''
if not ROOT:
    ROOT = os.getcwd()
sys.path.insert(0, os.path.join(ROOT, 'plugin', '_shared'))

PASS = [0]


def ck(cond, msg):
    if not cond:
        raise AssertionError(msg)
    PASS[0] += 1


def main():
    import gi
    gi.require_version('Gimp', '3.0')
    gi.require_version('Gegl', '0.4')
    gi.require_version('Gtk', '3.0')
    gi.require_version('Gdk', '3.0')
    from gi.repository import Gimp, Gegl, Gtk, Gdk

    import importlib.util
    path = os.path.join(ROOT, 'plugin', 'color-scope', 'color-scope.py')
    spec = importlib.util.spec_from_file_location('lb_color_scope', path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)

    # 一张有颜色起伏的小图，保证采样和聚类都真跑起来。
    img = Gimp.Image.new(96, 72, Gimp.ImageBaseType.RGB)
    layer = Gimp.Layer.new(img, 'bg', 96, 72, Gimp.ImageType.RGB_IMAGE,
                           100.0, Gimp.LayerMode.NORMAL)
    img.insert_layer(layer, None, 0)
    Gimp.context_set_foreground(Gegl.Color.new('rgb(0.80, 0.45, 0.18)'))
    layer.fill(Gimp.FillType.FOREGROUND)
    img.set_selected_layers([layer])

    pdb = Gimp.get_pdb()
    proc = pdb.lookup_procedure('lb-plugin-color-scope')
    ck(proc is not None, 'procedure lb-plugin-color-scope is not registered')
    cfg = proc.create_config()
    cfg.set_property('image', img)
    cfg.set_core_object_array('drawables', [layer])
    cfg.set_property('count', 4)
    cfg.set_property('view', '')

    dlg, ctx = mod.build_dialog(cfg, img, layer, 96, 72)
    ck(dlg is not None, 'build_dialog returned None')
    ck(isinstance(ctx, dict) and len(ctx['xy']) > 0,
       'dialog context has no projected points')

    # 控件都要在。画布是嵌在 Box → Frame 里的，所以要递归找。
    def find(widget, kind):
        if isinstance(widget, kind):
            return widget
        if hasattr(widget, 'get_children'):
            for c in widget.get_children():
                got = find(c, kind)
                if got is not None:
                    return got
        return None

    area = find(dlg, Gtk.DrawingArea)
    ck(area is not None, 'drawing area missing from the dialog')
    want = mod.fit_canvas(*mod._screen_size())
    ck(area.get_size_request() == (want, want),
       'drawing area size request is %r, expected %d (fit_canvas)'
       % (area.get_size_request(), want))
    ck(want >= 380, 'canvas must stay usable on small screens, got %d' % want)
    ck(mod.fit_canvas(1366, 768) < mod.CANVAS,
       'a 1366x768 screen must shrink the canvas, else the window overflows')

    # 滚轮/拖拽靠 add_events 申请的事件掩码，少一个手势就是哑的。
    mask = area.get_events()
    for name, bit in (('BUTTON_PRESS_MASK', Gdk.EventMask.BUTTON_PRESS_MASK),
                      ('BUTTON_RELEASE_MASK',
                       Gdk.EventMask.BUTTON_RELEASE_MASK),
                      ('POINTER_MOTION_MASK',
                       Gdk.EventMask.POINTER_MOTION_MASK),
                      ('SCROLL_MASK', Gdk.EventMask.SCROLL_MASK)):
        ck(bool(mask & bit), 'drawing area did not request %s' % name)

    # 两个按钮：取消 / 插入为图层。
    ck(dlg.get_widget_for_response(Gtk.ResponseType.OK) is not None,
       'missing the Insert as Layer button')
    ck(dlg.get_widget_for_response(Gtk.ResponseType.CANCEL) is not None,
       'missing the Cancel button')

    # 内容区必须已经 show_all 过。Gtk.Dialog.run() 只 show 窗口，GTK3 不会递归
    # 显示子控件 —— 漏了这一句，用户看到的就是一个只剩两条按钮的空壳对话框
    # （真机上就是这么报的）。这里不调用任何 show，直接查 visible 标志。
    ck(dlg.get_content_area().get_visible(),
       'dialog content area is not visible')
    ck(area.get_visible(), 'drawing area is not visible - the dialog will '
                           'collapse to the button row only')
    chain = []
    w = area
    while w is not None and w is not dlg:
        chain.append(w)
        w = w.get_parent()
    ck(all(x.get_visible() for x in chain),
       'some ancestor of the canvas is still hidden: %r'
       % [type(x).__name__ for x in chain if not x.get_visible()])
    ck(dlg.get_preferred_size()[1].height >= want,
       'dialog reports a preferred height of %d, smaller than the canvas %d'
       % (dlg.get_preferred_size()[1].height, want))

    # 首帧已经画进 surface：非空且不是纯底色（说明点云/色域至少有一层画上了）。
    rgba = mod.render_surface(ctx, 200)
    ck(len(rgba) == 200 * 200 * 4, 'render_surface returned wrong size')
    ck(len(set(rgba[i:i + 4] for i in range(0, len(rgba), 4))) > 8,
       'first frame looks blank (only the background colour)')

    print('DIALOG-CHECK OK %d assertions' % PASS[0])
    return 0


# 不要 sys.exit()：这个脚本是 exec 进 python-eval 插件里跑的，退出会把插件
# 本身干掉，GIMP 会报 "Plug-in crashed" 并中断后续批处理。断言失败靠异常冒泡
# 就够了，GIMP 同样会把它显示出来。
main()
