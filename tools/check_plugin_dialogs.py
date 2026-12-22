# -*- coding: utf-8 -*-
"""回归：每个插件都能弹出参数对话框。

    "D:/fastsoftware/GIMP 3/bin/gimp-console-3.2.exe" -i -c -d -f \
        --batch-interpreter=python-fu-eval \
        -b "exec(open(r'<repo>/tools/check_plugin_dialogs.py').read())" --quit

为什么需要这条：GIMP 3 **不会**自动给插件生成参数对话框。参数注册得再完整、
过程挂在菜单上也一样——run() 里不自己 `GimpUi.ProcedureDialog.new(...)` 再
`run()`，点菜单就是用默认值直接开跑，用户永远看不到任何输入框。

这个 bug 特别阴：菜单在、PDB 里查得到、插件照常「工作」（用默认值），
只有用户体验上少了所有可调参数。ai-inpaint 因为默认提示词是空串，
才把它暴露成「提示词是空的」这种报错。

所以这里对每个 lb-plugin-* 过程做两件事：

1. 源码里必须有 run_dialog 调用（静态）；
2. 真的用 GimpUi.ProcedureDialog 把控件建出来，且能建出的子控件数 > 0
   （动态——参数类型不被支持、Choice 造错时，这一步会炸）。

第 2 步在 gimp-console 的 headless 模式下也能跑：Windows 有桌面，
GTK 能初始化，只是不真的把窗口显示出来。
"""
import os
import re
import sys

import gi
gi.require_version('Gimp', '3.0')
gi.require_version('GimpUi', '3.0')
gi.require_version('Gtk', '3.0')
from gi.repository import Gimp, GimpUi, GObject

FAIL = []
OK = 0


def ok(name, cond, detail=""):
    global OK
    if cond:
        OK += 1
    else:
        FAIL.append("%s%s" % (name, ("  [%s]" % detail) if detail else ""))


def _repo_root():
    """python-fu-eval 是 exec 进来的，__file__ 不一定存在。"""
    cands = []
    try:
        cands.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    except NameError:
        pass
    cwd = os.getcwd()
    cands += [cwd, os.path.join(cwd, "SuperMrWang"),
              os.path.join(cwd, "..", "SuperMrWang")]
    for c in cands:
        if os.path.exists(os.path.join(c, "plugin", "_shared", "lb_dialog.py")):
            return os.path.abspath(c)
    raise SystemExit("找不到仓库根目录：请在 <repo> 或 <repo>/tools 下运行")


ROOT = _repo_root()


def plugin_sources():
    """(插件名, py 路径) —— 只算有 run() 的 Python 插件。"""
    root = os.path.join(ROOT, "plugin")
    out = []
    for name in sorted(os.listdir(root)):
        d = os.path.join(root, name)
        if not os.path.isdir(d) or name.startswith("_"):
            continue
        for f in sorted(os.listdir(d)):
            if f.endswith(".py") and not f.startswith("_"):
                p = os.path.join(d, f)
                src = open(p, encoding="utf-8").read()
                if "def run(self, procedure, run_mode" in src:
                    out.append((name, p, src))
    return out


def test_static():
    """源码层面：run() 里必须弹一个对话框。

    自绘对话框的那几支（refine-mask / puppet-warp）本来就不需要 lb_dialog ——
    那个 helper 只是「GimpUi.ProcedureDialog 自动参数框」的壳子。所以
    `import lb_dialog` 只在走自动参数框时才要求。
    """
    for name, path, src in plugin_sources():
        rel = os.path.relpath(path, ROOT).replace("\\", "/")
        # 两种都算数：GimpUi 自动参数框（run_dialog），或者插件自绘的对话框
        # （需要实时预览的就只能自绘）。后者必须自己 build 再 show，别把
        # Gtk 代码散在 run() 里。
        auto = "run_dialog(procedure, run_mode, config)" in src
        custom = "build_dialog(" in src and "show_dialog(" in src
        # 第三种形态：常驻面板（super-palette）。它不弹「确定/取消」的参数框，
        # 点色块即时生效，所以既没有 run_dialog 也没有 CANCEL —— 但它同样要
        # 自己 build 窗口再 show_all，不能算「没有界面」。
        panel = "build_panel(" in src and "open_panel(" in src
        # 第四种形态：转接器（edit-filter）。它没有自己的参数界面，做的是把
        # 栈里的算子换成对应插件过程再跑一遍，对话框由被调的那个插件弹。
        relay = "create_config()" in src and ".run(cfg)" in src
        if auto or not (custom or panel or relay):
            ok("%s 导入了 lb_dialog" % rel, "import lb_dialog" in src)
        ok("%s 在 run() 里弹对话框" % rel, auto or custom or panel or relay,
           "custom" if custom and not auto else ("panel" if panel else ""))
        # 取消时必须返回 CANCEL，否则用户点「取消」照样会跑一遍。
        # 常驻面板没有取消语义（点一下就生效，窗口一直开着），豁免。
        ok("%s 取消时返回 CANCEL" % rel,
           "PDBStatusType.CANCEL" in src or panel or relay)
        # GTK3 的控件默认不可见，`dlg.run()` 只 show 对话框自己、不递归 show 子控件。
        # 自己 new 出来的 Gtk.Dialog 少了 show_all，弹出来就只剩标题栏和
        # 「取消/应用」两个按钮，正文整块空白——参数注册、控件创建全都正常，
        # 回归里也只有把对话框截图出来才看得见。曲线插件空过一版就是这么来的。
        if "Gtk.Dialog.new()" in src or "Gtk.Window.new(" in src:
            ok("%s 自建的对话框 show_all" % rel, "show_all(" in src,
               "GTK3 不会自动显示子控件")
        # 自建对话框必须走统一的显示入口（lb_style.attach_dialog，或老代码里
        # 的 lb_style.window_transient）。直接写 GimpUi.window_set_transient 在
        # Windows 上会让窗口不可见（见 test_transient_policy），不写 present
        # 又可能落在 GIMP 主窗后面——两条都不能散在各插件里自己拼。
        if ("Gtk.Dialog.new()" in src or "Gtk.Window.new(" in src
                or "Gtk.Dialog(title=" in src or "Gtk.Dialog)" in src):
            ok("%s 自建的对话框走 attach_dialog / window_transient" % rel,
               "attach_dialog(" in src or "window_transient(" in src,
               "不统一显示会藏在主窗后面或（Windows）被 transient 钩子隐藏")
        # 常驻面板必须在 run() 里**阻塞**。GIMP 3 每个插件是独立进程，
        # run() 一返回 GIMP 就把它收掉：窗口不再收事件、不再重绘，随后整块
        # 消失（用户看到的「闪一下就没了」）。一个 Gtk.Window + show_all +
        # 立刻 return 的写法在进程内探针里完全正常，只有真的从菜单点开才炸，
        # 所以这条只能靠源码断言守。
        if panel:
            ok("%s 面板在 run() 里进入嵌套主循环" % rel,
               "GLib.MainLoop()" in src and "loop.run()" in src,
               "不然 run() 一返回插件进程就被收掉，窗口闪退")
            ok("%s 面板以 block=True 打开" % rel, "block=True)" in src,
               "open_panel 默认不阻塞，插件必须显式要")

    # 尺寸统一：调色家族各画各的界面，但高度不能各长各的。收口只有两处——
    # lb_style.fit_dialog（直接调）和 _style_action_buttons（贴皮路径里顺带调）。
    # 少一处，那个家族的框就比别的矮一截或高一头，切家族时按钮位置一直跳。
    uniform = ['levels', 'curves', 'black-white', 'channel-mixer',
               'photo-filter', 'cmyk-primary-correction', 'hue-saturation',
               'hsl-bands', 'gradient-map', 'agx', 'replace-color', 'point-color',
               'split-tone', 'clarity-dehaze', 'lens-correction']
    for name in uniform:
        paths = [os.path.join(ROOT, "plugin", name, name + ".py")]
        if name == "levels":
            # 色阶八支的界面在共享模块里
            paths.append(os.path.join(ROOT, "plugin", "_shared", "levels_ui.py"))
        body = "".join(open(p, encoding="utf-8").read() for p in paths)
        ok("%s 用统一对话框高度" % name,
           ("fit_dialog(" in body or "adapt_size(" in body
            or "_style_action_buttons(" in body),
           "要么调 fit_dialog/adapt_size，要么走贴皮路径")
        # 统一高度只是开局值：还得能拖边框改、换屏跟着重算，否则拖到小屏上
        # 窗口保持 516 高，底部按钮就出屏了。
        # 曲线是例外：它整块是一张画布，换屏要重算画布尺寸，所以自己
        # set_resizable(True) 并接管 _lb_follows，不走 adapt_size。
        if name == 'curves':
            ok("%s 的框可拖边框、自己管换屏" % name,
               "set_resizable(True)" in body and "_lb_follows" in body,
               "曲线要能拖边框，且自己接管换屏")
        else:
            ok("%s 的框可拖边框、换屏跟随" % name,
               "adaptive=True" in body or "adapt_size(" in body,
               "调色家族要过 adapt_size")

    # 反过来，画布类工具**不能**放开：它们的控件按固定尺寸摆位，
    # 拉大窗口只会多出空白，还容易被当成 bug 报上来
    for name in ('mesh-warp', 'puppet-warp', 'color-scope', 'vanishing-point',
                 'layer-style'):
        p = os.path.join(ROOT, "plugin", name, name + ".py")
        body = open(p, encoding="utf-8").read()
        ok("%s 不放开窗口缩放" % name,
           "adapt_size(" not in body and "adaptive=True" not in body,
           "画布按固定尺寸摆位，拉大只会多出空白")


def test_runtime():
    """动态层面：每个**已装**的过程都能把参数控件建出来。

    只验 PDB 里真实存在的过程——源码里点名的名字可能只是 `'lb-plugin-conv-'`
    这类拼接前缀，或者那支插件当次没装（下载包是单支的）。
    """
    GimpUi.init("lb-dialog-check")
    pdb = Gimp.get_pdb()
    registered = skipped = no_args = 0
    for name, path, src in plugin_sources():
        for pname in sorted(set(re.findall(
                r"lb-plugin-[a-z0-9]+(?:-[a-z0-9]+)*", src))):
            proc = pdb.lookup_procedure(pname)
            if proc is None:
                skipped += 1
                continue
            registered += 1
            try:
                cfg = proc.create_config()
                # 零参数的命令（如 ai-inpaint 的「AI Environment…」）本来就不该
                # 弹参数框——它自己开 Gtk 对话框做别的事。这类过程跳过去，
                # 否则「控件数 > 0」永远是假的。
                if not list(cfg.list_properties()):
                    no_args += 1
                    continue
                dlg = GimpUi.ProcedureDialog.new(proc, cfg, "check")
                GimpUi.window_set_transient(dlg)
                dlg.fill()
                kids = dlg.get_content_area().get_children()
                ok("%s 对话框有控件" % pname, len(kids) > 0, "%d 个" % len(kids))
                # 光有标签不算：每个文本类参数都得有真正能操作的东西
                # （普通参数是 LabelEntry 输入框，Choice 参数是 StringComboBox 下拉）。
                # 用 get_widget 按参数名取——比数控件个数准，能定位到具体哪个参数没渲染。
                missing = []
                for prop in cfg.list_properties():
                    if prop.value_type.name != "gchararray":
                        continue
                    w = dlg.get_widget(prop.name, GObject.TYPE_STRING)
                    if w is None:
                        missing.append(prop.name)
                ok("%s 文本参数都有控件" % pname, not missing, "缺：" + ",".join(missing))
                dlg.destroy()
            except Exception as exc:
                ok("%s 对话框能建出来" % pname, False,
                   "%s: %s" % (type(exc).__name__, exc))
    if registered == 0:
        print("（PDB 里没有 lb-plugin-* —— 插件没装，跳过动态检查）")
        return
    ok("至少检查到 10 个过程（说明装上了）", registered >= 10,
       "实际 %d，未装 %d，零参数 %d" % (registered, skipped, no_args))


def test_skin():
    """所有弹窗共用一套皮：卡片、隐藏内部参数、按钮分主次。

    静态部分守「每个自建对话框都调了贴皮」，否则以后新加的插件又会退回
    裸 GTK 表单；动态部分在真对话框上验三件事——.lb-dialog 打上了没、
    参数是不是收进了一张卡、run-mode/image 这类内部属性藏了没。
    """
    sys.path.insert(0, os.path.join(ROOT, "plugin", "_shared"))
    import lb_style

    for name, path, src in plugin_sources():
        rel = os.path.relpath(path, ROOT).replace("\\", "/")
        if "run_dialog(procedure, run_mode, config)" in src:
            continue          # 自动参数框由 lb_dialog 统一贴皮
        if ("Gtk.Dialog.new()" in src or "Gtk.Dialog(title=" in src
                or "Gtk.Dialog)" in src or "Gtk.Window.new(" in src):
            # 两种贴法都算：套 skin_dialog/skin_panel（整块内容收进卡片），
            # 或者自己用 lb_style.card() 拼（curves 这种多栏布局）。只看
            # 「有没有用共享皮肤」，不规定用哪个函数。
            ok("%s 自建的对话框贴皮" % rel,
               ("skin_dialog(" in src or "skin_panel(" in src
                or ("import lb_style" in src and "card(" in src)),
               "不贴皮就退回裸 GTK 表单")
            # 视觉统一：所有自建弹窗/面板都带 .lb-dialog（让按钮/输入框规则
            # 生效）和统一的标题行（徽标 + 标题，lb_style.header）。
            ok("%s 自建的对话框带 lb-dialog" % rel,
               ("'lb-dialog'" in src or '"lb-dialog"' in src
                or "skin_dialog(" in src or "skin_panel(" in src),
               "缺 .lb-dialog 类，按钮/输入框样式不生效")
            ok("%s 自建的对话框有统一标题行" % rel,
               "header(" in src,
               "缺 lb_style.header(badge, title) 标题行")

    helper_path = os.path.join(ROOT, "plugin", "_shared", "lb_dialog.py")
    helper = open(helper_path, encoding="utf-8").read()
    ok("lb_dialog 统一贴皮", "skin_procedure_dialog(" in helper)
    ok("lb_dialog 隐藏内部参数", "hide_internal_params(" in helper)

    # 动态：挑一个参数最简单的已装过程，量一下皮有没有真的落上去
    pdb = Gimp.get_pdb()
    proc = pdb.lookup_procedure("lb-plugin-split-channels")
    if proc is None:
        print("（没装 split-channels，跳过贴皮动态检查）")
        return
    cfg = proc.create_config()
    dlg = GimpUi.ProcedureDialog.new(proc, cfg, "skin")
    dlg.fill()
    lb_style.hide_internal_params(dlg, cfg)
    lb_style.skin_procedure_dialog(dlg)
    ok("对话框带 lb-dialog", dlg.get_style_context().has_class("lb-dialog"))

    def has_card(w):
        try:
            if w.get_style_context().has_class("lb-card"):
                return True
        except Exception:
            pass
        if hasattr(w, "get_children"):
            return any(has_card(c) for c in w.get_children())
        return False

    ok("参数收进卡片", has_card(dlg.get_content_area()))
    for name in ("run-mode", "image"):
        try:
            w = dlg.get_widget(name, GObject.TYPE_NONE)
        except Exception:
            w = None
        ok("%s 已隐藏" % name, w is not None and not w.get_visible())
    dlg.destroy()


def test_helper():
    """助手自身的语义：非交互模式绝不弹框，空参数不弹空框。"""
    sys.path.insert(0, os.path.join(ROOT, "plugin", "_shared"))
    import lb_dialog
    ok("NONINTERACTIVE 不弹框",
       lb_dialog.run_dialog(None, Gimp.RunMode.NONINTERACTIVE, None) is True)
    ok("WITH_LAST_VALS 不弹框",
       lb_dialog.run_dialog(None, Gimp.RunMode.WITH_LAST_VALS, None) is True)


def test_fit():
    """尺寸统一助手本身的语义：屏幕可用区的一半、宽度交给内容、幂等。"""
    sys.path.insert(0, os.path.join(ROOT, "plugin", "_shared"))
    import lb_style
    from gi.repository import Gtk
    dlg = Gtk.Dialog.new()
    h = lb_style.fit_dialog(dlg)
    wa = lb_style.screen_workarea(dlg)
    ok("fit_dialog 取屏幕可用区的一半",
       bool(wa) and h == int(round(float(wa[1]) * 0.5)),
       "算出 %s，可用区 %s" % (h, wa))
    ok("fit_dialog 宽度交给内容", dlg.get_default_size().width == -1)
    ok("fit_dialog 幂等（贴皮会重复经过）", lb_style.fit_dialog(dlg) is None)
    ok("小屏目标高度有下限",
       lb_style._target_height((1280, 200)) == lb_style.FIT_MIN_H)
    dlg.destroy()

    # adapt_size：调色家族走这条，默认锁边框（拉大纯参数框只会多出空白），
    # 需要放开的（曲线这类）显式传 resizable=True；换屏跟随都要注册。
    dlg = Gtk.Dialog.new()
    dlg.set_resizable(True)
    lb_style.adapt_size(dlg)
    ok("adapt_size 默认锁边框", dlg.get_resizable() is False)
    ok("adapt_size 注册了换屏跟随", getattr(dlg, '_lb_follows', False) is True)
    ok("adapt_size 只跟随一次", lb_style.follow_monitor(dlg) is False)
    dlg.destroy()

    dlg = Gtk.Dialog.new()
    lb_style.adapt_size(dlg, resizable=True)
    ok("adapt_size 可以放开缩放", dlg.get_resizable() is True)
    dlg.destroy()

    # 换屏决策（真窗口管理器在回归里模拟不了，把输入喂给 _follow_step）
    st = {'wa': (1920, 1032), 'h': 516, 'pending': None, 'user': False}
    act = lb_style._follow_step(st, (1920, 728), 700, 516)
    ok("换到矮屏按新屏重算高度", act == (700, 364), "返回 %s" % (act,))

    st = {'wa': (1920, 728), 'h': 364, 'pending': 364, 'user': False}
    ok("自己 resize 的回帧不判成人手改",
       lb_style._follow_step(st, (1920, 728), 700, 364) is None
       and st['user'] is False and st['pending'] is None)

    # 内容比目标高时 WM 不会照单给（黑白 557 > 364），不算人手改，
    # 否则换个矮屏就永久停掉跟随
    st = {'wa': (1920, 728), 'h': 364, 'pending': 364, 'user': False}
    lb_style._follow_step(st, (1920, 728), 700, 557)
    ok("最小尺寸挡住 resize 不算人手改", st['user'] is False)

    st = {'wa': (1920, 1032), 'h': 516, 'pending': None, 'user': False}
    lb_style._follow_step(st, (1920, 1032), 700, 600)
    ok("人手拖过边框后不再自动改",
       st['user'] is True
       and lb_style._follow_step(st, (1920, 728), 700, 600) is None)

    st = {'wa': (1920, 1032), 'h': 516, 'pending': None, 'user': False}
    ok("同屏拖动不动尺寸",
       lb_style._follow_step(st, (1920, 1032), 700, 516) is None)

    st = {'wa': (1920, 1032), 'h': 516, 'pending': None, 'user': False}
    ok("换到同分辨率的屏也不动",
       lb_style._follow_step(st, (1920, 1032), 900, 516) is None)

    # 自定义高度策略：直方图面板在半屏之上还要加分栏带的高度。传了
    # height_fn 就以它为准，frac 忽略；旧调用不传则行为完全不变。
    hf = lambda wa: int(wa[1] * 0.5) + 104
    ok("height_fn 覆盖默认半屏算法",
       lb_style._target_height((1920, 1032), height_fn=hf) == 620)
    ok("不传 height_fn 时仍是半屏",
       lb_style._target_height((1920, 1032)) == 516)
    st = {'wa': (1920, 1032), 'h': 620, 'pending': None, 'user': False}
    act = lb_style._follow_step(st, (1920, 728), 700, 620, height_fn=hf)
    ok("换屏跟随也走自定义高度", act == (700, 468), "返回 %s" % (act,))

    # 自己人 resize 登记：切空间时主动加高，不能被误判成人手拖边框
    dlg = Gtk.Dialog.new()
    lb_style.follow_monitor(dlg)
    ok("follow_monitor 暴露登记接口", lb_style.note_own_resize(dlg, 725) is True)
    st = dlg._lb_follow_st
    ok("登记的高度进 pending", st['pending'] == 725 and st['h'] == 725)
    lb_style._follow_step(st, st['wa'], 734, 725)
    ok("登记的回帧不判人手改", st['user'] is False and st['pending'] is None)
    dlg.destroy()


def test_transient_policy():
    """`GimpUi.window_set_transient` 只能在 lb_style 里出现，且 Windows 上不走。

    GIMP 3.2.8 的 Win32 实现：窗口 map 时装 WinEvent 钩子，前台切到别的进程
    就 `ShowWindow(SW_HIDE)` 把该进程所有插件窗口藏起来。实测调过它的进程里，
    对话框（以及之后新建的 Gtk 顶层窗口）`IsWindowVisible` 都是 0——用户看到
    的就是「插件界面一直不出现」，插件却停在 `dlg.run()`。之前 17 个插件各自
    写了一遍 `GimpUi.init(); GimpUi.window_set_transient(dlg)`，每个都中招。
    现在统一走 `lb_style.attach_dialog` / `lb_style.window_transient`。
    """
    import io
    bad = []
    root = os.path.join(ROOT, "plugin")
    for dirpath, _dirs, files in os.walk(root):
        for f in files:
            if not f.endswith(".py"):
                continue
            path = os.path.join(dirpath, f)
            rel = os.path.relpath(path, ROOT).replace(os.sep, "/")
            if rel == "plugin/_shared/lb_style.py":
                continue
            if "window_set_transient" in io.open(path, encoding="utf-8").read():
                bad.append(rel)
    ok("别处不直接调 GimpUi.window_set_transient（都在 lb_style 里兜住）",
       not bad, "源码里出现调用：%s" % ("、".join(bad) or "无"))

    style = io.open(os.path.join(ROOT, "plugin", "_shared", "lb_style.py"),
                    encoding="utf-8").read()
    ok("lb_style 提供 attach_dialog / window_transient / _win_front",
       all(k in style for k in ("def attach_dialog(", "def window_transient(",
                                "def _win_front(")))
    ok("attach_dialog 只在非 Windows 上挂 transient",
       "if not is_win:" in style and "if is_win:" in style and
       "_win_front(dlg)" in style)
    ok("Windows 上 attach_dialog 走 Win32 置顶（SetWindowPos 带 argtypes）",
       "SetWindowPos.argtypes" in style and "HWND(-1)" in style)
    ok("window_transient 在 Windows 上改走 _win_front",
       "def window_transient" in style and
       style.split("def window_transient", 1)[1].split("def ", 1)[0].count("_win_front(dlg)") >= 1)


def main():
    test_helper()
    test_fit()
    test_static()
    test_transient_policy()
    test_skin()
    test_runtime()
    if FAIL:
        print("\n失败 %d 条：" % len(FAIL))
        for f in FAIL:
            print("  " + f)
        raise AssertionError("check_plugin_dialogs: %d 条失败" % len(FAIL))
    print("\n全部通过（%d 条断言）" % OK)


main()
