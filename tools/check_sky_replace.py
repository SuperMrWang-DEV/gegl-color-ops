# -*- coding: utf-8 -*-
"""回归：一键换天插件（plugin/sky-replace/sky-replace.py）。

    "D:/fastsoftware/GIMP 3/bin/gimp-console-3.2.exe" -i -c -d -f \
        --batch-interpreter=python-fu-eval \
        -b "exec(open(r'<repo>/tools/check_sky_replace.py').read())" --quit

必须跑在 GIMP 的 Python 里（要 Gimp 的 GI 绑定）。检查四组：

A. 老行为（不能回退）
  1. 分层位置：天空图层插在照片图层正上方，且带图层蒙版（照片不透明，
     插到下方会被完全盖住——这是第一版踩过的坑）；
  2. Sky Mask 通道被保存，名字可查；关掉开关时不保存；
  3. 换天像素：天空区变成新天空（橙色），地面和楼体逐字节不变；
  4. 亮度匹配：新天空 VALUE 均值被 gamma 拉到与原天空一致；
  5. match_brightness=False 时跳过 gamma，新天空保持原始亮度；
  6. 整张纯色图：泛洪会选中全部画布 → 换天成功覆盖全图（正确行为）；
  7. 顶部无有效天空（1px 条纹）：顶行覆盖率不足 → 明确报错；
  8. cover 缩放：天空图比画布小也能放大铺满并居中裁切；
  9. 直方图刻度：GIMP 3.2 的 histogram 均值 = 255·enc_srgb(v)。

B. 数学层（纯函数，不碰 GIMP）
  天空度打分、种子筛选、自适应容差、去污小样、衰减 LUT、对比度端点。

C. 新功能
  10. 自动容差：手填一个错到离谱的 threshold 会失败，自动能救回来；
  11. 边缘去污：边界内侧的「蓝味」被洗向实心前景色；
  12. 对比度匹配：match_contrast=1 时新天空标准差被压向旧天空；
  13. 前景重打光：靠近天际线的地面被压暗，远处几乎不动；
  14. 天空缩放/平移：偏移量按画布百分比换算正确。
"""
import os
import math
import importlib.util

import gi
gi.require_version('Gimp', '3.0')
from gi.repository import Gimp, Gegl, Gio


def _find_repo():
    cands = []
    try:
        cands.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    except NameError:
        pass
    cwd = os.getcwd()
    cands += [cwd, os.path.join(cwd, "SuperMrWang"),
              os.path.join(cwd, "..", "SuperMrWang")]
    for c in cands:
        if os.path.exists(os.path.join(c, "plugin", "sky-replace", "sky-replace.py")):
            return os.path.abspath(c)
    raise SystemExit("找不到仓库根目录：请在 <repo> 或 <repo>/tools 下运行")


REPO = _find_repo()
PLUG = os.path.join(REPO, "plugin", "sky-replace", "sky-replace.py")

spec = importlib.util.spec_from_file_location("sky_replace_plugin", PLUG)
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)
SM = mod.SM

FAIL = []
TOTAL = [0]


def _tick():
    TOTAL[0] += 1


def check(label, got, want):
    _tick()
    ok = got == want
    print("%-44s got=%-24s want=%-24s %s" % (label, got, want, "OK" if ok else "FAIL"))
    if not ok:
        FAIL.append(label)


def check_close(label, got, want, tol):
    _tick()
    ok = abs(got - want) <= tol
    print("%-44s got=%-24s want=%-24s ±%s %s"
          % (label, round(got, 2), round(want, 2), tol, "OK" if ok else "FAIL"))
    if not ok:
        FAIL.append(label)


def check_true(label, cond, detail=""):
    _tick()
    print("%-44s got=%-24s want=%-24s %s"
          % (label, str(cond) + (" " + detail if detail else ""), "True",
             "OK" if cond else "FAIL"))
    if not cond:
        FAIL.append(label)


def enc255(v):
    """GIMP 3.2 histogram 均值刻度：255·enc_srgb(v/255)，v 是 set_rgba 的 0..1 值"""
    x = v / 255.0
    return 255.0 * (1.055 * x ** (1.0 / 2.4) - 0.055)


def pdb_run(name, **props):
    proc = Gimp.get_pdb().lookup_procedure(name)
    cfg = proc.create_config()
    for k, v in props.items():
        cfg.set_property(k, v)
    return proc.run(cfg)


def rgb_layer(image, name, w, h):
    layer = Gimp.Layer.new(image, name, w, h, Gimp.ImageType.RGBA_IMAGE,
                           100.0, Gimp.LayerMode.NORMAL)
    image.insert_layer(layer, None, -1)
    return layer


def fill_rect(layer, x1, y1, x2, y2, rgb):
    """把 (x1,y1)..(x2,y2)（含端点，画布坐标）矩形涂成 rgb（0..255）"""
    pdb_run('gimp-image-select-rectangle', image=layer.get_image(),
            operation=int(Gimp.ChannelOps.REPLACE),
            x=x1, y=y1, width=x2 - x1 + 1, height=y2 - y1 + 1)
    c = Gegl.Color()
    c.set_rgba(rgb[0] / 255.0, rgb[1] / 255.0, rgb[2] / 255.0, 1.0)
    Gimp.context_set_foreground(c)
    layer.edit_fill(Gimp.FillType.FOREGROUND)
    pdb_run('gimp-selection-none', image=layer.get_image())


def pixel_at(drawable, x, y):
    res = pdb_run('gimp-drawable-get-pixel', drawable=drawable,
                  **{'x-coord': int(x), 'y-coord': int(y)})
    r, g, b, _a = res.index(1).get_rgba()
    return (r * 255.0, g * 255.0, b * 255.0)


def rect_mean(image, x1, y1, x2, y2, channel):
    """选区直方图均值。channel: 0 VALUE, 1 R, 2 G, 3 B"""
    pdb_run('gimp-image-select-rectangle', image=image,
            operation=int(Gimp.ChannelOps.REPLACE),
            x=x1, y=y1, width=x2 - x1 + 1, height=y2 - y1 + 1)
    res = pdb_run('gimp-drawable-histogram',
                  drawable=image.flatten(), channel=channel,
                  start_range=0.0, end_range=1.0)
    pdb_run('gimp-selection-none', image=image)
    return res.index(1)


def rect_stats(image, x1, y1, x2, y2, channel=0):
    """合成后的 (均值, 标准差)。在副本上扁平化，不动原图的图层结构。"""
    dup = image.duplicate()
    try:
        pdb_run('gimp-image-select-rectangle', image=dup,
                operation=int(Gimp.ChannelOps.REPLACE),
                x=x1, y=y1, width=x2 - x1 + 1, height=y2 - y1 + 1)
        flat = dup.flatten()
        res = pdb_run('gimp-drawable-histogram', drawable=flat, channel=channel,
                      start_range=0.0, end_range=1.0)
        return res.index(1), res.index(2)
    finally:
        dup.delete()


def save_png(image, path):
    proc = Gimp.get_pdb().lookup_procedure('gimp-file-save')
    cfg = proc.create_config()
    cfg.set_property('run-mode', int(Gimp.RunMode.NONINTERACTIVE))
    cfg.set_property('image', image)
    cfg.set_property('file', Gio.File.new_for_path(path))
    try:
        cfg.set_property('options', None)
    except Exception:
        pass
    proc.run(cfg)


def make_image(w, h, rows):
    """rows: [(y_start, y_end, rgb)]，自上而下铺。"""
    img = Gimp.Image.new(w, h, Gimp.ImageBaseType.RGB)
    lay = rgb_layer(img, 'photo', w, h)
    for y1, y2, rgb in rows:
        fill_rect(lay, 0, y1, w - 1, y2, rgb)
    return img, lay


# ---- 测试素材 ----------------------------------------------------------------

BLUE = (140, 170, 204)
GREEN = (40, 120, 50)
GRAY = (60, 60, 60)
ORANGE = (230, 120, 40)

W = H = 64
img = Gimp.Image.new(W, H, Gimp.ImageBaseType.RGB)
photo = rgb_layer(img, 'photo', W, H)
fill_rect(photo, 0, 0, W - 1, H - 1, GREEN)      # 整张绿地
fill_rect(photo, 0, 0, W - 1, 31, BLUE)          # 上半蓝天
fill_rect(photo, 40, 20, 47, 47, GRAY)           # 楼体，跨天空/地面

sky_img = Gimp.Image.new(48, 48, Gimp.ImageBaseType.RGB)   # 比画布小 → 测 cover
sky_lay = rgb_layer(sky_img, 'newsky', 48, 48)
fill_rect(sky_lay, 0, 0, 47, 47, ORANGE)
SKY_PNG = os.path.join(REPO, "tools", "_sky_test.png")
save_png(sky_img, SKY_PNG)
sky_file = Gio.File.new_for_path(SKY_PNG)

# 老行为统一走「手填 threshold + 不去污 + 不重打光」，把新功能摘干净，
# 这样这些断言仍然只验证原来那条路。
LEGACY = dict(threshold=0.15, edge=1, feather=0.0, match_brightness=True,
              save_mask_channel=True, auto_threshold=False,
              decontaminate=0.0, match_contrast=0.0, relight=0.0)

exp_sky_val = enc255(BLUE[2])            # 匹配后新天空 VALUE = 原天空 VALUE
exp_ground_g = enc255(GREEN[1])          # 地面不变
exp_building_r = enc255(GRAY[0])         # 楼体不变
exp_raw_sky_val = enc255(ORANGE[0])      # 不匹配时新天空 VALUE

# ---- A. 老行为 ---------------------------------------------------------------

sky_layer, mask, chan = mod.sky_replace(img, photo, sky_file, **LEGACY)

check("分层：天空在照片上方", [l.get_name() for l in img.get_layers()],
      ['Sky', 'photo'])
check("天空图层带蒙版", mask is not None and sky_layer.get_mask() is mask, True)
check("Sky Mask 通道已保存",
      [c.get_name() for c in img.get_channels()], ['Sky Mask'])

sky_val = rect_mean(img, 3, 4, 30, 26, 0)
check_close("天空区 VALUE=匹配后", sky_val, exp_sky_val, 8)
sky_r = rect_mean(img, 3, 4, 30, 26, 1)
sky_g = rect_mean(img, 3, 4, 30, 26, 2)
sky_b = rect_mean(img, 3, 4, 30, 26, 3)
check("天空区 R>G>B（橙系）", sky_r > sky_g > sky_b, True)
check_close("地面 G 不变", rect_mean(img, 0, 52, 30, 60, 2), exp_ground_g, 4)
check_close("楼体 R 不变", rect_mean(img, 41, 24, 46, 31, 1), exp_building_r, 4)

img2, photo2 = make_image(W, H, [(0, 31, BLUE), (32, 63, GREEN)])
mod.sky_replace(img2, photo2, sky_file,
                threshold=0.15, edge=1, feather=0.0, match_brightness=False,
                save_mask_channel=False, auto_threshold=False,
                decontaminate=0.0, match_contrast=0.0, relight=0.0)
check_close("无匹配时天空 VALUE=原值", rect_mean(img2, 3, 4, 30, 26, 0),
            exp_raw_sky_val, 8)
check("关掉通道保存→无 Sky Mask",
      [c.get_name() for c in img2.get_channels()], [])

img3, photo3 = make_image(W, H, [(0, 63, GREEN)])
mod.sky_replace(img3, photo3, sky_file, threshold=0.15, edge=1, feather=0.0,
                match_brightness=True, save_mask_channel=False,
                auto_threshold=False, decontaminate=0.0, match_contrast=0.0,
                relight=0.0)
check("纯色图分层", [l.get_name() for l in img3.get_layers()], ['Sky', 'photo'])
g_before = enc255(GREEN[1])
g_after = rect_mean(img3, 0, 52, 30, 60, 2)
check_true("纯色图地面被覆盖", abs(g_after - g_before) > 20.0)

img4 = Gimp.Image.new(W, H, Gimp.ImageBaseType.RGB)
photo4 = rgb_layer(img4, 'photo', W, H)
for y in range(H):                     # 逐行强对比色 → 泛洪只能选中 1 行
    fill_rect(photo4, 0, y, W - 1, y, (255, 64, 64) if y % 2 else (32, 64, 255))
try:
    mod.sky_replace(img4, photo4, sky_file, threshold=0.02, edge=0,
                    feather=0.0, match_brightness=False,
                    save_mask_channel=False, auto_threshold=False,
                    decontaminate=0.0, relight=0.0)
    check("条纹图报错", "no-exception", "exception")
except RuntimeError as e:
    check("条纹图报错", "exception", "exception")
    check("报错含覆盖率提示", "覆盖率" in str(e), True)
except Exception as e:
    check("条纹图报错类型", type(e).__name__, "RuntimeError")

# ---- B. 数学层 ---------------------------------------------------------------

check_true("数学：蓝天比绿地更像天空",
           SM.sky_score(BLUE) > SM.sky_score(GREEN) + 0.3)
check_true("数学：灰楼低于蓝天",
           SM.sky_score(GRAY) < SM.sky_score(BLUE))
seeds = SM.seed_points(64, 64)
check("数学：顶边 9 个种子", (len(seeds), sorted({y for _x, y in seeds})),
      (9, [1]))
check("数学：混合顶边筛掉绿地",
      len(SM.pick_seeds([BLUE] * 6 + [GREEN] * 3)), 6)
check("数学：全不像天空时保留全部", len(SM.pick_seeds([GREEN] * 9)), 9)
check_true("数学：纯色容差 < 多云容差",
           SM.auto_threshold([BLUE] * 9)
           < SM.auto_threshold([BLUE] * 5 + [(240, 240, 245)] * 4))
check("数学：纯色天空不配对比度", SM.contrast_lut(0.6, 0.001, 0.1), None)
check("数学：均值相同不做亮度曲线", SM.gamma_lut(0.5, 0.5), None)
_g = SM.gamma_lut(0.62, 0.41)                 # 新天空偏暗 → 要提亮
check_true("数学：暗天空的曲线是提亮的", _g is not None and _g[64] > 64,
           "%s -> %s" % (64, _g and _g[64]))
_c = SM.contrast_lut(0.5, 0.06, 0.10)         # 新天空更平 → 拉开
check_true("数学：扁平天空的曲线拉开对比", _c is not None and _c[40] < 40,
           "%s -> %s" % (40, _c and _c[40]))
_dark = SM.relight_plan((14, 16, 12), BLUE, 0)
check_true("数学：暗天空→压暗、强度上限 0.55",
           _dark is not None and _dark[1] == 1 and _dark[2] <= 0.55,
           str(_dark and _dark[1:]))
check("数学：亮度相同→不重打光", SM.relight_plan(BLUE, BLUE, 0), None)

_dw = 6
_px = [(30, 60, 35)] * 3 + [(140, 170, 204)] * 3
_rgba = bytearray()
_al = bytearray()
for _y in range(3):
    for _x in range(_dw):
        _rgba += bytes(_px[_x]) + b'\xff'
    _al += bytes([0, 0, 0, 60, 255, 255])
_out = SM.decontaminate_edge(bytes(_rgba), bytes(_al), _dw, 3, 1.0)
check_true("数学：去污把过渡像素拉向前景",
           _out[3 * 4 + 2] < _rgba[3 * 4 + 2] - 30,
           "B %d→%d" % (_rgba[3 * 4 + 2], _out[3 * 4 + 2]))
check("数学：实心天空像素不动",
      (_out[4 * 4], _out[4 * 4 + 2]), (_rgba[4 * 4], _rgba[4 * 4 + 2]))

# ---- C10. 自动容差 -----------------------------------------------------------
# 顶边必须是「有横向渐变的天空」才测得出来：纯色天空无论容差多小都会整片
# 选中（泛洪比较的是颜色差，均匀区域差值为 0），所以不能用纯色图。

def gradient_sky(w, h):
    img_ = Gimp.Image.new(w, h, Gimp.ImageBaseType.RGB)
    lay_ = rgb_layer(img_, 'photo', w, h)
    data = bytearray()
    for y in range(h):
        for x in range(w):
            if y < 32:
                t = x / float(w - 1)
                c = (int(100 + 40 * t), int(140 + 30 * t), int(100 + 120 * t))
            else:
                c = GREEN
            data += bytes(c) + b'\xff'
    lay_.get_buffer().set(Gegl.Rectangle.new(0, 0, w, h), "R'G'B'A u8",
                          bytes(data))
    lay_.get_buffer().flush()
    return img_, lay_


# 容差大到能把地面一起吞掉时必须报错，而不是把草地也换成天空。
# 这条是新加的「漏选保护」：顶行覆盖率在这里是 100%（顶行确实是天空），
# 只有看底边才发现泛洪顺着亮度漏下去了。
img5, photo5 = gradient_sky(W, H)
try:
    mod.sky_replace(img5, photo5, sky_file, threshold=0.60, edge=1,
                    feather=0.0, match_brightness=False,
                    save_mask_channel=False, auto_threshold=False,
                    decontaminate=0.0, relight=0.0)
    check("容差吞地面 → 报错", "no-exception", "exception")
except RuntimeError:
    check("容差吞地面 → 报错", "exception", "exception")

# 自动容差只按顶边算（0.06 那一档），同一张图就能干净地选完
img6, photo6 = gradient_sky(W, H)
mod.sky_replace(img6, photo6, sky_file, threshold=0.60, edge=1, feather=0.0,
                match_brightness=False, save_mask_channel=False,
                auto_threshold=True, decontaminate=0.0, relight=0.0)
check("同图开自动容差 → 成功",
      [l.get_name() for l in img6.get_layers()], ['Sky', 'photo'])
_sel6 = img6.get_layers()[0].get_mask()
_mb6 = _sel6.get_buffer()
check("自动容差：地面没被选进天空",
      list(bytes(bytearray(_mb6.get(Gegl.Rectangle.new(W // 2, H - 3, 1, 1),
                                   1.0, "Y u8", Gegl.AbyssPolicy.NONE))))[0],
      0)

# ---- C11. 边缘去污 -----------------------------------------------------------
# 用「照片本身有抗锯齿过渡带」的场景：x=14..19 是从红到蓝的线性斜坡。
# 斜坡像素才是真正的混合像素（C = a·前景 + (1−a)·旧天空），也就是去污
# 该处理的对象；硬边图里所有过渡都来自选区羽化，测不出东西。

RED = (200, 40, 40)


def edge_scene():
    img_ = Gimp.Image.new(W, H, Gimp.ImageBaseType.RGB)
    lay_ = rgb_layer(img_, 'photo', W, H)
    data = bytearray()
    for _y in range(H):
        for x in range(W):
            if x < 14:
                c = RED
            elif x < 20:
                t = (x - 14) / 5.0
                c = tuple(int(RED[i] + (BLUE[i] - RED[i]) * t) for i in range(3))
            else:
                c = BLUE
            data += bytes(c) + b'\xff'
    lay_.get_buffer().set(Gegl.Rectangle.new(0, 0, W, H), "R'G'B'A u8",
                          bytes(data))
    lay_.get_buffer().flush()
    return img_, lay_


def edge_blueness(image):
    """斜坡上 x=17..19 的平均「蓝味」B−R（线性值，只用来比前后）。"""
    vals = []
    for x in (17, 18, 19):
        r, _g, b = pixel_at(image.get_layers()[-1], x, 32)
        vals.append(b - r)
    return sum(vals) / len(vals)


img7, photo7 = edge_scene()
mod.sky_replace(img7, photo7, sky_file, threshold=0.15, edge=0, feather=3.0,
                match_brightness=False, save_mask_channel=False,
                auto_threshold=True, decontaminate=0.0, relight=0.0)
blue_raw = edge_blueness(img7)

img8, photo8 = edge_scene()
mod.sky_replace(img8, photo8, sky_file, threshold=0.15, edge=0, feather=3.0,
                match_brightness=False, save_mask_channel=False,
                auto_threshold=True, decontaminate=1.0, relight=0.0)
blue_clean = edge_blueness(img8)

check_true("去污：过渡带蓝味下降", blue_clean < blue_raw - 12.0,
           "%.1f→%.1f" % (blue_raw, blue_clean))
check_close("去污：远处天空不受影响",
            pixel_at(img8.get_layers()[-1], 60, 32)[2],
            pixel_at(img7.get_layers()[-1], 60, 32)[2], 1.0)

# ---- C12. 对比度匹配 ---------------------------------------------------------

def contrast_scene():
    img_, lay_ = make_image(W, H, [(0, 31, (100, 140, 200)), (32, 63, GREEN)])
    for y in range(32):                # 天空逐行渐变 → 旧天空有标准差
        t = y / 31.0
        rgb = (int(100 + 80 * t), int(140 + 60 * t), int(200 + 30 * t))
        fill_rect(lay_, 0, y, W - 1, y, rgb)
    return img_, lay_


band_img = Gimp.Image.new(64, 64, Gimp.ImageBaseType.RGB)
band_lay = rgb_layer(band_img, 'band', 64, 64)
_band = bytearray()
for _y in range(64):                  # 整幅垂直渐变：新天空对比度远高于旧天空
    _v = int(round(255 - 255 * _y / 63.0))
    for _x in range(64):
        _band += bytes((_v, _v, _v)) + b'\xff'
band_lay.get_buffer().set(Gegl.Rectangle.new(0, 0, 64, 64), "R'G'B'A u8",
                          bytes(_band))
band_lay.get_buffer().flush()
BAND_PNG = os.path.join(REPO, "tools", "_sky_band.png")
save_png(band_img, BAND_PNG)
band_file = Gio.File.new_for_path(BAND_PNG)

img9, photo9 = contrast_scene()
mod.sky_replace(img9, photo9, band_file, threshold=0.15, edge=1, feather=0.0,
                match_brightness=True, save_mask_channel=False,
                auto_threshold=True, decontaminate=0.0, match_contrast=0.0,
                relight=0.0)
_m9, sd_off = rect_stats(img9, 4, 4, 58, 26)

img10, photo10 = contrast_scene()
mod.sky_replace(img10, photo10, band_file, threshold=0.15, edge=1, feather=0.0,
                match_brightness=True, save_mask_channel=False,
                auto_threshold=True, decontaminate=0.0, match_contrast=1.0,
                relight=0.0)
_m10, sd_on = rect_stats(img10, 4, 4, 58, 26)

check_true("对比度：匹配后标准差更小", sd_on < sd_off * 0.85,
           "%.1f→%.1f" % (sd_off, sd_on))

# ---- C13. 前景重打光 ---------------------------------------------------------
# 新天空必须真的比原天空暗，否则 relight_plan 会判定「亮度没差、不重打光」。
# 这里关掉 match_brightness，让暗天空保持暗（匹配会把均值拉回原亮度）。

dark_img = Gimp.Image.new(16, 16, Gimp.ImageBaseType.RGB)
dark_lay = rgb_layer(dark_img, 'dark', 16, 16)
fill_rect(dark_lay, 0, 0, 15, 15, (14, 16, 12))
DARK_PNG = os.path.join(REPO, "tools", "_sky_dark.png")
save_png(dark_img, DARK_PNG)
dark_file = Gio.File.new_for_path(DARK_PNG)

LW = LH = 120
img11, photo11 = make_image(LW, LH, [(0, 59, BLUE), (60, 119, (60, 140, 70))])
mod.sky_replace(img11, photo11, dark_file,
                threshold=0.15, edge=1, feather=0.0, match_brightness=False,
                save_mask_channel=False, auto_threshold=True,
                decontaminate=0.0, relight=1.0, relight_mode=0)
names11 = [l.get_name() for l in img11.get_layers()]
check("重打光：多出 Relight 层", names11, ['Sky', 'Relight', 'photo'])
near = rect_stats(img11, 10, 62, 110, 70, 2)[0]
far = rect_stats(img11, 10, 108, 110, 116, 2)[0]
check_true("重打光：近天际线变暗", near < enc255(140) - 20.0,
           "%.1f vs %.1f" % (near, enc255(140)))
check_close("重打光：远处基本不变", far, enc255(140), 6.0)

img12, photo12 = make_image(LW, LH, [(0, 59, BLUE), (60, 119, (60, 140, 70))])
mod.sky_replace(img12, photo12, sky_file, threshold=0.15, edge=1, feather=0.0,
                match_brightness=False, save_mask_channel=False,
                auto_threshold=True, decontaminate=0.0, relight=0.0)
check("关掉重打光→没有 Relight 层",
      [l.get_name() for l in img12.get_layers()], ['Sky', 'photo'])

# ---- C14. 天空缩放 / 平移 ----------------------------------------------------

img13, photo13 = make_image(W, H, [(0, 31, BLUE), (32, 63, GREEN)])
sl, _m13, _c13 = mod.sky_replace(
    img13, photo13, sky_file, threshold=0.15, edge=1, feather=0.0,
    match_brightness=False, save_mask_channel=False, auto_threshold=True,
    decontaminate=0.0, relight=0.0, sky_scale=150.0, sky_shift_y=-10.0)
check("缩放：cover×1.5 尺寸", (sl.get_width(), sl.get_height()), (96, 96))
_off = sl.get_offsets()               # _ResultTuple：(True, offset_x=, offset_y=)
check("平移：offset = 居中 + (-10%)", (_off.offset_x, _off.offset_y),
      (-16, -22))

# ---- 清理 + 汇总 -------------------------------------------------------------

for _p in (SKY_PNG, BAND_PNG, DARK_PNG):
    try:
        os.remove(_p)
    except OSError:
        pass

print("")
if FAIL:
    print("✗ %d 项失败：%s" % (len(FAIL), "；".join(FAIL)))
else:
    print("✓ 全部通过：%d 项检查" % TOTAL[0])
