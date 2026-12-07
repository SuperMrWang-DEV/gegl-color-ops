# -*- coding: utf-8 -*-
"""GIMP 侧回归：texture-restore 插件（质感还原 / 防塑料脸）。

检查 7 件事：
1. 结构：磨皮层（高斯）+ 质感层（高通 / 颗粒合并 / 不透明度）+ 两张蒙版；
2. 蒙版：皮肤模式只在皮肤上涂；整层模式全白；瑕疵处蒙版低于平坦皮肤；
3. 恒等：质感量 0 时合成 = 纯磨皮；
4. 生效：质感量 100 时细纹理回来（梯度能量上升）；
5. 参数：detail / pore / protect 写入蒙版语义；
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
        if os.path.exists(os.path.join(c, "plugin", "texture-restore",
                                       "texture-restore.py")):
            return c
    return os.getcwd()


REPO = _find_repo()
sys.path.insert(0, os.path.join(REPO, "plugin", "_shared"))


def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


TR = _load("texture_restore", os.path.join(REPO, "plugin", "texture-restore",
                                           "texture-restore.py"))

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
DARK = (30 / 255.0, 20 / 255.0, 15 / 255.0)


def _pixel(x, y, kind="skin"):
    if kind == "skin":
        v = list(SKIN)
        if (x - W // 2) ** 2 + (y - H // 2) ** 2 <= 5 ** 2:
            v = [c - 0.25 for c in v]
    elif kind == "texture":
        d = (8 / 255.0) if (x + y) % 2 == 0 else (-8 / 255.0)
        v = [min(1.0, max(0.0, c + d)) for c in SKIN]
    elif kind == "spot":
        # 平坦皮肤 + 两处瑕疵：中心红痘、右下黑斑
        v = list(SKIN)
        if (x - 16) ** 2 + (y - 16) ** 2 <= 3 ** 2:
            v = [210 / 255.0, 90 / 255.0, 90 / 255.0]
        elif (x - 48) ** 2 + (y - 48) ** 2 <= 3 ** 2:
            v = list(DARK)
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


def mask_pixels(mask, w=W, h=H):
    raw = mask.get_buffer().get(Gegl.Rectangle.new(0, 0, w, h), 1.0,
                                "Y float", Gegl.AbyssPolicy.NONE)
    d = array.array('f')
    d.frombytes(bytes(bytearray(raw)))
    return d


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


def two_layers(img, out):
    """返回 (质感层, 磨皮层)：组内和非组模式都能取到。"""
    if out.is_group():
        c = out.get_children()
        if len(c) == 2:
            return c[0], c[1]
    ls = [l for l in img.get_layers() if l.get_name() != "base"]
    return ls[0], ls[1]


# ---- 1. 结构 ----------------------------------------------------------------

print("\n[1] 生成结构")
img, base = make_image()
out = TR.restore(img, base, radius=5.0, detail=2.0, texture=35.0,
                 skin_only=True, make_group=False)
tex, low = two_layers(img, out)
check(len(two_layers(img, out)) == 2, "生成两层", len(two_layers(img, out)))
check(not low.is_group() and not tex.is_group(), "两层都是栅格层")
low_names = [f.get_operation_name() for f in low.get_filters()]
tex_names = [f.get_operation_name() for f in tex.get_filters()]
check("gegl:gaussian-blur" in low_names, "磨皮层挂高斯滤镜", low_names)
check("gegl:high-pass" in tex_names, "质感层挂高通滤镜", tex_names)
check(tex.get_mode() == Gimp.LayerMode.GRAIN_MERGE, "质感层 = 颗粒合并")
check(abs(tex.get_opacity() - 35.0) < 1e-6, "质感量写入不透明度",
      tex.get_opacity())
check(low.get_mask() is not None and tex.get_mask() is not None,
      "两层都带蒙版")

filt = [f for f in tex.get_filters()
        if f.get_operation_name() == "gegl:high-pass"][0]
cfg = filt.get_config()
check(abs(cfg.get_property("std-dev") - 2.0) < 1e-6,
      "细节半径写入", cfg.get_property("std-dev"))
check(abs(cfg.get_property("contrast") - 2.0) < 1e-6,
      "高通 contrast = 2（能拼回原图）", cfg.get_property("contrast"))

# ---- 2. 蒙版内容 ------------------------------------------------------------

print("\n[2] 蒙版内容")
low_mp = mask_pixels(low.get_mask())
tex_mp = mask_pixels(tex.get_mask())
check(min(low_mp) > 0.5, "磨皮蒙版：皮肤区白", min(low_mp))
img_b, base_b = make_image(kind="blue")
out_b = TR.restore(img_b, base_b, skin_only=True, make_group=False)
tex_b, low_b = two_layers(img_b, out_b)
check(max(mask_pixels(low_b.get_mask())) < 0.05,
      "蓝天背景：磨皮蒙版全黑")
check(max(mask_pixels(tex_b.get_mask())) < 0.05,
      "蓝天背景：质感蒙版全黑")
img_w, base_w = make_image(kind="flat")
out_w = TR.restore(img_w, base_w, skin_only=False, make_group=False)
tex_w, low_w = two_layers(img_w, out_w)
check(min(mask_pixels(low_w.get_mask())) > 0.95,
      "整层模式：磨皮蒙版全白")
check(min(mask_pixels(tex_w.get_mask())) > 0.95,
      "整层模式：质感蒙版全白")

print("\n[3] 瑕疵抑制")
img_s, base_s = make_image(kind="spot")
out_s = TR.restore(img_s, base_s, skin_only=False, detail=2.0,
                   pore=0.035, protect=0.15, make_group=False)
tex_s, _ = two_layers(img_s, out_s)
m_s = mask_pixels(tex_s.get_mask())
flat = m_s[32 * W + 32]
red = m_s[16 * W + 16]
dark = m_s[48 * W + 48]
check(flat > 0.5, "平坦皮肤质感蒙版白", flat)
check(red < flat * 0.6, "红痘处质感蒙版被压", (red, flat))
check(dark < flat * 0.6, "黑斑处质感蒙版被压", (dark, flat))

# ---- 4. 恒等 ----------------------------------------------------------------

print("\n[4] 恒等：质感量 0 = 纯磨皮")
img0, base0 = make_image(kind="texture")
out0 = TR.restore(img0, base0, radius=5.0, detail=2.0, texture=0.0,
                  skin_only=False, make_group=False)
zero = flatten(img0)
# 只留磨皮层再合成一次
tex0, _ = two_layers(img0, out0)
tex0.set_visible(False)
Gimp.displays_flush()
smooth_only = flatten(img0)
tex0.set_visible(True)
check(worst_rgb(zero, smooth_only) < 0.02,
      "纹理层不透明度 0 时合成不变", worst_rgb(zero, smooth_only))

# ---- 5. 生效 ----------------------------------------------------------------

print("\n[5] 生效：细纹理回来")
img1, base1 = make_image(kind="texture")
before = read(base1)
TR.restore(img1, base1, radius=5.0, detail=2.0, texture=100.0,
           skin_only=False, make_group=False)
after = flatten(img1)
e_before, e_smooth, e_after = (grad_energy(before),
                               grad_energy(smooth_only),
                               grad_energy(after))
check(e_after > e_smooth * 1.3, "质感叠回后梯度能量上升",
      (e_smooth, e_after))
check(e_after < e_before * 1.1, "不会把原图纹理全部夸张放大",
      (e_before, e_after))

# ---- 6. alpha ---------------------------------------------------------------

print("\n[6] 透明通道")
img4, base4 = make_image(with_alpha=True)
out4 = TR.restore(img4, base4, skin_only=True, make_group=True)
check(out4.is_group(), "带 alpha 时自动建组")
t4, l4 = two_layers(img4, out4)
check(len(out4.get_children()) == 2, "组内仍是两层",
      len(out4.get_children()))
check(t4.get_mask() is not None and l4.get_mask() is not None,
      "组内两层都带蒙版")

# ---- 7. 输入校验 ------------------------------------------------------------

print("\n[7] 输入校验")
img5 = Gimp.Image.new(32, 32, Gimp.ImageBaseType.RGB)
grp = Gimp.GroupLayer.new(img5, "grp")
img5.insert_layer(grp, None, 0)
rejected = False
try:
    TR.restore(img5, grp)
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
