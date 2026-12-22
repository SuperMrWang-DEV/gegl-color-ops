#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""===========================================================================
 SuperMrWang · 经典图像编辑器 应用图像 / 计算 —— GIMP 3 Python 插件
 ---------------------------------------------------------------------------
 purpose   复刻 经典图像编辑器的「图像 → 应用图像」与「图像 → 计算」的完整工作流：
           源可以是任意打开图像的任意图层/通道，遮罩可指向第三张图，计算
           的结果可以直接变成选区或新建 Alpha 通道——这些是 GEGL 算子
           （lb:apply-image / lb:calculations）做不了的部分。
           Pixel math lives in blend_kernel.py（优先 blend_core.dll 加速，公式
           与 GEGL 算子共用 common/blend.h，两边结果一致）。
 menu      SuperMrWang → Blend → Apply Image → 应用图像（UI）…
           SuperMrWang → Blend → Calculations → 计算（UI）…
 usage     交互模式弹自定义对话框；批处理用注册的参数（见 do_create_procedure）。
 license   GPL-3.0-or-later，见工程根目录 LICENSE
 ==========================================================================="""

import array
import os
import sys

import gi
gi.require_version('Gimp', '3.0')
from gi.repository import Gimp, GLib, GObject, Gio, Gegl
gi.require_version('Gtk', '3.0')
from gi.repository import Gtk

try:
    import cairo                                # noqa: E402  缩略图预览
except Exception:                               # pragma: no cover
    cairo = None

_here = os.path.dirname(os.path.abspath(__file__))
if _here not in sys.path:
    sys.path.insert(0, _here)

import blend_kernel


def _N_(message):
    return message


# 多语言：查自己的域（gegl-color-ops），语言取自 GIMP 界面设置。
# helper 在 plugin/_shared/ 下；装成单文件时退回 GIMP 默认域。
import os as _os
import sys as _sys

_here = _os.path.dirname(_os.path.abspath(__file__))
for _cand in (_os.path.join(_here, '_shared'),
              _os.path.normpath(_os.path.join(_here, '..', '_shared'))):
    if _os.path.isdir(_cand) and _cand not in _sys.path:
        _sys.path.append(_cand)
try:
    from lb_i18n import _          # noqa: F811
except Exception:                  # helper 不在：保持可用，只是不翻译
    def _(message):
        return GLib.dgettext(None, message)

try:
    import lb_style as ST          # noqa: E402  对话框皮肤 / 数值框
except Exception:                  # pragma: no cover - 只在缺 _shared 时
    ST = None


# ---- 通用小件 / small helpers ----------------------------------------------

def _offsets(drawable):
    """图层/蒙版的画布偏移 / drawable offsets in canvas coordinates"""
    try:
        _ok, ox, oy = drawable.get_offsets()
        return ox, oy
    except Exception:
        return 0, 0


def _size(drawable):
    try:
        return drawable.get_width(), drawable.get_height()
    except Exception:
        return 0, 0


def _all_layers(image):
    """展开图层组 / flatten layer groups into one list"""
    out = []

    def walk(items):
        for it in items:
            out.append(it)
            try:
                if isinstance(it, Gimp.GroupLayer):
                    walk(it.get_children())
            except Exception:
                pass

    walk(image.get_layers())
    return out


def resolve_image(current, index):
    """index<0 = 当前图像，否则取打开图像列表的第 index 张"""
    if index < 0:
        return current
    images = Gimp.get_images()
    return images[index] if 0 <= index < len(images) else current


def resolve_layer(image, name):
    """按名字找图层；空名取第一层 / find a layer by name, empty = first"""
    layers = _all_layers(image)
    if not layers:
        return None
    if not name:
        return layers[0]
    for lay in layers:
        if lay.get_name() == name:
            return lay
    return layers[0]


def source_drawable(layer, channel):
    """通道 = 图层蒙版时返回蒙版 drawable / the mask channel reads the mask"""
    if channel == blend_kernel.CH_MASK:
        try:
            mask = layer.get_mask()
            if mask is not None:
                return mask, blend_kernel.CH_GRAY
        except Exception:
            pass
    return layer, channel


def read_rgba(drawable, rect):
    """读一块 RGBA 浮点数据；rect 为画布坐标 (x, y, w, h)，界外补 0。

    注意：drawable.get_buffer() 的 extent 是图层本地坐标（实测恒为
    0,0,宽,高，不含图层偏移），所以这里必须先减偏移再读。界外补 0 对应
    经典图像编辑器 把缺的那块当黑色。
    Reads RGBA floats for a canvas-coordinate rect; out-of-bounds reads 0,
    mirroring 经典图像编辑器 pressing missing data as black. Note that
    drawable.get_buffer() is in layer-local coordinates (its extent is always
    0,0,width,height — the layer offset is not part of it), so the offset has
    to be subtracted here."""
    x, y, w, h = rect
    out = array.array('f', bytes(w * h * 16))
    ox, oy = _offsets(drawable)
    dw, dh = _size(drawable)
    lx, ly = x - ox, y - oy                    # drawable 本地坐标 / local coords
    x0, y0 = max(lx, 0), max(ly, 0)
    x1, y1 = min(lx + w, dw), min(ly + h, dh)
    if x1 <= x0 or y1 <= y0:
        return out

    r = Gegl.Rectangle.new(x0, y0, x1 - x0, y1 - y0)
    data = drawable.get_buffer().get(r, 1.0, "R'G'B'A float",
                                     Gegl.AbyssPolicy.BLACK)
    src = array.array('f')
    src.frombytes(data)
    sw = x1 - x0

    # 逐行拷进全幅缓冲 / blit row by row into the full-size buffer
    dst_stride = w * 4
    src_stride = sw * 4
    for row in range(y1 - y0):
        d0 = ((y0 - ly + row) * dst_stride + (x0 - lx) * 4)
        s0 = row * src_stride
        out[d0:d0 + src_stride] = src[s0:s0 + src_stride]
    return out


def read_selection_mask(image, rect):
    """读当前选区成 0..1 的单通道数组（长度 = 宽×高），没有选区时返回 None。

    Gimp.Selection 不是 drawable，拿不到 shadow buffer，但它的 buffer 就是
    画布坐标的单通道 Y，直接按 "Y float" 取即可（注意 Gegl.Buffer.get 的签名
    是 get(rect, scale, format, abyss)，不是 get(rect, format)）。
    Read the current selection as a 0..1 single-channel array, or None when the
    image has no selection. A Selection is not a drawable, so its buffer is read
    directly as "Y float" in canvas coordinates."""
    try:
        sel = image.get_selection()
        if sel is None:
            return None
        b = sel.bounds(image)
        if not b[0] or not b[1]:                 # b[0]=成功, b[1]=non_empty
            return None                          # (x1 可以是 0，不能拿 b[1] 当坐标)
        x, y, w, h = rect
        raw = sel.get_buffer().get(Gegl.Rectangle.new(x, y, w, h), 1.0,
                                   "Y float", Gegl.AbyssPolicy.NONE)
        m = array.array('f')
        m.frombytes(bytes(bytearray(raw)))
        if len(m) < w * h:
            return None
        return m
    except Exception:
        return None                              # 选区读不到就按整幅算


MASK_CHANNEL, MASK_LAYER, MASK_SELECTION = 0, 1, 2


def _white_mask_rgba(w, h):
    """全 1 蒙版（不限制任何像素）/ an all-ones mask that limits nothing."""
    out = array.array('f', bytes(w * h * 16))
    for i in range(0, w * h * 4, 4):
        out[i] = out[i + 1] = out[i + 2] = out[i + 3] = 1.0
    return out


def read_mask_rgba(image, rect, layer, channel, source):
    """读蒙版成 RGBA 浮点数组（长度 w*h*4），供混合内核使用。

    source: 0 = 通道（图层 / 通道下拉）, 1 = 图层蒙版（layer 自己的蒙版，
    没有蒙版时按全白 = 不限制）, 2 = 选区（当前 image 的活动选区；
    没有选区时 GIMP 视为全选，蒙版全白）。
    Read the mask as RGBA floats. source: 0 channel, 1 the layer's own mask
    (missing mask = white), 2 the active selection (no selection = white)."""
    x, y, w, h = rect
    if source == MASK_SELECTION:
        sel = read_selection_mask(image, rect)
        out = array.array('f', bytes(w * h * 16))
        if sel is None:
            for i in range(0, w * h * 4, 4):
                out[i] = out[i + 1] = out[i + 2] = out[i + 3] = 1.0
            return out
        for i in range(w * h):
            v = sel[i]
            j = i * 4
            out[j] = out[j + 1] = out[j + 2] = v
            out[j + 3] = 1.0
        return out
    if source == MASK_LAYER:
        md = None
        if layer is not None:
            try:
                md = layer.get_mask()
            except Exception:
                md = None
        if md is None:
            return _white_mask_rgba(w, h)
        return read_rgba(md, rect)
    if layer is None:
        return _white_mask_rgba(w, h)
    md, _mc = source_drawable(layer, channel)
    return read_rgba(md, rect)


def _invert_mask_rgba(mask):
    """蒙版反相（只翻 RGB，alpha 保持 1）/ invert the mask RGB, alpha stays 1."""
    out = array.array('f', mask)
    for i in range(0, len(out), 4):
        out[i] = 1.0 - out[i]
        out[i + 1] = 1.0 - out[i + 1]
        out[i + 2] = 1.0 - out[i + 2]
    return out


def load_grey_as_selection(image, rect, floats, name):
    """把一份灰度结果载入为选区（临时通道，用完即删）。

    Load a grey result as the image selection through a throw-away channel:
    GIMP only lets a channel be turned into a selection, not a float buffer."""
    ch = grey_to_channel(image, rect, floats, name)
    image.select_item(Gimp.ChannelOps.REPLACE, ch)
    image.remove_channel(ch)


def _selection_suspend(image):
    """把当前选区挂起成临时通道并清空，返回该通道（本来没选区则返回 None）。

    shadow buffer 的 merge 会遵守选区：通道、灰度图层这类「离屏」写入会被
    它截断，只有选区内落上数据。计算开始前挂起，最后再按需要恢复旧选区或
    换成新结果。
    Suspend the selection (saved to a throw-away channel) so off-screen writes
    are not clipped by it — shadow merges honour the selection. Returns the
    temp channel, or None when the image had no selection."""
    try:
        sel = image.get_selection()
        if sel is None or not sel.bounds(image)[1]:
            return None
        pdb = Gimp.get_pdb()
        proc = pdb.lookup_procedure('gimp-selection-save')
        cfg = proc.create_config()
        cfg.set_property('image', image)
        ch = proc.run(cfg).index(1)
        none_proc = pdb.lookup_procedure('gimp-selection-none')
        cfg2 = none_proc.create_config()
        cfg2.set_property('image', image)
        none_proc.run(cfg2)
        return ch
    except Exception:
        return None


def _selection_restore(image, ch):
    """把挂起的选区放回去 / put a suspended selection back."""
    if ch is None:
        return
    try:
        image.select_item(Gimp.ChannelOps.REPLACE, ch)
        image.remove_channel(ch)
    except Exception:
        pass


def write_rgba(drawable, rect, floats):
    """把结果经 shadow buffer 写回，产生一条可撤销的记录。

    rect 是**图层本地坐标**（通常就是 (0, 0, 宽, 高)）——shadow buffer 的
    extent 同样是 0,0,宽,高，不含图层偏移。传画布坐标会让带偏移的图层整体
    错位。
    rect is in LAYER-LOCAL coordinates (normally (0, 0, width, height)): the
    shadow buffer's extent is 0,0,width,height as well and carries no layer
    offset. Passing canvas coordinates shifts any offset layer."""
    r = Gegl.Rectangle.new(rect[0], rect[1], rect[2], rect[3])
    shadow = drawable.get_shadow_buffer()
    shadow.set(r, "R'G'B'A float", floats.tobytes())
    # 不 flush 的话 merge_shadow 读到的还是空 backend（GIMP 3 的坑）
    # Without flush, merge_shadow still sees an empty backend (GIMP 3 trap)
    shadow.flush()
    drawable.merge_shadow(True)
    drawable.update(rect[0], rect[1], rect[2], rect[3])


def keep_uncovered(out, inb, rect, source):
    """源图层没盖到的像素恢复成原值。

    源层比目标图层小、或者不在原点时，read_rgba 会把界外补成 0，混合模式
    用这些 0 去算（正片叠底会把那里涂黑、正常会把它擦成透明）。和 GEGL 版
    lb:apply-image 的行为保持一致：没东西可混的地方原样保留。
    Restore the target where the source layer does not reach. When the source
    is smaller than the target or off-origin, read_rgba pads with 0 and the
    blend mode works on that padding (multiply blackens it, normal erases
    it). Matches lb:apply-image: nothing to blend means nothing changes."""
    x, y, w, h = rect
    sx, sy = _offsets(source)
    sw, sh = _size(source)

    y0, y1 = max(sy, y), min(sy + sh, y + h)        # 有效行 / covered rows
    x0, x1 = max(sx, x), min(sx + sw, x + w)        # 有效列 / covered cols
    if y1 <= y0 or x1 <= x0:
        out[:] = inb[:]
        return out

    left = max(0, x0 - x)                            # 左侧空白列数
    right = max(0, (x + w) - x1)                     # 右侧空白列数
    for row in range(h):
        d = row * w * 4
        cy = y + row
        if cy < y0 or cy >= y1:
            out[d:d + w * 4] = inb[d:d + w * 4]
            continue
        if left:
            out[d:d + left * 4] = inb[d:d + left * 4]
        if right:
            s = d + (w - right) * 4
            out[s:s + right * 4] = inb[s:s + right * 4]
    return out


def new_grey_layer(image, rect, floats, name):
    """新建一个灰度图层承载蒙版结果 / put a mask result on a new layer"""
    lay = Gimp.Layer.new(image, name, rect[2], rect[3],
                         Gimp.ImageType.RGBA_IMAGE, 100.0,
                         Gimp.LayerMode.NORMAL)
    lay.set_offsets(rect[0], rect[1])
    lay.fill(Gimp.FillType.TRANSPARENT)
    image.insert_layer(lay, None, -1)
    write_rgba(lay, (0, 0, rect[2], rect[3]), floats)
    return lay


def grey_to_channel(image, rect, floats, name):
    """把灰度结果放进一个 Alpha 通道 / store a grey result in a channel"""
    color = Gegl.Color.new("black")
    # 通道/选区按画布对齐（画布原点恒为 0,0），与 经典图像编辑器 一致
    # Channels align to the canvas, whose origin is always 0,0, like PS
    ch = Gimp.Channel.new(image, name, rect[2], rect[3], 100.0, color)
    image.insert_channel(ch, None, -1)
    write_rgba(ch, (0, 0, rect[2], rect[3]), floats)
    return ch


# ---- 应用图像执行 / Apply Image engine --------------------------------------

def _invert_source_channel(aux, sch):
    """把取样的源通道反相（PS 应用图像的 Invert）。aux 是 RGBA 浮点数组。

    合成 / Gray / 蒙版通道按亮度取，反相 RGB 三路即可；单通道只翻那一项。
    Invert the sampled source channel: Gray/composite/mask invert all RGB (the
    luminance is 1 - luma), single channels flip just that channel."""
    out = array.array('f', aux)
    n = len(out) // 4
    if sch == blend_kernel.CH_RED:
        idxs = (0,)
    elif sch == blend_kernel.CH_GREEN:
        idxs = (1,)
    elif sch == blend_kernel.CH_BLUE:
        idxs = (2,)
    elif sch == blend_kernel.CH_ALPHA:
        idxs = (3,)
    else:
        idxs = (0, 1, 2)
    for i in range(0, n * 4, 4):
        for k in idxs:
            v = 1.0 - out[i + k]
            out[i + k] = 0.0 if v < 0.0 else (1.0 if v > 1.0 else v)
    return out


def compute_apply_image(image, drawable, p):
    """算应用图像的结果，不写回：返回 (rect, out, inb, aux)。

    实时预览与正式执行共用这一份，保证画布上看到的和点确定后写入的一致。
    Compute the Apply Image result without writing: (rect, out, inb, aux).
    Live preview and the real run share this so what you see is what you get."""
    ox, oy = _offsets(drawable)
    w, h = drawable.get_width(), drawable.get_height()
    rect = (ox, oy, w, h)                    # 画布坐标 / canvas coords

    src = p['src_layer']
    if src is None:
        raise RuntimeError(_("No source layer"))

    sdrawable, sch = source_drawable(src, p['sch'])
    inb = read_rgba(drawable, rect)          # 与 aux 同一套画布坐标
    aux = read_rgba(sdrawable, rect)
    if p.get('inv_src'):
        aux = _invert_source_channel(aux, sch)
    mask = None
    if p['use_mask']:
        mask = read_mask_rgba(image, rect, p['mask_layer'], p['mch'],
                              p.get('mask_source', MASK_CHANNEL))

    out = blend_kernel.apply_image(inb, aux, mask, w * h,
                              p['blend'], p['tch'], sch,
                              p['opacity'] / 100.0,
                              1 if p['use_mask'] else 0,
                              1 if p['inv_mask'] else 0,
                              1 if p['keep_transp'] else 0,
                              1 if p['result'] == 1 else 0,
                              p.get('scale', 1.0),
                              p.get('offset', 0.0) / 255.0)
    keep_uncovered(out, inb, rect, sdrawable)
    return rect, out, inb, aux


def run_apply_image(image, drawable, p):
    """p: dict(blend, opacity, tch, sch, src_layer, use_mask, mask_layer,
               mch, inv_mask, keep_transp, result[, inv_src])"""
    rect, out, _inb, _aux = compute_apply_image(image, drawable, p)
    w, h = rect[2], rect[3]

    image.undo_group_start()
    if p['result'] == 0:
        write_rgba(drawable, (0, 0, w, h), out)
    else:
        new_grey_layer(image, rect, out, _("Apply Image"))
    image.undo_group_end()
    Gimp.displays_flush()


# ---- 计算执行 / Calculations engine -----------------------------------------

def compute_calculations(image, drawable, p):
    """算计算的结果，不写回：返回 (rect, grey, b1, b2)。

    grey 是画布坐标的 RGBA 浮点数组（RGB 存灰度值、alpha=1）；范围「仅选区」
    已在里面把选区外归零。实时预览与正式执行共用。
    Compute the Calculations grey without writing: (rect, grey, b1, b2)."""
    iw, ih = image.get_width(), image.get_height()
    rect = (0, 0, iw, ih)                    # 通道/选区按画布对齐，与 经典图像编辑器 一致

    if p['s1_layer'] is None or p['s2_layer'] is None:
        raise RuntimeError(_("No source layer"))
    d1, c1 = source_drawable(p['s1_layer'], p['ch1'])
    d2, c2 = source_drawable(p['s2_layer'], p['ch2'])
    b1 = read_rgba(d1, rect)
    b2 = read_rgba(d2, rect)
    mask = None
    if p['use_mask']:
        mask = read_mask_rgba(image, rect, p['mask_layer'], p['mch'],
                              p.get('mask_source', MASK_CHANNEL))

    grey = blend_kernel.calculations(b1, b2, mask, iw * ih,
                                c1, 1 if p['inv1'] else 0,
                                c2, 1 if p['inv2'] else 0,
                                p['blend'], p['opacity'] / 100.0,
                                1 if p['use_mask'] else 0,
                                1 if p['inv_mask'] else 0,
                                p.get('scale', 1.0),
                                p.get('offset', 0.0) / 255.0)

    # 计算范围：仅当前选区时，选区外归零（=不选中），灰度图层在选区外透明。
    # 没有选区时退回整幅，和经典图像编辑器 一致（无选区 = 全图）。
    # Range: inside the selection only. Outside values become 0 (= not
    # selected) and a grey layer is transparent there. With no selection the
    # whole layer is used, like the classic editor.
    if p.get('scope', 0) == 1:
        selmask = read_selection_mask(image, rect)
        if selmask is not None:
            blend_kernel.clip_to_mask(grey, selmask, iw * ih, True)
    return rect, grey, b1, b2


def _layer_alpha_local(grey, b1, drawable, iw, ih):
    """把画布坐标的 grey 裁成 drawable 本地坐标的 RGBA（alpha = 原 alpha × grey）。

    crop the canvas-coordinate grey to the layer's local rect with alpha =
    original alpha x grey; RGB keeps the original layer's colours."""
    ox, oy = _offsets(drawable)
    dw, dh = _size(drawable)
    arr = array.array('f', grey)
    n = iw * ih
    for i in range(n):
        j = i * 4
        g = arr[j]
        arr[j] = b1[j]
        arr[j + 1] = b1[j + 1]
        arr[j + 2] = b1[j + 2]
        arr[j + 3] = b1[j + 3] * g
    local = array.array('f', bytes(dw * dh * 16))
    cx0 = max(0, -ox)
    cx1 = min(dw, iw - ox)
    for row in range(dh):
        cy = oy + row
        if cy < 0 or cy >= ih or cx1 <= cx0:
            continue
        s = (cy * iw + ox + cx0) * 4
        d = (row * dw + cx0) * 4
        local[d:d + (cx1 - cx0) * 4] = arr[s:s + (cx1 - cx0) * 4]
    return local


def run_calculations(image, drawable, p):
    """p: dict(ch1, inv1, s1_layer, ch2, inv2, s2_layer, blend, opacity,
               use_mask, mask_layer, mch, inv_mask, result, scope, load_selection)

    scope: 0 = 整幅图层，1 = 只算当前选区；load_selection: 结果额外载入为选区。
    scope: 0 = whole layer, 1 = current selection only; load_selection: also
    load the result as the image selection."""
    iw, ih = image.get_width(), image.get_height()
    rect, grey, b1, _b2 = compute_calculations(image, drawable, p)

    image.undo_group_start()
    result = p['result']
    # 落点写入必须在「没有选区」的状态下做，否则 shadow merge 只写选区内
    # （通道里选区外会留一片黑）。写完再决定给新选区还是恢复旧选区。
    # Writes have to happen while no selection is active, otherwise the shadow
    # merge clips them (a new channel would be black outside the selection).
    # The selection is restored — or replaced by the result — afterwards.
    saved_sel = _selection_suspend(image)
    wanted_sel = (result == 0) or bool(p.get('load_selection'))
    # 「写入图层 alpha」会就地把 grey 的 RGB 换回原图，先留一份给选区用
    # The layer-alpha branch overwrites grey's RGB in place, so keep a copy
    sel_grey = array.array('f', grey) if wanted_sel else None

    if result == 0:                          # 选区 / selection
        pass                                 # 下面统一设置
    elif result == 1:                        # 新建 Alpha 通道 / new channel
        grey_to_channel(image, rect, grey, _("Calculations"))
    elif result == 2:                        # 新建灰度图层 / grey layer
        new_grey_layer(image, rect, grey, _("Calculations"))
    else:                                    # 写入图层 alpha / into layer alpha
        # 结果是画布坐标，shadow buffer 是图层本地坐标：先裁再写，否则带偏移
        # 或比画布小的图层会整体错位（以前这里直接把画布坐标传进 write_rgba）
        # The result is in canvas coordinates while the shadow buffer is
        # layer-local: crop before writing, or any offset / smaller layer
        # comes out shifted (this used to hand canvas coords to write_rgba).
        local = _layer_alpha_local(grey, b1, drawable, iw, ih)
        dw, dh = _size(drawable)
        write_rgba(drawable, (0, 0, dw, dh), local)

    if wanted_sel:                           # 结果当新选区 / result as selection
        load_grey_as_selection(image, rect, sel_grey, _("Calculations"))
        if saved_sel is not None:            # 旧选区已被替换，临时通道可以扔了
            image.remove_channel(saved_sel)
    else:                                    # 没要新选区就把旧的放回去
        _selection_restore(image, saved_sel)
    image.undo_group_end()
    Gimp.displays_flush()


# ---- 对话框 / dialogs（PS 版式：应用图像 / 计算） ---------------------------

PS_SCALE_MODES = (blend_kernel.BLEND_INDEX["linear-dodge"],
                  blend_kernel.BLEND_INDEX["subtract"])

APPLY_TARGETS = [("rgb", "RGB"), ("red", "Red"), ("green", "Green"),
                 ("blue", "Blue"), ("alpha", "Alpha")]

# 下拉显示名一律走 gettext：msgid 用 blend_kernel 表里的英文标签，中文译文在
# po/zh_CN.po（缺译时退回英文，英文界面不会看到中文）。


def _check(label):
    chk = Gtk.CheckButton.new_with_label(label)
    chk.set_halign(Gtk.Align.START)
    return chk


def _plabel(text, width=56):
    lbl = ST.label(text, cls='lb-dim')
    lbl.set_xalign(0.0)
    lbl.set_size_request(width, -1)
    return lbl


def _combo(labels, active=0, width=None):
    c = Gtk.ComboBoxText.new()
    for text in labels:
        c.append_text(text)
    if labels:
        c.set_active(active if 0 <= active < len(labels) else 0)
    if width:
        c.set_size_request(width, -1)
    return c


def _channel_combo(active=0, width=118):
    return _combo([_(label) for _nick, label in blend_kernel.CHANNELS],
                  active, width)


class _SourcePicker:
    """图像 + 图层 两级下拉（PS 的 Source / Layer）"""

    def __init__(self, current_image):
        self.images = list(Gimp.get_images())
        cur = None
        for i, im in enumerate(self.images):
            try:
                if im.get_id() == current_image.get_id():
                    cur = i
                    break
            except Exception:
                pass
        if cur is None:
            self.images.insert(0, current_image)
            cur = 0
        elif cur != 0:
            self.images.insert(0, self.images.pop(cur))
        self.img_c = _combo([self._name(im) for im in self.images], 0, 132)
        self.lay_c = _combo([], -1, 140)
        self.img_c.connect('changed', self._on_image)
        self._on_image(self.img_c)

    @staticmethod
    def _name(im):
        try:
            return im.get_file().get_basename()
        except Exception:
            return "image-%d" % im.get_id()

    def _on_image(self, _combo_w):
        idx = self.img_c.get_active()
        self.image = self.images[idx] if 0 <= idx < len(self.images) else None
        self.layers = _all_layers(self.image) if self.image is not None else []
        self.lay_c.get_model().clear()
        for lay in self.layers:
            self.lay_c.append_text(lay.get_name())
        self.lay_c.set_active(0 if self.layers else -1)

    def get(self):
        idx = self.lay_c.get_active()
        layer = self.layers[idx] if 0 <= idx < len(self.layers) else None
        return self.image, layer


class _MaskRow:
    """PS 的 Mask 一栏：启用 + 来源（通道 / 图层蒙版 / 选区）+ 反相。

    图层蒙版列表自动收集所有打开图像里带蒙版的图层；选区用当前图像的活动
    选区（没有选区时按全选 = 蒙版全白处理）。"""

    def __init__(self, image):
        self.image = image
        self.use = _check(_("Enable mask"))
        self.use.set_tooltip_text(
            _("Use a channel, a layer mask or the selection to limit the effect"))
        self.kind_c = _combo([_("Channel"), _("Layer mask"), _("Selection")],
                             0, 120)
        self.kind_c.set_tooltip_text(
            _("Mask source: a channel, a layer's mask, or the active selection"))
        self.picker = _SourcePicker(image)
        self.chan = _channel_combo()
        self.mask_c = _combo([], -1, 250)
        self.mask_c.set_tooltip_text(
            _("Layer masks found in the open images"))
        self.masks = []
        self.sel_lbl = ST.label(_("Current selection"), cls='lb-dim')
        self.sel_lbl.set_tooltip_text(
            _("Uses the image's active selection; with no selection the mask "
              "is fully white (whole image)"))
        self.inv = _check(_("Invert"))
        self.box = Gtk.Box.new(Gtk.Orientation.VERTICAL, 6)
        r1 = Gtk.Box.new(Gtk.Orientation.HORIZONTAL, 8)
        r1.add(_plabel("", 56))
        r1.add(self.use)
        self.box.add(r1)
        r2 = Gtk.Box.new(Gtk.Orientation.HORIZONTAL, 8)
        r2.add(_plabel("", 56))
        r2.add(self.kind_c)
        r2.add(self.inv)
        self.box.add(r2)
        r3 = Gtk.Box.new(Gtk.Orientation.HORIZONTAL, 6)
        r3.add(_plabel("", 56))
        r3.add(self.picker.img_c)
        r3.add(self.picker.lay_c)
        r3.add(self.chan)
        r3.add(self.mask_c)
        r3.add(self.sel_lbl)
        self.box.add(r3)
        for w in (self.mask_c, self.sel_lbl):
            w.set_no_show_all(True)
            w.hide()
        self.kind_c.connect('changed', lambda *_a: self._on_kind())
        self.use.connect('toggled', lambda *_a: self.update())
        self._reload_masks()
        self.update()

    def _reload_masks(self):
        """收集所有打开图像里的图层蒙版，填进下拉。"""
        self.masks = []
        self.mask_c.get_model().clear()
        for im in Gimp.get_images():
            try:
                iname = _SourcePicker._name(im)
                layers = _all_layers(im)
            except Exception:
                continue
            for lay in layers:
                try:
                    has = lay.get_mask() is not None
                except Exception:
                    has = False
                if has:
                    self.masks.append(lay)
                    self.mask_c.append_text("%s · %s" % (iname, lay.get_name()))
        self.mask_c.set_active(0 if self.masks else -1)

    def _on_kind(self):
        if self.kind_c.get_active() == MASK_LAYER:
            self._reload_masks()
        self.update()

    def update(self):
        on = bool(self.use.get_active())
        kind = self.kind_c.get_active()
        chan_mode = (kind == MASK_CHANNEL)
        self.kind_c.set_sensitive(on)
        self.inv.set_sensitive(on)
        for w in (self.picker.img_c, self.picker.lay_c, self.chan):
            w.set_visible(chan_mode)
            w.set_sensitive(on and chan_mode)
        self.mask_c.set_visible(kind == MASK_LAYER)
        self.mask_c.set_sensitive(on and kind == MASK_LAYER)
        self.sel_lbl.set_visible(kind == MASK_SELECTION)
        self.sel_lbl.set_sensitive(on and kind == MASK_SELECTION)

    def get(self):
        kind = self.kind_c.get_active()
        _img, layer = self.picker.get()
        if kind == MASK_LAYER:
            idx = self.mask_c.get_active()
            mlay = self.masks[idx] if 0 <= idx < len(self.masks) else None
            return mlay, blend_kernel.CH_MASK, MASK_LAYER
        if kind == MASK_SELECTION:
            return None, 0, MASK_SELECTION
        return layer, self.chan.get_active(), MASK_CHANNEL


def _blend_row(card):
    """混合模式 + 不透明度 一行。返回 (blend_c, opacity_n)。"""
    row = Gtk.Box.new(Gtk.Orientation.HORIZONTAL, 8)
    row.add(_plabel(_("Blend mode")))
    blend_c = _combo([_(lab) for _nick, lab in blend_kernel.BLENDS],
                     2, 170)
    blend_c.set_hexpand(True)
    row.add(blend_c)
    row.add(ST.label(_("Opacity"), cls='lb-dim'))
    opacity = ST.num(0, 100, 1, 100, 4)
    row.add(opacity)
    row.add(ST.label("%", cls='lb-dim'))
    card.add(row)
    return blend_c, opacity


def _scale_row(card):
    """缩放 + 补偿值 一行（仅加法 / 减法可用）。返回 (scale_n, offset_n)。"""
    row = Gtk.Box.new(Gtk.Orientation.HORIZONTAL, 8)
    l1 = _plabel(_("Scale"))
    scale_n = ST.num(1.0, 2.0, 0.001, 1.0, 6, 3)
    scale_n.set_tooltip_text(
        _("Add/Subtract only: result = (A ± B) / scale + offset"))
    l2 = ST.label(_("Offset"), cls='lb-dim')
    l2.set_margin_start(6)
    offset_n = ST.num(-255, 255, 1, 0, 5)
    offset_n.set_tooltip_text(
        _("Add/Subtract only: value added after scaling (-255..255)"))
    row.add(l1)
    row.add(scale_n)
    row.add(l2)
    row.add(offset_n)
    card.add(row)
    return scale_n, offset_n


# ---- 实时预览 / live preview ------------------------------------------------

PREVIEW_LAYER_NAME = '__lb_blend_preview__'
PREVIEW_DELAY = 140
THUMB_W, THUMB_H = 116, 72


def _clamp01(v):
    return 0.0 if v < 0.0 else (1.0 if v > 1.0 else v)


def _thumb_dims(w, h):
    """缩略图尺寸：等比缩进 THUMB_W×THUMB_H 框内。"""
    if w <= 0 or h <= 0:
        return THUMB_W, THUMB_H
    k = min(float(THUMB_W) / w, float(THUMB_H) / h)
    return max(1, int(round(w * k))), max(1, int(round(h * k)))


def _surface_grey(arr, w, h, ch):
    """抽一个通道做成灰度缩略图：返回 (surface, buf, tw, th)。

    ch 用 blend_kernel 的通道号（0 灰度 / 1 红 / 2 绿 / 3 蓝 / 4 Alpha /
    5 蒙版按灰度）；灰度按亮度 0.2126/0.7152/0.0722 取。"""
    tw, th = _thumb_dims(w, h)
    buf = bytearray(tw * th * 4)
    for ty in range(th):
        sy = min(h - 1, int((ty + 0.5) * h / th))
        row = sy * w
        for tx in range(tw):
            sx = min(w - 1, int((tx + 0.5) * w / tw))
            i = (row + sx) * 4
            if ch == blend_kernel.CH_RED:
                v = arr[i]
            elif ch == blend_kernel.CH_GREEN:
                v = arr[i + 1]
            elif ch == blend_kernel.CH_BLUE:
                v = arr[i + 2]
            elif ch == blend_kernel.CH_ALPHA:
                v = arr[i + 3]
            else:
                v = (0.2126 * arr[i] + 0.7152 * arr[i + 1]
                     + 0.0722 * arr[i + 2])
            b = int(_clamp01(v) * 255.0 + 0.5)
            o = (ty * tw + tx) * 4
            buf[o] = b
            buf[o + 1] = b
            buf[o + 2] = b
            buf[o + 3] = 255
    surf = cairo.ImageSurface.create_for_data(buf, cairo.FORMAT_RGB24, tw, th,
                                              tw * 4)
    return surf, buf, tw, th


def _surface_rgb(arr, w, h):
    """取 RGBA 的 RGB 做成彩色缩略图（结果层外观）。"""
    tw, th = _thumb_dims(w, h)
    buf = bytearray(tw * th * 4)
    for ty in range(th):
        sy = min(h - 1, int((ty + 0.5) * h / th))
        row = sy * w
        for tx in range(tw):
            sx = min(w - 1, int((tx + 0.5) * w / tw))
            i = (row + sx) * 4
            o = (ty * tw + tx) * 4
            buf[o] = int(_clamp01(arr[i + 2]) * 255.0 + 0.5)
            buf[o + 1] = int(_clamp01(arr[i + 1]) * 255.0 + 0.5)
            buf[o + 2] = int(_clamp01(arr[i]) * 255.0 + 0.5)
            buf[o + 3] = 255
    surf = cairo.ImageSurface.create_for_data(buf, cairo.FORMAT_RGB24, tw, th,
                                              tw * 4)
    return surf, buf, tw, th


class _Preview:
    """对话框的实时预览：主画布临时层 + 对话框里的通道 / 结果缩略图。

    临时层在目标图层上方（合成结果）或最上层（灰度结果），带 undo_disable，
    对话框关闭（确定 / 取消 / 销毁）时删掉；原图层像素一个字节都不动。
    The temp layer sits above the target (composite) or on top (grey); it is
    removed when the dialog closes and never touches the real layer."""

    def __init__(self, kind, image, drawable):
        self.kind = kind
        self.image = image
        self.drawable = drawable
        self.layer = None
        self.layer_key = None
        self.enabled = (drawable is not None
                        and isinstance(drawable, Gimp.Layer)
                        and cairo is not None)
        self.pending = False
        self.collect = None
        self.thumbs = {}
        self.mask_hint = None
        self.active = []
        try:
            self.active = list(image.get_selected_layers() or [])
        except Exception:
            self.active = []

    # -- 缩略图 ---------------------------------------------------------------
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
        if t is not None and t['surf'] is not None:
            x = (w - t['w']) // 2
            y = (h - t['h']) // 2
            cr.set_source_surface(t['surf'], x, y)
            cr.paint()
        cr.set_source_rgba(0.5, 0.5, 0.5, 0.35)
        cr.set_line_width(1.0)
        ST.round_path(cr, 0.5, 0.5, w - 1.0, h - 1.0, 5)
        cr.stroke()
        return False

    def _set_thumb(self, key, packed):
        t = self.thumbs.get(key)
        if t is None:
            return
        if packed is None:
            t['surf'] = None
            t['buf'] = None
            t['w'] = t['h'] = 0
        else:
            surf, buf, tw, th = packed
            t['surf'], t['buf'], t['w'], t['h'] = surf, buf, tw, th
        try:
            t['area'].queue_draw()
        except Exception:
            pass

    def _set_mask_hint(self, on):
        """蒙版预览区未启用时显示「启用蒙版后预览」提示。"""
        if self.mask_hint is None:
            return
        try:
            if on:
                self.mask_hint.show()
            else:
                self.mask_hint.hide()
        except Exception:
            pass

    def _refresh_mask_thumb(self, p, rect):
        """蒙版缩略图：蒙版启用时显示实际用的蒙版（反相之后）。"""
        if not p['use_mask']:
            self._set_thumb('mask', None)
            self._set_mask_hint(True)
            return
        w, h = rect[2], rect[3]
        m = read_mask_rgba(self.image, rect, p['mask_layer'], p['mch'],
                           p.get('mask_source', MASK_CHANNEL))
        if p.get('inv_mask'):
            m = _invert_mask_rgba(m)
        self._set_thumb('mask', _surface_grey(m, w, h, blend_kernel.CH_GRAY))
        self._set_mask_hint(False)

    def _clear_thumbs(self):
        for key, t in self.thumbs.items():
            t['surf'] = None
            t['buf'] = None
            t['w'] = t['h'] = 0
            try:
                t['area'].queue_draw()
            except Exception:
                pass
        self._set_mask_hint(False)

    # -- 调度 -----------------------------------------------------------------
    def schedule(self):
        if not self.enabled or self.collect is None or self.pending:
            return
        self.pending = True
        GLib.timeout_add(PREVIEW_DELAY, self._tick)

    def _tick(self):
        self.pending = False
        if self.enabled:
            try:
                self.refresh()
            except Exception as exc:
                # 预览失败不影响对话框本身：停掉画布预览，缩略图留空
                self.enabled = False
                try:
                    Gimp.message("blend preview: %s" % exc)
                except Exception:
                    pass
        return False

    def set_enabled(self, on):
        on = bool(on) and isinstance(self.drawable, Gimp.Layer) \
            and cairo is not None
        self.enabled = on
        self.pending = False
        if on:
            try:
                self.refresh()
            except Exception:
                self.enabled = False
        else:
            self._remove_layer()
            self._clear_thumbs()

    def refresh_now(self):
        if self.collect is None or not self.enabled:
            return
        self.pending = False
        self.refresh()

    def refresh(self):
        p = self.collect()
        if p is None:
            return
        if self.kind == 'apply':
            rect, out, _inb, aux = compute_apply_image(self.image,
                                                       self.drawable, p)
            w, h = rect[2], rect[3]
            self._set_thumb('src', _surface_grey(aux, w, h, p['sch']))
            self._refresh_mask_thumb(p, rect)
            self._set_thumb('res', _surface_rgb(out, w, h))
            if p['result'] == 0:
                self._show_layer('copy', rect, out)
            else:
                self._show_layer('grey', rect, out)
        else:
            rect, grey, b1, b2 = compute_calculations(self.image,
                                                      self.drawable, p)
            iw, ih = rect[2], rect[3]
            g1, g2 = b1, b2
            if p['inv1']:
                g1 = _invert_source_channel(g1, p['ch1'])
            if p['inv2']:
                g2 = _invert_source_channel(g2, p['ch2'])
            self._set_thumb('s1', _surface_grey(g1, iw, ih, p['ch1']))
            self._set_thumb('s2', _surface_grey(g2, iw, ih, p['ch2']))
            self._refresh_mask_thumb(p, rect)
            self._set_thumb('res',
                            _surface_grey(grey, iw, ih, blend_kernel.CH_RED))
            if p['result'] == 3:
                local = _layer_alpha_local(grey, b1, self.drawable, iw, ih)
                dw, dh = _size(self.drawable)
                self._show_layer('copy', (0, 0, dw, dh), local)
            else:
                self._show_layer('grey', rect, grey)

    # -- 主画布临时层 ---------------------------------------------------------
    def _remove_layer(self):
        lay = self.layer
        self.layer = None
        self.layer_key = None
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

    def _show_layer(self, lkind, rect, pixels):
        if not isinstance(self.drawable, Gimp.Layer):
            return
        x, y, w, h = rect
        key = (lkind, w, h, x if lkind == 'grey' else 0,
               y if lkind == 'grey' else 0)
        if self.layer is None or self.layer_key != key:
            self._remove_layer()
            self.image.undo_disable()
            try:
                if lkind == 'copy':
                    lay = self.drawable.copy()
                    lay.set_name(PREVIEW_LAYER_NAME)
                    try:
                        pos = max(0, self.image.get_item_position(self.drawable))
                    except Exception:
                        pos = 0
                    parent = None
                    try:
                        parent = self.drawable.get_parent()
                    except Exception:
                        pass
                    self.image.insert_layer(lay, parent, pos)
                else:
                    lay = Gimp.Layer.new(self.image, PREVIEW_LAYER_NAME, w, h,
                                         Gimp.ImageType.RGBA_IMAGE, 100.0,
                                         Gimp.LayerMode.NORMAL)
                    lay.set_offsets(x, y)
                    lay.fill(Gimp.FillType.TRANSPARENT)
                    self.image.insert_layer(lay, None, 0)
                self.layer = lay
                self.layer_key = key
            finally:
                self.image.undo_enable()
        if self.layer is None:
            return
        self.image.undo_disable()
        try:
            write_rgba(self.layer, (0, 0, w, h), pixels)
        finally:
            self.image.undo_enable()
        try:
            Gimp.displays_flush()
        except Exception:
            pass

    def end(self):
        self.enabled = False
        self.pending = False
        self._remove_layer()
        try:
            if self.active:
                self.image.set_selected_layers(self.active)
        except Exception:
            pass
        try:
            Gimp.displays_flush()
        except Exception:
            pass


def _add_preview_section(body, kind, image, drawable, dlg, triggers,
                         sections, ctx):
    """右侧竖排预览：画布开关 + 三个独立预览区（通道 / 结果 / 蒙版）。

    sections: [(标题, [(缩略图 key, 小标签或 None), ...]), ...]
    A vertical column of three separate preview cards: channel, result, mask."""
    pcol = Gtk.Box.new(Gtk.Orientation.VERTICAL, 8)
    pcol.set_valign(Gtk.Align.START)
    body.add(pcol)

    chkcard = ST.card(6)
    chk = _check(_("Preview on canvas"))
    chk.set_active(True)
    chk.set_tooltip_text(
        _("Show the computed result live on the image (temporary layer, "
          "removed when the dialog closes)"))
    chkcard.add(chk)
    pcol.add(chkcard)

    pv = _Preview(kind, image, drawable)
    for title, items in sections:
        scard = ST.card(8)
        scard.add(ST.sect(_(title)))
        for key, caption in items:
            box = Gtk.Box.new(Gtk.Orientation.VERTICAL, 3)
            if caption:
                box.add(ST.label(_(caption), cls='lb-dim'))
            area = Gtk.DrawingArea.new()
            area.set_size_request(THUMB_W, THUMB_H)
            area.set_halign(Gtk.Align.START)
            area.connect('draw', lambda w, cr, k=key: pv.draw(w, cr, k))
            box.add(area)
            scard.add(box)
            pv.add_thumb(key, area)
            if key == 'mask':
                hint = ST.label(_("Enable mask to preview"), cls='lb-dim')
                hint.set_halign(Gtk.Align.START)
                scard.add(hint)
                pv.mask_hint = hint
        pcol.add(scard)

    if not pv.enabled:
        chk.set_active(False)
        chk.set_sensitive(False)
    pv.collect = ctx.get('collect')
    for trig in triggers:
        if isinstance(trig, Gtk.ComboBox):
            trig.connect('changed', lambda *_a: pv.schedule())
        elif isinstance(trig, Gtk.CheckButton):
            trig.connect('toggled', lambda *_a: pv.schedule())
        elif hasattr(trig, '_on_change'):
            trig._on_change = lambda: pv.schedule()
    chk.connect('toggled', lambda *_a: pv.set_enabled(chk.get_active()))
    dlg.connect('destroy', lambda *_a: pv.end())
    ctx['preview'] = pv
    ctx['preview_chk'] = chk
    ctx['preview_col'] = pcol
    if pv.enabled:
        pv.refresh_now()
    return pv


def build_dialog(kind, image, proc_name=None, drawable=None):
    """建 PS 版式对话框但不 run()：无头回归直接调 ctx 里的控件与 collect()。"""
    ST.install_css()
    is_apply = (kind == 'apply')
    dlg = Gtk.Dialog.new()
    dlg.set_title(_("Apply Image") if is_apply else _("Calculations"))
    dlg.add_button(_("_Cancel"), Gtk.ResponseType.CANCEL)
    ok = dlg.add_button(_("_OK"), Gtk.ResponseType.OK)
    ok.grab_default()
    dlg.set_default_response(Gtk.ResponseType.OK)
    dlg.get_style_context().add_class('lb-dialog')
    ST._style_action_buttons(dlg, adaptive=True)

    outer = Gtk.Box.new(Gtk.Orientation.VERTICAL, 10)
    outer.set_border_width(16)
    dlg.get_content_area().add(outer)
    if is_apply:
        outer.add(ST.header("APPLY IMAGE", _("Apply Image"),
                            _("PS layout · write back to the current layer "
                              "(undoable)")))
    else:
        outer.add(ST.header("CALCULATIONS", _("Calculations"),
                            _("PS layout · result to selection / channel / "
                              "grey layer")))
    body = Gtk.Box.new(Gtk.Orientation.HORIZONTAL, 12)
    body.set_hexpand(True)
    outer.add(body)
    card = ST.card(8)
    card.set_hexpand(True)
    body.add(card)

    ctx = {'kind': kind, 'dlg': dlg, 'card': card, 'body': body,
           'proc_name': proc_name}
    if is_apply:
        # -- 源 -----------------------------------------------------------------
        card.add(ST.sect(_("Source")))
        src = _SourcePicker(image)
        r1 = Gtk.Box.new(Gtk.Orientation.HORIZONTAL, 8)
        r1.add(_plabel(_("Image")))
        r1.add(src.img_c)
        r1.add(src.lay_c)
        card.add(r1)
        schan = _channel_combo()
        inv_src = _check(_("Invert"))
        r2 = Gtk.Box.new(Gtk.Orientation.HORIZONTAL, 8)
        r2.add(_plabel(_("Channel")))
        r2.add(schan)
        r2.add(inv_src)
        card.add(r2)

        # -- 混合 ---------------------------------------------------------------
        card.add(ST.sect(_("Blend")))
        blend_c, opacity = _blend_row(card)
        keep = _check(_("Preserve transparency"))
        card.add(keep)
        scale_n, offset_n = _scale_row(card)

        def update_scale():
            on = blend_c.get_active() in PS_SCALE_MODES
            scale_n.set_sensitive(on)
            offset_n.set_sensitive(on)
        blend_c.connect('changed', lambda *_a: update_scale())
        update_scale()

        # -- 蒙版 ---------------------------------------------------------------
        card.add(ST.sect(_("Mask")))
        mask = _MaskRow(image)
        card.add(mask.box)

        # -- 结果 ---------------------------------------------------------------
        card.add(ST.sect(_("Result")))
        target_c = _combo([_(lab) for _nick, lab in APPLY_TARGETS], 0, 112)
        res_c = _combo([_(lab) for _nick, lab in blend_kernel.APPLY_RESULTS],
                       0, 156)
        r3 = Gtk.Box.new(Gtk.Orientation.HORIZONTAL, 8)
        r3.add(_plabel(_("Target channel")))
        r3.add(target_c)
        r3.add(ST.label(_("Output"), cls='lb-dim'))
        r3.add(res_c)
        card.add(r3)

        def collect():
            _img, layer = src.get()
            mlayer, mch, msrc = mask.get()
            return dict(blend=blend_c.get_active(),
                        opacity=opacity.get_value(),
                        scale=scale_n.get_value(),
                        offset=offset_n.get_value(),
                        tch=target_c.get_active(),
                        sch=schan.get_active(),
                        src_layer=layer,
                        inv_src=bool(inv_src.get_active()),
                        use_mask=bool(mask.use.get_active()),
                        mask_layer=mlayer,
                        mch=mch,
                        mask_source=msrc,
                        inv_mask=bool(mask.inv.get_active()),
                        keep_transp=bool(keep.get_active()),
                        result=res_c.get_active())
        ctx.update({
            'src': src, 'schan': schan, 'inv_src': inv_src,
            'blend_c': blend_c, 'opacity': opacity, 'keep': keep,
            'scale': scale_n, 'offset': offset_n,
            'update_scale': update_scale,
            'mask': mask, 'target_c': target_c, 'res_c': res_c,
            'collect': collect,
        })
        _add_preview_section(
            body, 'apply', image, drawable, dlg,
            [src.img_c, src.lay_c, schan, inv_src, blend_c, opacity, keep,
             scale_n, offset_n, target_c, res_c,
             mask.use, mask.kind_c, mask.mask_c, mask.picker.img_c,
             mask.picker.lay_c, mask.chan, mask.inv],
            [("Channel preview", [('src', None)]),
             ("Result preview", [('res', None)]),
             ("Mask preview", [('mask', None)])],
            ctx)
        return dlg, ctx

    # -- 计算 / Calculations ----------------------------------------------------
    srcs = []
    for key, sect_title in (("s1", _("Source 1")), ("s2", _("Source 2"))):
        card.add(ST.sect(sect_title))
        sp = _SourcePicker(image)
        ch = _channel_combo()
        inv = _check(_("Invert"))
        r1 = Gtk.Box.new(Gtk.Orientation.HORIZONTAL, 8)
        r1.add(_plabel(_("Image")))
        r1.add(sp.img_c)
        r1.add(sp.lay_c)
        card.add(r1)
        r2 = Gtk.Box.new(Gtk.Orientation.HORIZONTAL, 8)
        r2.add(_plabel(_("Channel")))
        r2.add(ch)
        r2.add(inv)
        card.add(r2)
        srcs.append((sp, ch, inv))

    card.add(ST.sect(_("Blend")))
    blend_c, opacity = _blend_row(card)
    scale_n, offset_n = _scale_row(card)

    def update_scale():
        on = blend_c.get_active() in PS_SCALE_MODES
        scale_n.set_sensitive(on)
        offset_n.set_sensitive(on)
    blend_c.connect('changed', lambda *_a: update_scale())
    update_scale()

    card.add(ST.sect(_("Mask")))
    mask = _MaskRow(image)
    card.add(mask.box)

    card.add(ST.sect(_("Result")))
    res_c = _combo([_(lab) for _nick, lab in blend_kernel.CALC_RESULTS],
                   0, 164)
    range_c = _combo([_("Whole layer"), _("Selection only")], 0, 124)
    load_sel = _check(_("Load result as selection"))
    r3 = Gtk.Box.new(Gtk.Orientation.HORIZONTAL, 8)
    r3.add(_plabel(_("Write to")))
    r3.add(res_c)
    r3.add(ST.label(_("Range"), cls='lb-dim'))
    r3.add(range_c)
    card.add(r3)
    r4 = Gtk.Box.new(Gtk.Orientation.HORIZONTAL, 8)
    r4.add(_plabel("", 56))
    r4.add(load_sel)
    card.add(r4)

    def collect():
        (s1, c1, i1), (s2, c2, i2) = srcs
        _i1, l1 = s1.get()
        _i2, l2 = s2.get()
        mlayer, mch, msrc = mask.get()
        return dict(ch1=c1.get_active(), inv1=bool(i1.get_active()),
                    s1_layer=l1, ch2=c2.get_active(),
                    inv2=bool(i2.get_active()), s2_layer=l2,
                    blend=blend_c.get_active(), opacity=opacity.get_value(),
                    scale=scale_n.get_value(), offset=offset_n.get_value(),
                    use_mask=bool(mask.use.get_active()),
                    mask_layer=mlayer,
                    mch=mch, mask_source=msrc,
                    inv_mask=bool(mask.inv.get_active()),
                    scope=range_c.get_active(), result=res_c.get_active(),
                    load_selection=bool(load_sel.get_active()))
    ctx.update({
        'src1': srcs[0][0], 'chan1': srcs[0][1], 'inv1': srcs[0][2],
        'src2': srcs[1][0], 'chan2': srcs[1][1], 'inv2': srcs[1][2],
        'blend_c': blend_c, 'opacity': opacity,
        'scale': scale_n, 'offset': offset_n, 'update_scale': update_scale,
        'mask': mask, 'res_c': res_c, 'range_c': range_c,
        'load_sel': load_sel, 'collect': collect,
    })
    _add_preview_section(
        body, 'calc', image, drawable, dlg,
        [srcs[0][0].img_c, srcs[0][0].lay_c, srcs[0][1], srcs[0][2],
         srcs[1][0].img_c, srcs[1][0].lay_c, srcs[1][1], srcs[1][2],
         blend_c, opacity, scale_n, offset_n, res_c, range_c, load_sel,
         mask.use, mask.kind_c, mask.mask_c, mask.picker.img_c,
         mask.picker.lay_c, mask.chan, mask.inv],
        [("Channel preview", [('s1', "Source 1"), ('s2', "Source 2")]),
         ("Result preview", [('res', None)]),
         ("Mask preview", [('mask', None)])],
        ctx)
    return dlg, ctx


def _run_dialog(procedure, kind, image, drawable=None):
    dlg, ctx = build_dialog(kind, image,
                            procedure.get_name() if procedure else None,
                            drawable)
    ST.attach_dialog(dlg, procedure.get_name() if procedure else 'lb-plugin-blend')
    try:
        resp = dlg.run()
    finally:
        # 先撤掉预览临时层再执行正式操作 / drop the preview layer before
        # the real operation so it never ends up in the result
        pv = ctx.get('preview')
        if pv is not None:
            pv.end()
    dlg.destroy()
    if resp != Gtk.ResponseType.OK:
        return None
    return ctx['collect']()


# ---- 插件类 / the plug-in ---------------------------------------------------

class PsBlend(Gimp.PlugIn):

    # -- 对话框 / dialogs -----------------------------------------------------

    # -- 通用 run / common run --

    def _run_common(self, procedure, run_mode, image, drawable, config,
                    kind, engine, noninteractive_params):
        if image is None:
            return procedure.new_return_values(
                Gimp.PDBStatusType.CALLING_ERROR, GLib.Error(_("No image")))

        self._image = image
        params = None
        if run_mode == Gimp.RunMode.INTERACTIVE:
            params = _run_dialog(procedure, kind, image, drawable)
            if params is None:
                return procedure.new_return_values(
                    Gimp.PDBStatusType.CANCEL, GLib.Error())
        else:
            params = noninteractive_params(config)

        Gimp.context_push()
        try:
            engine(image, drawable, params)
            status = Gimp.PDBStatusType.SUCCESS
            error = GLib.Error()
        except Exception as exc:             # 出错就报，不留半截结果
            Gimp.message("blend: %s" % exc)
            status = Gimp.PDBStatusType.EXECUTION_ERROR
            error = GLib.Error(str(exc))
        Gimp.context_pop()
        return procedure.new_return_values(status, error)

    # -- procedures --

    def apply_image_run(self, procedure, run_mode, image, drawables, config,
                        data):
        def noninteractive(cfg):
            simg = resolve_image(image, cfg.get_property('source-image'))
            slay = resolve_layer(simg, cfg.get_property('source-layer'))
            mimg = resolve_image(image, cfg.get_property('mask-image'))
            mlay = resolve_layer(mimg, cfg.get_property('mask-layer'))
            return dict(blend=cfg.get_property('blend'),
                        opacity=cfg.get_property('opacity'),
                        scale=cfg.get_property('scale'),
                        offset=cfg.get_property('offset'),
                        tch=cfg.get_property('target-channel'),
                        sch=cfg.get_property('source-channel'),
                        src_layer=slay,
                        inv_src=cfg.get_property('invert-source'),
                        use_mask=cfg.get_property('use-mask'),
                        mask_layer=mlay,
                        mch=cfg.get_property('mask-channel'),
                        mask_source=cfg.get_property('mask-source'),
                        inv_mask=cfg.get_property('invert-mask'),
                        keep_transp=cfg.get_property('preserve-transparency'),
                        result=cfg.get_property('result'))

        return self._run_common(procedure, run_mode, image, drawables[0],
                                config, 'apply', run_apply_image,
                                noninteractive)

    def calculations_run(self, procedure, run_mode, image, drawables, config,
                         data):
        def noninteractive(cfg):
            i1 = resolve_image(image, cfg.get_property('source1-image'))
            l1 = resolve_layer(i1, cfg.get_property('source1-layer'))
            i2 = resolve_image(image, cfg.get_property('source2-image'))
            l2 = resolve_layer(i2, cfg.get_property('source2-layer'))
            mimg = resolve_image(image, cfg.get_property('mask-image'))
            mlay = resolve_layer(mimg, cfg.get_property('mask-layer'))
            return dict(ch1=cfg.get_property('source1-channel'),
                        inv1=cfg.get_property('invert-source1'),
                        s1_layer=l1,
                        ch2=cfg.get_property('source2-channel'),
                        inv2=cfg.get_property('invert-source2'),
                        s2_layer=l2,
                        blend=cfg.get_property('blend'),
                        opacity=cfg.get_property('opacity'),
                        scale=cfg.get_property('scale'),
                        offset=cfg.get_property('offset'),
                        use_mask=cfg.get_property('use-mask'),
                        mask_layer=mlay,
                        mch=cfg.get_property('mask-channel'),
                        mask_source=cfg.get_property('mask-source'),
                        inv_mask=cfg.get_property('invert-mask'),
                        result=cfg.get_property('result'),
                        scope=cfg.get_property('scope'),
                        load_selection=cfg.get_property('load-selection'))

        return self._run_common(procedure, run_mode, image, drawables[0],
                                config, 'calc', run_calculations,
                                noninteractive)

    # -- boilerplate --

    def do_set_i18n(self, procname):
        return True, 'gegl-color-ops', None

    def do_query_procedures(self):
        return ['lb-plugin-apply-image', 'lb-plugin-calculations']

    def do_create_procedure(self, name):
        procedure = Gimp.ImageProcedure.new(
            self, name, Gimp.PDBProcType.PLUGIN,
            self.apply_image_run if name.endswith('apply-image')
            else self.calculations_run, None)
        procedure.set_image_types("RGB*, GRAY*")
        procedure.set_sensitivity_mask(Gimp.ProcedureSensitivityMask.DRAWABLE |
                                       Gimp.ProcedureSensitivityMask.DRAWABLES)
        procedure.set_attribution("SuperMrWang", "SuperMrWang", "2026")

        if name.endswith('apply-image'):
            procedure.set_documentation(
                _("Apply Image: blend a layer from any open image onto "
                  "this one, per channel, with mask and opacity"),
                _("Replicates Image > Apply Image from the classic image editor."), name)
            procedure.set_menu_label(_("Apply Image (UI)…"))
            procedure.add_menu_path("<Image>/SuperMrWang/Blend/Apply Image")

            procedure.add_int_argument("blend", _("Blend mode"),
                                       _("0 = Normal .. 25 = Luminosity (PS order)"),
                                       0, 25, 2, GObject.ParamFlags.READWRITE)
            procedure.add_double_argument("opacity", _("Opacity"),
                                          _("Blend strength"), 0.0, 100.0, 100.0,
                                          GObject.ParamFlags.READWRITE)
            procedure.add_double_argument(
                "scale", _("Scale"),
                _("Add/Subtract only: result = (A ± B) / scale + offset"),
                1.0, 2.0, 1.0, GObject.ParamFlags.READWRITE)
            procedure.add_double_argument(
                "offset", _("Offset"),
                _("Add/Subtract only: value added after scaling (-255..255)"),
                -255.0, 255.0, 0.0, GObject.ParamFlags.READWRITE)
            procedure.add_int_argument("target-channel", _("Target channel"),
                                       _("0 RGB, 1 R, 2 G, 3 B, 4 Alpha"),
                                       0, 4, 0, GObject.ParamFlags.READWRITE)
            procedure.add_int_argument("source-channel", _("Source channel"),
                                       _("0 Gray, 1 R, 2 G, 3 B, 4 Alpha, 5 mask"),
                                       0, 5, 0, GObject.ParamFlags.READWRITE)
            procedure.add_int_argument("source-image", _("Source image"),
                                       _("-1 = this image, else index of open images"),
                                       -1, 1024, -1, GObject.ParamFlags.READWRITE)
            procedure.add_string_argument("source-layer", _("Source layer"),
                                          _("Layer name; empty = first layer"),
                                          "", GObject.ParamFlags.READWRITE)
            procedure.add_boolean_argument("use-mask", _("Use mask"),
                                           _("Limit the effect with a mask"),
                                           False, GObject.ParamFlags.READWRITE)
            procedure.add_int_argument("mask-image", _("Mask image"),
                                       _("-1 = this image"),
                                       -1, 1024, -1, GObject.ParamFlags.READWRITE)
            procedure.add_string_argument("mask-layer", _("Mask layer"),
                                          _("Layer name; empty = first layer"),
                                          "", GObject.ParamFlags.READWRITE)
            procedure.add_int_argument("mask-channel", _("Mask channel"),
                                       _("0 Gray .. 5 layer mask"),
                                       0, 5, 0, GObject.ParamFlags.READWRITE)
            procedure.add_boolean_argument("invert-mask", _("Invert mask"),
                                           _("Use the inverted mask"),
                                           False, GObject.ParamFlags.READWRITE)
            procedure.add_boolean_argument("preserve-transparency",
                                           _("Preserve transparency"),
                                           _("Leave transparent pixels alone"),
                                           False, GObject.ParamFlags.READWRITE)
            procedure.add_int_argument("result", _("Result"),
                                       _("0 composite, 1 new grey layer"),
                                       0, 1, 0, GObject.ParamFlags.READWRITE)
            # 追加在末尾：PDB 参数按声明顺序排列，插到中间会让按位置传参的
            # 旧脚本整体错位。/ Appended last: PDB arguments are positional.
            procedure.add_boolean_argument(
                "invert-source", _("Invert source"),
                _("Invert the source channel before blending"),
                False, GObject.ParamFlags.READWRITE)
            procedure.add_int_argument(
                "mask-source", _("Mask source"),
                _("0 channel, 1 layer mask, 2 selection"),
                0, 2, 0, GObject.ParamFlags.READWRITE)
        else:
            procedure.set_documentation(
                _("Calculations: blend two channels from any open image "
                  "into a selection, channel, grey layer or layer alpha"),
                _("Replicates Image > Calculations from the classic image editor."), name)
            procedure.set_menu_label(_("Calculations (UI)…"))
            procedure.add_menu_path("<Image>/SuperMrWang/Blend/Calculations")

            # Source 1 / Source 2 各一套：通道、反相、图像、图层
            # Source 1 / Source 2 each get channel, invert, image and layer
            for prefix, label in (("source1", _("Source 1")),
                                  ("source2", _("Source 2"))):
                procedure.add_int_argument(
                    "%s-channel" % prefix, _("%s channel") % label,
                    _("0 Gray, 1 R, 2 G, 3 B, 4 Alpha, 5 mask"),
                    0, 5, 0, GObject.ParamFlags.READWRITE)
                procedure.add_boolean_argument(
                    "invert-%s" % prefix, _("Invert %s") % label,
                    _("Invert this channel first"), False,
                    GObject.ParamFlags.READWRITE)
                procedure.add_int_argument(
                    "%s-image" % prefix, _("%s image") % label,
                    _("-1 = this image"), -1, 1024, -1,
                    GObject.ParamFlags.READWRITE)
                procedure.add_string_argument(
                    "%s-layer" % prefix, _("%s layer") % label,
                    _("Layer name; empty = first layer"), "",
                    GObject.ParamFlags.READWRITE)
            procedure.add_int_argument("blend", _("Blend mode"),
                                       _("0 = Normal .. 25 = Luminosity (PS order)"),
                                       0, 25, 2, GObject.ParamFlags.READWRITE)
            procedure.add_double_argument("opacity", _("Opacity"),
                                          _("Blend strength"), 0.0, 100.0, 100.0,
                                          GObject.ParamFlags.READWRITE)
            procedure.add_double_argument(
                "scale", _("Scale"),
                _("Add/Subtract only: result = (A ± B) / scale + offset"),
                1.0, 2.0, 1.0, GObject.ParamFlags.READWRITE)
            procedure.add_double_argument(
                "offset", _("Offset"),
                _("Add/Subtract only: value added after scaling (-255..255)"),
                -255.0, 255.0, 0.0, GObject.ParamFlags.READWRITE)
            procedure.add_boolean_argument("use-mask", _("Use mask"),
                                           _("Limit the effect with a mask"),
                                           False, GObject.ParamFlags.READWRITE)
            procedure.add_int_argument("mask-image", _("Mask image"),
                                       _("-1 = this image"),
                                       -1, 1024, -1, GObject.ParamFlags.READWRITE)
            procedure.add_string_argument("mask-layer", _("Mask layer"),
                                          _("Layer name; empty = first layer"),
                                          "", GObject.ParamFlags.READWRITE)
            procedure.add_int_argument("mask-channel", _("Mask channel"),
                                       _("0 Gray .. 5 layer mask"),
                                       0, 5, 0, GObject.ParamFlags.READWRITE)
            procedure.add_boolean_argument("invert-mask", _("Invert mask"),
                                           _("Use the inverted mask"),
                                           False, GObject.ParamFlags.READWRITE)
            procedure.add_int_argument(
                "result", _("Result"),
                _("0 selection, 1 new channel, 2 grey layer, 3 layer alpha"),
                0, 3, 0, GObject.ParamFlags.READWRITE)
            # 追加在末尾：PDB 参数按声明顺序排列，插到中间会让按位置传参的
            # 旧脚本整体错位。/ Appended last: PDB arguments are positional,
            # inserting one in the middle would shift existing scripts.
            procedure.add_int_argument(
                "scope", _("Range"),
                _("0 whole layer, 1 current selection only"),
                0, 1, 0, GObject.ParamFlags.READWRITE)
            procedure.add_boolean_argument(
                "load-selection", _("Load result as selection"),
                _("Also load the computed grey as the image selection"),
                False, GObject.ParamFlags.READWRITE)
            procedure.add_int_argument(
                "mask-source", _("Mask source"),
                _("0 channel, 1 layer mask, 2 selection"),
                0, 2, 0, GObject.ParamFlags.READWRITE)
        return procedure


if __name__ == '__main__':
    Gimp.main(PsBlend.__gtype__, sys.argv)
