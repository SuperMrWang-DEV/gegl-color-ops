#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""纯 Python 回归：色彩均衡器的数学内核（plugin/_shared/equalizer_math.py）。

    python tools/check_color_equalizer.py

验的是「8 个节点 → 三条周期曲线 → lb:lch-pull 曲线串」这一路：
  · 节点命中与周期插值：节点处取值精确、段内不越界、0°/360° 连续；
  · 状态串 / 寄生文本往返、坏输入夹紧；
  · 曲线串 25 点 × 3 段、量程映射（明度 ±50 / 饱和 ×0.2…1.8 / 色相 ±180°）；
  · 从已有 lb:lch-pull 曲线串读回节点值（接手曲线插件写的滤镜）；
  · 长条画布的 y ↔ 值换算；
  · 取色：sRGB → LCh(ab) D50 色相（与 babl 实测对拍）、自动节点位置；
  · 三条长条底图：色相斜彩虹 / 饱和度竖向灰→彩 / 明度竖向黑→亮
    （照 darktable colorequal.c 的 _init_graph_backgrounds + dt UCS HSB）。

结束打印 `OK  N assertions`，供 tools/run_plugin_checks.py 计数。
"""
import math
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "plugin", "_shared"))
import equalizer_math as EM  # noqa: E402

PASS = 0
FAIL = []


def ok(name, cond, detail=""):
    global PASS
    if cond:
        PASS += 1
    else:
        FAIL.append("%s%s" % (name, ("  [%s]" % detail) if detail else ""))
        print("  FAIL  %s  %s" % (name, detail))


def near(a, b, eps=1e-9):
    return abs(float(a) - float(b)) <= eps


def main():
    # 1 基本状态 / 节点
    st = EM.blank_state()
    ok("空状态恒等", EM.is_identity(st))
    ok("默认 8 个节点等距", EM.node_hues(st) == [0.0, 45.0, 90.0, 135.0,
                                              180.0, 225.0, 270.0, 315.0],
       EM.node_hues(st))
    st2 = EM.blank_state()
    st2['pos'] = 22.5
    ok("平移半格后绕环", EM.node_hues(st2) == [22.5, 67.5, 112.5, 157.5,
                                            202.5, 247.5, 292.5, 337.5],
       EM.node_hues(st2))
    st2['pos'] = -22.5
    ok("负平移折回", EM.node_hues(st2)[0] == 337.5, EM.node_hues(st2)[0])

    # 2 夹紧 / 单节点
    s = EM.blank_state()
    EM.set_node(s, 'h', 0, 999)
    EM.set_node(s, 's', 1, -999)
    EM.set_node(s, 'l', 2, 999)
    EM.set_node(s, 'l', 3, 'oops')
    ok("色相夹到 ±180", s['h'][0] == 180.0, s['h'][0])
    ok("饱和度夹到 ±100", s['s'][1] == -100.0, s['s'][1])
    ok("明度夹到 ±50", s['l'][2] == 50.0, s['l'][2])
    ok("非法值归零", s['l'][3] == 0.0)
    ok("有非零即非恒等", not EM.is_identity(s))
    EM.reset_all(s)
    ok("reset_all 清空", EM.is_identity(s) and s['pos'] == 0.0)

    # 3 状态串往返
    st3 = EM.blank_state()
    st3['pos'] = -7.5
    st3['h'] = [-30.0, 0.0, 12.0, 45.0, 90.0, -180.0, 33.0, 0.0]
    st3['s'] = [0.0, 25.0, -40.0, 100.0, -100.0, 15.0, 0.0, -5.0]
    st3['l'] = [5.0, -12.5, 0.0, 50.0, -50.0, 2.5, 7.5, 0.0]
    txt = EM.format_state(st3)
    back = EM.parse_state(txt)
    ok("状态串往返：平移", near(back['pos'], -7.5))
    for k in EM.KINDS:
        ok("状态串往返：%s" % k,
           all(near(a, b, 1e-9) for a, b in zip(back[k], st3[k])),
           "%s vs %s" % (back[k], st3[k]))
    ok("状态串带三段", all(("%s=" % k) in txt for k in EM.KINDS), txt)
    bad = EM.parse_state("pos=999|h=1,2|x=3,4|l=oops")
    ok("越界平移夹到半格", bad['pos'] == EM.PLACEMENT, bad['pos'])
    ok("短列表补零", bad['h'][:2] == [1.0, 2.0] and bad['h'][2:] == [0.0] * 6)
    ok("坏段跳过", bad['l'] == [0.0] * 8)
    ok("空串 = 恒等", EM.is_identity(EM.parse_state("")))
    ok("None = 恒等", EM.is_identity(EM.parse_state(None)))

    # 4 节点处精确 + 周期连续 + 不越界
    st = EM.blank_state()
    st['pos'] = 7.5
    vals_h = [30.0, -60.0, 0.0, 120.0, -180.0, 0.0, 45.0, -20.0]
    vals_s = [0.0, 40.0, 80.0, 0.0, -50.0, -100.0, 0.0, 25.0]
    vals_l = [10.0, 0.0, -25.0, 50.0, 0.0, -10.0, 5.0, 0.0]
    st['h'], st['s'], st['l'] = list(vals_h), list(vals_s), list(vals_l)
    hs = EM.node_hues(st)
    for kind, vals in (('h', vals_h), ('s', vals_s), ('l', vals_l)):
        got = [EM.value_at(st, kind, x) for x in hs]
        ok("%s 在 8 个节点处精确" % kind,
           all(near(a, b, 1e-9) for a, b in zip(got, vals)),
           "%s vs %s" % ([round(v, 4) for v in got], vals))

    # 每个节点区间内采样，值必须落在两端点之间（单调、不冒峰）
    rise_ok, bound_ok = True, True
    for kind in EM.KINDS:
        vals = st[kind]
        for i in range(EM.N_NODES):
            a = vals[i]
            b = vals[(i + 1) % EM.N_NODES]
            lo, hi = min(a, b), max(a, b)
            for k in range(1, 12):
                hue = (hs[i] + (hs[(i + 1) % EM.N_NODES] - hs[i]) % 360.0
                       * (k / 12.0)) % 360.0
                v = EM.value_at(st, kind, hue)
                if v < lo - 1e-6 or v > hi + 1e-6:
                    bound_ok = False
                if k == 6:
                    if a < b and v < a - 1e-9:
                        rise_ok = False
    ok("段内不越出相邻节点（无过冲/无新峰）", bound_ok)
    ok("升段保持单调", rise_ok)

    ok("色相 0°/360° 接缝相等",
       near(EM.value_at(st, 's', 0.0), EM.value_at(st, 's', 360.0), 1e-9))
    ok("色相 359.99° 贴近 0°",
       abs(EM.value_at(st, 'l', 359.99) - EM.value_at(st, 'l', 0.0)) < 1.0)

    # 5 曲线串形态与量程映射
    pts = EM.sample_curve(st, 'l')
    ok("每条 25 个采样点", len(pts) == EM.N_SAMPLES == 25, len(pts))
    ok("采样从 x=0 到 x=1", pts[0][0] == 0.0 and pts[-1][0] == 1.0)
    ok("采样首尾 y 相同（周期）", pts[0][1] == pts[-1][1])
    ok("采样 y 落在 0…1",
       all(0.0 <= y <= 1.0 for _x, y in pts))
    flat = EM.blank_state()
    for kind in EM.KINDS:
        got = [y for _x, y in EM.sample_curve(flat, kind)]
        ok("%s 全零时曲线是 0.5 中线" % kind,
           all(near(y, 0.5, 1e-12) for y in got))

    ok("明度 +50 → 曲线顶 1.0", near(EM.curve_y('l', 50.0), 1.0))
    ok("明度 −50 → 曲线底 0.0", near(EM.curve_y('l', -50.0), 0.0))
    ok("饱和 +100 → 1.0（×1.8）", near(EM.curve_y('s', 100.0), 1.0))
    ok("饱和 −100 → 0.0（×0.2）", near(EM.curve_y('s', -100.0), 0.0))
    ok("饱和 0 → 0.5（×1.0）", near(EM.curve_y('s', 0.0), 0.5))
    ok("色相 +180 → 1.0", near(EM.curve_y('h', 180.0), 1.0))
    ok("色相 −180 → 0.0", near(EM.curve_y('h', -180.0), 0.0))
    ok("曲线纵轴回算值",
       near(EM.curve_value('s', 0.75), 50.0)
       and near(EM.curve_value('h', 0.25), -90.0)
       and near(EM.curve_value('l', 0.6), 10.0))

    txt = EM.curves_string(st)
    segs = txt.split('|')
    ok("曲线串三段", len(segs) == 3, len(segs))
    ok("段名依次 L / C / h",
       [s.split()[0] for s in segs] == ['L', 'C', 'h'],
       [s.split()[0] for s in segs])
    ok("每段 25 个点",
       all(len(s.split()) == 1 + 25 for s in segs),
       [len(s.split()) for s in segs])
    ok("每段首尾 x=0 / x=1",
       all(s.split()[1].startswith("0.000000,") and
           s.split()[-1].startswith("1.000000,") for s in segs))
    ok("每点 x 在 0…1、y 在 0…1",
       all(0.0 <= float(tok.split(',')[0]) <= 1.0 and
           0.0 <= float(tok.split(',')[1]) <= 1.0
           for s in segs for tok in s.split()[1:]))
    props = EM.state_props(st)
    ok("属性里有 curves", props.get('curves') == txt)
    ok("门槛保持算子默认（中性灰豁免）",
       props.get('chroma_low') == 6.0 and props.get('chroma_feather') == 5.0)

    # 6 从曲线串读回（pos=0 时可精确到采样误差内）
    st4 = EM.blank_state()
    st4['h'] = [25.0, -30.0, 0.0, 60.0, -90.0, 0.0, 15.0, -5.0]
    st4['s'] = [0.0, 40.0, -25.0, 70.0, 0.0, -60.0, 20.0, 0.0]
    st4['l'] = [8.0, 0.0, -12.0, 0.0, 20.0, -6.0, 0.0, 4.0]
    rt = EM.parse_curves(EM.curves_string(st4))
    for k in EM.KINDS:
        diff = max(abs(a - b) for a, b in zip(rt[k], st4[k]))
        ok("曲线串读回 %s（pos=0）" % k, diff < 0.6, "maxdiff=%.3f" % diff)
    ok("读回保留平移为 0", rt['pos'] == 0.0)

    # 无名字的旧串也按 L / C / h 顺序认
    unnamed = ("0,0.5 1,0.5|0,0.5 0.5,1 1,0.5|0,0.5 1,0.5")
    up = EM.parse_curves(unnamed)
    ok("无名段回退顺序", near(up['s'][2], 50.0, 1e-6)
       and up['l'] == [0.0] * 8 and up['h'] == [0.0] * 8,
       up['s'])
    ok("读不懂的段是恒等", EM.is_identity(EM.parse_curves("junk||")))

    # 7 节点命中
    st5 = EM.blank_state()
    i, d = EM.hit_node(st5, 44.0)
    ok("44° 命中 45° 节点", i == 1 and near(d, 1.0), (i, d))
    i, d = EM.hit_node(st5, 359.0)
    ok("359° 命中 0° 节点（环形）", i == 0 and near(d, 1.0), (i, d))
    st5['pos'] = 10.0
    i, d = EM.hit_node(st5, 55.0)
    ok("平移后命中跟着走", i == 1 and near(d, 0.0), (i, d))

    # 8 y ↔ 值
    h = 96.0
    y0 = EM.y_from_value('h', 0.0, h)
    ok("值 0 在长条中线", near(y0, h / 2.0))
    ytop = EM.y_from_value('s', 100.0, h)
    ybot = EM.y_from_value('s', -100.0, h)
    ok("正值在上、负值在下", ytop < y0 < ybot)
    ok("y 轴回算往返",
       near(EM.value_from_y('s', EM.y_from_value('s', 37.0, h), h), 37.0)
       and near(EM.value_from_y('l', EM.y_from_value('l', -12.5, h), h), -12.5)
       and near(EM.value_from_y('h', EM.y_from_value('h', -73.0, h), h), -73.0))
    ok("拖出界夹到量程，明度按 0.5 取整",
       EM.value_from_y('l', -9999.0, h) == 50.0
       and EM.value_from_y('l', 9999.0, h) == -50.0
       and EM.value_from_y('l', EM.y_from_value('l', 0.5, h), h) == 0.5)

    # 9 取色：sRGB → LCh(ab) D50 色相 + 自动节点位置
    # 参考值来自 babl「CIE LCH(ab) alpha float」实测（脚本对拍 7 个色，
    # 色相最大差 0.015°）
    for name, rgb, want in (
            ('红', (1.0, 0.0, 0.0), (54.29, 106.84, 40.85)),
            ('绿', (0.0, 1.0, 0.0), (87.82, 113.33, 134.39)),
            ('蓝', (0.0, 0.0, 1.0), (29.57, 131.23, 301.36))):
        L, C, hh = EM.rgb_to_lch(*rgb)
        ok("%s 的 LCh(ab) 与 babl 一致" % name,
           abs(L - want[0]) < 0.05 and abs(C - want[1]) < 0.15
           and abs(hh - want[2]) < 0.05,
           "%.3f %.3f %.3f" % (L, C, hh))
    ok("中性白 C* ≈ 0（低于取色门槛）",
       EM.rgb_to_lch(1.0, 1.0, 1.0)[1] < 0.05)
    ok("中性灰 C* ≈ 0",
       EM.rgb_to_lch(0.5, 0.5, 0.5)[1] < 0.05)
    rt_rgb = EM.lch_to_rgb(*EM.rgb_to_lch(0.78, 0.35, 0.28))
    ok("LCh → sRGB 往返（长条配色）",
       all(abs(a - b) < 1e-4 for a, b in zip(rt_rgb, (0.78, 0.35, 0.28))),
       rt_rgb)

    test_hues = [0.0, 10.0, 22.5, 40.849, 45.0, 100.0, 180.0, 270.0,
                 350.0, 359.9]
    in_range, exact = True, True
    for hh in test_hues:
        pos = EM.placement_for_hue(hh)
        if not (-EM.PLACEMENT - 1e-9 <= pos <= EM.PLACEMENT + 1e-9):
            in_range = False
        idx = EM.aligned_node(hh, pos)
        node_h = EM.node_hues({'pos': pos})[idx]
        d = abs(((node_h - hh + 180.0) % 360.0) - 180.0)
        if d > 1e-3:
            exact = False
    ok("自动偏移总在 ±22.5° 内", in_range)
    ok("自动偏移后有节点正好压在取色色相上", exact)
    ok("0° → 偏移 0°（节点 0）",
       EM.placement_for_hue(0.0) == 0.0
       and EM.aligned_node(0.0, 0.0) == 0)
    ok("45° / 100° / 350° 的偏移与节点",
       EM.placement_for_hue(45.0) == 0.0
       and EM.aligned_node(45.0, 0.0) == 1
       and abs(EM.placement_for_hue(100.0) - 10.0) < 1e-9
       and EM.aligned_node(100.0, 10.0) == 2
       and abs(EM.placement_for_hue(350.0) + 10.0) < 1e-9
       and EM.aligned_node(350.0, -10.0) == 0)
    ok("半格边界 22.5° 取 −22.5°（节点 1）",
       EM.placement_for_hue(22.5) == -22.5
       and EM.aligned_node(22.5, -22.5) == 1)

    st_al = EM.blank_state()
    EM.set_node(st_al, 'l', 3, 20.0)
    pos_r, idx_r = EM.align_hue(st_al, 40.849)
    ok("align_hue 只改 pos、节点数值保留",
       st_al['pos'] == pos_r and abs(pos_r + 4.151) < 1e-3
       and idx_r == 1 and st_al['l'][3] == 20.0
       and EM.node_hues(st_al)[idx_r] == pos_r + 45.0)
    ok("红色取色对齐：节点 2 压在 40.85°",
       abs(((EM.node_hues(st_al)[idx_r] - 40.849 + 180.0) % 360.0)
           - 180.0) < 1e-3)

    # 10 三条长条底图（照 darktable colorequal.c 的 _init_graph_backgrounds + dt UCS HSB）
    def spread(rgb):
        return max(rgb) - min(rgb)

    def hue_of(rgb):
        return EM.rgb_to_lch(rgb[0], rgb[1], rgb[2])[2]

    def dh(a, b):
        return abs((a - b + 180.0) % 360.0 - 180.0)

    d_ucs = EM._ucs_tables()
    ok("dt UCS 最大饱和度 S_max 与 darktable 色域表一致（≈0.1146）",
       abs(d_ucs['s_max'] - 0.11461) < 5e-4, str(d_ucs['s_max']))
    ok("色相条中段 y=0.5 的 LCh 色相 = 横轴刻度、明度约 L* 63",
       all(dh(hue_of(EM.strip_bg_rgb('h', h, 0.5)), h) < 0.6
           and abs(EM.rgb_to_lch(*EM.strip_bg_rgb('h', h, 0.5))[0] - 63.5) < 2.0
           for h in (0.0, 40.85, 98.0, 134.39, 220.0, 301.36)))
    h_mid = EM.strip_bg_rgb('h', 40.0, 0.5)
    h_top = EM.strip_bg_rgb('h', 40.0, 1.0)
    h_bot = EM.strip_bg_rgb('h', 40.0, 0.0)
    ok("色相条竖向转整圈：顶 / 底同色（色相 ±180°）",
       all(abs(a - b) < 1e-9 for a, b in zip(h_top, h_bot))
       and dh(hue_of(h_top), hue_of(h_mid) + 180.0) < 0.8,
       str((hue_of(h_top), hue_of(h_mid))))
    h_q1 = EM.strip_bg_rgb('h', 40.0, 0.25)
    h_q3 = EM.strip_bg_rgb('h', 40.0, 0.75)
    ok("色相条斜向彩虹：四分之一 / 四分之三处各偏 ±90°",
       dh(hue_of(h_q1), hue_of(h_mid) + 90.0) < 0.8
       and dh(hue_of(h_q3), hue_of(h_mid) - 90.0) < 0.8
       and spread(h_q1) > 0.2 and h_q1 != h_top)
    s_bot = EM.strip_bg_rgb('s', 40.0, 0.0)
    s_mid = EM.strip_bg_rgb('s', 40.0, 0.5)
    s_top = EM.strip_bg_rgb('s', 40.0, 1.0)
    ok("饱和度条底边是中性灰（0.65 亮度的 dt UCS 灰，R=G=B≈0.615）",
       spread(s_bot) < 1e-3 and 0.60 < s_bot[0] < 0.63, str(s_bot))
    ok("饱和度条竖向彩度 0 → 满（灰 → 彩）",
       EM.rgb_to_lch(*s_bot)[1] < 0.5
       and EM.rgb_to_lch(*s_bot)[1] < EM.rgb_to_lch(*s_mid)[1]
       < EM.rgb_to_lch(*s_top)[1]
       and EM.rgb_to_lch(*s_top)[1] > 45.0,
       str((EM.rgb_to_lch(*s_bot)[1], EM.rgb_to_lch(*s_mid)[1],
            EM.rgb_to_lch(*s_top)[1])))
    ok("饱和度条顶边 = 色相条中段（同 hue / S_max / 0.65 亮度）",
       all(abs(a - b) < 1e-9 for a, b in zip(s_top, h_mid)))
    ok("饱和度条中段色相仍落在同一列（dt UCS 等色相，与刻度差 < 6°）",
       all(dh(hue_of(EM.strip_bg_rgb('s', h, 0.5)), h) < 6.0
           for h in (0.0, 40.85, 98.0, 134.39, 220.0, 301.36))
       and 2.0 < dh(hue_of(s_mid), 40.0) < 6.0,
       str(hue_of(s_mid)))
    l_bot = EM.strip_bg_rgb('l', 40.0, 0.0)
    l_mid = EM.strip_bg_rgb('l', 40.0, 0.5)
    l_top = EM.strip_bg_rgb('l', 40.0, 1.0)
    ok("明度条底边是黑", max(l_bot) < 1e-9, str(l_bot))
    ok("明度条竖向黑 → 亮（L* 0 → ≈41 → ≈74）",
       EM.rgb_to_lch(*l_bot)[0] < 0.5
       and 38.0 < EM.rgb_to_lch(*l_mid)[0] < 44.0
       and EM.rgb_to_lch(*l_top)[0] > 70.0,
       str((EM.rgb_to_lch(*l_bot)[0], EM.rgb_to_lch(*l_mid)[0],
            EM.rgb_to_lch(*l_top)[0])))
    ok("明度条顶边亮度 1.25 × 底色（dt UCS B=0.8125）",
       abs(EM._UCS_BRIGHT_TOP - 1.25 * EM._UCS_BRIGHT) < 1e-12
       and EM.rgb_to_lch(*l_top)[0] > EM.rgb_to_lch(*l_mid)[0] + 25.0)
    ok("明度条横向仍随色相变色（不是纯灰阶）",
       spread(l_top) > 0.2 and spread(l_mid) > 0.2)
    ok("三条底图互不相同",
       s_top != l_top and h_top != s_top
       and EM.strip_bg_rgb('s', 40.0, 0.3)
       != EM.strip_bg_rgb('l', 40.0, 0.3))
    ok("色相角 360° 环绕",
       all(abs(a - b) < 1e-9 for a, b in zip(
           EM.strip_bg_rgb('s', 0.0, 0.6),
           EM.strip_bg_rgb('s', 360.0, 0.6))))

    print("\n%s  %d assertions" % ("OK" if not FAIL else "FAIL", PASS))
    if FAIL:
        for f in FAIL:
            print("  -", f)
        raise SystemExit(1)


if __name__ == "__main__":
    main()
