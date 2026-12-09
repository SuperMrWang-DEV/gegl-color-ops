---
name: Non-local Means Denoise
blurb: The strongest denoiser here. Instead of trusting nearby pixels it searches the whole window for patches that look like the current one, so repeated texture survives while grain is averaged away.
---

Menu: `Colors → SuperMrWang → Noise → Non-local Means Denoise` (a filter op)

## Overview

A plain neighbourhood filter trusts pixels because they are close. Noise is
random, though, and close is not the same as similar. Non-local means inverts
the assumption: search the image for small patches that *look like* this one and
average them by similarity. Brick walls, grass, hair — repeated texture gets
averaged with its many true twins, so grain goes and structure stays.

## Parameters

| Parameter | Range | Default | Meaning |
|---|---|---|---|
| `strength` | 0–100 | 35 | Filter parameter h; higher averages harder, until texture starts to go |
| `patch-radius` | 1–2 | 1 | 1 compares 3×3 patches (fast), 2 compares 5×5 (better at structure) |
| `search-radius` | 2–8 | 4 | How far to look for similar patches; cost grows with its square |
| `luma-only` | on / off | off | On: write back L only, leaving chroma to you |

## Algorithm

Buades, Coll & Morel (CVPR 2005). For each pixel `p`, walk `q` through the
search window of radius `S` and compute the mean squared patch distance
(patch radius `P`):

```
d²(p,q) = Σ_{k∈patch} (L(p+k) − L(q+k))² / |patch|
w = exp(−d² / h²)
out = Σ w·I(q) / Σ w
```

Patch distance uses the `L` channel only — perceptual lightness already decides
similarity, and it saves two thirds of the work. The weighted average is applied
to `L/a/b` together, so chroma noise goes with it.

`exp` runs through a 256-entry table with linear interpolation. Calling `expf`
seven hundred million times turns seconds into tens of seconds; the table keeps
it in seconds. Any `q` with `d² > 8h²` is dropped early and never weighted.

## When to use it

- **Texture-dense frames** — brick, grass, wood grain, fabric. Clearly better
  than wavelet here, because wavelet cannot tell fine texture from grain while
  patch matching can.
- **Star fields** — stars are point structures; a neighbourhood filter smears
  them as noise, patch matching keeps them. (Though for stars the right tool is
  `stack-denoise`.)
- **The final pass** — knock the bulk down with chroma or wavelet first, then
  finish here.

## Caveats

- **Slow by design.** Cost grows with `(2S+1)²·(2P+1)²`: at S=4, P=1 that is 729
  multiply-adds per pixel, roughly 2–4 seconds per megapixel. Tune strength on a
  preview, then zoom in to judge.
- **Strength above 60 overshoots.** As h grows, cross-edge patch distances fall
  to the same order as `h²`, the two sides start averaging each other, and
  denoising turns into flattening. Measured, σ is 0.9 at strength 45 and climbs
  back to 3.0 at 80. That is the algorithm, not a badly chosen parameter.
- Large flat areas come out extremely clean — which also means **gentle gradients
  get posterised**, and skies band.
