---
name: Band Pass
blurb: keep one band of spatial frequencies — frequency picks the scale, bandwidth the width, and the output can be the band, the low side or a one-step sharpen.
---

`lb:band-pass` · menu **SuperMrWang → Sharpen → Band Pass** · one input

Keep one band of spatial frequencies and drop the rest. Low frequencies carry
the face shape, the shading, the colour blocks; high frequencies carry pores,
peach fuzz and sensor noise; the band in between carries **skin texture**. The
whole trick of a frequency separation is lifting that band out on its own.

Affinity ships it as a filter with two sliders. Photoshop only has High Pass and
makes you subtract two gaussians by hand; GIMP has neither. The name is from
electronics: let one band of frequencies through.

## Parameters

| Parameter | Range | Default | Meaning |
|---|---|---|---|
| `frequency` | 1–200 | 6 | centre spatial frequency, **higher is finer**; internally radius = 60/f px |
| `bandwidth` | 0.1–4 | 1 | width in octaves; +1 adds roughly one octave |
| `mode` | band / blur / sharpen | band | see below |
| `strength` | 0–300% | 100 | multiplier on the band; ignored by blur |

`frequency = 6` is a 10-pixel radius — about right for a 24 MP portrait, where
skin texture lives at 6–20 px. `frequency = 2` is 30 px and gives you the
shading transitions; `frequency = 30` is 2 px and gives you noise and jaggies.

### Three outputs

| Mode | Output | Use |
|---|---|---|
| **Band** (default) | `0.5 + band × strength`, mid grey | the high-frequency layer: stack it over the low side with Overlay or Linear Light |
| **Blur** | `G(σ_low)`, the side that was cut away | to see what the low frequencies look like; also the low layer of a frequency separation |
| **Sharpen** | `original + band × strength` | one-step sharpening, no layers |

The band output is **zero-mean**: the frame averages exactly 0.5, bright where an
edge is bright, dark where it is dark. Stacking it back therefore adds detail
without shifting the overall brightness.

## The maths

Two gaussians with centre radius `σ = 60/f` and `s = 2^(bandwidth/2)`:

```
σ_low  = σ / s
σ_high = σ × s
band   = G(σ_low) − G(σ_high)
```

`G(σ_low)` keeps everything below 1/σ_low, `G(σ_high)` keeps only what is below
1/σ_high. Subtracting leaves the slice in between. At bandwidth 1, s = 1.41 and
the band is about one octave wide; at bandwidth 3, s = 2.83 and it spans three.

Below σ = 4 this uses a true gaussian kernel; larger radii fall back to three
box passes, which differ from a gaussian by under 1% at that scale and cost the
same no matter how large the radius is.

## Frequency separation with it

The repo already has `plugin/frequency-separation`, which builds three layers
(low / mid / high) using this idea. This operator gives you **one layer**, with
the parameters living on the filter stack instead of in a layer group.

By hand, two layers:

1. Duplicate the layer twice: the lower copy is the low side, the upper is high.
2. Low copy: `Band Pass` in **Blur** mode, frequency 6.
3. High copy: `Band Pass` in **Band** mode, frequency 6, layer mode Linear Light.
4. Retouch colour on the low copy, pores on the high copy — the two never fight.

Both steps must use **exactly the same frequency**. Low at 6 and high at 8
double-counts 6–8, and that shows up as a dirty rim around every edge.

## Against Unsharp Mask

`lb:unsharp-mask` is "original + (original − gaussian) × amount": one gaussian,
so it sharpens *everything* above 1/σ, noise included.

Band Pass's sharpen mode subtracts two, dropping both the very high band (noise)
and the very low band (shading), and adds only the middle. At equal strength,
USM makes noise dirtier; Band Pass makes texture more solid.

Harder sharpening: USM. Cleaner texture: Band Pass.

## Traps

- **Frequency runs the "wrong" way** — higher is finer, because the radius is
  60/f. That matches Affinity; if you are used to a radius slider, you will
  invert it once.
- **Band output is grey, not transparent.** It is meant for modes whose neutral
  is 0.5. Screen will lift the whole image.
- **Very narrow bands ring.** At bandwidth 0.1 the two gaussians nearly coincide,
  the difference is tiny, and strength 300% magnifies it into ripples either
  side of an edge. Stay at 0.5 or above.
- **8-bit images clip in sharpen mode.** `original + band` overshoots 255 easily
  and flat-tops hard edges. Drop strength below 60% or work in 32-bit float.

## Regression

`tools/check_expr_family.py`: band on a flat image is mid grey, blur equals the
original, sharpen leaves it alone, a hard edge gets a response, the far field
returns to 0.5, the whole row is zero-mean, higher frequency narrows the band,
sharpen really overshoots, strength 0 equals the original, and wider bandwidth
gives a stronger response.
