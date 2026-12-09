---
name: Wavelet Denoise
blurb: Denoises in scale space instead of in space. Noise and real detail live on different scales, so shrinking the small coefficients of the fine planes removes grain while structure stays.
---

Menu: `Colors → SuperMrWang → Noise → Wavelet Denoise` (a filter op)

## Overview

Denoise by **scale**, not by distance. Noise and real detail distribute quite
differently across scales: the fine planes are almost all noise, the coarse ones
almost all structure. Split the image into a few detail planes, shrink only the
small coefficients, add them back — the grain peels off and the outlines stay.

## Parameters

| Parameter | Range | Default | Meaning |
|---|---|---|---|
| `levels` | 1–5 | 3 | How many detail planes; 3 handles ordinary grain, 4–5 for very noisy frames |
| `threshold` | 0–100 | 40 | Multiplier on the estimated noise level |
| `soft` | on / off | on | On: shrink proportionally, strong edges pass nearly intact. Off: hard threshold, crisper but prone to speckle |
| `luma-only` | on / off | off | On: process L only, leave chroma alone |

## Algorithm

à trous (starlet) stationary wavelet, B3-spline kernel `[1,4,6,4,1]/16`, holes
doubling per level:

```
c_{j+1} = c_j ⊛ h_j        w_j = c_j − c_{j+1}
```

It **never downsamples**, so it is shift-invariant — no blocking, no alignment
bookkeeping.

Detail planes are shrunk with **NeighShrink**, which judges a 3×3 neighbourhood's
energy rather than a single coefficient:

```
S = Σ_{3×3} w²
w' = w · max(1 − T²/S, 0)
```

That step is the whole trick. On a hard edge all nine coefficients are large, the
energy is high, the shrink factor sits near 1 and the edge survives. Noise
coefficients are independent and small, so the factor goes to zero. **Pointwise
thresholding cannot make that distinction** — an edge's single coefficient is as
small as a noise coefficient.

Noise level is estimated from the first detail plane's **median absolute
deviation** (`σ = median(|w|)/0.6745`) through a 512-bucket histogram, O(n) with
no sorting. The median is essential: edge magnitudes are huge but rare, so a mean
would be pulled up, σ overestimated, the threshold raised, and the edges shaved
along with the grain.

Reconstruction: `L' = c_N + Σ w'_j`.

## When to use it

- **Uniform grain** (high ISO, scanned film) — noise everywhere, no obvious
  colour blotches. This is the pass it is best at.
- **Far faster than `nlm-denoise`** — each plane is a 5×5 sparse kernel, O(1) per
  pixel, so large frames do not stall.
- **Together with `chroma-denoise`** — clear the blotches first, then press the
  luminance grain here.

## Caveats

- **Threshold above 60 overshoots.** Structure gets shaved more than noise, and
  measured noise actually climbs back (σ≈3.5 at 40, 4.8 at 100). The slider going
  nowhere is not a bug; this algorithm should not be used in that range. The
  regression pins this down.
- Higher `levels` is stronger and slower, and beyond 4 it starts flattening
  mid-frequency texture — fabric weave, skin pores.
- It does not distinguish "grain" from "fine texture"; in the wavelet domain they
  look the same. On frames with fine detail (knitwear, leaves, hair) keep the
  threshold conservative.
