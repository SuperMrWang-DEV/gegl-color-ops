---
name: HSY Compose
blurb: Turns the HSY data image (R = chroma, G = luma, B = hue) back into colour — a closed-form inverse, because the Rec.601 weights sum to one.
---

Menu: `Colors → SuperMrWang → Component → HSY Compose` (a filter op)

## Overview

Turns the data image `R = chroma`, `G = luma`, `B = hue/360` back into real colour.
It is the inverse of `lb:hsy-dual`.

## The inverse is closed-form

Given hue H and chroma C the shape of the RGB triple is fixed: the brightest channel
is `m + C`, the darkest is `m`, and the middle one is `m + C·t`, where `t` is the
position inside the sector. The three Rec.601 weights sum to exactly 1, so

```
Y = m·(0.30 + 0.59 + 0.11) + C·(w_max + w_mid·t)
  = m + C·w
```

and therefore

```
m = Y − C·w
```

One step, no iteration, no table. The other direction holds too: since `m ↔ Y` is an
affine bijection, `(H, C, Y)` and RGB inside the cube are in **exact one-to-one
correspondence**. That is why the identity round trip is bit-exact, and it is the
difference from HSI, whose gamut is a hexagonal pyramid and whose inverse needs
piecewise cosines.

The six values of `w` (`t` is the position inside the sector, 0…1):

| Sector | Brightest | Middle | `w` |
|---|---|---|---|
| 0°–60° | R | G | `0.30 + 0.59t` |
| 60°–120° | G | R | `0.59 + 0.30(1−t)` |
| 120°–180° | G | B | `0.59 + 0.11t` |
| 180°–240° | B | G | `0.11 + 0.59(1−t)` |
| 240°–300° | B | R | `0.11 + 0.30t` |
| 300°–360° | R | B | `0.30 + 0.11(1−t)` |

## Input and output

| | Format | Meaning |
|---|---|---|
| input | `R'G'B'A float` | the data image (`lb:hsy-dual` output, or your own three-channel data) |
| output | `R'G'B'A float` | sRGB encoded values, alpha always 1 |

## Gamut boundary

When a curve pushes C or Y far enough, `m = Y − C·w` lands outside `[0, 1−C]`. There
is nothing to do but clamp m, and then Y changes too — that is not an error, it means
the triple (H, C, Y) does not exist inside the cube. Any "Y only moved" assertion
therefore has to be restricted to in-gamut pixels; `tools/check_hsy.py` keeps a 0.02
margin for exactly that reason.

## Verification

- Identity round trip: **0.0001 codes** at 32-bit float, **0.499 codes** at 8-bit.
- Inverse against the reference implementation, all six sectors: **≤0.05 codes**.

## Notes

"R is chroma, G is luma" is a hard contract. The op cannot tell a data image from an
ordinary photo, so feeding it a photo makes it read the photo as data.
