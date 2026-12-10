# -*- coding: utf-8 -*-
"""验收 lb:hue-saturation 的 PS 行为（六色带版）。

三条：
  ① master 单组必须与 lb:hue-saturation-basic 逐像素一致 —— 两者现在共用
     common/hue-sat.h，一致说明公式没有分叉；
  ② 两者都必须与 tools/ref_hue_sat_basic.py 的浮点参考对得上（≤1 码）；
  ③ 六色带：只给 red_hue 时，红区动、绿/蓝区不动。

跑法：python tools/check_hue_sat_ps.py [颜色数]
"""
import os
import random
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from ref_hue_sat_basic import ref_float          # noqa: E402
import check_hue_saturation_basic as B           # noqa: E402  write_png / read_png

GEGL = os.environ.get("GEGL", r"D:/fastsoftware/GIMP 3/bin/gegl.exe")
SYS_OPS = r"D:/fastsoftware/GIMP 3/lib/gegl-0.4"
BUILD = os.path.join(os.path.dirname(HERE), "build")
TMP = os.path.join(BUILD, "hs-ps")

# 与 basic 回归同一组参数（单位：度 / % / %）
COMBOS = [
    (0, 0, 60), (0, 0, -60), (0, 0, 100), (0, 0, -100),
    (0, 40, 0), (0, 100, 0), (0, -40, 0), (0, -100, 0),
    (0, 90, 20), (0, -90, -20), (0, 50, 50), (0, -50, -50),
    (28, 0, 0), (-28, 0, 0), (120, 0, 0), (180, 0, 0),
    (28, 50, 0), (28, -50, 0), (90, 30, 40), (-90, -30, -40),
    (0, 50, -50), (0, -50, 50), (45, 25, 25), (15, -75, 35),
]

PASS = 0
FAIL = []


def report(name, ok, detail=""):
    global PASS
    if ok:
        PASS += 1
    else:
        FAIL.append((name, detail))
        print("  FAIL %s  %s" % (name, detail))


def render(op, src, dst, args):
    env = dict(os.environ)
    env["GEGL_PATH"] = ";".join([BUILD, SYS_OPS])
    cmd = [GEGL, src, "-o", dst, "--", op] + list(args)
    r = subprocess.run(cmd, env=env, capture_output=True, text=True)
    if r.returncode != 0 or not os.path.exists(dst):
        raise SystemExit("gegl 渲染失败 %s\n%s\n%s" % (cmd, r.stdout, r.stderr))


def read_rgb(path, n):
    w, h, depth, ctype, rows = B.read_png(path)
    nch = {2: 3, 6: 4}[ctype] * (depth // 8)
    out = []
    for y in range(h):
        row = rows[y]
        for x in range(w):
            if len(out) >= n:
                return w, h, out
            if depth == 16:
                out.append(tuple((row[x * nch + k * 2] * 256
                                  + row[x * nch + k * 2 + 1]) / 257.0
                                 for k in range(3)))
            else:
                out.append(tuple(float(row[x * nch + k]) for k in range(3)))
    return w, h, out


def main():
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 2048
    os.makedirs(TMP, exist_ok=True)
    random.seed(20261210)
    colors = [(random.randrange(256), random.randrange(256), random.randrange(256))
              for _ in range(n)]
    colors[:8] = [(0, 0, 0), (255, 255, 255), (128, 128, 128), (255, 0, 0),
                  (0, 255, 0), (0, 0, 255), (255, 255, 0), (0, 255, 255)]
    w = 64
    h = (n + w - 1) // w
    flat = b"".join(bytes(c) for c in colors)
    flat += bytes(w * h * 3 - len(flat))
    src = os.path.join(TMP, "src.png")
    B.write_png(src, flat, w, h)

    print("[1] master 单组：六色带版 vs basic 版 vs 浮点参考")
    worst_two, worst_ref = 0.0, 0.0
    for (hue, sat, light) in COMBOS:
        dst_a = os.path.join(TMP, "a.png")
        dst_b = os.path.join(TMP, "b.png")
        # 六色带版：sat / light 是 −1…1
        render("lb:hue-saturation", src, dst_a,
               ["hue=%d" % hue, "saturation=%.4f" % (sat / 100.0),
                "lightness=%.4f" % (light / 100.0)])
        # basic 版：sat / light 是 −100…100
        render("lb:hue-saturation-basic", src, dst_b,
               ["hue=%d" % hue, "saturation=%d" % sat, "lightness=%d" % light])
        _, _, got_a = read_rgb(dst_a, n)
        _, _, got_b = read_rgb(dst_b, n)
        d_two = max(max(abs(x - y) for x, y in zip(a, b))
                    for a, b in zip(got_a, got_b))
        d_ref = max(max(abs(g - e) for g, e in zip(a, ref_float(*c, hue=hue,
                                                               sat=sat,
                                                               light=light)))
                    for a, c in zip(got_a, colors))
        worst_two = max(worst_two, d_two)
        worst_ref = max(worst_ref, d_ref)
        print("  h=%4d s=%4d l=%4d  两版差=%.2f  对参考=%.2f"
              % (hue, sat, light, d_two, d_ref))

    report("六色带版与 basic 版逐像素一致（≤1 码）", worst_two <= 1.0001,
           "%.2f 码" % worst_two)
    report("六色带版与浮点参考一致（≤1 码）", worst_ref <= 1.0001,
           "%.2f 码" % worst_ref)

    print("\n[2] 六色带隔离：只给 red_hue=60，红区动、绿/蓝区不动")
    probe = [(255, 0, 0), (0, 255, 0), (0, 0, 255), (255, 255, 0), (0, 255, 255)]
    flat2 = b"".join(bytes(c) for c in probe) + bytes(64 * 1 * 3 - len(probe) * 3)
    src2 = os.path.join(TMP, "probe.png")
    B.write_png(src2, flat2, 64, 1)
    dst3 = os.path.join(TMP, "c.png")
    # 命令行按 GObject 属性名（连字符）匹配；插件里用 set_property 时才写下划线
    render("lb:hue-saturation", src2, dst3, ["red-hue=60"])
    _, _, got = read_rgb(dst3, len(probe))
    for c, g in zip(probe, got):
        moved = max(abs(x - y) for x, y in zip(c, g))
        print("  %-16s -> %-16s  最大变化 %.0f" % (str(c), str(tuple(int(v) for v in g)), moved))
    report("红区被 red_hue 改到", max(abs(x - y) for x, y in zip(probe[0], got[0])) > 10,
           "红几乎没动")
    report("绿区不受 red_hue 影响",
           max(abs(x - y) for x, y in zip(probe[1], got[1])) <= 2,
           "绿动了")
    report("蓝区不受 red_hue 影响",
           max(abs(x - y) for x, y in zip(probe[2], got[2])) <= 2,
           "蓝动了")

    print("\n%s  OK  %d assertions" % ("PASS" if not FAIL else "FAIL", PASS))
    if FAIL:
        for name, detail in FAIL:
            print("  - %s  %s" % (name, detail))
        raise SystemExit(1)


if __name__ == "__main__":
    main()
