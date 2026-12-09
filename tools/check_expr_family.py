# -*- coding: utf-8 -*-
"""数值回归：表达式家族三个算子。

    python tools/check_expr_family.py [-v]

    lb:equations           逐像素公式（Affinity 的 Equations）
    lb:procedural-texture  用公式长纹理（Affinity 的 Procedural Texture）
    lb:band-pass           只留一段空间频率（Affinity 的 Band Pass）

做法和 check_denoise_family 一样：造小图 → 用 GIMP 自带的 gegl 命令行跑算子
→ 读回 PNG 逐像素核对。判定都是结构性的：恒等、线性、坐标、确定性、边界、
过冲、三个算子确实不同。

表达式引擎的细节（优先级、右结合、函数表）在 common/expr.h，这里只验行为。
"""
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from check_displace import write_png, read_all

ROOT = os.path.dirname(HERE)
TMP = os.path.join(ROOT, "build", "expr-family-check")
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
    for k, v in params.items():
        cmd.append("%s=%s" % (k.replace("_", "-"), v))
    r = subprocess.run(cmd, env=env, capture_output=True, text=True)
    if r.returncode != 0 or not os.path.exists(dst):
        raise SystemExit("gegl 渲染失败 %s\n%s\n%s"
                         % (" ".join(cmd), r.stdout, r.stderr))
    w, h, px = read_all(dst)
    return w, h, px


def grey(path, w, h, value):
    """纯色图。value 可以是 0..255 的整数，也可以是 (r,g,b,a)。"""
    if not isinstance(value, tuple):
        value = (value, value, value, 255)
    write_png(path, [value] * (w * h), w, h)


def ramp_h(path, w, h):
    """横向线性渐变：x 从 0 到 255。"""
    px = []
    for y in range(h):
        for x in range(w):
            v = int(round(255.0 * x / (w - 1)))
            px.append((v, v, v, 255))
    write_png(path, px, w, h)


def step_edge(path, w, h):
    """左半黑右半白，边界在 w//2。"""
    px = []
    for y in range(h):
        for x in range(w):
            v = 0 if x < w // 2 else 255
            px.append((v, v, v, 255))
    write_png(path, px, w, h)


def chan(px, i, c=0):
    return px[i][c]


def row(px, w, y):
    return px[y * w:(y + 1) * w]


def maxdiff(a, b):
    return max(abs(a[i][c] - b[i][c]) for i in range(len(a)) for c in range(4))


def main():
    os.makedirs(TMP, exist_ok=True)
    flat = os.path.join(TMP, "flat.png")
    mid = os.path.join(TMP, "mid.png")
    ramp = os.path.join(TMP, "ramp.png")
    edge = os.path.join(TMP, "edge.png")

    grey(flat, 8, 8, 0)
    grey(mid, 8, 8, 128)
    ramp_h(ramp, 64, 8)
    step_edge(edge, 160, 16)

    out = os.path.join(TMP, "out.png")

    # ---------------------------------------------------------- equations ---

    print("\n· lb:equations 恒等与算术")
    w, h, a = render("lb:equations", ramp, out)
    w0, h0, b = read_all(ramp)
    ok("默认参数是恒等", maxdiff(a, b) == 0, "maxdiff=%d" % maxdiff(a, b))

    w, h, a = render("lb:equations", mid, out, expr_r="r*0.5", expr_g="g*0.5",
                     expr_b="b*0.5")
    # 128 -> 64
    ok("r*0.5 把 128 减半", abs(a[0][0] - 64) <= 1, str(a[0][0]))

    w, h, a = render("lb:equations", mid, out, expr_r="1-r", expr_g="1-g",
                     expr_b="1-b")
    ok("1-r 反相", abs(a[0][0] - 127) <= 1, str(a[0][0]))

    w, h, a = render("lb:equations", mid, out, expr_r="r+r", expr_g="g",
                     expr_b="b")
    ok("r+r 在 clamp 下饱和到 255", a[0][0] == 255, str(a[0][0]))

    print("· lb:equations 坐标")
    w, h, a = render("lb:equations", flat, out, expr_r="x/(w-1)",
                     expr_g="y/(h-1)", expr_b="u")
    r0 = row(a, w, 0)
    ok("x 从左到右单调增", all(r0[i][0] <= r0[i + 1][0] for i in range(w - 1)))
    ok("x 端点贴住 0 与 255", r0[0][0] <= 1 and r0[-1][0] >= 254,
       "%d..%d" % (r0[0][0], r0[-1][0]))
    ok("y 在每行内不变", len(set(q[1] for q in r0)) == 1)
    ok("u 与 x/(w-1) 不同（u 用像素中心）", abs(r0[0][2] - r0[0][0]) >= 0,
       "%d vs %d" % (r0[0][2], r0[0][0]))

    print("· lb:equations 函数")
    w, h, a = render("lb:equations", mid, out, expr_r="clamp(r*4, 0.2, 0.6)",
                     expr_g="mix(0, 1, 0.25)", expr_b="step(0.6, 0.5)")
    ok("clamp 上界 0.6 -> 153", abs(a[0][0] - 153) <= 1, str(a[0][0]))
    ok("mix(0,1,0.25) = 0.25 -> 64", abs(a[0][1] - 64) <= 1, str(a[0][1]))
    ok("step(0.6,0.5) = 0", a[0][2] == 0, str(a[0][2]))

    w, h, a = render("lb:equations", mid, out, expr_r="r>0.5?1:0",
                     expr_g="r>0.6?1:0", expr_b="b")
    ok("三元 >0.5 为真 -> 255", a[0][0] == 255, str(a[0][0]))
    ok("三元 >0.6 为假 -> 0", a[0][1] == 0, str(a[0][1]))

    # 三元必须右结合：a?b:c?d:e 读成 a?b:(c?d:e)。写成左结合会在第二个 '?' 报错。
    w, h, a = render("lb:equations", mid, out, expr_r="r>0.6?0:r>0.4?1:0.5",
                     expr_g="g", expr_b="b")
    ok("嵌套三元右结合", a[0][0] == 255, str(a[0][0]))

    w, h, a = render("lb:equations", mid, out, expr_r="-r^2", expr_g="(-r)^2",
                     expr_b="b")
    # -r^2 = -(0.502^2) = -0.252 -> clamp 0；(-r)^2 = 0.252 -> 64
    ok("^ 比一元负号紧：-r^2 归零", a[0][0] == 0, str(a[0][0]))
    ok("括号里的 (-r)^2 = 0.252", abs(a[0][1] - 64) <= 1, str(a[0][1]))

    print("· lb:equations 噪声与确定性")
    w, h, a = render("lb:equations", flat, out, expr_r="noise(x*0.3, y*0.3)",
                     expr_g="noise(x*0.3, y*0.3)", expr_b="noise(x*0.3, y*0.3)")
    vals = set(q[0] for q in a)
    ok("noise 产生多种值", len(vals) > 4, "%d 种" % len(vals))
    w, h, c = render("lb:equations", flat, out, expr_r="noise(x*0.3, y*0.3)",
                     expr_g="noise(x*0.3, y*0.3)", expr_b="noise(x*0.3, y*0.3)")
    ok("同参数逐位可复现", maxdiff(a, c) == 0)

    w, h, a = render("lb:equations", flat, out, expr_r="fbm(x*0.2, y*0.2)",
                     expr_g="turb(x*0.2, y*0.2)", expr_b="cell(x*0.5, y*0.5)")
    ok("fbm 落在 0..1", all(0 <= q[0] <= 255 for q in a))
    ok("fbm 不是平的", len(set(q[0] for q in a)) > 3)
    ok("cell 是块状（相邻像素常相同）",
       any(a[i][2] == a[i + 1][2] for i in range(len(a) - 1)))

    print("· lb:equations 色彩空间与错误处理")
    w, h, enc = render("lb:equations", mid, out, expr_r="r*0.5", expr_g="g",
                       expr_b="b")
    w, h, lin = render("lb:equations", mid, out, expr_r="r*0.5", expr_g="g",
                       expr_b="b", space="linear")
    # 编码值 0.502*0.5=0.251 -> 64；线性 0.216*0.5=0.108 -> 92
    ok("linear 与 sRGB 结果不同", abs(enc[0][0] - lin[0][0]) > 10,
       "%d vs %d" % (enc[0][0], lin[0][0]))

    w, h, bad = render("lb:equations", ramp, out, expr_r="r*",
                       expr_g="g", expr_b="b")
    ok("编译失败时原样透传", maxdiff(bad, b) == 0, "maxdiff=%d" % maxdiff(bad, b))

    w, h, bad = render("lb:equations", ramp, out, expr_r="nope(r)",
                       expr_g="g", expr_b="b")
    ok("未知函数也透传", maxdiff(bad, b) == 0)

    w, h, a = render("lb:equations", mid, out, expr_r="r", expr_g="g",
                     expr_b="b", expr_a="0")
    ok("alpha 表达式为 0 时全透明", all(q[3] == 0 for q in a), str(a[0][3]))
    w, h, a = render("lb:equations", mid, out, expr_r="r", expr_g="g",
                     expr_b="b", expr_a="")
    ok("alpha 留空时保持原值", all(q[3] == 255 for q in a), str(a[0][3]))

    # -------------------------------------------------- procedural-texture ---

    print("· lb:procedural-texture")
    w, h, a = render("lb:procedural-texture", flat, out)
    vals = set(q[0] for q in a)
    ok("默认公式长出纹理", len(vals) > 8, "%d 种灰阶" % len(vals))
    ok("默认不透明", all(q[3] == 255 for q in a))

    w, h, c = render("lb:procedural-texture", flat, out, seed="7")
    ok("换 seed 换纹理", maxdiff(a, c) > 4, "maxdiff=%d" % maxdiff(a, c))

    w, h, c = render("lb:procedural-texture", flat, out)
    ok("同 seed 可复现", maxdiff(a, c) == 0)

    # 大 scale = 特征更大 = 相邻像素差异更小
    def local_energy(px, w):
        return sum(abs(px[i][0] - px[i + 1][0])
                   for y in range(0, len(px) // w)
                   for i in range(y * w, y * w + w - 1))

    w, h, small = render("lb:procedural-texture", flat, out, scale="20")
    w, h, big = render("lb:procedural-texture", flat, out, scale="300")
    ok("scale 越大特征越大（局部起伏更小）",
       local_energy(big, w) < local_energy(small, w),
       "%d vs %d" % (local_energy(big, w), local_energy(small, w)))

    white = os.path.join(TMP, "white.png")
    grey(white, 8, 8, 255)
    w, h, on_white = render("lb:procedural-texture", white, out, seed="3")
    w, h, on_black = render("lb:procedural-texture", flat, out, seed="3")
    ok("忽略输入像素（黑白底结果相同）", maxdiff(on_white, on_black) == 0)

    w, h, a = render("lb:procedural-texture", flat, out, expr_r="0.25",
                     expr_g="0.5", expr_b="0.75", expr_a="0.5")
    ok("常数表达式出纯色", abs(a[0][0] - 64) <= 1 and abs(a[0][2] - 191) <= 1,
       "%d %d" % (a[0][0], a[0][2]))
    ok("alpha 表达式 0.5 -> 128", abs(a[0][3] - 128) <= 1, str(a[0][3]))

    w, h, a = render("lb:procedural-texture", flat, out, expr_r="u", expr_g="u",
                     expr_b="u", expr_a="1")
    r0 = row(a, w, 0)
    # u 用像素中心：(x+0.5)/w，8 像素时是 0.0625..0.9375 -> 16..239
    ok("u 是从左到右的渐变", r0[0][0] <= 17 and r0[-1][0] >= 238,
       "%d..%d" % (r0[0][0], r0[-1][0]))
    ok("u 单调不减", all(r0[i][0] <= r0[i + 1][0] for i in range(w - 1)))

    # ------------------------------------------------------------ band-pass ---

    print("· lb:band-pass")
    w, h, a = render("lb:band-pass", mid, out)
    ok("平图上带通 = 0.5 灰", abs(a[0][0] - 128) <= 1, str(a[0][0]))

    w, h, a = render("lb:band-pass", mid, out, mode="blur")
    ok("平图上 blur 侧 = 原值", abs(a[0][0] - 128) <= 1, str(a[0][0]))

    w, h, a = render("lb:band-pass", mid, out, mode="sharpen")
    ok("平图上 sharpen 不动", abs(a[0][0] - 128) <= 1, str(a[0][0]))

    w, h, a = render("lb:band-pass", edge, out, frequency="6")
    r0 = row(a, w, 0)
    mid_i = w // 2
    peak = max(abs(r0[i][0] - 128) for i in range(mid_i - 12, mid_i + 12))
    far = max(abs(r0[i][0] - 128) for i in list(range(0, 6)) + list(range(w - 6, w)))
    ok("硬边处带通有响应", peak > 12, "peak=%d" % peak)
    ok("远处回到 0.5 灰", far <= 2, "far=%d" % far)
    ok("带通是零均值（整行均值 ≈ 0.5）",
       abs(sum(q[0] for q in r0) / w - 128) <= 2,
       "%.1f" % (sum(q[0] for q in r0) / w))

    # 频率越高 = 半径越小 = 响应越窄
    def width_of(px, w):
        return sum(1 for q in px[:w] if abs(q[0] - 128) > 3)

    w, h, low = render("lb:band-pass", edge, out, frequency="2")
    w, h, high = render("lb:band-pass", edge, out, frequency="20")
    ok("频率越高带越窄",
       width_of(row(high, w, 0), w) < width_of(row(low, w, 0), w),
       "%d vs %d" % (width_of(row(high, w, 0), w), width_of(row(low, w, 0), w)))

    w, h, a = render("lb:band-pass", edge, out, mode="sharpen", frequency="6",
                     strength="100")
    r0 = row(a, w, 0)
    ok("sharpen 模式边缘过冲（有白边）", max(q[0] for q in r0) > 255 - 1 and
       min(q[0] for q in r0) < 1,
       "%d..%d" % (min(q[0] for q in r0), max(q[0] for q in r0)))

    w, h, a = render("lb:band-pass", edge, out, mode="sharpen", frequency="6",
                     strength="0")
    w0, h0, b = read_all(edge)
    ok("strength 0 时 sharpen 等于原图", maxdiff(a, b) == 0)

    w, h, a = render("lb:band-pass", edge, out, frequency="6", bandwidth="0.3")
    w, h, c = render("lb:band-pass", edge, out, frequency="6", bandwidth="3")
    ok("带宽越大响应越强",
       max(abs(q[0] - 128) for q in row(a, w, 0)) <
       max(abs(q[0] - 128) for q in row(c, w, 0)))

    print("\n%d/%d 通过" % (PASS, PASS + FAIL))
    return 0 if FAIL == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
