---
name: AgX Tone Mapping
blurb: AgX-style display transform after Blender and darktable — primaries inset, per-channel log exposure with a scaled-sigmoid S-curve, hue preservation and outset; highlights roll off smoothly without the colour skew of per-channel curves, as a live non-destructive filter.
---

`lb:agx` · menu **Colors → SuperMrWang → Color → Look → AgX** · one input

An AgX-inspired display transform after Blender's AgX and darktable's AgX module:
primaries inset → per-channel log exposure with a three-part scaled-sigmoid curve →
saturation and hue restoration → primaries outset → sRGB encode and blend by
strength.

- **GEGL id**: `lb:agx`
- **Menu**: `Colors → SuperMrWang → Color → Look → AgX` (paired with the UI plug-in)
- **Type**: `GeglOperationPointFilter` (per pixel, no neighbourhood)
- **Properties**:

| Property | Type | Default | Meaning |
|---|---|---|---|
| `exposure` | double | `0.0` | exposure shift in EV before the curve (multiplies linear RGB by `2^exposure`), −6…6 |
| `white-ev` | double | `2.5` | input level mapped to white, in stops relative to 18% mid-grey (0.5…10) |
| `black-ev` | double | `-8.0` | input level mapped to black, in stops relative to 18% mid-grey (−16…−0.5) |
| `contrast` | double | `2.4` | slope of the curve around the pivot, normalised against the 16.5 EV default range (0.5…10) |
| `toe-power` | double | `1.5` | curvature of the shadow toe (0.5…8) |
| `shoulder-power` | double | `1.5` | curvature of the highlight shoulder (0.5…8) |
| `saturation` | double | `1.0` | post-curve saturation around Rec.709 luma in the encoded domain (0…3, 0 = monochrome) |
| `preserve-hue` | double | `0.6` | how much of the pre-curve hue is mixed back along the shortest arc (0…1) |
| `primaries` | double | `1.0` | strength of the AgX primaries inset / outset (0…1; 0 = plain per-channel curve) |
| `strength` | double | `1.0` | blends the result back towards the source (0…1; 0 is the original) |

## Algorithm

1. The input is the perceptual format `R~G~B~A float` (sRGB-encoded values). It is
   decoded to linear RGB and multiplied by `2^exposure`.
2. Multiply by the inset matrix: Blender's AgX Log inset constants, interpolated
   linearly between the identity and full strength by `primaries`. Row sums are
   always 1, so greys stay put; the outset matrix is its inverse.
   ```
   0.856627153315983  0.0951212405381588  0.0482516061458583
   0.137318972929847  0.761241990602591   0.101439036467562
   0.11189821299995   0.0767994186031903  0.811302368396859
   ```
3. Remember the HSV hue after the inset (when `preserve-hue > 0`).
4. Per channel, log exposure:
   `x = (log2(max(c / 0.18, 1e-6)) − black_ev) / (white_ev − black_ev)`, clamped to
   0…1.
5. Three-part curve (`pivot_x = −black_ev / range`, `pivot_y = 0.18^(1/2.2)`,
   `slope = contrast × range / 16.5`):
   - `x < pivot_x`: scaled sigmoid `scale·σ(slope·(x−tx)/scale) + ty`; if the
     curvature cannot be reached it falls back to a power function `coef·x^p`
     (darktable's toe fallback);
   - straight line `slope·x + intercept` through the pivot (with
     `toe_tx = sh_tx = pivot_x` its width is zero and it is met only at
     `x = pivot_x`, where toe and shoulder join);
   - `x > pivot_x`: the same scaled-sigmoid form as shoulder, with a power fallback
     when it cannot be concave enough;
   - the result is clamped to `[0, 1]`.
6. Encoded-domain saturation: scale around Rec.709 luma
   `0.2126r + 0.7152g + 0.0722b`.
7. Linearise: `pow(·, 2.2)`.
8. Hue restoration: when `preserve-hue > 0`, mix the hue remembered in step 3 back in
   HSV by shortest distance on the hue circle
   (`original + (1 − mix)·shortest(processed − original)`) and convert back to RGB.
9. Multiply by the outset matrix, clamp to 0…1 and encode to sRGB.
10. `out = src + (agx − src) × strength`; alpha is preserved.

`contrast` is normalised against the 16.5 EV default range, so changing `white-ev` /
`black-ev` does not alter the contrast around the pivot. `toe-power` and
`shoulder-power` currently travel only in properties and the state string, not in the
dialog.

## Usage

Menu `SuperMrWang → Color → Look → AgX → AgX (UI)…`: pick a preset (AgX Base /
Punchy / Smooth / Neutral) or drag the sliders; the plot above shows the actual tone
curve for the current settings. Or attach the operation directly:

```python
filt = Gimp.DrawableFilter.new(layer, 'lb:agx', 'AgX')
cfg = filt.get_config()
cfg.set_property('exposure', 0.0)
cfg.set_property('white-ev', 2.5)
cfg.set_property('black-ev', -8.0)
cfg.set_property('contrast', 2.4)
cfg.set_property('preserve-hue', 0.6)
cfg.set_property('primaries', 1.0)
filt.update()
layer.append_filter(filt)
```

The matching plug-in `plugin/agx/agx.py` mirrors the formulas in Python
(`eval_pixel`); the regression `tools/check_agx_ui.py` (88 checks) compares real
pixels within 2 codes.
