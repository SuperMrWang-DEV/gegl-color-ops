#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""出超级色板的四格对照图：四种色系，各截一张真窗口，拼成 2×2。

    python tools/make_palette_shots.py [输出.png] [基色hex]

四种色系各起一次 gimp-console（每次 ~8 秒），用真窗口截图而不是离屏渲染 ——
截图里连下拉框、状态栏、hover 高亮都是真的，出文档和视频素材时不用担心
「图上是这样、实际不是」。
"""

import os
import subprocess
import sys

from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
GIMP = os.environ.get('LB_GIMP') or r'D:/fastsoftware/GIMP 3/bin/gimp-console-3.2.exe'

MODES = [('mono', '单色（同色相 · 浓淡）'),
         ('analogous', '类似色（相邻色相）'),
         ('complement', '互补色（基色 + 补色）'),
         ('triad', '三角色（120° 三等分）')]

FONT = os.environ.get('LB_FONT') or r'C:/Windows/Fonts/msyh.ttc'


def shoot(mode, base, out):
    env = dict(os.environ)
    env['LB_PALETTE_ROOT'] = ROOT
    env['LB_PALETTE_MODE'] = mode
    env['LB_PALETTE_BASE'] = base
    env['LB_PALETTE_PNG'] = out
    cmd = [GIMP, '-i', '-c', '-d', '-f', '--batch-interpreter=python-fu-eval',
           '-b', "exec(open(r'%s').read())"
           % os.path.join(HERE, 'show_palette_gui.py').replace('\\', '/'),
           '--quit']
    res = subprocess.run(cmd, env=env, stdout=subprocess.PIPE,
                         stderr=subprocess.STDOUT, timeout=180)
    if not os.path.exists(out):
        tail = res.stdout.decode('utf-8', 'replace').strip().splitlines()[-4:]
        raise SystemExit('截图失败 %s:\n%s' % (mode, '\n'.join(tail)))
    return out


def main(argv):
    out = argv[1] if len(argv) > 1 else os.path.join(
        ROOT, 'outputs', 'super-palette-modes.png')
    base = argv[2] if len(argv) > 2 else '#3E6B8A'

    shots = []
    for mode, label in MODES:
        p = os.path.join(ROOT, 'outputs', 'pal-%s.png' % mode)
        print('· %s' % mode, flush=True)
        shots.append((shoot(mode, base, p), label))

    imgs = [Image.open(p).convert('RGB') for p, _ in shots]
    w = max(i.width for i in imgs)
    pad, gap, bar = 18, 14, 26
    h = max(i.height for i in imgs)
    W = pad * 2 + w * 2 + gap
    H = pad * 2 + (h + bar) * 2 + gap
    canvas = Image.new('RGB', (W, H), (247, 248, 250))
    draw = ImageDraw.Draw(canvas)
    try:
        font = ImageFont.truetype(FONT, 16)
    except Exception:
        font = ImageFont.load_default()

    for idx, (img, (_mode, label)) in enumerate(zip(imgs, shots)):
        col, row = idx % 2, idx // 2
        x = pad + col * (w + gap)
        y = pad + row * (h + bar + gap)
        draw.text((x, y + 4), label, fill=(40, 44, 52), font=font)
        canvas.paste(img, (x, y + bar))

    os.makedirs(os.path.dirname(out), exist_ok=True)
    canvas.save(out)
    print('OK %s  %dx%d' % (out, W, H))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
