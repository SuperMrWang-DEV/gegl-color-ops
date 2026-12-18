---
title: Four lanes of GIMP 3 plug-ins, and the cell nobody filled
date: 2026-12-07
lede: To find out whether anyone had built our 58 operations first, I went through GitHub and Bilibili. The field is more crowded than expected — and emptier than expected, in the places nobody wants to touch.
tags: Ecosystem, Differentiation, GIMP 3
cover: assets/blog/four-lanes-of-gimp3-plugins/lanes.png
---

The previous post was a cross-check against one person (sandbranch's Black & White and Blend If). This one zooms out: the whole GIMP 3 plug-in ecosystem, and where we sit in it.

A disclaimer first: this repository has 2 stars and was created in November 2026. What follows is not looking down, it is finding the road.

![Four of our plug-in dialogs](../assets/blog/four-lanes-of-gimp3-plugins/lanes.png "Four representative dialogs on our side: top-left Color Equalizer (three strips × 8 nodes), top-right HSL 8 Bands, bottom-left Black & White six weights, bottom-right Mesh Warp")

## Lane one — native C operations: sandbranch

The most systematic player. Twenty-six GIMP repositories, all `GEGL_OP_*` operations, non-destructive, saved inside XCF:

- `gegl-adjustments` — Selective Color, Black & White, Blend If, Luminosity Mask
- `gegl-presence` — Clarity / Texture / Dehaze / Whites & Blacks, the Camera Raw set
- `gegl-equalizers` — Saturation Equalizer, Advanced USM
- `gegl-lut` — .cube / .3dl / Hald CLUT
- `gegl-photo-restore`, `gegl-underwater`, `gegl-wavelet`, `gegl-depth-blur`, `gegl-control-points`
- `gimp-auto-perspective` — automatic correction, still WIP
- `gimp-layerfx`, `gimp-pixel-scale`, `gimp-lqr-tng`, `gimp-fusion`, `gimp-forensics`

His engineering discipline is a notch above the community average: every repo has `docs/`, prior-art research, and links to upstream GIMP issues. `photoshop-gaps.md` in `gimp-devtools` — forty-eight thousand characters — scores every Photoshop feature as do / skip / why-not. That document saved me half of this survey.

## Lane two — warping: hexsian

The lane I missed last time. Both repos are from September–October 2026:

- `puppet-warp-gimp` — real ARAP, five deformation modes (including rigid, organic and a Hybrid ASAP solver), per-pin taper, depth, rotation and scale, A/B/C snapshots, JSON presets, plus a C 1:1 viewport compositor (AVX2 + OpenMP + mipmaps)
- `gimp-mesh-warp` — a fork of `bunnywaffle/gimp-mesh-warp` adding NDE, fifteen Photoshop warp presets (Arc, Bulge, Twist…), and a Gaussian RBF pin mode

The code volume is startling: `puppet-warp.py` is 158 KB, `puppet-warp.c` 98 KB, `arap_grid.c` 43 KB. **On features, both of our warp tools are covered.** Parameter density, preset count, real-time preview — all his.

The difference is elsewhere. He optimises for feel; we optimise for verification. Our ARAP uses a 48-node grid, hard pin constraints and a 0.06 weak anchor (without it the whole mesh rotates rigidly by a median of 44 px), and every one of those choices has an assertion watching it. His viewport compositor is lovely; I could not find tests for it.

## Lane three — the filter factory: LinuxBeaver

The main repo, `Gimp_Layer_Effects_Text_Styler`, has 113 stars, followed by a string of `GEGL-GIMP-PLUGIN_*` repos: Custom Bevel, Glossy Balloon, Old Photo, Advance Emboss, Vector Layers, Frame.

The shape is one plug-in per effect, `GEGL_OP_META` chaining nodes, no shared parameter layer. Fast to ship, pleasant names; the cost is a near-duplicate boilerplate in every repo. Our Tricks recipes go the other way: one framework, recipes as data.

## Lane four — AI: ComfyUI and matting

The hottest cell, and the one that needs us least:

- `openfill` 378 stars — generative fill, object removal, generative expand
- `gimp-comfy-tools` 138 stars — two-way ComfyUI tooling
- `gimp_comfyui` 35 stars — live round trip
- Three matting plug-ins: `withoutbg-gimp` 26, `gimp3-rembg-plugin` 13, `ai-remove-background-g3` 8

Our ComfyUI integration (launcher plus matting) is merely "it works" here. Not a lead.

## Where we collide

- **Selective Color, Black & White, Blend If** — all three in sandbranch. The first two are cross-checked to 6.18e-07; Blend If differs only in the grey coefficients (0.3/0.59/0.11 vs Rec.601)
- **Puppet warp, mesh warp** — hexsian goes deeper
- **Layer styles** — LinuxBeaver ships effects, sandbranch's `layerfx` ports the original; ours is a dialog that shows 74 properties conditionally. Different shape, same ground
- **Dither** — `xavatu/gimp_dithering_plugin` (C), `s-dsds/gimp-palette-quantize`, `4LT/quantize`. All single-purpose; none does ten kernels across three colour modes
- **Lab curves** — exactly one hit, `aur-archive/gimp-plugin-lab-curves`, and it is an AUR packaging shell

## The cells that are empty

The searches that returned nothing are more interesting:

- **Vanishing points / perspective**: `gimp vanishing` returns **zero repositories**. sandbranch's auto-perspective is still WIP. Our derivation — three mutually perpendicular directions form a triangle whose orthocentre is the image centre — has no second implementation.
- **Refine mask**: one layer-mask filter from LinuxBeaver, no standalone panel. Our `refine-mask` (snapping propagated to ±radius, edge colour removed along the alpha gradient) has no competitor either.
- **Filter stack graph**: sandbranch explicitly files it under "considered and not ranked", on the grounds that it would be a large standalone project. He left one hint — `gegl:gegl` already takes a graph string. I tested it on GIMP 3.2: it exists at the CLI level (`gegl --exists gegl:gegl` returns 0; the property is a chained `op key=value` string), but `Gimp.DrawableFilter` refuses it — it is a hidden operation, same as `gegl:posterize`. So "use `gegl:gegl` instead of a graph editor" does not hold inside GIMP. The cell is genuinely empty.
- **Chinese-language content**: see below.

## The Bilibili picture

Eight keyword searches, one consistent result:

- The top video is still **125k** plays — an 85-minute GIMP compilation
- Search "GIMP 3": the best is **4,131** (a two-minute version overview); the one video actually explaining what changed has **1,842**
- Search "GEGL": **zero** relevant results
- Search "GIMP puppet warp": everything is Photoshop or literal physics; not one video on GIMP's own warp workflow
- The charts are dominated by one channel re-uploading GIMP 2.10 tutorials

In other words: **the Chinese-speaking world has essentially nothing on GIMP 3 + GEGL + plug-in development.** Not because nobody watches — because nobody tells.

## Conclusion

The field is crowded in four places: ports of Photoshop adjustments, single-effect filters, AI round trips, batch processing. The empty places are equally clear: geometry and perspective, mask refinement, visualisation, and all of the Chinese-language content.

So our position should not be "more sliders". That fight is already lost to hexsian. It should be **verifiability**: every operation has regression assertions, every formula has a source, every number can be reproduced. Those 5,431 assertions are not decoration — they are the one thing in this repository nobody else can be bothered to copy.

One footnote: `pictonode`, a node-based image editor from 2018, has shut its site down. People have tried "node-based" before and it did not stick. That does not mean don't build it — it means answer "why does it work this time" first.
