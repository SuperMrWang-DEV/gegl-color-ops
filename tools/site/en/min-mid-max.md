---
name: Min / Mid / Max
blurb: sort each pixel's channels into max / mid / min and emit one band — or a weighted sum of two — for every standard definition of lightness on one axis.
---

> Algorithm notes and measurements. See the repository root `README.md` and
> `build.sh` for build instructions.

# `lb:min-mid-max` — sort the three bands

Sort each pixel's three channels by value into **max / mid / min**, then output
one of them, or a weighted sum of two differences. Pixel by pixel; no
neighbourhood, no hue.

```
gray = min + (mid − min) · w1 + (max − mid) · w2
```

The three terms add up to max when `w1 = w2 = 1`, so this axis naturally reaches
HSV's V; taking 0.5 of each difference lands on `(max+min)/2`, HSL's L. All four
standard lightness definitions sit on this one axis.

## Modes

| `mode` | Output | Typical use |
|---|---|---|
| `value` | max, i.e. HSV's V | screen blending, lightness map |
| `min` | min | shadow weights, shadow masks |
| `mid` | mid | midtone information (equal to both ends when R=G) |
| `span` | max − min | saturation span, gamut range |
| `mix` | the formula above | general lightness remap (coefficients −2 … 3) |

## The four endpoints of mix

| `w1` | `w2` | Result |
|---|---|---|
| 0 | 0 | min |
| 0.5 | 0.5 | `(max+min)/2` = HSL's L |
| 1 | 0 | mid |
| 1 | 1 | max = HSV's V |

Getting mid from `w = 1, 0` is counter-intuitive: the `(mid−min)` segment is
fully open and `(max−mid)` is closed, so the sum stops exactly at mid.

## How it relates to `lb:rgb-domain-grayscale`

The six sliders in Black & White are **regional** weights (different `w` values
depending on which channel pair max/mid fall into); this operator uses **global**
coefficients. Three cases line up exactly, checked pixel by pixel in
`tools/check_min_mid_max.py`:

| Black & White sliders | This operator | Max deviation |
|---|---|---|
| all six at 100 | `mode=value` (or mix 1/1) | 3.6e-7 |
| all six at 0 | `mode=min` (or mix 0/0) | 0 |
| all six at 50 | `mix 0.5/0.5` | 3.0e-7 |

**Do not** expect this operator to replace Black & White: global coefficients
cannot do "darken red, brighten blue, leave everything else alone" — that
needs regional weights. Conversely, the four intermediate quantities this
operator exposes (min/mid/max/span) are not available from Black & White.

## It is not `lb:max-min`

`lb:max-min` takes **two images** and picks the larger/smaller per pixel
(lighten / darken). This operator takes **one image** and sorts the channels
inside each pixel. Similar names, unrelated uses.

## Known limits

- **Neutral pixels are immune**: when `R = G = B` both differences are zero and
  the output equals the input. For `mix` that is a feature (grey should not be
  shifted by weighting), but it means you cannot use it to adjust greyscale.
- **Hue-independent**: the same (max, mid, min) triple gives the same result
  whether it came from red or blue. Use `lb:rgb-domain-grayscale` to distinguish
  by hue.
- `span` outputs scalar grey (all three channels equal), not a colour
  saturation map.

## Regression

```bash
"D:/fastsoftware/GIMP 3/bin/gimp-console-3.2.exe" -i -c -d -f \
    --batch-interpreter=python-fu-eval \
    -b "exec(open(r'<repo>/tools/check_min_mid_max.py').read())" --quit
```

27 assertions: five modes × seven fixed colours, the four mix endpoints,
pixel-by-pixel comparison on a random image, alpha preservation, the three-way
cross-check against Black & White, coefficient clamping beyond the range,
greyscale immunity, and the default mode.
