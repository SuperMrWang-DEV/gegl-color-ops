#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""===========================================================================
 SuperMrWang · HSI 色阶（UI）
 ---------------------------------------------------------------------------
 purpose   给 lb:hsi-levels 套对话框：H / S / I 三个分量。
           babl 没有 HSI 格式，直方图用 numpy 照 common/color-levels.h 的
           公式算（I 取三通道均值、S = 1 − min/I、色相用余弦定义）。

 量程      H 0…360（度，环形）、S 与 I 0…100（%）。

 菜单      SuperMrWang → Levels → HSI Levels → HSI 色阶（UI）…
           SuperMrWang → Levels → HSI Levels → HSI 色阶（UI）…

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
    'op': 'lb:hsi-levels',
    'menu_dir': 'Levels/HSI Levels',
    'proc': 'lb-plugin-levels-hsi',
    'title': _("HSI Levels"),
    'menu': _("HSI Levels (UI)..."),
    'hist': 'hsi',
    'comps': [
        LU.linear('h', _("Hue H"), 0.0, 360.0, 'hue'),
        LU.linear('s', _("Saturation S"), 0.0, 100.0, 'sat'),
        LU.linear('i', _("Intensity I"), 0.0, 100.0, 'gray'),
    ],
    'doc': _("Component levels in HSI: hue circular (cosine definition), "
             "saturation and intensity linear. Each component has input black "
             "/ grey / white and output black / white."),
    'blurb': _("HSI levels with a per-component histogram, laid out like the "
               "classic Levels dialog."),
}


class HsiLevelsPlugin(LU.LevelsBase):
    SPEC = SPEC


if __name__ == '__main__':
    Gimp.main(HsiLevelsPlugin.__gtype__, sys.argv)
