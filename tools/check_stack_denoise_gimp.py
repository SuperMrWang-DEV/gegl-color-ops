# -*- coding: utf-8 -*-
"""真机回归：堆栈降噪插件（lb-plugin-stack-denoise）。

    gimp-console -b "exec(open('tools/check_stack_denoise_gimp.py').read())"

这是降噪家族里唯一「跨图层」的一档：不在一张图里找冗余，而是在时间上找。
所以判定不能只看像素方差，还要看它有没有把**帧与帧之间的差异**当成噪声。

七节：
  A. 注册         过程在 PDB 里、菜单挂对
  B. 门槛         少于两层要报错，不静默产出空层
  C. 平均         N 帧平均的降噪量应当接近 1/√N
  D. 中值         移动物体必须被抹掉（这是中值存在的唯一理由）
  E. 对齐         带位移的堆栈，对齐后误差必须明显低于不对齐
  F. 结构         新层在最上面、名字带层数、原层一个不动
  G. 两种模式不同  平均与中值的输出必须可区分
"""
import os
import sys

import gi
gi.require_version('Gimp', '3.0')
gi.require_version('Gegl', '0.4')
from gi.repository import Gimp, Gegl

import numpy as np

def repo_root():
    """exec() 进来时 __file__ 是 '<string>'，所以按 cwd 兜底找。"""
    cands = []
    try:
        cands.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    except NameError:
        pass
    cwd = os.getcwd()
    cands += [cwd, os.path.join(cwd, "SuperMrWang"),
              os.path.join(cwd, "..", "SuperMrWang")]
    for c in cands:
        if os.path.exists(os.path.join(c, "plugin", "stack-denoise",
                                       "stack-denoise.py")):
            return os.path.abspath(c)
    raise SystemExit("找不到仓库根目录")


ROOT = repo_root()
sys.path.insert(0, os.path.join(ROOT, "tools"))
from check_displace import read_all          # noqa: E402

PASS = 0
FAIL = []


def ok(name, cond, detail=""):
    global PASS
    if cond:
        PASS += 1
    else:
        FAIL.append(name)
        print("  FAIL %s  %s" % (name, detail))


def proc():
    return Gimp.get_pdb().lookup_procedure('lb-plugin-stack-denoise')


def make_image(frames):
    """frames: list of (H, W, 4) uint8。返回 (image, 按插入顺序的层名)。"""
    h, w = frames[0].shape[:2]
    img = Gimp.Image.new(w, h, Gimp.ImageBaseType.RGB)
    for i, arr in enumerate(frames):
        lay = Gimp.Layer.new(img, 'f%d' % i, w, h, Gimp.ImageType.RGBA_IMAGE,
                             100.0, Gimp.LayerMode.NORMAL)
        img.insert_layer(lay, None, 0)
        lay.get_buffer().set(Gegl.Rectangle.new(0, 0, w, h), "R'G'B'A u8",
                             arr.tobytes())
        lay.get_buffer().flush()
    return img


def layer_arr(lay, w, h):
    raw = lay.get_buffer().get(Gegl.Rectangle.new(0, 0, w, h), 1.0,
                               "R'G'B'A u8", Gegl.AbyssPolicy.NONE)
    return np.frombuffer(bytes(raw), np.uint8).reshape(h, w, 4)


def run(img, mode='mean', align=True):
    p = proc()
    cfg = p.create_config()
    cfg.set_property('mode', mode)
    cfg.set_property('align', align)
    cfg.set_property('image', img)
    # 不指定的话 PDB 按 INTERACTIVE 走，插件会去弹参数框；gimp-console 里
    # 弹不出来，run_dialog 返回 False，插件当成「用户取消」返回 CANCEL。
    cfg.set_property('run-mode', Gimp.RunMode.NONINTERACTIVE)
    return p.run(cfg).index(0)


def stacked(img):
    """新层永远插在 0 位。不要按名字找——层名是翻译过的（中文界面下是
    「堆栈降噪（8 层）」），拿 'Stack' 去匹配在装了 mo 的环境里必然落空。"""
    layers = img.get_layers()
    return layers[0] if layers else None


def sigma(arr, x0, x1):
    g = arr[..., :3].astype(np.float32).mean(axis=2)
    return float(np.std(g[:, x0:x1]))


def rmse(a, truth, m=8):
    d = a[m:a.shape[0] - m, m:a.shape[1] - m, :3].astype(np.float32) \
        - truth[m:truth.shape[0] - m, m:truth.shape[1] - m, :3].astype(np.float32)
    return float(np.sqrt(np.mean(d * d)))


W = H = 48
rng = np.random.RandomState(2024)


def clean_plate():
    plate = np.zeros((H, W, 3), np.float32)
    plate[:, :W // 2] = 100.0
    plate[:, W // 2:] = 180.0
    return plate


# ---- A. 注册 ---------------------------------------------------------------

def test_register():
    print("== A. 注册 ==")
    p = proc()
    ok("过程在 PDB 里", p is not None, 'lb-plugin-stack-denoise')

    if p is None:
        return

    args = {a.get_name(): a for a in p.get_arguments()}
    ok("有 mode 参数", 'mode' in args, str(sorted(args)))
    ok("有 align 参数", 'align' in args, str(sorted(args)))
    ok("有 image 参数", 'image' in args, str(sorted(args)))

    src = open(os.path.join(ROOT, "plugin", "stack-denoise",
                            "stack-denoise.py"), encoding="utf-8").read()
    ok("菜单挂在 SuperMrWang → Noise",
       "'<Image>/SuperMrWang/Noise'" in src and
       "'<Layers>/SuperMrWang/Noise'" in src)
    ok("用了共享对话框", 'run_dialog' in src)
    ok("撤销成组", 'undo_group_start' in src and 'undo_group_end' in src)


# ---- B. 门槛 ---------------------------------------------------------------

def test_guard():
    print("== B. 门槛 ==")
    img = make_image([np.zeros((H, W, 4), np.uint8)])
    try:
        r = run(img, align=False)
        ok("只有一层时报错", r == 0, "status=%d" % r)
        ok("报错时没建层", len(img.get_layers()) == 1,
           str([l.get_name() for l in img.get_layers()]))
    finally:
        img.delete()

    # 两层的正常情况不能报错
    plate = clean_plate()
    frames = []
    for _ in range(2):
        a = np.zeros((H, W, 4), np.uint8)
        a[..., :3] = np.clip(plate + rng.normal(0, 10, (H, W, 3)), 0, 255)
        a[..., 3] = 255
        frames.append(a)
    img = make_image(frames)
    try:
        r = run(img, align=False)
        ok("两层可以跑", r != 0, "status=%d" % r)
    finally:
        img.delete()


# ---- C. 平均 ---------------------------------------------------------------

def test_mean():
    print("== C. 平均 ==")
    plate = clean_plate()
    n = 8
    frames = []
    for _ in range(n):
        a = np.zeros((H, W, 4), np.uint8)
        a[..., :3] = np.clip(plate + rng.normal(0, 10, (H, W, 3)), 0, 255)
        a[..., 3] = 255
        frames.append(a)

    img = make_image(frames)
    try:
        one = sigma(frames[0], 2, W // 2 - 2)
        r = run(img, mode='mean', align=False)
        out = stacked(img)
        ok("跑出结果", r != 0 and out is not None,
           "status=%d out=%s" % (r, out))
        if out is None:
            return
        s = sigma(layer_arr(out, W, H), 2, W // 2 - 2)
        expect = one / (n ** 0.5)
        ok("降噪量接近 1/√N", abs(s - expect) < expect * 0.35,
           "单帧 %.2f  期望 %.2f  实测 %.2f" % (one, expect, s))
        ok("噪点确实大幅下降", s < one * 0.6, "%.2f -> %.2f" % (one, s))
    finally:
        img.delete()


# ---- D. 中值 ---------------------------------------------------------------

def test_median():
    print("== D. 中值 ==")
    plate = clean_plate()
    n = 8
    frames = []
    for k in range(n):
        a = np.zeros((H, W, 4), np.uint8)
        a[..., :3] = np.clip(plate + rng.normal(0, 10, (H, W, 3)), 0, 255)
        if k == 3:
            # 只在这一帧出现的一块「路人」：平均会留下鬼影，中值应当抹掉
            a[10:20, 10:20, :3] = 250
        a[..., 3] = 255
        frames.append(a)

    def blob(arr):
        return float(arr[12:18, 12:18, :3].astype(np.float32).mean())

    img = make_image(frames)
    try:
        run(img, mode='mean', align=False)
        mean_out = layer_arr(stacked(img), W, H)
        img.remove_layer(stacked(img))

        run(img, mode='median', align=False)
        med_out = layer_arr(stacked(img), W, H)

        ok("平均留下鬼影", blob(mean_out) > 110, "块均值 %.1f" % blob(mean_out))
        ok("中值抹掉移动物体", abs(blob(med_out) - 100) < 8,
           "块均值 %.1f（背景 100）" % blob(med_out))
        ok("两种模式输出不同", rmse(mean_out, med_out, 2) > 3.0,
           "rmse=%.2f" % rmse(mean_out, med_out, 2))
    finally:
        img.delete()


# ---- E. 对齐 ---------------------------------------------------------------

def test_align():
    print("== E. 对齐 ==")
    photo = os.path.join(ROOT, "docs", "assets", "ops", "color-grading", "shot.png")
    if not os.path.exists(photo):
        print("  SKIP 找不到测试照片 %s" % photo)
        return

    pw, ph, px = read_all(photo)
    base = np.array([[px[y * pw + x][:3] for x in range(pw)] for y in range(ph)],
                    np.float32)

    shifts = [(2, 3), (-3, 1), (1, -4), (-2, -2), (3, 2), (0, 0)]
    frames = []
    for dy, dx in shifts:
        a = np.zeros((ph, pw, 4), np.uint8)
        a[..., :3] = np.clip(np.roll(base, (dy, dx), axis=(0, 1))
                             + rng.normal(0, 8, (ph, pw, 3)), 0, 255)
        a[..., 3] = 255
        frames.append(a)

    # 参考层是最上面那层 = 最后插入的 = shifts[-1] = (0,0)，结果仍在原位
    truth = base
    img = make_image(frames)
    try:
        run(img, mode='mean', align=False)
        off = layer_arr(stacked(img), pw, ph)
        e_off = rmse(off, truth)
        img.remove_layer(stacked(img))

        run(img, mode='mean', align=True)
        on = layer_arr(stacked(img), pw, ph)
        e_on = rmse(on, truth)

        ok("对齐后误差明显更低", e_on < e_off * 0.5,
           "不对齐 %.2f  对齐 %.2f" % (e_off, e_on))
        ok("对齐后接近无噪真值", e_on < 8.0, "%.2f" % e_on)
    finally:
        img.delete()


# ---- F. 结构 ---------------------------------------------------------------

def test_structure():
    print("== F. 结构 ==")
    plate = clean_plate()
    frames = []
    for _ in range(4):
        a = np.zeros((H, W, 4), np.uint8)
        a[..., :3] = np.clip(plate + rng.normal(0, 10, (H, W, 3)), 0, 255)
        a[..., 3] = 255
        frames.append(a)

    img = make_image(frames)
    try:
        before = [l.get_name() for l in img.get_layers()]
        run(img, mode='mean', align=False)
        after = [l.get_name() for l in img.get_layers()]
        ok("新层插在最上面", after[0] not in before, after[0])
        ok("名字带层数", '4' in after[0], after[0])
        ok("原层一个不少", after[1:] == before,
           "%s vs %s" % (after[1:], before))
        ok("原层像素没被动过",
           np.array_equal(layer_arr(img.get_layers()[1], W, H), frames[3]))
    finally:
        img.delete()


def main():
    test_register()
    test_guard()
    test_mean()
    test_median()
    test_align()
    test_structure()

    print("\n%d/%d 通过" % (PASS, PASS + len(FAIL)))
    if FAIL:
        for f in FAIL:
            print("  x %s" % f)
        raise SystemExit(1)


main()
