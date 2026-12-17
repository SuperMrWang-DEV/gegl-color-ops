---
name: HSI Curves
blurb: Curves on H, S and I — the image-analysis model whose intensity is the mean of the three channels, computed directly in RGB.
---

Menu: `SuperMrWang → Curves → HSI → HSI Curves` (a filter op)

## Overview

One curve per HSI component (hue, saturation, intensity). HSI is the model
image analysis likes: **I is the mean of the three channels**, closer to "how
bright is this patch" than HSV's max; S is `1 − min/I`; hue uses the cosine
definition. babl has no HSI, so the operator works per pixel on
`R'G'B'A float` using `lb_cl_rgb_to_hsi` / `lb_cl_hsi_to_rgb` from
`common/color-levels.h` — the same basis as `lb:hsi-levels`.

## Colour space

| Component | Range | Definition |
|---|---|---|
| H | 0–360° | cosine form, `360−H` when B>G; **circular**, uses an offset curve (0.5 = no shift) |
| S | 0–100% | `S = 1 − min(R,G,B)/I` |
| I | 0–100% | `I = (R+G+B)/3` |

## Parameters

One string argument, `curves`, split into components by `|`, each holding `x,y`
control points:

```
curves="H 0,0.5 1,0.5|S 0,0 0.85,0.52 1,0.7|I 0,0 0.5,0.6 1,1"
```

- Coordinates are always normalised to 0…1; the operator does the physical mapping.
- An omitted component stays unchanged (a circular one stays at zero shift).
- Missing ends are filled with `(0,0)` / `(1,1)`; duplicate `x` keeps the last
  point; a bad token is skipped; fewer than two points falls back to identity.

## Notes

- **Grey (S=0) has no hue**: the hue curve skips those pixels.
- **The inverse can leave the gamut**: with I near 1 and a large S the channels
  can exceed 1 and are clipped to `[0,1]` as sRGB.
- **Transparent pixels pass through**: alpha ≤ 0 is left untouched.

## Regression

`tools/check_curves.py`: identity, semantic direction, no overshoot, alpha,
parse tolerance, and a point-by-point parity check against the Python reference
(≤2 codes).

```bash
python tools/check_curves.py
gegl in.png -o out.png -- lb:hsi-curves curves="I 0,0 0.5,0.6 1,1"
```
