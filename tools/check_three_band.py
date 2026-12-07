#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""三频分离数学层回归（无需 GIMP）。"""

import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'plugin', '_shared'))

import three_band_math as TB  # noqa: E402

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


def scene_img(w, h):
    """左边肤色 + 中间暗斑 + 右边蓝天 + 细纹理。"""
    px = bytearray()
    for y in range(h):
        for x in range(w):
            d = 8 if (x + y) % 2 == 0 else -8
            if x < w // 2:
                v = (210 + d, 170 + d, 150 + d)
                if (x - 12) ** 2 + (y - 12) ** 2 < 16:
                    v = (120 + d, 90 + d, 80 + d)
            else:
                v = (100 + d, 150 + d, 220 + d)
            px.extend(max(0, min(255, c)) for c in v)
            px.append(255)
    return bytes(px)


print("[1] 恒等")
w = h = 40
flat = solid(w, h, (200, 160, 140))
L, M, H = TB.three_bands(flat, w, h, 16, 4)
ok("平坦图误差为 0", TB.recombine_error(L, M, H, flat) < 1e-9,
   TB.recombine_error(L, M, H, flat))
ok("低频 = 原图", abs(L[0] - 200 / 255.0) < 1e-9, L[0])
ok("中频 = 中灰", abs(M[0] - 0.5) < 1e-9, M[0])
ok("高频 = 中灰", abs(H[0] - 0.5) < 1e-9, H[0])

scene = scene_img(w, h)
L2, M2, H2 = TB.three_bands(scene, w, h, 16, 4)
err = TB.recombine_error(L2, M2, H2, scene)
ok("复杂图严格恒等", err < 1e-9, err)
ok("recombine 逐像素 = 原图",
   max(abs(TB.recombine(L2, M2, H2)[i * 3 + c] - scene[i * 4 + c] / 255.0)
       for i in range(w * h) for c in range(3)) < 1e-9)

print("[2] 三段能量分工")
eL = TB.grad_energy_band(L2, w, h)
eM = TB.grad_energy_band(M2, w, h)
eH = TB.grad_energy_band(H2, w, h)
ok("低频带最平", eL < eM and eL < eH, (eL, eM, eH))
ok("高频带最活跃", eH > eM, (eM, eH))
ok("三段长度正确", len(L2) == len(M2) == len(H2) == w * h * 3)

# 高频在暗斑和蓝天边缘处偏离中灰
spot = 12 * w + 12
boundary = 20 * w + 20
ok("高频在暗斑处有值", abs(H2[spot * 3] - 0.5) > 0.05,
   H2[spot * 3])
ok("高频在蓝/肤边界有值", abs(H2[boundary * 3] - 0.5) > 0.05,
   H2[boundary * 3])

print("[3] 皮肤选区")
skin = [1.0 if i < w * h // 2 else 0.0 for i in range(w * h)]
Ls, Ms, Hs = TB.three_bands(scene, w, h, 16, 4, skin)
ok("皮肤选区下仍严格恒等", TB.recombine_error(Ls, Ms, Hs, scene) < 1e-9,
   TB.recombine_error(Ls, Ms, Hs, scene))
bg = (w * h - 1) * 3
ok("背景低频 = 原图", abs(Ls[bg] - scene[(w * h - 1) * 4] / 255.0) < 1e-9)
ok("背景中频 = 中灰", abs(Ms[bg] - 0.5) < 1e-9)
ok("背景高频 = 中灰", abs(Hs[bg] - 0.5) < 1e-9)
fg = (12 * w + 12) * 3
ok("皮肤中频随明暗起伏", abs(Ms[fg] - 0.5) > 0.01, Ms[fg])

skin0 = [0.0] * (w * h)
L0, M0, H0 = TB.three_bands(scene, w, h, 16, 4, skin0)
ok("全 0 选区恒等", TB.recombine_error(L0, M0, H0, scene) < 1e-9)
ok("全 0 选区三层 = 原图/中灰/中灰",
   max(abs(L0[i * 3] - scene[i * 4] / 255.0) for i in range(w * h)) < 1e-9
   and max(abs(M0[i * 3] - 0.5) for i in range(w * h)) < 1e-9)

print("[4] 参数校验")
try:
    TB.three_bands(flat, w, h, 4, 8)
    ok("r_mid >= r_large 报错", False)
except ValueError:
    ok("r_mid >= r_large 报错", True)
try:
    TB.blur_channels(b'\x00' * 8, w, h, 4)
    ok("短输入报错", False)
except ValueError:
    ok("短输入报错", True)

print("[5] 转 RGBA")
rgba = TB.bands_to_rgba(L2, w * h)
ok("RGBA 长度", len(rgba) == w * h * 4)
ok("alpha 全 255", all(rgba[i * 4 + 3] == 255 for i in range(w * h)))
ok("低频像素落在 0…255", all(0 <= v <= 255 for v in rgba))

print("\n%d passed, %d failed" % (passed, failed))
sys.exit(1 if failed else 0)
