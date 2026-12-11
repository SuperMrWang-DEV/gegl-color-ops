#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""===========================================================================
 SuperMrWang · 直方图直接编辑的映射层 / histogram-driven levels mapping
 ---------------------------------------------------------------------------
 purpose   把「直方图观察面板上看到的某个分量」翻译成「图层上一条色阶滤镜的
           五个属性」。九空间里八个有对应算子，XYZ 没有——那一页只读。

           这样 histogram-scope 的黑白灰三角能**跟随当前空间**：在 Lab 页拖
           L* 的三角，改的是 lb:lab-levels 的 L_in_*；切到 HSV 拖 V，改的是
           lb:hsb-levels 的 b_in_*。

 为什么单独成模块
           量纲是这件事的全部难点，而且必须能把断言搬到没有 GIMP 的机器上
           跑。这里不 import gi：Gimp 相关操作全部 lazy import，纯函数（量程、
           属性名、手柄换算、状态生成）离线可测。

 三处必须照抄算子的地方（写错就会被 GEGL 整条丢弃、画面不动）
   1. RGB 走 lb:levels：属性是 in_low / in_high / in_gamma / out_low /
      out_high，通道前缀是 red_ / green_ / blue_——不是 _black/_white。
   2. Lab 的 L 前缀是**大写 L_**（a/b 是小写），且 L 输入黑上限 95、输入白
      下限 5；a/b 的输入黑上限 120、输入白下限 -120。
   3. LCh 的 C 属性量程是 0…132，直方图横轴按 babl 给到 133。手柄画在 133
      上，写进滤镜前必须钳到 132。

 手柄坐标 vs 属性量程
           手柄画在 hist_space 的 lo…hi 上（跟柱子对齐），但写入前按每个字段
           自己的 value_range 钳位。两者绝大多数一致，只有上面 2/3 那几处差
           几个单位——钳完手柄的 x 会差不到 1%，换来参数合法。

 license   GPL-3.0-or-later，见工程根目录 LICENSE
 ==========================================================================="""

import math

FIVE = ('in_black', 'gamma', 'in_white', 'out_black', 'out_white')
UI_IN = ('in_black', 'gamma', 'in_white')

# 逻辑字段名 → 算子属性后缀。两种命名风格不能混。
STYLE_BW = {
    'in_black': 'in_black', 'in_white': 'in_white', 'gamma': 'gamma',
    'out_black': 'out_black', 'out_white': 'out_white',
}
STYLE_LOHI = {
    'in_black': 'in_low', 'in_white': 'in_high', 'gamma': 'in_gamma',
    'out_black': 'out_low', 'out_white': 'out_high',
}


def _comp(name, prefix, label, lo, hi, ib, iw, out=None,
          style=STYLE_BW, gamma=(0.1, 4.0)):
    """一个可编辑分量。

    name/lo/hi 跟 hist_space 的分量对齐（手柄与柱子共用横轴）；ib/iw/out /
    gamma 是算子的 value_range（写入钳位用）。out 缺省同 lo…hi。
    """
    out = out or (lo, hi)
    return {
        'name': name, 'prefix': prefix, 'label': label,
        'lo': float(lo), 'hi': float(hi),
        'rng': {
            'in_black': tuple(ib), 'in_white': tuple(iw),
            'gamma': tuple(gamma),
            'out_black': tuple(out), 'out_white': tuple(out),
        },
        'def': {
            'in_black': float(ib[0]), 'in_white': float(iw[1]),
            'gamma': 1.0, 'out_black': float(out[0]),
            'out_white': float(out[1]),
        },
        'style': style,
    }


def _linear(name, prefix, label, lo, hi, style=STYLE_BW):
    return _comp(name, prefix, label, lo, hi, (lo, hi), (lo, hi),
                 style=style)


# 每个空间: op / title / comps。XYZ 故意不在表里——没有对应算子。
SPACES = {
    'rgb': {
        'op': 'lb:levels', 'title': 'Levels',
        'comps': [
            _linear('r', 'red_', 'R', 0, 255, STYLE_LOHI),
            _linear('g', 'green_', 'G', 0, 255, STYLE_LOHI),
            _linear('b', 'blue_', 'B', 0, 255, STYLE_LOHI),
        ],
    },
    'hsv': {
        'op': 'lb:hsb-levels', 'title': 'HSB Levels',
        'comps': [
            _linear('h', 'h_', 'H', 0, 360),
            _linear('s', 's_', 'S', 0, 100),
            # 直方图的 V 在 HSB 算子里的前缀是 b_（Brightness）
            _linear('v', 'b_', 'V', 0, 100),
        ],
    },
    'hsl': {
        'op': 'lb:hsl-levels', 'title': 'HSL Levels',
        'comps': [
            _linear('h', 'h_', 'H', 0, 360),
            _linear('s', 's_', 'S', 0, 100),
            _linear('l', 'l_', 'L', 0, 100),
        ],
    },
    'hsi': {
        'op': 'lb:hsi-levels', 'title': 'HSI Levels',
        'comps': [
            _linear('h', 'h_', 'H', 0, 360),
            _linear('s', 's_', 'S', 0, 100),
            _linear('i', 'i_', 'I', 0, 100),
        ],
    },
    'hsy': {
        'op': 'lb:hsy-levels', 'title': 'HSY Levels',
        'comps': [
            _linear('h', 'h_', 'H', 0, 360),
            _linear('s', 's_', 'S', 0, 100),
            _linear('y', 'y_', 'Y', 0, 100),
        ],
    },
    'lab': {
        'op': 'lb:lab-levels', 'title': 'Lab Levels',
        'comps': [
            _comp('l', 'L_', 'L*', 0, 100, (0, 95), (5, 100),
                  out=(0, 100)),
            _comp('a', 'a_', 'a*', -128, 127, (-128, 120), (-120, 127),
                  out=(-128, 127)),
            _comp('b', 'b_', 'b*', -128, 127, (-128, 120), (-120, 127),
                  out=(-128, 127)),
        ],
    },
    'lch': {
        'op': 'lb:lch-levels', 'title': 'LCh Levels',
        'comps': [
            _linear('l', 'l_', 'L*', 0, 100),
            # babl 的 C* 到 133，算子属性只到 132：手柄画到 133，写入钳 132。
            _comp('c', 'c_', 'C*', 0, 133, (0, 132), (0, 132),
                  out=(0, 132)),
            _linear('h', 'h_', 'h', 0, 360),
        ],
    },
    'cmyk': {
        'op': 'lb:cmyk-levels', 'title': 'CMYK Levels',
        'comps': [
            _linear('c', 'c_', 'C', 0, 100),
            _linear('m', 'm_', 'M', 0, 100),
            _linear('y', 'y_', 'Y', 0, 100),
            _linear('k', 'k_', 'K', 0, 100),
        ],
    },
}


def editable(key):
    """这个空间能不能直接编辑。XYZ 没有色阶算子，返回 False。"""
    return key in SPACES


def space(key):
    return SPACES.get(key)


def op_of(key):
    sp = SPACES.get(key)
    return sp['op'] if sp else None


def comp_of(key, name):
    sp = SPACES.get(key)
    if not sp:
        return None
    for c in sp['comps']:
        if c['name'] == name:
            return c
    return None


def attr(comp, field):
    """逻辑字段名 → 算子上的完整属性名。"""
    return comp['prefix'] + comp['style'][field]


def props_of(key, state):
    """把 {分量: {五字段: 值}} 摊成 {算子属性名: 值}。

    全部字段一次给全：RGB 的复合通道不写（留算子默认的恒等映射），r/g/b
    三套写齐；非 RGB 的分量按各自前缀写。缺一个字段，GEGL 就沿用默认值，
    界面上看着拖了、画面没变。
    """
    sp = SPACES.get(key)
    if not sp:
        return {}
    out = {}
    for c in sp['comps']:
        st = state.get(c['name'])
        if st is None:
            continue
        for f in FIVE:
            if f in st:
                out[attr(c, f)] = float(st[f])
    return out


def default_state(key):
    sp = SPACES.get(key)
    if not sp:
        return {}
    return dict((c['name'], dict(c['def'])) for c in sp['comps'])


def clamp(comp, field, value):
    """按算子的 value_range 钳位——不是按直方图横轴。"""
    lo, hi = comp['rng'][field]
    return max(lo, min(hi, float(value)))


def state_from_config(key, cfg):
    """从已有滤镜的配置回读五个字段。读不到用默认（不抛错）。

    cfg 是 Gimp 的 config 对象，有 get_property(name)。这里只用鸭子类型，
    所以离线测试塞一个假对象就能对拍。
    """
    st = default_state(key)
    sp = SPACES.get(key)
    if not sp or cfg is None:
        return st
    for c in sp['comps']:
        for f in FIVE:
            try:
                st[c['name']][f] = clamp(
                    c, f, float(cfg.get_property(attr(c, f))))
            except Exception:
                pass
    return st


def mid_of(ib, iw, gamma):
    """灰三角在横轴上的位置：mid = ib + (iw-ib)·0.5^gamma。

    和 levels_ui / levels.py 同一个式子：gamma>1 时灰点靠左（拖左=提亮）。
    """
    if iw - ib < 1e-6:
        return ib
    return ib + (iw - ib) * (0.5 ** max(0.1, min(4.0, gamma)))


def gamma_from_mid(mid, ib, iw):
    if iw - ib < 1e-6:
        return 1.0
    r = max(0.02, min(0.98, (mid - ib) / (iw - ib)))
    return max(0.1, min(4.0, -math.log(r) / math.log(2.0)))


def x_of(comp, value, width):
    """分量的值 → 手柄的 x 像素。横轴用直方图的 lo…hi。"""
    span = comp['hi'] - comp['lo'] or 1.0
    f = max(0.0, min(1.0, (float(value) - comp['lo']) / span))
    return f * float(width)


def value_at(comp, x, width):
    """手柄的 x 像素 → 分量的值（未经钳位）。"""
    f = max(0.0, min(1.0, float(x) / max(1.0, float(width))))
    return comp['lo'] + f * (comp['hi'] - comp['lo'])


def set_input(comp, state, field, target):
    """拖一个输入三角：改 state 里的对应字段，返回新值。

    in_black / in_white 各自钳到算子 range，并互相留出至少 1 个显示单位；
    gamma 由灰点的目标位置反解。out_* 不动——直方图编辑只暴露输入三件套。
    """
    cur = state
    if field == 'in_black':
        v = clamp(comp, field, target)
        v = min(v, cur['in_white'] - 1.0)
        cur['in_black'] = clamp(comp, field, v)
        return cur['in_black']
    if field == 'in_white':
        v = clamp(comp, field, target)
        v = max(v, cur['in_black'] + 1.0)
        cur['in_white'] = clamp(comp, field, v)
        return cur['in_white']
    if field == 'gamma':
        g = gamma_from_mid(target, cur['in_black'], cur['in_white'])
        cur['gamma'] = clamp(comp, 'gamma', g)
        return cur['gamma']
    raise ValueError('not an input field: %s' % field)


def auto_endpoints(bins, lo, hi, low_pct=0.005, high_pct=0.995):
    """Auto：黑白场落在 0.5% / 99.5% 分位。跟 levels_ui 同一口径。"""
    total = sum(bins)
    if total <= 0:
        return lo, hi
    span = float(hi - lo)

    def at(frac):
        need = total * frac
        acc = 0
        for i, cnt in enumerate(bins):
            acc += cnt
            if acc >= need:
                return lo + span * i / 255.0
        return hi

    a, b = at(low_pct), at(high_pct)
    return (a, b) if b > a else (lo, hi)


# ---- 挂载：真正改图层时才 lazy import gi ------------------------------------

def find_filter(drawable, op):
    try:
        for filt in drawable.get_filters():
            if filt.get_operation_name() == op:
                return filt
    except Exception:
        pass
    return None


def apply_state(image, drawable, key, state, undo=True):
    """把某个空间的 state 写成图层上的活滤镜，能被「以插件界面编辑」回读。

    已有同算子的滤镜就地改，绝不 append 第二条——两条色阶叠着算，用户只看
    到画面变脏，不知道发生了什么。

    undo=True 时整次落定包成一个 undo group：松手一次 = Ctrl+Z 撤一步，滤镜
    可撤掉。拖动过程中的逐帧预览走 live_canvas（undo_disable），不会把几十
    帧塞进撤销栈。这里的 group 只包住「松手落定」这一次写入。
    """
    import gi                                   # noqa: F401
    gi.require_version('Gimp', '3.0')
    from gi.repository import Gimp              # noqa: E402

    op = op_of(key)
    if not op or drawable is None:
        return None
    filt = find_filter(drawable, op)
    fresh = filt is None
    if fresh:
        filt = Gimp.DrawableFilter.new(drawable, op, _filter_title(key))
    cfg = filt.get_config()
    props = props_of(key, state)
    if undo:
        image.undo_group_start()
    try:
        for k, v in props.items():
            try:
                cfg.set_property(k, float(v))
            except Exception:
                pass
        filt.update()
        if fresh:
            drawable.append_filter(filt)
    finally:
        if undo:
            image.undo_group_end()
    return filt


def _filter_title(key):
    sp = SPACES.get(key)
    return (sp['title'] + ' (histogram)') if sp else 'Levels'
