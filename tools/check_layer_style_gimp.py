# -*- coding: utf-8 -*-
"""图层样式回归（单活滤镜架构）。

    "D:/fastsoftware/GIMP 3/bin/gimp-console-3.2.exe" -i -d -f \
        --batch-interpreter=python-fu-eval \
        -b "exec(open(r'<repo>/tools/check_layer_style_gimp.py').read())" --quit

验的是「接线」：UI 只对应 gegl:lb-layer-style 这一个算子，应用 = 在图层上
挂一条活滤镜（非破坏、可重编辑），重开读回同一条滤镜的属性。像素数学由
check_layer_style.py / check_layer_style_gegl.py 负责。
"""
import importlib.util
import os
import sys
import time

import gi
gi.require_version('Gimp', '3.0')
gi.require_version('Gegl', '0.4')
from gi.repository import Gimp, Gegl, GLib

# __file__ 在 python-fu-eval 的 exec 里不是本文件，改用已知路径探测
for _cand in (r"C:\Users\Administrator\WorkBuddy\2026-11-10-21-12-59\SuperMrWang",
              os.getcwd()):
    if os.path.isdir(os.path.join(_cand, "plugin", "layer-style")):
        ROOT = _cand
        break
else:
    ROOT = os.getcwd()
REPO, HERE = ROOT, os.path.join(ROOT, "tools")
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(REPO, "plugin", "_shared"))

import numpy as np                                    # noqa: E402
import layer_style as LS                              # noqa: E402
import style_gegl_map as GMAP                         # noqa: E402

PASS = 0
FAIL = []
SECTION = ""


def section(name):
    global SECTION
    SECTION = name
    print("\n" + name)


def check(label, cond, detail=""):
    global PASS
    if cond:
        PASS += 1
        print("  %-54s %s" % (label, detail))
    else:
        FAIL.append("%s / %s（%s）" % (SECTION, label, detail))
        print("  FAIL %-49s %s" % (label, detail))


def load_plugin():
    spec = importlib.util.spec_from_file_location(
        "layer_style_plugin", os.path.join(REPO, "plugin", "layer-style",
                                           "layer-style.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def make_image(w=240, h=180, box=(60, 50, 180, 140), fg=(70, 120, 210),
               alpha=False, offset=(0, 0)):
    img = Gimp.Image.new(w, h, Gimp.ImageBaseType.RGB)
    itype = Gimp.ImageType.RGBA_IMAGE if alpha else Gimp.ImageType.RGB_IMAGE
    layer = Gimp.Layer.new(img, "photo", w, h, itype, 100.0,
                           Gimp.LayerMode.NORMAL)
    img.insert_layer(layer, None, 0)
    x0, y0, x1, y1 = box
    arr = np.zeros((h, w, 4), np.uint8)
    arr[y0:y1, x0:x1, 0] = fg[0]
    arr[y0:y1, x0:x1, 1] = fg[1]
    arr[y0:y1, x0:x1, 2] = fg[2]
    arr[y0:y1, x0:x1, 3] = 255
    if alpha:
        layer.get_buffer().set(Gegl.Rectangle.new(0, 0, w, h),
                               "R'G'B'A u8", arr.tobytes())
        layer.get_buffer().flush()
    if offset != (0, 0):
        layer.set_offsets(offset[0], offset[1])
    return img, layer


def pixels(layer):
    w, h = layer.get_width(), layer.get_height()
    raw = layer.get_buffer().get(Gegl.Rectangle.new(0, 0, w, h), 1.0,
                                 "R'G'B'A u8", Gegl.AbyssPolicy.NONE)
    return w, h, bytes(bytearray(raw))


def px(rgba, w, x, y):
    o = (y * w + x) * 4
    return tuple(rgba[o:o + 4])


def flattened_pixels(img):
    """把滤镜栈烤进像素后读回（验证效果真的被 C 算子算了）。"""
    dup = img.duplicate()
    merged = dup.merge_visible_layers(Gimp.MergeType.CLIP_TO_BOTTOM_LAYER)
    out = pixels(merged)
    dup.delete()
    return out


class FakeConfig(object):
    def __init__(self, **vals):
        self.vals = {"style": ""}
        self.vals.update(vals)

    def get_property(self, key):
        return self.vals.get(key, "")

    def set_property(self, key, value):
        self.vals[key] = value


def only(style, *names):
    for key in style["effects"]:
        style["effects"][key]["enabled"] = key in names
    return style


def main():
    mod = load_plugin()
    images = []

    section("投影：一条活滤镜、像素不动、效果真的算出来")
    img, layer = make_image(alpha=True)
    images.append(img)
    st = only(LS.default_style(), "drop-shadow")
    st["effects"]["drop-shadow"]["distance"] = 8.0
    st["effects"]["drop-shadow"]["mode"] = "multiply"
    before = pixels(layer)[2]
    info = mod.apply_style(img, layer, st)
    check("返回算子名是 lb:layer-style", info["op"] == mod.OP, info["op"])
    check("属性字典非空", info["props"] > 0, info["props"])
    fs = list(layer.get_filters())
    check("图层上正好 1 条滤镜", len(fs) == 1, len(fs))
    check("算子名正确",
          fs[0].get_operation_name() == "lb:layer-style" if fs else False,
          fs[0].get_operation_name() if fs else None)
    check("没有生成图层组（parent 还是 image）",
          layer.get_parent() is None, layer.get_parent())
    check("原图层像素完全没变（非破坏）", pixels(layer)[2] == before)
    cfg = fs[0].get_config()
    check("距离写进滤镜",
          abs(cfg.get_property("shadow-distance") - 8.0) < 1e-6,
          cfg.get_property("shadow-distance"))
    check("混合模式写进滤镜", cfg.get_property("shadow-mode") == "multiply",
          cfg.get_property("shadow-mode"))
    w, h, fb = flattened_pixels(img)
    # 形状是 box=(60,50,180,140)，投影向右下偏移 8px。取右缘外一条带，
    # 逐点找与原图不同的像素（避开形状内部——那里本来就不该变）。
    changed = 0
    for yy in range(135, 155):
        for xx in range(175, 195):
            if 0 <= xx < w and 0 <= yy < h and \
                    px(fb, w, xx, yy) != px(before, w, xx, yy):
                changed += 1
    check("投影落到右下（形状外有像素被改写）", changed > 0, changed)

    section("重跑：复用同一条滤镜，不叠加")
    st2 = only(LS.default_style(), "drop-shadow", "outer-glow")
    info2 = mod.apply_style(img, layer, st2)
    fs2 = list(layer.get_filters())
    check("滤镜仍是 1 条（不是 2）", len(fs2) == 1, len(fs2))
    cfg2 = fs2[0].get_config()
    check("外发光已打开", bool(cfg2.get_property("glow-on")) is True)
    check("投影仍在", bool(cfg2.get_property("shadow-on")) is True)

    section("内部效果与描边：一个算子全覆盖")
    img3, layer3 = make_image(alpha=True, fg=(200, 200, 200))
    images.append(img3)
    st3 = only(LS.default_style(), "inner-shadow", "color-overlay", "stroke")
    st3["effects"]["stroke"].update({"size": 6.0, "color": [1, 0, 0]})
    st3["effects"]["color-overlay"].update({"color": [0, 0, 1]})
    b3 = pixels(layer3)[2]
    mod.apply_style(img3, layer3, st3)
    check("三种内部效果仍只挂 1 条滤镜",
          len(list(layer3.get_filters())) == 1)
    check("原像素仍未变", pixels(layer3)[2] == b3)
    cfg3 = layer3.get_filters()[0].get_config()
    check("内阴影/颜色叠加/描边开关都在属性里",
          all(bool(cfg3.get_property(k)) for k in
              ("ishadow-on", "color-on", "stroke-on")))

    # 颜色必须真落进滤镜。style_to_props 给的是 '#RRGGBB'，而 config 的
    # set_property 收不了字符串——早先静默失败、保持算子默认色，回调里看到
    # 的颜色和应用到图层上的不一致。端点色（纯红/纯蓝）转线性后仍是自己，
    # 比较最稳。
    def _rgb(cfx, key):
        return tuple(cfx.get_property(key).get_rgba()[:3])
    sr = _rgb(cfg3, "stroke-color")
    check("描边颜色真写进滤镜（纯红）",
          sr[0] > 0.9 and sr[1] < 0.1 and sr[2] < 0.1, sr)
    co = _rgb(cfg3, "color-color")
    check("颜色叠加真写进滤镜（纯蓝）",
          co[2] > 0.9 and co[0] < 0.1 and co[1] < 0.1, co)

    section("对话框预览（不 run，直接驱动）")
    img7, layer7 = make_image(alpha=True)
    images.append(img7)
    cfg = FakeConfig()
    dlg, ctx = mod.build_dialog(cfg, img7, layer7, 240, 180)
    check("建出对话框", dlg is not None)
    check("预览尺寸 = 240×180",
          (ctx["preview_w"], ctx["preview_h"]) == (240, 180),
          (ctx["preview_w"], ctx["preview_h"]))
    check("首帧算出 pixbuf", ctx["pixbuf"] is not None)
    first = bytes(ctx["pixbuf"].get_pixels()) if ctx["pixbuf"] else b""
    ctx["style"]["effects"]["drop-shadow"]["distance"] = 40
    ctx["render"]()
    second = bytes(ctx["pixbuf"].get_pixels()) if ctx["pixbuf"] else b""
    check("改距离之后预览真的变了", first and first != second,
          "%d vs %d" % (len(first), len(second)))
    check("预览不再有后台 worker / 分级字段",
          "worker" not in ctx and "drag_w" not in ctx and "gen" not in ctx)
    ctx["style"]["effects"]["bevel"]["enabled"] = True
    ctx["render"]()
    check("开斜面之后也没炸", ctx["pixbuf"] is not None)
    ctx["set_page"]("bevel")
    check("切到斜面页", ctx["page"] == "bevel", ctx["page"])
    check("每个效果页都建了控件",
          set(LS.PANEL_ORDER) <= set(ctx["controls"].keys()),
          len(ctx["controls"]))

    import style_presets as SPS
    check("预设栏与下拉建出来了",
          "apply_preset" in ctx and "cb_preset" in ctx and "cb_user" in ctx)
    check("内置预设下拉有分组标题",
          len(list(ctx["cb_preset"].get_model())) > len(SPS.PRESETS))
    n = ctx["apply_preset"](key="glass")
    check("套用 glass 预设开了效果", n >= 2, n)
    check("glass 打开斜面 + 光泽 + 渐变",
          all(ctx["style"]["effects"][k]["enabled"]
              for k in ("bevel", "satin", "gradient-overlay")))
    ctx["set_page"]("bevel")
    check("预设套用后控件值同步（texture_kind）",
          ctx["controls"]["bevel"].get("texture_kind") is not None)
    ctx["render"]()
    check("套用预设后预览没炸", ctx["pixbuf"] is not None)
    ctx["apply_preset"](key="long-shadow")
    check("换预设不会残留旧效果",
          LS.enabled_effects(ctx["style"]) == ["drop-shadow", "stroke"],
          LS.enabled_effects(ctx["style"]))
    ctx["render"]()
    check("换预设后预览仍在", ctx["pixbuf"] is not None)
    ctx["style"]["effects"]["bevel"]["texture_kind"] = "noise"
    ctx["style"]["effects"]["bevel"]["texture_depth"] = 60
    ctx["style"]["effects"]["bevel"]["enabled"] = True
    ctx["render"]()
    check("开纹理后预览没炸", ctx["pixbuf"] is not None)
    if ctx["id"]:
        GLib.source_remove(ctx["id"])

    section("预览渲染契约（大图同步一帧）")
    imgB, layerB = make_image(800, 600, box=(200, 150, 600, 450), alpha=True)
    images.append(imgB)
    dlgB, ctxB = mod.build_dialog(FakeConfig(), imgB, layerB, 800, 600)
    ctxB["render_sync"]()
    check("同步渲染仍可用", ctxB["pixbuf"] is not None,
          None if ctxB["pixbuf"] is None else ctxB["pixbuf"].get_width())
    # 预览边长按屏幕可用区放大、封顶在 PREVIEW_EDGE（大屏可到 800）：断言改成
    # 与插件常量比，不再写死 < 800（4K/大工作区下本来就是 800）。
    check("预览按长边缩放（≤ min(800, PREVIEW_EDGE)）",
          ctxB["preview_w"] <= min(800, int(mod.PREVIEW_EDGE)),
          ctxB["preview_w"])
    if ctxB["id"]:
        GLib.source_remove(ctxB["id"])
    dlgB.destroy()
    dlg.destroy()

    section("色板 / 图案取用不炸")
    stops = mod.gradient_stops()
    check("渐变能取到色标或安全返回 None",
          stops is None or len(stops) >= 2, len(stops or []))
    unit = mod.pattern_unit(img7)
    check("图案能取到单元或安全返回 None",
          unit is None or (unit.ndim == 3 and unit.shape[2] == 4),
          None if unit is None else unit.shape)
    assets = mod.collect_assets(img7, True, True)
    check("资产字典可用", isinstance(assets, dict), list(assets.keys()))

    section("复制样式：滤镜属性映射 + 寄生数据")
    img8, layer8 = make_image(120, 90, box=(20, 20, 100, 70), alpha=True,
                              offset=(40, 30))
    images.append(img8)
    st8 = only(LS.default_style(), "drop-shadow", "inner-shadow", "stroke")
    st8["effects"]["drop-shadow"]["distance"] = 11
    st8["effects"]["stroke"]["position"] = "inside"
    mod.apply_style(img8, layer8, st8)
    props = GMAP.style_to_props(st8, mod.collect_assets(img8))
    back = GMAP.props_to_style(props, st8)
    check("从滤镜属性映射能还原开关",
          all(back["effects"][e]["enabled"] == st8["effects"][e]["enabled"]
              for e in ("drop-shadow", "inner-shadow", "stroke")))
    check("距离读回一致",
          abs(back["effects"]["drop-shadow"]["distance"] - 11) < 0.01)
    check("图层上挂着 style code（跨图层复制用）",
          mod._read_style_code(layer8) is not None)
    img_bare, layer_bare = make_image(40, 40)
    images.append(img_bare)
    check("没挂过的图层读回来是 None",
          mod.recover_style(layer_bare) is None)

    img9, layer9 = make_image(120, 90, box=(25, 25, 105, 75), alpha=True)
    images.append(img9)
    code8 = LS.format_style(mod.recover_style(layer8))
    st_copy, _ = LS.read_style_code(code8)
    mod.apply_style(img9, layer9, st_copy)
    check("粘到另一个图层也只挂 1 条滤镜",
          len(list(layer9.get_filters())) == 1)
    check("新图层也记住了样式",
          LS.format_style(mod.recover_style(layer9)) == code8)

    section("对话框里的代码框（复制 / 粘贴自己来）")
    img10, layer10 = make_image(240, 180, box=(60, 50, 180, 120), alpha=True)
    images.append(img10)
    cfg10 = FakeConfig()
    dlg10, ctx10 = mod.build_dialog(cfg10, img10, layer10, 240, 180)
    code10 = ctx10["style_code"]()
    check("代码框里是一份能读回来的代码",
          LS.format_style(LS.read_style_code(code10)[0])
          == LS.format_style(ctx10["style"]))
    check("框里的文本就是那份代码",
          ctx10["box_text"]().strip() == code10.strip(),
          "%d 字符" % len(code10))
    check("代码面板默认收起", ctx10["code_panel"].get_visible() is False)
    ctx10["changed"]()
    ctx10["style"]["effects"]["drop-shadow"]["distance"] = 33
    ctx10["changed"]()
    check("参数一改，代码串跟着变", '"distance": 33' in ctx10["box_text"]())

    before10 = bytes(ctx10["pixbuf"].get_pixels()) if ctx10["pixbuf"] else b""
    st_new = only(LS.default_style(), "outer-glow", "bevel")
    st_new["effects"]["bevel"].update({"size": 17.0, "style": "pillow"})
    st_new["effects"]["outer-glow"]["size"] = 12.0
    loaded = ctx10["load_code"](LS.pretty_style(st_new))
    check("粘贴另一份代码 → 载入成功", loaded is True)
    check("载入后样式等于粘进来的那份",
          LS.format_style(ctx10["style"]) == LS.format_style(st_new))
    check("载入后滑杆跟着变（斜面大小 17）",
          abs(ctx10["controls"]["bevel"]["size"].get_value() - 17.0) < 0.01)
    check("载入后下拉跟着变（枕状浮雕）",
          ctx10["controls"]["bevel"]["style"].get_active_id() == "pillow")
    check("载入后勾选框跟着变",
          ctx10["rowmap"]["bevel"].get_child().get_active()
          and not ctx10["rowmap"]["drop-shadow"].get_child().get_active())
    ctx10["render"]()
    after10 = bytes(ctx10["pixbuf"].get_pixels()) if ctx10["pixbuf"] else b""
    check("载入后预览真的重画了", before10 and before10 != after10,
          "%d vs %d" % (len(before10), len(after10)))

    before_style = LS.format_style(ctx10["style"])
    check("乱粘一坨 → 返回 False", ctx10["load_code"]("hello world") is False)
    check("乱粘之后样式没被改坏",
          LS.format_style(ctx10["style"]) == before_style)
    copied = ctx10["copy_code"]()
    check("复制出来的就是当前这份",
          LS.format_style(LS.read_style_code(copied)[0]) == before_style)
    check("复制的内容还能再粘回去", ctx10["load_code"](copied) is True)
    if ctx10["id"]:
        GLib.source_remove(ctx10["id"])
    dlg10.destroy()

    section("大图性能")
    img11, layer11 = make_image(768, 1024, box=(150, 200, 620, 820), alpha=True)
    images.append(img11)
    st11 = only(LS.default_style(), "drop-shadow", "outer-glow",
                "inner-shadow", "bevel", "gradient-overlay", "stroke")
    t0 = time.time()
    mod.apply_style(img11, layer11, st11)
    dt = time.time() - t0
    check("768×1024 六效果 < 12 s（%.2f s）" % dt, dt < 12.0, dt)
    check("六效果仍只 1 条滤镜", len(list(layer11.get_filters())) == 1)

    for im in images:
        try:
            im.delete()
        except Exception:
            pass


main()

print("\n" + "=" * 62)
if FAIL:
    print("失败 %d 项 / 通过 %d 项" % (len(FAIL), PASS))
    for f in FAIL:
        print("  - %s" % f)
else:
    print("全部通过：%d 项检查" % PASS)
