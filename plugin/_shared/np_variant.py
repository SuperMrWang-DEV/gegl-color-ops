#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""===========================================================================
 SuperMrWang · 「NoPreview」变体的命名约定 / naming for no-preview variants
 ---------------------------------------------------------------------------
 参数类插件（黑白、通道混合、可选颜色、清晰度…）的对话框左边/右边挂一张
 缩略图。缩略图每改一个滑块就重算一次，大图上就是几十毫秒；而真正要看效果
 的人本来就盯着主画布。所以除了带预览的入口，再注册一个同参数、不跑预览的
  入口。

 这个模块只放「两个变体怎么命名」，不碰 Gtk、不碰 Gimp：每个插件都要用同一
 套后缀和同一句话，别各自拼一种写法。

    PROC = 'lb-plugin-black-white'
    def do_query_procedures(self):   return NPV.variants(PROC)
    def do_create_procedure(self, name):
        compact = NPV.is_nopreview(name)
        procedure.set_menu_label(NPV.label(_("Black & White (UI)..."), compact))
    def run(...):
        show_dialog(..., compact=NPV.is_nopreview(procedure.get_name()))

 变体共用同一份 build_dialog，只有 compact 这一个开关不同——不做两份实现。

 license   GPL-3.0-or-later，见工程根目录 LICENSE
 ==========================================================================="""

NP_SUFFIX = '-nopreview'

try:
    from lb_i18n import _        # noqa: F811
except Exception:
    def _(s):
        return s


def variants(name):
    """一个过程名 → 两个：原样 + 无预览版。"""
    return [name, name + NP_SUFFIX]


def is_nopreview(name):
    return bool(name) and str(name).endswith(NP_SUFFIX)


def base(name):
    """无预览版名 → 原过程名；普通版原样返回。"""
    name = str(name or '')
    return name[:-len(NP_SUFFIX)] if name.endswith(NP_SUFFIX) else name


def title(text, compact):
    """对话框标题：无预览版缀一句，用户一眼知道点的是哪一个。"""
    return '%s — %s' % (text, _("No Preview")) if compact else text


def label(label, compact):
    """菜单名：普通版保持原样，无预览版在后面缀同一句话。

    label 是各插件原来那句（'Black & White (UI)...' / '清晰度 / 去朦胧（UI）…'），
    不重写它——重写就等于给每种语言再造一条 msgid，而这句话本来就翻译过。
    """
    return '%s — %s' % (label, _("No Preview")) if compact else label
