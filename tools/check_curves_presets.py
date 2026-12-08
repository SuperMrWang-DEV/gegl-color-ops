# -*- coding: utf-8 -*-
"""验收曲线预设表：plugin/curves/presets/curves-presets/presets_data.py

    python tools/check_curves_presets.py

只跑纯 Python，不起 GIMP：预设表本身不 import gi，26 条曲线能全部算出来。

五类检查：
  A 表结构 —— key 唯一、group 都在 GROUPS 里、space 都在 curve_math.SPACES 里
  B 曲线串 —— 控制点没丢、x 严格递增且首尾 0/1、y 落在 0–1
  C 不过冲 —— 采样整条曲线，输出必须单调、不越出相邻控制点的上下界
  D 语义   —— 每条预设的方向可验证（抬黑 / 压白 / 阴影偏蓝 / 250° 压暗…）
  E 胶水   —— 菜单路径、sensitivity、26 个过程名、lchpull 门槛齐全

为什么值得单独跑：曲线串写错一个数字不会报错，只会安静地画出另一条曲线。
b 轴的 +10 单位是 0.5 + 10/255 ≈ 0.539，写成 0.539 + 0.5 会被 clamp 成 1.0，
整片高光变纯黄，而对话框里看不出异常。
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
PLUG = os.path.join(ROOT, "plugin", "curves", "presets", "curves-presets")
sys.path.insert(0, os.path.join(ROOT, "plugin", "_shared"))
sys.path.insert(0, PLUG)

import curve_math as CM          # noqa: E402
import presets_data as PD        # noqa: E402

PASS = 0
FAIL = []
SECTION = ""


def section(name):
    global SECTION
    SECTION = name
    print("\n== %s ==" % name)


def ok(label, cond, detail=""):
    global PASS
    if cond:
        PASS += 1
    else:
        FAIL.append("%s / %s（%s）" % (SECTION, label, detail))
        print("  FAIL %s  %s" % (label, detail))


def near(a, b, tol=1e-6):
    return abs(a - b) <= tol


# ---- A. 表结构 ---------------------------------------------------------------

def test_table():
    section("A. 表结构")
    ok("26 个预设", len(PD.PRESETS) == 26, len(PD.PRESETS))

    keys = [p["key"] for p in PD.PRESETS]
    ok("key 不重复", len(set(keys)) == len(keys),
       [k for k in keys if keys.count(k) > 1])

    group_keys = set(k for k, _lab in PD.GROUPS)
    bad = [p["key"] for p in PD.PRESETS if p["group"] not in group_keys]
    ok("每个 group 都在 GROUPS 里", not bad, bad)

    bad = [p["key"] for p in PD.PRESETS if p["space"] not in CM.SPACES]
    ok("每个 space 都是已知空间", not bad, bad)

    bad = [p["key"] for p in PD.PRESETS if not (p.get("curves") or p.get("pull"))]
    ok("每条都有 curves 或 pull", not bad, bad)

    bad = [p["key"] for p in PD.PRESETS
           if p.get("curves") and p.get("pull")]
    ok("curves 与 pull 不并存", not bad, bad)

    # 四个组各几条：数量写死是为了防止改表时把某一组整组删掉还悄悄通过
    counts = {}
    for p in PD.PRESETS:
        counts[p["group"]] = counts.get(p["group"], 0) + 1
    ok("分组数量 8 / 5 / 6 / 7",
       (counts.get("tone"), counts.get("tint"),
        counts.get("hue"), counts.get("byhue")) == (8, 5, 6, 7), counts)

    ok("label 都不为空", all(p["label"].strip() for p in PD.PRESETS))

    # lchpull 的预设必须有 pull，别的空间必须没有
    bad = [p["key"] for p in PD.PRESETS
           if (p["space"] == "lchpull") != bool(p.get("pull"))]
    ok("只有 lchpull 用 pull", not bad, bad)


# ---- B. 曲线串 ---------------------------------------------------------------

def points_of(preset):
    """预设 → {分量名: 控制点}，走的是插件运行时同一条路径。"""
    text = PD.preset_text(preset)
    return CM.parse_set(preset["space"], text), text


def test_points():
    section("B. 曲线串")
    parts_of = dict((k, [n for n, _r in v["parts"]])
                    for k, v in CM.SPACES.items())

    for preset in PD.PRESETS:
        got, text = points_of(preset)
        name = preset["key"]
        parts = parts_of[preset["space"]]

        ok("%s：分量齐全" % name, set(got) == set(parts), sorted(got))
        if preset.get("pull"):
            ok("%s：牵引生成 25 个控制点" % name,
               all(len(got[n]) == CM.PULL_SAMPLES for n in parts),
               dict((n, len(got[n])) for n in parts))
            ok("%s：串长在算子上限内" % name,
               all(len(got[n]) <= CM.MAX_POINTS for n in parts),
               dict((n, len(got[n])) for n in parts))
            continue

        # 手写串：只有写到的分量才有点，没写的用默认
        wrote = [seg.split(" ", 1)[0] for seg in text.split("|") if seg.strip()]
        ok("%s：串里每个分量名都认识" % name,
           all(w in parts for w in wrote), wrote)
        ok("%s：至少写了一个分量" % name, bool(wrote))

        for comp in wrote:
            pts = got[comp]
            ok("%s.%s：x 严格递增" % (name, comp),
               all(pts[i][0] < pts[i + 1][0] for i in range(len(pts) - 1)), pts)
            # 只查 x：整体平移（偏色组）的首点 y 是 0.03 而不是 0，
            # 尾点 x 也可能是 0.97 让 build() 补端点。x 贴边才是硬要求。
            ok("%s.%s：x 首尾贴边" % (name, comp),
               near(pts[0][0], 0.0) and near(pts[-1][0], 1.0), (pts[0], pts[-1]))
            ok("%s.%s：y 在 0–1" % (name, comp),
               all(0.0 <= y <= 1.0 for _x, y in pts),
               [(x, y) for x, y in pts if not (0.0 <= y <= 1.0)])


# ---- C. 不过冲 ---------------------------------------------------------------

def test_no_overshoot():
    section("C. 不过冲")
    for preset in PD.PRESETS:
        got, _text = points_of(preset)
        for comp, pts in got.items():
            lut = CM.build(pts)[0]
            lo = min(y for _x, y in pts)
            hi = max(y for _x, y in pts)
            # 单调性只对「整条趋势单方向」的曲线要求：按色相定向那批是
            # 高斯窗口，本来就会先降后升（窗口两侧回中性），拿单调去卡它
            # 是错的。越界检查对所有曲线都成立——那才是 Fritsch–Carlson
            # 的意义：不越出相邻控制点的上下界。
            ys = [y for _x, y in pts]
            should_mono = all(ys[i] <= ys[i + 1] + 1e-9
                              for i in range(len(ys) - 1)) or \
                all(ys[i] >= ys[i + 1] - 1e-9 for i in range(len(ys) - 1))
            bad = []
            prev = None
            for i in range(0, 1025):
                v = i / 1024.0
                y = CM.sample(lut, v)
                if y < lo - 2e-3 or y > hi + 2e-3:
                    bad.append((round(v, 4), round(y, 4)))
                if should_mono and prev is not None and abs(y - prev) > 2e-3 \
                        and (y - prev) * (ys[-1] - ys[0]) < 0:
                    bad.append(("non-monotonic", round(v, 4), round(y, 4)))
                prev = y
            ok("%s.%s：采样不越界%s" % (preset["key"], comp,
                                    "也不回退" if should_mono else ""),
               not bad, bad[:4])


# ---- D. 语义 -----------------------------------------------------------------

def curve_at(preset, comp, x):
    got, _text = points_of(preset)
    return CM.sample(CM.build(got[comp])[0], x)


def test_semantics():
    section("D. 语义")
    P = PD.BY_KEY

    # 影调：两端不动、中间拉开
    s = P["s-curve"]
    ok("S 曲线：黑点与白点不动",
       near(curve_at(s, "L", 0.0), 0.0, 2e-3) and near(curve_at(s, "L", 1.0), 1.0, 2e-3))
    ok("S 曲线：暗部压下去、亮部提上来",
       curve_at(s, "L", 0.22) < 0.22 and curve_at(s, "L", 0.78) > 0.78,
       (round(curve_at(s, "L", 0.22), 3), round(curve_at(s, "L", 0.78), 3)))
    ok("S 曲线：中点不动", near(curve_at(s, "L", 0.5), 0.5, 5e-3),
       curve_at(s, "L", 0.5))

    inv = P["inverse-s"]
    ok("反 S：暗部抬、亮部压（与 S 相反）",
       curve_at(inv, "L", 0.22) > 0.22 and curve_at(inv, "L", 0.78) < 0.78,
       (round(curve_at(inv, "L", 0.22), 3), round(curve_at(inv, "L", 0.78), 3)))

    # 抬黑 / 压白：这两个是「褪色」类预设的唯一判据
    ok("褪色胶片：纯黑抬到 0.09",
       near(curve_at(P["faded-film"], "L", 0.0), 0.09, 3e-3),
       curve_at(P["faded-film"], "L", 0.0))
    ok("褪色胶片：纯白压到 0.94",
       near(curve_at(P["faded-film"], "L", 1.0), 0.94, 3e-3),
       curve_at(P["faded-film"], "L", 1.0))
    ok("黑白点压缩：黑点 0.035 / 白点 0.965",
       near(curve_at(P["matte"], "L", 0.0), 0.035, 3e-3)
       and near(curve_at(P["matte"], "L", 1.0), 0.965, 3e-3))

    # 提暗部：黑点必须留在 0，否则整幅发灰
    ok("提暗部：黑点不动、暗部抬亮",
       near(curve_at(P["lift-shadows"], "L", 0.0), 0.0, 2e-3)
       and curve_at(P["lift-shadows"], "L", 0.18) > 0.18,
       round(curve_at(P["lift-shadows"], "L", 0.18), 3))

    # 压高光：白点要收，中段要保住
    ok("压高光：白点收到 0.96、中灰基本不动",
       near(curve_at(P["roll-highlights"], "L", 1.0), 0.96, 3e-3)
       and near(curve_at(P["roll-highlights"], "L", 0.5), 0.48, 1e-2),
       (round(curve_at(P["roll-highlights"], "L", 1.0), 3),
        round(curve_at(P["roll-highlights"], "L", 0.5), 3)))

    ok("高调：中间调明显提亮", curve_at(P["high-key"], "L", 0.35) > 0.50,
       round(curve_at(P["high-key"], "L", 0.35), 3))
    ok("低调：中间调明显压暗", curve_at(P["low-key"], "L", 0.5) < 0.40,
       round(curve_at(P["low-key"], "L", 0.5), 3))

    # 偏色：沿对角线整体平移。判据是「斜率仍然是 1」——斜率一旦小于 1，
    # 那就是在压饱和度，而不是在偏色（第一版就是这么把画面做成黑白的）。
    for key, comp, sign in (("warm-shift", "b", +1), ("cool-shift", "b", -1),
                            ("green-shift", "a", -1), ("magenta-shift", "a", +1)):
        lo = curve_at(P[key], comp, 0.25)
        hi = curve_at(P[key], comp, 0.75)
        # 0.25 -> 0.75 这段的落差：斜率 1 时是 0.5，压掉一半饱和度会掉到
        # 0.25。取 0.44 当门槛（斜率 ≥ 0.88），既容得下偏色带来的轻微压缩，
        # 又能拦住「把轴压窄」那种写法。
        ok("%s：中段没被压饱和度" % key, (hi - lo) > 0.44, round(hi - lo, 4))
        mid = curve_at(P[key], comp, 0.5)
        ok("%s：x=0.5 处偏离 0.5 的方向对" % key,
           (mid - 0.5) * sign > 0.01, round(mid, 4))

    # 去一半饱和：两端压到 0.25 / 0.75，等于 a、b 各乘 0.5
    ds = P["desaturate-half"]
    ok("去一半饱和：a 轴 0 -> 0.25、1 -> 0.75",
       near(curve_at(ds, "a", 0.0), 0.25, 5e-3)
       and near(curve_at(ds, "a", 1.0), 0.75, 5e-3),
       (round(curve_at(ds, "a", 0.0), 3), round(curve_at(ds, "a", 1.0), 3)))
    ok("去一半饱和：b 轴同样", near(curve_at(ds, "b", 0.5), 0.5, 5e-3))

    # 这一条是给「把轴压窄」那个错误兜底的：a/b 轴上的预设，中点必须仍在
    # 0.5 附近（±0.08）。压窄的曲线中点还在 0.5，但两端会挤到 0.5 旁边，
    # 所以再查一次「x=0.25 处不能离 0.25 太远」——去一半饱和是例外，它故意
    # 把端点挪到 0.25/0.75。
    for key in ("warm-shift", "cool-shift", "green-shift", "magenta-shift"):
        for comp in ("a", "b"):
            q = curve_at(P[key], comp, 0.25)
            ok("%s.%s：x=0.25 处没被压扁" % (key, comp),
               abs(q - 0.25) < 0.08, round(q, 4))

    # 色相：0.5 是零偏移，整条平线的 y 就是偏移量
    ok("色相 +15°：整条 0.5417（= 15/360）",
       near(curve_at(P["hue-plus-15"], "h", 0.0), 0.5 + 15 / 360.0, 1e-3)
       and near(curve_at(P["hue-plus-15"], "h", 0.7), 0.5 + 15 / 360.0, 1e-3))
    ok("色相 −15°：整条 0.4583",
       near(curve_at(P["hue-minus-15"], "h", 0.0), 0.5 - 15 / 360.0, 1e-3))
    ok("互补 180°：整条贴 0（−180 ≡ +180）",
       near(curve_at(P["hue-180"], "h", 0.0), 0.0, 3e-3)
       and near(curve_at(P["hue-180"], "h", 0.5), 0.0, 3e-3))
    ok("互补 180°：不是「什么都不做」", abs(curve_at(P["hue-180"], "h", 0.5) - 0.5) > 0.4)

    # 局部色相：中心偏、两侧回中性
    g = P["shift-greens"]
    ok("只转绿：130° 处偏约 −21°",
       near(curve_at(g, "h", 130 / 360.0), 0.5 - 21 / 360.0, 1.2e-2),
       round(curve_at(g, "h", 130 / 360.0), 4))
    ok("只转绿：红与蓝区域回到中性",
       near(curve_at(g, "h", 0.05), 0.5, 2e-3)
       and near(curve_at(g, "h", 0.95), 0.5, 2e-3))
    b = P["shift-blues"]
    ok("只转蓝：255° 处往青偏（y > 0.5）",
       curve_at(b, "h", 255 / 360.0) > 0.52,
       round(curve_at(b, "h", 255 / 360.0), 4))
    r = P["shift-reds"]
    ok("只转红：30° 处往橙偏（y > 0.5）",
       curve_at(r, "h", 30 / 360.0) > 0.52,
       round(curve_at(r, "h", 30 / 360.0), 4))

    # LCh Pull：色相窗口中心要动，对面要不动
    for key, hue, comp, sign in (
            ("deeper-sky", 250.0, "L", -1),      # 压暗
            ("deeper-sky", 250.0, "C", +1),      # 加饱和
            ("bluer-sky", 238.0, "h", -1),       # 往蓝偏
            ("brighter-skin", 35.0, "L", +1),
            ("rosier-skin", 30.0, "C", +1),
            ("greener-foliage", 120.0, "C", +1),
            ("autumn-foliage", 110.0, "h", -1),
            ("desaturate-magenta", 310.0, "C", -1)):
        v = curve_at(P[key], comp, hue / 360.0)
        ok("%s.%s：在 %g° 处向%s" % (key, comp, hue,
                                    "下" if sign < 0 else "上"),
           (v < 0.5 - 1e-3) if sign < 0 else (v > 0.5 + 1e-3), round(v, 4))
        far = (hue + 180.0) % 360.0
        ok("%s.%s：对面 %g° 基本不动" % (key, comp, far),
           near(curve_at(P[key], comp, far / 360.0), 0.5, 5e-3),
           round(curve_at(P[key], comp, far / 360.0), 4))


# ---- E. 胶水 -----------------------------------------------------------------

def test_glue():
    section("E. 胶水")
    src = open(os.path.join(PLUG, "curves-presets.py"), encoding="utf-8").read()

    ok("过程名带统一前缀", "lb-plugin-curves-preset-" in src)
    ok("注册到 Curves → Presets（图像菜单）",
       "<Image>/SuperMrWang/Curves/Presets" in src)
    ok("也挂到图层右键", "<Layers>/SuperMrWang/Curves/Presets" in src)
    ok("只对 RGB 图生效", 'set_image_types("RGB*")' in src)
    ok("要求选中一个 drawable", "DRAWABLE" in src)
    ok("走共享的 apply_curves（与对话框同一条滤镜）",
       "CA.apply_curves" in src and "curve_apply" in src)
    ok("不烘焙：预设只挂活滤镜",
       "OUTPUT_FILTER" in src and "merge_filter" not in src)
    ok("26 个过程名由表生成", "PROC_PREFIX + p['key']" in src)

    # 预设表不 import gi，纯 Python 才能直接跑（这条是给未来的自己看的）
    data_src = open(os.path.join(PLUG, "presets_data.py"), encoding="utf-8").read()
    ok("presets_data 不 import gi", "\nimport gi" not in data_src)

    # lchpull 的门槛必须全给，否则重开对话框会读回用户上次的窄门槛
    for preset in PD.PRESETS:
        lim = PD.preset_limit(preset)
        if preset["space"] == "lchpull":
            ok("%s：门槛给全 6 个键" % preset["key"],
               lim is not None and set(lim) == set(CM.LIMIT_DEFAULT), lim)
        else:
            ok("%s：非 lchpull 不给门槛" % preset["key"], lim is None, lim)

    # 曲线串能被算子解析回来，且分量名对得上（防止把 a/b 写成 L）
    for preset in PD.PRESETS:
        if preset.get("pull"):
            continue
        got = CM.parse_set(preset["space"], PD.preset_text(preset))
        wrote = [seg.split(" ", 1)[0] for seg in preset["curves"].split("|")]
        parts = [n for n, _r in CM.SPACES[preset["space"]]["parts"]]
        ok("%s：写的分量属于这个空间" % preset["key"],
           all(w in parts for w in wrote), (wrote, parts))
        for comp in wrote:
            ok("%s.%s：解析回来点数一致" % (preset["key"], comp),
               len(got[comp]) == len(CM.parse_points(
                   preset["curves"].split("|")[wrote.index(comp)]
                   .split(" ", 1)[1])), len(got[comp]))


def main():
    test_table()
    test_points()
    test_no_overshoot()
    test_semantics()
    test_glue()

    print("\n%d/%d 通过" % (PASS, PASS + len(FAIL)))
    if FAIL:
        for f in FAIL:
            print("  x %s" % f)
        sys.exit(1)


if __name__ == "__main__":
    main()
