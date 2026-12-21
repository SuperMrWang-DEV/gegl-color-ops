---
name: Gradient Map
blurb: map pixel luminance through any colour ramp — GIMP's built-in Gradient Map without the destructive step: stops live in the filter, travel with the XCF, and can be re-edited or stacked at any time.
---

`lb:gradient-map` · menu **Colors → SuperMrWang → Color → Look → Gradient Map** · one input

A GEGL filter that maps pixel luminance onto an arbitrary colour ramp — the
non-destructive version of GIMP's built-in Gradient Map. The stops live inside
the filter, are saved with the XCF, and can be changed or stacked at any time.

- **GEGL id**: `lb:gradient-map`
- **Menu**: `Colors → SuperMrWang → Color → Look → Gradient Map` (paired with the UI plug-in)
- **Type**: `GeglOperationPointFilter` (per pixel, no neighbourhood)
- **Properties**:

| Property | Type | Default | Meaning |
|---|---|---|---|
| `stops` | string | `""` | colour stops `pos:r,g,b;pos:r,g,b;…`, both pos and sRGB-encoded channels in 0…1; empty = black to white. At most **512 colour stops** are parsed (the rest ignored); RGB only, no opacity stops |
| `source` | enum | `luma` | scalar source: `luma` (Rec.709 weights in the sRGB domain), `lab` (CIELAB L* / 100), `avg` (RGB average) |
| `interp` | enum | `linear` | interpolation between adjacent stops: `linear`, `smooth` (smoothstep) |
| `reverse` | boolean | `false` | reverse: map highlights to the dark end of the ramp |
| `strength` | double | `1.0` | 0…1, blends the mapped colour back towards the source |

## Algorithm

1. The stop string is parsed into a local table at the start of every
   `process()` call (`g_strsplit` + `g_ascii_strtod`, locale-independent) and
   sorted by position; with no stops it falls back to `0:0,0,0;1:1,1,1`. Parsing
   is capped at **512 stops**, anything beyond is ignored; equal positions act as
   a hard step (the later stop wins).
2. Each pixel takes a scalar `t` in the perceptual format `R~G~B~A float`
   (sRGB-encoded values):
   - `luma`: `0.2126 r + 0.7152 g + 0.0722 b`
   - `lab`: sRGB → linear → Y → CIELAB `L* / 100`
   - `avg`: `(r + g + b) / 3`
3. With `reverse`, `t = 1 − t`; the ramp is evaluated between stops according
   to `interp` (equal-position stops act as a step, taking the latter).
4. `out = src + (mapped − src) × strength`; alpha is preserved.

## Usage

In GIMP open `SuperMrWang → Color → Look → Gradient Map → Gradient Map (UI)…`
and pick a gradient (the list is read directly from GIMP's own gradients); or
attach the operation directly:

```python
filt = Gimp.DrawableFilter.new(layer, 'lb:gradient-map', 'Gradient Map')
cfg = filt.get_config()
cfg.set_property('stops', '0.0000:0.0000,0.0000,0.0000;1.0000:1.0000,1.0000,1.0000')
cfg.set_property('source', 'luma')
filt.update()
layer.append_filter(filt)
```

The companion plug-in `plugin/gradient-map` calls `Gimp.gradients_get_list()`,
samples the chosen gradient with `get_uniform_samples(64, False)`, drops
collinear points and writes the result into `stops`; regression lives in
`tools/check_gradient_map_ui.py`.
