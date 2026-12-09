---
name: HSY Triple Extract
blurb: Packs HSY chroma, Rec.601 luma and hue into one data image — luma is not max, and no GIMP component mode carries it.
---

Menu: `Colors → SuperMrWang → Component → HSY Triple Extract` (a filter op)

## Overview

Packs an image into **one data image**: `R = chroma`, `G = luma`, `B = hue/360`,
all 0…1. Alpha is always 1.

```
input ── lb:hsy-dual ──> (R=C, G=Y, B=H/360)
            │
            ├── S curve (red)
            ├── Y curve (green)
            ├── H curve (blue)
            ▼
     lb:hsy-compose ──> real colour
```

## The three components

| Component | Definition | Range |
|---|---|---|
| H | six-sector parametric angle, 0° red, the same angle as HSV / HSL | 0–360° |
| S | raw chroma `C = max − min`, **not divided by V** | 0–1 |
| Y | `0.30R + 0.59G + 0.11B` (Rec.601 luma) | 0–1 |

This is the fourth column of the appendix table in *The Basic Principles of Colour
Point Movement and its Photoshop Implementation*, and the only reason HSY deserves
its own entry: **Y is not V**.

```
pure red   (1,0,0)   V = max = 1.00   Y = 0.30
pure yellow(1,1,0)   V = max = 1.00   Y = 0.89
pure blue  (0,0,1)   V = max = 1.00   Y = 0.11
```

Three colours with identical HSV value differ by a factor of eight in luma. A V curve
therefore blows the yellows before it touches the blues; a Y curve moves by perceived
brightness.

## Why all three share one image

None of GIMP's component blend modes can carry these:

```
Y = 0.30R + 0.59G + 0.11B   HSV's V = max          ✗
S = C (raw chroma)          HSV's S = C/V          ✗
H = parametric angle        same angle, but "HSV hue" mode keeps HSV's S and V,
                            so rotating hue drags C and Y along   ✗
```

The hue case is the subtle one: the angle really is the same, so wiring the hue layer
to "HSV hue" mode looks right. But that mode preserves V and S, while HSY preserves C
and Y — and V and Y are far apart on real images, so the luma drifts as soon as the
hue moves. All three curves therefore live on the red / green / blue channels of one
data image, and `lb:hsy-compose` recomputes the colour from all three.

## Input and output

| | Format | Meaning |
|---|---|---|
| input | `R'G'B'A float` | the filter stack's encoding-domain buffer |
| output | `R'G'B'A float` | **the numbers are data, not colour**: 0.85 / 0.45 / 0.583 = C 85%, Y 45%, hue 210° |

The conversion lives in `common/color-levels.h` (`lb_cl_rgb_to_hsy` /
`lb_cl_hsy_to_rgb`), shared with `lb:hsy-compose`, `lb:hsy-levels` and the HSY column
of `lb:component-observe`.

Alpha is written as 1 unconditionally: a component layer has to be opaque, and
transparency belongs on a group mask.

## Verification

`tools/check_hsy.py`: the `dual → compose` identity round trip is **0.0001 codes** on
a 32-bit float image and **0.499 codes** on 8-bit (quantisation only). All three
channels match an independent Python reference pixel for pixel (≤0.05 codes), across
all six sectors.

## Notes

- The output is a data image — **do not read it as a photo**.
- It is only meaningful together with `lb:hsy-compose`.
- Plug-in entry: `SuperMrWang → Curves → HSY → HSY Split (Curves) · single`.
