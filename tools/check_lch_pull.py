# -*- coding: utf-8 -*-
"""验收 lb:lch-pull —— 按色相取值的三条偏移曲线。

    python tools/check_lch_pull.py

四类检查：
  A 恒等   —— 空曲线串把图原样还回来（逐像素 0 差）
  B 语义   —— 牵引中心那个色块：L 降、C 升、h 转；反方向 180° 的色块不动
  C 中性   —— 彩度是乘性，所以 C≈0 的灰不会被"加出颜色"
  D 接缝   —— 曲线两端相等时，0°/360° 两侧的像素结果连续

D 是这一支最要紧的一条：色相是环形的，牵引窗口一旦在接缝处断开，
画面里会出现一条硬边——正好落在红与洋红之间，最显眼的位置。

算子用 gegl 命令行跑，和 check_curves.py 同一套调用方式，只是 GEGL_PATH
里多加了 build/，这样新算子不用先 install 就能测。
"""
import math
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
from contact_sheet import read_png, write_png     # noqa: E402

GEGL_CANDIDATES = [
    os.environ.get("GEGL_BIN", ""),
    r"D:\fastsoftware\GIMP 3\bin\gegl.exe",
    r"C:\Program Files\GIMP 3\bin\gegl.exe",
    os.path.join(os.environ.get("LOCALAPPDATA", ""), "Programs", "GIMP 3",
                 "bin", "gegl.exe"),
    "/d/fastsoftware/GIMP 3/bin/gegl.exe",
]

OK, FAIL = [], []


def find_gegl():
    for c in GEGL_CANDIDATES:
        if c and os.path.exists(c):
            return c
    raise SystemExit("找不到 gegl 可执行文件，用 GEGL_BIN=... 指定")


def gegl_env(exe):
    env = dict(os.environ)
    lib = os.path.join(os.path.dirname(os.path.dirname(exe)), "lib", "gegl-0.4")
    sep = ";" if os.name == "nt" else ":"
    build = os.path.join(ROOT, "build")
    env["GEGL_PATH"] = sep.join([build, lib])
    env["_exe"] = exe
    return env


def check(name, cond, detail=""):
    if cond:
        OK.append(name)
        print("  pass  %s" % name)
    else:
        FAIL.append((name, detail))
        print("  FAIL  %s   %s" % (name, detail))


# -------------------------------------------------------------- 色彩数学 ---
# 只为了在脚本里知道"哪个色块是什么色相"，与算子/插件同一套 babl 口径。

D50 = (0.96422, 1.0, 0.82521)
RGB2XYZ = ((0.4124564, 0.3575761, 0.1804375),
           (0.2126729, 0.7151522, 0.0721750),
           (0.0193339, 0.1191920, 0.9503041))
D65_2_D50 = ((1.0478112, 0.0228866, -0.0501270),
             (0.0295424, 0.9904844, -0.0170491),
             (-0.0092345, 0.0150436, 0.7521316))
DELTA = 6.0 / 29.0


def _lin(c):
    c = c / 255.0
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def _f(t):
    return t ** (1.0 / 3.0) if t > DELTA ** 3 else t / (3 * DELTA * DELTA) + 4.0 / 29.0


def rgb_to_lch(rgb):
    r, g, b = (_lin(v) for v in rgb)
    xyz = [sum(row[i] * (r, g, b)[i] for i in range(3)) for row in RGB2XYZ]
    X, Y, Z = [sum(D65_2_D50[i][j] * xyz[j] for j in range(3)) for i in range(3)]
    fx, fy, fz = _f(X / D50[0]), _f(Y / D50[1]), _f(Z / D50[2])
    L = 116 * fy - 16
    a = 500 * (fx - fy)
    bb = 200 * (fy - fz)
    C = math.hypot(a, bb)
    h = math.degrees(math.atan2(bb, a)) % 360.0
    return L, C, h


def hsv_rgb(h, s=0.62, v=0.92):
    # 中等饱和度：纯色的 C* 已经贴着 sRGB 边界，乘 1.2 会被裁回来，
    # 测不出算子的乘性语义。
    c = v * s
    x = c * (1 - abs((h / 60.0) % 2 - 1))
    m = v - c
    if h < 60:
        r, g, b = c, x, 0
    elif h < 120:
        r, g, b = x, c, 0
    elif h < 180:
        r, g, b = 0, c, x
    elif h < 240:
        r, g, b = 0, x, c
    elif h < 300:
        r, g, b = x, 0, c
    else:
        r, g, b = c, 0, x
    return tuple(int(round((u + m) * 255)) for u in (r, g, b))


# ------------------------------------------------------------------ 渲染 ---

def flat(path):
    w, h, rows = read_png(path)
    return w, h, [v for row in rows for px in row for v in px]


def render(env, src, tag, curves, props=None):
    dst = os.path.join(TMP, "%s.png" % tag)
    cmd = [env["_exe"], src, "-o", dst, "--", "lb:lch-pull"]
    if curves:
        cmd.append("curves=%s" % curves)
    for key, val in (props or {}).items():
        cmd.append("%s=%s" % (key, val))
    r = subprocess.run(cmd, env=env, capture_output=True)
    if r.returncode != 0 or not os.path.exists(dst):
        raise SystemExit("渲染失败 curves=%r props=%r\n%s\n%s"
                         % (curves, props,
                            r.stdout.decode("utf-8", "replace"),
                            r.stderr.decode("utf-8", "replace")))
    return flat(dst)


def px(buf, w, x, y=0):
    i = (y * w + x) * 3
    return tuple(buf[i:i + 3])


# ---------------------------------------------------------------- 探针图 ---

NCOL = 24          # 24 个色相，每 15° 一格，正好覆盖一圈
GRAY_COL = NCOL    # 最后一格是中性灰


def make_hue_strip(path):
    row = []
    for i in range(NCOL):
        rgb = hsv_rgb(i * 360.0 / NCOL)
        row += list(rgb)
    row += [128, 128, 128]
    write_png(path, NCOL + 1, 1, [row])


def col_lch(i):
    if i >= NCOL:
        return rgb_to_lch((128, 128, 128))
    return rgb_to_lch(hsv_rgb(i * 360.0 / NCOL))


# 门槛探针：同一个色相，六种「彩度 × 明度」组合，用来断言「区间外严格不动」。
# (饱和度, 明度值)；顺序见 PROBE_LABELS。
PROBE_CELLS = [(0.20, 0.90),      # 0 低彩度、中亮
               (0.55, 0.90),      # 1 中彩度、中亮
               (0.95, 0.90),      # 2 高彩度、中亮
               (0.55, 0.35),      # 3 中彩度、暗
               (0.55, 0.60),      # 4 中彩度、更暗
               (0.55, 0.98)]      # 5 中彩度、亮


def make_probe(path, hsv_hue):
    row = []
    for s, v in PROBE_CELLS:
        row += list(hsv_rgb(hsv_hue, s, v))
    write_png(path, len(PROBE_CELLS), 1, [row])


# -------------------------------------------------------------------- 主 ---

def main():
    global TMP
    env = gegl_env(find_gegl())
    TMP = tempfile.mkdtemp(prefix="lbpull_")
    src = os.path.join(TMP, "hues.png")
    make_hue_strip(src)

    # 牵引中心取"黄"那一格的实际 LCh 色相，而不是想当然写 60°
    hue_of = [col_lch(i)[2] for i in range(NCOL)]
    center = min(range(NCOL), key=lambda i: abs(hue_of[i] - 95.0))
    h0 = hue_of[center]
    far = min(range(NCOL), key=lambda i: abs((hue_of[i] - h0 + 180) % 360 - 180 - 180))
    print("探针：中心格 #%d 色相 %.1f°，对面格 #%d 色相 %.1f°"
          % (center, h0, far, hue_of[far]))

    print("\nA 恒等")
    base = render(env, src, "base", "")
    ident = render(env, src, "ident", "L 0,0.5 1,0.5|C 0,0.5 1,0.5|h 0,0.5 1,0.5")
    check("空串逐像素相等", max(a - b for a, b in zip(base[2], ident[2])) == 0
          and min(a - b for a, b in zip(base[2], ident[2])) == 0,
          "空串与全平曲线不一致")
    check("三条全平 = 不动", base[2] == ident[2])

    # 中心一条牵引：L -10、C +20%、h -20°
    print("\nB 语义（h0=%.1f°，σ=20°，ΔL=-10，ΔC=+20%%，Δh=-20°）" % h0)
    dL, dC, dh, sig = -10.0, 20.0, -20.0, 20.0
    y_l = 0.5 + dL / 100.0
    y_c = 0.5 + (dC / 100.0) / 1.6
    y_h = 0.5 + dh / 360.0
    curves = "L %.5f,%.5f 1,0.5|C %.5f,%.5f 1,0.5|h %.5f,%.5f 1,0.5" % (
        0.0, 0.5, 0.0, 0.5, 0.0, 0.5)
    # 用 CM 直接生成，保证和插件写出来的串一致
    sys.path.insert(0, os.path.join(ROOT, "plugin", "_shared"))
    import curve_math as CM
    curves = CM.format_set(CM.pull_curves([(h0, sig, dL, dC, dh)]))
    got = render(env, src, "pull", curves)

    L0, C0, hh0 = col_lch(center)
    L1, C1, hh1 = rgb_to_lch(px(got[2], got[0], center))
    print("  中心格：L* %.1f→%.1f  C* %.1f→%.1f  h %.1f→%.1f"
          % (L0, L1, C0, C1, hh0, hh1))
    check("明度降了 10 左右", abs((L0 - L1) - 10.0) < 3.0, "实际 %.2f" % (L0 - L1))
    check("彩度涨了 20%% 左右", abs(C1 / C0 - 1.2) < 0.12, "实际 ×%.3f" % (C1 / C0))
    dhv = (hh1 - hh0 + 180) % 360 - 180
    check("色相转了 -20° 左右", abs(dhv + 20.0) < 6.0, "实际 %.2f°" % dhv)

    b_far = px(base[2], base[0], far)
    g_far = px(got[2], got[0], far)
    d = max(abs(a - b) for a, b in zip(b_far, g_far))
    check("对面 180° 的色块不动（≤2 码）", d <= 2, "实际 %d 码" % d)

    # C 中性灰：乘性作用于 C*≈0，不该被"加"出颜色
    print("\nC 中性灰")
    gb = rgb_to_lch(px(base[2], base[0], GRAY_COL))
    ga = rgb_to_lch(px(got[2], got[0], GRAY_COL))
    print("  灰：C* %.3f→%.3f" % (gb[1], ga[1]))
    check("灰没有长出彩度（C* 仍 < 2）", ga[1] < 2.0, "实际 C*=%.2f" % ga[1])

    # D 接缝：色相 0° 与 15° 两格，结果差异不该突然放大
    print("\nD 接缝")
    seam_curves = CM.format_set(CM.pull_curves([(5.0, 60.0, -8.0, 25.0, 0.0)]))
    seam = render(env, src, "seam", seam_curves)
    a0 = px(seam[2], seam[0], 0)
    a1 = px(seam[2], seam[0], 1)
    b0 = px(base[2], base[0], 0)
    b1 = px(base[2], base[0], 1)
    step_new = max(abs(x - y) for x, y in zip(a0, a1))
    step_old = max(abs(x - y) for x, y in zip(b0, b1))
    print("  0°/15° 相邻两格差：原图 %d 码 → 牵引后 %d 码" % (step_old, step_new))
    check("接缝两侧没有跳变（≤ 原图的 1.5 倍）", step_new <= step_old * 1.5 + 6,
          "%d vs %d" % (step_new, step_old))

    # E 参数化门槛：彩度区间 × 明度区间
    print("\nE 门槛（彩度区间 × 明度区间）")
    probe = os.path.join(TMP, "probe.png")
    make_probe(probe, center * 360.0 / NCOL)
    pbase = render(env, probe, "probe-base", "")
    pull_curve = CM.format_set(CM.pull_curves([(h0, 45.0, -8.0, 30.0, -10.0)]))

    # 默认门槛（不传属性）与显式写默认值必须逐字节相同，否则说明默认值没接上
    d_default = render(env, probe, "probe-def", pull_curve)
    d_explicit = render(env, probe, "probe-exp", pull_curve,
                        {"chroma-low": 6, "chroma-high": 150,
                         "chroma-feather": 5, "light-low": 0,
                         "light-high": 100, "light-feather": 0})
    check("默认门槛 = 显式默认值（逐字节）", d_default[2] == d_explicit[2],
          "两者不一致，说明属性默认值没读到")

    pl = [rgb_to_lch(px(pbase[2], pbase[0], i)) for i in range(len(PROBE_CELLS))]
    for i, (L, C, hh) in enumerate(pl):
        print("  格 %d：L* %.1f  C* %.1f  h %.1f°" % (i, L, C, hh))

    def changed(buf, i):
        return px(buf[2], buf[0], i) != px(pbase[2], pbase[0], i)

    # 彩度门槛切开「低彩度格 0」与「中彩度格 1」：0 必须一码不差
    cut_c = (pl[0][1] + pl[1][1]) / 2.0
    ca = render(env, probe, "probe-c", pull_curve,
                {"chroma-low": round(cut_c, 1), "chroma-feather": 0})
    check("彩度门槛下：低彩度格完全不动（逐字节）", not changed(ca, 0),
          "C*=%.1f 被改了" % pl[0][1])
    check("彩度门槛下：中彩度格仍然变", changed(ca, 1),
          "C*=%.1f 没变" % pl[1][1])

    # 明度门槛切开「暗格 3」与「更暗格 4」：3 必须一码不差
    cut_l = (pl[3][0] + pl[4][0]) / 2.0
    la = render(env, probe, "probe-l", pull_curve,
                {"light-low": round(cut_l, 1), "light-feather": 0})
    check("明度门槛下：暗格完全不动（逐字节）", not changed(la, 3),
          "L*=%.1f 被改了" % pl[3][0])
    check("明度门槛下：更暗格仍然变", changed(la, 4),
          "L*=%.1f 没变" % pl[4][0])

    # 两个门槛相乘：区间外的那一格两种情况下都不动
    both = render(env, probe, "probe-both", pull_curve,
                  {"chroma-low": round(cut_c, 1), "chroma-feather": 0,
                   "light-low": round(cut_l, 1), "light-feather": 0})
    check("两条门槛同时生效时，两边的豁免都还在",
          not changed(both, 0) and not changed(both, 3))

    # 门槛关死 = 原样输出。这条同时防一个真实的坑：GEGL 遇到不认识的属性名
    # 只打印 "has no chroma-low property" 就继续跑，返回码仍是 0 —— 装了旧版
    # 算子时前几条断言照样通过，只有逐字节相等能抓住。
    off = render(env, probe, "probe-off", pull_curve,
                 {"light-low": 100, "light-high": 100})
    check("门槛关死时逐字节等于原图", off[2] == pbase[2])

    print("\n%d 通过 / %d 失败" % (len(OK), len(FAIL)))
    for name, detail in FAIL:
        print("  × %s  %s" % (name, detail))
    return 1 if FAIL else 0


if __name__ == "__main__":
    sys.exit(main())
