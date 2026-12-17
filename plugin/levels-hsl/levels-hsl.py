#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""===========================================================================
 SuperMrWang · HSL 色阶（UI）
 ---------------------------------------------------------------------------
 purpose   给 lb:hsl-levels 套对话框：H / S / L 三个分量。

 量程      H 0…360（度，环形）、S 与 L 0…100（%）。

 菜单      SuperMrWang → Levels → HSL Levels → HSL 色阶（UI）…
           SuperMrWang → Levels → HSL Levels → HSL 色阶（UI）…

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
    'op': 'lb:hsl-levels',
    'menu_dir': 'Levels/HSL Levels',
    'proc': 'lb-plugin-levels-hsl',
    'title': _("HSL Levels"),
    'menu': _("HSL Levels (UI)..."),
    'hist': 'hsl',
    'comps': [
        LU.linear('h', _("Hue H"), 0.0, 360.0, 'hue'),
        LU.linear('s', _("Saturation S"), 0.0, 100.0, 'sat'),
        LU.linear('l', _("Lightness L"), 0.0, 100.0, 'gray'),
    ],
    'doc': _("Component levels in HSL: hue circular, saturation and lightness "
             "linear. Each component has input black / grey / white and output "
             "black / white."),
    'blurb': _("HSL levels with a per-component histogram, laid out like the "
               "classic Levels dialog."),
}


class HslLevelsPlugin(LU.LevelsBase):
    SPEC = SPEC


if __name__ == '__main__':
    Gimp.main(HslLevelsPlugin.__gtype__, sys.argv)
