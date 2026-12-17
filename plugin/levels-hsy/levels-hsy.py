#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""===========================================================================
 SuperMrWang · HSY 色阶（UI）
 ---------------------------------------------------------------------------
 purpose   给 lb:hsy-levels 套对话框：H / S / Y 三个分量。
           Y 是 Rec.601 亮度（0.30R + 0.59G + 0.11B），S 是裸彩度 max−min。
           babl 没有 HSY 格式，直方图用 numpy 照 common/color-levels.h 算。

 量程      H 0…360（度，环形）、S 与 Y 0…100（%）。

 菜单      SuperMrWang → Levels → HSY Levels → HSY 色阶（UI）…
           SuperMrWang → Levels → HSY Levels → HSY 色阶（UI）…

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
    'op': 'lb:hsy-levels',
    'menu_dir': 'Levels/HSY Levels',
    'proc': 'lb-plugin-levels-hsy',
    'title': _("HSY Levels"),
    'menu': _("HSY Levels (UI)..."),
    'hist': 'hsy',
    'comps': [
        LU.linear('h', _("Hue H"), 0.0, 360.0, 'hue'),
        LU.linear('s', _("Saturation S"), 0.0, 100.0, 'sat'),
        LU.linear('y', _("Luma Y"), 0.0, 100.0, 'gray'),
    ],
    'doc': _("Component levels in HSY: hue circular, saturation is raw chroma, "
             "Y is Rec.601 luma. Each component has input black / grey / white "
             "and output black / white."),
    'blurb': _("HSY levels with a per-component histogram, laid out like the "
               "classic Levels dialog."),
}


class HsyLevelsPlugin(LU.LevelsBase):
    SPEC = SPEC


if __name__ == '__main__':
    Gimp.main(HsyLevelsPlugin.__gtype__, sys.argv)
