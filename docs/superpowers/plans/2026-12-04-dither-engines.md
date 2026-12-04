# Dither engines (redundancy, params, new motors, numba) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Remove the two literal-duplicate engines, add the missing tone/angle/ink controls, land three new numpy-only engines, and collapse the numba ED paths into one data-driven core — without breaking one existing hash.

**Architecture:** Aliases resolve at the load boundary (`canonical()` in `app/dither.py`), never in render code; new engines follow the `motif`/`ascii` precedent (own module + optional cfg dict + visibility-box UI); experiments are throwaway tools under `tools/` whose decision docs gate the conditional tasks; the numba work adds a parity oracle before touching the hot path.

**Tech Stack:** Python, numpy, Pillow (ImageDraw for warp_lines sampling only), existing `accelerate.py` njit registry, `cumsum` integral images (no scipy, ever).

**Spec:** Claude dither review (2026-12-04) + repo triage same day. Verified facts this plan argues from: `COEFFS["shiaufan"] == COEFFS["stucki"]` and `COEFFS["sierra"] == COEFFS["sierralite"]` with identical `tests/reference_hashes.json` entries (`stucki/shiaufan 34a08877…`, `sierra/sierralite c1f517e6…`); `filterlite` (2 taps) and `sierra3` (divisor 32) are distinct; `_ign()` is the IGN formula, not void-and-cluster; `_nearest_palette()` is euclidean RGB; `run_kernel()` looks up `COEFFS[kernel]` with flags only for `ostromoukhov`/`dizzy`; `NUMBA_CACHE_DIR` already lands in `data/` (`accelerate.py`); `pre/post_sharpen` (0–3) and `riso` paper-texture already exist in the FX stack.

## Global Constraints

- Offline, no new dependencies (numpy + Pillow + numba as today; scipy is banned even for the agglomerative grouping in Task 5).
- Code identifiers, comments and docstrings in English; commits and docs in Spanish.
- `venv` is `C:\venvs\dev`; gate runs with `$env:QT_QPA_PLATFORM='offscreen'`.
- Gate per task: `pytest tests -m 'not slow' -n auto -q -p no:cacheprovider --no-cov` EXIT 0 + `tools/fuzz_presets.py --cases 120 --seed 7` + `flake8 --max-line-length=120` on tracked files = 0.
- `git add` explicit file list; never commit `.superpowers/`; scratch in `F:\TEMP\temp\opencode`.
- Export pixels intact: existing `tests/reference_hashes.json` entries never change; new engines/keys are additive only; any `BLESS=1` run needs a human-reviewed diff (controller review covers it).
- Push at the end of each task (`main` in sync).
- Schema: Task 4 creates `SCHEMA_VERSION` 3; Tasks 8/12/13 extend still-unreleased 3 with one migration line each (never touch the 0→1→2 chain). Engine cfg dicts default to `None`.
- New engines are vectorized numpy only (no numba path, no second backend to keep in parity).

## Review Focus

- An old recipe naming `shiaufan`/`sierra` must still render byte-identical pixels through the canonical engine — a reasonable person expects the same image, not a silent look change.
- The serpentine/linear-light default flips must not move one pixel of any stored recipe — a reasonable person expects defaults to apply to new UI state only.
- Every new `reference_hashes.json` key must be human-blessed (BLESS=1 diff reviewed), never auto-committed — a reasonable person expects the pin file to stay a conscious decision.
- `stencil` on a 3000² DISTRO canvas must not OOM — a reasonable person expects the float64 integral buffers to stay bounded (~72 MB per plane, freed per call).
- `riso` with a 1–2 ink palette must not crash — a reasonable person expects the documented BW fallback, not an exception dialog.

---

### Task 1: Alias + hide the two literal duplicates

**Files:**
- Modify: `app/dither.py` (add `METHOD_ALIASES`, `canonical()`, `VISIBLE_METHODS`)
- Modify: `app/preset_schema.py` + `app/preset_model.py` (apply `canonical()` to the method field on load)
- Modify: `app/ui/motors_dialog.py` (cells from `VISIBLE_METHODS`)
- Modify: `app/ui/panels/document.py` (combo items from `VISIBLE_METHODS`; loader maps alias→canonical + status note)
- Test: `tests/test_dither.py` (alias pins), `tests/test_motors_grid.py` (36 cells)

**Interfaces:**
- Consumes: `METHODS: tuple[str, ...]` (kept complete, 38, aliases included).
- Produces: `METHOD_ALIASES = {"shiaufan": "stucki", "sierra": "sierralite"}`; `canonical(method: str) -> str`; `VISIBLE_METHODS: tuple[str, ...]` (36, order of `METHODS` minus alias keys).

- [ ] **Step 1: Write the failing tests**

```python
def test_aliases_resolve_to_canonical():
    from app.dither import canonical
    assert canonical("shiaufan") == "stucki"
    assert canonical("sierra") == "sierralite"
    assert canonical("floyd") == "floyd"

def test_alias_recipe_renders_canonical_bytes():
    # preset dict with method shiaufan renders == stucki pixels
    assert list(render_shiaufan.tobytes()) == list(render_stucki.tobytes())
```

- [ ] **Step 2: Run them to verify they fail**

Run: `$env:QT_QPA_PLATFORM='offscreen'; C:\venvs\dev\Scripts\python.exe -m pytest tests/test_dither.py -q -p no:cacheprovider --no-cov -k alias`
Expected: FAIL (`canonical` not defined).

- [ ] **Step 3: Implement alias resolution at the load boundary**

`canonical()` in `app/dither.py`; `from_dict`/preset load applies it to `method`; motors grid + method combo list `VISIBLE_METHODS`; opening an aliased recipe sets the combo to the canonical name and appends `shiaufan is now stucki` (resp. `sierra is now sierralite`) to the status line. Render code untouched.

- [ ] **Step 4: Run the pins (hashes must be untouched)**

Run: `$env:QT_QPA_PLATFORM='offscreen'; C:\venvs\dev\Scripts\python.exe -m pytest tests/test_dither.py tests/test_motors_grid.py tests/test_reference_hashes.py -q -p no:cacheprovider --no-cov`
Expected: PASS with `tests/reference_hashes.json` byte-identical (`git diff --stat` shows no change to it); grid test updated 38→36 cells.

- [ ] **Step 5: Commit + push**

```bash
git add app/dither.py app/preset_schema.py app/preset_model.py app/ui/motors_dialog.py app/ui/panels/document.py tests/test_dither.py tests/test_motors_grid.py
git commit -m 'refactor(dither): alias shiaufan/sierra, rejilla de 36'
git push origin main
```

### Task 2: Serpentine ON by default for ED (stored recipes untouched)

**Files:**
- Modify: `app/ui/panels/document.py` (method section: `_serp_touched` flag + per-method default)
- Test: `tests/test_ui_a11y.py` or method-section test (default states + touched behavior)

**Interfaces:**
- Consumes: `ED_METHODS` from `app/kernels.py`.
- Produces: checkbox rule — on method change, if not touched: `setChecked(method in ED_METHODS)`; `toggled` sets `_serp_touched = True`.

- [ ] **Step 1: Write the failing test**

```python
def test_serpentine_defaults_to_ed(window):
    window.cmb_method.setCurrentText("floyd")
    assert window.chk_serpentine.isChecked() is True
    window.cmb_method.setCurrentText("bayer8")
    assert window.chk_serpentine.isChecked() is False
    window.cmb_method.setCurrentText("floyd")
    window.chk_serpentine.setChecked(False)  # user touches
    window.cmb_method.setCurrentText("jjn")
    assert window.chk_serpentine.isChecked() is False  # not fought
```

- [ ] **Step 2: Run it to verify it fails**

Run: `$env:QT_QPA_PLATFORM='offscreen'; C:\venvs\dev\Scripts\python.exe -m pytest tests/test_ui_a11y.py -q -p no:cacheprovider --no-cov -k serpentine`
Expected: FAIL (unchecked by default today).

- [ ] **Step 3: Implement the touched-flag default in the method section**

Initial build state follows the same rule for the startup method. Stored recipes always carry their explicit value, so no rendered pixel of any saved preset changes.

- [ ] **Step 4: Run the UI pins**

Run: `$env:QT_QPA_PLATFORM='offscreen'; C:\venvs\dev\Scripts\python.exe -m pytest tests/test_ui_a11y.py tests/test_dither.py -q -p no:cacheprovider --no-cov`
Expected: PASS.

- [ ] **Step 5: Commit + push**

```bash
git add app/ui/panels/document.py tests/test_ui_a11y.py
git commit -m 'feat(ux): serpentine ON por defecto en ED (recetas intactas)'
git push origin main
```

### Task 3: Honest `ign` label (docs only, no pixels)

**Files:**
- Modify: `MANUAL.md:37` (DITHER table row), `MANUAL_EN.md:37` (same row)

**Interfaces:**
- Produces: documented distinction `ign` (IGN procedural, diagonal structure) vs `bluenoise` (void-and-cluster tile).

- [ ] **Step 1: Extend the method parenthetical in both manuals**

Old (ES): ``+ `dizzy` IGN blue-noise-like threshold)`` → new: ``+ `dizzy` IGN blue-noise-like threshold; `ign` is raw IGN (diagonal structure, not true blue-noise — that is `bluenoise`))``. Mirror in English. Method ids, code and hashes untouched.

- [ ] **Step 2: Verify by grep (no behavior to test)**

Run: `Select-String -Path MANUAL.md,MANUAL_EN.md -Pattern 'not true blue-noise'` (both files match, flake8 n/a for markdown).
Expected: one match per file.

- [ ] **Step 3: Commit + push**

```bash
git add MANUAL.md MANUAL_EN.md
git commit -m 'docs: etiqueta honesta para ign (no es blue-noise)'
git push origin main
```

### Task 4: `grain_shadows` tone-weighted grain + schema v3

**Files:**
- Modify: `app/dither.py` (`apply_method(..., grain_shadows: float = 0.0)`)
- Modify: `app/pipeline.py` (scale the existing pre-dither grain amplitude by `w(L) = 1 + g·(1−2L)`, `g` clipped to [−1,1], `w` floored at 0; `L` = luma 0..1 of the adjusted canvas)
- Modify: `app/preset_schema.py` (`SCHEMA_VERSION` 2→3 + migration `missing → 0.0`), `app/preset_model.py` (field default `0.0`)
- Modify: `app/ui/panels/document.py` or pixel section (slider −100..100 %, disabled while grain base is 0)
- Test: `tests/test_dither.py` (0-behavior identical; ±1 energy shift)

**Interfaces:**
- Consumes: existing grain application point in `pipeline.render()` (grain/grain_seed fields).
- Produces: `grain_shadows: float` end-to-end (engine → RenderSpec → preset → UI); v3 migration line.

- [ ] **Step 1: Write the failing tests**

```python
def test_grain_shadows_zero_is_legacy():
    assert render(g=0.0).tobytes() == render_legacy().tobytes()

def test_grain_shadows_moves_energy():
    e_shadow_pos, e_light_pos = band_energy(render(g=1.0))
    e_shadow_neg, e_light_neg = band_energy(render(g=-1.0))
    assert e_shadow_pos > e_light_pos and e_light_neg > e_shadow_neg
```

- [ ] **Step 2: Run them to verify they fail**

Run: `$env:QT_QPA_PLATFORM='offscreen'; C:\venvs\dev\Scripts\python.exe -m pytest tests/test_dither.py -q -p no:cacheprovider --no-cov -k grain_shadows`
Expected: FAIL (unknown kwarg).

- [ ] **Step 3: Implement the weight at the existing grain point + schema v3**

`g = 0.0` skips the weighting block entirely (legacy bytes). UI slider disabled while grain base is 0.

- [ ] **Step 4: Run dither + schema + preset pins**

Run: `$env:QT_QPA_PLATFORM='offscreen'; C:\venvs\dev\Scripts\python.exe -m pytest tests/test_dither.py tests/test_presets.py tests/test_reference_hashes.py -q -p no:cacheprovider --no-cov`
Expected: PASS, `reference_hashes.json` unchanged.

- [ ] **Step 5: Commit + push**

```bash
git add app/dither.py app/pipeline.py app/preset_schema.py app/preset_model.py app/ui/panels/document.py tests/test_dither.py
git commit -m 'feat(dither): grano ponderado por tono + schema v3'
git push origin main
```

### Task 5: Redundancy measuring tool + decision doc (no product change)

**Files:**
- Create: `tools/measure_redundancy.py` (numpy + Pillow only, no scipy)
- Create: `docs/research/dither-redundancy.md` (output table, generated by the tool)

**Interfaces:**
- Produces: CLI `measure_redundancy.py [--methods ...]` printing a grouped table; doc with the groups + the alias/hide proposal for the owner.

- [ ] **Step 1: Implement the tool**

Synthetic offline images (deterministic): 512² gradient + Pillow-ImageDraw text + fixed-seed texture. Config canonical: palettes BW + SLIME, `pixel_size=1`, `serpentine=False`. Metric `d = MSE(blur_σ=1.5(linear(a)), blur_σ=1.5(linear(b)))`; floor = max(`d(m, shift1px(m))`, `d(seedA, seedB)`); single-link agglomerative grouping below floor, implemented with numpy argmin loops.

- [ ] **Step 2: Run it and freeze the doc**

Run: `C:\venvs\dev\Scripts\python.exe tools/measure_redundancy.py > docs/research/dither-redundancy.md`
Expected: exit 0; doc contains one group per line with member methods; `shiaufan/stucki` and `sierra/sierralite` land in shared groups (sanity check of the tool).

- [ ] **Step 3: Commit + push (tool + doc; flake8 clean)**

```bash
git add tools/measure_redundancy.py docs/research/dither-redundancy.md
git commit -m 'docs(tooling): matriz de redundancia de motores'
git push origin main
```

### Task 6: E1 transfer experiment + threshold/linear-light decisions (applied)

**Files:**
- Create: `tools/measure_transfer.py`
- Create: `docs/research/dither-e1-transfer.md`
- Modify (conditional, pre-registered below): `app/ui/panels/document.py` or fresh-preset default for `linear_light`
- Test: new pins only for the branch taken

**Interfaces:**
- Produces: decision doc + exactly one of the two pre-registered outcomes.

- [ ] **Step 1: Implement + run the sweep**

Ramp 0→255 (1024×64) + flats 5/12/50/88/95 %; `linear_light` off/on × noise 0/high (fixed seed) × floyd/atkinson/ostromoukhov/bayer8/hilbert; threshold sweep 64/128/192 on the 50 % flat; float32-pure adjust→noise repeat. Measure mean per 32 px window in linear vs source.

- [ ] **Step 2: Apply the pre-registered rules (no new decisions)**

Rule T (threshold): if max ED mean-shift across the sweep < 1.0 level → threshold slider hidden for ED family (`sync` disables + tooltip `ED conserves mean; tone via Depth/palette`); else keep + relabel to `Tone bias (ordered)`. Rule L (linear): if linear-ON error ≤ 1 level and OFF error ≥ 3 levels → UI builds new recipes with `linear_light` ON (`chk_linear.setChecked(True)` at build; model default and `from_dict` missing stay `False`, legacy preserved); else record negative result, no code.

- [ ] **Step 3: Verify (branch T/L pins + hashes intact)**

Run: full focused files for the touched area + `tests/test_reference_hashes.py`.
Expected: PASS, hash file unchanged.

- [ ] **Step 4: Commit + push**

```bash
git add tools/measure_transfer.py docs/research/dither-e1-transfer.md <files touched by the winning branch>
git commit -m 'feat(dither): decisiones E1 aplicadas (threshold/luz lineal)'
git push origin main
```

### Task 7: E2 spectral experiment + per-method serpentine defaults

**Files:**
- Create: `tools/measure_spectrum.py`, `docs/research/dither-e2-serpentine.md`
- Modify: `app/dither.py` (add `SERP_DEFAULT_ON: frozenset` — floyd from Task 2 plus winners), `app/ui/panels/document.py` (rule reads the set)
- Test: default-state pins per winner method

**Interfaces:**
- Consumes: Task 2's touched-flag rule (this task only changes the default set).

- [ ] **Step 1: Implement + run the spectral sweep**

Flats 1/2, 1/3, 1/8, 1/16 (512²); floyd/atkinson/ostromoukhov/jjn/hilbert/bluenoise/ign; serpentine off/on. Metrics: radial power spectrum, 0°/90° vs 45°/135° anisotropy energy, run-length histogram.

- [ ] **Step 2: Apply the pre-registered rule**

For each ED method: if ON-anisotropy < 70 % of OFF-anisotropy → add to `SERP_DEFAULT_ON`; Task 2's rule reads the set instead of `ED_METHODS`. Cross-check survivors against the Task 5 groups (a method both redundant and wormy is an alias candidate — record, do not act).

- [ ] **Step 3: Verify defaults + hashes**

Run: UI default tests + `tests/test_reference_hashes.py`. Expected: PASS, hash file unchanged.

- [ ] **Step 4: Commit + push**

```bash
git add tools/measure_spectrum.py docs/research/dither-e2-serpentine.md app/dither.py app/ui/panels/document.py tests/test_ui_a11y.py
git commit -m 'feat(dither): decisiones E2 aplicadas (serpentine por motor)'
git push origin main
```

### Task 8: E3 color-match experiment + conditional `match_space`

**Files:**
- Create: `tools/measure_colormatch.py`, `docs/research/dither-e3-colormatch.md`
- Modify (only if rule fires): `app/dither.py` (`_nearest_palette(..., space)` + `apply_method(..., match_space: str = "rgb")`), `app/preset_schema.py` (v3 migration `missing → "rgb"`), `app/preset_model.py`, COLOR panel (combo RGB/Oklab)
- Test: Oklab-vs-RGB ΔE pins (only if rule fires)

**Interfaces:**
- Produces: `match_space: str` (`"rgb"` default = legacy bytes) only on a positive result.

- [ ] **Step 1: Implement + run the sweep**

Synthetic Oklch sweep (L 0.1→0.95 vertical, hue horizontal, C≈0.12) + VAPOR/EMBER; match in sRGB vs linear vs Oklab; ordered per-channel vs luma-ordered index. Metrics: ΔE in Oklab after blur + count of pixels with hue flip > 60° vs local mean.

- [ ] **Step 2: Apply the pre-registered rule**

If Oklab mean-ΔE < 60 % of RGB mean-ΔE AND hue-flip pixels drop → implement `match_space` (default `"rgb"`, v3 migration, UI combo). Else record the negative result in the doc and change no product code.

- [ ] **Step 3: Verify (either branch)**

Run: focused tests + `tests/test_reference_hashes.py`. Expected: PASS, hash file unchanged.

- [ ] **Step 4: Commit + push**

```bash
git add tools/measure_colormatch.py docs/research/dither-e3-colormatch.md <files touched iff rule fired>
git commit -m 'feat(dither): decisiones E3 aplicadas (match_space)'
git push origin main
```

### Task 9: `stencil` engine (Sauvola local threshold)

**Files:**
- Create: `app/stencil.py` (`stencil_render(...)`, `STENCIL_DEFAULTS`)
- Modify: `app/dither.py` (roster + dispatch + `stencil: dict | None` cfg), `app/preset_model.py` + `app/preset_schema.py` (v3 line, `missing → None`), `app/ui/main_window.py` or panels (visibility box like MOTIF/ASCII, stencil-only)
- Test: `tests/test_dither.py` (determinism, phase shift, 2-ink + 4-ink paths)

**Interfaces:**
- Consumes: palette list, `threshold` (maps to Sauvola `k ≈ 0.2–0.35`), `pixel_size`, `phase`.
- Produces: `stencil_render(img, palette, k, radius_scale, grain, seed) -> Image`; cfg `{"k", "grain"}` (None = defaults).

- [ ] **Step 1: Write the failing tests**

```python
def test_stencil_deterministic():
    assert stencil_render(img, pal4).tobytes() == stencil_render(img, pal4).tobytes()

def test_stencil_phase_moves():
    assert stencil_render(img, pal4, phase=0).tobytes() != stencil_render(img, pal4, phase=3).tobytes()

def test_stencil_two_inks():
    out = stencil_render(img, pal2)  # single threshold T, no crash

def test_stencil_large_canvas_runs():
    out = stencil_render(big_img_1500px, pal4)  # integral buffers bounded, no OOM
    assert out.size == (1500, 1500)
```

- [ ] **Step 2: Run them to verify they fail**

Run: `$env:QT_QPA_PLATFORM='offscreen'; C:\venvs\dev\Scripts\python.exe -m pytest tests/test_dither.py -q -p no:cacheprovider --no-cov -k stencil`
Expected: FAIL (no engine).

- [ ] **Step 3: Implement the engine (numpy only)**

Luma float32 (linear iff `linear_light`); `r = max(4, round(min(H,W)/80)) * pixel_size`; box means via `cumsum` float64 (bounded temporaries, freed per call); `T = m·(1+k·(s/0.5−1))`; grain from `default_rng(0x5TE1 ^ phase)`; 1 bit for 2 inks, thresholds `T·(0.75, 1, 1.25)` across palette sorted by luma.

- [ ] **Step 4: Bless the new hashes (human-reviewed diff)**

Run: suite green, then `BLESS=1` for the new `stencil*` keys only; controller reviews the printed diff before commit. Existing 38 entries must show zero diff.

- [ ] **Step 5: Commit + push (grid count 36→37, update the pinned test)**

```bash
git add app/stencil.py app/dither.py app/preset_model.py app/preset_schema.py app/ui/main_window.py tests/test_dither.py tests/test_motors_grid.py tests/reference_hashes.json
git commit -m 'feat(dither): motor stencil (umbral local Sauvola)'
git push origin main
```

### Task 10: `riso` multi-ink engine (overprint, misregistered)

**Files:**
- Create: `app/riso.py` (`riso_render(...)`, `RISO_DEFAULTS`)
- Modify: `app/dither.py` (roster + dispatch + `riso: dict | None` cfg), preset model/schema (v3 line), visibility box (riso-only), `MANUAL.md` + `MANUAL_EN.md` (one row: needs ≥2 inks, BW fallback)
- Test: `tests/test_dither.py` (determinism, angles differ, BW fallback, no-crash on 2-ink)

**Interfaces:**
- Produces: `riso_render(img, palette, pixel_size, phase, pitch_scale) -> Image`.

- [ ] **Step 1: Write the failing tests**

```python
def test_riso_deterministic():
    assert riso_render(img, pal4).tobytes() == riso_render(img, pal4).tobytes()

def test_riso_phase_moves():
    assert riso_render(img, pal4, phase=0).tobytes() != riso_render(img, pal4, phase=2).tobytes()

def test_riso_needs_two_inks_falls_back_bw():
    out = riso_render(img, [(0,0,0)])  # documented BW fallback, no raise
    assert set(out.getdata()) <= {(0,0,0), (255,255,255)}

def test_riso_four_inks_no_crash():
    out = riso_render(img, pal4)
    assert out.size == img.size
```

- [ ] **Step 2: Run it to verify it fails**

Run: `$env:QT_QPA_PLATFORM='offscreen'; C:\venvs\dev\Scripts\python.exe -m pytest tests/test_dither.py -q -p no:cacheprovider --no-cov -k riso`
Expected: FAIL.

- [ ] **Step 3: Implement the engine (numpy only)**

Paper = lightest ink; inks = next up to 3, light→dark; coverage `smoothstep`; screen `cos(2πx'/p)+cos(2πy'/p)` rotated per ink `{15°, 75°, 45°}` cycling by ink index; 512-entry CDF LUT linearizes tone response; per-ink `roll` misregistration ±0–2 px seeded by phase; multiplicative overprint `out = where(m, out·ink/paper, out)` in sRGB float (documented).

- [ ] **Step 4: Bless the new hashes + update grid count (37→38)**

Same BLESS discipline as Task 9; existing entries zero-diff.

- [ ] **Step 5: Commit + push**

```bash
git add app/riso.py app/dither.py app/preset_model.py app/preset_schema.py app/ui/main_window.py MANUAL.md MANUAL_EN.md tests/test_dither.py tests/test_motors_grid.py tests/reference_hashes.json
git commit -m 'feat(dither): motor riso (tintas superpuestas desregistradas)'
git push origin main
```

### Task 11: `warp_lines` engine (tone-bent lines)

**Files:**
- Create: `app/warplines.py` (`warp_lines_render(...)`)
- Modify: `app/dither.py` (roster + dispatch + `warp: dict | None` cfg `{"pitch_scale", "amp"}`), preset model/schema (v3 line), visibility box, MANUAL row
- Test: `tests/test_dither.py` (determinism, amp moves away from straight, amp cap honored)

**Interfaces:**
- Produces: `warp_lines_render(img, palette, pitch, amp, phase) -> Image`; `pitch = 4·pixel_size` px, `amp` default 0.8 capped at 2.0 (UI cap).

- [ ] **Step 1: Write the failing tests**

```python
def test_warp_lines_deterministic():
    assert warp_lines_render(img, pal).tobytes() == warp_lines_render(img, pal).tobytes()

def test_warp_lines_amp_moves_away_from_straight():
    base = warp_lines_render(img, pal, amp=0.0)
    bent = warp_lines_render(img, pal, amp=0.8)
    assert base.tobytes() != bent.tobytes()

def test_warp_lines_amp_capped():
    assert warp_lines_render(img, pal, amp=5.0).tobytes() == warp_lines_render(img, pal, amp=2.0).tobytes()
```

- [ ] **Step 2: Run it to verify it fails**

Run: `$env:QT_QPA_PLATFORM='offscreen'; C:\venvs\dev\Scripts\python.exe -m pytest tests/test_dither.py -q -p no:cacheprovider --no-cov -k warp_lines`
Expected: FAIL.

- [ ] **Step 3: Implement the mask-threshold variant (vectorized; no ImageDraw polylines — YAGNI)**

`Lb` = gaussian blur of luma (σ = 0.6·pitch; implement blur with an existing repo helper); `u = (yy + amp·pitch·(Lb−0.5))/pitch`; triangular `tri`; `mask = (1−Lb) > tri`; phase shifts sampling columns. Mask-threshold version only.

- [ ] **Step 4: Bless hashes + grid count (38→39)**

Same discipline; existing entries zero-diff.

- [ ] **Step 5: Commit + push**

```bash
git add app/warplines.py app/dither.py app/preset_model.py app/preset_schema.py app/ui/main_window.py MANUAL.md MANUAL_EN.md tests/test_dither.py tests/test_motors_grid.py tests/reference_hashes.json
git commit -m 'feat(dither): motor warp_lines (lineas dobladas por tono)'
git push origin main
```

### Task 12: `detail` luma-unsharp inside `apply_method`

**Files:**
- Modify: `app/dither.py` (`apply_method(..., detail: float = 0.0)`, applied after `adjust`, before noise/drift, equal-RGB add + final clip)
- Modify: `app/preset_schema.py` (v3 line `missing → 0.0`), `app/preset_model.py`, DITHER panel (slider Detail 0–200 %, default 0)
- Test: `tests/test_dither.py` (0.0 ≡ legacy bytes; 1.0 raises high-freq energy on ED-wide kernels)

**Interfaces:**
- Produces: `detail: float` (0–2 UI as 0–200 %); σ = 0.8 + 0.6·pixel_size; `0.0` skips the block (hashes intact). `pre/post_sharpen` FX stay untouched.

- [ ] **Step 1: Write the failing tests**

```python
def test_detail_zero_is_legacy():
    assert apply_method(img, method="stucki", detail=0.0).tobytes() == apply_method(img, method="stucki").tobytes()
```

- [ ] **Step 2: Run it to verify it fails**

Run: `$env:QT_QPA_PLATFORM='offscreen'; C:\venvs\dev\Scripts\python.exe -m pytest tests/test_dither.py -q -p no:cacheprovider --no-cov -k detail`
Expected: FAIL (unknown kwarg).

- [ ] **Step 3: Implement the block + schema + slider**

- [ ] **Step 4: Run dither + schema pins (hashes unchanged)**

Run: `$env:QT_QPA_PLATFORM='offscreen'; C:\venvs\dev\Scripts\python.exe -m pytest tests/test_dither.py tests/test_presets.py tests/test_reference_hashes.py -q -p no:cacheprovider --no-cov`
Expected: PASS.

- [ ] **Step 5: Commit + push**

```bash
git add app/dither.py app/preset_schema.py app/preset_model.py app/ui/panels/document.py tests/test_dither.py
git commit -m 'feat(dither): detalle luma-unsharp pre-ruido'
git push origin main
```

### Task 13: `screen_angle` for analytic screens (+ conditional lines-merge)

**Files:**
- Modify: `app/ordered_maps.py` (`sample_tile_bilinear()` helper + rotated-coordinate lookup in `threshold_bias()`)
- Modify: `app/dither.py` (`apply_method(..., screen_angle: float | None = None)`; 0–179°, None = native; analytic screens only: halftone, cluster, lines-family, cross, grid; Bayer/ED raise nothing — silently ignored like `linear_light` on specials)
- Modify: preset schema/model (v3 line), pixel section (angle spin, enabled only for those methods)
- Modify (only if Task 5 groups lines/columns/diag): `METHOD_ALIASES += {"columns": ("lines", {"screen_angle": 90.0}), "diag": ("lines", {"screen_angle": 45.0})}` with override support in the load path + status note
- Test: angle None ≡ legacy; 0° ≡ native; overrides apply on old recipes

**Interfaces:**
- Consumes: Task 5 decision doc (read it first — the merge branch depends on it).
- Produces: `screen_angle: float | None`; alias-with-overrides form `(canonical, {field: value})`.

- [ ] **Step 1: Write the failing tests**

```python
def test_screen_angle_none_is_legacy():
    assert apply_method(img, method="halftone", screen_angle=None).tobytes() == apply_method(img, method="halftone").tobytes()

def test_screen_angle_zero_is_native():
    assert apply_method(img, method="halftone", screen_angle=0.0).tobytes() == apply_method(img, method="halftone").tobytes()
```

- [ ] **Step 2: Run them to verify they fail**

Run: `$env:QT_QPA_PLATFORM='offscreen'; C:\venvs\dev\Scripts\python.exe -m pytest tests/test_dither.py -q -p no:cacheprovider --no-cov -k screen_angle`
Expected: FAIL.

- [ ] **Step 3: Implement rotation-of-sampling-coordinates + conditional merge**

Rotate `(x, y)` by −θ before tile lookup; bilinear tile interpolation (nearest stays for the None path). No nearest-resample rotation of Bayer matrices anywhere.

- [ ] **Step 4: Run ordered + hash pins (existing entries unchanged)**

Run: `$env:QT_QPA_PLATFORM='offscreen'; C:\venvs\dev\Scripts\python.exe -m pytest tests/test_dither.py tests/test_reference_hashes.py tests/test_motors_grid.py -q -p no:cacheprovider --no-cov`
Expected: PASS.

- [ ] **Step 5: Commit + push**

```bash
git add app/ordered_maps.py app/dither.py app/preset_schema.py app/preset_model.py app/ui/panels/document.py tests/test_dither.py
git commit -m 'feat(dither): screen_angle para pantallas analiticas'
git push origin main
```

### Task 14: Warp modifiers for `scan_bayer`/`wave_map` (dedup, same pixels)

**Files:**
- Modify: `app/ordered_maps.py` (move scan/wave transforms into `apply_warp(tile, h, w, warp, phase)`; `threshold_bias(..., warp: str | None)`), `app/dither.py` (`apply_method(..., warp: str | None = None)`; `scan_bayer`/`wave_map` dispatch to `bayer8` + warp preset internally)
- Test: `tests/test_dither.py` (byte-equality old-vs-new path for both methods, all phases 0–3)

**Interfaces:**
- Produces: `warp: None | "scan" | "wave"`; method ids stay valid and render identical bytes.

- [ ] **Step 1: Write the failing equality test**

```python
def test_warp_modifier_matches_legacy_path():
    for phase in (0, 1, 2, 3):
        assert apply_method(img, method="scan_bayer", phase=phase).tobytes() == apply_method(img, method="bayer8", warp="scan", phase=phase).tobytes()
        assert apply_method(img, method="wave_map", phase=phase).tobytes() == apply_method(img, method="bayer8", warp="wave", phase=phase).tobytes()
```

- [ ] **Step 2: Run it to verify it fails**

Run: `$env:QT_QPA_PLATFORM='offscreen'; C:\venvs\dev\Scripts\python.exe -m pytest tests/test_dither.py -q -p no:cacheprovider --no-cov -k warp_modifier`
Expected: FAIL (unknown kwarg).

- [ ] **Step 3: Move the transforms, keep the ids as presets**

Existing `_scan_bayer`/`_wave_map` bodies move verbatim into `apply_warp`; threshold cache keys include the warp value.

- [ ] **Step 4: Run the hash suite (strongest proof: zero diff)**

Run: `$env:QT_QPA_PLATFORM='offscreen'; C:\venvs\dev\Scripts\python.exe -m pytest tests/test_reference_hashes.py tests/test_dither.py -q -p no:cacheprovider --no-cov`
Expected: PASS with `reference_hashes.json` untouched.

- [ ] **Step 5: Commit + push**

```bash
git add app/ordered_maps.py app/dither.py tests/test_dither.py
git commit -m 'refactor(dither): warp como modificador (mismos pixeles)'
git push origin main
```

### Task 15: Second hash table + numba parity oracle

**Files:**
- Modify: `tests/reference_hashes.json` (additive keys `"{method}|{param}={value}[+...]"`: serpentine=True × floyd/atkinson/ostromoukhov; pixel_size 2,3 × bayer8/floyd; 97×61 canvas × bayer8/floyd; phase 3 × wave_map/motif; 3-ink palette × floyd/bayer8)
- Create: `tools/check_numba_parity.py` (renders the matrix twice in subprocesses — with and without `NUMBA_DISABLE_JIT=1` — asserts exact equality)
- Test: `tests/test_numba_parity.py` (representative subset in-process: backend auto vs numpy equality)

**Interfaces:**
- Produces: key format `f"{method}|{param}={value}"` joined by `"+"`; parity tool exit 0.

- [ ] **Step 1: Write the failing parity test**

```python
def test_backends_agree_on_matrix():
    for method in ("floyd", "atkinson", "ostromoukhov", "bayer8", "hilbert"):
        assert render(method, backend="auto").tobytes() == render(method, backend="numpy").tobytes()
```

- [ ] **Step 2: Run it to verify the current state**

Run: `$env:QT_QPA_PLATFORM='offscreen'; C:\venvs\dev\Scripts\python.exe -m pytest tests/test_numba_parity.py -q -p no:cacheprovider --no-cov`
Expected: PASS if already equal (then the task hardens it into a pin) or FAIL pinpointing the divergent engine (fix within this task).

- [ ] **Step 3: Bless the additive keys (human-reviewed diff, existing entries zero-diff)**

- [ ] **Step 4: Run parity tool + full gate**

Run: `C:\venvs\dev\Scripts\python.exe tools/check_numba_parity.py` then the per-task gate.
Expected: both exit 0.

- [ ] **Step 5: Commit + push**

```bash
git add tests/reference_hashes.json tools/check_numba_parity.py tests/test_numba_parity.py
git commit -m 'test(dither): segunda tabla de hashes + paridad numba'
git push origin main
```

### Task 16: Unified data-driven ED core (one compilation)

**Files:**
- Modify: `app/accelerate.py` (single njit `ed_core(img, pal_or_none, dys, dxs, wts, t, serp, varc, ign)`; `ed_bw`/`ed_color` become thin wrappers via existing `coeffs_to_arrays`)
- Modify: `app/kernels.py` (numpy fallback untouched — it is the oracle)
- Test: existing parity + hash suites (no new test file; the suites are the proof)

**Interfaces:**
- Consumes: Task 15 parity tool (the acceptance gate for this refactor).
- Produces: one compiled specialization per dtype-shape class; dtypes enforced at the boundary (`np.ascontiguousarray(..., dtype=np.float32)`); no `fastmath`/`parallel`/`prange` in ED (order-of-summation changes).

- [ ] **Step 1: Record the pre-refactor baseline**

Run: `C:\venvs\dev\Scripts\python.exe tools/check_numba_parity.py` + full gate; save outputs to `F:\TEMP\temp\opencode\ed-baseline.txt`.
Expected: exit 0 (green baseline, else stop — do not refactor on red).

- [ ] **Step 2: Implement the single core + wrappers**

One njit function; wrappers only convert coeffs and enforce dtypes. No behavior flags added, none removed.

- [ ] **Step 3: Verify parity + full gate**

Run: parity tool + `$env:QT_QPA_PLATFORM='offscreen'; C:\venvs\dev\Scripts\python.exe -m pytest tests -m 'not slow' -n auto -q -p no:cacheprovider --no-cov` + fuzz + flake8.
Expected: all green; rollback rule — if red past the fix-loop cap, `git revert` the task commit and record the blocker in the ledger instead of forcing it.

- [ ] **Step 4: Commit + push**

```bash
git add app/accelerate.py app/kernels.py
git commit -m 'refactor(dither): nucleo ED unico guiado por datos'
git push origin main
```
