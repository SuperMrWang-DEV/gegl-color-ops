---
name: Three-Scale Sharpen
blurb: sharpen in three frequency bands at once — detail, structure and large contrast — each with its own amount.
---

`lb:multi-sharpen` · menu **SuperMrWang → Sharpen → Three-Scale Sharpen** · one input

One radius cannot do the whole job. A small radius only restores the edge the
lens softened; a large one moves local contrast rather than sharpness; and the
middle band is where "looks crisp" actually comes from. Bruce Fraser's
sharpening workflow splits the job exactly that way.

Photoshop needs three USM passes on three layers with three opacities, and every
change means redoing all three. GIMP does not even have the idea.

## Parameters

| Parameter | Range | Default | What it does |
|---|---|---|---|
| `detail-radius` | 0.3–4 px | 0.8 | the finest band. Below about 1 px it only touches the one-pixel edge the lens or resample softened — exactly what capture sharpening wants |
| `detail-amount` | 0–300% | 100 | how much of the finest band comes back |
| `structure-radius` | 1–20 px | 3 | the middle band. This is what reads as crisp at normal viewing size — texture, pores, fabric. Also the band that halos first |
| `structure-amount` | 0–300% | 40 | how much of the middle band comes back. 0 on a portrait, where texture is the enemy |
| `contrast-radius` | 4–200 px | 24 | the coarsest band. Local contrast, not sharpness: it deepens the shading between a face and its background without making any edge crisper |
| `contrast-amount` | 0–200% | 0 | how much of the coarse band comes back. Off by default — that is a separate creative decision (clarity), not part of sharpening |
| `threshold` | 0–255 | 0 | differences below this many 8-bit steps are left alone in every band, protecting flat areas and film grain |

## The maths

With `V = max(R,G,B)` (HSV's value), three radii `rᵢ` and three amounts `aᵢ`:

```
V'   = V + Σ aᵢ · ( V − blur(V, rᵢ) )
RGB' = RGB · (V' / V)
```

The bands are **additive**, so `a₂ = 0` switches that band off without touching
the others. That is also the price: a big `a₃` amplifies `a₁`'s overshoot.

Scaling by `V` instead of adding a per-channel delta keeps HSV hue and
saturation bit-exact (only `V` moves), so coloured edges cannot fringe. Same
mechanism as `lb:k-sharpen`, which uses `K = 1 − V`.

`σ ≤ 4` uses a real gaussian (3σ kernel); beyond that it degrades to a triple
box, where the error is below one 8-bit step and the cost stops depending on the
radius.

## One easy mistake

**The three bands are parallel filters, not a sequence.** `detail` covers the
pixel or two against the edge, `structure` the 3–9 px ring, `contrast` the
shading relationships beyond 24 px. So:

- just "crisper": `detail 120 / structure 40`, leave `contrast` at 0;
- "more texture": `structure` up to 80–100, `detail` unchanged;
- "more air": that is `contrast`'s job, but it doubles the halo — keep its
  radius at least five times the structure radius.

Measured: 5 px from an edge the `detail` band barely moves (σ = 0.8, so 3σ is
2.4 px) while `structure` is still working.

## Regression

The three-scale part of `tools/check_tricks3.py` (11 assertions, no GIMP
needed): all amounts 0 is bit-exact / a flat field is untouched / the dark side
of an edge darkens / the bright side brightens / structure reaches further than
detail / detail works hardest at the edge itself / hue moves by nothing /
saturation moves by nothing / value does move / threshold 255 changes nothing /
the coarse band at 0 and 60 differ / alpha passes through.
