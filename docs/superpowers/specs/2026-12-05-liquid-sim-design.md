# Liquid sim spec (Gray-Scott morphogenesis + Navier-Stokes ink)

Reference: Chromaflow-style WebGL2 lab (Navier-Stokes ink + painted walls +
coupled Gray-Scott). This spec ports the MATH to TRAKKART's CPU/offline
model — it is not a realtime lab.

## Goals

1. `liquid_morpho`: Gray-Scott reaction-diffusion field, presets
   coral / mitosis / labyrinth (literature feed/kill pairs).
2. `liquid_ink`: Stable-Fluids (Stam 1999) ink — seeded splats, procedural
   walls, Jacobi pressure projection, dye advected by velocity.
3. Both behave like existing LIQUID engines: pure numpy, `amount 0` =
   identity, `progress=None` = static peak, deterministic by seed,
   tone-only coupling (no color ops — palette owns color).

## Non-goals

- Realtime/interactive simulation (bake N steps, then render).
- Painted walls by hand (v1 walls are procedural; paint UI is a follow-up).
- True fluid↔RD two-way coupling v1 (ink advects dye; morpho runs its own
  field; each is single-effect byte-identical like warp/goo/caustic).
- New dependencies, WebGL, GPU path (liquids stay CPU-only; `gpu.supports`
  must keep returning False when the new amounts are on).

## Numerical contract (locked)

- float32 compute, uint8 H×W×3 in/out.
- Gray-Scott: 9-point Laplacian (ortho 0.2, diag 0.05, center -1.0),
  Du=1.0, Dv=0.5, dt=1.0 (Ready/pmneila form).
  Presets: coral F=0.0545 k=0.0620; mitosis F=0.0140 k=0.0540;
  labyrinth F=0.0290 k=0.0570.
- Ink: inviscid (viscosity 0), dt=1.0, dye/velocity dissipation 0.999,
  PRESSURE_ITERS Jacobi steps (default 24, Task 0 may adjust 16–40).
- Sim runs at capped working side (Task 0 locks `MORPHO_SIM_SIDE`,
  `INK_SIM_SIDE`; proposals 384 / 224), field upscaled bilinear to canvas.
- Progress mapping: still = fixed baked steps (`MORPHO_STILL_STEPS`=200,
  `INK_STILL_STEPS`=60); anim `progress` p in [0,1) → step count
  `int(p * STEPS_ANIM)` with STEPS_ANIM=120 both; GIF loop via existing
  ping-pong (`_pingpong` in `app/anim/frames.py`), no loop-perfect claim.

## Plumbing surface (follows pre_goo/pre_caustic pattern, not water_oil)

- `Preset`: `pre_morpho: float = 0.0`, `pre_morpho_preset: str = "coral"`,
  `morpho_seed: int = 0xBEEF` (hex int literal), `pre_ink: float = 0.0`,
  `ink_seed: int = 0x1CE` (hex int literal).
- `preset_schema.py`: range (0.0,1.0) amounts; preset oneof
  (coral,mitosis,labyrinth); seeds int (0,999999).
- `RenderSpec`: same fields; hook order goo → caustic → morpho → ink →
  warp (deforms last) → water_oil LAST (existing block untouched;
  new hooks appended after it so current combos stay byte-identical).
- `preset_store.py` liquids mapping, `Preset.meta()` params,
  `gpu.supports()` tuple += (`pre_morpho`, `pre_ink`),
  `params_build.py` BINDINGS + `panels/liquid.py` rows,
  `MANUAL.md` entries.

## Proof

- Unit pins in `tests/test_liquid.py` (identity, determinism, seed-varies,
  gray-stays-gray, preset-distinct, walls-block-flow, still==anim-peak).
- Golden small-array pins (hand-verified, byte-identical forever).
- Gate per task: `pytest -m "not slow" -n auto`, `fuzz_presets.py`
  `--cases 120 --seed 7`, `flake8 --max-line-length=120`, offscreen Qt.
