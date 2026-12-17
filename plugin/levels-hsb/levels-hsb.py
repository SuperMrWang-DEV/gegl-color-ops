#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""===========================================================================
 SuperMrWang · HSB 色阶（UI）
 ---------------------------------------------------------------------------
 purpose   给 lb:hsb-levels 套对话框：H / S / B 三个分量（B 即 HSV 的 V）。

 量程      H 0…360（度，环形）、S 与 B 0…100（%）。

 菜单      SuperMrWang → Levels → HSB Levels → HSB 色阶（UI）…
           SuperMrWang → Levels → HSB Levels → HSB 色阶（UI）…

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
    'op': 'lb:hsb-levels',
    'menu_dir': 'Levels/HSB Levels',
    'proc': 'lb-plugin-levels-hsb',
    'title': _("HSB Levels"),
    'menu': _("HSB Levels (UI)..."),
    'hist': 'hsv',
    'comps': [
        LU.linear('h', _("Hue H"), 0.0, 360.0, 'hue'),
        LU.linear('s', _("Saturation S"), 0.0, 100.0, 'sat'),
        LU.linear('b', _("Brightness B"), 0.0, 100.0, 'gray'),
    ],
    'doc': _("Component levels in HSB (HSV): hue circular, saturation and "
             "brightness linear. Each component has input black / grey / white "
             "and output black / white."),
    'blurb': _("HSB levels with a per-component histogram, laid out like the "
               "classic Levels dialog."),
}


class HsbLevelsPlugin(LU.LevelsBase):
    SPEC = SPEC


if __name__ == '__main__':
    Gimp.main(HsbLevelsPlugin.__gtype__, sys.argv)
