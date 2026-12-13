#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""图层样式预设库 —— 一组精选样式的纯数据与纯函数。

设计要点：
  · 不 import gi / numpy：能在系统 Python 下单测，也能进 GEGL 打包扫描。
  · 每个预设是「补丁」而不是完整 style：只写它要改的效果与参数，其余沿用
    当前样式（和 PS 的「样式只改它勾选的效果」一致）。套用时先拿一份全关的
    底，再 adopt，避免上个样式的效果残留。
  · 预设分三类，照 PS Styles 面板的组织方式：
      basic  基础    —— 投影/内阴影/描边/叠加这类单一效果
      classic 经典   —— Beaver 精品里和 PS 重合的组合（bevel/glow/长投影/霓虹）
      effect 特效    —— PS 没有、Beaver 出彩的（玻璃/压印/金属）

  套用流程（在 layer-style 对话框里）：
      base = LS.default_style()
      全部 enabled=False
      LS.adopt_style(base, preset_style(key))     # 或合并当前
      再 sync_widgets() + render()

本文件与 layer_style.py 共用一个契约：效果名见 LS.EFFECT_ORDER，参数键见
LS.SPECS[name]；这里刻意用字符串写键，好处是预设表本身可读、可手改。
"""

import os

# 分类顺序 = 面板里分组顺序，照 PS Styles 面板
CATEGORIES = (
    ("basic", "Basic"),
    ("classic", "Classic"),
    ("effect", "Effects"),
)

# 每个预设：(key, 分类, 显示名(英文 msgid 由调用方翻译), 一句话说明,
#           效果补丁 dict)
# 颜色是 0–1 的 (r,g,b)。角度是 PS 约定（0 右、逆时针为正）。
PRESETS = (
    # ---- Basic -------------------------------------------------------------
    ("soft-drop", "basic", "Soft drop shadow",
     "Large soft black shadow — the everyday baseline.",
     {"drop-shadow": {
         "enabled": True, "color": (0, 0, 0), "opacity": 45,
         "distance": 8, "spread": 0, "size": 18, "contour": "linear",
         "knockout": "none"}}),

    ("hard-drop", "basic", "Hard drop shadow",
     "Tight dark shadow for crisp UI and sticker looks.",
     {"drop-shadow": {
         "enabled": True, "color": (0, 0, 0), "opacity": 70,
         "distance": 6, "spread": 12, "size": 2, "contour": "linear"}}),

    ("inner-bevel", "basic", "Inner bevel",
     "Classic raised inner bevel — the Beaver bump bevel look.",
     {"bevel": {
         "enabled": True, "style": "inner", "method": "smooth",
         "depth": 120, "direction": "up", "size": 6, "soften": 0,
         "highlight_color": (1, 1, 1), "highlight_opacity": 85,
         "shadow_color": (0, 0, 0), "shadow_opacity": 70}}),

    ("stroke-outline", "basic", "Outline",
     "Simple outside stroke — PS Stroke with a hard edge.",
     {"stroke": {
         "enabled": True, "size": 3, "position": "outside",
         "fill": "color", "color": (0, 0, 0), "opacity": 100,
         "mode": "normal"}}),

    ("color-fill", "basic", "Color overlay",
     "Solid color over the shape, alpha untouched.",
     {"color-overlay": {
         "enabled": True, "color": (0.85, 0.2, 0.2),
         "opacity": 100, "mode": "normal"}}),

    # ---- Classic（Beaver 精品 ∩ PS）---------------------------------------
    ("chamfer-bevel", "classic", "Chamfer bevel",
     "Sharp chiseled bevel — Beaver's chamfer / PS chisel hard.",
     {"bevel": {
         "enabled": True, "style": "inner", "method": "chisel-hard",
         "depth": 150, "direction": "up", "size": 8, "soften": 0,
         "highlight_mode": "screen", "highlight_color": (1, 1, 1),
         "highlight_opacity": 100, "shadow_mode": "multiply",
         "shadow_color": (0, 0, 0), "shadow_opacity": 90}}),

    ("pillow-emboss", "classic", "Pillow emboss",
     "Pressed-in look — Beaver ring bevel / PS pillow emboss.",
     {"bevel": {
         "enabled": True, "style": "pillow", "method": "smooth",
         "depth": 130, "direction": "up", "size": 9, "soften": 1,
         "highlight_opacity": 80, "shadow_opacity": 75},
      "drop-shadow": {
          "enabled": True, "color": (0, 0, 0), "opacity": 35,
          "distance": 5, "size": 10}}),

    ("long-shadow", "classic", "Long shadow",
     "Beaver Extrusion long shadow — stacked tight offset shadows.",
     {"drop-shadow": {
         "enabled": True, "color": (0, 0, 0), "opacity": 55,
         "angle": 45, "use_global": False, "distance": 40,
         "spread": 30, "size": 0, "contour": "linear"},
      "stroke": {
          "enabled": True, "size": 2, "position": "outside",
          "fill": "color", "color": (1, 1, 1), "opacity": 60}}),

    ("neon", "classic", "Neon",
     "Beaver Neon border — bright inner glow over a dark fill.",
     {"color-overlay": {
         "enabled": True, "color": (0.04, 0.03, 0.08),
         "opacity": 100, "mode": "normal"},
      "inner-glow": {
          "enabled": True, "color": (0.2, 0.9, 1.0), "opacity": 100,
          "method": "softer", "source": "edge", "choke": 15,
          "size": 12, "range": 60, "contour": "gauss"},
      "outer-glow": {
          "enabled": True, "color": (0.2, 0.8, 1.0), "opacity": 90,
          "spread": 20, "size": 16, "range": 70, "contour": "gauss"}}),

    ("soft-glow", "classic", "Soft glow",
     "Warm wide outer glow — Beaver double glow, one layer.",
     {"outer-glow": {
         "enabled": True, "color": (1.0, 0.86, 0.4), "opacity": 75,
         "spread": 10, "size": 24, "range": 60, "contour": "gauss"},
      "color-overlay": {
         "enabled": True, "color": (1.0, 0.98, 0.85),
         "opacity": 60, "mode": "normal"}}),

    ("satin-silk", "classic", "Satin silk",
     "PS Satin sheen — soft mirrored highlight across the shape.",
     {"satin": {
         "enabled": True, "color": (1, 1, 1), "opacity": 55,
         "angle": 19, "distance": 14, "size": 18, "invert": False,
         "mode": "overlay"},
      "gradient-overlay": {
          "enabled": True, "opacity": 60, "style": "linear",
          "angle": 90, "scale": 100, "reverse": False}}),

    ("web-button", "classic", "Web button",
     "Glossy raised button — gradient sheen, inner bevel, rim and a soft drop shadow.",
     {"color-overlay": {
         "enabled": True, "color": (0.16, 0.42, 0.72),
         "opacity": 100, "mode": "normal"},
      "gradient-overlay": {
          "enabled": True, "opacity": 55, "style": "linear",
          "angle": 90, "scale": 100, "reverse": False, "mode": "softlight"},
      "bevel": {
          "enabled": True, "style": "inner", "method": "smooth",
          "depth": 100, "direction": "up", "size": 5, "soften": 1,
          "highlight_color": (1, 1, 1), "highlight_opacity": 90,
          "shadow_color": (0, 0, 0), "shadow_opacity": 45},
      "inner-shadow": {
          "enabled": True, "color": (0.05, 0.18, 0.38), "opacity": 40,
          "angle": 90, "use_global": False, "distance": 2,
          "choke": 0, "size": 3},
      "stroke": {
          "enabled": True, "size": 1.5, "position": "inside",
          "fill": "color", "color": (0.07, 0.2, 0.4), "opacity": 100,
          "mode": "normal"},
      "drop-shadow": {
          "enabled": True, "color": (0, 0, 0), "opacity": 40,
          "angle": 90, "use_global": False, "distance": 3,
          "spread": 0, "size": 5, "contour": "linear"}}),

    # ---- Effects（PS 没有，Beaver 出彩）-----------------------------------
    ("glass", "effect", "Glass",
     "Beaver Glass on Text — glossy highlight over a bevel base.",
     {"bevel": {
         "enabled": True, "style": "inner", "method": "smooth",
         "depth": 90, "direction": "up", "size": 7, "soften": 1,
         "highlight_opacity": 100, "shadow_opacity": 55},
      "satin": {
          "enabled": True, "color": (1, 1, 1), "opacity": 65,
          "angle": 120, "distance": 16, "size": 20, "invert": False,
          "mode": "screen"},
      "gradient-overlay": {
          "enabled": True, "opacity": 35, "style": "linear",
          "angle": 90, "scale": 80, "reverse": False}}),

    ("metal", "effect", "Brushed metal",
     "Cool metallic gradient with a hard bevel — Beaver wood/metal family.",
     {"gradient-overlay": {
         "enabled": True, "opacity": 100, "style": "linear",
         "angle": 90, "scale": 100, "reverse": False, "mode": "normal"},
      "bevel": {
          "enabled": True, "style": "inner", "method": "chisel-soft",
          "depth": 120, "direction": "up", "size": 6, "soften": 0,
          "highlight_color": (1, 1, 1), "highlight_opacity": 90,
          "shadow_color": (0.1, 0.12, 0.15), "shadow_opacity": 85},
      "inner-shadow": {
          "enabled": True, "color": (0, 0, 0), "opacity": 45,
          "distance": 3, "choke": 10, "size": 8}}),

    ("engraved", "effect", "Engraved",
     "Recessed stamp — inner shadow + inverted bevel, Beaver engrave.",
     {"bevel": {
         "enabled": True, "style": "pillow", "method": "smooth",
         "depth": 110, "direction": "down", "size": 5, "soften": 0,
         "highlight_color": (1, 1, 1), "highlight_opacity": 70,
         "shadow_color": (0, 0, 0), "shadow_opacity": 85},
      "inner-shadow": {
          "enabled": True, "color": (0, 0, 0), "opacity": 65,
          "angle": 120, "use_global": True, "distance": 4,
          "choke": 0, "size": 5}}),
)


def preset_keys(category=None):
    """按 CATEGORIES / PRESETS 的顺序返回 key 列表。"""
    return [p[0] for p in PRESETS if category is None or p[1] == category]


def preset_info(key):
    """(category, label, description) 或 None。"""
    for k, cat, label, desc, _patch in PRESETS:
        if k == key:
            return cat, label, desc
    return None


def preset_style(key, base=None):
    """把预设套到一份样式上，返回**新的** dict。

    base=None 时用一张全关的底（避免上个预设的效果残留）；传 base 时在其上
    合并——但先把所有效果关掉，再打开预设点名的效果，行为与 PS 的「套用
    样式」一致：样式没提到的效果不保留。
    """
    import layer_style as LS
    st = LS.clone_style(base) if base is not None else LS.default_style()
    for name in st["effects"]:
        st["effects"][name]["enabled"] = False
    patch = None
    for k, _cat, _label, _desc, p in PRESETS:
        if k == key:
            patch = p
            break
    if patch is None:
        return st
    # 预设里的 dict 合并进对应效果（浅合并即可：效果的参数都是标量）
    for name, values in patch.items():
        eff = st["effects"].setdefault(name, {})
        for k2, v in values.items():
            eff[k2] = v
    return st


def validate():
    """自检：key 唯一、分类合法、引用的效果/参数键都在 LS.SPECS 里。

    返回问题列表；空列表代表全部合法。给回归脚本用。
    """
    import layer_style as LS
    problems = []
    seen = set()
    cats = set(c[0] for c in CATEGORIES)
    for k, cat, label, desc, patch in PRESETS:
        if k in seen:
            problems.append("duplicate key %s" % k)
        seen.add(k)
        if cat not in cats:
            problems.append("%s: bad category %s" % (k, cat))
        if not label or not desc:
            problems.append("%s: missing label/description" % k)
        for name, values in patch.items():
            if name not in LS.SPECS:
                problems.append("%s: unknown effect %s" % (k, name))
                continue
            valid = set(i[0] for i in LS.SPECS[name]) | {"enabled"}
            for key2 in values:
                if key2 not in valid:
                    problems.append("%s.%s: unknown parameter" % (k, name))
    # 每个预设必须至少开一个效果，否则点下去什么都没发生
    for k in preset_keys():
        st = preset_style(k)
        if not LS.enabled_effects(st):
            problems.append("%s: no effect enabled" % k)
    return problems


# ---------- 用户样式（保存到本地）----------------------------------------

def user_dir():
    """用户样式目录：优先 LB_STYLE_PRESETS_DIR，其次 APPDATA/SuperMrWang。"""
    env = os.environ.get("LB_STYLE_PRESETS_DIR")
    if env:
        return env
    appdata = (os.environ.get("APPDATA") or
               os.path.expanduser("~/.config"))
    return os.path.join(appdata, "SuperMrWang", "layer-style-presets")


def _safe_name(name):
    """把名字压成安全文件名（保留中文，去掉路径分隔符与控制字符）。"""
    bad = '/\\:*?"<>|\r\n\t'
    out = "".join(("_" if ch in bad else ch) for ch in (name or "").strip())
    return out[:80] or "untitled"


def list_user_presets():
    """返回 [(name, style), ...]；目录不存在或损坏文件都跳过。"""
    import layer_style as LS
    import json
    root = user_dir()
    if not os.path.isdir(root):
        return []
    out = []
    for fn in sorted(os.listdir(root)):
        if not fn.endswith(".json"):
            continue
        try:
            with open(os.path.join(root, fn), "r", encoding="utf-8") as fh:
                raw = json.load(fh)
            st = LS.parse_style(json.dumps(raw.get("style", raw)))
            out.append((raw.get("name", fn[:-5]), st))
        except Exception:
            continue
    return out


def save_user_preset(name, style):
    """保存一份用户样式；返回文件路径。名字会被净化。"""
    import json
    import layer_style as LS
    root = user_dir()
    os.makedirs(root, exist_ok=True)
    path = os.path.join(root, _safe_name(name) + ".json")
    payload = {"schema": 1, "name": name, "style": style}
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(payload, fh, ensure_ascii=False, indent=1)
    os.replace(tmp, path)
    return path
