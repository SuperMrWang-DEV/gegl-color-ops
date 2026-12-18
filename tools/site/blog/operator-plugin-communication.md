---
title: 算子不会说话：GIMP 3 里插件和算子是怎么通话的
date: 2026-12-15
lede: 一边是 C 写的 GEGL 算子，一边是 Python 写的 GIMP 插件，各跑各的进程，谁也不认识谁。它们之间只有一条线——图层上那条滤镜的属性表。这条线上的每一条规矩，我们几乎都是踩过一次才写下来的。
tags: 架构, GEGL, GIMP 3, DrawableFilter
cover: assets/blog/operator-plugin-communication/hsl-bands.png
---

我们这个仓库里，每个算子都配了一个自己的对话框插件：`ops/` 下七十多个 C 算子，`plugin/` 下六十多个 Python 插件。常有人问界面是怎么「调」算子的——答案有点反直觉：**它不调**。两边从不见面，只在一张属性表上交换数字。

这篇把这条线完整拆一遍：插件怎么写，算子怎么算，参数怎么读回来，滤镜列表里双击为什么打不开我们的对话框，以及预览和蒙版为什么要走另一条路。

## 一、先认清：这是两套东西

**算子**在 `ops/<名字>/<名字>.c`，是 GEGL 算子，只做两件事：声明属性，按属性算像素。它对外暴露的全部「接口」就是 `#ifdef GEGL_PROPERTIES` 里那几行：

```c
property_int (radius, _("Radius"), 3)
    value_range (1, 100)
    ui_range (1, 30)

property_enum (mode, _("Mode"), LbMmMode, lb_mm_mode, MM_MODE_MAXIMUM)
```

属性名、类型、默认值、范围，就这些。算子不知道有没有人给它画对话框，也不知道自己挂在哪个图层上。

**插件**在 `plugin/<名字>/<名字>.py`，是 GIMP 插件，独立进程。它画界面、管图层和撤销、听滑块——但它不能 `#include` 算子，也碰不到算子的内存。

两端唯一的桥是 `Gimp.DrawableFilter`：一条挂在图层上的非破坏滤镜，记着「用哪个算子 + 每个属性是什么值」，跟 XCF 一起存盘。插件能做的只是给这条滤镜的配置写属性、让 GIMP 重算。

顺带说一句：算子里写了 `gimp:menu-path`，GIMP 会拿 pspec 自动拼一个通用属性框塞进菜单。那个框能改参数，但**没有按钮、没有预设、没有直方图**，因为 GEGL 没有「按钮」这种属性。所以自定义界面只能归插件，而且要另想办法进得去（见第四节）。

```mermaid
flowchart LR
  UI["插件对话框<br/>(Python 进程)"] -->|set_property| CFG["DrawableFilter config<br/>(GObject 属性表)"]
  CFG -->|"filt.update() / append_filter"| OP["lb:* 算子<br/>(GEGL C 算子)"]
  OP -->|"get_property / get_filters"| UI
  CFG -.->|存盘| XCF[("XCF 滤镜栈")]
  XCF -.->|重开读回| UI
  EF["edit-filter<br/>以插件界面编辑"] -->|查 TARGETS 换过程名| UI
```

## 二、通道 1：插件写，算子算

一次落地一共四步：

```python
filt = Gimp.DrawableFilter.new(drawable, OP, _("Black & White"))
cfg = filt.get_config()
cfg.set_property('red', 40)
filt.update()            # 让 GIMP 重算这条滤镜
drawable.append_filter(filt)   # 最后才挂到图层上
```

`new` 只是造了一条还没挂上去的滤镜；`set_property` 改的是它的 config；`update()` 通知依赖它的显示刷新；`append_filter` 之后图层面板里才看得见。

看起来简单，但写下去才发现这个「写」的通道有四个坑。

![HSL 八段色相对话框](../assets/blog/operator-plugin-communication/hsl-bands.png "我们的一支套壳对话框（HSL 八段色相）：滑块只改 `DrawableFilter` 的 config，像素由 `lb:hsl-bands` 自己算；实时预览走原图上方的一条临时副本层")

**1. 类型很挑剔。** GEGL 的 config 不认 Python 的将就：半径属性是 int，给 `40.0` 会被判非法。所以我们不直接交值，先 `find_property(key)` 问 pspec 要 `value_type`，再按 double / float / int / bool / string 转一遍（`live_canvas._put`）。

**2. 越界是整条丢弃，不是钳位。** `value_range (1, 100)` 的半径给了 120，GEGL 不会帮你夹到 100——它把这一个属性**整个丢掉**，算子拿到的是默认值。表现就是「参数好像没生效」，实际上连门都没进。调「设了没反应」时，先拿两组都在范围内的值对比输出，确认是不是范围的问题。

**3. 颜色不能直接给字符串。** `cfg.set_property('tint-color', '#FF0000')` 是**静默失败**，不抛错，属性还是默认色。得先 `Gegl.Color.new('#FF0000')`。而且 `Gegl.Color` 里 `rgb(...)` 是线性坐标、`#RRGGBB` 是 sRGB 编码值，两者不能混着写。图层样式「预览是红的、落到画布上是黄的」这个 bug 修了好几天，根因就是这句静默失败。

**4. 同一个算子只能有一条。** 先 `find_filter` 找，有就改，没有才 `new`。叠两条会把效果算两遍；更糟的是重开对话框时打开的是哪一条、改了哪一条都说不清。

## 三、通道 2：算子 → 插件，把参数读回来

「重开对话框还能接着改」靠的也是同一张 config：

```python
filt = LC.find_filter(drawable, OP)   # 扫 drawable.get_filters() 找 get_operation_name()
st = state_from_args(filt.get_config()) if filt else None
```

`find_filter` 就是遍历 `drawable.get_filters()`，比对 `get_operation_name()`。拿到滤镜后 `get_config()` 的每个属性都能读。

这条「读」的通道同样有三个坑，而且比写的更隐蔽。

**1. 过程参数名 ≠ 算子属性名。** 插件在 PDB 里注册的过程有自己的一份参数表，比如照片滤镜是 `color`、`density`、`preset`；而滤镜里的算子属性叫 `overlay-color`、`opacity`（0–1）。写脚本时传的是过程参数，**读回时必须用属性名**。我们的 `state_from_args` 一开始按过程参数名去 `get_property`，结果重开就退回默认——名字不存在，异常被兜住，默默用了默认值。修法是逐字段兜底：先试过程参数名，失败再试属性名，`opacity × 100` 反算回 `density`。

**2. 跨进程的代理缓存。** 插件改完参数，画面已经变了，但同一个进程里早先拿到的 `filt.get_config()` 还是旧值——渲染走了新值，对象属性没同步。验证「改后的值到底写进滤镜没有」，唯一诚实的办法是 `image.duplicate()` 拿一份全新对象再读。

**3. 颜色读回要用对方法。** `get_rgba()` 给的是线性值，直接乘 255 转回十六进制会暗一档；要拿 sRGB 编码值，得用 `get_rgba_with_space()`。

## 四、通道 3：插件 → 插件，「以插件界面编辑」

GIMP 里双击滤镜列表的一条滤镜，走的是 GIMP 内部的通用流程：`gimp_gegl_procedure_new` 创建一个过程，界面由 `gimp_operation_config_get_type()` 按算子 pspec 现场拼——**自定义 UI 只认 GIMP 内部注册过的算子**，第三方没有注册口子。也就是说，GIMP 不会替我们把用户送回自己的对话框；这件事得我们自己补。

`plugin/edit-filter` 的做法：扫描当前图层滤镜栈里 `lb:` 前缀的算子 → 查 `edit_targets.TARGETS`（算子名 → 插件过程名）→ 调 PDB 把对应的插件过程再跑一遍。参数一个都不用传——那个插件自己会用 `find_filter + load_state` 把同一条滤镜读回来。

这里有一条**收录契约**，是踩过才敢写死的：能进 TARGETS 的插件，必须满足「重开时读得回图层上那条滤镜，并且改在同一条上」。否则重开时会叠出第二条、或者拿默认值把用户调好的参数抹掉，比不提供入口更糟。生成类、一次性工具（通道转选区、色彩范围、AI 那些）没有这条回读路径，就不入表；入口会直说这个滤镜还不能回读。

前几天查出来的色阶家族和最大/最小值就栽在这条上：八支色阶缺 `load_state`，重开对话框显示默认值、一点应用就覆盖；最大/最小值连映射表都没进，再点一次会叠第二条。补完之后，自检里最值钱的两条是「连跑两遍只剩一条」和「改完参数还是同一条」。

## 五、通道 4：不入栈的旁路——预览和蒙版

不是所有事都该往滤镜栈里写。对话框实时预览不能污染原图层，蒙版又根本没有滤镜栈：

- **预览 / 蒙版烘焙**：`_shared/op_preview.py` 用 `Gegl.Node` 自己搭一张图——`gegl:buffer-source → 算子 → node.blit_buffer`——直接把结果算进缓冲。这条路不经过 `DrawableFilter`，和滤镜栈无关。
- **主画布实时**：`live_canvas` 在原图层上方插一条临时副本层，只给副本挂滤镜，拖滑块只改副本，关窗删掉。
- **蒙版 / 通道**：GIMP 3 里往蒙版上 `append_filter` 不报错，但 `get_filters()` 永远为空、渲染也不受影响（3.2.8 实测）。所以蒙版直接走上面的 `bake` 写像素，靠撤销兜底。

这条旁路有一条纪律：预览和落地必须用**同一份** `props_of(state)`。否则对话框里看到的是 A，点确定落下去的是 B——图层样式颜色那个 bug，另一个原因就在这。

![色彩均衡器对话框](../assets/blog/operator-plugin-communication/color-equalizer.png "色彩均衡器对话框：三条长条 × 8 节点，拖节点时只改临时副本层上的滤镜，点应用才挂成原图层的活滤镜，重开还能读回")

## 六、一条滤镜的完整生命周期

把四条通道串起来看，同一个对话框会经历这么一圈：

1. 选中图层 → 菜单点开插件（`INTERACTIVE`）或从「以插件界面编辑」进来；
2. `find_filter` + `load_state` 读回旧参数；没有旧滤镜就用默认值；
3. 拖动控件 → 临时副本层 / `Gegl.Node` 实时预览；
4. 点确定 → 有旧滤镜改同一条，没有才 `DrawableFilter.new`；
5. `cfg.set_property` 逐项写 → `filt.update()` → `append_filter`；
6. 存盘：算子名和属性表跟着 XCF 进滤镜栈；
7. 下次双击 → `edit-filter` 查表 → 回到第 1 步。

## 七、踩过的坑，压缩成一张表

| 现象 | 真实原因 | 规矩 |
|---|---|---|
| 重开对话框退回默认 | 按过程参数名读滤镜属性，名字不存在 | 读回用算子属性名；逐字段兜底 |
| 预览红、落地黄 | 颜色给了 `#RRGGBB` 字符串，静默失败 | 先 `Gegl.Color.new(...)` |
| 参数设了没反应 | 超出 `value_range`，整条属性被丢弃 | 先看 pspec 的 range 再设 |
| 点确定叠出第二条 | 没 `find_filter` 复用 | 同一算子永远只改同一条 |
| 测试读完还是旧值 | 跨进程代理缓存 | `image.duplicate()` 读真值 |
| 蒙版上挂滤镜无效 | 蒙版没有滤镜栈 | `bake` 写像素 + 撤销兜底 |
| 双击滤镜打不开自定义框 | GIMP 只给 pspec 通用框 | 自己扫栈 + 映射表跳到插件 |

## 八、自检

这套约定没有写在任何文档里，全靠回归脚本钉住：

- `tools/check_edit_filter.py` —— 27 项：映射表、每个目标过程在 PDB 里存在、连跑两遍只剩一条；
- `tools/check_levels_dialog.py` —— 62 条：对话框状态读写与读回；
- `tools/check_levels_family.py` —— 186 条：八支色阶各自读回一致；
- `tools/check_max_min_plugin.py` —— 16 项：读回、不叠第二条、改参数写回同一条；
- `tools/check_layer_style_gimp.py` —— 61 项：十个效果端到端。

这些东西坏了不会有人提醒你——插件照样打开，画面照样变，只是参数悄悄回退或者叠了一层。能让它当场变红的，只有这些脚本。

说到底，算子不知道插件存在，插件也碰不到算子的内存；能约束两边的只有那张属性表。把每一个属性名、类型、范围都写对，就是「通信」的全部。

## 九、它现在也是一个 skill

上面这些规矩，写进文档和博客是给人看的；但下次改代码时真正需要它们的是模型。所以我们把它们做成了一份 [WorkBuddy](https://www.workbuddy.cn/) skill：`gimp-operator-plugin-bridge`。

- `SKILL.md` —— 四条通道的硬规则与代码骨架（写、读、重开契约、旁路、验收）；
- `references/pitfalls.md` —— 症状 → 根因 → 修法对照表，能直接复制的 `_put` / `load_state` / `apply_state` 片段，以及「新增一对算子+插件」的七步检查清单。

下载：[gimp-operator-plugin-bridge-skill.zip](../download/gimp-operator-plugin-bridge-skill.zip)

安装：解压出 `gimp-operator-plugin-bridge/` 整个目录，放进 `~/.workbuddy/skills/`（Windows 是 `C:\Users\<你>\.workbuddy\skills\`），重启客户端即可用。之后再碰到「给这个算子配个对话框」「重开参数丢了」「接进以插件界面编辑」这类事，它会把这份契约直接带进上下文。
