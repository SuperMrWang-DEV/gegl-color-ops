# -*- coding: utf-8 -*-
"""lb:dither 回归。

跑法（必须用 GIMP 的解释器，脚本里要用到 Gimp / Gio）：

    "D:/fastsoftware/GIMP 3/bin/gimp-console-3.2.exe" -i -d -f \
      --batch-interpreter=python-fu-eval \
      -b "exec(open(r'.../tools/check_dither.py').read())" --quit

断言的重点不是「跑完了」，而是「抖完之后局部亮度还等于原图」：
误差扩散的意义就是把量化误差摊到邻居身上，摊对了缩略图才像原图。
所以每种算法都查「16×16 块均值 vs 输入」的平均偏差，以及渐变上
「列均值有没有在 tile 边界上跳一下」——后者能抓住「按块并行、误差
不过块边界」这种最典型的实现错误。
"""

import os
import time
from collections import Counter

from gi.repository import Gimp, Gio, Gegl

ROOT = r"C:/Users/Administrator/WorkBuddy/2026-11-10-21-12-59/SuperMrWang"
TMP = os.path.join(ROOT, "build")

PASS = 0
FAIL = []


def ok(cond, msg):
    global PASS
    if cond:
        PASS += 1
    else:
        FAIL.append(msg)


# ------------------------------------------------------------------ 素材 ---

def write_ppm(path, w, h, fn):
    rows = bytearray()
    for y in range(h):
        for x in range(w):
            rows += bytes(fn(x, y))
    with open(path, "wb") as fp:
        fp.write(b"P6\n%d %d\n255\n" % (w, h))
        fp.write(bytes(rows))


def read_ppm(path):
    d = open(path, "rb").read()
    pos = 0
    toks = []
    while len(toks) < 4:
        while d[pos:pos + 1].isspace():
            pos += 1
        if d[pos:pos + 1] == b"#":
            while d[pos:pos + 1] not in (b"\n", b""):
                pos += 1
            continue
        s = pos
        while not d[pos:pos + 1].isspace():
            pos += 1
        toks.append(d[s:pos])
    pos += 1
    w, h = int(toks[1]), int(toks[2])
    return w, h, d[pos:pos + w * h * 3]


SIZE = 256


def build_assets():
    flat = os.path.join(TMP, "_d_flat.ppm")
    grey = os.path.join(TMP, "_d_grey.ppm")
    grad = os.path.join(TMP, "_d_grad.ppm")
    colour = os.path.join(TMP, "_d_colour.ppm")

    write_ppm(flat, SIZE, SIZE, lambda x, y: (128, 128, 128))
    write_ppm(grey, SIZE, SIZE, lambda x, y: (200, 200, 200))
    write_ppm(grad, SIZE, SIZE,
              lambda x, y: (x * 255 // (SIZE - 1),
                            x * 255 // (SIZE - 1),
                            x * 255 // (SIZE - 1)))
    write_ppm(colour, SIZE, SIZE,
              lambda x, y: (200, 60, 40) if x < SIZE // 2
              else (60, 160, 200))
    return flat, grey, grad, colour


# ------------------------------------------------------------ 跑一次算子 ---

def run(src, out, **props):
    img = Gimp.file_load(Gimp.RunMode.NONINTERACTIVE,
                         Gio.File.new_for_path(src))
    lay = img.get_layers()[0]
    f = Gimp.DrawableFilter.new(lay, "lb:dither", "dither")
    cfg = f.get_config()
    for k, v in props.items():
        cfg.set_property(k.replace("_", "-"), v)
    lay.append_filter(f)
    t0 = time.time()
    f.update()
    dt = time.time() - t0
    Gimp.file_save(Gimp.RunMode.NONINTERACTIVE, img,
                   Gio.File.new_for_path(out), None)
    Gimp.Image.delete(img)
    return dt


def values(path):
    w, h, d = read_ppm(path)
    return w, h, d


def white_ratio(path):
    w, h, d = values(path)
    v = d[0::3]
    return sum(1 for x in v if x > 127) / float(w * h)


def block_error(path, step=16):
    """16×16 块均值 vs 输入渐变的理论亮度（x/(w-1)）"""
    w, h, d = values(path)
    v = d[0::3]
    total = 0.0
    n = 0
    for by in range(0, h, step):
        for bx in range(0, w, step):
            s = 0
            cnt = 0
            for y in range(by, min(by + step, h)):
                base = y * w
                for x in range(bx, min(bx + step, w)):
                    s += v[base + x]
                    cnt += 1
            cx = bx + min(step, w - bx) / 2.0
            total += abs(s / float(cnt) - cx * 255.0 / (w - 1))
            n += 1
    return total / n


def column_jump(path):
    w, h, d = values(path)
    v = d[0::3]
    col = [sum(v[y * w + x] for y in range(h)) / float(h) for x in range(w)]
    smooth = []
    for x in range(w):
        lo, hi = max(0, x - 3), min(w, x + 4)
        smooth.append(sum(col[lo:hi]) / float(hi - lo))
    return max(abs(smooth[x] - smooth[x - 1]) for x in range(1, w))


def diff_ratio(a, b):
    _, _, da = values(a)
    _, _, db = values(b)
    n = min(len(da), len(db))
    diff = sum(1 for i in range(n) if da[i] != db[i])
    return diff / float(n)


# ------------------------------------------------------------------ 主流程 ---

def main():
    flat, grey, grad, colour = build_assets()
    o = lambda name: os.path.join(TMP, "_d_out_%s.ppm" % name)

    try:
        img = Gimp.file_load(Gimp.RunMode.NONINTERACTIVE,
                             Gio.File.new_for_path(flat))
        lay = img.get_layers()[0]
        probe = Gimp.DrawableFilter.new(lay, "lb:dither", "probe")
        ok(probe is not None, "GEGL 里能创建 lb:dither 的 DrawableFilter")
        Gimp.Image.delete(img)
    except Exception as e:
        ok(False, "GEGL 里能创建 lb:dither 的 DrawableFilter（%s）" % e)

    # ---- 1. 只有两级、亮度守恒 ----
    run(flat, o("fs"), algorithm="floyd-steinberg")
    w, h, d = values(o("fs"))
    hist = Counter(d[0::3])
    ok(set(hist) == set([0, 255]), "levels=2 只输出 0/255，实际 %s" % sorted(hist)[:5])
    wr = hist[255] / float(w * h)
    ok(abs(wr - 0.5) < 0.04, "50%% 灰 → 白点 %.3f（应 0.50±0.04）" % wr)

    run(grey, o("fs_grey"), algorithm="floyd-steinberg")
    wr = white_ratio(o("fs_grey"))
    ok(abs(wr - 200 / 255.0) < 0.04,
       "78%% 灰 → 白点 %.3f（应 %.3f）" % (wr, 200 / 255.0))

    # ---- 2. 渐变：块均值回到原图，且没有 tile 接缝 ----
    run(grad, o("fs_grad"), algorithm="floyd-steinberg")
    err = block_error(o("fs_grad"))
    ok(err < 4.0, "FS 渐变 16×16 块平均偏差 %.2f/255（< 4）" % err)
    jump = column_jump(o("fs_grad"))
    ok(jump < 8.0, "FS 渐变最大列间跳变 %.1f/255（< 8，无 tile 接缝）" % jump)

    # ---- 3. 六种扩散核各自成立 ----
    kernels = ["atkinson", "sierra-lite", "burkes", "stucki", "jarvis"]
    outs = {}
    for k in kernels:
        out = o(k)
        run(grad, out, algorithm=k)
        e = block_error(out)
        # Atkinson 丢掉 1/4 误差，整体会偏亮，容差放宽
        limit = 16.0 if k == "atkinson" else 5.0
        ok(e < limit, "%s 块偏差 %.2f/255（< %.0f）" % (k, e, limit))
        j = column_jump(out)
        ok(j < 10.0, "%s 最大列跳变 %.1f（< 10）" % (k, j))
        outs[k] = out

    base = o("fs_grad")
    for k in kernels:
        r = diff_ratio(base, outs[k])
        ok(r > 0.05, "%s 与 FS 结果不同（差异 %.1f%%）" % (k, r * 100))

    # ---- 4. 有序 / 噪声 / 阈值 ----
    run(flat, o("b4"), algorithm="bayer-4")
    run(flat, o("b8"), algorithm="bayer-8")
    run(flat, o("rnd"), algorithm="random", seed=7)
    run(flat, o("rnd2"), algorithm="random", seed=7)
    run(flat, o("rnd3"), algorithm="random", seed=8)
    run(flat, o("thr"), algorithm="threshold")

    for name in ("b4", "b8", "rnd"):
        wr = white_ratio(o(name))
        ok(abs(wr - 0.5) < 0.08, "%s 50%% 灰白点 %.3f（0.5±0.08）" % (name, wr))

    ok(diff_ratio(o("rnd"), o("rnd2")) == 0.0, "random 同种子逐字节相同")
    ok(diff_ratio(o("rnd"), o("rnd3")) > 0.2, "random 换种子图案改变")

    # Bayer 4×4 必须是 4 像素周期
    w, h, d = values(o("b4"))
    v = d[0::3]
    period = all(v[y * w + x] == v[y * w + (x % 4)]
                 for y in range(4) for x in range(4, 32))
    ok(period, "Bayer 4×4 横向 4 像素周期")

    # 阈值：128 → 0（>0.5 才算白），200 → 255
    w, h, d = values(o("thr"))
    ok(set(d[0::3]) == set([255]), "threshold 在 128（>0.5）上全白")
    run(grey, o("thr_grey"), algorithm="threshold")
    w, h, d = values(o("thr_grey"))
    ok(set(d[0::3]) == set([255]), "threshold 在 78%% 灰上全白")

    # ---- 5. levels ----
    run(grad, o("lv4"), algorithm="floyd-steinberg", levels=4)
    w, h, d = values(o("lv4"))
    hist = set(d[0::3])
    ok(hist <= set([0, 85, 170, 255]) and len(hist) >= 3,
       "levels=4 落在 0/85/170/255，实际 %s" % sorted(hist))

    # ---- 6. 三种输出模式 ----
    run(flat, o("duo"), algorithm="floyd-steinberg", mode="duotone",
        ink=Gegl.Color.new("#d94f2b"))
    w, h, d = values(o("duo"))
    px = set(tuple(d[i:i + 3]) for i in range(0, min(len(d), 3 * 20000), 3))
    ok(all((p[0] + p[1] + p[2] < 30) or (p[0] > 180 and p[1] < 140 and p[2] < 110)
           for p in px),
       "双色只有黑与墨色，实际样本 %s" % list(px)[:4])

    run(colour, o("rgb"), algorithm="floyd-steinberg", mode="rgb")
    w, h, d = values(o("rgb"))
    left = d[0:3 * (w // 2)]
    px = set(tuple(left[i:i + 3]) for i in range(0, len(left), 3))
    ok(px <= set([(255, 0, 0), (255, 255, 0), (255, 0, 255), (255, 255, 255)]),
       "彩色模式每通道独立量化，左侧只剩红系 %s" % list(px)[:4])

    # ---- 7. 开关 ----
    run(grad, o("serp_off"), algorithm="floyd-steinberg", serpentine=False)
    ok(diff_ratio(o("fs_grad"), o("serp_off")) > 0.05,
       "关掉蛇形扫描结果不同（差异 %.1f%%）"
       % (diff_ratio(o("fs_grad"), o("serp_off")) * 100))
    e = block_error(o("serp_off"))
    ok(e < 6.0, "单向右扫块偏差 %.2f/255（< 6）" % e)

    run(flat, o("s0"), algorithm="floyd-steinberg", strength=0.0)
    run(flat, o("s150"), algorithm="floyd-steinberg", strength=150.0)
    w, h, d = values(o("s0"))
    ok(set(d[0::3]) == set([255]), "强度 0 = 纯阈值（128 全白）")
    w, h, d = values(o("s150"))
    ok(set(d[0::3]) == set([0, 255]), "强度 150 仍然只有两级")

    # ---- 8. 线性光开关 ----
    run(flat, o("lin"), algorithm="floyd-steinberg", linear=True)
    wr = white_ratio(o("lin"))
    ok(abs(wr - 0.216) < 0.03,
       "线性光下 50%% 灰只剩 %.3f 白点（应 ≈0.216）" % wr)

    # ---- 9. 可重复 + 参数回改 ----
    run(flat, o("rep1"), algorithm="floyd-steinberg")
    run(flat, o("rep2"), algorithm="floyd-steinberg")
    ok(diff_ratio(o("rep1"), o("rep2")) == 0.0, "同参数两次逐字节相同")

    # ---- 10. 速度 ----
    big = os.path.join(TMP, "_d_big.ppm")
    write_ppm(big, 1024, 1024,
              lambda x, y: (x * 255 // 1023, x * 255 // 1023, x * 255 // 1023))
    dt = run(big, o("big"), algorithm="floyd-steinberg")
    ok(dt < 3.0, "1024×1024 FS 用时 %.2fs（< 3s）" % dt)

    # ---- 汇总 ----
    print("")
    print("=" * 62)
    for m in FAIL:
        print("FAIL", m)
    print("通过 %d 项，失败 %d 项" % (PASS, len(FAIL)))
    print("=" * 62)


main()
