# -*- coding: utf-8 -*-
"""把「一键换天」的效果做成对比条（原图 → 结果），不是对话框截图。

    "D:/fastsoftware/GIMP 3/bin/gimp-console-3.2.exe" -i -c -d -f \
        --batch-interpreter=python-fu-eval \
        -b "exec(open(r'<repo>/tools/shot_sky_replace.py').read())" --quit

为什么不截参数框：这支插件用的是 GimpUi.ProcedureDialog（参数全在 PDB 上
自动生成），gimp-console 里没有主窗口，构造不出真的对话框；硬画一个假的
反而误导人。换天这件事的价值也全在结果上，于是走 `kind: "effect"` 那条路。

样图刻意做成「远处山脊 + 一排细云杉 + 渐变蓝天」：细树是边缘去污唯一
看得出差别的地方，纵向渐变蓝天是检验自适应容差的场景。

输出 tools/site/plugin-shots/sky-replace/shot.png，950×323（两格 460×307）。
"""
import importlib.util
import locale
import os
import sys

for _loc in ("Chinese_China.936", "zh_CN.UTF-8", "zh_CN"):
    try:
        locale.setlocale(locale.LC_ALL, _loc)
        break
    except locale.Error:
        continue

import cairo
import gi
gi.require_version('Gimp', '3.0')
gi.require_version('Gtk', '3.0')
from gi.repository import Gimp, Gegl, Gio

ROOT = os.environ.get("LB_REPO") or \
    r"C:\Users\Administrator\WorkBuddy\2026-11-10-21-12-59\SuperMrWang"
OUTDIR = os.path.join(ROOT, "tools", "site", "plugin-shots", "sky-replace")
CELL_W, CELL_H = 460, 307
GAP, PAD = 14, 8

spec = importlib.util.spec_from_file_location(
    "sky_replace", os.path.join(ROOT, "plugin", "sky-replace", "sky-replace.py"))
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)


# ---- cairo 与 GIMP 之间的搬运 ------------------------------------------------

def surface_to_rgba(surf, w, h):
    """cairo ARGB32（小端就是 BGRA）→ RGBA bytes。"""
    src = bytes(surf.get_data())
    out = bytearray(w * h * 4)
    out[0::4] = src[2::4]
    out[1::4] = src[1::4]
    out[2::4] = src[0::4]
    out[3::4] = b"\xff" * (w * h)
    return bytes(out)


def surface_from_rgba(rgba, w, h):
    """RGBA bytes → cairo ImageSurface。"""
    src = bytearray(rgba)
    bgra = bytearray(len(src))
    bgra[0::4] = src[2::4]
    bgra[1::4] = src[1::4]
    bgra[2::4] = src[0::4]
    bgra[3::4] = src[3::4]
    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, w, h)
    surf.flush()
    buf = surf.get_data()
    mv = memoryview(buf)
    mv[:] = bytes(bgra)
    surf.mark_dirty()
    surf.flush()
    return surf


def rgba_of(layer):
    w, h = layer.get_width(), layer.get_height()
    raw = layer.get_buffer().get(Gegl.Rectangle.new(0, 0, w, h), 1.0,
                                 "R'G'B'A u8", Gegl.AbyssPolicy.NONE)
    return w, h, bytes(bytearray(raw))


# ---- 样图 --------------------------------------------------------------------

def draw_scene(w=CELL_W, h=CELL_H):
    """渐变蓝天 + 远山 + 近草坡 + 一排细云杉。"""
    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, w, h)
    cr = cairo.Context(surf)
    horizon = int(h * 0.58)

    sky = cairo.LinearGradient(0, 0, 0, horizon)
    sky.add_color_stop_rgb(0.00, 0.13, 0.28, 0.46)
    sky.add_color_stop_rgb(0.55, 0.33, 0.55, 0.73)
    sky.add_color_stop_rgb(1.00, 0.68, 0.79, 0.87)
    cr.set_source(sky)
    cr.rectangle(0, 0, w, horizon)
    cr.fill()

    # 远山：两层，越远越淡（空气透视）
    cr.set_source_rgb(0.42, 0.50, 0.58)
    cr.move_to(0, horizon)
    for i, (px, py) in enumerate([(0.10, 0.82), (0.26, 1.00), (0.42, 0.86),
                                  (0.58, 1.02), (0.74, 0.88), (0.90, 1.00),
                                  (1.00, 0.90)]):
        cr.line_to(px * w, px * 0 + horizon - (py - 0.80) * h * 0.55)
    cr.line_to(w, horizon)
    cr.close_path()
    cr.fill()

    cr.set_source_rgb(0.22, 0.31, 0.30)
    cr.move_to(0, horizon)
    for px, py in [(0.00, 0.94), (0.18, 1.02), (0.36, 0.93), (0.52, 1.04),
                   (0.70, 0.95), (0.86, 1.03), (1.00, 0.96)]:
        cr.line_to(px * w, horizon - (py - 0.90) * h * 0.22)
    cr.line_to(w, horizon)
    cr.close_path()
    cr.fill()

    # 草地
    ground = cairo.LinearGradient(0, horizon, 0, h)
    ground.add_color_stop_rgb(0.0, 0.28, 0.40, 0.20)
    ground.add_color_stop_rgb(1.0, 0.13, 0.22, 0.10)
    cr.set_source(ground)
    cr.rectangle(0, horizon - 4, w, h - horizon + 4)
    cr.fill()

    # 一排细云杉：锥形，每一棵顶点稍微截平（真实云杉顶端也不是一根针）。
    # 顶成 0 宽的话树尖只有 1 px，抗锯齿像素一半是旧天空，任何分割都留
    # 一个小亮点——那不是插件的错，但截图里看着像。
    for i in range(9):
        cx = 26 + i * 52 + (i % 3) * 5
        top = horizon - 38 - (i % 4) * 9
        half = 4.4 + (i % 3) * 0.9
        tip = 1.1
        cr.set_source_rgb(0.09, 0.16, 0.11)
        cr.move_to(cx - tip, top)
        cr.line_to(cx + tip, top)
        cr.line_to(cx + half, horizon + 3)
        cr.line_to(cx - half, horizon + 3)
        cr.close_path()
        cr.fill()

    # 草坡上的一点纵向纹理，避免整块死平
    cr.set_source_rgba(0.55, 0.62, 0.35, 0.16)
    for i in range(70):
        x = (i * 37 % w) + (i % 5)
        y = horizon + 8 + (i * 53 % (h - horizon - 10))
        cr.rectangle(x, y, 1.4, 3.0 + (i % 4))
    cr.fill()
    surf.flush()
    return surf


def draw_sky(w=520, h=380):
    """落日天空：紫蓝到橙的纵向渐变 + 三条云带 + 一点日晕。"""
    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, w, h)
    cr = cairo.Context(surf)
    g = cairo.LinearGradient(0, 0, 0, h)
    g.add_color_stop_rgb(0.00, 0.16, 0.15, 0.34)
    g.add_color_stop_rgb(0.42, 0.55, 0.26, 0.36)
    g.add_color_stop_rgb(0.72, 0.90, 0.47, 0.28)
    g.add_color_stop_rgb(1.00, 0.98, 0.74, 0.42)
    cr.set_source(g)
    cr.paint()

    glow = cairo.RadialGradient(w * 0.68, h * 0.78, 4, w * 0.68, h * 0.78, h * 0.55)
    glow.add_color_stop_rgba(0.0, 1.0, 0.86, 0.60, 0.85)
    glow.add_color_stop_rgba(1.0, 1.0, 0.80, 0.50, 0.0)
    cr.set_source(glow)
    cr.paint()

    # 云带就不画了：实心椭圆是一圈硬边，叠层会出同心环，径向渐变压在
    # 被压扁 8 倍的椭圆上几乎看不见。样图要说明的是「换天 + 边缘」，
    # 一条干净的渐变比三团假云更不分散注意力。
    surf.flush()
    return surf


def make_photo_layer(img, surf):
    w, h = surf.get_width(), surf.get_height()
    lay = Gimp.Layer.new(img, "DSC_2187.NEF", w, h, Gimp.ImageType.RGBA_IMAGE,
                         100.0, Gimp.LayerMode.NORMAL)
    img.insert_layer(lay, None, 0)
    lay.get_buffer().set(Gegl.Rectangle.new(0, 0, w, h), "R'G'B'A u8",
                         surface_to_rgba(surf, w, h))
    lay.get_buffer().flush()
    return lay


def write_png(rgba, w, h, path):
    surf = surface_from_rgba(rgba, w, h)
    surf.write_to_png(path)
    return path


# ---- 跑一遍换天 --------------------------------------------------------------

scene = draw_scene()
img = Gimp.Image.new(CELL_W, CELL_H, Gimp.ImageBaseType.RGB)
photo = make_photo_layer(img, scene)

sky_rgba = surface_to_rgba(draw_sky(), 520, 380)
SKY_PNG = os.path.join(ROOT, "tools", "_sky_shot.png")
write_png(sky_rgba, 520, 380, SKY_PNG)

mod.sky_replace(img, photo, Gio.File.new_for_path(SKY_PNG),
                threshold=0.15, edge=1, feather=1.5,
                match_brightness=True, save_mask_channel=False,
                auto_threshold=True, decontaminate=0.8, match_contrast=0.6,
                relight=0.7, relight_mode=0, sky_scale=100.0,
                sky_shift_x=0.0, sky_shift_y=0.0)
print("layers", [l.get_name() for l in img.get_layers()])

dup = img.duplicate()
flat = dup.flatten()
_rw, _rh, res_rgba = rgba_of(flat)
dup.delete()

# ---- 拼对比条 ----------------------------------------------------------------

W = CELL_W * 2 + GAP + PAD * 2
H = CELL_H + PAD * 2
out = cairo.ImageSurface(cairo.FORMAT_ARGB32, W, H)
cr = cairo.Context(out)
cr.set_source_rgb(0.07, 0.07, 0.09)
cr.paint()

for i, rgba in enumerate([surface_to_rgba(scene, CELL_W, CELL_H), res_rgba]):
    x = PAD + i * (CELL_W + GAP)
    cr.save()
    cr.rectangle(x, PAD, CELL_W, CELL_H)
    cr.clip()
    cr.set_source_surface(surface_from_rgba(rgba, CELL_W, CELL_H), x, PAD)
    cr.paint()
    cr.restore()
    cr.set_source_rgba(1, 1, 1, 0.10)
    cr.set_line_width(0.5)
    cr.rectangle(x + 0.25, PAD + 0.25, CELL_W - 0.5, CELL_H - 0.5)
    cr.stroke()

os.makedirs(OUTDIR, exist_ok=True)
path = os.path.join(OUTDIR, "shot.png")
out.write_to_png(path)
print("wrote", path, W, "x", H, os.path.getsize(path) // 1024, "KB")

try:
    os.remove(SKY_PNG)
except OSError:
    pass
img.delete()
