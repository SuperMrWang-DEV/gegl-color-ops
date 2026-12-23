# -*- coding: utf-8 -*-
"""Python 插件的页面数据（每支一条，条数由 plugins.html 自己数）。

plugins.html 的卡片与 plugins/<slug>.html 的文章正文都从这里来，改一处两边
一起变；正文来源是各插件源码与回归实测，数字都在 tools/check_*.py 里可复现。
"""

PAGES = [
    dict(
        key='selection',
        slug='layer-to-selection',
        title='Layer to Selection',
        tag=('选区', 't-mask'),
        count='图层 → 选区',
        menu='图层右键 → SuperMrWang → Convert → Layer → Layer to Selection',
        menus=['图层右键 → SuperMrWang → Convert → Layer → Layer to Selection',
               'SuperMrWang → Convert → Layer → Layer to Selection'],
        pdb='lb-plugin-layer-to-selection(\n    image, drawables, channel, invert, operation)',
        lede="""右键点一个图层，就把它转成当前选区。GEGL 算子跑完往往留下一张灰度图，
       它往后的用途多半是当蒙版——原生流程要点四步（复制 → 建通道 → 粘贴 →
       蒙版转选区），这里一步到位，而且彩色图层也能直接用。""",
        body="""  <div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>转什么内容</h3><span class="pill">五种通道</span></div>
      <p>可选 <b>Gray（亮度）/ R / G / B / Alpha</b>——彩色图层选 Gray 时按亮度算，
         不是 HSL 明度（纯红 ≈ 54/255，而不是 130）。黑白图层走零拷贝的通道切片
         快捷路径，不改动任何像素。</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>怎么合进现有选区</h3></div>
      <p><b>替换 / 加 / 减 / 交</b>，与 GIMP 选区菜单一致；还能反相
         （选暗部而不是亮部）。已经有选区时不会丢，按你选的组合方式并进去。</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>偏移图层</h3></div>
      <p>图层比画布小、带偏移也没问题：只在自己位置生效，界外不选中。图层组没有
         自己的像素，会明确报错并提示先合并。</p>
    </div>
  </div>

  <div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>两个 GIMP 3 的坑</h3><span class="pill">已绕开</span></div>
      <p><b>1. 临时通道会被选区截断。</b>shadow buffer 的 merge 遵守当前选区，
         所以读写临时通道前先 <code>Selection.none</code> 挂起、结束再恢复，
         否则通道只有选区内有内容。</p>
      <p><b>2. <code>Y' float</code> 不是亮度。</b>babl 的 Y' 对纯红给 0.51，
         那是 HSL 明度不是亮度，所以彩色图层的 Gray 走临时副本
         <code>desaturate</code>（LUMA），用完即删。</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>实测</h3></div>
      <p><code>tools/check_layer_to_mask.py</code> 23 条断言跑在真实 GIMP 3.2 里：
         灰度值、反相、偏移图层、彩色亮度、四个单通道、四种组合方式、
         以及有选区时结果不被截断。</p>
      <p>速度：直接读 array 的 C 级切片，100 万像素约 4 毫秒。</p>
    </div>
  </div>""",
    ),
    dict(
        key='channel',
        slug='layer-to-channel',
        title='Layer to Channel',
        tag=('通道', 't-mask'),
        count='图层 → 通道',
        menu='图层右键 → SuperMrWang → Convert → Layer → Layer to Channel',
        menus=['图层右键 → SuperMrWang → Convert → Layer → Layer to Channel',
               'SuperMrWang → Convert → Layer → Layer to Channel'],
        pdb='lb-plugin-layer-to-channel(\n    image, drawables, invert, name)',
        lede="""右键点一个图层，就把它变成一条新的 Alpha 通道，留档复用。恒为灰度：
       黑 = 不选中、白 = 完全选中、中间灰 = 部分选中。想拿它当蒙版，就在通道
       面板右键「通道到选区」（GIMP 原生）再回图层。""",
        body="""  <div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>恒为灰度</h3><span class="pill">语义明确</span></div>
      <p>彩色图层先按亮度转成灰度，黑白图层原样——然后把这些<b>灰度值写进通道</b>。
         没有「取 R 通道」这类选项：要的就是明暗，不给单色通道捣乱的机会。</p>
      <pre><code>通道值 = 该像素是否被选中
  黑 0     → 不选中
  中灰     → 部分选中
  白 255   → 完全选中</code></pre>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>名字与反相</h3></div>
      <p>默认沿用图层名，可以自己改——通道面板里一眼能认出来。可反相，
         建好后状态栏会提示通道名。</p>
      <p>想把它变回选区：通道面板右键该通道 → <b>通道到选区</b>（GIMP 原生），
         或者反过来用 Layer to Selection 直接从图层取。</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>为什么现成通道不行</h3></div>
      <p>复制粘贴能把灰度塞进通道，但会带上图层蒙版等<b>显示效果</b>，
         而且要先新建通道、再定位粘贴为选区，四步。这里读的是<b>原始像素</b>，
         一步，而且更快。</p>
    </div>
  </div>

  <div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>实测</h3><span class="pill">23 条</span></div>
      <p><code>tools/check_layer_to_mask.py</code>：通道值、名字、反相、
         彩色转通道 = 亮度、半透明图按 alpha 加权、有活动选区时通道不被截断
         （写通道前先挂起选区，写完恢复）。</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>它取代了 gray-mask</h3></div>
      <p>原来的 <code>plugin/gray-mask</code> 走复制粘贴、会带上蒙版和图层模式，
         但彩色层不按亮度转、也不管偏移，2026-11-18 已下线。这两个插件读
         <b>原始像素</b>，更快也更准，转换就只剩这一条路。</p>
    </div>
  </div>""",
    ),
    dict(
        key='split',
        slug='split-channels',
        title='Split Channels',
        tag=('通道', 't-mask'),
        count='图层 → R/G/B/A',
        menu='SuperMrWang → Convert → Layer → Split Channels',
        menus=['SuperMrWang → Convert → Layer → Split Channels',
               '图层右键 → SuperMrWang → Convert → Layer → Split Channels'],
        pdb='lb-plugin-split-channels(\n    image, drawables, include-alpha, hide-source, prefix)',
        lede="""一个图层一次拆成多条通道：R、G、B、Alpha 各存一条，通道面板里排好，
       原图层自动隐藏留作对照。原生做法是逐条「新建通道 → 复制 → 粘贴 → 合并」，
       四条就是十六步。""",
        body="""  <div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>一次拆完四路</h3><span class="pill">R · G · B · Alpha</span></div>
      <p>默认按分量拆四条，命名是「图层名 + 后缀」，通道面板里一眼能认出来。同名
         通道已存在时自动加序号，不会覆盖你之前存的东西。</p>
      <pre><code>图层「photo」
  ├ photo R       红分量
  ├ photo G       绿分量
  ├ photo B       蓝分量
  └ photo Alpha   透明分量</code></pre>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>灰度图不硬凑三份</h3></div>
      <p>灰度图里 R = G = B，拆三路等于三条全黑一样的通道，没有意义——这种图只拆
         一条 <b>Gray</b>；只有带透明时才多一条 Alpha。彩色图默认四路，把
         「含 Alpha」关掉就是三路。</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>源图层默认隐藏</h3></div>
      <p>拆完把原图层眼睛关掉、不删除：画布上看到的就是拆分结果，想对照随时点回来。
         不需要这个行为就把「隐藏源图层」关掉，原图和通道并存。</p>
      <p>偏移的小图层也照样处理：通道恒为<b>画布大小</b>，图层没盖到的地方补黑，
         不会出现「通道尺寸跟着图层走、贴上去错位」的老问题。</p>
    </div>
  </div>

  <div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>和 Layer to Channel 的分工</h3><span class="pill">一条 vs 多条</span></div>
      <p><b>Layer to Channel</b> 把整层压成<b>一条</b>灰度通道（恒按亮度），适合
         「这张灰度图当蒙版存档」。<b>Split Channels</b> 保留<b>分量本身</b>、一次
         出多条，适合「分开看 R/G/B 各自的分布」「单独修某一路」。两者产物都在通道
         面板里，可以并存。</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>实测</h3></div>
      <p><code>tools/check_split_channels.py</code> 31 条断言跑在真实 GIMP 3.2 里：
         四路内容与源图层同名通道逐项相等（索引错位一位就会露馅）、灰度图只出
         Gray、无 alpha 图层不出 Alpha、偏移图层外部补零、有选区时通道不被截断、
         前缀与重名序号。</p>
      <p>速度：600 万像素拆四路约 0.9 秒（一次读完整层再切片，不是每路读一遍）。</p>
    </div>
  </div>""",
    ),
    dict(
        key='hsv',
        slug='hsv-split-curves',
        title='HSV Split (Curves, UI)',
        tag=('曲线', 't-color'),
        count='H / S / V',
        menu='SuperMrWang → Curves → HSV Split (Curves, UI) · single',
        menus=['SuperMrWang → Curves → HSV Split (Curves, UI) · single',
               'SuperMrWang → Curves → HSV Split (Curves, UI) · multi',
               '图层右键 → SuperMrWang → Curves → 同上两条'],
        pdb='lb-plugin-hsv-split-curves(image, drawables, group)\n'
            'lb-plugin-hsv-split-curves-multi(image, drawables, group)',
        lede="""GIMP 的曲线只能选 R / G / B / Alpha——想单独曲「色相」或
       「饱和度」没有入口。这个插件把图层换成一张数据图（红=S、绿=V、蓝=色相），
       三条曲线各管一个分量，再由一个算子解回颜色：恒等时逐像素还原原图，
       改哪条曲线就只动那个分量。想要「每层能单独关掉」的老做法，菜单里选
       <b>· multi</b> 那条就行。""",
        body="""<div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>两种模式</h3><span class="pill">两条菜单</span></div>
      <p>菜单里是两条独立的过程——<b>… · single</b> 与 <b>… · multi</b>，
         点哪条就是哪个模式。对话框里只剩「收进图层组」一个开关。</p>
      <pre><code>single   HSV split            组 · 穿透（带 alpha 时组上还有蒙版）
           └─ 1 · HSV S/V/H     模式 正常      ← 一条算子链算完整 HSV 色

multi    HSV split            组 · 穿透（带 alpha 时组上还有蒙版）
           ├─ 3 · Value         模式 HSV 明度
           ├─ 2 · Saturation    模式 HSV 饱和度
           └─ 1 · Hue           模式 HSV 色相</code></pre>
      <p>single 的滤镜栈：<code>decompose</code>（lb:hsv-dual）→
         <b>S 曲线（红）</b> → <b>V 曲线（绿）</b> → <b>H 曲线（蓝）</b> →
         <code>compose</code>（lb:hsv-compose）。三个分量各占一个通道，互不串门。</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>single 还是 multi</h3></div>
      <p><b>single</b> 把 S、V、H 一起送进 <code>lb:hsv-compose</code>：一层、
         五条滤镜，一次算完，只编码一次，误差最小。</p>
      <p><b>multi</b> 是三张分量层，每层 <code>extract</code> → 曲线 →
         <code>encode</code>，再靠 HSV 的三个分量混合模式叠回去。三层就是三次
         编码、三次量化；换来的是每层都能单独关——拨掉 Hue 层就只剩调过 S/V 的
         中间结果，判断在改什么时很直观。</p>
      <p>两个模式的恒等曲线都是<b>平滑样条</b>（SMOOTH，三个控制点
         <code>(0,0)</code>、<code>(128,128)</code>、<code>(255,255)</code>）。
         三个点都踩在 8 位格点上，所以这条平滑曲线与「铺 256 个采样点」在数值上
         完全等价——恒等往返差异见下。</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>实测精度</h3></div>
      <p>single：32 位浮点图恒等往返 <b>0.0002 码</b>；8 位图 <b>0.49 码</b>（就是
         量化本身）。只改 S 曲线时，结果的 V 与色相偏差 <b>&lt; 0.001 码</b>——
         三个分量确实互不干扰。</p>
      <p>multi：浮点图三层合成的恒等往返 <b>0.0015 码</b>，隐藏原图层后照样叠得回去。
         比 single 大七倍——多出来的是三次编码来回的余数，但仍然在千分之一码量级，
         肉眼无感。8 位图上两个模式都是 <b>0.49 码</b>，量化盖过一切。所以精度上
         <b>single 更准</b>，multi 换来的是「每层能单独关」。</p>
    </div>
  </div>
  <p class="note">通道约定是硬的：<b>S 在红、V 在绿、色相在蓝</b>。改曲线时选错通道，
     等于把另一个分量的数据当曲线输入。色相曲线必须连续（两端相等、中间不跳变），
     整体旋转色相请用 <code>lb:hue-saturation</code>。single 依赖
     <code>lb:hsv-dual</code> / <code>lb:hsv-compose</code>；multi 只用 GIMP 自带的
     <code>gegl:component-extract</code> 与 HSV 分量混合模式。</p>""",
    ),
    dict(
        key='lch',
        slug='lch-split-curves',
        title='LCh Split (Curves, UI)',
        tag=('曲线', 't-blend'),
        count='L / C / h',
        menu='SuperMrWang → Curves → LCh Split (Curves, UI) · single',
        menus=['SuperMrWang → Curves → LCh Split (Curves, UI) · single',
               'SuperMrWang → Curves → LCh Split (Curves, UI) · multi',
               '图层右键 → SuperMrWang → Curves → 同上两条'],
        pdb='lb-plugin-lch-split-curves(image, drawables, group)\n'
            'lb-plugin-lch-split-curves-multi(image, drawables, group)',
        lede="""同样的思路换到 CIE LCh：明度、彩度、色相三条曲线。LCh 是 Lab 的
       极坐标写法——a、b 是直角坐标，一条一维曲线改它会连带改彩度和色相；换成
       (L, C, h) 之后，调彩度不动色相、调色相不动彩度。""",
        body="""<div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>两种模式</h3><span class="pill">两条菜单</span></div>
      <p>菜单里是两条独立的过程——<b>… · single</b> 与 <b>… · multi</b>，
         点哪条就是哪个模式。对话框里只剩「收进图层组」一个开关。</p>
      <pre><code>single   LCh split            组 · 穿透（带 alpha 时组上还有蒙版）
           └─ 1 · LCh L/C/h     模式 正常      ← 一条算子链算完整 LCh 色

multi    LCh split            组 · 穿透（带 alpha 时组上还有蒙版）
           ├─ 3 · Lightness     模式 LCh 明度
           ├─ 2 · Chroma        模式 LCh 彩度
           └─ 1 · Hue           模式 LCh 色相</code></pre>
      <p>single 的滤镜栈：<code>decompose</code>（lb:lch-dual）→
         <b>L 曲线（红）</b> → <b>C 曲线（绿）</b> → <b>h 曲线（蓝）</b> →
         <code>compose</code>（lb:lch-compose）。</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>量程</h3></div>
      <p>转换由 babl 的 <code>CIE LCH(ab) alpha float</code>（D50）完成，与
         <code>lb:lch-levels</code> 同一口径。数据图里：<code>L* 0…100 → L/100</code>、
         <code>C* 0…140 → C/140</code>（sRGB 最饱和的纯蓝约 133.8，留了余量）、
         <code>h 0…360° → h/360</code>。</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>single 还是 multi</h3></div>
      <p><b>multi</b> 用 GIMP 原生的三个 LCh 分量混合模式，每层要把分量值「编码」
         成混合模式读得出来的颜色——色相层得造一个等 L*、等 C* 的色相圆（L*=70、
         C*=39.8，整圈在 sRGB 内），彩度层走黑→蓝直线。三层就是三次编码、三次
         量化，但每层能单独关掉。</p>
      <p><b>single</b> 把三个分量一起送进 compose，那套编码整个不需要，也没了
         逐层量化把色相带偏的风险。层数三降到一，滤镜十四条降到五条。</p>
    </div>
  </div>
  <p class="note"><b>实测</b>：浮点恒等往返 <b>0.0005 码</b>（multi 三层 <b>0.002 码</b>）、
     8 位 <b>0.49 码</b>——single 更准，multi 换的是分层开关。
     这个插件额外要过色相、彩度两张编码表，但曲线本身三个控制点踩在格点上，
     不额外引入误差。只改 C 曲线时 L* 与色相的偏差 <b>0.00001 码</b>级。彩度或色相推到极端会出
     sRGB 色域，8 位图按 0/1 裁掉——LCh 的色域比 sRGB 大，这是它本身的性质。
     近中性色（C*≈0）的色相是噪声，但合成不受影响。依赖
     <code>lb:lch-dual</code> / <code>lb:lch-compose</code>。</p>""",
    ),
    dict(
        key='hsl',
        slug='hsl-split-curves',
        title='HSL Split (Curves, UI)',
        tag=('曲线', 't-color'),
        count='H / S / L',
        menu='SuperMrWang → Curves → HSL Split (Curves, UI) · single',
        menus=['SuperMrWang → Curves → HSL Split (Curves, UI) · single',
               'SuperMrWang → Curves → HSL Split (Curves, UI) · multi',
               '图层右键 → SuperMrWang → Curves → 同上两条'],
        pdb='lb-plugin-hsl-split-curves(image, drawables, group)\n'
            'lb-plugin-hsl-split-curves-multi(image, drawables, group)',
        lede="""GIMP 给 HSV 和 LCh 都配了分量混合模式，唯独 HSL 没有，也没有
       HSL 的色相入口。这个插件不拿 HSV 近似 HSL，而是把三者精确换算后打包进
       一张数据图，三条曲线各管一个分量。""",
        body="""<div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>两种模式</h3><span class="pill">两条菜单</span></div>
      <p>菜单里是两条独立的过程——<b>… · single</b> 与 <b>… · multi</b>，
         点哪条就是哪个模式。对话框里只剩「收进图层组」一个开关。</p>
      <pre><code>single   HSL split            组 · 穿透（带 alpha 时组上还有蒙版）
           └─ 1 · HSL S/L/H     模式 正常      ← 一条算子链算完整 HSL 色

multi    HSL split            组 · 穿透（带 alpha 时组上还有蒙版）
           ├─ 2 · Hue           模式 HSV 色相   ← 只替换 H
           └─ 1 · S / L         模式 正常        ← 算出 S、L 与色相</code></pre>
      <p>single 的滤镜栈：<code>decompose</code>（lb:hsl-dual）→
         <b>S 曲线（红）</b> → <b>L 曲线（绿）</b> → <b>H 曲线（蓝）</b> →
         <code>compose</code>（lb:hsl-compose）。</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>single 还是 multi</h3></div>
      <p>S 与 L 是耦合的：<code>C = (1−|2L−1|)·S</code>、<code>V = L + C/2</code>、
         <code>S_hsv = C/V</code>。要精确算回 HSV 的 S/V，编码器必须同时读到两者
         ——这正是它们要挤进同一张图的原因，两种模式都一样。</p>
      <p><b>multi</b> 在上面再加一层 Hue：借 HSV 的色相模式（HSL 与 HSV 的色相角
         完全相等），S、L 原样保留。把 Hue 层的眼睛一关，就能看到「原色相 +
         调过 S/L」的中间结果。</p>
      <p><b>single</b> 把色相也收进 compose，一层就够：少一层图、少一次编码量化，
         代价是少了那个可以单独关掉的开关。</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>不拿 L 当 V</h3></div>
      <p>把 HSL 的 L 直接当 HSV 的 V 用会差很多：S=0.25 偏 <b>25 码</b>、S=1 偏
         <b>64 码</b>（差的正好是 C/2）。本插件在 compose 内部按上式换算，
         没有这个近似。</p>
    </div>
  </div>
  <p class="note"><b>实测</b>：浮点恒等往返 <b>0.0001 码</b>（multi 两层 <b>0.0014 码</b>）、
     8 位 <b>0.49 码</b>——single 更准，multi 换的是分层开关；
     只改 S 曲线时 L 与色相的偏差 <b>&lt; 0.001 码</b>。转换由 babl 的
     <code>HSLA float</code> 完成，与 <code>component-extract</code> 的
     <code>hsl-s</code> / <code>hsl-l</code> 同一口径。依赖
     <code>lb:hsl-dual</code> / <code>lb:hsl-compose</code>。</p>""",
    ),
    dict(
        key='lab',
        slug='lab-split-curves',
        title='Lab Split (Curves, UI)',
        tag=('曲线', 't-blend'),
        count='L / a / b',
        menu='SuperMrWang → Curves → Lab Split (Curves, UI) · single',
        menus=['SuperMrWang → Curves → Lab Split (Curves, UI) · single',
               'SuperMrWang → Curves → Lab Split (Curves, UI) · multi',
               '图层右键 → SuperMrWang → Curves → 同上两条'],
        pdb='lb-plugin-lab-split-curves(image, drawables, group)\n'
            'lb-plugin-lab-split-curves-multi(image, drawables, group)',
        lede="""在 CIELAB 里调曲线：L* 是感知明度，a 是绿–品红轴，b 是蓝–黄轴。
       「黄了压 b、偏绿推 a」比在 RGB 里拉曲线直观得多。三个分量打包进一张数据图，
       三条曲线各管一个通道。""",
        body="""<div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>两种模式</h3><span class="pill">两条菜单</span></div>
      <p>菜单里是两条独立的过程——<b>… · single</b> 与 <b>… · multi</b>，
         点哪条就是哪个模式。对话框里只剩「收进图层组」一个开关。</p>
      <pre><code>single   Lab split            组 · 穿透（带 alpha 时组上还有蒙版）
           └─ 1 · Lab a/b/L     模式 正常        ← 一条算子链算完整 Lab 色

multi    Lab split            组 · 穿透（带 alpha 时组上还有蒙版）
           ├─ 2 · L             模式 LCh 明度   ← 只替换 L*
           └─ 1 · a / b         模式 正常        ← 算出 a、b 与明度</code></pre>
      <p>single 的滤镜栈：<code>decompose</code>（lb:lab-dual）→
         <b>a 曲线（红）</b> → <b>b 曲线（绿）</b> → <b>L 曲线（蓝）</b> →
         <code>compose</code>（lb:lab-compose）。</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>single 还是 multi</h3></div>
      <p>GIMP 只有 LCh 的三个分量混合模式，Lab 的 a、b 没有对应项。好在 L* 在
         Lab 与 LCh 里是同一个量（逐位精确），所以明度能单独一层借过来；a、b
         必须成对还原——它们共同决定彩度与色相，拆开就不是线性映射了。</p>
      <p><b>multi</b> 因此是两层：a/b 数据图层在下面算完整颜色，L 层用 LCh 明度
         模式盖上去只换明度。关掉 L 层就能看「原明度 + 调过 a/b」的中间结果。</p>
      <p><b>single</b> 把 L* 也收进 compose，两层变一层。少的不只是一个图，还少了
         「这层用混合模式、那层用正常模式」两套语义并存的地方。</p>
      <p>数据图里中性灰落在 <b>0.502</b>：a 曲线在 0.5 附近往上抬是往洋红推、
         往下压是往绿推；b 曲线同理（上=黄、下=蓝）。</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>量程与实测</h3></div>
      <p>按 babl 的 <code>CIE Lab float</code>（D50）：<code>a' = (a*+128)/255</code>、
         <code>L' = L*/100</code>。浮点恒等往返 <b>0.0024 码</b>（multi 两层
         <b>0.0044 码</b>）、8 位 <b>0.49 码</b>；
         只改 a 曲线时结果的 b* 与 L* 偏差 <b>0.00001 码</b>级。</p>
    </div>
  </div>
  <p class="note">a、b 是直角坐标：调 a 会连带改彩度与色相（这正是「整体偏绿」该有的
     行为）。要彩度、色相各自单独动，用 LCh 那个插件。超 sRGB 色域的点在 8 位图上
     会被裁——那是色域的事实。依赖 <code>lb:lab-dual</code> /
     <code>lb:lab-compose</code>。</p>""",
    ),
    dict(
        key='hsi',
        slug='hsi-split-curves',
        title='HSI Split (Curves, UI)',
        tag=('曲线', 't-color'),
        count='H / S / I',
        menu='SuperMrWang → Curves → HSI Split (Curves, UI) · single',
        menus=['SuperMrWang → Curves → HSI Split (Curves, UI) · single',
               '图层右键 → SuperMrWang → Curves → HSI Split (Curves, UI) · single'],
        pdb='lb-plugin-hsi-split-curves(image, drawables, group)',
        lede="""HSI 的 I 是 (R+G+B)/3，色相又用余弦定义——GIMP 的六条分量
       模式一条也对不上，连「借 HSV 色相换角」都会把 I 带走 22 码。于是三个分量
       合进同一层：红=S、绿=I、蓝=色相，三条曲线各管一个分量。""",
        body="""<div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>只有一个模式</h3><span class="pill">single</span></div>
      <pre><code>HSI split          组 · 穿透（带 alpha 时组上还有蒙版）
  └─ 1 · HSI S/I/H   模式 正常   ← 一条算子链算完整 HSI 色
  └─ 原图层（不动，可以隐藏）</code></pre>
      <p>滤镜栈：<code>decompose</code>（lb:hsi-dual）→ <b>S 曲线（红）</b> →
         <b>I 曲线（绿）</b> → <b>H 曲线（蓝）</b> → <code>compose</code>
         （lb:hsi-compose）。三层分量各占一个通道，互不串门。</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>为什么没有 multi</h3></div>
      <p>HSI 一个分量模式都借不到：<code>I=(R+G+B)/3</code> 不是 V 也不是 L；
         色相用余弦定义，接到「HSV 色相」模式上换角时保留的是 HSV 的 S/V，
         <b>I 会被带走 0.085（约 22 码）</b>。所以三个分量只能一起算。</p>
      <p>别的四个插件有 multi（拆成两张或三张分量层）：那几家至少有一个分量能借到
         现成的分量混合模式——HSV、LCh 三个都有，HSL 借色相，Lab 借明度。HSI 一个
         都没有，硬拆就是不准，所以这里只有 single。</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>两种色相角不是一回事</h3></div>
      <p>HSI 的色相是余弦定义（等亮度平面里的真实夹角），HSV 的是六边形投影上的
         参数角；两者只在 0°/30°/60° 重合，中间最多差 <b>1.117°</b>。数据图里存
         的是 HSI 的角度，<code>lb:hsi-compose</code> 也按 HSI 的余弦式逆变换，
         所以全程不需要换算，往返 <b>0.0001 码</b>（8 位 <b>0.5 码</b>）。</p>
    </div>
  </div>
  <p class="note">平均强度 I 比 HSV 的 max 更接近感知亮度，这也是 HSI 常见于图像
     分析与曝光校正的原因。S、I 推到极端时逆变换会出 sRGB 色域（HSI 的色域是
     六边形棱锥，不是立方体），出界部分按 0/1 裁掉。依赖 <code>lb:hsi-dual</code> /
     <code>lb:hsi-compose</code> 两个算子，缺了没有回退，插件会直接报错。</p>""",
    ),
    dict(
        key='frequency',
        slug='frequency-separation',
        title='高低频磨皮',
        tag=('磨皮', 't-tone'),
        count='一键',
        menu='SuperMrWang → Retouch → Frequency Separation → 高低频磨皮',
        menus=['SuperMrWang → Retouch → Frequency Separation → 高低频磨皮',
               '图层右键 → SuperMrWang → Retouch → Frequency Separation → 高低频磨皮'],
        pdb='lb-plugin-frequency-separation(image, drawables, radius, group)',
        lede="""把一张脸拆成<b>影调</b>与<b>细节</b>两层：低频管大块明暗与肤色过渡，高频管毛孔、痘印、细纹。调低频等于重新铺光，调高频等于控制质感，两者互不干扰——这是影楼修图里最老也最稳的一套结构。""",
        body="""  <div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>生成的结构</h3><span class="pill">穿透组</span></div>
      <pre><code>高低频磨皮            组 · 穿透（带 alpha 时组上还有蒙版）
  ├─ 2 · 高频（细节）  模式 颗粒合并 + 高通
  ├─ 1 · 低频（影调）  模式 正常 + 高斯模糊
  └─ 原图层（不动，可以隐藏）</code></pre>
      <p>两层各挂一条<b>非破坏滤镜</b>，半径是同一个量：改半径时两层一起改，
         否则叠回去就不再是原图。</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>两个滤镜的参数</h3></div>
      <p>低频层是 <code>gegl:gaussian-blur</code>，<code>std-dev</code> = 半径；
         高频层是 <code>gegl:high-pass</code>，<code>std-dev</code> = 半径，
         <b><code>contrast</code> 必须设 2.0</b>。默认的 1.0 只出一半差值，
         叠回去整张图会偏灰——这条是实测踩出来的，不是猜的。</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>恒等是怎么来的</h3><span class="pill">逐像素相同</span></div>
      <p>高通层其实是 <code>H = 0.5 + (原图 − 低频)</code>，叠回去用<b>颗粒合并</b>
         （<code>H + L − 0.5</code>），那个 0.5 的偏移正好抵消。所以刚建好时合成
         结果与原图逐像素相同；剩下的误差来自 <code>gegl:high-pass</code> 内部约
         <b>1 码</b>的定点偏移，与半径无关。</p>
    </div>
  </div>

  <div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>怎么修</h3></div>
      <ol class="steps">
        <li><b>低频层</b>：低透明度画笔、图章或涂抹工具把色块铺平——汗斑、肤色不均、
            明暗过渡都归它。</li>
        <li><b>高频层</b>：图章 / 修复画笔点掉痘印、毛孔、细纹，只动质感不动明暗。</li>
        <li><b>半径</b>就是分界线：1024 长的图从 4–8 px 起试。太大，细节被当成影调
            一起揉掉；太小，高频里会留下大块色斑。</li>
        <li>想整体重来：把两层的半径同时改回，或直接删组重生成——原图层一直没动。</li>
      </ol>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>实测</h3><span class="pill">check_retouch.py</span></div>
      <p>浮点与 8 位恒等 ≤ <b>1.5 码</b>；改半径后仍然恒等（说明是活的非破坏结构）；
         隐藏原图层后两层自己还原；带 alpha 的图由组蒙版保住透明度，零误差。</p>
      <p class="muted small">参数：<code>radius</code> 0.2–100 px（默认 8）、
         <code>group</code> 收进图层组。</p>
    </div>
  </div>""",
    ),
    dict(
        key='dodge',
        slug='dodge-burn',
        title='双曲线磨皮',
        tag=('磨皮', 't-tone'),
        count='一键',
        menu='SuperMrWang → Retouch → Dodge & Burn → 双曲线磨皮',
        menus=['SuperMrWang → Retouch → Dodge & Burn → 双曲线磨皮',
               '图层右键 → SuperMrWang → Retouch → Dodge & Burn → 双曲线磨皮'],
        pdb='lb-plugin-dodge-burn(image, drawables, amount, group)',
        lede="""提亮一条曲线、压暗一条曲线，各自压在一张全黑蒙版下。涂到哪里，哪里才变亮或变暗——没涂的地方与原图逐像素相同，所以可以反复叠加、随时反悔。""",
        body="""  <div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>生成的结构</h3><span class="pill">两层 · 黑蒙版</span></div>
      <pre><code>双曲线磨皮              组 · 穿透（带 alpha 时组上还有蒙版）
  ├─ 2 · 压暗（黑蒙版）  正常 · 曲线下压
  ├─ 1 · 提亮（黑蒙版）  正常 · 曲线上提
  └─ 原图层（不动，可以隐藏）</code></pre>
      <p>两层都是「正常」模式，各挂一条 <code>gimp:curves</code>（值通道）；
         蒙版全黑，所以刚建好时两层根本不参与合成——结果与原图<b>逐像素相同</b>。</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>涂的是蒙版，不是图层</h3></div>
      <p>点中图层的<b>蒙版缩略图</b>（白框套住的那张小图，不是图层缩略图），
         选柔边画笔、白色，不透明度 10–20%。涂到的地方蒙版变白，那一层才显形：
         涂提亮层变亮、涂压暗层变暗。涂过头就把前景色换成黑，盖回去。</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>曲线有多强</h3><span class="pill">12%</span></div>
      <p>「强度」参数是曲线在中间调偏离对角线的幅度：12 表示 0.5 处抬 0.12，
         约 <b>30 码</b>。默认 12，范围 1–40。宁少勿多——一层不够就再涂一遍，
         比一次涂死好收。</p>
    </div>
  </div>

  <div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>怎么修</h3></div>
      <ol class="steps">
        <li><b>提亮</b>：额头、鼻梁、颧骨高点、眼下三角区——把该亮的地方推上去，
            脸就立起来了。</li>
        <li><b>压暗</b>：脸颊两侧、下颌线、鼻翼阴影、眼窝——把该退的地方收回去。</li>
        <li>每涂一遍就切到下一个图层顺序（提亮 → 压暗 → 再看），避免一路加亮
            把皮肤涂成塑料。</li>
        <li>想检查涂了多少：按住 <kbd>Alt</kbd> 点蒙版缩略图，只看蒙版；黑白分布
            一目了然。</li>
      </ol>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>实测</h3><span class="pill">check_retouch.py</span></div>
      <p>恒等往返浮点 <b>0 码</b>、8 位 <b>0 码</b>（蒙版全黑，两层不参与）；
         蒙版涂白处严格等于曲线在该点的值；没涂的地方一位不动；带 alpha 的图
         透明度交给组蒙版，零误差。</p>
    </div>
  </div>""",
    ),
    dict(
        key='grey',
        slug='neutral-grey',
        title='中性灰磨皮',
        tag=('磨皮', 't-tone'),
        count='一键',
        menu='SuperMrWang → Retouch → Neutral Grey → 中性灰磨皮',
        menus=['SuperMrWang → Retouch → Neutral Grey → 中性灰磨皮',
               '图层右键 → SuperMrWang → Retouch → Neutral Grey → 中性灰磨皮'],
        pdb='lb-plugin-neutral-grey(image, drawables, group)',
        lede="""一张 50% 灰的柔光层，柔光在 0.5 处是恒等映射——刚建好时与原图逐像素相同。之后白色画笔提亮、黑色画笔压暗，原图像素一个都没动，整层删掉就能回到起点。""",
        body="""  <div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>生成的结构</h3><span class="pill">一层</span></div>
      <pre><code>中性灰磨皮            组 · 穿透（带 alpha 时组上还有蒙版）
  └─ 1 · 中性灰        模式 柔光 · 整层 128 灰
  └─ 原图层（不动，可以隐藏）</code></pre>
      <p>只有一层、没有蒙版：整层铺满 0.5 编码灰，混合模式柔光。修的时候直接
         在这层上涂，不像双曲线要切到蒙版。</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>为什么是柔光，不是叠加</h3></div>
      <p>两者在 0.5 处都恒等，区别在斜率：柔光平缓，一两笔的改动落在几个码以内，
         适合反复微调；叠加是 2 倍斜率，同样力度下手重一倍，更容易出色斑。</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>为什么是 128，不是 Lab 中灰</h3></div>
      <p>灰层填的是编码值 0.5（8 位图 128）。Lab 的 L*=50 换算到 sRGB 只有 0.46
         左右，柔光叠上去会把整张图压暗一点点——那就不是恒等了。这条是中性灰
         最容易踩的坑。</p>
    </div>
  </div>

  <div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>怎么修</h3></div>
      <ol class="steps">
        <li>点中「1 · 中性灰」这一层，柔边画笔，不透明度 <b>5–15%</b>、
            流量 10–30%。</li>
        <li><b>白色涂＝提亮</b>：推平暗斑、眼袋、法令纹阴影。</li>
        <li><b>黑色涂＝压暗</b>：收一收高光、压住油光、加深轮廓。</li>
        <li>涂过头就用 50% 灰（<code>#808080</code>）盖回去——这就是它比
            双曲线更好反悔的地方。</li>
      </ol>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>实测与一个实现注记</h3><span class="pill">0 码</span></div>
      <p>恒等往返浮点与 8 位都是 <b>0 码</b>；涂白变亮、涂黑变暗、没涂的地方
         一位不动；带 alpha 的图由组蒙版保住透明度。</p>
      <p>灰层的像素走 <code>get_shadow_buffer()</code> → <code>merge_shadow()</code>。
         直接写 <code>get_buffer()</code> 再 flush+update（上一版的做法）只保证数值对，
         投影和图层缩略图仍可能停在新图层的空内容上：<b>导出是对的、界面上那一层
         却是黑的</b>——而且只有「不带 AI」这一支会这样，AI 版本来就走 shadow
         路径。回归里盯住 <code>merge_shadow</code> 确实被调到。</p>
    </div>
  </div>""",
    ),
    dict(
        key='observe',
        slug='observe',
        title='观察层',
        tag=('观察', 't-noise'),
        count='六个菜单项',
        menu='SuperMrWang → Observe → 黑白 / 陡峭曲线 / 波浪曲线 / 饱和度 / 阈值 / 海报化',
        menus=['SuperMrWang → Observe → 六个菜单项，点了直接建',
               '图层右键 → SuperMrWang → Observe → 同上'],
        pdb='lb-plugin-observe-* 六个过程，全部零参数',
        lede="""修图最怕看不清问题就开始调。这六支把「先建一个观察层」压成一次点击：副本、滤镜、参数都已经配好，看完隐藏或删掉，原图层一个像素都没动。""",
        body="""  <div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>生成的结构</h3><span class="pill">一层副本</span></div>
      <pre><code>观察 · 陡峭曲线        副本 + 图层滤镜（参数随时可改）
原图层                 不动，像素一个都没变</code></pre>
      <p>副本是完整的像素副本，滤镜挂在副本上——右键副本 → 图层 → 滤镜就能
         把参数调回来，不存在「效果烤死在像素里」这回事。看完删掉整层即可，
         不留痕迹。</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>为什么不做成调整图层</h3></div>
      <p>GIMP 3 没有 Photoshop 那种独立调整图层，但图层滤镜是等价的：<b>参数
         是活的、像素是死的</b>。差别只在于它必须挂在某个图层上，所以先复制一层
         再挂，功能上没有任何损失。</p>
    </div>
  </div>

  <div class="dl primary-dl">
    <div class="dl-head"><h3>六种看什么</h3><span class="pill">零参数，点了就建</span></div>
    <div class="table-wrap"><table class="op-table">
      <thead><tr><th>菜单项</th><th>挂的滤镜</th><th>看什么</th></tr></thead>
      <tbody>
        <tr><td><b>黑白</b></td><td><code>gimp:desaturate</code>（<b>明度</b>）</td>
            <td>明暗结构、脏点、凹凸、色块之间的明度差。皮肤问题一大半在这一层
                就能看见，是和中性灰、双曲线配合最多的一层</td></tr>
        <tr><td><b>陡峭曲线</b></td><td>曲线 S 形，中间调斜率约 2.3 倍</td>
            <td>细微色斑、肤色不匀。原本要盯半天才看得出的过渡，被拉成明显的斑</td></tr>
        <tr><td><b>波浪曲线</b></td><td>去色 + 锯齿曲线（四个峰谷）</td>
            <td>色带、断层、渐变里的台阶。连续的色阶被反复翻折，哪里断了一眼
                就露出来——像等高线地形图</td></tr>
        <tr><td><b>饱和度</b></td><td><code>gimp:hue-saturation</code>，+100</td>
            <td>泛红、色偏、色块边界。皮肤该均匀的地方一泛红就跳出来</td></tr>
        <tr><td><b>阈值</b></td><td>去色 + 硬阶梯（切点＝中位数）</td>
            <td>灰尘、痘印、小污点。六种里最狠的一层，只剩形状</td></tr>
        <tr><td><b>海报化</b></td><td><code>gimp:posterize</code>，4 级</td>
            <td>大块边界、渐变是否干净。比阈值温和，还留一点结构</td></tr>
      </tbody>
    </table></div>
  </div>

  <div class="dl-grid">
    <div class="dl">
      <div class="dl-head"><h3>阈值为什么按中位数切</h3></div>
      <p>写死 0.5 是不行的：偏暗的图（夜景、深色截图、欠曝照片）整张都在 0.5
         以下，切出来是一块纯黑，什么都看不见。按图层亮度的<b>中位数</b>切，
         黑白天然各占一半。</p>
      <p>这里也没用 <code>gimp:threshold</code>：它的 low / high 语义和界面上那两个
         滑块并不一致——真实测下来，<code>low == high</code>（想切得干脆）会整片
         变黑，区间收窄切点还会飘。改成曲线做硬阶梯，切点就是中位数，行为确定。</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>两个容易被忽略的细节</h3></div>
      <p><b>波浪和阈值先转灰。</b>直接对彩色图操作，等值线会带上各通道自己的
         色相（紫绿蓝的环），信息量大但看着闹，判断「这块肤色不匀」反而更难；
         三通道各自过切点还会让阈值图变成彩色。</p>
      <p><b>黑白用明度（Luminance），不用亮度（Lightness）。</b>前者按人眼对
         R/G/B 的敏感度加权，红绿两块在 Lightness 下亮度相同、在 Luminance 下
         能分开——挑色斑要的正是后者。</p>
    </div>
  </div>""",
    ),
    dict(
        key='luminosity',
        slug='luminosity',
        title='明度蒙版',
        tag=('蒙版', 't-mask'),
        count='七条通道',
        menu='SuperMrWang → Luminosity Masks → 明度蒙版（7 条通道）',
        menus=['SuperMrWang → Luminosity Masks → 生成七条明度通道',
               '图层右键 → SuperMrWang → Luminosity Masks → 同上'],
        pdb='lb-plugin-luminosity-mask(image, drawables)',
        lede="""明度蒙版把「哪块该亮、哪块该暗」从一句形容变成可以随时载入的选区：
   按亮度切七刀，全在通道面板里，双击就选中。提亮天空、压暗地面、单独修中间调，
   都不用再手画蒙版。""",
        body="""  <div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>生成什么</h3><span class="pill">七条通道</span></div>
      <pre><code>明度 · 亮部 1（&gt; 64）      最宽的高光蒙版
明度 · 亮部 2（&gt; 128）
明度 · 亮部 3（&gt; 192）     只剩最亮的那截
明度 · 暗部 1（&lt; 192）      最宽的暗部蒙版
明度 · 暗部 2（&lt; 128）
明度 · 暗部 3（&lt; 64）
明度 · 中间调（64–192）    两端渐隐的梯形</code></pre>
      <p>全部落在<b>通道面板</b>里，不是图层——这是它们在 PS 里的原生形态。双击任意
         一条就变成选区，曲线、色阶、锐化都只作用在选中的范围里。</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>用法就三步</h3></div>
      <p><b>1</b>　选中图层 → 点菜单项，七条一次建好<br>
         <b>2</b>　双击通道 → 变成选区<br>
         <b>3</b>　复制一层，在选区里调曲线</p>
      <p>要挂成图层蒙版：选中通道后右键图层（配合 <b>Channel to Mask</b>）。
         重跑会先删掉上一批同名通道，不会越点越多。</p>
    </div>
  </div>

  <div class="dl primary-dl">
    <div class="dl-head"><h3>七条各挑什么</h3><span class="pill">线性色阶拉伸</span></div>
    <div class="table-wrap"><table class="op-table">
      <thead><tr><th>通道</th><th>怎么算</th><th>挑出什么</th></tr></thead>
      <tbody>
        <tr><td><b>亮部 1（&gt; 64）</b></td><td>亮度 64–255 拉到 0–255</td>
            <td>天空、受光面、白墙——所有不在阴影里的地方。最常用的一条</td></tr>
        <tr><td><b>亮部 2（&gt; 128）</b></td><td>128–255</td>
            <td>明确的高光。压高光、加云层细节</td></tr>
        <tr><td><b>亮部 3（&gt; 192）</b></td><td>192–255</td>
            <td>云、灯、反光。只想动最亮的那一小块时用</td></tr>
        <tr><td><b>暗部 1（&lt; 192）</b></td><td>亮部 3 的反相</td>
            <td>从阴影一直到中间调的大片区域</td></tr>
        <tr><td><b>暗部 2（&lt; 128）</b></td><td>亮部 2 的反相</td>
            <td>明确的暗部。压暗四周做暗角</td></tr>
        <tr><td><b>暗部 3（&lt; 64）</b></td><td>亮部 1 的反相</td>
            <td>死黑。提暗部细节、去噪点就用这条</td></tr>
        <tr><td><b>中间调（64–192）</b></td><td>亮部 1 减亮部 3，再归一化</td>
            <td>主体所在的那一层，两端渐隐——加对比不碰高光和阴影</td></tr>
      </tbody>
    </table></div>
  </div>

  <div class="dl-grid">
    <div class="dl">
      <div class="dl-head"><h3>为什么是通道，不是图层</h3></div>
      <p>明度蒙版在 PS 里本来就是通道，「载入成选区」是它的用法。做成灰度图层也能看，
         但每次都要手动「图层转选区」，多一步就少用一次。</p>
      <p>七条通道共用一次明度提取：复制图层 → 去色（明度加权）→ 读一遍像素 →
         套七张映射表 → 删掉副本。所以七条是同一份亮度切的，不会因为算了两遍而对不齐。</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>两个实现细节</h3></div>
      <p><b>中间调是相减，不是相乘。</b>两条亮部相乘，峰值只有 170 左右，蒙版灰蒙蒙的，
         当蒙版用时还得再补一条曲线；相减再按峰值归一化，峰值才是纯白、两端纯黑。</p>
      <p><b>按 8 位生成（256 级）。</b>蒙版本身是连续渐变，256 级在绝大多数叠加里看不出来。
         真遇上 16 位风光修图露台阶，可以改走 GEGL 色阶，让精度跟着图像走。</p>
    </div>
  </div>""",
    ),
    dict(
        key='ai-inpaint',
        slug='ai-inpaint',
        title='AI 局部重绘',
        tag=('AI', 't-noise'),
        count='选区 + 提示词',
        menu='SuperMrWang → AI → AI Inpaint…',
        menus=['SuperMrWang → AI → AI Inpaint…（简版：只问画什么）',
               'SuperMrWang → AI → AI Inpaint (Advanced)…（全参数）',
               'SuperMrWang → AI → AI Select by Name…（按名称自动选区）',
               'SuperMrWang → AI → AI Environment…（装 / 起 ComfyUI，看底模）'],
        menus_en=['SuperMrWang → AI → AI Inpaint… (three boxes)',
                  'SuperMrWang → AI → AI Inpaint (Advanced)… (every knob)',
                  'SuperMrWang → AI → AI Select by Name… (SAM2 selection)',
                  'SuperMrWang → AI → AI Environment… (install / start ComfyUI)'],
        pdb='lb-plugin-ai-inpaint(\n    image, drawables, prompt, preset, negative)\n'
            'lb-plugin-ai-inpaint-advanced(\n    image, drawables, prompt, preset, negative,\n'
            '    server, checkpoint, steps, cfg, seed, denoise,\n'
            '    grow, grow-mask-by, feather, timeout, keep-mask, scale)\n'
            'lb-plugin-ai-select(\n    image, drawables, object, sam2-model,\n'
            '    threshold, grow, shift-x, shift-y, server, timeout)\n'
            'lb-plugin-ai-env(image)',
        spec_note="处理对象是<b>当前选区</b>：先框出要改的地方，插件把这块连同周围一圈"
                  "裁下来交给 ComfyUI，回来的图当新图层贴回原位，羽化过的选区做图层蒙版。"
                  "没有选区它不会乱猜，会直接提示先框一块。",
        spec_note_en="It works on <b>the current selection</b>: frame what should change and "
                     "the plug-in crops that area plus a ring of context, sends it to "
                     "ComfyUI, then pastes the answer back as a new layer masked by your "
                     "feathered selection. With no selection it says so instead of guessing.",
        no_code_note=True,
        lede="""框一块地方，写一句提示词，剩下的交给本机 <b>ComfyUI</b>（Stable Diffusion）：
       插件把选区连同周围上下文裁下来、连蒙版一起送过去，等画完再把结果当新图层贴回原位。
       不需要联网，不需要账号，一张 1024×512 的图在本机显卡上约 9 秒。""",
        body="""  <div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>一次点击做了什么</h3><span class="pill">五步</span></div>
      <ol class="steps">
        <li>选区外扩 <code>grow</code>（默认 8 px，收拾接缝），外接框再带一圈上下文；</li>
        <li>裁切框宽高对齐到 <b>8</b>——VAE 是 8× 下采样，不对齐回来就错位；长宽比补到
            <b>≤ 2:1</b>，见下面「六个坑」；</li>
        <li>从<b>可见合成</b>读这块像素（图层比画布小时取到的是下面图层，不是黑），
            连同蒙版 PNG 发给 ComfyUI；</li>
        <li>轮询 <code>/history</code> 等它画完；</li>
        <li>结果读回成新图层，插在原图层正上方、偏移对回原地，羽化选区做图层蒙版。</li>
      </ol>
      <pre><code>AI Inpaint            新图层 · 带羽化图层蒙版
  └─ 原图层             不动，随时关掉对比

keep-mask 打开时，另存一条 "AI Mask" 通道，
以后想重新限定范围可以直接拿来用。</code></pre>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>选区要紧</h3><span class="pill">最容易踩</span></div>
      <p>蒙版盖住多少，模型就重画多少——它没有「这副眼镜戴在脸上该多大」的尺度概念。
         框满整个额头到脸颊，出来的就是一副盖住半张脸的巨大墨镜。贴着目标该在的位置
         框一条，上下各留 8~16 px 就够。</p>
      <p>边缘不用抠准：<code>grow</code> 会把选区外扩，<code>feather</code>（默认 4 px）
         管贴回时的过渡。真要精确形状，先在选区上做好再跑。</p>
    </div>
  </div>

  <div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>三个框</h3><span class="pill">简版只有这些</span></div>
      <p><b>Prompt —— 这里该变成什么。</b>写<b>结果</b>，不写动作：要去掉一只瓶子，写
         <code>empty wooden table, wood grain</code>，别写 <code>remove the bottle</code>。
         常用词可以直接写中文，<code>prompt_tools</code> 翻成英文再送（SD 本身只读英文，
         中文提示词在它那里等于噪声）。</p>
      <p><b>What to paint（preset）—— 主体下拉。</b>猫 / 狗 / 人 / 花 / 树 / 咖啡 /
         食物 / 车。选了以后提示词只补细节（颜色、姿态、环境）。
         <b>抹掉东西就选 Erase（keep the background）</b>：它不往提示词里加字，
         作用是告诉候选打分器「这一格要留空」——三张候选里「填得最平」的那张
         才会胜出，而不是「画得最多」的那张。</p>
      <p><b>Negative prompt —— 不要什么。</b>默认已把画风压向照片：
         <code>illustration, cartoon, flat graphic, poster, vector art, cgi</code>。
         这是修图插件，先让模型别往矢量插画跑；想要画风自己改这一栏。</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>多候选：出三张，自己挑</h3><span class="pill">variations</span></div>
      <p>一次采样可以出 2~4 张（<code>variations</code>，默认 3），先按接缝、糊／碎、
         跨边缘色台阶、选区外改动、结构密度打分，然后弹一个<b>缩略图挑选窗</b>：
         几张并排、标着序号和分数，点一下换一张，确认后只留选中的那张。</p>
      <p>缩略图只看「选区 + 30% 边距」——候选图层往往比选区高好几倍，整块缩下去
         三张会长得一模一样。勾掉「保留其余候选」就把没选中的删掉，默认留下当
         隐藏图层，随时点眼睛换回来。</p>
      <p class="muted small">批处理与「重复上次」不弹窗，直接用打分最优那张：
         一个会等鼠标的批处理任务等于卡死。<code>pick</code> 关掉也是这个行为。</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>参数框</h3></div>
      <p>GIMP 3 不会替插件生成参数对话框，得插件自己建。这一支在 <code>run()</code> 里
         调 <code>_shared/lb_dialog.py</code>：交互模式弹框、取消就是取消，
         批处理与「上次的值」直接放行，不再偷偷按默认值跑一遍。</p>
      <p class="muted small">这一课上过的不止这一支：不自己建框，参数就全部隐形，
         永远按默认值执行。</p>
    </div>
  </div>

  <div class="dl primary-dl">
    <div class="dl-head"><h3>高级版多出来的参数</h3><span class="pill">按需改，不是都得填</span></div>
    <div class="table-wrap"><table class="op-table">
      <thead><tr><th>参数</th><th>默认</th><th>什么时候动它</th></tr></thead>
      <tbody>
        <tr><td><code>server</code></td><td>空</td>
            <td>ComfyUI 不在 127.0.0.1:8188 时填；空则读 <code>$LB_COMFY_URL</code></td></tr>
        <tr><td><code>checkpoint</code></td><td>自动</td>
            <td>下拉，选项当场问 ComfyUI 要（SD 系 + Flux 系合一张表）；「自动」优先挑 SDXL inpaint</td></tr>
        <tr><td><code>steps</code></td><td>25</td>
            <td>要更细的质感往上加，25–30 之后收益很小</td></tr>
        <tr><td><code>cfg</code></td><td>7.5</td>
            <td>听不听话。太高会硬、出现重复图形；太低会飘</td></tr>
        <tr><td><code>seed</code></td><td>-1</td>
            <td>想复现同一张：把上一次日志里的种子填进来</td></tr>
        <tr><td><code>denoise</code></td><td>1.0</td>
            <td><b>加新物体保持 1.0</b>；只在「保留原结构、轻度改写」时降</td></tr>
        <tr><td><code>grow</code></td><td>8</td>
            <td>选区外扩多少像素再送。接缝明显就加大</td></tr>
        <tr><td><code>grow-mask-by</code></td><td>8</td>
            <td>模型可动的额外像素，8 px = 一个 latent 格；越大接缝越少、漂移越多</td></tr>
        <tr><td><code>feather</code></td><td>4</td>
            <td>贴回时图层蒙版的羽化半径</td></tr>
        <tr><td><code>timeout</code></td><td>600</td>
            <td>等 ComfyUI 的上限。CPU 兜底跑大图时往上调</td></tr>
        <tr><td><code>keep-mask</code></td><td>开</td>
            <td>要不要留 "AI Mask" 通道；只想要干净结果就关掉</td></tr>
        <tr><td><code>scale</code></td><td>0</td>
            <td>0 = 按底模的舒适尺寸送（SD1.5 512 / SDXL 1024）；1.0 = 原样送</td></tr>
        <tr><td><code>variations</code></td><td>3</td>
            <td>一次出几张（1~4）。简版也有。3 张里挑一张比赌一张稳得多，代价是采样时间乘上张数</td></tr>
        <tr><td><code>pick</code></td><td>开</td>
            <td>出多张时弹不弹挑选窗。关掉就静默用最优那张；批处理本来就不弹</td></tr>
      </tbody>
    </table></div>
  </div>

  <div class="dl primary-dl">
    <div class="dl-head"><h3>依赖：一条命令下齐（模型 / 节点包 / 权重）</h3><span class="pill">2026-11-24</span></div>
    <p>插件是压缩包，可 AI 那几个功能要的东西都在 ComfyUI 那一侧：模型分五个目录、
       Flux 要 <code>ComfyUI-GGUF</code>、按名称选区要 <code>ComfyUI-RMBG</code> 和
       1.1 GB 权重。让用户照着文档放文件是这个项目最容易失败的地方，所以有一条入口
       包干——先体检，再下缺的：</p>
    <pre><code>python tools/setup_comfy.py --check     # 缺什么、多大、装在哪
python tools/setup_comfy.py             # 默认：inpaint 两档 + 选区 + 抠图
python tools/setup_comfy.py --tier min  # 最小：只 SD1.5-inpaint（4.3 GB）
python tools/setup_comfy.py --tier full # 再加 Flux.1 Fill（12 GB）</code></pre>
    <p>它自己找 ComfyUI（便携包 / 源码目录 / <code>setup_ai.py</code> 装的
       <code>py/</code> 布局都认，目录来自 <code>--home</code> → 插件里选过的那个 →
       常见路径）；节点包和它的 pip 依赖成对装（少了依赖那个节点会静默消失，比不装
       更难查）；下载先写 <code>.part</code> 再改名，<code>hf-mirror</code> →
       <code>huggingface.co</code> 换源不丢进度，<b>落盘尺寸对不上就重下</b>；
       开跑前算磁盘；最后只有节点/补丁变了才重启，重启会等到
       <code>/system_stats</code> 真的通，再回读 <code>/object_info</code> 确认
       「底模几个、gguf 主干几个、节点加载了没」。</p>
    <p><b>sdxl</b>：<code>sd_xl_base_1.0_inpainting_0.1.safetensors</code> 丢进
       <code>models/checkpoints/</code> 就能用——「inpaint 专用」和「SDXL」两个条件
       同时凑齐，8 GB 卡 30~40 秒一张，<b>不用装任何扩展</b>。同一块选区、同一句
       提示词，SD1.5 给的是「糊的正面坐姿猫」，SDXL 给的是一只趴着、带接触阴影、
       接缝看不出来的橘猫。</p>
    <p><b>flux</b>：<code>flux1-fill-dev-Q4_K_S.gguf</code>（→
       <code>models/diffusion_models/</code>）+ <code>t5xxl_fp8_e4m3fn</code> 和
       <code>clip_l</code>（→ <code>models/text_encoders/</code>）+ <code>ae.safetensors</code>
       （→ <code>models/vae/</code>），还要装 <code>custom_nodes/ComfyUI-GGUF</code>。
       8 GB 卡一张 1~3 分钟，<b>许可禁止商用</b>。它不是「换个底模」那么简单：
       主干走 <code>UnetLoaderGGUF</code>、文本编码器拆成 T5+CLIP-L 两个、解码用单独的
       <code>ae</code>、提示词强度由 <code>FluxGuidance</code>（默认 30）管而不是
       <code>cfg</code>（固定 1.0）。所以看到 <code>.gguf</code> 或名字带 flux，
       <code>inpaint()</code> 会把整张节点图换掉。四个文件缺一个都跑不起来，
       <code>flux_assets()</code> 会点名缺哪个、该放哪。</p>
    <p><b>三档实测</b>（同选区、同提示词、同一张地板）：SD1.5 的猫毛发是一团、
       狗的腿糊在一起；SDXL 形体和投影对了，但同一句「a small cream puppy」
       画了两只狗，写 `one single` 才收住；Flux 给一只奶油色小狗、四条腿都在地上，
       猫的毛尖和眼神都是清楚的。代价 74~84 秒/张。</p>
    <p><b>自动挑底模</b>优先 SDXL 那一档 inpaint（细节明显强过 SD1.5），
       <b>Flux 不进自动</b>——它慢一个数量级，自动挑会让人以为插件卡死了。</p>
  </div>

  <div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>六个坑</h3><span class="pill">都在代码里绕开了</span></div>
      <p><b>1. 蒙版方向是反的。</b>ComfyUI 的 <code>LoadImage</code> 用 alpha 倒推蒙版
         （<code>mask = 1 - alpha</code>），所以「要重绘」必须写成<b>透明</b>。直接送灰度图
         会得到全 0 蒙版，跑完像素纹丝不动。</p>
      <p><b>2. 8× 对齐。</b>裁剪框宽高不是 8 的倍数就会被截断，回来的图比请求的小，
         贴回去整块错位。</p>
      <p><b>3. 模型必须和条件节点配对，配错就乱画。</b>inpaint 专用底模训练时见过
         「洞」，要配 <code>InpaintModelConditioning</code>（蒙版和被挖掉的图一起进条件）；
         普通底模配 <code>VAEEncode</code> + <code>SetLatentNoiseMask</code>。用普通底模
         走 <code>VAEEncodeForInpaint</code> 加 denoise 1.0 时，一块 260×100 的额头
         会被重绘出丝状眉毛和几道白痕、边界一条直线——这是 2026-11-24 的实测。
         换成 inpaint 底模 + 条件节点，同一块区域眉毛顺着原方向接上。</p>
      <p><b>4. 画幅比例。</b>SD 只在自己训练过的比例附近画得对。选区是眼睛那样一条
         1024×400（2.56:1）时，SDXL 会把整块画成平涂海报——一句
         <code>sunglasses</code> 出来是一块绿底配重复白色箭头。
         <code>plan_canvas_rect()</code> 一律先补到 ≤ 2:1：优先往画面里长真实像素，
         画面到边了才复制边缘，补出来的那圈贴回时被蒙版挡住。</p>
      <p><b>5. 短边与上下文。</b>只把长边对到 512 的话，1024×400 会变成 512×200 ——
         短边远低于 SD1.5 的 512，出来就是一排排重复图形；上下文只给 32 px 时
         模型看不到周围是什么，也会自己编。现在上下文按选区较长边的 0.75 倍给
         （至少 64 px），<code>work_size()</code> 两头卡：短边抬到家族下限
         （SD1.5 512 / SDXL 768），长边不超上限（768 / 1024）；大图里选一小块时
         还会先把上下文收窄（<code>fit_context()</code>），免得整块缩下去把细节
         缩没。</p>
      <p><b>6. 一次只画一张。</b>赌一张的失败率就是全部失败率。现在默认一次出
         <b>3 张</b>（<code>RepeatLatentBatch</code>，共享模型加载），按四项打分排序：
         接缝比周围硬不硬、填充区比周围糊还是碎、跨边缘有没有颜色台阶、选区外
         有没有被改动。最好的那张显示，其余藏在图层面板里（点眼睛就能换）。胜出
         那张再做两步收尾：<b>接缝色差补偿</b>（只补低频偏移，生成细节不动）和
         <b>颗粒匹配</b>（周围是颗粒感照片就补噪点，干净照片不加）。<code>Variations</code>
         设成 1 就是原来的一枪定生死。</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>按名称自动选区</h3><span class="pill">不手描</span></div>
      <p><b>AI Select by Name…</b> 不描边，只写名字：<code>ear</code>、<code>left
         eye</code>、<code>the white shirt</code>。它把图层送去 ComfyUI，走
         ComfyUI-RMBG 的 <b>SAM2Segment</b>——GroundingDINO 先把文字变成候选框，
         SAM2 再按框切出蒙版——蒙版回来变成<b>普通 GIMP 选区</b>。这一步不改一个
         像素，后面的 AI 填充、调色、局部模糊、抠图都能接着用。</p>
      <p>实测 744×1120 的人像、<code>sam2.1_hiera_tiny</code> 档：<b>5.8 秒</b>选中
         74×102 的耳朵，边界和手描的一致。档位越大边缘越准（<code>base_plus</code>
         在杂乱背景上更稳），代价是慢一些。</p>
      <p><b>要在物体旁边加东西，记得平移选区。</b>SAM2 给的是物体轮廓、不含周围的
         留白：框住整只耳朵再写 <code>earring</code>，出来的是压在耳朵上的金环和一个
         黑洞；把 <code>Shift selection Y</code> 调 +58、让选区落到耳垂下方之后，
         才是一枚挂在耳垂上的金环。改物体本身（换衣服、去掉图案）就直接用原框。</p>
      <p>一次性准备：<code>python tools/setup_comfy_sam2.py</code>——装
         <code>groundingdino-py</code> / <code>hydra-core</code> / <code>omegaconf</code>、
         下 SAM2-tiny + GroundingDINO + bert-base-uncased（约 1.2 GB，走 hf-mirror）、
         再写一个 <code>custom_nodes/zz_bert_shim</code> 补丁（transformers 5.x 删掉了
         <code>BertModel.invert_attention_mask</code>，补上才能跑）。装完重启 ComfyUI。</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>AI 环境</h3><span class="pill">装在哪都行</span></div>
      <p><b>AI Environment…</b> 打开先报状态：连不连得上、什么版本、几个底模，以及
         <b>ComfyUI 装在哪、用的是哪个 python</b>。目录不对就点
         <b>Choose folder…</b> 手选（含 <code>main.py</code> 的目录，或包着
         <code>ComfyUI/</code> 的外层目录），选择会存进配置文件，下回不用再选。</p>
      <p><b>Start</b> 起服务、<b>Stop</b> 停掉插件自己起的那个进程、
         <b>One-click install…</b> 首次装环境（约 10 GB：嵌入式 Python + torch cu128 +
         ComfyUI + 一份底模）、<b>Model folder</b> 直接打开
         <code>models\\checkpoints</code>、<b>Refresh</b> 重新探测并带出日志尾几行。</p>
      <p>默认开着「ComfyUI 没在运行时自动启动」：跑 AI 之前先探活，连不上就按选好的
         目录在<b>后台</b>拉起来（不弹控制台，输出写 <code>comfyui.log</code>），等它就绪
         再继续。只用手选过的目录、不去猜——猜错会拿另一个 Python 起别人的 ComfyUI。</p>
      <p class="muted small">配置：Windows 在 <code>%APPDATA%\\SuperMrWang\\comfyui.json</code>，
         Linux/macOS 在 <code>~/.config/SuperMrWang/comfyui.json</code>。安装器随插件走
         （包里的 <code>ai-setup/</code>），不需要另外去找。</p>
    </div>
  </div>

  <div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>实测</h3><span class="pill">check_ai_inpaint*.py</span></div>
      <p><code>tools/check_ai_inpaint.py</code> <b>298 条</b>断言跑在本地 mock 服务上
         （不需要显卡）：蒙版方向、8× 对齐、画布补边、缩放倍率上下限、底模家族判定、
         工作流节点与连线、提示词中英转换、候选打分（插入 / 抹除两套判据）、失败退路。</p>
      <p><code>tools/check_ai_inpaint_gimp.py</code>（107 条）在真实 GIMP 3.2 里把过程跑一遍：
         选区 → 提示词 → 新图层、蒙版与通道、候选挑选窗的裁切与选择、乱填的底模名
         被下拉拒回。</p>
      <p>速度（RTX 3070 Ti，SDXL，25 步，1024×512）：<b>8.7 秒</b>。同一尺寸走 CPU
         兜底是 <b>94 秒</b>（384×256 实测），能跑但不适合批量。</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>前提</h3></div>
      <p>一个在跑的 ComfyUI + 一份底模。插件只用标准库发 HTTP，不装任何 Python 依赖；
         HTTP 与 PNG 编解码都在 <code>plugin/_shared/ai_client.py</code> 里，
         回归测试用 <code>tools/mock_comfy.py</code> 顶替真服务。</p>
      <p>中文界面的人不用记参数名：<code>po/zh_CN.po</code> 里这些标签都翻过，
         菜单、参数框、状态提示都是中文。</p>
    </div>
  </div>""",
    ),
    dict(
        key='ai-expand',
        slug='ai-expand',
        title='AI 扩图',
        tag=('AI', 't-noise'),
        count='画布 + 提示词',
        menu='SuperMrWang → AI → AI Expand (Outpaint)…',
        menus=['SuperMrWang → AI → AI Expand (Outpaint)…（四周 / 左右 / 单边）',
               'SuperMrWang → AI → AI Expand (Outpaint, Advanced)…（底模 / 种子 / 羽化）'],
        menus_en=['SuperMrWang → AI → AI Expand (Outpaint)… (four sides / left-right / one)',
                  'SuperMrWang → AI → AI Expand (Outpaint, Advanced)… (model / seed / feather)'],
        pdb='lb-plugin-ai-expand(\n    image, drawables, prompt, negative, edges, amount,\n'
            '    variations, pick)\n'
            'lb-plugin-ai-expand-advanced(\n    image, drawables, prompt, negative,\n'
            '    edges, amount, variations, pick, server,\n'
            '    checkpoint, steps, cfg, seed, feather, timeout)',
        spec_note="处理对象是<b>整张画布</b>：把画布往外扩，扩出来的那一圈当成蒙版交给 "
                  "ComfyUI 画满。原图层一个像素都不重采样——结果是一层新图层，靠羽化"
                  "蒙版把自己盖在旧画布之外。<b>送出去的是硬蒙版</b>（0/255，并往原图里"
                  "多吃一圈），羽化斜坡只留给图层蒙版。",
        spec_note_en="It works on <b>the whole canvas</b>: grow it, then hand the new ring to "
                     "ComfyUI as a mask. The original pixels are never resampled — the result "
                     "is a new layer whose feathered mask only covers the band outside the old "
                     "canvas. <b>The mask sent out is hard</b> (0/255, grown into the original); "
                     "the feathered ramp is only used by the layer mask.",
        no_code_note=True,
        lede="""把画布往外扩一圈，让本机 <b>ComfyUI</b> 把新长出来的地方画满——Photoshop 的
       Generative Expand 就是这件事。走的还是 AI 填充那条 inpaint 管道，不新增任何节点；
       区别只在蒙版是算出来的，不是手画的。""",
        body="""  <div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>扩哪几边、扩多少</h3><span class="pill">七种组合</span></div>
      <p><b>四周 / 左右 / 上下 / 只左边 / 只右边 / 只上边 / 只下边</b>，每边一个像素数
         （默认 256）。选「左右」时上下就是 0——不会顺手把画布长高，让人以为插件自己
         乱动。</p>
      <p>提示词描述的是<b>整张图应该长什么样</b>，不是只描述新区域：「黄昏的海边、湿沙、
         远处的崖壁」。画布之外是什么模型看不见，只能靠这句话告诉它。</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>两张蒙版</h3></div>
      <p>新区域用<b>边缘像素复制</b>当起点（黑边会让模型把旁边的肤色一起压暗）。喂给模型
         的是<b>硬蒙版</b>：只有 0 和 255，还往原图里多吃一圈。因为 ComfyUI 那条工作流
         的终点是解码出图、<b>没有合成节点</b>，给它一张半透明的软蒙版，模型会把交界当成
         「半褪色的区域」重建，亮度被拉起来——贴回去就是一圈亮边。</p>
      <p><b>±24 px 的羽化斜坡只留给图层蒙版</b>，这样整条链路只混合一次。结果贴回后还会
         自动做两级修补：<b>接缝低频色差补偿</b>与<b>颗粒匹配</b>，都用的是多候选打分那套
         <code>quality.py</code>。</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>尺寸的实话</h3></div>
      <p>扩完的整张画布要送进模型，而 SD 只在自己训练过的分辨率上画得对：744×1120 左右
         各扩 240 之后是 1224×1120，SDXL 会按 1024 长边画，新带子回来要放大两三倍。
         <b>想要锐就用 Flux</b>，或者一次只扩一边、扩得少一点。</p>
      <p>实测（RTX 3070 Ti）：1224×1120 / 左右各 240，SDXL 两张候选 <b>35 秒</b>，Flux
         一张 <b>81 秒</b>。纯色平面上的<b>亮度亮边</b>已经修掉（跨交界的亮度爬坡从 25 级
         降到 3 级以内）；还剩一条 48 px 混合带里看得出「模型延续的内容没对齐」的影子，
         尤其规则几何（窗框、地砖）——那是这种做法的下限，不是色差。</p>
    </div>
  </div>""",
    ),
    dict(
        key='ai-upscale',
        slug='ai-upscale',
        title='AI 超分放大',
        tag=('AI', 't-noise'),
        count='2–4 倍',
        menu='SuperMrWang → AI → AI Upscale…',
        menus=['SuperMrWang → AI → AI Upscale…'],
        menus_en=['SuperMrWang → AI → AI Upscale…'],
        pdb='lb-plugin-ai-upscale(\n    image, drawables, model, factor, server, timeout)',
        spec_note="处理对象是<b>当前图层</b>：放大结果是一层新图层，位置按倍率对齐原图层，"
                  "原图层原样留着。和「图像 → 缩放图像」不是一回事。",
        spec_note_en="It works on <b>the current layer</b>: the result is a new layer placed at "
                     "the scaled offset, and the original stays untouched. This is not "
                     "Image → Scale Image.",
        no_code_note=True,
        lede="""用放大网络（4x-UltraSharp 一类 ESRGAN）把图层放大 2~4 倍——放大的是<b>细节</b>，
       不是插值出来的糊。GIMP 自己的缩放只会变平滑，这块是硬缺口。节点是 ComfyUI 自带的，
       只需要一个 <b>64 MB</b> 的权重，不用装任何扩展。""",
        body="""  <div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>倍率怎么来的</h3><span class="pill">原生 4 倍</span></div>
      <p>ESRGAN 一类都是 <b>4 倍网络</b>：要 2 倍就先 4 倍再 lanczos 缩一半，比直接 2 倍
         插值清楚得多，也快（时间只跟原图大小有关）。3 倍同理。</p>
      <p>放大只对「本来有信息、只是分辨率不够」的图有用；严重失焦或压缩到发糊的图，
         放大会把噪点和块效应一起放大。</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>先算像素，再动手</h3></div>
      <p>4000×3000 放 4 倍是 <b>1.9 亿</b>像素，GIMP 拖不动、内存也扛不住。插件在发请求
         之前就把结果尺寸算出来，超了直接说清楚「用更小的倍率，或者先裁出你要的那块」，
         而不是跑到一半崩掉。</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>实测</h3></div>
      <p>744×1120 → 1488×2240（2 倍，实际走 4 倍再回缩）：<b>10 秒</b>（RTX 3070 Ti，
         4x-UltraSharp）。皮肤会略微「干净」一点，发丝与布料边缘明显变实，没有出现
         塑料感或白边。</p>
      <p>换模型只要把权重丢进 <code>models/upscale_models/</code>，下拉里就会出现；
         没装的话跑一次 <code>tools/setup_comfy.py --only upscale</code>。</p>
    </div>
  </div>""",
    ),
    dict(
        key='cutout',
        slug='cutout',
        title='抠图 / 移除背景',
        tag=('蒙版', 't-mask'),
        count='AI + 本地两条路',
        menu='SuperMrWang → Mask → 抠图 / 移除背景（本地 / AI）',
        menus=['SuperMrWang → Mask → 抠图 / 移除背景（本地）',
               'SuperMrWang → Mask → 抠图 / 移除背景（AI）'],
        menus_en=['SuperMrWang → Mask → Cut Out (Local)',
                  'SuperMrWang → Mask → Cut Out (AI)'],
        pdb='lb-plugin-cutout-local(\n    image, drawable, threshold, seeds, shrink,\n'
            '    feather, background, color, bg-file, keep-mask, use-selection)\n'
            'lb-plugin-cutout-ai(\n    image, drawable, model, resolution, sensitivity,\n'
            '    refine, shrink, feather, background, color, bg-file, keep-mask)',
        lede="""把主体从背景里抠出来：图层加一张羽化过的蒙版，主体之外透明，顺手还能
   垫一层纯色（白底证件照、电商主图）或一张新背景图。两条路——AI 那条连发丝都能
   分开，本地那条对付纯色和渐变背景是毫秒级的。""",
        body="""  <div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>两条路各自管什么</h3><span class="pill">按素材挑</span></div>
      <div class="table-wrap"><table class="op-table">
        <thead><tr><th>菜单项</th><th>怎么找主体</th><th>什么时候用</th></tr></thead>
        <tbody>
          <tr><td><b>抠图（AI）</b></td>
              <td>缩略图发给本机 ComfyUI 的 <code>RMBG</code> /
                  <code>BiRefNetRMBG</code> 节点，拿回来的 alpha 当蒙版</td>
              <td>头发、毛绒、透明玻璃、绿幕、复杂背景。单张 4~6 秒</td></tr>
          <tr><td><b>抠图（本地）</b></td>
              <td>从四条边的多个种子点泛洪选背景，再反选。已有选区时
                  <b>直接把选区当主体</b>，只做收边</td>
              <td>纯色、渐变、影棚白底；或者想先粗框一下再自动收边。毫秒级</td></tr>
        </tbody>
      </table></div>
      <p>两条路的收尾是同一段代码：蒙版 → 收缩 <code>shrink</code> 像素 → 羽化
         <code>feather</code> → 图层蒙版 + <code>Cutout Mask</code> 通道 → 按需垫背景。</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>输出形态</h3></div>
      <p><b>透明</b>：只加蒙版，导出 PNG 就是透明底。<b>纯色</b>：在照片下面新建一层
         纯色（默认白），证件照、主图直接可用。<b>图片</b>：选一张背景图，按 cover
         等比缩放铺满、居中裁切，放在照片下面。</p>
      <p>三种都是非破坏的：原图层像素没动，蒙版随时能改，背景层删掉就回到透明。</p>
    </div>
  </div>

  <div class="dl primary-dl">
    <div class="dl-head"><h3>实测</h3><span class="pill">RTX 3070 Ti · 1024×1536 卷发</span></div>
    <p>同一张爆炸卷发人像，两个节点各跑一遍（含模型加载、峰值显存靠轮询
       <code>/system_stats</code> 记）：</p>
    <div class="table-wrap"><table class="op-table">
      <thead><tr><th>模型</th><th>耗时</th><th>显存峰值</th><th>半透明像素</th></tr></thead>
      <tbody>
        <tr><td>RMBG-2.0 @1024</td><td>4.7 s</td><td>1.7 GB</td><td>109 万</td></tr>
        <tr><td><b>BiRefNet-HR-matting @2048</b></td><td>4.1 s</td><td>2.4 GB</td>
            <td><b>133 万</b></td></tr>
        <tr><td>BiRefNet_lite-2K @2048</td><td>21.2 s</td><td>1.6 GB</td><td>79 万</td></tr>
      </tbody>
    </table></div>
    <p>放大到 2 倍看头顶那圈散开的细丝：RMBG 的丝成缕但偏粗，BiRefNet-HR-matting
       多出一层更细、更连贯的散丝，<b>丝数多约两成</b>；lite-2K 则明显吃掉了一片，
       还更慢。所以「要发丝」选 <b>BiRefNet-HR-matting</b>，「要快、开箱即用」还是
       RMBG-2.0——两者只差 0.6 秒，差的是那 424 MB 的第一次下载。</p>
    <p>主体占比 59.6%，白衬衫边缘干净；<code>shrink=1</code> 收掉 AI 边界外扩的
       半像素，白底上看不到白边。</p>
    <p>本地版在一张 400×300 的「白底 + 红方块」上：泛洪覆盖四边 100%，
       主体内部蒙版 255、四角 0，全程没有 Python 逐像素循环——
       <code>gimp-image-select-contiguous-color</code> 是 C 实现，24MP 也是毫秒级。</p>
  </div>

  <div class="dl primary-dl">
    <div class="dl-head"><h3>两个节点，十六个模型</h3><span class="pill">2026-12 逐个实测</span></div>
    <p>ComfyUI-RMBG 这个包里有<b>两个</b>抠图节点：老的 <code>RMBG</code>（4 个模型）和
       后来加的 <code>BiRefNetRMBG</code>（12 个 BiRefNet 变体）。插件两个都问，
       模型按「开箱即用的排前面」拼成一个下拉。</p>
    <p>它们的<b>接口不一样</b>，这不是小事：<code>BiRefNetRMBG</code>
       <b>没有 <code>process_res</code> 输入</b>，分辨率写死在模型配置里。所以插件要按
       模型反查该塞哪个节点，而不是把同一份参数塞给两边——塞错了 <code>/prompt</code>
       会以输入校验失败拒掉，报错还看不出是这个原因。</p>
    <div class="table-wrap"><table class="op-table">
      <thead><tr><th>模型</th><th>第一次用要做什么</th><th>实测</th></tr></thead>
      <tbody>
        <tr><td><b>RMBG-2.0</b></td>
            <td>无。装 ComfyUI-RMBG 时就连带下好了（812 MB）</td>
            <td>768×1024 人像 4.6 秒，发丝最干净 —— 默认选它</td></tr>
        <tr><td><b>BiRefNet-HR-matting</b></td>
            <td>首次下 424 MB。2048 原生，固定分辨率</td>
            <td>同一张图 4.1 秒、峰值 2.4 GB；散开的细发丝比 RMBG 多约 22%
                （半透明像素 133 万 vs 109 万）—— <b>发丝最完整的一个</b></td></tr>
        <tr><td><b>BiRefNet-HR</b></td>
            <td>首次下 424 MB。2048 原生</td>
            <td>和上面同一个骨干，没有 matting 头，边缘更硬一点</td></tr>
        <tr><td><b>BiRefNet_lite-2K</b></td>
            <td>首次下 170 MB。2048 原生</td>
            <td>小骨干，同一张图 21 秒，细丝掉了约 27%——比 HR 慢还比它差，
                只有显存实在紧才用</td></tr>
        <tr><td><b>BEN2</b></td><td>首次下约 1.1 GB 权重</td>
            <td>批量推理快，边缘略软；人像、商品都可以</td></tr>
        <tr><td><b>BEN</b></td><td>首次下约 1.1 GB 权重（实测下载 8 分钟）</td>
            <td>能用，但没有明显强过 BEN2，下载最久</td></tr>
        <tr><td><b>INSPYRENET</b></td>
            <td>要装 Python 包 <code>transparent-background</code>（连带
                onnxruntime），而且它默认走 CPU</td>
            <td>没装必炸；装了也比 RMBG-2.0 慢，不推荐</td></tr>
      </tbody>
    </table></div>
    <p><b>「AI 工作尺寸」对 BiRefNet 那批无效。</b>它们的分辨率由模型自己定
       （HR / HR-matting / lite-2K 是 2048，其余 1024），下拉里已经写在名字后面。
       上传给 ComfyUI 的图仍然是长边 ≤ 2048 的原图，所以 2048 那三个是真的按 2048
       在跑，不会因为工作尺寸设成 1024 就白丢细节。</p>
    <p><b>matting 头给的是 254 不是 255。</b>实测 BiRefNet-HR-matting 的输出，
       整张图<b>一个 255 都没有</b>，主体内部恒为 254。254/255 = 99.6%，屏幕上
       看不出来，但贴到深色背景上会透出 0.4% 的底色——主体轻微发灰。所以插件拿到
       alpha 后先把 250 以上吸附成实心（<code>snap_solid</code>），再转蒙版。
       真正的飞发丝在 30~200 这一段，一个都不动。RMBG-2.0 也有这个问题，只是
       只有两成像素是 254，不那么显眼。</p>
    <p>下载那几分钟里 ComfyUI 窗口只多出几行 <code>Downloading…</code>，进度条不动，
       插件这边只能等。所以超时提示写的是「正在下约 N MB 权重，再等等」，
       而不是「图太大或步数太多」。等不了就换 RMBG-2.0。</p>
    <p><b>显存。</b>插件启动时会读一次 ComfyUI 的 <code>/system_stats</code>，
       把当前这张卡的显存记下来：装不下的模型在下拉里会多一句「需要约 N GB 显存」，
       但<b>不禁用</b>——把「AI 工作尺寸」降一档通常就过了。同一个数字还决定
       工作尺寸的默认值：6 GB 以下降到 768，8~11 GB 保持 1024，12 GB 以上抬到
       1536。实测 1024 → 2048 对分割精度几乎没有提升（同一张合影腿宽 81 vs 83 px），
       所以 2048 只留给人手动选，不设为默认。</p>
    <p><b>2048 没想象中吃显存。</b>BiRefNet-HR-matting 在 8 GB 的 3070 Ti 上跑
       1024×1536 的图，<code>/system_stats</code> 轮询到的峰值只有 <b>2.4 GB</b>
       （RMBG-2.0 是 1.7 GB）。它终究是 CNN 骨干，注意力只在最后几层，不像扩散
       模型那样随分辨率平方爆掉——表里写 4 GB 是留了余量给更大的图和别的节点驻留。</p>
    <p>想自己核对：<code>python tools/check_cutout_models.py</code> 会把每个模型逐个
       真跑一遍，打印每个的耗时与失败原因。</p>
  </div>

  <div class="dl-grid">
    <div class="dl">
      <div class="dl-head"><h3>蒙版怎么从 AI 的 alpha 变成选区</h3></div>
      <p>AI 回来的 alpha 尺寸是缩略图的（长边 ≤ 2048）。在 Python 里把它插值到
         4000×6000 要十几秒；这里建一个同尺寸的临时图层，RGB=白、A=alpha，
         插进图像后让 GIMP 自己 <code>gimp-layer-scale</code> 到画布大小，
         再 <code>select-item</code> 取它的 alpha——缩放是 C 做的，Python 只搬一次
         <code>mw×mh×4</code> 字节。</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>两个静默失败</h3></div>
      <p><b>泛洪一个点都没选中时 GIMP 不报错</b>：选区是空的，反选之后就成了整张图，
         看起来像「把主体抠成了全白」。所以先看边框采样点的命中率，低于 35% 直接
         报错让人调阈值或换 AI 版。</p>
      <p><b>背景层插错位置会盖住照片</b>：<code>insert_layer</code> 的 position 从
         顶部数，插到照片的 pos 是插在它<b>上面</b>。要插 <code>pos + 1</code>。</p>
    </div>
  </div>""",
    ),
    dict(
        key='select-subject',
        slug='select-subject',
        title='选择主体',
        tag=('蒙版', 't-mask'),
        count='AI 认主体 · 一主体一层',
        menu='SuperMrWang → Mask → 选择主体（AI）…',
        menus=['SuperMrWang → Mask → 选择主体（AI）…'],
        menus_en=['SuperMrWang → Mask → Select Subject (AI)…'],
        pdb='lb-plugin-select-subject(image, drawables, model, resolution, '
            'sensitivity,\n    refine, mode, margin, gap, min-area, '
            'max-subjects, feather,\n    hide-source, keep-selection)',
        lede="""PS 的「选择主体」只给你一张合并的蒙版：合影里有三个人，你还是得自己
   一块块抠。这个往前走一步——AI 认出整幅主体之后按连通域拆成实例，一个主体
   一层，全装进同一个图层组，各自一张蒙版。原图一个字节不动。两人轮廓重叠、
   连通域拆不开时，换成「按选区」：圈住谁就只切谁。""",
        body="""  <div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>从一张蒙版到 N 层</h3><span class="pill">五步</span></div>
      <div class="table-wrap"><table class="op-table">
        <thead><tr><th>步骤</th><th>做什么</th><th>为什么这么做</th></tr></thead>
        <tbody>
          <tr><td><b>1 AI 认主体</b></td>
              <td>缩略图发给本机 ComfyUI 的 <code>RMBG</code>（BiRefNet / RMBG-2.0），
                  拿回带 alpha 的整幅主体</td>
              <td>发丝、毛绒这些没有明确边界的东西，只有分割模型靠谱</td></tr>
          <tr><td><b>2 二值</b></td>
              <td>alpha ≥ 128 记为主体，其余算背景</td>
              <td>和 PS 的默认阈值一致；软边留到第 5 步再处理</td></tr>
          <tr><td><b>3 腐蚀</b></td>
              <td>按 <code>gap</code> 像素做方形腐蚀，把「手拉手」「衣角搭着」
                  这类细连接咬断</td>
              <td>不腐蚀的话，两个人只要碰在一起就是一个连通域，拆不开</td></tr>
          <tr><td><b>4 连通域</b></td>
              <td>8 邻域标记，按面积过滤、排序、截断</td>
              <td>「有几个主体」这件事，二值图上就是数连通域，不需要第二个模型</td></tr>
          <tr><td><b>5 软边长回来</b></td>
              <td>从每个连通域做多源 BFS，把 alpha &gt; 0 的半透明边缘按最近的
                  主体分配</td>
              <td>二值只用来<b>认</b>主体；最终蒙版的值直接取原 alpha，发丝的半透明
                  一点没丢，两张蒙版也不会重叠</td></tr>
        </tbody>
      </table></div>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>单主体不复制</h3></div>
      <p>只有一个人时，建组、复制层都是噪音：直接把蒙版加在当前图层上，和「抠图」
         的行为一致。</p>
      <p>两个及以上才建 <code>Subjects</code> 组（PASS_THROUGH），按面积从大到小
         复制层、各自上蒙版，最大的放最上面，层名带占比：
         <code>Subject 1 (57%)</code>。占比是判断「拆得对不对」的第一眼依据——
         两个人应该是 6:4 左右，出现 99% 就说明根本没拆开。</p>
      <p>源图层保持不动，默认也不隐藏。复制层在各自蒙版范围内和原图逐像素一致，
         所以画面上看不出变化；想挪开某个主体时，把「隐藏源图层」勾上就不会
         在底下留一个原样的影子。</p>
    </div>
  </div>

  <div class="dl primary-dl">
    <div class="dl-head"><h3>参数各管一段</h3></div>
    <div class="table-wrap"><table class="op-table">
      <thead><tr><th>参数</th><th>默认</th><th>调它的时候</th></tr></thead>
      <tbody>
        <tr><td><b>取什么</b></td><td>自动</td>
            <td>自动拆不开（两人轮廓重叠）→ 换成「选区」，先圈住要的那个人</td></tr>
        <tr><td><b>AI 工作尺寸</b></td><td>1024<br><span class="muted">大显存 1536</span></td>
            <td>原图很大、主体只占一小块时提到 1536/2048，小主体能多留点像素。
                但别指望它解决「两个人粘在一起」——1024 → 2048 实测腿宽 81 vs
                83 px，精度受模型上限约束，不受这个参数约束</td></tr>
        <tr><td><b>选区留白（%）</b></td><td>0</td>
            <td>只对选区模式有效。切掉发梢、脚尖 → 加到 2~5；别大到把旁边的人
                也圈进矩形</td></tr>
        <tr><td><b>分开粘连（px）</b></td><td>2</td>
            <td>两个人手拉手还粘在一起 → 加到 3~5；手指、耳朵被啃掉 → 降到 0~1。
                腐蚀过头（主体整个消失）会自动退回未腐蚀的结果，不会给你空图层</td></tr>
        <tr><td><b>最小主体（%）</b></td><td>0.3</td>
            <td>反光点、远处的路人被当成主体 → 调大；杯子、手机这类小件被漏掉 →
                调小。全被滤掉时会保底留下最大的那一个</td></tr>
        <tr><td><b>最多几个</b></td><td>8</td>
            <td>合影人数多、只想要前排 → 调小，按面积留最大的几个</td></tr>
        <tr><td><b>羽化</b></td><td>1.5</td>
            <td>AI 的边本来就软，一般 1~2 就够；贴到另一张图上怕「剪纸感」再加</td></tr>
      </tbody>
    </table></div>
  </div>

  <div class="dl-grid">
    <div class="dl">
      <div class="dl-head"><h3>两种取法</h3><span class="pill">先试自动</span></div>
      <p><b>自动</b>（默认）把整幅图交给 RMBG，数连通域拆开。人站得开的合影、
         多件商品、多只宠物都用它，一次到位。</p>
      <p><b>按选区</b>只切当前选区里的那一个。先用矩形选框（或套索）圈住人，
         再运行，插件取选区的外接矩形和 AI 蒙版求交——边界仍然由 AI 给，选区
         只负责回答「是哪个人」。结果<b>总是复制一层</b>，原图留着。</p>
      <p>为什么用外接矩形而不是选区形状本身：随手圈的椭圆在人身上会收窄，
         直接求交会把脚尖、发梢切成一条突兀的圆弧。矩形只回答「在哪一块」，
         比椭圆好用得多。切边了就把「选区留白」往上加一点。</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>为什么要按选区</h3></div>
      <p>两人轮廓在画面上<b>重叠</b>时（一个人站在另一个人身后偏一点），alpha
         连成一整块，腐蚀和分水岭都只能猜一条缝出来。实测一张 1536×962 的四人
         场景：男人和女人合并成 65%，<code>gap</code> 加到 40 都不裂；加到 52
         勉强裂开，但那时女人的腿已经被腐蚀掉了。</p>
      <p>猜边界一定会有人的手臂被切给对方。这时唯一可靠的信息是「用户圈的是
         谁」，所以边界交回给用户指认。</p>
    </div>
  </div>""",
    ),
    dict(
        key='refine',
        slug='refine',
        title='选择并遮住',
        tag=('蒙版', 't-mask'),
        count='六根滑杆 + 实时预览',
        menu='SuperMrWang → Mask → 选择并遮住（精修边缘）…',
        menus=['SuperMrWang → Mask → 选择并遮住（精修边缘）…'],
        pdb='lb-plugin-refine-mask(image, drawables, radius, smart, smooth,\n'
            '    feather, contrast, shift, decontaminate, output, work-size)',
        lede="""选区做完了，边还是糊的：AI 抠图回来的 alpha 半透明、魔棒选出来的边
   像狗啃、羽化过的边上挂着背景色。这个对话框就是拿来收尾的——左边一块预览、
   右边六根滑杆，拖一下立刻重算，满意了点应用。""",
        body="""  <div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>六根滑杆</h3><span class="pill">和 PS 同名同向</span></div>
      <div class="table-wrap"><table class="op-table">
        <thead><tr><th>滑杆</th><th>做什么</th><th>什么时候拉</th></tr></thead>
        <tbody>
          <tr><td><b>边缘检测半径</b></td>
              <td>沿法线在 ±N 像素里找画面中真实的边缘，把蒙版剖面推过去，最大 25。
                  「智能半径」勾上时，只有找到明显更强的边缘（1.35×）才动</td>
              <td>AI 抠的边糊出去一两像素、旁边正好有强边（头发对背景、衣领对皮肤）。
                  虚化背景、长毛那种糊出去十几像素的，要拉到 20 以上</td></tr>
          <tr><td><b>平滑</b></td>
              <td>盒式模糊一遍。锯齿、毛刺、零星飞点被摊平</td>
              <td>魔棒 / 快速选择出来的边像狗啃</td></tr>
          <tr><td><b>羽化</b></td>
              <td>三次盒式逼近高斯，软化过渡</td>
              <td>要贴到另一张图上，硬边会看出「剪纸」</td></tr>
          <tr><td><b>对比度</b></td>
              <td>把软边往 0 和 255 推（S 曲线，斜率最高 5×）。<b>头发别用它</b>：
                  c=30 时斜率 2.2，alpha &lt; 70 的像素直接压成 0，而飞发丝正好落在 20~90</td>
              <td>羽化过头、边缘一圈雾；或者 AI 的 alpha 太软</td></tr>
          <tr><td><b>移动边缘</b></td>
              <td>中间调按幂函数抬/压：正值外扩、负值内缩，0 和 255 不动（软边会略变宽）</td>
              <td>整体差半像素（白边、吃掉一圈轮廓）</td></tr>
          <tr><td><b>去色边</b></td>
              <td>半透明像素的颜色沿 alpha 梯度往里取「实心前景色」替换</td>
              <td>抠到浅底上有白边，抠到绿幕上有绿边</td></tr>
        </tbody>
      </table></div>
      <p>顺序是 <b>吸附 → 平滑 → 羽化 → 对比度 → 移动边缘</b>。羽化放在对比度
         之前，是为了让对比度还能把软边重新压硬；反过来做，羽化永远压在上面，
         那根滑杆就白给了。</p>
      <p>右边最上面多了一行<b>预设</b>：选「头发 / 毛发」把对比度和吸附归零、
         平滑羽化各半格；选「硬边（产品）」打开吸附 4 + 对比度 35。动一下滑杆
         就自动退回「自定义」，不会假装还站在预设上。</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>输出四种</h3></div>
      <p><b>图层蒙版</b>：挂在当前图层上，非破坏，随时能改。<br>
         <b>透明新图层</b>：复制一层、把蒙版烤进 alpha，去色边只在这条输出上生效
         （另外三种不碰像素）。<br>
         <b>选区</b>：只换选区，什么都不动。<br>
         <b>通道 + 选区</b>：存成「Refined Mask」通道，选区也留着。</p>
      <p>通道那条就是<b>画笔的入口</b>：PS 里那支「选择并遮住」的画笔，在这里
         换成——在通道上用黑白画笔涂（白加、黑减），再双击通道载入成选区。
         美术上的事交给 GIMP 自己的画笔，比插件里再搓一支靠谱。</p>
    </div>
  </div>

  <div class="dl primary-dl">
    <div class="dl-head"><h3>五种看片方式</h3><span class="pill">含 PS 的 On Layers</span></div>
    <p>棋盘格 / 白 / 黑 / 红蒙版，再加一个<b>「叠到图层上」</b>——就是 PS 的
       On Layers：把本层按蒙版抠出来，叠到它下面那些图层的合成上，看到的就是点
       「确定」之后的样子。抠图结果要贴回原背景时，前四种只能看「边干不干净」，
       这一种能看「合不合得上」。</p>
    <p>下面没东西时（本层在最底下、下层全隐藏、或者本层在图层组里）它会老实退回
       棋盘格，并在状态行写一句 <code>nothing below</code>，不会画一片黑。</p>
    <p>实现上没有投影 API 可用：GIMP 3.2 的 Python 绑定里没有
       <code>Image.get_projection()</code>，PDB 里也没有
       <code>gimp-image-get-projection</code>（<code>procedure_exists</code>
       返回 False）。所以走的是<b>复制整张图 → 在副本里把本层藏起来 →
       <code>merge_visible_layers</code></b>。必须复制：合并会吃掉图层，在原图上
       做等于毁掉用户的分层；也不能在原图上临时改可见性——那样撤销栈里会多一条
       「把图层藏起来了」，用户点完确定按一次撤销，撤掉的不是精修。复制很贵，
       所以只算一次，按预览尺寸缓存；跨屏改分辨率时才作废。</p>
    <p>图层有偏移时（贴进来的素材层），下层要从画布的对应位置开始裁，否则预览里
       的背景会整块错开——注意 <code>set_offsets()</code> 只挪图层在画布上的位置、
       不动像素，所以只能改读取的矩形。</p>
  </div>

  <div class="dl primary-dl">
    <div class="dl-head"><h3>实测</h3><span class="pill">768×1024 / RMBG 结果</span></div>
    <p>同一条链路在两个目标上要的参数是相反的，所以预设才有意义。拿
       1024×1536 的爆炸卷发（RMBG-2.0 抠回）跑，统计 alpha &lt; 128 的「发丝质量」：</p>
    <div class="table-wrap"><table class="op-table">
      <thead><tr><th>参数</th><th>发丝质量</th><th>说明</th></tr></thead>
      <tbody>
        <tr><td>原蒙版</td><td>100%</td><td>2.74% 的像素是半透明发丝</td></tr>
        <tr><td>对比度 10（出厂默认）</td><td><b>68%</b></td><td>已经吃掉三分之一</td></tr>
        <tr><td>对比度 30</td><td><b>42%</b></td><td>飞丝大面积消失</td></tr>
        <tr><td>对比度 60</td><td><b>26%</b></td><td>只剩发团，飞丝全无</td></tr>
        <tr><td>移动边缘 −20</td><td>97%</td><td>幂函数曲线温和，只暗一点</td></tr>
        <tr><td><b>头发预设</b>（对比度 0 / 吸附 0）</td><td><b>100%</b></td><td>只压掉台阶感，发丝一根不少</td></tr>
      </tbody>
    </table></div>
    <p>硬边那条路正好相反：半径 2 / 平滑 1 / 羽化 1 / 对比度 35 / 去色边 60，
       768×1024 跑完六项 <b>1.03 秒</b>，半透明像素从 40 万降到 1.3 万，边缘的
       浅色雾收干净，23416 个边缘像素换了颜色——<b>同一组数字放在头发上就是灾难</b>，
       那 40 万变 1.3 万正是「飞丝被抹掉」的意思。</p>
    <p>预览那一侧是 600 长边，拖滑杆到重画通常 <b>200 毫秒</b>上下。</p>
    <p>工作尺寸默认 1600 长边。这条链是<b>纯 Python</b>（盒式模糊走前缀和，不吃
       numpy），1600×1067 跑一遍约 1~2 秒，再大就要等了。0 表示按原分辨率算，
       2400 万像素大概 10 秒起步。</p>
  </div>

  <div class="dl-grid">
    <div class="dl">
      <div class="dl-head"><h3>和 PS 差在哪</h3></div>
      <p><b>有：</b>六根滑杆、实时预览、五种看片方式（棋盘格 / 白 / 黑 / 红蒙版 /
         叠到图层上）、「原图」对比（等价于 PS 里按住 <code>\</code>）、四种输出。
         <b>没有：</b>画布上的那支减画笔、以及 PS 那种「按图重建 matte」的边缘检测。</p>
      <p>预览是<b>分段缓存</b>的：<code>refine_mask</code> 拆成吸附 / 平滑 / 羽化 /
         曲线四段，拖对比度只重算曲线（0.2 ms），拖羽化只重算羽化和曲线（520 长边
         167 ms），改半径才从头算。缓存键里放的是上游的 bytes 本身而不是
         <code>id()</code>——bytes 回收后 id 会复用，撞上就拿到错的中间结果，而且
         只在特定拖动顺序下复现。</p>
      <p>边缘检测这里是<b>沿法线平移剖面</b>：每个半透明像素在 ±半径内找最强边缘，
         明显更强就把蒙版挪过去（双线性重采样）。结果一样是把糊出去的边收回来，
         但它不会像 PS 那样重新解一遍前景色和不透明度。</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>三个不下心就翻车的细节</h3></div>
      <p><b>通道读出来是线性的。</b>选区存成通道后，用 <code>"Y u8"</code> 读到的
         是线性亮度，而选区值和图层 alpha 是 sRGB 编码的（实测：通道写 128，
         选区读回 188）。不转这一下，精修完中间调整体下压，50% 等值线跟着漂。</p>
      <p><b>预览和应用必须是同一套代码。</b>两边都调同一个 <code>refine_mask</code>，
         只有分辨率不同。各写一套实现，早晚会漂成「预览好看、确定后不一样」。</p>
      <p><b>吸附要把位移沿法线传播到 ±半径。</b>只改半透明带的话，剖面搬过去没有
         地方接住，边界会塌成一道硬跳变。</p>
    </div>
  </div>""",
    ),
    dict(
        key='bg-eraser',
        slug='bg-eraser',
        title='背景橡皮擦',
        tag=('蒙版', 't-mask'),
        count='按颜色擦背景',
        menu='SuperMrWang → Mask → 背景橡皮擦…',
        menus=['SuperMrWang → Mask → 背景橡皮擦…'],
        pdb='lb-plugin-bg-eraser(image, drawables, tolerance, softness, protect,\n'
            '    contiguous, sample, output, work-size)',
        lede="""纯色背景（影棚白底、证件照、绿幕、商品图）想一键擦掉，主体留下。
   和 PS 的背景橡皮擦同一套算法，但**没有那支笔**——GIMP 3.2 的 Python 绑定里
   没有任何工具注册 API，所以只能整层算一次，换来的好处是「哪片算背景」由全局
   连通性判断，而不是笔尖附近。""",
        body="""  <div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>五个参数</h3><span class="pill">对应 PS 的取样/容差/限制</span></div>
      <div class="table-wrap"><table class="op-table">
        <thead><tr><th>参数</th><th>默认</th><th>什么时候动它</th></tr></thead>
        <tbody>
          <tr><td><b>取样</b></td><td>自动</td>
              <td>背景不是纯色 → 换成「前景色」，用吸管点一下要擦掉的那种颜色</td></tr>
          <tr><td><b>容差</b></td><td>22</td>
              <td>刻度就是「每通道差几级」：22 表示差 22 级以内都算背景。擦不干净往上加，
                  主体被啃往下降</td></tr>
          <tr><td><b>软边</b></td><td>8</td>
              <td>容差之上再留多宽的颜色过渡带。<b>不是羽化</b>：主体轮廓不动，动的只是
                  「有多像背景」</td></tr>
          <tr><td><b>只擦连到边框的</b></td><td>开</td>
              <td>关掉就变成「整张图里所有同色像素都擦」——主体内部有同色块时会穿孔</td></tr>
          <tr><td><b>保护前景色</b></td><td>0</td>
              <td>离前景色足够近的像素强制保留。容差必须拉很大时才需要它兜底</td></tr>
        </tbody>
      </table></div>
      <p>输出三档：<b>擦掉像素</b>（写 alpha）、<b>图层蒙版</b>（非破坏，随时改）、
         <b>只做选区</b>（选中的是<b>主体</b>，反选就是背景）。</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>为什么没有笔</h3></div>
      <p>PS 那支笔的价值在「局部判断」：笔尖扫到哪里，就在附近取样。GIMP 的插件
         体系里没有这个东西——<code>dir(Gimp)</code> 里连一个 <code>register_*</code>
         都没有，和画笔相关的全是 <code>context_get_brush_size</code> 这类属性读写。</p>
      <p>换掉笔之后反而多了一个 PS 没有的能力：<b>只擦与画布边框连通的那一片</b>。
         这是全局判断，所以白衬衫上的白扣子、眼睛里的高光——只要不连到边框，
         一颗都不会被擦穿。PS 的连续取样是笔尖附近的局部判断，反而更容易出事。</p>
    </div>
  </div>

  <div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>软边不是羽化</h3><span class="pill">这是最容易搞混的一处</span></div>
      <p>羽化是按<b>像素</b>把边界糊开，主体轮廓跟着糊，一圈半透明灰边；这里的软边
         是按<b>颜色差</b>给渐变——差得越少越透明。所以背景和主体颜色接近的地方会自然
         过渡，主体本身不动。</p>
      <p>连通判据用的是「容差 + 软边」的外沿，不是只判容差以内。只判容差的话，
         渐变带会被硬切成台阶，主体边上反而留一圈擦不掉的灰边。</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>实测</h3><span class="pill">1600×1067</span></div>
      <p>装了 numpy（<code>tools/install_gimp_numpy.py</code>）：整条链路
         <b>0.08 秒</b>，24 MP 约 1 秒，所以工作尺寸默认就是原分辨率。
         没装 numpy 走纯 Python：同样尺寸 <b>0.84 秒</b>，工作尺寸自动压到 1600。</p>
      <p>擦像素不自己乘 alpha，而是把「擦哪里」做成软选区再调
         <code>gimp-drawable-edit-clear</code>——它对软选区做的就是
         <code>alpha *= (1 - sel)</code>，C 速度，而且和图层原有透明度自动复合。</p>
    </div>
  </div>""",
    ),
    dict(
        key='warp',
        slug='warp',
        title='木偶变形（UI）',
        tag=('变形', 't-distort'),
        count='钉子在画布上拖',
        menu='SuperMrWang → Distort → 木偶变形（网格变形，UI）…',
        menus=['SuperMrWang → Distort → 木偶变形（网格变形，UI）…'],
        pdb='lb-plugin-puppet-warp(image, drawables, pins, mode, radius, output)',
        lede="""姿势差一点、胳膊短一截、杯子被拍歪了——这些都不该开液化一格一格推。
   在图层上点几个钉子，拖住钉子把内容拽过去，钉子之间平滑地跟着走，
   离钉子远的地方一个字节都不动。""",
        body="""  <div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>怎么用</h3><span class="pill">点、拖、右键</span></div>
      <p>选图层 → 菜单 → 图片上<b>点一下就是一根钉子</b>（按住可以直接拖）；
         <b>拖钉子</b>画面跟着动；<b>右键点钉子</b>删掉它，或者选中后按 Delete。
         钉子拖过的范围由「影响半径」决定，圈外是严格的恒等——连一个字节都不重采样。</p>
      <p>三档解算：<b>刚性（MLS 相似）</b>只允许旋转 + 等比缩放，方角还是方的，
         纯摆位最好看；<b>自由（MLS 仿射）</b>再放开剪切和拉伸，适合把东西拉长；
         <b>ARAP</b> 在网格上解「尽可能刚性」，<b>大角度弯折时局部不会被压扁</b>，
         最接近 PS 的手感。</p>
      <p>ARAP 那一档要 numpy（见「GIMP 自带的 Python 与 numpy」），没装就不出现在
         下拉里；它也不用影响半径（靠弱锚定收口），选它时滑杆自动变灰。</p>
      <p>输出三档，第一档是 <b>非破坏滤镜</b>（对话框默认）：钉子和参数以
         <code>lb:puppet-warp</code> 的形式挂在图层滤镜栈上，<b>像素一个字节都不动</b>，
         之后随时能在图层属性里改参数、临时关掉或删掉；再跑一次对话框会从滤镜里
         把钉子读回来接着拖。另外两档是 <b>覆盖当前图层</b>、<b>复制到新图层</b>
         （把结果烤进像素）。</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>非交互也能跑</h3></div>
      <p>钉子是过程参数 <code>pins</code>，格式
         <code>sx,sy,dx,dy; sx,sy,dx,dy</code>（原位 → 拖到的地方，图层像素坐标），
         分号和换行都认，写两个数就表示没拖。对话框点应用时也是把钉子写成这个
         字符串再跑一遍，所以脚本能完整复现一次手动变形：</p>
      <p><code>lb-plugin-puppet-warp 图层 pins="100,200,140,200; 300,400,300,430"
         mode=rigid radius=30</code></p>
    </div>
  </div>

  <div class="dl primary-dl">
    <div class="dl-head"><h3>它是怎么算的</h3><span class="pill">MLS + ARAP 双路</span></div>
    <p>前两档是 <b>MLS</b>（移动最小二乘）：每个像素按到各钉子的距离加权，解一个
       最小二乘仿射，让「钉子原位」尽量对到「钉子现在的位置」。钉子上严格插值，
       场是光滑的。第三档是 <b>ARAP</b>：在 48×37 的网格上解
       Σ｜(xᵢ-xⱼ) - Rᵢ(vᵢ-vⱼ)｜²，局部步骤求每个顶点的最优旋转、全局步骤解
       Laplacian 系统，交替到收敛。</p>
    <p>五件事必须做对，否则画面会悄悄坏掉：</p>
    <p><b>① MLS 是全局的，要自己收口。</b>用 1/d² 权重时远处解出来的仍是一个像样的
       仿射，整张图会跟着轻微旋转（实测四角漂 0.7 px）。所以每个像素再乘一个
       到最近钉子的 smoothstep 窗口，圈外严格恒等。</p>
    <p><b>② 只在栅格上解，不是每个像素。</b>768×1024 逐像素解 8 个钉子要十几秒；
       改成在长边 140 个节点的栅格上解、重采样时对偏移量做双线性，误差 &lt; 0.02 px。</p>
    <p><b>③ 整行跳过的判据是「严格为 0」，不是「小于 0.5 px」。</b>节点间距 7 px，
       用 0.5 px 当阈值，节点之间那些 0.504 px 的位移会整行漏掉——纯 Python 里
       看不出来，和逐像素判断的 numpy 路径一比就差 2 万多个像素。</p>
    <p><b>④ ARAP 的钉子必须是硬约束。</b>把约束以「大权重」加进 Laplacian 看着更简单，
       但钉子合力不为零、L 的零空间又是常数向量，系统会把整张网格抬成均匀平移
       ——实测整幅画面平移到钉子位移，一个顶点都不形变。</p>
    <p><b>⑤ ARAP 只看边长，所以要加弱锚定。</b>「整张网格刚体转过去」是零能量解，
       只有一个钉子时整个画面会跟着旋转（实测中位位移 44 px）。加 0.06 的弱弹簧
       把远处按住；远处不动时弹簧不受力，不干扰形变。</p>
  </div>

  <div class="dl-grid">
    <div class="dl">
      <div class="dl-head"><h3>实测</h3></div>
      <p>768×1024 图层、两个钉子、影响半径 25%：全分辨率变形 <b>0.15 秒</b>（含读写
         缓冲区，装了 numpy）。预览以前缩在 520 长边、<b>58 毫秒</b>一张（numpy 重采样），
         现在<b>直接调 C</b>，尺寸也放开到屏幕能给的：1600×1200 的图给 1064×798，
         一帧 <b>6～10 毫秒</b>，拖钉子完全跟手。</p>
      <p>1600×2400 的图局部拖一处 <b>0.7 秒</b>，影响半径拉满的全图重采样 <b>1.2 秒</b>
         （纯 Python 兜底分别是 2.4 / 6.2 秒）。ARAP 的网格分解只做一次（24 ms），
         拖钉子时每帧约 20 ms。</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>和 PS 差在哪</h3></div>
      <p><b>有：</b>钉子上拖、刚性/自由/ARAP 三档、影响半径、网格叠加、右键删钉子、
         实时预览、非交互的钉子参数。<b>没有：</b>PS 的「深度」（钉子前后层级）、
         以及按 Alt 旋转整根钉子的那套手柄——要大角度旋转请直接转图层。</p>
      <p>图层组、文字层、矢量层会被明确拦下来（它们没有可变的像素），
         报错里直接说要先栅格化，而不是丢一串 GIMP 内部错误。</p>
    </div>
  </div>""",
    ),
    dict(
        key='mesh-warp',
        slug='mesh-warp',
        title='自由变形（UI）',
        tag=('变形', 't-distort'),
        count='网格 + 把手',
        menu='SuperMrWang → Distort → 自由变形（网格 + 把手，UI）…',
        menus=['SuperMrWang → Distort → 自由变形（网格 + 把手，UI）…'],
        pdb='lb-plugin-mesh-warp(image, drawables, mesh, output)',
        lede="""木偶变形是「拖内容」，这一支是「给内容套一张自由曲面」：图层上盖一张
   网格，拖交点改形状；选中交点会露出两个把手，拖把手能把网格线弯成曲线——
   鼓包、收腰、翻边这些直线格子做不到的形状，就靠这一步。""",
        body="""  <div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>怎么用</h3><span class="pill">拖点、再拖把手</span></div>
      <p>选图层 → 菜单 → 直接<b>拖网格交点</b>就是变了形。<b>鼠标划过哪个交点，
         它的四个把手圆点就亮出来</b>，不用先点一下选中；圆点就是把手，按住拖，
         网格线弯成曲线——「拐弯」靠的就是这一步。</p>
      <p><b>把手很小不好点？按住 Shift 拖交点。</b>位置不动，直接把两个把手
         往拖动方向掰：横拖弯竖着的线，竖拖弯横着的线。这是「只想拐弯、不想
         挪位置」时最顺的一条路。</p>
      <p><b>拖到边界会停住。</b>网格一旦自交，映射就不再一一对应，画面会先起褶子、
         再大一点整片花掉（白区里散着断线）。所以拖动时实时检查格子有没有翻过去：
         要翻就把这一步收回到不翻的位置，手感是「顶住了」，而不是「突然糊了」。
         把手弯到 90° 都不算翻，正常拐弯不会被拦。</p>
      <p><b>右键点交点</b>把那个点复位，选中后按 Delete 也行；右边有「重置选中」
         和「全部重置」。<b>网格密度</b>是<b>两个数字框：「横 × 竖」</b>，各 1～12 格，
         <b>横竖分开设</b>——做横向的带子就 8×2、做竖高的瓶子就 2×8，不必再迁就
         正方形。PS 默认那档是 3×3；只是想局部多几根线，就 <b>Alt+点击</b>加(
         见下），那才是无损的。</p>
      <p>虚线是原位网格，实线蓝的是变形后的网格，两者差多少一眼能看出来。</p>
      <p>输出三档，第一档是 <b>非破坏滤镜</b>（对话框默认）：网格挂在
         <code>lb:mesh-warp</code> 这条滤镜上，<b>像素一个字节都不动</b>，随时能改参数
         或关掉，重跑对话框会从滤镜里把网格读回来接着拖。另外两档是
         <b>覆盖当前图层</b>、<b>复制到新图层</b>（把结果烤进像素）。</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>非交互也能跑</h3></div>
      <p>网格是过程参数 <code>mesh</code>：第一段是格数，后面按行优先每个交点
         六个（或七个）数——
         <code>x,y,ux,uy,vx,vy,auto</code>，前两个是交点位置，中间四个是两个
         把手向量，最后一个 1/0 表示把手自动还是已手拖。写两个数就只给位置，
         其余按恒等网格补齐：</p>
      <p><code>lb-plugin-mesh-warp 图层 mesh="3,3; 100,200; 150,180" output=replace</code></p>
      <p>对话框点应用时就是把网格写成这个字符串再跑一遍，所以脚本能完整复现。</p>
    </div>
  </div>

  <div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>自己加分割线</h3><span class="pill">Alt + 点击</span></div>
      <p>拖点不够用的时候，<b>按住 Alt 在画面上点一下</b>，就在点到的位置多一条网格线——
         方向跟着离得最近的那条线（竖向的线更近就加竖线）。下拉里的档位会变成
         <b>custom</b>，因为格数不再是正方形了。上限 12 条。</p>
      <p>这跟 PS 的 Alt+拖网格线是同一件事：<b>局部加密</b>。左边第 1 列可以只切成两半，
         右边第 3 格还是整块——不是整张网格一起变密。</p>
      <p>加过线的网格写回 <code>mesh</code> 参数时会多两段
         <code>u:0,1.33,1.83,2.67,4</code> 和 <code>v:…</code>，记的是每条线在参数空间
         里的位置。老串没有这两段，读回来就是等分。</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>加一条线要付什么代价</h3></div>
      <p>格界不再等距，但<b>参数空间仍线性对应原图</b>，所以「哪个像素来自哪儿」一个字
         没变，变的只是插值。新线的交点和切向都从原曲面上取，于是画面几乎不动：温和
         变形（±10 px）实测曲面偏差 <b>0.6 px</b>、整张偏移场逐节点差 <b>0.4 px</b>。</p>
      <p>大幅变形下它会变成一次<b>重拟合</b>（±60 px 时 2–5 px）。因为我们每个角只存
         「位置 + 两个切向」，面片中间四个控制点的 twist 是靠四角位置估的，细分之后两侧
         的 twist 对不上。PS 存的是整张控制点网，它的细分是精确的——这是表示上的差距，
         不是算错。</p>
    </div>
  </div>

  <div class="dl-grid">
    <div class="dl">
      <div class="dl-head"><h3>加线时三处最容易错</h3></div>
      <p><b>① 参数范围必须跟着列数走。</b>源坐标按 <code>u/cols</code> 铺，加一列就得把
         整条轴按 (cols+1)/cols 缩放，漏了整张图平移一次。</p>
      <p><b>② 切向要除以这个缩放系数。</b>切向是「每参数单位」的导数，参数变短，同一个
         像素跨度对应的导数就跟着变小。</p>
      <p><b>③ 把手圆点按格宽换算。</b>格宽不等时把手画在「节点 ± 切向×格宽/3」；顺手写成
         「± 切向/3」的话，窄格的把手会戳到隔壁格外面，拖起来还差一档。</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>实测</h3></div>
      <p>插线本身是 O(节点数)，一瞬间的事；预览由 C 直接渲染，一帧 40 毫秒上下，
         多一条线只多几片，手感不变。预览尺寸按屏幕可用区算——1600×1200 的图给
         1064×798，是以前 480 长边的两倍多，网格节点和把手才点得准。</p>
      <p>回归里盯的是「插线前后画面不动」：恒等网格插完线必须仍判为恒等（一个像素都不
         重采样）、新线的交点必须落在原曲面上（实测 0.00e+00 px）、两张偏移场逐节点差
         &lt; 0.5 px。</p>
    </div>
  </div>

  <div class="dl primary-dl">
    <div class="dl-head"><h3>它是怎么算的</h3><span class="pill">FFD + 双三次 Bezier 面片</span></div>
    <p>标准做法叫 <b>FFD</b>（自由变形）：一格 = 一张 <b>4×4 控制点的双三次
       Bezier 曲面片</b>，把参数 (u,v) 映到图像坐标。角点是交点本身，边上 8 个
       点是「交点 ± 切向/3」——那把手的三个单位正好对应一个控制点，这也是
       PS 里把手为什么画在离交点那么远的地方。</p>
    <p>变形是反着做的：对每个目标像素 p，用 <b>Newton</b> 解 P(u,v) = p，
       拿到参数 (u,v) 之后，<b>源坐标取原位格上的位置</b>，再交给重采样。
       现场栅格（长边 140 个节点）算完后与木偶变形共用同一套
       <code>warp_rgba</code>，所以两条变形路线在像素层面是同一段代码。</p>
  </div>

  <div class="dl-grid">
    <div class="dl">
      <div class="dl-head"><h3>五个不下心就翻车的细节</h3></div>
      <p><b>① 源坐标是 uv 在原位格上的位置，不是曲面上的位置。</b>曲面只回答
         「这个像素该落在哪个 uv」，源图是按原尺寸铺开的。弄反了画面会整体
         平移一次，看着像「没对齐」，很难往算法上想。</p>
      <p><b>② 面片中间四个控制点要加 twist 项。</b>只写「± 切向/3」的话，恒等
         网格解出来每格中心也是偏的——曲面就不再是平面了。补
         (P11-P10-P01+P00)/9 之后，恒等网格的场精确为 0。</p>
      <p><b>③ 把手必须自动限幅。</b>拖走中间交点 80 px，右边那格只剩 26 px 的弦
         却还带着 66 px 的切向，控制多边形来回折、格子自交，反解出两个分支，
         画面撕一道。所以拖节点时按邻居重算切向，并限到相邻弦长以内。</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>还有两个</h3></div>
      <p><b>④ Newton 要限步。</b>曲面在交点附近被压扁时局部导数很小，一步能跨
         掉一整格，落到隔壁导数大的地方再跳回来——实测在格界上无限来回震，
         最后交出一个差 12 px 的解。单步限到 0.75 格就好了。</p>
      <p><b>⑤ 换网格密度是「重新拟合」，不是无损。</b>变密几乎看不出来
         （3→6 格误差 1.6 px），变稀（5→2）形状会明显不一样——一张 2×2 网格
         本来就只有一格，装不下复杂曲面。建议先定密度再拖。</p>
      <p>把手是<b>对称</b>的：一个交点的切向被左右两格共用，所以跨格 C1 连续。
        想要尖角目前做不到（PS 的把手也是成对拖的）。</p>
    </div>
  </div>

  <div class="dl-grid">
    <div class="dl">
      <div class="dl-head"><h3>实测</h3></div>
      <p>768×1024 图层、拖一个交点 + 弯一处把手：<b>0.41 秒</b>（含读写缓冲区）。
         1600×2400 全流程 <b>1.3 秒</b>（解场 150 ms、重采样 1.16 s）。</p>
      <p>网格变形是<b>全局</b>的：只要动了一处，整幅画面都要重采样，所以预览尺寸
         直接决定一帧多贵。以前预览挤在 <b>480 长边</b>——不是因为够用，是因为
         Python/numpy 那条路一帧要 <b>84～97 毫秒</b>，再大就拖不动；对话框里于是只有
         巴掌大一块，节点挤成一团、把手圆点几乎点不中。现在
         <b>直接调算子里的 C</b>（ctypes 把像素指针传给 <code>mw_render_rgba_u8</code>），
         同一张 480×360 只要 <b>9 毫秒</b>，尺寸就交给 <code>preview_geom</code> 按屏幕
         可用区算：1600×1200 给到 <b>1064×798</b>，一帧 43 毫秒，拖动仍然跟手。</p>
      <p>为什么能快这么多、又不会出现「预览和结果不一样」：预览和烘焙调的是
         <b>同一个</b> <code>mw_field_for</code> + <code>mw_sample</code>，只是尺寸不同。
         实测同一张图两边逐像素差<b>中位 0、最大 1 级</b>（16 位输出取整那一下）。
         拿不到 .dll（别的机器、老版本算子）时自动退回 numpy 那条路，状态行末尾会
         从 <code>(C)</code> 变成 <code>(py)</code>，一眼就能看出走的哪条。</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>和 PS 差在哪</h3></div>
      <p><b>有：</b>网格交点 + 贝塞尔把手、横竖分开的 1～12 格密度、Alt+点击自己加分割线、
         原位网格虚线对照、实时预览、脚本参数。<b>没有：</b>PS 的「变形预设」
         （弧形 / 旗帜 / 鱼眼那排），也没有「拆分 / 合并格子」（加线是重新拟合，
         不是保留原控制点的精确细分），以及木偶变形那边的「深度」层级。</p>
      <p>参照物：<b>Krita 的变形工具</b>（Warp）用的是同一类双三次曲面网格，
         <b>GIMP 自己的 Warp Transform</b> 是「推/拉」画笔式的，都值得对照着看。
         PhotoShop 的网格也是这个路子，所以手感能对上。</p>
    </div>
  </div>""",
    ),
    dict(
        key='clarity-dehaze',
        slug='clarity-dehaze',
        title='清晰度 / 去朦胧（UI）',
        tag=('影调', 't-tone'),
        count='两个滑块一个算子',
        menu='SuperMrWang → Color → 清晰度 / 去朦胧（UI）…',
        menus=['SuperMrWang → Color → 清晰度 / 去朦胧（UI）…',
               '图层右键 → SuperMrWang → Color → 清晰度 / 去朦胧（UI）…'],
        pdb='lb-plugin-clarity-dehaze(image, drawables, settings, output)',
        lede="""Camera Raw「基本」面板上最常拖的两个滑块：<b>清晰度</b>（中频局部
   对比，不是锐化）与<b>去朦胧</b>（暗通道先验反解大气散射）。两组参数落在
   同一个算子里，先去雾再清晰度，一次算出。""",
        body="""  <div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>清晰度不是锐化</h3><span class="pill">中频，几十像素</span></div>
      <p>锐化（USM）动的是<b>高频</b>：像素级的边缘，效果是「更脆」，噪点也跟着脆。
         清晰度动的是<b>中频</b>：几十像素尺度上的明暗过渡——树叶的层次、云里的
         体积、皮肤上的大结构。所以它能把一张「平」的照片打开，却不放大噪点。</p>
      <p>做法是把亮度减去一个大半径低通，得到中频层 <code>d = Y − low</code>，
         再按比例加回去：<code>gain = 1 + 强度 · w · d′ / max(low, 0.08)</code>。</p>
      <p>两个细节决定了它「像 PS」而不是「像 USM」：
         <b>①</b> 增益是<b>相对</b>量（除以 low），暗部不会因为 low 很小被放大成噪点，
         亮部也不会一推就溢出。
         <b>②</b> 中频层先过一道 <code>h·tanh(d/h)</code>：幅度远大于 h 的地方
         （硬边缘两侧的过冲）被压到 ±h，边缘不会长出亮边 / 黑边；幅度在 h 以内的
         纹理几乎原样通过。这个 h 就是滑杆上的「边缘保护」。</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>中间调权重</h3><span class="pill">护住黑白两端</span></div>
      <p>增益还乘一个 <code>w = 1 − |2Y − 1|²</code>：中间调满权，越接近纯黑纯白
         越不增强。这不是保守，是必要的——暗部本来就没多少可分配的空间，硬推就是
         噪点；亮部硬推就是死白。</p>
      <p>半径默认 40 px，这是「中频」的边界：再小会滑向锐化（纹理变脆），再大会滑向
         全局对比（等于拉曲线）。1920 宽的照片上 40 px 大约相当于画面宽度的 2%。</p>
      <p>强度为负时可以当「去清晰度」用：柔化中频但保留细节，比高斯模糊体面得多，
         适合人像的皮肤。</p>
    </div>
  </div>

  <div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>去朦胧：雾是一道方程</h3><span class="pill">I = J·t + A(1−t)</span></div>
      <p>远处的山发灰，是空气把大气光 <code>A</code> 按比例混进了景物 <code>J</code>：
         透射率 <code>t</code> 越远越小。He、Sun &amp; Tang 2009 的暗通道先验给了
         一个便宜的反解：</p>
      <p><b>①</b> 暗通道 <code>dark(p) = min over window(min(R,G,B))</code>；
         <b>②</b> 大气光 <code>A</code> 取暗通道最亮的 0.1% 像素的原图均值；
         <b>③</b> <code>t = 1 − ω·dark/lum(A)</code>，夹在 <code>[0.12, 1]</code>；
         <b>④</b> <code>J = (I − A)/t + A</code>。</p>
      <p><code>ω</code> 就是滑杆上的<b>保留雾量</b>，默认 0.95：全解（1.0）看着假，
         留一点空气感反而像照片。窗口默认 15 px，要<b>比雾里最亮的物体大</b>，
         否则透射率会跟着物体轮廓走，而不是跟着远近走——那种图去完雾像贴了一层灰
         补丁。</p>
      <p><code>t</code> 的下限 0.12 是硬约束：再低，1/t 的放大倍数会把噪声乘成十几倍，
         暗部直接变彩色斑块。</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>什么时候不管用</h3></div>
      <p><b>暗通道先验假设「无雾画面里总有一个通道很暗」</b>。天空占满画面、或者
         大面积白色主体（雪、白墙）时这个假设不成立，<code>A</code> 会被估到主体上，
         去完雾天空发灰、白墙出暗角状色块。这时候把强度降到 30 以下，或者干脆
         只用清晰度。</p>
      <p>彩色雾（沙尘暴的黄、水雾的青）也不适用：先验假设雾是灰的。PS 的 Dehaze
         同样会偏色，只是它有额外一层色温补偿。</p>
      <p>负强度等于<b>加雾</b>，偶尔有用：给前景补一点空气透视做纵深。</p>
      <p><b>饱和补偿</b>：去雾会按 1/t 提亮，颜色被拉向大气光的灰白，所以默认
         建议给 10–20 的补偿；它只围绕亮度放大色度，色相不动。</p>
    </div>
  </div>

  <div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>两个坑，都在代码里</h3><span class="pill">预览与成品</span></div>
      <p><b>① 半径要按预览缩放比缩回去。</b>半径是像素单位，预览缩到 560 长边之后，
         40 px 的低通相当于原图的 160 px，预览看起来会比成品糊得多，滑杆就没法调。
         所以两个半径都乘「预览宽 / 原宽」，并不小于 2。</p>
      <p><b>② 去雾之后必须重算亮度。</b>清晰度用的是亮度 Y，而去雾改过 RGB。
         如果沿用去雾前的 Y，低频层和新像素对不上，暗部会出现一圈奇怪的晕。
         算子里 dehaze 在前、clarity 在后各自算一遍 Y，就是这个原因。</p>
      <p><b>③ 大气光要看整幅。</b>所以这个算子把整个输入都标成「必需」
         （<code>get_required_for_output</code> 返回全图），否则预览和导出会
         用两个不同的 A，观感会跳一下。</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>实测</h3><span class="pill">1600×2400</span></div>
      <p>清晰度 <b>2.03 s</b>、去朦胧 <b>1.21 s</b>、两个都开 <b>3.59 s</b>。
         两项都为 0 时走真正的恒等快路径（<code>gegl_buffer_copy</code>），
         0.20 s 里几乎全是图层复制的开销。</p>
      <p>清晰度的成本主要是三遍盒式模糊（近似高斯，六个方向 pass）；去朦胧是
         单调队列求窗口最小值 + 暗通道直方图，都是 O(N)，窗口再大也不变慢。
         预览 560 长边上一次 60–90 ms，拖滑杆跟得上手。</p>
      <p class="muted small">回归 <code>check_clarity_dehaze_gimp.py</code> 24 项：
         恒等逐字节、纯色不动、条纹对比升降、硬边相对过冲有界、保护越强过冲越小、
         中间调增益大于暗部、合成雾图反解（MAE 40 → 14）、纯雾不爆、负强度加雾、
         饱和补偿、极端参数、性能。</p>
    </div>
  </div>

  <div class="dl primary-dl">
    <div class="dl-head"><h3>脚本怎么调</h3><span class="pill">settings = 一份 JSON</span></div>
    <p>键名与算子属性同名（连字符写法）：</p>
    <p><code>lb-plugin-clarity-dehaze 图层 settings="{\\"clarity\\": 40, \\"dehaze\\": 35,
       \\"dehaze-saturation\\": 15}" output=replace</code></p>
    <p>全部键：<code>clarity</code>、<code>clarity-radius</code>、
       <code>clarity-protect</code>、<code>dehaze</code>、<code>dehaze-radius</code>、
       <code>dehaze-keep</code>、<code>dehaze-saturation</code>。
       <code>output</code> 三档：<code>filter</code> / <code>replace</code> /
       <code>new</code>。</p>
    <p><b>没有做的：</b>局部去雾（用深度图或亮度分区只处理天空）、多尺度清晰度
       （当前是单一半径）、以及 PS 那种「自动」按钮。前两个都是加参数的问题，
       第三个是估参数的问题。</p>
  </div>""",
    ),

    dict(
        key='sky-replace',
        slug='sky-replace',
        title='一键换天',
        tag=('合成', 't-blend'),
        count='分割 + 去污 + 重打光',
        menu='SuperMrWang → Blend → 一键换天…',
        menus=['SuperMrWang → Blend → 一键换天…',
               '图层右键 → SuperMrWang → Blend → 一键换天…'],
        pdb='lb-plugin-sky-replace(image, drawables, sky-file, threshold, edge, '
            'feather, match-brightness, save-mask-channel, auto-threshold, '
            'decontaminate, match-contrast, relight, relight-mode, sky-scale, '
            'sky-shift-x, sky-shift-y)',
        lede="""选一张新天空，剩下的交给它：从顶边泛洪认出天空，换上、
   配上影调，再补上最容易露馅的三处——<b>边缘去污</b>、<b>影调匹配</b>、
   <b>前景重打光</b>。天空蒙版存成通道，随时拿画笔改。""",
        body="""  <div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>为什么换天一眼假</h3><span class="pill">三处，不是一处</span></div>
      <p><b>① 边缘：</b>树梢、电线、屋檐上的像素本来就是
         <code>C = α·前景 + (1−α)·旧天空</code>，直接叠上新天空，那圈旧天空的颜色
         还留在里面——这就是那圈亮边 / 灰边。</p>
      <p><b>② 影调：</b>新天空的亮度和对比度和原图对不上，看着像贴上去的纸片。</p>
      <p><b>③ 光：</b>天空换成了落日，前景还是正午的冷白光。新天空一个像素都没
         照到前景上，这是「贴纸感」最根本的原因。</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>它怎么处理这三处</h3><span class="pill">各有各的滑杆</span></div>
      <p><b>边缘去污：</b>沿 alpha 减小的方向（往前景里）走几个像素，取最实心的
         颜色当作真正的前景色，再按 α 掺回去。蒙版<b>外</b>那一圈也一并处理——
         选区收缩 1 px 之后露出来的正是抗锯齿的混合像素。</p>
      <p><b>影调匹配：</b>先按均值算一条幂次曲线，再把标准差往原天空那边拉一半。
         只拉一半是有意的：拉满会把新天空自己的层次压掉。</p>
      <p><b>前景重打光：</b>按新天空的平均色生成一层 Multiply（变暗）或 Screen
         （提亮），蒙版沿天际线向内衰减，所以只有靠近天际线的一带受影响。</p>
    </div>
  </div>

  <div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>天空怎么认</h3><span class="pill">多起点，不是单阈值</span></div>
      <p>从顶边等分取 9 个种子做容差泛洪。这里有个反直觉的坑：<b>容差只能按顶边算</b>。
         天空从上到下往往是明显的纵向渐变（深蓝→浅蓝），如果拿整列采样去估容差，
         容差会被抬到能把草地一起吞掉的水平（实测 0.06 → 0.32，草地与顶边蓝天的
         距离才 0.19，换天把地面也换了）。</p>
      <p>所以竖向渐变靠<b>多起点</b>接：沿 11 列向下每隔 6% 图高采一个点，确认
         「像天空」才当种子（<code>b−r</code> 饱和蓝、或蓝度相对亮度足够强、或
         低饱和够亮），踩到非天空就停。每个起点只负责自己那一小段，拼起来是整片。</p>
      <p>再加一道<b>漏选保护</b>：顶行覆盖率 100% 也可能是一路漏到地面的结果。
         底边被大片选中、颜色又不像天空、且和顶边明显不同色 → 判漏，换更紧的
         容差重来，还不行就报错，而不是把草地一起换掉。</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>参数</h3><span class="pill">默认值能直接用</span></div>
      <p><b>容差 / 自动容差：</b>自动时只用顶边样本（90 分位，夹在 0.06–0.32）。<br>
         <b>边缘位移：</b>正数收缩（压光晕）、负数外扩（补残留）。默认收缩 1 px。<br>
         <b>羽化：</b>默认 2 px。<br>
         <b>影调匹配 / 对比度：</b>均值 + 标准差。<br>
         <b>去污强度：</b>默认 0.7，8-bit 图层才做（16-bit 图不为修一圈边把精度砍掉）。<br>
         <b>重打光：</b>0 关、自动判方向；也可强制 Multiply / Screen。<br>
         <b>天空缩放 / 平移：</b>100% 是铺满画布，放大裁得更狠、云更大。</p>
      <p>输出三件东西：天空图层（带蒙版）、前景重打光层（需要时）、以及一个
         <b>Sky Mask</b> 通道——不满意的地方直接拿画笔在通道上改，蒙版跟着变。</p>
    </div>
  </div>

  <div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>没做 AI 分割，为什么</h3><span class="pill">成本账</span></div>
      <p>U²-Net 系的天空分割（<code>skyseg</code>、PS Sensei 那一套）确实比泛洪准，
         尤其阴天白云。但它要求 <code>onnxruntime</code> + 几十 MB 模型：GIMP 3.2 的
         Python 里连 numpy 都要手装，插件包里塞模型不现实，走 ComfyUI 又要用户自己
         装节点。所以这一版把功夫花在<b>后两段</b>（边缘、影调、光）——那才是
         「像不像合成」的分水岭。</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>做不到的</h3><span class="pill">老实说</span></div>
      <p>水面倒影（PS 自己也不做）、阴天整片灰白天空与雾霾的区分、树叶缝隙里的
         小块天空（泛洪进不去，得用画笔补通道）。这三件都需要语义信息，不是纯
         像素算法能解决的。</p>
    </div>
  </div>""",
    ),

    dict(
        key='lens-correction',
        slug='lens-correction',
        title='镜头校正（UI）',
        tag=('变形', 't-distort'),
        count='三项一次重采样',
        menu='SuperMrWang → Distort → 镜头校正（UI）…',
        menus=['SuperMrWang → Distort → 镜头校正（UI）…',
               '图层右键 → SuperMrWang → Distort → 镜头校正（UI）…'],
        pdb='lb-plugin-lens-correction(image, drawables, settings, output)',
        lede="""PS「滤镜 → 镜头校正」里真正会动的三项：<b>桶形 / 枕形畸变</b>、
   <b>暗角</b>、<b>横向色差</b>。分开做要重采样三遍、画质掉三轮；这里一个算子
   一次采样全解决，参数挂在图层滤镜栈上，原像素一个字节不动。""",
        body="""  <div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>三个页签，一个画面</h3><span class="pill">拖哪页看哪页</span></div>
      <p>对话框左边是三个页签，右边是实时预览——<b>每动一下滑杆，预览立刻跟着变</b>，
         三页共用同一次重采样，所以畸变、暗角、色差叠在一起的效果就是成品的样子。</p>
      <p><b>畸变</b>：两个系数 k1、k2，外加「自动缩放」和「额外缩放」。<br>
         <b>暗角</b>：强度、起始半径、羽化宽度。<br>
         <b>色差</b>：红通道与蓝通道各自的径向偏移（像素）。</p>
      <p>左下角两个下拉管全局：<b>重采样</b>（默认 Nohalo，无振铃）与
         <b>越界</b>（默认拉边）。输出三档：非破坏滤镜（默认）、覆盖当前图层、
         复制到新图层。</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>半径怎么量</h3><span class="pill">四角 = 1</span></div>
      <p>所有半径都按<b>画面半对角线</b>归一化，所以四个角恰好落在 <code>r = 1</code>。
         用短边归一化的话，同一组 k1 在 4:3 和 3:2 上看到的角落形变不一样——而角落
         正是畸变最明显的地方，那里不一致，参数就没法挪到别的图上用。</p>
      <p>暗角按<b>输出</b>半径算，不按畸变后的源半径：它描述的是成像面上的照度衰减，
         跟几何校正无关。所以先调畸变再压暗角，暗角的位置不会跟着跑。</p>
    </div>
  </div>

  <div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>畸变：k1 往哪边拖</h3><span class="pill">正 = 收缩</span></div>
      <p><code>s(r) = 1 + k1·r² + k2·r⁴</code>，源坐标是 <code>c + (p−c)·s(r)</code>。
         <b>k1 为正</b>：从更外面取样，画面收缩——这就是<b>去桶形</b>（广角镜头的
         直线被拉弯，校正后恢复笔直）。<b>k1 为负</b>：画面膨胀，加桶形 / 鱼眼味道。</p>
      <p><b>k2</b> 是 r⁴ 项，只在角落附近咬得住：k1 修不干净的「角落还差一点」用它补，
         常见量级 0.01–0.05。两个滑杆的量程都停在 ±0.5，因为再大
         <code>r → s(r)</code> 就不再单调——同一块画面会被折回去两次，边缘出现镜像
         重影，那不是「更强的效果」，是碎图。</p>
      <p><b>自动缩放</b>默认开着：<code>zoom = 1/(1 + k1 + k2)</code>，把四角兜回
         画面里，不会留下四个透明缺口。关掉就能看见那些缺口——这也是它为什么默认开。</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>暗角：别用硬边</h3></div>
      <p>增益是 <code>1 + 强度/100 · smoothstep(起点, 起点+羽化, r)</code>：负值压暗、
         正值提亮，−100 就是角落全黑。起始半径默认 0.55、羽化 0.45。</p>
      <p><b>羽化太小会看到一圈硬边同心环</b>——这是暗角最容易做丑的地方，
         也是这里坚持用 smoothstep 而不是线性斜坡的原因。想让暗角更"自然"，
         把起点往外推（0.7 以上）、羽化拉到 0.5，效果集中到最后 30% 的画面边缘。</p>
      <p>提亮方向也有用：镜头全开时的边缘失光，用正值往回补，比手动画径向渐变准。</p>
    </div>
  </div>

  <div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>色差：绿通道不动</h3><span class="pill">按角落像素给</span></div>
      <p>红、蓝两个通道各自沿半径缩放：<code>r·(1 + ca/半对角线·r²)</code>。
         位移按<b>角落处的像素</b>给——<code>ca-red = 2</code> 表示红通道在四角向外
         偏 2 px，中心几乎不动。24 MP 的机器上常见量级是 ±1–3 px。</p>
      <p><b>绿通道不参与。</b>横向色差是镜头色散让三个颜色的成像尺寸略有不同，
         绿通常落在中间、也是合焦参考；挪它等于把整幅画面往外拉，只会更糊。
         红蓝一般反号（一边大一边小），紫边就是这么来的。</p>
      <p>预览是缩到 560 长边再挂滤镜的，色差按像素给会跟着缩没——所以预览时按
         「原宽 / 预览宽」放大回去，否则你在预览里根本看不见那 1 px 的紫边。</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>实测</h3><span class="pill">1600×2400</span></div>
      <p>纯暗角 <b>0.05 s</b>、全默认 <b>0.09 s</b>（这两档走快路径，不采样）；
         只调畸变 <b>1.10 s</b>、畸变 + 色差 <b>2.69 s</b>、换成双线性 <b>0.92 s</b>。
         768×1024 上是 0.05 / 0.07 / 0.22 / 0.56 s。</p>
      <p>色差让采样从 1 次变 3 次，这就是它贵的原因——不需要时把它留成 0。
         预览在 560 长边上一次约 30 ms，拖滑杆不掉帧。</p>
      <p class="muted small">回归 <code>check_lens_correction_gimp.py</code> 28 项：
         恒等逐字节、k1 两个方向的取样半径、自动缩放兜角、两档越界、暗角三点、
         色差只动红蓝、极端参数不炸。</p>
    </div>
  </div>

  <div class="dl primary-dl">
    <div class="dl-head"><h3>脚本怎么调</h3><span class="pill">settings = 一份 JSON</span></div>
    <p>交互对话框写的就是一个 JSON 串，键名与算子属性同名（连字符写法）：</p>
    <p><code>lb-plugin-lens-correction 图层 settings="{\\"k1\\": 0.08, \\"vignette\\": -28,
       \\"ca-red\\": 1.2, \\"ca-blue\\": -1.2}" output=replace</code></p>
    <p><code>output</code> 三档：<code>filter</code> 只写参数（能再改）、
       <code>replace</code> 烤进当前层、<code>new</code> 复制一层再烤。漏写的键
       取默认值，认不出来的键忽略——所以同一份串可以跨版本用。</p>
    <p><b>没有做的：</b>镜头配置文件（.lcp / lensfun）按 EXIF 自动匹配、几何校正
       （梯形 / 旋转）、以及用边缘检测自动估 k1 的「自动」按钮。这三件事都不是
       重采样的问题，是「参数从哪来」的问题。</p>
  </div>""",
    ),
    dict(
        key='vanishing-point',
        slug='vanishing-point',
        title='消失点',
        tag=('变形', 't-distort'),
        count='透视平面',
        menu='SuperMrWang → Distort → 消失点（透视平面）…',
        menus=['SuperMrWang → Distort → 消失点（透视平面）…'],
        pdb='lb-plugin-vanishing-point(\n    image, drawables, planes, mode, along, output, stairs)',
        lede="""这一支不拽像素，它是**给画面标一块「有透视的平面」**：拖一个四边形，
   它就代表三维世界里的一块矩形；网格按世界坐标等距铺开，于是自然朝消失点收敛。
   标好之后能往回拉——把整张图透视贴上去，或者把这块画面拉正成矩形；也能把这块
   平面**折成一级级台阶**，同一张图沿台阶连续铺上去。""",
        body="""  <div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>怎么用</h3><span class="pill">拖一个四边形</span></div>
      <p>选图层 → 菜单 → <b>在画面上拖出一个四边形</b>。这就是一块平面。拖它的四个角，
         让它贴住真实的墙、地面或桌面——不用很准，网格会告诉你差多少。</p>
      <p>选中平面后，每条边的中点有一个<b>小三角</b>，拖它就能从这条边再长出一块相邻
         平面。方向有两种：「<b>垂直于这块</b>」（PS 的墙对墙）和「<b>在同一平面里</b>」
         （同一面墙接着铺）。新平面的两条深度线自动指向垂直方向的消失点，所以不用手调
         就接得上。</p>
      <p>右侧两种活：<b>透视贴图</b>把整张图按四角铺到这个平面上，平面外一个字节都不动；
         <b>拉正</b>反过来，把这块画面展开成一张新矩形图层——拍歪的海报、路牌、名片
         就是这么救回来的。</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>从脚本</h3></div>
      <p>平面是 <code>planes</code> 参数：每个平面 8 个数，四个角按
         「左上、右上、右下、左下」的顺序，多个平面用 <code>|</code> 隔开。<b>第一个</b>
         是生效的那个，其余只是留着让对话框下次还能读回来。</p>
      <p><code>lb-plugin-vanishing-point layer|<br>
         &nbsp;&nbsp;planes="100,120,900,80,1020,700,60,780" mode=paste output=replace</code></p>
      <p>只给 6 个数也行，第四角补成平行四边形。对话框按「应用」时会把用过的平面串写回
         这个参数，所以手动拖出来的东西脚本能原样重放。</p>
    </div>
  </div>

  <div class="dl primary-dl">
    <div class="dl-head"><h3>怎么算的</h3><span class="pill">单应 + 垂心</span></div>
    <p>四边形四角 ↔ 世界坐标的 (0,0)/(1,0)/(1,1)/(0,1)，八个参数用四点法解一个 8×8
       线性方程组，得到<b>单应矩阵</b> H。之后所有事都是 H 的正反用：</p>
    <p>· <b>网格</b>：世界里 s = k/N 的等距直线，逐条投影到图像上。所以网格是真的「等距」，
       近处稀、远处密，收敛到消失点——不是画出来的装饰线。<br>
       · <b>贴图</b>：源图四角 ↔ 平面四角，反解每个目标像素落在源图哪儿。<br>
       · <b>拉正</b>：反过来，输出矩形的 (s,t) 经 H 找到源坐标。</p>
    <p>第二面墙靠一条纯射影几何的事实：<b>三个互相垂直方向的消失点，构成一个三角形，
       而主点（画面中心）正是它的垂心</b>。所以知道平面自己的两个消失点，第三个方向
       不用相机内参、不用焦距就算得出来——只假设主点在画面正中。</p>
  </div>

  <div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>折成台阶</h3><span class="pill">同一张图沿台阶连铺</span></div>
      <p>标好平面后勾上<b>「折成台阶」</b>，这块平面就沿一条边折成一级级台阶，图
         <b>沿台阶连续</b>铺上去——不是每级各贴一份，而是整张图被折过去。<b>起边</b>
         选折痕从哪条边起（远 / 近 / 右 / 左），<b>级数</b> 1–24，<b>踢面高</b>与
         <b>踏面深</b>都是平面的比例；踏面深填 0 = 自动 = 1/级数，正好铺满平面。
         踢面高取踏面深的一半左右最像真楼梯。</p>
      <p>脚本里是 <code>stairs="起边,级数,踢面高,踏面深,反向"</code>，例如
         <code>stairs="0,6,0.075,0,0"</code>；空串就是不起台阶。按「应用」时这一串
         会写回参数。</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>为什么必须真三维</h3><span class="pill">一块平面反解整台相机</span></div>
      <p>第一版想省事：拼几个四边形凑出台阶。越往上级差得越远，第 6 级的边已经偏出
         十几个像素——因为「抬高一个边长」在透视里不是「往下挪几个像素」，而是往
         <b>第三个维度</b>走一步。</p>
      <p>所以改成反解相机。一块有透视的平面其实把整台针孔相机都定死了：主点固定在
         画面中心、像素是方的、两个消失点正交，于是
         <code>f² = −(Vu−O)·(Vv−O)</code> 唯一给出焦距。<code>b = K⁻¹·p</code> 把三个
         角换算到相机坐标，归一化得旋转 <code>R</code>，<code>n = r1×r2</code> 是法线，
         相机位置 <code>eye = −Rᵀ·b3</code>。<b>z 的单位</b>是两边边长的几何平均——
         <code>b</code> 本身就是「长度 × 方向」，不是纯方向（这一条算错过一次，
         三维投影差到 278 px）。</p>
    </div>
  </div>

  <div class="dl-grid">
    <div class="dl">
      <div class="dl-head"><h3>台阶的三个坑</h3></div>
      <p><b>1. 没有透视的四边形解不出焦距。</b>四边两组平行时（比如正对着拍的矩形），
         退回 <code>f = 1.5 × 长边</code>，状态行会写 approximate。这时正中间的踢面
         正好<b>侧对相机</b>、退化成一条线，必须丢掉——不丢就是一条白缝，还会让单应
         解奇异直接崩。</p>
      <p><b>2. 图会上下反。</b>源图第 0 行落在<b>最近</b>那一级上（v 沿台阶累加），
         所以海报要先上下翻一下才正——实测就是这么发现的。</p>
      <p><b>3. 台阶会自己挡住自己。</b>立起来的踢面盖住后面的踏面。取色判据必须按
         「最后一个覆盖该点的面片」算，不然回归里会误判成贴错。</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>实测</h3></div>
      <p>1600×2400、16 面片：<b>1.54 s</b>；预览 720 长边 16 面片约 <b>0.28 s/帧</b>，
         拖动跟得上。所有面片共用一块目标缓冲（numpy 里 <code>arr</code> /
         <code>sarr</code> 各只建一次），否则每贴一块面片就要重建 17 MB。</p>
    </div>
  </div>

  <div class="dl-grid">
    <div class="dl">
      <div class="dl-head"><h3>三个非踩不可的</h3></div>
      <p><b>1. 单应必须先用 Hartley 归一化。</b>直接拿原始像素（上千的量级）解 8×8，
         条件数能差到 1e8，纯 Python 的高斯消元只好到 1e-3——四边形一歪，贴图就错位。
         归一化到「质心在原点、平均距离 √2」之后，残差回到 1e-13。</p>
      <p><b>2. 网格线要按齐次分母 w 的符号断开。</b>世界坐标往远处延伸时 w 会过零，
         越过零点的那一段是「地平线之后」的像，跟前面的点连起来会画出一条<b>横穿画面
         的假线</b>——看着像画面裂了一道。</p>
      <p><b>3. 第三方向的消失点不是「另一组边的交点」。</b>拿平面另一对边去求，得到的是
         同一个消失点，墙会贴到墙自己身上。必须是垂心关系。</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>…还有两个</h3></div>
      <p><b>4. 延伸平面的两个远角不能取同一个 t。</b>都写成 <code>p + t·(V−p)</code> 会让
         新平面的上下两条边严格平行，u 方向消失点跑到 1e16 外面——等于把透视扔了。
         正确解：q0 落在 p0 的射线上，q1 由「落在 p1 的射线上」和「q0q1 过共享边方向的
         消失点」两条约束解出来。</p>
      <p><b>5. 贴图的边界是硬边，拉正的边界会脏。</b>贴图时平面外保持原样，所以边缘是
         一刀切；拉正时输出顶边正好压在四边形边上，双线性会混进一点外面，实测差 3 个
         色阶——肉眼看不出来，但回归里要把边界 6 px 排除掉，否则会误报。</p>
    </div>
  </div>

  <div class="dl-grid">
    <div class="dl">
      <div class="dl-head"><h3>实测</h3></div>
      <p>768×1024 图层：贴图 <b>127 ms</b>、拉正 <b>71 ms</b>。1600×2400：
         贴图 <b>635 ms</b>、拉正 <b>356 ms</b>。比木偶变形慢，因为整块平面都要重采样；
         但只算平面的外接框，比「整幅透视」省一半。</p>
      <p>预览按 <b>720 长边</b>上限跑（尺寸交给 <code>preview_geom</code> 按屏幕算），
         一次约 <b>80 ms</b>，拖动跟得上手。纯 Python 那条路大概慢 4 倍
         （1200×900 一秒钟），只在没装 numpy 时用。</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>和 PS 的差异</h3></div>
      <p><b>有：</b>四边形平面、朝消失点收敛的透视网格、从边延伸相邻平面（垂直 / 延续
         两种）、透视贴图、拉正成新图层、把平面折成 n 级台阶并沿台阶连续贴图。<br>
         <b>没有：</b>PS 最常用的那个「在平面上用图章/画笔，笔画自动贴合透视」——那要写
         GIMP 的绘图工具类，工作量是另一件事，台阶上同理；也没有导出 3D、没有「平面
         自动吸附共享消失点」（我们是靠拖角对齐）。台阶只有<b>一段</b>折（n 级同向），
         PS 可以在一个平面里画好几段折线、中途拐弯，这一点还没做。</p>
      <p>想对照着看：Krita 的「透视辅助线」是同一类东西（但只画线、不贴图），
         而真正的教科书名字叫 <b>homography-based image transfer</b>。</p>
    </div>
  </div>""",
    ),
    dict(
        key='ai-frequency',
        ai_comfy=True,
        slug='ai-frequency-separation',
        title='高低频磨皮（AI 预修）',
        tag=('磨皮', 't-tone'),
        count='一键 + 预修',
        menu='SuperMrWang → Retouch → Frequency Separation → 高低频磨皮（AI 预修）',
        menus=['SuperMrWang → Retouch → Frequency Separation → 高低频磨皮（AI 预修）',
               '图层右键 → SuperMrWang → Retouch → Frequency Separation → 高低频磨皮（AI 预修）'],
        pdb='lb-plugin-ai-frequency-separation(\n    image, drawables, prompt, source, radius,\n    denoise, server, checkpoint, steps, group)',
        lede="""结构和「高低频磨皮」一模一样，只有内容换了人做：两层用的不是原图，
       而是一张<b>已经修过一遍的参考图</b>——AI 低重绘，或本地降采样模糊。所以
       打开文件时色块已经铺平、痘印已经淡掉，接着在高频层补几笔就行，不必从
       零开始。""",
        body="""  <div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>生成的结构</h3><span class="pill">与原版同构</span></div>
      <pre><code>高低频磨皮（AI 预修）      组 · 穿透（带 alpha 时组上还有蒙版）
  ├─ 2 · 高频（细节）      颗粒合并 + 高通
  ├─ 1 · 低频（影调）      正常 + 高斯模糊
  └─ 原图层（不动，隐藏它也不掉东西）</code></pre>
      <p>合成结果等于<b>参考图</b>，不是原图——这就是「工作痕迹」。想对照就把组
         的眼睛关掉，或按住 <kbd>Shift</kbd> 点眼睛临时隐藏。</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>参考图从哪来</h3><span class="pill">参数 source</span></div>
      <p><b>AI 参考</b>：整层交给 ComfyUI 低重绘（默认 <code>denoise 0.35</code>），
         它认得出「这是皮肤」——痘印、泛红、局部色块被推平，五官与轮廓留住。
         <b>本地参考</b>：整层降采样再放大当低通，毫秒级、零依赖。</p>
      <p>AI 连不上时自动退回本地参考，并在提示里说清原因，不会弹一堆报错。</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>选区</h3></div>
      <p>有选区时，参考图只替换选区内，选区外逐像素等于原图——可以只修脸，
         不动头发和背景。这一点三支 AI 磨皮插件一致。</p>
    </div>
  </div>

  <div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>接着怎么修</h3></div>
      <ol class="steps">
        <li><b>高频层</b>：剩下没抹干净的痘印、毛孔，图章或修复画笔点掉。</li>
        <li><b>低频层</b>：还想更平的地方用低透明度画笔铺一下；铺过头就吸周围的
            颜色盖回来。</li>
        <li><b>半径</b>就是分界线：1024 长的图从 4–8 px 起试。两层半径是同一个量，
            改的时候一起改，否则叠回去就不再是参考图。</li>
      </ol>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>实测</h3><span class="pill">check_retouch_ai*.py</span></div>
      <p>结构 / 混合模式 / 滤镜与原版逐项一致；本地参考路径在软斑测试图上把高频
         残留压到 <b>≤ 6 码</b>（原图为对照组）；参考图与原图一致时（mock 返回原图）
         痘印一位不动，说明不是无条件抹平。</p>
      <p class="muted small">参数：<code>source</code>（ai / local）、
         <code>radius</code> 0.2–100 px、<code>denoise</code> 0.05–0.9、
         <code>prompt</code>、<code>server</code> / <code>checkpoint</code> /
         <code>steps</code>、<code>group</code>。</p>
    </div>
  </div>""",
    ),
    dict(
        key='ai-dodge',
        ai_comfy=True,
        slug='ai-dodge-burn',
        title='双曲线磨皮（AI 预修）',
        tag=('磨皮', 't-tone'),
        count='一键 + 预涂',
        menu='SuperMrWang → Retouch → Dodge & Burn → 双曲线磨皮（AI 预修）',
        menus=['SuperMrWang → Retouch → Dodge & Burn → 双曲线磨皮（AI 预修）',
               '图层右键 → SuperMrWang → Retouch → Dodge & Burn → 双曲线磨皮（AI 预修）'],
        pdb='lb-plugin-ai-dodge-burn(\n    image, drawables, prompt, source, amount,\n    prepaint, radius, denoise, server, checkpoint, steps, group)',
        lede="""还是提亮 / 压暗两条曲线层，区别是<b>蒙版已经不是全黑</b>：插件先把参考
       图和原图的亮度差算出来，折成蒙版浓度，预先涂上七成。打开文件就是「已经
       打过一轮双曲线」的状态。""",
        body="""  <div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>生成的结构</h3><span class="pill">预涂蒙版</span></div>
      <pre><code>双曲线磨皮（AI 预修）      组 · 穿透
  ├─ 2 · 压暗（已预涂）    正常 + 压暗曲线 + 预涂蒙版
  ├─ 1 · 提亮（已预涂）    正常 + 提亮曲线 + 预涂蒙版
  └─ 原图层（不动）</code></pre>
      <p>暗于参考图的地方落在提亮蒙版，亮于参考图的地方落在压暗蒙版；背景与
         没差值的地方仍然是黑的（不参与合成）。</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>浓度不是全图一个系数</h3></div>
      <p>曲线是 <code>x + d·4x(1−x)</code>：两端不动、中间最鼓。所以同一个「提亮
         0.06」，在中灰需要 <code>蒙版 0.5</code>，在暗部要浓得多。插件按每个像素
         自己的亮度反算浓度，而不是全图乘一个数。</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>为什么只补七成</h3><span class="pill">prepaint 70%</span></div>
      <p>一次补平通常过头——参考图本身也有误差。默认 70%，剩下的交给你的画笔；
         想完全交给 AI 就设 100%，只想做个提示就设 30%。设 0% 等于原版插件
         （两张全黑蒙版）。</p>
    </div>
  </div>

  <div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>接着怎么修</h3></div>
      <ol class="steps">
        <li>点中某一层的<b>蒙版缩略图</b>，柔边画笔、白色、不透明度 10–20%。</li>
        <li>不够亮的位置再补白；画过头用黑色盖回去，或者把预涂浓度调低重跑。</li>
        <li>想检查涂了多少：按住 <kbd>Alt</kbd> 点蒙版缩略图，只看黑白分布。</li>
      </ol>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>实测</h3><span class="pill">check_retouch_ai*.py</span></div>
      <p>软斑测试图上，暗斑处提亮蒙版 ≈ <b>116</b>、亮斑处压暗蒙版 ≈ <b>129</b>，
         交叉位置为 0；<code>prepaint=0</code> 时两张蒙版全黑（与原版行为一致）；
         选区外的蒙版保持 0。</p>
      <p class="muted small">参数：<code>source</code>、<code>amount</code> 1–40%、
         <code>prepaint</code> 0–100%、<code>radius</code>（本地参考）、
         <code>denoise</code>、<code>prompt</code>、<code>group</code>。</p>
    </div>
  </div>""",
    ),
    dict(
        key='ai-grey',
        ai_comfy=True,
        slug='ai-neutral-grey',
        title='中性灰磨皮（AI 预修）',
        tag=('磨皮', 't-tone'),
        count='一键 + 预校正',
        menu='SuperMrWang → Retouch → Neutral Grey → 中性灰磨皮（AI 预修）',
        menus=['SuperMrWang → Retouch → Neutral Grey → 中性灰磨皮（AI 预修）',
               '图层右键 → SuperMrWang → Retouch → Neutral Grey → 中性灰磨皮（AI 预修）'],
        pdb='lb-plugin-ai-neutral-grey(\n    image, drawables, prompt, source, prepaint,\n    radius, denoise, server, checkpoint, steps, group)',
        lede="""那张 50% 灰的柔光层<b>不再是平的 128</b>：插件把「参考图比原图亮多少 /
       暗多少」反解成柔光需要的灰度，直接写进灰层。打开文件就是已经做过一轮
       中性灰、肤色被拉平了一截的状态。""",
        body="""  <div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>生成的结构</h3><span class="pill">128 ± 偏移</span></div>
      <pre><code>中性灰磨皮（AI 预修）        组 · 穿透
  └─ 1 · 中性灰（已预校正）  柔光 + 128±偏移的像素
     └─ 原图层（不动）</code></pre>
      <p>灰层里每个像素都是解析解：把柔光公式 <code>out = x + (2g−1)·…</code> 反推
         出「要让这里变成参考图，g 该是多少」，不是估的。</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>它是像素，不是蒙版</h3></div>
      <p>所以橡皮擦、选区填充、渐变、复制粘贴都能用——比双曲线那版更耐改；
         代价是画过头只能靠 <code>#808080</code> 盖回去（双曲线那版把蒙版涂黑就行）。</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>预校正多少</h3><span class="pill">prepaint 70%</span></div>
      <p>默认补七成：暗斑处灰层 &gt; 128（提亮）、油光处 &lt; 128（压暗）、背景
         ≈ 128（不动）。设 0% 就是原版那张平灰层。</p>
    </div>
  </div>

  <div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>接着怎么修</h3></div>
      <ol class="steps">
        <li>选中灰层，柔边画笔、不透明度 5–15%：白色提亮、黑色压暗。</li>
        <li>画过头：前景色设 <code>#808080</code> 涂回去，等于「这一块没做」。</li>
        <li>觉得整体太强 / 太弱：关掉组，用 <code>prepaint</code> 换个比例重跑，
            原图层一直没动。</li>
      </ol>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>实测</h3><span class="pill">check_retouch_ai.py</span></div>
      <p>灰层代回柔光公式，能把原图推回参考图的误差 <b>≤ 1 码</b>（六组亮度/差值
         组合，含正负方向）；软斑图上暗斑处 <b>162</b>、亮斑处 <b>97</b>、背景
         <b>128</b>；<code>prepaint=0</code> 整层 128。</p>
      <p class="muted small">参数：<code>source</code>、<code>prepaint</code> 0–100%、
         <code>radius</code>（本地参考）、<code>denoise</code>、<code>prompt</code>、
         <code>group</code>。</p>
    </div>
  </div>""",
    ),
    dict(
        key='alpha-curves',
        slug='alpha-curves',
        title='Alpha Curves（透明通道曲线，UI）',
        tag=('蒙版', 't-mask'),
        count='α',
        area='Mask',
        menu='SuperMrWang → Mask → Alpha Curves (UI)',
        menus=['SuperMrWang → Mask → Alpha Curves (UI)',
               '图层右键 → SuperMrWang → Mask → Alpha Curves (UI)'],
        pdb='lb-plugin-alpha-curves(image, drawables, channel, shape)',
        lede="""GIMP 的曲线工具本来就有 Alpha 通道，但那条曲线只能调「已经存在的
       透明度」——它不知道红通道是多少。要按颜色通道决定透明度，得先把通道搬进
       alpha。这个插件把两步都做了：一条 <b>通道 → Alpha</b>，接一条
       <b>可以随便画的 alpha 曲线</b>。两条都是非破坏滤镜。""",
        body="""<div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>生成的结构</h3><span class="pill">两条滤镜</span></div>
      <pre><code>Alpha Curves
  ├─ 2 · Alpha 曲线        gimp:curves（通道 = Alpha）
  └─ 1 · 通道 → Alpha      lb:channel-range-to-alpha</code></pre>
      <p>第 1 条把选定通道线性写进 alpha：四个滑块拉到 <code>l1=0、l2=255、
         r1=r2=255</code>，斜坡占满全程，映射退化成「alpha ← 通道值」。
         第 2 条就是普通的曲线，输入正好是那个通道值。</p>
      <p>点开「2 · Alpha 曲线」，初始是<b>三个控制点、一条平顶线</b>：
         <code>(0, 255)</code>、<code>(128, 255)</code>、<code>(255, 255)</code>。
         曲线是 <b>SMOOTH（平滑样条）</b>而不是手绘采样——只有三个抓手，往下拖任意
         一个，整条曲线跟着走，不用在几十个采样点里找位置。往下压一点就是「暗部
         半透明」，压到底就是「暗部全透明」，画成什么就是什么映射。</p>
      <p>挂上来的瞬间该通道被推成满不透明；想要「装上去先不动」的样子，把三个点
         拖回对角（45°）即可。</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>和 Range → Alpha 的关系</h3></div>
      <p><code>lb:channel-range-to-alpha</code> 一步做完两件事：选通道、按四滑块
         的梯形把它乘进 alpha。曲线不能一步做——它看不到「通道是多少」，只能
         作用于 alpha 自己。所以这里拆成两条：先把通道搬进 alpha，再画曲线。</p>
      <p>反过来，算子的梯形只是曲线的一种形状。<code>shape</code> 参数给了四个
         现成起点（都是平滑曲线，挂上去以后随便拖）：</p>
      <ul class="deps">
        <li><code>auto</code> / <code>flat</code>（默认）＝ 三点全在顶，alpha 拉满</li>
        <li><code>band</code> ＝ 混合颜色带：两端收、中间满</li>
        <li><code>identity</code>（45°）＝ alpha 等于通道值，纯拷贝</li>
        <li><code>soft</code> ＝ smoothstep：暗部更透、亮部更实</li>
      </ul>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>实测</h3><span class="pill">check_alpha_curves.py</span></div>
      <p>恒等曲线时 alpha 与所选通道值差 <b>≤ 1 码</b>，RGB 一个码都不动；
         默认平顶把 alpha 拉满（最暗处也是 1）；<code>band</code> 与
         <code>lb:channel-range-to-alpha</code> 的梯形在两端与中段一致（<b>≤ 3 码</b>），
         最陡的拐角被样条磨圆，最多差 <b>42 码</b>——曲线是软的，算子的是硬拐角。
         8 位图 ≤ <b>2 码</b>。</p>
      <p>原图半透明时是<b>乘</b>不是替换：<code>alpha = 原 alpha × 曲线(通道值)</code>，
         与算子一致。回归 45 项。</p>
    </div>
  </div>
  <p class="note">两条滤镜都在图层上，图层面板里可以逐条关掉、随时改参数，不碰像素。
     选 <b>alpha</b> 作源通道时只挂第 2 条——那是最纯粹的「给现有透明度画曲线」。
     曲线的 trc 钉在编码值上，与 <code>channel-range-to-alpha</code> 的 0–255 滑块
     同一刻度。依赖 <code>lb:channel-range-to-alpha</code>（除 alpha 模式外）。</p>""",
    ),
    dict(
        key='color-range',
        slug='color-range',
        title='Color Range（色彩范围，UI）',
        tag=('蒙版', 't-mask'),
        count='▤',
        area='Mask',
        menu='SuperMrWang → Mask → Color Range (UI)',
        menus=['SuperMrWang → Mask → Color Range (UI)',
               '图层右键 → SuperMrWang → Mask → Color Range (UI)'],
        pdb='lb-plugin-color-range(image, drawables)',
        lede="""GEGL 的算子参数是静态的：<code>lb:color-mask-select</code> 里高光、
       阴影、中间调各有一组限值，GIMP 的通用对话框会把四根 0–255 的滑杆
       <b>一起摆出来</b>，切换「选择颜色」时一根都不动。这个插件换成自己搭的
       对话框：选颜色系只给容差，选高光只给一根「范围」且默认 192，
       选阴影是 64，选中间调是上下限 64 / 192。""",
        body="""<div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>为什么需要一层壳</h3><span class="pill">静态 vs 联动</span></div>
      <p>GEGL 的属性声明是<b>编译期固定</b>的：<code>property_enum</code> 和四个
         <code>property_int</code> 之间没有任何联动机制，对话框也没法因为枚举变了
         就换掉别的控件。所以算子那边只能四根杆常驻，选「红色」时那四根依旧
         占着界面、全程无效。</p>
      <p>能真正联动的是<b>程序自己的 GTK 对话框</b>。像素运算仍然交给
         <code>lb:color-mask-select</code>——壳只负责「哪个模式该显示哪几根杆、
         各自从多少起步」，所以两条入口算出来的像素完全一致。</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>每个模式各自的起点</h3></div>
      <ul class="deps">
        <li><b>红 / 黄 / 绿 / 青 / 蓝 / 洋红</b>：颜色容差 50、最低彩度 0（范围是色相环，没有阈值杆）</li>
        <li><b>高光</b>：范围 <b>192</b>（亮度 ≥ 192 算高光）</li>
        <li><b>阴影</b>：范围 <b>64</b>（亮度 ≤ 64 算阴影）</li>
        <li><b>中间调</b>：下限 <b>64</b> / 上限 <b>192</b></li>
        <li><b>自定颜色</b>：取色按钮（默认纯红）+ 容差 + 最低彩度</li>
      </ul>
      <p>切模式只换页，各页自己记住自己的值：改过高光的 192 再切到阴影、切回来，
         还是改过之后的数。</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>预览与落地</h3><span class="pill">红色叠加</span></div>
      <p>拖参数时画面上是<b>红色叠加</b>实时预览（60 ms 内连续改动合并成一次重算）。
         按「确定」时先把叠加关掉再合并，<b>红色不会被烤进图层</b>；蒙版写进
         图层 alpha。按「取消」把预览滤镜整个撤掉，连中途补上的 alpha 通道也回滚。</p>
      <p>与非破坏的区别：这里是<b>一次性应用</b>，合并后不能回改。想随时改参数，
         用菜单里的 <code>lb:color-mask-select</code> 算子版本挂成滤镜——同一份
         参数、同一份像素，只是界面朴素。</p>
    </div>
  </div>
  <p class="note">依赖 <code>lb:color-mask-select</code>；缺算子会明确报错并给出装包提示，
     不会静默什么都不做。图层组没有像素，会拒绝并提示先合并。</p>""",
    ),
    dict(
        key='channel-to-mask',
        slug='channel-to-mask',
        native_only=True,   # 只做原生路径的顺手封装，不含新算法
        title='Channel to Mask（通道转图层蒙版）',
        tag=('蒙版', 't-mask'),
        count='通道 → 蒙版',
        area='Mask',
        menu='SuperMrWang → Mask → Channel to Mask',
        menus=['SuperMrWang → Mask → Channel to Mask',
               '图层右键 → SuperMrWang → Mask → Channel to Mask',
               '通道右键 → SuperMrWang → Mask → Channel to Mask'],
        pdb='lb-plugin-channel-to-mask(image, drawables, channel-name, invert)',
        lede="""原生路线是「图层 → 蒙版 → 添加图层蒙版 → 通道」，弹窗里再挑一条通道，
       而且一次只能伺候一个图层。这个插件把顺序倒过来：先在通道面板选一条，
       再在图层面板选中要挂蒙版的图层，右键一次就好——多选几个就一次挂几个，
       还能顺手反相。和 <code>Layer to Channel</code> 正好是一对反向操作。""",
        body="""<div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>原生也能做，差在哪</h3><span class="pill">四步 → 一步</span></div>
      <p>GIMP 自带「从通道取蒙版」，但路径是固定的：先选中图层，菜单进
         <b>图层 → 蒙版 → 添加图层蒙版</b>，类型选「通道」，弹窗里再挑一条通道。
         三个图层就要走三遍。</p>
      <p>这个插件只补三件事：<b>从右键进来</b>（点哪个图层就给哪个挂）、
         <b>一次多个</b>（图层面板多选，逐个挂上同一份内容）、<b>可反相</b>
         （按通道的补集遮罩，省一次反相操作）。像素结果与原生逐位相同，
         包括中间灰那点漂移。</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>灰度值就是遮罩强度</h3></div>
      <ul class="deps">
        <li><b>黑</b> = 完全遮住，<b>白</b> = 完全露出，<b>中间灰</b> = 半透明</li>
        <li>通道取<b>通道面板里右键点中的那条</b>；没点过就用面板里选中的那条，
            图里只有一条通道时直接用它；也可以填名字指定</li>
        <li>图层<b>还没有蒙版</b> → 按原生方式新建</li>
        <li>图层<b>已有蒙版</b> → 先丢掉旧的再新建，结果与原生新建一致，<b>再跑一次就是刷新</b></li>
      </ul>
      <p>偏移的小图层不用管：蒙版跟图层同尺寸，取的是画布上同位置的通道值，
         不会整块错位。</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>数值和原生一模一样</h3><span class="pill">128 → 188</span></div>
      <p>GIMP 3 没有「通道直接建蒙版」的入口，原生用户只能走两步：<b>通道 → 选区 →
         选区建蒙版</b>。这个插件走的就是同一条路，调的是同一个
         <code>create_mask(SELECTION)</code>，所以结果逐位相同——包括中间灰那点漂移：
         默认 8 位图上，通道 128 建出来的蒙版是 <b>188</b>，不是 128。</p>
      <p>32 位线性精度的图像上，通道本身就存线性值，直搬恰好正确，这条链路不漂。
         插件不做任何补偿，原生怎样就怎样。</p>
    </div>
  </div>
  <p class="note">不依赖任何自研算子：只调 GIMP 自己的 <code>gimp-image-select-item</code>
     与蒙版 PDB，不自己写像素缓冲。
     从通道面板右键进来时，点的哪条就用哪条，不必再在别处选中一次；
     真找不到源时会明确报错并列出可用的通道名，不会静默什么都不做。
     图层组没有像素，会拒绝并提示先合并。</p>""",
    ),
    dict(
        key='convert',
        slug='convert',
        native_only=True,   # 只做原生路径的顺手封装，不含新算法
        title='Convert（十二向互转 + 路径转位图）',
        tag=('转换', 't-mask'),
        count='十二向 + 位图',
        area='图层转换',
        menu='SuperMrWang → Convert → Channel / Selection / Mask / Path / Layer',
        menus=['SuperMrWang → Convert → Channel → Channel to Selection / to Mask / to Path',
               'SuperMrWang → Convert → Selection / Mask → 从它出发的三项',
               'SuperMrWang → Convert → Path → Path to Selection / to Channel / to Mask / to Bitmap',
               '图层右键 → SuperMrWang → Convert → 同样按起点分组',
               '通道右键 / 路径右键 → SuperMrWang → Convert（已按源过滤，平铺）'],
        pdb='lb-plugin-conv-* 十三个过程，全部零参数',
        lede="""通道、选区、蒙版、路径四者两两互转，十二个方向各占一个菜单项，点下去
       直接执行、不弹参数框；另外一条 <b>Path to Bitmap</b> 把路径或矢量图层落成像素。原生菜单里这些路分散在四处，而且「蒙版 → 通道」
       「通道 → 路径」这类根本没有直连，只能绕选区两步走。路径这一站是<b>有损闸门</b>：
       它只有几何、没有 alpha，位图进路径时按 50% 等值线取轮廓。""",
        body="""<div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>为什么值得单独做</h3><span class="pill">十三条路，散在四处</span></div>
      <p>原生要办同一件事，得记住三套路径：<b>选择</b>菜单里存通道、<b>通道右键</b>转选区、
         <b>图层面板右键 → 添加图层蒙版</b>再在弹窗里挑类型。同一类操作放在三个地方，
         方向还是反的。</p>
      <p>更关键的是<b>蒙版 → 通道根本没有</b>：GIMP 没有这个过程，只能先「蒙版到选区」
         再「选区存通道」，两步、两处菜单。这个插件把它做成一步。</p>
      <p>路径也一样：<b>路径 → 选区</b>在路径右键里、<b>选区 → 路径</b>在选择菜单里，
         而<b>通道 / 蒙版 ↔ 路径</b>两个方向原生压根没有入口，只能自己拼两步。
         现在这些全在同一个 Convert 菜单里：先按<b>起点</b>分 Channel / Selection /
         Mask / Path / Layer 五个子菜单，打开某一组只看到从它出发的几条，项名再按目标写。</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>十三个方向</h3><span class="pill">全零参数</span></div>
      <ul class="deps">
        <li><b>Channel to Selection</b> · 通道 → 选区</li>
        <li><b>Selection to Channel</b> · 选区 → 通道</li>
        <li><b>Channel to Mask</b> · 通道 → 图层蒙版</li>
        <li><b>Mask to Channel</b> · 图层蒙版 → 通道</li>
        <li><b>Selection to Mask</b> · 选区 → 图层蒙版</li>
        <li><b>Mask to Selection</b> · 图层蒙版 → 选区</li>
        <li><b>Path to Selection</b> · 路径 → 选区</li>
        <li><b>Selection to Path</b> · 选区 → 路径</li>
        <li><b>Path to Channel</b> · 路径 → 通道</li>
        <li><b>Channel to Path</b> · 通道 → 路径</li>
        <li><b>Path to Mask</b> · 路径 → 图层蒙版</li>
        <li><b>Mask to Path</b> · 图层蒙版 → 路径</li>
        <li><b>Path to Bitmap</b> · 路径 / 矢量图层 → 像素图层（矢量图层用它自己的填充与描边原地替换；裸路径按前景色填充）</li>
      </ul>
      <p>没有省略号的菜单项就是<b>点一下直接跑</b>：源全从上下文取，不需要在对话框里
         再选一遍。</p>
      <p>最后一条和前面十二条不一样：前面都是 GIMP 内部几种对象之间倒腾，<b>Path to
         Bitmap</b> 是唯一一条把几何真正落成像素的——路径在 GIMP 里只存几何、没有填充色和
         线宽，所以替它选了「用前景色填内部」这一种落笔方式（与原生「编辑 → 用前景色填充
         路径」同义）。新图层只做路径外接框那么大、偏移对回原位，栅格化一个 24×24 的图标
         不会顺手生成一张 4000×3000 的空图层。要线稿（描边）就用原生「编辑 → 描边路径」。</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>源永远是「当前」</h3></div>
      <ul class="deps">
        <li><b>通道</b> = 通道面板里右键点中的那条 → 面板里选中的那条 →
            图里唯一的那条，依次兜底</li>
        <li><b>选区</b> = 当前像素选区；<b>没有选区就当全选</b></li>
        <li><b>蒙版</b> = 选中图层的图层蒙版</li>
        <li><b>路径</b> = 路径面板里右键点中的那条 → 面板里选中的那条 →
            图里唯一的那条，同样三路兜底</li>
        <li>目标：通道 / 路径各新建一条、蒙版挂到选中图层（多选则每个都挂）</li>
      </ul>
      <p>已有蒙版时<b>先丢掉旧的再新建</b>，结果与原生新建逐位一致——改完源再跑
         一次就是刷新。</p>
    </div>
  </div>

  <div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>结果与原生逐位一致</h3><span class="pill">硬指标</span></div>
      <p>十二个方向都不碰像素缓冲，一律转调 GIMP 自己的过程：通道 / 路径转选区用
         <code>gimp-image-select-item</code>，选区存通道用 <code>gimp-selection-save</code>，
         选区建蒙版用 <code>create_mask(SELECTION)</code>，选区描路径用
         <code>plug-in-sel2path</code>（就是「选择 → 路径」背后那个过程）。
         凡是原生没有直连的，就按原生的两步走：通道 ↔ 蒙版、通道 / 蒙版 ↔ 路径，
         都经选区这一站。</p>
      <p>所以中间灰带着原生那点漂移：默认 8 位图上，通道 128 进选区读回 <b>188</b>，
         选区 128 存通道读回 <b>55</b>；而选区与蒙版之间原生会换算，那一对不漂。
         32 位线性精度的图像上通道本身就存线性值，那六个方向都不漂。
         路径方向跟着这条链走：通道 → 路径是先变成 188 的选区再描轮廓，轮廓落在
         50% 等值线上，和原生手点两步的结果一样。</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>为什么单步看着不对</h3></div>
      <p><b>不是插件算错。</b>通道和蒙版存的是 <code>Y'</code>（sRGB 编码），选区存的是
         线性 alpha。原生在通道与选区交界处把 <code>Y'</code> 当线性覆盖率直搬，
         128 就变成了 188，反方向压成 55。</p>
      <p><b>往返会互相抵消。</b>188 存回通道又变回 128，所以连着跑两步看不出问题，
         单步才明显。这是原生的行为，插件不做补偿。</p>
      <p><b>蒙版是 8bit。</b>极暗处有 ±1 的量化误差，原生也一样；偏移图层按画布
         坐标对齐，原生建蒙版时同样如此。</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>和 Channel to Mask 的关系</h3></div>
      <p><b>Channel to Mask...</b>（Mask 组，带省略号）是同一个动作的<b>可配置版</b>：
         能指定通道名、能反相、能一次挂多个图层。</p>
      <p><b>Convert → Channel → Channel to Mask</b>（无省略号）是一键版：取通道面板里点中的
         那条、不反相。日常右键直接跑一键版，需要细调时走带参数的那个。</p>
    </div>
  </div>
  <p class="note">十二个方向都不依赖自研算子，只调 GIMP 自己的通道、选区、蒙版、路径 PDB。
     缺源时会明确说缺什么（没选通道 / 没蒙版 / 没路径 / 图层组没有像素），不会静默什么都不做。
     <b>路径这一站有损</b>：羽化、渐变、抗锯齿的边缘在「位图 → 路径」时会被压成硬边界，
     这是路径只有几何、没有 alpha 决定的，原生 To Path 同样如此。反过来「路径 → 位图」
     不丢任何东西，栅格化出来就是干净的硬边。<b>矢量图层</b>（GIMP 3.2）是另一条路：
     它自己有填充色、描边色和线宽，所以按它<b>自己的样子</b>渲染成位图，替换掉原来那一层，
     不会再额外盖一张前景色的图上去。</p>""",
    ),
    dict(
        key='max-min',
        slug='max-min',
        title='最大 / 最小值（Max / Min，UI）',
        tag=('蒙版', 't-mask'),
        count='2 个方向',
        area='Mask',
        menu='SuperMrWang → Mask → 最大值 / 最小值（UI）',
        menus=['SuperMrWang → Mask → 最大值 / 最小值（UI）',
               '图层右键 → SuperMrWang → Mask → 最大值 / 最小值（UI）'],
        menus_en=['SuperMrWang → Mask → Maximum / Minimum (UI)',
                  'Layer right-click → SuperMrWang → Mask → Maximum / Minimum (UI)'],
        pdb='lb-plugin-max-min(image, drawables, mode, radius, shape, affect-alpha)',
        lede="""Photoshop 的「最大值 / 最小值」滤镜：每个像素取邻域内的最大或最小值。
       最大值把亮区往外推、吞掉暗处的小点；最小值收亮区、啃掉残留的白边。
       GIMP 3 已经不带这个功能了——<code>gegl:dilate</code> / <code>gegl:erode</code>
       没被编进官方构建，<code>plug-in-dilate</code> 也早在 2.10 之后移除。
       所以这里用的是本项目自己的算子 <code>lb:max-min</code>。""",
        body="""<div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>两个方向，一件事的两面</h3><span class="pill">形态学</span></div>
      <p><b>最大值（膨胀）</b>：每个像素取邻域内的最大值，亮区向外长一圈，暗处的小点被吞掉。
         <b>最小值（腐蚀）</b>：取最小值，亮区向内收缩，白底上的黑点被抹掉、抠图残留的白边
         被啃干净。</p>
      <ul class="deps">
        <li><b>扩边 / 收边</b> · 蒙版、通道上加减一圈</li>
        <li><b>去灰尘点</b> · 最小值收拾亮斑，最大值收拾暗斑</li>
        <li><b>发光底图</b> · 最大值先撑开高光，再叠回去就是柔光晕</li>
        <li><b>做厚度</b> · 最小值内缩一层，与原图求差就是描边</li>
      </ul>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>GIMP 里为什么得自己写</h3></div>
      <p>2.10 之前有「滤镜 → 通用 → 膨胀 / 腐蚀」，之后交给 GEGL 的
         <code>gegl:dilate</code> / <code>gegl:erode</code>。这两个属于 GEGL 的
         workshop 算子，<b>官方 Windows 构建没有把它们编进去</b>：本机 3.2.8 上
         <code>gegl --list-all</code> 查不到，PDB 里也没有 <code>plug-in-dilate</code>。</p>
      <p>仅剩的原生相关过程是 <code>gimp-selection-grow</code> / <code>-shrink</code>，
         但它们只作用于选区，改不了一张蒙版或一个图层的像素。</p>
    </div>
  </div>

  <div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>四个参数</h3><span class="pill">对应 PS 的对话框</span></div>
      <ul class="deps">
        <li><b>模式</b> · 最大值（膨胀）/ 最小值（腐蚀）</li>
        <li><b>半径</b> · 1–100 像素，r=1 即 3×3，边缘向外长一圈</li>
        <li><b>形状</b> · 方形（方窗）/ 圆形（圆盘），对应 PS 的「方形度 / 圆度」</li>
        <li><b>影响 alpha</b> · 默认关，PS 同样不动图层透明度</li>
      </ul>
      <p>半径语义与 PS 一致：r 表示检查 <b>(±r, ±r)</b> 的邻域，不是窗口边长——所以 r=1 得到
         的正是 3×3。</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>彩色图上会偏色，这是对的</h3></div>
      <p>PS 对 RGB 复合图是<b>逐通道</b>取极值的，红蓝交界处因此冒出紫边。插件照这个语义做，
         不对通道做任何均衡或换算。</p>
      <p>要没有偏色就把目标换成单色的：蒙版、通道、灰度层。蒙版只有一张平面，取极值就是
         纯粹的扩边 / 收边。</p>
    </div>
  </div>

  <div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>逐位正确：在缓冲自己的精度里比较</h3><span class="pill">u8 / u16 / f32</span></div>
      <p>极值只需要大小关系，但结果值必须原样搬出来。所以三个精度各展开一份代码：
         u8 比 u8、u16 比 u16、float32 比 float32，<b>中途不做任何格式转换</b>。把 u16 读成
         float 再写回，个别像素就会差 1 码，这里不给它机会。</p>
      <p>不做色彩管理、不做 gamma 换算——PS 的这两个滤镜同样是直接对通道值取极值。</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>边缘不会暗一圈</h3></div>
      <p>画布外按复制边缘像素处理。对取极值来说，这与「只算窗口内的像素」<b>逐位等价</b>：
         补进来的永远是边缘那一列 / 那一行的副本，不引入新值，也就不像模糊那样在边上留暗边。</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>速度</h3></div>
      <p><b>方窗可分离</b>：先横向、再纵向，两遍都与半径无关——3MP 图上 r=1 和 r=100 都只要
         几十毫秒。<b>圆盘</b>每行半宽不同、不能分离，代价随半径线性增长（3MP、r=100 约 1.2 秒）。</p>
    </div>
  </div>
  <p class="note">图层上是<b>非破坏滤镜</b>：参数随时可改、眼睛图标随时可关。蒙版和通道没有
     滤镜栈（GIMP 3 实测：往蒙版 append 一条滤镜，API 不报错，但渲染不受影响），所以这两类
     目标是直接写像素，靠撤销退回。回归：<code>check_max_min.py</code> 27 项（对 O(r²) 暴力
     实现逐位比对，u8 / u16 / f32 × 方 / 圆 × 三档半径，含跨分带与超图半径）+
     <code>check_max_min_plugin.py</code> 12 项（PDB、滤镜挂载、蒙版写像素、错误分支）。</p>""",
    ),
]

PAGES.append(dict(
    key='layer-style',
    slug='layer-style',
    title='图层样式',
    tag=('图层', 't-blend'),
    count='十个效果',
    menu='SuperMrWang → Layer → 图层样式…',
    menus=['SuperMrWang → Layer → 图层样式…'],
    pdb='lb-plugin-layer-style(image, drawables, style)',
    lede="""PS 的「图层 → 图层样式」这一整套：投影、内阴影、外发光、内发光、
   斜面和浮雕、光泽、颜色/渐变/图案叠加、描边。勾一个效果、拖几根滑杆，画面立刻
   跟着动；确定之后不烤进像素，十个效果全挂在图层上的**一条活滤镜**，随时能改回。""",
    body="""  <div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>十个效果，一个面板</h3><span class="pill">10 个</span></div>
      <p><b>拖滑杆不卡</b>：预览由同一个 GEGL 算子同步渲染，不留后台线程、不丢帧——
         画面上看到的，就是点应用后图层上那一条滤镜算出来的。距离/大小这类像素参数
         会随预览缩放，所见即所得。</p>
      <p><b>投影 / 内阴影</b>：颜色、不透明度、角度（可跟随全局光）、距离、扩展/阻塞、
         大小、12 条预设等高线、杂色。<b>外发光 / 内发光</b>：单色或渐变、柔和/精确两种
         技法、扩展、大小、范围；内发光还能选「边缘 / 居中」两个源。</p>
      <p><b>斜面和浮雕</b>：外斜面 / 内斜面 / 浮雕 / 枕状浮雕 / 描边浮雕五种样式，
         平滑 / 雕刻清晰 / 雕刻柔和三种方法，深度、方向、大小、软化、高度，高光与阴影
         各自有颜色和混合模式。<b>光泽</b>：角度、距离、大小、反相。</p>
      <p><b>颜色 / 渐变 / 图案叠加</b>：26 种混合模式，渐变有线性 / 径向 / 角度 / 对称 /
         菱形五种、可反相、可对齐图层。<b>描边</b>：外 / 内 / 居中三档，宽度按精确距离
         算（不靠模糊），填充可选颜色、渐变或图案。</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>一条活滤镜，随时改回</h3><span class="pill">非破坏</span></div>
      <p>应用后图层上只多<b>一条</b>滤镜（算子 <code>lb:layer-style</code>），原像素
         一个字节不动。十个效果的图层顺序就是 PS 的那套 —— 投影和外发光在图层下面、
         内阴影/内发光/描边/三种叠加/斜面在上面 —— 由算子内部一次算完，所以半透明的
         原图层会「透出」阴影、内阴影只压在内缘，不需要额外裁蒙版。</p>
      <p>改参数再点应用，改的是<b>同一条</b>滤镜，不会越叠越多。要重新打开对话框，
         走 <code>滤镜 → 以插件界面编辑…</code>：它认出这条滤镜，按原参数把面板打开。</p>
    </div>
  </div>

  <div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>复制样式：一份代码串</h3><span class="pill">复制粘贴</span></div>
      <p>PS 是「右键 → 拷贝图层样式」，粘到另一个图层上是「右键 → 粘贴图层样式」。
         GIMP 没有「样式挂在图层上」这个宿主概念，所以这里换成一串代码：对话框底部展开
         <b>Style code</b>，里面就是当前样式的 JSON（换行缩进，全是 ASCII）；点
         <b>Copy code</b> 带走，到另一个图层的同一个对话框里点 <b>Paste and load</b>，
         或者把代码贴进框里再点 <b>Load this code</b>。参数面板、勾选框、预览会一起
         跟着变，确定之后就是同一份样式。</p>
      <p>代码里就是全部参数，没有藏起来的状态：数字越界会夹到边界、0–255 写法的颜色
         自动除以 255、认不出来的效果忽略并提示 —— 所以从旧版本或别的机器上拿来的
         代码也读得进去。这串东西正好就是 PDB 的 <code>style</code> 参数，脚本能原样
         回放，不需要再维护第二套格式。</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>样式跟着图层走</h3><span class="pill">存进 XCF</span></div>
      <p>样式就存在图层上那条滤镜的参数里，跟着 XCF 一起保存、跟着撤销一起回退。
         所以再点同一个图层的「图层样式」，看到的是<b>上次那一套参数</b>，不是默认值
         —— 少了这一步，复制出去的就永远是默认样式，功能等于没有。</p>
      <p>另存一份寄生数据（parasite）做兜底：万一那条滤镜被删掉，还能从 XCF 里读回
         最后一次的样式。</p>
      <p>把一份样式铺到很多图层上：在源图层复制，再到每个目标图层粘一次。尺寸按文档
         像素算，粘到尺寸不同的图层上数值原样保留（PS 也是这样）。</p>
    </div>
  </div>

  <div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>预设样式库</h3><span class="pill">15 个精选</span></div>
      <p>对话框顶部是一条样式栏，照 PS 的 <b>Styles 面板</b>组织：三组预设 ——
         <b>基础</b>（柔和投影 / 硬投影 / 内斜面 / 描边 / 纯色）、
         <b>经典</b>（倒角、枕状浮雕、长投影、霓虹、柔光、绸缎、网页按钮），
         <b>特效</b>（玻璃、金属、雕刻）。这些是从 LinuxBeaver 的一百多个 GEGL
         样式里挑出来、和 PS 重合或视觉出彩的部分，点一下就套用，每个预设只改它
         点名的效果，其余保持关闭。</p>
      <p>看中一套自己的搭配，点 <b>保存…</b> 输入名字，就写进本地
         <code>%APPDATA%\\SuperMrWang\\layer-style-presets</code>（可用
         <code>LB_STYLE_PRESETS_DIR</code> 改路径）；下次开对话框从左边的
         <b>我的样式</b> 下拉里选回来。预设和样式代码是同一份 JSON，能互相导出。</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>和 PS 差在哪</h3></div>
      <p><b>有：</b>十个效果、26 种混合模式、全局光角度、12 条等高线、扩展/阻塞、
         挖空（无 / 浅 / 深）、本图层的混合颜色带（含两端拆分）、斜面的五种程序化
         纹理（点 / 条纹 / 网格 / 噪声，可调深度与缩放）、15 个预设样式、实时预览。</p>
      <p><b>没有：</b>3D 材质、自定义等高线编辑器、
         <b>下一图层</b>的混合颜色带、图案叠加的角度旋转（PS 也没有）、
         「在图层上直接拖投影手柄」那套交互。</p>
      <p>另外这个版本里「样式」不是挂在图层上的对象，改参数要重跑一遍（PS 是点开
         样式面板随时改）。不过参数本身会记在图层上，重跑时看到的就是上次那一套，
         调好一处再复制给其它图层，实际用起来差别不大。要「参数随时能改、原像素
         一点不动」，用下一节那条实时滤镜。</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>为什么交给 GIMP 的是「普通」模式</h3></div>
      <p>GIMP 3 默认的混合模式在<b>线性光</b>里算：实测 50% 的 204 叠在 51 上是
         <b>153</b>，而 PS 在 sRGB 值上算，结果是 <b>128</b>。直接把效果层挂上
         MULTIPLY / SCREEN，边和中间调会整体偏亮，柔边还会发白。</p>
      <p>所以插件把混合<b>先算进颜色里</b>，图层一律挂 <code>NORMAL_LEGACY</code>
         （纯 sRGB 的 over）。和 GEGL 对拍：实心区<b>最大色差 0.6/255、平均
         0.12/255</b>，等于同一张图。代价是效果层的颜色里带着「下方是什么」的痕迹，
         拖动它会跟着错 —— 图层样式本来也不是让你挪的。</p>
    </div>
  </div>

  <div class="dl-grid">
    <div class="dl">
      <div class="dl-head"><h3>实测</h3></div>
      <p>768×1024、六种效果一起开：<b>1.7 s</b>（含 14 次全图合成），预览
         560 长边一帧 <b>60–100 ms</b>，拖滑杆跟得上手。描边和斜面用的都是精确
         带符号距离（不是模糊逼近），所以同样的参数在软边和硬边上厚度一致。</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>非交互也能跑</h3></div>
      <p>整份样式是一个 JSON 字符串参数 <code>style</code>，对话框点应用时写的就是
         它，脚本可以原样回放：<code>lb-plugin-layer-style 图层 style="{\\"effects\\":
         {\\"drop-shadow\\": {\\"enabled\\": true, …}}}"</code>。渐变和图案取 GIMP
         当前的渐变 / 图案。</p>
    </div>
  </div>

  <div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>结果是图层上的一条活滤镜</h3><span class="pill">非破坏</span></div>
      <p>点应用时，真正的计算交给 C 算子 <code>lb:layer-style</code>：十个效果全挂在
         <b>这一条</b>图层滤镜上，原像素一个字节都不动。拖滑杆实时重算、眼睛图标可关、
         参数随 XCF 存盘。</p>
      <p>要接着改，走 <code>滤镜 → 以插件界面编辑…</code>：它认出这条滤镜，按原来的
         参数把对话框打开，改的还是同一条——不会叠第二条，也不会退回默认值。直接在
         滤镜列表里双击只会得到 GIMP 自动生成的属性表，那是算子形态的框，不是这个
         对话框。</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>为什么 UI 在 Python、算子在 C</h3></div>
      <p>GIMP 3 的非破坏编辑<b>只认 GEGL 算子</b>：滤镜栈里存的是算子名 + 属性值，
         所以必须是 C 编译出来的模块。Python 那边负责对话框、预览和参数翻译，把一份
         样式 JSON 落成算子属性；预览和落地走同一个算子，看到什么就得到什么。</p>
      <p>参数含义与几何计算共用一份 <code>plugin/_shared/layer_style.py</code>，与 C 版
         对拍过：实心区平均差 <b>0.45/255</b>、p99 <b>5.0</b>。</p>
    </div>
  </div>""",
))

PAGES.append(dict(
    key='export-lut',
    slug='export-lut',
    title='导出 3D LUT',
    tag=('调色', 't-color'),
    count='17³ / 33³ / 65³',
    menu='SuperMrWang → Export → 3D LUT…',
    menus=['SuperMrWang → Export → 3D LUT…',
           '图层右键 → SuperMrWang → Export → 3D LUT…'],
    pdb='lb-plugin-export-lut(image, drawables)',
    lede="""<code>lb:color-lookup</code> 是「读 .cube」，这一支是反过来：把当前图层挂着的
   非破坏滤镜栈，整个烘成一个 <code>.cube</code>。调好的色就能脱离这个工程单独走——
   给视频、给另一张图、给另一个软件，甚至给手机上的调色 App。""",
    body="""  <div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>怎么用</h3><span class="pill">三次点击</span></div>
      <p>先在图层上用非破坏滤镜把色调到满意（菜单 <b>Colors</b> / <b>Filters</b> 里的
         算子会以滤镜形式挂上去），再选 <b>SuperMrWang → Export → 3D LUT…</b>。
         对话框里只问三件事：<b>尺寸</b>（17³ / 33³ / 65³）、<b>输出路径</b>，
         以及确认一下顶部列出的算子清单。</p>
      <p>尺寸越大越准、文件越大：17³ 是 4913 条，适合预览；33³ 是 35937 条，
         一兆出头，绝大多数场合够用；65³ 是 274625 条，靠近黑场的折点才不失真，
         文件约 8 MB。三者都是边长立方的整数格，不是随便切的采样。</p>
      <p><b>没有滤镜的图层会被拦下来</b>，并告诉你先去挂一个——空栈烘出来就是恒等
         LUT，没有意义。</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>它烘的是什么</h3><span class="pill">整条栈，不是一个算子</span></div>
      <p>复制一份图像 → 只留目标层 → 在上面铺一张<b>单位图</b> → 按滤镜栈从底到顶
         逐条 merge → 读回像素。所以曲线 + 色阶 + 色相偏移这样叠了四五层的一串调整，
         出来仍然只有<b>一个</b> LUT。原图一个字节都不动。</p>
      <p>单位图的排法是公开实现的通行做法：宽 <code>size²</code>、高 <code>size</code>，
         像素 <code>(x = g·size + r, y = b)</code> 里存 <code>(r,g,b)/(size−1)</code>，
         红变化最快。参考的是 RawTherapee 的 <code>CubeLUT</code>（PR #7676，
         HALD / .cube 导出）与 OpenColorIO 的
         <code>FileFormatIridasCube::bake()</code>——表头 <code>LUT_3D_SIZE</code>、
         六位小数、R 最快 B 最慢，都按它们的写法。</p>
    </div>
  </div>

  <div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>两个坑，都写进回归了</h3><span class="pill">0.8 个色阶</span></div>
      <p><b>① merge 顺序反了。</b><code>get_filters()</code> 是从<b>栈顶</b>往下给，
         而 GIMP 实际先算<b>栈底</b>。照列表顺序 merge，等于把整条链倒着跑一遍——
         实测差 <b>0.8 个色阶</b>，肉眼不一定看得出，但和屏幕上看到的就是两张图。
         必须 <code>reversed()</code>。</p>
      <p><b>② 精度不能中途改。</b>为了躲 8bit 量化，曾把副本转成浮点再烘——结果
         管线语义变了：8bit 每一级都 clamp 到 0…1，浮点不 clamp，负的 a/b 会一路
         带到下一级。同一份栈照样差 0.8。<b>原图层什么精度就按什么精度烘。</b></p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>哪些算子烘得准，哪些只是近似</h3></div>
      <p>LUT 是「像素值 → 像素值」的查表，所以<b>逐像素算子</b>能完整表示：
         曲线、色阶、色相 / 饱和度、色彩平衡、通道混合、曝光、白平衡这一类，
         烘出来和原栈逐格对得上。</p>
      <p><b>看邻居像素的算子</b>（高斯模糊、降噪、USM、置换、木偶 / 自由变形、
         图层样式、最大最小值）以及<b>多输入算子</b>，LUT 只能拿一个像素去查，
         几何和邻域信息根本不在表里。这些会在对话框里被标成<b>「近似」</b>并点名，
         不会被悄悄咽下去。</p>
      <p>图层带蒙版时会先在副本上把蒙版<b>摘掉</b>——蒙版让滤镜只作用在一部分像素上，
         那种「同一输入两种输出」的东西本来就不是函数，烘出来没有意义。</p>
    </div>
  </div>

  <div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>烘完怎么验</h3><span class="pill">贴回去比</span></div>
      <p>最直接的一条：把 <code>.cube</code> 丢给 <code>lb:color-lookup</code>，挂在原图上，
         和原来那条滤镜栈逐像素比。33³ 三线性的<b>格间</b>误差实测最大
         <b>0.040</b>（出现在近黑的折点处），<b>格点位置</b>差 <b>≤ 1.5 码</b>——
         曲线在暗部拐得越急，格与格之间那点线性插值的缺口越明显，这就是加尺寸的
         理由。</p>
      <p>回归 <code>check_export_lut_gimp.py</code> 33 项：单位图布局（红最快）、
         恒等栈必须出恒等表、单滤镜逐格对账、三滤镜串联 vs 直接过栈、.cube 文本格式
         （表头 / 行数 / 小数位 / 顺序）、空栈报错、原图逐字节未改、8bit 与浮点
         各自对账。</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>非交互</h3></div>
      <p>这个命令<b>必须开界面</b>：尺寸和路径都要选，没有对应的过程参数。批量烘
         （一条 LUT 给一组图）请在 GIMP 的 Python-Fu 里循环调用本模块的
         <code>lut_bake.bake()</code> 与 <code>write_cube()</code>，那两件事与对话框
         无关，可以直接用。</p>
      <p class="muted small">依赖：只需要 GIMP 自己的图层滤镜 API，
         不需要任何自研算子模块，装了插件就能用。</p>
    </div>
  </div>""",
))

BY_KEY = {p["key"]: p for p in PAGES}

# 英文正文单独一个模块（大段 HTML，混在这里不好读）
try:
    from plugin_docs_en import PLUGIN_EN as _PLUGIN_EN
except ImportError:  # 直接 import 的场合（tools 不在 sys.path）
    import os as _os, sys as _sys
    _sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__)))
    from plugin_docs_en import PLUGIN_EN as _PLUGIN_EN

# ---- 卡片与文章页共用的派生字段 ---------------------------------------------
# 卡片只放一句（plugins.html 就只剩十块方格），长的都在文章页里。

BRIEF = {
    "color-scope": "把整幅图的像素搬进 Lab，画成能转的三维点云——歪的虚线框是 sRGB 色域，聚类直接标出占画面多少。",
    "filter-graph": "把当前图层的非破坏滤镜画成一条链：算子名、改过的参数、混合模式与不透明度，关掉的画虚线。",
    "cmyk-primary-correction": "PS 的可选颜色：九个色带各记一套 C/M/Y/K，一次改一组，四个滑块；改过的格子上有个小点。",
    "color-equalizer": "照 darktable Color Equalizer 做的：三条长条上下排开（色相条斜向彩虹、饱和度条竖向灰→彩、明度条竖向黑→亮），每条 8 个节点按色相调 色相 / 饱和度 / 明度，节点位置整体平移，取色自动对齐，复用 lb:lch-pull。",
    "hue-saturation": "PS 的色相/饱和度：全图加六个色环区间各记一套 H/S/L，一次改一组，三个滑块，底部色相环直接显示叠加后的结果。",
    "hsl-bands": "RAW 编辑器的 HSL 面板：红 / 橙 / 黄 / 绿 / 青 / 蓝 / 紫 / 洋红八段各记一套 色相 / 饱和度 / 明度，一次改一段，三个滑块；色相带上下两条，下带直接显示八段叠加后的结果。",
    "gradient-map": "非破坏性的渐变映射：直接读 GIMP 自己的渐变列表（自带 + 用户渐变），每行带小色带预览，选中即把渐变采样成色标挂成可重编辑的活滤镜；亮度来源 / 插值 / 强度 / 反转，渐变存进滤镜随 XCF 走。",
    "gradient-editor": "Photoshop 风格的渐变编辑器：下方颜色标、上方不透明度标，点色带加标、拖动改位置、双击改色、右键删除；棋盘格衬底预览，可载入 GIMP 渐变当起点，保存直接写进 GIMP 用户渐变目录的原生 .ggr 并刷新渐变列表。",
    "agx": "Blender / darktable 风格的 AgX 色调映射：原色内缩 → 对数曝光 + S 曲线（toe / 线性段 / shoulder）→ 饱和度与色相保护 → 外扩；高光平滑褪色、不会出现逐通道曲线的硬偏色，非破坏活滤镜。",
    "replace-color": "Photoshop 的替换颜色：取样色 + 模糊度在 CIELAB 里圈出一片相似颜色（smoothstep 软过渡），只对选区做色相环绕 / 饱和度倍率 / 明度向黑或白移动；对话框上方色带显示取样色→结果色，非破坏活滤镜。",
    "combo": "把 GIMP 常用操作收进一个面板：图层 / 选区 / 蒙版 / 变换 / 图像 / 颜色六组共 55 个按钮，点一下就执行，每步可撤销。",
    "pixel-value-mask": "水漫金山式像素值蒙版（TK9 风格 UI）：按明度 / 通道 / 色相 / 饱和度 / 自然饱和度 / alpha，用黑白点水位与 smoothstep 岸坡生成自羽化蒙版；算法与 TK9 的幂次自乘不同，详见页面对照表。",
    "blend-range-curve": "混合范围曲线（Blend Range Curve）：借鉴 Affinity「Blend Ranges」用曲线控制可见度的思路，横轴是源色调、纵轴是可见度；PS 四段滑杆只是折线特例，切平滑后由公共曲线内核求值，可做出多段、非对称与中间调抬升形状。第一版为 Source 单曲线。",
    "point-color": "RAW 编辑器的点颜色：吸管取一个颜色，按色相 / 饱和度 / 明度三条独立范围（各 0…100）与平滑度圈出同气质的一片颜色，只对这片颜色做三轴偏移；对话框上方色带显示取样色→结果色，非破坏活滤镜。",
    "apply-image": "PS「应用图像」版式插件：源图像 / 图层 / 通道（可反相）→ 混合模式 / 不透明度 / 缩放补偿（仅加法与减法）→ 第三张图做蒙版 → 写回当前图层或新建灰度层；跨图跨层、结果落到像素，区别于只作用于单层的 lb:apply-image 算子。",
    "calculations": "PS「计算」版式插件：两个通道源各自选图 / 图层 / 通道 / 反相，混合后落入选区、新建 Alpha 通道、灰度层或写入图层 Alpha，还能同时载入选区；区别于单层的 lb:calculations 算子。",
    "ring-palette": "色相环取色：点环上任意处得到一整套同气质颜色，拖动旋转就是换色系。",
    "super-palette": "常驻取色面板：给一个基色，铺出一整套同色系颜色，点一下换前景色。",
    "curves": "八个空间各一条任意曲线（Lab / LCh / HSV / HSB / HSI / HSY / CMYK / LCh Pull），自绘编辑器拖动即预览，主画布同步跟手；色相是偏移曲线，整体旋转不留接缝。",
    "stack-denoise": "把连拍的 N 张作为图层，平均或中值合成一张：噪点按 √N 衰减，中值还能抹掉移动的路人。带平移对齐。",
    "curves-presets": "26 个常用曲线形状做成菜单：影调、偏色、色相旋转、按色相定向。点一下挂到图层，和对话框同一条活滤镜，撤得掉也能接着改。",
    "selection": "右键任意图层，把它转成当前选区：Gray / R / G / B / Alpha，"
                 "四种组合方式，可反相。",
    "channel": "右键任意图层，把它变成一条灰度 Alpha 通道，可反相、可自定义名。",
    "split": "右键任意图层，一次拆出 R / G / B / Alpha 四条通道，原图层自动隐藏作对照。",
    "hsv": "拆成 H / S / V 三张分量层，每层一条原生曲线，恒等还原。",
    "lch": "同上，换成 CIE LCh 明度 / 彩度 / 色相，感知均匀。",
    "hsl": "GIMP 没有 HSL 分量模式，这个插件精确换算，不拿 HSV 近似。",
    "lab": "a 与 b 合一层、L* 一层，调 a 只动 a、调 b 只动 b。",
    "hsi": "I 借不到任何分量模式，三个分量合进一层、三条曲线各管一个。",
    "frequency": "低频管影调、高频管细节，叠起来就是原图；半径决定分界。",
    "channel-smooth": "从蓝通道突变找出痘印色斑自动磨掉，平坦皮肤不动；半径和蒙版都可编辑。",
    "smart-smooth": "YCrCb 认出皮肤再磨局部纹理，背景不动，眉眼有护栏；蒙版半径都能继续改。",
    "surface-blur": "双边滤波保边磨皮：抹平皮肤留住眉眼，默认只磨皮肤，半径和边缘保护都能改。",
    "texture-restore": "磨完皮叠回细纹理防塑料脸：毛孔留下、痘印压掉，两张蒙版和滤镜都能改。",
    "three-band": "拆成低频色调、中频光影、高频细节，叠回严格等于原图；中频白笔提亮黑笔压暗。",
    "highpass-sharpen": "复制层 + 高通 + 叠加，只锐边缘不动平坦区；蒙版保护皮肤只锐五官发丝。",
    "dodge": "提亮 / 压暗两条曲线压在黑蒙版下：涂到哪里动哪里。",
    "grey": "一层 50% 灰、柔光下恒等；白笔提亮、黑笔压暗、灰盖回去。",
    "observe": "六种观察层各一个菜单项：黑白、陡峭曲线、波浪曲线、饱和度、阈值、海报化。",
    "histogram-scope": "九个色彩空间同一张图切着看分布、读桶里的颜色；勾上编辑，拖直方图下方的黑白灰三角就能直接改图层的色阶，落在同一条可再编辑的滤镜上（XYZ 只读）。",
    "luminosity": "按亮度切七刀：亮部/暗部各 3 档 + 中间调，双击通道即变选区。",
    "ai-inpaint": "框一块地方、写一句提示词，交给本机 ComfyUI 重画，结果当新图层贴回原位。",
    "ai-expand": "把画布往外扩一圈，让 AI 把新长出来的地方画满，原图一个像素都不动。",
    "ai-upscale": "放大网络把图层放大 2~4 倍：放大的是细节，不是插值出来的糊。",
    "ai-frequency": "结构同高低频，两层的内容换成一张已经修过一遍的参考图。",
    "ai-dodge": "两条曲线的蒙版按参考图的差值预先涂好七成，打开就能继续补。",
    "ai-grey": "灰层不再是平的 128：按参考图反解出偏移，已做一轮中性灰。",
    "cutout": "两条路：AI（RMBG）连发丝一起抠，本地版从四边泛洪吃纯色背景。",
    "select-subject": "AI 认出主体后按连通域拆实例：一个主体一层；两人重叠时改用选区指认。",
    "refine": "选区做完了边还是糊的：六根滑杆 + 实时预览，把边缘收干净。",
    "bg-eraser": "纯色背景按颜色一次擦掉：容差按每通道差几级给刻度，只擦连到边框的那片。",
    "bg-eraser": "纯色背景按颜色一次擦掉：容差按每通道差几级给刻度，只擦连到边框的那片。",
    "warp": "点几个钉子拖住画面走：钉子之间平滑过渡，圈外一个字节都不动。",
    "vanishing-point": "拖一个四边形标出透视平面：网格朝消失点收敛，能把图贴上去、也能拉正。",
    "mesh-warp": "盖一张贝塞尔网格：拖交点改形状，选中交点拖把手把网格线弯成曲线。",
    "lens-correction": "畸变 / 暗角 / 色差三项一个对话框：k1 去桶形、暗角压边、"
                       "红蓝各挪几个像素修紫边，一次重采样。",
    "clarity-dehaze": "清晰度推中频局部对比、去朦胧用暗通道先验反解大气散射，"
                      "两组参数一个算子。",
    "split-tone": "暗部亮部各用一个色轮染色，平衡挪分界、过渡控软硬；"
                  "同明度染色不改明暗，黑白仍是黑白。",
    "sky-replace": "顶边泛洪认天空，换上新天空后补边缘去污、影调匹配、前景重打光；"
                   "蒙版存成通道随时改。",
    "alpha-curves": "把颜色通道写进 alpha，再接一条三个控制点的平滑曲线："
                    "挂上去先拉满，往下拖即成形状。",
    "color-range": "色彩范围的定制对话框：选什么颜色，下面就只显示那种颜色的参数，"
                   "高光 192 / 阴影 64 / 中间调 64–192 各自归位。",
    "channel-to-mask": "选中通道面板里的一条通道，右键图层就把它挂成图层蒙版："
                       "多选图层一次挂齐，可反相。",
    "max-min": "形态学的最大值（膨胀）与最小值（腐蚀）：扩边、收边、去亮点暗点，"
               "半径 1–100、方形或圆盘可选。",
    "layer-style": "十个 PS 图层样式效果全挂在一条活滤镜上：投影在外、内阴影在内，"
                   "重开对话框改的还是同一条。",
    "export-lut": "把图层上挂着的一串非破坏滤镜整个烘成一个 .cube：给视频、给别的图、"
                  "给别的软件，17³ / 33³ / 65³ 三档精度。",
    "black-white": "PS 的黑白：六个色相滑块加权转灰，13 个预设 + 自定，可着色；"
                   "着色走编码域 SetLum，不是「灰度×颜色」。",
    "channel-mixer": "PS 的通道混合器：每路输出 = R/G/B 加权和 + 常数，单色一组系数转灰，"
                     "六个官方预设逐位对齐。",
    "photo-filter": "PS 的照片滤镜：滤镜色在 XYZ 里按密度叠加，18 个预设 + 自定，"
                    "保留明度默认开。",
    "convert": "通道、选区、蒙版、路径四者两两互转，十二个方向各一个菜单项、点一下"
               "就完事，不弹参数框；另加一条路径 / 矢量图层转位图。",
    "tricks": "六个图层配方：红外、线稿、漂白、柔光、矢量插画、褪色胶片。"
              "每一步都是复制层上的非破坏滤镜，关掉眼睛就复原。",
    "levels": "PS 版式的色阶：三个输入框压在直方图上、两个输出框压在渐变条上，"
              "拖三角不改滑块。RGB 之外还铺到 Lab / LCh / HSL / HSB / HSI / HSY / "
              "CMYK 七个空间，共 8 个入口。",
}

TAG_EN = {"曲线": "Curves", "调色": "Color", "磨皮": "Retouching", "工具": "Tools",
          "锐化": "Sharpen", "选区": "Selection",
          "通道": "Channels", "蒙版": "Mask", "转换": "Convert", "AI": "AI",
          "观察": "Inspect", "变形": "Distort", "图层": "Layer",
          "影调": "Tone", "合成": "Composite", "降噪": "Denoise"}

TITLE_EN = {
    "color-equalizer": "Color Equalizer (UI)",
    "cmyk-primary-correction": "Selective Color (UI)",
    "hue-saturation": "Hue/Saturation (UI)",
    "hsl-bands": "HSL 8 Bands (UI)",
    "gradient-map": "Gradient Map (UI)",
    "gradient-editor": "Gradient Editor",
    "agx": "AgX (UI)",
    "replace-color": "Replace Color (UI)",
    "combo": "Combo…",
    "pixel-value-mask": "Pixel Value Masks (UI)",
    "blend-range-curve": "Blend Range Curve (UI)",
    "point-color": "Point Color (UI)",
    "apply-image": "Apply Image (UI)",
    "calculations": "Calculations (UI)",
    "ring-palette": "Ring Palette",
    "super-palette": "Super Palette",
    "curves": "Curves (UI)",
    "stack-denoise": "Stack Denoise",
    "curves-presets": "Curve presets",
    "ai-inpaint": "AI Inpaint",
    "ai-expand": "AI Expand (Outpaint)",
    "ai-upscale": "AI Upscale",
    "frequency": "Frequency Separation",
    "ai-frequency": "Frequency Separation (AI prep)",
    "ai-dodge": "Dodge & Burn (AI prep)",
    "ai-grey": "Neutral Grey (AI prep)",
    "channel-smooth": "Channel Smooth",
    "smart-smooth": "Smart Skin Smooth",
    "surface-blur": "Surface Blur",
    "texture-restore": "Texture Restore",
    "three-band": "Three-band Separation",
    "highpass-sharpen": "High-pass Sharpen",
    "dodge": "Dodge & Burn",
    "grey": "Neutral Grey",
    "observe": "Inspection Layers",
    "histogram-scope": "Histogram Scope",
    "filter-graph": "Filter Stack Graph",
    "color-scope": "Color Scope (Lab cloud)",
    "cutout": "Cut Out / Remove Background",
    "select-subject": "Select Subject (AI)",
    "refine": "Select and Mask",
    "bg-eraser": "Background Eraser",
    "bg-eraser": "Background Eraser",
    "warp": "Puppet Warp (UI)",
    "mesh-warp": "Free Transform (Mesh, UI)",
    "lens-correction": "Lens Correction (UI)",
    "clarity-dehaze": "Clarity & Dehaze (UI)",
    "split-tone": "Split Toning (UI)",
    "sky-replace": "Sky Replace",
    "vanishing-point": "Vanishing Point",
    "luminosity": "Luminosity Masks",
    "alpha-curves": "Alpha Curves (UI)",
    "color-range": "Color Range (UI)",
    "channel-to-mask": "Channel to Mask",
    "max-min": "Max / Min (UI)",
    "convert": "Convert",
    "layer-style": "Layer Style",
    "export-lut": "Export 3D LUT",
    "black-white": "Black & White (UI)",
    "channel-mixer": "Channel Mixer (UI)",
    "photo-filter": "Photo Filter (UI)",
    "tricks": "Tricks",
    "levels": "Levels (UI)",
}

BRIEF_EN = {
    "color-scope": "Move every pixel into CIELAB and draw a rotatable 3-D point cloud: the skewed box is the sRGB gamut, clusters are named with their share of the image.",
    "filter-graph": "Draw the layer's live filters as a chain: operator, parameters you actually changed, blend mode and opacity; disabled filters are dashed.",
    "cmyk-primary-correction": "Selective Color like Photoshop's: nine colour bands each keep their own C/M/Y/K, four sliders at a time, with a dot on the cells you changed.",
    "color-equalizer": "A darktable Color Equalizer clone: three stacked strips with per-channel backdrops (diagonal hue rainbow; saturation fading from neutral gray to full chroma; lightness from black to bright), eight nodes each for hue / saturation / lightness, a node-placement slider and an eyedropper that aligns a node to the picked hue; backed by lb:lch-pull.",
    "hue-saturation": "One global H/S/L set plus six hue ranges, one at a time, with a hue ring that shows the combined result.",
    "hsl-bands": "The RAW editor's HSL panel: eight hue bands (red, orange, yellow, green, cyan, blue, purple, magenta) each keeping their own hue / saturation / luminance, one band at a time, with a hue strip that previews the combined result.",
    "gradient-map": "A non-destructive Gradient Map: reads GIMP's own gradient list (built-in and user gradients), previews each as a small strip, and attaches the selected gradient as a re-editable live filter; luminance source / interpolation / strength / reverse, with the stops stored in the filter for the XCF.",
    "gradient-editor": "A Photoshop-style gradient editor: colour stops below the bar and opacity stops above it — click the bar to add, drag to move, double-click to recolour, right-click or Delete to remove; checkerboard preview, load a GIMP gradient as a starting point, and save straight into GIMP's user gradients folder as a native .ggr while refreshing the gradient list.",
    "agx": "Blender / darktable-style AgX tone mapping: primaries inset → per-channel log exposure + S-curve (toe / linear / shoulder) → saturation and hue restoration → outset; highlights roll off smoothly without the colour skew of per-channel curves, as a live non-destructive filter.",
    "replace-color": "Photoshop-style Replace Color: a soft CIELAB selection around a sampled colour (fuzziness with smoothstep falloff), then hue rotation, saturation scaling and lightness shifts only inside that selection; the dialog swatch shows sample → result, as a live non-destructive filter.",
    "combo": "A one-click panel of common GIMP actions: layer, selection, mask, transform, image and colour — 55 buttons in six groups, each an undo group.",
    "pixel-value-mask": "Flood-level (waterline) pixel-value masks with a TK9-style UI: luminosity, channels, hue, saturation, vibrance and alpha, a second-mask calculator and four outputs — uses black/white points and smoothstep, not TK9's power-of-x multiplication.",
    "blend-range-curve": "Blend Range Curve: inspired by Affinity's curve-based Blend Ranges. The horizontal axis is the source tone and the vertical axis is visibility; Photoshop's four sliders are just one polyline special case, and Smooth mode evaluates the shared monotone cubic spline kernel. First release is Source-only (single curve).",
    "point-color": "RAW-editor Point Color: pick one colour, select similar pixels with independent hue / saturation / lightness range windows (0…100 each) and smoothness, then shift hue / saturation / lightness only inside that selection; the dialog swatch shows sample → result, as a live non-destructive filter.",
    "apply-image": "A Photoshop-layout Apply Image plug-in: source image / layer / channel (with invert) → blend mode / opacity / scale & offset (Add and Subtract only) → mask from a third image → write back to the current layer or to a new grey layer; cross-image and cross-layer, result lands in pixels — unlike the single-layer lb:apply-image operator.",
    "calculations": "A Photoshop-layout Calculations plug-in: each of the two sources picks image / layer / channel / invert, then the blended result goes to a selection, a new alpha channel, a grey layer or the layer alpha, optionally loading it as the selection too — unlike the single-layer lb:calculations operator.",
    "ai-expand": "Grow the canvas and let AI paint the new band; not one original pixel moves.",
    "ai-upscale": "2–4× with a real upscaler network: new detail, not interpolation.",
    "ring-palette": "A colour wheel you can click anywhere on to get a whole family; rotate it by dragging to change the colour scheme.",
    "super-palette": "A dockable colour panel: pick a base colour and it lays out a whole family; click a swatch to set the foreground colour.",
    "curves": "Seven colour spaces with one arbitrary curve each (Lab / LCh / HSV / HSB / HSI / HSY / CMYK) plus LCh Pull — eight entries; the custom editor previews as you drag and the canvas follows. Hue is an offset curve, so the whole ring rotates without a seam. HSI and HSY have no babl format and are computed straight from RGB.",
    "stack-denoise": "Average or median a burst of frames into one layer: noise falls by √N, the median also erases moving subjects. Includes translation alignment.",
    "curves-presets": "26 common curve shapes as menu items: tone, tint, hue rotation, by hue. One click attaches the same live filter the dialog edits — undoable, still tweakable.",
    "selection": "Right-click any layer and turn it into the current selection: "
                 "Gray / R / G / B / Alpha, four combine modes, optional invert.",
    "channel": "Right-click any layer and turn it into a grayscale alpha channel — "
               "invertible, with a custom name.",
    "split": "Right-click any layer and get R / G / B / Alpha as four channels at "
             "once; the source layer hides itself for reference.",
    "hsv": "Splits into H / S / V component layers, one native curve each, restored "
           "bit-exactly.",
    "lch": "The same idea in CIE LCh: perceptual lightness, chroma and hue.",
    "hsl": "GIMP has no HSL component mode, so this converts exactly instead of "
           "approximating with HSV.",
    "lab": "a and b share one layer and L* gets its own — curve a and only a moves.",
    "hsi": "No component mode fits HSI, so all three share one layer with three "
           "curves.",
    "frequency": "Low frequency carries tone, high frequency carries detail; stacked "
                 "they rebuild the original.",
    "channel-smooth": "Finds blemishes from blue-channel breaks and smooths them; flat skin is untouched and both the blur radius and mask stay editable.",
    "smart-smooth": "Detects skin in YCrCb, smooths local texture on it, leaves the background alone and protects large features; blur radius and mask stay editable.",
    "surface-blur": "Edge-preserving bilateral smoothing: evens out skin while keeping eyes and brows; skin-only by default, radius and edge protection stay editable.",
    "texture-restore": "Adds fine texture back after smoothing to avoid a plastic look: pores kept, blemishes suppressed; both masks and all filters stay editable.",
    "three-band": "Splits into low tone, mid light-and-shade and high detail layers that recombine exactly to the original; paint the mid layer to fix lighting without touching colour or pores.",
    "highpass-sharpen": "Duplicate layer + high pass + overlay: sharpens only edges while flat areas stay untouched; a mask protects already-smoothed skin and limits sharpening to features and hair.",
    "dodge": "Two curves, one lightening and one darkening, under a black mask — "
             "paint where you want them.",
    "grey": "A 50% grey layer is identity under soft light: white brush lightens, "
            "black darkens, grey paints it back.",
    "observe": "Six inspection layers, one menu item each: black & white, steep "
               "curves, wave curves, saturation, threshold, posterize.",
    "histogram-scope": "One picture, nine colour spaces: RGB, HSV, HSL, HSI, HSY, "
                       "Lab, LCh, XYZ and CMYK. Hover a bin to read the pixels' "
                       "average colour; switch on Edit and drag the black/grey/"
                       "white handles to edit Levels on the layer — committed to "
                       "one re-editable filter (XYZ is read-only).",
    "luminosity": "Seven channels cut by luminance: three lights, three darks and "
                  "midtones — double-click one to load it as a selection.",
    "cutout": "Two routes: AI (RMBG) keeps hair and fur, the local one "
              "flood-fills a plain background from the border.",
    "select-subject": "AI finds the subject area, then connected components "
                      "split it into one masked layer each; overlapping people "
                      "use a selection instead.",
    "refine": "The selection is done but the edge is mush: six sliders and a "
              "live preview to clean it up.",
    "bg-eraser": "Erase a plain background by colour in one pass; only what "
                 "touches the border goes, so same-coloured spots inside the "
                 "subject survive.",
    "bg-eraser": "Erase a plain background by colour in one pass; only what "
                 "touches the border goes, so same-coloured spots inside the "
                 "subject survive.",
    "warp": "Drop a few pins and drag the picture with them: smooth in between, "
            "and byte-for-byte untouched outside the falloff.",
    "mesh-warp": "Lay a Bezier grid on the layer: drag the points to reshape it, "
                 "select a point and drag its handles to bend the grid lines.",
    "lens-correction": "Distortion, vignetting and lateral CA in one dialog: k1 "
                       "removes barrel, the vignette darkens the border, and red / "
                       "blue shift a few pixels to kill fringes — one resample.",
    "clarity-dehaze": "Mid-frequency local contrast and dark-channel dehazing: the "
                      "two Camera Raw sliders that fix flat, hazy pictures.",
    "split-tone": "Tint shadows and highlights with two colour wheels; balance "
                  "moves the split and blending softens the transition. Same-value "
                  "tinting leaves the lightness structure intact.",
    "sky-replace": "Flood-fill the sky from the top edge, drop a new one in, then "
                   "fix the three places that give a composite away: the halo, the "
                   "tone, and the light on the foreground.",
    "vanishing-point": "Mark a perspective plane on the picture: the grid "
                     "converges to the vanishing points, and you can paste "
                     "into it or rectify it flat.",
    "ai-inpaint": "Frame an area, write what should be there, and a local ComfyUI "
                  "redraws it — the answer comes back as a new masked layer.",
    "ai-frequency": "Same structure as Frequency Separation, but both layers carry a "
                     "reference that was already retouched once.",
    "ai-dodge": "Both curve masks come pre-painted to 70% of the measured difference, "
                "so the dodging is already started.",
    "ai-grey": "The grey layer is no longer flat 128: the offset is solved from the "
               "reference, so one neutral-grey pass is already done.",
    "alpha-curves": "Writes a colour channel into alpha, then a smooth three-point "
                    "curve — pull it up to fill, drag down to shape.",
    "color-range": "A custom Colour Range dialog: pick what to target and only that "
                   "target's parameters appear.",
    "channel-to-mask": "Pick a channel in the Channels dock, right-click a layer and "
                       "it becomes that layer's mask — several layers at once, "
                       "invertible.",
    "max-min": "Morphological maximum (dilate) and minimum (erode): grow or shrink a "
               "mask, kill specks, radius 1–100, square or disc.",
    "layer-style": "Ten Photoshop layer effects on one live filter: shadows below, "
                   "inner effects above — reopening the dialog edits the same filter.",
    "export-lut": "Bakes the layer's whole non-destructive filter stack into one .cube — "
                  "for video, for other images, for other software.",
    "black-white": "Photoshop's Black & White: six hue weights, 13 presets, optional tint — "
                   "the tint is an encoding-domain SetLum, not grey × colour.",
    "channel-mixer": "Photoshop's Channel Mixer: each output is a weighted R/G/B sum plus a "
                     "constant, six presets copied from Adobe's published table.",
    "photo-filter": "Photoshop's Photo Filter: the filter colour multiplied in XYZ at a chosen "
                    "density, 18 presets, preserve luminosity on by default.",
    "tricks": "Six layer recipes no single adjustment can make: infrared, line art, bleach "
              "bypass, Orton glow, poster illustration, faded film — every step a live "
              "filter on a duplicated layer.",
    "convert": "Channels, selections, layer masks and paths, all twelve directions as one-click "
                "menu items with no dialog.",
    "levels": "The classic Levels layout — three input boxes above the histogram, two output "
               "boxes above the gradient, triangular handles instead of sliders — built once "
               "and spread across eight colour spaces: RGB plus Lab, LCh, HSL, HSB, HSI, HSY "
               "and CMYK, 16 menu entries in all.",
}

AREA_EN = {"图层转换": "Convert", "Mask": "Mask", "Retouch 修饰": "Retouch",
           "Layer": "Layer", "Tricks 花招": "Tools",
           "AI": "AI", "Color": "Color", "Tools": "Tools",
           "Curves": "Curves", "Observe": "Observe", "Distort": "Distort",
           "Blend": "Blend"}

DEPS_NOTE_EN = {
    "ai-inpaint": "No operator modules and nothing to compile: the pixels are painted "
                  "by Stable Diffusion inside your own ComfyUI, and the plug-in only "
                  "crops, posts over HTTP and pastes back. It needs "
                  "<code>ai_client.py</code> and <code>prompt_tools.py</code> from "
                  "<code>plugin/_shared/</code> (inside the download) plus a running "
                  "ComfyUI — if there is none, the <b>AI Environment…</b> menu entry "
                  "installs and starts one, and the installer ships in the "
                  "<code>ai-setup/</code> folder of this zip.",
    "ai-frequency": "Only GIMP's own <code>gegl:gaussian-blur</code> and "
                    "<code>gegl:high-pass</code> — no extra operator modules. It does "
                    "need <code>retouch_prep.py</code>, <code>retouch_math.py</code> "
                    "and <code>ai_client.py</code> from <code>plugin/_shared/</code>, "
                    "and they are inside the download.",
    "ai-dodge": "Only GIMP's own <code>gimp:curves</code> — no extra operator modules. "
                "It does need <code>retouch_prep.py</code>, <code>retouch_math.py</code> "
                "and <code>ai_client.py</code> from <code>plugin/_shared/</code>, and "
                "they are inside the download.",
    "ai-grey": "No operator modules at all: it writes pixels into the buffer and uses "
               "GIMP's own soft-light mode. It does need <code>retouch_prep.py</code> "
               "and <code>retouch_math.py</code> from <code>plugin/_shared/</code>, "
               "already included.",
    "grey": "No dependency on this project's operators: it only writes pixels into "
            "the buffer and uses GIMP's own soft-light mode. Install the plug-in and "
            "it works.",
    "selection": "No dependency on this project's operators: it reads layer bytes "
                 "directly (a C-level array slice, about 4 ms for one megapixel) and "
                 "only calls GIMP's own selection PDB.",
    "channel": "No dependency on this project's operators: it reads layer bytes "
               "directly and only calls GIMP's own channel PDB.",
    "split": "No dependency on this project's operators: the layer is read "
             "once and sliced per component; only GIMP's own channel PDB is "
             "used.",
    "sky-replace": "No dependency on this project's operators: the whole thing is "
                   "flood fill, channel I/O and layer work through GIMP's own PDB. "
                   "It does need <code>sky_math.py</code> and <code>mask_io.py</code> "
                   "from <code>plugin/_shared/</code> — the zip already carries them.",
    "clarity-dehaze": "Uses this project's own <code>lb:clarity-dehaze</code> "
                      "operator (GIMP 3 ships nothing equivalent — "
                      "<code>gegl:unsharp-mask</code> is high-frequency "
                      "sharpening, not mid-frequency contrast). The module is "
                      "inside the plug-in zip — drop it into the GEGL module "
                      "folder.",
    "lens-correction": "Uses this project's own <code>lb:lens-correction</code> "
                       "operator (GIMP 3 only ships <code>gegl:lens-distortion</code>, "
                       "which has no vignette and no CA). The module is inside the "
                       "plug-in zip — drop it into the GEGL module folder.",
    "max-min": "Uses this project's own lb:max-min operator, because GIMP 3 no "
               "longer ships dilate / erode. The module is inside the plug-in "
               "zip — drop it into the GEGL module folder.",
    "export-lut": "No operator modules and nothing to compile: it only drives GIMP's "
                  "own layer-filter API (duplicate the image, merge each filter, read "
                  "the pixels) and writes the .cube text format itself. Installing the "
                  "plug-in is enough; <code>lb:color-lookup</code> is only needed if "
                  "you want to load the result back to compare.",
}

AREA = {"selection": "图层转换", "channel": "图层转换", "split": "图层转换",
        "convert": "图层转换",
        "cmyk-primary-correction": "Color",
        "hue-saturation": "Color",
        "hsl-bands": "Color",
        "gradient-map": "Color",
        "gradient-editor": "Tools",
        "agx": "Color",
        "replace-color": "Color",
        "point-color": "Color",
        "combo": "Tools",
        "pixel-value-mask": "Mask",
        "blend-range-curve": "Mask",
        "apply-image": "Blend",
        "calculations": "Blend",
        "color-equalizer": "Color",
        "layer-style": "Layer",
        "ai-inpaint": "AI",
        "ai-expand": "AI",
        "ai-upscale": "AI",
        "cutout": "Mask",
        "select-subject": "Mask",
        "refine": "Mask",
        "bg-eraser": "Mask",
        "bg-eraser": "Mask",
        "warp": "Distort",
        "mesh-warp": "Distort",
        "lens-correction": "Distort",
        "clarity-dehaze": "Color",
        "split-tone": "Color",
        "sky-replace": "Blend",
        "vanishing-point": "Distort",
        "alpha-curves": "Mask", "color-range": "Mask",
        "channel-to-mask": "Mask", "max-min": "Mask",
        # 曲线：单条曲线的 UI 版 + 五个空间的拆分曲线，菜单里都在 Curves 下。
        "curves": "Curves",
        "stack-denoise": "Tools",
        "curves-presets": "Curves",
        "hsv": "Curves", "lch": "Curves", "hsl": "Curves",
        "lab": "Curves", "hsi": "Curves",
        "luminosity": "Mask",
        "super-palette": "Tools",
        "ring-palette": "Tools",
        "filter-graph": "Tools",
        "export-lut": "Tools",
        "observe": "Observe", "color-scope": "Observe",
        "histogram-scope": "Observe",
        "black-white": "Color",
        "channel-mixer": "Color",
        "photo-filter": "Color",
        "levels": "Color",
        "tricks": "Tools"}

DEPS = {
    "cmyk-primary-correction": ["lb:cmyk-primary-correction"],
    "hue-saturation": ["lb:hue-saturation"],
    "hsl-bands": ["lb:hsl-bands"],
    "gradient-map": ["lb:gradient-map"],
    "gradient-editor": [],
    "agx": ["lb:agx"],
    "replace-color": ["lb:replace-color"],
    "point-color": ["lb:point-color"],
    "combo": [],
    "pixel-value-mask": [],
    "blend-range-curve": [],
    "apply-image": [],
    "calculations": [],
    "color-equalizer": ["lb:lch-pull"],
    "ai-inpaint": [],
    "ai-expand": [],
    "ai-upscale": [],
    "cutout": [],
    "select-subject": [],
    "refine": [],
    "bg-eraser": [],
    "bg-eraser": [],
    "warp": [],
    "mesh-warp": [],
    "lens-correction": ["lb:lens-correction"],
    "clarity-dehaze": ["lb:clarity-dehaze"],
    "split-tone": ["lb:color-grading"],
    "sky-replace": [],
    "vanishing-point": [],
    "hsv": ["lb:hsv-dual", "lb:hsv-compose", "gimp:curves"],
    "lch": ["lb:lch-dual", "lb:lch-compose", "gimp:curves"],
    "hsl": ["lb:hsl-dual", "lb:hsl-compose", "gimp:curves"],
    "lab": ["lb:lab-dual", "lb:lab-compose", "gimp:curves"],
    "hsi": ["lb:hsi-dual", "lb:hsi-compose"],
    "frequency": ["gegl:gaussian-blur", "gegl:high-pass"],
    "channel-smooth": ["gegl:gaussian-blur", "channel_smooth_math.py"],
    "smart-smooth": ["gegl:gaussian-blur", "smart_smooth_math.py"],
    "surface-blur": ["gegl:bilateral-filter", "surface_blur_math.py"],
    "texture-restore": ["gegl:gaussian-blur", "gegl:high-pass", "texture_restore_math.py"],
    "three-band": ["three_band_math.py"],
    "highpass-sharpen": ["gegl:high-pass", "highpass_sharpen_math.py"],
    "dodge": ["gimp:curves"],
    "grey": [],
    "observe": [],
    "luminosity": [],
    "ai-frequency": ["gegl:gaussian-blur", "gegl:high-pass"],
    "ai-dodge": ["gimp:curves"],
    "ai-grey": [],
    "alpha-curves": ["lb:channel-range-to-alpha", "gimp:curves"],
    "color-range": ["lb:color-mask-select"],
    "channel-to-mask": [],
    "max-min": ["lb:max-min"],
    "curves": ["lb:lab-curves", "lb:lch-curves", "lb:hsv-curves",
               "lb:hsb-curves", "lb:hsi-curves", "lb:hsy-curves",
               "lb:cmyk-curves", "lb:lch-pull"],
    "curves-presets": ["lb:lab-curves", "lb:lch-curves", "lb:lch-pull"],
    "convert": [],
    "layer-style": [],
    "export-lut": [],
    "filter-graph": [],
    "color-scope": ["scope_math.py", "mask_io.py"],
    "split": [],
    "black-white": ["lb:rgb-domain-grayscale"],
    "channel-mixer": ["lb:channel-mixer-plus"],
    "photo-filter": ["lb:xyz-multiply"],
    "levels": ["lb:levels", "lb:lab-levels", "lb:lch-levels", "lb:hsl-levels",
               "lb:hsb-levels", "lb:hsi-levels", "lb:hsy-levels", "lb:cmyk-levels"],
    "tricks": ["lb:lab-levels", "lb:hue-saturation",
               "lb:color-temperature-tint", "lb:vibrance",
               "gimp:posterize", "gegl:gaussian-blur"],
}

DEPS_NOTE = {
    "ai-expand": "不依赖任何自研算子，也不用编译：扩出来的那一圈由你自己那台 ComfyUI "
                 "画，插件负责算蒙版、补边、发 HTTP、贴回。需要 <code>plugin/_shared/"
                 "</code> 里的 <code>ai_client.py</code> / <code>comfy_ui.py</code> / "
                 "<code>mask_io.py</code>（下载包里带上了），以及一个在跑的 ComfyUI——"
                 "没有的话菜单里的 <b>AI 环境…</b> 可以一键装。",
    "ai-upscale": "不依赖任何自研算子，也不用编译：放大走 ComfyUI 自带的 "
                  "<code>UpscaleModelLoader</code> / <code>ImageUpscaleWithModel</code>，"
                  "只需要 <code>models/upscale_models/</code> 里有一个权重（4x-UltraSharp "
                  "64 MB）。补权重跑一次 <code>tools/setup_comfy.py --only upscale</code>。",
    "ai-inpaint": "不依赖任何自研算子，也不用编译：像素由你自己那台 ComfyUI 里的 "
                  "Stable Diffusion 画，插件只负责裁图、发 HTTP、贴回。需要 "
                  "<code>plugin/_shared/</code> 里的 <code>ai_client.py</code> 与 "
                  "<code>prompt_tools.py</code>（下载包里带上了），以及一个在跑的 "
                  "ComfyUI——没有的话菜单里的 <b>AI 环境…</b> 可以一键装、一键起，"
                  "安装器就在这个包的 <code>ai-setup/</code> 目录里。",
    "grey": "不依赖任何自研算子：只往缓冲区里写像素，用 GIMP 自己的柔光混合模式。"
            "装了插件就能用。",
    "selection": "不依赖任何自研算子：直接读图层字节（array 的 C 级切片，"
                 "100 万像素约 4 毫秒），只调 GIMP 自己的选区 PDB。",
    "channel": "不依赖任何自研算子：直接读图层字节，只调 GIMP 自己的通道 PDB。",
    "split": "不依赖任何自研算子：读一次图层数据后按分量切片，只调 GIMP 自己的通道 PDB。",
    "channel-to-mask": "不依赖任何自研算子：只读通道像素、只调 GIMP 自己的蒙版 PDB。",
    "convert": "不依赖任何自研算子：十二个方向都只调 GIMP 自己的通道、选区、蒙版、路径 PDB（位图那条读的是图层自己的渲染）。",
    "ai-frequency": "只用 GIMP 自带的 <code>gegl:gaussian-blur</code> 与 "
                    "<code>gegl:high-pass</code>，不需要额外的算子模块。但要 "
                    "<code>plugin/_shared/</code> 里的 <code>retouch_prep.py</code>、"
                    "<code>retouch_math.py</code>、<code>ai_client.py</code>——"
                    "下载包里已经带上了。",
    "ai-dodge": "只用 GIMP 自带的 <code>gimp:curves</code>，不需要额外的算子模块。"
                "但要 <code>plugin/_shared/</code> 里的 <code>retouch_prep.py</code>、"
                "<code>retouch_math.py</code>、<code>ai_client.py</code>——"
                "下载包里已经带上了。",
    "ai-grey": "不依赖任何算子模块：只往缓冲区写像素，用 GIMP 自己的柔光模式。"
               "但要 <code>plugin/_shared/retouch_prep.py</code> 与 "
               "<code>retouch_math.py</code>——下载包里已经带上了。",
    "sky-replace": "不依赖任何自研算子：分割走 GIMP 自己的相似选区，蒙版与通道读写"
                   "也全用 GIMP 的 PDB。但要 <code>plugin/_shared/</code> 里的 "
                   "<code>sky_math.py</code>、<code>mask_io.py</code>——"
                   "下载包里已经带上了。",
    "clarity-dehaze": "用本项目自己的算子 <code>lb:clarity-dehaze</code>"
                      "（GIMP 3 没有清晰度 / 去朦胧的等价物；"
                      "<code>gegl:unsharp-mask</code> 是高频锐化，不是中频对比）。"
                      "插件包里已附带这个模块，按 readme 放进 GEGL 模块目录即可。",
    "lens-correction": "用本项目自己的算子 <code>lb:lens-correction</code>（GIMP 3 只带"
                      " <code>gegl:lens-distortion</code>，只管畸变、没有暗角与色差）。"
                      "插件包里已附带这个模块，按 readme 放进 GEGL 模块目录即可。",
    "max-min": "用本项目自己的算子 lb:max-min（GIMP 3 已不带 dilate / erode）。"
               "插件包里已附带这个模块，按 readme 放进 GEGL 模块目录即可。",
    "export-lut": "不依赖任何自研算子，也不用编译：只调 GIMP 自己的图层滤镜 API"
                  "（复制图像、merge 滤镜、读像素），再按 .cube 的文本格式写文件。"
                  "装了插件就能用；读回来验证时才需要 <code>lb:color-lookup</code>。",
}

PAGES.append(dict(
    key='curves',
    slug='curves',
    title='曲线（Curves，UI）',
    tag=('调色', 't-curves'),
    count='八个空间',
    menu='SuperMrWang → Curves → LAB / LCh / HSV / HSB / HSI / HSY / CMYK / LCh Pull (UI)…',
    menus=['SuperMrWang → Curves → LAB / LCh / HSV / HSB / HSI / HSY / CMYK / LCh Pull (UI)…'],
    menus_en=['SuperMrWang → Curves → LAB / LCh / HSV / HSB / HSI / HSY / CMYK / LCh Pull (UI)…'],
    pdb='lb-plugin-curves-lab(image, drawable, curves, output)',
    lede="""色阶只有三个点，曲线是任意形状——所以曲线才是调色的第一入口。本项目已经有
       六个色彩空间的<b>色阶</b>家族，却一条<b>曲线</b>都没有：这是这套算子最明显的缺口。
       GIMP 3 自带 <code>gegl:curves</code>，但它只有复合通道与单色通道两档，给不了
       Lab 的 a/b 轴，也给不了 LCh 的彩度与色相。这里补齐八个空间，一条内核；其中 HSI / HSY 没有 babl 格式，算子在 RGB 域直接计算。""",
    body="""<div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>一个内核，八个空间</h3><span class="pill">common/curve.h</span></div>
      <p><code>lb:lab-curves</code> / <code>lch-curves</code> / <code>hsv-curves</code> /
         <code>hsb-curves</code> / <code>hsi-curves</code> / <code>hsy-curves</code> /
         <code>cmyk-curves</code> / <code>lch-pull</code> 共用同一份曲线内核：控制点解析、单调三次插值、1024 点
         LUT、采样。每个算子只负责声明 babl 格式与分量量程。</p>
      <p>量程按 babl 的真实内部单位走，这一条踩过坑：<code>CIE LCH(ab) float</code> 是
         物理量（L 0–100、C 0–132、h 0–360），而 <code>HSVA</code> 与 <code>CMYKA</code>
         内部是 <b>0–1</b>。照 <code>color-levels.h</code> 的属性量程去写，HSV 的色相
         偏移会完全不动——因为写回去的 18 被当成 18 个整圈。</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>为什么是单调三次，不是样条</h3></div>
      <p>自然样条与 Catmull-Rom 在控制点之间会<b>过冲</b>：画一条「先陡后平」的曲线，
         样条会在平台段打出一个比控制点还亮的包。落在明度上是灰阶断层，落在 a/b 上就是
         中性灰附近冒出一圈本不存在的色光。</p>
      <p>这里用 Fritsch–Carlson：每一对切线被夹进半径 3·|割线| 的圆里，插值就再也
         越不出相邻控制点的上下界。<code>check_curves.py</code> 里专门有一组陡缓曲线
         验证平台段不越界。</p>
    </div>
  </div>

  <div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>色相不是曲线，是偏移曲线</h3><span class="pill">0.5 = 不偏</span></div>
      <p>色相是环形的，这两条路都走不通：照对角线画，首尾映射到不同高度，0° 与 360°
         之间会撞出一条硬接缝；把首尾强行对齐，又做不了整体旋转——而整体旋转恰恰是
         色相最常用的用法。</p>
      <p>所以 LCh 与 HSV / HSB / HSI / HSY 的色相分量改用<b>偏移曲线</b>：横轴是输入色相，纵轴 0.5 表示
         不偏。<b>水平线换高度</b> = 整体旋转（±180°），<b>曲线在中间弯</b> = 只动某几个
         色带。两种用法都天然连续，不存在接缝。偏移量夹在 ±0.5，再多就等价于反着转。</p>
      <p>零彩度像素直接跳过：灰阶没有色相，给它算一个随机角度只会引入噪点。</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>对话框画的 = 算子算的</h3></div>
      <p>曲线编辑器是 Python 自绘的，像素计算全在 GEGL 那一侧。为了让两条路不可能漂移，
         <code>_shared/curve_math.py</code> 按 <code>common/curve.h</code> 逐函数复刻了
         一遍，回归里把同一串控制点喂给两边逐点比对（灰阶 64 级，最大差 ≤ 2 码）。</p>
      <p>改任何一侧都必须同时改另一侧，否则那条对拍会红。</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>预览怎么来的</h3></div>
      <p>GEGL 滤镜是<b>显示层</b>：直接读 drawable 拿到的是没有滤镜的原始像素。所以缩略图
         走「复制图层 → 挂滤镜 → <code>merge_filter</code> 烘焙 → 读像素 → 删副本」，
         整段关掉 undo（临时图层不该出现在用户的历史里）。拖动时按 45 ms 去抖，
         不是为了省算力，是为了别让每秒几十次图层复制把界面拖住。</p>
      <p>主画布另走一条<b>临时预览层</b>：打开对话框就在原图层上方插一份副本，拖曲线时
         改它身上的那条滤镜，画布和缩略图同步更新；取消或关窗就把副本删掉，原图层一个
         字节不动。这一版 GIMP 没有 <code>remove_filter</code>，所以绝不往原图层上
         先挂了再撤——副本可以直接 <code>remove_layer</code>。重开对话框时 <code>copy()</code>
         会带上旧滤镜，两边都先查再改，不会出现同一条曲线叠两遍。</p>
    </div>
  </div>
  <div class="dl primary-dl">
    <div class="dl-head"><h3>平铺所有通道</h3><span class="pill">Tile all channels</span></div>
    <p>Channel 下拉旁边有一个 <b>Tile all channels</b> 复选框。不勾时就是原来的单画布，
       一次画一条；勾上后所有分量各占一格并排铺开（三通道一行，CMYK 2×2），
       每格顶部标着通道名，环形通道与 LCh Pull 还带 <code>(hue shift)</code> /
       <code>(by hue)</code> 提示。L 与 a/b、C 与 H 的相对形状一眼看得见，不用来回切下拉。</p>
    <p>每格<b>直接可编辑</b>：左键点空白处加点、拖点改形状、右键删中间点，端点的横坐标
       锁死在两头，中点夹在相邻两点之间——规则和单画布完全一致。通道下拉在平铺时置灰，
       <b>Reset</b> 则一次复位所有通道。取消勾选回到单通道画布，当前通道停在刚才编辑的
       那一条，形状一个点不丢。</p>
  </div>
  <div class="dl primary-dl">
    <div class="dl-head"><h3>PS 式渐变底板</h3><span class="pill">按分量配色</span></div>
    <p>曲线底板的背景不是一块黑，而是从<b>右下（(1, 0)，最小端）到左上（(0, 1)，最大端）</b>的渐变：
       L / V 黑→白、K 白→黑，Lab 的 a 绿→灰→品红、b 蓝→灰→黄；CMYK 的彩墨和 PS 一样走
       互补色渐变——青↔红、品红↔绿、黄↔蓝，中点过中性灰（起点是补色、终点是墨色），
       K 仍是白→黑；色相与 LCh Pull 是水平的彩虹（横轴就是色相）。渐变轴与对角线垂直，
       沿对角线方向颜色不变；曲线偏离对角线的位置身后是什么颜色，输出就落在什么颜色上，
       不用读刻度也知道拉向了哪一档。</p>
    <p>曲线主线也按分量配色，和 PS 一样调哪个通道就用哪个颜色：CMYK 的 C / M / Y 各用
       青 / 品红 / 黄，K、L、V 与色相用中性白；Lab 的 a 用品红、b 用黄；LCh / HSV / LCh Pull
       的彩度用橙红。主线下面先描一道深色衬底，碰到同色端也不糊；网格线取中灰、参考线
       用暗衬 + 亮芯，深底浅底两头都看得见。单画布与平铺小格用的是同一套配色。</p>
  </div>
  <div class="dl primary-dl">
    <div class="dl-head"><h3>直方图与网格大小</h3><span class="pill">像 PS 一样读分布</span></div>
    <p>底板里还叠着当前分量的<b>直方图剪影</b>：打开对话框时按 babl 的目标格式读图层
       像素，和分量色阶的直方图走同一条路（Lab 的 D50 白点、CMYK 的分色口径都交给
       babl）；HSI / HSY 没有 babl 格式，按 <code>common/color-levels.h</code> 的公式
       从 RGB 直接算。剪影用中灰半透明压在渐变之上、曲线之下，深底浅底都看得见；单画布跟着
       当前通道换，平铺时每格画自己那一份，LCh Pull 三格共用色相直方图。</p>
    <p>通道下拉右侧多了 <b>Grid</b> 下拉，网格分格可选 4×4 / 8×8 / <b>10×10</b>（默认）/
       16×16，和 PS 曲线图的 10×10 一致；分格越密线越淡，不盖住直方图和曲线。单画布与
       平铺小格同步生效。</p>
  </div>
  <div class="dl primary-dl">
    <div class="dl-head"><h3>取色器</h3><span class="pill">从画面加点</span></div>
    <p>通道行有两个按钮，各管一件事：<b>Preview</b> 展开 / 收起当前图层的缩略预览，在预览上
       点哪个颜色，就在当前通道的曲线上、该颜色分量值对应的横坐标处加一个控制点（纵坐标取
       曲线当前值，形状先不变，再拖这个点就能只改这一档）；同一颜色重复点不会叠点，邻近
       已有点时直接复用；预览上的白圈标出取过的位置，下方显示分量读数与色块。平铺时加到
       当前激活的小卡通道；LCh Pull 三条曲线的横轴都是色相，取色按色相定位。</p>
    <p><b>Pick</b> 是单独的画布取色开关：按下后切到 GIMP 的<b>取色器</b>（O 键）点主画布，
       对话框盯着前景色，颜色一变同样在曲线上加点（按 babl 口径换算到当前空间）。取的是
       当前图层原始像素，也就是曲线的输入。两个按钮互不影响：不展开预览也能用画布取色，
       开着 Pick 也可以单独收起预览；两个都不按，对话框和原来完全一样。</p>
  </div>
  <p class="note">结果是图层上的<b>活滤镜</b>：原像素一个字节不动，重开对话框会把曲线
     读回来接着改；也可以选「烘焙进本层」直接落到像素。回归：
     <code>check_curves.py</code> 36 项（恒等 / 语义 / 不过冲 / 透明 / 容错 / C–Python 对拍），
     <code>check_curves_live_sync.py</code> 19 项（临时层 / 同步 / 清理 / 不叠两遍），
     平铺视图的曲线部分在 <code>check_tile_ui.py</code>（八个空间的开关、逐格加点 / 拖动 / 删点、
     复位全部通道）。
     算子本身也能从命令行单独跑：<code>gegl in.png -o out.png -- lb:lab-curves
     curves="L 0,0 0.5,0.7 1,1"</code>。</p>""",
))

PAGES.append(dict(
    key='stack-denoise',
    slug='stack-denoise',
    title='堆栈降噪（多帧平均）',
    tag=('降噪', 't-noise'),
    count='两种模式',
    menu='SuperMrWang → Noise → 堆栈降噪',
    menus=['SuperMrWang → Noise → 堆栈降噪'],
    menus_en=['SuperMrWang → Noise → Stack Denoise'],
    pdb='lb-plugin-stack-denoise(image, mode, align)',
    lede="""前面几档降噪都在<b>一张图里</b>找冗余：邻域平均、尺度收缩、相似块匹配。堆栈降噪换了个维度——<b>在时间上找冗余</b>。同一个场景连拍 N 张，信号每张都一样、噪点每张都不同，平均之后噪点按 √N 衰减。拍 4 张掉一半，16 张掉到四分之一。星空、夜景、长曝想真正干净，只有这条路。""",
    body="""  <div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>它产出什么</h3><span class="pill">一张新层</span></div>
      <pre><code>堆栈降噪 (8 layers)        ← 新建，插在最上面
f7 · f6 · f5 · f4 …        ← 原来那些帧，一个不动</code></pre>
      <p>不像磨皮家族那样搭图层组——堆栈的结果是一张成品图，原帧留着让你自己
         决定删还是留。跑完再存盘或继续调色。</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>平均 / 中值</h3></div>
      <p><b>平均</b>是 Σ/N，降噪最彻底，但任何移动物体都会被拖成半透明的鬼影。
         <b>中值</b>逐像素取中位数，能直接抹掉移动的人、车、云，代价是降噪效率
         约为平均的 0.8 倍。静止场景用平均，有路人的街景用中值。</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>自动对齐</h3><span class="pill">只处理平移</span></div>
      <p>手持连拍必然有位移，不对齐直接平均就是一片糊。打开后按亮度投影的一维
         互相关估平移量，行、列各一次，再滚回去。只修<b>平移</b>——旋转、透视、
         镜头呼吸它管不了，那些还得上三脚架。</p>
    </div>
  </div>

  <div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>怎么算出来的 √N</h3></div>
      <p>N 张独立同分布的帧，每张噪声方差 σ²，平均后方差是 σ²/N，标准差 σ/√N。
         实测 8 张 σ=10 的帧，单帧 σ=6.99，平均后 2.46——和 6.99/√8=2.47 对得上。</p>
      <p>中值没有这个闭式解，但对抗离群值（移动物体）的能力是平均不具备的：
         同一块区域里 8 帧只有 1 帧出现路人，中位数直接把它当离群值扔掉。</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>和单帧降噪怎么分工</h3></div>
      <p>堆栈能拿到的东西单帧算法永远拿不到——它有的是<b>独立观测</b>，单帧算法
         只能猜。所以顺序是：能堆就堆，堆完还剩的噪点再用
         <code>Noise → Chroma Denoise</code> 或 <code>Wavelet Denoise</code> 收尾。
         反过来（先单帧降噪再堆栈）不行，单帧降噪会把噪点变成相关的纹理，
         堆栈就失效了。</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>内存</h3></div>
      <p>N 层 × 画布尺寸 × 4 通道。10 张 2400 万像素的图约 960 MB，会明显吃内存。
         先缩到工作尺寸再堆栈更实际——堆完噪点已经没了，放大不会把它带回来。</p>
    </div>
  </div>

  <p class="note">回归 <code>tools/check_stack_denoise_gimp.py</code>（真 GIMP 22 项：
     注册 / 少于两层报错 / 降噪量接近 1/√N / 中值抹移动物体 / 对齐后误差减半 /
     新层在最上面且原层不动）。四个单帧降噪算子由
     <code>tools/check_denoise_family.py</code> 负责，21 项。</p>""",
))

PAGES.append(dict(
    key='curves-presets',
    slug='curves-presets',
    title='曲线预设（Curve presets）',
    tag=('调色', 't-curves'),
    count='26 个预设',
    area='Curves',
    menu='SuperMrWang → Curves → Presets → Tone / Color cast / Hue / By hue',
    menus=['SuperMrWang → Curves → Presets → Tone / Color cast / Hue / By hue'],
    menus_en=['SuperMrWang → Curves → Presets → Tone / Color cast / Hue / By hue'],
    pdb='lb-plugin-curves-preset-&lt;key&gt;(image, drawable)',
    lede="""曲线对话框给你任意形状，代价是每次都得从对角线开始拖。可每天真正要用的
       形状就那么二十来个：S 曲线、褪色胶片、暖调、天空加深。这个插件把它们写成一张表，
       点一下直接挂到图层上——<b>26 个预设，四组</b>，挂的是和对话框<b>同一条活滤镜</b>，
       所以点完还能打开对话框接着微调。""",
    body="""<div class="dl primary-dl">
    <div class="dl-head"><h3>26 个预设，四组</h3><span class="pill">一条一条对的量程</span></div>
    <p>四组不是随便分的，是按<b>动的是哪条轴</b>：影调只动 Lab 的 L；偏色动 a/b
       两条互补色轴；色相旋转动 LCh 的 h（偏移曲线）；按色相定向是 LCh Pull，
       三条曲线共享同一个色相窗口。</p>
    <div class="table-wrap"><table class="op-table">
      <thead><tr><th>组</th><th>预设</th><th>动什么</th></tr></thead>
      <tbody>
        <tr><td><b>Tone</b><br>影调</td>
            <td>S 曲线 · 反 S · 提暗部 · 压高光 · 褪色胶片 · 黑白点压缩 ·
                高调 · 低调</td>
            <td>只动 Lab <code>L</code>，色相一个字节不动。S 曲线两端钉死、中间拉开；
                褪色胶片把纯黑抬到 0.09、纯白压到 0.94</td></tr>
        <tr><td><b>Color cast</b><br>偏色</td>
            <td>暖调 · 冷调 · 偏绿 · 偏洋红 · 去一半饱和</td>
            <td>沿 Lab <code>a</code>（绿↔洋红）或 <code>b</code>（蓝↔黄）的对角线
                整体平移，斜率保持在 0.94 以上——把斜率压下去就是去饱和，那是另一
                件事。「去一半饱和」才故意把两端收到 0.25 / 0.75</td></tr>
        <tr><td><b>Hue</b><br>色相旋转</td>
            <td>+15° · −15° · 互补 180° · 只转绿 · 只转蓝 · 只转红</td>
            <td>动 LCh <code>h</code>。三条「只转」是局部窗口：绿在 130° 偏 −21°，
                蓝在 255° 往青偏 +16°，红在 30° 往橙偏 +13°，窗口外一律回到中性</td></tr>
        <tr><td><b>By hue</b><br>按色相定向</td>
            <td>天空加深 · 天空更蓝 · 肤色提亮 · 肤色红润 · 叶子更绿 · 叶子转秋 ·
                去洋红</td>
            <td>LCh Pull：一个高斯色相窗口同时改 L / C / h。天空加深是
                250° 压 −8 明度、加 15% 彩度；叶子转秋是 110° 往黄转 −45°</td></tr>
      </tbody>
    </table></div>
    <p><b>为什么没有「青橙」。</b>青橙是<b>按明度</b>分离色调——阴影偏青、高光偏橙。
       Lab 的 <code>a</code>/<code>b</code> 曲线横轴查的是<b>自己的值</b>，不是明度，所以
       这一族做不出按明度分离。第一版确实写了个叫青橙的预设，用的是
       <code>a 0,0.487 0.5,0.5 1,0.512</code>，本意是「阴影偏绿、高光偏洋红」；实际效果
       是把整条 a 轴压进 0.487~0.512 的窄带，每个像素的 a 都被压成 0，<b>画面直接变黑白</b>。
       要青橙请用 <code>Color → Grade → 分离色调</code>，那边是按明度分的。</p>
    <p>曲线串写错一个数字不会报错，只会安静地画出另一条曲线：Lab <code>b</code> 轴的
       +10 单位是 <code>0.5 + 10/255 ≈ 0.539</code>，写成 <code>1.039</code> 会被
       clamp 到 1.0，整片高光变纯黄，而对话框里看着只是「曲线稍微高了一点」。
       所以回归里逐条查「控制点没丢、x 严格递增、y 落在 0–1、采样不越出相邻控制点」。</p>
  </div>

  <div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>挂的是活滤镜，不是烘焙</h3><span class="pill">与对话框同一条</span></div>
      <p>点一下，图层上多一条 <code>lb:lab-curves</code> 之类的滤镜：原像素一个字节不动，
         按 <code>Ctrl+Z</code> 撤得掉，<b>再打开曲线对话框能读回来接着拖</b>。</p>
      <p>这一条不是顺手做的，是必须做对：如果预设写的是另一条滤镜，用户点完预设再打开
         对话框会看到一张空白对角线，第一次拖动就把预设覆盖了——而且两条曲线还叠在
         同一个图层上互相打架。所以「找滤镜 / 读曲线 / 写曲线」抽进了
         <code>_shared/curve_apply.py</code>，对话框和预设菜单 import 的是同一份。</p>
      <p><b>同空间会替换，跨空间会叠加。</b>先点 S 曲线再点反 S，仍然只有一条
         <code>lb:lab-curves</code>，参数换成后者（就地改，不 append——append 第二条
         不报错，是两条叠着算）。先点 S 曲线再点色相 +15°，那是两条滤镜，用户可以
         单独关掉其中一条。</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>「特殊曲线」到底是哪几条</h3></div>
      <p>整个曲线族有 <b>16 条通道</b>：Lab <code>L a b</code>、LCh <code>L C h</code>、
         HSV <code>H S V</code>、CMYK <code>C M Y K</code>、LCh Pull <code>L C h</code>。
         其中只有 <b>5 条</b>的横轴<b>不是自己的值</b>：</p>
      <ul class="deps">
        <li><b>LCh <code>h</code></b> · 横轴色相，纵轴偏移，0.5 = 不转</li>
        <li><b>HSV <code>H</code></b> · 同上，HSV 空间版</li>
        <li><b>LCh Pull 的三条</b> · 横轴都是色相，纵轴是明度偏移 / 彩度倍率 /
            色相旋转，三条同时按同一个窗口动</li>
      </ul>
      <p>其余 11 条是普通的「查自己」曲线。预设里 <b>13 个</b>用那 5 条特殊的
         （色相旋转 6 个 + 按色相定向 7 个），另外 13 个是普通曲线。</p>
    </div>
  </div>

  <div class="dl primary-dl">
    <div class="dl-head"><h3>顺带修掉一个曲线内核的 bug</h3>
      <span class="pill">Fritsch–Carlson 少了符号钳制</span></div>
    <p>写「去洋红」这条预设时，回归报了个 0.0035 的下探：曲线在 311° 处掉到
       <code>0.0977</code>，比两侧控制点（<code>0.1012</code> / <code>0.1227</code>）
       都低。查下去是单调三次插值的切线限制漏了一步。</p>
    <p>Fritsch–Carlson 的圆判据是 <code>α² + β² ≤ 9</code>，比的是<b>平方</b>，把负号
       吃掉了。当切线跟割线<b>反号</b>时（先降后升的局部窗口——按色相定向那批曲线
       全是这个形状），平方和可能远小于 9 而插值在谷底先冲出去再拐回来。原论文的
       前提是 α、β 非负，所以要先单独钳一次。</p>
    <p>这个 bug 影响所有局部窗口曲线，不只是预设：手画一条「中间凹下去」的色相曲线，
       谷底同样会比控制点更低。C 侧 <code>common/curve.h</code> 与 Python 侧
       <code>curve_math.py</code> 一起改，改完 C/Python 对拍照旧逐点一致（≤2 码）。</p>
  </div>
  <p class="note">结果是图层上的<b>活滤镜</b>：原像素不动，重开曲线对话框能把预设读回来
     接着改。想要像素结果，就在对话框里选「Bake into this layer」——它读到的正是预设
     写进去的那条曲线，菜单本身从不烘焙。回归：<code>check_curves_presets.py</code>
     352 项（表结构 / 控制点 / 不过冲 / 每条预设的语义方向 / 胶水），
     <code>check_curves_presets_gimp.py</code> 28 项（真 GIMP：落点 / 同空间替换 /
     跨空间并存 / lchpull 门槛 / 与对话框共用同一条滤镜 / 不烘焙）。</p>""",
))

PAGES.append(dict(
    key='cmyk-primary-correction',
    slug='cmyk-primary-correction',
    title='可选颜色（Selective Color，UI）',
    tag=('调色', 't-color'),
    count='九组 C/M/Y/K',
    area='Color',
    menu='SuperMrWang → Color → 可选颜色（UI）',
    menus=['SuperMrWang → Color → 可选颜色（UI）'],
    menus_en=['SuperMrWang → Color → Selective Color (UI)'],
    pdb='lb-plugin-cmyk-primary-correction(image, drawable, params, output)',
    lede="""PS 的「可选颜色」：红、黄、绿、青、蓝、洋红、白、中性、黑九组色域，各自
       记一套青色 / 洋红 / 黄色 / 黑色，九组同时作用。算子
       <code>lb:cmyk-primary-correction</code> 把这套行为还原得很完整——36 个独立
       属性，九个色带各存一套——缺的只是界面：GIMP 的自动参数框会把它一次全摊开，
       九个色带 × 四个滑块，纵向是原版对话框的三倍多，改一个颜色要滚半屏。""",
    body="""<div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>九个色带，一次只看一组</h3><span class="pill">像原版</span></div>
      <p>切色带只换你正在改的那一套；别的组只要非零，就一直在起作用。这正是它和
         「色相 / 饱和度」的区别——不是按色相选区做替换，而是往 CMYK 油墨上加减。</p>
      <ul class="deps">
        <li><b>加青压红</b> · 红色组 +青、−洋红，皮肤里的红往冷走</li>
        <li><b>加黑压暗部</b> · 黑色组 +黑，暗部密度上来，比拉曲线好控</li>
        <li><b>校中性色</b> · 动灰面而不动整幅色阶</li>
        <li><b>护住高光</b> · 白色组 −黑提亮，+黑就发脏</li>
      </ul>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>为什么原来那么长</h3></div>
      <p>GEGL 算子有 36 个属性，GIMP 的自动参数框一条属性一行，全部铺开就是 36 个
         滑块加一个「绝对模式」勾选。功能是全的，但没人愿意改一个颜色滚三屏。</p>
      <p>这个插件不重写算子，只补界面：3×3 色块选色带，下面四个滑块，和原版同一个
         形状。改过的格子右上角有个小点，一眼看出哪几组动过。</p>
    </div>
  </div>

  <div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>四个滑块，两种模式</h3><span class="pill">参数</span></div>
      <ul class="deps">
        <li><b>青色 / 洋红 / 黄色 / 黑色</b> · −100…+100，0 是不动</li>
        <li><b>相对</b> · 按原有墨量的百分比增减，原版默认</li>
        <li><b>绝对</b> · 直接按百分比加减，适合一次改很多</li>
      </ul>
      <p>九组各自记忆：切走再切回来，值还在。滑块和右边的数值框双向同步，数值框可以
         按住上下拖，也可以直接输。</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>预览与结果</h3></div>
      <p>左边是这一组改完的样子，预览长边 460。拖动时先出 340 px 草稿，停手 220 ms
         后补全尺寸——两级预览和曲线对话框同一套，先糊后清，手不粘。</p>
      <p>结果是图层上的<b>活滤镜</b>：原像素一个字节不动，重开对话框把九组读回来接着改。
         回归 <code>check_cmyk_primary.py</code> 26 项：九组全零逐字节等于原图、红组
         加青只动红区、滑块与数值框同步、状态串往返、重开读回。</p>
    </div>
  </div>""",
))

PAGES.append(dict(
    key='color-equalizer',
    slug='color-equalizer',
    title='色彩均衡器（Color Equalizer，UI）',
    tag=('调色', 't-color'),
    count='三条长条 · 8 节点',
    area='Color',
    menu='SuperMrWang → Color → Hue → 色彩均衡器（UI）…',
    menus=['SuperMrWang → Color → Hue → 色彩均衡器（UI）…'],
    menus_en=['SuperMrWang → Color → Hue → Color Equalizer (UI)…'],
    pdb='lb-plugin-color-equalizer(image, drawable, params, output)',
    lede="""照着 darktable 的 Color Equalizer 做的：三条长条上下排开 —— 色相、饱和度、
       明度，底图各画各的（色相条斜向彩虹、饱和度条由中性灰渐变到高彩度、明度条
       由黑渐变到亮），每条上有 8 个等距节点，拖节点就是给
       那一段色相加减。底下「节点位置」把 8 个节点一起左右挪，想调哪个色相
       就把它挪到节点下面；也可以点「取色」用 GIMP 画布吸管点一个颜色，
       自动把节点位置挪到让某个节点正好压住它。内核没有新写 C：复用
       <code>lb:lch-pull</code> 的三条按色相偏移曲线。""",
    body="""<div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>三条长条，各管一件事</h3><span class="pill">8 个节点</span></div>
      <p>横轴是整个色相环，底图照 darktable <code>_init_graph_backgrounds()</code>
         用 dt UCS HSB → XYZ → sRGB 的公式逐像素算：<b>色相</b>条是斜向彩虹（竖向把色相整圈转一圈，中段就是纯色相），
         <b>饱和度</b>条顶边高彩度、底边褪成中性灰，<b>明度</b>条顶边亮、底边黑。
         三条各拖各的：<b>色相</b>条上下拖是旋转色相（±180°），<b>饱和度</b>条是
         乘性缩放（×0.2…×1.8），<b>明度</b>条是加性的 L* 偏移（±50）。节点之间
         走周期单调三次插值：0° 和 360° 接缝连续，也不会在节点之间冒出新峰。</p>
      <p>左键拖节点改值，右键点节点归零；每条右上有「归零」，底部「全部重置」
         清空 24 个节点。悬停节点时右上角会写出「颜色名 角度 · 当前值」。</p>
      <ul class="deps">
        <li><b>换季</b> · 把黄色那一段色相往橙红转，其余不动</li>
        <li><b>压天空</b> · 只把蓝色 / 青色那一段明度压低</li>
        <li><b>肤色退红</b> · 红橙一段饱和度往下拖一点</li>
        <li><b>统一冷调</b> · 整体饱和度轻抬，蓝紫一段明度加一点</li>
      </ul>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>节点位置与实时预览</h3></div>
      <p>8 个节点默认落在 0° / 45° / … / 315°；「节点位置」在 ±22.5° 内整体
         平移，等于把 8 个节点按到任意半格位置，节点上的数值跟着节点走。</p>
      <p>打开对话框就在原图层上方插一条临时副本，节点一拖主画布立刻变；
         关窗（含取消）副本消失，原图零改动。点「应用」后变成图层上的
         <b>活滤镜</b>，重开对话框会把上次的节点与平移读回来；选「写入本层」
         则把结果烘焙进像素。</p>
      <p><b>取色自动对齐</b>：底部「取色」开关打开后用 GIMP 画布吸管点一个
         颜色，对话框算出它的 LCh(ab) 色相（与 babl 同口径；纯红 ≈ 40.8°，
         不是 HSV 的 0°），把「节点位置」挪到让某个节点正好压住它：
         <code>pos = ((h + 22.5°) mod 45°) − 22.5°</code>，并在三条长条上画出
         白色取色指示线、高亮这个节点。C* &lt; 2 的中性灰不挪位置。长条底图、
         节点圆点与颜色名都按同一个 LCh 色相角取值，指示线底下就是它代表的
         颜色。</p>
    </div>
  </div>

  <div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>内核：复用 LCh Pull，而不是另写算子</h3><span class="pill">lb:lch-pull</span></div>
      <p><code>lb:lch-pull</code> 原本就是「同一个色相，三条按色相取值的偏移曲线
         分别给出明度偏移、彩度乘数、色相旋转」，和 Color Equalizer 的三条长条
         是同一张映射；界面把 8 个节点插值成三条周期曲线（各 25 个采样点），
         写进它的 <code>curves</code> 属性。</p>
      <p>落地空间是 CIE LCh(ab)（D50），不是 darktable 的 dt UCS HSB：明度加性、
         彩度乘性、色相旋转，彩度低于 6 的中性灰不吃偏移（色相在那里是数值
         噪声）。8 个节点映射：明度 ±50 L*、饱和 −100…+100%（×0.2…×1.8）、
         色相 ±180°。</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>状态与读回</h3></div>
      <p>状态串是 <code>pos=…|h=…|s=…|l=…</code>，每段 8 个值；同一份串同时写进
         图层寄生数据 <code>supermrwang-color-equalizer</code>，所以关掉 GIMP
         再开、或 XCF 换机都还在。</p>
      <p>如果图层上已经有曲线插件写的 <code>lb:lch-pull</code> 滤镜而还没有
         寄生数据，对话框会在 0° / 45° / … 八个节点色相上读回曲线，接着改
         同一条滤镜。</p>
      <p>回归 <code>check_color_equalizer.py</code> 89 项（纯 Python：节点精度、
         周期与单调、状态往返、曲线串与量程、读回、sRGB→LCh 对拍 babl、
         自动偏移唯一性、三条底图语义）+
         <code>check_color_equalizer_gimp.py</code> 70 项（真 GIMP：贴皮、实时
         副本、节点平移、取色自动对齐、三条底图像素取样、滤镜读写、恒等逐字节
         不变、红色提饱和 / 降饱和方向）。</p>
    </div>
  </div>""",
))

PAGES.append(dict(
    key='hue-saturation',
    slug='hue-saturation',
    title='色相 / 饱和度（Hue/Saturation，UI）',
    tag=('调色', 't-color'),
    count='全图 + 六色环',
    area='Color',
    menu='SuperMrWang → Color → 色相/饱和度（UI）',
    menus=['SuperMrWang → Color → 色相/饱和度（UI）'],
    menus_en=['SuperMrWang → Color → Hue/Saturation (UI)'],
    pdb='lb-plugin-hue-saturation(image, drawable, params, output)',
    lede="""PS 的「色相 / 饱和度」：全图一套色相 / 饱和度 / 明度，另外红、黄、绿、
       青、蓝、洋红六个色环区间各记一套，七组同时作用。算子
       <code>lb:hue-saturation</code> 把这套行为还原得很完整——二十一个调整值
       加二十四个范围边界——缺的只是界面：自动参数框会把它一次全摊开，纵向是
       原版对话框的好几倍。""",
    body="""<div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>七组，一次只看一组</h3><span class="pill">像原版</span></div>
      <p>顶上一排色块：全图 + 红 / 黄 / 绿 / 青 / 蓝 / 洋红。切组只换你正在改的那一套，
         别的组只要非零，就一直在起作用。改过的格子右上角有个小点——七组里哪几组
         动过，一眼就看到。</p>
      <ul class="deps">
        <li><b>只提饱和</b> · 全图 +饱和度，不动色相</li>
        <li><b>单拎一片</b> · 只动绿组，草地变而不碰天空</li>
        <li><b>肤色去黄</b> · 红组转色相 + 微降饱和</li>
        <li><b>统一冷调</b> · 蓝组加明度，暗部不发死</li>
      </ul>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>三个滑块</h3></div>
      <p><b>色相</b> −180…+180 度，转色环；<b>饱和度</b> 按比例缩放（+100 到满饱和、
         −100 到灰），<b>明度</b> 向白 / 黑混合（+100 到白、−100 到黑，色相一路保留）。
         后两个用的是 PS 的公式，不是简单加减——直接加 l 会把纯红 +50 推成白、
         −50 推成黑，那正是和 PS 对不上的地方。滑块和右边的数值框双向同步，
         数值框可以按住上下拖，也可以直接输。</p>
      <p>中性灰（饱和度≈0）不参与色相偏移，灰阶不会被染色——这是算子里的判断，
         不是界面在遮掩。</p>
    </div>
  </div>

  <div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>两条色带 + 四个三角</h3><span class="pill">和原版同一个结构</span></div>
      <p>上带是原色相，下带是调完的结果——两条都是逐点算出来的，和出图用的是同一套
         公式：红组转 20 度，0 度那一段就偏橙；蓝组降 55 的饱和，240 度那一段就发灰。</p>
      <p>中间四个三角就是范围：<b>实心内三角</b>是「完全受影响」的起止，<b>半透明
         外三角</b>是羽化到 0 的边界，左右各一对，可以直接拖。选中哪一组就显示哪一组
         的三角；全图没有范围，不画。</p>
      <p>下带把饱和度和明度也算进去，所以拉滑块时带子会跟着褪色、变暗——参数改了
         什么，不用先去点预览。</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>边界与结果</h3></div>
      <p>默认 15/45，就是原版红组的 345–15 / 315–45：内 15 度满权重，再往外 30 度
         线性降到 0。相邻两组在中点（30 度）各拿 0.5，正好接上。</p>
      <p>边界可以拉宽到<b>重叠</b>：重叠那一段两套调整同时生效，权重直接相加，
         不归一化——这是原版的行为，归一化会把重叠处摊薄，颜色就对不上了。</p>
      <p>结果是图层上的<b>活滤镜</b>，原像素不动，重开对话框把七组读回来接着改。
         回归 <code>check_hue_saturation_ui.py</code> 44 项：全零逐字节等于原图、
         红组转色相只动红区、滑块与数值框同步、切组不丢值、边界命中与往返、
         色带取样与算子同源、旧参数串还能读。</p>
    </div>
  </div>""",
))

PAGES.append(dict(
    key='hsl-bands',
    slug='hsl-bands',
    title='HSL 八段色相（HSL 8 Bands，UI）',
    tag=('调色', 't-color'),
    count='八段色相 · 3 滑块',
    area='Color',
    menu='SuperMrWang → Color → Hue → HSL 8 Bands → HSL 8 Bands（UI）…',
    menus=['SuperMrWang → Color → Hue → HSL 8 Bands → HSL 8 Bands（UI）…'],
    menus_en=['SuperMrWang → Color → Hue → HSL 8 Bands → HSL 8 Bands (UI)…'],
    pdb='lb-plugin-hsl-bands(image, drawable, params, output)',
    lede="""RAW 编辑器风格的 HSL 面板：红、橙、黄、绿、青、蓝、紫、洋红八个色相段，
       每段各记一套 色相 / 饱和度 / 明度，段间由羽化平滑过渡，低于饱和度下限的
       灰像素不参与。算子 <code>lb:hsl-bands</code> 本来就有二十四个调整值加两个
       全局参数，缺的只是界面：自动参数框会把这 26 个属性一次全摊开，纵向是原版
       面板的好几倍。""",
    body="""<div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>八段，一次改一段</h3><span class="pill">RAW 编辑器风格</span></div>
      <p>顶上一排色块：红 / 橙 / 黄 / 绿 / 青 / 蓝 / 紫 / 洋红。切段只换你正在改的那一套，
         别的段只要非零，就一直在起作用。改过的格子右上角有个小点——八段里哪几段
         动过，一眼就看到。</p>
      <ul class="deps">
        <li><b>换季</b> · 黄段色相往橙红转、绿段压一点饱和</li>
        <li><b>压天空</b> · 蓝段降明度、青段跟着收一点</li>
        <li><b>肤色退红</b> · 橙段降饱和、微转色相</li>
        <li><b>只动草地</b> · 绿段提饱和、转色相，别的段不动</li>
      </ul>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>三个滑块</h3></div>
      <p><b>色相</b> −100…+100，对应色环上 ±54°（<code>h += 值 × 0.0015 × 权重</code>）；
         <b>饱和度</b> −100…+100 是相对缩放（+100 到 2×、−100 到 0×）；
         <b>明度</b> −100…+100 是 HSV 明度 V 的加法偏移（±0.5）。
         滑块和右边的数值框双向同步，数值框可以按住上下拖，也可以直接输。</p>
      <p>饱和度和明度是在 HSV 里改的，和算子的 <code>rgb_to_hsv</code> /
         <code>hsv_to_rgb</code> 同一套：纯色降饱和时 V 不变，所以会趋白而不是
         变灰；明度 −100 把 V 压到 0.5。这些都是算子本身的行为，界面不替它遮掩。</p>
    </div>
  </div>

  <div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>两条色带 + 选中段横杠</h3><span class="pill">与算子同一套公式</span></div>
      <p>上带是原色相（纯 HSV 色环），下带是当前八段参数按算子公式逐点算出来的结果：
         每段按自己的色相区间和羽化权重把 H / S / V 偏移叠上去，再转回 RGB。红段
         转 +60，0 度那一段就偏橙；蓝段降饱和，240 度那一段就发白。回归里拿色卡
         上的真像素对拍：Python 公式与算子烘焙结果差 ≤3 码。</p>
      <p>带子上方八个三角是各段中心，选中的那段更大更亮；两条带之间的缝隙里有一条
         白色横杠标出选中段的色相区间——跨 0 的红色分两截画。刻度与横杠用深色垫底
         加白色前景，深浅主题都看得见。</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>羽化、饱和度下限与结果</h3></div>
      <p><b>羽化</b> 0…50，默认 12：算子把它乘 0.01 当作色相单位的过渡宽度，12 就是
         0.12 圈 ≈ 43°，所以默认下相邻段重叠很大、过渡很软；调小更「各管各的」，
         调到 0 每段只作用在自己的区间里。<b>饱和度下限</b> 0…100：低于阈值的灰
         像素完全不参与调整。</p>
      <p>打开对话框就在原图层上方插一条临时副本，滑块一动主画布立刻变；关窗（含
         取消）副本消失，原图零改动。点「应用」后变成图层上的<b>活滤镜</b>，重开
         对话框把八段与两个全局值读回来；选「写入本层」则把结果烘焙进像素。</p>
      <p>回归 <code>check_hsl_bands_ui.py</code> 67 项：过程注册与菜单、全零逐字节
         等于原图、红段转色相只动红区、滑块与数值框同步、量程钳位、切段不丢值、
         色相带取样与真像素对拍、八格命中、活滤镜写回与重开读回、重置这段 / 全部
         重置、状态串往返与钳位、参数串写进 config。</p>
    </div>
  </div>""",
))

PAGES.append(dict(
    key='gradient-map',
    slug='gradient-map',
    title='渐变映射（Gradient Map，UI）',
    tag=('调色', 't-color'),
    count='GIMP 渐变列表 · 色标串',
    area='Color',
    menu='SuperMrWang → Color → Look → Gradient Map → Gradient Map（UI）…',
    menus=['SuperMrWang → Color → Look → Gradient Map → Gradient Map（UI）…'],
    menus_en=['SuperMrWang → Color → Look → Gradient Map → Gradient Map (UI)…'],
    pdb='lb-plugin-gradient-map(image, drawable, params, output)',
    lede="""GIMP 自带的「渐变映射」是破坏性的——一执行就把像素改掉。这里用算子
       <code>lb:gradient-map</code> 做映射、插件读 GIMP 自己的渐变列表，把结果挂成
       可重新编辑的活滤镜；渐变色标直接存进滤镜属性，随 XCF 保存，不依赖渐变名字
       是否还在。""",
    body="""<div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>读 GIMP 自己的渐变</h3><span class="pill">gradients_get_list</span></div>
      <p>列表直接来自 <code>Gimp.gradients_get_list('')</code>：GIMP 自带的 70 多个渐变
         （Abstract、Caribbean Blues、Coffee、Deep Sea…）和用户装进去的自定义渐变都在，
         每行左边一条小色带预览、右边是名字，按名字排序。默认选中当前上下文渐变
         （<code>Gimp.context_get_gradient()</code>），点一下就换。</p>
      <p>选中后用 <code>Gradient.get_uniform_samples(64, False)</code> 采 64 个点，
         读颜色必须用 <code>get_rgba_with_space()</code>（<code>get_rgba()</code> 是
         线性光，会暗一档），再压掉落在相邻色标连线上的中间点：线性渐变只剩 2 个
         色标，复杂渐变只留拐点。</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>色标串存进滤镜</h3></div>
      <p>色标写成 <code>pos:r,g,b;pos:r,g,b;…</code>（位置与 sRGB 编码通道都在 0…1），
         作为字符串属性 <code>stops</code> 写进 <code>lb:gradient-map</code>。算子每次
         <code>process()</code> 开头解析成局部表，与 locale 无关，属性一改立刻生效。</p>
      <p><b>色标上限</b>：算子最多解析 <b>512 个色标</b>，超出的部分忽略（按位置排序后只
         保留前 512 个）。同一位置的色标按阶跃处理，取后者。色标串只有 RGB，<b>不透明度
         标不参与渐变映射</b>。</p>
      <p>重开对话框时按色标反查渐变名（逐个采样比对，容差 3e-3），匹配不上就显示
         「已保存的色标」——即使那个渐变后来被删掉，画面也照旧还原。</p>
    </div>
  </div>

  <div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>四个参数</h3><span class="pill">与算子属性一一对应</span></div>
      <p><b>亮度来源</b>：Rec.709 亮度（<code>0.2126r + 0.7152g + 0.0722b</code>，在 sRGB
         域）、Lab L*（sRGB → 线性 → Y → CIELAB L*/100）、RGB 平均。
         <b>插值</b>：线性或 smoothstep 平滑。<b>强度</b> 0…100%：与原像素线性混合，
         0% 逐字节等于原图。<b>反转</b>：高光映射到色带暗端。</p>
      <p>预览条用与算子相同的色标线性插值绘制；打开对话框就在原图层上方插临时副本，
         换渐变、拖强度主画布立刻变；应用后挂活滤镜，重开读回，也可写入本层。</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>回归与配对</h3></div>
      <p>菜单成对：<code>Color/Look/Gradient Map</code> 下是算子与插件；同时登记进
         <code>plugin/_shared/edit_targets.py</code>，「以插件界面编辑」也能拉起这个
         对话框。</p>
      <p>回归 <code>check_gradient_map_ui.py</code> 65 项：过程注册与菜单、渐变列表读得到
         且当前渐变在列、每个渐变采样位置升序通道合法、压缩掉共线点、色标串与状态串
         往返钳位、对话框列表与默认选中、参数控件双向同步、强度 0 逐字节等于原图、
         黑白渐变出纯灰阶、红蓝渐变只在红蓝之间、真像素对拍 ≤3 码、活滤镜写回与重开
         读回、按色标反查渐变名、重置、参数写进 config。</p>
    </div>
  </div>""",
))

PAGES.append(dict(
    key='gradient-editor',
    slug='gradient-editor',
    title='渐变编辑器（Gradient Editor）',
    tag=('工具', 't-tool'),
    count='原生 .ggr · PS 风格色标',
    area='Tools',
    menu='SuperMrWang → Tools → 渐变编辑器…',
    menus=['SuperMrWang → Tools → 渐变编辑器…'],
    menus_en=['SuperMrWang → Tools → Gradient Editor…'],
    pdb='lb-plugin-gradient-editor(\n    image, drawable, params)',
    lede="""GIMP 自带的渐变编辑藏在停靠对话框里：点「新建」得到一条只有两端的渐变，
   要加色标得按住 Ctrl 点色带，想改不透明度还得切到另一套界面。这支插件照
   Photoshop 的「渐变编辑器」另做了一个独立窗口——下面一排颜色标、上面一排
   不透明度标，点色带就加、拖着走、双击改色、右键删；做好后直接写进 GIMP
   用户渐变目录的原生 <code>.ggr</code> 文件并刷新渐变列表，GIMP 自己的渐变工具
   立刻就能选到。""",
    body="""<div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>跟 Photoshop 一样的操作</h3><span class="pill">点在条上、拖在标上</span></div>
      <p><b>下方是颜色标</b>，<b>上方是不透明度标</b>。点色带下半加一个颜色标（自动取
         该处的插值色），点上半加一个不透明度标；按住任意一个标左右拖改位置，相邻
         两个标之间自动留出 0.1% 的最小间距，两端的标固定不动。选中后在下面面板里
         改<b>位置 %</b>、<b>颜色</b>（GTK 取色器或 <code>#rrggbb</code> 输入框）或
         <b>不透明度 %</b>。</p>
      <p>双击颜色标直接弹取色器，右键任意可删的标当场删掉，<kbd>Delete</kbd> /
         <kbd>Backspace</kbd> 删当前选中的标；两端不能删。预览条与色带底下都垫棋盘格，
         半透明渐变看得见。</p>
      <p><b>色标数量上限</b>：编辑器本身不写死上限，实际受 0.1% 最小间距约束——颜色标与
         不透明度标是两条独立轨道，每条理论上最多约 <b>1000 个标</b>（含固定两端，新增时
         距离已有标 ≤0.1% 视为命中它而不是加新标）。写进 <code>.ggr</code> 时取两套标
         位置的并集出段，最多约 2000 段。几百个标后三角会挤在一起，主要受界面可点性限制。
         与渐变映射算子联用时注意算子只读颜色标，且最多取 <b>512 个</b>。</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>从 GIMP 渐变起步</h3><span class="pill">gradients_get_list</span></div>
      <p>「载入」下拉里是 GIMP 自己的渐变列表（自带 + 用户渐变）。选中后
         <code>get_uniform_samples(64, False)</code> 采样，读颜色用
         <code>get_rgba_with_space()</code>（不是会暗一档的 <code>get_rgba()</code>），
         再各自压掉颜色与不透明度里共线的中间点，还原成两套标；线性渐变只剩
         两端两条。<b>新建</b>按当前前景色 → 背景色起一条不透明渐变，
         <b>反转</b>把颜色标与不透明度标一起左右镜像。</p>
    </div>
  </div>

  <div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>存进 GIMP 原生渐变列表</h3><span class="pill">.ggr 原生文件</span></div>
      <p>「保存到 GIMP 渐变列表」写的是 GIMP 自己的文本格式
         <code>GIMP Gradient</code>：把两套标的位置取并集，每个并集位置算出
         sRGB 编码的 RGBA，相邻两个位置之间就是一段线性段（<code>left mid right
         r0 g0 b0 a0 r1 g1 b1 a1 0 0 0 0</code>，mid 居中）。文件写到
         <code>Gimp.directory()/gradients/</code>，随后
         <code>Gimp.gradients_refresh()</code>、把新渐变设为当前上下文渐变
         （<code>Gimp.context_set_gradient</code>）。GIMP 的渐变面板、「用渐变填充」
         对话框、渐变工具马上就能用它。</p>
      <p>同名保存时先按文件里的 <code>Name:</code> 字段反查现有的 <code>.ggr</code>
         并覆盖它——GIMP 自己存的用户渐变文件名和名字并不一致（例如
         <code>无标题.ggr</code> 里写的是「饱和度」），按文件名找会多出一条重名的。</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>实现与回归</h3></div>
      <p>内核在 <code>plugin/_shared/gradient_edit.py</code>，纯 Python 不 import gi：
         <code>colors [(pos, (r,g,b))]</code> + <code>alphas [(pos, a)]</code>、
         线性插值、增删移动钳位、采样压缩、<code>.ggr</code> 写读往返、文件名
         安全化。界面在 <code>plugin/gradient-editor/gradient-editor.py</code>，
         自绘色带与色标（cairo），事件走真实 GTK 事件链，参数串
         <code>ge1|name|颜色标|不透明度标</code> 可非交互存盘。</p>
      <p>回归 <code>check_gradient_editor_ui.py</code> 84 项：内核插值/钳位/端点保护/
         反转/采样压缩/<code>.ggr</code> 往返、过程注册与菜单、默认前景→背景、
         参数串恢复、十六进制改色、真实鼠标事件链（加标/拖动/钳位/双击/右键/Delete）、
         写临时目录与写进真 GIMP 渐变目录后 <code>gradients_get_list</code> 可见、
         GIMP 读回采样与文档同值、同名覆盖、非交互模式也能存。</p>
    </div>
  </div>""",
))

PAGES.append(dict(
    key='super-palette',
        slug='super-palette',
        title='超级色板',
        tag=('工具', 't-tool'),
        count='常驻取色面板',
        menu='SuperMrWang → Tools → 超级色板…',
        menus=['SuperMrWang → Tools → 超级色板…'],
        pdb='lb-plugin-super-palette(\n    image, drawable, mode, count, from_foreground, base)',
        lede="""Photoshop 的色板面板顺手，是因为它一直在那儿。这支做成非模态窗口：
   给一个基色，铺出同一色系的一整套颜色，点哪一格前景色就变哪一格，画图时
   摆在旁边随取随用，不用反复开关对话框。""",
        body="""  <div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>三个键</h3><span class="pill">不用确认，点了就生效</span></div>
      <pre><code>左键         前景色（画笔 / 填充 / 渐变）
右键         背景色（橡皮、渐变末端）
Shift+左键   复制 #RRGGBB 到剪贴板</code></pre>
      <p>点完直接回画布继续画，面板不会挡路——它是<b>非模态</b>的。再次点菜单只是
         把窗口提到前面，不会开出第二个面板。</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>四种色系</h3><span class="pill">8 / 16 / 24 / 32 格</span></div>
      <p><b>单色</b>　同色相，行只改浓淡——画明暗、铺底色最常用<br>
         <b>类似色</b>　相邻色相（±16°），一整套和谐色<br>
         <b>互补色</b>　基色 + 补色，做冷暖对比<br>
         <b>三角色</b>　120° 三等分，主色 / 辅色 / 点缀</p>
      <p>列是明度阶梯（左亮右暗），行是变体。顶部「取当前前景色」把基色同步成
         正在用的颜色。</p>
    </div>
  </div>

  <div class="dl primary-dl">
    <div class="dl-head"><h3>为什么整排看着是「同一个颜色」</h3><span class="pill">相对彩度 + 色域封顶</span></div>
    <div class="dl-grid">
      <div class="dl">
        <div class="dl-head"><h3>在 Lab 里走明度</h3></div>
        <p>RGB 里加白会跑色相：蓝加白变紫、红压暗变棕，画阴影时一眼就能看出来。
           Lab 把明度 L*、彩度 C*、色相 h 拆成三个独立的量，沿 L* 走才是真正的
           同色系深浅，色相一个字都不动。</p>
      </div>
      <div class="dl">
        <div class="dl-head"><h3>彩度按色域封顶</h3></div>
        <p>固定 C* 走一遍明度，亮端暗端会撞出 sRGB 边界、被裁成死白死黑，最后两格
           糊成一片。这里对每个 (L*, h) 二分求出色域内能取到的最大 C*，再乘比例：
           两端自然收窄，中间最饱和。</p>
      </div>
      <div class="dl">
        <div class="dl-head"><h3>彩度跟着基色走</h3></div>
        <p>只看色相、彩度拉满的话，选一个灰蓝会得到一排荧光蓝——认不出这是「同一个
           颜色」。所以先算基色的相对彩度（C* ÷ 该明度下的最大 C*），整排等比缩放。
           灰基色留 25% 下限，免得整排没有色相。</p>
      </div>
    </div>
  </div>
  <p class="note">面板是单例：窗口引用挂在模块上，插件过程返回后它还活着，再次点菜单
     <code>present()</code> 而不是新建。非交互调用跳过窗口，直接在图上插一张色板图
     （每格 96px），回归就是拿它逐像素比对的。回归：
     <code>check_super_palette.py</code> 830 条（纯 Python）+ 
     <code>check_super_palette_gimp.py</code> 22 条（真 GIMP，含前景/背景色往返）。</p>""",
))

PAGES.append(dict(
    key='ring-palette',
    slug='ring-palette',
    title='环形色板',
    tag=('工具', 't-tool'),
    count='色相环取色',
    menu='SuperMrWang → Tools → 环形色板…',
    menus=['SuperMrWang → Tools → 环形色板…'],
    pdb='lb-plugin-ring-palette(\n    image, drawable, mode, count, rot, chroma, from_foreground, base)',
    lede="""一个常驻的色相环。角度是色相、半径是彩度，环上每一处都是一个颜色：
   点哪里就取哪个颜色当基色，它顺手铺出一整套同气质的颜色，再把这套颜色以
   圆点的形式摆回环上。按住环转一圈，整套点跟着滑动，就是一整套新色系。""",
    body="""  <div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>环上怎么用</h3><span class="pill">点 / 拖 / 滑</span></div>
      <pre><code>单击环上任意处     取那个颜色当基色（色系跟着重排）
按住环拖动         整套色系绕环旋转，色相一起偏移（环 = 色相）
明度滑块           整套颜色的明度（0 是这套色系本来的明度）
饱和滑块           ×0.45…×1.70，往左更灰、往右更艳
滚轮 / Shift+滚轮  明度 / 饱和度（和滑块同一根轴，两边互相同步）
方块（左键/右键/Shift）  前景色 / 背景色 / 复制色值</code></pre>
      <p>环管色相，两根滑块管明度和饱和度 —— 三根轴各就各位，而且滑块把当前值
         摆在明面上，不用靠「滚了几下」去猜。旋转就是换色系：色相本来就是环形
         的（350° 和 10° 是邻居），整套点绕圈滑动没有任何边界情况，转 360°
         回到原样，转 42° 就是另一套。</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>五种色系</h3><span class="pill">8 / 12 / 16 / 24</span></div>
      <p><b>马卡龙</b>　高明度、低彩度，色相绕满一圈——一整套糖色<br>
         <b>莫兰迪</b>　中明度、极低彩度，整圈都蒙着一层灰<br>
         <b>单色</b>　色相不动，只走明度与彩度：环上是一条斜排的珠链<br>
         <b>类似色</b>　色相挤在 46° 内，最像「一个色系」的一档<br>
         <b>三角色</b>　三个色相互为 120°，主色 / 辅色 / 点缀</p>
    </div>
  </div>

  <div class="dl primary-dl">
    <div class="dl-head"><h3>为什么环是这么画的</h3><span class="pill">极坐标 + 相对彩度</span></div>
    <div class="dl-grid">
      <div class="dl">
        <div class="dl-head"><h3>半径不是 C*，是「相对彩度」</h3></div>
        <p>sRGB 在黄方向能给到 C*≈100，在蓝方向只有 60。直接拿 C* 当半径，
           同一个半径在黄区撞出色域、在蓝区又不够艳。所以半径用
           C* ÷ 该 (L*, h) 的最大 C*：外圈恒等于「这条色相线的边界」，
           于是「点落在哪」和「它有多艳」永远是同一件事，点也绝不会滑出环外。</p>
      </div>
      <div class="dl">
        <div class="dl-head"><h3>半径映射带伽马</h3></div>
        <p>线性映射时灰白占掉环带一半面积，环看着像一张粉彩饼。用 1.6 的凹曲线，
           低彩度挤到内圈窄边，环面大部分是「看得出来是颜色」的。半径和彩度必须
           用同一对数互逆，否则点会从它自己的颜色上滑开。</p>
      </div>
      <div class="dl">
        <div class="dl-head"><h3>环的明度不跟色系走</h3></div>
        <p>马卡龙平均 L*≈80，那个明度下 sRGB 能给的彩度只剩一半，环会淡成一张
           白饼。环是色相 / 彩度的地图，固定用 L*=62 最艳；色系自己要多亮是
           另一回事。滚轮可以把两者一起提亮或压暗。</p>
      </div>
    </div>
  </div>

  <div class="dl primary-dl">
    <div class="dl-head"><h3>点为什么会重叠，怎么解决的</h3><span class="pill">交错排版</span></div>
    <p>单色模式的 12 个点色相完全相同，半径又都是按彩度算的，于是 12 颗珠子挤在
       一条射线上，叠成一根黑棒。所以绘制位置单独算一份：组内沿半径均匀铺开、
       相邻两个点左右交错（±6°），十二颗珠子变成两列斜排，每颗都点得到。
       <b>数据不动</b>——色相、彩度、色值还是原样，只多出 draw_hue / draw_radius
       两个给画和命中测试用的字段。</p>
  </div>
  <p class="note">环面是一张贴图，按 (尺寸, 明度) 缓存：180 段 × 径向 5 个插值点。
     拖动旋转时环一格都不重画，只重画点——这是拖起来顺的全部原因。窗口是非模态
     单例，关掉之前一直在，再次点菜单只是把它提到前面。非交互调用跳过窗口，直接在
     图上插一张色系方块图（每格 76px），回归就是拿它逐像素比对的。回归：
     <code>check_ring_palette.py</code> 1294 条（纯 Python：极坐标互逆、旋转一致、
     五种色系的明度彩度色相范围、同色相点不重叠）+ 
     <code>check_ring_palette_gimp.py</code> 23 条（真 GIMP：过程注册、像素等于配色、
     旋转后色相确实偏 90°）。真窗口探针 <code>show_ring_gui.py</code> 会点方块、
     点环、拖 40°，把前景色和旋转角都读回来比对。</p>""",
))


PAGES.append(dict(
    key='black-white',
    slug='black-white',
    title='黑白（Black & White，UI）',
    tag=('调色', 't-color'),
    count='13 个预设',
    area='Color',
    menu='SuperMrWang → Color → 黑白（UI）',
    menus=['SuperMrWang → Color → 黑白（UI）',
           '图层右键 → SuperMrWang → Color → 黑白（UI）'],
    menus_en=['SuperMrWang → Color → Black & White (UI)',
              'Layer right-click → SuperMrWang → Color → Black & White (UI)'],
    pdb='lb-plugin-black-white(image, drawables, preset, red, yellow, green, '
        'cyan, blue, magenta, tint-enabled, tint-color, tint-strength)',
    lede="""经典图像编辑器的「黑白」调整图层：六个色相滑块（红 / 黄 / 绿 / 青 / 蓝 /
       洋红）各自决定那一族颜色在灰度里占多重，外加一个可选的着色。GIMP 3 自带的
       「去色」只有明度 / 亮度 / 平均值三条路，给不了按颜色分开控制——所以这里用的是
       本项目自己的算子 <code>lb:rgb-domain-grayscale</code>。预览卡片标题栏的
       「对比」按钮可切到<b>左原图 / 右效果</b>分屏，拖动中间分割线即可看差异。""",
    body="""<div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>六个滑块怎么参与运算</h3><span class="pill">−200…300</span></div>
      <p>对每个像素先取 R/G/B 里的最大、中间、最小三个值，权重按<b>色族</b>取：</p>
      <p class="mono">gray = (max − mid) · w<sub>max</sub> + (mid − min) · w<sub>mid</sub> + min</p>
      <p>哪两个通道当 max / mid，就决定了用哪一对权重：R 与 G 是「黄」，G 与 B 是
         「青」，R 与 B 是「洋红」，单通道则用红 / 绿 / 蓝那一组。所以六个滑块不是六条
         通道曲线，而是<b>六对颜色组合</b>的权重。</p>
      <p><b>这意味着中性像素对这六个滑块免疫。</b>灰阶上 max = mid = min，公式退化成
         <code>min</code>，怎么调都不动——PS 同样如此。拿一张灰阶测试图去验证滑块，
         会得到「完全没反应」的假象，要看效果得用有颜色的像素。</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>预设从哪来</h3><span class="pill">13 组 + 自定</span></div>
      <p>只有「默认值」是 Adobe 公开的原始值：<b>40 / 60 / 40 / 60 / 20 / 80</b>。
         其余 12 个 Adobe 从未公开过滑杆数值——帮助文档只给了名字和效果描述。</p>
      <p>所以这里按<b>通道混合器里公开的</b>滤镜系数换算：单色权重 = 该通道的系数，
         复色权重 = 两个通道之和（红 + 黄 = 橙那一对），再把「较亮 / 较暗」做成整体
         ±20、「最黑 / 最白 / 中灰密度」取模型的三个边界（全 −200 / 全 300 / 全 0）。</p>
      <p>结论说清楚：这 12 组是<b>同一滤镜意图的等价起点</b>，不保证与某个具体版本
         逐位相同。挑一个当起点、再拖滑块，才是这个对话框的日常用法。</p>
    </div>
  </div>

  <div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>着色不是「灰度 × 颜色」</h3><span class="pill">bw-cal 标定</span></div>
      <p>凭直觉会写成 <code>out = gray × tint</code>。那个式子的问题是<b>白会变成 tint
         本身</b>：灰 255 乘暖橙，得到的就是暖橙，高光整片死掉。</p>
      <p>实测 PS 的做法是编码域的 SetLum 平移，撞到立方体边界后再收缩：中段
         <code>out = gray + tint − L</code>（L 是 tint 的 NTSC 亮度），所以白仍是白、
         黑仍是黑；只有撞到 0 / 1 的地方另起一段，沿「tint → 灰点」方向收敛。</p>
      <p>18 组色相 × 饱和度逐码吻合（最大 0.10 码、平均 0.01 码，即 16 位量化极限），
         旧的乘法实现在中段平均差 58 码。</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>着色强度</h3></div>
      <p>滑块是 0–100%：0 等于纯黑白，100% 是算子算出来的完整着色。中间值按线性插值回
         灰度，方便「只带一点点暖」这种用法。</p>
      <p>颜色框用的是 sRGB 的 <code>#RRGGBB</code>。别拿 <code>rgb(0.24,…)</code>
         的写法：Gegl 把它当线性坐标，显示会亮一档——这是本项目所有颜色参数共同的坑。</p>
    </div>
  </div>

  <div class="dl primary-dl">
    <div class="dl-head"><h3>预览：缩一次，之后只重跑算子</h3><span class="pill">拖动 ~15 ms</span></div>
    <p>带预览的对话框通常每次改参数都走一遍「复制图层 → 缩放 → 挂滤镜 → 烘焙 → 读
       像素」，4000px 的图上拖一次滑块就是几百毫秒。这里只在<b>第一次</b>把图层缩一份
       下来，留成一块 GEGL 缓冲；之后每次改参数只跑一遍
       <code>buffer-source → 算子</code>，440px 的预览十几毫秒，滑块跟得住手。</p>
    <p>拖动时先出 300px 的草稿，停手 260ms 再补一张 440px 的——先糊后清，但不会卡。</p>
  </div>
  <p class="note">图层上是<b>非破坏滤镜</b>：参数随时可改、眼睛图标随时可关。蒙版和通道
     没有滤镜栈（GIMP 3 实测：往蒙版 append 一条滤镜，API 不报错但渲染不受影响），
     所以这两类目标是直接写像素、靠撤销退回。注意<b>蒙版上黑白几乎不会变</b>：蒙版只有
     一张中性平面，六个滑块对它无效，要看着色。回归：
     <code>check_ps_adjustments.py</code> 64 条（三个插件一起：预设表自洽、非破坏、
     蒙版写像素、拒绝图层组、preset 走 PDB、预览跟着参数变）。</p>""",
))

PAGES.append(dict(
    key='channel-mixer',
    slug='channel-mixer',
    title='通道混合器（Channel Mixer，UI）',
    tag=('调色', 't-color'),
    count='6 个预设',
    area='Color',
    menu='SuperMrWang → Color → 通道混合器（UI）',
    menus=['SuperMrWang → Color → 通道混合器（UI）',
           '图层右键 → SuperMrWang → Color → 通道混合器（UI）'],
    menus_en=['SuperMrWang → Color → Channel Mixer (UI)',
              'Layer right-click → SuperMrWang → Color → Channel Mixer (UI)'],
    pdb='lb-plugin-channel-mixer(image, drawables, preset, monochrome, mono-r, '
        'mono-g, mono-b, mono-offset, rr-gain, rg-gain, rb-gain, r-offset, '
        'gr-gain, gg-gain, gb-gain, g-offset, br-gain, bg-gain, bb-gain, b-offset)',
    lede="""经典图像编辑器的「通道混合器」：每一路输出通道都是 R / G / B 三个源通道的
       加权和，再加一个常数；勾上「单色」就把三路合成一组系数转灰。与「黑白」的分工是：
       黑白按<b>色相</b>分配权重（红的、黄的、青的各自多亮），混合器按<b>通道</b>分配
       （红通道里掺多少绿）。预览标题栏的「对比」按钮可切到<b>左原图 / 右效果</b>分屏，
       拖动中间分割线看差异。""",
    body="""<div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>与 PS 对话框一一对应</h3><span class="pill">输出 / 源 / 常数</span></div>
      <ul class="deps">
        <li><b>输出通道</b> · 红 / 绿 / 蓝，切一次换一组滑块（三组各自记忆）</li>
        <li><b>源通道</b> · 三个滑块 −200…200%，正数加、负数先反相再相加</li>
        <li><b>常数</b> · −200…200%，直接给这条输出通道加减一个底</li>
        <li><b>单色</b> · 勾上后三路共用一组系数；输出通道下拉变灰</li>
        <li><b>总计</b> · 三个系数之和，超过 100% 标红——PS 在同一个位置给警告图标</li>
      </ul>
      <p>系数存在算子里的单位是 1.0 = 100%，界面按百分比显示。常数同理。</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>六个预设是官方数值</h3><span class="pill">逐位对齐</span></div>
      <p>这一支<b>不猜</b>：Adobe 帮助中心把六组黑白滤镜的系数写在了文档里，插件照抄：</p>
      <ul class="deps">
        <li>红外线 · 红 −70 / 绿 +200 / 蓝 −30</li>
        <li>蓝色滤镜 · 0 / 0 / 100</li>
        <li>绿色滤镜 · 0 / 100 / 0</li>
        <li>橙色滤镜 · 50 / 50 / 0</li>
        <li>红色滤镜 · 100 / 0 / 0</li>
        <li>黄色滤镜 · 34 / 66 / 0</li>
      </ul>
      <p>六个预设都会自动勾上「单色」并把系数写进那一组（PS 的预设也是这么做的）。</p>
    </div>
  </div>

  <div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>总计为什么要盯着</h3></div>
      <p>三个系数合计 100% 时，中性灰保持原亮度；超过 100% 画面整体变亮，高光先被削平
         ——这跟曲线把端点拉过 45° 是同一件事。所以超过 100% 时「总计」那行会变红。</p>
      <p>六个官方预设的系数都恰好合计 100%（红外线 −70 + 200 − 30 = 100），这也是它们
         看着「只是改了对比、整体不跑亮」的原因。</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>单色：一组系数管三路</h3></div>
      <p>勾上「单色」后，红 / 绿 / 蓝三路输出用同一组系数，结果是一张灰度图。这时
         输出通道下拉自动禁用——没有「哪一路」的概念了。</p>
      <p>反过来说：想把画面染成「暗部偏青、高光偏暖」这种分离色调，就该取消单色，三路
         各调一组。</p>
    </div>
  </div>

  <div class="dl primary-dl">
    <div class="dl-head"><h3>算子与原生的差别</h3><span class="pill">lb:channel-mixer-plus</span></div>
    <p>GEGL 官方有 <code>gegl:channel-mixer</code>，但它缺两样 PS 有的东西：<b>每通道
       常数</b>，以及<b>单色一组系数</b>（它把单色做成三路共用开关但系数要自己对齐）。
       本项目的 <code>lb:channel-mixer-plus</code> 把这两点补齐，同时<b>不</b>保留
       GIMP 版的 preserve luminosity——PS 的通道混合器没有这个选项，多一个反而对不上。</p>
    <p>算法就是 3×3 矩阵乘 + 每通道偏移，逐通道独立，所以红绿交界处不会有额外的混色。</p>
  </div>
  <p class="note">图层上是<b>非破坏滤镜</b>，蒙版 / 通道直接写像素。注意六个官方预设都是
     「合计 100% 的中性系数」，对纯灰蒙版等于恒等——想验证蒙版这条路真的写了像素，得
     自己改一组系数。回归同上：<code>check_ps_adjustments.py</code>，含「PV 回认 6/6」
     与「数值 = Adobe 官方表」两条硬断言。</p>""",
))

PAGES.append(dict(
    key='photo-filter',
    slug='photo-filter',
    title='照片滤镜（Photo Filter，UI）',
    tag=('调色', 't-color'),
    count='18 个预设',
    area='Color',
    menu='SuperMrWang → Color → 照片滤镜（UI）',
    menus=['SuperMrWang → Color → 照片滤镜（UI）',
           '图层右键 → SuperMrWang → Color → 照片滤镜（UI）'],
    menus_en=['SuperMrWang → Color → Photo Filter (UI)',
              'Layer right-click → SuperMrWang → Color → Photo Filter (UI)'],
    pdb='lb-plugin-photo-filter(image, drawables, preset, color, density, '
        'preserve-luminosity)',
    lede="""经典图像编辑器的「照片滤镜」：模拟在镜头前插一片彩色滤镜。滤镜色按密度叠到
       画面上，可选保留明度。18 个预设（加温 / 冷却 / 红橙黄绿青蓝紫洋红 / 深褐深红深蓝
       深祖母绿深黄 / 水下）+ 自定颜色。预览标题栏的「对比」按钮可切到
       <b>左原图 / 右效果</b>分屏，拖动分割线看差异。""",
    body="""<div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>三步，全在同一个白点上</h3><span class="pill">photo-filter-cal</span></div>
      <ol class="deps">
        <li>sRGB 编码值线性化，用标准 Bradford 转到 <b>D50</b> 的 XYZ</li>
        <li>逐通道乘 <code>k = (1 − d) + d · (filt<sub>XYZ</sub> / W<sub>50</sub>)</code>，d = 密度</li>
        <li>转回编码值；勾了保留明度就再做一次 W3C 的 SetLum + ClipColor</li>
      </ol>
      <p>前两步在线性 sRGB 里等价于一个常数 3×3 矩阵，每个 process 只算一次；逐像素只剩
         三次查表 + 九乘六加。所以 1 亿像素也不慢。</p>
      <p><b>白点是关键。</b>这一步原来是错的：把 D65→D50 的适配矩阵当成「锥响应」喂进去，
         推出来的矩阵是另一个，D50 档整片偏色。现在四个白点（D50/D55/D65/D75）都按标准
         锥响应现算。</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>密度与保留明度</h3></div>
      <p><b>密度</b>默认 25%（PS 的默认值）。0% 等于没效果，100% 是完全按滤镜色乘一遍。
         <b>保留明度</b>默认勾上：不勾的话加温滤镜会把画面整体压暗，勾上就只改色不改亮度
         ——这也是 PS 的默认。</p>
      <p>与标定数据逐档对账：12 档灰阶 + 6 档彩色，最大差 0.71 码、中位 0.36 码
         （<code>check_photo_filter.py</code>，标定目录不在时自动跳过）。</p>
    </div>
  </div>

  <div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>18 个预设的色值</h3><span class="pill">85 / 80 是公开的</span></div>
      <p>加温滤镜 85 与冷却滤镜 80 用的是被反复引用的实测色
         （<code>#EC8A00</code> / <code>#006DFF</code>）；81 / 82 与其余具名颜色按同名滤镜
         的常规色取值——PS 没有公开它们的 RGB。</p>
      <p>所以预设是<b>起点</b>：挑一个方向（暖 / 冷 / 某一种偏色），颜色框随时可以改成
         自己的色值，改完下拉自动落到「自定」。</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>为什么它是一条「滤镜」而不是混合</h3></div>
      <p>在 XYZ 里乘一个常数，等价于换了一层光源的<b>光谱透过率</b>——这正是镜头前插一
         片玻璃滤镜在物理上做的事。直接按屏幕 RGB 混色会得到「加了一层半透明色块」的
         观感，蓝天会发灰，而这里的蓝天会变深、变青，跟真实滤镜一致。</p>
    </div>
  </div>

  <div class="dl primary-dl">
    <div class="dl-head"><h3>预览与落地</h3><span class="pill">440px，拖动跟手</span></div>
    <p>预览走 <code>_shared/op_preview.py</code>：首次把图层缩一份留成 GEGL 缓冲，之后改
       参数只重跑一遍算子。拖动先出 300px 草稿、停手补 440px 精稿。</p>
    <p>图层上是<b>非破坏滤镜</b>；蒙版与通道没有滤镜栈，直接写像素、靠撤销退回。</p>
  </div>
  <p class="note">算法与 PS 的对账记在 <code>photo-filter-cal/RESULTS.md</code>：结论是
     <code>lb:xyz-multiply</code> 就是照片滤镜，三步定死之后逐码吻合。回归：
     <code>check_ps_adjustments.py</code> 里管插件这一层（预设回认 18/18、颜色不重复、
     preset 走 PDB 得到 #006DFF、密度 60% 落到 0.6、预览跟着参数变）。</p>""",
))


PAGES.append(dict(
    key='tricks',
    slug='tricks',
    title='花招（Tricks，UI）',
    tag=('合成', 't-blend'),
    count='六个配方',
    menu='SuperMrWang → Tricks → 红外模拟 / 线稿提取 / …',
    menus=['SuperMrWang → Tricks → 红外模拟 / 线稿提取 / 漂白 / 柔光 / 矢量插画 / 褪色胶片',
           '图层右键 → SuperMrWang → Tricks → 同上六条'],
    menus_en=['SuperMrWang → Tricks → Infrared / Pencil Sketch / Bleach Bypass / '
              'Orton Glow / Poster Illustration / Faded Film',
              'Layer right-click → SuperMrWang → Tricks → the same six'],
    pdb='lb-plugin-tricks-infrared(image, drawable, leaf, desat, sky)\n'
        'lb-plugin-tricks-sketch(image, drawable, width)\n'
        'lb-plugin-tricks-bleach(image, drawable, mute, contrast)\n'
        'lb-plugin-tricks-orton(image, drawable, radius, glow)\n'
        'lb-plugin-tricks-poster(image, drawable, levels, smooth, punch)\n'
        'lb-plugin-tricks-faded(image, drawable, lift, fade, desat, warm)',
    lede="""有些效果单个调整层做不出来，但三四层叠起来就能做出来。这六支配方就是
       那句「PS 里三十秒的事」：红外、线稿、漂白、柔光、矢量插画、褪色胶片——每支一次
       点击，每一步都摆在图层面板上，看得见、改得动、删得掉。""",
    body="""<p class="note">共同点：效果不在<b>一个</b>图层里，而在<b>顺序 + 混合模式 +
     不透明度</b>里。单看每一步都是现成算子（通道混合器、黑白、色相/饱和度、去色、
     反相、模糊），高级的地方全在怎么叠。所以它们没法塞进某一个调色对话框。</p>

  <div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>六支配方</h3><span class="pill">默认参数</span></div>
      <ul class="deps">
        <li><b>红外模拟</b> · 通道混合器（红 −70 / 绿 +200 / 蓝 −30）→ 黑白（滤色）
            → 色相/饱和度收彩度。叶子发白、天空压深。<code>leaf 180</code> /
            <code>sky −200</code> / <code>desat −0.45</code></li>
        <li><b>线稿提取</b> · 去色 → 反相 → 混合「颜色减淡」→ 高斯模糊。
            <b>模糊半径就是线宽</b>，<code>width 4</code></li>
        <li><b>漂白</b>（Bleach Bypass）· 去色层「叠加」→ 再压一层反差「柔光」。
            电影里那种高反差低彩度的粗粝感。<code>mute −0.35</code> /
            <code>contrast 16</code></li>
        <li><b>柔光</b>（Orton）· 复制 → 模糊 → 压白点 → 「滤色」。
            先压白点再滤色，光晕才落在中间调。<code>radius 28</code> /
            <code>glow 45</code></li>
        <li><b>矢量插画</b> · 先糊再色阶分离 → 提彩度。糊比色阶数更影响「像不像插画」。
            <code>levels 6</code> / <code>smooth 3</code> / <code>punch 35</code></li>
        <li><b>褪色胶片</b> · L 通道抬黑压白 → 去饱和 → 偏暖。黑位离开 0，
            画面才有雾。<code>lift 14</code> / <code>fade 10</code> /
            <code>desat −0.28</code> / <code>warm 14</code></li>
      </ul>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>每一步都留在图层面板上</h3><span class="pill">非破坏</span></div>
      <p>选中的图层被复制成 N 份，每份挂一条<b>非破坏滤镜</b>，默认按
         「<code>红外 1/3 · 通道混合器</code>」这样命名。参数随时能在图层属性里再改，
         不要了就点掉眼睛图标，整层删掉即还原——<b>原图一个像素都没动</b>。</p>
      <p>混合模式用 GIMP 3 的新式 <code>SCREEN</code> / <code>DODGE</code>。想复刻
         老版本 GIMP 的算法，把常量换成 <code>*_LEGACY</code> 即可，两条公式在灰阶上的
         差别肉眼可见。</p>
      <p>对话框里每支配方只有 1–4 根滑块，全部带实时预览；「确定」之后仍然是滤镜栈，
         不是烤死的像素。</p>
    </div>
  </div>

  <div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>两个 GIMP 3 的坑</h3><span class="pill">已绕开</span></div>
      <p><b>1. <code>gegl:posterize</code> 挂不上。</b>它在 GEGL 里标成了 hidden（没有
         菜单），<code>Gimp.DrawableFilter.new</code> 直接返回 NULL。要用 GIMP 自己包
         的那一层 <code>gimp:posterize</code>（<code>gegl:threshold</code> 同理）。</p>
      <p><b>2. 滤镜不 append 就不出图。</b><code>DrawableFilter</code> 建出来只是挂在
         对象上，没 <code>append_filter</code> 就 <code>update()</code>，画面和原图
         一模一样——看起来像「算法没生效」，其实是没挂上去。</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>实测</h3></div>
      <p><code>tools/check_tricks.py</code> 43 条断言跑在真实 GIMP 3.2 里，六支配方各
         自把「图画出来了」拆成可验证的三条：彩度确实下降（或上升）、亮度确实被压
         （<code>&lt; 0.93</code>）、单通道取值数确实塌到 <code>levels</code> 附近。
         反相层、复制层数、命名与混合模式也逐项核对，避免「看起来像」就算过。</p>
    </div>
  </div>""",
))

PAGES.append(dict(
    key='color-scope',
    slug='color-scope',
    title='色彩空间示波器（Color Scope）',
    tag=('观察', 't-noise'),
    count='三维点云',
    area='Observe',
    menu='SuperMrWang → Observe → 色彩空间示波器（Lab 点云）…',
    menus=['SuperMrWang → Observe → 色彩空间示波器（Lab 点云）…'],
    menus_en=['SuperMrWang → Observe → Color Scope (Lab point cloud)…'],
    pdb='lb-plugin-color-scope(image, drawable, count, view)',
    lede="""把整张图的每个像素搬进 CIELAB，画成一团能转的三维点云。左右是 a*（绿–品红），
       上下是 L*（明暗），进屏幕深浅的是 b*（蓝–黄）。外面那个歪的虚线框是 sRGB 色域
       边界——一个 RGB 立方体转到 Lab 里就不再是立方体，所以它本来就该歪。""",
    body="""<div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>一眼看两件事</h3><span class="pill">CIELAB</span></div>
      <p>这张图到底占了色域的哪一块——是不是全挤在中间那条灰轴上；以及是哪几个颜色
         撑起了画面。点云按深度排序后半透明叠加，密集处自然变亮，这就是「云」的质感，
         不是加滤镜。</p>
      <p>再聚类成几团，每团用最接近的中文色名标出它占了画面多少。拖拽旋转、滚轮缩放，
         双击复位；满意的角度可以「插入为图层」当素材。非交互调用给 count / view 直接出图。</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>为什么色域是个歪盒子</h3></div>
      <p>sRGB 立方体的 8 个顶点转到 Lab 之后不再是立方体：明度走立方根，色度轴缩放也
         不一样，于是变成上宽下窄的斜盒子。照着画出来才对，画成正方体反而假。</p>
      <p>拖动时按 1/3 抽稀画点保帧率，松手后补一帧全量。</p>
    </div>
  </div>

  <p class="note">回归 <code>tools/check_color_scope.py</code> 532 条 +
     <code>check_color_scope_gimp.py</code> 7 条：Lab 转换、色域包络、聚类占比与
     PDB 出图都逐项核对。</p>""",
))

PAGES.append(dict(
    key='histogram-scope',
    slug='histogram-scope',
    title='直方图观察（Histogram Scope）',
    tag=('观察', 't-noise'),
    count='九个色彩空间',
    area='Observe',
    menu='SuperMrWang → Observe → 直方图观察…',
    menus=['SuperMrWang → Observe → 直方图观察…'],
    menus_en=['SuperMrWang → Observe → Histogram Scope…'],
    pdb='lb-plugin-histogram-scope(image, drawable, space)',
    lede="""同一张图切到九个色彩空间看分布：RGB、HSV、HSL、HSI、HSY、Lab、LCh、XYZ、
       CMYK。RGB 里挤成一团的两块颜色，到 Lab 的 a* 轴上可能是分开的；HSL 里明度全堆在
       50% 附近，换到 HSV 就散开了。这些差别靠原图看不出来，靠一条直方图也看不出来。""",
    body="""<div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>同一个 256 桶，上限差三个数量级</h3><span class="pill">量纲</span></div>
      <p>这是这个面板存在的理由。RGB 是 0…255，Lab 的 L* 是 0…100、a*/b* 是 ±128，
         HSL 的 S 是 0…100，XYZ 的纯白只有 <code>0.8249</code>。统一按 0…1 分桶，Lab 的
         a*/b* 会挤成中间一根柱子；统一按 0…255，XYZ 的高光端会突然归零。</p>
      <div class="table-wrap"><table class="op-table">
        <thead><tr><th>空间</th><th>取数</th><th>量纲</th></tr></thead>
        <tbody>
          <tr><td>RGB</td><td><code>R'G'B'A u8</code></td><td>0…255，sRGB 编码值</td></tr>
          <tr><td>HSV / HSL</td><td><code>HSVA</code> / <code>HSLA float</code></td>
              <td>babl 给 0…1，乘 (360, 100, 100)</td></tr>
          <tr><td>HSI / HSY</td><td>无 babl 格式，照 <code>color-levels.h</code> 算</td>
              <td>H 0…360、S/I/Y 0…100</td></tr>
          <tr><td>Lab</td><td><code>CIE Lab alpha float</code></td>
              <td>L* 0…100，a*/b* ±128（D50）</td></tr>
          <tr><td>LCh</td><td><code>CIE LCH(ab) alpha float</code></td>
              <td>L* 0…100，C* 0…133，h 0…360</td></tr>
          <tr><td>XYZ</td><td><code>CIE XYZ alpha float</code></td>
              <td>白点是 <b>0.9642 / 1 / 0.8249</b>，不是 1 / 1 / 1</td></tr>
          <tr><td>CMYK</td><td><code>CMYK float</code></td>
              <td>四个版、无 alpha；分色随 GIMP 里的 ICC 配置变</td></tr>
        </tbody>
      </table></div>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>取色联动</h3></div>
      <p>鼠标停在直方图的某一桶上，底部就给出这一桶里像素的平均色和占比。Lab 的
         L*=54 那一桶平均是什么颜色、占了多少像素，直接读得出来。点一下锁住，再点取消。</p>
      <p>前提是 RGB 缩略和目标空间的分量来自<b>同一次</b>缩放：分两次读即使尺寸相同，
         重采样也不保证逐像素一致，桶里的像素索引就会和颜色对不上。</p>
    </div>
  </div>

  <div class="dl primary-dl">
    <div class="dl-head"><h3>叠加 / 分栏</h3><span class="pill">两种看法</span></div>
    <p><b>叠加</b>把几个分量画在同一片区域、共享纵轴，能比相对大小；<b>分栏</b>每个分量
       一条横带、各自归一化，能看清各自形状。两种需求本来就冲突，所以做成开关。
       叠加模式的横轴标 0%…100% 而不是具体量纲——三个分量量程不同，标一个会把另外
       两个也说成那个量程；分栏模式每带各自标自己的量程。</p>
  </div>

  <div class="dl primary-dl">
    <div class="dl-head"><h3>拖直方图直接改图层</h3><span class="pill">ACR 式编辑</span></div>
    <p>勾上 <b>Edit</b>，直方图底部浮出黑／灰／白三个三角，拖它们就是改当前空间的
       黑白场和 gamma，主画布实时跟随；松手落成一条可编辑的色阶滤镜，之后用
       「以插件界面编辑」还能回到对应的色阶对话框接着改。跟随当前空间：Lab 页改
       <code>lb:lab-levels</code>、HSV 页改 <code>lb:hsb-levels</code>，Channel 下拉
       选要调哪个分量。XYZ 没有色阶算子，那一页只读。</p>
    <p>手柄画在直方图的量纲上（跟柱子对齐），写进滤镜前按算子的
       <code>value_range</code> 钳位——RGB 的属性是 <code>in_low/in_high</code> 带
       通道前缀、Lab 的 L 是大写、a*/b* 输入黑白场收在 ±120、LCh 的 C* 只到
       132。这些不一样的地方写错一个，GEGL 会把整条参数丢弃、画面纹丝不动。</p>
  </div>

  <div class="dl primary-dl">
    <div class="dl-head"><h3>色相是环，不是线</h3><span class="pill">环形统计</span></div>
    <p>色相通道的 mean / SD 走环形统计（单位向量合向量的方向与长度），中位数和分位数
       在环上没有定义，显示「—」。用线性统计的话，350° 和 10° 会被平均成 180°——正好
       是反色。直方图本身仍然把环摊成一条线，所以红色处必然断开，这是环摊成线躲不掉的
       一刀。</p>
    <p>均值还有第二道闸：合向量长度低于 0.35 时它也显示「—」。一张橙色为主、掺了蓝色
       的照片，两个峰互相抵消，合向量只剩残差，报出来的角度可能指到画面里根本不存在的
       品红。这时底部说明行会写明「hue mean omitted」，SD 仍然照常给出，用来说明像素摊得
       有多开。</p>
  </div>

  <div class="dl">
    <div class="dl-head"><h3>面板布局</h3><span class="pill">自适应</span></div>
    <p>统计表六列按窗口宽度铺满整行，不再留一块只有色相用得上的空位；空间说明和
       取色提示合成底部两行，省下来的高度还给直方图。分栏时每带约 86px，通道名和
       量程标注之外还有空间画曲线。窗口高度跟分量数走：CMYK 四分量比其余八个空间
       多一带曲线和一行统计，会相应加高；拖到另一块屏也按那块屏的高度重算。</p>
  </div>

  <p class="note">回归 <code>tools/check_hist_space.py</code> 145 条（纯 Python）/
     176 条（带 numpy，含两路对拍）、<code>check_hist_edit.py</code> 681 条（编辑映射，
     纯 Python）+ <code>check_histogram_scope_gimp.py</code> 192 条：九空间的量纲、
     分桶、越界丢弃、取色、环形统计（含合向量长度截断）、插入图层尺寸，以及直方图
     拖手柄改色阶、落定成可编辑滤镜、XYZ 只读都逐项核对。</p>""",
))

PAGES.append(dict(
    key='filter-graph',
    slug='filter-graph',
    title='滤镜栈图（Filter Stack Graph）',
    tag=('工具', 't-tool'),
    count='常驻面板',
    area='Tools',
    menu='SuperMrWang → Tools → 滤镜栈图…',
    menus=['SuperMrWang → Tools → 滤镜栈图…'],
    menus_en=['SuperMrWang → Tools → Filter Stack Graph…'],
    pdb='lb-plugin-filter-graph(image, drawables)',
    lede="""把当前图层挂着的非破坏滤镜画成一条图：从上到下是输出 → 滤镜 1 → 滤镜 2
       → … → 原图层。每节标出算子名、被改过的参数、混合模式与不透明度；眼睛关掉的
       画虚线。面板跟着你选的图层走，也可以把整条链复制成文本。""",
    body="""<div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>为什么需要它</h3><span class="pill">常驻面板</span></div>
      <p>Tricks 那六支配方一次会挂 2–4 层滤镜，点完只看到「图层多了几个」，不知道谁在
         上面、谁在下面、谁把颜色吃掉了。GIMP 自带的「滤镜」列表是一列名字，不给顺序
         之外的任何信息，也不显示参数值。这条链是理解一支配方的唯一入口。</p>
      <p>从上往下读：<b>输出</b>在最上，接着是最近挂上的滤镜，一直到最底下的原图层。
         关掉眼睛的滤镜画成虚线，一眼看出哪一层没在起作用。</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>只列动过的参数</h3></div>
      <p><code>get_config()</code> 给出每个滤镜实例的参数，<code>pspec.default_value</code>
         给出默认值——拿它一比就只剩真正改过的滑块。色相饱和度有 28 个滑块，全列出来
         没法看；这里只显示你动过的那几个。</p>
      <p>混合模式与不透明度取自 <code>get_blend_mode()</code> /
         <code>get_opacity()</code>；注意图层不透明度是 0–100，滤镜的是 0–1，两者别混用。
         默认 <code>replace</code>（62）与 <code>normal</code>（28）都按「没混合」显示。</p>
    </div>
  </div>

  <div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>为什么不做成任意 DAG</h3><span class="pill">线性链</span></div>
      <p>GIMP 的非破坏滤镜栈本来就是一条线性链，画出来就是一竖条。真正的多输入图
         （<code>gegl:over</code> / <code>gegl:compose</code>）只存在于 .gegl XML，那是
         另一个工具。这里不假装能画 DAG。</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>读数不靠 XML</h3></div>
      <p>GEGL 3.2 的 Python 绑定里 <code>Gegl.Node.to_xml()</code> 与
         <code>create_child()</code> 一调就段错误，所以全部从 GIMP 侧的
         <code>drawable.get_filters()</code> 读——栈顶在前，与图层面板顺序一致。</p>
    </div>
  </div>

  <p class="note">回归 <code>tools/check_filter_graph.py</code> 50 条，包括 collect() /
     layout() / report_text() 的纯数据路径，不需要显示环境。</p>""",
))


PAGES.append(dict(
    key='channel-smooth',
    slug='channel-smooth',
    title='蓝通道磨皮',
    tag=('磨皮', 't-tone'),
    count='一键',
    menu='SuperMrWang → Retouch → Classic → 蓝通道磨皮',
    pdb='lb-plugin-channel-smooth(image, drawables, radius, detect, threshold, gain, group)',
    lede="""人皮肤在蓝通道上反差最大——痘印、色斑、毛孔在蓝通道里比红绿通道明显得多。这个插件复制蓝通道、找出「哪里比周围暗一截」，把那些点自动磨掉，平坦的皮肤一点不动。""",
    body="""  <div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>生成的结构</h3><span class="pill">一层 · 蒙版</span></div>
      <pre><code>蓝通道磨皮              组 · 穿透（带 alpha 时建组）
  └─ 磨皮（黑蒙版）       原图副本 + 高斯模糊滤镜 + 瑕疵蒙版
     原图层（不动，可以隐藏）</code></pre>
      <p>蒙版只在蓝通道「局部变暗」处涂白：那里显示模糊后的皮肤，其余地方蒙版黑、
         完全露出原图。恒等时（蒙版全黑）与原图逐像素相同。</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>两个半径各管什么</h3></div>
      <p><b>平滑半径</b>是高斯模糊的标准差，越大磨得越开；<b>瑕疵尺度</b>是检测蓝通道
         突变用的模糊半径，越大把越大的斑当作瑕疵。两者独立：想磨得柔但不误伤，
         就把瑕疵尺度调小、平滑半径调大。</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>继续编辑</h3></div>
      <p>半径在图层面板的滤镜里改；蒙版可以用白色柔边画笔补磨、黑色画笔还原。
         想留毛孔就降低「蒙版强度」，让磨皮只生效一部分。</p>
    </div>
  </div>

  <div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>和高低频磨皮的区别</h3></div>
      <p>高低频搭两张层靠手工涂，适合精修；通道磨皮是自动找出瑕疵一次磨好，
         适合快速批量。两者可以叠加：先通道磨皮去痘印，再高低频修影调。</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>性能</h3><span class="pill">512 工作尺寸</span></div>
      <p>蒙版在长边 512 的工作分辨率上算完再放大——蒙版本身是低频的，512 上算
         放大后边缘反而更顺，4000×6000 的图上也不会卡住。</p>
    </div>
  </div>

  <p class="note">回归 <code>tools/check_channel_smooth.py</code>（数学层，无需 GIMP）
     与 <code>tools/check_channel_smooth_gimp.py</code>（GIMP 侧结构 / 恒等 / 生效）。</p>""",
))


PAGES.append(dict(
    key='smart-smooth',
    slug='smart-smooth',
    title='智能磨皮（肤色选区）',
    tag=('磨皮', 't-tone'),
    count='一键',
    menu='SuperMrWang → Retouch → Classic → 智能磨皮',
    pdb='lb-plugin-smart-smooth(image, drawables, radius, threshold, gain, skin, preserve, group)',
    lede="""先用 YCrCb 认出「哪里是皮肤」，再只在皮肤上找局部纹理突变并磨掉。背景、衣服、天空完全不动；眉毛、眼睛、发际线靠大边缘护栏保留。""",
    body="""  <div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>生成的结构</h3><span class="pill">一层 · 蒙版</span></div>
      <pre><code>智能磨皮                  组 · 穿透（带 alpha 时建组）
  └─ 磨皮（蒙版）          原图副本 + 高斯模糊滤镜 + 肤色纹理蒙版
     原图层（不动，可以隐藏）</code></pre>
      <p>蒙版 = 肤色选区 × 纹理强度。皮肤之外恒为 0，所以背景和衣服一点不动；
         蒙版全黑时与原图逐像素相同。</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>为什么用 YCrCb</h3></div>
      <p>肤色在 Cr / Cb 平面上聚成一团，亮度 Y 单独处理。阴影里的皮肤不会因为是
         暗的就漏掉，蓝天、绿叶、灰白却被挡在外面。红唇再用 R−G / R−B 单独压低。</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>护栏与严格度</h3></div>
      <p><b>五官保护</b>用更宽尺度的亮度差识别大边缘，眉毛、眼睛、发际线处的蒙版
         会被压暗。<b>肤色严格度</b>越大选区越窄：如果背景被误磨，把它调高。</p>
    </div>
  </div>

  <div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>和蓝通道磨皮怎么选</h3></div>
      <p>蓝通道磨皮只找「比周围暗」的痘印，快、准、偏斑；智能磨皮先认肤色再抓
         纹理，整张脸更均匀，参数也多两个。可以叠加：先智能磨皮铺底，再蓝通道
         磨皮点掉顽固痘印。</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>继续编辑</h3><span class="pill">512 工作尺寸</span></div>
      <p>半径在图层面板的滤镜里改；蒙版可以用白色柔边画笔补磨、黑色画笔还原。
         蒙版在长边 512 上算完再放大，4000×6000 也不卡。</p>
    </div>
  </div>

  <p class="note">回归 <code>tools/check_smart_smooth.py</code>（数学层，无需 GIMP）
     与 <code>tools/check_smart_smooth_gimp.py</code>（GIMP 侧结构 / 恒等 / 生效 / 护栏）。</p>""",
))


PAGES.append(dict(
    key='surface-blur',
    slug='surface-blur',
    title='表面磨皮（双边滤波）',
    tag=('磨皮', 't-tone'),
    count='一键',
    menu='SuperMrWang → Retouch → Classic → 表面磨皮',
    pdb='lb-plugin-surface-blur(image, drawables, radius, preserve, skin-only, strictness, group)',
    lede="""普通高斯会把边缘一起抹掉。双边滤波给邻居的权重同时看「离得多近」和「颜色多像」——平坦皮肤被推平，眉毛、眼睛、发际线这些强边缘留住。这就是 PS「表面模糊」那一类做法。""",
    body="""  <div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>生成的结构</h3><span class="pill">一层 · 蒙版</span></div>
      <pre><code>表面磨皮                    组 · 穿透（带 alpha 时建组）
  └─ 表面模糊（蒙版）        原图副本 + 双边滤波滤镜 + 可编辑蒙版
     原图层（不动，可以隐藏）</code></pre>
      <p>滤镜是 <code>gegl:bilateral-filter</code>，保边来自算子本身，不需要先找瑕疵。
         蒙版默认用 YCrCb 肤色选区：只磨皮肤，背景一点不动；可在对话框切「整层」。</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>半径与边缘保护</h3></div>
      <p><b>半径</b>越大，抹平的范围越宽。<b>边缘保护</b>（0–100，默认 8）决定颜色差
         对模糊的阻挡：越大越守住边缘和毛孔，调到 0 就退化成普通高斯，连边缘一起糊。</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>只磨皮肤 / 整层</h3></div>
      <p>默认「只磨皮肤」用肤色选区挡住背景，人像最稳。要磨的细节不在肤色内（比如
         静物、灰调背景）就切「整层」，蒙版全白，再用黑色画笔把要保护的地方涂回去。</p>
    </div>
  </div>

  <div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>和另外三种磨皮怎么分工</h3></div>
      <p>通道磨皮 / 智能磨皮是先算「哪里要磨」的蒙版再高斯，适合定点去痘印斑块；
         表面磨皮靠算子保边、整块皮肤一起推平，更适合大面积均匀化和收毛孔。
         四者共用 <code>Retouch → Classic</code>，可按需叠加。</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>继续编辑</h3><span class="pill">512 工作尺寸</span></div>
      <p>半径和边缘保护在图层面板的滤镜里改；蒙版用白色柔边画笔补磨、黑色画笔还原。
         肤色蒙版在长边 512 上算完再放大，4000×6000 也不卡。</p>
    </div>
  </div>

  <p class="note">回归 <code>tools/check_surface_blur.py</code>（数学层，无需 GIMP）
     与 <code>tools/check_surface_blur_gimp.py</code>（GIMP 侧结构 / 恒等 / 生效 / 保边）。
     注：GIMP 3 里 <code>gegl:gaussian-blur-selective</code> 无法挂进非破坏滤镜栈，故用双边滤波。</p>""",
))


PAGES.append(dict(
    key='texture-restore',
    slug='texture-restore',
    title='质感还原（防塑料脸）',
    tag=('磨皮', 't-tone'),
    count='两层',
    menu='SuperMrWang → Retouch → Classic → 质感还原',
    pdb='lb-plugin-texture-restore(image, drawables, radius, detail, texture, pore, protect, skin-only, strictness, group)',
    lede="""磨完皮的皮肤太平，看起来像塑料。质感还原把磨皮前的细纹理按蒙版叠回去：幅度小的毛孔留下，幅度大的痘印压掉——皮肤有质感，瑕疵不跟着回来。""",
    body="""  <div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>生成的结构</h3><span class="pill">两层 · 双蒙版</span></div>
      <pre><code>质感还原                    组 · 穿透（带 alpha 时建组）
  ├─ 3 · 质感（细纹理）      颗粒合并 · 不透明度 = 质感量
  │                          高通滤镜 + 幅度筛选蒙版
  ├─ 2 · 磨皮（影调）        高斯模糊 + 肤色蒙版
     原图层（不动，可以隐藏）</code></pre>
      <p>磨皮层管平滑，质感层管纹理。两层都是非破坏滤镜，蒙版都能用画笔改。</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>为什么不会把痘印叠回来</h3></div>
      <p>质感层蒙版按「细节幅度」筛：原图和自身模糊的差小于<b>毛孔上限</b>就全留，
         大于<b>瑕疵截止</b>就全压，中间平滑过渡。红痘、黑斑这类大突变被挡住，
         毛孔和细纹能通过。</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>两个半径各管什么</h3></div>
      <p><b>平滑半径</b>决定磨掉多大尺度的色块；<b>细节半径</b>决定叠回多细的纹理，
         要明显小于平滑半径。质感量（0–100）就是质感层不透明度：0 纯磨皮，
         100 全细节。</p>
    </div>
  </div>

  <div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>和高低频的分工</h3></div>
      <p>高低频把原图拆成两层、叠起来仍是原图，适合手工修细节。质感还原是一键成品：
         先磨皮再把细纹理叠回去，专治「磨太过、像塑料」。两者都在
         <code>Retouch → Classic</code>。</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>继续编辑</h3><span class="pill">512 工作尺寸</span></div>
      <p>不透明度直接调图层；高斯和高通在图层面板滤镜里改；蒙版用白色柔边画笔补质感、
         黑色画笔还原。蒙版在长边 512 上算完再放大，大图不卡。</p>
    </div>
  </div>

  <p class="note">回归 <code>tools/check_texture_restore.py</code>（数学层，无需 GIMP）
     与 <code>tools/check_texture_restore_gimp.py</code>（GIMP 侧结构 / 蒙版 / 恒等 / 生效 / 瑕疵抑制）。</p>""",
))


PAGES.append(dict(
    key='three-band',
    slug='three-band',
    title='三频分离（色调 / 光影 / 细节）',
    tag=('磨皮', 't-tone'),
    count='三层',
    menu='SuperMrWang → Retouch → Classic → 三频分离',
    pdb='lb-plugin-three-band(image, drawables, r-large, r-mid, skin-only, strictness, group)',
    lede="""双频只有影调和细节两层。三频再拆出一层中频专管「哪里亮、哪里暗」——颜色和毛孔都放在别的层，修光影互不干扰。三层叠回去严格等于原图。""",
    body="""  <div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>生成的结构</h3><span class="pill">三层 · 恒等</span></div>
      <pre><code>三频分离                    组 · 穿透（带 alpha 时建组）
  ├─ 3 · 高频（细节）        颗粒合并
  ├─ 2 · 中频（光影）        颗粒合并 · 中性灰打底
  ├─ 1 · 低频（色调）        正常
     原图层（不动，可以隐藏）</code></pre>
      <p>低频 L = 高斯模糊(原图, 大半径)，中频 M = 0.5 + 模糊(中半径) − L，
         高频 H = 0.5 + 原图 − 模糊(中半径)。两次颗粒合并各减 0.5，
         L + M + H − 1 正好回到原图。</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>中频是修光影的关键</h3></div>
      <p>中频层中性灰打底，单独看是一片灰。用柔边白笔涂 = 提亮，黑笔涂 = 压暗，
         改的是「局部明暗」而不是颜色——额头、颧骨、眼窝的干净光影就在这一层修，
         低频的颜色和高频的毛孔完全不受影响。</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>两个分频半径</h3></div>
      <p><b>色调半径</b>（大）决定低频和中频的分界，越大颜色层吃掉越多；
         <b>细节半径</b>（小）决定中频和高频的分界，越小高频留下越多毛孔。
         半径改不了就重新运行一次插件。</p>
    </div>
  </div>

  <div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>和双频高低频的分工</h3></div>
      <p>高低频两层够用，但「颜色」和「光影」挤在同一个低频层里。三频把它们拆开：
         低频只管色块、中频只管明暗、高频只管纹理。要精修人像光影时更顺手，
         三组都在 <code>Retouch → Classic</code>。</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>只处理皮肤</h3><span class="pill">严格恒等</span></div>
      <p>默认用 YCrCb 肤色选区：非皮肤处三段退化为「原图 / 中灰 / 中灰」，
         合成仍是原图，背景一点不动。可切整层处理静物或灰调背景。</p>
    </div>
  </div>

  <p class="note">回归 <code>tools/check_three_band.py</code>（数学层，无需 GIMP）
     与 <code>tools/check_three_band_gimp.py</code>（GIMP 侧结构 / 恒等 / 三层内容 / 中频可修 / 肤色）。</p>""",
))


PAGES.append(dict(
    key='highpass-sharpen',
    slug='highpass-sharpen',
    title='高反差保留锐化',
    tag=('锐化', 't-detail'),
    count='一层',
    menu='SuperMrWang → Retouch → Classic → 高反差保留锐化',
    pdb='lb-plugin-highpass-sharpen(image, drawables, radius, softlight, protect-skin, strictness, group)',
    lede="""比 USM 更稳的经典锐化：只把边缘的局部反差推起来，平坦区一分不动。默认蒙版保护已经磨皮的皮肤，只锐五官、发丝和衣服。""",
    body="""  <div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>生成的结构</h3><span class="pill">一层 · 蒙版</span></div>
      <pre><code>高反差保留锐化              组 · 穿透（带 alpha 时建组）
  └─ 锐化（高通 + 蒙版）      原图副本 + 高通滤镜
                              叠加 / 柔光 + 可编辑蒙版
     原图层（不动，可以隐藏）</code></pre>
      <p>高通层用 <code>gegl:high-pass</code>（contrast=2），输出纯中灰 + 局部突变。
         叠加模式下中灰 = 恒等：没有高频的平坦区完全不变，只有边缘被推反差。</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>为什么保护皮肤</h3></div>
      <p>皮肤已经磨过皮，再锐化会把毛孔和痘印重新拽回来。蒙版默认 = 1 − 肤色选区：
         皮肤涂黑受保护，五官、发丝、衣服留白被锐化。要整层锐化就关掉「保护皮肤」。</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>半径与模式</h3></div>
      <p><b>细节半径</b>越小留得越细（1–2 px 锐睫毛发丝，3–5 px 锐轮廓）。
         <b>叠加</b>反差强、<b>柔光</b>温和，皮肤敏感或出现白边时切柔光。
         不透明度就是锐化强度，通常 30–70%，过高会出光晕。</p>
    </div>
  </div>

  <div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>精修链的最后一环</h3></div>
      <p>磨皮 → 高低频修明暗 → 三频修光影 → 质感还原 → <b>高反差锐化</b>：
         到这一步人像精修链就闭环了。锐化放最后，前面磨平的皮肤不会被重新拽回。</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>继续编辑</h3></div>
      <p>半径和模式在图层面板改，强度调图层不透明度；蒙版用白色柔边画笔补锐、
         黑色画笔还原。肤色蒙版在长边 512 上算完再放大，大图不卡。</p>
    </div>
  </div>

  <p class="note">回归 <code>tools/check_highpass_sharpen.py</code>（数学层，无需 GIMP）
     与 <code>tools/check_highpass_sharpen_gimp.py</code>（GIMP 侧结构 / 恒等 / 生效 / 柔光 / 蒙版）。</p>""",
))


PAGES.append(dict(
    key='split-tone',
    slug='split-tone',
    title='分离色调',
    tag=('调色', 't-color'),
    count='滤镜',
    menu='SuperMrWang → Color → Grade → 分离色调',
    pdb='lb-plugin-split-tone(image, drawables, settings, output)',
    lede="""暗部染一个色、亮部染另一个色，中间平滑过渡。经典配方是暗部蓝青 + 高光暖橙——电影感的来源。""",
    body="""  <div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>两个色轮</h3><span class="pill">非破坏滤镜</span></div>
      <pre><code>阴影色相 / 强度    只作用在暗部（亮度 &lt; 0.30）
高光色相 / 强度    只作用在亮部（亮度 &gt; 0.70）
平衡 -100…100      分界左右平移，正 = 高光范围扩大
过渡 0…100         分界软硬度，50 接近 Lightroom</code></pre>
      <p>亮度按 Rec.709 伽马域算，两条分界之间用 <code>smoothstep</code> 过渡。
         染色用「同明度轮盘色」：tint = HSV(轮盘色相, 1, 当前 V)，
         混入比例 t = 强度/100 × 带权重。所以<b>只改色不改明暗</b>，
         黑仍是黑、白仍是白。</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>用本项目自己的算子</h3></div>
      <p>底层是 <code>lb:color-grading</code> 的阴影 / 高光两个轮盘，
         中间调与全局轮盘固定为 0。GIMP 自带算子没有分离色调，
         这四项直接写进滤镜配置，预览与成品是同一段代码。</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>调参</h3></div>
      <p>重开对话框会从已有滤镜读回参数。输出可选非破坏滤镜、覆盖当前层、
         或复制到新层。互补色方向混合会自然去饱和（掺灰），
         不会绕色相环翻转——这是轮盘染色的物理语义。</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>注意</h3></div>
      <p>纯黑 / 纯白染不上色：同明度染色的 V=0 / 1 决定了它只能是黑 / 白。
         这是正确语义，不是 bug；想给极暗极亮处上色，先用曲线把亮度拉开。</p>
    </div>
  </div>

  <p class="note">回归 <code>tools/check_split_tone.py</code>（数学层，无需 GIMP）
     与 <code>tools/check_split_tone_gimp.py</code>（GIMP 侧结构 / 恒等 / 生效 / 平衡 / 输出）。</p>""",
))

PAGES.append(dict(
    key='levels',
    slug='levels',
    title='色阶（Levels，UI）',
    tag=('调色', 't-color'),
    count='八个空间 · 8 个入口',
    area='Color',
    menu='SuperMrWang → Color/Grade → 色阶（UI）',
    menus=['SuperMrWang → Color/Grade → 色阶（UI）…',
           '图层右键 → SuperMrWang → Color/Grade → 色阶（UI）…'],
    menus_en=['SuperMrWang → Color/Grade → Levels (UI)…',
              'Layer right-click → SuperMrWang → Color/Grade → Levels (UI)…'],
    pdb='lb-plugin-levels(image, drawables, preset, comp-in-black … blue-out-white)',
    lede="""经典 Levels 的那个版式：三个输入框压在直方图上，两个输出框压在渐变条上，
   拖的是直方图底边的小三角，<b>不是滑块</b>。这里先做 RGB 一份，再按同一个模子铺到
   Lab / LCh / HSL / HSB / HSI / HSY / CMYK 七个色彩空间：每个分量五个字段，
   共 <b>8 个菜单项</b>。""",
    body="""<div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>PS 的五段，一段不少</h3><span class="pill">零滑块</span></div>
      <p>从上到下：<b>Preset</b> 与 <b>Channel</b> 两个下拉；<b>Input Levels</b> 三个框
         （黑场 / 灰点 / 白场）等宽并排在直方图正上方；<b>直方图</b> 底边三个三角；
         <b>Output Levels</b> 两个框，左一个右一个、中间留空；最后一条固定黑→白
         渐变条，两端各一个三角。</p>
      <p>改值只有两条路：<b>拖三角</b>，或者<b>在框里敲数字</b>。点直方图任意位置，
         最近的那个三角会跳过来——PS 就是这个行为。对话框里没有任何一根滑块，
         这是它和「通用套壳」最直观的区别。</p>
      <p>灰点拖到哪儿，反解成 gamma：设 <code>r = (mid − lo) / (hi − lo)</code>，
         则 <code>gamma = −ln r / ln 2</code>。往左拖 r 变小、gamma 变大，画面提亮，
         与 PS 同向。黑场三角会被白场顶住，互钳 1 个单位，不会穿过去。</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>为什么一个模子能套八个空间</h3><span class="pill">量程参数化</span></div>
      <p>八个算子的属性结构完全一样：每个分量都是
         <code>in_black / in_grey / in_white / out_black / out_white</code> 五个
         double。差别只在<b>分量个数</b>和<b>量程</b>。</p>
      <p>所以对话框只写一份（<code>plugin/_shared/levels_ui.py</code>），每支插件只交
         一张分量表：算子名、菜单名、分量前缀、五个字段的上下限与默认值、渐变条
         取哪种色。换一个空间不改一行界面代码。</p>
      <p>RGB 那份是唯一的例外：它有「合成 + 三个单通道」四组，共 20 个属性，
         走的是同一套版式、自己的属性表。</p>
    </div>
  </div>

  <div class="dl primary-dl">
    <div class="dl-head"><h3>八个空间，八套量程</h3><span class="pill">照抄 value_range</span></div>
    <div class="table-wrap"><table class="op-table">
      <thead><tr><th>入口</th><th>分量</th><th>量程</th><th>输入黑 / 白的上限与下限</th></tr></thead>
      <tbody>
        <tr><td><b>色阶</b>（RGB）</td><td>合成 · R · G · B</td><td>0…255</td>
            <td>整段 0…255</td></tr>
        <tr><td><b>Lab</b></td><td>L · a · b</td><td>L 0…100；a / b −128…127</td>
            <td>L 输入黑 ≤ 95、输入白 ≥ 5；a / b 输入黑 ≤ 120、输入白 ≥ −120</td></tr>
        <tr><td><b>LCh</b></td><td>L · C · H</td><td>0…100 / 0…132 / 0…360</td>
            <td>整段</td></tr>
        <tr><td><b>HSL · HSB · HSI · HSY</b></td><td>H · 第二分量 · 第三分量</td>
            <td>H 0…360；其余 0…100</td><td>整段</td></tr>
        <tr><td><b>CMYK</b></td><td>C · M · Y · K</td><td>0…100</td><td>整段</td></tr>
      </tbody>
    </table></div>
    <p>这张表不是排版偏好，是<b>算子本身的规定</b>。GEGL 对超出
       <code>value_range</code> 的属性不是钳位，而是<b>整条丢弃、悄悄回默认值</b>：
       界面上看着改到了 100，画面上一点没动。所以回归直接从 pspec 读
       <code>minimum</code> / <code>maximum</code> / <code>default_value</code>
       逐个对拍，而不是信插件里写的常数。</p>
  </div>

  <div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>直方图从哪来</h3><span class="pill">babl 目标格式</span></div>
      <p>五个空间能直接要：<code>CIE Lab alpha float</code>、
         <code>CIE LCH(ab) alpha float</code>、<code>HSLA float</code>、
         <code>HSVA float</code>、<code>CMYK float</code>。读一遍图层、按目标格式
         取 float 分量，就是那个空间的真实分布。</p>
      <p><b>不从 RGB 自己转</b>：Lab 的 D50 白点、CMYK 的分色口径都在 babl 里，
         自己算一遍必然和算子对不上，直方图会指着一个算子根本不在的位置。</p>
      <p>HSI / HSY 在 babl 里没有格式，只能自己算：按
         <code>common/color-levels.h</code> 的公式——HSI 用余弦定义的色相，
         HSY 用六扇区 + Rec.601 亮度。同一份头文件、同一组常数，所以和算子一致。</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>柱子按分量上色</h3><span class="pill">逐柱填充</span></div>
      <p>色相分量画成彩虹：每根柱子按自己所在的色相取色，一眼看出分布落在哪个
         色区；Lab 的 a 是绿→品红、b 是蓝→黄；CMYK 是白→墨。灰阶分量保持单色。</p>
      <p>这里踩过一个 cairo 的坑：把 256 根柱子的路径攒起来、最后统一
         <code>fill()</code> 一次，只会用<b>最后一个</b> source——整片刷成同一个颜色。
         必须逐柱 <code>set_source</code> + <code>fill</code>。</p>
    </div>
  </div>

  <div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>没有缩略图：主画布实时</h3><span class="pill">临时副本</span></div>
      <p>对话框里不放缩略图，收窄一半，但<b>不是盲调</b>：打开时在原图层上方插一条
         临时副本、挂同名滤镜，拖三角时只改副本的参数，主画布逐帧跟着变。</p>
      <p>关窗或取消直接 <code>remove_layer</code> 删副本，原层的像素与滤镜栈一个字节
         都不动。用副本而不是给原层挂滤镜，是因为 GIMP 3.2 没有
         <code>remove_filter</code>——挂了就摘不掉，取消也就谈不上零改动。</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>三个坑</h3></div>
      <p><b>① 属性名的大小写照抄 C 源码。</b>GEGL 属性在 GObject 层是连字符形式，
         但前缀大小写会原样保留：Lab 是 <code>L-in-black</code>（大写 L），
         LCh 是 <code>l-in-black</code>。抄混了就是整条滤镜参数全对不上。</p>
      <p><b>② 量程超一点就整条丢弃。</b>见上表：不是钳位，是回默认值。</p>
      <p><b>③ CMYK 是四通道、不是 RGB+alpha。</b>按「最后一列是 alpha」截断，
         会把 K 板整条丢掉，直方图上黑版永远是空的。</p>
    </div>
  </div>

  <div class="dl primary-dl">
    <div class="dl-head"><h3>平铺所有通道</h3><span class="pill">Tile all channels</span></div>
    <p>Channel 下拉旁边有一个 <b>Tile all channels</b> 复选框。勾上后每个分量各占一张
       小卡（RGB 是合成 / R / G / B 四张，分量色阶是每个分量一张），卡里有自己的
       直方图、输出渐变条和一行读数——输入黑 / 灰点 / 白场与输出黑白场都写在那行上，
       不用切下拉就能比对所有通道的黑白场。</p>
    <p>小卡和主面板一样<b>可以直接拖</b>：拖直方图底边的三角、点直方图、拖输出条两端
       都会改那个分量，并把当前分量切到它（蓝框标出当前卡，上方数值框与预设 / Auto /
       Reset 跟着走）。取消勾选回到原来的单通道版式，改过的值保留。</p>
  </div>
  <p class="note">图层上是<b>非破坏滤镜</b>，参数随时可改、眼睛图标随时可关；重开对话框
     会复用已有滤镜，不会叠第二条（连应用两次等于把结果再映射一遍，和对话框里看到的
     完全是两回事）。蒙版与通道没有滤镜栈，这两类目标是直接写像素、靠撤销退回。
     回归：<code>check_levels_dialog.py</code> 62 条（RGB 那支：版式、手柄、gamma 互逆、
     端点互顶、预设只改当前通道、Auto 端点、副本实时、应用不叠条）、
     <code>check_levels_family.py</code> 186 条（七支：属性名与算子对拍、量程与默认值、
     直方图 256 桶非空、换分量、关窗干净、14 个入口），
     <code>check_tile_ui.py</code> 96 条（平铺视图：开关默认关、小卡独立编辑、蓝框跟随、回切保留；
     曲线底板的直方图、网格分格、CMYK 互补色渐变、主线按分量配色与取色器、Preview / Pick
     两个按钮互相独立）。</p>""",
))



PAGES.append(dict(
    key='agx',
    slug='agx',
    title='AgX 色调映射（AgX，UI）',
    tag=('调色', 't-color'),
    count='原色内缩 · 对数曝光 S 曲线',
    area='Color',
    menu='SuperMrWang → Color → Look → AgX → AgX（UI）…',
    menus=['SuperMrWang → Color → Look → AgX → AgX（UI）…'],
    menus_en=['SuperMrWang → Color → Look → AgX → AgX (UI)…'],
    pdb='lb-plugin-agx(image, drawable, params, output)',
    lede="""Blender 与 darktable 的 AgX 思路：先把原色朝白点收一收（inset），再逐通道走
   对数曝光和一条 S 曲线，最后把原色放回去（outset）。逐通道曲线单独弯折时高光会
   往某个原色硬偏（亮红变橙、亮蓝变紫），AgX 让三条通道先「串一点色」，高光多是
   平滑褪白；配合色相保护，整体影调更接近胶片肩膀。做成了非破坏的活滤镜。""",
    body="""<div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>管线：七步</h3><span class="pill">lb:agx</span></div>
      <p><b>①</b> 感知 sRGB 解码成线性 RGB，乘 <code>2^exposure</code>。<br>
         <b>②</b> 乘内缩矩阵（Blender AgX Log 常量，按原色内缩 0…100% 在单位阵与全量
         之间插值），行和恒为 1，灰轴不动；记下内缩后的色相。<br>
         <b>③</b> 逐通道算对数曝光
         <code>x = (log2(max(c/0.18, ε)) − black_ev) / (white_ev − black_ev)</code>，钳到 0…1。<br>
         <b>④</b> 三段曲线：<code>x</code> 小于 18% 枢轴走缩放 sigmoid（或幂函数回退）做 toe，
         枢轴附近是斜率 <code>contrast × range / 16.5</code> 的直线，以上走 shoulder；
         曲线对 18% 中灰不动（编码值 0.18^(1/2.2)）。<br>
         <b>⑤</b> look：在编码域绕 Rec.709 亮度调饱和度，再按 <code>pow(·, 2.2)</code> 线性化。<br>
         <b>⑥</b> 按保留色相 0…100% 用环形最短差把内缩时的色相混回来，乘内缩矩阵的逆外扩。<br>
         <b>⑦</b> sRGB 编码，按强度与原图线性混合；alpha 原样。</p>
      <p>曲线公式在 C（<code>ops/agx/agx.c</code>）与插件 Python（<code>eval_pixel</code>）
         各一份，回归里真像素对拍 ≤2 码（实测 0.5 码）。</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>四个预设</h3><span class="pill">强度不变</span></div>
      <p><b>AgX Base</b>　对比度 2.4 · 保留色相 60% · 原色内缩 100%<br>
         <b>Punchy</b>　曝光 +0.08 EV · 对比度 3.4 · 饱和 115% · 保留色相 50%<br>
         <b>Smooth</b>　对比度 2.0 · 保留色相 100% · 内缩 35%<br>
         <b>Neutral</b>　对比度 2.6 · 保留色相 0% · 内缩 0%（纯逐通道曲线）</p>
      <p>预设只改影调 / 色彩参数，不碰强度；改任意滑块后状态栏变成「自定义」。</p>
    </div>
  </div>

  <div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>八个滑块与真实曲线</h3><span class="pill">看得到的结果</span></div>
      <p><b>曝光</b>（±4 EV，施加在曲线之前）· <b>对比度</b>（0.5…8，曲线枢轴斜率）·
         <b>白点 / 黑点</b>（相对 18% 灰的 EV）· <b>饱和度</b>（0…200%）·
         <b>保留色相</b>（0…100%）· <b>原色内缩</b>（0…100%）· <b>强度</b>（0…100%，
         0% 逐字节等于原图）。toe / shoulder 曲率（power）不进对话框，但随状态串与
         活滤镜保留。</p>
      <p>上方曲线图画的是当前参数下真正的色调曲线（横轴黑点→白点的对数曝光，纵轴
         gamma 编码输出），虚线是 18% 中灰，圆点是枢轴——拖任何滑块它都跟着变。</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>状态串与不变量</h3><span class="pill">a1</span></div>
      <p>参数串 <code>a1 exposure white_ev black_ev contrast toe_power shoulder_power
         saturation preserve_hue primaries strength</code>，非交互模式用它写参数。
         灰轴输入（r=g=b）输出仍是灰；饱和度 0 时任意颜色输出都是灰。</p>
      <p>打开对话框即在原层上方插临时副本、主画布实时变；应用后挂成活滤镜，重开读回
         并复用同一条（不会叠第二条）；另可选写入本层。登记进
         <code>edit_targets.py</code>，「以插件界面编辑」同样能拉起这个对话框。</p>
      <p>回归 <code>check_agx_ui.py</code> 88 项：过程注册与菜单、状态串往返 / 钳位 /
         预设匹配、sRGB 往返、内缩×外扩=单位阵、行和为 1、四种曲线单调且过黑 / 白端与
         18% 枢轴、灰轴保持、饱和度 0 出灰、高光不剪成纯白、九组状态真像素对拍 ≤2 码、
         强度 0 逐字节等于原图、活滤镜挂载 / 复用 / 读回 / 烘焙、对话框控件双向同步 /
         预设 / 重置 / 曲线可画 / config 预填 / 有滤镜以滤镜为准、属性名与写读往返、
         非交互 PDB filter 与 replace 两种输出。</p>
    </div>
  </div>""",
))


PAGES.append(dict(
    key='replace-color',
    slug='replace-color',
    title='替换颜色（Replace Color，UI）',
    tag=('调色', 't-color'),
    count='Lab 选区 · HSL 替换',
    area='Color',
    menu='SuperMrWang → Color → Grade → Replace Color → 替换颜色（UI）…',
    menus=['SuperMrWang → Color → Grade → Replace Color → 替换颜色（UI）…'],
    menus_en=['SuperMrWang → Color → Grade → Replace Color → Replace Color (UI)…'],
    pdb='lb-plugin-replace-color(image, drawable, params, output)',
    lede="""Photoshop 的「替换颜色」：不用先画选区，给一个取样色和模糊度，算法自己
   圈出一片相似颜色，再只改这片颜色的色相 / 饱和度 / 明度。选区在 CIELAB 里按
   感知距离算，灰阶和饱和色一视同仁，边缘用 smoothstep 软过渡。做成了非破坏的
   活滤镜，重开读回。""",
    body="""<div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>四步管线</h3><span class="pill">lb:replace-color</span></div>
      <p><b>①</b> 取样色与像素都按 sRGB EOTF 解码 → 线性 sRGB → XYZ(D65) → CIELAB，
         在 Lab 里算 ΔE76 距离。<br>
         <b>②</b> 模糊度 <code>f</code>∈[0, 200] 映射成外半径 <code>tol = 2 + 0.40·f</code>
         （Lab 单位），内半径 <code>inner = 0.30·tol</code>：<code>d ≤ inner</code> 全选，
         <code>inner…tol</code> 之间 smoothstep 软过渡，<code>d ≥ tol</code> 不选。
         <code>f = 0</code> 只选中几乎同色的像素。<br>
         <b>③</b> 选中像素转 HSL：<code>h += hue/360</code>（环绕）、
         <code>s *= 1 + saturation/100</code>（钳 0…1）、明度向白（正）或向黑（负）
         按比例移动 <code>l += (lightness/100)·(1−l)</code> 或 <code>·l</code>。<br>
         <b>④</b> 按 <code>权重 × 强度</code> 与原像素线性混合；alpha 原样保留。
         色相 / 饱和度 / 明度全为 0 时逐字节等于原图。</p>
      <p>同一套公式在 C（<code>ops/replace-color/replace-color.c</code>）与插件
         Python（<code>eval_pixel</code>）各一份，回归里真像素对拍 ≤2 码。</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>对话框</h3><span class="pill">实时预览</span></div>
      <p><b>取样色</b>：色块打开取色器（可吸画面取色）· <b>模糊度</b>（0…200）·
         <b>色相</b>（±180°）· <b>饱和度</b>（±100，−100 出灰、+100 翻倍）·
         <b>明度</b>（±100，−100 黑 / +100 白）· <b>强度</b>（0…100%，0% 不动像素）。</p>
      <p>上方色带左边是取样色、右边是它经过当前调整后的结果色，块内写十六进制
         色值；状态栏同步显示「取样 → 结果 · 模糊度」。</p>
      <p>打开即在原层上方插临时副本、主画布实时变；应用后挂成活滤镜，重开读回并
         复用同一条；另可选写入本层。登记进 <code>edit_targets.py</code>。</p>
    </div>
  </div>

  <div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>状态串与不变量</h3><span class="pill">r1</span></div>
      <p>参数串 <code>r1 sample_r sample_g sample_b fuzziness hue saturation
         lightness strength</code>（取样色为 sRGB 编码 0…1），非交互模式用它写参数。
         取样色本身满权重；离取样色很远（ΔE 超过外半径）的像素不动；饱和度 −100
         出灰；明度 ±100 到黑 / 白。</p>
      <p>回归 <code>check_replace_color_ui.py</code> 81 项：过程注册与菜单、状态串往返 /
         钳位、HSL 往返、Lab 白/黑/灰、选区权重单调、恒等与强度 0、取样色满权重、
         远色不动、色相 ±180、饱和 −100 出灰、明度 ±100 到黑白、八组状态真像素对拍
         ≤2 码、零调整与强度 0 逐字节等于原图、活滤镜挂载 / 复用 / 读回 / 烘焙、
         对话框控件双向同步 / 取色按钮 / 色带像素 / 重置 / config 预填 / 有滤镜以滤镜
         为准、属性名与写读往返、非交互 PDB filter 与 replace 两种输出。</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>和相邻工具的分工</h3><span class="pill">Color / Grade</span></div>
      <p>和「色相/饱和度」比：那边选的是固定八段色相区间，这边选区中心是任意取样色，
         模糊度决定边缘软硬，更适合「只换这朵花的颜色」。</p>
      <p>和「色彩范围」比：那边输出的是 alpha 蒙版；这边直接把选区内的颜色改掉，
         而且是非破坏活滤镜，随时能改回来。</p>
    </div>
  </div>""",
))


PAGES.append(dict(
    key='point-color',
    slug='point-color',
    title='点颜色（Point Color，UI）',
    tag=('调色', 't-color'),
    count='HSL 三轴范围 · 偏移',
    area='Color',
    menu='SuperMrWang → Color → Grade → Point Color → 点颜色（UI）…',
    menus=['SuperMrWang → Color → Grade → Point Color → 点颜色（UI）…'],
    menus_en=['SuperMrWang → Color → Grade → Point Color → Point Color (UI)…'],
    pdb='lb-plugin-point-color(image, drawable, params, output)',
    lede="""RAW 编辑器（Camera Raw / Lightroom）的「点颜色」：吸管取一个颜色，三条独立
   范围滑块分别决定色相 / 饱和度 / 明度离取样色多远的像素算「同一片颜色」，再只对
   这片颜色做色相 / 饱和度 / 明度偏移。选区是 HSL 三个轴各自的梯形窗口，边缘软硬
   由平滑度控制；做成了非破坏的活滤镜，重开读回。""",
    body="""<div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>四步管线</h3><span class="pill">lb:point-color</span></div>
      <p><b>①</b> 取样色与像素都转到 sRGB 编码域的 HSL（h / s / l 均 0…1）。<br>
         <b>②</b> 每条轴按范围 <code>r</code>∈[0, 100] 定外半宽：色相
         <code>outer_h = 0.5·(0.04 + 0.96·r/100)</code>，饱和度 / 明度
         <code>outer = 0.04 + 0.96·r/100</code>；内半宽
         <code>inner = outer·(1 − 平滑度/100)</code>。距离 ≤ inner 满权重，
         ≥ outer 为 0，中间 smoothstep。色相走环形最短差；取样色近乎灰
         （s &lt; 0.02）时色相轴不参与筛选。<br>
         <b>③</b> 三轴权重相乘；选中像素在 HSL 里：<code>h += shift_hue·0.005</code>
         （±100 → ±半圈）、<code>s *= 1 + shift_sat/100</code>（钳 0…1）、明度
         向白（正）或向黑（负）按比例移动。<br>
         <b>④</b> 按 <code>权重 × 数量</code> 与原像素线性混合；alpha 原样保留。
         三项偏移全为 0 或数量为 0 时逐字节等于原图。</p>
      <p>同一套公式在 C（<code>ops/point-color/point-color.c</code>）与插件
         Python（<code>eval_pixel</code>）各一份，回归里真像素对拍 ≤2 码。</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>对话框</h3><span class="pill">实时预览</span></div>
      <p><b>取样色</b>：色块打开取色器（可吸画面取色）· <b>范围</b>：色相 / 饱和度 /
         明度 / 平滑度（各 0…100）· <b>调整</b>：色相 / 饱和度 / 明度（各 ±100）·
         <b>数量</b>（0…100%，0% 不动像素）。</p>
      <p>上方色带左边是取样色、右边是它经过当前偏移后的结果色，块内写十六进制
         色值；状态栏同步显示「取样 → 结果 · 范围 H S L」。</p>
      <p>打开即在原层上方插临时副本、主画布实时变；应用后挂成活滤镜，重开读回并
         复用同一条；另可选写入本层。登记进 <code>edit_targets.py</code>。</p>
    </div>
  </div>

  <div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>状态串与不变量</h3><span class="pill">p1</span></div>
      <p>参数串 <code>p1 sample_r sample_g sample_b range_hue range_sat
         range_light smoothness shift_hue shift_sat shift_light amount</code>
         （取样色为 sRGB 编码 0…1），非交互模式用它写参数。取样色本身满权重；
         范围收紧后离取样色远的颜色不动；饱和度 −100 出灰；明度 ±100 到黑 / 白。</p>
      <p>回归 <code>check_point_color_ui.py</code> 80 项：过程注册与菜单、状态串往返 /
         钳位、HSL 往返、三轴梯形窗口、选区权重、灰取样色相轴不参与、恒等与数量 0、
         取样色满权重、远色不动、色相 ±100 转半圈、饱和 −100 出灰、明度 ±100 到黑白、
         八组状态真像素对拍 ≤2 码、零偏移与数量 0 逐字节等于原图、活滤镜挂载 / 复用 /
         读回 / 烘焙、对话框控件双向同步 / 取色按钮 / 色带像素 / 重置 / config 预填 /
         有滤镜以滤镜为准、属性名与写读往返、非交互 PDB filter 与 replace 两种输出。</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>和相邻工具的分工</h3><span class="pill">Color / Grade</span></div>
      <p>和「替换颜色」比：那边在 CIELAB 里用单个模糊度画球形选区；这边按 色相 /
         饱和度 / 明度 三条轴分别定范围，更像 RAW 编辑器里「只动这一片红」的直觉。</p>
      <p>和「色相/饱和度」比：那边是固定的八段色相区间；这边选区中心是任意取样色，
         而且饱和度、明度范围都能单独收窄。</p>
    </div>
  </div>""",
))

PAGES.append(dict(
    key='apply-image',
    slug='apply-image',
    title='应用图像（UI）',
    tag=('合成', 't-blend'),
    count='PS 版式 · 跨图跨层',
    area='Blend',
    menu='SuperMrWang → Blend → Apply Image → 应用图像（UI）…',
    menus=['SuperMrWang → Blend → Apply Image → 应用图像（UI）…',
           '图层右键 → SuperMrWang → Blend → Apply Image → 应用图像（UI）…'],
    menus_en=['SuperMrWang → Blend → Apply Image → Apply Image (UI)…'],
    pdb='lb-plugin-apply-image(image, drawable, blend, opacity, scale, offset, '
        'target-channel, source-channel, source-image, source-layer, use-mask, '
        'mask-image, mask-layer, mask-channel, invert-mask, '
        'preserve-transparency, result, invert-source, mask-source)',
    lede="""Photoshop 的「图像 → 应用图像」做成 GIMP 3 插件：源可以是任意打开图像
    的任意图层 / 通道（灰度、R、G、B、Alpha、图层蒙版），可先反相；配混合模式、
    不透明度、缩放 / 补偿（只在加法与减法时可用），还能拿第三张图当蒙版；结果
    写回当前图层或新建灰度层。""",
    body="""  <div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>PS 版式四区</h3><span class="pill">源 / 混合 / 蒙版 / 结果</span></div>
      <p>对话框按 Photoshop 的顺序分区：<b>源</b>（图像 · 图层 · 通道 · 反相）→
         <b>混合</b>（混合模式 26 种 PS 顺序 · 不透明度 · 保留透明区域 · 缩放 / 补偿）→
         <b>蒙版</b>（启用蒙版 · 来源三选一：通道 / 图层蒙版 / 选区 · 反相；通道模式选图像 / 图层 / 通道，图层蒙版模式从列表里挑任意打开图像带蒙版的图层，选区模式直接用当前活动选区，没有选区按全选处理）→
         <b>结果</b>（目标通道 RGB / R / G / B / Alpha · 输出「写入当前图层」或
         「新建灰度图层」）。</p>
      <p>混合模式的名称、顺序与 GEGL 算子同一张表：Normal、Darken、Multiply、
         Color Burn、Linear Burn、Darker Color、Lighten、Screen … Luminosity 共 26 种，
         中文显示名直接取自那张表。缩放 / 补偿只在 <b>Linear Dodge (Add)</b> 与
         <b>Subtract</b> 时可编辑，其余模式自动变灰。</p>
      <p><b>预览</b>：对话框右侧竖排三个独立预览区——<b>通道预览</b>（源通道，反相之后）、
         <b>结果预览</b>（计算结果）和 <b>蒙版预览</b>（启用蒙版后显示反相之后的实际蒙版，
         未启用时显示「Enable mask to preview」提示）；顶部另有「画布实时预览」开关，
         默认勾上，在主画布目标图层上方挂一条临时预览层，改任一控件约 0.14 秒后跟着变，
         关掉开关或关窗即移除，原图层像素不动。改选项时三块预览同步刷新。</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>和算子的分工</h3><span class="pill">lb:apply-image</span></div>
      <p>GEGL 算子 <code>lb:apply-image</code> 是<b>单层滤镜</b>：只能吃同一图层的
         两个通道，活在滤镜栈里。这个插件是<b>菜单/PDB 级动作</b>：可以跨打开的图像、
         跨图层取源与蒙版，蒙版还能指向第三张图的任意通道，结果直接落到像素或新图层
         ——这些是单层算子做不到的。</p>
      <p>两边共用同一份像数公式（<code>common/blend.h</code> 与
         <code>blend_kernel.py</code>，优先 <code>blend_core.dll</code> 加速），
         菜单标签也刻意分开：插件是「应用图像（UI）…」，算子是「Apply Image」。</p>
    </div>
  </div>

  <div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>状态、PDB 与回归</h3><span class="pill">check_blend_ui.py</span></div>
      <p>非交互直接调 PDB 过程：通道与目标通道用 0…5 / 0…4 的整数，混合模式 2 =
         正片叠底、9 = 线性减淡（加法）、20 = 减法（PS 顺序）。<code>invert-source</code>
         追加在参数表末尾，保持按位置传参的旧脚本不错位。</p>
      <p>回归 <code>tools/check_blend_ui.py</code> 覆盖：过程注册与 (UI) 标签区分、
         menu_map 里插件 / 算子两条链接、PS 版式顺序、默认值与控件联动、源通道反相的
         真实像素（Gray / Red / Blue）、非交互 PDB 带 <code>invert-source</code>
         的实跑结果，以及实时预览（临时层随控件更新 / 开关移除 / 关窗清理，不动原图层；
         右侧竖排三个预览区：通道 / 结果 / 蒙版）。</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>输出与透明</h3><span class="pill">像素落地</span></div>
      <p>「保留透明区域」勾上时透明像素保持原样；不透明度为 0 时画面不动。写回是
         对当前图层像素的一次性修改，靠 GIMP 的撤销记录回退。</p>
      <p>新建灰度图层写在当前层上方；源通道选「图层蒙版」读的是源图层自己的蒙版，
         没有蒙版时按全不透明处理。</p>
    </div>
  </div>""",
))

PAGES.append(dict(
    key='calculations',
    slug='calculations',
    title='计算（UI）',
    tag=('合成', 't-blend'),
    count='PS 版式 · 选区/通道',
    area='Blend',
    menu='SuperMrWang → Blend → Calculations → 计算（UI）…',
    menus=['SuperMrWang → Blend → Calculations → 计算（UI）…',
           '图层右键 → SuperMrWang → Blend → Calculations → 计算（UI）…'],
    menus_en=['SuperMrWang → Blend → Calculations → Calculations (UI)…'],
    pdb='lb-plugin-calculations(image, drawable, source1-channel, invert-source1, '
        'source1-image, source1-layer, source2-channel, invert-source2, '
        'source2-image, source2-layer, blend, opacity, scale, offset, use-mask, '
        'mask-image, mask-layer, mask-channel, invert-mask, result, scope, '
        'load-selection, mask-source)',
    lede="""Photoshop 的「图像 → 计算」做成 GIMP 3 插件：两个通道源各自可选任意
    打开图像的图层与通道（灰度 / R / G / B / Alpha / 图层蒙版，可分别反相），
    按 26 种混合模式与不透明度混合，再加第三张图的蒙版；结果可以是选区、新建
    Alpha 通道、灰度图层，或写入图层 Alpha。""",
    body="""  <div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>PS 版式五区</h3><span class="pill">源 1 · 源 2 · 混合 · 蒙版 · 结果</span></div>
      <p>对话框按 Photoshop 从上到下排列：<b>源 1</b> 与 <b>源 2</b> 各有「图像 · 图层 ·
         通道 · 反相」两行，两个源互相独立可换图换层；<b>混合</b> 给 26 种模式、不透明度、
         缩放 / 补偿（仅加法与减法可调）；<b>蒙版</b> 来源可选通道（任意打开图像的图层 / 通道）、图层蒙版（列表列出所有打开图像带蒙版的图层）或当前选区，并支持反相；
         <b>结果</b> 一行选写入目标（选区 / 新建 Alpha 通道 / 新建灰度图层 / 写入图层
         Alpha）与范围（整幅图层 / 仅选区），下方还有「同时载入为选区」开关。</p>
      <p>与「应用图像」一样，混合模式下拉与中文名、通道下拉顺序都和 GEGL 算子同一张表。</p>
      <p><b>预览</b>：对话框右侧竖排三个独立预览区——<b>通道预览</b>（源 1 与源 2 两条通道，
         各自反相之后）、<b>结果预览</b>（计算结果）和 <b>蒙版预览</b>（启用蒙版后显示
         反相之后的实际蒙版，未启用时显示提示）；顶部「画布实时预览」默认勾上，目标图层
         上方挂临时预览层随控件实时刷新（选区 / 新通道结果以灰度临时层显示，图层 Alpha
         则是乘上灰度的目标副本）。关掉开关或关窗即移除，原图层像素不动。</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>和算子的分工</h3><span class="pill">lb:calculations</span></div>
      <p>GEGL 算子 <code>lb:calculations</code> 只在一个图层的两个通道之间做混合并
         写回（适合放进滤镜栈 / 导出 LUT）；这个插件可以跨图像取源 1、源 2 与蒙版，
         并把混合结果落成选区或新通道——典型用法是「两个通道正片叠底出选区，载入后
         直接拿去做蒙版」。</p>
      <p>公式同源：<code>common/blend.h</code> 与 <code>blend_kernel.py</code>
         （优先 <code>blend_core.dll</code>），回归里对拍 ≤2 码。插件菜单标签带
         「（UI）」，区分于算子的「Calculations」。</p>
    </div>
  </div>

  <div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>状态、PDB 与回归</h3><span class="pill">check_blend_ui.py</span></div>
      <p>非交互参数：两个源各自 <code>sourceN-channel</code>（0 灰度、1 R、2 G、3 B、
         4 Alpha、5 图层蒙版）、<code>invert-sourceN</code>、<code>sourceN-image</code>
         （-1 当前图）、<code>sourceN-layer</code>；结果 <code>result</code> 0 选区 /
         1 新通道 / 2 灰度层 / 3 图层 Alpha；<code>scope</code> 0 整幅 / 1 仅选区；
         <code>load-selection</code> 同时载入选区。</p>
      <p>回归 <code>tools/check_blend_ui.py</code> 覆盖：PS 版式顺序、默认值（两个源均为
         灰度、正片叠底、100%、结果选区）、两个源独立换图、缩放 / 补偿与蒙版联动、
         collect 全字段，以及实时预览（临时层 / 源 1 反相后缩略图 / 图层 Alpha 预览）。</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>结果类型怎么选</h3><span class="pill">下游衔接</span></div>
      <p><b>选区</b>：算出的灰度直接变成活动选区，适合立刻上蒙版 / 调色。
         <b>新建 Alpha 通道</b>：存进图像通道面板，之后随时载入。
         <b>新建灰度图层</b>：落到图层面板当像素看。
         <b>写入图层 Alpha</b>：改当前层的透明度，用来做挖空 / 淡出。
         「同时载入为选区」勾上时在落结果之外再载入一次选区。</p>
      <p>选区模式下「仅选区」只在原选区内部计算，外部保持 0；「整幅图层」忽略现选区。</p>
    </div>
  </div>""",
))



PAGES.append(dict(
    key='combo',
    slug='combo',
    title='组合面板（Combo）',
    title_en='Combo',
    brief='把 GIMP 常用操作收进一个面板：图层 / 选区 / 蒙版 / 变换 / 图像 / 颜色六组共 55 个按钮，点一下就执行，每步可撤销。',
    brief_en='A one-click panel of common GIMP actions: layer, selection, mask, transform, image and colour — 55 buttons in six groups, each an undo group.',
    tag=('工具', 't-tools'),
    tag_en='Tools',
    count='55 个按钮 · 6 组',
    area='Tools',
    menu='SuperMrWang → Tools → Combo → 组合面板…',
    menus=['SuperMrWang → Tools → Combo → 组合面板…'],
    menus_en=['SuperMrWang → Tools → Combo → Combo…'],
    pdb='lb-plugin-combo(image, drawable, action)',
    lede="""TK9 Combo 风格的 GIMP 一键面板：把日常修图最常用的图层、选区、蒙版、
   变换、图像和颜色操作收进六个分组共 55 个按钮。点一下就作用于当前顶层图层
   或整幅图像，每一步都是一个 undo group，GIMP 自己的 Ctrl+Z 就能逐步回退。""",
    body="""<div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>六组按钮</h3><span class="pill">Tools</span></div>
      <p><b>图层</b>：复制图层、向下合并、合并可见、拼合图像、新建透明层、
         图层扩到画布大小、图层裁到选区、删除图层、上移 / 下移 / 置顶 / 置底、
         锁定 alpha、不透明度 50% / 100%。<br>
         <b>选区</b>：全选、取消、反相、羽化 8 px、扩大 / 缩小 4 px、选区转通道、
         边框 4 px、锐化选区。<br>
         <b>蒙版</b>：加白 / 黑 / 选区蒙版、应用 / 删除 / 显隐切换、反相蒙版、
         蒙版转选区。<br>
         <b>变换</b>：旋转 90° / 180° / 逆时针 90°、水平 / 垂直翻转、
         图层缩放 50% / 200%、清空图层。<br>
         <b>图像</b>：复制图像、裁到选区、自动裁剪、画布适配图层、拷贝可见、
         整图水平 / 垂直翻转、整图旋转 90°、整图缩放 50%、转灰度 / RGB。<br>
         <b>颜色</b>：反相颜色、去色、自动色阶、直方图均衡化。</p>
      <p>每个动作都包在 <code>undo_group_start/end</code> 里，执行后刷新显示；
         面板不关闭，状态行会显示刚执行了什么。只接受当前图像的顶层栅格图层，
         图层组请先合并。</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>脚本调用</h3><span class="pill">PDB</span></div>
      <p><code>lb-plugin-combo(image, drawable, action)</code> 的 action 与按钮一一对应，
         例如 <code>duplicate-layer</code>、<code>mask-white</code>；非交互模式直接执行。
         拼合图像、复制图像这类图像级动作会忽略 drawable。</p>
      <p><code>tools/check_combo_ui.py</code> 的 74 条回归覆盖 55 个按钮、真实图层 /
         选区 / 蒙版 / 变换 / 图像 / 颜色效果、按钮点击链与非交互 PDB。</p>
      <p class="lb-dim">本项目与 TK9 等商业插件及其作者 / 发行方无关联、无授权、无背书；
         「TK9 Combo 风格」仅指操作流程类别，非官方移植或免费替代。</p>
    </div>
  </div>""",
))

PAGES.append(dict(
    key='pixel-value-mask',
    slug='pixel-value-mask',
    title='像素值蒙版（Pixel Value Masks）',
    title_en='Pixel Value Masks (UI)',
    brief='水漫金山式像素值蒙版（TK9 风格 UI）：按明度 / 通道 / 色相 / 饱和度 / 自然饱和度 / alpha，用黑白点水位与 smoothstep 岸坡生成自羽化蒙版；算法与 TK9 的幂次自乘不同，详见页面对照表。',
    brief_en='Flood-level (waterline) pixel-value masks with a TK9-style UI: luminosity, channels, hue, saturation, vibrance and alpha, a second-mask calculator and four outputs — uses black/white points and smoothstep, not TK9\'s power-of-x multiplication.',
    tag=('蒙版', 't-mask'),
    tag_en='Mask',
    count='8 种源 · 12 个预设 · 4 种输出',
    area='Mask',
    menu='SuperMrWang → Mask → 像素值蒙版（Pixel Value Masks）…',
    menus=['SuperMrWang → Mask → 像素值蒙版（Pixel Value Masks）…'],
    menus_en=['SuperMrWang → Mask → Pixel Value Masks…'],
    pdb='lb-plugin-pixel-value-mask(image, drawable, params, output)',
    lede="""<b>先说清楚算法</b>：这是「水漫金山法」（水位法 / waterline）的像素值蒙版，
   借鉴了 TK9 Multi-Mask 的 SOURCE → MASK → MODIFY → OUTPUT 界面流程与源分类，
   <b>但核心数学与 TK9 不同</b>。我们把像素值当成地形高度：黑点是起淹水位，
   白点是终淹水位，羽化是岸坡的 smoothstep 过渡；低于黑点全黑、高于白点全白。
   TK9 的 Lights / Darks 系列则是与自身反复 Apply Image → Multiply 的幂次相乘
   （L1 = x、L2 = x²、L3 = x³；Dn = (1−x)^n），全程连续、没有硬断点。
   这里的 Lights 1–3 / Darks 1–3 只是靠移动黑白点做的近似，不是 TK9 的精确幂次。
   两者都是自羽化的像素值蒙版，但响应曲线与数值差别很大，见下方对照表。""",
    body="""<div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>源与范围（水位法）</h3><span class="pill">Mask</span></div>
      <p><b>源</b>：明度（Rec709）、红 / 绿 / 蓝通道、色相、饱和度、自然饱和度、
         alpha。这一步与 TK9 的源分类思路一致。<br>
         <b>范围预设</b>：全范围、深暗部、暗部、中间调、亮部、深亮部，以及
         Lights 1–3 / Darks 1–3 共十二档；也可直接拖黑点 / 白点 / 羽化自定。</p>
      <p><b>曲线</b>：斜坡（ramp）只把 <code>black…white</code> 之间的水位差
         拉成 0…255，水位之外直接截平；区间（band）是两端渐隐的梯形。
         羽化用 <code>t·(1−soft) + smoothstep(t)·soft</code> 柔化岸坡。
         强度与伽马再调对比，模糊半径 0–8 px 平滑蒙版。</p>
      <p>右上角「源预览 / 蒙版预览」实时显示源值与最终蒙版，画布上同时挂一条
         临时灰度预览层；关闭对话框即移除，原图层像素不动。</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>计算器与输出</h3><span class="pill">PDB</span></div>
      <p><b>蒙版计算器</b>：第二组蒙版可选独立源与范围，再与蒙版 A 做
         相加、相减、相交、并集或差值（对应 TK9 的 Mask Calculator 思路）。</p>
      <p><b>输出</b>：图层蒙版（覆盖已有蒙版）、选区（走临时图层 alpha，
         不经过通道以免 gamma 漂移）、Alpha 通道、新建灰度图层。</p>
      <p><code>lb-plugin-pixel-value-mask(image, drawable, params, output)</code>
         的 params 为空格分隔的 <code>key=value</code>，例如
         <code>source=luminosity mode=ramp black=0.5 white=1.0</code>；
         output 为 0 图层蒙版 / 1 选区 / 2 通道 / 3 新灰度层。</p>
      <p><code>tools/check_pixel_value_mask_ui.py</code> 的 69 条回归覆盖
         8 种源值、曲线与修改、6 种组合、4 种输出、控件联动与非交互 PDB。</p>
    </div>
  </div>

  <h3>与 TK9 Multi-Mask 的算法差异</h3>
  <p>下表用 50% 灰（Zone V，源值 x = 0.5）作统一标尺。TK9 一列为其 Lights /
     Darks 幂次公式与实测值，本插件一列由 <code>range_curve()</code> 带入各预设
     参数直接算出：</p>
  <div class="table-wrap"><table class="plug-table">
    <thead><tr><th>项目</th><th>本插件：水漫金山法</th><th>TK9 Multi-Mask</th></tr></thead>
    <tbody>
      <tr><td><b>核心公式</b></td>
          <td><code>clamp((x−black)/(white−black))</code> 再混 smoothstep；
              <code>black</code> 以下恒为 0，<code>white</code> 以上恒为 1</td>
          <td><code>Ln = x^n</code>，<code>Dn = (1−x)^n</code>（反复 Apply Image → Multiply 自相交），
              中间调 <code>max(0, 1−x^n−(1−x)^n)</code> + Levels 压缩 / 扩展</td></tr>
      <tr><td><b>低值端行为</b></td>
          <td>黑点以下干净归零，有明确的水位线</td>
          <td>无阈值、全程连续，暗部也带微弱选择强度（长尾）</td></tr>
      <tr><td><b>Lights 1 / 2 / 3</b><br>（50% 灰）</td>
          <td>0% / 0% / 0%<br>（黑点分别为 0.50 / 0.625 / 0.75，正好把中灰挡在水位下）</td>
          <td>50% / 25% / 12.5%<br>（x、x²、x³）</td></tr>
      <tr><td><b>Darks 1 / 2 / 3</b><br>（50% 灰）</td>
          <td>约 30% / 15% / 0%<br>（白点 0.75 / 0.625 / 0.50 再反相）</td>
          <td>50% / 25% / 12.5%<br>（(1−x)、(1−x)²、(1−x)³）</td></tr>
      <tr><td><b>Midtones</b><br>（50% 灰）</td>
          <td>100%<br>（band 0.25…0.75 在正中达到满值）</td>
          <td>M1 24% / M2 50% / M3 84%<br>（数字越大蒙版越宽，与 Lights 相反）</td></tr>
      <tr><td><b>预设含义</b></td>
          <td>移动水位窗口做区间选择；Lights/Darks 只是命名上的近似</td>
          <td>层级由自乘次数 n 决定，L1 与 D1 严格互补（和为 1）</td></tr>
    </tbody>
  </table></div>
  <p><b>什么时候用哪个</b>：需要「只要这一档亮度以上 / 这一区间」的干净范围、
     或想用黑点白点精确定位高光与阴影时，水位法更直观；需要 TK9 那种
     逐层收窄、暗部仍保留极轻权重的多层叠加工作流时，本插件的预设不能等价替代。
     若要精确复刻 TK9 幂次曲线，只需替换 <code>range_curve()</code> 并把预设表
     改为 <code>L1–L6 / D1–D6 / M1–M3</code> 的幂次参数，源、计算器与四种输出均可复用。</p>
  <p class="lb-dim">无关联声明：本项目与 TK9 及其作者 / 发行方无关联、无授权、无背书，
     未使用其代码、脚本、动作、预设、图标或文档；文中提及仅作算法与功能对照。</p>""",
))

PAGES.append(dict(
    key='blend-range-curve',
    slug='blend-range-curve',
    title='混合范围曲线（Blend Range Curve）',
    brief=BRIEF['blend-range-curve'],
    brief_en=BRIEF_EN['blend-range-curve'],
    tag=('蒙版', 't-mask'),
    tag_en='Mask',
    count='5 种源 · 11 个预设 · 4 种输出',
    area='Mask',
    menu='SuperMrWang → Mask → 混合范围曲线（Blend Range Curve）…',
    menus=['SuperMrWang → Mask → 混合范围曲线（Blend Range Curve）…'],
    menus_en=['SuperMrWang → Mask → Blend Range Curve…'],
    pdb='lb-plugin-blend-range-curve(image, drawable, params, output)',
    lede="""借鉴 Affinity「Blend Ranges」的思路：用一条可编辑的一维曲线控制当前层
   像素的可见度——横轴是源色调，纵轴是该色调的可见度。Photoshop 的「混合颜色带」
   四段滑杆只是这条曲线的一个折线特例：给定 l1 / l2 / r1 / r2，对应的控制点是
   <code>(0,0) → (l1,0) → (l2,1) → (r1,1) → (r2,0) → (1,0)</code>。
   切到「平滑曲线」后由本项目公共曲线内核（Fritsch–Carlson 单调三次 Hermite）
   求值，可以做出四滑杆表达不了的多段、非对称与中间调抬升形状。第一版为
   <b>Source 单曲线</b>，只按当前层像素求值，不含 Target 底层曲线。""",
    body="""<div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>曲线编辑器</h3><span class="pill">Mask</span></div>
      <p><b>源</b>：灰度（Rec709 明度）、红 / 绿 / 蓝通道、alpha。<br>
         <b>预设</b>：恒等、Blend If 滑杆（线性 / 平滑）、Lights 1–3、
         Darks 1–3、Midtones、暗部与亮部，共 11 档；一改曲线即切到自定。</p>
      <p><b>鼠标操作</b>：左键点空白处加点、拖动改 X / Y；两端点 X 锁死在 0 / 1
         只能上下调，中间点被夹在左右邻居之间避免折回；右键点中间点删除。
         最多 32 个控制点，与曲线算子的上限一致。</p>
      <p><b>线性 / 平滑</b>：线性模式严格按折线插值，逐点等价于 PS 四滑杆；
         平滑模式直接调用 <code>_shared/curve_math.py</code> 的
         <code>build()</code> / <code>sample()</code>，与 C 侧
         <code>common/curve.h</code> 同源，1024 项 LUT 求值。</p>
      <p>右上角「源预览 / 蒙版预览」实时显示源灰度与最终蒙版，
         画布上同步挂一条临时灰度预览层；关闭对话框即移除，不动原图层像素。</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>修改、输出与脚本</h3><span class="pill">PDB</span></div>
      <p>「反相蒙版」把曲线结果上下翻转；「模糊半径」0–8 px 做可分离盒式模糊，
         柔化蒙版边缘。输出支持 <b>图层蒙版</b>（覆盖已有蒙版）、
         <b>选区</b>（走临时层 alpha，避免通道 gamma 漂移）、
         <b>Alpha 通道</b>、<b>新建灰度图层</b>四种。</p>
      <p><code>lb-plugin-blend-range-curve(image, drawable, params, output)</code>
         的 params 为空格分隔 <code>key=value</code>：<code>source</code> /
         <code>curve</code> / <code>smooth</code> / <code>invert</code> /
         <code>blur</code> / <code>preset</code>；<code>curve</code> 用
         <code>0,0;0.5,0;1,1</code> 这样的分号分隔点串，例如
         <code>preset=blend-if</code> 或
         <code>source=red smooth=1 curve=0,0;0.6,0;1,1</code>。</p>
      <p><code>tools/check_blend_range_curve_ui.py</code> 的 65 条回归覆盖
         四滑杆↔折线逐点等价、平滑 LUT 与公共内核一致、5 种源值、11 个预设、
         4 种输出、真实 GTK 事件链（加点 / 拖动 / 端点锁定 / 右键删点）与
         非交互 PDB。</p>
    </div>
  </div>
  <div class="table-wrap"><table class="plug-table">
    <thead><tr><th>形态</th><th>控制点</th><th>求值方式</th><th>适用场景</th></tr></thead>
    <tbody>
      <tr><td>PS 四滑杆（线性）</td><td>6 点固定折线</td><td>逐段线性插值</td>
          <td>经典 Blend If：暗部 / 高光淡变，保护中间调</td></tr>
      <tr><td>Affinity 平滑曲线</td><td>2–32 点自由编辑</td>
          <td>Fritsch–Carlson 单调三次 Hermite</td>
          <td>多段、非对称、中间调抬升等四滑杆表达不了的形状</td></tr>
      <tr><td>与像素值蒙版的区别</td><td>曲线纵轴=可见度</td>
          <td>同一公共曲线内核</td>
          <td>像素值蒙版是水位法 + 蒙版计算器；本插件是可编辑曲线 + 单曲线</td></tr>
    </tbody>
  </table></div>
  <p>后续扩展方向：补 Target（底层）曲线，按
     <code>alpha = f(源色调) × g(底层色调)</code> 实现完整的双曲线混合范围。</p>
  <p class="lb-dim">无关联声明：本项目与 Affinity、Adobe 及上述商业插件的作者 / 发行方
     无关联、无授权、无背书，未使用其代码、界面美术、图标或文档；文中提及仅作功能类别与
     公开数学原理的客观对照。</p>""",
))

for _p in PAGES:
    _p["brief"] = BRIEF[_p["key"]]
    _p["brief_en"] = BRIEF_EN.get(_p["key"], "")
    _en = _PLUGIN_EN.get(_p["key"], {})
    _p["lede_en"] = _en.get("lede", "")
    _p["body_en"] = _en.get("body", "")
    _p["tag_en"] = TAG_EN.get(_p["tag"][0], _p["tag"][0])
    _p["title_en"] = TITLE_EN.get(_p["key"], _p["title"])
    _p["area_en"] = AREA_EN.get(AREA.get(_p["key"], "Retouch 修饰"), "Retouch")
    _p["area"] = AREA.get(_p["key"], "Retouch 修饰")
    _p["deps"] = DEPS.get(_p["key"], [])
    if "menus" not in _p:
        _name = _p["menu"].split("→")[-1].strip()
        _p["menus"] = ["SuperMrWang → Retouch → " + _name,
                       "图层右键 → SuperMrWang → Retouch → " + _name]
    _p["deps_note_en"] = DEPS_NOTE_EN.get(
        _p["key"], "The operators below do the work. <b>They are already inside this "
                   "plug-in's download</b> (<code>modules-windows-x64</code> / "
                   "<code>modules-linux-x64</code>) — nothing else to fetch:")
    _p["deps_note"] = DEPS_NOTE.get(
        _p["key"], "靠下面这些算子干活。<b>它们已经打进这个插件的下载包</b>"
                   "（<code>modules-windows-x64</code> / ""<code>modules-linux-x64</code>），不用另外去下：")
del _p
