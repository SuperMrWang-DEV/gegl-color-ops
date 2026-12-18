---
title: Same formula, two implementations — cross-checking against sandbranch
date: 2026-12-07
lede: Someone else built Photoshop's Black & White and Blend If as GEGL operations too. Both sides claim the published formulas, so I translated their C into Python, fed both the same pixels, and compared to six decimal places.
tags: Black & White, Blend If, Cross-check
cover: assets/blog/same-formula-two-implementations/black-white.png
---

Browsing GIMP 3 plug-ins on GitHub I ran into
[sandbranch/gegl-adjustments](https://github.com/sandbranch/gegl-adjustments): four Photoshop
adjustments as GEGL operations — Selective Color, Black & White, Blend If, Luminosity Mask — all
under Colors, non-destructive, saved in XCF files. Two of them collide head-on with ours: the
six-weight Black & White, and Blend If's split sliders.

Colliding is not the problem. Those formulas are public — Photoshop's behaviour has been reverse
engineered cleanly — so two implementations of the same formula ought to agree. The problem is
"ought to". Without measuring, you never learn which rounding step or which boundary differs. So
there is a cross-check script:

```bash
"D:/fastsoftware/GIMP 3/bin/python.exe" tools/check_cross_sandbranch.py
```

The method is crude on purpose: translate their `bw_gray()` and `range_factor()` line by line into
Python, feed the same pixels through our operator via `gegl:buffer-source`, compare point by point.
22 assertions, all green.

## Black & White: two opposite routes, one number

The formula Mark Ransom published on Stack Overflow (their source comment names it) reads:

```text
gray = min + s·w1 + (r' − s)·w2 + (g' − s)·w3
```

`min` is the smallest of the three channels; `r' g' b'` are the channels with `min` subtracted. The
pivot is `s`: the smaller of the two remaining channels, and **which channel is the minimum**
decides which three weights apply:

| minimum | s | weights |
|---|---|---|
| R | min(G', B') | cyan, green, blue |
| G | min(R', B') | magenta, red, blue |
| B | min(R', G') | yellow, red, green |

Our implementation walks the other way: sort the channels into max / mid / min, then pick two
weights from **the max and mid channel pair**:

```text
gray = (max − mid)·w_a + (mid − min)·w_b + min
```

The entry points are exact opposites — they look at who is smallest, we look at who is largest and
who is in between. The two are equivalent because three channels have only six orderings, and in
each one "which is the minimum" maps one-to-one onto "which two are max and mid". But "equivalent"
is a claim that needs proving, so: numbers.

![Black & White six-weight dialog](../assets/blog/same-formula-two-implementations/black-white.png "The `lb-plugin-black-white` dialog: live preview on the left, the red / yellow / green / cyan / blue / magenta sliders and tone options on the right (the Infrared preset here)")

| weights | max deviation |
|---|---|
| defaults 40/60/40/60/20/80 | 3.05e-07 |
| all six at 100 (→ max) | 4.41e-07 |
| all six at 0 (→ min) | 3.46e-07 |
| red only / yellow only / cyan only at 100 | ≤ 3.93e-07 |
| R −70 / G +200 / B −30 (infrared) | 5.09e-07 |
| 256 random colours, defaults | 6.18e-07 |

The largest number, 6.18e-07, is float32 noise from a round trip through babl — not an algorithmic
difference. The most interesting row is **near-neutral colours**: their PLAN.md notes that Ransom's
and Kuckir's formulas part ways on desaturated colours, so the test builds pixels like
(0.5, 0.5, 0.5±1e-4 … ±0.05). Deviation: 4.43e-07. No parting.

## Blend If: same formula, one digit of gray

Blend If's "This Layer" half is four sliders — black low, black high, white low, white high. Unsplit
they are hard edges; split, they are a linear ramp. Our `lb:channel-range-to-alpha` and their
`adj:blend-if` are **identical point by point** — eight parameter sets, 211 pixels, max deviation
1.31e-06, again float noise:

![Blend If four sliders](../assets/blog/same-formula-two-implementations/blend-if.png "The `lb:channel-range-to-alpha` parameter box in GIMP: a shadow pair and a highlight pair of black/white sliders (the four Blend If sliders), shown here with the black and white sliders split into ramps")

| parameters | max deviation |
|---|---|
| defaults (identity) | 0 |
| black slider at 64, unsplit | 0 |
| black split 32–96 | 1.04e-06 |
| white split 160–220 | 1.31e-06 |
| both split 20/80 · 160/230 | 1.12e-06 |
| red channel 40–120 | 7.80e-07 |

So where does that deviation come from? The definition of gray. They use `0.3 R + 0.59 G + 0.11 B`
— Photoshop's histogram luminosity, as their comment says. We use Rec.601's
`0.299 / 0.587 / 0.114`. For the colour (0.6, 0.4, 0.2) the two give 111.44 and 111.69 — a quarter
of an 8-bit code.

A quarter code is invisible where the ramp is flat: with unsplit sliders, zero pixels differ. But
once a slider is split, every pixel in the ramp gets an alpha that is a linear function of where its
gray falls, so 0.25 of a code becomes a small alpha difference:

| parameters | pixels differing | max alpha difference |
|---|---|---|
| black split 32–96 | 61 / 211 | 0.0135 |
| white split 160–220 | 51 / 211 | 0.0141 |
| both split | 89 / 211 | 0.0170 |

Two fifths of the pixels, 1.7% of opacity. Invisible to the eye — but it proves a point: **the
definition of gray is not a detail, it is the spec**. Their choice (Photoshop's histogram) is the
right one for a Photoshop feature; ours (Rec.601) is there because the same operator also serves LAB
channels and luminance-mask work. The digit stays recorded, not rushed into a change.

## Three things we do not have

The other half of a cross-check is that it holds up a mirror. They have three things we do not, and
the script asserts their absence so nobody mistakes us for aligned:

**1. Four channels multiplied.** They multiply the gray / R / G / B factors into alpha; we use one
channel at a time. Stacking two conditions means two filters on the layer — same result (the
product commutes), one extra step.

**2. Smooth.** Their ramp has linear and smoothstep (`t·t·(3−2t)`); ours is linear only.

**3. NaN.** Their `sane()` treats NaN as zero luminance, so with sliders at rest the pixel survives.
We do not handle it: NaN goes through the luminance into the comparisons, neither interval matches,
and the result falls to 0.0 — a NaN pixel becomes **fully transparent**. Invisible in 8-bit images;
possible in 32-bit float ones (HDR, intermediate composites).

## The other two: one already checked, one a different animal

**Selective Color** needs no new cross-check: `lb:cmyk-primary-correction` is a real point filter,
and `check_cmyk_gegl.py` already compares its nine weight groups against the formulas Bœsch reverse
engineered, within 5e-3 (in 0..1 units, not 8-bit codes). Their selective-color rests on the same
reverse engineering, so there is no disagreement in the maths — only in engineering, where ours is a
zero-copy point filter over the whole frame.

**Luminosity Mask** is not the same thing at all. Theirs is an operation: image in, then a grey image
out, or the layer's transparency, or live on a channel, carrying Kuyper's Lights/Darks/Midtones 1–5,
zones, saturation and hue ranges. Ours is a plug-in that generates seven channels at once (three
lights, three darks, midtones), each turning into a selection on a double-click. They want one live
mask you can keep adjusting; we want seven channels you can grab. Both routes work, so no pixel
comparison was attempted.

## So

Four colliding operators: two cross-checked point by point (Black & White, Blend If), one already
checked against a reference implementation (Selective Color), one a different form entirely
(Luminosity Mask). Result: **no disagreement in the formulas**. The differences live in definitions
and engineering — which gray coefficients, whether the ramp has a smoothstep, what NaN does, whether
channels multiply.

None of that is large. But it can be measured, and being measurable is worth something: next time
someone asks whether our Blend If matches theirs, the answer is not "it should" — it is a table.
