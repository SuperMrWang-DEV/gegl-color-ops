# -*- coding: utf-8 -*-
"""套皮对话框「原图 / 效果」分屏对比回归（在真 GIMP 里跑）。

    "D:/fastsoftware/GIMP 3/bin/gimp-console-3.2.exe" -i -c -d -f \
        --batch-interpreter=python-fu-eval \
        -b "exec(open(r'<repo>/tools/check_split_compare.py').read())" --quit

验三件事：
  · OpPreview.original() 返回的是未过算子的源像素，与 render() 结果不同；
  · 三个套皮插件的对话框都建出了「对比」按钮与控制器，默认关闭时预览
    走原路径，打开后走分屏；
  · 分屏线能拖动、限幅在 5%…95%，且真的画出左右两块 + 分割线。
"""

import importlib.util
import os
import sys

import gi
gi.require_version('Gimp', '3.0')
gi.require_version('Gegl', '0.4')
gi.require_version('Gtk', '3.0')
gi.require_version('Gdk', '3.0')
from gi.repository import Gegl, Gimp, Gtk, Gdk   # noqa: E402
import cairo   # noqa: E402  GIMP 自带的 pycairo；gi.repository.cairo 没有 ImageSurface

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
        if os.path.exists(os.path.join(c, "plugin", "_shared", "op_preview.py")):
            return os.path.abspath(c)
    raise SystemExit("找不到仓库根目录")


ROOT = repo_root()
sys.path.insert(0, os.path.join(ROOT, "plugin", "_shared"))

import op_preview as OPV   # noqa: E402


def load(name, rel):
    spec = importlib.util.spec_from_file_location(name, os.path.join(ROOT, rel))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


MODS = [
    ("黑白", load("sc_bw", "plugin/black-white/black-white.py")),
    ("通道混合器", load("sc_cm", "plugin/channel-mixer/channel-mixer.py")),
    ("照片滤镜", load("sc_pf", "plugin/photo-filter/photo-filter.py")),
]


def make_image(w=64, h=48):
    """左黑右白 + 中间灰的图，算子一跑就要和原图不一样。"""
    img = Gimp.Image.new(w, h, Gimp.ImageBaseType.RGB)
    lay = Gimp.Layer.new(img, "bg", w, h, Gimp.ImageType.RGBA_IMAGE,
                         100.0, Gimp.LayerMode.NORMAL)
    img.insert_layer(lay, None, 0)
    buf = bytearray()
    for y in range(h):
        for x in range(w):
            # 左暗红、右亮蓝：既测得出黑白算子的变化，分屏左右也明显不同
            v = (40, 20, 20) if x < w // 2 else (30, 60, 220)
            buf.extend(v + (255,))
    lay.get_buffer().set(Gegl.Rectangle.new(0, 0, w, h), "R'G'B'A u8",
                         bytes(buf))
    lay.get_buffer().flush()
    img.set_selected_layers([lay])
    return img, lay


def pump(n=6):
    for _ in range(n):
        while Gtk.events_pending():
            Gtk.main_iteration_do(False)


print("[1] OpPreview.original 是源像素")
img, lay = make_image()
pv = OPV.OpPreview(img, lay, "lb:rgb-domain-grayscale", edge=64)
ow, oh, orig = pv.original()
report("原图尺寸与 render 一致",
       (ow, oh) == (pv.width, pv.height), (ow, oh))
report("原图带 alpha", len(orig) == ow * oh * 4, len(orig))
report("原图左暗红、右亮蓝",
       orig[0] < 80 and orig[(oh // 2 * ow + ow - 1) * 4 + 2] > 180,
       (orig[0], orig[(oh // 2 * ow + ow - 1) * 4 + 2]))
# 黑白插件的红通道拉满会显著改变像素
w2, h2, changed = pv.render({'red': 300.0, 'yellow': 0.0,
                             'green': 0.0, 'cyan': 0.0,
                             'blue': 0.0, 'magenta': 0.0})
report("过算子的结果 != 原图", bytes(changed) != bytes(orig))
report("再取原图仍是同一份", pv.original()[2] == orig)
img.delete()

print("\n[2] 三个对话框都接上了对比控件")
for label, mod in MODS:
    img, lay = make_image()
    dlg, ctx = mod.build_dialog(img, lay, mod.default_state())
    dlg.show_all()
    pump()
    cmp = ctx.get('cmp')
    report("%s 有对比控制器" % label, cmp is not None)
    if cmp is None:
        dlg.destroy()
        img.delete()
        continue
    btn = cmp.button()
    report("%s 有对比按钮" % label, isinstance(btn, Gtk.ToggleButton))
    report("%s 默认关闭（预览走原路径）" % label, not cmp.active)
    btn.set_active(True)
    pump(3)
    report("%s 开按钮切到分屏" % label, cmp.active)
    btn.set_active(False)
    pump(3)
    report("%s 关按钮退回单图" % label, not cmp.active)
    dlg.destroy()
    img.delete()

print("\n[3] 分屏线拖动与限幅")
img, lay = make_image()
pv = OPV.OpPreview(img, lay, "lb:rgb-domain-grayscale", edge=64)
pv.original()
_w, _h, _px = pv.render({'red': 0.0, 'green': 0.0, 'blue': 0.0})
pb = OPV.pixbuf(_px, _w, _h)
area = Gtk.DrawingArea()
area.set_size_request(320, 240)
area.show_all()
pump()
cmp = OPV.SplitCompare(pv, lambda: pb, labels=("原图", "效果"))
cmp.active = True          # 按住对比按钮的状态下才响应拖动
cmp.connect(area)


class FakeArea(object):
    """未进窗口的 DrawingArea 宽度为 0；用固定宽度量拖动逻辑。"""
    def get_allocated_width(self):
        return 320

    def queue_draw(self):
        pass


fake = FakeArea()


class Ev(object):
    def __init__(self, x):
        self.x = float(x)


cmp._on_press(fake, Ev(240))
report("按下即定位到 75%", abs(cmp.split - 0.75) < 1e-6, cmp.split)
cmp._on_motion(fake, Ev(80))
report("拖动到 25%", abs(cmp.split - 0.25) < 1e-6, cmp.split)
cmp._on_release(fake, Ev(80))
report("松手停止拖动", not cmp.dragging)
cmp._on_motion(fake, Ev(160))
report("松手后不再跟鼠标", abs(cmp.split - 0.25) < 1e-6, cmp.split)
cmp._on_press(fake, Ev(-100))
report("左限幅 5%", abs(cmp.split - 0.05) < 1e-6, cmp.split)
cmp._on_motion(fake, Ev(9999))
report("右限幅 95%", abs(cmp.split - 0.95) < 1e-6, cmp.split)
cmp._on_release(fake, Ev(9999))
img.delete()

print("\n[4] 分屏绘制走完整路径")


img, lay = make_image()
pv = OPV.OpPreview(img, lay, "lb:rgb-domain-grayscale", edge=64)
ow, oh, orig = pv.original()
wp, hp, res = pv.render({'red': 300.0, 'yellow': 0.0,
                         'green': 0.0, 'cyan': 0.0,
                         'blue': 0.0, 'magenta': 0.0})
orig_pb = OPV.pixbuf(orig, ow, oh)
res_pb = OPV.pixbuf(res, wp, hp)
surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, 320, 240)
cr = cairo.Context(surface)
cut = OPV.draw_compare(cr, 320, 240, res_pb, orig_pb, 0.5,
                       ("原图", "效果"))
report("分割线落在中线", cut == 160, cut)
data = bytes(bytearray(surface.get_data()))
nonzero = sum(1 for b in data if b)
report("画布确实被画上了内容", nonzero > 0, nonzero)
# 右下角（右侧效果半屏）必须被铺到：不缩放的话小图只贴左上角
br = data[(220 * 320 + 300) * 4:(220 * 320 + 300) * 4 + 4]
report("分屏图铺满到右下半屏", br[3] > 0, list(br))
img.delete()

print("\n%d checks, %d failed" % (PASS, len(FAIL)))
if FAIL:
    for f in FAIL:
        print("  FAILED:", f)
    raise SystemExit(1)
