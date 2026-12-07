> 算法说明与实测记录。构建方式见工程根目录 `README.md` 与 `build.sh`。

# `lb:min-mid-max` — 排序三段分解

把每个像素的三个通道按大小排成 **max / mid / min**，然后输出其中一段，或者输出
两段差值的加权和。逐像素，不看邻域，不认色相。

```
gray = min + (mid − min) · w₁ + (max − mid) · w₂
```

三段相加恰好等于 max（`w₁ = w₂ = 1` 时），所以这条轴天然通向 HSV 的 V；两段
各取 0.5 落在 `(max+min)/2`，就是 HSL 的 L。四个标准明度定义都落在这条轴上。

## 模式

| `mode` | 输出 | 典型用途 |
|---|---|---|
| `value` | max，即 HSV 的 V | 屏幕混合、明度图 |
| `min` | min | 暗部权重、阴影蒙版 |
| `mid` | mid | 中间调信息（R=G 时等于两端） |
| `span` | max − min | 饱和度跨度、色域范围 |
| `mix` | 上式 | 通用明度重映射（两个系数在 `-2 … 3`） |

## mix 的四个端点

| `w₁` | `w₂` | 结果 |
|---|---|---|
| 0 | 0 | min |
| 0.5 | 0.5 | `(max+min)/2` = HSL 的 L |
| 1 | 0 | mid |
| 1 | 1 | max = HSV 的 V |

`w = 1, 0` 得 mid 这件事不直观：`(mid−min)` 段开满、`(max−mid)` 段关掉，
加起来正好停在 mid。

## 它和 `lb:rgb-domain-grayscale` 的关系

黑白那支的六个滑块是**分区**权重（按 max/mid 落在哪对通道取不同的 `w`），
本算子是**全局**两系数。三处正好咬合，回归里逐像素比对（`tools/check_min_mid_max.py`）：

| 黑白滑块 | 本算子 | 最大偏差 |
|---|---|---|
| 六个全 100 | `mode=value`（或 mix 1/1） | 3.6e-7 |
| 六个全 0 | `mode=min`（或 mix 0/0） | 0 |
| 六个全 50 | `mix 0.5/0.5` | 3.0e-7 |

**不要**指望本算子代替黑白：全局系数做不到「红压暗、蓝提亮而别处不动」，
那需要分区。反过来，本算子给出的四个中间量（min/mid/max/span）是黑白拿不到的
独立输出。

## 它不是 `lb:max-min`

`lb:max-min` 吃**两张图**，逐像素取大取小（变亮 / 变暗）。本算子只吃**一张图**，
在像素内部对三个通道排序。名字像，用途无关。

## 已知限制

- **中性像素免疫**：`R = G = B` 时两段差全为 0，输出恒等于输入。这对 `mix` 是
  特性（灰不该被加权改动），但意味着别指望用它调灰阶。
- **与色相无关**：同一个 (max, mid, min) 三元组，无论它来自红还是蓝，结果完全
  一样。要按色相区分请用 `lb:rgb-domain-grayscale`。
- `span` 输出是标量灰度（三通道相同），不是彩色的饱和度图。

## 回归

```bash
"D:/fastsoftware/GIMP 3/bin/gimp-console-3.2.exe" -i -c -d -f \
    --batch-interpreter=python-fu-eval \
    -b "exec(open(r'<repo>/tools/check_min_mid_max.py').read())" --quit
```

27 条：五种模式 × 七种固定色、mix 四端点、随机图逐像素、alpha 保留、
黑白三档交叉验证、系数超范围 clamp、灰阶免疫、默认模式。
