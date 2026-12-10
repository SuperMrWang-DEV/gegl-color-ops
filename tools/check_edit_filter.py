#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""回归：`lb-plugin-edit-filter` —— 栈识别、算子映射、跨插件调用。

    python tools/check_edit_filter.py

为什么不用 python-fu-eval 直接测：`Gimp.get_pdb()` 只在真正的插件进程里可用
（`gimp_pdb_new` 要求 plug_in），在 python-eval 里会断言失败。所以测试过程写在
edit-filter 插件自己身上，只有 `LB_SELFTEST=1` 时才注册（`lb-plugin-edit-filter-selftest`），
平时不进 PDB、也不进菜单。

这里负责：设环境变量、用 script-fu 调那个过程、把输出里的「N/M 通过」转给
run_plugin_checks 认。
"""

import os
import shutil
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PROC = 'lb-plugin-edit-filter-selftest'


def find_gimp():
    env = os.environ.get("LB_GIMP")
    if env and os.path.exists(env):
        return env
    for exe in ("gimp-console-3.2.exe", "gimp-console-3.0.exe",
                "gimp-console-3", "gimp-console"):
        hit = shutil.which(exe)
        if hit:
            return hit
    for base in ("C:/Program Files/GIMP 3/bin", "D:/fastsoftware/GIMP 3/bin",
                 "C:/Program Files/GIMP 2.99/bin",
                 "/usr/bin", "/usr/local/bin",
                 "/Applications/GIMP-3.app/Contents/MacOS"):
        for exe in ("gimp-console-3.2.exe", "gimp-console-3.0.exe",
                    "gimp-console-3", "gimp-console"):
            p = os.path.join(base, exe)
            if os.path.exists(p):
                return p
    return None


def pluginrc_paths():
    """GIMP 的插件缓存（pluginrc）位置：查询过一遍就写进去，下次不再重跑
    do_query_procedures。自测过程靠 LB_SELFTEST 才注册，所以缓存里没有它
    ——不删缓存，进程里就找不到这个 PDB 过程。"""
    home = os.path.expanduser("~")
    cands = [os.path.join(os.environ.get("APPDATA", ""), "GIMP"),
             os.path.join(home, ".config", "GIMP"),
             os.path.join(home, "Library", "Application Support", "GIMP")]
    hits = []
    for base in cands:
        if not base or not os.path.isdir(base):
            continue
        for ver in sorted(os.listdir(base)):
            p = os.path.join(base, ver, "pluginrc")
            if os.path.exists(p):
                hits.append(p)
    return hits


def main():
    gimp = find_gimp()
    if not gimp:
        print("找不到 gimp-console（设 LB_GIMP 指过去）")
        return 2

    # 缓存挪走 → GIMP 重新 query 一遍（这时 LB_SELFTEST 才起作用）→ 跑完还原
    saved = []
    for p in pluginrc_paths():
        try:
            os.replace(p, p + ".selftest-bak")
            saved.append(p)
        except OSError:
            pass

    env = dict(os.environ)
    env["LB_SELFTEST"] = "1"
    env["LB_COMFY_AUTOSTART"] = "0"
    cmd = [gimp, "-i", "-c", "-d", "-f",
           "--batch-interpreter=plug-in-script-fu-eval",
           "-b", "(%s)" % PROC, "--quit"]

    try:
        proc = subprocess.run(cmd, cwd=ROOT, env=env, stdout=subprocess.PIPE,
                              stderr=subprocess.STDOUT, timeout=900)
        out = proc.stdout.decode("utf-8", "replace")
    finally:
        for p in saved:
            try:
                if os.path.exists(p):
                    os.remove(p)          # 这次写的缓存带着自测过程，丢掉
                os.replace(p + ".selftest-bak", p)
            except OSError:
                pass

    # 只放行断言行和收尾统计，其余（GIMP 启动日志）压掉，避免刷屏
    for line in out.splitlines():
        s = line.strip()
        if s.startswith(("ok ", "FAIL ")) or "通过" in s or "失败：" in s:
            print(line)

    if "通过" not in out:
        tail = "\n".join(out.strip().splitlines()[-8:])
        print("输出里没有统计行，最后几行：\n%s" % tail)
        return 1
    return 0 if "失败：" not in out else 1


if __name__ == '__main__':
    sys.exit(main())
