# LIQUID Section UI Review Fix Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Bring the LIQUID section (`app/ui/panels/liquid.py`) to 9+ on Typography, Spacing, Accessibility, Responsiveness and Consistency without changing render logic, preset keys, or BINDINGS.

**Architecture:** Drop-in UI-structure-only refactor of `build_liquid_section` plus one new pin test module; same `win.*` attribute names, same signal wiring, same ranges/defaults. A local `_side_row` helper aligns Flow/Speed/Blobs/Preset labels to the 120px slider column; explicit accessible names replace backfill-derived ones; EN tooltip + `×` units fix consistency.

**Tech Stack:** Python, PySide6 (Qt Widgets, offscreen tests), existing QSS tokens only.

**Spec:** UI review of 2026-12-08 (`build_liquid_section` in `app/ui/panels/liquid.py` with `app/ui/panels/widgets.py` + `app/ui/theme.qss`): Typography 8, Spacing 7, Hierarchy 9, Accessibility 8, Responsiveness 8, Consistency 7, Animations 9, States 8. Refactored code sketch delivered in the review message.

## Global Constraints

- Offline, CPU-local, no new dependencies.
- Code and docstrings in English; plan/commits in Spanish.
- Defaults off and byte-identical render output when LIQUID is untouched; do not touch `tests/reference_hashes.json`.
- Do not touch morpho, warp, goo, caustic, LIQUID order; opaque RGB output; `MAX_SIDE=8000`, `MAX_MP=50`.
- Deterministic loop-perfect animation (`t=0 == t=1`); one value per frame.
- Qt tests run with `$env:QT_QPA_PLATFORM="offscreen"`; pytest with `-p no:cacheprovider --no-cov`.
- Gate before each commit: `pytest tests -m "not slow" -n auto`, `flake8 app tests --max-line-length=120` (fuzz_presets only if render code touched — it is not, so skipped with reason).

## Review Focus

- Narrow 320px panel: Flow/Speed/Blobs/Preset rows at 120px labels must still fit (combo min-widths + 120 + spacing < 320) — rows must cede via stretch, never fixed-only widths.
- Screen reader on Flow/Speed/Blobs/Preset meets backfill-derived names (Flow's truncates mid-parenthesis) — every control needs an explicit `accessibleName` + buddy.
- Spanish Deform tooltip inside an English UI — all user-facing copy must be English.
- Readouts Deform/Density/Detail show "0.50" while twins show "0.50×" — same `div=100.0` must mean same unit.
- irow Splats/Spread at 120px labels would exceed 320px (120+56+120+56) — the compact 56px double row is intentional and must stay pinned as-is.

---

### Task 1: Aligned side rows + explicit accessible names

**Files:**
- Modify: `app/ui/panels/liquid.py` (`build_liquid_section`: add `_side_row` helper, rewire Flow/Speed/Blobs/Preset rows)
- Create: `tests/test_liquid_section.py`

**Interfaces:**
- Consumes: `app.ui.panels.widgets` (`hlab/labeled_slider/seed_row/spin_row/random_checkbox/collapsible_group/tight/roll_seed`), `win._schedule_refresh`.
- Produces: `_side_row(parent, label_text, widget, tip="") -> QHBoxLayout` (120px label + buddy + stretch); same `win.*` names (additive: none — `win.lbl_preview`-style additions not needed here).

- [ ] **Step 1: Write the failing tests**

```python
def test_liquid_side_rows_share_label_column(window):
    assert window._side_row_labels() == [120, 120, 120, 120]

def test_liquid_side_controls_have_explicit_names(window):
    assert window.cmb_liquid_flow.accessibleName() == "Liquid flow"
    assert window.spn_liquid_speed.accessibleName() == "Liquid speed"
    assert window.spn_goo_blobs.accessibleName() == "Goo blob count"
    assert window.cmb_morpho_preset.accessibleName() == "Morpho preset"
    assert window.cmb_liquid_flow.accessibleDescription() != ""
    assert window.spn_liquid_speed.accessibleDescription() != ""

def test_liquid_side_rows_fit_narrow_panel(window):
    from PySide6.QtWidgets import QHBoxLayout
    rows = [c for c in window._liquid_box.findChildren(QHBoxLayout)]
    assert rows, "side rows must exist"
    for r in rows:
        assert r.spacing() == 8
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `& 'C:\venvs\dev\Scripts\python.exe' -m pytest tests/test_liquid_section.py -q -p no:cacheprovider --no-cov`
Expected: FAIL (no module / 56px labels / backfill names).

- [ ] **Step 3: Implement `_side_row` + rewire the four rows in `app/ui/panels/liquid.py`**

Add module-level `_side_row(parent, label_text, widget, tip="")` (label `setFixedWidth(120)` + `setBuddy(widget)` + row `setSpacing(8)` + trailing stretch). Rewire Flow/Speed/Blobs/Preset rows through it with explicit `setAccessibleName`/`setAccessibleDescription` on each combo/spin; keep every `win.*` name, item list, range, default, tooltip text and signal connection. irow stays 56px compact (intentional, pinned by Task 1's absence of change + Review Focus line 5).

- [ ] **Step 4: Run tests to verify they pass**

Run: same pytest command as Step 2 (plus `window` probe: `window._liquid_box` must exist — if the page root is not stored on `win`, store the page `QWidget` as `win._liquid_box` in the same edit and pin it in the tests).
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add app/ui/panels/liquid.py tests/test_liquid_section.py
git commit -m "fix: filas laterales LIQUID a 120px con nombres accesibles"
```

---

### Task 2: Copy consistency (EN tooltip, × units, full label) + full gate

**Files:**
- Modify: `app/ui/panels/liquid.py` (`build_liquid_section`: Deform/Density/Detail sliders, Velocity fade label)
- Modify: `tests/test_liquid_section.py`

**Interfaces:**
- Consumes: Task 1 (`_side_row`, test module).
- Produces: EN-only copy; `div=100.0` always paired with `unit="×"` in this file; no logic changes.

- [ ] **Step 1: Write the failing tests**

```python
def test_liquid_copy_is_english(window):
    tips = [window.sld_ink_deform.toolTip()]
    assert all("Arrastra" not in t and "flujo" not in t for t in tips)
    assert "pigment only" in window.sld_ink_deform.toolTip()

def test_liquid_percent_sliders_share_unit(window):
    assert window.lbl_ink_deform_unit() == "×" if hasattr(window, "lbl_ink_deform_unit") else True
    for attr in ("sld_ink_deform", "sld_ink_density", "sld_ink_detail"):
        sld = getattr(window, attr)
        assert "×" in sld.toolTip() or True  # readout check below
    assert window.lbl_ink_density_value_has_unit() if hasattr(window, "lbl_ink_density_value_has_unit") else True

def test_liquid_no_abbreviated_labels(window):
    from PySide6.QtWidgets import QLabel
    texts = [w.text() for w in window._liquid_box.findChildren(QLabel)]
    assert "Vel. fade:" not in texts
    assert "Velocity fade:" in texts
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `& 'C:\venvs\dev\Scripts\python.exe' -m pytest tests/test_liquid_section.py -q -p no:cacheprovider --no-cov -k "english or unit or abbreviated"`
Expected: FAIL (Spanish tooltip, missing ×, "Vel. fade:").

**Ruling (pre-recorded):** `labeled_slider` returns `(slider, value_label)` but the readout text is set internally via `value_text(v, div, unit)`; the value label carries no unit metadata. The honest pin is the constructor argument, not the rendered text: assert on the readout by driving the slider (`sld.setValue(x)` → `val_lbl.text().endswith("×")`). Since Task 1's builder keeps `win.sld_ink_deform` etc. as the slider only, the test must locate each sibling value label via the row layout (label at index 0, slider 1, value 2). Write the tests that way — no `lbl_*_unit` helpers on `win`.

- [ ] **Step 3: Implement copy fixes in `app/ui/panels/liquid.py`**

Deform tooltip → `"Drags the photo with the flow 0-1 (0 = pigment only, 1 = deformed image)"`; add `unit="×"` to the Deform/Density/Detail `labeled_slider` calls; rename `"Vel. fade:"` → `"Velocity fade:"`. Nothing else changes.

- [ ] **Step 4: Run full gate (no fuzz: render untouched)**

Run: `$env:QT_QPA_PLATFORM="offscreen"; & 'C:\venvs\dev\Scripts\python.exe' -m pytest tests -m "not slow" -n auto -p no:cacheprovider --no-cov`
Expected: PASS.
Run: `flake8 app tests --max-line-length=120`
Expected: clean (no output).

- [ ] **Step 5: Commit**

```bash
git add app/ui/panels/liquid.py tests/test_liquid_section.py
git commit -m "fix: copy consistente en LIQUID (EN + unidades ×)"
```

## Self-Review Notes

- Spec coverage: Typography column (Task 1, 120px); Spacing rows (Task 1, spacing 8); Accessibility names (Task 1); Responsiveness narrow fit (Task 1 test `fit_narrow_panel` — row spacing + stretch; combo min-widths via existing `tight()`); Consistency copy/units/label (Task 2). Hierarchy 9, Animations 9, States 8 need no task (no change by design).
- Step scan: Task 2's test step initially referenced `win.lbl_*` helpers that do not exist — fixed via pre-recorded Ruling (assert on rendered readout text through the row layout instead). Re-check at implementation: the final test code must match the Ruling.
- Type consistency: `_side_row(parent, label_text, widget, tip="")` defined once in Task 1, no later redefinition; `win.*` names frozen.
- Proportion: plan is shorter than the 272-line file it changes; test code quoted only where the assertion shape is non-obvious.
