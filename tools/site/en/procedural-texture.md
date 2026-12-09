---
name: Procedural Texture
blurb: grow a texture from a formula — value noise, cells, fbm and turbulence over the pixel coordinates, one expression per channel.
---

`lb:procedural-texture` · menu **SuperMrWang → Pixel → Procedural Texture** · one input

Grow a texture from a formula instead of painting one. It shares the expression
engine with Equations, but the input pixels are **ignored**: all four channels
are computed from coordinates, and the result fills the frame.

This is Affinity Photo's **Procedural Texture**. Photoshop ships Clouds and
Fibers, GIMP ships noise generators — fixed generators you can re-seed and
re-scale but not rewrite. Being able to write the function is the difference:
stone, brick, wood, rust and torn paper are one engine with four different
formulas.

## Parameters

| Parameter | Range | Default | Meaning |
|---|---|---|---|
| `expr_r/g/b/a` | any expression | see below | channel formulas |
| `scale` | 1–4000 | 100 | **pixels per texture unit**; larger means bigger features |
| `seed` | 0–9999 | 0 | noise lattice offset. A new seed is a new texture, not a moved one |
| `space` | sRGB / linear | sRGB | as in Equations |
| `clamp` | on / off | on | as in Equations |

The default formula is the same on all three channels (grey clouds):

```
mix(0.15, 0.85, fbm(x, y))
```

`x` and `y` are **pixel coordinates divided by `scale`**. At scale 100 a 1024-px
image spans 10.24 texture units, and `fbm` has features about one unit across —
so you see roughly ten blobs. Smaller scale, finer texture.

`u`/`v` stay 0–1 regardless of scale. Use `u` for "one gradient no matter how
big the image is"; use `x` for "grain that is always three pixels".

## The four noise functions

| Function | Looks like | Good for |
|---|---|---|
| `noise(x,y)` | smooth patches, one random value per cell | sand, haze, base tone |
| `cell(x,y)` | hard-edged blocks, constant inside a cell | mosaic, brick, stone joints |
| `fbm(x,y)` | four octaves of `noise`, detail doubling each time | clouds, stone, terrain |
| `turb(x,y)` | four octaves of \|2n−1\|, creased | fire, rust, lightning |

`fbm` is normalised to 0–1 so changing the octave count does not change the
overall brightness. `turb` is normalised too, but its distribution sits nearer
the middle — it reads softer than `fbm` at the same contrast.

All four take two arguments and all four respond to `seed`, which is added to
the lattice hash: a different seed is a different texture, not a translation.

## Recipes

**Grey clouds / marble** — `mix(0.15, 0.85, fbm(x, y))`, scale 80–150.

**Brick** — blocks from `cell`, joints from `step`:

```
r: step(0.06, fract(x*0.5)) * step(0.06, fract(y))
```

**Wood** — a sine wave perturbed by noise:

```
r: 0.5 + 0.5*sin(x*0.6 + 6*fbm(x*0.05, y*0.05))
```

**Stone** — `fbm` plus `cell`, contrast pushed:

```
r: clamp(0.35 + 1.6*(fbm(x*0.08, y*0.08) - 0.5) + 0.15*cell(x, y), 0, 1)
```

**Torn edge** — threshold the alpha:

```
a: smoothstep(0.45, 0.55, fbm(x*0.1, y*0.1))
```

**Coloured clouds** (the screenshot above) — one barely-offset `fbm` per
channel:

```
r: mix(0.30, 0.90, fbm(x, y))
g: mix(0.25, 0.85, fbm(x+0.2, y+0.1))
b: mix(0.20, 0.80, fbm(x+0.4, y+0.25))
```

The offsets are the whole trick. Shift them by seven units and the three fields
are completely unrelated — rainbow noise, which is what the first version of
this screenshot looked like. Keep them under half a feature and you get warm
and cool drifting through the same cloud.

## It replaces the layer

This operator does not read the input, so the pixels underneath are **thrown
away**. Two safe ways to use it:

1. Make a new layer first, then apply it (tick preview in the filter dialog).
2. Put it on GIMP 3's **layer filter stack**: non-destructive, parameters stay
   editable, original pixels untouched.

When you use it as a texture layer, switch the layer mode to Overlay, Multiply
or Screen — on Normal it is an opaque sheet.

## Traps

- **`scale` is pixels-per-unit, not units-per-pixel.** Bigger numbers mean
  coarser texture, which reads backwards at first.
- **There is no integer division.** `x/2` is floating point; use `floor(x/2)` or
  `cell` for cells.
- **`fbm` flickers at a one-pixel scale.** Below scale 2 adjacent pixels land in
  different lattice cells and you get white noise — that is `noise` behaving
  correctly, not a bug.
- **It does not tile.** Value noise does not wrap, so opposite edges do not
  match. Seamless textures need your own wrapping.

## Regression

`tools/check_expr_family.py`: the default formula produces texture and is
opaque, the same seed reproduces, a new seed changes it, larger `scale` lowers
local variation, the input is genuinely ignored (black and white sources give
identical output), constant expressions give flat colour, the alpha expression
works, and `u` is monotonic across the frame.
