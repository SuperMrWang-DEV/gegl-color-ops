# -*- coding: utf-8 -*-
"""验「AgX 色调映射」插件（算子 lb:agx + 插件 lb-plugin-agx）。

    "D:/fastsoftware/GIMP 3/bin/gimp-console-3.2.exe" -i -c -d -f \
        --batch-interpreter=python-fu-eval \
        -b "exec(open(r'<repo>/tools/check_agx_ui.py').read())" --quit

验这些事：
  1 过程注册上了，菜单挂在 SuperMrWang/Color/Look/AgX
  2 状态串往返 / 钳位 / 预设匹配
  3 数学内核（纯 Python）：sRGB 往返、内缩×外扩=单位阵、曲线单调、
    黑/白端落点、枢轴、灰轴保持、强度 0 恒等、曝光明暗方向
  4 真像素对拍：Python eval_pixel 与算子烘焙结果 ≤2 码（多组状态）
  5 强度 0 = 原图逐字节相等
  6 应用成实时滤镜 / 二次应用复用同一条 / 读回 / 预设反查 / 烘焙写入
  7 对话框：默认值、控件双向同步、预设、重置、状态文字、曲线可画、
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
sys.path.insert(0, os.path.join(ROOT, "plugin", "agx"))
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
    p = os.path.join(ROOT, "plugin", "agx", "agx.py")
    spec = importlib.util.spec_from_file_location("lb_agx", p)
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
        filt = Gimp.DrawableFilter.new(tmp, mod.OP, 'check agx')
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
    ok("有菜单标签", 'AgX' in (proc.get_menu_label() or ''),
       str(proc.get_menu_label()))
    paths = proc.get_menu_paths() or []
    ok("挂在 Color/Look/AgX 下",
       any('Color' in p and 'Look' in p and 'AgX' in p for p in paths),
       str(paths))
    pnames = [p.name for p in proc.create_config().list_properties()]
    ok("参数有 params / output",
       'params' in pnames and 'output' in pnames, str(pnames))

    print("\n2 状态串")
    d = mod.blank_state()
    ok("默认值", abs(d['contrast'] - 2.4) < 1e-9 and d['exposure'] == 0.0
       and d['white_ev'] == 2.5 and d['black_ev'] == -8.0
       and d['toe_power'] == 1.5 and d['shoulder_power'] == 1.5
       and d['saturation'] == 1.0 and abs(d['preserve_hue'] - 0.6) < 1e-9
       and d['primaries'] == 1.0 and d['strength'] == 1.0, str(d))
    st = dict(d)
    st.update(exposure=0.5, white_ev=3.2, black_ev=-6.5, contrast=3.1,
              toe_power=2.0, shoulder_power=2.5, saturation=1.25,
              preserve_hue=0.35, primaries=0.8, strength=0.9)
    s = mod.format_state(st)
    ok("状态串以 a1 开头且 11 段", s.startswith('a1 ') and len(s.split()) == 11, s)
    back = mod.parse_state(s)
    ok("状态串往返一致", mod.format_state(back) == s, mod.format_state(back))
    ok("状态串往返值一致",
       abs(back['preserve_hue'] - 0.35) < 1e-5
       and abs(back['shoulder_power'] - 2.5) < 1e-6
       and abs(back['strength'] - 0.9) < 1e-5, str(back))
    cl = mod.parse_state('a1 99 99 -99 99 99 99 -5 9 -2 9')
    ok("越界值被钳位",
       cl['exposure'] == 6.0 and cl['white_ev'] == 10.0
       and cl['black_ev'] == -16.0 and cl['contrast'] == 10.0
       and cl['toe_power'] == 8.0 and cl['saturation'] == 0.0
       and cl['preserve_hue'] == 1.0 and cl['primaries'] == 0.0
       and cl['strength'] == 1.0, str(cl))
    ok("读不懂的串 → 默认", mod.parse_state('garbage') == d)
    ok("NaN → 下限", mod.parse_state('a1 nan 2 2 2 2 2 2 2 2 2')['exposure']
       == -6.0)
    props = mod.state_props(st)
    ok("state_props 键名是 10 个连字符属性",
       set(props) == {'exposure', 'white-ev', 'black-ev', 'contrast',
                      'toe-power', 'shoulder-power', 'saturation',
                      'preserve-hue', 'primaries', 'strength'},
       str(sorted(props)))
    ok("is_identity：强度 0 是、1 不是",
       mod.is_identity(dict(d, strength=0.0))
       and not mod.is_identity(d))
    ok("预设匹配：4 个预设各自认得",
       all(mod.match_preset(dict(d, **p)) == k
           for k, _l, p in mod.PRESETS), '')
    ok("预设匹配：0/1 值有容差",
       mod.match_preset(dict(d, **dict(mod.PRESET_MAP['punchy'],
                                       contrast=3.4004))) == 'punchy')
    ok("预设匹配：改一点就不是预设",
       mod.match_preset(dict(d, contrast=2.9)) == '')
    ok("预设匹配忽略强度",
       mod.match_preset(dict(d, strength=0.3)) == 'base')

    print("\n3 数学内核")
    for c in (0.0, 0.02, 0.18, 0.5, 0.9, 1.0):
        r = mod.lin_to_srgb(mod.srgb_to_lin(c))
        ok("sRGB 往返 %.2f" % c, abs(r - c) < 1e-9, "%.9f" % r)
    ins = mod.AGX_INSET
    inv = mod.mat3_inverse(ins)
    prod = tuple(tuple(sum(inv[r][k] * ins[k][c] for k in range(3))
                       for c in range(3)) for r in range(3))
    err = max(abs(prod[r][c] - (1.0 if r == c else 0.0))
              for r in range(3) for c in range(3))
    ok("内缩 × 外扩 = 单位阵", err < 1e-9, "err=%.2e" % err)
    ok("内缩矩阵行和为 1（灰轴不动）",
       all(abs(sum(row) - 1.0) < 1e-9 for row in ins), str(ins))
    for key, _l, params in mod.PRESETS:
        p = mod.curve_params(dict(d, **params))
        xs = [i / 200.0 for i in range(201)]
        ys = [mod.curve_at(p, x) for x in xs]
        mono = all(ys[i + 1] >= ys[i] - 1e-9 for i in range(len(ys) - 1))
        ok("曲线单调 %s" % key, mono, '')
        ok("黑端≈0 白端≈1 %s" % key,
           ys[0] < 1e-4 and ys[-1] > 1.0 - 1e-4,
           "%.5f %.5f" % (ys[0], ys[-1]))
        ok("曲线过 18%% 枢轴 %s" % key,
           abs(mod.curve_at(p, p['pivot_x']) - p['pivot_y']) < 1e-6,
           "%.6f vs %.6f" % (mod.curve_at(p, p['pivot_x']), p['pivot_y']))
    # 灰轴：saturation=1 时 r=g=b 进 → r=g=b 出；饱和度 0 也灰
    grey_ok = True
    grey_sat0 = True
    for v in (0.02, 0.1, 0.18, 0.5, 0.8, 0.98):
        r, g_, b = mod.eval_pixel(d, (v, v, v))
        if max(abs(r - g_), abs(g_ - b)) > 1e-7:
            grey_ok = False
        r, g_, b = mod.eval_pixel(dict(d, saturation=0.0), (v, 0.4, 0.9))
        if max(abs(r - g_), abs(g_ - b)) > 1e-6:
            grey_sat0 = False
    ok("灰轴保持：r=g=b → r=g=b", grey_ok)
    ok("饱和度 0 → 任意颜色输出为灰", grey_sat0)
    ok("强度 0 恒等",
       mod.eval_pixel(dict(d, strength=0.0), (0.3, 0.6, 0.2))
       == (0.3, 0.6, 0.2))
    ok("曝光 +1EV 更亮、-1EV 更暗",
       sum(mod.eval_pixel(dict(d, exposure=1.0), (0.4, 0.4, 0.4)))
       > sum(mod.eval_pixel(d, (0.4, 0.4, 0.4))) + 0.1
       and sum(mod.eval_pixel(dict(d, exposure=-1.0), (0.4, 0.4, 0.4)))
       < sum(mod.eval_pixel(d, (0.4, 0.4, 0.4))) - 0.1)
    # 高光不硬剪：很亮的彩色输入仍保留通道差异，不是纯 255 白
    hi = mod.eval_pixel(d, (1.0, 0.9, 0.4))
    ok("高光不直接剪成纯白（AgX 褪色）",
       hi[0] < 0.999 and hi[2] < hi[0] - 0.05,
       "%.3f %.3f %.3f" % hi)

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
        ('base', d),
        ('punchy', dict(d, **mod.PRESET_MAP['punchy'])),
        ('smooth', dict(d, **mod.PRESET_MAP['smooth'])),
        ('neutral', dict(d, **mod.PRESET_MAP['neutral'])),
        ('white_ev=4', dict(d, white_ev=4.0)),
        ('black_ev=-3', dict(d, black_ev=-3.0)),
        ('preserve_hue=1', dict(d, preserve_hue=1.0)),
        ('saturation=0', dict(d, saturation=0.0)),
        ('toe/shoulder', dict(d, toe_power=2.5, shoulder_power=2.5)),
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
    _, _, greysrc = bake_rgba(img, layer, dict(d, strength=0.0), edge, pw, ph)
    diff = sum(1 for a, b in zip(bytes(greysrc), bytes(plain)) if a != b)
    ok("强度 0 逐字节等于原图", diff == 0, "%d 字节不同" % diff)
    img.undo_enable()

    print("\n5 实时滤镜 / 读回")
    st_f = dict(d, **mod.PRESET_MAP['punchy'])
    st_f['strength'] = 0.85
    filt = mod.apply_state(layer, st_f, mod.OUTPUT_FILTER)
    ok("滤镜挂上了", mod.find_filter(layer) is not None and filt is not None)
    ok("只挂了一条", len(layer.get_filters()) == 1, str(layer.get_filters()))
    back = mod.load_state(layer)
    ok("参数读得回来",
       back is not None and mod.match_preset(back) == 'punchy'
       and abs(back['strength'] - 0.85) < 1e-6
       and abs(back['exposure'] - 0.08) < 1e-6
       and abs(back['contrast'] - 3.4) < 1e-6, str(back))
    st_f2 = dict(st_f, contrast=2.8)
    mod.apply_state(layer, st_f2, mod.OUTPUT_FILTER)
    ok("二次应用复用同一条滤镜", len(layer.get_filters()) == 1)
    back2 = mod.load_state(layer)
    ok("二次应用后参数更新",
       back2 is not None and abs(back2['contrast'] - 2.8) < 1e-6
       and mod.match_preset(back2) == '', str(back2))
    # 烘进像素：replace 模式把滤镜合并掉
    tmp_r = layer.copy()
    img.insert_layer(tmp_r, None, 0)
    tmp_r.merge_filters()
    mod.apply_state(tmp_r, dict(d, contrast=3.0), mod.OUTPUT_REPLACE)
    ok("Bake 模式不留下活滤镜", mod.find_filter(tmp_r) is None)
    img.remove_layer(tmp_r)
    del tmp_r
    # 清掉主图层上的滤镜，后面对话框用
    layer.merge_filters()
    ok("merge_filters 后无滤镜", mod.find_filter(layer) is None)

    print("\n6 对话框")
    cfg = Cfg()
    dlg, ctx = mod.build_dialog(None, cfg, img, layer)
    dlg.show_all()
    pump(120)
    st = ctx['state']
    ok("默认状态 10 项", mod.format_state(st) == mod.format_state(mod.DEFAULTS),
       mod.format_state(st))
    ok("滑块 / 数值框初值一致",
       abs(ctx['scales']['exposure'].get_value()) < 1e-6
       and abs(ctx['scales']['saturation'].get_value() - 100.0) < 1e-6
       and abs(ctx['nums']['preserve_hue'].get_value() - 60.0) < 1e-6
       and abs(ctx['nums']['black_ev'].get_value() + 8.0) < 1e-6)
    ok("状态文字认成 AgX Base", 'AgX Base' in ctx['stat_lbl'].get_text(),
       ctx['stat_lbl'].get_text())
    ok("实时副本已挂上",
       ctx['live'] is not None and ctx['live'].get('layer') is not None)

    ok("set_param 改对比度", ctx['set_param']('contrast', 3.0))
    pump(120)
    ok("对比度写进状态、滑块和数值框跟上",
       abs(st['contrast'] - 3.0) < 1e-6
       and abs(ctx['scales']['contrast'].get_value() - 3.0) < 1e-6
       and abs(ctx['nums']['contrast'].get_value() - 3.0) < 1e-6)
    ok("改了对比度 → 不再匹配预设，状态文字变自定义",
       mod.match_preset(st) == '' and '自定义' in ctx['stat_lbl'].get_text(),
       ctx['stat_lbl'].get_text())
    ok("set_param 带缩放：饱和度 1.5 → 150%",
       ctx['set_param']('saturation', 1.5)
       and abs(ctx['scales']['saturation'].get_value() - 150.0) < 1e-6
       and abs(ctx['nums']['saturation'].get_value() - 150.0) < 1e-6)
    ctx['set_param']('saturation', 9.0)
    ok("set_param 越界钳位（饱和 3.0）", abs(st['saturation'] - 3.0) < 1e-9)
    ok("未知键忽略", not ctx['set_param']('__nope__', 1.0))
    ctx['set_param']('saturation', 1.0)
    # 滑块事件 → 状态 & 数值框
    ctx['scales']['exposure'].set_value(1.25)
    pump(120)
    ok("拖曝光滑块 → 状态与数值框跟",
       abs(st['exposure'] - 1.25) < 1e-6
       and abs(ctx['nums']['exposure'].get_value() - 1.25) < 1e-6,
       "%.3f" % st['exposure'])
    # 数值框事件 → 状态 & 滑块
    ctx['nums']['strength'].set_value(40.0)
    ctx['nums']['strength']._on_change()
    pump(120)
    ok("改强度数值框 → 状态与滑块跟",
       abs(st['strength'] - 0.4) < 1e-6
       and abs(ctx['scales']['strength'].get_value() - 40.0) < 1e-6
       and '强度 40%' in ctx['stat_lbl'].get_text(),
       ctx['stat_lbl'].get_text())

    ok("apply_preset('punchy')",
       ctx['apply_preset']('punchy')
       and mod.match_preset(st) == 'punchy'
       and abs(st['saturation'] - 1.15) < 1e-9)
    pump(120)
    ok("预设后控件全同步",
       abs(ctx['scales']['contrast'].get_value() - 3.4) < 1e-6
       and abs(ctx['nums']['saturation'].get_value() - 115.0) < 1e-6
       and abs(ctx['scales']['exposure'].get_value() - 0.08) < 1e-6
       and 'Punchy' in ctx['stat_lbl'].get_text(),
       ctx['stat_lbl'].get_text())
    ok("未知预设选不动", not ctx['apply_preset']('__nope__')
       and mod.match_preset(st) == 'punchy')
    ok("预设不动强度", abs(st['strength'] - 0.4) < 1e-9, str(st['strength']))
    ctx['apply_preset']('smooth')
    ok("预设 smooth：primaries 0.35 / preserve_hue 1.0",
       abs(st['primaries'] - 0.35) < 1e-9 and st['preserve_hue'] == 1.0
       and abs(ctx['nums']['primaries'].get_value() - 35.0) < 1e-6)
    ctx['reset']()
    pump(150)
    ok("重置回默认",
       mod.format_state(st) == mod.format_state(mod.DEFAULTS)
       and abs(ctx['scales']['primaries'].get_value() - 100.0) < 1e-6
       and 'AgX Base' in ctx['stat_lbl'].get_text(),
       mod.format_state(st))

    # 曲线自绘：每种预设都能画到 cairo 表面
    import cairo
    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, mod.ROW_W, mod.CURVE_H)
    cr = cairo.Context(surf)
    drew = True
    try:
        for _k, _l, params in mod.PRESETS:
            mod._draw_curve(cr, mod.ROW_W, mod.CURVE_H,
                            dict(mod.DEFAULTS, **params))
        surf.flush()
        # 曲线是深色线：中间一列总能找到比背景暗/亮的笔画
        import struct
        buf = bytes(surf.get_data())
        stride = surf.get_stride()
        col_x = int(mod.ROW_W * 0.5)
        vals = set()
        for yy in range(8, mod.CURVE_H - 18):
            o = yy * stride + col_x * 4
            vals.add(buf[o] + buf[o + 1] + buf[o + 2])
        drew = len(vals) >= 3
    except Exception as exc:
        drew = False
        print("    draw exc:", exc)
    ok("曲线图能画且有笔画", drew)

    # 实时刷新路径（真调一次 refresh，把当前状态同步给实时副本）
    st['strength'] = 0.7
    ctx['refresh'](full=True)
    ok("refresh 后实时副本参数是当前状态",
       ctx['live'] is not None
       and abs(float(ctx['live']['layer'].get_filters()[0].get_config()
                       .get_property('strength')) - 0.7) < 1e-6)
    text_now = ctx['text']()
    ok("对话框状态串可交给 config",
       text_now.startswith('a1 ') and mod.format_state(
           mod.parse_state(text_now)) == text_now, text_now)
    dlg.destroy()
    mod.LC.end(ctx.get('live'))
    ctx['live'] = None
    pump(120)

    # 非交互状态串预填
    cfg_p = Cfg()
    cfg_p.set_property('params', mod.format_state(
        dict(d, **mod.PRESET_MAP['neutral'])))
    dlg2, ctx2 = mod.build_dialog(None, cfg_p, img, layer)
    dlg2.show_all()
    pump(100)
    ok("无滤镜时用 config 的 params 预填",
       mod.match_preset(ctx2['state']) == 'neutral'
       and abs(ctx2['scales']['contrast'].get_value() - 2.6) < 1e-6
       and 'Neutral' in ctx2['stat_lbl'].get_text(),
       mod.format_state(ctx2['state']))
    dlg2.destroy()
    mod.LC.end(ctx2.get('live'))
    ctx2['live'] = None
    pump(100)

    # 有滤镜时以滤镜值为准
    st_old = mod.load_state(layer)
    st_new = dict(d, contrast=2.2, exposure=-0.3, strength=0.6)
    mod.apply_state(layer, st_new, mod.OUTPUT_FILTER)
    cfg_q = Cfg()
    cfg_q.set_property('params', mod.format_state(dict(d, contrast=7.0)))
    dlg3, ctx3 = mod.build_dialog(None, cfg_q, img, layer)
    dlg3.show_all()
    pump(100)
    ok("有活滤镜时以滤镜参数为准",
       abs(ctx3['state']['contrast'] - 2.2) < 1e-6
       and abs(ctx3['state']['exposure'] + 0.3) < 1e-6
       and abs(ctx3['scales']['contrast'].get_value() - 2.2) < 1e-6)
    dlg3.destroy()
    mod.LC.end(ctx3.get('live'))
    ctx3['live'] = None
    pump(100)
    layer.merge_filters()

    print("\n7 属性名与写读往返")
    filt = mod.apply_state(layer, d, mod.OUTPUT_FILTER)
    cfg3 = filt.get_config()
    names = [p.name for p in cfg3.list_properties()]
    ok("config 属性名带连字符",
       all(k in names for k in ('exposure', 'white-ev', 'black-ev',
                                'contrast', 'toe-power', 'shoulder-power',
                                'saturation', 'preserve-hue', 'primaries',
                                'strength')), str(names))
    st_w = dict(d, white_ev=3.5, black_ev=-7.0, contrast=2.9, toe_power=2.0,
                shoulder_power=2.2, saturation=1.3, preserve_hue=0.25,
                primaries=0.7, strength=0.8, exposure=0.4)
    mod.write_state(cfg3, st_w)
    rb = mod.read_state(cfg3)
    ok("write_state → read_state 往返一致",
       all(abs(rb[k] - st_w[k]) < 1e-5 for k in mod.PARAM_KEYS),
       str(rb))
    layer.merge_filters()

    print("\n8 非交互 PDB 调用")
    cfg_run = proc.create_config()
    cfg_run.set_property('run-mode', Gimp.RunMode.NONINTERACTIVE)
    cfg_run.set_property('image', img)
    cfg_run.set_core_object_array('drawables', [layer])
    cfg_run.set_property(
        'params', mod.format_state(dict(d, contrast=3.1, exposure=0.3,
                                        strength=0.9)))
    res = proc.run(cfg_run)
    ok("PDB 返回 SUCCESS", res.index(0) == Gimp.PDBStatusType.SUCCESS,
       str(res.index(0)))
    f1 = mod.find_filter(layer)
    b1 = mod.load_state(layer)
    ok("PDB filter 输出：挂滤镜且参数对",
       f1 is not None and b1 is not None
       and abs(b1['contrast'] - 3.1) < 1e-5
       and abs(b1['exposure'] - 0.3) < 1e-5
       and abs(b1['strength'] - 0.9) < 1e-5, str(b1))
    cfg_run2 = proc.create_config()
    cfg_run2.set_property('run-mode', Gimp.RunMode.NONINTERACTIVE)
    cfg_run2.set_property('image', img)
    cfg_run2.set_core_object_array('drawables', [layer])
    cfg_run2.set_property('params', mod.format_state(dict(d, contrast=2.7)))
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
