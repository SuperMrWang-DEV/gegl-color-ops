# -*- coding: utf-8 -*-
"""Histogram Scope 的 GIMP 内检查 —— 要真图层、真 babl 转换。

跑法：
  gimp-3.2.exe -i --batch-interpreter=python-fu-eval \
    -b "exec(open(r'<repo>/tools/check_histogram_scope_gimp.py').read())" --quit

数学部分（量纲、分桶、取色、两条路一致）由 check_hist_space.py 离线覆盖，
这里只管只有 GIMP 能回答的事：babl 格式真能读、九个空间都能出桶、
对话框能建、插入图层尺寸对。
"""
import importlib.util
import os
import sys

import gi
gi.require_version('Gimp', '3.0')
gi.require_version('Gtk', '3.0')
gi.require_version('Gegl', '0.4')
from gi.repository import Gimp, Gtk, Gegl

REPO = r"C:\Users\Administrator\WorkBuddy\2026-11-10-21-12-59\SuperMrWang"
sys.path.insert(0, os.path.join(REPO, "plugin", "_shared"))

_ok = 0


def ck(cond, msg):
    global _ok
    if cond:
        _ok += 1
        return
    print("FAIL  %s" % msg)
    raise SystemExit(1)


def load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(spec)
    sys.modules[name] = m
    spec.loader.exec_module(m)
    return m


HS = load(os.path.join(REPO, "plugin", "_shared", "hist_space.py"), "hist_space")
HE = load(os.path.join(REPO, "plugin", "_shared", "hist_edit.py"), "hist_edit")
SCOPE = load(os.path.join(REPO, "plugin", "histogram-scope",
                          "histogram-scope.py"), "histogram_scope")

try:
    import numpy as np
except Exception:
    np = None
    print("· 没有 numpy：GIMP 里这条检查需要它")
    raise SystemExit(1)


# ---- 测试图：水平渐变 + 一个饱和色块 ----------------------------------------
W, H = 400, 300
img = Gimp.Image.new(W, H, Gimp.ImageBaseType.RGB)
lay = Gimp.Layer.new(img, 'grad', W, H, Gimp.ImageType.RGBA_IMAGE, 100,
                     Gimp.LayerMode.NORMAL)
img.insert_layer(lay, None, 0)

arr = np.zeros((H, W, 4), np.uint8)
xs = np.linspace(0, 255, W).astype(np.uint8)
arr[:, :, 0] = xs[None, :]
arr[:, :, 1] = 128
arr[:, :, 2] = 255 - xs[None, :]
arr[:, :, 3] = 255
# 左上角压一块纯红，让取色有明确的落点
arr[0:60, 0:80, 0] = 255
arr[0:60, 0:80, 1] = 0
arr[0:60, 0:80, 2] = 0
lay.get_buffer().set(Gegl.Rectangle.new(0, 0, W, H), "R'G'B'A u8",
                     arr.tobytes())

print("· 测试图 %dx%d，九空间逐个采样" % (W, H))

# ---- 九个空间都能出桶 -------------------------------------------------------
SNAP = {}
for sp in HS.SPACES:
    key = sp['key']
    snap = SCOPE.take(lay, key)
    SNAP[key] = snap
    ck(snap['w'] > 0 and snap['h'] > 0, '%s: thumbnail has a size' % key)
    n = snap['w'] * snap['h']
    ck(set(snap['comps']) == set(c[0] for c in sp['comps']),
       '%s: every component came back' % key)
    for c in sp['comps']:
        name, label, lo, hi, _col = c
        bins = snap['bins'].get(name)
        ck(bins is not None and len(bins) == HS.BINS,
           '%s/%s: 256 bins' % (key, name))
        total = sum(bins)
        # 渐变铺满 0…255 的话，Lab 的 a* 只用到中间一段，越界丢掉是正常的；
        # 但至少要留下九成，否则说明量纲写错了。
        ck(total >= 0.9 * n,
           '%s/%s: kept %.1f%% of %d pixels' % (key, name, 100.0 * total / n, n))
        s = snap['stats'].get(name)
        ck(s is not None, '%s/%s: stats came back' % (key, name))
        if s.get('median') is None:
            # 色相是环形量：中位数和分位数在环上没有定义，只能是 None
            ck(s.get('circular') is True,
               '%s/%s: only a circular component may skip the median' % (key, name))
        else:
            ck(lo - 1e-6 <= s['median'] <= hi + 1e-6,
               '%s/%s: median inside the window' % (key, name))

# 具体量纲抽查：白点在 XYZ 里不是 1.0
xyz = SNAP['xyz']
ck(0.0 < xyz['stats']['y']['mean'] <= 1.0, 'XYZ Y mean is in 0…1')
lab = SNAP['lab']
ck(0.0 <= lab['stats']['l']['mean'] <= 100.0, 'Lab L mean is in 0…100')
hsl = SNAP['hsl']
ck(0.0 <= hsl['stats']['l']['mean'] <= 100.0, 'HSL L mean is in 0…100')
ck(0.0 <= hsl['stats']['s']['mean'] <= 100.0, 'HSL S mean is in 0…100')

# 底部说明的色相抑制提示必须跟表格里 mean 显示「—」用同一判据。此前
# _hue_mean_hidden 查 stats['mean'] is None，但环形均值始终是数值，抑制
# 是在显示层按合向量长度 r 做的，导致表格显示「—」而说明没提。
for key in ('hsv', 'hsl'):
    sp = HS.space(key)
    snap = SNAP[key]
    hidden = SCOPE._hue_mean_hidden(snap, sp)
    shown_dash = any(
        SCOPE._fmt_mean(snap['stats'][c[0]], SCOPE._space_span(sp)) is None
        for c in sp['comps'])
    ck(hidden == shown_dash,
       '%s: footer hue note matches the table dash' % key)
ck(SCOPE._hue_mean_hidden(lab, HS.space('lab')) is False,
   'Lab never gets the circular-hue note')

# ---- 取色：纯红那一桶必须是红的 ---------------------------------------------
idx = HS.bin_indices(SNAP['rgb']['comps']['r'], 0.0, 255.0, 250)
ck(len(idx) > 0, 'high-R bin has pixels')
rgb = HS.mean_rgb(SNAP['rgb']['thumb'], idx)
ck(rgb is not None and rgb[0] > 200, 'high-R bin averages to red')
# 渐变区 G 固定在 128，所以不能要求 G 很小；红要比另外两个通道明显高。
ck(rgb[0] > rgb[1] + 60 and rgb[0] > rgb[2] + 60,
   'high-R bin is dominated by red, not washed out by the gradient')

# 空桶：Lab 的 a* 极端位置不该有像素，取色要返回 None 而不是黑色
empty = HS.bin_indices(SNAP['lab']['comps']['a'], -128.0, 127.0, 2)
ck(len(empty) == 0, 'far-left a* bin is empty')
ck(HS.mean_rgb(SNAP['lab']['thumb'], empty) is None,
   'empty bin gives None, not black')

# ---- 对话框 ----------------------------------------------------------------
dlg, ctx = SCOPE.build_dialog(img, lay, 'lab')
ck(dlg is not None, 'dialog builds')
ck(ctx['snap'] is not None and ctx['snap']['key'] == 'lab',
   'dialog samples Lab on open')

# 统计表列宽随面板宽度铺满整行：此前写死到 x=342，右侧 300+ px 全空着。
# 色相说明已经挪到底部取色条第二行，表格不再给它留 260px。
for probe_w in (680, 734, 1024):
    cs = SCOPE._stats_cols(probe_w)
    ck(len(cs) == 6, 'stats columns at width %d' % probe_w)
    ck(abs(cs[0][1] - SCOPE.STATS_PAD_L) < 1e-6,
       'stats columns keep the left pad at width %d' % probe_w)
    ck(abs(cs[-1][2] - (probe_w - SCOPE.STATS_PAD_R)) < 1e-4,
       'stats columns fill to the right pad at width %d' % probe_w)
    ck(all(cs[i][2] <= cs[i + 1][1] for i in range(5)),
       'stats columns do not overlap at width %d' % probe_w)
    ck(cs[-1][2] - cs[0][1] > 600.0,
       'stats table spreads across the panel at width %d' % probe_w)
ck(SCOPE.EXTRA_H > 0, 'panel asks for more than the shared half-screen height')
ck(SCOPE.STATS_ROW_H > 15, 'stats rows are roomier than the old 15px')

# 窗口高度按分量数走：三分量（九个空间里的八个）一个高度，CMYK 四分量
# 多一带曲线 + 一行统计，必须更高，否则第四行被挤掉。
h3 = SCOPE.wanted_height(516, 3)
h4 = SCOPE.wanted_height(516, 4)
ck(h3 == 516 + SCOPE.EXTRA_H, 'three components: base + extra only')
ck(h4 - h3 == SCOPE.SPLIT_BAND_H + SCOPE.STATS_ROW_H,
   'CMYK adds one band plus one stats row')
ck(SCOPE.wanted_height(364, 3) - SCOPE.wanted_height(516, 3) == -152,
   'height_fn follows the half-screen base across monitors')
ck(SCOPE.PICK_H >= SCOPE.PICK_ROW2_Y + 9,
   'pick strip tall enough for the second text line')


def walk(widget, out):
    if isinstance(widget, Gtk.ComboBoxText):
        out.append(widget)
    if isinstance(widget, Gtk.Container):
        for ch in widget.get_children() or []:
            walk(ch, out)


# 贴皮会把内容整块收进卡片，content area 的直接子控件不再是那个 Box，
# 所以要递归找，不能只往下一层。
combos = []
walk(dlg, combos)
ck(len(combos) >= 2, 'space and layout combos exist')
model = combos[0].get_model()
ck(model is not None and model.iter_n_children(None) == 9,
   'space combo lists all nine spaces')

# 插入图层：尺寸至少是面板最小尺寸
before = len(img.get_layers())
ctx['insert']()
after = len(img.get_layers())
ck(after == before + 1, 'insert adds one layer')
new = img.get_layers()[0]
ck(new.get_width() >= SCOPE.MIN_W and new.get_height() >= SCOPE.HIST_MIN_H,
   'inserted layer is panel-sized, not 1x1')
ck(new.get_name().startswith('Histogram'),
   'inserted layer is named for the space')

# 插入的图不能全黑：抽几个像素看有没有内容
buf = new.get_buffer()
raw = buf.get(Gegl.Rectangle.new(0, 0, new.get_width(), new.get_height()),
              1.0, "R'G'B'A u8", Gegl.AbyssPolicy.NONE)
px = bytes(bytearray(raw))
ck(max(px[0::4]) > 30, 'inserted layer has visible content')

# ---- 编辑模式：直方图直接控制图层 -------------------------------------------
# 对话框建在 lay 上（当前 lab），编辑回调都挂在 ctx 上。逐条验：
# 控件在、编辑开关能装载状态、拖手柄改 state、落定成真滤镜且能被回读、
# XYZ 只读、量程钳制、Auto/Reset 不越界。
ck('reload_edit_state' in ctx and 'commit_edit' in ctx and 'drag_handle' in ctx,
   'dialog exposes edit callbacks for regression')

# 编辑回调重采样时用的 drawable 是 lay；手动开编辑（不依赖真正 toggle 事件）
ctx['edit']['on'] = True
ctx['reload_edit_state']()
ck(ctx['edit']['key'] == 'lab', 'edit state keyed to current space')
ck(ctx['edit']['comp'] == 'l', 'default edit component is L* for Lab')
ck(ctx['edit']['state'] is None or ctx['edit']['key'] == 'lab',
   'edit state aligned with current space')

# 拖 L 黑场到横轴 30%：state 里的 L_in_black 应跟着变，且落在算子 range 0..95
ed = ctx['edit']
st = (ed['states']['lab'])
lb = HE.comp_of('lab', 'l')
target = HE.value_at(lb, 0.30 * 680.0, 680.0)   # 用固定宽度，不依赖真实分配
ctx['edit']['state'] = st
ctx['drag_handle']('in_black', 0.30 * 680.0, 680.0)
ck(0.0 <= st['l']['in_black'] <= 95.0,
   'dragged L black point clamped to operator range 0..95')
ck(st['l']['in_black'] > 0.0, 'dragged L black point actually moved')
# 灰点/白场未动
ck(abs(st['l']['gamma'] - 1.0) < 1e-6, 'dragging black leaves gamma alone')
ck(abs(st['l']['in_white'] - 100.0) < 1e-6,
   'dragging black leaves white point alone')

# 落定：真的在 lay 上挂出 lb:lab-levels 活滤镜，且参数被回读一致
lay_before = len(lay.get_filters())
ctx['commit_edit']()
filt = HE.find_filter(lay, 'lb:lab-levels')
ck(filt is not None, 'commit attaches a live lb:lab-levels filter')
cfg = filt.get_config()
got = float(cfg.get_property('L_in_black'))
ck(abs(got - st['l']['in_black']) < 1e-3,
   'committed filter carries the dragged L_in_black')
ck(float(cfg.get_property('L_gamma')) > 0.0, 'committed filter has valid gamma')
# 二次落定就地改同一条，不叠第二条——两条色阶叠着算会把画面弄脏
ctx['commit_edit']()
same = HE.find_filter(lay, 'lb:lab-levels')
ck(same is not None and len(lay.get_filters()) == lay_before + 1,
   'second commit reuses the same filter, never appends a second one')
# 能被「以插件界面编辑」找到：edit_targets 表里有这个算子
import edit_targets as ET
ck(ET.target('lb:lab-levels') == 'lb-plugin-levels-lab',
   'committed filter is editable through the plug-in UI')


# XYZ 只读：映射层没有算子；把 key 切过去不应产生 state
ck(HE.editable('xyz') is False and HE.op_of('xyz') is None,
   'XYZ has no editable operator')
ctx['key'] = 'xyz'
xyz_filters_before = len(lay.get_filters())
ctx['reload_edit_state']()
ck(ctx['edit']['comp'] is None, 'XYZ leaves no editable component')
ctx['commit_edit']()
ck(len(lay.get_filters()) == xyz_filters_before,
   'XYZ commit is a no-op on the filter stack')
ctx['key'] = 'lab'

# 切空间时提交必须落到旧 key：重新拖一次 lab 制造未提交改动，假装 key 已
# 切到 hsv，再显式提交 lab。只能更新 lab 的滤镜，不能给还没调过的 hsb
# 挂一条默认滤镜。
ctx['edit']['state'] = st
ctx['drag_handle']('in_black', 0.40 * 680.0, 680.0)   # dirty <- lab
hsb_before = HE.find_filter(lay, 'lb:hsb-levels')
ctx['key'] = 'hsv'
ctx['commit_edit']('lab')          # 显式指定旧空间
hsb_after = HE.find_filter(lay, 'lb:hsb-levels')
ck((hsb_before is None) == (hsb_after is None),
   'commit_edit(old_key) never writes a filter to the untouched space')
ck(('lab' not in ctx['edit'].get('dirty', set())),
   'commit_edit clears the dirty flag for the committed space')
ctx['key'] = 'lab'

# 映射层对拍：props_of 产出的属性名/值和 GIMP 配置对象能对上
props = HE.props_of('lab', st)
ck('L_in_black' in props and 'a_in_white' in props and 'b_gamma' in props,
   'props_of names Lab properties with uppercase L_')
ck(all(k in [p.name for p in cfg.props] or cfg.find_property(k) is not None
       for k in props), 'every generated property exists on the real filter')

# 关窗前撤掉实时副本：show_dialog 用 LC.end，这里只验接口在（不真开 GUI 循环）
ck(SCOPE.LC is not None and hasattr(SCOPE.LC, 'end'),
   'dialog can tear down the live preview layer on close')

dlg.destroy()
img.delete()

print("OK  %d assertions" % _ok)
