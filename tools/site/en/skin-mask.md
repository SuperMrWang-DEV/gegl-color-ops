---
name: Skin Mask (R−G)
blurb: a skin mask built from the red-minus-green gap — one continuous field across a face, including the shadows a colour-range selection would leak.
---

`lb:skin-mask` · menu **SuperMrWang → Mask → Skin Mask (R−G)** · one input · greyscale output

Skin has more red than green, and the gap follows how translucent the skin is
rather than how bright it is. So `R−G` reads as one continuous high field across
a face, including the shadow under the nose and the jaw.

Colour-range selection leaks there, because a shadow's hue and chroma are both
squashed. `R−G` does not care.

## Parameters

| Parameter | Range | Default | What it does |
|---|---|---|---|
| `sensitivity` | 0.02–0.60 | 0.18 | how big a red-minus-green gap counts as full skin (1.0 = 255). Pale skin sits at 0.10–0.15, tanned or flushed at 0.25 and up |
| `hue-center` | 0–120° | 48 | centre of the Lab hue window. Skin sits at 45–55°; the window drops things that are also red-dominant but not skin — orange fruit, magenta fabric |
| `hue-width` | 0–90° | 30 | half-width of the window. 0 disables it and leaves a plain `R−G` mask |
| `softness` | 0–40 px | 2 | box blur radius on the finished mask. A hard mask stair-steps when used for a local correction |
| `invert` | on/off | off | output the complement: everything that is not skin, for protecting skin while grading the rest |

## The maths

The signal:

```
d = R − G                     (encoded, 1.0 = 255)
m = clamp(d / sensitivity, 0, 1)
```

The hue gate:

```
hue   = atan2(b, a)           (Lab, degrees)
w_hue = clamp(1 − (Δhue / hue_width)², 0, 1)
```

In a low-chroma area the hue angle is pure noise — `a` and `b` both wander
around zero — so the gate fades in with chroma:

```
w = 1 − smoothstep(2, 10, chroma) · (1 − w_hue)
```

Finally `mask = m · w`, box-blurred by `softness`.

The output is greyscale (`R = G = B = mask`) with alpha passed through, so it
drops straight onto a layer mask.

## Why the shadows do not leak

Measured on one face: light skin `(185,141,119)`, shadowed skin `(90,60,50)`.

| | light | shadowed |
|---|---|---|
| Lab `L` | 63 | 28 |
| `R−G` / 255 | 0.173 | 0.118 |
| mask value | 255 | 166 |

Value falls 55%; the mask falls 35%. Because `R−G` tracks how translucent the
skin is, not how it is exposed. A colour-range selector fails exactly here: the
shadow's chroma is half the lit skin's, so any threshold leaks.

## Where it stops

**Red cloth and skin are neighbours in Lab.** Pure red sits near hue 40°, skin
near 50–55°, and no hue window separates them. Blonde hair gets partly caught
too (`R−G` around 0.08, hue 65–70°).

This operator does not pretend otherwise: it refines a mask where the subject is
already roughly isolated, it does not find people on its own. To separate them,
overlay a hand-drawn selection, or pull `hue-width` to about 18 and `hue-center`
to 53 — measured, that pushes blonde hair below 0.08, at the cost of slightly
thinning redder skin.

## When to use it

- **Retouch skin only**: `softness` 3–4, hang the mask on an adjustment layer;
- **Protect skin, grade everything else**: tick `invert`;
- **With `lb:frequency-separation`**: use it as the scope for the low-frequency
  layer, leaving texture in the high-frequency one.

## Regression

The mask part of `tools/check_tricks3.py` (14 assertions, no GIMP needed):
output is grey / light skin near full / shadowed skin still high / mid-grey near
0 / green and blue near 0 / the shadow loses far less mask than value / a
narrower hue window drops orange / skin survives the narrowing / `hue-width` 0
treats orange like skin / higher sensitivity thins the mask / invert is a
per-pixel complement / `softness` produces in-between edge values / alpha passes
through.
