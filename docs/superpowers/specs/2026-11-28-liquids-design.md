# LIQUID effects — design (2026-11-28)

## Intent + why

TRAKKART's motion is particle-based (dissolve/morph) and its look is
dither-native. Photism-class organic motion — flowing ink/marble,
merging goo, water caustics — has no equivalent in the app, and users
ask for "visuals" beyond particles. Goal: three liquid looks with the
current stack (Pillow + numpy, CPU, offline), reusable in stills and
in every motion path (GIF/MP4/drift) through the existing phase
plumbing. Prior art lives in `docs/research/liquids/` (Quilez domain
warping, Blinn 1982 metaballs, GPU Gems caustics, DRIIFFYNS recipe);
all implementation is ours, from scratch, public-domain math only.

## Goals

- G1 Three effects, each strict `0 = off` (identity bytes): `liquid_warp`
  (pre-dither domain warp, ink/marble), `goo` (pre-dither metaball
  luminance field, mercury merge), `caustic` (pre-dither traveling-sine
  interference, water filaments).
- G2 Deterministic: same inputs + seed = same pixels, every machine.
  Seeded RNG only; no wall-clock, no `random` module in render paths.
- G3 Loop-perfect animation: `frac 0 == frac 1` per effect, driven by the
  existing motion phase (same threading as drift/`dissolve`).
- G4 Preset roundtrip: new `FIELDS` entries + `meta()` + migration-safe
  defaults (old presets render byte-identical).
- G5 UI: dedicated LIQUID accordion page (`app/ui/panels/liquid.py`,
  pattern of `panels/morph.py`) grouping the three blocks (amount /
  scale-blobs / seeds with roll buttons). No new dialogs or prefs keys.
  The page only orders controls; the recipe still lives in the preset
  as `pre_*` (engine unchanged).
- G6 Pins: unit (identity/determinism/loop/bounds) + preset roundtrip +
  Gherkin scenarios; MANUAL + QA.md updated; 5/5 gates + flake8.

## Non-goals

- No audio reactivity (owner veto on audio analysis stands; envelopes stay
  curve-driven; a future audio→envelope bridge is a separate GO).
- No GPU path (validates nothing new; `srs-gpu-preview.md` untouched).
- No new dependencies, no new file formats, no Syphon/Spout.
- No changes to ED kernels, dither roster, or batch semantics (batch
  inherits via `render_preset`, stills-only as ever).

## Anti-goals

- Breaking legacy renders: all defaults off = byte-identical output.
- Unseeded variation, per-run RNG, or time-based animation.
- A fourth pipeline stage: effects live in the existing pre chain.

## Constraints (house rules)

Offline, Pillow+numpy (+imageio-ffmpeg only where video already uses
it); deterministic `seed = base + index` pattern; MP4 stays libx264-only;
batch stays stills-only; GPL-3.0-only; docs/commits in Spanish for
user-facing text (code/comments in English, current convention);
5/5 gates + fuzzer + flake8 clean before commit.

## Approaches

**A. Three `pre_*` params in the fixed pre chain (recommended).**
`pre_warp[_scale]`, `pre_goo[_blobs,_thresh]` (+seeds), `pre_caustic[_scale]`
alongside `pre_blur/pre_sharpen/...`, applied in `render_spec` before
grade/dither. Pro: matches the `pre_blur` precedent exactly, minimal
pipeline diff, each effect independently toggleable, preset/meta/UI
patterns already exist. Con: the fixed pre chain grows by three entries
(the FX-stack philosophy stays post-dither, where it belongs).

**B. Single `liquid` pre-effect with mode selector.** One UI block, but
conditional params per mode and a mode enum threaded through preset,
meta, UI and tests. Cheaper today, harder to extend and harder to pin.

**C. Pre-dither stack pass.** Generalizes the stack to run entries pre
or post dither. Most flexible long-term, biggest diff: touches
`normalize_stack`, `render_spec` ordering, and every stack test. Not
justified for three effects with a natural pre home.

Pick: **A**. B rejected (conditional params against house clarity); C
rejected (over-engineering; revisit only if a 4th pre effect demands it).

## Effect specs

### E1 `liquid_warp` (pre, first)

- Params: `pre_warp` (px, 0 = off), `pre_warp_scale` (noise frequency),
  seed from the preset seed family (dedicated `warp_seed` field so
  shuffling grain never moves the marble).
- Field: seeded value-noise (baked once per H×W×scale×seed, O(H×W),
  same bake-once pattern as F1 `flow`), two channels (dx, dy).
- Remap: `img[y+dy, x+dx]` via numpy advanced indexing (nearest;
  keeps the dither aesthetic, no interpolation lib). Out-of-bounds =
  edge clamp (no wrap unfortunately showing as mirror seams; edge is
  the honest choice for covers).
- Animation: displacement scaled by `sin(2π·frac)` — zero at joints,
  forward-and-back flow, loop-perfect by construction. Still export
  uses `frac = 0` scaled by 1 (full warp, no motion).
- Cost: one bake + one gather per render; cheaper than one ED pass.

### E2 `goo` (pre, second)

- Params: `pre_goo` (amount 0..1, 0 = off), `pre_goo_blobs` (count),
  `pre_goo_thresh`, `goo_seed`.
- Field: N blob centers from seeded RNG (positions + radii), F =
  Σ falloff (Gaussian with finite cutoff for speed), normalized 0..1;
  mask = F ≥ thresh with smoothstep edge (no hard contour steps into
  the dither).
- Apply: luminance lift `img + amount·(F−0.5)·255`, clipped. Black stays
  near-black at low amounts; high amounts push paper-white blobs that
  dither into mercury shapes.
- Animation: centers orbit their rest position on small closed loops
  (`r·(cos, sin)(2π·frac + φᵢ)`) — periodic, loop-perfect, merges and
  splits mid-loop.

### E3 `caustic` (pre, third)

- Params: `pre_caustic` (amount 0..1, 0 = off), `pre_caustic_scale`,
  seed (wave directions/phases derived, deterministic).
- Field: sum of 3 directional traveling sines
  `Σ sin(kᵢ·x + ω·frac + φᵢ)`, sharpened with `pow` (DRIIFFYNS-style:
  thin bright filaments where the sum crosses zero).
- Apply: multiplicative `img·(1 + amount·(C − mean(C)))` so blacks stay
  black and paper gains web-like filaments that the dither turns into
  light-lines. Traveling `ω·frac` term must complete integer cycles per
  loop (builder: pick ω = 2π·m per loop, m small int).

## Preset / meta / migration

- `FIELDS` + `Preset` defaults all-off; `to_render_kwargs` /
  `RenderSpec` passthrough; `meta()` includes the new params (+ seeds).
- Old presets (JSON without the keys) load with defaults → legacy
  renders byte-identical (pin with a golden test on 2–3 bundled presets).
- `validate()` clamps ranges; junk → neutral (never raises in render).

## UI

- Sliders in the existing pre section (next to blur/sharpen), pattern of
  `ValueSlider` + double-click reset; tooltips name cost
  (`warp` bake O(H×W), goo/caustic per-frame fields) and the `0 = off`
  contract. No new dialogs, pages, or prefs keys.

## Motion / export wiring

- Phase threading identical to drift: `gif_frames(..., phase)` and clip
  dither pass `frac`; still export renders `frac = 0` at full amount.
- MP4/GIF/batch inherit automatically via `render_preset`; no writer
  changes; estimates unchanged (pre effects don't change byte size
  materially — verify, don't assert).

## Tests (pins)

- Per effect: `0` = byte-identity vs same render without the effect;
  determinism (same seed twice); seed variance (different seed moves
  pixels); loop (`frac=0` vs `frac=1` byte-identical); bounds (no NaN,
  no wrap, dtype uint8 preserved).
- Preset roundtrip (new fields survive save/load; old JSON loads).
- Golden legacy test: bundled presets render byte-identical with all
  three off.
- Gherkin: +1 scenario per effect (determinism + loop), following the
  candidate convention.
- flake8 clean (`--max-line-length=120`), 5/5 gates.

## Docs

- MANUAL: one row per effect in the pre/FX section (what it does, the
  `0 = off` contract, animation note) + photosensitivity note already
  planned stays separate.
- QA.md: new gate commands; ROADMAP: this item marked DONE per effect.

## Order

E1 → E2 → E3, each as its own commit batch:
engine (+unit) → UI → export/motion check → docs+gates.
Each lands green before the next starts.

## Reversibility (owner requirement, 2026-11-28)

- Work happens on branch `feat/liquids` (kept after merge, never
  deleted): if the feature under-delivers, `git revert` the effect's
  commits restores `main` byte-identical (defaults are off; golden
  legacy tests prove it).
- One effect = isolated footprint: new pure module
  (`app/liquid_warp.py` / `app/liquid_goo.py` / `app/liquid_caustic.py`),
  its own `FIELDS` + defaults added in the same batch, its own UI
  block, its own tests. No shared helpers between effects except numpy.
- Portability for future projects: engine modules import NOTHING from
  `app.*` (numpy only; PIL only if unavoidable) with the signature
  `(arr: np.ndarray[H,W,3] uint8, ..., progress: float | None) -> np.ndarray`.
  Lifting one effect elsewhere = copying one file + its test.
- Revert drill (plan Task 8) proves the revert on a scratch worktree
  before the branch merges.

## Builder-check resolutions (2026-11-28)

Settled by builder convention / existing patterns (marked as my calls):

- **Position in `render_spec` (my call):** drift → warp → goo → caustic →
  existing pre (`blur/sharpen/hue/denoise/smooth`) → grade → dither.
  Rationale: liquids operate on clean canvas pixels; blur/denoise after
  would smear filaments and goo edges, and caustics need sharpness
  before the dither turns them into light-lines. Pinned by tests.
- **Exact fields (my call):**
  `pre_warp` float px 0..200 default 0,
  `pre_warp_scale` float 0.5..8 default 2.0,
  `warp_seed` int default `0x51A7`;
  `pre_goo` float 0..1 default 0,
  `pre_goo_blobs` int 1..24 default 6,
  `pre_goo_thresh` float 0..1 default 0.5,
  `goo_seed` int default `0x607`;
  `pre_caustic` float 0..1 default 0,
  `pre_caustic_scale` float 0.5..8 default 2.0,
  `caustic_seed` int default `0xCA57`.
  Independent preset seed fields (like `grain_seed`/`dust_seed`), and
  added to `SEED_FIELDS` so batch `increment`/`randomize` covers them
  (opt-in only; default `off` untouched).
- **`validate()` semantics (my call):** existing pattern — `FIELDS`
  check raises on invalid at load/save; render path normalizes via
  `from_preset` (clamp); junk reaching render → neutral, never raises.
- **`meta()` nesting (my call):** new amounts/scales under `pre:{...}`,
  new seeds under `seeds:{...}`; `preset_from_metadata` maps them back
  explicitly; roundtrip pin covers it.
- **Bake/perf (my call):** no global cache (thread-safety + determinism).
  E1 bakes once per (H×W×scale×seed) and reuses across frames (only the
  `sin` amplitude changes). E2 recomputes per frame but with finite-cutoff
  falloff (sparse: O(blobs × local window)). E3 is one trig pass per
  frame. Stills = single bake; preview runs at proxy size. Estimates stay
  as-is (verified, not asserted).
- **Envelopes (my call):** liquids are NOT envelope-modulated in v1;
  curves stay motion/drift/grain-only. A future audio→envelope bridge
  can include them.

Open owner decisions (approved as proposed in chat, 2026-11-28):

- **O1. `frac` threading + dissolve/morph coverage.** APPROVED as
  proposed: new
  `RenderSpec.liquid_progress: float | None` (`None` = still → full
  static effect), threaded via `to_render_kwargs`/`gif_frames`/clip
  dither; `drift_progress` untouched (no coupling liquids↔drift).
  Dissolve/morph chains bypass `render_spec`: liquids apply to the
  still canvas entering the chain and stay frozen during the particle
  phase (no per-leg engine diff).
- **O2. Still-vs-joint semantics + `motion_amount = 0`.** APPROVED as
  proposed: the still (and a frozen motion) renders the PEAK state (frac ≡ 0.25
  equivalent — full visible effect), while loop joints sit at 0.
  So still ≠ loop frame 0 by design (documented, pinned). `motion 0`
  (and a flat envelope) freezes liquids at peak, same as still.

## Left to the builder

- Nearest vs bilinear remap for E1 (nearest recommended; bilinear only
  if the spike shows tearing on real covers).
- Exact slider ranges (warp px cap, goo blob cap, caustic scale range).
- Blob RNG scheme for E2 (uniform + min-distance rejection recommended).
- UI row placement inside the pre section.
- Gherkin wording (house style in `features/`).
