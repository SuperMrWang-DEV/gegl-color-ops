#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""图层样式预设库回归（纯 Python，不需要 GIMP / numpy）。

跑法：python tools/check_style_presets.py

验的是 plugin/_shared/style_presets.py 的契约：
  · 预设表结构合法：key 唯一、分类合法、效果/参数键都对得上 LS.SPECS；
  · 每个预设至少开一个效果，点下去看得到东西；
  · 套用预设不会残留上一个样式的效果（全关起步）；
  · 套用时保住一份全新的 dict，不改动传入的 base；
  · 分类覆盖三类（basic/classic/effect），照 PS Styles 面板组织；
  · 用户样式的目录/文件名净化、保存→读取往返、坏文件跳过；
  · 精品映射：Beaver 的 chamfer/long-shadow/neon/glass 都有对应预设。
"""

import json
import os
import shutil
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "plugin", "_shared"))

import layer_style as LS                                    # noqa: E402
import style_presets as SP                                   # noqa: E402

PASS = 0
FAIL = []


def ok(label, cond, detail=None):
    global PASS
    if cond:
        PASS += 1
        print("  ok   %s" % label)
    else:
        FAIL.append(label)
        print("  FAIL %s%s" % (label, (" — %s" % detail) if detail else ""))


print("=" * 62)
print("图层样式预设库")
print("=" * 62)

# ---- 结构 ------------------------------------------------------------------
print("\n[结构]")
ok("validate() 无问题", SP.validate() == [], SP.validate())
keys = SP.preset_keys()
ok("预设至少 12 个", len(keys) >= 12, len(keys))
ok("key 全部唯一", len(keys) == len(set(keys)))
cats = set(c[0] for c in SP.CATEGORIES)
ok("分类覆盖 basic/classic/effect",
   cats == {"basic", "classic", "effect"}, cats)
for c in cats:
    ks = SP.preset_keys(c)
    ok("分类 %s 至少一个预设" % c, len(ks) >= 1, ks)
for k in keys:
    info = SP.preset_info(k)
    ok("%s 有 info 且三类齐全" % k,
       info is not None and len(info) == 3 and all(info), info)
ok("未知 key 的 info 为空", SP.preset_info("__no_such__") is None)
ok("未知 key 给出全关样式",
   not LS.enabled_effects(SP.preset_style("__no_such__")))

# ---- 套用语义 ---------------------------------------------------------------
print("\n[套用语义]")
for k in keys:
    st = SP.preset_style(k)
    enabled = LS.enabled_effects(st)
    ok("%s 至少开一个效果" % k, len(enabled) >= 1, enabled)
    # 所有参数都在合法范围：用 pretty→read 往返，不应产生警告
    code = LS.pretty_style(st)
    st2, warns = LS.read_style_code(code)
    ok("%s style code 往返无警告" % k, not warns, warns[:3])
    ok("%s 往返后效果集合不变" % k,
       LS.enabled_effects(st2) == enabled,
       (LS.enabled_effects(st2), enabled))

# 残留：先给 base 开一堆效果，套用只点名一个的预设，别的效果要关掉
base = LS.default_style()
for name in LS.EFFECT_ORDER:
    base["effects"][name]["enabled"] = True
applied = SP.preset_style("stroke-outline", base)
ok("套用预设关掉未点名的效果",
   LS.enabled_effects(applied) == ["stroke"],
   LS.enabled_effects(applied))
ok("套用预设不改动传入的 base",
   all(base["effects"][n]["enabled"] for n in LS.EFFECT_ORDER))
ok("套用预设返回独立 dict", applied is not base)
ok("base 里 effects 的 dict 身份不被换掉",
   set(base["effects"]) == set(LS.default_style()["effects"]))

# 颜色/数值确实写进去了
st = SP.preset_style("neon")
ok("neon 开了内发光 + 外发光",
   st["effects"]["inner-glow"]["enabled"] and
   st["effects"]["outer-glow"]["enabled"])
ok("neon 发光色是青蓝",
   st["effects"]["inner-glow"]["color"] == (0.2, 0.9, 1.0))
st = SP.preset_style("long-shadow")
ok("long-shadow 的 distance 是 40",
   st["effects"]["drop-shadow"]["distance"] == 40)
ok("long-shadow 不勾全局光",
   not st["effects"]["drop-shadow"]["use_global"])

# ---- Beaver 精品映射 --------------------------------------------------------
print("\n[Beaver 精品映射]")
for k in ("chamfer-bevel", "pillow-emboss", "long-shadow", "neon",
          "glass", "metal", "engraved"):
    ok("Beaver 精品有对应预设 %s" % k, k in keys)

# ---- Web 按钮预设 -----------------------------------------------------------
print("\n[Web 按钮预设]")
ok("web-button 在 classic 组",
   SP.preset_info("web-button") is not None and
   SP.preset_info("web-button")[0] == "classic")
wb = SP.preset_style("web-button")
wb_on = LS.enabled_effects(wb)
for eff in ("color-overlay", "gradient-overlay", "bevel",
            "inner-shadow", "stroke", "drop-shadow"):
    ok("web-button 开了 %s" % eff, eff in wb_on, wb_on)
ok("web-button 斜面高光朝上",
   wb["effects"]["bevel"]["style"] == "inner" and
   wb["effects"]["bevel"]["direction"] == "up")
ok("web-button 有垂直渐变光泽",
   wb["effects"]["gradient-overlay"]["angle"] == 90 and
   wb["effects"]["gradient-overlay"]["mode"] == "softlight")
ok("web-button 描边在内侧",
   wb["effects"]["stroke"]["position"] == "inside")

# ---- 用户样式本地存储 -------------------------------------------------------
print("\n[用户样式存储]")
tmp = tempfile.mkdtemp(prefix="ls-presets-")
old = os.environ.get("LB_STYLE_PRESETS_DIR")
os.environ["LB_STYLE_PRESETS_DIR"] = tmp
try:
    ok("user_dir 读环境变量", SP.user_dir() == tmp)
    ok("空目录返回空列表", SP.list_user_presets() == [])
    st = SP.preset_style("glass")
    path = SP.save_user_preset("我的玻璃", st)
    ok("保存生成 json 文件", os.path.isfile(path), path)
    ok("文件名净化后仍可读",
       os.path.basename(path) == "我的玻璃.json", os.path.basename(path))
    loaded = SP.list_user_presets()
    ok("读回一条", len(loaded) == 1, loaded)
    ok("读回名字正确", loaded[0][0] == "我的玻璃", loaded[0][0])
    ok("读回样式效果集合一致",
       LS.enabled_effects(loaded[0][1]) == LS.enabled_effects(st))
    # 路径分隔符被净化
    p2 = SP.save_user_preset("a/b:c", st)
    ok("路径分隔符被净化", "/" not in os.path.basename(p2) and
       ":" not in os.path.basename(p2), os.path.basename(p2))
    # 坏文件跳过
    with open(os.path.join(tmp, "broken.json"), "w") as fh:
        fh.write("{not json")
    ok("坏 json 被跳过", len(SP.list_user_presets()) == 2,
       SP.list_user_presets())
    # 无 style 字段的旧格式也能读
    with open(os.path.join(tmp, "legacy.json"), "w") as fh:
        json.dump({"name": "legacy", "effects": st["effects"]}, fh)
    ok("旧格式（无 style 包裹）可读",
       any(n == "legacy" for n, _ in SP.list_user_presets()))
finally:
    if old is None:
        os.environ.pop("LB_STYLE_PRESETS_DIR", None)
    else:
        os.environ["LB_STYLE_PRESETS_DIR"] = old
    shutil.rmtree(tmp, ignore_errors=True)

print("\n" + "=" * 62)
if FAIL:
    print("失败 %d 项 / 通过 %d 项" % (len(FAIL), PASS))
    for f in FAIL:
        print("  - %s" % f)
    sys.exit(1)
else:
    print("N/M 通过：%d/%d 通过" % (PASS, PASS))
