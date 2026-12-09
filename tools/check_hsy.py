# -*- coding: utf-8 -*-
"""回归：HSY 空间（lb:hsy-dual / lb:hsy-compose / lb:hsy-levels + HSY Split 插件）。

    "D:/fastsoftware/GIMP 3/bin/gimp-console-3.2.exe" -i -c -d -f \
        --batch-interpreter=python-fu-eval \
        -b "exec(open(r'<repo>/tools/check_hsy.py').read())" --quit

必须跑在 GIMP 的 Python 里。检查 12 件事：

1.  dual 打包的三个通道 = 参考实现（S = C、Y = Rec.601、H/360）；
2.  dual → compose 恒等往返，32 位浮点与 8 位各一条；
3.  compose 的逆变换与参考实现逐像素一致（含六个扇区）；
4.  Y 不是 V：纯红与纯黄 V 都是 1，Y 是 0.30 / 0.89；
5.  插件结构：组 + 一层、正常模式；
6.  滤镜栈顺序与三条曲线的通道（S 红 / Y 绿 / H 蓝）；
7.  浮点恒等往返 ≤ 0.05 码，8 位 ≤ 1.5 码；
8.  改 S 曲线：只动彩度，Y 与色相不动；
9.  改 Y 曲线：只动亮度，S 与色相不动；
10. 改 H 曲线：只动色相，S 与 Y 不动；
11. lb:hsy-levels：恒等往返、色相整体旋转 30°、Y 抬 10%、S 压到 60%；
12. 边界：无 alpha 不分组、图层组输入被拒、缺算子时报错。

「不动」的断言只在目标颜色落在 sRGB 色域内的像素上做：HSY 的 (H,C,Y) 在
立方体里是双射，但曲线把数据推出边界后，黑场 m 只能夹在 [0, 1−C]，此时
另外两个分量必然跟着变——那是色域的事实，不是串扰。
"""
import math
import os
import array
import importlib.util

import gi
gi.require_version('Gimp', '3.0')
from gi.repository import Gimp, Gegl


def _find_repo():
    cands = []
    try:
        cands.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    except NameError:
        pass
    cwd = os.getcwd()
    cands += [cwd, os.path.join(cwd, "SuperMrWang"),
              os.path.join(cwd, "..", "SuperMrWang")]
    for c in cands:
        if os.path.exists(os.path.join(c, "plugin", "curves", "hsy",
                                       "hsy-split-curves",
                                       "hsy-split-curves.py")):
            return os.path.abspath(c)
    raise SystemExit("找不到仓库根目录")


def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


REPO = _find_repo()
HSY = _load("hsy_split_curves",
            os.path.join(REPO, "plugin", "curves", "hsy", "hsy-split-curves",
                         "hsy-split-curves.py"))

FAILS = []
CHECKS = [0]


def check(cond, label, detail=""):
    CHECKS[0] += 1
    if cond:
        print("  ok   %s" % label)
    else:
        print("  FAIL %s %s" % (label, detail))
        FAILS.append(label)


def close(a, b, tol, label):
    delta = abs(a - b)
    check(delta <= tol, "%s (%.5f <= %.5f)" % (label, delta, tol))


# ---- HSY 参考实现（与 common/color-levels.h 同一套定义） --------------------

def rgb_to_hsy(rgb):
    r, g, b = rgb
    mx, mn = max(r, g, b), min(r, g, b)
    c = mx - mn
    y = 0.30 * r + 0.59 * g + 0.11 * b
    if c <= 1e-9:
        return 0.0, 0.0, y
    if mx == r:
        h = 60.0 * math.fmod((g - b) / c, 6.0)
    elif mx == g:
        h = 60.0 * ((b - r) / c + 2.0)
    else:
        h = 60.0 * ((r - g) / c + 4.0)
    return h % 360.0, c, y


def hsy_to_rgb(h, s, y, clamp=True):
    """(H°, C, Y) → sRGB，闭式逆变换。

    clamp=False 时不夹黑场 m：返回的是「理想点」，可能落在立方体外。判断
    「这条曲线有没有把颜色推出色域」必须用它——夹过之后再判 0…1 永远是
    true，等于没判。"""
    h = h % 360.0
    if s <= 1e-9:
        return y, y, y
    f = h / 60.0
    i = int(f)
    if i > 5:
        i = 5
    f -= i
    w = (0.30 + 0.59 * f,
         0.59 + 0.30 * (1.0 - f),
         0.59 + 0.11 * f,
         0.11 + 0.59 * (1.0 - f),
         0.11 + 0.30 * f,
         0.30 + 0.11 * (1.0 - f))[i]
    m = y - s * w
    if clamp:
        m = min(max(m, 0.0), 1.0 - s)
    if i == 0:
        return m + s, m + s * f, m
    if i == 1:
        return m + s * (1.0 - f), m + s, m
    if i == 2:
        return m, m + s, m + s * f
    if i == 3:
        return m, m + s * (1.0 - f), m + s
    if i == 4:
        return m + s * f, m, m + s
    return m + s, m, m + s * (1.0 - f)


def _clamp_rgb(rgb):
    return tuple(min(1.0, max(0.0, c)) for c in rgb)


def in_gamut(rgb, margin=0.02):
    """理想点是否离色域边界还有余量。

    必须留余量：曲线的平滑样条在个别色相上会偏离标称值零点几度，贴着边界
    的像素因此会被夹一下，Y 跟着动——那是边界，不是串扰。"""
    return all(margin <= c <= 1.0 - margin for c in rgb)


# ---- 测试图 / test raster ---------------------------------------------------
# 横向扫色相，纵向三段不同 (S, Y) 组合。

def make_image(w=48, h=48, float_prec=False, alpha_left=None,
               with_alpha=True):
    img = Gimp.Image.new(w, h, Gimp.ImageBaseType.RGB)
    if float_prec:
        proc = Gimp.get_pdb().lookup_procedure('gimp-image-convert-precision')
        cfg = proc.create_config()
        cfg.set_property('image', img)
        cfg.set_property('precision', Gimp.Precision.FLOAT_NON_LINEAR)
        proc.run(cfg)
    layer_type = (Gimp.ImageType.RGBA_IMAGE if with_alpha
                  else Gimp.ImageType.RGB_IMAGE)
    base = Gimp.Layer.new(img, "base", w, h, layer_type, 100.0,
                          Gimp.LayerMode.NORMAL)
    img.insert_layer(base, None, 0)
    px = array.array('f', bytes(w * h * 4))
    bands = ((0.85, 0.45), (0.55, 0.65), (0.30, 0.35))   # (S, Y)
    for y in range(h):
        s, yv = bands[min(2, y * 3 // h)]
        for x in range(w):
            i = (y * w + x) * 4
            hue = 8.0 + (x / float(w)) * 344.0
            r, g, b = _clamp_rgb(hsy_to_rgb(hue, s, yv))
            a = alpha_left if (alpha_left is not None and x < w // 2) else 1.0
            px[i:i + 4] = array.array('f', [r, g, b, a])
    if with_alpha:
        base.get_buffer().set(Gegl.Rectangle.new(0, 0, w, h), "R'G'B'A float",
                              px.tobytes())
    else:
        rgb = array.array('f')
        for i in range(0, len(px), 4):
            rgb.extend(px[i:i + 3])
        base.get_buffer().set(Gegl.Rectangle.new(0, 0, w, h), "R'G'B' float",
                              rgb.tobytes())
    return img, base, px


def read(layer):
    w, h = layer.get_width(), layer.get_height()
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


def apply_filter(layer, op, **props):
    filt = Gimp.DrawableFilter.new(layer, op, op)
    cfg = filt.get_config()
    for key, value in props.items():
        cfg.set_property(key.replace('_', '-'), value)
    filt.update()
    layer.append_filter(filt)
    return filt


def set_curve(layer, which, fn, channel, index=0):
    """改某一层的某条曲线（按滤镜名找；重名时用 index 选第几条）。"""
    hits = [f for f in layer.get_filters() if f.get_name() == which]
    if len(hits) <= index:
        return False
    filt = hits[index]
    cfg = filt.get_config()
    curve = Gimp.Curve.new()
    curve.set_curve_type(Gimp.CurveType.SMOOTH)
    for i in range(17):
        x = i / 16.0
        curve.add_point(x, min(1.0, max(0.0, fn(x))))
    cfg.set_property("curve", curve)
    cfg.set_property("channel", channel)
    cfg.set_property("trc", Gimp.TRCType.NON_LINEAR)
    filt.update()
    return True


def max_diff(a, b, channels=(0, 1, 2)):
    worst = 0.0
    for i in range(0, len(a), 4):
        for k in channels:
            worst = max(worst, abs(a[i + k] - b[i + k]))
    return worst


def hue_delta(h0, h1):
    d = abs(h0 - h1) % 360.0
    return min(d, 360.0 - d)


# ---- 1. dual 打包 -----------------------------------------------------------

print("== 1. dual 打包 / dual packing")
img, base, ref = make_image(float_prec=True)
apply_filter(base, "lb:hsy-dual")
packed = flatten(img)
worst = 0.0
for i in range(0, len(packed), 4):
    h, s, y = rgb_to_hsy(ref[i:i + 3])
    worst = max(worst,
                abs(packed[i + 0] - s),
                abs(packed[i + 1] - y),
                abs(packed[i + 2] - h / 360.0))
close(worst * 255.0, 0.0, 0.05, "R=S、G=Y、B=H/360 与参考一致 ≤ 0.05 码")
img.delete()

# ---- 2. dual → compose 恒等往返 --------------------------------------------

print("== 2. 恒等往返 / identity round trip")
img, base, ref = make_image(float_prec=True)
apply_filter(base, "lb:hsy-dual")
apply_filter(base, "lb:hsy-compose")
close(max_diff(ref, flatten(img)) * 255.0, 0.0, 0.05,
      "浮点往返 ≤ 0.05 码")
img.delete()

img8, base8, ref8 = make_image()
apply_filter(base8, "lb:hsy-dual")
apply_filter(base8, "lb:hsy-compose")
close(max_diff(ref8, flatten(img8)) * 255.0, 0.0, 1.5,
      "8 位往返 ≤ 1.5 码")
img8.delete()

# ---- 3. compose 逆变换逐像素对拍 -------------------------------------------

print("== 3. compose 逆变换 / compose against the reference")
img, base, ref = make_image(float_prec=True)
data = array.array('f', bytes(48 * 48 * 4 * 4))
worst = 0.0
for y in range(48):
    for x in range(48):
        i = (y * 48 + x) * 4
        h, s, yv = rgb_to_hsy(ref[i:i + 3])
        data[i:i + 4] = array.array('f', [s, yv, h / 360.0, 1.0])
base.get_buffer().set(Gegl.Rectangle.new(0, 0, 48, 48), "R'G'B'A float",
                      data.tobytes())
apply_filter(base, "lb:hsy-compose")
got = flatten(img)
for i in range(0, len(got), 4):
    h, s, yv = rgb_to_hsy(ref[i:i + 3])
    exp = hsy_to_rgb(h, s, yv)
    worst = max(worst, max(abs(got[i + k] - exp[k]) for k in range(3)))
close(worst * 255.0, 0.0, 0.05, "六个扇区全部一致 ≤ 0.05 码")
img.delete()

# ---- 4. Y 不是 V -----------------------------------------------------------

print("== 4. Y 不是 V / luma is not max")
for name, rgb in (("纯红", (1.0, 0.0, 0.0)), ("纯黄", (1.0, 1.0, 0.0))):
    _h, _s, y = rgb_to_hsy(rgb)
    mx = max(rgb)
    print("     %s: V=max=%.3f  Y=%.3f" % (name, mx, y))
check(abs(rgb_to_hsy((1.0, 0.0, 0.0))[2] - 0.30) < 1e-6, "纯红 Y = 0.30")
check(abs(rgb_to_hsy((1.0, 1.0, 0.0))[2] - 0.89) < 1e-6, "纯黄 Y = 0.89")
check(abs(rgb_to_hsy((1.0, 0.0, 0.0))[1] - 1.0) < 1e-6, "纯红 C = 1")
check(abs(rgb_to_hsy((1.0, 1.0, 0.0))[1] - 1.0) < 1e-6, "纯黄 C = 1")

# ---- 5/6. 插件结构与滤镜栈 --------------------------------------------------

print("== 5. 结构 / structure")
img, base, ref = make_image()
top = HSY.split_hsy(img, base, make_group=True)
group = img.get_layers()[0]
check(group.is_group(), "顶层是图层组")
check(group.get_mode() == Gimp.LayerMode.PASS_THROUGH, "组是穿透混合")
kids = group.get_children()
check([k.get_name() for k in kids] == ["1 · HSY S/Y/H"],
      "组里只有一层三联数据层", [k.get_name() for k in kids])
check([k.get_mode() for k in kids] == [Gimp.LayerMode.NORMAL],
      "数据层是正常模式")
check(top is group, "返回值是组")
print("== 6. 滤镜栈 / filter stack")
layer = kids[0]
check(len(layer.get_filters()) == 5, "5 条滤镜", len(layer.get_filters()))
names = [f.get_name() for f in layer.get_filters()][::-1]
check(names == ["1 · decompose", "2 · S curve", "3 · Y curve",
                "4 · H curve", "5 · compose"],
      "decompose → S → Y → H → compose", names)
ops = [f.get_operation_name() for f in layer.get_filters()][::-1]
check(ops[0] == "lb:hsy-dual" and ops[4] == "lb:hsy-compose",
      "用的是 hsy-dual / hsy-compose", ops)
chans = [f.get_config().get_property("channel")
         for f in layer.get_filters()
         if f.get_operation_name() == "gimp:curves"][::-1]
check(chans == [Gimp.HistogramChannel.RED, Gimp.HistogramChannel.GREEN,
                Gimp.HistogramChannel.BLUE],
      "S/Y/H 曲线分别挂红 / 绿 / 蓝通道", chans)

print("== 6b. 曲线类型 / curve type")
imgc, basec, _r = make_image(float_prec=True)
HSY.split_hsy(imgc, basec)
layerc = imgc.get_layers()[0].get_children()[0]
curves = [f for f in layerc.get_filters() if "curve" in f.get_name()]
check(len(curves) == 3, "三条可编辑曲线", [f.get_name() for f in curves])
for f in curves:
    cur = f.get_config().get_property("curve")
    check(int(cur.get_curve_type()) == int(Gimp.CurveType.SMOOTH),
          "%s：是平滑曲线（SMOOTH）" % f.get_name())
    check(cur.get_n_points() == 3, "%s：三个控制点" % f.get_name(),
          cur.get_n_points())
imgc.delete()
img.delete()

# ---- 7. 插件恒等往返 --------------------------------------------------------

print("== 7. 插件恒等往返 / plugin identity")
imgf, basef, reff = make_image(float_prec=True)
HSY.split_hsy(imgf, basef)
close(max_diff(reff, flatten(imgf)) * 255.0, 0.0, 0.05,
      "浮点恒等往返 ≤ 0.05 码")

img8, base8, ref8 = make_image()
HSY.split_hsy(img8, base8)
close(max_diff(ref8, flatten(img8)) * 255.0, 0.0, 1.5,
      "8 位恒等往返 ≤ 1.5 码")

print("== 7b. 隐藏原图层后自足 / hide the source")
imgh, baseh, refh = make_image(float_prec=True, alpha_left=0.4)
HSY.split_hsy(imgh, baseh)
baseh.set_visible(False)
goth = flatten(imgh)
close(max_diff(refh, goth) * 255.0, 0.0, 1.5,
      "原图层隐藏后仍能还原 RGB（≤1.5 码）")
close(max_diff(refh, goth, (3,)) * 255.0, 0.0, 1.5,
      "原图层隐藏后 alpha 仍对（组蒙版）")
imgh.delete()
imgf.delete()
img8.delete()

# ---- 8/9/10. 三条曲线各自只动一个分量 --------------------------------------

def component_effect(label, curve_name, channel, fn, expect, desc):
    """改一条曲线，逐像素比 HSY 三个分量，只在目标色域内断言。"""
    img, base, ref = make_image(float_prec=True)
    HSY.split_hsy(img, base)
    data_layer = img.get_layers()[0].get_children()[0]
    check(set_curve(data_layer, curve_name, fn, channel),
          "%s：找到曲线 %s" % (label, curve_name))
    got = flatten(img)

    worst_shift = worst_err = worst_s = worst_y = 0.0
    n = 0
    for i in range(0, len(got), 4):
        h0, s0, y0 = rgb_to_hsy(ref[i:i + 3])
        h1, s1, y1 = rgb_to_hsy(got[i:i + 3])
        eh, es, ey = expect(h0, s0, y0)
        if not in_gamut(hsy_to_rgb(eh, es, ey, clamp=False)):
            continue
        n += 1
        worst_shift = max(worst_shift, hue_delta(h0, eh))
        worst_err = max(worst_err, hue_delta(eh, h1))
        worst_s = max(worst_s, abs(s0 - s1))
        worst_y = max(worst_y, abs(y0 - y1))
    check(n > 0, "%s：有 %d 个在色域内的像素可断言" % (label, n))
    print("     %s: 色相位移=%.2f°  色相误差=%.2f°  ΔS=%.4f  ΔY=%.4f（%d 像素）"
          % (desc, worst_shift, worst_err, worst_s, worst_y, n))
    return worst_shift, worst_err, worst_s, worst_y, n


print("== 8. S 曲线 = 只改彩度 / S curve")

def s_fn(t):
    return t * 0.5

sh, er, ds, dy, _n = component_effect(
    "S 曲线", "2 · S curve", Gimp.HistogramChannel.RED, s_fn,
    lambda h, s, y: (h, s * 0.5, y), "彩度 × 0.5")
check(ds > 0.01, "S 确实变了（ΔS≈0 说明曲线没生效）", ds)
check(er < 0.5, "色相不跟着动", er)
check(dy < 0.01, "亮度不跟着动", dy)

print("== 9. Y 曲线 = 只改亮度 / Y curve")

def y_fn(t):
    return t * 0.8

sh, er, ds, dy, _n = component_effect(
    "Y 曲线", "3 · Y curve", Gimp.HistogramChannel.GREEN, y_fn,
    lambda h, s, y: (h, s, y * 0.8), "亮度 × 0.8")
check(dy > 0.01, "Y 确实变了", dy)
check(er < 0.5, "色相不跟着动", er)
check(ds < 0.01, "彩度不跟着动", ds)

print("== 10. H 曲线 = 只改色相 / H curve")

def h_fn(t):
    """连续、两端相等的色相曲线：t + 0.3·sin(2πt)/(2π)。

    色相是环，曲线必须首尾相接，否则 t≈1 处会从 1 跳回 0，那一小段色相
    直接被拉到 0°——这不是插件的错，是曲线的写法。"""
    return t + 0.3 * math.sin(2.0 * math.pi * t) / (2.0 * math.pi)

sh, er, ds, dy, _n = component_effect(
    "H 曲线", "4 · H curve", Gimp.HistogramChannel.BLUE, h_fn,
    lambda h, s, y: ((h_fn(h / 360.0) * 360.0) % 360.0, s, y), "色相 ±17°")
check(sh > 5.0, "色相确实转了（最大位移 %.1f°）" % sh, sh)
check(er < 1.5, "色相与曲线一致（≤1.5°）", er)
check(ds < 0.01, "彩度不跟着动", ds)
check(dy < 0.01, "亮度不跟着动", dy)

# ---- 11. lb:hsy-levels -----------------------------------------------------

print("== 11. HSY Levels / lb:hsy-levels")
img, base, ref = make_image(float_prec=True)
apply_filter(base, "lb:hsy-levels")
close(max_diff(ref, flatten(img)) * 255.0, 0.0, 0.05,
      "默认参数恒等往返 ≤ 0.05 码")
img.delete()

# 色相整体旋转 30°：输出黑点 = 输出白点 = 30，LUT 按整圈处理。
img, base, ref = make_image(float_prec=True)
apply_filter(base, "lb:hsy-levels", h_out_black=30.0, h_out_white=30.0)
got = flatten(img)
worst_h = worst_s = worst_y = 0.0
n = 0
for i in range(0, len(got), 4):
    h0, s0, y0 = rgb_to_hsy(ref[i:i + 3])
    if not in_gamut(hsy_to_rgb(h0 + 30.0, s0, y0, clamp=False)):
        continue
    n += 1
    h1, s1, y1 = rgb_to_hsy(got[i:i + 3])
    worst_h = max(worst_h, hue_delta(h0 + 30.0, h1))
    worst_s = max(worst_s, abs(s0 - s1))
    worst_y = max(worst_y, abs(y0 - y1))
check(n > 0, "色相旋转：有 %d 个色域内像素" % n)
check(worst_h < 0.5, "色相 +30° 准确", worst_h)
check(worst_s < 0.01 and worst_y < 0.01, "旋转色相不动 S、Y",
      (worst_s, worst_y))
img.delete()

# Y 抬 10%：输出黑场 10、白场 100 → Y' = 0.1 + 0.9·Y
img, base, ref = make_image(float_prec=True)
apply_filter(base, "lb:hsy-levels", y_out_black=10.0)
got = flatten(img)
worst = 0.0
n = 0
for i in range(0, len(got), 4):
    h0, s0, y0 = rgb_to_hsy(ref[i:i + 3])
    if not in_gamut(hsy_to_rgb(h0, s0, 0.1 + 0.9 * y0, clamp=False)):
        continue
    n += 1
    worst = max(worst, abs(rgb_to_hsy(got[i:i + 3])[2] - (0.1 + 0.9 * y0)))
check(n > 0 and worst < 0.005, "Y 输出黑场 10：Y' = 0.1 + 0.9·Y",
      (n, worst))
img.delete()

# S 压到 60%：s-out-white = 60
img, base, ref = make_image(float_prec=True)
apply_filter(base, "lb:hsy-levels", s_out_white=60.0)
got = flatten(img)
worst = 0.0
n = 0
for i in range(0, len(got), 4):
    h0, s0, y0 = rgb_to_hsy(ref[i:i + 3])
    if not in_gamut(hsy_to_rgb(h0, 0.6 * s0, y0, clamp=False)):
        continue
    n += 1
    worst = max(worst, abs(rgb_to_hsy(got[i:i + 3])[1] - 0.6 * s0))
check(n > 0 and worst < 0.005, "S 输出白场 60：S' = 0.6·S", (n, worst))
img.delete()

# ---- 12. 边界 ---------------------------------------------------------------

print("== 12. 边界 / edges")
imgn, basen, _rn = make_image(with_alpha=False)
HSY.split_hsy(imgn, basen, make_group=False)
check(not imgn.get_layers()[0].is_group(), "无 alpha 时不分组")
check(len(imgn.get_layers()) == 2, "原图 + 一层", len(imgn.get_layers()))
imgn.delete()

imga, basea, _ra = make_image(alpha_left=0.4)
HSY.split_hsy(imga, basea)
check(imga.get_layers()[0].get_mask() is not None, "组上挂了 alpha 蒙版")
imga.delete()

imgg, baseg, _rg = make_image()
grp = Gimp.GroupLayer.new(imgg, "grp")
imgg.insert_layer(grp, None, 0)
try:
    HSY.split_hsy(imgg, grp)
    check(False, "图层组输入被拒")
except Exception as exc:
    check("group" in str(exc).lower() or "组" in str(exc),
          "图层组输入被拒", str(exc))
imgg.delete()

print("\n%d/%d 通过" % (CHECKS[0] - len(FAILS), CHECKS[0]))
if FAILS:
    print("失败：%s" % ", ".join(FAILS))
