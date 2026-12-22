#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""===========================================================================
 SuperMrWang · 以插件界面编辑 —— GIMP 3 Python 插件
 ---------------------------------------------------------------------------
 purpose   滤镜列表里双击一条滤镜，GIMP 打开的是「算子形态」的通用属性框，
           不是我们的对话框。原因是那条路走
           `gimp_gegl_procedure_new(image, filter, ..., operation, ...)`
           （app/widgets/gimpdrawabletreeview-filters.c），界面由
           `gimp_operation_config_get_type()` 按算子 pspec 现场拼
           （app/operations/gimp-operation-config.c），自定义 UI 只认 GIMP 内部
           注册过的算子。GEGL 也没有 button 类属性，所以那个框里加不了按钮。

           这个入口补的就是这一步：扫当前图层的滤镜栈，认出栈里属于我们的
           算子（`lb:` 前缀），换成对应的插件过程再跑一次。参数不用传——插件
           自己会用 find_filter + load_settings 把同一份 config 读回来。

 menu      滤镜 / 图层菜单顶层的「以插件界面编辑…」（和 SuperMrWang 组平级，
           不进它的子菜单；Search Actions 里搜 "edit filter" 也到）

 note      一次只处理栈顶那条；栈里有多条时弹一个列表让你选。目标插件没装、
           或者这个算子还没配套对话框时，给一句提示就返回，不改任何像素。

 license   GPL-3.0-or-later，见工程根目录 LICENSE
 ==========================================================================="""

import os
import sys

import gi
gi.require_version('Gimp', '3.0')
gi.require_version('Gtk', '3.0')
from gi.repository import Gimp, GLib, Gtk      # noqa: E402

_HERE = os.path.dirname(os.path.abspath(__file__))
for _cand in (os.path.join(_HERE, '_shared'),
              os.path.normpath(os.path.join(_HERE, '..', '_shared'))):
    if os.path.isdir(_cand):
        sys.path.insert(0, _cand)
        break

from lb_i18n import _                          # noqa: E402
import lb_style as ST                           # noqa: E402
import edit_targets as ET                      # noqa: E402

PROC = 'lb-plugin-edit-filter'
SELFTEST = PROC + '-selftest'


# ---- 选一条 / pick one of several -------------------------------------------

def pick(items):
    """栈里有多条时让用户挑一条。返回算子名，取消返回 None。"""
    # Gtk 控件要在 GimpUi 初始化之后才能建；attach_dialog 同时负责 init、
    # 把框挂到 GIMP 主窗口（别藏在主窗后面）和显示。
    ST.install_css()
    dlg = Gtk.Dialog(title=_("Edit as Plug-in"))
    dlg.get_style_context().add_class('lb-dialog')
    dlg.set_default_size(440, 210)
    dlg.add_button(_("Cancel"), Gtk.ResponseType.CANCEL)
    dlg.add_button(_("Open"), Gtk.ResponseType.OK)
    dlg.set_default_response(Gtk.ResponseType.OK)

    area = dlg.get_content_area()
    area.set_spacing(0)
    outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
    outer.set_border_width(14)
    area.pack_start(outer, True, True, 0)
    outer.pack_start(ST.header("EDIT", _("Edit as Plug-in"),
                               _("pick the filter to open")), False, False, 0)
    card = ST.card(8)
    outer.pack_start(card, True, True, 0)

    hint = ST.label(
        _("This layer has more than one SuperMrWang filter. "
          "Pick the one to open:"), dim=True)
    hint.set_line_wrap(True)
    card.pack_start(hint, False, False, 0)

    lst = Gtk.ListBox()
    lst.set_selection_mode(Gtk.SelectionMode.SINGLE)
    for op, filt in items:
        row = Gtk.ListBoxRow()
        hbox = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        hbox.set_margin_top(6)
        hbox.set_margin_bottom(6)
        hbox.set_margin_start(8)
        hbox.set_margin_end(8)
        name = Gtk.Label(label=filt.get_name() or op)
        name.set_xalign(0.0)
        opname = Gtk.Label(label=op)
        opname.set_xalign(1.0)
        opname.get_style_context().add_class('dim-label')
        hbox.pack_start(name, True, True, 0)
        hbox.pack_start(opname, False, False, 0)
        row.add(hbox)
        row.set_data('op', op)
        lst.add(row)
    card.pack_start(lst, True, True, 0)
    lst.select_row(lst.get_row_at_index(0))
    ST._style_action_buttons(dlg)

    ST.attach_dialog(dlg, PROC)          # init + transient + show_all + present
    resp = dlg.run()
    row = lst.get_selected_row()
    dlg.destroy()
    if resp != Gtk.ResponseType.OK or row is None:
        return None
    return row.get_data('op')


# ---- 打开目标插件 / open the target plug-in ---------------------------------

def fail(procedure, message):
    Gimp.message(message)
    return procedure.new_return_values(
        Gimp.PDBStatusType.EXECUTION_ERROR, GLib.Error(message))


def open_plugin(image, drawable, proc_name, run_mode):
    """按过程名把对应的插件对话框拉起来。返回 PDBStatusType。

    run_mode 透传：交互式进来就开对话框，脚本批量进来就跑非交互——否则脚本
    调用会卡在一个没人点的框上。
    """
    pdb = Gimp.get_pdb()
    target = pdb.lookup_procedure(proc_name)
    cfg = target.create_config()
    cfg.set_property('run-mode', run_mode)
    cfg.set_property('image', image)
    # drawables 是 core object array，普通 set_property 传 list 会被拒
    # （TypeError: could not convert ... to type 'GimpCoreObjectArray'）
    cfg.set_core_object_array('drawables', [drawable])
    return target.run(cfg).index(0)


# ---- 回归 / self-test -------------------------------------------------------

def selftest():
    """栈识别、映射、跨插件调用。返回全部通过与否。"""
    rows = []

    def chk(cond, label):
        rows.append((bool(cond), label))
        print('  %s %s' % ('ok  ' if cond else 'FAIL', label))

    # 表本身
    chk(all(op.startswith('lb:') for op in ET.TARGETS),
        "TARGETS 的键都以 lb: 开头")
    chk(all(p.startswith('lb-plugin-') for p in ET.TARGETS.values()),
        "TARGETS 的值都以 lb-plugin- 开头")
    chk(ET.target('lb:levels') == 'lb-plugin-levels', "lb:levels 映射正确")
    chk(ET.target('lb:not-a-real-op') is None, "未知算子返回 None")

    # 菜单位置：跨家族的总入口挂在滤镜 / 图层菜单顶层，不能掉进自己的
    # SuperMrWang 子菜单里——那样用户得先知道它属于哪个组才能找到
    pdb = Gimp.get_pdb()
    main = pdb.lookup_procedure(PROC)
    paths = list(main.get_menu_paths()) if main else []
    flat = [p if isinstance(p, str) else str(p) for p in paths]
    chk(any(p.lstrip('/').endswith('Edit as Plug-in...') and
            p.count('/') <= 1 for p in flat),
        "入口在菜单顶层（当前：%s）" % ('、'.join(flat) or '无'))
    chk(not any('/SuperMrWang/' in p for p in flat),
        "入口不在 SuperMrWang 子菜单里")

    # 覆盖面：凡是有「读回参数」对话框的家族都得在表里，少一个就等于那个
    # 滤镜在列表里点不出自己的界面
    expect = [
        'lb:levels', 'lb:lab-levels', 'lb:lch-levels', 'lb:hsl-levels',
        'lb:hsb-levels', 'lb:hsi-levels', 'lb:hsy-levels', 'lb:cmyk-levels',
        'lb:hue-saturation', 'lb:hsl-bands', 'lb:gradient-map', 'lb:agx',
        'lb:replace-color', 'lb:point-color',
        'lb:rgb-domain-grayscale',
        'lb:channel-mixer-plus', 'lb:clarity-dehaze',
        'lb:cmyk-primary-correction',
        'lb:lab-curves', 'lb:lch-curves', 'lb:hsv-curves', 'lb:hsb-curves',
        'lb:hsi-curves', 'lb:hsy-curves', 'lb:cmyk-curves',
        'lb:lch-pull', 'lb:lens-correction', 'lb:xyz-multiply',
        'lb:color-grading', 'lb:mesh-warp', 'lb:puppet-warp',
        'lb:layer-style', 'lb:max-min',
    ]
    missing = [op for op in expect if op not in ET.TARGETS]
    chk(not missing,
        "十个家族 %d 个算子都在表里（缺：%s）"
        % (len(expect), '、'.join(missing) or '无'))
    extra = [op for op in ET.TARGETS if op not in expect]
    chk(not extra, "表里没有多出来的算子（多：%s）" % ('、'.join(extra) or '无'))

    # 滤镜栈
    img = Gimp.Image.new(32, 32, Gimp.ImageBaseType.RGB)
    layer = Gimp.Layer.new(img, 'selftest', 32, 32,
                           Gimp.ImageType.RGBA_IMAGE, 100,
                           Gimp.LayerMode.NORMAL)
    img.insert_layer(layer, None, 0)
    chk(ET.stack(layer) == [], "空图层没有我们的滤镜")

    layer.append_filter(Gimp.DrawableFilter.new(layer, 'lb:levels', 'levels'))
    chk([op for op, _f in ET.stack(layer)] == ['lb:levels'],
        "挂一条后栈里认出来")

    layer.append_filter(Gimp.DrawableFilter.new(
        layer, 'lb:hue-saturation', 'hue'))
    ops = [op for op, _f in ET.stack(layer)]
    chk(len(ops) == 2, "两条都在栈里")
    chk(ops[0] == 'lb:hue-saturation', "栈顶是最后挂的那条")

    # 过程存在性
    pdb = Gimp.get_pdb()
    missing = [p for p in ET.TARGETS.values() if not pdb.procedure_exists(p)]
    chk(not missing,
        "TARGETS 里的过程都在 PDB 里（缺：%s）" % ('、'.join(missing) or '无'))
    chk(pdb.procedure_exists(PROC), "编辑入口过程已注册")
    chk(not pdb.procedure_exists('lb:levels'), "算子名带冒号不是合法过程名")

    # 表里手写的算子名真能挂上去（打错一个字这里就红）
    layer2 = Gimp.Layer.new(img, 'ops', 32, 32,
                            Gimp.ImageType.RGBA_IMAGE, 100,
                            Gimp.LayerMode.NORMAL)
    img.insert_layer(layer2, None, 0)
    bad_ops = []
    for op in ET.TARGETS:
        try:
            filt = Gimp.DrawableFilter.new(layer2, op, 'probe-' + op)
            layer2.append_filter(filt)
            if filt.get_operation_name() != op:
                bad_ops.append(op)
        except Exception:
            bad_ops.append(op)
    chk(len(ET.stack(layer2)) == len(ET.TARGETS),
        "TARGETS 里 %d 个算子都能挂上（坏：%s）"
        % (len(ET.TARGETS), '、'.join(bad_ops) or '无'))

    # 跨插件调用：drawables 是 core object array，普通 set_property 会拒
    target = pdb.lookup_procedure('lb-plugin-levels')
    cfg = target.create_config()
    cfg.set_property('run-mode', Gimp.RunMode.NONINTERACTIVE)
    cfg.set_property('image', img)
    cfg.set_core_object_array('drawables', [layer])
    back = cfg.get_core_object_array('drawables')
    chk(len(back) == 1 and back[0].get_id() == layer.get_id(),
        "drawables 数组写进去能原样读回")

    res = target.run(cfg)
    chk(res.index(0) == Gimp.PDBStatusType.SUCCESS, "目标插件非交互跑完")
    n_levels = sum(1 for op, _f in ET.stack(layer) if op == 'lb:levels')
    chk(n_levels == 1, "调完没有叠第二条色阶")

    # 「以插件界面编辑」要求目标插件重开时改在同一条滤镜上。非交互连跑两遍，
    # 栈里要正好一条——红了说明那个家族还在 append 新滤镜。
    # 只挑「非交互给默认值时真的会挂滤镜」的几个：曲线 / 可选颜色的非交互
    # 参数为空就当恒等直接返回，挂不上东西，放在这里只会验个寂寞
    for proc in ('lb-plugin-black-white', 'lb-plugin-channel-mixer',
                 'lb-plugin-photo-filter', 'lb-plugin-split-tone',
                 'lb-plugin-clarity-dehaze', 'lb-plugin-lens-correction',
                 'lb-plugin-layer-style', 'lb-plugin-max-min',
                 'lb-plugin-agx', 'lb-plugin-replace-color',
                 'lb-plugin-point-color'):
        img2 = Gimp.Image.new(32, 32, Gimp.ImageBaseType.RGB)
        lay2 = Gimp.Layer.new(img2, 'twice', 32, 32,
                              Gimp.ImageType.RGBA_IMAGE, 100,
                              Gimp.LayerMode.NORMAL)
        img2.insert_layer(lay2, None, 0)
        for _i in range(2):
            t = pdb.lookup_procedure(proc)
            c = t.create_config()
            c.set_property('run-mode', Gimp.RunMode.NONINTERACTIVE)
            c.set_property('image', img2)
            c.set_core_object_array('drawables', [lay2])
            t.run(c)
        n = len(ET.stack(lay2))
        chk(n == 1, "%s 连跑两遍只剩一条滤镜（栈里 %d 条）" % (proc, n))

    n = len(rows)
    bad = [lab for good, lab in rows if not good]
    print('%d/%d 通过' % (n - len(bad), n))
    if bad:
        print('失败：' + '；'.join(bad))
    return not bad


# ---- 过程注册 ---------------------------------------------------------------

class EditFilterPlugin(Gimp.PlugIn):

    def do_set_i18n(self, procname):
        return True, 'gegl-color-ops', None

    def do_query_procedures(self):
        # 回归过程只在 LB_SELFTEST=1 时注册，平时不进 PDB、也不进菜单
        names = [PROC]
        if os.environ.get('LB_SELFTEST'):
            names.append(SELFTEST)
        return names

    def do_create_procedure(self, name):
        if name == SELFTEST:
            return Gimp.Procedure.new(self, name, Gimp.PDBProcType.PLUGIN,
                                      self.run_selftest, None)

        procedure = Gimp.ImageProcedure.new(
            self, name, Gimp.PDBProcType.PLUGIN, self.run, None)
        procedure.set_image_types("RGB*, GRAY*")
        procedure.set_sensitivity_mask(Gimp.ProcedureSensitivityMask.DRAWABLE |
                                       Gimp.ProcedureSensitivityMask.DRAWABLES)
        procedure.set_attribution("SuperMrWang", "SuperMrWang", "2026")
        procedure.set_menu_label(_("Edit as Plug-in..."))
        # 跨家族的总入口，不进 SuperMrWang 子菜单：一层的路径在 GIMP 里
        # 就是 Filters / Layer 菜单下的顶级项，和自己的插件组平级
        procedure.add_menu_path("<Image>/Edit as Plug-in...")
        procedure.add_menu_path("<Layers>/Edit as Plug-in...")
        procedure.set_documentation(
            _("Reopen the SuperMrWang plug-in dialog for the filter on this "
              "layer. Double-clicking a filter in the filter list only opens "
              "GIMP's generic operator options; this entry finds the operator "
              "on the layer and calls the matching plug-in instead."),
            _("Reopen the plug-in dialog for a filter already on the layer."),
            name)
        return procedure

    def run(self, procedure, run_mode, image, drawables, config, data):
        if image is None:
            return fail(procedure, _("Select a layer or one of its masks."))
        if not drawables:
            # 从图像菜单或脚本进来时可能没带 drawables，退回当前选中层
            drawables = image.get_selected_layers()
        if not drawables:
            return fail(procedure, _("Select a layer or one of its masks."))

        drawable = drawables[0]
        items = ET.stack(drawable)
        if not items:
            return fail(procedure, _("This layer has no SuperMrWang filter "
                                     "yet. Run one of the plug-ins first."))

        if len(items) == 1:
            op = items[0][0]
        else:
            op = pick(items)
            if not op:
                return procedure.new_return_values(
                    Gimp.PDBStatusType.CANCEL, None)

        proc_name = ET.target(op)
        if not proc_name:
            return fail(procedure, _("%s cannot be reopened as a plug-in yet: "
                                     "its dialog has no way to read this "
                                     "filter back. Use the filter's own "
                                     "options.") % op)
        if not Gimp.get_pdb().procedure_exists(proc_name):
            return fail(procedure, _("Plug-in %s is not installed.")
                        % proc_name)

        try:
            status = open_plugin(image, drawable, proc_name, run_mode)
        except Exception as exc:
            return fail(procedure, "%s: %s" % (proc_name, exc))
        return procedure.new_return_values(status, GLib.Error())

    def run_selftest(self, procedure, run_mode, config, data=None):
        try:
            good = selftest()
        except Exception:
            import traceback
            traceback.print_exc()
            good = False
        return procedure.new_return_values(
            Gimp.PDBStatusType.SUCCESS if good
            else Gimp.PDBStatusType.EXECUTION_ERROR, GLib.Error())


if __name__ == '__main__':
    Gimp.main(EditFilterPlugin.__gtype__, sys.argv)
