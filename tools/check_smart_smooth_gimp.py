# -*- coding: utf-8 -*-
"""GIMP 侧回归：smart-smooth 插件（智能磨皮 / 肤色选区）。

    "D:/fastsoftware/GIMP 3/bin/gimp-console-3.2.exe" -i -c -d -f \
        --batch-interpreter=python-fu-eval \
        -b "exec(open(r'<repo>/tools/check_smart_smooth_gimp.py').read())" --quit

检查 7 件事：
1. 生成结构：磨皮层；层上一条 gegl:gaussian-blur；带蒙版；
2. 蒙版内容：肤色暗斑处白、平坦处黑；非肤色处一片黑；
3. 恒等：把蒙版整张涂黑后，渲染结果 = 原图；
4. 生效：原蒙版下暗斑被平滑（梯度能量下降）；
5. 五官护栏：开启后大边缘处的蒙版变暗；
6. alpha 保留：带透明通道时自动建组；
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
        if os.path.exists(os.path.join(c, "plugin", "smart-smooth",
                                       "smart-smooth.py")):
            return c
    return os.getcwd()


REPO = _find_repo()
sys.path.insert(0, os.path.join(REPO, "plugin", "_shared"))


def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


SS = _load("smart_smooth", os.path.join(REPO, "plugin", "smart-smooth",
                                        "smart-smooth.py"))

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
SPOT = (150 / 255.0, 120 / 255.0, 90 / 255.0)
BLUE = (100 / 255.0, 150 / 255.0, 220 / 255.0)
BLUE_SPOT = (60 / 255.0, 100 / 255.0, 170 / 255.0)


def _pixel(x, y, kind="skin"):
    if kind == "skin":
        v = list(SKIN)
        if (x - W // 2) ** 2 + (y - H // 2) ** 2 <= 5 ** 2:
            v = list(SPOT)
    elif kind == "blue":
        v = list(BLUE)
        if (x - W // 2) ** 2 + (y - H // 2) ** 2 <= 5 ** 2:
            v = list(BLUE_SPOT)
    else:
        v = list(SKIN if x < W // 2 else (10 / 255.0,) * 3)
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


def rendered(layer, w=W, h=H):
    """渲染单层的滤镜结果（get_buffer 拿到的是未过滤镜的原始像素）。"""
    img = layer.get_image()
    states = []
    for l in img.get_layers():
        states.append((l, l.get_visible()))
        if l.is_group():
            for k in l.get_children():
                states.append((k, k.get_visible()))
    for l in img.get_layers():
        if l.is_group():
            l.set_visible(True)
            for k in l.get_children():
                k.set_visible(k is layer)
        else:
            l.set_visible(l is layer)
    d = flatten(img)
    for l, v in states:
        l.set_visible(v)
    return d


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


def layer_of(host):
    if host.is_group():
        return host.get_children()[0]
    return host


# ---- 1. 结构 ----------------------------------------------------------------

print("\n[1] 生成结构")
img, base = make_image()
out = SS.smart_smooth(img, base, radius=5.0, threshold=0.035, gain=3.0,
                      skin=0.5, preserve=0.8, make_group=False)
lay = layer_of(out)
check(lay is not None, "产出一张层")
check(not lay.is_group(), "磨皮层是栅格层")
names = [f.get_operation_name() for f in lay.get_filters()]
check("gegl:gaussian-blur" in names, "挂了高斯模糊滤镜", names)
mask = lay.get_mask()
check(mask is not None, "层带蒙版")

# ---- 2. 蒙版内容 ------------------------------------------------------------

print("\n[2] 蒙版内容")
mp = mask_pixels(mask)
spot = mp[(H // 2) * W + (W // 2)]
corner = mp[3 * W + 3]
check(spot > corner + 0.05, "肤色暗斑处蒙版更白", (spot, corner))
check(corner < 0.05, "平坦处蒙版近黑", corner)

# ---- 3. 恒等 ----------------------------------------------------------------

print("\n[3] 恒等")
original = read(base)
paint_mask_black(mask)
Gimp.displays_flush()
after_black = flatten(img)
check(worst_rgb(original, after_black) < 0.02,
      "蒙版涂黑后 = 原图（滤镜被完全挡住）",
      worst_rgb(original, after_black))

# ---- 4. 生效 ----------------------------------------------------------------

print("\n[4] 生效")
img2, base2 = make_image()
out2 = SS.smart_smooth(img2, base2, radius=5.0, make_group=False)
res2 = rendered(layer_of(out2))
e_base = grad_energy(original)
e_res = grad_energy(res2)
check(e_res < e_base, "磨皮后梯度能量下降（变平滑）", (e_base, e_res))

# ---- 5. 皮肤外不动 ----------------------------------------------------------

print("\n[5] 非肤色区域")
img3, base3 = make_image(kind="blue")
out3 = SS.smart_smooth(img3, base3, radius=5.0, make_group=False)
lay3 = layer_of(out3)
mp3 = mask_pixels(lay3.get_mask())
check(max(mp3) < 0.02, "非肤色区域蒙版全黑", max(mp3))
check(worst_rgb(read(base3), flatten(img3)) < 0.02,
      "非肤色区域渲染结果 = 原图",
      worst_rgb(read(base3), flatten(img3)))

# ---- 6. 五官护栏 ------------------------------------------------------------

print("\n[6] 五官护栏")
img4, base4 = make_image(kind="edge")
open_out = SS.smart_smooth(img4, base4, radius=6.0, preserve=0.0,
                           make_group=False)
open_mp = mask_pixels(layer_of(open_out).get_mask())
img5, base5 = make_image(kind="edge")
guard_out = SS.smart_smooth(img5, base5, radius=6.0, preserve=1.0,
                            make_group=False)
guard_mp = mask_pixels(layer_of(guard_out).get_mask())
idx = (H // 2 - 2) * W + (W // 2 - 6)
check(open_mp[idx] > 0.02, "护栏关闭时大边缘会被磨", open_mp[idx])
check(guard_mp[idx] < open_mp[idx],
      "护栏开启后大边缘蒙版变暗", (open_mp[idx], guard_mp[idx]))

# ---- 7. alpha 与输入校验 ----------------------------------------------------

print("\n[7] 透明通道与输入校验")
img6, base6 = make_image(with_alpha=True)
out6 = SS.smart_smooth(img6, base6, make_group=True)
check(out6.is_group(), "带 alpha 时自动建组")
lay6 = layer_of(out6)
check(lay6.get_mask() is not None, "组内磨皮层带蒙版")
check(any(f.get_operation_name() == "gegl:gaussian-blur"
          for f in lay6.get_filters()), "组内滤镜仍在")

img7 = Gimp.Image.new(32, 32, Gimp.ImageBaseType.RGB)
grp = Gimp.GroupLayer.new(img7, "grp")
img7.insert_layer(grp, None, 0)
rejected = False
try:
    SS.smart_smooth(img7, grp)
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
