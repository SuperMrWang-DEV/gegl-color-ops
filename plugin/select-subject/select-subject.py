#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""===========================================================================
 SuperMrWang · 选择主体（Select Subject）—— GIMP 3 Python 插件
 ---------------------------------------------------------------------------
 purpose   PS 的「选择 → 主体」只给一张合并的蒙版；合影里有三个人，你还是得
           自己一块块抠。这个插件往前走一步：AI 认出整幅主体之后，按连通域
           把它**拆成实例**，一个主体一层，全部装进同一个图层组，各自一张
           蒙版。原图一个字节不动，哪一层不满意就删掉重来。

           流程：缩略图 → 本机 ComfyUI 的 RMBG（BiRefNet）→ 软 alpha
                 → 二值 → 可选腐蚀断开粘连 → 连通域 → 面积过滤/排序
                 → 每个连通域把软边「长」回来（最近邻多源 BFS）
                 → 图层组 + 每层一张蒙版。

 menu      SuperMrWang → Mask → 选择主体（AI）…

 usage     选中要处理的图层 → 选菜单项 → 调参数 → 确定。
           只有一个主体时**不复制**：直接把蒙版加到当前图层上（和抠图一致）。
           两个及以上才建组、复制层、逐层上蒙版。

 note      三个坑（都已在代码里绕开）：
           1. **RMBG 只给一张合并蒙版**。ComfyUI-RMBG 的 SAM2Segment 内部用
              np.maximum 把所有检测框的蒙版合成一张（源码写死），拿不到实例；
              所以实例化只能自己按连通域做。人站得开就准，抱在一起就分不开
              ——这不是 bug，是方法的边界，参数里的 gap 能断开细连接。
           2. **复制层会连蒙版一起复制**。源图层本来有蒙版时，copy() 出来的层
              也带一张；直接 create_mask 会失败。这里先 APPLY 掉（把旧蒙版
              烘进 alpha，外观不变），再加新的。
           3. **蒙版要走临时图层缩放**。AI 的蒙版是缩略图尺寸，在 Python 里
              插值到 4000×6000 要十几秒；建同尺寸临时图层让 GIMP 自己
              gimp-layer-scale（C）是毫秒级，见 mask_io.selection_from_mask。

 license   GPL-3.0-or-later，见工程根目录 LICENSE
 ==========================================================================="""

import os as _os
import sys as _sys

import gi
gi.require_version('Gimp', '3.0')
from gi.repository import Gimp, GLib, GObject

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
import mask_io
import cutout_math as CM
import subject_math as SM

try:
    import ai_client
except Exception:                  # 没带 _shared/ai_client.py 的裸装情况
    ai_client = None

try:
    import comfy_launcher            # 连不上时自动拉起 ComfyUI
except Exception:
    comfy_launcher = None


PROC = 'lb-plugin-select-subject'

# 图层组和图层名。组用 PASS_THROUGH：组内各层本来就不该互相影响，
# 用户以后往组里拖别的层（比如调色层）也不会被组的混合模式吃掉。
GROUP_NAME = "Subjects"

# 两种取法：
#   auto      整幅图交给 RMBG，按连通域自动拆成一层一个主体（默认）
#   selection 只取「当前选区内」的主体——两人轮廓重叠、自动拆不开时用它
MODE_AUTO = 'auto'
MODE_SELECTION = 'selection'

# 上传给 RMBG 的长边上限：它的 process_res 最大 2048，给更大只是上传变慢。
MAX_UPLOAD_EDGE = 2048

# 默认值都按「合影 / 多件商品」调过：
#   gap=2        两像素腐蚀足够咬断手拉手、衣角搭在一起这类细连接，
#                又不会把手指、耳朵啃掉。
#   min_area=0.3 1024 长边上约 0.3% ≈ 2.4 k 像素，能滤掉反光点和远处的路人，
#                又留得住杯子、手机这种小件。
DEFAULT_GAP = 2
DEFAULT_MIN_AREA = 0.3
DEFAULT_MAX_SUBJECTS = 8
DEFAULT_FEATHER = 1.5
DEFAULT_RESOLUTION = 1024


# ---- PDB 小工具 -------------------------------------------------------------

def _pdb(name, **props):
    proc = Gimp.get_pdb().lookup_procedure(name)
    cfg = proc.create_config()
    for k, v in props.items():
        cfg.set_property(k, v)
    res = proc.run(cfg)
    status = res.index(0)
    if status != Gimp.PDBStatusType.SUCCESS:
        err = res.index(1) if len(res) > 1 else None
        raise RuntimeError("%s: %s" % (name, getattr(err, "message", err)))
    return res


def _ensure_comfy(server=""):
    """AI 操作前的一次性保险：没在跑就按配置的目录拉起来。"""
    if comfy_launcher is None:
        return None
    res = comfy_launcher.ensure_running(server)
    if not res.get("ok"):
        lines = [_("ComfyUI is not running and could not be started: %s")
                 % (res.get("error") or "?")]
        log = (res.get("log") or "").strip()
        if log:
            lines.append(_("Last lines of the log:"))
            lines += ["    " + r for r in log.splitlines()[-10:]]
        lines.append(_("Cut Out (AI) uses the same ComfyUI; the local route "
                       "needs no server."))
        raise RuntimeError("\n".join(lines))
    return res


# ---- AI：整幅主体蒙版 -------------------------------------------------------

def fetch_subject_mask(drawable, model="", resolution=DEFAULT_RESOLUTION,
                       sensitivity=1.0, refine=True, server="", timeout=600.0,
                       client=None, on_tick=None):
    """图层 → (蒙版宽, 蒙版高, 软 alpha, info)。

    返回的 alpha 是**整幅**主体（还没拆），拆的事交给 build_subject_layers。
    单独拎出来是为了让回归能绕开真 ComfyUI，只测「拆 + 建层」那半。
    """
    if ai_client is None:
        raise RuntimeError(_("plugin/_shared/ai_client.py is missing: install "
                             "the _shared folder next to the plug-in"))
    if client is None:
        _ensure_comfy(server)

    tw, th, rgba = mask_io.read_drawable_rgba(drawable, MAX_UPLOAD_EDGE)
    png = ai_client.rgba_png(tw, th, rgba)

    if client is None:
        client = ai_client.ComfyClient(server, timeout=min(timeout, 60.0))
    blob, cinfo = ai_client.cutout(
        client, png, model=model, sensitivity=sensitivity,
        process_res=int(resolution), refine_foreground=bool(refine),
        timeout=timeout, on_tick=on_tick)

    dw, dh, dch, dpx = ai_client.decode_png(blob)
    if dch != 4:
        raise RuntimeError(_("RMBG returned an image without alpha — the "
                             "ComfyUI-RMBG node may be an incompatible build"))
    mask = CM.alpha_to_mask(bytes(dpx[3::4]))
    ratio, lo, hi = CM.mask_stats(mask)
    if ratio < 0.002:
        raise RuntimeError(_("RMBG found no subject (%.1f%% of the pixels kept). "
                             "Try another model or select the subject by hand.")
                           % (100.0 * ratio))

    info = {"model": cinfo.get("model", model),
            "fallback_from": cinfo.get("fallback_from", ""),
            "seconds": cinfo.get("seconds"),
            "foreground": ratio, "mask_min": lo, "mask_max": hi,
            "mask_size": (dw, dh), "thumb": (tw, th)}
    return dw, dh, mask, info


# ---- 拆 + 建层 --------------------------------------------------------------

def _apply_subject_mask(image, layer, mask, mw, mh, feather):
    """把一张软蒙版落成图层蒙版：选区（GIMP 自己缩放）→ 羽化 → create_mask。"""
    mask_io.selection_from_mask(image, mask, mw, mh)
    if float(feather) > 0:
        _pdb('gimp-selection-feather', image=image, radius=float(feather))
    m = layer.create_mask(Gimp.AddMaskType.SELECTION)
    if m is None:
        raise RuntimeError(_("Could not create a layer mask from the selection"))
    layer.add_mask(m)
    Gimp.Selection.none(image)
    return m


def build_subject_layers(image, drawable, mw, mh, mask, gap=DEFAULT_GAP,
                         min_area=DEFAULT_MIN_AREA,
                         max_subjects=DEFAULT_MAX_SUBJECTS,
                         feather=DEFAULT_FEATHER, hide_source=False,
                         keep_selection=False, threshold=128):
    """整幅软蒙版 → 图层组 + 每主体一层。返回 info。

    一个主体：直接把蒙版加在当前图层上（不复制、不建组）——只有一个人的
    照片没必要多出一层一模一样的副本。
    两个以上：建 PASS_THROUGH 组，按面积从大到小复制层、各自上蒙版。
    最大的那个放最上面：用户一眼看到的是「主体 1」，符合直觉。
    """
    subjects = SM.split_subjects(mask, mw, mh, threshold=int(threshold),
                                 gap=int(gap),
                                 min_area=SM.area_px(min_area, mw, mh),
                                 max_subjects=int(max_subjects))
    if not subjects:
        raise RuntimeError(_("No subject found in the mask — try lowering the "
                             "minimum area or using another model."))

    group = None
    names = []
    notes = []

    image.undo_group_start()
    try:
        if len(subjects) == 1:
            old = drawable.get_mask()
            if old is not None:
                # 源层本来就有蒙版：先烘进 alpha（外观不变），否则 add_mask 会失败
                drawable.remove_mask(Gimp.MaskApplyMode.APPLY)
                notes.append("baked_existing_mask")
            _apply_subject_mask(image, drawable, subjects[0]["mask"],
                                mw, mh, feather)
            names = [drawable.get_name()]
        else:
            parent = drawable.get_parent()
            pos = image.get_item_position(drawable)
            group = Gimp.GroupLayer.new(image, _("Subjects"))
            group.set_mode(Gimp.LayerMode.PASS_THROUGH)
            image.insert_layer(group, parent, pos)

            # 倒着插：insert_layer(pos=0) 每次都放到最上面，所以最后插的是最大的
            for i in range(len(subjects) - 1, -1, -1):
                sub = subjects[i]
                copy = drawable.copy()
                copy.set_name(_("Subject %d (%d%%)")
                              % (i + 1, int(round(100.0 * sub["share"]))))
                image.insert_layer(copy, group, 0)

                old = copy.get_mask()
                if old is not None:
                    # 复制层把源层的蒙版也带过来了：烘进 alpha 再加新蒙版，
                    # 否则 create_mask/add_mask 会撞车
                    copy.remove_mask(Gimp.MaskApplyMode.APPLY)
                    notes.append("baked_existing_mask")
                _apply_subject_mask(image, copy, sub["mask"], mw, mh, feather)
                names.append(copy.get_name())

            if hide_source:
                drawable.set_visible(False)

        if keep_selection:
            union = SM.union_masks([s["mask"] for s in subjects], mw, mh)
            mask_io.selection_from_mask(image, union, mw, mh)
        else:
            Gimp.Selection.none(image)
    finally:
        image.undo_group_end()

    return {"count": len(subjects),
            "group": group.get_name() if group is not None else "",
            "layers": names,
            "shares": [round(s["share"], 4) for s in subjects],
            "areas": [s["area"] for s in subjects],
            "boxes": [s["box"] for s in subjects],
            "notes": notes}


# ---- 主流程 -----------------------------------------------------------------

def build_from_selection(image, drawable, mw, mh, mask, selection,
                         feather=DEFAULT_FEATHER, hide_source=False,
                         keep_selection=False, margin=0.0):
    """选区内取一个主体，复制成新层。

    这里**总是复制**（不像 auto 模式的单主体那样原地加蒙版）：用户圈一个人是
    为了把他拿出来用，原图得留着。
    """
    subjects = SM.from_selection(mask, mw, mh, selection,
                                 margin=float(margin))
    if not subjects:
        raise RuntimeError(_("The selection holds no subject — select the person "
                             "or object you want to cut out, then run again."))
    sub = subjects[0]

    image.undo_group_start()
    try:
        copy = drawable.copy()
        copy.set_name(_("Subject (selection)"))
        image.insert_layer(copy, drawable.get_parent(),
                           image.get_item_position(drawable))
        old = copy.get_mask()
        if old is not None:
            # 复制层把源层的蒙版也带过来了：先烘进 alpha，否则加不上新蒙版
            copy.remove_mask(Gimp.MaskApplyMode.APPLY)
        _apply_subject_mask(image, copy, sub["mask"], mw, mh, feather)

        if hide_source:
            drawable.set_visible(False)
        if keep_selection:
            mask_io.selection_from_mask(image, sub["mask"], mw, mh)
        else:
            Gimp.Selection.none(image)
    finally:
        image.undo_group_end()

    return {"count": 1,
            "group": "",
            "layers": [copy.get_name()],
            "shares": [1.0],
            "areas": [sub["area"]],
            "boxes": [sub["box"]],
            "notes": []}


def select_subjects(image, drawable, model="", resolution=DEFAULT_RESOLUTION,
                    sensitivity=1.0, refine=True, gap=DEFAULT_GAP,
                    min_area=DEFAULT_MIN_AREA,
                    max_subjects=DEFAULT_MAX_SUBJECTS,
                    feather=DEFAULT_FEATHER, hide_source=False,
                    keep_selection=False, server="", timeout=600.0,
                    client=None, on_tick=None, mode=MODE_AUTO, margin=0.0):
    """AI 认主体 → 拆实例 → 建层。返回 (info_ai + info_layers)。"""
    if drawable.is_group():
        raise RuntimeError(_("A layer group has no pixels of its own; pick a "
                             "raster layer (right-click the group, then Merge "
                             "Group)."))
    if drawable.get_width() <= 0 or drawable.get_height() <= 0:
        raise RuntimeError(_("The layer is empty — nothing to select"))

    if mode == MODE_SELECTION and not mask_io.has_selection(image):
        raise RuntimeError(_("Nothing is selected — pick the subject with any "
                             "selection tool (ellipse, lasso, quick mask), "
                             "then run again."))

    mw, mh, mask, ainfo = fetch_subject_mask(
        drawable, model=model, resolution=resolution, sensitivity=sensitivity,
        refine=refine, server=server, timeout=timeout, client=client,
        on_tick=on_tick)

    if mode == MODE_SELECTION:
        selection = mask_io.selection_to_mask(image, mw, mh)
        linfo = build_from_selection(
            image, drawable, mw, mh, mask, selection, feather=feather,
            hide_source=hide_source, keep_selection=keep_selection,
            margin=margin)
    else:
        linfo = build_subject_layers(
            image, drawable, mw, mh, mask, gap=gap, min_area=min_area,
            max_subjects=max_subjects, feather=feather,
            hide_source=hide_source, keep_selection=keep_selection)

    info = dict(ainfo)
    info.update(linfo)
    Gimp.displays_flush()
    return info


# ---- 程序注册 ---------------------------------------------------------------

_MODEL_NOTES = {
    "RMBG-2.0": ("", "ready to use"),
    "INSPYRENET": ("needs transparent-background", "needs an extra Python package"),
    "BEN": ("first run downloads 1.1 GB", "first run downloads the weights"),
    "BEN2": ("first run downloads 1.1 GB", "first run downloads the weights"),
}


def _probe_server():
    """注册时问一次服务：可用模型 + 显存。

    两件事是两个 HTTP 请求，各问一遍会让菜单晚出现一两秒，ComfyUI 没起时
    还要各等一次超时。所以合成一次，结果顺着函数返回值往下传。
    """
    out = {"models": [], "vram": 0}
    if ai_client is None:
        return out
    try:
        client = ai_client.ComfyClient(timeout=1.5)
        out["models"] = ai_client.cutout_models(client)
        if out["models"]:
            out["vram"] = ai_client.vram_mb(client)
    except Exception:                                   # noqa: BLE001
        pass
    return out


def _resolution_default(probe):
    """working size 的默认值：大显存抬一档，读不到就按模型原生 1024。"""
    if ai_client is None:
        return DEFAULT_RESOLUTION
    return ai_client.resolution_for_vram(probe.get("vram") or 0,
                                         native=DEFAULT_RESOLUTION)


def _add_model_argument(procedure, probe):
    """模型下拉：连得上 ComfyUI 就列出来，连不上退回文本框。"""
    names = list(probe.get("models") or [])
    vram = int(probe.get("vram") or 0)
    help_text = _("RMBG-2.0 (BiRefNet) gives the cleanest hair and fur and needs "
                  "no extra download. Needs the ComfyUI-RMBG custom node pack.")
    if names:
        try:
            choice = Gimp.Choice.new()
            for idx, name in enumerate(names):
                label, blurb = _MODEL_NOTES.get(name, ("", ""))
                shown = name + ("  — " + _(label) if label else "")
                # 显存不够的模型标出来，但**不禁用**：降一档 working size 往往
                # 就能跑，禁用等于把路堵死。
                if ai_client is not None and not ai_client.vram_fits(name, vram):
                    shown += "  — " + _("needs ~%d GB VRAM") \
                        % ai_client.model_vram_gb(name)
                choice.add(name, idx, shown,
                           _(blurb) or _("From this ComfyUI installation"))
            default = ai_client.preferred_model(names) if ai_client else names[0]
            procedure.add_choice_argument(
                "model", _("Cut-out model"), help_text, choice, default,
                GObject.ParamFlags.READWRITE)
            return
        except Exception:
            pass
    procedure.add_string_argument(
        "model", _("Cut-out model (RMBG-2.0 / INSPYRENET / BEN / BEN2)"),
        help_text, "RMBG-2.0", GObject.ParamFlags.READWRITE)


class SelectSubjectPlugin(Gimp.PlugIn):

    def do_set_i18n(self, procname):
        return True, 'gegl-color-ops', None

    def do_query_procedures(self):
        return [PROC]

    def do_create_procedure(self, name):
        procedure = Gimp.ImageProcedure.new(
            self, name, Gimp.PDBProcType.PLUGIN, self.run, None)
        procedure.set_image_types("RGB*")
        procedure.set_sensitivity_mask(Gimp.ProcedureSensitivityMask.DRAWABLE |
                                       Gimp.ProcedureSensitivityMask.DRAWABLES)
        procedure.set_attribution("SuperMrWang", "SuperMrWang", "2026")
        procedure.set_menu_label(_("Select Subject (AI)"))
        procedure.set_documentation(
            _("Find the subjects with RMBG on a local ComfyUI and split them "
              "into one masked layer each"),
            _("Sends a downscaled copy to ComfyUI-RMBG, takes the returned "
              "alpha, splits it into instances by connected components, and "
              "builds a \"Subjects\" group with one masked copy per subject. "
              "A single subject is masked in place instead of duplicated."),
            name)

        probe = _probe_server()
        _add_model_argument(procedure, probe)

        modes = Gimp.Choice.new()
        modes.add(MODE_AUTO, 0, _("Auto — split every subject"),
                  _("RMBG finds the subjects and each connected blob becomes its "
                    "own masked layer. Fast, but two people whose outlines "
                    "overlap come out as one."))
        modes.add(MODE_SELECTION, 1, _("Selection — only what I selected"),
                  _("Cuts out just the subject inside the current selection, so "
                    "the edge is wherever you drew it. Use this when two people "
                    "overlap and Auto merges them."))
        procedure.add_choice_argument(
            "mode", _("What to extract"),
            _("Auto splits the whole image; Selection takes only what is inside "
              "the current selection (draw one with any selection tool first)"),
            modes, MODE_AUTO, GObject.ParamFlags.READWRITE)

        procedure.add_int_argument(
            "resolution", _("AI working size"),
            _("Long edge sent to ComfyUI (and RMBG's process_res); 1024 is the "
              "model's native size. Defaults one step higher on a big GPU, "
              "which helps when the subject is small in a large photo"),
            512, 2048, _resolution_default(probe),
            GObject.ParamFlags.READWRITE)
        procedure.add_double_argument(
            "sensitivity", _("Sensitivity"),
            _("Higher keeps more of the subject's soft edges"),
            0.0, 1.0, 1.0, GObject.ParamFlags.READWRITE)
        procedure.add_boolean_argument(
            "refine", _("Clean edge colour"),
            _("RMBG's foreground colour estimation — removes the background "
              "colour bleeding into the edge"), True,
            GObject.ParamFlags.READWRITE)
        procedure.add_double_argument(
            "margin", _("Selection margin (%)"),
            _("In Selection mode, the selection only says which subject; the box "
              "around it is grown by this much before taking the AI mask. Raise "
              "it when the cut clips hair tips or toes, but not so far that it "
              "reaches the neighbour"),
            0.0, 40.0, 0.0, GObject.ParamFlags.READWRITE)
        procedure.add_int_argument(
            "gap", _("Separate touching subjects (px)"),
            _("Erodes the mask by n pixels before looking for separate "
              "blobs — 2 breaks hand-in-hand or shelf-neighbour contacts; "
              "0 keeps everything that touches as one subject"),
            0, 16, DEFAULT_GAP, GObject.ParamFlags.READWRITE)
        procedure.add_double_argument(
            "min-area", _("Minimum subject size (%)"),
            _("Blobs smaller than this share of the image are dropped "
              "(reflections, distant passers-by)"),
            0.05, 20.0, DEFAULT_MIN_AREA, GObject.ParamFlags.READWRITE)
        procedure.add_int_argument(
            "max-subjects", _("At most"),
            _("Keep this many subjects, largest first"),
            1, 20, DEFAULT_MAX_SUBJECTS, GObject.ParamFlags.READWRITE)
        procedure.add_double_argument(
            "feather", _("Feather"),
            _("Softens each layer mask's edge; 0 keeps the AI edge as is"),
            0.0, 30.0, DEFAULT_FEATHER, GObject.ParamFlags.READWRITE)
        procedure.add_boolean_argument(
            "hide-source", _("Hide the source layer"),
            _("Hides the original after splitting, so only the masked copies "
              "show (they look identical, this just avoids the duplicate "
              "underneath when you move a subject)"), False,
            GObject.ParamFlags.READWRITE)
        procedure.add_boolean_argument(
            "keep-selection", _("Leave a selection"),
            _("Keeps the whole subject area selected afterwards, ready for "
              "copy / transform"), False, GObject.ParamFlags.READWRITE)

        procedure.add_menu_path("<Image>/SuperMrWang/Mask")
        return procedure

    def run(self, procedure, run_mode, image, drawables, config, data):
        if image is None or not drawables:
            return procedure.new_return_values(
                Gimp.PDBStatusType.CALLING_ERROR,
                GLib.Error(_("No image or no layer selected")))
        if not _dialog.run_dialog(procedure, run_mode, config):
            return procedure.new_return_values(
                Gimp.PDBStatusType.CANCEL, None)

        drawable = drawables[0]
        mode = config.get_property('mode') or MODE_AUTO
        try:
            info = select_subjects(
                image, drawable,
                model=config.get_property('model') or "",
                resolution=config.get_property('resolution'),
                sensitivity=config.get_property('sensitivity'),
                refine=config.get_property('refine'),
                gap=config.get_property('gap'),
                min_area=config.get_property('min-area'),
                max_subjects=config.get_property('max-subjects'),
                feather=config.get_property('feather'),
                hide_source=config.get_property('hide-source'),
                keep_selection=config.get_property('keep-selection'),
                mode=mode,
                margin=config.get_property('margin') / 100.0,
                on_tick=Gimp.progress_pulse)

            count = info.get("count", 1)
            if mode == MODE_SELECTION:
                msg = _("Cut out one subject from the selection into \"%s\".") \
                      % (info.get("layers") or [_("Subject (selection)")])[0]
            elif count > 1:
                msg = _("Found %d subjects — added %d masked layers to the "
                        "\"%s\" group.") % (count, count,
                                            info.get("group") or _("Subjects"))
            else:
                msg = _("Found one subject — the mask was added to the current "
                        "layer (no duplicate).")
            msg += " " + _("AI took %.1f s.") % (info.get("seconds") or 0.0)
            if info.get("fallback_from"):
                msg = _("Model \"%s\" is not on this ComfyUI, used %s "
                        "instead. ") % (info["fallback_from"],
                                        info.get("model", "RMBG")) + msg
            if "baked_existing_mask" in (info.get("notes") or []):
                msg += " " + _("The layer's existing mask was applied to the "
                               "pixels first, because a layer can only carry "
                               "one mask.")
            Gimp.message(msg)
            return procedure.new_return_values(
                Gimp.PDBStatusType.SUCCESS, GLib.Error())
        except Exception as exc:
            Gimp.message("select-subject: %s" % exc)
            return procedure.new_return_values(
                Gimp.PDBStatusType.EXECUTION_ERROR, GLib.Error(str(exc)))


if __name__ == '__main__':
    Gimp.main(SelectSubjectPlugin.__gtype__, _sys.argv)
