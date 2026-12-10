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
TARGETS = {
    'lb:levels':         'lb-plugin-levels',
    'lb:lab-levels':     'lb-plugin-levels-lab',
    'lb:lch-levels':     'lb-plugin-levels-lch',
    'lb:hsl-levels':     'lb-plugin-levels-hsl',
    'lb:hsb-levels':     'lb-plugin-levels-hsb',
    'lb:hsi-levels':     'lb-plugin-levels-hsi',
    'lb:hsy-levels':     'lb-plugin-levels-hsy',
    'lb:cmyk-levels':    'lb-plugin-levels-cmyk',
    'lb:hue-saturation': 'lb-plugin-hue-saturation',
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
