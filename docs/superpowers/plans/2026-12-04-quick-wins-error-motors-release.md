# Quick wins (error channel + motors M + release check) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Ship the three cheapest Claude wins without changing pixels or behavior: double-channel errors, discoverable motors grid without restoring the button, and a one-click release gate plus vocabulary fix.

**Architecture:** No new modules and no facade changes. Task 1 only reformats the single status line in `window_assembly.py`. Task 2 only adds one shortcuts-registry entry and routes `M` through the existing `window_keys` hold-key path (same anti-hijack pattern as Space). Task 3 is docs plus one Windows batch script that replays the existing gate.

**Tech Stack:** PySide6 (Qt), Python, existing `app/shortcuts.py` registry, existing `window_keys.py` dispatcher, Windows `.bat`.

**Spec:** `PRODUCT.md` (personas + offline promise), `DESIGN.md` (Amber Console, Single Source Rule, no second accent, no shadows), `QA.md` (gate definition), plus the Claude triage agreed with the owner (error double-channel, `M` without button, `release_check.bat` + glossary; text layer / thumbnails / audio explicitly out).

## Global Constraints

- Offline, no new dependencies (PySide6 + Pillow + numpy + numba + imageio-ffmpeg only).
- Code identifiers, comments and docstrings in English; commits and docs in Spanish.
- `venv` is `C:\venvs\dev`; gate runs with `$env:QT_QPA_PLATFORM='offscreen'`.
- Gate per task: `pytest tests -m 'not slow' -n auto -q -p no:cacheprovider --no-cov` EXIT 0 + `tools/fuzz_presets.py --cases 120 --seed 7` + `flake8 --max-line-length=120` on tracked files = 0.
- `git add` explicit file list; never commit `.superpowers/`; scratch in `F:\TEMP\temp\opencode`.
- Export pixels intact (`tests/reference_hashes.json` without re-bless); draft never presented as final.
- Push at the end of each task (`main` in sync).

## Review Focus

- Error text read only by color (amber on dark) with no second channel — a reasonable person expects `ERROR:` in words plus a glyph, persistent until the next action, and a screen-reader description.
- Pressing `M` while typing a file name or preset name must not open the grid — a reasonable person expects typing to win over single-key shortcuts.
- Opening the grid with no image must not crash — a reasonable person expects the honest "Open an image first" status (existing behavior, must survive).
- `release_check.bat` run from a clean checkout on Windows must fail loudly on the first red gate — a reasonable person expects a non-zero exit, not a green echo.
- Docs saying VIDEO where the UI says MOTION (and preset where the code means recipe) — a reasonable person expects one glossary to resolve it.

---

### Task 1: Double-channel error line (words + glyph, no new color)

**Files:**
- Modify: `app/ui/window_assembly.py:351-382` (`set_status`, `report_error`)
- Test: `tests/test_ui_video.py:386-392` (existing pin, update assertions only by addition)

**Interfaces:**
- Consumes: `app.log.friendly_message(msg: str) -> str`, `app.log.split_report_tag(msg: str) -> tuple[str|None, str]`.
- Produces: `report_error(win, prefix: str, msg: str) -> None` writes `win.lbl_status` text always containing the substrings `ERROR`, `✖`, the report id in brackets when present (e.g. `E0042`), and the friendly hint; updates `win.lbl_res` accessible description with the same text plus `Retry with F5`.

- [ ] **Step 1: Write the failing test**

```python
def test_report_error_double_channel(window):
    window._report_error("Video error", "[E0042] The truth value of an array is ambiguous")
    text = window.lbl_status.text()
    assert "ERROR" in text and "✖" in text and "E0042" in text
    window._report_error("Video error", "plain boom")
    assert "ERROR" in window.lbl_status.text() and "plain boom" in window.lbl_status.text()
```

- [ ] **Step 2: Run it to verify it fails**

Run: `$env:QT_QPA_PLATFORM='offscreen'; C:\venvs\dev\Scripts\python.exe -m pytest tests/test_ui_video.py::test_report_error_double_channel -q -p no:cacheprovider --no-cov`
Expected: FAIL (no `ERROR`/`✖` prefix yet).

- [ ] **Step 3: Implement the format change in `report_error`**

Exact format (English code, no new color): `✖ ERROR — {prefix} [{rid}]: {hint}` with id, else `✖ ERROR — {prefix}: {hint}`. Keep `set_status` as the only writer (status line is already persistent — no timers). Keep the existing `lbl_res` accessible-description update, prefixing the same text.

- [ ] **Step 4: Run the old + new pins**

Run: `$env:QT_QPA_PLATFORM='offscreen'; C:\venvs\dev\Scripts\python.exe -m pytest tests/test_ui_video.py tests/test_ui_a11y.py -q -p no:cacheprovider --no-cov`
Expected: PASS (old test still finds `E0042`, `internal bug`, `plain boom`; new test finds `ERROR` + `✖`).

- [ ] **Step 5: Commit + push**

```bash
git add app/ui/window_assembly.py tests/test_ui_video.py
git commit -m "fix(a11y): canal doble de error (ERROR + glifo, sin color nuevo)"
git push origin main
```

### Task 2: Motors grid discoverable via `M` (no button restored)

**Files:**
- Modify: `app/shortcuts.py:22-57` (add one `ACTIONS` row)
- Modify: `app/ui/menus.py:130-135` (View entry shows the key, no direct shortcut to avoid double-fire)
- Modify: `app/ui/window_keys.py:12-53` (dispatch `M`, guarded)
- Modify: `app/ui/panels/document.py:88-91` (tooltip + accessible description mention `M`)
- Test: `tests/test_shortcuts.py` (defaults), `tests/test_motors_grid.py` (dispatch + guard)

**Interfaces:**
- Consumes: `shortcuts.effective_for(win, action_id: str) -> str`, `shortcuts.event_matches(event, text: str) -> bool`, `win.open_motors_grid() -> None`.
- Produces: action id `view_motors_grid` ("Motors grid…", default `"M"`); `window_keys.dispatch` opens the grid on `M` unless focus is in an editable (`QLineEdit`, `QComboBox` editable, `QSpinBox` line edit) or a modal dialog is open; menu View shows `Motors grid… M` as a hint.

- [ ] **Step 1: Write the failing tests**

```python
def test_motors_grid_shortcut_default(window):
    from app import shortcuts as S
    assert S.effective_for(window, "view_motors_grid") == "M"

def test_motors_grid_key_opens_grid(window, monkeypatch):
    opened = []
    monkeypatch.setattr(window, "open_motors_grid", lambda: opened.append(True))
    # simulate M keypress via window_keys.dispatch with a fake event carrying key M, no modifiers
    assert dispatched is True and opened == [True]

def test_motors_key_ignored_while_typing(window, monkeypatch):
    # focus in a QLineEdit -> dispatch returns False, grid not opened
    assert dispatched is False and opened == []
```

- [ ] **Step 2: Run them to verify they fail**

Run: `$env:QT_QPA_PLATFORM='offscreen'; C:\venvs\dev\Scripts\python.exe -m pytest tests/test_shortcuts.py tests/test_motors_grid.py -q -p no:cacheprovider --no-cov`
Expected: FAIL (`view_motors_grid` unknown / dispatch ignores `M`).

- [ ] **Step 3: Implement the registry + guarded dispatch**

Add `("view_motors_grid", "Motors grid…", "M")` to `ACTIONS`. In `menus.py` pass `action_id="view_motors_grid"` on the existing View entry but do NOT set a `QAction` shortcut (same reason as `Show original`: the hold-key matcher owns single keys). In `window_keys.py` handle `M` via `event_matches(event, effective_for(win, "view_motors_grid"))` with the editable-focus + modal guards, calling `win.open_motors_grid()` (which already no-ops honestly with no image). Update `cmb_method` tooltip/accessible description to `38 dithering engines — press M for grid (Alt+Left/Right to step)`.

- [ ] **Step 4: Run the motors + shortcuts + a11y pins**

Run: `$env:QT_QPA_PLATFORM='offscreen'; C:\venvs\dev\Scripts\python.exe -m pytest tests/test_shortcuts.py tests/test_motors_grid.py tests/test_ui_a11y.py -q -p no:cacheprovider --no-cov`
Expected: PASS, and `M` absent from `find_conflicts` dupes.

- [ ] **Step 5: Commit + push**

```bash
git add app/shortcuts.py app/ui/menus.py app/ui/window_keys.py app/ui/panels/document.py tests/test_shortcuts.py tests/test_motors_grid.py
git commit -m "feat(ux): rejilla motors con tecla M sin restaurar boton"
git push origin main
```

### Task 3: `release_check.bat` + glossary (preset/recipe/MOTION)

**Files:**
- Create: `tools/release_check.bat`
- Modify: `docs/DEVELOPMENT.md` (one `## Vocabulary` section, ~15 lines)
- Modify: `README.md:26-27` + `MANUAL.md` (1–2 lines each: panel name MOTION, never VIDEO; recipe wording untouched)
- Test: manual run of the bat (no new pytest file; gate itself is the test)

**Interfaces:**
- Consumes: nothing new (replays the gate).
- Produces: `tools/release_check.bat` exiting non-zero on first failure; `docs/DEVELOPMENT.md## Vocabulary` defining `preset` (saved JSON), `factory preset` (13 bundled), `recipe` (live working values incl. session-only envelopes/morph/clip-ref), `.trakk` (offline bundle image + recipe + session), `MOTION panel` (the UI accordion page; owns the video preview — docs must never call it VIDEO panel).

- [ ] **Step 1: Write the script + glossary draft (this is the failing state)**

Batch content (exact commands, Windows-safe, no new tools): set `QT_QPA_PLATFORM=offscreen`, run `C:\venvs\dev\Scripts\python.exe -m pytest tests -m "not slow" -n auto -q -p no:cacheprovider --no-cov`, then `fuzz_presets.py --cases 120 --seed 7`, then `flake8 --max-line-length=120` over tracked `app/*.py tests/*.py tools/*.py`, each with `if errorlevel 1 exit /b 1`. Glossary: 5 terms above, one line each.

- [ ] **Step 2: Run it to verify it runs the gate**

Run: `tools\release_check.bat`
Expected: first run executes all three gates (may be slow ~1 min); any red gate exits `1`.

- [ ] **Step 3: Fix wording fallout only**

Replace docs occurrences of `VIDEO panel/preview` meaning the accordion page with `MOTION panel (video preview)`; do not rename any code identifier (`VIDEO_DEFAULT_SIZE`, `build_video_section`, `_video_bar` stay).

- [ ] **Step 4: Run the doc-adjacent pins**

Run: `$env:QT_QPA_PLATFORM='offscreen'; C:\venvs\dev\Scripts\python.exe -m pytest tests/test_docs.py tests/test_shortcuts.py -q -p no:cacheprovider --no-cov` (or the closest docs/gate test file if renamed; goal: no broken doc-link test)
Expected: PASS.

- [ ] **Step 5: Commit + push**

```bash
git add tools/release_check.bat docs/DEVELOPMENT.md README.md MANUAL.md MANUAL_EN.md
git commit -m "docs(tooling): release_check.bat + glosario preset-recipe-MOTION"
git push origin main
```
