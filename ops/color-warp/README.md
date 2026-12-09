# Colour Warp · 色彩推移

> `lb:color-warp` · 菜单 **SuperMrWang → Color → Grade → Colour Warp** · 单输入

在 Lab 空间里推一族颜色。选一个像素的颜色当**起点**，另一个像素的颜色当
**终点**，滑块把起点色推向终点色；离得近的颜色像云一样被一起带走，离得远的
原地不动。

Push one family of colours through Lab space. Pick a pixel's colour as the
start, another pixel's colour as the end, and a slider carries the first
towards the second; nearby colours come along like a cloud, distant ones stay
where they are.

PS 有「替换颜色」，GIMP 有「按颜色选择 + 上色」，两个都是**按色相环或通道
区间**圈人：同一色相不同明度的像素会被一起选中。这个算子按 **Lab 三维距离**
圈人，所以「亮红」和「暗红」是两个不同的东西——想让暗部跟着走，把半径开大，
或者干脆换一个起点色。

Photoshop has Replace Color and GIMP has Select by Color plus a fill; both key
on the hue ring or on channel intervals, so every pixel of the same hue gets
picked no matter how light or dark it is. This one keys on 3-D distance in
Lab, which makes "bright red" and "dark red" two different things. To drag the
dark end along, widen the radius or pick a different start colour.

## 参数 / Parameters

| 参数 | 范围 | 默认 | 含义 |
|---|---|---|---|
| `source` 源色 | 任意颜色 | `#b0202a` | 要搬走的那个颜色。用颜色对话框里的吸管从画面上取 |
| `target` 目标色 | 任意颜色 | `#2f6fa8` | 搬到哪里。推进量 100 时源色精确落在这里 |
| `amount` 推进量 | 0–150% | 100 | 走了多少。100 = 精确落点，超过 100 是过冲 |
| `radius` 云团半径 | 0.5–80 ΔE | 12 | 云有多大。半径内的颜色几乎等量移动，两倍半径外基本不动 |
| `falloff` 衰减 | 0.5–8 | 2 | 云的边缘形状。2 是高斯，越大边界越硬，1 尾巴最长 |
| `keep-lightness` 保留明度 | 开 / 关 | 关 | 只动 a、b，不动 L：换色不换明暗 |

半径 12 意味着：ΔE 12 以内的颜色走一半以上，ΔE 36 以外基本不动。一张普通
照片里相邻色块的 ΔE 常在 10–30 之间，所以 **8–16 是做"只改这一族"的常用
区间**；开到 30 以上就接近整幅改色了。

A radius of 12 means colours within ΔE 12 travel more than half way and
anything past ΔE 36 barely moves. Neighbouring patches in a normal photograph
sit 10–30 apart, so 8–16 is the range for "change this family only"; past 30
you are recolouring most of the frame.

## 数学

设源色 `S`、目标色 `T`，两者在 Lab 里的距离 `d = |T − S|`。每个像素的颜色
`C` 先算它到源色的距离，再按距离给一个权重：

```
w(C) = exp( −( ΔE(C,S) / σ )^p )
C'   = C + w · α · (T − S)
```

`α` 是推进量（0…1.5），`σ` 是半径，`p` 是衰减指数，`ΔE` 是 Lab 欧氏距离
（ΔE76，三个轴等权）。`w` 在 `C = S` 处正好是 1，所以 `α = 1` 时起点色
**精确**落在终点色上——不是"接近"，是同一个 8 位值，回归里逐位断言过。

`p = 2` 时不需要开方也不需要 `pow`：`exp(−r²/σ²)` 直接算，所以默认路径每个
像素只有一次 `expf`。距离超过 `√30·σ` 的像素连 `exp` 都不算，直接跳过——
照片里绝大多数像素走这条分支。

### 半径和折返

把源色到目标色这条线参数化成 `s ∈ [0,1]`，输出位置是

```
s' = s + α · exp(−(s·d/σ)²)
```

导数 `ds'/ds` 在 `α > 1.166 · σ/d` 时会出现负值，也就是**折返**：两个不同
的输入颜色映射到同一个输出颜色，中间那段渐变被压扁，可能出现一道硬边。

所以：

| 半径 | 折返开始于 | 说明 |
|---|---|---|
| `σ ≥ d` | 推进量 116% 以上 | 安全区，整段渐变只是被拉伸/压缩 |
| `σ = 0.5·d` | 推进量 58% | 中等半径，推到 100% 会压扁中间 |
| `σ = 0.2·d` | 推进量 23% | 已经不是"推"，是"整族搬走" |

想要云朵的柔和感，半径至少给到两色距离的 1.2 倍；想要"只改这一个色调"，接受
压缩，半径给到 0.2–0.5 倍。这不是 bug，是位移场的性质：`s + α·w(s)` 不是
单调映射，除非 `α·w'` 足够小。

## 和其它"改某个颜色"的区别

| 工具 | 圈人依据 | 明度不同会不会一起动 |
|---|---|---|
| `lb:hue-saturation` / Hue/Saturation | 色相环上的区间 | **会**，同色相全中 |
| `lb:color-range` / Select by Color | 通道区间（RGB 或 HSL） | 看你怎么设阈值，通常也会 |
| `lb:colorize-hsl` / Colorize | 不圈人，整幅换 H/S | 整幅 |
| `lb:match-color` / Match Color | 不圈人，统计匹配 | 整幅 |
| **`lb:color-warp`** | **Lab 三维距离** | **不会**，除非半径够大 |

另一个区别是方向：上面几个都是「往某个方向整体偏」，这个是「**点对点**」——
你指定搬到哪里，它就搬到哪里，中间的颜色按距离插值。所以它适合做「把这件
衣服的红换成那个蓝」这种有明确终点的事，而不是「整体暖一点」。

## 几个坑

**色域裁剪会改明度**。Lab 比 sRGB 宽，推到边上的颜色转回 sRGB 时被夹到
0…1，实际明度会和 Lab 里算的不一样。勾了「保留明度」也不保证 8 位结果里
L 一码不差——保住的是 Lab 里的 L，不是裁剪后的 L。

**灰阶也会被带走**。灰色在 Lab 里是 `a = b = 0`，它到源色的距离完全来自 L。
所以推一个饱和色的时候，亮度接近的灰色会被拉出一点色偏——照片里就是墙面、
天空开始发色。这不是 bug，是三维距离的必然结果；不想要就减小半径。

**半径超过 80 会被整条忽略**。`value_range` 是 0.5–80，命令行或脚本给
120，GEGL 会丢掉这个属性、悄悄用回默认的 12——不是钳到 80。回归里踩过。

**8 位图上过冲会削顶**。推进量 150% 把颜色推过终点，很容易冲出 sRGB，8 位
图上直接夹成一片死色。要么降推进量，要么在 32 位浮点图上做。

**它是逐像素的，不看邻域**。没有空间信息，所以两个颜色在 Lab 里很近但画面
上离得很远的区域会一起变。要空间约束就先做选区，或者用蒙版。

## 回归

`tools/check_color_warp.py`（19 条，不需要 GIMP）：推进量 0 逐位不变 /
源色等于目标色时逐位不变 / 彩色起点精确落在终点（0 码）/ 灰阶落点 /
推进量 50 落在 Lab 中点而不是 8 位中点 / 150 过冲 / 位移随 ΔE 单调下降 /
3σ 外不动 / 0.5σ 处走到七成 / 半径加倍拖得更远 / 衰减指数越大边缘越硬 /
保留明度时 L 不动而 a、b 照走 / 宽半径下渐变不折返 / 半径极大时整幅等量
平移 / alpha 透传 / 同参数两次结果相同 / 全黑过冲不产生非法值。
