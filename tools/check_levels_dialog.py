# -*- coding: utf-8 -*-
"""色阶套壳对话框回归（在真 GIMP 里跑）。

    "D:/fastsoftware/GIMP 3/bin/gimp-console-3.2.exe" -i -c -d -f \
        --batch-interpreter=python-fu-eval \
        -b "exec(open(r'<repo>/tools/check_levels_dialog.py').read())" --quit

验的是「套壳」这一层，不是算子：

  · 四组 × 五个字段拼成 20 个算子属性，键名与 lb:levels 一一对应；
  · 预设只改当前通道，Default 例外（四组一起复位）；Auto 按百分点给端点；
  · PS 版式：没有滑块，三个输入框 / 两个输出框 + 直方图 + 渐变条；
  · 灰点三角拖到哪儿 → gamma 算到哪儿（mid_of 与 gamma_from_mid 互逆）；
  · 点直方图任意位置，最近的那个三角被抓走；两个端点三角互相顶住不越过；
  · 紧凑版没有缩略图、直方图照旧、主画布靠临时副本实时跟随；
  · 换通道时框与直方图跟着换，改一个通道不影响另一个；
  · 完整版有缩略图、比紧凑版宽、不插副本；
  · 关窗后图层数、像素、滤镜栈都回到原样。

结束语必须写 `OK  N assertions`：run_plugin_checks 的 COUNT_RE 只认几种格式。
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
    """把窗口当前帧抓成 pixbuf；控制台模式下偶尔拿不到，返回 None 不报错。"""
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
        if os.path.exists(os.path.join(c, "plugin", "_shared", "np_variant.py")):
            return os.path.abspath(c)
    raise SystemExit("找不到仓库根目录")


ROOT = repo_root()
SHARED = os.path.join(ROOT, "plugin", "_shared")
if SHARED not in sys.path:
    sys.path.insert(0, SHARED)

import live_canvas as LC  # noqa: E402
import mask_io as MI  # noqa: E402
import np_variant as NPV  # noqa: E402

_spec = importlib.util.spec_from_file_location(
    "lv_levels", os.path.join(ROOT, "plugin", "levels", "levels.py"))
LV = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(LV)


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


def pixels(lay):
    w, h = lay.get_width(), lay.get_height()
    return bytes(MI.read_drawable_rgba(lay, max(w, h), exact=(w, h))[2])


def pump(n=6):
    for _ in range(n):
        while Gtk.events_pending():
            Gtk.main_iteration_do(False)


def settle(ms=180):
    """走一趟主循环：去抖定时器（45ms）要真等到才会触发 refresh。"""
    import time
    end = time.time() + ms / 1000.0
    while time.time() < end:
        while Gtk.events_pending():
            Gtk.main_iteration_do(False)
        time.sleep(0.005)


class Cfg(object):
    def get_property(self, _name):
        return None

    def set_property(self, _n, _v):
        pass


def live_layer(img):
    for l in img.get_layers():
        if l.get_name() == LC.LIVE_LAYER_NAME:
            return l
    return None


# ---- 1. 常量与状态 ----------------------------------------------------------

print("[1] 常量 / 状态 / 属性")
report("算子名是 lb:levels", LV.OP == 'lb:levels', LV.OP)
report("四组：合成 + 三通道", [g for g, _p, _l in LV.GROUPS] ==
       ['comp', 'red', 'green', 'blue'])
report("五个字段", [f[0] for f in LV.FIELDS] ==
       ['in_low', 'in_gamma', 'in_high', 'out_low', 'out_high'])
report("过程名带两条入口", NPV.variants(LV.PROC)[1] == LV.PROC + '-nopreview')

st = LV.default_state()
report("默认 in_high = 255", st['comp']['in_high'] == 255.0)
report("默认 gamma = 1", st['comp']['in_gamma'] == 1.0)
props = LV.props_of(st)
report("属性共 20 个", len(props) == 20, len(props))
report("合成组用无前缀名", 'in_low' in props and 'red_in_low' in props)
report("默认属性值对得上", props['in_low'] == 0.0 and props['blue_out_high'] == 255.0)

# ---- 2. 预设与自动 ----------------------------------------------------------

print("\n[2] 预设 / 自动端点")
st = LV.default_state()
LV.apply_preset(st, 'contrast', 'red')
report("预设只改当前通道", st['red']['in_low'] == 6.0 and st['comp']['in_low'] == 0.0,
       "%s / %s" % (st['red']['in_low'], st['comp']['in_low']))
report("match_preset 能认回 contrast",
       LV.match_preset(LV.group_values(st, 'red')) == 'contrast')
st['red']['in_low'] = 7.0
report("数值一变就算 Custom",
       LV.match_preset(LV.group_values(st, 'red')) == 'custom')
LV.apply_preset(st, 'default')
report("Default 复位四组",
       all(st[g]['in_low'] == 0.0 and st[g]['out_high'] == 255.0
           for g, _p, _l in LV.GROUPS))

bins = [0] * 256
for i in range(40, 201):
    bins[i] = 10
lo, hi = LV.auto_endpoints(bins)
report("Auto 黑场落在 0.5% 处", 40 <= lo <= 42, lo)
report("Auto 白场落在 99.5% 处", 198 <= hi <= 200, hi)
report("Auto 空直方图回默认", LV.auto_endpoints([0] * 256) == (0.0, 255.0))

# ---- 2b. 手柄几何：PS 的三角拖到哪儿，gamma 就算到哪儿 ----------------------

print("\n[2b] 手柄换算")
g_mid = LV.gamma_from_mid(128, 0, 255)
report("灰点在正中间时 gamma ≈ 1", abs(g_mid - 1.0) < 0.02, round(g_mid, 3))
report("灰点偏左 gamma > 1（提亮）", LV.gamma_from_mid(100, 0, 255) > 1.0,
       round(LV.gamma_from_mid(100, 0, 255), 3))
report("灰点偏右 gamma < 1（压暗）", LV.gamma_from_mid(160, 0, 255) < 1.0,
       round(LV.gamma_from_mid(160, 0, 255), 3))
mid17 = LV.mid_of(0, 255, 1.7)
report("mid_of / gamma_from_mid 互逆",
       abs(LV.gamma_from_mid(mid17, 0, 255) - 1.7) < 0.02,
       round(LV.gamma_from_mid(mid17, 0, 255), 3))
report("gamma 夹在 0.1–4.0",
       LV.gamma_from_mid(1, 0, 255) == 4.0 and LV.gamma_from_mid(254, 0, 255) == 0.1,
       "%s / %s" % (LV.gamma_from_mid(1, 0, 255), LV.gamma_from_mid(254, 0, 255)))

# ---- 3. 紧凑版 --------------------------------------------------------------

print("\n[3] 紧凑版：没有缩略图，但直方图和实时副本都在")
img, lay = make_image()
before = pixels(lay)
dlg, ctx = LV.build_dialog(img, lay, LV.state_from_args(Cfg()), compact=True)
dlg.show_all()
pump()
report("没有预览画布", ctx.get('parea') is None)
report("直方图算出来了", ctx.get('hist') is not None and
       len(ctx['hist']['comp']) == 256)
report("直方图有非零桶", sum(ctx['hist']['comp']) > 0)
report("PS 版式：没有滑块", 'scales' not in ctx)
report("输入框三个（黑 / 灰 / 白）",
       all(k in ctx['nums'] for k in ('in_low', 'in_gamma', 'in_high')))
report("输出框两个（黑 / 白）",
       all(k in ctx['nums'] for k in ('out_low', 'out_high')))
report("输出渐变条也在", ctx.get('oarea') is not None)
copy = live_layer(img)
report("插了实时副本", copy is not None, "%d 层" % len(img.get_layers()))
filt = LC.find_filter(copy, 'lb:levels') if copy is not None else None
report("副本挂着 lb:levels", filt is not None)
report("原层没有滤镜", len(lay.get_filters()) == 0)
report("原层像素未变", pixels(lay) == before)
w_np = dlg.get_preferred_width()[1]
report("紧凑版不超过 520 宽", w_np <= 520, w_np)
shot_np = grab(dlg.get_window())

ctx['set_val']('in_low', 20)
settle()
report("改输入黑写进状态", ctx['state']['comp']['in_low'] == 20.0,
       ctx['state']['comp']['in_low'])
report("数值框跟着动", ctx['nums']['in_low'].get_value() == 20.0,
       ctx['nums']['in_low'].get_value())
cfg = LC.find_filter(copy, 'lb:levels').get_config() if copy is not None else None
report("参数写进副本滤镜", cfg is not None and
       float(cfg.get_property('in_low')) == 20.0,
       cfg.get_property('in_low') if cfg is not None else None)
report("原层像素仍未变", pixels(lay) == before)

# 拖手柄：把黑三角拖到 20/255 处，等于在直方图上按了一下
ctx['set_val']('in_low', 0)
pump(2)
hw = max(1, ctx['harea'].get_allocated_width())
ow = max(1, ctx['oarea'].get_allocated_width())
report("靠左点抓黑三角", ctx['nearest_in'](0.02 * hw) == 'in_low',
       ctx['nearest_in'](0.02 * hw))
report("中间点抓灰三角", ctx['nearest_in'](0.50 * hw) == 'in_gamma',
       ctx['nearest_in'](0.50 * hw))
report("靠右点抓白三角", ctx['nearest_in'](0.98 * hw) == 'in_high',
       ctx['nearest_in'](0.98 * hw))
report("渐变条左端抓 out_low", ctx['nearest_out'](0.0) == 'out_low')
report("渐变条右端抓 out_high", ctx['nearest_out'](float(ow)) == 'out_high')

# 事件路径：合成一次按下，确认 add_events / 回调真的接上了（无头环境可能
# 造不出 Gdk 事件，造不出就跳过，不硬算失败）
try:
    ev = Gdk.Event.new(Gdk.EventType.BUTTON_PRESS)
    ev.button = 1
    ev.x, ev.y = 0.02 * hw, 20.0
    ev.window = ctx['harea'].get_window() or dlg.get_window()
    ctx['drag']['in'] = None
    ctx['harea'].emit('button-press-event', ev)
    pump(2)
    report("按下事件落在黑三角上", ctx['drag']['in'] == 'in_low',
           ctx['drag']['in'])
    ctx['drag']['in'] = None
except Exception as exc:
    print("  note  合成事件不可用：%s" % exc, flush=True)
ctx['apply_in'](ctx['harea'], 'in_low', 20.0 / 255.0 * hw)
settle()
report("拖黑三角写进状态", ctx['state']['comp']['in_low'] == 20.0,
       ctx['state']['comp']['in_low'])
report("拖完数值框跟着变", ctx['nums']['in_low'].get_value() == 20.0,
       ctx['nums']['in_low'].get_value())
ctx['apply_in'](ctx['harea'], 'in_gamma', 0.35 * hw)
settle()
report("拖灰三角算成 gamma > 1", ctx['state']['comp']['in_gamma'] > 1.0,
       round(ctx['state']['comp']['in_gamma'], 3))
ctx['apply_in'](ctx['harea'], 'in_high', 255.0 / 255.0 * hw)
report("白三角拖到最右是 255", ctx['state']['comp']['in_high'] == 255.0,
       ctx['state']['comp']['in_high'])
ctx['apply_in'](ctx['harea'], 'in_low', 255.0 / 255.0 * hw)
report("黑三角顶住白场，不会越过",
       ctx['state']['comp']['in_low'] == 254.0, ctx['state']['comp']['in_low'])
ctx['set_val']('in_low', 20)
ctx['set_val']('in_gamma', 1.0)
settle()

ctx['combo_ch'].set_active_id('red')
pump(2)
report("换到红通道", ctx['group'] == 'red', ctx['group'])
report("红通道的框显示红组的值",
       ctx['nums']['in_low'].get_value() == ctx['state']['red']['in_low'])
ctx['set_val']('in_low', 9)
pump(2)
report("改红通道不动合成组", ctx['state']['comp']['in_low'] == 20.0 and
       ctx['state']['red']['in_low'] == 9.0,
       "%s / %s" % (ctx['state']['comp']['in_low'], ctx['state']['red']['in_low']))

ctx['combo_preset'].set_active_id('strong')
pump(2)
report("选预设后红通道被整套替换", ctx['state']['red']['in_low'] == 20.0,
       ctx['state']['red']['in_low'])
report("选预设后合成组不受影响", ctx['state']['comp']['in_low'] == 20.0,
       ctx['state']['comp']['in_low'])

LC.end(ctx.get('live'))
report("关掉后副本消失", live_layer(img) is None,
       "%d 层" % len(img.get_layers()))
report("关掉后像素未变", pixels(lay) == before)
dlg.destroy()
pump(2)

# ---- 4. 完整版 --------------------------------------------------------------

print("\n[4] 完整版：缩略图 + 分屏对比，不插副本")
dlg2, ctx2 = LV.build_dialog(img, lay, LV.state_from_args(Cfg()), compact=False)
dlg2.show_all()
pump()
report("有预览画布", ctx2.get('parea') is not None)
report("有分屏对比按钮", ctx2.get('cmp') is not None)
report("完整版不插副本", live_layer(img) is None,
       "%d 层" % len(img.get_layers()))
w_full = dlg2.get_preferred_width()[1]
report("完整版更宽", w_full > w_np, "%d > %d" % (w_full, w_np))
report("完整版直方图也在", ctx2.get('hist') is not None)
shot_full = grab(dlg2.get_window())
LC.end(ctx2.get('live'))
dlg2.destroy()
pump(2)

report("两个版本都关干净", len(img.get_layers()) == 1 and pixels(lay) == before,
       len(img.get_layers()))
report("关干净后没有滤镜残留", len(lay.get_filters()) == 0,
       len(lay.get_filters()))
img.delete()

# ---- 5. 应用路径 ------------------------------------------------------------

print("\n[5] 应用：图层挂滤镜，不改像素")
img, lay = make_image()
before = pixels(lay)
LV.apply_state(img, lay, LV.default_state())
report("apply 后原层挂了一条滤镜", len(lay.get_filters()) == 1,
       len(lay.get_filters()))
report("滤镜是 lb:levels",
       len(lay.get_filters()) == 1 and
       lay.get_filters()[0].get_operation_name() == 'lb:levels')
report("apply 不动像素（非破坏）", pixels(lay) == before)
st = LV.default_state()
st['comp']['in_low'] = 30.0
LV.apply_state(img, lay, st)
report("再应用一次不叠第二条", len(lay.get_filters()) == 1,
       len(lay.get_filters()))
report("第二次的参数写进同一条滤镜",
       float(lay.get_filters()[0].get_config().get_property('in_low')) == 30.0)
img.delete()

print("\n%s  OK  %d assertions" % ("PASS" if not FAIL else "FAIL", PASS))
out_dir = os.path.join(ROOT, "build", "shots")
try:
    os.makedirs(out_dir, exist_ok=True)
    for pb, fname in ((shot_np, "levels-nopreview.png"),
                      (shot_full, "levels-with-preview.png")):
        if pb is not None:
            pb.savev(os.path.join(out_dir, fname), "png", [], [])
            print("  shot  build/shots/%s" % fname, flush=True)
except Exception as exc:
    print("  note  截图没存下来：%s" % exc, flush=True)

if FAIL:
    print("失败项：")
    for f in FAIL:
        print("  -", f)
    raise SystemExit(1)
