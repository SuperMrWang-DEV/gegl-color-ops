# lb:replace-color · Replace Color

Photoshop 的「替换颜色」做成 GEGL 点算子 + GIMP 非破坏活滤镜：不给选区，
给一个**取样色**和**模糊度**，在 CIELAB 里圈出一片相似颜色，再只改这片颜色
的色相 / 饱和度 / 明度。

- **GEGL id**：`lb:replace-color`
- **菜单**：`SuperMrWang → Color → Grade → Replace Color`（算子与插件成对）
- **类型**：`GeglOperationPointFilter`（逐像素）
- **属性**：

| 属性 | 类型 | 默认 | 含义 |
|---|---|---|---|
| `sample-r` / `sample-g` / `sample-b` | double | `0.90 / 0.30 / 0.25` | 取样色（sRGB 编码 0…1） |
| `fuzziness` | double | `40` | 模糊度 0…200：0 只选几乎同色的像素，200 选区很宽 |
| `hue` | double | `0` | 色相偏移 −180…180（度） |
| `saturation` | double | `0` | 饱和度 −100…100（−100 出灰，+100 翻倍） |
| `lightness` | double | `0` | 明度 −100…100（向黑 / 向白按比例移动，±100 到端点） |
| `strength` | double | `1.0` | 强度 0…1，与原图线性混合 |

## 算法

1. 取样色与像素都按 sRGB EOTF 解码 → 线性 sRGB → XYZ(D65) → CIELAB，
   在 Lab 里算 ΔE76 距离。
2. 模糊度 `f`∈[0,200] 映射成外半径 `tol = 2 + 0.40·f`、内半径
   `inner = 0.30·tol`：`d ≤ inner` 权重 1，`inner…tol` 之间 smoothstep 软过渡，
   `d ≥ tol` 权重 0。`f=0` 时 `tol=2`，只命中几乎同色的像素。
3. 权重 `w > 0` 的像素转 HSL：
   - `h += hue / 360`（环绕 0…1）
   - `s *= 1 + saturation / 100`，钳到 0…1
   - `lightness ≥ 0`：`l += (lightness/100)·(1 − l)`；否则 `l += (lightness/100)·l`
4. 按 `w × strength` 与原像素线性混合；alpha 原样保留。

色相 / 饱和度 / 明度全为 0，或 `strength = 0` 时输出逐字节等于输入。

## 用法

- 对话框：色块打开取色器（可吸画面取色）、模糊度 / 色相 / 饱和度 / 明度 / 强度
  五根滑块；上方色带左取样右结果，状态栏同步显示十六进制值。
- 打开即在原层上方插临时副本，主画布实时变；应用后挂成活滤镜，重开读回并复用
  同一条，也可写入本层。
- 状态串：`r1 sample_r sample_g sample_b fuzziness hue saturation lightness strength`。
- 菜单：`SuperMrWang → Color → Grade → Replace Color → 替换颜色（UI）…`
- PDB：`lb-plugin-replace-color(image, drawable, params, output)`，
  `output` 取 `filter`（默认）或 `replace`。

## English

Photoshop-style Replace Color as a GEGL point filter and live, non-destructive
filter: a soft selection around a sampled colour, then hue / saturation /
lightness shifts only inside it.

- **GEGL id**: `lb:replace-color`
- **Menu**: `SuperMrWang → Color → Grade → Replace Color` (paired)
- **Type**: `GeglOperationPointFilter`

| Property | Type | Default | Meaning |
|---|---|---|---|
| `sample-r` / `sample-g` / `sample-b` | double | `0.90 / 0.30 / 0.25` | sampled colour (sRGB-encoded 0…1) |
| `fuzziness` | double | `40` | 0…200 — 0 picks only near-identical colours, 200 is a very wide selection |
| `hue` | double | `0` | hue rotation −180…180 degrees |
| `saturation` | double | `0` | −100…100 (−100 = grey, +100 = double) |
| `lightness` | double | `0` | −100…100, moves proportionally towards black / white |
| `strength` | double | `1.0` | 0…1, linear blend with the source |

Algorithm: both colours are taken to CIELAB (sRGB EOTF → linear → XYZ D65) and
compared with ΔE76. Fuzziness maps to `tol = 2 + 0.40·f`, `inner = 0.30·tol`;
weight is 1 inside `inner`, a smoothstep down to 0 at `tol`. Selected pixels
go through HSL (hue rotation, saturation scaling, proportional lightness
shift) and blend with the source by `weight × strength`; alpha is untouched.
All-zero adjustments (or `strength = 0`) are byte-identical to the input.

UI plug-in: `lb-plugin-replace-color(image, drawable, params, output)` with state
string `r1 sample_r sample_g sample_b fuzziness hue saturation lightness strength`;
opening it inserts a temporary copy above the layer for live canvas feedback,
Apply attaches a live filter that re-opens with its values, or bakes into the
layer.
