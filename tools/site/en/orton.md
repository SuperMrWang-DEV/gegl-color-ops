---
name: Orton Glow
blurb: lay a blurred copy over the original — the highlights bloom, the shadows haze over, and the whole frame goes soft.
---

`lb:orton` · menu **SuperMrWang → Color → Look → Orton Glow** · one input

A blurred, brightened copy laid over the original: highlights spill, shadows
lift, and the picture picks up a haze. Michael Orton did it in the darkroom in
the 1980s by stacking an over-exposed and an under-exposed slide of the same
scene; digitally it is *duplicate → gaussian blur → screen → tune opacity*.

In Photoshop that is four manual steps. In GIMP the recipe does not even have a
name. This operation is the same thing with three sliders.

## Parameters

| Parameter | Range | Default | What it does |
|---|---|---|---|
| `radius` | 0.5–500 px | 24 | radius of the blurred copy. Orton wants a big one — about a thirtieth of the short side. Small radii read as a sharpening halo, not as glow |
| `strength` | 0–200% | 55 | how much of the blended copy lands. 0 is a bit-exact pass-through, 100 is the full blend, past 100 washes out like a poster |
| `mode` | screen / soft light / multiply | screen | screen lifts the highlights (the classic look), soft light keeps local contrast, multiply darkens instead and turns the same recipe into a moody haze |
| `cap` | 20–100% | 100 | scale the blurred copy down before blending. 100 is the raw recipe, where screen lifts the whole shadow range; the darkroom version under-exposed that frame, which is roughly 60–80 |

## The maths

With `a` the original, `b` the blurred copy and `k = strength/100`:

```
out = a + k · ( m(a,b) − a )
```

| Mode | `m(a,b)` | Closed form |
|---|---|---|
| screen | `a + b − ab` | `out = a + k·b·(1−a)` |
| soft light | W3C formula | two branches at `b ≤ 0.5` |
| multiply | `a·b` | `out = a·(1 − k·(1−b))` |

The screen form reads as *push `a` towards white by `k·b`*. So `k = 0` is a
bit-exact pass-through, pure white stays white, and a pixel surrounded by black
does not move at all.

## One counter-intuitive bit

**Screen lifts flat areas too.** A uniform grey of 20 blurs to 20 and comes out
at 35:

```
0.078 + 0.8 × 0.078 × 0.922 = 0.136   → 35
```

That is not a bug — it is exactly why Orton looks milky: the whole shadow range
is raised a step. To bloom the highlights while the shadows stay put, pull
`cap` down to about 70: the blurred copy is multiplied by 0.7 before the blend,
so the lift shrinks with it. That is what the darkroom version did — the blurred
frame was under-exposed.

This project already shipped a one-click recipe in `plugin/tricks` (duplicate →
blur → cap the white point → screen). This operation is the same geometry as a
live filter, with the cap exposed as its own slider.

The regression therefore does not assert "nothing far away changes"; it asserts
that the glow falls back to the flat-field level beyond 3σ.

## When to use it

- backlit scenes, window light, weddings: the cheapest way to get atmosphere;
- not on commercial work that needs acuity — it softens detail at the same time;
- a large radius with a medium strength (24 / 55) reads more like light than a
  small radius with a big strength.

## Regression

The Orton half of `tools/check_orton_ksharpen.py` (10 assertions, no GIMP
needed): strength 0 is bit-exact / a flat field gives the same result at radius
2 and 60 (the blur is normalised, no edge darkening) / screen takes mid grey to
0.65 / soft light leaves a mid-grey flat field alone / multiply darkens / white
stays white / the area around a bright block is lifted / the glow falls off with
distance / beyond 3σ it settles at the flat-field level / alpha passes through.
