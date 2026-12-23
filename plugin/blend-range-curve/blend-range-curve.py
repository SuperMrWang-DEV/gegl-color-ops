#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""===========================================================================
 SuperMrWang · 混合范围曲线（Blend Range Curve）—— GIMP 3 Python 插件
 ---------------------------------------------------------------------------
 purpose   借鉴 Affinity「Blend Ranges」的思路，用一条可编辑的一维曲线代替
           Photoshop 的四段滑杆来控制当前层像素的可见度：横轴是源色调
           （灰度 / R / G / B / alpha），纵轴是该色调的可见度。
           PS 四滑杆只是折线的一个特例：
             (0,0) → (l1,0) → (l2,1) → (r1,1) → (r2,0) → (1,0)
           切到「平滑」后由公共曲线内核（Fritsch–Carlson 单调三次 Hermite）
           求值，可做出四滑杆表达不了的多段、非对称与中间调抬升形状。
 menu      SuperMrWang → Mask → 混合范围曲线（Blend Range Curve）…
 usage     选中一个栅格图层 → 菜单项 → 选源 / 拖曲线点 → 选择输出。
           PDB 非交互：lb-plugin-blend-range-curve(image, drawable, params, output)
           params 为空格分隔的 key=value：source / curve / smooth / invert /
           blur / preset；curve 为 "0,0 0.2,0 0.4,1 1,0" 形式；output 为 0..3。
 note      1. 第一版为 Source 单曲线（不含 Target 底层曲线），输出是当前层的
              灰度蒙版或 alpha，源和目标都在同一图层上求值。
           2. 曲线求值复用 _shared/curve_math.py，与 C 侧 common/curve.h
              同源，平滑模式下与曲线算子逐点一致。
           3. 预览临时层 __lb_brc_preview__ 在关窗时删掉，不动原图层像素。
 license   GPL-3.0-or-later，见工程根目录 LICENSE
 ==========================================================================="""

import array
import os as _os
import sys as _sys

import gi
gi.require_version('Gimp', '3.0')
gi.require_version('Gtk', '3.0')
gi.require_version('Gdk', '3.0')
from gi.repository import Gimp, GLib, GObject, Gegl, Gtk, Gdk

try:
    import cairo
except Exception:                               # pragma: no cover
    cairo = None

_here = _os.path.dirname(_os.path.abspath(__file__))
for _cand in (_os.path.join(_here, '_shared'),
              _os.path.normpath(_os.path.join(_here, '..', '_shared'))):
    if _os.path.isdir(_cand) and _cand not in _sys.path:
        _sys.path.append(_cand)

try:
    from lb_i18n import _                       # noqa: F811
except Exception:
    def _(message):
        return GLib.dgettext(None, message)

import lb_style as ST                           # noqa: E402
import curve_math as CM                         # noqa: E402

PROC_NAME = 'lb-plugin-blend-range-curve'
PREVIEW_LAYER_NAME = '__lb_brc_preview__'

SOURCES = ('gray', 'red', 'green', 'blue', 'alpha')
SOURCE_LABELS = {
    'gray': _("Gray (Luminance)"),
    'red': _("Red channel"),
    'green': _("Green channel"),
    'blue': _("Blue channel"),
    'alpha': _("Alpha"),
}

OUT_MASK = 0
OUT_SELECTION = 1
OUT_CHANNEL = 2
OUT_LAYER = 3
OUTPUT_LABELS = {
    OUT_MASK: _("Layer mask"),
    OUT_SELECTION: _("Selection"),
    OUT_CHANNEL: _("Alpha channel"),
    OUT_LAYER: _("New grayscale layer"),
}

# 预设：points 为归一化控制点，smooth 决定折线还是平滑样条
PRESETS = {
    'identity': dict(
        points=[(0.0, 0.0), (1.0, 1.0)], smooth=True),
    'blend-if': dict(
        points=[(0.0, 0.0), (0.2, 0.0), (0.4, 1.0),
                (0.6, 1.0), (0.8, 0.0), (1.0, 0.0)], smooth=False),
    'blend-if-smooth': dict(
        points=[(0.0, 0.0), (0.2, 0.0), (0.4, 1.0),
                (0.6, 1.0), (0.8, 0.0), (1.0, 0.0)], smooth=True),
    'lights-1': dict(points=[(0.0, 0.0), (0.5, 0.0), (1.0, 1.0)], smooth=True),
    'lights-2': dict(points=[(0.0, 0.0), (0.625, 0.0), (1.0, 1.0)], smooth=True),
    'lights-3': dict(points=[(0.0, 0.0), (0.75, 0.0), (1.0, 1.0)], smooth=True),
    'darks-1': dict(points=[(0.0, 1.0), (0.5, 1.0), (1.0, 0.0)], smooth=True),
    'darks-2': dict(points=[(0.0, 1.0), (0.375, 1.0), (1.0, 0.0)], smooth=True),
    'darks-3': dict(points=[(0.0, 1.0), (0.25, 1.0), (1.0, 0.0)], smooth=True),
    'midtones': dict(
        points=[(0.0, 0.0), (0.25, 0.0), (0.5, 1.0),
                (0.75, 0.0), (1.0, 0.0)], smooth=True),
    'shadows-highlights': dict(
        points=[(0.0, 1.0), (0.2, 0.0), (0.8, 0.0), (1.0, 1.0)], smooth=True),
}
PRESET_LABELS = {
    'identity': _("Identity (all visible)"),
    'blend-if': _("Blend If sliders (linear)"),
    'blend-if-smooth': _("Blend If (smooth)"),
    'lights-1': _("Lights 1"),
    'lights-2': _("Lights 2"),
    'lights-3': _("Lights 3"),
    'darks-1': _("Darks 1"),
    'darks-2': _("Darks 2"),
    'darks-3': _("Darks 3"),
    'midtones': _("Midtones"),
    'shadows-highlights': _("Shadows & highlights"),
}


def _clamp01(v):
    return 0.0 if v < 0.0 else (1.0 if v > 1.0 else v)


def normalize_points(points):
    """排序、去重、按曲线内核上限截断，并保证左右端点落在 0 与 1。"""
    pts = [(_clamp01(float(x)), _clamp01(float(y)))
           for x, y in (points or [])]
    pts.sort(key=lambda p: p[0])
    dedup = []
    for x, y in pts:
        if dedup and abs(x - dedup[-1][0]) < 1e-9:
            dedup[-1] = (x, y)
        else:
            dedup.append((x, y))
    pts = dedup[:CM.MAX_POINTS]
    if not pts or pts[0][0] > 1e-9:
        pts.insert(0, (0.0, 0.0 if not pts else pts[0][1]))
    if len(pts) < 2 or (pts[-1][0] < 1.0 - 1e-9
                        and len(pts) < CM.MAX_POINTS):
        pts.append((1.0, pts[-1][1] if pts else 0.0))
    pts[0] = (0.0, pts[0][1])
    pts[-1] = (1.0, pts[-1][1])
    return pts


def curve_from_sliders(l1, l2, r1, r2):
    """PS 四段滑杆 → 等价的折线控制点。"""
    l1, l2 = _clamp01(l1), _clamp01(l2)
    r1, r2 = _clamp01(r1), _clamp01(r2)
    return normalize_points([(0.0, 0.0), (l1, 0.0), (l2, 1.0),
                             (r1, 1.0), (r2, 0.0), (1.0, 0.0)])


def default_params():
    return dict(source='gray', curve=list(PRESETS['identity']['points']),
                smooth=True, invert=False, blur=0, preset='identity')


def parse_params(text):
    """解析 PDB 的 params 字符串；未知键忽略，非法值抛 ValueError。

    curve 的控制点串本身含空格，支持两种写法：
      curve=0,0;0.5,0;1,1  或  curve=0,0 0.5,0 1,1
    因此遇到一个没有 '=' 但形如 x,y 的续 token 时，归到上一个 curve 里。
    """
    p = default_params()
    p['curve'] = list(PRESETS['identity']['points'])
    p['preset'] = ''
    curve_tokens = []
    for tok in (text or '').replace(';', ' ').split():
        if '=' not in tok:
            if curve_tokens and ',' in tok:
                curve_tokens.append(tok)
            continue
        k, v = tok.split('=', 1)
        if k not in ('source', 'curve', 'smooth', 'invert', 'blur', 'preset'):
            continue
        if k == 'source':
            if v not in SOURCES:
                raise ValueError(_("Unknown source: %s") % v)
            p[k] = v
        elif k == 'curve':
            curve_tokens = [v]
            p['preset'] = ''
        elif k == 'preset':
            if v not in PRESETS:
                raise ValueError(_("Unknown preset: %s") % v)
            p['preset'] = v
            p['curve'] = list(PRESETS[v]['points'])
            p['smooth'] = PRESETS[v]['smooth']
        elif k in ('smooth', 'invert'):
            p[k] = v.lower() in ('1', 'true', 'yes', 'on')
        elif k == 'blur':
            p[k] = max(0, min(8, int(v)))
    if curve_tokens:
        pts = CM.parse_points(' '.join(curve_tokens))
        if not pts:
            raise ValueError(_("Invalid curve: %s") % ' '.join(curve_tokens))
        p['curve'] = normalize_points(pts)
        p['preset'] = ''
    if not p['preset']:
        for key, cfg in PRESETS.items():
            if cfg['smooth'] == p['smooth'] and cfg['points'] == p['curve']:
                p['preset'] = key
                break
    return p


def format_params(p):
    return ' '.join([
        'source=%s' % p['source'],
        'curve=%s' % ';'.join('%.4f,%.4f' % (x, y)
                              for x, y in normalize_points(p['curve'])),
        'smooth=%d' % (1 if p['smooth'] else 0),
        'invert=%d' % (1 if p['invert'] else 0),
        'blur=%d' % int(p['blur']),
    ])


def build_lut(points, smooth=True):
    """控制点 → 1024 项 LUT。平滑走公共曲线内核，线性走严格折线。"""
    pts = normalize_points(points)
    if smooth:
        lut, _identity = CM.build(pts)
        return lut
    lut = []
    seg = 0
    n = len(pts)
    for i in range(CM.LUT_N):
        v = i / (CM.LUT_N - 1)
        while seg < n - 2 and v > pts[seg + 1][0]:
            seg += 1
        x0, y0 = pts[seg]
        x1, y1 = pts[seg + 1]
        h = x1 - x0
        lut.append(_clamp01(y0 + (v - x0) / h * (y1 - y0))
                   if h > 1e-12 else _clamp01(y1))
    return lut


def source_values(image, drawable, source, stride=1):
    """读图层浮点像素，算出源色调 (w, h, array('f'))。"""
    w, h = drawable.get_width(), drawable.get_height()
    rect = Gegl.Rectangle.new(0, 0, w, h)
    raw = drawable.get_buffer().get(rect, 1.0, "R'G'B'A float",
                                    Gegl.AbyssPolicy.NONE)
    pixels = array.array('f')
    pixels.frombytes(bytes(raw))
    stride = max(1, int(stride))
    ow = (w + stride - 1) // stride
    oh = (h + stride - 1) // stride
    vals = array.array('f', [0.0]) * (ow * oh)
    if source == 'gray':
        for oy in range(oh):
            sy = oy * stride
            row, drow = sy * w, oy * ow
            for ox in range(ow):
                i = (row + ox * stride) * 4
                vals[drow + ox] = (0.2126 * pixels[i] +
                                   0.7152 * pixels[i + 1] +
                                   0.0722 * pixels[i + 2])
    elif source in ('red', 'green', 'blue', 'alpha'):
        ci = {'red': 0, 'green': 1, 'blue': 2, 'alpha': 3}[source]
        for oy in range(oh):
            row, drow = oy * stride * w, oy * ow
            for ox in range(ow):
                vals[drow + ox] = pixels[(row + ox * stride) * 4 + ci]
    else:
        raise ValueError(_("Unknown source: %s") % source)
    return ow, oh, vals


def _blur_bytes(data, w, h, radius):
    """可分离盒式模糊（半径 0..8），在字节域做。"""
    radius = max(0, min(8, int(radius)))
    if radius <= 0:
        return data
    tmp = bytearray(len(data))
    out = bytearray(len(data))
    for y in range(h):
        row = y * w
        for x in range(w):
            acc = n = 0
            for k in range(-radius, radius + 1):
                xx = x + k
                if 0 <= xx < w:
                    acc += data[row + xx]
                    n += 1
            tmp[row + x] = acc // n
    for y in range(h):
        for x in range(w):
            acc = n = 0
            for k in range(-radius, radius + 1):
                yy = y + k
                if 0 <= yy < h:
                    acc += tmp[yy * w + x]
                    n += 1
            out[y * w + x] = acc // n
    return bytes(out)


def compute_mask(image, drawable, p, stride=1):
    """返回 (w, h, mask_bytes)；预览与正式输出共用。"""
    if drawable is None or not isinstance(drawable, Gimp.Layer):
        raise ValueError(_("Select a raster layer first"))
    w, h, vals = source_values(image, drawable, p['source'], stride)
    lut = build_lut(p['curve'], p['smooth'])
    inv = bool(p['invert'])
    out = bytearray(len(vals))
    for i, v in enumerate(vals):
        y = CM.sample(lut, v)
        if inv:
            y = 1.0 - y
        out[i] = int(_clamp01(y) * 255.0 + 0.5)
    return w, h, _blur_bytes(bytes(out), w, h, p['blur'])


def _grey_layer_bytes(data, w, h):
    buf = bytearray(w * h * 4)
    for i, v in enumerate(data):
        j = i * 4
        buf[j] = buf[j + 1] = buf[j + 2] = v
        buf[j + 3] = 255
    return bytes(buf)


def _alpha_layer_bytes(data, w, h):
    buf = bytearray(w * h * 4)
    for i, v in enumerate(data):
        j = i * 4
        buf[j] = buf[j + 1] = buf[j + 2] = 255
        buf[j + 3] = v
    return bytes(buf)


def _select(image, lay):
    if lay is not None:
        try:
            image.set_selected_layers([lay])
        except Exception:
            pass


def apply_mask(image, drawable, p, output=OUT_MASK, name=None):
    """把算好的蒙版写到指定输出，返回 (成功?, 状态文字)。"""
    try:
        w, h, data = compute_mask(image, drawable, p, stride=1)
    except Exception as exc:
        return False, str(exc)
    rect = Gegl.Rectangle.new(0, 0, w, h)
    label = name or _("Blend Range Curve")
    if output == OUT_MASK:
        mask = drawable.get_mask()
        if mask is None:
            mask = drawable.create_mask(Gimp.AddMaskType.WHITE)
            drawable.add_mask(mask)
        mask.get_buffer().set(rect, "Y u8", data)
    elif output == OUT_SELECTION:
        tmp = Gimp.Layer.new(image, "__lb_brc_sel__", w, h,
                             Gimp.ImageType.RGBA_IMAGE, 100.0,
                             Gimp.LayerMode.NORMAL)
        off = drawable.get_offsets()
        image.insert_layer(tmp, None, 0)
        try:
            tmp.set_offsets(off[1], off[2])
            tmp.get_buffer().set(rect, "R'G'B'A u8",
                                 _alpha_layer_bytes(data, w, h))
            ok = image.select_item(Gimp.ChannelOps.REPLACE, tmp)
        finally:
            image.remove_layer(tmp)
        if not ok:
            return False, _("Could not load mask as selection")
    elif output == OUT_CHANNEL:
        ch = Gimp.Channel.new(image, label, w, h, 100.0,
                              Gegl.Color.new("blue"))
        image.insert_channel(ch, None, 0)
        ch.get_buffer().set(rect, "Y u8", data)
    elif output == OUT_LAYER:
        lay = Gimp.Layer.new(image, label, w, h, Gimp.ImageType.RGBA_IMAGE,
                             100.0, Gimp.LayerMode.NORMAL)
        off = drawable.get_offsets()
        image.insert_layer(lay, None, 0)
        lay.set_offsets(off[1], off[2])
        lay.get_buffer().set(rect, "R'G'B'A u8",
                             _grey_layer_bytes(data, w, h))
        _select(image, lay)
    else:
        return False, _("Unknown output: %s") % output
    return True, _("Done: %s") % OUTPUT_LABELS.get(output, str(output))


def run_apply(image, drawable, p, output=OUT_MASK, name=None):
    try:
        image.undo_group_start()
    except Exception:
        pass
    try:
        ok, msg = apply_mask(image, drawable, p, output, name)
    except Exception as exc:
        ok, msg = False, "%s failed: %s" % (PROC_NAME, exc)
    finally:
        try:
            image.undo_group_end()
        except Exception:
            pass
        try:
            Gimp.displays_flush()
        except Exception:
            pass
    return ok, msg


# ---------------------------------------------------------------------------
# 预览（画布临时层 + 缩略图）
# ---------------------------------------------------------------------------
def _surface_from_bytes(data, w, h):
    """灰度字节 → (cairo surface, bytearray)；bytearray 必须留住防止被回收。"""
    if cairo is None or not data:
        return None, None
    buf = bytearray(w * h * 4)
    for i, v in enumerate(data):
        j = i * 4
        buf[j] = buf[j + 1] = buf[j + 2] = v
        buf[j + 3] = 255
    surf = cairo.ImageSurface.create_for_data(buf, cairo.FORMAT_RGB24,
                                              w, h, w * 4)
    return surf, buf


class _Preview:
    def __init__(self, image, drawable):
        self.image = image
        self.drawable = drawable
        self.enabled = (drawable is not None
                        and isinstance(drawable, Gimp.Layer)
                        and cairo is not None)
        self.layer = None
        self.collect = None
        self.thumbs = {}
        self.pending = False

    def add_thumb(self, key, area):
        self.thumbs[key] = {'area': area, 'surf': None, 'buf': None,
                            'w': 0, 'h': 0}

    def draw(self, area, cr, key):
        t = self.thumbs.get(key)
        w = area.get_allocated_width()
        h = area.get_allocated_height()
        if w <= 0 or h <= 0:
            return False
        cr.set_source_rgba(0.5, 0.5, 0.5, 0.10)
        ST.round_path(cr, 0.5, 0.5, w - 1.0, h - 1.0, 5)
        cr.fill()
        if t is not None and t['surf'] is not None and t['w'] and t['h']:
            scale = min(float(w) / t['w'], float(h) / t['h'])
            dw, dh = max(1, int(t['w'] * scale)), max(1, int(t['h'] * scale))
            cr.save()
            cr.translate((w - dw) / 2.0, (h - dh) / 2.0)
            cr.scale(dw / float(t['w']), dh / float(t['h']))
            cr.set_source_surface(t['surf'], 0, 0)
            cr.paint()
            cr.restore()
        cr.set_source_rgba(0.5, 0.5, 0.5, 0.35)
        cr.set_line_width(1.0)
        ST.round_path(cr, 0.5, 0.5, w - 1.0, h - 1.0, 5)
        cr.stroke()
        return False

    def _set_thumb(self, key, data, w, h):
        t = self.thumbs.get(key)
        if t is None:
            return
        t['surf'], t['buf'] = _surface_from_bytes(data, w, h)
        t['w'], t['h'] = w, h
        t['area'].queue_draw()

    def _remove_layer(self):
        lay = self.layer
        self.layer = None
        if lay is None:
            return
        self.image.undo_disable()
        try:
            self.image.remove_layer(lay)
        except Exception:
            pass
        finally:
            self.image.undo_enable()
        try:
            Gimp.displays_flush()
        except Exception:
            pass

    def set_enabled(self, on):
        self.enabled = bool(on) and cairo is not None
        if not self.enabled:
            self._remove_layer()
            for key in self.thumbs:
                self.thumbs[key]['surf'] = None
                self.thumbs[key]['area'].queue_draw()
        self.refresh_now()

    def _show_layer(self, w, h, data):
        self._remove_layer()
        self.image.undo_disable()
        try:
            lay = Gimp.Layer.new(self.image, PREVIEW_LAYER_NAME, w, h,
                                 Gimp.ImageType.RGBA_IMAGE, 100.0,
                                 Gimp.LayerMode.NORMAL)
            off = self.drawable.get_offsets()
            self.image.insert_layer(lay, None, 0)
            lay.set_offsets(off[1], off[2])
            lay.get_buffer().set(Gegl.Rectangle.new(0, 0, w, h),
                                 "R'G'B'A u8", _grey_layer_bytes(data, w, h))
            self.layer = lay
        finally:
            self.image.undo_enable()
        try:
            Gimp.displays_flush()
        except Exception:
            pass

    def refresh_now(self):
        self.pending = False
        self.refresh()

    def schedule(self):
        if self.pending or not self.enabled:
            return
        self.pending = True
        GLib.timeout_add(140, self.refresh)

    def refresh(self):
        if self.collect is None or not self.enabled:
            self.pending = False
            return False
        p = self.collect()
        if p is None:
            self.pending = False
            return False
        dw, dh = self.drawable.get_width(), self.drawable.get_height()
        stride = max(1, int(round(max(dw, dh) / 320.0)))
        w, h, sv = source_values(self.image, self.drawable, p['source'], stride)
        self._set_thumb('src', bytes(int(_clamp01(v) * 255.0 + 0.5)
                                     for v in sv), w, h)
        mw, mh, mask = compute_mask(self.image, self.drawable, p, stride)
        self._set_thumb('mask', mask, mw, mh)
        self._show_layer(mw, mh, mask)
        self.pending = False
        return False


# ---------------------------------------------------------------------------
# 可编辑曲线画布
# ---------------------------------------------------------------------------
CURVE_SIZE = 300
CURVE_PAD = 20
CURVE_HIT = 10.0


class CurveCanvas:
    """一维可见度曲线画布：左键加点 / 拖点，右键删中间点。"""

    def __init__(self, points, smooth, on_change):
        self.points = normalize_points(points)
        self.smooth = bool(smooth)
        self.on_change = on_change
        self.drag = None
        self.area = Gtk.DrawingArea.new()
        self.area.set_size_request(CURVE_SIZE, CURVE_SIZE)
        self.area.set_hexpand(True)
        self.area.add_events(Gdk.EventMask.BUTTON_PRESS_MASK |
                             Gdk.EventMask.POINTER_MOTION_MASK |
                             Gdk.EventMask.BUTTON_RELEASE_MASK)
        self.area.connect('draw', self.draw)
        self.area.connect('button-press-event', self.on_press)
        self.area.connect('motion-notify-event', self.on_motion)
        self.area.connect('button-release-event', self.on_release)
        self.area.connect('realize', self._on_realize)

    def _on_realize(self, _area):
        win = self.area.get_window()
        if win is not None:
            win.set_cursor(Gdk.Cursor.new_from_name(
                Gdk.Display.get_default(), "crosshair"))

    def geom(self):
        aw = self.area.get_allocated_width()
        ah = self.area.get_allocated_height()
        if aw <= 1 or ah <= 1:
            aw = ah = CURVE_SIZE
        side = max(1.0, min(aw, ah) - 2 * CURVE_PAD)
        return (aw - side) / 2.0, (ah - side) / 2.0, side

    def hit_index(self, mx, my):
        x0, y0, side = self.geom()
        best, bd = None, CURVE_HIT * CURVE_HIT
        for i, (x, y) in enumerate(self.points):
            dx = x0 + x * side - mx
            dy = y0 + (1.0 - y) * side - my
            d = dx * dx + dy * dy
            if d <= bd:
                best, bd = i, d
        return best

    def to_data(self, mx, my):
        x0, y0, side = self.geom()
        return (_clamp01((mx - x0) / side),
                _clamp01(1.0 - (my - y0) / side))

    def set_points(self, points):
        self.points = normalize_points(points)
        self.drag = None
        self.area.queue_draw()

    def get_points(self):
        return [tuple(p) for p in self.points]

    def draw(self, _area, cr):
        if cairo is None:
            return False
        x0, y0, side = self.geom()
        cr.save()
        ST.round_path(cr, x0, y0, side, side, 5)
        cr.clip()
        # 横轴源色调渐变底
        for i in range(64):
            v = i / 63.0
            cr.set_source_rgb(v, v, v)
            cr.rectangle(x0 + side * v, y0, side / 63.0 + 1.0, side)
            cr.fill()
        cr.set_source_rgba(0.0, 0.0, 0.0, 0.30)
        cr.rectangle(x0, y0, side, side)
        cr.fill()
        # 4×4 网格
        cr.set_source_rgba(1.0, 1.0, 1.0, 0.16)
        cr.set_line_width(1.0)
        for k in (1, 2, 3):
            o = side * k / 4.0
            cr.move_to(x0 + o, y0)
            cr.line_to(x0 + o, y0 + side)
            cr.move_to(x0, y0 + o)
            cr.line_to(x0 + side, y0 + o)
            cr.stroke()
        # 恒等参考线
        cr.set_source_rgba(1.0, 1.0, 1.0, 0.22)
        cr.set_dash([3.0, 3.0])
        cr.move_to(x0, y0 + side)
        cr.line_to(x0 + side, y0)
        cr.stroke()
        cr.set_dash([])
        # 曲线本体
        lut = build_lut(self.points, self.smooth)
        cr.set_source_rgb(0.99, 0.78, 0.24)
        cr.set_line_width(2.2)
        for i in range(CM.LUT_N):
            x = x0 + i / (CM.LUT_N - 1) * side
            y = y0 + (1.0 - lut[i]) * side
            if i == 0:
                cr.move_to(x, y)
            else:
                cr.line_to(x, y)
        cr.stroke()
        # 控制点：端点方形、中间圆形
        for i, (x, y) in enumerate(self.points):
            cx = x0 + x * side
            cy = y0 + (1.0 - y) * side
            cr.set_source_rgb(1.0, 1.0, 1.0)
            cr.set_line_width(1.5)
            if i == 0 or i == len(self.points) - 1:
                cr.rectangle(cx - 4.0, cy - 4.0, 8.0, 8.0)
                cr.fill_preserve()
                cr.stroke()
            else:
                cr.arc(cx, cy, 4.5, 0.0, 2.0 * 3.141592653589793)
                cr.fill_preserve()
                cr.stroke()
        cr.restore()
        ST.round_path(cr, x0, y0, side, side, 5)
        cr.set_source_rgba(0.5, 0.5, 0.5, 0.45)
        cr.set_line_width(1.0)
        cr.stroke()
        return False

    def on_press(self, _area, ev):
        idx = self.hit_index(ev.x, ev.y)
        if ev.button == 3:                  # 右键先于其它按钮：只删中间点
            if idx is not None and 0 < idx < len(self.points) - 1:
                self.points.pop(idx)
                self.on_change()
            return True
        if ev.button != 1:
            return False
        if idx is None:
            x, y = self.to_data(ev.x, ev.y)
            if len(self.points) >= CM.MAX_POINTS:
                return True
            self.points.append((x, y))
            self.points.sort(key=lambda p: p[0])
            idx = min(range(len(self.points)),
                      key=lambda i: abs(self.points[i][0] - x))
        self.drag = idx
        self.area.grab_focus()
        self.area.queue_draw()
        self.on_change()
        return True

    def on_motion(self, _area, ev):
        if self.drag is None:
            return False
        i = self.drag
        x, y = self.to_data(ev.x, ev.y)
        if i == 0:
            x = 0.0
        elif i == len(self.points) - 1:
            x = 1.0
        else:
            x = min(max(x, self.points[i - 1][0] + 1e-3),
                    self.points[i + 1][0] - 1e-3)
        self.points[i] = (x, y)
        self.area.queue_draw()
        self.on_change()
        return True

    def on_release(self, _area, _ev):
        self.drag = None
        return True


def _slider(label_text, lo, hi, step, val, on_change, digits=2):
    row = Gtk.Box.new(Gtk.Orientation.HORIZONTAL, 8)
    lab = ST.label(label_text, cls='lb-dim')
    lab.set_size_request(110, -1)
    scale = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, lo, hi, step)
    scale.set_hexpand(True)
    scale.set_draw_value(False)
    scale.set_digits(digits)
    scale.set_value(val)
    val_lab = ST.label('', cls='lb-dim')
    val_lab.set_size_request(52, -1)

    def fmt():
        val_lab.set_label(('%%.%df' % digits) % scale.get_value())

    fmt()
    scale.connect('value-changed',
                  lambda *_a: (fmt(), on_change(scale.get_value())))
    row.add(lab)
    row.add(scale)
    row.add(val_lab)
    return row, scale


def build_dialog(image=None, drawable=None):
    """构建对话框但不 run()：无头回归可直接取 ctx 调 compute/apply。"""
    ST.install_css()
    dlg = Gtk.Dialog.new()
    dlg.get_style_context().add_class('lb-dialog')
    dlg.set_title(_("Blend Range Curve"))
    dlg.add_button(_("_Close"), Gtk.ResponseType.CLOSE)
    try:
        ST._style_action_buttons(dlg, adaptive=True)
    except Exception:
        pass

    box = dlg.get_content_area()
    box.add(ST.header("BR", _("Blend Range Curve"),
                      _("Affinity-style Blend Ranges: shape visibility with a curve")))
    box.add(ST.label(_("Horizontal axis is the source tone, vertical axis is "
                       "visibility. Left-click to add / drag a point, "
                       "right-click to remove it."), cls='lb-dim'))

    p = default_params()
    ctx = {'image': image, 'drawable': drawable, 'params': p,
           'last': [None, None]}
    status = ST.label('', cls='lb-dim')
    ctx['status'] = status
    prev = _Preview(image, drawable)
    ctx['preview'] = prev

    main = Gtk.Box.new(Gtk.Orientation.HORIZONTAL, 10)
    left = Gtk.Box.new(Gtk.Orientation.VERTICAL, 8)
    left.set_hexpand(True)

    # 源与预设
    src_card = ST.card(8)
    src_card.add(ST.sect(_("Source & Preset")))
    src_row = Gtk.Box.new(Gtk.Orientation.HORIZONTAL, 8)
    src_row.add(ST.label(_("Source"), cls='lb-dim'))
    src_cb = Gtk.ComboBoxText.new()
    for key in SOURCES:
        src_cb.append(key, SOURCE_LABELS[key])
    src_cb.set_active_id(p['source'])
    src_row.add(src_cb)
    src_row.add(ST.label(_("Preset"), cls='lb-dim'))
    preset_cb = Gtk.ComboBoxText.new()
    preset_cb.append('', _("Custom"))
    for key, lab in PRESET_LABELS.items():
        preset_cb.append(key, lab)
    preset_cb.set_active_id(p['preset'])
    src_row.add(preset_cb)
    src_card.add(src_row)

    def trigger():
        prev.schedule()

    guard = [False]

    def on_preset(*_a):
        if guard[0]:
            return
        key = preset_cb.get_active_id()
        if key and key in PRESETS:
            cfg = PRESETS[key]
            p['curve'] = list(cfg['points'])
            p['smooth'] = cfg['smooth']
            p['preset'] = key
            guard[0] = True
            canvas.set_points(p['curve'])
            smooth_cb.set_active(bool(p['smooth']))
            guard[0] = False
            canvas.smooth = p['smooth']
            canvas.area.queue_draw()
            trigger()

    src_cb.connect('changed', lambda *_a: (
        p.update(source=src_cb.get_active_id() or 'gray'), trigger()))
    preset_cb.connect('changed', on_preset)
    left.add(src_card)

    # 曲线画布
    curve_card = ST.card(8)
    curve_card.add(ST.sect(_("Visibility Curve")))

    def on_curve_change():
        p['curve'] = canvas.get_points()
        p['preset'] = ''
        guard[0] = True
        preset_cb.set_active_id('')
        guard[0] = False
        trigger()

    canvas = CurveCanvas(p['curve'], p['smooth'], on_curve_change)
    ctx['canvas'] = canvas
    curve_card.add(canvas.area)

    smooth_cb = Gtk.CheckButton.new_with_label(_("Smooth curve"))
    smooth_cb.set_active(p['smooth'])
    smooth_cb.connect('toggled', lambda *_a: (
        p.update(smooth=smooth_cb.get_active(), preset=''),
        guard[0] or preset_cb.set_active_id(''),
        canvas.__setattr__('smooth', p['smooth']),
        canvas.area.queue_draw(),
        trigger()))
    curve_card.add(smooth_cb)
    inv_cb = Gtk.CheckButton.new_with_label(_("Invert mask"))
    inv_cb.set_active(p['invert'])
    inv_cb.connect('toggled', lambda *_a: (
        p.update(invert=inv_cb.get_active()), trigger()))
    curve_card.add(inv_cb)
    left.add(curve_card)

    # 修改与输出
    out_card = ST.card(8)
    out_card.add(ST.sect(_("Modify & Output")))
    row, _blur_s = _slider(_("Blur radius"), 0, 8, 1, p['blur'],
                           lambda v: (p.update(blur=int(v)), trigger()),
                           digits=0)
    out_card.add(row)
    out_row = Gtk.Box.new(Gtk.Orientation.HORIZONTAL, 8)
    out_row.add(ST.label(_("Send to"), cls='lb-dim'))
    out_cb = Gtk.ComboBoxText.new()
    for key in (OUT_MASK, OUT_SELECTION, OUT_CHANNEL, OUT_LAYER):
        out_cb.append(str(key), OUTPUT_LABELS[key])
    out_cb.set_active_id(str(OUT_MASK))
    out_row.add(out_cb)
    out_card.add(out_row)

    def on_apply(_btn):
        ok, msg = run_apply(image, drawable, dict(p),
                            int(out_cb.get_active_id() or str(OUT_MASK)))
        status.set_label(msg)
        return ok

    apply_btn = Gtk.Button.new_with_label(_("Create mask"))
    apply_btn.get_style_context().add_class('suggested-action')
    apply_btn.connect('clicked', on_apply)
    ctx['apply'] = apply_btn
    out_card.add(apply_btn)
    left.add(out_card)
    main.add(left)

    # 右侧竖排预览
    right = Gtk.Box.new(Gtk.Orientation.VERTICAL, 8)
    prev_cb = Gtk.CheckButton.new_with_label(_("Live preview"))
    prev_cb.set_active(True)
    prev_cb.connect('toggled', lambda *_a: prev.set_enabled(prev_cb.get_active()))
    right.add(prev_cb)
    for key, title in (('src', _("Source preview")),
                       ('mask', _("Mask preview"))):
        pcard = ST.card(8)
        pcard.add(ST.sect(title))
        area = Gtk.DrawingArea.new()
        area.set_size_request(160, 120)
        area.connect('draw', prev.draw, key)
        prev.add_thumb(key, area)
        pcard.add(area)
        right.add(pcard)
    main.add(right)

    box.add(main)
    box.add(status)
    dlg.set_default_size(760, 760)
    prev.collect = lambda: dict(p)
    if prev.enabled:
        prev.refresh_now()
    return dlg, ctx


def show_dialog(procedure, image, drawable):
    dlg, ctx = build_dialog(image, drawable)
    dlg.show_all()
    ctx['preview'].set_enabled(True)
    ST.attach_dialog(dlg, PROC_NAME)
    try:
        response = dlg.run()
    finally:
        ctx['preview'].set_enabled(False)
        ctx['preview']._remove_layer()
        dlg.destroy()
    return response != Gtk.ResponseType.CANCEL


class BlendRangeCurvePlugin(Gimp.PlugIn):

    def do_set_i18n(self, procname):
        return True, 'gegl-color-ops', None

    def do_query_procedures(self):
        return [PROC_NAME]

    def do_create_procedure(self, name):
        procedure = Gimp.ImageProcedure.new(
            self, name, Gimp.PDBProcType.PLUGIN, self.run, None)
        procedure.set_image_types('RGB* GRAY*')
        procedure.set_sensitivity_mask(Gimp.ProcedureSensitivityMask.DRAWABLE)
        procedure.set_menu_label(_("Blend Range Curve…"))
        procedure.set_documentation(
            _("Affinity-style blend ranges: shape layer visibility with a curve"),
            _("Build a mask from an editable tonal visibility curve of the "
              "active layer, and send it to a layer mask, selection, alpha "
              "channel or a new grayscale layer."),
            name)
        procedure.set_attribution('SuperMrWang', 'SuperMrWang', '2026')
        procedure.add_string_argument(
            'params', _("Parameters"),
            _("Space-separated key=value: source / curve / smooth / invert / "
              "blur / preset"), '', GObject.ParamFlags.READWRITE)
        out = Gimp.Choice.new()
        out.add(str(OUT_MASK), 0, OUTPUT_LABELS[OUT_MASK],
                _("Add or replace the active layer's mask"))
        out.add(str(OUT_SELECTION), 1, OUTPUT_LABELS[OUT_SELECTION],
                _("Load the mask as the active selection"))
        out.add(str(OUT_CHANNEL), 2, OUTPUT_LABELS[OUT_CHANNEL],
                _("Save the mask as a new alpha channel"))
        out.add(str(OUT_LAYER), 3, OUTPUT_LABELS[OUT_LAYER],
                _("Create a new grayscale layer holding the mask"))
        procedure.add_choice_argument(
            'output', _("Output"), _("Where the mask goes"),
            out, str(OUT_MASK), GObject.ParamFlags.READWRITE)
        procedure.add_menu_path('<Image>/SuperMrWang/Mask/Blend Range Curve')
        return procedure

    def run(self, procedure, run_mode, image, drawables, config, data):
        if image is None:
            return procedure.new_return_values(
                Gimp.PDBStatusType.CALLING_ERROR,
                GLib.Error(_("No image open")))
        drawable = drawables[0] if drawables else None
        try:
            if run_mode == Gimp.RunMode.INTERACTIVE:
                if not show_dialog(procedure, image, drawable):
                    return procedure.new_return_values(
                        Gimp.PDBStatusType.CANCEL, None)
                return procedure.new_return_values(
                    Gimp.PDBStatusType.SUCCESS, None)
            p = parse_params(config.get_property('params') or '')
            output = int(config.get_property('output') or str(OUT_MASK))
            ok, msg = run_apply(image, drawable, p, output)
            if not ok:
                return procedure.new_return_values(
                    Gimp.PDBStatusType.EXECUTION_ERROR, GLib.Error(msg))
            return procedure.new_return_values(
                Gimp.PDBStatusType.SUCCESS, None)
        except Exception as exc:
            return procedure.new_return_values(
                Gimp.PDBStatusType.EXECUTION_ERROR, GLib.Error(str(exc)))


if __name__ == '__main__':
    Gimp.main(BlendRangeCurvePlugin.__gtype__, _sys.argv)
