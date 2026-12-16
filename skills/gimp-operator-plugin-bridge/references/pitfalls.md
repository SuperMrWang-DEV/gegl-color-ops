# 速查与案例 / Pitfalls and worked examples

## 症状 → 根因 → 修法

| 症状 | 真实原因 | 修法 |
|---|---|---|
| 重开对话框显示默认值，点应用把用户参数覆盖 | 用 PDB 过程参数名去 `get_property`，属性不存在，异常被吞 | 读回一律用算子属性名；`state_from_args` 逐字段兜底、单位换算 |
| 预览颜色对，落地颜色错 / 一直是默认色 | `cfg.set_property(key, '#RRGGBB')` 静默失败（DrawableFilter config 与 Gegl.Node 都不解析字符串） | `Gegl.Color.new(val)` 后再设；区分 `'rgb(...)'` 线性与 `'#RRGGBB'` sRGB |
| 参数设了没反应 | 超出 `value_range` → 整条属性被丢弃，回默认值（不是钳位） | 设前查 pspec 的 `value_range`；用两组范围内的值对比输出定位 |
| 连点两次确定叠出第二条滤镜 / 效果算两遍 | 没 `find_filter` 复用 | 先找同算子滤镜，有就 `get_config` 改同一条，没有才 `new` |
| 测试读完仍是旧值（画面已变） | 跨进程代理缓存，旧 `filt.get_config()` 过期 | `image.duplicate()` 拿全新对象再读 |
| GIMP 双击滤镜打开通用框 | GIMP 只按 pspec 拼 `gimp_operation_config`，第三方无注册口子 | `edit-filter` 扫图层滤镜栈，查 `TARGETS` 映射过程名，调 PDB 重开插件 |
| 蒙版上 `append_filter` 不报错但无效 | GIMP 3 蒙版/通道没有滤镜栈（3.2.8 实测 `get_filters()` 恒空） | `op_preview.bake` 用 `Gegl.Node` 直接算像素 + undo |
| `check_edit_filter.py` 改完源码仍全绿 | 它通过 PDB 调已安装插件，不是源码 | 先 `./install-plugin.sh`，完全重启 GIMP，再跑 |

## 按 pspec 落值（可直接复制）

```python
_FLOATS = (GObject.TYPE_DOUBLE, GObject.TYPE_FLOAT)
_INTS = (GObject.TYPE_INT, GObject.TYPE_INT64, GObject.TYPE_LONG)

def _put(cfg, key, val):
    spec = cfg.find_property(key)
    if spec is None:
        cfg.set_property(key, val)
        return
    vt = spec.value_type
    if vt == GObject.TYPE_STRING:
        cfg.set_property(key, str(val))
    elif vt == GObject.TYPE_BOOLEAN:
        cfg.set_property(key, bool(val))
    elif vt in _FLOATS:
        cfg.set_property(key, float(val))
    elif vt in _INTS:
        cfg.set_property(key, int(round(float(val))))
    elif vt == Gegl.Color.__gtype__ and isinstance(val, str):
        cfg.set_property(key, Gegl.Color.new(val))
    else:
        try:
            cfg.set_property(key, val)
        except Exception:
            pass
```

（`cfg.get_property` 读枚举返回字符串 nick，如 `'maximum'`、`'square'`。）

## 读回函数模板

```python
def find_filter(drawable, op):
    try:
        for filt in drawable.get_filters():
            if filt.get_operation_name() == op:
                return filt
    except Exception:
        pass
    return None

def load_state(drawable, op):
    filt = find_filter(drawable, op)
    if filt is None:
        return None
    try:
        return state_from_args(filt.get_config())
    except Exception:
        return None
```

## 落值/预览共用

```python
def apply_state(image, drawable, st):
    props = props_of(st)                 # 预览与落地共用同一份
    is_layer = isinstance(drawable, Gimp.Layer)
    image.undo_group_start()
    try:
        if is_layer:
            filt = find_filter(drawable, OP)
            fresh = filt is None
            if fresh:
                filt = Gimp.DrawableFilter.new(drawable, OP, _("Name"))
            cfg = filt.get_config()
            for k, v in props.items():
                _put(cfg, k, v)
            filt.update()
            if fresh:
                drawable.append_filter(filt)
        else:
            OPV.bake(drawable, OP, props)   # 蒙版/通道：Gegl.Node 烘焙
    finally:
        image.undo_group_end()
    Gimp.displays_flush()
```

`Gegl.Node` 预览/烘焙最小图：

```python
root = Gegl.Node.new()
node_src = root.create_child("gegl:buffer-source")
node_src.set_property("buffer", src)
node = root.create_child(op)
for k, v in props.items():
    node.set_property(k, v)
node_src.connect_to("output", node, "input")
node.blit_buffer(out, rect, 0.0, Gegl.AbyssPolicy.NONE)
```

## 真实案例

- **照片滤镜重开退回默认**：过程参数 `color`/`density`，算子属性 `overlay-color`/`opacity`（0–1）。`state_from_args` 按过程名读全失败 → 回落默认。修法：逐字段兜底 + `opacity * 100` 反算 density。
- **图层样式颜色从未生效**：`#RRGGBB` 直接交给 config 静默失败，预览走另一条路径是红的，落地是黄的。修法：`_put_prop` 加 `Gegl.Color` 分支。
- **色阶八支缺 `load_state`**：重开对话框显示默认值，一点应用覆盖用户参数。修法：`levels.py` 与 `_shared/levels_ui.py` 补 `load_state`，只在 INTERACTIVE 模式接入。
- **max-min 漏进 TARGETS**：有对话框、挂滤镜，但无 `find_filter/load_state`，再点一次叠第二条，双击也打不开。修法：补 `load_state`、复用之、`TARGETS` 加 `'lb:max-min': 'lb-plugin-max-min'`。
- **重开木偶/网格变形带着上一张图的钉子/网格**：GIMP 3 会把每次交互运行的参数存进 `%APPDATA%/GIMP/3.2/plug-in-settings/GimpProcedureConfigRun-<proc>.last`，而 `Gimp.Procedure.create_config()` 会把它填回来当默认值。钉子/网格串是图层像素坐标，换张图就是错位的旧几何。修法：INTERACTIVE 且 `load_filter_state()` 为 `None` 时显式 `config.set_property('pins'/'mesh', '')`；模式/半径/输出这类全局偏好可以留。
- **跨进程改滤镜后读回是旧值**：`Gimp.DrawableFilter.get_config()` 在**每个进程里首读即缓存**（libgimp 源码 `if (filter->config) return filter->config;`），python-eval 进程里读到的永远是第一次读时的快照；另一个插件进程 `filt.update()` 之后它不会变。验证是否真的写进 core 要改用渲染结果（`layer.copy()` → `merge_filters()` → 比像素/哈希）或存 XCF 到新进程读。别把缓存的旧值当「更新失败」。

## 从 fx 列表再次编辑（hexsian 的 filter-dialog watcher 方案）

GIMP 3 里点图层 fx 列表的滤镜（或在 GEGL 菜单点算子那条）走的是
`gimp_gegl_procedure_new()`，界面按算子 pspec 现场拼，**不会**调用插件的自定义
对话框；`edit-filter`（「以插件界面编辑…」）只是绕路，不是用户自然点的那条。
要让 fx 直接拉起自己的编辑器，照 hexsian/puppet-warp-gimp 的做法接一条常驻链路：

1. **C 侧（算子 DLL 在 GIMP 主进程里）**：`common/lb_op_watch.h`。在算子
   `gegl_op_class_init` 里 `lb_op_watch_schedule(...)` 延后 1 s（等 GTK 初始化）
   装 `GtkWidget::map` 的 emission hook；标题命中通用框（"Puppet warp" / "Mesh warp"）
   就把框设透明、写 trigger 文件（第一行 `1`，第二行父窗口标题，含
   `<图像名>-<图像 id>.<n>`），等 Python 回 ack 后再 `gtk_dialog_response(CANCEL)`。
   不轮询；Linux 链接要 `-Wl,-z,nodelete`，Windows 在 start 里
   `GetModuleHandleExA(PIN|FROM_ADDRESS)` 把 DLL 钉住。
2. **Python 侧**：`plugin/_shared/warp_watch.py` + 插件注册一个
   `Gimp.PDBProcType.PERSISTENT` 的 watcher 过程（`do_init_procedures` 返回它，
   `watch_run` 跑 `GLib.MainLoop`，用 `Gio.FileMonitor` 盯 trigger）。收到后按
   标题认图像、按「该算子滤镜 id 最大且该层有 ≥2 条（GIMP 临时加了预览滤镜）」
   认图层，`lookup_procedure(PROC).create_config()` 建 config 后直接调回原来的
   `run()`；对话框在 `draw` 首帧调 `WWATCH.request_ack()`。
3. **提交时删旧挂新**：`apply_filter` 不再 `filt.update()` 原地改，而是删掉本算子
   所有旧滤镜再 `DrawableFilter.new + append_filter`（hexsian 同款）。既绕开
   `get_config()` 每进程首读缓存，又不会改到 GIMP 临时预览滤镜（隐藏框 Cancel 后
   它会被 GIMP 删掉）。

**踩过的坑**
- **class_init 里 `fprintf(stderr)` 直接把 GIMP 搞崩**（`fatal error: unhandled
  exception`，gdb 栈 `libintl_fprintf → ucrtbase!fwrite → ntdll`）。算子 DLL 里
  打日志一律用 `g_printerr()`，别用 stdio。且 `gegl_op_class_init` 发生在 GEGL
  扫描模块阶段（还没 `gtk_init`），GTK 相关调用要延后到主循环。
- **PERSISTENT 插件在 Windows 是 `python.exe`（控制台子系统）拉起的**，会多两个
  黑框。watcher 启动时 `ShowWindow(GetConsoleWindow(), 0)` 藏掉即可（只藏本进程）。
- **GIMP 的算子有两份副本**：`%LOCALAPPDATA%\gegl-0.4\plug-ins` 与
  `<GIMP>/lib/gegl-0.4` 各有一套 lb 算子，启动时 "Two different plugins tried to
  register 'gegl_op_lb_*'" 刷屏；后注册的那份被丢弃。改算子后两处都要更新，且
  `lib/gegl-0.4` 里曾有的 `puppet-warp-dbg.dll` 与正式 DLL 注册同一个算子，要挪走。
- **watcher 编辑器走通后不要弹 `Gimp.message`**（「已挂上滤镜」那种模态框会挡住
  刚点完确定的用户）；`run()` 里用 `getattr(self, '_watch_mode', False)` 跳过。
- 验证：GUI GIMP 用 `PostMessage` 点图层行 fx → 双击滤镜列表项；C 侧日志
  `[lb-watch] generic filter dialog mapped: Puppet warp` → `trigger written` →
  `closed hidden dialog (acked)`，随后 `Puppet Warp` / `Free Transform (Mesh + Handles)`
  对话框可见并读出旧钉子/网格；再点应用后重开读回新值（连开两次同一常驻进程也可）。

## 新增一对「算子 + 插件」的检查清单

1. 算子 `ops/<name>/<name>.c`：属性名、类型、默认值、`value_range`；记录属性表。
2. 插件：`find_filter` / `load_state` / `props_of` / `_put` / `apply_state`（图层走滤镜、蒙版走 bake）。
3. `state_from_args(config)` 对过程参数名做兜底。
4. `edit_targets.TARGETS` 加映射（前提：重开能读回且改在同一条）。
5. `edit-filter` 自检的 `expect` 与两遍清单加过程名。
6. 回归断言：读回值、不叠第二条、改参数写进同一条（`duplicate()` 读）、连跑两遍仍一条。
7. `./install-plugin.sh` + 重启 GIMP 后再跑 PDB 检查。
