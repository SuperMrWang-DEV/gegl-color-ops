# -*- coding: utf-8 -*-
"""数值回归：lb:component-observe（四个色相类空间的分量观察层）。

    python tools/check_component_observe.py [-v]

做法：把一张色板图（20 个色块）分别过 4 个空间 × 4 个分量，逐像素与
Python 参考实现对拍。参考实现按算子里的公式重写一遍，两边独立。

要验的：
    对拍      HSV / HSL / HSI / HSY 四个空间，色相 / 饱和度 / 明度 / 颜色
              四个分量，与参考实现差 ≤ 1 码
    中性色    灰的色相必须淡出到 128（不是 0）；饱和度为 0；明度等于它自己
    拍明度    颜色图把深红拍成纯红（明度固定 50%），色相饱和度不动
    淡出       hue-fade=0 时灰区色相落回 0；0.12 时回到 128
    空间差    同一块橙在三个空间里的饱和度互不相同（HSY 是裸彩度）
    alpha     半透明像素的 alpha 原样透传
"""
import math
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from check_displace import write_png, read_all

ROOT = os.path.dirname(HERE)
TMP = os.path.join(ROOT, "build", "component-observe-check")
GEGL = os.environ.get("GEGL", r"D:/fastsoftware/GIMP 3/bin/gegl.exe")
SYS_OPS = r"D:/fastsoftware/GIMP 3/lib/gegl-0.4"

VERBOSE = "-v" in sys.argv
PASS = FAIL = 0
CELL = 8

SPACES = ["hsv", "hsl", "hsi", "hsy"]
COMPS = ["hue", "saturation", "value", "color"]

PALETTE = [
    (255, 0, 0), (0, 255, 0), (0, 0, 255), (255, 255, 0),
    (0, 255, 255), (255, 0, 255), (128, 128, 128), (0, 0, 0),
    (255, 255, 255), (64, 32, 16), (200, 100, 50), (255, 245, 245),
    (120, 60, 40), (30, 90, 180), (250, 180, 60), (10, 10, 10),
    (240, 240, 235), (90, 140, 70), (60, 60, 200), (180, 120, 160),
]


def ok(name, cond, detail=""):
    global PASS, FAIL
    if cond:
        PASS += 1
        if VERBOSE:
            print("  ok   %s %s" % (name, detail))
    else:
        FAIL += 1
        print("  FAIL %s  %s" % (name, detail))


# ---- 参考实现（与 component-observe.c 独立重写） -------------------------

def clamp(x, lo, hi):
    return lo if x < lo else (hi if x > hi else x)


def smoothstep(e0, e1, x):
    if e1 <= e0:
        return 1.0 if x >= e1 else 0.0
    t = clamp((x - e0) / (e1 - e0), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def hue_ratio(r, g, b, mx, c):
    if c <= 1e-6:
        return 0.0
    if mx == r:
        h = 60.0 * math.fmod((g - b) / c, 6.0)
    elif mx == g:
        h = 60.0 * ((b - r) / c + 2.0)
    else:
        h = 60.0 * ((r - g) / c + 4.0)
    if h < 0.0:
        h += 360.0
    return h


def hue_cosine(r, g, b, c):
    if c <= 1e-6:
        return 0.0
    num = 0.5 * ((r - g) + (r - b))
    den = math.sqrt((r - g) ** 2 + (r - b) * (g - b))
    if den <= 1e-6:
        return 0.0
    theta = math.degrees(math.acos(clamp(num / den, -1.0, 1.0)))
    return theta if b <= g else 360.0 - theta


def hsl_to_rgb(h_deg, s, l):
    h_deg = math.fmod(math.fmod(h_deg, 360.0) + 360.0, 360.0)
    h = h_deg / 360.0
    if s <= 0.0:
        return (l, l, l)
    q = l * (1.0 + s) if l < 0.5 else l + s - l * s
    p = 2.0 * l - q
    out = []
    for t in (h + 1.0 / 3.0, h, h - 1.0 / 3.0):
        if t < 0.0:
            t += 1.0
        if t > 1.0:
            t -= 1.0
        if t < 1.0 / 6.0:
            v = p + (q - p) * 6.0 * t
        elif t < 0.5:
            v = q
        elif t < 2.0 / 3.0:
            v = p + (q - p) * (2.0 / 3.0 - t) * 6.0
        else:
            v = p
        out.append(v)
    return tuple(out)


def components(space, r, g, b):
    mx = max(r, g, b)
    mn = min(r, g, b)
    c = mx - mn
    if space == "hsl":
        l = 0.5 * (mx + mn)
        d = 1.0 - abs(2.0 * l - 1.0)
        return (hue_ratio(r, g, b, mx, c),
                c / d if d > 1e-6 else 0.0, l)
    if space == "hsi":
        i = (r + g + b) / 3.0
        return (hue_cosine(r, g, b, c),
                1.0 - mn / i if i > 1e-6 else 0.0, i)
    if space == "hsy":
        return (hue_ratio(r, g, b, mx, c), c,
                0.30 * r + 0.59 * g + 0.11 * b)
    return (hue_ratio(r, g, b, mx, c),
            c / mx if mx > 1e-6 else 0.0, mx)


def expect(space, comp, rgb, fade=0.12, cl=0.5):
    r, g, b = [v / 255.0 for v in rgb]
    h, s, v = components(space, r, g, b)
    s = clamp(s, 0.0, 1.0)
    v = clamp(v, 0.0, 1.0)
    if comp == "color":
        hh = hue_ratio(r, g, b, max(r, g, b), max(r, g, b) - min(r, g, b)) \
            if space == "hsi" else h
        return tuple(int(round(clamp(x, 0.0, 1.0) * 255.0))
                     for x in hsl_to_rgb(hh, s, cl))
    if comp == "hue":
        c = max(r, g, b) - min(r, g, b)
        w = smoothstep(0.0, fade, c)
        o = 0.5 + w * (h / 360.0 - 0.5)
    elif comp == "saturation":
        o = s
    else:
        o = v
    n = int(round(clamp(o, 0.0, 1.0) * 255.0))
    return (n, n, n)


# ---- 渲染 ---------------------------------------------------------------

def board(palette):
    """每个色块 CELL 像素宽，一行高。"""
    px = []
    for rgb in palette:
        px.extend([(rgb[0], rgb[1], rgb[2], 255)] * CELL)
    return px


def render(src, dst, **params):
    env = dict(os.environ)
    env["GEGL_PATH"] = ";".join([os.path.join(ROOT, "build"), SYS_OPS])
    cmd = [GEGL, src, "-o", dst, "--", "lb:component-observe"]
    cmd += ["%s=%s" % (k.replace("_", "-"), v) for k, v in params.items()]
    r = subprocess.run(cmd, env=env, capture_output=True, text=True)
    if r.returncode != 0 or not os.path.exists(dst):
        raise SystemExit("gegl 渲染失败 %s\n%s\n%s"
                         % (" ".join(cmd), r.stdout, r.stderr))
    return read_all(dst)


def main():
    os.makedirs(TMP, exist_ok=True)
    w = len(PALETTE) * CELL
    src = os.path.join(TMP, "board.png")
    write_png(src, board(PALETTE), w, 1)

    # 1) 四空间 × 四分量对拍
    worst = 0
    worst_at = ""
    for space in SPACES:
        for comp in COMPS:
            dst = os.path.join(TMP, "out_%s_%s.png" % (space, comp))
            _, _, got = render(src, dst, space=space, component=comp)
            for i, rgb in enumerate(PALETTE):
                want = expect(space, comp, rgb)
                cell = got[i * CELL + CELL // 2]
                d = max(abs(cell[k] - want[k]) for k in range(3))
                if d > worst:
                    worst, worst_at = d, "%s/%s %s" % (space, comp, rgb)
                ok("%s %s %s" % (space, comp, rgb), d <= 1,
                   "want %s got %s" % (want, cell[:3]))
    print("  四空间 × 四分量最大偏差 %d 码（%s）" % (worst, worst_at))

    # 2) 中性色：色相必须淡出到 128
    grey_rgb = (128, 128, 128)
    _, _, gh = render(src, os.path.join(TMP, "grey_hue.png"),
                      space="hsv", component="hue")
    cell = gh[6 * CELL + CELL // 2]
    ok("灰的色相淡出到 128", abs(cell[0] - 128) <= 1, "got %d" % cell[0])

    _, _, gs = render(src, os.path.join(TMP, "grey_sat.png"),
                      space="hsv", component="saturation")
    cell = gs[6 * CELL + CELL // 2]
    ok("灰的饱和度为 0", cell[0] <= 1, "got %d" % cell[0])

    _, _, gv = render(src, os.path.join(TMP, "grey_val.png"),
                      space="hsl", component="value")
    cell = gv[6 * CELL + CELL // 2]
    ok("灰的明度等于它自己", abs(cell[0] - 128) <= 1, "got %d" % cell[0])

    # 3) 颜色图拍明度：深红 (64,32,16) → 纯红方向（明度 50%）
    _, _, cm = render(src, os.path.join(TMP, "colour.png"),
                      space="hsl", component="color")
    cell = cm[9 * CELL + CELL // 2]
    # 颜色图把明度固定在 HSL L=50%，所以 max+min 恒为 255；
    # 色相、饱和度原样保留（这块是 s=0.6 的橙，不是纯红）
    ok("颜色图把明度拍到 50%",
       abs(max(cell[:3]) + min(cell[:3]) - 255) <= 2 and max(cell[:3]) > 64,
       "got %s" % (cell[:3],))
    cell = cm[6 * CELL + CELL // 2]
    ok("颜色图里灰仍是灰", max(abs(cell[k] - 128) for k in range(3)) <= 1,
       "got %s" % (cell[:3],))
    cell = cm[0 * CELL + CELL // 2]
    ok("颜色图里纯红不变", cell[:3] == (255, 0, 0), "got %s" % (cell[:3],))

    # 4) hue-fade 行为：0 时灰区落回 0（红），0.12 时回到 128
    _, _, f0 = render(src, os.path.join(TMP, "fade0.png"),
                      space="hsv", component="hue", hue_fade=0)
    cell = f0[6 * CELL + CELL // 2]
    ok("hue-fade 0 → 灰区色相落回 0", cell[0] <= 1, "got %d" % cell[0])

    # 5) 空间差：同一块橙在三个空间里的饱和度互不相同
    orange = (200, 100, 50)
    vals = {}
    for space in ("hsv", "hsl", "hsi", "hsy"):
        _, _, o = render(src, os.path.join(TMP, "sat_%s.png" % space),
                         space=space, component="saturation")
        vals[space] = o[10 * CELL + CELL // 2][0]
    ok("HSV/HSL/HSI 饱和度互不相同",
       len({vals["hsv"], vals["hsl"], vals["hsi"]}) == 3,
       str(vals))
    ok("HSY 的饱和度是裸彩度（等于 max−min）",
       abs(vals["hsy"] - round((200 - 50) / 255.0 * 255)) <= 1,
       "%s 期望 %d" % (vals["hsy"], 200 - 50))

    # 6) alpha 透传
    semi = [(150, 90, 70, 33)] * (CELL * 4)
    src_a = os.path.join(TMP, "alpha.png")
    write_png(src_a, semi, CELL * 4, 1)
    _, _, oa = render(src_a, os.path.join(TMP, "alpha_out.png"),
                      space="hsl", component="color")
    ok("alpha 原样透传", all(p[3] == 33 for p in oa),
       "alphas %s" % ({p[3] for p in oa},))

    # 7) 颜色图 + 明度图 → Color 模式还原原图
    #    Color 模式取上层的 HSL 色相/饱和度、下层的明度，这里照同一语义
    #    在参考实现里合成一遍，验证「两层还原」在数值上成立。
    _, _, cimg = render(src, os.path.join(TMP, "restore_c.png"),
                        space="hsl", component="color")
    _, _, limg = render(src, os.path.join(TMP, "restore_l.png"),
                        space="hsl", component="value")
    worst = 0
    worst_at = ""
    for i, rgb in enumerate(PALETTE):
        cr, cg, cb = [v / 255.0 for v in cimg[i * CELL + CELL // 2][:3]]
        lum = limg[i * CELL + CELL // 2][0] / 255.0
        mx, mn = max(cr, cg, cb), min(cr, cg, cb)
        c = mx - mn
        h = hue_ratio(cr, cg, cb, mx, c)
        # 颜色层的 L 固定 0.5，所以分母 1−|2L−1| = 1，S 就是彩度
        back = hsl_to_rgb(h, c, lum)
        d = max(abs(back[k] * 255.0 - rgb[k]) for k in range(3))
        if d > worst:
            worst, worst_at = d, str(rgb)
    ok("颜色图 + 明度图还原原图（Color 语义，差 ≤ 3 码）", worst <= 3,
       "最大差 %.1f 码 @ %s" % (worst, worst_at))

    print("\n%d/%d 通过" % (PASS, PASS + FAIL))
    sys.exit(1 if FAIL else 0)


main()
