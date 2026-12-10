# -*- coding: utf-8 -*-
"""验「色相 / 饱和度」的新界面：真在 GIMP 里建出对话框，改滑块、切色环。

    "D:/fastsoftware/GIMP 3/bin/gimp-console-3.2.exe" -i -c -d -f \
        --batch-interpreter=python-fu-eval \
        -b "exec(open(r'<repo>/tools/check_hue_saturation_ui.py').read())" --quit

验六件事：
  1 过程注册上了，菜单挂在 SuperMrWang/Color
  2 二十一个值全零 = 结果逐字节等于原图（「什么都没改就不许动像素」）
  3 红组转色相之后红区变了、中性灰没变（无彩像素不参与色相偏移）
  4 滑块 → 数值框、数值框 → 滑块，两边同步且不会互相打架
  5 状态串往返一致（format → parse → format），非交互模式不会丢值
  6 色相环的取样和实际算子同源：红组加 20 度环上就偏橙，蓝组降饱和就发灰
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
sys.path.insert(0, os.path.join(ROOT, "plugin", "hue-saturation"))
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
    p = os.path.join(ROOT, "plugin", "hue-saturation", "hue-saturation.py")
    spec = importlib.util.spec_from_file_location("lb_hue_sat", p)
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

    print("\n2 全部归零 = 原图")
    cfg = Cfg()
    dlg, ctx = mod.build_dialog(None, cfg, img, layer)
    dlg.show_all()
    st = ctx['state']
    ok("初始全零", mod.is_identity(st))
    w, h, out = bake_rgba(img, layer, st, 300)
    w2, h2, plain = plain_rgba(img, layer, 300)
    ok("预览尺寸一致", (w, h) == (w2, h2))
    diff = sum(1 for a, b in zip(bytes(out), bytes(plain)) if a != b)
    ok("全零逐字节等于原图", diff == 0, "%d 字节不同" % diff)

    print("\n3 红组转色相：苹果变、灰背景不变")
    st['red']['hue'] = 60.0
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
    ok("苹果被改动", dr > 8.0, "Δ=%.1f" % dr)
    # 照片里的「灰墙」不是严格中性（三通道差 1~2），算子只在 s<1e-5 时跳过
    # 色相，所以这点轻微色偏会被旋转放大出半个色阶。判据放到 2.5。
    ok("灰背景基本没被染色", dg < 2.5, "Δ=%.1f" % dg)

    print("\n4 滑块与数值框双向同步（先切到红组）")
    ctx['cur']['key'] = 'red'
    ctx['show_group']()
    ctx['set_val']('saturation', 35, src=ctx['scales']['saturation'])
    ok("滑块动 → 数值框跟",
       abs(ctx['nums']['saturation'].get_value() - 35) < 1e-6,
       "%s" % ctx['nums']['saturation'].get_value())
    ok("值写进了状态", abs(st['red']['saturation'] - 35) < 1e-6)
    ctx['set_val']('saturation', -20, src=ctx['nums']['saturation'])
    ok("数值框动 → 滑块跟",
       abs(ctx['scales']['saturation'].get_value() + 20) < 1e-6,
       "%s" % ctx['scales']['saturation'].get_value())

    print("\n5 色相跨度是 ±180，别的滑到头也只有 ±100")
    ctx['set_val']('hue', 400, src=ctx['scales']['hue'])
    ok("色相被夹到 180", abs(st['red']['hue'] - 180) < 1e-6,
       "%s" % st['red']['hue'])
    ctx['set_val']('lightness', 400, src=ctx['scales']['lightness'])
    ok("明度被夹到 100", abs(st['red']['lightness'] - 100) < 1e-6,
       "%s" % st['red']['lightness'])
    ctx['set_val']('lightness', 0, src=ctx['scales']['lightness'])
    ctx['set_val']('hue', 60, src=ctx['scales']['hue'])

    print("\n6 切组只换显示，不动别的组")
    ctx['cur']['key'] = 'blue'
    ctx['show_group']()
    ok("切到蓝组后滑块归零", abs(ctx['scales']['hue'].get_value()) < 1e-6)
    ok("红组的值还在", abs(st['red']['hue'] - 60) < 1e-6)
    ok("蓝组的滑块读到的是蓝组自己的值",
       abs(ctx['scales']['saturation'].get_value()) < 1e-6)

    print("\n7 范围三角：边界写进状态、命中、往返")
    ctx['cur']['key'] = 'red'
    ctx['show_group']()
    ctx['set_edge']('in_l', 8.0)
    ok("内左边界写进状态", abs(st['red']['in_l'] - 8.0) < 1e-6,
       "%s" % st['red']['in_l'])
    # 红组中心 0°，内左 8° → x = (360-8)/360
    x8 = mod.ROW_W * ((360.0 - 8.0) % 360.0) / 360.0
    ok("点得中内左三角", ctx['hit_edge'](x8) == 'in_l',
       str(ctx['hit_edge'](x8)))
    ok("串里带上了边界", '8 15 45 45' in mod.format_state(st),
       mod.format_state(st))
    ok("往返后边界还在",
       abs(mod.parse_state(mod.format_state(st))['red']['in_l'] - 8.0) < 1e-6)
    ok("默认边界就是 15/45",
       mod.RANGE_DEFAULT == {'in_l': 15.0, 'in_r': 15.0,
                             'out_l': 45.0, 'out_r': 45.0})
    # 直接拖：外右拉到 70 度，内右再往右拖不能越过它
    ctx['drag']['edge'] = 'out_r'
    ctx['apply_edge'](mod.ROW_W * 70.0 / 360.0)
    ok("拖外右到 70 度", abs(st['red']['out_r'] - 70.0) < 0.6,
       "%s" % st['red']['out_r'])
    ctx['drag']['edge'] = 'in_r'
    ctx['apply_edge'](mod.ROW_W * 120.0 / 360.0)
    ok("内右不能越过外右", abs(st['red']['in_r'] - 70.0) < 0.6,
       "%s" % st['red']['in_r'])
    ctx['drag']['edge'] = None
    st['red'].update({'in_l': 15.0, 'in_r': 15.0, 'out_l': 45.0, 'out_r': 45.0})

    print("\n8 状态串往返")
    text = mod.format_state(st)
    again = mod.parse_state(text)
    ok("往返后串一致", mod.format_state(again) == text, text)
    ok("往返后值一致",
       abs(again['red']['hue'] - 60) < 1e-6 and
       abs(again['red']['saturation'] + 20) < 1e-6 and
       abs(again['blue']['hue']) < 1e-6)
    ok("全零判得出来", mod.is_identity(mod.blank_state()))
    ok("有一个非零就不算全零", not mod.is_identity(st))

    print("\n9 色相带取样与算子同源")
    st['red']['hue'] = 20.0
    r, g, b = mod._band_pixel(0.0, st)
    ok("红组 +20 度 → 带上 0 度偏橙（绿通道抬起来）", g > 0.30,
       "rgb=(%.2f,%.2f,%.2f)" % (r, g, b))
    st['blue']['saturation'] = -55.0
    r, g, b = mod._band_pixel(240.0, st)
    ok("蓝组 −55 → 带上 240 度发灰（三通道拉近）",
       max(r, g, b) - min(r, g, b) < 0.45,
       "rgb=(%.2f,%.2f,%.2f)" % (r, g, b))
    st['blue']['saturation'] = 0.0
    st['red']['hue'] = 0.0
    r, g, b = mod._band_pixel(240.0, st)
    ok("归零后带上回到饱和的蓝", b - max(r, g) > 0.5,
       "rgb=(%.2f,%.2f,%.2f)" % (r, g, b))
    # 权重是「内平台 + 外羽化」，不归一化：0 度红组满，30 度红 0.5 / 黄 1
    st['red'].update({'in_l': 15.0, 'in_r': 15.0, 'out_l': 45.0, 'out_r': 45.0})
    wv = mod._hue_weights(0.0, st)
    ok("0 度红组满权重", abs(wv[0] - 1.0) < 1e-6,
       str([round(v, 2) for v in wv]))
    wv = mod._hue_weights(30.0, st)
    ok("30 度：红黄各羽化到 0.5（15/45 的默认边界正好在中点相接）",
       abs(wv[0] - 0.5) < 1e-6 and abs(wv[1] - 0.5) < 1e-6,
       str([round(v, 2) for v in wv]))
    wv = mod._hue_weights(60.0, st)
    ok("60 度红组已出外沿", abs(wv[0]) < 1e-6,
       str([round(v, 2) for v in wv]))

    print("\n10 七格命中")
    ok("点第一格 = 全图", mod._chip_hit(20, 20) == 0)
    ok("点最后一格 = 洋红",
       mod._chip_hit(mod.ROW_W - 12, mod.CHIP_H // 2) == 6)
    ok("点空隙不算", mod._chip_hit(mod.ROW_W - 2, 0) is None)

    print("\n11 应用成实时滤镜 + 重开读回")
    dlg.destroy()
    st['red']['hue'] = 40.0
    st['red']['in_l'] = 8.0
    st['blue']['saturation'] = -30.0
    filt = mod.apply_state(layer, st, mod.OUTPUT_FILTER)
    ok("滤镜挂上了", mod.find_filter(layer) is not None and filt is not None)
    back = mod.load_state(layer)
    ok("二十一个值读得回来",
       back is not None and abs(back['red']['hue'] - 40) < 1e-6
       and abs(back['blue']['saturation'] + 30) < 1e-6
       and abs(back['green']['hue']) < 1e-6)
    ok("四个边界也读得回来",
       back is not None and abs(back['red']['in_l'] - 8.0) < 1e-6
       and abs(back['red']['out_r'] - 45.0) < 1e-6,
       back and (back['red']['in_l'], back['red']['out_r']))

    # 重开对话框：滑块初值应该来自图层上那份滤镜，不是 0
    dlg2, ctx2 = mod.build_dialog(None, Cfg(), img, layer)
    dlg2.show_all()
    ok("重开时停在全图", ctx2['cur']['key'] == mod.MASTER)
    ctx2['cur']['key'] = 'red'
    ctx2['show_group']()
    ok("重开时滑块带回首值",
       abs(ctx2['scales']['hue'].get_value() - 40) < 1e-6,
       "%s" % ctx2['scales']['hue'].get_value())
    dlg2.destroy()

    print("\n12 菜单路径与参数串")
    paths = proc.get_menu_paths() or []
    ok("挂在 Color 下", any('Color' in p for p in paths), str(paths))

    cfg3 = mod.find_filter(layer).get_config()
    txt = ('m 0 0 0|red 10 0 0 8 20 50 45|yellow 0 0 0 15 15 45 45|'
           'green 0 0 0 15 15 45 45|cyan 0 0 0 15 15 45 45|'
           'blue 0 -50 0 15 15 45 45|magenta 0 0 0 15 15 45 45')
    mod.write_state(cfg3, mod.parse_state(txt))
    ok("参数串写得进 config（含边界）",
       abs(float(cfg3.get_property('red_hue')) - 10) < 1e-6
       and abs(float(cfg3.get_property('blue_saturation')) + 0.5) < 1e-6
       and abs(float(cfg3.get_property('red_in_l')) - 8) < 1e-6
       and abs(float(cfg3.get_property('red_out_l')) - 50) < 1e-6,
       "red_hue=%s blue_sat=%s in_l=%s out_l=%s" % (
           cfg3.get_property('red_hue'),
           cfg3.get_property('blue_saturation'),
           cfg3.get_property('red_in_l'),
           cfg3.get_property('red_out_l')))

    # 老串（只有 o + 三个值）还要能读：换算成「内 0 / 外 60×(1+o/100)」
    old = mod.parse_state('o 40|m 0 0 0|red 10 0 0|blue 0 -50 0')
    ok("老串的过渡换算成外沿",
       abs(old['red']['out_l'] - 84.0) < 1e-6
       and abs(old['red']['in_l']) < 1e-6,
       "in_l=%s out_l=%s" % (old['red']['in_l'], old['red']['out_l']))
    ok("新串不再输出老字段",
       not mod.format_state(mod.parse_state(txt)).startswith('o '),
       mod.format_state(mod.parse_state(txt))[:24])

    return report()


def report():
    print("\n%s  %d 条通过" % ("全部通过" if not FAIL else "失败 %d 条" % len(FAIL),
                              OK))
    for f in FAIL:
        print("  -", f)
    return 0 if not FAIL else 1


if __name__ == '__main__':
    main()
