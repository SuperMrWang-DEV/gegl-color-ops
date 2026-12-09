---
name: Equations
blurb: write a formula per channel — pixels, coordinates and 31 functions from sin to fbm, evaluated once per pixel.
---

`lb:equations` · menu **SuperMrWang → Pixel → Equations** · one input

Write a formula per pixel. Four expressions, one per channel, each able to read
the current pixel, its coordinates and the image size, and to call 31
functions from `sin` to `fbm`.

This is Affinity Photo's **Equations** filter. Photoshop has nothing like it and
neither does GIMP. Script-Fu scripts a *sequence of operations* on the whole
image; a formula describes the *value of one pixel*. A script can duplicate a
layer and apply a filter; a formula can say "red here equals red three pixels
up", which is not a layer operation at all.

## Parameters

| Parameter | Range | Default | Meaning |
|---|---|---|---|
| `expr_r` / `expr_g` / `expr_b` | any expression | `r` `g` `b` | channel formulas |
| `expr_a` | any expression | empty | **empty keeps the original alpha**; `1` is opaque |
| `space` | sRGB / linear | sRGB | see "which space" |
| `clamp` | on / off | on | off leaves overshoot for 32-bit float work |

The four channels are independent — change only red and green/blue pass through
untouched. A malformed expression passes the whole image through unchanged and
logs one warning; it never writes half an image.

## Names

| Name | Meaning |
|---|---|
| `r` `g` `b` `a` | this pixel's components, 0–1 |
| `x` `y` | pixel coordinates, top-left is 0 |
| `w` `h` | image width and height in pixels |
| `u` `v` | `(x+0.5)/w` and `(y+0.5)/h`, 0–1 |
| `pi` `e` | constants |
| `seed` | noise lattice offset, default 0 |

`u`/`v` use pixel centres, so a gradient built on `u` starts half a pixel in.
Use `x/(w-1)` when you want the ends to land exactly on 0 and 1.

## Functions

| Group | Functions |
|---|---|
| rounding | `abs` `floor` `ceil` `round` `trunc` `sign` `fract` |
| power / log | `sqrt` `pow(a,b)` `exp` `log` `log10` |
| trig | `sin` `cos` `tan` `asin` `acos` `atan` `atan2(y,x)` |
| range | `min` `max` `mod(a,b)` `step(edge,x)` `clamp(x,lo,hi)` |
| blend | `mix(a,b,t)` `smoothstep(e0,e1,x)` `if(c,a,b)` |
| noise | `noise(x,y)` `cell(x,y)` `fbm(x,y)` `turb(x,y)` |

`log` is natural log, as in C. `mod` and `%` return a non-negative remainder
(`mod(-1,3) = 2`), so stripes and angle wraparound do not break at zero.
`step(edge, x)` is `x >= edge ? 1 : 0` — threshold first, as in GLSL.

## Precedence

Loosest to tightest:

```
? :        ternary, right associative
||
&&
==  !=
<  >  <=  >=
+  -
*  /  %
^          power, right associative, tighter than unary minus
-  !       unary
```

So `-r^2` is `-(r^2)`, the way maths and spreadsheets write it. Comparisons
return 1 or 0, so `(r > 0.5) * 0.2` is a usable coefficient.

## What people use it for

**Invert** — `1-r` `1-g` `1-b`.

**Solarise** — `abs(1-2*r)`: shadows flip up, highlights flip down, the seam is
at 0.5.

**Split tone by luminance** —

```
r:  r + 0.12*(1-r)      warm the shadows
b:  b + 0.15*r          cool the highlights
```

**Channel swap** — `r: b`, `b: r`. The screenshot on this page turns the red
apple blue with exactly that.

**A gradient you never have to draw** — `r: x/(w-1)`.

**Stripes** — `r: 0.5 + 0.5*sin(x*0.4)`.

**A mask out of luminance** — `r: r * step(0.6, r)` keeps only the bright part.

## Which space

The default is **sRGB-encoded**: `r = 0.5` is the 128 the colour picker shows,
so the numbers in your formula match the numbers on the sliders. Affinity
behaves the same way.

Switching to **linear** makes `r` light intensity. The same `r*0.5` turns 128
into 64 in encoded space but into 92 in linear (0.216 halved is 0.108, which
re-encodes to 0.36). Use linear for physically correct blending; use sRGB when
you want the number to mean the grey you see.

## Cost

The expression compiles once; each pixel is then one array walk and a switch.
On 1024×1024 the default `r` takes about 0.06 s, and something like
`0.5 + 0.3*(fbm(x*0.02, y*0.02) - 0.5)` about 0.5 s — `fbm` is four value-noise
lookups, four hashes each. Three to five times slower than hand-written C, in
exchange for trying a formula without recompiling anything.

## Traps

- **Empty is not zero.** An empty `expr_a` keeps the alpha; `1` makes it
  opaque; `0` makes it fully transparent.
- **Turning `clamp` off only matters on float images.** An 8-bit save clamps to
  0–255 regardless.
- **Coordinates shrink in preview.** At 50% preview `x` is a half-resolution
  coordinate, so `x/(w-1)` still spans 0–1 but `sin(x*0.4)` looks twice as
  coarse. Judge at 1:1.
- **This changes pixel alpha, not a layer mask.** The mask is a separate chain.

## Regression

`tools/check_expr_family.py` (45 assertions, gegl CLI, no GIMP): identity,
arithmetic, coordinate endpoints, function values, ternary and precedence,
reproducible noise, sRGB vs linear, failed compile passes through, and the
empty-vs-zero alpha distinction. The same script also covers
`procedural-texture` and `band-pass`.
