# -*- coding: utf-8 -*-
"""验「可选颜色」的新界面：真在 GIMP 里建出对话框，改滑块、切色带。

    "D:/fastsoftware/GIMP 3/bin/gimp-console-3.2.exe" -i -c -d -f \
        --batch-interpreter=python-fu-eval \
        -b "exec(open(r'<repo>/tools/check_cmyk_primary.py').read())" --quit

验五件事：
  1 过程注册上了，菜单挂在 SuperMrWang/Color
  2 九组全零 = 预览逐字节等于原图（「什么都没改就不许动像素」）
  3 红组加青之后红区变了、绿区没变（九组真的各管一片）
  4 滑块 → 数值框、数值框 → 滑块，两边同步且不会互相打架
  5 状态串往返一致（format → parse → format），非交互模式不会丢值
"""
import os
import sys

import gi
gi.require_version('Gimp', '3.0')
gi.require_version('Gtk', '3.0')
from gi.repository import Gimp, Gio, GLib

ROOT = os.environ.get("LB_REPO") or \
    r"C:\Users\Administrator\WorkBuddy\2026-11-10-21-12-59\SuperMrWang"
sys.path.insert(0, os.path.join(ROOT, "plugin", "_shared"))
sys.path.insert(0, os.path.join(ROOT, "plugin", "cmyk-primary-correction"))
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
    p = os.path.join(ROOT, "plugin", "cmyk-primary-correction",
                     "cmyk-primary-correction.py")
    spec = importlib.util.spec_from_file_location("lb_cmyk_primary", p)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class Cfg(object):
    def __init__(self):
        self.vals = {'params': '', 'output': 'filter'}

    def get_property(self, n):
        return self.vals.get(n, '')

    def set_property(self, n, v):
        self.vals[n] = v


def _fit_local(w, h, edge):
    if w >= h:
        return max(1, edge), max(1, int(round(h * edge / float(w))))
    return max(1, int(round(w * edge / float(h)))), max(1, edge)


def bake_rgba(image, drawable, st, edge):
    """把当前状态烘到副本上再读像素：等价于原来模块里的 preview_rgba。"""
    import mask_io as MI
    pw, ph = _fit_local(drawable.get_width(), drawable.get_height(), edge)
    tmp = None
    image.undo_disable()
    try:
        tmp = drawable.copy()
        image.insert_layer(tmp, None, 0)
        if (tmp.get_width(), tmp.get_height()) != (pw, ph):
            tmp.scale(pw, ph, False)
        filt = Gimp.DrawableFilter.new(tmp, mod.OP, 'check preview')
        mod.write_state(filt.get_config(), st)
        filt.update()
        tmp.append_filter(filt)
        try:
            tmp.merge_filter(filt)
        except Exception:
            pass
        return MI.read_drawable_rgba(tmp, edge, exact=(pw, ph))
    finally:
        if tmp is not None:
            image.remove_layer(tmp)
        image.undo_enable()


def plain_rgba(image, drawable, edge):
    """不挂滤镜、只缩放的同一路径读数：用来对比「全零」是否逐字节相同。"""
    import mask_io as MI
    pw, ph = _fit_local(drawable.get_width(), drawable.get_height(), edge)
    tmp = drawable.copy()
    image.insert_layer(tmp, None, 0)
    try:
        if (tmp.get_width(), tmp.get_height()) != (pw, ph):
            tmp.scale(pw, ph, False)
        return MI.read_drawable_rgba(tmp, edge, exact=(pw, ph))
    finally:
        image.remove_layer(tmp)


def region_mean(rgba, w, h, x0, y0, x1, y1):
    sr = sg = sb = 0
    n = 0
    for y in range(max(0, y0), min(h, y1)):
        base = y * w * 4
        for x in range(max(0, x0), min(w, x1)):
            i = base + x * 4
            sr += rgba[i]
            sg += rgba[i + 1]
            sb += rgba[i + 2]
            n += 1
    n = max(1, n)
    return sr / float(n), sg / float(n), sb / float(n)


def main():
    global mod
    mod = load_mod()

    print("\n1 过程与菜单")
    pdb = Gimp.get_pdb()
    proc = pdb.lookup_procedure(mod.PROC_NAME)
    ok("过程已注册", proc is not None, mod.PROC_NAME)
    if proc is None:
        return report()
    ok("有菜单项", bool(proc.get_menu_label()), "menu label 空")

    card = os.path.join(ROOT, "tools", "_testcard.png")
    img = Gimp.Image.new(960, 640, Gimp.ImageBaseType.RGB)
    layer = Gimp.file_load_layer(Gimp.RunMode.NONINTERACTIVE, img,
                                 Gio.File.new_for_path(card))
    img.insert_layer(layer, None, 0)

    print("\n2 九组全零 = 原图")
    cfg = Cfg()
    dlg, ctx = mod.build_dialog(None, cfg, img, layer)
    dlg.show_all()
    st = ctx['state']
    ok("九组初始全零", mod.is_identity(st))
    w, h, out = bake_rgba(img, layer, st, 300)
    w2, h2, plain = plain_rgba(img, layer, 300)
    ok("预览尺寸一致", (w, h) == (w2, h2))
    diff = sum(1 for a, b in zip(bytes(out), bytes(plain)) if a != b)
    ok("全零逐字节等于原图", diff == 0, "%d 字节不同" % diff)

    print("\n3 红组加青：苹果变、灰背景不变")
    st['reds']['cyan'] = 60.0
    w, h, red = bake_rgba(img, layer, st, 300)
    # 色卡是那张苹果静物：右边是苹果（红），左上是灰背景（中性）
    ax0, ax1 = int(w * 0.70), int(w * 0.93)
    ay0, ay1 = int(h * 0.25), int(h * 0.60)
    gx0, gx1 = int(w * 0.05), int(w * 0.45)
    gy0, gy1 = int(h * 0.05), int(h * 0.40)
    r0 = region_mean(plain, w, h, ax0, ay0, ax1, ay1)
    r1 = region_mean(red, w, h, ax0, ay0, ax1, ay1)
    g0 = region_mean(plain, w, h, gx0, gy0, gx1, gy1)
    g1 = region_mean(red, w, h, gx0, gy0, gx1, gy1)
    dr = sum(abs(a - b) for a, b in zip(r0, r1))
    dg = sum(abs(a - b) for a, b in zip(g0, g1))
    ok("苹果被改动", dr > 3.0, "Δ=%.1f" % dr)
    ok("灰背景没被牵连", dg < 1.5, "Δ=%.1f" % dg)

    print("\n4 滑块与数值框双向同步")
    ctx['set_val']('magenta', 35, src=ctx['scales']['magenta'])
    ok("滑块动 → 数值框跟", abs(ctx['nums']['magenta'].get_value() - 35) < 1e-6,
       "%s" % ctx['nums']['magenta'].get_value())
    ok("值写进了状态", abs(st['reds']['magenta'] - 35) < 1e-6)
    ctx['set_val']('magenta', -20, src=ctx['nums']['magenta'])
    ok("数值框动 → 滑块跟", abs(ctx['scales']['magenta'].get_value() + 20) < 1e-6,
       "%s" % ctx['scales']['magenta'].get_value())

    print("\n5 切组只换显示，不动别的组")
    ctx['cur']['key'] = 'greens'
    ctx['show_group']()
    ok("切到绿组后滑块归零", abs(ctx['scales']['magenta'].get_value()) < 1e-6)
    ok("红组的值还在", abs(st['reds']['magenta'] + 20) < 1e-6)

    print("\n6 状态串往返")
    text = mod.format_state(st)
    again = mod.parse_state(text)
    ok("往返后仍是九组", mod.format_state(again) == text, text)
    ok("往返后绝对值一致",
       abs(again['reds']['cyan'] - 60) < 1e-6 and
       abs(again['reds']['magenta'] + 20) < 1e-6)
    ok("绝对模式解析", mod.parse_state('a 1|reds 1 2 3 4')['absolute'])

    print("\n7 九宫格命中")
    ok("点第一格 = 红", mod._chip_hit(20, 20) == 0)
    ok("点最后一格 = 黑", mod._chip_hit(mod.CHIP_W - 10,
                                        mod.CHIP_H - 10) == 8)
    ok("点空隙不算", mod._chip_hit(0, 0) is None)

    print("\n8 应用成实时滤镜 + 重开读回")
    dlg.destroy()
    st['absolute'] = True
    filt = mod.apply_state(layer, st, mod.OUTPUT_FILTER)
    ok("滤镜挂上了", mod.find_filter(layer) is not None and filt is not None)
    back = mod.load_state(layer)
    ok("36 个值读得回来",
       back is not None and abs(back['reds']['cyan'] - 60) < 1e-6
       and abs(back['reds']['magenta'] + 20) < 1e-6
       and abs(back['greens']['cyan']) < 1e-6)
    ok("绝对模式读得回来", back is not None and back['absolute'] is True)

    # 重开对话框：滑块初值应该来自图层上那份滤镜，不是 0
    dlg2, ctx2 = mod.build_dialog(None, Cfg(), img, layer)
    dlg2.show_all()
    ok("重开时停在红组", ctx2['cur']['key'] == 'reds')
    ok("重开时滑块带回首值",
       abs(ctx2['scales']['cyan'].get_value() - 60) < 1e-6,
       "%s" % ctx2['scales']['cyan'].get_value())
    ok("重开时「绝对」被选中",
       ctx2['state']['absolute'] is True)
    dlg2.destroy()

    print("\n9 菜单路径与非交互入口")
    paths = proc.get_menu_paths() or []
    ok("挂在 Color 下", any('Color' in p for p in paths), str(paths))

    # 非交互那条路（parse_state → apply_state）在上面已经各自验过；
    # 这里只确认参数串本身能过一遍「写进 config 再读回」，
    # 不在 python-eval 里跨进程调 PDB —— 那会另起一个插件进程去等，
    # 卡住的是测试而不是插件。
    cfg3 = mod.find_filter(layer).get_config()
    txt = 'a 1|greens 40 0 0 0'
    mod.write_state(cfg3, mod.parse_state(txt))
    ok("参数串写得进 config",
       abs(float(cfg3.get_property('greens_cyan')) - 40) < 1e-6
       and bool(cfg3.get_property('absolute')) is True)

    return report()


def report():
    print("\n%s  %d 条通过" % ("全部通过" if not FAIL else "失败 %d 条" % len(FAIL),
                              OK))
    for f in FAIL:
        print("  -", f)
    return 0 if not FAIL else 1


if __name__ == '__main__':
    main()
