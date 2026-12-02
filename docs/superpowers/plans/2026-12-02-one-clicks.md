# One-clicks Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Botones `Social 1:1` (1080×1080) y `Bandcamp 1:1` (1400×1400) junto a Spotify, document-only, con pines espejo del de Spotify.

**Architecture:** Helper genérico `_apply_canvas_preset(win, w, h, ratio)` en `app/ui/panels/document.py` (baile W/H+ratio sin Length) + 2 wrappers finos + 2 botones en `sp_row2`; `_apply_spotify_canvas` intacto; pines en `tests/test_ui_video.py`.

**Tech Stack:** Python, PySide6, pytest offscreen, flake8.

**Spec:** `docs/superpowers/specs/2026-12-02-one-clicks-design.md`

## Global Constraints

- Offline, sin deps nuevas; nada a `requirements.txt`.
- Commits en español; flake8 `--max-line-length=120` limpio antes de cada commit.
- Export intacto; receta y Length intactos (stills).
- `git add` explícito; no `.superpowers/`, no scratch.
- Puerta por pieza: `pytest tests -m 'not slow' -n auto -q -p no:cacheprovider --no-cov` con `$env:QT_QPA_PLATFORM='offscreen'` EXIT 0 + `tools/fuzz_presets.py --cases 120 --seed 7` ok + flake8 0 en trackeados; push al final de la pieza.

## Review Focus

- Cada botón cambia SOLO ratio+W/H — receta (method+palette) y duración intactas, pineado.
- Medidas exactas: (1080, 1080) y (1400, 1400); ratio `1:1` sin refill (señales bloqueadas como Spotify).
- `_apply_spotify_canvas` sin diff — el pin Spotify existente debe seguir verde.
- working canvas Bandcamp = 1400 (mínimo oficial; el 3000 ideal ya lo cubre DISTRO_3000).

---

### Task 1: Helper + botones + pines

**Files:**
- Modify: `app/ui/panels/document.py`
- Test: `tests/test_ui_video.py` (añadir 2 tests)

**Interfaces:**
- Consumes: `win.spn_canvas_w/h`, `win.cmb_ratio`, `win._on_canvas_wh_changed`, `win._sync_docdims`, `win._schedule_refresh`, `doc_dims` (test).
- Produces: `_apply_canvas_preset(win, w, h, ratio)`, `_apply_social_square_canvas(win)`, `_apply_bandcamp_canvas(win)`, `win.btn_social_canvas`, `win.btn_bandcamp_canvas`.

- [ ] **Step 1: Write the failing tests**

```python
def test_social_button_leaves_recipe_and_length(window):
    from app.ui.params_controller import doc_dims
    before_recipe = (window.current_params().method, window.current_params().palette)
    before_dur = float(window.spn_duration.value())
    window.btn_social_canvas.click()
    assert doc_dims(window) == (1080, 1080)
    assert window.cmb_ratio.currentText() == "1:1"
    assert (window.current_params().method, window.current_params().palette) == before_recipe
    assert float(window.spn_duration.value()) == before_dur

def test_bandcamp_button_leaves_recipe_and_length(window):
    ...  # igual con btn_bandcamp_canvas y (1400, 1400)
```

- [ ] **Step 2: Run tests to verify they fail** — FAIL (botones no existen).

```bash
C:\venvs\dev\Scripts\python.exe -m pytest tests/test_ui_video.py -q -p no:cacheprovider --no-cov -k "social_button or bandcamp_button"
```

- [ ] **Step 3: Implement en `panels/document.py`**

`_apply_canvas_preset(win, w, h, ratio)`: réplica del baile Spotify (spins con blockSignals, setValue, `_on_canvas_wh_changed`, ratio con señales bloqueadas, `_sync_docdims`, `_schedule_refresh`) SIN tocar `spn_duration`. Wrappers de una línea. En `sp_row2`, tras `btn_spotify_canvas`: `btn_social_canvas = QPushButton("Social 1:1")` + tooltip con medida y "recipe untouched"; `btn_bandcamp_canvas = QPushButton("Bandcamp 1:1")` + tooltip. No tocar `_apply_spotify_canvas`.

- [ ] **Step 4: Tests + flake8 + commit**

```bash
C:\venvs\dev\Scripts\python.exe -m pytest tests/test_ui_video.py -q -p no:cacheprovider --no-cov
C:\venvs\dev\Scripts\flake8 --max-line-length=120 app/ui/panels/document.py tests/test_ui_video.py
git add app/ui/panels/document.py tests/test_ui_video.py
git commit -m "feat(oneclick): botones Social 1:1 + Bandcamp 1:1 (document-only)"
```

### Task 2: Docs + puerta + push

**Files:**
- Modify: `MANUAL.md` (fila one-clicks), `QA.md` (gate: clic en cada botón), `ROADMAP.md` (one-clicks → done), `CHANGELOG.md` (entrada en curso)

- [ ] **Step 1: Docs** — MANUAL donde vive el botón Spotify; QA línea de gate; ROADMAP done-note; CHANGELOG entrada.

- [ ] **Step 2: Puerta completa + push**

```bash
$env:QT_QPA_PLATFORM='offscreen'; C:\venvs\dev\Scripts\python.exe -m pytest tests -m 'not slow' -n auto -q -p no:cacheprovider --no-cov
C:\venvs\dev\Scripts\python.exe tools/fuzz_presets.py --cases 120 --seed 7
C:\venvs\dev\Scripts\flake8 --max-line-length=120 $(git ls-files 'app/*.py' 'tests/*.py' 'tools/*.py' | Select-Object)
git add MANUAL.md QA.md ROADMAP.md CHANGELOG.md docs/superpowers/plans/2026-12-02-one-clicks.md docs/superpowers/specs/2026-12-02-one-clicks-design.md
git commit -m "docs(oneclick): Social + Bandcamp + puerta"
git push origin main
```

Si el gate falla por causa ajena (flake xdist): reintentar una vez antes de reportar, con el fallo exacto.
