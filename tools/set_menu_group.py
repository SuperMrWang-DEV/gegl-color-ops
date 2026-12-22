# -*- coding: utf-8 -*-
"""给所有算子设置 GIMP 菜单分组。

只改 C 源里的 `"gimp:menu-path"` 字符串，不动任何逻辑；op id 不变，所以
XCF 里已经用过的滤镜照旧能打开，变的只是菜单位置。

按字节替换（不经过文本解码），因为仓库里 LF / CRLF 两种行尾混用，用 sed
或按行重写会把行尾统一掉，diff 会炸。

    python tools/set_menu_group.py            # 写入
    python tools/set_menu_group.py --check    # 只报告现状，不写

分组调整就在 GROUPS 里挪名字，然后 ./build.sh + 重启 GIMP。

BASE 是菜单根：写成 `<Image>/SuperMrWang` 会在菜单栏建一个和「颜色」「图层」
平级的顶层菜单；旧值 `<Image>/Colors/SuperMrWang` 是挂在「颜色」下面。
PATTERN 同时认这两种，所以来回改都能一次刷干净。
"""

import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
OPS = os.path.join(ROOT, "ops")

BASE = "<Image>/SuperMrWang"

# 按「找算子时的念头」分组；组名会出现在 GIMP 的子菜单里。
# Levels 与 Component 是一级目录（各自的家族全在自己名下），其余四组平铺。
GROUPS = {
    "Levels": ["levels", "lab-levels", "hsl-levels", "hsb-levels", "lch-levels",
               "cmyk-levels", "hsi-levels", "hsy-levels"],
    # 曲线：七个空间的曲线算子 + LCh 牵引。Python 那边的五个 split-curves
    # 插件也挂在同一个 Curves 子菜单里（单通道与多通道拆分），两边合起来才是
    # 完整的「曲线」入口——所以这个组名不要改。
    "Curves": ["lab-curves", "lch-curves", "hsv-curves", "hsb-curves",
               "hsi-curves", "hsy-curves", "cmyk-curves", "lch-pull"],
    # 分量：把几个分量打包成一张数据图、再解回来。dual 与 compose 成对使用，
    # gray-to-component 是单分量的编码器（HSV / LCh 的分量曲线插件用它）。
    "Component": ["hsl-dual", "hsl-compose", "hsv-dual", "hsv-compose",
                  "lab-dual", "lab-compose", "lch-dual", "lch-compose",
                  "hsi-dual", "hsi-compose", "hsy-dual", "hsy-compose",
                  "gray-to-component", "component-observe"],
    "Tone":  ["exposure", "brightness-contrast",
              "shadows-highlights", "rgb-domain-grayscale", "min-mid-max"],
    "Color": ["hue-saturation", "hue-saturation-basic", "hsl-bands", "color-balance",
              "color-grading", "color-temperature-tint", "vibrance",
              "vibrance-hyper", "cmyk-primary-correction", "colorize-hsl",
              "hue-range-basic", "match-color", "clarity-dehaze",
              "color-warp", "orton", "bleach-bypass", "gradient-map", "agx",
              "replace-color", "point-color"],
    "Blend": ["apply-image", "calculations", "channel-mixer-plus",
              "xyz-multiply", "color-lookup"],
    "Mask":  ["color-mask-select", "channel-range-to-alpha", "max-min",
              "skin-mask"],
    # 2026-11 加的 PS 滤镜三组：锐化、杂色、扭曲。和 PS 的菜单同名，
    # 从 PS 迁过来的人按原路径找得到。
    "Sharpen": ["unsharp-mask", "band-pass", "k-sharpen", "multi-sharpen"],
    "Noise":   ["add-noise", "reduce-noise", "chroma-denoise", "wavelet-denoise",
                "nlm-denoise", "dust-scratches"],
    "Distort": ["displace", "lens-correction", "puppet-warp", "mesh-warp"],
    # 图层样式（GEGL 版）：与 Python 版同在 SuperMrWang → Layer 下，一个「图层
    # 样式…」是烤图层的，一个「Layer Style (live)…」是挂滤镜的。
    "Layer": ["layer-style"],
    # 像素：把连续色调压成少量色阶的算子。抖动的结果必须 1:1 看，
    # 缩略图里会被平均成一片灰。另外两个是「写公式改像素」的算子：
    # Equations 拿公式改现有像素，Procedural Texture 拿公式长出像素。
    "Pixel": ["dither", "equations", "procedural-texture"],
}

# 两套「再分一级」的规则，只影响 GIMP 菜单路径；站点分组仍走 GROUPS 的一级组名。
#   · 按色彩空间的（Curves/<空间>）是家族目录；
#   · 成对的（<组>/<工具名>）是 2026-12 的约定：凡是 Python 界面插件和它驱动的
#     GEGL 算子成对的工具，两者收进同一个工具名子菜单，打开是一对
#     （「…（UI）」对话框 + 算子本身）。配对表见 tools/check_menu_pairs.py，
#     插件侧的 add_menu_path 用同样的路径。
# Python 插件（RGB 曲线本体、六个 split-curves、各 UI 插件）另在各自
# add_menu_path 里改，路径必须和这里一致。
SUBMENU = {
    # 色阶 8 种：UI 与对应算子各自成对，统一在 Levels 下
    "levels":      "Levels/Levels",
    "lab-levels":  "Levels/LAB Levels",
    "lch-levels":  "Levels/LCH Levels",
    "hsl-levels":  "Levels/HSL Levels",
    "hsb-levels":  "Levels/HSB Levels",
    "hsi-levels":  "Levels/HSI Levels",
    "hsy-levels":  "Levels/HSY Levels",
    "cmyk-levels": "Levels/CMYK Levels",
    # 曲线家族：按色彩空间，UI 与算子成对；拆分曲线的 UI 与它用的 dual/compose 成对
    "lab-curves":  "Curves/Lab/LAB Curves",
    "lch-curves":  "Curves/LCh/LCh Curves",
    "lch-pull":    "Curves/LCh/LCh Pull",
    "hsv-curves":  "Curves/HSV/HSV Curves",
    "hsb-curves":  "Curves/HSB/HSB Curves",
    "hsi-curves":  "Curves/HSI/HSI Curves",
    "hsy-curves":  "Curves/HSY/HSY Curves",
    "cmyk-curves": "Curves/CMYK/CMYK Curves",
    "lab-dual":    "Curves/Lab/Lab Split Curves",
    "lab-compose": "Curves/Lab/Lab Split Curves",
    "lch-dual":    "Curves/LCh/LCh Split Curves",
    "lch-compose": "Curves/LCh/LCh Split Curves",
    "hsv-dual":    "Curves/HSV/HSV Split Curves",
    "hsv-compose": "Curves/HSV/HSV Split Curves",
    "hsl-dual":    "Curves/HSL/HSL Split Curves",
    "hsl-compose": "Curves/HSL/HSL Split Curves",
    "hsy-dual":    "Curves/HSY/HSY Split Curves",
    "hsy-compose": "Curves/HSY/HSY Split Curves",
    "hsi-dual":    "Curves/HSI/HSI Split Curves",
    "hsi-compose": "Curves/HSI/HSI Split Curves",
    # Color 家族 19 项太挤，按「找算子时的念头」再分一级。
    # Hue = 改某个颜色本身；Grade = 调整整幅的色调平衡；Look = 套一个风格。
    "hue-saturation":      "Color/Hue/Hue-Saturation",
    "hue-saturation-basic":"Color/Hue",
    "hue-range-basic":     "Color/Hue",
    "colorize-hsl":        "Color/Hue",
    "hsl-bands":           "Color/Hue/HSL 8 Bands",
    "vibrance":            "Color/Hue",
    "vibrance-hyper":      "Color/Hue",
    "color-balance":       "Color/Grade",
    "color-grading":       "Color/Grade/Color Grading",
    "color-temperature-tint": "Color/Grade",
    "match-color":         "Color/Grade",
    "color-warp":          "Color/Grade",
    "orton":               "Color/Look",
    "bleach-bypass":       "Color/Look",
    "rgb-domain-grayscale": "Color/Look/Black & White",
    "clarity-dehaze":      "Color/Look/Clarity & Dehaze",
    "cmyk-primary-correction": "Color/Look/CMYK Primary",
    "channel-mixer-plus":  "Color/Look/Channel Mixer",
    "xyz-multiply":        "Color/Look/Photo Filter",
    "gradient-map":        "Color/Look/Gradient Map",
    "agx":                 "Color/Look/AgX",
    "replace-color":       "Color/Grade/Replace Color",
    "point-color":         "Color/Grade/Point Color",
    # 混合：两个带界面的算子和各自 UI 成对
    "apply-image":         "Blend/Apply Image",
    "calculations":        "Blend/Calculations",
    # 蒙版
    "channel-range-to-alpha": "Mask/Alpha Curves",
    "color-mask-select":   "Mask/Color Range",
    "max-min":             "Mask/Max-Min",
    # 变形 / 图层
    "puppet-warp":         "Distort/Puppet Warp",
    "mesh-warp":           "Distort/Mesh Warp",
    "lens-correction":     "Distort/Lens Correction",
    "layer-style":         "Layer/Layer Style",
}

# 匹配已有的 menu-path 值（带或不带 /Colors 前缀，可带任意级子菜单后缀）
PATTERN = re.compile(rb'<Image>/(?:Colors/)?SuperMrWang(?:/[^"\r\n]+)?')


def group_of(op_dir):
    """站点归类用的一级组名，保持不变（子菜单只在 GIMP 菜单里体现）。"""
    for g, members in GROUPS.items():
        if op_dir in members:
            return g
    return None


def menu_group(op_dir):
    """GIMP 菜单完整路径（相对 BASE）：一级分组 + SUBMENU 里的家族/成对子菜单。"""
    if op_dir in SUBMENU:
        return SUBMENU[op_dir]
    return group_of(op_dir)


def c_files(op_dir):
    d = os.path.join(OPS, op_dir)
    if not os.path.isdir(d):
        return []
    return [os.path.join(d, f) for f in sorted(os.listdir(d)) if f.endswith(".c")]


def main():
    check = "--check" in sys.argv
    known = {m for members in GROUPS.values() for m in members}
    seen, changed, missing = set(), [], []

    for op_dir in sorted(os.listdir(OPS)):
        if not os.path.isdir(os.path.join(OPS, op_dir)):
            continue
        want = menu_group(op_dir)
        files = c_files(op_dir)
        if want is None:
            if any(PATTERN.search(open(f, "rb").read()) for f in files):
                missing.append(op_dir)
            continue

        seen.add(op_dir)
        target = ("%s/%s" % (BASE, want)).encode()

        for f in files:
            data = open(f, "rb").read()
            if not PATTERN.search(data):
                continue
            new = PATTERN.sub(target, data)
            if new != data:
                changed.append((op_dir, want))
                if not check:
                    open(f, "wb").write(new)

    for op_dir, want in changed:
        print("%-28s -> %s" % (op_dir, want))
    print("\n共 %d 个算子已分组，改动 %d 个文件" % (len(seen), len(changed)))
    if missing:
        print("!! 这些目录没有分组，被漏掉了：%s" % ", ".join(missing))
    if known - seen:
        print("!! 映射表里写了但目录不存在：%s" % ", ".join(sorted(known - seen)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
