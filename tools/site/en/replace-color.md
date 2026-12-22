---
name: Replace Color
blurb: Photoshop-style Replace Color — a soft CIELAB selection around a sampled colour (fuzziness), with hue rotation, saturation scaling and lightness shifts only inside the selection; a swatch shows sample → result, as a live non-destructive filter.
---

`lb:replace-color` · menu **Colors → SuperMrWang → Color → Grade → Replace Color** · one input

No selection to draw: give a sample colour and a fuzziness, and the operation
picks out similar colours by itself, then shifts only their hue / saturation /
lightness.

- **GEGL id**: `lb:replace-color`
- **Menu**: `Colors → SuperMrWang → Color → Grade → Replace Color` (paired with the UI plug-in)
- **Type**: `GeglOperationPointFilter` (per pixel, no neighbourhood)
- **Properties**:

| Property | Type | Default | Meaning |
|---|---|---|---|
| `sample-r` / `sample-g` / `sample-b` | double | `0.90 / 0.30 / 0.25` | sampled colour, sRGB-encoded 0…1 |
| `fuzziness` | double | `40` | 0…200 — how far from the sample the selection reaches (0 = near-identical only) |
| `hue` | double | `0` | hue rotation −180…180 degrees |
| `saturation` | double | `0` | −100…100 (−100 = grey, +100 doubles saturation) |
| `lightness` | double | `0` | −100…100 — proportional move towards black (−) or white (+) |
| `strength` | double | `1.0` | 0…1, linear blend with the source |

## Algorithm

1. Sample and pixel are decoded with the sRGB EOTF → linear sRGB → XYZ (D65) →
   CIELAB; the distance is ΔE76 in Lab.
2. Fuzziness `f`∈[0, 200] maps to an outer radius `tol = 2 + 0.40·f` and an
   inner radius `inner = 0.30·tol`: weight 1 for `d ≤ inner`, a smoothstep
   falloff to 0 at `tol`, 0 beyond. At `f = 0` (`tol = 2`) only near-identical
   colours match.
3. Pixels with weight `w > 0` go to HSL:
   - `h += hue / 360` (wrapping)
   - `s *= 1 + saturation / 100`, clamped to 0…1
   - `lightness ≥ 0`: `l += (lightness/100)·(1 − l)`; otherwise `l += (lightness/100)·l`
4. Blend with the source by `w × strength`; alpha is untouched.

Hue / saturation / lightness all 0, or `strength = 0`: byte-identical to the
input.

## Usage

- The dialog: colour swatch (opens a chooser with an eyedropper), fuzziness /
  hue / saturation / lightness / strength sliders, and a strip showing the
  sample colour on the left and its result on the right; the status line
  mirrors the hex values.
- Opening inserts a temporary copy above the layer and updates the canvas live;
  Apply attaches a live filter that re-opens with its values (never a second
  one), or bakes into the layer.
- State string: `r1 sample_r sample_g sample_b fuzziness hue saturation lightness strength`.
- PDB: `lb-plugin-replace-color(image, drawable, params, output)` with `output`
  `filter` (default) or `replace`.
- Regression: `tools/check_replace_color_ui.py` (81 checks, real GIMP).
