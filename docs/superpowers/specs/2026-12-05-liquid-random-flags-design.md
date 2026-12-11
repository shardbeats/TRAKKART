# Liquid full-random flags spec (morpho/ink)

Extends the existing per-engine `*_random` flags (`warp_random`, `goo_random`,
`caustic_random`) to the two simulation engines added dic-2026.

## Intent

Opt-in "full random" animation: every rendered frame rolls a fresh seed, so
the pattern/flow never repeats. Off by default. Stills always keep the
preset's seed (the static peak is unchanged), matching the other three
engines exactly.

## Goals

- `morpho_random: bool = False` – fresh reaction-diffusion layout per frame.
- `ink_random: bool = False` – fresh splat layout per frame.
- Wired through preset → schema → meta → store → UI → animation producer.
- Tests pin: meta/store roundtrip; animation frames differ with the flag on;
  still output identical with flag on vs off.

## Non-goals

- Loop-perfectness with the flag on (explicitly "not reproducible", like the
  siblings). GIF loop with the flag off is unchanged.
- Changing still renders, goldens, hook order, or `frames.py` (the shared
  `LIQUID_RANDOM_SEEDS` table already drives it).
- Painted walls, preset visual tuning (discarded by the owner).

## Design

Single source of truth: `app/liquid_fields.py::LIQUID_RANDOM_SEEDS` already
maps `(flag_attr, seed_attr)` and `frames.py` rolls a new seed per frame for
every enabled pair. Adding `("morpho_random", "morpho_seed")` and
`("ink_random", "ink_seed")` to that table is the whole animation behavior.

Plumbing mirrors warp/goo/caustic:
- `app/preset_model.py`: two bool fields; `meta()` params loop keyed by
  `("warp", "goo", "caustic", "morpho", "ink")`.
- `app/preset_schema.py`: `_Field("<name>_random", "bool")` ×2.
- `app/preset_store.py`: same loop when rebuilding the flat preset dict.
- `app/ui/panels/liquid.py`: two `random_checkbox(...)` rows next to the
  morpho/ink sliders ("Full random (fresh pattern/flow every frame)").
- `app/ui/params_build.py`: BINDINGS already maps `_random` fields via the
  panel checkboxes; verify both new checkboxes are bound.

## Constraints

- Offline, no new deps; code EN, docs/commits ES.
- OFF path byte-identical to today (stills and animations).
- Existing flags and presets untouched (schema is additive).
