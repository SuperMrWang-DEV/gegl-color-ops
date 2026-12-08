#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""===========================================================================
 tools/check_cutout.py · 抠图插件的纯 Python 回归（不需要 GIMP、不需要显卡）
 ---------------------------------------------------------------------------
 测什么
   1. cutout_math：边缘种子点（数量、避开四角、不越界、小图不炸）、图层偏移
      换算、alpha→蒙版（残影闸）、蒙版统计、覆盖率、cover 缩放、背景三选一
   2. ai_client：抠图工作流只有三个节点、RMBG 的参数名一个不差（写错就静默
      取默认值，画出来是整张图）、background 固定 Alpha
   3. mock 端到端：上传 → RMBG → 取回，alpha 是不是「左背景/右主体」那个
      已知形状；模型名不在列表时退回第一个
   4. 节点包缺失时的错误文案：要能照着做（说清装哪个仓库），而不是把
      ComfyUI 的 node_errors 原样甩出来
   5. 插件源码静态约束：菜单挂在 SuperMrWang/Mask、背景层插在 pos+1（插到
      pos 会把照片盖住）、本地版必须反选、AI 版必须用 alpha 当蒙版

 跑法   python tools/check_cutout.py
 ==========================================================================="""

import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "plugin", "_shared"))
sys.path.insert(0, HERE)

import ai_client as AC  # noqa: E402
import cutout_math as CM  # noqa: E402
import mock_comfy  # noqa: E402

PLUG = os.path.join(ROOT, "plugin", "cutout", "cutout.py")
PLUG_SUBJECT = os.path.join(ROOT, "plugin", "select-subject", "select-subject.py")

PASS = 0
FAIL = []
SECTION = ""


def section(name):
    global SECTION
    SECTION = name
    print("\n" + name)


def ok(label, cond, detail=""):
    global PASS
    if cond:
        PASS += 1
    else:
        FAIL.append("%s / %s（%s）" % (SECTION, label, detail))
        print("  FAIL %s  %s" % (label, detail))


def near(a, b, tol=1e-6):
    return abs(a - b) <= tol


# ---- 1. 数学 -----------------------------------------------------------------

def test_seeds():
    section("1. 边缘种子点")
    seeds = CM.edge_seeds(1000, 800, per_edge=5)
    # 每条边 5 个 → 20 个；四个角不在里面
    ok("1000×800 撒 5 点/边 → 20 个种子", len(seeds) == 20, len(seeds))
    ok("全部落在画布内",
       all(0 <= x < 1000 and 0 <= y < 800 for x, y in seeds), seeds[:3])
    ok("避开四个角（inset≥2）",
       not any((x < 2 or x > 997 or y < 2 or y > 797) and
               (x < 2 or x > 997) and (y < 2 or y > 797) for x, y in seeds))
    ok("顶边点都在 y=2 上", sum(1 for x, y in seeds if y == 2) == 5,
       [y for x, y in seeds][:6])
    ok("左边点都在 x=2 上", sum(1 for x, y in seeds if x == 2) == 5)
    # 种子沿边均匀分布（不挤在角上）
    top = sorted(x for x, y in seeds if y == 2)
    gaps = [b - a for a, b in zip(top, top[1:])]
    ok("顶边种子间距均匀（最大/最小 < 1.3）",
       max(gaps) <= min(gaps) * 1.3, (min(gaps), max(gaps)))

    tiny = CM.edge_seeds(12, 9, per_edge=8)
    ok("小图不越界", all(0 <= x < 12 and 0 <= y < 9 for x, y in tiny), tiny)
    ok("小图去重后数量合理", 0 < len(tiny) <= 32, len(tiny))
    ok("per_edge=1 每边一个 → 4 个", len(CM.edge_seeds(200, 100, 1)) == 4,
       CM.edge_seeds(200, 100, 1))


def test_offset():
    section("2. 偏移与图层边界")
    seeds = CM.edge_seeds(1000, 800, 5)
    moved = CM.offset_seeds(seeds, 0, 0, 1000, 800)
    ok("偏移 0 时原样保留", moved == seeds, len(moved))
    # 图层只盖住画布左上角 300×200：只有落进去的种子留下
    small = CM.offset_seeds(seeds, 0, 0, 300, 200)
    ok("只保留落在图层内的种子", 0 < len(small) < 20, len(small))
    ok("换算成图层局部坐标",
       all(0 <= x < 300 and 0 <= y < 200 for x, y in small), small[:3])
    outside = CM.offset_seeds(seeds, 5000, 5000, 300, 200)
    ok("图层整个在画布外时退回图层自己的四边", len(outside) == 20, len(outside))


def test_alpha_mask():
    section("3. alpha → 蒙版")
    alpha = bytes([0, 1, 7, 8, 9, 60, 128, 254, 255])
    mask = CM.alpha_to_mask(alpha, floor=8)
    ok("低于 8 的残影压成 0", list(mask[:3]) == [0, 0, 0], list(mask[:3]))
    ok("8 及以上原样保留", list(mask[3:]) == [8, 9, 60, 128, 254, 255],
       list(mask[3:]))
    ok("floor=0 时一个字节都不改",
       CM.alpha_to_mask(alpha, floor=0) == alpha)
    ok("floor 超出范围被夹紧（不炸，只留纯白）",
       CM.alpha_to_mask(alpha, floor=999) == bytes([0] * 7 + [254, 255]))

    ratio, lo, hi = CM.mask_stats(bytes([0, 0, 255, 255]))
    ok("前景占比按 >127 算", near(ratio, 0.5), ratio)
    ok("mask_stats 的 min/max", (lo, hi) == (0, 255), (lo, hi))
    ok("空蒙版不炸", CM.mask_stats(b"") == (0.0, 0, 0))

    # BiRefNet 的 matting 头把主体内部压成 254，整图一个 255 都没有。
    # 250 以上吸附成实心，发丝（30~200）一个都不许动。
    snapped = CM.snap_solid(bytes([0, 30, 100, 200, 249, 250, 252, 254, 255]))
    ok("250 及以上吸附成 255",
       list(snapped[5:]) == [255, 255, 255, 255], list(snapped[5:]))
    ok("249 不动（阈值卡在 250）", snapped[4] == 249, snapped[4])
    ok("发丝 30/100/200 一个都没动",
       list(snapped[1:4]) == [30, 100, 200], list(snapped[1:4]))
    ok("全透明不动", snapped[0] == 0)
    ok("空 alpha 不炸", CM.snap_solid(b"") == b"")
    ok("floor=255 时原样返回（不把 254 也吸掉）",
       CM.snap_solid(bytes([254, 255]), floor=255) == bytes([254, 255]))
    # 真实数据：HR-matting 整图 0 个 255，吸附后主体内部应该都是 255
    ok("实测形状：254 一片吸完",
       set(CM.snap_solid(bytes([254] * 100))) == {255})


def test_coverage():
    section("4. 覆盖率与 cover")
    ok("全选中 → 1.0", near(CM.coverage([255, 255, 255]), 1.0))
    ok("全没中 → 0.0", near(CM.coverage([0, 0, 0]), 0.0))
    ok("一半 → 0.5", near(CM.coverage([255, 0, 255, 0]), 0.5))
    ok("空采样 → 0.0（不除零）", CM.coverage([]) == 0.0)

    nw, nh, ox, oy = CM.fit_cover(1000, 500, 800, 800)
    ok("宽图 cover：高度对齐、左右居中裁掉",
       (nw, nh) == (1600, 800) and (ox, oy) == (-400, 0), (nw, nh, ox, oy))
    nw, nh, ox, oy = CM.fit_cover(500, 1000, 800, 800)
    ok("竖图 cover：宽度对齐、上下居中裁掉",
       (nw, nh) == (800, 1600) and (ox, oy) == (0, -400), (nw, nh, ox, oy))
    ok("同尺寸不动",
       CM.fit_cover(800, 800, 800, 800) == (800, 800, 0, 0))


def test_background():
    section("5. 背景三选一")
    ok("transparent 原样", CM.normalize_background("transparent") == "transparent")
    ok("colour 拼写也认", CM.normalize_background("colour") == "color")
    ok("white 当纯色", CM.normalize_background("white") == "color")
    ok("选了纯色但没给颜色 → 退回透明",
       CM.normalize_background("color", have_color=False) == "transparent")
    ok("选了图片但没给文件 → 退回透明",
       CM.normalize_background("image", have_image=False) == "transparent")
    ok("空值 → 透明", CM.normalize_background("") == "transparent")
    ok("choice 顺序固定为 透明/纯色/图片",
       CM.BACKGROUND_CHOICES == ("transparent", "color", "image"),
       CM.BACKGROUND_CHOICES)


# ---- 2. 工作流 ---------------------------------------------------------------

def test_workflow():
    section("6. 抠图工作流")
    wf = AC.build_cutout_workflow("src.png", model="RMBG-2.0", process_res=1024,
                                  refine_foreground=True)
    ok("只有三个节点（LoadImage/RMBG/SaveImage）", len(wf) == 3, sorted(wf))
    kinds = sorted(n["class_type"] for n in wf.values())
    ok("节点类型对得上",
       kinds == ["LoadImage", "RMBG", "SaveImage"], kinds)
    rm = wf["2"]["inputs"]
    ok("RMBG 接到 LoadImage 的 IMAGE 上", rm["image"] == ["1", 0], rm["image"])
    ok("background 固定 Alpha（不然回来的是带色底的图）",
       rm["background"] == "Alpha", rm.get("background"))
    ok("模型名透传", rm["model"] == "RMBG-2.0", rm.get("model"))
    ok("process_res 透传", rm["process_res"] == 1024, rm.get("process_res"))
    ok("refine_foreground 透传", rm["refine_foreground"] is True)
    ok("不主动卸载模型（下一次抠图更快）", rm["unload_model"] is False)
    ok("输出接到 SaveImage",
       wf["3"]["inputs"]["images"] == ["2", 0], wf["3"]["inputs"])


def test_birefnet():
    section("6b. BiRefNet 分支（节点包里的第二个抠图节点）")
    # 节点反查：两个节点的模型名不重叠，靠名字就能定该塞哪个
    ok("RMBG-2.0 走 RMBG 节点", AC.node_for_model("RMBG-2.0") == "RMBG",
       AC.node_for_model("RMBG-2.0"))
    ok("BEN2 走 RMBG 节点", AC.node_for_model("BEN2") == "RMBG")
    ok("BiRefNet-HR 走 BiRefNetRMBG 节点",
       AC.node_for_model("BiRefNet-HR") == "BiRefNetRMBG",
       AC.node_for_model("BiRefNet-HR"))
    ok("表里没有的 BiRefNet 变体按前缀兜底（节点包升级不用改代码）",
       AC.node_for_model("BiRefNet-whatever-2030") == "BiRefNetRMBG",
       AC.node_for_model("BiRefNet-whatever-2030"))
    ok("Lucida 也归 BiRefNet 节点", AC.node_for_model("Lucida") == "BiRefNetRMBG")
    ok("完全不认识的名字退回 RMBG（老路径不断）",
       AC.node_for_model("MysteryModel") == "RMBG")
    ok("空模型名不炸", AC.node_for_model("") == "RMBG")

    # process_res 只有 RMBG 节点吃
    ok("RMBG 节点吃 process_res", AC.takes_process_res("RMBG-2.0") is True)
    ok("BiRefNet 节点不吃 process_res",
       AC.takes_process_res("BiRefNet-HR") is False)

    # 原生分辨率
    ok("BiRefNet-HR 原生 2048", AC.native_res("BiRefNet-HR") == 2048)
    ok("BiRefNet-HR-matting 原生 2048", AC.native_res("BiRefNet-HR-matting") == 2048)
    ok("BiRefNet_lite-2K 原生 2048", AC.native_res("BiRefNet_lite-2K") == 2048)
    ok("BiRefNet_512x512 就是 512", AC.native_res("BiRefNet_512x512") == 512)
    ok("BiRefNet-general 是 1024", AC.native_res("BiRefNet-general") == 1024)
    ok("RMBG-2.0 没写死，按传进来的 default",
       AC.native_res("RMBG-2.0", 1536) == 1536)

    # 工作流：按节点分流
    wf = AC.build_cutout_workflow("src.png", model="BiRefNet-HR-matting",
                                  process_res=1024, refine_foreground=True)
    ok("BiRefNet 工作流还是三个节点", len(wf) == 3, sorted(wf))
    node = wf["2"]
    ok("class_type 是 BiRefNetRMBG", node["class_type"] == "BiRefNetRMBG",
       node["class_type"])
    ok("不往 BiRefNet 节点塞 process_res（塞了会被 /prompt 的输入校验拒掉）",
       "process_res" not in node["inputs"], sorted(node["inputs"]))
    ok("BiRefNet 也走 Alpha 背景", node["inputs"]["background"] == "Alpha")
    for key in ("image", "model", "sensitivity", "mask_blur", "mask_offset",
                "invert_output", "refine_foreground", "unload_model"):
        ok("BiRefNet 工作流带 %s" % key, key in node["inputs"], sorted(node["inputs"]))
    ok("BiRefNet 的模型名原样透传",
       node["inputs"]["model"] == "BiRefNet-HR-matting")

    wf2 = AC.build_cutout_workflow("src.png", model="RMBG-2.0", process_res=1536)
    ok("RMBG 工作流仍然带 process_res",
       wf2["2"]["inputs"].get("process_res") == 1536, wf2["2"]["inputs"])
    ok("RMBG 工作流的 class_type 没变", wf2["2"]["class_type"] == "RMBG")

    # 权重与显存表
    ok("BiRefNet-HR 的权重大小记了（424 MB，HF 的 content-length）",
       AC.CUTOUT_WEIGHT_MB.get("BiRefNet-HR") == 424,
       AC.CUTOUT_WEIGHT_MB.get("BiRefNet-HR"))
    ok("每个 BiRefNet 变体都有显存估计",
       all(m in AC.CUTOUT_MODEL_VRAM_MB for m in AC.BIREFNET_MODELS),
       [m for m in AC.BIREFNET_MODELS if m not in AC.CUTOUT_MODEL_VRAM_MB])
    ok("BiRefNet-HR 在 8 GB 卡上算够（实测 3070 Ti 只用了 2.4 GB）",
       AC.vram_fits("BiRefNet-HR", 8192),
       "%d GB" % AC.model_vram_gb("BiRefNet-HR"))
    ok("BiRefNet-HR 在 3 GB 卡上标不够",
       not AC.vram_fits("BiRefNet-HR", 3072))
    ok("BiRefNet-general 在 8 GB 卡上算够",
       AC.vram_fits("BiRefNet-general", 8192))
    ok("BiRefNet_lite-2K 在 8 GB 卡上算够",
       AC.vram_fits("BiRefNet_lite-2K", 8192))

    # mock 端到端
    srv = mock_comfy.start_mock()
    try:
        client = AC.ComfyClient(srv.url, timeout=10)
        models = AC.cutout_models(client)
        ok("模型列表合并了两个节点",
           "RMBG-2.0" in models and "BiRefNet-HR" in models, models)
        ok("RMBG 节点那批排在前面（开箱即用的先看到）",
           models.index("RMBG-2.0") < models.index("BiRefNet-HR"), models)
        ok("合并后不重复", len(models) == len(set(models)), models)
        ok("默认仍挑 RMBG-2.0", AC.preferred_model(models) == "RMBG-2.0",
           AC.preferred_model(models))

        w, h = 80, 50
        rgba = bytearray(w * h * 4)
        for i in range(w * h):
            rgba[i * 4:i * 4 + 4] = bytes((10, 200, 30, 255))
        blob, info = AC.cutout(client, AC.rgba_png(w, h, bytes(rgba)),
                               model="BiRefNet-HR-matting", process_res=512)
        dw, dh, dch, dpx = AC.decode_png(blob)
        ok("BiRefNet 走 mock 能取回同尺寸的图", (dw, dh) == (w, h), (dw, dh))
        ok("BiRefNet 回来的也带 alpha", dch == 4, dch)
        ok("info 记了实际用的节点", info.get("node") == "BiRefNetRMBG",
           info.get("node"))
        ok("info 的 res 是模型原生的 2048（不是我们传的 512）",
           info.get("res") == 2048, info.get("res"))
    finally:
        srv.stop()


# ---- 3. mock 端到端 ---------------------------------------------------------
class _NoNodeClient(object):
    """只答 /upload 与 /prompt，没有 /object_info/RMBG 的假客户端。"""

    def _request(self, path, payload=None, timeout=None, raw=False):
        raise AC.ComfyError("404 not found: " + path)


def test_mock_roundtrip():
    section("7. mock 端到端")
    srv = mock_comfy.start_mock()
    try:
        client = AC.ComfyClient(srv.url, timeout=10)
        ok("mock 报告节点包在位", AC.cutout_available(client) is True)
        # mock 的两个节点各给一批模型，合并后 RMBG 那两个在前
        ok("mock 的模型列表是两个节点拼起来的",
           AC.cutout_models(client)[:2] == ["RMBG-2.0", "INSPYRENET"],
           AC.cutout_models(client))

        w, h = 100, 60
        rgba = bytearray(w * h * 4)
        for i in range(w * h):
            rgba[i * 4:i * 4 + 4] = bytes((200, 120, 60, 255))
        blob, info = AC.cutout(client, AC.rgba_png(w, h, bytes(rgba)),
                               model="RMBG-2.0", process_res=512)
        dw, dh, dch, dpx = AC.decode_png(blob)
        ok("回来的尺寸与上传一致", (dw, dh) == (w, h), (dw, dh))
        ok("带 alpha（四通道）", dch == 4, dch)
        alpha = dpx[3::4]
        ok("左侧是背景（alpha=0）", alpha[0] == 0 and alpha[dw // 2 - 1] == 0,
           alpha[:4])
        ok("右侧是主体（alpha=255）", alpha[-1] == 255, alpha[-4:])
        ok("中间有一条过渡带", any(0 < a < 255 for a in alpha), "no ramp")
        ok("info 里记下用的模型", info["model"] == "RMBG-2.0", info)

        # 模型名写错 → 退回第一个，不报错
        _blob2, info2 = AC.cutout(client, AC.rgba_png(w, h, bytes(rgba)),
                                  model="no-such-model")
        ok("模型名对不上时安静退回第一个",
           info2["model"] == "RMBG-2.0", info2["model"])

        # 蒙版形状：与插件里 alpha_to_mask 的用法一致
        mask = CM.alpha_to_mask(alpha)
        ratio, _lo, hi = CM.mask_stats(mask)
        ok("蒙版前景占比接近 40%（0.6 之后才是不透明）",
           0.35 < ratio < 0.65, ratio)
        ok("蒙版最大值 255", hi == 255, hi)
    finally:
        srv.stop()


def test_missing_node():
    section("8. 节点包缺失")
    client = _NoNodeClient()
    ok("查不到节点 → cutout_models 返回空表",
       AC.cutout_models(client) == [])
    ok("cutout_available 为 False", AC.cutout_available(client) is False)
    try:
        AC.cutout(client, b"x", model="RMBG-2.0")
        ok("没有节点时应该报错", False, "no exception")
    except AC.ComfyError as exc:
        msg = str(exc)
        ok("报错说清要装 ComfyUI-RMBG", "ComfyUI-RMBG" in msg, msg[:80])
        ok("报错给了仓库地址", "github.com/1038lab" in msg, msg[:120])
        ok("报错给了一条退路（本地版）", "本地" in msg or "local" in msg.lower(),
           msg[-80:])


# ---- 4. 源码静态约束 ---------------------------------------------------------

def test_sources():
    section("9. 插件源码约束")
    src = open(PLUG, encoding="utf-8").read()
    ok("两个过程都在", "PROC_LOCAL" in src and "PROC_AI" in src)
    ok("菜单挂在 SuperMrWang/Mask 下",
       src.count('add_menu_path("<Image>/SuperMrWang/Mask")') == 2,
       src.count('add_menu_path("<Image>/SuperMrWang/Mask")'))
    ok("先 set_menu_label 再 add_menu_path（顺序反了菜单会消失）",
       src.index("set_menu_label") < src.index("add_menu_path"))
    ok("背景层插在 pos + 1（插 pos 会盖住照片）", "pos + 1" in src)
    ok("本地版会反选背景选区", "'gimp-selection-invert'" in src)
    ok("AI 版用返回的 alpha 当蒙版", "alpha_to_mask" in src)
    ok("临时蒙版图层用完删掉", "image.remove_layer(tmp)" in src)
    ok("AI 前会先确保 ComfyUI 在跑", "ensure_running" in src)
    ok("上传前把长边压到 MAX_UPLOAD_EDGE 以内", "MAX_UPLOAD_EDGE" in src)
    ok("__main__ 里没有裸 sys.argv（模块只 import 了 sys as _sys，"
       "拼错名字只会在 GIMP 真启动时炸）",
       not re.search(r"(?<![_\w])sys\.argv", src),
       re.findall(r".{0,12}sys\.argv", src))
    ok("add_color_argument 带 has_alpha=False（少一个参数会在注册时 TypeError，"
       "菜单直接消失）", "False, Gegl.Color.new" in src)
    ok("不许写死 ComfyUI 地址",
       not re.search(r"127\.0\.0\.1:8188", src), "hard-coded server")
    ok("拒绝图层组（没有自己的像素）", "is_group()" in src)


def test_model_notes():
    section("8b. 模型可用性与报错翻译")
    names = ["INSPYRENET", "BEN", "RMBG-2.0"]
    ok("默认模型优先 RMBG-2.0（开箱即用那个）",
       AC.preferred_model(names) == "RMBG-2.0", AC.preferred_model(names))
    ok("用户选中的模型原样保留",
       AC.preferred_model(names, "BEN") == "BEN")
    ok("节点列表里没有 RMBG-2.0 时退而求其次选 BEN2",
       AC.preferred_model(["INSPYRENET", "BEN2"]) == "BEN2")
    ok("空列表不崩", AC.preferred_model([]) == "")

    # 权重表与节点里的模型名必须对得上：漏一个就说明新模型没有按 MLA
    for name in AC.CUTOUT_MODELS:
        ok("权重表收录 %s" % name, name in AC.CUTOUT_WEIGHT_MB)

    missing = AC.explain_cutout_error(
        "ComfyUI 执行出错：RMBG: Error in image processing: Error in "
        "Inspyrenet processing: Failed to initialize transparent_background: "
        "No module named 'transparent_background'", "INSPYRENET")
    ok("缺 transparent_background 时给 pip 命令",
       "pip install" in missing and "transparent-background" in missing,
       missing[:100])
    ok("提示里带 ComfyUI 的解释器路径",
       "py312" in missing or "python.exe" in missing)

    timeout = AC.explain_cutout_error(
        "等了 600 秒 ComfyUI 还没跑完（任务 abc）", "BEN")
    ok("超时且模型要下权重的，提示在下载而不是骂图太大",
       "下载" in timeout and "1080" in timeout, timeout[:120])
    ok("超时提示给了一条不用等的退路", "RMBG-2.0" in timeout)
    ok("不认识模型的超时也要劝换 RMBG-2.0",
       "RMBG-2.0" in AC.explain_cutout_error("timed out", ""))

    oom = AC.explain_cutout_error("CUDA out of memory", "RMBG-2.0")
    ok("认识的错误才加提示，认不出来原样返回", oom == "CUDA out of memory", oom)
    ok("空错误串不会炸", AC.explain_cutout_error("", "") == "")


def test_vram_tiers():
    section("8c. 显存档位（决定默认 working size、标出吃不下的模型）")

    class Stats:
        """只认 /system_stats 的假 client，vram_total 按 ComfyUI 的原样给字节。"""

        def __init__(self, devices):
            self.devices = devices

        def _request(self, path, timeout=None):
            if path == "/system_stats":
                return {"devices": self.devices}
            raise AssertionError("unexpected " + path)

    gpu12 = Stats([{"name": "cuda:0 RTX 4070", "type": "cuda",
                    "vram_total": 12804371200}])
    ok("字节换成 MiB（12.8e9 → 12211，不是 12211e3）",
       AC.vram_mb(gpu12) == 12804371200 // (1024 * 1024), AC.vram_mb(gpu12))
    ok("多卡取最大那块",
       AC.vram_mb(Stats([{"type": "cuda", "vram_total": 4294967296},
                         {"type": "cuda", "vram_total": 8589934592}])) == 8192)
    ok("跳过 CPU 设备（CPU 推理时 vram_total 是 0，别当成显卡）",
       AC.vram_mb(Stats([{"type": "cpu", "vram_total": 0},
                         {"type": "cuda", "vram_total": 2147483648}])) == 2048)
    ok("没有 devices 字段不崩", AC.vram_mb(Stats([])) == 0)

    class Dead:
        def _request(self, path, timeout=None):
            raise AC.ComfyError("连不上")

    ok("服务连不上时返回 0 而不是抛", AC.vram_mb(Dead()) == 0)
    ok("返回的不是 dict 也不崩",
       AC.vram_mb(type("X", (), {"_request": lambda s, p, timeout=None: []})()) == 0)

    ok("读不到显存就不动默认值（猜错比不猜烦人）",
       AC.resolution_for_vram(0) == 1024, AC.resolution_for_vram(0))
    ok("4 GB 卡降到 768", AC.resolution_for_vram(4000) == 768)
    ok("8 GB 卡保持原生 1024", AC.resolution_for_vram(8000) == 1024)
    ok("12 GB 卡抬到 1536（2048 实测无额外收益，不设默认）",
       AC.resolution_for_vram(12211) == 1536, AC.resolution_for_vram(12211))
    ok("24 GB 卡也停在 1536，不擅自拉满", AC.resolution_for_vram(24576) == 1536)
    ok("超小显存被 low 兜住", AC.resolution_for_vram(1000, low=768) == 768)
    ok("原生值超过 high 时被截断",
       AC.resolution_for_vram(8000, native=4096, high=2048) == 2048,
       AC.resolution_for_vram(8000, native=4096, high=2048))

    ok("RMBG-2.0 估算 3 GB", AC.model_vram_gb("RMBG-2.0") == 3,
       AC.model_vram_gb("RMBG-2.0"))
    ok("RMBG-3.0 估算 12 GB", AC.model_vram_gb("RMBG-3.0") == 12)
    ok("不认识的模型不提示", AC.model_vram_gb("SOMETHING") == 0)

    ok("6 GB 卡跑 RMBG-2.0 够", AC.vram_fits("RMBG-2.0", 6144))
    ok("4 GB 卡跑 RMBG-3.0 不够", not AC.vram_fits("RMBG-3.0", 4096))
    ok("读不到显存时一律算够（别乱报警）", AC.vram_fits("RMBG-3.0", 0))
    ok("不认识的模型一律算够", AC.vram_fits("SOMETHING", 1024))

    # 源码约束：两个插件都得真去读显存，且不许把模型 disabled
    for path, tag in ((PLUG, "cutout"), (PLUG_SUBJECT, "select-subject")):
        src = open(path, encoding="utf-8").read()
        ok("%s 注册时读显存" % tag, "vram_mb(" in src)
        ok("%s 用档位决定默认 working size" % tag,
           "resolution_for_vram(" in src)
        ok("%s 显存不够只标注、不禁用" % tag,
           "vram_fits(" in src and "set_sensitive" not in src,
           "disabled?")


def main():
    test_seeds()
    test_offset()
    test_alpha_mask()
    test_coverage()
    test_background()
    test_workflow()
    test_birefnet()
    test_mock_roundtrip()
    test_missing_node()
    test_model_notes()
    test_vram_tiers()
    test_sources()
    print("\n" + ("全部通过：%d 条断言" % PASS if not FAIL
                  else "失败 %d / %d：\n  " % (len(FAIL), len(FAIL) + PASS)
                  + "\n  ".join(FAIL)))
    return 0 if not FAIL else 1


if __name__ == "__main__":
    sys.exit(main())
