#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""===========================================================================
 SuperMrWang · 滤镜栈图 / Filter Stack Graph —— GIMP 3 Python 插件
 ---------------------------------------------------------------------------
 purpose   把当前图层挂着的**非破坏滤镜**画成一条图：从上到下是
           输出 → 滤镜 1 → 滤镜 2 → … → 原图层。每节标出算子名、被改过的
           参数、混合模式与不透明度；眼睛关掉的画虚线。

           为什么需要它：Tricks 那六支配方一次会挂 2～4 层滤镜，用户点完只
           看到「图层多了几个」，不知道谁在上面、谁在下面、谁把颜色吃掉了。
           GIMP 自带的「滤镜」列表是一列名字，不给顺序之外的任何信息，也不
           显示参数值。这条链是理解一支配方的唯一入口。

 为什么不是任意 DAG
           GIMP 的非破坏滤镜栈是**线性链**，画出来就是一竖条。真正的多输入
           图（gegl:over / gegl:compose）只出现在 .gegl XML 里，那属于另一个
           工具。这里不假装能画 DAG。

 读数来源
           drawable.get_filters()          栈顶在前（后 append 的在第 0 个）
           filter.get_operation_name()     算子 id
           filter.get_config()             该实例的参数（list_properties）
           pspec.default_value             **默认值**，用它滤掉没动过的滑块
           get_blend_mode/opacity/visible  合成方式与开关

 note      所有取数与排版都在 collect() / layout() / report_text() 里，
           不碰 Gtk，所以 check_filter_graph 能在 gimp-console 里直接测。
 ============================================================================"""

import math
import os
import sys as _sys
import time

import gi

gi.require_version('Gimp', '3.0')
gi.require_version('Gtk', '3.0')
gi.require_version('Gdk', '3.0')
from gi.repository import Gimp, GObject, GLib, Gtk, Gdk   # noqa: E402

_HERE = os.path.dirname(os.path.abspath(__file__))
for _cand in (os.path.join(_HERE, '..', '_shared'),
              os.path.join(_HERE, '_shared')):
    _cand = os.path.normpath(_cand)
    if os.path.isdir(_cand) and _cand not in _sys.path:
        _sys.path.insert(0, _cand)

import lb_style as ST                              # noqa: E402
from lb_i18n import _                              # noqa: E402


PROC = 'lb-plugin-filter-graph'

# 单例：窗口关了要能重新打开
_PANEL = {'win': None, 'loop': None, 'closed_at': 0.0, 'timer': None}
STALE_AFTER_CLOSE = 0.5

FONT = 'Microsoft YaHei' if os.name == 'nt' else 'Sans'
POLL_MS = 650                  # 轮询间隔：拖动滑块时不至于看着像卡住

PAD = 16.0                     # 画布内边距
GAP = 30.0                     # 节点间距（留给箭头）
STUB_H = 26.0                  # 首尾两个「桩」：输出 / 原图层
HEAD_H = 30.0                  # 滤镜节点的标题区
ROW_H = 15.0                   # 每条参数
FOOT_H = 9.0                   # 底部留白
MAX_PARAMS = 4                 # 一屏最多列几条参数，多的折成「+N」

# 常见混合模式的中文名。查不到就退回 GIMP 给的 nick（screen / softlight…）
# 这两个是「没有额外混合」的意思：滤镜的默认值就是 replace，图层的默认值是
# normal。都不该在节点上挂徽标，否则每一节都拎着一条没信息量的标签。
NEUTRAL_BLEND = ('replace', 'normal')

BLEND_ZH = {
    'replace': '替换', 'normal': '正常', 'dissolve': '溶解',
    'behind': '在其后', 'color-erase': '擦除',
    'multiply': '正片叠底', 'screen': '滤色', 'overlay': '叠加',
    'darken': '变暗', 'lighten': '变亮', 'dodge': '颜色减淡',
    'burn': '颜色加深', 'hardlight': '强光', 'softlight': '柔光',
    'difference': '差值', 'subtract': '减去', 'divide': '划分',
    'addition': '相加', 'grain-extract': '颗粒提取', 'grain-merge': '颗粒合并',
    'hue': '色相', 'saturation': '饱和度', 'color': '颜色', 'value': '明度',
    'lch-hue': 'LCh 色相', 'lch-color': 'LCh 颜色',
    'lch-chroma': 'LCh 彩度', 'lch-lightness': 'LCh 明度',
    'linear-burn': '线性加深', 'linear-dodge': '线性减淡',
    'vivid-light': '亮光', 'pin-light': '点光', 'hard-mix': '实色混合',
    'exclusion': '排除', 'merge': '合并', 'split': '分离',
    'pass-through': '穿透',
}

# 常用算子的双语标题（中文, English）。查不到就把 id 拆词首字母大写。
TITLES = {
    'lb:lab-levels': ('Lab 色阶', 'Lab Levels'),
    'lb:hue-saturation': ('色相/饱和度', 'Hue/Saturation'),
    'lb:curve': ('曲线', 'Curves'),
    'lb:lab-curve': ('Lab 曲线', 'Lab Curves'),
    'lb:vibrance': ('自然饱和度', 'Vibrance'),
    'lb:color-balance': ('色彩平衡', 'Colour Balance'),
    'lb:color-temperature-tint': ('色温色调', 'Temperature/Tint'),
    'lb:channel-mixer': ('通道混合器', 'Channel Mixer'),
    'lb:rgb-domain-grayscale': ('黑白', 'Black & White'),
    'lb:cmyk-primary-correction': ('可选颜色', 'Selective Colour'),
    'lb:min-mid-max': ('min/mid/max', 'min/mid/max'),
    'lb:dither': ('抖动', 'Dither'),
    'lb:blur': ('模糊', 'Blur'),
    'lb:local-contrast': ('局部对比', 'Local Contrast'),
    'gegl:gaussian-blur': ('高斯模糊', 'Gaussian Blur'),
    'gegl:brightness-contrast': ('亮度/对比度', 'Brightness/Contrast'),
    'gegl:hue-saturation': ('色相/饱和度', 'Hue/Saturation'),
    'gegl:posterize': ('色阶分离', 'Posterize'),
    'gegl:threshold': ('阈值', 'Threshold'),
    'gegl:invert': ('反相', 'Invert'),
    'gegl:unsharp-mask': ('USM 锐化', 'Unsharp Mask'),
    'gegl:noise-rgb': ('噪点', 'Noise'),
    'gegl:crop': ('裁剪', 'Crop'),
    'gegl:scale': ('缩放', 'Scale'),
    'gegl:translate': ('平移', 'Translate'),
    'gimp:posterize': ('色阶分离', 'Posterize'),
    'gimp:threshold': ('阈值', 'Threshold'),
}


# ---- 取数（不碰 Gtk） --------------------------------------------------------

def blend_nick(mode):
    try:
        return Gimp.LayerMode(int(mode)).value_nick
    except Exception:
        return ''


def blend_label(mode):
    """Gimp.LayerMode 的整数 → 中文名。查不到就用 GIMP 自己的 nick。"""
    try:
        nick = Gimp.LayerMode(int(mode)).value_nick
    except Exception:
        return str(mode)
    if nick in BLEND_ZH:
        return BLEND_ZH[nick]
    return nick.replace('-', ' ').replace('_', ' ').title()


def _is_zh():
    """界面语言是不是中文 —— 节点标题跟着走，别在英文界面里蹦中文。"""
    try:
        names = GLib.get_language_names()
        return bool(names) and names[0].lower().startswith('zh')
    except Exception:
        return False


def pretty(op):
    """算子 id → 人能读的标题。"""
    pair = TITLES.get(op)
    if pair:
        return pair[0] if _is_zh() else pair[1]
    name = op.split(':')[-1]
    return name.replace('-', ' ').replace('_', ' ').title()


def fmt_value(v):
    if isinstance(v, bool):
        return _('On') if v else _('Off')
    if isinstance(v, float):
        if v != v:                        # NaN
            return 'NaN'
        if abs(v) < 1e-4 and v != 0:      # 0.0002 这类别显示成 0
            return '%.2g' % v
        if abs(v - round(v)) < 1e-9:
            return '%d' % round(v)
        return ('%.4f' % v).rstrip('0').rstrip('.')
    if isinstance(v, int):
        return '%d' % v
    if isinstance(v, str):
        return v
    try:
        return v.to_string()              # Gegl.Color 之类
    except Exception:
        return str(v)


_SCALAR = (GObject.TYPE_DOUBLE, GObject.TYPE_FLOAT, GObject.TYPE_INT,
           GObject.TYPE_UINT, GObject.TYPE_INT64, GObject.TYPE_UINT64,
           GObject.TYPE_BOOLEAN, GObject.TYPE_STRING)


def _is_scalar(pspec):
    vt = pspec.value_type
    if vt in _SCALAR:
        return True
    try:
        return vt.is_enum() or vt.is_flags()
    except Exception:
        return False


def _moved(pspec, cur, dflt):
    """当前值是否真的离开了默认值 —— 面板只列「动过」的那些。"""
    if dflt is None:
        return True
    try:
        if pspec.value_type in (GObject.TYPE_DOUBLE, GObject.TYPE_FLOAT):
            return abs(float(cur) - float(dflt)) > 1e-6
    except Exception:
        return True
    return cur != dflt


def _params(filt):
    """返回 (rows, skipped)：rows 是动过的参数，skipped 是没动过的条数。"""
    rows, skipped = [], 0
    try:
        cfg = filt.get_config()
    except Exception:
        return rows, skipped
    if cfg is None:
        return rows, skipped
    try:
        props = cfg.list_properties()
    except Exception:
        return rows, skipped

    for pspec in props:
        if pspec.name in ('input', 'output', 'aux', 'filter'):
            continue
        if not _is_scalar(pspec):
            continue
        try:
            cur = cfg.get_property(pspec.name)
        except Exception:
            continue
        dflt = getattr(pspec, 'default_value', None)
        if not _moved(pspec, cur, dflt):
            skipped += 1
            continue
        label = pspec.nick or pspec.name
        rows.append((label, fmt_value(cur), pspec.name,
                     (pspec.blurb or '').strip()))

    if len(rows) > MAX_PARAMS:
        skipped += len(rows) - MAX_PARAMS
        rows = rows[:MAX_PARAMS]
    return rows, skipped


def _node(filt):
    op = ''
    try:
        op = filt.get_operation_name() or ''
    except Exception:
        pass
    blend = 0
    try:
        blend = int(filt.get_blend_mode())
    except Exception:
        pass
    opacity = 1.0
    try:
        opacity = float(filt.get_opacity())
    except Exception:
        pass
    visible = True
    try:
        visible = bool(filt.get_visible())
    except Exception:
        pass
    rows, skipped = _params(filt)
    return {
        'op': op,
        'title': pretty(op),
        'blend': blend,
        'blend_nick': blend_nick(blend),
        'blend_label': blend_label(blend),
        'opacity': opacity,
        'visible': visible,
        'params': rows,
        'skipped': skipped,
    }


def _layer_info(drawable):
    # 图层的不透明度是 0..100（Gimp.Layer），滤镜的是 0..1 —— 别混。
    info = {'name': '', 'mode': None, 'opacity': 100.0, 'kind': '', 'mask': False}
    if drawable is None:
        return info
    try:
        info['name'] = drawable.get_name()
    except Exception:
        pass
    try:
        info['kind'] = drawable.get_id().__class__.__name__
    except Exception:
        pass
    try:
        if isinstance(drawable, Gimp.Layer):
            info['mode'] = int(drawable.get_mode())
            info['opacity'] = float(drawable.get_opacity())
            info['mask'] = drawable.get_mask() is not None
            info['kind'] = 'group' if drawable.is_group() else 'layer'
    except Exception:
        pass
    return info


def collect(drawable):
    """把一个图层的滤镜栈读成纯数据。栈顶在前，和 GIMP 的列表一致。"""
    out = {'layer': _layer_info(drawable), 'nodes': []}
    if drawable is None:
        return out
    try:
        filters = drawable.get_filters()
    except Exception:
        filters = None
    for filt in (filters or []):
        out['nodes'].append(_node(filt))
    return out


def signature(model):
    """轮询用：任何一项变了就重画（拖动滑块、开关眼睛、换图层）。"""
    lay = model['layer']
    return (
        lay['name'], lay['mode'], round(lay['opacity'], 4), lay['mask'],
        tuple(
            (n['op'], n['visible'], round(n['opacity'], 4), n['blend'],
             tuple((p[0], p[1]) for p in n['params']))
            for n in model['nodes']),
    )


# ---- 排版（纯函数，可单测） --------------------------------------------------

def node_height(node):
    return HEAD_H + ROW_H * len(node['params']) + FOOT_H


def layout(model, width):
    """从上到下排：输出桩 → 各滤镜（栈顶在上）→ 原图层桩。

    返回 {'items': [...], 'height': h}；每个 item 带 y/h，y 从上往下递增。
    """
    w = max(180.0, float(width))
    items = [{'kind': 'out', 'y': PAD, 'h': STUB_H}]
    y = PAD + STUB_H + GAP
    for node in model['nodes']:
        h = node_height(node)
        items.append({'kind': 'filter', 'y': y, 'h': h, 'node': node})
        y += h + GAP
    items.append({'kind': 'layer', 'y': y, 'h': STUB_H})
    y += STUB_H + PAD
    # 桩以外的节点少的时候也要有个最小高度，别让窗口塌成一条
    return {'items': items, 'width': w, 'height': max(y, PAD * 2 + STUB_H * 2 + GAP)}


def report_text(model):
    """复制到剪贴板 / 非交互模式的纯文本版。"""
    lay = model['layer']
    lines = []
    head = lay['name'] or '?'
    if lay['mode'] is not None:
        head += '  [%s · %d%%]' % (blend_label(lay['mode']),
                                   round(lay['opacity']))
    lines.append(_('Layer: ') + head)
    if not model['nodes']:
        lines.append(_('(no non-destructive filters on this layer)'))
        return '\n'.join(lines)
    for i, node in enumerate(model['nodes'], 1):
        bits = ['%d. %s' % (i, node['title']), '(%s)' % node['op']]
        if not node['visible']:
            bits.append(_('[hidden]'))
        if node['blend_nick'] not in NEUTRAL_BLEND or node['opacity'] < 0.999:
            bits.append('· %s %d%%' % (node['blend_label'],
                                       round(node['opacity'] * 100)))
        lines.append(' '.join(bits))
        for label, value, _pid, _blurb in node['params']:
            lines.append('     %s = %s' % (label, value))
    return '\n'.join(lines)


# ---- 画 ---------------------------------------------------------------------

def _round(cr, x, y, w, h, r):
    r = min(r, w * 0.5, h * 0.5)
    cr.new_sub_path()
    cr.arc(x + w - r, y + r, r, -math.pi / 2, 0)
    cr.arc(x + w - r, y + h - r, r, 0, math.pi / 2)
    cr.arc(x + r, y + h - r, r, math.pi / 2, math.pi)
    cr.arc(x + r, y + r, r, math.pi, 1.5 * math.pi)
    cr.close_path()


def _fit(cr, s, maxw):
    if not s:
        return ''
    try:
        if cr.text_extents(s).width <= maxw:
            return s
    except Exception:
        return s
    out = s
    while out and cr.text_extents(out + '…').width > maxw:
        out = out[:-1]
    return out + '…' if out else ''


def _text(cr, s, x, y, size=9.0, rgb=(1, 1, 1), alpha=1.0, bold=False,
          right=None, maxw=None, centre=False):
    if not s:
        return 0.0
    cr.select_font_face(FONT, 0, 1 if bold else 0)
    cr.set_font_size(size)
    if maxw is not None:
        s = _fit(cr, s, maxw)
    ext = cr.text_extents(s)
    if right is not None:
        px = right - ext.width
    elif centre:
        px = x - ext.width * 0.5
    else:
        px = x
    cr.set_source_rgba(rgb[0], rgb[1], rgb[2], alpha)
    cr.move_to(px, y + ext.height * 0.62)
    cr.show_text(s)
    return ext.width


def draw(cr, model, width, height, hover=None):
    """整幅重画。颜色是固定的深色画布（和曲线/色域那些工具一致）。"""
    cr.set_source_rgb(*ST.GRAPH_BG)
    cr.paint()

    plan = layout(model, width)
    items = plan['items']
    x0 = PAD
    w = width - PAD * 2
    mid = x0 + w * 0.5

    # 竖脊：先画，节点盖在上面
    top = items[0]['y'] + items[0]['h'] * 0.5
    bot = items[-1]['y'] + items[-1]['h'] * 0.5
    cr.set_source_rgba(1, 1, 1, 0.10)
    cr.set_line_width(1.4)
    cr.move_to(mid, top)
    cr.line_to(mid, bot)
    cr.stroke()

    for item in items:
        y, h = item['y'], item['h']

        if item['kind'] in ('out', 'layer'):
            # 桩：细扁条，左文右值
            cr.set_source_rgba(1, 1, 1, 0.045)
            _round(cr, x0, y, w, h, 7)
            cr.fill()
            cr.set_source_rgba(1, 1, 1, 0.10)
            cr.set_line_width(1.0)
            _round(cr, x0 + .5, y + .5, w - 1, h - 1, 7)
            cr.stroke()

            if item['kind'] == 'out':
                _text(cr, _('图像输出'), x0 + 12, y + h * 0.5 - 6, 9.5,
                      (1, 1, 1), 0.80, bold=True)
            else:
                lay = model['layer']
                _text(cr, _('Layer'), x0 + 12, y + h * 0.5 - 6, 9.5,
                      (1, 1, 1), 0.80, bold=True)
                bits = [lay['name'] or '?']
                if lay['mode'] is not None:
                    bits.append('%s %d%%' % (blend_label(lay['mode']),
                                             round(lay['opacity'])))
                if lay['mask']:
                    bits.append(_('mask'))
                _text(cr, ' · '.join(bits), x0 + 12, y + h * 0.5 + 4, 8.2,
                      (1, 1, 1), 0.42, maxw=w - 24)
            continue

        node = item['node']
        vis = node['visible']
        live = (hover is not None and item is hover)
        base_a = 1.0 if vis else 0.42
        own = node['op'].startswith('lb:')

        cr.set_source_rgba(1, 1, 1, 0.055 if vis else 0.025)
        _round(cr, x0, y, w, h, 9)
        cr.fill()

        cr.set_line_width(1.0)
        if vis:
            cr.set_source_rgba(0.42, 0.72, 0.86, 0.55 if own else 0.30)
        else:
            cr.set_source_rgba(1, 1, 1, 0.16)
            cr.set_dash([3, 3], 0)
        _round(cr, x0 + .5, y + .5, w - 1, h - 1, 9)
        cr.stroke()
        cr.set_dash([], 0)

        # 标题行：左侧算子名，右侧混合模式徽标
        ty = y + 9
        badge = ''
        badge_dim = False
        if not vis:
            # 关掉的节点只说「关掉了」——再叠一个混合模式徽标会两行字打架
            badge = _('off')
            badge_dim = True
        elif node['blend_nick'] not in NEUTRAL_BLEND:
            badge = node['blend_label']
            if node['opacity'] < 0.999:
                badge += ' %d%%' % round(node['opacity'] * 100)
        elif node['opacity'] < 0.999:
            badge = '%d%%' % round(node['opacity'] * 100)

        badge_w = 0.0
        if badge:
            cr.select_font_face(FONT, 0, 0)
            cr.set_font_size(8.2)
            badge_w = cr.text_extents(badge).width + 14
            if badge_dim:
                cr.set_source_rgba(1, 1, 1, 0.05)
            else:
                cr.set_source_rgba(0.98, 0.78, 0.36, 0.14 * base_a)
            _round(cr, x0 + w - badge_w - 8, y + 6, badge_w, 15, 7)
            cr.fill()
            if badge_dim:
                _text(cr, badge, 0, y + 8, 8.2, (1, 1, 1), 0.55,
                      right=x0 + w - 15)
            else:
                _text(cr, badge, 0, y + 8, 8.2, (0.98, 0.80, 0.44),
                      0.95 * base_a, right=x0 + w - 15)

        title_w = w - 20 - (badge_w + 10 if badge else 0)
        _text(cr, node['title'], x0 + 12, ty, 10.2, (1, 1, 1), 0.93 * base_a,
              bold=True, maxw=title_w)
        # 算子 id 放在标题右侧的空白里（窄的话会被省略号截掉）
        op_x = x0 + 12 + min(cr.text_extents(node['title']).width + 8, title_w)
        _text(cr, node['op'], op_x, ty + 1.2, 7.8, (1, 1, 1), 0.46 * base_a,
              maxw=max(0.0, x0 + w - (badge_w + 18) - op_x))

        # 参数行
        ry = y + HEAD_H - 6
        for label, value, _pid, _blurb in node['params']:
            cr.select_font_face(FONT, 0, 0)
            cr.set_font_size(8.4)
            lw = cr.text_extents(label).width
            _text(cr, label, x0 + 14, ry, 8.4, (1, 1, 1), 0.50 * base_a,
                  maxw=w * 0.52)
            _text(cr, value, x0 + 14 + lw + 8, ry, 8.4, (0.86, 0.92, 0.96),
                  0.80 * base_a, maxw=max(24.0, w - lw - 40))
            ry += ROW_H

        if node['skipped']:
            _text(cr, _('%d more at default') % node['skipped'], x0 + 14, ry, 7.6,
                  (1, 1, 1), 0.34 * base_a, maxw=w - 28)

    # 箭头：从下往上（数据流方向）
    for a, b in zip(items, items[1:]):
        y_from = b['y']
        y_to = a['y'] + a['h']
        cx = mid
        cr.set_source_rgba(1, 1, 1, 0.18)
        cr.set_line_width(1.2)
        cr.move_to(cx, y_from - 2)
        cr.line_to(cx, y_to + 7)
        cr.stroke()
        cr.set_source_rgba(1, 1, 1, 0.26)
        cr.move_to(cx, y_to)
        cr.line_to(cx - 4.2, y_to + 7.5)
        cr.line_to(cx + 4.2, y_to + 7.5)
        cr.close_path()
        cr.fill()

    if not model['nodes']:
        _text(cr, _('No non-destructive filters on this layer'), width * 0.5, height * 0.5 - 10,
              10.0, (1, 1, 1), 0.55, centre=True)
        _text(cr, _('Add a filter, or run a Tricks recipe'), width * 0.5,
              height * 0.5 + 8, 8.4, (1, 1, 1), 0.32, centre=True)


# ---- 面板 -------------------------------------------------------------------

def _copy_text(model):
    text = report_text(model)
    try:
        clip = Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD)
        clip.set_text(text, -1)
        clip.store()
        return True
    except Exception:
        return False


def build_panel(image, drawable, model):
    ST.install_css()
    win = Gtk.Window.new(Gtk.WindowType.TOPLEVEL)
    win.set_title(_('Filter Stack'))
    win.set_border_width(10)
    win.set_resizable(True)

    root = Gtk.Box.new(Gtk.Orientation.VERTICAL, 8)
    root.get_style_context().add_class('lb-dialog')
    win.add(root)

    head = Gtk.Box.new(Gtk.Orientation.HORIZONTAL, 8)
    ttl = Gtk.Label.new()
    ttl.set_xalign(0.0)
    ttl.set_markup("<b>%s</b>" % GLib.markup_escape_text(_('Filter Stack')))
    head.pack_start(ttl, False, False, 0)

    sub = Gtk.Label.new()
    sub.get_style_context().add_class('lb-hint')
    sub.set_xalign(0.0)
    sub.set_ellipsize(3)
    head.pack_start(sub, True, True, 0)

    copy_btn = Gtk.Button.new_with_label(_('Copy as text'))
    copy_btn.get_style_context().add_class('lb-ghost')
    head.pack_start(copy_btn, False, False, 0)

    root.pack_start(head, False, False, 0)

    scroller = Gtk.ScrolledWindow.new()
    scroller.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
    scroller.set_shadow_type(Gtk.ShadowType.NONE)
    scroller.set_size_request(-1, 380)
    root.pack_start(scroller, True, True, 0)

    area = Gtk.DrawingArea.new()
    area.set_size_request(300, 380)
    scroller.add(area)

    state = {'model': model, 'drawable': drawable, 'image': image,
             'sig': signature(model), 'hover': None}

    def refresh(force=False):
        cur = collect(state['drawable'])
        sig = signature(cur)
        if not force and sig == state['sig']:
            return False
        state['model'] = cur
        state['sig'] = sig
        lay = cur['layer']
        bits = [lay['name'] or '?']
        n = len(cur['nodes'])
        bits.append(('%d 个滤镜' % n) if n else _('no filters'))
        sub.set_text('  ·  '.join(b for b in bits if b))
        area.queue_draw()
        return False

    def on_draw(_area, cr, w, h):
        draw(cr, state['model'], w, h)
        return False

    def on_motion(_area, ev):
        plan = layout(state['model'], area.get_allocated_width())
        for item in plan['items']:
            if item['kind'] == 'filter' and item['y'] <= ev.y <= item['y'] + item['h']:
                if state['hover'] is not item:
                    state['hover'] = item
                    area.queue_draw()
                node = item['node']
                tip = '%s\n%s' % (node['op'], node['title'])
                details = ['%s = %s' % (p[0], p[1]) for p in node['params']]
                if details:
                    tip += '\n' + '\n'.join(details)
                area.set_tooltip_text(tip)
                return False
        if state['hover'] is not None:
            state['hover'] = None
            area.queue_draw()
        area.set_tooltip_text(None)
        return False

    def tick():
        # 跟着 GIMP 里当前选中的图层走，不然换了图层还得重开面板
        try:
            if state['image'] is not None:
                sel = state['image'].get_selected_drawables()
                if sel and sel[0] is not state['drawable']:
                    state['drawable'] = sel[0]
                    refresh(force=True)
                    return True
        except Exception:
            pass
        refresh()
        return True

    area.connect('draw', on_draw)
    area.connect('motion-notify-event', on_motion)
    area.add_events(Gdk.EventMask.POINTER_MOTION_MASK)

    copy_btn.connect('clicked', lambda *_: _copy_text(state['model']))

    def _height():
        plan = layout(state['model'], 300)
        area.set_size_request(-1, int(plan['height']))

    _height()
    refresh(force=True)

    src = GLib.timeout_add(POLL_MS, tick)

    def _gone(*_a):
        if _PANEL.get('timer') is not None:
            GLib.source_remove(_PANEL['timer'])
            _PANEL['timer'] = None
        _PANEL['win'] = None
        _PANEL['closed_at'] = time.monotonic()

    win.connect('destroy', _gone)
    _PANEL['timer'] = src
    win.set_default_size(360, 460)
    return win


def open_panel(image, drawable, block=False):
    """单例打开；block=True 时在 run() 里进嵌套主循环（否则插件进程被收掉）。"""
    win = _PANEL.get('win')
    if win is not None:
        try:
            if win.get_visible():
                win.present()
                return win
        except Exception:
            pass
        _PANEL['win'] = None

    if time.monotonic() - _PANEL.get('closed_at', 0.0) < STALE_AFTER_CLOSE:
        return None

    model = collect(drawable)
    win = build_panel(image, drawable, model)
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
    ST.window_transient(win, PROC)

    if block:
        loop = GLib.MainLoop()
        win.connect('destroy', lambda *_a: loop.quit())
        _PANEL['loop'] = loop
        try:
            loop.run()
        finally:
            _PANEL['loop'] = None
    return win


# ---- 注册 -------------------------------------------------------------------

class FilterGraphPlugin(Gimp.PlugIn):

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

        procedure.set_menu_label(_('Filter Stack…'))
        procedure.add_menu_path("<Image>/SuperMrWang/Tools")
        procedure.set_attribution("SuperMrWang", "SuperMrWang", "2026")
        procedure.set_documentation(
            _("Draws the current layer's non-destructive filter stack as one "
              "graph: output at the top, then each filter, then the layer. Each "
              "node shows the operation, the parameters you actually changed, "
              "the blend mode and the opacity; disabled filters are dashed. The "
              "panel follows the layer you select and can copy itself as text."),
            _("Draw the layer's non-destructive filters as one chain."),
            name)
        return procedure

    def run(self, procedure, run_mode, image, drawables, config, data):
        if image is None:
            return procedure.new_return_values(
                Gimp.PDBStatusType.CALLING_ERROR, GLib.Error(_('No image')))

        drawable = None
        try:
            if drawables:
                drawable = drawables[0]
            else:
                sel = image.get_selected_drawables()
                drawable = sel[0] if sel else None
        except Exception:
            drawable = None

        if drawable is None:
            Gimp.message(_('Filter Stack: select a layer first.'))
            return procedure.new_return_values(
                Gimp.PDBStatusType.CALLING_ERROR, GLib.Error(_('No drawable')))

        try:
            if run_mode == Gimp.RunMode.NONINTERACTIVE:
                Gimp.message(report_text(collect(drawable)))
                return procedure.new_return_values(
                    Gimp.PDBStatusType.SUCCESS, GLib.Error())

            open_panel(image, drawable, block=True)
            return procedure.new_return_values(
                Gimp.PDBStatusType.SUCCESS, GLib.Error())
        except Exception as exc:
            Gimp.message("filter-graph: %s" % exc)
            return procedure.new_return_values(
                Gimp.PDBStatusType.EXECUTION_ERROR, GLib.Error(str(exc)))


if __name__ == '__main__':
    Gimp.main(FilterGraphPlugin.__gtype__, _sys.argv)
