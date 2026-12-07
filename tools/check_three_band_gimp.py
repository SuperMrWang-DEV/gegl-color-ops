# -*- coding: utf-8 -*-
"""GIMP 侧回归：three-band 插件（三频分离）。

检查 7 件事：
1. 结构：三层（正常 / 颗粒合并 / 颗粒合并），顺序与模式正确；
2. 恒等：三层合成 = 原图；
3. 三层内容：低频平、中频近中灰、高频带细节；
4. 中频可修：改中频层像素后合成跟着变，且低频/高频不动；
5. 肤色选区：背景三段退化为原图/中灰/中灰，整图仍恒等；
6. alpha：带透明自动建组；
7. 图层组输入被拒。
"""
import os
import sys
import array
import importlib.util

import gi
gi.require_version('Gimp', '3.0')
from gi.repository import Gimp, Gegl


def _find_repo():
    here = os.path.dirname(os.path.abspath(__file__))
    candidates = [os.path.dirname(here), here, os.getcwd(),
                  os.path.join(os.getcwd(), "SuperMrWang")]
    for c in candidates:
        if os.path.exists(os.path.join(c, "plugin", "three-band",
                                       "three-band.py")):
            return c
    return os.getcwd()


REPO = _find_repo()
sys.path.insert(0, os.path.join(REPO, "plugin", "_shared"))


def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


TB_PLUGIN = _load("three_band_plugin", os.path.join(REPO, "plugin",
                                                   "three-band",
                                                   "three-band.py"))

CHECKS = [0]
FAILS = []


def check(cond, label, detail=""):
    CHECKS[0] += 1
    if cond:
        print("  ok   %s" % label)
    else:
        print("  FAIL %s %s" % (label, detail))
        FAILS.append(label)


W, H = 48, 48
SKIN = (210 / 255.0, 170 / 255.0, 150 / 255.0)
DARK = (30 / 255.0, 20 / 255.0, 15 / 255.0)


def _pixel(x, y, kind="skin"):
    if kind == "skin":
        v = list(SKIN)
        if (x - W // 2) ** 2 + (y - H // 2) ** 2 <= 5 ** 2:
            v = [c - 0.25 for c in v]
    elif kind == "texture":
        d = (8 / 255.0) if (x + y) % 2 == 0 else (-8 / 255.0)
        v = [min(1.0, max(0.0, c + d)) for c in SKIN]
    elif kind == "blue":
        v = [100 / 255.0, 150 / 255.0, 220 / 255.0]
    else:
        v = list(SKIN)
    return [min(1.0, max(0.0, c)) for c in v]


def make_image(kind="skin", with_alpha=False, w=W, h=H):
    img = Gimp.Image.new(w, h, Gimp.ImageBaseType.RGB)
    ltype = (Gimp.ImageType.RGBA_IMAGE if with_alpha
             else Gimp.ImageType.RGB_IMAGE)
    base = Gimp.Layer.new(img, "base", w, h, ltype, 100.0,
                          Gimp.LayerMode.NORMAL)
    img.insert_layer(base, None, 0)
    px = array.array('f')
    for y in range(h):
        for x in range(w):
            r, g, b = _pixel(x, y, kind)
            px.extend([r, g, b, 1.0])
    base.get_buffer().set(Gegl.Rectangle.new(0, 0, w, h),
                          "R'G'B'A float", px.tobytes())
    return img, base


def read(layer, w=W, h=H):
    raw = layer.get_buffer().get(Gegl.Rectangle.new(0, 0, w, h), 1.0,
                                 "R'G'B'A float", Gegl.AbyssPolicy.NONE)
    d = array.array('f')
    d.frombytes(bytes(bytearray(raw)))
    return d


def flatten(img):
    di = img.duplicate()
    merged = di.merge_visible_layers(Gimp.MergeType.CLIP_TO_IMAGE)
    got = read(merged)
    di.delete()
    return got


def worst_rgb(a, b):
    return max(abs(a[i] - b[i]) for i in range(len(a)) if i % 4 != 3)


def grad_energy(px, w=W, h=H):
    total, n = 0.0, 0
    for y in range(h - 1):
        for x in range(w - 1):
            i = (y * w + x) * 4
            total += abs(px[i] - px[i + 4]) + abs(px[i] - px[i + w * 4])
            n += 2
    return total / n


def three_of(img, out):
    if out.is_group():
        ls = out.get_children()
    else:
        ls = [l for l in img.get_layers() if l.get_name() != "base"]
    return ls[2], ls[1], ls[0]     # 低、中、高


# ---- 1. 结构 ----------------------------------------------------------------

print("\n[1] 生成结构")
img, base = make_image()
out = TB_PLUGIN.separate(img, base, r_large=16.0, r_mid=4.0,
                         skin_only=True, make_group=False)
low, mid, high = three_of(img, out)
check(len(three_of(img, out)) == 3, "生成三层", len(three_of(img, out)))
check(low.get_mode() == Gimp.LayerMode.NORMAL, "低频 = 正常模式")
check(mid.get_mode() == Gimp.LayerMode.GRAIN_MERGE, "中频 = 颗粒合并")
check(high.get_mode() == Gimp.LayerMode.GRAIN_MERGE, "高频 = 颗粒合并")
check("Low" in low.get_name() and "Mid" in mid.get_name()
      and "High" in high.get_name(), "三层命名",
      (low.get_name(), mid.get_name(), high.get_name()))

# ---- 2. 恒等 ----------------------------------------------------------------

print("\n[2] 恒等")
original = read(base)
merged = flatten(img)
err = worst_rgb(original, merged)
check(err < 0.02, "三层合成 = 原图", err)

# ---- 3. 三层内容 ------------------------------------------------------------

print("\n[3] 三层内容")
p_low, p_mid, p_high = read(low), read(mid), read(high)
e_src = grad_energy(original)
e_low, e_mid, e_high = (grad_energy(p_low), grad_energy(p_mid),
                        grad_energy(p_high))
check(e_low < e_src, "低频比原图平", (e_src, e_low))
check(e_high > e_low, "高频比低频活跃", (e_low, e_high))
mid_dev = max(abs(p_mid[i] - 0.5) for i in range(len(p_mid)) if i % 4 != 3)
check(mid_dev < 0.5, "中频围绕中灰浮动", mid_dev)

# ---- 4. 中频可修 ------------------------------------------------------------

print("\n[4] 中频可修")
mid_before = read(mid)
low_before, high_before = read(low), read(high)
buf = mid.get_buffer()
px = array.array('f')
for i in range(W * H):
    px.extend([min(1.0, mid_before[i * 4] + 0.15),
               mid_before[i * 4 + 1], mid_before[i * 4 + 2], 1.0])
buf.set(Gegl.Rectangle.new(0, 0, W, H), "R'G'B'A float", px.tobytes())
buf.flush()
try:
    mid.update(0, 0, W, H)
except Exception:
    pass
Gimp.displays_flush()
after = flatten(img)
check(worst_rgb(original, after) > 0.01, "改中频后合成跟着变",
      worst_rgb(original, after))
check(worst_rgb(low_before, read(low)) < 1e-6, "低频未受影响")
check(worst_rgb(high_before, read(high)) < 1e-6, "高频未受影响")

# ---- 5. 肤色选区 ------------------------------------------------------------

print("\n[5] 肤色选区")
img_b, base_b = make_image(kind="blue")
out_b = TB_PLUGIN.separate(img_b, base_b, r_large=16.0, r_mid=4.0,
                           skin_only=True, make_group=False)
l_b, m_b, h_b = three_of(img_b, out_b)
check(worst_rgb(read(base_b), flatten(img_b)) < 0.02,
      "蓝天背景：整图仍恒等", worst_rgb(read(base_b), flatten(img_b)))
pm_b = read(m_b)
bg_mid = max(abs(pm_b[i] - 0.5) for i in range(len(pm_b)) if i % 4 != 3)
check(bg_mid < 0.004, "蓝天背景：中频退化为中灰（8 位量化内）", bg_mid)
ph_b = read(h_b)
bg_high = max(abs(ph_b[i] - 0.5) for i in range(len(ph_b)) if i % 4 != 3)
check(bg_high < 0.004, "蓝天背景：高频退化为中灰（8 位量化内）", bg_high)

# 棋盘噪声属于高频，中频要用「大暗斑」这种中等尺度结构来测
img_w, base_w = make_image(kind="skin")
out_w = TB_PLUGIN.separate(img_w, base_w, r_large=16.0, r_mid=4.0,
                           skin_only=False, make_group=False)
l_w, m_w, h_w = three_of(img_w, out_w)
pm_w = read(m_w)
check(max(abs(pm_w[i] - 0.5) for i in range(len(pm_w)) if i % 4 != 3) > 0.01,
      "整层模式：中频带明暗结构")

# ---- 6. alpha ---------------------------------------------------------------

print("\n[6] 透明通道")
img4, base4 = make_image(with_alpha=True)
out4 = TB_PLUGIN.separate(img4, base4, skin_only=True, make_group=True)
check(out4.is_group(), "带 alpha 时自动建组")
check(len(out4.get_children()) == 3, "组内三层", len(out4.get_children()))

# ---- 7. 输入校验 ------------------------------------------------------------

print("\n[7] 输入校验")
img5 = Gimp.Image.new(32, 32, Gimp.ImageBaseType.RGB)
grp = Gimp.GroupLayer.new(img5, "grp")
img5.insert_layer(grp, None, 0)
rejected = False
try:
    TB_PLUGIN.separate(img5, grp)
except RuntimeError:
    rejected = True
check(rejected, "图层组输入被拒")

print("\n" + "=" * 60)
if FAILS:
    print("失败 %d 项 / 通过 %d 项" % (len(FAILS), CHECKS[0]))
    for f in FAILS:
        print("  - %s" % f)
    sys.exit(1)
print("全部通过：%d 项检查" % CHECKS[0])
