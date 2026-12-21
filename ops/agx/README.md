# lb:agx · AgX Tone Mapping

灵感来自 Blender 的 AgX 与 darktable 的 AgX 模块的显示色调映射：先把原色朝白点
内缩（inset），逐通道走对数曝光与一条三段 S 曲线，再做饱和度 / 色相保护，最后
把原色外扩（outset）回去，sRGB 编码后按强度混合。

- GEGL id：`lb:agx`
- 菜单：`Colors → SuperMrWang → Color → Look → AgX`（与 UI 插件成对）
- 类型：`GeglOperationPointFilter`（逐像素，无邻域）
- 属性：

| 属性 | 类型 | 默认 | 量程 | 说明 |
|---|---|---|---|---|
| `exposure` | double | `0.0` | −6…6 | 曲线之前的曝光（EV），乘以 `2^exposure` |
| `white-ev` | double | `2.5` | 0.5…10 | 映射到白的输入电平（相对 18% 中灰，EV） |
| `black-ev` | double | `-8.0` | −16…−0.5 | 映射到黑的输入电平（相对 18% 中灰，EV） |
| `contrast` | double | `2.4` | 0.5…10 | 枢轴附近曲线斜率（按 16.5 EV 基准换算） |
| `toe-power` | double | `1.5` | 0.5…8 | 暗部 toe 的曲率 |
| `shoulder-power` | double | `1.5` | 0.5…8 | 亮部 shoulder 的曲率 |
| `saturation` | double | `1.0` | 0…3 | 曲线之后的饱和度（0 = 单色） |
| `preserve-hue` | double | `0.6` | 0…1 | 把内缩时的色相混回多少 |
| `primaries` | double | `1.0` | 0…1 | 原色内缩 / 外扩强度（0 = 纯逐通道曲线） |
| `strength` | double | `1.0` | 0…1 | 结果与原像素线性混合（0 = 原图） |

## 算法

1. 输入感知格式 `R~G~B~A float`（sRGB 编码值），解码为线性 RGB，乘 `2^exposure`。
2. 乘内缩矩阵：Blender AgX Log 的 inset 常量，按 `primaries` 在单位阵与全量间线性
   插值（行和恒为 1，灰轴不动）；外扩矩阵取其逆。
   ```
   0.856627153315983  0.0951212405381588  0.0482516061458583
   0.137318972929847  0.761241990602591   0.101439036467562
   0.11189821299995   0.0767994186031903  0.811302368396859
   ```
3. 记下内缩后的 HSV 色相（`preserve-hue > 0` 时）。
4. 逐通道对数曝光：
   `x = (log2(max(c / 0.18, 1e-6)) − black_ev) / (white_ev − black_ev)`，钳到 0…1。
5. 三段曲线（`pivot_x = −black_ev / range`，`pivot_y = 0.18^(1/2.2)`，
   `slope = contrast × range / 16.5`）：
   - `x < pivot_x`：缩放 sigmoid `scale·σ(slope·(x−tx)/scale) + ty`，若凸度不足则回退
     幂函数 `coef·x^p`（darktable 的 toe fallback）；
   - 直线段 `slope·x + intercept` 过枢轴点；当前实现 `toe_tx = sh_tx = pivot_x`，
     线性段宽度为 0，只在 `x = pivot_x` 这一点取到（toe 与 shoulder 在枢轴处相接）；
   - `x > pivot_x`：同样形式的 shoulder，凹度不足时回退幂函数；
   - 结果钳到 `[0, 1]`。
6. 编码域饱和度：以 Rec.709 亮度 `0.2126r + 0.7152g + 0.0722b` 为中心缩放。
7. 线性化：`pow(·, 2.2)`。
8. 还原色相：`preserve-hue > 0` 时，在 HSV 里把第 3 步记下的色相按环形最短距离混回
   （`original + (1 − mix)·shortest(processed − original)`），写回 RGB。
9. 乘外扩矩阵，钳到 0…1，sRGB 编码。
10. `out = src + (agx − src) × strength`；alpha 原样保留。

`contrast` 以 16.5 EV 的默认范围归一，所以改 `white-ev` / `black-ev` 不会改变枢轴
附近的对比度。`toe-power` / `shoulder-power` 目前只走属性和状态串，不进对话框。

## 用法

菜单 `SuperMrWang → Color → Look → AgX → AgX（UI）…`，选预设（AgX Base / Punchy /
Smooth / Neutral）或拖滑块；上方画的是当前参数下真实的色调曲线。也可以直接挂算子：

```python
filt = Gimp.DrawableFilter.new(layer, 'lb:agx', 'AgX')
cfg = filt.get_config()
cfg.set_property('exposure', 0.0)
cfg.set_property('white-ev', 2.5)
cfg.set_property('black-ev', -8.0)
cfg.set_property('contrast', 2.4)
cfg.set_property('preserve-hue', 0.6)
cfg.set_property('primaries', 1.0)
filt.update()
layer.append_filter(filt)
```

配套插件 `plugin/agx/agx.py` 的 Python 内核（`eval_pixel`）与 C 同式，回归
`tools/check_agx_ui.py`（88 项）做真像素对拍。

## English

An AgX-inspired display transform after Blender's AgX and darktable's AgX module:
primaries inset → per-channel log exposure with a three-part scaled-sigmoid curve →
saturation and hue restoration → primaries outset → sRGB encode and blend by strength.

- **Menu**: `Colors → SuperMrWang → Color → Look → AgX` (paired with the UI plug-in)
- **`exposure`**: EV shift before the curve, multiplies linear RGB by `2^exposure` (−6…6, default 0)
- **`white-ev` / `black-ev`**: input levels mapped to white / black in stops relative to 18% mid-grey (defaults 2.5 and −8)
- **`contrast`**: slope around the pivot, normalised against the 16.5 EV default range (0.5…10, default 2.4)
- **`toe-power` / `shoulder-power`**: curvature of the shadow toe and highlight shoulder (0.5…8, default 1.5)
- **`saturation`**: post-curve saturation around Rec.709 luma in the encoded domain (0…3, default 1)
- **`preserve-hue`**: how much of the pre-curve hue is mixed back along the shortest arc (0…1, default 0.6)
- **`primaries`**: strength of the AgX inset/outset matrix (0…1, default 1; 0 = plain per-channel curve)
- **`strength`**: blends the result back towards the source (0…1, default 1; 0 is the original)

The inset matrix is Blender's AgX Log constant (row sums are 1, so greys stay put),
interpolated from identity by `primaries`; the outset is its inverse. Per channel,
`x = (log2(max(c / 0.18, ε)) − black_ev) / (white_ev − black_ev)` is clamped to
0…1 and fed through the toe / linear / shoulder curve with pivot
`x = −black_ev / range`, `y = 0.18^(1/2.2)` and `slope = contrast × range / 16.5`;
toe and shoulder are scaled sigmoids with a power fallback when they cannot reach the
required curvature. Saturation is applied in the gamma-encoded (2.2) domain, the
result is linearised, its hue is restored by `preserve-hue` using HSV, the outset is
applied and the pixel is sRGB-encoded and blended by `strength`; alpha is untouched.
The plug-in `plugin/agx/agx.py` mirrors the formulas in Python (`eval_pixel`); the
regression `tools/check_agx_ui.py` (88 checks) compares real pixels within 2 codes.
