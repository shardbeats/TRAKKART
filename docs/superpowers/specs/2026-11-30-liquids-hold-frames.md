# Delta de diseño: Hold estilo MORPH para LIQUID (v2.17.1)

Fecha: 2026-11-30. Rama: `feat/liquids`. Estado: aprobado por el dueño
(2026-11-30) — implementarlo.

## Por qué cambia el diseño v2.17

El Hold dwell (`liquid_frac` con `hold`: frenar en las juntas) no puede
dar pausa total: la velocidad en la junta escala por `(1−d)` con `d<1`
obligado (si `d≥1` la fase retrocede). Más dwell solo deforma el ciclo,
nunca lo clava en cero. Pausa total = velocidad cero en un tramo =
frames duplicados = lo que hace MORPH. Coherencia manda.

## Cambio

- Muere el dwell: `liquid_frac(progress, flow, speed)` pierde `hold`.
  Flow/Speed quedan como están (junta intacta, defaults legacy).
- Nace el hold-frame: en `gif_frames` (camino still→animación: preview +
  GIF + MP4 de still), `h = min(round(clamp(hold,0,3) × fps),
  MAX_TOTAL_FRAMES − n)` copias del frame de junta (`out[0]`,
  progreso 0) al final del loop, antes de ping-pong — espejo del `he`
  de `plan_dissolve` para 1 forma. `fps` = parámetro o `gif_fps`
  (como dissolve/morph); transiciones siempre ganan (como `plan_dissolve`).
- Stills, batch y camino clip-de-video (`iter_dither_clip`): intactos.
  Sin fps no hay segundos→frames; el hold de un clip lineal (congelar
  el último frame, seeds rotando por índice) es otra tarea si se pide.
- Length: en este camino ya es derivado (`total = n/fps`), régimen
  Hold-manda como MORPH — no se toca nada sagrado. UI/BINDINGS intactos
  (el slider 0–3 s ya existe; solo cambia el tooltip y MANUAL/QA).

## Tests

- hold 0 = byte-idéntico legacy (puerta contra regresión);
  copias clavadas al frame de junta; loop cierra; tope por cap;
  escenario Gherkin de hold-frames.
