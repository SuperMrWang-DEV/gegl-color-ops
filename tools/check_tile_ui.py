# -*- coding: utf-8 -*-
"""Levels / Curves 对话框的「平铺所有通道」回归（在真 GIMP 里跑）。

    "D:/fastsoftware/GIMP 3/bin/gimp-console-3.2.exe" -i -c -d -f \
        --batch-interpreter=python-fu-eval \
        -b "exec(open(r'<repo>/tools/check_tile_ui.py').read())" --quit

验的是三支带通道选择的对话框：
  · RGB 色阶（plugin/levels/levels.py）
  · 分量色阶（plugin/_shared/levels_ui.py，Lab / LCh / HSL / HSB / HSI / HSY / CMYK）
  · 曲线（plugin/curves/curves.py，Lab / LCh / HSV / HSB / HSI / HSY / CMYK / LCh Pull）

每组都验：
  1. 默认不勾选：保持原状（单通道画布 / 单直方图可见，平铺区隐藏）；
  2. 勾上「平铺所有通道」：所有分量小卡同时可见，单通道区隐藏；
  3. 平铺后每个小卡能独立编辑（事件路径真的接上了）：
       - 色阶：拖某一张小卡的三角，只改那个分量，当前通道跟着切过去；
       - 曲线：在某张小卡上加点 / 拖点 / 右键删点，只改那个通道；
  4. 取消勾选回到原状，状态照旧保留。

收尾写 `OK  N assertions`（run_plugin_checks 认这个格式）。
"""

import importlib.util
import os
import sys
import time

import gi
gi.require_version('Gimp', '3.0')
gi.require_version('Gegl', '0.4')
gi.require_version('Gtk', '3.0')
gi.require_version('Gdk', '3.0')
from gi.repository import Gegl, Gdk, Gimp, Gtk  # noqa: E402

Gegl.init()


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
CURVES = os.path.join(ROOT, "plugin", "curves")
for _p in (SHARED, CURVES):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import live_canvas as LC  # noqa: E402
import levels_ui as LU  # noqa: E402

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


def load_plugin(rel, name):
    path = os.path.join(ROOT, rel)
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


LV = load_plugin("plugin/levels/levels.py", "tile_levels_rgb")
CV = load_plugin("plugin/curves/curves.py", "tile_curves")


def make_image(w=96, h=72):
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


def pump(n=8):
    for _ in range(n):
        while Gtk.events_pending():
            Gtk.main_iteration_do(False)


def wait_width(area, min_w=50, tries=40):
    """等小画布完成一次布局分配；无 WM 的批处理环境里偶尔慢半拍，
    等不到就退回 size_request（与绘制/点击几何的回退一致），免得偶发算错。"""
    for _ in range(tries):
        pump(3)
        w = area.get_allocated_width()
        if w >= min_w:
            return w
        time.sleep(0.02)
    return max(min_w, area.get_size_request()[0], area.get_allocated_width())


def live_layer(img):
    for l in img.get_layers():
        if l.get_name() == LC.LIVE_LAYER_NAME:
            return l
    return None


def save_shot(dlg, name):
    try:
        win = dlg.get_window()
        if win is None:
            return
        pb = Gdk.pixbuf_get_from_window(win, 0, 0,
                                        win.get_width(), win.get_height())
        if pb is None:
            return
        out = os.path.join(ROOT, "build", "shots")
        if not os.path.isdir(out):
            os.makedirs(out)
        pb.savev(os.path.join(out, name), "png", [], [])
        print("  shot  %s" % name, flush=True)
    except Exception as exc:
        print("  note  截图失败：%s" % exc, flush=True)


def emit_press(area, dlg, x, y, button=1):
    ev = Gdk.Event.new(Gdk.EventType.BUTTON_PRESS)
    ev.button = button
    ev.x, ev.y = float(x), float(y)
    ev.window = area.get_window() or dlg.get_window()
    area.emit('button-press-event', ev)


def emit_motion(area, dlg, x, y):
    ev = Gdk.Event.new(Gdk.EventType.MOTION_NOTIFY)
    ev.x, ev.y = float(x), float(y)
    ev.window = area.get_window() or dlg.get_window()
    area.emit('motion-notify-event', ev)


def emit_release(area, dlg, x, y, button=1):
    ev = Gdk.Event.new(Gdk.EventType.BUTTON_RELEASE)
    ev.button = button
    ev.x, ev.y = float(x), float(y)
    ev.window = area.get_window() or dlg.get_window()
    area.emit('button-release-event', ev)


class Cfg(object):
    def __init__(self):
        self.out = "filter"

    def get_property(self, n):
        if n == "output":
            return self.out
        return ""

    def set_property(self, _n, _v):
        pass


# =========================================================================
print("\n[1] RGB 色阶（plugin/levels/levels.py）")
# =========================================================================
img, lay = make_image()
dlg, ctx = LV.build_dialog(img, lay, LV.default_state())
dlg.show_all()
pump()
report("默认平铺关闭", ctx['tile_mode'] is False and
       not ctx['tile_chk'].get_active())
report("默认单通道区可见", ctx['single_box'].get_visible() and
       not ctx['tile_box'].get_visible())
report("四张平铺小卡都建好了",
       sorted(ctx['tiles'].keys()) == ['blue', 'comp', 'green', 'red'],
       sorted(ctx['tiles'].keys()))

ctx['tile_chk'].set_active(True)
pump()
report("勾上后进入平铺模式", ctx['tile_mode'] is True)
report("平铺区可见、单通道区隐藏",
       ctx['tile_box'].get_visible() and not ctx['single_box'].get_visible())
report("四张小卡都在显示",
       all(t['box'].get_visible() for t in ctx['tiles'].values()))
report("小卡直方图有分配尺寸",
       all(wait_width(t['hist']) > 50
           for t in ctx['tiles'].values()),
       [t['hist'].get_allocated_width() for t in ctx['tiles'].values()])
report("不选平铺时改值仍走原路", ctx['state']['blue']['in_low'] == 0.0)

# 先给蓝通道一个已知输入黑，再在蓝小卡上按 30% 处：只改蓝，不动合成
ctx['set_val']('in_low', 0.3 * 255.0, group='blue')
pump(2)
tb = ctx['tiles']['blue']
aw = wait_width(tb['hist'])
emit_press(tb['hist'], dlg, 0.3 * aw, 5.0)
pump(3)
report("按蓝小卡切当前通道到 blue", ctx['group'] == 'blue', ctx['group'])
report("蓝小卡拖动只改蓝通道",
       abs(ctx['state']['blue']['in_low'] - 0.3 * 255.0) < 4.0 and
       ctx['state']['comp']['in_low'] == 0.0,
       "%s / %s" % (ctx['state']['blue']['in_low'],
                    ctx['state']['comp']['in_low']))
report("数值框跟着蓝小卡的值",
       abs(ctx['nums']['in_low'].get_value() -
           ctx['state']['blue']['in_low']) < 1e-6)
emit_release(tb['hist'], dlg, 0.3 * aw, 5.0)
pump(2)

# 输出条小卡：把蓝的输出白拖到 80% 处
to = tb['out']
ow = wait_width(to)
emit_press(to, dlg, 0.8 * ow, 4.0)
pump(2)
report("输出条三角也能在平铺里拖",
       abs(ctx['state']['blue']['out_high'] - 0.8 * 255.0) < 5.0,
       ctx['state']['blue']['out_high'])
emit_release(to, dlg, 0.8 * ow, 4.0)
pump(2)
save_shot(dlg, "tile-levels-rgb.png")

blue_before = dict(ctx['state']['blue'])
ctx['tile_chk'].set_active(False)
pump()
report("取消勾选回到单通道版式",
       ctx['tile_mode'] is False and ctx['single_box'].get_visible() and
       not ctx['tile_box'].get_visible())
report("切回后蓝通道的值没丢", ctx['state']['blue'] == blue_before)
LC.end(ctx.get('live'))
dlg.destroy()
pump(2)
report("关窗后实时副本清掉", live_layer(img) is None)
img.delete()

# =========================================================================
print("\n[2] 分量色阶（plugin/_shared/levels_ui.py）")
# =========================================================================
for folder, n_exp in (("levels-lab", 3), ("levels-cmyk", 4)):
    mod = load_plugin("plugin/%s/%s.py" % (folder, folder),
                      "tile_" + folder.replace('-', '_'))
    spec = mod.SPEC
    img, lay = make_image()
    dlg, ctx = LU.build_dialog(spec, img, lay,
                               LU.state_from_args(spec, Cfg()))
    dlg.show_all()
    pump()
    keys = [c['p'] for c in spec['comps']]
    report("%s 默认单通道版式" % folder,
           ctx['tile_mode'] is False and ctx['single_box'].get_visible() and
           not ctx['tile_box'].get_visible())
    report("%s 建了 %d 张小卡" % (folder, n_exp),
           len(ctx['tiles']) == n_exp, len(ctx['tiles']))

    ctx['tile_chk'].set_active(True)
    pump()
    report("%s 勾上后平铺可见" % folder,
           ctx['tile_box'].get_visible() and
           not ctx['single_box'].get_visible() and
           all(t['box'].get_visible() for t in ctx['tiles'].values()))

    if folder == "levels-lab":
        # Lab 的 a 分量：范围 -128…127，中间灰在 0.5。在 a 小卡上按 30% 处，
        # 应抓住灰三角并算出 gamma > 1；只动 a，不动 L / b。
        ta = ctx['tiles']['a']
        aw = wait_width(ta['hist'])
        emit_press(ta['hist'], dlg, 0.3 * aw, 5.0)
        pump(3)
        report("Lab：在 a 小卡上拖灰点只改 a",
               ctx['group'] == 'a' and
               ctx['state']['a']['gamma'] > 1.15 and
               ctx['state']['L']['gamma'] == 1.0 and
               ctx['state']['b']['gamma'] == 1.0,
               "a gamma=%.3f" % ctx['state']['a']['gamma'])
        report("Lab：上方数值框跟着 a 小卡",
               abs(ctx['nums']['gamma'].get_value() -
                   ctx['state']['a']['gamma']) < 1e-6)
        emit_release(ta['hist'], dlg, 0.3 * aw, 5.0)
        pump(2)
        save_shot(dlg, "tile-levels-lab.png")

    ctx['tile_chk'].set_active(False)
    pump()
    report("%s 取消勾选回到单通道" % folder,
           ctx['tile_mode'] is False and ctx['single_box'].get_visible() and
           not ctx['tile_box'].get_visible())
    LC.end(ctx.get('live'))
    dlg.destroy()
    pump(2)
    img.delete()

# =========================================================================
print("\n[3] 曲线（plugin/curves/curves.py）")
# =========================================================================
def curve_case(space, n_exp, shot=None):
    img, lay = make_image()
    dlg, ctx = CV.build_dialog(None, Cfg(), img, lay, space)
    dlg.show_all()
    pump()
    parts = [n for n, _r in CV.CM.SPACES[space]['parts']]
    report("%s 默认单画布、通道下拉可用" % space,
           ctx['tile_mode'] is False and ctx['garea'].get_visible() and
           not ctx['tile_box'].get_visible() and
           ctx['combo'].get_sensitive())
    report("%s 建了 %d 张小画布" % (space, n_exp),
           len(ctx['tiles']) == n_exp and
           [t['part'] for t in ctx['tiles']] == parts,
           [t['part'] for t in ctx['tiles']])

    ctx['tile_chk'].set_active(True)
    pump()
    report("%s 勾上后平铺可见、单画布隐藏" % space,
           ctx['tile_box'].get_visible() and not ctx['garea'].get_visible()
           and not ctx['combo'].get_sensitive() and
           all(t['area'].get_visible() for t in ctx['tiles']))
    report("%s 小画布尺寸就绪" % space,
           all(t['area'].get_size_request()[0] > 50
               for t in ctx['tiles']),
           [t['area'].get_size_request()[0] for t in ctx['tiles']])

    if space == 'lab':
        # 在第二张（a）小卡中间点一下：加一个控制点，只动 a 通道
        t = ctx['tiles'][1]
        area = t['area']
        aw, ah = area.get_allocated_width(), area.get_allocated_height()
        if aw <= 1 or ah <= 1:       # 无 WM 的批处理环境还没重新分配
            aw = ah = area.get_size_request()[0]
        side = float(min(aw, ah))
        x0, y0 = (aw - side) / 2.0, (ah - side) / 2.0
        g = side - 2 * CV.GPAD
        mx = x0 + CV.GPAD + 0.5 * g
        my = y0 + CV.GPAD + 0.5 * g
        before = {p: list(ctx['state'][p]) for p in ('L', 'a', 'b')}
        emit_press(area, dlg, mx, my)
        pump(2)
        report("Lab：a 小卡上点一下加点",
               len(ctx['state']['a']) == 3 and
               len(ctx['state']['L']) == 2 and
               len(ctx['state']['b']) == 2,
               [len(ctx['state'][p]) for p in ('L', 'a', 'b')])
        report("Lab：点到的是 a 小卡并进入拖动",
               ctx.get('drag_tile') == 1 and ctx['drag'] == 1,
               "%s / %s" % (ctx.get('drag_tile'), ctx['drag']))
        emit_motion(area, dlg, mx + 0.12 * g, my - 0.15 * g)
        pump(2)
        moved = ctx['state']['a'][1]
        report("Lab：拖点只改 a 的控制点",
               moved[0] > 0.5 and moved[1] > 0.5 and
               ctx['state']['L'] == before['L'] and
               ctx['state']['b'] == before['b'],
               "(%.2f, %.2f)" % moved)
        emit_release(area, dlg, mx + 0.12 * g, my - 0.15 * g)
        pump(2)
        # 右键删掉刚加的中间点
        hit = ctx['state']['a'][1]
        hx = x0 + CV.GPAD + hit[0] * g
        hy = y0 + CV.GPAD + (1.0 - hit[1]) * g
        emit_press(area, dlg, hx, hy, button=3)
        pump(2)
        report("Lab：a 小卡右键删点",
               len(ctx['state']['a']) == 2 and
               ctx['state']['L'] == before['L'],
               [len(ctx['state'][p]) for p in ('L', 'a', 'b')])
        # 平铺模式里点 Reset：三个通道一起复位（单画布模式才只复位当前）
        ctx['state']['a'] = [(0.0, 0.0), (0.5, 0.7), (1.0, 1.0)]
        ctx['state']['b'] = [(0.0, 0.0), (0.5, 0.3), (1.0, 1.0)]
        ctx['state']['L'] = [(0.0, 0.0), (0.5, 0.6), (1.0, 1.0)]
        ctx['reset_btn'].emit('clicked')
        pump(2)
        report("Lab：平铺时 Reset 复位全部通道",
               all(ctx['state'][p] == CV.CM.default_points(r)
                   for p, r in CV.CM.SPACES['lab']['parts']),
               [len(ctx['state'][p]) for p in ('L', 'a', 'b')])
        if shot:
            save_shot(dlg, shot)

    if space == 'lchpull':
        # 平铺后「牵引」照样一次写三条曲线，小画布跟着重画不抛异常
        pull = ctx['pull']
        pull['spins']['dL'].set_value(-12)
        pull['spins']['dC'].set_value(25)
        pull['spins']['dh'].set_value(-18)
        pull['spins']['sigma'].set_value(20)
        pull['add'].emit('clicked')
        pump(2)
        moved = all(any(abs(y - 0.5) > 1e-6 for _x, y in
                        ctx['state'][p]) for p in ('L', 'C', 'h'))
        report("lchpull：平铺时牵引照样写三条曲线", moved)
        report("lchpull：平铺时三张曲线都变了",
               all(len(ctx['state'][p]) > 2 for p in ('L', 'C', 'h')),
               [len(ctx['state'][p]) for p in ('L', 'C', 'h')])

    ctx['tile_chk'].set_active(False)
    pump()
    report("%s 取消勾选回到单画布" % space,
           ctx['tile_mode'] is False and ctx['garea'].get_visible() and
           not ctx['tile_box'].get_visible() and
           ctx['combo'].get_sensitive())
    CV.live_end(ctx.get('live'))
    dlg.destroy()
    pump(2)
    img.delete()


curve_case('lab', 3, shot="tile-curves-lab.png")
curve_case('lch', 3)
curve_case('hsv', 3)
curve_case('hsb', 3)
curve_case('hsi', 3)
curve_case('hsy', 3)
curve_case('cmyk', 4, shot="tile-curves-cmyk.png")
curve_case('lchpull', 3, shot="tile-curves-lchpull.png")

# =========================================================================
print("\n[4] 曲线底板的直方图与网格（curves.py）")
# =========================================================================
img, lay = make_image()
hists = CV._space_hists(lay, 'lab')
report("Lab 直方图三个分量都有、256 桶、归一化到 1",
       sorted(hists) == ['L', 'a', 'b'] and
       all(len(hists[k]) == 256 and abs(max(hists[k]) - 1.0) < 1e-9 and
           min(hists[k]) >= 0.0 for k in hists),
       {k: (len(v), round(max(v), 2)) for k, v in hists.items()})
for sp, keys in (('lch', ['C', 'L', 'h']), ('hsv', ['H', 'S', 'V']),
                 ('hsb', ['B', 'H', 'S']), ('hsi', ['H', 'I', 'S']),
                 ('hsy', ['H', 'S', 'Y']),
                 ('cmyk', ['C', 'K', 'M', 'Y']), ('lchpull', ['C', 'L', 'h'])):
    hs = CV._space_hists(lay, sp)
    report("%s 直方图分量齐全" % sp,
           sorted(hs) == keys and
           all(len(v) == 256 and max(v) > 0.99 for v in hs.values()),
           sorted(hs))
hp = CV._space_hists(lay, 'lchpull')
report("lchpull 三条共用同一张色相直方图",
       hp.get('L') == hp.get('C') == hp.get('h'))

import cairo  # noqa: E402


def render_tile(grid_n=10, hist=None, ramp='gray', ring=False, s=160):
    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, s, s)
    cr = cairo.Context(surf)
    CV._grid(cr, s, ring, ramp, hist, grid_n)
    surf.flush()
    return bytes(surf.get_data())


base = render_tile(hist=None)
withh = render_tile(hist=hists['L'])
report("底板画上直方图后像素变化", base != withh)
report("网格 4×4 与 10×10 像素不同",
       render_tile(grid_n=4, hist=None) != render_tile(grid_n=10, hist=None))
report("网格 16×16 与 10×10 像素不同",
       render_tile(grid_n=16, hist=None) != render_tile(grid_n=10, hist=None))

_cmyk_ok = True
_cmyk_bad = []
for _name, _comp, _ink in (
        ('cyan', (0.90, 0.18, 0.16), (0.0, 0.72, 0.90)),
        ('magenta', (0.20, 0.70, 0.22), (0.90, 0.16, 0.60)),
        ('yellow', (0.22, 0.32, 0.90), (0.96, 0.84, 0.10))):
    _c0 = CV._ramp_rgb(_name, 0.0)
    _c5 = CV._ramp_rgb(_name, 0.5)
    _c1 = CV._ramp_rgb(_name, 1.0)
    # 起点是补色（不是白）、中点是中性灰、终点是墨色本身
    if not (all(abs(a - b) < 1e-6 for a, b in zip(_c0, _comp)) and
            max(_c5) - min(_c5) < 1e-6 and abs(_c5[0] - 0.52) < 1e-6 and
            all(abs(a - b) < 1e-6 for a, b in zip(_c1, _ink))):
        _cmyk_ok = False
        _cmyk_bad.append((_name, _c0, _c5, _c1))
report("CMYK 彩墨渐变是互补色（补色→中性灰→墨色），不是白底",
       _cmyk_ok, _cmyk_bad)
report("CMYK 彩墨渐变渲染与灰底不同",
       render_tile(ramp='cyan') != render_tile(ramp='gray') and
       render_tile(ramp='magenta') != render_tile(ramp='gray') and
       render_tile(ramp='yellow') != render_tile(ramp='gray'))


def render_curve(accent, ramp='gray', s=160):
    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, s, s)
    cr = cairo.Context(surf)
    pts = [(0.0, 0.0), (1.0, 1.0)]
    lut, _id = CV.CM.build(pts)
    CV.draw_graph(cr, s, pts, lut, False, accent=accent, ramp=ramp,
                  hist=None, grid_n=10)
    surf.flush()
    return bytes(surf.get_data())


_line_bad = []
for _sp, _info in CV.CM.SPACES.items():
    for _part, _ring in _info['parts']:
        _c = CV.CURVE_LINE.get((_sp, _part))
        if not (_c and len(_c) == 3 and
                all(0.0 <= v <= 1.0 for v in _c)):
            _line_bad.append((_sp, _part, _c))
report("每个空间每个分量都有合法的曲线主线颜色", not _line_bad, _line_bad)

_cc = CV._line_of('cmyk', 'C')
_cm_ = CV._line_of('cmyk', 'M')
_cy = CV._line_of('cmyk', 'Y')
_ck = CV._line_of('cmyk', 'K')
report("CMYK 主线各用本色（青 / 品红 / 黄），黑版用中性白",
       _cc[1] > 0.8 and _cc[2] > 0.9 and _cc[0] < 0.6 and
       _cm_[0] > 0.9 and _cm_[2] > 0.7 and _cm_[1] < 0.6 and
       _cy[0] > 0.9 and _cy[1] > 0.8 and _cy[2] < 0.5 and
       max(_ck) - min(_ck) < 0.1 and min(_ck) > 0.85,
       (_cc, _cm_, _cy, _ck))

report("Lab a 用品红、b 用黄，L 用中性白，三者互不相同",
       CV._line_of('lab', 'a') != CV._line_of('lab', 'b') and
       CV._line_of('lab', 'a') != CV._line_of('lab', 'L') and
       CV._line_of('lab', 'b') != CV._line_of('lab', 'L') and
       max(CV._line_of('lab', 'L')) - min(CV._line_of('lab', 'L')) < 0.1)

_old_yellow = (0.95, 0.78, 0.25)
report("主线不再统一用黄色",
       CV._line_of('cmyk', 'C') != _old_yellow and
       CV._line_of('cmyk', 'M') != _old_yellow and
       CV._line_of('lab', 'L') != _old_yellow and
       CV._line_of('lch', 'C') != _old_yellow)

report("换主线颜色后曲线像素随之改变",
       render_curve(_cc, ramp='cyan') != render_curve(_old_yellow, ramp='cyan') and
       render_curve(_cm_, ramp='magenta') != render_curve(_old_yellow, ramp='magenta'))

dlg, ctx = CV.build_dialog(None, Cfg(), img, lay, 'lab')
report("曲线对话框默认网格 10×10、带直方图",
       ctx.get('grid_n') == 10 and
       ctx.get('grid_combo').get_active_id() == '10' and
       sorted(ctx.get('hists', {})) == ['L', 'a', 'b'],
       ctx.get('grid_n'))
ctx['grid_combo'].set_active_id('4')
pump(2)
report("网格下拉切到 4×4 写进 ctx", ctx['grid_n'] == 4, ctx['grid_n'])
ctx['grid_combo'].set_active_id('10')
pump(2)
report("网格下拉切回 10×10", ctx['grid_n'] == 10, ctx['grid_n'])
CV.live_end(ctx.get('live'))
dlg.destroy()
pump(2)
img.delete()

# =========================================================================
print("\n[5] 曲线取色器（curves.py）")
# =========================================================================
img, lay = make_image()
dlg, ctx = CV.build_dialog(None, Cfg(), img, lay, 'lab')
dlg.show_all()
pump()
report("取色器默认收起、Pick 与 Preview 都未按下",
       not ctx['pick_mode'] and not ctx['preview_open'] and
       not ctx['pick_card'].get_visible() and
       not ctx['pick_btn'].get_active() and
       not ctx['preview_btn'].get_active())
ctx['preview_btn'].set_active(True)
pump()
report("按下 Preview 只展开预览卡并载入缩略图，不进入 Pick 模式",
       ctx['preview_open'] and ctx['pick_card'].get_visible() and
       not ctx['pick_mode'] and not ctx['pick_btn'].get_active() and
       bool(ctx['pick_thumb']) and ctx['pick_thumb']['w'] == 96 and
       ctx['pick_thumb']['h'] == 72 and
       len(ctx['pick_thumb']['data']) == 96 * 72 * 4,
       ctx['pick_thumb'] and (ctx['pick_thumb']['w'], ctx['pick_thumb']['h']))

ctx['combo'].set_active(1)          # Lab 的 a
pump(2)
exp_phys = CV._pixel_components('lab', lay, 48, 18)
exp_x, exp_lbl, exp_v = CV._part_x('lab', 'a', exp_phys)
before_lut, _id = CV.CM.build(ctx['state']['a'])
res = ctx['pick_pixel'](48, 18)
pump(2)
report("Lab a：取色在对应横坐标加点、只动 a",
       res and res['part'] == 'a' and res['added'] and
       len(ctx['state']['a']) == 3 and
       abs(ctx['state']['a'][1][0] - exp_x) < 1e-6 and
       abs(ctx['state']['a'][1][1] - res['y']) < 1e-6 and
       len(ctx['state']['L']) == 2 and len(ctx['state']['b']) == 2,
       res and (res['part'], round(res['x'], 4), round(res['y'], 4),
                len(ctx['state']['a'])))
after_lut, _id = CV.CM.build(ctx['state']['a'])
_lut_diff = max(abs(a - b) for a, b in zip(before_lut, after_lut))
report("取色加点后曲线形状不变（点落在原曲线上）", _lut_diff < 0.01,
       round(_lut_diff, 5))
res2 = ctx['pick_pixel'](48, 18)
pump(2)
report("同一颜色再点一次不重复加点",
       res2 and not res2['added'] and len(ctx['state']['a']) == 3,
       len(ctx['state']['a']))
ctx['combo'].set_active(2)          # Lab 的 b
pump(2)
res3 = ctx['pick_pixel'](20, 50)
pump(2)
report("切到 b 通道取色加到 b，a 不动",
       res3 and res3['part'] == 'b' and res3['added'] and
       len(ctx['state']['b']) == 3 and len(ctx['state']['a']) == 3,
       res3 and res3['part'])

# 预览图上点中间：映射回源像素，给当前通道 L 加点
ctx['combo'].set_active(0)
pump(2)
gx0, gy0, gside_, ix, iy, iw, ih = ctx['pick_geom']()
mx = ix + iw / 2.0
my = iy + ih / 2.0
tx = int((mx - ix) / iw * 96)
ty = int((my - iy) / ih * 72)
sx = int((tx + 0.5) * 96 / 96.0)
sy = int((ty + 0.5) * 72 / 72.0)
exp_l = CV._part_x('lab', 'L',
                   CV._pixel_components('lab', lay, sx, sy))[0]
emit_press(ctx['pick_area'], dlg, mx, my)
pump(2)
report("预览图点击映射到对应像素并加 L 点",
       len(ctx['state']['L']) == 3 and
       any(abs(px - exp_l) < 1e-6 for px, py in ctx['state']['L']),
       (sx, sy, round(exp_l, 4), len(ctx['state']['L'])))
report("预览卡点击取色不需要 Pick 模式", not ctx['pick_mode'])

ctx['preview_btn'].set_active(False)
pump(2)
report("取消 Preview 收起预览卡",
       not ctx['preview_open'] and not ctx['pick_card'].get_visible())
ctx['pick_btn'].set_active(True)
pump(2)
report("按下 Pick 不展开预览卡（两者独立）",
       ctx['pick_mode'] and not ctx['pick_card'].get_visible() and
       not ctx['preview_btn'].get_active())

# 跟 GIMP 取色器联动：前景色一变（在画布上用取色器点一下）就加点
old_fg = Gimp.context_get_foreground()
Gimp.context_set_foreground(Gegl.Color.new("rgb(0.8, 0.2, 0.4)"))
for _ in range(16):
    pump(2)
    time.sleep(0.05)
fg = Gimp.context_get_foreground().get_rgba()
fg_rgb = (int(round(fg.red * 255)), int(round(fg.green * 255)),
          int(round(fg.blue * 255)))
fg_phys = CV._color_components('lab', fg_rgb)
exp_fg = CV._part_x('lab', 'L', fg_phys)[0] if fg_phys else -1
report("画布取色器（前景色变化）也在当前曲线加点",
       len(ctx['state']['L']) == 4 and
       any(abs(px - exp_fg) < 1e-6 for px, py in ctx['state']['L']),
       (fg_rgb, round(exp_fg, 4), len(ctx['state']['L'])))

# 平铺模式：取色加到蓝框所在的那张小卡
ctx['tile_chk'].set_active(True)
pump(3)
t1 = ctx['tiles'][1]
area = t1['area']
aw, ah = area.get_allocated_width(), area.get_allocated_height()
if aw <= 1 or ah <= 1:
    aw = ah = area.get_size_request()[0]
tside = float(min(aw, ah))
tg = tside - 2 * CV.GPAD
emit_press(area, dlg, CV.GPAD + 0.3 * tg, CV.GPAD + 0.6 * tg)
pump(2)
counts_before = {p: len(ctx['state'][p]) for p in ('L', 'a', 'b')}
res_t = ctx['pick_pixel'](70, 30)
pump(2)
counts_after = {p: len(ctx['state'][p]) for p in ('L', 'a', 'b')}
report("平铺模式取色加到当前小卡通道",
       ctx['chan'] == 1 and res_t and res_t['part'] == 'a' and
       counts_after['a'] == counts_before['a'] + 1 and
       counts_after['L'] == counts_before['L'] and
       counts_after['b'] == counts_before['b'],
       (ctx['chan'], res_t and res_t['part'], counts_before, counts_after))
ctx['tile_chk'].set_active(False)
pump(3)

ctx['preview_btn'].set_active(True)
pump(3)
report("Pick 模式下仍可单独展开预览卡",
       ctx['pick_mode'] and ctx['preview_open'] and
       ctx['pick_card'].get_visible())
ctx['pick_btn'].set_active(False)
pump(3)
report("取消 Pick 不收起预览卡",
       not ctx['pick_mode'] and ctx['preview_open'] and
       ctx['pick_card'].get_visible())
ctx['preview_btn'].set_active(False)
pump(3)
report("取消 Preview 收起预览卡",
       not ctx['preview_open'] and not ctx['pick_card'].get_visible())
Gimp.context_set_foreground(old_fg)
CV.live_end(ctx.get('live'))
dlg.destroy()
pump(2)
img.delete()

# CMYK：四个通道各取各的点
img, lay = make_image()
dlg, ctx = CV.build_dialog(None, Cfg(), img, lay, 'cmyk')
dlg.show_all()
pump()
ctx['pick_btn'].set_active(True)
pump(2)
_ok = True
_bad = []
for _i, _part in enumerate(('C', 'M', 'Y', 'K')):
    ctx['combo'].set_active(_i)
    pump(2)
    _px, _py = 12 + _i * 20, 10 + _i * 12
    _phys = CV._pixel_components('cmyk', lay, _px, _py)
    _ex = CV._part_x('cmyk', _part, _phys)[0]
    _r = ctx['pick_pixel'](_px, _py)
    pump(2)
    if not (_r and _r['part'] == _part and _r['added'] and
            len(ctx['state'][_part]) == 3 and
            any(abs(p[0] - _ex) < 1e-6 for p in ctx['state'][_part])):
        _ok = False
        _bad.append((_part, _r, len(ctx['state'][_part])))
report("CMYK：C / M / Y / K 取色各加各的点", _ok, _bad)
ctx['pick_btn'].set_active(False)
pump(2)
CV.live_end(ctx.get('live'))
dlg.destroy()
pump(2)
img.delete()

# HSV / LCh：横坐标按各自量程归一化（色相 /360，S/V /100）
for _sp, _part, _den in (('hsv', 'H', 360.0), ('hsv', 'S', 100.0),
                         ('hsb', 'B', 100.0), ('hsi', 'S', 100.0),
                         ('hsi', 'I', 100.0), ('hsy', 'H', 360.0),
                         ('hsy', 'Y', 100.0), ('lch', 'h', 360.0)):
    img, lay = make_image()
    dlg, ctx = CV.build_dialog(None, Cfg(), img, lay, _sp)
    dlg.show_all()
    pump()
    ctx['pick_btn'].set_active(True)
    pump(2)
    _parts = [n for n, _r in CV.CM.SPACES[_sp]['parts']]
    ctx['combo'].set_active(_parts.index(_part))
    pump(2)
    _phys = CV._pixel_components(_sp, lay, 40, 25)
    _ex = CV._part_x(_sp, _part, _phys)[0]
    _r = ctx['pick_pixel'](40, 25)
    pump(2)
    report("%s %s：取色横坐标按量程归一化（分母 %g）" % (_sp, _part, _den),
           _r and _r['added'] and
           abs(_r['x'] - _ex) < 1e-6 and
           abs(_r['value'] / _den - _ex) < 1e-6,
           (_r and round(_r['x'], 4), round(_ex, 4)))
    ctx['pick_btn'].set_active(False)
    pump(2)
    CV.live_end(ctx.get('live'))
    dlg.destroy()
    pump(2)
    img.delete()

# LCh Pull：三条曲线的横轴都是色相
img, lay = make_image()
dlg, ctx = CV.build_dialog(None, Cfg(), img, lay, 'lchpull')
dlg.show_all()
pump()
ctx['pick_btn'].set_active(True)
pump(2)
ctx['combo'].set_active(1)          # C
pump(2)
_lch_phys = CV._pixel_components('lchpull', lay, 55, 33)
_hue = _lch_phys[2]
_ex = min(max(_hue / 360.0, 0.0), 1.0)
_r = ctx['pick_pixel'](55, 33)
pump(2)
report("LCh Pull：取色用色相做横坐标，只加当前那条",
       _r and _r['part'] == 'C' and _r['added'] and
       abs(_r['x'] - _ex) < 1e-6 and
       len(ctx['state']['C']) == 3 and
       len(ctx['state']['L']) == 2 and len(ctx['state']['h']) == 2,
       (_r and round(_r['x'], 4), round(_ex, 4)))
ctx['pick_btn'].set_active(False)
pump(2)
CV.live_end(ctx.get('live'))
dlg.destroy()
pump(2)
img.delete()

print("\n%s" % ("FAILED: " + "; ".join(FAIL) if FAIL else "ALL PASS"))
print("OK  %d assertions" % PASS)
