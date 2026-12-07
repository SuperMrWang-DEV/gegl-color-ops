# -*- coding: utf-8 -*-
"""lb-plugin-filter-graph（滤镜栈图）的回归。

    "D:/fastsoftware/GIMP 3/bin/gimp-console-3.2.exe" -i -c -d -f \
        --batch-interpreter=python-fu-eval \
        -b "exec(open(r'<repo>/tools/check_filter_graph.py').read())" --quit

面板本身是常驻窗口，进程内没法点，所以拆成两层测：
  A 取数（collect / signature / report_text）—— 真图层、真滤镜栈
  B 排版与绘制（layout / node_height / draw）—— 纯函数 + cairo 离屏画布
  C 源码断言 —— 常驻面板必须进嵌套主循环（run() 一返回进程就被收掉）
"""
import importlib.util
import math
import os
import re

import cairo
import gi
gi.require_version('Gimp', '3.0')
gi.require_version('Gtk', '3.0')
from gi.repository import Gimp, Gtk  # noqa: E402

ROOT = os.environ.get("LB_REPO") or \
    r"C:\Users\Administrator\WorkBuddy\2026-11-10-21-12-59\SuperMrWang"
SRC_PATH = os.path.join(ROOT, "plugin", "filter-graph", "filter-graph.py")

# 仓库里的 locale/ 在 plugin/ 上一级，而 lb_i18n 找的是「与 _shared 并排」的那
# 一份（安装到 plug-ins/ 之后才成立）。这里显式指过去：否则本文断言的中文文案
# 在仓库里跑时全是英文 msgid，看起来像翻译丢了。
os.environ.setdefault("LB_LOCALEDIR", os.path.join(ROOT, "locale"))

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


def load_module():
    spec = importlib.util.spec_from_file_location("filter_graph", SRC_PATH)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def new_layer(name="base"):
    img = Gimp.Image.new(48, 48, Gimp.ImageBaseType.RGB)
    lyr = Gimp.Layer.new(img, name, 48, 48, Gimp.ImageType.RGBA_IMAGE,
                         100.0, Gimp.LayerMode.NORMAL)
    img.insert_layer(lyr, None, 0)
    return img, lyr


def add(lyr, op, name=None):
    f = Gimp.DrawableFilter.new(lyr, op, name or op.split(':')[-1])
    lyr.append_filter(f)
    return f


def main():
    FG = load_module()
    print("== A 取数 ==")

    # --- 空栈 ---
    _img, lyr = new_layer("空层")
    m = FG.collect(lyr)
    ok("空栈 → nodes 为空", m['nodes'] == [], str(m['nodes']))
    ok("空栈有图层名", m['layer']['name'] == "空层", m['layer']['name'])
    txt = FG.report_text(m)
    ok("空栈文本说明没有滤镜", "没有非破坏滤镜" in txt, txt)
    ok("空栈文本两行（首行图层 + 一行说明）", len(txt.splitlines()) == 2,
       repr(txt))

    # --- 三个滤镜，栈顶在前 ---
    ha = add(lyr, 'lb:hue-saturation', 'hs')
    gb = add(lyr, 'gegl:gaussian-blur', 'blur')
    lv = add(lyr, 'lb:lab-levels', 'lab')
    m = FG.collect(lyr)
    ops = [n['op'] for n in m['nodes']]
    ok("三个滤镜都读到", len(ops) == 3, str(ops))
    ok("顺序是栈顶在前（后 append 的排第 0）",
       ops == ['lb:lab-levels', 'gegl:gaussian-blur', 'lb:hue-saturation'],
       str(ops))

    # --- 参数只列「动过的」 ---
    blur = [n for n in m['nodes'] if n['op'] == 'gegl:gaussian-blur'][0]
    ok("高斯模糊全默认时一条参数都不列", blur['params'] == [],
       str(blur['params']))
    ok("默认参数被计数", blur['skipped'] >= 3, str(blur['skipped']))

    gb.get_config().set_property('std-dev-x', 8.0)
    m = FG.collect(lyr)
    blur = [n for n in m['nodes'] if n['op'] == 'gegl:gaussian-blur'][0]
    vals = dict((p[2], p[1]) for p in blur['params'])
    ok("改了 std-dev-x 就列出来", 'std-dev-x' in vals, str(vals))
    ok("值格式化成 8（不留 .0）", vals.get('std-dev-x') == '8',
       repr(vals.get('std-dev-x')))
    ok("参数带机器名（给文档用）",
       any(p[2] == 'std-dev-x' for p in blur['params']), str(blur['params']))

    # --- 参数条数封顶 ---
    # 注意量程：hue 是 ±180，saturation / lightness 是 ±1（乘法系数），
    # 传 21 会直接被 GEGL 丢掉 —— 只剩 0，正是这一版踩过的坑。
    for pname, val in (('hue', 30.0), ('saturation', 0.5),
                       ('lightness', 0.4), ('red-hue', 20.0),
                       ('red-saturation', 0.3), ('red-lightness', 0.2)):
        ha.get_config().set_property(pname, val)
    m = FG.collect(lyr)
    hs = [n for n in m['nodes'] if n['op'] == 'lb:hue-saturation'][0]
    ok("参数最多列 4 条", len(hs['params']) == 4, str(len(hs['params'])))
    ok("折叠掉的进 skipped", hs['skipped'] >= 2, str(hs['skipped']))
    ok("列出来的都不是默认值（0）",
       all(abs(float(p[1])) > 1e-6 for p in hs['params']), str(hs['params']))

    # --- 混合模式 / 不透明度 / 眼睛 ---
    lv.set_blend_mode(Gimp.LayerMode.SCREEN)
    lv.set_opacity(0.7)
    lv.set_visible(False)
    lv.update()      # 三个 setter 都是「下次 update 才落到属性上」
    m = FG.collect(lyr)
    lab = [n for n in m['nodes'] if n['op'] == 'lb:lab-levels'][0]
    ok("混合模式读成中文「滤色」", lab['blend_label'] == '滤色',
       lab['blend_label'])
    ok("不透明度 0.7", abs(lab['opacity'] - 0.7) < 1e-6, str(lab['opacity']))
    ok("隐藏态读成 False", lab['visible'] is False, str(lab['visible']))
    ok("隐藏的在文本里标出来", '[隐藏]' in FG.report_text(m), FG.report_text(m))

    # --- 图层信息 ---
    lyr.set_mode(Gimp.LayerMode.MULTIPLY)
    lyr.set_opacity(60.0)
    m = FG.collect(lyr)
    ok("图层混合模式", m['layer']['mode'] == int(Gimp.LayerMode.MULTIPLY),
       str(m['layer']['mode']))
    ok("图层不透明度是 0..100（和滤镜的 0..1 不同）",
       abs(m['layer']['opacity'] - 60.0) < 1e-6, str(m['layer']['opacity']))
    first = FG.report_text(m).splitlines()[0]
    ok("图层信息进文本首行", '正片叠底' in first, first)
    ok("图层不透明度不重复乘 100", '60%' in first, first)

    # --- signature ---
    sig1 = FG.signature(m)
    sig2 = FG.signature(FG.collect(lyr))
    ok("同一状态签名稳定", sig1 == sig2, "两次不一致")
    lv.set_visible(True)
    ok("眼睛一动签名就变", FG.signature(FG.collect(lyr)) != sig1, "没变")

    print("== B 排版与绘制 ==")
    m = FG.collect(lyr)
    plan = FG.layout(m, 360)
    items = plan['items']
    ok("首项是输出桩", items[0]['kind'] == 'out', items[0]['kind'])
    ok("末项是原图层桩", items[-1]['kind'] == 'layer', items[-1]['kind'])
    ys = [it['y'] for it in items]
    ok("y 严格递增", all(b > a for a, b in zip(ys, ys[1:])), str(ys))
    ok("节点之间不重叠",
       all(items[i]['y'] + items[i]['h'] <= items[i + 1]['y']
           for i in range(len(items) - 1)), "有重叠")
    ok("总高度容得下最后一个节点",
       plan['height'] >= items[-1]['y'] + items[-1]['h'], str(plan['height']))
    ok("宽度不小于 180", plan['width'] >= 180, str(plan['width']))

    tall = dict(m['nodes'][0])
    tall['params'] = list(tall['params']) or [('a', '1', 'a', '')]
    ok("参数越多节点越高",
       FG.node_height(tall) > FG.node_height(dict(m['nodes'][0],
                                                  params=[])),
       "高度没变")

    # 离屏画一遍：常驻面板里真正跑的就是这条路径
    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, 360,
                              int(plan['height']) + 40)
    cr = cairo.Context(surf)
    FG.draw(cr, m, 360, int(plan['height']) + 40)
    surf.flush()
    data = bytes(surf.get_data())
    ok("draw 不抛异常且画了东西", len(data) > 0, "空画布")
    # 背景是固定的深色，左上角应该是它
    px = data[0:4]                      # ARGB32 小端：B G R A
    ok("画布底色是 GRAPH_BG（深色）", max(px[0:3]) < 60, str(list(px)))
    ok("节点区不是纯底色（画了内容）",
       len(set(data)) > 8, "像素种类太少")

    # 空栈也要能画（提示语那条分支）
    _i2, empty = new_layer("空")
    me = FG.collect(empty)
    surf2 = cairo.ImageSurface(cairo.FORMAT_ARGB32, 360, 300)
    FG.draw(cairo.Context(surf2), me, 360, 300)
    ok("空栈也能画（提示语分支）", True)

    # 长标题截断
    cr2 = cairo.Context(cairo.ImageSurface(cairo.FORMAT_ARGB32, 10, 10))
    cr2.select_font_face("Sans", 0, 0)
    cr2.set_font_size(10)
    short = FG._fit(cr2, 'x' * 200, 40)
    ok("超宽文字被省略号截断", short.endswith('…') and len(short) < 200, short)

    print("== D 面板构建（无显示也能搭起来）==")
    win = FG.build_panel(_img, lyr, FG.collect(lyr))
    ok("build_panel 返回 Gtk.Window", isinstance(win, Gtk.Window),
       type(win).__name__)
    ok("窗口标题走翻译表", win.get_title() == FG._('Filter Stack'),
       win.get_title())
    ok("面板挂上了轮询计时器", FG._PANEL.get('timer') is not None, "没有计时器")
    win.destroy()
    ok("destroy 后单例清空", FG._PANEL.get('win') is None, "还留着引用")
    ok("destroy 后计时器已移除", FG._PANEL.get('timer') is None,
       "计时器还在，窗口关了还会继续轮询")

    print("== C 源码断言 ==")
    src = open(SRC_PATH, encoding='utf-8').read()
    ok("有 build_panel(", "def build_panel(" in src, "")
    ok("有 open_panel(", "def open_panel(" in src, "")
    ok("run() 里进嵌套主循环", "GLib.MainLoop()" in src and "loop.run()" in src,
       "run() 一返回插件进程就被收掉，窗口会闪退")
    ok("面板以 block=True 打开", "block=True)" in src, "")
    ok("自建窗口 show_all", "Gtk.Window.new(" in src and "show_all(" in src, "")
    ok("用的是共享皮肤", "lb_style" in src and "install_css(" in src, "")
    ok("没有 GEGL to_xml（那玩意儿在 3.2 会段错误）",
       "to_xml" not in src, "别把崩溃点写回来")
    ok("轮询间隔存在", "POLL_MS" in src, "")
    ok("菜单挂在 Tools", "<Image>/SuperMrWang/Tools" in src, "")

    print()
    for f in FAIL:
        print("  - " + f)
    # 这个脚本是 exec 进 python-fu 跑的：raise SystemExit 会让 GIMP 报
    # 「Plug-in crashed」，失败原因反而被当成崩溃。用 runner 认的格式收尾。
    print("PASS %d FAIL %d" % (OK, len(FAIL)))


main()
