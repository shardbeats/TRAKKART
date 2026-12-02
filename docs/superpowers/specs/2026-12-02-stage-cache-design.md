# Caché de etapas del pipeline — diseño corto

## Intent
Mover un slider del final de la pila (grano, viñeta, stack) no debe
recalcular dither + color: cachear la base pre-stack y reaplicar solo
el stack.

## Why
Hoy cada tick de slider corre el pipeline entero (canvas→grade→dither→
stack). El dither ED es lo caro; los FX del final son baratos. El caso
"toco solo el final" es el más común ajustando el look.

## Goals
- Partir `render_spec` en `render_base` (canvas→…→replace_white, sin
  stack) + `apply_stack` (loop del stack), byte-identical por
  construcción (`render_spec` delega).
- Caché de bases en `render_service.render_preview_small` (solo preview;
  export intacto): clave = (contenido imagen + campos base del spec).
  Cambiar el stack/order/enabled o un param post (grain…) reutiliza;
  cambiar method/paleta/threshold recalcula.

## Non-goals / anti-goals
- Cachear en export/full-res (RAM enorme, riesgo): solo preview.
- Cambiar ni un píxel: el split es mecánico, con pines byte-identical.
- Anti-goal: claves frágiles que devuelvan base stale (falso hit pinta
  mal aunque export siga bien).

## Constraints
- Offline, sin deps; lock + cota (2 entradas); base compartida
  read-only (el stack no muta la base: devuelve imágenes nuevas).
- `BASE_FIELDS` explícita: todo campo que lea `render_base` va en la
  clave; si el futuro añade un campo a la base sin añadirlo a la clave,
  el test de bust lo caza.
- flake8 `--max-line-length=120`; español; `git add` explícito.

## Approaches
- a) Split + caché solo-preview — ELEGIDA: riesgo cero en export,
  win directo en el tick.
- b) Caché también en export: ahorra en batch con mismo preset, pero
  retiene imágenes full-res y toca el path crítico. Rechazada.
- c) Status quo (re-render entero): el costo se queda. Rechazada.

## Design (a)
- `pipeline.py`: `render_base(img, spec)`, `apply_stack(base, spec)`,
  `BASE_FIELDS` (tupla de nombres de campo); `render_spec` = ambas.
- `render_service.py`: `_STAGE_CACHE` (dict, lock, max 2) +
  `_stage_key(img, max_side, spec)` = (downscale-content-key,
  tuple de valores base); `render_preview_small` mira la caché,
  en miss renderiza la base y la guarda, siempre aplica el stack.
- `clear_stage_cache()` para tests.
- Builder decide: nombre exacto del contador/hook de test si hace
  falta (propuesto: contar `apply_method` con monkeypatch, sin hooks
  en producción).

## Open
- Ninguna bloqueante: la lista `BASE_FIELDS` la fija el builder
  leyendo `render_base`.
