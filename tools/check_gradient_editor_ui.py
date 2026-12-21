# -*- coding: utf-8 -*-
"""验「渐变编辑器」：内核、GIMP 原生 .ggr 读写、对话框与真实鼠标事件链、保存进
GIMP 渐变列表。

    "D:/fastsoftware/GIMP 3/bin/gimp-console-3.2.exe" -i -c -d -f \
        --batch-interpreter=python-fu-eval \
        -b "exec(open(r'<repo>/tools/check_gradient_editor_ui.py').read())" --quit

验这些事：
  1 内核（plugin/_shared/gradient_edit.py）：插值、增删移动钳位、端点保护、
    反转、采样压缩、.ggr 写读往返、十六进制、文件名安全化、状态串往返
  2 过程注册与菜单；GIMP 渐变能采成 GradientDoc
  3 对话框：默认前景→背景、控件与状态同步、载入 GIMP 渐变、反转/新建
  4 真实 GTK 事件链：点色带加颜色标 / 不透明度标、拖动、钳位、双击取色回调、
    右键只删命中的标、Delete 键、端点不可删、空点不误触
  5 保存：写原生 .ggr 到临时目录（文件名安全化）、同名按 Name 覆盖原文件；
    写进真 GIMP 渐变目录后 gradients_get_list 能看到、采样与文档同值、
    再保存覆盖、删掉后列表里消失；非交互模式也能存
"""
import os
import sys
import tempfile
import shutil

import gi
gi.require_version('Gimp', '3.0')
gi.require_version('Gtk', '3.0')
gi.require_version('Gdk', '3.0')
from gi.repository import Gimp, Gtk, Gdk

ROOT = os.environ.get("LB_REPO") or \
    r"C:\Users\Administrator\WorkBuddy\2026-11-10-21-12-59\SuperMrWang"
sys.path.insert(0, os.path.join(ROOT, "plugin", "_shared"))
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


def load_mod():
    import importlib.util
    import gradient_edit
    p = os.path.join(ROOT, "plugin", "gradient-editor", "gradient-editor.py")
    spec = importlib.util.spec_from_file_location("lb_gradient_editor", p)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod, gradient_edit


class Cfg(object):
    def __init__(self, params=''):
        self.vals = {'params': params}

    def get_property(self, n):
        return self.vals.get(n, '')

    def set_property(self, n, v):
        self.vals[n] = v


def near(a, b, eps=1e-4):
    return abs(a - b) <= eps


def report():
    print()
    if FAIL:
        print("失败 %d 条：" % len(FAIL))
        for f in FAIL:
            print("  " + f)
        raise SystemExit(1)
    print("全部通过  %d 条通过" % OK)


def main():
    mod, GE = load_mod()

    # ------------------------------------------------------------------ 1
    print("\n1 内核：插值、增删移动、反转、采样")
    d = GE.GradientDoc('t', [(0.0, (1, 0, 0)), (0.5, (0, 1, 0)),
                             (1.0, (0, 0, 1))],
                       [(0.0, 1.0), (0.5, 0.25), (1.0, 1.0)])
    ok("默认两端补 0 与 1", len(GE.GradientDoc().colors) == 2 and
       GE.GradientDoc().colors[0][0] == 0.0 and
       GE.GradientDoc().colors[-1][0] == 1.0)
    c = d.color_at(0.25)
    ok("颜色线性插值", near(c[0], 0.5) and near(c[1], 0.5) and near(c[2], 0.0), c)
    ok("不透明度线性插值", near(d.alpha_at(0.25), 0.625) and
       near(d.alpha_at(0.75), 0.625), d.alpha_at(0.25))
    r = d.rgba_at(0.5)
    ok("rgba_at 合成", near(r[0], 0.0) and near(r[1], 1.0) and near(r[3], 0.25), r)

    doc = GE.GradientDoc('x', [(0.0, (0, 0, 0)), (1.0, (1, 1, 1))],
                         [(0.0, 1.0), (1.0, 1.0)])
    i = doc.add_color(0.5)
    ok("add_color 插在中间并取插值色",
       i == 1 and len(doc.colors) == 3 and near(doc.colors[1][0], 0.5) and
       near(doc.colors[1][1][0], 0.5), (i, doc.colors))
    ok("add_color 重复位置返回原下标", doc.add_color(0.5) == 1 and
       len(doc.colors) == 3)
    ok("add_color 贴端点返回端点", doc.add_color(0.0002) == 0 and
       doc.add_color(0.9999) == 2 and len(doc.colors) == 3)
    ia = doc.add_alpha(0.3, 0.5)
    ok("add_alpha 插入并写值",
       ia == 1 and len(doc.alphas) == 3 and near(doc.alphas[1][0], 0.3) and
       near(doc.alphas[1][1], 0.5))
    ok("move_color 不越过邻居",
       doc.move_color(1, 0.99) and doc.colors[1][0] <= 1.0 - GE.MIN_GAP + 1e-9)
    doc.move_color(1, 0.5)
    ok("move_color 端点是 0/1 不可移",
       doc.move_color(0, 0.3) is False and doc.colors[0][0] == 0.0 and
       doc.move_color(2, 0.3) is False and doc.colors[-1][0] == 1.0)
    ok("move_alpha 不越过邻居",
       doc.move_alpha(1, 0.0) and doc.alphas[1][0] >= GE.MIN_GAP - 1e-9)
    ok("remove_color 端点拒绝、中间可删",
       doc.remove_color(0) is False and doc.remove_color(2) is False and
       doc.remove_color(1) is True and len(doc.colors) == 2)
    ok("remove_alpha 中间可删",
       doc.remove_alpha(1) is True and len(doc.alphas) == 2)
    ok("set_color / set_alpha 钳位",
       doc.set_color(0, (2.0, -1.0, 0.5)) and
       doc.colors[0][1] == (1.0, 0.0, 0.5) and
       doc.set_alpha(0, 5.0) and doc.alphas[0][1] == 1.0)

    d2 = GE.GradientDoc('r', [(0.0, (1, 0, 0)), (0.2, (0, 1, 0)),
                              (1.0, (0, 0, 1))],
                        [(0.0, 1.0), (0.25, 0.0), (1.0, 1.0)]).reverse()
    ok("reverse 颜色与不透明度都镜像",
       d2.colors[0][1] == (0.0, 0.0, 1.0) and near(d2.colors[1][0], 0.8) and
       d2.colors[1][1] == (0.0, 1.0, 0.0) and
       near(d2.alphas[1][0], 0.75) and d2.alphas[1][1] == 0.0, d2.colors)

    lin = [(i / 16.0, i / 16.0, 0.0, 1.0 - i / 16.0, i / 16.0)
           for i in range(17)]
    ds = GE.from_samples(lin, 'lin')
    ok("采样线性渐变压回 2 个颜色标 + 2 个不透明度标",
       len(ds.colors) == 2 and len(ds.alphas) == 2, (ds.colors, ds.alphas))
    bend = [(i / 16.0, (i / 16.0) ** 2, 0.0, 1.0, 1.0) for i in range(17)]
    db = GE.from_samples(bend, 'bend')
    ok("弯曲渐变保留拐点", len(db.colors) >= 3 and len(db.alphas) == 2,
       (len(db.colors), len(db.alphas)))

    # ------------------------------------------------------------------ 2
    print("\n2 .ggr 文本、十六进制、文件名、状态串")
    txt = d.to_ggr()
    lines = txt.strip().split('\n')
    ok(".ggr 头两行与段数", lines[0] == 'GIMP Gradient' and
       lines[1] == 'Name: t' and lines[2] == '2' and len(lines) == 5, lines[:3])
    ok("每段 15 个字段", all(len(ln.split()) == 15 for ln in lines[3:]))
    first = lines[3].split()
    ok("段行是 left mid right 且 mid 居中",
       first[0] == '0' and first[1] == '0.25' and first[2] == '0.5', first[:3])
    back = GE.parse_ggr(txt)
    ok("parse_ggr 往返同值",
       back is not None and back.name == 't' and len(back.colors) == 3 and
       all(near(back.color_at(t)[k], d.color_at(t)[k], 2e-5)
           for t in (0, 0.25, 0.5, 0.75, 1) for k in range(3)) and
       all(near(back.alpha_at(t), d.alpha_at(t), 2e-5)
           for t in (0, 0.25, 0.5, 0.75, 1)))
    ok("parse_ggr 不认非渐变文件", GE.parse_ggr('hello') is None)
    ok("hex 往返", GE.rgb_to_hex((1, 0.5, 0)) == '#ff8000' and
       GE.hex_to_rgb('#ff8000') == (1.0, 128 / 255.0, 0.0))
    ok("hex 简写与非法", GE.hex_to_rgb('f80') is not None and
       GE.hex_to_rgb('xyz') is None and GE.hex_to_rgb('') is None)
    ok("safe_filename 去非法字符保中文",
       GE.safe_filename('a/b:c?* 渐变') == 'a_b_c_ 渐变' and
       GE.safe_filename('   ') == 'gradient' and
       GE.safe_filename('CON') == '_CON', GE.safe_filename('a/b:c?* 渐变'))
    ok("clean_name 压缩空白", GE.clean_name('  a \n b ') == 'a b' and
       GE.clean_name('', 'X') == 'X')
    ok("状态串往返",
       mod.parse_state(mod.format_state(d)) is not None and
       mod.parse_state(mod.format_state(d)).name == 't' and
       len(mod.parse_state(mod.format_state(d)).colors) == 3 and
       len(mod.parse_state(mod.format_state(d)).alphas) == 3)
    ok("坏状态串返回 None", mod.parse_state('nonsense') is None and
       mod.parse_state('ge1|x|bad|bad') is None)
    ok("给 gradient-map 的 stops 串",
       mod.format_state(d) and
       d.to_rgb_stops_string().startswith('0.0000:1.0000,0.0000,0.0000;'))

    # 临时目录：写文件、同名覆盖（文件名与 Name 不一致也能找到）
    tmp = tempfile.mkdtemp(prefix='lb_ge_')
    try:
        p1 = GE.save_gradient(d.clone(), tmp, '我的/渐变 ')
        ok("存盘文件名安全化", os.path.basename(p1) == '我的_渐变.ggr' and
           os.path.exists(p1), p1)
        strange = os.path.join(tmp, 'odd_name.ggr')
        shutil.move(p1, strange)
        ok("按 Name 字段反查文件", GE.find_gradient_file(tmp, '我的/渐变') == strange,
           GE.find_gradient_file(tmp, '我的/渐变'))
        d3 = d.clone()
        p2 = GE.save_gradient(d3, tmp, '我的/渐变')
        ok("同名覆盖原文件不新建", p2 == strange and
           len([f for f in os.listdir(tmp) if f.endswith('.ggr')]) == 1, p2)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    # ------------------------------------------------------------------ 3
    print("\n3 过程注册、菜单与 GIMP 渐变采样")
    pdb = Gimp.get_pdb()
    proc = pdb.lookup_procedure(mod.PROC_NAME)
    ok("过程已注册", proc is not None, mod.PROC_NAME)
    if proc is None:
        return report()
    ok("有菜单标签", bool(proc.get_menu_label()) and
       '渐变' in proc.get_menu_label(), proc.get_menu_label())
    ok("有 params 参数",
       any(a.name == 'params' for a in proc.get_arguments()))
    Gimp.gradients_refresh()
    grads = mod.list_gradients()
    ok("GIMP 渐变列表非空", len(grads) >= 1, len(grads))
    g0 = grads[0]
    gd = mod.doc_from_gradient(g0)
    ok("渐变能采成文档：名字对、标在 0…1",
       gd.name == g0.get_name() and len(gd.colors) >= 2 and
       all(0.0 <= p <= 1.0 for p, _c in gd.colors) and
       all(0.0 <= p <= 1.0 for p, _a in gd.alphas) and
       gd.colors[0][0] == 0.0 and gd.colors[-1][0] == 1.0)

    # ------------------------------------------------------------------ 4
    print("\n4 对话框：默认、控件同步、载入/反转/新建")
    img = Gimp.Image.new(64, 64, Gimp.ImageBaseType.RGB)
    lay = Gimp.Layer.new(img, 't', 64, 64, Gimp.ImageType.RGBA_IMAGE,
                         100.0, Gimp.LayerMode.NORMAL)
    img.insert_layer(lay, None, 0)
    dlg, ctx = mod.build_dialog(Cfg(), img, lay)
    dlg.show_all()
    try:
        doc = ctx['doc']
        ok("默认两条颜色标、两条不透明度标",
           len(doc.colors) == 2 and len(doc.alphas) == 2)
        fg = mod._rgba_of(Gimp.context_get_foreground())[:3]
        bg = mod._rgba_of(Gimp.context_get_background())[:3]
        ok("默认前景色 → 背景色",
           all(near(doc.colors[0][1][k], fg[k], 2e-3) for k in range(3)) and
           all(near(doc.colors[-1][1][k], bg[k], 2e-3) for k in range(3)),
           (doc.colors, fg, bg))
        ok("预览与编辑区尺寸", ctx['preview'].get_size_request() ==
           (mod.PREVIEW_W, mod.PREVIEW_H) and
           ctx['area'].get_size_request() == (mod.ED_W, mod.ED_H))
        ok("载入下拉里是 GIMP 全部渐变",
           len(ctx['grad_names']) == len(mod.list_gradients()) and
           len(ctx['grad_names']) >= 1, len(ctx['grad_names']))
        ok("默认选中末端颜色标、端点删除按钮置灰",
           ctx['selected'] == ['color', len(doc.colors) - 1] and
           not ctx['del_btn'].get_sensitive() and
           not ctx['pos_scale'].get_sensitive())

        # 重建一个带参数串的对话框：控件要带回首值
        custom = GE.GradientDoc('Three', [(0, (1, 0, 0)), (0.3, (0, 1, 0)),
                                          (1, (0, 0, 1))],
                                [(0, 1), (0.5, 0.5), (1, 1)])
        dlg2, ctx2 = mod.build_dialog(Cfg(mod.format_state(custom)), img, lay)
        dlg2.show_all()
        try:
            ok("从参数串恢复：名字/标数",
               ctx2['name_entry'].get_text() == 'Three' and
               len(ctx2['doc'].colors) == 3 and len(ctx2['doc'].alphas) == 3)
            ok("从参数串恢复：默认选中末端、位置框置灰",
               ctx2['selected'] == ['color', 2] and
               not ctx2['pos_scale'].get_sensitive() and
               not ctx2['del_btn'].get_sensitive())
            ctx2['set_selected']('color', 1)
            ok("选中内部标：位置/色值/删除按钮同步",
               near(ctx2['pos_scale'].get_value(), 30.0, 1e-6) and
               ctx2['hex_entry'].get_text() == '#00ff00' and
               ctx2['del_btn'].get_sensitive())
            ctx2['hex_entry'].set_text('#112233')
            ctx2['hex_entry'].emit('activate')
            ok("十六进制框改色",
               ctx2['doc'].colors[1][1] == (0x11 / 255.0, 0x22 / 255.0,
                                            0x33 / 255.0),
               ctx2['doc'].colors[1][1])
            ctx2['hex_entry'].set_text('bad')
            ctx2['hex_entry'].emit('activate')
            ok("非法十六进制不改色并回写",
               ctx2['hex_entry'].get_text() ==
               GE.rgb_to_hex(ctx2['doc'].colors[1][1]))
            ctx2['set_color']((0.0, 0.0, 1.0))
            ok("set_color 改色并刷新控件",
               ctx2['doc'].colors[1][1] == (0.0, 0.0, 1.0) and
               ctx2['c_btn'].get_rgba().blue > 0.99)
            ctx2['pos_scale'].set_value(70.0)
            ok("拖位置滑块移动色标",
               near(ctx2['doc'].colors[1][0], 0.70, 1e-6), ctx2['doc'].colors[1][0])
        finally:
            dlg2.destroy()

        # 反转 / 新建按钮（走 clicked 信号）
        before0 = doc.colors[0][1]
        before1 = doc.colors[-1][1]
        ctx['rev_btn'].emit('clicked')
        ok("反转按钮：左右颜色互换",
           doc.colors[0][1] == before1 and doc.colors[-1][1] == before0)
        ctx['new_btn'].emit('clicked')
        ok("新建按钮：回到两条标、名字复位",
           len(doc.colors) == 2 and len(doc.alphas) == 2 and
           ctx['name_entry'].get_text() == doc.name)

        # 载入 GIMP 渐变：下拉选当前上下文渐变的名字
        cur_name = Gimp.context_get_gradient().get_name()
        if cur_name in ctx['grad_names']:
            idx = ctx['grad_names'].index(cur_name)
            ctx['combo'].set_active(idx)
            ok("下拉选 GIMP 渐变即载入",
               doc.name == cur_name and len(doc.colors) >= 2 and
               '已载入' in ctx['status_lbl'].get_text(),
               (doc.name, ctx['status_lbl'].get_text()))
        else:
            ok("当前渐变在 GIMP 列表里", False, cur_name)

        # -------------------------------------------------------------- 5
        print("\n5 真实 GTK 事件链：加标、拖动、钳位、双击、右键、Delete")
        ctx['reset_new']()
        doc = ctx['doc']
        orig_colors = list(doc.colors)
        orig_alphas = list(doc.alphas)
        area = ctx['area']

        def btn(kind, x, y, button=1):
            ev = Gdk.EventButton.new(kind)
            ev.button = button
            ev.x, ev.y = x, y
            return ev

        def move(x, y):
            ev = Gdk.EventMotion.new(Gdk.EventType.MOTION_NOTIFY)
            ev.x, ev.y = x, y
            return ev

        # 点色带下半 30%：加颜色标并选中
        x30 = ctx['pos_to_x'](0.30)
        ylow = mod.BAR_TOP + mod.BAR_H * 0.75
        area.emit('button-press-event', btn(Gdk.EventType.BUTTON_PRESS, x30, ylow))
        ok("点色带下半：加颜色标并选中",
           len(doc.colors) == 3 and ctx['selected'] == ['color', 1] and
           near(doc.colors[1][0], 0.30, 0.01), (ctx['selected'], doc.colors))
        # 拖动到 60%
        x60 = ctx['pos_to_x'](0.60)
        area.emit('motion-notify-event', move(x60, ylow))
        ok("拖动中位置跟着走", near(doc.colors[1][0], 0.60, 0.01),
           doc.colors[1][0])
        area.emit('button-release-event', btn(Gdk.EventType.BUTTON_RELEASE, x60, ylow))
        ok("松手后拖拽结束", ctx['drag'] is None)
        # 没按下时移动不改任何东西
        snap = list(doc.colors)
        area.emit('motion-notify-event', move(x30, ylow))
        ok("没按下移动不改色标", doc.colors == snap)
        # 往右拖出界：钳在右端点内侧
        area.emit('button-press-event', btn(Gdk.EventType.BUTTON_PRESS, x60, mod.COL_Y))
        area.emit('motion-notify-event', move(ctx['pos_to_x'](0.995), mod.COL_Y))
        ok("拖过邻居被钳位", doc.colors[1][0] <= 1.0 - GE.MIN_GAP + 1e-6 and
           doc.colors[1][0] > 0.9, doc.colors[1][0])
        area.emit('motion-notify-event', move(x60, mod.COL_Y))
        area.emit('button-release-event', btn(Gdk.EventType.BUTTON_RELEASE, x60, mod.COL_Y))

        # 点色带上半 40%：加不透明度标
        x40 = ctx['pos_to_x'](0.40)
        yup = mod.BAR_TOP + mod.BAR_H * 0.2
        area.emit('button-press-event', btn(Gdk.EventType.BUTTON_PRESS, x40, yup))
        ok("点色带上半：加不透明度标并选中",
           len(doc.alphas) == 3 and ctx['selected'] == ['alpha', 1] and
           near(doc.alphas[1][0], 0.40, 0.01), (ctx['selected'], doc.alphas))
        ok("选中不透明度标：面板切到不透明度行",
           ctx['stack'].get_visible_child() is ctx['alpha_row'])
        ctx['set_selected']('color', 0)
        ok("选中颜色标：面板切回颜色行",
           ctx['stack'].get_visible_child() is ctx['color_row'])
        ctx['set_selected']('alpha', 1)
        area.emit('motion-notify-event', move(ctx['pos_to_x'](0.55), yup))
        ok("不透明度标拖动", near(doc.alphas[1][0], 0.55, 0.01), doc.alphas[1][0])
        area.emit('button-release-event', btn(Gdk.EventType.BUTTON_RELEASE,
                                             ctx['pos_to_x'](0.55), yup))
        ctx['a_scale'].set_value(35.0)
        ok("不透明度滑块改值",
           near(doc.alphas[1][1], 0.35, 1e-6) and
           near(ctx['a_num'].get_value(), 35.0, 1e-6), doc.alphas[1][1])

        # 双击颜色标：走 ctx['pick_color'] 回调（回归里 stub 掉模态取色器）
        picked = []
        ctx['pick_color'] = lambda i: picked.append(i)
        cx = ctx['pos_to_x'](doc.colors[1][0])
        area.emit('button-press-event', btn(Gdk.EventType._2BUTTON_PRESS, cx, mod.COL_Y))
        ok("双击颜色标调起取色回调", picked == [1], picked)
        ok("双击不新增色标", len(doc.colors) == 3)

        # 右键：只删命中的内部颜色标
        ncol = len(doc.colors)
        area.emit('button-press-event', btn(Gdk.EventType.BUTTON_PRESS, cx, mod.COL_Y, 3))
        ok("右键颜色标：只删这一个", len(doc.colors) == ncol - 1 and
           ctx['selected'][0] == 'color', (len(doc.colors), ctx['selected']))
        # 右键在空白区域：不加也不删
        snap_c = list(doc.colors)
        snap_a = list(doc.alphas)
        area.emit('button-press-event', btn(Gdk.EventType.BUTTON_PRESS,
                                            ctx['pos_to_x'](0.97), ylow, 3))
        ok("右键空白：不加不删", doc.colors == snap_c and doc.alphas == snap_a)
        # 右键端点：端点不删
        area.emit('button-press-event', btn(Gdk.EventType.BUTTON_PRESS,
                                            ctx['pos_to_x'](0.0), mod.COL_Y, 3))
        ok("右键端点：端点保留", len(doc.colors) == len(snap_c) and
           doc.colors[0][0] == 0.0)

        # Delete 键删选中的内部不透明度标
        ctx['set_selected']('alpha', 1)
        evk = Gdk.EventKey.new(Gdk.EventType.KEY_PRESS)
        evk.keyval = Gdk.KEY_Delete
        area.emit('key-press-event', evk)
        ok("Delete 键删内部不透明度标", len(doc.alphas) == 2, doc.alphas)
        # 端点选中按 Delete：不动
        ctx['set_selected']('alpha', 0)
        na = len(doc.alphas)
        area.emit('key-press-event', evk)
        ok("Delete 键端点不可删", len(doc.alphas) == na)
        # 非左键（中键）不触发加标/拖拽
        snap_c = list(doc.colors)
        area.emit('button-press-event', btn(Gdk.EventType.BUTTON_PRESS,
                                            ctx['pos_to_x'](0.2), ylow, 2))
        ok("中键不误触发", doc.colors == snap_c and ctx['drag'] is None)

        # 画到 cairo surface 不炸
        import cairo
        surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, mod.ED_W, mod.ED_H)
        cr = cairo.Context(surf)
        ctx['doc'].add_alpha(0.5, 0.5)
        mod._draw_preview(cr, ctx['doc'])
        mod._draw_editor(cr, ctx['doc'], ['color', 1])
        ok("cairo 预览/编辑区绘制不炸", True)

        # -------------------------------------------------------------- 6
        print("\n6 保存：临时目录、真 GIMP 渐变目录、非交互")
        tmp = tempfile.mkdtemp(prefix='lb_ge_save_')
        try:
            ctx['grad_dir'] = lambda: tmp
            ctx['set_selected']('color', 1)
            ctx['name_entry'].set_text('测试/渐变 1')
            ok("保存到临时目录", ctx['save']() is True and
               os.path.exists(os.path.join(tmp, '测试_渐变 1.ggr')) and
               '已保存' in ctx['status_lbl'].get_text(),
               ctx['status_lbl'].get_text())
            saved = GE.parse_ggr(open(os.path.join(tmp, '测试_渐变 1.ggr'),
                                      encoding='utf-8').read())
            ok("存出的 .ggr 内容与文档同值",
               saved is not None and saved.name == '测试/渐变 1' and
               all(near(saved.rgba_at(t)[k], ctx['doc'].rgba_at(t)[k], 2e-4)
                   for t in (0.0, 0.25, 0.5, 0.75, 1.0) for k in range(4)))
            ok("会话记住已保存", ctx['cur']['saved'] is True)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

        # 写进真 GIMP 渐变目录
        ctx['grad_dir'] = mod.gradient_dir
        real_name = 'zz_check_gradient_editor_%d' % os.getpid()
        real_path = os.path.join(mod.gradient_dir(), real_name + '.ggr')
        moved_path = os.path.join(mod.gradient_dir(), real_name + '_renamed.ggr')
        try:
            ctx['set_selected']('color', 1)
            ctx['name_entry'].set_text(real_name)
            ok("保存进 GIMP 用户渐变目录", ctx['save']() is True and
               os.path.exists(real_path), ctx['status_lbl'].get_text())
            names = [g.get_name() for g in Gimp.gradients_get_list('')]
            ok("gradients_get_list 立刻能看到新渐变", real_name in names,
               real_name)
            gg = [g for g in Gimp.gradients_get_list('')
                  if g.get_name() == real_name]
            samples = mod.sample_rgba(gg[0], 9) if gg else []
            ok("GIMP 读回的渐变与文档同值（含 alpha）",
               len(samples) == 9 and
               all(near(samples[i][1 + k], ctx['doc'].rgba_at(i / 8.0)[k], 1e-3)
                   for i in range(9) for k in range(4)),
               samples[:2])
            ok("保存后设为当前上下文渐变",
               Gimp.context_get_gradient().get_name() == real_name,
               Gimp.context_get_gradient().get_name())
            ok("渐变下拉里出现新渐变", real_name in ctx['grad_names'])

            # 改成别的文件名但 Name 字段不变 → 再保存应覆盖那个文件
            shutil.move(real_path, moved_path)
            Gimp.gradients_refresh()
            ctx['doc'].set_color(0, (0.25, 0.5, 0.75))
            ctx['save']()
            ok("同名渐变按 Name 覆盖原文件",
               os.path.exists(moved_path) and not os.path.exists(real_path) and
               GE.parse_ggr(open(moved_path, encoding='utf-8').read())
               .colors[0][1] == (0.25, 0.5, 0.75))
        finally:
            for pth in (real_path, moved_path):
                if os.path.exists(pth):
                    os.remove(pth)
            Gimp.gradients_refresh()
        ok("删文件刷新后列表里消失",
           real_name not in [g.get_name() for g in Gimp.gradients_get_list('')])

        # 非交互模式：params 状态串直接存成渐变
        ni_name = 'zz_check_gradient_editor_ni_%d' % os.getpid()
        ni_path = os.path.join(mod.gradient_dir(), ni_name + '.ggr')
        try:
            nd = GE.GradientDoc(ni_name, [(0, (1, 0, 0)), (1, (0, 0, 1))],
                                [(0, 1), (1, 1)])
            cfg = proc.create_config()
            cfg.set_property('run-mode', Gimp.RunMode.NONINTERACTIVE)
            cfg.set_property('image', img)
            try:
                cfg.set_core_object_array('drawables', [lay])
            except Exception:
                cfg.set_property('drawables', [lay])
            cfg.set_property('params', mod.format_state(nd))
            res = proc.run(cfg)
            ok("非交互运行返回 SUCCESS",
               int(res.index(0)) == int(Gimp.PDBStatusType.SUCCESS),
               res.index(0))
            ok("非交互运行写出原生 .ggr",
               os.path.exists(ni_path) and
               GE.parse_ggr(open(ni_path, encoding='utf-8').read()) is not None)
            Gimp.gradients_refresh()
            ok("非交互写的渐变出现在 GIMP 列表",
               ni_name in [g.get_name() for g in Gimp.gradients_get_list('')])
        finally:
            if os.path.exists(ni_path):
                os.remove(ni_path)
            Gimp.gradients_refresh()
    finally:
        dlg.destroy()
        img.delete()

    report()


try:
    main()
except SystemExit:
    raise
except Exception:
    import traceback
    traceback.print_exc()
    print("异常退出：%d 条通过，%d 条失败" % (OK, len(FAIL) + 1))
    raise SystemExit(1)
