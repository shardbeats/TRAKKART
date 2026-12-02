# Rejilla de miniaturas por motor — diseño corto

## Intent
Elegir motor de un vistazo: un diálogo muestra la imagen actual
renderizada con los 38 métodos; un clic aplica el motor a la receta.

## Why
Con 38 métodos el ◀ ▶ + combo es el cuello de elección: obliga a
probar de uno en uno sin memoria visual. La pieza S (stage-cache) +
`render_preview_small` hacen 38 previews pequeñas baratas por primera
vez; antes habría sido prohibitivo.

## Goals
- `MotorsDialog` (modal, patrón `CropEditorDialog`): `QScrollArea`
  única + `QGridLayout` con 38 celdas (thumb + nombre); la celda del
  método actual resaltada.
- Cada celda = `render_preview_small(src, preset_con_method, 160)`
  con el resto de la receta intacto (paleta, threshold, pixel_size,
  FX): la comparación es honesta ("MI imagen en cada motor").
- Clic en celda = fija el método (mismo efecto que el combo +
  `_schedule_refresh` + status `Method: x`) SIN cerrar (permite
  comparar clicando varias); `Close`/Esc cierra.
- Relleno progresivo por chunks (`QTimer`, ~6 celdas/tick,
  placeholder hasta rellenar): el diálogo abre al instante y nunca
  bloquea; `fill_all()` síncrono existe para tests.
- Entradas: botón `Motors…` junto al stepper ◀ ▶ en el panel
  Document + menú View → `Motors grid…`. Sin atajo nuevo (no
  masificar).
- a11y: cada celda es `QPushButton` con `accessibleName` = método
  (tab navegable, Enter aplica); Esc cierra.

## Non-goals / anti-goals
- Ordenar/filtrar/buscar motores; paletas por celda; modos de vídeo.
- Hilo worker para el render (el ciclo de vida QThread ya mordió en
  `closeEvent`; chunks con timer bastan y no pueden crashear).
- Anti-goal: bloquear la UI al abrir (38 renders de golpe van
  troceados); anti-goal: cambiar la receta salvo el método.

## Constraints
- Offline, sin deps; flake8 120; español; export intacto.
- Una sola `QScrollArea` (regla de layout); diálogos testeables en
  offscreen (patrón `test_ui_dialogs.py`).
- Solo cambia `method` del preset; undo de receta lo cubre gratis
  (hook en `refresh()` con coalescencia).

## Approaches
- a) Diálogo modal + `render_preview_small` + chunks QTimer — ELEGIDA:
  patrones existentes en cada pieza, cero hilos, testeable.
- b) Panel empotrado en vez de diálogo: roba espacio del acordeón y
  complica el layout single-scroll. Rechazada.
- c) Render en QThread con señales: el `closeEvent` ya documenta el
  riesgo de hilos vivos; para ~2s de trabajo troceable no compensa.
  Rechazada.

## Design (a)
- Nuevo `app/ui/motors_dialog.py`: `MotorsDialog(QDialog)` con
  `__init__(win)` (lee `win.src` + `win.current_params()`),
  `_cells: dict[str, QPushButton]`, `_pending: list[str]`,
  `_fill_chunk()` (slot del `QTimer`), `fill_all()` (bucle síncrono
  para tests), `_apply(method)` (combo + schedule + status + resaltado).
  Sin src → no abre (status honesto, como Save project).
- `main_window.py::open_motors_grid()` (abre el diálogo, modal);
  `panels/document.py`: `btn_motors` junto al stepper; `menus.py`:
  View → `Motors grid…`.
- Tests `tests/test_motors_grid.py`: 38 celdas; `fill_all` rellena
  todas (PIL, tamaño esperado); clic en celda cambia
  `cmb_method` + marca undo de receta; sin src no abre.
- Builder decide: columnas exactas, `max_side` 160 (o el que mida
  mejor), textos de botón/menú/status.

## Open
- Ninguna bloqueante.
