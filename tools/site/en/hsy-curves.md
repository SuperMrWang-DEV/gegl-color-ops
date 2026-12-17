---
name: HSY Curves
blurb: Curves on H, S and Y — hue, raw chroma and Rec.601 luma, computed directly in RGB.
---

Menu: `SuperMrWang → Curves → HSY → HSY Curves` (a filter op)

## Overview

One curve per HSY component (hue, chroma, luma). HSY is the hue-family space
whose lightness is **perceptual luma**: H uses the same six-sector angle as
HSV / HSL, S is the raw chroma `max − min`, and Y is
`0.30R + 0.59G + 0.11B` (Rec.601). babl has no HSY, so the operator works per
pixel on `R'G'B'A float` using `lb_cl_rgb_to_hsy` / `lb_cl_hsy_to_rgb` from
`common/color-levels.h` — the same basis as `lb:hsy-levels`.

## Colour space

| Component | Range | Definition |
|---|---|---|
| H | 0–360° | six-sector angle, red at 0°; **circular**, uses an offset curve (0.5 = no shift) |
| S | 0–100% | `C = max(R,G,B) − min(R,G,B)`, raw chroma |
| Y | 0–100% | `0.30R + 0.59G + 0.11B` (Rec.601 luma) |

## Parameters

One string argument, `curves`, split into components by `|`, each holding `x,y`
control points:

```
curves="H 0,0.5 1,0.5|S 0,0 0.85,0.52 1,0.7|Y 0,0 0.5,0.6 1,1"
```

- Coordinates are always normalised to 0…1; the operator does the physical mapping.
- An omitted component stays unchanged (a circular one stays at zero shift).
- Missing ends are filled with `(0,0)` / `(1,1)`; duplicate `x` keeps the last
  point; a bad token is skipped; fewer than two points falls back to identity.

## Notes

- **Grey (S=0) has no hue**: the hue curve skips those pixels.
- **Y differs from HSV's V**: pure red has V=1 but Y=0.30.
- **The inverse clamps the black floor m ∈ [0, 1−C]** when the curves push data
  out of the cube; Y follows there — that is the gamut edge, not an error.
- **Transparent pixels pass through**: alpha ≤ 0 is left untouched.

## Regression

`tools/check_curves.py`: identity, semantic direction, no overshoot, alpha,
parse tolerance, and a point-by-point parity check against the Python reference
(≤2 codes).

```bash
python tools/check_curves.py
gegl in.png -o out.png -- lb:hsy-curves curves="Y 0,0 0.5,0.6 1,1"
```
