# -*- coding: utf-8 -*-
"""渐变编辑器内核（纯 Python，不 import gi）。

模型与 Photoshop 的渐变编辑器一致：
  colors  [(pos, (r, g, b)), …]   位置 0…1，sRGB 编码通道 0…1；两端永远在 0 与 1
  alphas  [(pos, alpha), …]       不透明度标，位置 0…1，alpha 0…1；两端永远在 0 与 1

在这两套标之间都是逐通道线性插值（与 GIMP 的线性渐变段一致）。写 GIMP 原生
`.ggr` 时把两套标的位置取并集、每点算出 RGB + alpha，相邻点之间就是一段
线性 RGBA 段，所以保存出来的文件在 GIMP 里的渲染与这里逐点同值。

这个模块不依赖 GIMP，普通 Python 也能 import，回归里可以直接对文本格式、
采样压缩、插值、增删移动这些纯逻辑做断言。
"""
import os
import re

MIN_GAP = 1e-3          # 两个相邻色标之间最少留这么宽
SAME_EPS = 1e-3         # 新加/命中时视为同一个色标的容差
SAMPLE_EPS = 3e-3       # 从采样点压缩掉共线点的容差

DEFAULT_NAME = 'Untitled'


def _clamp(x, lo=0.0, hi=1.0):
    try:
        x = float(x)
    except (TypeError, ValueError):
        return lo
    if x != x:          # NaN
        return lo
    return lo if x < lo else hi if x > hi else x


# ---- 颜色小工具 -----------------------------------------------------------------

def rgb_to_hex(rgb):
    r, g, b = (int(round(_clamp(c) * 255.0)) for c in rgb[:3])
    return '#%02x%02x%02x' % (r, g, b)


def hex_to_rgb(text):
    """'#rrggbb' / 'rrggbb' / '#rgb' → (r, g, b) 0…1；读不懂返回 None。"""
    s = (text or '').strip()
    if s.startswith('#'):
        s = s[1:]
    if len(s) == 3:
        s = ''.join(ch * 2 for ch in s)
    if len(s) != 6 or not re.match(r'^[0-9a-fA-F]{6}$', s):
        return None
    return (int(s[0:2], 16) / 255.0,
            int(s[2:4], 16) / 255.0,
            int(s[4:6], 16) / 255.0)


# ---- 插值与归一化 ---------------------------------------------------------------

def _eval_color(stops, t):
    if not stops:
        return (0.0, 0.0, 0.0)
    t = _clamp(t)
    if t <= stops[0][0]:
        return tuple(stops[0][1])
    if t >= stops[-1][0]:
        return tuple(stops[-1][1])
    for i in range(len(stops) - 1):
        p0, c0 = stops[i]
        p1, c1 = stops[i + 1]
        if p0 <= t <= p1:
            u = 0.0 if p1 <= p0 else (t - p0) / (p1 - p0)
            return (c0[0] + (c1[0] - c0[0]) * u,
                    c0[1] + (c1[1] - c0[1]) * u,
                    c0[2] + (c1[2] - c0[2]) * u)
    return tuple(stops[-1][1])


def _eval_scalar(stops, t):
    if not stops:
        return 1.0
    t = _clamp(t)
    if t <= stops[0][0]:
        return stops[0][1]
    if t >= stops[-1][0]:
        return stops[-1][1]
    for i in range(len(stops) - 1):
        p0, v0 = stops[i]
        p1, v1 = stops[i + 1]
        if p0 <= t <= p1:
            u = 0.0 if p1 <= p0 else (t - p0) / (p1 - p0)
            return v0 + (v1 - v0) * u
    return stops[-1][1]


def _norm(items, kind):
    """整理色标表：钳位、排序、去重、补齐 0 与 1 两端。"""
    clean = []
    for pos, val in (items or []):
        p = _clamp(pos)
        if kind == 'color':
            c = tuple(_clamp(v) for v in tuple(val)[:3])
            if len(c) < 3:
                c = (c + (0.0, 0.0, 0.0))[:3]
            clean.append((p, c))
        else:
            clean.append((p, _clamp(val)))
    clean.sort(key=lambda s: s[0])
    out = []
    for s in clean:
        if out and s[0] - out[-1][0] < 1e-9:
            out[-1] = s
        else:
            out.append(s)
    if kind == 'color':
        if not out:
            out = [(0.0, (0.0, 0.0, 0.0)), (1.0, (1.0, 1.0, 1.0))]
        if out[0][0] > 0.0:
            out.insert(0, (0.0, out[0][1]))
        if out[-1][0] < 1.0:
            out.append((1.0, out[-1][1]))
        out[0] = (0.0, out[0][1])
        out[-1] = (1.0, out[-1][1])
    else:
        if not out:
            out = [(0.0, 1.0), (1.0, 1.0)]
        if out[0][0] > 0.0:
            out.insert(0, (0.0, out[0][1]))
        if out[-1][0] < 1.0:
            out.append((1.0, out[-1][1]))
        out[0] = (0.0, out[0][1])
        out[-1] = (1.0, out[-1][1])
    return out


def hit_stop(stops, t, tol):
    """位置 t 附近（±tol）最近的那个标的下标；没有返回 -1。"""
    best = -1
    best_d = None
    for i, s in enumerate(stops):
        d = abs(s[0] - t)
        if d <= tol and (best_d is None or d < best_d):
            best, best_d = i, d
    return best


# ---- 渐变文档 -------------------------------------------------------------------

class GradientDoc(object):
    def __init__(self, name=DEFAULT_NAME, colors=None, alphas=None):
        self.name = clean_name(name)
        self.colors = _norm(colors, 'color')
        self.alphas = _norm(alphas, 'alpha')

    # -- 求值 --
    def color_at(self, t):
        return _eval_color(self.colors, t)

    def alpha_at(self, t):
        return _eval_scalar(self.alphas, t)

    def rgba_at(self, t):
        r, g, b = self.color_at(t)
        return (r, g, b, self.alpha_at(t))

    def union_positions(self):
        pts = []
        for p, _c in self.colors:
            pts.append(p)
        for p, _a in self.alphas:
            pts.append(p)
        pts.sort()
        out = []
        for p in pts:
            if not out or p - out[-1] > 1e-9:
                out.append(p)
        if not out or out[0] > 0.0:
            out.insert(0, 0.0)
        if out[-1] < 1.0:
            out.append(1.0)
        return out

    def rgba_points(self):
        """并集位置上的 (pos, r, g, b, a)，给 cairo 预览与 .ggr 写文件用。"""
        out = []
        for p in self.union_positions():
            r, g, b, a = self.rgba_at(p)
            out.append((p, r, g, b, a))
        return out

    # -- 增删改 --
    def add_color(self, pos, rgb=None):
        pos = _clamp(pos)
        for i, (p, _c) in enumerate(self.colors):
            if abs(p - pos) <= SAME_EPS:
                return i
        if pos <= SAME_EPS:
            return 0
        if pos >= 1.0 - SAME_EPS:
            return len(self.colors) - 1
        col = tuple(_clamp(v) for v in rgb) if rgb is not None else self.color_at(pos)
        self.colors.append((pos, tuple(col[:3])))
        self.colors.sort(key=lambda s: s[0])
        for i, (p, _c) in enumerate(self.colors):
            if abs(p - pos) <= 1e-12:
                return i
        return 0

    def add_alpha(self, pos, alpha=None):
        pos = _clamp(pos)
        for i, (p, _a) in enumerate(self.alphas):
            if abs(p - pos) <= SAME_EPS:
                return i
        if pos <= SAME_EPS:
            return 0
        if pos >= 1.0 - SAME_EPS:
            return len(self.alphas) - 1
        a = _clamp(alpha) if alpha is not None else self.alpha_at(pos)
        self.alphas.append((pos, a))
        self.alphas.sort(key=lambda s: s[0])
        for i, (p, _a) in enumerate(self.alphas):
            if abs(p - pos) <= 1e-12:
                return i
        return 0

    def remove_color(self, i):
        if i <= 0 or i >= len(self.colors) - 1:
            return False
        del self.colors[i]
        return True

    def remove_alpha(self, i):
        if i <= 0 or i >= len(self.alphas) - 1:
            return False
        del self.alphas[i]
        return True

    def move_color(self, i, pos):
        if i <= 0 or i >= len(self.colors) - 1:
            return False
        lo = self.colors[i - 1][0] + MIN_GAP
        hi = self.colors[i + 1][0] - MIN_GAP
        if hi < lo:
            p = (self.colors[i - 1][0] + self.colors[i + 1][0]) * 0.5
        else:
            p = _clamp(pos, lo, hi)
        self.colors[i] = (p, self.colors[i][1])
        return True

    def move_alpha(self, i, pos):
        if i <= 0 or i >= len(self.alphas) - 1:
            return False
        lo = self.alphas[i - 1][0] + MIN_GAP
        hi = self.alphas[i + 1][0] - MIN_GAP
        if hi < lo:
            p = (self.alphas[i - 1][0] + self.alphas[i + 1][0]) * 0.5
        else:
            p = _clamp(pos, lo, hi)
        self.alphas[i] = (p, self.alphas[i][1])
        return True

    def set_color(self, i, rgb):
        if i < 0 or i >= len(self.colors):
            return False
        c = tuple(_clamp(v) for v in tuple(rgb)[:3])
        if len(c) < 3:
            return False
        self.colors[i] = (self.colors[i][0], c)
        return True

    def set_alpha(self, i, alpha):
        if i < 0 or i >= len(self.alphas):
            return False
        self.alphas[i] = (self.alphas[i][0], _clamp(alpha))
        return True

    def reverse(self):
        self.colors = _norm([(1.0 - p, c) for p, c in self.colors], 'color')
        self.alphas = _norm([(1.0 - p, a) for p, a in self.alphas], 'alpha')
        return self

    def clone(self):
        return GradientDoc(self.name, list(self.colors), list(self.alphas))

    # -- 输出 --
    def to_rgb_stops_string(self):
        """给 lb:gradient-map 的 stops 属性串（只看颜色标，不含不透明度）。"""
        return ';'.join('%.4f:%.4f,%.4f,%.4f' % (p, c[0], c[1], c[2])
                        for p, c in self.colors)

    def to_ggr(self, name=None):
        """写出 GIMP 原生 .ggr 文本。段中点固定在相邻并集位置的正中（线性）。"""
        nm = clean_name(self.name if name is None else name)
        pts = self.rgba_points()
        lines = ['GIMP Gradient', 'Name: %s' % nm, str(max(0, len(pts) - 1))]
        for k in range(len(pts) - 1):
            p0, r0, g0, b0, a0 = pts[k]
            p1, r1, g1, b1, a1 = pts[k + 1]
            mid = (p0 + p1) * 0.5
            vals = (p0, mid, p1, r0, g0, b0, a0, r1, g1, b1, a1, 0, 0, 0, 0)
            lines.append(' '.join(_fmt(v) for v in vals))
        return '\n'.join(lines) + '\n'

    def save(self, path):
        text = self.to_ggr()
        with open(path, 'w', encoding='utf-8', newline='\n') as fh:
            fh.write(text)
        return path


def _fmt(v):
    s = ('%.6f' % float(v)).rstrip('0').rstrip('.')
    if s in ('', '-0'):
        return '0'
    return s


# ---- 采样 → 文档（从 GIMP 自带/用户渐变导入起点） --------------------------------

def _compact_pts(pts, eps):
    if len(pts) <= 2:
        return list(pts)
    out = [pts[0]]
    for i in range(1, len(pts) - 1):
        p0, v0 = out[-1]
        p1, v1 = pts[i]
        p2, v2 = pts[i + 1]
        if isinstance(v0, tuple):
            u = 0.0 if p2 <= p0 else (p1 - p0) / (p2 - p0)
            err = max(abs(v0[k] + (v2[k] - v0[k]) * u - v1[k])
                      for k in range(len(v0)))
        else:
            u = 0.0 if p2 <= p0 else (p1 - p0) / (p2 - p0)
            err = abs(v0 + (v2 - v0) * u - v1)
        if err > eps:
            out.append(pts[i])
    out.append(pts[-1])
    return out


def from_samples(samples, name=DEFAULT_NAME, eps=SAMPLE_EPS):
    """[(pos, r, g, b, a), …] → GradientDoc。

    颜色与不透明度各自压掉共线的中间点（GIMP 里线性渐变从 64 点缩回两个标）。
    """
    pts = []
    for s in samples or []:
        if len(s) < 5:
            continue
        pts.append((_clamp(s[0]), tuple(_clamp(v) for v in s[1:4]),
                    _clamp(s[4])))
    pts.sort(key=lambda s: s[0])
    if not pts:
        return GradientDoc(name)
    color_pts = [(p, rgb) for p, rgb, _a in pts]
    alpha_pts = [(p, a) for p, _rgb, a in pts]
    colors = _compact_pts(color_pts, eps)
    alphas = _compact_pts(alpha_pts, eps)
    return GradientDoc(name, colors, alphas)


# ---- .ggr 读回（我们的回归 + 载入用户已有文件时用） -----------------------------

def parse_ggr(text):
    """GIMP .ggr 文本 → GradientDoc；不是渐变文件返回 None。

    只取每段两端的颜色与 alpha（中点不还原，用于往返校验与线性渐变足够）。
    """
    if not text or 'GIMP Gradient' not in text.split('\n', 1)[0]:
        return None
    lines = [ln.strip() for ln in text.replace('\r\n', '\n').split('\n')]
    name = DEFAULT_NAME
    nseg = None
    segs = []
    for ln in lines[1:]:
        if not ln:
            continue
        if ln.startswith('Name:'):
            name = ln[5:].strip() or DEFAULT_NAME
            continue
        if nseg is None:
            try:
                nseg = int(ln.split()[0])
                continue
            except ValueError:
                continue
        bits = ln.split()
        if len(bits) < 11:
            continue
        try:
            vals = [float(x) for x in bits[:11]]
        except ValueError:
            continue
        segs.append(vals)
        if len(segs) >= nseg:
            break
    if not segs:
        return None
    colors = {}
    alphas = {}
    for v in segs:
        lp, _mid, rp, r0, g0, b0, a0, r1, g1, b1, a1 = v
        lp = _clamp(lp)
        rp = _clamp(rp)
        colors[round(lp, 9)] = (r0, g0, b0)
        colors[round(rp, 9)] = (r1, g1, b1)
        alphas[round(lp, 9)] = a0
        alphas[round(rp, 9)] = a1
    c_list = [(p, colors[p]) for p in sorted(colors)]
    a_list = [(p, alphas[p]) for p in sorted(alphas)]
    return GradientDoc(name, c_list, a_list)


# ---- 文件名与保存 ---------------------------------------------------------------

_RESERVED = {'CON', 'PRN', 'AUX', 'NUL'} | \
            {'COM%d' % i for i in range(1, 10)} | \
            {'LPT%d' % i for i in range(1, 10)}


def clean_name(name, default=DEFAULT_NAME):
    s = re.sub(r'[\r\n\t]+', ' ', name or '')
    s = re.sub(r'\s+', ' ', s).strip()
    if not s:
        s = default
    return s[:120]


def safe_filename(name):
    s = re.sub(r'[\\/:*?"<>|\r\n\t]+', '_', name or '')
    s = re.sub(r'\s+', ' ', s).strip(' .')
    if not s:
        s = 'gradient'
    if len(s) > 80:
        s = s[:80].rstrip(' .') or 'gradient'
    if s.split('.')[0].upper() in _RESERVED:
        s = '_' + s
    return s


def find_gradient_file(grad_dir, name):
    """在渐变目录里按文件内的 `Name:` 反查同名渐变文件；没有返回 None。"""
    try:
        target = clean_name(name)
        if not os.path.isdir(grad_dir):
            return None
        for fn in sorted(os.listdir(grad_dir)):
            if not fn.lower().endswith('.ggr'):
                continue
            path = os.path.join(grad_dir, fn)
            try:
                with open(path, 'r', encoding='utf-8', errors='replace') as fh:
                    head = fh.read(4096)
            except OSError:
                continue
            for line in head.replace('\r\n', '\n').split('\n'):
                if line.startswith('Name:'):
                    if line[5:].strip() == target:
                        return path
                    break
    except Exception:
        pass
    return None


def save_gradient(doc, grad_dir, name=None, filename=None):
    """把文档存成 grad_dir 下的原生 .ggr。

    同名渐变若已存在（按 Name 字段找，可能文件名跟名字不同）就覆盖那个文件，
    否则用安全化后的名字新建 `<name>.ggr`。返回实际写入的路径。
    """
    if name is not None:
        doc.name = clean_name(name)
    else:
        doc.name = clean_name(doc.name)
    os.makedirs(grad_dir, exist_ok=True)
    path = filename or find_gradient_file(grad_dir, doc.name) or \
        os.path.join(grad_dir, safe_filename(doc.name) + '.ggr')
    doc.save(path)
    return path
