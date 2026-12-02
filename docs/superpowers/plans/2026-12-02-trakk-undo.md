# .trakk + undo receta Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`).

**Goal:** Proyecto guardable `.trakk` (ZIP autocontenido) + undo ligero de sliders.

**Architecture:** `app/trakk.py` (ZIP save/load puros, sin UI), `app/recipe_undo.py` (pila de dicts), `apply_preset_obj` (preset→UI), hook en `refresh()` con coalescencia 2s, menús File/Edit + 2 atajos.

**Tech Stack:** Python, zipfile/json/Pillow, PySide6, pytest offscreen, flake8.

**Spec:** `docs/superpowers/specs/2026-12-02-trakk-undo-design.md`

## Global Constraints

- Offline, sin deps nuevas; nada a `requirements.txt`.
- Commits en español; flake8 `--max-line-length=120` limpio antes de cada commit.
- Export intacto; `refresh()` nunca eleva por undo/trakk (try/except).
- `git add` explícito; no `.superpowers/`.

## Review Focus

- ZIP corrupto o JSON roto da error legible, nunca traceback al usuario — test con bytes inválidos.
- Morph/clip con paths muertos se saltan con aviso y el resto carga — test con paths inexistentes.
- Un drag largo de slider = un paso de undo (coalescencia), no N — test con tiempos simulados.
- Undo de receta no toca el undo de imagen ni viceversa — test de independencia.
- Reset/new-project limpia las pilas — test o pin UI.

---

### Task 1: `recipe_undo.py` + `trakk.py` + tests puros (sin UI)

**Files:**
- Create: `app/recipe_undo.py`, `app/trakk.py`
- Test: `tests/test_trakk.py`

**Interfaces:**
- Consumes: `Preset.to_dict/from_dict` (solo en tests/UI, no en estos módulos: trabajan con dicts).
- Produces: `RecipeUndo`, `save_project`, `load_project`, `FORMAT_VERSION`.

- [ ] **Step 1: Write the failing tests**

```python
def test_recipe_undo_push_undo_redo(tmp_path): ...
def test_recipe_undo_ignores_duplicates(): ...
def test_trakk_roundtrip(tmp_path):
    # imagen 32x24 + Preset(...).to_dict() + envelopes + morph + clip-ref -> zip -> load igual
def test_trakk_missing_media_warns_not_fails(tmp_path):
    # morph png ausente / clip path muerto -> carga con warnings, resto intacto
def test_trakk_corrupt_raises(tmp_path): ...
```

(El implementador escribe las aserciones exactas; valores: `method="floyd"`, `grain` 0/30.)

- [ ] **Step 2: Run tests to verify they fail**

Run: `C:\venvs\dev\Scripts\python.exe -m pytest tests/test_trakk.py -q -p no:cacheprovider --no-cov`
Expected: FAIL (módulos no existen).

- [ ] **Step 3: Implement `app/recipe_undo.py`**

`RecipeUndo(limit=50)`: `_undo: list[(dict, str)]`, `_redo`; `push(state, name="")` deepcopy, ignora si igual al top; `undo(current, name)` / `redo` devuelven `(dict, name)` o None; `clear`, `can_undo/can_redo`.

- [ ] **Step 4: Implement `app/trakk.py`**

`save_project(path, *, src, preset_dict, preset_name="", src_name="", envelopes=None, morph=None, clip_ref=None)`: ZIP con `project.json` + `source.png` + `morph_{i}.png`. `morph`: lista de dicts `{img, name, fx, fy, zoom, repeat}`. `load_project(path)`: valida `format==1`, devuelve dict con `src`, `preset_dict`, `preset_name`, `src_name`, `envelopes`, `morph` (solo los png presentes, con `warnings: [...]`), `clip_ref`, `app_version`. Errores: `FileNotFoundError` si no existe, `ValueError` si ZIP/JSON/formato mal.

- [ ] **Step 5: Tests + flake8 + commit**

Run tests PASS; flake8 0.

```bash
git add app/recipe_undo.py app/trakk.py tests/test_trakk.py
git commit -m "feat(trakk): undo de receta + formato .trakk (nucleo sin UI)"
```

### Task 2: UI — apply_preset_obj + hook undo + diálogos + menús + docs + puerta

**Files:**
- Modify: `app/ui/params_controller.py` (`apply_preset_obj`), `app/ui/main_window.py` (hook + métodos), `app/ui/project_flow.py` (diálogos), `app/ui/menus.py`, `app/shortcuts.py`, `MANUAL.md`, `QA.md`, `ROADMAP.md`, `CHANGELOG.md`

**Interfaces:**
- Consumes: Task 1.

- [ ] **Step 1: `apply_preset_obj(win, preset, name=None)`**

Extraer el cuerpo de `apply_preset` a `apply_preset_obj(win, p, name=None)` (combo: `setCurrentText` con señales bloqueadas solo si el nombre existe en la lista). `apply_preset(win, name)` = load + delega. `MainWindow._apply_preset_obj`.

- [ ] **Step 2: Hook en `refresh()` + `undo_recipe`/`redo_recipe`**

`MainWindow.__init__`: `self._recipe_undo = RecipeUndo()`, `self._last_recipe = None`, `self._last_recipe_t = 0.0`. Al inicio de `refresh()`: `_note_recipe()` (try/except): `cur = current_params().to_dict()`, `name = cmb_preset.currentText()`; si `cur == last` → nada; si `now - t < 2.0` → actualizar `last` sin push (coalesce); si no → `push(last or cur...)`. Ojo: el primer cambio tras idle debe pushear el estado PRE-cambio (`last`), no `cur`. Si `last is None` → `last = cur` sin push. `undo_recipe()`: `top = undo(current_params().to_dict(), name)` → `apply_preset_obj` + `refresh()` + status; `redo_recipe()` igual. Sin imagen (`src is None`): aplicar igual (receta válida), pero `_note_recipe` no pushea sin imagen.

- [ ] **Step 3: Diálogos `.trakk` en `project_flow.py` + menús + atajos**

`save_project_dialog(win)` (QFileDialog `*.trakk`, reúne src/preset/envelopes/morph/clip-ref, status con nombre), `open_project_dialog(win)` (carga, aplica preset+src+envelopes+morph existentes/clip si el path existe, limpia undo de receta e imagen, `refresh()`, avisos de faltantes en el status). `new_project`/`reset_settings_keep_image`: limpiar `_recipe_undo` + `last`. Menús: File "Save project (.trakk)..."/"Open project (.trakk)...", Edit "Undo recipe change"/"Redo recipe change". `shortcuts.py`: `("file_project_save", ...)`, `("file_project_open", ...)`, `("edit_recipe_undo", ..., "Ctrl+Shift+Z")`, `("edit_recipe_redo", ..., "Ctrl+Shift+Y")`.

- [ ] **Step 4: Docs + puerta + commit + push**

MANUAL (sección proyecto), QA (gate `.trakk` + undo receta), ROADMAP, CHANGELOG `[2.20.0]`. Puerta completa + push.
