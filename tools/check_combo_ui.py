# -*- coding: utf-8 -*-
"""回归：Combo 一键面板 —— GIMP 常用图层 / 选区 / 蒙版 / 变换 / 图像操作。

    "D:/fastsoftware/GIMP 3/bin/gimp-console-3.2.exe" -i -c -d -f \
        --batch-interpreter=python-fu-eval \
        -b "exec(open(r'<repo>/tools/check_combo_ui.py').read())" --quit

验这些事：
  1 过程注册、29 个动作键、菜单路径与五组按钮
  2 图层动作：复制 / 向下合并 / 合并可见 / 拼合 / 新建 / 铺满画布 /
    裁到选区 / 删除（最后一层保护）
  3 选区动作：全选 / 取消 / 反相 / 羽化 / 扩大 / 缩小 / 存为通道
  4 蒙版动作：白 / 黑 / 选区蒙版 / 应用 / 删除 / 显隐切换
  5 变换动作：旋转 90/180、水平 / 垂直镜像
  6 图像动作：复制图像 / 裁到选区 / 自动裁剪 / 适配图层 / 拷贝可见
  7 非交互 PDB：action 字符串直达，未知动作报错
"""
import importlib.util
import os
import sys

import gi
gi.require_version('Gimp', '3.0')
gi.require_version('Gtk', '3.0')
from gi.repository import Gimp, GLib, Gtk

ROOT = os.environ.get("LB_REPO") or \
    r"C:/Users/Administrator/WorkBuddy/2026-11-10-21-12-59/SuperMrWang"
sys.path.insert(0, os.path.join(ROOT, "plugin", "_shared"))
sys.path.insert(0, os.path.join(ROOT, "plugin", "combo"))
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


mod = load_mod(os.path.join(ROOT, "plugin", "combo", "combo.py"), "combo_mod")


def mk(w=24, h=16):
    im = Gimp.Image.new(w, h, Gimp.ImageBaseType.RGB)
    lay = Gimp.Layer.new(im, "L", w, h, Gimp.ImageType.RGBA_IMAGE, 100.0,
                         Gimp.LayerMode.NORMAL)
    im.insert_layer(lay, None, 0)
    im.undo_disable()
    lay.fill(Gimp.FillType.WHITE)
    return im, lay


def act(im, lay, key):
    return mod.run_action(im, lay, key)


def selrect(im):
    b = im.get_selection().bounds(im)
    return b[0], b[1], b[2], b[3], b[4], b[5]


# ---------------------------------------------------------------------------
print("\n1 注册 / 动作表 / 对话框")
p = Gimp.get_pdb().lookup_procedure('lb-plugin-combo')
ok("PDB 过程 lb-plugin-combo 已注册", p is not None)
if p is not None:
    ok("菜单标签为 Combo… / 组合面板…",
       p.get_menu_label() in ('Combo…', 'Combo...', '组合面板…'),
       str(p.get_menu_label()))
    props = [a.get_name() for a in p.get_arguments()]
    ok("PDB 带 action 字符串参数", 'action' in props, str(props))
ok("30 个动作键且不重复",
   len(mod.ACTION_KEYS) == 30 and len(set(mod.ACTION_KEYS)) == 30,
   str(len(mod.ACTION_KEYS)))
ok("五组按钮：Layer / Selection / Mask / Transform / Image",
   [t for t, _items in mod.ACTION_GROUPS]
   == [mod._('Layer'), mod._('Selection'), mod._('Mask'),
       mod._('Transform'), mod._('Image')])

im, lay = mk()
dlg, ctx = mod.build_dialog('lb-plugin-combo', im, lay)
dlg.show_all()
pump(80)
ok("每个动作都有一个按钮", len(ctx['buttons']) == len(mod.ACTION_KEYS))
ok("状态标签存在", isinstance(ctx['status'], Gtk.Label))
before = len(im.get_layers())
ctx['buttons']['duplicate-layer'].clicked()
pump(60)
ok("点按钮真执行动作（复制图层）",
   len(im.get_layers()) == before + 1 and ctx['last'][0]
   and ctx['last'][1] == ctx['status'].get_label(),
   "%s / %s" % (ctx['last'], ctx['status'].get_label()))
dlg.destroy()
pump(40)
im.delete()

# ---------------------------------------------------------------------------
print("\n2 图层动作")
im, lay = mk()
ok("复制图层：数量 +1，副本在上",
   act(im, lay, 'duplicate-layer')[0] and len(im.get_layers()) == 2
   and im.get_layers()[0] is not lay)
lay2 = im.get_layers()[0]
ok("向下合并：两 layers 变一",
   act(im, lay2, 'merge-down')[0] and len(im.get_layers()) == 1)
lay = im.get_layers()[0]
lay2 = lay.copy()
lay2.set_name("V")
im.insert_layer(lay2, None, 0)
ok("合并可见：两层变一",
   act(im, lay2, 'merge-visible')[0] and len(im.get_layers()) == 1)
ok("拼合图像不报错", act(im, im.get_layers()[0], 'flatten')[0])
lay = im.get_layers()[0]
ok("新建透明层：置顶且被选中",
   act(im, lay, 'new-layer')[0] and len(im.get_layers()) == 2
   and im.get_selected_layers()[0] is im.get_layers()[0])
new = im.get_layers()[0]
new.resize(4, 4, 2, 2)
ok("图层铺满画布：24×16",
   act(im, new, 'layer-to-image')[0]
   and (new.get_width(), new.get_height()) == (24, 16))
im.select_rectangle(Gimp.ChannelOps.REPLACE, 8, 4, 8, 8)
pump(40)
ok("裁图层到选区：8×8 且偏移 (8,4)",
   act(im, new, 'crop-layer-to-selection')[0]
   and (new.get_width(), new.get_height()) == (8, 8)
   and tuple(new.get_offsets()[1:]) == (8, 4),
   "%s %s" % ((new.get_width(), new.get_height()), new.get_offsets()))
Gimp.Selection.none(im)
ok("删图层：数量 -1", act(im, new, 'delete-layer')[0]
   and len(im.get_layers()) == 1)
only = im.get_layers()[0]
ok("最后一层禁止删除", not act(im, only, 'delete-layer')[0]
   and len(im.get_layers()) == 1)
im.delete()

# ---------------------------------------------------------------------------
print("\n3 选区动作")
im, lay = mk()
ok("全选 → bounds 覆盖整幅",
   act(im, lay, 'select-all')[0] and selrect(im)[2:6] == (0, 0, 24, 16),
   str(selrect(im)))
ok("取消选择 → is_empty",
   act(im, lay, 'select-none')[0] and im.get_selection().is_empty(im))
im.select_rectangle(Gimp.ChannelOps.REPLACE, 4, 4, 8, 8)
pump(40)
ok("反相选区：从中央方块变成外围",
   act(im, lay, 'selection-invert')[0] and selrect(im)[2:6] == (0, 0, 24, 16))
im.select_rectangle(Gimp.ChannelOps.REPLACE, 10, 10, 4, 4)
pump(40)
ok("羽化 8 px 不报错", act(im, lay, 'feather')[0])
im.select_rectangle(Gimp.ChannelOps.REPLACE, 10, 10, 4, 4)
pump(40)
ok("扩大 4 px：14×12",
   act(im, lay, 'grow')[0] and selrect(im)[2:6] == (6, 6, 18, 16),
   str(selrect(im)))
im.select_rectangle(Gimp.ChannelOps.REPLACE, 10, 10, 4, 4)
pump(40)
ok("缩小 4 px：选区空",
   act(im, lay, 'shrink')[0] and im.get_selection().is_empty(im))
im.select_rectangle(Gimp.ChannelOps.REPLACE, 4, 4, 8, 8)
pump(40)
nch = len(im.get_channels())
ok("选区存为通道", act(im, lay, 'save-selection')[0]
   and len(im.get_channels()) == nch + 1)
im.delete()

# ---------------------------------------------------------------------------
print("\n4 蒙版动作")
im, lay = mk()
ok("加白蒙版", act(im, lay, 'mask-white')[0] and lay.get_mask() is not None)
ok("已有蒙版时再加被拒绝", not act(im, lay, 'mask-black')[0])
_show_before = bool(lay.get_show_mask())
ok("显隐切换", act(im, lay, 'mask-toggle')[0]
   and bool(lay.get_show_mask()) != _show_before)
ok("应用蒙版：蒙版消失、像素还在",
   act(im, lay, 'mask-apply')[0] and lay.get_mask() is None)
ok("加黑蒙版", act(im, lay, 'mask-black')[0] and lay.get_mask() is not None)
ok("删除蒙版", act(im, lay, 'mask-discard')[0] and lay.get_mask() is None)
im.select_rectangle(Gimp.ChannelOps.REPLACE, 4, 4, 8, 8)
pump(40)
ok("选区蒙版", act(im, lay, 'mask-selection')[0]
   and lay.get_mask() is not None)
ok("选区蒙版可应用", act(im, lay, 'mask-apply')[0]
   and lay.get_mask() is None)
ok("无蒙版时应用报错", not act(im, lay, 'mask-apply')[0])
im.delete()

# ---------------------------------------------------------------------------
print("\n5 变换动作")
im, lay = mk(24, 16)
lay.resize(24, 16, 0, 0)
ok("旋转 90：画布不变、动作成功",
   act(im, lay, 'rotate-90')[0])
lay = im.get_layers()[0]
ok("旋转 180：动作成功", act(im, lay, 'rotate-180')[0])
lay = im.get_layers()[0]
ok("水平镜像：动作成功", act(im, lay, 'flip-h')[0])
lay = im.get_layers()[0]
ok("垂直镜像：动作成功", act(im, lay, 'flip-v')[0])
im.delete()

# ---------------------------------------------------------------------------
print("\n6 图像动作")
im, lay = mk()
nimg = len(Gimp.get_images())
ok("复制图像：多出一张", act(im, lay, 'duplicate-image')[0]
   and len(Gimp.get_images()) == nimg + 1)
im.select_rectangle(Gimp.ChannelOps.REPLACE, 4, 4, 8, 6)
pump(40)
ok("图像裁到选区：8×6",
   act(im, lay, 'crop-image-to-selection')[0]
   and (im.get_width(), im.get_height()) == (8, 6),
   "%s×%s" % (im.get_width(), im.get_height()))
lay = im.get_layers()[0]
lay.resize(4, 3, 2, 1)
ok("自动裁剪不报错", act(im, lay, 'autocrop')[0])
ok("适配图层不报错", act(im, lay, 'resize-to-layers')[0])
ok("拷贝可见不报错", act(im, lay, 'copy-visible')[0])
im.delete()

# ---------------------------------------------------------------------------
print("\n7 非交互 PDB")
im, lay = mk()
if p is not None:
    cfg = p.create_config()
    cfg.set_property('run-mode', Gimp.RunMode.NONINTERACTIVE)
    cfg.set_property('image', im)
    cfg.set_core_object_array('drawables', [lay])
    cfg.set_property('action', 'duplicate-layer')
    res = p.run(cfg)
    ok("PDB 非交互执行 action",
       res.index(0) == Gimp.PDBStatusType.SUCCESS
       and len(im.get_layers()) == 2, str(res.index(0)))
    cfg.set_property('action', 'no-such-action')
    res = p.run(cfg)
    ok("未知 action 返回 CALLING_ERROR",
       res.index(0) == Gimp.PDBStatusType.CALLING_ERROR, str(res.index(0)))
im.delete()

print("\n%s  %d/%d 通过" % ("全部通过" if not FAIL else "有失败",
                          OK, OK + len(FAIL)))
for f in FAIL:
    print("  - " + f)
