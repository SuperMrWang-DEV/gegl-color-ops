# -*- coding: utf-8 -*-
"""回归：像素值蒙版（水漫金山 / 水位法，TK9 风格 UI）。

    "D:/fastsoftware/GIMP 3/bin/gimp-console-3.2.exe" -i -c -d -f \
        --batch-interpreter=python-fu-eval \
        -b "exec(open(r'<repo>/tools/check_pixel_value_mask_ui.py').read())" --quit

验这些事：
  1 过程注册、菜单、8 种源、6 种组合、4 种输出、12 个预设
  2 源值：纯白 / 纯黑 / 纯红 / 半透明 alpha 的明度、通道、色相、饱和度、自然饱和度
  3 曲线：ramp / band / invert / soft / gain / gamma / blur 的数值行为
  4 组合：add / subtract / intersect / union / difference
  5 输出：图层蒙版、选区、Alpha 通道、新灰度层，像素值写回正确
  6 对话框：按钮 / 滑块 / 预设联动 / 预览开关 / 画布临时层
  7 非交互 PDB：params 字符串 + output choice，非法参数报错
"""
import importlib.util
import os
import sys

import gi
gi.require_version('Gimp', '3.0')
gi.require_version('Gtk', '3.0')
from gi.repository import Gimp, GLib, Gegl, Gtk

ROOT = os.environ.get("LB_REPO") or \
    r"C:/Users/Administrator/WorkBuddy/2026-11-10-21-12-59/SuperMrWang"
sys.path.insert(0, os.path.join(ROOT, "plugin", "_shared"))
sys.path.insert(0, os.path.join(ROOT, "plugin", "pixel-value-mask"))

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
    "pvm_mod", os.path.join(ROOT, "plugin", "pixel-value-mask",
                            "pixel-value-mask.py"))
mod = importlib.util.module_from_spec(spec)
sys.modules["pvm_mod"] = mod
spec.loader.exec_module(mod)


def mk(w=8, h=8, rgba=(1.0, 1.0, 1.0, 1.0)):
    im = Gimp.Image.new(w, h, Gimp.ImageBaseType.RGB)
    lay = Gimp.Layer.new(im, "L", w, h, Gimp.ImageType.RGBA_IMAGE, 100.0,
                         Gimp.LayerMode.NORMAL)
    im.insert_layer(lay, None, 0)
    im.undo_disable()
    r, g, b, a = rgba
    lay.get_buffer().set(Gegl.Rectangle.new(0, 0, w, h), "R'G'B'A float",
                         bytes(bytearray(__import__('struct').pack(
                             'ffff', r, g, b, a)) * (w * h)))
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


# ---------------------------------------------------------------------------
print("\n1 注册 / 常量 / 参数序列化")
p = Gimp.get_pdb().lookup_procedure('lb-plugin-pixel-value-mask')
ok("PDB 过程 lb-plugin-pixel-value-mask 已注册", p is not None)
if p is not None:
    props = [a.get_name() for a in p.get_arguments()]
    ok("PDB 带 params 与 output 参数",
       'params' in props and 'output' in props, str(props))
    ok("菜单标签含 Pixel Value Masks",
       'Pixel Value Masks' in str(p.get_menu_label()),
       str(p.get_menu_label()))
ok("8 种源", len(mod.SOURCES) == 8 and len(set(mod.SOURCES)) == 8)
ok("6 种组合", len(mod.COMBINES) == 6)
ok("12 个预设", len(mod.PRESETS) == 12)
ok("4 种输出", set(mod.OUTPUT_LABELS) == {0, 1, 2, 3})
d = mod.default_params()
ok("params 往返一致", mod.parse_params(mod.format_params(d)) == d,
   mod.format_params(d))
ok("非法 source 报错",
   _catch(lambda: mod.parse_params('source=no-such')))


# ---------------------------------------------------------------------------
print("\n2 源值计算")
im, lay = mk(rgba=(1.0, 1.0, 1.0, 1.0))
for s in mod.SOURCES:
    w, h, vals = mod.source_values(im, lay, s)
    expect = 1.0 if s in ('luminosity', 'red', 'green', 'blue', 'alpha') else 0.0
    ok("纯白 %s = %.1f" % (s, expect),
       (w, h) == (8, 8) and all(abs(v - expect) < 1e-3 for v in vals),
       "%.3f" % vals[0])
im.delete()

im, lay = mk(rgba=(1.0, 0.0, 0.0, 0.5))
_w, _h, lum = mod.source_values(im, lay, 'luminosity')
_w, _h, red = mod.source_values(im, lay, 'red')
_w, _h, green = mod.source_values(im, lay, 'green')
_w, _h, hue = mod.source_values(im, lay, 'hue')
_w, _h, sat = mod.source_values(im, lay, 'saturation')
_w, _h, vib = mod.source_values(im, lay, 'vibrance')
_w, _h, alp = mod.source_values(im, lay, 'alpha')
ok("纯红明度 ≈ 0.2126", abs(lum[0] - 0.2126) < 1e-3, str(lum[0]))
ok("纯红 R=1 G=0", abs(red[0] - 1) < 1e-3 and abs(green[0]) < 1e-3)
ok("纯红色相 = 0", abs(hue[0]) < 1e-3, str(hue[0]))
ok("纯红饱和度 = 1", abs(sat[0] - 1) < 1e-3, str(sat[0]))
ok("纯红自然饱和度 = 1", abs(vib[0] - 1) < 1e-3, str(vib[0]))
ok("alpha = 0.5（浮点读回有 8 位量化）", abs(alp[0] - 0.5) < 0.01, str(alp[0]))
im.delete()

im, lay = mk(rgba=(0.5, 0.5, 0.0, 1.0))
_w, _h, sat50 = mod.source_values(im, lay, 'saturation')
_w, _h, vib50 = mod.source_values(im, lay, 'vibrance')
ok("自然饱和度抬高低饱和：sat=1 → vib=1",
   abs(sat50[0] - 1.0) < 1e-3 and abs(vib50[0] - 1.0) < 1e-3)
im.delete()

# ---------------------------------------------------------------------------
print("\n3 曲线与修改")
ok("ramp 0..1 线性", abs(mod.range_curve(0.5, 'ramp', 0, 1, 0) - 0.5) < 1e-6)
ok("ramp 0.5..1 灰度 0.25 → 0",
   mod.range_curve(0.25, 'ramp', 0.5, 1.0, 0) == 0.0)
ok("ramp 0.5..1 灰度 0.75 → 0.5",
   abs(mod.range_curve(0.75, 'ramp', 0.5, 1.0, 0) - 0.5) < 1e-6)
ok("invert 反相", abs(mod.range_curve(0.75, 'ramp', 0.5, 1.0, 0, True) - 0.5) < 1e-6)
ok("band 中点 = 1",
   abs(mod.range_curve(0.5, 'band', 0.25, 0.75, 0) - 1.0) < 1e-6)
ok("band 两端 = 0",
   mod.range_curve(0.25, 'band', 0.25, 0.75, 0) == 0.0
   and mod.range_curve(0.75, 'band', 0.25, 0.75, 0) == 0.0)
ok("soft 自羽化 S 曲线压暗部抬亮部",
   mod.range_curve(0.25, 'ramp', 0, 1, 0.8) < 0.25
   and mod.range_curve(0.75, 'ramp', 0, 1, 0.8) > 0.75)

im, lay = mk(rgba=(0.5, 0.5, 0.5, 1.0))
p = mod.default_params()
_w, _h, m = mod.compute_mask(im, lay, p)
ok("50% 灰 full 预设 → 128", abs(m[0] - 128) <= 1, str(m[0]))
p2 = mod.default_params()
p2.update(black=0.5, white=1.0)
_w, _h, m2 = mod.compute_mask(im, lay, p2)
ok("Lights 1 对 50% 灰 → 0", m2[0] <= 2, str(m2[0]))
p3 = mod.default_params()
p3.update(black=0.0, white=0.5, invert=True)
_w, _h, m3 = mod.compute_mask(im, lay, p3)
ok("Darks 3 对 50% 灰 → 0", m3[0] == 0, str(m3[0]))
p4 = mod.default_params()
p4.update(invert=True)
_w, _h, m4 = mod.compute_mask(im, lay, p4)
ok("反相 50% 灰 → 128", abs(m4[0] - 128) <= 1, str(m4[0]))
p5 = mod.default_params()
p5.update(gain=2.0)
_w, _h, m5 = mod.compute_mask(im, lay, p5)
ok("strength 2.0 保持 0.5 中心", abs(m5[0] - 128) <= 1, str(m5[0]))
im.delete()

# ---------------------------------------------------------------------------
print("\n4 组合计算器")
im, lay = mk(rgba=(1.0, 0.0, 0.0, 1.0))
pa = mod.default_params()
pa.update(source='red')            # A=1
pb = mod.default_params()
pb.update(source='green')          # B=0
for op, expect in (('none', 255), ('add', 255), ('subtract', 255),
                   ('intersect', 0), ('union', 255), ('difference', 255)):
    q = dict(pa)
    q.update(combo=op, b_source='green')
    _w, _h, m = mod.compute_mask(im, lay, q)
    ok("组合 %s (A=1,B=0) → %d" % (op, expect), m[0] == expect, str(m[0]))
pa.update(source='red', combo='intersect', b_source='red')
_w, _h, m = mod.compute_mask(im, lay, pa)
ok("组合 intersect (A=1,B=1) → 255", m[0] == 255, str(m[0]))
im.delete()

# ---------------------------------------------------------------------------
print("\n5 四种输出")
im, lay = mk(rgba=(0.5, 0.5, 0.5, 1.0))
p = mod.default_params()
ok("输出图层蒙版", mod.run_apply(im, lay, p, mod.OUT_MASK)[0]
   and lay.get_mask() is not None)
ok("蒙版像素写回 128", abs(buf8(lay.get_mask())[0] - 128) <= 1,
   str(buf8(lay.get_mask())[0]))
ok("重复输出覆盖已有蒙版", mod.run_apply(im, lay, p, mod.OUT_MASK)[0])
p_inv = mod.default_params()
p_inv['invert'] = True
ok("覆盖为新值成功", mod.run_apply(im, lay, p_inv, mod.OUT_MASK)[0])
Gimp.Selection.none(im)
ok("输出选区", mod.run_apply(im, lay, p, mod.OUT_SELECTION)[0]
   and not im.get_selection().is_empty(im))
ok("输出 Alpha 通道：数量 +1",
   mod.run_apply(im, lay, p, mod.OUT_CHANNEL)[0]
   and len(im.get_channels()) == 1)
ok("通道像素写回 128", abs(buf8(im.get_channels()[0])[0] - 128) <= 1,
   str(buf8(im.get_channels()[0])[0]))
nlay = len(im.get_layers())
ok("输出新灰度层：数量 +1",
   mod.run_apply(im, lay, p, mod.OUT_LAYER)[0]
   and len(im.get_layers()) == nlay + 1)
nl = im.get_layers()[0]
rgba = layer_rgba(nl)
ok("新灰度层 R=G=B=128", rgba[:3] == bytes([128, 128, 128]),
   str(list(rgba[:4])))
ok("未知输出报错", not mod.run_apply(im, lay, p, 99)[0])
im.delete()

# ---------------------------------------------------------------------------
print("\n6 对话框 / 控件 / 预览")
im, lay = mk(16, 16, rgba=(0.5, 0.5, 0.5, 1.0))
dlg, ctx = mod.build_dialog(im, lay)
dlg.show_all()
pump(120)
ok("按钮存在", isinstance(ctx['apply_button'], Gtk.Button))
ok("输出下拉有 4 项", len(ctx['output_combo'].get_model()) == 4)
ok("源下拉有 8 项", len(ctx['source_combo'].get_model()) == 8)
ok("预设下拉有 13 项（含 Custom）",
   len(ctx['preset_combo'].get_model()) == 13)
ok("滑块齐全", set(ctx['sliders']) == {'black', 'white', 'soft',
                                     'gain', 'gamma', 'blur'})
ok("两个预览缩略图", set(ctx['preview'].thumbs) == {'src', 'mask'})
ctx['preset_combo'].set_active_id('shadows')
pump(40)
ok("选 Shadows 预设更新参数", ctx['params']['invert'] is True
   and abs(ctx['params']['white'] - 0.5) < 1e-3, str(ctx['params']))
ok("滑块不会误清预设", ctx['preset_combo'].get_active_id() == 'shadows')
ctx['source_combo'].set_active_id('red')
pump(40)
ok("切换源更新参数", ctx['params']['source'] == 'red')
ctx['preview'].refresh_now()
pump(40)
ok("预览临时层已创建", ctx['preview'].layer is not None
   and ctx['preview'].layer.get_name() == mod.PREVIEW_LAYER_NAME)
ok("预览缩略图有内容",
   ctx['preview'].thumbs['mask']['surf'] is not None
   and ctx['preview'].thumbs['src']['surf'] is not None)
ctx['preview'].set_enabled(False)
pump(40)
ok("关预览后临时层移除", ctx['preview'].layer is None)
ok("原图层像素未被预览改动",
   abs(layer_rgba(lay)[0] - 128) <= 2, str(list(layer_rgba(lay)[:4])))
ctx['output_combo'].set_active_id(str(mod.OUT_CHANNEL))
ctx['apply_button'].clicked()
pump(60)
ok("点按钮真执行输出", ctx['last'][0] and len(im.get_channels()) == 1
   and ctx['last'][1] == ctx['status'].get_label())
dlg.destroy()
pump(40)
im.delete()

# ---------------------------------------------------------------------------
print("\n7 非交互 PDB")
im, lay = mk(8, 8, rgba=(0.5, 0.5, 0.5, 1.0))
proc = Gimp.get_pdb().lookup_procedure('lb-plugin-pixel-value-mask')
if proc is not None:
    cfg = proc.create_config()
    cfg.set_property('run-mode', Gimp.RunMode.NONINTERACTIVE)
    cfg.set_property('image', im)
    cfg.set_core_object_array('drawables', [lay])
    cfg.set_property('params', 'source=luminosity mode=ramp black=0.5 white=1.0')
    cfg.set_property('output', str(mod.OUT_MASK))
    res = proc.run(cfg)
    ok("PDB 非交互执行并写蒙版",
       res.index(0) == Gimp.PDBStatusType.SUCCESS
       and lay.get_mask() is not None,
       str(res.index(0)))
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
