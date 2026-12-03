#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""环形色板的端到端检查 —— 在 GIMP 里跑，不开界面：

    "D:/fastsoftware/GIMP 3/bin/gimp-console-3.2.exe" -i \
        --batch-interpreter=python-fu-eval \
        -b "exec(open(r'.../tools/check_ring_palette_gimp.py').read())" \
        -b "Gimp.quit()"

验四件事：
  1. 过程注册上了（GIMP 真的从 plug-ins/ 里发现了它）
  2. 非交互调用能在图上多出一张色系图层，尺寸对得上
  3. 图层里的像素**真的**等于配色算出来的颜色（旋转、浓淡都要跟得上）
  4. 色系能塞进 GIMP 前景/背景色并原样读回来

第 3 条是重点：配色数学在 ring_math 里测，这里测的是「从数学到像素」这条路
—— 中间隔着 buffer 写入、行列换算、R'G'B' 编码三道坎。

不要在这里 new Gimp.PlugIn —— 那会让 GIMP abort，只能查 PDB。
"""

import math
import os
import sys

import gi

gi.require_version('Gimp', '3.0')
gi.require_version('Gegl', '0.4')
from gi.repository import Gimp, Gegl     # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))


def _plugin_root():
    """找到已安装的 plug-ins 目录（python-fu-eval 里 __file__ 不可信）。"""
    cands = []
    env = os.environ.get('LB_RING_ROOT')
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

import ring_math as RM                   # noqa: E402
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
    proc = Gimp.get_pdb().lookup_procedure('lb-plugin-ring-palette')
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


BAKE_CELL = 76
BAKE_GAP = 6
BAKE_COLS = 6


def cell_centre(index):
    col = index % BAKE_COLS
    row = index // BAKE_COLS
    return (col * BAKE_CELL + col * BAKE_GAP + BAKE_CELL // 2,
            row * BAKE_CELL + row * BAKE_GAP + BAKE_CELL // 2)


def check_registered():
    ck(Gimp.get_pdb().lookup_procedure('lb-plugin-ring-palette') is not None,
       'lb-plugin-ring-palette 不在 PDB 里 —— 插件没被 GIMP 从 '
       'plug-ins/ring-palette 里捡起来')


def check_bake():
    img, layer = new_image()
    Gimp.context_set_foreground(Gegl.Color.new('#3E6B8A'))
    before = len(img.get_layers())

    res = run_proc(img, layer, mode='macaron', count=12, from_foreground=True)
    ck(res.index(0) == Gimp.PDBStatusType.SUCCESS, 'run 失败: %r' % (res,))
    ck(len(img.get_layers()) == before + 1,
       '应多出一层，实得 %d' % len(img.get_layers()))

    top = img.get_layers()[0]
    fam = RM.build((62, 107, 138), 'macaron', 12)
    cols = min(BAKE_COLS, len(fam))
    rows = int(math.ceil(len(fam) / float(cols)))
    w = cols * BAKE_CELL + (cols - 1) * BAKE_GAP
    h = rows * BAKE_CELL + (rows - 1) * BAKE_GAP
    ck((top.get_width(), top.get_height()) == (w, h),
       '图层尺寸应为 %dx%d，实得 %dx%d'
       % (w, h, top.get_width(), top.get_height()))

    for idx in (0, 3, 7, 11):
        x, y = cell_centre(idx)
        got = pixel(top, x, y)
        want = tuple(fam[idx]['rgb']) + (255,)
        ck(got == want,
           '第 %d 格像素应为 %s，实得 %s（%s）'
           % (idx, want, got, fam[idx]['hex']))

    # 格子缝必须是底色
    gap = pixel(top, BAKE_CELL + 2, BAKE_CELL // 2)
    ck(gap[3] == 255, '缝隙应不透明')
    ck(gap[:3] == (26, 28, 32), '缝隙应是深灰底，实得 %s' % (gap[:3],))

    buf = top.get_buffer().get(Gegl.Rectangle.new(0, 0, w, h), 1.0,
                               "R'G'B'A u8", Gegl.AbyssPolicy.NONE)
    raw = bytes(bytearray(buf))
    ck(len(raw) == w * h * 4, 'buffer 大小不对')
    ck(any(raw[i] for i in range(0, len(raw), 4)), '图层是空的')


def check_rotation():
    """旋转必须真的把颜色改掉，而且改的方向是对的。"""
    img, layer = new_image()
    run_proc(img, layer, mode='macaron', count=12, from_foreground=False,
             base=Gegl.Color.new('#3E6B8A'), rot=0.0)
    top0 = img.get_layers()[0]
    x, y = cell_centre(2)
    p0 = pixel(top0, x, y)[:3]

    img2, layer2 = new_image()
    run_proc(img2, layer2, mode='macaron', count=12, from_foreground=False,
             base=Gegl.Color.new('#3E6B8A'), rot=90.0)
    top1 = img2.get_layers()[0]
    p1 = pixel(top1, x, y)[:3]

    ck(p0 != p1, '旋转 90° 后第 3 格颜色没变 —— rot 没接上')

    fam = RM.build((62, 107, 138), 'macaron', 12, rot=90.0)
    ck(p1 == tuple(fam[2]['rgb']),
       '旋转后第 3 格应为 %s，实得 %s' % (fam[2]['hex'], p1))

    # 色相确实转了 90°：用 Lab 反算，别只看 RGB 变了
    lab0 = PM.lab_of(p0)
    lab1 = PM.lab_of(p1)
    h0 = math.degrees(math.atan2(lab0[2], lab0[1])) % 360.0
    h1 = math.degrees(math.atan2(lab1[2], lab1[1])) % 360.0
    d = abs(((h1 - h0) % 360.0) - 90.0)
    ck(d < 8.0, '旋转后色相应偏移 90°（实得 %.1f°）' % (((h1 - h0) % 360.0)))


def check_modes():
    """换模式 / 换浓淡，像素要跟着变。"""
    img, layer = new_image()
    run_proc(img, layer, mode='morandi', count=12, from_foreground=False,
             base=Gegl.Color.new('#3E6B8A'))
    top = img.get_layers()[0]
    fam = RM.build((62, 107, 138), 'morandi', 12)
    x, y = cell_centre(4)
    ck(pixel(top, x, y)[:3] == tuple(fam[4]['rgb']),
       '莫兰迪第 5 格颜色不对')

    img2, layer2 = new_image()
    run_proc(img2, layer2, mode='macaron', count=12, from_foreground=False,
             base=Gegl.Color.new('#3E6B8A'), chroma=0.6)
    top2 = img2.get_layers()[0]
    fam2 = RM.build((62, 107, 138), 'macaron', 12, chroma=0.6)
    ck(pixel(top2, x, y)[:3] == tuple(fam2[4]['rgb']),
       '浓淡 0.6 时第 5 格颜色不对')
    full = RM.build((62, 107, 138), 'macaron', 12, chroma=1.0)
    ck(fam2[4]['chroma'] < full[4]['chroma'] - 3.0,
       '浓淡 0.6 应明显更灰（%.1f vs %.1f）'
       % (fam2[4]['chroma'], full[4]['chroma']))


def check_context_roundtrip():
    import importlib.util
    path = os.path.join(PLUGIN_ROOT, 'ring-palette', 'ring-palette.py')
    spec = importlib.util.spec_from_file_location('lb_ring_palette', path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)

    fam = RM.build((62, 107, 138), 'macaron', 12)
    for idx in (0, 5, 11):
        mod.set_context_colour(fam[idx]['rgb'], 'fg')
        got = mod.current_foreground_rgb8()
        ck(got == tuple(fam[idx]['rgb']),
           '前景色应为 %s，读回 %s' % (fam[idx]['hex'], got))

    mod.set_context_colour(fam[3]['rgb'], 'bg')
    got = mod.colour_rgb8(Gimp.context_get_background())
    ck(got == tuple(fam[3]['rgb']),
       '背景色应为 %s，读回 %s' % (fam[3]['hex'], got))

    ck(mod.RING_LIGHT > 50.0, '环面明度应是一个中明度常量')

def _module():
    """把已装插件当普通模块拉进来（不去 new Gimp.PlugIn，那会 abort）。"""
    import importlib.util
    path = os.path.join(PLUGIN_ROOT, 'ring-palette', 'ring-palette.py')
    spec = importlib.util.spec_from_file_location('lb_ring_palette_ui', path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _widgets(widget, cls, out):
    from gi.repository import Gtk
    if isinstance(widget, cls):
        out.append(widget)
    if isinstance(widget, Gtk.Container):
        for ch in widget.get_children():
            _widgets(ch, cls, out)
    return out


def _mean_lch(family):
    ls = [PM.lch_of(it['rgb'])[0] for it in family]
    cs = [PM.lch_of(it['rgb'])[1] for it in family]
    return sum(ls) / len(ls), sum(cs) / len(cs)


def check_panel_sliders():
    """两根滑杆：明度、饱和度。环管色相，这两根管另外两轴。

    这里测的是**接线**：滑块动 → state 动 → 整套颜色重算 → 滑块被写回来。
    配色本身在 check_ring_palette.py 里测，不重复。

    断言放在 _slider_asserts() 里、外面套 try/finally 销毁窗口：断言失败时如果
    窗口还活着，python-fu 会直接 fatal（GIMP 报 "Plug-in crashed"），失败原因
    就被当成崩溃了，看不出是哪条断言。
    """
    mod = _module()
    win = mod.build_panel((62, 107, 138), 'macaron', 12)
    try:
        _slider_asserts(mod, win)
    finally:
        win.destroy()


def _slider_asserts(mod, win):
    gi.require_version('Gtk', '3.0')
    from gi.repository import Gtk

    state = mod._PANEL['state']
    scales = _widgets(win, Gtk.Scale, [])
    ck(len(scales) == 2,
       '面板该有两根滑杆（明度 / 饱和度），实际 %d 根' % len(scales))
    light, sat = scales

    ck(abs(light.get_value() - 0.0) < 1e-6, '明度滑块初值应为 0（不偏移）')
    ck(abs(sat.get_value() - 1.0) < 1e-6, '饱和度滑块初值应为 ×1.00')
    ck(abs(light.get_adjustment().get_lower() - mod.LIGHT_MIN) < 1e-6 and
       abs(light.get_adjustment().get_upper() - mod.LIGHT_MAX) < 1e-6,
       '明度滑块的行程应与 LIGHT_MIN/LIGHT_MAX 一致')
    ck(abs(sat.get_adjustment().get_lower() - mod.CHROMA_MIN) < 1e-6 and
       abs(sat.get_adjustment().get_upper() - mod.CHROMA_MAX) < 1e-6,
       '饱和度滑块的行程应与 CHROMA_MIN/CHROMA_MAX 一致')

    l0, c0 = _mean_lch(state['family'])

    light.set_value(18.0)
    l1, _c1 = _mean_lch(state['family'])
    ck(abs(state['light_shift'] - 18.0) < 1e-6,
       '拖明度滑块应写进 state，实际 %.2f' % state['light_shift'])
    ck(l1 > l0 + 4.0,
       '明度 +18 后整套颜色应变亮（%.1f → %.1f）' % (l0, l1))

    light.set_value(mod.LIGHT_MIN - 5.0)     # 越界由滑块自己夹住
    ck(state['light_shift'] >= mod.LIGHT_MIN - 1e-6,
       '明度滑块不该给出低于下限的值')
    light.set_value(0.0)

    sat.set_value(0.60)
    _l2, c2 = _mean_lch(state['family'])
    ck(abs(state['chroma'] - 0.60) < 1e-6, '拖饱和度滑块应写进 state')
    ck(c2 < c0 * 0.8,
       '饱和度 ×0.60 后整套颜色应明显更灰（%.1f → %.1f）' % (c0, c2))

    # 先把两根滑杆都拖离原位，再点复位 —— 否则「滑块回到 0 / ×1.00」这条
    # 断言本来就是真的（它们没动过），等于什么都没验。
    light.set_value(20.0)
    for btn in _widgets(win, Gtk.Button, []):
        if btn.get_label() == '复位':
            btn.clicked()
            break
    ck(abs(light.get_value()) < 1e-6 and abs(sat.get_value() - 1.0) < 1e-6,
       '复位后两根滑杆都应回到 0 / ×1.00（实际 %.1f / %.2f）'
       % (light.get_value(), sat.get_value()))
    ck(abs(state['light_shift']) < 1e-6 and abs(state['chroma'] - 1.0) < 1e-6,
       '复位后 state 也该回中')


def main():
    check_registered()
    check_bake()
    check_rotation()
    check_modes()
    check_context_roundtrip()
    check_panel_sliders()
    print('GIMP-CHECK OK  %d assertions' % _ok)


main()
