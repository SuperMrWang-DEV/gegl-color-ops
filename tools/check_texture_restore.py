#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""质感还原数学层回归（无需 GIMP）。"""

import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'plugin', '_shared'))

import texture_restore_math as TR  # noqa: E402

passed = 0
failed = 0


def ok(name, cond, extra=None):
    global passed, failed
    if cond:
        passed += 1
        print("PASS %s" % name)
    else:
        failed += 1
        print("FAIL %s %s" % (name, "" if extra is None else extra))


def solid(w, h, rgb, alpha=255):
    px = bytearray()
    for _ in range(w * h):
        px.extend(rgb)
        px.append(alpha)
    return bytes(px)


def half(w, h, left, right):
    px = bytearray()
    for _y in range(h):
        for x in range(w):
            px.extend(left if x < w // 2 else right)
            px.append(255)
    return bytes(px)


def noise(w, h, base, amp):
    px = bytearray()
    for y in range(h):
        for x in range(w):
            d = amp if (x + y) % 2 == 0 else -amp
            px.extend((max(0, min(255, base[0] + d)),
                       max(0, min(255, base[1] + d)),
                       max(0, min(255, base[2] + d)), 255))
    return bytes(px)


print("[1] detail_amplitude")
w = h = 32
flat = solid(w, h, (210, 170, 150))
a = TR.detail_amplitude(flat, w, h, 2)
ok("平坦图幅度恒 0", max(a) < 1e-9, max(a))
ok("平坦图长度 = 像素数", len(a) == w * h)

step = half(w, h, (210, 170, 150), (10, 10, 10))
a_step = TR.detail_amplitude(step, w, h, 2)
mid = [(y * w + x, a_step[y * w + x]) for y in range(8, 24) for x in (15, 16)]
ok("大边缘幅度大", max(v for _, v in mid) > 0.25, max(v for _, v in mid))

fine = noise(w, h, (210, 170, 150), 8)
a_fine = TR.detail_amplitude(fine, w, h, 2)
ok("细纹理幅度小", max(a_fine) < 0.12, max(a_fine))
ok("细纹理幅度 > 0", max(a_fine) > 0.01, max(a_fine))

# 红痘：亮度变化不大但红通道突变
red = bytearray()
for y in range(h):
    for x in range(w):
        v = (210, 90, 90) if (x - 16) ** 2 + (y - 16) ** 2 < 9 else (210, 170, 150)
        red.extend(v)
        red.append(255)
a_red = TR.detail_amplitude(bytes(red), w, h, 2)
ok("色度瑕疵被幅度抓住", a_red[16 * w + 16] > 0.12, a_red[16 * w + 16])

# 固定频率的细纹理：半径越大幅度越小（阶跃不适用——半径越大残差带越宽）
a_r2 = TR.detail_amplitude(fine, w, h, 6)
ok("半径越大幅度越小", max(a_r2) < max(a_fine),
   (max(a_fine), max(a_r2)))

try:
    TR.detail_amplitude(b'\x00' * 8, w, h, 2)
    ok("短输入报错", False)
except ValueError:
    ok("短输入报错", True)


print("[2] texture_mask")
amps = [0.0, 0.02, 0.035, 0.06, 0.09, 0.12, 0.15, 0.3, 1.0]
m = TR.texture_mask(amps, pore=0.035, protect=0.15, softness=0.5)
ok("毛孔幅度全保留", m[0] == 1.0 and m[1] == 1.0 and m[2] == 1.0, m[:3])
ok("瑕疵幅度全压掉", m[6] == 0.0 and m[7] == 0.0 and m[8] == 0.0, m[6:])
ok("中间单调不增", all(m[i] >= m[i + 1] for i in range(len(m) - 1)), m)
ok("蒙版范围 0…1", all(0.0 <= v <= 1.0 for v in m), m)
m_soft = TR.texture_mask(amps, 0.035, 0.15, softness=1.0)
ok("softness 不改变端点", m_soft[0] == 1.0 and m_soft[-1] == 0.0)
ok("softness 收紧保留区", m_soft[4] <= m[4], (m[4], m_soft[4]))
m_all = TR.texture_mask([0.0] * 5, 0.035, 0.15)
ok("全毛孔蒙版全白", all(v == 1.0 for v in m_all))
m_none = TR.texture_mask([1.0] * 5, 0.035, 0.15)
ok("全瑕疵蒙版全黑", all(v == 0.0 for v in m_none))
ok("protect 自动高于 pore", TR.texture_mask([0.5], 0.2, 0.01)[0] == 0.0)


print("[3] combine_mask")
tex = [1.0, 0.5, 0.0]
skin = [1.0, 0.5, 0.0]
ok("skin=None 恒等", TR.combine_mask(tex, None) == tex)
ok("乘性合成", TR.combine_mask(tex, skin) == [1.0, 0.25, 0.0])
ok("肤色全 0 时全压", TR.combine_mask(tex, [0.0] * 3) == [0.0] * 3)
try:
    TR.combine_mask(tex, [1.0])
    ok("长度不一致报错", False)
except ValueError:
    ok("长度不一致报错", True)


print("[4] mask_to_bytes / stats")
b = TR.mask_to_bytes([0.0, 0.5, 1.0, 2.0, -1.0])
ok("字节长度", len(b) == 5)
ok("端点 0 / 255", b[0] == 0 and b[2] == 255, list(b))
ok("中值 128", b[1] == 128, b[1])
ok("越界截断", b[3] == 255 and b[4] == 0, list(b))
hi, mean, painted = TR.stats([0.0, 0.5, 1.0, 1.0])
ok("stats 最大值", hi == 1.0)
ok("stats 均值", abs(mean - 0.625) < 1e-9, mean)
ok("stats 覆盖率", abs(painted - 0.5) < 1e-9, painted)
ok("空蒙版 stats", TR.stats([]) == (0.0, 0.0, 0.0))


print("[5] 端到端语义：毛孔留、瑕疵压")
scene = bytearray()
for y in range(h):
    for x in range(w):
        d = 8 if (x + y) % 2 == 0 else -8
        if abs(x - 8) < 3 and abs(y - 8) < 3:
            px = (210, 90, 90)
        elif abs(x - 24) < 3 and abs(y - 24) < 3:
            px = (20, 20, 20)
        else:
            px = (210 + d, 170 + d, 150 + d)
        scene.extend(px)
        scene.append(255)
amps = TR.detail_amplitude(bytes(scene), w, h, 2)
mask = TR.texture_mask(amps, 0.035, 0.15)
ok("普通皮肤纹理保留", mask[16 * w + 16] > 0.5, mask[16 * w + 16])
ok("红痘被压", mask[8 * w + 8] < 0.3, mask[8 * w + 8])
ok("黑斑被压", mask[24 * w + 24] < 0.3, mask[24 * w + 24])

print("\n%d passed, %d failed" % (passed, failed))
sys.exit(1 if failed else 0)
