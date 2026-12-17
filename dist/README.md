# 直接下载（不用编译）

这里放的是**已经编译好的 GEGL 模块**，下载后扔进 GEGL 插件目录就能用，不需要装
GCC、MSYS2、meson 那一套。内容与当前分支的源码同步（`tools/make_dist.py` 生成）。

想要一次性拿齐（78 个 `.dll` 打成一个包、附安装说明）：
[`docs/download/gegl-color-ops-windows-x64.zip`](../docs/download/)（约 3.2 MB，
由 `python tools/site_build.py` 顺带打包）。三个平台打在一起的整包是
[`gegl-color-ops-all-in-one.zip`](../docs/download/)（5.6 MB）。在线说明页：
<https://superMrwang-dev.github.io/gegl-color-ops/>。

## 选哪个目录

| 系统 | 下载 | 放到 |
|---|---|---|
| Windows x64 | [`windows-x64/`](windows-x64) 里的 78 个 `.dll` | `%LOCALAPPDATA%\gegl-0.4\plug-ins` |
| Linux x86_64 | [`linux-x64/`](linux-x64) 里的 75 个 `.so` | `~/.local/share/gegl-0.4/plug-ins` |
| macOS arm64 | [`macos-arm64/`](macos-arm64) 里的 75 个 `.dylib` | `~/Library/Application Support/gegl-0.4/plug-ins` |

> **三端产物同源**：Windows 由本机 MSYS2 交叉编译，Linux 与 macOS 由 GitHub Actions
> 的 `ubuntu-latest` / `macos-15` 编出后取回（`tools/fetch_ci.py`），模块名与
> `manifest.csv` 一一对应。Windows 已到 78 个（2026-12-17 加入 `hsb-curves` / `hsi-curves` / `hsy-curves`），
> Linux 与 macOS 的这三个模块等 CI 编出后由 `tools/fetch_ci.py` 补齐（当前 75 个）。
>
> 2026-11-19 之前的 Linux / macOS 快照停在 47 个，缺的是那之后新增的锐化 / 杂色 /
> 置换 / 观察层（`component-observe`）/ HSY 那一批；Windows 更早的包只有 43 个。
> 三个目录现在是同一次源码编出来的，不存在「某个平台少几个」的情况。

- GIMP Flatpak（Linux）：放进 `~/.var/app/org.gimp.GIMP/data/gegl-0.4/plug-ins`

## macOS 怎么拿

两条路，产物同源：

1. **[`macos-arm64/`](macos-arm64)**（推荐）——直接点开下载，跟另外两个平台一样。
   这 75 个 `.dylib` 由 GitHub Actions 的 `macos-15` 跑 `build.sh` 编出，
   `tools/fetch_ci.py` 取回后提交进 main。
2. **GitHub Actions artifact**——每次 push 都会在 `macos-15` 上构建一份
   （名字 `macos-arm64`，90 天过期，要登录才能下）。想拿还没合并进 main 的最新
   构建时用它。

装了 Homebrew GIMP 的用户把这些 `.dylib` 放到
`~/Library/Application Support/gegl-0.4/plug-ins` 即可。

> **也可以在 Mac 上自己编**：`brew install gegl` 后跑 `./tools/dist_mac.sh`，
> 它会 `build.sh` → `make_dist` → 只提交本平台 → 推 `dist/mac` 分支。二进制冲突
> 没法 merge，所以那条分支整份选一边；开发机取用
> `git merge origin/dist/mac --no-ff`。

注意：**macOS 上 GEGL 0.4.60+ 只加载 `.dylib`**（GEGL 自己的模块扫描写死了
平台后缀，`.so` 会被静默跳过；Linux 上仍是 `.so`）。build.sh 按平台输出正确
后缀；CI 里同样跑加载 + 恒等渲染验证，绿灯才算数。

放完**重启 GIMP**，滤镜出现在「SuperMrWang」下的
Tone / Color / Blend / Mask 四个分组里。

## 可以只下一个

每个 `.dll` / `.so` / `.dylib` 都是独立算子，只想要某个滤镜就只下那一个文件。

## 每个文件对应哪个滤镜

见 [`manifest.csv`](manifest.csv)：`platform, file, op_id, title, bytes, sha256`。
`op_id` 就是 GEGL 里的名字（例如 `lb:hue-saturation`），出问题时可以直接查：

```bash
gegl --info lb:hue-saturation
```

## 构建环境（挑包前先看一眼）

| 包 | 编译环境 | 适用 |
|---|---|---|
| `windows-x64` | MSYS2 mingw-w64 gcc 13，GEGL 0.4.72 头文件 | 64 位 GIMP 3（GEGL 0.4.x） |
| `linux-x64` | Ubuntu 24.04，gcc 13，GEGL 0.4.48 | x86_64，**glibc ≥ 2.39**（Ubuntu 24.04+、Fedora 40+、Debian 13、Arch）；更老的发行版请自己编译 |
| `macos-arm64` | GitHub Actions macos-15，clang，Homebrew GEGL | Apple Silicon（M1/M2/M3/M4），装了 Homebrew GIMP 或带 GEGL 的应用 |

两点实话说在前面：

1. Linux 包是在 Ubuntu 24.04 上编的，因为它链的是较新的 glibc，Ubuntu 22.04 之类
   老系统会报 `GLIBC_2.39 not found`。要兼容更老的发行版，用 CI 或自己的机器编一次。
2. Linux 包**没有在 GIMP 图形界面里逐个点过**，但 CI 每次构建都会跑
   `tools/check-linux.sh`：按源码目录（跳过 `.disabled`）逐个把算子建出来跑恒等渲染，
   全绿才留下 artifact。GIMP 里看不到时，先用上面的 `gegl --info` 确认算子是否被加载。

## 校验完整性

```bash
cd dist && sha256sum -c SHA256SUMS.txt
```

Windows 没有 `sha256sum`，用 PowerShell 比对 `manifest.csv`：

```powershell
Get-FileHash dist/windows-x64/hue-saturation.dll -Algorithm SHA256
```

## 升级 / 卸载

- **装新版前先删旧文件**。`exposure` 已改名为 `lb-exposure`（Linux 下原名会和 GEGL
  内置 `exposure` 的 GType 撞车，导致算子静默不加载），所以旧的 `exposure.dll` /
  `exposure.so` 必须删掉，否则同一个 `lb:exposure` 会被注册两次。
- 卸载 = 把放进去的这些文件删掉，GIMP 重启后菜单里就没了。
- 回退到旧版本：直接拿上一个 commit 里的 `dist/` 覆盖。
