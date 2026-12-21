# lb:gradient-map · Gradient Map

把像素明度映射到一条任意渐变色带上的 GEGL 滤镜——GIMP 自带「渐变映射」的非破坏性
版本：参数存在滤镜里、随 XCF 保存、随时可改可叠加。

- GEGL id：`lb:gradient-map`
- 菜单：`Colors → SuperMrWang → Color → Look → Gradient Map`（与 UI 插件成对）
- 类型：`GeglOperationPointFilter`（逐像素，无邻域）
- 属性：

| 属性 | 类型 | 默认 | 说明 |
|---|---|---|---|
| `stops` | string | `""` | 色标串 `pos:r,g,b;pos:r,g,b;…`，pos 与 sRGB 编码通道均在 0…1；空串 = 黑→白。最多解析 **512 个色标**，超出的忽略；只含 RGB，不透明度标不参与 |
| `source` | enum | `luma` | 标量来源：`luma`（Rec.709 在 sRGB 域加权）、`lab`（CIELAB L* / 100）、`avg`（三通道平均） |
| `interp` | enum | `linear` | 相邻色标之间的插值：`linear` 线性、`smooth` smoothstep |
| `reverse` | boolean | `false` | 反转：高光映射到色带暗端 |
| `strength` | double | `1.0` | 0…1，映射结果与原像素线性混合 |

## 算法

1. 色标串在每次 `process()` 开头解析成局部表（`g_strsplit` + `g_ascii_strtod`，与
   locale 无关），按位置升序排序；没有色标时回退为 `0:0,0,0;1:1,1,1`。解析上限 **512
   个色标**，超出部分忽略；同一位置的色标按阶跃处理（取后者）。
2. 每个像素在感知格式 `R~G~B~A float`（sRGB 编码值）上取标量 `t`：
   - `luma`：`0.2126 r + 0.7152 g + 0.0722 b`
   - `lab`：sRGB → 线性 → Y → CIELAB `L* / 100`
   - `avg`：`(r + g + b) / 3`
3. `reverse` 时 `t = 1 − t`；在色标间按 `interp` 求值（相邻色标位置相同按阶跃处理，
   取后者）。
4. `out = src + (mapped − src) × strength`，alpha 原样保留。

## 用法

在 GIMP 里通过 `SuperMrWang → Color → Look → Gradient Map → Gradient Map（UI）…`
选渐变（直接读 GIMP 自己的渐变列表）即可；也可以直接挂算子：

```python
filt = Gimp.DrawableFilter.new(layer, 'lb:gradient-map', 'Gradient Map')
cfg = filt.get_config()
cfg.set_property('stops', '0.0000:0.0000,0.0000,0.0000;1.0000:1.0000,1.0000,1.0000')
cfg.set_property('source', 'luma')
filt.update()
layer.append_filter(filt)
```

配套插件 `plugin/gradient-map` 读取 `Gimp.gradients_get_list()`，把选中的渐变用
`get_uniform_samples(64, False)` 采样、压缩掉共线点后写进 `stops`；回归见
`tools/check_gradient_map_ui.py`。

## English

`lb:gradient-map` maps pixel luminance through an arbitrary colour ramp — the
non-destructive counterpart of GIMP's built-in Gradient Map. It is a
`GeglOperationPointFilter` over `R~G~B~A float` (sRGB-encoded values).

- **Menu**: `Colors → SuperMrWang → Color → Look → Gradient Map` (paired with the UI plug-in)
- **`stops`**: `pos:r,g,b;…` with position and sRGB-encoded channels in 0…1; empty = black to white. At most **512 colour stops** are parsed (the rest ignored); RGB only, opacity stops are not part of the map
- **`source`**: `luma` (Rec.709 weights in the sRGB domain), `lab` (CIELAB L* / 100), `avg` (RGB average)
- **`interp`**: `linear` or `smooth` (smoothstep between adjacent stops)
- **`reverse`**: map highlights to the dark end
- **`strength`**: 0…1, blends the mapped colour back towards the source; alpha is preserved

The plug-in `plugin/gradient-map` reads GIMP's own gradient list
(`Gimp.gradients_get_list()`), samples the chosen gradient with
`Gradient.get_uniform_samples(64, False)`, drops collinear interior stops, and
stores the result in `stops`, so the filter is self-contained in the XCF.
The `stops` string is capped at **512 stops**; anything beyond is ignored, and equal
positions act as a step (later stop wins).
