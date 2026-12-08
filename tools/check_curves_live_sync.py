# -*- coding: utf-8 -*-
"""曲线对话框「画布实时同步」回归（在真 GIMP 里跑）。

    "D:/fastsoftware/GIMP 3/bin/gimp-console-3.2.exe" -i -c -d -f \
        --batch-interpreter=python-fu-eval \
        -b "exec(open(r'<repo>/tools/check_curves_live_sync.py').read())" --quit

验四件事：
  · live_begin 在原图层上方插临时副本，原图像素和层数在退出前都可控；
  · live_sync 只改那条滤镜的参数，重复同步不会叠出第二条；
  · 对话框一建出来就带着 live 层，ctx['refresh']() 会同时推进它；
  · live_end 把临时层删干净，原图层还留在原位；preview_rgba 在
    「原图层本来就有曲线滤镜」时不会再把曲线叠两遍。
"""

import importlib.util
import os
import sys

import gi
gi.require_version('Gimp', '3.0')
gi.require_version('Gegl', '0.4')
gi.require_version('Gtk', '3.0')
from gi.repository import Gegl, Gimp, Gtk  # noqa: E402

Gegl.init()

PASS = 0
FAIL = []


def report(label, ok, detail=""):
    global PASS
    if ok:
        PASS += 1
        print("  PASS  %-48s %s" % (label, detail), flush=True)
    else:
        FAIL.append("%s（%s）" % (label, detail))
        print("  FAIL  %-48s %s" % (label, detail), flush=True)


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


MOD = load("curves_live", "plugin/curves/curves.py")
OP = CM.SPACES['lab']['op']


def identity():
    return CM.format_set({n: CM.default_points(r)
                          for n, r in CM.SPACES['lab']['parts']})


def bent():
    parts = {n: CM.default_points(r) for n, r in CM.SPACES['lab']['parts']}
    parts['L'] = [(0.0, 0.0), (0.5, 0.72), (1.0, 1.0)]
    return CM.format_set(parts)


def make_image(w=64, h=48):
    img = Gimp.Image.new(w, h, Gimp.ImageBaseType.RGB)
    lay = Gimp.Layer.new(img, "base", w, h, Gimp.ImageType.RGBA_IMAGE,
                         100.0, Gimp.LayerMode.NORMAL)
    img.insert_layer(lay, None, 0)
    buf = bytearray()
    for y in range(h):
        for x in range(w):
            v = (40 + x * 3 % 200, 30 + y * 4 % 200, 90)
            buf.extend(v + (255,))
    lay.get_buffer().set(Gegl.Rectangle.new(0, 0, w, h), "R'G'B'A u8",
                         bytes(buf))
    lay.get_buffer().flush()
    img.set_selected_layers([lay])
    return img, lay


def pixels(lay):
    w, h = lay.get_width(), lay.get_height()
    return bytes(MI.read_drawable_rgba(lay, max(w, h), exact=(w, h))[2])


def pump(n=5):
    for _ in range(n):
        while Gtk.events_pending():
            Gtk.main_iteration_do(False)


class Cfg(object):
    def get_property(self, name):
        return {'curves': identity(), 'output': 'filter', 'limit': ''}.get(name)

    def set_property(self, _n, _v):
        pass


print("[1] live_begin：临时层压在原图层上方，原图像素不动")
img, lay = make_image()
before = pixels(lay)
st = MOD.live_begin(img, lay, OP, identity())
report("多出一条临时层", len(img.get_layers()) == 2,
       len(img.get_layers()))
report("临时层在原图层上方",
       img.get_item_position(st['layer']) < img.get_item_position(lay),
       (img.get_item_position(st['layer']), img.get_item_position(lay)))
report("临时层有统一标记名", st['layer'].get_name() == MOD.LIVE_LAYER_NAME,
       st['layer'].get_name())
report("原图层一个字节没动", pixels(lay) == before)
filt = st['layer'].get_filters()[0]
report("临时层带一条曲线滤镜",
       filt.get_operation_name() == OP and
       filt.get_config().get_property('curves') == identity())

print("\n[2] live_sync：改参数不叠滤镜")
MOD.live_sync(st, bent())
fl = st['layer'].get_filters()
report("重复同步仍只有一条滤镜", len(fl) == 1, len(fl))
report("曲线串已更新", fl[0].get_config().get_property('curves') == bent())
MOD.live_sync(st, bent())
report("第三次同步仍只有一条滤镜",
       len(st['layer'].get_filters()) == 1,
       len(st['layer'].get_filters()))
report("同步不碰原图像素", pixels(lay) == before)
MOD.live_end(st)
report("live_end 后只剩原图层", len(img.get_layers()) == 1,
       len(img.get_layers()))
report("原图层还在", img.get_layers()[0] == lay)
report("原图像素仍不变", pixels(lay) == before)
img.delete()

print("\n[3] build_dialog 建出来就接上画布，refresh 一起推")
img, lay = make_image()
before = pixels(lay)
dlg, ctx = MOD.build_dialog(None, Cfg(), img, lay, 'lab')
pump()
report("对话框带着 live 状态", ctx.get('live') is not None)
live = ctx['live']
report("画布临时层已插入", len(img.get_layers()) == 2,
       len(img.get_layers()))
report("初始曲线串一致",
       live['layer'].get_filters()[0].get_config().get_property('curves') ==
       ctx['text']())
ctx['state']['L'] = [(0.0, 0.0), (0.5, 0.65), (1.0, 1.0)]
ctx['refresh']()
pump()
report("refresh 同步推进画布滤镜",
       live['layer'].get_filters()[0].get_config().get_property('curves') ==
       ctx['text']())
report("refresh 后仍只有一条滤镜",
       len(live['layer'].get_filters()) == 1,
       len(live['layer'].get_filters()))
report("缩略图也出图了", ctx['pixbuf'] is not None)
report("refresh 不碰原图像素", pixels(lay) == before)
dlg.destroy()
MOD.live_end(ctx['live'])
report("关掉对话框后临时层走掉", len(img.get_layers()) == 1,
       len(img.get_layers()))

print("\n[4] preview_rgba 不把已有曲线叠两遍")
# 给原图层挂上一条非恒等曲线，再走预览：copy() 会带上它，旧版会再挂一条。
MOD.apply_curves(lay, OP, bent(), MOD.OUTPUT_FILTER)
img2, lay2 = make_image()
MOD.apply_curves(lay2, OP, bent(), MOD.OUTPUT_FILTER)
for f in list(lay2.get_filters()):
    lay2.merge_filter(f)
expected = pixels(lay2)
w, h, actual = MOD.preview_rgba(img, lay, OP, bent(), edge=64)
report("重开预览 = 单次应用结果", bytes(actual) == expected,
       "%d vs %d 字节" % (len(actual), len(expected)))
report("预览尺寸按 edge 缩", (w, h) == (64, 48), (w, h))
img2.delete()
img.delete()

print("\n%s  OK  %d assertions" % ("PASS" if not FAIL else "FAIL", PASS))
if FAIL:
    print("失败项：")
    for f in FAIL:
        print("  -", f)
    raise SystemExit(1)
