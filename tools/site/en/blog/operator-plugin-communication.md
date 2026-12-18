---
title: Operators can't talk: how plug-ins and GEGL operators communicate in GIMP 3
date: 2026-12-15
lede: On one side a GEGL operator in C, on the other a GIMP plug-in in Python, each in its own process and neither aware of the other. The only wire between them is the property table on a layer's filter. Almost every rule on that wire was written after stepping on it once.
tags: Architecture, GEGL, GIMP 3, DrawableFilter
cover: assets/blog/operator-plugin-communication/hsl-bands.png
---

In this repository every operator has a dialog plug-in of its own: seventy-odd C operators under `ops/`, sixty-odd Python plug-ins under `plugin/`. People often ask how the dialog "calls" the operator — the answer is a little counter-intuitive: **it doesn't**. The two sides never meet. They exchange numbers through one property table.

This post takes the whole wire apart: how the plug-in writes, how the operator computes, how parameters are read back, why double-clicking a filter doesn't reopen our dialog, and why preview and masks have to take a side road.

## 1. Two separate things

An **operator** lives in `ops/<name>/<name>.c`. It is a GEGL operation and does two things: declare properties, and compute pixels from them. Its entire public interface is a few lines inside `#ifdef GEGL_PROPERTIES`:

```c
property_int (radius, _("Radius"), 3)
    value_range (1, 100)
    ui_range (1, 30)

property_enum (mode, _("Mode"), LbMmMode, lb_mm_mode, MM_MODE_MAXIMUM)
```

Name, type, default, range — that is all. The operator does not know whether anyone drew a dialog for it, nor which layer it sits on.

A **plug-in** lives in `plugin/<name>/<name>.py`. It is a GIMP plug-in in its own process: it draws the UI, manages layers and undo, listens to sliders — but it cannot `#include` the operator, and it cannot touch the operator's memory.

The only bridge is `Gimp.DrawableFilter`: a non-destructive filter attached to a layer that records "which operator, and what value for each property", and is saved with the XCF. All the plug-in can do is write properties on that filter's config and ask GIMP to recompute.

One aside: because the operator declares `gimp:menu-path`, GIMP builds a generic property dialog out of the pspec and puts it in the menu. It can edit numbers, but it has **no buttons, no presets, no histogram** — GEGL has no "button" property type. A custom UI has to live in a plug-in, and it has to find its own way back in (section 4).

```mermaid
flowchart LR
  UI["Plug-in dialog<br/>(Python process)"] -->|set_property| CFG["DrawableFilter config<br/>(GObject property table)"]
  CFG -->|"filt.update() / append_filter"| OP["lb:* operator<br/>(GEGL C op)"]
  OP -->|"get_property / get_filters"| UI
  CFG -.->|saved to disk| XCF[("XCF filter stack")]
  XCF -.->|read back on reopen| UI
  EF["edit-filter<br/>Edit as Plug-in"] -->|look up TARGETS, resolve procedure| UI
```

## 2. Channel 1: the plug-in writes, the operator computes

Applying a filter takes four steps:

```python
filt = Gimp.DrawableFilter.new(drawable, OP, _("Black & White"))
cfg = filt.get_config()
cfg.set_property('red', 40)
filt.update()                  # ask GIMP to recompute this filter
drawable.append_filter(filt)   # only now is it attached to the layer
```

`new` creates a filter that is not attached yet; `set_property` edits its config; `update()` notifies displays that depend on it; `append_filter` makes it visible in the layers dock.

Simple enough — until you hit the four traps on the writing side.

![HSL 8 Bands dialog](../assets/blog/operator-plugin-communication/hsl-bands.png "One of our wrapper dialogs (HSL 8 Bands): the sliders only edit the `DrawableFilter` config, `lb:hsl-bands` computes the pixels, and live preview runs on a temporary copy layer above the original")

**1. Types are strict.** The GEGL config does not accept Python's approximations: `radius` is an int, so passing `40.0` is rejected as invalid. So we never hand a raw value over. We ask the pspec for `value_type` via `find_property(key)` and convert to double / float / int / bool / string first (`live_canvas._put`).

**2. Out of range drops the whole property — it does not clamp.** Give `value_range (1, 100)` a radius of 120 and GEGL will not clamp it to 100: it **discards the property entirely** and the operator sees its default. The symptom is "the parameter did nothing"; in fact it never got through the door. When a value "has no effect", first compare two values that are both inside the range.

**3. Colours cannot be raw strings.** `cfg.set_property('tint-color', '#FF0000')` fails **silently**: no error, still the default colour. You have to wrap it in `Gegl.Color.new('#FF0000')`. And inside `Gegl.Color`, `rgb(...)` is linear while `#RRGGBB` is sRGB-encoded — do not mix them. The layer-style bug where the preview was red and the canvas came out yellow took days to track down; this silent failure was the root cause.

**4. One operator, one filter.** Look it up with `find_filter` first; edit it if found, `new` only if not. Stacking two computes the effect twice, and worse, "reopen" can no longer say which one it opened or which one it edited.

## 3. Channel 2: operator → plug-in, reading parameters back

"Reopening the dialog continues from the last values" rests on the same config:

```python
filt = LC.find_filter(drawable, OP)   # walk drawable.get_filters(), match get_operation_name()
st = state_from_args(filt.get_config()) if filt else None
```

`find_filter` walks `drawable.get_filters()` and compares `get_operation_name()`; once you have the filter, every property on `get_config()` can be read.

The reading side has three traps, and they are sneakier than the writing side.

**1. Procedure argument names ≠ operator property names.** The procedure a plug-in registers with the PDB has its own argument list — photo filter has `color`, `density`, `preset` — while the operator's properties are `overlay-color`, `opacity` (0–1). Scripts pass procedure arguments; **reading back must use property names**. Our `state_from_args` originally called `get_property` with the procedure names, so reopening fell back to defaults: the property did not exist, the exception was swallowed, defaults were used. The fix checks field by field: try the procedure name first, fall back to the property name, and convert `opacity × 100` back to `density`.

**2. Cross-process proxy caching.** After the plug-in changes a parameter the image updates, but a `filt.get_config()` obtained earlier in the same process still reads old values — rendering saw the new value, the object did not. To verify that a value really landed in the filter, the only honest way is `image.duplicate()` and read from a fresh object.

**3. Read colours with the right method.** `get_rgba()` returns linear values; multiplying by 255 and converting to hex comes out one notch too dark. For the sRGB-encoded value use `get_rgba_with_space()`.

## 4. Channel 3: plug-in → plug-in, "Edit as Plug-in"

Double-clicking a filter in GIMP's layers dock goes through GIMP's generic path: `gimp_gegl_procedure_new` creates a procedure whose UI is built on the fly from the operator's pspec by `gimp_operation_config_get_type()` — **custom UIs only exist for operators registered inside GIMP**; third parties get no hook. So GIMP will not send the user back to our dialog. That step is ours to build.

`plugin/edit-filter` does it: scan the current layer's filter stack for `lb:` operators → look up `edit_targets.TARGETS` (operator name → plug-in procedure name) → call the plug-in through the PDB. No arguments are passed — the plug-in itself reads the same filter back with `find_filter + load_state`.

There is an **admission rule** here that we only dared write down after getting burned: a plug-in may enter TARGETS only if it "reads back the filter on the layer when reopened, and edits that same one". Otherwise reopening stacks a second filter, or overwrites the user's tuned values with defaults — worse than offering no entry at all. Generator and one-shot tools (channel-to-selection, colour range, the AI ones) have no such read-back path, so they stay out, and the entry says so.

The levels family and max/min fell onto the wrong side of that rule just the other day: eight levels plug-ins had no `load_state`, so reopening showed defaults and one click on Apply wiped the tuning; max/min wasn't even in the lookup table and stacked a second filter on re-run. After the fix, the two most valuable self-test assertions are "running twice leaves one filter" and "after editing, still the same filter".

## 5. Channel 4: the side road — preview and masks

Not everything belongs in the filter stack. Live preview must not pollute the layer, and masks have no filter stack at all:

- **Preview / mask baking**: `_shared/op_preview.py` builds a `Gegl.Node` graph — `gegl:buffer-source → operator → node.blit_buffer` — and computes straight into a buffer. It never touches `DrawableFilter` and doesn't care about the filter stack.
- **Live canvas**: `live_canvas` inserts a temporary copy layer above the original, attaches the filter to the copy only, and edits the copy while dragging; removing it on close.
- **Masks / channels**: in GIMP 3, `append_filter` on a mask raises no error, but `get_filters()` stays empty and rendering is unaffected (measured on 3.2.8). So masks take the `bake` path, writing pixels, with undo as the safety net.

One discipline applies to the side road: preview and apply must use **the same** `props_of(state)`. Otherwise you preview A and commit B — that was the other half of the layer-style colour bug.

![Color Equalizer dialog](../assets/blog/operator-plugin-communication/color-equalizer.png "The Color Equalizer dialog: three strips × 8 nodes; dragging a node edits only the filter on the temporary copy layer, Apply turns it into a live filter on the real layer, and reopening reads it back")

## 6. The life of a filter

Putting the four channels together, one dialog goes around this loop:

1. Select a layer → open the plug-in from the menu (`INTERACTIVE`) or via "Edit as Plug-in";
2. `find_filter` + `load_state` reads old values; defaults if there is no filter yet;
3. Drag a control → live preview through the temp copy layer / `Gegl.Node`;
4. Click OK → edit the old filter if present, `DrawableFilter.new` only if not;
5. Write properties with `cfg.set_property` → `filt.update()` → `append_filter`;
6. Save: operator name and property table go into the XCF filter stack;
7. Next double-click → `edit-filter` consults the table → back to step 1.

## 7. All the traps in one table

| Symptom | Real cause | Rule |
|---|---|---|
| Reopened dialog shows defaults | Reading filter properties by procedure argument names | Read with operator property names; fall back field by field |
| Red preview, yellow result | Colour passed as `#RRGGBB` string, silently rejected | Wrap in `Gegl.Color.new(...)` |
| Parameter does nothing | Out of `value_range`, property dropped entirely | Check the pspec range before setting |
| OK stacks a second filter | No `find_filter` reuse | One operator, always edit the same filter |
| Test still reads old values | Cross-process proxy cache | Read via `image.duplicate()` |
| Filter on a mask has no effect | Masks have no filter stack | `bake` pixels, rely on undo |
| Double-click doesn't open our dialog | GIMP only builds a generic pspec dialog | Scan the stack, map to the plug-in |

## 8. Self-check

None of this contract is written down in any manual. Regression scripts hold it in place:

- `tools/check_edit_filter.py` — 27 items: the lookup table, every target procedure exists in the PDB, running twice leaves one filter;
- `tools/check_levels_dialog.py` — 62 assertions: dialog state read/write and read-back;
- `tools/check_levels_family.py` — 186 assertions: each of the eight levels plug-ins reads back consistently;
- `tools/check_max_min_plugin.py` — 16 items: read-back, no second filter, an edit lands on the same filter;
- `tools/check_layer_style_gimp.py` — 61 items: ten effects end to end.

When one of these breaks nobody gets a warning: the dialog still opens, the image still changes, only the parameters quietly revert or a second filter piles up. The scripts are the only thing that turns it red on the spot.

In the end, the operator has never heard of the plug-in and the plug-in cannot reach the operator's memory; the only thing binding them is that property table. Getting every property name, type and range right is what "communication" means here.

## 9. It is also a skill now

The rules above, written in docs and a blog post, are for humans to read; what needs them next time the code changes is the model. So we packaged them into a [WorkBuddy](https://www.workbuddy.cn/) skill: `gimp-operator-plugin-bridge`.

- `SKILL.md` — the hard rules and code skeleton for all four channels (write, read, reopen contract, side road, verification);
- `references/pitfalls.md` — symptom → cause → fix table, copy-ready `_put` / `load_state` / `apply_state` snippets, and a seven-step checklist for adding a new operator+plug-in pair.

Download: [gimp-operator-plugin-bridge-skill.zip](../download/gimp-operator-plugin-bridge-skill.zip)

Install: unzip so that the `gimp-operator-plugin-bridge/` directory sits under `~/.workbuddy/skills/` (on Windows, `C:\Users\<you>\.workbuddy\skills\`), restart the client, and it is available. Ask it to "add a dialog for this operator", "parameters reset on reopen", or "hook the plug-in into Edit as Plug-in", and it brings this contract along.
