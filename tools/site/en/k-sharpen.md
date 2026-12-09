---
name: K Channel Sharpen
blurb: sharpen the black plate only — the edges get crisper and the colour never moves a single code.
---

`lb:k-sharpen` · menu **SuperMrWang → Sharpen → K Channel Sharpen** · one input

Sharpen the K plate and nothing else.

Photoshop's Unsharp Mask runs on R, G and B separately, so along a coloured edge
the three channels overshoot by different amounts and the result picks up a
fringe — a red rim on one side, cyan on the other. K is the darkness all three
channels share; sharpening it moves the luminance skeleton and leaves hue and
saturation bit-for-bit alone.

Dan Margulis makes this argument at length in *Photoshop LAB Color*. Almost
nobody in the Chinese scene mentions it, and GIMP has no equivalent.

## Parameters

| Parameter | Range | Default | What it does |
|---|---|---|---|
| `radius` | 0.3–100 px | 1.0 | 0.8–1.5 is capture sharpening, restoring the edge the lens softened; 3 and up is local contrast, not sharpness |
| `amount` | 0–300% | 100 | how much of the difference is added back. 100 is the classic setting; past 200 the K plate starts to posterise |
| `threshold` | 0–255 | 0 | differences under this many codes are left alone, which protects flat areas and film grain |

## The maths

```
K    = 1 − max(R, G, B)          the black plate of a naive CMYK split
K'   = K + amount · (K − blur(K))
RGB' = RGB · (1 − K') / (1 − K)
```

Because `max(R,G,B)` is exactly `1 − K`, scaling lands the new maximum on
`1 − K'` — the two sides stay consistent.

**Why there is no fringe:** all three channels are scaled by the same factor,
and HSV hue and saturation depend only on ratios between channels, not on the
overall scale:

```
H = f((G−B)/(max−min), …)        ratios hold → hue holds
S = (max − min) / max            ratio holds → saturation holds
V = max                          the only thing that moves
```

So this is a **V-only sharpen**. The regression pits it against per-channel USM
on the same image: USM drags hue by a dozen degrees, K moves it by nothing.

The denominator `1 − K` is skipped when it falls below 1/255 (that is near
black, where the scale factor would explode into noise), and the scale itself is
clamped to 0.25–4.

## One thing that had to be measured

The first version clamped `K'` back into the 3×3 range of the original, the
usual halo trick. The result: **the edge did not move at all**. At a step edge
the original value already is the local extreme, so clamping to the
neighbourhood wipes out the sharpening entirely.

So there is no neighbourhood clamp here. Overshoot is controlled by `amount` and
`threshold`, and it only ever shows as brightness — which is exactly why this
survives coloured edges better than per-channel USM.

## When to use it

- images full of coloured edges: signage, lettering, packaging. Per-channel USM
  fringes there, this does not;
- portraits: sharpening K means sharpening light and shade only, so red-green
  noise on skin never turns into colour speckle;
- not a rescue for a soft photo — it finds the edge that is there, it does not
  invent detail.

## Regression

The K half of `tools/check_orton_ksharpen.py` (13 assertions, no GIMP needed):
amount 0 is bit-exact / a flat field is bit-identical / **hue drift ≤ 3°** /
**saturation drift ≤ 0.03** / V really does move / control: per-channel USM
drags hue away / a step edge gets darker on the dark side and brighter on the
bright side / on a grey ramp it matches plain USM to within 2 codes / threshold
255 changes nothing / alpha passes through.
