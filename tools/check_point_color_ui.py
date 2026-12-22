# -*- coding: utf-8 -*-
"""验「点颜色」插件（算子 lb:point-color + 插件 lb-plugin-point-color）。

    "D:/fastsoftware/GIMP 3/bin/gimp-console-3.2.exe" -i -c -d -f \
        --batch-interpreter=python-fu-eval \
        -b "exec(open(r'<repo>/tools/check_point_color_ui.py').read())" --quit

验这些事：
  1 过程注册上了，菜单挂在 SuperMrWang/Color/Grade/Point Color
  2 状态串往返 / 钳位 / 恒等判定
  3 数学内核（纯 Python）：HSL 往返、三轴梯形窗口、选区权重、
     灰取样色相轴不参与、恒等、取样色满权重、远色不动、色相偏移方向、
     饱和 -100 出灰、明度 ±100 到黑白
  4 真像素对拍：Python eval_pixel 与算子烘焙结果 ≤2 码（多组状态）
  5 零偏移 / 数量 0 = 原图逐字节相等
  6 应用成实时滤镜 / 二次应用复用同一条 / 读回 / 烘焙写入
  7 对话框：默认值、控件双向同步、取样色按钮与状态文字、色带自绘、重置、
     非交互状态串预填、挂活滤镜时以滤镜值为准
  8 写进 config 的属性名与量程、write_state → read_state 往返
  9 非交互 PDB 调用（filter / replace 两种输出）
"""
import os
import sys
import importlib.util

import gi
gi.require_version('Gimp', '3.0')
gi.require_version('Gtk', '3.0')
gi.require_version('Gdk', '3.0')
from gi.repository import Gimp, Gio, GLib, Gdk

ROOT = os.environ.get("LB_REPO") or \
    r"C:\Users\Administrator\WorkBuddy\2026-11-10-21-12-59\SuperMrWang"
sys.path.insert(0, os.path.join(ROOT, "plugin", "_shared"))
sys.path.insert(0, os.path.join(ROOT, "plugin", "point-color"))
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
    p = os.path.join(ROOT, "plugin", "point-color", "point-color.py")
    spec = importlib.util.spec_from_file_location("lb_point_color", p)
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


def pump(ms=350):
    ctx = GLib.MainContext.default()
    end = GLib.get_monotonic_time() + ms * 1000
    while GLib.get_monotonic_time() < end:
        while ctx.pending():
            ctx.iteration(False)
        GLib.usleep(5000)


def fit_edge(w, h, edge):
    if w >= h:
        return max(1, edge), max(1, int(round(h * edge / float(w))))
    return max(1, int(round(w * edge / float(h)))), max(1, edge)


def bake_rgba(image, drawable, st, edge, pw, ph):
    import mask_io as MI
    tmp = None
    image.undo_disable()
    try:
        tmp = drawable.copy()
        image.insert_layer(tmp, None, 0)
        if (tmp.get_width(), tmp.get_height()) != (pw, ph):
            tmp.scale(pw, ph, False)
        filt = Gimp.DrawableFilter.new(tmp, mod.OP, 'check point-color')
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
            del tmp
        image.undo_enable()


def plain_rgba(image, drawable, edge, pw, ph):
    import mask_io as MI
    tmp = drawable.copy()
    image.insert_layer(tmp, None, 0)
    try:
        if (tmp.get_width(), tmp.get_height()) != (pw, ph):
            tmp.scale(pw, ph, False)
        return MI.read_drawable_rgba(tmp, edge, exact=(pw, ph))
    finally:
        image.remove_layer(tmp)
        del tmp


def main():
    global mod
    mod = load_mod()

    print("\n1 过程与菜单")
    pdb = Gimp.get_pdb()
    proc = pdb.lookup_procedure(mod.PROC_NAME)
    ok("过程已注册", proc is not None, mod.PROC_NAME)
    if proc is None:
        return report()
    lab = proc.get_menu_label() or ''
    ok("有菜单标签", lab in ('Point Color (UI)…', '点颜色（UI）…'), repr(lab))
    paths = proc.get_menu_paths() or []
    ok("挂在 Color/Grade/Point Color 下",
       any('Color' in p and 'Grade' in p and 'Point Color' in p
           for p in paths), str(paths))
    pnames = [p.name for p in proc.create_config().list_properties()]
    ok("参数有 params / output",
       'params' in pnames and 'output' in pnames, str(pnames))

    print("\n2 状态串")
    d = mod.blank_state()
    ok("默认值", abs(d['sample_r'] - 0.90) < 1e-9
       and abs(d['sample_g'] - 0.35) < 1e-9
       and abs(d['sample_b'] - 0.25) < 1e-9
       and d['range_hue'] == 30.0 and d['range_sat'] == 60.0
       and d['range_light'] == 50.0 and d['smoothness'] == 50.0
       and d['shift_hue'] == 0.0 and d['shift_sat'] == 0.0
       and d['shift_light'] == 0.0 and d['amount'] == 1.0, str(d))
    st = dict(d)
    st.update(sample_r=0.2, sample_g=0.6, sample_b=0.8, range_hue=55.0,
              range_sat=25.0, range_light=70.0, smoothness=80.0,
              shift_hue=-60.0, shift_sat=35.0, shift_light=-20.0,
              amount=0.75)
    s = mod.format_state(st)
    ok("状态串以 p1 开头且 12 段", s.startswith('p1 ') and len(s.split()) == 12, s)
    back = mod.parse_state(s)
    ok("状态串往返一致", mod.format_state(back) == s, mod.format_state(back))
    ok("状态串往返值一致",
       abs(back['sample_b'] - 0.8) < 1e-5 and abs(back['shift_hue'] + 60.0) < 1e-6
       and abs(back['shift_light'] + 20.0) < 1e-6
       and abs(back['amount'] - 0.75) < 1e-5, str(back))
    cl = mod.parse_state('p1 9 -9 9 999 -999 999 -999 -9 999 -999 9')
    ok("越界值被钳位",
       cl['sample_r'] == 1.0 and cl['sample_g'] == 0.0
       and cl['sample_b'] == 1.0 and cl['range_hue'] == 100.0
       and cl['range_sat'] == 0.0 and cl['range_light'] == 100.0
       and cl['smoothness'] == 0.0 and cl['shift_hue'] == -9.0
       and cl['shift_sat'] == 100.0 and cl['shift_light'] == -100.0
       and cl['amount'] == 1.0, str(cl))
    ok("读不懂的串 → 默认", mod.parse_state('garbage') == d)
    ok("NaN → 下限", mod.parse_state(
        'p1 nan 0.5 0.5 30 60 50 50 0 0 0 1')['sample_r'] == 0.0)
    props = mod.state_props(st)
    ok("state_props 键名是 11 个算子属性",
       set(props) == {'sample-r', 'sample-g', 'sample-b', 'range-hue',
                      'range-sat', 'range-light', 'smoothness', 'shift-hue',
                      'shift-sat', 'shift-light', 'amount'},
       str(sorted(props)))
    ok("is_identity：全 0 偏移是、数量 0 是、改了色相不是",
       mod.is_identity(d) and mod.is_identity(dict(d, amount=0.0))
       and not mod.is_identity(dict(d, shift_hue=30.0))
       and not mod.is_identity(dict(d, shift_sat=-100.0))
       and not mod.is_identity(dict(d, shift_light=10.0)))

    print("\n3 数学内核")
    for rgb in ((0.9, 0.35, 0.25), (0.1, 0.2, 0.9), (0.5, 0.5, 0.5),
                (1.0, 1.0, 0.0), (0.02, 0.6, 0.33)):
        r2 = mod.hsl_to_rgb(mod.rgb_to_hsl(rgb))
        ok("HSL 往返 %s" % (rgb,),
           max(abs(r2[i] - rgb[i]) for i in range(3)) < 1e-6,
           str(r2))
    ok("梯形窗口：d≤inner → 1", mod.axis_window(0.0, 0.2, 0.4) == 1.0)
    ok("梯形窗口：d≥outer → 0", mod.axis_window(0.4, 0.2, 0.4) == 0.0)
    ok("梯形窗口：中点 = 0.5", abs(mod.axis_window(0.3, 0.2, 0.4) - 0.5) < 1e-9)
    wseq = [mod.axis_window(0.05 * i, 0.2, 0.4) for i in range(12)]
    ok("梯形窗口单调不增",
       all(wseq[i + 1] <= wseq[i] + 1e-12 for i in range(len(wseq) - 1)))
    sample = (d['sample_r'], d['sample_g'], d['sample_b'])
    ok("取样色本身满权重（= adjust_hsl）",
       max(abs(mod.eval_pixel(dict(d, shift_hue=60.0), sample)[i] -
               mod.adjust_hsl(sample, 60.0, 0.0, 0.0)[i])
           for i in range(3)) < 1e-9)
    far = (0.1, 0.2, 0.9)
    ok("离取样色很远的颜色不动（窄范围）",
       mod.eval_pixel(dict(d, range_hue=10.0, range_sat=20.0,
                           range_light=20.0, shift_hue=80.0), far) == far)
    blue = (0.1, 0.2, 0.9)
    ok("放宽色相范围 → 权重变大",
       mod.selection_weight(mod.rgb_to_hsl(blue),
                            dict(d, range_hue=100.0, range_sat=100.0,
                                 range_light=100.0)) >
       mod.selection_weight(mod.rgb_to_hsl(blue),
                            dict(d, range_hue=10.0, range_sat=20.0,
                                 range_light=20.0)))
    gray_st = dict(d, sample_r=0.5, sample_g=0.5, sample_b=0.5,
                   range_hue=0.0, range_sat=100.0, range_light=100.0)
    ok("灰取样：色相轴不参与筛选",
       mod.selection_weight((0.3, 0.0, 0.5), gray_st) > 0.5,
       str(mod.selection_weight((0.3, 0.0, 0.5), gray_st)))
    ok("全 0 偏移恒等",
       mod.eval_pixel(d, (0.3, 0.6, 0.2)) == (0.3, 0.6, 0.2))
    ok("数量 0 恒等",
       mod.eval_pixel(dict(d, shift_hue=80.0, amount=0.0), (0.3, 0.6, 0.2))
       == (0.3, 0.6, 0.2))
    h180 = mod.adjust_hsl(sample, 100.0, 0.0, 0.0)
    ok("色相 +100 → 转半圈（红 → 青）",
       h180[0] < sample[0] - 0.3 and h180[1] > sample[1] + 0.1
       and h180[2] > sample[2] + 0.1, str(h180))
    g_out = mod.adjust_hsl(sample, 0.0, -100.0, 0.0)
    ok("饱和度 -100 → 灰", max(g_out) - min(g_out) < 1e-6, str(g_out))
    w_out = mod.adjust_hsl(sample, 0.0, 0.0, 100.0)
    k_out = mod.adjust_hsl(sample, 0.0, 0.0, -100.0)
    ok("明度 +100 → 白", min(w_out) > 0.999, str(w_out))
    ok("明度 -100 → 黑", max(k_out) < 1e-6, str(k_out))
    ok("结果色与取样色十六进制",
       mod.rgb_to_hex(sample) == '#E65940', mod.rgb_to_hex(sample))

    print("\n4 真像素对拍")
    card = os.path.join(ROOT, "tools", "_testcard.png")
    img = Gimp.Image.new(960, 640, Gimp.ImageBaseType.RGB)
    layer = Gimp.file_load_layer(Gimp.RunMode.NONINTERACTIVE, img,
                                 Gio.File.new_for_path(card))
    img.insert_layer(layer, None, 0)
    img.undo_disable()
    edge = 120
    pw, ph = fit_edge(layer.get_width(), layer.get_height(), edge)
    w0, h0, plain = plain_rgba(img, layer, edge, pw, ph)
    ok("原图读数正常", (w0, h0) == (pw, ph) and len(plain) == pw * ph * 4)
    cases = [
        ('红→青 色相 +100', dict(d, shift_hue=100.0)),
        ('红 饱和 -60 明度 +15', dict(d, shift_sat=-60.0, shift_light=15.0)),
        ('蓝取样 色相 -60 饱和 +30',
         dict(d, sample_r=0.15, sample_g=0.25, sample_b=0.85,
              range_hue=45.0, range_sat=70.0, shift_hue=-60.0,
              shift_sat=30.0)),
        ('绿取样 范围放宽 色相 +50',
         dict(d, sample_r=0.2, sample_g=0.7, sample_b=0.2,
              range_hue=80.0, range_sat=90.0, range_light=80.0,
              shift_hue=50.0)),
        ('灰取样 明度 -35',
         dict(d, sample_r=0.5, sample_g=0.5, sample_b=0.5,
              range_sat=80.0, range_light=60.0, shift_light=-35.0)),
        ('窄范围 硬边 色相 +100 饱和 -100',
         dict(d, range_hue=5.0, range_sat=10.0, range_light=10.0,
              smoothness=0.0, shift_hue=100.0, shift_sat=-100.0)),
        ('数量 0.5 明度 +40',
         dict(d, amount=0.5, shift_light=40.0)),
        ('组合 范围 60/70/60 平滑 20 三轴偏移',
         dict(d, range_hue=60.0, range_sat=70.0, range_light=60.0,
              smoothness=20.0, shift_hue=-30.0, shift_sat=40.0,
              shift_light=-10.0)),
    ]
    for name, st_b in cases:
        w, h, px = bake_rgba(img, layer, st_b, edge, pw, ph)
        worst = 0.0
        for i in range(0, len(plain), 4):
            src = (plain[i] / 255.0, plain[i + 1] / 255.0,
                   plain[i + 2] / 255.0)
            pr = mod.eval_pixel(st_b, src)
            for k in range(3):
                e = abs(px[i + k] / 255.0 - pr[k]) * 255.0
                if e > worst:
                    worst = e
        ok("Python 与算子烘焙对拍 %s（≤2 码）" % name, worst <= 2.0,
           "worst=%.2f" % worst)
    _, _, same0 = bake_rgba(img, layer, d, edge, pw, ph)
    diff0 = sum(1 for a, b in zip(bytes(same0), bytes(plain)) if a != b)
    ok("零偏移逐字节等于原图", diff0 == 0, "%d 字节不同" % diff0)
    _, _, same1 = bake_rgba(img, layer, dict(d, shift_hue=60.0, amount=0.0),
                            edge, pw, ph)
    diff1 = sum(1 for a, b in zip(bytes(same1), bytes(plain)) if a != b)
    ok("数量 0 逐字节等于原图", diff1 == 0, "%d 字节不同" % diff1)
    _, _, changed = bake_rgba(img, layer, dict(d, shift_hue=100.0), edge, pw, ph)
    diff2 = sum(1 for a, b in zip(bytes(changed), bytes(plain)) if a != b)
    ok("色相 +100 确实改动了像素", diff2 > 0, "%d 字节不同" % diff2)
    img.undo_enable()

    print("\n5 实时滤镜 / 读回")
    st_f = dict(d, sample_r=0.15, sample_g=0.25, sample_b=0.85,
                range_hue=40.0, range_sat=55.0, range_light=45.0,
                smoothness=30.0, shift_hue=-50.0, shift_sat=25.0,
                shift_light=10.0, amount=0.8)
    filt = mod.apply_state(layer, st_f, mod.OUTPUT_FILTER)
    ok("滤镜挂上了", mod.find_filter(layer) is not None and filt is not None)
    ok("只挂了一条", len(layer.get_filters()) == 1, str(layer.get_filters()))
    back = mod.load_state(layer)
    ok("参数读得回来",
       back is not None and abs(back['sample_b'] - 0.85) < 1e-6
       and abs(back['range_hue'] - 40.0) < 1e-6
       and abs(back['smoothness'] - 30.0) < 1e-6
       and abs(back['shift_hue'] + 50.0) < 1e-6
       and abs(back['amount'] - 0.8) < 1e-6, str(back))
    st_f2 = dict(st_f, shift_hue=30.0)
    mod.apply_state(layer, st_f2, mod.OUTPUT_FILTER)
    ok("二次应用复用同一条滤镜", len(layer.get_filters()) == 1)
    back2 = mod.load_state(layer)
    ok("二次应用后参数更新",
       back2 is not None and abs(back2['shift_hue'] - 30.0) < 1e-6, str(back2))
    tmp_r = layer.copy()
    img.insert_layer(tmp_r, None, 0)
    tmp_r.merge_filters()
    mod.apply_state(tmp_r, dict(d, shift_hue=60.0), mod.OUTPUT_REPLACE)
    ok("Bake 模式不留下活滤镜", mod.find_filter(tmp_r) is None)
    img.remove_layer(tmp_r)
    del tmp_r
    layer.merge_filters()
    ok("merge_filters 后无滤镜", mod.find_filter(layer) is None)

    print("\n6 对话框")
    cfg = Cfg()
    dlg, ctx = mod.build_dialog(None, cfg, img, layer)
    dlg.show_all()
    pump(120)
    st = ctx['state']
    ok("默认状态 11 项", mod.format_state(st) == mod.format_state(mod.DEFAULTS),
       mod.format_state(st))
    ok("滑块 / 数值框初值一致",
       abs(ctx['scales']['range_hue'].get_value() - 30.0) < 1e-6
       and abs(ctx['scales']['range_sat'].get_value() - 60.0) < 1e-6
       and abs(ctx['scales']['smoothness'].get_value() - 50.0) < 1e-6
       and abs(ctx['scales']['shift_hue'].get_value()) < 1e-6
       and abs(ctx['nums']['amount'].get_value() - 100.0) < 1e-6)
    ok("状态文字显示未调整",
       ctx['stat_lbl'].get_text() == mod._('%s · unchanged') % '#E65940',
       ctx['stat_lbl'].get_text())
    rgba0 = ctx['color_btn'].get_rgba()
    ok("取色按钮初值是取样色",
       abs(rgba0.red - 0.90) < 1e-3 and abs(rgba0.green - 0.35) < 1e-3
       and abs(rgba0.blue - 0.25) < 1e-3,
       "%.3f %.3f %.3f" % (rgba0.red, rgba0.green, rgba0.blue))
    ok("实时副本已挂上",
       ctx['live'] is not None and ctx['live'].get('layer') is not None)

    ok("set_param 改色相偏移", ctx['set_param']('shift_hue', 60.0))
    pump(120)
    ok("色相偏移写进状态、滑块和数值框跟上",
       abs(st['shift_hue'] - 60.0) < 1e-6
       and abs(ctx['scales']['shift_hue'].get_value() - 60.0) < 1e-6
       and abs(ctx['nums']['shift_hue'].get_value() - 60.0) < 1e-6)
    ok("改了偏移 → 状态文字变「取样 → 结果」",
       '→' in ctx['stat_lbl'].get_text()
       and ('H30' in ctx['stat_lbl'].get_text()),
       ctx['stat_lbl'].get_text())
    ok("结果色跟着变（不再是取样色）",
       mod.rgb_to_hex(ctx['result_color']()) != '#E65940',
       mod.rgb_to_hex(ctx['result_color']()))
    ok("set_param 带缩放：数量 0.5 → 50%",
       ctx['set_param']('amount', 0.5)
       and abs(ctx['scales']['amount'].get_value() - 50.0) < 1e-6
       and abs(ctx['nums']['amount'].get_value() - 50.0) < 1e-6)
    ctx['set_param']('range_hue', 999.0)
    ok("set_param 越界钳位（范围 100）", st['range_hue'] == 100.0)
    ok("未知键忽略", not ctx['set_param']('__nope__', 1.0))
    ctx['set_param']('range_hue', 30.0)
    ctx['set_param']('amount', 1.0)
    # 取样色
    ok("set_sample 改取样色", ctx['set_sample']((0.1, 0.4, 0.8)))
    pump(120)
    ok("取样色写进状态、取色按钮与标签",
       abs(st['sample_r'] - 0.1) < 1e-6 and abs(st['sample_b'] - 0.8) < 1e-6
       and abs(ctx['color_btn'].get_rgba().blue - 0.8) < 1e-3
       and '#1A66CC' in ctx['hex_lbl'].get_text(),
       ctx['hex_lbl'].get_text())
    # 滑块事件 → 状态 & 数值框
    ctx['scales']['shift_sat'].set_value(-40.0)
    pump(120)
    ok("拖饱和度偏移滑块 → 状态与数值框跟",
       abs(st['shift_sat'] + 40.0) < 1e-6
       and abs(ctx['nums']['shift_sat'].get_value() + 40.0) < 1e-6,
       "%.3f" % st['shift_sat'])
    # 数值框事件 → 状态 & 滑块
    ctx['nums']['shift_light'].set_value(25.0)
    ctx['nums']['shift_light']._on_change()
    pump(120)
    ok("改明度偏移数值框 → 状态与滑块跟",
       abs(st['shift_light'] - 25.0) < 1e-6
       and abs(ctx['scales']['shift_light'].get_value() - 25.0) < 1e-6,
       "%.3f" % st['shift_light'])
    # 取色按钮事件（真实 Gdk.RGBA 写进去再发 color-set）
    rgba = Gdk.RGBA()
    rgba.red, rgba.green, rgba.blue, rgba.alpha = 0.2, 0.7, 0.3, 1.0
    ctx['color_btn'].set_rgba(rgba)
    ctx['color_btn'].emit('color-set')
    pump(120)
    ok("取色按钮 color-set → 状态跟上",
       abs(st['sample_r'] - 0.2) < 1e-3 and abs(st['sample_g'] - 0.7) < 1e-3
       and abs(st['sample_b'] - 0.3) < 1e-3,
       "%.3f %.3f %.3f" % (st['sample_r'], st['sample_g'], st['sample_b']))
    ctx['reset']()
    pump(150)
    ok("重置回默认",
       mod.format_state(st) == mod.format_state(mod.DEFAULTS)
       and abs(ctx['scales']['shift_hue'].get_value()) < 1e-6
       and ctx['stat_lbl'].get_text() ==
       mod._('%s · unchanged') % '#E65940'
       and abs(ctx['color_btn'].get_rgba().red - 0.90) < 1e-3,
       mod.format_state(st))

    # 色带自绘：左右块颜色正确
    import cairo
    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, mod.ROW_W, mod.SWATCH_H)
    cr = cairo.Context(surf)
    drew = True
    try:
        st_sw = dict(mod.DEFAULTS, shift_hue=100.0)
        mod._draw_swatch(cr, mod.ROW_W, mod.SWATCH_H, st_sw)
        surf.flush()
        buf = bytes(surf.get_data())
        stride = surf.get_stride()

        def px_at(x, y):
            o = y * stride + x * 4
            return buf[o + 2] / 255.0, buf[o + 1] / 255.0, buf[o] / 255.0
        left = px_at(20, mod.SWATCH_H // 2)
        right = px_at(mod.ROW_W - 20, mod.SWATCH_H // 2)
        res = mod.result_color(st_sw)
        drew = (abs(left[0] - 0.90) < 0.03 and abs(left[2] - 0.25) < 0.03
                and abs(right[0] - res[0]) < 0.05
                and abs(right[2] - res[2]) < 0.05
                and abs(left[0] - right[0]) > 0.3)
    except Exception as exc:
        drew = False
        print("    draw exc:", exc)
    ok("色带能画：左=取样色、右=结果色", drew)

    # 实时刷新路径
    st['amount'] = 0.7
    st['shift_hue'] = 45.0
    ctx['refresh'](full=True)
    ok("refresh 后实时副本参数是当前状态",
       ctx['live'] is not None
       and abs(float(ctx['live']['layer'].get_filters()[0].get_config()
                       .get_property('amount')) - 0.7) < 1e-6
       and abs(float(ctx['live']['layer'].get_filters()[0].get_config()
                       .get_property('shift-hue')) - 45.0) < 1e-6)
    text_now = ctx['text']()
    ok("对话框状态串可交给 config",
       text_now.startswith('p1 ') and mod.format_state(
           mod.parse_state(text_now)) == text_now, text_now)
    dlg.destroy()
    mod.LC.end(ctx.get('live'))
    ctx['live'] = None
    pump(120)

    # 非交互状态串预填
    cfg_p = Cfg()
    st_pre = dict(d, sample_r=0.2, sample_g=0.6, sample_b=0.9,
                  range_hue=75.0, shift_hue=-40.0, shift_sat=20.0)
    cfg_p.set_property('params', mod.format_state(st_pre))
    dlg2, ctx2 = mod.build_dialog(None, cfg_p, img, layer)
    dlg2.show_all()
    pump(100)
    ok("无滤镜时用 config 的 params 预填",
       mod.format_state(ctx2['state']) == mod.format_state(st_pre)
       and abs(ctx2['scales']['range_hue'].get_value() - 75.0) < 1e-6
       and abs(ctx2['scales']['shift_hue'].get_value() + 40.0) < 1e-6
       and abs(ctx2['color_btn'].get_rgba().blue - 0.9) < 1e-3
       and '→' in ctx2['stat_lbl'].get_text(),
       mod.format_state(ctx2['state']))
    dlg2.destroy()
    mod.LC.end(ctx2.get('live'))
    ctx2['live'] = None
    pump(100)

    # 有滤镜时以滤镜值为准
    st_new = dict(d, sample_r=0.1, sample_g=0.8, sample_b=0.2,
                  range_hue=33.0, shift_hue=77.0, amount=0.6)
    mod.apply_state(layer, st_new, mod.OUTPUT_FILTER)
    cfg_q = Cfg()
    cfg_q.set_property('params', mod.format_state(dict(d, range_hue=90.0)))
    dlg3, ctx3 = mod.build_dialog(None, cfg_q, img, layer)
    dlg3.show_all()
    pump(100)
    ok("有活滤镜时以滤镜参数为准",
       abs(ctx3['state']['range_hue'] - 33.0) < 1e-6
       and abs(ctx3['state']['shift_hue'] - 77.0) < 1e-6
       and abs(ctx3['state']['sample_g'] - 0.8) < 1e-6
       and abs(ctx3['scales']['shift_hue'].get_value() - 77.0) < 1e-6)
    dlg3.destroy()
    mod.LC.end(ctx3.get('live'))
    ctx3['live'] = None
    pump(100)
    layer.merge_filters()

    print("\n7 属性名与写读往返")
    filt = mod.apply_state(layer, d, mod.OUTPUT_FILTER)
    cfg3 = filt.get_config()
    names = [p.name for p in cfg3.list_properties()]
    ok("config 属性名齐全",
       all(k in names for k in ('sample-r', 'sample-g', 'sample-b',
                                'range-hue', 'range-sat', 'range-light',
                                'smoothness', 'shift-hue', 'shift-sat',
                                'shift-light', 'amount')), str(names))
    st_w = dict(d, sample_r=0.12, sample_g=0.34, sample_b=0.56,
                range_hue=88.0, range_sat=45.0, range_light=65.0,
                smoothness=25.0, shift_hue=-70.0, shift_sat=35.0,
                shift_light=-15.0, amount=0.65)
    mod.write_state(cfg3, st_w)
    rb = mod.read_state(cfg3)
    ok("write_state → read_state 往返一致",
       all(abs(rb[k] - st_w[k]) < 1e-5 for k in mod.PARAM_KEYS),
       str(rb))
    layer.merge_filters()

    print("\n8 非交互 PDB 调用")
    st_p = dict(d, sample_r=0.2, sample_g=0.7, sample_b=0.3,
                range_hue=66.0, range_sat=55.0, range_light=44.0,
                smoothness=33.0, shift_hue=60.0, shift_sat=-25.0,
                shift_light=12.0, amount=0.9)
    cfg_run = proc.create_config()
    cfg_run.set_property('run-mode', Gimp.RunMode.NONINTERACTIVE)
    cfg_run.set_property('image', img)
    cfg_run.set_core_object_array('drawables', [layer])
    cfg_run.set_property('params', mod.format_state(st_p))
    res = proc.run(cfg_run)
    ok("PDB 返回 SUCCESS", res.index(0) == Gimp.PDBStatusType.SUCCESS,
       str(res.index(0)))
    f1 = mod.find_filter(layer)
    b1 = mod.load_state(layer)
    ok("PDB filter 输出：挂滤镜且参数对",
       f1 is not None and b1 is not None
       and abs(b1['range_hue'] - 66.0) < 1e-5
       and abs(b1['shift_hue'] - 60.0) < 1e-5
       and abs(b1['sample_g'] - 0.7) < 1e-5
       and abs(b1['amount'] - 0.9) < 1e-5, str(b1))
    cfg_run2 = proc.create_config()
    cfg_run2.set_property('run-mode', Gimp.RunMode.NONINTERACTIVE)
    cfg_run2.set_property('image', img)
    cfg_run2.set_core_object_array('drawables', [layer])
    cfg_run2.set_property('params', mod.format_state(dict(d, shift_hue=-70.0)))
    cfg_run2.set_property('output', mod.OUTPUT_REPLACE)
    res2 = proc.run(cfg_run2)
    ok("PDB replace 输出：SUCCESS 且滤镜烘掉",
       res2.index(0) == Gimp.PDBStatusType.SUCCESS
       and mod.find_filter(layer) is None, str(res2.index(0)))

    img.delete()
    return report()


def report():
    print("\n%s  %d 条通过" % ("全部通过" if not FAIL else "失败 %d 条" % len(FAIL),
                              OK))
    for f in FAIL:
        print("  -", f)
    return 0 if not FAIL else 1


if __name__ == '__main__':
    main()
