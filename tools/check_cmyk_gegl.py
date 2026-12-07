# -*- coding: utf-8 -*-
"""lb:cmyk-primary-correction 的算子层回归（point filter 版）。

    "D:/fastsoftware/GIMP 3/bin/gimp-console-3.2.exe" -i -c -d -f \
        --batch-interpreter=python-fu-eval \
        -b "exec(open(r'<repo>/tools/check_cmyk_gegl.py').read())" --quit

在浮点图上验四件事，都是 8 位图上测不出来的：
  1 九组全零 = 原样透传（逐像素相同，含 1.8 与 NaN）
  2 NaN 不穿透：输入 NaN 的通道输出必须是有限值
  3 1.8 的高光不被钳回 1.0（相对模式下 R 通道 delta 为 0，应原样 1.8）
  4 与按 Clément Bœsch 反向工程公式写的 Python 参考实现逐像素一致
     （他 adj:selective-color 用的就是这套公式，对上了即交叉验证）
"""
import math
import os
import re

import gi
gi.require_version('Gimp', '3.0')
from gi.repository import Gimp, Gegl  # noqa: E402

ROOT = os.environ.get("LB_REPO") or \
    r"C:\Users\Administrator\WorkBuddy\2026-11-10-21-12-59\SuperMrWang"
OP = "lb:cmyk-primary-correction"
SRC = os.path.join(ROOT, "ops", "cmyk-primary-correction",
                   "cmyk-primary-correction.c")
FAIL = []
OK = 0
FMT = "R~G~B~A float"


def ok(name, cond, detail=""):
    global OK
    if cond:
        OK += 1
        print("  pass  %s" % name)
    else:
        FAIL.append("%s  %s" % (name, detail))
        print("  FAIL  %s   %s" % (name, detail))


def make_image(pixels, w, h):
    img = Gimp.Image.new(w, h, Gimp.ImageBaseType.RGB)
    lay = Gimp.Layer.new(img, "t", w, h, Gimp.ImageType.RGBA_IMAGE,
                         100, Gimp.LayerMode.NORMAL)
    img.insert_layer(lay, None, 0)
    img.convert_precision(Gimp.Precision.FLOAT_PERCEPTUAL)
    lay = img.get_layers()[0]
    for i, p in enumerate(pixels):
        c = Gegl.Color.new("rgb(0.5,0.5,0.5)")
        c.set_rgba(p[0], p[1], p[2], p[3] if len(p) > 3 else 1.0)
        lay.set_pixel(i % w, i // w, c)
    return img, lay


def prop_name(cfg, name):
    """GEGL 把下划线换成连字符，老脚本里两种写法都见过，这里认准能用的那个。"""
    for n in (name, name.replace("_", "-")):
        if cfg.find_property(n) is not None:
            return n
    return None


def run(img, lay, props, w, h):
    f = Gimp.DrawableFilter.new(lay, OP, "check")
    cfg = f.get_config()
    for k, v in props.items():
        n = prop_name(cfg, k)
        if n is None:
            raise RuntimeError("参数不存在: %s" % k)
        cfg.set_property(n, v)
    lay.append_filter(f)
    f.update()
    flat = img.flatten()
    return flat


def read_all(lay, w, h):
    out = []
    for y in range(h):
        for x in range(w):
            c = lay.get_pixel(x, y).get_rgba()
            out.append((c.red, c.green, c.blue, c.alpha))
    return out


def srgb_encode(x):
    """线性 -> sRGB 编码。Gegl.Color 的 rgba 分量是线性的，图里存的是编码值。"""
    ax = abs(x)
    v = 12.92 * ax if ax <= 0.0031308 else 1.055 * ax ** (1.0 / 2.4) - 0.055
    return v if x >= 0 else -v


def srgb_decode(x):
    ax = abs(x)
    v = ax / 12.92 if ax <= 0.04045 else ((ax + 0.055) / 1.055) ** 2.4
    return v if x >= 0 else -v


def ref_pixel(rgb, fams, absolute):
    """照 sandbranch 的 selective-color.c 逐行写的参考实现。

    fams: [(fam, [c, m, y, k]), ...]，参数已除以 100。
    """
    c = [min(max(v, 0.0), 1.0) for v in rgb]
    mx, mn = max(c), min(c)
    mid = sum(c) - mx - mn
    w = {
        'reds':     mx - mid if c[0] == mx else 0.0,
        'greens':   mx - mid if c[1] == mx else 0.0,
        'blues':    mx - mid if c[2] == mx else 0.0,
        'cyans':    mid - mn if c[0] == mn else 0.0,
        'magentas': mid - mn if c[1] == mn else 0.0,
        'yellows':  mid - mn if c[2] == mn else 0.0,
        'whites':   2.0 * mn - 1.0 if mn > 0.5 else 0.0,
        'blacks':   1.0 - 2.0 * mx if mx < 0.5 else 0.0,
        'neutrals': max(0.0, 1.0 - abs(mx - 0.5) - abs(mn - 0.5)),
    }
    d = [0.0, 0.0, 0.0]
    for fam, ink in fams:
        wj = w[fam]
        if wj <= 0.0:
            continue
        for k in range(3):
            a = ink[k]
            amt = (-1.0 - a) * ink[3] - a
            if not absolute:
                amt *= 1.0 - c[k]
            amt = max(min(amt, 1.0 - c[k]), -c[k])
            d[k] += wj * amt
    return [rgb[k] + d[k] for k in range(3)]


PIXELS = [
    (0.80, 0.20, 0.20), (0.20, 0.80, 0.20), (0.20, 0.20, 0.80),
    (0.80, 0.80, 0.20), (0.20, 0.80, 0.80), (0.80, 0.20, 0.80),
    (0.50, 0.50, 0.50), (0.90, 0.90, 0.90), (0.10, 0.10, 0.10),
    (0.90, 0.60, 0.30), (0.30, 0.60, 0.90), (1.00, 0.00, 0.00),
    (0.00, 0.00, 0.00), (1.00, 1.00, 1.00), (0.05, 0.02, 0.50),
    (0.50, 0.45, 0.10),
]
W = H = 4


def groups():
    return [
        ("reds + black", {'reds_cyan': 60.0, 'reds_black': -40.0}, False,
         [('reds', [0.6, 0.0, 0.0, -0.4])]),
        ("neutrals", {'neutrals_black': 50.0, 'neutrals_magenta': -30.0}, False,
         [('neutrals', [0.0, -0.3, 0.0, 0.5])]),
        ("blues 绝对", {'blues_yellow': 80.0, 'blues_black': 100.0}, True,
         [('blues', [0.0, 0.0, 0.8, 1.0])]),
        ("九组全开", {
            'reds_cyan': 25.0, 'reds_magenta': -15.0,
            'yellows_cyan': -35.0, 'yellows_black': 20.0,
            'greens_magenta': 45.0, 'greens_yellow': -25.0,
            'cyans_black': 30.0, 'blues_cyan': -20.0, 'blues_magenta': 55.0,
            'magentas_yellow': 35.0, 'whites_black': -30.0,
            'neutrals_cyan': 15.0, 'blacks_magenta': -45.0,
            'blacks_black': 60.0,
         }, False,
         [('reds', [0.25, -0.15, 0.0, 0.0]),
          ('yellows', [-0.35, 0.0, 0.0, 0.2]),
          ('greens', [0.0, 0.45, -0.25, 0.0]),
          ('cyans', [0.0, 0.0, 0.0, 0.3]),
          ('blues', [-0.2, 0.55, 0.0, 0.0]),
          ('magentas', [0.0, 0.0, 0.35, 0.0]),
          ('whites', [0.0, 0.0, 0.0, -0.3]),
          ('neutrals', [0.15, 0.0, 0.0, 0.0]),
          ('blacks', [0.0, -0.45, 0.0, 0.6])]),
    ]


def close(a, b, tol=2e-3):
    if math.isnan(a) or math.isnan(b):
        return math.isnan(a) and math.isnan(b)
    return abs(a - b) <= tol


def main():
    print("\n0 源码形态")
    src = open(SRC, encoding="utf-8").read()
    ok("process 挂在 point filter 上", "pclass->process" in src)
    ok("没有 g_object_get_property 反射",
       "g_object_get_property" not in src,
       "还在拼属性名")
    ok("零拷贝快路径在", "gegl_operation_context_take_object" in src)
    ok("输出不钳回 0..1",
       "clampf (v[0] + d[0]" not in src and "clampf (out" not in src)

    print("\n1 全零 = 原样透传（浮点图）")
    trick = [(1.80, 0.20, 0.20), (float('nan'), 0.30, 0.40),
             (0.00, 0.00, 0.00), (0.50, 0.50, 0.50)]
    img, lay = make_image(trick + [(0.1, 0.1, 0.1)] * 12, W, H)
    flat = run(img, lay, {}, W, H)
    got = read_all(flat, W, H)
    dmax = 0.0
    nan_gone = True
    for i, p in enumerate(trick):
        for k in range(3):
            a, b = p[k], got[i][k]
            if math.isnan(a):
                nan_gone = nan_gone and (not math.isnan(b))
            else:
                dmax = max(dmax, abs(a - b))
    ok("1.8 原样保留", abs(got[0][0] - 1.8) < 1e-5, "%r" % (got[0][0],))
    ok("NaN 原样透传（全零不碰像素）",
       math.isnan(got[1][0]), "变成 %r" % (got[1][0],))
    ok("其余通道逐位相同", dmax < 1e-6, "最大差 %.2e" % dmax)

    print("\n2 NaN 不穿透（有参数时）")
    img, lay = make_image([(float('nan'), 0.20, 0.20)] + [(0.5, 0.5, 0.5)] * 15,
                          W, H)
    flat = run(img, lay, {'reds_cyan': 100.0}, W, H)
    got = read_all(flat, W, H)
    ok("NaN 通道变成有限值", not math.isnan(got[0][0]), "%r" % (got[0][0],))
    ok("NaN 当 0 处理（无 delta，输出 0）",
       abs(got[0][0]) < 1e-6, "%r" % (got[0][0],))
    ok("alpha 不被污染", not math.isnan(got[0][3]))

    print("\n3 1.8 的高光不被钳回 1.0")
    img, lay = make_image([(1.80, 0.20, 0.20)] + [(0.5, 0.5, 0.5)] * 15,
                          W, H)
    flat = run(img, lay, {'neutrals_black': 100.0}, W, H)
    got = read_all(flat, W, H)
    ok("R 仍是 1.8", abs(got[0][0] - 1.8) < 1e-5, "%r" % (got[0][0],))
    ok("G 被中性灰组压暗", got[0][1] < 0.19, "%r" % (got[0][1],))

    print("\n4 与参考实现逐像素一致（交叉验证）")
    for label, props, absolute, fams in groups():
        img, lay = make_image(PIXELS, W, H)
        if absolute:
            props = dict(props)
            props['absolute'] = True
        flat = run(img, lay, props, W, H)
        got = read_all(flat, W, H)
        worst = 0.0
        where = ""
        for i, p in enumerate(PIXELS):
            stored = [srgb_encode(v) for v in p]
            exp = [srgb_decode(v) for v in ref_pixel(stored, fams, absolute)]
            for k in range(3):
                d = abs(exp[k] - got[i][k])
                if d > worst:
                    worst = d
                    where = "px%d ch%d 期望 %.6f 实际 %.6f" % (
                        i, k, exp[k], got[i][k])
        ok("%s 一致" % label, worst < 5e-3, "最大差 %.5f  %s" % (worst, where))

    return report()


def report():
    print("\n%s  %d 条通过" % ("全部通过" if not FAIL else "失败 %d 条" % len(FAIL),
                              OK))
    for f in FAIL:
        print("  -", f)
    return 0 if not FAIL else 1


main()
