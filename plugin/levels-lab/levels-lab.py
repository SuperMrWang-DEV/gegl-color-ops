#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""===========================================================================
 SuperMrWang · Lab 色阶（UI）
 ---------------------------------------------------------------------------
 purpose   给 lb:lab-levels 套一个 PS 版式的对话框：L / a / b 三个分量，
           每个分量输入黑 / 输入灰 / 输入白 + 输出黑 / 输出白。
           对话框本体在 _shared/levels_ui.py，这里只交分量表。

 量程      L 0…100（输入黑上限 95、输入白下限 5，照抄算子的 value_range）；
           a / b −128…127（输入黑上限 120、输入白下限 −120）。
           写超范围 GEGL 会整条丢弃，不是钳位。

 菜单      SuperMrWang → Levels → LAB Levels → Lab 色阶（UI）…
           SuperMrWang → Levels → LAB Levels → Lab 色阶（UI）…

 license   GPL-3.0-or-later，见工程根目录 LICENSE
 ==========================================================================="""

import os
import sys

import gi
gi.require_version('Gimp', '3.0')
gi.require_version('Gegl', '0.4')
from gi.repository import Gimp, Gegl        # noqa: E402

Gegl.init()

_HERE = os.path.dirname(os.path.abspath(__file__))
for _cand in (os.path.join(_HERE, '_shared'),
              os.path.normpath(os.path.join(_HERE, '..', '_shared'))):
    if os.path.isdir(_cand):
        sys.path.insert(0, _cand)
        break

from lb_i18n import _                       # noqa: E402
import levels_ui as LU                      # noqa: E402

SPEC = {
    'op': 'lb:lab-levels',
    'menu_dir': 'Levels/LAB Levels',
    'proc': 'lb-plugin-levels-lab',
    'title': _("Lab Levels"),
    'menu': _("Lab Levels (UI)..."),
    'hist': 'lab',
    'comps': [
        # prefix 大小写必须照抄 ops/lab-levels.c：那边是 L_in_black（大写 L），
        # GObject 层就是 L-in-black。LCh 那边是小写 l_in_black，别抄混。
        LU.lightness_lab('L', _("Lightness L")),
        LU.axis('a', _("a (green–magenta)"), 'a'),
        LU.axis('b', _("b (blue–yellow)"), 'b'),
    ],
    'doc': _("Component levels in CIE Lab (D50): lightness, then the two "
             "chroma axes. Each component has input black / grey / white and "
             "output black / white. a and b pivot about the neutral axis, so "
             "the gamma control is a midtone colour cast. Attached as a "
             "non-destructive filter on layers; written into pixels on masks "
             "and channels."),
    'blurb': _("Lab levels with a per-component histogram, laid out like the "
               "classic Levels dialog."),
}


class LabLevelsPlugin(LU.LevelsBase):
    SPEC = SPEC


if __name__ == '__main__':
    Gimp.main(LabLevelsPlugin.__gtype__, sys.argv)
