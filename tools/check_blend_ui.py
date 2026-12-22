# -*- coding: utf-8 -*-
"""回归：应用图像 / 计算 的 PS 版式对话框 + 插件/算子区分 + 源反相。

    "D:/fastsoftware/GIMP 3/bin/gimp-console-3.2.exe" -i -c -d -f \
        --batch-interpreter=python-fu-eval \
        -b "exec(open(r'<repo>/tools/check_blend_ui.py').read())" --quit

验这些事：
  1 过程注册：插件 lb-plugin-apply-image / lb-plugin-calculations 可查，菜单标签带
    (UI) 区分于算子；menu_map 里 UI 链到插件页、OP 链到算子页
  2 应用图像对话框：PS 版式顺序（源 → 混合 → 缩放/补偿 → 蒙版 → 结果）、默认值、
    缩放/补偿只在加法/减法可用、蒙版控件随勾选启用、换源图刷新图层下拉、
    collect() 参数完整
  3 计算对话框：源 1 / 源 2 / 混合 / 蒙版 / 结果 顺序、默认值、两个源独立换图、
    缩放/补偿与蒙版联动、collect() 参数完整
  4 应用图像源反相：Gray / Red 通道反相后的真实像素，默认不反相保持原行为
  5 非交互 PDB：invert-source 参数写入并生效
  6 实时预览：主画布临时层（随控件更新 / 关开关移除 / 关窗清理，不动原图层）、
    源通道与结果缩略图（应用图像 2 张、计算 3 张）
"""
import array
import importlib.util
import os
import sys

import gi
gi.require_version('Gimp', '3.0')
gi.require_version('Gtk', '3.0')
gi.require_version('Gdk', '3.0')
from gi.repository import Gimp, Gio, GLib, Gdk, Gtk

ROOT = os.environ.get("LB_REPO") or \
    r"C:/Users/Administrator/WorkBuddy/2026-11-10-21-12-59/SuperMrWang"
sys.path.insert(0, os.path.join(ROOT, "plugin", "_shared"))
sys.path.insert(0, os.path.join(ROOT, "plugin", "blend"))
sys.path.insert(0, os.path.join(ROOT, "tools"))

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


def pump(ms=80):
    end = GLib.get_monotonic_time() + ms * 1000
    ctx = GLib.MainContext.default()
    while GLib.get_monotonic_time() < end:
        while ctx.pending():
            ctx.iteration(False)
        import time
        time.sleep(0.005)


def load_mod(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(spec)
    sys.modules[name] = m
    spec.loader.exec_module(m)
    return m


def fill(layer, rgba):
    w, h = layer.get_width(), layer.get_height()
    buf = array.array('f', bytes(w * h * 16))
    for i in range(w * h):
        for c in range(4):
            buf[i * 4 + c] = rgba[c] / 255.0
    mod.write_rgba(layer, (0, 0, w, h), buf)


def pixel(layer, x=0, y=0):
    arr = mod.read_rgba(layer, (x, y, 1, 1))
    return [round(v * 255) for v in arr[:4]]


def walk(w):
    yield w
    if isinstance(w, Gtk.Container):
        for c in w.get_children():
            for x in walk(c):
                yield x


def texts(w):
    out = []
    for x in walk(w):
        if isinstance(x, Gtk.Label):
            t = x.get_text()
            if t:
                out.append(t)
    return out


mod = load_mod(os.path.join(ROOT, "plugin", "blend", "blend.py"), "blend_ui_mod")
BK = mod.blend_kernel

# ---------------------------------------------------------------------------
print("\n1 过程注册 / 算子与插件区分")
pdb = Gimp.get_pdb()
p_ai = pdb.lookup_procedure('lb-plugin-apply-image')
p_ca = pdb.lookup_procedure('lb-plugin-calculations')
ok("lb-plugin-apply-image 已注册", p_ai is not None)
ok("lb-plugin-calculations 已注册", p_ca is not None)
props_ai = [ps.name for ps in p_ai.create_config().list_properties()] if p_ai else []
props_ca = [ps.name for ps in p_ca.create_config().list_properties()] if p_ca else []
ok("apply PDB 追加 invert-source 参数", 'invert-source' in props_ai, str(props_ai))
ok("calc PDB 保留 scope / load-selection",
   'scope' in props_ca and 'load-selection' in props_ca, str(props_ca))
ok("两个 PDB 都追加 mask-source（0 通道 / 1 图层蒙版 / 2 选区）",
   'mask-source' in props_ai and 'mask-source' in props_ca)

src_py = open(os.path.join(ROOT, 'plugin', 'blend', 'blend.py'),
              encoding='utf-8').read()
op_ai = open(os.path.join(ROOT, 'ops', 'apply-image', 'apply-image.c'),
             encoding='utf-8').read()
op_ca = open(os.path.join(ROOT, 'ops', 'calculations', 'calculations.c'),
             encoding='utf-8').read()
ok("插件菜单标签带 (UI)（Apply Image）",
   '_("Apply Image (UI)…")' in src_py)
ok("插件菜单标签带 (UI)（Calculations）",
   '_("Calculations (UI)…")' in src_py)
ok("算子菜单标签保持原名（Apply Image）",
   '"gimp:menu-label", _("Apply Image")' in op_ai)
ok("算子菜单标签保持原名（Calculations）",
   '"gimp:menu-label", _("Calculations")' in op_ca)
sys.path.insert(0, os.path.join(ROOT, 'tools'))
import menu_map as MM
blend_grp = [g for g in MM.tree() if g['name'] == 'Blend'][0]
pairs = {it['zh']: it for it in blend_grp['items'] if it.get('kind') == 'pair'}
p1 = pairs.get('Apply Image')
p2 = pairs.get('Calculations')
ok("menu_map：Apply Image UI 带 UI 且链插件页",
   p1 is not None and p1['ui'][0]['zh'] == '应用图像（UI）…'
   and p1['ui'][0]['href'] == 'plugins/apply-image.html'
   and p1['op'][0]['zh'] == 'Apply Image'
   and p1['op'][0]['href'] == 'ops/apply-image.html',
   str(p1))
ok("menu_map：Calculations UI 带 UI 且链插件页",
   p2 is not None and p2['ui'][0]['zh'] == '计算（UI）…'
   and p2['ui'][0]['href'] == 'plugins/calculations.html'
   and p2['op'][0]['zh'] == 'Calculations'
   and p2['op'][0]['href'] == 'ops/calculations.html',
   str(p2))

# ---------------------------------------------------------------------------
print("\n2 应用图像对话框（PS 版式）")
img = Gimp.Image.new(40, 30, Gimp.ImageBaseType.RGB)
lay_a = Gimp.Layer.new(img, "Background", 40, 30,
                       Gimp.ImageType.RGBA_IMAGE, 100.0, Gimp.LayerMode.NORMAL)
img.insert_layer(lay_a, None, 0)
lay_b = Gimp.Layer.new(img, "Overlay", 40, 30,
                       Gimp.ImageType.RGBA_IMAGE, 100.0, Gimp.LayerMode.NORMAL)
img.insert_layer(lay_b, None, 0)
img2 = Gimp.Image.new(20, 10, Gimp.ImageBaseType.RGB)
lay_o = Gimp.Layer.new(img2, "Other", 20, 10,
                       Gimp.ImageType.RGBA_IMAGE, 100.0, Gimp.LayerMode.NORMAL)
img2.insert_layer(lay_o, None, 0)

dlg, ctx = mod.build_dialog('apply', img, 'lb-plugin-apply-image')
dlg.show_all()
pump(120)
ok("标题是「应用图像」", dlg.get_title() == mod._('Apply Image'), dlg.get_title())
tk = texts(dlg)
for need in ('APPLY IMAGE', mod._('Apply Image'), mod._('Image'), mod._('Channel'),
             mod._('Invert'), mod._('Blend mode'), mod._('Opacity'),
             mod._('Preserve transparency'), mod._('Scale'), mod._('Offset'),
             mod._('Mask').upper(), mod._('Target channel'), mod._('Output')):
    ok("对话框有「%s」" % need, any(need == t for t in tk), str(tk[:12]))
try:
    order = [tk.index(x) for x in (mod._('Image'), mod._('Channel'),
                                   mod._('Blend mode'),
                                   mod._('Preserve transparency'), mod._('Scale'),
                                   mod._('Mask').upper(), mod._('Target channel'))]
    ok("PS 顺序：源 → 通道 → 混合 → 缩放/补偿 → 蒙版 → 结果",
       order == sorted(order), str(order))
except ValueError:
    ok("PS 顺序：源 → 通道 → 混合 → 缩放/补偿 → 蒙版 → 结果", False, str(tk))

c = ctx['collect']()
ok("默认值：正片叠底 / 不透明度 100 / 缩放 1 / 补偿 0",
   c['blend'] == 2 and abs(c['opacity'] - 100.0) < 1e-6
   and abs(c['scale'] - 1.0) < 1e-6 and abs(c['offset']) < 1e-6, str(c))
ok("默认源图层 = 当前图像第一层（Overlay）",
   c['src_layer'] is not None and c['src_layer'].get_name() == 'Overlay',
   str(c['src_layer'].get_name() if c['src_layer'] else None))
ok("默认通道 RGB→RGB / 不反相 / 无蒙版 / 写回本层",
   c['tch'] == 0 and c['sch'] == 0 and not c['inv_src']
   and not c['use_mask'] and not c['inv_mask'] and not c['keep_transp']
   and c['result'] == 0, str(c))
ok("源下拉列出当前图像与其他打开图像",
   len(ctx['src'].images) >= 2
   and ctx['src'].images[0].get_id() == img.get_id()
   and ctx['src'].img_c.get_active() == 0,
   str([im.get_id() for im in ctx['src'].images]))
ctx['src'].img_c.set_active(1)
pump(60)
ok("换源图 → 图层下拉刷新成 Other",
   ctx['src'].lay_c.get_active_text() == 'Other',
   str(ctx['src'].lay_c.get_active_text()))
ctx['src'].img_c.set_active(0)
pump(60)
ok("换回本图 → 图层下拉恢复",
   ctx['src'].lay_c.get_active_text() in ('Overlay', 'Background'),
   str(ctx['src'].lay_c.get_active_text()))

ok("乘底时缩放/补偿不可用",
   not ctx['scale'].get_sensitive() and not ctx['offset'].get_sensitive())
ctx['blend_c'].set_active(BK.BLEND_INDEX['linear-dodge'])
pump(30)
ok("加法时缩放/补偿可用",
   ctx['scale'].get_sensitive() and ctx['offset'].get_sensitive())
ctx['blend_c'].set_active(BK.BLEND_INDEX['subtract'])
pump(30)
ok("减法时缩放/补偿可用",
   ctx['scale'].get_sensitive() and ctx['offset'].get_sensitive())
ctx['blend_c'].set_active(BK.BLEND_INDEX['normal'])
pump(30)
ok("切回正常时缩放/补偿又不可用",
   not ctx['scale'].get_sensitive() and not ctx['offset'].get_sensitive())

ok("蒙版未勾选时蒙版控件禁用",
   not ctx['mask'].picker.img_c.get_sensitive()
   and not ctx['mask'].chan.get_sensitive()
   and not ctx['mask'].inv.get_sensitive())
ctx['mask'].use.set_active(True)
pump(30)
ok("勾选蒙版后蒙版控件启用",
   ctx['mask'].picker.img_c.get_sensitive()
   and ctx['mask'].picker.lay_c.get_sensitive()
   and ctx['mask'].chan.get_sensitive()
   and ctx['mask'].inv.get_sensitive())
ctx['mask'].use.set_active(False)
pump(30)
ok("取消蒙版后又禁用",
   not ctx['mask'].picker.img_c.get_sensitive()
   and not ctx['mask'].inv.get_sensitive())

ctx['blend_c'].set_active(BK.BLEND_INDEX['linear-dodge'])
ctx['opacity'].set_value(65)
ctx['scale'].set_value(1.5)
ctx['offset'].set_value(-20)
ctx['target_c'].set_active(1)
ctx['schan'].set_active(3)
ctx['inv_src'].set_active(True)
ctx['keep'].set_active(True)
ctx['mask'].use.set_active(True)
ctx['mask'].inv.set_active(True)
ctx['mask'].chan.set_active(2)
ctx['res_c'].set_active(1)
pump(30)
c2 = ctx['collect']()
ok("collect() 反映全部改动（含 invert-source / 蒙版 / 目标通通）",
   c2['blend'] == BK.BLEND_INDEX['linear-dodge']
   and abs(c2['opacity'] - 65.0) < 1e-6
   and abs(c2['scale'] - 1.5) < 1e-6 and abs(c2['offset'] + 20) < 1e-6
   and c2['tch'] == 1 and c2['sch'] == 3 and c2['inv_src']
   and c2['keep_transp'] and c2['use_mask'] and c2['inv_mask']
   and c2['mch'] == 2 and c2['result'] == 1,
   str({k: c2[k] for k in ('blend', 'opacity', 'scale', 'offset', 'tch',
                           'sch', 'inv_src', 'keep_transp', 'use_mask',
                           'mch', 'result')}))
dlg.destroy()
pump(30)

# ---------------------------------------------------------------------------
print("\n3 计算对话框（PS 版式）")
dlg, ctx = mod.build_dialog('calc', img, 'lb-plugin-calculations')
dlg.show_all()
pump(120)
ok("标题是「计算」", dlg.get_title() == mod._('Calculations'), dlg.get_title())
tk = texts(dlg)
for need in ('CALCULATIONS', mod._('Calculations'), mod._('Source 1').upper(),
             mod._('Source 2').upper(), mod._('Image'), mod._('Channel'), mod._('Invert'),
             mod._('Blend mode'), mod._('Opacity'), mod._('Scale'),
             mod._('Offset'), mod._('Mask').upper(), mod._('Write to'), mod._('Range'),
             mod._('Load result as selection')):
    ok("计算对话框有「%s」" % need, any(need == t for t in tk),
       str(tk[:14]))
try:
    order = [tk.index(x) for x in (mod._('Source 1').upper(), mod._('Source 2').upper(),
                                   mod._('Blend mode'), mod._('Scale'),
                                   mod._('Mask').upper(), mod._('Write to'),
                                   mod._('Load result as selection'))]
    ok("PS 顺序：源 1 → 源 2 → 混合 → 缩放 → 蒙版 → 结果",
       order == sorted(order), str(order))
except ValueError:
    ok("PS 顺序：源 1 → 源 2 → 混合 → 缩放 → 蒙版 → 结果", False, str(tk))

c = ctx['collect']()
ok("计算默认值：两源 Gray、正片叠底、100%、选区结果",
   c['ch1'] == 0 and c['ch2'] == 0 and not c['inv1'] and not c['inv2']
   and c['blend'] == 2 and abs(c['opacity'] - 100.0) < 1e-6
   and c['result'] == 0 and c['scope'] == 0 and not c['load_selection'],
   str(c))
ok("两个源默认图层 = 当前第一层",
   c['s1_layer'].get_name() == 'Overlay'
   and c['s2_layer'].get_name() == 'Overlay')
ctx['src1'].img_c.set_active(1)
pump(60)
ok("源 1 换图不影响源 2",
   ctx['src1'].lay_c.get_active_text() == 'Other'
   and ctx['src2'].lay_c.get_active_text() in ('Overlay', 'Background'),
   "%s / %s" % (ctx['src1'].lay_c.get_active_text(),
                ctx['src2'].lay_c.get_active_text()))
ok("源 2 也能看到其他图像",
   len(ctx['src2'].images) >= 2)

ok("计算：乘底时缩放/补偿不可用",
   not ctx['scale'].get_sensitive() and not ctx['offset'].get_sensitive())
ctx['blend_c'].set_active(BK.BLEND_INDEX['subtract'])
pump(30)
ok("计算：减法时缩放/补偿可用",
   ctx['scale'].get_sensitive() and ctx['offset'].get_sensitive())
ok("计算：蒙版未勾选时禁用",
   not ctx['mask'].picker.img_c.get_sensitive()
   and not ctx['mask'].chan.get_sensitive())
ctx['mask'].use.set_active(True)
pump(30)
ok("计算：勾选蒙版后启用",
   ctx['mask'].picker.img_c.get_sensitive()
   and ctx['mask'].chan.get_sensitive()
   and ctx['mask'].inv.get_sensitive())

ctx['src2'].img_c.set_active(0)
ctx['chan2'].set_active(1)
ctx['inv2'].set_active(True)
ctx['inv1'].set_active(True)
ctx['opacity'].set_value(42)
ctx['scale'].set_value(1.25)
ctx['offset'].set_value(12)
ctx['res_c'].set_active(2)
ctx['range_c'].set_active(1)
ctx['load_sel'].set_active(True)
ctx['mask'].inv.set_active(True)
pump(30)
c2 = ctx['collect']()
ok("计算 collect() 反映全部改动",
   c2['ch2'] == 1 and c2['inv2'] and c2['inv1']
   and c2['blend'] == BK.BLEND_INDEX['subtract']
   and abs(c2['opacity'] - 42.0) < 1e-6
   and abs(c2['scale'] - 1.25) < 1e-6 and abs(c2['offset'] - 12.0) < 1e-6
   and c2['result'] == 2 and c2['scope'] == 1 and c2['load_selection']
   and c2['use_mask'] and c2['inv_mask'],
   str({k: c2[k] for k in ('ch2', 'inv2', 'inv1', 'blend', 'opacity',
                           'scale', 'offset', 'result', 'scope',
                           'load_selection', 'use_mask', 'inv_mask')}))
dlg.destroy()
pump(30)

# ---------------------------------------------------------------------------
print("\n4 应用图像源反相（真实像素）")
im = Gimp.Image.new(8, 8, Gimp.ImageBaseType.RGB)
im.undo_disable()
tgt = Gimp.Layer.new(im, "T", 8, 8, Gimp.ImageType.RGBA_IMAGE, 100.0,
                     Gimp.LayerMode.NORMAL)
im.insert_layer(tgt, None, 0)
src = Gimp.Layer.new(im, "S", 8, 8, Gimp.ImageType.RGBA_IMAGE, 100.0,
                     Gimp.LayerMode.NORMAL)
im.insert_layer(src, None, 0)
fill(src, (204, 102, 51, 255))


def run_ai(inv=False, **kw):
    p = dict(blend=BK.BLEND_INDEX['normal'], opacity=100.0, scale=1.0,
             offset=0.0, tch=0, sch=BK.CH_GRAY, src_layer=src,
             inv_src=inv, use_mask=False, mask_layer=None, mch=0,
             inv_mask=False, keep_transp=False, result=0)
    p.update(kw)
    mod.run_apply_image(im, tgt, p)


fill(tgt, (51, 51, 51, 255))
run_ai(inv=False)
ok("Gray 源不反相：正常混合出源亮度",
   abs(pixel(tgt)[0] - round(0.2126 * 204 + 0.7152 * 102 + 0.0722 * 51)) <= 2,
   str(pixel(tgt)))
fill(tgt, (51, 51, 51, 255))
run_ai(inv=True, sch=BK.CH_GRAY)
g_luma = 0.2126 * 204 + 0.7152 * 102 + 0.0722 * 51
ok("Gray 源反相：正常混合出 255 − 亮度",
   abs(pixel(tgt)[0] - round(255 - g_luma)) <= 2, str(pixel(tgt)))
fill(tgt, (51, 51, 51, 255))
run_ai(inv=True, sch=BK.CH_RED)
ok("Red 源反相：204 → 51",
   abs(pixel(tgt)[0] - 51) <= 2, str(pixel(tgt)))
fill(tgt, (51, 51, 51, 255))
run_ai(inv=True, sch=BK.CH_BLUE)
ok("Blue 源反相：51 → 204",
   abs(pixel(tgt)[0] - 204) <= 2, str(pixel(tgt)))
# 缺 inv_src 键时按 False（旧调用兼容）
fill(tgt, (51, 51, 51, 255))
p_old = dict(blend=BK.BLEND_INDEX['normal'], opacity=100.0, tch=0,
             sch=BK.CH_GRAY, src_layer=src, use_mask=False,
             mask_layer=None, mch=0, inv_mask=False, keep_transp=False,
             result=0)
mod.run_apply_image(im, tgt, p_old)
ok("旧参数字典（无 inv_src）按不反相处理",
   abs(pixel(tgt)[0] - round(g_luma)) <= 2, str(pixel(tgt)))

# ---------------------------------------------------------------------------
print("\n5 非交互 PDB（invert-source 生效）")
if p_ai is not None:
    fill(tgt, (51, 51, 51, 255))
    cfg = p_ai.create_config()
    cfg.set_property('run-mode', Gimp.RunMode.NONINTERACTIVE)
    cfg.set_property('image', im)
    cfg.set_core_object_array('drawables', [tgt])
    cfg.set_property('blend', BK.BLEND_INDEX['normal'])
    cfg.set_property('opacity', 100.0)
    cfg.set_property('target-channel', 0)
    cfg.set_property('source-channel', BK.CH_GRAY)
    cfg.set_property('source-image', -1)
    cfg.set_property('source-layer', 'S')
    cfg.set_property('invert-source', True)
    res = p_ai.run(cfg)
    ok("PDB 返回 SUCCESS", res.index(0) == Gimp.PDBStatusType.SUCCESS,
       str(res.index(0)))
    ok("PDB 反相源生效（255 − 亮度）",
       abs(pixel(tgt)[0] - round(255 - g_luma)) <= 2, str(pixel(tgt)))
else:
    ok("PDB 过程可用", False, "未注册")

# ---------------------------------------------------------------------------
print("\n6 实时预览：画布临时层 + 通道 / 结果缩略图")
im3 = Gimp.Image.new(8, 8, Gimp.ImageBaseType.RGB)
im3.undo_disable()
tgt3 = Gimp.Layer.new(im3, "T3", 8, 8, Gimp.ImageType.RGBA_IMAGE, 100.0,
                      Gimp.LayerMode.NORMAL)
im3.insert_layer(tgt3, None, 0)
src3 = Gimp.Layer.new(im3, "S3", 8, 8, Gimp.ImageType.RGBA_IMAGE, 100.0,
                      Gimp.LayerMode.NORMAL)
im3.insert_layer(src3, None, 0)
fill(tgt3, (51, 51, 51, 255))
fill(src3, (204, 102, 51, 255))
luma3 = round(0.2126 * 204 + 0.7152 * 102 + 0.0722 * 51)


def pv_layers():
    return [l for l in im3.get_layers()
            if l.get_name() == mod.PREVIEW_LAYER_NAME]


dlg3, c3 = mod.build_dialog('apply', im3, 'lb-plugin-apply-image', tgt3)
pump(80)
pv3 = c3['preview']
ok("预览开关默认打开且可用",
   c3['preview_chk'].get_active() and c3['preview_chk'].get_sensitive()
   and pv3.enabled)
names = [l.get_name() for l in im3.get_layers()]
ok("构建后出现预览临时层", mod.PREVIEW_LAYER_NAME in names, str(names))
pls = pv_layers()
ok("预览层紧贴在目标图层上方",
   len(pls) == 1
   and im3.get_layers().index(pls[0]) < im3.get_layers().index(tgt3),
   str(names))
mul_exp = round(51 * luma3 / 255.0)
ok("预览层像素 = 正片叠底结果（目标 × 源亮度）",
   abs(pixel(pls[0])[0] - mul_exp) <= 1,
   "%s vs %s" % (pixel(pls[0]), mul_exp))
ok("原图层像素没被预览改动", pixel(tgt3)[0] == 51, str(pixel(tgt3)))
c3['blend_c'].set_active(BK.BLEND_INDEX['normal'])
pump(320)
ok("切混合模式后预览层跟着变（正常 → 源亮度）",
   abs(pixel(pv_layers()[0])[0] - luma3) <= 1,
   str(pixel(pv_layers()[0])))
pcol = c3['preview_col']
body = pcol.get_parent() if pcol is not None else None
bkids = body.get_children() if body is not None else []
pkids = pcol.get_children() if pcol is not None else []
stexts = [(k.get_children()[0].get_text()
           if k.get_children() else '') for k in pkids[1:]]
ok("预览列在对话框右侧（与主卡片并排，位于其后）",
   body is not None and len(bkids) == 2 and bkids[0] is c3['card']
   and bkids[1] is pcol,
   str(bkids))
ok("右侧分三个独立预览卡片：通道 / 结果 / 蒙版",
   pcol is not None and pcol.get_orientation() == Gtk.Orientation.VERTICAL
   and len(pkids) == 4
   and stexts == [mod._('Channel preview').upper(),
                  mod._('Result preview').upper(),
                  mod._('Mask preview').upper()],
   str(stexts))
th = pv3.thumbs
ok("蒙版预览区未启用蒙版时显示提示、缩略图空",
   pv3.mask_hint is not None and pv3.mask_hint.get_visible()
   and th['mask']['surf'] is None)
ok("应用图像有两张缩略图（源通道 / 结果）",
   'src' in th and 'res' in th
   and th['src']['surf'] is not None and th['res']['surf'] is not None)
ok("源通道缩略图 = 源 Gray 亮度",
   abs(th['src']['buf'][0] - luma3) <= 2, str(th['src']['buf'][:4]))
ok("结果缩略图 = 当前结果（正常模式 RGB 灰度）",
   abs(th['res']['buf'][0] - luma3) <= 2, str(th['res']['buf'][:4]))
c3['preview_chk'].set_active(False)
pump(80)
ok("关掉预览 → 临时层移除、缩略图清空",
   not pv_layers() and th['res']['surf'] is None)
c3['preview_chk'].set_active(True)
pump(80)
ok("重新打开预览 → 临时层回来、缩略图重画",
   len(pv_layers()) == 1 and th['res']['surf'] is not None)
c3['res_c'].set_active(1)
pump(320)
pls = pv_layers()
ok("输出=新建灰度图层：预览层移到顶层且显示灰度结果",
   len(pls) == 1
   and im3.get_layers()[0].get_name() == mod.PREVIEW_LAYER_NAME
   and abs(pixel(pls[0])[0] - luma3) <= 1,
   str([l.get_name() for l in im3.get_layers()]))
dlg3.destroy()
pump(80)
ok("销毁对话框 → 预览临时层清理干净", not pv_layers(),
   str([l.get_name() for l in im3.get_layers()]))
ok("预览全程原图层像素不变", pixel(tgt3)[0] == 51, str(pixel(tgt3)))

# 计算：源 1 / 源 2 / 结果三张缩略图 + 预览层
dlg4, c4 = mod.build_dialog('calc', im3, 'lb-plugin-calculations', tgt3)
pump(80)
pv4 = c4['preview']
cpls = pv_layers()
calc_exp = round(luma3 * luma3 / 255.0)
ok("计算预览层出现（默认两路 Gray 正片叠底）",
   len(cpls) == 1 and abs(pixel(cpls[0])[0] - calc_exp) <= 2,
   "%s vs %s" % (pixel(cpls[0]) if cpls else None, calc_exp))
th4 = pv4.thumbs
ok("计算有三张缩略图（源 1 / 源 2 / 结果）",
   all(k in th4 and th4[k]['surf'] is not None
       for k in ('s1', 's2', 'res')))
ok("计算源通道缩略图 = 源 Gray 亮度",
   abs(th4['s1']['buf'][0] - luma3) <= 2, str(th4['s1']['buf'][:4]))
c4['inv1'].set_active(True)
pump(320)
ok("源 1 反相后缩略图跟着变成 255 − 亮度",
   abs(th4['s1']['buf'][0] - (255 - luma3)) <= 2,
   str(th4['s1']['buf'][:4]))
c4['res_c'].set_active(3)
pump(320)
cpls = pv_layers()
alpha_exp = round((255 - luma3) * luma3 / 255.0)   # 源 1 已反相
ok("输出=图层 Alpha：预览层 RGB 取源 1、alpha 被乘上灰度",
   len(cpls) == 1 and pixel(cpls[0])[:3] == [204, 102, 51]
   and abs(pixel(cpls[0])[3] - alpha_exp) <= 2,
   "%s vs alpha %s" % (pixel(cpls[0]) if cpls else None, alpha_exp))
dlg4.destroy()
pump(80)
ok("计算对话框销毁 → 预览层清理干净", not pv_layers())
ok("计算预览全程原图层像素不变", pixel(tgt3)[0] == 51, str(pixel(tgt3)))
im3.delete()

# ---------------------------------------------------------------------------
print("\n7 蒙版来源：图层蒙版 / 选区 列表 + 蒙版缩略图预览")
im5 = Gimp.Image.new(8, 8, Gimp.ImageBaseType.RGB)
im5.undo_disable()
tgt5 = Gimp.Layer.new(im5, "T5", 8, 8, Gimp.ImageType.RGBA_IMAGE, 100.0,
                      Gimp.LayerMode.NORMAL)
im5.insert_layer(tgt5, None, 0)
src5 = Gimp.Layer.new(im5, "S5", 8, 8, Gimp.ImageType.RGBA_IMAGE, 100.0,
                      Gimp.LayerMode.NORMAL)
im5.insert_layer(src5, None, 0)
fill(tgt5, (51, 51, 51, 255))
fill(src5, (204, 102, 51, 255))
msk = src5.create_mask(Gimp.AddMaskType.BLACK)
src5.add_mask(msk)
pump(60)
luma5 = round(0.2126 * 204 + 0.7152 * 102 + 0.0722 * 51)
ok("测试图层蒙版已挂上且为全黑",
   src5.get_mask() is not None
   and round(mod.read_rgba(src5.get_mask(), (0, 0, 1, 1))[0] * 255) == 0,
   str([round(v * 255) for v in mod.read_rgba(src5.get_mask(), (0, 0, 1, 1))]))


def run_ai5(**kw):
    p = dict(blend=BK.BLEND_INDEX['normal'], opacity=100.0, scale=1.0,
             offset=0.0, tch=0, sch=BK.CH_GRAY, src_layer=src5,
             inv_src=False, use_mask=True, mask_layer=src5, mch=0,
             mask_source=mod.MASK_LAYER, inv_mask=False, keep_transp=False,
             result=0)
    p.update(kw)
    mod.run_apply_image(im5, tgt5, p)


fill(tgt5, (51, 51, 51, 255))
run_ai5()
ok("蒙版来源=图层蒙版（全黑）→ 目标不变",
   pixel(tgt5)[0] == 51, str(pixel(tgt5)))
fill(tgt5, (51, 51, 51, 255))
run_ai5(inv_mask=True)
ok("图层蒙版 + 反相（全白）→ 正常混合出源亮度",
   abs(pixel(tgt5)[0] - luma5) <= 2, str(pixel(tgt5)))

def compute_ai5(**kw):
    p = dict(blend=BK.BLEND_INDEX['normal'], opacity=100.0, scale=1.0,
             offset=0.0, tch=0, sch=BK.CH_GRAY, src_layer=src5,
             inv_src=False, use_mask=True, mask_layer=src5, mch=0,
             mask_source=mod.MASK_LAYER, inv_mask=False, keep_transp=False,
             result=0)
    p.update(kw)
    return mod.compute_apply_image(im5, tgt5, p)[1]


def row5(out):
    return [round(out[i * 4] * 255) for i in range(8)]


# 选区测试走 compute_apply_image（纯函数）：写回路径的 shadow buffer 会被
# GIMP 的活动选区裁剪，那是另一回事，这里只验蒙版本身。
Gimp.Selection.none(im5)
fill(tgt5, (51, 51, 51, 255))
im5.select_rectangle(Gimp.ChannelOps.REPLACE, 0, 0, 4, 8)
pump(40)
r5 = row5(compute_ai5(mask_layer=None, mask_source=mod.MASK_SELECTION))
ok("蒙版来源=选区：选区内混合（左 204→亮度），选区外不变 51",
   all(abs(v - luma5) <= 2 for v in r5[:4]) and all(v == 51 for v in r5[4:]),
   str(r5))
r5 = row5(compute_ai5(mask_layer=None, mask_source=mod.MASK_SELECTION,
                      inv_mask=True))
ok("选区 + 反相：选区内不变 51，选区外混合",
   all(v == 51 for v in r5[:4]) and all(abs(v - luma5) <= 2 for v in r5[4:]),
   str(r5))
Gimp.Selection.none(im5)
pump(40)
r5 = row5(compute_ai5(mask_layer=None, mask_source=mod.MASK_SELECTION))
ok("没有选区 = 全选：蒙版全白 → 整幅混合",
   all(abs(v - luma5) <= 2 for v in r5), str(r5))
r5 = row5(compute_ai5())
ok("图层蒙版（全黑）经 compute 也是整幅不变",
   all(v == 51 for v in r5), str(r5))

# 对话框：来源下拉 + 蒙版列表 + 蒙版缩略图
fill(tgt5, (51, 51, 51, 255))
dlg5, c5 = mod.build_dialog('apply', im5, 'lb-plugin-apply-image', tgt5)
dlg5.show_all()
pump(120)
mk = c5['mask']
ok("蒙版来源下拉：Channel / Layer mask / Selection 三项",
   [mk.kind_c.get_model()[i][0] for i in range(3)]
   == [mod._('Channel'), mod._('Layer mask'), mod._('Selection')],
   str([mk.kind_c.get_model()[i][0] for i in range(3)]))
ok("默认来源 = 通道：通道下拉可见、蒙版列表 / 选区标签隐藏",
   mk.kind_c.get_active() == 0 and mk.chan.get_visible()
   and not mk.mask_c.get_visible() and not mk.sel_lbl.get_visible())
pv5 = c5['preview']
th5 = pv5.thumbs
ok("未启用蒙版：蒙版预览区提示可见且已分配高度、缩略图空",
   pv5.mask_hint is not None and pv5.mask_hint.get_visible()
   and pv5.mask_hint.get_mapped()
   and pv5.mask_hint.get_allocated_height() > 1
   and th5['mask']['surf'] is None,
   "h=%s" % (pv5.mask_hint.get_allocated_height(),))
mk.use.set_active(True)
pump(320)
ok("勾选蒙版后出现蒙版缩略图（默认通道 Gray=源亮度）",
   'mask' in th5 and th5['mask']['surf'] is not None
   and abs(th5['mask']['buf'][0] - luma5) <= 2,
   str(th5['mask']['buf'][:4] if th5['mask']['buf'] else None))
ok("启用蒙版后：提示隐藏、蒙版缩略图已映射并分配高度",
   not pv5.mask_hint.get_visible()
   and th5['mask']['area'].get_mapped()
   and th5['mask']['area'].get_allocated_height() >= mod.THUMB_H,
   "hint=%s h=%s" % (pv5.mask_hint.get_visible(),
                     th5['mask']['area'].get_allocated_height()))
mk.kind_c.set_active(1)
pump(320)
txts = [mk.mask_c.get_model()[i][0]
        for i in range(len(mk.mask_c.get_model()))]
ok("切到图层蒙版：列表列出所有打开图像里带蒙版的图层（含 S5）",
   mk.mask_c.get_visible() and not mk.chan.get_visible()
   and any('S5' in t for t in txts), str(txts))
ok("图层蒙版列表默认选中 S5", 'S5' in (mk.mask_c.get_active_text() or ''),
   str(mk.mask_c.get_active_text()))
ok("蒙版缩略图 = 图层蒙版（全黑）",
   th5['mask']['surf'] is not None and th5['mask']['buf'][0] == 0,
   str(th5['mask']['buf'][:4] if th5['mask']['buf'] else None))
c5['mask'].inv.set_active(True)
pump(320)


def pv5_layers():
    return [l for l in im5.get_layers()
            if l.get_name() == mod.PREVIEW_LAYER_NAME]


mul5 = round(51 * luma5 / 255.0)
ok("蒙版反相后缩略图变全白，预览层 = 正片叠底结果",
   th5['mask']['buf'][0] == 255
   and len(pv5_layers()) == 1
   and abs(pixel(pv5_layers()[0])[0] - mul5) <= 2,
   "%s %s vs %s" % (th5['mask']['buf'][:4],
                    [pixel(l) for l in pv5_layers()], mul5))
c5['mask'].inv.set_active(False)
mk.kind_c.set_active(2)
pump(60)
Gimp.Selection.none(im5)
im5.select_rectangle(Gimp.ChannelOps.REPLACE, 0, 0, 4, 8)
pump(40)
pv5.refresh_now()
pump(60)
b5 = th5['mask']['buf']
tw5 = th5['mask']['w']
ok("切到选区：显示「当前选区」标签，缩略图左半白右半黑",
   mk.sel_lbl.get_visible() and not mk.mask_c.get_visible()
   and not mk.chan.get_visible()
   and b5[0] == 255 and b5[(tw5 - 1) * 4] == 0,
   "%s %s w=%d" % (b5[0], b5[(tw5 - 1) * 4], tw5))
c5d = c5['collect']()
ok("collect() 带上 mask_source=2（选区）",
   c5d['mask_source'] == mod.MASK_SELECTION and c5d['mask_layer'] is None,
   str((c5d.get('mask_source'), c5d.get('mask_layer'))))
dlg5.destroy()
pump(80)
ok("关窗后临时预览层清理干净", not pv5_layers())

# 计算对话框也带蒙版缩略图
dlg6, c6 = mod.build_dialog('calc', im5, 'lb-plugin-calculations', tgt5)
dlg6.show_all()
pump(120)
c6['mask'].use.set_active(True)
c6['mask'].kind_c.set_active(1)
pump(320)
th6 = c6['preview'].thumbs
ok("计算对话框：蒙版来源=图层蒙版，出现蒙版缩略图（全黑）",
   'mask' in th6 and th6['mask']['surf'] is not None
   and th6['mask']['buf'][0] == 0,
   str(th6['mask']['buf'][:4] if th6['mask']['buf'] else None))
ok("计算 collect() 带上 mask_source=1",
   c6['collect']()['mask_source'] == mod.MASK_LAYER)
dlg6.destroy()
pump(60)

# PDB：mask-source=2 选区
if p_ai is not None:
    fill(tgt5, (51, 51, 51, 255))
    Gimp.Selection.none(im5)
    im5.select_rectangle(Gimp.ChannelOps.REPLACE, 0, 0, 4, 8)
    pump(40)
    cfg = p_ai.create_config()
    cfg.set_property('run-mode', Gimp.RunMode.NONINTERACTIVE)
    cfg.set_property('image', im5)
    cfg.set_core_object_array('drawables', [tgt5])
    cfg.set_property('blend', BK.BLEND_INDEX['normal'])
    cfg.set_property('opacity', 100.0)
    cfg.set_property('target-channel', 0)
    cfg.set_property('source-channel', BK.CH_GRAY)
    cfg.set_property('source-image', -1)
    cfg.set_property('source-layer', 'S5')
    cfg.set_property('use-mask', True)
    cfg.set_property('mask-source', 2)
    res = p_ai.run(cfg)
    ok("PDB mask-source=2：选区内混合、选区外不动",
       res.index(0) == Gimp.PDBStatusType.SUCCESS
       and abs(pixel(tgt5, 0, 0)[0] - luma5) <= 2
       and pixel(tgt5, 7, 0)[0] == 51,
       "%s / %s" % (pixel(tgt5, 0, 0), pixel(tgt5, 7, 0)))
Gimp.Selection.none(im5)
im5.delete()

im.delete()
img.delete()
img2.delete()
print("\n%s  %d 条通过" % ("全部通过" if not FAIL else "失败 %d 条" % len(FAIL),
                          OK))
for f in FAIL:
    print("  -", f)
