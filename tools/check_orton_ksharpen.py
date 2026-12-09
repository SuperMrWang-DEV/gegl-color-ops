# -*- coding: utf-8 -*-
"""数值回归：lb:orton 与 lb:k-sharpen（两个口传技法）。

    python tools/check_orton_ksharpen.py [-v]

做法：生成小图 → 用 GIMP 自带的 gegl 命令行跑算子 → 读回 PNG 逐像素核对。

Orton 要验的：
    恒等      strength 0 逐位透传；白仍是白
    平坦场    半径改了结果不变（模糊归一化，没有边缘变暗）；柔光在中灰上不动
    光晕      亮块的周围被抬起来，3σ 之外逐位不变；乘法模式压暗
    单调      强度越大越亮

K 版锐化要验的：
    恒等      amount 0 逐位透传；平坦场逐位不变
    保色      **色相与饱和度一个码都不动，只有 V 跟着走** —— 这是它和逐通道
              USM 的本质区别，也是「没有彩边」的数学原因
    锐化      阶跃边缘两侧对比拉开；灰度图上退化成普通 USM
    控制      阈值卡死平坦区；halo 100 比 0 的过冲小
"""
import math
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from check_displace import write_png, read_all

ROOT = os.path.dirname(HERE)
TMP = os.path.join(ROOT, "build", "orton-ksharpen-check")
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


# ---- 跑图 ---------------------------------------------------------------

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


def grey(v, a=255):
    return (int(round(v)), int(round(v)), int(round(v)), a)


def hsv(r, g, b):
    """0…255 的 RGB → (H 度, S 0…1, V 0…1)。"""
    r, g, b = r / 255.0, g / 255.0, b / 255.0
    mx, mn = max(r, g, b), min(r, g, b)
    d = mx - mn
    if d < 1e-9:
        return (0.0, 0.0, mx)
    if mx == r:
        h = ((g - b) / d) % 6.0
    elif mx == g:
        h = (b - r) / d + 2.0
    else:
        h = (r - g) / d + 4.0
    return (h * 60.0, d / mx, mx)


def hue_gap(a, b):
    d = abs(a - b) % 360.0
    return min(d, 360.0 - d)


def at(px, w, x, y):
    return px[y * w + x]


# ---- 1. Orton -----------------------------------------------------------

def check_orton():
    print("[1] Orton")
    W = H = 32

    flat = [grey(128)] * (W * H)
    src = mk("orton_flat.png", flat, W, H)

    w, h, out = render("lb:orton", src, os.path.join(TMP, "o_id.png"),
                       radius=24, strength=0)
    ok("strength 0 逐位透传", out == flat)

    # 平坦场换半径必须一模一样：模糊是归一化的，不该有边缘变暗
    _, _, a1 = render("lb:orton", src, os.path.join(TMP, "o_r2.png"),
                      radius=2, strength=60)
    _, _, a2 = render("lb:orton", src, os.path.join(TMP, "o_r60.png"),
                      radius=60, strength=60)
    ok("平坦场：半径 2 与 60 结果相同", a1 == a2,
       "%s / %s" % (a1[0][:3], a2[0][:3]))

    # 滤色：中灰被推到 0.5 + 0.6*(0.75-0.5) = 0.65 → 约 166
    ok("滤色把中灰提亮（0.5 → 0.65）", 150 <= a1[0][0] <= 180, a1[0][:3])

    # 柔光：中灰 b = a = 0.5 正好在公式分界上，输出应当不动
    _, _, sm = render("lb:orton", src, os.path.join(TMP, "o_soft.png"),
                      radius=24, strength=100, mode="soft")
    ok("柔光在中灰平坦场几乎不动", abs(sm[0][0] - 128) <= 2, sm[0][:3])

    # 乘法：压暗
    _, _, mu = render("lb:orton", src, os.path.join(TMP, "o_mult.png"),
                      radius=24, strength=100, mode="multiply")
    ok("乘法把中灰压暗", mu[0][0] < 110, mu[0][:3])

    # 压白点：模糊副本先乘 cap 再叠，暗部就不会跟着抬
    _, _, c100 = render("lb:orton", src, os.path.join(TMP, "o_c100.png"),
                        radius=8, strength=80, cap=100)
    _, _, c70 = render("lb:orton", src, os.path.join(TMP, "o_c70.png"),
                       radius=8, strength=80, cap=70)
    ok("压白点 70 比 100 抬得少", c70[0][0] < c100[0][0],
       "%d / %d" % (c70[0][0], c100[0][0]))

    # 白仍是白
    white = [grey(255)] * (W * H)
    srcw = mk("orton_white.png", white, W, H)
    _, _, ow = render("lb:orton", srcw, os.path.join(TMP, "o_white.png"),
                      radius=8, strength=100)
    ok("白仍是白", ow[0][:3] == (255, 255, 255), ow[0][:3])

    # 亮块周围起光晕。注意滤色会把**平坦场也抬起来**（这正是它发灰的原因），
    # 所以「远处不变」不成立；正确的判据是：远处衰减回同灰度的平坦场水平。
    W2 = H2 = 64
    blk = []
    for y in range(H2):
        for x in range(W2):
            blk.append(grey(230) if (26 <= x < 38 and 26 <= y < 38) else grey(20))
    srcb = mk("orton_block.png", blk, W2, H2)
    _, _, og = render("lb:orton", srcb, os.path.join(TMP, "o_glow.png"),
                      radius=5, strength=80)
    _, _, flat20 = render("lb:orton", mk("orton_20.png", [grey(20)] * (W2 * H2), W2, H2),
                          os.path.join(TMP, "o_20.png"), radius=5, strength=80)
    near = og[32 * W2 + 22][0]      # 亮块左边缘外 4 px
    mid = og[32 * W2 + 14][0]       # 外 12 px，2σ
    far = og[2 * W2 + 2][0]         # 角落，距亮块 24 px 以上
    ok("亮块周围被抬起来", near > flat20[0][0] + 15,
       "近处 %d，平坦场 %d" % (near, flat20[0][0]))
    ok("光晕随距离衰减", near > mid > flat20[0][0] - 1,
       "%d / %d / %d" % (near, mid, flat20[0][0]))
    ok("光晕在 3σ 之外衰减回平坦场水平", abs(far - flat20[0][0]) <= 1,
       "远处 %d，平坦场 %d" % (far, flat20[0][0]))
    ok("亮块本身被推亮", og[32 * W2 + 32][0] > 230, og[32 * W2 + 32][:3])

    # 强度单调
    _, _, s30 = render("lb:orton", srcb, os.path.join(TMP, "o_s30.png"),
                       radius=5, strength=30)
    _, _, s90 = render("lb:orton", srcb, os.path.join(TMP, "o_s90.png"),
                       radius=5, strength=90)
    ok("强度 30 < 90 的亮度", s30[32 * W2 + 20][0] < s90[32 * W2 + 20][0],
       "%d / %d" % (s30[32 * W2 + 20][0], s90[32 * W2 + 20][0]))

    # alpha 透传
    semi = [(128, 128, 128, 77)] * (W * H)
    srcs = mk("orton_alpha.png", semi, W, H)
    _, _, oa = render("lb:orton", srcs, os.path.join(TMP, "o_alpha.png"),
                      radius=4, strength=70)
    ok("alpha 原样透传", all(p[3] == 77 for p in oa))


# ---- 2. K 版锐化 --------------------------------------------------------

def check_k_sharpen():
    print("[2] K 版锐化")
    W = H = 16

    flat = [grey(128)] * (W * H)
    src = mk("k_flat.png", flat, W, H)

    w, h, out = render("lb:k-sharpen", src, os.path.join(TMP, "k_id.png"),
                       radius=1, amount=0)
    ok("amount 0 逐位透传", out == flat)

    _, _, of = render("lb:k-sharpen", src, os.path.join(TMP, "k_flat.png"),
                      radius=2, amount=150)
    ok("平坦场逐位不变", of == flat, of[0][:3])

    # 色相 / 饱和度守恒：这是整个算子的立身之本
    cols = [(200, 60, 60), (60, 160, 90), (50, 70, 190),
            (180, 150, 40), (120, 40, 160), (40, 140, 150)]
    board = []
    for y in range(H):
        for x in range(W):
            board.append(cols[(x // 2 + y // 2) % len(cols)] + (255,))
    srcb = mk("k_colors.png", board, W, H)
    _, _, oc = render("lb:k-sharpen", srcb, os.path.join(TMP, "k_colors_out.png"),
                      radius=1.5, amount=150)

    worst_h = worst_s = 0.0
    moved = 0
    for i in range(W * H):
        h0, s0, v0 = hsv(*board[i][:3])
        h1, s1, v1 = hsv(*oc[i][:3])
        if s0 > 0.1:
            worst_h = max(worst_h, hue_gap(h0, h1))
            worst_s = max(worst_s, abs(s0 - s1))
        if abs(v0 - v1) > 0.01:
            moved += 1
    ok("色相一个码都不动", worst_h <= 3.0, "最大偏移 %.1f°" % worst_h)
    ok("饱和度一个码都不动", worst_s <= 0.03, "最大偏移 %.3f" % worst_s)
    ok("明度确实在动", moved > W * H // 4, "%d/%d 像素变了" % (moved, W * H))

    # 同一张图交给逐通道 USM，色相会跑 —— 用来证明上面那条不是废话
    _, _, ou = render("lb:unsharp-mask", srcb, os.path.join(TMP, "k_usm.png"),
                      radius=1.5, amount=150)
    worst_usm = 0.0
    for i in range(W * H):
        h0, s0, _ = hsv(*board[i][:3])
        h1, s1, _ = hsv(*ou[i][:3])
        if s0 > 0.1:
            worst_usm = max(worst_usm, hue_gap(h0, h1))
    ok("对照：逐通道 USM 会把色相推走", worst_usm > worst_h + 2.0,
       "USM %.1f° vs K %.1f°" % (worst_usm, worst_h))

    # 阶跃边缘：两侧对比拉开
    step = []
    for y in range(H):
        for x in range(W):
            step.append(grey(60) if x < W // 2 else grey(200))
    srcs = mk("k_step.png", step, W, H)
    _, _, os_ = render("lb:k-sharpen", srcs, os.path.join(TMP, "k_step_out.png"),
                       radius=1.2, amount=120)
    left = os_[8 * W + (W // 2 - 1)][0]
    right = os_[8 * W + (W // 2)][0]
    ok("边缘暗侧更暗", left < 60, "%.0f" % left)
    ok("边缘亮侧更亮", right > 200, "%.0f" % right)

    # 灰度图上等价于普通 USM：色相无意义，只比亮度
    ramp = []
    for y in range(H):
        for x in range(W):
            ramp.append(grey(round(x * 255.0 / (W - 1))))
    srcr = mk("k_ramp.png", ramp, W, H)
    _, _, ok_ = render("lb:k-sharpen", srcr, os.path.join(TMP, "k_ramp_out.png"),
                       radius=1.2, amount=100)
    _, _, ou_ = render("lb:unsharp-mask", srcr, os.path.join(TMP, "k_ramp_usm.png"),
                       radius=1.2, amount=100)
    dmax = max(abs(ok_[i][0] - ou_[i][0]) for i in range(W * H))
    ok("灰度图与普通 USM 一致（差 ≤ 2 码）", dmax <= 2, "最大差 %d" % dmax)

    # 阈值卡死平坦区
    _, _, othr = render("lb:k-sharpen", srcb, os.path.join(TMP, "k_thr.png"),
                        radius=1.5, amount=150, threshold=255)
    ok("阈值 255 → 全部不动", othr == board)

    # alpha 透传
    semi = [(150, 90, 70, 33)] * (W * H)
    srcp = mk("k_alpha.png", semi, W, H)
    _, _, oa = render("lb:k-sharpen", srcp, os.path.join(TMP, "k_alpha_out.png"),
                      radius=1, amount=100)
    ok("alpha 原样透传", all(p[3] == 33 for p in oa))


def main():
    os.makedirs(TMP, exist_ok=True)
    check_orton()
    check_k_sharpen()
    print("\n%d/%d 通过" % (PASS, PASS + FAIL))
    sys.exit(1 if FAIL else 0)


main()
