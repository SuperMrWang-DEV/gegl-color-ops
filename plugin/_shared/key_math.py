# -*- coding: utf-8 -*-
"""===========================================================================
 背景橡皮擦 · 数学层（纯 Python，装了 numpy 自动走快路径）
 ---------------------------------------------------------------------------
 干什么   给一张 RGBA 和「背景色」，算出每个像素该保留多少 alpha。
          和 PS 的背景橡皮擦同一套逻辑，只是没有那支笔：
            取样 → 容差 → 软边 → （可选）只擦连通画布边缘的那片 → 保护前景色

 为什么不用 Lab   转 Lab 要逐像素 pow，纯 Python 上 24 MP 要几十秒。这里用
          「redmean」加权欧氏距离（人眼对绿最敏感、对蓝最钝的那个经验公式），
          代价是暗部比 Lab 粗一点，好处是只需要三次乘法。归一化时除以 3，
          于是距离的数值**约等于每通道差多少级**——容差 25 就是「每通道差
          25 级以内算背景」，这个刻度用户能凭直觉调。

 软边     不是羽化。羽化是把边界按像素糊开，软边是按**颜色差**给渐变：
          差得越少越透明。所以背景和主体颜色接近的地方会自然过渡，而不是
          出现一圈半透明灰边。

 license   GPL-3.0-or-later，见工程根目录 LICENSE
 ==========================================================================="""
import math

try:                                    # GIMP 3.2 自带解释器默认没有 numpy，
    import numpy as _np                 # 用户跑过 tools/install_gimp_numpy.py 才有
except Exception:                       # noqa: BLE001
    _np = None

NUMPY = _np is not None


def has_numpy():
    return NUMPY


# ---- 颜色距离 --------------------------------------------------------------

def redmean(r1, g1, b1, r2, g2, b2):
    """两个 sRGB 颜色的加权欧氏距离，已归一化成「约等于每通道差几级」。

    redmean 是公认便宜又够用的近似：红绿蓝权重随平均红值在 2:4:3 上下浮动，
    比直接欧氏距离更贴近人眼。原始量程 0..765，除以 3 之后 0..255。
    """
    dr = r1 - r2
    dg = g1 - g2
    db = b1 - b2
    rm = (r1 + r2) * 0.5
    d2 = (2.0 + rm / 256.0) * dr * dr + 4.0 * dg * dg + \
         (2.0 + (255.0 - rm) / 256.0) * db * db
    return math.sqrt(d2) / 3.0


def estimate_background(rgba, w, h, band=0.02, step=2):
    """从四条边取一圈像素，每通道取中位数 → 背景色。

    用中位数不用均值：边框上常常压着主体的头发/衣角，均值会被拖走，中位数
    不怕少数派。band 是取样带宽（占短边的比例），渐变背景也能取到一个「中间
    值」，这正是我们要的起点。
    """
    w, h = int(w), int(h)
    bw = max(2, int(round(min(w, h) * max(0.005, float(band)))))
    step = max(1, int(step))
    rs, gs, bs = [], [], []
    n = len(rgba) // 4

    def take(x, y):
        i = (y * w + x) * 4
        if 0 <= i < n * 4:
            rs.append(rgba[i])
            gs.append(rgba[i + 1])
            bs.append(rgba[i + 2])

    for y in range(0, h, step):
        for d in range(bw):
            take(d, y)
            take(w - 1 - d, y)
    for x in range(0, w, step):
        for d in range(bw):
            take(x, d)
            take(x, h - 1 - d)
    if not rs:
        return (128, 128, 128)

    def med(vals):
        vals.sort()
        return vals[len(vals) // 2]

    return (med(rs), med(gs), med(bs))


# ---- 距离图 / alpha --------------------------------------------------------

def distance_map(rgba, w, h, bg):
    """每像素到背景色的距离（0..255 的 bytes）。"""
    w, h = int(w), int(h)
    br, bgc, bb = bg
    if NUMPY:
        a = _np.frombuffer(rgba, dtype=_np.uint8, count=w * h * 4)
        a = a.reshape((h, w, 4))
        r = a[:, :, 0].astype(_np.float32) - float(br)
        g = a[:, :, 1].astype(_np.float32) - float(bgc)
        b = a[:, :, 2].astype(_np.float32) - float(bb)
        rm = (a[:, :, 0].astype(_np.float32) + float(br)) * 0.5
        d2 = (2.0 + rm / 256.0) * r * r + 4.0 * g * g + \
            (2.0 + (255.0 - rm) / 256.0) * b * b
        d = _np.sqrt(d2) / 3.0
        _np.clip(d, 0.0, 255.0, out=d)
        return d.astype(_np.uint8).tobytes()
    out = bytearray(w * h)
    for y in range(h):
        row = y * w
        for x in range(w):
            i = (row + x) * 4
            out[row + x] = int(redmean(rgba[i], rgba[i + 1], rgba[i + 2],
                                       br, bgc, bb) + 0.5)
    return bytes(out)


def alpha_lut(tolerance=22.0, softness=8.0):
    """容差/软边 → 一张 256 项的表：距离 → 保留多少 alpha（255 = 完全不擦）。

    距离 ≤ 容差：全擦（0）；≥ 容差+软边：全留（255）；中间用 smoothstep
    过渡（不是直线——直线会在两端各留一道折痕，肉眼看得见）。
    """
    lo = max(0.0, float(tolerance))
    hi = lo + max(0.0, float(softness))
    table = bytearray(256)
    if hi <= lo + 1e-9:                        # 软边 0：硬判
        cut = int(round(lo))
        for v in range(256):
            table[v] = 0 if v <= cut else 255
        return bytes(table)
    span = hi - lo
    for v in range(256):
        if v <= lo:
            table[v] = 0
        elif v >= hi:
            table[v] = 255
        else:
            t = (v - lo) / span
            table[v] = int(round(255.0 * (t * t * (3.0 - 2.0 * t))))
    return bytes(table)


def apply_lut(dist, lut):
    """距离图套 LUT（C 的 translate，24 MP 也是毫秒级）。"""
    return bytes(dist).translate(bytes(lut))


# ---- 连通域：只擦连到画布边缘的那片 ----------------------------------------

def flood_from_border(cand, w, h):
    """cand 里值为 1 的像素，返回「从画布四边能走到」的那部分（1 = 连通）。

    扫描线填充，按整段赋值而不是逐像素：一段背景是一次 bytearray 切片赋值
    （C 速度），所以 24 MP 的纯色背景也只有几千次栈操作。相邻行用 find 跳
    到下一段起点，不逐像素判。
    """
    w, h = int(w), int(h)
    cand = bytes(cand)
    out = bytearray(w * h)
    stack = []
    for x in range(w):
        if cand[x]:
            stack.append((x, 0))
        if cand[(h - 1) * w + x]:
            stack.append((x, h - 1))
    for y in range(h):
        if cand[y * w]:
            stack.append((0, y))
        if cand[y * w + w - 1]:
            stack.append((w - 1, y))
    if not stack:
        return bytes(out)

    one = b"\x01"
    zero = b"\x00"
    while stack:
        x, y = stack.pop()
        row = y * w
        if not cand[row + x] or out[row + x]:
            continue
        x0 = x
        while x0 > 0 and cand[row + x0 - 1] and not out[row + x0 - 1]:
            x0 -= 1
        x1 = x
        while x1 < w - 1 and cand[row + x1 + 1] and not out[row + x1 + 1]:
            x1 += 1
        out[row + x0:row + x1 + 1] = one * (x1 - x0 + 1)
        for ny in (y - 1, y + 1):
            if ny < 0 or ny >= h:
                continue
            base = ny * w
            pos = cand.find(one, base + x0, base + x1 + 1)
            while pos >= 0:
                if not out[pos]:
                    stack.append((pos - base, ny))
                end = cand.find(zero, pos, base + x1 + 1)
                if end < 0:
                    break
                pos = cand.find(one, end, base + x1 + 1)
    return bytes(out)


def invert_alpha(alpha):
    """保留量 ↔ 擦除量。选区要的是「擦掉哪里」，蒙版要的是「保留哪里」。"""
    table = bytes(255 - v for v in range(256))
    return bytes(alpha).translate(table)


def candidate_from_distance(dist, cut):
    """距离 ≤ cut 的像素 → 1（背景候选），其余 0。"""
    t = max(0, min(255, int(round(float(cut)))))
    table = bytes(1 if v <= t else 0 for v in range(256))
    return bytes(dist).translate(table)


# ---- 保护前景色 ------------------------------------------------------------

def protect_map(rgba, w, h, fg, tolerance):
    """离前景色足够近的像素 → 1（受保护，不擦）。tolerance 0 = 关。"""
    if not fg or float(tolerance) <= 0:
        return None
    fr, fg_, fb = fg
    tol = float(tolerance)
    out = bytearray(w * h)
    if NUMPY:
        a = _np.frombuffer(rgba, dtype=_np.uint8, count=w * h * 4)
        a = a.reshape((h, w, 4))
        r = a[:, :, 0].astype(_np.float32) - float(fr)
        g = a[:, :, 1].astype(_np.float32) - float(fg_)
        b = a[:, :, 2].astype(_np.float32) - float(fb)
        rm = (a[:, :, 0].astype(_np.float32) + float(fr)) * 0.5
        d2 = (2.0 + rm / 256.0) * r * r + 4.0 * g * g + \
            (2.0 + (255.0 - rm) / 256.0) * b * b
        d = _np.sqrt(d2) / 3.0
        return (d <= tol).astype(_np.uint8).tobytes()
    for i in range(w * h):
        j = i * 4
        if redmean(rgba[j], rgba[j + 1], rgba[j + 2], fr, fg_, fb) <= tol:
            out[i] = 1
    return bytes(out)


# ---- 主流程 ----------------------------------------------------------------

DEFAULT_TOLERANCE = 22.0
DEFAULT_SOFTNESS = 8.0
DEFAULT_PROTECT = 0.0


def key_alpha(rgba, w, h, bg=None, tolerance=DEFAULT_TOLERANCE,
              softness=DEFAULT_SOFTNESS, contiguous=True,
              fg=None, protect=0.0):
    """一张 RGBA → (保留 alpha, info)。

    info 里带背景色、被擦掉的比例、用了哪条路径（numpy / 纯 Python）。
    """
    w, h = int(w), int(h)
    if bg is None:
        bg = estimate_background(rgba, w, h)
    dist = distance_map(rgba, w, h, bg)
    alpha = apply_lut(dist, alpha_lut(tolerance, softness))

    erased_region = None
    if contiguous:
        # 连通判据用「软边外沿」：只判容差以内的话，渐变带会被硬切成台阶，
        # 反而在主体边上留一圈擦不掉的灰边。
        cand = candidate_from_distance(dist, float(tolerance) + float(softness))
        region = flood_from_border(cand, w, h)
        alpha = _keep_outside(alpha, region)
        erased_region = region

    if protect and fg:
        guard = protect_map(rgba, w, h, fg, protect)
        if guard is not None:
            alpha = _force_keep(alpha, guard)

    kept = sum(alpha) / 255.0
    info = {"background": tuple(int(v) for v in bg),
            "erased_ratio": 1.0 - kept / max(w * h, 1),
            "numpy": NUMPY,
            "contiguous": bool(contiguous),
            "region": erased_region}
    return alpha, info


def _runs(buf, byte=b"\x01"):
    """逐个产出 buf 里连续等于 byte 的区间 [start, end)。"""
    n = len(buf)
    pos = buf.find(byte)
    while pos >= 0:
        end = buf.find(b"\x00", pos)
        if end < 0:
            end = n
        yield pos, end
        pos = buf.find(byte, end)


def _keep_outside(alpha, region):
    """region 之外一律 255（不动），之内保持原值。

    按「段」复制而不是逐像素：一段背景一次切片赋值，24 MP 也只有几千次。
    """
    out = bytearray(b"\xff" * len(alpha))
    for start, end in _runs(region):
        out[start:end] = alpha[start:end]
    return bytes(out)


def _force_keep(alpha, guard):
    out = bytearray(alpha)
    for start, end in _runs(guard):
        out[start:end] = b"\xff" * (end - start)
    return bytes(out)
