#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""选择并遮住：数学层回归（不需要 GIMP、不需要显卡）。

跑法：python tools/check_refine.py
"""

import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "plugin", "_shared"))

import refine_math as RM                                    # noqa: E402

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


def section(title):
    print("\n== %s ==" % title)


def mask_from(fn, w, h):
    return bytes(bytearray(clamp(fn(x, y)) for y in range(h) for x in range(w)))


def clamp(v):
    return 0 if v < 0 else (255 if v > 255 else int(v))


def row(mask, w, y):
    return list(mask[y * w:(y + 1) * w])


def crossing(mask, w, y, lo=0, hi=255):
    """一行上第一个 >= 128 的 x（50% 等值线的近似位置）。"""
    r = row(mask, w, y)
    for x, v in enumerate(r):
        if v >= 128:
            return x
    return w


# ---- 1. LUT ----------------------------------------------------------------
section("1. 查表 / LUT")

lin2srgb = RM.linear_to_srgb_lut()
srgb2lin = RM.srgb_to_linear_lut()
ok("linear→sRGB 端点正确", (lin2srgb[0], lin2srgb[255]) == (0, 255),
   (lin2srgb[0], lin2srgb[255]))
ok("GIMP 实测点：线性 107 → 约 173（通道读回来的真实值）",
   abs(lin2srgb[107] - 173) <= 2, lin2srgb[107])
ok("线性 128 → 约 188（实测值）", abs(lin2srgb[128] - 188) <= 2, lin2srgb[128])
ok("linear→sRGB 单调不减",
   all(lin2srgb[i] <= lin2srgb[i + 1] for i in range(255)))
ok("sRGB→linear 单调不减",
   all(srgb2lin[i] <= srgb2lin[i + 1] for i in range(255)))
ok("两个表互为逆（±2）",
   all(abs(srgb2lin[lin2srgb[i]] - i) <= 2 for i in range(0, 256, 3)),
   [(i, srgb2lin[lin2srgb[i]]) for i in range(0, 256, 51)])

lut = RM.curve_lut(0, 0)
ok("对比度 0 / 移动 0 是恒等表", lut == RM.identity_lut())

lut_c = RM.curve_lut(50, 0)
ok("对比度把 64 压暗、192 提亮", lut_c[64] < 64 and lut_c[192] > 192,
   (lut_c[64], lut_c[192]))
ok("对比度不动 0.5 附近", abs(lut_c[128] - 128) <= 2, lut_c[128])
ok("对比度是 S 形（单调）", all(lut_c[i] <= lut_c[i + 1] for i in range(255)))

lut_up = RM.curve_lut(0, 40)
lut_dn = RM.curve_lut(0, -40)
ok("移动边缘 +40 = 外扩（127 → 更亮）", lut_up[127] > 127, lut_up[127])
ok("移动边缘 -40 = 内缩（127 → 更暗）", lut_dn[127] < 127, lut_dn[127])
ok("移动边缘不动 0 和 255（早期版本是加法偏移，背景会被抬成 51，"
   "蒙版外圈整片泛白——这是 bug，不是「外扩就该这样」）",
   (lut_up[0], lut_up[255], lut_dn[0], lut_dn[255]) == (0, 255, 0, 255),
   (lut_up[0], lut_up[255], lut_dn[0], lut_dn[255]))
for _sh in (-100, -60, 60, 100):
    _t = RM.curve_lut(0, _sh)
    ok("移动边缘 %+d 极端值仍夹死两端" % _sh,
       (_t[0], _t[255]) == (0, 255), (_t[0], _t[255]))
_t = RM.curve_lut(100, 80)
ok("对比度拉满 + 外扩 80，两端仍然是 0 / 255",
   (_t[0], _t[255]) == (0, 255), (_t[0], _t[255]))
ok("移动边缘单调（不会出现倒挂）",
   all(lut_up[i] <= lut_up[i + 1] for i in range(255))
   and all(lut_dn[i] <= lut_dn[i + 1] for i in range(255)))
ok("apply_lut 走 C 的 translate（24 MP 也不慢）",
   RM.apply_lut(b"\x00\x80\xff", lut_c) == bytes([lut_c[0], lut_c[128], lut_c[255]]))


# ---- 2. 盒式模糊 -----------------------------------------------------------
section("2. 盒式模糊")

w, h = 32, 8
flat = bytes([77]) * (w * h)
ok("半径 0 = 恒等", RM.box_blur(flat, w, h, 0) == flat)
ok("常数图模糊后还是常数", RM.box_blur(flat, w, h, 3) == flat)

# 居中的方块（8..23）：关于 15.5 对称，才谈得上「左右对称」
step = mask_from(lambda x, y: 255 if 8 <= x < 24 else 0, w, h)
blurred = RM.box_blur(step, w, h, 2)
r = row(blurred, w, 4)
ok("模糊把硬台阶摊开", len([v for v in r if 0 < v < 255]) >= 3,
   [v for v in r if 0 < v < 255])
ok("模糊后 50% 线还在原处", abs(crossing(blurred, w, 4) - 8) <= 1,
   crossing(blurred, w, 4))
ok("模糊不改变总能量太多（±3%）",
   abs(sum(blurred) - sum(step)) <= 0.03 * sum(step),
   (sum(blurred), sum(step)))
ok("左右对称", r == list(reversed(r)), (r[:6], r[-6:]))

# 竖直方向也要对：中间一块（h=8 → 关于 3.5 对称）
step_v = mask_from(lambda x, y: 255 if 2 <= y < 6 else 0, w, 8)
bv = RM.box_blur(step_v, w, 8, 2)
col = [bv[y * w + 10] for y in range(8)]
ok("竖直方向也摊开且对称", col == list(reversed(col)) and len(set(col)) >= 4, col)

# 单像素尖刺要被抹掉
spike = bytearray(w * h)
spike[4 * w + 10] = 255
smoothed = RM.box_blur(spike, w, h, 2)
ok("单像素尖刺被摊平（不超过 20）", max(smoothed) <= 20, max(smoothed))


# ---- 3. 高斯 ---------------------------------------------------------------
section("3. 高斯（三次盒式逼近）")

ok("sigma=0 时半径表为空", RM._gauss_radii(0) == [])
ok("sigma 越大半径越大",
   sum(RM._gauss_radii(1)) < sum(RM._gauss_radii(6)))
# 高斯用它自己的一刀切：从左边 0 爬到右边 255，才能验「单调」和「50% 不漂」
halves = mask_from(lambda x, y: 255 if x >= 16 else 0, w, h)
g = RM.gaussian_blur(halves, w, h, 3.0)
rg = row(g, w, 4)
ok("高斯后仍是单调剖面（从 0 爬到 255）",
   all(rg[i] <= rg[i + 1] for i in range(w - 1)), rg)
ok("高斯后 50% 线不漂", abs(crossing(g, w, 4) - 16) <= 1, crossing(g, w, 4))
r_half = row(RM.box_blur(halves, w, h, 2), w, 4)
ok("高斯比同半径盒式更软（过渡区更宽）",
   len([v for v in rg if 0 < v < 255]) >= len([v for v in r_half if 0 < v < 255]),
   (len([v for v in rg if 0 < v < 255]),
    len([v for v in r_half if 0 < v < 255])))


# ---- 4. 边缘吸附 -----------------------------------------------------------
section("4. 边缘吸附")

W, H = 60, 20
# 蒙版边界在 x=20（比真实边缘左 6 px，模拟 AI 抠图糊出去的那圈）
mask_edge = mask_from(lambda x, y: 255 if x >= 20 else 0, W, H)
# 画面真实边缘在 x=26：左边暗、右边亮
gray = mask_from(lambda x, y: 30 if x < 26 else 220, W, H)
strength = RM.edge_strength(gray, W, H)
ok("边缘强度在真实边界处最大",
   max(strength[y * W + x] for y in range(H) for x in range(18, 34)) > 100,
   max(strength))
ok("远离边界的地方强度接近 0", strength[10 * W + 5] == 0, strength[10 * W + 5])

# 先把蒙版边界做成软边（硬边在 band 之外不会被处理）
soft = RM.box_blur(mask_edge, W, H, 2)
snapped = RM.snap_to_edges(soft, strength, W, H, radius=8, smart=True)
before = crossing(soft, W, 10)
after = crossing(snapped, W, 10)
ok("吸附把边界往真实边缘推（20+ → 更靠右）", after > before, (before, after))
ok("吸附落在真实边缘附近（26±3）", abs(after - 26) <= 3, (before, after))
ok("吸附不动主体深处", snapped[10 * W + 50] == soft[10 * W + 50])
ok("吸附不动背景深处", snapped[10 * W + 2] == soft[10 * W + 2])
ok("radius=0 时原样返回", RM.snap_to_edges(soft, strength, W, H, 0) == soft)

# 没有可吸附的边缘时不该乱动
flat_gray = bytes([128]) * (W * H)
flat_strength = RM.edge_strength(flat_gray, W, H)
still = RM.snap_to_edges(soft, flat_strength, W, H, radius=8, smart=True)
ok("画面没有边缘时不乱动", abs(crossing(still, W, 10) - before) <= 1,
   (before, crossing(still, W, 10)))

# smart 的阈值方向（早期版本两个分支都偏激进，loose 甚至 0.74 倍）
ok("smart 要求 1.35 倍强度", RM.snap_need(True) == 1.35, RM.snap_need(True))
ok("loose 只要比现在强就动", RM.snap_need(False) == 1.0, RM.snap_need(False))
ok("smart 一定比 loose 严格", RM.snap_need(True) > RM.snap_need(False))
ok("ratio 传小于 1 也不会变成「越弱越吸」",
   RM.snap_need(True, 0.5) == 1.01, RM.snap_need(True, 0.5))

# 半径上限从 12 放到 25：模糊很大的图（景深虚化、长毛）糊出去十几像素，
# 12 够不着。造一个距离 18 px 的真边缘，12 应该吸不到、25 应该吸到。
W2, H2 = 80, 20
far_mask = RM.box_blur(mask_from(lambda x, y: 255 if x >= 10 else 0, W2, H2),
                       W2, H2, 2)
far_gray = mask_from(lambda x, y: 30 if x < 28 else 220, W2, H2)
far_strength = RM.edge_strength(far_gray, W2, H2)
far_before = crossing(far_mask, W2, 10)
near12 = crossing(RM.snap_to_edges(far_mask, far_strength, W2, H2, radius=12),
                  W2, 10)
near25 = crossing(RM.snap_to_edges(far_mask, far_strength, W2, H2, radius=25),
                  W2, 10)
ok("半径 12 够不到 18 px 外的边缘", abs(near12 - far_before) <= 1,
   (far_before, near12))
ok("半径 25 能吸到 18 px 外的边缘", near25 > far_before + 6,
   (far_before, near25))
ok("半径超过 25 按 25 算（多给不报错也不更慢）",
   RM.snap_to_edges(far_mask, far_strength, W2, H2, radius=40)
   == RM.snap_to_edges(far_mask, far_strength, W2, H2, radius=25))


# ---- 5. 主流程 -------------------------------------------------------------
section("5. 精修主流程")

base = RM.box_blur(mask_edge, W, H, 2)
ok("全部参数为 0 = 恒等", RM.refine_mask(base, W, H) == base)

feathered = RM.refine_mask(base, W, H, feather=8.0)
ok("羽化让过渡区变宽",
   len([v for v in row(feathered, W, 10) if 0 < v < 255])
   > len([v for v in row(base, W, 10) if 0 < v < 255]),
   (len([v for v in row(feathered, W, 10) if 0 < v < 255]),
    len([v for v in row(base, W, 10) if 0 < v < 255])))

hard = RM.refine_mask(feathered, W, H, contrast=100)
ok("对比度 100 能把羽化的软边重新压硬",
   len([v for v in row(hard, W, 10) if 0 < v < 255])
   < len([v for v in row(feathered, W, 10) if 0 < v < 255]))

grow = RM.refine_mask(base, W, H, shift=50)
shrink = RM.refine_mask(base, W, H, shift=-50)
ok("移动边缘 +50 外扩", crossing(grow, W, 10) < crossing(base, W, 10),
   (crossing(grow, W, 10), crossing(base, W, 10)))
ok("移动边缘 -50 内缩", crossing(shrink, W, 10) > crossing(base, W, 10),
   (crossing(shrink, W, 10), crossing(base, W, 10)))

smooth = RM.refine_mask(base, W, H, smooth=3.0)
ok("平滑不改变 50% 位置（±1）",
   abs(crossing(smooth, W, 10) - crossing(base, W, 10)) <= 1)

st = RM.mask_stats(base)
ok("mask_stats 三项加起来等于像素数",
   st["solid"] + st["empty"] + st["soft"] == st["pixels"], st)

# 统计桶必须互斥：250..254 曾同时算进 solid 和 soft，1..5 同时算进 empty
# 和 soft，三项之和会超过总像素数。
_odd = bytes([0, 1, 3, 5, 6, 128, 249, 250, 253, 255])
_st = RM.mask_stats(_odd)
ok("mask_stats 的桶在边界值上互斥（1/3/5 只算 empty，250/253 只算 solid）",
   (_st["empty"], _st["solid"], _st["soft"]) == (4, 3, 3),
   (_st["empty"], _st["solid"], _st["soft"]))
ok("mask_stats 三项和恒等于像素数（含边界值）",
   _st["solid"] + _st["empty"] + _st["soft"] == _st["pixels"], _st)


# ---- 5b. 分段缓存 ----------------------------------------------------------
section("5b. 分段缓存（预览用，结果必须和不带缓存完全一样）")

_params = dict(gray=gray, radius=6, smart=True,
               smooth=2.0, feather=3.0, contrast=20.0, shift=10.0)
_plain = RM.refine_mask(base, W, H, **_params)
_cache = {}
_first = RM.refine_mask(base, W, H, cache=_cache, **_params)
ok("带 cache 的首次结果 == 不带 cache", _first == _plain)
ok("同参数再算一次还是同一个结果",
   RM.refine_mask(base, W, H, cache=_cache, **_params) == _plain)

_changed = RM.refine_mask(base, W, H, cache=_cache,
                          **dict(_params, contrast=60.0))
ok("改对比度后结果 == 不带 cache 的同一组参数",
   _changed == RM.refine_mask(base, W, H, **dict(_params, contrast=60.0)))

_changed2 = RM.refine_mask(base, W, H, cache=_cache,
                           **dict(_params, feather=8.0, contrast=60.0))
ok("改羽化后结果 == 不带 cache 的同一组参数",
   _changed2 == RM.refine_mask(base, W, H,
                               **dict(_params, feather=8.0, contrast=60.0)))

ok("参数改回去能命中缓存并得到原结果",
   RM.refine_mask(base, W, H, cache=_cache, **_params) == _plain)

# 换一张蒙版必须让缓存失效（用 id() 当键就会在这里翻车）
_other = RM.box_blur(mask_from(lambda x, y: 255 if x >= 30 else 0, W, H), W, H, 2)
_c = {}
RM.refine_mask(base, W, H, cache=_c, **_params)
_second = RM.refine_mask(_other, W, H, cache=_c, **_params)
ok("换蒙版后不会命中上一张的中间结果",
   _second == RM.refine_mask(_other, W, H, **_params))

# 分段函数串起来必须等于 refine_mask
_chain = RM.stage_curve(
    RM.stage_feather(
        RM.stage_smooth(
            RM.stage_snap(base, W, H, RM.edge_strength(gray, W, H), 6, True),
            W, H, 2.0),
        W, H, 3.0),
    20.0, 10.0)
ok("四个 stage 手串 == refine_mask", _chain == _plain)


# ---- 6. 去色边 -------------------------------------------------------------
section("6. 去色边")

FW, FH = 24, 6
# 合成：前景红 (220,30,30)，背景白 (250,250,250)，边界 alpha 0.5
fg, bgc = (220, 30, 30), (250, 250, 250)
alphas = [0 if x < 10 else (128 if x < 13 else 255) for x in range(FW)]
rgba = bytearray(FW * FH * 4)
mask = bytearray(FW * FH)
bg_plane = bytearray(FW * FH * 3)
for y in range(FH):
    for x in range(FW):
        i = y * FW + x
        a = alphas[x]
        mask[i] = a
        bg_plane[i * 3:i * 3 + 3] = bytes(bgc)
        af = a / 255.0
        for c in range(3):
            rgba[i * 4 + c] = clamp(round(fg[c] * af + bgc[c] * (1 - af)))
        rgba[i * 4 + 3] = 255

ok("合成出来的边缘像素确实是「红混白」的浅红",
   rgba[(3 * FW + 11) * 4] > 200 and rgba[(3 * FW + 11) * 4 + 1] > 120,
   rgba[(3 * FW + 11) * 4:(3 * FW + 11) * 4 + 3])

fixed, changed = RM.decontaminate(rgba, mask, bg_plane, FW, FH, strength=1.0)
ok("去色边处理了边缘带", changed > 0, changed)
new_edge = fixed[(3 * FW + 11) * 4:(3 * FW + 11) * 4 + 3]
ok("边缘像素被拉回前景色（红通道降下来）",
   abs(new_edge[0] - fg[0]) <= 12, (new_edge, fg))
ok("边缘像素绿通道也回到前景（不再发白）",
   abs(new_edge[1] - fg[1]) <= 12, (new_edge, fg))
ok("完全透明的像素不动",
   fixed[(3 * FW + 0) * 4:(3 * FW + 0) * 4 + 3]
   == rgba[(3 * FW + 0) * 4:(3 * FW + 0) * 4 + 3])
ok("完全不透明的像素不动", fixed[(3 * FW + 20) * 4:(3 * FW + 20) * 4 + 3]
   == rgba[(3 * FW + 20) * 4:(3 * FW + 20) * 4 + 3])
ok("strength=0 时原样返回", RM.decontaminate(rgba, mask, bg_plane, FW, FH, 0)[1] == 0)
half, _ = RM.decontaminate(rgba, mask, bg_plane, FW, FH, strength=0.5)
he = half[(3 * FW + 11) * 4 + 1]
ok("strength 是线性插值（一半在中间）",
   rgba[(3 * FW + 11) * 4 + 1] > he > new_edge[1] or
   rgba[(3 * FW + 11) * 4 + 1] < he < new_edge[1],
   (rgba[(3 * FW + 11) * 4 + 1], he, new_edge[1]))


# ---- 7. 预览合成 -----------------------------------------------------------
section("7. 预览合成")

PW, PH = 16, 4
gray_rgba = bytearray(PW * PH * 4)
for i in range(PW * PH):
    gray_rgba[i * 4:i * 4 + 3] = b"\x80\x80\x80"
    gray_rgba[i * 4 + 3] = 255
pmask = mask_from(lambda x, y: 255 if x >= 8 else 0, PW, PH)

white_bg = RM.compose_preview(gray_rgba, pmask, PW, PH, "white")
ok("白底：透明处纯白", white_bg[0:3] == b"\xff\xff\xff", white_bg[0:3])
ok("白底：不透明处是原像素", white_bg[(2 * PW + 12) * 4:(2 * PW + 12) * 4 + 3]
   == b"\x80\x80\x80")
black_bg = RM.compose_preview(gray_rgba, pmask, PW, PH, "black")
ok("黑底：透明处纯黑", black_bg[0:3] == b"\x00\x00\x00", black_bg[0:3])
checker = RM.compose_preview(gray_rgba, pmask, PW, PH, "checker", cell=2)
vals = set(checker[(0 * PW + x) * 4] for x in range(4))
ok("棋盘格有两种深浅", len(vals) == 2, vals)
red = RM.compose_preview(gray_rgba, pmask, PW, PH, "red")
ok("红蒙版：主体内偏红", red[(2 * PW + 12) * 4] > red[(2 * PW + 12) * 4 + 1],
   red[(2 * PW + 12) * 4:(2 * PW + 12) * 4 + 3])
ok("红蒙版：主体外不动", red[(2 * PW + 2) * 4:(2 * PW + 2) * 4 + 3] == b"\x80\x80\x80")
ok("红蒙版：不透明图层仍然按老公式（t = a/255 × 0.5）",
   red[(2 * PW + 12) * 4] == RM.clamp_byte(round(0x80 + (255 - 0x80) * 0.5)))


# ---- 7b. 「On layers」预览 -------------------------------------------------
section("7b. On layers（叠到下层上看）")

checker8 = RM.compose_preview(gray_rgba, pmask, PW, PH, "checker")
bd = bytearray(PW * PH * 4)
for _i in range(PW * PH):
    bd[_i * 4:_i * 4 + 3] = b"\x00\x40\xff"
    bd[_i * 4 + 3] = 255
layers = RM.compose_preview(gray_rgba, pmask, PW, PH, "layers", backdrop=bd)
ok("图层里：还是原像素",
   layers[(2 * PW + 12) * 4:(2 * PW + 12) * 4 + 3] == b"\x80\x80\x80")
ok("图层外：露出下面的内容",
   layers[(2 * PW + 2) * 4:(2 * PW + 2) * 4 + 3] == b"\x00\x40\xff")
ok("下面没有东西就退回棋盘格（不画一片黑）",
   RM.compose_preview(gray_rgba, pmask, PW, PH, "layers") == checker8)
ok("下层字节数不对也不炸，同样退回棋盘格",
   RM.compose_preview(gray_rgba, pmask, PW, PH, "layers",
                      backdrop=b"\x00") == checker8)

# 图层自己就有透明区域（抠图结果）时，蒙版再实也不该把颜色当实心画出来：
# 只按蒙版合成的话，预览里是一块脏色，导出却是透明的。
trans = bytearray(gray_rgba)
for _i in range(PW * PH):
    trans[_i * 4 + 3] = 0
tp = RM.compose_preview(trans, pmask, PW, PH, "white")
ok("图层 alpha=0 的地方，白底就是纯白", tp[0:3] == b"\xff\xff\xff", tp[0:3])
ok("……主体内部也一样（蒙版 255 也救不回来）",
   tp[(2 * PW + 12) * 4:(2 * PW + 12) * 4 + 3] == b"\xff\xff\xff")
tl = RM.compose_preview(trans, pmask, PW, PH, "layers", backdrop=bd)
ok("On layers 也认图层自己的 alpha",
   tl[(2 * PW + 12) * 4:(2 * PW + 12) * 4 + 3] == b"\x00\x40\xff")


# ---- 8. 性能与边界 ---------------------------------------------------------
section("8. 性能 / 边界")

import time                                               # noqa: E402
big = mask_from(lambda x, y: 255 if x > 200 else 0, 400, 300)
t0 = time.time()
RM.gaussian_blur(big, 400, 300, 4.0)
dt = time.time() - t0
ok("400×300 高斯 < 1 s（当前 %.2fs）" % dt, dt < 1.0, dt)

ok("宽度 1 的图不炸", len(RM.box_blur(b"\x00\xff", 1, 2, 3)) == 2)
ok("半径大于图宽的模糊不炸", len(RM.box_blur(bytes(4), 2, 2, 7)) == 4)
ok("luma 权重和为 256", 77 + 150 + 29 == 256)
ok("luma 黑白端点", (RM.luma(b"\x00\x00\x00\xff", 1, 1)[0],
                    RM.luma(b"\xff\xff\xff\xff", 1, 1)[0]) == (0, 255))


# ---- 9. 头发：对比度会把发丝整片抹掉 ---------------------------------------
section("9. 头发 / 发丝保留")

# 实测背景：1024×1536 爆炸卷发 + RMBG-2.0，半透明发丝（alpha<128）的质量
# 在 contrast=10 时掉 32%、30 时掉 58%、60 时掉 74%。原因是曲线 k=1+4c，
# contrast=30 时 k=2.2，alpha<70（27%）全被压到 0，而飞发丝正好落在 20~90。
_l10 = RM.curve_lut(10, 0)
_l30 = RM.curve_lut(30, 0)
_l60 = RM.curve_lut(60, 0)
ok("对比度 30 把 alpha 60 直接压成 0（27% 以下全灭）",
   _l30[60] == 0 and _l30[80] > 0, (_l30[60], _l30[80]))
ok("对比度 60 连 alpha 80 也不放过",
   _l60[80] == 0, _l60[80])
ok("出厂默认的对比度 10 已经在削发丝（60 → 33）",
   _l10[60] == 33, _l10[60])
ok("对比度是单调的（0/255 各自夹死）",
   all(_l30[i] <= _l30[i + 1] for i in range(255))
   and (_l30[0], _l30[255]) == (0, 255))


def _strand_mask(w, h):
    """一根 1 px 宽、alpha=70 的发丝网 + 一块实心主体。"""
    m = bytearray(w * h)
    for y in range(h):
        base = y * w
        for x in range(w):
            if 200 <= x < 260:
                m[base + x] = 255
            elif x % 9 == 0 and 20 < y < h - 20:
                m[base + x] = 70
    return bytes(m)


_sm = _strand_mask(400, 200)
_wisp = lambda a: sum(v for v in a if v < 128)      # noqa: E731
_w0 = _wisp(_sm)
ok("合成蒙版确实有发丝", _w0 > 100000, _w0)
ok("对比度 30 把发丝抹到 1%（这就是「头发不能用对比度」）",
   _wisp(RM.refine_mask(_sm, 400, 200, contrast=30)) / _w0 < 0.05,
   _wisp(RM.refine_mask(_sm, 400, 200, contrast=30)) / _w0)
_hair = RM.refine_mask(_sm, 400, 200, smooth=0.5, feather=0.5)
ok("头发预设（无对比度）保住 95% 以上的发丝质量",
   _wisp(_hair) / _w0 > 0.95, _wisp(_hair) / _w0)

# ---- 10. 预设表与对话框接线 ------------------------------------------------
section("10. 预设 / 接线（源码约束）")

import re                                                  # noqa: E402
_plug = open(os.path.join(ROOT, "plugin", "refine-mask",
                          "refine-mask.py"), encoding="utf-8").read()
_m = re.search(r"PRESETS = \{(.*?)\n\}", _plug, re.S)
ok("插件里有 PRESETS 表", _m is not None)
_tbl = _m.group(1) if _m else ""
_hair_block = _tbl.split("PRESET_HARD")[0]
ok("头发预设把 contrast 关掉（这是它唯一的作用）",
   '"contrast": 0.0' in _hair_block, _hair_block[:120])
ok("头发预设把 radius 关掉（吸附会把 1~2 px 发丝推碎）",
   '"radius": 0.0' in _hair_block, _hair_block[:120])
ok("硬边预设保留对比度", '"contrast": 35.0' in _tbl)
ok("预设下拉有三个选项（自定义 / 头发 / 硬边）",
   all(k in _plug for k in ("PRESET_CUSTOM", "PRESET_HAIR", "PRESET_HARD")))
ok("手动拖滑杆会退回「自定义」", "def on_manual" in _plug
   and "set_active_id(PRESET_CUSTOM)" in _plug)
ok("预设摆值时不会把自己的 value-changed 又当成手动操作",
   'applying["on"] = True' in _plug and 'if applying["on"]:' in _plug)

# 五种看片方式 + 一个「原图」勾选框，塞进一行 Gtk.Box 会被压成「Checke… Whit…」。
# 换成 FlowBox 自动换行，宽屏一行排完、窄屏换行，标签都不会被截断。
ok("看片方式用 FlowBox（一行塞不下会截断标签）",
   "Gtk.FlowBox.new()" in _plug)
ok("五种看片方式都在（含 On layers）",
   all(k in _plug for k in ('"checker"', '"white"', '"black"', '"red"',
                            '"layers"')))
ok("On layers 给不出下层时退回棋盘格并说明原因",
   'nothing below' in _plug)


print("\n" + "=" * 60)
if FAIL:
    print("失败 %d 项 / 通过 %d 项" % (len(FAIL), PASS))
    for f in FAIL:
        print("  - %s" % f)
    sys.exit(1)
print("全部通过：%d 项检查" % PASS)
