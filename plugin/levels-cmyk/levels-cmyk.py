#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""===========================================================================
 SuperMrWang · CMYK 色阶（UI）
 ---------------------------------------------------------------------------
 purpose   给 lb:cmyk-levels 套对话框：C / M / Y / K 四个分量。
           直方图走 babl 的 "CMYK float"——和算子同一份分色，不是自己从 RGB
           按 1−R 猜的（那样 K 会差一大截）。

 量程      四个分量都是 0…100（% 墨量）。

 菜单      SuperMrWang → Levels → CMYK Levels → CMYK 色阶（UI）…
           SuperMrWang → Levels → CMYK Levels → CMYK 色阶（UI）…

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
    'op': 'lb:cmyk-levels',
    'menu_dir': 'Levels/CMYK Levels',
    'proc': 'lb-plugin-levels-cmyk',
    'title': _("CMYK Levels"),
    'menu': _("CMYK Levels (UI)..."),
    'hist': 'cmyk',
    'comps': [
        LU.linear('c', _("Cyan C"), 0.0, 100.0, 'cyan'),
        LU.linear('m', _("Magenta M"), 0.0, 100.0, 'magenta'),
        LU.linear('y', _("Yellow Y"), 0.0, 100.0, 'yellow'),
        LU.linear('k', _("Black K"), 0.0, 100.0, 'ink'),
    ],
    'doc': _("Ink levels for the four CMYK plates (babl separation, not ICC). "
             "Each plate has input black / grey / white and output black / "
             "white."),
    'blurb': _("CMYK plate levels with a per-plate histogram, laid out like "
               "the classic Levels dialog."),
}


class CmykLevelsPlugin(LU.LevelsBase):
    SPEC = SPEC


if __name__ == '__main__':
    Gimp.main(CmykLevelsPlugin.__gtype__, sys.argv)
