# -*- coding: utf-8 -*-
"""style dict ↔ lb:layer-style GEGL 属性的映射对拍（纯 Python，不需 GIMP）。

    python tools/check_style_gegl_map.py

验的是单滤镜架构的数据桥：
  * 所有默认效果的属性数、开关、颜色格式正确
  * style → props → style 往返，除 8 位量化（≤1/255）和角度周期外逐字段相等
  * 18 个原先 Python 有、算子缺的字段现在都有属性可落
  * 渐变填充 / 描边渐变 / knockout / noise / method / align 都映射正确
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "plugin", "_shared"))

import layer_style as LS                                  # noqa: E402
import style_gegl_map as M                                # noqa: E402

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
        print("  ok   %s" % label)
    else:
        FAIL.append("%s / %s  [%s]" % (SECTION, label, detail))
        print("  FAIL %s   %s" % (label, detail))


def eq_color(a, b):
    return all(abs(float(x) - float(y)) <= 1.5 / 255.0
               for x, y in zip(a, b))


def main():
    section("默认样式的属性映射")
    st = LS.default_style()
    props = M.style_to_props(st)
    check("全局光落进属性", abs(props["global_angle"] - 120.0) < 1e-6
          and abs(props["global_altitude"] - 30.0) < 1e-6)
    check("每个效果都有 *_on 开关",
          all((M.EFFECT_PREFIX[e] + "_on") in props
              for e in M.EFFECT_PREFIX), len(props))
    # 默认样式里投影本来就是开的（PS 也是默认开投影），只验开关与 style 一致
    check("默认开关与 style 一致",
          all(props[M.EFFECT_PREFIX[e] + "_on"] ==
              bool(st["effects"][e]["enabled"]) for e in M.EFFECT_PREFIX))

    section("颜色格式：0..1 → #RRGGBB")
    st2 = LS.default_style()
    st2["effects"]["drop-shadow"]["color"] = (0.9, 0.1, 0.2)
    st2["effects"]["drop-shadow"]["enabled"] = True
    p2 = M.style_to_props(st2)
    check("颜色转 16 进制", p2["shadow_color"] == "#E61A33",
          p2["shadow_color"])
    check("颜色回读误差 ≤ 1.5/255",
          eq_color(M._str_to_color(p2["shadow_color"]), (0.9, 0.1, 0.2)))

    section("18 个补齐字段都有属性可落")
    st3 = LS.default_style()
    e = st3["effects"]
    e["drop-shadow"].update({"enabled": True, "mode": "screen",
                             "noise": 30, "knockout": "deep"})
    e["outer-glow"].update({"enabled": True, "method": "precise",
                            "gradient": True, "noise": 20, "mode": "overlay"})
    e["inner-shadow"].update({"enabled": True, "mode": "colorburn", "noise": 15})
    e["inner-glow"].update({"enabled": True, "method": "precise",
                            "gradient": True, "noise": 10, "mode": "softlight"})
    e["stroke"].update({"enabled": True, "fill": "gradient",
                        "gradient_style": "radial", "gradient_angle": 45.0})
    e["gradient-overlay"].update({"enabled": True, "align": False})
    e["pattern-overlay"].update({"enabled": True, "align": False})
    p3 = M.style_to_props(st3)
    for name in ("shadow_mode", "shadow_noise", "shadow_knockout",
                 "glow_mode", "glow_method", "glow_gradient", "glow_noise",
                 "ishadow_mode", "ishadow_noise",
                 "iglow_mode", "iglow_method", "iglow_gradient", "iglow_noise",
                 "stroke_fill", "stroke_gradient_style",
                 "stroke_gradient_angle", "grad_align", "pattern_align"):
        check("属性 %s 存在" % name, name in p3, p3.get(name))
    check("knockout deep 正确", p3["shadow_knockout"] == "deep")
    check("渐变描边落两色", "stroke_color2" in p3 and
          p3["stroke_color2"].startswith("#"))
    check("align=False 落进属性", p3["grad_align"] is False
          and p3["pattern_align"] is False)

    section("往返：style → props → style")
    back = M.props_to_style(p3, st3)
    for eff, vals in st3["effects"].items():
        for key, value in vals.items():
            if key == "enabled":
                continue
            got = back["effects"][eff].get(key)
            if key in ("color", "highlight_color", "shadow_color"):
                ok = eq_color(value, got)
            elif key == "align" or key == "gradient":
                ok = bool(value) == bool(got)
            elif isinstance(value, (int, float)):
                ok = abs(float(value) - float(got)) <= 0.02
            else:
                ok = value == got
            check("%s.%s 往返" % (eff, key), ok, "%r → %r" % (value, got))

    section("角度周期：0..360 与 -180..180 等价")
    st4 = LS.default_style()
    st4["global_angle"] = -60.0
    st4["effects"]["drop-shadow"]["enabled"] = True
    st4["effects"]["drop-shadow"]["angle"] = -40.0
    p4 = M.style_to_props(st4)
    check("负角度归一到 0..360",
          abs(p4["global_angle"] - 300.0) < 1e-6
          and abs(p4["shadow_angle"] - 320.0) < 1e-6,
          (p4["global_angle"], p4["shadow_angle"]))
    b4 = M.props_to_style(p4, st4)
    check("全局角回读为 -60", abs(b4["global_angle"] + 60.0) < 1e-6)
    check("效果角回读为 -40",
          abs(b4["effects"]["drop-shadow"]["angle"] + 40.0) < 1e-6)

    section("stroke pattern 降级为 color（GEGL 拿不到 GIMP 图案库）")
    st5 = LS.default_style()
    st5["effects"]["stroke"]["enabled"] = True
    st5["effects"]["stroke"]["fill"] = "pattern"
    p5 = M.style_to_props(st5)
    check("pattern 降级为 color", p5["stroke_fill"] == "color",
          p5["stroke_fill"])


main()

print("\n" + "=" * 62)
if FAIL:
    print("失败 %d 项 / 通过 %d 项" % (len(FAIL), PASS))
    for f in FAIL:
        print("  - %s" % f)
else:
    print("全部通过：%d 项检查" % PASS)
