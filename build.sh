#!/usr/bin/env bash
# SuperMrWang · GEGL 算子集合 —— 一键编译
#   用法: ./build.sh            编译到 build/
#         CC=clang ./build.sh   换编译器
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
OUT="$ROOT/build"

# ---------- 1. 定位 gegl-0.4 的 pkg-config ----------
sep=":"
case "$(uname -s)" in MINGW*|MSYS*|CYGWIN*) sep=";" ;; esac

if ! pkg-config --exists gegl-0.4 2>/dev/null; then
  for cand in \
      "/d/fastsoftware/GIMP 3/lib/pkgconfig" \
      "/c/Program Files/GIMP 3/lib/pkgconfig" \
      "${LOCALAPPDATA:-/nonexistent}/Programs/GIMP 3/lib/pkgconfig" \
      "/usr/lib/pkgconfig" \
      "/usr/local/lib/pkgconfig"
  do
    if [ -d "$cand" ] && ls "$cand"/gegl-0.4.pc >/dev/null 2>&1; then
      export PKG_CONFIG_PATH="$cand${PKG_CONFIG_PATH:+$sep$PKG_CONFIG_PATH}"
      echo "· 使用 PKG_CONFIG_PATH=$cand"
      break
    fi
  done
fi

if ! pkg-config --exists gegl-0.4 2>/dev/null; then
  echo "✗ 找不到 gegl-0.4.pc，请先导出 PKG_CONFIG_PATH 指向 GIMP/GEGL 的 pkgconfig 目录" >&2
  exit 1
fi

CFLAGS_GEGL="$(pkg-config --cflags gegl-0.4)"
LIBS_GEGL="$(pkg-config --libs gegl-0.4)"

# ---------- 1.3 fx 属性框拦截用的 GTK3（可选） ----------
# puppet-warp / mesh-warp 在 GIMP 主进程里装 map 钩子，把图层 fx 点开的通用
# 属性框换成真正的钉子/网格编辑器（common/lb_op_watch.h）。GIMP 自带的
# lib/pkgconfig 里一般有 gtk+-3.0.pc；找不到就照旧不带这段编，菜单重开那路
# 不受影响。
CFLAGS_WATCH=""; LIBS_WATCH=""; WATCH_DEF=""
if pkg-config --exists gtk+-3.0 2>/dev/null; then
  CFLAGS_WATCH="$(pkg-config --cflags gtk+-3.0)"
  LIBS_WATCH="$(pkg-config --libs gtk+-3.0)"
  WATCH_DEF="-DLB_OP_WATCH_GTK"
  # GEGL 可能卸载重载模块，钩子指向的代码不能 unmap（Linux 需要
  # -Wl,-z,nodelete；Windows 在 lb_op_watch_start 里把 DLL 钉在内存）
  case "$(uname -s)" in
    Linux) LIBS_WATCH="$LIBS_WATCH -Wl,-z,nodelete" ;;
  esac
  echo "· GTK3 $(pkg-config --modversion gtk+-3.0)：木偶/网格变形启用 fx 属性框拦截"
else
  echo "· 没有 gtk+-3.0.pc：木偶/网格变形不编 fx 属性框拦截（fx 仍走通用框）"
fi

# ---------- 1.4 多语言的额外链接 ----------
# common/i18n.h 在算子载入时自己 bindtextdomain。Linux 的 glibc 自带这个符号，
# macOS 走弱符号（找不到就退化成英文），只有 Windows 的 libintl 是独立 dll、
# 需要显式链一下。
case "$(uname -s)" in
  MINGW*|MSYS*|CYGWIN*) LIBS_I18N="-lintl" ;;
  *)                    LIBS_I18N="" ;;
esac

# ---------- 1.5 选工具链 ----------
# 机器上可能并存多个 gcc（如 Strawberry Perl 自带的 MinGW），它们缺少 libintl.h、
# 且 ABI 与 GIMP 官方 MSYS2 构建不同。这里用「能否预处理 gegl 的头」来筛。
# 注意: pkg-config 输出的路径含转义空格（GIMP\ 3），必须经 eval 展开，
#       否则 -I 会在空格处被切断。
probe() {
  local cc="$1" tmp="$ROOT/.probe.c" rc
  # gi18n-lib.h 要求先定义 GETTEXT_PACKAGE（正式编译时由 common/config.h 提供）
  printf '#define GETTEXT_PACKAGE "probe"\n#include <glib/gi18n-lib.h>\n#include <gegl.h>\n' > "$tmp"
  eval "\"$cc\" -fsyntax-only $CFLAGS_GEGL \"$tmp\"" >/dev/null 2>&1
  rc=$?
  rm -f "$tmp"
  return $rc
}
CANDIDATES=()
[ -n "${CC:-}" ] && CANDIDATES+=("$CC")
CANDIDATES+=("/c/msys64/mingw64/bin/gcc" "/mingw64/bin/gcc" "x86_64-w64-mingw32-gcc" "gcc" "cc" "clang")
TOOLCHAIN=""
for cand in "${CANDIDATES[@]}"; do
  command -v "$cand" >/dev/null 2>&1 || continue
  if probe "$cand"; then TOOLCHAIN="$cand"; break; fi
done
if [ -z "$TOOLCHAIN" ]; then
  echo "✗ 没有找到能编译 gegl 头文件的编译器（试过: ${CANDIDATES[*]}）" >&2
  echo "  提示: 用 CC=/c/msys64/mingw64/bin/gcc ./build.sh 指定，或装 MSYS2 mingw-w64-gcc" >&2
  exit 1
fi
echo "· 编译器 $TOOLCHAIN ($("$TOOLCHAIN" -dumpversion))"

# ---------- 2. 按平台决定后缀 ----------
# macOS 必须是 .dylib：GEGL 0.4.60+ 的模块扫描（geglmoduledb.c）在 __APPLE__ 下
# 只认 *.dylib，后缀不符会静默跳过、一个 warning 都不打；GLib 的 G_MODULE_SUFFIX
# 已被 GEGL 弃用（Linux 上仍是 so）。
case "$(uname -s)" in
  MINGW*|MSYS*|CYGWIN*) EXT=dll
      # MinGW 默认往 PE 头里写链接时刻，源码一个字没改、重编一次 dist/ 里
      # 几十个 dll 就全变成 modified。--no-insert-timestamp 只有 PE 链接器认。
      SHARED="-shared -Wl,--no-insert-timestamp" ;;
  Darwin)               EXT=dylib
      # macOS 的 ld 不认 --no-insert-timestamp（整批算子会全 FAIL）；GEGL 的
      # 符号留给载入时解析，不能在这里静态绑定。
      SHARED="-dynamiclib -undefined dynamic_lookup" ;;
  *)                    EXT=so
      SHARED="-shared" ;;
esac

mkdir -p "$OUT"
echo "· gegl-0.4 $(pkg-config --modversion gegl-0.4) / 输出 $OUT/*.$EXT"

# ---------- 3. 逐个编译 ops/<name>/<name>.c ----------
fail=0; total=0
for c in "$ROOT"/ops/*/*.c; do
  dir="$(dirname "$c")"; name="$(basename "$c" .c)"
  # 目录里有 .disabled 标记 = 源码保留但不编译（删掉标记即恢复）
  if [ -f "$dir/.disabled" ]; then
    if grep -qi "DEPRECATED" "$dir/.disabled" 2>/dev/null; then
      printf '  SKIP %-26s （已废弃，见 ops/%s/.disabled）\n' "${dir##*/}" "${dir##*/}"
    else
      printf '  SKIP %-26s （临时停用，见 ops/%s/.disabled）\n' "${dir##*/}" "${dir##*/}"
    fi
    continue
  fi
  total=$((total+1))
  # 只有变形两兄弟编 GTK 拦截段（common/lb_op_watch.h）
  extra_cflags=""; extra_libs=""
  case "$name" in
    puppet-warp|mesh-warp)
      extra_cflags="$WATCH_DEF $CFLAGS_WATCH"
      extra_libs="$LIBS_WATCH"
      ;;
  esac
  # -I<算子目录>  ：让 gegl-op.h 通过 GEGL_OP_C_SOURCE 自包含该 .c
  # -I<common>    ：共用 config.h
  # $SHARED       ：按平台展开成 -shared / -dynamiclib，见上面第 2 段
  if eval "$TOOLCHAIN" $SHARED -O2 -fPIC -Wall \
        -I"$dir" -I"$ROOT/common" $extra_cflags \
        "$c" "$ROOT/common/i18n.c" $CFLAGS_GEGL $LIBS_GEGL $extra_libs \
        -lm $LIBS_I18N \
        -o "$OUT/$name.$EXT" 2>"$OUT/.build-$name.log"; then
    printf '  OK   %-26s -> build/%s.%s\n' "${dir##*/}" "$name" "$EXT"
    rm -f "$OUT/.build-$name.log"
    # .discouraged = 照常编译发布，只是文档标「不推荐使用」（性能原因）
    if [ -f "$dir/.discouraged" ]; then
      printf '       NOTE %-26s 不推荐使用（性能），见 ops/%s/.discouraged\n' \
        "${dir##*/}" "${dir##*/}"
    fi
  else
    printf '  FAIL %-26s （详见 build/.build-%s.log）\n' "${dir##*/}" "$name"
    fail=$((fail+1))
  fi
done

echo "· 共 $total 个算子，失败 $fail 个"
[ "$fail" -eq 0 ] || exit 1

# ---------- 4. 双输入测试 runner（工具，不是算子） ----------
# gegl 命令行只支持单输入，两个 input+aux 的算子需要自己建图才能测
if [ -f "$ROOT/tools/auxrun.c" ]; then
  if eval "$TOOLCHAIN" -O2 -Wall -I"$ROOT/common" \
        "$ROOT/tools/auxrun.c" $CFLAGS_GEGL $LIBS_GEGL -lm \
        -o "$OUT/auxrun$([ "$EXT" = dll ] && echo .exe)" 2>"$OUT/.build-auxrun.log"; then
    printf '  OK   %-26s -> build/auxrun\n' "tools/auxrun"
    rm -f "$OUT/.build-auxrun.log"
  else
    printf '  WARN %-26s 编译失败（不影响算子，见 build/.build-auxrun.log）\n' "tools/auxrun"
  fi
fi

# ---------- 5. Python 插件的 C 加速内核 ----------
# plugin/blend 的像素内核与 GEGL 算子共用 common/blend.h；编译失败时插件
# 自动退化为纯 Python（结果一致，只是慢）
if [ -f "$ROOT/tools/blend_core.c" ] && [ -d "$ROOT/plugin/blend" ] \
   && [ ! -f "$ROOT/plugin/blend/.disabled" ]; then
  if eval "$TOOLCHAIN" $SHARED -O2 -Wall -I"$ROOT/common" \
        "$ROOT/tools/blend_core.c" $CFLAGS_GEGL $LIBS_GEGL -lm \
        -o "$ROOT/plugin/blend/blend_core.$EXT" 2>"$OUT/.build-blend_core.log"; then
    printf '  OK   %-26s -> plugin/blend/blend_core.%s\n' "blend_core" "$EXT"
    rm -f "$OUT/.build-blend_core.log"
  else
    printf '  WARN %-26s 编译失败，Python 插件将用纯 Python 内核\n' "blend_core"
  fi
fi
