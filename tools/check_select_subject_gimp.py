# -*- coding: utf-8 -*-
"""在真 GIMP 里跑「选择主体」的回归（--batch 加载本文件）。

    gimp-console-3.2 -i -d -f --batch-interpreter=python-fu-eval \
        -b "exec(open(r'<repo>/tools/check_select_subject_gimp.py').read())" --quit

AI 那一步用假的 fetch_subject_mask 顶掉，只喂一张已知的蒙版；这里要验的是
**GIMP 那一半**：图层组建在哪、蒙版有没有真的落在像素上、复制层有没有把源层
的蒙版带过来、单主体时是不是原地加蒙版。这些在纯 Python 里测不到。
"""

import os
import sys

import gi
gi.require_version('Gimp', '3.0')
from gi.repository import Gimp, Gegl

ROOT = "C:/Users/Administrator/WorkBuddy/2026-11-10-21-12-59/SuperMrWang"
for cand in (ROOT, os.path.dirname(ROOT), os.path.dirname(os.path.dirname(ROOT))):
    if os.path.exists(os.path.join(cand, "plugin", "select-subject",
                                   "select-subject.py")):
        ROOT = cand
        break
REPO, HERE = ROOT, os.path.join(ROOT, "tools")

sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(REPO, "plugin", "_shared"))

import importlib.util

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
        "select_subject_plugin",
        os.path.join(REPO, "plugin", "select-subject", "select-subject.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


# ---- 造图 / 读像素 ----------------------------------------------------------

def make_image(w=240, h=160, blocks=((20, 20, 90, 140), (140, 40, 220, 120)),
               wrap_group=None):
    """白底 + 两块彩色方块（红 / 绿）；wrap_group 给了就把图层放进同名组。"""
    img = Gimp.Image.new(w, h, Gimp.ImageBaseType.RGB)
    parent = None
    if wrap_group:
        parent = Gimp.GroupLayer.new(img, wrap_group)
        img.insert_layer(parent, None, 0)
    layer = Gimp.Layer.new(img, "photo", w, h, Gimp.ImageType.RGB_IMAGE,
                           100.0, Gimp.LayerMode.NORMAL)
    img.insert_layer(layer, parent, 0)
    data = bytearray(w * h * 3)
    for y in range(h):
        for x in range(w):
            inside = None
            for i, (x0, y0, x1, y1) in enumerate(blocks):
                if x0 <= x < x1 and y0 <= y < y1:
                    inside = i
                    break
            c = (245, 245, 245) if inside is None else (
                (220, 40, 40) if inside == 0 else (30, 170, 70))
            o = (y * w + x) * 3
            data[o:o + 3] = bytes(c)
    layer.get_buffer().set(Gegl.Rectangle.new(0, 0, w, h), "R'G'B' u8",
                           bytes(data))
    layer.get_buffer().flush()
    return img, layer


def make_mask(w, h, blocks, soft_col=None):
    """两/一块 255 的矩形，可选在左边缘加一列 128 的软边。"""
    m = bytearray(w * h)
    for (x0, y0, x1, y1) in blocks:
        for y in range(y0, y1):
            base = y * w
            for x in range(x0, x1):
                m[base + x] = 255
    if soft_col is not None:
        x, y0, y1 = soft_col
        for y in range(y0, y1):
            m[y * w + x] = 128
    return bytes(m)


def mask_at(layer, x, y):
    mask = layer.get_mask()
    if mask is None:
        return -1
    raw = mask.get_buffer().get(Gegl.Rectangle.new(x, y, 1, 1), 1.0,
                                "Y u8", Gegl.AbyssPolicy.NONE)
    return raw[0]


def pixel_at(layer, x, y):
    raw = layer.get_buffer().get(Gegl.Rectangle.new(x, y, 1, 1), 1.0,
                                 "R'G'B' u8", Gegl.AbyssPolicy.NONE)
    return tuple(raw)


def layer_names(container):
    if hasattr(container, "get_children"):
        return [ch.get_name() for ch in container.get_children()]
    return [ch.get_name() for ch in container.get_layers()]


# 组名 / 层名走 gettext，中文界面下是「主体」「主体 1（57%）」。测试从
# 插件模块里取翻译后的名字，别在这里写死英文。
GROUP_NAME = "Subjects"
SUBJ_PREFIX = "Subject"


def find_group(img, name=None):
    name = GROUP_NAME if name is None else name
    for lay in img.get_layers():
        if lay.is_group() and lay.get_name() == name:
            return lay
    return None


def sel_at(img, x, y):
    return img.get_selection().value(img, x, y)


# ---- 主流程 -----------------------------------------------------------------

def main():
    global GROUP_NAME, SUBJ_PREFIX
    mod = load_plugin()
    GROUP_NAME = mod._("Subjects")
    SUBJ_PREFIX = mod._("Subject %d (%d%%)").split("%")[0].strip()
    images = []

    # 用假 AI 顶掉网络那一步：喂一张已知的两主体蒙版
    def fake_fetch(drawable, **kw):
        w = drawable.get_width()
        h = drawable.get_height()
        blocks = ((20, 20, 90, 140), (140, 40, 220, 120))
        return w, h, make_mask(w, h, blocks), {
            "model": "RMBG-2.0", "seconds": 1.5, "foreground": 0.5}

    orig_fetch = mod.fetch_subject_mask
    mod.fetch_subject_mask = fake_fetch

    try:
        # ---- 1. 两个主体 → 组 + 两层 ----
        section("[1] 两个主体：图层组 + 逐层蒙版")
        img, layer = make_image()
        images.append(img)
        before = pixel_at(layer, 50, 80)
        info = mod.select_subjects(img, layer, gap=0, min_area=0.0,
                                   max_subjects=8, feather=0.0)
        check("count = 2", info["count"] == 2, info["count"])
        group = find_group(img)
        check("建了 Subjects 组", group is not None)
        check("组是 PASS_THROUGH",
              group is not None and
              group.get_mode() == Gimp.LayerMode.PASS_THROUGH,
              group.get_mode() if group else None)
        check("组在源图层上面",
              group is not None and img.get_item_position(group) <
              img.get_item_position(layer),
              (img.get_item_position(group) if group else None,
               img.get_item_position(layer)))
        kids = group.get_children() if group else []
        check("组里有 2 层", len(kids) == 2, len(kids))
        check("层名带序号与占比",
              all(k.get_name().startswith(SUBJ_PREFIX) for k in kids),
              layer_names(group))
        check("每层都有蒙版", all(k.get_mask() is not None for k in kids),
              [k.get_mask() is not None for k in kids])
        check("源图层没有被加蒙版", layer.get_mask() is None)
        check("源图层像素没变", pixel_at(layer, 50, 80) == before,
              (before, pixel_at(layer, 50, 80)))

        # 最大的在组里最上面：第 1 层对应左边那块（面积更大）
        top = kids[0]
        check("最大主体在最上面", mask_at(top, 50, 80) > 127,
              mask_at(top, 50, 80))
        check("同一层在另一主体处是透明的", mask_at(top, 180, 80) == 0,
              mask_at(top, 180, 80))
        check("第二层正好相反", mask_at(kids[1], 180, 80) > 127 and
              mask_at(kids[1], 50, 80) == 0,
              (mask_at(kids[1], 180, 80), mask_at(kids[1], 50, 80)))
        check("蒙版外的背景处为 0", mask_at(top, 5, 5) == 0,
              mask_at(top, 5, 5))
        check("复制层的像素与源层一致", pixel_at(top, 50, 80) == before,
              (pixel_at(top, 50, 80), before))
        check("没留选区", Gimp.Selection.is_empty(img))

        # ---- 2. 单主体：原地加蒙版 ----
        section("[2] 单主体：不复制、不建组")
        img2, layer2 = make_image(blocks=((30, 20, 200, 140),))
        images.append(img2)

        def fake_one(drawable, **kw):
            w, h = drawable.get_width(), drawable.get_height()
            return w, h, make_mask(w, h, ((30, 20, 200, 140),),
                                   soft_col=(30, 20, 140)), {
                "model": "RMBG-2.0", "seconds": 1.0}

        mod.fetch_subject_mask = fake_one
        info2 = mod.select_subjects(img2, layer2, gap=0, min_area=0.0,
                                    feather=0.0)
        check("count = 1", info2["count"] == 1, info2["count"])
        check("没有建组", find_group(img2) is None, layer_names(img2))
        check("蒙版加在源层上", layer2.get_mask() is not None)
        check("主体内部不透明", mask_at(layer2, 100, 80) == 255,
              mask_at(layer2, 100, 80))
        check("背景处透明", mask_at(layer2, 5, 5) == 0, mask_at(layer2, 5, 5))
        check("软边 128 保留", mask_at(layer2, 30, 80) == 128,
              mask_at(layer2, 30, 80))

        # ---- 3. 留选区 ----
        section("[3] 留整片主体选区")
        img3, layer3 = make_image()
        images.append(img3)
        mod.fetch_subject_mask = fake_fetch
        mod.select_subjects(img3, layer3, gap=0, min_area=0.0, feather=0.0,
                            keep_selection=True)
        check("选区非空", not Gimp.Selection.is_empty(img3))
        check("主体处被选中", sel_at(img3, 50, 80) > 0.9, sel_at(img3, 50, 80))
        check("背景处没选中", sel_at(img3, 5, 5) < 0.1, sel_at(img3, 5, 5))
        Gimp.Selection.none(img3)

        # ---- 4. 隐藏源层 ----
        section("[4] 隐藏源层")
        img4, layer4 = make_image()
        images.append(img4)
        mod.select_subjects(img4, layer4, gap=0, min_area=0.0, feather=0.0,
                            hide_source=True)
        check("源层被隐藏", layer4.get_visible() is False)
        group4 = find_group(img4)
        check("组仍然可见", group4 is not None and group4.get_visible())

        # ---- 5. 源层本来有蒙版 ----
        section("[5] 源层已有蒙版：先烘进 alpha 再换新蒙版")
        img5, layer5 = make_image()
        images.append(img5)
        img5.select_rectangle(Gimp.ChannelOps.REPLACE, 0, 0, 120, 160)
        m5 = layer5.create_mask(Gimp.AddMaskType.SELECTION)
        layer5.add_mask(m5)
        Gimp.Selection.none(img5)
        check("前置条件：源层有蒙版", layer5.get_mask() is not None)
        info5 = mod.select_subjects(img5, layer5, gap=0, min_area=0.0,
                                    feather=0.0)
        check("多主体路径不炸", info5["count"] == 2, info5["count"])
        kids5 = find_group(img5).get_children()
        check("复制层各自只有一张蒙版",
              all(k.get_mask() is not None for k in kids5),
              [k.get_mask() is not None for k in kids5])
        check("旧蒙版被记进 notes",
              "baked_existing_mask" in (info5.get("notes") or []),
              info5.get("notes"))

        # ---- 6. 源层在别的组里 ----
        section("[6] 源层在组内：新组插进同一个父级")
        img6, layer6 = make_image(wrap_group="Outer")
        images.append(img6)
        outer = layer6.get_parent()
        check("前置条件：源层在组里",
              outer is not None and outer.get_name() == "Outer",
              outer.get_name() if outer else None)
        mod.select_subjects(img6, layer6, gap=0, min_area=0.0, feather=0.0)
        inner = None
        for ch in outer.get_children():
            if ch.is_group() and ch.get_name() == GROUP_NAME:
                inner = ch
        check("新组在 Outer 里面", inner is not None, layer_names(outer))
        check("源层仍在 Outer 里",
              layer6.get_parent() is not None and
              layer6.get_parent().get_name() == "Outer",
              layer6.get_parent().get_name() if layer6.get_parent() else None)

        # ---- 7. 蒙版尺寸与画布不同（AI 缩略图） ----
        section("[7] 蒙版小于画布：靠 GIMP 缩放")
        img7, layer7 = make_image(240, 160)
        images.append(img7)

        def fake_small(drawable, **kw):
            w, h = 120, 80
            return w, h, make_mask(w, h, ((10, 10, 45, 70), (70, 20, 110, 60))), {
                "model": "RMBG-2.0", "seconds": 1.0}

        mod.fetch_subject_mask = fake_small
        info7 = mod.select_subjects(img7, layer7, gap=0, min_area=0.0,
                                    feather=0.0)
        check("仍拆出 2 个", info7["count"] == 2, info7["count"])
        kids7 = find_group(img7).get_children()
        check("蒙版缩放到画布尺寸",
              all(k.get_mask().get_width() == 240 for k in kids7),
              [k.get_mask().get_width() for k in kids7])
        check("缩放后主体位置正确", mask_at(kids7[0], 55, 80) > 200,
              mask_at(kids7[0], 55, 80))

        # ---- 8. run() 的参数传递 ----
        section("[8] run()：参数名与返回状态")
        mod.fetch_subject_mask = fake_fetch
        seen = []
        orig_sel = mod.select_subjects

        def fake_sel(image, drawable, **kw):
            seen.append(kw)
            return {"count": 2, "group": "Subjects", "seconds": 0.5,
                    "layers": [], "shares": [0.6, 0.4], "areas": [1, 1],
                    "boxes": [], "notes": []}

        mod.select_subjects = fake_sel

        class _FakeProc(object):
            def __init__(self, name):
                self._name = name

            def get_name(self):
                return self._name

            def new_return_values(self, status, err):
                return (status, err)

        class _FakeCfg(object):
            def __init__(self, d):
                self._d = d

            def get_property(self, key):
                return self._d.get(key)

        img8, layer8 = make_image()
        images.append(img8)
        st, _err = mod.SelectSubjectPlugin.run(
            object(), _FakeProc(mod.PROC), Gimp.RunMode.NONINTERACTIVE,
            img8, [layer8],
            _FakeCfg({"model": "RMBG-2.0", "resolution": 1024,
                      "sensitivity": 1.0, "refine": True, "gap": 4,
                      "min-area": 1.5, "max-subjects": 3, "feather": 2.0,
                      "hide-source": True, "keep-selection": True,
                      "mode": mod.MODE_AUTO, "margin": 0.0}), None)
        check("run() 返回 SUCCESS", st == Gimp.PDBStatusType.SUCCESS, st)
        check("run() 把 gap 递下去",
              seen and seen[0].get("gap") == 4, seen[:1])
        check("run() 把 max_subjects 递下去",
              seen and seen[0].get("max_subjects") == 3, seen[:1])
        check("run() 把 hide_source 递下去",
              seen and seen[0].get("hide_source") is True, seen[:1])
        check("run() 把 keep_selection 递下去",
              seen and seen[0].get("keep_selection") is True, seen[:1])
        check("run() 默认走自动拆分",
              seen and seen[0].get("mode") == mod.MODE_AUTO, seen[:1])
        mod.select_subjects = orig_sel

        # 百分比参数要除 100 再递下去
        seen[:] = []
        mod.select_subjects = fake_sel
        mod.SelectSubjectPlugin.run(
            object(), _FakeProc(mod.PROC), Gimp.RunMode.NONINTERACTIVE,
            img8, [layer8],
            _FakeCfg({"model": "RMBG-2.0", "resolution": 1024,
                      "sensitivity": 1.0, "refine": True, "gap": 2,
                      "min-area": 1.5, "max-subjects": 3, "feather": 2.0,
                      "hide-source": False, "keep-selection": False,
                      "mode": mod.MODE_SELECTION, "margin": 5.0}), None)
        check("run() 把 margin 的百分数换成比例",
              seen and abs(seen[0].get("margin", 0) - 0.05) < 1e-9, seen[:1])
        check("run() 把 mode 递下去",
              seen and seen[0].get("mode") == mod.MODE_SELECTION, seen[:1])
        mod.select_subjects = orig_sel

        # ---- 10. 按选区取主体 ----
        section("[10] 按选区取主体：只切选区里那一个")
        img10, layer10 = make_image()
        images.append(img10)
        before10 = pixel_at(layer10, 50, 80)
        # 只圈左边那块（红），右边（绿）在选区外
        img10.select_rectangle(Gimp.ChannelOps.REPLACE, 10, 10, 90, 140)
        info10 = mod.select_subjects(img10, layer10, mode=mod.MODE_SELECTION,
                                     feather=0.0)
        check("count = 1", info10["count"] == 1, info10["count"])
        check("层名是「选区」那一个",
              info10["layers"] and
              info10["layers"][0] == mod._("Subject (selection)"),
              info10["layers"])
        new10 = None
        for lay in img10.get_layers():
            if lay is not layer10:
                new10 = lay
        check("多出一层，源层还在", new10 is not None and
              layer10 in img10.get_layers())
        check("源层没被加蒙版", layer10.get_mask() is None)
        check("源层像素没动", pixel_at(layer10, 50, 80) == before10,
              (before10, pixel_at(layer10, 50, 80)))
        check("源层仍然可见", layer10.get_visible())
        if new10 is not None:
            check("选区内的主体在蒙版里", mask_at(new10, 50, 80) > 127,
                  mask_at(new10, 50, 80))
            check("选区外的另一块不在蒙版里", mask_at(new10, 180, 80) == 0,
                  mask_at(new10, 180, 80))
            check("蒙版是画布尺寸",
                  new10.get_mask().get_width() == 240 and
                  new10.get_mask().get_height() == 160,
                  (new10.get_mask().get_width(),
                   new10.get_mask().get_height()))
        check("跑完选区被清掉", not mod.mask_io.has_selection(img10))

        # 没有选区：给出人话错误，而不是默默跑成自动模式
        img10b, layer10b = make_image()
        images.append(img10b)
        try:
            mod.select_subjects(img10b, layer10b, mode=mod.MODE_SELECTION)
            check("没选区时报错", False, "没有抛")
        except RuntimeError as exc:
            check("没选区时报错", "select" in str(exc).lower(), str(exc)[:70])

        # margin：选区只圈住左块的一部分，外扩后能多拿回来
        img10c, layer10c = make_image()
        images.append(img10c)
        img10c.select_rectangle(Gimp.ChannelOps.REPLACE, 30, 30, 40, 60)
        tight = mod.select_subjects(img10c, layer10c, mode=mod.MODE_SELECTION,
                                    feather=0.0)
        img10d, layer10d = make_image()
        images.append(img10d)
        img10d.select_rectangle(Gimp.ChannelOps.REPLACE, 30, 30, 40, 60)
        loose = mod.select_subjects(img10d, layer10d, mode=mod.MODE_SELECTION,
                                    feather=0.0, margin=0.20)
        check("margin 外扩后拿到的更多",
              loose["areas"][0] > tight["areas"][0],
              (tight["areas"], loose["areas"]))

        # 源层在组里：新层要插进同一个组
        img10e, layer10e = make_image(wrap_group="Outer")
        images.append(img10e)
        outer = layer10e.get_parent()
        img10e.select_rectangle(Gimp.ChannelOps.REPLACE, 10, 10, 90, 140)
        mod.select_subjects(img10e, layer10e, mode=mod.MODE_SELECTION,
                            feather=0.0)
        in_outer = [lay for lay in outer.get_children() if lay is not layer10e]
        check("新层插在源层所在的组里", len(in_outer) == 1,
              [l.get_name() for l in outer.get_children()])
        check("新层在源层上面",
              in_outer and img10e.get_item_position(in_outer[0]) <
              img10e.get_item_position(layer10e))

        # 源层本来就有蒙版：先烘进 alpha，再加新蒙版
        img10f, layer10f = make_image()
        images.append(img10f)
        img10f.select_rectangle(Gimp.ChannelOps.REPLACE, 0, 0, 240, 160)
        m0 = layer10f.create_mask(Gimp.AddMaskType.SELECTION)
        layer10f.add_mask(m0)
        Gimp.Selection.none(img10f)
        img10f.select_rectangle(Gimp.ChannelOps.REPLACE, 10, 10, 90, 140)
        info10f = mod.select_subjects(img10f, layer10f,
                                      mode=mod.MODE_SELECTION, feather=0.0)
        new10f = None
        for lay in img10f.get_layers():
            if lay is not layer10f:
                new10f = lay
        check("源层有蒙版也能跑", info10f["count"] == 1)
        check("新层带上了自己的蒙版",
              new10f is not None and new10f.get_mask() is not None)
        check("源层原来的蒙版还在", layer10f.get_mask() is not None)

        # ---- 11. 图层组拒绝 ----
        section("[9] 传组图层：给出人话错误")
        img9, layer9 = make_image()
        images.append(img9)
        grp9 = Gimp.GroupLayer.new(img9, "Empty group")
        img9.insert_layer(grp9, None, 0)
        try:
            mod.select_subjects(img9, grp9)
            check("组图层会报错", False, "没有抛")
        except RuntimeError as exc:
            check("组图层会报错", "group" in str(exc).lower(), str(exc)[:60])

    finally:
        mod.fetch_subject_mask = orig_fetch
        for im in images:
            try:
                im.delete()
            except Exception:
                pass

    print("\n" + ("全部通过（%d 条断言）" % PASS if not FAIL
                  else "失败 %d / %d：%s"
                  % (len(FAIL), PASS + len(FAIL), ", ".join(FAIL))))


main()
