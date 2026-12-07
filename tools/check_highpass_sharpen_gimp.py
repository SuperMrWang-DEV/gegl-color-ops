# -*- coding: utf-8 -*-
"""GIMP 侧回归：highpass-sharpen 插件（高反差保留锐化）。

检查 7 件事：
1. 结构：锐化层 + gegl:high-pass 滤镜 + 叠加模式 + 蒙版；
2. 恒等：蒙版涂黑后合成 = 原图；
3. 生效：细纹理图锐化后梯度能量上升；
4. 柔光模式：挂 SOFTLIGHT 且比叠加温和；
5. 蒙版：保护皮肤时非皮肤白、皮肤黑；整层模式全白；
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
        if os.path.exists(os.path.join(c, "plugin", "highpass-sharpen",
                                       "highpass-sharpen.py")):
            return c
    return os.getcwd()


REPO = _find_repo()
sys.path.insert(0, os.path.join(REPO, "plugin", "_shared"))


def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


HS_PLUGIN = _load("highpass_sharpen_plugin", os.path.join(
    REPO, "plugin", "highpass-sharpen", "highpass-sharpen.py"))

CHECKS = [0]
FAILS = []


def check(cond, label, detail=""):
    CHECKS[0] += 1
    if cond:
        print("  ok   %s" % label)
    else:
        print("  FAIL %s %s" % (label, detail))
        FAILS.append(label)


W, H = 64, 64
SKIN = (210 / 255.0, 170 / 255.0, 150 / 255.0)


def _pixel(x, y, kind="skin"):
    if kind == "texture":
        d = (12 / 255.0) if (x + y) % 2 == 0 else (-12 / 255.0)
        v = [min(1.0, max(0.0, c + d)) for c in SKIN]
    elif kind == "edge":
        v = list(SKIN) if x < W // 2 else [0.1, 0.08, 0.06]
    elif kind == "blue":
        v = [100 / 255.0, 150 / 255.0, 220 / 255.0]
    else:
        v = list(SKIN)
        if (x - W // 2) ** 2 + (y - H // 2) ** 2 <= 5 ** 2:
            v = [c - 0.25 for c in v]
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


def layer_of(host):
    if host.is_group():
        return host.get_children()[0]
    return [l for l in host.get_image().get_layers() if l.get_name() != "base"][0]


def mask_pixels(mask, w=W, h=H):
    raw = mask.get_buffer().get(Gegl.Rectangle.new(0, 0, w, h), 1.0,
                                "Y float", Gegl.AbyssPolicy.NONE)
    d = array.array('f')
    d.frombytes(bytes(bytearray(raw)))
    return d


def paint_mask_black(mask, w=W, h=H):
    px = array.array('f', [0.0] * (w * h))
    buf = mask.get_buffer()
    buf.set(Gegl.Rectangle.new(0, 0, w, h), "Y float", px.tobytes())
    buf.flush()
    try:
        mask.update(0, 0, w, h)
    except Exception:
        pass


def grad_energy(px, w=W, h=H):
    total, n = 0.0, 0
    for y in range(h - 1):
        for x in range(w - 1):
            i = (y * w + x) * 4
            total += abs(px[i] - px[i + 4]) + abs(px[i] - px[i + w * 4])
            n += 2
    return total / n


def worst_rgb(a, b):
    return max(abs(a[i] - b[i]) for i in range(len(a)) if i % 4 != 3)


# ---- 1. 结构 ----------------------------------------------------------------

print("\n[1] 生成结构")
img, base = make_image()
out = HS_PLUGIN.sharpen(img, base, radius=2.0, softlight=False,
                        protect_skin=True, make_group=False)
lay = layer_of(out)
check(not lay.is_group(), "锐化层是栅格层")
names = [f.get_operation_name() for f in lay.get_filters()]
check("gegl:high-pass" in names, "挂高通滤镜", names)
filt = [f for f in lay.get_filters()
        if f.get_operation_name() == "gegl:high-pass"][0]
cfg = filt.get_config()
check(abs(cfg.get_property("std-dev") - 2.0) < 1e-6,
      "半径写入", cfg.get_property("std-dev"))
check(abs(cfg.get_property("contrast") - 2.0) < 1e-6,
      "contrast = 2", cfg.get_property("contrast"))
check(lay.get_mode() == Gimp.LayerMode.OVERLAY, "默认叠加模式")
check(lay.get_mask() is not None, "层带蒙版")

# ---- 2. 恒等 ----------------------------------------------------------------

print("\n[2] 恒等")
original = read(base)
paint_mask_black(lay.get_mask())
Gimp.displays_flush()
check(worst_rgb(original, flatten(img)) < 0.02, "蒙版涂黑 = 原图",
      worst_rgb(original, flatten(img)))

# ---- 3. 生效 ----------------------------------------------------------------

print("\n[3] 生效")
img2, base2 = make_image(kind="texture")
before = read(base2)
out2 = HS_PLUGIN.sharpen(img2, base2, radius=2.0, softlight=False,
                         protect_skin=False, make_group=False)
after = flatten(img2)
e0, e1 = grad_energy(before), grad_energy(after)
check(e1 > e0 * 1.1, "锐化后梯度能量上升", (e0, e1))

# ---- 4. 柔光模式 ------------------------------------------------------------

print("\n[4] 柔光模式")
img3, base3 = make_image(kind="texture")
out3 = HS_PLUGIN.sharpen(img3, base3, radius=2.0, softlight=True,
                         protect_skin=False, make_group=False)
lay3 = layer_of(out3)
check(lay3.get_mode() == Gimp.LayerMode.SOFTLIGHT, "柔光模式生效")
e_soft = grad_energy(flatten(img3))
check(e_soft < e1, "柔光比叠加温和", (e1, e_soft))
check(e_soft > grad_energy(read(base3)), "柔光仍有锐化效果",
      (grad_energy(read(base3)), e_soft))

# ---- 5. 蒙版 ----------------------------------------------------------------

print("\n[5] 蒙版")
img_b, base_b = make_image(kind="blue")
out_b = HS_PLUGIN.sharpen(img_b, base_b, protect_skin=True, make_group=False)
mp_b = mask_pixels(layer_of(out_b).get_mask())
check(min(mp_b) > 0.95, "蓝天背景：非皮肤区蒙版白（会被锐化）", min(mp_b))
img_w, base_w = make_image()
out_w = HS_PLUGIN.sharpen(img_w, base_w, protect_skin=False, make_group=False)
mp_w = mask_pixels(layer_of(out_w).get_mask())
check(min(mp_w) > 0.95, "整层模式：蒙版全白", min(mp_w))
img_f, base_f = make_image()
out_f = HS_PLUGIN.sharpen(img_f, base_f, protect_skin=True, make_group=False)
mp_f = mask_pixels(layer_of(out_f).get_mask())
check(mp_f[3 * W + 3] < 0.05, "皮肤区蒙版黑（受保护）", mp_f[3 * W + 3])

# ---- 6. alpha ---------------------------------------------------------------

print("\n[6] 透明通道")
img4, base4 = make_image(with_alpha=True)
out4 = HS_PLUGIN.sharpen(img4, base4, protect_skin=True, make_group=True)
check(out4.is_group(), "带 alpha 时自动建组")
check(any(f.get_operation_name() == "gegl:high-pass"
          for f in layer_of(out4).get_filters()), "组内滤镜仍在")

# ---- 7. 输入校验 ------------------------------------------------------------

print("\n[7] 输入校验")
img5 = Gimp.Image.new(32, 32, Gimp.ImageBaseType.RGB)
grp = Gimp.GroupLayer.new(img5, "grp")
img5.insert_layer(grp, None, 0)
rejected = False
try:
    HS_PLUGIN.sharpen(img5, grp)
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
