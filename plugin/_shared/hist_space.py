#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""===========================================================================
 SuperMrWang · 色彩空间直方图的数学部分
 ---------------------------------------------------------------------------
 purpose   把「一张图在各色彩空间里的分量分布」这件事算出来，不碰 Gtk。
           所以 tools/check_hist_space.py 能在没有 GIMP 的机器上跑完全部断言。

 九个空间，三种取数方式：

   RGB / Lab / LCh / XYZ / HSL / HSV / CMYK
       走 babl 的目标格式（buffer.get(fmt)）。白点、ICC、gamma 口径都在 babl
       里，自己转必然和算子对不上。实测量纲见 SPACES 的 note。

   HSI / HSY
       没有 babl 格式，照 common/color-levels.h 的公式从 RGB 算（余弦色相 /
       六扇区 + Rec.601）。和 levels-hsi / levels-hsy 同一份公式。

 量纲是这个模块存在的理由
       同一个「256 个桶」，九个空间的上限差了三个数量级：RGB 是 0…255，
       Lab 的 L 是 0…100、a/b 是 ±128，HSL 的 S 是 0…100，XYZ 的白色只有
       0.8249。统一按 0…1 分桶，Lab 的 a/b 会挤成中间一根柱子；统一按
       0…255，XYZ 的高光端会突然归零。所以每个分量必须带自己的 (lo, hi)，
       直方图和统计量都按它算。

 取色联动
       parse 出来的分量数组和 RGB 缩略图是同一份像素顺序（同一次 scale），
       所以「第 b 个桶里是哪些像素」可以直接反查，再拿这些像素的 RGB 求平均
       色。这是「点直方图看颜色」能成立的前提，也是不能用两次独立 scale 的
       原因——两次缩放即使尺寸相同，重采样也不会逐像素一致。
 ============================================================================"""

import math

try:
    import numpy as _np
except Exception:                       # GIMP 自带解释器不一定装了
    _np = None


def have_numpy():
    return _np is not None


# ---- 空间表 ----------------------------------------------------------------

# 通道色是 cairo 的 0…1 RGB。挑的是深色面板上能互相分开的中间调，不是纯色：
# 纯红和纯绿并排时边界会互相吃掉，叠在一起就分不清谁是谁。
_GREY = (0.74, 0.75, 0.79)
_HUE = 'rainbow'                        # 色相通道画渐变填充，见 draw 那边

# (key, 标签, lo, hi, 颜色)
# 标签留英文 msgid，UI 层再 _()：模块级调 _() 时 i18n 域未必装好。
SPACES = [
    {
        'key': 'rgb', 'title': 'RGB',
        'fmt': "R'G'B'A u8", 'dtype': 'u8',
        'scale': (1.0, 1.0, 1.0),
        'comps': [
            ('r', 'R', 0.0, 255.0, (0.86, 0.32, 0.32)),
            ('g', 'G', 0.0, 255.0, (0.36, 0.74, 0.38)),
            ('b', 'B', 0.0, 255.0, (0.38, 0.56, 0.88)),
        ],
        'note': 'sRGB encoded values, the same reading as the Levels dialog.',
    },
    {
        'key': 'hsv', 'title': 'HSV',
        'fmt': 'HSVA float', 'dtype': 'f4',
        'scale': (360.0, 100.0, 100.0),
        'comps': [
            ('h', 'H', 0.0, 360.0, _HUE),
            ('s', 'S', 0.0, 100.0, _GREY),
            ('v', 'V', 0.0, 100.0, _GREY),
        ],
        'note': 'Value is the brightest channel, so a saturated colour and its '
                'grey twin sit at different heights. Hue wraps: red tears at '
                'both ends because a circle cannot be laid out on a line.',
    },
    {
        'key': 'hsl', 'title': 'HSL',
        'fmt': 'HSLA float', 'dtype': 'f4',
        'scale': (360.0, 100.0, 100.0),
        'comps': [
            ('h', 'H', 0.0, 360.0, _HUE),
            ('s', 'S', 0.0, 100.0, _GREY),
            ('l', 'L', 0.0, 100.0, _GREY),
        ],
        'note': 'Lightness is (max+min)/2, so pure red, green and blue all sit '
                'at 50%. This is the space the Color blend mode reads.',
    },
    {
        'key': 'hsi', 'title': 'HSI',
        'fmt': None, 'dtype': 'f4',
        'scale': (1.0, 1.0, 1.0),
        'comps': [
            ('h', 'H', 0.0, 360.0, _HUE),
            ('s', 'S', 0.0, 100.0, _GREY),
            ('i', 'I', 0.0, 100.0, _GREY),
        ],
        'note': 'Cosine hue and intensity = mean(R,G,B). Computed here from '
                'RGB; babl has no HSI format.',
    },
    {
        'key': 'hsy', 'title': 'HSY',
        'fmt': None, 'dtype': 'f4',
        'scale': (1.0, 1.0, 1.0),
        'comps': [
            ('h', 'H', 0.0, 360.0, _HUE),
            ('s', 'S', 0.0, 100.0, _GREY),
            ('y', 'Y', 0.0, 100.0, _GREY),
        ],
        'note': 'Six-sector hue and Rec.601 luma (0.30/0.59/0.11). Computed '
                'here from RGB.',
    },
    {
        'key': 'lab', 'title': 'Lab',
        'fmt': 'CIE Lab alpha float', 'dtype': 'f4',
        'scale': (1.0, 1.0, 1.0),
        'comps': [
            ('l', 'L*', 0.0, 100.0, _GREY),
            ('a', 'a*', -128.0, 127.0, (0.78, 0.45, 0.60)),
            ('b', 'b*', -128.0, 127.0, (0.72, 0.62, 0.30)),
        ],
        'note': 'CIE Lab with a D50 white point (babl\'s PCS). a* and b* pivot '
                'about 0, so the histogram is centred, not left-aligned.',
    },
    {
        'key': 'lch', 'title': 'LCh',
        'fmt': 'CIE LCH(ab) alpha float', 'dtype': 'f4',
        'scale': (1.0, 1.0, 1.0),
        'comps': [
            ('l', 'L*', 0.0, 100.0, _GREY),
            ('c', 'C*', 0.0, 133.0, _GREY),
            ('h', 'h', 0.0, 360.0, _HUE),
        ],
        'note': 'The same Lab data in polar form: chroma is a distance from '
                'neutral, so C* always starts at 0. Hue wraps like HSV.',
    },
    {
        'key': 'xyz', 'title': 'XYZ',
        'fmt': 'CIE XYZ alpha float', 'dtype': 'f4',
        'scale': (1.0, 1.0, 1.0),
        # 白点在 babl 里是 D50：实测纯白读出来是 0.9642 / 1.0 / 0.8249，
        # 不是 1 / 1 / 1。给 1.0 当上限会把 X 和 Z 的高光端裁掉。
        'comps': [
            ('x', 'X', 0.0, 0.9642, (0.80, 0.42, 0.40)),
            ('y', 'Y', 0.0, 1.0, (0.42, 0.72, 0.45)),
            ('z', 'Z', 0.0, 0.8249, (0.40, 0.50, 0.82)),
        ],
        'note': 'Tristimulus values, D50 white: pure white reads 0.9642 / 1.0 '
                '/ 0.8249, not 1 / 1 / 1. Y is luminance.',
    },
    {
        'key': 'cmyk', 'title': 'CMYK',
        'fmt': 'CMYK float', 'dtype': 'f4',
        'scale': (100.0, 100.0, 100.0, 100.0),
        'comps': [
            ('c', 'C', 0.0, 100.0, (0.25, 0.70, 0.78)),
            ('m', 'M', 0.0, 100.0, (0.80, 0.30, 0.60)),
            ('y', 'Y', 0.0, 100.0, (0.85, 0.76, 0.28)),
            ('k', 'K', 0.0, 100.0, (0.35, 0.35, 0.38)),
        ],
        'note': 'Four plates, no alpha. The split comes from the CMYK profile '
                'configured in GIMP, so the shape changes with that profile.',
    },
]

BY_KEY = dict((s['key'], s) for s in SPACES)


def space(key):
    return BY_KEY[key]


def comps_of(key):
    return BY_KEY[key]['comps']


def is_babl(key):
    return BY_KEY[key]['fmt'] is not None


# ---- 从 babl 读出的字节解析成分量 ------------------------------------------

def parse_babl(key, data, w, h):
    """把 buffer.get(fmt) 的原始字节拆成 {分量名: 一维数组}。

    通道数由 babl 决定，不是写死的：CMYK float 是 4 个色彩通道、没有 alpha，
    而 Lab / HSL 之类是 3 个色彩通道 + 1 个 alpha。按 comps 的个数取前 n 个
    就同时覆盖两种情况——CMYK 正好取满 4 个。
    """
    sp = BY_KEY[key]
    if _np is None:
        return _parse_babl_py(sp, data, w, h)

    if sp['dtype'] == 'u8':
        flat = _np.frombuffer(data, dtype=_np.uint8)
    else:
        flat = _np.frombuffer(data, dtype='<f4')
    n_px = w * h
    if n_px <= 0 or flat.size < n_px:
        return {}
    n_ch = flat.size // n_px
    arr = flat[:n_px * n_ch].reshape(n_px, n_ch)

    out = {}
    for i, c in enumerate(sp['comps']):
        if i >= n_ch:
            break
        out[c[0]] = arr[:, i].astype(_np.float32) * float(sp['scale'][i])
    return out


def _parse_babl_py(sp, data, w, h):
    """纯 Python 的同一件事。注意 babl 是**像素交错**（interleaved）布局，
    不是通道分离：每 n_ch 个值是一个像素，取第 c 个才是第 c 个通道。按
    stride 跳着读会把第一个像素的 RGB 当成 R 通道的前三个像素。
    """
    import struct
    n_px = w * h
    if n_px <= 0:
        return {}
    unit = 1 if sp['dtype'] == 'u8' else 4
    n_ch = len(data) // (n_px * unit)
    if n_ch <= 0:
        return {}
    code = 'B' if sp['dtype'] == 'u8' else 'f'
    flat = struct.unpack('<%d%s' % (n_px * n_ch, code), data)
    out = {}
    for i, c in enumerate(sp['comps']):
        if i >= n_ch:
            break
        k = float(sp['scale'][i])
        out[c[0]] = [flat[p * n_ch + i] * k for p in range(n_px)]
    return out


# ---- HSI / HSY：没有 babl 格式，从 RGB 算 -----------------------------------

def _hue_six(r, g, b, mx, c):
    """六扇区色相（HSV / HSY 用）。"""
    if c <= 1e-9:
        return 0.0
    if mx == r:
        h = 60.0 * (((g - b) / c) % 6.0)
    elif mx == g:
        h = 60.0 * ((b - r) / c + 2.0)
    else:
        h = 60.0 * ((r - g) / c + 4.0)
    return h % 360.0


def _hue_cosine(r, g, b, c):
    """余弦色相（HSI 用，和 common/color-levels.h 同一份）。"""
    if c <= 1e-9:
        return 0.0
    num = 0.5 * ((r - g) + (r - b))
    den = math.sqrt((r - g) ** 2 + (r - b) * (g - b))
    if den <= 1e-9:
        return 0.0
    theta = math.degrees(math.acos(max(-1.0, min(1.0, num / den))))
    return theta if b <= g else 360.0 - theta


def comps_from_rgb(key, rgb, w, h):
    """从 RGB 算 HSI / HSY 的分量。rgb 是 (n,3) uint8 或等长的 0…255 序列。

    走和 levels_ui._hist_polar 一样的公式，只是这里输出的是原始分量数组
    而不是已经分好的桶——取色联动需要逐像素的值。
    """
    if _np is not None:
        return _comps_from_rgb_np(key, rgb, w, h)
    return _comps_from_rgb_py(key, rgb, w, h)


def _comps_from_rgb_np(key, rgb, w, h):
    a = _np.asarray(rgb, dtype=_np.float32)
    if a.ndim == 1:
        npx = max(1, w * h)
        a = a.reshape(npx, max(1, a.size // npx))
    a = a[:, :3] / 255.0
    r, g, b = a[:, 0], a[:, 1], a[:, 2]
    mx = a.max(axis=1)
    mn = a.min(axis=1)
    c = mx - mn

    if key == 'hsi':
        ii = (r + g + b) / 3.0
        safe_i = _np.maximum(ii, 1e-9)
        sat = _np.where(ii > 1e-9, 1.0 - mn / safe_i, 0.0)
        num = 0.5 * ((r - g) + (r - b))
        den = _np.sqrt((r - g) ** 2 + (r - b) * (g - b))
        ratio = _np.divide(num, den, out=_np.zeros_like(num), where=den > 1e-9)
        theta = _np.degrees(_np.arccos(_np.clip(ratio, -1.0, 1.0)))
        hue = _np.where(b <= g, theta, 360.0 - theta)
        hue = _np.where(c > 1e-9, hue, 0.0)
        return {'h': hue.astype(_np.float32),
                's': (sat * 100.0).astype(_np.float32),
                'i': (ii * 100.0).astype(_np.float32)}

    # HSY：六扇区色相 + Rec.601 亮度
    safe_c = _np.maximum(c, 1e-9)
    h = _np.where(
        mx == r, 60.0 * _np.mod((g - b) / safe_c, 6.0),
        _np.where(mx == g, 60.0 * ((b - r) / safe_c + 2.0),
                  60.0 * ((r - g) / safe_c + 4.0)))
    h = _np.mod(h, 360.0)
    h = _np.where(c > 1e-9, h, 0.0)
    y = _np.clip(0.30 * r + 0.59 * g + 0.11 * b, 0.0, 1.0)
    return {'h': h.astype(_np.float32),
            's': (_np.clip(c, 0.0, 1.0) * 100.0).astype(_np.float32),
            'y': (y * 100.0).astype(_np.float32)}


def _comps_from_rgb_py(key, rgb, w, h):
    n = w * h
    vals = list(rgb) if not isinstance(rgb, (list, tuple)) else rgb
    out = {'h': [0.0] * n, 's': [0.0] * n}
    out['i' if key == 'hsi' else 'y'] = [0.0] * n
    for i in range(n):
        r = vals[i * 3] / 255.0
        g = vals[i * 3 + 1] / 255.0
        b = vals[i * 3 + 2] / 255.0
        mx, mn = max(r, g, b), min(r, g, b)
        c = mx - mn
        if key == 'hsi':
            ii = (r + g + b) / 3.0
            out['h'][i] = _hue_cosine(r, g, b, c)
            out['s'][i] = (1.0 - mn / ii) * 100.0 if ii > 1e-9 else 0.0
            out['i'][i] = ii * 100.0
        else:
            out['h'][i] = _hue_six(r, g, b, mx, c)
            out['s'][i] = c * 100.0
            out['y'][i] = min(1.0, max(0.0, 0.30 * r + 0.59 * g + 0.11 * b)) * 100.0
    return out


# ---- 分桶 / 统计 / 取色 -----------------------------------------------------

BINS = 256


def histogram(vals, lo, hi, bins=BINS):
    """在 [lo, hi] 上分桶。范围外的样本丢掉（不 clamp）。

    丢而不是 clamp：XYZ 的白色只有 0.8249，如果给 0…1 再 clamp，所有高光
    都会堆在最后一桶，看起来像「这里有一大堆」，其实是刻度错了。丢掉之后
    曲线在边界外归零，是诚实的——说明这张图超出了这个空间给它的窗口。
    """
    if _np is not None:
        v = _np.asarray(vals, dtype=_np.float32)
        if v.size == 0:
            return [0] * bins
        return _np.histogram(v, bins=bins, range=(float(lo), float(hi)))[0].tolist()

    counts = [0] * bins
    span = float(hi) - float(lo)
    if span <= 0:
        return counts
    for v in vals:
        if v < lo or v > hi:
            continue
        i = int((v - lo) / span * bins)
        if i >= bins:
            i = bins - 1
        elif i < 0:
            i = 0
        counts[i] += 1
    return counts


def stats(vals, lo, hi, circular=False):
    """均值 / 中位数 / 标准差 / 5% 与 95% 分位 / 越界比例。

    分位给 5–95 而不是 0.5–99.5：这里是「数据实际占哪儿」的读数，不是
    Levels 的 Auto 取黑白场，尾巴上几个像素不该把范围拉满。

    circular=True 走环形统计（色相用）：线性均值会把 0° 和 359° 平均成
    180°——正好是反色。环形均值取单位向量的合向量方向，标准差用合向量
    长度换算（sqrt(-2 ln R)）。中位数和分位数在环上没有定义，返回 None，
    让调用方显示「—」而不是编一个数字。

    合向量长度 r 一并返回：r 接近 0 说明像素摊在整圈上（多峰互相抵消），
    这时「平均方向」是几个矢量残差的产物，不是画面里真有的颜色。调用方
    该据此把 mean 也显示成「—」，否则一张橙色为主、掺了蓝色的照片会报出
    324°（品红），比不给数字更误导。
    """
    if _np is not None:
        v = _np.asarray(vals, dtype=_np.float32)
        n = v.size
        if n == 0:
            return {'n': 0, 'mean': 0.0, 'median': None if circular else 0.0,
                    'std': 0.0, 'p05': None if circular else 0.0,
                    'p95': None if circular else 0.0, 'out': 0.0,
                    'circular': bool(circular), 'r': 0.0}
        out = float(_np.count_nonzero((v < lo) | (v > hi))) / float(n)
        if circular:
            rad = _np.radians(v)
            s = float(_np.sin(rad).mean())
            c = float(_np.cos(rad).mean())
            r = min(1.0, math.hypot(s, c))
            mean = math.degrees(math.atan2(s, c)) % 360.0
            std = (math.degrees(math.sqrt(max(0.0, -2.0 * math.log(r))))
                   if r > 1e-9 else 0.0)
            return {'n': int(n), 'mean': mean, 'median': None, 'std': std,
                    'p05': None, 'p95': None, 'out': out, 'circular': True,
                    'r': r}
        return {
            'n': int(n),
            'mean': float(v.mean()),
            'median': float(_np.median(v)),
            'std': float(v.std()),
            'p05': float(_np.percentile(v, 5.0)),
            'p95': float(_np.percentile(v, 95.0)),
            'out': out,
            'circular': False,
            'r': None,
        }

    sv = sorted(float(x) for x in vals)
    n = len(sv)
    if n == 0:
        return {'n': 0, 'mean': 0.0, 'median': None if circular else 0.0,
                'std': 0.0, 'p05': None if circular else 0.0,
                'p95': None if circular else 0.0, 'out': 0.0,
                'circular': bool(circular), 'r': 0.0}
    mean = sum(sv) / n
    var = sum((x - mean) ** 2 for x in sv) / n
    out = sum(1 for x in sv if x < lo or x > hi) / float(n)

    if circular:
        s = sum(math.sin(math.radians(x)) for x in sv) / n
        c = sum(math.cos(math.radians(x)) for x in sv) / n
        r = min(1.0, math.hypot(s, c))
        cm = math.degrees(math.atan2(s, c)) % 360.0
        cs = (math.degrees(math.sqrt(max(0.0, -2.0 * math.log(r))))
              if r > 1e-9 else 0.0)
        return {'n': n, 'mean': cm, 'median': None, 'std': cs,
                'p05': None, 'p95': None, 'out': out, 'circular': True,
                'r': r}

    def pct(f):
        # 和 numpy.percentile 一样做线性插值：直接取最近索引的话，
        # 小样本上 p05 / p95 会跳成 0 和 max，两路对拍就对不上。
        pos = f * (n - 1)
        lo_i = int(math.floor(pos))
        hi_i = min(n - 1, lo_i + 1)
        frac = pos - lo_i
        return sv[lo_i] + (sv[hi_i] - sv[lo_i]) * frac

    return {'n': n, 'mean': mean, 'median': pct(0.5),
            'std': math.sqrt(var), 'p05': pct(0.05), 'p95': pct(0.95),
            'out': out, 'circular': False}


def bin_indices(vals, lo, hi, b, bins=BINS):
    """第 b 个桶里的像素下标。取色联动靠它把桶和像素对上。"""
    span = float(hi) - float(lo)
    if span <= 0:
        return []
    a = lo + span * b / bins
    z = lo + span * (b + 1) / bins
    last = (b == bins - 1)                 # 最后一桶含右端点
    if _np is not None:
        v = _np.asarray(vals, dtype=_np.float32)
        m = (v >= a) & (v <= z if last else v < z)
        return _np.flatnonzero(m)
    out = []
    for i, v in enumerate(vals):
        if v >= a and (v <= z if last else v < z):
            out.append(i)
    return out


def mean_rgb(rgb, idx):
    """一组像素的平均色，返回 0…255 的 (r, g, b)。

    rgb 是 (n,3) uint8 或等长的三通道扁平序列（**不带 alpha**，采样层负责
    把 RGBA 的第四通道剥掉，这里不猜步长）。空集返回 None——调用方据此
    清掉色块，不要画成黑色：黑色是一个合法颜色，会把「这里没像素」伪装成
    「这里是黑」。
    """
    if _np is not None:
        a = _np.asarray(rgb)
        if a.ndim == 1:
            a = a.reshape(a.size // 3, 3)
        sel = a[idx]
        if sel.size == 0:
            return None
        m = sel.astype(_np.float32).mean(axis=0)
        return (int(round(m[0])), int(round(m[1])), int(round(m[2])))

    if len(idx) == 0:
        return None
    r = g = b = 0
    for i in idx:
        r += rgb[i * 3]
        g += rgb[i * 3 + 1]
        b += rgb[i * 3 + 2]
    n = float(len(idx))
    return (int(round(r / n)), int(round(g / n)), int(round(b / n)))


def hue_rgb(t):
    """t 在 0…1，返回该色相的满饱和亮色（画渐变用）。"""
    t = t % 1.0
    i = int(t * 6.0) % 6
    f = t * 6.0 - int(t * 6.0)
    q = 1.0 - f
    if i == 0:
        return (1.0, f, 0.0)
    if i == 1:
        return (q, 1.0, 0.0)
    if i == 2:
        return (0.0, 1.0, f)
    if i == 3:
        return (0.0, q, 1.0)
    if i == 4:
        return (f, 0.0, 1.0)
    return (1.0, 0.0, q)
