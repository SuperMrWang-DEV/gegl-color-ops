# -*- coding: utf-8 -*-
"""数值回归：lb:color-warp（Lab 空间里的色彩云推）。

    python tools/check_color_warp.py [-v]

做法：生成小图 → 用 GIMP 自带的 gegl 命令行跑算子 → 读回 PNG 逐像素核对。
判定是结构性的，不写死某一版的实现细节：

    恒等      amount 0 / 源=目标 → 逐位不变
    落点      amount 100 时起点色精确落在终点色上；50 落在 Lab 中点
    云的范围  位移随 ΔE 单调下降；reach 0 时 3σ 外不动；半径加倍位移变大
    全幅跟随  reach 100 时每个颜色等量平移；40 时远处恰好走四成
    明度      勾上 Keep lightness 后 L 不动、a/b 照走
    结构      渐变不折返、alpha 透传、结果确定

为什么「落点」和「中点」都按 Lab 量：算子是在 Lab 里线性推进的，不是
在 sRGB 编码值上插值。amount 50 的正确期望是 (L_src + L_dst)/2 转回 sRGB，
而不是两个 8 位值的平均——后者会偏亮。
"""
import math
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from check_displace import write_png, read_all

ROOT = os.path.dirname(HERE)
TMP = os.path.join(ROOT, "build", "color-warp-check")
GEGL = os.environ.get("GEGL", r"D:/fastsoftware/GIMP 3/bin/gegl.exe")
SYS_OPS = r"D:/fastsoftware/GIMP 3/lib/gegl-0.4"

VERBOSE = "-v" in sys.argv
PASS = FAIL = 0


def ok(name, cond, detail=""):
    global PASS, FAIL
    if cond:
        PASS += 1
        if VERBOSE:
            print("  ok   %s %s" % (name, detail))
    else:
        FAIL += 1
        print("  FAIL %s  %s" % (name, detail))


# ---- 色彩换算 / colour maths ------------------------------------------------

XN, YN, ZN = 0.95047, 1.0, 1.08883


def _lin(v8):
    s = v8 / 255.0
    return s / 12.92 if s <= 0.04045 else ((s + 0.055) / 1.055) ** 2.4


def _enc(y):
    v = 12.92 * y if y <= 0.0031308 else 1.055 * (y ** (1.0 / 2.4)) - 0.055
    return v * 255.0


def _f(t):
    return t ** (1.0 / 3.0) if t > 0.008856 else 7.787 * t + 16.0 / 116.0


def lab_of_rgb8(r, g, b):
    """sRGB(0…255) → Lab（D65）。算子用的是 babl，量程一致：L 0…100，a/b ±128。"""
    rl, gl, bl = _lin(r), _lin(g), _lin(b)
    x = 0.4124564 * rl + 0.3575761 * gl + 0.1804375 * bl
    y = 0.2126729 * rl + 0.7151522 * gl + 0.0721750 * bl
    z = 0.0193339 * rl + 0.1191920 * gl + 0.9503041 * bl
    fx, fy, fz = _f(x / XN), _f(y / YN), _f(z / ZN)
    return (116.0 * fy - 16.0, 500.0 * (fx - fy), 200.0 * (fy - fz))


def v8_of_L(L):
    """灰阶的 L* → sRGB 0…255（a = b = 0 时 Y 与 L* 一一对应）。"""
    y = ((L + 16.0) / 116.0) ** 3 if L > 8.0 else L / 903.3
    return _enc(y)


def L_of_v8(v):
    return lab_of_rgb8(v, v, v)[0]


def grey(v, a=255):
    return (int(round(v)), int(round(v)), int(round(v)), a)


# ---- 跑图 / rendering -------------------------------------------------------

def render(op, src, dst, **params):
    env = dict(os.environ)
    env["GEGL_PATH"] = ";".join([os.path.join(ROOT, "build"), SYS_OPS])
    cmd = [GEGL, src, "-o", dst, "--", op]
    cmd += ["%s=%s" % (k.replace("_", "-"), v) for k, v in params.items()]
    r = subprocess.run(cmd, env=env, capture_output=True, text=True)
    if r.returncode != 0 or not os.path.exists(dst):
        raise SystemExit("gegl 渲染失败 %s\n%s\n%s" % (" ".join(cmd), r.stdout, r.stderr))
    w, h, px = read_all(dst)
    return w, h, px


def mk(name, px, w, h):
    p = os.path.join(TMP, name)
    write_png(p, px, w, h)
    return p


def bands(values, w, h, block=None):
    """竖条图：每块等宽，颜色来自 values。"""
    n = len(values)
    bw = w // n
    px = []
    for y in range(h):
        for x in range(w):
            px.append(values[min(n - 1, x // bw)])
    return px


def L_at(px, i):
    r, g, b = px[i][0], px[i][1], px[i][2]
    return lab_of_rgb8(r, g, b)[0]


def lab_at(px, i):
    return lab_of_rgb8(px[i][0], px[i][1], px[i][2])


def main():
    os.makedirs(TMP, exist_ok=True)
    W = H = 16

    # ---- 1. 恒等 -----------------------------------------------------------
    base = bands([grey(64), grey(128), grey(192), grey(255)], W, H)
    src = mk("bands.png", base, W, H)

    w, h, out = render("lb:color-warp", src, os.path.join(TMP, "id0.png"),
                       source="#808080", target="#b0202a", amount=0)
    ok("Amount 0 逐位不变", out == base, "%d 像素" % len(out))

    w, h, out = render("lb:color-warp", src, os.path.join(TMP, "id1.png"),
                       source="#808080", target="#808080", amount=100)
    ok("源色 = 目标色时逐位不变", out == base)

    # ---- 2. 精确落点 -------------------------------------------------------
    flat = [(176, 32, 42, 255)] * (W * H)          # #b0202a
    src = mk("red.png", flat, W, H)
    w, h, out = render("lb:color-warp", src, os.path.join(TMP, "land.png"),
                       source="#b0202a", target="#2f6fa8", amount=100)
    dmax = max(abs(out[0][c] - (47, 111, 168, 255)[c]) for c in range(3))
    ok("彩色起点精确落在终点", dmax <= 1, "偏差 %d 码" % dmax)

    grey128 = [grey(128)] * (W * H)
    src = mk("g128.png", grey128, W, H)
    w, h, out = render("lb:color-warp", src, os.path.join(TMP, "g_land.png"),
                       source="#808080", target="#b0b0b0", amount=100)
    ok("灰阶起点精确落在终点", abs(out[0][0] - 176) <= 1, str(out[0][0]))

    # amount 50 应该落在 Lab 中点，而不是 8 位值的中点（后者偏亮）
    Ls, Lt = L_of_v8(128), L_of_v8(176)
    want = v8_of_L(0.5 * (Ls + Lt))
    w, h, out = render("lb:color-warp", src, os.path.join(TMP, "g_half.png"),
                       source="#808080", target="#b0b0b0", amount=50)
    ok("Amount 50 落在 Lab 中点", abs(out[0][0] - want) <= 1.5,
       "得到 %d，Lab 中点 %d，8 位中点 152" % (out[0][0], round(want)))

    w, h, out = render("lb:color-warp", src, os.path.join(TMP, "g_over.png"),
                       source="#808080", target="#b0b0b0", amount=150)
    ok("Amount 150 越过终点", out[0][0] > 176, str(out[0][0]))

    # ---- 3. 云的范围（reach 0：纯局部） -----------------------------------
    # 源灰 L≈53.6，目标灰 L≈71.6，两色相距约 18。三块测试色分别距源 6 / 12 / 36。
    S = L_of_v8(128)
    near = round(v8_of_L(S + 6))       # 0.5σ（σ = 12）
    mid = round(v8_of_L(S + 12))       # 1σ
    far = round(v8_of_L(S + 36))       # 3σ
    img = bands([grey(128), grey(near), grey(mid), grey(far)], W, H)
    src = mk("cloud.png", img, W, H)
    w, h, out = render("lb:color-warp", src, os.path.join(TMP, "cloud_out.png"),
                       source="#808080", target="#b0b0b0", amount=100, radius=12,
                       reach=0)

    def shift(i):
        return L_at(out, i) - L_at(img, i)

    d0, d_near, d_mid, d_far = shift(0), shift(W // 4 + 2), shift(W // 2 + 2), shift(3 * W // 4 + 2)
    ok("源色位移最大", d0 > d_near > d_mid, "%.1f > %.1f > %.1f" % (d0, d_near, d_mid))
    ok("reach 0 时 3σ 之外不动", abs(d_far) < 0.4, "%.2f" % d_far)
    ok("0.5σ 处走到七成以上", d_near > d0 * 0.7, "%.1f / %.1f" % (d_near, d0))

    # 半径加倍：同一中间色被拖得更远
    w, h, wide = render("lb:color-warp", src, os.path.join(TMP, "cloud_wide.png"),
                        source="#808080", target="#b0b0b0", amount=100, radius=24,
                        reach=0)
    ok("半径加倍后中间色走得更远",
       L_at(wide, W // 2 + 2) - L_at(img, W // 2 + 2) > d_mid * 1.4,
       "%.1f vs %.1f" % (L_at(wide, W // 2 + 2) - L_at(img, W // 2 + 2), d_mid))

    # 衰减指数：1 的尾巴长，4 的边界硬（在 u = 1.5 处比，u = 1 处两者相同）
    edge = round(v8_of_L(S + 18))
    img2 = bands([grey(128), grey(edge)], W, H)
    src2 = mk("tail.png", img2, W, H)
    w, h, soft = render("lb:color-warp", src2, os.path.join(TMP, "tail1.png"),
                        source="#808080", target="#b0b0b0", amount=100,
                        radius=12, falloff=1, reach=0)
    w, h, hard = render("lb:color-warp", src2, os.path.join(TMP, "tail4.png"),
                        source="#808080", target="#b0b0b0", amount=100,
                        radius=12, falloff=4, reach=0)
    s_soft = L_at(soft, W // 2 + 2) - L_at(img2, W // 2 + 2)
    s_hard = L_at(hard, W // 2 + 2) - L_at(img2, W // 2 + 2)
    ok("衰减指数越大边缘越硬", s_hard < s_soft * 0.4,
       "%.1f vs %.1f" % (s_hard, s_soft))

    # ---- 3b. 全幅跟随：远处的颜色也要动 -----------------------------------
    # 4σ 之外那块在 reach 0 时不动，reach 40 时应该恰好走到四成。
    w, h, far40 = render("lb:color-warp", src, os.path.join(TMP, "far40.png"),
                         source="#808080", target="#b0b0b0", amount=100,
                         radius=12, reach=40)
    d_far40 = L_at(far40, 3 * W // 4 + 2) - L_at(img, 3 * W // 4 + 2)
    ok("reach 40 时远处也动", d_far40 > 3.0, "%.1f" % d_far40)
    ok("远处走的正是四成", abs(d_far40 - d0 * 0.4) < 1.2,
       "%.1f vs 四成 %.1f" % (d_far40, d0 * 0.4))

    # reach 100：整幅等量平移。四块里最远那块 L≈89.6，加 18 会越过 L=100
    # 被色域上限截住——那是 clamp 的账，所以只比前三块（都不越界）。
    w, h, all100 = render("lb:color-warp", src, os.path.join(TMP, "all100.png"),
                          source="#808080", target="#b0b0b0", amount=100,
                          radius=12, reach=100)
    ds = [L_at(all100, i) - L_at(img, i)
          for i in (2, W // 4 + 2, W // 2 + 2)]
    ok("reach 100 时每块颜色等量平移",
       max(ds) - min(ds) < 1.0, " / ".join("%.1f" % v for v in ds))
    ok("reach 100 时最远块顶到 L 上限为止",
       L_at(all100, 3 * W // 4 + 2) > 98.0,
       "%.1f" % L_at(all100, 3 * W // 4 + 2))

    # ---- 3c. 收敛：颜色族向目标收拢，而不是整块平移 -----------------------
    # 取一块比目标色还亮的灰：平移会把它继续推亮（撞到 255），收敛把它拉回来。
    # 两种模式在源色处结果相同（w=1，都精确落在目标），差别只在非源色上。
    T_L = L_of_v8(176)
    above = round(v8_of_L(T_L + 18))
    conv_img = bands([grey(128), grey(above)], W, H)
    src = mk("conv.png", conv_img, W, H)

    w, h, sh = render("lb:color-warp", src, os.path.join(TMP, "conv_sh.png"),
                      source="#808080", target="#b0b0b0", amount=100,
                      radius=1, reach=50)
    w, h, cv = render("lb:color-warp", src, os.path.join(TMP, "conv_cv.png"),
                      source="#808080", target="#b0b0b0", amount=100,
                      radius=1, reach=50, converge=1)
    i2 = W // 2 + 2
    d_sh = L_at(sh, i2) - L_at(conv_img, i2)
    d_cv = L_at(cv, i2) - L_at(conv_img, i2)
    ok("平移把目标之上的灰继续推亮", d_sh > 4.0, "%+.1f" % d_sh)
    ok("收敛把目标之上的灰拉回来", d_cv < -4.0, "%+.1f" % d_cv)
    ok("收敛时起点仍精确落在终点", abs(L_at(cv, 2) - T_L) < 1.0,
       "%.1f vs %.1f" % (L_at(cv, 2), T_L))

    # reach 100：整幅一起朝目标插值，amount 100 时全部变成目标色
    w, h, allc = render("lb:color-warp", src, os.path.join(TMP, "conv_all.png"),
                        source="#808080", target="#b0b0b0", amount=100,
                        radius=1, reach=100, converge=1)
    ok("收敛 + reach 100 时整幅变成目标色",
       abs(L_at(allc, 2) - T_L) < 1.0 and abs(L_at(allc, i2) - T_L) < 1.0,
       "%.1f / %.1f vs %.1f" % (L_at(allc, 2), L_at(allc, i2), T_L))

    # 256 级灰阶：收敛的位移朝 T，所以任何参与收敛的颜色都不会比原来更远离 T
    # （远处 w = 0 的颜色原地不动，本来就在 T 之上）。平移则会把比 T 更亮的
    # 颜色继续往亮推，在 8 位图上就是撞 255。
    ramp3 = [grey(x) for x in range(256)]
    px = []
    for y in range(8):
        px.extend(ramp3)
    src = mk("ramp256.png", px, 256, 8)
    w, h, over_sh = render("lb:color-warp", src, os.path.join(TMP, "over_sh.png"),
                           source="#404040", target="#c0c0c0", amount=100,
                           radius=4, reach=0)
    w, h, over_cv = render("lb:color-warp", src, os.path.join(TMP, "over_cv.png"),
                           source="#404040", target="#c0c0c0", amount=100,
                           radius=4, reach=0, converge=1)
    top_sh = max(L_at(over_sh, x) for x in range(256))
    worst = max(abs(L_at(over_cv, x) - T_L) - abs(L_at(ramp3, x) - T_L)
                for x in range(256))
    ok("平移把比目标更亮的颜色推过目标", top_sh > T_L + 3.0,
       "最高 %.1f，目标 %.1f" % (top_sh, T_L))
    ok("收敛不让颜色比原来更远离目标", worst <= 0.8,
       "最大多走了 %.1f" % worst)

    # ---- 4. 明度 -----------------------------------------------------------
    # 源是暗红、目标是中灰：色度差得远、明度差 50。目标特意选在色域内，
    # 否则 Lab 里保住的 L 会在转回 sRGB 时被色域裁剪改掉（那是裁剪的账，
    # 不是算子的账）。
    dark_red = [(128, 0, 0, 255)] * (W * H)
    src = mk("darkred.png", dark_red, W, H)
    w, h, keep = render("lb:color-warp", src, os.path.join(TMP, "keep.png"),
                        source="#800000", target="#c0c0c0", amount=100,
                        radius=60, reach=0, keep_lightness=1)
    w, h, full = render("lb:color-warp", src, os.path.join(TMP, "full.png"),
                        source="#800000", target="#c0c0c0", amount=100,
                        radius=60, reach=0, keep_lightness=0)
    L_in = lab_at(dark_red, 0)[0]
    # 暗部一个 8 位码就是 0.7 个 L，所以按「灰阶码数」判，不按 L 判；
    # 顺带要求结果真的中性（a/b 归零），否则 L 相等可能只是巧合。
    # 容差 2.5 码：babl 的 Lab 是 D50，和本文件里的 D65 公式在暗部差 1–2 码，
    # 这不是算子的误差（不勾 Keep lightness 时同样的输入会走 130 码）。
    want_grey = v8_of_L(L_in)
    ok("Keep lightness 时 L 不动",
       abs(keep[0][0] - want_grey) <= 2.5 and abs(lab_at(keep, 0)[1]) < 1.0,
       "L %.2f -> %.2f（灰阶 %d，期望 %d）"
       % (L_in, lab_at(keep, 0)[0], keep[0][0], round(want_grey)))
    ok("Keep lightness 时 a/b 照走",
       abs(lab_at(keep, 0)[1] - lab_at(dark_red, 0)[1]) > 8,
       "a %.1f -> %.1f" % (lab_at(dark_red, 0)[1], lab_at(keep, 0)[1]))
    ok("不勾时 L 一起动", abs(lab_at(full, 0)[0] - L_in) > 10,
       "%.1f -> %.1f" % (L_in, lab_at(full, 0)[0]))

    # ---- 5. 结构 -----------------------------------------------------------
    # 32 级灰阶渐变：半径给到两色距离的两倍，映射必须单调，不能折返
    ramp = [grey(round(x * 255.0 / (W - 1))) for x in range(W)]
    px = []
    for y in range(H):
        px.extend(ramp)
    src = mk("ramp.png", px, W, H)
    w, h, out = render("lb:color-warp", src, os.path.join(TMP, "ramp_out.png"),
                       source="#404040", target="#c0c0c0", amount=100, radius=80,
                       reach=0)
    vals = [out[y * W + x][0] for x in range(W)]
    ok("宽半径下渐变不折返",
       all(vals[i] <= vals[i + 1] for i in range(W - 1)),
       "%d..%d" % (vals[0], vals[-1]))

    # 半径远大于画面里所有颜色距离 → 整幅等量平移
    # （radius 的 value_range 上限是 80，超了 GEGL 会整条忽略、悄悄用回默认值）
    big = bands([grey(112), grey(144)], W, H)
    src = mk("big.png", big, W, H)
    w, h, out = render("lb:color-warp", src, os.path.join(TMP, "big_out.png"),
                       source="#808080", target="#a0a0a0", amount=100, radius=80,
                       reach=100)
    d_left = L_at(out, 2) - L_at(big, 2)
    d_right = L_at(out, W - 3) - L_at(big, W - 3)
    ok("半径极大时整幅等量平移", abs(d_left - d_right) < 0.8,
       "%.2f vs %.2f" % (d_left, d_right))

    # alpha 透传
    al = [(176, 32, 42, a) for a in (0, 60, 128, 200) for _ in range(W // 4)]
    px = [al[x % len(al)] for y in range(H) for x in range(W)]
    src = mk("alpha.png", px, W, H)
    w, h, out = render("lb:color-warp", src, os.path.join(TMP, "alpha_out.png"),
                       source="#b0202a", target="#2f6fa8", amount=100)
    ok("alpha 原样透传", all(out[i][3] == px[i][3] for i in range(len(px))))

    # 确定性与边界
    w, h, again = render("lb:color-warp", src, os.path.join(TMP, "again.png"),
                         source="#b0202a", target="#2f6fa8", amount=100)
    ok("同参数两次结果相同", again == out)

    black = [(0, 0, 0, 255)] * (W * H)
    src = mk("black.png", black, W, H)
    w, h, out = render("lb:color-warp", src, os.path.join(TMP, "black_out.png"),
                       source="#000000", target="#ffffff", amount=150, radius=80,
                       reach=0)
    ok("全黑推到过冲不产生非法值",
       all(0 <= c <= 255 for p in out for c in p), str(out[0]))

    # 收尾格式要和 run_plugin_checks 的 COUNT_RE 对得上（"N/M 通过"），
    # 否则站点上的断言数会变成「—」。
    print("\n%d/%d 通过" % (PASS, PASS + FAIL))
    return 1 if FAIL else 0


if __name__ == "__main__":
    sys.exit(main())
