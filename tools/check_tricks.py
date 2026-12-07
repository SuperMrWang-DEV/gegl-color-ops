#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""recipes under plugin/tricks/ —— 回归 / regression

在 GIMP 里跑（要真图层、真滤镜）：

  gimp-console-3.x -i -d -f --batch-interpreter=python-fu-eval \
    -b "exec(open(r'.../tools/check_tricks.py').read())" --quit

查三件事，每件都是踩过的坑：
  1. 每个配方建出来的图层数、命名序号、混合模式对不对；
  2. 每层的滤镜链还在（**set_opacity 会静默清掉滤镜效果**，这里量的是合成结果，
     不是 get_filters() 的长度，所以能抓到）；
  3. 合成结果与原图确实不同（防止「跑完了但什么都没变」）。
"""

import os
import sys
import importlib.util

from gi.repository import Gimp, Gio

ROOT = r"C:/Users/Administrator/WorkBuddy/2026-11-10-21-12-59/SuperMrWang"
PLUGIN = os.path.join(ROOT, "plugin", "tricks", "tricks.py")
SRC = r"D:/fastsoftware/GIMP 3/share/gimp/3.0/images/gimp-splash.png"

PASS = 0
FAIL = 0


def ok(cond, what):
    global PASS, FAIL
    if cond:
        PASS += 1
    else:
        FAIL += 1
        print("FAIL  %s" % what)


def load_module():
    spec = importlib.util.spec_from_file_location("tricks_check", PLUGIN)
    mod = importlib.util.module_from_spec(spec)
    sys.modules["tricks_check"] = mod
    spec.loader.exec_module(mod)
    return mod


def sample(layer, n=9):
    """在图上取 n×n 个点，返回平均色（避免只看一个像素被局部骗到）。"""
    w, h = layer.get_width(), layer.get_height()
    tot = [0.0, 0.0, 0.0]
    cnt = 0
    for i in range(n):
        for j in range(n):
            x = int(w * (i + 0.5) / n)
            y = int(h * (j + 0.5) / n)
            c = layer.get_pixel(x, y).get_rgba_with_space()
            tot[0] += c[0]
            tot[1] += c[1]
            tot[2] += c[2]
            cnt += 1
    return tuple(v / cnt for v in tot)


def dist(a, b):
    return sum(abs(x - y) for x, y in zip(a, b)) / 3.0


def sat(c):
    return max(c[:3]) - min(c[:3])


def luma(c):
    return sum(c[:3]) / 3.0


def run_recipe(m, recipe):
    img = Gimp.file_load(Gimp.RunMode.NONINTERACTIVE, Gio.File.new_for_path(SRC))
    base = img.get_layers()[0]
    before = sample(base)
    created = recipe["apply"](img, base, m.default_state(recipe))
    # 先拍快照再合并：merge_visible_layers 会把这些图层吃掉，之后再看就是死对象。
    snap = [(c.get_name(), int(c.get_mode()), len(c.get_filters()))
            for c in created]
    flat = img.merge_visible_layers(Gimp.MergeType.CLIP_TO_IMAGE)
    after = sample(flat)
    return img, snap, before, after, flat


def check_infrared(m):
    r = m.BY_KEY["infrared"]
    img, snap, before, after, flat = run_recipe(m, r)
    ok(len(snap) == 2, "infrared: 两层（通道混合器 + 黑白）")
    ok("1/3" in snap[0][0], "infrared: 第一层带 1/3")
    ok("2/3" in snap[1][0], "infrared: 第二层带 2/3")
    ok(snap[1][1] == int(Gimp.LayerMode.SCREEN), "infrared: 顶层是滤色")
    ok(snap[0][2] == 1, "infrared: 底层一条滤镜（%d）" % snap[0][2])
    ok(snap[1][2] == 2, "infrared: 顶层两条滤镜（%d）" % snap[1][2])
    ok(dist(before, after) > 0.005,
       "infrared: 合成结果与原图不同（%.4f）" % dist(before, after))
    Gimp.Image.delete(img)


def check_sketch(m):
    r = m.BY_KEY["sketch"]
    img, snap, before, after, flat = run_recipe(m, r)
    ok(len(snap) == 2, "sketch: 两层（去色底 + 减淡层）")
    ok("1/2" in snap[0][0], "sketch: 底层带 1/2")
    ok("2/2" in snap[1][0], "sketch: 顶层带 2/2")
    ok(snap[1][1] == int(Gimp.LayerMode.DODGE), "sketch: 顶层是颜色减淡")
    ok(snap[1][2] >= 2, "sketch: 顶层反相 + 模糊都在（%d）" % snap[1][2])
    # 真线稿的标志：整体被推到接近白，而不是粉彩或原图
    ok(sum(after) / 3.0 > 0.7,
       "sketch: 背景被推到白（亮度 %.3f）" % (sum(after) / 3.0))
    Gimp.Image.delete(img)


def distinct_channels(layer, n=24):
    """采样 n×n 个点，返回「单通道不同取值的最大个数」——posterize 的指纹。"""
    w, h = layer.get_width(), layer.get_height()
    cols = [set(), set(), set()]
    for i in range(n):
        for j in range(n):
            x = int(w * (i + 0.5) / n)
            y = int(h * (j + 0.5) / n)
            c = layer.get_pixel(x, y).get_rgba_with_space()
            for k in range(3):
                cols[k].add(round(c[k] * 255))
    return max(len(s) for s in cols)


def check_bleach(m):
    r = m.BY_KEY["bleach"]
    img, snap, before, after, flat = run_recipe(m, r)
    ok(len(snap) == 2, "bleach: 两层")
    ok("1/2" in snap[0][0] and "2/2" in snap[1][0], "bleach: 层名带序号")
    ok(snap[0][1] == int(Gimp.LayerMode.OVERLAY), "bleach: 底层是叠加")
    ok(snap[1][1] == int(Gimp.LayerMode.SOFTLIGHT), "bleach: 顶层是柔光")
    ok(snap[0][2] == 2, "bleach: 底层去色 + 彩度（%d）" % snap[0][2])
    ok(snap[1][2] == 1, "bleach: 顶层反差（%d）" % snap[1][2])
    ok(dist(before, after) > 0.005,
       "bleach: 合成结果与原图不同（%.4f）" % dist(before, after))
    # 漂白的标志：彩度掉下去（不能越漂越艳）
    ok(sat(after) < sat(before),
       "bleach: 彩度下降（%.3f → %.3f）" % (sat(before), sat(after)))
    Gimp.Image.delete(img)


def check_orton(m):
    r = m.BY_KEY["orton"]
    img, snap, before, after, flat = run_recipe(m, r)
    ok(len(snap) == 1, "orton: 一层")
    ok(snap[0][1] == int(Gimp.LayerMode.SCREEN), "orton: 是滤色")
    ok(snap[0][2] == 2, "orton: 模糊 + 压白点（%d）" % snap[0][2])
    ok(luma(after) > luma(before) + 0.01,
       "orton: 整体提亮（%.3f → %.3f）" % (luma(before), luma(after)))
    # 压白点就是为了不炸：滤色后还该有层次，不能糊成纯白
    ok(luma(after) < 0.93,
       "orton: 没有炸成白（亮度 %.3f）" % luma(after))
    Gimp.Image.delete(img)


def check_poster(m):
    r = m.BY_KEY["poster"]
    img, snap, before, after, flat = run_recipe(m, r)
    levels = int(m.default_state(r)["levels"])
    ok(len(snap) == 1, "poster: 一层")
    ok(snap[0][2] == 3, "poster: 模糊 + 分色 + 彩度（%d）" % snap[0][2])
    ok(dist(before, after) > 0.005,
       "poster: 合成结果与原图不同（%.4f）" % dist(before, after))
    n = distinct_channels(flat)
    # 分色后每通道的取值数应该塌到 levels 附近；浮点往返会多几个，放宽到 2x
    ok(n <= levels * 2 + 4,
       "poster: 通道被量化（%d 级 → 实测 %d 个取值）" % (levels, n))
    Gimp.Image.delete(img)


def check_faded(m):
    r = m.BY_KEY["faded"]
    img, snap, before, after, flat = run_recipe(m, r)
    ok(len(snap) == 1, "faded: 一层")
    ok(snap[0][2] == 3, "faded: 抬黑 + 去色 + 偏暖（%d）" % snap[0][2])
    ok(dist(before, after) > 0.005,
       "faded: 合成结果与原图不同（%.4f）" % dist(before, after))
    ok(sat(after) < sat(before),
       "faded: 彩度下降（%.3f → %.3f）" % (sat(before), sat(after)))
    # 偏暖 = 红比蓝多出来
    ok((after[0] - after[2]) > (before[0] - before[2]),
       "faded: 整体偏暖（R−B %.3f → %.3f）"
       % (before[0] - before[2], after[0] - after[2]))
    Gimp.Image.delete(img)


def check_guards(m):
    img = Gimp.Image.new(64, 64, Gimp.ImageBaseType.RGB)
    lay = Gimp.Layer.new(img, "src", 64, 64, Gimp.ImageType.RGB_IMAGE,
                         100, Gimp.LayerMode.NORMAL)
    img.insert_layer(lay, None, 0)
    grp = Gimp.GroupLayer.new(img, "grp")
    img.insert_layer(grp, None, 0)
    for r in m.RECIPES:
        try:
            r["apply"](img, grp, m.default_state(r))
            ok(False, "%s: 应当拒绝图层组" % r["key"])
        except RuntimeError:
            ok(True, "%s: 拒绝图层组" % r["key"])
    Gimp.Image.delete(img)


def main():
    m = load_module()
    ok(len(m.RECIPES) == 6, "六个配方注册")
    ok(set(m.BY_PROC) == set(["lb-plugin-tricks-infrared",
                              "lb-plugin-tricks-sketch",
                              "lb-plugin-tricks-bleach",
                              "lb-plugin-tricks-orton",
                              "lb-plugin-tricks-poster",
                              "lb-plugin-tricks-faded"]), "过程名对得上")
    check_infrared(m)
    check_sketch(m)
    check_bleach(m)
    check_orton(m)
    check_poster(m)
    check_faded(m)
    check_guards(m)
    print("PASS %d  FAIL %d" % (PASS, FAIL))


main()
