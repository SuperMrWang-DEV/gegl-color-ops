#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""出环形色板的四格对照图：四种色系，各截一张真窗口，拼成 2×2。

    python tools/make_ring_shots.py [输出.png] [基色hex]

用真窗口截图而不是离屏渲染 —— 截图里下拉框、状态栏、按钮都是真的，
出文档和视频素材时不用担心「图上是这样、实际不是」。
"""

import os
import subprocess
import sys

from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
GIMP = os.environ.get('LB_GIMP') or r'D:/fastsoftware/GIMP 3/bin/gimp-console-3.2.exe'

MODES = [('macaron', '马卡龙（粉彩 · 全色相）'),
         ('morandi', '莫兰迪（灰调 · 低饱和）'),
         ('mono', '单色（同色相 · 浓淡）'),
         ('triad', '三角色（120° 三等分）')]

FONT = os.environ.get('LB_FONT') or r'C:/Windows/Fonts/msyh.ttc'


def shoot(mode, base, out):
    env = dict(os.environ)
    env['LB_RING_ROOT'] = ROOT
    env['LB_RING_MODE'] = mode
    env['LB_RING_BASE'] = base
    env['LB_RING_PNG'] = out
    cmd = [GIMP, '-i', '-c', '-d', '-f', '--batch-interpreter=python-fu-eval',
           '-b', "exec(open(r'%s').read())"
           % os.path.join(HERE, 'show_ring_gui.py').replace('\\', '/'),
           '--quit']
    res = subprocess.run(cmd, env=env, stdout=subprocess.PIPE,
                         stderr=subprocess.STDOUT, timeout=180)
    if not os.path.exists(out):
        tail = res.stdout.decode('utf-8', 'replace').strip().splitlines()[-4:]
        raise SystemExit('截图失败 %s:\n%s' % (mode, '\n'.join(tail)))
    return out


def main(argv):
    out = argv[1] if len(argv) > 1 else os.path.join(
        ROOT, 'outputs', 'ring-palette-modes.png')
    base = argv[2] if len(argv) > 2 else '#3E6B8A'

    shots = []
    for mode, label in MODES:
        p = os.path.join(ROOT, 'outputs', 'ring-%s-w.png' % mode)
        print('· %s' % mode, flush=True)
        shots.append((shoot(mode, base, p), label))

    imgs = [Image.open(p).convert('RGB') for p, _ in shots]
    w = max(i.width for i in imgs)
    h = max(i.height for i in imgs)
    pad, gap, bar = 18, 14, 26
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
