# -*- coding: utf-8 -*-
"""图层样式 style dict ↔ lb:layer-style 的 GEGL 属性映射。

单滤镜架构：UI 只对应 gegl:lb-layer-style 这一个算子。这个模块负责把
Python 的 style dict（plugin/_shared/layer_style.py 的 default_style 结构）
翻译成算子的属性字典，以及从属性字典读回 style dict。

设计要点
--------
* 纯数据、不 import gi —— round-trip 能在系统 Python 下直接测。
* 颜色：Python 用 (r,g,b) 0..1 直通值；GEGL 属性收 '#RRGGBB' 字符串。
  C 算子 ls_color() 用 ``R'G'B'A double`` 读取，'#RRGGBB' 在该格式下
  正好读回 sRGB 0..1 直通值（不是线性光），两边逐值相等。
* 角度：Python 的 -180..180 映射到算子的 0..360（+360 取模）。
* 枚举：Python 名与 GEGL enum nick 大多同名；不同的在此表对齐。
* 属性缺失：stroke 的 pattern 填充依赖 GIMP 图案库，GEGL 算子拿不到，
  映射时降级为 color（见 docs）。
"""
import re

# 效果名 → 算子属性前缀
EFFECT_PREFIX = {
    "drop-shadow": "shadow",
    "outer-glow": "glow",
    "inner-shadow": "ishadow",
    "inner-glow": "iglow",
    "bevel": "bevel",
    "satin": "satin",
    "color-overlay": "color",
    "gradient-overlay": "grad",
    "pattern-overlay": "pattern",
    "stroke": "stroke",
}

# Python key → 属性后缀。不在表里的用同名后缀。
# 注意：这里列出的是"名字不同"的；名字相同的走默认。
KEY_ALIAS = {
    "use_global": "global",
    "texture_kind": "texture",
    "texture_depth": "texture_depth",
    "texture_scale": "texture_scale",
}

# 属性后缀 → Python key（反向），覆盖 KEY_ALIAS 的逆 + 默认同名。
ALIAS_REV = {v: k for k, v in KEY_ALIAS.items()}

# 带 _on 后缀的开关属性（效果启用位）
ON_PROP = {eff: pref + "_on" for eff, pref in EFFECT_PREFIX.items()}

# 枚举 nick 不同名时对齐： (效果, key) -> {python值: glib nick}
ENUM_MAP = {
    # 值目前同名，留空占位以便日后扩展
}

# 需要 ±180 → 0..360 归一的角度字段（按效果+key）
ANGLE_KEYS = {
    ("drop-shadow", "angle"), ("inner-shadow", "angle"),
    ("bevel", "angle"), ("satin", "angle"),
    ("gradient-overlay", "angle"),
}

# 颜色字段集合（按效果）
COLOR_KEYS = {
    ("drop-shadow", "color"), ("outer-glow", "color"),
    ("inner-shadow", "color"), ("inner-glow", "color"),
    ("satin", "color"), ("color-overlay", "color"),
    ("stroke", "color"),
    ("bevel", "highlight_color"), ("bevel", "shadow_color"),
}

# 多色字段：Python 从 assets 的渐变色标取，GEGL 只有 color1/color2 两色。
# 这些在 style dict 里不存在为字段，是 assets 注入的，见 GRAD_PAIR。
GRAD_PAIR = {
    "outer-glow": ("color", "color2", "gradient"),
    "inner-glow": ("color", "color2", "gradient"),
    "stroke": ("color", "color2", "fill"),
}

# 转换时忽略的 key（style 内部用，算子不需要）
SKIP_KEYS = {"enabled", "align"}  # align 单独处理


def _color_to_str(value):
    """(r,g,b) 0..1 → '#RRGGBB'。"""
    if isinstance(value, str):
        return value
    try:
        parts = list(value)
        return "#%02X%02X%02X" % tuple(
            max(0, min(255, int(round(float(v) * 255.0)))) for v in parts[:3])
    except Exception:
        return "#000000"


def _str_to_color(value):
    """'#RRGGBB' / 'rgb(...)' → (r,g,b) 0..1。"""
    if isinstance(value, (tuple, list)):
        return tuple(float(v) for v in value[:3])
    if not isinstance(value, str):
        return (0.0, 0.0, 0.0)
    m = re.match(r"#([0-9a-fA-F]{6})", value)
    if m:
        v = int(m.group(1), 16)
        return ((v >> 16 & 255) / 255.0, (v >> 8 & 255) / 255.0,
                (v & 255) / 255.0)
    m = re.match(r"rgb\(\s*([\d.]+)\s*,\s*([\d.]+)\s*,\s*([\d.]+)", value)
    if m:
        return tuple(min(1.0, float(x) / 255.0) for x in m.groups())
    return (0.0, 0.0, 0.0)


def _norm_angle(v):
    """-180..180 → 0..360。"""
    a = float(v) % 360.0
    return a


def _denorm_angle(v):
    """0..360 → -180..180。"""
    a = float(v) % 360.0
    return a - 360.0 if a > 180.0 else a


def _prop_name(eff, key):
    pref = EFFECT_PREFIX.get(eff)
    if pref is None:
        return None
    if key == "align":
        return pref + "_align"
    suf = KEY_ALIAS.get(key, key)
    return pref + "_" + suf


def style_to_props(style, assets=None):
    """style dict → {属性名: 属性值}（属性名用 '_'，glib 属性写法）。

    assets 可选：{'gradient': (r,g,b) 起点色} 用于给渐变发光/描边注入
    第二色。不给时用效果自身的 color 作起点、白色作终点。
    """
    assets = assets or {}
    out = {}
    out["global_angle"] = _norm_angle(style.get("global_angle", 120.0))
    out["global_altitude"] = float(style.get("global_altitude", 30.0))

    for eff, vals in (style.get("effects") or {}).items():
        pref = EFFECT_PREFIX.get(eff)
        if pref is None:
            continue
        out[pref + "_on"] = bool(vals.get("enabled", False))
        grad = assets.get("gradient")
        for key, value in vals.items():
            if key in SKIP_KEYS:
                continue
            name = _prop_name(eff, key)
            if name is None:
                continue
            if key == "method" and eff in ("outer-glow", "inner-glow"):
                out[name] = "precise" if value == "precise" else "softer"
            elif key == "gradient" and eff in ("outer-glow", "inner-glow"):
                # 布尔渐变填充 → 属性 + 第二色
                out[name] = bool(value)
                if value:
                    c1 = _color_to_str(vals.get("color", (0.99, 0.98, 0.53)))
                    c2 = _color_to_str(grad[1]) if grad and len(grad) > 1 else "#ffffff"
                    out[pref + "_color"] = c1
                    out[pref + "_color2"] = c2
            elif key == "fill" and eff == "stroke":
                # pattern 降级为 color（GEGL 算子拿不到 GIMP 图案库）
                out[name] = "gradient" if value == "gradient" else "color"
                if value == "gradient":
                    c1 = _color_to_str(vals.get("color", (1, 0, 0)))
                    c2 = _color_to_str(grad[1]) if grad and len(grad) > 1 else "#ffffff"
                    out["stroke_color"] = c1
                    out["stroke_color2"] = c2
            elif key == "knockout" and eff == "drop-shadow":
                out[name] = value if value in ("none", "shallow", "deep") else "shallow"
            elif (eff, key) in COLOR_KEYS:
                out[name] = _color_to_str(value)
            elif (eff, key) in ANGLE_KEYS:
                out[name] = _norm_angle(value)
            else:
                out[name] = value
        # align 字段（gradient-overlay / pattern-overlay）
        if "align" in vals:
            out[pref + "_align"] = bool(vals["align"])

    # stroke 渐变样式/角度属性名本来就是 gradient_style/gradient_angle，
    # _prop_name 会得到 stroke_gradient_style 等，正好匹配。
    return out


def props_to_style(props, base=None):
    """属性字典 → style dict。base 给定时在其上覆盖（保留未映射的字段）。"""
    import copy
    st = copy.deepcopy(base) if base is not None else {
        "global_angle": 120.0, "global_altitude": 30.0, "effects": {}}
    st.setdefault("effects", {})
    if "global_angle" in props:
        st["global_angle"] = _denorm_angle(props["global_angle"])
    if "global_altitude" in props:
        st["global_altitude"] = float(props["global_altitude"])

    for eff, pref in EFFECT_PREFIX.items():
        on = props.get(pref + "_on")
        if on is None:
            continue
        vals = st["effects"].setdefault(eff, {})
        vals["enabled"] = bool(on)
        for name, value in props.items():
            if not name.startswith(pref + "_"):
                continue
            suf = name[len(pref) + 1:]
            if suf == "on":
                continue
            if suf == "align":
                vals["align"] = bool(value)
                continue
            if suf == "color2":
                continue  # 第二色回写不到单色 style 字段
            key = ALIAS_REV.get(suf, suf)
            if key == "method" and eff in ("outer-glow", "inner-glow"):
                vals[key] = "precise" if value in ("precise", 1, True) else "softer"
            elif key == "gradient" and eff in ("outer-glow", "inner-glow"):
                vals[key] = bool(value)
            elif key == "fill" and eff == "stroke":
                vals[key] = value if value in ("color", "gradient", "pattern") else "color"
            elif (eff, key) in COLOR_KEYS:
                vals[key] = _str_to_color(value)
            elif (eff, key) in ANGLE_KEYS:
                vals[key] = _denorm_angle(value)
            else:
                vals[key] = value
    return st


def prop_names(style):
    """这个 style 会写到算子的属性名列表（供 UI 决定 set 哪些属性）。"""
    return sorted(style_to_props(style).keys())
