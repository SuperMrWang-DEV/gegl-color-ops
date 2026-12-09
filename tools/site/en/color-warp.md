---
name: Colour Warp
blurb: push one family of colours through Lab space — pick a colour, pick where it should go, and a slider drags its neighbours along like a cloud.
---

`lb:color-warp` · menu **SuperMrWang → Color → Grade → Colour Warp** · one input

Push one family of colours through Lab space. Pick a pixel's colour as the
**start**, another pixel's colour as the **end**, and a slider carries the first
towards the second; nearby colours come along like a cloud, distant ones stay
where they are.

Photoshop has Replace Color and GIMP has Select by Color plus a fill; both key
on the hue ring or on channel intervals, so every pixel of the same hue gets
picked no matter how light or dark it is. This one keys on **3-D distance in
Lab**, which makes "bright red" and "dark red" two different things. To drag the
dark end along, widen the radius or pick a different start colour.

## Parameters

| Parameter | Range | Default | Meaning |
|---|---|---|---|
| `source` | any colour | `#b0202a` | the colour that travels; sample it off the canvas with the eyedropper in the colour dialog |
| `target` | any colour | `#2f6fa8` | where it goes; at Amount 100 the source lands exactly here |
| `amount` | 0–150% | 100 | how far it travels; past 100 it overshoots |
| `radius` | 0.5–80 ΔE | 12 | how big the cloud is; inside it colours move almost as far as the source, past two radii they stay put |
| `falloff` | 0.5–8 | 2 | shape of the rim; 2 is a gaussian, higher is a harder edge, 1 has the longest tail |
| `keep-lightness` | on/off | off | move only a and b: the colour shifts, the shading does not |

A radius of 12 means colours within ΔE 12 travel more than half way and
anything past ΔE 36 barely moves. Neighbouring patches in a normal photograph
sit 10–30 apart, so **8–16 is the range for "change this family only"**; past 30
you are recolouring most of the frame.

## The maths

With source `S`, target `T` and `d = |T − S|` in Lab, every pixel's colour `C`
gets a weight from its distance to the source:

```
w(C) = exp( −( ΔE(C,S) / σ )^p )
C'   = C + w · α · (T − S)
```

`α` is Amount (0…1.5), `σ` is the radius, `p` is Falloff and `ΔE` is plain
Euclidean distance in Lab (ΔE76, all three axes equally weighted). `w` is
exactly 1 at `C = S`, so at `α = 1` the start colour lands **exactly** on the
end colour — the same 8-bit value, asserted bit for bit in the regression.

With `p = 2` there is no square root and no `pow`: it is `exp(−r²/σ²)` straight
away, so the default path costs one `expf` per pixel. Pixels past `√30·σ` skip
even that, which is most of a photograph.

### Radius and folding

Parametrise the line from source to target as `s ∈ [0,1]`; the output position is

```
s' = s + α · exp(−(s·d/σ)²)
```

`ds'/ds` goes negative once `α > 1.166 · σ/d`, and the map **folds**: two
different input colours land on the same output colour and the gradient between
them is squashed into a hard seam.

| Radius | Folds at | What you get |
|---|---|---|
| `σ ≥ d` | Amount 116% and up | safe — the gradient is only stretched or squeezed |
| `σ = 0.5·d` | Amount 58% | the middle gets flattened as you push |
| `σ = 0.2·d` | Amount 23% | no longer a push, the family moves as a block |

For a cloud, keep the radius at 1.2× the colour distance or more. For "change
only this tone", accept the compression and use 0.2–0.5×. It is a property of
the displacement field, not a bug: `s + α·w(s)` is not monotonic unless `α·w'`
is small enough.

## How it differs from the other "change one colour" tools

| Tool | What it keys on | Does a different lightness come along? |
|---|---|---|
| `lb:hue-saturation` | an interval on the hue ring | **yes**, all of that hue |
| `lb:color-range` | channel intervals (RGB or HSL) | usually yes, depending on the thresholds |
| `lb:colorize-hsl` | nothing — replaces H and S everywhere | everywhere |
| `lb:match-color` | nothing — statistics over the whole image | everywhere |
| **`lb:color-warp`** | **3-D distance in Lab** | **no**, unless the radius is wide |

The other difference is the direction: those all lean the whole image one way,
this one is **point to point**. You say where it goes and it goes there, with
the colours in between interpolated by distance. That makes it the right tool
for "turn this jacket's red into that blue" and the wrong one for "make
everything a bit warmer".

## Pitfalls

**Gamut clipping changes the lightness.** Lab is wider than sRGB, so a colour
pushed to the edge is clamped to 0…1 on the way back and its real lightness is
no longer what the maths said. Keep Lightness does not promise a bit-exact L in
the 8-bit result: it preserves L in Lab, not L after clipping.

**Greys come along too.** A grey is `a = b = 0` in Lab, so its distance to the
source is pure lightness. Push a saturated colour and greys of a similar
lightness pick up a cast — walls and skies start to tint. That is 3-D distance
doing its job; lower the radius if you do not want it.

**A radius above 80 is ignored outright.** `value_range` is 0.5–80; pass 120
from a script and GEGL drops the property and quietly falls back to the default
12 — it does not clamp to 80. The regression caught this.

**Overshoot clips on 8-bit images.** Amount 150 pushes colours past the target,
which easily leaves sRGB and clips to a flat patch. Lower the amount or work in
32-bit float.

**It is per-pixel and ignores neighbourhoods.** Two areas that are close in Lab
but far apart on the canvas move together. Constrain it with a selection or a
layer mask if that matters.

## Regression

`tools/check_color_warp.py` (19 assertions, no GIMP needed): Amount 0 is a
bit-exact pass-through / source equal to target is a pass-through / the start
colour lands on the end colour to the code / the grey landing / Amount 50 sits
at the Lab midpoint rather than the 8-bit midpoint / 150 overshoots / the shift
falls off monotonically with ΔE / nothing moves past 3σ / 0.5σ travels 70% /
doubling the radius drags further / a higher falloff hardens the rim / Keep
Lightness holds L while a and b still move / a wide radius keeps the ramp
monotonic / a huge radius translates the whole frame equally / alpha passes
through / two runs agree / pushing black past the target produces no invalid
values.
