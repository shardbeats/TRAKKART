# Motors Grid Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Diálogo con la imagen actual en los 38 motores; un clic aplica el motor sin cerrar.

**Architecture:** Nuevo `app/ui/motors_dialog.py` (`MotorsDialog`: grid de `QPushButton` con `render_preview_small(src, preset+method, 160)`, relleno progresivo por `QTimer` + `fill_all()` síncrono para tests, clic = combo + `_schedule_refresh` + status); `MainWindow.open_motors_grid()` + botón en panel Document + entrada en menú View.

**Tech Stack:** Python, PySide6 (QDialog/QScrollArea/QGridLayout/QTimer), Pillow, `render_preview_small`, pytest offscreen, flake8.

**Spec:** `docs/superpowers/specs/2026-12-02-motors-grid-design.md`

## Global Constraints

- Offline, sin deps nuevas; nada a `requirements.txt`.
- Commits en español; flake8 `--max-line-length=120` limpio antes de cada commit.
- Export intacto; solo cambia `method` (el undo de receta lo cubre).
- Una sola `QScrollArea`; diálogos offscreen-testeables.
- `git add` explícito; no `.superpowers/`, no scratch.
- Puerta por pieza: `pytest tests -m 'not slow' -n auto -q -p no:cacheprovider --no-cov` con `$env:QT_QPA_PLATFORM='offscreen'` EXIT 0 + `tools/fuzz_presets.py --cases 120 --seed 7` ok + flake8 0 en trackeados; push al final de la pieza.

## Review Focus

- Clic en celda cambia SOLO el método — paleta, threshold, pixel_size y FX intactos (comparación honesta).
- El diálogo nunca bloquea al abrir — 38 renders van troceados; sin src no abre (status, no excepción).
- Clic no cierra (comparar varias), Close/Esc sí; el método aplicado dispara el refresh normal (debounce 350ms, no render en el slot del clic).
- Celda del método actual resaltada y actualizada al aplicar.
- Sin hilos nuevos (QTimer + `fill_all`); sin atajos nuevos.

---

### Task 1: Diálogo + `fill_all` + clic-aplica + tests

**Files:**
- Create: `app/ui/motors_dialog.py`
- Test: `tests/test_motors_grid.py` (nuevo)

**Interfaces:**
- Consumes: `app.dither.METHODS`, `render_preview_small(img, preset, max_side)` (`app.services.render_service`), `pil_to_pixmap` (`app.ui.qt_image`), `win.src`, `win.current_params().to_dict()`, `win.cmb_method.setCurrentText`, `win._schedule_refresh`, `win._status`.
- Produces: `MotorsDialog(win)` con `_cells`, `_pending`, `fill_all()`, `_fill_chunk()`, `_apply(method)`.

- [ ] **Step 1: Write the failing tests**

```python
def test_motors_grid_builds_38_cells(window):
    ...  # dlg = MotorsDialog(window); len(dlg._cells) == 38; nombres == METHODS

def test_motors_grid_fill_all(window):
    ...  # fill_all(); toda celda con pixmap/thumbnail (no placeholder)

def test_motors_grid_click_applies_method(window):
    ...  # clic celda "floyd" → cmb_method == "floyd" (+ undo de receta marcado)

def test_motors_grid_no_image_no_open(window, monkeypatch):
    ...  # src None → open_motors_grid avisa y no abre (o el diálogo lo rechaza)
```

(El implementador fija aserciones exactas contra `test_ui_dialogs.py` como patrón: fixture `window`, offscreen, `QTest.mouseClick` o `button.click()`.)

- [ ] **Step 2: Run tests to verify they fail** — FAIL (módulo no existe).

```bash
C:\venvs\dev\Scripts\python.exe -m pytest tests/test_motors_grid.py -q -p no:cacheprovider --no-cov
```

- [ ] **Step 3: Implement `app/ui/motors_dialog.py`**

`MotorsDialog(QDialog)`: título `Motors`, `QScrollArea` + `QGridLayout` (5 columnas); por método: `QPushButton` con icono (`pil_to_pixmap(thumb)`) + texto, `accessibleName=method`, `clicked → _apply`. `__init__` guarda `src` y dict de receta; `_pending = list(METHODS)`; `fill_all()`: para cada método pendiente, `preset = Preset.from_dict({...receta, "method": m})`, `thumb = render_preview_small(src, preset, 160)`, set icono + marca llena. `_apply(m)`: `cmb_method.setCurrentText(m)` + `_schedule_refresh()` + `status(f"Method: {m}")` + mueve el resaltado. Si `win.src is None`, `__init__` eleva `ValueError` honesto (el opener lo convierte en status).

- [ ] **Step 4: Tests + flake8 + commit**

```bash
C:\venvs\dev\Scripts\python.exe -m pytest tests/test_motors_grid.py -q -p no:cacheprovider --no-cov
C:\venvs\dev\Scripts\flake8 --max-line-length=120 app/ui/motors_dialog.py tests/test_motors_grid.py
git add app/ui/motors_dialog.py tests/test_motors_grid.py
git commit -m "feat(motors): dialogo rejilla 38 motores + clic-aplica"
```

### Task 2: Relleno progresivo + entradas (botón/menú/opener)

**Files:**
- Modify: `app/ui/motors_dialog.py`, `app/ui/main_window.py` (`open_motors_grid`), `app/ui/panels/document.py` (`btn_motors`), `app/ui/menus.py` (View → Motors grid…)
- Test: `tests/test_motors_grid.py` (añadir chunk + opener)

**Interfaces:**
- Consumes: `MotorsDialog` (Task 1).
- Produces: `MainWindow.open_motors_grid() -> None`; botón + menú cableados.

- [ ] **Step 1: Añadir tests de chunk + opener**

```python
def test_motors_grid_chunk_fills_progressively(window, qtbot?): ...
def test_open_motors_grid_from_window(window, monkeypatch): ...  # QDialog.exec mockeado: se llama con window como padre; sin src → status, sin diálogo
```

(El implementador decide el mecanismo exacto: `_fill_chunk` procesa N de `_pending` y rearma el timer hasta vaciar; el test avanza manualmente sin `qtbot` si no existe en el repo — comprobar antes.)

- [ ] **Step 2: Implementar chunk + wiring**

`QTimer(self, singleShot? no: interval ~0/repetitivo)` conectado a `_fill_chunk` (N=6 por tick, para al vaciar `_pending`); arranca en `showEvent` o tras `__init__`. `MainWindow.open_motors_grid()`: sin src → `status("Open an image first")` + return; si no, `MotorsDialog(self).exec()`. `document.py`: `btn_motors = QPushButton("Motors…")` junto al stepper, `clicked → win.open_motors_grid()`, tooltip. `menus.py` View: `Motors grid… → win.open_motors_grid()`.

- [ ] **Step 3: Tests + flake8 + commit**

```bash
C:\venvs\dev\Scripts\python.exe -m pytest tests/test_motors_grid.py tests/test_ui_dialogs.py -q -p no:cacheprovider --no-cov
C:\venvs\dev\Scripts\flake8 --max-line-length=120 app/ui/motors_dialog.py app/ui/main_window.py app/ui/panels/document.py app/ui/menus.py tests/test_motors_grid.py
git add app/ui/motors_dialog.py app/ui/main_window.py app/ui/panels/document.py app/ui/menus.py tests/test_motors_grid.py
git commit -m "feat(motors): relleno progresivo + boton y menu"
```

### Task 3: Docs + puerta + push

**Files:**
- Modify: `MANUAL.md` (DITHER: rejilla Motors), `QA.md` (gate: abrir rejilla + clic aplica), `ROADMAP.md` (done-note), `CHANGELOG.md` (entrada en curso)

- [ ] **Step 1: Docs** — MANUAL una línea donde viva el stepper/combo de método; QA línea de gate; ROADMAP done-note en la subsección Siguiente; CHANGELOG entrada.

- [ ] **Step 2: Puerta completa + push**

```bash
$env:QT_QPA_PLATFORM='offscreen'; C:\venvs\dev\Scripts\python.exe -m pytest tests -m 'not slow' -n auto -q -p no:cacheprovider --no-cov
C:\venvs\dev\Scripts\python.exe tools/fuzz_presets.py --cases 120 --seed 7
C:\venvs\dev\Scripts\flake8 --max-line-length=120 $(git ls-files 'app/*.py' 'tests/*.py' 'tools/*.py' | Select-Object)
git add MANUAL.md QA.md ROADMAP.md CHANGELOG.md docs/superpowers/plans/2026-12-02-motors-grid.md docs/superpowers/specs/2026-12-02-motors-grid-design.md
git commit -m "docs(motors): rejilla de motores + puerta"
git push origin main
```

Si el gate falla por causa ajena (flake xdist): reintentar una vez antes de reportar, con el fallo exacto.
