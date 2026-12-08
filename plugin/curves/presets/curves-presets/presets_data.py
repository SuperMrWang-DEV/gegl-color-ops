#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""===========================================================================
 SuperMrWang · 曲线预设的数据表 / curve preset table
 ---------------------------------------------------------------------------
 这张表只有数据和一个把预设算成曲线串的函数，**不 import gi**——这样
 tools/check_curves_presets.py 能在普通 Python 里直接把 26 条预设全部算一遍
 再对量程，不用起 GIMP。

 为什么值得拆出来：曲线串写错一个数字不会报错，只会安静地画出另一条曲线。
 比如 Lab b 轴的 +10 单位是 0.539 不是 0.539+0.5，写成 1.039 会被 clamp 到
 1.0，整条高光变成纯黄。回归里逐条查「控制点数量没丢、y 落在 0–1、x 递增」，
 比肉眼看对话框可靠。

 量程（写新预设时必须对照）：
   Lab L      0–100         y × 100
   Lab a/b    −128–127      y × 255 − 128（0.5 = 中性灰）
   LCh L      0–100         y × 100
   LCh C      0–132         y × 132（0.5 = 66，不是 0！）
   LCh h      0–360 环形    (y − 0.5) × 360 = 偏移角度

 license  GPL-3.0-or-later，见工程根目录 LICENSE
 ============================================================================"""

import os as _os
import sys as _sys

_here = _os.path.dirname(_os.path.abspath(__file__))
for _cand in (_here,
              _os.path.join(_here, '_shared'),
              _os.path.normpath(_os.path.join(_here, '..', '_shared')),
              _os.path.normpath(_os.path.join(_here, '..', '..', '_shared')),
              _os.path.normpath(_os.path.join(_here, '..', '..', '..', '_shared'))):
    if _os.path.isdir(_cand) and _cand not in _sys.path:
        _sys.path.append(_cand)

try:
    from lb_i18n import _                       # noqa: F811
except Exception:
    def _(s):
        return s

import curve_math as CM                        # noqa: E402

# 分组只决定菜单层级；组名本身也是菜单项，翻成中文时 po 里有对应条目。
GROUPS = [
    ('tone', _("Tone")),
    ('tint', _("Color cast")),
    ('hue', _("Hue")),
    ('byhue', _("By hue")),
]

# ---------------------------------------------------------------------------
# 预设表。字段：
#   key     过程名后缀，也是 po 里的稳定标识，改它等于换一个菜单项
#   group   GROUPS 里的 key
#   label   菜单上显示的名字
#   space   'lab' / 'lch' / 'lchpull'
#   curves  曲线串（space 不是 lchpull 时必填）
#   pull    (h0, sigma, dL, dC, dh) 单条牵引（space == 'lchpull' 时用）
#
# 中间点写得少是故意的：单调三次插值会把曲线补顺，控制点越多越容易画歪。
# ---------------------------------------------------------------------------
PRESETS = [
    # ---- 影调 / tone：只动 Lab 的 L，色相不动 ----------------------------
    dict(key='s-curve', group='tone', label=_("S-curve"),
         space='lab', curves='L 0,0 0.22,0.15 0.5,0.5 0.78,0.85 1,1'),
    dict(key='inverse-s', group='tone', label=_("Inverse S"),
         space='lab', curves='L 0,0 0.22,0.30 0.5,0.5 0.78,0.70 1,1'),
    dict(key='lift-shadows', group='tone', label=_("Lift shadows"),
         space='lab', curves='L 0,0 0.18,0.29 0.5,0.54 1,1'),
    dict(key='roll-highlights', group='tone', label=_("Roll off highlights"),
         space='lab', curves='L 0,0 0.5,0.48 0.82,0.78 1,0.96'),
    dict(key='faded-film', group='tone', label=_("Faded film"),
         space='lab', curves='L 0,0.09 0.3,0.37 0.7,0.73 1,0.94'),
    dict(key='matte', group='tone', label=_("Matte (clip black and white)"),
         space='lab', curves='L 0,0.035 0.5,0.5 1,0.965'),
    dict(key='high-key', group='tone', label=_("High key"),
         space='lab', curves='L 0,0.10 0.35,0.52 0.7,0.80 1,1'),
    dict(key='low-key', group='tone', label=_("Low key"),
         space='lab', curves='L 0,0 0.3,0.18 0.65,0.55 1,0.88'),

    # ---- 偏色 / tint：a 是绿↔洋红，b 是蓝↔黄 -----------------------------
    #
    # 这一组全是**沿对角线整体平移**，不是把轴压窄。第一版写成
    # `a 0,0.487 0.5,0.5 1,0.512` 想表达「阴影偏绿、高光偏洋红」，结果整条
    # a 轴被压进 0.487~0.512 的窄带——那是把每个像素的 a 都变成 0，画面直接
    # 变成黑白。a/b 曲线查的是**自己的值**，不是明度，所以「按明度分离色调」
    # （真正的青橙）这一族做不出来，那是 Color → Grade 里分离色调的活。
    #
    # 能做的是「整体偏一点」：两点直线 y = x + k，两端一起平移。斜率 1，
    # 所以饱和度关系不变，只是整幅图往某个方向挪。
    dict(key='warm-shift', group='tint', label=_("Warm shift"),
         space='lab', curves='b 0,0.03 0.5,0.53 1,1'),
    dict(key='cool-shift', group='tint', label=_("Cool shift"),
         space='lab', curves='b 0,0 0.5,0.47 1,0.97'),
    dict(key='green-shift', group='tint', label=_("Green shift"),
         space='lab', curves='a 0,0 0.5,0.47 1,0.97'),
    dict(key='magenta-shift', group='tint', label=_("Magenta shift"),
         space='lab', curves='a 0,0.03 0.5,0.53 1,1'),
    dict(key='desaturate-half', group='tint', label=_("Desaturate by half"),
         space='lab', curves='a 0,0.25 1,0.75|b 0,0.25 1,0.75'),

    # ---- 色相 / hue：LCh 的 h 是偏移曲线，0.5 就是不动 -------------------
    dict(key='hue-plus-15', group='hue', label=_("Rotate hue +15°"),
         space='lch', curves='h 0,0.5417 1,0.5417'),
    dict(key='hue-minus-15', group='hue', label=_("Rotate hue −15°"),
         space='lch', curves='h 0,0.4583 1,0.4583'),
    dict(key='hue-180', group='hue', label=_("Complementary (180°)"),
         space='lch', curves='h 0,0 1,0'),
    dict(key='shift-greens', group='hue', label=_("Shift greens toward yellow"),
         space='lch', curves='h 0,0.5 0.29,0.5 0.36,0.442 0.43,0.5 1,0.5'),
    dict(key='shift-blues', group='hue', label=_("Shift blues toward cyan"),
         space='lch', curves='h 0,0.5 0.65,0.5 0.71,0.545 0.77,0.5 1,0.5'),
    dict(key='shift-reds', group='hue', label=_("Shift reds toward orange"),
         space='lch', curves='h 0,0.5 0.03,0.5 0.085,0.535 0.14,0.5 1,0.5'),

    # ---- 按色相定向 / by hue：LCh Pull，三条曲线同一个色相窗口 -----------
    # pull = (h0 色相中心, sigma 半宽, dL 明度偏移, dC 彩度百分比, dh 色相旋转)
    dict(key='deeper-sky', group='byhue', label=_("Deeper sky"),
         space='lchpull', pull=(250.0, 32.0, -8.0, 15.0, 0.0)),
    dict(key='bluer-sky', group='byhue', label=_("Bluer sky"),
         space='lchpull', pull=(238.0, 26.0, 0.0, 18.0, -8.0)),
    dict(key='brighter-skin', group='byhue', label=_("Brighter skin"),
         space='lchpull', pull=(35.0, 20.0, 6.0, -5.0, 0.0)),
    dict(key='rosier-skin', group='byhue', label=_("Rosier skin"),
         space='lchpull', pull=(30.0, 18.0, 2.0, 8.0, -5.0)),
    dict(key='greener-foliage', group='byhue', label=_("Greener foliage"),
         space='lchpull', pull=(120.0, 35.0, 0.0, 14.0, 8.0)),
    dict(key='autumn-foliage', group='byhue', label=_("Autumn foliage"),
         space='lchpull', pull=(110.0, 30.0, 3.0, 6.0, -45.0)),
    dict(key='desaturate-magenta', group='byhue', label=_("Desaturate magenta"),
         space='lchpull', pull=(310.0, 26.0, 0.0, -65.0, 0.0)),
]

BY_KEY = dict((p['key'], p) for p in PRESETS)


def group_label(group):
    for key, label in GROUPS:
        if key == group:
            return label
    return group


def preset_text(preset):
    """预设 → 算子认的曲线串。

    lchpull 的曲线是算出来的（25 个控制点，每 15° 一个），不是手写的：
    用户手写一条按色相的高斯窗口不现实，而且必须和 C 侧同一套环形距离。
    """
    pull = preset.get('pull')
    if pull:
        return CM.format_set(CM.pull_curves([pull]))
    return preset['curves']


def preset_limit(preset):
    """lchpull 的默认门槛。别的空间返回 None（算子没有这些属性）。

    显式写默认值而不是留空：图层上可能已经有一条 lchpull 滤镜带着用户
    之前设的窄门槛，留空会让新预设「点了没反应」。
    """
    if preset.get('space') == 'lchpull':
        return dict(CM.LIMIT_DEFAULT)
    return None
