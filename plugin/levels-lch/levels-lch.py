#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""===========================================================================
 SuperMrWang · LCh 色阶（UI）
 ---------------------------------------------------------------------------
 purpose   给 lb:lch-levels 套对话框：L / C / H 三个分量。色相是环形的，
           对话框里仍按 0…360 线性分桶与定位，算子内部走环形 LUT。

 量程      L 0…100、C 0…132（sRGB 全色域）、H 0…360（度）。

 菜单      SuperMrWang → Levels → LCH Levels → LCh 色阶（UI）…
           SuperMrWang → Levels → LCH Levels → LCh 色阶（UI）…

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
    'op': 'lb:lch-levels',
    'menu_dir': 'Levels/LCH Levels',
    'proc': 'lb-plugin-levels-lch',
    'title': _("LCh Levels"),
    'menu': _("LCh Levels (UI)..."),
    'hist': 'lch',
    'comps': [
        LU.linear('l', _("Lightness L"), 0.0, 100.0, 'gray'),
        LU.linear('c', _("Chroma C"), 0.0, 132.0, 'sat'),
        LU.linear('h', _("Hue H"), 0.0, 360.0, 'hue'),
    ],
    'doc': _("Component levels in CIE LCh(ab) (D50): lightness and chroma "
             "linear, hue circular. Touching chroma never shifts hue. Each "
             "component has input black / grey / white and output black / "
             "white."),
    'blurb': _("LCh levels with a per-component histogram, laid out like the "
               "classic Levels dialog."),
}


class LchLevelsPlugin(LU.LevelsBase):
    SPEC = SPEC


if __name__ == '__main__':
    Gimp.main(LchLevelsPlugin.__gtype__, sys.argv)
