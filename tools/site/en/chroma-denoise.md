---
name: Chroma Denoise
blurb: Splits colour noise from luminance noise. Chroma is low-frequency by nature, so it can be smoothed over a wide radius without the eye noticing — luminance detail cannot.
---

Menu: `Colors → SuperMrWang → Noise → Chroma Denoise` (a filter op)

## Overview

High-ISO photographs carry two kinds of grain, and they behave nothing alike.
The red-green blotches are **chroma noise**: low-frequency, easy to see, and easy
to remove — a wide blur over the colour channels leaves no visible trace because
the eye resolves very little colour detail. Luminance grain is the opposite: one
code of smoothing costs one code of texture.

Denoise them together and you get the worst of both — blotches survive the small
radius that luminance needs, or detail dies under the radius chroma needs.

## Parameters

| Parameter | Range | Default | Meaning |
|---|---|---|---|
| `chroma-strength` | 0–100% | 70 | How much colour noise to remove |
| `chroma-radius` | 1–40 | 8 | Neighbourhood radius for chroma; chroma noise is coarse, so this runs far above the luminance radius |
| `chroma-edge` | 0–100% | 30 | Higher values resist bleeding across luminance edges |
| `luma-strength` | 0–100% | 0 | Default 0: the blotches are the ugly half, and luminance smoothing trades detail |
| `luma-radius` | 1–5 | 2 | Luminance neighbourhood radius |
| `luma-detail` | 0–100% | 20 | Tightens the luminance threshold to keep fine texture |

## Algorithm

Chroma goes through a **guided filter guided by `L`** (He, Sun & Tang 2010):

```
mean_I, mean_p, corr_I, corr_Ip   ← box means at radius R
a = cov(I,p) / (var(I) + eps)
b = mean_p − a·mean_I
q = mean(a)·I + mean(b)
```

The guide is lightness, so `a` and `b` are smoothed **without crossing luminance
edges**. That is the whole difference from "blur a/b with a wide Gaussian", which
smears a dirty fringe across every red-blue boundary — and that fringe is
painfully obvious at 100%.

The box means run as prefix-sum sliding windows: O(1) per pixel, so radius 40
costs no more than radius 2.

The luminance side is a sigma filter (Lee 1983), averaging only neighbours close
to the centre pixel.

## When to use it

- **High-ISO portraits and night shots** — push chroma to the top and the
  blotches vanish while skin texture stays untouched.
- **Purple fringing** — fringing is a chroma anomaly; a wide chroma pass removes
  most of it.
- **Why not `lb:reduce-noise`** — that one averages all three channels together,
  which leaves colour noise behind and grinds luminance detail at the same time.
  Here the two jobs are separated.

## Caveats

- Too wide a chroma radius also erases **small saturated patches** — a distant
  red light, a flower. The test: after processing, is any small pure-colour spot
  still there?
- Turning on `luma-strength` degrades into "two denoisers in one pass"; the only
  difference from `reduce-noise` is how edges are protected. For serious
  luminance denoising use `wavelet-denoise` or `nlm-denoise`.
