#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""===========================================================================
 SuperMrWang · 堆栈降噪 —— GIMP 3 Python 插件
 ---------------------------------------------------------------------------
 purpose   前面几档降噪都是「在**一张图里**找冗余」：邻域平均、尺度收缩、相似
           块匹配。堆栈降噪换了个维度 —— **在时间上找冗余**。同一个场景连拍
           N 张，信号每张都一样，噪点每张都不同，平均之后噪点按 √N 衰减：
           拍 4 张掉一半，拍 16 张掉到四分之一。这是星空、夜景、长曝唯一
           能真正「干净」的路子，任何单帧算法都比不了。
           Stack denoising: average N exposures of the same scene. Noise falls
           as √N because the signal is correlated and the noise is not.

 menu      SuperMrWang → Noise → 堆栈降噪 (Stack Denoise)

 usage     把连拍的几张图**作为图层**叠进同一个图像（文件 → 作为图层打开），
           选中任意一层 → 菜单项。插件把**所有可见栅格图层**取出来，按下面
           的模式合成一张新层放在最上面，原图层不动（可以自己隐藏/删除）。

           两种模式的分工：

             平均 (Mean)    Σ/N。降噪最彻底，但**任何一个移动物体都会拖成
                            半透明的鬼影**。适合静止场景：星空、建筑、静物。
             中值 (Median)  逐像素取中位数。能直接**抹掉移动的人、车、云**，
                            代价是降噪效率比平均差一点（约 0.8 倍）。街拍
                            长曝、旅游景点去路人就是它。

           自动对齐：手持连拍必然有位移，不对齐直接平均会糊成一片。打开后
           按亮度投影的一维互相关估平移量（行、列各一次），再 roll 回去。
           只处理**平移**——旋转、透视、镜头呼吸它管不了，那些要上三脚架。

 note      为什么不用 GIMP 自带的「图层 → 混合 → 平均」：那只能平均，没有中值，
           也没有对齐，而且要先手工把几十层摆好。这里一次点击把「对齐 → 合成
           → 建层」全做完。

           内存：N 层 × 画布尺寸 × 4 通道。10 张 2400 万像素的图约 960 MB，
           会明显吃内存；先缩到工作尺寸再堆栈更实际（堆完再放大，噪点已经
           没了，放大不会把它带回来）。

           中值需要同时持有全部图层，平均可以流式累加——所以平均模式在层数
           很多时更省内存。

 license   GPL-3.0-or-later，见工程根目录 LICENSE
 ==========================================================================="""

import os as _os
import sys as _sys

import gi
gi.require_version('Gimp', '3.0')
gi.require_version('Gegl', '0.4')
from gi.repository import Gimp, Gegl, GLib, GObject

import numpy as np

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


PROC_NAME = 'lb-plugin-stack-denoise'
MENU = '<Image>/SuperMrWang/Noise'
MENU_LAYERS = '<Layers>/SuperMrWang/Noise'

MODE_MEAN = 'mean'
MODE_MEDIAN = 'median'


# ---- 读图层 / read a layer --------------------------------------------------

def _layer_array(layer, w, h):
    """把一层读成 (h, w, 4) 的 uint8，放到整幅画布的坐标系里。

    图层可能带偏移、也可能比画布小（贴进来的素材），所以先读自己的 extent，
    再按交集贴到全画布上。画布外的地方保持透明。
    """
    lw, lh = layer.get_width(), layer.get_height()
    # get_offsets() 返回 (成功标志, x, y)，不是 (x, y)
    _ok, ox, oy = layer.get_offsets()

    raw = layer.get_buffer().get(Gegl.Rectangle.new(0, 0, lw, lh), 1.0,
                                 "R'G'B'A u8", Gegl.AbyssPolicy.NONE)
    src = np.frombuffer(bytes(raw), np.uint8).reshape(lh, lw, 4)

    full = np.zeros((h, w, 4), np.uint8)
    x0, y0 = max(0, ox), max(0, oy)
    x1, y1 = min(w, ox + lw), min(h, oy + lh)
    if x1 > x0 and y1 > y0:
        full[y0:y1, x0:x1] = src[y0 - oy:y1 - oy, x0 - ox:x1 - ox]
    return full


def _projections(arr):
    """亮度投影的**差分**：一列均值 + 一行均值，各做一次相邻差。

    直接拿投影做互相关会被整体明暗趋势骗住 —— 一条线性渐变平移两像素之后
    跟自己几乎一模一样，相关峰在 0 附近是一大片平地，位移估成 0。差分把
    缓慢的趋势消掉，只留结构（边缘、条纹、亮暗交替），峰值才尖。
    """
    gray = arr[..., :3].astype(np.float32).mean(axis=2)
    return np.diff(gray.mean(axis=0)), np.diff(gray.mean(axis=1))


def _best_shift(ref, cur, limit):
    """一维互相关找最佳平移。返回让 cur 与 ref 对齐所需的位移。"""
    n = len(ref)
    ref = ref - ref.mean()
    cur = cur - cur.mean()

    # 有一侧几乎是平的（比如纯垂直条带的图，行投影全相同）就没有可对的信息。
    # 不早退的话所有 s 的点积都是 0，第一个 s = −limit 会「赢」，白移一大截。
    # 判据用标准差而不是最大绝对值：残留噪点让投影有 ±0.1 的毛刺，最大绝对值
    # 看着不为零，标准差却能认出「这条投影其实是一根平线」。0.5 个 8 位灰阶
    # 以下都当无信息 —— 真实照片的行/列投影标准差远大于这个数。
    if float(ref.std()) < 2.0 or float(cur.std()) < 2.0:
        return 0

    best, best_s = -1e30, 0
    for s in range(-limit, limit + 1):
        if s >= 0:
            a, b = ref[s:], cur[:n - s]
        else:
            a, b = ref[:n + s], cur[-s:]
        if len(a) < 8:
            continue
        v = float(np.dot(a, b))
        if v > best:
            best, best_s = v, s
    return best_s


# ---- 合成 / combine ---------------------------------------------------------

def stack_layers(image, mode=MODE_MEAN, align=True):
    """把所有可见栅格图层合成一张，插到最上面。返回新图层。"""
    layers = [l for l in image.get_layers()
              if not l.is_group() and l.get_visible()]
    if len(layers) < 2:
        raise RuntimeError(
            _("Stack denoise needs at least two visible raster layers. "
              "Open the exposures as layers first (File → Open as Layers)."))

    w, h = image.get_width(), image.get_height()

    frames = []
    ref_col = ref_row = None

    for lay in layers:
        arr = _layer_array(lay, w, h)

        if align:
            col, row = _projections(arr)
            if ref_col is None:
                ref_col, ref_row = col, row
            else:
                limit = max(2, min(w, h) // 8)
                dx = _best_shift(ref_col, col, min(limit, w - 1))
                dy = _best_shift(ref_row, row, min(limit, h - 1))
                # _best_shift 返回的 s 满足「参考从 s 起」与本帧从 0 起最像，
                # 也就是 s = −本帧的位移。roll 的位移量恰好等于 s，不用再取负。
                if dx or dy:
                    arr = np.roll(arr, (dy, dx), axis=(0, 1))

        frames.append(arr)

    stack = np.stack(frames, axis=0).astype(np.float32)

    if mode == MODE_MEDIAN:
        out = np.median(stack, axis=0)
    else:
        out = stack.mean(axis=0)

    out = np.clip(out + 0.5, 0, 255).astype(np.uint8)

    image.undo_group_start()
    try:
        new_layer = Gimp.Layer.new(image, _("Stack Denoise (%d layers)") % len(layers),
                                   w, h, Gimp.ImageType.RGBA_IMAGE, 100.0,
                                   Gimp.LayerMode.NORMAL)
        image.insert_layer(new_layer, None, 0)
        buf = new_layer.get_buffer()
        buf.set(Gegl.Rectangle.new(0, 0, w, h), "R'G'B'A u8",
                out.tobytes())
        buf.flush()
    finally:
        image.undo_group_end()

    return new_layer


# ---- 插件 / the plug-in -----------------------------------------------------

class StackDenoisePlugin(Gimp.PlugIn):

    def do_query_procedures(self):
        return [PROC_NAME]

    def do_create_procedure(self, name):
        procedure = Gimp.ImageProcedure.new(
            self, name, Gimp.PDBProcType.PLUGIN, self.run, None)
        procedure.set_image_types("*")
        procedure.set_sensitivity_mask(Gimp.ProcedureSensitivityMask.DRAWABLE)
        procedure.set_menu_label(_("Stack Denoise"))
        procedure.set_documentation(
            _("Average or median a stack of exposures to kill noise"),
            _("Combines every visible raster layer: mean for the cleanest "
              "result on static scenes, median to erase moving subjects. "
              "Optional translation alignment for hand-held bursts."),
            name)
        procedure.add_menu_path(MENU)
        procedure.add_menu_path(MENU_LAYERS)

        choice = Gimp.Choice.new()
        choice.add(MODE_MEAN, 0, _("Mean (cleanest)"),
                   _("Averages all layers. Best noise reduction, but anything "
                     "that moved turns into a ghost."))
        choice.add(MODE_MEDIAN, 1, _("Median (erases moving subjects)"),
                   _("Takes the per-pixel median. Moving people and cars "
                     "disappear; noise reduction is slightly weaker."))
        procedure.add_choice_argument(
            'mode', _("Mode"), _("How the stack is combined"),
            choice, MODE_MEAN, GObject.ParamFlags.READWRITE)

        procedure.add_boolean_argument(
            'align', _("Align layers"),
            _("Estimate translation between frames by cross-correlating "
              "luminance projections. Only fixes shift, not rotation."),
            True, GObject.ParamFlags.READWRITE)

        return procedure

    def run(self, procedure, run_mode, image, drawables, config, data):
        if run_mode == Gimp.RunMode.INTERACTIVE:
            if not _dialog.run_dialog(procedure, run_mode, config):
                return procedure.new_return_values(Gimp.PDBStatusType.CANCEL, None)

        mode = config.get_property('mode') or MODE_MEAN
        align = bool(config.get_property('align'))

        try:
            stack_layers(image, mode=mode, align=align)
        except Exception as exc:
            print('[stack-denoise] %s' % exc, file=_sys.stderr)
            return procedure.new_return_values(
                Gimp.PDBStatusType.EXECUTION_ERROR,
                GLib.Error(str(exc)))

        Gimp.displays_flush()
        return procedure.new_return_values(Gimp.PDBStatusType.SUCCESS, None)


Gimp.main(StackDenoisePlugin.__gtype__, _sys.argv)
