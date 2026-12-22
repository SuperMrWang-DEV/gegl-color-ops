# -*- coding: utf-8 -*-
"""算子名 → 插件过程名。

双击滤镜列表里的一条滤镜，GIMP 只会拿算子的属性表拼一个通用框：
`gimp_gegl_procedure_new(image, filter, ..., operation, ...)`
（app/widgets/gimpdrawabletreeview-filters.c），参数界面由
`gimp_operation_config_get_type()` 按 pspec 现场生成
（app/operations/gimp-operation-config.c），自定义 UI 只认 GIMP 内部
`gimp_operation_config_register()` 注册过的算子。这两条路都不给第三方插件留口子。

所以"回到自己的对话框"只能由我们自己知道：这个算子当初是谁挂上去的。这张表
就是唯一对照。加新插件时补一行，`tools/check_edit_filter.py` 会核对每个过程在
PDB 里确实存在。
"""

# 算子名 → 插件过程名 / operator name -> plug-in procedure name
#
# 收录条件只有一条：这个插件重开时会把图层上那条滤镜的参数读回来、改在同一条
# 上（find_filter + load_state）。只有这样的才能叫「以插件界面编辑」——否则重开
# 会叠第二条，或者把用户调好的值抹回默认，比不提供这个入口更糟。
#
# 生成类 / 一次性工具（通道转选区、色彩范围、AI 那些）没有这条回读路径，
# 表里就不放，入口会明说「这个滤镜还不能回读」。（最大/最小值原先也在这一
# 类里，补上 load_state 之后已入表。）
TARGETS = {
    # 色阶八支 / levels, eight spaces
    'lb:levels':         'lb-plugin-levels',
    'lb:lab-levels':     'lb-plugin-levels-lab',
    'lb:lch-levels':     'lb-plugin-levels-lch',
    'lb:hsl-levels':     'lb-plugin-levels-hsl',
    'lb:hsb-levels':     'lb-plugin-levels-hsb',
    'lb:hsi-levels':     'lb-plugin-levels-hsi',
    'lb:hsy-levels':     'lb-plugin-levels-hsy',
    'lb:cmyk-levels':    'lb-plugin-levels-cmyk',
    # 色相 / 饱和度
    'lb:hue-saturation': 'lb-plugin-hue-saturation',
    # HSL 八段色相
    'lb:hsl-bands':      'lb-plugin-hsl-bands',
    # 渐变映射
    'lb:gradient-map':   'lb-plugin-gradient-map',
    # AgX 色调映射
    'lb:agx':            'lb-plugin-agx',
    # 替换颜色
    'lb:replace-color':  'lb-plugin-replace-color',
    # 点颜色
    'lb:point-color':    'lb-plugin-point-color',
    # 黑白 / black & white
    'lb:rgb-domain-grayscale': 'lb-plugin-black-white',
    # 通道混合器 / channel mixer
    'lb:channel-mixer-plus':   'lb-plugin-channel-mixer',
    # 清晰度 / 去朦胧
    'lb:clarity-dehaze':       'lb-plugin-clarity-dehaze',
    # 可选颜色
    'lb:cmyk-primary-correction': 'lb-plugin-cmyk-primary-correction',
    # 曲线八支（Lab / LCh / HSV / HSB / HSI / HSY / CMYK + LCh Pull）
    'lb:lab-curves':     'lb-plugin-curves-lab',
    'lb:lch-curves':     'lb-plugin-curves-lch',
    'lb:hsv-curves':     'lb-plugin-curves-hsv',
    'lb:hsb-curves':     'lb-plugin-curves-hsb',
    'lb:hsi-curves':     'lb-plugin-curves-hsi',
    'lb:hsy-curves':     'lb-plugin-curves-hsy',
    'lb:cmyk-curves':    'lb-plugin-curves-cmyk',
    'lb:lch-pull':       'lb-plugin-curves-lchpull',
    # 镜头校正
    'lb:lens-correction': 'lb-plugin-lens-correction',
    # 照片滤镜
    'lb:xyz-multiply':    'lb-plugin-photo-filter',
    # 分离色调
    'lb:color-grading':   'lb-plugin-split-tone',
    # 网格变形 / 木偶变形（网格串存在滤镜里，重开读回同一张网）
    'lb:mesh-warp':       'lb-plugin-mesh-warp',
    'lb:puppet-warp':     'lb-plugin-puppet-warp',
    # 图层样式（十效果全挂在这条滤镜上，重开时 props_to_style 读回同一套）
    'lb:layer-style':     'lb-plugin-layer-style',
    # 最大/最小值（形态学；重开时 load_state 读回同一套参数）
    'lb:max-min':         'lb-plugin-max-min',
}


def stack(drawable):
    """图层上属于我们的滤镜，栈顶在前。

    栈顶 = 最后挂上去的那条，也是滤镜列表里最上面那一行。返回
    [(算子名, GimpDrawableFilter), ...]。
    """
    out = []
    try:
        filters = drawable.get_filters()
    except Exception:
        return out
    for filt in filters:
        try:
            op = filt.get_operation_name()
        except Exception:
            continue
        if op and op.startswith('lb:'):
            out.append((op, filt))
    return out


def target(op):
    """算子的插件过程名；没有对应插件时返回 None。"""
    return TARGETS.get(op)
