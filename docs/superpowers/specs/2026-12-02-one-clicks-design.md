# One-clicks Social 1:1 + Bandcamp — diseño corto

## Intent
Dos botones one-click junto a `Spotify 9:16`: `Social 1:1`
(1080×1080) y `Bandcamp 1:1` (1400×1400), document-only.

## Why
El patrón Spotify está probado (botón + pin
`test_spotify_button_leaves_canvas_ready`): ratio + W/H en un clic
sin tocar la receta. Las dos medidas que faltan son las de uso
diario tras Spotify: cuadrado social (Instagram/feed 1080) y portada
Bandcamp (mínimo oficial 1400×1400, verificado en help de Bandcamp +
3 guías 2026; "bigger is better", el 3000 ya lo cubre DISTRO_3000).

## Goals
- `_apply_canvas_preset(win, w, h, ratio)` genérico en
  `panels/document.py`: el baile W/H + ratio de Spotify SIN Length
  (son stills: ni Canvas loop ni animación que resolver).
- `_apply_social_square_canvas` (1:1, 1080×1080) y
  `_apply_bandcamp_canvas` (1:1, 1400×1400); botones `Social 1:1` y
  `Bandcamp 1:1` en `sp_row2` junto al de Spotify, con tooltip que
  cite la medida + "recipe untouched".
- `_apply_spotify_canvas` NO se toca (tiene lógica Length propia y
  su pin; no refactors de código que funciona).
- Tests espejo del pin Spotify en `tests/test_ui_video.py`: clic →
  `doc_dims`, ratio `1:1`, receta intacta (method+palette) Y duración
  intacta (stills: el botón no toca Length — pineado a propósito).

## Non-goals / anti-goals
- Nuevos presets BUNDLED (la lista está pineada por tests; el botón
  document-only no necesita preset).
- Cambiar Length, FPS o modo de animación.
- Anti-goal: tocar el path Spotify (riesgo sin beneficio).

## Constraints
- Offline, sin deps; flake8 120; español; export intacto.
- Botones testeables en offscreen (`.click()` como el pin Spotify).

## Approaches
- a) Helper genérico + 2 wrappers, Spotify intacto — ELEGIDA: DRY
  donde es gratis, cero riesgo donde hay pin.
- b) Reescribir Spotify sobre el helper: unifica 3 caminos pero
  reabre un pin verde. Rechazada.
- c) Copiar-pegar el cuerpo Spotify dos veces: triplica el baile de
  señales. Rechazada.

## Design (a)
- `panels/document.py`: `_apply_canvas_preset(win, w, h, ratio)` con
  el baile blockSignals + `_on_canvas_wh_changed` + ratio con
  señales bloqueadas + `_sync_docdims` + `_schedule_refresh`
  (igual que Spotify líneas 254-277, sin `spn_duration`).
  Wrappers finos + 2 `QPushButton` en `sp_row2`.
- Tests `tests/test_ui_video.py`: `test_social_button_*`,
  `test_bandcamp_button_*` (dims, ratio, receta intacta, duración
  intacta).
- Builder decide: textos exactos de tooltip.

## Open
- Ninguna bloqueante.
