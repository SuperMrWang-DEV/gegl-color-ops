# -*- coding: utf-8 -*-
"""曲线预设菜单的真机回归（在真 GIMP 里跑）。

    "D:/fastsoftware/GIMP 3/bin/gimp-console-3.2.exe" -i -c -d -f \
        --batch-interpreter=python-fu-eval \
        -b "exec(open(r'<repo>/tools/check_curves_presets_gimp.py').read())" --quit

验的是「菜单点下去之后发生了什么」，不是曲线数学（那是 check_curves_presets
的活）：

  A 注册   —— 26 个过程名一个不少，插件能报出它们
  B 落点   —— 点 s-curve 之后图层上真的多了一条 lb:lab-curves 滤镜，
              像素跟着变，而且变的方向对（暗部更暗）
  C 覆盖   —— 同空间再点另一条，仍然是**一条**滤镜、曲线换成新的。
              这是最容易写错的地方：append 第二条不报错，而是两条叠着算
  D 并存   —— 跨空间点（Lab → LCh）该是两条，用户可以只关掉其中一条
  E 门槛   —— lchpull 的六个门槛属性要一起写进去，否则重开对话框会读回
              用户上次的窄门槛，表现为「点了没反应」
  F 读回   —— 点完预设再打开曲线对话框，load_curves 要能读回同一条串
"""

import importlib.util
import os
import sys

import gi
gi.require_version('Gimp', '3.0')
gi.require_version('Gegl', '0.4')
from gi.repository import Gegl, Gimp        # noqa: E402

Gegl.init()

PASS = 0
FAIL = []


def report(label, ok, detail=""):
    global PASS
    if ok:
        PASS += 1
        print("  PASS  %-46s %s" % (label, detail), flush=True)
    else:
        FAIL.append("%s（%s）" % (label, detail))
        print("  FAIL  %-46s %s" % (label, detail), flush=True)


def repo_root():
    cands = []
    try:
        cands.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    except NameError:
        pass
    cwd = os.getcwd()
    cands += [cwd, os.path.join(cwd, "SuperMrWang"),
              os.path.join(cwd, "..", "SuperMrWang")]
    for c in cands:
        if os.path.exists(os.path.join(c, "plugin", "curves", "curves.py")):
            return os.path.abspath(c)
    raise SystemExit("找不到仓库根目录")


ROOT = repo_root()
sys.path.insert(0, os.path.join(ROOT, "plugin", "_shared"))
PLUG = os.path.join(ROOT, "plugin", "curves", "presets", "curves-presets")
sys.path.insert(0, PLUG)

import curve_apply as CA      # noqa: E402
import curve_math as CM       # noqa: E402
import mask_io as MI          # noqa: E402
import presets_data as PD     # noqa: E402


def load(name, rel):
    spec = importlib.util.spec_from_file_location(name, os.path.join(ROOT, rel))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


CP = load("curves_presets", "plugin/curves/presets/curves-presets/curves-presets.py")


def make_image(w=64, h=48):
    img = Gimp.Image.new(w, h, Gimp.ImageBaseType.RGB)
    lay = Gimp.Layer.new(img, "base", w, h, Gimp.ImageType.RGBA_IMAGE,
                         100.0, Gimp.LayerMode.NORMAL)
    img.insert_layer(lay, None, 0)
    buf = bytearray()
    for y in range(h):
        for x in range(w):
            # 左半偏暗、右半偏亮，这样影调曲线一压就能看出方向
            v = 20 + (x * 200) // w
            buf.extend((v, v, v, 255))
    lay.get_buffer().set(Gegl.Rectangle.new(0, 0, w, h), "R'G'B'A u8",
                         bytes(buf))
    lay.get_buffer().flush()
    img.set_selected_layers([lay])
    return img, lay


def pixels(lay):
    w, h = lay.get_width(), lay.get_height()
    return bytes(MI.read_drawable_rgba(lay, max(w, h), exact=(w, h))[2])


def ops_on(lay):
    return [f.get_operation_name() for f in lay.get_filters()]


def merged_pixels(img, lay, op):
    """「点完之后长什么样」。

    滤镜是**显示层**：直接读 drawable 拿到的是没挂滤镜的原始像素，这是曲线
    那一族踩过的坑。所以复制一份、把滤镜 merge 进副本、读副本——原层上的
    活滤镜一个字节不动。
    """
    dup = lay.copy()
    img.insert_layer(dup, None, 0)
    try:
        filt = CA.find_filter(dup, op)
        if filt is not None:
            dup.merge_filter(filt)
        return pixels(dup)
    finally:
        img.remove_layer(dup)


class FakeProc:
    """够 run() 用的最小 procedure。

    真 Gimp.ImageProcedure 建不出来：它的第一个参数必须是**已经跑起来的**
    Gimp.PlugIn 实例，凭空 new 一个会让 libgimp 在 gimp_plug_in_constructed
    里解引用空的 read_channel，直接 abort（不是抛 Python 异常，整个
    python-eval 进程 bail out，连 FAIL 都打不出来）。所以注册那一节只在
    装了插件之后查 PDB，业务逻辑用这个假对象走。
    """

    def __init__(self, name):
        self._name = name

    def get_name(self):
        return self._name

    def new_return_values(self, status, err):
        return (status, err)


def fire(preset_key, img, lay):
    """走插件的 run()，和菜单点击同一条路径（除了 procedure 是假的）。"""
    name = CP.PROC_PREFIX + preset_key
    plug = CP.CurvesPresetsPlugin.__new__(CP.CurvesPresetsPlugin)
    return plug.run(FakeProc(name), Gimp.RunMode.NONINTERACTIVE,
                    img, [lay], None, None)


def status_is_ok(values):
    return bool(values) and values[0] == Gimp.PDBStatusType.SUCCESS


# ---- A. 注册 ---------------------------------------------------------------

def test_register():
    print("\n== A. 注册 ==")
    report("26 个过程", len(CP.PROC_NAMES) == 26, len(CP.PROC_NAMES))
    report("名字都带前缀",
           all(n.startswith("lb-plugin-curves-preset-") for n in CP.PROC_NAMES))
    report("表里每条都有过程",
           set(CP.PROC_NAMES) == set(CP.PROC_PREFIX + p["key"]
                                     for p in PD.PRESETS))
    report("过程名反查得到预设",
           CP.BY_PROC.get(CP.PROC_PREFIX + "s-curve") is PD.BY_KEY["s-curve"])
    report("菜单挂在 Curves → Presets",
           "Curves/Presets" in CP.MENU_ROOT and "Curves/Presets" in CP.MENU_LAYERS,
           (CP.MENU_ROOT, CP.MENU_LAYERS))

    # 真注册只有在装了插件、重启过 GIMP 之后才查得到；没装就跳过，别误报
    pdb = Gimp.get_pdb()
    probe = CP.PROC_PREFIX + "s-curve"
    if pdb.procedure_exists(probe):
        missing = [n for n in CP.PROC_NAMES if not pdb.procedure_exists(n)]
        report("PDB 里 26 个过程都在（已安装）", not missing, missing)
    else:
        print("  skip  PDB 里没有 %s（插件还没装进 GIMP，跳过这一条）" % probe)


# ---- B. 落点 ---------------------------------------------------------------

def test_apply():
    print("\n== B. 落点 ==")
    img, lay = make_image()
    before = pixels(lay)

    res = fire("s-curve", img, lay)
    report("run 返回 SUCCESS", status_is_ok(list(res)),
           [str(v) for v in res])
    report("图层上多了一条 lab-curves",
           ops_on(lay) == ["lb:lab-curves"], ops_on(lay))

    after = merged_pixels(img, lay, "lb:lab-curves")
    report("像素真的变了", after != before)
    # 左半是暗部，S 曲线压暗部 → 变暗
    left_before = before[(24 * 64 + 8) * 4]
    left_after = after[(24 * 64 + 8) * 4]
    report("暗部被压暗（方向对）", left_after < left_before,
           "%d -> %d" % (left_before, left_after))
    right_before = before[(24 * 64 + 56) * 4]
    right_after = after[(24 * 64 + 56) * 4]
    report("亮部被提亮（方向对）", right_after > right_before,
           "%d -> %d" % (right_before, right_after))

    got = CA.load_curves(lay, "lb:lab-curves")
    report("曲线串能读回来", got == PD.preset_text(PD.BY_KEY["s-curve"]),
           (got or "")[:40])
    img.delete()


# ---- C. 覆盖 ---------------------------------------------------------------

def test_overwrite():
    print("\n== C. 同空间覆盖 ==")
    img, lay = make_image()
    fire("s-curve", img, lay)
    n1 = len(lay.get_filters())

    fire("inverse-s", img, lay)
    n2 = len(lay.get_filters())
    report("再点同空间预设仍然只有一条滤镜", n1 == 1 and n2 == 1,
           "%d -> %d" % (n1, n2))

    got = CA.load_curves(lay, "lb:lab-curves")
    report("曲线换成了后点的那条",
           got == PD.preset_text(PD.BY_KEY["inverse-s"]), (got or "")[:40])
    report("不是两条叠着", ops_on(lay) == ["lb:lab-curves"], ops_on(lay))

    # 反 S 把暗部提亮，和 S 曲线方向相反——这是「真的换了」的证据
    px = merged_pixels(img, lay, "lb:lab-curves")
    report("反 S 的暗部比原图亮",
           px[(24 * 64 + 8) * 4] > 20 + (8 * 200) // 64,
           px[(24 * 64 + 8) * 4])
    img.delete()


# ---- D. 跨空间并存 ----------------------------------------------------------

def test_stack():
    print("\n== D. 跨空间并存 ==")
    img, lay = make_image()
    fire("s-curve", img, lay)
    fire("hue-plus-15", img, lay)
    report("两条不同空间的滤镜并存",
           sorted(ops_on(lay)) == ["lb:lab-curves", "lb:lch-curves"],
           ops_on(lay))
    report("两条都读得回来",
           CA.load_curves(lay, "lb:lab-curves") is not None
           and CA.load_curves(lay, "lb:lch-curves") is not None)
    img.delete()


# ---- E. 门槛 ---------------------------------------------------------------

def test_limit():
    print("\n== E. lchpull 门槛 ==")
    img, lay = make_image()
    fire("deeper-sky", img, lay)
    report("挂上的是 lch-pull", ops_on(lay) == ["lb:lch-pull"], ops_on(lay))

    filt = CA.find_filter(lay, "lb:lch-pull")
    cfg = filt.get_config() if filt else None
    vals = {}
    for key in CM.LIMIT_DEFAULT:
        try:
            vals[key] = float(cfg.get_property(key))
        except Exception as exc:
            vals[key] = "ERR:%s" % exc
    report("六个门槛属性都写进去了",
           all(vals[k] == CM.LIMIT_DEFAULT[k] for k in CM.LIMIT_DEFAULT), vals)

    # 先把门槛改成窄的，再点一次预设，应该被重置回默认
    for key in CM.LIMIT_DEFAULT:
        cfg.set_property(key, 1.0)
    filt.update()
    fire("deeper-sky", img, lay)
    filt2 = CA.find_filter(lay, "lb:lch-pull")
    cfg2 = filt2.get_config()
    back = float(cfg2.get_property("chroma-low"))
    report("重设门槛：点预设会重置回默认", abs(back - CM.LIMIT_DEFAULT["chroma-low"]) < 1e-6,
           back)

    got = CA.load_curves(lay, "lb:lch-pull")
    report("lchpull 曲线串也读得回来",
           got == PD.preset_text(PD.BY_KEY["deeper-sky"]), (got or "")[:40])
    img.delete()


# ---- F. 与对话框同一份 ------------------------------------------------

def test_shared_with_dialog():
    print("\n== F. 与对话框共用 ==")
    CUR = load("curves_mod", "plugin/curves/curves.py")
    report("对话框用的也是 curve_apply",
           CUR.apply_curves is CA.apply_curves)
    report("对话框的 find_filter 也是同一份",
           CUR.find_filter is CA.find_filter)

    img, lay = make_image()
    fire("magenta-shift", img, lay)
    report("对话框能读到预设写的串",
           CUR.load_curves(lay, "lb:lab-curves")
           == PD.preset_text(PD.BY_KEY["magenta-shift"]))
    img.delete()


# ---- G. 非破坏 -------------------------------------------------------------

def test_non_destructive():
    print("\n== G. 非破坏 ==")
    img, lay = make_image()
    before = pixels(lay)
    fire("s-curve", img, lay)
    report("原像素一个字节没动", pixels(lay) == before)
    report("效果只存在于滤镜栈上", len(lay.get_filters()) == 1)

    # GIMP 3.2 的 Python 绑定没有 image.undo()：只有 undo_disable / enable /
    # freeze / thaw / group_start / group_end，PDB 里也没有 gimp-image-undo。
    # 所以「按 Ctrl+Z 撤得掉」没法在这里自动化验证——滤镜是 append 上去的
    # （不是 merge 进像素），GIMP 自己的撤销栈会记这一条。
    src = open(os.path.join(PLUG, "curves-presets.py"), encoding="utf-8").read()
    report("run 里没有 merge_filter（不烘焙进像素）",
           "merge_filter" not in src)
    img.delete()


def main():
    test_register()
    test_apply()
    test_overwrite()
    test_stack()
    test_limit()
    test_shared_with_dialog()
    test_non_destructive()

    print("\n%d/%d 通过" % (PASS, PASS + len(FAIL)))
    if FAIL:
        for f in FAIL:
            print("  x %s" % f)
        raise SystemExit(1)


main()
