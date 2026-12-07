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
        if auto or not (custom or panel):
            ok("%s 导入了 lb_dialog" % rel, "import lb_dialog" in src)
        ok("%s 在 run() 里弹对话框" % rel, auto or custom or panel,
           "custom" if custom and not auto else ("panel" if panel else ""))
        # 取消时必须返回 CANCEL，否则用户点「取消」照样会跑一遍。
        # 常驻面板没有取消语义（点一下就生效，窗口一直开着），豁免。
        ok("%s 取消时返回 CANCEL" % rel,
           "PDBStatusType.CANCEL" in src or panel)
        # GTK3 的控件默认不可见，`dlg.run()` 只 show 对话框自己、不递归 show 子控件。
        # 自己 new 出来的 Gtk.Dialog 少了 show_all，弹出来就只剩标题栏和
        # 「取消/应用」两个按钮，正文整块空白——参数注册、控件创建全都正常，
        # 回归里也只有把对话框截图出来才看得见。曲线插件空过一版就是这么来的。
        if "Gtk.Dialog.new()" in src or "Gtk.Window.new(" in src:
            ok("%s 自建的对话框 show_all" % rel, "show_all(" in src,
               "GTK3 不会自动显示子控件")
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
        if "Gtk.Dialog.new()" in src:
            # 两种贴法都算：套 skin_dialog/skin_panel（整块内容收进卡片），
            # 或者自己用 lb_style.card() 拼（curves 这种多栏布局）。只看
            # 「有没有用共享皮肤」，不规定用哪个函数。
            ok("%s 自建的对话框贴皮" % rel,
               ("skin_dialog(" in src or "skin_panel(" in src
                or ("import lb_style" in src and "card(" in src)),
               "不贴皮就退回裸 GTK 表单")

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


def test_preview_scale():
    """双分辨率预览：拖动中的草稿必须放大到画布，否则一拖画面就缩一圈。

    六个对话框都在拖动时用 DRAG_EDGE 出低清图、停手后换 PREVIEW_EDGE；
    绘制那一步必须把 pixbuf 缩放（cr.scale / scale_simple）到 allocated
    尺寸。漏掉的话 pixbuf 一变小，预览就缩在画布中间，松手又弹回满格。
    curves 五个空间共用同一个对话框，漏一次就是五个地方一起跳。
    """
    found = 0
    for name, path, src in plugin_sources():
        if "DRAG_EDGE" not in src or "PREVIEW_EDGE" not in src:
            continue
        found += 1
        rel = os.path.relpath(path, ROOT).replace("\\", "/")
        ok("%s 草稿预览按画布缩放" % rel,
           ("cr.scale(" in src or "scale_simple(" in src),
           "拖动中 pixbuf 比画布小，不缩放会一拖就缩、松手又弹回")
    ok("存在双分辨率预览的插件", found >= 5, "实际 %d 个" % found)


def test_helper():
    """助手自身的语义：非交互模式绝不弹框，空参数不弹空框。"""
    sys.path.insert(0, os.path.join(ROOT, "plugin", "_shared"))
    import lb_dialog
    ok("NONINTERACTIVE 不弹框",
       lb_dialog.run_dialog(None, Gimp.RunMode.NONINTERACTIVE, None) is True)
    ok("WITH_LAST_VALS 不弹框",
       lb_dialog.run_dialog(None, Gimp.RunMode.WITH_LAST_VALS, None) is True)


def main():
    test_helper()
    test_static()
    test_skin()
    test_preview_scale()
    test_runtime()
    if FAIL:
        print("\n失败 %d 条：" % len(FAIL))
        for f in FAIL:
            print("  " + f)
        raise AssertionError("check_plugin_dialogs: %d 条失败" % len(FAIL))
    print("\n全部通过（%d 条断言）" % OK)


main()
