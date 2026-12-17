#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""===========================================================================
 SuperMrWang · 环形色板 / Ring Palette
 ---------------------------------------------------------------------------
 一个常驻的色相环。环上每一处都是一个颜色：角度是色相，半径是彩度。
 在环上点一下，就取到那个颜色当基色；它顺手铺出一整套同气质的颜色
 （马卡龙 / 莫兰迪 / 单色 / 类似色 / 三角色），并且把这套颜色再摆回环上
 —— 于是你看到的点，就是这套颜色各自的「色相 + 彩度」。

 旋转就是换一整套色系
           按住环拖，整套点绕环滑动，色相一起 +Δ，颜色实时重算。因为色相
           本来就是环形的（350° 和 10° 是邻居），旋转不产生任何边界情况。

 三根轴各就各位
           环只有两维（角度 = 色相、半径 = 彩度），「整套颜色」还剩明度、
           饱和度两轴。以前这两轴只有滚轮（饱和度还得按住 Shift），藏得深、
           也看不见当前值。现在环下面是两根滑块：**明度**（±，0 = 这套色系
           本来的明度）和**饱和度**（×，1.00 = 原样）。滑块与滚轮写的是同一
           份 state，所以滚一下滑块会跟着动，反之亦然。

 为什么环的半径是「相对彩度」
           sRGB 在黄方向能到 C*≈100，在蓝方向只有 60。直接用 C* 当半径，
           同一个半径在黄区撞出色域、在蓝区又不够艳。用 C* ÷ 该 (L*,h) 的
           最大 C*，外圈恒等于「这条色相线的边界」，于是「点落在哪」和
           「它有多艳」永远是同一件事，点也永远不会滑出环外。

 环面是缓存出来的
           180 段 × 径向三段渐变的贴图，按 (尺寸, 明度) 缓存。拖动旋转时
           环一格都不重画，只重画点 —— 这是拖动顺滑的全部原因。
 ============================================================================"""

import math
import os
import sys as _sys
import time

import gi

gi.require_version('Gimp', '3.0')
gi.require_version('Gegl', '0.4')
from gi.repository import Gimp, GObject, GLib, Gegl   # noqa: E402

_HERE = os.path.dirname(os.path.abspath(__file__))
for _cand in (os.path.join(_HERE, '..', '_shared'),
              os.path.join(_HERE, '_shared')):
    _cand = os.path.normpath(_cand)
    if os.path.isdir(_cand) and _cand not in _sys.path:
        _sys.path.insert(0, _cand)

import ring_math as RM                               # noqa: E402
import palette_math as PM                            # noqa: E402
import lb_style as ST                                # noqa: E402
from lb_i18n import _                                # noqa: E402


PROC = 'lb-plugin-ring-palette'

RING_SIZE = 404         # 环画布的边长
RING_LIGHT = 62.0       # 环面的显示明度。**别跟着色系走**：马卡龙平均 L*≈80，
                        # 那个明度下 sRGB 能给的彩度只剩一半，环会淡成一张
                        # 粉彩饼，看不出「色相环」。环是色相 / 彩度的地图，
                        # 用中明度最艳；色系自己要多亮是另一回事。
RING_STEPS = 144        # 环面采样段数：144 段 = 2.5° 一段
PAD = 16                # 画布内边距
DOT = 5.2               # 色系点半径
SQUARE = 60             # 底部方块边长（会按宽度微调）
SQ_GAP = 5
COLS = 6                # 方块条列数
LIGHT_STEP = 3.0        # 滚轮 / 方向键一下改多少 L*
CHROMA_STEP = 1.07      # Shift+滚轮一下乘多少
LIGHT_MIN, LIGHT_MAX = -34.0, 22.0      # 明度滑块的行程（= 以前滚轮的夹取范围）
CHROMA_MIN, CHROMA_MAX = 0.45, 1.70     # 饱和度滑块的行程（同上）
DRAG_SLOP = 4.0         # 超过这个位移才算「拖动旋转」，否则算「点选」

# 非交互烘焙用的尺寸
BAKE_CELL = 76
BAKE_GAP = 6
BAKE_BG = (26, 28, 32)

_FONT = 'Microsoft YaHei'

# 环贴图缓存：key = (尺寸, r_in, r_out, 明度) → cairo surface
_RING_CACHE = {}

# 单例
_PANEL = {'win': None, 'loop': None, 'closed_at': 0.0}

# 窗口刚关掉这段时间内又被调起，判定为「关闭前一秒排队进来的那次点击」
STALE_AFTER_CLOSE = 0.5


# ---- 小工具 -----------------------------------------------------------------

def _round_rect(cr, x, y, w, h, r):
    r = min(r, w * 0.5, h * 0.5)
    cr.new_sub_path()
    cr.arc(x + w - r, y + r, r, -1.5707963, 0)
    cr.arc(x + w - r, y + h - r, r, 0, 1.5707963)
    cr.arc(x + r, y + h - r, r, 1.5707963, 3.1415926)
    cr.arc(x + r, y + r, r, 3.1415926, 4.7123890)
    cr.close_path()


def _rgb01(rgb):
    return (rgb[0] / 255.0, rgb[1] / 255.0, rgb[2] / 255.0)


def _text(cr, text, x, y, size=11.0, rgb=(1, 1, 1), alpha=1.0, centre=True):
    cr.select_font_face(_FONT, 0, 0)
    cr.set_font_size(size)
    ext = cr.text_extents(text)
    px = x - ext.width * 0.5 - ext.x_bearing if centre else x
    py = y + ext.height * 0.5
    cr.set_source_rgba(0, 0, 0, 0.55 * alpha)
    cr.set_line_width(max(1.2, size * 0.16))
    cr.move_to(px, py)
    cr.text_path(text)
    cr.stroke()
    cr.set_source_rgba(rgb[0], rgb[1], rgb[2], alpha)
    cr.move_to(px, py)
    cr.show_text(text)
    return ext


def swatch_layout(count, width, gap=SQ_GAP, cols=COLS):
    """底部方块条：给定总宽，算出 (列, 行, 每格边长)。"""
    n = int(max(2, count))
    cols = max(1, min(int(cols), n))
    cell = (float(width) - gap * (cols - 1)) / cols
    rows = int(math.ceil(n / float(cols)))
    return cols, rows, cell


def swatch_size(count, width=RING_SIZE):
    cols, rows, cell = swatch_layout(count, width)
    return (int(width),
            int(round(rows * cell + max(0, rows - 1) * SQ_GAP)))


# ---- 绘制：环面 -------------------------------------------------------------

def _sector(cr, cx, cy, r_in, r_out, a0, a1):
    """扇形环带路径。角度用数学角（逆时针为正），cairo 的 y 向下，故取负。"""
    cr.new_sub_path()
    cr.arc(cx, cy, r_out, -math.radians(a1), -math.radians(a0))
    cr.arc_negative(cx, cy, r_in, -math.radians(a0), -math.radians(a1))
    cr.close_path()


def ring_surface(geo, light, steps=RING_STEPS):
    """环面贴图。按 (尺寸, 几何, 明度) 缓存 —— 拖动旋转时一次都不重建。"""
    import cairo

    key = (int(round(geo['size'])), round(geo['r_in'], 2),
           round(geo['r_out'], 2), round(float(light), 2), steps)
    hit = _RING_CACHE.get(key)
    if hit is not None:
        return hit

    size = int(round(geo['size']))
    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, size, size)
    cr = cairo.Context(surf)
    cr.set_source_rgba(0, 0, 0, 0)
    cr.paint()

    cx, cy = geo['cx'], geo['cy']
    r_in, r_out = geo['r_in'], geo['r_out']

    # 先铺一圈暗底，露在扇区之外的那 1.5px 就是环的轮廓线
    _sector(cr, cx, cy, r_in - 1.8, r_out + 1.8, 0.0, 360.0)
    cr.set_source_rgba(0.05, 0.06, 0.08, 1.0)
    cr.fill()

    for a0, a1, cols in RM.ring_bands(light, steps):
        # 每段两端各多画 0.25°，否则抗锯齿会在缝里渗出底色，环上出现
        # 一圈细密的放射状白线（拖动时最明显）
        _sector(cr, cx, cy, r_in, r_out, a0 - 0.25, a1 + 0.25)
        grad = cairo.RadialGradient(cx, cy, r_in, cx, cy, r_out)
        for p, c in zip(RM.RING_STOPS, cols):
            grad.add_color_stop_rgb(p, *_rgb01(c))
        cr.set_source(grad)
        cr.fill()

    # 内外各压一道细边：环带贴在深色背景上，没有边会显得「发毛」
    _sector(cr, cx, cy, r_out - 0.9, r_out + 0.9, 0.0, 360.0)
    cr.set_source_rgba(0.0, 0.0, 0.0, 0.55)
    cr.fill()
    _sector(cr, cx, cy, r_in - 0.9, r_in + 0.9, 0.0, 360.0)
    cr.set_source_rgba(0.0, 0.0, 0.0, 0.55)
    cr.fill()

    _RING_CACHE[key] = surf
    return surf


def draw_centre(cr, geo, base_rgb, base_name=''):
    """中心那块「当前基色」圆。单独画 —— 换基色不该让整张环贴图重建。"""
    cx, cy = geo['cx'], geo['cy']
    r_in = geo['r_in']

    cr.set_source_rgba(0.075, 0.08, 0.10, 1.0)
    cr.arc(cx, cy, r_in - 2.4, 0, 2 * math.pi)
    cr.fill()

    r = r_in * 0.60
    cr.set_source_rgb(*_rgb01(base_rgb))
    cr.arc(cx, cy, r, 0, 2 * math.pi)
    cr.fill()
    cr.set_source_rgba(0.0, 0.0, 0.0, 0.35)
    cr.set_line_width(1.4)
    cr.arc(cx, cy, r, 0, 2 * math.pi)
    cr.stroke()

    # 圆心对比度：亮色上用深字，暗色上用白字，否则文字直接糊进色块
    l = PM.lch_of(base_rgb)[0]
    ink = (0.10, 0.11, 0.13) if l > 58 else (0.96, 0.97, 1.0)
    _text(cr, PM.hex_of(base_rgb), cx, cy - 5, 12.0, ink, 0.95)
    if base_name:
        _text(cr, base_name, cx, cy + 10, 10.0, ink, 0.78)


def draw_points(cr, family, geo, hover=-1, chosen=-1, dot=DOT):
    """色系点。先算位置再画，位置和颜色出自同一组 (hue, radius)。"""
    for item in family:
        x, y = RM.screen_of(item.get('draw_hue', item['hue']),
                            item.get('draw_radius', item['radius']), geo)
        big = item['index'] in (hover, chosen)
        r = dot * (1.32 if big else 1.0)
        # 描边色跟着点的亮度走：淡色点（马卡龙全在这一档）用深边，
        # 深色点用白边。反过来做的话，浅点会被白边糊成一个「白圈」——
        # 一眼看过去是 12 个小白点，而不是 12 个颜色。
        light_dot = item['lch'][0] > 66.0
        cr.arc(x, y, r, 0, 2 * math.pi)
        cr.set_source_rgb(*_rgb01(item['rgb']))
        cr.fill()
        cr.arc(x, y, r, 0, 2 * math.pi)
        if light_dot:
            cr.set_source_rgba(0.0, 0.0, 0.0, 0.42 if big else 0.30)
        else:
            cr.set_source_rgba(1.0, 1.0, 1.0, 0.92 if big else 0.72)
        cr.set_line_width(1.7 if big else 1.2)
        cr.stroke()
        if item['index'] == chosen:
            cr.arc(x, y, r + 4.2, 0, 2 * math.pi)
            cr.set_source_rgba(1, 1, 1, 0.85)
            cr.set_line_width(1.2)
            cr.stroke()


def draw_swatches(cr, family, x0, y0, width, hover=-1, chosen=-1):
    """底部那一排小方块 —— 真正拿来点的取色点。返回每格的矩形，供命中测试。"""
    cols, rows, cell = swatch_layout(len(family), width)
    boxes = []
    for item in family:
        c = item['index'] % cols
        r = item['index'] // cols
        x = x0 + c * (cell + SQ_GAP)
        y = y0 + r * (cell + SQ_GAP)
        boxes.append((x, y, cell, cell))

        _round_rect(cr, x, y, cell, cell, 5.0)
        cr.set_source_rgb(*_rgb01(item['rgb']))
        cr.fill()
        _round_rect(cr, x + 0.5, y + 0.5, cell - 1.0, cell - 1.0, 4.5)
        cr.set_source_rgba(0.0, 0.0, 0.0, 0.14)
        cr.set_line_width(1.0)
        cr.stroke()

        if item['index'] in (hover, chosen):
            big = item['index'] == chosen
            _round_rect(cr, x + 1.0, y + 1.0, cell - 2.0, cell - 2.0, 4.5)
            cr.set_source_rgba(1, 1, 1, 0.96 if big else 0.55)
            cr.set_line_width(2.4 if big else 1.6)
            cr.stroke()
    return boxes, cols, rows, cell


# ---- 绘制：整幅（离屏预览 / 探针用） ----------------------------------------

def scene_size(count=RM.DEFAULT_COUNT, ring=RING_SIZE):
    """整幅画布尺寸：上面一个环，下面一条方块。窗口和离屏共用。"""
    _w, h = swatch_size(count, ring)
    return (int(ring), int(ring + h + 12))


def render_scene(cr, family, base_rgb, base_name='', count=None,
                 ring=RING_SIZE, hover=-1, chosen=-1, light=None,
                 bg=(0.075, 0.08, 0.10)):
    """把「环 + 点 + 方块条」整幅画到 cr。窗口和预览都走这一个函数 ——
    color-scope 那次预览好好的、真窗口空白，就是两边各画了一套。"""
    count = count or len(family)
    light = RING_LIGHT if light is None else light
    geo = RM.geometry(ring, pad=PAD)
    total_w, total_h = scene_size(count, ring)

    cr.set_source_rgb(*bg)
    cr.rectangle(0, 0, total_w, total_h)
    cr.fill()

    cr.set_source_surface(ring_surface(geo, light), 0, 0)
    cr.paint()
    draw_centre(cr, geo, base_rgb, base_name)
    draw_points(cr, family, geo, hover=hover, chosen=chosen)

    y0 = ring + 12
    draw_swatches(cr, family, 0, y0, ring, hover=hover, chosen=chosen)
    return total_w, total_h


def render_png(path, base_rgb, mode='macaron', count=RM.DEFAULT_COUNT,
               rot=0.0, chroma=1.0, light_shift=0.0, light=None,
               hover=-1, chosen=-1):
    """离屏出图。给文档、给检查脚本，也给「不想开 GIMP 就想看看」的时候。"""
    import cairo

    family = RM.build(base_rgb, mode, count, rot, chroma, light_shift)
    if light is None:
        light = RING_LIGHT + float(light_shift or 0.0)
    w, h = scene_size(count)
    surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, w, h)
    cr = cairo.Context(surface)
    render_scene(cr, family, base_rgb, PM.colour_name(base_rgb),
                 count=count, hover=hover, chosen=chosen, light=light)
    surface.write_to_png(path)
    return path, family


# ---- 行为 -------------------------------------------------------------------

def _pdb(name, **props):
    proc = Gimp.get_pdb().lookup_procedure(name)
    if proc is None:
        return None
    cfg = proc.create_config()
    for k, v in props.items():
        cfg.set_property(k, v)
    return proc.run(cfg)


def set_context_colour(rgb8_tuple, which='fg'):
    """把颜色塞进 GIMP 的上下文。返回 True 表示成功。"""
    colour = Gegl.Color.new(PM.gimp_colour(rgb8_tuple))
    if which == 'bg':
        try:
            Gimp.context_set_background(colour)
            return True
        except Exception:
            return _pdb('gimp-context-set-background', color=colour) is not None
    Gimp.context_set_foreground(colour)
    return True


def colour_rgb8(colour):
    """Gegl.Color → 8 位 sRGB。

    **必须用 get_rgba_with_space()，不能用 get_rgba()。** 同一个颜色对象，
    `Gegl.Color.new('#C2410C')` 的 get_rgba() 返回的是线性光坐标，乘 255
    会得到一张暗红，整套色系跟着跑偏。get_rgba_with_space() 才回到 sRGB。
    """
    try:
        rgba = colour.get_rgba_with_space()
    except Exception:
        rgba = colour.get_rgba()
    return (int(round(rgba.red * 255.0)),
            int(round(rgba.green * 255.0)),
            int(round(rgba.blue * 255.0)))


def current_foreground_rgb8():
    return colour_rgb8(Gimp.context_get_foreground())


def save_gimp_palette(family, label='Ring Palette'):
    """存成 GIMP 色板（本次会话可见）。GIMP 3 没有公开的 palette-save PDB。"""
    name = '%s %s' % (label, time.strftime('%H%M%S'))
    res = _pdb('gimp-palette-new', name=name)
    palette = None
    if isinstance(res, tuple) and len(res) > 1:
        vals = res[1]
        if isinstance(vals, (list, tuple)) and vals:
            palette = vals[0]
    if palette is None:
        return None
    for item in family:
        _pdb('gimp-palette-add-entry', palette=palette,
             entry_name='%s %s' % (item['hex'], item['name']),
             color=Gegl.Color.new(PM.gimp_colour(item['rgb'])))
    _pdb('gimp-palette-set-columns', palette=palette, columns=COLS)
    return name


def bake_layer(image, family, cell=BAKE_CELL, gap=BAKE_GAP, bg=BAKE_BG,
               light=None, base_rgb=None):
    """非交互模式：直接把「方块条」写成一张图层（每格 cell 像素）。

    不烘环面 —— 环是交互的一部分（要看点落在哪、要拖），烘焙成静态图
    只能当壁纸；方块条才是「这套颜色是什么」的干净答案，也方便逐像素比对。
    """
    color = base_rgb or family[0]['rgb']
    light = RING_LIGHT if light is None else light
    n = len(family)
    cols = max(1, min(COLS, n))
    rows = int(math.ceil(n / float(cols)))
    w = cols * cell + max(0, cols - 1) * gap
    h = rows * cell + max(0, rows - 1) * gap
    layer = Gimp.Layer.new(image, _("环形色板"), w, h,
                           Gimp.ImageType.RGBA_IMAGE, 100.0,
                           Gimp.LayerMode.NORMAL)
    image.insert_layer(layer, None, 0)

    data = bytearray([bg[0], bg[1], bg[2], 255] * (w * h))
    for item in family:
        c = item['index'] % COLS
        r = item['index'] // COLS
        x0 = c * (cell + gap)
        y0 = r * (cell + gap)
        pr, pg, pb = item['rgb']
        row = bytes([pr, pg, pb, 255]) * cell
        for y in range(y0, y0 + cell):
            start = (y * w + x0) * 4
            data[start:start + cell * 4] = row

    buf = layer.get_buffer()
    buf.set(Gegl.Rectangle.new(0, 0, w, h), "R'G'B'A u8", bytes(data))
    buf.flush()
    return layer



# ---- 面板 -------------------------------------------------------------------

def build_panel(base_rgb, mode='macaron', count=None):
    """建一个非模态窗口。调用方负责 show_all() 并持有引用。"""
    gi.require_version('Gtk', '3.0')
    gi.require_version('Gdk', '3.0')
    from gi.repository import Gtk, Gdk

    mode = mode if mode in RM.MODES else 'macaron'
    count = int(count or RM.DEFAULT_COUNT)
    if count not in RM.COUNTS:
        count = min(RM.COUNTS, key=lambda n: abs(n - count))

    state = {
        'base': tuple(base_rgb),
        'mode': mode,
        'count': count,
        'rot': 0.0,
        'chroma': 1.0,
        'light_shift': 0.0,
        'family': [],
        'hover': -1,        # 环上的点
        'hover_sq': -1,     # 方块条
        'chosen': -1,
        'drag': None,
        'guard': False,
        'toast_id': 0,
    }
    state['family'] = RM.build(state['base'], mode, count)

    ST.install_css()
    win = Gtk.Window.new(Gtk.WindowType.TOPLEVEL)
    win.set_title(_("环形色板"))
    win.set_border_width(12)
    win.set_resizable(False)
    win.get_style_context().add_class('lb-dialog')

    root = ST.card(8)
    win.add(root)

    root.pack_start(ST.header("RING", _("环形色板"),
                              _("基色 · 模式 · 明度 / 饱和度")),
                    False, False, 0)

    # -- 基色行 ------------------------------------------------------------
    top = Gtk.Box.new(Gtk.Orientation.HORIZONTAL, 8)
    root.pack_start(top, False, False, 0)

    picker = Gtk.ColorButton.new()
    picker.set_use_alpha(False)
    picker.set_size_request(46, 30)
    top.pack_start(picker, False, False, 0)

    base_label = Gtk.Label.new('')
    base_label.set_xalign(0.0)
    top.pack_start(base_label, True, True, 0)

    reset = Gtk.Button.new_with_label(_("复位"))
    reset.set_tooltip_text(_("旋转角、浓淡、明度全部归零。"))
    top.pack_end(reset, False, False, 0)

    take = Gtk.Button.new_with_label(_("取前景色"))
    take.set_tooltip_text(_("把 GIMP 当前前景色取回来当基色。"))
    top.pack_end(take, False, False, 0)

    # -- 模式行 ------------------------------------------------------------
    row2 = Gtk.Box.new(Gtk.Orientation.HORIZONTAL, 8)
    root.pack_start(row2, False, False, 0)

    mode_box = Gtk.ComboBoxText.new()
    for key in RM.MODES:
        mode_box.append(key, _(RM.MODE_LABELS[key]))
    row2.pack_start(mode_box, True, True, 0)

    count_box = Gtk.ComboBoxText.new()
    for n in RM.COUNTS:
        count_box.append(str(n), _("%d 色") % n)
    count_box.set_size_request(96, -1)
    row2.pack_start(count_box, False, False, 0)

    save_btn = Gtk.Button.new_with_label(_("存为色板"))
    save_btn.set_tooltip_text(_("把这套颜色存成 GIMP 色板，本次会话可见。"))
    row2.pack_end(save_btn, False, False, 0)

    # -- 明度 / 饱和度行 ---------------------------------------------------
    # 环只管色相（角度）；「整套颜色」还有另外两轴。以前明度、饱和度只有滚轮
    # （饱和度还得按住 Shift），藏得深、也看不见当前值。两个滑块把它们摆到
    # 明面上：位置即状态，拖到哪算到哪；滚轮照旧，两边互相同步。
    # 各占一行而不是并排：并排时两个数值挤在中间，"0" 紧贴「饱和」两个字，
    # 一眼读不出哪个数属于哪根滑杆。
    def _slider_row(caption, lo, hi, step, fmt, tip):
        row = Gtk.Box.new(Gtk.Orientation.HORIZONTAL, 8)
        root.pack_start(row, False, False, 0)
        cap = Gtk.Label.new(caption)
        cap.set_size_request(34, -1)
        cap.set_xalign(0.0)
        row.pack_start(cap, False, False, 0)
        scale = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL,
                                         lo, hi, step)
        scale.set_draw_value(True)
        scale.set_value_pos(Gtk.PositionType.RIGHT)
        scale.set_digits(0 if step >= 1.0 else 2)
        scale.connect('format-value', lambda sc, v, f=fmt: f % v)
        scale.set_tooltip_text(tip)
        row.pack_start(scale, True, True, 0)
        return scale

    light_scale = _slider_row(
        _("明度"), LIGHT_MIN, LIGHT_MAX, 1.0, "%+.0f",
        _("整套颜色的明度：往右更亮、往左更暗（0 = 这套色系本来的明度）。"
          "环面跟着一起变 —— 环是色相/彩度的地图，明度换了地图也换。"
          "注意明度越高，sRGB 能给出的彩度越少，拖到最右会发白。"))

    sat_scale = _slider_row(
        _("饱和"), CHROMA_MIN, CHROMA_MAX, 0.01, "×%.2f",
        _("整套颜色的彩度：小于 1 更灰，大于 1 更艳。到色域边界就上不去了 —— "
          "色相不变，只是能给出多少彩度会随明度变。"))

    # -- 环 ----------------------------------------------------------------
    ring_area = Gtk.DrawingArea.new()
    ring_area.add_events(Gdk.EventMask.BUTTON_PRESS_MASK |
                         Gdk.EventMask.BUTTON_RELEASE_MASK |
                         Gdk.EventMask.POINTER_MOTION_MASK |
                         Gdk.EventMask.LEAVE_NOTIFY_MASK |
                         Gdk.EventMask.SCROLL_MASK)
    ring_area.set_size_request(RING_SIZE, RING_SIZE)
    root.pack_start(ring_area, False, False, 0)

    # -- 方块条 ------------------------------------------------------------
    sw_area = Gtk.DrawingArea.new()
    sw_area.add_events(Gdk.EventMask.BUTTON_PRESS_MASK |
                       Gdk.EventMask.POINTER_MOTION_MASK |
                       Gdk.EventMask.LEAVE_NOTIFY_MASK)
    root.pack_start(sw_area, False, False, 0)

    status = Gtk.Label.new('')
    status.set_xalign(0.0)
    status.set_ellipsize(3)
    status.set_width_chars(46)
    root.pack_start(status, False, False, 0)

    toast = Gtk.Label.new('')
    toast.set_xalign(0.0)
    toast.set_ellipsize(3)
    toast.set_width_chars(46)
    root.pack_start(toast, False, False, 0)

    hint = Gtk.Label.new(
        _("环上单击取基色 · 按住拖动旋转整套色系（环管色相）\n"
          "滑块：明度 / 饱和度 · 滚轮同样可用（Shift+滚轮 = 饱和度）\n"
          "方块：左键前景色 · 右键背景色 · Shift+左键复制色值"))
    hint.set_xalign(0.0)
    hint.set_line_wrap(True)
    hint.set_max_width_chars(50)
    root.pack_start(hint, False, False, 0)

    geo = RM.geometry(RING_SIZE, pad=PAD)

    # -- 逻辑 --------------------------------------------------------------
    def ring_light():
        return RING_LIGHT + state['light_shift']

    def show_toast(text, seconds=2.2):
        if state['toast_id']:
            GLib.source_remove(state['toast_id'])
            state['toast_id'] = 0
        toast.set_text(text)

        def clear():
            toast.set_text('')
            state['toast_id'] = 0
            return False

        state['toast_id'] = GLib.timeout_add(int(seconds * 1000), clear)

    def refresh_status():
        idx = state['hover']
        if idx < 0:
            idx = state['hover_sq']
        if idx < 0:
            idx = state['chosen']
        if 0 <= idx < len(state['family']):
            status.set_text(RM.summary(state['family'][idx]))
            return
        status.set_text(_("基色 %s %s · %d 色 · 旋转 %+.0f°") % (
            PM.hex_of(state['base']), PM.colour_name(state['base']),
            len(state['family']), state['rot'] % 360.0))

    def relayout():
        _w, sh = swatch_size(len(state['family']), RING_SIZE)
        sw_area.set_size_request(RING_SIZE, int(round(sh)))
        ring_area.queue_draw()
        sw_area.queue_draw()
        try:
            win.resize(1, 1)      # resizable=False 时靠这一下重算自然尺寸
        except Exception:
            pass

    def sync_sliders():
        """把 state 里的值写回滑块。滚轮 / 复位 / 换色系都会走到这里。"""
        state['guard'] = True
        light_scale.set_value(state['light_shift'])
        sat_scale.set_value(state['chroma'])
        state['guard'] = False

    def rebuild(reset_rot=False):
        if reset_rot:
            state['rot'] = 0.0
        before = len(state['family'])
        state['family'] = RM.build(
            state['base'], state['mode'], state['count'],
            rot=state['rot'], chroma=state['chroma'],
            light_shift=state['light_shift'])
        state['chosen'] = -1
        # 拖滑块时色数没变、窗口尺寸也不会变，这时候还调 relayout() 会
        # 一遍遍 win.resize(1, 1) 重算自然尺寸，拖动会抖。只在真的换数量时重排。
        if len(state['family']) != before:
            relayout()
        else:
            ring_area.queue_draw()
            sw_area.queue_draw()
        sync_sliders()
        refresh_status()

    def set_base(rgb, quiet=False):
        state['base'] = tuple(rgb)
        state['guard'] = True
        picker.set_rgba(Gdk.RGBA(red=rgb[0] / 255.0, green=rgb[1] / 255.0,
                                 blue=rgb[2] / 255.0, alpha=1.0))
        state['guard'] = False
        base_label.set_text('%s   %s' % (PM.hex_of(rgb), PM.colour_name(rgb)))
        if not quiet:
            rebuild(reset_rot=True)

    def hit_swatch(x, y):
        cols, _rows, cell = swatch_layout(len(state['family']), RING_SIZE)
        for item in state['family']:
            c = item['index'] % cols
            r = item['index'] // cols
            x0 = c * (cell + SQ_GAP)
            y0 = r * (cell + SQ_GAP)
            if x0 <= x < x0 + cell and y0 <= y < y0 + cell:
                return item['index']
        return -1

    # -- 绘制 --------------------------------------------------------------
    def on_draw_ring(_area, cr):
        # 深色圆角卡片：色相环放在浅灰窗口上会发白、发飘，压到深底上才
        # 看得出彩度层次。窗口其余部分保持主题色。
        _round_rect(cr, 0, 0, RING_SIZE, RING_SIZE, 12.0)
        cr.set_source_rgb(0.075, 0.08, 0.10)
        cr.fill()
        cr.save()
        _round_rect(cr, 0, 0, RING_SIZE, RING_SIZE, 12.0)
        cr.clip()
        cr.set_source_surface(ring_surface(geo, ring_light()), 0, 0)
        cr.paint()
        draw_centre(cr, geo, state['base'], PM.colour_name(state['base']))
        draw_points(cr, state['family'], geo,
                    hover=state['hover'], chosen=state['chosen'])
        cr.restore()

    def on_draw_swatches(_area, cr):
        draw_swatches(cr, state['family'], 0, 0, RING_SIZE,
                      hover=state['hover_sq'], chosen=state['chosen'])

    # -- 事件 --------------------------------------------------------------
    def on_motion(_area, ev):
        if state['drag'] is not None:
            drag = state['drag']
            dx, dy = ev.x - drag['x0'], ev.y - drag['y0']
            if not drag['rotating'] and math.hypot(dx, dy) > DRAG_SLOP:
                drag['rotating'] = True
                show_toast(_("拖动旋转中 —— 松手即定下这套色系"), 0.9)
            if drag['rotating']:
                ang, _frac = RM.polar_of(ev.x, ev.y, geo)
                delta = ang - drag['angle']
                if delta > 180.0:
                    delta -= 360.0
                elif delta < -180.0:
                    delta += 360.0
                drag['angle'] = ang
                state['rot'] += delta
                rebuild()
            return True

        idx = RM.nearest_index(state['family'], ev.x, ev.y, geo, slack=12.0)
        if idx != state['hover']:
            state['hover'] = idx
            refresh_status()
            ring_area.queue_draw()
        return False

    def on_swatch_motion(_area, ev):
        idx = hit_swatch(ev.x, ev.y)
        if idx != state['hover_sq']:
            state['hover_sq'] = idx
            refresh_status()
            sw_area.queue_draw()
        return False

    def on_leave(_area, _ev):
        if state['hover'] != -1 or state['hover_sq'] != -1:
            state['hover'] = -1
            state['hover_sq'] = -1
            refresh_status()
            ring_area.queue_draw()
            sw_area.queue_draw()
        return False

    def on_ring_press(_area, ev):
        if ev.button != 1:
            return False
        idx = RM.nearest_index(state['family'], ev.x, ev.y, geo, slack=13.0)
        if idx >= 0:
            state['drag'] = {'x0': ev.x, 'y0': ev.y,
                             'angle': 0.0, 'rotating': False, 'idx': idx}
            state['chosen'] = idx
            ring_area.queue_draw()
            return True
        if RM.on_ring(ev.x, ev.y, geo):
            ang, _frac = RM.polar_of(ev.x, ev.y, geo)
            state['drag'] = {'x0': ev.x, 'y0': ev.y,
                             'angle': ang, 'rotating': False, 'idx': -1}
            return True
        return False

    def on_ring_release(_area, ev):
        drag = state['drag']
        state['drag'] = None
        if drag is None:
            return False
        if drag['rotating']:
            show_toast(_("旋转 %+.0f° · 已换成另一套色系") % (state['rot'] % 360.0))
            return True
        if drag['idx'] >= 0:
            item = state['family'][drag['idx']]
            set_context_colour(item['rgb'], 'fg')
            show_toast(_("前景色 → %s  %s") % (item['hex'], item['name']))
        else:
            ang, frac = RM.polar_of(ev.x, ev.y, geo)
            rgb = RM.base_from_ring(ang, frac, ring_light())
            set_base(rgb)
            show_toast(_("基色 → %s  %s") % (PM.hex_of(rgb),
                                             PM.colour_name(rgb)))
        refresh_status()
        return True

    def on_scroll(_area, ev):
        from gi.repository import Gdk as _Gdk
        if ev.direction == _Gdk.ScrollDirection.UP:
            step = 1
        elif ev.direction == _Gdk.ScrollDirection.DOWN:
            step = -1
        else:
            return False
        if ev.state & _Gdk.ModifierType.SHIFT_MASK:
            value = state['chroma'] * (CHROMA_STEP ** step)
            state['chroma'] = max(CHROMA_MIN, min(CHROMA_MAX, value))
            show_toast(_("饱和度 ×%.2f") % state['chroma'], 1.2)
        else:
            state['light_shift'] = max(LIGHT_MIN, min(
                LIGHT_MAX, state['light_shift'] + LIGHT_STEP * step))
            show_toast(_("明度 %+.0f") % state['light_shift'], 1.2)
        rebuild()
        return True

    def on_light_scale(widget):
        if state['guard']:
            return
        state['light_shift'] = float(widget.get_value())
        show_toast(_("明度 %+.0f") % state['light_shift'], 1.0)
        rebuild()

    def on_sat_scale(widget):
        if state['guard']:
            return
        state['chroma'] = float(widget.get_value())
        show_toast(_("饱和度 ×%.2f") % state['chroma'], 1.0)
        rebuild()

    def on_swatch_press(_area, ev):
        if ev.button not in (1, 3):         # 右键=设背景色，中键等不处理
            return False
        idx = hit_swatch(ev.x, ev.y)
        if idx < 0:
            return False
        item = state['family'][idx]
        state['chosen'] = idx
        shift = bool(ev.state & Gdk.ModifierType.SHIFT_MASK)
        if shift:
            clip = Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD)
            clip.set_text(item['hex'], -1)
            clip.store()
            show_toast(_("已复制 %s") % item['hex'])
        elif ev.button == 3:
            set_context_colour(item['rgb'], 'bg')
            show_toast(_("背景色 → %s  %s") % (item['hex'], item['name']))
        else:
            set_context_colour(item['rgb'], 'fg')
            show_toast(_("前景色 → %s  %s") % (item['hex'], item['name']))
        refresh_status()
        sw_area.queue_draw()
        ring_area.queue_draw()
        return True

    def on_mode(widget):
        if state['guard']:
            return
        state['mode'] = widget.get_active_id() or 'macaron'
        if state['mode'] not in RM.MODES:
            state['mode'] = 'macaron'
        state['light_shift'] = 0.0       # 换色系就回它自己的明度，别背着上一次的偏移
        rebuild(reset_rot=True)

    def on_count(widget):
        if state['guard']:
            return
        try:
            n = int(widget.get_active_id() or RM.DEFAULT_COUNT)
        except ValueError:
            n = RM.DEFAULT_COUNT
        state['count'] = n
        rebuild()

    def on_pick(widget):
        if state['guard']:
            return
        rgba = widget.get_rgba()
        set_base((int(round(rgba.red * 255.0)),
                  int(round(rgba.green * 255.0)),
                  int(round(rgba.blue * 255.0))))

    def on_take(_btn):
        try:
            rgb = current_foreground_rgb8()
        except Exception as exc:
            show_toast(str(exc))
            return
        set_base(rgb)
        show_toast(_("基色已取自当前前景色。"))

    def on_reset(_btn):
        state['chroma'] = 1.0
        state['light_shift'] = 0.0
        rebuild(reset_rot=True)
        show_toast(_("已复位。"))

    def on_save(_btn):
        name = save_gimp_palette(state['family'])
        if name:
            show_toast(_("已存为色板「%s」（本次会话可见）") % name)
        else:
            show_toast(_("GIMP 没能建出色板。"))

    ring_area.connect('draw', on_draw_ring)
    ring_area.connect('motion-notify-event', on_motion)
    ring_area.connect('leave-notify-event', on_leave)
    ring_area.connect('button-press-event', on_ring_press)
    ring_area.connect('button-release-event', on_ring_release)
    ring_area.connect('scroll-event', on_scroll)
    sw_area.connect('draw', on_draw_swatches)
    sw_area.connect('motion-notify-event', on_swatch_motion)
    sw_area.connect('leave-notify-event', on_leave)
    sw_area.connect('button-press-event', on_swatch_press)
    light_scale.connect('value-changed', on_light_scale)
    sat_scale.connect('value-changed', on_sat_scale)
    mode_box.connect('changed', on_mode)
    count_box.connect('changed', on_count)
    picker.connect('color-set', on_pick)
    take.connect('clicked', on_take)
    reset.connect('clicked', on_reset)
    save_btn.connect('clicked', on_save)

    state['guard'] = True
    mode_box.set_active_id(state['mode'])
    count_box.set_active_id(str(state['count']))
    state['guard'] = False
    set_base(state['base'], quiet=True)
    sync_sliders()
    relayout()
    refresh_status()

    win.set_default_size(RING_SIZE + 24, -1)
    # 调试 / 探针用：把内部状态挂出来。用户看不见，但 show_ring_gui.py 靠它
    # 读旋转角和当前色系 —— 光看截图验不了「拖完是不是真的转过去了」。
    _PANEL['state'] = state
    _PANEL['win'] = win
    return win


def open_panel(image=None, drawable=None, base_rgb=None, mode='macaron',
               count=None, block=False):
    """单例打开。已经开着就提到前面 —— 再次点菜单不该多出第二个面板。

    **block=True 是给插件用的，而且必须是 True。** GIMP 3 每个插件是独立
    进程，run() 一返回 GIMP 就把进程收掉：窗口不再收事件、不再重绘，随即
    整块消失 —— 用户看到的就是「闪一下就没了」。所以面板要在 run() 里活着：
    show_all() 之后进一个嵌套主循环，窗口销毁时退出，run() 才返回。

    嵌套循环期间 PDB 仍然通（读/写前景色、建色板都验过），因为 libgimp 的
    协议收发走默认主上下文，正好被这个循环驱动。
    """
    win = _PANEL.get('win')
    if win is not None:
        try:
            if win.get_visible():
                win.present()
                return win
        except Exception:
            pass
        _PANEL['win'] = None

    # 关掉面板那一瞬间如果菜单又被点过，GIMP 会把那次调用排在 run() 后面；
    # 循环一退出它就立刻再调一次 —— 于是「关掉→自己弹回来」。极短时间内
    # 进来的调用一律当排队的那次，不理会。
    if time.monotonic() - _PANEL.get('closed_at', 0.0) < STALE_AFTER_CLOSE:
        return None

    if base_rgb is None:
        try:
            base_rgb = current_foreground_rgb8()
        except Exception:
            base_rgb = (62, 107, 138)
    win = build_panel(base_rgb, mode=mode, count=count)

    def _gone(*_a):
        _PANEL['win'] = None
        _PANEL['closed_at'] = time.monotonic()

    win.connect('destroy', _gone)
    _PANEL['win'] = win
    try:                                     # 非 Windows 挂 transient；Windows 显示后置顶
        import gi as _gi
        _gi.require_version('GimpUi', '3.0')
        from gi.repository import GimpUi as _GU
        _GU.init(PROC)
    except Exception:
        pass
    win.show_all()
    win.present()
    import lb_style as _LBS
    _LBS.window_transient(win, PROC)

    if block:
        loop = GLib.MainLoop()
        win.connect('destroy', lambda *_a: loop.quit())
        _PANEL['loop'] = loop
        try:
            loop.run()
        finally:
            _PANEL['loop'] = None
    return win


# ---- 非交互：直接出图层 ------------------------------------------------------

def build_baked(image, base_rgb, mode='macaron', count=RM.DEFAULT_COUNT,
                rot=0.0, chroma=1.0, light_shift=0.0):
    family = RM.build(base_rgb, mode, count, rot, chroma, light_shift)
    return bake_layer(image, family, base_rgb=base_rgb)


# ---- 注册 -------------------------------------------------------------------

class RingPalettePlugin(Gimp.PlugIn):

    def do_set_i18n(self, procname):
        return True, 'gegl-color-ops', None

    def do_query_procedures(self):
        return [PROC]

    def do_create_procedure(self, name):
        procedure = Gimp.ImageProcedure.new(
            self, name, Gimp.PDBProcType.PLUGIN, self.run, None)
        procedure.set_image_types("RGB*")
        procedure.set_sensitivity_mask(
            Gimp.ProcedureSensitivityMask.DRAWABLE |
            Gimp.ProcedureSensitivityMask.DRAWABLES)

        try:
            choice = Gimp.Choice.new()
            for idx, key in enumerate(RM.MODES):
                choice.add(key, idx, _(RM.MODE_LABELS[key]), "")
            procedure.add_choice_argument(
                "mode", _("Colour family"),
                _("macaron and morandi spread the hue all the way around the "
                  "ring; mono keeps one hue; analogous stays within 46°; triad "
                  "sits at 120° intervals."),
                choice, "macaron", GObject.ParamFlags.READWRITE)
        except Exception:
            procedure.add_string_argument(
                "mode", _("Colour family (macaron / morandi / mono / "
                          "analogous / triad)"),
                _("macaron spreads the hue around the whole ring."),
                "macaron", GObject.ParamFlags.READWRITE)

        procedure.add_int_argument(
            "count", _("Colours"),
            _("How many colours in the family. The panel offers 8/12/16/24."),
            4, 48, RM.DEFAULT_COUNT, GObject.ParamFlags.READWRITE)

        procedure.add_double_argument(
            "rot", _("Ring rotation (°)"),
            _("Rotates the whole family around the ring; every hue shifts by "
              "this amount. 0..360."),
            -360.0, 360.0, 0.0, GObject.ParamFlags.READWRITE)

        procedure.add_double_argument(
            "chroma", _("Chroma ×"),
            _("Scales the saturation of the whole family. 1.0 is as designed; "
              "below 1 goes greyer."),
            0.4, 1.8, 1.0, GObject.ParamFlags.READWRITE)

        procedure.add_boolean_argument(
            "from_foreground", _("Base on the foreground colour"),
            _("Use GIMP's current foreground colour. Turn this off to pass an "
              "explicit base colour instead."),
            True, GObject.ParamFlags.READWRITE)

        procedure.add_color_argument(
            "base", _("Base colour"),
            _("Used only when \"Base on the foreground colour\" is off."),
            False, Gegl.Color.new("#3E6B8A"), GObject.ParamFlags.READWRITE)

        procedure.set_menu_label(_("环形色板…"))
        procedure.add_menu_path("<Image>/SuperMrWang/Tools")
        procedure.set_attribution("SuperMrWang", "SuperMrWang", "2026")
        procedure.set_documentation(
            _("环形色板：一个常驻的色相环。角度是色相、半径是彩度，环上每一处"
              "都是一个颜色 —— 点哪里就取哪个颜色当基色，并铺出一整套同气质的"
              "颜色（马卡龙 / 莫兰迪 / 单色 / 类似色 / 三角色）。这套颜色会"
              "摆回环上变成点；按住环拖动，整套点绕环旋转，色相一起偏移，等于"
              "换了一整套色系。环下方是方块取色点，随旋转实时刷新，"
              "左键设前景色、右键设背景色。"),
            _("常驻色相环：环上取色 → 一整套同色系 → 拖动旋转换色系。"),
            name)
        return procedure

    def run(self, procedure, run_mode, image, drawables, config, data):
        if image is None:
            return procedure.new_return_values(
                Gimp.PDBStatusType.CALLING_ERROR,
                GLib.Error(_("No image")))

        mode = config.get_property('mode') or 'macaron'
        if mode not in RM.MODES:
            mode = 'macaron'
        count = int(config.get_property('count') or RM.DEFAULT_COUNT)
        try:
            rot = float(config.get_property('rot') or 0.0)
        except (TypeError, ValueError):
            rot = 0.0
        try:
            chroma = float(config.get_property('chroma') or 1.0)
        except (TypeError, ValueError):
            chroma = 1.0

        try:
            if config.get_property('from_foreground'):
                base = current_foreground_rgb8()
            else:
                base = colour_rgb8(config.get_property('base'))
        except Exception:
            base = (62, 107, 138)

        try:
            if run_mode == Gimp.RunMode.NONINTERACTIVE:
                layer = build_baked(image, base, mode=mode, count=count,
                                   rot=rot, chroma=chroma)
                Gimp.displays_flush()
                Gimp.message(_("Ring Palette: %d colours on “%s”.") % (
                    count, layer.get_name()))
                return procedure.new_return_values(
                    Gimp.PDBStatusType.SUCCESS, GLib.Error())

            open_panel(image, None, base_rgb=base, mode=mode, count=count,
                       block=True)
            return procedure.new_return_values(
                Gimp.PDBStatusType.SUCCESS, GLib.Error())
        except Exception as exc:
            Gimp.message("ring-palette: %s" % exc)
            return procedure.new_return_values(
                Gimp.PDBStatusType.EXECUTION_ERROR, GLib.Error(str(exc)))


if __name__ == '__main__':
    Gimp.main(RingPalettePlugin.__gtype__, _sys.argv)
