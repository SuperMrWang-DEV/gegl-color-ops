#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""===========================================================================
 SuperMrWang · 像素值蒙版（Pixel Value Masks）—— GIMP 3 Python 插件
 ---------------------------------------------------------------------------
 purpose   复刻 TK9 Multi-Mask 的核心：按像素值生成 16 位自羽化蒙版。
           源可以是明度 / R / G / B / 色相 / 饱和度 / 自然饱和度 / alpha；
           用黑白点 + 羽化曲线（ramp 或 band）切出暗部、中间调、亮部等范围，
           第二组蒙版可用加 / 减 / 交 / 并 / 差组合，输出为图层蒙版、选区、
           Alpha 通道或灰度像素层。预览与正式执行共用 compute_mask，全程
           读浮点像素，预览和结果都跟图像位深走。
 menu      SuperMrWang → Mask → 像素值蒙版（Pixel Value Masks）…
 usage     选中一个栅格图层 → 菜单项 → 选源 / 预设 / 黑白点 → 点输出。
           PDB 非交互：lb-plugin-pixel-value-mask(image, drawable, params, output)
           params 为空格分隔的 key=value：source / mode / black / white /
           soft / invert / gain / gamma / blur / combo / b-source / b-mode /
           b-black / b-white / b-soft / b-invert；output 为 0..3。
 note      1. 蒙版值域 0..1 浮点，最后量化到 0..255 写回；预览可降采样。
           2. 选区输出走「临时 RGBA 图层 alpha → select_item」，不经过通道，
              避免通道线性 / 选区非线性的 gamma 漂移（见 _shared/mask_io.py）。
           3. 预览临时层 __lb_pvm_preview__ 在关窗时删掉，不动原图层像素。
 license   GPL-3.0-or-later，见工程根目录 LICENSE
 ==========================================================================="""

import array
import os as _os
import sys as _sys

import gi
gi.require_version('Gimp', '3.0')
gi.require_version('Gtk', '3.0')
from gi.repository import Gimp, GLib, GObject, Gegl, Gtk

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

PROC_NAME = 'lb-plugin-pixel-value-mask'
PREVIEW_LAYER_NAME = '__lb_pvm_preview__'

SOURCES = ('luminosity', 'red', 'green', 'blue', 'hue', 'saturation',
           'vibrance', 'alpha')
SOURCE_LABELS = {
    'luminosity': _("Luminosity"),
    'red': _("Red channel"),
    'green': _("Green channel"),
    'blue': _("Blue channel"),
    'hue': _("Hue"),
    'saturation': _("Saturation"),
    'vibrance': _("Vibrance"),
    'alpha': _("Alpha"),
}

COMBINES = ('none', 'add', 'subtract', 'intersect', 'union', 'difference')
COMBINE_LABELS = {
    'none': _("None (mask A only)"),
    'add': _("Add (A + B)"),
    'subtract': _("Subtract (A − B)"),
    'intersect': _("Intersect (A × B)"),
    'union': _("Union (max A, B)"),
    'difference': _("Difference (|A − B|)"),
}

# 输出目标（与 PDB choice 的整数值一致）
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

# TK9 风格的预设：ramp = 黑白点拉伸，band = 两端渐隐的梯形
PRESETS = {
    'full':            dict(mode='ramp', black=0.00, white=1.00, soft=0.40, invert=False),
    'deep-shadows':    dict(mode='ramp', black=0.00, white=0.25, soft=0.65, invert=True),
    'shadows':         dict(mode='ramp', black=0.00, white=0.50, soft=0.60, invert=True),
    'midtones':        dict(mode='band', black=0.25, white=0.75, soft=0.60, invert=False),
    'highlights':      dict(mode='ramp', black=0.50, white=1.00, soft=0.60, invert=False),
    'deep-highlights': dict(mode='ramp', black=0.75, white=1.00, soft=0.65, invert=False),
    'lights-1':        dict(mode='ramp', black=0.50, white=1.00, soft=0.50, invert=False),
    'lights-2':        dict(mode='ramp', black=0.625, white=1.00, soft=0.50, invert=False),
    'lights-3':        dict(mode='ramp', black=0.75, white=1.00, soft=0.50, invert=False),
    'darks-1':         dict(mode='ramp', black=0.00, white=0.75, soft=0.50, invert=True),
    'darks-2':         dict(mode='ramp', black=0.00, white=0.625, soft=0.50, invert=True),
    'darks-3':         dict(mode='ramp', black=0.00, white=0.50, soft=0.50, invert=True),
}
PRESET_LABELS = {
    'full': _("Full range"),
    'deep-shadows': _("Deep shadows"),
    'shadows': _("Shadows"),
    'midtones': _("Midtones"),
    'highlights': _("Highlights"),
    'deep-highlights': _("Deep highlights"),
    'lights-1': _("Lights 1"),
    'lights-2': _("Lights 2"),
    'lights-3': _("Lights 3"),
    'darks-1': _("Darks 1"),
    'darks-2': _("Darks 2"),
    'darks-3': _("Darks 3"),
}


def default_params():
    """返回一份完整的参数字典（A 组 + B 组 + 修改）。"""
    return dict(source='luminosity', mode='ramp', black=0.0, white=1.0,
                soft=0.4, invert=False, gain=1.0, gamma=1.0, blur=0,
                combo='none', b_source='luminosity', b_mode='ramp',
                b_black=0.0, b_white=1.0, b_soft=0.4, b_invert=False)


def parse_params(text):
    """解析 PDB 的 params 字符串，忽略未知键，出错抛 ValueError。"""
    p = default_params()
    for tok in (text or '').split():
        if '=' not in tok:
            continue
        k, v = tok.split('=', 1)
        if k not in p:
            continue
        if k in ('source', 'mode', 'combo', 'b_source', 'b_mode'):
            if v not in SOURCES and k in ('source', 'b_source'):
                raise ValueError(_("Unknown source: %s") % v)
            if v not in ('ramp', 'band') and k in ('mode', 'b_mode'):
                raise ValueError(_("Unknown mode: %s") % v)
            if k == 'combo' and v not in COMBINES:
                raise ValueError(_("Unknown combine: %s") % v)
            p[k] = v
        elif k in ('invert', 'b_invert'):
            p[k] = v.lower() in ('1', 'true', 'yes', 'on')
        elif k == 'blur':
            p[k] = max(0, min(8, int(v)))
        else:
            p[k] = max(0.0, min(1.0, float(v)))
            if k in ('gain', 'gamma'):
                p[k] = max(0.25, min(4.0, float(v)))
    if p['white'] <= p['black']:
        p['white'] = min(1.0, p['black'] + 0.01)
    if p['b_white'] <= p['b_black']:
        p['b_white'] = min(1.0, p['b_black'] + 0.01)
    return p


def format_params(p):
    """与 parse_params 对称的序列化。"""
    keys = ('source', 'mode', 'black', 'white', 'soft', 'invert', 'gain',
            'gamma', 'blur', 'combo', 'b_source', 'b_mode', 'b_black',
            'b_white', 'b_soft', 'b_invert')
    out = []
    for k in keys:
        v = p[k]
        if isinstance(v, bool):
            out.append('%s=%d' % (k, 1 if v else 0))
        elif isinstance(v, float):
            out.append('%s=%.4f' % (k, v))
        else:
            out.append('%s=%s' % (k, v))
    return ' '.join(out)


def _clamp01(v):
    return 0.0 if v < 0.0 else (1.0 if v > 1.0 else v)


def source_values(image, drawable, source, stride=1):
    """读图层像素，算出某个源的值域 (w, h, array('f'))。

    stride>1 时按步长抽样做预览，避免大图卡顿；正式执行 stride=1。
    Gegl 的 "R'G'B'A float" 是 sRGB 编码值（与 PS 亮度蒙版一致）。
    """
    w, h = drawable.get_width(), drawable.get_height()
    rect = Gegl.Rectangle.new(0, 0, w, h)
    raw = drawable.get_buffer().get(rect, 1.0, "R'G'B'A float",
                                    Gegl.AbyssPolicy.NONE)
    # float32 × 4 通道
    pixels = array.array('f')
    pixels.frombytes(bytes(raw))
    stride = max(1, int(stride))
    ow = (w + stride - 1) // stride
    oh = (h + stride - 1) // stride
    vals = array.array('f', [0.0]) * (ow * oh)
    lut = None
    if source == 'luminosity':
        for oy in range(oh):
            sy = oy * stride
            row = sy * w
            drow = oy * ow
            for ox in range(ow):
                i = (row + ox * stride) * 4
                vals[drow + ox] = (0.2126 * pixels[i] + 0.7152 * pixels[i + 1]
                                   + 0.0722 * pixels[i + 2])
    elif source in ('red', 'green', 'blue'):
        ci = {'red': 0, 'green': 1, 'blue': 2}[source]
        for oy in range(oh):
            row = oy * stride * w
            drow = oy * ow
            for ox in range(ow):
                vals[drow + ox] = pixels[(row + ox * stride) * 4 + ci]
    elif source == 'alpha':
        for oy in range(oh):
            row = oy * stride * w
            drow = oy * ow
            for ox in range(ow):
                vals[drow + ox] = pixels[(row + ox * stride) * 4 + 3]
    elif source in ('hue', 'saturation', 'vibrance'):
        for oy in range(oh):
            row = oy * stride * w
            drow = oy * ow
            for ox in range(ow):
                i = (row + ox * stride) * 4
                r, g, b = pixels[i], pixels[i + 1], pixels[i + 2]
                mx = r if r > g else g
                if b > mx:
                    mx = b
                mn = r if r < g else g
                if b < mn:
                    mn = b
                d = mx - mn
                if mx <= 0.0 or d <= 1e-6:
                    sat = 0.0
                    hue = 0.0
                else:
                    sat = d / mx
                    if mx == r:
                        hue = ((g - b) / d) % 6.0
                    elif mx == g:
                        hue = (b - r) / d + 2.0
                    else:
                        hue = (r - g) / d + 4.0
                    hue /= 6.0
                if source == 'hue':
                    vals[drow + ox] = hue
                elif source == 'saturation':
                    vals[drow + ox] = sat
                else:
                    # 自然饱和度：低饱和抬得多，高饱和抬得少
                    vals[drow + ox] = _clamp01(sat * (2.0 - sat))
    else:
        raise ValueError(_("Unknown source: %s") % source)
    return ow, oh, vals


def range_curve(v, mode='ramp', black=0.0, white=1.0, soft=0.4, invert=False):
    """黑白点 + 自羽化曲线，结果 0..1。"""
    span = white - black
    if span <= 1e-6:
        span = 1e-6
    if mode == 'band':
        mid = (black + white) * 0.5
        half = span * 0.5
        t = min(_clamp01((v - black) / half), _clamp01((white - v) / half))
    else:
        t = _clamp01((v - black) / span)
    if soft > 0.0:
        s = t * t * (3.0 - 2.0 * t)
        t = t * (1.0 - soft) + s * soft
    if invert:
        t = 1.0 - t
    return t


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
            acc = 0
            n = 0
            for k in range(-radius, radius + 1):
                xx = x + k
                if xx < 0 or xx >= w:
                    continue
                acc += data[row + xx]
                n += 1
            tmp[row + x] = acc // n
    for y in range(h):
        for x in range(w):
            acc = 0
            n = 0
            for k in range(-radius, radius + 1):
                yy = y + k
                if yy < 0 or yy >= h:
                    continue
                acc += tmp[yy * w + x]
                n += 1
            out[y * w + x] = acc // n
    return bytes(out)


def compute_mask(image, drawable, p, stride=1):
    """返回 (w, h, mask_bytes)；预览与正式输出共用。"""
    if drawable is None or not isinstance(drawable, Gimp.Layer):
        raise ValueError(_("Select a raster layer first"))
    w, h, av = source_values(image, drawable, p['source'], stride)
    black, white, soft = p['black'], p['white'], p['soft']
    inv = p['invert']
    mode = p['mode']
    gain, gamma = p['gain'], p['gamma']
    out = bytearray(len(av))
    for i, v in enumerate(av):
        y = range_curve(v, mode, black, white, soft, inv)
        y = 0.5 + (y - 0.5) * gain
        if y < 0.0:
            y = 0.0
        elif y > 1.0:
            y = 1.0
        if gamma != 1.0:
            y = y ** (1.0 / gamma)
        out[i] = int(y * 255.0 + 0.5)

    if p['combo'] != 'none':
        _bw, _bh, bv = source_values(image, drawable, p['b_source'], stride)
        bblack, bwhite, bsoft = p['b_black'], p['b_white'], p['b_soft']
        binv, bmode = p['b_invert'], p['b_mode']
        op = p['combo']
        for i, v in enumerate(bv):
            b = range_curve(v, bmode, bblack, bwhite, bsoft, binv)
            b = int(b * 255.0 + 0.5)
            a = out[i]
            if op == 'add':
                r = a + b
            elif op == 'subtract':
                r = a - b
            elif op == 'intersect':
                r = (a * b + 127) // 255
            elif op == 'union':
                r = a if a > b else b
            else:                       # difference
                r = abs(a - b)
            out[i] = 0 if r < 0 else (255 if r > 255 else r)

    return w, h, _blur_bytes(bytes(out), w, h, p['blur'])


def _size_for_stride(w, h, max_edge=0):
    if max_edge and max(w, h) > max_edge:
        return max(1, int(round(w * max_edge / float(max(w, h))))), \
               max(1, int(round(h * max_edge / float(max(w, h)))))
    return w, h


def _grey_layer_bytes(data, w, h):
    """灰度蒙版 → RGBA u8（R=G=B=data, A=255），用于新图层 / 预览层。"""
    buf = bytearray(w * h * 4)
    for i, v in enumerate(data):
        j = i * 4
        buf[j] = v
        buf[j + 1] = v
        buf[j + 2] = v
        buf[j + 3] = 255
    return bytes(buf)


def _alpha_layer_bytes(data, w, h):
    """灰度蒙版 → RGBA u8（RGB 白, A=data），用于写回选区。"""
    buf = bytearray(w * h * 4)
    for i, v in enumerate(data):
        j = i * 4
        buf[j] = 255
        buf[j + 1] = 255
        buf[j + 2] = 255
        buf[j + 3] = v
    return bytes(buf)


def apply_mask(image, drawable, p, output=OUT_MASK, name=None):
    """把算好的蒙版写到指定输出，返回 (成功?, 状态文字)。"""
    try:
        w, h, data = compute_mask(image, drawable, p, stride=1)
    except Exception as exc:
        return False, str(exc)
    rect = Gegl.Rectangle.new(0, 0, w, h)
    label = name or _("Pixel Value Mask")
    if output == OUT_MASK:
        mask = drawable.get_mask()
        if mask is None:
            mask = drawable.create_mask(Gimp.AddMaskType.WHITE)
            drawable.add_mask(mask)
        mask.get_buffer().set(rect, "Y u8", data)
    elif output == OUT_SELECTION:
        tmp = Gimp.Layer.new(image, "__lb_pvm_sel__", w, h,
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


def _select(image, lay):
    if lay is not None:
        try:
            image.set_selected_layers([lay])
        except Exception:
            pass


def run_apply(image, drawable, p, output=OUT_MASK, name=None):
    """包一层 undo group 的执行入口。"""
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
# 预览（临时层 + 缩略图）
# ---------------------------------------------------------------------------
def _surface_from_bytes(data, w, h):
    """灰度字节 → (cairo surface, bytearray)；bytearray 必须留住防止被回收。"""
    if cairo is None or not data:
        return None, None
    buf = bytearray(w * h * 4)
    for i, v in enumerate(data):
        j = i * 4
        buf[j] = v
        buf[j + 1] = v
        buf[j + 2] = v
        buf[j + 3] = 255
    surf = cairo.ImageSurface.create_for_data(buf, cairo.FORMAT_RGB24,
                                              w, h, w * 4)
    return surf, buf


class _Preview:
    """画布上的灰度蒙版临时层 + 对话框里的源 / 结果缩略图。"""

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
        self.active = []
        try:
            self.active = list(image.get_selected_layers() or [])
        except Exception:
            pass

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
    scale.connect('value-changed', lambda *_a: (fmt(), on_change(scale.get_value())))
    row.add(lab)
    row.add(scale)
    row.add(val_lab)
    return row, scale


def build_dialog(image=None, drawable=None):
    """构建对话框但不 run()：无头回归可直接取 ctx 调 compute/apply。"""
    ST.install_css()
    dlg = Gtk.Dialog.new()
    dlg.get_style_context().add_class('lb-dialog')
    dlg.set_title(_("Pixel Value Masks"))
    dlg.add_button(_("_Close"), Gtk.ResponseType.CLOSE)
    try:
        ST._style_action_buttons(dlg, adaptive=True)
    except Exception:
        pass

    box = dlg.get_content_area()
    box.add(ST.header("PV", _("Pixel Value Masks"),
                      _("TK9-style pixel-value masks with self-feathering")))
    box.add(ST.label(_("Pick a source and a tonal range, then choose where to "
                       "send the mask. Preview updates live."), cls='lb-dim'))

    p = default_params()
    ctx = {'image': image, 'drawable': drawable, 'params': p,
           'last': [None, None]}
    status = ST.label('', cls='lb-dim')
    ctx['status'] = status
    prev = _Preview(image, drawable)
    ctx['preview'] = prev

    # 左侧两列：控件 + 右侧竖排预览
    main = Gtk.Box.new(Gtk.Orientation.HORIZONTAL, 10)
    main.set_spacing(10)
    left = Gtk.Box.new(Gtk.Orientation.VERTICAL, 8)
    right = Gtk.Box.new(Gtk.Orientation.VERTICAL, 8)
    right.set_size_request(190, -1)
    main.pack_start(left, True, True, 0)
    main.pack_start(right, False, False, 0)

    def trigger():
        prev.collect = lambda: dict(ctx['params'])
        prev.schedule()

    # --- 源与范围 ---
    card = ST.card(8)
    card.add(ST.sect(_("Source & Range")))
    src_row = Gtk.Box.new(Gtk.Orientation.HORIZONTAL, 8)
    src_row.add(ST.label(_("Source"), cls='lb-dim'))
    src_cb = Gtk.ComboBoxText.new()
    for k in SOURCES:
        src_cb.append(k, SOURCE_LABELS[k])
    src_cb.set_active_id(p['source'])
    src_row.add(src_cb)
    card.add(src_row)

    preset_row = Gtk.Box.new(Gtk.Orientation.HORIZONTAL, 8)
    preset_row.add(ST.label(_("Preset"), cls='lb-dim'))
    preset_cb = Gtk.ComboBoxText.new()
    preset_cb.append('', _("Custom"))
    for k, lab in PRESET_LABELS.items():
        preset_cb.append(k, lab)
    preset_cb.set_active_id('full')
    preset_row.add(preset_cb)
    card.add(preset_row)

    mode_row = Gtk.Box.new(Gtk.Orientation.HORIZONTAL, 8)
    mode_row.add(ST.label(_("Curve"), cls='lb-dim'))
    mode_cb = Gtk.ComboBoxText.new()
    mode_cb.append('ramp', _("Ramp (black → white)"))
    mode_cb.append('band', _("Band (midtones)"))
    mode_cb.set_active_id('ramp')
    mode_row.add(mode_cb)
    card.add(mode_row)

    def on_range(*_a):
        ctx['params']['source'] = src_cb.get_active_id() or 'luminosity'
        ctx['params']['mode'] = mode_cb.get_active_id() or 'ramp'
        trigger()

    src_cb.connect('changed', on_range)
    mode_cb.connect('changed', on_range)

    ctx['setting'] = False

    def on_preset(*_a):
        key = preset_cb.get_active_id()
        if not key or key not in PRESETS:
            return
        cfg = PRESETS[key]
        ctx['setting'] = True
        try:
            for k in ('mode', 'black', 'white', 'soft', 'invert'):
                ctx['params'][k] = cfg[k]
            mode_cb.set_active_id(cfg['mode'])
            black_s.set_value(cfg['black'])
            white_s.set_value(cfg['white'])
            soft_s.set_value(cfg['soft'])
            inv_cb.set_active(cfg['invert'])
        finally:
            ctx['setting'] = False
        trigger()

    preset_cb.connect('changed', on_preset)

    def custom_range(key, value):
        ctx['params'][key] = value
        if not ctx['setting']:
            preset_cb.set_active_id('')
        trigger()

    r, black_s = _slider(_("Black point"), 0.0, 1.0, 0.01,
                         p['black'], lambda v: custom_range('black', v))
    card.add(r)
    r, white_s = _slider(_("White point"), 0.0, 1.0, 0.01,
                         p['white'], lambda v: custom_range('white', v))
    card.add(r)
    r, soft_s = _slider(_("Feather"), 0.0, 1.0, 0.01,
                        p['soft'], lambda v: custom_range('soft', v))
    card.add(r)
    inv_cb = Gtk.CheckButton.new_with_label(_("Invert mask"))
    inv_cb.connect('toggled', lambda *_a: custom_range('invert', inv_cb.get_active()))
    card.add(inv_cb)
    left.add(card)

    # --- 修改 ---
    card = ST.card(8)
    card.add(ST.sect(_("Modify")))
    r, gain_s = _slider(_("Strength"), 0.25, 4.0, 0.05, p['gain'],
                        lambda v: (ctx['params'].update(gain=v), trigger()))
    card.add(r)
    r, gamma_s = _slider(_("Gamma"), 0.25, 4.0, 0.05, p['gamma'],
                         lambda v: (ctx['params'].update(gamma=v), trigger()))
    card.add(r)
    r, blur_s = _slider(_("Blur radius"), 0, 8, 1, p['blur'],
                        lambda v: (ctx['params'].update(blur=int(v)), trigger()),
                        digits=0)
    card.add(r)
    left.add(card)

    # --- 第二蒙版计算器 ---
    card = ST.card(8)
    card.add(ST.sect(_("Mask Calculator")))
    combo_row = Gtk.Box.new(Gtk.Orientation.HORIZONTAL, 8)
    combo_row.add(ST.label(_("Combine"), cls='lb-dim'))
    combo_cb = Gtk.ComboBoxText.new()
    for k in COMBINES:
        combo_cb.append(k, COMBINE_LABELS[k])
    combo_cb.set_active_id('none')
    combo_row.add(combo_cb)
    card.add(combo_row)

    bsrc_row = Gtk.Box.new(Gtk.Orientation.HORIZONTAL, 8)
    bsrc_row.add(ST.label(_("B source"), cls='lb-dim'))
    bsrc_cb = Gtk.ComboBoxText.new()
    for k in SOURCES:
        bsrc_cb.append(k, SOURCE_LABELS[k])
    bsrc_cb.set_active_id(p['b_source'])
    bsrc_row.add(bsrc_cb)
    card.add(bsrc_row)

    bpreset_row = Gtk.Box.new(Gtk.Orientation.HORIZONTAL, 8)
    bpreset_row.add(ST.label(_("B range"), cls='lb-dim'))
    bpreset_cb = Gtk.ComboBoxText.new()
    bpreset_cb.append('', _("Custom"))
    for k, lab in PRESET_LABELS.items():
        bpreset_cb.append(k, lab)
    bpreset_cb.set_active_id('full')
    bpreset_row.add(bpreset_cb)
    card.add(bpreset_row)

    def on_b(*_a):
        ctx['params']['combo'] = combo_cb.get_active_id() or 'none'
        ctx['params']['b_source'] = bsrc_cb.get_active_id() or 'luminosity'
        key = bpreset_cb.get_active_id()
        if key and key in PRESETS:
            cfg = PRESETS[key]
            ctx['params'].update(b_mode=cfg['mode'], b_black=cfg['black'],
                                 b_white=cfg['white'], b_soft=cfg['soft'],
                                 b_invert=cfg['invert'])
        trigger()

    combo_cb.connect('changed', on_b)
    bsrc_cb.connect('changed', on_b)
    bpreset_cb.connect('changed', on_b)
    left.add(card)

    # --- 输出 ---
    card = ST.card(8)
    card.add(ST.sect(_("Output")))
    out_row = Gtk.Box.new(Gtk.Orientation.HORIZONTAL, 8)
    out_row.add(ST.label(_("Send to"), cls='lb-dim'))
    out_cb = Gtk.ComboBoxText.new()
    for k in (OUT_MASK, OUT_SELECTION, OUT_CHANNEL, OUT_LAYER):
        out_cb.append(str(k), OUTPUT_LABELS[k])
    out_cb.set_active_id(str(OUT_MASK))
    out_row.add(out_cb)
    card.add(out_row)

    prev_cb = Gtk.CheckButton.new_with_label(_("Live preview"))
    prev_cb.set_active(True)
    prev_cb.connect('toggled', lambda *_a: prev.set_enabled(prev_cb.get_active()))
    card.add(prev_cb)

    apply_btn = Gtk.Button.new_with_label(_("Create mask"))
    ctx['apply_button'] = apply_btn
    ctx['output_combo'] = out_cb
    ctx['preview_check'] = prev_cb
    ctx['source_combo'] = src_cb
    ctx['preset_combo'] = preset_cb
    ctx['combo_combo'] = combo_cb
    ctx['sliders'] = {'black': black_s, 'white': white_s, 'soft': soft_s,
                      'gain': gain_s, 'gamma': gamma_s, 'blur': blur_s}

    def do_apply(*_a):
        out = int(out_cb.get_active_id() or str(OUT_MASK))
        ok, msg = run_apply(image, drawable, dict(ctx['params']), out,
                            name=SOURCE_LABELS[ctx['params']['source']])
        ctx['last'] = [ok, msg]
        status.set_label(msg)
        return ok

    apply_btn.connect('clicked', do_apply)
    ctx['run_apply'] = do_apply
    card.add(apply_btn)
    left.add(card)

    # 右侧竖排预览卡片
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

    box.add(main)
    box.add(status)
    dlg.set_default_size(740, 720)
    prev.collect = lambda: dict(ctx['params'])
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


class PixelValueMaskPlugin(Gimp.PlugIn):

    def do_set_i18n(self, procname):
        return True, 'gegl-color-ops', None

    def do_query_procedures(self):
        return [PROC_NAME]

    def do_create_procedure(self, name):
        procedure = Gimp.ImageProcedure.new(
            self, name, Gimp.PDBProcType.PLUGIN, self.run, None)
        procedure.set_image_types('RGB* GRAY*')
        procedure.set_sensitivity_mask(Gimp.ProcedureSensitivityMask.DRAWABLE)
        procedure.set_menu_label(_("Pixel Value Masks…"))
        procedure.set_documentation(
            _("TK9-style pixel-value masks: luminosity, channels, hue, "
              "saturation, vibrance and alpha with self-feathering"),
            _("Build a 16-bit-style self-feathering mask from pixel values, "
              "optionally combine a second mask, and send it to a layer mask, "
              "selection, alpha channel or a new grayscale layer."),
            name)
        procedure.set_attribution('SuperMrWang', 'SuperMrWang', '2026')
        procedure.add_string_argument(
            'params', _("Parameters"),
            _("Space-separated key=value: source / mode / black / white / "
              "soft / invert / gain / gamma / blur / combo / b-source / "
              "b-mode / b-black / b-white / b-soft / b-invert"),
            '', GObject.ParamFlags.READWRITE)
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
        procedure.add_menu_path('<Image>/SuperMrWang/Mask/Pixel Value Masks')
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
    Gimp.main(PixelValueMaskPlugin.__gtype__, _sys.argv)
