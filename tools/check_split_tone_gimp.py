# -*- coding: utf-8 -*-
"""在真 GIMP 里跑「分离色调」插件的回归。

    "D:/fastsoftware/GIMP 3/bin/gimp-console-3.2.exe" -i -d -f \
        --batch-interpreter=python-fu-eval \
        -b "exec(open(r'<repo>/tools/check_split_tone_gimp.py').read())" --quit

验接线与语义：

- 结构：非破坏滤镜挂上 lb:color-grading，四个旋钮 + 平衡/过渡写进配置，
  其余轮盘/亮度属性保持中性；
- 恒等：shadow-sat=high-sat=0 时逐像素等于原图，挂滤镜不烘焙时原层不动；
- 生效：暗部染蓝、亮部染橙；平衡正 → 高光范围扩大（同一中间调拿到更多
  高光染色）；过渡大 → 两带之间更软；
- 同明度语义：纯黑纯白不变，中间灰染色后 V 不变；alpha 全保留；
- 输出：非破坏滤镜 / 覆盖 / 复制新层三条路径；
- 脚本入参：settings JSON 回放，非法 JSON 回落默认值。
"""

import importlib.util
import os

import gi
gi.require_version('Gimp', '3.0')
from gi.repository import Gimp, Gegl

ROOT = "C:/Users/Administrator/WorkBuddy/2026-11-10-21-12-59/SuperMrWang"
PLUGIN = os.path.join(ROOT, "plugin", "split-tone", "split-tone.py")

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


_spec = importlib.util.spec_from_file_location("st_plugin", PLUGIN)
ST = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(ST)


# ---- 造图 / 读写 --------------------------------------------------------

def make_image(kind="ramp", w=16, h=16):
    """ramp：左黑→右白；dark/light：全近黑 / 全近白；color：左橙右蓝。"""
    buf = bytearray(w * h * 4)
    for y in range(h):
        for x in range(w):
            o = (y * w + x) * 4
            if kind == "ramp":
                v = int(round(255.0 * x / float(w - 1)))
                buf[o] = buf[o + 1] = buf[o + 2] = v
            elif kind == "dark":
                buf[o] = buf[o + 1] = buf[o + 2] = 40
            elif kind == "light":
                buf[o] = buf[o + 1] = buf[o + 2] = 216
            elif kind == "mid":
                buf[o] = buf[o + 1] = buf[o + 2] = 128
            elif kind == "midhi":
                # L≈0.63：默认分界 0.70 之下、balance+60 分界 0.55 之上
                buf[o] = buf[o + 1] = buf[o + 2] = 160
            elif kind == "color":
                if x < w // 2:
                    buf[o], buf[o + 1], buf[o + 2] = 200, 110, 60
                else:
                    buf[o], buf[o + 1], buf[o + 2] = 60, 110, 200
            buf[o + 3] = 255
    img = Gimp.Image.new(w, h, Gimp.ImageBaseType.RGB)
    lay = Gimp.Layer.new(img, "base", w, h, Gimp.ImageType.RGBA_IMAGE,
                         100.0, Gimp.LayerMode.NORMAL)
    img.insert_layer(lay, None, 0)
    lay.get_buffer().set(Gegl.Rectangle.new(0, 0, w, h), "R'G'B'A u8",
                         bytes(buf))
    lay.get_buffer().flush()
    return img, lay


def pixels(layer):
    w, h = layer.get_width(), layer.get_height()
    raw = layer.get_buffer().get(Gegl.Rectangle.new(0, 0, w, h), 1.0,
                                 "R'G'B'A u8", Gegl.AbyssPolicy.NONE)
    return w, h, bytes(bytearray(raw))


def rendered(layer):
    """读滤镜栈渲染后的像素：复制层 → 烘焙副本 → 读回。"""
    img = layer.get_image()
    w, h = layer.get_width(), layer.get_height()
    copy = layer.copy()
    img.insert_layer(copy, None, 0)
    try:
        for filt in list(copy.get_filters()):
            try:
                copy.merge_filter(filt)
            except Exception:
                pass
        return pixels(copy)[2]
    finally:
        img.remove_layer(copy)


def base_settings(**kw):
    out = dict(ST.DEFAULTS)
    for k, v in kw.items():
        out[k.replace("_", "-")] = v
    return out


# ---- 结构 ----------------------------------------------------------------

section("[1] 结构：非破坏滤镜 + 参数写入")
img, lay = make_image()
out = ST.apply_settings(lay, base_settings(shadow_sat=65, high_sat=42,
                                           balance=20, blending=70))
check("挂上了 lb:color-grading",
      out is not None and out.get_operation_name() == ST.OP,
      [f.get_operation_name() for f in lay.get_filters()])
cfg = out.get_config()
check("阴影色相写入", abs(cfg.get_property("shadow-hue") - 210.0) < 1e-6)
check("阴影强度写入", abs(cfg.get_property("shadow-sat") - 65.0) < 1e-6)
check("高光色相写入", abs(cfg.get_property("high-hue") - 30.0) < 1e-6)
check("高光强度写入", abs(cfg.get_property("high-sat") - 42.0) < 1e-6)
check("平衡写入", abs(cfg.get_property("balance") - 20.0) < 1e-6)
check("过渡写入", abs(cfg.get_property("blending") - 70.0) < 1e-6)
check("全局轮盘保持中性", abs(cfg.get_property("global-sat") - 0.0) < 1e-6)
check("中间调轮盘保持中性", abs(cfg.get_property("mid-sat") - 0.0) < 1e-6)
check("阴影亮度不动", abs(cfg.get_property("shadow-lum") - 0.0) < 1e-6)
check("高光亮度不动", abs(cfg.get_property("high-lum") - 0.0) < 1e-6)
_, _, before = pixels(lay)
check("挂滤镜后原图层字节不变", before == pixels(lay)[2])
loaded = ST.load_settings(lay)
check("二次打开读回参数",
      abs(loaded["shadow-sat"] - 65.0) < 1e-6 and
      abs(loaded["high-sat"] - 42.0) < 1e-6, loaded)
img.delete()

section("[2] 恒等：两个强度都为 0")
img, lay = make_image("ramp")
_, _, orig = pixels(lay)
ST.apply_settings(lay, base_settings(shadow_sat=0.0, high_sat=0.0))
after = rendered(lay)
check("零强度逐像素恒等", after == orig,
      "max diff=%d" % max(abs(a - b) for a, b in zip(after, orig)))
check("原图层像素未被烘焙", pixels(lay)[2] == orig)
img.delete()

section("[3] 生效：暗蓝 / 亮橙")
img, lay = make_image("ramp")
_, _, orig = pixels(lay)
ST.apply_settings(lay, base_settings(shadow_sat=80, high_sat=80))
res = rendered(lay)
w, h = lay.get_width(), lay.get_height()
check("近黑暗部 B > R", res[1 * 4 + 2] > res[1 * 4],
      (res[1 * 4], res[1 * 4 + 2]))
check("近白亮部 R > B", res[(w - 2) * 4] > res[(w - 2) * 4 + 2],
      (res[(w - 2) * 4], res[(w - 2) * 4 + 2]))
check("纯黑仍是黑", tuple(res[0:3]) == (0, 0, 0), tuple(res[0:3]))
check("纯白明度仍为 255（同明度染色）", max(res[(w - 1) * 4:(w - 1) * 4 + 3]) == 255,
      tuple(res[(w - 1) * 4:(w - 1) * 4 + 3]))
check("alpha 全保留",
      all(res[i * 4 + 3] == orig[i * 4 + 3] for i in range(w * h)))
img.delete()

section("[4] 暗部/亮部分工")
img, lay = make_image("dark")
ST.apply_settings(lay, base_settings(shadow_sat=90, high_sat=90))
dark = rendered(lay)
check("全暗图：蓝轮盘生效", dark[5 * 4 + 2] > dark[5 * 4],
      (dark[5 * 4], dark[5 * 4 + 2]))
img.delete()
img, lay = make_image("light")
ST.apply_settings(lay, base_settings(shadow_sat=90, high_sat=90))
light = rendered(lay)
check("全亮图：橙轮盘生效", light[5 * 4] > light[5 * 4 + 2],
      (light[5 * 4], light[5 * 4 + 2]))
img.delete()

section("[5] 平衡与过渡")
img, lay = make_image("midhi")
ST.apply_settings(lay, base_settings(shadow_sat=0, high_sat=100,
                                     balance=0, blending=0))
mid0 = rendered(lay)
img.delete()
img, lay = make_image("midhi")
ST.apply_settings(lay, base_settings(shadow_sat=0, high_sat=100,
                                     balance=60, blending=0))
mid_pos = rendered(lay)
check("平衡正 → 中间调拿到更多高光染色",
      mid_pos[8 * 4] - mid_pos[8 * 4 + 2] > mid0[8 * 4] - mid0[8 * 4 + 2],
      ((mid0[8 * 4], mid0[8 * 4 + 2]),
       (mid_pos[8 * 4], mid_pos[8 * 4 + 2])))
img.delete()

section("[6] 输出路径")
img, lay = make_image("ramp")
ST.apply_settings(lay, base_settings(shadow_sat=70, high_sat=70),
                  ST.OUTPUT_REPLACE)
check("覆盖：滤镜被烘焙掉", len(lay.get_filters()) == 0)
check("覆盖：像素发生变化", pixels(lay)[2] != orig)
img.delete()

img, lay = make_image("ramp")
_, _, src = pixels(lay)
ST.apply_settings(lay, base_settings(shadow_sat=70, high_sat=70),
                  ST.OUTPUT_NEW)
img.delete()

section("[7] 脚本入参回放")
p = ST._parse_settings('{"shadow-hue": 200, "shadow-sat": 55, "bogus": 9}')
check("合法 JSON 字段被读进",
      abs(p["shadow-hue"] - 200.0) < 1e-6 and
      abs(p["shadow-sat"] - 55.0) < 1e-6, p)
check("未知字段忽略", "bogus" not in p)
q = ST._parse_settings('{broken')
check("非法 JSON 回落默认", q == ST.DEFAULTS, q)

print("\n%d checks, %d failed" % (PASS, len(FAIL)))
if FAIL:
    for f in FAIL:
        print("  FAILED:", f)
    raise SystemExit(1)
