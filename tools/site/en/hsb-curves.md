---
name: HSB Curves
blurb: Curves on H, S and B (brightness) — HSB is the same model as HSV, with B as value.
---

Menu: `SuperMrWang → Curves → HSB → HSB Curves` (a filter op)

## Overview

One curve per HSB component (hue, saturation, brightness). **HSB is the same
model as HSV** (B is V); this operator uses the same babl `HSVA float` basis as
`lb:hsv-curves`, with the component names and menu entry kept separate for
people who look for HSB.

## Colour space

Works directly in babl's `HSVA float`; **babl keeps HSVA in 0…1**, not
0–360 / 0–100.

| Component | Range | Notes |
|---|---|---|
| H | 0…1 | hue, **circular**, uses an offset curve (0.5 = no shift) |
| S | 0…1 | saturation |
| B | 0…1 | brightness (value, HSV's V) |

## Parameters

One string argument, `curves`, split into components by `|`, each holding `x,y`
control points:

```
curves="H 0,0.5 1,0.5|S 0,0 0.85,0.52 1,0.7|B 0,0 1,1"
```

- Coordinates are always normalised to 0…1; the operator does the physical mapping.
- An omitted component stays unchanged (a circular one stays at zero shift).
- Missing ends are filled with `(0,0)` / `(1,1)`; duplicate `x` keeps the last
  point; a bad token is skipped; fewer than two points falls back to identity.

## Notes

- **Ranges follow babl's internal units**: HSVA is 0–1 internally.
- **Grey (S=0) has no hue**: the hue curve skips those pixels.
- **Transparent pixels pass through**: alpha ≤ 0 is left untouched.

## Regression

`tools/check_curves.py`: identity, semantic direction (matches HSV), no
overshoot, alpha, parse tolerance and Python parity.

```bash
python tools/check_curves.py
gegl in.png -o out.png -- lb:hsb-curves curves="S 0,0 0.85,0.52 1,0.7"
```
