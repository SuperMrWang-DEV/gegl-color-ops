---
name: Colour Warp
blurb: push colours through Lab space — pick a colour, pick where it should go, and a slider carries it there while the rest of the frame follows by a fraction.
---

`lb:color-warp` · menu **SuperMrWang → Color → Grade → Colour Warp** · one input

Push colours through Lab space. Pick a pixel's colour as the **start**, another
pixel's colour as the **end**, and a slider carries the first towards the
second. The family around the start takes most of the ride, everything else
follows by a fraction, and **every colour in the frame moves** — Follow range sets how
far across the colour space it follows.

Photoshop has Replace Color and GIMP has Select by Color plus a fill; both key
on the hue ring or on channel intervals, so every pixel of the same hue gets
picked no matter how light or dark it is. This one weighs by **3-D distance in
Lab**, which makes "bright red" and "dark red" two different things. To drag the
dark end along, widen the radius or pick a different start colour.

## Parameters

| Parameter | Range | Default | Meaning |
|---|---|---|---|
| `source` | any colour | `#b0202a` | the colour that travels; sample it off the canvas with the eyedropper in the colour dialog |
| `target` | any colour | `#2f6fa8` | where it goes; at Amount 100 the source lands exactly here |
| `amount` | 0–150% | 100 | how far it travels; past 100 it overshoots |
| `converge` | on/off | off | off moves the family as one block; on walks each colour its own fraction of the way to the target |
| `radius` | 0.5–80 ΔE | 12 | size of the cloud core; inside it colours move almost as far as the source, outside the weight falls off |
| `reach` | 0–100% | 40 | how far the shift follows; 0 leaves only the source colour moving, 100 takes the whole frame along |
| `falloff` | 0.5–8 | 2 | shape of the rim; 2 is a gaussian, higher is a harder edge, 1 has the longest tail |
| `keep-lightness` | on/off | off | move only a and b: the colour shifts, the shading does not |

The three parameters divide the work:

- **Follow range 0** — only what is inside the radius moves; past 3σ the output is
  bit-identical. This is "change this one family".
- **Follow range 40** (default) — distant colours take 40% of the ride. The whole
  frame picks up a mild cast while the cloud stays the protagonist. Closest to
  "everything follows, just not equally".
- **Follow range 100** — every colour moves alike: a plain Lab offset
  `C' = C + α(T−S)` in Shift mode, or an interpolation of the whole frame towards
  the target in Converge mode, where Amount 100 turns everything into the target
  colour.

A radius of 12 means colours within ΔE 12 travel more than half way; with
Follow range 0 anything past ΔE 36 stays put, and with Follow range 40 they still take 40%.
Neighbouring patches in a normal photograph sit 10–30 apart, so **8–16 is the
range for "change this family only"**; past 30 you are recolouring most of the
frame.

## The maths

With source `S`, target `T` and `d = |T − S|` in Lab, every pixel's colour `C`
gets a weight from its distance to the source:

```
w(C) = s + (1 − s) · exp( −( ΔE(C,S) / σ )^p )

Shift     C' = C + w · α · (T − S)
Converge  C' = C + w · α · (T − C)
```

`α` is Amount (0…1.5), `σ` is the radius, `p` is Falloff, `s` is Follow range (0…1)
and `ΔE` is plain Euclidean distance in Lab (ΔE76, all three axes equally
weighted).

The two modes differ only away from the source:

- **Shift** gives every colour the same vector, so the family keeps its internal
  spacing and the gradient is translated as a block. The cost is that a distant
  bright colour gets pushed further out and can clip against the gamut edge.
- **Converge** gives every colour a step aimed at the target, as long as its own
  `w·α` fraction of the way there. Nothing passes the target, so a distant bright
  colour is pulled back rather than pushed out, and the family collapses towards
  the target.

`w` is exactly 1 at `C = S` — `s + (1−s)` — so at `α = 1` the start colour lands
**exactly** on the end colour, the same 8-bit value, asserted bit for bit in the
regression. Far away `w → s`, which is the "everything moves" part: `s = 1`
shifts every colour equally, `s = 0` falls back to a local cloud.

The floor goes on the weight rather than on the displacement because that keeps
the landing exact. Written as `C' = C + α(T−S) + w·α(T−S)` the source colour
would be pushed past its target.

With `p = 2` there is no square root and no `pow`: it is `exp(−r²/σ²)` straight
away. Pixels past `√30·σ` skip even that and take `w = s` directly — most of a
photograph — so the follow range costs nothing.

### Radius and folding

Parametrise the line from source to target by `u`, the distance along it; the
output position is

```
u' = u + α · [ s + (1−s)·exp(−(u/σ)²) ] · d
```

`du'/du` goes negative once

```
α · (1 − s) > 1.166 · σ / d
```

and the map **folds**: two different input colours land on the same output
colour and the gradient between them is squashed into a hard seam. A wider follow range
buys safety — distant colours move too, so the gradient is spread over more
room.

| Radius | Folds at (Follow range 0) | What you get |
|---|---|---|
| `σ ≥ d` | Amount 116% and up | safe — the gradient is only stretched or squeezed |
| `σ = 0.5·d` | Amount 58% | the middle gets flattened as you push |
| `σ = 0.2·d` | Amount 23% | no longer a push, the family moves as a block |

For a cloud, keep the radius at 1.2× the colour distance or more. For "change
only this tone", accept the compression and use 0.2–0.5×. It is a property of
the displacement field, not a bug: `u + α·w(u)·d` is not monotonic unless
`α·w'` is small enough.

**Both modes obey this**, because the root cause is "the source must land exactly
on the target": the source is carried to `T` while its neighbours only move part
of the way, so the colours in between get overtaken. Converge does not make that
better; it changes the direction — nothing passes `T`, so the far end is pulled
back instead of pushed out. On a 256-step grey ramp with `σ = 4` and a distance of
50, both modes drop by about 16 L near the source; the difference is at the other
end, where Shift pushes the brightest grey 6 L past `T` (clipping at 255 on 8-bit)
and Converge takes none of them past `T`.

## How it differs from the other "change one colour" tools

| Tool | What it keys on | Does a different lightness come along? |
|---|---|---|
| `lb:hue-saturation` | an interval on the hue ring | **yes**, all of that hue |
| `lb:color-range` | channel intervals (RGB or HSL) | usually yes, depending on the thresholds |
| `lb:colorize-hsl` | nothing — replaces H and S everywhere | everywhere |
| `lb:match-color` | nothing — statistics over the whole image | everywhere |
| **`lb:color-warp`** | **3-D distance in Lab** | **tapered by distance; the follow range sets how much is left far away** |

The other difference is the direction: those all lean the whole image one way,
this one is **point to point**. You say where it goes and it goes there, with
the colours in between interpolated by distance. That makes it the right tool
for "turn this jacket's red into that blue" and the wrong one for "make
everything a bit warmer" — for that, use `lb:photo-filter` or a temperature
slider.

## Pitfalls

**Gamut clipping changes the lightness.** Lab is wider than sRGB, so a colour
pushed to the edge is clamped to 0…1 on the way back and its real lightness is
no longer what the maths said. Keep Lightness does not promise a bit-exact L in
the 8-bit result: it preserves L in Lab, not L after clipping.

**With a follow range above 0 the whole frame tints.** That is the point of it, but it
also means the filter is not a selection tool: to change one area only, set
the follow range to 0, or make a selection and mask it.

**Greys follow as far as the range says.** A grey is `a = b = 0` in Lab, so its
distance to the source is pure lightness. At 0 only greys of a similar
lightness move; at 100 every grey moves, and walls and skies tint
uniformly.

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

`tools/check_color_warp.py` (29 assertions, no GIMP needed): Amount 0 is a
bit-exact pass-through / source equal to target is a pass-through / the start
colour lands on the end colour to the code / the grey landing / Amount 50 sits
at the Lab midpoint rather than the 8-bit midpoint / 150 overshoots / the shift
falls off monotonically with ΔE / Follow range 0 leaves everything past 3σ alone /
0.5σ travels 70% / doubling the radius drags further / a higher falloff hardens
the rim / Follow range 40 gives distant colours exactly 40% / Follow range 100 shifts every
patch equally (the furthest one stops at the L ceiling) / Shift pushes a grey above
the target further up / Converge pulls it back / Converge still lands the source
exactly / Converge with Follow range 100 turns the whole frame into the target /
Shift pushes a colour past the target / Converge never moves a colour further from
the target than it started / Keep Lightness holds L while a and b still move / a
wide radius keeps the ramp monotonic / a huge radius translates the whole frame
equally / alpha passes through / two runs agree / pushing black past the target
produces no invalid values.
