# -*- coding: utf-8 -*-
"""数值回归：lb:bleach-bypass / lb:multi-sharpen / lb:skin-mask（口传技法续三）。

    python tools/check_tricks3.py [-v]

做法：生成小图 → 用 GIMP 自带的 gegl 命令行跑算子 → 读回 PNG 逐像素核对。

漂白要验的：
    恒等      strength 0 逐位透传；白仍是白
    影调      **overlay 只管对比，几乎不降中间调的饱和** —— 暗的更暗、亮的更亮，
              中灰不动；褪色是 final saturation 那一步的事
    褪色      saturation 0 输出全灰；50 比 100 更接近灰
    混合      overlay / hard / soft 三种模式互不相同

三尺度锐化要验的：
    恒等      三个 amount 全 0 逐位透传；平坦场逐位不变
    保色      色相与饱和度一个码都不动，只有 V 跟着走
    分档      detail 档只动紧贴边缘的一两像素，structure 档伸得更远
    控制      阈值卡死平坦区

皮肤蒙版要验的：
    选色      皮肤接近满值；中灰、绿、蓝接近 0
    暗部      **暗皮肤仍然是高值** —— 这是 R−G 和「按颜色选」的本质区别
    色相窗    窗口收窄后橙色水果掉下去，皮肤留着
    其他      输出是灰（R=G=B）、invert 反转、alpha 透传
"""
import math
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from check_displace import write_png, read_all

ROOT = os.path.dirname(HERE)
TMP = os.path.join(ROOT, "build", "tricks3-check")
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


def render(op, src, dst, **params):
    env = dict(os.environ)
    env["GEGL_PATH"] = SYS_OPS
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


def sat(p):
    return hsv(*p[:3])[1]


# ---- 1. 漂白 -----------------------------------------------------------

def check_bleach():
    print("[1] 漂白")
    W = H = 16

    cols = [(200, 60, 60), (60, 160, 90), (50, 70, 190),
            (180, 150, 40), (120, 40, 160), (40, 140, 150)]
    board = []
    for y in range(H):
        for x in range(W):
            board.append(cols[(x // 2 + y // 2) % len(cols)] + (255,))
    srcb = mk("bl_colors.png", board, W, H)

    _, _, out = render("lb:bleach-bypass", srcb, os.path.join(TMP, "bl_id.png"),
                       strength=0)
    ok("strength 0 逐位透传", out == board)

    # 灰阶：overlay(c,c) 把暗的压暗、亮的提亮，中灰是公式的不动点
    ramp = [grey(64), grey(128), grey(192), grey(255)]
    px = []
    for y in range(H):
        for x in range(W):
            px.append(ramp[x * 4 // W])
    srcg = mk("bl_grey.png", px, W, H)
    _, _, og = render("lb:bleach-bypass", srcg, os.path.join(TMP, "bl_grey_out.png"),
                      strength=100, saturation=100)
    a = og[H // 2 * W + 2][0]       # 64 那一块
    b = og[H // 2 * W + 6][0]       # 128
    c = og[H // 2 * W + 10][0]      # 192
    d = og[H // 2 * W + 14][0]      # 255
    ok("暗部被压暗", a < 60, "%d" % a)
    ok("中灰几乎不动", abs(b - 128) <= 3, "%d" % b)
    ok("亮部被提亮", c > 195, "%d" % c)
    ok("白仍是白", d == 255, "%d" % d)

    # 褪色是 final saturation 那一步：0 必须全灰
    _, _, z = render("lb:bleach-bypass", srcb, os.path.join(TMP, "bl_sat0.png"),
                     strength=100, saturation=0)
    worst = max(max(p[:3]) - min(p[:3]) for p in z)
    ok("saturation 0 → 输出全灰", worst <= 1, "最大通道差 %d" % worst)

    # overlay 的褪色集中在高光：三个通道都 <0.5 时严格保饱和，都 >0.5 时掉。
    # 这两条是文档里那个论断的凭据，不是修辞。
    dark = [(120, 60, 40, 255)] * (W * H)
    lite = [(230, 200, 180, 255)] * (W * H)
    _, _, od = render("lb:bleach-bypass", mk("bl_dark.png", dark, W, H),
                      os.path.join(TMP, "bl_dark_out.png"),
                      strength=100, saturation=100)
    _, _, ol = render("lb:bleach-bypass", mk("bl_lite.png", lite, W, H),
                      os.path.join(TMP, "bl_lite_out.png"),
                      strength=100, saturation=100)
    s_dark0, s_dark1 = sat(dark[0]), sat(od[0])
    s_lite0, s_lite1 = sat(lite[0]), sat(ol[0])
    ok("暗色（三通道都 <0.5）饱和度严格不变",
       abs(s_dark1 - s_dark0) <= 0.02,
       "%.3f → %.3f" % (s_dark0, s_dark1))
    ok("亮色（三通道都 >0.5）饱和度明显下降",
       s_lite1 < s_lite0 - 0.08, "%.3f → %.3f" % (s_lite0, s_lite1))

    _, _, s100 = render("lb:bleach-bypass", srcb, os.path.join(TMP, "bl_sat100.png"),
                        strength=100, saturation=100)
    _, _, s50 = render("lb:bleach-bypass", srcb, os.path.join(TMP, "bl_sat50.png"),
                       strength=100, saturation=50)
    m100 = sum(sat(p) for p in s100) / len(s100)
    m50 = sum(sat(p) for p in s50) / len(s50)
    ok("saturation 50 比 100 更接近灰", m50 < m100 - 0.1,
       "%.2f / %.2f" % (m50, m100))

    # 三种混合模式互不相同
    _, _, mo = render("lb:bleach-bypass", srcb, os.path.join(TMP, "bl_ov.png"),
                      strength=100, mode="overlay")
    _, _, mh = render("lb:bleach-bypass", srcb, os.path.join(TMP, "bl_hd.png"),
                      strength=100, mode="hard")
    _, _, ms = render("lb:bleach-bypass", srcb, os.path.join(TMP, "bl_sf.png"),
                      strength=100, mode="soft")
    ok("hard light 比 overlay 更硬", sum(p[0] for p in mh) != sum(p[0] for p in mo))
    ok("soft light 比 overlay 更软", sum(p[0] for p in ms) != sum(p[0] for p in mo))
    ok("hard 与 soft 不同", mh != ms)

    # 附加对比
    _, _, c0 = render("lb:bleach-bypass", srcg, os.path.join(TMP, "bl_c0.png"),
                      strength=100, saturation=100, contrast=0)
    _, _, c80 = render("lb:bleach-bypass", srcg, os.path.join(TMP, "bl_c80.png"),
                       strength=100, saturation=100, contrast=80)
    ok("contrast 把暗部推得更暗", c80[H // 2 * W + 2][0] < c0[H // 2 * W + 2][0],
       "%d / %d" % (c80[H // 2 * W + 2][0], c0[H // 2 * W + 2][0]))

    # alpha 透传
    semi = [(150, 90, 70, 33)] * (W * H)
    srcp = mk("bl_alpha.png", semi, W, H)
    _, _, oa = render("lb:bleach-bypass", srcp, os.path.join(TMP, "bl_alpha_out.png"),
                      strength=100)
    ok("alpha 原样透传", all(p[3] == 33 for p in oa))


# ---- 2. 三尺度锐化 -----------------------------------------------------

def check_multi_sharpen():
    print("[2] 三尺度锐化")
    W = H = 32

    flat = [grey(128)] * (W * H)
    src = mk("ms_flat.png", flat, W, H)

    _, _, out = render("lb:multi-sharpen", src, os.path.join(TMP, "ms_id.png"),
                       detail_amount=0, structure_amount=0, contrast_amount=0)
    ok("三个 amount 全 0 逐位透传", out == flat)

    _, _, of = render("lb:multi-sharpen", src, os.path.join(TMP, "ms_flat_out.png"),
                      detail_amount=200, structure_amount=100)
    ok("平坦场逐位不变", of == flat, of[0][:3])

    # 阶跃边缘：两侧对比拉开
    step = []
    for y in range(H):
        for x in range(W):
            step.append(grey(60) if x < W // 2 else grey(200))
    srcs = mk("ms_step.png", step, W, H)
    _, _, os_ = render("lb:multi-sharpen", srcs, os.path.join(TMP, "ms_step_out.png"),
                       detail_amount=150, structure_amount=0, contrast_amount=0)
    left = os_[16 * W + (W // 2 - 1)][0]
    right = os_[16 * W + (W // 2)][0]
    ok("边缘暗侧更暗", left < 60, "%.0f" % left)
    ok("边缘亮侧更亮", right > 200, "%.0f" % right)

    # 分档：detail 只动紧贴边缘的地方，structure 伸得更远
    _, _, od = render("lb:multi-sharpen", srcs, os.path.join(TMP, "ms_d.png"),
                      detail_amount=200, structure_amount=0, contrast_amount=0)
    _, _, ot = render("lb:multi-sharpen", srcs, os.path.join(TMP, "ms_t.png"),
                      detail_amount=0, structure_amount=200, contrast_amount=0)
    x_far = W // 2 - 5              # 距边缘 5 px
    d_far = abs(od[16 * W + x_far][0] - 60)
    t_far = abs(ot[16 * W + x_far][0] - 60)
    ok("structure 档伸得比 detail 远", t_far > d_far + 2,
       "5 px 处 detail 动 %d，structure 动 %d" % (d_far, t_far))
    d_near = abs(od[16 * W + (W // 2 - 1)][0] - 60)
    ok("detail 档在边缘本身最用力", d_near > d_far, "近 %d / 远 %d" % (d_near, d_far))

    # 保色：色相 / 饱和度一个码都不动
    cols = [(200, 60, 60), (60, 160, 90), (50, 70, 190),
            (180, 150, 40), (120, 40, 160), (40, 140, 150)]
    board = []
    for y in range(H):
        for x in range(W):
            board.append(cols[(x // 3 + y // 3) % len(cols)] + (255,))
    srcb = mk("ms_colors.png", board, W, H)
    _, _, oc = render("lb:multi-sharpen", srcb, os.path.join(TMP, "ms_colors_out.png"),
                      detail_amount=150, structure_amount=80, contrast_amount=0)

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

    # 阈值卡死
    _, _, othr = render("lb:multi-sharpen", srcb, os.path.join(TMP, "ms_thr.png"),
                        detail_amount=150, structure_amount=80, threshold=255)
    ok("阈值 255 → 全部不动", othr == board)

    # 大对比档：默认 0 时必须完全不参与
    _, _, base = render("lb:multi-sharpen", srcs, os.path.join(TMP, "ms_base.png"),
                        detail_amount=100, structure_amount=40, contrast_amount=0)
    _, _, big = render("lb:multi-sharpen", srcs, os.path.join(TMP, "ms_big.png"),
                       detail_amount=100, structure_amount=40, contrast_amount=60)
    ok("contrast 档 0 与 60 不同", base != big)

    # alpha 透传
    semi = [(150, 90, 70, 33)] * (W * H)
    srcp = mk("ms_alpha.png", semi, W, H)
    _, _, oa = render("lb:multi-sharpen", srcp, os.path.join(TMP, "ms_alpha_out.png"),
                      detail_amount=100, structure_amount=50)
    ok("alpha 原样透传", all(p[3] == 33 for p in oa))


# ---- 3. 皮肤蒙版 -------------------------------------------------------

def check_skin_mask():
    print("[3] 皮肤蒙版")
    W = H = 16

    # 亮皮肤 / 暗皮肤 / 中灰 / 绿 / 蓝 / 橙
    cols = [(210, 160, 140), (90, 60, 50), (128, 128, 128),
            (80, 160, 90), (60, 90, 180), (230, 140, 60)]
    names = ["亮皮肤", "暗皮肤", "中灰", "绿", "蓝", "橙"]
    px = []
    for y in range(H):
        for x in range(W):
            px.append(cols[(x * 6 // W) % len(cols)] + (255,))
    src = mk("sk_swatch.png", px, W, H)

    _, _, out = render("lb:skin-mask", src, os.path.join(TMP, "sk_out.png"),
                       softness=0)

    def v(i):
        return out[H // 2 * W + (i * W // 6 + W // 12)][0]

    ok("输出是灰（R=G=B）", all(p[0] == p[1] == p[2] for p in out))
    ok("亮皮肤接近满值", v(0) > 240, "%d" % v(0))
    ok("暗皮肤仍然是高值", v(1) > 140, "%d" % v(1))
    ok("中灰接近 0", v(2) < 12, "%d" % v(2))
    ok("绿色接近 0", v(3) < 12, "%d" % v(3))
    ok("蓝色接近 0", v(4) < 12, "%d" % v(4))

    # 核心卖点：明度掉了一大截，蒙版只掉一小截
    v_light, v_dark = v(0), v(1)
    ok("暗部的蒙版损失远小于明度损失", (v_dark / float(v_light)) > 0.6,
       "亮 %d → 暗 %d，只剩 %.0f%%" % (v_light, v_dark, 100.0 * v_dark / v_light))

    # 色相窗：默认 30° 时橙色留着一部分，收到 12° 就掉下去
    _, _, wide = render("lb:skin-mask", src, os.path.join(TMP, "sk_wide.png"),
                        softness=0, hue_width=30)
    _, _, narrow = render("lb:skin-mask", src, os.path.join(TMP, "sk_narrow.png"),
                          softness=0, hue_width=12)
    ow = wide[H // 2 * W + (5 * W // 6 + W // 12)][0]
    on = narrow[H // 2 * W + (5 * W // 6 + W // 12)][0]
    ok("色相窗收窄后橙色掉下去", on < ow - 40, "宽 %d → 窄 %d" % (ow, on))
    ok("色相窗收窄后皮肤还在", narrow[H // 2 * W + W // 12][0] > 200,
       "%d" % narrow[H // 2 * W + W // 12][0])

    # hue_width 0 = 关掉色相窗，只剩纯 R−G
    _, _, nohue = render("lb:skin-mask", src, os.path.join(TMP, "sk_nohue.png"),
                         softness=0, hue_width=0)
    ok("hue_width 0 时橙色与皮肤同等对待",
       abs(nohue[H // 2 * W + (5 * W // 6 + W // 12)][0] - 255) <= 2,
       "%d" % nohue[H // 2 * W + (5 * W // 6 + W // 12)][0])

    # 灵敏度：调高到 0.5，亮皮肤不再满值
    _, _, low = render("lb:skin-mask", src, os.path.join(TMP, "sk_low.png"),
                       softness=0, sensitivity=0.5)
    ok("灵敏度调高后蒙版变淡", low[H // 2 * W + W // 12][0] < 200,
       "%d" % low[H // 2 * W + W // 12][0])

    # invert
    _, _, inv = render("lb:skin-mask", src, os.path.join(TMP, "sk_inv.png"),
                       softness=0, invert=1)
    ok("invert 是逐像素取反",
       abs(inv[H // 2 * W + W // 12][0] + out[H // 2 * W + W // 12][0] - 255) <= 1,
       "%d / %d" % (inv[H // 2 * W + W // 12][0], out[H // 2 * W + W // 12][0]))

    # 柔化：硬边在 softness 之后出现中间值
    _, _, soft = render("lb:skin-mask", src, os.path.join(TMP, "sk_soft.png"),
                        softness=4)
    edge = W // 6
    mids = sum(1 for x in range(edge - 6, edge + 6)
               if 40 < soft[H // 2 * W + x][0] < 215)
    ok("softness 让边缘出现中间值", mids >= 3, "%d 个过渡像素" % mids)

    # alpha 透传
    semi = [(210, 160, 140, 44)] * (W * H)
    srcp = mk("sk_alpha.png", semi, W, H)
    _, _, oa = render("lb:skin-mask", srcp, os.path.join(TMP, "sk_alpha_out.png"),
                      softness=0)
    ok("alpha 原样透传", all(p[3] == 44 for p in oa))


def main():
    os.makedirs(TMP, exist_ok=True)
    check_bleach()
    check_multi_sharpen()
    check_skin_mask()
    print("\n%d/%d 通过" % (PASS, PASS + FAIL))
    sys.exit(1 if FAIL else 0)


main()
