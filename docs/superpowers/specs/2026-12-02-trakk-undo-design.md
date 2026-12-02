# Proyecto `.trakk` + undo ligero de receta — diseño corto

## Intent
Retomar el trabajo: un archivo `.trakk` guarda imagen + receta +
envelopes + chain + clip-ref; y los sliders tienen undo (pila de
parámetros, no de imágenes).

## Why
Hoy solo hay presets + sesión (path+preset): envelopes, morph-chain y
clip mueren con la app, y los ajustes live sin guardar se pierden. El
undo solo cubre ops de imagen (rotar/voltear).

## Goals
- `.trakk` v1 (ZIP offline): `project.json` (preset dict completo vía
  `to_dict`/`from_dict`, envelopes, morph-meta, clip-ref {path,start,
  end}, src_name) + `source.png` (src actual) + `morph_*.png`.
  Nada de frames de clip (se re-decodifica si el path existe; si no,
  aviso honesto y se sigue sin clip).
- Load honesto: morph/clip faltantes se saltan con aviso, nunca error
  fatal; `ValueError` solo ante ZIP corrupto o JSON inválido.
- Undo ligero: `RecipeUndo` (pila de dicts de receta, tope 50, `push`
  ignora duplicados, `undo(current)`/`redo`). La ventana lo alimenta
  desde `refresh()` con coalescencia temporal (2s): un drag = un paso
  de undo (al estado pre-drag); cambios discretos = un paso cada uno.
- Atajos: `Ctrl+Shift+Z` undo receta, `Ctrl+Shift+Y` redo (libres hoy;
  `Ctrl+Z`/`Ctrl+Y` siguen siendo imagen). Entradas en menú Edit.
- `apply_preset_obj(win, preset, name)`: `apply_preset` actual
  delegado (carga por nombre + aplica objeto); undo/.trakk aplican el
  objeto + combo si el nombre existe (sin inventar items).

## Non-goals / anti-goals
- Snapshots de imagen en el undo (RAM): solo dicts (~KB).
- Guardar historial de imagen, timers de preview, viewport, prefs.
- Migraciones de formato futuro: v1 con `format: 1` y error claro.
- Anti-goal: el undo de receta pelearse con el de imagen (atajos y
  menús separados, estados separados).

## Constraints
- Offline, sin deps (zipfile+json+Pillow ya están); flake8 120;
  español; `git add` explícito; export intacto.
- `refresh()` nunca eleva por el undo (try/except); sin imagen no hay
  nota (la receta sin documento no se versiona).
- Reset/new-project limpian las pilas (no resucita receta vieja).

## Approaches
- a) ZIP autocontenido + pila de dicts con coalescencia en
  `refresh()` — ELEGIDA: portable, barato, un solo hook cubre todos
  los controles (todos terminan en `refresh()`).
- b) `.trakk` por referencia (solo paths): se rompe al mover
  archivos. Rechazada.
- c) Undo por control (push en cada sliderPressed): N hooks, se olvida
  alguno. Rechazada.

## Design (a)
- `app/recipe_undo.py`: `RecipeUndo(limit=50)`, `push(state: dict,
  name: str)`, `undo(current) -> (dict, name) | None`,
  `redo(current)`, `clear`, `can_undo/can_redo`. Deepcopy interno.
- `app/trakk.py`: `FORMAT_VERSION=1`, `save_project(path, ...)` /
  `load_project(path) -> dict`, errores honestos.
- `params_controller.apply_preset_obj(win, preset, name=None)` +
  `MainWindow._apply_preset_obj`; `apply_preset` delega.
- `MainWindow`: `self._recipe_undo`, `self._last_recipe/_t`;
  `_note_recipe()` al inicio de `refresh()`; `undo_recipe()`,
  `redo_recipe()`; `save_project_dialog()` / `open_project_dialog()`
  en `project_flow.py`; menú File (Save/Open project) + Edit
  (Undo/Redo recipe); atajos nuevos en `shortcuts.py`.
- Builder decide: textos exactos de status/aviso.

## Open
- Ninguna bloqueante.
