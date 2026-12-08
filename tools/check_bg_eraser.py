#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""背景橡皮擦：数学层回归（不需要 GIMP）。

跑法：python tools/check_bg_eraser.py
"""

import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "plugin", "_shared"))

import key_math as KM                                       # noqa: E402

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
    print("\n== %s ==" % name)


def canvas(w, h, bg=(245, 245, 245), disc=None, hole=None):
    """造一张 RGBA：纯色底 + 可选实心圆 + 可选圆内的同色小洞。"""
    data = bytearray(w * h * 4)
    for y in range(h):
        for x in range(w):
            i = (y * w + x) * 4
            data[i:i + 4] = bytes((bg[0], bg[1], bg[2], 255))
    if disc:
        cx, cy, r, col = disc
        for y in range(h):
            for x in range(w):
                if (x - cx) ** 2 + (y - cy) ** 2 < r * r:
                    i = (y * w + x) * 4
                    data[i:i + 4] = bytes((col[0], col[1], col[2], 255))
    if hole:
        cx, cy, r = hole
        for y in range(h):
            for x in range(w):
                if (x - cx) ** 2 + (y - cy) ** 2 < r * r:
                    i = (y * w + x) * 4
                    data[i:i + 4] = bytes((bg[0], bg[1], bg[2], 255))
    return bytes(data)


# ---- 1. 颜色距离 -----------------------------------------------------------
section("1. redmean 距离")

ok("同色距离 0", KM.redmean(200, 100, 50, 200, 100, 50) == 0.0)
ok("灰阶差 30 → 约 30（刻度≈每通道差几级）",
   abs(KM.redmean(128, 128, 128, 158, 158, 158) - 30.0) < 1.5,
   KM.redmean(128, 128, 128, 158, 158, 158))
ok("绿通道比蓝通道更敏感（同差值下距离更大）",
   KM.redmean(0, 0, 0, 0, 40, 0) > KM.redmean(0, 0, 0, 0, 0, 40),
   (KM.redmean(0, 0, 0, 0, 40, 0), KM.redmean(0, 0, 0, 0, 0, 40)))
ok("黑白极值距离约 255",
   250 < KM.redmean(0, 0, 0, 255, 255, 255) < 262,
   KM.redmean(0, 0, 0, 255, 255, 255))
ok("距离对调换对称",
   KM.redmean(10, 200, 30, 200, 10, 250) == KM.redmean(200, 10, 250, 10, 200, 30))

# ---- 2. 背景色估计 ---------------------------------------------------------
section("2. 背景色估计")

W, H = 160, 100
img = canvas(W, H, bg=(240, 238, 235))
# 右边压一条黑色（模拟边框上压着主体），均值会被拖走，中位数不会
buf = bytearray(img)
for y in range(H):
    for x in range(W - 6, W):
        i = (y * W + x) * 4
        buf[i:i + 4] = bytes((0, 0, 0, 255))
est = KM.estimate_background(bytes(buf), W, H)
ok("边框上压着黑色也不被拖走（中位数）",
   all(abs(est[c] - (240, 238, 235)[c]) <= 3 for c in range(3)), est)
ok("纯色底估计得准", KM.estimate_background(img, W, H) == (240, 238, 235),
   KM.estimate_background(img, W, H))
ok("空图也不炸", KM.estimate_background(b"", 0, 0) == (128, 128, 128))

# ---- 3. 距离图 / alpha 曲线 ------------------------------------------------
section("3. alpha 曲线")

lut = KM.alpha_lut(22, 8)
ok("容差以内全擦（alpha 0）", lut[22] == 0, lut[22])
ok("容差+软边以外全留（alpha 255）", lut[30] == 255, lut[30])
ok("中间是平滑过渡，不是跳变", 0 < lut[26] < 255, lut[26])
ok("曲线单调不减", all(lut[i] <= lut[i + 1] for i in range(255)))
ok("smoothstep 中点约 128", 110 < KM.alpha_lut(0, 100)[50] < 145,
   KM.alpha_lut(0, 100)[50])
hard = KM.alpha_lut(20, 0)
ok("软边 0 时是硬判（只有 0 和 255）",
   set(hard) == {0, 255} and hard[20] == 0 and hard[21] == 255,
   (hard[20], hard[21]))
ok("容差 0 只擦完全一致的像素", KM.alpha_lut(0, 0)[0] == 0
   and KM.alpha_lut(0, 0)[1] == 255)
ok("容差 100 只擦到距离 100，纯黑对纯白仍保留",
   KM.alpha_lut(100, 0)[100] == 0 and KM.alpha_lut(100, 0)[101] == 255)

dist = KM.distance_map(img, W, H, (240, 238, 235))
ok("距离图长度对", len(dist) == W * H)
ok("纯色底的距离全 0", max(dist) == 0, max(dist))
ok("apply_lut 走 translate（等价逐值查表）",
   KM.apply_lut(bytes([0, 22, 26, 30, 255]), lut) ==
   bytes([lut[0], lut[22], lut[26], lut[30], lut[255]]))

# ---- 4. 连通域 -------------------------------------------------------------
section("4. 连通域（只擦连到画布边缘的）")

w2, h2 = 40, 30
cand = bytearray(w2 * h2)
for y in range(h2):
    for x in range(w2):
        # 左边一条通到边缘，右边一个孤立方块
        if x < 8 or (20 <= x < 28 and 10 <= y < 20):
            cand[y * w2 + x] = 1
region = KM.flood_from_border(bytes(cand), w2, h2)
ok("连到边缘的那片被选中", region[5 * w2 + 2] == 1)
ok("孤立方块不会被选中", region[15 * w2 + 24] == 0)
ok("空白候选集不炸", KM.flood_from_border(bytes(w2 * h2), w2, h2) ==
   bytes(w2 * h2))
full = KM.flood_from_border(bytes(b"\x01" * (w2 * h2)), w2, h2)
ok("全选候选 → 整张连通", full.count(1) == w2 * h2)

# 边框一圈 + 中间一个孤立方块：方块与边框只隔 1 px，仍然不该被连上
cand2 = bytearray(w2 * h2)
for y in range(h2):
    for x in range(w2):
        if x < 2 or y < 2 or x >= w2 - 2 or y >= h2 - 2:
            cand2[y * w2 + x] = 1
        if 8 <= x < 16 and 8 <= y < 16:
            cand2[y * w2 + x] = 1
reg2 = KM.flood_from_border(bytes(cand2), w2, h2)
ok("边框整圈连通", reg2[0] == 1 and reg2[(h2 - 1) * w2 + w2 - 1] == 1)
ok("只隔 1 px 的孤立块不连通", reg2[10 * w2 + 10] == 0)
# 再打通一条 1 px 的走廊，方块就应该被连上
cand3 = bytearray(cand2)
for x in range(2, 9):
    cand3[10 * w2 + x] = 1
reg3 = KM.flood_from_border(bytes(cand3), w2, h2)
ok("打通 1 px 走廊后就连上了", reg3[10 * w2 + 10] == 1)

# ---- 5. 主流程 -------------------------------------------------------------
section("5. key_alpha 主流程")

w3, h3 = 120, 80
scene = canvas(w3, h3, disc=(60, 40, 25, (200, 40, 40)),
               hole=(60, 40, 7))
a_contig, info1 = KM.key_alpha(scene, w3, h3, tolerance=22, softness=8,
                               contiguous=True)
a_free, info2 = KM.key_alpha(scene, w3, h3, tolerance=22, softness=8,
                             contiguous=False)
ok("自动估到背景色", info1["background"] == (245, 245, 245),
   info1["background"])
ok("连通模式：角落被擦掉", a_contig[0] == 0)
ok("连通模式：主体保留", a_contig[40 * w3 + 75] == 255)
ok("连通模式：主体内部同色小洞**不**被擦穿", a_contig[40 * w3 + 60] == 255)
ok("不限制模式：小洞也被擦掉", a_free[40 * w3 + 60] == 0)
ok("连通模式擦得比不限制少",
   info1["erased_ratio"] < info2["erased_ratio"],
   (info1["erased_ratio"], info2["erased_ratio"]))
ok("擦除比例在合理区间",
   0.5 < info1["erased_ratio"] < 0.95, info1["erased_ratio"])

# 保护前景色：前景色 = 主体的红，protected 后主体更完整（这里主体本来就完整，
# 所以用「不限制 + 保护红」验证小洞之外没有连带擦除）
a_guard, _ = KM.key_alpha(scene, w3, h3, tolerance=60, softness=0,
                          contiguous=False, fg=(200, 40, 40), protect=40)
ok("保护前景色：主体抗住大容差", a_guard[40 * w3 + 75] == 255,
   a_guard[40 * w3 + 75])
ok("保护前景色：背景照样擦", a_guard[0] == 0)

# 指定背景色（取样=前景色那条路）
a_fg, info3 = KM.key_alpha(scene, w3, h3, bg=(245, 245, 245), tolerance=22,
                           softness=8, contiguous=True)
ok("手动指定背景色与自动估色结果一致", a_fg == a_contig)

# ---- 6. 性能与边界 ---------------------------------------------------------
section("6. 性能 / 边界")

big = canvas(400, 300, disc=(200, 150, 90, (30, 60, 200)))
t0 = time.time()
KM.key_alpha(big, 400, 300, tolerance=22, softness=8, contiguous=True)
dt = time.time() - t0
ok("400×300 纯 Python < 1.5 s（当前 %.2fs）" % dt, dt < 1.5, dt)

ok("1×1 图不炸", len(KM.key_alpha(bytes((255, 255, 255, 255)), 1, 1,
                                  bg=(255, 255, 255))[0]) == 1)
ok("软边为负也不炸", min(KM.alpha_lut(10, -5)) == 0)
ok("距离图端点夹在 0..255", max(KM.distance_map(
    bytes((0, 0, 0, 255, 255, 255, 255, 255)), 2, 1, (0, 0, 0))) <= 255)

# ---- 7. 源码约束 -----------------------------------------------------------
section("7. 插件源码约束")

import re                                                  # noqa: E402
plug = open(os.path.join(ROOT, "plugin", "bg-eraser", "bg-eraser.py"),
            encoding="utf-8").read()
kmath = open(os.path.join(ROOT, "plugin", "_shared", "key_math.py"),
             encoding="utf-8").read()
ok("擦像素走 gimp-drawable-edit-clear（不在 Python 里乘 alpha）",
   "gimp-drawable-edit-clear" in plug)
ok("没有自己写羽化当软边", "selection-feather" not in plug)
ok("连通判据用「容差 + 软边」的外沿",
   "float(tolerance) + float(softness)" in kmath)
ok("注册了菜单项", "<Image>/SuperMrWang/Mask" in plug)
ok("三种输出都在", all(k in plug for k in ("OUT_PIXELS", "OUT_MASK",
                                          "OUT_SELECTION")))
ok("工作尺寸 0 = 自动（有 numpy 就原分辨率）",
   "def _auto_work" in plug and "KM.has_numpy()" in plug)
ok("前景色读的是 get_rgba_with_space（不是线性坐标的 get_rgba）",
   "get_rgba_with_space" in plug)
ok("参数名与 PDB 一致（tolerance/softness/protect/contiguous/sample）",
   all(('"%s"' % k) in plug for k in ("tolerance", "softness", "protect",
                                      "contiguous", "sample")))

print("\n" + "=" * 60)
if FAIL:
    print("失败 %d 项 / 通过 %d 项" % (len(FAIL), PASS))
    for f in FAIL:
        print("  - %s" % f)
    sys.exit(1)
print("全部通过：%d 项检查" % PASS)
