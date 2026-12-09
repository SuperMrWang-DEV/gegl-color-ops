---
name: HSY Levels
blurb: Levels on H, S and Y — the hue-class model whose brightness is Rec.601 luma, so yellow and blue no longer share a value.
---

Menu: `Colors → SuperMrWang → Tone → HSY Levels` (a filter op)

## Overview

Independent levels for H, S and Y. HSY is the only hue-class model here whose
brightness is perceived luma: H is the same six-sector parametric angle as HSV / HSL,
S is the raw chroma `max − min`, and Y is `0.30R + 0.59G + 0.11B` (Rec.601).

The difference from HSV is not in the hue but in the other two components:

```
                  HSV                HSY
pure red   (1,0,0)   S=1.00 V=1.00    S=1.00 Y=0.30
pure yellow(1,1,0)   S=1.00 V=1.00    S=1.00 Y=0.89
pure blue  (0,0,1)   S=1.00 V=1.00    S=1.00 Y=0.11
dark red  (.5,0,0)   S=1.00 V=0.50    S=0.50 Y=0.15
```

Two things follow:

1. **V does not distinguish colours; Y does.** Red, yellow and blue are all "value 1"
   in HSV and 0.30 / 0.89 / 0.11 in HSY. Pulling highlights down with a V curve blows
   the yellows while the blues have not moved; a Y curve moves by perceived brightness.
2. **S is not normalised by brightness.** HSV calls that dark red "100% saturation";
   HSY calls it 50%, because its absolute chroma is only 0.5.

## Colour space

| Component | Range | Definition |
|---|---|---|
| H | 0–360° | six-sector parametric angle, 0° red, same as HSV / HSL |
| S | 0–100% | `C = max(R,G,B) − min(R,G,B)`, raw chroma |
| Y | 0–100% | `0.30R + 0.59G + 0.11B` (Rec.601 luma) |

The inverse is closed-form: H picks the sector and the middle-channel interpolation
`t`, `m = Y − C·w` gives the black level, and the channels are laid out by sector (the
six values of `w` are listed on the `lb:hsy-compose` page). Because the three Rec.601
weights sum to one, `m ↔ Y` is an affine bijection and the identity parameters restore
the image exactly.

The conversion lives in `common/color-levels.h`, shared with `lb:hsy-dual`,
`lb:hsy-compose` and `lb:component-observe`.

## Parameters

Five per component: input black, input white, gamma, output black, output white.

- **H**: a ring mapping. The input black is the start of the ring, measured clockwise
  to the white point; the remaining arc is mapped linearly onto what is left, so the
  mapping is continuous all the way round and the identity restores bit-exactly. To
  rotate every hue by 30°, set **both the output black and the output white to 30**
  (black equal to white is treated as a full turn).
- **S / Y**: ordinary linear levels. Pulling S's white point to 60 scales chroma to 60%.

## Gamut boundary

Pushing S or Y to the extremes sends `m` out of range and the inverse clips to sRGB.
That is a fact about the gamut: the triple (H, C, Y) simply does not exist inside the
cube, so the nearest in-gamut colour is used.

## Verification

Section 11 of `tools/check_hsy.py`:

- default parameters, identity round trip: **0.0001 codes**;
- hue rotated 30°: hue error **<0.5°**, S and Y untouched (<0.01);
- Y output black 10: `Y' = 0.1 + 0.9·Y`, error <0.005;
- S output white 60: `S' = 0.6·S`, error <0.005.

(The last two are asserted on in-gamut pixels only — see "Gamut boundary" on the
`lb:hsy-compose` page.)

## Notes

- This is a **per-pixel** levels op, not a selection: it does not know which part of
  the frame is skin and which is sky. To restrict it by colour range, build a mask
  first and hang the filter on it.
- Do not mix it up with `lb:hsi-levels`: HSI's I is the mean of the three channels and
  its S is `1 − min/I`, so the same number means something different in each model.
