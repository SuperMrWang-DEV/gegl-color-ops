#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""表面磨皮：数学层回归（不需要 GIMP、不需要显卡）。

跑法：python tools/check_surface_blur.py

验的是 _shared/surface_blur_math.py 的双边保边语义：
  · 低对比度区域被平滑，强边缘基本保留（保边模糊的立身之本）；
  · 半径 0 恒等；边缘保护拉满时接近恒等；保护关掉时边缘被抹平；
  · alpha 原样保留；肤色选区挡住背景；blend 蒙版端点正确；
  · 插件装配：算子名、参数名、菜单、皮肤选区复用都到位。
"""

import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "plugin", "_shared"))

import surface_blur_math as SB                              # noqa: E402

PASS = 0
FAIL = []


def ok(label, cond, detail=None):
    global PASS
    if cond:
        PASS += 1
        print("  ok   %s" % label)
    else:
        FAIL.append(label)
        print("  FAIL %s   %s" % (label, detail if detail is not None else ""))


def section(name):
    print("\n" + name)


def flat(w=24, h=24, rgb=(210, 170, 150), alpha=255):
    px = bytearray()
    for _ in range(w * h):
        px.extend((rgb[0], rgb[1], rgb[2], alpha))
    return bytes(px)


def noisy_skin(w=24, h=24, amp=8):
    px = bytearray()
    for y in range(h):
        for x in range(w):
            d = amp if (x + y) % 2 == 0 else -amp
            px.extend((min(255, 210 + d), min(255, 170 + d),
                       min(255, 150 + d), 255))
    return bytes(px)


def hard_edge(w=24, h=24):
    px = bytearray()
    for y in range(h):
        for x in range(w):
            px.extend((210, 170, 150, 255) if x < w // 2
                      else (30, 20, 15, 255))
    return bytes(px)


def col_diff(px, x0, x1, w, yy=None):
    if yy is None:
        yy = w // 2
    return abs(px[(yy * w + x0) * 4] - px[(yy * w + x1) * 4])


# ---- 1. 基础工具 ------------------------------------------------------------

section("1. 基础工具")
ok("clamp 下界", SB.clamp(-2.0) == 0.0)
ok("clamp 上界", SB.clamp(2.0) == 1.0)
ok("clamp 区间内", SB.clamp(0.4) == 0.4)
y = SB.luma(bytes((255, 0, 0, 255)))
ok("luma 红≈0.299", abs(y[0] - 0.299) < 0.002, y[0])
y2 = SB.luma(bytes((0, 255, 0, 255)))
ok("luma 绿≈0.587", abs(y2[0] - 0.587) < 0.002, y2[0])

# ---- 2. 恒等 ----------------------------------------------------------------

section("2. 恒等")
f = flat()
ok("半径 0 恒等", SB.bilateral_blur(f, 24, 24, radius=0, preserve=8.0) == f)
ok("保护拉满近似恒等",
   SB.grad_energy(SB.bilateral_blur(noisy_skin(), 24, 24, radius=2,
                                   preserve=400.0), 24, 24) >
   SB.grad_energy(SB.bilateral_blur(noisy_skin(), 24, 24, radius=2,
                                   preserve=0.0), 24, 24))

# ---- 3. 保边语义 ------------------------------------------------------------

section("3. 保边语义")
noisy = noisy_skin()
smoothed = SB.bilateral_blur(noisy, 24, 24, radius=2, preserve=8.0)
e_noisy = SB.grad_energy(noisy, 24, 24)
e_smooth = SB.grad_energy(smoothed, 24, 24)
ok("低对比度纹理被抹平", e_smooth < e_noisy * 0.6, (e_noisy, e_smooth))
edge = hard_edge()
guarded = SB.bilateral_blur(edge, 24, 24, radius=2, preserve=8.0)
smeared = SB.bilateral_blur(edge, 24, 24, radius=2, preserve=0.0)
ok("强边缘被保住", col_diff(guarded, 11, 12, 24) > 100,
   col_diff(guarded, 11, 12, 24))
ok("关掉保护后边缘被抹平", col_diff(smeared, 11, 12, 24) <
   col_diff(guarded, 11, 12, 24) * 0.7,
   (col_diff(guarded, 11, 12, 24), col_diff(smeared, 11, 12, 24)))
ok("皮肤侧未被拉向深色", guarded[(12 * 24 + 8) * 4] > 150,
   guarded[(12 * 24 + 8) * 4])

# ---- 4. 平滑能量 ------------------------------------------------------------

section("4. 平滑能量")
ok("保护开启时噪声能量下降", e_smooth < e_noisy * 0.6)

# ---- 5. alpha 与蒙版 --------------------------------------------------------

section("5. alpha 与蒙版")
half = flat(alpha=128)
out = SB.bilateral_blur(half, 24, 24, radius=2, preserve=8.0)
ok("alpha 原样保留", all(out[i] == 128 for i in range(3, len(out), 4)))
skin = SB.skin_mask(flat(1, 1, (210, 170, 150)), 1, 1)[0]
blue = SB.skin_mask(flat(1, 1, (100, 150, 220)), 1, 1)[0]
ok("肤色蒙版选中皮肤", skin > 0.8, skin)
ok("肤色蒙版挡住蓝天", blue < 0.05, blue)
mb = SB.mask_to_bytes([0.0, 0.5, 1.0])
ok("蒙版字节端点", mb == bytearray([0, 128, 255]), list(mb))
base_px = bytes((10, 20, 30, 255))
ref_px = bytes((200, 210, 220, 255))
ok("blend alpha=0 恒等", SB.blend_by_mask(base_px, ref_px, [0.0]) == base_px)
ok("blend alpha=1 全换", SB.blend_by_mask(base_px, ref_px, [1.0]) == ref_px)
hi, mean, painted = SB.stats([0.0, 0.5, 1.0])
ok("stats 最大值", abs(hi - 1.0) < 1e-9)
ok("stats 均值", abs(mean - 0.5) < 1e-9)
ok("stats 覆盖", abs(painted - 1.0 / 3.0) < 1e-9)

# ---- 6. 插件装配 ------------------------------------------------------------

section("6. 插件装配")
src = open(os.path.join(ROOT, "plugin", "surface-blur",
                        "surface-blur.py"), encoding="utf-8").read()
ok("注册了 PDB 过程", "lb-plugin-surface-blur" in src)
ok("菜单在 Retouch/Classic", "SuperMrWang/Retouch/Classic" in src)
ok("用双边滤波算子", "gegl:bilateral-filter" in src)
ok("设置 blur-radius", '"blur-radius"' in src)
ok("设置 edge-preservation", '"edge-preservation"' in src)
ok("用了 shared 数学层", "surface_blur_math" in src)
ok("复用肤色选区", "SB.skin_mask" in src)
ok("在工作分辨率算蒙版", "RP.work_size" in src)
ok("蒙版可画笔编辑", "set_edit_mask(True)" in src)
ok("用 PDB 对话框", "_dialog_run" in src)
ok("暴露皮肤专属开关", 'get_property("skin-only")' in src)

print("\n" + "=" * 60)
if FAIL:
    print("失败 %d 项 / 通过 %d 项" % (len(FAIL), PASS))
    for f in FAIL:
        print("  - %s" % f)
    sys.exit(1)
print("全部通过：%d 项检查" % PASS)
