# Design: DATAMOSH expansion — vsort / drip / prism + pixel-sort move (option B)

Date: 2026-12-16. Approach approved by owner: **B** (code+UI move, params intact).
No product code is built from this doc until the owner approves it.

## Intent / why

Still-image glitches as complex as the reference (long vertical streaks,
saturated displaced chroma blocks over a gray base) are impossible today:
`pixel_sort` only sorts rows, `smear` only drags horizontally, `chroma`
splits channels with small offsets. Three new DATAMOSH modes close the gap,
and pixel sort moves from GRADE/FX to the DATAMOSH page so all sort/glitch
damage lives in one place.

## Goals

- 3 new deterministic mosh modes in the DATAMOSH Mode combo: `vsort`,
  `drip`, `prism` (names locked by this doc).
- `pixel_sort` implementation moves `glitch.py` -> `mosh.py`; its controls
  move GRADE panel -> DATAMOSH page. Same widget names, same preset keys.
- `slice_shift`, `wave`, `chroma`, `grille` stay where they are (generic FX
  shared with CRT/GIF modes) — rationale recorded, not moved.
- Manuals (ES/EN) document the new modes + a "reference-look" recipe.

## Non-goals / anti-goals

- No chaining of two mosh modes in one pass (single-mode-per-render stays).
- No preset-key renames, no schema renames, `tests/reference_hashes.json`
  untouched. Failure = any legacy byte changes.

## Constraints (project rules)

- Offline, CPU-local, numpy+Pillow only; no new pip deps.
- GPL-3.0-only: reimplement algorithms, copy no code (same rule as
  `liquid_ink.py` vs Stam 1999).
- Every mode: identity at amount <= 0, seeded deterministic, `size` scales
  features with 100 = classic.
- EN UI strings / tooltips; plan + commits in Spanish.

## Approaches considered

- **A. Full migration** (sort becomes a mosh mode, presets migrate):
  rejected — breaks byte-identity of old `pixelsort` presets.
- **B. Move code+UI, keep params/compat (chosen):** `pixelsort` /
  `pixelsort_seed` keys, the FX-stack slot, and `glitch.pixel_sort` all
  survive as thin wrappers; bytes identical. Bonus: the separate slot
  stays chainable with mosh modes (sort -> prism in one pass).
- **C. Manual recipes only:** rejected — vertical streaks are unachievable
  with current code.

## What gets built (locked decisions)

1. `app/mosh.py`: `mosh_vsort` (column bright-run sort, mirror of row
   sort: seeded column subset by amount, threshold 128 internal, seeded
   tie-break rotation), `mosh_drip` (vertical coherent drag, transpose of
   `smear`: smooth offsets along x, roll columns), `mosh_prism` (few big
   blocks, large displacement + R/B split in opposite directions +
   saturation gain on the block). `MOSH_MODES`, `_SEEDS`, `_FNS` extended.
2. `app/mosh.py`: `pixel_sort(img, threshold, seed)` moved verbatim
   (same signature); `app/glitch.py` keeps a compat wrapper;
   `app/fx_dispatch.py` imports it from `app.mosh`.
3. UI: sort rows (`spn_pixelsort`, `spn_pixelsort_seed`,
   `btn_pixelsort_dice` — names unchanged) relocate `grade.py` ->
   `studio.py` DATAMOSH page as a "Pixel Sort" section; mode combo gains
   the 3 modes; tooltip lists all 13 flavors.
4. `preset_schema.py`: `mosh_mode` oneof += vsort/drip/prism (additive).
   `anim/frames.py` needs no change (validates against `MOSH_MODES`).
5. Tests: existing `MOSH_MODES` loops auto-cover identity/determinism;
   add one pin: vsort output differs from row-sort on an asymmetric
   image (proves column-ness), prism shifts channels on the block.
6. Docs: MANUAL ES/EN DATAMOSH row + recipe for the reference look
   (vsort -> prism via stack, or mosh prism + pixelsort combo).

## Left to the builder

- Exact block-count/offset formulas (follow existing modes' style).
- Test file placement (`test_transitions.py` mosh section is the
  natural home).
- Commit splitting (one commit for the move, one per mode, is the norm).

## Builder-check resolutions (controller calls, 2026-12-16)

Reviewer (subagent) raised 6 questions; all settled here, no owner
round needed:

1. **Render order / JSON:** unchanged. The FX-stack slot `pixelsort`
   keeps its position in `DEFAULT_FX_ORDER` and its preset JSON
   nesting; only the widgets move page. UI location != render order.
2. **Byte-identity gate:** full fast suite green +
   `tests/reference_hashes.json` untouched. The suite already renders
   `pixelsort` values (`test_gaps.py`, `test_fx.py` stack tests), so no
   extra regression renders are planned.
3. **Widgets for new modes:** reuse only — existing Amount/Size/Seed
   widgets, no new controls, no schema additions beyond the mode
   oneof. Same contract as the 10 existing modes.
4. **Threshold wiring:** `spn_pixelsort` drives legacy `pixel_sort`
   only; `vsort` uses its internal 128. No shared wiring.
5. **Recipe fix (doc bug):** `vsort -> prism` can NOT be one pass
   (single-mode-per-render stands). Reference recipe = two sequential
   renders, or single pass `pixelsort` (stack slot) + one mosh mode.
   Docs will say exactly that.
6. **No migration, no dual-write, no GRADE placeholder.** Preset keys
   are data; same widget names load/save automatically. GRADE section
   is removed cleanly.
