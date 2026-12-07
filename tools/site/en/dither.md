---
name: Dither
blurb: reduce continuous tones to a few levels and let dot density fool the eye: ten error-diffusion kernels and ordered dithering, computed in sRGB by default.
---

`lb:dither` · menu **SuperMrWang → Pixel → Dither** · one input

Reduce continuous tones to a handful of levels and let the density of the dots
suggest the rest. Two levels is pure black and white — print, e-ink and Game Boy
all live here; three to six levels give you "old newspaper" and fake process
colour.

From a distance it is a photograph; up close it is scattered black and white
sand. That contrast — order when you step back, chaos when you step in — is the
whole point, so **judge the effect at 1:1** (see the last section).

## Parameters

| Parameter | Range | Default | Meaning |
|---|---|---|---|
| `algorithm` | see below | Floyd–Steinberg | where and how much error is pushed |
| `levels` | 2–16 | 2 | levels per channel. 2 = pure black and white, 4 = newsprint |
| `mode` | grey / duotone / colour | grey | grey dithers luminance; duotone ramps black → ink; colour dithers each channel |
| `ink` | any colour | vermilion | duotone only: the second end of the ramp |
| `strength` | 0–150% | 100 | below 100 drops part of the error (cleaner); above 100 is dirtier and finer |
| `serpentine` | on / off | on | alternate scan direction; off gives Floyd–Steinberg's diagonal "worm" pattern |
| `linear` | on / off | off | see "why sRGB by default" |
| `seed` | 0–999999 | 1 | white noise only; the same seed is bit-identical |

### Kernels

| Name | Weights (relative to the current pixel) | Character |
|---|---|---|
| Floyd–Steinberg | right 7/16, down-left 3/16, down 5/16, down-right 1/16 | the 1976 original; the best detail/noise balance |
| Atkinson | six directions at 1/8 each, **sum 3/4** | deliberately discards 1/4 of the error. High contrast, hard grain, original Mac |
| Sierra Lite | right 2/4, down-left 1/4, down 1/4 | three taps, fastest, coarser grain than FS |
| Burkes | right 8/32, 4/32; next row 2/32, 4/32, 8/32, 4/32, 2/32 | wide two-row kernel, smoother than FS, finer noise |
| Stucki | right 8, 4; next row 2, 4, 8, 4, 2; row after 1, 2, 4, 2, 1 (/42) | wide three-row kernel, best detail retention, slowest |
| Jarvis–Judice–Ninke | right 7, 5; next row 3, 5, 7, 5, 3; row after 1, 3, 5, 3, 1 (/48) | widest three-row kernel, softest transitions, blurriest edges |
| Bayer 4×4 | 4×4 threshold matrix | no error diffusion. Regular crosshatch, mechanical "halftone" feel |
| Bayer 8×8 | 8×8 threshold matrix | same, finer grain, closer to blue noise |
| White noise | one random threshold per pixel | dirtiest grain but no directional artefacts |
| Threshold | fixed 0.5 | control case: no dithering, only hard edges |

## Algorithm

Raster-scan each pixel, quantise to `levels`, then push the difference between
"what it should have been" and "what was written" into not-yet-processed
neighbours using the kernel weights:

```
        X   7/16
 3/16  5/16  1/16
```

Each neighbour carries that debt into its own decision, and the debt travels
down and to the right until the whole image's average brightness returns to the
original — locally wrong, globally right. The scan order is raster;
`serpentine` reverses the direction on alternate rows, flipping how the error
propagates and breaking up FS's diagonal worm pattern.

Three-row kernels (Stucki / Jarvis) need both the next row and the row after it,
plus the current one: three `(w+2) × 3` float buffers, scrolled row by row. The
extra cell on each side keeps writes in bounds — the kernel pushes to `x-2` and
`x+2`.

### Why sRGB by default

The result of error diffusion is the *ratio* of black and white dots, and the
eye reads that ratio as brightness. sRGB 50% grey (128) carries only 21.6% of
the energy in linear light, so **diffusing in linear light turns 50% grey into
21.6% white dots** — the image goes muddy and the shadows clog up.

Photoshop and every tutorial work on sRGB-encoded values, and so does this
operator by default. GEGL's own `gegl:dither` works in linear light: measured
50% grey produced 21.5% white dots, which is why there is a second
implementation. The `linear` switch is there for cases that need physical
correctness, such as quantising textures in a linear workflow.

### Serial versus parallel

Error diffusion depends on both rows and columns and cannot be tiled — each
tile would diffuse on its own and leave seams at the boundaries. So the first
request computes the **whole image** into a private `GeglBuffer`, and every tile
after that copies from the cache. Any parameter change (algorithm, levels,
mode, strength, ink, scan direction, colour space, seed) invalidates it.

About 0.35 s at 1600×2400, 0.1 s at 1024×1024. Peak memory is three float
buffers — input + output + cache — about 180 MB at 1600×2400.

## About 1:1

Dithering relies on one dot being smaller than the eye can resolve. GIMP
downsamples before applying filters when zoomed out, so the dither pattern is
averaged into flat grey in the thumbnail — **it looks like nothing happened,
but the effect is correct**. Judge it with `1` for 100% zoom, or open the
export at native size.

The reverse works too: downsample to 1/4, dither, then scale back up for chunky
pixel-art grain.

## Regression

```
"D:/fastsoftware/GIMP 3/bin/gimp-console-3.2.exe" -i -d -f \
  --batch-interpreter=python-fu-eval \
  -b "exec(open(r'.../tools/check_dither.py').read())" --quit
```

39 assertions. Beyond "it ran", they check:

- 50% grey must dither to 50% white dots (±4%) — an sRGB criterion; a linear
  implementation lands at 21.6%;
- mean deviation of 16×16 block averages from the source on a ramp (FS < 4/255,
  relaxed to 16 for Atkinson, which discards error);
- largest jump in column means after 7-column smoothing < 8/255 — catches
  "tiled diffusion with no error across the boundary" seams;
- six diffusion kernels all differ; Bayer 4×4 has a 4-pixel period; white noise
  is byte-identical with the same seed;
- strength 0 degrades to pure threshold; strength 150 still yields two levels;
- duotone contains only black and ink; colour quantises each channel on its own.
