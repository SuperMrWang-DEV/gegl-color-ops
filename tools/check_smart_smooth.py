#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""智能磨皮：数学层回归（不需要 GIMP、不需要显卡）。

跑法：python tools/check_smart_smooth.py

验的是 _shared/smart_smooth_math.py 的语义：
  · 肤色选区：典型肤色为 1，蓝天/绿叶/灰白/暗部为 0；
  · 严格度越高，选区只会更窄，不会把别处收进来；
  · 平坦皮肤一点都不磨；皮肤上的暗斑/亮斑会被磨；
  · 非皮肤区域即使有同样的斑，也完全不动；
  · 五官护栏能压住大边缘；阈值/增益单调；alpha 原样保留；
  · 蒙版字节落在 0…255，恒等混合逐字节还原。
"""

import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "plugin", "_shared"))

import smart_smooth_math as SM                              # noqa: E402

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
    px = bytearray()
    for _ in range(w * h):
        px.extend((rgb[0], rgb[1], rgb[2], alpha))
    return bytes(px)


def spot(w=40, h=40, rgb=(210, 170, 150), patch=(150, 120, 90),
         cx=20, cy=20, r=3, alpha=255):
    px = bytearray(flat(w, h, rgb, alpha))
    for y in range(h):
        for x in range(w):
            if (x - cx) ** 2 + (y - cy) ** 2 <= r * r:
                j = (y * w + x) * 4
                px[j:j + 3] = bytes(patch)
    return bytes(px)


def half_edge(w=40, h=40, left=(210, 170, 150), right=(10, 10, 10)):
    px = bytearray()
    for y in range(h):
        for x in range(w):
            px.extend((left if x < w // 2 else right) + (255,))
    return bytes(px)


def grad(px, w=40, h=40):
    total, n = 0.0, 0
    for y in range(h - 1):
        for x in range(w - 1):
            i = (y * w + x) * 4
            total += abs(px[i] - px[i + 4]) + abs(px[i] - px[i + w * 4])
            n += 2
    return total / n


# ---- 1. 基础工具 ------------------------------------------------------------

section("1. 基础工具")
ok("clamp 下界", SM.clamp(-1.0) == 0.0)
ok("clamp 上界", SM.clamp(2.0) == 1.0)
ok("clamp 区间内", SM.clamp(0.37) == 0.37)
ok("smoothstep(0)=0", SM.smoothstep(0.0) == 0.0)
ok("smoothstep(1)=1", SM.smoothstep(1.0) == 1.0)
ok("smoothstep(0.5)=0.5", abs(SM.smoothstep(0.5) - 0.5) < 1e-12)
ok("band 区间内为 1", SM.band(0.6, 0.5, 0.7, 0.02) == 1.0)
ok("band 区间外为 0", SM.band(0.8, 0.5, 0.7, 0.02) == 0.0)
ok("band 软边单调", SM.band(0.51, 0.5, 0.7, 0.02) < SM.band(0.53, 0.5, 0.7, 0.02))

# ---- 2. YCrCb 转换 ----------------------------------------------------------

section("2. YCrCb")
skin_y, skin_cr, skin_cb = SM.rgb_to_ycrcb(flat(1, 1, (210, 170, 150)))
ok("肤色 Cr 落在肤色团内", 0.53 < skin_cr[0] < 0.72, skin_cr[0])
ok("肤色 Cb 落在肤色团内", 0.30 < skin_cb[0] < 0.50, skin_cb[0])
ok("亮度归一化", 0.0 <= skin_y[0] <= 1.0, skin_y[0])
sky_y, sky_cr, sky_cb = SM.rgb_to_ycrcb(flat(1, 1, (100, 150, 220)))
ok("蓝天 Cr 不在肤色团内", not (0.53 < sky_cr[0] < 0.72), sky_cr[0])
ok("蓝天 Cb 不在肤色团内", not (0.30 < sky_cb[0] < 0.50), sky_cb[0])
grey_y, grey_cr, grey_cb = SM.rgb_to_ycrcb(flat(1, 1, (128, 128, 128)))
ok("中性灰 Cr 居中", abs(grey_cr[0] - 0.5) < 1e-6, grey_cr[0])
ok("中性灰 Cb 居中", abs(grey_cb[0] - 0.5) < 1e-6, grey_cb[0])

# ---- 3. 肤色选区 ------------------------------------------------------------

section("3. 肤色选区")
m_skin = SM.skin_mask(flat(1, 1, (210, 170, 150)), 1, 1)[0]
m_sky = SM.skin_mask(flat(1, 1, (100, 150, 220)), 1, 1)[0]
m_leaf = SM.skin_mask(flat(1, 1, (80, 160, 70)), 1, 1)[0]
m_grey = SM.skin_mask(flat(1, 1, (128, 128, 128)), 1, 1)[0]
m_white = SM.skin_mask(flat(1, 1, (255, 255, 255)), 1, 1)[0]
m_dark = SM.skin_mask(flat(1, 1, (60, 40, 30)), 1, 1)[0]
m_lips = SM.skin_mask(flat(1, 1, (190, 90, 90)), 1, 1)[0]
ok("典型肤色被选中", m_skin > 0.8, m_skin)
ok("蓝天被排除", m_sky < 0.05, m_sky)
ok("绿叶被排除", m_leaf < 0.05, m_leaf)
ok("中性灰被排除", m_grey < 0.05, m_grey)
ok("纯白被排除", m_white < 0.05, m_white)
ok("很暗的棕黑被排除", m_dark < 0.1, m_dark)
ok("红唇被压低", m_lips < m_skin * 0.5, (m_lips, m_skin))
ok("关掉唇部保护会变白", SM.skin_mask(flat(1, 1, (190, 90, 90)), 1, 1,
                                  lip_guard=0.0)[0] > m_lips)
loose = SM.skin_mask(flat(1, 1, (230, 190, 160)), 1, 1, strictness=0.0)[0]
tight = SM.skin_mask(flat(1, 1, (230, 190, 160)), 1, 1, strictness=1.0)[0]
ok("严格度不会放大选区", tight <= loose + 1e-12, (tight, loose))

# ---- 4. 平坦皮肤 / 恒等 -----------------------------------------------------

section("4. 平坦皮肤与恒等")
base = flat()
tex_flat = SM.texture_mask(base, 40, 40)
mask_flat = SM.smart_mask(base, 40, 40)
ok("平坦皮肤纹理为 0", max(tex_flat) < 1e-6, max(tex_flat))
ok("平坦皮肤蒙版为 0", max(mask_flat) < 1e-6, max(mask_flat))
_, out_flat = SM.smooth(base, 40, 40)
ok("平坦皮肤逐字节不变", out_flat == base)
ok("alpha 原样保留", all(out_flat[i] == base[i] for i in range(3, len(base), 4)))

# ---- 5. 皮肤上的斑 ----------------------------------------------------------

section("5. 皮肤上的斑")
spotted = spot()
mask_spot = SM.smart_mask(spotted, 40, 40)
center = mask_spot[20 * 40 + 20]
corner = mask_spot[3 * 40 + 3]
ok("暗斑处蒙版更白", center > corner + 0.1, (center, corner))
ok("平坦处蒙版近黑", corner < 0.02, corner)
_, out_spot = SM.smooth(spotted, 40, 40)
ok("磨皮后梯度能量下降", grad(out_spot) < grad(spotted),
   (grad(spotted), grad(out_spot)))
ok("斑中心被拉近周围", abs(out_spot[(20 * 40 + 20) * 4] - 210) <
   abs(spotted[(20 * 40 + 20) * 4] - 210))
bright = spot(patch=(245, 235, 220))
mask_bright = SM.smart_mask(bright, 40, 40)
ok("亮斑也会被抓到", mask_bright[20 * 40 + 20] > 0.05,
   mask_bright[20 * 40 + 20])

# ---- 6. 皮肤外完全不动 ------------------------------------------------------

section("6. 皮肤外")
blue_spot = spot(rgb=(100, 150, 220), patch=(60, 100, 170))
mask_blue = SM.smart_mask(blue_spot, 40, 40)
ok("蓝天上的斑不磨", max(mask_blue) < 0.02, max(mask_blue))
_, out_blue = SM.smooth(blue_spot, 40, 40)
ok("蓝天逐字节不变", out_blue == blue_spot)
grey_spot = spot(rgb=(128, 128, 128), patch=(80, 80, 80))
ok("灰底上的斑不磨", max(SM.smart_mask(grey_spot, 40, 40)) < 0.02)
alpha_spot = spot(alpha=128)
_, out_alpha = SM.smooth(alpha_spot, 40, 40)
ok("半透明图层 alpha 不动",
   all(out_alpha[i] == 128 for i in range(3, len(out_alpha), 4)))

# ---- 7. 五官护栏 ------------------------------------------------------------

section("7. 五官护栏")
edge_img = half_edge()
edge_open = SM.texture_mask(edge_img, 40, 40, preserve=0.0)
edge_guard = SM.texture_mask(edge_img, 40, 40, preserve=1.0)
idx = 19 * 40 + 14
ok("大边缘在护栏关闭时会被磨", edge_open[idx] > 0.02, edge_open[idx])
ok("护栏把大边缘压下去", edge_guard[idx] < edge_open[idx] * 0.6,
   (edge_open[idx], edge_guard[idx]))
ok("护栏不改变平坦处", abs(edge_guard[3 * 40 + 3] - edge_open[3 * 40 + 3]) < 1e-6)

# ---- 8. 阈值 / 增益 / 出口 --------------------------------------------------

section("8. 参数与出口")
m_low = SM.smart_mask(spotted, 40, 40, threshold=0.0)
m_high = SM.smart_mask(spotted, 40, 40, threshold=0.20)
ok("阈值抬高涂得更少", sum(m_high) < sum(m_low), (sum(m_low), sum(m_high)))
m_weak = SM.smart_mask(spotted, 40, 40, gain=0.5)
m_strong = SM.smart_mask(spotted, 40, 40, gain=8.0)
ok("增益加大涂得更狠", sum(m_strong) > sum(m_weak), (sum(m_weak), sum(m_strong)))
by = SM.mask_to_bytes([0.0, 0.5, 1.0, -1.0, 2.0])
ok("蒙版字节落在 0…255", by == bytearray([0, 128, 255, 0, 255]), list(by))
hi, mean, painted = SM.stats(mask_spot)
ok("stats 最大值合理", 0.0 < hi <= 1.0, hi)
ok("stats 均值合理", 0.0 <= mean <= 1.0, mean)
ok("stats 覆盖比例合理", 0.0 <= painted <= 1.0, painted)
base_px = bytes((10, 20, 30, 255))
ref_px = bytes((200, 210, 220, 255))
ok("blend alpha=0 恒等", SM.blend_by_mask(base_px, ref_px, [0.0]) == base_px)
ok("blend alpha=1 全换", SM.blend_by_mask(base_px, ref_px, [1.0]) == ref_px)
ok("blend alpha=0.5 居中",
   abs(SM.blend_by_mask(base_px, ref_px, [0.5])[0] - 105) <= 1)

# ---- 9. 插件装配 ------------------------------------------------------------

section("9. 插件装配")
src = open(os.path.join(ROOT, "plugin", "smart-smooth",
                        "smart-smooth.py"), encoding="utf-8").read()
ok("注册了 PDB 过程", "lb-plugin-smart-smooth" in src)
ok("菜单在 Retouch/Classic", "SuperMrWang/Retouch/Classic" in src)
ok("用了 shared 数学层", "smart_smooth_math" in src)
ok("在工作分辨率算蒙版", "RP.work_size" in src)
ok("蒙版可画笔编辑", "set_edit_mask(True)" in src)
ok("用 PDB 对话框", "_dialog_run" in src)
ok("暴露五官保护参数", 'get_property("preserve")' in src)

print("\n" + "=" * 60)
if FAIL:
    print("失败 %d 项 / 通过 %d 项" % (len(FAIL), PASS))
    for f in FAIL:
        print("  - %s" % f)
    sys.exit(1)
print("全部通过：%d 项检查" % PASS)
