# -*- coding: utf-8 -*-
"""===========================================================================
 SuperMrWang · 一键换天的数学层 / sky replacement maths
 ---------------------------------------------------------------------------
 purpose   纯 Python，不 import gi。换天里有四件事需要算，但都不该长在
           插件文件里（那样回归就得起 GIMP）：

             1. **种子挑选**：顶边采若干点，按「天空度」筛掉落在树/楼上的点；
             2. **自适应容差**：样本越一致阈值越小，有云时自动放宽；
             3. **边缘去污**：过渡带像素沿 alpha 梯度向内取实心前景色，
                把旧天空的残色洗掉（光晕就是这么来的）；
             4. **衰减蒙版与匹配参数**：重打光要「近天际线强、远处弱」，
                亮度/对比度匹配要算 levels 的四个端点。

 caveat     这里刻意不用 numpy：GIMP 自带的 Python 没有（本项目的 numpy 是
            手工装进 GIMP 的，别的机器不一定有）。所有循环都写成
            `bytes in → bytearray out`，配合行级 `max()/min()` 跳过纯行，
            1600×1067 的去污实测 0.35 s，够用。

 license    GPL-3.0-or-later，见工程根目录 LICENSE
 ==========================================================================="""

import math

# 边缘去污只处理「照片侧」的过渡带。alpha 超过这个值说明该像素以旧天空
# 为主，最终会被新天空盖住，洗它没意义还白花时间。
DECON_MAX_ALPHA = 140
# 去污时沿梯度向内最多找这么多像素。细枝 1~2 px、毛发 3 px，再远就穿到
# 另一侧天空上去了，取到的「实心前景色」反而是错的。
DECON_RADIUS = 3


def clamp(v, lo, hi):
    return lo if v < lo else (hi if v > hi else v)


# ---- 天空度 / sky likeness ------------------------------------------------

def sky_score(rgb):
    """(r,g,b) 0..255 → 0..1「像天空的程度」。

    两条判据取较大者，因为天空有两种长相：
      · 蓝天：蓝色通道压过红绿 → 用 blue = b - max(r,g) 判；
      · 阴天/雾天：灰白、低饱和但很亮 → 用「低饱和 + 高亮度」判。
    楼体的深灰 sat 也低但亮度不够，所以灰判据必须同时要求亮。
    """
    r, g, b = rgb[0] / 255.0, rgb[1] / 255.0, rgb[2] / 255.0
    mx = max(r, g, b)
    mn = min(r, g, b)
    sat = (mx - mn) / mx if mx > 0.0 else 0.0
    blue = b - max(r, g)
    bright = 0.2126 * r + 0.7152 * g + 0.0722 * b

    # 逻辑斯蒂：blue=0 时 0.5，blue=0.13（典型蓝天）时约 0.87
    s_blue = 1.0 / (1.0 + math.exp(-14.0 * blue))
    s_gray = (max(0.0, 1.0 - sat / 0.35)
              * clamp((bright - 0.35) / 0.45, 0.0, 1.0))
    return max(s_blue, 0.85 * s_gray)


def _colour_distance(a, b):
    """归一化欧氏距离：0 = 同色，1 = 黑对白（除以 √3·255 才和 GIMP 的
    sample-threshold 同一量纲）。"""
    dr = (a[0] - b[0]) / 255.0
    dg = (a[1] - b[1]) / 255.0
    db = (a[2] - b[2]) / 255.0
    return math.sqrt(dr * dr + dg * dg + db * db) / math.sqrt(3.0)


def seed_points(w, h, count=9):
    """顶边等分取种子。左右各内收 1 px，避免落在画布边框的抗锯齿上。"""
    count = max(2, int(count))
    xs = []
    for i in range(count):
        x = int(round(i * (w - 3) / float(count - 1))) + 1
        x = int(clamp(x, 1, w - 2))
        if not xs or x != xs[-1]:
            xs.append(x)
    return [(x, 1) for x in xs]


def pick_seeds(colours, keep=0.6):
    """按天空度筛种子，返回下标列表。

    **全都不像天空时一个也不丢**：纯色/怪异测试图（甚至整张绿地）必须
    沿用旧的「全种子泛洪」行为，由顶行覆盖率检查去判断成败。只有「明显
    一部分像天空」时筛掉其余，才不会因为顶边有一棵树就把整片天空丢掉。
    """
    if not colours:
        return []
    scores = [sky_score(c) for c in colours]
    good = [i for i, s in enumerate(scores) if s >= 0.4]
    if len(good) < max(2, int(round(keep * len(colours)))):
        return list(range(len(colours)))
    return good


def median_colour(colours):
    """逐通道中位数（不排序整条元组，三个通道各自排序，样本最多几十个）。"""
    n = len(colours)
    if n == 0:
        return (0.0, 0.0, 0.0)
    return tuple(sorted(c[i] for c in colours)[n // 2] for i in range(3))


def auto_threshold(colours):
    """顶边样本 → GIMP sample-threshold（0..1）。

    用 90 分位而不是均值：一朵边缘极端的云会把均值拉爆，90 分位只关心
    「绝大多数天空长什么样」。下限 0.06 保证纯色天空也能把整片选完，
    上限 0.32 挡住「渐变大到把地面也吞了」。
    """
    if len(colours) < 2:
        return 0.08
    ref = median_colour(colours)
    dists = sorted(_colour_distance(c, ref) for c in colours)
    p90 = dists[min(len(dists) - 1, int(0.9 * (len(dists) - 1)))]
    return clamp(0.06 + 1.6 * p90, 0.06, 0.32)


# ---- 边缘去污 / edge decontamination --------------------------------------

def _a(alpha, w, h, x, y):
    if x < 0:
        x = 0
    elif x >= w:
        x = w - 1
    if y < 0:
        y = 0
    elif y >= h:
        y = h - 1
    return alpha[y * w + x]


def decontaminate_edge(rgba, alpha, w, h, strength=0.7,
                       max_alpha=DECON_MAX_ALPHA, radius=DECON_RADIUS,
                       dilate=1):
    """洗掉过渡带里的旧天空残色，返回新的 RGBA（bytearray）。

    为什么不是按 C_fg = (C_obs − (1−α)·C_bg)/α 反解：那个式子对 α 很小时
    会把噪声放大十几倍，还会把本来干净的前景拧暗（「选择并遮住」里踩过）。
    这里沿用 refine_math 的思路——沿 alpha 减小的方向（也就是往前景里）
    走几个像素，取最实心的那个颜色当 C_fg，再按 α 的大小掺回去：
    α 越接近「一半天空一半前景」，说明污染越重，改得越多。

    行级先用 max/min 跳过纯天空行和纯前景行，这是纯 Python 还能跑得动的
    关键：一张图里真正跨边界的只有几百行。

    `dilate` 是蒙版**外侧**那一圈：选区收缩 1 px 之后，山脊/树梢的抗锯齿
    像素虽然 alpha=0，颜色里却还掺着半个旧天空，不洗就是沿轮廓一条亮蓝
    虚线。这些点按满强度处理（它们本来就只有一半是前景色）。
    """
    if strength <= 0.0 or w <= 0 or h <= 0:
        return bytearray(rgba)
    out = bytearray(rgba)
    lo = 1
    hi = int(clamp(max_alpha, 1, 254))
    inv = 1.0 / float(hi)

    outside = None
    if dilate > 0:
        outside = bytearray(w * h)
        for y in range(h):
            base = y * w
            row = alpha[base:base + w]
            if min(row) > 0 or max(row) < hi:
                continue                     # 不带边界的行，外侧没东西可洗
            for x in range(w):
                if row[x]:
                    continue
                hit = False
                for dy in range(-dilate, dilate + 1):
                    ny = y + dy
                    if ny < 0 or ny >= h:
                        continue
                    nb = ny * w
                    for dx in range(-dilate, dilate + 1):
                        nx = x + dx
                        if 0 <= nx < w and alpha[nb + nx] >= hi:
                            hit = True
                            break
                    if hit:
                        break
                if hit:
                    outside[base + x] = 1

    for y in range(h):
        base = y * w
        row = alpha[base:base + w]
        if max(row) < lo or min(row) > hi:       # 整行都不在过渡带 → 整行跳过
            continue
        for x in range(w):
            a = row[x]
            if a == 0:
                if outside is None or not outside[base + x]:
                    continue
                wgt = 1.0                        # 蒙版外那一圈：满强度
            elif lo <= a <= hi:
                wgt = a * inv
            else:
                continue
            # 向内 = alpha 梯度的反方向
            gx = _a(alpha, w, h, x + 1, y) - _a(alpha, w, h, x - 1, y)
            gy = _a(alpha, w, h, x, y + 1) - _a(alpha, w, h, x, y - 1)
            d = math.hypot(gx, gy)
            if d < 1.0:
                continue                          # 平坦带（比如整片半透明）没有方向
            ux, uy = -gx / d, -gy / d
            best = -1
            best_a = 256
            for k in range(1, radius + 1):
                nx = int(round(x + ux * k))
                ny = int(round(y + uy * k))
                if nx < 0 or ny < 0 or nx >= w or ny >= h:
                    break
                av = alpha[ny * w + nx]
                if av < best_a:
                    best_a = av
                    best = ny * w + nx
            if best < 0 or best_a > 8:            # 走到头都没碰到实心前景 → 放弃
                continue
            # 蒙版外那一圈按满强度替换，不乘 strength：这些像素本来就只有
            # 一半是前景色，留 20% 的旧天空在树尖上就是一个能看见的小亮块
            # （4 px 宽的树梢实测明显）。它们不属于「前景」，是边界残影。
            t = 1.0 if wgt >= 1.0 else strength * wgt
            if t <= 0.004:
                continue
            i = (base + x) * 4
            j = best * 4
            out[i] = int(rgba[i] + t * (rgba[j] - rgba[i]) + 0.5)
            out[i + 1] = int(rgba[i + 1] + t * (rgba[j + 1] - rgba[i + 1]) + 0.5)
            out[i + 2] = int(rgba[i + 2] + t * (rgba[j + 2] - rgba[i + 2]) + 0.5)
    return out


# ---- 亮度 / 对比度匹配 / tone matching ------------------------------------

def _lut(fn):
    """0..255 逐点求值 → bytes 表。fn 接收 0..1，返回 0..1。"""
    table = bytearray(256)
    for v in range(256):
        table[v] = int(clamp(fn(v / 255.0), 0.0, 1.0) * 255.0 + 0.5)
    return bytes(table)


def gamma_lut(mu_old, mu_new, lo=0.02, hi=0.98):
    """均值匹配用的幂次曲线 LUT；不需要/不安全时返回 None。

    mu 都是 0..1 的显示值。**为什么不用 `gimp-drawable-levels`**：那个过程
    的 low/high input/output 是线性光刻度，而 `gimp-drawable-histogram` 报
    的是图层自身编码——u8 非线性的图层就是 sRGB。把 sRGB 的均值当线性端点
    传进去，整片天空会落到 low_output 上，实测就是一块 175 的平灰：天空换
    了跟没换一样。这里自己在同一域里算曲线，域不会再错。

    out = in^e，e = ln(mu_old)/ln(mu_new)：原天空更亮则 e<1（提亮新天空）。
    """
    if not (lo < mu_new < hi and lo < mu_old < hi):
        return None
    if abs(mu_old - mu_new) < 0.004:
        return None
    e = math.log(mu_old) / math.log(mu_new)
    e = clamp(e, 0.3, 3.3)
    if abs(e - 1.0) < 0.02:
        return None
    return _lut(lambda x: x ** e)


def contrast_lut(mu, sd_from, sd_to, contrast=0.5, max_ratio=2.2):
    """围绕均值缩放对比度的 LUT；不需要/不安全时返回 None。

    只把标准差往目标拉 `contrast` 那一份，不一次拉满——拉满会把新天空
    本来的层次压掉，看着像加了塑料膜。
    """
    contrast = clamp(float(contrast), 0.0, 1.0)
    if contrast <= 0.0 or sd_from < 0.004 or sd_to < 0.004:
        return None
    target = sd_from + contrast * (sd_to - sd_from)
    if abs(target - sd_from) / sd_from < 0.02:
        return None
    s = clamp(target / sd_from, 1.0 / max_ratio, max_ratio)
    if abs(s - 1.0) < 0.02:
        return None
    return _lut(lambda x: mu + (x - mu) * s)


def relight_plan(sky_rgb, old_rgb, mode=0):
    """新天空平均色 + 原天空平均色 → (fill_rgb, 图层模式, 自动强度)。

    mode: 0 自动，1 强制压暗（Multiply），2 强制提亮（Screen）。

    压暗用「把 1 减去偏差的 k 倍」而不是直接拿天空色去乘：直接乘会把前景
    整片染成橙色。k=0.45 的意思是色偏只保留不到一半，剩下的交给不透明度。
    自动强度按两片天空的亮度比给：差得越多，前景越该跟着变，但有上限，
    免得换个夜景就把人压成剪影。
    """
    lum = lambda c: (0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]) / 255.0
    ln, lo = lum(sky_rgb), lum(old_rgb)
    if mode == 0:
        if lo <= 1e-4:
            return None
        ratio = ln / lo
        if 0.92 <= ratio <= 1.08:
            return None                        # 亮度没差，重打光只会脏
        mode = 1 if ratio < 1.0 else 2
        amount = clamp(abs(ratio - 1.0) * 1.1, 0.12, 0.55)
    else:
        amount = 0.35
    k = 0.45
    if mode == 1:
        fill = tuple(clamp(1.0 - k * (1.0 - c / 255.0), 0.0, 1.0) for c in sky_rgb)
    else:
        fill = tuple(clamp(k * c / 255.0, 0.0, 1.0) for c in sky_rgb)
    return fill, mode, amount
