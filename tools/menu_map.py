# -*- coding: utf-8 -*-
"""SuperMrWang 菜单结构（2026-12 成对子菜单重构后的真菜单树）。

单一数据源：站点 `menu.html`（菜单结构图，每个叶子都带文档链接）与
`tools/check_menu.py` 的链接/覆盖自检都从这里读。

结构约定
--------
* 一级组按 GIMP 菜单里的字母顺序排列（AI / Blend / Color / … / Tools）；
* 成对工具用 pair 节点：虚线「工具名」子菜单里，UI（Python 界面插件）
  与 OP（它驱动的 GEGL 算子）各自是一个叶子，各带跳转目标；
* 原有分类子目录（Color → Grade / Hue / Look、Curves → Lab / LCh / …、
  Retouch → Neutral Grey / Dodge & Burn / Frequency Separation / Classic、
  Convert → Channel / Selection / Mask / Path / Layer）用 cat 节点，共 3 级左右；
* 没有配对的条目保持平铺（leaf 直接放在组里 / cat 里）；
* 曲线预设是再一级子目录（Curves → Presets → 影调 / 色相 / 偏色 / 按色相），
  26 条都链到 plugins/curves-presets.html。

叶子的 href 都是相对 docs/ 根目录的路径（ops/<dir>.html 或 plugins/<slug>.html）。
"""
import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OPS = os.path.join(ROOT, "ops")

# 没有独立算子页的（lch-pull.c 的头注释盒格式不符合 ops 页解析规则，
# 站点一直没给它生成 ops/lch-pull.html）；它的说明在曲线 UI 那页里。
OP_HREF_OVERRIDE = {
    "lch-pull": "plugins/curves.html",
}


def _op_label(d):
    """从算子源码里读 gimp:menu-label（算子菜单名 = 它，两种语言一致）。"""
    for fn in sorted(os.listdir(os.path.join(OPS, d))):
        if not fn.endswith(".c"):
            continue
        s = open(os.path.join(OPS, d, fn), encoding="utf-8", errors="replace").read()
        m = re.search(r'"gimp:menu-label"\s*,\s*_?\("([^"]+)"\)', s)
        if m:
            return m.group(1)
    raise KeyError("op %s 找不到 gimp:menu-label" % d)


def OP(d):
    """GEGL 算子叶子：菜单名从 C 源读，链接到算子页。"""
    label = _op_label(d)
    return {"kind": "op", "dir": d, "zh": label, "en": label,
            "href": OP_HREF_OVERRIDE.get(d, "ops/%s.html" % d)}


def PL(proc, zh, en, href):
    """Python 插件叶子：proc 是 PDB 过程名，href 是文档页（相对 docs/）。"""
    if "/" not in href and not href.startswith("plugins.html"):
        href = "plugins/%s.html" % href
    return {"kind": "plug", "proc": proc, "zh": zh, "en": en, "href": href}


def pair(zh, en, ui, op):
    """成对子菜单：ui = [PL…]，op = [OP…]（或混合叶子）。"""
    return {"kind": "pair", "zh": zh, "en": en, "ui": list(ui), "op": list(op)}


def cat(zh, en, meta_zh, meta_en, items):
    return {"kind": "cat", "zh": zh, "en": en, "meta_zh": meta_zh,
            "meta_en": meta_en, "items": list(items)}


def details(zh, en, meta_zh, meta_en, items):
    return {"kind": "details", "zh": zh, "en": en, "meta_zh": meta_zh,
            "meta_en": meta_en, "items": list(items)}


# ---------------------------------------------------------------------------
# 曲线预设（Curves → Presets → 影调 / 色相 / 偏色 / 按色相）
# ---------------------------------------------------------------------------
_PRESETS = [
    ("影调", "Tone", [
        ("s-curve", "S 曲线", "S-curve"),
        ("low-key", "低调", "Low key"),
        ("roll-highlights", "压高光", "Roll off highlights"),
        ("inverse-s", "反 S", "Inverse S"),
        ("lift-shadows", "提暗部", "Lift shadows"),
        ("faded-film", "褪色胶片", "Faded film"),
        ("high-key", "高调", "High key"),
        ("matte", "黑白点压缩", "Matte (clip black and white)"),
    ]),
    ("色相", "Hue", [
        ("hue-180", "互补色（180°）", "Complementary (180°)"),
        ("shift-reds", "红色往橙偏", "Shift reds toward orange"),
        ("shift-greens", "绿色往黄偏", "Shift greens toward yellow"),
        ("hue-plus-15", "色相 +15°", "Rotate hue +15°"),
        ("hue-minus-15", "色相 −15°", "Rotate hue −15°"),
        ("shift-blues", "蓝色往青偏", "Shift blues toward cyan"),
    ]),
    ("偏色", "Color cast", [
        ("magenta-shift", "偏洋红", "Magenta shift"),
        ("green-shift", "偏绿", "Green shift"),
        ("cool-shift", "冷调", "Cool shift"),
        ("desaturate-half", "去一半饱和", "Desaturate by half"),
        ("warm-shift", "暖调", "Warm shift"),
    ]),
    ("按色相", "By hue", [
        ("desaturate-magenta", "去洋红", "Desaturate magenta"),
        ("greener-foliage", "叶子更绿", "Greener foliage"),
        ("autumn-foliage", "叶子转秋", "Autumn foliage"),
        ("deeper-sky", "天空加深", "Deeper sky"),
        ("bluer-sky", "天空更蓝", "Bluer sky"),
        ("brighter-skin", "肤色提亮", "Brighter skin"),
        ("rosier-skin", "肤色红润", "Rosier skin"),
    ]),
]


def _preset_groups():
    out = []
    for gzh, gen, rows in _PRESETS:
        leaves = [PL("lb-plugin-curves-preset-%s" % key, zh, en,
                     "plugins/curves-presets.html") for key, zh, en in rows]
        out.append(cat(gzh, gen, "%d 个" % len(leaves), str(len(leaves)), leaves))
    return out


# ---------------------------------------------------------------------------
# 成对子菜单里 UI 侧的叶子（按子菜单归类）
# ---------------------------------------------------------------------------
_LEVELS_UI = [
    ("lb-plugin-levels", "Levels (UI)...", "Levels (UI)..."),
    ("lb-plugin-levels-lab", "Lab 色阶（UI）…", "Lab Levels (UI)…"),
    ("lb-plugin-levels-lch", "LCh 色阶（UI）…", "LCh Levels (UI)…"),
    ("lb-plugin-levels-hsl", "HSL 色阶（UI）…", "HSL Levels (UI)…"),
    ("lb-plugin-levels-hsb", "HSB 色阶（UI）…", "HSB Levels (UI)…"),
    ("lb-plugin-levels-hsi", "HSI 色阶（UI）…", "HSI Levels (UI)…"),
    ("lb-plugin-levels-hsy", "HSY 色阶（UI）…", "HSY Levels (UI)…"),
    ("lb-plugin-levels-cmyk", "CMYK 色阶（UI）…", "CMYK Levels (UI)…"),
]


def _levels_pair(i, zh, en, d, op_zh=None):
    proc, uzh, uen = _LEVELS_UI[i]
    return pair(zh, en, [PL(proc, uzh, uen, "levels")], [OP(d)])


def _split_pair(zh, en, procs, proc_zh, proc_en, href, ops):
    """拆分曲线：UI 侧 1~2 条（单层 / 多层），OP 侧 2 个（Dual / Compose）。"""
    ui = []
    for proc, z, e in procs:
        ui.append(PL(proc, z, e, href))
    return pair(zh, en, ui, [OP(d) for d in ops])


# ---------------------------------------------------------------------------
# 完整菜单树
# ---------------------------------------------------------------------------
def _build():
    groups = []

    # ---------------- AI ----------------
    groups.append({
        "name": "AI", "en": "AI", "paired": False,
        "items": [
            PL("lb-plugin-ai-expand", "AI Expand (Outpaint)…",
               "AI Expand (Outpaint)…", "ai-expand"),
            PL("lb-plugin-ai-expand-advanced", "AI Expand (Outpaint, Advanced)…",
               "AI Expand (Outpaint, Advanced)…", "ai-expand"),
            PL("lb-plugin-ai-select", "AI Select by Name…",
               "AI Select by Name…", "ai-inpaint"),
            PL("lb-plugin-ai-upscale", "AI Upscale…", "AI Upscale…", "ai-upscale"),
            PL("lb-plugin-ai-inpaint", "AI 局部重绘…", "AI Inpaint…", "ai-inpaint"),
            PL("lb-plugin-ai-inpaint-advanced", "AI 局部重绘（高级）…",
               "AI Inpaint (Advanced)…", "ai-inpaint"),
            PL("lb-plugin-ai-env", "AI 环境…", "AI Environment…", "ai-inpaint"),
        ],
    })

    # ---------------- Blend ----------------
    groups.append({
        "name": "Blend", "en": "Blend", "paired": True,
        "items": [
            pair("Apply Image", "Apply Image",
                 [PL("lb-plugin-apply-image", "应用图像（UI）…",
                     "Apply Image (UI)…", "apply-image")],
                 [OP("apply-image")]),
            pair("Calculations", "Calculations",
                 [PL("lb-plugin-calculations", "计算（UI）…",
                     "Calculations (UI)…", "calculations")],
                 [OP("calculations")]),
            OP("color-lookup"),
            PL("lb-plugin-sky-replace", "一键换天（Sky Replace）…",
               "Sky Replace…", "sky-replace"),
        ],
    })

    # ---------------- Color ----------------
    groups.append({
        "name": "Color", "en": "Color", "paired": True,
        "items": [
            cat("Grade", "Grade", "3 对 · 4 个平铺算子", "3 pairs · 4 flat operators", [
                pair("Color Grading", "Color Grading",
                     [PL("lb-plugin-split-tone", "分离色调（UI）…",
                         "Split Tone (UI)…", "split-tone")],
                     [OP("color-grading")]),
                OP("color-balance"), OP("color-temperature-tint"),
                OP("color-warp"), OP("match-color"),
                pair("Replace Color", "Replace Color",
                     [PL("lb-plugin-replace-color", "替换颜色（UI）…",
                         "Replace Color (UI)…", "replace-color")],
                     [OP("replace-color")]),
                pair("Point Color", "Point Color",
                     [PL("lb-plugin-point-color", "点颜色（UI）…",
                         "Point Color (UI)…", "point-color")],
                     [OP("point-color")]),
            ]),
            cat("Hue", "Hue", "2 对 · 5 个平铺算子 · 均衡器",
                "2 pairs · 5 flat operators · equalizer", [
                pair("Hue-Saturation", "Hue-Saturation",
                     [PL("lb-plugin-hue-saturation", "色相/饱和度（UI）",
                         "Hue/Saturation (UI)", "hue-saturation")],
                     [OP("hue-saturation")]),
                pair("HSL 8 Bands", "HSL 8 Bands",
                     [PL("lb-plugin-hsl-bands", "HSL 8 Bands（UI）",
                         "HSL 8 Bands (UI)", "hsl-bands")],
                     [OP("hsl-bands")]),
                PL("lb-plugin-color-equalizer", "色彩均衡器（UI）",
                   "Color Equalizer (UI)", "color-equalizer"),
                OP("colorize-hsl"), OP("hue-range-basic"),
                OP("hue-saturation-basic"), OP("vibrance"), OP("vibrance-hyper"),
            ]),
            cat("Look", "Look", "7 对 · 2 个平铺算子", "7 pairs · 2 flat operators", [
                pair("Black & White", "Black & White",
                     [PL("lb-plugin-black-white", "黑白（UI）…",
                         "Black & White (UI)...", "black-white")],
                     [OP("rgb-domain-grayscale")]),
                pair("Channel Mixer", "Channel Mixer",
                     [PL("lb-plugin-channel-mixer", "通道混合器（UI）…",
                         "Channel Mixer (UI)...", "channel-mixer")],
                     [OP("channel-mixer-plus")]),
                pair("Clarity & Dehaze", "Clarity & Dehaze",
                     [PL("lb-plugin-clarity-dehaze", "清晰度 / 去朦胧（UI）…",
                         "Clarity & Dehaze (UI)…", "clarity-dehaze")],
                     [OP("clarity-dehaze")]),
                pair("CMYK Primary", "CMYK Primary",
                     [PL("lb-plugin-cmyk-primary-correction", "可选颜色（UI）",
                         "Selective Color (UI)", "cmyk-primary-correction")],
                     [OP("cmyk-primary-correction")]),
                pair("Photo Filter", "Photo Filter",
                     [PL("lb-plugin-photo-filter", "照片滤镜（UI）…",
                         "Photo Filter (UI)...", "photo-filter")],
                     [OP("xyz-multiply")]),
                pair("Gradient Map", "Gradient Map",
                     [PL("lb-plugin-gradient-map", "渐变映射（UI）…",
                         "Gradient Map (UI)…", "gradient-map")],
                     [OP("gradient-map")]),
                pair("AgX", "AgX",
                     [PL("lb-plugin-agx", "AgX（UI）…",
                         "AgX (UI)…", "agx")],
                     [OP("agx")]),
                OP("bleach-bypass"), OP("orton"),
            ]),
        ],
    })

    # ---------------- Component ----------------
    groups.append({
        "name": "Component", "en": "Component", "paired": False,
        "items": [OP("component-observe"), OP("gray-to-component")],
    })

    # ---------------- Convert ----------------
    # 按起点再分一级：Channel / Selection / Mask / Path / Layer。
    # Split Channels 拆的是图层分量，起点是图层，归在 Layer 下。
    _conv = [
        ("Channel", "Channel", [
            ("lb-plugin-conv-channel-to-selection", "Channel to Selection", "Channel to Selection", "convert"),
            ("lb-plugin-conv-channel-to-mask", "Channel to Mask", "Channel to Mask", "convert"),
            ("lb-plugin-conv-channel-to-path", "Channel to Path", "Channel to Path", "convert"),
        ]),
        ("Selection", "Selection", [
            ("lb-plugin-conv-selection-to-channel", "Selection to Channel", "Selection to Channel", "convert"),
            ("lb-plugin-conv-selection-to-mask", "Selection to Mask", "Selection to Mask", "convert"),
            ("lb-plugin-conv-selection-to-path", "Selection to Path", "Selection to Path", "convert"),
        ]),
        ("Mask", "Mask", [
            ("lb-plugin-conv-mask-to-channel", "Mask to Channel", "Mask to Channel", "convert"),
            ("lb-plugin-conv-mask-to-selection", "Mask to Selection", "Mask to Selection", "convert"),
            ("lb-plugin-conv-mask-to-path", "Mask to Path", "Mask to Path", "convert"),
        ]),
        ("Path", "Path", [
            ("lb-plugin-conv-path-to-selection", "Path to Selection", "Path to Selection", "convert"),
            ("lb-plugin-conv-path-to-channel", "Path to Channel", "Path to Channel", "convert"),
            ("lb-plugin-conv-path-to-mask", "Path to Mask", "Path to Mask", "convert"),
            ("lb-plugin-conv-path-to-bitmap", "路径转位图", "Path to Bitmap", "convert"),
        ]),
        ("Layer", "Layer", [
            ("lb-plugin-layer-to-channel", "Layer to Channel", "Layer to Channel", "layer-to-channel"),
            ("lb-plugin-layer-to-selection", "Layer to Selection", "Layer to Selection", "layer-to-selection"),
            ("lb-plugin-split-channels", "Split Channels", "Split Channels", "split-channels"),
        ]),
    ]
    groups.append({
        "name": "Convert", "en": "Convert", "paired": False,
        "items": [
            cat(gzh, gen, "%d 个" % len(rows), str(len(rows)),
                [PL(p, z, e, href) for p, z, e, href in rows])
            for gzh, gen, rows in _conv
        ],
    })

    # ---------------- Curves ----------------
    groups.append({
        "name": "Curves", "en": "Curves", "paired": True, "subgrid": True,
        "items": [
            cat("Lab", "Lab", "2 对", "2 pairs", [
                pair("LAB Curves", "LAB Curves",
                     [PL("lb-plugin-curves-lab", "LAB Curves (UI)",
                         "LAB Curves (UI)", "curves")],
                     [OP("lab-curves")]),
                _split_pair("Lab Split Curves", "Lab Split Curves",
                            [("lb-plugin-lab-split-curves",
                              "Lab 分量曲线（UI）· 单层", "Lab Split (Curves, UI) · single"),
                             ("lb-plugin-lab-split-curves-multi",
                              "Lab 分量曲线（UI）· 多层", "Lab Split (Curves, UI) · multi")],
                            None, None, "lab-split-curves", ["lab-dual", "lab-compose"]),
            ]),
            cat("LCh", "LCh", "3 对", "3 pairs", [
                pair("LCh Curves", "LCh Curves",
                     [PL("lb-plugin-curves-lch", "LCh Curves (UI)",
                         "LCh Curves (UI)", "curves")],
                     [OP("lch-curves")]),
                pair("LCh Pull", "LCh Pull",
                     [PL("lb-plugin-curves-lchpull", "LCh Pull (UI)",
                         "LCh Pull (UI)", "curves")],
                     [OP("lch-pull")]),
                _split_pair("LCh Split Curves", "LCh Split Curves",
                            [("lb-plugin-lch-split-curves",
                              "LCh 分量曲线（UI）· 单层", "LCh Split (Curves, UI) · single"),
                             ("lb-plugin-lch-split-curves-multi",
                              "LCh 分量曲线（UI）· 多层", "LCh Split (Curves, UI) · multi")],
                            None, None, "lch-split-curves", ["lch-dual", "lch-compose"]),
            ]),
            cat("HSV", "HSV", "2 对", "2 pairs", [
                pair("HSV Curves", "HSV Curves",
                     [PL("lb-plugin-curves-hsv", "HSV Curves (UI)",
                         "HSV Curves (UI)", "curves")],
                     [OP("hsv-curves")]),
                _split_pair("HSV Split Curves", "HSV Split Curves",
                            [("lb-plugin-hsv-split-curves",
                              "HSV 分量曲线（UI）· 单层", "HSV Split (Curves, UI) · single"),
                             ("lb-plugin-hsv-split-curves-multi",
                              "HSV 分量曲线（UI）· 多层", "HSV Split (Curves, UI) · multi")],
                            None, None, "hsv-split-curves", ["hsv-dual", "hsv-compose"]),
            ]),
            cat("HSL", "HSL", "1 对", "1 pair", [
                _split_pair("HSL Split Curves", "HSL Split Curves",
                            [("lb-plugin-hsl-split-curves",
                              "HSL 分量曲线（UI）· 单层", "HSL Split (Curves, UI) · single"),
                             ("lb-plugin-hsl-split-curves-multi",
                              "HSL 分量曲线（UI）· 多层", "HSL Split (Curves, UI) · multi")],
                            None, None, "hsl-split-curves", ["hsl-dual", "hsl-compose"]),
            ]),
            cat("HSB", "HSB", "1 对", "1 pair", [
                pair("HSB Curves", "HSB Curves",
                     [PL("lb-plugin-curves-hsb", "HSB Curves (UI)",
                         "HSB Curves (UI)", "curves")],
                     [OP("hsb-curves")]),
            ]),
            cat("HSI", "HSI", "2 对", "2 pairs", [
                pair("HSI Curves", "HSI Curves",
                     [PL("lb-plugin-curves-hsi", "HSI Curves (UI)",
                         "HSI Curves (UI)", "curves")],
                     [OP("hsi-curves")]),
                _split_pair("HSI Split Curves", "HSI Split Curves",
                            [("lb-plugin-hsi-split-curves",
                              "HSI 分量曲线（UI）· 单层", "HSI Split (Curves, UI) · single")],
                            None, None, "hsi-split-curves",
                            ["hsi-dual", "hsi-compose"]),
            ]),
            cat("HSY", "HSY", "2 对", "2 pairs", [
                pair("HSY Curves", "HSY Curves",
                     [PL("lb-plugin-curves-hsy", "HSY Curves (UI)",
                         "HSY Curves (UI)", "curves")],
                     [OP("hsy-curves")]),
                _split_pair("HSY Split Curves", "HSY Split Curves",
                            [("lb-plugin-hsy-split-curves",
                              "HSY 分量曲线（UI）· 单层", "HSY Split (Curves, UI) · single")],
                            None, None, "plugins.html#g-curves",
                            ["hsy-dual", "hsy-compose"]),
            ]),
            cat("CMYK", "CMYK", "1 对", "1 pair", [
                pair("CMYK Curves", "CMYK Curves",
                     [PL("lb-plugin-curves-cmyk", "CMYK Curves (UI)",
                         "CMYK Curves (UI)", "curves")],
                     [OP("cmyk-curves")]),
            ]),
            details("Presets", "Presets", "4 类 · 26 个预设", "4 groups · 26 presets",
                    _preset_groups()),
        ],
    })

    # ---------------- Distort ----------------
    groups.append({
        "name": "Distort", "en": "Distort", "paired": True,
        "items": [
            pair("Lens Correction", "Lens Correction",
                 [PL("lb-plugin-lens-correction", "镜头校正（UI）…",
                     "Lens Correction (UI)…", "lens-correction")],
                 [OP("lens-correction")]),
            pair("Mesh Warp", "Mesh Warp",
                 [PL("lb-plugin-mesh-warp", "Free Transform (Mesh, UI)",
                     "Free Transform (Mesh, UI)", "mesh-warp")],
                 [OP("mesh-warp")]),
            pair("Puppet Warp", "Puppet Warp",
                 [PL("lb-plugin-puppet-warp", "Puppet Warp (UI)",
                     "Puppet Warp (UI)", "warp")],
                 [OP("puppet-warp")]),
            OP("displace"),
            PL("lb-plugin-vanishing-point", "Vanishing Point (Perspective)",
               "Vanishing Point (Perspective)", "vanishing-point"),
        ],
    })

    # ---------------- Layer ----------------
    groups.append({
        "name": "Layer", "en": "Layer", "paired": True,
        "items": [
            pair("Layer Style", "Layer Style",
                 [PL("lb-plugin-layer-style", "Layer Style…",
                     "Layer Style…", "layer-style")],
                 [OP("layer-style")]),
        ],
    })

    # ---------------- Levels ----------------
    _levels_spec = [
        ("Levels", "Levels", "levels"),
        ("LAB Levels", "LAB Levels", "lab-levels"),
        ("LCH Levels", "LCH Levels", "lch-levels"),
        ("HSL Levels", "HSL Levels", "hsl-levels"),
        ("HSB Levels", "HSB Levels", "hsb-levels"),
        ("HSI Levels", "HSI Levels", "hsi-levels"),
        ("HSY Levels", "HSY Levels", "hsy-levels"),
        ("CMYK Levels", "CMYK Levels", "cmyk-levels"),
    ]
    groups.append({
        "name": "Levels", "en": "Levels", "paired": True,
        "items": [_levels_pair(i, zh, en, d) for i, (zh, en, d) in enumerate(_levels_spec)],
    })

    # ---------------- Mask ----------------
    groups.append({
        "name": "Mask", "en": "Mask", "paired": True,
        "items": [
            pair("Alpha Curves", "Alpha Curves",
                 [PL("lb-plugin-alpha-curves", "Alpha Curves（透明通道曲线，UI）",
                     "Alpha Curves (UI)", "alpha-curves")],
                 [OP("channel-range-to-alpha")]),
            pair("Color Range", "Color Range",
                 [PL("lb-plugin-color-range", "Color Range（色彩范围，UI）",
                     "Color Range (UI)", "color-range")],
                 [OP("color-mask-select")]),
            pair("Max-Min", "Max-Min",
                 [PL("lb-plugin-max-min", "最大值 / 最小值（UI）…",
                     "Maximum / Minimum (UI)...", "max-min")],
                 [OP("max-min")]),
            PL("lb-plugin-channel-to-mask", "Channel to Mask…",
               "Channel to Mask...", "channel-to-mask"),
            PL("lb-plugin-cutout-ai", "抠图 / 移除背景（AI）",
               "Cut Out (AI)", "cutout"),
            PL("lb-plugin-cutout-local", "抠图 / 移除背景（本地）",
               "Cut Out (Local)", "cutout"),
            PL("lb-plugin-luminosity-mask", "明度蒙版（7 条通道）",
               "Luminosity Masks (7 channels)", "luminosity"),
            PL("lb-plugin-pixel-value-mask", "像素值蒙版（Pixel Value Masks）…",
               "Pixel Value Masks…", "pixel-value-mask"),
            PL("lb-plugin-blend-range-curve",
               "混合范围曲线（Blend Range Curve）…",
               "Blend Range Curve…", "blend-range-curve"),
            PL("lb-plugin-bg-eraser", "背景橡皮擦", "Background Eraser", "bg-eraser"),
            PL("lb-plugin-select-subject", "选择主体（AI）",
               "Select Subject (AI)", "select-subject"),
            PL("lb-plugin-refine-mask", "选择并遮住", "Select and Mask", "refine"),
            OP("skin-mask"),
        ],
    })

    # ---------------- Noise ----------------
    groups.append({
        "name": "Noise", "en": "Noise", "paired": False,
        "items": [
            OP("add-noise"), OP("chroma-denoise"), OP("dust-scratches"),
            OP("nlm-denoise"), OP("reduce-noise"), OP("wavelet-denoise"),
            PL("lb-plugin-stack-denoise", "堆栈降噪", "Stack Denoise", "stack-denoise"),
        ],
    })

    # ---------------- Observe ----------------
    _obs = [
        ("lb-plugin-color-scope", "Color Scope (Lab Point Cloud)",
         "Color Scope (Lab Point Cloud)", "color-scope"),
        ("lb-plugin-observe-lightness-map", "明度图", "Lightness Map", "observe"),
        ("lb-plugin-observe-wave", "波浪曲线", "Wave Curves", "observe"),
        ("lb-plugin-observe-posterize", "海报化（4 级）", "Posterize (4 levels)", "observe"),
        ("lb-plugin-histogram-scope", "直方图观察…", "Histogram Scope...", "histogram-scope"),
        ("lb-plugin-observe-hue-map", "色相图", "Hue Map", "observe"),
        ("lb-plugin-observe-threshold", "阈值", "Threshold", "observe"),
        ("lb-plugin-observe-steep", "陡峭曲线", "Steep Curves", "observe"),
        ("lb-plugin-observe-colour-map", "颜色图", "Colour Map", "observe"),
        ("lb-plugin-observe-saturation", "饱和度 +100", "Saturation +100", "observe"),
        ("lb-plugin-observe-saturation-map", "饱和度图", "Saturation Map", "observe"),
        ("lb-plugin-observe-grey", "黑白", "Black & White", "observe"),
    ]
    groups.append({
        "name": "Observe", "en": "Observe", "paired": False,
        "items": [PL(p, z, e, h) for p, z, e, h in _obs],
    })

    # ---------------- Pixel ----------------
    groups.append({
        "name": "Pixel", "en": "Pixel", "paired": False,
        "items": [OP("dither"), OP("equations"), OP("procedural-texture")],
    })

    # ---------------- Retouch ----------------
    # 三个磨皮工具各自一个子菜单：普通版 + AI 预修版成对（都是 Python 插件）；
    # 其余 6 个经典工具留在 Classic 下。不再有单独的 AI 目录。
    groups.append({
        "name": "Retouch", "en": "Retouch", "paired": False,
        "items": [
            cat("Neutral Grey", "Neutral Grey", "2 个", "2", [
                PL("lb-plugin-neutral-grey", "中性灰磨皮 (Neutral Grey)",
                   "Neutral Grey", "neutral-grey"),
                PL("lb-plugin-ai-neutral-grey", "中性灰磨皮（AI 预修）",
                   "Neutral Grey (AI)", "ai-neutral-grey"),
            ]),
            cat("Dodge & Burn", "Dodge & Burn", "2 个", "2", [
                PL("lb-plugin-dodge-burn", "双曲线磨皮 (Dodge & Burn)",
                   "Dodge & Burn", "dodge-burn"),
                PL("lb-plugin-ai-dodge-burn", "双曲线磨皮（AI 预修）",
                   "Dodge & Burn (AI)", "ai-dodge-burn"),
            ]),
            cat("Frequency Separation", "Frequency Separation", "2 个", "2", [
                PL("lb-plugin-frequency-separation", "高低频磨皮 (Frequency Separation)",
                   "Frequency Separation", "frequency-separation"),
                PL("lb-plugin-ai-frequency-separation", "高低频磨皮（AI 预修）",
                   "Frequency Separation (AI)", "ai-frequency-separation"),
            ]),
            cat("Classic", "Classic", "6 个", "6", [
                PL("lb-plugin-channel-smooth", "Channel Smooth (blue channel)",
                   "Channel Smooth (blue channel)", "channel-smooth"),
                PL("lb-plugin-highpass-sharpen", "High-pass Sharpen",
                   "High-pass Sharpen", "highpass-sharpen"),
                PL("lb-plugin-smart-smooth", "Smart Skin Smooth",
                   "Smart Skin Smooth", "smart-smooth"),
                PL("lb-plugin-surface-blur", "Surface Blur (edge-preserving)",
                   "Surface Blur (edge-preserving)", "surface-blur"),
                PL("lb-plugin-texture-restore", "Texture Restore (anti-plastic)",
                   "Texture Restore (anti-plastic)", "texture-restore"),
                PL("lb-plugin-three-band", "Three-band Separation",
                   "Three-band Separation", "three-band"),
            ]),
        ],
    })

    # ---------------- Sharpen ----------------
    groups.append({
        "name": "Sharpen", "en": "Sharpen", "paired": False,
        "items": [OP("band-pass"), OP("k-sharpen"), OP("multi-sharpen"),
                  OP("unsharp-mask")],
    })

    # ---------------- Tone ----------------
    groups.append({
        "name": "Tone", "en": "Tone", "paired": False,
        "items": [OP("brightness-contrast"), OP("exposure"), OP("min-mid-max"),
                  OP("shadows-highlights")],
    })

    # ---------------- Tools ----------------
    _tools = [
        ("lb-plugin-export-lut", "导出 3D LUT…", "Export 3D LUT…", "export-lut"),
        ("lb-plugin-tricks-orton", "柔光(UI)…", "Orton glow (UI)…", "tricks"),
        ("lb-plugin-filter-graph", "滤镜栈图…", "Filter Stack…", "filter-graph"),
        ("lb-plugin-tricks-bleach", "漂白(UI)…", "Bleach bypass (UI)…", "tricks"),
        ("lb-plugin-ring-palette", "环形色板…", "Ring palette…", "ring-palette"),
        ("lb-plugin-tricks-poster", "矢量插画(UI)…", "Vector illustration (UI)…", "tricks"),
        ("lb-plugin-tricks-infrared", "红外模拟(UI)…", "Infrared (UI)…", "tricks"),
        ("lb-plugin-tricks-sketch", "线稿提取(UI)…", "Line art (UI)…", "tricks"),
        ("lb-plugin-tricks-faded", "褪色胶片(UI)…", "Faded film (UI)…", "tricks"),
        ("lb-plugin-super-palette", "超级色板…", "Super palette…", "super-palette"),
        ("lb-plugin-gradient-editor", "渐变编辑器…", "Gradient Editor…", "gradient-editor"),
        ("lb-plugin-combo", "组合面板…", "Combo…", "combo"),
    ]
    groups.append({
        "name": "Tools", "en": "Tools", "paired": False,
        "items": [PL(p, z, e, h) for p, z, e, h in _tools],
    })

    groups.sort(key=lambda g: g["name"].lower())
    return groups


_CACHE = None


def tree():
    """构建好的菜单树（首次调用后缓存）。"""
    global _CACHE
    if _CACHE is None:
        _CACHE = _build()
    return _CACHE


def iter_leaves(items=None):
    """DFS 遍历所有叶子节点。"""
    if items is None:
        items = [it for g in tree() for it in g["items"]]
    for it in items:
        k = it["kind"]
        if k in ("op", "plug"):
            yield it
        elif k == "pair":
            for x in it["ui"] + it["op"]:
                yield x
        elif k in ("cat", "details"):
            for x in iter_leaves(it["items"]):
                yield x


def counts(group):
    """返回 (成对子菜单数, 平铺叶子数)；叶子不重复计（pair 里每个 UI/OP 各算一叶）。"""
    n_pair = 0
    fl = [0]

    def walk(items):
        nonlocal n_pair
        for it in items:
            k = it["kind"]
            if k == "pair":
                n_pair += 1
            elif k in ("op", "plug"):
                fl[0] += 1
            elif k in ("cat", "details"):
                walk(it["items"])
    walk(group["items"])
    return n_pair, fl[0]
