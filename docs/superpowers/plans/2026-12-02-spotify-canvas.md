# Spotify Canvas one-click Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Un botón `Spotify 9:16` en Document deja canvas (576×1024) y loop (3–8s) listos sin tocar receta ni diálogo.

**Architecture:** Espejo de `_apply_sp404_canvas` (spins por el path normal W/H) + set de `spn_duration` a 5s + `apply_length` existente; pines de botón en test UI.

**Tech Stack:** PySide6, pytest offscreen, flake8.

**Spec:** `docs/superpowers/specs/2026-12-02-spotify-canvas-design.md`

## Global Constraints

- Offline, sin deps nuevas; document-only (no toca preview, receta ni diálogo); nada a `requirements.txt`.
- Commits en español; flake8 `--max-line-length=120` limpio antes de cada commit.
- Sigue el patrón `_apply_sp404_canvas` (`app/ui/panels/document.py:214-238`): spins con señales bloqueadas, unlink si hace falta, `_on_canvas_wh_changed()` al final.

## Review Focus

- Ratio 9:16 ya seleccionado + doc 3000: el botón debe llevar a (576,1024), no a `canvas_size_for` legacy (1688,3000) — test en T1.
- Modo morph con chain: el solve de Length no debe romper la chain — test en T1.
- El botón no toca método/paleta/pixel ni MP4 del diálogo — test en T1.

---

### Task 1: Botón Spotify 9:16 (canvas + loop 3–8s)

**Files:**
- Modify: `app/ui/panels/document.py` (junto a `btn_sp404_canvas`, ~línea 311)
- Test: `tests/test_ui_render.py` o `tests/test_ui_video.py` (elegir el que tenga fixture `window` + asserts de canvas)

**Interfaces:**
- Consumes: `win.spn_canvas_w/h`, `win.cmb_ratio`, `win.spn_duration`, `win._on_canvas_wh_changed()`, `apply_length` de `video_controller`, `doc_dimensions` de `app.canvas`.
- Produces: `win.btn_spotify_canvas` + `_apply_spotify_canvas(win)`: ratio 9:16, spins (576,1024), `spn_duration`=5.0, `apply_length()`, refresh.

- [ ] **Step 1: Write the failing test**

```python
def test_spotify_button_leaves_canvas_ready(window):
    window.btn_spotify_canvas.click()
    from app.ui.params_controller import doc_dims
    assert doc_dims(window) == (576, 1024)
    assert window.cmb_ratio.currentText() == "9:16"
    assert float(window.spn_duration.value()) == 5.0
    from app.ui.video_controller import planned_total
    plan = planned_total(window)
    assert 3.0 <= float(plan["actual_s"]) <= 8.0
    # receta intacta
    assert window.current_params().method == <lo que hubiera>
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_ui_video.py -q -p no:cacheprovider --no-cov -k spotify`
Expected: FAIL with AttributeError (`btn_spotify_canvas` no existe).

- [ ] **Step 3: Implement `_apply_spotify_canvas` + botón en `app/ui/panels/document.py`**

Espejo de `_apply_sp404_canvas`: bloquea señales, fija ratio 9:16 + spins 576×1024, desbloquea, `_on_canvas_wh_changed()`; luego `spn_duration.setValue(5.0)` + `apply_length(win)` (reutiliza el solver: dissolve/morph→Hold, resto→n=L×FPS). Tooltip honesto con los números.

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/test_ui_video.py tests/test_ui_render.py -q -p no:cacheprovider --no-cov`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add app/ui/panels/document.py tests/test_ui_video.py
git commit -m 'feat(spotify): botón 9:16 deja canvas 576x1024 y loop 3-8s'
```

### Task 2: Docs + MANUAL row + puerta

**Files:**
- Modify: `MANUAL.md` (fila MOTION/Document del botón), `QA.md` (línea Spotify), `CHANGELOG.md` (entrada versión)
- Test: ninguno nuevo (puerta)

**Interfaces:**
- Consumes: T1.
- Produces: docs + push.

- [ ] **Step 1: Docs (una línea por doc)**

MANUAL: botón + números; QA: gate `SPOTIFY_916` + botón; CHANGELOG: entrada.

- [ ] **Step 2: Puerta + push**

Run: fast suite + fuzzer + flake8 trackeados.
Expected: EXIT 0 todo; `git push origin main`.
