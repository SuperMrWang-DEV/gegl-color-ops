# Non-local Means Denoise · 非局部均值

> `lb:nlm-denoise` · 菜单 **SuperMrWang → Noise → Non-local Means Denoise** · 单输入

降噪最强的一档。普通邻域滤波只信「离得近的像素」，可噪点是随机的、离得近
不等于长得像。非局部均值反过来：在全图搜「长得像」的小块，按相似度加权平均。
砖墙、草地、头发这种重复纹理会被大量相似块互相平均，噪点掉得干净而纹理还在。

The strongest denoiser here. Instead of trusting nearby pixels, it looks for
patches that *look like* the current one anywhere in the search window. Repeated
texture — bricks, grass, hair — gets averaged with its many true twins, so grain
goes and structure survives.

## 参数 / Parameters

| 参数 | 范围 | 默认 | 含义 |
|---|---|---|---|
| `strength` 强度 | 0–100 | 35 | 滤波参数 h。越大平均得越狠，过了头就开始抹纹理 |
| `patch-radius` 块半径 | 1–2 | 1 | 1 比较 3×3 块（快），2 比较 5×5（认结构更准） |
| `search-radius` 搜索半径 | 2–8 | 4 | 找相似块的范围。耗时按它的平方增长 |
| `luma-only` 只动亮度 | 开 / 关 | 关 | 开：只写回 L，色度留给你自己处理 |

## 算法

Buades, Coll & Morel（CVPR 2005）。对每个像素 `p`，在半径 `S` 的搜索窗里遍历
`q`，算块（半径 `P`）的平均平方差：

```
d²(p,q) = Σ_{k∈patch} (L(p+k) − L(q+k))² / |patch|
w = exp(−d² / h²)
out = Σ w·I(q) / Σ w
```

块距离只走 `L` 通道——感知亮度已经足够判相似，省三分之二的算力；加权平均对
`L/a/b` 一起做，所以色度噪点也一起被抹。

`exp` 走 256 项查表加线性插值。直接调 `expf` 会把 7 亿次调用变成几十秒，查表
之后是几秒。距离超过 `8h²` 的 `q` 提前终止，不参与。

## 什么时候用它

- **纹理密集的片子**：砖墙、草地、木纹、织物。这一档比 wavelet 明显好，
  因为 wavelet 分不清「细纹理」和「噪点」，而块匹配能。
- **星空**：星点是点状结构，邻域滤波会把它们当噪点糊掉；块匹配会保住。
  （不过星空真正该用的是 `stack-denoise`。）
- **最后一道**：前面用 chroma 或 wavelet 粗降一遍，再用这个收尾。

## 注意

- **慢是设计的一部分**。耗时约按 `(2S+1)²·(2P+1)²` 增长：S=4、P=1 是每像素
  729 次乘加，1 MP 图大约 2–4 秒。交互预览时先把强度调好，再放大看。
- **强度超过 60 会过冲**：h 一大，跨边缘的块距离也被压到与 `h²` 同量级，
  边缘两侧开始互相平均，画面从「降噪」变成「抹平」。实测强度 45 时 σ=0.9，
  80 时回升到 3.0。这是算法本身的性质，不是参数没调好。
- 大块纯色区域（天空、墙面）它会降得极干净，但这也意味着**轻微的渐变会被
  压成平涂**，天空容易出现色带。
