# Band Pass · 带通

> `lb:band-pass` · 菜单 **SuperMrWang → Sharpen → Band Pass** · 单输入

只留一段空间频率，其余全砍掉。低频是脸型、明暗、色块；高频是毛孔、绒毛、
噪点；中间那一圈才是**皮肤纹理**。频率分离的全部技巧就是把这圈单独拿出来。

Keep one band of spatial frequencies and drop the rest. Low frequencies are
the face shape, the shading, the colour blocks; high frequencies are pores,
peach fuzz, sensor noise; the band in between is skin texture. That is the
whole trick of a frequency separation.

Affinity 把它做成一个独立滤镜，两个滑杆（频率、带宽）。PS 只有「高反差保留」，
要自己拿两层高斯相减；GIMP 一个都没有。这个名字来自电子学：只让一段频率通过。

Affinity ships this as a filter with two sliders. Photoshop only has High Pass
and makes you subtract two gaussians by hand; GIMP has neither. The name comes
from electronics: let one band of frequencies through.

## 参数 / Parameters

| 参数 | 范围 | 默认 | 含义 |
|---|---|---|---|
| `frequency` 频率 | 1–200 | 6 | 带中心的空间频率，**越大越细**。内部半径 = 60/f 像素 |
| `bandwidth` 带宽 | 0.1–4 | 1 | 带有多宽，单位是倍频程。每 +1 大约多一个八度 |
| `mode` 输出 | 带 / 模糊侧 / 原地锐化 | 带 | 见下 |
| `strength` 强度 | 0–300% | 100 | 带通的倍数。模糊侧不用 |

`frequency = 6` 对应半径 10 像素——正适合 2400 万像素的人像（皮肤纹理在
6–20 像素这个尺度上）。`frequency = 2` 是 30 像素，出来的是明暗过渡；
`frequency = 30` 是 2 像素，出来的是噪点和锯齿。

### 三种输出

| 模式 | 输出 | 用途 |
|---|---|---|
| **带**（默认） | `0.5 + 带通 × 强度`，灰底中间调 | 当高频层：叠到低频层上，图层模式 Overlay / Linear Light |
| **模糊侧** | `G(σ_low)`，被砍掉的那一侧 | 看"低频长什么样"；也是频率分离的低频层 |
| **原地锐化** | `原图 + 带通 × 强度` | 一步到位的锐化，不建层 |

「带」输出的是**零均值**的灰底图：整幅平均正好是 0.5，亮的地方是边缘的亮侧，
暗的地方是边缘的暗侧。所以叠回去不会整体变亮变暗，只加细节。

## 数学

两条高斯，中心半径 `σ = 60/f`，带宽系数 `s = 2^(bandwidth/2)`：

```
σ_low  = σ / s
σ_high = σ × s
带通   = G(σ_low) − G(σ_high)
```

`G(σ_low)` 保留了比 1/σ_low 低的所有频率，`G(σ_high)` 只保留比 1/σ_high 低的。
两者相减，剩下的就是中间那一段。带宽 1 时 s = 1.41，上下各差半个倍频程，整条
带大约一个八度；带宽 3 时 s = 2.83，跨三个八度。

σ ≤ 4 用真高斯核（3σ 半径的卷积），更大的半径退化成三次盒式——三次盒式在
σ 较大时和高斯的差别小于 1%，但代价与半径无关，半径 60 和半径 6 一样快。

## 和频率分离的关系

本站已经有 `plugin/frequency-separation`（三层：低频 / 中频 / 高频），它内部
用的就是这个思路。这个算子的区别是：**只出一层**，参数在滤镜栈上，不建图层组。

手搓两层频率分离：

1. 复制原图层两份，下面那份叫低频，上面那份叫高频。
2. 低频层：`Band Pass` → 模式「模糊侧」，频率 6。
3. 高频层：`Band Pass` → 模式「带」，频率 6，图层模式 Linear Light。
4. 低频层上用「混合器画笔 / 修复」抹色斑，高频层上修毛孔——两层互不干扰。

第 2、3 步的频率必须**完全一样**，否则两层加起来不等于原图：低频用 6、高频用
8 的话，6–8 这一段会被算两次，皮肤上会出现一圈脏边。

## 和 USM 的关系

`lb:unsharp-mask` 是「原图 + (原图 − 高斯) × 数量」，只减了一条高斯，所以它
锐化的是**所有**高于 1/σ 的频率——包括噪点。

`Band Pass` 的「原地锐化」模式减了两条，把最高那一小段（噪点）和最低那一大段
（明暗）都排除掉了，只加中间那圈。同样的强度下，USM 让噪点更脏，Band Pass
让纹理更实。

要更硬的锐化用 USM，要更干净的纹理用 Band Pass。

## 几个坑

**频率是"越大越细"**，但内部是 `60/f`，所以滑杆左端是粗、右端是细。这个方向
和 Affinity 一致；如果你习惯了「半径」的写法（越大越糊），会反一次。

**「带」模式的输出是灰图，不是透明层**。别指望它有 alpha——它是给 Overlay /
Linear Light 这类"以 0.5 为中性"的模式用的。挂 Screen 会整体提亮。

**带宽太窄会出振铃**。带宽 0.1 时两条高斯几乎重合，减出来的差值很小，再乘
强度 300% 放大，边缘两侧会出现细密的水波纹。带宽 0.5 以上没有这个问题。

**8 位图会在原地锐化模式里削顶**。`原图 + 带通` 很容易冲过 255，8 位图上直接
夹住，硬边会出现一段平顶。要么把强度降到 60% 以下，要么在 32 位浮点图上做。

## 回归

`tools/check_expr_family.py`：平图上带通 = 0.5 灰 / 平图上模糊侧 = 原值 /
平图上原地锐化不动 / 硬边处有响应 / 远处回到 0.5 / 整行零均值 / 频率越高带越窄 /
锐化模式确实过冲 / 强度 0 时等于原图 / 带宽越大响应越强。
