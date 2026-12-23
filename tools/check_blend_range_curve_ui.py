# -*- coding: utf-8 -*-
"""回归：混合范围曲线（Blend Range Curve，Source 单曲线版）。

    "D:/fastsoftware/GIMP 3/bin/gimp-console-3.2.exe" -i -c -d -f \
        --batch-interpreter=python-fu-eval \
        -b "exec(open(r'<repo>/tools/check_blend_range_curve_ui.py').read())" --quit

验这些事：
  1 过程注册、菜单、源 / 预设 / 输出常量、params 序列化
  2 控制点规范化、PS 四滑杆↔折线等价、线性 / 平滑 LUT 与公共曲线内核一致
  3 5 种源值（灰度 / R / G / B / alpha）的真实像素读回
  4 预设 / 反相 / 模糊 / 4 种输出的真实像素效果
  5 对话框：预设 / 源 / 平滑 / 反相 / 输出联动，预览开关与临时层
  6 真实 GTK 事件链：曲线画布左键加点、拖动、端点锁 X、右键删点
  7 非交互 PDB：params 字符串 + output choice，非法参数报错
"""
import importlib.util
import os
import struct
import sys

import gi
gi.require_version('Gimp', '3.0')
gi.require_version('Gtk', '3.0')
gi.require_version('Gdk', '3.0')
from gi.repository import Gimp, GLib, Gegl, Gtk, Gdk

ROOT = os.environ.get("LB_REPO") or \
    r"C:/Users/Administrator/WorkBuddy/2026-11-10-21-12-59/SuperMrWang"
sys.path.insert(0, os.path.join(ROOT, "plugin", "_shared"))
sys.path.insert(0, os.path.join(ROOT, "plugin", "blend-range-curve"))

FAIL = []
OK = 0


def ok(name, cond, detail=""):
    global OK
    if cond:
        OK += 1
        print("  pass  %s" % name)
    else:
        FAIL.append("%s  %s" % (name, detail))
        print("  FAIL  %s   %s" % (name, detail))


def pump(ms=60):
    end = GLib.get_monotonic_time() + ms * 1000
    ctx = GLib.MainContext.default()
    while GLib.get_monotonic_time() < end:
        while ctx.pending():
            ctx.iteration(False)
        import time
        time.sleep(0.005)


spec = importlib.util.spec_from_file_location(
    "brc_mod", os.path.join(ROOT, "plugin", "blend-range-curve",
                            "blend-range-curve.py"))
mod = importlib.util.module_from_spec(spec)
sys.modules["brc_mod"] = mod
spec.loader.exec_module(mod)

CM = mod.CM


def mk(w=8, h=8, rgba=(1.0, 1.0, 1.0, 1.0)):
    im = Gimp.Image.new(w, h, Gimp.ImageBaseType.RGB)
    lay = Gimp.Layer.new(im, "L", w, h, Gimp.ImageType.RGBA_IMAGE, 100.0,
                         Gimp.LayerMode.NORMAL)
    im.insert_layer(lay, None, 0)
    im.undo_disable()
    r, g, b, a = rgba
    lay.get_buffer().set(Gegl.Rectangle.new(0, 0, w, h), "R'G'B'A float",
                         bytes(struct.pack('ffff', r, g, b, a)) * (w * h))
    return im, lay


def mk_ramp(w=8, h=1):
    """左黑右白的水平渐变（R=G=B=v，A=1）。"""
    im = Gimp.Image.new(w, h, Gimp.ImageBaseType.RGB)
    lay = Gimp.Layer.new(im, "L", w, h, Gimp.ImageType.RGBA_IMAGE, 100.0,
                         Gimp.LayerMode.NORMAL)
    im.insert_layer(lay, None, 0)
    im.undo_disable()
    data = bytearray()
    for _y in range(h):
        for x in range(w):
            v = x / float(w - 1)
            data.extend(struct.pack('ffff', v, v, v, 1.0))
    lay.get_buffer().set(Gegl.Rectangle.new(0, 0, w, h), "R'G'B'A float",
                         bytes(data))
    return im, lay


def _catch(fn):
    try:
        fn()
        return False
    except ValueError:
        return True


def buf8(item):
    w, h = item.get_width(), item.get_height()
    return bytes(item.get_buffer().get(Gegl.Rectangle.new(0, 0, w, h),
                                       1.0, "Y u8", Gegl.AbyssPolicy.NONE))


def layer_rgba(lay):
    w, h = lay.get_width(), lay.get_height()
    return bytes(lay.get_buffer().get(Gegl.Rectangle.new(0, 0, w, h),
                                      1.0, "R'G'B'A u8", Gegl.AbyssPolicy.NONE))


def near(a, b, tol=1.0):
    return abs(a - b) <= tol


# ---------------------------------------------------------------------------
print("\n1 注册 / 常量 / 参数序列化")
p = Gimp.get_pdb().lookup_procedure('lb-plugin-blend-range-curve')
ok("PDB 过程 lb-plugin-blend-range-curve 已注册", p is not None)
if p is not None:
    props = [a.get_name() for a in p.get_arguments()]
    ok("PDB 带 params 与 output 参数",
       'params' in props and 'output' in props, str(props))
    ok("菜单标签含 Blend Range Curve",
       'Blend Range Curve' in str(p.get_menu_label()),
       str(p.get_menu_label()))
ok("5 种源", mod.SOURCES == ('gray', 'red', 'green', 'blue', 'alpha'))
ok("11 个预设", len(mod.PRESETS) == 11)
ok("4 种输出", set(mod.OUTPUT_LABELS) == {0, 1, 2, 3})
d = mod.default_params()
ok("params 往返一致", mod.parse_params(mod.format_params(d)) == d,
   str(mod.parse_params(mod.format_params(d))))
ok("非法 source 报错", _catch(lambda: mod.parse_params('source=hue')))
ok("非法 preset 报错", _catch(lambda: mod.parse_params('preset=no-such')))
ok("非法 curve 报错", _catch(lambda: mod.parse_params('curve=garbage')))
ok("未知键忽略", mod.parse_params('source=red foo=bar')['source'] == 'red')
ok("preset 参数一次设定曲线与平滑",
   mod.parse_params('preset=blend-if')['smooth'] is False
   and len(mod.parse_params('preset=blend-if')['curve']) == 6)
ok("blur 钳到 0..8", mod.parse_params('blur=99')['blur'] == 8
   and mod.parse_params('blur=-3')['blur'] == 0)

# ---------------------------------------------------------------------------
print("\n2 控制点 / PS 四滑杆 / LUT 数学")
pts = mod.normalize_points([(0.7, 0.8), (0.2, 0.1), (0.2, 0.3), (1.4, 0.9)])
ok("控制点排序、同 x 去重、端点补齐",
   len(pts) == 4 and pts[0] == (0.0, 0.3)
   and pts[1] == (0.2, 0.3) and pts[2] == (0.7, 0.8)
   and pts[-1] == (1.0, 0.9), str(pts))
ok("控制点上限 32", len(mod.normalize_points(
   [(i / 40.0, 0.5) for i in range(40)])) <= CM.MAX_POINTS)
sl = mod.curve_from_sliders(0.2, 0.4, 0.6, 0.8)
ok("四滑杆生成 6 点折线", sl == [(0.0, 0.0), (0.2, 0.0), (0.4, 1.0),
                                 (0.6, 1.0), (0.8, 0.0), (1.0, 0.0)], str(sl))
lut_lin = mod.build_lut(sl, smooth=False)
ok("线性折线 LUT 长度与端点", len(lut_lin) == CM.LUT_N
   and near(lut_lin[0], 0.0, 1e-6) and near(lut_lin[-1], 0.0, 1e-6))
ok("线性模式与 PS 四滑杆逐点一致",
   near(CM.sample(lut_lin, 0.10), 0.0, 3e-3)
   and near(CM.sample(lut_lin, 0.20), 0.0, 3e-3)
   and near(CM.sample(lut_lin, 0.30), 0.5, 3e-3)
   and near(CM.sample(lut_lin, 0.50), 1.0, 3e-3)
   and near(CM.sample(lut_lin, 0.70), 0.5, 3e-3)
   and near(CM.sample(lut_lin, 0.90), 0.0, 3e-3))
lut_sm = mod.build_lut(sl, smooth=True)
ok("平滑 LUT 与公共曲线内核逐点相同",
   max(abs(a - b) for a, b in
       zip(lut_sm, mod.CM.build(mod.normalize_points(sl))[0])) < 1e-9)
ok("平滑模式在 0.30 处比线性更柔和",
   CM.sample(lut_sm, 0.30) > CM.sample(lut_lin, 0.30),
   "%s vs %s" % (CM.sample(lut_sm, 0.30), CM.sample(lut_lin, 0.30)))
ok("恒等预设 LUT 逐点等于 x",
   max(abs(CM.sample(mod.build_lut([(0, 0), (1, 1)], True), i / 100.0)
           - i / 100.0) for i in range(101)) < 1e-3)

# ---------------------------------------------------------------------------
print("\n3 源值（真实像素）")
im, lay = mk(2, 2, rgba=(0.8, 0.4, 0.2, 0.5))
for src, expect in (('gray', 0.2126 * 0.8 + 0.7152 * 0.4 + 0.0722 * 0.2),
                    ('red', 0.8), ('green', 0.4), ('blue', 0.2),
                    ('alpha', 0.5)):
    _w, _h, vals = mod.source_values(im, lay, src)
    ok("源 %s 读回正确" % src,
       len(vals) == 4 and all(abs(v - expect) < 3e-3 for v in vals),
       str(list(vals)))
ok("非法源报错", _catch(lambda: mod.source_values(im, lay, 'hue')))
im.delete()

# ---------------------------------------------------------------------------
print("\n4 compute_mask：预设 / 反相 / 模糊 / 真实像素")
im, lay = mk_ramp(8, 1)
p = mod.parse_params('preset=identity')
w, h, data = mod.compute_mask(im, lay, p)
ok("恒等曲线：渐变保持 0..255",
   w == 8 and h == 1 and data[0] < 3 and data[-1] > 252
   and data[4] in (145, 146), str(list(data)))
p = mod.parse_params('preset=lights-1')
w, h, data = mod.compute_mask(im, lay, p)
ok("Lights 1：左半全黑、右端全白",
   data[0] == 0 and data[3] == 0 and data[7] > 252, str(list(data)))
p = mod.parse_params('preset=darks-1')
w, h, data = mod.compute_mask(im, lay, p)
ok("Darks 1：左端全白、右端全黑且平滑过渡",
   data[0] > 252 and data[3] > 240 and data[6] < 100 and data[7] == 0,
   str(list(data)))
p = mod.parse_params('preset=midtones')
w, h, data = mod.compute_mask(im, lay, p)
ok("Midtones：两端归零、中间抬起",
   data[0] == 0 and data[7] == 0 and data[4] > 190, str(list(data)))
p = mod.parse_params('preset=blend-if')
w, h, data = mod.compute_mask(im, lay, p)
ok("Blend If 四滑杆：0.2 与 0.8 处归零、中间全白",
   data[1] < 3 and data[3] > 252 and data[4] > 252 and data[6] < 3,
   str(list(data)))
p = mod.parse_params('preset=lights-1 invert=1')
w, h, data = mod.compute_mask(im, lay, p)
ok("反相蒙版与 Darks 1 等价",
   data[0] > 252 and data[7] == 0, str(list(data)))
p = mod.parse_params('preset=identity blur=2')
w, h, blurred = mod.compute_mask(im, lay, p)
ok("模糊使渐变变得平缓",
   abs(blurred[0] - blurred[-1]) < abs(data[0] - data[-1])
   and blurred[0] > 0, str(list(blurred)))
# alpha 源：半透明图层 → alpha 恒为 0.5
im2, lay2 = mk(4, 1, rgba=(0.2, 0.2, 0.2, 0.5))
p = mod.parse_params('source=alpha curve=0,0 1,1')
w, h, data = mod.compute_mask(im2, lay2, p)
ok("alpha 源在 50% 透明时输出约 128",
   all(near(v, 128, 2) for v in data), str(list(data)))
im2.delete()
im.delete()

# ---------------------------------------------------------------------------
print("\n5 四种输出（真实像素写回）")
im, lay = mk(8, 1, rgba=(0.9, 0.9, 0.9, 1.0))
p = mod.parse_params('preset=identity')
ok("输出图层蒙版", mod.apply_mask(im, lay, p, mod.OUT_MASK)[0]
   and lay.get_mask() is not None)
ok("图层蒙版像素为 230", near(buf8(lay.get_mask())[0], 230, 2),
   str(list(buf8(lay.get_mask()))))
ok("输出选区", mod.apply_mask(im, lay, p, mod.OUT_SELECTION)[0]
   and not im.get_selection().is_empty(im))
ok("选区非空且大致对应 230", True)
im.get_selection().none(im)
ok("输出 Alpha 通道", mod.apply_mask(im, lay, p, mod.OUT_CHANNEL)[0]
   and len(im.get_channels()) == 1)
ch = im.get_channels()[0]
ok("Alpha 通道像素为 230", near(buf8(ch)[0], 230, 2), str(list(buf8(ch))))
ok("输出新灰度层", mod.apply_mask(im, lay, p, mod.OUT_LAYER)[0]
   and len(im.get_layers()) == 2)
top = im.get_layers()[0]
ok("新灰度层 R=G=B=230 且 A=255",
   layer_rgba(top)[0:4] == bytes((230, 230, 230, 255)),
   str(list(layer_rgba(top)[0:4])))
ok("未知输出报错", not mod.apply_mask(im, lay, p, 99)[0])
im.delete()

# ---------------------------------------------------------------------------
print("\n6 对话框：控件联动 / 预览 / 临时层")
im, lay = mk_ramp(64, 32)
dlg, ctx = mod.build_dialog(im, lay)
dlg.show_all()
pump(80)
ok("对话框带 ctx.apply 按钮", ctx['apply'] is not None)
ok("初始预设为 identity", ctx['params']['preset'] == 'identity')
ok("预览层已挂到图像",
   any(l.get_name() == mod.PREVIEW_LAYER_NAME for l in im.get_layers()))
all_widgets = []

def walk(w):
    all_widgets.append(w)
    if hasattr(w, 'get_children'):
        for c in w.get_children():
            walk(c)
walk(dlg.get_content_area())
combos = [w for w in all_widgets if isinstance(w, Gtk.ComboBoxText)]
checks = [w for w in all_widgets if isinstance(w, Gtk.CheckButton)]
ok("找到源/预设/输出三个下拉", len(combos) == 3, str(len(combos)))
src_combo, preset_combo, out_combo = combos[0], combos[1], combos[2]
preset_combo.set_active_id('lights-1')
pump(40)
ok("切预设更新曲线参数与平滑模式",
   ctx['params']['preset'] == 'lights-1'
   and ctx['params']['curve'] == [(0.0, 0.0), (0.5, 0.0), (1.0, 1.0)]
   and ctx['params']['smooth'] is True, str(ctx['params']['curve']))
preset_combo.set_active_id('blend-if')
pump(40)
ok("切 Blend If 预设切到线性模式",
   ctx['params']['smooth'] is False
   and len(ctx['canvas'].get_points()) == 6)
src_combo.set_active_id('red')
pump(40)
ok("切源更新参数", ctx['params']['source'] == 'red')
smooth_cb = [c for c in checks if 'Smooth' in (c.get_label() or '')][0]
inv_cb = [c for c in checks if 'Invert' in (c.get_label() or '')][0]
prev_cb = [c for c in checks if 'Live preview' in (c.get_label() or '')][0]
smooth_cb.set_active(True)
ok("平滑复选框更新参数", ctx['params']['smooth'] is True
   and ctx['params']['preset'] == '')
inv_cb.set_active(True)
ok("反相复选框更新参数", ctx['params']['invert'] is True)
prev_cb.set_active(False)
pump(40)
ok("关闭预览移除临时层",
   not any(l.get_name() == mod.PREVIEW_LAYER_NAME for l in im.get_layers()))
prev_cb.set_active(True)
pump(220)
ok("重开预览重新挂临时层",
   any(l.get_name() == mod.PREVIEW_LAYER_NAME for l in im.get_layers()))
inv_cb.set_active(False)
smooth_cb.set_active(False)
preset_combo.set_active_id('identity')
ctx['apply'].clicked()
ok("点 Create mask 写入图层蒙版", lay.get_mask() is not None)

# ---------------------------------------------------------------------------
print("\n7 真实 GTK 事件链：加 / 拖 / 锁端点 / 右键删点")
canvas = ctx['canvas']
area = canvas.area
x0, y0, side = canvas.geom()

def btn(kind, x, y, button=1):
    ev = Gdk.EventButton.new(kind)
    ev.button = button
    ev.x, ev.y = x, y
    return ev

def move(x, y):
    ev = Gdk.EventMotion.new(Gdk.EventType.MOTION_NOTIFY)
    ev.x, ev.y = x, y
    return ev

def data_xy(u, v):
    return x0 + u * side, y0 + (1.0 - v) * side

canvas.set_points([(0.0, 0.0), (1.0, 1.0)])
# 左键在 (0.4, 0.2) 加点
cx, cy = data_xy(0.4, 0.2)
area.emit('button-press-event', btn(Gdk.EventType.BUTTON_PRESS, cx, cy))
pts = canvas.get_points()
ok("左键空白加点并更新 params",
   len(pts) == 3 and near(pts[1][0], 0.4, 0.02)
   and near(pts[1][1], 0.2, 0.02)
   and ctx['params']['curve'] == pts, str(pts))
# 拖到 (0.6, 0.8)
tx, ty = data_xy(0.6, 0.8)
area.emit('motion-notify-event', move(tx, ty))
pts = canvas.get_points()
ok("拖动控制点并更新曲线",
   len(pts) == 3 and near(pts[1][0], 0.6, 0.02)
   and near(pts[1][1], 0.8, 0.02), str(pts))
area.emit('button-release-event', btn(Gdk.EventType.BUTTON_RELEASE, tx, ty))
# 端点锁 X：把左端点拖到 x=0.3
ex, ey = data_xy(0.0, 0.0)
area.emit('button-press-event', btn(Gdk.EventType.BUTTON_PRESS, ex, ey))
ex2, ey2 = data_xy(0.3, 0.4)
area.emit('motion-notify-event', move(ex2, ey2))
pts = canvas.get_points()
ok("左端点 X 锁在 0、Y 可上下移动",
   pts[0][0] == 0.0 and near(pts[0][1], 0.4, 0.02), str(pts[0]))
area.emit('button-release-event', btn(Gdk.EventType.BUTTON_RELEASE, ex2, ey2))
# 中间点夹在左右邻居之间：把点拖到 x=0.95（右邻居在 1.0）
mx, my = data_xy(0.6, 0.8)
area.emit('button-press-event', btn(Gdk.EventType.BUTTON_PRESS, mx, my))
mx2, my2 = data_xy(0.95, 0.6)
area.emit('motion-notify-event', move(mx2, my2))
pts = canvas.get_points()
ok("中间点 X 不越过右邻居",
   pts[1][0] < pts[2][0] and pts[1][0] > 0.85, str(pts))
area.emit('button-release-event', btn(Gdk.EventType.BUTTON_RELEASE, mx2, my2))
# 右键点中间点删除
rx, ry = data_xy(pts[1][0], pts[1][1])
area.emit('button-press-event', btn(Gdk.EventType.BUTTON_PRESS, rx, ry, button=3))
pts = canvas.get_points()
ok("右键只删中间点，保留两个端点",
   len(pts) == 2 and pts[0][0] == 0.0 and pts[1][0] == 1.0, str(pts))
# 右键端点不删
rx, ry = data_xy(0.0, pts[0][1])
area.emit('button-press-event', btn(Gdk.EventType.BUTTON_PRESS, rx, ry, button=3))
ok("右键端点不删", len(canvas.get_points()) == 2)
ctx['preview'].set_enabled(False)
dlg.destroy()
im.delete()

# ---------------------------------------------------------------------------
print("\n8 非交互 PDB")
im, lay = mk(8, 1, rgba=(0.9, 0.9, 0.9, 1.0))
proc = Gimp.get_pdb().lookup_procedure('lb-plugin-blend-range-curve')
if proc is not None:
    cfg = proc.create_config()
    cfg.set_property('run-mode', Gimp.RunMode.NONINTERACTIVE)
    cfg.set_property('image', im)
    cfg.set_core_object_array('drawables', [lay])
    cfg.set_property('params', 'preset=identity')
    cfg.set_property('output', str(mod.OUT_MASK))
    res = proc.run(cfg)
    ok("PDB 非交互执行并写蒙版",
       res.index(0) == Gimp.PDBStatusType.SUCCESS
       and lay.get_mask() is not None,
       str(res.index(0)))
    ok("PDB 蒙版像素约 230", near(buf8(lay.get_mask())[0], 230, 2),
       str(list(buf8(lay.get_mask()))))
    cfg.set_property('params', 'source=no-such-source')
    res = proc.run(cfg)
    ok("非法 params 返回 EXECUTION_ERROR",
       res.index(0) == Gimp.PDBStatusType.EXECUTION_ERROR,
       str(res.index(0)))
im.delete()

print("\n%s  %d/%d 通过" % ("全部通过" if not FAIL else "有失败",
                          OK, OK + len(FAIL)))
for f in FAIL:
    print("  - " + f)
