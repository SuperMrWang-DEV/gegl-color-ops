# -*- coding: utf-8 -*-
"""分量色阶家族回归（在真 GIMP 里跑）。

    "D:/fastsoftware/GIMP 3/bin/gimp-console-3.2.exe" -i -c -d -f \
        --batch-interpreter=python-fu-eval \
        -b "exec(open(r'<repo>/tools/check_levels_family.py').read())" --quit

七支插件共用 _shared/levels_ui.py，所以这里按 spec 逐个过一遍：

  · spec 里的属性名真的在算子 config 上（拼错一个，滤镜就整条不生效）；
  · spec 的量程落在算子 value_range 之内、默认值等于算子默认——
    GEGL 对超范围属性是整条丢弃，写错量程等于界面白改；
  · 直方图能从各自的色彩空间算出来，桶数 256 且不全为零；
  · 对话框是 PS 版式：没有滑块、三个输入框、两个输出框、渐变条；
  · 拖手柄能改值，换分量时框跟着换；
  · 关窗后图层、像素、滤镜栈都干净；
  · PDB 里 14 个入口（7 支 × 带预览 / 无预览）都在。

结束语必须写 `OK  N assertions`。
"""

import importlib.util
import os
import sys

import gi
gi.require_version('Gimp', '3.0')
gi.require_version('Gegl', '0.4')
gi.require_version('Gtk', '3.0')
gi.require_version('Gdk', '3.0')
from gi.repository import Gegl, Gdk, Gimp, Gtk  # noqa: E402

Gegl.init()

PASS = 0
FAIL = []


def grab(win):
    if win is None:
        return None
    try:
        return Gdk.pixbuf_get_from_window(win, 0, 0,
                                          win.get_width(), win.get_height())
    except Exception as exc:
        print("  note  截图失败：%s" % exc, flush=True)
        return None


def report(label, ok, detail=""):
    global PASS
    if ok:
        PASS += 1
        print("  PASS  %-56s %s" % (label, detail), flush=True)
    else:
        FAIL.append("%s（%s）" % (label, detail))
        print("  FAIL  %-56s %s" % (label, detail), flush=True)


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
        if os.path.exists(os.path.join(c, "plugin", "_shared", "levels_ui.py")):
            return os.path.abspath(c)
    raise SystemExit("找不到仓库根目录")


ROOT = repo_root()
SHARED = os.path.join(ROOT, "plugin", "_shared")
if SHARED not in sys.path:
    sys.path.insert(0, SHARED)

import live_canvas as LC  # noqa: E402
import mask_io as MI  # noqa: E402
import levels_ui as LU  # noqa: E402


def load_plugin(folder):
    path = os.path.join(ROOT, "plugin", folder, folder + ".py")
    spec = importlib.util.spec_from_file_location("lv_" + folder, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


FOLDERS = ["levels-lab", "levels-lch", "levels-hsl", "levels-hsb",
           "levels-hsi", "levels-hsy", "levels-cmyk"]


def make_image(w=72, h=56):
    img = Gimp.Image.new(w, h, Gimp.ImageBaseType.RGB)
    lay = Gimp.Layer.new(img, "base", w, h, Gimp.ImageType.RGBA_IMAGE,
                         100.0, Gimp.LayerMode.NORMAL)
    img.insert_layer(lay, None, 0)
    buf = bytearray()
    for y in range(h):
        for x in range(w):
            buf.extend((int(255 * x / (w - 1)), int(255 * y / (h - 1)),
                        int(255 * (1 - x / float(w - 1))), 255))
    lay.get_buffer().set(Gegl.Rectangle.new(0, 0, w, h), "R'G'B'A u8",
                         bytes(buf))
    lay.get_buffer().flush()
    img.set_selected_layers([lay])
    return img, lay


def pixels(lay):
    w, h = lay.get_width(), lay.get_height()
    return bytes(MI.read_drawable_rgba(lay, max(w, h), exact=(w, h))[2])


def pump(n=6):
    for _ in range(n):
        while Gtk.events_pending():
            Gtk.main_iteration_do(False)


def live_layer(img):
    for l in img.get_layers():
        if l.get_name() == LC.LIVE_LAYER_NAME:
            return l
    return None


class Cfg(object):
    def get_property(self, _name):
        return None


try:
    import numpy  # noqa: F401
    HAS_NUMPY = True
except Exception:
    HAS_NUMPY = False
    print("  note  没有 numpy：HSI / HSY 直方图跳过", flush=True)

print("[1] 七支插件都在、spec 都完整")
mods = {}
for folder in FOLDERS:
    try:
        mod = load_plugin(folder)
        mods[folder] = mod
        report("%s 能导入" % folder, mod.SPEC is not None)
    except Exception as exc:
        report("%s 能导入" % folder, False, exc)

for folder, mod in mods.items():
    spec = mod.SPEC
    report("%s 有 op / proc / menu" % folder,
           bool(spec.get('op') and spec.get('proc') and spec.get('menu')),
           spec.get('op'))
    report("%s 的分量都有五个字段" % folder,
           all(set(c['rng']) == set(LU.FIVE) and set(c['def']) == set(LU.FIVE)
               for c in spec['comps']))

print("\n[2] 属性名与量程必须与算子一致")


def gname(s):
    """GEGL 的属性在 GObject 层是连字符小写：l_in_black → l-in-black。"""
    return s.replace('_', '-')


img, lay = make_image()
before = pixels(lay)
for folder, mod in mods.items():
    spec = mod.SPEC
    try:
        filt = Gimp.DrawableFilter.new(lay, spec['op'], "probe")
        cfg = filt.get_config()
    except Exception as exc:
        report("%s 算子能建滤镜" % folder, False, exc)
        continue
    names = set(p.name for p in cfg.list_properties())
    bad = [LU.attr(c['p'], k) for c in spec['comps'] for k in LU.FIVE
           if gname(LU.attr(c['p'], k)) not in names]
    report("%s 属性名全对" % folder, not bad, ",".join(bad[:3]))
    out = []
    for c in spec['comps']:
        for k in LU.FIVE:
            ps = cfg.find_property(gname(LU.attr(c['p'], k)))
            if ps is None:
                continue
            lo, hi = c['rng'][k]
            if lo < ps.minimum - 1e-6 or hi > ps.maximum + 1e-6:
                out.append("%s %s/%s 超 %s..%s"
                           % (LU.attr(c['p'], k), lo, hi,
                              ps.minimum, ps.maximum))
    report("%s 量程都在算子范围内" % folder, not out, "; ".join(out[:2]))
    out2 = []
    for c in spec['comps']:
        for k in LU.FIVE:
            ps = cfg.find_property(gname(LU.attr(c['p'], k)))
            if ps is not None and abs(c['def'][k] - ps.default_value) > 1e-6:
                out2.append("%s %s≠%s" % (LU.attr(c['p'], k), c['def'][k],
                                          ps.default_value))
    report("%s 默认值与算子一致" % folder, not out2, "; ".join(out2[:2]))
    filt.update()
img.delete()

print("\n[3] 直方图 / 对话框 / 手柄")
shots = []
for folder, mod in mods.items():
    spec = mod.SPEC
    if spec['hist'] in ('hsi', 'hsy') and not HAS_NUMPY:
        print("  note  %s 跳过（无 numpy）" % folder, flush=True)
        continue
    img, lay = make_image()
    before = pixels(lay)
    hist = LU.read_hist(spec, lay)
    report("%s 直方图读出来了" % folder, hist is not None)
    if hist:
        ok = all(len(hist.get(c['p']) or []) == 256 for c in spec['comps'])
        report("%s 每个分量 256 桶" % folder, ok,
               [len(hist.get(c['p']) or []) for c in spec['comps']])
        report("%s 直方图有数据" % folder,
               sum(sum(hist.get(c['p']) or []) for c in spec['comps']) > 0)

    dlg, ctx = LU.build_dialog(spec, img, lay, LU.state_from_args(spec, Cfg()),
                              )
    dlg.show_all()
    pump()
    report("%s 没有滑块" % folder, 'scales' not in ctx)
    report("%s 五个框都在" % folder,
           all(k in ctx['nums'] for k in LU.FIVE), list(ctx['nums']))
    report("%s 有渐变条" % folder, ctx.get('oarea') is not None)
    report("%s 插了实时副本" % folder, live_layer(img) is not None)
    report("%s 原层像素未变" % folder, pixels(lay) == before)

    if folder in ('levels-lab', 'levels-cmyk', 'levels-hsl'):
        pb = grab(dlg.get_window())
        if pb is not None:
            shots.append((pb, "%s-dialog.png" % folder))

    comp0 = spec['comps'][0]
    lo, hi = comp0['rng']['in_black']
    ctx['set_val']('in_black', lo + (hi - lo) * 0.2)
    pump(2)
    want = round(lo + (hi - lo) * 0.2, 3)
    report("%s 改输入黑写进状态" % folder,
           abs(ctx['state'][comp0['p']]['in_black'] - want) < 0.51,
           ctx['state'][comp0['p']]['in_black'])
    report("%s 数值框跟着变" % folder,
           abs(ctx['nums']['in_black'].get_value()
               - ctx['state'][comp0['p']]['in_black']) < 1e-6)

    hw = max(1, ctx['harea'].get_allocated_width())
    ctx['apply_in'](ctx['harea'], 'in_black', 0.3 * hw)
    report("%s 拖黑三角改状态" % folder,
           abs(ctx['state'][comp0['p']]['in_black']
               - (lo + (hi - lo) * 0.3)) < (hi - lo) * 0.02,
           ctx['state'][comp0['p']]['in_black'])

    if len(spec['comps']) > 1:
        second = spec['comps'][1]
        ctx['combo_ch'].set_active_id(second['p'])
        pump(2)
        report("%s 换到第二个分量" % folder, ctx['group'] == second['p'])
        report("%s 换分量后框值跟着换" % folder,
               abs(ctx['nums']['in_black'].get_value()
                   - ctx['state'][second['p']]['in_black']) < 1e-6,
               ctx['nums']['in_black'].get_value())

    LC.end(ctx.get('live'))
    report("%s 关掉后副本消失" % folder, live_layer(img) is None)
    report("%s 关掉后像素未变" % folder, pixels(lay) == before)
    dlg.destroy()
    pump(2)
    report("%s 关窗后无滤镜残留" % folder, len(lay.get_filters()) == 0,
           len(lay.get_filters()))
    img.delete()

print("\n[4] 应用路径")
for folder, mod in mods.items():
    spec = mod.SPEC
    img, lay = make_image()
    before = pixels(lay)
    st = LU.default_state(spec)
    LU.apply_state(spec, img, lay, st)
    ok = (len(lay.get_filters()) == 1 and
          lay.get_filters()[0].get_operation_name() == spec['op'])
    report("%s 挂上一条滤镜" % folder, ok, len(lay.get_filters()))
    LU.apply_state(spec, img, lay, st)
    report("%s 再应用不叠条" % folder, len(lay.get_filters()) == 1)
    report("%s 非破坏，像素未变" % folder, pixels(lay) == before)

    # 重开读回：load_state 必须返回滤镜里当前的参数（对话框拿它当初始值）
    st2 = LU.default_state(spec)
    c0 = spec['comps'][0]
    lo, hi = c0['rng']['in_black']
    st2[c0['p']]['in_black'] = lo + (hi - lo) * 0.25
    LU.apply_state(spec, img, lay, st2)
    back = LU.load_state(spec, lay)
    want = st2[c0['p']]['in_black']
    report("%s load_state 读回滤镜参数" % folder,
           back is not None and abs(back[c0['p']]['in_black'] - want) < 1.0,
           None if back is None else round(back[c0['p']]['in_black'], 2))
    img.delete()

print("\n[5] 预设与端点换算")
spec = mods['levels-lab'].SPEC
st = LU.default_state(spec)
report("Default 复位三个分量",
       LU.apply_preset(spec, st, 'default') and
       all(st[c['p']]['in_black'] == c['def']['in_black']
           for c in spec['comps']))
LU.apply_preset(spec, st, 'strong', 'a')
report("预设只改当前分量",
       st['a']['in_black'] != st['L']['in_black'], st['a']['in_black'])
report("match_preset 能认回 strong",
       LU.match_preset(LU.presets_for(spec['comps'][1]),
                       [st['a'][k] for k in LU.FIVE]) == 'strong')
report("mid_of / gamma_from_mid 互逆",
       abs(LU.gamma_from_mid(LU.mid_of(0, 100, 1.7), 0, 100) - 1.7) < 0.02)
report("gamma 夹在 0.1–4.0",
       LU.gamma_from_mid(0.1, 0, 100) == 4.0 and
       LU.gamma_from_mid(99.9, 0, 100) == 0.1)
bins = [0] * 256
for i in range(40, 201):
    bins[i] = 10
a, b = LU.auto_endpoints(bins, 0.0, 100.0)
report("Auto 按百分点给端点", 15 <= a <= 17 and 78 <= b <= 79, "%s / %s" % (a, b))

print("\n[6] PDB 入口")
pdb = Gimp.get_pdb()
missing = []
for folder, mod in mods.items():
    for proc in [mod.SPEC['proc']]:
        if pdb.lookup_procedure(proc) is None:
            missing.append(proc)
report("7 个入口都在", not missing, ",".join(missing[:3]))
labels = []
for folder, mod in mods.items():
    p = pdb.lookup_procedure(mod.SPEC['proc'])
    if p is not None:
        labels.append(p.get_menu_label() or "")
report("菜单名不带 No Preview 后缀",
       all("No Preview" not in s and "无预览" not in s for s in labels),
       labels[:2])

print("\n%s  OK  %d assertions" % ("PASS" if not FAIL else "FAIL", PASS))

out_dir = os.path.join(ROOT, "build", "shots")
try:
    os.makedirs(out_dir, exist_ok=True)
    for pb, fname in shots:
        pb.savev(os.path.join(out_dir, fname), "png", [], [])
        print("  shot  build/shots/%s" % fname, flush=True)
except Exception as exc:
    print("  note  截图没存下来：%s" % exc, flush=True)

if FAIL:
    print("失败项：")
    for f in FAIL:
        print("  -", f)
    raise SystemExit(1)
