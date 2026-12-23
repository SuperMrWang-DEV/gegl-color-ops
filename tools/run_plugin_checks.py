#!/usr/bin/env python3
"""跑一遍 Python 插件的回归，并把「断言条数」记成机器可读的文件。

站点上那个「N 条回归断言」原先是在 tools/site_build.py 里手写的，改测试时
十有八九忘了改（2026-11-19 写 503，11-23 加了 168 条却还是 503，靠人肉想起来
改成 671）。现在改成：这个脚本真实跑一遍，把每条套件的条数写进
tools/plugin_assertions.json，站点构建时读那个文件求和。数字骗不了人，也不会
忘。

用法：
    python tools/run_plugin_checks.py            # 跑全套，重写 json
    python tools/run_plugin_checks.py --check    # 只核对 json 是否过期（构建时用）
    python tools/run_plugin_checks.py --print    # 只打印当前 json 里的总数

套件分两种：纯 Python（直接跑）和 GIMP 内（要真 GIMP，用 gimp-console 加载
脚本）。GIMP 的位置按 LB_GIMP 环境变量、PATH、常见安装路径依次找。

为什么单个套件失败就整体不写：一个套件挂了就没有可信条数，写进去只会让站点上
的数字比实际小，而没人会发现少了一个。
"""
import io
import json
import os
import re
import shutil
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "tools", "plugin_assertions.json")

# (名字, 跑法, 脚本)。名字只用于报错和 json 的键，取脚本名去掉 .py。
SUITES = [
    ("check_ai_inpaint", "python"),
    ("check_comfy_launcher", "python"),
    ("check_setup_comfy", "python"),
    ("check_cutout", "python"),
    ("check_select_subject", "python"),
    ("check_refine", "python"),
    ("check_bg_eraser", "python"),
    ("check_warp", "python"),
    ("check_mesh_warp", "python"),
    ("check_layer_style", "python"),
    ("check_style_presets", "python"),
    ("check_style_gegl_map", "python"),
    ("check_perspective", "python"),
    ("check_curves", "python"),
    ("check_curves_presets", "python"),
    ("check_curves_presets_gimp", "gimp"),
    ("check_curves_live_sync", "gimp"),
    # 色彩均衡器（darktable Color Equalizer 风格）：数学内核 + 真 GIMP 对话框
    ("check_color_equalizer", "python"),
    ("check_color_equalizer_gimp", "gimp"),
    # 无预览变体：同一份对话框的另一个入口，验「没有缩略图」与实时画布不退化
    # 八个「套壳」参数对话框的无预览入口：黑白 / 通道混合 / 照片滤镜 /
    # 可选颜色 / 色相饱和度 / 清晰度去朦胧 / 镜头校正 / 分离色调
    # 这八个的紧凑版不是「只能盲调」：主画布靠原层上方的临时副本实时跟随
    ("check_live_canvas", "gimp"),
    # 色阶套壳对话框：四组 × 五字段、直方图、预设/Auto、双入口
    ("check_levels_dialog", "gimp"),
    ("check_levels_family", "gimp"),
    # 平铺视图：色阶（RGB + 七支分量）与曲线（五空间）的「Tile all channels」开关
    ("check_tile_ui", "gimp"),
    # AgX 色调映射：曲线/矩阵内核 + 算子对拍 + 对话框 + 非交互 PDB
    ("check_agx_ui", "gimp"),
    # 替换颜色：Lab 选区 + HSL 调整内核 + 算子对拍 + 对话框 + 非交互 PDB
    ("check_replace_color_ui", "gimp"),
    # 点颜色：HSL 三轴范围选区 + 偏移内核 + 算子对拍 + 对话框 + 非交互 PDB
    ("check_point_color_ui", "gimp"),
    # 应用图像 / 计算：PS 版式对话框 + 插件/算子区分 + 源反相
    ("check_blend_ui", "gimp"),
    # Combo：GIMP 常用图层 / 选区 / 蒙版 / 变换 / 图像操作一键面板
    ("check_combo_ui", "gimp"),
    # 像素值蒙版：水漫金山（水位法）自羽化蒙版 + 计算器 + 四种输出
    ("check_pixel_value_mask_ui", "gimp"),
    # 混合范围曲线：Affinity 曲线式 Blend If（Source 单曲线版）
    ("check_blend_range_curve_ui", "gimp"),
    # 「以插件界面编辑」入口：要真插件进程才能拿 Gimp.get_pdb()
    ("check_edit_filter", "python"),
    # 降噪家族：四个 C 算子走 gegl 命令行，堆栈那一档要真 GIMP（跨图层）
    ("check_denoise_family", "python"),
    ("check_stack_denoise_gimp", "gimp"),
    # 表达式家族：公式引擎（equations / procedural-texture）与带通，纯 gegl
    ("check_expr_family", "python"),
    # 色彩推移：Lab 位移场，纯 gegl
    ("check_color_warp", "python"),
    ("check_orton_ksharpen", "python"),
    # 口传技法续三：漂白 / 三尺度锐化 / R−G 皮肤蒙版，纯 gegl
    ("check_tricks3", "python"),
    # 分量观察层：四个色相类空间 × 四个分量，纯 gegl
    ("check_component_observe", "python"),
    # HSY：dual/compose/levels 三个算子 + HSY Split 插件，要真 GIMP
    ("check_hsy", "gimp"),
    ("check_scene3d", "python"),
    ("check_retouch_ai", "python"),
    ("check_color_scope", "python"),
    ("check_super_palette", "python"),
    ("check_ring_palette", "python"),
    ("check_plugin_dialogs", "gimp"),
    ("check_retouch", "gimp"),
    ("check_channel_smooth", "python"),
    ("check_channel_smooth_gimp", "gimp"),
    ("check_smart_smooth", "python"),
    ("check_smart_smooth_gimp", "gimp"),
    ("check_surface_blur", "python"),
    ("check_surface_blur_gimp", "gimp"),
    ("check_texture_restore", "python"),
    ("check_texture_restore_gimp", "gimp"),
    ("check_three_band", "python"),
    ("check_three_band_gimp", "gimp"),
    ("check_highpass_sharpen", "python"),
    ("check_highpass_sharpen_gimp", "gimp"),
    ("check_split_tone", "python"),
    ("check_split_tone_gimp", "gimp"),
    ("check_observe", "gimp"),
    # 直方图观察：九空间量纲 / 分桶 / 取色 / 环形统计；数学部分纯 Python 可跑
    ("check_hist_space", "python"),
    # 直方图直接编辑：八空间属性名/量程照抄算子、手柄换算、回读，纯 Python
    ("check_hist_edit", "python"),
    ("check_histogram_scope_gimp", "gimp"),
    ("check_luminosity_mask", "gimp"),
    ("check_cutout_gimp", "gimp"),
    ("check_select_subject_gimp", "gimp"),
    ("check_refine_gimp", "gimp"),
    ("check_bg_eraser_gimp", "gimp"),
    ("check_warp_gimp", "gimp"),
    ("check_mesh_warp_gimp", "gimp"),
    ("check_layer_style_gimp", "gimp"),
    ("check_filter_graph", "gimp"),
    # GEGL 版（非破坏）的滤镜栈检查：要真 GIMP 才能 append_filter
    ("check_layer_style_gegl", "gimp"),
    ("check_perspective_gimp", "gimp"),
    ("check_convert", "gimp"),
    ("check_export_lut_gimp", "gimp"),
    ("check_lens_correction_gimp", "gimp"),
    ("check_clarity_dehaze_gimp", "gimp"),
    ("check_sky_replace", "gimp"),
    ("check_ai_inpaint_gimp", "gimp"),
    ("check_retouch_ai_gimp", "gimp"),
    ("check_color_scope_gimp", "gimp"),
    ("check_super_palette_gimp", "gimp"),
    ("check_ring_palette_gimp", "gimp"),
    # 套皮对话框三支（黑白 / 通道混合器 / 照片滤镜）+ 两位前辈
    ("check_ps_adjustments", "gimp"),
    ("check_hue_saturation_ui", "gimp"),
    ("check_hsl_bands_ui", "gimp"),
    ("check_gradient_map_ui", "gimp"),
    ("check_gradient_editor_ui", "gimp"),
    ("check_cmyk_primary", "gimp"),
    # Tricks 六配方：要真图层、真滤镜栈（混合模式与命名都在合成结果上量）
    ("check_tricks", "gimp"),
]

# (正则, 语义)。语义有两种：'pass/total' 两个数都要对上，'pass/fail' 只要求
# 失败数为 0。各脚本的收尾提示是历史包袱，与其统一改一堆脚本，不如在这里认。
COUNT_RE = [
    (re.compile(r"OK\s+(\d+)\s+assertions"), "one"),        # 「OK  830 assertions」
    (re.compile(r"(\d+)/(\d+)\s*通过"), "pass/total"),      # 「168/168 通过」
    (re.compile(r"通过\s*(\d+)\s*项，失败\s*(\d+)\s*项"), "pass/fail"),
    (re.compile(r"（(\d+)\s*条断言）"), "one"),              # check_plugin_dialogs
    (re.compile(r"：(\d+)\s*条断言"), "one"),                # check_retouch_ai
    (re.compile(r"全部通过：(\d+)\s*项检查"), "one"),         # check_retouch
    (re.compile(r"PASS\s+(\d+)\s+FAIL\s+(\d+)"), "pass/fail"),  # check_export_lut_gimp
    (re.compile(r"(\d+)\s*通过\s*/\s*(\d+)\s*失败"), "pass/fail"),  # check_ps_adjustments
    (re.compile(r"全部通过\s+(\d+)\s*条通过"), "one"),  # 套皮对话框那两支
    (re.compile(r"(\d+)\s+passed,\s*0\s+failed"), "one"),   # 新一批 Python 套件
    (re.compile(r"(\d+)\s+checks,\s*0\s+failed"), "one"),
]


def count_from(out):
    """从输出里认出「跑了几条、挂了几条」。

    返回 (条数, 失败说明)：条数非 None 表示全过；条数为 None 且说明非 None
    表示断言有失败；两个都是 None 表示输出里根本没写条数（脚本崩在半路，
    或者改了收尾提示）。
    """
    for pat, kind in COUNT_RE:
        m = pat.search(out)
        if not m:
            continue
        if kind == "one":
            return int(m.group(1)), None
        first, second = int(m.group(1)), int(m.group(2))
        if kind == "pass/fail":
            if second:
                return None, "失败了 %d 条" % second
            return first, None
        if first != second:
            return None, "只过了 %d/%d" % (first, second)
        return second, None
    return None, None


def script_path(name):
    return os.path.join(ROOT, "tools", name + ".py")


def py_exe():
    """纯 Python 套件用哪个解释器。

    默认就是当前这个（`python tools/run_plugin_checks.py` 的那个），但
    `check_layer_style` 要 numpy——机器上常有的情况是：跑脚本的解释器没有
    numpy，而 GIMP 自带的那个有（tools/install_gimp_numpy.py 装的）。
    用 $LB_PYTHON 指过去即可，别为了跑一条套件去改全局 site-packages。
    """
    env = os.environ.get("LB_PYTHON")
    if env and os.path.exists(env):
        return env
    return sys.executable


def find_gimp():
    """定位 gimp-console。返回 None 表示这台机器上没装（那就只跑纯 Python 套件）。"""
    env = os.environ.get("LB_GIMP")
    if env and os.path.exists(env):
        return env
    for exe in ("gimp-console-3.2.exe", "gimp-console-3.0.exe",
                "gimp-console-3", "gimp-console"):
        hit = shutil.which(exe)
        if hit:
            return hit
    for base in ("C:/Program Files/GIMP 3/bin", "C:/Program Files/GIMP 2.99/bin",
                 "D:/fastsoftware/GIMP 3/bin", "/usr/bin", "/usr/local/bin",
                 "/Applications/GIMP-3.app/Contents/MacOS"):
        for exe in ("gimp-console-3.2.exe", "gimp-console-3.0.exe",
                    "gimp-console-3", "gimp-console"):
            p = os.path.join(base, exe)
            if os.path.exists(p):
                return p
    return None


def run_suite(name, kind, gimp):
    path = script_path(name)
    if kind == "python":
        cmd = [py_exe(), path]
    elif kind == "gimp":
        if not gimp:
            return None, "这台机器上找不到 gimp-console（设 LB_GIMP 指过去）"
        # 用 exec 加载而不是 -b "python-fu-eval" 的引号拼接：路径里有空格，
        # 在 Windows 上多层引号极易被吃掉。
        cmd = [gimp, "-i", "-c", "-d", "-f", "--batch-interpreter=python-fu-eval",
               "-b", "exec(open(r'%s').read())" % path.replace("\\", "/"), "--quit"]
    else:
        raise ValueError(kind)

    t0 = time.time()
    try:
        # GIMP 收尾时偶尔不肯退，超时直接判失败：宁可报错也不要一个来历不明的数。
        # 回归里**不许**去起真的 ComfyUI：有的用例故意连一个空端口，
        # 自动启动一开就会真拉一个进程起来（11-23 就踩到了）。
        env = dict(os.environ)
        env["LB_COMFY_AUTOSTART"] = "0"
        proc = subprocess.run(cmd, cwd=ROOT, stdout=subprocess.PIPE,
                              stderr=subprocess.STDOUT, timeout=900, env=env)
    except subprocess.TimeoutExpired:
        return None, "超时（>900 s）"
    out = proc.stdout.decode("utf-8", "replace")
    dt = time.time() - t0
    tail = "\n".join(out.strip().splitlines()[-6:])

    # 先认输出里的断言条数，退出码只用来兜「还没打印条数就死了」。
    # 原因：GIMP 套件断言失败时用 raise SystemExit(1) 收尾，而 python-fu-eval
    # 里抛 SystemExit 会让插件进程直接断线——GIMP 打「Plug-in crashed」、退出码
    # 变成 64。于是「有一条断言没过」和「进程真崩了」在退出码上长得一模一样，
    # 光看退出码会把一条失败报成一场崩溃（2026-12-08 曲线预设那次就是这样）。
    n, why = count_from(out)
    if n is not None:
        return n, "%.0f s" % dt
    if why:
        return None, "%s：\n%s" % (why, tail)
    if proc.returncode != 0:
        return None, "退出码 %d，最后几行：\n%s" % (proc.returncode, tail)
    return None, "输出里找不到断言条数（脚本改了收尾提示？）：\n%s" % tail


def collect(gimp):
    counts, times, bad = {}, {}, []
    for name, kind in SUITES:
        sys.stdout.write("· %-24s " % name)
        sys.stdout.flush()
        n, note = run_suite(name, kind, gimp)
        if n is None:
            # GIMP 里的套件偶发「gimp_plug_in_handle_tile_get: ERROR」——同一个脚本
            # 单跑就过（12-07 实测 clarity 那次），是进程收尾时的竞态，不是代码问题。
            # 重试一次：真挂的会连着挂两次，偶发的这一下就过去了。
            print("失败，重试一次 —— %s" % note.split("\n")[0])
            sys.stdout.write("  %-24s " % "")
            sys.stdout.flush()
            n, note = run_suite(name, kind, gimp)
        if n is None:
            print("失败 —— %s" % note)
            bad.append((name, note))
        else:
            print("%d 条（%s）" % (n, note))
            counts[name] = n
            times[name] = note
    return counts, times, bad


def write_json(counts):
    data = {
        "note": "由 tools/run_plugin_checks.py 生成，勿手改。站点构建读 total。",
        "generated": time.strftime("%Y-%m-%d %H:%M:%S"),
        "suites": counts,
        "total": sum(counts.values()),
    }
    with io.open(OUT, "w", encoding="utf-8", newline="\n") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
        f.write("\n")
    return data


def read_json():
    if not os.path.exists(OUT):
        return None
    with io.open(OUT, encoding="utf-8") as f:
        return json.load(f)


def stale_reason(data):
    """json 是否可信：脚本比 json 新、或套件清单对不上，都算过期。

    只比 mtime：`git checkout` 出来的旧脚本 mtime 会变新，那也只是多提示一次，
    不会骗人。反过来漏提示就会让站点显示一个早就作废的数字。
    """
    if data is None:
        return "还没生成（先跑 python tools/run_plugin_checks.py）"
    if sorted(data.get("suites", {})) != sorted(n for n, _ in SUITES):
        return "套件清单变了（json 里的键和 SUITES 对不上）"
    gen = os.path.getmtime(OUT)
    newer = [n for n, _ in SUITES if os.path.getmtime(script_path(n)) > gen]
    if newer:
        return "这些脚本比统计新：%s" % ", ".join(newer)
    return ""


def main():
    args = set(sys.argv[1:])
    data = read_json()
    if "--print" in args:
        print(data["total"] if data else 0)
        return 0
    if "--check" in args:
        why = stale_reason(data)
        if why:
            print("✗ 断言统计过期：%s" % why)
            return 1
        print("· 断言统计是最新的：%d 条（%s）"
              % (data["total"], ", ".join("%s %d" % (k, v)
                                          for k, v in data["suites"].items())))
        return 0

    gimp = find_gimp()
    print("· GIMP: %s" % (gimp or "没找到（跳过 GIMP 内的那几条）"))
    counts, _times, bad = collect(gimp)
    if bad:
        print("\n✗ %d 条套件没跑成，json 不写（免得站点上的数字悄悄变小）："
              % len(bad))
        for name, note in bad:
            print("    %s: %s" % (name, note.replace("\n", "\n      ")))
        return 1
    d = write_json(counts)
    print("\n· 合计 %d 条断言，已写入 %s"
          % (d["total"], os.path.relpath(OUT, ROOT)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
