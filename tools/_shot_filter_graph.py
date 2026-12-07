# -*- coding: utf-8 -*-
"""把「滤镜栈图」面板离屏画成一张 PNG，用来看排版（不开窗口、不截屏）。

    "D:/fastsoftware/GIMP 3/bin/gimp-console-3.2.exe" -i -c -d -f \
        --batch-interpreter=python-fu-eval \
        -b "exec(open(r'<repo>/tools/_shot_filter_graph.py').read())" --quit

出来的是 outputs/filter-graph/panel.png。真面板画的是同一条 draw() 路径，
所以这张图能代表实际观感（除了窗口边框与按钮）。
"""
import importlib.util
import os

import cairo
import gi
gi.require_version('Gimp', '3.0')
from gi.repository import Gimp  # noqa: E402

ROOT = os.environ.get("LB_REPO") or \
    r"C:\Users\Administrator\WorkBuddy\2026-11-10-21-12-59\SuperMrWang"
SRC = os.path.join(ROOT, "plugin", "filter-graph", "filter-graph.py")
OUT_DIR = os.path.join(ROOT, "outputs", "filter-graph")
# 仓库布局下 locale/ 在 plugin/ 上一级，指名过去才看得到中文界面
os.environ.setdefault("LB_LOCALEDIR", os.path.join(ROOT, "locale"))
WIDE = 360


def load():
    spec = importlib.util.spec_from_file_location("filter_graph", SRC)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def scene():
    """一支像 Tricks 那样的三层滤镜栈，用来当样板。"""
    img = Gimp.Image.new(64, 64, Gimp.ImageBaseType.RGB)
    lyr = Gimp.Layer.new(img, "红外模拟 2/3 · 黑白", 64, 64,
                         Gimp.ImageType.RGBA_IMAGE, 100.0, Gimp.LayerMode.NORMAL)
    img.insert_layer(lyr, None, 0)

    hs = Gimp.DrawableFilter.new(lyr, 'lb:hue-saturation', 'tint')
    lyr.append_filter(hs)
    cfg = hs.get_config()
    cfg.set_property('saturation', 0.45)
    cfg.set_property('lightness', 0.12)
    hs.set_blend_mode(Gimp.LayerMode.SOFTLIGHT)
    hs.set_opacity(0.8)
    hs.update()

    bl = Gimp.DrawableFilter.new(lyr, 'gegl:gaussian-blur', 'glow')
    lyr.append_filter(bl)
    bl.get_config().set_property('std-dev-x', 2.5)
    bl.get_config().set_property('std-dev-y', 2.5)

    gr = Gimp.DrawableFilter.new(lyr, 'lb:rgb-domain-grayscale', 'bw')
    lyr.append_filter(gr)
    gr.get_config().set_property('red', 0.32)
    gr.set_blend_mode(Gimp.LayerMode.SCREEN)
    gr.set_visible(False)
    gr.update()
    return img, lyr


def main():
    FG = load()
    img, lyr = scene()
    model = FG.collect(lyr)
    print("nodes:", [(n['op'], len(n['params']), n['visible'])
                     for n in model['nodes']])

    w = WIDE
    plan = FG.layout(model, w)
    h = int(plan['height'])
    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, w, h)
    cr = cairo.Context(surf)
    FG.draw(cr, model, w, h)
    surf.write_to_png(os.path.join(OUT_DIR, "panel.png"))
    print("OK  %s  (%dx%d)" % (os.path.join(OUT_DIR, "panel.png"), w, h))
    print("---- 复制文本 ----")
    print(FG.report_text(model))


os.makedirs(OUT_DIR, exist_ok=True)
main()
