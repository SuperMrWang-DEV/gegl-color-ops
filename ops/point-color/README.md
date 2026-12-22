# lb:point-color · Point Color

RAW 编辑器（Camera Raw / Lightroom）的「点颜色」做成 GEGL 点算子 + GIMP 非破坏
活滤镜：吸管取一个颜色，按**色相 / 饱和度 / 明度**三条独立范围圈出画面里同气质
的一片颜色，再只对这片颜色做色相 / 饱和度 / 明度偏移。

- **GEGL id**：`lb:point-color`
- **菜单**：`SuperMrWang → Color → Grade → Point Color`（算子与插件成对）
- **类型**：`GeglOperationPointFilter`（逐像素）
- **属性**：

| 属性 | 类型 | 默认 | 含义 |
|---|---|---|---|
| `sample-r` / `sample-g` / `sample-b` | double | `0.90 / 0.35 / 0.25` | 取样色（sRGB 编码 0…1） |
| `range-hue` | double | `30` | 色相范围 0…100：0 很窄，100 整圈色相环 |
| `range-sat` | double | `60` | 饱和度范围 0…100：0 很窄，100 全部饱和度 |
| `range-light` | double | `50` | 明度范围 0…100：0 很窄，100 全部明度 |
| `smoothness` | double | `50` | 选区边缘柔和度 0…100：0 硬边，100 整个窗口渐隐 |
| `shift-hue` | double | `0` | 色相偏移 −100…100（映射到 −180°…+180°） |
| `shift-sat` | double | `0` | 饱和度偏移 −100…100（−100 出灰，+100 翻倍） |
| `shift-light` | double | `0` | 明度偏移 −100…100（向黑 / 向白按比例移动，±100 到端点） |
| `amount` | double | `1.0` | 数量 0…1，与原图线性混合 |

## 算法

1. 取样色与像素都转到 sRGB 编码域的 HSL（h 0…1, s 0…1, l 0…1）。
2. 每条轴按范围 `r`∈[0,100] 定外半宽：色相 `outer_h = 0.5·(0.04 + 0.96·r/100)`
   （整圈的一半 = 0.5），饱和度 / 明度 `outer = 0.04 + 0.96·r/100`；内半宽
   `inner = outer·(1 − smoothness/100)`。距离 ≤ inner 满权重，≥ outer 为 0，
   中间 smoothstep。色相距离走环形最短差；取样色近乎灰（s < 0.02）时色相轴
   不参与筛选。
3. 总权重 `w = w_h · w_s · w_l`；选中像素在 HSL 里：
   - `h += shift_hue · 0.005`（±100 → ±半圈）
   - `s *= 1 + shift_sat / 100`，钳到 0…1
   - `shift_light ≥ 0`：`l += (shift_light/100)·(1 − l)`；否则 `l += (shift_light/100)·l`
4. 按 `w × amount` 与原像素线性混合；alpha 原样保留。

三项偏移全为 0，或 `amount = 0` 时输出逐字节等于输入。

## 用法

- 对话框：色块打开取色器（可吸画面取色）；「范围」四根滑块（色相 / 饱和度 /
  明度 / 平滑度）；「调整」四根滑块（色相 / 饱和度 / 明度 / 数量）；上方色带左
  取样右结果，状态栏同步显示十六进制值与范围。
- 打开即在原层上方插临时副本，主画布实时变；应用后挂成活滤镜，重开读回并复用
  同一条，也可写入本层。
- 状态串：`p1 sample_r sample_g sample_b range_hue range_sat range_light smoothness shift_hue shift_sat shift_light amount`。
- 菜单：`SuperMrWang → Color → Grade → Point Color → 点颜色（UI）…`
- PDB：`lb-plugin-point-color(image, drawable, params, output)`，
  `output` 取 `filter`（默认）或 `replace`。

## English

RAW-editor Point Color as a GEGL point filter and live, non-destructive filter:
select similar pixels with independent hue / saturation / lightness range windows
around a sampled colour, then shift hue / saturation / lightness only inside it.

- **GEGL id**: `lb:point-color`
- **Menu**: `SuperMrWang → Color → Grade → Point Color` (paired)
- **Type**: `GeglOperationPointFilter`

| Property | Type | Default | Meaning |
|---|---|---|---|
| `sample-r` / `sample-g` / `sample-b` | double | `0.90 / 0.35 / 0.25` | sampled colour (sRGB-encoded 0…1) |
| `range-hue` | double | `30` | 0…100 — 0 narrow, 100 the whole hue circle |
| `range-sat` | double | `60` | 0…100 — 0 narrow, 100 all saturations |
| `range-light` | double | `50` | 0…100 — 0 narrow, 100 all lightness |
| `smoothness` | double | `50` | 0…100 — 0 hard box, 100 the whole window fades out |
| `shift-hue` | double | `0` | −100…100, maps to −180…+180 degrees |
| `shift-sat` | double | `0` | −100…100 (−100 = grey, +100 = double) |
| `shift-light` | double | `0` | −100…100, moves proportionally towards black / white |
| `amount` | double | `1.0` | 0…1, linear blend with the source |

Algorithm: sample and pixel go to sRGB-encoded HSL. Each axis has an outer half
width from its range (`0.5·(0.04 + 0.96·r/100)` for hue, `0.04 + 0.96·r/100` for
saturation / lightness) and an inner half width `outer·(1 − smoothness/100)`;
weight is 1 inside the inner radius, a smoothstep down to 0 at the outer radius.
Hue uses the circular shortest distance, and a near-grey sample (s < 0.02) drops
the hue axis. The three weights multiply; selected pixels go through HSL (hue
rotation `shift_hue·0.005` turns, saturation scaling, proportional lightness
shift) and blend with the source by `weight × amount`; alpha is untouched.
All-zero shifts (or `amount = 0`) are byte-identical to the input.

UI plug-in: `lb-plugin-point-color(image, drawable, params, output)` with state
string `p1 sample_r sample_g sample_b range_hue range_sat range_light smoothness shift_hue shift_sat shift_light amount`;
opening it inserts a temporary copy above the layer for live canvas feedback,
Apply attaches a live filter that re-opens with its values, or bakes into the
layer.
