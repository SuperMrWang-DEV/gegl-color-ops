# -*- coding: utf-8 -*-
"""真 GIMP 回归：色彩均衡器对话框与 lb:lch-pull 滤镜接线。

    "D:/fastsoftware/GIMP 3/bin/gimp-console-3.2.exe" -i -c -d -f \
        --batch-interpreter=python-fu-eval \
        -b "exec(open(r'<repo>/tools/check_color_equalizer_gimp.py').read())" --quit

验六件事：
  1 对话框贴皮齐全（lb-dialog / header / 三条长条 / 节点位置 / 提示）
  2 打开即插实时副本，改节点后副本滤镜的 curves 跟着变，原层零改动
  3 三条曲线的读数与节点值对得上（色相 ±180 / 饱和 ±100 / 明度 ±50）
  4 节点位置整组平移后曲线跟着转；重置全部回到恒等
  5 应用后是图层上的 lb:lch-pull 活滤镜，寄生数据能读回状态
  6 实际出像素：恒等逐字节不变；红色像素拉高饱和后更红；烘焙后滤镜消失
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
import cairo  # noqa: E402

Gegl.init()

ROOT = os.environ.get("LB_REPO") or \
    r"C:\Users\Administrator\WorkBuddy\2026-11-10-21-12-59\SuperMrWang"
SHARED = os.path.join(ROOT, "plugin", "_shared")
if SHARED not in sys.path:
    sys.path.insert(0, SHARED)
import equalizer_math as EM  # noqa: E402

PASS = 0
FAIL = []


def report(label, ok, detail=""):
    global PASS
    if ok:
        PASS += 1
        print("  PASS  %-58s %s" % (label, detail))
    else:
        FAIL.append("%s（%s）" % (label, detail))
        print("  FAIL  %-58s %s" % (label, detail))


def load_mod():
    p = os.path.join(ROOT, "plugin", "color-equalizer", "color-equalizer.py")
    spec = importlib.util.spec_from_file_location("lb_color_equalizer", p)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class Cfg(object):
    def __init__(self):
        self.vals = {"params": "", "output": "filter"}

    def get_property(self, name):
        return self.vals.get(name)

    def set_property(self, name, value):
        self.vals[name] = value


def make_image(w=96, h=64, colour=None):
    img = Gimp.Image.new(w, h, Gimp.ImageBaseType.RGB)
    lay = Gimp.Layer.new(img, "base", w, h, Gimp.ImageType.RGBA_IMAGE,
                         100.0, Gimp.LayerMode.NORMAL)
    img.insert_layer(lay, None, 0)
    if colour is None:
        buf = bytearray()
        for y in range(h):
            for x in range(w):
                buf.extend((int(255 * x / (w - 1)),
                            int(255 * y / (h - 1)),
                            int(255 * (1 - x / float(w - 1))), 255))
        raw = bytes(buf)
    else:
        raw = bytes(colour) * (w * h)
    lay.get_buffer().set(Gegl.Rectangle.new(0, 0, w, h), "R'G'B'A u8", raw)
    lay.get_buffer().flush()
    img.set_selected_layers([lay])
    return img, lay, raw


def pixels(layer):
    w, h = layer.get_width(), layer.get_height()
    raw = layer.get_buffer().get(Gegl.Rectangle.new(0, 0, w, h), 1.0,
                                 "R'G'B'A u8", Gegl.AbyssPolicy.NONE)
    return bytes(bytearray(raw))


def pump(n=6):
    for _ in range(n):
        while Gtk.events_pending():
            Gtk.main_iteration_do(False)


def live_layer(img):
    for l in img.get_layers():
        if l.get_name() == "__lb_live_canvas__":
            return l
    return None


def main():
    mod = load_mod()
    img, lay, base_px = make_image()
    cfg = Cfg()

    print("[1] 对话框结构")
    dlg, ctx = mod.build_dialog(None, cfg, img, lay)
    dlg.show_all()
    pump()
    report("标题是 色彩均衡器", dlg.get_title() == "色彩均衡器", dlg.get_title())
    report("对话框带 lb-dialog 类",
           dlg.get_style_context().has_class("lb-dialog"))
    report("三条长条都建出来", len(ctx["strips"]) == 3, list(ctx["strips"]))
    report("色相 / 饱和 / 明度三条齐全",
           set(ctx["strips"]) == {"h", "s", "l"})
    report("节点位置滑块范围 ±22.5",
           abs(ctx["pos_scale"].get_adjustment().get_lower() + 22.5) < 1e-9
           and abs(ctx["pos_scale"].get_adjustment().get_upper() - 22.5) < 1e-9)
    report("底栏提示存在", ctx["hint"].get_text() != "")

    print("\n[2] 自绘长条能画出来")
    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, 560, 96)
    cr = cairo.Context(surf)
    drew = True
    try:
        mod._draw_strip(cr, 560, 96, "s", ctx["state"], active_id=2)
        surf.flush()
        raw = bytes(surf.get_data())
        drew = len(set(raw)) > 50
    except Exception as exc:
        report("_draw_strip 抛错", False, repr(exc))
        drew = False
    report("彩虹底 + 曲线 + 节点画出多色画面", drew)

    print("\n[3] 打开即实时预览，改节点只动副本")
    copy = live_layer(img)
    report("插了实时副本", copy is not None)
    report("副本原层无滤镜", len(lay.get_filters()) == 0)
    orig_px = pixels(lay)
    report("原层像素未变", orig_px == base_px)

    ctx["set_node"]("h", 0, 30)
    ctx["set_node"]("s", 2, -60)
    ctx["set_node"]("l", 4, 20)
    ctx["set_pos"](-7.5)
    ctx["refresh"]()
    pump(2)
    st = ctx["state"]
    report("状态记下三个节点", st["h"][0] == 30 and st["s"][2] == -60
           and st["l"][4] == 20)
    report("平移记到状态", st["pos"] == -7.5)
    hs = EM.node_hues(st)
    report("节点随平移绕到 352.5°", abs(hs[0] - 352.5) < 1e-9, hs)
    props = EM.state_props(st)
    for kind, idx, want in (("h", 0, 30.0), ("s", 2, -60.0), ("l", 4, 20.0)):
        got = EM.value_at(st, kind, hs[idx])
        report("%s 曲线在节点 %d 读数 = %g" % (kind, idx, want),
               abs(got - want) < 1e-9, got)
    flaps = [f for f in (copy.get_filters() if copy else [])]
    report("副本上挂着 lb:lch-pull",
           any(f.get_operation_name() == "lb:lch-pull" for f in flaps))
    cf = mod.find_filter(copy) if copy else None
    report("副本滤镜 curves = 状态曲线串",
           cf is not None and
           cf.get_config().get_property("curves") == props["curves"])
    report("同步后原层仍无滤镜且像素不变",
           len(lay.get_filters()) == 0 and pixels(lay) == base_px)

    print("\n[4] 拖动换算 / 重置全部")
    ctx["set_node_from_y"]("s", 1, 0.0, 96.0)
    report("拖到顶 = +100", st["s"][1] == 100.0, st["s"][1])
    ctx["set_node_from_y"]("s", 1, 96.0, 96.0)
    report("拖到底 = −100", st["s"][1] == -100.0, st["s"][1])
    ctx["set_node_from_y"]("h", 3, 48.0, 96.0)
    report("拖到中线 = 0", abs(st["h"][3]) < 1e-9, st["h"][3])
    ctx["set_pos"](99)
    report("平移夹到 +22.5", st["pos"] == 22.5, st["pos"])
    ctx["reset_all"]()
    report("全部重置后恒等", EM.is_identity(st) and st["pos"] == 0.0)
    ctx["refresh"]()
    pump(2)
    cf = mod.find_filter(copy) if copy else None
    report("重置后副本滤镜回到中线曲线",
           cf is not None and
           cf.get_config().get_property("curves") ==
           EM.curves_string(EM.blank_state()))

    # 关窗：副本消失，原层不动
    LC = mod.LC
    LC.end(ctx.get("live"))
    ctx["live"] = None
    dlg.destroy()
    pump(2)
    report("收尾后副本层消失", live_layer(img) is None)
    report("收尾后原层像素仍不变", pixels(lay) == base_px)

    print("\n[5] 应用为活滤镜 + 读回")
    st2 = EM.blank_state()
    EM.set_node(st2, "s", 0, 100)       # 红色（0°）饱和度拉满
    EM.set_node(st2, "l", 2, -20)       # 120° 黄绿压暗
    st2["pos"] = 5.0
    filt = mod.apply_state(lay, st2, "filter")
    report("返回滤镜对象", filt is not None)
    report("原层多了一条 lb:lch-pull",
           len(lay.get_filters()) == 1 and
           lay.get_filters()[0].get_operation_name() == "lb:lch-pull")
    report("滤镜 curves = st2 曲线串",
           lay.get_filters()[0].get_config().get_property("curves") ==
           EM.curves_string(st2))
    back = mod.load_state(lay)
    report("寄生数据读回状态",
           EM.format_state(back) == EM.format_state(st2),
           EM.format_state(back))
    report("已有寄生数据时优先于曲线兜底",
           back["pos"] == 5.0 and back["s"][0] == 100.0)

    # 再调一次：同一枚滤镜原地更新，不叠第二条
    EM.set_node(st2, "s", 0, 50)
    mod.apply_state(lay, st2, "filter")
    report("再次应用不叠滤镜", len(lay.get_filters()) == 1)
    report("滤镜曲线已更新",
           lay.get_filters()[0].get_config().get_property("curves") ==
           EM.curves_string(st2))
    img.delete()

    print("\n[6] 实际像素：恒等不变、红色更红、烘焙去掉滤镜")
    # 恒等 + 烘焙：逐字节不变，且不建滤镜
    img, lay, base_px = make_image(16, 8, (180, 80, 80, 255))
    f0 = mod.apply_state(lay, EM.blank_state(), "replace")
    report("恒等状态不建滤镜", f0 is None and len(lay.get_filters()) == 0)
    report("恒等像素逐字节不变", pixels(lay) == base_px)
    img.delete()

    # 非恒等：红色 0° 节点 +100 饱和 → R 升、G/B 降
    img, lay, base_px = make_image(16, 8, (180, 80, 80, 255))
    st3 = EM.blank_state()
    EM.set_node(st3, "s", 0, 100)
    mod.apply_state(lay, st3, "replace")
    got = pixels(lay)
    r0, g0, b0 = got[0], got[1], got[2]
    report("烘焙后滤镜已合并（无残留）", len(lay.get_filters()) == 0)
    report("拉高红区饱和后红色通道更高", r0 > 180, (r0, g0, b0))
    report("同时绿 / 蓝通道更低", g0 < 80 and b0 < 80, (r0, g0, b0))
    report("像素确实变了", got != base_px)
    img.delete()

    # 同一张图，同一个节点 -100 饱和 → 红色通道降低、向灰收
    img, lay, base_px = make_image(16, 8, (180, 80, 80, 255))
    st4 = EM.blank_state()
    EM.set_node(st4, "s", 0, -100)
    mod.apply_state(lay, st4, "replace")
    got = pixels(lay)
    r0, g0, b0 = got[0], got[1], got[2]
    report("降红区饱和后红色通道更低", r0 < 180, (r0, g0, b0))
    report("降饱和后向中性靠拢", (r0 - g0) < (180 - 80), (r0, g0, b0))
    img.delete()

    # 曲线串兜底：没有寄生数据时也能从 lb:lch-pull 滤镜读回节点
    img, lay, _ = make_image(8, 8, (120, 120, 120, 255))
    st5 = EM.blank_state()
    EM.set_node(st5, "l", 0, 20)
    EM.set_node(st5, "s", 0, -40)
    st6 = mod.apply_state(lay, st5, "filter")
    # 抹掉寄生数据，模拟曲线插件建的滤镜
    try:
        from gi.repository import Gimp as _G
        _G.Item.detach_parasite(lay, mod.STATE_PARASITE)
    except Exception:
        try:
            lay.detach_parasite(mod.STATE_PARASITE)
        except Exception:
            pass
    rec = mod.load_state(lay)
    report("无寄生数据时从曲线读回（pos=0 近似）",
           abs(rec["l"][0] - 20.0) < 1.0 and abs(rec["s"][0] + 40.0) < 1.0,
           "%s / %s" % (rec["l"][0], rec["s"][0]))
    img.delete()

    print("\n%s  OK  %d assertions" % ("PASS" if not FAIL else "FAIL", PASS))
    if FAIL:
        print("失败项：")
        for f in FAIL:
            print("  -", f)
        raise SystemExit(1)


if __name__ == "__main__":
    main()
