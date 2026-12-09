# -*- coding: utf-8 -*-
"""曲线「无预览」变体回归（在真 GIMP 里跑）。

    "D:/fastsoftware/GIMP 3/bin/gimp-console-3.2.exe" -i -c -d -f \
        --batch-interpreter=python-fu-eval \
        -b "exec(open(r'<repo>/tools/check_curves_nopreview.py').read())" --quit

NoPreview 版是同一份对话框代码的另一个入口，不是另一份实现。所以要验的
只有「同一」和「不同」两件事：

  · 同一 —— 五个空间都注册了两遍（普通 / -nopreview），同名算子、同一套
    曲线串、同样的实时画布同步；
  · 不同 —— 对话框里没有预览画布（ctx['parea'] 为 None）、不烘缩略图
    （ctx['pixbuf'] 始终为 None）、窗口因此更窄、曲线画布更大；
  · 取消/关闭后临时层照旧删干净，原图像素一个字节不动。

跑完顺手把 LAB 无预览对话框截一张图到 build/shots/curves-nopreview.png，
用来肉眼比对版式（截图失败不算失败项，只是不产出图片）。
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


def report(label, ok, detail=""):
    global PASS
    if ok:
        PASS += 1
        print("  PASS  %-52s %s" % (label, detail), flush=True)
    else:
        FAIL.append("%s（%s）" % (label, detail))
        print("  FAIL  %-52s %s" % (label, detail), flush=True)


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

import curve_math as CM  # noqa: E402
import mask_io as MI  # noqa: E402


def load(name, rel):
    spec = importlib.util.spec_from_file_location(name, os.path.join(ROOT, rel))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


MOD = load("curves_np", "plugin/curves/curves.py")


def make_image(w=320, h=240):
    """带一点彩色的渐变：截图里能看出曲线真的动过。"""
    img = Gimp.Image.new(w, h, Gimp.ImageBaseType.RGB)
    lay = Gimp.Layer.new(img, "base", w, h, Gimp.ImageType.RGBA_IMAGE,
                         100.0, Gimp.LayerMode.NORMAL)
    img.insert_layer(lay, None, 0)
    buf = bytearray()
    for y in range(h):
        for x in range(w):
            buf.extend((int(255 * x / (w - 1)),
                        int(255 * y / (h - 1)),
                        int(255 * (1 - x / float(w - 1))),
                        255))
    lay.get_buffer().set(Gegl.Rectangle.new(0, 0, w, h), "R'G'B'A u8",
                         bytes(buf))
    lay.get_buffer().flush()
    img.set_selected_layers([lay])
    return img, lay


def pixels(lay):
    w, h = lay.get_width(), lay.get_height()
    return bytes(MI.read_drawable_rgba(lay, max(w, h), exact=(w, h))[2])


def grab(win):
    """把窗口当前帧抓成 pixbuf；控制台模式下偶尔拿不到，返回 None 不报错。"""
    if win is None:
        return None
    try:
        return Gdk.pixbuf_get_from_window(win, 0, 0,
                                          win.get_width(), win.get_height())
    except Exception as exc:
        print("  note  截图失败：%s" % exc, flush=True)
        return None


def pump(n=8):
    for _ in range(n):
        while Gtk.events_pending():
            Gtk.main_iteration_do(False)


class Cfg(object):
    def get_property(self, name):
        return {'curves': '', 'output': 'filter', 'limit': ''}.get(name)

    def set_property(self, _n, _v):
        pass


# ---- 1. 注册表 -------------------------------------------------------------
print("[1] 过程表：每个空间两遍，后缀一致")
plain = [n for n, _s in MOD.PROCS]
np_ = [n for n, _s in MOD.NOPREVIEW]
report("普通入口仍是 5 个", len(plain) == 5, plain)
report("无预览入口也是 5 个", len(np_) == 5, np_)
report("后缀统一是 -nopreview",
       all(n.endswith('-nopreview') for n in np_))
report("去掉后缀正好对上普通入口",
       [n[:-len('-nopreview')] for n in np_] == plain)
report("空间映射两边都全",
       all(MOD.PROC2SPACE.get(n) == MOD.PROC2SPACE.get(n[:-len('-nopreview')])
           for n in np_))
report("is_nopreview 只认后缀",
       MOD.is_nopreview(np_[0]) and not MOD.is_nopreview(plain[0]))

# ---- 2. 无预览对话框 -------------------------------------------------------
print("\n[2] compact 对话框：没有缩略图，画布更大")
img, lay = make_image()
before = pixels(lay)
dlg, ctx = MOD.build_dialog(None, Cfg(), img, lay, 'lab', compact=True)
dlg.show_all()
pump()
report("compact 标记生效", ctx.get('compact') is True)
report("没有预览画布", ctx.get('parea') is None)
report("画布按屏幕算过（不是写死 460）",
       ctx['garea'].get_size_request()[0] == ctx['gside'] and
       MOD.NP_CANVAS_MIN <= ctx['gside'] <= MOD.NP_CANVAS_MAX,
       "%d（%d…%d）" % (ctx['gside'], MOD.NP_CANVAS_MIN, MOD.NP_CANVAS_MAX))
_wa = MOD.PG.workarea()
_nat = dlg.get_preferred_size()[1]
report("放大后仍放得进可用区",
       _nat.width <= _wa[0] and _nat.height <= _wa[1],
       "%d×%d / %d×%d" % (_nat.width, _nat.height, _wa[0], _wa[1]))
report("比原来写死的 460 更大", ctx['gside'] > 460, ctx['gside'])

# 小屏（1366×768 的可用区约 1366×728）：宁可画布小一点也不许把按钮顶出屏
_small = MOD.np_canvas_side(dlg, ctx['garea'], MOD.GRAPH_NP, (1366, 728))
report("小屏会退到硬底线以上", MOD.NP_CANVAS_MIN <= _small < MOD.GRAPH_NP,
       _small)
ctx['garea'].set_size_request(ctx['gside'], ctx['gside'])
report("可缩放（用户能手动拉大）", dlg.get_resizable())
report("首帧就接上了实时画布", ctx.get('live') is not None)
report("实时层已插入", len(img.get_layers()) == 2, len(img.get_layers()))
ctx['state']['L'] = [(0.0, 0.0), (0.5, 0.75), (1.0, 1.0)]
ctx['refresh']()
pump()
report("refresh 推进画布滤镜",
       ctx['live']['layer'].get_filters()[0].get_config()
       .get_property('curves') == ctx['text']())
report("refresh 不烘缩略图", ctx.get('pixbuf') is None)
report("refresh 不碰原图像素", pixels(lay) == before)

w_np = dlg.get_preferred_width()[1]
shot_win = dlg.get_window()
shot = grab(shot_win)

# 再抓一张套了预设的：下拉显示名字 + 曲线真的弯了，这是这一轮的重点
shot_pa = None
if ctx.get('preset') is not None:
    ctx['preset'].set_active_id('s-curve')
    pump()
    shot_pa = grab(shot_win)

dlg.destroy()
MOD.live_end(ctx['live'])
report("关窗后临时层走掉", len(img.get_layers()) == 1, len(img.get_layers()))
report("原图像素仍不变", pixels(lay) == before)

# ---- 3. 普通对话框仍然是原样 -----------------------------------------------
print("\n[3] 普通对话框没被这次改动带跑")
dlg2, ctx2 = MOD.build_dialog(None, Cfg(), img, lay, 'lab')
dlg2.show_all()
pump()
report("普通版仍有预览画布", ctx2.get('parea') is not None)
report("普通版画布是 GRAPH", ctx2['garea'].get_size_request()[0] == MOD.GRAPH,
       ctx2['garea'].get_size_request()[0])
report("普通版不可缩放（两栏已按屏算过）", not dlg2.get_resizable())
report("普通版首帧出图", ctx2.get('pixbuf') is not None)
w_full = dlg2.get_preferred_width()[1]
report("无预览版确实更窄", w_np < w_full, "%d < %d" % (w_np, w_full))
win2 = dlg2.get_window()
shot_full = grab(win2)
dlg2.destroy()
MOD.live_end(ctx2['live'])
report("普通版关窗后也干净", len(img.get_layers()) == 1,
       len(img.get_layers()))

# ---- 4. 其余四个空间都能建出来 ----------------------------------------------
print("\n[4] 五个空间都能建 compact 对话框")
for name, space in MOD.NOPREVIEW:
    d, c = MOD.build_dialog(None, Cfg(), img, lay, space, compact=True)
    d.show_all()
    pump(3)
    report("%s 建得出来" % space,
           c.get('compact') and c.get('parea') is None and
           c.get('live') is not None)
    d.destroy()
    MOD.live_end(c['live'])
    report("%s 关窗后层数回到 1" % space, len(img.get_layers()) == 1,
           len(img.get_layers()))

# ---- 5. 预设下拉：和菜单共用一张表 -----------------------------------------
print("\n[5] 预设下拉：表同源、选了就整套换、手改退回 Custom")
PD = MOD.PD
report("预设表能 import", PD is not None and len(PD.PRESETS) == 26,
       len(PD.PRESETS) if PD else 0)

img2b, lay2b = make_image()
before2 = pixels(lay2b)
dlg3, ctx3 = MOD.build_dialog(None, Cfg(), img2b, lay2b, 'lab', compact=True)
dlg3.show_all()
pump()
report("LAB 有预设下拉", ctx3.get('preset') is not None)
lab_keys = [p['key'] for p in ctx3.get('presets') or []]
report("LAB 只列自己空间的 13 条", len(lab_keys) == 13, len(lab_keys))
report("影调与偏色都在", 's-curve' in lab_keys and 'warm-shift' in lab_keys)

# 选下拉里的条目 —— 走真的 changed 信号，不是直接调函数
ctx3['preset'].set_active_id('s-curve')
pump()
want = CM.parse_set('lab', PD.preset_text(PD.BY_KEY['s-curve']))['L']
report("选 S-curve 后 L 换成预设点", ctx3['state']['L'] == want,
       ctx3['state']['L'])
report("a / b 回到对角线",
       ctx3['state']['a'] == CM.default_points(False))
ctx3['refresh']()
pump()
report("画布滤镜跟着换成预设曲线",
       ctx3['live']['layer'].get_filters()[0].get_config()
       .get_property('curves') == ctx3['text']())
report("预设不碰原图像素", pixels(lay2b) == before2)

# 手改之后下拉退回 Custom，状态不被重新套一遍
l_before = list(ctx3['state']['L'])
ctx3['mark_custom']()
report("手改后下拉退回 Custom",
       ctx3['preset'].get_active_id() == MOD.PRESET_CUSTOM,
       ctx3['preset'].get_active_id())
report("退回 Custom 不改曲线", ctx3['state']['L'] == l_before)

# LCh Pull：预设是一条牵引窗口，且带上默认门槛
ctx3['apply_preset']('deeper-sky')
pump()
report("空间不符的预设被拒", ctx3['state']['L'] == l_before)
dlg3.destroy()
MOD.live_end(ctx3['live'])

dlg4, ctx4 = MOD.build_dialog(None, Cfg(), img2b, lay2b, 'lchpull',
                             compact=True)
dlg4.show_all()
pump()
pull = ctx4['pull']
report("LCh Pull 列出 7 条预设", len(ctx4.get('presets') or []) == 7,
       len(ctx4.get('presets') or []))
report("色相条跟着画布变宽",
       ctx4['pull']['strip'].get_size_request()[0] ==
       MOD.np_strip_w(ctx4['gside']) and
       ctx4['pull']['strip'].get_size_request()[0] >= MOD.PULL_STRIP_W,
       "%d px（画布 %d）" % (ctx4['pull']['strip'].get_size_request()[0],
                            ctx4['gside']))
ctx4['preset'].set_active_id('deeper-sky')
pump()
report("选了预设就只剩这一条牵引", len(pull['list']) == 1, pull['list'])
report("下拉显示预设名",
       ctx4['preset'].get_active_id() == 'deeper-sky',
       ctx4['preset'].get_active_id())
report("牵引中心写到色相条状态", abs(pull['h0'] - 250.0) < 1e-6, pull['h0'])
report("明度与彩度曲线都动过",
       any(abs(y - 0.5) > 1e-3 for _x, y in ctx4['state']['L']) and
       any(abs(y - 0.5) > 1e-3 for _x, y in ctx4['state']['C']))
report("门槛回到默认",
       abs(pull['limit']['chroma-high'] -
           CM.LIMIT_DEFAULT['chroma-high']) < 1e-6,
       pull['limit']['chroma-high'])
pump()
shot3 = grab(dlg4.get_window())
dlg4.destroy()
MOD.live_end(ctx4['live'])

dlg5, ctx5 = MOD.build_dialog(None, Cfg(), img2b, lay2b, 'hsv', compact=True)
dlg5.show_all()
pump()
report("HSV 没有预设下拉（表里没有它）", ctx5.get('preset') is None)
dlg5.destroy()
MOD.live_end(ctx5['live'])
img2b.delete()

# ---- 6. 截图 ----------------------------------------------------------------
out = os.path.join(ROOT, "build", "shots")
os.makedirs(out, exist_ok=True)
for pb, fname in ((shot, "curves-nopreview.png"),
                  (shot_full, "curves-with-preview.png"),
                  (shot_pa, "curves-nopreview-preset.png"),
                  (shot3, "curves-nopreview-pull.png")):
    if pb is None:
        continue
    p = os.path.join(out, fname)
    pb.savev(p, "png", [], [])
    print("\n  截图  %s (%d × %d)" % (p, pb.get_width(), pb.get_height()),
          flush=True)

img.delete()

print("\n%s  OK  %d assertions" % ("PASS" if not FAIL else "FAIL", PASS))
if FAIL:
    print("失败项：")
    for f in FAIL:
        print("  -", f)
    raise SystemExit(1)
