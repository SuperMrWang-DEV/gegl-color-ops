# -*- coding: utf-8 -*-
"""数值回归：降噪家族四个算子。

    python tools/check_denoise_family.py [-v]

    lb:reduce-noise     sigma 滤波（保边邻域平均）
    lb:chroma-denoise   亮度/色度分开降噪（L 引导 guided filter）
    lb:wavelet-denoise  à trous 小波 + NeighShrink
    lb:nlm-denoise      非局部均值（块匹配加权）

做法：生成小图 → 用 GIMP 自带的 gegl 命令行跑算子 → 读回 PNG 逐像素核对。
判定全部是「结构性」的，不写死某一版的实现细节：恒等、单调、平坦区方差
下降、边缘落差保持、色度与亮度分离、过冲有无。

四个算子的分工（回归要能证明它们确实不同，否则就是四个同义词）：

    reduce-noise     弱，但什么都保
    chroma-denoise   色度最强，亮度可不动
    wavelet-denoise  亮度最强之一，按尺度
    nlm-denoise      整体最强，保重复纹理
"""
import os
import statistics
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from check_displace import write_png, read_all

ROOT = os.path.dirname(HERE)
TMP = os.path.join(ROOT, "build", "denoise-family-check")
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


def lum(p, i):
    return (p[i][0] + p[i][1] + p[i][2]) / 3.0


def chroma(p, i):
    """R−B 作为 Lab a 轴的廉价代理：色度噪点会让它抖。"""
    return p[i][0] - p[i][2]


def region_std(p, w, h, x0, x1, fn=lum):
    vals = [fn(p, y * w + x) for y in range(h) for x in range(x0, x1)]
    return statistics.pstdev(vals)


def edge_step(p, w, x, y):
    return abs(lum(p, y * w + x) - lum(p, y * w + x + 1))


def main():
    os.makedirs(TMP, exist_ok=True)

    W = H = 48
    MID = W // 2

    # ---------- 素材 ----------
    # 左 100 / 右 180 的硬边 + 独立噪点，色度噪点更大
    seed = 12345
    def rnd():
        nonlocal seed
        seed = (1103515245 * seed + 12345) & 0x7FFFFFFF
        return (seed / float(0x7FFFFFFF)) - 0.5

    noisy = []
    for y in range(H):
        for x in range(W):
            base = 100 if x < MID else 180
            n = rnd() * 26.0
            c = rnd() * 34.0
            noisy.append((max(0, min(255, int(base + n + c))),
                          max(0, min(255, int(base + n))),
                          max(0, min(255, int(base + n - c))), 255))
    noisy_p = mk("noisy.png", noisy, W, H)
    src = noisy

    flat_std = region_std(src, W, H, 2, MID - 2)
    flat_std_c = region_std(src, W, H, 2, MID - 2, chroma)
    step0 = edge_step(src, W, MID - 1, H // 2)
    print("原图：亮度 σ=%.2f 色度 σ=%.2f 边缘落差=%.0f" % (flat_std, flat_std_c, step0))

    # 棋盘格：重复纹理，NLM 应该保住它
    chess = []
    for y in range(H):
        for x in range(W):
            v = 60 if ((x // 6 + y // 6) % 2) else 200
            v = max(0, min(255, int(v + rnd() * 16)))
            chess.append((v, v, v, 255))
    chess_p = mk("chess.png", chess, W, H)

    def texture_contrast(p):
        """棋盘格两种格子均值的差：纹理在不在。"""
        # 取相邻两个单格（各 6×6）：取 12×12 会把两种格子都圈进去，均值相等
        a = [lum(p, y * W + x) for y in range(0, 6) for x in range(0, 6)]
        b = [lum(p, y * W + x) for y in range(0, 6) for x in range(6, 12)]
        return abs(sum(a) / len(a) - sum(b) / len(b))

    tex0 = texture_contrast(chess)
    print("棋盘格纹理对比度=%.1f" % tex0)

    results = {}

    # ================= lb:reduce-noise =================
    print("\n· lb:reduce-noise")
    _, _, a = render("lb:reduce-noise", noisy_p, os.path.join(TMP, "r0.png"),
                     strength=0, radius=2)
    ok("强度 0 等于原图", max(abs(lum(a, i) - lum(src, i)) for i in range(W * H)) <= 1)

    _, _, a = render("lb:reduce-noise", noisy_p, os.path.join(TMP, "r1.png"),
                     strength=80, radius=2)
    s = region_std(a, W, H, 2, MID - 2)
    ok("平坦区噪点下降", s < flat_std * 0.85, "%.2f -> %.2f" % (flat_std, s))
    st = edge_step(a, W, MID - 1, H // 2)
    ok("边缘没被糊掉", st > step0 * 0.75, "%.0f -> %.0f" % (step0, st))
    results["reduce-noise"] = (s, region_std(a, W, H, 2, MID - 2, chroma), st)

    # ================= lb:chroma-denoise =================
    print("\n· lb:chroma-denoise")
    # 亮度不动，只降色度
    _, _, a = render("lb:chroma-denoise", noisy_p, os.path.join(TMP, "c0.png"),
                     chroma_strength=90, chroma_radius=8, luma_strength=0)
    sc = region_std(a, W, H, 2, MID - 2, chroma)
    sl = region_std(a, W, H, 2, MID - 2)
    ok("色度噪点被大幅压低", sc < flat_std_c * 0.35, "%.2f -> %.2f" % (flat_std_c, sc))
    ok("亮度基本不动（luma_strength=0）", sl > flat_std * 0.90,
       "%.2f -> %.2f" % (flat_std, sl))
    st = edge_step(a, W, MID - 1, H // 2)
    ok("边缘保持", st > step0 * 0.85, "%.0f -> %.0f" % (step0, st))

    # 打开亮度降噪
    _, _, b = render("lb:chroma-denoise", noisy_p, os.path.join(TMP, "c1.png"),
                     chroma_strength=90, chroma_radius=8, luma_strength=80)
    sl2 = region_std(b, W, H, 2, MID - 2)
    ok("打开亮度降噪后亮度也降", sl2 < sl * 0.95, "%.2f -> %.2f" % (sl, sl2))
    results["chroma-denoise"] = (sl2, region_std(b, W, H, 2, MID - 2, chroma), st)

    # 色度半径必须真的影响结果：半径 1 与半径 16 不该一样
    _, _, c1 = render("lb:chroma-denoise", noisy_p, os.path.join(TMP, "c2.png"),
                      chroma_strength=100, chroma_radius=1, luma_strength=0)
    _, _, c16 = render("lb:chroma-denoise", noisy_p, os.path.join(TMP, "c3.png"),
                       chroma_strength=100, chroma_radius=16, luma_strength=0)
    s1 = region_std(c1, W, H, 2, MID - 2, chroma)
    s16 = region_std(c16, W, H, 2, MID - 2, chroma)
    ok("色度半径越大越平", s16 < s1, "r=1: %.2f  r=16: %.2f" % (s1, s16))

    # ================= lb:wavelet-denoise =================
    print("\n· lb:wavelet-denoise")
    _, _, a = render("lb:wavelet-denoise", noisy_p, os.path.join(TMP, "w0.png"),
                     levels=3, threshold=0)
    ok("阈值 0 近似恒等", max(abs(lum(a, i) - lum(src, i)) for i in range(W * H)) <= 3)

    _, _, a = render("lb:wavelet-denoise", noisy_p, os.path.join(TMP, "w1.png"),
                     levels=3, threshold=40, luma_only="true")
    sw = region_std(a, W, H, 2, MID - 2)
    ok("平坦区噪点大幅下降", sw < flat_std * 0.55, "%.2f -> %.2f" % (flat_std, sw))
    stw = edge_step(a, W, MID - 1, H // 2)
    ok("边缘保住大半", stw > step0 * 0.70, "%.0f -> %.0f" % (step0, stw))

    # 过冲：阈值过大时噪声反而回升（NeighShrink 把结构也削了）
    _, _, a = render("lb:wavelet-denoise", noisy_p, os.path.join(TMP, "w2.png"),
                     levels=3, threshold=100, luma_only="true")
    s100 = region_std(a, W, H, 2, MID - 2)
    ok("阈值 100 时开始过冲（σ 回升）", s100 > sw,
       "th=40: %.2f  th=100: %.2f" % (sw, s100))

    # 层数必须真的起作用
    _, _, a1 = render("lb:wavelet-denoise", noisy_p, os.path.join(TMP, "w3.png"),
                      levels=1, threshold=40, luma_only="true")
    _, _, a5 = render("lb:wavelet-denoise", noisy_p, os.path.join(TMP, "w4.png"),
                      levels=5, threshold=40, luma_only="true")
    s1 = region_std(a1, W, H, 2, MID - 2)
    s5 = region_std(a5, W, H, 2, MID - 2)
    ok("层数越多降得越狠", s5 < s1, "lv=1: %.2f  lv=5: %.2f" % (s1, s5))
    results["wavelet-denoise"] = (sw, region_std(a, W, H, 2, MID - 2, chroma), stw)

    # ================= lb:nlm-denoise =================
    print("\n· lb:nlm-denoise")
    _, _, a = render("lb:nlm-denoise", noisy_p, os.path.join(TMP, "n0.png"),
                     strength=0, search_radius=4)
    ok("强度 0 近似恒等", max(abs(lum(a, i) - lum(src, i)) for i in range(W * H)) <= 3)

    _, _, a = render("lb:nlm-denoise", noisy_p, os.path.join(TMP, "n1.png"),
                     strength=45, search_radius=4, patch_radius=1)
    sn = region_std(a, W, H, 2, MID - 2)
    ok("平坦区噪点降得最狠", sn < flat_std * 0.40, "%.2f -> %.2f" % (flat_std, sn))
    stn = edge_step(a, W, MID - 1, H // 2)
    # NLM 按块相似度加权，硬边两侧的 patch 仍有一小部分重叠，软边比逐点算子多
    ok("边缘保住一半以上", stn > step0 * 0.55, "%.0f -> %.0f" % (step0, stn))
    results["nlm-denoise"] = (sn, region_std(a, W, H, 2, MID - 2, chroma), stn)

    # 强度单调
    _, _, a2 = render("lb:nlm-denoise", noisy_p, os.path.join(TMP, "n2.png"),
                      strength=80, search_radius=4, patch_radius=1)
    s80 = region_std(a2, W, H, 2, MID - 2)
    ok("强度越大越平", s80 < sn, "45: %.2f  80: %.2f" % (sn, s80))

    # 重复纹理：NLM 的看家本领
    _, _, a = render("lb:nlm-denoise", chess_p, os.path.join(TMP, "n3.png"),
                     strength=45, search_radius=4, patch_radius=1)
    tex = texture_contrast(a)
    ok("棋盘格纹理基本保住", tex > tex0 * 0.70, "%.1f -> %.1f" % (tex0, tex))

    # ================= 四个确实不一样 =================
    print("\n· 分工")
    names = ["reduce-noise", "chroma-denoise", "wavelet-denoise", "nlm-denoise"]
    lums = [results[n][0] for n in names]
    ok("四个算子的亮度残留不全相同", len(set(round(v, 2) for v in lums)) >= 3,
       str([round(v, 2) for v in lums]))
    chromas = [results[n][1] for n in names]
    ok("chroma-denoise 的色度残留最低",
       chromas[1] <= min(chromas[0], chromas[2], chromas[3]) * 1.05,
       str([round(v, 2) for v in chromas]))
    ok("nlm 的亮度残留最低", lums[3] == min(lums),
       str([round(v, 2) for v in lums]))

    print("\n%d/%d 通过" % (PASS, PASS + FAIL))
    return 0 if FAIL == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
