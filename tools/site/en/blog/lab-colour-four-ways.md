---
title: Four ways to grade in Lab inside GIMP: levels, decompose, layers, curve dialog
date: 2026-12-02
lede: The same goal — grading in Lab — has four completely different implementations. What separates them is not whether they can adjust, but how the three components are fed into the mapping. That decides precision, reversibility, and what you actually see in the layers panel.
tags: Lab, Levels, Curves, Grading
cover: assets/blog/lab-colour-four-ways/four-ways.png
---

Pull a curve in RGB and the three channels are coupled: brighten what you meant to brighten and
blue shifts; kill a yellow cast and lightness drops with it. CIELAB separates the two —
**L\* is perceptual lightness, a is the green–magenta axis, b is the blue–yellow axis**. Move L
and only brightness changes; move b and only warmth changes. That decoupling is the entire point
of Lab grading.

But "grade in Lab" is not an implementation. Between GIMP's menu and the final pixel there are
four routes, we built all four, and we measured what each one costs:

| Route | Menu | Mapping shape | Intermediate state | Identity round-trip (float / 8-bit) |
|---|---|---|---|---|
| [① Lab Levels](../ops/lab-levels.html) | `SuperMrWang → Levels → LAB Levels` | three points + gamma | not separable | LUT; limited by layer depth |
| [② Split · single](../plugins/lab-split-curves.html) | `Curves → Lab Split (Curves) · single` | three free curves | one data layer | 0.0024 code / 0.49 code |
| [③ Split · multi](../plugins/lch-split-curves.html) | `Curves → Lab Split (Curves) · multi` | three free curves | two layers, switchable | 0.0044 code / 0.49 code |
| [④ Curve dialog](../ops/lab-curves.html) | `Curves → LAB Curves` | three free curves | not separable | 0 (float, in-op) |

The real dividing line is how the three components are delivered to the mapping. That is the
order below.

![The four Lab routes at a glance](../assets/blog/lab-colour-four-ways/four-ways.png "One panel per route: top-left ① Lab Levels dialog; top-right ② the data image from `lb:lab-dual`; bottom-left ③ the LCh decompose data layer; bottom-right ④ the LAB Curves dialog")

## 1. The shared floor

All four stand on the same base: babl's `CIE Lab alpha float`, **D50 white point**, the same
numeric contract as GIMP's native Lab tools. The ranges are physical, not 0–1:

```math
L^* \in [0, 100], \qquad a, b \in [-128, 127], \qquad \text{neutral} = (L^*,\ 0,\ 0)
```

Neutral 0 on the a and b axes sits at **50.2%** of the range, not the centre. That detail
resurfaces in every route: levels splits the axis around it, curves align it with the middle of
the horizontal axis, the decompose route simply shifts it with `(a+128)/255`.

One ceiling is shared too: **on an 8-bit image each Lab component has only 256 levels**. Any
route that round-trips through an 8-bit container lands at roughly 0.49 code — that is the
container, not the algorithm. What actually separates the routes is float precision, and how
many encode/decode passes each one makes.

## 2. Route ①: Lab Levels, the limit of a three-point map

Levels is the cheapest route: per component, an input black/white pair, a gamma, and an output
black/white pair.

```math
x \leftarrow \operatorname{clamp}(x,\ i_{lo},\ i_{hi}), \qquad
x' = \begin{cases}
o_{lo} + u_{-}^{1/\gamma}\,(0 - o_{lo}), & x < 0 \\[6pt]
o_{hi}\, u_{+}^{1/\gamma}, & x \ge 0
\end{cases}
```

The interesting part is a and b: they are split at **0 as the neutral axis** into a negative and
a positive half, each normalised to `[0,1]` before gamma. That way `x = 0` (neutral grey) never
moves, whatever gamma you choose — otherwise one midtone tweak would tint every grey in the
frame. L takes the ordinary single-segment map over 0–100.

The implementation precomputes a LUT and does one lookup per pixel. It also does two things
curves cannot: crossed black/white points are swapped automatically (that is an inversion), and
the output can be reversed — **a negative is only possible with levels**.

The limitation is hard: three points cannot describe a shape. "Lift the midtones only, hold both
ends" or "raise one whole band of lightness" is not expressible. At that moment you switch route.

![Lab Levels dialog](../assets/blog/lab-colour-four-ways/lab-levels.png "The `lb:lab-levels` dialog: pick the L / a / b channel, set input and output black/white points and gamma, with a live histogram in the middle")

## 3. Route ②: split single — pack three components into one image

Free curves need a curve widget that can read Lab components. GIMP's `gimp:curves` works on one
channel at a time, and Lab has three. The direct answer: **encode Lab as an RGB data image**.

`lb:lab-dual` does exactly that:

```
R = (a + 128) / 255      G = (b + 128) / 255      B = L* / 100
```

The numbers in that image are data, not colour. Each channel gets a `gimp:curves` (R drives a,
G drives b, B drives L), and `lb:lab-compose` converts back to real colour. Five nodes in total:

```
decompose → a curve → b curve → L curve → compose
```

![Lab decompose data layer](../assets/blog/lab-colour-four-ways/lab-dual.png "The output of `lb:lab-dual`: R=(a+128)/255, G=(b+128)/255, B=L*/100 — it looks like a strange image, but each channel is the component itself")

Why must a and b share one image instead of one layer each? Because **a and b are cartesian**.
GIMP only offers LCh's Chroma and Hue component blend modes, which are the polar form of a and
b — changing hue slides the chroma vector around a circle and cannot move a alone. Independent
a and b mapping requires an encoder that reads both and converts them back together. This is a
real engineering difference between Lab and LCh, not laziness.

The cost is two encode passes, plus 8-bit quantisation in between: **0.0024 code** for a float
identity round-trip, **0.49 code** at 8 bits. What you buy is a native curve widget, three
separately editable curves, a filter chain visible in the layers panel, and XCF persistence.

## 4. Route ③: split multi — one more layer, one more switch

a and b cannot be separated, but can L be pulled out on its own? Yes, because **L\* is the same
quantity in Lab and LCh**, exact to the bit. So multi mode builds two layers:

```
lower: decompose → a curve → b curve → compose     mode Normal
upper: source → L curve → lightness only           mode LCh Lightness
```

The lower layer computes "original lightness + adjusted a/b"; the upper replaces lightness via
the LCh Lightness blend mode. Switch the upper layer off and you see "hue moved, brightness did
not" — the comparison single mode cannot give you, and the best single moment to put on camera.

The price: one extra layer, one extra encode pass, **0.0044 code** for a float identity
round-trip (nearly double single, still in the thousandths); and a second semantic layer in the
panel ("this one uses a blend mode, that one is Normal") that is easy for a collaborator to break.

## 5. Route ④: the curve dialog — no decompose, look up inside the op

The first three routes work at the level of GIMP layers and blend modes. The fourth leaves that
level entirely: the whole mapping lives inside one GEGL operation.

`lb:lab-curves` has three steps, all internal, with no intermediate image:

```
babl → Lab → three curves, 1024-point LUT each → babl → RGB
```

No encode/decode, so no encode quantisation: **the float identity round-trip error is 0**, output
bit-identical to input. Expressiveness matches the decompose route, without the two data passes.

The curve kernel is **Fritsch–Carlson monotone cubic Hermite**, not a natural spline. A spline
overshoots between control points: draw a "steep then flat" curve and the flat section bulges
above its own control points. On L that is a visible banding step; on a/b it is a phantom halo of
colour around neutral grey. Fritsch–Carlson clamps each tangent pair inside a circle of radius
`3|d|`, so the interpolation cannot leave the interval bounded by its neighbours. That constraint
is a precondition for drawing Lab curves, not a precision tweak.

The limits are worth stating: the curve is a **strict 0–1 map**, unlike levels it cannot cross
output black/white, so no negative; the parameter is a string
(`"L 0,0 …|a 0,0 …|b 0,0 …"`) stored on the filter, readable again next time the dialog opens —
which also means it cannot be switched off in stages.

One implementation trap deserves its own line: ranges must follow **babl's internal units**, not
the property units. `CIE LCH(ab) float` is physical (L 0–100, C 0–132, h 0–360) while `HSVA` and
`CMYKA` are 0–1 internally. Copy the ranges from `color-levels.h` and a hue of 18 becomes eighteen
full turns.

![LAB Curves dialog](../assets/blog/lab-colour-four-ways/lab-curves.png "The LAB Curves dialog: live preview on the left, three component curves on the right (an S-curve on L here), output as a live filter or written into the layer")

## 6. Side by side

| | ① Levels | ② split single | ③ split multi | ④ curve dialog |
|---|---|---|---|---|
| How components enter | independent LUTs | one data image, three `gimp:curves` | data image + LCh Lightness layer | LUTs inside the op |
| Nodes / layers | 1 filter | 5 nodes, 1 layer | 5 nodes, 2 layers | 1 filter |
| S-curve capable | no | yes | yes | yes |
| Intermediate visible | no | no | **yes** (L layer off) | no |
| Float identity error | LUT | 0.0024 code | 0.0044 code | **0** |
| 8-bit identity error | 0.49 code | 0.49 code | 0.49 code | container only |
| Negative | **yes** | no | no | no |
| Editable later in XCF | yes | yes | yes | yes (string) |
| Extra dependency | none | `lb:lab-dual/compose` | same | none |

The progression in one line: **three points → one chain → layers you can switch off → any shape
with no encode loss**. Each step right buys expressiveness or inspectability, and costs either
structure or one capability (negatives). No route is universal, which is why all four stay.

## 7. Choosing by situation

- **Just set black/white points, lift midtones, make a negative**: levels. One filter, no
  dependencies, do not stack curves on top.
- **Teaching what Lab actually changes**: multi. The moment you switch the L layer off, the
  separation of hue and lightness is visible to anyone.
- **Handing a file to someone else**: single. One layer, five nodes, named curves — easier to
  read than two blend-mode semantics.
- **Finishing your own image, chasing precision**: the curve dialog. Two fewer encode passes and
  one fewer chance to fool yourself.

## 8. Order for the video

Same frame (cyan sky, yellow ground), one pass per route, left to right as in the table:

1. Levels: pull L's gamma, then b's input white — show both "three points are enough" and
   "three points run out";
2. single: decompose, lift only the a curve, point out that R is a;
3. multi: switch the L layer off and let "colour moved, brightness did not" happen on screen;
4. curve dialog: draw an S, then a curve with a flat section, and explain why overshoot matters.

Closing line: **one Lab, four ways in; which one depends on the shape you need to express, the
structure you need to hand over, and how much encoding loss you are willing to accept.**

All four operators/plugins ship in this repository: `./build.sh` builds the GEGL operations,
`./install-plugin.sh` installs the Python plugins, and the four routes can live in the same GIMP
side by side.
