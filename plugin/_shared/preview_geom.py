#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""预览该开多大。

两个变形插件原来把预览写死成 480 / 520 长边。写死是有原因的：预览每拖一下
都要重算一帧，走 numpy 时 480×360 就要 84～97 ms，再大就拖不动了。代价是
对话框一开只有一小块，网格节点挤在一起，把手圆点指甲盖那么大——「预览太小」
说的就是这个。

自从预览改走 C（算子 .dll 里的 mw_render_rgba_u8，同尺寸 9 ms）这个前提就没了，
预览完全可以按屏幕给的余量开。所以尺寸改成算出来的：

    sw, sh = workarea()                    # 主屏可用区，扣掉任务栏
    box = (sw - PANEL_W, sh - PANEL_H)     # 扣掉右边参数栏、标题、按钮条
    fit_box(w, h, *box)                    # 等比塞进去，不放大

纯 Python 兜底（.dll 没装上、别的机器）时仍收回到 FALLBACK_EDGE，不然一帧
几百毫秒，比小更难受。

这个模块不碰 GIMP，只算数：拿不到 Gdk 时按 1920×1040 估。
"""

DEFAULT_WORKAREA = (1920, 1040)

# 对话框里除预览以外占掉的地方：右边参数栏 250 + 盒子间距/边框/窗口边 ≈ 330；
# 上下标题栏、按钮条、左边那行提示 ≈ 220。刻意留宽一点——算到「刚好塞满」
# 就会被窗口管理器顶出去，右下角的按钮就点不着了。
PANEL_W = 330
PANEL_H = 220

# 纯 Python 兜底时的预览长边（就是原来的 480 / 520 那档）
FALLBACK_EDGE = 520

# 再快也别超过这个像素数。ctypes 那条路每帧要把整块像素拷一份、再造一次
# GdkPixbuf，85 万像素大约 40～50 ms 一帧（480×360 是 7～9 ms），拖起来还
# 跟得上手；再多就开始发黏。想让预览更大就抬这个数，代价是拖动手感。
MAX_PIXELS = 850 * 1000

_cache = {}


def _monitor():
    """鼠标所在的显示器，拿不到退回主屏。

    双屏机器上主屏常常是小的那块（本机主屏 1920×1080，副屏 3840×2160）。
    对话框开在哪块屏由用户点菜单位置决定，按指针取屏才不会把 4K 上的
    预览按 1920 的尺寸算。GIMP 3 里指针就在刚点过的菜单项上。
    """
    try:
        import gi
        gi.require_version("Gdk", "3.0")
        from gi.repository import Gdk
        disp = Gdk.Display.get_default()
        if disp is None or disp.get_n_monitors() < 1:
            return None
        mon = None
        try:
            root = Gdk.get_default_root_window()
            ok, x, y = root.get_pointer()
            if ok:
                mon = disp.get_monitor_at_point(x, y)
        except Exception:
            pass
        if mon is None:
            mon = disp.get_primary_monitor() or disp.get_monitor(0)
        return mon
    except Exception:
        return None


def workarea():
    """当前显示器可用区（逻辑像素，已扣任务栏）。默认 1920×1040。"""
    if "wa" not in _cache:
        wa = DEFAULT_WORKAREA
        mon = _monitor()
        if mon is not None:
            try:
                a = mon.get_workarea()
                if a.width > 320 and a.height > 240:
                    wa = (int(a.width), int(a.height))
            except Exception:
                pass
        _cache["wa"] = wa
    return _cache["wa"]


def fit_box(w, h, box_w, box_h):
    """等比缩进框里，**不放大**（小图放大会糊，而且没有信息量）。"""
    w, h = int(w), int(h)
    if w <= 0 or h <= 0:
        return max(1, w), max(1, h)
    s = min(1.0, float(box_w) / w, float(box_h) / h)
    if s >= 1.0:
        return w, h
    return max(1, int(round(w * s))), max(1, int(round(h * s)))


def preview_size(w, h, native=True, edge_cap=None):
    """图层 w×h → 预览该用多少像素。

    native  预览能走 C 那条快路时 True（放开尺寸），否则退回小尺寸。
    edge_cap 额外上限（长边），给确实慢的插件留的余地。
    """
    sw, sh = workarea()
    box_w = max(320, sw - PANEL_W)
    box_h = max(240, sh - PANEL_H)
    if not native:
        box_w = min(box_w, FALLBACK_EDGE)
        box_h = min(box_h, FALLBACK_EDGE)
    if edge_cap:
        box_w = min(box_w, int(edge_cap))
        box_h = min(box_h, int(edge_cap))
    tw, th = fit_box(w, h, box_w, box_h)
    px = tw * th
    if px > MAX_PIXELS:
        s = (float(MAX_PIXELS) / px) ** 0.5
        tw, th = max(1, int(tw * s)), max(1, int(th * s))
    return tw, th


# 调整类对话框的预览上限。这里和变形插件分开算：调整类要么拖滑块时走草稿、
# 要么有 70~90 ms 去抖，单帧到 1~2 M 像素仍跟得住；变形类是全图逐帧重采样，
# 所以继续用 MAX_PIXELS 那个更紧的限。
MAX_PIXELS_DIALOG = 2200 * 1000


def edge(base, cap=None, area=None):
    """调整类插件的预览长边：按当前屏可用区放大，回退时至少是 base。

    原来写死的 440 / 460 / 560 / 600 都是按 1920 屏调的，在 4K 副屏上
    只占一小块。这里按屏幕短边相对 1040 的比例放大，再按 MAX_PIXELS_DIALOG
    封顶（按 4:3 估长边，避免极窄窗口算出天价尺寸）。

    base      老写死值，也是小屏/无 Gdk 时的下限。
    cap       单个插件的硬上限（比如 refine-mask 允许更大），None 用全局上限。
    area      显式可用区 (w, h)。对话框跨屏后按自己所在的屏重算时要传这个，
              不能用 workarea() —— 那个缓存的是插件启动那一刻的指针屏。
    """
    base = int(base)
    sw, sh = area if area else workarea()
    scale = min(2.2, max(1.0, float(sh) / 1040.0))
    want = int(round(base * scale))
    limit = int(cap) if cap else int((MAX_PIXELS_DIALOG * 4.0 / 3.0) ** 0.5)
    return max(base, min(want, limit))


def monitor_workarea(win):
    """窗口所在显示器的可用区；拿不到返回 None。

    GIMP 主窗口在 1080p 主屏上，对话框就在那儿开；拖到 4K 副屏后
    `workarea()` 的缓存还是启动那刻的指针屏，必须按窗口实时重算。
    """
    try:
        import gi
        gi.require_version("Gdk", "3.0")
        from gi.repository import Gdk
        screen = win.get_screen() if win is not None else Gdk.Screen.get_default()
        if screen is None:
            return None
        # get_monitor_at_window 在 Gdk.Display 上（不是 Screen），且要 Gdk.Window。
        # 传进来的是 Gtk.Window 时先取底层 GdkWindow；没 realize 退回主屏。
        display = screen.get_display()
        gdk_win = win.get_window() if hasattr(win, "get_window") else win
        mon = None
        if display is not None and gdk_win is not None:
            try:
                mon = display.get_monitor_at_window(gdk_win)
            except Exception:
                pass
        if mon is None and display is not None:
            mon = display.get_primary_monitor()
        if mon is None:
            return None
        a = mon.get_workarea()
        if a.width > 320 and a.height > 240:
            return (int(a.width), int(a.height))
    except Exception:
        pass
    return None


class FollowMonitor:
    """让对话框跟着自己所在屏重算预览尺寸。

    用 Gtk.Window 的 configure-event 监听移动，显示器一变就回调 callback(edge)。
    只在显示器变化时触发（屏幕内拖动不理），并做 once-per-crossing 去抖。
    """

    def __init__(self, window, base, callback, cap=None):
        self.window = window
        self.base = int(base)
        self.cap = cap
        self.callback = callback
        self.last = None
        window.connect("configure-event", self._on_configure)

    def _on_configure(self, _win, _event):
        wa = monitor_workarea(self.window)
        if wa is None or wa == self.last:
            return False
        self.last = wa
        self.callback(edge(self.base, self.cap, wa))
        return False


def reset_cache():
    """测试用：换掉 workarea 之后让下次重算。"""
    _cache.clear()
