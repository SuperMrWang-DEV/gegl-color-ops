# gegl-color-ops

[![GIMP 3](https://img.shields.io/badge/GIMP-3.x-5C5543?logo=gimp&logoColor=white)](https://www.gimp.org/)
[![GEGL 0.4](https://img.shields.io/badge/GEGL-0.4-2C4C6B)](https://gegl.org/)
[![License: GPL-3.0-or-later](https://img.shields.io/badge/license-GPL--3.0--or--later-blue)](LICENSE)
[![Operations](https://img.shields.io/badge/operations-56-brightgreen)](#算子清单)

一组自研的 GEGL 颜色算子（GIMP 3 的滤镜内核），共 **56 个**，统一 `lb:` 命名空间，
在 GIMP 里收在菜单栏顶层的 **SuperMrWang** 菜单下（和「颜色」「图层」平级）。算法按公开公式与可观察的行为实现，
不含任何商业软件的代码或素材；文中出现的产品名仅用于说明某个算子参照了哪种行为，
与各厂商无隶属关系（详见文末「版权与商标」）。

> **在线版**：<https://superMrwang-dev.github.io/gegl-color-ops/> —— 每个算子一篇
> 算法说明（含参数、实测误差、示例图），Retouch 下的插件也各有一篇，另有一个
> **博客**栏目写长文（为什么这么实现、哪里踩过坑，中英双版），首页直接下载免编译包。
> 站点由 `python tools/site_build.py` 从 `ops/*/README.md`、`tools/plugin_docs.py`
> 与 `tools/site/blog/*.md` 生成到 `docs/`，不用手写。

每个算子都是单文件 C（含 `#ifdef GEGL_PROPERTIES` 段），直接编译成 GEGL 插件模块，
可作为非破坏性 fx 挂在图层上。本仓库是唯一源码工程：一次编译出全部算子。

```bash
git clone https://github.com/SuperMrWang-DEV/gegl-color-ops.git
cd gegl-color-ops
./build.sh && ./install.sh --verify     # 需要 GIMP 3 自带的 GEGL 开发头文件
```

```
gegl-color-ops/
├── build.sh              # 一键编译（gcc，跨平台）
├── install.sh            # 编译 + 安装到 GEGL 用户插件目录（可选 --verify）
├── meson.build           # 等价工程，供 Linux/macOS 或 CI 使用
├── common/config.h       # 所有算子共用的版本宏 / GETTEXT_PACKAGE
├── ops/<算子名>/          # 每个算子一个目录：<算子名>.c + 原始说明 + 截图
├── plugin/blend/      # Python 插件：应用图像/计算的完整复刻版（四种落地：选区/通道/灰度层/图层 alpha）
├── plugin/gray-mask/  # Python 插件：灰度图层 → 选区 / Alpha 通道（已下线，仅留回归）
├── plugin/layer-to-selection/ # Python 插件：右键任意图层 → 选区
├── plugin/layer-to-channel/  # Python 插件：右键任意图层 → Alpha 通道（恒为灰度）
├── plugin/channel-to-mask/   # Python 插件：右键任意图层 → 把选中的通道挂成图层蒙版
├── plugin/convert/           # Python 插件：通道/选区/蒙版/路径 十二向互转 + 路径转位图（零参数）
├── plugin/max-min/           # Python 插件：最大值（膨胀）/ 最小值（腐蚀），半径 1–100
├── plugin/split-channels/    # Python 插件：右键任意图层 → 一次拆出 R/G/B/Alpha 四条通道
├── plugin/curves/            # Python 插件：RGB 曲线对话框（curves.py），外加五个色彩空间的分色曲线
│   ├── curves.py             #   曲线对话框（五种空间，含 Tile all channels 平铺视图）
│   ├── lab/lab-split-curves/ #   每个色彩空间一级子目录，里面是该空间的分色曲线插件；
│   ├── lch/lch-split-curves/ #   HSV / LCh / HSL / Lab / HSI 分量分层 + 曲线（菜单 Curves）；
│   ├── hsv/hsv-split-curves/ #   菜单里两条：· single = 一层数据图三条曲线，
│   ├── hsl/hsl-split-curves/ #   · multi = 两三张分量层走原生分量混合模式（HSI 只有 single）
│   ├── hsi/hsi-split-curves/ #   安装时仍平铺成 plug-ins/<插件名>/，GIMP 运行时不受影响
│   └── presets/curves-presets/ # 曲线预设：26 个常用形状做成菜单，点一下挂到图层
├── plugin/frequency-separation/ # Python 插件：高低频磨皮（低频 + 高频两层，合成即原图）
├── plugin/dodge-burn/        # Python 插件：双曲线磨皮（提亮 / 压暗两层，黑蒙版）
├── plugin/neutral-grey/      # Python 插件：中性灰磨皮（50% 灰 + 柔光）
├── plugin/channel-smooth/    # Python 插件：蓝通道磨皮（蓝通道突变找瑕疵，高斯模糊层 + 瑕疵蒙版）
├── plugin/smart-smooth/      # Python 插件：智能磨皮（YCrCb 肤色选区 + 纹理蒙版 + 五官护栏）
├── plugin/surface-blur/      # Python 插件：表面磨皮（双边滤波保边，可只磨皮肤/整层）
├── plugin/texture-restore/   # Python 插件：质感还原（磨皮后叠回细纹理，毛孔留、痘印压）
├── plugin/three-band/        # Python 插件：三频分离（低频色调 + 中频光影 + 高频细节，恒等）
├── plugin/highpass-sharpen/  # Python 插件：高反差保留锐化（高通+叠加，只锐边缘，蒙版保护皮肤）
├── plugin/split-tone/        # Python 插件：分离色调（暗部/亮部两色轮 + 平衡/过渡，非破坏滤镜）
├── plugin/observe/           # Python 插件：观察层六种（黑白 / 陡峭 / 波浪 / 饱和 / 阈值 / 海报化）
├── plugin/histogram-scope/   # Python 插件：九个色彩空间的直方图 + 取色联动
├── plugin/color-scope/       # Python 插件：色彩空间示波器（像素 → Lab 点云，可拖拽旋转 + 聚类命名）
├── plugin/super-palette/     # Python 插件：超级色板（常驻面板，选一个基色铺出整套同色系，点一下换前景色）
├── plugin/ring-palette/      # Python 插件：环形色板（色相环取色，一整套同气质颜色摆回环上，拖动旋转换色系）
├── plugin/luminosity-mask/   # Python 插件：明度蒙版七条通道（亮部/暗部各 3 档 + 中间调）
├── plugin/ai-frequency-separation/ # Python 插件：高低频磨皮（AI 预修，两层内容 = 参考图）
├── plugin/ai-dodge-burn/     # Python 插件：双曲线磨皮（AI 预修，蒙版已预涂）
├── plugin/ai-neutral-grey/   # Python 插件：中性灰磨皮（AI 预修，灰层已反解）
├── plugin/alpha-curves/      # Python 插件：通道 → Alpha + 一条可编辑的 alpha 曲线（菜单 Mask）
├── plugin/lens-correction/   # Python 插件：镜头校正（畸变 k1/k2 + 暗角 + 横向色差，一次重采样）
├── plugin/clarity-dehaze/    # Python 插件：清晰度 / 去朦胧（中频对比 + 暗通道先验，一个算子两个滑块）
├── plugin/sky-replace/       # Python 插件：一键换天（泛洪认天空 + 边缘去污 + 影调匹配 + 前景重打光）
├── plugin/black-white/       # Python 插件：黑白（六色权重转灰 + 色调，13 组预设）
├── plugin/channel-mixer/     # Python 插件：通道混合器（3×3 混合矩阵 + 偏移 + 单色，6 组预设）
├── plugin/photo-filter/      # Python 插件：照片滤镜（滤镜色正片叠底 + 密度 + 保留明度，18 色）
├── plugin/color-equalizer/   # Python 插件：色彩均衡器（darktable Color Equalizer 风格：三条长条 × 8 节点，色相 / 饱和度 / 明度，取色自动对齐，复用 lb:lch-pull）
├── plugin/hsl-bands/         # Python 插件：HSL 八段色相（RAW 编辑器风格：红橙黄绿青蓝紫洋红八段各记一套 H/S/L，一次改一段，色相带预览叠加结果，复用 lb:hsl-bands）
├── plugin/gradient-map/      # Python 插件：渐变映射（非破坏性：读 GIMP 自带渐变列表，采样成色标存进 lb:gradient-map 活滤镜，随 XCF 保存）
├── plugin/gradient-editor/   # Python 插件：渐变编辑器（PS 风格色标/不透明度标，自绘色带，存进 GIMP 用户渐变目录的原生 .ggr 并刷新列表）
├── plugin/agx/               # Python 插件：AgX 色调映射（原色内缩 → 对数曝光 + S 曲线 → 保色相 → 外扩；四预设 / 八滑块 / 自绘真实曲线，非破坏活滤镜）
├── plugin/replace-color/     # Python 插件：替换颜色（取样色 + 模糊度在 CIELAB 圈选区，只改选区色相 / 饱和度 / 明度；色带显示取样→结果，非破坏活滤镜）
├── plugin/point-color/       # Python 插件：点颜色（RAW 编辑器风格：取样色 + 色相 / 饱和度 / 明度 三轴范围 + 平滑度圈选区，只改圈内三轴偏移；色带显示取样→结果，非破坏活滤镜）
├── plugin/tricks/            # Python 插件：六个图层配方（红外 / 线稿 / 漂白 / 柔光 / 插画 / 褪色胶片）
├── plugin/levels/            # Python 插件：色阶（PS 版式：输入三框压在直方图上、输出两框压在渐变条上，拖手柄不打滑块；可平铺所有通道）
├── plugin/levels-lab/        # Python 插件：Lab 色阶（L / a / b 各五个字段，与 levels 同一套版式）
├── plugin/levels-lch/        # Python 插件：LCh 色阶（L / C / H）
├── plugin/levels-hsl/        # Python 插件：HSL 色阶（H / S / L）
├── plugin/levels-hsb/        # Python 插件：HSB 色阶（H / S / B）
├── plugin/levels-hsi/        # Python 插件：HSI 色阶（H / S / I）
├── plugin/levels-hsy/        # Python 插件：HSY 色阶（H / S / Y）
├── plugin/levels-cmyk/       # Python 插件：CMYK 色阶（C / M / Y / K 四块印版）
├── plugin/filter-graph/      # Python 插件：滤镜栈图（常驻面板，把当前图层的非破坏滤镜画成一条链）
├── dist/                 # 编好的模块，给不想编译的人直接下载（windows-x64 / linux-x64）
├── tools/                # 测试图生成、逐算子冒烟、对照表、文件头重排、注释双语化
├── tools/site/           # 站点样式源（生成时拷进 docs/assets/）
│   ├── blog/             #   博客长文正文（中文），英文在 en/blog/
│   └── en/               #   算子文章与博客的英文正文
├── tools/plugin_docs.py  # 六十二个插件页的正文与卡片文案（plugins/<slug> 文章页用）
├── docs/                 #  GitHub Pages 站点（tools/site_build.py 生成，别手改）
│   ├── plugins/          #  六十二个插件各一篇（菜单结构、原理、用法、实测）
│   └── blog/             #  博客长文（中英双版、带目录）
├── build/                # 编译产物（build.sh 生成，可随时删）
└── LICENSE               # GPL-3.0
```

## 直接下载（免编译）

不想装工具链的，[`dist/`](dist/README.md) 里已经是编好的模块：

| 系统 | 取这个 | 放到 |
|---|---|---|
| Windows x64（整包） | [`docs/download/gegl-color-ops-windows-x64.zip`](docs/download/) | `%LOCALAPPDATA%\gegl-0.4\plug-ins` |
| Linux x86_64（整包） | [`docs/download/gegl-color-ops-linux-x64.zip`](docs/download/) | `~/.local/share/gegl-0.4/plug-ins` |
| Windows x64（单个） | `dist/windows-x64/*.dll` | 同上 |
| Linux x86_64（单个） | `dist/linux-x64/*.so` | 同上 |

放完重启 GIMP。平台要求（glibc 版本之类）、每个文件对应哪个滤镜、怎么校验，
见 [`dist/README.md`](dist/README.md) 与 `dist/manifest.csv`；重新打包用
`python tools/make_dist.py`。

Python 插件走另一条线，两种取法都行：

- **整包（推荐）**：[`gegl-color-ops-plugins-windows-x64.zip`](docs/download/) /
  [`gegl-color-ops-plugins-linux-x64.zip`](docs/download/)——全部插件（一个插件一个 `.py`）
  连同它们依赖的模块都在里面。
- **单装**：`docs/download/gegl-color-ops-plugin-<名字>.zip`，一个插件一个包。

两种包都**自带插件内部用到的算子模块**（`lb:hsv-dual` 这类，放在 `modules-<平台>/`），
不用再单独找算子。`.py` 放进 GIMP 的 `plug-ins`，附带的模块放进 GEGL 的
`gegl-0.4/plug-ins`——两个目录不同，包内 `安装说明.txt` 分步写了。

> 三个平台现在都是齐的：算子包 78 个模块（Windows `.dll` / Linux `.so` /
> macOS arm64 `.dylib`），单个插件包里也按 `modules-windows-x64` /
> `modules-linux-x64` / `modules-macos-arm64` 三个目录给全。五个
> **Split (Curves)** 插件在 Linux 和 macOS 上装完即用，不用自己编。
> `hsl-bands`（2026-11-18 由 `hsl-seven` 改名）在三个平台上都在包里。
> 旧的 Linux / macOS 快照停在 2026-11-19（47 个模块），缺的是那之后新增的
> 锐化 / 杂色 / 置换 / 观察层那一批，重下一次整包即可。

## 算子清单

菜单名（`gimp:menu-label`）只留主名，**不带括号**——括号会把 GIMP 的菜单/选项面板撑宽。
模型或来源这类信息写进 `description` 和本表最后一列，不塞进名字。

| GEGL id | 菜单名 | 完整标题 | 组 | 类型 | 作用 |
|---|---|---|---|---|---|
| `lb:hue-saturation` | Hue/Saturation | Hue/Saturation | Color | Point | HSL 色相/饱和度/明度（明度混白黑、饱和度相对缩放，PS 公式），主控 + 六区间独立调 |
| `lb:hue-saturation-basic` | Hue/Saturation (Basic) | Hue/Saturation (Basic) | Color | Point | 三滑杆公式：色相旋转、饱和度相对缩放（s/(1−x)）、明度向白/黑混合；逐码对拍参考实现 |
| `lb:hue-range-basic` | Hue Range (Basic) | Hue/Saturation Range (Basic) | Color | Point | 色系范围：六色系四柄色条（内二柄全选、外二柄线性过渡），范围内按权重缩放应用色相/饱和度/明度；与上一个串联即「主控 + 分色系」 |
| `lb:hsl-bands` | HSL 8 Bands | HSL 8 Bands | Color | Point | 八段色相（含洋红）各调 H/S/L，RAW 编辑器 风格 |
| `lb:gradient-map` | Gradient Map | Gradient Map | Color | Point | 明度经任意色带映射（stops 串存滤镜，非破坏性）；亮度源 luma / Lab L* / avg，线性 / 平滑插值，反转与强度 |
| `lb:agx` | AgX | AgX Tone Mapping | Color | Point | AgX 色调映射：原色内缩 → 对数曝光 + 缩放 sigmoid 三段曲线 → 编码域饱和度 / 保色相 → 外扩；曝光、白/黑点 EV、对比度、toe/shoulder、原色内缩、强度 |
| `lb:replace-color` | Replace Color | Replace Color | Color | Point | Photoshop 替换颜色：取样色 + 模糊度在 CIELAB 圈出 soft 选区（ΔE76 + smoothstep），只改选区色相 / 饱和度 / 明度；alpha 不动 |
| `lb:point-color` | Point Color | Point Color | Color | Point | RAW 编辑器 点颜色：取样色 + 色相 / 饱和度 / 明度 三轴独立范围窗口（梯形 + smoothstep）+ 平滑度，只改选区内三轴偏移；alpha 不动 |
| `lb:channel-mixer-plus` | Channel Mixer Plus | Channel Mixer Plus | Blend | Point |经典图像编辑器通道混合器 + 通道 offset + 单色模式 |
| `lb:channel-range-to-alpha` | Range → Alpha | Channel Range to Alpha | Mask | Point | 通道数值区间 → alpha（混合颜色带） |
| `lb:max-min` | Maximum / Minimum | Maximum / Minimum | Mask | Area | 形态学最大值（膨胀）/ 最小值（腐蚀）：邻域取极值，方窗可分离 O(n)、圆盘 O(n·r)；u8/u16/float 各自在原生精度里比较，不换算色彩空间 |
| `lb:cmyk-primary-correction` | CMYK Primary | CMYK Primary Correction | Color | Point | 可选颜色：九组色域各存一份 C/M/Y/K，同时生效 |
| `lb:color-balance` | Color Balance | Color Balance | Color | Filter |经典图像编辑器色彩平衡：三区间指数相乘合成一条逐通道曲线，单段残差 0.30 码 |
| `lb:color-grading` | Color Grading | Color Grading | Color | Point | RAW 编辑器 颜色分级：阴影/中间调/高光/全局四轮盘 + 明度 + Blending/Balance，按亮度分带（模型对齐，未逐码标定） |
| `lb:color-lookup` | Color Lookup | Color Lookup | Blend | Filter |经典图像编辑器颜色查找：按 .cube 3D LUT（可带 1D shaper）查表，三线性 / 四面体可选 |
| `lb:match-color` | Match Color | Match Color | Color | Composer |经典图像编辑器匹配颜色：Lab 统计迁移（Reinhard），亮度/颜色强度/渐隐/中和 |
| `lb:colorize-hsl` | Colorize | Colorize | Color | Point |经典图像编辑器色相/饱和度「着色」实测复刻：扔掉原有 H/S，只留输入 L 的单色调，残差 0.03 码 |
| `lb:color-mask-select` | Mask by Color | Color Mask Select | Mask | Point |经典图像编辑器色彩范围：高光/阴影/中间调按「阈值 + 容差」实测复刻（平均 2.1 码），色系/自定色走容差窗 |
| `lb:lab-levels` | LAB Levels | LAB Levels | Levels | Filter | LAB 三通道各自黑白场 + 伽马，a/b 绕中性轴分段 |
| `lb:hsl-levels` | HSL Levels | HSL Levels | Levels | Filter | HSL 三分量色阶，色相按弧环形重映射 |
| `lb:hsb-levels` | HSB Levels | HSB Levels | Levels | Filter | HSB（HSV）三分量色阶，S/B 是 HSV 语义 |
| `lb:lch-levels` | LCH Levels | LCH Levels | Levels | Filter | CIE LCh 的 L/C/H 色阶，调色度不串色相 |
| `lb:cmyk-levels` | CMYK Levels | CMYK Levels | Levels | Filter | CMYK 四版墨量色阶（babl 分色，非 ICC） |
| `lb:hsi-levels` | HSI Levels | HSI Levels | Levels | Filter | HSI 三分量色阶，I 取三通道均值 |
| `lb:levels` | Levels | Levels | Levels | Point |经典图像编辑器色阶：复合 + R/G/B 四组输入黑/灰/白场与输出黑白场，0–255 刻度；gamma 方向经公开实测点验证（154@0.46→84、200@1.646→220） |
| `lb:exposure` | Exposure EV | Exposure EV | Tone | Filter |经典图像编辑器曝光：EV、偏移、伽马；整数图走伽马域、浮点图走线性域，按输入精度自动选路 |
| `lb:rgb-domain-grayscale` | Black & White | Black & White | Tone | Point |经典图像编辑器黑白：六色权重转灰 + 可选着色 |
| `lb:min-mid-max` | Min / Mid / Max | Min / Mid / Max | Tone | Point |三通道排序后取 min / mid / max / span，或两段加权混合：`1/1` 得 max（HSV 的 V）、`0.5/0.5` 得 (max+min)/2（HSL 的 L）、`0/0` 得 min、`1/0` 得 mid；黑白三段分解的原语。**不是** `lb:max-min`（那个吃两张图取大取小） |
| `lb:vibrance-hyper` | Natural Saturation | Natural Saturation | Color | Point | LAB 自然饱和度：色度双曲蒙版 + 肤色保护窗 + 色域收敛不扭色相 |
| `lb:vibrance` | Vibrance | Vibrance | Color | Point |经典图像编辑器自然饱和度实测复刻：ΔS = A(v)·S^p·(1−S)^q，叠红带与亮度项，16 位标定；只管饱和度，色温色调由 `lb:color-temperature-tint` 独立承担 |
| `lb:brightness-contrast` | Brightness/Contrast | Brightness/Contrast | Tone | Point |经典图像编辑器亮度/对比度实测复刻：新版两条曲线族查表 + 旧版闭式（pivot 89、b 夹 ±100） |
| `lb:xyz-multiply` | Photo Filter | Photo Filter | Blend | Point | **即经典图像编辑器照片滤镜**（实测复刻）：滤镜色在 D50 XYZ 域正片叠底，密度 + 保留明度（W3C SetLum）；不保留明度档 ≤0.71 码 |
| `lb:shadows-highlights` | Shadows/Highlights | Shadows/Highlights | Tone | Filter |经典图像编辑器阴影/高光实测复刻：边缘感知邻域亮度决定提亮提多少，含色调宽度、颜色、中间调对比度、修剪黑白。**不推荐日常使用（慢）**：半径 30 时每像素约 1.4 µs，2048×1536 默认参数净耗时 0.7 s，交互拖滑杆会卡；整体明暗请用 `lb:levels` / `lb:lab-levels`，见 `ops/shadows-highlights/.discouraged` |
| `lb:color-temperature-tint` | Color Temperature & Tint | Color Temperature & Tint | Color | Point | 经典图像编辑器 2026「色彩与自然饱和度」里的色温 / 色调：冷↔暖、绿↔洋红，中性灰跟着偏色、黑白不动 |
| `lb:apply-image` | Apply Image | Apply Image | Blend | Composer |经典图像编辑器应用图像：aux 层按 26 种混合模式压到本层，可只作用单通道；加法/减法带 缩放(1..2)/补偿值(±255)；源层没盖到和透明的地方原样输出 |
| `lb:calculations` | Calculations | Calculations | Blend | Composer |经典图像编辑器计算：两路通道混合出灰/alpha 蒙版，双源可各自反相；加法/减法带 缩放(1..2)/补偿值(±255)；源 2 透明处蒙版为 0 |
| `lb:gray-to-component` | Gray To Component | Gray To Component | Component | Point | 分量灰度 → 彩色编码：把 `component-extract` 出来的灰度层编成「携带该分量」的彩色，分量混合模式才读得出来。分量曲线插件的旧版靠它做编码；现在五个插件都直接走 dual / compose，它更像一件独立工具（手工搭分层时仍有用） |
| `lb:hsl-dual` | HSL Dual Extract | HSL Dual Extract | Component | Point | HSL 分量曲线的提取器：一张图同时携带三分量（R = 饱和度、G = 明度、B = 色相/360）。S 与 L 耦合，必须同时读到才能精确换回 HSV 的 S/V；`HSL Split (Curves)` 的第一道滤镜 |
| `lb:hsl-compose` | HSL Compose | HSL Compose | Component | Point | HSL 分量曲线的合成器：把（R = S、G = L、B = H/360）的数据图还原成真实 HSL 色。babl 做转换，与 GIMP 自己的 HSL 同口径，往返 0.00001 码 |
| `lb:lab-dual` | Lab Dual Extract | Lab Dual Extract | Component | Point | Lab 分量曲线的提取器：R = a、G = b、B = L*，一张图带齐三个分量（a/b 归一化到 0…1，中性灰落在 0.502）。a 与 b 是直角坐标，没有可借的分量混合模式，只能联合算出颜色；`Lab Split (Curves)` 的第一道滤镜 |
| `lb:lab-compose` | Lab Compose | Lab Compose | Component | Point | Lab 分量曲线的合成器：把（R = a、G = b、B = L*）的数据图还原成真实 Lab 色。babl 的 `CIE Lab float`（D50）做转换，与 GIMP 的 Lab 空间同口径，浮点往返 0.010 码 |
| `lb:hsv-dual` | HSV Dual Extract | HSV Dual Extract | Component | Point | HSV 分量曲线的提取器：R = 饱和度、G = 明度、B = 色相/360，一张图带齐三个分量（babl `HSVA float`，0…1 归一化）；`HSV Split (Curves)` 的第一道滤镜 |
| `lb:hsv-compose` | HSV Compose | HSV Compose | Component | Point | HSV 分量曲线的合成器：把（R = S、G = V、B = H/360）的数据图按 HSV 定义算回真实色，浮点往返 0.0002 码 |
| `lb:lch-dual` | LCh Dual Extract | LCh Dual Extract | Component | Point | LCh 分量曲线的提取器：R = L*/100、G = C*/140、B = 色相/360（babl `CIE LCH(ab) alpha float`，D50）。彩度量程取 140，sRGB 最饱和的纯蓝 133.8 也装得下；`LCh Split (Curves)` 的第一道滤镜 |
| `lb:lch-compose` | LCh Compose | LCh Compose | Component | Point | LCh 分量曲线的合成器：把（R = L、G = C、B = h）的数据图乘回物理量再转 RGB，与 `lb:lch-levels` 同一套 Lab 口径，浮点往返 0.0005 码 |
| `lb:hsi-dual` | HSI Dual Extract | HSI Dual Extract | Component | Point | HSI 分量曲线的提取器：R = 饱和度、G = 强度、B = 色相/360。色相用 HSI 自己的余弦角（与 HSV 的参数角最多差 1.117°）；`HSI Split (Curves)` 的唯一一道提取器 |
| `lb:hsi-compose` | HSI Compose | HSI Compose | Component | Point | HSI 分量曲线的合成器：把（R = S、G = I、B = H/360）的数据图按余弦式逆变换还原成真实色，与 `lb:hsi-levels` 共用 common/color-levels.h 里那份 HSI |
| `lb:clarity-dehaze` | Clarity & Dehaze | Clarity & Dehaze | Color | Filter | 中频局部对比（相对增益 + tanh 压过冲 + 中间调权重）与暗通道去雾（窗口 min filter、直方图估大气光、t 夹 [0.12,1]、可选饱和补偿）。先去雾再清晰度；两个强度都 0 时走恒等快路径 |
| `lb:color-warp` | Colour Warp | Colour Warp | Color | Point | Lab 位移场：按 `w = s + (1−s)·exp(−(ΔE/σ)^p)` 把源色推到目标色，附近颜色跟着走、远处按「随动范围」跟一部分（0 = 只有源色动，100 = 全部颜色等量平移）。推进量 100 逐位落点，保留明度只动 a/b；半径与两色距离之比决定云宽，`α(1−s) > 1.166σ/d` 起折返 |
| `lb:orton` | Orton Glow | Orton Glow | Color | Area | 奥顿效果：模糊副本先乘「压白点」再叠回去。滤色 `out = a + k·b·(1−a)`（闭式就是「把 a 朝 1 推 k·b」）、柔光、乘法三种；`cap = 100` 是原始配方，暗房版欠曝那张底片，相当于 60–80，暗部就不会跟着抬 |
| `lb:lens-correction` | Lens Correction | Lens Correction | Distort | Filter | 镜头校正三项：Brown–Conrady 径向畸变（k1·r² + k2·r⁴，半对角线归一化、四角 r=1）、径向暗角（强度/中点/羽化）、横向色差（红蓝各按角落像素偏移，绿不动）。一次重采样；自动缩放按 1/(1+k1+k2) 兜住四角；几何全关时走拷贝快路径（1600×2400 纯暗角 0.05 s） |
| `lb:displace` | Displace | Displace | Distort | Composer | 按位移图重采样：一张 RGBA 图同时给 X/Y（R/G），位移图不乘 alpha，覆盖不到的像素原样输出，单位可按长边百分比，五种越界策略，默认 nohalo 不振铃 |
| `lb:unsharp-mask` | Unsharp Mask | Unsharp Mask | Sharpen | Area | PS「USM 锐化 / 智能锐化」等价：σ ≤ 4 用真高斯、更大退化为三次盒式（O(n)）；数量/半径/阈值齐备，外加把结果夹到原图 3×3 极值的光晕抑制 |
| `lb:k-sharpen` | K Channel Sharpen | K Channel Sharpen | Sharpen | Area | 只锐化黑版：`K = 1 − max(R,G,B)` 做 USM，再按 `(1−K')/(1−K)` 把 RGB 缩回去。缩放三通道用同一系数，HSV 色相与饱和度逐位不动，彩色边缘不出彩边（回归里拿逐通道 USM 做对照，USM 推走十几度）|
| `lb:multi-sharpen` | Three-Scale Sharpen | Three-Scale Sharpen | Sharpen | Area | 三档频率分别给量：细节 0.8 px / 结构 3 px / 大对比 24 px，`V' = V + Σ aᵢ(V − blur(V, rᵢ))` 再按 `V'/V` 缩放 RGB，色相饱和度逐位不动。三档加性叠加，`aᵢ = 0` 即关掉该档；σ ≤ 4 真高斯、更大走三次盒式 |
| `lb:bleach-bypass` | Bleach Bypass | Bleach Bypass | Color | Point | 漂白：去色副本（`(max+min)/2`，即 PS 的去色命令）用叠加叠回原图，再按最终饱和度整体收灰。**褪色集中在高光**——三通道都 <0.5 时 overlay 严格保饱和，暗部留色、高光发白，正是银盐堆在高光的样子 |
| `lb:skin-mask` | Skin Mask (R−G) | Skin Mask (R−G) | Mask | Area | `R−G` 通道差做皮肤蒙版：信号跟皮肤透光度走而不跟曝光走，所以暗部不漏（实测明度掉 55% 蒙版只掉 35%）。Lab 色相窗排掉橙与品红、按彩度淡入免得灰区乱切，成品盒式柔化 |
| `lb:band-pass` | Band Pass | Band Pass | Sharpen | Area | 只留一段空间频率：频率 f 对应半径 60/f 像素（越大越细），带宽按倍频程。三条高斯相减出零均值带通，输出可选「带（灰底）/ 模糊侧 / 原地锐化」。频率分离的中间层，Affinity 有、PS 与 GIMP 都没有 |
| `lb:add-noise` | Add Noise | Add Noise | Noise | Filter | PS「添加杂色」等价：高斯 / 均匀、可单色、按行播种所以分带不影响结果，同种子逐位可复现 |
| `lb:reduce-noise` | Reduce Noise | Reduce Noise | Noise | Area | PS「减少杂色」等价：sigma 滤波（Lee），只平均与中心相近的邻居，强度 / 保留细节 / 每通道可调，边缘不动 |
| `lb:chroma-denoise` | Chroma Denoise | Chroma Denoise | Noise | Area | 亮度/色度分开降噪：色度走 L 引导的 guided filter（大半径糊 a/b，但不跨亮度边缘串色），亮度走 sigma。方框均值用滑动窗前缀和，O(1) 每像素，半径开到 40 也不变慢 |
| `lb:wavelet-denoise` | Wavelet Denoise | Wavelet Denoise | Noise | Area | à trous 平稳小波（B3 样条，不下采样所以平移不变）：细节层用 NeighShrink 按 3×3 邻域能量收缩——硬边九宫格都大所以保住，噪声能量低所以归零。σ 用中位数绝对偏差估，512 桶直方图 O(n) |
| `lb:nlm-denoise` | Non-local Means Denoise | Non-local Means Denoise | Noise | Area | 非局部均值（Buades 2005）：搜索窗里找相似块加权平均，块距离只走 L 省三分之二算力，exp 走 256 项查表 + 提前终止。保重复纹理（砖墙/草地/头发），慢是设计的一部分 |
| `lb:dust-scratches` | Dust & Scratches | Dust & Scratches | Noise | Area | PS「蒙尘与划痕」等价：取阈值内邻居的中值，中心自己不入集合，所以孤立灰尘被抹掉而真实边缘不动 |
| `lb:layer-style` | Layer Style (live) | Layer Style (live) | Layer | Area | PS 图层样式：十个效果（投影 / 内阴影 / 外发光 / 内发光 / 斜面和浮雕 / 光泽 / 三种叠加 / 描边）全在一个算子里，挂在图层滤镜栈上——改滑杆实时重算，参数随 XCF 存盘、重开还能改，原像素一个字节不动。`plugin/layer-style` 的 UI 只对应这一条算子（预览/结果同一实现），还带 15 个预设 |
| `lb:dither` | Dither | Dither | Pixel | Filter | 误差扩散抖动：Floyd–Steinberg / Atkinson / Sierra Lite / Burkes / Stucki / Jarvis，外加 Bayer 4×4 / 8×8、白噪声与纯阈值。2–16 级，灰阶 / 双色 / 彩色三种输出；误差在 sRGB 编码值上扩散，开 `linear` 会变成物理正确但发闷的版本 |
| `lb:equations` | Equations | Equations | Pixel | Filter | 给每个像素写公式：四个通道各一条表达式，可引用 r/g/b/a、坐标 x/y、尺寸 w/h、归一化 u/v，31 个函数（sin…fbm）。编译成 RPN 栈指令，逐像素一次数组遍历。Affinity 独有的滤镜，PS 与 GIMP 都没有等价物 |
| `lb:procedural-texture` | Procedural Texture | Procedural Texture | Pixel | Filter | 用公式长纹理：同一个引擎，但忽略输入像素，四通道全从坐标算。noise / cell / fbm / turb 四种噪声，scale 定「多少像素一个单位」，seed 换一张纹理而不是平移。Affinity 的 Procedural Texture |
| `lb:puppet-warp` | Puppet Warp (live) | Puppet Warp (live) | Distort | Filter | 木偶变形的**非破坏**版：钉子串挂在图层滤镜栈上，MLS（相似/仿射）与 ARAP 三档解算，钉子上严格插值、影响圈外逐字节恒等；对话框点应用只写滤镜参数，重跑会把钉子读回来接着拖。破坏性的 Python 版见 `plugin/puppet-warp` |
| `lb:mesh-warp` | Mesh Warp (live) | Mesh Warp (live) | Distort | Filter | 自由变形的**非破坏**版：FFD + 双三次 Bezier 面片，一个 `mesh` 串挂在滤镜上，Newton 反解格内参数、把手自动限幅；重跑对话框从滤镜读回网格。破坏性的 Python 版见 `plugin/mesh-warp` |

| `lb:lab-curves` | LAB Curves | LAB Curves | Curves | Point | LAB 三通道各一条任意曲线：L 管明暗、a/b 管色轴，**动 L 不带动色偏**。单调三次插值（Fritsch–Carlson），不过冲 |
| `lb:lch-curves` | LCh Curves | LCh Curves | Curves | Point | LCh 三通道各一条曲线：改彩度不串色相。**色相是偏移曲线**（0.5 = 不偏，水平线换高度即整体旋转），环形上不留接缝 |
| `lb:hsv-curves` | HSV Curves | HSV Curves | Curves | Point | HSV 三通道各一条曲线；babl 内部量程是 0…1（不是 0–360/100）。色相同样走偏移曲线 |
| `lb:hsb-curves` | HSB Curves | HSB Curves | Curves | Point | HSB 三通道各一条曲线；HSB 与 HSV 同义（B 就是 V），复用 HSVA 格式与同一套 0…1 量程 |
| `lb:hsi-curves` | HSI Curves | HSI Curves | Curves | Point | HSI 三通道各一条曲线；babl 没有 HSI 格式，算子在 RGB 域逐像素按 color-levels.h 的余弦式色相直接换算 |
| `lb:hsy-curves` | HSY Curves | HSY Curves | Curves | Point | HSY 三通道各一条曲线；babl 没有 HSY 格式，算子在 RGB 域按六扇区 + Rec.601 亮度直接换算 |
| `lb:cmyk-curves` | CMYK Curves | CMYK Curves | Curves | Point | CMYK 四版各一条曲线，可只改一版的形状（色阶只能改黑白场）；babl 分色，非 ICC |

每个算子的算法说明、参数含义见 `ops/<算子名>/README.md`（原始文档）。

**三个双输入算子**（`apply-image` / `calculations` / `displace`）除 `input` 外还有一个
`aux` pad。三者都是 composer，但基类不同：`apply-image` 要按源图层的大小和位置决定
「这块有没有东西可混」，所以用 `GeglOperationComposer`（`process` 拿到的是
`GeglBuffer`，可以 `gegl_buffer_get_extent(aux)`）；`calculations` 输出的是整幅蒙版，
缺的源按黑算，用开销更小的 `GeglOperationPointComposer` 就够；`displace` 同样要
extent 来判断位移图盖到哪（盖不到的地方原样输出），并且要自己建 sampler，也只能用
`GeglOperationComposer`。

`apply-image` 的「有没有东西可混」分两层看：extent 是粗筛（图层盖到哪），源像素的
alpha 是细筛（这块地方真有像素吗）。抠图层的透明洞里 RGB 是 0，只看 extent 会把洞
一起乘黑——就是「相交区域里本不该动的地方也变了」。

`calculations` 输出的是蒙版，没有「原图」可保留，所以源 2 的 alpha 直接当覆盖率乘在
结果上：透明处蒙版为 0（不选中），半透明柔边按比例衰减。两个算子的判据一致——源层
没有像素的地方不让它的 RGB 0 参与运算，区别只在落点（保留原值 / 归零）。

**加法/减法的 缩放/补偿值**：与经典图像编辑器一致，混合模式选 加法
（Linear Dodge）或 减法 时，公式变为 `结果 = (A ± B) / 缩放 + 补偿值`，缩放
1.0..2.0、补偿值 ±255（8bit 口径，内部归一化）；其余模式这两个参数被忽略。
共享内核 `common/blend.h` 的 `lb_blend_separable` 统一收 `scale/offset` 两个
参数，GEGL 算子、ctypes C 内核和纯 Python 后备三条路径同源。

- GIMP 里 aux 由滤镜对话框的输入选择器指定（GIMP 3 会打印 `aux_label` 的名字）；
  这类滤镜**只能合并应用**，不能做非破坏性 fx，是 GIMP 目前的限制。
- aux 没接时自动退化为「源 = 本图」，此时等于同图内做通道混合——计算最常用的场景。
- gegl 命令行不支持双输入，测这两个算子要用 `build/auxrun`（`./build.sh` 顺带编译，
  源码见 `tools/auxrun.c`）。

### Python 插件版：plugin/blend

GEGL 算子只接住了像素计算那一半；**输入选择**（任意打开图像的任意图层/通道、
遮罩指向第三张图）和**结果落地**（直接生成选区/新建 Alpha 通道）是插件 API 的
主场。`plugin/blend` 是一对 Python-Fu 插件，把经典图像编辑器对话框完整搬过来：

- 菜单标签分开写，算子与插件一眼可辨：插件是 **应用图像（UI）…**
  （`Apply Image (UI)…`）/ **计算（UI）…**（`Calculations (UI)…`），位于
  **SuperMrWang → Blend → Apply Image / Calculations**；GEGL 算子保持
  **Apply Image** / **Calculations** 原名。文档各有一页：
  `docs/plugins/apply-image.html`、`docs/plugins/calculations.html`
- **PS 版式对话框**（与 Photoshop 的 图像 → 应用图像 / 计算 同序）：
  - 应用图像四区：**源**（图像 / 图层 / 通道 / 反相）→ **混合**（26 种混合模式
    中文显示名 · 不透明度 · 保留透明区域 · 缩放 / 补偿）→ **蒙版**（启用蒙版 ·
    来源 通道 / 图层蒙版 / 选区 · 反相；勾选才启用）→ **结果**（目标通道 RGB/R/G/B/Alpha ·
    输出 写入当前图层 / 新建灰度图层）
  - 计算五区：**源 1**、**源 2**（各自 图像 / 图层 / 通道 / 反相）→ **混合** →
    **蒙版** → **结果**（写入 选区 / 新建 Alpha 通道 / 新建灰度图层 /
    写入图层 Alpha；范围 整幅图层 / 仅选区；同时载入为选区）
- **实时预览**：对话框右侧竖排三个独立预览区——**通道预览**（源通道，计算为源 1 / 源 2）、
  **结果预览**、**蒙版预览**（启用蒙版后显示，未启用显示提示）；顶部 `Preview on canvas`
  （默认勾）在目标图层上方挂一条临时预览层，改任一控件约 0.14 秒后刷新；关掉开关或关窗即移除，
  原图层像素不动
- **蒙版来源**：通道（任意打开图像的图层 / 通道）、图层蒙版（下拉列出所有打开图像里带蒙版的图层）、
  选区（当前活动选区，没有选区时按全选 = 蒙版全白）；PDB 追加 `mask-source`（0 通道 / 1 图层蒙版 / 2 选区）
- **像素值蒙版（Pixel Value Masks）**：`SuperMrWang → Mask → 像素值蒙版…`，
  借 TK9 Multi-Mask 的 UI 流程与源分类，**核心算法为「水漫金山法」（黑白点水位 +
  smoothstep 岸坡），与 TK9 的幂次自乘不同，详见插件页对照表**：
  8 种源（明度 / RGB / 色相 / 饱和度 / 自然饱和度 / alpha）、
  12 档预设 + 黑白点与自羽化、第二蒙版加减交并差计算器、4 种输出；
  预览与正式执行共用浮点像素计算，PDB `lb-plugin-pixel-value-mask(image, drawable, params, output)`
- **混合范围曲线（Blend Range Curve）**：`SuperMrWang → Mask → 混合范围曲线…`，
  借鉴 Affinity「Blend Ranges」用曲线控制可见度：横轴源色调、纵轴可见度，
  PS 四段滑杆只是 6 点折线特例；左键加点 / 拖动、右键删点，线性 / 平滑两档
  （平滑走公共曲线内核 Fritsch–Carlson），第一版为 Source 单曲线；
  5 种源、11 个预设、4 种输出，PDB `lb-plugin-blend-range-curve(image, drawable, params, output)`
- **组合面板（Combo）**：`SuperMrWang → Tools → Combo`，六组共 55 个一键按钮
  （图层 / 选区 / 蒙版 / 变换 / 图像 / 颜色），每步一个 undo group；PDB 用 `action` 字符串调用
- 源可以是任意打开图像的任意图层；通道含 Gray/R/G/B/Alpha/图层蒙版
- **源通道反相**（应用图像）：勾上「反相」或 PDB 传 `invert-source`，先把源通道
  按 255 − 值 翻面再混合（加在 apply-image 参数表末尾，保持旧脚本按位置传参不错位）
- 混合模式选 加法/减法时多出 **缩放（1.0..2.0）与 补偿值（-255..255）**
  两个输入框，其余模式自动变灰；GEGL 算子同名参数 `scale`/`offset`
- 计算结果四选一：活动选区 / 新建 Alpha 通道 / 新建灰度图层 / 写入图层 alpha
- 计算多两个开关：
  - **Range（计算范围）**：`Whole layer` 整幅图层 / `Selection only` 只算当前
    选区——选区外结果归零（=不选中），灰度图层在选区外透明；没有选区时退回
    整幅。批处理参数 `scope`（0/1）
  - **Load result as selection（同时载入为选区）**：结果写成通道/灰度图层/
    图层 alpha 的同时，把同一份灰度也载入为活动选区，一步到位。批处理参数
    `load-selection`。已经存在的灰度图层可以用 layer-to-selection 插件的
    **SuperMrWang → Convert → Layer → Layer to Selection** 事后转
- 写入通道/灰度图层时会**临时挂起当前选区**（shadow buffer 的合并会遵守选区，
  否则新通道在选区外是黑的），写完后按需恢复旧选区或换成新结果
- 像素内核 `tools/blend_core.c` 编成 `blend_core.dll` 由 ctypes 调用，公式
  直接 include `common/blend.h`——**GEGL 算子与 Python 插件保证同一结果**；
  没有编译产物时自动退化为纯 Python（一致但慢）

```bash
./install-plugin.sh          # 装到 %APPDATA%/GIMP/3.x/plug-ins，重启 GIMP 生效
```

交互模式弹自定义对话框；批处理可用注册参数（`blend` 0..25 按经典图像编辑器顺序、
`source-image`/`source-layer` 等，见 `do_create_procedure`）。

### Python 插件版：plugin/gray-mask（已下线）

曾经把「灰度图层 → 选区 / Alpha 通道」压成两个菜单项（`Grayscale Layer to
Selection` / `to Channel`），但实现是复制/粘贴，比 `plugin/layer-to-selection`、
`plugin/layer-to-channel` 弱：彩色图层不按亮度转、不挂起选区、偏移图层也处理不
干净。2026-11-18 起菜单项撤掉，功能由那两个插件接管（它们同样吃灰度层，而且
更快），`SuperMrWang → Convert` 下不再出现名字相近的两套条目。

源码和 `tools/check_gray_mask.py`（8 条行为断言，跑在 gimp-console 的
python-fu-eval 里，不要求插件已安装）保留着，作为那条复制/粘贴链的回归；
要恢复菜单就删 `plugin/gray-mask/.disabled` 再跑 `./install-plugin.sh`。

### Python 插件：plugin/layer-to-selection 与 plugin/layer-to-channel

**右键点哪个图层，就把它转成选区或通道。** GEGL 算子跑完常常留下一张灰度图，
往后的用途无非两种：当蒙版用（选区）或留档复用（通道）。原生流程要点四步
（复制 → 建通道 → 粘贴 → 蒙版转选区），这个插件一步完成，而且不要求图层是
「纯灰度」：

- 入口：**图层右键 → SuperMrWang**，也挂在 **SuperMrWang → Convert** 下
- `Layer to Selection`：通道可选 **Gray（亮度）/ R / G / B / Alpha**，可选四种
  组合方式（替换/加/减/交）与反相
- `Layer to Channel`：**恒为灰度**——彩色图层先按亮度转灰度，灰度图层原样，
  再把这些灰度值写成通道值（黑=不选中、白=完全选中）。没有「取 R 通道」这类
  选项，避免拿到单色通道而不是明暗。可反相、可自定义通道名，建好会在状态栏
  提示通道名
- 直接读图层 buffer（不走复制粘贴），**比画布小、带偏移的图层**只在自己
  位置生效，界外不选中
- 灰度内容走零拷贝的通道切片快捷路径；彩色图层的 Gray 才复制一份做
  `desaturate`（babl 的 `Y' float` 是 HSL 明度——纯红会读成 0.51，不是亮度）；
  临时图层用完就删，并把活动图层还给原来选中的那个
- 图层组没有自己的像素，会明确报错提示先合并组

`plugin/gray-mask`（已下线）当年走复制/粘贴、会带上图层蒙版等显示效果；这两个
插件读原始像素、更快，现在「灰度图 → 蒙版」只剩这一条路。

回归：`tools/check_layer_to_mask.py`（23 条断言：灰度值、反相、偏移图层、
彩色亮度、四个单通道、通道值/名字/反相、**彩色图层转通道得到的是亮度而不是
R 通道**、**有选区时转通道不被截断**、四种组合方式）。

### Python 插件：plugin/convert（十二向转换 + 路径转位图）

```
SuperMrWang → Convert → Channel    Channel to Selection / to Mask / to Path
                      → Selection  Selection to Channel / to Mask / to Path
                      → Mask       Mask to Channel / to Selection / to Path
                      → Path       Path to Selection / to Channel / to Mask / to Bitmap
                      → Layer      Layer to Channel / Layer to Selection / Split Channels
图层右键 → SuperMrWang → Convert → Channel / Selection / Mask / Path / Layer（同样按起点分组）
通道右键 → SuperMrWang → Convert（以通道为源的三项，平铺）
路径右键 → SuperMrWang → Convert（以路径为源的四项，平铺）
```

**只是原生方式的便捷实现**：不新增任何算法，十二个方向全部转调 GIMP 自带的 PDB 过程，
所以结果与手点原生菜单逐位相同；插件的作用只是把散在四处菜单、要跨三四步的动作收成一次点击。

**一个插件，十三个过程，全部零参数。** 通道、选区、蒙版、路径四者两两互转，每条路一个菜单项，
点下去直接执行，不弹参数框——源都从上下文取：

| 方向 | 源 | 落点 |
| --- | --- | --- |
| 通道 → 选区 | 通道面板里右键点中的那条（否则取面板选中的、或图里唯一的） | 像素选区 |
| 选区 → 通道 | 当前选区（**没有选区 = 全选**） | 新建通道 `Selection` |
| 通道 → 蒙版 | 同上 | 选中图层的蒙版（多选则每个都挂） |
| 蒙版 → 通道 | 选中图层的蒙版 | 新建通道 `<图层名> Mask` |
| 选区 → 蒙版 | 当前选区 | 选中图层的蒙版 |
| 蒙版 → 选区 | 选中图层的蒙版 | 像素选区 |
| 路径 → 选区 | 路径面板里右键点中的那条（否则取面板选中的、或图里唯一的） | 像素选区 |
| 选区 → 路径 | 当前选区 | 新建路径 `Selection` |
| 路径 → 通道 | 同上 | 新建通道 `<路径名>` |
| 通道 → 路径 | 同「通道 → 选区」 | 新建路径 `Channel <通道名>` |
| 路径 → 蒙版 | 同上 | 选中图层的蒙版 |
| 蒙版 → 路径 | 选中图层的蒙版 | 新建路径 `<图层名> Mask` |
| 路径 → 位图 | 矢量图层 / 路径 | 矢量图层：按它自己的填充与描边渲染，**替换**原层；裸路径：新建像素图层（前景色填充，裁到路径外接框） |

原生那些路散在四个地方（选择菜单、通道右键、图层面板右键、路径右键），其中**「蒙版 → 通道」
根本不存在**，只能先蒙版到选区再选区存通道；**「通道 / 蒙版 ↔ 路径」**同样没有直连。
这里把它们都做成一步。

**前十二个方向都转调原生过程，结果逐位一致**；第十三个是唯一真·新建像素的：

- **路径 → 位图**（`Path to Bitmap`）有两种来源：
  - **矢量图层**（GIMP 3.2 的 `GimpVectorLayer`）：它自己有填充色、描边色和线宽，所以
    按它**自己的样子**渲染成一张同尺寸位图，**替换掉原来那一层**——一层进、一层出，
    不会按前景色另造一张盖上去。实现上 GIMP 没有「把矢量图层降级」的 API
    （`rasterize()` 只刷新渲染缓存、类型仍是矢量；`Layer.flatten()` 也不降级），
    所以读缓存 → 写进新 RGBA 层 → `image.remove_layer()` 摘掉原层。
  - **裸路径**：路径只存几何、不带填充色和线宽，所以替它选了「用前景色填内部」这一种
    落笔方式，与原生「编辑 → 用前景色填充路径」同义（原生那条内部也是先转选区再填，
    边缘同样一像素过渡）。新图层只做路径外接框那么大、偏移对回原位，栅格化一个
    24×24 的图标不会顺手生成一张 4000×3000 的空图层。要线稿（描边）而不是实心形状时，
    用原生「编辑 → 描边路径」。

其余十二个不碰像素缓冲：通道 / 路径转选区走
`gimp-image-select-item`，选区存通道走 `gimp-selection-save`，选区建蒙版走
`create_mask(SELECTION)`，选区描路径走 `plug-in-sel2path`（「选择 → 路径」背后那个过程）。
「通道 ↔ 蒙版」「通道 / 蒙版 ↔ 路径」原生没有直连，就按原生的两步走，中间都经选区这一站。

因此中间灰带着原生那点漂移：默认 8 位图上，通道 128 进选区读回 **188**，选区 128
存通道读回 **55**；而选区 ↔ 蒙版原生自己会换算，那一对不漂。32 位线性精度的图像上
通道本身就存线性值，那六个位图方向都不漂。这是刻意的——要的就是「原生怎样就怎样」。
路径方向跟着这条链走：通道 → 路径是先变成 188 的选区再描轮廓，轮廓落在 50% 等值线上。

三个注意点：

1. **没有选区时先按全选处理**（原生过程没有选区会拒绝执行），通道名 `Selection`；
2. **已有蒙版先丢掉再新建**，结果与原生新建逐位一致，重跑即刷新；
3. **路径这一站有损**：它只有几何、没有 alpha，「位图 → 路径」会把羽化、渐变、抗锯齿
   的边缘压成硬边界（原生 To Path 也一样）；「路径 → 选区 / 通道 / 蒙版」出来也是
   干净的硬边。路径重名自动加序号，重跑不覆盖旧路径。

回归：`tools/check_convert.py`（72 条断言，每个方向都拿原生 PDB 的结果当基准逐位
比较；另覆盖 32 位线性精度、偏移图层、多图层、已有蒙版重建、无选区、三种错误分支，
以及路径六向、羽化过路径的硬边化、路径取源兜底、重跑命名，和「路径 → 位图」的
裁切/偏移/与原生逐位一致）。
`tools/check_convert_pixels.py` 是加严版：0–255 全幅渐变、整幅 4096 像素逐像素比，
u8 与 32 位线性各跑一遍十二向，要求偏差为 0（24 项）。

### Python 插件：plugin/max-min

```
SuperMrWang → Mask → 最大值 / 最小值（UI）
图层右键 → SuperMrWang → Mask → 最大值 / 最小值（UI）
```

Photoshop「最大值 / 最小值」的等价物：最大值＝膨胀（亮区外扩、吞掉暗处小点），
最小值＝腐蚀（亮区收缩、啃掉残留白边）。

**这个功能 GIMP 3 已经没有了**：`gegl:dilate` / `gegl:erode` 属于 GEGL 的
workshop 算子，官方 Windows 构建没编进去，`plug-in-dilate` 也在 2.10 之后移除
（本机 3.2.8 上三条都验过：`gegl --list-all` 空、PDB 查不到、DLL 里没有字符串）。
所以这里用的是本项目自己的算子 `lb:max-min`，不是转调原生。

| 参数 | 范围 | 说明 |
|---|---|---|
| 模式 | 最大值 / 最小值 | 膨胀 / 腐蚀 |
| 半径 | 1–100 px | r=1 即 3×3，边缘向外长一圈（与 PS 同语义） |
| 形状 | 方形 / 圆形 | 方窗 (±r, ±r) / 圆盘；对应 PS 的方形度 / 圆度 |
| 影响 alpha | 默认关 | PS 同样不动图层透明度 |

挂载方式按目标分两路：

- **图层** → 非破坏滤镜，参数随时改、可以关掉；
- **蒙版 / 通道** → 直接写像素（GIMP 3 的蒙版没有滤镜栈：往蒙版 append 一条滤镜，
  API 不报错但渲染不受影响），靠撤销退回。

彩色图上会出现紫边——PS 也是逐通道取极值，这是语义的一部分。要没有偏色就把目标
换成蒙版、通道或灰度层。

回归：`tools/check_max_min.py`（27 项，对 O(r²) 暴力实现逐位比，u8/u16/f32 ×
方/圆 × 三档半径，含跨分带与超图半径）、`tools/check_max_min_plugin.py`（12 项，
PDB / 滤镜挂载 / 蒙版写像素 / 错误分支）。

### Python 插件：plugin/channel-to-mask

```
图层右键 → SuperMrWang → Mask → Channel to Mask...
通道右键 → SuperMrWang → Mask → Channel to Mask...（点的哪条就用哪条）
```

**只是原生方式的便捷实现**：像素仍由 GIMP 自己的 `gimp-image-select-item` 与
`create_mask(SELECTION)` 产生，插件只负责把它们串起来、再加一个反相。

**它是 `layer-to-channel` 的反向。** 那个把图层压成通道，这个把通道挂回图层当蒙版。
GIMP 自带的「从通道取蒙版」藏在 **图层 → 蒙版 → 添加图层蒙版 → 通道**，弹窗里
还得再挑一次通道，而且一次只管一个图层。这里只补三件事：

- **从右键进来**：点哪个图层就给哪个挂蒙版；图层面板多选时逐个挂上同一份内容
- **可反相**：按通道的补集遮罩，省掉「先反相再挂」那一步
- **可刷新**：图层已有蒙版时先丢掉旧的再新建，结果与原生新建逐位一致

通道取「通道面板里右键点中的那条」，没有的话依次退到面板里选中的、图里唯一的，
也可以填名字指定。灰度值就是遮罩强度：
黑遮住、白露出、中间灰半透明。偏移的小图层不用管——蒙版跟图层同尺寸，取的是
画布上同位置的通道值。

**数值与原生逐位一致**（`tools/check_channel_to_mask.py` 拿原生结果当基准比对）。
GIMP 3 没有「通道直接建蒙版」的入口，原生用户只能走「通道 → 选区 → 选区建蒙版」，
本插件走同一条路、调同一个 `create_mask(SELECTION)`。所以中间灰也照样带原生的漂移：
8 位图上通道 128 建出来的蒙版是 **188**，32 位线性精度则不漂。反相在原生里没有对应
动作，做法是清掉选区再整块反相。

回归：`tools/check_channel_to_mask.py`（21 条断言，跑在 gimp-console 的
python-fu-eval 里，不要求插件已安装）。

### Python 插件：plugin/split-channels

**一个图层拆成多条通道。** 和 `layer-to-channel` 是一对：那个把整层压成**一条**
灰度通道，这个保留**分量本身**、一次出多条。

- 入口：**SuperMrWang → Convert → Layer → Split Channels**，也挂在图层右键同一个位置
- 默认拆 **R / G / B / Alpha** 四路，命名「图层名 R」「图层名 G」「图层名 B」
  「图层名 Alpha」；同名通道已存在自动加序号，不覆盖已有内容
- 灰度图 R = G = B，拆三路是三条一样的通道，没有意义——这种图只出 **Gray**，
  带透明才多一条 Alpha；彩色图关掉「含 Alpha」就只出三路
- 拆完把**源图层隐藏**（不删除），画布上直接看到结果，想对照点回眼睛即可；
  「隐藏源图层」关掉则原图与通道并存
- 通道恒为**画布大小**：比画布小、带偏移的图层，没盖到的区域补黑，不会出现
  「通道跟着图层尺寸走、贴上去错位」
- 一次读完整层数据再按分量切片，不是每路读一遍 buffer；600 万像素拆四路约 0.9 秒
- 写通道前先挂起选区，否则 shadow buffer 的 merge 会被选区截断，通道只有
  选区内有内容

两个插件都在通道面板里产出，可以并存。回归：`tools/check_split_channels.py`
（31 条断言：四路内容与源图层同名通道逐项相等、灰度图只出 Gray、无 alpha
图层不出 Alpha、偏移图层外部补零、有选区时通道不被截断、前缀与重名序号）。

### Python 插件：plugin/alpha-curves

**把透明度本身当曲线来画。** GIMP 的曲线工具有 Alpha 通道，但它只能调「已经
存在的透明度」——曲线看不到红通道是多少。这个插件把两步都挂在图层上，都是
非破坏滤镜：

1. `1 · 通道 → Alpha` —— `lb:channel-range-to-alpha`，四个滑块拉到
   `l1=0 / l2=255 / r1=r2=255`，斜坡占满全程，退化成「alpha ← 通道值」；
2. `2 · Alpha 曲线` —— `gimp:curves`，通道 = Alpha，**一条普通的曲线**。

位置：**SuperMrWang → Mask → Alpha Curves (UI)**，或图层右键 →
SuperMrWang → Mask。参数两项：源通道（gray / R / G / B / LAB L·A·B /
alpha）与初始形状（auto / band 梯形 / identity / soft）。

曲线能画成任意一维映射，所以梯形只是其中一种形状；`lb:channel-range-to-alpha`
的四滑块仍然有用——它一步就能把通道变成 alpha，而曲线必须先把通道搬进 alpha。

两条滤镜是**乘**的关系：`alpha = 原 alpha × 曲线(通道值)`，与算子一致；
原图不透明时就是 `曲线(通道值)`。选 `alpha` 作源通道时只挂第 2 条，纯调现有
透明度。实测：恒等曲线与通道值差 ≤ 0.01 码、RGB 零改动；梯形曲线与
`lb:channel-range-to-alpha` 逐像素一致（0.0005 码）。回归
`tools/check_alpha_curves.py` 32 项。

### Python 插件：plugin/color-range

**色彩范围的真对话框。** 算子 `lb:color-mask-select` 的参数是 GEGL 静态属性：
高光、阴影、中间调各有一组限值，GIMP 的通用对话框会把四根 0–255 的滑杆一起
摆出来，而且切换「选择颜色」时一根都不动。这个插件用 GTK 自己搭界面，按模式
换参数页：

| 模式 | 界面上的参数 | 默认 |
|---|---|---|
| 红 / 黄 / 绿 / 青 / 蓝 / 洋红 | 颜色容差、最低彩度 | 50 / 0 |
| 自定颜色 | 取色按钮、容差、最低彩度 | 纯红 / 50 / 0 |
| 高光 | 范围、容差 | **192** / 50 |
| 阴影 | 范围、容差 | **64** / 50 |
| 中间调 | 范围下限、范围上限、容差 | **64 / 192** / 50 |

公共的羽化（10）、反相、红色叠加预览在各页之外。切换模式只换页，每页自己
记住自己的值。像素运算仍由 `lb:color-mask-select` 完成——壳只决定「哪个模式
显示哪几根杆、从多少起步」，所以两条入口算出的像素一致。

拖参数时画面是红色叠加实时预览（60 ms 内合并重算）；「确定」先关叠加再合并，
红色不会烤进图层，蒙版写进 alpha；「取消」撤掉整条预览滤镜，连中途补上的
alpha 都有回滚。与算子版本的区别是**一次性应用**——想随时回改就用菜单里的
算子挂成非破坏滤镜。

位置：**SuperMrWang → Mask → Color Range (UI)**，或图层右键 → SuperMrWang。
回归 `tools/check_color_range.py`（40 项：十个模式的默认值、对话框各页取值、
切模式不串值、合并后不留滤镜、RGB 零改动、高光/阴影两端方向、无 alpha 自动补、
图层组被拒）。

### Python 插件：plugin/export-lut（把滤镜栈烘成 3D LUT）

`lb:color-lookup` 是「读 .cube」，这一支是反过来：把当前图层挂着的非破坏
滤镜栈，烘成一个 .cube。调好的色就能脱离工程单独走——给视频、给别的图、
给别的软件。

位置：**SuperMrWang → Export → 3D LUT…**，或图层右键。
参数三项：LUT 尺寸（17³ / 33³ / 65³）、输出路径；对话框顶部把栈里的算子
列出来，看邻居像素的那几个标成「近似」。

做法与两份公开实现一致：

| 参考 | 拿它的什么 |
|---|---|
| RawTherapee `CubeLUT`（PR #7676「Add .cube LUT support and HALD/.cube LUT export」） | 单位图布局：宽 size²、高 size，像素 `(x=g·size+r, y=b)` 编码 `(r,g,b)/(size-1)`；整条管线过一遍后按红变化最快吐出 |
| OpenColorIO `FileFormatIridasCube::bake()` | `.cube` 表头与条目顺序（`LUT_3D_SIZE`、6 位小数、R 最快 B 最慢） |

管线换成 GIMP 的图层滤镜栈：复制一份图像 → 只留目标层 → 铺上单位图 →
按栈底到栈顶 merge 掉每个 `DrawableFilter` → 读回像素。原图一个字节都不动。

两个坑（都写进了回归，别再踩）：

1. **merge 顺序**。`get_filters()` 从栈顶往下给，而 GIMP 先算栈底；照列表
   顺序 merge 等于把整条链倒着跑，实测差 0.8 个色阶。必须 `reversed()`。
2. **精度不能动**。曾经为了躲 8bit 量化把副本转成浮点，结果管线语义变了：
   8bit 每一级都 clamp 到 0…1，浮点不会，负的 a/b 会一路带到下一级，同一份
   栈能差出 0.8。原图层什么精度就按什么精度烘。

限制：只有逐像素算子能被 LUT 完整表示。模糊、降噪、USM、置换、
木偶/自由变形、图层样式、最大最小值、多输入算子会变成近似（界面会标）。
33³ 三线性的格间误差实测最大 0.040（近黑折点处），格点位置 ≤ 1.5 码。
图层有蒙版时会先在副本上摘掉——蒙版会让滤镜只作用在一部分像素上，
那样烘出来没有意义。

回归 `tools/check_export_lut_gimp.py`（33 项：单位图布局、恒等栈、单滤镜
逐格对账、三滤镜串联 vs 直接过栈、.cube 格式、空间算子识别、空栈报错、
原图不被改、8bit/浮点各自对账、用 `lb:color-lookup` 贴回后差几个码）。
对话框截图 `tools/shot_export_lut.py` → `tools/site/plugin-shots/export-lut/`。

### Python 插件：plugin/observe（观察层六种）

修图前先看清问题，比什么都省时间。六种观察层各一个菜单项，
`SuperMrWang → Observe`，**零参数、点了就建**：

| 菜单项 | 挂的滤镜 | 看什么 |
| --- | --- | --- |
| 黑白 | `gimp:desaturate`（**明度**） | 明暗结构、脏点、凹凸、色块的明度差 |
| 陡峭曲线 | 曲线 S 形，中间调斜率约 2.3× | 细微色斑、肤色不匀 |
| 波浪曲线 | 去色 + 锯齿曲线（四个峰谷） | 色带、断层、渐变里的台阶 |
| 饱和度 +100 | `gimp:hue-saturation` | 泛红、色偏、色块边界 |
| 阈值 | 去色 + 硬阶梯（切点 = 中位数） | 灰尘、痘印、小污点（最狠的一层） |
| 海报化（4 级） | `gimp:posterize` | 大块边界、渐变是否干净 |

生成的是**副本 + 图层滤镜**，不是改像素：参数随时能改（右键副本 → 图层 → 滤镜），
删掉整层就干净，原图层一个像素都没动。相当于 GIMP 3 里的调整图层——GIMP 没有
独立调整层，但图层滤镜是等价的，代价是得先复制一层。

三个实现上的坑，都写进注释和回归了：

1. **阈值不能写死 0.5**。偏暗的图（夜景、深色截图、欠曝照片）整张都在 0.5 以下，
   切出来是一块纯黑。按图层亮度**中位数**切（`gimp-drawable-histogram` 的第三个
   返回值，0…255 刻度），黑白天然各半。
2. **也别用 `gimp:threshold`**。它的 `low` / `high` 语义和界面上那两个滑块不一致：
   实测 `low == high`（想切得干脆）整片变黑，区间收窄切点还会飘。改成曲线做一个码
   宽的硬阶梯，切点就是中位数，行为确定。
3. **波浪和阈值先转灰**。直接对彩色图操作，等值线带上各通道的色相（紫绿蓝环），
   判断「这块肤色不匀」反而更难；三通道各自过切点还会让阈值图变成彩色。

回归：`tools/check_observe.py`（57 条，真 GIMP 内跑：六个过程都注册、只多一层副本、
插在原层正上方、原层像素逐位不变、每个滤镜挂得上、六种效果的方向对——去色后三通道
相等、陡峭曲线暗部更暗亮部更亮、波浪出现反向台阶、阈值只有两种值且暗图也切得开、
海报化每通道不超过 4 级）。

### Python 插件：plugin/histogram-scope（直方图观察）

同一张图切到九个色彩空间看分布：RGB、HSV、HSL、HSI、HSY、Lab、LCh、XYZ、CMYK。
菜单：`SuperMrWang → Observe → 直方图观察…`。

为什么需要它：RGB 里挤成一团的两块颜色，到 Lab 的 a\* 轴上可能是分开的；HSL 里
明度全堆在 50% 附近，换到 HSV 就散开了。这些差别靠原图看不出来，靠一条直方图也
看不出来，得能当场换空间。

几处不显然的地方：

1. **同一个 256 桶，九个空间的上限差三个数量级**。RGB 是 0…255，Lab 的 L\* 是
   0…100、a\*/b\* 是 ±128，HSL 的 S 是 0…100，XYZ 的纯白只有 0.8249（D50 白点，
   不是 1）。统一按 0…1 分桶，Lab 的 a\*/b\* 会挤成中间一根柱子；统一按 0…255，
   XYZ 的高光端会突然归零。每个分量必须带自己的量纲。
2. **取色联动要求 RGB 和分量来自同一次缩放**。分两次读即使尺寸相同，重采样也不
   保证逐像素一致，桶里的像素索引就会和颜色对不上。所以 `mask_io.read_drawable_formats`
   一次复制、一次缩放、按多个 babl 格式读。
3. **色相是环，不是线**。mean / SD 走环形统计（单位向量合向量的方向与长度），
   中位数和分位数在环上没有定义、显示「—」。线性统计会把 350° 和 10° 平均成
   180°——正好是反色。直方图本身仍把环摊成一条线，所以红色处必然断开。
4. **CMYK 走 ICC**。四个版没有 alpha，分色由 GIMP 里配置的 CMYK profile 决定，
   换一个 profile 同一张图的直方图形状就会变。
5. **从观察直接到编辑（ACR 式）**。勾上 Edit，直方图底部浮出黑／灰／白三角，拖它们
   就改当前空间的色阶，主画布实时跟随、松手落成一条可编辑活滤镜（能被「以插件界面
   编辑」重新打开）。跟随当前空间：Lab 页挂 `lb:lab-levels`、HSV 页挂 `lb:hsb-levels`，
   XYZ 没有算子所以只读。映射层 `plugin/_shared/hist_edit.py` 把九个空间的分量翻译成
   算子的属性名和 `value_range`：RGB 用 `in_low/in_high` + 通道前缀、Lab 的 L 是大写、
   a\*/b\* 输入黑白场收在 ±120、LCh 的 C\* 只到 132——写错一个，GEGL 会整条丢弃参数、
   画面纹丝不动。

回归：`tools/check_hist_space.py` 145 条（纯 Python）/ 176 条（带 numpy，含两路
对拍）+ `tools/check_hist_edit.py` 681 条（编辑映射，纯 Python）+
`tools/check_histogram_scope_gimp.py` 192 条（真 GIMP，九空间采样、取色、环形统计、
插入图层尺寸、拖手柄改色阶并落成可编辑滤镜、XYZ 只读）。

### Python 插件：plugin/color-scope（色彩空间示波器）

Photoshop 那个「颜色与色调示波器」的样子：一团能拖能转的三维点云，外面套一个歪的
虚线框，旁边几块色卡标着「深青绿 36.7%」。菜单：`SuperMrWang → Observe →
色彩空间示波器（Lab 点云）…`。

做的事其实很朴素——**每个像素在 CIELAB 里就是一个点**。横的是 a\*（绿–品红），
竖的是 L\*（明暗），进出屏幕的是 b\*（蓝–黄）。一张图往这个空间里一撒，立刻能
回答两个问题：这张图到底占了色域的哪一块？是哪几个颜色在撑画面？

几处不显然的地方：

1. **那个虚线框本来就该是歪的**。sRGB 立方体的 8 个顶点转到 Lab 之后不再是立方体
   （明度走立方根，色度两轴的缩放也不一样），连出来是上宽下窄的斜盒子。照着画才
   对，画成正方体反而假。12 条棱每条还要细分成 8 段：RGB 里是直线，Lab 里是弯的。
2. **点必须按深度排序、半透明叠加**。两万个 1 像素的点，远的先画、每个 20% 不透明
   度，密集处自然叠亮，稀疏处露出颗粒——那种「云」的质感是叠出来的，不是加滤镜。
   乱序画或者不透明，密集区就是一坨实心色块。
3. **正交投影，不用透视**。透视会让近端撑得比远端大一圈，整个盒子像被拉歪。参考图
   用的也是正交。
4. **取色别在原始尺寸上做**。1600×2400 是 380 万像素，Lab 转换在 GIMP 的 Python 里
   （没有 numpy 时）要好几秒。先让 GIMP 把图层缩到 480 长边（`gimp-layer-scale`，
   毫秒级），再抽样到一万八千点。
5. **百分比按全部像素算，不按抽样点算**。为了让暗部有点而做分层抽样，占比就偏了。

聚类用 Lab 里的 k-means，质心再拿去找最接近的中文色名（表里 57 条，从墨黑到藕荷，
按 hex 写、运行时转 Lab，比手填 Lab 好维护）。命名比聚类难：距离上最近的色名读
起来常常别扭，所以只用公认的名字，不碰「十月金秋」这种文学名。

两个踩过的坑：

- **投影前忘了归一化**。a\* 的跨度上百、L\* 只有 0~100，直接投出去坐标被放大一百倍，
  整幅图只剩 9 个点落在画布内。`pack_norm()` 现在专门干这件事。
- **GIMP 3 的 typelib 里没有 PangoCairo**（只有孤立的 Pango 和 cairo 两个命名空间，
  中间那座桥没打包）。`gi.require_version('PangoCairo', '1.0')` 直接抛异常，
  插件连加载都做不到。文字只能走 cairo 的 toy API，字体族显式写
  `Microsoft YaHei`（可用 `LB_SCOPE_FONT` 覆盖）。

交互：左键拖 = 旋转，滚轮 = 缩放，双击 = 复位。拖动时按 1/3 抽稀画点保帧率，
松手补一帧全量。点「插入为图层」会按当前视角渲一张 600×600 盖到图上，做视频素材
直接用；`count` / `view` 两个参数能让脚本复现某个角度。

回归：`tools/check_color_scope.py`（526 条，numpy 与纯 Python 两条路各跑一遍：
Lab 白点/纯色标准值、往返、色域 12 棱 8 角、正交投影的勾股关系、旋转矩阵正交性、
深度排序方向、抖动范围、采样与自身颜色一致、k-means 能分开三团且占比和为 1、
色名表的已知色）。
`tools/check_color_scope_gimp.py`（7 条，真 GIMP 里跑：过程注册、非交互调用、
多出 600×600 一层、图层不空）。
不开 GIMP 看效果：`tools/scope_preview.py 照片.jpg 输出.png 5`。

### Python 插件：plugin/super-palette（超级色板，常驻取色面板）

PS 的色板面板之所以顺手，是因为它一直在那儿。所以这个插件做成**非模态窗口 +
单例**：点菜单打开，之后窗口就留在 GIMP 里，再点菜单只是把它提到前面 —— 画图时
摆在旁边，随时点一格换色，不用反复开关对话框。

菜单：`SuperMrWang → Tools → 超级色板…`。给一个基色，铺出 16 格（8 档明度 × 2 档
浓淡），左键设前景色、右键设背景色、Shift+左键复制 `#RRGGBB`。四种色系：单色、
类似色、互补色、三角色；数量 8 / 16 / 24 / 32。

几处不显然的地方：

1. **在 Lab 里走明度，不在 RGB 里调明暗**。RGB 里加白会跑色相（蓝变紫、红压暗变
   棕），画阴影时一眼就能看出来。Lab 把 L\*、C\*、h 拆开，沿 L\* 走才是真正的
   同色系深浅。
2. **彩度必须按色域封顶**。固定 C\* 走一遍明度，亮端暗端会撞出 sRGB 边界、被裁成
   死白死黑，最后两格糊成一片。这里对每个 (L\*, h) 二分求最大可用 C\*，再乘比例：
   两端自然收窄，中间最饱和。
3. **彩度还要跟着基色走**。只看色相、彩度拉满的话，选一个灰蓝会得到一排荧光蓝 ——
   用户认不出这是「同一个颜色」。所以先算基色的**相对彩度**（C\* ÷ 该明度下的最大
   C\*），整排等比缩放；灰基色留 25% 下限，免得整排没有色相。
4. **别用 `rgb(r,g,b)` 造 Gegl.Color**。Gegl 的默认空间是线性 RGB，`rgb(0.243,…)`
   里的数字被当线性坐标存，显示出来是 sRGB 的 0.53（135）—— 整整亮一档，整块色板
   成了另一套颜色。走 `#RRGGBB`，配合 `get_rgba_with_space()` 读回，两头都是
   sRGB 编码值。这个坑是靠「像素必须逐个等于配色结果」的断言抓出来的。
5. **单例不是洁癖，而且窗口必须让 `run()` 阻塞**。窗口引用挂在模块级 `_PANEL` 上，
   再次点菜单 `present()` 而不是新建，否则点几次就有几个面板。但更要紧的是：
   GIMP 3 把每个插件放在**独立进程**里，`run()` 一返回 GIMP 就把这个进程收掉 ——
   窗口不再收事件、不再重绘，紧接着整块消失。所以 `open_panel(block=True)` 在
   `show_all()` 之后进一个嵌套 `GLib.MainLoop()`，窗口销毁时才退出、`run()` 才返回。
   嵌套循环里 PDB 照样通（读前景色、设前景色、建色板都验过），因为 libgimp 的协议
   收发走默认主上下文，正好被这个循环驱动。
   **这个坑进程内探针抓不到**：在 python-fu 里 `import` 进来 `build_panel()` 一切都
   正常，因为那里的主循环一直在跑；只有真的从菜单点开、跑在独立插件进程里才会闪退。
   守它的是 `check_plugin_dialogs.py` 里两条源码断言（有 `GLib.MainLoop()` 且
   `block=True)`）。

非交互调用会跳过窗口，直接在图像顶部插一张色板图（每格 96px）：
`lb-plugin-super-palette(image, drawable, mode, count, from_foreground, base)`。
回归脚本就是拿它取样的 —— 断言不用截图，直接比像素。

回归：`tools/check_super_palette.py`（831 条，纯 Python：hex 往返、纯红/白/黑的
标准 Lab 值、最大彩度必须在色域内且 +1.5 出界、相对彩度跟随基色、明度阶梯严格递减、
单色色相不跑（<3°）、互补差 180°、三角差 120°、边界色不崩、配色确定性）。
`tools/check_super_palette_gimp.py`（22 条，真 GIMP：过程注册、非交互出图层、
**图层像素逐个等于配色结果**、换基色/换模式像素跟着变、前景/背景色往返）。
真窗口探针：`LB_PALETTE_ROOT=... tools/show_palette_gui.py`，会往色块发一个真的
`button-press` 事件，把前景色读回来比对，顺便截一张窗口图。

### Python 插件：plugin/ring-palette（环形色板，色相环取色）

格子色板表达不了「色相是一圈」这件事。这支把它做成极坐标：**角度 = 色相、
半径 = 彩度**，环上每一处都是一个颜色。点环上任意位置就取到那个颜色当基色，
它顺手铺出一整套同气质的颜色，再把这套颜色以圆点的形式摆回环上。按住环拖动，
整套点绕圈滑动、色相一起偏移 —— 这就是用户说的「转一下就换一套色系」。

菜单：`SuperMrWang → Tools → 环形色板…`。五种色系：马卡龙（粉彩全色相）、
莫兰迪（灰调）、单色、类似色、三角色；数量 8/12/16/24。

几处不显然的地方：

1. **半径必须是「相对彩度」，不能是 C\***。sRGB 在黄方向能给到 C*≈100，蓝方向
   只有 60。直接拿 C* 当半径，同一个半径在黄区撞出色域、在蓝区又不够艳。用
   `C* ÷ 该 (L*,h) 的最大 C*`，外圈恒等于「这条色相线的边界」，于是「点落在哪」
   和「它有多艳」永远是同一件事，点也绝不会滑出环外。
2. **半径映射要带伽马，而且必须互逆**。线性映射时灰白占掉环带一半面积，环看着
   像一张粉彩饼；用 1.6 的凹曲线，低彩度挤到内圈窄边，大部分面积才「看得出来是
   颜色」。`radius_at()` 和 `polar_of()` 必须用同一对数 —— 不互逆的话，点会从它
   自己那个颜色上滑开（这次真踩到了，靠「屏幕坐标 → 极坐标 → 屏幕坐标」的往返
   断言抓住）。
3. **环的明度不能跟色系走**。马卡龙平均 L*≈80，那个明度下 sRGB 能给的彩度只剩
   一半，环会淡成一张白饼。环是色相/彩度的地图，固定 `RING_LIGHT = 62` 最艳；
   色系自己要多亮是另一回事（`RM.SPECS` 里的 light 区间）。
4. **同色相的点会叠成一根黑棒**。单色模式 12 个点色相完全相同、半径又都按彩度算，
   12 颗珠子挤在一条射线上。所以绘制位置单独算一份：组内沿半径均匀铺开、相邻
   两个点左右交错（±6°），十二颗变成两列斜排。**数据不动**，只多出
   `draw_hue` / `draw_radius` 两个给画和命中测试用的字段。
5. **环面是缓存贴图**。180 段 × 径向 5 个插值点，按 (尺寸, 明度) 缓存。拖动旋转
   时环一格都不重画，只重画点 —— 这是拖起来顺的全部原因。段与段之间各多画
   0.25°，否则抗锯齿会在缝里渗底色，环上出现一圈放射状白线。
6. **描边色跟着点的亮度走**。粉彩点用白边会被糊成一个「白圈」，一眼看过去是
   12 个小白点；浅色点用深边、深色点用白边，才看得出它到底是什么颜色。

**环管色相，另外两轴交给两根滑块**：`明度`（-34…+22，0 = 这套色系本来的明度）
和 `饱和`（×0.45…×1.70，×1.00 = 原样）。滚轮还是照旧（Shift+滚轮 = 饱和度），
滑块和滚轮写的是同一份 `state`，滚一下滑块跟着动 —— 位置即状态，不用靠「滚了
几下」猜当前值。滑块只在拖的时候重算颜色，色数没变就不重排窗口（不然
`win.resize(1, 1)` 会让拖动发抖）。

左键点方块 → 前景色，右键 → 背景色，Shift+左键 → 复制色值。窗口非模态 + 单例，
再点菜单只是提到前面；和超级色板一样，`run()` 要在嵌套主循环里阻塞住，否则
独立插件进程会被 GIMP 收掉、窗口闪退（见上一节第 5 条）。

非交互调用跳过窗口，直接在图像顶部插一张色系方块图（每格 76px）：
`lb-plugin-ring-palette(image, drawable, mode, count, rot, chroma, from_foreground, base)`。

回归：`tools/check_ring_palette.py`（1294 条，纯 Python：极坐标往返、环带命中、
环上取色的色相与彩度、五种色系的明度/彩度/色相范围、旋转一致性与 360° 闭合、
浓淡与明度偏移、同色相点的排版不重叠、确定性）。
`tools/check_ring_palette_gimp.py`（23 条，真 GIMP：过程注册、非交互出图层、
**图层像素逐个等于配色结果**、旋转 90° 后色相真的偏 90°、前景/背景色往返）。
真窗口探针：`LB_RING_ROOT=... tools/show_ring_gui.py`，会点方块、点环、拖 40°，
把前景色和旋转角都读回来，顺便截一张窗口图。四格对照图：
`python tools/make_ring_shots.py`。

### Python 插件：plugin/luminosity-mask（明度蒙版七条）

把「哪块该亮、哪块该暗」从一个形容词变成可以随时载入的选区。一次生成七条通道，
双击任意一条就变成选区，之后曲线、色阶、锐化只作用在那一块：

| 通道 | 怎么算 | 挑出什么 |
| --- | --- | --- |
| 亮部 1（> 64） | 亮度 64–255 拉到 0–255 | 天空、受光面、白墙——所有不在阴影里的地方 |
| 亮部 2（> 128） | 128–255 | 明确的高光 |
| 亮部 3（> 192） | 192–255 | 云、灯、反光，只想动最亮那一小块时用 |
| 暗部 1（< 192） | 亮部 3 的反相 | 从阴影一直到中间调的大片区域 |
| 暗部 2（< 128） | 亮部 2 的反相 | 明确的暗部，做暗角常用 |
| 暗部 3（< 64） | 亮部 1 的反相 | 死黑，提暗部细节用这条 |
| 中间调（64–192） | 亮部 1 减亮部 3，再归一化 | 主体所在的层，两端渐隐 |

用法三步：选图层 → 点菜单项；双击通道 → 变选区；复制一层，在选区里调曲线。
要挂成图层蒙版就选中通道后右键图层（配合 `channel-to-mask`）。

三个实现上的取舍：

1. **通道，不是图层**。明度蒙版在 PS 里本来就是通道，「载入成选区」是它的用法；
   做成灰度图层每次还要多一步「图层转选区」。
2. **中间调是相减再归一化，不是相乘**。两条亮部相乘峰值只有 170 左右，蒙版灰蒙蒙；
   相减后峰值到 255、两端 0，当蒙版用时不用再补曲线。
3. **按 8 位生成**。蒙版是连续渐变，256 级在绝大多数叠加里看不出来；真遇到 16 位
   风光露台阶，可以改走 GEGL 色阶。

七条共用一次明度提取（复制 → 去色（明度加权）→ 读一遍 → 套七张映射表 → 删副本），
所以它们切自同一份亮度，不会因为算两遍而对不齐。重跑会先删掉上一批同名通道。

回归：`tools/check_luminosity_mask.py`（51 条：映射表逐值、通道数量与命名、渐变图上
的实际取值、暗部是亮部反相、中间调峰值归一化、重跑幂等、图层组被拒、无 alpha 图）。

### Python 插件：plugin/cutout（抠图 / 移除背景）

把主体从背景里抠出来，给图层加一张羽化蒙版，主体之外透明；也可以顺手垫一层纯色
（白底证件照、电商主图）或一张背景图。两条路按素材挑：

| 菜单项 | 怎么找主体 | 什么时候用 |
| --- | --- | --- |
| **抠图 / 移除背景（AI）** | 缩略图发给本机 ComfyUI 的 `RMBG` / `BiRefNetRMBG` 节点，拿回来的 alpha 当蒙版 | 头发、毛绒、玻璃、绿幕、复杂背景。单张 4~6 秒 |
| **抠图 / 移除背景（本地）** | 从四条边撒多个种子点泛洪选背景，再反选；**已有选区时直接把选区当主体**，只做收边 | 纯色、渐变、影棚白底；或先粗框再自动收边。毫秒级 |

两条路的收尾是同一段代码：蒙版 → 收缩 `shrink` 像素 → 羽化 `feather` → 图层蒙版 +
`Cutout Mask` 通道 → 按需垫背景。**都是非破坏的**：原图层像素没动，蒙版随时能改，
删掉背景层就回到透明。

三个实现上的取舍（改代码前先看这几条）：

1. **AI 的 alpha 走「临时图层 + alpha」再 `select-item`**。alpha 是缩略图尺寸
   （长边 ≤ 2048），在 Python 里插值到 4000×6000 要十几秒；建一个同尺寸临时图层
   （RGB=白、A=alpha）插进图像，让 GIMP `gimp-layer-scale` 到画布尺寸再取 alpha，
   缩放是 C 做的，Python 只搬一次 `mw×mh×4` 字节。
2. **本地泛洪必须查覆盖率**。一个点都没选中时 GIMP 不报错，选区是空的，反选之后
   变成整张图——看起来像「主体被抠成了全白」。所以边框采样点命中率 < 35% 直接报错。
3. **背景层插 `pos + 1`**。`insert_layer` 的 position 从顶部数，插在照片自己的
   position 上是插到它**上面**，会把照片整块盖住。

实测（RTX 3070 Ti，同一张 1024×1536 爆炸卷发，含模型加载、峰值显存靠轮询
`/system_stats` 记）：

| 模型 | 耗时 | 显存峰值 | 半透明像素 |
| --- | --- | --- | --- |
| RMBG-2.0 @1024 | 4.7 s | 1.7 GB | 109 万 |
| **BiRefNet-HR-matting @2048** | 4.1 s | 2.4 GB | **133 万** |
| BiRefNet_lite-2K @2048 | 21.2 s | 1.6 GB | 79 万 |

放大 2 倍看头顶散开的细丝：RMBG 成缕但偏粗，BiRefNet-HR-matting 多出一层更细更
连贯的散丝（**多约两成**），lite-2K 明显吃掉一片还更慢。主体占 59.6%，白衬衫边缘
干净；`shrink=1` 收掉模型外扩的半像素，浅底上看不到白边。本地版在 400×300 的
「白底 + 红方块」上泛洪覆盖四边 100%、主体内 255 / 四角 0，全程没有 Python 逐像素
循环。

**前提**：AI 那条要有 ComfyUI + `ComfyUI-RMBG` 节点包 + 至少一份模型
（`models/RMBG/RMBG-2.0/`，或 `models/RMBG/BiRefNet/`）。节点包不在时会直接说清装
哪个仓库，而不是把 ComfyUI 的 `node_errors` 原样甩出来。本地那条什么都不需要。

**两个节点，十六个模型。** 节点包里有老的 `RMBG`（4 个）和后来加的 `BiRefNetRMBG`
（12 个 BiRefNet 变体）。两者**接口不一样**：`BiRefNetRMBG` **没有 `process_res`
输入**，分辨率写死在模型配置里（HR / HR-matting / lite-2K 是 2048，其余 1024）。
所以 `build_cutout_workflow` 按模型名反查节点、只给 `RMBG` 传 `process_res`——
塞给 BiRefNet 节点会被 `/prompt` 的输入校验拒掉，而报错看不出是这个原因。

| 模型 | 第一次用要做什么 | 结论 |
| --- | --- | --- |
| RMBG-2.0 | 无（随节点包一起下，812 MB） | 默认，开箱即用 |
| **BiRefNet-HR-matting** | 首次下 424 MB，2048 原生 | **发丝最完整**，比 RMBG 多约两成散丝 |
| BiRefNet-HR | 首次下 424 MB，2048 原生 | 同骨干无 matting 头，边缘更硬一点 |
| BiRefNet_lite-2K | 首次下 170 MB，2048 原生 | 慢（21 s）且细丝少 27%，只在显存紧时用 |
| BEN2 | 首次下约 1.1 GB 权重 | 可用，批量快 |
| BEN | 首次下约 1.1 GB 权重（实测 8 分钟） | 可用，但没有强过 BEN2 |
| INSPYRENET | 要装 `transparent-background`（连带 onnxruntime，且默认 CPU） | 没装必炸，装了也慢；不推荐 |

**「AI 工作尺寸」对 BiRefNet 那批无效**：分辨率由模型自己定，下拉里已写在名字后面。
上传给 ComfyUI 的仍是长边 ≤ 2048 的原图，所以 2048 那三个是真的按 2048 在跑。

**matting 头给的是 254 不是 255**。实测 BiRefNet-HR-matting 的输出整张图**一个 255
都没有**，主体内部恒为 254。254/255 = 99.6%，屏幕上看不出来，但贴到深色背景上会
透出 0.4% 底色、主体轻微发灰。所以拿到 alpha 后先把 250 以上吸附成实心
（`cutout_math.snap_solid`）再转蒙版；真正的飞发丝在 30~200，一个都不动。RMBG-2.0
也有这个问题，只是只有两成像素是 254。

**2048 没想象中吃显存**：BiRefNet-HR-matting 在 8 GB 的 3070 Ti 上峰值只有 2.4 GB。
它是 CNN 骨干、注意力只在最后几层，不像扩散模型那样随分辨率平方爆掉。

插件把每个模型的代价写在选项后面，超时也会翻成「正在下约 X MB 权重」而不是
「图太大」；认得出的错误（缺包、下载失败）会附上可照抄的 pip 命令。
`python tools/check_cutout_models.py` 可以随时把模型真跑一遍对账。

回归：`tools/check_cutout.py`（113 条：种子点分布、偏移换算、alpha 残影闸、
cover 缩放、背景三选一、工作流参数、mock 端到端、节点缺失文案、模型优选项与
报错翻译、显存档位（字节→MiB、跳 CPU、缺省不猜、阈值与截断）、源码约束）+
`tools/check_cutout_gimp.py`（35 条：蒙版真的落在像素上、选区路径、三种背景、
cover 之后的尺寸与偏移、失败路径不留蒙版/选区）。

### Python 插件：plugin/select-subject（选择主体）

PS 的「选择 → 主体」只给一张合并蒙版；这个插件在 AI 认出整幅主体之后，把它
**拆成实例**：一个主体一层，全装进同一个 `Subjects` 组，各自一张蒙版。菜单：
`SuperMrWang → Mask → 选择主体（AI）…`。

五步：RMBG 软 alpha → 二值（≥128）→ 按 `gap` 腐蚀断开细连接 → 8 邻域连通域
（面积过滤 / 排序 / 截断）→ 多源 BFS 把 alpha>0 的软边按最近主体分配。
最终蒙版的值**直接取原 alpha**，所以发丝的半透明没丢，两张蒙版也不会重叠。

两种取法：

- **自动**（默认）整幅图交给 RMBG，数连通域拆开。
- **按选区**只切当前选区里的那一个。先用矩形选框圈住人再运行，插件取选区的
  **外接矩形**和 AI 蒙版求交——边界仍由 AI 给，选区只回答「是哪个人」。结果总是
  **复制一层**，原图不动。用外接矩形而不是选区形状本身，是因为随手圈的椭圆在人
  身上会收窄，直接求交会把脚尖、发梢切成一条突兀的圆弧。

| 参数 | 默认 | 调它的时候 |
| --- | --- | --- |
| 取什么 | 自动 | 两人轮廓重叠、自动拆不开 → 换「选区」，先圈住要的那个人 |
| AI 工作尺寸 | 1024（≥12 GB 显存 1536） | 原图很大、主体只占一小块时提到 1536/2048。别指望它解决「两人粘连」：1024 → 2048 实测腿宽 81 vs 83 px，精度卡在模型上限 |
| 选区留白（%） | 0 | 只对选区模式有效。切掉发梢/脚尖 → 2~5；别大到把邻居圈进矩形 |
| 分开粘连（px） | 2 | 手拉手还粘着 → 3~5；手指被啃 → 0~1。腐蚀过头会自动退回未腐蚀结果 |
| 最小主体（%） | 0.3 | 反光点/远处路人被当主体 → 调大；杯子手机被漏 → 调小。全滤掉时保底留最大那个 |
| 最多几个 | 8 | 合影人多只要前排 → 调小，按面积留最大的 |
| 羽化 | 1.5 | AI 的边本来就软，1~2 够；贴到别的图上怕剪纸感再加 |

**按显存自动选档**：注册时读一次 ComfyUI 的 `/system_stats`，把当前这块卡的显存
记下来。装不下的模型在下拉里多一句「需要约 N GB 显存」，但**不禁用**——把 AI 工作
尺寸降一档通常就能跑。同一个数字决定工作尺寸的默认值：6 GB 以下 768、8~11 GB
1024、12 GB 以上 1536（2048 留给人手动选，实测没有额外收益）。读不到显存时
（服务没起、或纯 CPU 推理）一律按 1024，不猜。

只有一个主体时**不复制**：蒙版直接加在当前图层上（和抠图一致）。两个及以上才建
`Subjects` 组（PASS_THROUGH），复制层按面积从大到小命名 `Subject 1 (57%)`，
最大的放最上面。源层保持不动，默认不隐藏——复制层在蒙版内与原图逐像素一致，
画面上看不出变化。

**为什么需要「按选区」**：两人轮廓在画面上重叠时（一个人站在另一个人身后偏一点），
alpha 连成一整块，腐蚀和分水岭都只能猜一条缝。1536×962 的四人实测：男人和女人
合并成 65%，`gap` 加到 40 都不裂，加到 52 勉强裂开但女人的腿已被腐蚀掉；再往上
（64）她的种子消失，生长阶段反而把她的区域全分给男人，又合并回去。猜边界必然
把某人的手臂切给对方，这时唯一可靠的信息是「用户圈的是谁」。

**为什么不用 SAM2 自动分割**：ComfyUI-RMBG 的 `SAM2Segment` 源码里把所有检测框的
蒙版 `np.maximum` 合成一张，拿回来仍是合并的；它也没有点/框输入（`point_coords`
写死成 `None`），逐实例要按框跑 N 次还得先有框。连通域在「人站得开」的合影、多件
商品、多只宠物这些场景里是免费的，行为也可预测。**边界**：抱在一起、互相遮挡的
两个人，用「按选区」一人圈一次。

实测（RTX 3070 Ti）：800×600 两个分离物体首次含模型加载 5.9 秒（AI 5.1 秒），模型
已加载后 2.1 秒，占比 56% / 44%，两张蒙版零重叠。1536×962 四人场景：自动拆出 3 个
（男人+女人合并 65%、狗 19%、男孩 15%，远处路人被面积闸滤掉），AI 0.46 秒、全流程
3.5 秒；按选区圈住女人后单独切出，源层像素零变化。1 Mpx 蒙版的纯 Python 拆分约 1 秒。

回归：`tools/check_select_subject.py`（55 条：腐蚀与朴素实现逐像素对拍、阈值/面积
换算、软边保留、粘连断开、面积闸与数量上限、外接矩形语义、留白外扩、空选区、
选区尺寸校验、边界情况、并集与 4/8 连通性）+
`tools/check_select_subject_gimp.py`（62 条：组与层的位置、蒙版真的落在像素上、
单主体原地加蒙版、留选区、隐藏源层、源层已有蒙版、源层在组内、蒙版缩放、
按选区模式的建层与源层不变、无选区报错、留白外扩、run() 取参与百分数换算）。

### Python 插件：plugin/refine-mask（选择并遮住）

抠完、选完，边还是糊的——这个插件就是收尾那一步。菜单：`SuperMrWang → Mask →
选择并遮住（精修边缘）…`，输入是**当前选区**（没有选区就找 `Cutout Mask` /
`Refined Mask` 通道）。

| 滑杆 | 做什么 | 什么时候拉 |
| --- | --- | --- |
| **边缘检测半径** | 沿法线在 ±N px（最大 25）内找画面真实边缘，把蒙版剖面推过去；勾「只吸附明显更强的边缘」时阈值 1.35× | AI 的边糊出去一两像素、旁边正好有强边；虚化背景、长毛那种糊出去十几像素的要拉到 20 以上 |
| **平滑** | 一遍盒式模糊，摊平锯齿和飞点 | 魔棒 / 快速选择出来的狗啃边 |
| **羽化** | 三次盒式逼近高斯 | 要贴到另一张图上，硬边像剪纸 |
| **对比度** | 软边往 0/255 推（S 曲线，斜率最高 5×） | 边缘一圈雾、AI 的 alpha 太软 |
| **移动边缘** | 中间调按幂函数抬/压，正值外扩、负值内缩；0 和 255 是不动点 | 整体差半像素（白边 / 吃掉轮廓） |
| **去色边** | 半透明像素沿 alpha 梯度向内取实心前景色 | 浅底白边、绿幕绿边 |

上面写着「边缘一圈雾、AI 的 alpha 太软」时拉对比度——但**头发是唯一的例外**，
那根滑杆会把飞丝整片抹掉。所以右边多了一行「预设」：

| 预设 | 摆成什么 | 给谁用 |
| --- | --- | --- |
| 自定义 | 不动，保留你手上的值 | 手动调过之后自动切回这里 |
| **头发 / 毛发** | 对比度 0、吸附 0、平滑 0.5、羽化 0.5、移动边缘 0、去色边 0 | 卷发、飞丝、毛绒玩具、动物毛发 |
| 硬边（产品） | 吸附 4、平滑 1、羽化 0.5、对比度 35 | 产品图、硬质轮廓、要贴到纯色底上的主体 |

实测（1024×1536 的爆炸卷发 + RMBG-2.0，统计 alpha < 128 的「发丝质量」）：
对比度 10 就吃掉 **32%**，30 吃掉 **58%**，60 吃掉 **74%**。原因是曲线斜率
`k = 1 + 4c`，c=30 时 k=2.2，`alpha < 70`（27%）全被压成 0，而飞发丝正好落在
20~90 这一段。吸附同理：它把 1~2 px 的发丝推去撞边缘，碎成斑点。头发档把这两根
都关掉，只留半格平滑/羽化压掉模型自带的台阶感，发丝质量保持 **100%**。

去色边在头发档里也关掉了——它把边缘色往「里面那团实心」拉，逆光发丝那层亮边
会被一起拉暗，那是头发本身的光，不是脏边。真要处理绿幕溢色再单独拉。

顺序是**吸附 → 平滑 → 羽化 → 对比度 → 移动边缘**。羽化放在对比度之前，是为了
让对比度还能把软边重新压硬；反过来做，羽化永远压在上面，那根滑杆等于没有。

**移动边缘为什么不是「alpha 加一个偏移」**：那样 0 也会被加上偏移，`shift=+20`
时纯背景从 0 变成 51——蒙版外圈整片泛白，输出到图层就是一圈灰雾；内缩则把实心区
的 255 压成 204。加法偏移的 0 和 1 都不是不动点，这是数学上必然的。现在用幂函数
`a^g`（外扩 g<1、内缩 g>1），两端天然不动，只抬中间调，代价是软边宽度会跟着变一点。

输出四种：**图层蒙版**（非破坏）、**透明新图层**（蒙版烤进 alpha，去色边只在这条
生效）、**选区**、**通道 + 选区**。通道那条就是「画笔」的入口：在 `Refined Mask`
通道上用黑白画笔加减，再双击载入成选区——GIMP 自己的画笔比插件里搓一支靠谱。

三个不下心就翻车的实现细节：

1. **通道读出来是线性的**。`gimp-selection-save` 的通道用 `"Y u8"` 读到的是线性
   亮度，而选区值 / 图层 alpha 是 sRGB 编码的（实测：通道写 128 → 选区读回 188）。
   不转这一下，精修完中间调整体下压，50% 等值线跟着漂。转换只在读通道那一步做，
   写回走「临时图层 alpha」（直通 0..255），方向不会搞反。
2. **预览和应用必须是同一套代码**。两边都调 `refine_math.refine_mask`，只有分辨率
   不同（预览 600 长边、精修 1600 长边）。各写一套，早晚漂成「预览好看、确定后不一样」。
3. **吸附要把位移沿法线传播到 ±半径**。只改半透明带的话，剖面搬过去没有地方接住，
   边界会塌成一道硬跳变（实测：软边 17–22、真边缘 26，只改带内会塌在 22 处一刀切）。

**看原图对比**：预览下方那个「原图」勾选框等价于 PS 里按住 `\`——勾上直接画未精修
的蒙版，一眼看出这根滑杆到底改了什么。它不走 `refine_mask`，只是把原蒙版拿去合成。

**叠到图层上（On Layers）**：第五种看片方式，等价于 PS 的同名模式——把本层按蒙版
抠出来，叠到它下面那些图层的合成上，看到的就是点「确定」之后的样子。前四种（棋盘
格 / 白 / 黑 / 红蒙版）只能回答「边干不干净」，这一种回答「合不合得上」。

实现上没有投影 API 可用：GIMP 3.2 的 Python 绑定里没有 `Image.get_projection()`，
PDB 里也没有 `gimp-image-get-projection`（`procedure_exists` 返回 False，探过了）。
所以走「复制整张图 → 在副本里把本层藏起来 → `merge_visible_layers`」。**必须复制**：
合并会吃掉图层，在原图上做等于毁掉分层；也**不能**在原图上临时改可见性——那样撤销栈
里会多一条「把图层藏起来了」，用户点完确定按一次撤销，撤掉的不是精修。复制很贵，
所以只算一次、按预览尺寸缓存，跨屏改分辨率才作废。图层有偏移时（贴进来的素材层）
从画布的对应位置裁，注意 `set_offsets()` 只挪位置不动像素，能改的只有读取矩形。
下面没东西时（本层在最底下 / 下层全隐藏 / 在图层组里）退回棋盘格，状态行写
`nothing below`。

**预览分段缓存**：`refine_mask` 拆成吸附 / 平滑 / 羽化 / 曲线四段，每段的缓存键里
带着上游的 bytes 本身（不是 `id()`——bytes 回收后 id 会复用，撞上就拿到错的中间
结果，而且只在特定拖动顺序下复现）。拖对比度只重算曲线（**0.2 ms**），拖羽化只重算
羽化和曲线（520 长边 **167 ms**），改半径才从头算。参数改回去会命中缓存，结果和
不带缓存逐字节一致。

工作尺寸默认 1600 长边：这条链是**纯 Python**（盒式模糊走前缀和，不吃 numpy），
1600×1067 一遍约 1~2 秒；0 表示原分辨率（10 秒起步）。实测 768×1024 的 RMBG
结果跑完六项 **1.03 秒**，半透明像素 40 万 → 1.3 万。

和 PS 的差距：没有画布上的那支减画笔，边缘检测也是「沿法线平移剖面」而不是
「按图重建 matte」。六根滑杆、实时预览、五种看片方式、四种输出都在。

回归：`tools/check_refine.py`（105 条，纯 Python：LUT、gamma 往返、盒式/高斯、
吸附（含 25 px 半径够不够得着）、对比度/移动边缘、去色边公式、预览合成（含 On
layers 与图层 alpha）、统计桶互斥、分段缓存一致性、发丝保留率、预设表与接线、性能闸）
+ `tools/check_refine_gimp.py`
（82 条，真 GIMP：选区↔通道往返、缩放回画布、三种输出落点、去色边改真像素、
对话框与预览、「原图」对比、预设联动、分段缓存、下层合成（含隐藏 / 偏移 / 端到端）、
run() 胶水）。

### Python 插件：plugin/bg-eraser（背景橡皮擦）

纯色背景一键擦掉，主体留下。菜单：`SuperMrWang → Mask → 背景橡皮擦…`。

**先说不做什么**：PS 那支笔做不出来。GIMP 3.2 的 Python 绑定里没有任何工具注册
API（`dir(Gimp)` 里连一个 `register_*` 都没有，画笔相关的全是
`context_get_brush_size` 这类属性读写），所以只能在整层或选区上算一次。换掉笔
之后多了一个 PS 没有的能力：**只擦与画布边框连通的那一片**——白衬衫上的白扣子、
眼睛里的高光，只要不连到边框就一颗都不会被擦穿。

| 参数 | 默认 | 什么时候动它 |
| --- | --- | --- |
| **取样** | 自动（四边中位色） | 背景不纯 → 换成「前景色」，吸管点一下要擦的颜色 |
| **容差** | 22 | 刻度就是「每通道差几级」：22 = 差 22 级以内算背景 |
| **软边** | 8 | 容差之上再留多宽的颜色过渡带 |
| **只擦连到边框的** | 开 | 关掉 = 全图同色像素都擦，主体内部会穿孔 |
| **保护前景色** | 0 | 容差必须拉很大时兜底 |

输出三档：擦掉像素 / 图层蒙版（非破坏）/ 只做选区（选中的是**主体**，反选得背景）。

**软边不是羽化**：羽化按像素糊开，主体轮廓跟着糊、留一圈灰边；这里的软边按
**颜色差**给渐变，主体本身不动。连通判据用的是「容差 + 软边」的外沿——只判容差
以内会把渐变带切成台阶，主体边上反而留一圈擦不掉的灰边。

擦像素不自己乘 alpha：把「擦哪里」做成软选区再调 `gimp-drawable-edit-clear`，
它对软选区做的就是 `alpha *= (1 - sel)`，C 速度，而且和图层原有透明度自动复合。

实测（1600×1067）：装了 numpy **0.08 秒**（24 MP 约 1 秒，所以工作尺寸默认原分辨率）；
没装 numpy 走纯 Python **0.84 秒**，工作尺寸自动压到 1600。

回归：`tools/check_bg_eraser.py`（48 条，纯 Python：redmean 距离刻度、中位数估色、
alpha 曲线端点与单调、连通域（含 1 px 走廊）、主流程、保护前景色、性能闸、源码约束）
+ `tools/check_bg_eraser_gimp.py`（39 条，真 GIMP：擦像素真的落到 alpha 上、
小洞不被擦穿、软边是渐变而非硬边、蒙版/选区落点、图层有偏移时不错位、
取样=前景色、擦不到时报错、对话框与预览）。

### Python 插件：plugin/puppet-warp（木偶变形 / 网格变形）

PS 的「木偶变形」在这里是：**在图层上点几个钉子、拖住钉子把内容拽过去**。
菜单：`SuperMrWang → Distort → 木偶变形（网格变形，UI）…`。

- **点一下** = 放一根钉子（按住可以直接拖）；**拖钉子** = 拽画面；
  **右键钉子** = 删掉，或者选中后按 Delete。
- **影响半径**（长边百分比，默认 30%）决定一根钉子能拽多远。圈外是**严格的恒等**：
  不重采样，一个字节都不动。
- **三档解算**：
  - **刚性（MLS 相似）** — 只允许旋转 + 等比缩放，方角还是方的；纯摆位最好看。
  - **自由（MLS 仿射）** — 再放开剪切与拉伸，适合把东西拉长。
  - **ARAP** — 网格上解 As-Rigid-As-Possible，每一小片只允许刚体运动，
    **大角度弯折时局部不会被压扁**（最接近 PS 的手感）。这一档要 numpy，
    没装就不出现在下拉里；它也不用影响半径（靠弱锚定收口），选它时滑杆自动变灰。
- **输出**：覆盖当前图层 / 复制到新图层。**网格叠加** 可以看场被拽成什么样。
- 钉子也是参数 `pins="sx,sy,dx,dy; …"`，所以脚本能完整复现一次手动变形。

装 numpy 见上面「GIMP 自带的 Python 与 numpy」一节（`tools/install_gimp_numpy.py`）。
数学层是**双路**的：有 numpy 走向量化，没有就退回纯 Python，两条路的像素最多差 1 级
（回归里钉死了）。

#### MLS 那三档的三个坑

1. **MLS 是全局的，必须自己收口。** 用 1/d² 权重时远处解出来的仍是一个像样的仿射，
   整张图会跟着轻微旋转（实测四角漂 0.7 px）。所以每个像素再乘一个「到最近钉子」
   的 smoothstep 窗口，圈外严格恒等——不是「差不多」，是字节相等。
2. **只在栅格上解，不是每个像素。** 768×1024 逐像素解 8 个钉子要十几秒；改成在
   长边 140 个节点的栅格上解、重采样时对偏移量做双线性，误差 **< 0.02 px**。
   注意：MLS 的矩阵 `M` 本身随查询点变（权重里带 p），所以**用有限差分去测「相似
   模式保形」会误判**（实测差分出 0.48/0.93 的伪剪切），要测就直接看 `M`。
3. **整行跳过的判据必须是「严格为 0」，不能是「小于 0.5 px」。** 节点间距 7 px，
   用 0.5 px 当阈值会让节点之间那些 0.504 px 的位移整行漏掉——纯 Python 里看不出来，
   但和 numpy 那条逐像素判断的路一比，同一张图会差 2 万多个像素。

#### ARAP 那档的两个坑（都是「整张图平移」）

4. **钉子必须是硬约束（Dirichlet），不能是「大权重的软约束」。** 把约束以 1e4 的权重
   加进 Laplacian 看着更简单，但钉子的合力不为零，而 L 的零空间是常数向量，
   系统直接把整张网格抬成均匀平移——实测整幅画面平移到钉子位移，一个顶点都不形变。
   改成「钉子覆盖的 4 个顶点直接固定、其余顶点自由」才解得出调和形变。
5. **ARAP 只看边长，所以「整张网格刚体转过去」是零能量解。** 只有一个钉子时解会
   变成整个画面跟着旋转（实测中位位移 44 px）。加 0.06 的弱位置锚定（网格边权是 1）
   把远处按住：远处不动的时弹簧不受力，所以不干扰形变，只在被带着走时收口。

另外：ARAP 的 R 用 2×2 闭式解（`tr(R S) = cosθ(S00+S11) + sinθ(S01-S10)`，
直接 atan2），不批量 SVD；法方程只对**自由顶点**求逆并缓存（钉子原位不变 → 约束集
不变），所以拖钉子时每帧只是一次矩阵乘。预览用 34 节点的网格（~577 顶点），
应用用 48。

#### 实测（numpy 路径）

| 场景 | 纯 Python | numpy |
| --- | --- | --- |
| 140×106 节点的场解算 | 31 ms | **6 ms** |
| 768×1024 全流程（含读写缓冲区） | 0.35 s | **0.15 s** |
| 1600×2400 局部（半径 30%） | 2.4 s | **0.7 s** |
| 1600×2400 全图重采样 | 6.2 s | **1.2 s** |
| 预览按屏幕开（1600×1200 → 1064×798，C 直调） | 兜底时收回 520 长边 | **6～10 ms**（45 ms 节流） |
| ARAP 预分解 / 每帧 | — | 24 ms / ~20 ms |

和 PS 的差距：没有「深度」（钉子前后层级），也没有 Alt 拖拽旋转整根钉子的手柄——
要大角度旋转请直接转图层。图层组 / 文字层 / 矢量层会被明确拦下并说明要先栅格化。

回归：`tools/check_warp.py`（58 条：钉子插值、局部性、连续性、栅格误差、相似 vs 仿射
的矩阵性质、重采样、行级剪枝、字符串往返、**numpy 与纯 Python 的场/像素一致性**、
**ARAP 的钉子精确性 / 远处不动 / 保形性优于 MLS / 缓存**、960 万像素性能闸）+
`tools/check_warp_gimp.py`（65 条，真 GIMP：过程注册与参数表、像素真的搬走、圈外
逐像素字节相等、alpha、无 alpha 图层的写回格式、新图层输出、四种守卫、对话框与
预览、**ARAP 档真的改像素且不碰远处、切档时滑杆联动**、768×1024 全流程）。

### Python 插件：plugin/color-equalizer（色彩均衡器 / Color Equalizer）

照 darktable 的 **Color Equalizer** 做的：三条长条上下排开 —— **色相 / 饱和度 /
明度**，底图各画各的（照 darktable `colorequal.c` 的 `_init_graph_backgrounds()` 用
dt UCS HSB 算：色相条斜向彩虹、饱和度条竖向中性灰→高彩度、明度条竖向黑→亮），每条 8 个等距
节点。拖节点给那一段色相加减，底部
「节点位置」在 ±22.5° 内把 8 个节点一起左右平移；节点之间走周期单调三次插值
（0°/360° 无缝、不过冲）。左键拖节点改值、右键归零、每条可单独归零、底部全部重置。

- 打开就插临时副本层，节点一拖主画布实时变；应用后是图层上的**活滤镜**
  （`lb:lch-pull`），重开读回节点与平移；选「写入本层」把结果烘焙进像素。
- 内核复用 `lb:lch-pull`：8 个节点插值成三条周期曲线（各 25 个采样点）写进
  `curves` 属性。落地 CIE LCh(ab)（D50）：色相旋转 ±180°、饱和度乘性 ×0.2…1.8、
  明度加性 ±50 L*；彩度 < 6 的中性灰不吃偏移。
- 状态串 `pos=…|h=…|s=…|l=…` 同时写进图层寄生数据 `supermrwang-color-equalizer`；
  若图层上已有曲线插件的 `lb:lch-pull` 滤镜且无寄生数据，会在 8 个默认节点色相
  上读回曲线接着改同一条滤镜。
- **取色自动对齐**：底部「取色」开关打开后，用 GIMP 画布吸管点一个颜色 —— 对话框
  按 LCh(ab) 色相（与 babl 同口径，纯红 ≈ 40.8°）算 `pos = ((h + 22.5°) mod 45°) − 22.5°`，
  自动把「节点位置」挪到让某个节点正好压住它，并在三条长条上画白色指示线、高亮该
  节点；C* < 2 的中性灰不挪位置。长条底图、节点圆点与颜色名都按 LCh 色相取色。

回归：`tools/check_color_equalizer.py`（89 条，纯 Python 数学 + sRGB→LCh 对拍 babl +
自动偏移唯一性 + 三条底图语义）+ `tools/check_color_equalizer_gimp.py`（70 条，真 GIMP：
贴皮、实时副本、节点平移、取色自动对齐、三条底图像素取样、滤镜读写、恒等逐字节不变、
红色提 / 降饱和方向）。

### Python 插件：plugin/hue-saturation（色相 / 饱和度）

PS 的「色相 / 饱和度」：全图一套 H/S/L，另外红 / 黄 / 绿 / 青 / 蓝 / 洋红六个色环
区间各记一套，七组同时叠加。算子 `lb:hue-saturation` 有 **21 个调整值 + 24 个边界**
（每组四个），自动参数框一条属性一行铺下来，纵向是原版对话框的好几倍。这个插件补的
就是界面，形状照原版：

- **一排色块**选组（全图 + 六个色环），改过的格子右上角一个小点；
- **三个滑块**：色相 −180…+180 度、饱和度 −100…+100、明度 −100…+100，右侧数值框
  双向同步（可按住上下拖，也可直接输）；
- **两条色带 + 四个三角**：上带是原色相，下带是调完的结果；中间四个三角定义当前组的
  影响范围——实心内三角是「完全受影响」的起止，半透明外三角是羽化到 0 的边界，左右
  各一对，可以直接拖；
- 默认边界 15/45，就是原版红组的 345–15 / 315–45。相邻组在中点各拿 0.5，正好接上。

明度与饱和度用的是 PS 的公式，不是朴素加减（`common/hue-sat.h`，与
`lb:hue-saturation-basic`、`lb:hue-range-basic` 共用一份）：明度逐通道向白 / 黑插值
（`c + t(1-c)` / `c(1+t)`），饱和度相对缩放（`s/(1-x)` / `s(1+x)`）。直接写
`s+ds`、`l+dl` 的后果很具体：纯红 +50 明度变成白、−50 变成黑，中等饱和 −50
直接推成灰——三处都和 PS 对不上。

三个实现要点：

1. 色带和出图同源。`_band_weight()` 是 `hue-saturation.c` 里 `band_weight()` 的 Python
   版：内外两对边界围成梯形，`d = wrap(h − 中心)`，**不归一化**——相邻区间重叠的
   那一段两套调整要同时生效，归一化会把它摊薄，跟原版对不上。
2. 下带把**饱和度和明度也算进去**。原版只画色相偏移，这里 `s = 0.82 + ds`、
   `l = 0.55 + dl`，拉滑块时带子会跟着褪色、变暗，参数改了什么不用先看预览。
3. 状态存「界面单位」（色相度数、饱和度 / 明度 −100…100、边界 0…179°），换算只在
   `read_state` / `write_state` 两处做——算子那边是 −1…1，界面代码里不该出现四份
   不同的量纲。旧参数串 `o N|red 0 0 0|…` 仍能读，换算成「内 0 / 外 60×(1+N/100)」。

**升级提示**：旧版插件留在图层上的活滤镜没有边界字段，新版按默认 15/45 解释——
同一组调整会比以前「更集中」（原来是从中心一路线性衰减到 60°，没有平台段）。
要找回宽过渡，把外三角往外拉即可；非交互参数串里的 `o N` 仍会被换算。

回归：`tools/check_hue_saturation_ui.py`（44 条，真 GIMP：过程注册与菜单、**全零逐字节
等于原图**、红组转色相只动红区、滑块与数值框双向、滑到头夹到 ±180 / ±100、切组不丢值、
边界命中与往返、状态串往返（含老串换算）、色带三种取样、七格命中、活滤镜写回与重开
读回、参数串写进 config）。

### Python 插件：plugin/hsl-bands（HSL 八段色相）

RAW 编辑器风格的 HSL 面板：红 / 橙 / 黄 / 绿 / 青 / 蓝 / 紫 / 洋红八个色相段，每段
各记一套 色相 / 饱和度 / 明度（−100…+100），段间由羽化平滑过渡，低于饱和度下限的
灰像素不参与。算子 `lb:hsl-bands` 有 **24 个调整值 + 2 个全局参数**，自动参数框把
26 个属性一次全摊开，纵向是原版面板的好几倍。这个插件补的就是界面：

- **一排八格色块**选段，改过的格子右上角一个小点；
- **三个滑块**：色相、饱和度、明度，都是 −100…+100，右侧数值框双向同步；
- **色相带**：上带原色相（纯 HSV 色环），下带是当前八段参数按算子公式逐点算出的
  结果；八个三角标段中心（选中的更大更亮），两条带之间的缝隙里一条横杠标出选中段
  的色相区间，跨 0 的红色分两截画；
- **全局**两个滑块：羽化 0…50（默认 12）、饱和度下限 0…100；
- **重置这段 / 全部重置**，底部状态写着当前段改了几项。

实现要点：

1. 色相带下带与出图同源。`_hue_weight()` / `apply_hsv()` 是 `hsl-bands.c` 里
   `get_hue_weight()` / `process()` 的逐行 Python 版（HSV 转换、smoothstep 羽化、
   `s = orig_s(1−w) + s(1+sat×0.01)w` 的插值、`h += hue×0.0015×w`、`v += lum×0.005×w`）。
   回归拿色卡上的真像素对拍：Python 公式与算子烘焙结果差 ≤3 码。
2. 羽化按色相单位算：算子 `f = feather × 0.01`，默认 12 就是 0.12 圈 ≈ 43°，相邻段
   重叠很大、过渡很软；调到 0 每段只作用在自己的区间里。
3. 饱和度和明度在 HSV 里改（算子的 `rgb_to_hsv` / `hsv_to_rgb`）：纯色降饱和 V 不变
   会趋白，明度 −100 把 V 压到 0.5；这些是算子行为，界面照实画。
4. 菜单成对：`Color/Hue/HSL 8 Bands` 下是算子 `HSL 8 Bands` 与插件 `HSL 8 Bands（UI）…`；
   同时登记进 `plugin/_shared/edit_targets.py`，「以插件界面编辑」也能拉起这个对话框。

回归：`tools/check_hsl_bands_ui.py`（67 条，真 GIMP：过程注册与菜单、**全零逐字节
等于原图**、红段转色相只动红区、滑块与数值框双向、量程钳位、切段不丢值、色相带
权重与预览、真像素对拍、八格命中、活滤镜写回与重开读回、重置这段 / 全部重置、
状态串往返与钳位、参数串写进 config）。

### Python 插件：plugin/gradient-map（渐变映射 / Gradient Map）

GIMP 自带的渐变映射是破坏性的：一执行就把像素改掉。这里把映射交给算子
`lb:gradient-map`，插件读 GIMP 自己的渐变列表、把结果挂成可重编辑的活滤镜：

- **渐变列表**直接来自 `Gimp.gradients_get_list('')`（GIMP 自带七十多个 + 用户渐变），
  每行左边一条小色带预览，按名字排序；默认选中当前上下文渐变
  （`Gimp.context_get_gradient()`）。
- 选中后用 `Gradient.get_uniform_samples(64, False)` 采样，读颜色必须用
  `get_rgba_with_space()`（`get_rgba()` 是线性光，会暗一档）；再压掉落在相邻色标
  连线上的中间点——线性渐变只剩 2 个色标，复杂渐变只留拐点。
- 色标写成 `pos:r,g,b;pos:r,g,b;…` 存进算子字符串属性 `stops`，随 XCF 保存；
  重开对话框时按色标反查渐变名（容差 3e-3），匹配不上显示「已保存的色标」。
- **色标上限**：`stops` 最多解析 **512 个色标**，超出按位置排序后只保留前 512 个；
  同位置按阶跃取后者。色标串只有 RGB，不透明度标不参与映射。
- **参数**：亮度来源（Rec.709 亮度 / Lab L* / RGB 平均）、插值（线性 / 平滑）、
  强度 0…100%、反转。
- 菜单成对：`Color/Look/Gradient Map` 下是算子与插件；登记进
  `plugin/_shared/edit_targets.py`，「以插件界面编辑」也能拉起这个对话框。

实现坑：GEGL 的 `property_enum` 在 GIMP 3 里暴露成字符串属性（`gchararray`），
写整数会被静默忽略，要写 nick 字符串；色标串解析用 `g_strsplit` +
`g_ascii_strtod`（与 locale 无关），并在每次 `process()` 开头解析成局部表（属性改了
立刻生效，没有跨线程缓存）。

回归：`tools/check_gradient_map_ui.py`（65 条，真 GIMP：渐变列表与采样、压缩、色标串
与状态串往返、对话框列表与默认选中、参数控件同步、强度 0 逐字节等于原图、黑白渐变
出纯灰阶、红蓝渐变只在红蓝之间、真像素对拍 ≤3 码、活滤镜写回与重开读回、按色标反查
渐变名、重置、参数写进 config）。

### Python 插件：plugin/gradient-editor（渐变编辑器 / Gradient Editor）

GIMP 自带的渐变编辑器藏在停靠对话框里，加色标要 Ctrl 点、不透明度在另一套界面。
`plugin/gradient-editor` 照 Photoshop 的渐变编辑器另做了一个独立窗口：

- **色标**：下方一排颜色标、上方一排不透明度标。点色带下半加颜色标（取该处插值色），
  点上半加不透明度标；按住拖动改位置（相邻标之间至少留 0.1%，两端固定）；选中后在
  面板里改位置 %、颜色（GTK 取色器或 `#rrggbb` 输入框）或不透明度 %；双击颜色标
  弹取色器；右键删命中的标、Delete / Backspace 删选中的标（两端不可删）。
- **起点**：载入下拉读 `Gimp.gradients_get_list('')`，用 `get_uniform_samples(64,
  False)` + `get_rgba_with_space()` 采样，颜色与不透明度各自压掉共线点还原成两套标；
  新建按前景色→背景色，反转把两套标一起镜像。
- **存进原生渐变列表**：写 `GIMP Gradient` 文本到 `Gimp.directory()/gradients/`——
  两套标位置取并集、每点算 sRGB RGBA，相邻位置之间是线性段（mid 居中）；同名保存
  先按文件里 `Name:` 字段反查现有 `.ggr` 并覆盖（GIMP 的用户渐变文件名常与名字
  不同，例如 `无标题.ggr` 里是「饱和度」）；随后 `Gimp.gradients_refresh()` 并把
  新渐变设为当前上下文渐变。纯 Python 内核 `plugin/_shared/gradient_edit.py`
  （不 import gi），状态串 `ge1|name|颜色标|不透明度标` 支持非交互存盘。
- **色标数量上限**：编辑器不写死标数上限，实际受 0.1% 最小间距约束——颜色标与
  不透明度标是两条独立轨道，每条理论上最多约 **1000 个标**（含固定两端；新增时
  距离已有标 ≤0.1% 视为命中它而不是加新标）。`.ggr` 按两套标位置并集出段，最多
  约 2000 段；几百个标后三角会挤在一起，主要受界面可点性限制。与渐变映射算子
  联用时注意算子只读颜色标且最多取 512 个。
- 菜单：`SuperMrWang → Tools → 渐变编辑器…`（独立工具，不配对算子）。

回归：`tools/check_gradient_editor_ui.py`（84 条，真 GIMP：内核插值/钳位/端点保护/
反转/采样压缩/`.ggr` 往返、过程注册与菜单、默认前景→背景、参数串恢复、十六进制改色、
真实 GTK 事件链（加标/拖动/钳位/双击/右键/Delete）、写临时目录与写进真 GIMP 渐变
目录后 `gradients_get_list` 可见且采样与文档同值、同名覆盖、非交互存盘）。

### Python 插件：plugin/agx（AgX 色调映射 / AgX）

Blender 与 darktable 的 AgX 思路做成非破坏活滤镜：逐通道曲线单独弯折时高光容易往
某个原色硬偏，AgX 让三条通道先经内缩矩阵「串一点色」，高光多是平滑褪白。

- **算子 `lb:agx`**：感知 sRGB → 线性 × `2^exposure` → 内缩矩阵（Blender AgX Log
  常量，按 `primaries` 在单位阵与全量间插值，行和恒 1）→ 记下 HSV 色相 → 逐通道
  `x = (log2(max(c/0.18, ε)) − black_ev)/(white_ev − black_ev)` → 缩放 sigmoid 的
  toe / shoulder（凸凹不足回退幂函数，18% 枢轴 `0.18^(1/2.2)` 不动）→ 编码域绕
  Rec.709 亮度调饱和度 → `pow(·, 2.2)` 线性化 → 按「保留色相」用环形最短差混回 →
  乘内缩之逆外扩 → sRGB 编码 → 按强度混合。对比度以 16.5 EV 基准归一，改黑白点
  不改变枢轴斜率。
- **四个预设**（只改影调 / 色彩，不动强度）：`AgX Base`（对比 2.4 · 保色相 60% ·
  内缩 100%）、`Punchy`（曝光 +0.08 EV · 对比 3.4 · 饱和 115% · 保色相 50%）、
  `Smooth`（对比 2.0 · 保色相 100% · 内缩 35%）、`Neutral`（对比 2.6 · 保色相 0% ·
  内缩 0%，纯逐通道曲线）。
- **八个滑块**：曝光（±4 EV）· 对比度 · 白点 / 黑点（EV）· 饱和度（0…200%）·
  保留色相（0…100%）· 原色内缩（0…100%）· 强度（0…100%）。`toe_power` /
  `shoulder_power` 不进对话框，但随状态串与活滤镜保留。
- **真实曲线图**：对话框上方 cairo 自绘当前参数下的曲线（横轴黑点→白点的对数曝光，
  纵轴编码输出）、18% 虚线、枢轴双环与黑 / 白 EV 读数，滑块一动即重画。
- **状态串**：`a1 exposure white_ev black_ev contrast toe_power shoulder_power
  saturation preserve_hue primaries strength`，非交互模式用它写参数。
- 菜单成对：`Color/Look/AgX` 下是算子与插件（`AgX（UI）…`），登记进
  `plugin/_shared/edit_targets.py`；应用后挂活滤镜、重开读回并复用同一条，也可
  写入本层。注意 GEGL 多词属性在 GObject 层是**连字符**形式（`white-ev`、
  `preserve-hue`…），C 里 `g_object_get` 也要写连字符，写成下划线会读不到、留默认值。

回归：`tools/check_agx_ui.py`（88 条，真 GIMP：过程注册与菜单、状态串往返/钳位/预设
匹配、sRGB 往返、内缩×外扩=单位阵、行和为 1、四预设曲线单调且过黑白端与 18% 枢轴、
灰轴保持、饱和度 0 出灰、高光不剪纯白、九组状态真像素对拍 ≤2 码、强度 0 逐字节等于
原图、活滤镜挂载/复用/读回/烘焙、对话框控件双向同步/预设/重置/曲线可画/config 预填/
有滤镜以滤镜为准、属性名与写读往返、非交互 PDB filter 与 replace 两种输出）。

### Python 插件：plugin/replace-color（替换颜色 / Replace Color）

Photoshop 的「替换颜色」做成非破坏活滤镜：不画选区，给取样色和模糊度，算法在
CIELAB 里圈出相似颜色，再只改这片颜色。

- **算子 `lb:replace-color`**：取样色与像素都按 sRGB EOTF → 线性 → XYZ(D65) →
  CIELAB，算 ΔE76；模糊度 `f∈[0,200]` 映射成外半径 `tol = 2 + 0.40·f`、内半径
  `inner = 0.30·tol`，`inner` 内全选、`inner…tol` smoothstep 软过渡、`tol` 外不动。
  选中像素转 HSL：`h += hue/360`（环绕）、`s *= 1 + saturation/100`、明度向白（正）
  或向黑（负）按比例移动 `l += (lightness/100)·(1−l)` 或 `·l`；按 `权重 × 强度`
  与原像素线性混合，alpha 原样。色相 / 饱和度 / 明度全 0 时逐字节等于原图。
- **对话框**：取样色按钮（打开取色器，可吸画面取色）+ 模糊度（0…200）/ 色相
  （±180°）/ 饱和度（±100，−100 出灰）/ 明度（±100，±100 到黑白）/ 强度
  （0…100%）五根滑块；上方色带左取样右结果、块内写十六进制色值，状态栏同步显示
  「取样 → 结果 · 模糊度」。`_draw_swatch` 里不写中文标签（cairo 玩具字体在
  无头环境下中文会变成豆腐块），只画色块和 `#RRGGBB`。
- **状态串**：`r1 sample_r sample_g sample_b fuzziness hue saturation lightness
  strength`（取样色 sRGB 0…1），非交互模式用它写参数。
- 菜单成对：`Color/Grade/Replace Color` 下是算子与插件（`替换颜色（UI）…`），登记进
  `plugin/_shared/edit_targets.py`；应用后挂活滤镜、重开读回并复用同一条，也可写入
  本层。

回归：`tools/check_replace_color_ui.py`（81 条，真 GIMP：过程注册与菜单、状态串往返/
钳位、HSL 往返、Lab 白/黑/灰、选区权重单调、恒等与强度 0、取样色满权重、远色不动、
色相 ±180、饱和 −100 出灰、明度 ±100 到黑白、八组状态真像素对拍 ≤2 码、零调整与强度 0
逐字节等于原图、活滤镜挂载/复用/读回/烘焙、对话框控件双向同步/取色按钮/色带像素/重置/
config 预填/有滤镜以滤镜为准、属性名与写读往返、非交互 PDB filter 与 replace 两种输出）。

### Python 插件：plugin/point-color（点颜色 / Point Color）

RAW 编辑器（Camera Raw / Lightroom）的「点颜色」做成非破坏活滤镜：吸管取一个
颜色，按 色相 / 饱和度 / 明度 三条独立范围圈出同气质的一片颜色，再只改这片颜色。

- **算子 `lb:point-color`**：取样色与像素都转到 sRGB 编码域 HSL；每条轴按范围
  `r∈[0,100]` 定外半宽（色相 `0.5·(0.04 + 0.96·r/100)`，饱和度 / 明度
  `0.04 + 0.96·r/100`），内半宽 `outer·(1 − 平滑度/100)`，距离 ≤ inner 满权重、
  ≥ outer 为 0、中间 smoothstep；色相走环形最短差，取样色近乎灰（s < 0.02）时
  色相轴不参与。三轴权重相乘；选中像素在 HSL 里 `h += shift_hue·0.005`、
  `s *= 1 + shift_sat/100`、明度向白 / 黑按比例移动；按 `权重 × 数量` 与原像素
  线性混合，alpha 原样。三项偏移全 0 或数量 0 时逐字节等于原图。
- **对话框**：取样色按钮（取色器可吸画面取色）+「范围」四根滑块（色相 / 饱和度 /
  明度 / 平滑度，0…100）+「调整」四根滑块（色相 / 饱和度 / 明度 ±100、数量
  0…100%）；上方色带左取样右结果、块内写十六进制色值，状态栏同步显示
  「取样 → 结果 · 范围 H S L」。
- **状态串**：`p1 sample_r sample_g sample_b range_hue range_sat range_light
  smoothness shift_hue shift_sat shift_light amount`（取样色 sRGB 0…1）。
- 菜单成对：`Color/Grade/Point Color` 下是算子与插件（`点颜色（UI）…`），登记进
  `plugin/_shared/edit_targets.py`；应用后挂活滤镜、重开读回并复用同一条，也可写入
  本层。

回归：`tools/check_point_color_ui.py`（80 条，真 GIMP：过程注册与菜单、状态串往返/
钳位、HSL 往返、三轴梯形窗口、选区权重、灰取样色相轴不参与、恒等与数量 0、取样色
满权重、远色不动、色相 ±100 转半圈、饱和 −100 出灰、明度 ±100 到黑白、八组状态真
像素对拍 ≤2 码、零偏移与数量 0 逐字节等于原图、活滤镜挂载/复用/读回/烘焙、对话框
控件双向同步/取色按钮/色带像素/重置/config 预填/有滤镜以滤镜为准、属性名与写读
往返、非交互 PDB filter 与 replace 两种输出）。

### Python 插件：plugin/cmyk-primary-correction（可选颜色 / Selective Color）

PS 的「可选颜色」：红 / 黄 / 绿 / 青 / 蓝 / 洋红 / 白 / 中性 / 黑九组色域，各组记一套
C/M/Y/K，九组同时生效。算子 `lb:cmyk-primary-correction` 一直是对的——36 个独立属性，
九组各存一份——问题只在界面：GIMP 的自动参数框一条属性一行，36 个滑块加一个「绝对
模式」勾选全摊开，纵向是原版对话框的三倍多。

这个插件补的就是界面，形状和原版一致：

- **3×3 色块选色带**，改过的格子右上角一个小点（九组有没有动过一眼看到）；
- **四个滑块** 青色 / 洋红 / 黄色 / 黑色，−100…+100，右侧数值框双向同步（可按住上下拖）；
- **相对 / 绝对** 两个单选，语义与原版一致；
- **重置这组 / 全部重置**。

实现上的三个点：

1. 状态就是那 36 个属性，`read_state(cfg)` / `write_state(cfg, st)` 直接读写真身，
   不另建一层模型；重开对话框从图层上的活滤镜读回，能接着改。
2. 预览走「复制图层 → 缩放 → 挂滤镜 → `merge_filter` → 读像素 → 删副本」，拖动中
   只出 340 px 草稿，停手 220 ms 后补 460 px 全尺寸（和曲线对话框同一套两级策略）。
3. 色块文字是 cairo 自绘，**必须点名中文字族**（`Microsoft YaHei`）：写 `Sans` 时
   fontconfig 给的是没有中日韩字形的拉丁字体，cairo 这条路径又不做 fallback，九个
   格子会全是方框；GIMP 里也没有 `PangoCairo` 的 typelib 可用。

回归：`tools/check_cmyk_primary.py`（26 条，真 GIMP：过程注册、**九组全零逐字节等于
原图**、红组加青只动苹果不动灰背景、滑块与数值框双向同步、切组不丢值、状态串往返、
活滤镜写回与重开读回、九宫格命中）。

### Python 插件：plugin/black-white（黑白 / Black & White）

```
SuperMrWang → Color → 黑白（UI）…
图层右键 → SuperMrWang → Color → 黑白（UI）…
```

PS「黑白」调整图层：六支色相滑块（红黄绿青蓝洋红）按色族给权重，把彩色折算成灰度，
外加「色调」给灰片上色。算子 `lb:rgb-domain-grayscale` 一直是全的，缺的只是界面——
六个滑块加色调三项、再加一个预设下拉，自动参数框里就是十行数字，没人能靠
「red 40 / yellow 60 / …」这种号码调片。

算法是**按色族加权**，不是通道加权：

```
把三通道排序得 max / mid / min，再按 (max, mid) 落在哪个色族取两支权重
gray = (max − mid)·w_max + (mid − min)·w_mid + min
```

也就是说，一支滑块管的是「这个颜色最突出的那部分」，中性像素对六支滑块**完全免疫**：
三通道相等时退化成 `min`，权重乘在 0 上。拿纯灰渐变测「滑块生效没有」测不出来，
要用带色阶的图（回归里就是这么区分黑白 / 混合器两家的蒙版用例的）。

| 参数 | 范围 | 说明 |
|---|---|---|
| 预设 | 13 组命名 + 自定义 | 非「自定义」时以预设为准，覆盖下面六支 |
| 红 / 黄 / 绿 / 青 / 蓝 / 洋红 | −200…300 | 与 PS 同量纲（40 = 40%） |
| 色调 | 开关 | 勾上后整体上色 |
| 色调色 | 任意色 | 默认 `#E0D4B2`（暖褐） |
| 强度 | 0–1 | 0 = 纯黑白，1 = 全色调 |

着色不是「灰 × 颜色」那么简单：`gray` 乘上去会把白压成 tint 色、把黑提亮。这里是
**编码域 SetLum**——中段 `out = gray + tint − L`（斜率 1 平移，白仍白、黑仍黑），
顶部 / 底部各有一段裁剪带，最亮通道钉在 1 或 0，其余沿 tint 方向收敛。18 组色调实测
最大偏差 0.10 码、平均 0.03。

预设数值的来路要说清：**只有「默认」（40/60/40/60/20/80）是 Adobe 公开值**。其余 12 个
（蓝滤镜 / 绿滤镜 / 红滤镜 / 黄滤镜 / 高对比红蓝 / 红外 / 更暗 / 更亮 / 全黑 / 全白 /
中性密度）是从通道混合器的公开系数按「同一滤镜意图」换算出的等价起点——方向对
（蓝滤镜压红提蓝、红外把蓝天压到黑、全白全黑取极值），但**不保证逐位等于 PS 的隐藏值**。
要逐位还原就照 PS 里的数字手填，或者存成自己的预设项。

### Python 插件：plugin/channel-mixer（通道混合器 / Channel Mixer）

```
SuperMrWang → Color → 通道混合器（UI）…
图层右键 → SuperMrWang → Color → 通道混合器（UI）…
```

PS「通道混合器」：三个输出通道各自是 R/G/B 三个来源的加权和，再加一个常数偏移；
勾「单色」时三路输出合成一套灰度。算子 `lb:channel-mixer-plus` 有 9 个 gain + 3 个 offset
+ 单色 3 系数 + 1 offset，自动参数框一行一条铺下来 14 条，比原版三倍还长。

界面照原版做：

- **3×3 网格**，行 = 输出通道、列 = 来源，每格 −200…200，右下角一列是「常数」；
- 勾**单色**后网格收成一行三格 + 一个偏移，与 PS 行为一致；
- 底部实时显示当前行的合计，超过 100% 标红（PS 也是这个提示：合计偏离 100 会改亮度）；
- 8 项预设：默认 + 6 组 + 自定义。

6 组预设**逐位等于 Adobe 官方表**（红 / 绿 / 蓝 / 黄 / 橙滤镜、红外 −70/200/−30）。

一个必须知道的坑：**合计恰好 100% 的单色预设对中性灰是恒等的**（33+33+34 = 100，且三路
输出相等）。所以拿灰图验「混合器有没有生效」会得到逐字节相同的结果——回归里给蒙版用例
专门加了特殊参数（`mono_r=1.5, mono_g=0.5, mono_b=0.0`）才写得动像素。

### Python 插件：plugin/photo-filter（照片滤镜 / Photo Filter）

```
SuperMrWang → Color → 照片滤镜（UI）…
图层右键 → SuperMrWang → Color → 照片滤镜（UI）…
```

PS「照片滤镜」：想象镜头前加了一片色片，滤镜色以正片叠底进画面，密度当不透明度，
可勾「保留明度」让画面不变暗。算子 `lb:xyz-multiply` 的本体在 **D50 XYZ 域**做正片叠底
（不是 sRGB 直接相乘，否则蓝色片会把整幅压成墨绿），保留明度档走 W3C SetLum。

| 参数 | 范围 | 说明 |
|---|---|---|
| 预设 | 18 色 + 自定义 | 加温 85/81、冷却 80/82、红橙黄绿青蓝紫洋红、棕褐、深红深蓝深绿深黄、水下 |
| 滤镜色 | 任意色 | 选「自定义」时用这个 |
| 密度 | 0–100% | PS 默认 25 |
| 保留明度 | 默认开 | 关掉会整体变暗（不加明度补偿时 ≤0.71 码） |

色值来路：加温 85 `#EC8A00`、加温 81 `#EBB400`、冷却 80 `#006DFF`、冷却 82 `#00A8FF`
是公开值；十二种彩色片与棕褐 / 深色 / 水下是按同名滤镜的常规色给的**近似值**——同一片
滤镜各家色值本来就有差，这里取的是「看起来像」。

**颜色参数不能传字符串**：`set_property('overlay-color', '#EC8A00')` 不报错，但被当成无效值
吞掉，输出全 0（纯黑）。必须 `Gegl.Color.new('#RRGGBB')`；读回要用
`get_rgba_with_space()`，`get_rgba()` 给的是线性坐标，乘 255 会暗一档。

### 三个插件共用的预览与挂载

实时预览走 `plugin/_shared/op_preview.py`：首次把目标图层缩到 440 px 存进一个 `Gegl.Buffer`
（`R'G'B'A u8`），之后每次改动只跑 `buffer-source → 算子 → blit_buffer`，十几毫秒出图。
拖动中出 300 px 草稿 + 45 ms 防抖，停手 260 ms 后补 440 px。两个容易踩的点：

1. `node.blit_buffer(out, rect, 0.0, policy)` **第三参数必须 0.0**（原尺寸）。给 1.0 时只写进
   左上角四分之一，预览就变成「小图贴左上、右下全空」；
2. 画的时候用 `cr.scale(aw/pb_w, ah/pb_h)` 再 paint，别用 `GdkPixbuf.scale_simple`——
   布局期先在小尺寸画过一次就把重采样结果固化了，之后窗口变大也还是糊的。配一条
   `size-allocate → queue_draw()`。

挂载按目标分两路，与 `plugin/max-min` 一致：**图层** → 非破坏 `Gimp.DrawableFilter`，
参数随时改、可随时关掉；**蒙版 / 通道** → 直接写像素（GIMP 3 的蒙版没有滤镜栈，
append 一条滤镜 API 不加报错但渲染不受影响），靠撤销退回。图层组两个都不收。

回归：`tools/check_ps_adjustments.py`（64 条，真 GIMP）三个插件一起跑——过程注册与参数、
预设表自洽（回认 + Adobe 官方表 + 无重复色）、非交互运行挂上滤镜、像素非破坏、蒙版写像素、
拒绝图层组、预设经 PDB 生效、对话框建出来且预览出图、改滑块预览跟着变且预设落回「自定义」、
混合器合计告警、照片滤镜颜色与密度联动。

### Python 插件：plugin/clarity-dehaze（清晰度 / 去朦胧）

Camera Raw 里最常拖的两个滑块，GIMP 3 一个都没有（`gegl:unsharp-mask` 是高频
锐化，与清晰度不是一回事）。

1. **清晰度**：`d = Y − 高斯(Y)` 得到中频层，再按**相对**量加回去
   `gain = 1 + 强度·w·d′/max(low, 0.08)`。三个关键设计：
   - 除以 `low` 而不是加绝对差值：暗部 `low` 只有 0.03，绝对差值加回去就是噪点；
   - `d′ = h·tanh(d/h)` 压住硬边缘两侧的过冲（`h` 由「边缘保护」控制），
     这就是清晰度与 USM 的分界——中频纹理通过，边缘不出亮边黑边；
   - `w = 1 − |2Y−1|²` 中间调权重，纯黑纯白不硬推。
2. **去朦胧**：暗通道先验。`dark = min over window(min(R,G,B))`、
   `A` = 暗通道最亮 0.1% 像素的原图均值（直方图找阈值，不排序）、
   `t = 1 − ω·dark/lum(A)` 夹在 `[0.12, 1]`、`J = (I−A)/t + A`。
   `ω` 是「保留雾量」默认 0.95；窗口要比雾里最亮的物体大；`t` 下限 0.12
   否则 1/t 把噪声乘十几倍。负强度等于加雾。

先去雾再清晰度，中间重算一遍亮度（去雾改过 RGB，沿用旧 Y 会让低频层和新像素
对不上，暗部出一圈晕）。`get_required_for_output` 返回整幅，因为大气光需要全图
统计——只给 roi 的话预览和导出会算出两个不同的 A。

性能 1600×2400：清晰度 2.03 s、去朦胧 1.21 s、两者 3.59 s；两个强度都是 0 时走
`gegl_buffer_copy` 恒等快路径 0.20 s（几乎全是图层复制）。清晰度是三遍盒式模糊，
去朦胧是单调队列 min filter，都是 O(N)，窗口变大不变慢。

回归 `tools/check_clarity_dehaze_gimp.py` 29 项（恒等逐字节、纯色不动、条纹对比
升降、硬边相对过冲、中间调增益 > 暗部、合成雾图反解 MAE 40 → 14、纯雾不爆、
负强度加雾、饱和补偿、极端参数、性能）。对话框截图 `tools/shot_clarity_dehaze.py`
→ `tools/site/plugin-shots/clarity-dehaze/`。

### Python 插件：plugin/sky-replace（一键换天）

换天在工业界被拆成三段：**分割**、**边缘**、**合成**。分割只是第一段，真正决定
像不像合成的是后两段。

1. **分割**：顶边等分取 9 个种子做容差泛洪。两个坑：
   - **容差只能按顶边算**。天空从上到下往往是纵向渐变，若把整列采样并进容差估计，
     容差会从 0.06 被抬到 0.32，而草地与顶边蓝天的距离才 0.19 → 换天把地面也换了。
     竖向渐变改用**多起点**接：11 列 × 每 6% 图高采一点，过「像天空」判据才当种子，
     踩到非天空立刻停。
   - **漏选保护**：顶行覆盖率 100% 也可能是一路漏到地面的结果。底边被大片选中、
     颜色不像天空、且与顶边明显不同色 → 判漏，换更紧的容差重来，仍不行就报错。
2. **边缘去污**：沿 alpha 减小的方向取最实心的前景色，按 α 掺回去。蒙版**外**那一圈
   也按满强度替换——选区收缩 1 px 后露出来的正是抗锯齿的混合像素，不处理就是沿轮廓
   一条亮蓝虚线。只对 8-bit 图做（不为修一圈边把 16-bit 砍成 8-bit）。
3. **合成**：亮度按均值算幂次曲线、对比度把标准差往原天空拉一半；再插一层
   Multiply / Screen 的**前景重打光**，蒙版按离天际线的距离衰减。重打光取的是天空
   **调色前**的平均色——取调色后那份，两头一平均就判「亮度没差」，自动重打光永远
   不触发。

两个 GIMP 3 的坑写在代码注释里：`gimp-drawable-levels` 的端点是**线性光**刻度、
`gimp-drawable-histogram` 报的是图层编码（u8 即 sRGB），混着用会把天空压成一块
175 的平灰；所以影调匹配改成在图层自己的域里算 256 点 LUT。

回归 `tools/check_sky_replace.py` 39 项（分层/蒙版/通道、亮度与对比度匹配、地面与楼体
不变、去污真的降蓝味且远处不动、重打光分层与衰减、闭运算、天空缩放与平移、漏选保护、
纯函数断言）。样图 `tools/shot_sky_replace.py` → `tools/site/plugin-shots/sky-replace/`。

### Python 插件：plugin/lens-correction（镜头校正 / 畸变 + 暗角 + 色差）

PS「滤镜 → 镜头校正」里最常动的三项，一个对话框三个页签：

1. **畸变**：`s(r) = 1 + k1·r² + k2·r⁴`，半径按**半对角线**归一化（四角恰为 1），
   所以同一组参数在 4:3 和 3:2 上角落形变一致。k1 为正从更外取样、画面收缩
   （去桶形），为负画面膨胀（加鱼眼）。自动缩放 `zoom = 1/(1+k1+k2)` 把四角
   兜回画面，不然会露出四个透明缺口。量程夹在 ±0.5 是因为再大 `r → s(r)`
   不再单调，画面会折出镜像重影。
2. **暗角**：`gain = 1 + 强度/100 · smoothstep(中点, 中点+羽化, r)`，按**输出**
   半径算（成像面照度，与畸变无关）。羽化太小会看到硬边同心环。
3. **横向色差**：红蓝各按 `r·(1 + ca/半对角线·r²)` 缩放，位移按**角落像素**给；
   绿通道不动——它是合焦参考，挪它只会更糊。

三页共用一次重采样，所以预览和成品是同一段代码。几何三项全关时走拷贝快路径
（纯暗角 1600×2400 = 0.05 s，全默认 0.09 s）；开畸变无 CA 1.10 s、带 CA 2.69 s
（三通道各采一次）、换双线性 0.92 s。预览缩到 560 长边再挂滤镜，一次 30 ms。

非破坏：参数写在 `lb:lens-correction` 滤镜上，重开对话框会读回上次的值。

回归 `tools/check_lens_correction_gimp.py`（28 项：挂滤镜、参数回读、恒等逐字节、
原像素不变、k1 两个方向的取样半径、自动缩放兜角、两档越界、暗角三点、色差只动
红蓝、极端参数、性能）。对话框截图 `tools/shot_lens_correction.py` →
`tools/site/plugin-shots/lens-correction/`。

### Python 插件：plugin/mesh-warp（自由变形 / 网格 + 把手）

PS 的「编辑 → 变换 → 变形」在这里是：**图层上盖一张贝塞尔网格，拖交点改形状，
选中交点后拖把手把网格线弯成曲线**。菜单：`SuperMrWang → Distort → 自由变形（网格 + 把手，UI）…`。

和木偶变形的分工：那个是「拖内容」（钉子 → MLS/ARAP，只动钉子周围）；这个是
「给内容套一张自由曲面」（FFD，全局，带把手，能做出鼓包/收腰/翻边）。

- **拖网格交点** = 变形。**点一下交点选中它** → 冒出四个小圆点，那是两个把手的
  两端（对称，拖哪头都一样），按住拖就把网格线弯成曲线。
- **右键交点** = 那个点复位（选中后按 Delete 同效）；右侧另有「重置选中 / 全部重置」。
- **网格密度**是两个数字框「横 × 竖」，各 1～12 格、**横竖分开设**（8×2 做横向带子、
  2×8 做竖高物体；旧版只有一个 2×2～6×6 的方形下拉，所以行列数量改不了）。
  改密度是重新拟合，会丢 Alt+点击加的线。虚线是原位网格，蓝线是变形后的网格。
- **Alt+点击画面 = 自己加一条分割线**（PS 的 Alt+拖网格线）。方向跟着最近的网格线，
  在点到的位置切开那一格——局部加密，不是整张网格一起变密。加过线后密度下拉变成
  `custom`，上限 12 条。
- **输出**：覆盖当前图层 / 复制到新图层。
- 网格也是参数：`mesh="cols,rows; u:…; v:…; x,y,ux,uy,vx,vy,auto; …"`（行优先，每点 6 或
  7 个数，写 2 个数就只给位置），脚本能完整复现。`u:` / `v:` 两段只有自己加过线时才有，
  记的是每条线在参数空间的位置；老串没有这两段，读回来就是等分。

#### 数学：双三次 Bezier 面片 + Newton 反解

一格是一张 **4×4 控制点**的双三次 Bezier 曲面片：四个角是交点，边上 8 个点是
「交点 ± 切向/3」（把手的三个单位正好是一个控制点），中间 4 个点由角点与 twist
项推出。变形反着做：对每个目标像素 p 用 Newton 解 `P(u,v) = p`，**源坐标取 uv 在
原位格上的位置**，再交给 `warp_rgba`（和木偶变形共用同一个重采样器）。

五个不下心就翻车的细节（加分割线的三条在站点页里）：

1. **源坐标是 uv 在原位格上的位置，不是曲面上的位置。** 曲面只回答「这个像素落在
   哪个 uv」。弄反了整幅画面平移一次，看着像「没对齐」。
2. **面片中间四个控制点要加 twist 项 `(P11-P10-P01+P00)/9`。** 只写「± 切向/3」，
   连恒等网格解出来每格中心都是偏的（曲面不再是平面）。
3. **把手必须自动限幅。** 拖走中间交点 80 px，右边那格只剩 26 px 的弦，却还带着
   66 px 的切向 → 控制多边形来回折 → 格子自交 → 反解出两个分支 → 画面撕一道。
   所以拖节点时按邻居重算切向，并限到相邻弦长以内（`mesh_warp.Mesh.auto_refresh`）。
4. **Newton 必须限步。** 曲面被压扁处局部导数很小，一步能跨掉一整格，落到隔壁
   导数大的地方再跳回来——实测在格界上无限来回震，最后差 12 px。单步限 0.75 格。
5. **换网格密度是「重新拟合」。** 变密几乎无损（3→6 格 1.6 px），变稀（5→2）形状
   会明显不同：2×2 只有一格，装不下复杂曲面。先定密度再拖。

#### 实测

| 场景 | 时间 |
| --- | --- |
| 768×1024 全流程（拖点 + 弯一处把手，含读写缓冲区） | **0.41 s** |
| 1600×2400 解场（140 节点栅格） | 153 ms |
| 1600×2400 全图重采样 | 1.16 s |
| 预览 480×360（**C 直调**） | **9 ms** |
| 预览同一张图，走 Python/numpy 旧路 | 84～97 ms |
| 预览按屏幕开：1600×1200 → 1064×798（**C 直调**，45 ms 节流） | **43 ms** |

网格变形是**全局**的：动一处，整幅画面都要重采样。所以预览不能再走
Python/numpy，而是用 ctypes 直接调算子里的 `mw_render_rgba_u8`——同一张
480×360 从 84～97 ms 降到 **9 ms（10×）**。省下来的时间换成**更大的预览**：
尺寸不再写死 480，`plugin/_shared/preview_geom.py` 按屏幕可用区减掉右侧参数栏
来算，1600×1200 的图给 **1064×798**（长边 2.2 倍、面积 4.9 倍），一帧 43 ms，
45 ms 防抖下拖动仍然跟手。以前缩在 480 是因为 numpy 一帧 84～97 ms、再大就拖不动，
结果节点挤成一团、把手圆点几乎点不中。C 不可用时（.dll 没装、别的机器）
自动收回到 520 长边——那是 numpy 路的极限，不是保守。

这不是「另写一套快实现」：`mw_render_rgba_u8` 内部调的仍是 `mw_field_for`
+ `mw_sample`，和 GEGL 烘焙**同一个函数**，只是尺寸不同。实测同一张图两边
逐像素差**中位 0、最大 1 级**（`gegl` 输出 16 位取高字节那一下）。拿不到
.dll（别的机器、旧版算子）时自动退回 numpy，状态行末尾从 `(C)` 变 `(py)`。

**拖到自交会停住**（2026-11-24）：网格一旦自交，映射不再一一对应，C 那侧的反向
Newton 会解到翻转支，画面先起褶子、再大一点整片花掉（白区里散断线，实测在 300×300
测试图上很明显）。两道防线：
1. 交互层每次拖动都按 6×6 采样算格子的雅可比符号，翻就二分退回不翻的最大一步
   （`mesh_warp.apply_guarded`，5 次二分 = 1/32 格精度）。判据阈值 `FOLD_LIMIT=0.10`：
   把手转 90° 是 0.00、转 120° 0.06（都放行），拖过半格 0.14、拖过邻居 0.25（拦）。
2. C 算子里反向场的 det≤0 栅格点标记为坏，用 8 邻域平均值扩散填 4 遍；填不完就
   整场归零（宁可不变形，也不花屏）。这一层只兜住 PDB / 手写 mesh 串这种绕过
   交互层的输入。

把手也更好点了：鼠标划过节点就把它的四个把手亮出来（不用先选中），命中半径
8 → 12 px、圆点 5 → 7 px；再加 **Shift+拖节点 = 位置不动、只掰把手**，拐弯不必
去点 7 px 的小圆点。

和 PS 的差距：没有「变形预设」（弧形 / 旗帜 / 鱼眼那排），也不能「拆分 / 合并格子」
（能加分割线做局部加密，但拆开之后是重新拟合，不是 PS 那种保留原控制点的精确细分）；
把手是**对称**的（一个交点的切向被左右两格共用，跨格 C1 连续），做不出独立尖角——
要尖角得把网格加密到 6×6 以上再拖。
参照物：Krita 的 Warp 变形用的是同一类双三次曲面网格，GIMP 自己的 Warp Transform
是推/拉画笔式的。

回归：`tools/check_mesh_warp.py`（79 条：恒等零场与字节相等、交点插值、Newton 反解、
把手解析值与对称性、自动把手防自交、两路场一致、字符串往返、换密度误差、像素搬迁、
768×1024 性能闸，防折叠 9 条：判据阈值、拖过邻居判折、90° 放行、限幅后不自交且不是原地不动、小位移原样通过），外加分割线那 24 条：断点合法性、恒等网格插线仍判恒等、新线落回原曲面、
插线前后曲面/偏移场偏差、横竖都能加、到达上限不抛异常、序列化 u:/v: 往返、
把手与切向互逆）+ `tools/check_mesh_warp_gimp.py`（83 条，真 GIMP：过程注册、
预览真的走 C（`preview_path == "c"`，退回 numpy 会红）、C 预览与 numpy 路径 p95≤3、
预览真的走 C（`preview_path == "c"`，退回 numpy 会红）、C 预览与 numpy 路径 p95≤3、
像素真的搬走、角点不动、alpha 与无 alpha 写回、新图层输出、守卫、对话框里拖点/拖把手/
换密度（含 6×2 非方形）/复位、Alt+点击插线、hover 把手命中、拖过邻居被限幅、
带分割线的网格能直接变形、768×1024 全流程）。

### Python 插件：plugin/vanishing-point（消失点 / 透视平面）

PS 的「滤镜 → 消失点」在这里是：**拖一个四边形标出画面里一块有透视的平面**，
网格按世界坐标等距铺开、自然朝消失点收敛；然后能把整张图透视贴上去，
或者把这块画面拉正成矩形；还能把这块平面**折成一级级台阶**，同一张图沿台阶连续
铺上去。菜单：`SuperMrWang → Distort → 消失点（透视平面）…`。

和前两支变形的分工：木偶变形拖内容（MLS/ARAP）、自由变形套曲面（FFD），
这支是**先标出空间**，贴图和拉正都是这块平面的正反用。
四边形四角 ↔ 世界 (0,0)/(1,0)/(1,1)/(0,1)，解出单应 H，之后全在 H 上做。

- **拖一个四边形** = 建平面。拖四个角让它贴住真实的墙/地/桌面。
- **拖边中点的小三角** = 从这条边再长一块平面。方向可选「垂直于这块」（PS 的墙对墙）
  或「在同一平面里」（同一面墙接着铺）。新平面的深度线自动指向垂直消失点。
- **两种活**：「透视贴图」把整张图按四角铺上去，平面外一个字节不动；
  「拉正」把这块画面展开成新矩形图层（拍歪的海报/路牌这么救）。
- **右键平面** = 删掉。Delete 同效。
- **勾「折成台阶」** = 这块平面沿一条边折成 n 级台阶，整张图**沿台阶连续**折上去
  （不是每级各贴一份）。起边（远/近/右/左）、级数 1–24、踢面高、踏面深都是平面的
  比例；踏面深 0 = 自动 = 1/级数。脚本参数 `stairs="起边,级数,踢面高,踏面深,反向"`。
- 平面是参数：`planes="x0,y0,x1,y1,x2,y2,x3,y3 | …"`（四角按左上、右上、右下、左下，
  第一个生效，其余的留着回填对话框；只给 6 个数第四角补成平行四边形）。

三条非踩不可的（另外两条在站点页里）：

1. **单应必须先用 Hartley 归一化**。原始像素（上千量级）直接进 8×8，条件数到 1e8，
   纯 Python 高斯消元只到 1e-3，四边形一歪贴图就错位；归一化后残差回到 1e-13。
2. **网格线要按齐次分母 w 的符号断开**。世界坐标往外延伸时 w 过零，越过零点是
   「地平线之后」的像，连起来会画出一条横穿画面的假线。
3. **第三方向的消失点不是「另一组边的交点」**，是垂心关系：三个互相垂直方向的消失点
   构成三角形，主点（画面中心）是它的垂心。用边交点会得到同一个点，墙贴到墙自己身上。

还有一条延伸平面的：两个远角**不能取同一个 t**（都写成 `p + t·(V−p)` 会让新平面两条边
严格平行，u 方向消失点跑到 1e16 外，等于把透视扔了）。q0 落在 p0 射线上，q1 由
「在 p1 射线上」和「q0q1 过共享边方向的消失点」两条约束解出。

台阶是**真三维**，不是拼四边形：一块有透视的平面能反解整台针孔相机
（主点在画面中心 → `f² = −(Vu−O)·(Vv−O)` 唯一给出焦距；`b = K⁻¹·p` 归一化得旋转，
`n = r1×r2` 是法线，`eye = −Rᵀ·b3`）。z 的单位是两边边长的几何平均——`b` 本身就是
「长度 × 方向」。拼四边形那版第 6 级的边偏出十几个像素，因为「抬高一个边长」是往第三
个维度走一步，不是往下挪几个像素。两条新坑：四边两组都平行时解不出焦距，退回
`f = 1.5 × 长边`（状态行标 approximate），这时正中的踢面侧对相机会退化成一条线，
必须丢掉否则是白缝 + 单应奇异；源图第 0 行落在**最近**那一级上，图反了要先把源图
上下翻一下。

实测：768×1024 贴图 127 ms、拉正 71 ms；1600×2400 贴图 635 ms、拉正 356 ms；
预览 720 长边约 80 ms。纯 Python 慢约 4 倍（numpy 缺失时兜底）。
台阶 1600×2400 / 16 面片 1.54 s，预览约 0.28 s/帧。

和 PS 的差距：**没有 PS 最常用的那个「在平面上用图章/画笔、笔画自动贴合透视」**——
那要写 GIMP 的绘图工具类，是另一件事（台阶上同理）；也没有导出 3D、平面之间不自动
吸附共享消失点（靠拖角对齐）。台阶只做**单段**折（n 级同向），PS 可以在一个平面里
画好几段折线、中途拐弯。参照物：Krita 的透视辅助线是同类东西（但只画线不贴图），这套算法
的教科书名字是 homography-based image transfer。

回归：`tools/check_perspective.py`（50 条：单应与逆单应残差、直线保直、真 3D 场景反推
三个消失点（40 个随机相机，误差应为 0）、垂心检验、网格过角点与无假线、贴图内部正确/
外部逐字节不动/alpha 混合、拉正往返与竖直边、延伸平面共用边与透视一致、两路像素一致、
序列化与退化四边形）+ `tools/check_scene3d.py`（41 条：由平面反解相机的焦距精确复现、
三维投影误差 < 1e-8、矩形退回近似、台阶面片数/凸性/交替、接缝 < 1e-9、踏面消失点不变、
踢面立柱收敛到第三消失点、贴图取色（含自遮挡）、面外像素为 0、两路一致、性能、参数串
往返）+ `tools/check_perspective_gimp.py`（61 条，真 GIMP：过程注册、贴图真写回、
无 alpha 图层、新图层输出、拉正尺寸、台阶参数串与真改像素、守卫、对话框建平面/拖角/
延伸/新建删除、config 往返）。

### Python 插件：plugin/layer-style（图层样式 / 十个 PS 效果）

PS 的「图层 → 图层样式」整套搬过来：**投影、内阴影、外发光、内发光、斜面和浮雕
（五种样式 × 三种技法，另带五种程序化纹理）、光泽、颜色/渐变/图案叠加、描边
（外/内/居中）**。菜单：`SuperMrWang → Layer → 图层样式…`。左边勾效果、右边调参数，
预览实时跟着动——**UI 只对应 `lb:layer-style` 这一个 GEGL 算子**：对话框里每改一个
参数就同步用同一个 C 算子算一帧预览，确认后把这条活滤镜挂到图层上，预览和结果逐像素
一致。没有后台线程、没有分级降采样（C 算子本身够快，也彻底没了拖动卡顿）。
对话框顶部一条**预设样式库**：15 个精选样式按 PS Styles 面板分三组
（基础 / 经典 / 特效，含玻璃、长投影、霓虹、金属、雕刻、网页按钮——从 LinuxBeaver 一百多个
样式里挑出的精品），点一下套用；自己的搭配点 `Save…` 存到本地，下次从 `My styles`
读回。

结果不是烤好的像素，也不是一组图层，而是**图层滤镜栈上的一条 `lb:layer-style`
活滤镜**：十个效果全在这一条里，原图层像素一个字节不动。重开对话框会读回这条滤镜的
属性（不是默认值），改完只更新这一条，不会越挂越多。要临时关掉整套样式，点滤镜列表
里那条滤镜的眼睛图标即可；想只留部分效果，在对话框里取消勾选对应项。

**复制样式到别的图层**：PS 是「右键 → 拷贝图层样式」，GIMP 没有「样式挂在图层上」
这个宿主概念，所以换成一份代码——对话框底部展开 `Style code`，里面是当前样式的
JSON（换行缩进、纯 ASCII），`Copy code` 带走，到另一个图层的同一个对话框里
`Paste and load`（或贴进框里点 `Load this code`）。参数面板、勾选框、预览一起跟着
变。这份字符串正好就是 PDB 的 `style` 参数，脚本回放不用第二套格式。

应用之后这份 JSON 还会写成图层的**寄生数据**（parasite，跟着 XCF 存、跟着撤销
回退）——跨图层复制样式靠它。而「重开编辑」走的是更直接的一条：`滤镜 → 以插件界面
编辑…` 认出图层上那条 `lb:layer-style` 滤镜，读回它的属性
（`style_gegl_map.props_to_style`）并打开原对话框，看到的就是上次那一套，不是默认值。
两条路并存：滤镜属性是编辑真相源，parasite 只服务跨图层复制。

四个非踩不可的：

1. **混合模式不能在 GIMP 里挂**。GIMP 3 默认模式在**线性光**里算——实测 50% 的
   204 叠在 51 上是 153，而 PS 在 sRGB 值上算，是 128。直接挂 MULTIPLY / SCREEN，
   边和中间调整体偏亮、柔边发白。做法是 `render()` 里先把混合算进颜色，
   图层一律 `NORMAL_LEGACY`（纯 sRGB over）。和 GEGL 对拍：实心区最大色差
   0.6/255、平均 0.12/255。
2. **「扩展 / 阻塞」必须在模糊之后**。先扩展再模糊等于白扩展（模糊重新把硬边摊软），
   滑杆会像坏的一样。
3. **描边和斜面要精确距离场，不是模糊**。用 blur 逼近 3 px 描边，宽度会随内容软硬变
   （软边 alpha 被摊薄），同一个参数在两块内容上厚度不一样。外描边实测起点
   x=45、3 px→48 / 9 px→42，严格线性。
4. **样式得自己记**。寄生数据用 `Gimp.Parasite.new(名, 3, data)`（1=PERSISTENT
   才会跟着 XCF 存，2=UNDOABLE），挂在组和原图层上；`recover_style()` 先看组再看
   图层，代码坏了就当没有——不能因为一段残留数据让对话框打不开。

斜面的高度场用「平滑后的 alpha」求法线：`inner = clamp((blur(alpha,size/2)−0.5)·2)`，
外斜面用反过来的 `outer_h = clamp(blur(alpha)·2)`（**贴着边界最高**——写成 inner 那种
形状会变成一圈凹槽，高光跑到背光侧）。五种样式共用这一套，只是区域和轮廓不同。

实测：768×1024 六个效果一起 **1.7 s**（含 14 次全图合成），预览 560 长边一帧
60–100 ms。样式整份是 JSON 字符串参数 `style`，对话框写的就是它，脚本可回放。
渐变/图案取 GIMP 当前的渐变与图案（`gimp-pattern-get-info` 取尺寸——`Gimp.Pattern`
没有 `get_width()`）。

和 PS 的差距：没有纹理（图案浮雕）、3D 材质、自定义等高线编辑器、**下一图层**的
混合颜色带、图案叠加的角度（PS 也没有）；这个版本里样式不是挂在图层上的对象，
改参数要重跑（参数本身记在图层上，重跑看到的是上次那一套，不是默认值）。要「随时
能改、原像素不动」，用下一节那条实时滤镜。

回归：`tools/check_layer_style.py`（152 条：字节往返、模糊保平台、精确距离场（含对角
5√2）、扩展钉 0.5、12 条等高线、渐变五种样式与方向、26 种混合模式公式、W3C 合成、
每个效果的几何（投影位移=距离、内阴影只在内部、斜面高光在光源侧且 direction 反转整片
翻、描边三档宽度线性、深挖空、混合颜色带）、层序与 role、序列化、预览缩放、坏参数
不毁整份、**代码串往返逐字节一致 / 坏代码报错 / 越界夹紧 / 0–255 颜色换算 /
adopt 保住 dict 身份**、性能）+ `tools/check_layer_style_gimp.py`（60 条，真 GIMP：
组与层序、`NORMAL_LEGACY`、offset 跟着走、重跑不堆层、描边三档真像素、斜面两片、
预览对话框驱动、图案/渐变取用、**寄生数据读回与跨图层复制**、**代码框载入后控件/预览
跟着变**、**与 GEGL 的对拍色差**、性能）。

### GEGL 算子：ops/layer-style（同一套样式的非破坏版）

同一套公式的第二份实现，做成**实时滤镜**。菜单 `SuperMrWang → Layer →
Layer Style (live)…`（注意和上面那个 Python 版的入口不是同一个：那个是
「图层样式…」，这个后面带 (live)）。算子 `lb:layer-style`，源码
`ops/layer-style/layer-style.c`，文档 `ops/layer-style/README.md`。

**为什么要两份**：GIMP 3 的非破坏编辑只认 GEGL 算子——滤镜栈里存的是「算子名 +
属性值」，所以必须是 C 编译出来的模块。Python 插件只能读写像素，造多少图层组都
已经是一份烤好的结果。所以「非破坏」不是实现风格的选择题，而是 C/GEGL 与
Python/像素的分水岭。

四个和插件版不一样的地方：

1. **参数在滤镜上，不在图层上**。`Gimp.DrawableFilter.new(drawable, "lb:layer-style",
   名)` → `drawable.append_filter()`；读写走 `filter.get_config()` 的属性；改完
   **必须** `filter.update()`（不调就既不重算、读回的还是 1.0）。挂上之后原图层
   像素逐字节不变，存 XCF 存的还是原像素，`merge_filters()` 才烤进去。
2. **tile 化渲染**：`process()` 每次只拿结果的一小块（420×300 被切成六块 70×300）。
   渐变/图案的包围盒必须换成**整张图**（`prepare` 里记全图矩形、采样用 `gx + x`），
   否则每块各跑一遍，接缝是 70 px 的硬边；效果要读邻居，`get_required_for_output`
   返回整张输入，work 区域按 `最大 size + 描边` 外扩，用 `GEGL_ABYSS_NONE` 读。
3. **内容层必须 over，不能赋值**。先画投影/外发光再赋值内容，会把下面两条整块擦掉
   （第一版投影完全不出现就是这么错的）。
4. **带符号距离用精确 EDT**（Felzenszwalb 抛物线包络，先外后内两趟 O(n)），不是
   numpy 版那种 ±k 行近似——软边硬边上同参数厚度一致，斜对角不会被算宽。

图案是**算出来的**：GEGL 进程看不到 GIMP 的图案/渐变资源，所以渐变只能给两个颜色，
图案给了六种可参数化的（点阵 / 条纹 / 棋盘 / 网格 / 斜线 / 同心环）。要真图案库，
用插件版。混合模式和插件版一样，在 **sRGB 值**上算（GIMP 默认的线性光会把柔边
洗白）。

`plugin/_shared/layer_style.py` 同时是 C 版的对照实现，两边对拍（420×300，投影 +
斜面 + 描边 + 颜色叠加）：整体平均差 **0.83/255**，alpha>128 区域平均 **0.45/255**、
p99 **5.0**——剩下的大差都在 1 px 的极淡边缘上。

回归：`tools/check_layer_style_gegl.py`（30 条，真 GIMP：滤镜进栈后**原像素零变化**、
`update()` 生效、`set-visible` 可逆、`set-opacity(0.5)` 半量、**XCF 存盘重开滤镜与
参数都在且存的仍是原像素**、`merge_filters()` 才烤进去、768×1024 四效果 0.03 s）。
装法见「安装」：这个模块要走 GEGL 的模块目录，不是 `plug-ins/`。

### Python 插件：plugin/ai-*（AI 磨皮，三支「预修版」）

原来的三支磨皮（高低频 / 双曲线 / 中性灰）是「干净结构 + 你自己修」。这三支
一行都不会改它们，而是各开一个新入口：**结构搭好的同时把活也干了一部分**，
打开文件就是一张有工作痕迹的图，剩下的是收尾。

| 菜单项 | 打开时已经做完的 | 你接着做什么 |
| --- | --- | --- |
| **高低频磨皮（AI 预修）** | 两层内容是一张修过一遍的参考图（合成结果 = 参考图），色块已平、痘印已淡 | 高频层点掉残留细节，低频层铺色 |
| **双曲线磨皮（AI 预修）** | 提亮 / 压暗蒙版已按差值预涂 70%，浓度按每像素自己的亮度反算 | 补白、涂黑收尾 |
| **中性灰磨皮（AI 预修）** | 灰层不是平的 128，而是按柔光公式反解出的 128±偏移 | 5–15% 白 / 黑画笔收尾，`#808080` 擦回 |

参考图两条路，参数 `source` 选：

- **AI 参考**：整层交给 ComfyUI 做一次整图低重绘（`denoise` 默认 0.35，走
  `VAEEncode → KSampler` 的 img2img 工作流，不是 inpaint——inpaint 会把整个
  latent 清空，出来的是另一张脸）。它认得「这是皮肤」：痘印、泛红、色块被推平，
  五官与轮廓留住。提示词可以直接写中文（`prompt_tools` 词表），留空用内置的
  `clean natural skin`。
- **本地参考**：整层降采样再放大当低通，毫秒级、零依赖；本质是「自动双曲线」。

规则：

1. 连不上 ComfyUI 时先按「AI 环境」里选好的目录**自动拉起服务**；还是不行就**退回本地参考**，并在提示里说清原因——不静默失败，
   也不弹一堆报错。
2. **有选区时只在选区内预修**，选区外逐像素等于原图（参考图整层混合，选区外
   alpha=0）。
3. 预修不是 100%：双曲线与中性灰默认补 70%，剩下的留给画笔。设 0% 等于原版
   插件（全黑蒙版 / 平灰层）。
4. 参数里那个 `radius` 在 AI 模式下不影响参考图（AI 自己按底模选 512 / 1024），
   只在 `local` 模式下当低通截止半径。

回归（两套，都不需要显卡）：

```bash
python tools/check_retouch_ai.py          # 87 条：数学 / 柔光反解 / img2img 工作流 / mock 端到端 / 源码约束
python tools/check_retouch.py             # 真 GIMP，76 条：三支磨皮的结构、滤镜、恒等、画笔、无 alpha 图
python tools/check_observe.py             # 真 GIMP，57 条：六种观察层的结构、滤镜、效果方向、暗图
python tools/check_luminosity_mask.py     # 真 GIMP，51 条：七条明度通道的映射表、内容、幂等
# 真 GIMP，67 条：结构、预涂蒙版、灰层、选区、AI 退回
gimp-console -b "exec(open('tools/check_retouch_ai_gimp.py').read())"
```

### ComfyUI 起不来 / AI 那一路没反应

三个症状，一个根因链条，从下往上查：

| 现象 | 真正的原因 | 怎么办 |
| --- | --- | --- |
| 插件跑完提示「ComfyUI was not reachable」，出来的是本地参考 | 8188 上没人监听 | 先起 ComfyUI，等窗口里出现 `To see the GUI go to` 再跑插件 |
| 双击 `start-comfyui.bat`，窗口一闪就关 | 显卡没被驱动认到：torch 在 import 阶段就抛 `RuntimeError: No CUDA GPUs are available`，ComfyUI 走不到「起服务」那一步 | 新版启动脚本探测不到显卡会自动加 `--cpu`；慢一些，但参考图照样能生成 |
| 上面那条报错对应的设备管理器里，显卡标着 **Code 43** | Windows 把这个设备停了（`CM_PROB_FAILED_POST_START`），重启也没用 | 重装 NVIDIA 驱动（官网 Game Ready，安装时选「自定义 → 执行清洁安装」）。这是系统层问题，插件改不了 |

一行自查：

```bash
curl -s -o /dev/null -w "%{http_code}\n" http://127.0.0.1:8188/system_stats   # 200 才算活
```

插件不会静默失败：`source=ai` 但连不上时退回本地参考，并把「下一步做什么」
写进状态消息（服务没开 / 一闪就关多半是 Code 43 / 没装过），不是只丢一个
`URLError`。

**启动脚本里一个中文都别放。** cmd 在 `chcp 65001` 下是按字节偏移回读批处理
文件的，中文行会让偏移漂移：实测 `for /f` 之后的中文行会被截断成
「`'xx'` 不是内部或外部命令」，`goto` 标签之后的行会被整个吞掉，最后表现成
「脚本跑到一半没了」。所以 `start-comfyui.bat` 里全 ASCII，中文提示写在旁边
的 txt / md 里，用 `type` 原样打出来——`type` 只搬字节，不解析。

取探测结果也别用 `for /f`：实测同一个 `python -c` 手动跑返回 `1`，
`for /f` 却什么都没抓到，于是显卡好好的也被判成「没有显卡」。改成
python 的退出码 + `if errorlevel 1 set EXTRA=--cpu`，稳定得多。

### Python 插件：plugin/ai-inpaint（AI 局部重绘）

**选区 + 一句提示词 → 本机 ComfyUI 重画 → 贴回成带蒙版的新图层**。框住想改的
地方，跑 **SuperMrWang → AI → AI Inpaint…**，选区内换成 AI 重绘的像素，边界靠
羽化过的选区蒙版过渡，原图那层不动。

菜单下有三个入口，前两个是同一个实现：

| 菜单项 | 问你的东西 | 什么时候用 |
| --- | --- | --- |
| **AI Inpaint…** | 画什么（`prompt`）+ 画什么主体（`preset` 下拉）+ 不要什么（`negative`）+ 出几张（`variations`）+ 要不要挑（`pick`） | 日常。几个框，其余参数用默认值 |
| **AI Inpaint (Advanced)…** | 上面几项 + `server` / `checkpoint`（下拉）/ `steps` / `cfg` / `seed` / `denoise` / `grow` / `grow-mask-by` / `feather` / `timeout` / `keep-mask` / `scale` | 要复现同一张结果、要挑底模、要调步数或降 `denoise` 保结构 |
| **AI Select by Name…** | 要选什么（`object`，英文名词）+ SAM2 档位 / 阈值 / 外扩 / **平移** | 不想手描（头发、耳垂、衣服边缘），或者想让选区精确贴住一个物体 |
| **AI Expand (Outpaint)…** | 扩哪几边（`edges`）+ 每边多少像素（`amount`）+ 提示词 + 出几张 | 构图太紧、要加天空/地面/左右留白。原图一个像素都不动 |
| **AI Upscale…** | 放大模型（下拉）+ 倍率（2~4） | 缩略图要出大图、老照片提分辨率。放大是细节不是插值 |
| **AI Environment…** | 不问你，直接报状态（连上没、版本、有哪些底模）+ 手选目录 / 启动 / 停止 | 第一次装 ComfyUI、装在别的盘、服务没起、想换模型 |

为什么拆两个：GIMP 的参数对话框是一次性把参数全铺开的，没法折叠。十几个采样
参数一摆，真正要填的那个框就被埋掉了——用起来像「只能重绘、不能指定画什么」。
简版只留「画什么 / 画哪个主体 / 不要什么」。

### 扩图（AI Expand / Outpaint）

把画布往外扩一圈，让模型把空出来的地方画满。走的是和 AI 填充**同一条** inpaint
管道，不新增任何节点——区别只在蒙版是算出来的，而且**要算两张**：一张硬边的喂给
采样器（`expand_model_mask`），一张带斜坡的留给图层蒙版（`expand_mask`）。

| 参数 | 默认 | 说明 |
| --- | --- | --- |
| `prompt` | 「无缝延续、光照透视一致」 | 描述**整张图**该长什么样，不是只描述新区域 |
| `edges` | 四周 | 四周 / 左右 / 上下 / 只左 / 只右 / 只上 / 只下 |
| `amount` | 256 | 每边扩多少像素（16~4000） |
| `variations` / `pick` | 2 / 开 | 和多候选一套，挑完才贴 |
| `feather` | 24 | 新旧交界的羽化半宽（只有高级版有） |

**六条坑**（都已在代码里绕开）：

- **别给模型黑边**。新区域用边缘像素复制当起点；纯黑对模型是「一块不认识的深色
  区域」，会把旁边的肤色一起压暗（`pad_edge_rgba`）。
- **蒙版只有扩了的那一侧才有浓度**。早期版本按「到原图边界的距离」算浓度，于是
  上下不扩图时，原图最上一行也被判成 50% 要重绘——整张图被轻轻重画了一层。
  现在四个方向各自算斜坡再取 max，没扩的方向严格是 0。
- **喂模型的蒙版必须是硬的 0/255**。ComfyUI 那条工作流的终点是 `VAEDecode` →
  `SaveImage`，**没有合成节点**，返回的是模型对整幅画布的重绘。给它一张 50% 的
  软蒙版，模型看到的是一个「半褪色」的区域，会顺手把它重建（提亮、补纹理），而
  这段重绘正好落在羽化带里——贴回去就是一圈亮边。硬蒙版还要往原图里多吃
  `feather` px，把硬边界内侧那条「不敢碰」的窄带盖掉。实测平墙面上跨交界的亮度
  爬坡从 **25 级降到 3 级以内**。尺寸也直接按比例算，不过 GIMP 缩放：二值蒙版过
  一遍双三次就又是灰的，等于白做。
- **斜坡留给图层蒙版，而且别太宽**。±24 px 的斜坡在大多数纹理上看不出来；拉到
  ±72 反而更糟，因为混合带变宽，那条偏亮的残差铺得更开。贴回后还会补一遍
  **接缝低频色差**与**颗粒匹配**（和 AI 填充共用 `quality.py`）。
- **原图一个像素都不重采样**。结果层的蒙版在原图范围内是 0，放大看也找不到
  「被重采样过一遍」的痕迹。
- **工作尺寸是硬上限**。扩完的整张画布要送进模型，而 SD 只在自己训练过的分辨率
  上画得对：1224×1120 会被 SDXL 按 1024 长边画，新带子回来要放大两三倍，必然是
  软的。想要锐就用 Flux，或者一次只扩一边、扩得少一点。

实测（RTX 3070 Ti，744×1120 左右各扩 240）：SDXL 两张候选 **35 s**，Flux 一张
**81 s**。纯色平面上能看出一条很细的接缝线（Flux 也有），纹理复杂的地方看不到
——这是模型自己的边界习性，选候选救不了。

### 超分放大（AI Upscale）

GIMP 自己的缩放是插值：放大只会变糊。这条走 ComfyUI 自带的
`UpscaleModelLoader` → `ImageUpscaleWithModel`，只要一个 **64 MB** 的权重
（4x-UltraSharp），不装任何扩展。

- **4 倍是网络原生倍率**。要 2 倍就先 4 倍再 lanczos 缩一半，比直接 2 倍插值清楚，
  耗时也一样（时间只跟原图大小有关）。
- **先算像素再动手**。输出超过 6400 万像素直接报错，说清楚「用更小的倍率，或者
  先裁出你要的那块」，而不是跑到一半内存爆掉。
- **结果是新图层**，偏移按倍率一起放大（`(5,7)` → `(10,14)`），原层原样留着。

实测：744×1120 → 1488×2240（2 倍，实际走 4 倍再回缩）**10 秒**；皮肤略微变干净、
发丝与布料边缘明显变实，没有塑料感或白边。补权重：
`python tools/setup_comfy.py --only upscale`（64 MB）。

### 按名称自动选区（AI Select by Name…）

手描「耳朵」「头发边缘」很难描准，写一句英文名词反而更贴：

    SuperMrWang → AI → AI Select by Name…    object = ear

它把当前图层送去 ComfyUI，走 ComfyUI-RMBG 里的 **SAM2Segment**：GroundingDINO
把文字变成候选框，SAM2 按框切出蒙版，蒙版转成**普通 GIMP 选区**——之后 AI 填充、
调色、局部模糊、抠图都能接着用，这一步本身不动任何像素。实测（744×1120 人像、
`sam2.1_hiera_tiny`）：**5.8 秒**出选区，框出 74×102 的耳朵，和手描的边界一致。

**一次性安装**（约 1.2 GB 权重 + 节点包，走 hf-mirror）：

    python tools/setup_comfy.py --only select   # 或 python tools/setup_comfy_sam2.py
    装完会自动重启 ComfyUI 并确认 SAM2Segment 已加载

它做四件事：装 `ComfyUI-RMBG` 节点包和它要的 `groundingdino-py` / `hydra-core` /
`omegaconf` / `iopath`；把 SAM2-tiny、GroundingDINO-SwinT、bert-base-uncased 下到
`models/` 对应目录；写一个 `custom_nodes/zz_bert_shim` 补丁——transformers 5.x 删掉了
`BertModel.invert_attention_mask`，而 groundingdino 的 bertwarper 直接取它，
不补的话一跑就 `AttributeError`（2026-11-24 踩的，ComfyUI-RMBG 自带的
`patch_transformers_bert()` 只补了另外两个方法）；最后回读 `/object_info` 确认节点
真的加载了（节点包是启动时注册的，不重启等于没装）。

**两条使用规则**：

- **想改这个物体本身**（换掉耳朵、去掉衣服上的字）：直接用选出来的框。
- **想在它旁边加东西**（耳环挂在耳垂下面、挂钩钉在墙上）：把 `Shift selection
  X / Y` 调一调，让选区落到物体**旁边那块留白**上。SAM2 给的是物体轮廓、不含
  留白，框住整只耳朵再写 `earring`，出来的是压在耳朵上的金环加一个黑洞——
  实测两次都是这样；选区往下挪 58 px 之后就正常了。

名字写常见名词（`ear` / `eye` / `cup` / `shoe` / `shirt`），一次一个物体。选不到
就把 `Detection threshold` 降到 0.2 试试——GroundingDINO 只认它见过的类别。

**注册顺序有个坑**：`add_menu_path()` 必须写在 `set_menu_label()` 之后。反过来
写，GIMP 会静默把菜单路径丢掉——PDB 里查得到过程、插件看着像装好了，但菜单里
什么都没有（`pluginrc` 里那条 `menu-path` 数会写成 0）。拆简版/高级版那次就是
把顺序写反了，AI 菜单整轮不见。`tools/check_ai_inpaint.py` 现在盯着这条。

需要的东西：

1. 本机跑着 ComfyUI（默认 `http://127.0.0.1:8188`，可用环境变量
   `LB_COMFY_URL` 或对话框里的「ComfyUI address」盖掉）；
2. `models/checkpoints/` 里有一份底模。自动挑底模时会**优先挑 inpaint 专用模型**
   （文件名带 `inpaint`）——它训练时见过「洞」，配上 `InpaintModelConditioning`
   才能顺着周围纹理把断口接上；没有的话普通模型也能用，走
   `VAEEncode` + `SetLatentNoiseMask`。

流程（`ai_inpaint()` 是模块级函数，`tools/check_ai_inpaint_gimp.py` 直接调它做回归）：

1. 选区外扩 `grow` 像素，外接框再带一圈 `CONTEXT_PAD`（32px）上下文；
2. 裁切框宽高对齐到 8 的整数倍，并按画布夹紧；
3. **画布补到长宽比 ≤ 2:1**（`ai_client.plan_canvas_rect()`）：超宽条先往画面里
   长高（拿真实像素当上下文），画面到边了才复制边缘像素补边，补出来的那圈贴回
   时被蒙版挡住；
4. 从**可见合成**（`Gimp.Layer.new_from_visible`）读这块像素——图层比画布小、
   带偏移时，界外取到的是下面的图层，不是黑色；
5. 选区存成蒙版 PNG 交给 ComfyUI，等 `/history` 报完成；
6. 结果 PNG 读回成图层，插在原图层正上方、偏移对回裁切框原点；羽化后的选区
   存成 `AI Mask` 通道，同时用作图层蒙版（`keep-mask` 关掉就只留蒙版不收通道）；
7. 要了多张（`variations` ≥ 2）就先打分，再**弹一个挑选窗**：几张缩略图并排、
   标着序号和分数、点一下换一张，确认后只留选中的那张（其余默认留成隐藏图层，
   勾掉开关就删掉）。批处理与「重复上次」不弹窗，直接用打分最优那张。

挑选窗只看「选区 + 30% 边距」（`candidate_picker._crop_box`）：候选图层通常
是选区的好几倍高，整块缩到 380 px 的话三张会一模一样，挑不出差别。窗口长边
有 340 px 下限，太小的选区不会被放大到糊。

高级版参数：`prompt` / `preset` / `negative` / `variations`(3, 1~4) / `pick` /
`server` / `checkpoint` / `steps`(25) / `cfg`(7.5) / `seed`(-1=每次随机) /
`denoise`(1.0) / `grow`(8) / `grow-mask-by`(8) / `feather`(4) /
`timeout`(600s) / `keep-mask` / `scale`(0=按底模)。

### 提示词怎么写（这是最影响效果的一件事）

**`prompt` 默认是空的**——不能预填一句通用文案，否则点确定的人会得到一块跟画面
毫无关系的色块。填的时候记住两件事：

1. **写「这里应该是什么」，不要写「把什么去掉」。** 想去掉一个瓶子，写
   `empty wooden table, wood grain`，别写 `remove the bottle` —— 模型没有
   「删除」这个概念，它只会照着你的字面画。要删的东西放进 `negative`
   （`bottle, glass`），它才是「别出现」的那一栏。
2. **中文可以直接写。** SD 的文本编码器是 OpenCLIP，词表里没有汉字，中文送进去
   等于**随机重绘**；所以插件在中间加了一层 `plugin/_shared/prompt_tools.py`：
   450 条常用词的中英对照，按最长匹配换掉（`画一只小猫` → `small kitten`，
   `一只小猫坐在木质桌子上` → `small kitten sitting on wooden table`）。换不掉
   的词会**点名报错**（`这些词还没收进中文词表：赛博朋克`），不会把半截中文静默
   送下去。日文/韩文不在表里，仍然会被拦。
3. **懒得写就选 `preset`。** 「画什么主体」是一个真正的下拉框：小猫 / 小狗 /
   人 / 花 / 树 / 咖啡 / 食物 / 汽车。选了「小猫」就相当于提示词前面自动带上
   `a small cat, fluffy fur, detailed eyes, sitting on the ground, soft contact
   shadow underneath`，你在 `prompt` 里补细节就行
   （`戴着一顶帽子` → `a small cat, …, soft contact shadow underneath, wearing hat`）。
   只选主体、`prompt` 留空也能跑。
   **要抹掉东西就选 `Erase (keep the background)`**：它一个词都不往提示词里加，
   只是告诉候选打分器「这一格要留空」（判据是反的，见下面「抹除时把预设切到
   Erase」）。
   预设里那半句「贴地 + 接触阴影」是 2026-11-24 加上的，原因见下一条。
4. **画立在地上的东西，一定要把「落地」写出来。** 同一块选区、同一个种子，
   `a small cat, detailed eyes` 出来是一只形体完整、但**像抠图贴上去**的猫 ——
   身体下方一点暗部都没有；补上 `sitting on the ground, soft contact shadow
   underneath` 之后，猫身下就带出一圈柔和暗部，立刻坐实了。地面反光强的场景
   （白墙、浅色木地板、雪地）尤其明显。同理：框的下沿要让在地面的接触线上，
   别贴着物体本身裁 —— 接触阴影需要那块地才能画。

以前的默认值是一句 `clean background, seamless, photorealistic, sharp focus`，
结果点开菜单直接点确定的人（很正常的行为）会得到一块跟画面毫无关系的干净色块，
2026-11-20 有用户原话反馈「它就给我随便重绘了一个东西，跟图片完全不搭」。所以
默认值改成空，宁可报错也不给默认内容。

**提示词写对了之后，影响效果的还是选区与参数**：选区只框住目标、`grow` 给足周边
上下文（8–16）、`denoise` 想保留原结构就降到 0.6–0.8。SD 系列在小面积补材质上
可靠，大面积重画或要具体物体仍会跑偏——那是模型的能力边界，不是提示词没写对。

**四个坑**（都写进了代码注释，改的时候别绕回去）：

- **蒙版方向**：ComfyUI 的 `LoadImage` 用 **alpha 倒推** mask（`mask = 1 - alpha`），
  所以「白＝要重绘」必须写成**透明**。直接送一张白底黑区的灰度图，得到的是全 0
  的 mask，跑完像素纹丝不动（2026-11-20 踩过）。`ai_client.mask_png()` 负责这件事。
- **对齐到 8**：VAE 是 8× 下采样，裁切框宽高不是 8 的倍数时 ComfyUI 会截断，
  回来的图比请求的小一圈，贴回去整体错位。`ai_client.align_rect()` 负责这件事。
- **模型必须和条件节点配对**：inpaint 专用底模（9 通道）配
  `InpaintModelConditioning`，普通底模配 `VAEEncode` + `SetLatentNoiseMask`。
  配错了不报错，只会「乱画」——2026-11-24 实测：通用 SDXL 走
  `VAEEncodeForInpaint` + denoise 1.0，把一块 260×100 的额头重绘出丝状眉毛和几
  道白痕、边界一条直线；换成 `sd-v1-5-inpainting` + 条件节点，同一块区域眉毛
  顺着原方向接上，接缝分 23.0 → 17.5。之前那条「条件节点在 v0.46 不生效」是
  蒙版/编码配错导致的误判，已复测推翻。
- **画幅比例别超过 2:1**：SD 只在自己训练过的比例附近画得对。眼睛那样的一条
  1024×400（2.56:1）送进 SDXL，整块会被画成「平涂海报 + 重复图形」——2026-11-23
  用户报的「输入 `sunglasses` 却给我一块绿色路牌」（绿底、白色箭头、两辆车）就是
  这个，**不是提示词没生效**（ComfyUI 存的 PNG 元数据里 `text` 确实是 `sunglasses`）。
  同一句提示、同样的图，把画布补成 1024×512 就正常戴上墨镜了。所以
  `plan_canvas_rect()` 一律先把画布补到 ≤2:1 再送。默认的 `negative` 里也加了
  `illustration, cartoon, flat graphic, poster`，压一压往矢量海报跑的趋势。
- **想抹掉一个东西，选区必须把它整块包住**（含它露在边上的每一截）。2026-11-24
  实测抹衣服上的 logo：第一轮只框住字母、左边漏了半截红弧，模型顺着那半截红弧又
  把 logo「重画」了一遍（选区里蓝色像素占比只从 28.4% 降到 23.7%）；把整块 logo
  连外扩一起包住后降到 **2.1%**，布料接得上看不出补过。
- **提示词写「要出现什么」，不要写 `no text, no logo`**。SD 的文本编码器不认否定，
  `no logo` 里的 `logo` 反而会把 logo 往画面里拉。抹除的时候描述周围的材质
  （`plain white cotton t-shirt fabric with soft folds`）；负向里的 `text,
  watermark` 已经默认带上了，不用自己再写。
- **抹除时把预设切到 `Erase (keep the background)`**（2026-11-24）。它不改提示词，
  只改三候选的排序尺子。同一批 Flux 候选是「重复条纹补丁 / 多出来的手 / 干净白
  布」，用「插入」尺子算出来是 1.99 / **0.80** / 2.43 —— **罚分最低的是那只多余的
  手**，贴上去的就是它：干净填色因为「和周围太像」被当成「什么都没画」，又因为
  「比周围平」被当成糊，两条都在罚它。切到 Erase 后同一批变成 1.92 / 5.29 / 1.64，
  干净那张胜出。判据改了两处：抹除模式不再罚「比周围平」（那正是正确结果的样子），
  并加了「结构密度」——选区内强梯度像素占比，编出来的主体（手指 0.27~0.40）
  会明显高出基线 0.12 被压下去。
- **两档 1024 模型在抹除上不如 SD1.5**（同一张图、同一块图、同一种子实测）：
  SDXL 把布面洗成高光白、画面底边还压出一条暗带（原始输出里就有，222→161）；
  Flux 更容易往「继续画下面那双手」上跑。真要把一块大面积的平地补干净，
  SD1.5 目前仍是最稳的一档，SDXL/Flux 更适合「加东西」。
- **凭空加物体时，选区要比物体本身大一圈**，而且要包含它「挂」上去的那个部位。
  2026-11-24 在耳垂上加金耳环：70×100 的框从耳垂下沿往下框，框里留出 55 px 的
  悬挂空间，一次就拿到了挂在耳垂上、光照和皮肤一致的结果；框如果只贴着耳垂，
  模型没有地方画环，就会把耳垂一起重画。

**选区别框太大。** 蒙版里画多少，模型就重画多少：框满一整块眼睛区域，模型就会
把墨镜按整块的大小画出来（结果是一副「巨大墨镜」），因为它没有「戴在脸上」这个
尺度概念。想把眼镜戴上，选区贴着眼镜该在的位置框一条，上下别带上额头和脸颊。

**一键装环境**（Windows，`tools/setup-ai.bat` 双击即可）：

```bat
tools\setup-ai.bat                      :: 装到 %USERPROFILE%\SuperMrWang-AI，默认 SDXL
tools\setup-ai.bat --model sd15         :: 体积小一半、速度快约 3 倍
tools\setup-ai.bat --dir D://lb-ai       :: 换目录（需要 ~16 GB 空闲）
tools\setup-ai.bat --cpu                :: 没有 N 卡：能跑，一张 512² 要 1~3 分钟
tools\setup-ai.bat --verify             :: 只体检已装好的环境
```

**装了插件的人不用去找这个 bat**：菜单里 **SuperMrWang → AI → AI Environment…**
就是它的图形入口（`lb-plugin-ai-env`，零参数，不改图）。对话框开出来先做体检，
按钮分两排：

| 按钮 | 干什么 |
| --- | --- |
| **Start** | 直接 `python main.py --listen 127.0.0.1 --port 8188` 起服务——**后台进程，不弹控制台**，输出写进 `comfyui.log`；找不到解释器时才退回 `start-comfyui.bat` |
| **Stop** | 停掉**插件自己起的**那个进程（`taskkill /T /F`）；别人起的服务不会被误杀 |
| **Choose folder…** | **手动指定 ComfyUI 装在哪**（选含 `main.py` 的目录，或包着 `ComfyUI/` 的外层目录），存进配置文件，下回不用再选 |
| **Choose python…** | 目录里找不到解释器（或想指定某个 venv）时，手动指一个 `python.exe` |
| **One-click install…** | 跑 `setup-ai.bat`（首次约 10 GB，一个窗口里跑完，跑完回来点 Start） |
| **Model folder** | 打开 `<安装目录>\ComfyUI\models\checkpoints`，往里丢模型最省事 |
| **Refresh** | 重新探一次：连上了没、版本、有哪些底模，以及**日志最后几行** |

下面还有一个勾选框 **「ComfyUI 没在运行时自动启动」**（默认开）。勾着的话，
每次跑 AI 操作前插件会先探一下 `/system_stats`，连不上就按你选的目录**自己把
服务拉起来、等它就绪**，再继续重绘——不用先手动开一个服务。启动期间 GIMP 的
进度条会转，界面不假死；超过 180 秒没起来就把 `comfyui.log` 的尾巴端给你。

**配置存在哪、长什么样**（`comfy_launcher.config_path()`）：

| 平台 | 路径 |
| --- | --- |
| Windows | `%APPDATA%\SuperMrWang\comfyui.json` |
| Linux / macOS | `~/.config/SuperMrWang/comfyui.json` |

```json
{
  "auto_start": true,
  "extra_args": "",
  "home": "D:\\ComfyUI",
  "python": "D:\\ComfyUI\\py312\\python.exe",
  "url": ""
}
```

`home` 是目录、`python` 留空就自动找（`py312/`、`python_embeded/`、`venv/Scripts/`、
`.venv/`、外层目录的 `py3xx/` 依次试）；`url` 留空 = `http://127.0.0.1:8188`，
也可以继续用环境变量 `LB_COMFY_URL` / `LB_COMFY_HOME` 盖掉。想手工改配置也行，
插件下次读的就是这个文件（`LB_COMFY_CONFIG` 可以把整个路径换掉）。

**自动启动只用「你手选过的目录」，不会去猜。** 猜出来的目录只出现在状态文字里
（「这儿好像有一个，点 Choose folder 确认一下」）。原因很实在：猜错一次就是
「拿另一个 Python 去起别人的 ComfyUI」，报错全是 `ModuleNotFoundError`，比不起
更难查——2026-11-23 写这条时回归里就踩过一次。目录一个字都没选过时，
`ensure_running()` 直接告诉你「去 AI Environment 里选」，然后 AI 那一路退回本地
参考（磨皮）或报错（重绘）。

没有显卡、`torch.cuda.is_available()` 为假时，ComfyUI 会在 import 阶段就退出。
自动启动会看日志：退出且提到 CUDA → 用 `--cpu` 再来一次（慢，但出得来图）。
`stop()` 之后 pid 也会从 `comfyui-run.json` 里清掉，不会拿着一个死 pid 乱打。

上面那一块是**实时状态**：连不上会写清是「服务没开」还是「压根没装」，模型清单
会按家族和「inpaint 专用 / 非 inpaint」标出来（`checkpoint_note()`）。做这个入口的原因是：
拿到单支插件包的人只有一个 zip，既不知道仓库在哪、也不会去开终端翻 `tools/`。

安装器跟着插件走：`install-plugin.sh` 会把 `tools/setup-ai.bat` + `setup_ai.py` +
`setup_comfy.py` + `setup-comfy.bat` 复制成 `plug-ins/ai-setup/`，插件按
`<插件目录>/ai-setup/`、`../ai-setup/`、`../../tools/` 依次找（`find_installer()`）。
没有 Windows 桌面时（`os.startfile` 不可用）只报路径，不假装成功。

两个 bat 分工：`setup-ai.bat` 是「连 ComfyUI 都没有」——装嵌入式 Python、torch、
ComfyUI 和一份底模；`setup-comfy.bat` 是「已经有 ComfyUI，只缺模型/节点包」——
先体检、问一句「现在下载吗」，再交给 `setup_comfy.py`。它默认只下 `--tier min`
（4.3 GB），要 SDXL / 选区 / 抠图再给 `--assets std`。

它自己下载一份嵌入式 Python（不碰系统环境），再装 torch cu128、ComfyUI 和一份
底模，最后起服务自检一遍。**为什么不是一个 zip**：torch 的 CUDA 轮子 2.5 GB、
底模 2~7 GB，打进包里既过不了分发许可，也没人愿意下一个 10 GB 的安装包。
普通 PyPI 包走清华源（`LB_PYPI_MIRROR` 可改），CUDA 轮子只能走官方源。

三个坑写进了脚本，改的时候别绕回去：

- `torch` / `torchvision` / `torchaudio` 要从 `requirements.txt` 里**整行**剔掉，
  否则会按 requirements 的版本号重装成 CPU 版。但只能剔这三行——用
  `grep -v "^torch"` 会把 `torchsde` 一起删掉，缺依赖直接起不来。
- 嵌入式 Python 要先改 `python312._pth`（加 `Lib\site-packages` 和 `import site`），
  否则 pip 装完 import 不到任何东西。
- `.bat` 里不能有嵌套 `if (...)` 块配 `>=`：cmd 会把 `>` 当重定向，报
  `... was unexpected at this time`。全用 `goto`。

**换模型**：把 `.safetensors` 丢进 `<安装目录>\ComfyUI\models\checkpoints\`，
重启服务即可。

### 一条命令把 ComfyUI 那边的依赖下齐

插件本身是个压缩包，但 AI 那几个功能真正要的东西都在 ComfyUI 那一侧：模型要放进
五个不同目录、Flux 还要一个自定义节点包、按名称选区还要另一个节点包和 1.1 GB
权重。**让用户自己对着文档放文件，是这个项目最容易失败的地方**，所以有一条
入口把这件事包干：

```bash
python tools/setup_comfy.py --check     # 先体检：缺什么、多大、装在哪
python tools/setup_comfy.py             # 默认档：inpaint 两档 + 选区 + 抠图
python tools/setup_comfy.py --tier min  # 最小可用：只 SD1.5-inpaint（4.3 GB）
python tools/setup_comfy.py --tier full # 再加 Flux.1 Fill（12 GB）
```

它会做六件事，少一件用户就会卡住：

1. **自己找 ComfyUI。** 便携包（`ComfyUI/` + `python_embeded/`）、直接指到源码、
   以及 `tools/setup_ai.py` 装的（`py/` + `ComfyUI/`）三种布局都认；目录来源是
   `--home` → 插件里选过的那个（`comfyui.json`）→ 常见路径。找不到解释器时不再
   瞎猜，直接列「该填哪个 python.exe」。——`detect()` 之前不认 `py/python.exe`，
   于是用它装的 ComfyUI 在插件里被判成「有 main.py 没解释器」，自动启动全废。
2. **装节点包，并且和它的 pip 依赖成对。** `ComfyUI-GGUF`（Flux 的 `.gguf`
   主干）+ `gguf/sentencepiece/protobuf`；`ComfyUI-RMBG`（SAM2Segment / RMBG）
   + `groundingdino-py/hydra-core/omegaconf/iopath`。装了节点包却漏了 pip 依赖，
   ComfyUI 启动时那个节点直接消失——比不装更难查。没有 `git` 或 GitHub 不通时
   走源码 zip + 代理前缀。
3. **权重带断点续传、能换镜像。** 先写 `.part` 再改名，半截文件不会让 ComfyUI
   读到；`hf-mirror.com` → `huggingface.co` 按顺序试，换源不丢进度（两边是同一份
   文件）；落盘尺寸和台账对不上就重下——**尺寸是「装好了没」的唯一判据**。
4. **开跑前算磁盘**，别下到 90% 才写不进去。
5. **只有节点/补丁变了才重启**（模型文件是扫目录的，新增不用重启），重启会等到
   `/system_stats` 真的通，不是 spawn 完就宣布成功。
6. **回读服务端**：`/object_info` 里看不见的模型等于没装，所以最后会问一遍
   「底模几个、gguf 主干几个、节点加载了没」。停旧进程时不信 `comfyui-run.json`
   里的 pid，端口还占着就按端口找真身（`netstat`/`lsof`）。

Flux 那一档不是换个底模那么简单，整张节点图都不一样：主干走 `UnetLoaderGGUF`，
文本编码器拆成 T5-XXL + CLIP-L 两个（`DualCLIPLoader`，`type=flux`），解码用单独的
`ae`，提示词强度由 `FluxGuidance`（默认 30）管而不是 `cfg`（固定 1.0）。所以
`inpaint()` 一看到 `.gguf` 或名字带 flux 就整张换掉
（`build_flux_inpaint_workflow()`），不会拿 SD 的图去凑；四个文件缺一个都跑不起来，
`flux_assets()` 会点名缺哪个、该放哪个目录。

| 档 | 下什么 | 大小 | 值得知道 |
|---|---|---|---|
| `min` | `sd-v1-5-inpainting.ckpt` | 4.3 GB | 9 通道专用，能跑就够 |
| `std`（默认） | + `sd_xl_base_1.0_inpainting_0.1.safetensors`、SAM2 + GroundingDINO + BERT、RMBG-2.0 | 12.4 GB | 「自动」优先挑这档 SDXL |
| `full` | + Flux.1 Fill（主干 / T5 / CLIP-L / ae） | 24 GB | 8 GB 卡单张 1~3 分钟，**许可禁止商用** |

老的 `tools/fetch_models.py sdxl|flux` 和 `tools/setup_comfy_sam2.py` 还在，它们
现在只是把参数转发给 `setup_comfy.py --only …`（老文档、老习惯都不用改）。

插件按文件名认家族：带 `xl` / `sdxl` 的按 **1024** 长边送图，其余按 **512**；
裁切框先缩放到这个尺寸、回来再缩回原尺寸贴（`detect_family()` / `work_scale()`，
倍率限制在 0.25×–4×）。所以「换模型」不需要改代码，只需要一份文件。



**多个模型时怎么选**（高级版的 `checkpoint` 是下拉，不是手打文件名）：

1. **自动（推荐）** —— 默认值 `auto`。优先挑 **inpaint 专用**模型，其中再优先
   SDXL 那一档（细节和语义理解明显强过 SD1.5，2026-11-24 在同一块地板上画猫
   对比出来的），一个 inpaint 模型都没有才挑第一个普通模型（`first_checkpoint()`）。
   选中的模型决定走哪条条件路径，见上面「模型必须和条件节点配对」。
   **Flux 不进自动**：它慢一个数量级，自动挑会让人以为插件卡死了。
2. **点名要哪个** —— 下拉里的候选项是**当场问 ComfyUI 要的**
   （SD 系问 `/object_info/CheckpointLoaderSimple`，Flux 系问
   `UnetLoaderGGUF`，两张表合成一张，见 `models()`），每项后面标着家族和舒适尺寸：
   `juggernautXL_v9.safetensors（SDXL · 1024）`、
   `dreamshaper_8.safetensors（SD1.5 · 512）`、
   `sd-v1-5-inpainting.ckpt（inpaint 专用 · 推荐）`、
   `flux1-fill-dev-Q4_K_S.gguf（Flux · 质量最好，慢）`。
   选谁就用谁，`family_target()` 据此决定送 1024 还是 512。
3. **不想每次选** —— 环境变量 `LB_COMFY_CKPT` 写完整文件名，自动挑就固定用它；
   名字对不上时安静退回自动挑，不报错。

下拉是在**注册菜单时**建的，所以有个前提：GIMP 启动那一刻 ComfyUI 得在跑。
没跑（或 1.5 秒没回）就退回老文本框，让用户手写文件名——**绝不让连不上服务
这件事拖慢 GIMP 启动**。换个模型/刚开了服务，重开 GIMP 即可刷新列表。

**为什么不把「自动」做得更聪明**（比如按显存挑模型）：ComfyUI 的 `/object_info`
不给模型大小和显存需求，SDXL 也可能只有 2 GB 的特化版；按名字猜比让用户选更
容易错，所以只做「跳过 inpaint 专用」这一条确定无害的规则。

实测（RTX 3070 Ti 8 GB，同一张图、同一个蒙版）：

| 底模 | 体积 | 送图尺寸 | 单次耗时 | 表现 |
|---|---|---|---|---|
| SD1.5 fp16 | 2.1 GB | 512 | 5.7 s | 小面积补背景稳；大面积会糊成色块 |
| SDXL base 1.0 | 6.9 GB | 856×1024 | 17.5 s | 能画出木纹/陶盆这类材质，颜色更听提示词；但**上下文一致性**仍会崩（见下） |
| SDXL inpaint 0.1 | 6.9 GB | 1024×768 | 30~42 s | 9 通道专用：地板上画猫能画出趴姿、毛色分层、接触阴影，接缝看不出来（SD1.5 那版是「糊的正面坐姿」） |
| Flux.1 Fill dev Q4 | 6.8 + 5.2 GB | 1024×768 | 74~84 s | **最好的一档**：同一句提示词，橘猫的毛尖和眼神都是清楚的；狗这一栏 SD1.5 糊成团、SDXL 画了两只，Flux 给一只奶油色小狗、四条腿落地 |

**三档实测的差别（2026-11-24，同一张空房间地板、同一块选区、同一句提示词）**：

- **SD1.5 inpaint**：猫能坐住，但毛发是一团、正面发糊；狗的前腿糊在一起。
- **SDXL inpaint**：形体和透视对了，能画出趴姿和接触阴影；但**语义跟随不稳**
  ——同一句「a small cream puppy」它画了两只狗（一远一近），颜色也不对；
  提示词里加上 `one single` 才收住，猫那版则把光打得有点过曝。
- **Flux.1 Fill**：形体、材质、跟随度都是另一个级别；猫趴着抬头、毛尖清楚，
  狗是**一只**奶油色小狗、四条腿都在地上。代价是 8 GB 卡 74~84 秒一张，
  且要独占一份 T5（约 5 GB 常驻在磁盘上）。

**「换大模型」能解决的和你以为的不一样。** 实拍图上去掉一只苹果，SD1.5 给的是
一团糊，SDXL 给的是一块**纹理清楚、方向不对**的木头——清晰度上去了，但它不理解
桌面的透视和光照方向，边缘还会留一圈可见的圆。这是 SD 系列 inpaint 的固有短板
（蒙版区被当作独立小图重绘），不是链路问题。真要「看不出来」，得往三个方向走：
蒙版画准 + `grow` 给足上下文、`denoise` 降到 0.6~0.8 保留原结构、或者换
Flux.1-Fill 这类**专门为 inpaint 训练**的模型（12B，8 GB 显存要走 GGUF Q4 +
分块 offload，单张 1~3 分钟；注意它的许可**禁止商用**）。


回归（两套，都不需要显卡）：

```bash
# 342 条：PNG 编解码、蒙版方向、对齐、工作流（SD / Flux / 超分三套图）、
#        mock 端到端、中文词表与预设、Flux 资产挑选与缺文件提示、抹除模式的
#        候选打分、扩图的补边与羽化蒙版、/object_info 的三种下拉写法
python tools/check_ai_inpaint.py
"D:/fastsoftware/GIMP 3/bin/gimp-console-3.2.exe" -i -c -d -f \
    --batch-interpreter=python-fu-eval \
    -b "exec(open(r'<repo>/tools/check_ai_inpaint_gimp.py', encoding='utf-8').read())" --quit
# 130 条：真 GIMP 里的选区→蒙版→贴回、中文/预设提示词、抹除预设的判据开关、
#         候选挑选窗（裁切窗口 / 默认选中 / 点击换张 / 保留与删除）、
#         扩图（画布长大、原图层平移、蒙版、0 像素误用）、
#         超分（尺寸、偏移按倍率对齐、像素预算）、简版与高级版的参数装配、
#         按名称选区与蒙版平移
```

`tools/mock_comfy.py` 也能单独起一个假服务（不带参数就监听 8188），想在没有模型
的机器上点一遍菜单时用：

```bash
python tools/mock_comfy.py --port 8188        # 重绘结果 = 蒙版区填成固定蓝色
```

**AI Inpaint 不在 79 个算子里**：它是 Python 插件，不编进 GEGL 模块，也不需要
`./build.sh`。`./install-plugin.sh` 会把 `plugin/ai-inpaint/` 和它依赖的
`plugin/_shared/` 一起装到 GIMP 用户插件目录。

站点上现在有它自己的页面与单独下载包（`docs/plugins/ai-inpaint.html`、
`docs/download/gegl-color-ops-plugin-ai-inpaint.zip`），包里额外带一个
`ai-setup/`：`setup-ai.bat` + `setup_ai.py`。没有 ComfyUI 的人下这一个包就有
插件和安装器，不用回仓库翻。整包里同样带 `plugins/ai-setup/`。这条规格靠
`PLUGIN_SPECS` 的 `setup=True` 打开（`site_build._zip_add_setup()` 负责塞文件）。

## 命名与代码风格约定

改代码时请沿用下面几条，`python tools/normalize_headers.py --write` 可自动重排文件头。

**1. 名字三件套**

```
name             lb:<kebab-case>          GEGL 唯一 id，也是 GIMP 存进 XCF 的字符串，别乱改
gimp:menu-label  <短名>                    菜单里显示的字，尽量 ≤ 16 字符
title            <短名>                    搜索动作 / fx 名用；需要更完整的说法就换词，不加括号
```

菜单名规则：名词短语、首字母大写、**不加括号、不加省略号**、不用 "Plus/Hyper" 这类无信息词。
`Channel Mixer Plus`、`Mask by Color` 属固定叫法，保留。模型/来源（HSL、RGB、RAW 编辑器等）
一律写进 `description`，避免菜单与选项面板被括号撑宽。

**不得与 GIMP / GEGL 自带算子重名**。GIMP 3 自带 `Exposure`（`gegl:exposure`）、
`Vibrance`（`gegl:vibrance`）、`Make Gray`（`gegl:gray`），所以本工程的三个算子改名为
`Exposure EV`、`Black & White`、`Natural Saturation`。新增算子前先跑一次
`gegl --list-all` + `gegl --info` 查标题，或用下面的片段一次列出所有重名：

```bash
for op in $(gegl --list-all); do gegl --info "$op"; done | grep '^title ' | sort | uniq -d
```

**2. `GEGL_OP_NAME` 必须带 `lb_` 前缀**

它决定注册的 GType 名，GEGL 用裸字符串注册，不带命名空间会与核心算子撞名——
例如写成 `exposure` 会撞上 GEGL 自带的 `gegl:exposure`，后果是该算子**静默加载失败**
（`gegl --info` 查不到，但编译、安装全都没报错）。所以统一 `lb_<snake_case>`。

**3. 文件头注释盒（78 列，中英双语）**

```c
/* ===========================================================================
 * SuperMrWang · GEGL 算子 / GEGL Operation
 * ---------------------------------------------------------------------------
 * id         lb:xxx
 * menu       菜单名
 * purpose    一句话说清做什么
 *            One line on what the op does.
 * algorithm  核心思路，可续行
 *            Core idea, wrapped in English.
 * type       GeglOperationPointFilter（逐像素 / per-pixel）
 * reference  算法来源（可选，没有就整段省略）
 * license    GPL-3.0-or-later，见工程根目录 LICENSE
 *            GPL-3.0-or-later, see LICENSE at the project root
 * ======================================================================== */
```

字段固定 6 个（`id` / `menu` / `purpose` / `algorithm` / `type` / `reference` / `license`），
每段**先中文、后英文**，工具按 78 列自动折行（CJK 记 2 列，URL 不拆）。
`tools/normalize_headers.py` 里的 `OPS` 表就是唯一数据源，改元数据只改那一处。

**4. include 顺序固定**

```c
#include "config.h"
#include <glib/gi18n-lib.h>
#include <math.h>
#include <string.h>   /* 仅在用到 memset/memcpy 时 */
```

`#ifdef GEGL_PROPERTIES` 之后空一行；行尾一律 LF。

**5. 代码内分隔线统一一种**

```c
/* ---- 段名 ------------------------------------------------------------- */
```

原来混用 `// ====`、`/* ---- */`、`// 注释` 的写法已统一成上面这种，整行注释也一律 `/* */`。
分隔线同样双语：`/* ---- 主处理 / main processing ---- */`。

**7. 色彩域：逐像素运算一律用感知（伽马）格式**

```c
/* 输入/输出钉成感知格式，公式拿到的才是伽马值
 * Pin the pads to the perceptual format so the maths sees gamma values */
static const Babl *
perceptual_format (GeglOperation *op)
{
  return babl_format_with_space ("R~G~B~A float",
                                 gegl_operation_get_source_space (op, "input"));
}
```

babl 的 `RGBA float` 是**线性光**；按 8bit sRGB 伽马域逆向的公式若声明它，
babl 会把伽马值转成线性值再喂进来，结果整体偏移（黑白纯红 red=40 应为 102，
实测 170；曝光 +1EV 只顶 0.45 档）。曾把 8 个算子钉成线性光，2026-11-10 全部
改回感知格式（`R~G~B~A float`，随图像色彩空间走，`hue-saturation` 一直是对的）。
例外：`vibrance-hyper` 内部自己做线性 RGB→XYZ，天然需要线性光，
保留 `RGBA float`；`lab-levels` 则直接在 babl `CIE Lab alpha float`
（D50 白点，与 GIMP 原生 Lab 工具一致）上逐通道工作，也不属感知/线性之争。

**8. 所有注释中英双语**

```c
/* 中文说明 / English note */          // 一行放得下就单行
/* 中文说明
 * English note. */                  // 否则中文在上、英文在下
gfloat a = 1.0f;   /* 中文 / English */   // 行尾注释同理
```

维护用 `tools/i18n_blocks.py`（按「注释块」定位，不碰代码）：

```bash
python tools/i18n_blocks.py todo                     # 找出缺中文或缺英文的块
python tools/i18n_blocks.py scan <算子名>             # 列出块号 / 行号 / 原文
python tools/i18n_blocks.py apply <算子名> <map.json> # 按块号替换（写盘前校验代码字符未变）
python tools/i18n_blocks.py check                    # 与 git HEAD 比对代码本体是否零改动
```

映射文件里 `{"zh": "...", "en": "..."}` 由工具自动排版，`{"div": "名称"}` 生成分隔线，
`{"tail": "..."}` 只改行尾注释，`null` 表示删除该块（用于合并重复的中英两块）。

## GIMP 自带的 Python 与 numpy

GIMP 3 for Windows 自带一个**精简、无 pip** 的 Python（当前 3.14.10，MSYS2/MinGW
构建），插件跑在里面。想在插件里用 numpy，不能 `pip install`，也不能拿系统 Python
装——两边互相看不见。

```bash
python tools/install_gimp_numpy.py           # 自动找 GIMP 与 MSYS2
python tools/install_gimp_numpy.py --check   # 只验证
```

它会做四件事：从 MSYS2 的 `ucrt64` 拿 `mingw-w64-ucrt-x86_64-python-numpy`
（必要时 `pacman -S`），覆盖复制进 GIMP 的 `site-packages`，把
`.cp314-mingw_x86_64_ucrt_gnu.pyd` **改名成 `..._ucrt_llvm.pyd`**，再把
`libopenblas / libgfortran / libgcc_s_seh / libgomp / libstdc++ / libquadmath`
补进 `GIMP/bin`（只补缺的，不覆盖）。

**为什么必须用 MinGW 构建的那一份**（两个坑，都很安静）：

1. GIMP 的 `sysconfig.get_config_var('EXT_SUFFIX')` 是
   `.cp314-mingw_x86_64_ucrt_llvm.pyd`，PyPI 官方 wheel 是 `.cp314-win_amd64.pyd`。
   不解压改名 → `ModuleNotFoundError`；改名 → 它导入表里要 `python314.dll`，
   GIMP 只有 `libpython3.14.dll`，于是 `DLL load failed`。
2. 有人会想「拷一份 `libpython3.14.dll` 改名成 `python314.dll` 不就行了」——不行。
   加载能过，但 `PyInit` 是在**另一个 CPython 实例**里创建的，返回时报
   `initialization of _multiarray_umath did not return an extension module`。
   MSYS2 那份链接的是 `libpython3.14.dll`，和 GIMP 是同一个实例，所以能用。

装好后在 GIMP 进程内实测：`numpy 2.4.6` + OpenBLAS，`linalg.solve(1000×1000)`
约 **0.015 秒**。GIMP 升级会换成新的 `python3.XX` 目录，**升级后要重跑一次**
（脚本幂等，不删任何已有文件）。

## 构建

**方式一：gcc 直编（Windows/MSYS2、Linux、macOS 通用，已验证）**

```bash
cd gegl-color-ops
./build.sh                 # 产物在 build/ 下，41 个 .dll/.so/.dylib
```

脚本会自动探测 `gegl-0.4.pc`（先试 `D:/fastsoftware/GIMP 3/lib/pkgconfig` 等常见位置），也可手动指定：

```bash
export PKG_CONFIG_PATH="/d/fastsoftware/GIMP 3/lib/pkgconfig"
./build.sh
```

**方式二：meson（等价，适合 CI）**

```bash
export PKG_CONFIG_PATH="/d/fastsoftware/GIMP 3/lib/pkgconfig"
meson setup build-meson && ninja -C build-meson
```

两个关键编译约定（改工程时别破坏）：

1. `-I<算子目录>` 必须存在——`gegl-op.h` 会通过 `GEGL_OP_C_SOURCE` 把该 `.c` 自身再包含一次；
2. `GEGL_OP_C_SOURCE` 的文件名必须与磁盘上真实文件名**完全一致**，否则编译报找不到文件。

## 三台机器的分工（产物怎么合流）

代码只在一台机器上写，三份二进制各自有归属目录，**互不覆盖**：

| 产物 | 谁编 | 落在 | 推到 |
|---|---|---|---|
| Windows x64 `.dll` | 开发机（MSYS2 gcc） | `dist/windows-x64/` | `main` |
| Linux x86_64 `.so` | GitHub Actions（meson） | `dist/linux-x64/` | CI artifact，人工取回 |
| macOS arm64 `.dylib` | 一台 Apple Silicon Mac | `dist/macos-arm64/` | `dist/mac` 分支 |

在 Mac 上出那一份：

```bash
brew install gegl
./tools/dist_mac.sh              # pull --rebase → build.sh → make_dist → 只提交本平台 → 推 dist/mac
./tools/dist_mac.sh --dry-run    # 只看看会提交什么
```

开发机取 macOS 产物：`git fetch origin && git merge origin/dist/mac --no-ff`（只带进那一个目录）。
合并之后重跑 `python tools/site_build.py`，主页与下载页会自动多出 macOS 的算子整包、
插件整包和每个算子页的 `.dylib` 直链；没合并时那两处退回「从 Actions 下」的提示，
构建不报错。

三条必须守的规则，破一条就会出事：

1. **谁都不许写别人的目录**。二进制冲突**没法 merge**，只能整份选一边，一不小心
   就把另一平台攒齐的产物覆盖掉。`tools/make_dist.py` 只在 `build/` 里有该平台产物
   时才动那个目录，没有就跳过——所以同一个脚本在 Windows 上跑不会碰 `dist/macos-arm64`。
2. **生成清单前必须先 `git pull --rebase`**。`dist/manifest.csv` 和
   `dist/SHA256SUMS.txt` 是三个平台共用的，清单按「磁盘上现有文件」重算；不先同步
   就没有另外两个平台的行，一提交就把它们抹掉。`dist_mac.sh` 把 pull 放在第一步就是
   为了这个。
3. **macOS 产物走 `dist/mac` 分支，不直接进 main**。main 的提交序列只跟代码走，
   产物按需合进来，历史干净、review 也看得清。

## 安装

```bash
./install.sh            # 编译 + 复制到用户插件目录
./install.sh --verify   # 复制后再用 gegl CLI 逐个确认注册
./install.sh --gimp     # 装进 GIMP 自己的 lib/gegl-0.4（找不到会报错，可用 GIMP_GEGL_DIR=... 指）
```

默认目标目录：

| 平台 | 路径 |
|---|---|
| Windows | `%LOCALAPPDATA%\gegl-0.4\plug-ins` |
| Linux | `~/.local/share/gegl-0.4/plug-ins` |
| macOS | `~/Library/Application Support/gegl-0.4/plug-ins` |

**Windows 上 GIMP 只扫自己的 `<GIMP>/lib/gegl-0.4/`**，用户目录那份它看不见（两者
都放一份更糟：GEGL 会把同一个 GType 注册两次，报
`Two different plugins tried to register 'gegl_op_lb_layer_style'`）。所以 Windows
上要么先用 `--gimp`，要么手工把 `build/*.dll` 复制进 `<GIMP>/lib/gegl-0.4/`，
`locale/` 那棵树放进 `<GIMP>/share/locale/`（`common/i18n.c` 会从模块位置往上找
`locale/`、`../locale`、`../share/locale`，第三个正好命中）。`install.sh` 复制完会
检查另一处有没有同名模块，有就提示删掉一边。

装完**重启 GIMP**，在 `/`（Search Actions）里搜标题即可；GIMP 会把滤镜以非破坏性 fx 挂在图层上。
想临时试跑、不装进 GIMP：

```bash
GEGL_PATH="$PWD/build;/d/fastsoftware/GIMP 3/lib/gegl-0.4" gegl in.png -o out.png -- lb:exposure exposure=1.0
```

### 下载包怎么装（不编译）

把 zip 解开后**连 `locale/` 一起**放进上表目录 —— 里面是
`locale/zh_CN/LC_MESSAGES/gegl-color-ops.mo`。少了它模块照样加载，菜单、参数名和
说明只是回落到英文，不会报错，所以很容易被当成「没做多语言」。

Python 插件是**另一套目录**（GIMP 自己的 `plug-ins/`，不是 GEGL 那个）：除 `.py`
之外还要有 `_shared/`（`lb_i18n.py` 翻译取值、`lb_dialog.py` 参数对话框）和
`locale/`，三者放在同一层。单个插件包与整包的 `安装说明.txt` 里都写了这一步。

### 界面语言

翻译跟 **GIMP 的界面语言**走，不跟操作系统走。GIMP 3：编辑 → 首选项 → 界面 → 语言，
选中文，完全退出再打开。临时验证：

```bash
LANG=zh_CN.UTF-8 gimp              # 中文
LANG=en_US.UTF-8 gimp              # 英文
LB_LOCALEDIR=/path/to/locale gimp  # 直接指定语言包目录
```

插件的菜单名会被 GIMP 缓存进 `pluginrc`，里面存的是**已经翻译好的字符串**、不带语言
标记，所以切语言后它不会自己失效，菜单会停在旧语言。删掉
`%APPDATA%\GIMP\3.x\pluginrc`（Linux `~/.config/GIMP/3.x/pluginrc`）再启动即可。
算子不受影响——它们每次启动都重新取。

## 插件的参数对话框要自己弹

**GIMP 3 不会自动给插件生成参数对话框。** 参数用 `add_*_argument` 注册得再完整、
过程也挂在菜单上，只要 `run()` 里没有自己建 `GimpUi.ProcedureDialog` 再 `run()`，
点菜单就是**用默认值直接开跑**——用户看不到任何输入框。

这个 bug 特别阴：菜单在、PDB 里查得到、插件也确实「工作」（用默认值），
只有「所有可调参数」这一层被悄悄吃掉了。2026-11-22 就是这样：22 支 Python 插件
全都有这个问题，直到 AI 局部重绘因为默认提示词是空串，才把它暴露成
「提示词是空的」这句报错。

正确写法（三行，已经在 `plugin/_shared/lb_dialog.py` 里封装成 `run_dialog`）：

```python
if run_mode == Gimp.RunMode.INTERACTIVE:
    dialog = GimpUi.ProcedureDialog.new(procedure, config, title)
    GimpUi.window_set_transient(dialog)
    dialog.fill()
    if not dialog.run():
        return procedure.new_return_values(Gimp.PDBStatusType.CANCEL, None)
    dialog.destroy()
```

几条规矩：

- **只在 `INTERACTIVE` 弹**。`WITH_LAST_VALS`（重复上次）和 `NONINTERACTIVE`
  （批处理）再弹框就是骚扰甚至卡死回归脚本。
- **取消要返回 `CANCEL`**，别让用户点了「取消」还照样跑一遍。
- **弹不出来不能让插件失败**：`lb_dialog` 兜底退回默认值并打一条消息。
- 对话框标题按 Pango 标记解析，菜单名里的 `&` 要转义，否则标题解析失败。
  助手已经 `markup_escape_text` 过了。
- 参数本身由 GIMP 按类型生成控件，但 `GimpParamCoreObjectArray`（`drawables`）
  会报 `non supported type` 警告——那本来就不该让人填，忽略。

回归：`tools/check_plugin_dialogs.py` 把每支插件的源码断言 + 真的用
`GimpUi.ProcedureDialog` 把控件建一遍。**只断言源码里出现 `add_menu_path` 那种
写法是不够的**——本轮和上次「菜单消失」都是这么漏过去的。

## 多语言（gettext）

界面上的一切文案都走 gettext，域名是 `gegl-color-ops`（`common/config.h`）。约定
**msgid 一律写英文**，译文放在 `po/<lang>.po`；缺译时原样显示英文，不会出现半截中文。

```bash
python tools/i18n.py extract   # 扫 ops/*/*.c 与 plugin/*/*.py，刷新 po/gegl-color-ops.pot
python tools/i18n.py build     # po/*.po -> locale/<lang>/LC_MESSAGES/gegl-color-ops.mo
python tools/i18n.py check     # msgid 里不许留中文；占位符数量要一致；报告缺译与过期条目
```

目录现状：1045 条 msgid，中文 364 条（原来就是中文的那些，加五个分量曲线插件的
菜单名），其余是本来就写英文的标题 / 说明。`check` 把「缺译」当提示不算失败——缺译只是
回落到英文；但 **msgid 里出现中文**、**msgstr 为空**、**占位符数量与 msgid 不一致** 都算错误。

`locale/<lang>/LC_MESSAGES/*.mo` **是提交进仓库的产物**：C 侧的构造函数和插件的
`lb_i18n.py` 直接读它，构建过程不生成。改了 `po/` 记得跑一次 `build` 再提交，
CI 会重编一遍并比对，不同步直接红。

翻译菜单名时注意占位符：`"HSV Split (Curves, UI) · %s" % _("multi")` —— 模式词要单独包
`_()`，否则 extract 抓不到 `multi`（它藏在条件表达式里），中文界面会停在英文。

两侧的衔接方式不同，都要靠自己找目录（GIMP 不会替我们 bindtextdomain）：

- **C 算子**：`common/i18n.c` 是独立编译单元（`build.sh` 与 `meson.build` 都把它和每个算子一起编），
  用 `__attribute__((constructor))` 在模块载入时 `bindtextdomain`，目录按 `.dll`/`.so` 自身位置
  推：`locale/` → `../locale` → `../share/locale`。
- **Python 插件**：`plugin/_shared/lb_i18n.py`，标准库 `gettext` + `GLib.get_language_names()`
  （Windows 上 locale 模块读的是系统区域设置，而 GIMP 界面语言可以单独选，两者经常不一致）。
- **枚举标签**（`enum_value` 的第三个参数）不需要包 `_()`：GEGL 在 `enum_end` 里会自己对它
  做 `dgettext(GETTEXT_PACKAGE)`，进目录即可翻译。

`./install.sh` 会把 `locale/` 复制到模块旁边，`./install-plugin.sh` 复制到 `plug-ins/locale`；
调试时也可以用 `LB_LOCALEDIR=/some/locale` 直接盖掉搜索顺序。

注意两件事：

1. `%APPDATA%\GIMP\3.2\pluginrc` 缓存的是**已翻译**的菜单名与过程说明，而且不记录语言。
   换界面语言后如果菜单还停在旧语言，删掉 `pluginrc` 让 GIMP 重建。
2. 改 `GETTEXT_PACKAGE` 之前它借的是 GEGL 自己的语言包（`gegl-0.4`），会串味：`Blend mode`、
   `Contrast` 这类同名 msgid 在中文界面里会显示成德文或日文。

## 临时停用与恢复

想先让某个算子/插件从 GIMP 里消失、但源码继续留在工程里，就在它的目录放一个 `.disabled` 标记：

```bash
touch ops/apply-image/.disabled        # 停用这个 GEGL 算子
touch plugin/blend/.disabled        # 停用 Python 插件
```

- `build.sh` 会跳过带标记的算子目录（打印 `SKIP`），`build/` 里不再产出它的 `.dll`，
  `install.sh` 也就装不到它；`install-plugin.sh` 逐个 `plugin/` 子目录安装，见到标记跳过。
- 已经装进 `%LOCALAPPDATA%\gegl-0.4\plug-ins` 或 GIMP `plug-ins` 的旧模块不会被脚本清理，
  必须手动删掉那个 `.dll` / 插件目录，否则 GIMP 重启后照样加载。
- 恢复：删掉 `.disabled`，重跑 `./build.sh && ./install.sh`（插件版再 `./install-plugin.sh`）。

**当前状态（2026-11-12）**：全部恢复启用——两个 GEGL 算子已在修掉「源图层尺寸」
与「通道编号」两个 bug 后恢复（见 `5d0e267`），`plugin/blend` 也已删掉
`.disabled` 重新安装；旧二进制留在 `backup/disabled-20261111-apply-calc/`
（`backup/` 不进仓库）。

插件停用期间照样可以跑它的回归——`tools/check_blend_plugin.py` 直接按文件路径加载
`plugin/blend/blend.py`，不依赖是否安装：

```bash
"D:/fastsoftware/GIMP 3/bin/gimp-console-3.2.exe" -i -c -d -f \
    --batch-interpreter=python-fu-eval \
    -b "exec(open(r'<repo>/tools/check_blend_plugin.py').read())" --quit
```

PS 版式对话框、实时预览与「插件 / 算子」区分的回归（119 条，真 GIMP）：`tools/check_blend_ui.py`
——过程注册与 `(UI)` 菜单标签、menu_map 插件页 / 算子页两条链接、源 → 混合 → 缩放 /
蒙版 → 结果的分区顺序、默认值与控件联动（缩放补偿只在加法 / 减法可用、蒙版勾选才
启用）、源通道反相的真实像素（Gray / Red / Blue）、非交互 PDB 带 `invert-source`。

```bash
"D:/fastsoftware/GIMP 3/bin/gimp-console-3.2.exe" -i -c -d -f \
    --batch-interpreter=python-fu-eval \
    -b "exec(open(r'<repo>/tools/check_blend_ui.py').read())" --quit
```

## 在 GIMP 菜单位置

79 个算子注册在同一个菜单目录下，按「找算子时的念头」分一级组（Levels / Curves /
Component / Tone / Color / Blend / Mask / Sharpen / Noise / Distort / Layer / Pixel）。

**成对子菜单（2026-12）**：凡是 Python 界面插件和它驱动的 GEGL 算子成对的工具，
两者再收进同一个「工具名」子菜单，打开就是一对——带界面的那条（名字带 UI）和算子
本身（走 GEGL 通用参数框 / 可挂在滤镜栈里）：

```
SuperMrWang → Distort → Puppet Warp → { Puppet Warp (UI), Puppet Warp (live)… }
SuperMrWang → Color → Look → Black & White → { 黑白（UI）…, Black & White }
SuperMrWang → Levels → LAB Levels → { Lab 色阶（UI）…, LAB Levels }
SuperMrWang → Curves → Lab → Lab Split Curves → { Lab 分量曲线（UI）…, Lab Dual Extract, Lab Compose }
```

网页版结构图在 `docs/menu.html`（源数据 `tools/menu_map.py`）：17 个分组、35 对子菜单，
每个条目都链到对应的算子页或插件页，带搜索与分组跳转。

**Convert 按起点分组（2026-12）**：Convert 菜单再分一级，起点（从什么转出来）就是
子菜单，打开某一组只看到从它出发的几条：

```
SuperMrWang → Convert → Channel    → { Channel to Selection, Channel to Mask, Channel to Path }
                      → Selection  → { Selection to Channel, Selection to Mask, Selection to Path }
                      → Mask       → { Mask to Channel, Mask to Selection, Mask to Path }
                      → Path       → { Path to Selection, Path to Channel, Path to Mask, Path to Bitmap }
                      → Layer      → { Layer to Channel, Layer to Selection, Split Channels }
```

图层右键的 `SuperMrWang → Convert` 同样按起点分组；通道右键、路径右键本来就只列
以自己为源的几条，保持平铺。分组表见 `tools/check_menu.py` 的 `CONVERT_GROUPS`。

**Retouch 磨皮成对子菜单（2026-12）**：三个磨皮工具各自一个子菜单，普通版与 AI 预修版
成对放在一起；不再有单独的 AI 目录，其余 6 个经典工具仍在 `Classic` 下：

```
SuperMrWang → Retouch → Neutral Grey          → { 中性灰磨皮 (Neutral Grey), 中性灰磨皮（AI 预修） }
                      → Dodge & Burn          → { 双曲线磨皮 (Dodge & Burn), 双曲线磨皮（AI 预修） }
                      → Frequency Separation  → { 高低频磨皮 (Frequency Separation), 高低频磨皮（AI 预修） }
                      → Classic               → { Channel Smooth, High-pass Sharpen, Smart Skin Smooth,
                                                   Surface Blur, Texture Restore, Three-band Separation }
```

图层右键的 `SuperMrWang → Retouch` 同样按这套子菜单分组。分组表见
`tools/check_menu.py` 的 `RETOUCH_PAIRED` / `RETOUCH_CLASSIC`。

35 对完整清单见 `tools/check_menu.py` 的 `PAIRS`（C 侧 `tools/set_menu_group.py`
的 `SUBMENU` 与插件侧 `add_menu_path` 必须一致，CI 会校验）：

- Levels 8 种：`Levels/<空间> Levels`，每种色阶 UI 与对应算子成对；
- Curves：`Curves/<空间>/<空间> Curves`、`Curves/LCh/LCh Pull` 以及
  `Curves/<空间>/<空间> Split Curves`（拆分曲线 UI + dual / compose 算子）；
- Color：`Color/Hue/Hue-Saturation`、`Color/Grade/Color Grading`（分离色调 UI）、
  `Color/Look/{Black & White, Clarity & Dehaze, CMYK Primary, Channel Mixer, Photo Filter}`；
- Blend：`Blend/Apply Image`、`Blend/Calculations`；
- Mask：`Mask/Alpha Curves`、`Mask/Color Range`、`Mask/Max-Min`；
- Distort：`Distort/{Puppet Warp, Mesh Warp, Lens Correction}`；Layer：`Layer/Layer Style`。

没有配对的条目保持平铺：纯插件（AI / Observe / Retouch / Tools / 消失点等）、
没有界面的算子（Displace、Dither、Tone 全家、Sharpen / Noise 等）和 `Component`
下的共享助手（灰度 → 分量、分量观察层）。其中 Convert 按起点再分一级（见上），
Retouch 的三个磨皮各自成对子菜单、其余在 Classic 下，都不属于「成对子菜单」。

79 个算子按「找算子时的念头」分十二组，避免一个子菜单里平铺二十多项：

| 组 | 想干什么 | 放什么 |
|---|---|---|
| `Levels` | 拉黑白场 / 调中间调（gamma） | Levels、LAB / HSL / HSB / LCH / CMYK / HSI / HSY 色阶——一级目录 |
| `Curves` | 任意形状的曲线 | Lab / LCh / HSV / HSB / HSI / HSY / CMYK 曲线，加 LCh 牵引 |
| `Component` | 把分量拆开 / 拼回来 | HSV / HSL / Lab / LCh / HSI 的 `dual` + `compose` 成对，加灰度 → 分量编码——一级目录 |
| `Tone` | 太暗 / 太灰 / 反差不对 | 曝光、亮度/对比度、阴影-高光、黑白、min-mid-max |
| `Color` | 颜色不对 / 想加味道 | 色相饱和度、HSL 8 Bands、色彩平衡、颜色分级、色温色调、自然饱和度、Vibrance、可选颜色、着色 |
| `Blend` | 要把两样东西合起来 | 应用图像、计算、通道混合器、照片滤镜、颜色查找 |
| `Mask` | 要一个选区 | 色彩范围、通道区间 → alpha、max-min |
| `Sharpen` | 边缘不够利 / 想更清澈 | USM 锐化（带可调光晕抑制） |
| `Noise` | 要颗粒 / 要去颗粒 / 去灰尘 | 添加杂色、减少杂色、蒙尘与划痕 |
| `Distort` | 要把图掰弯 / 做折射 | 置换（一张 RGBA 同时给 X/Y）、镜头校正、木偶变形、自由变形 |
| `Layer` | 图层效果 | Layer Style |
| `Pixel` | 像素级量化 | Dither |对应源码里的两个 class key（每个 `ops/*/*.c` 都有）：

```c
"gimp:menu-path",  "<Image>/SuperMrWang/Tone",
"gimp:menu-label", _("界面里显示的名字"),
```

**别手改 58 个文件**。分组表在 `tools/set_menu_group.py` 里，改完跑一遍即可
（按字节替换，仓库里 LF / CRLF 混用也不会把行尾搞乱）：

```bash
python tools/set_menu_group.py --check   # 先看现状与漏网
python tools/set_menu_group.py           # 写入
```

`<Image>` 是图像菜单，`/SuperMrWang` 是菜单栏顶层的自建菜单（第一级不在内置
菜单里，GIMP 就新建一个，出现在「滤镜」右边），后面几节是分组名。GIMP 3 的
`menu-path` 支持多级——内置就有 `<Image>/Image/Mode/Color Profile`——组不存在
时会自动建。

改 `menu-path` **不影响 op id**：XCF 里已经用过的滤镜照旧能打开，
只是菜单位置会变，需要重新 `./build.sh` 并重启 GIMP。

> 踩过的坑：`gegl --info lb:xxx` 能查到、命令行能跑、自检脚本全绿，**不等于 GIMP
> 菜单里看得见**。漏了 `gimp:menu-path` 的算子只会注册成 GEGL 名字，在 GIMP 里
> 根本不出现（2026-11-20 锐化 / 杂色四个算子就是这样，装了一个多月没人提是因为
> 它们压根没进过菜单）。`tools/check_menu.py` 把这条钉成断言，CI 也会跑。

## 色阶 / 曲线的平铺视图（2026-12）

Levels（RGB 与七支分量色阶）和 Curves（Lab / LCh / HSV / HSB / HSI / HSY / CMYK / LCh Pull）的对话框
在 Channel 下拉旁多了一个 **Tile all channels** 复选框，默认不勾，界面和原来完全一样。
勾上后：

- 色阶：每个分量一张小卡（直方图 + 输出渐变条 + 一行读数），卡上可以直接拖三角、
  点直方图、拖输出条；点卡即把当前分量切到它（蓝框高亮），上方数值框与预设 /
  Auto / Reset 跟着走。
- 曲线：每个通道一格小画布（三通道一行，CMYK 2×2），点空白加点、拖点改形状、
  右键删中间点；平铺时通道下拉置灰，Reset 一次复位全部通道。

两份实现分别在 `plugin/levels/levels.py`（RGB）与 `plugin/_shared/levels_ui.py`
（七支分量）、`plugin/curves/curves.py` 各一套，回归 `tools/check_tile_ui.py`。
取消勾选回到原来的单通道版式，改过的值一个不丢。

曲线底板是渐变：右下（(1, 0)，最小端）→ 左上（(0, 1)，最大端），渐变轴与对角线垂直。L / V 黑→白、K 白→黑，Lab 的 a
绿→灰→品红、b 蓝→灰→黄，CMYK 彩墨走互补色渐变（青↔红、品红↔绿、黄↔蓝，中点中性灰，起点补色、终点墨色），
色相类与 LCh Pull 是水平彩虹；
曲线主线也按分量配色，和 PS 一样调哪个通道就用哪个颜色：CMYK 的 C / M / Y 各用青 / 品红 / 黄，
K、L、V 与色相用中性白；Lab 的 a 用品红、b 用黄；LCh / HSV / LCh Pull 的彩度用橙红。
单画布与平铺小格同一套配色，主线下面加一道深色衬底，碰到同色端也看得清。

底板上还叠着当前分量的**直方图剪影**（按 babl 目标格式读图层像素，和分量色阶同一条路；
单画布跟当前通道换，平铺每格画自己的，LCh Pull 三格共用色相直方图）；通道下拉旁的
**Grid** 下拉可选 4×4 / 8×8 / 10×10（默认，和 PS 一致）/ 16×16 网格分格。

通道行有两个按钮，各管一件事：**Preview** 展开 / 收起当前图层缩略预览，点预览里任意颜色，
就在当前通道曲线对应的横坐标处加一个控制点（纵坐标取曲线当前值，形状先不变，拖点即调整）；
同一颜色不重复叠点，预览上白圈标出取过的位置并显示分量读数与色块。平铺时加到当前激活的
小卡，LCh Pull 按色相定位。**Pick** 是单独的画布取色开关：按下后切到 GIMP 取色器（O 键）
点主画布，对话框盯前景色，颜色一变同样加点（取当前图层原始像素，即曲线输入）。两者互不
影响：不展开预览也能画布取色，开着 Pick 也能单独收起预览；都不按时界面保持原样。

## 曲线预设（`plugin/curves/presets/curves-presets/`）

曲线对话框给你任意形状，代价是每次从对角线开始拖。可每天真正要用的形状就那么
二十来个，所以另做一支插件把常用形状写成表，**26 个预设分四组**，菜单在
`Curves → Presets` 下：

| 组 | 预设 | 动什么 |
| --- | --- | --- |
| Tone 影调 | S 曲线 / 反 S / 提暗部 / 压高光 / 褪色胶片 / 黑白点压缩 / 高调 / 低调 | 只动 Lab `L` |
| Color cast 偏色 | 暖调 / 冷调 / 偏绿 / 偏洋红 / 去一半饱和 | 沿 Lab `a`（绿↔洋红）或 `b`（蓝↔黄）的对角线整体平移 |
| Hue 色相旋转 | ±15° / 互补 180° / 只转绿 / 只转蓝 / 只转红 | LCh `h` 偏移曲线 |
| By hue 按色相定向 | 天空加深 / 天空更蓝 / 肤色提亮 / 肤色红润 / 叶子更绿 / 叶子转秋 / 去洋红 | LCh Pull，三条曲线共用一个色相窗口 |

四组里只有后两组用得上「特殊曲线」：整族 16 条通道里，横轴查的**不是自己**的只有
5 条——LCh 的 `h`、HSV 的 `H`，加上 LCh Pull 的 `L`/`C`/`h`。其余 11 条都是普通曲线，
所以影调和偏色两组照样能写，只是写成「查自己」的形状。

**为什么没有「青橙」**：青橙是**按明度**分离色调（阴影偏青、高光偏橙），而 Lab 的
`a`/`b` 曲线横轴查的是**自己的值**，不是明度，这一族做不出来。第一版真写了一个叫青橙
的预设，用 `a 0,0.487 0.5,0.5 1,0.512` 想表达「阴影偏绿、高光偏洋红」，实际效果是把整
条 a 轴压进 0.487~0.512 的窄带——每个像素的 a 都被压成 0，**画面直接变黑白**。要青橙
用 `Color → Grade → 分离色调`。这个错误留了一条回归：偏色组的曲线在 x=0.25→0.75 的落
差必须 > 0.44（斜率 ≥ 0.88），压饱和度会掉到 0.25 左右，跑不过。

**挂的是活滤镜，不是烘焙**：点一下，图层上多一条 `lb:lab-curves` 之类的滤镜，
原像素不动、`Ctrl+Z` 撤得掉、再打开曲线对话框能读回来接着拖。这一点必须做对——
如果预设写的是另一条滤镜，用户点完预设再开对话框会看到空白对角线，第一次拖动
就把预设覆盖了。所以「找滤镜 / 读曲线 / 写曲线」抽进了 `_shared/curve_apply.py`，
对话框和预设菜单 import 同一份。同空间再点一条是**替换**（就地改参数，不 append
第二条），跨空间是**叠加**（两条滤镜可以单独关掉）。

顺手修了曲线内核一个 bug：Fritsch–Carlson 的圆判据 `α² + β² ≤ 9` 比的是平方，
把负号吃掉了。切线跟割线**反号**时（先降后升的局部窗口，按色相定向那批全是这个
形状）平方和可能远小于 9，而插值在谷底先冲出去再拐回来——实测「去洋红」修前在
311° 掉到 0.0977，比两侧控制点（0.1012 / 0.1227）都低。原论文的前提是 α、β 非负，
所以要先单独钳一次。`common/curve.h` 与 `curve_math.py` 一起改，C/Python 对拍
仍逐点一致（≤2 码）。

回归：`tools/check_curves_presets.py`（352 条，纯 Python：表结构 / 控制点 /
不过冲 / 每条预设的语义方向 / 胶水）+ `tools/check_curves_presets_gimp.py`
（28 条，真 GIMP：落点 / 同空间替换 / 跨空间并存 / lchpull 门槛 / 与对话框共用
同一条滤镜 / 不烘焙）。

## 降噪家族（四个算子 + 一个插件）

降噪和磨皮是同一个问题的两面：磨皮要「磨得自然」，降噪要「去得干净」。但噪点
比皮肤纹理更难对付——它没有形状，任何「看起来像噪点」的判据都可能误伤真实细节。
所以这一族不是四个参数预设，而是**四条完全不同的数学路径**，各自在某种画面上
最好用：

| 入口 | 数学 | 最擅长 | 代价 |
| --- | --- | --- | --- |
| `Noise → Reduce Noise` | sigma 滤波（Lee 1983） | 弱噪声、要保一切 | 去不干净 |
| `Noise → Chroma Denoise` | L 引导 guided filter | **彩色噪点**（高 ISO 红绿斑） | 亮度侧保守 |
| `Noise → Wavelet Denoise` | à trous 小波 + NeighShrink | 均匀颗粒，快 | 分不清细纹理和噪点 |
| `Noise → Non-local Means Denoise` | 块匹配加权（Buades 2005） | 重复纹理（砖墙/草地/头发） | 慢 |
| `Noise → 堆栈降噪` | 多帧平均 / 中值 | 星空、夜景、长曝 | 要连拍 |

### 色度与亮度必须分开

高 ISO 照片上最先跳出来的是**彩色噪点**——红绿相间的斑块。它和亮度噪点的性质
完全不同：色度本来就是低频的，可以大半径地糊，眼睛看不出来；亮度细节一点都
不能糊。混在一起降，要么彩斑去不掉，要么细节全丢。

`lb:chroma-denoise` 用 **L 引导的 guided filter** 处理 a/b：引导图是明度，所以
色度平滑不会跨亮度边缘。这是它和「直接拿大半径高斯糊 a/b」的根本区别——后者在
红蓝交界处会串出一条脏色边。

### 小波：为什么不能用逐点阈值

`lb:wavelet-denoise` 的第一版用经典软阈值（`w' = sign(w)·(|w|−T)`），回归直接
报出边缘从 68 掉到 16。原因是硬边在小波域**每层的系数都不大**——低通一次就衰减
一次，而噪声各层的幅值基本不变。逐点阈值只看一个数，分不清「边缘的小系数」和
「噪声的小系数」。

改成 **NeighShrink**（看 3×3 邻域能量）后同参数下边缘保住 59。硬边九宫格里九个
系数都大，能量高，收缩因子接近 1；噪声各点独立、能量低，收缩因子趋零。

σ 估计也必须用**中位数绝对偏差**而不是平均值：边缘幅值极大但只占少数，平均值
会被它拉高，σ 估大，阈值跟着变大，最后连边缘一起削掉。

阈值超过 60 会开始过冲——结构被削得比噪声还多，实测噪声反而回升（阈值 40 时
σ≈3.5，100 时 4.8）。回归里钉了这一条。

### NLM：慢是设计的一部分

非局部均值不信任「离得近」，只信任「长得像」。砖墙、草地、头发这种重复纹理
会被大量相似块互相平均，噪点掉得干净而纹理还在——这是 wavelet 做不到的，因为
小波域里「细纹理」和「噪点」长得一样。

代价是 O((2S+1)²·(2P+1)²)：S=4、P=1 是每像素 729 次乘加，1 MP 图 2–4 秒。exp 走
256 项查表，否则 7 亿次 `expf` 会变成几十秒。

强度超过 60 也会过冲：h 一大，跨边缘的块距离被压到与 h² 同量级，两侧开始互相
平均，画面从「降噪」变成「抹平」。

### 堆栈：唯一能真正干净的路

前面四档都在**一张图里**找冗余，堆栈换了个维度——**在时间上找冗余**。N 张独立
帧平均，噪声标准差按 √N 衰减：8 张 σ=10 的帧，单帧 6.99，平均后 2.46（理论
6.99/√8 = 2.47）。

中值没有闭式解，但它能抹掉移动物体：8 帧里只有 1 帧出现路人，中位数直接把它当
离群值扔掉。静止场景用平均，有路人的街景用中值。

自动对齐按亮度投影的一维互相关估平移。两个坑：投影要先**差分**去趋势（线性渐变
平移后与自身高度相关，直接相关会锁在 0 位移），且信号标准差小于 2 个灰阶时要
**早退返回 0**（否则全零点积让第一个 `s = −limit` 赢）。

顺序：能堆就堆，堆完剩下的噪点再用 chroma / wavelet 收尾。反过来不行——单帧
降噪会把噪点变成相关纹理，堆栈就失效了。

回归：`tools/check_denoise_family.py`（21 条，gegl 命令行：恒等 / 平坦区方差 /
边缘落差 / 色度与亮度分离 / 过冲 / 四个确实不同）+ `tools/check_stack_denoise_gimp.py`
（22 条，真 GIMP：注册 / 少于两层报错 / 降噪量接近 1/√N / 中值抹移动物体 /
对齐后误差减半 / 新层在最上面且原层不动）。

## 表达式家族（三个入口，Affinity 有、PS 与 GIMP 都没有）

这三个不是「又一个滤镜」，是三种**写代码改像素**的入口。Photoshop 一个都没有
（动作是操作序列，不是数值公式），GIMP 只有 Script-Fu（给整幅图写脚本，跑完
生成新图层，不能逐像素算）。Affinity Photo 有前两个，第三个是它的 Band Pass。

| 入口 | 干什么 | 输入 | 输出 |
| --- | --- | --- | --- |
| `Pixel → Equations` | 用公式**改**现有像素 | 读像素 + 坐标 | 四通道各一条表达式 |
| `Pixel → Procedural Texture` | 用公式**长**像素 | 只读坐标 | 忽略输入，铺满整幅 |
| `Sharpen → Band Pass` | 只留一段空间频率 | 读邻域 | 带 / 低频侧 / 原地锐化 |

### 公式引擎是怎么做的

`common/expr.h`：tokenizer → 递归下降 → **RPN 栈指令** → 逐像素一次数组遍历
+ 一个 switch。没有 AST，所以求值时不追指针；常数进独立池，一条指令 8 字节。

优先级从松到紧：`?:` → `||` → `&&` → `== !=` → `< > <= >=` → `+ -` →
`* / %` → `^` → 一元 `- !`。`^` 右结合且比一元负号紧，所以 `-r^2 = -(r^2)`，
和数学写法一致。

31 个函数，其中四个是噪声：`noise`（值噪声）、`cell`（格内同色）、`fbm`
（四层叠加，云和石头）、`turb`（取 \|2n−1\|，火焰和锈）。噪声用整数哈希，
同一个 `(x,y)` 在任何机器、任何线程上都是同一个数——所以同参数逐位可复现，
回归才测得动。

### 三个必须写对的细节

**编译放在 `prepare` 里，不放在 `process` 里。** GEGL 按 tile 多线程调
`process`，两个线程同时 `g_object_set_qdata_full` 会各建一份状态、后写的覆盖
先写的，先建的那份指针立刻悬空。实测 200×200 的图偶尔段错误、300×300 反而
正常，纯看调度——这类 bug 只在用户的大图上偶发。改成 prepare 里建好、加锁
编译、process 只读，同一份代码跑 5 轮 200/300/960 三种尺寸零崩溃。

**Lab `L` 是 0–100、sRGB 是 0–1、线性光是 0–1 但含义不同。** 表达式默认在
sRGB 编码值上算，因为 `r = 0.5` 要等于取色器里的 128——数字对得上眼睛，公式
才写得下去。切到 linear 时同一个 `r*0.5` 会把 128 变成 92 而不是 64。

**编译失败必须原样透传。** 用户少打一个括号，不能得到半幅被写坏的图。现在
四条表达式各自编译，谁失败谁那一路不动；四条全失败就整幅透传，同时往 GIMP
的警告里留一句话。

### Band Pass 的频率方向

Affinity 的滑杆叫 Frequency，**越大越细**。内部半径是 `60/f` 像素：f=6 是
10 像素（人像皮肤纹理正好在这个尺度），f=2 是 30 像素（明暗过渡），f=30 是
2 像素（噪点和锯齿）。带宽 `s = 2^(bandwidth/2)`，`σ_low = σ/s`、
`σ_high = σ·s`，带通 = 两条高斯相减。

「带」模式的输出是零均值的灰底图：整幅平均正好 0.5，所以叠回原图不会整体
变亮变暗。它给 Overlay / Linear Light 用，不是透明层。

回归：`tools/check_expr_family.py`（45 条，gegl 命令行：恒等 / 算术 / 坐标
端点 / 函数数值 / 三元与优先级 / 噪声可复现 / sRGB 与线性确实不同 / 编译失败
透传 / alpha 留空与写 0 的区别 / 带通零均值与频率方向）。

## 色彩推移（Lab 里的位移场）

`lb:color-warp`：选一个颜色当起点、一个当终点，滑块把起点色推过去，附近的
颜色像云一样跟着走，**远处的颜色也跟着走一部分**——跟多少由「随动范围」决定。
它不是「又一个换色」——圈人的依据是 **Lab 三维距离**，不是色相环也不是通道
区间。

```
w(C) = s + (1 − s) · exp( −( ΔE(C,S) / σ )^p )
C'   = C + w · α · (T − S)
```

`w` 在 `C = S` 处正好是 1（`s + (1−s)`），所以推进量 100 时起点色**逐位**
落在终点色上（回归里断言偏差 0 码）。远处 `w → s`，这就是「所有颜色都一块
动」：`s = 1` 处处等量、整幅换色；`s = 0` 退回局部云团。底数加在权重上而不是
位移上，否则源色会被推过头。

距离超过 `√30·σ` 的像素连 `exp` 都不算，直接取 `w = s`——照片里绝大多数
像素走这条分支，所以随动范围开多大都不影响速度。

三档的用法：

| 随动范围 | 效果 | 什么时候用 |
|---|---|---|
| 0 | 只有半径内的动，3σ 外逐位不变 | 「只改这一族颜色」 |
| 40（默认） | 远处走四成，整幅起一层淡色偏 | 「所有颜色都跟着动，但云团还是主角」 |
| 100 | 每个颜色等量平移，等于 Lab 整体偏移 | 「整幅换色」，没有云 |

半径是「云的核心有多宽」，单位是 ΔE：12 意味着 ΔE 12 内走一半以上。照片里
相邻色块常在 10–30，所以 8–16 是「只改这一族」的常用区间。

**折返**是这个位移场的性质，不是 bug。把源→目标这条线参数化成 `u`（沿线的
距离）：

```
u' = u + α · [ s + (1−s)·exp(−(u/σ)²) ] · d
```

`du'/du` 在 `α·(1−s) > 1.166 · σ/d` 时变负，两个不同颜色会落到同一个输出上，
中间那段渐变被压扁成一道硬边。随动范围越大越安全——远处也在动，梯度被摊到更长
的距离上。所以半径 ≥ 两色距离时推进量可以给满；半径只有距离的一半时，推到
58% 就开始压扁；半径 0.2 倍时 23% 就折返——那时候它已经不是「推」，是「整族
搬走」。

三个容易踩的：

- **色域裁剪会改明度**。Lab 比 sRGB 宽，推到边上的颜色转回 sRGB 被夹到
  0…1，「保留明度」保住的是 Lab 里的 L，不是裁剪后的 L。
- **随动范围大于 0 时整幅都会偏**。这是它存在的意义，但也意味着不能拿它当选区：
  想只改一块地方就把随动范围归零，或者先做选区再套蒙版。
- **半径超过 80 会被整条忽略**。`value_range` 是 0.5–80，给 120 时 GEGL 丢掉
  这个属性、悄悄用回默认 12，不是钳到 80。回归里踩过。

回归：`tools/check_color_warp.py`（23 条，不用 GIMP）。

## 验证与回归（tools/）

```bash
python tools/make_test_image.py out.png     # 生成色环+灰阶+明度测试图
./tools/smoke.sh                            # 每个算子用默认参数渲染一遍，抓崩溃/黑图
python tools/contact_sheet.py sheet.png build/smoke/*.png   # 拼成带标签的对照表
python tools/check_gamma_domain.py          # 数值回归：感知（伽马）域 + 全图像素核对
python tools/check_blend.py                 # 数值回归：双输入算子 23 用例（含通道映射、源层尺寸/偏移）
python tools/check_color_balance_fine.py    # 与经典图像编辑器实测比对：色彩平衡（--all 跑全部 609 档）
python tools/check_color_balance_ps.py      # 与经典图像编辑器实测比对：色彩平衡（含保留明度）
python tools/check_color_mask_select.py     # 与经典图像编辑器实测比对：色彩范围的高光/阴影/中间调曲线
python tools/check_color_grading.py         # 行为验证：颜色分级（恒等/分带/落位/Blending/Balance/全局）
python tools/check_levels_ps.py             # 与经典图像编辑器实测点比对：色阶（含 gamma 方向与指数形式）
python tools/check_lab_levels.py            # 数值回归：LAB 色阶（gimp-console 跑，21 项）
python tools/check_match_color.py           # 数值回归：匹配颜色（gimp-console 跑，17 项）
python tools/check_gray_to_component.py     # 灰度转分量：九个混合模式的恒等往返，39 条
python tools/check_xyz_multiply.py --all    # 数值回归：XYZ 正片叠底（36 组白点×叠加色×不透明度）
python tools/check_convert.py               # 数值回归：十二向转换 vs GIMP 原生 + 路径转位图（72 项）
python tools/check_convert_pixels.py        # 逐像素回归：十二向 × 两档精度，偏差必须为 0（24 项）
python tools/check_max_min.py                 # 数值回归：形态学极值 vs O(r²) 暴力（27 项）
python tools/check_max_min_plugin.py          # 插件回归：PDB / 滤镜挂载 / 蒙版写像素（12 项）
python tools/compare_native.py              # 诊断：十二向转换 vs GIMP 原生，两列数值应完全相同
python tools/normalize_headers.py           # 预览文件头/命名重排，加 --write 落盘
python tools/set_menu_group.py --check      # 核对菜分组映射表与 ops 目录是否一一对应
python tools/check_menu.py                  # 每个算子都有 id / menu-path / menu-label，且路径与分组表一致
python tools/check_ai_inpaint.py            # AI 重绘的 HTTP/PNG 链路（对着 mock ComfyUI，不需要显卡）
python tools/check_curves_presets.py        # 曲线预设表：结构 / 控制点 / 不过冲 / 每条预设的方向（352 条，不用 GIMP）
python tools/check_denoise_family.py        # 降噪四档：恒等 / 平坦区 / 边缘 / 色度与亮度分离 / 过冲 / 分工（21 条，不用 GIMP）
python tools/check_expr_family.py           # 表达式三档：公式数值 / 坐标 / 噪声复现 / 带通零均值与频率方向（45 条，不用 GIMP）
python tools/check_color_warp.py            # 色彩推移：落点 / Lab 中点 / 云的范围 / 随动范围三档 / 折返 / 保明度 / alpha（23 条，不用 GIMP）
python tools/check_export_lut_gimp.py       # 滤镜栈 → .cube：布局 / 恒等 / 插值误差 / 格式（gimp-console 跑，33 项）
python tools/check_setup_comfy.py           # AI 依赖安装器：台账 / 档位 / 找 ComfyUI / 断点续传 / 体检（53 条）
python tools/check_comfy_launcher.py        # ComfyUI 目录探测、自动启动、真起进程（54 条）
# 下面三条要在真 GIMP 里跑（插件已装好）；用 gimp-console，不用开界面
gimp-console -b "exec(open('tools/check_plugin_dialogs.py').read())"   # 每个插件都能弹出参数框（145 条）
gimp-console -b "exec(open('tools/check_retouch.py').read())"          # 磨皮三支（非 AI）：结构 / 滤镜 / 恒等 / 画笔（76 条）
gimp-console -b "exec(open('tools/check_observe.py').read())"          # 观察层六种：结构 / 滤镜 / 效果方向（57 条）
gimp-console -b "exec(open('tools/check_luminosity_mask.py').read())"  # 明度蒙版七条：映射表 / 内容 / 幂等（51 条）
gimp-console -b "exec(open('tools/check_retouch_ai_gimp.py').read())"  # 磨皮三支（AI 预修）：结构 / 预涂蒙版 / 灰层 / 选区（67 条）
gimp-console -b "exec(open('tools/check_ai_inpaint_gimp.py').read())"  # AI 重绘的落位与蒙版
gimp-console -b "exec(open('tools/check_ps_adjustments.py').read())"   # 黑白 / 通道混合器 / 照片滤镜三支套皮（64 条）
gimp-console -b "exec(open('tools/check_curves_presets_gimp.py').read())"  # 曲线预设：落点 / 同空间替换 / 跨空间叠加 / 共用滤镜（28 条）
gimp-console -b "exec(open('tools/check_stack_denoise_gimp.py').read())"   # 堆栈降噪：1/√N / 中值抹移动物体 / 对齐 / 层结构（22 条）
python tools/run_plugin_checks.py           # 上面这些套件一次跑完，条数写进 tools/plugin_assertions.json
python tools/run_plugin_checks.py --check   # 只核对：json 是不是比脚本旧了（站点构建会自动喊）
LB_PYTHON="D:/fastsoftware/GIMP 3/bin/python.exe" python tools/run_plugin_checks.py  # 当前解释器没有 numpy 时（check_layer_style 要它）
python tools/make_dist.py                   # 把 build/ 整理成 dist/（含 manifest + 校验和）
./tools/check-linux.sh                      # 在 Linux/WSL 里验证 .so 能加载并渲染（不开 GIMP）
python tools/git_push_api.py --dry-run      # 推送兜底：github.com:443 不通时改走 Git Data API
```

站点插件总览上那个「N 条回归断言」不再是手写数字：`run_plugin_checks.py` 真实跑一遍
写 `tools/plugin_assertions.json`，`site_build.py` 读出来求和；某个脚本比 json 新
（也就是改了测试没重跑）时构建会打印警告、页面显示 `—`，而不是继续挂着作废的数目。

`smoke.sh` 只保证"不崩、有输出"；`check_gamma_domain.py` 用纯色小图对期望值
（黑白纯红 102、曝光 +1EV → 176、通道混合器恒等/R←G/单色等），并且**逐像素核对整张图**
而不是只看首像素——2026-11-11 那个「无 alpha 图出现马赛克」的 bug 就是首像素永远正确、
从第二个像素开始错位，只看一个点查不出来；
`check_blend.py` 用
`build/auxrun` 建双输入图，逐个核对混合公式（正片叠底 128×200=100、深色模式
取整像素、色相模式只换色相等）。这些脚本都会自动找 gegl 可执行文件，不在 PATH
也能跑；`smoke.sh` / `check_blend.py` 还支持 `OPS_DIR=` 指向旧版 DLL 目录做前后
对照（配合 `OUT_DIR=`）。

## 推送受阻时的兜底：git_push_api.py

本机到 `github.com:443` 的 HTTPS 常年不通（直连超时、换 IP 超时、走代理报
`schannel: server closed abruptly`），但 `api.github.com` 一直可用，凭据管理器里也存着
带 `repo` + `workflow` 权限的 token。`tools/git_push_api.py` 就是为此写的：本地照常
`git commit`，然后用 Git Data API 把提交链搬上去。

```bash
git add -A && git commit -m "..."          # 本地提交不受影响
python tools/git_push_api.py --dry-run     # 先看要传多少、推哪些提交
python tools/git_push_api.py               # 真推（默认 12 路并发传 blob）
```

它依次做四件事：按需 `POST /git/blobs`（远端已有的 sha 直接跳过）、自下而上
`POST /git/trees`、`POST /git/commits` 接上远端 head、`PATCH /git/refs/heads/main`。
推完再把远端新建的 commit 对象用 `hash-object -w` 还原到本地并把 `origin/main` 和本地
分支对齐——没有 fetch 也能让 `git status` 保持干净。

踩过的坑（脚本里都已处理，重写时别再去掉）：

- **tree 的非递归 GET 会假 404**：刚创建的 tree 用 `?recursive=1` 能读、普通 GET 返回
  404。`remote_tree()` 因此对 404 退回递归读取再筛根级条目。
- **不要拿本地 sha 当远端 tree 结果**。内容寻址下两者经常相同，但对象没写进远端时
  commit 建得出来、GET 却 404。每层都真的 POST 一次。
- **commit 的 message 尾换行会被 GitHub 去掉**，所以远端 sha 与本地必然不同。这不是
  丢内容，`adopt_remote()` 会按同一规则还原对象并对齐 refs。
- **串行传 blob 会超时**：18MB / 上千个小文件逐个往返要二十分钟，先并发预取再建树。

## 新增一个算子

1. 建目录 `ops/<你的算子名>/`，放 `<你的算子名>.c`（单文件两段式：`#ifdef GEGL_PROPERTIES` / `#else`）；
2. 文件内三处命名必须自洽：`GEGL_OP_C_SOURCE <同目录文件名>`、`GEGL_OP_NAME <下划线标识>`、`"name", "lb:<算子名>"`；
   文件名还不能和 GEGL 内置算子的源文件名同名（GType 由文件名生成，见「与旧布局的对应关系」里 exposure 的例子），需要时加前缀改成 `lb-xxx.c`；
3. `./build.sh` 会自动发现并编译——**不需要改任何脚本或清单**；
4. 需要额外头文件就放 `common/`（已默认加入 include 路径）。

## 与旧布局的对应关系

早期是 12 个独立仓库 + 1 个单文件算子，已合并改名。GEGL id 变更一览（旧 → 新）：

| 旧 id | 新 id |
|---|---|
| `lb:channelrangetoalpha` | `lb:channel-range-to-alpha` |
| `lb:colormaskselect` | `lb:color-mask-select` |
| `lb:CMYKPC` | `lb:cmyk-primary-correction` |
| `lb:ps-colorbalance` | `lb:color-balance` |
| `lb:ps-colorize` | `lb:colorize-hsl` |
| `lb:ps-exposure` | `lb:exposure` |
| `lb:rgbdomaingrayscale` | `lb:rgb-domain-grayscale` |
| `lb:xyzmultiply` | `lb:xyz-multiply` |
| `wb:hue-saturation` | `lb:hue-saturation` |
| `lb:hsl-seven` | `lb:hsl-bands` |
| `lb:channel-mixer-plus` / `lb:lab-levels` / `lb:vibrance-hyper` | 不变 |

旧布局产出的 DLL 文件名与新布局不同（如 `channelrangetoalpha.dll`、`color_balance.dll`、`hslseven.dll`），
装新版后请把插件目录里这些**旧文件名**的模块删掉，否则同一个 GEGL id 会被加载两次。
同理，`exposure` 已改名为 `lb-exposure`（见下），旧的 `exposure.dll` / `exposure.so` 也要删。

**为什么 hsl-seven 要改名**：它最早是七段色相（红橙黄绿青蓝紫），2026-11-12 按
RAW 编辑器的八段混色器拆出洋红段后，id 里的 `seven` 就和实际不符了。改名成
`lb:hsl-bands` 之后名字不再承诺段数，也不必再随段数变化。代价是**旧 XCF 里挂着的
`lb:hsl-seven` 非破坏滤镜会显示为不可用**；要处理老工程可以暂时把旧的 `hsl-seven.dll`
留在插件目录——两个 id 互不冲突，能同时存在，处理完再删。

**为什么 exposure 要改名**：GEGL 给每个算子生成的 GType 名是 `GeglOp<源文件名>.c`，
不看 `GEGL_OP_NAME`。源文件叫 `exposure.c` 时生成的类型名与 GEGL 内置 `gegl:exposure`
完全相同，Linux（GEGL 0.4.48）下的表现是控制台报
`Two different plugins tried to register 'GeglOpexposure_c'`，然后整个 .so 静默不生效
（`gegl --info lb:exposure` 查不到），Windows 上恰好没撞上而已。改名成 `lb-exposure.c`
之后两边都干净——这也是 `tools/check-linux.sh` 存在的原因：不开 GIMP 也能发现这种问题。

## 版权与商标

- **代码是原创的**。每个算子都按公开的数学公式与可观察的行为自行实现，不含、也未复制
  任何商业软件的源代码或二进制；仓库里没有反编译产物，也不调用任何厂商的专有接口或
  SDK。
- **界面与文档不出现第三方商标**。菜单名、对话框标题、算子显示名、README 与站点正文
  均为本项目自定表述（`lb:` 命名空间），不使用任何厂商的 logo、图标或界面截图。
  仅对业界公开的格式与色空间规范沿用其标准名称（如 `.cube` LUT、Adobe RGB），属于
  对规范名称的指示性引用，不表示与本项目存在任何隶属关系。
- **截图都是 GIMP**。`ops/*/assets/` 下的图是在 GIMP 里运行本项目算子的界面。
- **无关联声明**：本项目是独立自研的开源 GIMP 插件集合，与文档中提及的 TK9、
  Lumenzia、ARCPanel、ADP Pro、Lumi32、Raya Pro、The Pro Panel、Zone System
  Express、Artisan One、Art Panel Pro、TK Grayscale、TK Magic Mixer 等商业 Photoshop
  插件及其作者 / 发行方**无任何隶属、授权、背书、合作或关联关系**，也未使用其源代码、
  脚本、动作、预设、图标、文档或界面截图。文中提及这些名称仅用于说明所参照的功能类别
  或做客观的算法与功能对照，不构成「免费替代」「平替」或破解版之意。

All code in this repository is original: algorithms are re-implemented from published
mathematics and observable behaviour, without copying any commercial software's source
or binaries, and no vendor-specific interfaces or SDKs are used. Operation names,
dialog titles, documentation and site copy are written in this project's own terms;
no third-party logos, icons or UI screenshots are used. Standard format and colour-space
names (such as `.cube` LUT or Adobe RGB) are cited nominatively as specification names
only. This project is not affiliated with, endorsed by, or authorised by any vendor.

**No affiliation.** SuperMrWang is an independent, self-developed open-source GIMP
plug-in collection. It is not affiliated with, endorsed by, licensed by, or sponsored
by the authors or publishers of any commercial Photoshop plug-in named in this
documentation — including TK9, Lumenzia, ARCPanel, ADP Pro, Lumi32, Raya Pro,
The Pro Panel, Zone System Express, Artisan One, Art Panel Pro, TK Grayscale and
TK Magic Mixer — and uses none of their source code, scripts, actions, presets,
icons, documentation or UI screenshots. Product names appear only to identify the
referenced functional category or to give an objective technical comparison; they do
not imply a free replacement, clone or cracked version.

如认为此处有不当使用，请开 issue，核实后会调整措辞或移除相关内容。

## 许可证

GPL-3.0-or-later（见 `LICENSE`）。
