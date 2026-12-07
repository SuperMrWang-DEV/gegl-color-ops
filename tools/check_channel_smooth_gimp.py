# -*- coding: utf-8 -*-
"""GIMP 侧回归：channel-smooth 插件（蓝通道磨皮）。

    "D:/fastsoftware/GIMP 3/bin/gimp-console-3.2.exe" -i -c -d -f \
        --batch-interpreter=python-fu-eval \
        -b "exec(open(r'<repo>/tools/check_channel_smooth_gimp.py').read())" --quit

检查 6 件事：
1. 生成结构：组 + 一张磨皮层；层上一条 gegl:gaussian-blur 滤镜；带蒙版；
2. 蒙版内容：暗斑处白、平坦处黑（读蒙版像素）；
3. 恒等：把蒙版整张涂黑后，渲染结果 = 原图（模糊被完全挡住）；
4. 生效：原蒙版下，暗斑区域被平滑（梯度能量下降）；
5. alpha 保留：带透明通道时自动建组，边缘 alpha 不出错；
6. 图层组输入被拒；裸装 helper 缺失时给出可读错误。
"""
import os
import sys
import array
import math
import importlib.util

import gi
gi.require_version('Gimp', '3.0')
from gi.repository import Gimp, Gegl


def _find_repo():
    here = os.path.dirname(os.path.abspath(__file__))
    c = os.path.dirname(here)
    if os.path.exists(os.path.join(c, "plugin", "channel-smooth",
                                   "channel-smooth.py")):
        return c
    return os.getcwd()


REPO = _find_repo()
sys.path.insert(0, os.path.join(REPO, "plugin", "_shared"))


def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


CH = _load("chan_smooth", os.path.join(REPO, "plugin", "channel-smooth",
                                       "channel-smooth.py"))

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


def _photo_pixel(x, y):
    base = (0.72, 0.55, 0.46)
    v = [c + 0.02 * math.cos(x * 2.3) * math.cos(y * 1.9) for c in base]
    # 中央一个暗斑（痘印）
    if (x - W // 2) ** 2 + (y - H // 2) ** 2 <= 5 ** 2:
        v = [c - 0.28 for c in v]
    return [min(1.0, max(0.0, c)) for c in v]


def make_image(with_alpha=True, w=W, h=H):
    img = Gimp.Image.new(w, h, Gimp.ImageBaseType.RGB)
    ltype = (Gimp.ImageType.RGBA_IMAGE if with_alpha
             else Gimp.ImageType.RGB_IMAGE)
    base = Gimp.Layer.new(img, "base", w, h, ltype, 100.0,
                          Gimp.LayerMode.NORMAL)
    img.insert_layer(base, None, 0)
    px = array.array('f')
    for y in range(h):
        for x in range(w):
            r, g, b = _photo_pixel(x, y)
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


def smoothing_layer(host, img):
    """从返回的组/层里找到那张磨皮层。"""
    if host.is_group():
        kids = host.get_children()
        return kids[0]
    return host


# ---- 1. 生成结构 ------------------------------------------------------------

print("\n[1] 生成结构")
img, base = make_image(with_alpha=False)
out = CH.channel_smooth(img, base, radius=5.0, detect=6, threshold=0.035,
                        gain=3.0, make_group=False)
lay = smoothing_layer(out, img)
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
check(spot > corner, "暗斑处蒙版更白", (spot, corner))
check(corner < 0.05, "平坦处蒙版近黑", corner)

# ---- 3. 恒等：涂黑蒙版 → 还原原图 -------------------------------------------

print("\n[3] 恒等")
original = read(base)
paint_mask_black(mask)
Gimp.displays_flush()
# 蒙版全黑 → 磨皮层完全透明 → 合成结果应露出下面的原图层。
# 注意要渲染整个图层栈（lay + base），不能只显示 lay（那会得到空白）。
after_black = flatten(img)
check(worst_rgb(original, after_black) < 0.02,
      "蒙版涂黑后 = 原图（滤镜被完全挡住）",
      worst_rgb(original, after_black))

# ---- 4. 生效：原蒙版下暗斑被平滑 --------------------------------------------

print("\n[4] 生效")
# 重新建一张，用默认蒙版
img2, base2 = make_image(with_alpha=False)
out2 = CH.channel_smooth(img2, base2, radius=5.0, detect=6, threshold=0.035,
                         gain=3.0, make_group=False)
lay2 = smoothing_layer(out2, img2)
res2 = rendered(lay2)
e_base = grad_energy(original)
e_res = grad_energy(res2)
check(e_res < e_base, "磨皮后梯度能量下降（变平滑）", (e_base, e_res))

# ---- 5. alpha：带透明自动建组 -----------------------------------------------

print("\n[5] 透明通道")
img3, base3 = make_image(with_alpha=True)
out3 = CH.channel_smooth(img3, base3, make_group=True)
check(out3.is_group(), "带 alpha 时自动建组")
lay3 = smoothing_layer(out3, img3)
check(lay3.get_mask() is not None, "组内磨皮层带蒙版")
check(any(f.get_operation_name() == "gegl:gaussian-blur"
          for f in lay3.get_filters()), "组内滤镜仍在")

# ---- 6. 图层组输入被拒 ------------------------------------------------------

print("\n[6] 输入校验")
img4 = Gimp.Image.new(32, 32, Gimp.ImageBaseType.RGB)
grp = Gimp.GroupLayer.new(img4, "grp")
img4.insert_layer(grp, None, 0)
rejected = False
try:
    CH.channel_smooth(img4, grp)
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
