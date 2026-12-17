# -*- coding: utf-8 -*-
"""检查每个算子的「菜单三件套」是否齐：id、gimp:menu-path、gimp:menu-label。

背景（2026-11-20）：锐化 / 杂色四个算子写完后只注册了 GEGL 名字，漏了
`gimp:menu-path`，于是 GIMP 的 Filters 菜单里根本看不见它们 —— 但 `gegl --info`
照样能查到、命令行照照样能跑，自检脚本全绿，所以一直没被发现。
这里把「看得见」这件事也变成一条可测的断言。

判据：
  · 每个 ops/<dir>/<dir>.c 的 class_init 里必须有 gimp:menu-path；
  · 路径必须落在 <Image>/SuperMrWang/<组> 上，且组名与 set_menu_group.GROUPS 一致
    （否则站点分组和实际菜单会漂）；
  · gimp:menu-label 必须存在（GIMP 3 拿它当菜单项文字）；
  · 成对子菜单：带 Python 界面的工具，界面插件与它驱动的算子必须落在同一个
    <组>/<工具名> 子菜单里（打开就是一对），C 侧 SUBMENU 与插件侧
    add_menu_path / SPEC['menu_dir'] / CURVE_MENU 必须一致（配对表 PAIRS）。
"""
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import set_menu_group as SMG  # noqa: E402

OPS = os.path.join(ROOT, "ops")
PLUGIN = os.path.join(ROOT, "plugin")

MENU = re.compile(r'"gimp:menu-path"\s*,\s*"([^"]+)"')
LABEL = re.compile(r'"gimp:menu-label"\s*,\s*_?\("([^"]+)"')
NAME = re.compile(r'"name"\s*,\s*"([^"]+)"')

# 成对子菜单表：submenu -> (算子目录列表, 插件列表)
# 插件项：(相对仓库根的源码路径, 形式, 是否也要挂 Layers)
#   explicit  源码里直接写着 add_menu_path("<Image>/SuperMrWang/<submenu>")
#   levels    各分量色阶插件只交 SPEC['menu_dir']，路径由 _shared/levels_ui.py 拼
#   curves:X  plugin/curves/curves.py 按空间查 CURVE_MENU[space]
PAIRS = [
    ("Levels/Levels", ["levels"], [("plugin/levels/levels.py", "explicit", True)]),
    ("Levels/LAB Levels", ["lab-levels"],
     [("plugin/levels-lab/levels-lab.py", "levels", True)]),
    ("Levels/LCH Levels", ["lch-levels"],
     [("plugin/levels-lch/levels-lch.py", "levels", True)]),
    ("Levels/HSL Levels", ["hsl-levels"],
     [("plugin/levels-hsl/levels-hsl.py", "levels", True)]),
    ("Levels/HSB Levels", ["hsb-levels"],
     [("plugin/levels-hsb/levels-hsb.py", "levels", True)]),
    ("Levels/HSI Levels", ["hsi-levels"],
     [("plugin/levels-hsi/levels-hsi.py", "levels", True)]),
    ("Levels/HSY Levels", ["hsy-levels"],
     [("plugin/levels-hsy/levels-hsy.py", "levels", True)]),
    ("Levels/CMYK Levels", ["cmyk-levels"],
     [("plugin/levels-cmyk/levels-cmyk.py", "levels", True)]),
    ("Curves/Lab/LAB Curves", ["lab-curves"],
     [("plugin/curves/curves.py", "curves:lab", False)]),
    ("Curves/LCh/LCh Curves", ["lch-curves"],
     [("plugin/curves/curves.py", "curves:lch", False)]),
    ("Curves/LCh/LCh Pull", ["lch-pull"],
     [("plugin/curves/curves.py", "curves:lchpull", False)]),
    ("Curves/HSV/HSV Curves", ["hsv-curves"],
     [("plugin/curves/curves.py", "curves:hsv", False)]),
    ("Curves/CMYK/CMYK Curves", ["cmyk-curves"],
     [("plugin/curves/curves.py", "curves:cmyk", False)]),
    ("Curves/Lab/Lab Split Curves", ["lab-dual", "lab-compose"],
     [("plugin/curves/lab/lab-split-curves/lab-split-curves.py", "explicit", True)]),
    ("Curves/LCh/LCh Split Curves", ["lch-dual", "lch-compose"],
     [("plugin/curves/lch/lch-split-curves/lch-split-curves.py", "explicit", True)]),
    ("Curves/HSV/HSV Split Curves", ["hsv-dual", "hsv-compose"],
     [("plugin/curves/hsv/hsv-split-curves/hsv-split-curves.py", "explicit", True)]),
    ("Curves/HSL/HSL Split Curves", ["hsl-dual", "hsl-compose"],
     [("plugin/curves/hsl/hsl-split-curves/hsl-split-curves.py", "explicit", True)]),
    ("Curves/HSY/HSY Split Curves", ["hsy-dual", "hsy-compose"],
     [("plugin/curves/hsy/hsy-split-curves/hsy-split-curves.py", "explicit", True)]),
    ("Curves/HSI/HSI Split Curves", ["hsi-dual", "hsi-compose"],
     [("plugin/curves/hsi/hsi-split-curves/hsi-split-curves.py", "explicit", True)]),
    ("Color/Hue/Hue-Saturation", ["hue-saturation"],
     [("plugin/hue-saturation/hue-saturation.py", "explicit", False)]),
    ("Color/Grade/Color Grading", ["color-grading"],
     [("plugin/split-tone/split-tone.py", "explicit", True)]),
    ("Color/Look/Black & White", ["rgb-domain-grayscale"],
     [("plugin/black-white/black-white.py", "explicit", True)]),
    ("Color/Look/Clarity & Dehaze", ["clarity-dehaze"],
     [("plugin/clarity-dehaze/clarity-dehaze.py", "explicit", True)]),
    ("Color/Look/CMYK Primary", ["cmyk-primary-correction"],
     [("plugin/cmyk-primary-correction/cmyk-primary-correction.py", "explicit", False)]),
    ("Color/Look/Channel Mixer", ["channel-mixer-plus"],
     [("plugin/channel-mixer/channel-mixer.py", "explicit", True)]),
    ("Color/Look/Photo Filter", ["xyz-multiply"],
     [("plugin/photo-filter/photo-filter.py", "explicit", True)]),
    ("Blend/Apply Image", ["apply-image"],
     [("plugin/blend/blend.py", "explicit", False)]),
    ("Blend/Calculations", ["calculations"],
     [("plugin/blend/blend.py", "explicit", False)]),
    ("Mask/Alpha Curves", ["channel-range-to-alpha"],
     [("plugin/alpha-curves/alpha-curves.py", "explicit", True)]),
    ("Mask/Color Range", ["color-mask-select"],
     [("plugin/color-range/color-range.py", "explicit", True)]),
    ("Mask/Max-Min", ["max-min"], [("plugin/max-min/max-min.py", "explicit", True)]),
    ("Distort/Puppet Warp", ["puppet-warp"],
     [("plugin/puppet-warp/puppet-warp.py", "explicit", False)]),
    ("Distort/Mesh Warp", ["mesh-warp"],
     [("plugin/mesh-warp/mesh-warp.py", "explicit", False)]),
    ("Distort/Lens Correction", ["lens-correction"],
     [("plugin/lens-correction/lens-correction.py", "explicit", True)]),
    ("Layer/Layer Style", ["layer-style"],
     [("plugin/layer-style/layer-style.py", "explicit", False)]),
]

# 已配对工具不该继续写的旧扁平路径
STALE = {
    "plugin/black-white/black-white.py": "Color/Look",
    "plugin/channel-mixer/channel-mixer.py": "Color/Look",
    "plugin/clarity-dehaze/clarity-dehaze.py": "Color/Look",
    "plugin/photo-filter/photo-filter.py": "Color/Look",
    "plugin/cmyk-primary-correction/cmyk-primary-correction.py": "Color/Look",
    "plugin/hue-saturation/hue-saturation.py": "Color/Hue",
    "plugin/lens-correction/lens-correction.py": "Distort",
    "plugin/mesh-warp/mesh-warp.py": "Distort",
    "plugin/puppet-warp/puppet-warp.py": "Distort",
    "plugin/layer-style/layer-style.py": "Layer",
    "plugin/alpha-curves/alpha-curves.py": "Mask",
    "plugin/color-range/color-range.py": "Mask",
    "plugin/max-min/max-min.py": "Mask",
    "plugin/split-tone/split-tone.py": "Color/Grade",
    "plugin/levels/levels.py": "Color/Grade",
}


def check_pairs():
    """成对子菜单：算子 C 侧路径 = SUBMENU 声明；插件侧路径同步且与之一致。"""
    bad, ok = [], 0
    cache = {}

    def src_of(rel):
        if rel not in cache:
            with open(os.path.join(ROOT, rel), encoding="utf-8") as f:
                cache[rel] = f.read()
        return cache[rel]

    lsrc = src_of("plugin/_shared/levels_ui.py")
    for sub, ops, plugins in PAIRS:
        problems = []
        entries = len(ops) + len(plugins)
        if entries < 2:
            problems.append("子菜单里不足两项（%d）" % entries)
        if "/" not in sub:
            problems.append("不是「组/工具名」的两级子菜单")
        for d in ops:
            got = SMG.menu_group(d)
            if got != sub:
                problems.append("算子 %s 的 SUBMENU 是 %s，配对应为 %s" % (d, got, sub))
        for rel, form, layers in plugins:
            src = src_of(rel)
            img = "<Image>/SuperMrWang/%s" % sub
            lay = "<Layers>/SuperMrWang/%s" % sub
            if form == "explicit":
                hit = img in src and (not layers or lay in src)
            elif form == "levels":
                hit = ("'menu_dir': '%s'" % sub) in src and "+ spec['menu_dir']" in lsrc
            elif form.startswith("curves:"):
                space = form.split(":", 1)[1]
                hit = ("'%s': '%s'" % (space, sub)) in src
            else:
                hit = False
            if not hit:
                problems.append("插件 %s 未挂到 %s" % (rel, sub))
        if problems:
            bad.append((sub, problems))
        else:
            ok += 1

    stale = []
    for rel, old in STALE.items():
        src = src_of(rel)
        for root in ("Image", "Layers"):
            if 'add_menu_path("<%s>/SuperMrWang/%s")' % (root, old) in src:
                stale.append("%s 仍挂 <%s>/SuperMrWang/%s" % (rel, root, old))

    for sub, problems in bad:
        print("FAIL pair %-32s %s" % (sub, "；".join(problems)))
    for s in stale:
        print("FAIL stale %s" % s)
    print("%d 对成对子菜单一致，%d 个有问题%s"
          % (ok, len(bad), ("；旧路径残留 %d" % len(stale)) if stale else ""))
    return ok, len(bad) + len(stale)


def main():
    bad, ok = [], 0
    for d in sorted(os.listdir(OPS)):
        p = os.path.join(OPS, d)
        if not os.path.isdir(p):
            continue
        cs = [f for f in sorted(os.listdir(p)) if f.endswith(".c")]
        if not cs:
            continue
        src = open(os.path.join(p, cs[0]), encoding="utf-8", errors="replace").read()
        # class_init 里的键值集中在一处；GEGL_PROPERTIES 段里不会有 menu-path
        op_id = NAME.search(src)
        menu = MENU.search(src)
        label = LABEL.search(src)
        want = SMG.menu_group(d)

        problems = []
        if not op_id:
            problems.append("没有 name 键")
        if not menu:
            problems.append("没有 gimp:menu-path")
        if not label:
            problems.append("没有 gimp:menu-label")
        if menu and want:
            expect = "<Image>/SuperMrWang/%s" % want
            if menu.group(1) != expect:
                problems.append("菜单路径 %s，分组表要求 %s" % (menu.group(1), expect))
        if want is None and menu:
            problems.append("不在 set_menu_group.GROUPS 里，站点会兜底塞进 Blend")

        if problems:
            bad.append((d, op_id.group(1) if op_id else "?", problems))
        else:
            ok += 1

    for d, op_id, problems in bad:
        print("FAIL %-24s %-22s %s" % (d, op_id, "；".join(problems)))
    print("\n%d 个算子菜单齐全，%d 个有问题" % (ok, len(bad)))
    _n_pairs, n_pair_bad = check_pairs()
    return 1 if (bad or n_pair_bad) else 0


if __name__ == "__main__":
    sys.exit(main())
