#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""选择主体：拆分数学层回归（纯 Python，无需 GIMP）。

    python tools/check_select_subject.py

测的是「整幅 alpha 怎么变成 N 张互不重叠的软蒙版」：腐蚀、连通域、面积闸、
软边归属。真 GIMP 那半（图层组 / 蒙版落在像素上）在 check_select_subject_gimp.py。
"""

import os
import random
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__))), "plugin", "_shared"))

import subject_math as SM

COUNT = [0]
FAILED = [0]


def ok(name, cond, detail=None):
    COUNT[0] += 1
    if cond:
        print("ok  %s" % name)
    else:
        FAILED[0] += 1
        print("FAIL %s  %r" % (name, detail))


# ---- 小工具 -----------------------------------------------------------------

def blank(w, h):
    return bytearray(w * h)


def rect(a, w, h, x0, y0, x1, y1, val=255):
    for y in range(max(0, y0), min(h, y1)):
        base = y * w
        for x in range(max(0, x0), min(w, x1)):
            a[base + x] = val


def brute_erode(binary, w, h, r):
    """朴素方形腐蚀（边界按「窗口截断」处理，和实现一致）。"""
    out = bytearray(w * h)
    for y in range(h):
        for x in range(w):
            hit = 1
            for dy in range(-r, r + 1):
                yy = y + dy
                if yy < 0 or yy >= h:
                    continue
                for dx in range(-r, r + 1):
                    xx = x + dx
                    if xx < 0 or xx >= w:
                        continue
                    if not binary[yy * w + xx]:
                        hit = 0
                        break
                if not hit:
                    break
            out[y * w + x] = hit
    return bytes(out)


def count_lit(mask):
    return sum(1 for v in mask if v)


# ---- 1. 腐蚀 ----------------------------------------------------------------

print("[1] 二值腐蚀")
random.seed(7)
for r in (1, 2, 3):
    w, h = 13, 11
    bits = bytearray(1 if random.random() < 0.55 else 0 for _ in range(w * h))
    got = SM.erode(bytes(bits), w, h, r)
    want = brute_erode(bits, w, h, r)
    ok("radius=%d 与朴素实现逐像素一致" % r, got == want,
       (sum(got), sum(want)))

full = bytes([1]) * (9 * 7)
ok("radius=0 原样返回", SM.erode(full, 9, 7, 0) == full)
ok("全白不会被边界吃掉", SM.erode(full, 9, 7, 2) == full,
   count_lit(SM.erode(full, 9, 7, 2)))
line = bytearray(15 * 3)
rect(line, 15, 3, 2, 1, 13, 2)
er = SM.erode(bytes(line), 15, 3, 1)
ok("1px 细线被啃断", count_lit(er) == 0, count_lit(er))

# ---- 2. 阈值与面积换算 ------------------------------------------------------

print("\n[2] 阈值 / 面积换算")
t = SM.threshold_bytes(bytes([0, 127, 128, 255]), 128)
ok("阈值 128：127→0 / 128→1", list(t) == [0, 0, 1, 1], list(t))
ok("阈值 0：全为 1", list(SM.threshold_bytes(bytes([0, 1, 255]), 0)) == [1, 1, 1])
ok("阈值 255：只有 255 留下",
   list(SM.threshold_bytes(bytes([0, 254, 255]), 255)) == [0, 0, 1])
ok("area_px 1% of 1000×800 = 8000",
   SM.area_px(1.0, 1000, 800) == 8000, SM.area_px(1.0, 1000, 800))
ok("area_px 至少 1", SM.area_px(0.0, 1000, 800) == 1)

# ---- 3. 两个分开的主体 ------------------------------------------------------

print("\n[3] 两个分开的主体")
W, H = 160, 120
a = blank(W, H)
rect(a, W, H, 10, 20, 60, 100)     # 左块 50×80 = 4000
rect(a, W, H, 100, 30, 150, 90)    # 右块 50×60 = 3000
subs = SM.split_subjects(bytes(a), W, H, gap=0, min_area=100, max_subjects=8)
ok("拆出 2 个主体", len(subs) == 2, len(subs))
ok("按面积从大到小", subs[0]["area"] > subs[1]["area"],
   [s["area"] for s in subs])
ok("面积等于像素数", subs[0]["area"] == 4000 and subs[1]["area"] == 3000,
   [s["area"] for s in subs])
ok("占比之和为 1", abs(sum(s["share"] for s in subs) - 1.0) < 1e-9,
   [s["share"] for s in subs])
ok("左块 bbox 对得上", subs[0]["box"] == (10, 20, 59, 99), subs[0]["box"])
overlap = sum(1 for i in range(W * H)
              if subs[0]["mask"][i] and subs[1]["mask"][i])
ok("两张蒙版零重叠", overlap == 0, overlap)
ok("左块内部 255", subs[0]["mask"][50 * W + 30] == 255)
ok("左块蒙版在右块位置为 0", subs[0]["mask"][50 * W + 120] == 0)

# ---- 4. 软边保留 ------------------------------------------------------------

print("\n[4] 软边")
b = blank(80, 60)
rect(b, 80, 60, 20, 10, 60, 50)
for y in range(10, 50):                     # 左边一圈半透明「发丝」
    b[y * 80 + 20] = 60
    b[y * 80 + 19] = 25
subs = SM.split_subjects(bytes(b), 80, 60, gap=0, min_area=10)
ok("半透明边缘不额外算成一个主体", len(subs) == 1, len(subs))
ok("alpha=60 的边缘保留 60", subs[0]["mask"][30 * 80 + 20] == 60,
   subs[0]["mask"][30 * 80 + 20])
ok("alpha=25 的边缘保留 25", subs[0]["mask"][30 * 80 + 19] == 25,
   subs[0]["mask"][30 * 80 + 19])
ok("area 只数 >=128 的像素", subs[0]["area"] == 39 * 40,
   subs[0]["area"])

# ---- 5. 粘连与 gap ----------------------------------------------------------

print("\n[5] 粘连主体")
# 两块主体中间只有一条 5px 高的「手臂」连着：不腐蚀是一个，腐蚀 3px 后断开。
# （两块整面贴在一起是实心的一整块，任何腐蚀都分不开——那不是粘连，是一块）
c = blank(120, 80)
rect(c, 120, 80, 10, 20, 55, 60)
rect(c, 120, 80, 65, 20, 110, 60)
rect(c, 120, 80, 55, 37, 65, 42)
one = SM.split_subjects(bytes(c), 120, 80, gap=0, min_area=50)
ok("gap=0 中间连着 → 1 个", len(one) == 1, len(one))
two = SM.split_subjects(bytes(c), 120, 80, gap=3, min_area=50)
ok("gap=3 咬断 5px 连接 → 2 个", len(two) == 2, len(two))
ok("断开后仍是原 alpha 的软边（无硬边收缩）",
   sum(1 for v in two[0]["mask"] if v) + sum(1 for v in two[1]["mask"] if v)
   == sum(1 for v in c if v),
   (count_lit(two[0]["mask"]), count_lit(two[1]["mask"])))

# 腐蚀过头（主体只有 3px 宽，gap=4）→ 退回未腐蚀结果，至少不空
d = blank(60, 40)
rect(d, 60, 40, 20, 5, 23, 35)
over = SM.split_subjects(bytes(d), 60, 40, gap=4, min_area=10)
ok("腐蚀啃光了会退回原二值", len(over) == 1, len(over))

# ---- 6. 面积闸 / 上限 -------------------------------------------------------

print("\n[6] 面积闸与数量上限")
e = blank(100, 100)
rect(e, 100, 100, 5, 5, 45, 45)            # 1600
rect(e, 100, 100, 60, 60, 70, 70)          # 100 噪点
ok("默认 min_area 过滤小噪点",
   len(SM.split_subjects(bytes(e), 100, 100, min_area=500)) == 1,
   len(SM.split_subjects(bytes(e), 100, 100, min_area=500)))
ok("min_area=0 保留两个",
   len(SM.split_subjects(bytes(e), 100, 100, min_area=0)) == 2)
ok("min_area 大于全部 → 至少留一个",
   len(SM.split_subjects(bytes(e), 100, 100, min_area=99999)) == 1)

f = blank(200, 100)
for i in range(4):
    rect(f, 200, 100, 10 + i * 45, 20, 45 + i * 45, 80)
four = SM.split_subjects(bytes(f), 200, 100, min_area=0, max_subjects=2)
ok("max_subjects=2 只留最大的两个", len(four) == 2, len(four))
ok("留下的确实最大", four[0]["area"] >= four[1]["area"] > 0,
   [s["area"] for s in four])

# ---- 7. 边界情况 ------------------------------------------------------------

print("\n[7] 边界情况")
ok("全零 alpha → 空表", SM.split_subjects(bytes(40 * 30), 40, 30) == [])
ok("全图主体 → 1 个",
   len(SM.split_subjects(bytes([255]) * (40 * 30), 40, 30)) == 1)
one_px = bytearray(40 * 30)
one_px[15 * 40 + 20] = 255
ok("单个像素也能拆出来",
   len(SM.split_subjects(bytes(one_px), 40, 30, min_area=0)) == 1)
try:
    SM.split_subjects(bytes(10), 40, 30)
    ok("尺寸不符会抛错", False, "没有抛")
except ValueError:
    ok("尺寸不符会抛错", True)

# ---- 8. 并集 / 连通性 -------------------------------------------------------

print("\n[8] 并集与连通性")
m1 = bytes([10, 0, 0, 40])
m2 = bytes([0, 20, 0, 5])
u = SM.union_masks([m1, m2], 4, 1)
ok("并集逐像素取 max", list(u) == [10, 20, 0, 40], list(u))
ok("单张并集等于自己", SM.union_masks([m1], 4, 1) == m1)

diag = bytearray(9 * 9)
diag[2 * 9 + 2] = 1
diag[3 * 9 + 3] = 1
_l4, c4 = SM.label_components(bytes(diag), 9, 9, connectivity=4)
_l8, c8 = SM.label_components(bytes(diag), 9, 9, connectivity=8)
ok("4 邻域：对角算两个", len(c4) == 2, len(c4))
ok("8 邻域：对角算一个", len(c8) == 1, len(c8))

# ---- 10. 按选区取主体 --------------------------------------------------------

print("\n[10] 按选区取主体")


def ellipse(w, h, cx, cy, rx, ry):
    a = blank(w, h)
    for y in range(max(0, cy - ry), min(h, cy + ry)):
        for x in range(max(0, cx - rx), min(w, cx + rx)):
            if ((x - cx) / float(rx)) ** 2 + ((y - cy) / float(ry)) ** 2 <= 1.0:
                a[y * w + x] = 255
    return a


# 一个 40×100 的竖条，配一个「底部收窄」的椭圆选区（模拟随手圈的椭圆）
SW, SH = 200, 200
bar = blank(SW, SH)
rect(bar, SW, SH, 80, 40, 120, 140)
sel = ellipse(SW, SH, 100, 90, 40, 60)          # 底部 y>150 已经收窄到没有
got = SM.from_selection(bytes(bar), SW, SH, bytes(sel))
ok("有东西时返回一条", len(got) == 1, len(got))
ok("外接矩形语义：底部被椭圆收窄的部分也保留（竖条到 y=140）",
   got[0]["box"][3] >= 139, got[0]["box"])
ok("box 是完整竖条的宽度", got[0]["box"][2] - got[0]["box"][0] >= 39,
   got[0]["box"])
ok("面积等于竖条面积（无背景被带进来）", got[0]["area"] == 40 * 100,
   got[0]["area"])

# 选区完全落在主体之外：矩形里没有 alpha，返回空
far = ellipse(SW, SH, 30, 30, 10, 10)
ok("选区在主体外 → 空", SM.from_selection(bytes(bar), SW, SH, bytes(far)) == [])

# 选区空：返回空
ok("空选区 → 空", SM.from_selection(bytes(bar), SW, SH, bytes(blank(SW, SH))) == [])

# 矩形里框到两块不相连的东西：只留大的
two = blank(SW, SH)
rect(two, SW, SH, 20, 40, 60, 140)               # 40×100
rect(two, SW, SH, 130, 60, 160, 120)             # 30×60
allsel = blank(SW, SH)
rect(allsel, SW, SH, 0, 0, SW, SH, 255)
picked = SM.from_selection(bytes(two), SW, SH, bytes(allsel))
ok("矩形里两块 → 只留大的那块", picked[0]["area"] == 40 * 100,
   picked[0]["area"])

# margin：外扩后能把紧贴选区外的一小截也带上
neck = blank(SW, SH)
rect(neck, SW, SH, 80, 40, 120, 100)             # 身子
rect(neck, SW, SH, 80, 100, 120, 130)            # 脖子以下的一截（先都在）
narrow = ellipse(SW, SH, 100, 70, 30, 30)        # 只圈住上半身
base = SM.from_selection(bytes(neck), SW, SH, bytes(narrow), margin=0.0)
grown = SM.from_selection(bytes(neck), SW, SH, bytes(narrow), margin=0.10)
ok("margin=0 只取选区矩形内的", base[0]["area"] < grown[0]["area"],
   (base[0]["area"], grown[0]["area"]))
ok("margin 外扩后多拿到下面的部分", grown[0]["box"][3] > base[0]["box"][3],
   (base[0]["box"], grown[0]["box"]))

# 半透明边保留原值，不被二值化
soft = blank(SW, SH)
rect(soft, SW, SH, 80, 40, 120, 140, 200)
softsel = blank(SW, SH)
rect(softsel, SW, SH, 0, 0, SW, SH, 255)
sof = SM.from_selection(bytes(soft), SW, SH, bytes(softsel))
ok("软边保留原 alpha 值", sof[0]["mask"][60 * SW + 100] == 200,
   sof[0]["mask"][60 * SW + 100])

# 尺寸不符要报错，而不是默默算出个错结果
try:
    SM.from_selection(bytes(bar), SW, SH, bytes(SW))
    ok("选区尺寸不符 → ValueError", False)
except ValueError:
    ok("选区尺寸不符 → ValueError", True)

# ---- 11. 稳定性 --------------------------------------------------------------

print("\n[11] 稳定性")
g = blank(90, 70)
rect(g, 90, 70, 5, 5, 40, 65)
rect(g, 90, 70, 50, 10, 85, 60)
r1 = SM.split_subjects(bytes(g), 90, 70, gap=1, min_area=100)
r2 = SM.split_subjects(bytes(g), 90, 70, gap=1, min_area=100)
ok("同样输入两次结果一致",
   [(s["area"], s["box"]) for s in r1] == [(s["area"], s["box"]) for s in r2])
ok("mask 长度等于 w×h", all(len(s["mask"]) == 90 * 70 for s in r1))
ok("box 在画布内",
   all(0 <= s["box"][0] <= s["box"][2] < 90 and
       0 <= s["box"][1] <= s["box"][3] < 70 for s in r1))
ok("占比都为正", all(s["share"] > 0 for s in r1))

print("\n%d checks, %d failed" % (COUNT[0], FAILED[0]))
sys.exit(1 if FAILED[0] else 0)
