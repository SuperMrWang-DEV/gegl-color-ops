---
name: Component Observe
blurb: Turn one colour component into an image you can actually look at — a grey hue / saturation / lightness map, or a colour map with the light taken out.
---

Flatten one colour component into **an image you can look at**: hue, saturation and
lightness each come out as a grey map, or hue and saturation stay while lightness is
flattened, giving a colour "colour map".

The four `Observe` menu items (Hue Map / Saturation Map / Lightness Map / Colour Map)
are this operator. It can also sit on a layer as a filter and be deleted afterwards.

```
image ──lb:component-observe──> grey hue / saturation / lightness map
                                or a colour map with lightness removed
```

## Not the same as component splitting

The `lb:hsl-dual` family produces **intermediate data**: the components are packed into
a colour data image, edited with curves, then recomposed by `lb:hsl-compose`. Looking
at that data image on its own means nothing.

This operator is a **reading**: the output is meant to be looked at. One map per
component, no round trip.

| | `*-dual` + `*-compose` | `lb:component-observe` |
|---|---|---|
| Purpose | edit (change a component, restore) | observe (judge casts, saturation spread) |
| Output | colour data image, meaningless alone | grey map / viewable colour map |
| Restore | yes (compose, ≤ 0.5 code) | colour map + lightness map rebuild it in Color mode |

## Four spaces

`space` decides how (h, s, v) is computed. The four definitions follow the appendix
table of *The Basic Principles of Colour-Point Movement and its Photoshop
Implementation* (Guzhen Yiyun, 2023):

| Space | Hue h | Saturation s | Lightness v |
|---|---|---|---|
| `hsv` | channel-ratio angle | C / V | max |
| `hsl` | channel-ratio angle | C / (1−\|2L−1\|) | (max+min)/2 |
| `hsi` | cosine angle | 1 − min/I | (R+G+B)/3 |
| `hsy` | channel-ratio angle | C (raw chroma) | 0.30R + 0.59G + 0.11B |

with `C = max − min`. HSV, HSL and HSY share the same hue angle; HSI uses the cosine
definition and differs by up to 1.117°.

`hsy`'s saturation is the **raw chroma**, not normalised — that is the article's
definition, and the only real difference from HSV besides the Rec.601 lightness.

## Four components

| `component` | Output | What it shows |
|---|---|---|
| `hue` | grey = h/360 | hue distribution; neutrals fade to 50% grey |
| `saturation` | grey = s | where the image is vivid vs nearly neutral |
| `value` | grey = v | brightness structure (follows `space`) |
| `color` | colour = HSL(h, s, `color-lightness`) | the image with the light taken out |

### Why the hue map must fade

The hue angle of a grey pixel is 0/0: when `max == min` both numerator and denominator
vanish, and what comes out is noise. Left alone, hair, shadows and white walls break
into solid black or white blocks — exactly the artefact in the article's "hue" panel on
page 3, which the author files under "invalid end planes" in chapter 5.

The operator applies

```
w = smoothstep(0, hue-fade, max − min)
out = 0.5 + w · (h/360 − 0.5)
```

pulling neutrals back to 50% grey while saturated areas pass through. `hue-fade = 0`
returns the raw angle (and the artefact); `0.3` keeps only the most saturated colours.

### Colour map + lightness map rebuild the image

GIMP's Color blend mode takes HSL hue and saturation from the top layer and lightness
from the bottom one. So:

```
Lightness Map (grey)        <- bottom
Colour Map (Color mode)     <- top
──────────────────────────
= the original (≤ 3 codes, 8-bit quantisation)
```

Swap the colour map for a black-and-white adjustment and you get "change colour, keep
the light"; swap it for a hue rotation and you get "recolour everything, brightness
untouched". This is the "separation and restoration of colour and lightness" the
article describes.

For the round trip to hold, the colour map must use `space = hsl`: Color mode reads
HSL's S, and an HSV-encoded S does not match.

## Parameters

| Parameter | Default | Meaning |
|---|---|---|
| `space` | `hsv` | see above. HSV for observing; `hsl` for restoring |
| `component` | `hue` | see above |
| `hue-fade` | 0.12 | chroma below which the hue map fades to 50% grey |
| `color-lightness` | 0.5 | fixed HSL lightness of the colour map |

## Notes

- **The hue map always tears at red**: h just under 1 is white, just over 0 is black,
  so one red patch comes out half white, half black. That is the price of laying a
  circle out on a line, not a bug. Pair it with the saturation map to read hue
  continuity.
- `hsy`'s saturation is raw chroma and reads lower than HSV's S, especially in dark
  colours. Do not compare the two directly.
- The observe layers are copies with a layer filter: parameters stay editable
  (right-click the copy → Filters), deleting the layer removes everything, and the
  source pixels are never written.

## Verified

`tools/check_component_observe.py`: four spaces × four components against a Python
reference over 20 patches, worst deviation 1 code (8-bit quantisation); colour map +
lightness map rebuild the original within 3 codes. `tools/check_observe.py`: layer
structure, filter and numeric behaviour of the four menu items.
