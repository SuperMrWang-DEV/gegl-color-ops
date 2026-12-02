# -*- coding: utf-8 -*-
"""量「Lab 调一步涨多少内存」——直接读进程私有内存，不靠 GIMP 的自报。

    "D:/fastsoftware/GIMP 3/bin/gimp-console-3.2.exe" -i -c -d -f \
        --batch-interpreter=python-fu-eval \
        -b "exec(open(r'<repo>/tools/measure_lab_memsize.py').read())" --quit

对照两组：undo 开 / undo 关。同一组里做 N 步 lb:lab-levels 应用。
"""
import ctypes
import ctypes.wintypes as wt

import gi
gi.require_version('Gimp', '3.0')
gi.require_version('Gegl', '0.4')
from gi.repository import Gimp, Gegl


class PMC(ctypes.Structure):
    _fields_ = [('cb', wt.DWORD), ('PageFaultCount', wt.DWORD),
                ('PeakWorkingSetSize', ctypes.c_size_t),
                ('WorkingSetSize', ctypes.c_size_t),
                ('QuotaPeakPagedPoolUsage', ctypes.c_size_t),
                ('QuotaPagedPoolUsage', ctypes.c_size_t),
                ('QuotaPeakNonPagedPoolUsage', ctypes.c_size_t),
                ('QuotaNonPagedPoolUsage', ctypes.c_size_t),
                ('PagefileUsage', ctypes.c_size_t),
                ('PeakPagefileUsage', ctypes.c_size_t),
                ('PrivateUsage', ctypes.c_size_t)]


_K32 = ctypes.WinDLL('kernel32', use_last_error=True)
_PSAPI = ctypes.WinDLL('psapi', use_last_error=True)
_PSAPI.GetProcessMemoryInfo.argtypes = [wt.HANDLE, ctypes.POINTER(PMC), wt.DWORD]
_PSAPI.GetProcessMemoryInfo.restype = wt.BOOL


def priv_mb():
    p = PMC()
    p.cb = ctypes.sizeof(PMC)
    h = _K32.GetCurrentProcess()
    if not _PSAPI.GetProcessMemoryInfo(h, ctypes.byref(p), p.cb):
        return -1.0
    return p.PrivateUsage / 1048576.0


W, H = 4000, 3000
OP = 'lb:lab-levels'
LOAD = Gegl.Color.new('white')


def make_image(nlayers=1):
    img = Gimp.Image.new(W, H, Gimp.ImageBaseType.RGB)
    for i in range(nlayers):
        lay = Gimp.Layer.new(img, 'L%d' % i, W, H, Gimp.ImageType.RGBA_IMAGE,
                             100.0, Gimp.LayerMode.NORMAL)
        img.insert_layer(lay, None, 0)
        f = Gimp.DrawableFilter.new(lay, 'gegl:noise-rgb', 'fill')
        f.update()
        lay.append_filter(f)
        lay.merge_filter(f)
        touch(lay)
    return img


def touch(lay):
    """读一小块像素，逼 GEGL 真正求值（否则 tile 是 lazy 的，测不到内存）。"""
    lay.get_buffer().get(Gegl.Rectangle.new(0, 0, 4, 4), 1.0,
                         "R'G'B'A u8", Gegl.AbyssPolicy.NONE)


def do_step(img):
    """模拟面板「应用一次」：挂 lb:lab-levels 并烘焙。"""
    lay = img.get_layers()[0]
    filt = Gimp.DrawableFilter.new(lay, OP, 'lab step')
    cfg = filt.get_config()
    cfg.set_property('L-in-black', 6.0)
    cfg.set_property('L-in-white', 94.0)
    cfg.set_property('L-gamma', 0.95)
    filt.update()
    lay.append_filter(filt)
    lay.merge_filter(filt)
    touch(lay)


def run(label, undo_on, steps):
    img = make_image()
    base = priv_mb()
    print('RUN %s undo_on=%s start %.1f MB' % (label, undo_on, base), flush=True)
    if not undo_on:
        try:
            img.undo_disable()
        except Exception as e:
            print('  undo_disable failed: %s' % e, flush=True)
    for i in range(steps):
        do_step(img)
        print('  step %d -> %.1f MB (+%.1f)' % (i + 1, priv_mb(), priv_mb() - base),
              flush=True)
    img.delete()
    print('RUN-END %s' % label, flush=True)


def main():
    print('GIMP %s' % '.'.join(str(x) for x in Gimp.version()), flush=True)
    run('undo-on', True, 6)
    run('undo-off', False, 3)
    print('MEASURE-DONE', flush=True)


main()
