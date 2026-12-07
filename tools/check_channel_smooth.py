#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""蓝通道磨皮：数学层回归（不需要 GIMP、不需要显卡）。

跑法：python tools/check_channel_smooth.py

验的是 _shared/channel_smooth_math.py 的语义：
  · 平坦皮肤：蓝通道没有局部突变 → 蒙版全黑 → 一点都不磨；
  · 暗斑（痘印）：蓝通道局部变暗 → 蒙版在那里亮 → 磨皮结果被平滑；
  · 亮斑不算瑕疵：经典通道磨皮找的是「比周围暗」，纯亮斑不涂；
  · alpha 原样保留：磨皮只动 RGB；
  · 蒙版字节落在 0…255、smoothstep 混合单调；
  · 盒式模糊半径 0 是恒等；阈值抬高会让涂到的像素变少。
这些错了 GIMP 一声不响，只会给你一张「磨过头 / 没磨到」的图。
"""

import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "plugin", "_shared"))

import channel_smooth_math as CS                            # noqa: E402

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


def flat(w=40, h=40, rgb=(210, 170, 150), alpha=255):
    """一张平坦肤色的 RGBA。"""
    px = bytearray()
    for _ in range(w * h):
        px.extend((rgb[0], rgb[1], rgb[2], alpha))
    return bytes(px)


def with_spot(w=40, h=40, rgb=(210, 170, 150), spot=(150, 120, 90),
              cx=20, cy=20, r=3):
    """平坦肤色 + 中央一个暗斑（痘印）。"""
    px = bytearray(flat(w, h, rgb))
    for y in range(h):
        for x in range(w):
            if (x - cx) ** 2 + (y - cy) ** 2 <= r * r:
                j = (y * w + x) * 4
                px[j:j + 3] = bytes(spot)
    return bytes(px)


# ---- 蓝通道提取 -------------------------------------------------------------

section("蓝通道提取")
w = h = 40
px = flat(w, h, (210, 170, 150))
blue = CS.blue_channel(px, w * h)
ok("平坦图蓝通道 = B/255", abs(blue[0] - 150 / 255.0) < 1e-9, blue[0])
ok("蓝通道长度 = 像素数", len(blue) == w * h)
px2 = with_spot(w, h)
blue2 = CS.blue_channel(px2, w * h)
ok("暗斑处蓝通道更低", blue2[20 * w + 20] < blue2[0] - 0.1)

# ---- 盒式模糊 ---------------------------------------------------------------

section("盒式模糊")
vals = [1.0] * (w * h)
blur0 = CS.box_blur(vals, w, h, 0)
ok("半径 0 恒等", blur0 == vals)
mid = [0.0] * (w * h)
mid[20 * w + 20] = 1.0
blurred = CS.box_blur(mid, w, h, 4)
ok("单点脉冲被摊开", 0.0 < blurred[20 * w + 20] < 1.0)
ok("脉冲峰低于原值", blurred[20 * w + 20] < 1.0)
ok("远处几乎为 0", blurred[2 * w + 2] < 0.01)
ok("模糊后总量守恒", abs(sum(blurred) - sum(mid)) < 1e-6,
   (sum(blurred), sum(mid)))

# ---- 瑕疵蒙版：平坦 vs 暗斑 -------------------------------------------------

section("瑕疵蒙版")
mask_flat = CS.blemish_mask(blue, w, h, 6, 0.035, 3.0, 0.5)
ok("平坦图蒙版全黑", max(mask_flat) == 0.0, max(mask_flat))
mask_spot = CS.blemish_mask(blue2, w, h, 6, 0.035, 3.0, 0.5)
ok("暗斑处蒙版亮", mask_spot[20 * w + 20] > 0.3, mask_spot[20 * w + 20])
ok("暗斑外蒙版为黑", mask_spot[2 * w + 2] == 0.0)
hi, mean, painted = CS.stats(mask_spot)
ok("stats 峰值与最大值一致", abs(hi - max(mask_spot)) < 1e-12)
ok("stats 覆盖率在 0…1", 0.0 <= painted <= 1.0)
ok("stats 均值在 0…峰值", 0.0 <= mean <= hi + 1e-12)

# 亮斑：比周围亮，mono 通道磨皮不该涂
bright = bytearray(flat(w, h, (210, 170, 150)))
for y in range(h):
    for x in range(w):
        if (x - 20) ** 2 + (y - 20) ** 2 <= 9:
            j = (y * w + x) * 4
            bright[j:j + 3] = bytes((235, 205, 190))
blue_bright = CS.blue_channel(bytes(bright), w * h)
mask_bright = CS.blemish_mask(blue_bright, w, h, 6, 0.035, 3.0, 0.5)
ok("纯亮斑不涂", max(mask_bright) == 0.0, max(mask_bright))

# ---- 阈值 / 增益 / 柔化 -----------------------------------------------------

section("阈值 / 增益 / 柔化")
m_low = CS.blemish_mask(blue2, w, h, 6, 0.02, 3.0, 0.5)
m_high = CS.blemish_mask(blue2, w, h, 6, 0.20, 3.0, 0.5)
ok("阈值抬高 → 涂得更少", sum(m_high) < sum(m_low),
   (sum(m_high), sum(m_low)))
g_lo = CS.blemish_mask(blue2, w, h, 6, 0.035, 1.0, 0.5)
g_hi = CS.blemish_mask(blue2, w, h, 6, 0.035, 8.0, 0.5)
ok("增益加大 → 蒙版更白", g_hi[20 * w + 20] > g_lo[20 * w + 20])
m_lin = CS.blemish_mask(blue2, w, h, 6, 0.035, 3.0, 0.0)
m_smooth = CS.blemish_mask(blue2, w, h, 6, 0.035, 3.0, 1.0)
ok("smoothstep 值域仍在 0…1", 0.0 <= min(m_smooth) and max(m_smooth) <= 1.0)
ok("柔化后峰值不为负", m_smooth[20 * w + 20] >= 0.0)
ok("线性 vs 柔化都涂到同一处",
   m_lin[20 * w + 20] > 0 and m_smooth[20 * w + 20] > 0)

# ---- 蒙版字节 ---------------------------------------------------------------

section("蒙版字节")
mb = CS.mask_to_bytes(mask_spot)
ok("字节长度 = 像素数", len(mb) == w * h)
ok("字节值 ≤ 255", max(mb) <= 255)
ok("平坦处字节为 0", mb[2 * w + 2] == 0)
ok("暗斑处字节 > 0", mb[20 * w + 20] > 0)

# ---- 磨皮结果 ---------------------------------------------------------------

section("磨皮结果")
smoothed = CS.smooth_rgb(px2, w, h, 6)
ok("平滑图长度不变", len(smoothed) == len(px2))
ok("alpha 原样保留",
   all(smoothed[i * 4 + 3] == px2[i * 4 + 3] for i in range(w * h)))
mask, out = CS.smooth(px2, w, h, 6, 0.035, 3.0, 0.5)
j = (20 * w + 20) * 4
ok("暗斑处像素被改变", tuple(out[j:j + 3]) != tuple(px2[j:j + 3]),
   (tuple(out[j:j + 3]), tuple(px2[j:j + 3])))
j2 = (2 * w + 2) * 4
ok("平坦处像素不动", tuple(out[j2:j2 + 3]) == tuple(px2[j2:j2 + 3]))
ok("smooth 一步与分步蒙版一致", mask == mask_spot)

mask_flat_only, out_flat = CS.smooth(px, w, h, 6, 0.035, 3.0, 0.5)
ok("平坦图磨皮 = 原图", out_flat == px)

# blend_by_mask 边界
b = CS.blend_by_mask(px2, smoothed, [0.0] * (w * h), w * h)
ok("蒙版全黑 → 原图", b == px2)
b1 = CS.blend_by_mask(px2, smoothed, [1.0] * (w * h), w * h)
ok("蒙版全白 → 平滑图", b1 == smoothed)
half = CS.blend_by_mask(px2, smoothed, [0.5] * (w * h), w * h)
j3 = (2 * w + 2) * 4
ok("半透明混合落在两者之间",
   px2[j3] <= half[j3] <= smoothed[j3] or smoothed[j3] <= half[j3] <= px2[j3])

# ---- 插件源码结构断言 -------------------------------------------------------

section("插件源码结构")
src = open(os.path.join(ROOT, "plugin", "channel-smooth", "channel-smooth.py"),
           encoding="utf-8").read()
ok("注册了 PDB 过程", "lb-plugin-channel-smooth" in src)
ok("菜单在 Retouch/Classic", "SuperMrWang/Retouch/Classic" in src)
ok("挂了非破坏高斯模糊滤镜", "RP.append_blur" in src)
ok("写了瑕疵蒙版", "write_mask_pixels" in src)
ok("在工作分辨率算蒙版", "RP.work_size" in src)
ok("用了 shared 数学层", "channel_smooth_math" in src)
ok("蒙版可画笔编辑", "set_edit_mask(True)" in src)

print("\n" + "=" * 60)
if FAIL:
    print("失败 %d 项 / 通过 %d 项" % (len(FAIL), PASS))
    for f in FAIL:
        print("  - %s" % f)
    sys.exit(1)
print("全部通过：%d 项检查" % PASS)
