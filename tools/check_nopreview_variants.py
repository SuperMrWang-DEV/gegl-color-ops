# -*- coding: utf-8 -*-
"""带预览的参数插件「NoPreview 变体」回归（在真 GIMP 里跑）。

    "D:/fastsoftware/GIMP 3/bin/gimp-console-3.2.exe" -i -c -d -f \
        --batch-interpreter=python-fu-eval \
        -b "exec(open(r'<repo>/tools/check_nopreview_variants.py').read())" --quit

覆盖八个「套壳」对话框：黑白 / 通道混合 / 照片滤镜 / 可选颜色 / 色相饱和度 /
清晰度去朦胧 / 镜头校正 / 分离色调。每个都验三件事：

  · 两个入口共用一份 build_dialog，紧凑版把预览区整块去掉；
  · 紧凑版不读像素、不出缩略图，但会在原层上方插一条实时副本（live_canvas），
    原图层的像素与滤镜栈一律不动——省掉的是「复制+缩放+烘焙」那一次重活；
  · 两个版本都能建、都能关，关完图层数和像素一字不变。

导入路径跟着源码树走，不依赖安装目录；PDB 里有 -nopreview 过程时顺带核对
菜单名（没装插件就跳过这一步，不算失败）。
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
        print("  PASS  %-54s %s" % (label, detail), flush=True)
    else:
        FAIL.append("%s（%s）" % (label, detail))
        print("  FAIL  %-54s %s" % (label, detail), flush=True)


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

import np_variant as NPV  # noqa: E402
import live_canvas as LC  # noqa: E402
  
import mask_io as MI  # noqa: E402


def load(name, rel):
    spec = importlib.util.spec_from_file_location(name, os.path.join(ROOT, rel))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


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


class Cfg(object):
    """够用的假配置：所有属性都当没给，插件各自回默认值。"""

    def get_property(self, _name):
        return None

    def set_property(self, _n, _v):
        pass


# 名字、模块路径、过程名、build_dialog 的调用形状
#   'st'   → build_dialog(image, drawable, st0)
#   'proc' → build_dialog(procedure, config, image, drawable)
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
    ("clarity-dehaze", "plugin/clarity-dehaze/clarity-dehaze.py",
     "lb-plugin-clarity-dehaze", "proc"),
    ("lens-correction", "plugin/lens-correction/lens-correction.py",
     "lb-plugin-lens-correction", "proc"),
    ("split-tone", "plugin/split-tone/split-tone.py",
     "lb-plugin-split-tone", "proc"),
]


def build(mod, shape, img, lay, compact):
    if shape == "st":
        st0 = mod.state_from_args(Cfg())
        return mod.build_dialog(img, lay, st0, compact=compact)
    return mod.build_dialog(None, Cfg(), img, lay, compact=compact)


print("[1] 命名约定")
report("后缀是 -nopreview", NPV.NP_SUFFIX == '-nopreview', NPV.NP_SUFFIX)
_n = NPV.variants('lb-plugin-x')
report("一个名字出两个", len(_n) == 2 and _n[1] == 'lb-plugin-x-nopreview', _n)
report("is_nopreview 只认后缀",
       NPV.is_nopreview('lb-plugin-x-nopreview') and
       not NPV.is_nopreview('lb-plugin-x'))
report("base 能还原", NPV.base('lb-plugin-x-nopreview') == 'lb-plugin-x')

print("\n[2] 八个插件的紧凑版与完整版")
for name, rel, proc, shape in PLUGINS:
    print("\n  -- %s" % name, flush=True)
    mod = load("np_" + name.replace('-', '_'), rel)
    img, lay = make_image()
    before = pixels(lay)

    dlg, ctx = build(mod, shape, img, lay, compact=True)
    dlg.show_all()
    pump()
    report("%s 标记为紧凑版" % name, ctx.get('compact') is True)
    report("%s 没有预览画布" % name, ctx.get('parea') is None)
    # 紧凑版没有缩略图，改让主画布实时：打开对话框就该在原层上方多一条副本
    live_lay = [l for l in img.get_layers()
                if l.get_name() == LC.LIVE_LAYER_NAME]
    report("%s 紧凑版插了实时副本" % name, len(live_lay) == 1,
           "%d 层" % len(img.get_layers()))
    layers0 = len(img.get_layers())
    try:
        ctx['refresh']()
    except Exception as exc:
        report("%s 紧凑版 refresh 不报错" % name, False, exc)
    else:
        report("%s 紧凑版 refresh 不报错" % name, True)
    report("%s refresh 后仍无预览画布" % name, ctx.get('parea') is None)
    report("%s refresh 不再加层" % name, len(img.get_layers()) == layers0,
           len(img.get_layers()))
    report("%s 原图层不加滤镜" % name,
           len(lay.get_filters()) == 0, len(lay.get_filters()))
    report("%s 紧凑版不碰像素" % name, pixels(lay) == before)
    w_np = dlg.get_preferred_width()[1]
    LC.end(ctx.get('live'))     # 真流程里由 show_dialog 的 finally 负责
    report("%s 关掉后副本层消失" % name, len(img.get_layers()) == 1,
           len(img.get_layers()))
    dlg.destroy()
    pump(2)

    # 关掉之后再开完整版：同一个图层上能建出带预览的那一份
    dlg2, ctx2 = build(mod, shape, img, lay, compact=False)
    dlg2.show_all()
    pump()
    report("%s 完整版仍有预览画布" % name, ctx2.get('parea') is not None)
    report("%s 完整版标记不是紧凑" % name, not ctx2.get('compact'))
    w_full = dlg2.get_preferred_width()[1]
    report("%s 紧凑版更窄" % name, w_np < w_full, "%d < %d" % (w_np, w_full))
    dlg2.destroy()
    pump(2)
    report("%s 两个版本都关干净" % name,
           len(img.get_layers()) == 1 and pixels(lay) == before,
           len(img.get_layers()))
    img.delete()

print("\n[3] PDB 里的两个入口（装了插件才有）")
pdb = Gimp.get_pdb()
missing = []
for _name, _rel, proc, _shape in PLUGINS:
    for want in NPV.variants(proc):
        if pdb.lookup_procedure(want) is None:
            missing.append(want)
if missing:
    print("  note  未安装（跳过菜单名核对）：%s" % ", ".join(missing[:3]))
else:
    report("八个插件都注册了两遍", True, "%d 个过程" % (len(PLUGINS) * 2))
    for _name, _rel, proc, _shape in PLUGINS:
        p = pdb.lookup_procedure(proc + NPV.NP_SUFFIX)
        label = p.get_menu_label() if p is not None else ""
        # 中文界面下菜单名是「— 无预览」，英文环境是 "— No Preview"，两者都算
        report("%s 的菜单名带 No Preview" % _name,
               ("No Preview" in (label or "")) or ("无预览" in (label or "")),
               label)

print("\n%s  OK  %d assertions" % ("PASS" if not FAIL else "FAIL", PASS))
if FAIL:
    print("失败项：")
    for f in FAIL:
        print("  -", f)
    raise SystemExit(1)
