# -*- coding: utf-8 -*-
"""在真 GIMP 里跑「背景橡皮擦」的回归（--batch 加载本文件）。

    gimp-console-3.2 -i -c -d -f --batch-interpreter=python-fu-eval \
        -b "exec(open(r'<repo>/tools/check_bg_eraser_gimp.py').read())" --quit

纯 Python 那套（check_bg_eraser.py）验的是数学；这里验的是**接线**：
alpha 真的落到像素上了没有、蒙版和选区落点对不对、图层有偏移时会不会错位、
对话框能不能建出来并画出预览。这些写错了 GIMP 一声不响，只会给你一张没擦
干净的图。
"""

import os
import sys

import gi
gi.require_version('Gimp', '3.0')
gi.require_version('Gegl', '0.4')
from gi.repository import Gimp, Gegl

ROOT = "C:/Users/Administrator/WorkBuddy/2026-11-10-21-12-59/SuperMrWang"
for cand in (ROOT, os.path.dirname(ROOT), os.path.dirname(os.path.dirname(ROOT))):
    if os.path.exists(os.path.join(cand, "plugin", "bg-eraser", "bg-eraser.py")):
        ROOT = cand
        break
REPO, HERE = ROOT, os.path.join(ROOT, "tools")

sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(REPO, "plugin", "_shared"))

import importlib.util                                  # noqa: E402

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
        print("  %-52s %s" % (label, detail))
    else:
        FAIL.append("%s / %s（%s）" % (SECTION, label, detail))
        print("  FAIL %-47s %s" % (label, detail))


def load_plugin():
    spec = importlib.util.spec_from_file_location(
        "bg_eraser_plugin", os.path.join(REPO, "plugin", "bg-eraser",
                                         "bg-eraser.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def make_image(w=160, h=110, bg=(245, 245, 245), disc=(80, 55, 30, (200, 40, 40)),
               hole=(80, 55, 8)):
    """白底 + 红圆 + 圆内一个背景色小洞（模拟「白衬衫上的白扣子」）。"""
    img = Gimp.Image.new(w, h, Gimp.ImageBaseType.RGB)
    layer = Gimp.Layer.new(img, "photo", w, h, Gimp.ImageType.RGBA_IMAGE,
                           100.0, Gimp.LayerMode.NORMAL)
    img.insert_layer(layer, None, 0)
    data = bytearray(w * h * 4)
    for y in range(h):
        for x in range(w):
            i = (y * w + x) * 4
            col = bg
            if disc:
                cx, cy, r, dcol = disc
                if (x - cx) ** 2 + (y - cy) ** 2 < r * r:
                    col = dcol
            if hole:
                cx, cy, r = hole
                if (x - cx) ** 2 + (y - cy) ** 2 < r * r:
                    col = bg
            data[i:i + 4] = bytes((col[0], col[1], col[2], 255))
    layer.get_buffer().set(Gegl.Rectangle.new(0, 0, w, h), "R'G'B'A u8",
                           bytes(data))
    layer.get_buffer().flush()
    img.set_selected_layers([layer])
    return img, layer


def alpha_at(layer, x, y):
    raw = layer.get_buffer().get(Gegl.Rectangle.new(x, y, 1, 1), 1.0,
                                 "A u8", Gegl.AbyssPolicy.NONE)
    return bytes(bytearray(raw))[0]


def gray_at(mask, x, y):
    raw = mask.get_buffer().get(Gegl.Rectangle.new(x, y, 1, 1), 1.0,
                                "Y u8", Gegl.AbyssPolicy.NONE)
    return bytes(bytearray(raw))[0]


def gray_at(mask, x, y):
    raw = mask.get_buffer().get(Gegl.Rectangle.new(x, y, 1, 1), 1.0,
                                "Y u8", Gegl.AbyssPolicy.NONE)
    return bytes(bytearray(raw))[0]


def sel_at(img, x, y):
    return int(round(img.get_selection().value(img, x, y)))


def main():
    mod = load_plugin()
    images = []

    # ---- 1. 擦像素 ---------------------------------------------------------
    section("1. 输出 = 擦掉像素")
    img, layer = make_image()
    images.append(img)
    info = mod.erase_background(img, layer, tolerance=22, softness=8,
                                contiguous=True, output=mod.OUT_PIXELS)
    check("角落被擦成透明", alpha_at(layer, 2, 2) == 0, alpha_at(layer, 2, 2))
    check("主体保留", alpha_at(layer, 105, 55) == 255, alpha_at(layer, 105, 55))
    check("主体内部同色小洞没被擦穿", alpha_at(layer, 80, 55) == 255,
          alpha_at(layer, 80, 55))
    check("擦完把选区清掉了", not mod.MI.has_selection(img))
    check("擦除比例合理（%.0f%%）" % (100 * info["erased_ratio"]),
          0.4 < info["erased_ratio"] < 0.9, info["erased_ratio"])
    check("报告了估到的背景色", info["background"] == (245, 245, 245),
          info["background"])

    # 不限制连通：小洞也被擦掉
    img2, layer2 = make_image()
    images.append(img2)
    mod.erase_background(img2, layer2, tolerance=22, softness=8,
                         contiguous=False, output=mod.OUT_PIXELS)
    check("不限制连通时小洞也被擦掉", alpha_at(layer2, 80, 55) == 0,
          alpha_at(layer2, 80, 55))
    check("不限制连通时主体仍在", alpha_at(layer2, 105, 55) == 255)

    # 没有 alpha 通道的图层：clear 会填成背景色而不是透明，必须先 add_alpha
    img_rgb, layer_rgb = make_image()
    images.append(img_rgb)
    flat = Gimp.Layer.new(img_rgb, "flat", 160, 110, Gimp.ImageType.RGB_IMAGE,
                          100.0, Gimp.LayerMode.NORMAL)
    img_rgb.insert_layer(flat, None, 0)
    img_rgb.remove_layer(layer_rgb)
    d = bytearray(160 * 110 * 3)
    for y in range(110):
        for x in range(160):
            i = (y * 160 + x) * 3
            col = (245, 245, 245) if (x - 80) ** 2 + (y - 55) ** 2 > 30 * 30 \
                else (200, 40, 40)
            d[i:i + 3] = bytes(col)
    flat.get_buffer().set(Gegl.Rectangle.new(0, 0, 160, 110), "R'G'B' u8",
                          bytes(d))
    flat.get_buffer().flush()
    img_rgb.set_selected_layers([flat])
    check("RGB 图层一开始没有 alpha", not flat.has_alpha())
    mod.erase_background(img_rgb, flat, tolerance=22, softness=8,
                         output=mod.OUT_PIXELS)
    check("擦完补上了 alpha 通道", flat.has_alpha())
    check("没有 alpha 的图层擦完是真透明（不是填成背景色）",
          alpha_at(flat, 2, 2) == 0, alpha_at(flat, 2, 2))
    check("没有 alpha 的图层主体仍在", alpha_at(flat, 105, 55) == 255,
          alpha_at(flat, 105, 55))

    # 软边：主体边缘出现半透明过渡（用混色边造一个真渐变）
    section("2. 软边是「按颜色差」的渐变，不是羽化")
    img3, layer3 = make_image(disc=None, hole=None)
    images.append(img3)
    data = bytearray(160 * 110 * 4)
    for y in range(110):
        for x in range(160):
            i = (y * 160 + x) * 4
            # x<40 背景；40..80 线性混到红；之后全红
            t = 0.0 if x < 40 else min(1.0, (x - 40) / 40.0)
            r = int(245 * (1 - t) + 200 * t)
            g = int(245 * (1 - t) + 40 * t)
            b = int(245 * (1 - t) + 40 * t)
            data[i:i + 4] = bytes((r, g, b, 255))
    layer3.get_buffer().set(Gegl.Rectangle.new(0, 0, 160, 110), "R'G'B'A u8",
                            bytes(data))
    layer3.get_buffer().flush()
    Gimp.context_push()
    try:
        Gimp.context_set_foreground(Gegl.Color.new("#F5F5F5"))
        mod.erase_background(img3, layer3, tolerance=20, softness=30,
                             sample=mod.SAMPLE_FG, contiguous=False,
                             output=mod.OUT_PIXELS)
    finally:
        Gimp.context_pop()
    ramp = [alpha_at(layer3, x, 55) for x in range(38, 86)]
    mids = [v for v in ramp if 10 < v < 245]
    check("渐变带里出现了半透明过渡（%d 个像素）" % len(mids), len(mids) >= 3,
          mids)
    check("渐变是单调的", ramp == sorted(ramp), ramp)
    check("左边纯背景被擦干净", ramp[0] == 0, ramp[0])
    check("右边纯主体全保留", ramp[-1] == 255, ramp[-1])

    # ---- 3. 蒙版 / 选区 ---------------------------------------------------
    section("3. 输出 = 蒙版 / 选区")
    img4, layer4 = make_image()
    images.append(img4)
    mod.erase_background(img4, layer4, tolerance=22, softness=8,
                         output=mod.OUT_MASK)
    m = layer4.get_mask()
    check("图层拿到了蒙版", m is not None)
    check("蒙版在背景处是黑的", gray_at(m, 2, 2) < 12, gray_at(m, 2, 2))
    check("蒙版在主体处是白的", gray_at(m, 105, 55) > 240,
          gray_at(m, 105, 55))
    check("蒙版模式下像素没被动过", alpha_at(layer4, 2, 2) == 255,
          alpha_at(layer4, 2, 2))
    check("加完蒙版把选区清掉了", not mod.MI.has_selection(img4))

    # 已有蒙版：先烘进 alpha 再加新的
    img4b, layer4b = make_image()
    images.append(img4b)
    old = layer4b.create_mask(Gimp.AddMaskType.WHITE)
    layer4b.add_mask(old)
    info4b = mod.erase_background(img4b, layer4b, tolerance=22, softness=8,
                                  output=mod.OUT_MASK)
    check("旧蒙版被烘进 alpha 后换新蒙版",
          info4b["baked_existing_mask"] is True and
          layer4b.get_mask() is not None)

    img5, layer5 = make_image()
    images.append(img5)
    mod.erase_background(img5, layer5, tolerance=22, softness=8,
                         output=mod.OUT_SELECTION)
    check("选区留下来了", mod.MI.has_selection(img5))
    check("选区在背景处是 0", sel_at(img5, 2, 2) == 0, sel_at(img5, 2, 2))
    check("选区在主体处是 255", sel_at(img5, 105, 55) == 255,
          sel_at(img5, 105, 55))
    check("选区模式没动像素", alpha_at(layer5, 2, 2) == 255)

    # ---- 4. 图层比画布小 / 有偏移 -----------------------------------------
    section("4. 图层有偏移时不错位")
    big = Gimp.Image.new(240, 200, Gimp.ImageBaseType.RGB)
    images.append(big)
    small = Gimp.Layer.new(big, "patch", 100, 80, Gimp.ImageType.RGBA_IMAGE,
                           100.0, Gimp.LayerMode.NORMAL)
    big.insert_layer(small, None, 0)
    d = bytearray(100 * 80 * 4)
    for y in range(80):
        for x in range(100):
            i = (y * 100 + x) * 4
            col = (245, 245, 245)
            if (x - 50) ** 2 + (y - 40) ** 2 < 22 * 22:
                col = (30, 60, 200)
            d[i:i + 4] = bytes((col[0], col[1], col[2], 255))
    small.get_buffer().set(Gegl.Rectangle.new(0, 0, 100, 80), "R'G'B'A u8",
                           bytes(d))
    small.get_buffer().flush()
    small.set_offsets(70, 60)
    big.set_selected_layers([small])
    mod.erase_background(big, small, tolerance=22, softness=8,
                         output=mod.OUT_SELECTION)
    check("偏移图层：主体处选区是 255", sel_at(big, 120, 100) == 255,
          sel_at(big, 120, 100))
    check("偏移图层：图层角落被擦（选区 0）", sel_at(big, 72, 62) == 0,
          sel_at(big, 72, 62))
    check("偏移图层：画布左上角不在图层范围内", sel_at(big, 2, 2) == 0)

    # ---- 5. 参数边界 -------------------------------------------------------
    section("5. 参数边界")
    img6, layer6 = make_image(bg=(245, 245, 245), disc=(80, 55, 30, (245, 245, 245)),
                              hole=None)
    images.append(img6)
    try:
        mod.erase_background(img6, layer6, tolerance=0, softness=0,
                             contiguous=True, output=mod.OUT_PIXELS)
        check("整张同色时容差 0 也能擦（不该抛错）", True)
    except Exception as exc:                            # noqa: BLE001
        check("整张同色时容差 0 也能擦（不该抛错）", False, str(exc)[:60])

    # 取样=前景色、而前景色在图上根本不存在 → 必须报错，不能静默「什么都没做」
    img7, layer7 = make_image(bg=(245, 245, 245), disc=(80, 55, 30, (20, 90, 200)),
                              hole=None)
    images.append(img7)
    Gimp.context_push()
    try:
        Gimp.context_set_foreground(Gegl.Color.new("#FF00FF"))
        mod.erase_background(img7, layer7, tolerance=3, softness=0,
                             sample=mod.SAMPLE_FG, output=mod.OUT_PIXELS)
        check("擦不到东西时报错而不是静默成功", False, "没抛错")
    except RuntimeError as exc:
        check("擦不到东西时报错而不是静默成功", "Nothing matched" in str(exc),
              str(exc)[:60])
    finally:
        Gimp.context_pop()

    # 取样 = 前景色
    img8, layer8 = make_image(bg=(245, 245, 245), disc=(80, 55, 30, (20, 90, 200)),
                              hole=None)
    images.append(img8)
    Gimp.context_push()
    try:
        # 注意：颜色要用 '#RRGGBB'（sRGB）构造。'rgb(245,245,245)' 里的
        # 245 会被当成 245.0 的原始分量，读回来是 2647，完全不是想要的颜色。
        Gimp.context_set_foreground(Gegl.Color.new("#F5F5F5"))
        mod.erase_background(img8, layer8, tolerance=22, softness=8,
                             sample=mod.SAMPLE_FG, output=mod.OUT_PIXELS)
        check("取样=前景色时按前景色擦", alpha_at(layer8, 2, 2) == 0,
              alpha_at(layer8, 2, 2))
        check("取样=前景色时主体保留", alpha_at(layer8, 80, 55) == 255)

        # 保护前景色：前景色设成主体的蓝，容差拉大也不该把主体擦掉
        img9, layer9 = make_image(bg=(245, 245, 245),
                                  disc=(80, 55, 30, (20, 90, 200)), hole=None)
        images.append(img9)
        Gimp.context_set_foreground(Gegl.Color.new("#145AC8"))
        mod.erase_background(img9, layer9, tolerance=70, softness=0,
                             contiguous=False, protect=40,
                             output=mod.OUT_PIXELS)
        check("保护前景色：大容差下主体还在", alpha_at(layer9, 80, 55) == 255,
              alpha_at(layer9, 80, 55))
        check("保护前景色：背景照样擦掉", alpha_at(layer9, 2, 2) == 0)
    finally:
        Gimp.context_pop()

    # ---- 6. 对话框 ---------------------------------------------------------
    section("6. 对话框（真控件）")
    img10, layer10 = make_image()
    images.append(img10)

    class Cfg(object):
        def get_property(self, name):
            return {'tolerance': 22.0, 'softness': 8.0, 'protect': 0.0,
                    'contiguous': True, 'sample': 'auto',
                    'output': 'pixels'}.get(name)

        def set_property(self, _n, _v):
            pass

    try:
        dlg, ctx = mod.build_dialog(Cfg(), img10, layer10)
        dlg.show_all()
        ctx["render"]()
        check("对话框能建出来", True)
        note = ctx["note"].get_text()
        check("状态行报的是预览而不是错误",
              "Preview" in note or "预览" in note, note[:60])
        check("预览真的画了像素",
              ctx["preview"].get_pixbuf() is not None and
              ctx["preview"].get_pixbuf().get_width() > 10)
        first = ctx["preview"].get_pixbuf().get_pixels()

        ctx["scales"][0].set_value(100.0)
        ctx["scales"][1].set_value(100.0)
        ctx["render"]()
        check("改容差后预览重算了",
              ctx["preview"].get_pixbuf().get_pixels() != first)
        check("重算没有报错",
              "failed" not in ctx["note"].get_text().lower(),
              ctx["note"].get_text()[:60])

        ctx["contiguous"].set_active(False)
        ctx["render"]()
        check("取消「只擦连通」也能渲染",
              "failed" not in ctx["note"].get_text().lower())

        ctx["buttons"]["red"].set_active(True)
        ctx["render"]()
        check("红蒙版看片方式能渲染",
              "failed" not in ctx["note"].get_text().lower())

        vals = ctx["values"]()
        check("values() 带回六个参数",
              set(vals) == {"tolerance", "softness", "protect", "contiguous",
                            "sample", "output"}, sorted(vals))
        dlg.destroy()
        del ctx, dlg
    except Exception as exc:                            # noqa: BLE001
        check("对话框能建出来", False, "%s: %s" % (type(exc).__name__, exc))

    for im in images:
        try:
            im.delete()
        except Exception:                               # noqa: BLE001
            pass

    print("\n" + "=" * 62)
    if FAIL:
        print("失败 %d 项 / 通过 %d 项" % (len(FAIL), PASS))
        for f in FAIL:
            print("  - %s" % f)
        raise SystemExit(1)
    print("全部通过：%d 项检查" % PASS)


main()
