# -*- coding: utf-8 -*-
"""验「吸管牵引」那一行：真在 GIMP 里建出对话框，点一下「加入」。

    "D:/fastsoftware/GIMP 3/bin/gimp-console-3.2.exe" -i -c -d -f \
        --batch-interpreter=python-fu-eval \
        -b "exec(open(r'<repo>/tools/check_lch_pull_ui.py').read())" --quit

验四件事：
  1 这个空间才长出牵引行，其它三个空间没有（不能污染原有对话框）
  2 点「加入」之后三条曲线**同时**变了，且都过同一个色相
  3 中心色相的偏移量跟填的数值对得上（ΔL / ΔC% / Δh）
  4 点「清除」回到三条全平
"""
import os
import sys

import gi
gi.require_version('Gimp', '3.0')
gi.require_version('Gtk', '3.0')
from gi.repository import Gimp, Gio, Gtk

ROOT = os.environ.get("LB_REPO") or \
    r"C:\Users\Administrator\WorkBuddy\2026-11-10-21-12-59\SuperMrWang"
sys.path.insert(0, os.path.join(ROOT, "plugin", "_shared"))
sys.path.insert(0, os.path.join(ROOT, "plugin", "curves"))
import curve_math as CM          # noqa: E402
FAIL = []
OK = 0


def ok(name, cond, detail=""):
    global OK
    if cond:
        OK += 1
        print("  pass  %s" % name)
    else:
        FAIL.append("%s  %s" % (name, detail))
        print("  FAIL  %s   %s" % (name, detail))


def load_mod():
    import importlib.util
    p = os.path.join(ROOT, "plugin", "curves", "curves.py")
    spec = importlib.util.spec_from_file_location("lb_curves_pull", p)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class Cfg(object):
    def __init__(self):
        self.out = "filter"

    def get_property(self, n):
        return "" if n == "curves" else self.out

    def set_property(self, _n, _v):
        pass


def at_hue(pts, hue):
    """在控制点里取最接近某个色相的那一点（点距 15°）。"""
    i = min(range(len(pts)), key=lambda k: abs(pts[k][0] * 360.0 - hue))
    return pts[i]


def main():
    mod = load_mod()
    card = os.path.join(ROOT, "tools", "_testcard.png")
    img = Gimp.Image.new(960, 640, Gimp.ImageBaseType.RGB)
    layer = Gimp.file_load_layer(Gimp.RunMode.NONINTERACTIVE, img,
                                 Gio.File.new_for_path(card))
    img.insert_layer(layer, None, 0)

    print("\n1 牵引行只在 lchpull 出现")
    dlg, ctx = mod.build_dialog(None, Cfg(), img, layer, mod.PULL_SPACE)
    dlg.show_all()
    pull = ctx.get('pull') or {}
    ok("lchpull 有牵引控件", pull.get('add') is not None and pull.get('clear') is not None)
    ok("牵引行已显示", pull.get('box') is not None and pull['box'].get_visible())
    dlg.destroy()

    dlg2, ctx2 = mod.build_dialog(None, Cfg(), img, layer, "lab")
    dlg2.show_all()
    ok("lab 空间没有牵引行", not ctx2.get('pull', {}).get('add'))
    dlg2.destroy()

    print("\n2/3 点「加入」写进三条曲线")
    dlg, ctx = mod.build_dialog(None, Cfg(), img, layer, mod.PULL_SPACE)
    dlg.show_all()
    pull, state = ctx['pull'], ctx['state']

    flat = {k: [(x, y) for x, y in state[k]] for k in ('L', 'C', 'h')}
    pull['spins']['dL'].set_value(-12)
    pull['spins']['dC'].set_value(25)
    pull['spins']['dh'].set_value(-18)
    pull['spins']['sigma'].set_value(20)
    h0 = pull['h0']
    pull['add'].emit('clicked')

    centre = {}
    for k in ('L', 'C', 'h'):
        centre[k] = at_hue(state[k], h0)
        moved = any(abs(y - 0.5) > 1e-6 for _x, y in state[k])
        ok("%s 曲线被写了" % k, moved, "仍是水平中线")
        ok("%s 曲线点数合理" % k, 2 < len(state[k]) <= 32, "%d 点" % len(state[k]))

    d_l = (centre['L'][1] - 0.5) * 100.0
    d_c = ((centre['C'][1] - 0.5) * 1.6) * 100.0
    d_h = (centre['h'][1] - 0.5) * 360.0
    print("  中心 %.0f°：ΔL %.2f  ΔC %.1f%%  Δh %.2f°" % (h0, d_l, d_c, d_h))
    # 控制点是 15° 一格，中心不一定正好落在 h0 上，留一格误差
    ok("ΔL 对得上（±4）", abs(d_l + 12) <= 4.0, "%.2f" % d_l)
    ok("ΔC 对得上（±8%%）", abs(d_c - 25) <= 8.0, "%.1f" % d_c)
    ok("Δh 对得上（±4°）", abs(d_h + 18) <= 4.0, "%.2f" % d_h)

    ok("三条都在写，不只是 L",
       any(abs(y - 0.5) > 1e-6 for _x, y in state['C']) and
       any(abs(y - 0.5) > 1e-6 for _x, y in state['h']))

    print("\n4 点「清除」回到全平")
    pull['clear'].emit('clicked')
    for k in ('L', 'C', 'h'):
        flat_now = all(abs(y - 0.5) < 1e-9 for _x, y in state[k])
        ok("%s 回到 0.5" % k, flat_now)
    ok("flat 对照组本身是平的",
       all(abs(y - 0.5) < 1e-9 for k in flat for _x, y in flat[k]))
    dlg.destroy()

    print("\n5 门槛行（彩度区间 × 明度区间）")
    dlg, ctx = mod.build_dialog(None, Cfg(), img, layer, mod.PULL_SPACE)
    dlg.show_all()
    pull = ctx['pull']
    ok("lchpull 有门槛行", pull.get('limit_box') is not None
       and pull['limit_box'].get_visible())
    ok("六个数值框都在", len(pull['limit_spins']) == 6,
       "%d 个" % len(pull['limit_spins']))
    ok("默认值 == LIMIT_DEFAULT",
       all(abs(pull['limit'][k] - v) < 1e-9
           for k, v in CM.LIMIT_DEFAULT.items()), str(pull['limit']))

    pull['limit_spins']['chroma-low'].set_value(40)
    pull['limit_spins']['light-low'].set_value(62)
    ok("改数值框 → 状态跟着变",
       abs(pull['limit']['chroma-low'] - 40) < 1e-9
       and abs(pull['limit']['light-low'] - 62) < 1e-9, str(pull['limit']))
    ok("串里带上了新值",
       CM.parse_limit(CM.format_limit(pull['limit'])) == pull['limit'],
       CM.format_limit(pull['limit']))
    ok("曲线串里不含门槛（两件事分开存）", 'c 40' not in ctx['text']())

    # 真挂到图层上：这一步同时验证算子认识这六个属性——属性名写错的话
    # set_property 会抛异常，而不是安安静静地不生效
    pull['add'].emit('clicked')
    op = CM.SPACES[mod.PULL_SPACE]['op']
    mod.apply_curves(layer, op, ctx['text'](), mod.OUTPUT_FILTER,
                     limit=ctx['limit']())
    back = mod.load_limit(layer, op)
    ok("门槛写进滤镜又读回来（算子认这六个属性）",
       abs(back['chroma-low'] - 40) < 1e-6
       and abs(back['light-low'] - 62) < 1e-6, str(back))
    filt = mod.find_filter(layer, op)
    ok("滤镜已挂上", filt is not None)
    if filt is not None:
        try:
            layer.remove_filter(filt)
        except Exception:
            pass
    dlg.destroy()

    img.delete()

    print("\n%d 通过 / %d 失败" % (OK, len(FAIL)))
    if FAIL:
        for f in FAIL:
            print("  × " + f)
        raise SystemExit(1)


main()
