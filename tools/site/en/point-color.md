---
name: Point Color
blurb: RAW-editor Point Color — select similar pixels with independent hue / saturation / lightness range windows around a sampled colour, then shift hue, saturation and lightness only inside the selection; a swatch shows sample → result, as a live non-destructive filter.
---

`lb:point-color` · menu **Colors → SuperMrWang → Color → Grade → Point Color** · one input

Pick one colour and three range sliders decide how much of the image counts as
"the same colour"; only those pixels get shifted.

- **GEGL id**: `lb:point-color`
- **Menu**: `Colors → SuperMrWang → Color → Grade → Point Color` (paired with the UI plug-in)
- **Type**: `GeglOperationPointFilter` (per pixel, no neighbourhood)
- **Properties**:

| Property | Type | Default | Meaning |
|---|---|---|---|
| `sample-r` / `sample-g` / `sample-b` | double | `0.90 / 0.35 / 0.25` | sampled colour, sRGB-encoded 0…1 |
| `range-hue` | double | `30` | 0…100 — 0 narrow, 100 the whole hue circle |
| `range-sat` | double | `60` | 0…100 — 0 narrow, 100 all saturations |
| `range-light` | double | `50` | 0…100 — 0 narrow, 100 all lightness |
| `smoothness` | double | `50` | 0…100 — 0 hard box, 100 the whole window fades out |
| `shift-hue` | double | `0` | −100…100, maps to −180…+180 degrees |
| `shift-sat` | double | `0` | −100…100 (−100 = grey, +100 = double) |
| `shift-light` | double | `0` | −100…100 — proportional move towards black (−) or white (+) |
| `amount` | double | `1.0` | 0…1, linear blend with the source |

## Algorithm

1. Sample and pixel are converted to sRGB-encoded HSL (h, s, l in 0…1).
2. Each axis gets an outer half width from its range `r`∈[0, 100]:
   `outer_h = 0.5·(0.04 + 0.96·r/100)` for hue, `outer = 0.04 + 0.96·r/100` for
   saturation and lightness; the inner half width is `outer·(1 − smoothness/100)`.
   Weight is 1 up to `inner`, a smoothstep falloff to 0 at `outer`, 0 beyond.
   Hue uses the circular shortest distance; a near-grey sample (s < 0.02) drops
   the hue axis.
3. The three weights multiply (`w = w_h · w_s · w_l`). Pixels with `w > 0` go to
   HSL:
   - `h += shift_hue · 0.005` (±100 maps to ±half a turn)
   - `s *= 1 + shift_sat / 100`, clamped to 0…1
   - `shift_light ≥ 0`: `l += (shift_light/100)·(1 − l)`; otherwise `l += (shift_light/100)·l`
4. Blend with the source by `w × amount`; alpha is untouched.

All shifts 0, or `amount = 0`: byte-identical to the input.

## Usage

- The dialog: colour swatch (opens a chooser with an eyedropper), four **Range**
  sliders (hue / saturation / lightness / smoothness), four **Shift** sliders
  (hue / saturation / lightness / amount), and a strip showing the sample colour
  on the left and its result on the right; the status line mirrors the hex values
  and the ranges.
- Opening inserts a temporary copy above the layer and updates the canvas live;
  Apply attaches a live filter that re-opens with its values (never a second
  one), or bakes into the layer.
- State string: `p1 sample_r sample_g sample_b range_hue range_sat range_light smoothness shift_hue shift_sat shift_light amount`.
- PDB: `lb-plugin-point-color(image, drawable, params, output)` with `output`
  `filter` (default) or `replace`.
- Regression: `tools/check_point_color_ui.py` (80 checks, real GIMP).
