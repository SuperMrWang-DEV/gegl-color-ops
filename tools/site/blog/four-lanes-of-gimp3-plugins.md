---
title: GIMP 3 插件的四条线，和它们空着的那一格
date: 2026-12-07
lede: 为了确认我们这 58 个算子有没有人先做过，把 GitHub 和 B 站各翻了一遍。结果比预想的挤，也比预想的空——挤在几处所有人都看见的地方，空在几处没人愿意碰的地方。
tags: 生态, 差异化, GIMP 3
cover: assets/blog/four-lanes-of-gimp3-plugins/lanes.png
---

前一篇在和一个具体的人对数（sandbranch 的黑白与 Blend If）。这篇范围更大：把 GIMP 3 插件生态整体过一遍，看我们落在哪儿。

先说清立场：我们自己这个仓库 2 颗星，2026 年 11 月才建。以下不是俯视，是认路。

![四个插件界面](../assets/blog/four-lanes-of-gimp3-plugins/lanes.png "我们这边的四支代表界面：左上色彩均衡器（三条长条 × 8 节点）、右上 HSL 八段色相、左下黑白六色权重、右下网格变形")

## 一、原生 C 算子线：sandbranch

最系统的一家。26 个和 GIMP 有关的仓，全是 `GEGL_OP_*` 原生算子，非破坏、能存进 XCF：

- `gegl-adjustments` —— 可选颜色、黑白、Blend If、明度蒙版
- `gegl-presence` —— Clarity / Texture / Dehaze / Whites & Blacks（Camera Raw 那套）
- `gegl-equalizers` —— 饱和度均衡器、高级 USM
- `gegl-lut` —— .cube / .3dl / Hald CLUT
- `gegl-photo-restore`、`gegl-underwater`、`gegl-wavelet`、`gegl-depth-blur`、`gegl-control-points`
- `gimp-auto-perspective` —— 自动透视校正，仍在 WIP
- `gimp-layerfx`、`gimp-pixel-scale`、`gimp-lqr-tng`、`gimp-fusion`、`gimp-forensics`

他的工程纪律比社区平均水平高一个档：每个仓有 `docs/`，有 prior-art 调研，有对 GIMP 上游 issue 的引用。`gimp-devtools` 里那份 `photoshop-gaps.md`（四万八千字）把 PS 的功能逐项打了「做/不做/为什么不做」的分。这份文档本身就是我们这次调研最好的起点——它省掉了一半的活。

## 二、变形线：hexsian

这条线是上次漏掉的，2026 年 9–10 月才起来，两个仓：

- `puppet-warp-gimp` —— 真 ARAP，五种变形模式（含 rigid / organic / Hybrid ASAP），逐钉子的 taper、depth、旋转、缩放，A/B/C 快照对比，JSON 预设，外加一个 C 写的 1:1 视口合成器（AVX2 + OpenMP + mipmap）
- `gimp-mesh-warp` —— fork 自 `bunnywaffle/gimp-mesh-warp`，加了 NDE、15 个 PS 变形预设（Arc / Bulge / Twist…），以及 Gaussian RBF 的钉子模式

代码量惊人：`puppet-warp.py` 158 KB、`puppet-warp.c` 98 KB、`arap_grid.c` 43 KB。**我们两支变形在功能面被全面覆盖了**——参数密度、预设数量、实时预览都是对方强。

差别在别处：他们为「手感」优化，我们为「可验证」优化。我们的 ARAP 有 48 节点网格、钉子硬约束、0.06 弱锚定（不加会把整网格刚体转出去 44 px），每一条都有回归断言盯着；他们那套视口合成器很漂亮，但我没找到测试。

## 三、滤镜工厂线：LinuxBeaver

主仓 `Gimp_Layer_Effects_Text_Styler` 113 星，加上一串 `GEGL-GIMP-PLUGIN_*` 小仓库，名字包括 Custom Bevel、Glossy Balloon、Old Photo、Advance Emboss、Vector Layers、Frame 等等……

形态是「一支插件一个效果」，`GEGL_OP_META` 串节点，不做参数复用。优势是上架快、命名讨喜；代价是每个仓都要单独维护一份近似重复的样板。我们的 Tricks 六配方走的是相反路线：一套框架，配方是数据。

## 四、AI 线：ComfyUI 与抠图

最热的一格，也是最不需要我们的一格：

- `openfill` 378 星 —— 生成式填充、去物体、生成式扩展
- `gimp-comfy-tools` 138 星 —— ComfyUI 与 GIMP 的双向工具链
- `gimp_comfyui` 35 星 —— 实时往返
- 抠图三个：`withoutbg-gimp` 26、`gimp3-rembg-plugin` 13、`ai-remove-background-g3` 8

我们的 ComfyUI 集成（`comfy_launcher` + 抠图）在这一格里只是「能用」，谈不上领先。

## 撞车清单

正面对上的：

- **可选颜色、黑白、Blend If** —— sandbranch 都有。前两支已逐点对账（最大偏差 6.18e-07），Blend If 差在灰的系数（0.3/0.59/0.11 vs Rec.601）
- **木偶变形、自由变形** —— hexsian 的更深
- **图层样式** —— LinuxBeaver 做效果，sandbranch 的 `layerfx` 做移植；我们做的是「74 个属性按效果条件显隐」的对话框，形态不同但同一块地
- **抖动** —— `xavatu/gimp_dithering_plugin`（C）、`s-dsds/gimp-palette-quantize`、`4LT/quantize`（非破坏调色板量化）。都是单点工具，没有一家做十种核 + 三种色彩模式
- **Lab 曲线** —— 只有一个 `aur-archive/gimp-plugin-lab-curves`，还是 AUR 打包壳

## 空着的那几格

反过来，搜不到的东西更有意思：

- **消失点 / 透视**：`gimp vanishing` 在 GitHub 搜索 **0 结果**。sandbranch 的自动透视仍是 WIP。我们那套「三互垂方向消失点是三角形、主点是垂心」的推导，目前没有第二个实现。
- **选择并遮住**：只有 LinuxBeaver 一支蒙版滤镜，没有独立精修面板。我们的 `refine-mask`（吸附传播到 ±radius、沿 alpha 梯度去色边）也没有对手。
- **滤镜栈图**：sandbranch 在 `photoshop-gaps.md` 里明确把它归入「考虑过但不排名」，理由是「大型独立项目」。他留了一句 `gegl:gegl` 已经接受图字符串，我在 GIMP 3.2 里实测：CLI 层确实存在（`gegl --exists gegl:gegl` 返回 0，参数就是一个 `op k=v` 的链式字符串），但 `Gimp.DrawableFilter` 挂不上——和 `gegl:posterize` 一样是 hidden 算子。所以「用 `gegl:gegl` 代替图编辑器」在 GIMP 内不成立，这个空白是真空。
- **中文内容**：见下。

## B 站实况

抓了八组关键词，结论出奇一致：

- 最高播放仍是 **12.5 万**，一条 85 分钟的 GIMP 合辑
- 搜「GIMP 3」，最高 **4,131**（2 分钟的版本介绍）；讲 GIMP 3 变化的只有 **1,842**
- 搜「GEGL」：**0 条**相关
- 搜「GIMP 木偶变形」：全是 PS 和物理液化，没有一条讲 GIMP 侧的变形工作流
- 霸榜的是 `Matrix云课堂` 的 GIMP 2.10 搬运教程

也就是说：**中文圈在「GIMP 3 + GEGL + 插件开发」这一格，基本是空的**。不是没人看，是没人讲。

## 结论

生态比预想的挤，但挤在四个地方：PS 调整的移植、单效果滤镜、AI 往返、批处理。空的地方也很明确：几何与透视、蒙版精修、可视化、以及全部中文内容。

所以我们的定位不该是「比谁滑杆多」——那场仗 hexsian 已经赢了。该比的是**可验证性**：每支算子有回归断言、每个公式有出处、每个数字能复现。前面那 5431 条断言不是装饰，它是这个仓库唯一别人懒得抄的东西。

顺带一句：`pictonode` 那个 2018 年的节点式图像编辑器，站点已经关了。说明「节点式」这个想法有人试过、没走通。这不代表不该做，只代表做的时候要回答「为什么这次能成」。
