---
name: Bleach Bypass
blurb: lay a desaturated copy back over the original — the contrast hardens, the highlights blow out, and the colour drains away.
---

`lb:bleach-bypass` · menu **SuperMrWang → Color → Look → Bleach Bypass** · one input

Skip the bleach step in film processing and the silver stays in the emulsion:
colour drains out and the tone curve hardens. Cinematographers use it for a
dirty, cold, hard look. Digitally it is *duplicate → desaturate → set blend to
Overlay → tune opacity* — four steps, none of them live.

## Parameters

| Parameter | Range | Default | What it does |
|---|---|---|---|
| `desaturate` | 0–100% | 100 | how far the copy is pulled towards grey. 100 is the classic recipe (fully neutral copy); lower keeps some of the copy's colour and reads softer |
| `strength` | 0–200% | 100 | how much of the blend lands. **0 is the master switch** — a bit-exact pass-through |
| `mode` | overlay / hard light / soft light | overlay | overlay is the classic; hard light is the same curve applied the other way round and bites harder; soft light is the gentle version |
| `saturation` | 0–100% | 75 | pull the finished result back towards grey. 0 is fully neutral |
| `contrast` | 0–100% | 0 | an extra S-curve on top of the blend |

## The maths

With `c` the original, `g` the desaturated copy and `k = strength/100`:

```
g   = (max(c) + min(c)) / 2          ← Photoshop's Desaturate command
gd  = c + desat · (g − c)
m   = overlay(c, gd)
out = c + k · (m − c)
```

`overlay(b,s) = b<0.5 ? 2bs : 1−2(1−b)(1−s)`, the W3C compositing formula.

`g` uses `(max+min)/2` rather than luma because that is what Photoshop's
Desaturate command computes (HSL's `L`). Luma sits a step green of every
tutorial screenshot.

## The counter-intuitive bit: only the highlights fade

You would expect "desaturated copy + overlay" to wash the whole frame out. It
does not. With all three channels below 0.5, both branches of overlay are `2bs`:

```
out_max / out_min = (2·max·s) / (2·min·s) = max / min
```

**Exactly unchanged.** A dark colour keeps every bit of its saturation.

With all three channels above 0.5 the screen branch pulls the ratio towards 1
and chroma falls. Across 0.5 it depends on `max+min`: exactly 1 (a mid-grey) is
untouched, and the further from 1 the more it moves.

So the recipe reads as **harder contrast, blown highlights, dark colour intact**
— which is what the real process does, silver piling up in the highlights. The
"washed out" part is a separate step, and that is the `saturation` parameter.

Two assertions guard this: the dark swatch `(120,60,40)` comes out at the same
0.667 saturation, and the bright swatch `(230,200,180)` drops from 0.217 to 0.08.

## When to use it

- **War, industrial, street** — dirty, hard, cold, straight out of the box;
- **Portraits** — the skin goes pale and bloodless; `saturation` 60–70 works well;
- **Not on product shots** — once the highlights clip, the material is gone.

On hard light, drop `strength` to about 70 or the shadows crush into one block.

## Regression

The bleach part of `tools/check_tricks3.py` (13 assertions, no GIMP needed):
strength 0 is bit-exact / shadows darken / mid-grey barely moves / highlights
lift / white stays white / saturation 0 is fully grey / 50 sits nearer grey than
100 / a dark colour keeps its saturation exactly / a bright colour loses it /
the three modes differ / contrast pushes the shadows down / alpha passes
through.
