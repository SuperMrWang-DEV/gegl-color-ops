#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""===========================================================================
 SuperMrWang · 变形滤镜「fx 再次编辑」的 Python 侧（配 common/lb_op_watch.h）
 ---------------------------------------------------------------------------
 背景   GIMP 3 里点图层 fx 列表的一条滤镜，打开的是 GIMP 按算子 pspec 现场
        拼的通用属性框，拉不起插件的自定义界面（项目里 edit-filter 那一套
        是另开菜单入口绕过去）。参照 hexsian/puppet-warp-gimp 的
        filter-dialog watcher：C 侧（算子 DLL，在 GIMP 主进程里）用 GTK
        map 钩子认出那个通用框，把它隐藏并写 trigger 文件；这里在插件的
        PERSISTENT 过程里用 Gio 文件监视 trigger，找到对应的 image/layer，
        拉起真正的钉子/网格编辑器；编辑器画完第一帧回 ack，C 侧才把隐藏框
        Cancel 掉（GIMP 才会清掉临时预览滤镜、解除主线程阻塞）。

        窗口标题 → 图像：trigger 第二行是对话框 transient 父窗口标题，GIMP
        图像窗口标题含 "<图像名>-<图像 id>.<n>"，据此认准点的是哪个标签页。
        图层：GIMP 打开通用框时会给被点的那层挂一条新的预览滤镜，所以
        「同一算子的滤镜 id 最大、且该层有 2 条以上」的那层就是正在编辑的层，
        不需要用户先选中它。

 调试   LB_WATCH=0 关掉拦截（C 侧不装钩子、这里也不注册 watcher）
        LB_DEBUG=1 打印 target 选择日志
 ========================================================================="""

import os
import sys
import time
import traceback

import gi
gi.require_version('Gimp', '3.0')
from gi.repository import Gimp, GLib, Gio


_STATE = {
    'pending': False,      # 有一次被拦截的点击正等着我们的编辑器起来
    'ack': None,           # ack 文件路径（由 watch_loop 填）
    'monitor': None,       # Gio.FileMonitor 引用，必须留着
}


def watch_enabled():
    """LB_WATCH=0 关掉整条拦截链路（C 侧同样认这个环境变量）。"""
    return os.environ.get('LB_WATCH', '1') != '0'


def _debug():
    return bool(os.environ.get('LB_DEBUG'))


def tmp_path(name):
    return os.path.join(GLib.get_tmp_dir(), name)


def walk_layers(layers):
    for l in (layers or []):
        yield l
        try:
            if l.is_group():
                yield from walk_layers(l.get_children())
        except Exception:
            pass


def _has_filter(layer, filter_op):
    try:
        for f in (layer.get_filters() or []):
            try:
                if f.get_operation_name() == filter_op:
                    return True
            except Exception:
                continue
    except Exception:
        pass
    return False


def read_hint(trigger):
    """trigger 第二行：被点滤镜所属图像窗口的标题（没有就返回 ""）。"""
    try:
        with open(trigger, 'r', encoding='utf-8', errors='replace') as fh:
            parts = fh.read().split('\n', 1)
        return parts[1].strip() if len(parts) > 1 else ''
    except Exception:
        return ''


def editing_layer(img, filter_op):
    """GIMP 自己的滤镜工具正在编辑的那一层。

    它会给被点的那层挂一条新的预览滤镜（id 最大），所以「同一算子滤镜 id
    最大、且该层有 2 条以上」的层就是 fx 里点中的那层——即使它不是当前
    选中的层。
    """
    best = None            # (最大 filter id, 图层, 该层该算子滤镜条数)
    for l in walk_layers(list(img.get_layers() or [])):
        ids = []
        for f in (l.get_filters() or []):
            try:
                if f.get_operation_name() != filter_op:
                    continue
                ids.append(int(f.get_property('id')))
            except Exception:
                continue
        if ids and (best is None or max(ids) > best[0]):
            best = (max(ids), l, len(ids))
    if best is not None and best[2] >= 2:
        return best[1]
    return None


def find_target(filter_op, hint=''):
    """挑 (image, drawable)：标题命中的图像里正在编辑的层 → 该图选中层里带
    滤镜的 → 任意带滤镜的层 → 选中层兜底。全没有就返回 None。"""
    try:
        images = list(Gimp.get_images() or [])
    except Exception:
        images = []

    fallback = None
    any_with_filter = None
    matched = False

    if hint:
        try:
            mine = [i for i in images
                    if ('%s-%d.' % (i.get_name(), i.get_id())) in hint]
            if mine:
                images = mine + [i for i in images if i not in mine]
                matched = True
        except Exception:
            pass
        if _debug():
            print('[warp-watch] target: image matched=%s' % matched, flush=True)

    if matched:
        try:
            el = editing_layer(images[0], filter_op)
        except Exception:
            el = None
        if el is not None:
            if _debug():
                print('[warp-watch] target: editing layer id=%s (preview filter)'
                      % el.get_id(), flush=True)
            return images[0], el

    for i, img in enumerate(images):
        try:
            sel = list(img.get_selected_drawables() or [])
        except Exception:
            sel = []

        for d in sel:
            if _has_filter(d, filter_op):
                return img, d

        if fallback is None and len(sel) == 1 and isinstance(sel[0], Gimp.Layer):
            fallback = (img, sel[0])

        if any_with_filter is None:
            for l in walk_layers(list(img.get_layers() or [])):
                if _has_filter(l, filter_op):
                    any_with_filter = (img, l)
                    break

        if matched and i == 0 and any_with_filter:
            return any_with_filter

    return any_with_filter or fallback


def request_ack(ack=None):
    """告诉 C 侧「编辑器已起来（或这次放弃）」，可以把隐藏的通用框 Cancel 了。"""
    if not _STATE['pending']:
        return
    _STATE['pending'] = False
    path = ack or _STATE['ack']
    if not path:
        return
    try:
        with open(path, 'w') as fh:
            fh.write('1')
    except Exception:
        pass
    if _debug():
        print('[warp-watch] ack', flush=True)


def watch_loop(procedure, plugin, proc_name, filter_op, trigger_name):
    """PERSISTENT 过程的主体：监听 trigger → 拉起 plugin.run() → 收尾。

    阻塞在 GLib.MainLoop() 里直到 GIMP 退出；空闲时无定时器、无轮询
    （inotify 事件驱动，只有文件监视不可用时才退回 500 ms 轮询）。
    """
    try:
        procedure.persistent_ready()
        plugin.persistent_enable()
    except Exception as exc:
        print('[warp-watch] watcher init failed: %s' % exc, flush=True)
        return procedure.new_return_values(Gimp.PDBStatusType.CANCEL, None)

    # Windows 下 GIMP 拉起 PERSISTENT 插件用的是 python.exe（控制台子系统），
    # 会多出两个黑框。进程是我们自己的、只跑这个 watcher，直接藏掉它的控制台。
    if sys.platform == 'win32':
        try:
            import ctypes
            hwnd = ctypes.windll.kernel32.GetConsoleWindow()
            if hwnd:
                ctypes.windll.user32.ShowWindow(hwnd, 0)
        except Exception:
            pass

    trigger = tmp_path(trigger_name)
    ack = tmp_path(trigger_name + '-ack')
    _STATE['ack'] = ack
    state = {'busy': False, 'retries': 0}

    def _call_editor(hint):
        """取目标 → 建 config → 走插件原来的 run()（返回值没人看）。"""
        _STATE['pending'] = True
        target = find_target(filter_op, hint)
        if _debug():
            print('[warp-watch] target: %s' % (
                'image=%s layer=%s' % (target[0].get_id(), target[1].get_id())
                if target else 'none'), flush=True)
        if target is None:
            request_ack(ack)
            return
        img, drw = target
        pdb = Gimp.get_pdb()
        main_proc = pdb.lookup_procedure(proc_name)
        if main_proc is None:
            request_ack(ack)
            return
        cfg = main_proc.create_config()
        try:
            cfg.set_property('run-mode', Gimp.RunMode.INTERACTIVE)
            cfg.set_property('image', img)
            cfg.set_core_object_array('drawables', [drw])
        except Exception:
            traceback.print_exc()
        plugin._watch_mode = True
        try:
            plugin.run(main_proc, Gimp.RunMode.INTERACTIVE, img, [drw], cfg, None)
        except Exception:
            traceback.print_exc()
        finally:
            plugin._watch_mode = False
            request_ack(ack)
            try:
                import gc
                gc.collect()
            except Exception:
                pass

    def fire():
        if state['busy']:
            # 编辑器还开着又被点了一次：这一次的隐藏框直接放掉，别排队
            try:
                os.unlink(trigger)
            except Exception:
                pass
            request_ack(ack)
            return False
        hint = read_hint(trigger)
        try:
            os.unlink(trigger)
        except FileNotFoundError:
            return False
        except Exception:
            # Windows：C 侧可能还开着文件句柄，稍后重试
            if state['retries'] < 40:
                state['retries'] += 1
                GLib.timeout_add(25, lambda: (fire(), False)[1])
            return False
        state['retries'] = 0
        state['busy'] = True
        try:
            _call_editor(hint)
        finally:
            state['busy'] = False
        return False

    def on_event(_mon, gfile, other, event):
        names = set()
        for f in (gfile, other):
            try:
                if f is not None:
                    names.add(f.get_basename())
            except Exception:
                pass
        if trigger_name not in names:
            return
        if event in (Gio.FileMonitorEvent.CREATED,
                     Gio.FileMonitorEvent.CHANGES_DONE_HINT,
                     Gio.FileMonitorEvent.CHANGED,
                     Gio.FileMonitorEvent.RENAMED,
                     Gio.FileMonitorEvent.MOVED_IN):
            GLib.idle_add(lambda: (fire(), False)[1],
                          priority=GLib.PRIORITY_HIGH)

    try:
        monitor = Gio.File.new_for_path(
            os.path.dirname(trigger)).monitor_directory(
                Gio.FileMonitorFlags.WATCH_MOVES, None)
        monitor.connect('changed', on_event)
        _STATE['monitor'] = monitor
        try:
            os.unlink(trigger)          # 丢掉上次崩溃残留的 trigger
        except OSError:
            pass
    except Exception as exc:
        print('[warp-watch] file monitor unavailable (%s); polling' % exc,
              flush=True)
        GLib.timeout_add(
            500, lambda: (os.path.exists(trigger) and fire(), True)[1])

    GLib.MainLoop().run()
    return procedure.new_return_values(Gimp.PDBStatusType.SUCCESS, None)
