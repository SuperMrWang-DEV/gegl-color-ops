#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""===========================================================================
 SuperMrWang · 一键换天 —— GIMP 3 Python 插件
 ---------------------------------------------------------------------------
 purpose   选中照片图层 + 指定一张天空图，一次点击完成换天：
           1. 顶边采 9 个点做种子；容差**只按顶边样本**估（90 分位，夹在
              0.06–0.32）。竖向渐变不参与容差估计，否则容差会被抬到能把
              草地一起吞掉的水平（实测 0.06 → 0.32，草地距顶边蓝天才 0.19）；
           2. 竖向渐变靠**多起点**接：11 列 × 每 6% 图高，过「像天空」判据
              才当种子，踩到非天空就停。每个起点只管自己那一小段；
           3. **漏选保护**：顶行覆盖率 100% 也可能是漏到地面的结果。底边被
              大片选中、颜色不像天空、且与顶边明显不同色 → 判漏，换更紧的
              容差重来，仍不行就报错，而不是把草地一起换掉；
           4. 天空图按 cover 缩放、可再放大（scale）与平移（shift x/y），
              解决「云的位置不对」这个最常见的返工点；
           5. 影调匹配：在图层自己的编码域里算 256 点 LUT，先把均值拉到原
              天空，再把标准差往原天空拉一半。（**不要**改用
              gimp-drawable-levels：它的端点是线性光刻度，直方图报的是
              sRGB，混着用会把整片天空压成一块平灰）；
           6. **边缘去污**：过渡带像素沿 alpha 梯度向内取实心前景色；蒙版外
              那一圈也按满强度替换——收缩 1 px 后露出来的正是抗锯齿的混合
              像素，不处理就是沿轮廓一条亮蓝虚线；
           7. 选区转成新天空图层的图层蒙版，前景自然露出；
           8. **前景重打光**：新天空更暗就 Multiply、更亮就 Screen，按离天际
              线的距离衰减。取的是天空**调色前**的颜色，否则两头一平均就判
              「亮度没差」，自动重打光永远不触发；
           9. 可选把选区另存为 "Sky Mask" 通道，供精修后再重来。
 menu      SuperMrWang → Blend → 一键换天…
 usage     参数见 add_*_argument；核心逻辑在模块级 sky_replace 里，
           tools/check_sky_replace.py 直接调用做回归。
 license   GPL-3.0-or-later，见工程根目录 LICENSE
 ==========================================================================="""

import os as _os
import sys
import sys as _sys

import gi
gi.require_version('Gimp', '3.0')
from gi.repository import Gimp, GLib, GObject, Gegl


def _N_(message):
    return message


# 多语言：查自己的域（gegl-color-ops），语言取自 GIMP 界面设置。
# helper 在 plugin/_shared/ 下；装成单文件时退回 GIMP 默认域。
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

import lb_dialog as _dialog
import mask_io as _mask_io
import refine_math as RM
import sky_math as SM


# ---- 核心逻辑（模块级，供回归脚本直接调用） ---------------------------------

def _pdb_run(name, **props):
    """按名调用 PDB 过程 / call a PDB procedure by name"""
    proc = Gimp.get_pdb().lookup_procedure(name)
    cfg = proc.create_config()
    for k, v in props.items():
        cfg.set_property(k, v)
    return proc.run(cfg)


def _histogram_stats(drawable, channel=0):
    """选区内的直方图 (均值, 标准差)，0..255 刻度。

    GIMP 3.2 返回的 ValueArray：0=返回值个数，1=mean，2=std-dev，
    3=median，4=像素数，5=max，6=min（16×16 半黑半白实测 127.5/127.5）。
    """
    res = _pdb_run('gimp-drawable-histogram', drawable=drawable,
                   channel=channel, start_range=0.0, end_range=1.0)
    return float(res.index(1)), float(res.index(2))


def _is_u8(image):
    """图层是不是 8-bit。看 image.get_precision()，不要看 buffer 的 format
    ——Gegl.Buffer 在 GIMP 3.2 的 Python 绑定里没有 get_format()（踩过）。"""
    u8 = {int(getattr(Gimp.Precision, n))
          for n in ('U8_LINEAR', 'U8_NON_LINEAR', 'U8_GAMMA')
          if hasattr(Gimp.Precision, n)}
    return int(image.get_precision()) in u8


def _apply_lut(image, layer, lut):
    """把 256 点曲线套到图层的 R/G/B 上（alpha 不动）。返回是否改过。

    只做 8-bit：16-bit 图层走 u8 读写会把整幅精度砍掉，为了调个天空的
    亮度不值当，宁可跳过。
    """
    if not _is_u8(image):
        Gimp.message(_("Sky Replace: tone matching needs an 8-bit image, "
                       "skipped."))
        return False
    w, h = layer.get_width(), layer.get_height()
    rect = Gegl.Rectangle.new(0, 0, w, h)
    buf = layer.get_buffer()
    rgba = bytes(bytearray(buf.get(rect, 1.0, "R'G'B'A u8",
                                   Gegl.AbyssPolicy.NONE)))
    out = bytearray(rgba)
    for ch in (0, 1, 2):
        out[ch::4] = rgba[ch::4].translate(lut)
    buf.set(rect, "R'G'B'A u8", bytes(out))
    buf.flush()
    try:
        _pdb_run('gimp-drawable-update', drawable=layer,
                 x=0, y=0, width=w, height=h)
    except Exception:
        pass
    return True


def _pdb_colour_mean(drawable):
    """选区内的 R/G/B 均值（0..255），用来判重打光的方向和染色。"""
    return tuple(_histogram_stats(drawable, ch)[0] for ch in (1, 2, 3))


def _pixel_rgb(drawable, x, y):
    """单点颜色 → (r,g,b) 0..255。采样种子时用，几十次而已。"""
    res = _pdb_run('gimp-drawable-get-pixel', drawable=drawable,
                   **{'x-coord': int(x), 'y-coord': int(y)})
    c = res.index(1)
    r, g, b, _a = c.get_rgba()
    return (r * 255.0, g * 255.0, b * 255.0)


def _top_samples(drawable, w):
    """顶边 9 个种子点 → (坐标表, 颜色表)。取不到色的点直接跳过。"""
    pts = SM.seed_points(w, drawable.get_height())
    colours = []
    keep = []
    for x, y in pts:
        try:
            colours.append(_pixel_rgb(drawable, x, y))
            keep.append((x, y))
        except Exception:
            pass
    return keep, colours


def _sky_like(c):
    """线性空间下的「像天空」判据（只用来挑竖向起点，不敢用它做分割）。

    为什么不直接用 `sky_math.sky_score`：那个函数是照着**显示值**（sRGB
    0..255）标定的，而 `_pixel_rgb` 走 `get_rgba()` 拿到的是线性值。线性
    空间里绿草的 `b−max(r,g)` 只有 −0.03，用 sRGB 判据会被算成 0.44 分，
    直接影响「这一列到底是不是天空」的结论。

    三条判据对应三种天空，取或：
      · `b−r > 0.22`：地平线附近那种饱和的浅蓝；
      · `(b−r)/亮度 > 0.9`：天顶那种**很暗但明显偏蓝**的天空——远山也偏
        蓝，可它的蓝相对自身亮度弱得多（0.8 左右），靠这一条分得开；
      · 低饱和 + 够亮：阴天/白云。

    第一版只写了 `b−r > 0.10`，远山（线性 b−r≈0.16、亮度 0.20）就整片
    通过了：起点撒到山上，泛洪从山上开始长，换完天远山直接消失。
    """
    r, g, b = c[0] / 255.0, c[1] / 255.0, c[2] / 255.0
    mx, mn = max(r, g, b), min(r, g, b)
    sat = (mx - mn) / mx if mx > 0.0 else 0.0
    lum = 0.2126 * r + 0.7152 * g + 0.0722 * b
    blue = b - r
    if blue > 0.22:
        return True
    if lum > 0.01 and blue / lum > 0.9:
        return True
    return sat < 0.18 and lum > 0.40


def _column_seeds(drawable, w, h):
    """沿多列向下补采**确认是天空**的点，当成额外的泛洪种子。

    只从顶边一行起泛洪是不够的：天空从上到下往往是明显的纵向渐变
    （深蓝→浅蓝），而 GIMP 的相似选区是拿「和种子色差多少」判的，渐变
    走一半就断——顶行覆盖率检查又看不出来（顶行确实全是天空）。

    曾经的做法是把这些点并进容差估计，结果容差从 0.06 被抬到 0.32，
    草地与顶边蓝天的距离才 0.19，整幅被吞（换天把地面一起换掉了）。
    现在容差只按顶边算，竖向渐变靠**多起点**接上：每个起点只覆盖自己
    附近那一小段，拼起来就是整片天空。

    网格要够密：只在三列上布点的话，种子之间会留下没被任何一次泛洪够到
    的空档——低空那一片会残留原天空（实测沿山脊一条蓝带）。每列竖向
    隔 0.06 倍图高一个点，踩到非天空就停（天空在山脊之上，往下走没有
    再出现的道理），一张图一百次取色，毫秒级。
    """
    out = []
    depths = [0.04 + 0.06 * i for i in range(10)]
    cols = 11
    for ci in range(cols):
        fx = (ci + 0.5) / cols
        x = int(round(w * fx))
        for fy in depths:
            y = max(1, min(h - 2, int(round(h * fy))))
            try:
                c = _pixel_rgb(drawable, x, y)
            except Exception:
                break
            if not _sky_like(c):
                break                     # 这列到此为止，下面是山/地
            out.append(((x, y), c))
    return out


def _colour_dist(a, b):
    """归一化欧氏距离（0..1），和泛洪容差同一量纲。"""
    s = sum((a[i] - b[i]) ** 2 for i in range(3)) ** 0.5
    return s / 255.0 / 1.732


def _bottom_leak(image, drawable, w, h, ref):
    """底边被大片选上、但底部像素不像天空、也不像顶边那个色 → 漏到地面了。

    只看顶行覆盖率抓不住这种错：顶行全是天空，泛洪一路顺着亮部漏下去，
    覆盖率照样 100%。

    第三个条件「和顶边颜色不同」是给整幅纯色图留的路：那种图顶边和底边
    本来就是同一个颜色，泛洪全选上并不是漏，而是这图里根本没有别的东西
    可分（老行为，回归里有用例）。
    """
    sel = image.get_selection()
    if not sel.bounds(image)[1]:
        return False
    hit = 0
    y = h - 3
    for fx in (0.1, 0.3, 0.5, 0.7, 0.9):
        x = min(w - 2, max(1, int(round(w * fx))))
        if sel.value(image, x, y) <= 0.5:
            continue
        try:
            c = _pixel_rgb(drawable, x, y)
        except Exception:
            continue
        if _sky_like(c) or _colour_dist(c, ref) <= 0.08:
            continue
        hit += 1
    return hit >= 3


def _flood(image, drawable, seeds, threshold):
    """按给定容差从种子点泛洪。阈值等采样参数全部走 context，用完就还。"""
    Gimp.context_push()
    try:
        Gimp.context_set_sample_threshold(threshold)
        Gimp.context_set_sample_merged(False)
        Gimp.context_set_antialias(True)
        Gimp.context_set_sample_criterion(Gimp.SelectCriterion.COMPOSITE)
        Gimp.context_set_sample_transparent(False)
        for i, (x, y) in enumerate(seeds):
            _pdb_run('gimp-image-select-contiguous-color', image=image,
                     operation=int(Gimp.ChannelOps.REPLACE if i == 0
                                   else Gimp.ChannelOps.ADD),
                     drawable=drawable, x=x, y=y)
    finally:
        Gimp.context_pop()


def _top_coverage(image, w):
    """顶行三条扫描线上的选区值均值（0..1）。"""
    sel = image.get_selection()
    if not sel.bounds(image)[1]:                     # non_empty
        return 0.0
    xs = (w // 4, w // 2, 3 * w // 4)
    return sum(sel.value(image, x, 2) for x in xs) / (3.0 * 255.0)


def select_sky(image, drawable, threshold, edge, feather,
               auto_threshold=True, retry=True):
    """泛洪选天空：多样子 → 失败重试 → 收缩/扩张 → 羽化。

    重试是给渐进天空准备的：顶边一朵白云和下方蓝天差得远，单一容差要么
    选不进云、要么把地面吞了。从容差×1.7 再试一次能救回大部分这种情况，
    但**覆盖率判据仍然严格**，所以「顶边根本没有天空」这条失败路径不变
    （条纹图、纯前景图仍然报错）。

    返回 (ok, message)。
    """
    w = image.get_width()
    seeds, colours = _top_samples(drawable, w)
    if not seeds:
        return False, "取不到顶边像素，无法识别天空"

    picked = SM.pick_seeds(colours)
    if picked and len(picked) < len(seeds):
        seeds = [seeds[i] for i in picked]
        colours = [colours[i] for i in picked]

    pool = colours                       # 容差只看顶边，见 _column_seeds
    base = SM.auto_threshold(pool) if auto_threshold else threshold
    tries = (base, min(0.45, base * 1.7)) if retry else (base,)
    extra = _column_seeds(drawable, w, image.get_height())
    extra_pts = [p for p, _c in extra]
    ref = SM.median_colour(colours)

    cov = 0.0
    hit = False
    for attempt, thr in enumerate(tries):
        # 第一轮带上竖向起点（接渐变），之后只用顶边种子——多起点在
        # 「顶边其实不是天空」的场景里更容易误选。
        pts = seeds + extra_pts if attempt == 0 else seeds
        _flood(image, drawable, pts, thr)
        cov = _top_coverage(image, w)
        if cov >= 0.6 and not _bottom_leak(image, drawable, w,
                                           image.get_height(), ref):
            hit = True
            break
        _pdb_run('gimp-selection-none', image=image)
    if not hit:
        # 最后退一档：只从顶边起、容差砍半。渐变天空会选不满（这没关系，
        # 总比把地面一起换掉强），真正的「顶边没有天空」仍然报错。
        _flood(image, drawable, seeds, max(0.04, base * 0.5))
        cov = _top_coverage(image, w)
        if cov >= 0.6 and not _bottom_leak(image, drawable, w,
                                           image.get_height(), ref):
            hit = True
    if not hit:
        _pdb_run('gimp-selection-none', image=image)
        return False, ("顶部扫描线大部分不是天空（覆盖率 %.0f%%）："
                       "顶部没有天空，或天空与前景颜色太接近"
                       % (100.0 * cov))

    if edge > 0:
        _pdb_run('gimp-selection-shrink', image=image, steps=edge)
    elif edge < 0:
        _pdb_run('gimp-selection-grow', image=image, steps=-edge)
    if feather > 0:
        _pdb_run('gimp-selection-feather', image=image, radius=feather)
    return True, ""


def _decontaminate(image, drawable, channel, strength):
    """过渡带去污：改照片图层上那几个像素。

    只在 8-bit 图层上做。原因很实在：读进来是 `R'G'B'A u8`，16-bit 图
    写回去会被量化成 8-bit——为了修一圈边而把整幅精度砍掉，这个买卖不能做。
    宁可跳过去污（并把理由打给用户）。
    """
    if strength <= 0.0:
        return False
    if not _is_u8(image):
        Gimp.message(_("Sky Replace: edge decontamination needs an 8-bit "
                       "image, skipped."))
        return False

    w, h = drawable.get_width(), drawable.get_height()
    mw, mh, mask = _mask_io.read_channel(channel, 0)
    if (mw, mh) != (w, h):
        return False
    rect = Gegl.Rectangle.new(0, 0, w, h)
    buf = drawable.get_buffer()
    rgba = bytes(bytearray(buf.get(rect, 1.0, "R'G'B'A u8",
                                   Gegl.AbyssPolicy.NONE)))
    out = SM.decontaminate_edge(rgba, mask, w, h, strength)
    if out == rgba:
        return False
    buf.set(rect, "R'G'B'A u8", bytes(out))
    buf.flush()
    try:
        _pdb_run('gimp-drawable-update', drawable=drawable,
                 x=0, y=0, width=w, height=h)
    except Exception:
        pass
    return True


def _relight(image, drawable, top_pos, old_rgb, sky_rgb, strength, mode):
    """前景重打光：插一层 Multiply/Screen，蒙版按「离天际线的距离」衰减。

    蒙版的做法：把天空选区缩到 1024 长边，用一次**盒式模糊**软化，再 ×2
    截顶。盒式滤波对阶跃边界的响应正好是一段线性斜坡——边界处 0.5、
    向内 depth 像素归零，乘 2 之后就是「边界 255 → 远处 0」，正是想要的
    衰减。

    为什么不用选区羽化 + 反相：羽化在边界附近的坡度很陡（实测半径 21 px
    时边界外 1.5 px 已经是 73% 前景），再套一层幂次就只剩两行有值，
    重打光等于没做。盒式模糊的衰减距离是能算准的。

    失败（天空盖满全画布、没有前景）就安静返回 None，不打断主流程。
    """
    plan = SM.relight_plan(sky_rgb, old_rgb, mode)
    if plan is None or strength <= 0.0:
        return None
    fill, mmode, amount = plan
    w, h = image.get_width(), image.get_height()
    depth = max(6.0, min(w, h) * 0.25)

    ch = _pdb_run('gimp-selection-save', image=image).index(1)   # 天空选区
    try:
        mw, mh, mask = _mask_io.read_channel(ch, 1024)
    finally:
        image.remove_channel(ch)
    r = max(2, int(round(depth * mw / float(w))))
    soft = RM.box_blur(mask, mw, mh, r, passes=1)
    cov = soft.translate(bytes(min(255, v * 2) for v in range(256)))
    if not any(cov):
        return None
    _mask_io.selection_from_mask(image, cov, mw, mh)

    layer = Gimp.Layer.new(
        image, "Relight", w, h, Gimp.ImageType.RGBA_IMAGE, 100.0,
        Gimp.LayerMode.MULTIPLY if mmode == 1 else Gimp.LayerMode.SCREEN)
    image.insert_layer(layer, None, top_pos + 1)     # 天空层之下、照片之上
    px = bytes(bytearray((int(round(fill[0] * 255.0)),
                          int(round(fill[1] * 255.0)),
                          int(round(fill[2] * 255.0)), 255)))
    buf = layer.get_buffer()
    buf.set(Gegl.Rectangle.new(0, 0, w, h), "R'G'B'A u8", px * (w * h))
    buf.flush()
    mask_obj = layer.create_mask(Gimp.AddMaskType.SELECTION)
    layer.add_mask(mask_obj)
    layer.set_opacity(max(1.0, min(100.0, strength * amount * 100.0)))
    return layer


def sky_replace(image, drawable, sky_file, threshold=0.15, edge=1, feather=2.0,
                match_brightness=True, save_mask_channel=True,
                auto_threshold=True, decontaminate=0.7, match_contrast=0.5,
                relight=0.5, relight_mode=0, sky_scale=100.0,
                sky_shift_x=0.0, sky_shift_y=0.0):
    """一键换天核心流程。sky_file 是 GLib.File。

    返回 (sky_layer, mask, channel_or_None)。
    """
    if sky_file is None or not sky_file.query_exists():
        raise RuntimeError("sky file not found: %s" %
                           (sky_file.get_path() if sky_file else None))

    w, h = image.get_width(), image.get_height()

    image.undo_group_start()
    try:
        ok, msg = select_sky(image, drawable, threshold, edge, feather,
                             auto_threshold=auto_threshold)
        if not ok:
            raise RuntimeError(msg)

        old_mean, old_sd = _histogram_stats(drawable, 0)   # 原天空
        old_rgb = _pdb_colour_mean(drawable)

        # Sky Mask 通道（选区还活着，先存后用）。去污也要用这份 alpha，
        # 所以即使不往用户图里留通道，也临时存一个。
        channel = _pdb_run('gimp-selection-save', image=image).index(1)
        if save_mask_channel:
            channel.set_name("Sky Mask")
        temp_channel = not save_mask_channel

        # 载入天空图 → 插到照片图层正上方（照片不透明，放下面会被完全盖住；
        # 靠蒙版只露出天空区，前景照样显示下面的照片）
        sky_layer = Gimp.file_load_layer(Gimp.RunMode.NONINTERACTIVE,
                                         image, sky_file)
        if sky_layer is None:
            raise RuntimeError("failed to load sky file")
        sky_layer.set_name("Sky")
        pos = image.get_item_position(drawable)
        image.insert_layer(sky_layer, None, pos)

        # cover 缩放（scale>100 时再放大，裁得更狠但云更大）+ 居中 + 平移，
        # 平移量按画布尺寸的百分比给，换尺寸不用重调
        lw, lh = sky_layer.get_width(), sky_layer.get_height()
        s = max(w / lw, h / lh) * max(1.0, sky_scale / 100.0)
        nw = max(w, round(lw * s))
        nh = max(h, round(lh * s))
        _pdb_run('gimp-layer-scale', layer=sky_layer, new_width=nw,
                 new_height=nh, local_origin=False)
        sky_layer.set_offsets(
            int(round((w - nw) / 2.0 + sky_shift_x * w / 100.0)),
            int(round((h - nh) / 2.0 + sky_shift_y * h / 100.0)))

        # 重打光要看天空**本来的**颜色，所以必须在调色之前取。取晚了就会
        # 拿到已经拉到原天空均值的那份——两头一平均，`relight_plan` 判
        # 「亮度没差」，自动重打光永远不触发（换落日照样打正午的光）。
        sky_rgb_raw = _pdb_colour_mean(sky_layer)

        # 亮度匹配 + 对比度匹配：都在**图层自己的编码域**里用 LUT 做。
        # 走 gimp-drawable-levels 是错的——它的端点是线性光刻度，直方图
        # 报的是 sRGB，混着用会把天空压成一块平灰（详见 sky_math.gamma_lut）。
        if match_brightness:
            lut = SM.gamma_lut(old_mean / 255.0,
                               _histogram_stats(sky_layer, 0)[0] / 255.0)
            if lut is not None:
                _apply_lut(image, sky_layer, lut)

            # 对比度：均值对上之后，把标准差往旧天空那边拉一半。不做这一步，
            # 换上一张戏剧性的云会比原图「硬」很多。
            if match_contrast > 0.0:
                m2, sd2 = _histogram_stats(sky_layer, 0)
                lut = SM.contrast_lut(m2 / 255.0, sd2 / 255.0,
                                      old_sd / 255.0, match_contrast)
                if lut is not None:
                    _apply_lut(image, sky_layer, lut)

        # 边缘去污要赶在「选区变蒙版」之前——它用的就是这份 alpha
        if decontaminate > 0.0:
            _decontaminate(image, drawable, channel, decontaminate)
        if temp_channel:
            image.remove_channel(channel)
            channel = None

        # 选区 → 天空图层的蒙版：白=天空露出新图，黑=前景盖住新图
        mask = sky_layer.create_mask(Gimp.AddMaskType.SELECTION)
        sky_layer.add_mask(mask)

        # 前景重打光（会改选区，所以放在蒙版做出来之后）
        if relight > 0.0:
            _relight(image, drawable, pos, old_rgb, sky_rgb_raw,
                     relight, relight_mode)

        _pdb_run('gimp-selection-none', image=image)
    finally:
        image.undo_group_end()
    Gimp.displays_flush()
    return sky_layer, mask, channel


# ---- 程序包装 / procedure wrapper -------------------------------------------

class SkyReplacePlugin(Gimp.PlugIn):

    def do_set_i18n(self, procname):
        return True, 'gegl-color-ops', None

    def do_query_procedures(self):
        return ['lb-plugin-sky-replace']

    def do_create_procedure(self, name):
        procedure = Gimp.ImageProcedure.new(
            self, name, Gimp.PDBProcType.PLUGIN, self.run, None)
        procedure.set_image_types("RGB*")
        procedure.set_sensitivity_mask(Gimp.ProcedureSensitivityMask.DRAWABLE |
                                       Gimp.ProcedureSensitivityMask.DRAWABLES)
        procedure.set_attribution("SuperMrWang", "SuperMrWang", "2026")
        procedure.set_menu_label(_("一键换天（Sky Replace）…"))
        procedure.add_menu_path("<Image>/SuperMrWang/Blend")
        procedure.set_documentation(
            _("Sky Replace: segment the sky from the top edge, blend a new "
              "sky with edge decontamination and scene-aware relighting"),
            _("One-click sky replacement. Multi-seed flood fill with adaptive "
              "tolerance, tone matching (mean + contrast), edge "
              "decontamination along the alpha gradient, and a distance-"
              "falloff relight layer for the foreground."),
            name)
        procedure.add_file_argument(
            "sky-file", _("Sky image"),
            _("New sky picture; it is scaled to cover the canvas"),
            Gimp.FileChooserAction.OPEN, False, None,
            GObject.ParamFlags.READWRITE)
        procedure.add_double_argument(
            "threshold", _("Threshold"),
            _("Flood-fill sample threshold (0..0.5); ignored when "
              "Auto threshold is on"), 0.0, 0.5, 0.15,
            GObject.ParamFlags.READWRITE)
        procedure.add_int_argument(
            "edge", _("Edge shift"),
            _("Positive shrinks the sky mask by n px, negative grows it"),
            -10, 10, 1, GObject.ParamFlags.READWRITE)
        procedure.add_double_argument(
            "feather", _("Feather"),
            _("Feather radius of the sky mask"), 0.0, 50.0, 2.0,
            GObject.ParamFlags.READWRITE)
        procedure.add_boolean_argument(
            "match-brightness", _("Match brightness"),
            _("Gamma-match the new sky brightness to the old sky region"),
            True, GObject.ParamFlags.READWRITE)
        procedure.add_boolean_argument(
            "save-mask-channel", _("Save mask channel"),
            _("Keep the sky mask as a 'Sky Mask' channel for refinement"),
            True, GObject.ParamFlags.READWRITE)
        procedure.add_boolean_argument(
            "auto-threshold", _("Auto threshold"),
            _("Pick the flood-fill tolerance from the top-edge samples; "
              "turn off to use Threshold as given"),
            True, GObject.ParamFlags.READWRITE)
        procedure.add_double_argument(
            "decontaminate", _("Edge decontamination"),
            _("0..1. Pull edge pixels toward the solid foreground colour to "
              "kill the halo left by the old sky (8-bit images only)"),
            0.0, 1.0, 0.7, GObject.ParamFlags.READWRITE)
        procedure.add_double_argument(
            "match-contrast", _("Match contrast"),
            _("0..1. Blend the new sky's contrast toward the old sky's; 0 "
              "keeps the new sky untouched"), 0.0, 1.0, 0.5,
            GObject.ParamFlags.READWRITE)
        procedure.add_double_argument(
            "relight", _("Foreground relight"),
            _("0..1. Tint and darken/brighten the foreground near the "
              "horizon to match the new sky; 0 disables it"),
            0.0, 1.0, 0.5, GObject.ParamFlags.READWRITE)
        procedure.add_int_argument(
            "relight-mode", _("Relight mode"),
            _("0 = auto (darken when the new sky is darker), 1 = multiply "
              "(darken), 2 = screen (lighten)"), 0, 2, 0,
            GObject.ParamFlags.READWRITE)
        procedure.add_double_argument(
            "sky-scale", _("Sky scale"),
            _("100 = cover the canvas; larger crops in further so the "
              "clouds look bigger"), 100.0, 300.0, 100.0,
            GObject.ParamFlags.READWRITE)
        procedure.add_double_argument(
            "sky-shift-x", _("Sky shift X"),
            _("Horizontal sky offset, percent of the canvas width"),
            -50.0, 50.0, 0.0, GObject.ParamFlags.READWRITE)
        procedure.add_double_argument(
            "sky-shift-y", _("Sky shift Y"),
            _("Vertical sky offset, percent of the canvas height"),
            -50.0, 50.0, 0.0, GObject.ParamFlags.READWRITE)
        return procedure

    def run(self, procedure, run_mode, image, drawables, config, data):
        if image is None or not drawables:
            return procedure.new_return_values(
                Gimp.PDBStatusType.CALLING_ERROR,
                GLib.Error(_("No image or no active layer")))
        if not _dialog.run_dialog(procedure, run_mode, config):
            return procedure.new_return_values(
                Gimp.PDBStatusType.CANCEL, None)
        try:
            sky_replace(image, drawables[0],
                        config.get_property('sky-file'),
                        config.get_property('threshold'),
                        config.get_property('edge'),
                        config.get_property('feather'),
                        config.get_property('match-brightness'),
                        config.get_property('save-mask-channel'),
                        config.get_property('auto-threshold'),
                        config.get_property('decontaminate'),
                        config.get_property('match-contrast'),
                        config.get_property('relight'),
                        config.get_property('relight-mode'),
                        config.get_property('sky-scale'),
                        config.get_property('sky-shift-x'),
                        config.get_property('sky-shift-y'))
            return procedure.new_return_values(
                Gimp.PDBStatusType.SUCCESS, GLib.Error())
        except Exception as exc:
            Gimp.message("sky-replace: %s" % exc)
            return procedure.new_return_values(
                Gimp.PDBStatusType.EXECUTION_ERROR, GLib.Error(str(exc)))


if __name__ == '__main__':
    Gimp.main(SkyReplacePlugin.__gtype__, sys.argv)
