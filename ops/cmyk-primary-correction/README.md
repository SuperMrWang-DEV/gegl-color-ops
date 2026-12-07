> 本文件是该滤镜的原始说明文档（构建命令按旧目录结构书写，已过时）。
> 统一构建方式请见工程根目录 `README.md` 与 `build.sh`。

# GEGL_GIMP_PLUGIN_cmyk-primary-correction

![cmykprimarycorrection](assets/cmykprimarycorrection.png "cmykprimarycorrection")
cmyk-primary-correction

## English

### 1. Compile & Install Commands

#### Native Linux (System installed GIMP)

```bash
sh build_linux.sh
cp build/gegl-*.so ~/.local/share/gegl-0.4/plug-ins
```

#### Flatpak Linux (Flatpak GIMP)

```bash
sh build_linux.sh
cp build/gegl-*.so ~/.var/app/org.gimp.GIMP/data/gegl-0.4/plug-ins/
```

### 2. How to Open the Plugin (2 Methods)

After installation, **restart GIMP** to activate the plugin.

#### Method 1: Menu Bar (Recommended)

Menu path: `Colors → SuperMrWang → Color → CMYK Primary`

#### Method 2: GEGL Operation

1. Go to `Filters → Generic → GEGL Operations`
2. In the search box, enter: `lb:cmyk-primary-correction`
3. Select it and click `OK` to apply

---

## 中文

### 1. 编译与安装命令

#### Linux 原生版（系统包安装的GIMP）

```bash
sh build_linux.sh
cp build/gegl-*.so ~/.local/share/gegl-0.4/plug-ins
```

#### Linux Flatpak 容器版（应用商店Flatpak GIMP）

```bash
sh build_linux.sh
cp build/gegl-*.so ~/.var/app/org.gimp.GIMP/data/gegl-0.4/plug-ins/
```

### 2. 插件打开方式（两种方法）

安装完成后**重启 GIMP**，插件即可使用。

#### 方法一：菜单打开（推荐）

菜单路径：`SuperMrWang → Color → CMYK Primary`

#### 方法二：GEGL 操作打开

1. 顶部菜单点击：`滤镜 → 通用 → GEGL 操作`
2. 在弹出窗口的搜索框输入：`lb:cmyk-primary-correction`
3. 选中后点击「确定」即可使用插件

---

## 参数说明（本工程版本）

与 经典图像编辑器的「可选颜色」一致，**九个色域各存一份独立的 C/M/Y/K**，切换查看不会
覆盖别组的数值，九组同时对整图生效（一个像素同时落在「红」和「白」时两组都起作用）。

- 滑块按「色域 – 墨量」命名：`Reds – Cyan`、`Yellows – Magenta`、… 共 9 × 4 = 36 个，
  顺序与经典图像编辑器页签一致：红 → 黄 → 绿 → 青 → 蓝 → 品红 → 白 → 中性 → 黑
- `Absolute Mode`：对应 经典图像编辑器的「绝对」复选框
- 数值范围 -100 ~ +100，与经典图像编辑器滑块同刻度

> 注：本机 GEGL 0.4.72 不支持 `property_group`，所以 36 个滑块在面板里是平铺的，
> 靠名字前缀区分色域；等 GEGL 升级后可以改成折叠分组。

九组的偏移先按色域权重求和，再按绝对 / 相对两种口径落到墨量上：

```math
\delta = \sum_{g=1}^{9} w_g\,\delta_g,\qquad
c' = \begin{cases}
c + \dfrac{\delta}{100}, & \text{绝对模式} \\[8pt]
c\,\Bigl(1 + \dfrac{\delta}{100}\Bigr), & \text{相对模式}
\end{cases}
```

### 实现要点

这一版从「filter 签名 + 逐行读写」改成了真正的 **point filter**，顺带修掉三个
浮点图上的问题：

| | 旧 | 新 |
|---|---|---|
| 处理 | `GeglOperationFilter` 签名，逐行 `gegl_buffer_get/set` | `point_class->process` 整块进整块出 |
| 读参数 | 每个 tile 拼 36 个属性名 + `g_object_get_property` 反射 | 编译期结构体字段直取 |
| 全零参数 | 照常跑完整循环 | `take_object` 零拷贝 |
| 0..1 之外 | 输出钳回 0..1 | 只钳权重与界限，原值 + delta 透传 |
| NaN | 穿透到输出 | 当 0 |

为什么不钳输出：九组权重之和 ≤ 1，delta 又各自钳在 `[-c, 1-c]`，结果本来就在区间
内；再钳一次只会砍掉浮点图（HDR）的高光和负值。同理 NaN 必须先变 0——否则
`split_rgb` 的排序会乱，`clamp` 也拦不住 NaN。

回归：

- `tools/check_cmyk_primary.py`：26 条，对话框、九组记忆、滤镜往返
- `tools/check_cmyk_gegl.py`：16 条，浮点图上验 1.8 透传、NaN、零拷贝，并与按
  Clément Bœsch 反向工程公式写的参考实现逐像素比对（`adj:selective-color` 用的
  就是同一套公式，对上了即交叉验证）
- `python tools/check_cmyk_sections.py`：离线校验单组结果与旧版一致、多组互不覆盖
