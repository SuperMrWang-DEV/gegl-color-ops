# Chroma Denoise · 色度降噪

> `lb:chroma-denoise` · 菜单 **SuperMrWang → Noise → Chroma Denoise** · 单输入

把彩色噪点和亮度噪点分开处理。高 ISO 照片上那层红绿相间的斑点是**色度**
噪点，它比亮度噪点更显眼、也更好治——色度本来就是低频的，可以大半径地糊，
眼睛看不出来；而亮度细节一点都不能糊。混在一起降，要么彩斑去不掉，要么
细节全丢。

Separates colour noise from luminance noise. The red-green blotches on high-ISO
shots are chroma noise: they are low-frequency by nature, so they can be smoothed
over a large radius without the eye noticing. Luminance detail cannot.

## 参数 / Parameters

| 参数 | 范围 | 默认 | 含义 |
|---|---|---|---|
| `chroma-strength` 色度强度 | 0–100% | 70 | 彩色噪点的去除量 |
| `chroma-radius` 色度半径 | 1–40 | 8 | 色度的邻域半径。色噪点很粗，这个值通常远大于亮度半径 |
| `chroma-edge` 色度保边 | 0–100% | 30 | 越大越不容易跨亮度边缘串色 |
| `luma-strength` 亮度强度 | 0–100% | 0 | 默认 0：色噪点是难看的那一半，亮度平滑要拿细节换 |
| `luma-radius` 亮度半径 | 1–5 | 2 | 亮度邻域半径 |
| `luma-detail` 保留细节 | 0–100% | 20 | 收窄亮度侧的阈值，保住细纹理 |

## 算法

色度走 **L 引导的 guided filter**（He, Sun & Tang 2010），引导图是明度 `L`：

```
mean_I, mean_p, corr_I, corr_Ip   ← 半径 R 的方框均值
a = cov(I,p) / (var(I) + eps)
b = mean_p − a·mean_I
q = mean(a)·I + mean(b)
```

引导图是 `L`，所以 `a`/`b` 的平滑**不会跨亮度边缘**。这是它和「直接拿大半径
高斯糊 a/b」的根本区别——后者在红蓝交界处会串出一条脏色边，而这条边在放大后
非常明显。

方框均值走前缀和式滑动窗，每像素 O(1)，半径开到 40 也不变慢。

亮度侧是 sigma 滤波（Lee 1983），只平均和中心像素接近的邻居。

## 什么时候用它

- **高 ISO 人像 / 夜景**：先把这个的色度拉满，彩斑立刻消失，皮肤纹理一根不动。
- **扫街片紫边**：紫边是色度异常，大半径色度降噪能压掉一大半。
- **比 `lb:reduce-noise` 好在哪**：那个是三通道一起平均，色噪点去不干净，
  而亮度细节又被一起磨了。这里两件事分开做。

## 注意

- 色度半径过大会把「小面积饱和色块」（远处红灯、花朵）也当成噪声抹掉。
  判断标准：抹完之后画面里还有没有小面积的纯色点。
- 打开 `luma-strength` 就退化成「一张图里做两遍降噪」，和 `reduce-noise`
  的差别只在保边方式。真要强力亮度降噪，用 `wavelet-denoise` 或
  `nlm-denoise`。
