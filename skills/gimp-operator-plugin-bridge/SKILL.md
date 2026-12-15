---
name: gimp-operator-plugin-bridge
description: Pair a GEGL operator with a GIMP 3 Python dialog plug-in and keep them in sync through the DrawableFilter property table. Use when writing or debugging a GIMP 3 plug-in that drives a custom GEGL op (lb:* style), when a dialog reopens with default values, a parameter silently has no effect, the preview differs from the applied result, a second filter gets stacked, double-clicking the filter does not reopen the custom UI, or a filter appended to a mask does nothing. Triggers - DrawableFilter.new, get_config, set_property, get_operation_name, find_filter, load_state, value_range, Gegl.Color.new, get_rgba_with_space, edit-filter, TARGETS, append_filter, GEGL_PROPERTIES.
agent_created: true
---

# GIMP 3 算子 ↔ 插件通信（DrawableFilter 属性契约）

## 何时使用

- 给一个 C 写的 GEGL 算子配 GIMP 3 的 Python 对话框插件（本项目 `ops/` + `plugin/` 结构）。
- 排查以下任一症状：
  - 重开对话框参数退回默认 / 点应用覆盖用户调好的值
  - 参数设了没反应（静默）
  - 预览颜色对，落到画布颜色错
  - 点两次确定在同一图层叠出两条滤镜
  - GIMP 里双击滤镜列表那一条，打开的是通用属性框而不是自定义对话框
  - 往蒙版挂滤镜 API 不报错但画面不变

## 核心模型

C 算子（GEGL op）与 Python 插件是**两个进程、两套东西**，互不可见：

- 算子只声明属性（`#ifdef GEGL_PROPERTIES` 里的 `property_*`、`value_range`）并按属性算像素。
- 插件画对话框、管图层与撤销，但不能 `#include` 算子。
- 唯一桥梁是 `Gimp.DrawableFilter`：挂在图层上的活滤镜，记「算子名 + 属性值」，随 XCF 存盘。
- 四条通道：**写**（插件 → config → 算子）、**读**（算子/config → 插件）、**插件 → 插件**（`edit-filter` 查表换过程名重开）、**旁路**（`Gegl.Node` 烘焙预览、临时副本层、蒙版）。

## 写：插件 → 算子

```python
filt = find_filter(drawable, OP)          # 先找，有就改同一条
fresh = filt is None
if fresh:
    filt = Gimp.DrawableFilter.new(drawable, OP, label)
cfg = filt.get_config()
for k, v in props.items():
    _put(cfg, k, v)                       # 按 pspec value_type 转换后再设
filt.update()
if fresh:
    drawable.append_filter(filt)
```

硬规则：

1. **同一算子只留一条**：`find_filter`（遍历 `drawable.get_filters()` 比 `get_operation_name()`）复用，别叠第二条。
2. **按 pspec 转类型**：`spec = cfg.find_property(key)`，`spec.value_type` 是 `TYPE_STRING/BOOLEAN/DOUBLE/FLOAT/INT/...` 就转；int 属性给 `40.0` 会被判非法。
3. **超 `value_range` 是整条丢弃，不是钳位**（radius 给 120 而上限 100 → 算子用默认值）。设值前核对算子的 `value_range`。
4. **颜色必须 `Gegl.Color.new(val)`**：直接 `set_property('...', '#RRGGBB')` 静默失败。`'rgb(...)'` 是线性坐标，`'#RRGGBB'` 是 sRGB 编码，别混。
5. `filt.update()` 再 `append_filter`；新建才 append。

## 读：算子 → 插件

```python
filt = find_filter(drawable, OP)
st = state_from_args(filt.get_config()) if filt else None
```

硬规则：

1. **过程参数名 ≠ 算子属性名**。PDB 过程参数（如 `color`、`density`）与滤镜属性（如 `overlay-color`、`opacity` 0–1）可以完全不同；读回一律用**算子属性名**，并逐字段兜底（先试过程名，失败试属性名，单位换算回去）。
2. **跨进程代理缓存**：插件改完参数，渲染已变但同进程里旧的 `filt.get_config()` 仍读旧值。验证写入用 `image.duplicate()` 拿全新对象再读。
3. 颜色读回用 `get_rgba_with_space()`（sRGB 编码值）；`get_rgba()` 是线性，×255 会暗一档。

## 重开契约：`load_state`

交互重开（菜单再点一次，或「以插件界面编辑」）必须：

```python
st = state_from_args(config)
if run_mode == Gimp.RunMode.INTERACTIVE:
    st = load_state(drawable) or st
    ok, st = show_dialog(procedure, image, drawable, st)
```

- 只在 `INTERACTIVE` 时用读回值；脚本非交互调用仍以显式传入参数为准。
- 重开必须**改在同一条滤镜上**（`find_filter` 复用）。
- 插件要进入 `edit_targets.TARGETS`（算子名 → 插件过程名），前提是满足上两条；生成类/一次性工具不入表。
- `edit-filter` 自检清单与「连跑两遍只剩一条」清单都要包含新插件。

## 旁路：预览与蒙版

- **预览 / 蒙版烘焙**：`Gegl.Node` 搭图 `gegl:buffer-source → 算子 → blit_buffer`，不经过 `DrawableFilter`。
- **主画布实时**：在原图层上方插临时副本层，只给副本挂滤镜，拖滑块改副本，关窗删除。
- **蒙版 / 通道**：GIMP 3 里 `append_filter` 不报错但 `get_filters()` 为空、渲染不变 → 直接 `bake` 写像素，靠撤销兜底。
- 预览与落地必须共用同一个 `props_of(state)`，否则预览 A 落地 B。

## 验收

- 纯 Python 断言测 `state_from_args/props_of/load_state` 的可序列化逻辑。
- GIMP batch（`python-fu-eval`）测接线：读回、连跑两遍只剩一条、改参数写进同一条（用 `image.duplicate()` 读）。
- **改源码后必须 `./install-plugin.sh` 并完全重启 GIMP**；PDB 驱动的检查脚本跑的是已安装版本，不先装会读到旧结果。
- 语句收尾写成 `N/M 通过` 格式，方便跑批脚本统计。

## 详细参考

- `references/pitfalls.md` — 症状→根因→修法速查表、可直接复制的 `_put` 转换片段、回归断言清单与踩坑案例。
