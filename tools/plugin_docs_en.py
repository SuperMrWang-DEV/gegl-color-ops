# -*- coding: utf-8 -*-
"""插件的英文正文（lede + body）。

中文正文在 plugin_docs.PAGES 里，这里是它的英文对照。分开放的原因是正文是
大段手写 HTML，混在一个 dict 里会难以维护；plugin_docs 末尾会把这里的内容注进
PAGES 的 lede_en / body_en，模板按语言取用。
"""

PLUGIN_EN = {}

PLUGIN_EN["color-scope"] = dict(
    lede="""Move every pixel into CIELAB and draw a rotatable 3-D point cloud. Left and
   right are a* (green–magenta), up and down L* (lightness), depth into the screen
   b* (blue–yellow). The skewed dashed box is the sRGB gamut boundary — an RGB cube
   is no longer a cube once mapped to Lab, so it is supposed to look skewed.""",
    body="""  <div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>Two things at a glance</h3><span class="pill">CIELAB</span></div>
      <p>Which part of the gamut the image occupies — is everything bunched on the grey
         axis? — and which few colours carry the picture. Points are sorted by depth
         and blended translucently so dense areas brighten naturally; that is the
         "cloud" texture, not a filter.</p>
      <p>Then it clusters the cloud and labels each group with the nearest colour name
         and its share of the image. Drag to rotate, scroll to zoom, double-click to
         reset; a view you like can be inserted as a layer. Non-interactive calls take
         count / view and render directly.</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>Why the gamut is a skewed box</h3></div>
      <p>The eight corners of the sRGB cube are no longer a cube after the Lab mapping:
         lightness follows a cube root and the chroma axes scale differently, giving a
         slanted box that is wide at the top and narrow at the bottom. Drawing it that
         way is correct; a perfect cube would be a lie.</p>
      <p>While dragging it plots every third point to hold the frame rate, then fills in
         a full frame on release.</p>
    </div>
  </div>

  <p class="note">The regression <code>tools/check_color_scope.py</code> runs 532
     assertions and <code>check_color_scope_gimp.py</code> 7: Lab conversion, gamut
     envelope, cluster shares and PDB rendering are all checked.</p>""",
)

PLUGIN_EN["filter-graph"] = dict(
    lede="""Draw the layer's live filters as one chain: output at the top, then each
   filter, then the layer. Each node shows the operation, the parameters you actually
   changed, the blend mode and the opacity; disabled filters are dashed. The panel
   follows the layer you select and can be copied as text.""",
    body="""  <div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>Why it exists</h3><span class="pill">docked panel</span></div>
      <p>The six Tricks recipes attach 2–4 filters at once. Afterwards you see "a few
         more layers" but not which one is on top, which one is at the bottom, or which
         ate the colour. GIMP's built-in Filters list is a column of names with no
         ordering beyond the list itself and no parameter values. This chain is the only
         way in to understanding a recipe.</p>
      <p>Read it top down: <b>Output</b> first, then the most recently attached filter,
         all the way to the original layer at the bottom. A filter with its eye turned
         off is drawn dashed, so you can see at a glance which layer is not doing
         anything.</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>Only the parameters you touched</h3></div>
      <p><code>get_config()</code> lists a filter instance's parameters;
         <code>pspec.default_value</code> gives the defaults — comparing the two leaves
         only the sliders you actually changed. Hue-Saturation has 28 sliders; listing
         all of them is unreadable, so only the touched ones show up here.</p>
      <p>Blend mode and opacity come from <code>get_blend_mode()</code> /
         <code>get_opacity()</code>. Note that layer opacity is 0–100 while filter
         opacity is 0–1 — do not mix the two. Both default <code>replace</code> (62) and
         <code>normal</code> (28) count as "no blending".</p>
    </div>
  </div>

  <div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>Why not an arbitrary DAG</h3><span class="pill">linear chain</span></div>
      <p>GIMP's non-destructive filter stack is a linear chain, so it draws as one
         vertical strip. True multi-input graphs (<code>gegl:over</code>,
         <code>gegl:compose</code>) only exist in .gegl XML, which is a different tool.
         This panel does not pretend to draw a DAG.</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>Reading it without XML</h3></div>
      <p>In GEGL 3.2's Python bindings <code>Gegl.Node.to_xml()</code> and
         <code>create_child()</code> segfault on call, so everything is read from GIMP's
         <code>drawable.get_filters()</code> — stack top first, matching the Layers
         dialog.</p>
    </div>
  </div>

  <p class="note">The regression <code>tools/check_filter_graph.py</code> runs 50
     assertions over the pure-data paths collect() / layout() / report_text(), with no
     display environment needed.</p>""",
)

PLUGIN_EN["selection"] = dict(
    lede="""Right-click a layer and it becomes the current selection. What a GEGL operator
   leaves behind is usually a greyscale image whose next job is to be a mask — the native
   route takes four steps (duplicate → channel → paste → channel to selection), this takes
   one, and colour layers work directly.""",
    body="""  <div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>What gets converted</h3><span class="pill">five channels</span></div>
      <p>Pick <b>Gray (luminance) / R / G / B / Alpha</b>. On a colour layer Gray means
         luminance, not HSL lightness — pure red reads ≈ 54/255, not 130. Black-and-white
         layers take a zero-copy channel-slice path that never touches a pixel.</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>Merging into the current selection</h3></div>
      <p><b>Replace / add / subtract / intersect</b> — the same four the Select menu
         offers — plus invert, to take the shadows instead of the highlights. An existing
         selection is not thrown away; it is combined the way you asked.</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>Offset layers</h3></div>
      <p>A layer smaller than the canvas, with an offset, is fine: the selection lands only
         where the layer sits and nothing outside it is selected. Layer groups have no
         pixels of their own, so the plug-in stops with an explicit error asking you to
         merge first.</p>
    </div>
  </div>

  <div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>Two GIMP 3 traps</h3><span class="pill">worked around</span></div>
      <p><b>1. A temporary channel gets clipped by the selection.</b> The shadow buffer's
         merge respects the active selection, so the selection is suspended with
         <code>Selection.none</code> before the temporary channel is written and restored
         afterwards — otherwise only the selected area carries data.</p>
      <p><b>2. <code>Y' float</code> is not luminance.</b> babl's Y' returns 0.51 for pure
         red, which is HSL lightness, not luminance. So Gray on a colour layer goes through
         a temporary copy with <code>desaturate</code> (LUMA), deleted as soon as it is
         done.</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>Measured</h3></div>
      <p><code>tools/check_layer_to_mask.py</code> runs 23 assertions inside a real GIMP
         3.2: grey values, invert, offset layers, colour luminance, the four single
         channels, the four combine modes, and that the result is not clipped while a
         selection is active.</p>
      <p>Speed: it reads array slices at C level — about 4 ms for one megapixel.</p>
    </div>
  </div>""")

PLUGIN_EN["channel"] = dict(
    lede="""Right-click a layer and it becomes a new alpha channel you can keep around. Always
   greyscale: black = not selected, white = fully selected, mid grey = partly selected. To
   use it as a mask, right-click it in the Channels tab and pick "Channel to Selection"
   (native GIMP), then come back to the layer.""",
    body="""  <div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>Always greyscale</h3><span class="pill">unambiguous</span></div>
      <p>A colour layer is converted to luminance first, a black-and-white layer goes in as
         it is, and those grey values become the channel. There is no "take the R channel"
         option: the point is light and dark, without a single-colour channel getting in
         the way.</p>
      <p>The channel value <em>is</em> whether the pixel is selected:</p>
      <pre><code>black 0    → not selected
mid grey   → partly selected
white 255  → fully selected</code></pre>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>Name and invert</h3></div>
      <p>The channel takes the layer's name by default and you can change it, so it is
         recognisable in the Channels tab. It can be inverted, and the status bar shows the
         channel name once it is created.</p>
      <p>To turn it back into a selection: right-click the channel → Channel to Selection
         (native GIMP), or go the other way and use Layer to Selection straight from the
         layer.</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>Why copy-paste is not enough</h3></div>
      <p>Copy-paste can put grey into a channel, but it carries display effects such as layer
         masks along, and you still have to create the channel first and then paste as a
         selection — four steps. This reads the raw pixels: one step, and faster.</p>
    </div>
  </div>

  <div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>Measured</h3><span class="pill">23 assertions</span></div>
      <p><code>tools/check_layer_to_mask.py</code>: channel values, name, invert, colour
         layer to channel equals luminance, semi-transparent images weighted by alpha, and
         that the channel is not clipped by an active selection (the selection is suspended
         before the write and restored after).</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>It replaces gray-mask</h3></div>
      <p>The old <code>plugin/gray-mask</code> went through copy-paste and carried masks and
         layer modes, but it skipped luma conversion for colour layers and ignored offsets.
         Retired on 2026-11-18. These two read raw pixels — faster, and now the only way
         to convert.</p>
    </div>
  </div>""")

PLUGIN_EN["split"] = dict(
    lede="""One layer becomes several channels in a single step: R, G, B and Alpha each get
   their own channel, lined up in the Channels dock, with the source layer hidden so you
   can still compare. The native route is channel-by-channel "new channel → copy → paste →
   merge" — sixteen steps for four channels.""",
    body="""  <div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>All four at once</h3><span class="pill">R · G · B · Alpha</span></div>
      <p>Each component becomes its own channel named "layer + suffix", so the Channels
         dock stays readable. A name that is already taken gets a number instead of
         overwriting what you stored earlier.</p>
      <pre><code>layer "photo"
  ├ photo R       red
  ├ photo G       green
  ├ photo B       blue
  └ photo Alpha   transparency</code></pre>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>Grayscale images do not fake three</h3></div>
      <p>On a greyscale image R = G = B, so three channels would be three identical
         copies — it produces a single <b>Gray</b> channel instead, plus Alpha when the
         layer actually has transparency. Colour layers give four by default; turn
         "Include Alpha" off for three.</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>The source layer hides itself</h3></div>
      <p>It is hidden, never deleted: the canvas shows you the split result and one click
         brings the original back. Turn "Hide source layer" off if you want both.</p>
      <p>Small offset layers work too: channels are always <b>canvas-sized</b> and the area
         the layer does not cover stays black, so nothing lands at the wrong place.</p>
    </div>
  </div>

  <div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>Versus Layer to Channel</h3><span class="pill">one vs many</span></div>
      <p><b>Layer to Channel</b> flattens the whole layer into <b>one</b> greyscale channel
         (always luminance) — for "keep this greyscale image as a mask". <b>Split
         Channels</b> keeps the <b>components themselves</b> and produces several — for
         "look at the R/G/B distributions separately" or "retouch one channel only". Both
         leave their results in the Channels dock and can coexist.</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>Measured</h3></div>
      <p><code>tools/check_split_channels.py</code> runs 31 assertions inside a real GIMP
         3.2: each channel equals the same component of the source layer (an off-by-one
         index shows up immediately), greyscale yields Gray only, no-alpha layers yield
         three, offset layers are padded with black, the channel is not clipped by an
         active selection, and prefix plus duplicate numbering behave.</p>
      <p>Speed: four channels from six megapixels take about 0.9 s — the layer is read once
         and then sliced, not read once per channel.</p>
    </div>
  </div>""")

PLUGIN_EN["hsv"] = dict(
    lede="""GIMP's curves only offer R / G / B / Alpha — there is no way to curve hue or
   saturation on its own. This plug-in turns the layer into a data image (red = S, green = V,
   blue = hue), gives each component its own curve, and one operator turns it back: at
   identity the original is restored pixel for pixel, and moving a curve moves only that
   component. Pick the <b>· multi</b> menu entry if you want the old "every layer switchable"
   layout.""",
    body="""  <div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>Two modes</h3><span class="pill">two menu entries</span></div>
      <p>The menu holds two separate procedures — <code>… · single</code> and
         <code>… · multi</code> — and the one you click is the mode you get. The dialog has a
         single switch left: put everything in a layer group.</p>
      <pre><code>single  HSV split group · pass-through (plus a mask when there is alpha)
 └─ 1 · HSV S/V/H mode  Normal  ← one operator chain computes the whole HSV colour

multi   HSV split group · pass-through (plus a mask when there is alpha)
 ├─ 3 · Value mode       HSV value
 ├─ 2 · Saturation mode  HSV saturation
 └─ 1 · Hue mode         HSV hue</code></pre>
      <p>The single stack is: decompose (<code>lb:hsv-dual</code>) → S curve (red) →
         V curve (green) → H curve (blue) → compose (<code>lb:hsv-compose</code>). Each
         component owns one channel and none of them leaks into another.</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>single or multi</h3></div>
      <p><b>single</b> sends S, V and H into <code>lb:hsv-compose</code> together: one layer,
         five filters, one encode, the smallest error.</p>
      <p><b>multi</b> is three component layers, each doing extract → curve → encode, stacked
         back with HSV's three component blend modes. Three layers means three encodes and
         three quantisations; what you buy is being able to switch any layer off — turn off
         the Hue layer and you see the intermediate result with only S/V changed, which makes
         it obvious what you are editing.</p>
      <p>Both modes use smooth splines for the identity curve (SMOOTH, three control points
         at (0,0), (128,128), (255,255)). All three sit on the 8-bit grid, so the spline is
         numerically identical to "256 sample points" — see the round-trip figures
         below.</p>
    </div>
  </div>

  <div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>Measured precision</h3></div>
      <p><b>single</b>: identity round trip 0.0002 codes on a 32-bit float image; 0.49 codes
         on 8-bit, which is the quantisation itself. Moving only the S curve leaves V and hue
         within <b>&lt; 0.001 codes</b> — the three components really are independent.</p>
      <p><b>multi</b>: the three-layer identity round trip measures 0.0015 codes in float,
         and it still stacks back with the original layer hidden. That is seven times the
         single figure — the leftover from three encode passes — but still in the
         thousandths of a code, invisible to the eye. In 8-bit both modes land on 0.49 codes
         where quantisation dominates. So single is more accurate; multi trades that for
         per-layer switches.</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>Watch out</h3></div>
      <p>The channel convention is hard: S in red, V in green, hue in blue. Pick the wrong
         channel for a curve and you feed one component's data into another. The hue curve
         must stay continuous (equal at both ends, no jumps in the middle); for a global hue
         rotation use <code>lb:hue-saturation</code>.</p>
      <p><code>single</code> depends on <code>lb:hsv-dual</code> /
         <code>lb:hsv-compose</code>; <code>multi</code> uses only GIMP's own
         <code>gegl:component-extract</code> and the HSV component blend modes.</p>
    </div>
  </div>""")

PLUGIN_EN["lch"] = dict(
    lede="""The same idea in CIE LCh: three curves for lightness, chroma and hue. LCh is Lab in
   polar form — a and b are rectangular, so a 1D curve on one of them drags chroma and hue
   along. In (L, C, h) you can move chroma without touching hue, and hue without touching
   chroma.""",
    body="""  <div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>Two modes</h3><span class="pill">two menu entries</span></div>
      <p>The menu holds two separate procedures — <code>… · single</code> and
         <code>… · multi</code> — and the one you click is the mode you get. The dialog has a
         single switch left: put everything in a layer group.</p>
      <pre><code>single  LCh split group · pass-through (plus a mask when there is alpha)
 └─ 1 · LCh L/C/h mode  Normal  ← one operator chain computes the whole LCh colour

multi   LCh split group · pass-through (plus a mask when there is alpha)
 ├─ 3 · Lightness mode  LCh lightness
 ├─ 2 · Chroma mode     LCh chroma
 └─ 1 · Hue mode        LCh hue</code></pre>
      <p>The single stack is: decompose (<code>lb:lch-dual</code>) → L curve (red) →
         C curve (green) → h curve (blue) → compose (<code>lb:lch-compose</code>).</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>Ranges</h3></div>
      <p>The conversion is babl's <code>CIE LCH(ab) alpha float</code> (D50), the same one
         <code>lb:lch-levels</code> uses. In the data image: L* 0…100 → L/100, C* 0…140 →
         C/140 (the most saturated sRGB blue is about 133.8, so there is headroom), and
         h 0…360° → h/360.</p>
    </div>
  </div>

  <div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>single or multi</h3></div>
      <p><b>multi</b> uses GIMP's three native LCh component blend modes, which forces every
         layer to <em>encode</em> its component as a colour the mode can read — the hue layer
         has to fake a ring of constant L* and C* (L*=70, C*=39.8, the whole circle inside
         sRGB), the chroma layer goes along the black→blue line. Three layers, three encodes,
         three quantisations, but every layer switches off on its own.</p>
      <p><b>single</b> sends all three components into compose, so none of that encoding is
         needed and hue can no longer be dragged off by per-layer quantisation. Three layers
         become one, fourteen filters become five.</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>Measured</h3></div>
      <p>Float identity round trip 0.0005 codes (multi with three layers: 0.002 codes),
         0.49 codes in 8-bit — single is more accurate, multi trades that for the switches.
         This plug-in additionally has to cross the hue and chroma encoding tables, but the
         curves themselves sit on grid points and add nothing.</p>
      <p>Editing only the C curve leaves L* and hue at the 0.00001-code level. Extreme chroma
         or hue leaves sRGB and 8-bit output clips at 0/1 — LCh's gamut is simply larger. Hue
         near neutral (C*≈0) is noise, but composition is unaffected. Depends on
         <code>lb:lch-dual</code> / <code>lb:lch-compose</code>.</p>
    </div>
  </div>""")

PLUGIN_EN["hsl"] = dict(
    lede="""GIMP ships component blend modes for HSV and LCh but not for HSL, and there is no
   HSL hue entry point either. This plug-in does not approximate HSL with HSV: it converts
   exactly, packs the three components into one data image and gives each its own curve.""",
    body="""  <div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>Two modes</h3><span class="pill">two menu entries</span></div>
      <p>The menu holds two separate procedures — <code>… · single</code> and
         <code>… · multi</code> — and the one you click is the mode you get. The dialog has a
         single switch left: put everything in a layer group.</p>
      <pre><code>single  HSL split group · pass-through (plus a mask when there is alpha)
 └─ 1 · HSL S/L/H mode  Normal  ← one operator chain computes the whole HSL colour

multi   HSL split group · pass-through (plus a mask when there is alpha)
 ├─ 2 · Hue mode      HSV hue  ← replaces H only
 └─ 1 · S / L mode    Normal   ← computes S, L and hue</code></pre>
      <p>The single stack is: decompose (<code>lb:hsl-dual</code>) → S curve (red) →
         L curve (green) → H curve (blue) → compose (<code>lb:hsl-compose</code>).</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>single or multi</h3></div>
      <p>S and L are coupled: C = (1−|2L−1|)·S, V = L + C/2, S_hsv = C/V. Converting back to
         HSV's S/V exactly means the encoder must read both at once — which is why they share
         one image in both modes.</p>
      <p><b>multi</b> puts one more Hue layer on top, borrowing HSV's hue mode (HSL and HSV
         hue angles are identical) while S and L pass through. Switching the Hue layer's eye
         off shows you "original hue plus the S/L you just edited".</p>
      <p><b>single</b> folds hue into compose and needs one layer only: one layer less, one
         quantisation less, at the cost of that per-layer switch.</p>
    </div>
  </div>

  <div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>L is not V</h3></div>
      <p>Using HSL's L as HSV's V is off by a lot: 25 codes at S=0.25, 64 codes at S=1
         (exactly C/2). This plug-in computes the real conversion inside compose instead of
         approximating it.</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>Measured</h3></div>
      <p>Float identity round trip 0.0001 codes (multi with two layers: 0.0014 codes),
         0.49 codes in 8-bit — single is more accurate, multi trades that for the switches.
         Editing only the S curve leaves L and hue within <b>&lt; 0.001 codes</b>.</p>
      <p>The conversion is babl's <code>HSLA float</code>, the same one
         <code>component-extract</code>'s <code>hsl-s</code> / <code>hsl-l</code> uses.
         Depends on <code>lb:hsl-dual</code> / <code>lb:hsl-compose</code>.</p>
    </div>
  </div>""")

PLUGIN_EN["lab"] = dict(
    lede="""Curves in CIELAB: L* is perceptual lightness, a runs green–magenta, b runs blue–yellow.
   "Pull b down when it is too yellow, push a up when it is too green" is far more direct than
   pulling RGB curves. The three components are packed into one data image, one channel each.""",
    body="""  <div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>Two modes</h3><span class="pill">two menu entries</span></div>
      <p>The menu holds two separate procedures — <code>… · single</code> and
         <code>… · multi</code> — and the one you click is the mode you get. The dialog has a
         single switch left: put everything in a layer group.</p>
      <pre><code>single  Lab split group · pass-through (plus a mask when there is alpha)
 └─ 1 · Lab a/b/L mode  Normal  ← one operator chain computes the whole Lab colour

multi   Lab split group · pass-through (plus a mask when there is alpha)
 ├─ 2 · L mode      LCh lightness  ← replaces L* only
 └─ 1 · a / b mode  Normal         ← computes a, b and lightness</code></pre>
      <p>The single stack is: decompose (<code>lb:lab-dual</code>) → a curve (red) →
         b curve (green) → L curve (blue) → compose (<code>lb:lab-compose</code>).</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>single or multi</h3></div>
      <p>GIMP only has LCh component blend modes; Lab's a and b have no counterpart. L* is the
         same quantity in Lab and LCh (bit-exact), so lightness can be borrowed as its own
         layer — but a and b have to be restored as a pair, since together they set chroma and
         hue and splitting them is not a linear map.</p>
      <p><b>multi</b> is therefore two layers: the a/b data layer computes the full colour
         underneath, the L layer goes on top in LCh lightness mode and swaps lightness only.
         Switch the L layer off to see "original lightness plus edited a/b".</p>
      <p><b>single</b> folds L* into compose and turns two layers into one. What goes away is
         not just a layer but the situation where one layer uses a blend mode and the other
         uses Normal.</p>
      <p>In the data image neutral grey sits at 0.502: pulling the a curve above 0.5 pushes
         towards magenta, below it towards green; the b curve works the same way (up = yellow,
         down = blue).</p>
    </div>
  </div>

  <div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>Ranges and measurements</h3></div>
      <p>Following babl's <code>CIE Lab float</code> (D50): a' = (a*+128)/255, L' = L*/100.
         Float identity round trip 0.0024 codes (multi with two layers: 0.0044 codes),
         0.49 codes in 8-bit. Editing only the a curve leaves b* and L* at the 0.00001-code
         level.</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>Watch out</h3></div>
      <p>a and b are rectangular: moving a changes chroma and hue as well (which is exactly
         what "the whole image went green" looks like). For chroma and hue independently, use
         the LCh plug-in. Points outside sRGB are clipped in 8-bit output — that is the gamut.
         Depends on <code>lb:lab-dual</code> / <code>lb:lab-compose</code>.</p>
    </div>
  </div>""")

PLUGIN_EN["hsi"] = dict(
    lede="""HSI's I is (R+G+B)/3 and its hue comes from a cosine definition, so none of GIMP's
   six component modes match — even borrowing HSV hue to rotate the angle drags I by 22 codes.
   All three components therefore share one layer: red = S, green = I, blue = hue, one curve
   each.""",
    body="""  <div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>One mode only</h3><span class="pill">single</span></div>
      <pre><code>HSI split group · pass-through (plus a mask when there is alpha)
 └─ 1 · HSI S/I/H mode  Normal  ← one operator chain computes the whole HSI colour
 └─ original layer (untouched, can be hidden)</code></pre>
      <p>Filter stack: decompose (<code>lb:hsi-dual</code>) → S curve (red) →
         I curve (green) → H curve (blue) → compose (<code>lb:hsi-compose</code>). Each
         component owns one channel and none of them leaks into another.</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>Why there is no multi</h3></div>
      <p>HSI cannot borrow a single component mode: I=(R+G+B)/3 is neither V nor L, and hue is
         a cosine definition, so wiring it into "HSV hue" mode preserves HSV's S/V and drags I
         by 0.085 (about 22 codes). The three components can only be computed together.</p>
      <p>The other four plug-ins do have multi (two or three component layers) because each of
         them can borrow at least one native component blend mode — HSV and LCh have all
         three, HSL borrows hue, Lab borrows lightness. HSI has none, so splitting it would
         simply be inaccurate. Hence single only.</p>
    </div>
  </div>

  <div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>The two hue angles are not the same thing</h3></div>
      <p>HSI's hue is a cosine definition — the true angle inside the constant-luminance plane
         — while HSV's is a parametric angle on a hexagonal projection. They agree at
         0°/30°/60° and differ by up to 1.117° in between. The data image stores the HSI angle
         and <code>lb:hsi-compose</code> inverts with the HSI cosine form, so nothing is ever
         converted halfway: the round trip is 0.0001 codes (0.5 codes in 8-bit).</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>Watch out</h3></div>
      <p>Average intensity I is closer to perceived brightness than HSV's max, which is why HSI
         turns up in image analysis and exposure correction. Pushing S or I to the extremes
         sends the inverse outside sRGB (HSI's gamut is a hexagonal pyramid, not a cube) and
         whatever falls out is clipped at 0/1. Depends on <code>lb:hsi-dual</code> /
         <code>lb:hsi-compose</code>; there is no fallback, the plug-in raises an error if
         either is missing.</p>
    </div>
  </div>""")

PLUGIN_EN["frequency"] = dict(
    lede="""Splits a face into <b>tone</b> and <b>detail</b>: low frequency carries the broad light
   and shade and skin transitions, high frequency carries pores, blemishes and fine lines.
   Editing low frequency is relighting, editing high frequency is controlling texture, and the
   two do not interfere — the oldest and steadiest structure in retouching.""",
    body="""  <div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>What gets created</h3><span class="pill">pass-through group</span></div>
      <pre><code>Frequency Separation group · pass-through (plus a mask when there is alpha)
 ├─ 2 · High frequency (detail)  Grain merge + high pass
 ├─ 1 · Low frequency (tone)     Normal + Gaussian blur
 └─ original layer (untouched, can be hidden)</code></pre>
      <p>Each layer carries one non-destructive filter and both use the same radius: change the
         radius on one and it has to change on the other, otherwise the stack no longer
         reproduces the original.</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>The two filter settings</h3></div>
      <p>Low frequency is <code>gegl:gaussian-blur</code> with std-dev = radius; high frequency
         is <code>gegl:high-pass</code> with std-dev = radius and <b>contrast set to 2.0</b>. The
         default 1.0 produces only half the difference and the stack comes back grey — that one
         was measured, not guessed.</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>Why it is an identity</h3><span class="pill">pixel exact</span></div>
      <p>The high-pass layer is really H = 0.5 + (original − low), and stacking back uses grain
         merge (H + L − 0.5), so the 0.5 offset cancels. A freshly created group is therefore
         pixel-identical to the original layer; the remaining error comes from about 1 code of
         fixed-point offset inside <code>gegl:high-pass</code> and does not depend on the
         radius.</p>
    </div>
  </div>

  <div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>How to work with it</h3></div>
      <ul>
        <li><b>Low frequency:</b> a low-opacity brush, clone or smudge tool flattens the
            patches — blotchiness, uneven skin tone and light transitions all live here.</li>
        <li><b>High frequency:</b> clone or healing brush removes blemishes, pores and fine
            lines without touching the light.</li>
        <li>The radius is the dividing line: on a 1024-pixel image start at 4–8 px. Too large
            and detail gets smeared into tone; too small and broad patches stay in the high
            frequency.</li>
        <li>To start over, set both radii back or delete the group and generate it again — the
            original layer was never touched.</li>
      </ul>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>Measured</h3><span class="pill">check_retouch.py</span></div>
      <p>Identity within 1.5 codes in float and 8-bit; still an identity after changing the
         radius (so the structure really is live); hiding the original layer lets the two
         rebuild it; images with alpha keep their transparency through the group mask, zero
         error.</p>
      <p>Parameters: radius 0.2–100 px (default 8), and a group toggle.</p>
    </div>
  </div>""")

PLUGIN_EN["dodge"] = dict(
    lede="""One curve to lighten, one to darken, each under a fully black mask. Paint where you
   want it and only there does the image get lighter or darker — everywhere else stays
   pixel-identical, so you can keep stacking and undo at any time.""",
    body="""  <div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>What gets created</h3><span class="pill">two layers, black masks</span></div>
      <pre><code>Dodge &amp; Burn group · pass-through (plus a mask when there is alpha)
 ├─ 2 · Darken (black mask)  Normal · curve pulled down
 ├─ 1 · Lighten (black mask) Normal · curve pushed up
 └─ original layer (untouched, can be hidden)</code></pre>
      <p>Both layers are in Normal mode with one <code>gimp:curves</code> (value channel) each;
         the masks are fully black, so the moment the group is created the two layers do not
         take part in the composite — pixel-identical to the original.</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>You paint the mask, not the layer</h3></div>
      <p>Click the layer's mask thumbnail (the small image with the white frame, not the layer
         thumbnail), pick a soft brush, white, opacity 10–20%. Where you paint the mask turns
         white and that layer shows through: painting the lighten layer brightens, painting the
         darken layer darkens. Overdone? Switch the foreground to black and paint it back.</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>How strong the curve is</h3><span class="pill">12%</span></div>
      <p>The "strength" parameter is how far the curve deviates from the diagonal at midtones:
         12 means 0.12 at 0.5, about 30 codes. Default 12, range 1–40. Err on the weak side — one
         more pass is easier to take than one too many.</p>
    </div>
  </div>

  <div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>How to work with it</h3></div>
      <ul>
        <li><b>Lighten:</b> forehead, bridge of the nose, cheekbone highlights, the triangle
            under the eyes — push up what should be forward and the face reads as three
            dimensional.</li>
        <li><b>Darken:</b> the sides of the cheeks, jawline, shadow beside the nose, eye
            sockets — pull back what should recede.</li>
        <li>Alternate as you go (lighten → darken → look again) instead of adding brightness
            in one direction until the skin looks plastic.</li>
        <li>To check how much you painted, Alt-click the mask thumbnail to view the mask on its
            own — the black and white distribution is obvious.</li>
      </ul>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>Measured</h3><span class="pill">check_retouch.py</span></div>
      <p>Identity round trip 0 codes in float and 0 codes in 8-bit (the masks are black, the
         layers do not take part); where the mask is white the result equals the curve value
         exactly; untouched pixels do not move by one bit; images with alpha keep transparency
         through the group mask, zero error.</p>
    </div>
  </div>""")

PLUGIN_EN["grey"] = dict(
    lede="""A 50% grey layer set to soft light — soft light is an identity at 0.5, so a freshly
   created layer is pixel-identical to the original. From there a white brush lightens and a
   black brush darkens, without a single original pixel being touched: delete the layer and you
   are back at the start.""",
    body="""  <div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>What gets created</h3><span class="pill">one layer</span></div>
      <pre><code>Neutral Grey group · pass-through (plus a mask when there is alpha)
 └─ 1 · Neutral grey  Soft light · the layer is all 128 grey
 └─ original layer (untouched, can be hidden)</code></pre>
      <p>One layer, no mask: the whole layer is filled with encoded grey 0.5 and set to soft
         light. You paint straight on this layer, unlike dodge &amp; burn where you switch to a
         mask.</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>Why soft light, not overlay</h3></div>
      <p>Both are identities at 0.5 and differ in slope: soft light is gentle, so one or two
         strokes land within a few codes — right for repeated fine adjustment. Overlay is twice
         the slope, twice as strong for the same pressure, and much easier to blotch.</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>Why 128, not Lab mid grey</h3></div>
      <p>The layer is filled with encoded value 0.5 (128 in 8-bit). Lab's L*=50 converts to
         about 0.46 in sRGB, and soft-lighting that darkens the whole image a little — which is
         no longer an identity. This is the trap neutral grey is most often caught by.</p>
    </div>
  </div>

  <div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>How to work with it</h3></div>
      <ul>
        <li>Select the "1 · Neutral grey" layer, soft brush, opacity 5–15%, flow 10–30%.</li>
        <li>White paints light: flatten dark patches, bags under the eyes, nasolabial
            shadows.</li>
        <li>Black paints dark: pull back highlights, knock down shine, deepen contours.</li>
        <li>Overdone? Paint it back with 50% grey (#808080) — this is where it beats dodge
            &amp; burn, which needs the mask inverted.</li>
      </ul>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>Measured, and one implementation note</h3><span class="pill">0 codes</span></div>
      <p>Identity round trip is 0 codes in both float and 8-bit; white lightens, black darkens,
         untouched pixels do not move by one bit; images with alpha keep transparency through
         the group mask.</p>
      <p>After writing the grey pixels the plug-in must <code>flush()</code> and then
         <code>update()</code>: changing only the private buffer without telling the core
         leaves the projection stale, so the export is right while that layer looks black on
         screen. This release fixes exactly that, and the regression suite now asserts an
         <code>update(0,0,W,H)</code>.</p>
    </div>
  </div>""")

PLUGIN_EN["observe"] = dict(
    lede="""The most expensive mistake in retouching is adjusting what you cannot see yet. These
   six turn "build an inspection layer first" into one click: the copy, the filter and its
   settings are already in place. Hide it or delete it when you are done — not one pixel of the
   original was touched.""",
    body="""  <div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>What gets created</h3><span class="pill">one copy</span></div>
      <pre><code>Observe · Steep curves    a copy + a layer filter (settings stay editable)
original layer            untouched, not one pixel changed</code></pre>
      <p>The copy carries the full pixels and the filter sits on the copy: right-click it →
         Layer → Filters and the parameters are still live. Nothing is baked into pixels, and
         deleting the layer leaves no trace.</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>Why not an adjustment layer</h3></div>
      <p>GIMP 3 has no stand-alone adjustment layer, but a layer filter is the equivalent:
         <b>the settings are live, the pixels are not</b>. The only difference is that it has to
         hang off a layer, so we duplicate one first — no functionality is lost.</p>
    </div>
  </div>

  <div class="dl primary-dl">
    <div class="dl-head"><h3>What the six show you</h3><span class="pill">no arguments, one click</span></div>
    <div class="table-wrap"><table class="op-table">
      <thead><tr><th>Menu item</th><th>Filter</th><th>What it reveals</th></tr></thead>
      <tbody>
        <tr><td><b>Black &amp; White</b></td><td><code>gimp:desaturate</code> (<b>luminance</b>)</td>
            <td>Structure, dust, bumps, brightness differences between patches. Most skin
                problems are already visible here; this is the layer that pairs with neutral
                grey and dodge &amp; burn</td></tr>
        <tr><td><b>Steep Curves</b></td><td>an S-curve, midtone slope about 2.3x</td>
            <td>Faint blotches and uneven tone. Transitions you would stare at for a minute
                turn into obvious patches</td></tr>
        <tr><td><b>Wave Curves</b></td><td>desaturate + a four-peak zigzag curve</td>
            <td>Banding, broken tone steps, steps inside a gradient. Continuous tone folds
                back and forth, so a break shows up at once — a contour map of the skin</td></tr>
        <tr><td><b>Saturation +100</b></td><td><code>gimp:hue-saturation</code>, +100</td>
            <td>Redness, colour casts, the edges of colour patches</td></tr>
        <tr><td><b>Threshold</b></td><td>desaturate + a hard step at the median</td>
            <td>Dust, acne, small specks. The harshest of the six — only shapes survive</td></tr>
        <tr><td><b>Posterize</b></td><td><code>gimp:posterize</code>, 4 levels</td>
            <td>Patch boundaries and whether a gradient is clean. Gentler, keeps some structure</td></tr>
      </tbody>
    </table></div>
  </div>

  <div class="dl-grid">
    <div class="dl">
      <div class="dl-head"><h3>Why the threshold uses the median</h3></div>
      <p>A fixed 0.5 does not work: a dark image (night shot, dark screenshot, underexposed
         photo) sits entirely below 0.5 and comes out as one black block with nothing to see.
         Cutting at the layer's <b>median</b> keeps black and white roughly balanced.</p>
      <p>It also avoids <code>gimp:threshold</code>: its low / high arguments do not behave the
         way the two sliders in the UI do — measured, <code>low == high</code> (the obvious way
         to get a hard cut) turns the whole layer black, and narrowing the range moves the cut
         point around. A curve with a one-code step is deterministic: the cut is the median.</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>Two details that are easy to miss</h3></div>
      <p><b>Wave and threshold desaturate first.</b> Applied to colour, the contours pick up
         each channel's own hue (purple, green, blue rings) — informative but noisy, and it
         makes "is this patch uneven?" harder to judge. Letting the three channels cross the
         threshold separately also turns the threshold layer colour.</p>
      <p><b>Black &amp; white uses luminance, not lightness.</b> Luminance weights R/G/B the
         way the eye does: a red and a green patch can have the same lightness and still differ
         in luminance. Spotting blotches needs the latter.</p>
    </div>
  </div>""",
)

PLUGIN_EN["luminosity"] = dict(
    lede="""Luminosity masks turn "this part should be brighter" from a description into a
   selection you can load at any time. Seven channels cut by brightness, all in the channels
   dialog: double-click one and it becomes a selection. Brighten the sky, darken the ground,
   work on the midtones alone -- no more hand-painted masks.""",
    body="""  <div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>What gets built</h3><span class="pill">seven channels</span></div>
      <pre><code>Luminosity · Lights 1 (&gt; 64)     widest highlight mask
Luminosity · Lights 2 (&gt; 128)
Luminosity · Lights 3 (&gt; 192)     only the brightest
Luminosity · Darks 1 (&lt; 192)      widest shadow mask
Luminosity · Darks 2 (&lt; 128)
Luminosity · Darks 3 (&lt; 64)
Luminosity · Midtones (64-192)   trapezoid, fading at both ends</code></pre>
      <p>They land in the <b>channels dialog</b>, not the layer stack -- that is their native
         form in Photoshop too. Double-click one to load it as a selection; curves, levels and
         sharpening then act only inside it.</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>Three steps to use it</h3></div>
      <p><b>1</b>　Select a layer, run the menu item -- all seven are built<br>
         <b>2</b>　Double-click a channel to load it as a selection<br>
         <b>3</b>　Duplicate the layer, adjust the curve inside the selection</p>
      <p>To hang one as a layer mask: select the channel, then right-click the layer
         (pairs with <b>Channel to Mask</b>). Re-running deletes the previous batch first, so
         the channels never pile up.</p>
    </div>
  </div>

  <div class="dl primary-dl">
    <div class="dl-head"><h3>What each one selects</h3><span class="pill">linear level stretch</span></div>
    <div class="table-wrap"><table class="op-table">
      <thead><tr><th>Channel</th><th>How it is computed</th><th>What it picks</th></tr></thead>
      <tbody>
        <tr><td><b>Lights 1 (&gt; 64)</b></td><td>luminance 64-255 stretched to 0-255</td>
            <td>Sky, lit surfaces, white walls -- everything outside the shadows. The workhorse</td></tr>
        <tr><td><b>Lights 2 (&gt; 128)</b></td><td>128-255</td>
            <td>Clear highlights. Pull down highlights, recover cloud detail</td></tr>
        <tr><td><b>Lights 3 (&gt; 192)</b></td><td>192-255</td>
            <td>Clouds, lamps, specular hits. For touching only the brightest patch</td></tr>
        <tr><td><b>Darks 1 (&lt; 192)</b></td><td>inverse of Lights 3</td>
            <td>Everything from the shadows up into the midtones</td></tr>
        <tr><td><b>Darks 2 (&lt; 128)</b></td><td>inverse of Lights 2</td>
            <td>Clear shadow areas. Darken the edges into a vignette</td></tr>
        <tr><td><b>Darks 3 (&lt; 64)</b></td><td>inverse of Lights 1</td>
            <td>Crushed blacks. Lift shadow detail, clean up noise there</td></tr>
        <tr><td><b>Midtones (64-192)</b></td><td>Lights 1 minus Lights 3, normalised</td>
            <td>The tonal band the subject lives in, fading at both ends -- add contrast
                without touching highlights or shadows</td></tr>
      </tbody>
    </table></div>
  </div>

  <div class="dl-grid">
    <div class="dl">
      <div class="dl-head"><h3>Why channels, not layers</h3></div>
      <p>A luminosity mask <i>is</i> a channel in Photoshop; "load as selection" is how it is
         used. Gray layers work too, but every use costs an extra "layer to selection" step --
         one extra step means it gets used less.</p>
      <p>All seven share one luminance pass: duplicate the layer, desaturate (weighted), read
         the pixels once, apply seven look-up tables, delete the copy. So they are cut from the
         same brightness and cannot drift apart.</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>Two implementation details</h3></div>
      <p><b>Midtones subtract, they do not multiply.</b> Multiplying two highlight masks peaks
         around 170 -- a muddy grey that needs another curve before it is usable as a mask.
         Subtracting and renormalising puts the peak at pure white with pure black at both
         ends.</p>
      <p><b>Built at 8 bits (256 levels).</b> A mask is a continuous gradient and 256 levels
         are invisible in almost any composite. If 16-bit landscape work ever shows stepping,
         the same masks can be routed through GEGL levels so the precision follows the image.</p>
    </div>
  </div>""",
)

PLUGIN_EN["alpha-curves"] = dict(
    lede="""GIMP's curves tool does have an Alpha channel, but that curve can only edit
   transparency that already exists — it has no idea what the red channel holds. Deciding
   transparency from a colour channel means moving the channel into alpha first. This plug-in
   does both steps: <b>channel → alpha</b>, then an <b>alpha curve you can draw</b>. Both are
   non-destructive filters.""",
    body="""  <div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>What gets created</h3><span class="pill">two filters</span></div>
      <pre><code>Alpha Curves
 ├─ 2 · Alpha curve    gimp:curves (channel = Alpha)
 └─ 1 · Channel → alpha  lb:channel-range-to-alpha</code></pre>
      <p>The first filter writes the chosen channel into alpha linearly: the four sliders go to
         l1=0, l2=255, r1=r2=255 so the ramp fills the whole range and the mapping collapses to
         "alpha ← channel value". The second is an ordinary curve whose input is exactly that
         channel value.</p>
      <p>Open "2 · Alpha curve" and it starts with three control points on a flat top:
         (0, 255), (128, 255), (255, 255). The curve is SMOOTH rather than a hand-drawn sample
         table — three handles, drag any one and the whole curve follows, no hunting through
         dozens of sampled dots. Press it down a little and the shadows become semi-transparent;
         press it to the bottom and they vanish. Whatever you draw is the mapping.</p>
      <p>The moment it is attached the channel is pushed to fully opaque; for "attach it and
         change nothing", drag the three points back onto the diagonal (45°).</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>Relation to Range → Alpha</h3></div>
      <p><code>lb:channel-range-to-alpha</code> does two things in one step: pick a channel and
         multiply it into alpha through a four-slider trapezoid. A curve cannot do that in one
         step — it cannot see "what the channel is", only alpha itself. Hence two filters here:
         move the channel into alpha, then draw the curve.</p>
      <p>Conversely, the operator's trapezoid is just one shape a curve can take. The
         <code>shape</code> parameter offers four starting points, all smooth curves and all
         draggable once attached:</p>
      <ul>
        <li><code>auto</code> / <code>flat</code> (default) = three points at the top, alpha
            wide open</li>
        <li><code>band</code> = blend-if style: closed at both ends, open in the middle</li>
        <li><code>identity</code> (45°) = alpha equals the channel value, a plain copy</li>
        <li><code>soft</code> = smoothstep: shadows more transparent, highlights more solid</li>
      </ul>
    </div>
  </div>

  <div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>Measured</h3><span class="pill">check_alpha_curves.py</span></div>
      <p>With the identity curve, alpha differs from the chosen channel by ≤ 1 code and RGB does
         not move by a single code; the default flat top opens alpha completely (even the
         darkest point is 1); <code>band</code> matches
         <code>lb:channel-range-to-alpha</code>'s trapezoid at both ends and in the middle
         (≤ 3 codes), while the sharpest corner is rounded by the spline and can differ by up to
         42 codes — the curve is soft where the operator has a hard corner. 8-bit output is
         ≤ 2 codes.</p>
      <p>When the source is semi-transparent the result is a multiply, not a replace:
         alpha = original alpha × curve(channel value), matching the operator. 45 assertions in
         the regression suite.</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>Notes</h3></div>
      <p>Both filters sit on the layer, so they can be switched off one by one in the Layers
         panel and re-tuned at any time without touching pixels. Choosing alpha as the source
         channel attaches only the second filter — the purest form of "curve the transparency I
         already have".</p>
      <p>The curve's trc is pinned to encoded values, the same scale as
         <code>channel-range-to-alpha</code>'s 0–255 sliders. Depends on
         <code>lb:channel-range-to-alpha</code> (except in alpha mode).</p>
    </div>
  </div>""")

PLUGIN_EN["color-range"] = dict(
    lede="""GEGL operator properties are static: <code>lb:color-mask-select</code> holds a set of
   limits for highlights, shadows and midtones, and GIMP's generic dialog displays all four
   0–255 sliders <b>at once</b>, none of them changing when you switch the target. This plug-in
   replaces it with its own dialog: pick a hue family and you get tolerance only, pick highlights
   and you get one range slider defaulting to 192, shadows 64, midtones a low of 64 and a high of
   192.""",
    body="""  <div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>Why a shell is needed</h3><span class="pill">static vs dynamic</span></div>
      <p>GEGL property declarations are fixed at compile time: there is no mechanism linking a
         <code>property_enum</code> to four <code>property_int</code>s, and a dialog cannot swap
         other widgets out when the enum changes. The operator therefore has to keep all four
         sliders permanently, and with "red" selected they still occupy the interface while doing
         nothing at all.</p>
      <p>What can really react is the program's own GTK dialog. The pixel work still goes to
         <code>lb:color-mask-select</code> — the shell only decides "which mode shows which
         sliders, and what each starts at", so both entry points compute identical pixels.</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>Starting point per mode</h3></div>
      <ul>
        <li>Red / yellow / green / cyan / blue / magenta: colour tolerance 50, minimum chroma 0
            (the range is the hue circle, there is no threshold slider)</li>
        <li>Highlights: range 192 (luminance ≥ 192 counts as highlight)</li>
        <li>Shadows: range 64 (luminance ≤ 64 counts as shadow)</li>
        <li>Midtones: low 64 / high 192</li>
        <li>Custom colour: picker button (pure red by default) + tolerance + minimum chroma</li>
      </ul>
      <p>Switching modes only swaps the page, and each page remembers its own values: change the
         highlight 192, switch to shadows, come back — it is still your number.</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>Preview and commit</h3><span class="pill">red overlay</span></div>
      <p>While you drag, the canvas shows a live red overlay (changes within 60 ms are merged
         into one recompute). Pressing OK turns the overlay off before merging, so no red is baked
         into the layer; the mask is written into the layer's alpha. Cancel removes the preview
         filter entirely, including any alpha channel added along the way.</p>
      <p>The difference from a non-destructive filter: this applies once and cannot be re-tuned
         after merging. If you want live parameters, attach the menu's
         <code>lb:color-mask-select</code> operator as a filter — same parameters, same pixels,
         plainer interface.</p>
    </div>
  </div>

  <div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>Notes</h3></div>
      <p>Depends on <code>lb:color-mask-select</code>; if the operator is missing the plug-in
         fails with an explicit error and a hint about the download rather than silently doing
         nothing. Layer groups have no pixels, so it refuses and asks you to merge first.</p>
    </div>
  </div>""")


PLUGIN_EN["channel-to-mask"] = dict(
    lede="""The native route is <b>Layer → Mask → Add Layer Mask → Channel</b>, then picking a
   channel in the dialog — one layer at a time. This plug-in reverses the order: pick a channel
   in the Channels dock, select the layers you want masked, right-click once. Several layers at
   a time, and an invert switch. It is the exact inverse of <code>Layer to Channel</code>.""",
    body="""  <div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>GIMP can do it — here is the difference</h3><span class="pill">four steps → one</span></div>
      <p>GIMP does have "mask from a channel", but the path is fixed: select the layer, menu to
         <b>Layer → Mask → Add Layer Mask</b>, choose the Channel type, then pick one in the
         dialog. Three layers means walking it three times.</p>
      <p>This plug-in adds three things only: <b>it lives in the right-click menu</b> (mask the
         layer you clicked), <b>it takes several layers at once</b> (multi-select in the Layers
         dock, all get the same content), and <b>it can invert</b> (mask by the channel's
         complement). Pixel results are bit-for-bit identical to the native route, mid-grey
         drift included.</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>Grey level is mask strength</h3></div>
      <ul class="deps">
        <li><b>Black</b> hides, <b>white</b> shows, <b>mid grey</b> is partial</li>
        <li>The channel is the one you <b>right-clicked in the Channels dock</b>; with no
            click it falls back to the dock selection, then to the only channel in the image.
            A name overrides all of that</li>
        <li>No mask yet → a new one is built the native way</li>
        <li>Mask already there → dropped and rebuilt, identical to a fresh native one, so <b>re-running refreshes it</b></li>
      </ul>
      <p>Offset layers need no attention: the mask matches the layer's size and samples the
         channel at the same canvas position, so nothing lands shifted.</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>Numbers identical to native</h3><span class="pill">128 → 188</span></div>
      <p>GIMP 3 has no direct "channel to mask" entry, so the native route is two steps:
         <b>channel → selection → mask from selection</b>. This plug-in takes the same road and
         calls the same <code>create_mask(SELECTION)</code>, so results match bit for bit —
         including the mid-grey drift: on a default 8-bit image a channel value of 128 produces
         a mask value of <b>188</b>, not 128.</p>
      <p>On 32-bit linear precision the channel itself holds linear values, the straight copy
         happens to be correct, and nothing drifts. The plug-in adds no compensation: whatever
         native does is what you get.</p>
    </div>
  </div>
  <p class="note">No dependency on this project's operators: it calls GIMP's own
     <code>gimp-image-select-item</code> and mask PDB, and never writes pixel buffers itself.
     Entering from a channel's right-click menu uses that very channel, so there is nothing to
     select first; when no source can be found it fails with an explicit message listing the
     available channels. Layer groups have no pixels, so it refuses and asks you
     to merge first.</p>""")


PLUGIN_EN["convert"] = dict(
    lede="""Channels, selections, layer masks and paths, converted in every direction: twelve
   menu items plus <b>Path to Bitmap</b>, each one click and done — no parameter dialog. Natively these paths are spread
   across four places, and <b>mask → channel does not exist at all</b>; it takes a detour
   through the selection in two steps. A path is a <b>lossy stop</b>: it carries geometry and
   no alpha, so anything going into a path is traced along the 50% contour.""",
    body="""  <div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>Why it needs its own entry</h3><span class="pill">four places</span></div>
      <p>Doing the same thing natively means remembering three routes: <b>Select</b> menu to
         save a channel, the <b>channel context menu</b> to make a selection, and
         <b>Layers → Mask → Add Layer Mask</b> with a type picked in the dialog. Same family
         of operations, three locations, and the directions reverse halfway through.</p>
      <p>Worse, <b>mask → channel simply is not there</b>: GIMP has no such procedure, so it
         is "mask to selection" and then "selection to channel" — two steps, two menus. This
         plug-in makes it one.</p>
      <p>Paths are the same story: <b>path → selection</b> lives in the Paths context menu and
         <b>selection → path</b> in the Select menu, while <b>channel / mask ↔ path</b> has no
         native entry at all and has to be assembled by hand. All of it now sits in one
         Convert menu, first split <b>by source</b> (Channel / Selection / Mask / Path /
         Layer) and each item named by its destination.</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>Thirteen directions</h3><span class="pill">zero arguments</span></div>
      <ul class="deps">
        <li><b>Channel to Selection</b></li>
        <li><b>Selection to Channel</b></li>
        <li><b>Channel to Mask</b></li>
        <li><b>Mask to Channel</b></li>
        <li><b>Selection to Mask</b></li>
        <li><b>Mask to Selection</b></li>
        <li><b>Path to Selection</b></li>
        <li><b>Selection to Path</b></li>
        <li><b>Path to Channel</b></li>
        <li><b>Channel to Path</b></li>
        <li><b>Path to Mask</b></li>
        <li><b>Mask to Path</b></li>
        <li><b>Path to Bitmap</b> — rasterise to a pixel layer</li>
      </ul>
      <p>A menu item without an ellipsis <b>runs immediately</b>: the source is read from the
         context, so there is nothing to pick in a dialog.</p>
      <p>The last one is different from the other twelve. All of those shuffle objects inside
         GIMP; <b>Path to Bitmap</b> is the only one that turns geometry into pixels. A path
         carries no fill colour and no line width, so rasterising it here means filling its
         interior with the foreground colour — the same thing the native "Edit > Fill with
         foreground colour" does on a path. The new layer is cropped to the path's bounding
         box and offset back into place, so rasterising a 24×24 icon does not also hand you a
         4000×3000 empty layer. For outlines rather than solid shapes, use the native
         "Edit > Stroke Path".</p>
      <p>A <b>vector layer</b> (GIMP 3.2) is the other case: it carries its own fill colour,
         stroke colour and width, so it is rasterised <b>as it looks</b> and replaces that
         layer — one layer in, one layer out, no foreground-colour copy stacked on top.</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>The source is always "current"</h3></div>
      <ul class="deps">
        <li><b>Channel</b> = the one right-clicked in the Channels dock, else the dock
            selection, else the only channel in the image</li>
        <li><b>Selection</b> = the active pixel selection; <b>none means select-all</b></li>
        <li><b>Mask</b> = the selected layer's layer mask</li>
        <li><b>Path</b> = the one right-clicked in the Paths dock, else the dock selection,
            else the only path in the image</li>
        <li>Sinks: a new channel or path, or masks on every selected layer</li>
      </ul>
      <p>An existing mask is <b>dropped and rebuilt</b>, bit-for-bit identical to a fresh
         native one — change the source and re-run to refresh.</p>
    </div>
  </div>

  <div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>Bit-for-bit with native</h3><span class="pill">the hard requirement</span></div>
      <p>None of the twelve directions touches a pixel buffer. Each one calls GIMP's own
         procedure: <code>gimp-image-select-item</code> for a channel or path to a selection,
         <code>gimp-selection-save</code> for a selection to a channel,
         <code>create_mask(SELECTION)</code> for a selection to a mask, and
         <code>plug-in-sel2path</code> — the procedure behind Select &gt; To Path — for a
         selection to a path. Where native has no direct entry (channel ↔ mask, channel / mask
         ↔ path) it runs the native two steps through the selection.</p>
      <p>That means mid greys carry the native drift: on a default 8-bit image a channel value
         of 128 reads back as <b>188</b> in the selection, and a selection value of 128 reads
         back as <b>55</b> in a channel. Selection ↔ mask converts properly in GIMP, so that
         pair does not drift. On 32-bit linear precision the six bitmap directions do not drift
         at all. The path directions follow the same chain: channel → path first becomes the
         188 selection, then the contour is taken at 50%, exactly like doing the two native
         steps by hand.</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>Why single steps look wrong</h3></div>
      <p><b>It is not the plug-in's arithmetic.</b> Channels and masks store <code>Y'</code>
         (sRGB encoded); the selection stores linear alpha. Native copies the <code>Y'</code>
         value straight in as linear coverage, so 128 becomes 188, and the reverse direction
         squashes it to 55.</p>
      <p><b>Round trips cancel out.</b> 188 stored back into a channel becomes 128 again, so two
         steps in a row look fine; only a single step shows it. That is native behaviour and the
         plug-in does not compensate.</p>
      <p><b>Masks are 8-bit.</b> Expect ±1 quantisation in the deep shadows, exactly as native;
         offset layers align by canvas, also as native.</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>Relation to Channel to Mask</h3></div>
      <p><b>Channel to Mask...</b> (in the Mask group, with an ellipsis) is the
         <b>configurable</b> version of the same action: channel by name, invert, several
         layers at once.</p>
      <p><b>Convert → Channel → Channel to Mask</b> (no ellipsis) is the one-click version: it takes the
         channel you clicked in the dock and does not invert. Use the quick one day to day, the
         parameterised one when you need to adjust.</p>
    </div>
  </div>
  <p class="note">None of the twelve directions depends on this project's operators — they only
     call GIMP's own channel, selection, mask and path PDB. A missing source produces an explicit
     message (no channel found / no mask / no path / layer group has no pixels) instead of
     silently doing nothing. <b>A path is a lossy stop</b>: feathered, gradient and anti-aliased
     edges collapse to a hard boundary on the way into a path, because a path carries geometry
     and no alpha — the native To Path does the same. Going the other way loses nothing:
     rasterising a path gives clean hard edges.</p>""")

PLUGIN_EN["max-min"] = dict(
    lede="""Photoshop's Maximum / Minimum filter: every pixel takes the largest or smallest
   value in its neighbourhood. Maximum pushes bright areas outwards and swallows small dark
   specks; minimum shrinks bright areas and eats leftover fringes. GIMP 3 no longer has it —
   <code>gegl:dilate</code> / <code>gegl:erode</code> are not built into the official
   Windows binaries and <code>plug-in-dilate</code> was removed after 2.10 — so this uses the
   project's own <code>lb:max-min</code> operator.""",
    body="""  <div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>Two directions, one operation</h3><span class="pill">morphology</span></div>
      <p><b>Maximum (dilate)</b> takes the largest value around each pixel: bright areas grow
         a ring outwards and small dark specks disappear. <b>Minimum (erode)</b> takes the
         smallest: bright areas shrink, dark specks vanish and the fringe left after a cut-out
         is chewed away.</p>
      <ul class="deps">
        <li><b>Grow / shrink</b> a mask or channel by a ring</li>
        <li><b>Despeckle</b> — minimum for bright specks, maximum for dark ones</li>
        <li><b>Glow base</b> — maximum spreads the highlights before blending back</li>
        <li><b>Thickness</b> — erode and subtract from the original for an outline</li>
      </ul>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>Why it has to be written here</h3></div>
      <p>Up to 2.10 there was Filters &gt; Generic &gt; Dilate / Erode; afterwards GEGL's
         <code>gegl:dilate</code> / <code>gegl:erode</code> took over. Those are workshop
         operators and <b>are not compiled into the official Windows build</b>: on 3.2.8
         <code>gegl --list-all</code> does not list them and there is no
         <code>plug-in-dilate</code> in the PDB at all.</p>
      <p>The only native leftovers are <code>gimp-selection-grow</code> /
         <code>-shrink</code>, and those work on selections only — they cannot change a mask or
         a layer's pixels.</p>
    </div>
  </div>

  <div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>Four parameters</h3><span class="pill">mirrors PS</span></div>
      <ul class="deps">
        <li><b>Mode</b> — maximum (dilate) / minimum (erode)</li>
        <li><b>Radius</b> — 1–100 px; r=1 is a 3×3 window, one ring outwards</li>
        <li><b>Shape</b> — square or round, i.e. PS's “Preserve: Squareness / Roundness”</li>
        <li><b>Affect alpha</b> — off by default; PS leaves layer opacity alone too</li>
      </ul>
      <p>Radius means the same thing as in PS: it checks a <b>(±r, ±r)</b> neighbourhood, not a
         window edge length — so r=1 gives exactly 3×3.</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>Colour fringing is correct</h3></div>
      <p>PS applies this per channel on an RGB composite, which is why red/blue edges pick up a
         magenta fringe. The operator does the same and makes no attempt to balance channels.</p>
      <p>For no fringing, target a single-plane drawable: a mask, a channel or a greyscale
         layer. On a mask the operation is pure grow / shrink.</p>
    </div>
  </div>

  <div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>Bit-exact: compared in the buffer's own precision</h3><span class="pill">u8 / u16 / f32</span></div>
      <p>A maximum only needs ordering, but the value still has to be carried out untouched.
         So there are three copies of the kernel: u8 compares u8, u16 compares u16, float32
         compares float32, with <b>no format conversion in between</b>. Reading a u16 as float
         and writing it back moves some pixels by one code — that is not allowed here.</p>
      <p>No colour management, no gamma conversion: PS's Maximum / Minimum also work straight on
         channel values.</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>No darkened border</h3></div>
      <p>Outside the canvas the edge pixels are replicated. For a min/max that is
         <b>bit-identical</b> to only counting the in-canvas part of the window: the replicated
         values are copies of an edge pixel that is already inside it. Unlike a blur, nothing
         darkens at the border.</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>Speed</h3></div>
      <p><b>A square window is separable</b> — one horizontal pass, one vertical, both
         independent of the radius: on a 3 MP image r=1 and r=100 both take tens of
         milliseconds. <b>A disc</b> has a different half-width per row and cannot be split;
         its cost grows linearly with the radius (3 MP at r=100 is about 1.2 s).</p>
    </div>
  </div>
  <p class="note">On a layer this is a <b>non-destructive filter</b>: change the parameters or
     toggle it off at any time. Masks and channels carry no filter stack (measured on GIMP 3:
     appending a filter to a mask neither errors nor has any effect on rendering), so those two
     are baked into pixels and undone with undo. Regression: <code>check_max_min.py</code>
     (27 checks against an O(r²) brute force — u8 / u16 / f32 × square / round × three radii,
     plus band seams and a radius larger than the image) and
     <code>check_max_min_plugin.py</code> (12 checks: PDB, filter attachment, mask baking,
     error branches).</p>""")

PLUGIN_EN["cutout"] = dict(
    lede="""Lift the subject off its background: one feathered mask on the layer, everything
   else transparent — optionally with a flat colour (ID photos, product shots) or a new
   background picture underneath. Two routes: the AI one separates single hairs, the local
   one eats plain and gradient backgrounds in milliseconds.""",
    body="""  <div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>Which route does what</h3><span class="pill">pick by photo</span></div>
      <div class="table-wrap"><table class="op-table">
        <thead><tr><th>Menu item</th><th>How it finds the subject</th><th>When to use it</th></tr></thead>
        <tbody>
          <tr><td><b>Cut Out (AI)</b></td>
              <td>A downscaled copy goes to the local ComfyUI <code>RMBG</code> or
                  <code>BiRefNetRMBG</code> node; the returned alpha becomes the mask</td>
              <td>Hair, fur, glass, green screen, busy backgrounds. 4–6 s per image</td></tr>
          <tr><td><b>Cut Out (Local)</b></td>
              <td>Flood-fills the background from several seeds per border, then inverts.
                  With an existing selection, <b>the selection is the subject</b> and only
                  its edge is refined</td>
              <td>Plain, gradient or studio backgrounds; or rough-select first and let it
                  clean the edge. Milliseconds</td></tr>
        </tbody>
      </table></div>
      <p>Both routes end in the same code: mask → shrink by <code>shrink</code> px → feather
         by <code>feather</code> → layer mask plus a <code>Cutout Mask</code> channel →
         optional background underneath.</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>Output</h3></div>
      <p><b>Transparent</b>: just the mask — export a PNG and the background is gone.
         <b>Solid colour</b>: a flat layer (white by default) is created under the photo.
         <b>Image</b>: pick a picture; it is scale-to-cover and centre-cropped under the photo.</p>
      <p>All three are non-destructive: original pixels stay, the mask stays editable, and
         deleting the background layer brings transparency back.</p>
    </div>
  </div>

  <div class="dl primary-dl">
    <div class="dl-head"><h3>Measured</h3><span class="pill">RTX 3070 Ti · 1024×1536 curls</span></div>
    <p>The same portrait through both nodes, model load included, peak VRAM sampled from
       <code>/system_stats</code>:</p>
    <div class="table-wrap"><table class="op-table">
      <thead><tr><th>Model</th><th>Time</th><th>Peak VRAM</th><th>Soft pixels</th></tr></thead>
      <tbody>
        <tr><td>RMBG-2.0 @1024</td><td>4.7 s</td><td>1.7 GB</td><td>1.09 M</td></tr>
        <tr><td><b>BiRefNet-HR-matting @2048</b></td><td>4.1 s</td><td>2.4 GB</td>
            <td><b>1.33 M</b></td></tr>
        <tr><td>BiRefNet_lite-2K @2048</td><td>21.2 s</td><td>1.6 GB</td><td>0.79 M</td></tr>
      </tbody>
    </table></div>
    <p>Zoomed 2× on the loose strands above the head: RMBG keeps them in clumps but a bit
       thick, BiRefNet-HR-matting adds a finer, more continuous layer — <b>about 20 % more
       strands</b> — while lite-2K plainly eats a patch of them and is slower. So pick
       <b>BiRefNet-HR-matting</b> when hair is the point, RMBG-2.0 for speed out of the box;
       they differ by 0.6 s and by that 424 MB first download.</p>
    <p>59.6 % of the pixels kept, the white shirt edge clean, <code>shrink=1</code> removing
       the half-pixel the model adds outward.</p>
    <p>The local route on a 400×300 “white background + red block” test image: border
       coverage 100 %, mask 255 inside the subject and 0 at all four corners, with no
       per-pixel Python loop — <code>gimp-image-select-contiguous-color</code> is C, so even
       24 MP is a matter of milliseconds.</p>
  </div>

  <div class="dl primary-dl">
    <div class="dl-head"><h3>Two nodes, sixteen models</h3>
      <span class="pill">tested one by one, Dec 2026</span></div>
    <p>ComfyUI-RMBG ships <b>two</b> cut-out nodes: the older <code>RMBG</code> (four models)
       and the later <code>BiRefNetRMBG</code> (twelve BiRefNet variants). The plug-in asks
       both and merges them into one dropdown, ready-to-use first.</p>
    <p>Their <b>interfaces differ</b>, and that matters: <code>BiRefNetRMBG</code> has
       <b>no <code>process_res</code> input</b> — the resolution is baked into the model
       config. So the plug-in resolves the node from the model name instead of handing the
       same inputs to both; sending <code>process_res</code> to the BiRefNet node gets the
       prompt rejected by input validation, with an error that hides the real cause.</p>
    <div class="table-wrap"><table class="op-table">
      <thead><tr><th>Model</th><th>First run needs</th><th>Measured</th></tr></thead>
      <tbody>
        <tr><td><b>RMBG-2.0</b></td>
            <td>Nothing — downloaded along with ComfyUI-RMBG (812 MB)</td>
            <td>4.6 s on a 768×1024 portrait, cleanest hair. The default</td></tr>
        <tr><td><b>BiRefNet-HR-matting</b></td>
            <td>424 MB once. 2048 native, fixed resolution</td>
            <td>4.1 s, 2.4 GB peak; about 22 % more loose strands than RMBG
                (1.33 M vs 1.09 M soft pixels) — <b>the best hair of the lot</b></td></tr>
        <tr><td><b>BiRefNet-HR</b></td>
            <td>424 MB once. 2048 native</td>
            <td>Same backbone without the matting head; edges a touch harder</td></tr>
        <tr><td><b>BiRefNet_lite-2K</b></td>
            <td>170 MB once. 2048 native</td>
            <td>Small backbone: 21 s on the same image, ~27 % fewer strands — slower
                <em>and</em> worse, only for tight VRAM</td></tr>
        <tr><td><b>BEN2</b></td><td>A one-time ~1.1 GB weight download</td>
            <td>Faster in batches, slightly softer edges; fine for people and products</td></tr>
        <tr><td><b>BEN</b></td><td>A one-time ~1.1 GB weight download (8 min here)</td>
            <td>Works, but nothing over BEN2 except the longer wait</td></tr>
        <tr><td><b>INSPYRENET</b></td>
            <td>The <code>transparent-background</code> Python package (plus onnxruntime),
                and it runs on CPU by default</td>
            <td>Fails without the package; slower than RMBG-2.0 even with it. Not
                recommended</td></tr>
      </tbody>
    </table></div>
    <p><b>“AI working size” does nothing for the BiRefNet batch.</b> Their resolution is
       fixed by the model (2048 for HR / HR-matting / lite-2K, 1024 for the rest) and is
       written after each name in the dropdown. The image sent to ComfyUI is still the
       original capped at 2048 on the long edge, so those three really do run at 2048 — a
       working size of 1024 does not throw detail away.</p>
    <p><b>The matting head gives 254, not 255.</b> Measured on BiRefNet-HR-matting: the
       output has <b>not a single 255</b>; the inside of the subject sits at 254.
       254/255 = 99.6 %, invisible on screen, but composited onto a dark background it
       leaks 0.4 % of the backdrop and the subject looks slightly washed. So the plug-in
       snaps everything at or above 250 to solid (<code>snap_solid</code>) before turning
       the alpha into a mask. Real flyaway strands live at 30–200 and are untouched.
       RMBG-2.0 has the same issue, just on 20 % of the pixels instead of all of them.</p>
    <p>While the weights download, the ComfyUI console only prints a few
       <code>Downloading…</code> lines and the progress bar does not move — the plug-in can
       only wait. So the timeout message reads “downloading about N MB, give it a few more
       minutes” rather than “image too large or too many steps”. If you would rather not
       wait, switch back to RMBG-2.0.</p>
    <p><b>VRAM.</b> At start-up the plug-in reads <code>/system_stats</code> once and
       remembers this GPU's memory: a model that will not fit gets “needs ~N GB VRAM”
       appended in the dropdown but is <b>not disabled</b> — dropping AI working size one
       step usually makes it run. The same number picks the default working size: 768 below
       6 GB, 1024 for 8–11 GB, 1536 from 12 GB up. Measured 1024 → 2048 barely moves
       accuracy (81 vs 83 px across the same leg), so 2048 stays a manual choice.</p>
    <p><b>2048 is cheaper than it sounds.</b> BiRefNet-HR-matting on an 8 GB 3070 Ti with a
       1024×1536 image peaked at <b>2.4 GB</b> (RMBG-2.0: 1.7 GB). It is a CNN backbone with
       attention only in the last few layers, so it does not blow up with the square of the
       resolution the way a diffusion model does. The 4 GB in the table leaves room for
       bigger images and other resident nodes.</p>
    <p>To check for yourself: <code>python tools/check_cutout_models.py</code> runs every
       model once for real and prints its time and failure reason.</p>
  </div>

  <div class="dl-grid">
    <div class="dl">
      <div class="dl-head"><h3>Turning an AI alpha into a selection</h3></div>
      <p>The alpha comes back at thumbnail size (long edge ≤ 2048). Interpolating that to
         4000×6000 in Python takes tens of seconds, so instead a temporary layer of the same
         size is created with RGB=white and A=alpha, inserted, scaled to the canvas by
         <code>gimp-layer-scale</code>, and finally <code>select-item</code>d. The scaling is
         C; Python moves <code>mw×mh×4</code> bytes once.</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>Two silent failures</h3></div>
      <p><b>A flood fill that selects nothing reports no error</b>: the selection is empty,
         inverting gives the whole image, and the result looks like “the subject became pure
         white”. So the border coverage is checked first; below 35 % it stops and says to
         raise the threshold or use the AI route.</p>
      <p><b>A background layer at the wrong index hides the photo</b>:
         <code>insert_layer</code> positions count from the top, so inserting at the photo's
         own position puts it <b>above</b>. It has to be <code>pos + 1</code>.</p>
    </div>
  </div>""")

PLUGIN_EN["select-subject"] = dict(
    lede="""Photoshop's Select Subject hands you one merged mask: three people in a group
   photo and you still cut each one out by hand. This goes one step further — after the AI
   finds the whole subject area, connected components split it into instances: one layer
   per subject, all inside one group, each with its own mask. The original is untouched.
   When two outlines overlap and the blobs will not come apart, switch to Selection mode:
   circle the person you want and only that person is cut out.""",
    body="""  <div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>One mask to N layers</h3><span class="pill">five steps</span></div>
      <div class="table-wrap"><table class="op-table">
        <thead><tr><th>Step</th><th>What happens</th><th>Why</th></tr></thead>
        <tbody>
          <tr><td><b>1 AI</b></td>
              <td>A downscaled copy goes to the local ComfyUI <code>RMBG</code> node
                  (BiRefNet / RMBG-2.0) and comes back as a soft alpha</td>
              <td>Hair and fur have no crisp boundary; only a segmentation model gets them</td></tr>
          <tr><td><b>2 Threshold</b></td>
              <td>alpha ≥ 128 counts as subject, the rest is background</td>
              <td>Same default as Photoshop; the soft edge is handled in step 5</td></tr>
          <tr><td><b>3 Erode</b></td>
              <td>A square erosion of <code>gap</code> px breaks thin links such as
                  hand-in-hand or a sleeve touching a neighbour</td>
              <td>Without it, anyone touching is a single blob and cannot be split</td></tr>
          <tr><td><b>4 Components</b></td>
              <td>8-connected labelling, then area filter, sort and cap</td>
              <td>“How many subjects” is just counting blobs on the binary mask — no second
                  model needed</td></tr>
          <tr><td><b>5 Soft edge</b></td>
              <td>A multi-source BFS from each blob assigns every pixel with alpha &gt; 0 to
                  its nearest subject</td>
              <td>The binary mask only <b>finds</b> subjects; the final mask takes the
                  original alpha, so strand transparency survives and the masks never overlap</td></tr>
        </tbody>
      </table></div>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>A single subject is not duplicated</h3></div>
      <p>One person: a group and a copy would be noise, so the mask is added to the current
         layer — exactly what Cut Out does.</p>
      <p>Two or more: a PASS_THROUGH <code>Subjects</code> group is created, copies are made
         largest-first, each gets its own mask, and the biggest sits on top. Layer names
         carry the share: <code>Subject 1 (57%)</code>. That number is the quickest sanity
         check — two people should read roughly 6:4, and 99% means nothing was split.</p>
      <p>The source layer stays untouched and visible by default. Each copy matches the
         original pixel for pixel inside its mask, so the canvas looks unchanged; tick
         “Hide the source layer” before moving a subject, otherwise the original shows
         through underneath.</p>
    </div>
  </div>

  <div class="dl primary-dl">
    <div class="dl-head"><h3>Six knobs</h3></div>
    <div class="table-wrap"><table class="op-table">
      <thead><tr><th>Parameter</th><th>Default</th><th>When to touch it</th></tr></thead>
      <tbody>
        <tr><td><b>What to extract</b></td><td>Auto</td>
            <td>Auto cannot split two overlapping people → switch to Selection and circle
                the one you want first</td></tr>
        <tr><td><b>AI working size</b></td><td>1024<br><span class="muted">1536 on a big GPU</span></td>
            <td>Raise to 1536/2048 when the subject is small in a very large photo. Do not
                expect it to fix “two people fused”: 1024 → 2048 measured 81 vs 83 px
                across a leg, so accuracy is capped by the model, not by this knob</td></tr>
        <tr><td><b>Selection margin (%)</b></td><td>0</td>
            <td>Selection mode only. Clipped hair tips or toes → 2–5; not so far that the
                box reaches the neighbour</td></tr>
        <tr><td><b>Separate touching subjects (px)</b></td><td>2</td>
            <td>Hand-in-hand still fused → 3–5; fingers or ears eaten → 0–1. If the
                erosion wipes a subject out, the code falls back to the un-eroded mask
                instead of handing you empty layers</td></tr>
        <tr><td><b>Minimum subject size (%)</b></td><td>0.3</td>
            <td>Reflections or distant passers-by become subjects → raise it; a cup or a
                phone is missed → lower it. If everything is filtered, the largest blob is
                kept as a fallback</td></tr>
        <tr><td><b>At most</b></td><td>8</td>
            <td>Big group photo and you only want the front row → lower it; the largest
                blobs win</td></tr>
        <tr><td><b>Feather</b></td><td>1.5</td>
            <td>The AI edge is already soft, 1–2 is plenty; raise it if a cut-out pasted
                onto another picture looks like paper</td></tr>
      </tbody>
    </table></div>
  </div>

  <div class="dl-grid">
    <div class="dl">
      <div class="dl-head"><h3>Two modes</h3><span class="pill">try Auto first</span></div>
      <p><b>Auto</b> (default) sends the whole image to RMBG and counts blobs. Group photos
         with space between people, several products, several pets — done in one go.</p>
      <p><b>Selection</b> cuts only the subject inside the current selection. Draw a
         rectangle (or a lasso) around the person, then run: the plugin intersects the
         selection's bounding box with the AI mask, so the edge still comes from the AI
         while the selection only answers “which one”. The result is always a
         <b>new copy</b>; the original stays put.</p>
      <p>Why the bounding box and not the selection shape: a hand-drawn ellipse narrows
         around a standing person, and intersecting with it slices toes and hair tips into
         a conspicuous arc. A rectangle only answers “where”, which is all we need. If the
         cut still clips, raise Selection margin a little.</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>Why selection is needed</h3></div>
      <p>When two outlines <b>overlap</b> on screen — one person standing slightly behind
         another — the alpha becomes a single blob, and both erosion and watershed can only
         guess a seam. On a 1536×962 four-subject test, the man and the woman merged into
         65%: <code>gap</code> up to 40 never split them, and at 52 they finally cracked but
         her legs had already been eroded away.</p>
      <p>Guessing an edge always cuts somebody's arm off and hands it to the neighbour. The
         only reliable information left is “which one did the user circle”, so that is what
         Selection mode asks for.</p>
    </div>
  </div>""",
)

PLUGIN_EN["refine"] = dict(
    lede="""The selection is there, the edge is not: alpha from an AI cut-out is
   half-transparent, a magic-wand edge looks gnawed, a feathered edge carries the old
   background colour. This dialog is the finishing pass — preview on the left, six
   sliders on the right, every change re-rendered immediately.""",
    body="""  <div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>The six sliders</h3><span class="pill">same names, same direction</span></div>
      <div class="table-wrap"><table class="op-table">
        <thead><tr><th>Slider</th><th>What it does</th><th>When to pull it</th></tr></thead>
        <tbody>
          <tr><td><b>Edge radius</b></td>
              <td>Searches ±N px along the normal for a real edge and moves the mask
                  profile onto it, up to 25. With “smart” on, it only moves for an edge
                  at least 1.35× stronger</td>
              <td>The AI edge is one or two pixels out and there is a strong edge
                  nearby (hair against background, collar against skin). A defocused
                  background or long fur that smeared out a dozen pixels needs 20+</td></tr>
          <tr><td><b>Smooth</b></td>
              <td>One box blur pass: jaggies, specks and stray dots get flattened</td>
              <td>A magic-wand / quick-select edge looks gnawed</td></tr>
          <tr><td><b>Feather</b></td>
              <td>Three box passes approximating a Gaussian</td>
              <td>Pasting onto another picture, where a hard edge reads as cut paper</td></tr>
          <tr><td><b>Contrast</b></td>
              <td>Pushes the soft part towards 0 and 255 (S-curve, up to 5× slope).
                  <b>Not for hair</b>: at 30 the slope is 2.2, so everything below
                  alpha 70 becomes 0 — and that is exactly where flyaway strands live</td>
              <td>Over-feathered, a band of fog around the subject; or alpha that is
                  simply too soft</td></tr>
          <tr><td><b>Shift edge</b></td>
              <td>Raises or lowers the midtones with a power curve: positive expands, negative
                  contracts; 0 and 255 stay put (the soft edge widens a little)</td>
              <td>The whole mask is half a pixel out (a white fringe, or eating into
                  the outline)</td></tr>
          <tr><td><b>Decontaminate</b></td>
              <td>Walks inwards along the alpha gradient and replaces half-transparent
                  colours with the solid foreground colour behind them</td>
              <td>A white fringe on a light background, a green fringe from a green
                  screen</td></tr>
        </tbody>
      </table></div>
      <p>The order is <b>snap → smooth → feather → contrast → shift</b>. Feather sits
         before contrast on purpose: contrast has to be able to harden a softened edge,
         otherwise feather always wins and that slider does nothing.</p>
      <p>Above the sliders there is a <b>preset</b> row: “Hair / fur” zeroes contrast
         and snap and leaves half a step of smooth and feather; “Hard edge (product)”
         turns on snap 4 and contrast 35. Touch a slider afterwards and it drops back to
         “Custom” instead of pretending it is still on the preset.</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>Four outputs</h3></div>
      <p><b>Layer mask</b>: attached to the current layer, non-destructive.<br>
         <b>New layer</b>: the layer is copied and the mask is baked into its alpha;
         decontaminate only applies here, because the other three do not touch
         pixels.<br>
         <b>Selection</b>: replaces the selection, nothing else changes.<br>
         <b>Channel + selection</b>: stored as a “Refined Mask” channel.</p>
      <p>That channel is the <b>brush entry point</b>: Photoshop's brush inside Select
         and Mask is replaced by painting black and white on the channel (white adds,
         black removes) and loading it back as a selection. GIMP's own brushes are
         better than a brush we would re-invent inside a plug-in.</p>
    </div>
  </div>

  <div class="dl primary-dl">
    <div class="dl-head"><h3>Five ways to look at it</h3><span class="pill">including On Layers</span></div>
    <p>Checker / white / black / red overlay, plus <b>On layers</b> — Photoshop's On
       Layers mode: the layer is cut out with the mask and composited over everything
       below it, so what you see is what Apply will produce. When a cut-out has to go
       back onto its original background, the first four only answer “is the edge
       clean”; this one answers “does it sit right”.</p>
    <p>If there is nothing below (the layer is the bottom one, every lower layer is
       hidden, or the layer sits inside a group) it falls back to the checkerboard and
       writes <code>nothing below</code> in the status line instead of painting
       black.</p>
    <p>There is no projection API to use: GIMP 3.2's Python binding has no
       <code>Image.get_projection()</code>, and the PDB has no
       <code>gimp-image-get-projection</code> either (<code>procedure_exists</code>
       returns False). So it goes the long way — <b>duplicate the image, hide this
       layer in the copy, <code>merge_visible_layers</code></b>. The copy is mandatory:
       merging eats layers, so doing it on the original would destroy the user's layer
       stack; and toggling visibility on the original would leave an undo step that
       makes the first Ctrl+Z after Apply undo “hide the layer”, not the refinement.
       The copy is expensive, so it is computed once and cached per preview size.</p>
    <p>When the layer has an offset (pasted artwork), the backdrop is cropped from the
       matching canvas position — note that <code>set_offsets()</code> moves the layer
       on the canvas without touching pixels, so only the read rectangle can be
       shifted.</p>
  </div>

  <div class="dl primary-dl">
    <div class="dl-head"><h3>Measured</h3><span class="pill">768×1024 / RMBG result</span></div>
    <p>The same pipeline wants opposite settings for the two goals, which is why the
       presets exist. On a 1024×1536 afro cut out with RMBG-2.0, counting the
       “strand mass” (alpha &lt; 128):</p>
    <div class="table-wrap"><table class="op-table">
      <thead><tr><th>Setting</th><th>Strand mass</th><th>What happens</th></tr></thead>
      <tbody>
        <tr><td>Original mask</td><td>100%</td><td>2.74% of pixels are semi-transparent strands</td></tr>
        <tr><td>Contrast 10 (factory default)</td><td><b>68%</b></td><td>a third is already gone</td></tr>
        <tr><td>Contrast 30</td><td><b>42%</b></td><td>large areas of wisp disappear</td></tr>
        <tr><td>Contrast 60</td><td><b>26%</b></td><td>only the hair mass is left</td></tr>
        <tr><td>Shift edge −20</td><td>97%</td><td>the power curve is gentle, it only dims</td></tr>
        <tr><td><b>Hair preset</b> (contrast 0 / snap 0)</td><td><b>100%</b></td><td>stairs smoothed, every strand kept</td></tr>
      </tbody>
    </table></div>
    <p>The hard-edge path is the mirror image: radius 2 / smooth 1 / feather 1 /
       contrast 35 / decontaminate 60 takes <b>1.03 s</b> at 768×1024 and drops
       half-transparent pixels from 400 k to 13 k, cleaning the pale haze off the edge
       and recolouring 23 416 edge pixels. <b>The same numbers on hair are a disaster</b>
       — 400 k down to 13 k is exactly what “the wisps are gone” looks like.</p>
    <p>On the preview side (600 px long edge) a slider drag re-renders in about
       <b>200 ms</b>.</p>
    <p>The working size defaults to 1600 px on the long edge. This chain is <b>plain
       Python</b> (box blurs run on prefix sums, no numpy): 1600×1067 takes one to two
       seconds, more takes longer. 0 means full resolution — 24 MP starts at about ten
       seconds.</p>
  </div>

  <div class="dl-grid">
    <div class="dl">
      <div class="dl-head"><h3>Where it differs from Photoshop</h3></div>
      <p><b>Has:</b> the six sliders, a live preview, five ways to look at the result
         (checker / white / black / red overlay / on layers), an “Original” toggle (the same idea as
         holding <code>\</code> in Photoshop), four outputs. <b>Has not:</b> the subtract
         brush on the canvas, and Photoshop's “rebuild the matte” edge detection.</p>
      <p>The preview is <b>cached per stage</b>: <code>refine_mask</code> is split into
         snap / smooth / feather / curve, so dragging contrast only recomputes the curve
         (0.2 ms) and dragging feather recomputes feather plus curve (167 ms at 520 px);
         only a radius change starts over. The cache key holds the upstream bytes, not
         <code>id()</code> — a recycled bytes object would otherwise hit a stale entry,
         and only for some drag orders.</p>
      <p>Edge detection here <b>slides the profile along the normal</b>: every
         half-transparent pixel looks for the strongest edge within ±radius and, if it
         is clearly stronger, the mask is resampled onto it. Same visible result —
         the smeared edge comes back — but it does not re-solve foreground colour and
         opacity the way Photoshop does.</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>Three details that bite</h3></div>
      <p><b>A channel reads back linear.</b> After saving a selection to a channel,
         <code>"Y u8"</code> gives linear luminance while selection values and layer
         alpha are sRGB-encoded (measured: write 128 into the channel, the selection
         reads 188). Skip that conversion and the whole midtone shifts down after
         refining, taking the 50 % contour with it.</p>
      <p><b>Preview and apply have to be the same code.</b> Both call the same
         <code>refine_mask</code>, only at different resolutions. Two implementations
         always drift into “looks great in the preview, different after Apply”.</p>
      <p><b>The snap has to propagate its offset along the normal to ±radius.</b>
         Moving only the half-transparent band leaves nothing to receive the shifted
         profile, and the edge collapses into a hard step.</p>
    </div>
  </div>""")

PLUGIN_EN["bg-eraser"] = dict(
    lede="""A plain background — studio white, ID photo, green screen, product shot — gone in
   one pass, subject intact. Same algorithm as Photoshop's Background Eraser, but <b>without
   the brush</b>: GIMP 3.2's Python bindings have no tool-registration API at all, so it runs
   once over the whole layer. What you get in exchange is a global decision about “which part
   counts as background” instead of a local one under the cursor.""",
    body="""  <div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>Five knobs</h3><span class="pill">sampling / tolerance / limits</span></div>
      <div class="table-wrap"><table class="op-table">
        <thead><tr><th>Parameter</th><th>Default</th><th>When to touch it</th></tr></thead>
        <tbody>
          <tr><td><b>Sample</b></td><td>Auto</td>
              <td>Background is not uniform → switch to Foreground colour and eyedropper the
                  colour you want gone</td></tr>
          <tr><td><b>Tolerance</b></td><td>22</td>
              <td>The scale is literally “per-channel difference”: 22 means anything within
                  22 levels counts as background. Raise it when leftovers stay, lower it when
                  the subject gets chewed</td></tr>
          <tr><td><b>Soft edge</b></td><td>8</td>
              <td>Width of the colour ramp above the tolerance. <b>Not a feather</b>: the
                  subject outline does not move, only how “background-like” a pixel is</td></tr>
          <tr><td><b>Only what touches the border</b></td><td>on</td>
              <td>Turn it off and every matching pixel anywhere is erased — which punches
                  holes through same-coloured spots inside the subject</td></tr>
          <tr><td><b>Protect</b></td><td>0</td>
              <td>Force-keep pixels close to the foreground colour; only needed when the
                  tolerance has to go very high</td></tr>
        </tbody>
      </table></div>
      <p>Three outputs: <b>erase the pixels</b>, <b>layer mask</b> (non-destructive), or
         <b>selection only</b> — and that selection is the <b>subject</b>, so invert it to
         get the background.</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>Why there is no brush</h3></div>
      <p>What the Photoshop brush really buys you is a local decision: sample near the
         cursor. GIMP's plug-in API has no such thing — <code>dir(Gimp)</code> has not a
         single <code>register_*</code>, and everything brush-related is property
         access like <code>context_get_brush_size</code>.</p>
      <p>Losing the brush adds something Photoshop does not have: <b>erase only what is
         connected to the canvas border</b>. That is a global test, so a white button on a
         white shirt, or a catchlight inside an eye, survives untouched as long as it does
         not touch the border. Photoshop's contiguous sampling is local, and fails there.</p>
    </div>
  </div>

  <div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>Soft edge is not feather</h3><span class="pill">the easy mix-up</span></div>
      <p>Feathering blurs the boundary in <b>pixels</b>, so the subject outline blurs with
         it and you get a grey halo. Here the ramp is in <b>colour distance</b>: the less a
         pixel looks like the background, the more opaque it stays. Where background and
         subject colours are close, the transition is natural and the subject itself never
         moves.</p>
      <p>The connected test uses the <b>tolerance plus soft edge</b> outline, not the
         tolerance alone. Using only the tolerance cuts the ramp off into a hard step and
         leaves a ring of un-erasable grey right next to the subject.</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>Measured</h3><span class="pill">1600×1067</span></div>
      <p>With numpy installed (<code>tools/install_gimp_numpy.py</code>) the whole chain
         takes <b>0.08 s</b>, about a second at 24 MP — which is why the working size
         defaults to full resolution. Without numpy the same size takes <b>0.84 s</b> in
         pure Python and the working size drops to 1600 automatically.</p>
      <p>Erasing does not multiply alpha in Python: the “erase here” area becomes a soft
         selection and <code>gimp-drawable-edit-clear</code> does the rest — it performs
         <code>alpha *= (1 - sel)</code> in C and composes correctly with any transparency
         the layer already had.</p>
    </div>
  </div>""")

PLUGIN_EN["ai-frequency"] = dict(
    lede="""The structure is exactly the same as Frequency Separation — the pixels are
   not. Both layers carry a <b>reference that was already retouched once</b>: a low-denoise
   ComfyUI pass, or a locally blurred copy. You open a file where the colour is already
   evened out and most blemishes are gone, and finish on top.""",
    body="""  <div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>What it builds</h3><span class="pill">same as the original</span></div>
      <pre><code>Frequency Separation (AI prep)   group · pass-through (masked when the source has alpha)
  ├─ 2 · High frequency (detail) grain merge + high pass
  ├─ 1 · Low frequency (tone)    normal + gaussian blur
  └─ the original layer (untouched, safe to hide)</code></pre>
      <p>The composite equals the <b>reference</b>, not the original — that is the
         pre-work. Toggle the group to compare, or hold <kbd>Shift</kbd> and click its eye.</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>Where the reference comes from</h3><span class="pill">source</span></div>
      <p><b>AI</b>: the whole layer goes through ComfyUI at <code>denoise 0.35</code>. It
         knows this is skin — blemishes, redness and blotches flatten out while features
         and edges stay. <b>Local</b>: downscale-then-upscale as a low-pass, milliseconds
         and no dependencies.</p>
      <p>If ComfyUI is not reachable the plug-in falls back to the local reference and says
         so in the message, instead of throwing a wall of errors.</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>Selections</h3></div>
      <p>With a selection active, only that area is replaced by the reference; everything
         outside stays pixel-identical to your layer. All three AI retouching plug-ins
         behave this way.</p>
    </div>
  </div>

  <div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>Finishing it</h3></div>
      <ol class="steps">
        <li><b>High layer</b>: clone or heal the blemishes that are left.</li>
        <li><b>Low layer</b>: brush a little more evenness where you want it; sample
            neighbouring colour to undo.</li>
        <li><b>Radius</b> is the cutoff: start at 4–8 px on a 1024-px image. Both layers
            share the radius — change them together or the stack no longer rebuilds the
            reference.</li>
      </ol>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>Measured</h3><span class="pill">check_retouch_ai*.py</span></div>
      <p>Structure, blend modes and filters match the original plug-in item for item. On
         the soft-blob test image the local reference leaves <b>≤ 6 levels</b> of high-pass
         residue (the original image is used as the control). When the reference equals the
         original (the mock returns it unchanged) nothing is flattened.</p>
      <p class="muted small">Arguments: <code>source</code> (ai / local),
         <code>radius</code> 0.2–100 px, <code>denoise</code> 0.05–0.9,
         <code>prompt</code>, <code>server</code> / <code>checkpoint</code> /
         <code>steps</code>, <code>group</code>.</p>
    </div>
  </div>""",
)

PLUGIN_EN["ai-dodge"] = dict(
    lede="""Still two curves, one lightening and one darkening — but <b>the masks are no
   longer black</b>. The plug-in measures how far the reference sits above or below your
   layer, turns that into mask density and paints 70% of it for you.""",
    body="""  <div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>What it builds</h3><span class="pill">pre-painted masks</span></div>
      <pre><code>Dodge &amp; Burn (AI prep)   group · pass-through
  ├─ 2 · Burn (pre-painted)  normal + darken curve + painted mask
  ├─ 1 · Dodge (pre-painted) normal + lighten curve + painted mask
  └─ the original layer (untouched)</code></pre>
      <p>Areas darker than the reference land in the dodge mask, brighter ones in the burn
         mask; flat areas and the background stay black and take no part.</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>Density is per pixel, not global</h3></div>
      <p>The curve is <code>x + d·4x(1−x)</code>: pinned at both ends, strongest in the
         middle. Lifting by 0.06 needs mask 0.5 at mid-grey and a much denser mask in the
         shadows, so the density is solved from each pixel's own value.</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>Why only 70%</h3><span class="pill">prepaint</span></div>
      <p>A full correction usually overshoots — the reference has its own error. 70% leaves
         the last part to your brush; set 100% to hand it all over, 30% for a hint, 0% for
         the original plug-in (two black masks).</p>
    </div>
  </div>

  <div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>Finishing it</h3></div>
      <ol class="steps">
        <li>Click a layer's <b>mask thumbnail</b>, pick a soft white brush at 10–20%.</li>
        <li>Paint more where it is not there yet; black takes a stroke back, or lower
            <code>prepaint</code> and run again.</li>
        <li><kbd>Alt</kbd>-click the mask thumbnail to look at the mask alone.</li>
      </ol>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>Measured</h3><span class="pill">check_retouch_ai*.py</span></div>
      <p>On the soft-blob test image the dark blob lands at ≈ <b>116</b> in the dodge mask
         and the bright one at ≈ <b>129</b> in the burn mask, with zero at the crossover;
         <code>prepaint=0</code> gives two fully black masks, exactly like the original
         plug-in, and everything outside a selection stays 0.</p>
      <p class="muted small">Arguments: <code>source</code>, <code>amount</code> 1–40%,
         <code>prepaint</code> 0–100%, <code>radius</code> (local reference),
         <code>denoise</code>, <code>prompt</code>, <code>group</code>.</p>
    </div>
  </div>""",
)

PLUGIN_EN["ai-grey"] = dict(
    lede="""That 50% grey Soft Light layer is <b>no longer flat 128</b>: the plug-in solves
   the soft-light formula backwards for the reference and writes the result into the
   layer. You open a file where one neutral-grey pass is already done.""",
    body="""  <div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>What it builds</h3><span class="pill">128 ± offset</span></div>
      <pre><code>Neutral Grey (AI prep)          group · pass-through
  └─ 1 · Neutral grey (pre-corrected)  soft light + 128±offset pixels
     └─ the original layer (untouched)</code></pre>
      <p>Every pixel is an analytic solution: <code>out = x + (2g−1)·…</code> inverted for
         g, not a guess.</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>Pixels, not a mask</h3></div>
      <p>So erasers, fills, gradients and paste all work — it takes more abuse than the
         dodge &amp; burn version. The price: overshooting can only be undone with
         <code>#808080</code>, whereas the curve version just paints its mask black.</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>How much is pre-corrected</h3><span class="pill">prepaint 70%</span></div>
      <p>70% by default: shadows land above 128 (lightened), highlights below 128
         (darkened), flat background at 128. 0% gives the original flat grey layer.</p>
    </div>
  </div>

  <div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>Finishing it</h3></div>
      <ol class="steps">
        <li>Select the grey layer, soft brush at 5–15%: white lightens, black darkens.</li>
        <li>Overshot? Set the foreground to <code>#808080</code> and paint it back — that
            means "do nothing here".</li>
        <li>Too strong overall? Hide the group, change <code>prepaint</code> and run again;
            your original layer never moved.</li>
      </ol>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>Measured</h3><span class="pill">check_retouch_ai.py</span></div>
      <p>Feeding the grey layer back through the soft-light formula reproduces the
         reference within <b>≤ 1 level</b> across six combinations of base value and delta,
         in both directions. On the blob image: <b>162</b> on the dark blob, <b>97</b> on
         the bright one, <b>128</b> on the background; <code>prepaint=0</code> is flat 128.</p>
      <p class="muted small">Arguments: <code>source</code>, <code>prepaint</code> 0–100%,
         <code>radius</code> (local reference), <code>denoise</code>, <code>prompt</code>,
         <code>group</code>.</p>
    </div>
  </div>""",
)


PLUGIN_EN["ai-inpaint"] = dict(
    lede="""Frame an area, write one line of prompt, and your own <b>ComfyUI</b>
   (Stable Diffusion) does the rest: the plug-in crops the selection plus a ring of
   context, sends it with a mask, waits for the answer and pastes it back as a new layer.
   No account, no upload — 1024×512 comes back in about 9 seconds on a local GPU.""",
    body="""  <div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>What one click does</h3><span class="pill">five steps</span></div>
      <ol class="steps">
        <li>Grow the selection by <code>grow</code> (8 px by default, hides the seam) and take
            its bounding box plus context;</li>
        <li>Align the crop to <b>8</b> — the VAE downsamples 8×, and a crop that is not a
            multiple comes back truncated and pastes out of place — then pad the aspect
            ratio to <b>≤ 2:1</b> (see “six traps” below);</li>
        <li>Read those pixels from the <b>visible composite</b> (a layer smaller than the
            canvas gives you the layer below, not black) and post them with a mask PNG;</li>
        <li>Poll <code>/history</code> until the job is done;</li>
        <li>Load the result as a new layer directly above the original, offset back to where
            it came from, masked by the feathered selection.</li>
      </ol>
      <pre><code>AI Inpaint            new layer · feathered layer mask
  └─ original layer     untouched, toggle it to compare

With keep-mask on, an "AI Mask" channel is kept as well,
so you can re-limit the area later.</code></pre>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>Keep the selection tight</h3><span class="pill">the usual trap</span></div>
      <p>Whatever the mask covers is what gets repainted — the model has no idea how big a
         pair of glasses should be on a face. Frame the whole forehead-to-cheek band and you
         get glasses covering half the head. Frame the strip where they belong, 8–16 px of
         slack on each side is plenty.</p>
      <p>The edges do not need to be precise: <code>grow</code> expands the mask and
         <code>feather</code> (4 px by default) blends the pasted result back in.</p>
    </div>
  </div>

  <div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>Three boxes</h3><span class="pill">that is the simple version</span></div>
      <p><b>Prompt — what should be there.</b> Describe the <b>result</b>, not the action:
         to remove a bottle write <code>empty wooden table, wood grain</code>, not
         <code>remove the bottle</code>. Common Chinese words are fine — the plug-in
         translates them first; SD itself only reads English, so raw Chinese is just noise
         to it.</p>
      <p><b>What to paint (preset) — a subject drop-down.</b>Cat / dog / person / flower /
         tree / coffee / food / car. Pick one and the prompt only needs the details
         (colour, pose, surroundings). <b>Removing something? Pick “Erase (keep the
         background)”.</b> It adds no words to the prompt — it tells the candidate scorer
         that this box should end up empty, so the <i>flattest</i> of the three candidates
         wins instead of the one that invented the most.</p>
      <p><b>Negative prompt — what must not appear.</b>The default already leans photo:
         <code>illustration, cartoon, flat graphic, poster, vector art, cgi</code>. This is a
         retouching plug-in, so the model is told not to drift into vector art; change the
         line if you want a stylised result.</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>Several candidates, pick one</h3><span class="pill">variations</span></div>
      <p>One run can draw 2–4 candidates (<code>variations</code>, 3 by default). They are
         scored on seam sharpness, how soft or busy the fill is, the colour step across the
         edge, changes outside the selection and structure density — then a <b>thumbnail
         picker</b> opens: side by side, numbered, scored, click to choose, and only the
         chosen one stays visible.</p>
      <p>Thumbnails are cropped to “selection + 30% margin”. A candidate layer is often
         several times taller than the selection, and scaling the whole layer down made all
         three look identical. Untick “keep the other candidates” to delete them, or leave
         them hidden on the layer stack and click an eye to swap.</p>
      <p class="muted small">Batch runs and “repeat last” never open it — a batch job waiting
         for a mouse click is a hung batch job. Turning <code>pick</code> off does the same.</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>The parameter dialog</h3></div>
      <p>GIMP 3 does not build a dialog for a plug-in — the plug-in has to. This one calls
         <code>_shared/lb_dialog.py</code> from <code>run()</code>: interactive runs get a
         dialog, cancel really cancels, and batch runs or “last values” pass straight
         through instead of silently running with defaults.</p>
      <p class="muted small">Every plug-in in this project learned it the hard way: without a
         dialog of your own, every parameter is invisible and the defaults always win.</p>
    </div>
  </div>

  <div class="dl primary-dl">
    <div class="dl-head"><h3>What the advanced version adds</h3><span class="pill">change on demand</span></div>
    <div class="table-wrap"><table class="op-table">
      <thead><tr><th>Parameter</th><th>Default</th><th>When to touch it</th></tr></thead>
      <tbody>
        <tr><td><code>server</code></td><td>empty</td>
            <td>ComfyUI is not on 127.0.0.1:8188; empty reads <code>$LB_COMFY_URL</code></td></tr>
        <tr><td><code>checkpoint</code></td><td>automatic</td>
            <td>Dropdown filled by asking ComfyUI (SD and Flux in one list); “automatic” prefers SDXL inpaint</td></tr>
        <tr><td><code>steps</code></td><td>25</td>
            <td>More for finer texture; little gain past 25–30</td></tr>
        <tr><td><code>cfg</code></td><td>7.5</td>
            <td>How literally to follow the prompt. Too high goes hard and repeats shapes</td></tr>
        <tr><td><code>seed</code></td><td>-1</td>
            <td>To reproduce a result, paste the seed from the previous run's message</td></tr>
        <tr><td><code>denoise</code></td><td>1.0</td>
            <td><b>Keep 1.0 when adding something new</b>; lower only to keep the structure</td></tr>
        <tr><td><code>grow</code></td><td>8</td>
            <td>How far to expand the selection before sending — raise it if a seam shows</td></tr>
        <tr><td><code>grow-mask-by</code></td><td>8</td>
            <td>Extra pixels the model may touch (8 px = one latent cell); more = fewer seams, more drift</td></tr>
        <tr><td><code>feather</code></td><td>4</td>
            <td>Feather radius of the layer mask used when pasting back</td></tr>
        <tr><td><code>timeout</code></td><td>600</td>
            <td>How long to wait for ComfyUI; raise it for CPU fallback on big images</td></tr>
        <tr><td><code>keep-mask</code></td><td>on</td>
            <td>Keep the “AI Mask” channel, or turn it off for a clean result</td></tr>
        <tr><td><code>scale</code></td><td>0</td>
            <td>0 = send at the model's comfy size (SD1.5 512 / SDXL 1024); 1.0 = send as is</td></tr>
        <tr><td><code>variations</code></td><td>3</td>
            <td>How many to draw at once (1–4). Also in the simple version. Picking one of
                three beats betting on one, at the price of a longer sample</td></tr>
        <tr><td><code>pick</code></td><td>on</td>
            <td>Show the picker when several are drawn. Off = silently keep the top score;
                batch runs never show it anyway</td></tr>
        <tr><td><code>variations</code></td><td>3</td>
            <td>How many to draw at once (1–4). Also in the simple version. Picking one of
                three beats betting on one, at the price of a longer sample</td></tr>
        <tr><td><code>pick</code></td><td>on</td>
            <td>Show the picker when several are drawn. Off = silently keep the top score;
                batch runs never show it anyway</td></tr>
      </tbody>
    </table></div>
  </div>

  <div class="dl primary-dl">
    <div class="dl-head"><h3>Dependencies: one command, everything</h3><span class="pill">2026-11-24</span></div>
    <p>The plug-in ships as a zip, but everything the AI features need lives on the
       ComfyUI side: models in five different folders, <code>ComfyUI-GGUF</code> for Flux,
       <code>ComfyUI-RMBG</code> plus 1.1 GB of weights for select-by-name. Telling users
       to copy files by hand is the most likely failure in this project, so there is one
       entry point that checks first and downloads only what is missing:</p>
    <pre><code>python tools/setup_comfy.py --check     # what is missing, how big, where
python tools/setup_comfy.py             # default: both inpaints + select + cutout
python tools/setup_comfy.py --tier min  # minimal: SD1.5-inpaint only (4.3 GB)
python tools/setup_comfy.py --tier full # add Flux.1 Fill (12 GB)</code></pre>
    <p>It locates ComfyUI itself (portable package, source tree, or the
       <code>py/</code> layout <code>setup_ai.py</code> creates; <code>--home</code> →
       the folder picked in the plug-in → common paths); installs node packs together with
       their pip dependencies (a pack without its dependency vanishes silently at startup,
       which is worse than not installing it); writes downloads to <code>.part</code> and
       renames only when the size matches, retrying across <code>hf-mirror</code> →
       <code>huggingface.co</code> without losing progress; checks free disk first;
       restarts only when a node or patch changed, and waits for
       <code>/system_stats</code> before reading <code>/object_info</code> back to confirm
       what the server can actually see.</p>
    <p><b>sdxl</b>: drop <code>sd_xl_base_1.0_inpainting_0.1.safetensors</code> into
       <code>models/checkpoints/</code> and you are done — it satisfies “inpaint-only”
       and “SDXL” at once, 30–40 s per image on an 8 GB card, <b>no extensions needed</b>.
       Same selection and prompt: SD1.5 returns a smeared front-facing cat, SDXL returns a
       lying cat with a contact shadow and an invisible seam.</p>
    <p><b>flux</b>: <code>flux1-fill-dev-Q4_K_S.gguf</code> (→
       <code>models/diffusion_models/</code>) plus <code>t5xxl_fp8_e4m3fn</code> and
       <code>clip_l</code> (→ <code>models/text_encoders/</code>) and <code>ae.safetensors</code>
       (→ <code>models/vae/</code>), plus <code>custom_nodes/ComfyUI-GGUF</code>.
       1–3 minutes per image on 8 GB; <b>the licence forbids commercial use</b>. It is not
       just another checkpoint: the trunk loads through <code>UnetLoaderGGUF</code>, text
       goes through T5 + CLIP-L, decoding uses a separate <code>ae</code>, and prompt
       strength is <code>FluxGuidance</code> (30) rather than <code>cfg</code> (fixed 1.0).
       So when the name ends in <code>.gguf</code> or contains flux,
       <code>inpaint()</code> swaps the whole graph. Miss one of the four files and
       <code>flux_assets()</code> tells you which one and where it belongs.</p>
    <p><b>Three tiers, measured</b> (same selection, same prompt, same floor): SD1.5
       gives a cat whose fur is a single blob and a dog with melted legs; SDXL gets the
       anatomy and the shadow right, but rendered “a small cream puppy” as <i>two</i> dogs —
       adding <code>one single</code> reined it in; Flux returns one cream puppy, four legs
       on the floor, and a cat with individual hairs and readable eyes. Cost: 74–84 s per
       image.</p>
    <p><b>Automatic</b> prefers the SDXL inpaint tier (visibly better detail than SD1.5);
       <b>Flux is never automatic</b> — it is an order of magnitude slower and would make
       the plug-in look hung.</p>
  </div>

  <div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>Six traps</h3><span class="pill">all worked around</span></div>
      <p><b>1. The mask is inverted.</b>ComfyUI's <code>LoadImage</code> derives the mask
         from alpha (<code>mask = 1 - alpha</code>), so “repaint here” has to be
         <b>transparent</b>. Send a grey image and you get an all-zero mask — the run finishes
         and not one pixel moves.</p>
      <p><b>2. Align to 8.</b>A crop whose sides are not multiples of 8 gets truncated, comes
         back smaller than requested and pastes out of place.</p>
      <p><b>3. The model has to match the conditioning node.</b>An inpaint-only
         checkpoint was trained with holes in the picture and needs
         <code>InpaintModelConditioning</code> (mask and the masked image both go into the
         conditioning); a plain checkpoint takes <code>VAEEncode</code> +
         <code>SetLatentNoiseMask</code>. Pair a plain model with
         <code>VAEEncodeForInpaint</code> at denoise 1.0 and a 260×100 patch of forehead
         comes back with stringy eyebrow hairs, a few white streaks and a straight seam —
         measured 2026-11-24. With an inpaint model and the conditioning node, the same
         patch grows the eyebrow along its original direction.</p>
      <p><b>4. Aspect ratio.</b>SD only draws well near the ratios it was trained on. A
         1024×400 (2.56:1) strip across the eyes makes SDXL fall back to flat poster art — a
         prompt of <code>sunglasses</code> came back as a green board with repeated white
         arrows. <code>plan_canvas_rect()</code> pads to ≤ 2:1 first, growing into real
         pixels where the image allows and only replicating edges at the border; that ring is
         masked out when pasting back.
      <p><b>5. Short side and context.</b> Matching only the long side to 512 turns
         1024×400 into 512×200 — far below SD 1.5's 512, and it comes back as rows of
         repeated shapes. A 32 px context is just as bad: the model cannot see what
         surrounds the hole, so it invents. Context is now 0.75× the selection's longer
         side (64 px minimum), and <code>work_size()</code> clamps both ends: the short
         side up to the family floor (SD 1.5 512 / SDXL 768), the long side down to the
         ceiling (768 / 1024). On a big photo with a small selection,
         <code>fit_context()</code> narrows the context first instead of shrinking the
         whole crop into mush.</p>
      <p><b>6. One shot per click.</b> Drawing a single candidate makes its failure
         rate your failure rate. The default is now <b>three</b> candidates per run
         (<code>RepeatLatentBatch</code>, sharing the model load), ranked on four
         signals: whether the seam is harder than its surroundings, whether the fill is
         softer or busier than the ring around it, the colour step across the edge, and
         any change outside the selection. The best one is shown; the others wait on the
         layer stack, hidden — click an eye to swap. The winner then gets two touches:
         a <b>seam colour correction</b> (low-frequency offsets only, generated detail
         untouched) and <b>grain matching</b> (adds noise on grainy photos, nothing on
         clean ones). Set <code>Variations</code> to 1 for the old one-shot behaviour.</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>Select by name</h3><span class="pill">no tracing</span></div>
      <p><b>AI Select by Name…</b> never asks you to trace anything: type
         <code>ear</code>, <code>left eye</code>, <code>the white shirt</code>. The layer
         goes to ComfyUI and runs ComfyUI-RMBG's <b>SAM2Segment</b> — GroundingDINO turns
         the words into candidate boxes, SAM2 cuts a mask from them — and the mask comes
         back as a <b>plain GIMP selection</b>. Not a pixel is touched, so AI Inpaint,
         colour work, local blur and cut-out all work on it afterwards.</p>
      <p>Measured on a 744×1120 portrait with <code>sam2.1_hiera_tiny</code>:
         <b>5.8 s</b> for the 74×102 ear, edges matching a hand-drawn selection. Larger
         tiers give cleaner edges on busy backgrounds and take longer.</p>
      <p><b>To add something next to the object, shift the selection.</b>SAM2 outlines
         the object itself, not the empty space around it: select the whole ear and ask
         for an <code>earring</code> and you get a gold ring pressed onto the ear plus a
         black hole. Set <code>Shift selection Y</code> to +58 so the selection sits below
         the lobe, and it becomes a hoop hanging from the ear. To change the object itself
         (swap a shirt, erase a print), use the box as it is.</p>
      <p>One-time setup: <code>python tools/setup_comfy_sam2.py</code> — installs
         <code>groundingdino-py</code> / <code>hydra-core</code> / <code>omegaconf</code>,
         downloads SAM2-tiny + GroundingDINO + bert-base-uncased (~1.2 GB via hf-mirror),
         and writes a <code>custom_nodes/zz_bert_shim</code> patch (transformers 5.x
         dropped <code>BertModel.invert_attention_mask</code>, which GroundingDINO calls).
         Restart ComfyUI afterwards.</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>AI Environment</h3><span class="pill">any folder</span></div>
      <p><b>AI Environment…</b> opens with the state: reachable or not, which version, how
         many checkpoints — and <b>where ComfyUI lives and which python it runs</b>. If the
         path is wrong, <b>Choose folder…</b> picks it by hand (the folder holding
         <code>main.py</code>, or the wrapper folder holding <code>ComfyUI/</code>); the
         choice is saved, so you only do it once.</p>
      <p><b>Start</b> / <b>Stop</b> manage the process the plug-in started,
         <b>One-click install…</b> sets everything up the first time (about 10 GB: embedded
         Python + torch cu128 + ComfyUI + one checkpoint), <b>Model folder</b> opens
         <code>models\\checkpoints</code>, <b>Refresh</b> re-probes and shows the log tail.</p>
      <p>“Start ComfyUI automatically when it is not running” is on by default: before an AI
         pass the plug-in probes <code>/system_stats</code>, and if nothing answers it starts
         the server <b>in the background</b> from the folder you picked (no console window,
         output to <code>comfyui.log</code>) and waits for it. Only an explicitly chosen
         folder is used — never a guess: guessing once meant launching someone else's
         ComfyUI with the wrong Python.</p>
      <p class="muted small">Config: <code>%APPDATA%\\SuperMrWang\\comfyui.json</code> on
         Windows, <code>~/.config/SuperMrWang/comfyui.json</code> elsewhere. The installer
         ships with the plug-in, in the <code>ai-setup/</code> folder of the zip.</p>
    </div>
  </div>

  <div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>Measured</h3><span class="pill">check_ai_inpaint*.py</span></div>
      <p><code>tools/check_ai_inpaint.py</code> runs <b>298 assertions</b> against a local
         mock service (no GPU needed): mask direction, 8× alignment, canvas padding, scale
         limits, checkpoint family detection, workflow nodes and wiring, Chinese-to-English
         prompt handling, candidate scoring (insert and erase rules), failure paths.</p>
      <p><code>tools/check_ai_inpaint_gimp.py</code> (107 assertions) runs the procedure inside
         real GIMP 3.2: selection → prompt → new layer, mask and channel, the candidate
         picker's cropping and selection, and a bogus checkpoint name being rejected by the
         dropdown.</p>
      <p>Speed (RTX 3070 Ti, SDXL, 25 steps, 1024×512): <b>8.7 s</b>. The same size on CPU
         fallback is <b>94 s</b> (measured at 384×256) — it works, but not for batches.</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>Requirements</h3></div>
      <p>A running ComfyUI and one checkpoint. The plug-in uses only the standard library
         over HTTP — no Python dependencies; the HTTP and PNG code lives in
         <code>plugin/_shared/ai_client.py</code>, and the regression suite swaps the real
         service for <code>tools/mock_comfy.py</code>.</p>
      <p>Chinese UI is complete for this plug-in: menus, the parameter dialog and the status
         messages are all translated in <code>po/zh_CN.po</code>.</p>
    </div>
  </div>""",
)

PLUGIN_EN["warp"] = dict(
    lede="""The pose is slightly off, the arm a bit short, the cup knocked crooked — none of
   that deserves pixel-by-pixel liquify. Drop a few pins on the layer, drag the pins and
   the picture follows: smooth in between, and byte-for-byte untouched far away.""",
    body="""  <div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>How it works</h3><span class="pill">click, drag, right-click</span></div>
      <p>Pick a layer → menu → <b>click once on the picture to place a pin</b> (holding
         the button drags it right away); <b>drag a pin</b> and the pixels follow;
         <b>right-click a pin</b> to delete it, or select it and press Delete. How far a
         pin reaches is set by <b>Falloff</b>; outside that circle the layer is left alone
         completely — not even resampled.</p>
      <p>Three solvers. <b>Rigid (MLS similarity)</b> allows only rotation and uniform
         scale, so square corners stay square — best for moving something around.
         <b>Free (MLS affine)</b> adds shear and stretch: good for lengthening, bad for
         faces. <b>ARAP</b> solves “as rigid as possible” on a mesh, so <b>a big bend does
         not squash the patch</b> — the closest to Photoshop's behaviour.</p>
      <p>ARAP needs numpy (see “GIMP's own Python and numpy”); without it the entry is not
         in the dropdown. It also ignores Falloff — the slider greys out when you pick it.</p>
      <p>Three outputs. The first is a <b>non-destructive filter</b> (the dialog's
         default): the pins and settings live on the layer's filter stack as
         <code>lb:puppet-warp</code>, so <b>not a single pixel changes</b> — you can retune
         or switch it off at any time, and running the dialog again reads the pins back
         from the filter. The other two are <b>replace this layer</b> and <b>copy to a new
         layer</b>, which bake the warp into pixels.</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>Works without a mouse, too</h3></div>
      <p>The pins are a procedure argument, <code>pins</code>, written as
         <code>sx,sy,dx,dy; sx,sy,dx,dy</code> (where a pin was placed → where it was
         dragged, in layer pixels). Semicolons and newlines both separate; two numbers
         mean “placed but not dragged”. Pressing Apply writes exactly that string back
         into the config and runs the same code, so a script can reproduce a manual warp
         step for step:</p>
      <p><code>lb-plugin-puppet-warp layer pins="100,200,140,200; 300,400,300,430"
         mode=rigid radius=30</code></p>
    </div>
  </div>

  <div class="dl primary-dl">
    <div class="dl-head"><h3>How it is computed</h3><span class="pill">MLS + ARAP</span></div>
    <p>The first two modes are <b>MLS</b> (moving least squares): each pixel gets weights
       from its distance to every pin, then a least-squares affine is solved that maps
       “where the pin was” onto “where the pin is now”. Interpolation at the pins is exact
       and the field is smooth. The third is <b>ARAP</b>: on a 48×37 mesh it minimises
       Σ｜(xᵢ-xⱼ) - Rᵢ(vᵢ-vⱼ)｜², alternating a local step (best rotation per vertex) with a
       global Laplacian solve until it converges.</p>
    <p>Five things have to be right or the picture quietly goes wrong:</p>
    <p><b>① MLS is global, so it needs a cutoff.</b> With 1/d² weights the far field is
       still a perfectly good affine — the whole image drifts slightly (measured: corners
       moved 0.7 px). Every pixel is therefore multiplied by a smoothstep window measured
       from the nearest pin; outside it the map is the identity.</p>
    <p><b>② Solve on a grid, not per pixel.</b> Solving 8 pins per pixel at 768×1024 takes
       ten-odd seconds. Solving on a grid of 140 nodes along the long edge and bilinearly
       interpolating the offsets costs 0.02 px of accuracy.</p>
    <p><b>③ A row is skipped only when its displacement is exactly zero</b> — not “under
       0.5 px”. Nodes are 7 px apart, so a 0.5 px threshold silently drops the 0.504 px
       displacements between nodes: invisible in pure Python, but it makes 20 000+ pixels
       differ from the per-pixel numpy path.</p>
    <p><b>④ ARAP pins must be hard constraints.</b> Adding them to the Laplacian with a big
       weight looks simpler, but their total force is non-zero and the nullspace of L is
       the constant vector, so the solver lifts the whole mesh into a uniform translation
       — measured: the entire picture translated to the pin offset, zero deformation.</p>
    <p><b>⑤ ARAP only measures edge lengths, so it needs a weak anchor.</b> “Rotate the
       whole mesh rigidly” is a zero-energy solution; with a single pin the picture just
       spins (measured: median displacement 44 px). A 0.06 spring pulls every vertex back
       home — it costs nothing when the vertex is already there, so it does not fight the
       deformation.</p>
  </div>

  <div class="dl-grid">
    <div class="dl">
      <div class="dl-head"><h3>Measured</h3></div>
      <p>768×1024 layer, two pins, falloff 25 %: full-resolution warp in <b>0.15 s</b>
         including buffer read and write (with numpy). The preview used to be squeezed
         into a 520 px long edge at <b>58 ms</b> a redraw (numpy resampling); it now
         <b>calls the C operator directly</b> and takes the room the screen allows: a
         1600×1200 picture previews at 1064×798 in <b>6–10 ms</b>, so dragging keeps up
         completely.</p>
      <p>On a 1600×2400 photo a local drag costs <b>0.7 s</b>; resampling everything
         (falloff 100 %) takes <b>1.2 s</b>. Pure-Python fallback: 2.4 s / 6.2 s. The ARAP
         mesh is factored once (24 ms); dragging then costs about 20 ms per frame.</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>Where it differs from Photoshop</h3></div>
      <p><b>Has:</b> draggable pins, rigid / free / ARAP modes, falloff, mesh overlay, right-click
         delete, live preview, a non-interactive pin argument. <b>Does not have:</b>
         Photoshop's depth (pins in front of / behind each other) and the Alt-drag rotation
         handle — for big rotations, rotate the layer instead.</p>
      <p>Layer groups, text and vector layers are refused with a plain sentence (they have
         no pixels of their own) instead of a GIMP-internal error.</p>
    </div>
  </div>""",
)

PLUGIN_EN["mesh-warp"] = dict(
    lede="""Puppet warp pulls the content around; this one puts a free-form surface over
   it. A Bezier grid is laid on the layer: drag a grid point to change the shape, select
   a point to reveal its handles, drag a handle and the grid line bends into a curve —
   which is how a bulge, a waist or a flipped edge becomes possible at all.""",
    body="""  <div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>Using it</h3><span class="pill">points, then handles</span></div>
      <p>Pick a layer → menu → <b>drag a grid point</b> and the picture deforms.
         <b>Hover a point and its four handle dots light up</b> — no click needed first.
         Those dots are the handles: drag one and the grid line bends. That is where
         curves come from.</p>
      <p><b>Handles too small to hit? Shift+drag the point.</b> It stays put and the two
         handles are pulled toward the drag: sideways bends the vertical lines, up-down
         bends the horizontal ones. This is the quickest way to “bend without moving”.</p>
      <p><b>Dragging stops at the edge.</b> Once the grid self-intersects the mapping is no
         longer one-to-one: first a crease appears, then the picture tears into stray
         fragments. So every drag is checked cell by cell and pulled back to the last
         position that does not fold the patch — the feel is “it hit a wall”, not “it went
         to mush”. Handles turned 90° are not folded; normal bending is never blocked.</p>
      <p><b>Right-click a point</b> to reset it; Delete does the same for the selected one,
         and the sidebar has <i>Reset selected</i> / <i>Reset all</i>. <b>Grid density</b>
         is <b>two number boxes, across × down</b>, 1 to 12 cells each and
         <b>independent of one another</b> — an 8×2 grid for a horizontal band, 2×8 for a
         tall bottle. The old single 2×2…6×6 dropdown forced square cells, which is why
         the counts could not be set separately. Photoshop's default is 3×3. When that is not
         enough, <b>Alt+click</b> to add lines of your own (below).</p>
      <p>The dashed lines are the original grid, the blue ones the deformed grid, so the
         amount of movement is obvious. Output either <b>replaces the layer</b> or
         <b>copies to a new one</b>.</p>
      <p>By default the dialog attaches a <b>non-destructive filter</b>
         (<code>lb:mesh-warp</code>): the grid lives on the filter stack, <b>no pixel is
         touched</b>, and re-running the dialog reads it back so the surface stays
         editable.</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>From a script</h3></div>
      <p>The mesh is the <code>mesh</code> argument: the cell counts first, then six (or
         seven) numbers per grid point, row by row —
         <code>x,y,ux,uy,vx,vy,auto</code>: position, the two handle vectors, and 1/0 for
         “handle derived from the neighbours” vs “dragged by hand”. Two numbers are enough
         (position only), the rest of the lattice stays identity:</p>
      <p><code>lb-plugin-mesh-warp layer mesh="3,3; 100,200; 150,180" output=replace</code></p>
      <p>The dialog writes exactly this string when you press Apply, so a script can
         replay a manual warp.</p>
    </div>
  </div>

  <div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>Adding your own split lines</h3><span class="pill">Alt + click</span></div>
      <p>When dragging points is not enough, <b>hold Alt and click on the picture</b> and a
         grid line appears right there — its direction follows whichever line is nearest
         (a vertical one means a new vertical line). The two density boxes follow along
         and show the real cell counts. Twelve lines is the cap.</p>
      <p>That is what Photoshop's Alt+drag on a grid line does: <b>local refinement</b>.
         Split column one in half and column three stays whole — the grid does not get
         denser everywhere.</p>
      <p>A grid with added lines writes two extra chunks into the <code>mesh</code>
         argument, <code>u:0,1.33,1.83,2.67,4</code> and <code>v:…</code>, holding each
         line's position in parameter space. Older strings have no such chunks and read back
         as evenly spaced.</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>What one line costs</h3></div>
      <p>The breaks are no longer even, but <b>parameter space still maps linearly to the
         original image</b> — which pixel comes from where does not change, only the
         interpolation. The new line takes its points and tangents from the existing
         surface, so the picture barely moves: at a mild deformation (±10 px) the measured
         surface deviation is <b>0.6 px</b> and the whole offset field differs by
         <b>0.4 px</b>.</p>
      <p>Under heavy deformation it becomes a <b>refit</b> (2–5 px at ±60 px). Each corner
         only stores a position and two tangents, so the twist of the four middle control
         points is estimated from the corners; after splitting, the two sides disagree.
         Photoshop stores the whole control net, so its subdivision is exact — a difference
         in representation, not a bug.</p>
    </div>
  </div>

  <div class="dl-grid">
    <div class="dl">
      <div class="dl-head"><h3>Three easy mistakes when adding a line</h3></div>
      <p><b>1. The parameter range has to follow the column count.</b> Source coordinates go
         as <code>u/cols</code>, so adding a column means scaling the whole axis by
         (cols+1)/cols — miss it and the picture shifts once.</p>
      <p><b>2. Tangents must be divided by that same factor.</b> A tangent is a derivative
         per parameter unit; shorter units mean a smaller derivative for the same pixel
         span.</p>
      <p><b>3. Handle dots scale with cell width.</b> With unequal cells a handle sits at
         "node ± tangent × cell / 3". Writing "± tangent / 3" makes handles in narrow cells
         stick out into the neighbour, and dragging is off by one notch.</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>Measured</h3></div>
      <p>Adding a line is O(nodes) — instant. The preview is rendered in C now, about
         40 ms a frame; one more line adds a few patches, not a change in feel. The
         preview size follows the screen: a 1600×1200 picture gets 1064×798, more than
         twice the old 480 px long edge, which is what makes the nodes and handles
         comfortable to hit.</p>
      <p>The regression watches one thing: the picture must not move. An identity grid with
         an added line still has to classify as identity (not one pixel resampled), the new
         line's points must land on the existing surface (measured 0.00e+00 px), and the two
         offset fields must agree within 0.5 px per node.</p>
    </div>
  </div>

  <div class="dl primary-dl">
    <div class="dl-head"><h3>How it is computed</h3><span class="pill">FFD, bicubic Bezier patches</span></div>
    <p>The textbook name is <b>FFD</b> (free-form deformation): each cell is a
       <b>bicubic Bezier patch with 16 control points</b> mapping (u,v) to image
       coordinates. The corners are the grid points, the eight edge control points are
       “point ± tangent/3” — three units of handle is exactly one control point, which is
       also why Photoshop draws the handle that far out.</p>
    <p>The warp runs backwards: for every destination pixel p, <b>Newton</b> solves
       P(u,v) = p; the source coordinate is then <b>the position of (u,v) on the original
       lattice</b>, handed to the resampler. The field is solved on a raster (140 nodes on
       the long edge) and then goes through the very same <code>warp_rgba</code> as puppet
       warp — one resampler for both tools.</p>
  </div>

  <div class="dl-grid">
    <div class="dl">
      <div class="dl-head"><h3>Three things that quietly break it</h3></div>
      <p><b>1. The source coordinate is the uv on the original lattice, not a point on the
         surface.</b> The surface only answers “which uv lands on this pixel”; the source
         image stays laid out at its own size. Get this wrong and the whole picture shifts
         once — it looks like a misalignment, not a maths bug.</p>
      <p><b>2. The four inner control points need the twist term.</b> With only “± tangent/3”
         even an identity grid comes out bent at the cell centre — the surface is no longer
         a plane. Adding (P11-P10-P01+P00)/9 makes the identity field exactly zero.</p>
      <p><b>3. The handles must be auto-limited.</b> Drag the middle point 80 px and the
         right cell keeps a 66 px tangent on a 26 px chord: the control polygon folds back,
         the cell self-intersects, the inverse has two branches and the picture tears. So
         moving a point re-derives the tangents from its neighbours and clamps them to the
         shorter adjacent chord.</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>…and two more</h3></div>
      <p><b>4. Newton needs a step limit.</b> Where the surface is squashed the local
         derivative is tiny, one step crosses a whole cell, lands where the derivative is
         large and jumps back — measured as endless oscillation on cell boundaries, ending
         12 px off. Limiting a step to 0.75 cell fixes it.</p>
      <p><b>5. Changing the grid density is a re-fit, not lossless.</b> Denser is invisible
         (3→6 cells: 1.6 px); sparser visibly changes the shape — a 2×2 grid only has one
         cell to work with. Pick the density first, then drag.</p>
      <p>Handles are <b>symmetric</b>: a point's tangent is shared by the cells on both
         sides, which keeps the surface C1 across cell borders. Sharp corners are not
         possible (Photoshop drags its handles in pairs too).</p>
    </div>
  </div>

  <div class="dl-grid">
    <div class="dl">
      <div class="dl-head"><h3>Measured</h3></div>
      <p>768×1024 layer, one point dragged plus one handle bent: <b>0.41 s</b> including
         buffer read and write. 1600×2400 end to end: <b>1.3 s</b> (field 150 ms,
         resampling 1.16 s).</p>
      <p>This warp is <b>global</b>: move one point and every pixel needs resampling, so
         the preview size decides how expensive a frame is. It used to be pinned to a
         <b>480 px long edge</b> — not because that was enough, but because the
         Python/numpy path cost <b>84–97 ms</b> a frame and anything bigger felt sticky;
         the dialog showed a postage stamp with the nodes bunched together and the
         handle dots almost impossible to hit. It now <b>calls the operator's C</b>
         through ctypes (<code>mw_render_rgba_u8</code>): <b>9 ms</b> for the same
         480×360, so <code>preview_geom</code> sizes the preview from the available
         screen area — a 1600×1200 picture gets <b>1064×798</b> at 43 ms a frame, and
         dragging still keeps up.</p>
      <p>Why that does not break “preview equals result”: both paths call the same
         <code>mw_field_for</code> + <code>mw_sample</code>, only at different sizes.
         Measured per pixel: <b>median 0, max 1 level</b> (the 16-bit rounding). If the
         .dll cannot be loaded (another machine, an older operator), it falls back to the
         numpy path and the status line switches from <code>(C)</code> to <code>(py)</code>,
         so you can always tell which one ran.</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>Where it differs from Photoshop</h3></div>
      <p><b>Has:</b> grid points with Bezier handles, independent 1–12 across/down
         density, Alt+click to add
         split lines of your own, a dashed original grid for reference, live preview and a
         scriptable mesh. <b>Does not have:</b> Photoshop's warp presets (arc / flag /
         fisheye), nor splitting / merging cells into a new topology (adding a line is a
         refit, not the exact subdivision Photoshop gets from storing the whole control
         net), nor the depth ordering that puppet warp itself lacks.</p>
      <p>Useful references: <b>Krita's Warp transform</b> uses the same kind of bicubic
         surface mesh, while <b>GIMP's own Warp Transform</b> is the push/pull brush. Both
         are worth comparing against.</p>
    </div>
  </div>""",
)

PLUGIN_EN["vanishing-point"] = dict(
    lede="""This one does not drag pixels around. It marks **a plane that has perspective**
   on the picture: drag out a quadrilateral and it stands for a rectangle in the 3D world.
   The grid is laid out at even spacing in world units, so it converges to the vanishing
   points by itself. Once the plane is marked you can use it in either direction — paste
   the whole picture into it, or rectify that patch back to a flat rectangle. You can also
   **fold the plane into steps** and have one picture run continuously up them.""",
    body="""  <div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>Using it</h3><span class="pill">drag one quadrilateral</span></div>
      <p>Pick a layer → menu → <b>drag a quadrilateral</b> on the picture. That is a plane.
         Drag its four corners until it sits on a real wall, floor or tabletop — it does not
         have to be exact, the grid shows you how far off you are.</p>
      <p>With a plane selected, every edge carries a <b>little triangle at its midpoint</b>;
         drag it to grow a neighbouring plane from that edge. Two directions:
         <b>perpendicular</b> (Photoshop's wall-next-to-wall) and <b>in the same plane</b>
         (the same wall, further along). The new plane's depth lines point at the
         perpendicular vanishing point automatically, so it joins up without hand-tuning.</p>
      <p>Two jobs on the right: <b>paste into the plane</b> lays the whole layer onto the
         quadrilateral, leaving everything outside untouched; <b>rectify</b> does the
         opposite and unfolds that patch into a flat rectangular layer — how you rescue a
         poster, street sign or business card shot at an angle.</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>From a script</h3></div>
      <p>The mesh is the <code>planes</code> argument: eight numbers per plane, four corners
         in the order top-left, top-right, bottom-right, bottom-left, planes separated by
         <code>|</code>. The <b>first</b> one is the one that acts; the rest are kept so the
         dialog can read them back next time.</p>
      <p><code>lb-plugin-vanishing-point layer|<br>
         &nbsp;&nbsp;planes="100,120,900,80,1020,700,60,780" mode=paste output=replace</code></p>
      <p>Six numbers are enough too — the fourth corner is completed as a parallelogram.
         Pressing Apply writes the plane string back into this argument, so a script can
         replay a hand-dragged plane exactly.</p>
    </div>
  </div>

  <div class="dl primary-dl">
    <div class="dl-head"><h3>How it is computed</h3><span class="pill">homography + orthocentre</span></div>
    <p>The four corners map to world (0,0)/(1,0)/(1,1)/(0,1); eight parameters, one 8×8
       linear system, and you have a <b>homography</b> H. Everything after that is H used
       forwards or backwards:</p>
    <p>· <b>Grid</b> — evenly spaced world lines s = k/N, projected one by one. So the grid
       really is evenly spaced in the world: wide near the camera, tight far away, converging
       to the vanishing points. It is not decoration.<br>
       · <b>Paste</b> — the source image's four corners map to the plane's four corners;
          every destination pixel is solved back to a source coordinate.<br>
       · <b>Rectify</b> — the reverse: each output pixel's (s,t) goes through H to find the
          source.</p>
    <p>The second wall rests on one fact of projective geometry: <b>the vanishing points of
       three mutually perpendicular directions form a triangle whose orthocentre is the
       principal point</b> (the centre of the frame). So from a plane's own two vanishing
       points the third direction follows with no camera intrinsics and no focal length —
       the only assumption is that the principal point is in the middle.</p>
  </div>

  <div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>Folding it into steps</h3><span class="pill">one picture, continuous</span></div>
      <p>Tick <b>fold into steps</b> and the plane folds along one edge into n treads and
         risers, with the picture running <b>continuously</b> up them — one copy folded over,
         not one copy per step. Choose the <b>edge</b> the fold starts from (far / near /
         right / left), the <b>count</b> (1–24), the <b>riser</b> and the <b>run</b>, both as
         fractions of the plane. Run 0 means "auto" = 1/count, which fills the plane exactly.
         A riser around half the run reads like a real staircase.</p>
      <p>From a script: <code>stairs="edge,count,riser,run,flip"</code>, for example
         <code>stairs="0,6,0.075,0,0"</code>; an empty string means no fold. Apply writes the
         string back into the argument.</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>Why it has to be real 3D</h3><span class="pill">one plane solves the camera</span></div>
      <p>The first attempt tried to be cheap: stitch a few quadrilaterals together into a
         staircase. The higher the step, the worse the drift — by step six the edge was off
         by a dozen pixels. Raising something by one side length is not "move it down a few
         pixels" in perspective; it is a step along the <b>third axis</b>.</p>
      <p>So the camera is solved instead. A plane with perspective pins the whole pinhole
         camera: principal point at the centre of the frame, square pixels, orthogonal
         vanishing points, therefore <code>f² = −(Vu−O)·(Vv−O)</code> gives the focal length
         uniquely. Then <code>b = K⁻¹·p</code> brings three corners into camera space,
         normalising them gives the rotation <code>R</code>, <code>n = r1×r2</code> is the
         normal and <code>eye = −Rᵀ·b3</code> the position. <b>The unit of z</b> is the
         geometric mean of the two side lengths — <code>b</code> already carries length,
         it is not a pure direction (getting this wrong once put the 3D projection off by
         278 px).</p>
    </div>
  </div>

  <div class="dl-grid">
    <div class="dl">
      <div class="dl-head"><h3>Three traps in the fold</h3></div>
      <p><b>1. A quad without perspective cannot yield a focal length.</b> When both pairs of
         edges are parallel (a rectangle shot head-on), it falls back to
         <code>f = 1.5 × long side</code> and the status line says approximate. The riser in
         the middle is then <b>edge-on</b> to the camera and collapses to a line — it has to
         be dropped, or you get a white seam and a singular homography that aborts.</p>
      <p><b>2. The picture comes out upside down.</b> Source row 0 lands on the <b>nearest</b>
         step (v accumulates along the stairs), so a poster has to be flipped first. Found by
         looking at the render, not by reading the code.</p>
      <p><b>3. Steps occlude themselves.</b> A standing riser hides the tread behind it, so the
         sampling test has to use "the last face that covers this pixel" — otherwise the
         regression reports a mismatch that is not there.</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>Measured</h3></div>
      <p>1600×2400 with 16 faces: <b>1.54 s</b>. Preview at a 720 px long edge, 16 faces:
         about <b>0.28 s</b> per redraw, which keeps up with dragging. All faces share one
         destination buffer (<code>arr</code> / <code>sarr</code> are built once), otherwise
         every face rebuilds 17 MB.</p>
    </div>
  </div>

  <div class="dl-grid">
    <div class="dl">
      <div class="dl-head"><h3>Three things that quietly break it</h3></div>
      <p><b>1. The homography must be solved on Hartley-normalised points.</b> Feeding raw
         pixel coordinates (thousands) into an 8×8 system puts the condition number near
         1e8, and plain Gaussian elimination only lands at 1e-3 — nudge one corner and the
         paste is misaligned. Normalising to "centroid at the origin, mean distance √2"
         brings the residual back to 1e-13.</p>
      <p><b>2. Grid lines must break where the homogeneous denominator changes sign.</b>
         Extending the world outward makes w cross zero; past that point you are looking at
         the image <i>behind the horizon</i>, and joining it to the previous points draws a
         bogus line straight across the picture — it looks like the frame has been torn.</p>
      <p><b>3. The third vanishing point is not "the intersection of the other pair of
         edges".</b> Doing that returns the same vanishing point you started with and the
         wall lands on top of itself. It has to be the orthocentre relation.</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>…and two more</h3></div>
      <p><b>4. The two far corners of a grown plane must not share one t.</b> Writing both
         as <code>p + t·(V−p)</code> makes the new plane's two edges exactly parallel and
         sends its u vanishing point out past 1e16 — perspective thrown away. The correct
         construction: q0 sits on p0's ray, and q1 comes from intersecting "on p1's ray"
         with "q0q1 passes through the shared edge's vanishing point".</p>
      <p><b>5. Paste has a hard edge; rectify has a dirty one.</b> Paste leaves the outside
         untouched, so the border is a clean cut. Rectify puts its first row exactly on the
         quadrilateral's edge, where bilinear sampling mixes in a little of the outside —
         measured at 3 levels, invisible to the eye, but the regression has to skip 6 px at
         the border or it reports a false failure.</p>
    </div>
  </div>

  <div class="dl-grid">
    <div class="dl">
      <div class="dl-head"><h3>Measured</h3></div>
      <p>768×1024 layer: paste <b>127 ms</b>, rectify <b>71 ms</b>. 1600×2400: paste
         <b>635 ms</b>, rectify <b>356 ms</b>. Slower than puppet warp because the whole
         plane is resampled — but only the plane's bounding box is touched, which halves the
         work compared with a full-frame perspective transform.</p>
      <p>The preview runs at a <b>720 px long-edge cap</b> (sized by
         <code>preview_geom</code> from the screen), about <b>80 ms</b> per redraw, which
         keeps up with the drag. The pure-Python path is roughly 4× slower (one second at
         1200×900) and only runs when numpy is missing.</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>Where it differs from Photoshop</h3></div>
      <p><b>Has:</b> quadrilateral planes, a grid that converges to the vanishing points,
         growing a neighbouring plane from an edge (perpendicular or continuing), paste into
         the plane, rectify to a new layer, folding the plane into n steps with the picture
         running continuously over them.<br>
         <b>Does not have:</b> Photoshop's most-used trick — cloning and painting <i>on</i>
         the plane with the stroke following the perspective. That needs a GIMP paint tool
         subclass and is a job of its own — same for painting on the steps. Also no 3D
         export, and planes do not snap to each other's vanishing points (you align them by
         dragging corners). The fold is <b>single-segment</b> (n steps in one direction);
         Photoshop lets you draw several segments inside one plane and turn corners, which
         is not done here.</p>
      <p>Worth comparing against: <b>Krita's perspective assistants</b> are the same idea but
         only draw guides, they do not transfer images. The textbook name for the transfer
         itself is <b>homography-based image transfer</b>.</p>
    </div>
  </div>""",
)


PLUGIN_EN["layer-style"] = dict(
    lede="""Photoshop's Layer Styles, the whole set: drop shadow, inner shadow, outer and
   inner glow, bevel and emboss, satin, colour / gradient / pattern overlay and stroke. Tick an
   effect, drag a slider, the picture follows. Nothing gets baked into pixels — you get a group of
   layers you can still select, hide and fade one by one.""",
    body="""  <div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>Ten effects, one panel</h3><span class="pill">10</span></div>
      <p><b>Drop / inner shadow</b>: colour, opacity, angle (optionally following the global
         light), distance, spread / choke, size, one of 12 preset contours, noise. <b>Outer /
         inner glow</b>: solid colour or gradient, softer or precise technique, spread, size,
         range; the inner glow can radiate from the edge or from the centre.</p>
      <p><b>Bevel and emboss</b>: outer bevel / inner bevel / emboss / pillow emboss / stroke
         emboss, smooth / chisel hard / chisel soft, depth, direction, size, soften, altitude,
         with separate highlight and shadow colours and blend modes. <b>Satin</b>: angle,
         distance, size, invert.</p>
      <p><b>Colour / gradient / pattern overlay</b>: 26 blend modes; gradients can be linear,
         radial, angled, reflected or diamond, reversed, aligned to the layer. <b>Stroke</b>:
         outside / inside / centre, width measured as an exact distance (not a blur), filled
         with a colour, a gradient or a pattern.</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>The result is real layers</h3><span class="pill">non-destructive</span></div>
      <p>Applying creates a group called <code>layer name (layer style)</code> and moves the
         original layer into the middle of it: <b>drop shadow and outer glow go underneath it</b>,
         <b>inner shadow, inner glow, stroke, the three overlays and the bevel go on top</b>. That
         is Photoshop's stacking order, so a semi-transparent layer lets its shadow show through
         and an inner shadow only presses on the inside edge — no extra masking needed.</p>
      <p>Run it again after changing a slider and the old effect layers inside the group are
         replaced; the original layer is never touched and nothing piles up. Every effect layer is
         an ordinary RGBA layer: switch it off, fade it, give it its own mask.</p>
    </div>
  </div>

  <div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>Copying a style: one string of code</h3>
        <span class="pill">copy / paste</span></div>
      <p>Photoshop does it with right-click → Copy Layer Style, then Paste Layer Style on the
         target. GIMP has no host concept of a style attached to a layer, so here it is a
         string: expand <b>Style code</b> at the bottom of the dialog and you get the current
         style as JSON (indented, pure ASCII). <b>Copy code</b> takes it away;
         <b>Paste and load</b> in the other layer's dialog reads the clipboard, or paste into
         the box yourself and press <b>Load this code</b>. Sliders, checkboxes and the preview
         all follow, and Apply then gives that same style.</p>
      <p>The string holds every parameter and no hidden state: out-of-range numbers are
         clamped to the limit, colours written 0–255 are divided by 255, unknown effect names
         are ignored with a note — so codes from an older version or another machine still
         load. It is exactly the PDB's <code>style</code> argument, so scripts replay it with
         no second format to keep in sync.</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>The style travels with the layer</h3>
        <span class="pill">stored in the XCF</span></div>
      <p>After applying, that JSON is attached to the layer and the group as a
         <b>parasite</b>: it is saved in the XCF and rolls back with undo. So opening Layer
         Style on that layer again shows <b>the values you last used</b>, not the defaults —
         without that step the copy feature would only ever copy the defaults, which is the
         same as not having it.</p>
      <p>To cover many layers with one style: copy on the source layer, then paste once per
         target. Sizes are document pixels, so pasting onto a differently sized layer keeps
         the numbers as they are — same as Photoshop.</p>
    </div>
  </div>

  <div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>Where it differs from Photoshop</h3></div>
      <p><b>There:</b> all ten effects, 26 blend modes, global light, 12 contours,
         spread / choke, knockout (none / shallow / deep), "blend if: this layer" with both
         softness handles, live preview.</p>
      <p><b>Not there:</b> texture (pattern bevels), 3D materials, a custom contour editor,
         "blend if: underlying layer", rotating the pattern (Photoshop cannot either), and
         dragging shadow handles straight on the canvas.</p>
      <p>In this version the style is not an object hanging off the layer, so changing a parameter
         means running the plug-in again (Photoshop reopens the panel at any time). The values
         themselves are remembered on the layer, so a re-run starts from what you last applied —
         and one good style can be pasted onto the rest. For "parameters editable at any time,
         pixels untouched", see the live filter below.</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>Why GIMP is handed plain "normal" layers</h3></div>
      <p>GIMP 3's default blend modes work in <b>linear light</b>: measured, 50% of 204 over 51
         gives <b>153</b>, while Photoshop blends sRGB values and gives <b>128</b>. Hang MULTIPLY
         or SCREEN straight onto an effect layer and edges and midtones come out too bright, with
         soft edges glowing.</p>
      <p>So the plug-in <b>blends first, in the colour itself</b>, and every layer is
         <code>NORMAL_LEGACY</code> (a plain sRGB over). Cross-checked against GEGL: maximum
         channel difference in solid areas <b>0.6/255</b>, mean <b>0.12/255</b> — the same
         picture. The cost is that an effect layer's colour carries a trace of what was under it,
         so dragging the layer would smear; layer styles are not meant to be dragged anyway.</p>
    </div>
  </div>

  <div class="dl-grid">
    <div class="dl">
      <div class="dl-head"><h3>Measured</h3></div>
      <p>768×1024 with six effects on: <b>1.7 s</b>, including 14 full-frame composites. The
         560-pixel preview runs a frame in <b>60–100 ms</b>, so sliders keep up. Stroke and bevel
         use an exact signed distance field rather than a blur, so the same number gives the same
         thickness on a soft edge and a hard one.</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>Scriptable</h3></div>
      <p>The whole style is one JSON string argument, <code>style</code>, and the dialog writes
         exactly what it applied, so a script can replay it. Gradients and patterns come from
         GIMP's current gradient and pattern.</p>
    </div>
  </div>

  <div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>The other way to get the same styles: a live filter</h3><span class="pill">non-destructive</span></div>
      <p>This page describes the <b>destructive</b> route: the effects are computed once and
         become layers, the original pixels are replaced, and the parameters are only remembered,
         never re-applied. The repository also ships a GEGL op,
         <code>lb:layer-style</code> (different menu:
         <code>SuperMrWang → Layer → Layer Style (live)…</code>), which attaches the same engine
         as a <b>layer filter</b>: sliders recompute live, the eye icon switches it off, the
         parameters are saved in the XCF, and the pixels are never written to.</p>
      <p>Both have their use. Want to keep tweaking, or reopen the file next month and adjust?
         Use the filter. Want ten separate effect layers you can mask, fade and paint on? Use
         this one. The filter version cannot reach GIMP's pattern library (a GEGL process cannot
         see GIMP resources), so patterns are six procedural kinds and gradients are two
         colours.</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>Why it is not one code base</h3></div>
      <p>GIMP 3's non-destructive editing <b>only understands GEGL operations</b>: the filter
         stack stores an operation name plus property values, so it has to be a C module. A
         Python plug-in can only read and write pixels; any number of groups is still a baked
         result.</p>
      <p>Both implementations share the same formulas
         (<code>plugin/_shared/layer_style.py</code> is the reference the C version was checked
         against): mean difference in solid areas <b>0.45/255</b>, p99 <b>5.0</b>.</p>
    </div>
  </div>""",
)

PLUGIN_EN["ai-expand"] = dict(
    lede="""Grow the canvas and let a local <b>ComfyUI</b> paint what is missing — Photoshop's
   Generative Expand. It runs on the very same inpaint pipeline as AI Inpaint and adds no
   new nodes; the only difference is that the mask is computed from the canvas edge instead
   of drawn by hand.""",
    body="""  <div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>Which sides, how much</h3><span class="pill">seven choices</span></div>
      <p><b>All four / left and right / top and bottom / left / right / top / bottom</b>, with a
         pixel amount per side (256 by default). Choosing “left and right” leaves the top and
         bottom at exactly 0 — the canvas never grows where you did not ask it to.</p>
      <p>The prompt describes <b>the finished picture</b>, not just the new band: “a quiet beach
         at sunset, wet sand, distant cliffs”. The model cannot see past the canvas, so this is
         the only place to say what belongs there.</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>Two masks, not one</h3></div>
      <p>The new area starts from <b>replicated edge pixels</b> — a black border makes the model
         darken the skin next to it. What the model receives is a <b>hard mask</b>: strict 0 and
         255, grown a little into the original. ComfyUI's workflow ends at decode — there is
         <b>no composite node</b> — so a half-transparent mask reads as “a faded region to
         rebuild”, the model brightens it, and that repaint lands in exactly the band where the
         feather blends. The result was a visible bright frame.</p>
      <p><b>The ±24 px ramp is only used by the layer mask</b>, so the whole chain blends once.
         After pasting, the result gets the same two clean-up passes AI Inpaint uses:
         <b>low-frequency seam compensation</b> and <b>grain matching</b>, both from
         <code>quality.py</code>.</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>The honest bit about size</h3></div>
      <p>The whole grown canvas goes into the model, and SD only draws well near the resolution
         it was trained on: 744×1120 grown to 1224×1120 is drawn at 1024 on the long side, so the
         new band comes back and gets enlarged two or three times. <b>Use Flux if you want it
         crisp</b>, or grow one side at a time, and less.</p>
      <p>Measured (RTX 3070 Ti): 1224×1120 with 240 px on each side, SDXL two candidates
         <b>35 s</b>, Flux one candidate <b>81 s</b>. The <b>brightness ridge</b> across the join
         is gone (the ramp went from 25 levels to under 3); what is left is a 48 px blend band
         where the model's continuation does not quite line up with the original — most visible
         on regular geometry such as window frames. That is the limit of the technique, not a
         colour error.</p>
    </div>
  </div>""",
)

PLUGIN_EN["ai-upscale"] = dict(
    lede="""Upscale a layer 2–4× with a real upscaler network (4x-UltraSharp and friends) —
   new <b>detail</b>, not interpolation. GIMP's own scaling only smooths, which is the gap this
   fills. The nodes ship with ComfyUI; all you need is a <b>64 MB</b> weight file.""",
    body="""  <div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>Where the factor comes from</h3><span class="pill">native 4×</span></div>
      <p>ESRGAN-class models are <b>4× networks</b>: asking for 2× means rendering 4× and scaling
         down with lanczos, which stays sharper than a direct 2× interpolation and costs the same
         time (time depends on the source size only). 3× works the same way.</p>
      <p>It only helps where the information is there and merely under-sampled; a badly defocused
         or over-compressed image will have its noise and blocking enlarged too.</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>Pixel budget first</h3></div>
      <p>4000×3000 at 4× is <b>190 megapixels</b> — GIMP cannot hold that layer. The plug-in
         computes the result size before sending anything and says “use a smaller factor, or crop
         the part you need” instead of dying halfway through.</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>Measured</h3></div>
      <p>744×1120 → 1488×2240 (2×, rendered at 4× then scaled): <b>10 s</b> on a 3070 Ti with
         4x-UltraSharp. Skin gets slightly cleaner, hair and fabric edges get visibly tighter; no
         plastic look, no white halos.</p>
      <p>Drop another weight into <code>models/upscale_models/</code> and it appears in the
         drop-down; if there is none, run <code>tools/setup_comfy.py --only upscale</code>.</p>
    </div>
  </div>""",
)

PLUGIN_EN["curves"] = dict(
    lede="""Levels gives you three points; a curve is any shape you like — which is why the curve
   is the first thing anyone reaches for. This project already had a <b>levels</b> family across
   six colour spaces and not a single <b>curve</b>: the most obvious gap in the set. GIMP ships
   <code>gegl:curves</code>, but it only offers the composite and one channel — no Lab a/b, no
   LCh chroma or hue. Eight entries here, one kernel; HSI and HSY have no babl format,
   so their operators compute straight in the RGB domain.""",
    body="""  <div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>One kernel, eight spaces</h3><span class="pill">common/curve.h</span></div>
      <p><code>lb:lab-curves</code> / <code>lch-curves</code> / <code>hsv-curves</code> /
         <code>hsb-curves</code> / <code>hsi-curves</code> / <code>hsy-curves</code> /
         <code>cmyk-curves</code> / <code>lch-pull</code> share one kernel: point parsing, monotone cubic interpolation,
         a 1024-entry LUT, sampling. Each operator only declares its babl format and the range of
         its components. HSI and HSY have no babl format at all, so those two read RGB and run
         the <code>common/color-levels.h</code> conversion per pixel before looking up the curve.</p>
      <p>Ranges follow babl's real internal units, and that cost an afternoon:
         <code>CIE LCH(ab) float</code> holds physical values (L 0–100, C 0–132, h 0–360) while
         <code>HSVA</code> and <code>CMYKA</code> are <b>0–1</b> internally. Writing to HSV as if
         it were 0–360 makes the hue shift do nothing — 18 gets read as eighteen full turns.</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>Why monotone cubic, not a spline</h3></div>
      <p>Natural splines and Catmull-Rom <b>overshoot</b> between control points: draw a
         “steep then flat” curve and the spline bulges above the flat section. On lightness that
         is a banding step; on a/b it is a ring of colour that was never in the picture.</p>
      <p>Fritsch–Carlson keeps each tangent pair inside a circle of radius 3·|secant|, so the
         interpolant cannot leave the box between neighbouring points. One group in
         <code>check_curves.py</code> is exactly that curve.</p>
    </div>
  </div>

  <div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>Hue is an offset curve, not a curve</h3><span class="pill">0.5 = no shift</span></div>
      <p>Hue is circular, and both obvious approaches fail: a diagonal curve maps 0 and 1 to
         different heights and leaves a hard seam where 0° meets 360°; forcing the ends together
         kills whole-ring rotation, which is the main thing you want from a hue curve.</p>
      <p>So the hue component of LCh and HSV / HSB / HSI / HSY uses an <b>offset curve</b>: x is the input hue,
         0.5 means no shift. <b>A flat line at another height</b> rotates the whole ring (±180°);
         <b>a bent line</b> moves only some bands. Both stay continuous by construction. The shift
         is clamped to ±0.5 — beyond that it is just turning the other way.</p>
      <p>Zero-chroma pixels are skipped: grey has no hue, and inventing an angle for it only adds
         noise.</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>What the dialog draws is what the operator computes</h3></div>
      <p>The editor is drawn in Python; every pixel is computed in the GEGL operation. So that the
         two cannot drift, <code>_shared/curve_math.py</code> mirrors
         <code>common/curve.h</code> function by function, and the regression feeds the same
         control points to both and compares them point by point (64-step grey ramp, max
         difference ≤ 2 codes).</p>
      <p>Change either side and you have to change the other, or that check goes red.</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>How the preview works</h3></div>
      <p>A GEGL filter is a <b>display layer</b>: reading a drawable gives you the pixels without
         it. So the live canvas gets its own <b>temporary layer</b>: opening the dialog inserts
         a copy above the source layer, and dragging the curve edits that one filter. Dragging is
         debounced at 45 ms, not to save CPU but to keep dozens of parameter writes per second
         from stalling the UI.</p>
      <p>Cancel or close removes the copy — the source
         pixels never change. This GIMP has no <code>remove_filter</code>, so nothing is attached
         to the source just to be taken off again; <code>remove_layer</code> on a copy is enough.
         On re-open, <code>copy()</code> brings the old filter along, and both paths look it up
         before adding, so the same curve is never applied twice.</p>
    </div>
  </div>
  <div class="dl primary-dl">
    <div class="dl-head"><h3>Tile all channels</h3><span class="pill">one checkbox</span></div>
    <p>A <b>Tile all channels</b> checkbox sits next to the Channel dropdown. Unchecked, you get
       the original single canvas, one curve at a time. Checked, every component gets its own
       small canvas side by side (three in a row, CMYK 2×2), each titled with its channel name;
       ring channels and LCh Pull add a <code>(hue shift)</code> / <code>(by hue)</code> hint.
       The relative shapes of L and a/b or C and H are visible at a glance without switching the
       dropdown.</p>
    <p>Each tile is <b>directly editable</b>: left-click empty space to add a point, drag a
       point to reshape, right-click to delete an interior point; endpoints are locked to the two
       ends and interior points are held between their neighbours — the same rules as the single
       canvas. The Channel dropdown is greyed out while tiled, and <b>Reset</b> straightens every
       channel at once. Unchecking returns to the single canvas on the channel you just edited,
       with no point lost.</p>
  </div>
  <div class="dl primary-dl">
    <div class="dl-head"><h3>A Photoshop-style gradient backdrop</h3><span class="pill">per component</span></div>
    <p>The graph background is no longer flat black: it is a gradient from the
       <b>bottom-right ((1, 0), the low end) to the top-left ((0, 1), the high end)</b>. L / V run black to
       white and K runs white to black; Lab's a runs green to magenta through grey, b runs blue to
       yellow through grey; the CMYK chromatic inks use complementary gradients like Photoshop —
       cyan↔red, magenta↔green, yellow↔blue through neutral grey (complement at the low end, ink
       at the high end) — and K stays white to black; hue components and LCh Pull lay a
       horizontal rainbow across the x axis. The gradient axis is perpendicular to the diagonal,
       so the colour stays the same along the diagonal. Whatever colour sits behind a point of
       the curve is the output it maps to — no need to read the ticks to know which way you
       pushed it.</p>
    <p>The curve line itself is coloured per component, like Photoshop: you edit a channel and
       the line takes its colour — C / M / Y in CMYK draw cyan / magenta / yellow, while K, L, V
       and hue components use neutral white; Lab's a is magenta and b is yellow; chroma in LCh /
       HSV / LCh Pull is orange-red. A dark backing stroke sits underneath the line so it stays
       legible even against its own hue; grid lines are mid-grey and the reference line has a
       dark underlay plus a light core, so both ends of the gradient stay legible. The single
       canvas and the tiled cells share the same palette.</p>
  </div>
  <div class="dl primary-dl">
    <div class="dl-head"><h3>Histogram and grid size</h3><span class="pill">read the distribution, like Photoshop</span></div>
    <p>A <b>histogram silhouette</b> of the current component sits on the backdrop: when the
       dialog opens it reads the layer through babl's target format, the same path the
       component Levels histograms use (Lab's D50 white point and CMYK separation come from
       babl); HSI and HSY have no babl format, so their histogram is computed straight from RGB
       with the <code>common/color-levels.h</code> formulas. The silhouette is mid-grey and semi-transparent, above the gradient and below
       the curve, so it stays legible on both dark and light ends. The single canvas follows
       the active channel; in tiled view each cell draws its own, and LCh Pull's three cells
       share one hue histogram.</p>
    <p>A <b>Grid</b> dropdown next to the Channel selector offers 4×4 / 8×8 / <b>10×10</b>
       (default) / 16×16 divisions, matching Photoshop's 10×10 curve grid; denser grids are
       drawn lighter so they never drown the histogram or the curve. Single canvas and tiled
       cells both follow it.</p>
  </div>
  <div class="dl primary-dl">
    <div class="dl-head"><h3>Colour picker</h3><span class="pill">add a point from the image</span></div>
    <p>Two buttons share the channel row, each with one job. <b>Preview</b> opens or closes a
       preview of the current layer; clicking any colour in it adds a control point on the
       current channel's curve at that colour's component value (its y comes from the curve
       itself, so the shape does not jump — drag the point to move just that tone). Picking the
       same colour twice does not stack points, and a nearby existing point is reused; white
       rings mark picked spots and the readout below shows the component value with a colour
       swatch. In tiled view the point goes to the active card's channel; in LCh Pull all three
       curves use hue as the x axis, so picking positions by hue.</p>
    <p><b>Pick</b> is a separate canvas-sampling switch: press it, switch to GIMP's own
       <b>Color Picker</b> (press O) and click the main canvas. The dialog watches the
       foreground colour and adds the same point whenever it changes (converted into the
       current space through babl). Sampling reads the layer's original pixels, i.e. the
       curve's input. The two buttons are independent: canvas sampling works with the preview
       closed, and the preview can be closed while Pick stays on; with both off the dialog is
       exactly as before.</p>
  </div>
  <p class="note">The result is a <b>live filter</b> on the layer: pixels stay untouched and
     re-running the dialog reads the curves back. “Bake into this layer” writes them into the
     pixels instead. Regression: <code>check_curves.py</code>, 36 checks (identity, semantics,
     no overshoot, alpha, tolerance, C–Python parity), plus
     <code>check_curves_live_sync.py</code>, 19 checks (temporary layer, sync, cleanup,
     no double application), and the tiled view of the curve dialog in
     <code>check_tile_ui.py</code> (the checkbox in all eight entries, per-tile add / drag / delete,
     resetting all channels at once). The operators also run from the command
     line: <code>gegl in.png -o out.png -- lb:lab-curves curves="L 0,0 0.5,0.7 1,1"</code>.</p>""",
)

PLUGIN_EN["stack-denoise"] = dict(
    lede="""Every other denoiser here looks for redundancy <b>inside one frame</b>:
   neighbourhood averaging, scale shrinkage, patch matching. Stack denoising changes
   the axis — it looks for redundancy <b>in time</b>. Shoot the same scene N times and
   the signal is identical in every frame while the noise is independent, so averaging
   drops the noise by √N. Four frames halve it, sixteen take it to a quarter. For
   stars, night scenes and long exposures, this is the only path to actually clean.""",
    body="""  <div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>What it produces</h3><span class="pill">one new layer</span></div>
      <pre><code>Stack Denoise (8 layers)   ← new, inserted on top
f7 · f6 · f5 · f4 …        ← your frames, untouched</code></pre>
      <p>Unlike the retouch family this does not build a layer group. The result is a
         finished image; the source frames stay so you decide whether to delete them.
         Save it or grade it from there.</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>Mean vs median</h3></div>
      <p><b>Mean</b> is Σ/N — the strongest noise reduction, but anything that moved
         becomes a translucent ghost. <b>Median</b> takes the per-pixel median, which
         erases moving people, cars and clouds outright, at roughly 0.8× the noise
         efficiency. Static scene: mean. Street with pedestrians: median.</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>Auto align</h3><span class="pill">translation only</span></div>
      <p>A hand-held burst always drifts; averaging without alignment is just mush. Turn
         this on and it estimates the shift by cross-correlating luminance projections,
         once per axis, then rolls the frame back. It fixes <b>translation only</b> —
         rotation, perspective and focus breathing still need a tripod.</p>
    </div>
  </div>

  <div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>Where √N comes from</h3></div>
      <p>N independent frames each with noise variance σ² average to variance σ²/N,
         so the standard deviation is σ/√N. Measured on eight frames with σ=10: a
         single frame reads 6.99, the stack reads 2.46, against 6.99/√8 = 2.47.</p>
      <p>The median has no such closed form, but it has something the mean cannot do:
         if a pedestrian appears in one frame out of eight, the median throws it away
         as an outlier instead of smearing it across all eight.</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>Order with the single-frame tools</h3></div>
      <p>A stack has something no single-frame algorithm can have: <b>independent
         observations</b>. So stack first, then clean up whatever grain is left with
         <code>Noise → Chroma Denoise</code> or <code>Wavelet Denoise</code>. Not the
         other way round — single-frame denoising turns noise into correlated texture
         and the stack loses its advantage.</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>Memory</h3></div>
      <p>N layers × canvas × 4 channels. Ten 24-megapixel frames is about 960 MB and
         will be felt. Stacking at working size is more practical — the noise is gone
         once you upscale, it does not come back.</p>
    </div>
  </div>

  <p class="note">Regression: <code>tools/check_stack_denoise_gimp.py</code> (22 checks in
     real GIMP: registration, refuses fewer than two layers, reduction close to 1/√N,
     median erases a moving subject, alignment halves the error, new layer on top with
     originals untouched). The four single-frame denoisers are covered by
     <code>tools/check_denoise_family.py</code>, 21 checks.</p>""",
)

PLUGIN_EN["curves-presets"] = dict(
    lede="""The curve dialog gives you any shape you want, and the price is starting from the
   diagonal every single time. But the shapes you actually use day to day are maybe twenty:
   an S-curve, a faded film look, a warm shift, a deeper sky. This plug-in writes them
   down as a table — <b>26 presets in four groups</b> — and attaches the <b>same live filter
   the dialog edits</b>, so you can still open the dialog afterwards and keep dragging.""",
    body="""  <div class="dl primary-dl">
    <div class="dl-head"><h3>26 presets, four groups</h3>
      <span class="pill">every value checked against the range</span></div>
    <p>The groups are not decorative — they follow <b>which axis moves</b>. Tone touches only
       Lab <code>L</code>. Tint moves <code>a</code> and <code>b</code>, the two
       complementary axes. Hue rotation moves LCh <code>h</code>, an offset curve. By hue is
       LCh Pull, where three curves share one hue window.</p>
    <div class="table-wrap"><table class="op-table">
      <thead><tr><th>Group</th><th>Presets</th><th>What moves</th></tr></thead>
      <tbody>
        <tr><td><b>Tone</b></td>
            <td>S-curve · Inverse S · Lift shadows · Roll off highlights · Faded film ·
                Matte · High key · Low key</td>
            <td>Only Lab <code>L</code>; hue is untouched byte for byte. The S-curve pins both
                ends and pulls the middle apart; faded film lifts pure black to 0.09 and pulls
                pure white down to 0.94</td></tr>
        <tr><td><b>Color cast</b></td>
            <td>Warm shift · Cool shift · Green shift · Magenta shift ·
                Desaturate by half</td>
            <td>A whole-axis translation along Lab <code>a</code> (green↔magenta) or
                <code>b</code> (blue↔yellow), with the slope kept above 0.94 — dropping the
                slope is desaturation, a different job. “Desaturate by half” is the one that
                deliberately pulls both ends to 0.25 / 0.75</td></tr>
        <tr><td><b>Hue</b></td>
            <td>+15° · −15° · Complementary (180°) · Shift greens · Shift blues · Shift reds</td>
            <td>LCh <code>h</code>. The three “shift” entries are local windows: greens at 130°
                move −21°, blues at 255° move +16° toward cyan, reds at 30° move +13° toward
                orange, and outside the window the curve returns to neutral</td></tr>
        <tr><td><b>By hue</b></td>
            <td>Deeper sky · Bluer sky · Brighter skin · Rosier skin · Greener foliage ·
                Autumn foliage · Desaturate magenta</td>
            <td>LCh Pull: one Gaussian hue window drives L, C and h together. Deeper sky drops
                250° by 8 lightness and adds 15 % chroma; autumn foliage turns 110° by −45°</td></tr>
      </tbody>
    </table></div>
    <p><b>Why there is no “teal &amp; orange”.</b> That look splits tone <b>by lightness</b> —
       cool shadows, warm highlights. Lab <code>a</code>/<code>b</code> curves look up
       <b>their own value</b>, not lightness, so this family cannot do it. The first draft did
       ship a preset called teal &amp; orange using <code>a 0,0.487 0.5,0.5 1,0.512</code>,
       meaning “greens in the shadows, magenta in the highlights”; what it actually did was
       squeeze the whole a axis into the narrow 0.487–0.512 band, driving every pixel's a to
       zero — <b>the picture turned black and white</b>. For teal &amp; orange use
       <code>Color → Grade → Split toning</code>, which splits by lightness.</p>
    <p>A wrong digit in a curve string does not raise an error — it quietly draws a different
       curve. On the Lab <code>b</code> axis, +10 units is <code>0.5 + 10/255 ≈ 0.539</code>;
       write <code>1.039</code> and it clamps to 1.0, turning every highlight pure yellow while
       the dialog just looks “a bit high”. So the regression checks every preset for lost
       control points, strictly increasing x, y inside 0–1, and no sampling beyond the
       neighbouring control points.</p>
  </div>

  <div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>A live filter, not a bake</h3><span class="pill">same one as the dialog</span></div>
      <p>One click adds an <code>lb:lab-curves</code> filter to the layer: pixels stay untouched,
         <code>Ctrl+Z</code> undoes it, and <b>re-opening the curve dialog reads it back</b> so
         you can keep dragging.</p>
      <p>That part is not a nicety, it is load-bearing. If a preset wrote to a different filter
         than the dialog looks for, clicking a preset and then opening the dialog would show a
         blank diagonal, and the first drag would silently overwrite the preset — with both
         curves stacked on the same layer fighting each other. So find / read / write lives in
         <code>_shared/curve_apply.py</code> and both front ends import it.</p>
      <p><b>Same space replaces, different space stacks.</b> S-curve then Inverse S leaves one
         <code>lb:lab-curves</code> with the newer parameters (edited in place — appending a
         second one raises nothing, it just computes both). S-curve then Hue +15° gives two
         filters that can be switched off independently.</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>Which curves are the “special” ones</h3></div>
      <p>The family has <b>16 channels</b>: Lab <code>L a b</code>, LCh <code>L C h</code>,
         HSV <code>H S V</code>, CMYK <code>C M Y K</code>, LCh Pull <code>L C h</code>.
         Only <b>five</b> of them have an x axis that is <b>not their own value</b>:</p>
      <ul class="deps">
        <li><b>LCh <code>h</code></b> — x is hue, y is an offset, 0.5 means “do not turn”</li>
        <li><b>HSV <code>H</code></b> — the same thing in HSV</li>
        <li><b>the three LCh Pull curves</b> — x is hue for all three; y is a lightness
            offset, a chroma multiplier and a hue rotation, driven by one window</li>
      </ul>
      <p>The other 11 are ordinary “look up my own value” curves. <b>13 presets</b> use the five
         special ones (6 hue rotations + 7 by-hue), the other 13 use ordinary curves.</p>
    </div>
  </div>

  <div class="dl primary-dl">
    <div class="dl-head"><h3>A curve-kernel bug found on the way</h3>
      <span class="pill">Fritsch–Carlson missing a sign clamp</span></div>
    <p>While writing “Desaturate magenta”, the regression reported a 0.0035 dip: the curve fell
       to <code>0.0977</code> at 311°, below both neighbouring control points
       (<code>0.1012</code> / <code>0.1227</code>). The tangent limiter was missing a step.</p>
    <p>The Fritsch–Carlson circle test is <code>α² + β² ≤ 9</code>, which compares
       <b>squares</b> and therefore loses the sign. When a tangent points against its secant —
       exactly the shape of a local window, i.e. every by-hue preset — the sum of squares can be
       far below 9 while the interpolant dips past the control points and comes back. The
       original derivation assumes α, β ≥ 0, so the sign has to be clamped first.</p>
    <p>This affects every local-window curve, not just the presets: hand-draw a hue curve with a
       dip in the middle and the bottom of the dip goes below its control points too. Fixed in
       both <code>common/curve.h</code> and <code>curve_math.py</code>; the C/Python parity test
       still matches point for point (≤2 codes).</p>
  </div>
  <p class="note">The result is a <b>live filter</b> on the layer: pixels untouched, the curve
     dialog reads the preset back. Want it in pixels, pick “Bake into this layer” in the dialog
     — it reads exactly the curve the preset wrote; the menu itself never bakes.
     Regression: <code>check_curves_presets.py</code>, 352 checks (table, control
     points, no overshoot, each preset's direction, glue) and
     <code>check_curves_presets_gimp.py</code>, 28 checks (real GIMP: landing spot, same-space
     replace, cross-space stack, lchpull limits, shared filter with the dialog, no bake).</p>""",
)

PLUGIN_EN["export-lut"] = dict(
    lede="""<code>lb:color-lookup</code> reads a .cube; this one does the opposite. Whatever
   non-destructive filter stack the layer is carrying gets baked into a single
   <code>.cube</code>, so the grade can leave the project — to video, to another image, to
   another piece of software, even to a phone app.""",
    body="""  <div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>Three clicks</h3><span class="pill">17³ / 33³ / 65³</span></div>
      <p>Grade the layer with non-destructive filters first (operators from the
         <b>Colors</b> / <b>Filters</b> menus attach themselves as filters), then pick
         <b>SuperMrWang → Export → 3D LUT…</b>. The dialog asks for two things —
         <b>size</b> and <b>output path</b> — and lists the operators it found in the stack
         so you can confirm before writing.</p>
      <p>Bigger is more accurate and bigger on disk: 17³ is 4,913 entries, fine for a
         preview; 33³ is 35,937, about a megabyte, and enough almost everywhere; 65³ is
         274,625, roughly 8 MB, for grades that fold hard near black. All three are exact
         cubes — an integer grid per axis, not an arbitrary sample.</p>
      <p><b>A layer with no filters is refused</b>, with a message telling you to attach one
         first: an empty stack bakes an identity LUT, which is pointless.</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>What it actually bakes</h3><span class="pill">the whole stack</span></div>
      <p>Duplicate the image → keep only the target layer → lay an <b>identity image</b> on it
         → <code>merge</code> every filter from the bottom of the stack to the top → read the
         pixels back. So curves plus levels plus a hue shift — four or five layers of
         adjustment — still come out as <b>one</b> LUT. Not one pixel of the original is
         touched.</p>
      <p>The identity image uses the layout both public implementations agree on: width
         <code>size²</code>, height <code>size</code>, and pixel
         <code>(x = g·size + r, y = b)</code> holding <code>(r,g,b)/(size−1)</code>, red
         varying fastest. The references are RawTherapee's <code>CubeLUT</code> (PR #7676,
         HALD / .cube export) and OpenColorIO's
         <code>FileFormatIridasCube::bake()</code> — <code>LUT_3D_SIZE</code> header, six
         decimals, R fastest and B slowest, all in their format.</p>
    </div>
  </div>

  <div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>Two traps, both in the regression</h3><span class="pill">0.8 of a level</span></div>
      <p><b>① Merging in the wrong order.</b> <code>get_filters()</code> hands you the
         <b>top</b> of the stack first, while GIMP evaluates the <b>bottom</b> first. Merging
         in list order runs the whole chain backwards — measured at <b>0.8 of a level</b>.
         Subtle, but it is still not the picture you saw on screen. It needs
         <code>reversed()</code>.</p>
      <p><b>② Changing precision halfway.</b> To dodge 8-bit quantisation the copy was once
         converted to float before baking — which changes what the pipeline means: 8-bit
         clamps at every step to 0…1, float does not, so a negative a/b carries into the next
         filter. Still 0.8 apart. <b>Bake at the layer's own precision.</b></p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>Exact, or only approximate</h3></div>
      <p>A LUT is a pixel-in / pixel-out table, so <b>per-pixel operators</b> survive intact:
         curves, levels, hue / saturation, colour balance, channel mixer, exposure, white
         balance — the baked table matches the live stack grid point for grid point.</p>
      <p><b>Neighbourhood operators</b> (Gaussian blur, denoise, unsharp mask, displace,
         puppet / mesh warp, layer styles, max / min) and <b>multi-input operators</b> cannot
         be represented: a LUT looks up one pixel and has no geometry or neighbourhood in the
         table. The dialog labels these <b>“approximate”</b> and names them, rather than
         swallowing the discrepancy.</p>
      <p>If the layer carries a mask, the mask is <b>dropped</b> on the copy first: a mask
         makes the filter apply to only some pixels, so the same input has two outputs —
         not a function, and not something a LUT can hold.</p>
    </div>
  </div>

  <div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>Checking the result</h3><span class="pill">load it back</span></div>
      <p>The direct test: hand the <code>.cube</code> to <code>lb:color-lookup</code>, put it
         on the same image and compare pixel by pixel. With 33³ and trilinear lookup the
         worst <b>between-grid</b> error measures <b>0.040</b> (near a hard fold in the
         shadows) while the <b>grid points themselves</b> land within <b>1.5 codes</b>. The
         sharper the curve bends in the dark end, the more that gap between neighbouring
         entries shows — which is the reason to go up a size.</p>
      <p>Regression <code>check_export_lut_gimp.py</code>, 33 checks: identity-image layout
         (red fastest), an identity stack must bake an identity table, per-filter grid
         reconciliation, three filters in series versus running the stack directly, .cube
         text format (header / row count / decimals / order), the empty-stack error, the
         original image byte-for-byte unchanged, and 8-bit and float each reconciled
         separately.</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>Not scriptable as a procedure</h3></div>
      <p>This command <b>needs the dialog</b>: size and path both have to be chosen, and there
         are no procedure arguments for them. To bake in bulk (one LUT applied to a folder),
         call <code>lut_bake.bake()</code> and <code>write_cube()</code> from Python-Fu in a
         loop — neither has anything to do with the dialog.</p>
      <p class="muted small">Dependencies: GIMP's own layer-filter API only. No operator
         modules from this project are needed — installing the plug-in is enough.</p>
    </div>
  </div>""",
)

PLUGIN_EN["lens-correction"] = dict(
    lede="""The three Lens Correction controls people actually turn: <b>barrel /
   pincushion distortion</b>, <b>vignetting</b> and <b>lateral chromatic
   aberration</b>. Done separately that is three resamples and three rounds of
   softness; here it is one operator, one sample, live on the filter stack with
   the original pixels untouched.""",
    body="""  <div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>Three tabs, one picture</h3><span class="pill">drag and watch</span></div>
      <p>The dialog puts three tabs on the left and a live preview on the right:
         <b>every slider moves the picture immediately</b>, and because all three
         share a single resample, what you see is the combined result — not three
         filters previewed in isolation.</p>
      <p><b>Distortion</b>: two coefficients, k1 and k2, plus auto scale and an
         extra scale.<br><b>Vignette</b>: amount, midpoint, feather.<br>
         <b>Chromatic aberration</b>: separate radial shifts for red and blue,
         in pixels.</p>
      <p>Two dropdowns at the bottom are global: <b>resampling</b> (Nohalo by
         default, no ringing) and <b>out of bounds</b> (clamp by default). Output
         goes three ways: live filter (default), bake into this layer, duplicate
         to a new layer.</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>How the radius is measured</h3><span class="pill">corners = 1</span></div>
      <p>Every radius is normalised to the <b>half diagonal</b>, so the four
         corners land exactly at <code>r = 1</code>. Normalising to the short edge
         would make one k1 pair produce different corner shapes on 4:3 and 3:2 —
         and the corners are where distortion shows most, so that is the one
         place the numbers must be portable between images.</p>
      <p>The vignette is computed from the <b>output</b> radius, not the distorted
         source radius: it describes illumination falloff on the sensor and has
         nothing to do with the geometry. Correct the distortion first and the
         vignette stays where it was.</p>
    </div>
  </div>

  <div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>Which way to drag k1</h3><span class="pill">positive shrinks</span></div>
      <p><code>s(r) = 1 + k1·r² + k2·r⁴</code>, and the source coordinate is
         <code>c + (p−c)·s(r)</code>. <b>Positive k1</b> samples from further out
         and shrinks the picture — that is <b>removing barrel distortion</b>, which
         straightens the bowed lines of a wide lens. <b>Negative k1</b> inflates
         it: barrel / fisheye character.</p>
      <p><b>k2</b> is the r⁴ term and only bites near the corners: it finishes
         what k1 leaves behind, typically 0.01–0.05. Both sliders stop at ±0.5
         because beyond that <code>r → s(r)</code> stops being monotonic — one
         slice of the picture gets sampled twice and the border mirrors. That is
         not a stronger effect, it is a broken image.</p>
      <p><b>Auto scale</b> is on by default: <code>zoom = 1/(1 + k1 + k2)</code>
         pulls the corners back into the frame so there are no transparent
         notches. Turn it off to see them — which is exactly why it is on.</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>Vignette: avoid the hard ring</h3></div>
      <p>The gain is <code>1 + amount/100 · smoothstep(mid, mid+feather, r)</code>:
         negative darkens, positive lightens, −100 is a black corner. Defaults are
         midpoint 0.55 and feather 0.45.</p>
      <p><b>A feather that is too small leaves a visible concentric ring</b> — the
         easiest way to make a vignette look cheap, and the reason this uses
         smoothstep rather than a linear ramp. For something more natural, push
         the midpoint past 0.7 and the feather to 0.5, so the effect lives in the
         last 30% of the frame.</p>
      <p>Lightening is useful too: open a fast lens wide and the corners fall off;
         a positive amount puts the brightness back more accurately than painting
         a radial gradient by hand.</p>
    </div>
  </div>

  <div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>CA: green stays put</h3><span class="pill">pixels at the corners</span></div>
      <p>Red and blue are each scaled along the radius:
         <code>r·(1 + ca/halfdiag·r²)</code>. The shift is given <b>in pixels at
         the corners</b> — <code>ca-red = 2</code> moves red 2 px outward at the
         corners while the centre barely moves. On a 24 MP frame the usual amount
         is ±1–3 px.</p>
      <p><b>Green is not involved.</b> Lateral CA means the three colours image at
         slightly different scales; green sits in the middle and is the focus
         reference, so shifting it would drag the whole picture outward and only
         make it softer. Red and blue normally take opposite signs — that mismatch
         is what a purple fringe is.</p>
      <p>The preview runs on a 560 px copy, where a pixel-denominated shift would
         shrink to nothing — so it is scaled back by original width / preview
         width, or you would never see the fringe you are fixing.</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>Measured</h3><span class="pill">1600×2400</span></div>
      <p>Vignette only <b>0.05 s</b>, everything default <b>0.09 s</b> (both take
         the copy fast path and never sample); distortion alone <b>1.10 s</b>,
         distortion + CA <b>2.69 s</b>, with bilinear instead <b>0.92 s</b>. On
         768×1024: 0.05 / 0.07 / 0.22 / 0.56 s.</p>
      <p>CA triples the sampler cost (1 sample becomes 3) — leave it at zero when
         you do not need it. The preview costs about 30 ms per update at 560 px,
         so dragging stays responsive.</p>
      <p class="muted small">Regression <code>check_lens_correction_gimp.py</code>,
         28 checks: identity is byte-for-byte, sample radius in both k1
         directions, auto scale keeping the corners opaque, two edge policies,
         three vignette points, CA moving only red and blue, extreme parameters
         not exploding.</p>
    </div>
  </div>

  <div class="dl primary-dl">
    <div class="dl-head"><h3>Scripting</h3><span class="pill">settings is one JSON string</span></div>
    <p>The dialog writes exactly one JSON string, keyed by the operator's own
       property names (hyphenated form):</p>
    <p><code>lb-plugin-lens-correction 图层 settings="{\\"k1\\": 0.08, \\"vignette\\": -28,
       \\"ca-red\\": 1.2, \\"ca-blue\\": -1.2}" output=replace</code></p>
    <p><code>output</code> takes <code>filter</code> (parameters only, re-editable),
       <code>replace</code> (bake into this layer) or <code>new</code> (duplicate
       then bake). Missing keys fall back to defaults and unknown keys are
       ignored, so one string survives across versions.</p>
    <p><b>Not implemented:</b> lens profile lookup (.lcp / lensfun from EXIF),
       geometric correction (perspective / rotate), and the "Auto" button that
       estimates k1 from edge detection. None of those are resampling problems —
       they are about where the numbers come from.</p>
  </div>""",
)

PLUGIN_EN["clarity-dehaze"] = dict(
    lede="""The two sliders most people touch first in Camera Raw: <b>Clarity</b>
   — mid-frequency local contrast, not sharpening — and <b>Dehaze</b>, which
   inverts atmospheric scattering with the dark channel prior. Both live in one
   operator: haze first, then clarity, in a single pass.""",
    body="""  <div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>Clarity is not sharpening</h3><span class="pill">mid frequency</span></div>
      <p>Unsharp mask works on <b>high</b> frequency — pixel-scale edges — so the
         picture gets crisper and the noise gets crisper with it. Clarity works on
         <b>mid</b> frequency: the tens-of-pixels scale where foliage layers,
         cloud volume and skin structure live. It opens up a flat photograph
         without amplifying grain.</p>
      <p>Mechanically: subtract a large-radius low pass from luma to get a mid
         band <code>d = Y − low</code>, then add it back as a ratio:
         <code>gain = 1 + amount · w · d′ / max(low, 0.08)</code>.</p>
      <p>Two details are what make it feel like Photoshop rather than USM.
         <b>①</b> The gain is <b>relative</b> (divided by low), so shadows are not
         blown up into noise just because their local average is small, and
         highlights do not clip the moment you push the slider.
         <b>②</b> The mid band goes through <code>h·tanh(d/h)</code> first:
         wherever the amplitude is far above h — the overshoot on either side of a
         hard edge — it is squeezed to ±h, so edges grow no bright or dark halo,
         while texture within h passes through almost untouched. That h is the
         <b>edge protection</b> slider.</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>Midtone weighting</h3><span class="pill">both ends protected</span></div>
      <p>The gain is also multiplied by <code>w = 1 − |2Y − 1|²</code>: full weight
         in the midtones, tapering to nothing at pure black and pure white. That is
         not caution, it is necessary — shadows have no room to give, so pushing
         them is just noise, and highlights just go dead white.</p>
      <p>The default radius of 40 px is where "mid" ends: smaller slides toward
         sharpening (texture turns brittle), larger slides toward global contrast
         (that is a curve, not clarity). On a 1920-wide photo, 40 px is about 2%
         of the frame width.</p>
      <p>Negative amounts are a useful "de-clarity": mid frequencies soften while
         detail survives — far more presentable than a Gaussian blur, and the usual
         choice for skin.</p>
    </div>
  </div>

  <div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>Dehaze: fog is an equation</h3><span class="pill">I = J·t + A(1−t)</span></div>
      <p>Distant hills look grey because air mixes atmospheric light <code>A</code>
         into the scene <code>J</code> in proportion to distance, with transmission
         <code>t</code> falling off further away. He, Sun &amp; Tang (2009) give a
         cheap inversion via the dark channel prior:</p>
      <p><b>①</b> dark channel <code>dark(p) = min over window(min(R,G,B))</code>;
         <b>②</b> airlight <code>A</code> is the mean of the original pixels at the
         brightest 0.1% of the dark channel; <b>③</b>
         <code>t = 1 − ω·dark/lum(A)</code>, clamped to <code>[0.12, 1]</code>;
         <b>④</b> <code>J = (I − A)/t + A</code>.</p>
      <p><code>ω</code> is the <b>haze kept</b> slider, 0.95 by default: a full
         solve (1.0) looks fake, and a little atmosphere left in reads as a
         photograph. The window defaults to 15 px and must be <b>larger than the
         brightest object inside the haze</b>, otherwise the transmission map
         follows object outlines instead of depth — those results look like grey
         patches pasted over the picture.</p>
      <p>The 0.12 floor on <code>t</code> is a hard constraint: below it the 1/t
         amplification multiplies noise tenfold and the shadows turn into coloured
         blotches.</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>When it does not work</h3></div>
      <p><b>The prior assumes every hazy-free scene has one very dark channel.</b>
         A frame filled with sky, or a large white subject (snow, a white wall),
         breaks that assumption: <code>A</code> lands on the subject itself and the
         result is a grey sky and vignette-shaped blotches on the white wall. Keep
         the amount under 30, or use clarity alone.</p>
      <p>Coloured haze — yellow dust, cyan spray — does not fit either, since the
         prior assumes grey fog. Photoshop's Dehaze drifts the same way; it just
         compensates with an extra temperature pass.</p>
      <p>Negative amounts <b>add</b> haze, which is occasionally the point: a bit of
         aerial perspective gives the foreground depth.</p>
      <p><b>Dehaze saturation</b>: dehazing multiplies by 1/t, pulling colour toward
         the grey airlight, so 10–20 of compensation usually looks right. It scales
         chroma around luma, leaving hue alone.</p>
    </div>
  </div>

  <div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>Three traps, all in the code</h3><span class="pill">preview vs result</span></div>
      <p><b>① Radii must be scaled by the preview ratio.</b> A radius is in pixels;
         once the preview is reduced to a 560 px edge, a 40 px low pass is worth
         160 px on the original and the preview looks far softer than the result —
         the slider becomes impossible to judge. Both radii are multiplied by
         preview width / original width and floored at 2.</p>
      <p><b>② Luma has to be recomputed after dehazing.</b> Clarity works on luma,
         and dehazing has already changed RGB. Reusing the pre-dehaze luma puts the
         low pass out of step with the new pixels and leaves a halo in the shadows.
         The operator does dehaze first, then rebuilds Y for clarity — that is why.</p>
      <p><b>③ The airlight needs the whole frame.</b> So this operator marks its
         entire input as required (<code>get_required_for_output</code> returns the
         full extent); otherwise the preview and the export would use two different
         values of A and the look would jump.</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>Measured</h3><span class="pill">1600×2400</span></div>
      <p>Clarity <b>2.03 s</b>, dehaze <b>1.21 s</b>, both <b>3.59 s</b>. With both
         amounts at zero it takes a true identity path
         (<code>gegl_buffer_copy</code>) — the 0.20 s there is almost entirely the
         layer copy.</p>
      <p>Clarity costs three box passes (a Gaussian approximation, six directional
         passes); dehaze is a monotone deque for the window minimum plus a histogram
         for the airlight, both O(N), so a larger window costs nothing. A preview at
         a 560 px edge takes 60–90 ms per update, which keeps dragging responsive.</p>
      <p class="muted small">Regression <code>check_clarity_dehaze_gimp.py</code>,
         24 checks: byte-for-byte identity, flat colour untouched, wave contrast up
         and down, bounded relative overshoot at a hard edge, stronger protection
         giving less overshoot, midtone gain above shadow gain, synthetic haze
         inversion (MAE 40 → 14), uniform fog not exploding, negative amount adding
         haze, saturation compensation, extreme parameters, timing.</p>
    </div>
  </div>

  <div class="dl primary-dl">
    <div class="dl-head"><h3>Scripting</h3><span class="pill">settings is one JSON string</span></div>
    <p>Keys are the operator's own property names, hyphenated:</p>
    <p><code>lb-plugin-clarity-dehaze 图层 settings="{\\\\"clarity\\\\": 40,
       \\\\"dehaze\\\\": 35, \\\\"dehaze-saturation\\\\": 15}" output=replace</code></p>
    <p>Full set: <code>clarity</code>, <code>clarity-radius</code>,
       <code>clarity-protect</code>, <code>dehaze</code>,
       <code>dehaze-radius</code>, <code>dehaze-keep</code>,
       <code>dehaze-saturation</code>. <code>output</code> takes
       <code>filter</code> / <code>replace</code> / <code>new</code>.</p>
    <p><b>Not implemented:</b> local dehazing (depth- or luma-masked, sky only),
       multi-scale clarity (the radius is single), and a Photoshop-style "Auto".
       The first two are a matter of more parameters; the third is a matter of
       estimating them.</p>
  </div>""",
)

PLUGIN_EN["sky-replace"] = dict(
    lede="""Pick a new sky and the rest is handled: flood-fill the sky from the
   top edge, drop the new one in, match its tone, then fix the three places a
   composite gives itself away — the <b>edge halo</b>, the <b>tone</b>, and the
   <b>light on the foreground</b>. The mask is saved as a channel, so a brush
   fixes whatever the fill got wrong.""",
    body="""  <div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>Why a sky replacement looks fake</h3><span class="pill">three things, not one</span></div>
      <p><b>① Edges:</b> the pixels along a treeline are
         <code>C = α·fg + (1−α)·old sky</code>. Paste a new sky over them and the
         old sky's colour is still in there — that is the bright or grey rim.</p>
      <p><b>② Tone:</b> the new sky's brightness and contrast do not match the
         scene, so it reads as paper laid on top.</p>
      <p><b>③ Light:</b> the sky is a sunset and the foreground is still lit by
         cold noon light. Not a single pixel of the new sky touches the
         foreground — that is the most fundamental reason a composite looks
         pasted.</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>What it does about them</h3><span class="pill">one slider each</span></div>
      <p><b>Edge decontamination:</b> walk inward along the alpha gradient —
         toward the solid foreground — take the most opaque colour there as the
         real foreground colour, and blend it back by α. The ring <b>outside</b>
         the mask gets the same treatment: after a 1 px shrink, what shows
         through is exactly the anti-aliased blend pixel.</p>
      <p><b>Tone matching:</b> a gamma curve to match the mean, then pull the
         standard deviation half way toward the old sky's. Half way on purpose —
         all the way flattens the new sky's own layering.</p>
      <p><b>Foreground relight:</b> a Multiply (darken) or Screen (lighten) layer
         in the new sky's average colour, masked so it fades with distance from
         the skyline. Only the band near the horizon is affected.</p>
    </div>
  </div>

  <div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>Finding the sky</h3><span class="pill">many starts, not one threshold</span></div>
      <p>Nine seeds along the top edge, then a tolerance flood fill. There is a
         counter-intuitive trap here: <b>the tolerance has to be estimated from
         the top edge only</b>. Skies are usually a strong vertical gradient
         (deep blue to pale blue); if you estimate the tolerance from samples
         down the whole column, it climbs to a value that swallows the grass —
         measured 0.06 → 0.32 while the distance between grass and the top-edge
         blue is only 0.19, and the ground gets replaced along with the sky.</p>
      <p>So the vertical gradient is handled by <b>more starting points</b>
         instead: sample down 11 columns every 6% of the height, keep a point
         only if it is sky-like (saturated blue, or blue relative to its own
         brightness, or low-saturation and bright), and stop at the first
         non-sky sample. Each start covers its own short stretch; together they
         cover the sky.</p>
      <p>There is also a <b>leak guard</b>: 100% coverage of the top row can
         still be the result of a fill that ran all the way into the ground. If
         the bottom edge is largely selected, is not sky-like, and differs
         clearly from the top-edge colour, the fill is judged a leak — it retries
         with a tighter tolerance and, failing that, reports an error instead of
         replacing the lawn.</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>Parameters</h3><span class="pill">defaults are usable</span></div>
      <p><b>Threshold / auto:</b> auto uses the top-edge samples only (90th
         percentile, clamped to 0.06–0.32).<br>
         <b>Edge shift:</b> positive shrinks (kills the halo), negative grows
         (recovers leftovers). Default shrink 1 px.<br>
         <b>Feather:</b> 2 px.<br>
         <b>Tone / contrast match:</b> mean plus standard deviation.<br>
         <b>Decontamination:</b> 0.7 by default, 8-bit layers only — trimming a
         one-pixel rim is not worth dropping a 16-bit image to 8.<br>
         <b>Relight:</b> 0 off, auto decides direction; Multiply / Screen can be
         forced.<br>
         <b>Sky scale / shift:</b> 100% covers the canvas; larger crops in and
         makes the clouds bigger.</p>
      <p>Output: the sky layer with its mask, a relight layer when needed, and a
         <b>Sky Mask</b> channel — paint on the channel and the mask follows.</p>
    </div>
  </div>

  <div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>No AI segmentation, and why</h3><span class="pill">the cost side</span></div>
      <p>A U²-Net sky segmentation model (<code>skyseg</code>, what Photoshop's
         Sensei does) is genuinely better than a flood fill, especially on
         overcast white skies. It also needs <code>onnxruntime</code> plus tens of
         megabytes of weights; GIMP 3.2's Python cannot even import numpy without
         a manual install, shipping a model in the plug-in zip is not realistic,
         and routing through ComfyUI means asking the user to install nodes. So
         the effort here went into the <b>last two stages</b> — edges, tone,
         light — which is where the difference between "a composite" and "a
         photograph" actually lives.</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>What it cannot do</h3><span class="pill">honestly</span></div>
      <p>Water reflections (Photoshop does not do them either), telling an
         overcast white sky from haze, and the slivers of sky between leaves (a
         flood fill cannot enter them — paint them into the channel by hand).
         All three need semantics, not pixels.</p>
    </div>
  </div>""",
)

PLUGIN_EN["super-palette"] = dict(
    lede="""Photoshop's swatches panel is handy because it is always there. This one is a
   modeless window: give it a base colour, get a whole family of related ones, click a
   swatch and the foreground colour follows — keep it beside the canvas and grab colours
   without reopening a dialog.""",
    body="""  <div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>Three clicks</h3><span class="pill">no confirmation</span></div>
      <pre><code>left click        foreground (brush / fill / gradient)
right click       background (eraser, gradient end)
Shift + click     copy #RRGGBB</code></pre>
      <p>Then go straight back to the canvas — the panel is <b>modeless</b>. Choosing the
         menu entry again just raises the existing window instead of opening a second one.</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>Four families</h3><span class="pill">8 / 16 / 24 / 32</span></div>
      <p><b>Mono</b> — one hue, rows vary only in chroma: shading and base coats<br>
         <b>Analogous</b> — neighbouring hues (±16°), a ready-made harmony<br>
         <b>Complement</b> — base plus its opposite, for warm/cool contrast<br>
         <b>Triad</b> — 120° apart: main, secondary, accent</p>
      <p>Columns are the lightness ramp (light on the left), rows are the variants.
         <b>Take foreground</b> syncs the base to whatever colour you are painting with.</p>
    </div>
  </div>

  <div class="dl primary-dl">
    <div class="dl-head"><h3>Why the row reads as one colour</h3><span class="pill">relative chroma + gamut cap</span></div>
    <div class="dl-grid">
      <div class="dl">
        <div class="dl-head"><h3>Lightness in Lab</h3></div>
        <p>Adding white in RGB shifts the hue — blue turns violet, red darkens towards
           brown, and you see it the moment you paint a shadow. Lab keeps L*, C* and h
           independent, so walking L* is a true light-to-dark ramp of the same hue.</p>
      </div>
      <div class="dl">
        <div class="dl-head"><h3>Chroma capped by the gamut</h3></div>
        <p>A constant C* over the whole ramp runs into the sRGB boundary at both ends and
           gets clipped into flat white or black. For every (L*, h) the maximum usable C*
           is found by bisection, then scaled — the ends narrow naturally, the middle stays
           saturated.</p>
      </div>
      <div class="dl">
        <div class="dl-head"><h3>Chroma follows the base</h3></div>
        <p>Hue-only, full-chroma palettes turn a muted slate blue into a row of neon blues —
           you no longer recognise it as "the same colour". So the base's relative chroma
           (C* ÷ the maximum at that lightness) scales the whole row, with a 25% floor so a
           grey base still shows a hue.</p>
      </div>
    </div>
  </div>
  <p class="note">The panel is a singleton: the window reference lives on the module, so it
     survives the procedure returning, and the menu entry calls <code>present()</code> rather
     than building a second one. Non-interactive calls skip the window and drop a swatch
     strip straight onto the image (96 px per cell) — which is exactly what the regression
     samples pixel by pixel. Tests: <code>check_super_palette.py</code> (830 assertions, pure
     Python) and <code>check_super_palette_gimp.py</code> (22, real GIMP, including the
     foreground/background round-trip).</p>""",
)

PLUGIN_EN["ring-palette"] = dict(
    lede="""A hue ring that stays on screen. Angle is hue, radius is chroma — every
   point on the ring is a colour. Click one and it becomes the base; the panel then
   lays out a whole family in the same mood and puts that family back on the ring as
   dots. Drag the ring and the dots travel with it: a different family, same rules.""",
    body="""  <div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>On the ring</h3><span class="pill">click / drag / slide</span></div>
      <pre><code>click anywhere on the ring   take that colour as the base
drag the ring                rotate the whole family (the ring is hue)
lightness slider             lightness of the whole family (0 = as designed)
chroma slider                x0.45..x1.70 — left greyer, right punchier
wheel / Shift + wheel        same two axes, sliders and wheel stay in sync
swatches (left/right/Shift)  foreground / background / copy value</code></pre>
      <p>Rotation <i>is</i> the family switch: hue is circular (350° and 10° are
         neighbours), so sliding the dots around has no edge cases. 360° returns
         exactly what you started with; 42° is a different set.</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>Five families</h3><span class="pill">8 / 12 / 16 / 24</span></div>
      <p><b>Macaron</b> — high lightness, low chroma, hue spread all the way round<br>
         <b>Morandi</b> — mid lightness, very low chroma, greyed throughout<br>
         <b>Mono</b> — one hue: a diagonal string of beads across the ring<br>
         <b>Analogous</b> — hues packed into 46°, the most "one family" option<br>
         <b>Triad</b> — three hues 120° apart: main, secondary, accent</p>
    </div>
  </div>

  <div class="dl primary-dl">
    <div class="dl-head"><h3>Why the ring looks like this</h3><span class="pill">polar + relative chroma</span></div>
    <div class="dl-grid">
      <div class="dl">
        <div class="dl-head"><h3>The radius is relative chroma</h3></div>
        <p>sRGB reaches C*≈100 towards yellow but only 60 towards blue. Using raw C*
           as the radius would hit the gamut boundary in the yellow sector and look
           washed out in the blue one. So the radius is C* ÷ the maximum C* available
           at that (L*, h): the outer edge <i>is</i> the gamut boundary of that hue
           line, which makes "where the dot sits" and "how saturated it is" the same
           statement — and a dot can never fall outside the ring.</p>
      </div>
      <div class="dl">
        <div class="dl-head"><h3>The mapping has a gamma</h3></div>
        <p>Mapped linearly, grey-white eats half the band and the ring reads as a
           pastel disc. A 1.6 curve squeezes low chroma into a narrow inner edge, so
           most of the band actually looks like colour. The radius and the chroma
           must use the same inverse pair, or dots drift off their own colour.</p>
      </div>
      <div class="dl">
        <div class="dl-head"><h3>Ring lightness ignores the family</h3></div>
        <p>Macaron averages L*≈80, where sRGB can only offer half its chroma — the
           ring would wash out to a pale disc. The ring is a map of hue and chroma, so
           it is pinned at L*=62 where it is most vivid; how light the family itself is
           is a separate matter. The wheel lifts or drops both together.</p>
      </div>
    </div>
  </div>

  <div class="dl primary-dl">
    <div class="dl-head"><h3>Why dots overlapped, and the fix</h3><span class="pill">staggered layout</span></div>
    <p>Mono's twelve dots share one hue and their radii all come from chroma, so they
       pile onto a single ray and merge into a black bar. Drawing positions are
       therefore computed separately: the group is spread evenly along the radius and
       alternate dots swing ±6°, turning twelve beads into two staggered columns that
       can each be clicked. <b>The data does not change</b> — hue, chroma and the
       colour itself stay as they are; only <code>draw_hue</code> /
       <code>draw_radius</code> are added for drawing and hit-testing.</p>
  </div>
  <p class="note">The ring face is a texture cached by (size, lightness): 180 segments
     with five radial stops. Dragging never rebuilds it, only the dots — which is the
     whole reason dragging feels smooth. The window is a modeless singleton: it stays
     until closed, and the menu entry raises it rather than opening a second one.
     Non-interactive calls skip the window and drop a swatch strip onto the image
     (76 px per cell), which is what the regression samples pixel by pixel. Tests:
     <code>check_ring_palette.py</code> (1294 assertions, pure Python: polar
     round-trip, rotation consistency, the lightness/chroma/hue bounds of each family,
     no overlapping dots) and <code>check_ring_palette_gimp.py</code> (23, real GIMP:
     procedure registered, pixels equal the maths, a 90° rotation really shifts the hue
     by 90°). The window probe <code>show_ring_gui.py</code> clicks a swatch, clicks
     the ring and drags 40°, reading back both the foreground colour and the rotation.</p>""",
)

PLUGIN_EN["cmyk-primary-correction"] = dict(
    lede="""The classic Selective Color: nine ranges — red, yellow, green, cyan, blue,
   magenta, white, neutral, black — each keeping its own set of cyan / magenta / yellow /
   black values, all acting at once. The operator <code>lb:cmyk-primary-correction</code>
   already models that faithfully with 36 separate properties; what it lacked was the
   dialog. GIMP's automatic parameter box lays all 36 sliders out in one column, three
   times the height of the original, so changing one colour means scrolling half a screen.""",
    body="""  <div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>Nine ranges, one at a time</h3><span class="pill">like the original</span></div>
      <p>Switching ranges only swaps the set you are editing; every other range keeps acting
         as long as it is non-zero. That is what separates it from Hue/Saturation: it does
         not replace colours inside a hue band, it adds and subtracts ink.</p>
      <ul class="deps">
        <li><b>Cool the reds</b> — +cyan, −magenta on the red range</li>
        <li><b>Densify shadows</b> — +black on the black range, easier to control than a curve</li>
        <li><b>Neutralise greys</b> — the neutral range without touching the whole image</li>
        <li><b>Protect highlights</b> — −black on the white range; +black goes muddy</li>
      </ul>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>Why the old dialog was that tall</h3></div>
      <p>The operator has 36 properties and GIMP's generic box gives each one a row: 36
         sliders plus an “Absolute” checkbox. Everything is there, but nobody wants to scroll
         three screens to change one colour.</p>
      <p>This plug-in does not rewrite the operator, it supplies the dialog: a 3×3 swatch
         grid for the range and four sliders underneath, the same shape as the original.
         Ranges you have touched carry a dot in the corner.</p>
    </div>
  </div>

  <div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>Four sliders, two modes</h3><span class="pill">parameters</span></div>
      <ul class="deps">
        <li><b>Cyan / Magenta / Yellow / Black</b> — −100…+100, zero leaves the pixel alone</li>
        <li><b>Relative</b> — a percentage of the ink already there; the original default</li>
        <li><b>Absolute</b> — a straight percentage step, better for large moves</li>
      </ul>
      <p>Each range remembers its own values: switch away and back, nothing is lost. Sliders
         and the numeric field stay in sync both ways; drag the field vertically or type.</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>Preview and result</h3></div>
      <p>The left side shows the current range applied, at a 460 px long edge. While
         dragging, a 340 px draft comes first and a full-size pass follows 220 ms after you
         stop — the same two-stage preview as the curves dialog.</p>
      <p>The result is a <b>live filter</b>: pixels stay untouched and re-opening the dialog
         reads all nine sets back. Regression:
         <code>check_cmyk_primary.py</code>, 26 checks — an all-zero state is byte-identical
         to the source, +cyan on the reds leaves the greys alone, sliders and fields stay in
         sync, the state string round-trips, and a live filter reads back.</p>
    </div>
  </div>""",
)

PLUGIN_EN["color-equalizer"] = dict(
    lede="""Modelled on darktable's Color Equalizer: three long strips are stacked —
   hue, saturation, lightness — each with its own backdrop (a diagonal hue
   rainbow; saturation fading from neutral gray to full chroma; lightness from
   black to bright colour) and eight equally spaced nodes. Drag a node to push that hue band up or down;
   the node-placement slider slides all eight together — or hit Pick and sample
   a colour with GIMP's canvas eyedropper to snap a node onto it automatically.
   No new C kernel: it reuses <code>lb:lch-pull</code>'s three hue-indexed
   offset curves.""",
    body="""<div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>Three strips, one job each</h3><span class="pill">8 nodes</span></div>
      <p>Each channel gets its own backdrop, computed the way darktable's
         <code>_init_graph_backgrounds()</code> does (dt UCS HSB → XYZ → sRGB): the <b>hue</b> strip is a diagonal
         rainbow (the hue turns a full circle vertically, pure hue in the middle),
         the <b>saturation</b> strip runs from full chroma at the top to neutral
         gray at the bottom, and the <b>lightness</b> strip from bright colour at
         the top to black at the bottom. Each strip edits its own channel: the
         <b>hue</b> strip rotates hue (±180°), the <b>saturation</b> strip scales
         chroma (×0.2…1.8) and the <b>lightness</b> strip adds an L* offset (±50).
         Nodes are joined by periodic monotone cubic interpolation, so 0° and 360°
         meet without a seam and no new peaks appear between nodes.</p>
      <p>Left-drag a node to change it, right-click a node to zero it; each
         strip has its own reset and the bottom button clears all 24 nodes.
         Hovering a node shows "colour name angle · value" on the right.</p>
      <ul class="deps">
        <li><b>Season shift</b> · rotate the yellow band toward orange-red, leave the rest</li>
        <li><b>Darker sky</b> · pull lightness down on the blue / cyan band only</li>
        <li><b>Calm skin</b> · nudge saturation down around red-orange</li>
        <li><b>Cooler overall</b> · lift saturation a touch, brighten blue-violet slightly</li>
      </ul>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>Node placement and live preview</h3></div>
      <p>The eight nodes sit at 0° / 45° / … / 315° by default; node placement
         shifts the whole set within ±22.5°, so any hue can be brought under a
         node. Values stay attached to the nodes.</p>
      <p>Opening the dialog inserts a temporary copy above the layer, so the main
         canvas updates while you drag. Cancel removes the copy and leaves the
         original untouched. Apply attaches an editable <b>live filter</b>; the
         next run reads the nodes and placement back. "Bake into this layer"
         merges the result into the pixels instead.</p>
      <p><b>Pick to align</b>: toggle Pick and drop a sample with GIMP's canvas
         eyedropper; the dialog converts the colour to its CIE LCh(ab) hue (the
         same space babl feeds the operator — pure sRGB red sits at about 40.8°,
         not HSV's 0°) and sets node placement so one node lands exactly on it:
         <code>pos = ((h + 22.5°) mod 45°) − 22.5°</code>. A white indicator line
         is drawn across all three strips and that node is highlighted. Neutrals
         below C* 2 leave the placement alone. The strip backdrop, node dots and
         colour names all use the same LCh hue angle, so the indicator sits over
         the colour it names.</p>
    </div>
  </div>

  <div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>Kernel: reuse LCh Pull, not a new operator</h3><span class="pill">lb:lch-pull</span></div>
      <p><code>lb:lch-pull</code> already means "for one hue, three offset curves
         indexed by hue give a lightness shift, a chroma multiplier and a hue
         rotation" — the same mapping as the Color Equalizer strips. The dialog
         interpolates eight nodes into three periodic curves (25 sample points
         each) and writes them into its <code>curves</code> property.</p>
      <p>The colour space is CIE LCh(ab) (D50), not darktable's dt UCS HSB:
         lightness is additive, chroma multiplicative, hue a rotation, and
         neutrals below C* 6 are left alone (their hue is numerical noise).
         Node ranges: lightness ±50 L*, saturation −100…+100% (×0.2…1.8), hue
         ±180°.</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>State and read-back</h3></div>
      <p>The state string is <code>pos=…|h=…|s=…|l=…</code> with eight values per
         strip. The same string is stored as the layer parasite
         <code>supermrwang-color-equalizer</code>, so it survives closing GIMP
         or moving the XCF to another machine.</p>
      <p>If the layer already carries an <code>lb:lch-pull</code> filter written
         by the Curves plug-in and has no parasite yet, the dialog samples that
         curve at the eight default node hues and keeps editing the same filter.</p>
      <p>Regressions: <code>check_color_equalizer.py</code>, 89 checks (pure
         Python: node accuracy, periodicity and monotonicity, state round-trip,
         curve string and ranges, read-back, sRGB→LCh parity with babl,
         uniqueness of the auto placement, strip backdrop semantics) plus
         <code>check_color_equalizer_gimp.py</code>, 70 checks (real GIMP: skin,
         live copy, node placement, pick-to-align, pixel samples of the three
         backdrops, filter round-trip, byte-identical identity, red saturation
         up / down direction).</p>
    </div>
  </div>""",
)

PLUGIN_EN["hue-saturation"] = dict(
    lede="""The classic Hue/Saturation: one global hue / saturation / lightness set plus
   six hue ranges — red, yellow, green, cyan, blue, magenta — each keeping its own values,
   all acting at once. The operator <code>lb:hue-saturation</code> already models that with
   twenty-one adjustments and twenty-four range boundaries; what it lacked was the dialog.
   GIMP's generic box lays them all out in one very long column.""",
    body="""  <div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>Seven sets, one at a time</h3><span class="pill">like the original</span></div>
      <p>A row of swatches on top: master plus red / yellow / green / cyan / blue / magenta.
         Switching only swaps the set you are editing; every other range keeps acting as
         long as it is non-zero. Ranges you have touched carry a dot in the corner, so you
         can see at a glance which of the seven are doing something.</p>
      <ul class="deps">
        <li><b>Lift saturation everywhere</b> — +saturation on the master set</li>
        <li><b>One patch only</b> — the green range alone, leaving the sky untouched</li>
        <li><b>Take yellow out of skin</b> — rotate the red range, drop saturation a little</li>
        <li><b>Unify a cool look</b> — +lightness on the blue range, shadows stop clogging</li>
      </ul>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>Three sliders</h3></div>
      <p><b>Hue</b> −180…+180 degrees, rotating around the wheel; <b>saturation</b>
         scales relatively (+100 to full, −100 to grey) and <b>lightness</b> blends toward
         white / black (+100 to white, −100 to black, hue preserved throughout). Those two
         are Photoshop's formulas, not plain addition — adding to <i>l</i> turns pure red
         white at +50 and black at −50, which is exactly the mismatch. Sliders and the
         numeric field stay in sync both ways; drag the field vertically or type into it.</p>
      <p>Near-neutral pixels are skipped for the hue term, so greys never pick up a tint.
         That is a decision inside the operator, not something the dialog hides.</p>
    </div>
  </div>

  <div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>Two bands, four triangles</h3><span class="pill">same structure as the original</span></div>
      <p>The top band is the original hue, the bottom band is the result — both sampled
         point by point with the same formula the operation uses: rotate the red range by 20
         degrees and the 0-degree stretch turns orange; drop the blue range 55 in saturation
         and the 240-degree stretch goes grey.</p>
      <p>The four triangles in between <i>are</i> the range: the <b>solid inner</b> pair
         marks where the effect is at full strength, the <b>translucent outer</b> pair marks
         where it has faded to zero, one pair on each side. Drag them directly. Only the
         selected range shows its triangles; the master set has no range.</p>
      <p>The bottom band folds in saturation and lightness, so it fades and darkens as you
         drag — the parameter's effect is readable without looking at the preview first.</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>Boundaries and result</h3></div>
      <p>The default is 15/45 — the classic red band 345–15 / 315–45: full strength within
         15 degrees, then a 30-degree ramp down to zero. Neighbouring ranges meet at the
         midpoint (30 degrees) with 0.5 each, so they join seamlessly.</p>
      <p>Boundaries may be widened until ranges <b>overlap</b>: inside the overlap both
         ranges apply and their weights add up. Deliberately not normalised — that is what
         the original does, and normalising would thin the overlap and change the colour.</p>
      <p>The result is a <b>live filter</b>: pixels stay untouched and re-opening the dialog
         reads all seven sets back. Regression:
         <code>check_hue_saturation_ui.py</code>, 44 checks — an all-zero state is
         byte-identical to the source, rotating the red range leaves greys alone, sliders and
         fields stay in sync, switching ranges loses nothing, boundaries round-trip, the band
         samples match the operator, and the old parameter string still loads.</p>
    </div>
  </div>""",
)

PLUGIN_EN["hsl-bands"] = dict(
    lede="""The RAW editor's HSL panel: eight hue bands — red, orange, yellow, green,
   cyan, blue, purple and magenta — each keeping its own hue / saturation / luminance
   set, with feathered transitions between bands and a saturation floor that leaves
   greys alone. The operator <code>lb:hsl-bands</code> already carries twenty-four
   adjustments plus two global parameters; what it lacked was the dialog. GIMP's
   generic box lays all 26 properties out in one very long column.""",
    body="""<div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>Eight bands, one at a time</h3><span class="pill">RAW editor style</span></div>
      <p>A row of swatches on top: red / orange / yellow / green / cyan / blue / purple /
         magenta. Switching only swaps the set you are editing; every other band keeps
         acting as long as it is non-zero. Bands you have touched carry a dot in the
         corner, so you can see at a glance which of the eight are doing something.</p>
      <ul class="deps">
        <li><b>Season shift</b> · rotate yellow toward orange-red, drop green saturation a little</li>
        <li><b>Darker sky</b> · lower luminance on blue, pull cyan down a touch too</li>
        <li><b>Calm skin</b> · drop orange saturation and rotate its hue slightly</li>
        <li><b>Grass only</b> · lift green saturation and rotate it, leaving the rest alone</li>
      </ul>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>Three sliders</h3></div>
      <p><b>Hue</b> −100…+100, which is ±54° on the wheel
         (<code>h += value × 0.0015 × weight</code>); <b>saturation</b> −100…+100 scales
         relatively (+100 to 2×, −100 to 0×); <b>luminance</b> −100…+100 is an additive
         offset on HSV V (±0.5). Sliders and the numeric field stay in sync both ways;
         drag the field vertically or type into it.</p>
      <p>Saturation and luminance are edited in HSV, using the operator's own
         <code>rgb_to_hsv</code> / <code>hsv_to_rgb</code>: desaturating a pure colour
         keeps V at 1, so it heads toward white rather than grey, and luminance −100 takes
         V down to 0.5. That is the operator's behaviour, not something the dialog hides.</p>
    </div>
  </div>

  <div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>Two bands, one range bar</h3><span class="pill">same formula as the operator</span></div>
      <p>The top band is the original hue (pure HSV wheel); the bottom band is the result
         computed point by point with the operator's formula: each band adds its H / S / V
         shift weighted by its hue range and feather, then converts back to RGB. Rotate red
         by +60 and the 0-degree stretch turns orange; drop blue saturation and the
         240-degree stretch goes pale. The regression bakes real pixels from the test card
         and checks the Python formula against the operator to within 3 codes.</p>
      <p>Eight small triangles above the strip mark the band centres; the selected one is
         larger and brighter. A white bar in the gap between the two strips marks the
         selected band's hue range — red crosses 0 and is drawn in two pieces. Ticks and
         bar use a dark underlay with a white foreground so they read on light and dark
         themes alike.</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>Feather, saturation floor and result</h3></div>
      <p><b>Feather</b> 0…50, default 12: the operator multiplies it by 0.01 as the
         transition width in hue units, so 12 means 0.12 of a turn ≈ 43° — the default
         overlaps neighbours heavily and transitions softly. Lower it to keep bands more
         separate; at 0 each band acts only inside its own range. <b>Saturation floor</b>
         0…100 leaves pixels below the threshold completely untouched.</p>
      <p>Opening the dialog inserts a temporary copy above the layer, so the main canvas
         follows every drag. Cancel removes the copy and leaves the original untouched.
         Apply attaches an editable <b>live filter</b>; the next run reads the eight bands
         and both global values back. "Bake into this layer" merges the result into the
         pixels instead.</p>
      <p>Regression: <code>check_hsl_bands_ui.py</code>, 67 checks — process registration
         and menu, an all-zero state byte-identical to the source, rotating red leaves
         greys alone, slider / field sync, range clamping, switching bands loses nothing,
         the strip samples match the operator on real pixels, eight-swatch hit test, live
         filter round-trip and read-back, reset band / reset all, state string round-trip
         and clamping, and the parameter string written into config.</p>
    </div>
  </div>""",
)

PLUGIN_EN["gradient-map"] = dict(
    lede="""GIMP's built-in Gradient Map is destructive: the moment it runs, the pixels
   are rewritten. Here the <code>lb:gradient-map</code> operation does the mapping and
   the plug-in reads GIMP's own gradient list, attaching the result as a re-editable
   live filter. The colour stops are stored inside the filter itself, so they travel
   with the XCF and do not depend on the gradient still existing.""",
    body="""<div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>GIMP's own gradients</h3><span class="pill">gradients_get_list</span></div>
      <p>The list comes straight from <code>Gimp.gradients_get_list('')</code>: GIMP's
         own seventy-odd gradients (Abstract, Caribbean Blues, Coffee, Deep Sea…) plus
         any user gradients, each row a small strip preview next to its name, sorted by
         name. The current context gradient (<code>Gimp.context_get_gradient()</code>)
         is selected by default; one click switches.</p>
      <p>The selected gradient is sampled with
         <code>Gradient.get_uniform_samples(64, False)</code>; colours must be read with
         <code>get_rgba_with_space()</code> (<code>get_rgba()</code> is linear light and
         comes out a stop too dark). Collinear interior stops are then dropped: a linear
         gradient shrinks to two stops, a complex one keeps only its corners.</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>Stops stored in the filter</h3></div>
      <p>Stops are written as <code>pos:r,g,b;pos:r,g,b;…</code> (position and
         sRGB-encoded channels in 0…1) into the string property <code>stops</code> of
         <code>lb:gradient-map</code>. The operation parses it into a local table at the
         start of every <code>process()</code> call, locale-independent, so property
         changes apply immediately.</p>
      <p><b>Stop limit</b>: the operation parses at most <b>512 stops</b>; anything past
         that is ignored (after sorting by position only the first 512 are kept). Stops
         sharing a position act as a hard step, the later one winning. The string carries
         RGB only — <b>opacity stops do not take part in the map</b>.</p>
      <p>Re-opening the dialog looks the gradient name back up by comparing stops
         (sampling every gradient, tolerance 3e-3). If nothing matches it says "saved
         stops" — the picture still comes back even if the original gradient was
         deleted.</p>
    </div>
  </div>

  <div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>Four parameters</h3><span class="pill">mirrors the operator</span></div>
      <p><b>Luminance source</b>: Rec.709 luminance
         (<code>0.2126r + 0.7152g + 0.0722b</code> in the sRGB domain), Lab L*
         (sRGB → linear → Y → CIELAB L*/100), or RGB average. <b>Interpolation</b>:
         linear or smoothstep. <b>Strength</b> 0…100%: blends with the source, and 0%
         is byte-identical to the original. <b>Reverse</b>: maps highlights to the dark
         end of the ramp.</p>
      <p>The preview strip is drawn with the same stop interpolation as the operator.
         Opening the dialog inserts a temporary copy above the layer, so switching
         gradients or dragging strength updates the canvas live. Apply attaches a live
         filter that the next run reads back; "bake into this layer" writes pixels.</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>Regression and pairing</h3></div>
      <p>The menu is paired: <code>Color/Look/Gradient Map</code> holds the operation
         and the plug-in; it is also registered in
         <code>plugin/_shared/edit_targets.py</code>, so "Edit as Plug-in" opens this
         dialog too.</p>
      <p><code>check_gradient_map_ui.py</code> covers 65 checks: registration and menu,
         gradient list readable with the current gradient present, every gradient
         sampling to ascending valid stops, collinear-stop compaction, stop and state
         string round-trips and clamping, dialog list and default selection, parameter
         widgets in sync, strength 0 byte-identical to the original, black-and-white ramp
         producing pure grey, red-to-blue ramp staying between red and blue, real-pixel
         comparison within 3 codes, live filter write/read-back, gradient-name lookup by
         stops, reset, and parameter write to config.</p>
    </div>
  </div>""",
)

PLUGIN_EN["gradient-editor"] = dict(
    lede="""GIMP's own gradient editor lives inside a dockable dialog: New gives you a
   two-stop ramp, adding a stop means Ctrl-clicking the bar, and opacity lives on a
   different page. This plug-in builds a separate window modelled on Photoshop's
   Gradient Editor — colour stops below the bar, opacity stops above it, click to
   add, drag to move, double-click to recolour, right-click to remove. When it looks
   right, save straight into GIMP's user gradients folder as a native
   <code>.ggr</code> file and refresh the gradient list, so GIMP's own gradient tool
   can use it immediately.""",
    body="""<div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>The same gestures as Photoshop</h3><span class="pill">click the bar, drag the stops</span></div>
      <p><b>Colour stops below</b>, <b>opacity stops above</b>. Click the lower half of the
         bar to add a colour stop (taking the interpolated colour there), click the
         upper half to add an opacity stop; drag any stop sideways to move it, with a
         0.1% minimum gap between neighbours and the two end stops pinned. With a stop
         selected, edit <b>Position %</b>, <b>Colour</b> (GTK colour chooser or a
         <code>#rrggbb</code> entry) or <b>Opacity %</b> in the panel below.</p>
      <p>Double-clicking a colour stop opens the colour chooser; right-clicking any
         removable stop deletes it on the spot, and <kbd>Delete</kbd> /
         <kbd>Backspace</kbd> removes the selected stop. The end stops cannot be
         deleted. Both the preview strip and the editing bar sit on a checkerboard so
         semi-transparent gradients stay readable.</p>
      <p><b>Stop limits</b>: the editor imposes no hard cap on the number of stops; the
         real constraint is the 0.1% minimum spacing — colour stops and opacity stops are
         two independent tracks, each holding roughly <b>1000 stops</b> at most including
         the pinned ends (adding within 0.1% of an existing stop selects that stop instead
         of creating a new one). A <code>.ggr</code> takes the union of both tracks, up to
         about 2000 segments. With hundreds of stops the triangles crowd together, so the
         practical limit is clickability. When pairing with the Gradient Map operator, note
         it reads colour stops only and takes at most <b>512</b> of them.</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>Start from a GIMP gradient</h3><span class="pill">gradients_get_list</span></div>
      <p>The Load menu lists GIMP's own gradients (built-in and user ones). The chosen
         one is sampled with <code>get_uniform_samples(64, False)</code>, reading
         colours through <code>get_rgba_with_space()</code> (not the darker linear
         <code>get_rgba()</code>), then collinear interior points are dropped
         separately for colour and opacity to recover both stop lists; a linear ramp
         shrinks back to its two ends. <b>New</b> starts an opaque foreground →
         background ramp, <b>Reverse</b> mirrors both colour and opacity stops.</p>
    </div>
  </div>

  <div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>Saving into GIMP's native gradient list</h3><span class="pill">native .ggr</span></div>
      <p>Save writes GIMP's own text format, <code>GIMP Gradient</code>: the union of
         colour-stop and opacity-stop positions is taken, each position evaluates to
         an sRGB-encoded RGBA, and each neighbouring pair becomes a linear segment
         (<code>left mid right r0 g0 b0 a0 r1 g1 b1 a1 0 0 0 0</code>, mid centred).
         The file goes into <code>Gimp.directory()/gradients/</code>; then
         <code>Gimp.gradients_refresh()</code> runs and the new gradient becomes the
         current context gradient (<code>Gimp.context_set_gradient</code>), so GIMP's
         Gradients dock, the Gradient Fill dialog and the gradient tool can use it at
         once.</p>
      <p>When saving under an existing name, the plug-in first looks up an existing
         <code>.ggr</code> by its <code>Name:</code> field and overwrites that file —
         GIMP's own user gradients often have file names that differ from their
         gradient name (a file still carrying GIMP's generic untitled file name can
         hold a gradient called "Saturation"), and matching by file name would leave
         two gradients with the same name.</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>Implementation and regression</h3></div>
      <p>The core lives in <code>plugin/_shared/gradient_edit.py</code>, pure Python
         with no gi import: <code>colors [(pos, (r,g,b))]</code> plus
         <code>alphas [(pos, a)]</code>, linear interpolation, clamped add / move /
         remove, sample compaction, <code>.ggr</code> write/read round-trip and
         filename sanitising. The UI is
         <code>plugin/gradient-editor/gradient-editor.py</code>: cairo-drawn bar and
         stops, real GTK events, and a state string
         <code>ge1|name|colour stops|opacity stops</code> that can also save
         non-interactively.</p>
      <p><code>check_gradient_editor_ui.py</code> covers 84 checks: core
         interpolation / clamping / endpoint protection / reverse / sample compaction /
         <code>.ggr</code> round-trip, registration and menu, foreground → background
         default, state round-trip, hex recolouring, the real mouse event chain (add,
         drag, clamp, double-click, right-click, Delete), saving to a temporary folder
         and to the real GIMP gradients folder with <code>gradients_get_list</code>
         seeing it, GIMP sampling matching the document, same-name overwrite, and
         non-interactive saving.</p>
    </div>
  </div>""",
)

PLUGIN_EN["black-white"] = dict(
    lede="""The classic editor's Black & White: six hue sliders (red, yellow, green,
   cyan, blue, magenta) decide how much each colour family contributes to the grey
   value, plus an optional tint. GIMP's own Desaturate only offers Luminosity /
   Lightness / Average — no per-colour control — so this uses the project's own
   <code>lb:rgb-domain-grayscale</code> operator. The Compare button in the preview
   header switches to a <b>left original / right result</b> split; drag the divider.
   """,
    body="""  <div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>How six sliders enter the maths</h3><span class="pill">−200…300</span></div>
      <p>Take the largest, middle and smallest of R/G/B for each pixel, then weight by
         <b>colour family</b>:</p>
      <p class="mono">gray = (max − mid) · w<sub>max</sub> + (mid − min) · w<sub>mid</sub> + min</p>
      <p>Which two channels are max / mid picks the pair of weights: R+G is "yellow",
         G+B is "cyan", R+B is "magenta", and a single channel uses red / green / blue.
         So the six sliders are <b>six colour pairs</b>, not six channel curves.</p>
      <p><b>Neutral pixels ignore all six.</b> On a grey ramp max = mid = min, the formula
         collapses to <code>min</code> and nothing moves — Photoshop behaves the same way.
         Testing the sliders on a grey step wedge therefore looks like "no effect"; you
         need coloured pixels to see anything.</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>Where the presets come from</h3><span class="pill">13 + Custom</span></div>
      <p>Only "Default" is Adobe's published value: <b>40 / 60 / 40 / 60 / 20 / 80</b>.
         The other twelve were never published — the help page gives names and intent,
         not numbers.</p>
      <p>So they are derived from the <b>published Channel Mixer coefficients</b>: a
         monochrome weight equals that channel's coefficient, a secondary weight equals
         the sum of the two channels in the pair. "Lighter / Darker" shift all six by ±20;
         "Maximum Black / White / Neutral Density" take the model's three edges
         (all −200 / all 300 / all 0).</p>
      <p>Fair warning: these twelve are <b>equivalent starting points for the same filter
         intent</b>, not bit-identical to any particular release. Pick one, then drag —
         that is how the dialog is meant to be used.</p>
    </div>
  </div>

  <div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>Tinting is not "grey × colour"</h3><span class="pill">bw-cal</span></div>
      <p>The obvious <code>out = gray × tint</code> turns <b>white into the tint itself</b>:
         grey 255 times warm orange is warm orange, and the highlights die.</p>
      <p>Measured behaviour is an encoding-domain SetLum shift with a gamut collapse at the
         cube faces. The middle section is <code>out = gray + tint − L</code> (L being the
         tint's NTSC luma), so white stays white and black stays black; only the parts that
         hit 0 / 1 take a separate branch that converges from the tint towards the grey
         point.</p>
      <p>Eighteen hue × saturation cases match code for code (max 0.10, mean 0.01 — the
         16-bit quantisation limit). The old multiply version was 58 codes off in the
         midtones.</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>Tint strength</h3></div>
      <p>The strength slider runs 0–100%: 0 is pure black and white, 100% is the full tint
         the operator computes, and values in between blend back to grey — handy for
         "just a touch of warmth".</p>
      <p>The colour button stores sRGB <code>#RRGGBB</code> on purpose: writing
         <code>rgb(0.24,…)</code> makes Gegl treat the numbers as linear and everything
         comes out a stop too bright. Every colour argument in this project follows the
         same rule.</p>
    </div>
  </div>

  <div class="dl primary-dl">
    <div class="dl-head"><h3>Preview: shrink once, then re-run the operator</h3><span class="pill">~15 ms per drag</span></div>
    <p>A preview normally copies the layer, scales it, attaches a filter, merges and reads
       the pixels on every parameter change — hundreds of milliseconds on a 4000px image.
       Here the scaled copy is made <b>once</b> and kept as a GEGL buffer; afterwards each
       change only re-runs <code>buffer-source → operator</code>, about fifteen milliseconds
       at 440px.</p>
    <p>While dragging you get a 300px draft; 260 ms after you stop, a 440px version replaces
       it. Blurry first, sharp a moment later, and never sluggish.</p>
  </div>
  <p class="note">On layers this is a <b>non-destructive filter</b>: parameters stay editable
     and the eye icon turns it off. Masks and channels have no filter stack in GIMP 3
     (appending one reports no error but changes nothing), so they are written straight into
     the pixels and undone with Ctrl+Z. Note that black &amp; white barely moves a mask: a
     mask is a single neutral plane, which the six sliders ignore by design — turn on the
     tint to see something happen.</p>""",
)

PLUGIN_EN["channel-mixer"] = dict(
    lede="""The classic editor's Channel Mixer: every output channel is a weighted sum of
   the R / G / B sources plus a constant, and Monochrome folds all three outputs into one
   grey mix. It differs from Black &amp; White in what it weights: Black &amp; White splits
   by <b>hue</b>, the mixer splits by <b>channel</b>. The Compare button in the preview
   header switches to a <b>left original / right result</b> split; drag the divider.
   """,
    body="""  <div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>One-to-one with Photoshop</h3><span class="pill">output / source / constant</span></div>
      <ul class="deps">
        <li><b>Output</b> — red / green / blue; each keeps its own set of three sliders</li>
        <li><b>Source</b> — three sliders, −200…200%; negative inverts before adding</li>
        <li><b>Constant</b> — −200…200% added to that output channel</li>
        <li><b>Monochrome</b> — one set of coefficients for all three outputs</li>
        <li><b>Total</b> — the sum of the three, shown in red past 100% (PS warns there too)</li>
      </ul>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>Six presets, published values</h3><span class="pill">exact</span></div>
      <p>Nothing is guessed here: Adobe's help centre lists the coefficients, and the
         plug-in copies them.</p>
      <ul class="deps">
        <li>Infrared · −70 / +200 / −30</li>
        <li>Blue Filter · 0 / 0 / 100</li>
        <li>Green Filter · 0 / 100 / 0</li>
        <li>Orange Filter · 50 / 50 / 0</li>
        <li>Red Filter · 100 / 0 / 0</li>
        <li>Yellow Filter · 34 / 66 / 0</li>
      </ul>
      <p>Each preset also switches Monochrome on, like the original.</p>
    </div>
  </div>

  <div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>Why the total matters</h3></div>
      <p>At 100% the midtone grey keeps its brightness. Above it the whole image gets
         brighter and the highlights clip first — the same thing as pulling a curve endpoint
         past 45°. That is why the total turns red past 100%.</p>
      <p>All six official presets sum to exactly 100% (infrared: −70 + 200 − 30), which is
         why they change contrast without lifting the exposure.</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>Operator versus the native one</h3></div>
      <p>GEGL ships <code>gegl:channel-mixer</code>, but it lacks two things Photoshop has:
         a <b>constant per output channel</b> and a proper <b>monochrome coefficient set</b>.
         <code>lb:channel-mixer-plus</code> adds both and deliberately drops GIMP's
         preserve-luminosity switch, because PS has no such option.</p>
    </div>
  </div>
  <p class="note">Non-destructive on layers, written into pixels on masks and channels. Note
     that all six official presets are neutral (they sum to 100%), so on a grey mask they are
     the identity — change a coefficient if you want to prove the mask path wrote something.</p>""",
)

PLUGIN_EN["photo-filter"] = dict(
    lede="""The classic editor's Photo Filter: a colour filter in front of the lens. The
   filter colour is multiplied into the image at a chosen density, with optional
   preserve-luminosity. Eighteen presets (warming, cooling, red through magenta, the deep
   shades, underwater) plus a custom colour. The Compare button in the preview header
   switches to a <b>left original / right result</b> split; drag the divider.
   """,
    body="""  <div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>Three steps, one white point</h3><span class="pill">photo-filter-cal</span></div>
      <ol class="deps">
        <li>Linearise the sRGB values and adapt to <b>D50</b> XYZ with the standard Bradford matrix</li>
        <li>Multiply each channel by <code>k = (1 − d) + d · (filt<sub>XYZ</sub> / W<sub>50</sub>)</code></li>
        <li>Re-encode, then optionally restore the encoded Rec.601 luma (W3C SetLum + ClipColor)</li>
      </ol>
      <p>Steps 1–2 collapse into one constant 3×3 matrix built once per process call, so each
         pixel costs three lookups, nine multiplies and six adds.</p>
      <p><b>The white point is the whole story.</b> An earlier version fed the D65→D50
         adaptation matrix in as if it were cone response, which produced a different matrix
         and tinted the whole D50 case. All four white points are now computed from the
         standard cone response.</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>Density and preserve luminosity</h3></div>
      <p><b>Density</b> defaults to 25%, the same as Photoshop. <b>Preserve luminosity</b> is
         on by default: without it a warming filter also darkens the picture.</p>
      <p>Checked against the calibration set: 12 grey steps and 6 colour patches, worst case
         0.71 code, median 0.36.</p>
    </div>
  </div>

  <div class="dl primary-dl">
    <div class="dl-head"><h3>Why it is a filter and not a blend</h3><span class="pill">XYZ</span></div>
    <p>Multiplying by a constant in XYZ is the same as putting a piece of glass with that
       <b>spectral transmission</b> in front of the lens — which is what a photographic
       filter physically does. Blending in screen RGB instead looks like a translucent colour
       patch: skies go milky, whereas here they deepen and shift cyan, like the real thing.</p>
    <p>Filter colours for warming 85 and cooling 80 are the widely published values
       (<code>#EC8A00</code> / <code>#006DFF</code>); the rest use the conventional colour of
       the named filter, because Adobe never published theirs. Presets are starting points —
       the colour button is always editable, and editing it flips the menu to Custom.</p>
  </div>
  <p class="note">A non-destructive filter on layers; masks and channels are written into
     pixels. Preview uses <code>_shared/op_preview.py</code>: the layer is scaled once into a
     GEGL buffer, then each parameter change re-runs the operator (300px draft while
     dragging, 440px once you stop).</p>""",
)


PLUGIN_EN["tricks"] = dict(
    lede="""Some looks no single adjustment layer can make, but three or four stacked layers
   can. These six are the "thirty seconds in Photoshop" recipes: infrared, pencil sketch,
   bleach bypass, Orton glow, poster illustration, faded film. One click each, and every step
   stays on the layer stack — visible, editable, deletable.""",
    body="""<p class="note">What they share: the effect lives not in <b>one</b> layer but in
     <b>order + blend mode + opacity</b>. Each step on its own is an off-the-shelf operator
     (Channel Mixer, Black &amp; White, Hue/Saturation, Desaturate, Invert, blur) — the
     sophistication is in how they stack. That is why they cannot live inside a single
     colour-adjustment dialog.</p>

  <div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>The six recipes</h3><span class="pill">defaults</span></div>
      <ul class="deps">
        <li><b>Infrared</b> · Channel Mixer (R −70 / G +200 / B −30) → Black &amp; White
            set to Screen → Hue/Saturation to pull colour out. Foliage goes white, sky goes
            deep. <code>leaf 180</code> / <code>sky −200</code> / <code>desat −0.45</code></li>
        <li><b>Pencil Sketch</b> · desaturate → invert → Color Dodge → Gaussian blur.
            <b>The blur radius is the line weight</b>: <code>width 4</code></li>
        <li><b>Bleach Bypass</b> · desaturated copy in Overlay → a LAB contrast copy in
            Soft Light. The high-contrast, low-colour grit of a print that skipped bleach.
            <code>mute −0.35</code> / <code>contrast 16</code></li>
        <li><b>Orton Glow</b> · copy → blur → cap the white point → Screen. Capping the
            white point <i>before</i> Screen is what keeps the halo in the midtones.
            <code>radius 28</code> / <code>glow 45</code></li>
        <li><b>Poster Illustration</b> · blur first, then posterize, then put the vibrance
            back. The blur matters more than the plate count. <code>levels 6</code> /
            <code>smooth 3</code> / <code>punch 35</code></li>
        <li><b>Faded Film</b> · lift the L black point, pull the white point in, desaturate,
            warm up. Blacks off zero is what reads as fog. <code>lift 14</code> /
            <code>fade 10</code> / <code>desat −0.28</code> / <code>warm 14</code></li>
      </ul>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>Every step stays on the layer stack</h3><span class="pill">non-destructive</span></div>
      <p>The selected layer is duplicated N times and each copy carries one <b>live
         filter</b>, named like <code>Infrared 1/3 · Channel Mixer</code>. Parameters stay
         editable in the layer's filter list, the eye icon turns a step off, deleting the
         layer undoes it — <b>the source is never touched</b>.</p>
      <p>Blend modes are GIMP 3's modern <code>SCREEN</code> / <code>DODGE</code>. To
         reproduce an older GIMP's maths, swap the constants for <code>*_LEGACY</code>; on
         greys the difference is visible.</p>
      <p>Each recipe has one to four sliders with a live preview, and what "OK" leaves behind
         is still a filter stack, not baked pixels.</p>
    </div>
  </div>

  <div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>Two GIMP 3 traps</h3><span class="pill">worked around</span></div>
      <p><b>1. <code>gegl:posterize</code> cannot be attached.</b> GEGL marks it hidden (no
         menu), so <code>Gimp.DrawableFilter.new</code> returns NULL. Use the wrapper GIMP
         ships, <code>gimp:posterize</code> — same for <code>gegl:threshold</code>.</p>
      <p><b>2. No <code>append_filter</code>, no picture.</b> A freshly built
         <code>DrawableFilter</code> is not on the stack yet; calling <code>update()</code>
         without appending gives output identical to the source — which looks like "the
         algorithm did nothing" rather than "the filter was never attached".</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>Measured</h3></div>
      <p><code>tools/check_tricks.py</code> runs 43 assertions inside a real GIMP 3.2. Each
         recipe's "it drew something" is split into checkable pieces: saturation really
         dropped (or rose), lightness really was pushed (<code>&lt; 0.93</code>), and the
         per-channel value count really collapsed to around <code>levels</code>. Copy count,
         layer naming and blend modes are checked too, so "looks about right" cannot pass.</p>
    </div>
  </div>""",
)


PLUGIN_EN["channel-smooth"] = dict(
    lede="""Skin has the most contrast in the blue channel — blemishes, spots and pores show up there far more than in red or green. This plugin copies the blue channel, finds where it gets locally darker than its surroundings, and smooths just those spots, leaving flat skin untouched.""",
    body="""  <div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>What gets created</h3><span class="pill">one layer, masked</span></div>
      <pre><code>Channel Smooth       group · pass-through (used when there is alpha)
 └─ Smooth (masked)   copy of the layer + gaussian blur + blemish mask
    original layer (untouched, can be hidden)</code></pre>
      <p>The mask is painted white only where the blue channel breaks locally: there the blurred skin shows through, everywhere else the mask is black and the original shows in full. With a black mask the result is pixel-identical to the original.</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>Two radii, two jobs</h3></div>
      <p><b>Smoothing radius</b> is the gaussian standard deviation — larger smooths more broadly. <b>Blemish scale</b> is the blur radius used to detect blue-channel breaks — larger treats wider spots as blemishes. They are independent: for a soft result without over-retouching, use a small blemish scale and a larger smoothing radius.</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>Keep editing</h3></div>
      <p>Change the radius in the layer's filters; paint the mask with a white soft brush to smooth more or black to restore. Lower the mask strength to keep some pores.</p>
    </div>
  </div>

  <div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>vs. Frequency Separation</h3></div>
      <p>Frequency separation builds two layers you paint by hand — fine for detail work. Channel smooth finds blemishes and smooths them in one click — fast for batches. They stack: channel smooth first for spots, frequency separation after for tone.</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>Performance</h3><span class="pill">512 work size</span></div>
      <p>The mask is computed at a working resolution with a 512px long edge, then scaled up. The mask is low frequency anyway, so scaling up even smooths its edges, and 4000×6000 images never stall.</p>
    </div>
  </div>
""")


PLUGIN_EN["smart-smooth"] = dict(
    lede="""A YCrCb skin selection comes first; local texture breaks on that selection get smoothed. Background, clothes and sky stay untouched, and large features such as eyebrows, eyes and the hairline are protected.""",
    body="""  <div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>What gets created</h3><span class="pill">one layer, masked</span></div>
      <pre><code>Smart Skin Smooth      group · pass-through (used when there is alpha)
 └─ Smooth (masked)      copy of the layer + gaussian blur + skin mask
    original layer (untouched, can be hidden)</code></pre>
      <p>The mask is skin selection × texture strength. Outside skin it is exactly zero, so the background and clothes never move. With a black mask the result is pixel-identical to the original.</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>Why YCrCb</h3></div>
      <p>Skin tones cluster in the Cr/Cb plane while brightness Y is handled separately. Skin in shadow is not lost just because it is dark; blue sky, green leaves and neutral grey stay outside. Red lips are reduced using R−G / R−B.</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>Guard and strictness</h3></div>
      <p><b>Feature protection</b> uses a wider-scale brightness difference to find large edges and darkens the mask near eyebrows, eyes and the hairline. <b>Skin strictness</b> narrows the selection: raise it if the background gets smoothed.</p>
    </div>
  </div>

  <div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>vs. Channel Smooth</h3></div>
      <p>Channel smooth only finds spots darker than their surroundings — fast, precise, spot-focused. Smart skin smooth recognises skin first and evens out the whole face, with two extra controls. They stack: smart smooth as a base, channel smooth for stubborn blemishes.</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>Keep editing</h3><span class="pill">512 work size</span></div>
      <p>Change the radius in the layer's filters; paint the mask with a white soft brush to smooth more or black to restore. The mask is computed at a 512px long edge and scaled up, so 4000×6000 images never stall.</p>
    </div>
  </div>
""")


PLUGIN_EN["surface-blur"] = dict(
    lede="""A plain Gaussian smears edges too. A bilateral filter weights each neighbour by both distance and colour similarity — flat skin is evened out while eyebrows, eyes and the hairline stay sharp. This is the classic Surface Blur family.""",
    body="""  <div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>What gets created</h3><span class="pill">one layer, masked</span></div>
      <pre><code>Surface Blur             group · pass-through (used when there is alpha)
 └─ Surface blur (masked) copy of the layer + bilateral filter + editable mask
    original layer (untouched, can be hidden)</code></pre>
      <p>The filter is <code>gegl:bilateral-filter</code>; edge preservation comes from the operator itself, no blemish detection needed. The mask defaults to a YCrCb skin selection: only skin is smoothed, the background is left alone. Switch to Whole layer in the dialog if needed.</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>Radius and edge protection</h3></div>
      <p><b>Radius</b> sets how wide the smoothing reaches. <b>Edge protection</b> (0–100, default 8) controls how strongly colour differences block the blur: larger keeps harder edges and pores; at 0 it degrades to a plain Gaussian and smears edges too.</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>Skin only / whole layer</h3></div>
      <p>Skin only uses the skin selection to protect the background — the safest choice for portraits. For detail outside skin tones (still life, grey backgrounds), switch to Whole layer: the mask goes fully white, then paint black over anything to protect.</p>
    </div>
  </div>

  <div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>How it differs from the other three</h3></div>
      <p>Channel smooth and smart smooth first build a "where to smooth" mask and then blur — good for spot blemishes. Surface blur relies on edge-aware smoothing and evens out a whole area — better for broad tone evening and pore reduction. All four share <code>Retouch → Classic</code> and can be stacked.</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>Keep editing</h3><span class="pill">512 work size</span></div>
      <p>Change radius and edge protection in the layer's filters; paint the mask with a white soft brush to smooth more or black to restore. The skin mask is computed at a 512px long edge and scaled up, so 4000×6000 images never stall.</p>
    </div>
  </div>
""")

PLUGIN_EN["texture-restore"] = dict(
    lede="""Over-smoothed skin looks like plastic. Texture Restore adds the fine texture back through a mask: small-amplitude pores return, large blemishes stay suppressed — the skin has texture without the spots coming back.""",
    body="""  <div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>What gets created</h3><span class="pill">two layers, two masks</span></div>
      <pre><code>Texture Restore          group · pass-through (used when there is alpha)
 ├─ 3 · Texture (fine)    grain merge · opacity = texture amount
 │                        high-pass filter + amplitude mask
 ├─ 2 · Smooth (tone)     Gaussian blur + skin mask
   original layer (untouched, can be hidden)</code></pre>
      <p>The smooth layer evens out tone; the texture layer brings detail back. Both filters are non-destructive and both masks can be painted.</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>Why blemishes stay away</h3></div>
      <p>The texture mask filters by detail amplitude: the difference between the image and its own blur. Below the <b>pore ceiling</b> detail is kept in full; above the <b>blemish cutoff</b> it is suppressed, with a smooth ramp between. Red spots and dark marks are blocked while pores and fine lines pass.</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>What the two radii do</h3></div>
      <p><b>Smoothing radius</b> sets the scale of tone variation removed; <b>detail radius</b> sets how fine the restored texture is and should be much smaller. Texture amount (0–100) is simply the texture layer's opacity: 0 is pure smoothing, 100 restores all fine detail.</p>
    </div>
  </div>

  <div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>How it differs from frequency separation</h3></div>
      <p>Frequency separation splits the image into two layers that still recombine to the original — good for manual detail work. Texture Restore is a one-click finish: smooth first, then add fine texture back, specifically to fix the plastic look. Both live in <code>Retouch → Classic</code>.</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>Keep editing</h3><span class="pill">512 work size</span></div>
      <p>Adjust opacity on the layer, the Gaussian and high-pass filters in the layer's filter stack, and paint either mask with a white soft brush for more texture or black to restore. Masks are computed at a 512px long edge and scaled up, so large images never stall.</p>
    </div>
  </div>
""")

PLUGIN_EN["three-band"] = dict(
    lede="""Frequency separation has two layers; three-band adds a middle band just for "where is light and where is shadow". Colour and pores live on separate layers, so fixing lighting never disturbs them. The three layers recombine exactly to the original.""",
    body="""  <div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>What gets created</h3><span class="pill">three layers, identity</span></div>
      <pre><code>Three-band Separation   group · pass-through (used when there is alpha)
 ├─ 3 · High (detail)     grain merge
 ├─ 2 · Mid (light/shade) grain merge · neutral grey base
 ├─ 1 · Low (tone)        normal
   original layer (untouched, can be hidden)</code></pre>
      <p>Low L = Gaussian blur (large radius), mid M = 0.5 + blur (small radius) − L, high H = 0.5 + original − blur (small radius). Two grain merges subtract 0.5 each, so L + M + H − 1 returns the original exactly.</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>The mid layer is the key</h3></div>
      <p>The mid layer is neutral grey and looks flat on its own. Paint with a soft white brush to lighten, black to darken — you change local light and shade, not colour. Clean up the forehead, cheekbones and eye sockets here while the low layer's colour and the high layer's pores stay untouched.</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>What the two radii do</h3></div>
      <p><b>Tone radius</b> (large) sets the low/mid boundary: larger pushes more into the tone layer. <b>Detail radius</b> (small) sets the mid/high boundary: smaller leaves more pores in the high layer. To change radii, run the plugin again.</p>
    </div>
  </div>

  <div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>How it differs from frequency separation</h3></div>
      <p>Two layers are enough for many jobs, but colour and lighting share the same low layer. Three-band separates them: low for colour, mid for light and shade, high for texture — handier when retouching portrait lighting. All three live in <code>Retouch → Classic</code>.</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>Skin only</h3><span class="pill">strict identity</span></div>
      <p>By default a YCrCb skin selection is used: outside skin the three bands degrade to original / mid-grey / mid-grey, so the composite is still the original and the background is untouched. Switch to whole layer for still life or grey backgrounds.</p>
    </div>
  </div>
""")

PLUGIN_EN["highpass-sharpen"] = dict(
    lede="""A steadier classic sharpen than USM: it pushes local contrast on edges only and leaves flat areas untouched. The default mask protects already-smoothed skin and limits sharpening to features, hair and clothes.""",
    body="""  <div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>What gets created</h3><span class="pill">one layer, masked</span></div>
      <pre><code>High-pass Sharpen        group · pass-through (used when there is alpha)
 └─ Sharpen (high pass + mask) copy + high-pass filter
                              overlay / soft light + editable mask
   original layer (untouched, can be hidden)</code></pre>
      <p>The high-pass layer is <code>gegl:high-pass</code> (contrast 2): plain mid-grey plus local breaks. In overlay mode mid-grey is identity — flat areas with no high frequency stay completely unchanged, only edges gain contrast.</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>Why protect skin</h3></div>
      <p>Skin has already been smoothed; sharpening it drags pores and blemishes back. The mask defaults to 1 minus the skin selection: skin is blacked out (protected) while features, hair and clothes stay white (sharpened). Turn off Protect skin for whole-layer sharpening.</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>Radius and mode</h3></div>
      <p><b>Detail radius</b> sets fineness: 1–2 px sharpens lashes and hairs, 3–5 px sharpens contours. <b>Overlay</b> is strong, <b>soft light</b> is gentler — switch for delicate skin or if white halos appear. Opacity is the sharpening strength, typically 30–70%; higher causes halos.</p>
    </div>
  </div>

  <div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>The last step of the retouch chain</h3></div>
      <p>Smoothing → frequency separation for tone → three-band for lighting → texture restore → <b>high-pass sharpen</b>: the portrait retouching chain is complete. Sharpening goes last so the skin smoothed earlier is not brought back.</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>Keep editing</h3><span class="pill">512 work size</span></div>
      <p>Change radius and mode in the layer's filters, strength via layer opacity; paint the mask with a white soft brush to sharpen more or black to restore. The skin mask is computed at a 512px long edge and scaled up, so large images never stall.</p>
    </div>
  </div>
""")

PLUGIN_EN["split-tone"] = dict(
    lede="""Tint shadows with one colour and highlights with another, blending smoothly in between. The classic recipe is teal shadows and warm-orange highlights — the source of the cinematic look.""",
    body="""  <div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>Two colour wheels</h3><span class="pill">Live filter</span></div>
      <pre><code>Shadow hue / strength   dark parts only (luma &lt; 0.30)
Highlight hue / strength  light parts only (luma &gt; 0.70)
Balance -100..100      both splits shift; positive favours highlights
Blending 0..100        softness of the split; 50 feels like Lightroom</code></pre>
      <p>Luma is Rec.709 in the gamma domain, with a <code>smoothstep</code> fade
         between the two splits. Tinting keeps the pixel's own value:
         tint = HSV(wheel hue, 1, current V), mixed in at strength/100 × band weight.
         So it <b>changes colour only, never lightness</b> — blacks stay black and
         whites stay white.</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>Built on our own operator</h3></div>
      <p>The engine is the shadow / highlight wheels of
         <code>lb:color-grading</code>, with the midtone and global wheels pinned
         to zero. GIMP ships no split-toning operator of its own. The four
         controls are written straight into the filter config, so the preview
         and the result run identical code.</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>Editing</h3></div>
      <p>Reopening the dialog reads the values back from the existing filter.
         Output can be a live filter, baked into the layer, or copied to a new
         one. Mixing towards a complementary hue naturally desaturates (adds
         grey) instead of flipping around the colour ring — that is how a wheel
         physically tints a picture.</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>Note</h3></div>
      <p>Pure black and pure white cannot be tinted: same-value tinting means
         V=0 / 1 can only be black / white. That is correct behaviour, not a bug.
         To colour the extremes, open up the tonal range with curves first.</p>
    </div>
  </div>
""")

PLUGIN_EN["levels"] = dict(
    lede="""The classic Levels layout: three input boxes sitting on top of the histogram,
   two output boxes on top of the gradient strip, and the thing you drag is the small
   triangle along the histogram's bottom edge — <b>not a slider</b>. Built once for RGB,
   then spread across seven more colour spaces (Lab, LCh, HSL, HSB, HSI, HSY, CMYK):
   five fields per component, <b>8 menu entries</b> in all.""",
    body="""<div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>Five bands, all of them</h3><span class="pill">zero sliders</span></div>
      <p>Top to bottom: the <b>Preset</b> and <b>Channel</b> dropdowns; <b>Input Levels</b>,
         three equal-width boxes (black / grey / white) directly above the histogram; the
         <b>histogram</b> with three triangles along its bottom edge; <b>Output Levels</b>,
         two boxes, one left one right with a gap between; and a fixed black-to-white
         gradient strip with a triangle at each end.</p>
      <p>Values change two ways only: <b>drag a triangle</b>, or <b>type into a box</b>.
         Click anywhere on the histogram and the nearest triangle jumps there — that is
         exactly what Photoshop does. There is no slider anywhere in the dialog, and that
         is the most visible difference from a generic shell.</p>
      <p>The grey point's position solves for gamma: with
         <code>r = (mid − lo) / (hi − lo)</code>, then <code>gamma = −ln r / ln 2</code>.
         Dragging left shrinks r, raises gamma and brightens the picture — same direction as
         Photoshop. The black triangle is held one unit short of the white one and cannot
         cross it.</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>Why one layout covers eight spaces</h3><span class="pill">ranges as data</span></div>
      <p>All eight operators share the same shape: every component has
         <code>in_black / in_grey / in_white / out_black / out_white</code> as five doubles.
         Only two things differ — <b>how many components</b> and <b>their ranges</b>.</p>
      <p>So the dialog is written once (<code>plugin/_shared/levels_ui.py</code>) and each
         plug-in hands over a component table: operator name, menu label, property prefix,
         the bounds and defaults of the five fields, and which colour ramp the gradient
         strip should use. Switching space changes no UI code at all.</p>
      <p>RGB is the one exception: it has four groups (composite plus three channels), 20
         properties, on the same layout with its own property table.</p>
    </div>
  </div>

  <div class="dl primary-dl">
    <div class="dl-head"><h3>Eight spaces, eight sets of ranges</h3><span class="pill">copied from value_range</span></div>
    <div class="table-wrap"><table class="op-table">
      <thead><tr><th>Entry</th><th>Components</th><th>Range</th><th>Input black / white bounds</th></tr></thead>
      <tbody>
        <tr><td><b>Levels</b> (RGB)</td><td>composite · R · G · B</td><td>0…255</td>
            <td>the full 0…255</td></tr>
        <tr><td><b>Lab</b></td><td>L · a · b</td><td>L 0…100; a / b −128…127</td>
            <td>L: input black ≤ 95, input white ≥ 5; a / b: input black ≤ 120, input white ≥ −120</td></tr>
        <tr><td><b>LCh</b></td><td>L · C · H</td><td>0…100 / 0…132 / 0…360</td>
            <td>full span</td></tr>
        <tr><td><b>HSL · HSB · HSI · HSY</b></td><td>H · second · third</td>
            <td>H 0…360; the others 0…100</td><td>full span</td></tr>
        <tr><td><b>CMYK</b></td><td>C · M · Y · K</td><td>0…100</td><td>full span</td></tr>
      </tbody>
    </table></div>
    <p>That table is not a layout preference, it is <b>what the operators declare</b>. GEGL
       does not clamp a property that leaves its <code>value_range</code> — it
       <b>discards the whole filter and quietly falls back to defaults</b>. The dialog shows
       100, the picture does not move. That is why the regression reads
       <code>minimum</code> / <code>maximum</code> / <code>default_value</code> straight off
       the pspec and compares, instead of trusting constants written in the plug-in.</p>
  </div>

  <div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>Where the histogram comes from</h3><span class="pill">babl target formats</span></div>
      <p>Five of them can be asked for directly: <code>CIE Lab alpha float</code>,
         <code>CIE LCH(ab) alpha float</code>, <code>HSLA float</code>,
         <code>HSVA float</code>, <code>CMYK float</code>. Read the layer once in that format
         and the float components are the real distribution in that space.</p>
      <p><b>Not converted from RGB by hand</b>: Lab's D50 white point and CMYK's separation
         live inside babl, so a hand-rolled conversion would disagree with the operator and
         the histogram would point at a place the operator never goes.</p>
      <p>HSI and HSY have no babl format and must be computed: the formulas in
         <code>common/color-levels.h</code> — a cosine hue for HSI, six sectors plus Rec.601
         luma for HSY. Same header, same constants, so it matches the operator.</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>Bars take the component's colour</h3><span class="pill">one fill per bar</span></div>
      <p>A hue component draws as a rainbow: each bar takes the colour of the hue it sits at,
         so the spread is readable at a glance. Lab's a runs green-to-magenta, b runs
         blue-to-yellow, CMYK runs white-to-ink. Grey components stay monochrome.</p>
      <p>One cairo trap was hit here: collecting all 256 bar paths and calling
         <code>fill()</code> once uses only the <b>last</b> source, painting the whole block
         one colour. Each bar needs its own <code>set_source</code> and
         <code>fill</code>.</p>
    </div>
  </div>

  <div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>No thumbnail, still live</h3><span class="pill">temp copy</span></div>
      <p>There is no thumbnail panel, so the dialog is half the width — but it is
         <b>not blind editing</b>: on open it inserts a temporary copy above the layer
         with the same filter attached, and dragging a triangle rewrites only that copy's
         parameters, so the main canvas follows every frame.</p>
      <p>Closing or cancelling calls <code>remove_layer</code> on the copy; the original's
         pixels and filter stack are untouched. A copy rather than a filter on the original,
         because GIMP 3.2 has no <code>remove_filter</code> — once attached it cannot be
         taken off, and then cancel could not be a no-op.</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>Three traps</h3></div>
      <p><b>① Property-name case follows the C source.</b> GEGL properties are hyphenated at
         the GObject level, but the prefix keeps its case: Lab is <code>L-in-black</code>
         (capital L), LCh is <code>l-in-black</code>. Mix them up and every parameter name in
         the filter fails to match.</p>
      <p><b>② A range overrun discards the whole filter.</b> See the table above: not a
         clamp, a silent reset to defaults.</p>
      <p><b>③ CMYK is four channels, not RGB plus alpha.</b> Truncating the last column as
         alpha throws away the K plate entirely, and the black histogram stays empty.</p>
    </div>
  </div>

  <div class="dl primary-dl">
    <div class="dl-head"><h3>Tile all channels</h3><span class="pill">one checkbox</span></div>
    <p>A <b>Tile all channels</b> checkbox sits next to the Channel dropdown. Checked, every
       component gets its own small card (composite / R / G / B for RGB, one card per component
       for the component builds) with its own histogram, output gradient strip and a line of
       readouts — input black / grey / white and output black / white all written right there,
       so the black and white points of every channel can be compared without touching the
       dropdown.</p>
    <p>The cards are <b>directly draggable</b> just like the main panel: drag a triangle along
       the histogram's bottom edge, click the histogram, or drag the ends of the output strip to
       change that component — and it becomes the current one (a blue frame marks the active
       card, and the boxes above plus Preset / Auto / Reset follow). Unchecking returns to the
       original single-channel layout with every value kept.</p>
  </div>
  <p class="note">On a layer this is a <b>non-destructive filter</b>: parameters stay editable
     and the eye icon toggles it. Reopening the dialog reuses the existing filter rather than
     appending a second one (applying twice maps the result through the same curve again, which
     looks nothing like what the dialog showed). Masks and channels have no filter stack, so
     those two targets are written into pixels and undone with the undo history. Regressions:
     <code>check_levels_dialog.py</code> 62 assertions for the RGB build (layout, handles,
     gamma round-trip, handles blocking each other, presets touching only the current channel,
     Auto endpoints, live copy, no filter stacking) and <code>check_levels_family.py</code>
     186 for the seven component builds (property names against the operators, ranges and
     defaults, 256 non-empty histogram bins, switching components, clean teardown, 14 entries),
     and <code>check_tile_ui.py</code>, 96 assertions for the tiled view (checkbox off by default,
     per-card editing, blue frame follows the active card, values kept when switching back),
     the curve backdrop's histogram and grid sizes, the CMYK complementary gradients,
     per-component curve line colours, the colour picker, and Preview / Pick independence.</p>""")


PLUGIN_EN["agx"] = dict(
    lede="""The AgX idea from Blender and darktable: first pull the primaries in towards
   white (inset), run each channel through log exposure and an S-curve, then put the
   primaries back (outset). A per-channel curve bent on its own skews highlights
   towards one primary (bright red turns orange, bright blue turns purple); AgX lets the
   three channels mix a little first, so highlights roll off smoothly towards white,
   and hue restoration keeps the look closer to a filmic shoulder. Shipped as a live,
   non-destructive filter.""",
    body="""<div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>The pipeline in seven steps</h3><span class="pill">lb:agx</span></div>
      <p><b>1</b> Perceptual sRGB is decoded to linear RGB and multiplied by
         <code>2^exposure</code>.<br>
         <b>2</b> Multiply by the inset matrix (Blender AgX Log constants, interpolated
         between identity and full strength by Primaries insetting 0…100%); row sums are
         always 1, so greys stay put. Remember the inset hue.<br>
         <b>3</b> Per channel, log exposure
         <code>x = (log2(max(c/0.18, ε)) − black_ev) / (white_ev − black_ev)</code>,
         clamped to 0…1.<br>
         <b>4</b> Three-part curve: below the 18% pivot a scaled sigmoid (or power
         fallback) forms the toe; around the pivot a straight line of slope
         <code>contrast × range / 16.5</code>; above it the shoulder. The curve leaves
         18% mid-grey fixed (encoded 0.18^(1/2.2)).<br>
         <b>5</b> Look: saturation around Rec.709 luma in the encoded domain, then
         linearise with <code>pow(·, 2.2)</code>.<br>
         <b>6</b> Mix the inset hue back by Preserve hue 0…100% using the shortest arc,
         then multiply by the inverse of the inset matrix (outset).<br>
         <b>7</b> Encode to sRGB and blend linearly with the source by Strength; alpha
         is untouched.</p>
      <p>The curve formulas exist twice — in C (<code>ops/agx/agx.c</code>) and in the
         plug-in's Python (<code>eval_pixel</code>); the regression compares real pixels
         within 2 codes (measured 0.5).</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>Four presets</h3><span class="pill">strength untouched</span></div>
      <p><b>AgX Base</b>  contrast 2.4 · preserve hue 60% · primaries inset 100%<br>
         <b>Punchy</b>  exposure +0.08 EV · contrast 3.4 · saturation 115% · preserve hue 50%<br>
         <b>Smooth</b>  contrast 2.0 · preserve hue 100% · inset 35%<br>
         <b>Neutral</b>  contrast 2.6 · preserve hue 0% · inset 0% (plain per-channel curve)</p>
      <p>Presets only change tone / colour parameters and leave Strength alone; moving
         any slider turns the status line to "Custom".</p>
    </div>
  </div>

  <div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>Eight sliders and the real curve</h3><span class="pill">what you see is what you get</span></div>
      <p><b>Exposure</b> (±4 EV, applied before the curve) · <b>Contrast</b> (0.5…8, pivot
         slope) · <b>White / Black point</b> (EV relative to 18% grey) ·
         <b>Saturation</b> (0…200%) · <b>Preserve hue</b> (0…100%) ·
         <b>Primaries insetting</b> (0…100%) · <b>Strength</b> (0…100%, 0% is
         byte-identical to the original). Toe / shoulder power (curvature) are not in
         the dialog but travel in the state string and the live filter.</p>
      <p>The plot above shows the actual tone curve for the current settings (x: log
         exposure from black to white point; y: gamma-encoded output), with a dashed
         18% mid-grey line and a pivot dot — it follows every slider.</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>State string and invariants</h3><span class="pill">a1</span></div>
      <p>The parameter string is <code>a1 exposure white_ev black_ev contrast toe_power
         shoulder_power saturation preserve_hue primaries strength</code>; non-interactive
         runs take their settings from it. A grey input (r=g=b) comes out grey; with
         saturation 0 any colour comes out grey.</p>
      <p>Opening the dialog inserts a temporary copy above the layer and updates the
         canvas live; Apply attaches a live filter that the next run reads back and
         reuses (never a second one); alternatively the result can be baked into the
         layer. Registered in <code>edit_targets.py</code>, so "Edit as Plug-in" opens
         this dialog too.</p>
      <p><code>check_agx_ui.py</code> covers 88 checks: registration and menu, state
         string round-trip / clamping / preset matching, sRGB round-trip, inset × outset
         = identity, row sums of 1, all four curves monotonic through both ends and the
         18% pivot, grey-axis preservation, saturation 0 producing grey, highlights not
         clipped to pure white, real-pixel comparison across nine states within 2 codes,
         strength 0 byte-identical to the original, live filter attach / reuse / read-back
         / bake, dialog widgets in both directions / presets / reset / curve drawing /
         config prefill / filter taking precedence over config, property names and
         write-read round-trip, and non-interactive PDB with both filter and replace
         outputs.</p>
    </div>
  </div>""",
)


PLUGIN_EN["replace-color"] = dict(
    lede="""Photoshop's Replace Color: no selection to draw — give a sample colour and a
   fuzziness and the algorithm picks out similar colours by itself, then shifts only
   their hue / saturation / lightness. The selection is a perceptual distance in
   CIELAB (so greys and saturated colours behave alike) with a smoothstep edge.
   Shipped as a live, non-destructive filter that reads its values back.""",
    body="""<div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>The pipeline in four steps</h3><span class="pill">lb:replace-color</span></div>
      <p><b>1</b> Sample and pixel are decoded with the sRGB EOTF → linear sRGB →
         XYZ(D65) → CIELAB, and compared with the ΔE76 distance.<br>
         <b>2</b> Fuzziness <code>f</code>∈[0, 200] maps to an outer radius
         <code>tol = 2 + 0.40·f</code> (Lab units) and an inner radius
         <code>inner = 0.30·tol</code>: <code>d ≤ inner</code> fully selected,
         smoothstep between <code>inner…tol</code>, <code>d ≥ tol</code> untouched.
         At <code>f = 0</code> only near-identical colours are picked.<br>
         <b>3</b> Selected pixels go to HSL: <code>h += hue/360</code> (wrapping),
         <code>s *= 1 + saturation/100</code> (clamped 0…1), lightness moves
         proportionally towards white (positive) or black (negative),
         <code>l += (lightness/100)·(1−l)</code> or <code>·l</code>.<br>
         <b>4</b> Blend with the source by <code>weight × strength</code>; alpha is
         untouched. With hue / saturation / lightness all 0 the output is
         byte-identical to the input.</p>
      <p>The same formulas exist in C (<code>ops/replace-color/replace-color.c</code>)
         and in the plug-in's Python (<code>eval_pixel</code>); the regression compares
         real pixels within 2 codes.</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>The dialog</h3><span class="pill">live preview</span></div>
      <p><b>Sample colour</b> (swatch opens a colour chooser with an eyedropper) ·
         <b>Fuzziness</b> (0…200) · <b>Hue</b> (±180°) · <b>Saturation</b> (±100, −100
         is grey, +100 doubles) · <b>Lightness</b> (±100, −100 black / +100 white) ·
         <b>Strength</b> (0…100%, 0% leaves pixels untouched).</p>
      <p>The swatch strip above shows the sample colour on the left and its result
         after the current adjustments on the right, with hex values inside; the status
         line mirrors "sample → result · fuzziness".</p>
      <p>Opening inserts a temporary copy above the layer and updates the canvas live;
         Apply attaches a live filter that the next run reads back and reuses;
         alternatively the result can be baked into the layer. Registered in
         <code>edit_targets.py</code>.</p>
    </div>
  </div>

  <div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>State string and invariants</h3><span class="pill">r1</span></div>
      <p>The parameter string is <code>r1 sample_r sample_g sample_b fuzziness hue
         saturation lightness strength</code> (sample in sRGB-encoded 0…1);
         non-interactive runs take their settings from it. The sample colour itself
         gets full weight; colours far from the sample (ΔE beyond the outer radius)
         stay untouched; saturation −100 gives grey; lightness ±100 reaches black /
         white.</p>
      <p><code>check_replace_color_ui.py</code> covers 81 checks: registration and menu,
         state string round-trip / clamping, HSL round-trip, Lab white / black / grey,
         monotonic selection weight, identity and strength 0, full weight at the sample,
         distant colours untouched, hue ±180, saturation −100 to grey, lightness ±100 to
         black / white, real-pixel comparison across eight states within 2 codes,
         zero-adjustment and strength 0 byte-identical to the original, live filter
         attach / reuse / read-back / bake, dialog widgets in both directions / colour
         button / swatch pixels / reset / config prefill / filter taking precedence,
         property names and write-read round-trip, and non-interactive PDB with both
         filter and replace outputs.</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>How it differs from its neighbours</h3><span class="pill">Color / Grade</span></div>
      <p>Versus Hue/Saturation: that one selects fixed hue bands; here the centre of the
         selection is any sampled colour and fuzziness sets how soft the edge is — better
         for "recolour just this flower".</p>
      <p>Versus Color Range: that one outputs an alpha mask; this one changes the colours
         inside the selection directly, as a non-destructive live filter you can re-open
         any time.</p>
    </div>
  </div>""",
)

PLUGIN_EN["apply-image"] = dict(
    lede="""Photoshop's Image > Apply Image as a GIMP 3 plug-in: the source can be
    any layer / channel (Gray, R, G, B, Alpha, layer mask) of any open image, optionally
    inverted; pick a blend mode, opacity and scale / offset (Add and Subtract only),
    optionally mask it with a third image, and write back to the current layer or to a
    new grey layer.""",
    body="""  <div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>The four Photoshop sections</h3><span class="pill">Source / Blend / Mask / Result</span></div>
      <p>The dialog follows Photoshop's top-to-bottom order: <b>Source</b> (image · layer ·
         channel · Invert) → <b>Blend</b> (26 blend modes in Photoshop order · opacity ·
         Preserve Transparency · scale / offset) → <b>Mask</b> (Enable mask · source: Channel / Layer mask / Selection · Invert; Channel
         mode picks image / layer / channel, Layer mask mode lists every layer with a mask
         across the open images, Selection mode uses the active selection — with no
         selection the mask is fully white) →
         <b>Result</b> (target channel RGB / R / G / B / Alpha · output "Write to current
         layer" or "New grey layer").</p>
      <p>Mode names and order come straight from the same table the GEGL operator uses:
         Normal, Darken, Multiply, Color Burn, Linear Burn, Darker Color, Lighten, Screen …
         Luminosity, 26 in all, with Chinese display names taken from that table. Scale and
         offset are editable only for <b>Linear Dodge (Add)</b> and <b>Subtract</b> and grey
         out for every other mode.</p>
      <p><b>Preview</b>: three separate preview cards stacked on the right — <b>Channel
         preview</b> (source channel, after inversion), <b>Result preview</b> (computed
         result) and <b>Mask preview</b> (the actual mask after inversion once enabled, or
         an "Enable mask to preview" hint while disabled). Above them "Preview on canvas"
         is ticked by default — a temporary layer sits above the target layer and follows
         any control change after ~0.14 s; unticking the box or closing the dialog removes
         it without touching the real layer. All three refresh with the controls.</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>How this differs from the operator</h3><span class="pill">lb:apply-image</span></div>
      <p>The GEGL operator <code>lb:apply-image</code> is a <b>single-layer filter</b>: it
         only sees two channels of the same layer and lives in the filter stack. This
         plug-in is a <b>menu / PDB-level action</b>: sources and the mask may come from any
         open image or layer, the mask can point at any channel of a third image, and the
         result lands directly in pixels or in a new layer — none of which a single-layer
         filter can do.</p>
      <p>Both sides share one pixel formula (<code>common/blend.h</code> and
         <code>blend_kernel.py</code>, preferring the <code>blend_core.dll</code> accelerator),
         and the menu labels deliberately differ: the plug-in reads
         "Apply Image (UI)…", the operator just "Apply Image".</p>
    </div>
  </div>

  <div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>State, PDB and regression</h3><span class="pill">check_blend_ui.py</span></div>
      <p>Non-interactively, call the PDB procedure directly: channels and target channels
         are integers 0…5 / 0…4 and blend mode 2 = Multiply, 9 = Linear Dodge (Add),
         20 = Subtract (Photoshop order). <code>invert-source</code> and <code>mask-source</code>
         (0 channel, 1 layer mask, 2 selection) are appended at the end of the argument list
         so scripts passing positional arguments keep working.</p>
      <p><code>tools/check_blend_ui.py</code> covers: procedure registration and the
         "(UI)" label split, both menu_map links (plug-in vs operator page), Photoshop
         section order, defaults and control linkage, real pixels with an inverted source
         channel (Gray / Red / Blue), a non-interactive PDB run with
         <code>invert-source</code>, and the live preview (temp layer updates / toggle
         removal / cleanup on close, real layer untouched; right-hand vertical preview
         card, mask source list / selection handling and three separate preview areas
         (channel / result / mask); 119 checks in all).</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>Output and transparency</h3><span class="pill">pixels in place</span></div>
      <p>With Preserve Transparency ticked, transparent pixels stay untouched; at opacity 0
         nothing moves. Writing back edits the current layer once and is undone through
         GIMP's normal undo history.</p>
      <p>A new grey layer is inserted above the current one; choosing "Layer mask" as the
         source channel reads that layer's own mask, treating it as fully opaque when there
         is none.</p>
    </div>
  </div>""",
)

PLUGIN_EN["calculations"] = dict(
    lede="""Photoshop's Image > Calculations as a GIMP 3 plug-in: each of the two
    channel sources picks any layer and channel (Gray / R / G / B / Alpha / layer mask,
    each independently invertible) of any open image, blends them with 26 blend modes and
    opacity, optionally masks with a third image, and sends the result to a selection, a
    new alpha channel, a grey layer, or the layer's alpha.""",
    body="""  <div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>The five Photoshop sections</h3><span class="pill">Source 1 · Source 2 · Blend · Mask · Result</span></div>
      <p>Top to bottom like Photoshop: <b>Source 1</b> and <b>Source 2</b> each get
         "image · layer · channel · invert", independently switchable; <b>Blend</b> offers
         26 modes, opacity and scale / offset (editable for Add and Subtract only);
         <b>Mask</b> takes any channel of a third image and can be inverted; <b>Result</b>
         picks the destination (selection / new alpha channel / new grey layer / write to
         layer Alpha) and the range (whole layer / selection only), with a "Also load as
         selection" switch underneath.</p>
      <p>As in Apply Image, the blend-mode dropdown and names and the channel order come
         from the same table the GEGL operator uses.</p>
      <p><b>Preview</b>: three separate preview cards stacked on the right — <b>Channel
         preview</b> (Source 1 and Source 2 channels, each after inversion), <b>Result
         preview</b> (computed result) and <b>Mask preview</b> (the actual mask after
         inversion once enabled, or a hint while disabled). Above them "Preview on canvas"
         is ticked by default; a temporary layer above the target follows every control
         (selection / new-channel results are shown as a grey temp layer, layer Alpha as a
         copy of the target with the computed alpha). Untick or close the dialog and the
         temp layer is gone; the real layer is never touched.</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>How this differs from the operator</h3><span class="pill">lb:calculations</span></div>
      <p>The GEGL operator <code>lb:calculations</code> only blends two channels of one
         layer and writes back (good for the filter stack / LUT export); this plug-in can
         pull Source 1, Source 2 and the mask from different images and land the result as
         a selection or a new channel — the classic recipe being "multiply two channels into
         a selection, load it, and use it as a mask".</p>
      <p>Same formula: <code>common/blend.h</code> and <code>blend_kernel.py</code>
         (preferring <code>blend_core.dll</code>), checked to ≤2 codes in the regression.
         The plug-in menu label carries "(UI)" to distinguish it from the operator's
         "Calculations".</p>
    </div>
  </div>

  <div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>State, PDB and regression</h3><span class="pill">check_blend_ui.py</span></div>
      <p>Non-interactive arguments: each source has <code>sourceN-channel</code> (0 Gray,
         1 R, 2 G, 3 B, 4 Alpha, 5 layer mask), <code>invert-sourceN</code>,
         <code>sourceN-image</code> (-1 = this image) and <code>sourceN-layer</code>;
         <code>result</code> is 0 selection / 1 new channel / 2 grey layer / 3 layer alpha;
         <code>scope</code> 0 whole layer / 1 selection only; <code>load-selection</code>
         also loads the result as the selection.</p>
      <p><code>tools/check_blend_ui.py</code> covers: Photoshop section order, defaults
         (both sources Gray, Multiply, 100%, result selection), independent image switching
         per source, scale / offset and mask linkage, every collect() field, and the live
         preview (temp layer, inverted Source 1 thumbnail, layer-Alpha preview).</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>Choosing the result type</h3><span class="pill">downstream</span></div>
      <p><b>Selection</b>: the computed grey becomes the active selection — ready to paint
         or mask. <b>New alpha channel</b>: stored in the Channels dock for later loading.
         <b>New grey layer</b>: appears in the Layers dock as pixels. <b>Write to layer
         Alpha</b>: changes the current layer's transparency for knock-outs / fades.
         Ticking "Also load as selection" loads it once more after committing.</p>
      <p>In selection mode, "selection only" computes inside the existing selection and
         leaves the rest at 0; "whole layer" ignores the current selection.</p>
    </div>
  </div>""",
)


PLUGIN_EN["pixel-value-mask"] = dict(
    lede="""<b>First, the algorithm</b>: this is a <b>flood-level (waterline)</b> pixel-value
   mask builder. It borrows TK9 Multi-Mask's SOURCE → MASK → MODIFY → OUTPUT
   workflow and source categories, <b>but the core math is different from TK9</b>.
   Pixel values are treated as terrain height: black point = water start, white
   point = water end, feather = smoothstep slope along the shore. Everything below
   black is 0, everything above white is 1. TK9's Lights / Darks series instead
   uses repeated Apply Image → Multiply self-intersection (<code>Ln = x^n</code>,
   <code>Dn = (1−x)^n</code>), continuous everywhere with no hard cutoff. Our
   Lights 1–3 / Darks 1–3 are only waterline approximations, not TK9's exact
   power curves. Both produce self-feathering pixel-value masks, but their
   response curves differ substantially — see the comparison table below.""",
    body="""<div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>Sources &amp; ranges (waterline)</h3><span class="pill">Mask</span></div>
      <p><b>Source</b> — luminosity (Rec709), red / green / blue channel, hue,
         saturation, vibrance, alpha. The source taxonomy follows TK9's idea.<br>
         <b>Presets</b> — full range, deep shadows, shadows, midtones, highlights,
         deep highlights, plus Lights 1–3 and Darks 1–3; or drag the black point,
         white point and feather sliders yourself.</p>
      <p><b>Curve</b> — ramp stretches only <code>black…white</code> to 0…255 and
         clips flat outside that waterline; band gives a trapezoid fading out at
         both ends. Feather blends <code>t·(1−soft) + smoothstep(t)·soft</code> to
         soften the shore. Strength and gamma tune contrast, and blur radius 0–8 px
         smooths the result.</p>
      <p>Source and Mask thumbnails update live, along with a temporary grayscale
         preview layer on the canvas; closing the dialog removes it without
         touching the original layer pixels.</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>Calculator &amp; output</h3><span class="pill">PDB</span></div>
      <p><b>Mask Calculator</b> — a second mask with its own source and range can
         be added, subtracted, intersected, unioned or differenced with mask A
         (the same idea as TK9's Mask Calculator).</p>
      <p><b>Output</b> — layer mask (replaces an existing mask), selection (via a
         temporary layer's alpha to avoid channel gamma drift), alpha channel, or
         a new grayscale layer.</p>
      <p><code>lb-plugin-pixel-value-mask(image, drawable, params, output)</code>
         takes space-separated <code>key=value</code> params, e.g.
         <code>source=luminosity mode=ramp black=0.5 white=1.0</code>;
         output is 0 layer mask / 1 selection / 2 channel / 3 new layer.</p>
      <p>The 69-check regression <code>tools/check_pixel_value_mask_ui.py</code>
         covers all 8 sources, curves and modifications, 6 combinations, 4 outputs,
         widget linkage and the non-interactive PDB.</p>
    </div>
  </div>

  <h3>How this differs from TK9 Multi-Mask</h3>
  <p>Using 50% gray (Zone V, source value x = 0.5) as a common yardstick: the TK9
     column lists its power formulas and measured values; this plugin's column is
     computed directly from <code>range_curve()</code> with each preset's parameters:</p>
  <div class="table-wrap"><table class="plug-table">
    <thead><tr><th>Item</th><th>This plugin: flood-level</th><th>TK9 Multi-Mask</th></tr></thead>
    <tbody>
      <tr><td><b>Core formula</b></td>
          <td><code>clamp((x−black)/(white−black))</code> mixed with smoothstep;
              flat 0 below <code>black</code>, flat 1 above <code>white</code></td>
          <td><code>Ln = x^n</code>, <code>Dn = (1−x)^n</code> (repeated Apply Image → Multiply),
              midtones <code>max(0, 1−x^n−(1−x)^n)</code> + Levels compression/expansion</td></tr>
      <tr><td><b>Low end</b></td>
          <td>Clean zero below the black point, with an explicit waterline</td>
          <td>No threshold, continuous everywhere, shadows keep a faint long tail</td></tr>
      <tr><td><b>Lights 1 / 2 / 3</b><br>(at 50% gray)</td>
          <td>0% / 0% / 0%<br>(black points 0.50 / 0.625 / 0.75 put mid-gray below the line)</td>
          <td>50% / 25% / 12.5%<br>(x, x², x³)</td></tr>
      <tr><td><b>Darks 1 / 2 / 3</b><br>(at 50% gray)</td>
          <td>~30% / 15% / 0%<br>(white points 0.75 / 0.625 / 0.50, then inverted)</td>
          <td>50% / 25% / 12.5%<br>((1−x), (1−x)², (1−x)³)</td></tr>
      <tr><td><b>Midtones</b><br>(at 50% gray)</td>
          <td>100%<br>(band 0.25…0.75 peaks at full value in the center)</td>
          <td>M1 24% / M2 50% / M3 84%<br>(higher number = wider mask, opposite to Lights)</td></tr>
      <tr><td><b>Preset meaning</b></td>
          <td>Moves a tonal window; Lights/Darks names are approximations only</td>
          <td>Level set by self-multiplication exponent n; L1 and D1 sum to exactly 1</td></tr>
    </tbody>
  </table></div>
  <p><b>Which to use</b>: the flood-level method is more intuitive when you want a
     clean "everything above / inside this tonal window" selection with exact black
     and white points. It is <i>not</i> an equivalent substitute for TK9's layered
     progressive-narrowing workflow where faint shadow weights matter. To reproduce
     TK9's exact power curves, replace <code>range_curve()</code> and switch the
     preset table to <code>L1–L6 / D1–D6 / M1–M3</code> exponents — the sources,
     calculator and four outputs can all be reused.</p>
  <p class="lb-dim">No affiliation: this project is unaffiliated with, unlicensed by and
     unendorsed by TK9 or its authors / publishers, and uses none of their code, scripts,
     actions, presets, icons or documentation; names appear for technical comparison only.</p>""",
)

PLUGIN_EN["blend-range-curve"] = dict(
    lede="""Inspired by Affinity's "Blend Ranges": an editable one-dimensional curve
   controls the visibility of the active layer's pixels — horizontal axis is the
   source tone, vertical axis is visibility. Photoshop's four Blend If sliders are
   just one polyline special case: given l1 / l2 / r1 / r2 the control points are
   <code>(0,0) → (l1,0) → (l2,1) → (r1,1) → (r2,0) → (1,0)</code>. In Smooth mode
   the shared curve kernel (Fritsch–Carlson monotone cubic Hermite) takes over,
   enabling multi-segment, asymmetric or midtone-lifting shapes the four sliders
   cannot express. This first release is <b>Source-only</b> (single curve) and
   evaluates the current layer alone, without a Target/underlying curve.""",
    body="""<div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>Curve editor</h3><span class="pill">Mask</span></div>
      <p><b>Source</b> — grey (Rec709 luminance), red / green / blue channel, alpha.<br>
         <b>Presets</b> — identity, Blend If sliders (linear / smooth), Lights 1–3,
         Darks 1–3, Midtones, shadows &amp; highlights: 11 presets; editing the
         curve switches to Custom.</p>
      <p><b>Mouse</b> — left-click empty space to add a point, drag to move X / Y;
         the two end points are locked to X = 0 / 1 and can only move vertically,
         while interior points are clamped between their neighbours to prevent
         fold-backs. Right-click an interior point to delete it. Up to 32 points,
         matching the curve operators' limit.</p>
      <p><b>Linear / Smooth</b> — linear mode is piecewise-linear interpolation,
         pointwise equivalent to the four Blend If sliders. Smooth mode calls
         <code>_shared/curve_math.py</code> <code>build()</code> / <code>sample()</code>,
         sharing the same algorithm as <code>common/curve.h</code> on the C side
         with a 1024-entry LUT.</p>
      <p>Source and Mask thumbnails update live along with a temporary grayscale
         preview layer on the canvas; closing the dialog removes it without
         touching the original layer pixels.</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>Modify, output &amp; scripting</h3><span class="pill">PDB</span></div>
      <p><b>Invert mask</b> flips the curve output vertically; <b>blur radius</b>
         0–8 px applies a separable box blur to soften the mask edges. Output
         goes to a <b>layer mask</b> (replaces an existing mask), <b>selection</b>
         (via a temporary layer's alpha to avoid channel gamma drift), <b>alpha
         channel</b>, or a <b>new grayscale layer</b>.</p>
      <p><code>lb-plugin-blend-range-curve(image, drawable, params, output)</code>
         takes space-separated <code>key=value</code>: <code>source</code> /
         <code>curve</code> / <code>smooth</code> / <code>invert</code> /
         <code>blur</code> / <code>preset</code>; <code>curve</code> is a
         semicolon-separated point string such as <code>0,0;0.5,0;1,1</code>, e.g.
         <code>preset=blend-if</code> or
         <code>source=red smooth=1 curve=0,0;0.6,0;1,1</code>.</p>
      <p>The 65-check regression <code>tools/check_blend_range_curve_ui.py</code>
         covers the four-slider↔polyline equivalence, smooth LUT parity with the
         shared kernel, 5 sources, 11 presets, 4 outputs, real GTK event chains
         (add / drag / locked endpoints / right-click delete), and the
         non-interactive PDB.</p>
    </div>
  </div>
  <div class="table-wrap"><table class="plug-table">
    <thead><tr><th>Form</th><th>Control points</th><th>Evaluation</th><th>Use case</th></tr></thead>
    <tbody>
      <tr><td>PS four sliders (linear)</td><td>6-point fixed polyline</td>
          <td>Piecewise linear</td>
          <td>Classic Blend If: shadow / highlight fade, protecting midtones</td></tr>
      <tr><td>Affinity-style smooth curve</td><td>2–32 editable points</td>
          <td>Fritsch–Carlson monotone cubic Hermite</td>
          <td>Multi-segment, asymmetric or midtone-lifting shapes</td></tr>
      <tr><td>vs. Pixel Value Masks</td><td>Y axis = visibility</td>
          <td>Same shared curve kernel</td>
          <td>Pixel Value Masks uses a flood-level + mask calculator; this is a single editable curve</td></tr>
    </tbody>
  </table></div>
  <p>Next step: add the Target (underlying layer) curve so
     <code>alpha = f(source tone) × g(target tone)</code> completes the dual-curve
     blend range.</p>
  <p class="lb-dim">No affiliation: this project is unaffiliated with, unlicensed by and
     unendorsed by Affinity, Adobe or the authors / publishers of the commercial
     plug-ins mentioned, and uses none of their code, UI artwork, icons or
     documentation; names appear only for functional category and published
     mathematical comparison.</p>""",
)

PLUGIN_EN["combo"] = dict(
    lede="""A TK9-Combo-style panel for GIMP: the everyday layer / selection / mask /
   transform / image / colour commands gathered into 55 one-click buttons. Each click
   acts on the current top-level layer or the whole image and forms one undo group,
   so Ctrl+Z steps back normally.""",
    body="""<div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>Six groups, 55 buttons</h3><span class="pill">Tools</span></div>
      <p><b>Layer</b> — duplicate, merge down, merge visible, flatten, new transparent
         layer, layer to image size, crop layer to selection, delete layer, raise /
         lower / to top / to bottom, lock alpha, opacity 50% / 100%.<br>
         <b>Selection</b> — all / none / invert, feather 8 px, grow / shrink 4 px,
         selection to channel, border 4 px, sharpen selection.<br>
         <b>Mask</b> — add white / black / selection mask, apply / delete / toggle mask,
         invert mask, mask to selection.<br>
         <b>Transform</b> — rotate 90° / 180° / 90° CCW, flip horizontal / vertical,
         scale layer 50% / 200%, clear layer.<br>
         <b>Image</b> — duplicate image, crop to selection, auto-crop, fit canvas to
         layers, copy visible, flip image horizontal / vertical, rotate image 90°,
         scale image 50%, convert to grayscale / RGB.<br>
         <b>Colour</b> — invert colours, desaturate, auto levels, equalize histogram.</p>
      <p>Every action is wrapped in <code>undo_group_start/end</code> and followed by a
         display flush, so the built-in Undo/Redo history works as usual. The panel
         stays open between clicks; a status line reports what just ran.</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>Scripting</h3><span class="pill">PDB</span></div>
      <p><code>lb-plugin-combo(image, drawable, action)</code> takes the same action key
         as the buttons (for example <code>duplicate-layer</code> or
         <code>mask-white</code>) in non-interactive mode. Image-level actions such as
         <code>flatten</code> and <code>duplicate-image</code> ignore the drawable.
         Top-level raster layers only — merge a group before using the panel.</p>
      <p>The 74-check regression <code>tools/check_combo_ui.py</code> covers all 55
         buttons, real layer / selection / mask / transform / image / colour effects,
         button clicks, and the non-interactive PDB.</p>
      <p class="lb-dim">No affiliation: this project is unaffiliated with, unlicensed by
         and unendorsed by TK9 or its authors / publishers. "TK9-Combo-style" names a
         workflow category only, not an official port or a free replacement.</p>
    </div>
  </div>""",
)

PLUGIN_EN["point-color"] = dict(
    lede="""The RAW editor's Point Color: pick one colour with the eyedropper and three
   independent range sliders decide which pixels are close enough in hue / saturation /
   lightness to count as the same colour; only those get shifted. The selection is a
   trapezoid window on each HSL axis (smoothness sets the edge softness) rather than a
   Lab sphere, and it ships as a live, non-destructive filter that reads its values
   back.""",
    body="""<div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>The pipeline in four steps</h3><span class="pill">lb:point-color</span></div>
      <p><b>1</b> Sample and pixel are converted to sRGB-encoded HSL (h / s / l in 0…1).<br>
         <b>2</b> Each axis gets an outer half width from its range <code>r</code>∈[0, 100]:
         <code>outer_h = 0.5·(0.04 + 0.96·r/100)</code> for hue and
         <code>outer = 0.04 + 0.96·r/100</code> for saturation and lightness; the inner
         half width is <code>inner = outer·(1 − smoothness/100)</code>. Weight is 1 up to
         inner, a smoothstep falloff to 0 at outer, 0 beyond. Hue uses the circular
         shortest distance; a near-grey sample (s &lt; 0.02) drops the hue axis.<br>
         <b>3</b> The three weights multiply. Selected pixels go to HSL:
         <code>h += shift_hue·0.005</code> (±100 maps to ±half a turn),
         <code>s *= 1 + shift_sat/100</code> (clamped 0…1), and lightness moves
         proportionally towards white (positive) or black (negative).<br>
         <b>4</b> Blend with the source by <code>weight × amount</code>; alpha is
         untouched. With all shifts 0 or amount 0 the output is byte-identical to the
         input.</p>
      <p>The same formulas exist in C (<code>ops/point-color/point-color.c</code>) and in
         the plug-in's Python (<code>eval_pixel</code>); the regression compares real
         pixels within 2 codes.</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>The dialog</h3><span class="pill">live preview</span></div>
      <p><b>Sample colour</b> (swatch opens a colour chooser with an eyedropper) ·
         <b>Range</b>: hue / saturation / lightness / smoothness (0…100 each) ·
         <b>Shift</b>: hue / saturation / lightness (±100 each) · <b>Amount</b>
         (0…100%, 0% leaves pixels untouched).</p>
      <p>The swatch strip above shows the sample colour on the left and its result
         after the current shifts on the right, with hex values inside; the status line
         mirrors "sample → result · range H S L".</p>
      <p>Opening inserts a temporary copy above the layer and updates the canvas live;
         Apply attaches a live filter that the next run reads back and reuses;
         alternatively the result can be baked into the layer. Registered in
         <code>edit_targets.py</code>.</p>
    </div>
  </div>

  <div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>State string and invariants</h3><span class="pill">p1</span></div>
      <p>The parameter string is <code>p1 sample_r sample_g sample_b range_hue range_sat
         range_light smoothness shift_hue shift_sat shift_light amount</code> (sample in
         sRGB-encoded 0…1); non-interactive runs take their settings from it. The sample
         colour itself gets full weight; with tight ranges distant colours stay untouched;
         saturation −100 gives grey; lightness ±100 reaches black / white.</p>
      <p><code>check_point_color_ui.py</code> covers 80 checks: registration and menu,
         state string round-trip / clamping, HSL round-trip, the trapezoid window per
         axis, selection weight, grey sample dropping the hue axis, identity and amount 0,
         full weight at the sample, distant colours untouched, hue ±100 half a turn,
         saturation −100 to grey, lightness ±100 to black / white, real-pixel comparison
         across eight states within 2 codes, zero shifts and amount 0 byte-identical to
         the input, live filter attach / reuse / read-back / bake, dialog two-way sync /
         colour button / swatch pixels / reset / config prefill / live filter precedence,
         property names and write-read round-trip, non-interactive PDB filter and replace
         outputs.</p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>How it differs from neighbours</h3><span class="pill">Color / Grade</span></div>
      <p>Versus Replace Color: that one draws a single Lab sphere from fuzziness; this one
         sets a range on each of hue / saturation / lightness, closer to the RAW-editor
         intuition of "only touch this patch of red".</p>
      <p>Versus Hue/Saturation: that one uses eight fixed hue bands; here the selection
         centre is any sampled colour and the saturation and lightness ranges can be
         narrowed independently.</p>
    </div>
  </div>""",
)
