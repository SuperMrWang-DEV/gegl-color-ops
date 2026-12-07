#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""高反差保留锐化数学层回归（无需 GIMP）。"""

import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'plugin', '_shared'))

import highpass_sharpen_math as HS  # noqa: E402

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


def solid(w, h, rgb):
    px = bytearray()
    for _ in range(w * h):
        px.extend(rgb)
        px.append(255)
    return bytes(px)


def half(w, h, left, right):
    px = bytearray()
    for _y in range(h):
        for x in range(w):
            px.extend(left if x < w // 2 else right)
            px.append(255)
    return bytes(px)


def texture(w, h, base=(200, 170, 150), amp=12):
    px = bytearray()
    for y in range(h):
        for x in range(w):
            d = amp if (x + y) % 2 == 0 else -amp
            px.extend(max(0, min(255, c + d)) for c in base)
            px.append(255)
    return bytes(px)


print("[1] 高通层")
w = h = 32
flat = solid(w, h, (200, 170, 150))
d_flat = HS.highpass_detail(flat, w, h, 2)
ok("平坦区高通 = 中灰 0.5", max(abs(v - 0.5) for v in d_flat) < 1e-9,
   max(abs(v - 0.5) for v in d_flat))
ok("高通长度 n*3", len(d_flat) == w * h * 3)

step = half(w, h, (220, 190, 170), (40, 30, 25))
d_step = HS.highpass_detail(step, w, h, 2)
i = (16 * w + 16) * 3
ok("阶跃边缘高通偏离中灰", abs(d_step[i] - 0.5) > 0.2, d_step[i])
ok("远离边缘处仍近中灰", abs(d_step[(5 * w + 5) * 3] - 0.5) < 0.02,
   d_step[(5 * w + 5) * 3])

print("[2] 混合恒等")
src_flat = HS.src_to_bands(flat, w * h)
out = HS.sharpen(src_flat, [0.5] * len(src_flat), 1.0)
ok("中灰高通 + Overlay = 恒等",
   max(abs(out[k] - src_flat[k]) for k in range(len(src_flat))) < 1e-9)
out_s = HS.sharpen(src_flat, [0.5] * len(src_flat), 1.0, mode="softlight")
ok("中灰高通 + Softlight = 恒等",
   max(abs(out_s[k] - src_flat[k]) for k in range(len(src_flat))) < 1e-9)
ok("强度 0 = 恒等",
   max(abs(HS.sharpen(src_flat, d_step, 0.0)[k] - src_flat[k])
       for k in range(len(src_flat))) < 1e-9)

print("[3] 叠加/柔光语义")
base = 0.7
blend = 0.8
ok("Overlay 提亮高光区", HS.overlay(base, blend) > base,
   (HS.overlay(base, blend), base))
ok("Overlay 压暗暗部区", HS.overlay(0.3, 0.2) < 0.3, HS.overlay(0.3, 0.2))
ok("Softlight 比 Overlay 温和",
   abs(HS.softlight(base, blend) - base) < abs(HS.overlay(base, blend) - base),
   (HS.softlight(base, blend), HS.overlay(base, blend)))
ok("混合结果落在 0…1",
   all(0.0 <= HS.overlay(b / 10.0, x / 10.0) <= 1.0
       for b in range(11) for x in range(11)))
ok("Softlight 落在 0…1",
   all(0.0 <= HS.softlight(b / 10.0, x / 10.0) <= 1.0
       for b in range(11) for x in range(11)))

print("[4] 锐化生效")
tex = texture(w, h)
src = HS.src_to_bands(tex, w * h)
d = HS.highpass_detail(tex, w, h, 2)
sharp = HS.sharpen(src, d, 1.0)
e_src = HS.grad_energy(src, w, h)
e_sharp = HS.grad_energy(sharp, w, h)
ok("锐化后梯度能量上升", e_sharp > e_src * 1.1, (e_src, e_sharp))
half_out = HS.sharpen(src, d, 0.5)
e_half = HS.grad_energy(half_out, w, h)
ok("强度越大越锐", e_sharp > e_half > e_src, (e_src, e_half, e_sharp))
ok("锐化结果落在 0…1", all(0.0 <= v <= 1.0 for v in sharp))

print("[5] 蒙版保护皮肤")
skin = [1.0 if x < w // 2 else 0.0
        for y in range(h) for x in range(w)]
protect = HS.invert_mask(skin)
ok("保护蒙版 = 1 − 肤色", protect[0] == 0.0 and protect[w - 1] == 1.0,
   (protect[0], protect[w - 1]))
masked = HS.sharpen(src, d, 1.0, protect)
skin_i = (16 * w + 8) * 3
non_i = (16 * w + 24) * 3
ok("皮肤侧不被锐化",
   max(abs(masked[skin_i + c] - src[skin_i + c]) for c in range(3)) < 1e-9)
ok("非皮肤侧被锐化",
   max(abs(masked[non_i + c] - src[non_i + c]) for c in range(3)) > 1e-3,
   [masked[non_i + c] - src[non_i + c] for c in range(3)])

print("[6] 参数校验 / 字节")
try:
    HS.sharpen([0.0], [0.5, 0.5, 0.5], 1.0)
    ok("长度不一致报错", False)
except ValueError:
    ok("长度不一致报错", True)
try:
    HS.highpass_detail(b'\x00' * 8, w, h, 2)
    ok("短输入报错", False)
except ValueError:
    ok("短输入报错", True)
b = HS.mask_to_bytes([0.0, 0.5, 1.0, 2.0, -1.0])
ok("蒙版字节 0/128/255/截断", list(b) == [0, 128, 255, 255, 0], list(b))
hi, mean, painted = HS.stats([0.0, 0.5, 1.0, 1.0])
ok("stats 正确", hi == 1.0 and abs(mean - 0.625) < 1e-9 and painted == 0.5)

print("\n%d passed, %d failed" % (passed, failed))
sys.exit(1 if failed else 0)
