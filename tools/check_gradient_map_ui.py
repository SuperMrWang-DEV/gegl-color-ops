# -*- coding: utf-8 -*-
"""验「渐变映射」插件：真在 GIMP 里建出对话框、读 GIMP 渐变列表、烘像素。

    "D:/fastsoftware/GIMP 3/bin/gimp-console-3.2.exe" -i -c -d -f \
        --batch-interpreter=python-fu-eval \
        -b "exec(open(r'<repo>/tools/check_gradient_map_ui.py').read())" --quit

验这些事：
  1 过程注册上了，菜单挂在 SuperMrWang/Color/Look/Gradient Map
  2 渐变列表读得到（Gimp.gradients_get_list），当前上下文渐变在列表里
  3 每个渐变采样出来的色标：位置升序 0..1、通道 0..1、能压缩掉共线点
  4 色标串 / 状态串往返、钳位、恒等判断
  5 对话框：列表行、默认选中当前渐变、切渐变更新状态与预览
  6 参数控件：亮度来源 / 插值 / 强度 / 反转，双向同步与钳位
  7 强度 0 = 原图逐字节相等
  8 映射方向正确：黑白渐变 → 输出是灰阶；红→蓝渐变 → 只在红蓝之间
  9 真像素对拍：Python eval_stops 与算子烘焙结果 ≤3 码
 10 应用成实时滤镜 + 重开读回（含按色标反查渐变名）
 11 重置回当前上下文渐变
 12 参数写进 config 的属性名与量程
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
sys.path.insert(0, os.path.join(ROOT, "plugin", "gradient-map"))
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
    p = os.path.join(ROOT, "plugin", "gradient-map", "gradient-map.py")
    spec = importlib.util.spec_from_file_location("lb_gradient_map", p)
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
    """不挂滤镜、只缩放的同一路径读数。"""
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

    print("\n2 渐变列表")
    grads = mod.list_gradients()
    ok("列表非空", len(grads) >= 1, "%d 个" % len(grads))
    names = [g.get_name() for g in grads]
    ok("名字都是非空字符串",
       all(isinstance(n, str) and n for n in names), str(names[:5]))
    cur_name = mod.current_gradient_name()
    ok("当前上下文渐变在列表里", cur_name in names,
       "cur=%r names=%s" % (cur_name, names[:5]))
    ok("列表按名字排序",
       names == sorted(names, key=lambda s: s.lower()), str(names[:5]))

    print("\n3 渐变采样")
    all_stops_ok = True
    all_pos_ok = True
    all_chan_ok = True
    for g in grads:
        stops = mod.gradient_stops(g)
        if not stops or len(stops) < 2:
            all_stops_ok = False
            continue
        if any(stops[i][0] > stops[i + 1][0] for i in range(len(stops) - 1)):
            all_pos_ok = False
        if stops[0][0] != 0.0 or stops[-1][0] != 1.0:
            all_pos_ok = False
        for p, r, gg, b in stops:
            if not (0.0 <= p <= 1.0 and 0.0 <= r <= 1.0
                    and 0.0 <= gg <= 1.0 and 0.0 <= b <= 1.0):
                all_chan_ok = False
    ok("每个渐变都采得出 ≥2 个色标", all_stops_ok)
    ok("色标位置升序且首尾 0/1", all_pos_ok)
    ok("色标通道都在 0..1", all_chan_ok)

    # 压缩：64 点线性黑白 → 只剩 2 点
    lin = [(i / 63.0, i / 63.0, i / 63.0, i / 63.0) for i in range(64)]
    comp = mod.compact_stops(lin)
    ok("线性渐变压缩到 2 个色标", len(comp) == 2,
       "len=%d" % len(comp))
    ok("压缩后端点不变",
       comp[0] == lin[0] and comp[-1] == lin[-1])
    # 中间有拐点的渐变：拐点必须留下
    bent = [(0.0, 0.0, 0.0, 0.0), (0.5, 1.0, 0.0, 0.0), (1.0, 0.0, 0.0, 1.0)]
    ok("带拐点的渐变保留拐点", len(mod.compact_stops(bent)) == 3)
    # 原色标与压缩结果逐点误差 < 1e-3
    max_err = 0.0
    for p, r, g_, b in lin:
        er, eg, eb = mod.eval_stops(comp, p)
        max_err = max(max_err, abs(er - r), abs(eg - g_), abs(eb - b))
    ok("压缩前后逐点误差 < 1e-3", max_err < 1e-3, "%.6f" % max_err)

    print("\n4 色标串 / 状态串")
    text = mod.format_stops(bent)
    back = mod.parse_stops(text)
    ok("色标串往返", len(back) == 3
       and abs(back[1][1] - 1.0) < 1e-6 and abs(back[2][3] - 1.0) < 1e-6,
       text)
    clamped = mod.parse_stops('-1:2,-3,0.5;0.5:0,0,0')
    ok("读色标串时钳位",
       abs(clamped[0][0]) < 1e-6 and abs(clamped[0][1] - 1.0) < 1e-6
       and abs(clamped[0][2]) < 1e-6 and abs(clamped[0][3] - 0.5) < 1e-6,
       str(clamped))
    ok("读不懂的色标跳过",
       mod.parse_stops('garbage;;1:1,1;0.2:0.1,0.2,0.3') ==
       [(0.2, 0.1, 0.2, 0.3)])
    ok("空串返回空表", mod.parse_stops('') == [])

    st0 = mod.blank_state()
    st0['stops'] = list(bent)
    st0['source'] = 'lab'
    st0['interp'] = 'smooth'
    st0['strength'] = 0.8
    st0['reverse'] = True
    st0['name'] = 'Red to Blue'
    s = mod.format_state(st0)
    again = mod.parse_state(s)
    ok("状态串往返一致", mod.format_state(again) == s, s)
    ok("状态串往返值一致",
       again['source'] == 'lab' and again['interp'] == 'smooth'
       and abs(again['strength'] - 0.8) < 1e-6 and again['reverse']
       and again['name'] == 'Red to Blue' and len(again['stops']) == 3,
       str(again))
    cl = mod.parse_state('g nope nope 5 1||-1:9,9,9')
    ok("状态串钳位 / 未知枚举回默认",
       cl['source'] == 'luma' and cl['interp'] == 'linear'
       and abs(cl['strength'] - 1.0) < 1e-6 and cl['reverse'],
       str(cl))
    ok("强度 0 算恒等", mod.is_identity(mod.parse_state('g luma linear 0 0|')))
    ok("强度 1 不算恒等", not mod.is_identity(mod.blank_state()))
    ok("空串 → 默认状态", mod.parse_state('')['strength'] == 1.0
       and len(mod.parse_state('')['stops']) == 2)

    print("\n5 对话框：列表与默认选中")
    card = os.path.join(ROOT, "tools", "_testcard.png")
    img = Gimp.Image.new(960, 640, Gimp.ImageBaseType.RGB)
    layer = Gimp.file_load_layer(Gimp.RunMode.NONINTERACTIVE, img,
                                 Gio.File.new_for_path(card))
    img.insert_layer(layer, None, 0)

    cfg = Cfg()
    dlg, ctx = mod.build_dialog(None, cfg, img, layer)
    dlg.show_all()
    st = ctx['state']
    ok("列表行数 = 渐变数", len(ctx['rows']) == len(grads),
       "%d vs %d" % (len(ctx['rows']), len(grads)))
    ok("默认选中当前上下文渐变", st['name'] == cur_name,
       "name=%r cur=%r" % (st['name'], cur_name))
    sel = ctx['listbox'].get_selected_row()
    ok("列表选中行与状态一致",
       sel is not None and ctx['rows'][st['name']][0] is sel)
    ok("默认色标来自该渐变",
       mod.stops_close(st['stops'], mod.gradient_stops(
           [g for g in grads if g.get_name() == cur_name][0])))
    ok("实时副本已挂上", ctx['live'] is not None
       and ctx['live'].get('layer') is not None)

    pick = [n for n in names if n != cur_name][0]
    old_stops = list(st['stops'])
    ok("切到另一个渐变", ctx['select_gradient'](pick))
    ok("状态跟着换渐变", st['name'] == pick
       and mod.stops_close(st['stops'], ctx['rows'][pick][2]),
       "name=%r" % st['name'])
    ok("选中行跟着换",
       ctx['listbox'].get_selected_row() is ctx['rows'][pick][0])
    ok("状态文字带渐变名", pick in ctx['stat_lbl'].get_text(),
       ctx['stat_lbl'].get_text())
    ctx['select_gradient'](cur_name)
    ok("切回去恢复原色标", mod.stops_close(st['stops'], old_stops))
    ok("不存在的名字选不动", not ctx['select_gradient']('__nope__')
       and st['name'] == cur_name)

    print("\n6 参数控件")
    ctx['set_source']('lab')
    ok("亮度来源写进状态且下拉同步",
       st['source'] == 'lab' and ctx['src_combo'].get_active_id() == 'lab')
    ctx['set_source']('__nope__')
    ok("未知亮度来源忽略", st['source'] == 'lab')
    ctx['set_interp']('smooth')
    ok("插值写进状态且下拉同步",
       st['interp'] == 'smooth' and ctx['int_combo'].get_active_id() == 'smooth')
    ctx['set_strength'](150)
    ok("强度夹到 100%", abs(st['strength'] - 1.0) < 1e-6
       and abs(ctx['s_scale'].get_value() - 100.0) < 1e-6
       and abs(ctx['s_num'].get_value() - 100.0) < 1e-6)
    ctx['set_strength'](-20)
    ok("强度夹到 0%", abs(st['strength']) < 1e-6
       and abs(ctx['s_scale'].get_value()) < 1e-6)
    ctx['set_strength'](50, src=ctx['s_scale'])
    ok("滑块动 → 数值框跟", abs(ctx['s_num'].get_value() - 50.0) < 1e-6
       and abs(st['strength'] - 0.5) < 1e-6)
    ctx['set_strength'](25, src=ctx['s_num'])
    ok("数值框动 → 滑块跟", abs(ctx['s_scale'].get_value() - 25.0) < 1e-6
       and abs(st['strength'] - 0.25) < 1e-6)
    ctx['set_reverse'](True)
    ok("反转写进状态且勾选同步",
       st['reverse'] and ctx['rev_chk'].get_active())
    ctx['set_reverse'](False)
    ok("取消反转", not st['reverse'] and not ctx['rev_chk'].get_active())

    print("\n7 强度 0 = 原图")
    st_id = mod.blank_state()
    st_id['strength'] = 0.0
    w, h, out = bake_rgba(img, layer, st_id, 300)
    w2, h2, plain = plain_rgba(img, layer, 300)
    ok("预览尺寸一致", (w, h) == (w2, h2))
    diff = sum(1 for a, b in zip(bytes(out), bytes(plain)) if a != b)
    ok("强度 0 逐字节等于原图", diff == 0, "%d 字节不同" % diff)

    print("\n8 映射方向")
    # 黑白渐变 + 亮度源：输出 r=g=b（纯灰阶）
    st_g = mod.blank_state()
    w, h, grey = bake_rgba(img, layer, st_g, 300)
    max_spread = 0
    for i in range(0, len(grey), 4):
        sp = max(grey[i], grey[i + 1], grey[i + 2]) - \
            min(grey[i], grey[i + 1], grey[i + 2])
        if sp > max_spread:
            max_spread = sp
    ok("黑白渐变 → 输出是纯灰阶（通道差 ≤1）", max_spread <= 1,
       "max spread=%d" % max_spread)
    # 红→蓝渐变：输出只落在红蓝连线上（g 通道≈0，r+b≈255）
    st_rb = mod.blank_state()
    st_rb['stops'] = [(0.0, 1.0, 0.0, 0.0), (1.0, 0.0, 0.0, 1.0)]
    w, h, rb = bake_rgba(img, layer, st_rb, 300)
    bad = 0
    for i in range(0, len(rb), 4):
        if rb[i + 1] > 2 or abs(rb[i] + rb[i + 2] - 255) > 3:
            bad += 1
    ok("红→蓝渐变 → 输出只在红蓝之间（g≈0, r+b≈255）",
       bad <= max(2, len(rb) // 4 // 200), "%d 个像素越界" % bad)
    # 反转：同一个渐变反转后结果互换（用 0.3 亮度附近像素看单调性）
    st_lin = mod.blank_state()
    w, h, nor = bake_rgba(img, layer, st_lin, 300)
    st_lin2 = mod.blank_state()
    st_lin2['reverse'] = True
    w, h, rev = bake_rgba(img, layer, st_lin2, 300)
    # 原图亮的像素（plain 亮度高）在正向后仍亮、反向后变暗
    bright = max(range(0, len(plain), 4),
                 key=lambda i: plain[i] + plain[i + 1] + plain[i + 2])
    dark = min(range(0, len(plain), 4),
               key=lambda i: plain[i] + plain[i + 1] + plain[i + 2])
    lb = nor[bright] + nor[bright + 1] + nor[bright + 2]
    lr = rev[bright] + rev[bright + 1] + rev[bright + 2]
    ok("反转把亮像素压暗", lb > lr + 60, "nor=%d rev=%d" % (lb, lr))
    ok("反转把暗像素提亮", rev[dark] >= nor[dark] - 1,
       "nor=%d rev=%d" % (nor[dark], rev[dark]))

    print("\n9 真像素对拍")
    # 用选中的渐变（pick）做一次映射，拿一个中间亮度像素与 Python 公式比
    st_p = mod.blank_state()
    st_p['stops'] = list(ctx['rows'][pick][2])
    st_p['source'] = 'luma'
    w, h, mapped = bake_rgba(img, layer, st_p, 300)
    idx = None
    for i in range(0, len(plain), 4):
        s_ = plain[i] + plain[i + 1] + plain[i + 2]
        if 240 < s_ < 520:
            idx = i
            break
    ok("色卡里找得到中间亮度像素", idx is not None)
    if idx is not None:
        r, g_, b = (plain[idx] / 255.0, plain[idx + 1] / 255.0,
                    plain[idx + 2] / 255.0)
        t = 0.2126 * r + 0.7152 * g_ + 0.0722 * b
        pr, pg, pb = mod.eval_stops(st_p['stops'], t)
        got = (mapped[idx] / 255.0, mapped[idx + 1] / 255.0,
               mapped[idx + 2] / 255.0)
        err = max(abs(a - b) for a, b in zip(got, (pr, pg, pb))) * 255.0
        ok("Python eval_stops 与算子烘焙结果对拍（≤3 码）", err <= 3.0,
           "err=%.2f 码 src=(%.0f,%.0f,%.0f) t=%.3f got=(%.0f,%.0f,%.0f) "
           "pred=(%.0f,%.0f,%.0f)"
           % (err, r * 255, g_ * 255, b * 255, t,
              got[0] * 255, got[1] * 255, got[2] * 255,
              pr * 255, pg * 255, pb * 255))

    print("\n10 应用成实时滤镜 + 重开读回")
    dlg.destroy()
    mod.LC.end(ctx.get('live'))
    ctx['live'] = None
    st_a = mod.blank_state()
    st_a['stops'] = list(ctx['rows'][pick][2])
    st_a['source'] = 'lab'
    st_a['interp'] = 'smooth'
    st_a['strength'] = 0.8
    st_a['reverse'] = True
    st_a['name'] = pick
    filt = mod.apply_state(layer, st_a, mod.OUTPUT_FILTER)
    ok("滤镜挂上了", mod.find_filter(layer) is not None and filt is not None)
    back = mod.load_state(layer)
    ok("参数读得回来",
       back is not None and back['source'] == 'lab'
       and back['interp'] == 'smooth'
       and abs(back['strength'] - 0.8) < 1e-6 and back['reverse'],
       str(back and {k: back[k] for k in
                     ('source', 'interp', 'strength', 'reverse')}))
    ok("色标读得回来",
       back is not None and mod.stops_close(back['stops'], st_a['stops']),
       back and len(back['stops']))
    ok("按色标反查回渐变名", back is not None and back['name'] == pick,
       "name=%r pick=%r" % (back and back['name'], pick))

    dlg2, ctx2 = mod.build_dialog(None, Cfg(), img, layer)
    dlg2.show_all()
    st2 = ctx2['state']
    ok("重开时控件带回首值",
       st2['source'] == 'lab' and st2['interp'] == 'smooth'
       and abs(st2['strength'] - 0.8) < 1e-6 and st2['reverse']
       and ctx2['src_combo'].get_active_id() == 'lab'
       and ctx2['int_combo'].get_active_id() == 'smooth'
       and abs(ctx2['s_scale'].get_value() - 80.0) < 1e-6
       and ctx2['rev_chk'].get_active(),
       str({k: st2[k] for k in ('source', 'interp', 'strength', 'reverse')}))
    ok("重开时列表选中回到那个渐变",
       st2['name'] == pick
       and ctx2['listbox'].get_selected_row() is ctx2['rows'][pick][0],
       "name=%r" % st2['name'])

    print("\n11 重置")
    ctx2['reset']()
    ok("重置回当前上下文渐变", st2['name'] == cur_name
       and ctx2['listbox'].get_selected_row() is ctx2['rows'][cur_name][0],
       "name=%r" % st2['name'])
    ok("重置回默认参数",
       st2['source'] == 'luma' and st2['interp'] == 'linear'
       and abs(st2['strength'] - 1.0) < 1e-6 and not st2['reverse']
       and ctx2['src_combo'].get_active_id() == 'luma'
       and ctx2['int_combo'].get_active_id() == 'linear'
       and abs(ctx2['s_scale'].get_value() - 100.0) < 1e-6
       and not ctx2['rev_chk'].get_active())
    ok("重置后色标是上下文渐变的",
       mod.stops_close(st2['stops'], mod.gradient_stops(
           [g for g in grads if g.get_name() == cur_name][0])))
    dlg2.destroy()
    mod.LC.end(ctx2.get('live'))
    ctx2['live'] = None

    print("\n12 参数写进 config 的属性名与量程")
    cfg3 = mod.find_filter(layer).get_config()
    mod.write_state(cfg3, mod.parse_state(
        'g avg smooth 0.6 1|X|0:0,0,0;0.5:1,0,0;1:0,0,1'))
    ok("stops 写得进 config",
       '0.5000:1.0000,0.0000,0.0000' in (cfg3.get_property('stops') or ''),
       cfg3.get_property('stops'))
    ok("strength / reverse 写得进 config",
       abs(float(cfg3.get_property('strength')) - 0.6) < 1e-6
       and bool(cfg3.get_property('reverse')),
       "%s / %s" % (cfg3.get_property('strength'),
                    cfg3.get_property('reverse')))
    rb = mod.read_state(cfg3)
    ok("write_state → read_state 往返一致",
       rb['source'] == 'avg' and rb['interp'] == 'smooth'
       and abs(rb['strength'] - 0.6) < 1e-6 and rb['reverse']
       and len(rb['stops']) == 3,
       str(rb))
    props = mod.state_props(st_a)
    ok("state_props 键名齐全",
       set(props) == {'stops', 'source', 'interp', 'reverse', 'strength'},
       str(sorted(props)))

    print("\n13 菜单路径")
    paths = proc.get_menu_paths() or []
    ok("挂在 Color/Look/Gradient Map 下",
       any('Color' in p and 'Look' in p and 'Gradient Map' in p
           for p in paths), str(paths))

    return report()


def report():
    print("\n%s  %d 条通过" % ("全部通过" if not FAIL else "失败 %d 条" % len(FAIL),
                              OK))
    for f in FAIL:
        print("  -", f)
    return 0 if not FAIL else 1


if __name__ == '__main__':
    main()
