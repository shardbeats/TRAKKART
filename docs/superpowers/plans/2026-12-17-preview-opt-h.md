# Plan H — Optimización del render de preview (fases H1–H5)

Fecha: 2026-12-17. Base: `main` @ `09bae64` (v2.22.0 sin publicar).
Mediciones previas (esta máquina, `tools/bench.py`, 640px): receta barata 0.004s;
pila FX CPU 0.049s; Liquid Ink por cambio de parámetro 0.67–0.88s (presupuesto
Live 120ms); draft Ink (dye 256/vel 96/presión 12) 0.26s a igual seed.
Perfil Ink (cProfile, seed nueva, 0.727s): `_step` 0.579s acumulados;
`_resize_float` (PIL, vel→dye ×2/paso) 0.212s; sample bilineal 0.098s;
`project` njit ya solo 0.032s (F2a).

Reglas globales (heredadas de F/G): tests primero (RED→GREEN); gate por fase =
tests afectados + flake8 (120) + `reference_hashes.json` intacto; export/batch/
CLI/vídeo CPU byte-idénticos por defecto; sin deps nuevas; sin renombrar
claves de preset/schema; superficies nuevas solo preview (salvo H3, que toca
la cola compartida pero mantiene paridad ≤1 LSB y no cambia bytes CPU);
commits ES, push a `main` por fase.

## H4 — Debounce con reinicio real (primero: palanca pequeña y segura)
`schedule_refresh` (`app/ui/window_preview.py`) no reinicia el timer si está
activo: durante un arrastre los renders disparan a mitad de gesto y el
intervalo fast/slow nuevo se ignora. Quitar la guarda `isActive()`: cada
cambio re-aplica intervalo y `start()` (Qt reinicia el timer). Modo still
sigue sin armar (pin `test_still_mode_skips_auto_refresh`). Además registra
`_last_interaction_t` (monotonic) en cada llamada live: lo usa H2.
Test RED: dos schedule_refresh espaciados → el timer expira desde el último,
no desde el primero (o intervalo actualizado al segundo valor).

## H1 — Caché de etapa en ruta GPU + memo de resultado final (proxy)
La ruta CPU cachea la base pre-stack (`_STAGE_CACHE`, `_stage_key`); la GPU
(`_run_chain`) rehace canvas→drift→warp→pre→grade→dither en cada tweak de
pila. Nueva caché separada en `app/gpu.py` (NO comparte `_STAGE_CACHE`: la
base GPU difiere ≤1 LSB de la CPU y envenenaría los goldens CPU) con la misma
`_stage_key` sobre la spec compensada (`k`); solo proxy (`full=False`).
Memo de resultado final (LRU FIFO 4, clave = contenido + kwargs ordenados)
en `render_proxy_or_cpu`/`render_kwargs_or_cpu`: vueltas A/B exactas
instantáneas. `clear_preview_caches` vacía ambas vía `clear_gpu_caches()`.
Tests: con GL real, segundo render con solo-vignette distinto no rehace la
base (spy sobre `_dither_pass`); byte-paridad GPU vs sin caché; A/B memo hit.

## H3 — Cola post segmentada (GPU por tramos, CPU para el resto)
`supports_post` es todo-o-nada: un efecto CPU-locked activo (grain, jpeg,
glow…) manda toda la pila a CPU. `_spec_tail` pasa a segmentar: brand (GPU
si el primer tramo lo es y el hex parsea; CPU en caso contrario), tramos
maximales de entradas GPU-elegibles activas vía `_gpu_post_pass(only_ids=…)`,
resto con `fx_dispatch.apply_fx` en orden. Inactivas elegibles se saltan
(mirando guardas `_fx_active`); `gradient_map` >8 stops va a CPU.
`supports_post` se conserva (API). Paridad: test de pila mixta
(vignette GPU + grain CPU + border GPU) vs CPU ≤1 LSB. Export G8: las pilas
mixtas pasan de todo-CPU a segmentada — sigue siendo opt-in y ≤1 LSB.

## H2 — Peldaño draft durante la interacción (Ink incluido)
Nuevo helper puro en `render_service.py`: `draft_preview_params(kwargs,
max_side)` → lado ≤480 y, solo si `pre_ink>0`, rejillas Ink a la baja
(dye≤256, vel≤96, presión≤12; nunca sube valores del usuario).
`preview_controller.render_still`: si el render va async, es proxy (no
full_preview ni modo full) y `_last_interaction_t` es reciente (<1200ms),
pasa `draft=True` a `PreviewWorker`; su `work()` aplica el helper (también
en el fallback CPU). Al aterrizar el draft, el refine idle existente lleva
a tamaño documento a los 500ms (asentado). Sin draft si la interacción no
es reciente (renders puntuales = calidad plena directa).
`is_heavy_preset` (viewport) suma `pre_ink>0`: Ink deja de renderizar
síncrono en el hilo GUI (0.7s) y pasa a worker+draft.
Tests: helper (topes, no-ink intacto, nunca sube); worker draft usa lado/
rejillas reducidos; is_heavy_preset con ink.

## H5 — Spike njit del resize vel→dye de Ink (condicional a exactitud)
`_resize_float` vía PIL cuesta 0.212s/0.727s por bake. Spike: ¿bilinear con
mapeo PIL (`src=(dst+0.5)*scale-0.5`) reproduce PIL modo F bit a bit
(arrays aleatorios + salida `liquid_ink` byte-idéntica)? Si sí en ambos →
kernel njit `resize_bilinear` en `accelerate.py` usado solo en `_step`
(vel→dye), ganancia medida ≥8%. Si no → NO-GO documentado en BASELINE.md
(los goldens Ink son byte-idénticos por regla del proyecto) y nada se toca.

## Cierre
Actualizar `docs/perf/BASELINE.md` (sección Plan H con números), CHANGELOG
`[2.22.0]` (solo bullets perf), y el estado de este plan.

## Estado (2026-12-17): cerrado
H4 `e592c11`, H1 `00a2a1f`, H3 `eb27715`, H2 `a145e72`, H5 `844ef64` (GO,
+24.8% bake Ink completo vs PIL). Números y decisiones en
`docs/perf/BASELINE.md` (sección Plan H). Gate por fase: tests afectados +
flake8 + `reference_hashes.json` intacto, todo verde y pusheado a `main`.
