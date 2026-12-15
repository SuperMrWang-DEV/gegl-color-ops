#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""===========================================================================
 SuperMrWang · 花招 / Tricks —— GIMP 3 Python 插件
 ---------------------------------------------------------------------------
 purpose   「一个调整层调参数做不出、但几步组合能做出」的配方集合。
           Recipes that no single adjustment layer can produce, but a short
           stack of layers with blend modes can.

 menu      SuperMrWang → Tools → 红外模拟 / 线稿提取 / 漂白 / 柔光 /
           矢量插画 / 褪色胶片（各带一个 …(UI) 对话框版本）

 为什么单独一个目录
   这一类的共同点是**跨图层**：每一步单看都是现成算子（通道混合器、黑白、
   色相/饱和度、去色、反相、模糊），高级的地方在于顺序、混合模式和不透明
   度。把它们塞进某一个单层插件的对话框里说不通，所以统一放在 Tricks 下，
   一个配方一个 PDB 过程、一个对话框。

   选中的图层会被复制成 N 份，每份挂一条**非破坏滤镜**，命名写成
   「红外 1/3 · 通道混合器」这种形式：参数随时能在图层上再改，不要了就
   整层删掉，原图一个像素都没动。

 recipes
   infrared  红外模拟：通道混合器（红 −70 / 绿 +200 / 蓝 −30）→ 黑白（滤色）
             → 色相/饱和度收彩度。来源是中文教程里流传最广的那一版参数。
   sketch    线稿提取：去色 → 反相 → 混合模式「颜色减淡」→ 高斯模糊。
             PS 里的经典四步，模糊半径就是线宽。
   bleach    漂白（Bleach Bypass）：去色层「叠加」→ 再压一层反差「柔光」。
             电影里那种高反差、低彩度的粗粝感，冲印厂跳漂白留下的味道。
   orton     柔光（Orton）：复制 → 高斯模糊 → 压白点 → 「滤色」。
             模糊层先压白点再滤色，光晕才落在中间调，不会整张糊成白。
   poster    矢量插画：去噪模糊 → 色阶分离（posterize）→ 提彩度。
             海报 / 版画那种几块平色的效果，色阶数就是「几套版」。
   faded     褪色胶片：L 通道抬黑场压白场 + 去饱和 + 偏暖。
             老照片那种发灰发黄的底子，黑不是黑、白不是白。

 note     混合模式用 GIMP 3 的新式 SCREEN / DODGE；想复刻老版本 GIMP 的算法
          可以把常量换成 *_LEGACY（两条公式在灰阶上的差别肉眼可见）。

 license   GPL-3.0-or-later，见工程根目录 LICENSE
 ==========================================================================="""

import os
import sys

import gi
gi.require_version('Gimp', '3.0')
gi.require_version('Gegl', '0.4')
from gi.repository import Gimp, GLib, GObject    # noqa: E402

_HERE = os.path.dirname(os.path.abspath(__file__))
for _cand in (os.path.join(_HERE, '_shared'),
              os.path.normpath(os.path.join(_HERE, '..', '_shared'))):
    if os.path.isdir(_cand):
        sys.path.insert(0, _cand)
        break
from lb_i18n import _            # noqa: E402
import lb_style                  # noqa: E402

MENU = "<Image>/SuperMrWang/Tools"
MENU_LAYERS = "<Layers>/SuperMrWang/Tools"

# PS 的「滤色」「颜色减淡」在这里对应 GIMP 3 的新式模式。
# 想用老算法就把这两个换成 SCREEN_LEGACY / DODGE_LEGACY。
BLEND_SCREEN = Gimp.LayerMode.SCREEN
BLEND_DODGE = Gimp.LayerMode.DODGE
BLEND_OVERLAY = Gimp.LayerMode.OVERLAY
BLEND_SOFTLIGHT = Gimp.LayerMode.SOFTLIGHT

# 去色用的通道权重：绿多、蓝少，比等权去色通透一点。6 个滑块都在 0..100。
GREY_BALANCED = {'red': 40.0, 'yellow': 60.0, 'green': 40.0,
                 'cyan': 60.0, 'blue': 20.0, 'magenta': 80.0}


# ---- 图层小工具 -------------------------------------------------------------

def _parent_of(image, drawable):
    """选中图层所在的那一层容器与序号。组里的图层要留在组里。"""
    try:
        parent = drawable.get_parent()
    except Exception:
        parent = None
    try:
        pos = image.get_item_position(drawable)
    except Exception:
        pos = 0
    return parent, max(0, pos)


def copy_above(image, src, name):
    """把 src 复制一份插到它上面（组内复制就还在组内）。

    注意 copy() **会把 src 的滤镜一起带过来**（实测 get_filters() 不为空），
    而这一版 GIMP 没有 remove_filter。所以配方里一律从**干净的原图层**复制，
    再用 move_top() 摆位置，别从上一层的成果层往下复制。
    """
    parent, pos = _parent_of(image, src)
    lay = src.copy()
    try:
        image.insert_layer(lay, parent, pos)
    except Exception:
        image.insert_layer(lay, None, 0)
    lay.set_name(name)
    return lay


def move_top(image, lay):
    """把图层挪到最上面（配方是自下而上搭的，顺序靠这个纠正）。"""
    try:
        image.reorder_item(lay, None, 0)
    except Exception:
        pass
    return lay


def add_filter(drawable, op, props, label):
    filt = Gimp.DrawableFilter.new(drawable, op, label)
    cfg = filt.get_config()
    for key, val in props.items():
        cfg.set_property(key, val)
    filt.update()
    drawable.append_filter(filt)
    return filt


def add_grey(lay, label=None, weights=None):
    """给图层挂一条黑白（六通道权重）滤镜。"""
    add_filter(lay, 'lb:rgb-domain-grayscale',
               dict(weights or GREY_BALANCED),
               label or _("Desaturate"))


def _check(image, drawable):
    if image is None or drawable is None:
        raise RuntimeError(_("Select a layer first."))
    if drawable.is_group():
        raise RuntimeError(
            _("A layer group has no pixels of its own; pick a raster layer."))


# ---- 配方：红外模拟 ---------------------------------------------------------

def apply_infrared(image, drawable, a):
    """通道混合器换通道权重 → 黑白层滤色提亮植被 → 收彩度。"""
    _check(image, drawable)
    created = []

    # 自下而上搭：先原图之上放通道混合器，再在顶部放黑白层。
    # 两层都从**原图层**复制（copy 会连滤镜一起带，别从 mix 复制）。
    mix = copy_above(image, drawable, _("红外 1/3 · 通道混合器"))
    add_filter(mix, 'lb:channel-mixer-plus',
               {'rr_gain': -0.7, 'rg_gain': 2.0, 'rb_gain': -0.3},
               _("Channel Mixer"))
    created.append(mix)

    mono = move_top(image, copy_above(image, drawable,
                                      _("红外 2/3 · 黑白（滤色）")))
    add_filter(mono, 'lb:rgb-domain-grayscale',
               {'red': a['leaf'], 'yellow': a['leaf'], 'green': 0.0,
                'cyan': a['sky'], 'blue': a['sky'], 'magenta': 0.0},
               _("Black & White"))
    add_filter(mono, 'lb:hue-saturation',
               {'saturation': a['desat']},
               _("Hue/Saturation"))
    # 注意：这一层**不能**调 set_opacity。GIMP 3 里给带滤镜的图层设不透明度，
    # 会把整条滤镜栈的效果丢掉（实测：设 1.0 也会，整层退回原始像素）。
    # 强度靠参数本身给，别用图层不透明度。
    mono.set_mode(BLEND_SCREEN)
    created.append(mono)

    return created


INFRARED = {
    'key': 'infrared',
    'proc': 'lb-plugin-tricks-infrared',
    'title': _("Infrared"),
    'menu': _("Infrared (UI)..."),
    'blurb': _("green leaves turn white, sky goes deep blue"),
    'doc': _("Simulates infrared film: swap channel weights, then screen a "
             "black-and-white layer over it so foliage blows out to white."),
    'steps': [
        _("1  copy → Channel Mixer  R −70 / G +200 / B −30"),
        _("2  copy → Black & White, blend mode Screen"),
        _("3  Hue/Saturation, pull the colour out"),
    ],
    'params': [
        {'key': 'leaf', 'label': _("Foliage"), 'lo': 0.0, 'hi': 300.0,
         'step': 5.0, 'default': 180.0,
         'tip': _("How hard the green/yellow range is pushed to white.")},
        {'key': 'desat', 'label': _("Desaturate"), 'lo': -1.0, 'hi': 0.0,
         'step': 0.05, 'default': -0.45,
         'tip': _("Saturation of the result, 0 keeps the mixed colours.")},
        {'key': 'sky', 'label': _("Sky"), 'lo': -300.0, 'hi': 0.0,
         'step': 10.0, 'default': -200.0,
         'tip': _("Weight of the cyan/blue range. More negative = darker sky "
                  "and water.")},
    ],
    'apply': apply_infrared,
}


# ---- 配方：线稿提取 ---------------------------------------------------------

def apply_sketch(image, drawable, a):
    """去色做底 → 复制一份反相 → 颜色减淡 → 高斯模糊。

    必须两层：只把「去色+反相+减淡」压在一层上，底层还是彩色照片，减淡算出来
    是粉彩而不是白纸黑线（实测：整张变成糖水片）。底层先去色，减淡才有
    「除以自己」的效果，背景才会推到纯白。
    """
    _check(image, drawable)

    base = copy_above(image, drawable, _("线稿 1/2 · 去色底"))
    add_grey(base)

    line = move_top(image, copy_above(image, drawable,
                                      _("线稿 2/2 · 反相 + 颜色减淡")))
    add_grey(line)
    add_filter(line, 'gegl:invert-gamma', {}, _("Invert"))
    add_filter(line, 'gegl:gaussian-blur',
               {'std-dev-x': a['width'], 'std-dev-y': a['width']},
               _("Blur"))
    # 这一层不能碰 set_opacity（见文件头 note）。
    line.set_mode(BLEND_DODGE)
    return [base, line]


SKETCH = {
    'key': 'sketch',
    'proc': 'lb-plugin-tricks-sketch',
    'title': _("Pencil Sketch"),
    'menu': _("Pencil Sketch (UI)..."),
    'blurb': _("desaturate, invert, colour dodge, blur"),
    'doc': _("Pulls a pencil line drawing out of a photo: desaturate a copy, "
             "invert a second copy, set it to Dodge, then blur it. The blur "
             "radius is the line weight."),
    'steps': [
        _("1  copy → Black & White (a greyscale base)"),
        _("2  copy that base → Invert, blend mode Dodge"),
        _("3  Gaussian blur — the radius is the line weight"),
    ],
    'params': [
        {'key': 'width', 'label': _("Line Weight"), 'lo': 0.5, 'hi': 15.0,
         'step': 0.5, 'default': 4.0,
         'tip': _("Blur radius. Bigger radius = fatter, softer lines.")},
    ],
    'apply': apply_sketch,
}


# ---- 配方：漂白（Bleach Bypass）---------------------------------------------

def apply_bleach(image, drawable, a):
    """去色层「叠加」→ 反差层「柔光」。

    两层都**不能**是普通模式：上面那层一旦是 NORMAL 就把下面整片盖住，
    配方等于只剩最后一层。叠加负责压彩度、拉反差，柔光再补一刀让暗部沉下去。
    """
    _check(image, drawable)

    flat = copy_above(image, drawable, _("漂白 1/2 · 去色叠加"))
    add_grey(flat)
    add_filter(flat, 'lb:hue-saturation', {'saturation': a['mute']},
               _("Hue/Saturation"))
    flat.set_mode(BLEND_OVERLAY)

    punch = move_top(image, copy_above(image, drawable,
                                       _("漂白 2/2 · 反差柔光")))
    add_filter(punch, 'lb:lab-levels',
               {'L_in_black': a['contrast'],
                'L_in_white': max(5.0, 100.0 - a['contrast'] * 0.5),
                'L_gamma': 1.0},
               _("Contrast"))
    punch.set_mode(BLEND_SOFTLIGHT)
    return [flat, punch]


BLEACH = {
    'key': 'bleach',
    'proc': 'lb-plugin-tricks-bleach',
    'title': _("Bleach Bypass"),
    'menu': _("Bleach Bypass (UI)..."),
    'blurb': _("high contrast, low colour — the lab skipped bleach"),
    'doc': _("The bleach-bypass look: a desaturated copy in Overlay flattens "
             "the colour and lifts contrast, then a second copy in Soft Light "
             "digs the shadows back in."),
    'steps': [
        _("1  copy → Black & White, blend mode Overlay"),
        _("2  Hue/Saturation — pull the colour down"),
        _("3  copy → LAB contrast, blend mode Soft Light"),
    ],
    'params': [
        {'key': 'mute', 'label': _("Colour Left"), 'lo': -1.0, 'hi': 0.0,
         'step': 0.05, 'default': -0.35,
         'tip': _("Extra desaturation on the Overlay layer. 0 keeps it "
                  "colourful, −1 is nearly grey.")},
        {'key': 'contrast', 'label': _("Black Clip"), 'lo': 0.0, 'hi': 40.0,
         'step': 1.0, 'default': 16.0,
         'tip': _("How far the L black point is clipped on the Soft Light "
                  "layer.")},
    ],
    'apply': apply_bleach,
}


# ---- 配方：柔光（Orton）-----------------------------------------------------

def apply_orton(image, drawable, a):
    """模糊 → 压白点 → 滤色。

    直接拿模糊层滤色会把整张图推向纯白（实测亮度 0.9 以上），所以先压白点
    再滤色：加进来的光落在中间调，高光不至于糊成一片。
    """
    _check(image, drawable)

    glow = copy_above(image, drawable, _("柔光 1/1 · 模糊 + 滤色"))
    add_filter(glow, 'gegl:gaussian-blur',
               {'std-dev-x': a['radius'], 'std-dev-y': a['radius']},
               _("Blur"))
    add_filter(glow, 'lb:lab-levels',
               {'L_out_black': 2.0,
                'L_out_white': max(10.0, 100.0 - 70.0 * a['glow'] / 100.0)},
               _("Glow"))
    glow.set_mode(BLEND_SCREEN)
    return [glow]


ORTON = {
    'key': 'orton',
    'proc': 'lb-plugin-tricks-orton',
    'title': _("Orton Glow"),
    'menu': _("Orton Glow (UI)..."),
    'blurb': _("dreamy halo, soft highlight bloom"),
    'doc': _("The Orton effect: blur a copy, cap its white point so the screen "
             "blend lands in the midtones, then set it to Screen. Big radius = "
             "wide halo."),
    'steps': [
        _("1  copy → Gaussian blur (the halo width)"),
        _("2  LAB Levels — cap the white point, or Screen blows out"),
        _("3  blend mode Screen"),
    ],
    'params': [
        {'key': 'radius', 'label': _("Halo Width"), 'lo': 1.0, 'hi': 80.0,
         'step': 1.0, 'default': 28.0,
         'tip': _("Blur radius of the glow layer.")},
        {'key': 'glow', 'label': _("Glow"), 'lo': 5.0, 'hi': 90.0,
         'step': 5.0, 'default': 45.0,
         'tip': _("Higher = brighter halo. This lowers the layer's white "
                  "point, which is the only safe way to soften a Screen.")},
    ],
    'apply': apply_orton,
}


# ---- 配方：矢量插画 ---------------------------------------------------------

def apply_poster(image, drawable, a):
    """去噪模糊 → posterize → 提彩度。

    先糊一下再分色阶：直接 posterize 会把噪点和 JPEG 块全部分成色块，
    画面碎成马赛克；模糊半径比色阶数更影响「像不像插画」。
    """
    _check(image, drawable)

    lay = copy_above(image, drawable, _("插画 1/1 · 色块"))
    if a['smooth'] > 0.05:
        add_filter(lay, 'gegl:gaussian-blur',
                   {'std-dev-x': a['smooth'], 'std-dev-y': a['smooth']},
                   _("Smooth"))
    # 注意是 gimp:posterize，不是 gegl:posterize —— 后者在 GEGL 里标了
    # 「隐藏」（no menu），Gimp.DrawableFilter.new 直接返回 NULL（TypeError:
    # constructor returned NULL）。GIMP 自己包了一层 gimp:posterize 才可挂。
    add_filter(lay, 'gimp:posterize',
               {'levels': max(2, int(round(a['levels'])))},
               _("Posterize"))
    add_filter(lay, 'lb:vibrance',
               {'vibrance': a['punch'], 'protect_reds': True,
                'compensate_lightness': True},
               _("Vibrance"))
    return [lay]


POSTER = {
    'key': 'poster',
    'proc': 'lb-plugin-tricks-poster',
    'title': _("Poster Illustration"),
    'menu': _("Poster Illustration (UI)..."),
    'blurb': _("flat colour blocks, screen-print feel"),
    'doc': _("Turns a photo into a few flat colour plates: soften the noise "
             "first, posterize to N levels, then push the vibrance back up so "
             "the flat blocks stay saturated."),
    'steps': [
        _("1  copy → Gaussian blur (kill the noise first)"),
        _("2  Posterize — N = how many plates"),
        _("3  Vibrance — flat blocks read as muddy without it"),
    ],
    'params': [
        {'key': 'levels', 'label': _("Colour Plates"), 'lo': 2.0, 'hi': 16.0,
         'step': 1.0, 'default': 6.0, 'int': True,
         'tip': _("Number of tonal steps per channel. 3–4 is a woodcut, 8+ is "
                  "a poster.")},
        {'key': 'smooth', 'label': _("Smoothing"), 'lo': 0.0, 'hi': 12.0,
         'step': 0.5, 'default': 3.0,
         'tip': _("Blur applied before posterizing. Too little and the noise "
                  "turns into speckles.")},
        {'key': 'punch', 'label': _("Vibrance"), 'lo': 0.0, 'hi': 80.0,
         'step': 5.0, 'default': 35.0,
         'tip': _("Colour boost after flattening; posterize alone looks "
                  "chalky.")},
    ],
    'apply': apply_poster,
}


# ---- 配方：褪色胶片 ---------------------------------------------------------

def apply_faded(image, drawable, a):
    """L 通道抬黑压白 → 去饱和 → 偏暖。

    抬黑场是「老照片」的关键：黑位离开 0，画面才有雾。压白场再来一点点，
    高光也不会刺眼。两层不必要，一条滤镜链就够。
    """
    _check(image, drawable)

    lay = copy_above(image, drawable, _("褪色 1/1 · 抬黑压白 + 偏暖"))
    add_filter(lay, 'lb:lab-levels',
               {'L_out_black': a['lift'],
                'L_out_white': max(5.0, 100.0 - a['fade']),
                'L_gamma': 1.02},
               _("Faded"))
    add_filter(lay, 'lb:hue-saturation', {'saturation': a['desat']},
               _("Hue/Saturation"))
    add_filter(lay, 'lb:color-temperature-tint',
               {'temperature': a['warm'], 'tint': 0.0},
               _("Warmth"))
    return [lay]


FADED = {
    'key': 'faded',
    'proc': 'lb-plugin-tricks-faded',
    'title': _("Faded Film"),
    'menu': _("Faded Film (UI)..."),
    'blurb': _("lifted blacks, milky highlights, warm cast"),
    'doc': _("Old-print fade: lift the L black point so nothing is truly black, "
             "pull the white point in, desaturate a little and warm the whole "
             "thing up."),
    'steps': [
        _("1  copy → LAB Levels, raise output black"),
        _("2  Hue/Saturation — take some colour out"),
        _("3  Temperature — warm it up"),
    ],
    'params': [
        {'key': 'lift', 'label': _("Black Lift"), 'lo': 0.0, 'hi': 40.0,
         'step': 1.0, 'default': 14.0,
         'tip': _("Output black of the L channel. This is the fog in the "
                  "shadows.")},
        {'key': 'fade', 'label': _("White Pull"), 'lo': 0.0, 'hi': 40.0,
         'step': 1.0, 'default': 10.0,
         'tip': _("How far the output white point drops below 100.")},
        {'key': 'desat', 'label': _("Desaturate"), 'lo': -1.0, 'hi': 0.0,
         'step': 0.05, 'default': -0.28,
         'tip': _("Global saturation change; old prints lose colour first in "
                  "the highlights.")},
        {'key': 'warm', 'label': _("Warmth"), 'lo': -40.0, 'hi': 40.0,
         'step': 1.0, 'default': 14.0,
         'tip': _("Positive warms (yellow), negative cools (blue).")},
    ],
    'apply': apply_faded,
}


RECIPES = [INFRARED, SKETCH, BLEACH, ORTON, POSTER, FADED]
BY_PROC = dict((r['proc'], r) for r in RECIPES)
BY_KEY = dict((r['key'], r) for r in RECIPES)


def default_state(recipe):
    return dict((p['key'], p['default']) for p in recipe['params'])


def state_from_args(recipe, config):
    st = default_state(recipe)
    for p in recipe['params']:
        try:
            st[p['key']] = float(config.get_property(p['key']))
        except Exception:
            pass
    return st


# ---- 对话框 -----------------------------------------------------------------

def build_dialog(recipe, image, drawable, st0, run_modal=True):
    """建出参数框。

    run_modal=False 时不进 dlg.run()，直接把 (dlg, rows) 交回去 —— 站点截图
    脚本要的是一棵能 draw 的控件树，模态循环会把它卡住。
    """
    gi.require_version('Gtk', '3.0')
    from gi.repository import Gtk

    st = dict(st0)
    dlg = Gtk.Dialog.new()
    dlg.set_title(_("Tricks · %s") % recipe['title'])
    dlg.add_button(_("_Cancel"), Gtk.ResponseType.CANCEL)
    dlg.add_button(_("_Apply"), Gtk.ResponseType.OK)
    dlg.set_default_response(Gtk.ResponseType.OK)
    dlg.set_resizable(False)
    lb_style.skin_dialog(dlg)

    outer = Gtk.Box.new(Gtk.Orientation.VERTICAL, 12)
    outer.set_border_width(16)
    dlg.get_content_area().add(outer)

    head = Gtk.Box.new(Gtk.Orientation.HORIZONTAL, 10)
    title = Gtk.Label.new()
    title.set_markup("<b>%s</b>" % GLib.markup_escape_text(recipe['title']))
    head.add(title)
    hint = Gtk.Label.new(recipe['blurb'])
    hint.set_valign(Gtk.Align.END)
    hint.get_style_context().add_class('dim-label')
    head.add(hint)
    outer.add(head)

    # 图层栈示意：先让人看清会多出哪几层，再谈参数。
    stack = lb_style.card(4)
    for line in recipe['steps']:
        lab = Gtk.Label.new(line)
        lab.set_xalign(0.0)
        stack.add(lab)
    outer.add(stack)

    grid = Gtk.Grid.new()
    grid.set_column_spacing(10)
    grid.set_row_spacing(10)
    outer.add(grid)

    rows = []
    for i, p in enumerate(recipe['params']):
        lab = Gtk.Label.new(p['label'])
        lab.set_xalign(0.0)
        grid.attach(lab, 0, i, 1, 1)
        scale = Gtk.Scale.new_with_range(
            Gtk.Orientation.HORIZONTAL, p['lo'], p['hi'], p['step'])
        scale.set_value(st[p['key']])
        scale.set_size_request(220, -1)
        scale.set_draw_value(True)
        scale.set_value_pos(Gtk.PositionType.RIGHT)
        # 小数位看整个区间的量级，不能只看上界：天空是 −300…0，上界 0 会
        # 让「−200」显示成「−200.00」，而彩度 −1…0 又确实需要两位。
        if max(abs(p['lo']), abs(p['hi'])) <= 1.0:
            scale.set_digits(2)
        else:
            scale.set_digits(0)
        if p.get('tip'):
            scale.set_tooltip_text(p['tip'])
        grid.attach(scale, 1, i, 1, 1)
        rows.append((p['key'], scale))

    note = Gtk.Label.new(
        _("Each step becomes its own layer with a live filter, so you can "
          "re-open it or delete a single step afterwards. The original layer "
          "is left untouched."))
    note.set_line_wrap(True)
    note.set_max_width_chars(46)
    note.set_xalign(0.0)
    note.get_style_context().add_class('dim-label')
    outer.add(note)

    def on_reset(_btn):
        for key, scale in rows:
            scale.set_value(dict((p['key'], p['default'])
                                 for p in recipe['params'])[key])

    reset = Gtk.Button.new_with_label(_("Reset"))
    reset.connect('clicked', on_reset)
    dlg.get_action_area().pack_start(reset, False, False, 0)

    dlg.show_all()
    if not run_modal:
        return dlg, rows
    lb_style.attach_dialog(dlg, recipe.get('proc', 'lb-plugin-tricks'))
    ok = bool(dlg.run())
    for key, scale in rows:
        st[key] = float(scale.get_value())
    dlg.destroy()
    return ok, st


def show_dialog(recipe, image, drawable, st0):
    return build_dialog(recipe, image, drawable, st0)


# ---- 过程注册 ---------------------------------------------------------------

def add_args(procedure, recipe):
    for p in recipe['params']:
        tip = p.get('tip') or ""
        if p.get('int'):
            # posterize 的 levels 是整数，给 double 进去 GEGL 会自己取整，
            # 但 PDB 里写着 6.0 不好看，也挡不住 6.5。
            procedure.add_int_argument(
                p['key'], p['label'], tip,
                int(p['lo']), int(p['hi']), int(p['default']),
                GObject.ParamFlags.READWRITE)
        else:
            procedure.add_double_argument(
                p['key'], p['label'], tip,
                p['lo'], p['hi'], p['default'], GObject.ParamFlags.READWRITE)


class TricksPlugin(Gimp.PlugIn):

    def do_set_i18n(self, procname):
        return True, 'gegl-color-ops', None

    def do_query_procedures(self):
        return [r['proc'] for r in RECIPES]

    def do_create_procedure(self, name):
        recipe = BY_PROC.get(name)
        if recipe is None:
            return None
        procedure = Gimp.ImageProcedure.new(
            self, name, Gimp.PDBProcType.PLUGIN, self.run, recipe)
        procedure.set_image_types("RGB*, GRAY*")
        procedure.set_sensitivity_mask(Gimp.ProcedureSensitivityMask.DRAWABLE)
        procedure.set_attribution("SuperMrWang", "SuperMrWang", "2026")

        procedure.set_menu_label(recipe['menu'])
        procedure.add_menu_path(MENU)
        procedure.add_menu_path(MENU_LAYERS)

        procedure.set_documentation(recipe['doc'], recipe['doc'], name)
        add_args(procedure, recipe)
        return procedure

    def run(self, procedure, run_mode, image, drawables, config, data):
        recipe = data if isinstance(data, dict) else None
        if recipe is None:
            recipe = BY_PROC.get(procedure.get_name())
        if image is None or not drawables or recipe is None:
            return procedure.new_return_values(
                Gimp.PDBStatusType.CALLING_ERROR,
                GLib.Error(_("Select a layer first.")))

        drawable = drawables[0]
        st = state_from_args(recipe, config)
        if run_mode == Gimp.RunMode.INTERACTIVE:
            ok, st = show_dialog(recipe, image, drawable, st)
            if not ok:
                return procedure.new_return_values(
                    Gimp.PDBStatusType.CANCEL, None)

        image.undo_group_start()
        try:
            created = recipe['apply'](image, drawable, st)
            try:
                image.set_selected_layers([created[-1]])
            except Exception:
                pass
        except Exception as exc:
            Gimp.message("tricks: %s" % exc)
            return procedure.new_return_values(
                Gimp.PDBStatusType.EXECUTION_ERROR, GLib.Error(str(exc)))
        finally:
            image.undo_group_end()

        Gimp.displays_flush()
        return procedure.new_return_values(
            Gimp.PDBStatusType.SUCCESS, GLib.Error())


if __name__ == '__main__':
    Gimp.main(TricksPlugin.__gtype__, sys.argv)
