# Plan: transporte de clip sobre el canvas (Impeccable layout/distill)

Estado: implementado (2026-12-22). Gate verde: `scripts/gate.py`
sobre los ficheros tocados (window/ui_basics/ux/ui_video-subset/
motion_section + flake8), subset clip en test_clip/test_ui_video y
a11y/bughunt `-k clip|a11y`. Modo Operate: consistencia y proximidad espacial.

## Problema verificado

- Stills animados: transporte sobre el canvas (`_video_bar` en
  `app/ui/window_assembly.py`: play + slider + contador), visible solo
  con motion ON (`video_controller.toggle`).
- Clip: transporte solo en el panel (`panels/animate.py`:
  `btn_clip_play` + `sld_clip`), contador `lbl_clip_pos` enterrado en
  la fila de trim. Mismo gesto (scrub/play), dos sitios según fuente.

## Decisión (mover instancias, no duplicar)

1. Reparentar `win.btn_clip_play`, `win.sld_clip`, `win.lbl_clip_pos`
   (widgets existentes, handlers y seams intactos) a una barra
   `_clip_bar_widget` sobre el canvas, en el mismo slot/`res_col` que
   `_video_bar_widget`. Contador a la derecha, espejo del still:
   `setMinimumWidth(52)`, `AlignRight|AlignVCenter`.
2. `animate.py::build_clip_section` crea los widgets pero ya no los
   añade a `trim_row` ni a una fila `play_row` del panel.
   `window_assembly.setup_previews` (corre después de
   `setup_control_panel`) los recoge en `_clip_bar` y los añade sobre
   el canvas, ocultos por defecto.
3. Visibilidad espejo de stills, única fuente de verdad:
   `clip_state.sync_clip_bar(win)` → visible iff fuente motion ==
   "clip" Y hay clip (`has_clip`). Se llama desde
   `set_motion_source` (ambas ramas) y desde `clip_recipe.sync_ui`
   (open/close). Al mostrar la barra de clip se oculta la de still y
   viceversa — nunca las dos a la vez.
4. El panel de clip conserva solo edición: Open/Close, info, trim
   absoluto con timecodes `In ← / Out ←`, film strip.
   `lbl_clip_pos` sale de `trim_row` (la fila gana aire).

## Fuera de alcance (anotado, no en esta tarea)

- Ocultar/deshabilitar «Start at (s)» según ruta (ya se deshabilita
  sin sesión en `sync_ui`; el legacy queda fuera).
- `lbl_clip_crop` como tooltip de `lbl_clip_info`.
- Tocar handlers, playback, export, presets o hashes de referencia.

## Tareas TDD

1. RED: test en `tests/test_motion_section.py` —
   `test_clip_transport_on_canvas`: los tres widgets viven bajo
   `_clip_bar_widget`, no bajo `_motion_clip_box`; la barra arranca
   oculta sin clip; `set_motion_source(win, "clip")` sin clip la
   mantiene oculta; con clip (vía fixture/`open_path` mínimo) aparece
   y oculta `_video_bar_widget`; volver a "still" la oculta.
2. GREEN: cambios en `panels/animate.py`, `window_assembly.py`,
   `clip_state.py` (+ llamada en `clip_recipe.sync_ui`).
3. Gate: subset `test_motion_section.py` + `test_clip.py -k` clip +
   `test_ui_video.py -k` clip + `test_ui_a11y.py` si aplica;
   flake8 `app tests --max-line-length=120`; hashes intactos.

## Riesgos

- Widgets creados sin padre visible hasta `setup_previews`: si algún
  test construye solo el panel, quedan huérfanos pero referenciados
  por `win.*` (mismo patrón que otros widgets cross-panel).
- `sync_motion_source` con stub windows en tests: todo acceso a la
  barra va en try/except (patrón del módulo).
