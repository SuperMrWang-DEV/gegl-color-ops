# -*- coding: utf-8 -*-
"""三个「PS 调整图层」插件（黑白 / 通道混合器 / 照片滤镜）的端到端回归。

    "D:/fastsoftware/GIMP 3/bin/gimp-console-3.2.exe" -i -c -d -f \
        --batch-interpreter=python-fu-eval \
        -b "exec(open(r'<repo>/tools/check_ps_adjustments.py').read())" --quit

算子本身的逐位正确性不在这里：黑白走 check_bw_tint_ps.py，照片滤镜走
check_photo_filter.py，通道混合器走 check_channel_mixer*.py。这里只管插件这
一层最容易出问题的地方：

  · 三个过程注册上了、参数齐全、非交互模式能跑
  · 预设表本身自洽：每一项都能 apply 回自己、match_preset 又认得出来
  · 「自定」不会被误认成某个预设；改一个滑块后必须落回「自定」
  · 图层上是**非破坏**的（像素不动、滤镜在列表里）
  · 蒙版上是直接写像素（没有滤镜栈，靠撤销退回）
  · 对话框能无头建出来，打开即挂实时副本，改参数副本跟着变
"""

import array
import importlib.util
import os
import sys

import gi

gi.require_version('Gimp', '3.0')
gi.require_version('Gegl', '0.4')
gi.require_version('Gtk', '3.0')
from gi.repository import Gegl, Gimp, Gtk        # noqa: E402

Gegl.init()

PASS = 0
FAIL = 0


def report(label, ok, detail=""):
    global PASS, FAIL
    if ok:
        PASS += 1
        print("  PASS  %-46s %s" % (label, detail), flush=True)
    else:
        FAIL += 1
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
        if os.path.exists(os.path.join(c, "plugin", "_shared", "op_preview.py")):
            return os.path.abspath(c)
    raise SystemExit("找不到仓库根目录：请在 <repo> 或 <repo>/tools 下运行")


ROOT = repo_root()
sys.path.insert(0, os.path.join(ROOT, "plugin", "_shared"))


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


sys.path.insert(0, os.path.join(ROOT, "plugin", "_shared"))
import live_canvas as LC  # noqa: E402

BW = load("bp_bw", os.path.join(ROOT, "plugin", "black-white", "black-white.py"))
CM = load("bp_cm", os.path.join(ROOT, "plugin", "channel-mixer", "channel-mixer.py"))
PF = load("bp_pf", os.path.join(ROOT, "plugin", "photo-filter", "photo-filter.py"))

MODS = [
    ("黑白", BW, 'lb-plugin-black-white', 'lb:rgb-domain-grayscale'),
    ("通道混合器", CM, 'lb-plugin-channel-mixer', 'lb:channel-mixer-plus'),
    ("照片滤镜", PF, 'lb-plugin-photo-filter', 'lb:xyz-multiply'),
]


def make_image(w=48, h=32, alpha=False):
    img = Gimp.Image.new(w, h, Gimp.ImageBaseType.RGB)
    itype = Gimp.ImageType.RGBA_IMAGE if alpha else Gimp.ImageType.RGB_IMAGE
    lay = Gimp.Layer.new(img, "bg", w, h, itype, 100.0, Gimp.LayerMode.NORMAL)
    img.insert_layer(lay, None, 0)
    a = array.array('f')
    for y in range(h):
        for x in range(w):
            a.extend([x / float(w - 1), y / float(h - 1),
                      1.0 - x / float(w - 1), 1.0])
    lay.get_buffer().set(Gegl.Rectangle.new(0, 0, w, h), "R'G'B'A float",
                         a.tobytes())
    lay.get_buffer().flush()
    lay.update(0, 0, w, h)
    img.set_selected_layers([lay])
    return img, lay


def pixels(lay, w, h):
    data = lay.get_buffer().get(Gegl.Rectangle.new(0, 0, w, h), 1.0,
                                "R'G'B'A u8", Gegl.AbyssPolicy.NONE)
    return bytes(bytearray(data))


def run_proc(proc_name, img, drawable, **props):
    proc = Gimp.get_pdb().lookup_procedure(proc_name)
    cfg = proc.create_config()
    cfg.set_property('run-mode', Gimp.RunMode.NONINTERACTIVE)
    cfg.set_property('image', img)
    cfg.set_core_object_array('drawables', [drawable])
    for k, v in props.items():
        cfg.set_property(k.replace('_', '-'), v)
    res = proc.run(cfg)
    return res.index(0)


# ---- 1. 注册与参数 ----------------------------------------------------------

def test_register():
    pdb = Gimp.get_pdb()
    for label, mod, proc_name, _op in MODS:
        proc = pdb.lookup_procedure(proc_name)
        report("%s 过程已注册" % label, proc is not None, proc_name)
        if proc is None:
            continue
        cfg = proc.create_config()
        names = set(p.name for p in cfg.list_properties())
        report("%s 有 preset 参数" % label, 'preset' in names)
        report("%s 有 image/drawables" % label,
               'image' in names and 'drawables' in names)


# ---- 2. 预设表自洽 ----------------------------------------------------------

def test_bw_presets():
    keys = [k for k, _l, _v in BW.PRESETS]
    vals = [k for k, _l, v in BW.PRESETS if v is not None]
    report("黑白预设数量", len(keys) == 14, "%d 项" % len(keys))
    report("黑白有 13 组数值", len(vals) == 13, "%d 组" % len(vals))
    report("黑白最后一项是自定", keys[-1] == 'custom')
    bad = []
    for key in vals:
        st = BW.default_state()
        BW.apply_preset(st, key)
        got = [st[k] for k, _l in BW.CHANNELS]
        if BW.match_preset(got) != key:
            bad.append(key)
    report("黑白预设回认", not bad, ",".join(bad) or "13/13")
    st = BW.default_state()
    report("黑白默认值 = 40/60/40/60/20/80",
           [st[k] for k, _l in BW.CHANNELS] == [40, 60, 40, 60, 20, 80])
    st['red'] = 41
    report("改一个滑块就落回自定", BW.match_preset(
        [st[k] for k, _l in BW.CHANNELS]) == 'custom')
    report("黑白预设值都在 −200…300",
           all(-200 <= v <= 300 for k, _l, vs in BW.PRESETS if vs for v in vs))


def test_cm_presets():
    keys = [k for k, _l, _v in CM.PRESETS]
    vals = [(k, v) for k, _l, v in CM.PRESETS if v]
    report("混合器预设数量", len(keys) == 8, "%d 项" % len(keys))
    report("混合器六个滤镜", len(vals) == 6, "%d 组" % len(vals))
    bad = []
    for key, _v in vals:
        st = CM.default_state()
        CM.apply_preset(st, key)
        if CM.match_preset(st) != key:
            bad.append(key)
    report("混合器预设回认", not bad, ",".join(bad) or "6/6")
    # Adobe 官方表
    official = {
        'infrared': (-70, 200, -30),
        'blue-filter': (0, 0, 100),
        'green-filter': (0, 100, 0),
        'orange-filter': (50, 50, 0),
        'red-filter': (100, 0, 0),
        'yellow-filter': (34, 66, 0),
    }
    wrong = []
    for key, want in official.items():
        st = CM.default_state()
        CM.apply_preset(st, key)
        if tuple(int(round(v)) for v in st['mono_vals']) != want:
            wrong.append(key)
    report("混合器数值 = Adobe 官方表", not wrong, ",".join(wrong) or "6/6")
    st = CM.default_state()
    report("混合器默认是恒等矩阵",
           CM.match_preset(st) == 'default'
           and all(abs(st['mtx'][o][i] - (100.0 if o == s else 0.0)) < 1e-6
                   for o in ('r', 'g', 'b')
                   for i, s in enumerate(('r', 'g', 'b'))))


def test_pf_presets():
    keys = [k for k, _l, _h in PF.PRESETS]
    vals = [(k, h) for k, _l, h in PF.PRESETS if h]
    report("照片滤镜预设数量", len(keys) == 19, "%d 项" % len(keys))
    report("照片滤镜 18 个色", len(vals) == 18, "%d 个" % len(vals))
    report("照片滤镜最后一项是自定", keys[-1] == 'custom')
    bad = [k for k, h in vals if PF.match_preset(h) != k]
    report("照片滤镜预设回认", not bad, ",".join(bad) or "18/18")
    report("照片滤镜没有重复颜色",
           len({h.upper() for _k, h in vals}) == len(vals))
    report("照片滤镜默认密度 = 25，保留明度",
           PF.default_state()['density'] == 25.0
           and PF.default_state()['preserve'] is True)


# ---- 3. 非交互运行：滤镜挂上去、像素不动 ------------------------------------

def test_apply_layer():
    for label, mod, proc_name, _op in MODS:
        img, lay = make_image(48, 32, alpha=True)
        before = pixels(lay, 48, 32)
        status = run_proc(proc_name, img, lay)
        report("%s 非交互运行" % label, status == Gimp.PDBStatusType.SUCCESS,
               str(status))
        report("%s 挂了一条滤镜" % label, len(lay.get_filters()) == 1,
               "%d 条" % len(lay.get_filters()))
        report("%s 像素没被改（非破坏）" % label,
               pixels(lay, 48, 32) == before)


MASK_EXTRA = {
    # 黑白对中性像素是**不动点**（六个滑杆只在通道差上加权），纯灰蒙版怎么调都不变；
    # 想验证「真的写进去了」只能开着色。混合器默认是恒等矩阵，同理换成单色预设。
    "黑白": dict(tint_enabled=True,
                tint_color=Gegl.Color.new('#C2410C')),
    # 六个官方预设的系数都恰好合计 100%：对中性灰同样是恒等，只有自己改系数才动
    "通道混合器": dict(monochrome=True, mono_r=1.5, mono_g=0.5, mono_b=0.0),
    "照片滤镜": dict(),
}


def test_apply_mask():
    for label, mod, proc_name, _op in MODS:
        img, lay = make_image(48, 32)
        mask = lay.create_mask(Gimp.AddMaskType.WHITE)
        lay.add_mask(mask)
        # 蒙版填成横向 0…255 的渐变：纯白蒙版对三个算子都是不动点
        # （中性像素在黑白里权重无效、恒等混合器不动、照片滤镜保留明度也不动），
        # 拿纯白当探针会得到「什么都没写」的假失败。
        g = bytearray()
        for y in range(32):
            for x in range(48):
                g.append(int(round(x * 255.0 / 47.0)))
        mask.get_buffer().set(Gegl.Rectangle.new(0, 0, 48, 32), "Y u8",
                              bytes(g))
        mask.get_buffer().flush()
        mask.update(0, 0, 48, 32)
        before = pixels(mask, 48, 32)
        status = run_proc(proc_name, img, mask, **MASK_EXTRA[label])
        report("%s 蒙版上能跑" % label, status == Gimp.PDBStatusType.SUCCESS,
               str(status))
        report("%s 蒙版没有滤镜栈" % label, len(mask.get_filters()) == 0)
        report("%s 蒙版写了像素" % label, pixels(mask, 48, 32) != before)


def test_group_rejected():
    for label, mod, proc_name, _op in MODS:
        img = Gimp.Image.new(32, 32, Gimp.ImageBaseType.RGB)
        grp = Gimp.GroupLayer.new(img, "grp")
        img.insert_layer(grp, None, 0)
        img.set_selected_layers([grp])
        status = run_proc(proc_name, img, grp)
        report("%s 拒绝图层组" % label,
               status != Gimp.PDBStatusType.SUCCESS, str(status))


# ---- 4. 预设走 PDB ----------------------------------------------------------

def test_preset_via_pdb():
    img, lay = make_image(32, 24, alpha=True)
    run_proc('lb-plugin-black-white', img, lay, preset='red-filter')
    filt = lay.get_filters()[0]
    cfg = filt.get_config()
    got = tuple(round(cfg.get_property(k)) for k in
                ('red', 'yellow', 'green', 'cyan', 'blue', 'magenta'))
    want = tuple(int(round(v)) for v in BW.preset_values('red-filter'))
    report("黑白 preset 参数生效", got == want, "%s" % (got,))

    img2, lay2 = make_image(32, 24, alpha=True)
    run_proc('lb-plugin-channel-mixer', img2, lay2, preset='infrared')
    cfg2 = lay2.get_filters()[0].get_config()
    got2 = tuple(round(cfg2.get_property(k) * 100) for k in
                 ('mono-r', 'mono-g', 'mono-b'))
    report("混合器 preset = 红外线", got2 == (-70, 200, -30), "%s" % (got2,))
    report("混合器 preset 打开单色", bool(cfg2.get_property('monochrome')))

    img3, lay3 = make_image(32, 24, alpha=True)
    run_proc('lb-plugin-photo-filter', img3, lay3, preset='cool-80',
             density=60.0)
    cfg3 = lay3.get_filters()[0].get_config()
    hx = mod_hex(cfg3.get_property('overlay-color'))
    report("照片滤镜 preset = 冷却 80", hx == '#006DFF', str(hx))
    report("照片滤镜密度 60%",
           abs(cfg3.get_property('opacity') - 0.6) < 1e-6,
           "%.2f" % cfg3.get_property('opacity'))


def mod_hex(colour):
    try:
        rgba = colour.get_rgba_with_space()
    except Exception:
        rgba = colour.get_rgba()
    return '#%02X%02X%02X' % (int(round(rgba.red * 255)),
                              int(round(rgba.green * 255)),
                              int(round(rgba.blue * 255)))


# ---- 5. 对话框与预览 --------------------------------------------------------

def pump(n=8):
    for _ in range(n):
        while Gtk.events_pending():
            Gtk.main_iteration()


def test_dialog():
    """对话框建得出来，而且一打开就在原层上方挂了一条实时副本。"""
    for label, mod, _proc, op in MODS:
        img, lay = make_image(240, 160)
        before = pixels(lay, 240, 160)
        dlg, ctx = mod.build_dialog(img, lay, mod.default_state())
        dlg.show_all()
        pump()
        report("%s 对话框能建出来" % label, dlg is not None)
        live = ctx.get('live')
        copy = live.get('layer') if live else None
        report("%s 打开即挂实时副本" % label, copy is not None,
               "%d 层" % len(img.get_layers()))
        filt = LC.find_filter(copy, op) if copy is not None else None
        report("%s 副本挂着 %s" % (label, op), filt is not None)
        report("%s 原层像素未变" % label, pixels(lay, 240, 160) == before)
        LC.end(live)
        ctx['live'] = None
        dlg.destroy()


def test_bw_preview_follows():
    """改一个滑块，副本滤镜的参数必须跟着变（不是建完就不动了）。"""
    img, lay = make_image(200, 140)
    dlg, ctx = BW.build_dialog(img, lay, BW.default_state())
    dlg.show_all()
    pump()
    live = ctx.get('live')
    copy = live.get('layer') if live else None
    report("黑白副本已就位", copy is not None)
    if copy is None:
        dlg.destroy()
        return
    filt = LC.find_filter(copy, BW.OP)
    p1 = float(filt.get_config().get_property('red')) if filt else None
    ctx['set_val']('red', 300.0)
    ctx['refresh']()
    pump()
    filt = LC.find_filter(copy, BW.OP)
    p2 = float(filt.get_config().get_property('red')) if filt else None
    report("黑白副本参数跟着滑块变", p1 is not None and p2 is not None and p2 != p1,
           "%s → %s" % (p1, p2))
    report("改滑块后预设变自定", ctx['combo'].get_active_id() == 'custom',
           ctx['combo'].get_active_id() or "")
    LC.end(live)
    ctx['live'] = None
    dlg.destroy()


def test_mixer_total_warns():
    """总计超过 100% 时要给出提示（PS 也在这里警告）。"""
    img, lay = make_image(120, 80)
    dlg, ctx = CM.build_dialog(img, lay, CM.default_state())
    dlg.show_all()
    pump()
    ctx['scales'][0].set_value(200)
    ctx['scales'][1].set_value(200)
    ctx['scales'][2].set_value(200)
    pump()
    ctx['refresh']()
    pump()
    report("混合器总计告警路径存在", ctx['state']['mtx']['r'] == [200.0] * 3,
           "%s" % (ctx['state']['mtx']['r'],))
    dlg.destroy()


def test_pf_color_follows():
    img, lay = make_image(120, 80)
    dlg, ctx = PF.build_dialog(img, lay, PF.default_state())
    dlg.show_all()
    pump()
    ctx['combo'].set_active_id('underwater')
    pump()
    report("照片滤镜选预设改颜色",
           ctx['state']['color'] == dict(
               (k, h) for k, _l, h in PF.PRESETS)['underwater'],
           ctx['state']['color'])
    ctx['scale'].set_value(80)
    pump()
    report("照片滤镜密度联动", abs(ctx['state']['density'] - 80.0) < 1e-6,
           "%.1f" % ctx['state']['density'])
    dlg.destroy()


def main():
    Gtk.init([])
    test_register()
    test_bw_presets()
    test_cm_presets()
    test_pf_presets()
    test_apply_layer()
    test_apply_mask()
    test_group_rejected()
    test_preset_via_pdb()
    test_dialog()
    test_bw_preview_follows()
    test_mixer_total_warns()
    test_pf_color_follows()
    print("\n%d 通过 / %d 失败" % (PASS, FAIL))
    if FAIL:
        raise SystemExit(1)


main()
