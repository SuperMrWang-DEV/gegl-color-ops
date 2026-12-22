# -*- coding: utf-8 -*-
"""无预览版「主画布实时」回归（在真 GIMP 里跑）。

    "D:/fastsoftware/GIMP 3/bin/gimp-console-3.2.exe" -i -c -d -f \
        --batch-interpreter=python-fu-eval \
        -b "exec(open(r'<repo>/tools/check_live_canvas.py').read())" --quit

八个套壳插件打开对话框时就该在原图层上方插一条临时副本，参数写在
副本的滤镜上，主画布跟着拖——不是「等点应用才看得见」。这里验的就是那条
通路：

  · 副本层存在、正好压在原层上方、上面挂的确实是该插件的算子；
  · 改参数后副本滤镜的数值真的变了，而原图层的滤镜栈与像素一字不动；
  · 关窗（取消）后副本层消失、活动图层回到原位；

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
from gi.repository import Gegl, Gimp, Gtk  # noqa: E402

Gegl.init()

PASS = 0
FAIL = []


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
        if os.path.exists(os.path.join(c, "plugin", "_shared", "lb_style.py")):
            return os.path.abspath(c)
    raise SystemExit("找不到仓库根目录")


ROOT = repo_root()
SHARED = os.path.join(ROOT, "plugin", "_shared")
if SHARED not in sys.path:
    sys.path.insert(0, SHARED)

import live_canvas as LC  # noqa: E402
import mask_io as MI  # noqa: E402


def load(name, rel):
    spec = importlib.util.spec_from_file_location(name, os.path.join(ROOT, rel))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def make_image(w=64, h=48):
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


class Cfg(object):
    def get_property(self, _name):
        return None

    def set_property(self, _n, _v):
        pass


PLUGINS = [
    ("black-white", "plugin/black-white/black-white.py",
     "lb-plugin-black-white", "st"),
    ("channel-mixer", "plugin/channel-mixer/channel-mixer.py",
     "lb-plugin-channel-mixer", "st"),
    ("photo-filter", "plugin/photo-filter/photo-filter.py",
     "lb-plugin-photo-filter", "st"),
    ("cmyk-primary-correction",
     "plugin/cmyk-primary-correction/cmyk-primary-correction.py",
     "lb-plugin-cmyk-primary-correction", "proc"),
    ("hue-saturation", "plugin/hue-saturation/hue-saturation.py",
     "lb-plugin-hue-saturation", "proc"),
    ("hsl-bands", "plugin/hsl-bands/hsl-bands.py",
     "lb-plugin-hsl-bands", "proc"),
    ("gradient-map", "plugin/gradient-map/gradient-map.py",
     "lb-plugin-gradient-map", "proc"),
    ("agx", "plugin/agx/agx.py",
     "lb-plugin-agx", "proc"),
    ("replace-color", "plugin/replace-color/replace-color.py",
     "lb-plugin-replace-color", "proc"),
    ("point-color", "plugin/point-color/point-color.py",
     "lb-plugin-point-color", "proc"),
    ("clarity-dehaze", "plugin/clarity-dehaze/clarity-dehaze.py",
     "lb-plugin-clarity-dehaze", "proc"),
    ("lens-correction", "plugin/lens-correction/lens-correction.py",
     "lb-plugin-lens-correction", "proc"),
    ("split-tone", "plugin/split-tone/split-tone.py",
     "lb-plugin-split-tone", "proc"),
]


def build(mod, shape, img, lay):
    if shape == "st":
        st0 = mod.state_from_args(Cfg())
        return mod.build_dialog(img, lay, st0)
    return mod.build_dialog(None, Cfg(), img, lay)


def live_layer(img):
    for l in img.get_layers():
        if l.get_name() == LC.LIVE_LAYER_NAME:
            return l
    return None


def nudge(layer, op):
    """把副本滤镜的每个 double 属性拨到一个合法的新值。"""
    filt = LC.find_filter(layer, op)
    if filt is None:
        return {}, {}
    cfg = filt.get_config()
    now, new = {}, {}
    for ps in cfg.list_properties():
        try:
            if ps.value_type not in LC._FLOATS:
                continue
            cur = float(cfg.get_property(ps.name))
        except Exception:
            continue
        lo = max(float(ps.minimum), -1.0e6)
        hi = min(float(ps.maximum), 1.0e6)
        mid = (lo + hi) * 0.5
        want = mid if abs(cur - mid) > 1.0e-6 else lo + (hi - lo) * 0.25
        now[ps.name] = cur
        new[ps.name] = want
    return now, new


# ---- 模块本身 ---------------------------------------------------------------

print("[1] live_canvas 的安全边界")
img, lay = make_image()
report("find_filter 无滤镜时返回 None", LC.find_filter(lay, 'lb:no-such-op') is None)
report("sync(None) 不崩", LC.sync(None, {}) is None)
report("end(None) 不崩", LC.end(None) is None)
report("attach 非图层返回 None", LC.attach(img, None, 'lb:no-such-op', lambda: {}) is None)

filt = Gimp.DrawableFilter.new(lay, 'lb:rgb-domain-grayscale', "probe")
cfg = filt.get_config()
LC._put(cfg, 'red', 40.0)                 # int 型权重，喂 float 不能报错
report("_put 把 float 喂给 int 属性", float(cfg.get_property('red')) == 40.0,
       cfg.get_property('red'))
LC._put(cfg, 'tint-color', Gegl.Color.new("#804020"))
report("_put 能落颜色属性", cfg.get_property('tint-color') is not None)
LC._put(cfg, 'red', 'not-a-number')       # 非法值只吞掉，不许抛
report("_put 吞掉非法值", True)
img.delete()

# ---- 八个插件 ---------------------------------------------------------------

print("\n[2] 打开即插实时副本")
for name, rel, proc, shape in PLUGINS:
    print("\n  -- %s" % name, flush=True)
    mod = load("lc_" + name.replace('-', '_'), rel)
    op = getattr(mod, 'OP', None) or "lb:unknown"
    img, lay = make_image()
    before = pixels(lay)

    dlg, ctx = build(mod, shape, img, lay)
    dlg.show_all()
    pump()
    copy = live_layer(img)
    report("%s 插了实时副本" % name, copy is not None,
           "%d 层" % len(img.get_layers()))
    if copy is None:
        dlg.destroy()
        LC.end(ctx.get('live'))
        img.delete()
        continue

    report("%s 副本压在原层上方" % name,
           img.get_item_position(copy) + 1 == img.get_item_position(lay),
           "%d / %d" % (img.get_item_position(copy),
                        img.get_item_position(lay)))
    filt = LC.find_filter(copy, op)
    report("%s 副本上挂着 %s" % (name, op), filt is not None)
    report("%s 原层没有滤镜" % name, len(lay.get_filters()) == 0,
           len(lay.get_filters()))
    report("%s 原层像素未变" % name, pixels(lay) == before)

    now, want = nudge(copy, op)
    ok_change = False
    if now:
        live = ctx.get('live')
        LC.sync(live, want)
        pump(2)
        after = LC.find_filter(copy, op).get_config()
        diff = [k for k in now if abs(float(after.get_property(k)) - now[k]) > 1e-6]
        ok_change = bool(diff)
        detail = "%d/%d 个属性变了" % (len(diff), len(now))
    else:
        detail = "算子没有 double 属性"
    report("%s 改参数能写进副本滤镜" % name, ok_change, detail)
    report("%s 同步后原层仍无滤镜" % name, len(lay.get_filters()) == 0,
           len(lay.get_filters()))
    report("%s 同步后原层像素仍未变" % name, pixels(lay) == before)

    LC.end(ctx.get('live'))
    report("%s 关掉后副本消失" % name, live_layer(img) is None,
           "%d 层" % len(img.get_layers()))
    sel = list(img.get_selected_layers() or [])
    report("%s 关掉后活动层回原位" % name, sel == [lay],
           [l.get_name() for l in sel])
    dlg.destroy()
    pump(2)

    report("%s 关掉后图层数回到 1" % name,
           len(img.get_layers()) == 1 and pixels(lay) == before,
           len(img.get_layers()))
    img.delete()

print("\n%s  %s  OK  %d assertions"
      % ("PASS" if not FAIL else "FAIL", "", PASS))
if FAIL:
    print("失败项：")
    for f in FAIL:
        print("  -", f)
    raise SystemExit(1)
