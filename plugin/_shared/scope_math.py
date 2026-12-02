#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""===========================================================================
 SuperMrWang · 色彩空间点云的数学部分
 ---------------------------------------------------------------------------
 一个「Lab 示波器」需要的东西其实只有四样：

   1. 把像素搬进 Lab           sample_lab() / rgb_to_lab()
   2. 画出 sRGB 色域的边界     gamut_edges()  —— 那个歪的虚线框
   3. 把三维点投到二维屏幕     project()      —— 拖一下就能转
   4. 把云团分成几堆并起名     kmeans() + nearest_name()

 这里只管算，不碰 Gtk。所以 tools/check_color_scope.py 能在没有 GIMP 的
 机器上跑完全部断言。

 关于色域边界：sRGB 立方体的 8 个顶点转成 Lab 之后，连起来是个歪的、
 上宽下窄的斜盒子 —— 不是立方体。照参考图那样画出来的「透视感」不是
 假透视，是 Lab 本身的非线性（明度走立方根，色度轴缩放不同）。

 关于两套实现：装了 numpy 走 _np_* 那几支（20 万像素几毫秒）；
 没有 numpy 退回纯 Python，逻辑一模一样，只是慢。两条路的像素差 <= 1 个
 色阶，回归里逐点比过。
 ============================================================================"""

import math

try:
    import numpy as _np
except Exception:                       # GIMP 自带解释器不一定装了
    _np = None


def have_numpy():
    return _np is not None


# ---- 色彩矩阵（D65 白点） ---------------------------------------------------

_SRGB_TO_XYZ = (
    (0.4124564, 0.3575761, 0.1804375),
    (0.2126729, 0.7151522, 0.0721750),
    (0.0193339, 0.1191920, 0.9503041),
)
_XYZ_TO_SRGB = (
    (3.2404542, -1.5371385, -0.4985314),
    (-0.9692660, 1.8760108, 0.0415560),
    (0.0556434, -0.2040259, 1.0572252),
)
_D65 = (0.95047, 1.0, 1.08883)

# Lab 的参考白点就用 D65：整条链路都在 sRGB/D65 里，中间插一个 D50 再插回来
# 只会多两次矩阵乘和一次色适应误差。lab-split-curves 那边走 D50 是因为要跟
# GIMP 的 LCh 混合模式对齐，两套各自自洽就行。
_DELTA = 6.0 / 29.0
_DELTA3 = _DELTA ** 3


def _mul(m, v):
    return (m[0][0] * v[0] + m[0][1] * v[1] + m[0][2] * v[2],
            m[1][0] * v[0] + m[1][1] * v[1] + m[1][2] * v[2],
            m[2][0] * v[0] + m[2][1] * v[1] + m[2][2] * v[2])


def srgb_to_linear(c):
    if c <= 0.04045:
        return c / 12.92
    return ((c + 0.055) / 1.055) ** 2.4


def linear_to_srgb(c):
    if c <= 0.0031308:
        return c * 12.92
    return 1.055 * c ** (1.0 / 2.4) - 0.055


def _f(t):
    if t > _DELTA3:
        return t ** (1.0 / 3.0)
    return t / (3.0 * _DELTA * _DELTA) + 4.0 / 29.0


def _f_inv(t):
    if t > _DELTA:
        return t ** 3
    return 3.0 * _DELTA * _DELTA * (t - 4.0 / 29.0)


def rgb_to_lab(rgb):
    """编码 sRGB（0..1）→ (L*, a*, b*)。"""
    lin = tuple(srgb_to_linear(c) for c in rgb)
    xyz = _mul(_SRGB_TO_XYZ, lin)
    fx, fy, fz = (_f(xyz[i] / _D65[i]) for i in range(3))
    return (116.0 * fy - 16.0, 500.0 * (fx - fy), 200.0 * (fy - fz))


def lab_to_rgb(light, a, b):
    """(L*, a*, b*) → 编码 sRGB（0..1，不裁切）。"""
    fy = (light + 16.0) / 116.0
    fx, fz = fy + a / 500.0, fy - b / 200.0
    xyz = (_D65[0] * _f_inv(fx), _D65[1] * _f_inv(fy), _D65[2] * _f_inv(fz))
    return tuple(linear_to_srgb(c) for c in _mul(_XYZ_TO_SRGB, xyz))


def lab_to_srgb8(light, a, b):
    """(L*, a*, b*) → 裁到 0..255 的 sRGB 三元组。色块用这个。"""
    out = []
    for c in lab_to_rgb(light, a, b):
        out.append(int(round(min(1.0, max(0.0, c)) * 255.0)))
    return tuple(out)


def hex_to_lab(text):
    """'#RRGGBB' → (L*, a*, b*)。色名表用这个写法，比手填 Lab 不易错。"""
    s = text.lstrip('#')
    rgb = tuple(int(s[i:i + 2], 16) / 255.0 for i in (0, 2, 4))
    return rgb_to_lab(rgb)


# ---- 归一化：Lab 点 → 单位立方体 --------------------------------------------
# 三个轴各自缩放到差不多的尺度，旋转起来才不会看起来被压扁。
# L* 的 0..100 除以 50、再减 1，就落在 -1..1；a/b 的实用范围大约是
# -110..+100，同样除 110。sRGB 色域的 a* 极限 ≈ 98、b* 极限 ≈ -108。

L_SCALE = 50.0
AB_SCALE = 110.0


def norm_lab(light, a, b):
    return (a / AB_SCALE, b / AB_SCALE, (light - 50.0) / L_SCALE)


def denorm_lab(x, y, z):
    return (z * L_SCALE + 50.0, x * AB_SCALE, y * AB_SCALE)


# ---- sRGB 色域边界 ----------------------------------------------------------

_GAMUT_CORNERS = [(0.0, 0.0, 0.0), (1.0, 0.0, 0.0), (1.0, 1.0, 0.0),
                  (0.0, 1.0, 0.0), (0.0, 0.0, 1.0), (1.0, 0.0, 1.0),
                  (1.0, 1.0, 1.0), (0.0, 1.0, 1.0)]

_GAMUT_EDGES = [(0, 1), (1, 2), (2, 3), (3, 0),
                 (4, 5), (5, 6), (6, 7), (7, 4),
                 (0, 4), (1, 5), (2, 6), (3, 7)]


def gamut_edges(steps=8):
    """sRGB 色域在 Lab 里的 12 条棱，返回 [[(x,y,z), ...], ...]（已归一化）。

    每条棱要在 Lab 里细分：RGB 空间走直线，映射过来是一条弯的弧线。
    只连 8 个顶点的话，浅色那头会明显偏，看着不像色域边界。
    """
    corners = [norm_lab(*rgb_to_lab(c)) for c in _GAMUT_CORNERS]
    lines = []
    for i, j in _GAMUT_EDGES:
        p, q = _GAMUT_CORNERS[i], _GAMUT_CORNERS[j]
        seg = []
        for k in range(steps + 1):
            t = k / float(steps)
            seg.append(norm_lab(*rgb_to_lab(
                tuple(p[m] + (q[m] - p[m]) * t for m in range(3)))))
        lines.append(seg)
    return lines


def gamut_volume():
    """色度立方体的 8 个归一化顶点，线框以外的用处（比如画八个角点）。"""
    return [norm_lab(*rgb_to_lab(c)) for c in _GAMUT_CORNERS]


# ---- 投影 -------------------------------------------------------------------

def project(points, yaw, pitch, scale, cx, cy):
    """三维 Lab 点 → 屏幕坐标。

    yaw 绕 L* 轴（竖直轴）转，pitch 绕屏幕水平轴俯仰。正交投影：色域体积
    用透视投影的话，近端会撑得比远端大一圈，看上去像被拉歪的盒子 —— 参考
    图用的也是正交。

    返回 [(sx, sy, depth), ...]；depth 越大越靠近观众，画的时候按它升序。
    """
    cy_ = math.cos(yaw)
    sy_ = math.sin(yaw)
    cp = math.cos(pitch)
    sp = math.sin(pitch)
    out = []
    for x, y, z in points:
        x1 = x * cy_ + y * sy_          # 绕竖直轴
        y1 = z                          # L* 不动
        z1 = -x * sy_ + y * cy_
        up = y1 * cp - z1 * sp          # 绕水平轴：向上分量
        depth = y1 * sp + z1 * cp       # 朝观众的分量
        out.append((cx + x1 * scale, cy - up * scale, depth))
    return out


def pack(points):
    """点列 → numpy 数组（没有 numpy 就原样返回）。转一次，后面反复投影用。"""
    if _np is None or not points:
        return points
    return _np.asarray(points, dtype=_np.float32)


def pack_norm(points):
    """原始 Lab 点列 → 归一化坐标 (a, b, L)，可直接喂给 project_screen。

    别拿原始 Lab 直接投影：a* 的跨度上百，L* 只有 0..100，不归一化的话
    画出来会被撑到画布外几个屏幕（这个坑踩过一次，整幅图只剩 9 个点）。
    """
    if _np is not None and points:
        arr = _np.asarray(points, dtype=_np.float32)
        return _np.stack([arr[:, 1] / AB_SCALE,
                          arr[:, 2] / AB_SCALE,
                          (arr[:, 0] - 50.0) / L_SCALE], axis=1)
    return [norm_lab(*p) for p in points]


def gamut_center():
    """色域包围盒的中心（归一化坐标）。视图对准它，点云才不会歪到一角。"""
    pts = [p for line in gamut_edges(4) for p in line]
    lo = [min(p[i] for p in pts) for i in range(3)]
    hi = [max(p[i] for p in pts) for i in range(3)]
    return tuple((lo[i] + hi[i]) * 0.5 for i in range(3))


def cloud_center(points):
    """点云包围盒中心（归一化坐标）。视图拿它和色域中心折中，点云才不会
    缩在画面一角 —— 一张整体偏青的图，点云本来就不在 Lab 原点。"""
    if not len(points):
        return (0.0, 0.0, 0.0)
    if _np is not None and hasattr(points, "shape"):
        lo = points.min(axis=0)
        hi = points.max(axis=0)
        return tuple(float(v) for v in (lo + hi) * 0.5)
    lo = [min(p[i] for p in points) for i in range(3)]
    hi = [max(p[i] for p in points) for i in range(3)]
    return tuple((lo[i] + hi[i]) * 0.5 for i in range(3))


def shift(points, center):
    """整组点平移。numpy 数组走广播，list 走推导，两条路结果一致。"""
    if _np is not None and hasattr(points, "shape"):
        return points - _np.asarray(center, dtype=_np.float32)
    cx, cy, cz = center
    return [(p[0] - cx, p[1] - cy, p[2] - cz) for p in points]


def project_screen(points, yaw, pitch, scale, cx, cy, jitter_px=0.0):
    """投到屏幕并按深度排好序，返回 (xy, order)。

    xy    [(sx, sy), ...] 已按「远的在前」排好
    order 每个屏幕点对应的原始索引 —— 颜色要跟着一起重排，不然点会串色

    排序不能省：两万多个半透明点乱序叠加，密集区会糊成一坨死板的实心块，
    完全没有参考图里那种「云」的层次。
    """
    if _np is not None and hasattr(points, "shape"):
        return _project_screen_np(points, yaw, pitch, scale, cx, cy,
                                  jitter_px)
    proj = project(points, yaw, pitch, scale, cx, cy)
    if jitter_px:
        proj = [(x + _jit(i, 0.6180339887) * jitter_px,
                 y + _jit(i, 0.7548776662) * jitter_px, d)
                for i, (x, y, d) in enumerate(proj)]
    order = sorted(range(len(proj)), key=lambda i: proj[i][2])
    return [(proj[i][0], proj[i][1]) for i in order], order


def _jit(i, k):
    """确定性亚像素抖动，范围 -0.5..0.5。

    采样是规则网格，直接投到屏幕上会排成平行线（摩尔纹，看着像丝绸不是
    云）。用两个无理数倍数的黄金比序列把每个点推到格子里的随机位置 ——
    是确定性的，所以同一张图每帧抖动一样，拖动时不会「沸腾」。
    """
    return (i * k) % 1.0 - 0.5


def _project_screen_np(points, yaw, pitch, scale, cx, cy, jitter_px=0.0):
    c, s = math.cos(yaw), math.sin(yaw)
    cp, sp = math.cos(pitch), math.sin(pitch)
    x, y, z = points[:, 0], points[:, 1], points[:, 2]
    x1 = x * c + y * s
    z1 = -x * s + y * c
    up = z * cp - z1 * sp
    depth = z * sp + z1 * cp
    sx = cx + x1 * scale
    sy = cy - up * scale
    if jitter_px:
        n = _np.arange(sx.shape[0], dtype=_np.float32)
        sx = sx + ((n * _np.float32(0.6180339887)) % 1.0 - 0.5) * jitter_px
        sy = sy + ((n * _np.float32(0.7548776662)) % 1.0 - 0.5) * jitter_px
    order = _np.argsort(depth, kind="stable")
    xy = _np.stack([sx[order], sy[order]], axis=1).tolist()
    return xy, order.tolist()


def rotation_matrix(yaw, pitch):
    """3×3，作用在归一化 (a, b, L) 上。测试里用它对一下 project 的几何。"""
    c, s = math.cos(yaw), math.sin(yaw)
    cp, sp = math.cos(pitch), math.sin(pitch)
    m1 = ((c, s, 0.0), (-s, c, 0.0), (0.0, 0.0, 1.0))
    m2 = ((1.0, 0.0, 0.0), (0.0, cp, sp), (0.0, -sp, cp))
    return tuple(
        tuple(sum(m2[r][k] * m1[k][cc] for k in range(3)) for cc in range(3))
        for r in range(3))


# ---- 采样 -------------------------------------------------------------------

DEFAULT_POINTS = 18000


def _step_for(w, h, target):
    return max(1, int(round(math.sqrt(float(w) * h / max(1, target)))))


def sample_lab(rgba, w, h, target=DEFAULT_POINTS):
    """RGBA 字节 → (points, rgbs)，各 target 个左右，等步长抽样。

    返回的 points 是 Lab 原值（没归一化），rgbs 是 0..1 的 sRGB，
    画点的时候直接拿来上色 —— 再做一次 Lab→RGB 反算会白费时间，而且
    sRGB 内的点本来就该照原样显示。
    """
    step = _step_for(w, h, target)
    if _np is not None:
        return _sample_lab_np(rgba, w, h, step)
    return _sample_lab_py(rgba, w, h, step)


def _sample_lab_np(rgba, w, h, step):
    arr = _np.frombuffer(rgba, dtype=_np.uint8)
    arr = arr.reshape(h, w, 4)[::step, ::step, :3]
    rgb = arr.astype(_np.float32) / 255.0
    lin = _np.where(rgb <= 0.04045, rgb / 12.92,
                    ((rgb + 0.055) / 1.055) ** 2.4)
    m = _np.array(_SRGB_TO_XYZ, dtype=_np.float32)
    xyz = lin @ m.T
    white = _np.array(_D65, dtype=_np.float32)
    t = xyz / white
    tt = _np.where(t > _DELTA3, _np.cbrt(t), t / (3.0 * _DELTA * _DELTA)
                   + 4.0 / 29.0)
    fx, fy, fz = tt[..., 0], tt[..., 1], tt[..., 2]
    lab = _np.stack([116.0 * fy - 16.0,
                     500.0 * (fx - fy),
                     200.0 * (fy - fz)], axis=-1)
    pts = lab.reshape(-1, 3).tolist()
    cols = rgb.reshape(-1, 3).tolist()
    return pts, cols


def _sample_lab_py(rgba, w, h, step):
    pts = []
    cols = []
    n = len(rgba)
    for y in range(0, h, step):
        base = y * w
        for x in range(0, w, step):
            i = (base + x) * 4
            if i + 2 >= n:
                continue
            r, g, b = rgba[i] / 255.0, rgba[i + 1] / 255.0, rgba[i + 2] / 255.0
            pts.append(rgb_to_lab((r, g, b)))
            cols.append((r, g, b))
    return pts, cols


# ---- k-means ----------------------------------------------------------------
# 只在 Lab 里分，不在 RGB 里分：RGB 分出来的「一堆深绿」和「一堆黑」看起来
# 差不多，Lab 里明度和色度是分开的，分的团更接近人眼认的「几种颜色」。

def kmeans(points, k, iters=12, seed=7, max_fit=4000):
    """返回 [(L*, a*, b*, 占比), ...]，按占比从大到小。

    k-means 的初始化用「最远点」策略：先取离重心最远的点，之后每次取离
    已选中心最远的点。比随机初始化稳，且不需要随机数 —— 同一张图跑两次
    结果一致，回归才比得动。
    """
    if not points:
        return []
    k = max(1, min(int(k), len(points)))
    fit = points if len(points) <= max_fit else points[::max(1, len(points)
                                                           // max_fit)]
    centers = _seed_centers(fit, k)
    for _ in range(iters):
        groups = _assign(fit, centers)
        moved = []
        for idx in range(len(centers)):
            acc = [0.0, 0.0, 0.0]
            cnt = 0
            for p, g in zip(fit, groups):
                if g == idx:
                    acc[0] += p[0]
                    acc[1] += p[1]
                    acc[2] += p[2]
                    cnt += 1
            moved.append(tuple(v / cnt for v in acc) if cnt
                         else centers[idx])
        if _close(moved, centers):
            centers = moved
            break
        centers = moved

    # 全量点只分配一次：占比要按真实像素算，不能拿抽样点糊弄
    groups = _assign(points, centers)
    counts = [0] * len(centers)
    for g in groups:
        counts[g] += 1
    total = float(sum(counts)) or 1.0
    out = [(c[0], c[1], c[2], counts[i] / total)
           for i, c in enumerate(centers) if counts[i]]
    out.sort(key=lambda r: -r[3])
    return out


def _seed_centers(points, k):
    n = len(points)
    mean = tuple(sum(p[i] for p in points) / n for i in range(3))
    first = max(range(n), key=lambda i: _d2(points[i], mean))
    centers = [points[first]]
    dist = [_d2(p, centers[0]) for p in points]
    while len(centers) < k:
        best = max(range(n), key=lambda i: dist[i])
        if dist[best] <= 1e-9:
            break
        centers.append(points[best])
        for i in range(n):
            d = _d2(points[i], centers[-1])
            if d < dist[i]:
                dist[i] = d
    return centers


def _assign(points, centers):
    out = []
    for p in points:
        best = 0
        bd = None
        for i, c in enumerate(centers):
            d = _d2(p, c)
            if bd is None or d < bd:
                bd = d
                best = i
        out.append(best)
    return out


def _d2(p, q):
    dx, dy, dz = p[0] - q[0], p[1] - q[1], p[2] - q[2]
    return dx * dx + dy * dy + dz * dz


def _close(a, b, tol=1e-6):
    return all(all(abs(a[i][j] - b[i][j]) < tol for j in range(3))
               for i in range(len(a)))


# ---- 色名 -------------------------------------------------------------------
# 起名比聚类难：距离上最近的色名，读起来常常很怪（一堆橙色被叫成「赭石」
# 无所谓，但「十月金秋」这种文学名一多就露怯）。所以这里只用公认的颜色名，
# 中文按常用译名，够用且不会出错。要加自己的色名，往这张表里塞一行即可。

NAMES = [
    ("墨黑", "#121212"), ("炭灰", "#36454F"), ("石板灰", "#708090"),
    ("银灰", "#C0C0C0"), ("雪白", "#FAFAFA"), ("米白", "#F5F5DC"),
    ("象牙", "#FFFFF0"), ("奶油", "#FFFDD0"), ("麦色", "#F5DEB3"),
    ("沙棕", "#DEB887"), ("驼色", "#C19A6B"), ("卡其", "#C3B091"),
    ("赭石", "#A0522D"), ("鞍棕", "#8B4513"), ("栗棕", "#6B3E26"),
    ("咖啡", "#4B3621"), ("珊瑚", "#FF7F50"), ("番茄", "#FF6347"),
    ("朱红", "#E34234"), ("绯红", "#DC143C"), ("砖红", "#B22222"),
    ("酒红", "#722F37"), ("胭脂", "#9E1B32"), ("桃粉", "#FFB7C5"),
    ("藕粉", "#E8C4C4"), ("玫红", "#C71585"), ("洋红", "#FF00FF"),
    ("橙黄", "#FFA500"), ("琥珀", "#FFBF00"), ("金黄", "#FFD700"),
    ("芥末", "#C9A227"), ("柠檬", "#FFF44F"), ("香槟", "#F7E7CE"),
    ("橄榄", "#808000"), ("苔绿", "#6B8E23"), ("草绿", "#7CFC00"),
    ("嫩绿", "#98FB98"), ("森林绿", "#228B22"), ("翡翠", "#2ECC71"),
    ("海绿", "#2E8B57"), ("青绿", "#00A86B"), ("碧绿", "#00C9A7"),
    ("孔雀蓝", "#00827F"), ("湖蓝", "#00A5B5"), ("青蓝", "#008B8B"),
    ("天蓝", "#87CEEB"), ("道奇蓝", "#1E90FF"), ("宝蓝", "#0F52BA"),
    ("藏青", "#000080"), ("午夜蓝", "#191970"), ("钢蓝", "#4682B4"),
    ("雾蓝", "#B0C4DE"), ("靛青", "#4B0082"), ("紫罗兰", "#8F00FF"),
    ("紫", "#800080"), ("薰衣草", "#B57EDC"), ("藕荷", "#C9A7C7"),
    # 粉彩一档。上半张表是按「饱和色」配的，浅色一律落到「奶油 / 麦色」
    # 最邻近，于是浅绿叫奶油、浅紫叫雾蓝 —— 色板一看就错。补几个浅色名，
    # 最近邻自然会挑走它们。
    ("薄荷", "#A8E6CF"), ("樱粉", "#F7C6D0"), ("鹅黄", "#F2E6A8"),
    ("奶绿", "#CFE3B8"), ("淡紫", "#D6C6E6"), ("天青", "#A9D6E5"),
    ("豆沙", "#C68B8B"), ("灰蓝", "#9FB2C2"), ("杏色", "#F0C9A4"),
    ("藕色", "#E3D0C8"), ("竹青", "#B7CDB0"), ("雪青", "#C9CBE8"),
]

_NAME_LAB = None


def _name_table():
    global _NAME_LAB
    if _NAME_LAB is None:
        _NAME_LAB = [(n, hex_to_lab(h)) for n, h in NAMES]
    return _NAME_LAB


def name_candidates(light, a, b, limit=None):
    """按距离排好序的中文色名候选，最近的在前。

    只取第一个就是 nearest_name。多列几个是为了在同一个面板里排掉重名：
    一张图的暗部被切成两簇时，两簇都会落在「炭灰」上，标签里并排两个同样
    的名字，看图的人分不清哪个是哪个。
    """
    items = []
    for name, q in _name_table():
        d = ((light - q[0]) * 1.4) ** 2 + (a - q[1]) ** 2 + (b - q[2]) ** 2
        items.append((d, name))
    items.sort()
    names = [n for _, n in items]
    return names if limit is None else names[:limit]


def nearest_name(light, a, b):
    """Lab → 最接近的中文色名。明度差给 1.4 倍权重：把「暗红」叫成「红」
    比把「暗红」叫成「深棕」更可接受，明度先对齐读起来才不别扭。"""
    candidates = name_candidates(light, a, b, 1)
    return candidates[0] if candidates else "?"


def palette(points, k=6, iters=12):
    """一步到位：点云 → [{name, lab, srgb, share}, ...]，按占比降序。

    名字按顺序占位，后面的簇避开已用过的名字：图例靠名字区分色块，两个都
    叫「炭灰」等于没标。色名表有几十条、簇最多 10 个，退到次近的够用。
    """
    out = []
    used = set()
    for light, a, b, share in kmeans(points, k, iters=iters):
        name = "?"
        for cand in name_candidates(light, a, b):
            if cand not in used:
                name = cand
                break
        used.add(name)
        out.append({
            "name": name,
            "lab": (light, a, b),
            "srgb": lab_to_srgb8(light, a, b),
            "share": share,
        })
    return out
