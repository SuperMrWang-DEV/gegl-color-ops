# -*- coding: utf-8 -*-
"""验「HSL 八段色相」的新界面：真在 GIMP 里建出对话框，改滑块、切色相段。

    "D:/fastsoftware/GIMP 3/bin/gimp-console-3.2.exe" -i -c -d -f \
        --batch-interpreter=python-fu-eval \
        -b "exec(open(r'<repo>/tools/check_hsl_bands_ui.py').read())" --quit

验这些事：
  1 过程注册上了，菜单挂在 SuperMrWang/Color/Hue/HSL 8 Bands
  2 二十四个值全零 = 结果逐字节等于原图
  3 红段转色相之后红区变了、中性灰没变
  4 滑块 → 数值框、数值框 → 滑块，两边同步且不会互相打架
  5 三个通道都夹在 ±100，全局羽化 0…50、饱和度下限 0…100
  6 切段只换显示，不动别的段
  7 色相带取样与算子同源：真像素上 apply_hsv 与烘焙结果对拍
  8 八格命中
  9 应用成实时滤镜 + 重开读回（含全局两个值）
 10 重置这段 / 全部重置
 11 状态串往返、钳位、恒等判断
 12 参数串写进 config，属性名与量程对得上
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
sys.path.insert(0, os.path.join(ROOT, "plugin", "hsl-bands"))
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
    p = os.path.join(ROOT, "plugin", "hsl-bands", "hsl-bands.py")
    spec = importlib.util.spec_from_file_location("lb_hsl_bands", p)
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
    """把当前状态烘到副本上再读像素。"""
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


def find_saturated(rgba, w, h, min_chroma=120):
    """找一块高饱和的红色像素（苹果），给算子对拍用。"""
    best, best_i = -1, None
    for y in range(int(h * 0.20), int(h * 0.65), 2):
        for x in range(int(w * 0.65), int(w * 0.95), 2):
            i = (y * w + x) * 4
            r, g, b = rgba[i], rgba[i + 1], rgba[i + 2]
            chroma = max(r, g, b) - min(r, g, b)
            if r >= g and r >= b and chroma > best:
                best, best_i = chroma, i
    return best_i if best >= min_chroma else None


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
    ok("实时副本已挂上", ctx['live'] is not None
       and ctx['live'].get('layer') is not None)
    w, h, out = bake_rgba(img, layer, st, 300)
    w2, h2, plain = plain_rgba(img, layer, 300)
    ok("预览尺寸一致", (w, h) == (w2, h2))
    diff = sum(1 for a, b in zip(bytes(out), bytes(plain)) if a != b)
    ok("全零逐字节等于原图", diff == 0, "%d 字节不同" % diff)

    print("\n3 红段转色相：苹果变、灰背景不变")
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
    ok("灰背景基本没被染色", dg < 2.5, "Δ=%.1f" % dg)

    print("\n4 滑块与数值框双向同步（先切到红段）")
    ctx['cur']['key'] = 'red'
    ctx['show_band']()
    ctx['set_val']('sat', 35, src=ctx['scales']['sat'])
    ok("滑块动 → 数值框跟",
       abs(ctx['nums']['sat'].get_value() - 35) < 1e-6,
       "%s" % ctx['nums']['sat'].get_value())
    ok("值写进了状态", abs(st['red']['sat'] - 35) < 1e-6)
    ctx['set_val']('sat', -20, src=ctx['nums']['sat'])
    ok("数值框动 → 滑块跟",
       abs(ctx['scales']['sat'].get_value() + 20) < 1e-6,
       "%s" % ctx['scales']['sat'].get_value())
    ok("状态跟着数值框走", abs(st['red']['sat'] + 20) < 1e-6)

    print("\n5 量程：三个通道 ±100，羽化 0…50，饱和度下限 0…100")
    ctx['set_val']('hue', 400, src=ctx['scales']['hue'])
    ok("色相被夹到 100", abs(st['red']['hue'] - 100) < 1e-6,
       "%s" % st['red']['hue'])
    ctx['set_val']('lum', -400, src=ctx['nums']['lum'])
    ok("明度被夹到 −100", abs(st['red']['lum'] + 100) < 1e-6,
       "%s" % st['red']['lum'])
    ctx['set_val']('lum', 0, src=ctx['nums']['lum'])
    ctx['set_val']('hue', 60, src=ctx['scales']['hue'])

    ctx['set_global']('hue_feather', 80, src=ctx['gscales']['hue_feather'])
    ok("羽化被夹到 50", abs(st['hue_feather'] - 50) < 1e-6,
       "%s" % st['hue_feather'])
    ok("羽化数值框跟到 50",
       abs(ctx['gnums']['hue_feather'].get_value() - 50) < 1e-6,
       "%s" % ctx['gnums']['hue_feather'].get_value())
    ctx['set_global']('hue_feather', -5, src=ctx['gnums']['hue_feather'])
    ok("羽化下限 0", abs(st['hue_feather']) < 1e-6,
       "%s" % st['hue_feather'])
    ok("羽化滑块跟到 0",
       abs(ctx['gscales']['hue_feather'].get_value()) < 1e-6,
       "%s" % ctx['gscales']['hue_feather'].get_value())
    ctx['set_global']('saturation_min', 250, src=ctx['gscales']['saturation_min'])
    ok("饱和度下限被夹到 100", abs(st['saturation_min'] - 100) < 1e-6,
       "%s" % st['saturation_min'])
    ctx['set_global']('hue_feather', 12)
    ctx['set_global']('saturation_min', 0)

    print("\n6 切段只换显示，不动别的段")
    ctx['cur']['key'] = 'blue'
    ctx['show_band']()
    ok("切到蓝段后滑块归零", abs(ctx['scales']['hue'].get_value()) < 1e-6)
    ok("红段的值还在", abs(st['red']['hue'] - 60) < 1e-6
       and abs(st['red']['sat'] + 20) < 1e-6)
    ok("蓝段的滑块读到的是蓝段自己的值",
       abs(ctx['scales']['sat'].get_value()) < 1e-6)
    ctx['set_val']('lum', 25, src=ctx['scales']['lum'])
    ok("蓝段明度写进蓝段", abs(st['blue']['lum'] - 25) < 1e-6)
    ctx['cur']['key'] = 'red'
    ctx['show_band']()
    ok("切回红段显示红段的值",
       abs(ctx['scales']['hue'].get_value() - 60) < 1e-6
       and abs(ctx['scales']['sat'].get_value() + 20) < 1e-6)
    ok("蓝段的值没被红段覆盖", abs(st['blue']['lum'] - 25) < 1e-6)

    print("\n7 色相带取样与算子同源")
    # 权重：默认羽化 12（0.12）时，橙段中心红段还有羽化尾巴
    odeg = mod.BAND_CENTRE['orange'] * 360.0
    wv = mod.band_weights(odeg, st)
    ok("橙段中心橙段满权重",
       abs(wv[mod.BAND_KEYS.index('orange')] - 1.0) < 1e-6,
       str([round(v, 2) for v in wv]))
    ok("羽化 12 时邻段（红）有尾巴",
       wv[mod.BAND_KEYS.index('red')] > 0.5,
       "red=%.3f" % wv[mod.BAND_KEYS.index('red')])
    st0 = mod.blank_state()
    st0['hue_feather'] = 0.0
    wv0 = mod.band_weights(odeg, st0)
    ok("羽化 0 时邻段尾巴消失",
       wv0[mod.BAND_KEYS.index('red')] < 1e-9,
       "red=%.3f" % wv0[mod.BAND_KEYS.index('red')])
    ok("0 度红段满权重", abs(mod.band_weights(0.0, st0)[0] - 1.0) < 1e-6)

    # 预览带：红段 +60 色相，0 度那一段偏橙（绿通道抬起来）
    sp = mod.blank_state()
    sp['hue_feather'] = 0.0
    sp['red']['hue'] = 60.0
    r, g, b = mod._band_pixel(0.0, sp)
    ok("红段 +60 → 带上 0 度偏橙（绿通道抬起）", g > 0.30,
       "rgb=(%.2f,%.2f,%.2f)" % (r, g, b))
    sp = mod.blank_state()
    sp['hue_feather'] = 0.0
    sp['blue']['sat'] = -100.0
    r, g, b = mod._band_pixel(240.0, sp)
    ok("蓝段 −100 饱和 → 带上 240 度三通道拉平（HSV 降饱和到白）",
       max(r, g, b) - min(r, g, b) < 0.05 and min(r, g, b) > 0.95,
       "rgb=(%.2f,%.2f,%.2f)" % (r, g, b))
    sp = mod.blank_state()
    sp['hue_feather'] = 0.0
    sp['blue']['lum'] = -100.0
    r, g, b = mod._band_pixel(240.0, sp)
    ok("蓝段 −100 明度 → 带上 240 度的 v 降到 0.5",
       abs(b - 0.5) < 0.02 and r < 0.02,
       "rgb=(%.2f,%.2f,%.2f)" % (r, g, b))
    # 默认羽化下邻段（紫）有尾巴：−100 饱和后还留一点点原色
    sp = mod.blank_state()
    sp['blue']['sat'] = -100.0
    r, g, b = mod._band_pixel(240.0, sp)
    ok("羽化 12 时紫段尾巴把蓝段的饱和度拉回一点",
       b > 0.95 and max(r, g, b) - min(r, g, b) > 0.5,
       "rgb=(%.3f,%.3f,%.3f)" % (r, g, b))
    r, g, b = mod._band_pixel(240.0, mod.blank_state())
    ok("归零后带上回到纯蓝", b - max(r, g) > 0.9,
       "rgb=(%.2f,%.2f,%.2f)" % (r, g, b))

    # 真像素对拍：烘焙结果 vs Python apply_hsv（同一份状态）
    idx = find_saturated(plain, w, h)
    ok("色卡里找得到高饱和红像素", idx is not None)
    if idx is not None:
        w3, h3, cur = bake_rgba(img, layer, st, 300)
        ok("对拍用烘焙尺寸一致", (w3, h3) == (w, h))
        src = (plain[idx] / 255.0, plain[idx + 1] / 255.0,
               plain[idx + 2] / 255.0)
        got = (cur[idx] / 255.0, cur[idx + 1] / 255.0,
               cur[idx + 2] / 255.0)
        # 当前状态：红段色相 60、饱和 −20；蓝段明度 25；羽化 12
        pred = mod.apply_hsv(src, st)
        err = max(abs(a - b) for a, b in zip(got, pred)) * 255.0
        ok("真像素：Python 公式与算子烘焙结果对拍（≤3 码）", err <= 3.0,
           "err=%.2f 码  src=(%.0f,%.0f,%.0f) got=(%.0f,%.0f,%.0f) "
           "pred=(%.0f,%.0f,%.0f)"
           % (err, src[0] * 255, src[1] * 255, src[2] * 255,
              got[0] * 255, got[1] * 255, got[2] * 255,
              pred[0] * 255, pred[1] * 255, pred[2] * 255))

    print("\n8 八格命中")
    ok("点第一格 = 红", mod._chip_hit(20, 20) == 0)
    ok("点最后一格 = 洋红",
       mod._chip_hit(mod.ROW_W - 12, mod.CHIP_H // 2) == 7)
    ok("点空隙不算", mod._chip_hit(mod.ROW_W - 2, 0) is None)
    all_hit = True
    for i in range(8):
        cx, cy, cw, chh = mod._chip_rect(i)
        if mod._chip_hit(cx + cw / 2.0, cy + chh / 2.0) != i:
            all_hit = False
    ok("八个色块中心各自命中自己", all_hit)

    print("\n9 应用成实时滤镜 + 重开读回")
    dlg.destroy()
    mod.LC.end(ctx.get('live'))
    ctx['live'] = None
    st = mod.blank_state()
    st['red']['hue'] = 40.0
    st['orange']['sat'] = -30.0
    st['blue']['lum'] = 20.0
    st['hue_feather'] = 20.0
    st['saturation_min'] = 15.0
    filt = mod.apply_state(layer, st, mod.OUTPUT_FILTER)
    ok("滤镜挂上了", mod.find_filter(layer) is not None and filt is not None)
    back = mod.load_state(layer)
    ok("调整值读得回来",
       back is not None and abs(back['red']['hue'] - 40) < 1e-6
       and abs(back['orange']['sat'] + 30) < 1e-6
       and abs(back['blue']['lum'] - 20) < 1e-6
       and abs(back['green']['hue']) < 1e-6,
       back and (back['red']['hue'], back['orange']['sat'],
                 back['blue']['lum'], back['green']['hue']))
    ok("全局两个值也读得回来",
       back is not None and abs(back['hue_feather'] - 20) < 1e-6
       and abs(back['saturation_min'] - 15) < 1e-6,
       back and (back['hue_feather'], back['saturation_min']))

    # 重开对话框：滑块初值应该来自图层上那份滤镜，不是 0
    dlg2, ctx2 = mod.build_dialog(None, Cfg(), img, layer)
    dlg2.show_all()
    ok("重开时停在第一段（红）", ctx2['cur']['key'] == 'red')
    ok("重开时滑块带回首值",
       abs(ctx2['scales']['hue'].get_value() - 40) < 1e-6,
       "%s" % ctx2['scales']['hue'].get_value())
    ok("重开时全局滑块带回首值",
       abs(ctx2['gscales']['hue_feather'].get_value() - 20) < 1e-6
       and abs(ctx2['gscales']['saturation_min'].get_value() - 15) < 1e-6,
       "%s / %s" % (ctx2['gscales']['hue_feather'].get_value(),
                    ctx2['gscales']['saturation_min'].get_value()))
    ctx2['cur']['key'] = 'orange'
    ctx2['show_band']()
    ok("橙段读到自己的饱和 −30",
       abs(ctx2['scales']['sat'].get_value() + 30) < 1e-6,
       "%s" % ctx2['scales']['sat'].get_value())
    ctx2['cur']['key'] = 'blue'
    ctx2['show_band']()
    ok("蓝段读到自己的明度 20",
       abs(ctx2['scales']['lum'].get_value() - 20) < 1e-6,
       "%s" % ctx2['scales']['lum'].get_value())

    print("\n10 重置这段 / 全部重置")
    ctx2['cur']['key'] = 'red'
    ctx2['show_band']()
    ctx2['reset_band']()
    ok("重置这段：红段归零",
       all(abs(ctx2['state']['red'][ch]) < 1e-9
           for ch, _n, _u, _s in mod.CHANNELS))
    ok("重置这段：别的段不受影响",
       abs(ctx2['state']['orange']['sat'] + 30) < 1e-6
       and abs(ctx2['state']['blue']['lum'] - 20) < 1e-6)
    ok("重置这段：滑块与数值框同步归零",
       abs(ctx2['scales']['hue'].get_value()) < 1e-6
       and abs(ctx2['nums']['sat'].get_value()) < 1e-6)
    ctx2['reset_all']()
    ok("全部重置：八段全零", mod.is_identity(ctx2['state']))
    ok("全部重置：全局回到 12 / 0",
       abs(ctx2['state']['hue_feather'] - 12) < 1e-6
       and abs(ctx2['state']['saturation_min']) < 1e-6,
       "%s / %s" % (ctx2['state']['hue_feather'],
                    ctx2['state']['saturation_min']))
    ok("全部重置：全局滑块也跟着回",
       abs(ctx2['gscales']['hue_feather'].get_value() - 12) < 1e-6
       and abs(ctx2['gnums']['saturation_min'].get_value()) < 1e-6)
    dlg2.destroy()
    mod.LC.end(ctx2.get('live'))
    ctx2['live'] = None

    print("\n11 状态串往返、钳位、恒等判断")
    st3 = mod.blank_state()
    st3['red']['hue'] = 60.0
    st3['red']['sat'] = -20.0
    st3['blue']['lum'] = 25.0
    st3['hue_feather'] = 18.5
    st3['saturation_min'] = 10.0
    text = mod.format_state(st3)
    again = mod.parse_state(text)
    ok("往返后串一致", mod.format_state(again) == text, text)
    ok("往返后值一致",
       abs(again['red']['hue'] - 60) < 1e-6
       and abs(again['red']['sat'] + 20) < 1e-6
       and abs(again['blue']['lum'] - 25) < 1e-6
       and abs(again['hue_feather'] - 18.5) < 1e-6
       and abs(again['saturation_min'] - 10) < 1e-6)
    ok("串里八段都在",
       all(('%s ' % k) in text for k in mod.BAND_KEYS), text)
    ok("全零判得出来", mod.is_identity(mod.blank_state()))
    ok("有一个非零就不算全零", not mod.is_identity(st3))
    ok("只改全局不算改像素", mod.is_identity(mod.parse_state('f 40 50')))
    clamped = mod.parse_state('f 999 -999|red 500 -500 0|magenta 0 0 300')
    ok("读串时钳位",
       abs(clamped['hue_feather'] - 50) < 1e-6
       and abs(clamped['saturation_min']) < 1e-6
       and abs(clamped['red']['hue'] - 100) < 1e-6
       and abs(clamped['red']['sat'] + 100) < 1e-6
       and abs(clamped['magenta']['lum'] - 100) < 1e-6,
       str(clamped))
    ok("读不懂的段直接跳过",
       mod.is_identity(mod.parse_state('garbage|red x y z|nope 1 2 3')))

    print("\n12 参数串写进 config 的属性名与量程")
    cfg3 = mod.find_filter(layer).get_config()
    txt = ('f 18 10|red 10 0 0|orange 0 -50 0|yellow 0 0 0|green 0 0 0|'
           'cyan 0 0 0|blue 0 0 25|purple 0 0 0|magenta 0 0 0')
    mod.write_state(cfg3, mod.parse_state(txt))
    ok("参数串写得进 config",
       abs(float(cfg3.get_property('red_hue')) - 10) < 1e-6
       and abs(float(cfg3.get_property('orange_sat')) + 50) < 1e-6
       and abs(float(cfg3.get_property('blue_lum')) - 25) < 1e-6
       and abs(float(cfg3.get_property('hue_feather')) - 18) < 1e-6
       and abs(float(cfg3.get_property('saturation_min')) - 10) < 1e-6,
       "red_hue=%s orange_sat=%s blue_lum=%s feather=%s satmin=%s" % (
           cfg3.get_property('red_hue'), cfg3.get_property('orange_sat'),
           cfg3.get_property('blue_lum'), cfg3.get_property('hue_feather'),
           cfg3.get_property('saturation_min')))
    rb = mod.read_state(cfg3)
    ok("write_state → read_state 往返一致",
       abs(rb['red']['hue'] - 10) < 1e-6
       and abs(rb['orange']['sat'] + 50) < 1e-6
       and abs(rb['blue']['lum'] - 25) < 1e-6
       and abs(rb['hue_feather'] - 18) < 1e-6
       and abs(rb['saturation_min'] - 10) < 1e-6)
    ok("state_props 键名齐全（26 个）",
       len(mod.state_props(st3)) == 26
       and 'red_hue' in mod.state_props(st3)
       and 'magenta_lum' in mod.state_props(st3)
       and 'hue_feather' in mod.state_props(st3)
       and 'saturation_min' in mod.state_props(st3),
       len(mod.state_props(st3)))

    print("\n13 菜单路径")
    paths = proc.get_menu_paths() or []
    ok("挂在 Color/Hue/HSL 8 Bands 下",
       any('Color' in p and 'HSL 8 Bands' in p for p in paths), str(paths))

    return report()


def report():
    print("\n%s  %d 条通过" % ("全部通过" if not FAIL else "失败 %d 条" % len(FAIL),
                              OK))
    for f in FAIL:
        print("  -", f)
    return 0 if not FAIL else 1


if __name__ == '__main__':
    main()
