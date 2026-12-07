# -*- coding: utf-8 -*-
"""GIMP 侧回归：surface-blur 插件（表面磨皮 / 保边模糊）。

检查 7 件事：
1. 结构：磨皮层 + gegl:bilateral-filter 滤镜 + 蒙版，参数写入；
2. 蒙版：肤色模式只在皮肤上涂（暗斑处白、平坦处有值）；整层模式全白；
3. 恒等：蒙版涂黑后合成 = 原图；
4. 生效：皮肤区噪声被平滑（梯度能量下降）；
5. 保边：强边缘两侧色差基本保持；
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
        if os.path.exists(os.path.join(c, "plugin", "surface-blur",
                                       "surface-blur.py")):
            return c
    return os.getcwd()


REPO = _find_repo()
sys.path.insert(0, os.path.join(REPO, "plugin", "_shared"))


def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


SB = _load("surface_blur", os.path.join(REPO, "plugin", "surface-blur",
                                        "surface-blur.py"))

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
    elif kind == "edge":
        v = list(SKIN) if x < W // 2 else list(DARK)
    elif kind == "blue":
        v = [100 / 255.0, 150 / 255.0, 220 / 255.0]
    elif kind == "texture":
        # 低幅度交替纹理：真实皮肤细纹，保边滤波应当抹平它
        d = (8 / 255.0) if (x + y) % 2 == 0 else (-8 / 255.0)
        v = [min(1.0, max(0.0, c + d)) for c in SKIN]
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


def rendered(layer, w=W, h=H):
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
out = SB.surface_blur(img, base, radius=5.0, preserve=8.0,
                      skin_only=True, make_group=False)
lay = layer_of(out)
check(not lay.is_group(), "磨皮层是栅格层")
names = [f.get_operation_name() for f in lay.get_filters()]
check("gegl:bilateral-filter" in names, "挂了双边滤波滤镜", names)
filt = [f for f in lay.get_filters()
        if f.get_operation_name() == "gegl:bilateral-filter"][0]
cfg = filt.get_config()
check(abs(cfg.get_property("blur-radius") - 5.0) < 1e-6,
      "半径参数写入", cfg.get_property("blur-radius"))
check(abs(cfg.get_property("edge-preservation") - 8.0) < 1e-6,
      "边缘保护参数写入", cfg.get_property("edge-preservation"))
mask = lay.get_mask()
check(mask is not None, "层带蒙版")

# ---- 2. 蒙版内容 ------------------------------------------------------------

print("\n[2] 蒙版内容")
mp = mask_pixels(mask)
spot = mp[(H // 2) * W + (W // 2)]
corner = mp[3 * W + 3]
check(spot > 0.5, "皮肤暗斑处蒙版白", spot)
check(corner > 0.5, "皮肤平坦处蒙版也白（整块皮肤都磨）", corner)
img_b, base_b = make_image(kind="blue")
out_b = SB.surface_blur(img_b, base_b, skin_only=True, make_group=False)
mp_b = mask_pixels(layer_of(out_b).get_mask())
check(max(mp_b) < 0.05, "蓝天背景蒙版全黑", max(mp_b))
img_w, base_w = make_image()
out_w = SB.surface_blur(img_w, base_w, skin_only=False, make_group=False)
mp_w = mask_pixels(layer_of(out_w).get_mask())
check(min(mp_w) > 0.95, "整层模式蒙版全白", min(mp_w))

# ---- 3. 恒等 ----------------------------------------------------------------

print("\n[3] 恒等")
original = read(base)
paint_mask_black(mask)
Gimp.displays_flush()
after_black = flatten(img)
check(worst_rgb(original, after_black) < 0.02,
      "蒙版涂黑后 = 原图", worst_rgb(original, after_black))

# ---- 4. 生效 ----------------------------------------------------------------

print("\n[4] 生效")
img2, base2 = make_image(kind="texture")
tex_before = read(base2)
out2 = SB.surface_blur(img2, base2, radius=5.0, preserve=8.0,
                       skin_only=False, make_group=False)
res2 = rendered(layer_of(out2))
check(grad_energy(res2) < grad_energy(tex_before) * 0.7,
      "皮肤细纹被抹平（梯度能量下降）",
      (grad_energy(tex_before), grad_energy(res2)))

# ---- 5. 保边 ----------------------------------------------------------------

print("\n[5] 保边")
img3, base3 = make_image(kind="edge")
out3 = SB.surface_blur(img3, base3, radius=4.0, preserve=8.0,
                       skin_only=False, make_group=False)
res3 = rendered(layer_of(out3))
def col_diff(px, x0, x1, yy=H // 2):
    return abs(px[(yy * W + x0) * 4] - px[(yy * W + x1) * 4])
orig_edge = col_diff(read(base3), W // 2 - 2, W // 2 + 2)
res_edge = col_diff(res3, W // 2 - 2, W // 2 + 2)
check(res_edge > orig_edge * 0.6, "强边缘两侧色差保持", (orig_edge, res_edge))
check(res3[(H // 2 * W + (W // 2 - 4)) * 4] > 0.6,
      "皮肤侧未被拉向深色", res3[(H // 2 * W + (W // 2 - 4)) * 4])

# ---- 6. alpha ---------------------------------------------------------------

print("\n[6] 透明通道")
img4, base4 = make_image(with_alpha=True)
out4 = SB.surface_blur(img4, base4, skin_only=True, make_group=True)
check(out4.is_group(), "带 alpha 时自动建组")
check(layer_of(out4).get_mask() is not None, "组内磨皮层带蒙版")
check(any(f.get_operation_name() == "gegl:bilateral-filter"
          for f in layer_of(out4).get_filters()), "组内滤镜仍在")

# ---- 7. 输入校验 ------------------------------------------------------------

print("\n[7] 输入校验")
img5 = Gimp.Image.new(32, 32, Gimp.ImageBaseType.RGB)
grp = Gimp.GroupLayer.new(img5, "grp")
img5.insert_layer(grp, None, 0)
rejected = False
try:
    SB.surface_blur(img5, grp)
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
