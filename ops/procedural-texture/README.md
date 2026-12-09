# Procedural Texture · 程序纹理

> `lb:procedural-texture` · 菜单 **SuperMrWang → Pixel → Procedural Texture** · 单输入

不用画，用公式长出一张纹理。跟 Equations 共用同一个公式引擎，但这里**不看
输入像素**——四个通道都从坐标算起，结果直接铺满整幅。

Grow a texture from a formula instead of painting one. Same engine as
Equations, but the input pixels are ignored: everything is computed from
coordinates alone.

这是 Affinity Photo 的 **Procedural Texture**。PS 有「云彩」「纤维」几个固定
生成器，GIMP 有几种噪点，都不能改函数——只能调种子和粗细。能写公式就不一样：
石头、砖墙、木纹、锈迹、撕纸边，都是同一条公式换个写法。

Affinity's Procedural Texture. Photoshop ships Clouds and Fibers, GIMP ships
noise — fixed generators you can only re-seed and re-scale. Being able to write
the function is the difference: stone, brick, wood, rust and torn paper are all
the same engine with a different formula.

## 参数 / Parameters

| 参数 | 范围 | 默认 | 含义 |
|---|---|---|---|
| `expr_r/g/b/a` | 任意表达式 | 见下 | 四个通道的公式 |
| `scale` 尺度 | 1–4000 | 100 | **多少个像素算一个纹理单位**，越大特征越大 |
| `seed` 种子 | 0–9999 | 0 | 噪声格点偏移。换种子是换一张纹理，不是平移 |
| `space` 求值空间 | sRGB / 线性 | sRGB | 同 Equations |
| `clamp` 夹到 0–1 | 开 / 关 | 开 | 同 Equations |

默认公式三通道相同（灰云）：

```
mix(0.15, 0.85, fbm(x, y))
```

`x` 和 `y` 是**像素坐标除以 `scale`**。scale = 100 时，1024 宽的图画面上
横跨 10.24 个纹理单位，而 `fbm` 的特征尺度大约 1 个单位——于是能看到 10 个
左右的团块。想更细就调小 scale，想更粗就调大。

`u`/`v` 仍然是 0–1 的归一化坐标，跟尺度无关。做「不管图多大都是一条渐变」
用 `u`，做「不管图多大，颗粒都是 3 像素」用 `x`。

## 四个噪声函数长什么样

| 函数 | 样子 | 适合 |
|---|---|---|
| `noise(x,y)` | 平滑的斑块，一格一个随机值 | 沙、雾、底色 |
| `cell(x,y)` | 硬边的方块，格内同色 | 马赛克、砖、石头拼缝 |
| `fbm(x,y)` | 四层 noise 叠加，细节越叠越碎 | 云、石头、地形 |
| `turb(x,y)` | 四层 \|2n−1\|，有折线感 | 火焰、锈、闪电 |

`fbm` 归一化到 0–1（除以权重和），所以改层数不会整体变亮变暗。`turb` 也归一化，
但它的分布偏向中间——`turb` 的均值约 0.5、方差比 `fbm` 小，看着更"糊"。

四个函数都吃两个参数，且都受 `seed` 影响：`seed` 加到格点哈希上，所以同一个
公式换 seed 得到的是完全不同的纹理，而不是挪了位置的同一张。

## 拿它做什么

**灰云 / 大理石**：`mix(0.15, 0.85, fbm(x, y))`，scale 80–150。

**砖墙**：`cell(x*0.5, y)` 出方块，再用 `step` 切缝——

```
r: step(0.06, fract(x*0.5)) * step(0.06, fract(y))
```

**木纹**：一条正弦被噪声扰动

```
r: 0.5 + 0.5*sin(x*0.6 + 6*fbm(x*0.05, y*0.05))
```

**石头**：`fbm` 叠 `cell`，再压对比度

```
r: clamp(0.35 + 1.6*(fbm(x*0.08, y*0.08) - 0.5) + 0.15*cell(x, y), 0, 1)
```

**撕纸边**：alpha 上做阈值

```
a: smoothstep(0.45, 0.55, fbm(x*0.1, y*0.1))
```

**彩色云**（本站配图）：三个通道各取一层轻微错位的 `fbm`，错位量远小于特征
尺度，所以三层的团块位置基本一致、只是浓淡有差——看着是带冷暖变化的云，而
不是彩虹噪点。

```
r: mix(0.30, 0.90, fbm(x, y))
g: mix(0.25, 0.85, fbm(x+0.2, y+0.1))
b: mix(0.20, 0.80, fbm(x+0.4, y+0.25))
```

错位量是关键：偏移 7 个单位（本站第一版配图就是这么写的）三层就完全无关了，
出来是一片彩色噪点。要"同一种云的冷暖变化"，偏移得在 0.1–0.4 这个量级。

## 它会盖掉原图层

这个算子不读输入像素，输出就是公式算出来的东西——**原来的像素会被完全替换**。
两个安全的用法：

1. 新建一层再套（滤镜对话框里勾预览先看效果）。
2. 在 GIMP 3 的**图层滤镜栈**上挂它：非破坏，参数随时改，原像素一个字节不动。

当纹理层用的时候记得把图层模式改成 Overlay / Multiply / Screen，直接 Normal
盖上去就是一张不透明纹理。

## 几个坑

**`scale` 是"像素每单位"，不是"单位每像素"**。数值越大纹理越粗。名字有点反
直觉，但改过来会让 `x` 的物理意义变成"每像素多少单位"，公式里全是小数，更难写。

**整数除法不存在**。`x/2` 是浮点，想要整数格子用 `floor(x/2)` 或 `cell`。

**`fbm` 在 1 像素尺度上会闪**。scale 小到 1–2 时相邻像素落在不同格点上，
出来的就是白噪声——那正是 `noise` 的行为，不是 bug。

**它不是平铺的**。`fbm` 用的是值噪声，左右边界不接缝。要做可平铺纹理得自己
在公式里做环绕（现在没提供 `mod` 之外的辅助）。

## 回归

`tools/check_expr_family.py`：默认公式确实长出纹理 / 不透明 / 同种子可复现 /
换种子换纹理 / scale 越大局部起伏越小 / 忽略输入（黑白底结果相同）/ 常数
表达式出纯色 / alpha 表达式生效 / `u` 是单调渐变。
