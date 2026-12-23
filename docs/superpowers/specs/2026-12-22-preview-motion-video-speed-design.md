# Diseño — Velocidad de render, preview/Motion y procesamiento de vídeo

Fecha: 2026-12-22. Estado: aprobado (2026-12-22, ejecución nativa).
Decisiones del dueño (2026-12-22): **sin Rust** (Python + numpy/numba/
Pillow/FFmpeg); preferencia por velocidad real de render, preview del canvas
y Motion con stills; los exports por defecto y `tests/reference_hashes.json`
deben quedar byte-idénticos. Medición real antes que optimización especulativa.

## Problema

En el uso real con `SPOTIFY_916` (9:16) y `DISTRO_3000` (1:1 3000px), cambiar
cualquier efecto con **Motion** activado se vuelve muy lento. La causa no es
un solo kernel: con Motion encendido, `window_preview.refresh()` entra por
`_start_video_async()` (`app/ui/window_preview.py:133-135`) en vez del preview
fijo. Para modos no-partícula, cada frame ejecuta el pipeline completo
(`render_base` + `apply_stack`, `app/anim/frames.py:632-639`), multiplicando el
coste por número de frames y resolución de preview. Además:

- `gif_anim_size()` devuelve el tamaño del documento (`app/ui/params_build.py:246-248`),
  así que `Full (doc)` en Motion de 1:1 intenta renderizar a 3000px.
- `_needs_draft()` solo pide borrador si `frames > 6 AND size > 360`
  (`app/ui/video_controller.py:26-31`): 6f a 3000px no tiene borrador.
- Si un `VideoWorker` está en vuelo, `start_async()` retorna sin encolar el
  último cambio (`app/ui/video_controller.py:416-421`); no hay cancelación
  cooperativa ni coalescencia explícita del último pedido.
- El preview pesado está dominado por Liquid Ink; el stack FX por
  `apply_vignette` y `apply_grain`, que recalculan grids/temporales por frame.
- El filmstrip de clips abre un proceso FFmpeg por miniatura
  (`app/clip_session.py:227-238`, `app/ui/clip_strip.py:65`).

### Medición base (2026-12-22)

Entorno: Windows 11, Ryzen 16 hilos, RTX 3060, `C:\venvs\dev` (Python 3.14.8,
numba 0.68.1, numpy 2.4.6, Pillow 13.0.0). Presets reales del perfil;
fuente `ComfyUI_01214.png` 1024² y su versión 3000². Cachés de preview
vaciadas; numba precompilado; valores orientativos de una pasada.

Preview fijo (fuente 3000²), variante “pesada” =
`pre_ink=0.10 + grain=20 + vignette=35`:

| Caso | Tiempo |
|---|---:|
| Preview normal 640px | 0.046 s |
| Preview pesado 480px | 0.447 s |
| Preview pesado 640px | 0.640 s |
| Preview pesado 1080px | 0.796 s |
| Preview pesado 1600px | 1.031 s |
| Still completo 3000², pesado | 2.103 s |

Atribución a 640px: normal 0.047 s, solo FX 0.062 s, solo Liquid Ink
0.316 s, ambos 0.353 s. Perfil del still 3000² pesado (2.404 s): Liquid Ink
1.349 s (`_bake` 0.618 s, 60 `_step` 0.553 s, resizes PIL/RGB ~0.61 s);
stack FX 0.919 s (`apply_vignette` 0.599 s, `apply_grain` 0.290 s).

Motion (la anomalía principal):

| Caso | Tiempo |
|---|---:|
| `SPOTIFY_916` preset dissolve 64 trans (154 frames) @360px | 0.087–0.111 s |
| `SPOTIFY_916` dissolve @1024–1200px | 0.26–0.34 s |
| `SPOTIFY_916` forzado mix/both 64f pesado @360px | 8.0–12.1 s |
| `SPOTIFY_916` forzado mix/both 64f pesado @1024px | 30.8–38.4 s |
| `SPOTIFY_916` forzado mix 150f pesado @360px | 24.8–29.0 s |
| `DISTRO_3000` preset both 6f pesado @1080px (src3000) | 3.48 s |
| `DISTRO_3000` preset both 6f pesado @3000px Full doc (src3000) | 12.11 s |
| `DISTRO_3000` preset both 6f sin efectos @3000px (src3000) | 2.40 s |
| `DISTRO_3000` both 40f pesado @360/720/1080/1200px (src3000) | 7.37 / 19.47 / 26.04 / 27.62 s |
| Draft candidato 4f @320px + topes Ink (`dye≤256/vel≤96/pressure≤12`), pesado | 0.404 s (`DISTRO_3000`), 0.182 s (`SPOTIFY_916` mix) |

Vídeo (154f @360px): GIF 0.099 s; MP4 libx264 0.281 s; MP4 con probe HW
0.665 s. Filmstrip de 10 thumbs sobre proxy 15.5 s: **1.745 s** con
`session_frames_at` (10 FFmpeg) frente a **0.173 s** leyendo una ventana de
10 frames en un solo FFmpeg (~10×).

## Objetivos

1. Con Motion activo, cambiar un efecto/parámetro deja de disparar un render
   completo de animación bloqueante: draft interactivo rápido, último pedido
   coalescido, refinado solo en reposo, cancelación cooperativa de renders
   obsoletos.
2. El preview de still/Motion no malgasta CPU renderizando a tamaño documento
   cuando el canvas visible no lo necesita; mantener Full/export explícitos.
3. Reducir el coste real de los hot spots medidos (Liquid Ink, vignette/grain,
   resizes) sin cambiar ningún byte por defecto.
4. Mejorar el procesamiento de vídeo: filmstrip en lote/pocos FFmpeg, lector
   persistente para clips largos y evaluación medida de render de frames en
   paralelo.
5. Dejar banco reproducible en `tools/bench/` y cifras en `docs/perf/BASELINE.md`
   para no depender de mediciones temporales.

## No-objetivos / anti-objetivos

- No Rust, no reescritura nativa, no nuevas dependencias pip.
- No cambiar el pipeline de export por defecto ni `tests/reference_hashes.json`;
  no tocar claves de preset ni esquemas. El draft es solo preview y va
  etiquetado como `draft`.
- No convertir GPU en requisito ni mover exports a GPU por defecto.
- No “arreglar” la lentitud bajando calidad del export, recortando frames del
  export o cambiando el look de presets.
- No rediseñar la UI ni reescribir el motor de partículas.

## Enfoques

- **A. Interacción primero + micro-optimizaciones medidas + vídeo por lotes
  (elegido).** Mantiene la arquitectura actual: scheduler de draft/coalescencia
  para Motion, refinado en reposo, caché de prefijos de stack en preview,
  optimización byte-idéntica de los hot spots perfilados y lectura de vídeo en
  lote/persistente. Riesgo bajo, entregable por fases, encaja con la regla de
  hashes intactos. Es el que mejor relación impacto/riesgo da con los datos
  medidos.
- **B. Reescribir/mover más etapas a GPU o kernels nativos.** Potencial de
  ganancia alta, pero los spikes previos ya midieron NO-GO en varias etapas
  (glow, Jacobi GPU, presentación), exige paridad ≤1 LSB y trabajo de doble
  implementación; no es el primer movimiento.
- **C. Limitar por defecto frames/resolución de Motion o quitar Full(doc).**
  Barato, pero empeora la feature y no ataca la causa (re-render completo en
  cada interacción); se usa solo como *draft temporal*, no como cambio de
  comportamiento por defecto. Descartado como solución única.

## Diseño

### Fase 0 — Banco reproducible y baseline

- Extender `tools/bench/bench.py` (o añadir un modo `--interaction`) con casos
  representativos sin depender de presets del perfil: still normal/pesado,
  Motion `dissolve` y `both` (6f/40f), preview 360/640/1080/1600, filmstrip
  sobre proxy y encode GIF/MP4. Salida JSON y tabla para `BASELINE.md`.
- Mantener `tests/test_perf_budgets.py` con presupuestos holgados de CI;
  las cifras finas son de `tools/bench`, no gates de máquina.

### Fase 1 — Preview/Motion interactivo (mayor ROI)

En `app/ui/video_controller.py` + `app/ui/preview_worker.py` + `app/anim/`:

1. **Draft siempre que el spec supere el tier de borrador:** contrato de
   borrador de interacción: **≤4 frames a ≤320px** y, si `pre_ink > 0`, los
   topes de rejilla de `draft_preview_params` (`ink_dye_side ≤ 256`,
   `ink_vel_side ≤ 96`, `ink_pressure ≤ 12`). `needs_draft` pasa a ser
   `frames > 4 OR size > 320` (cubre 6f a 3000px). Medido con el candidato:
   0.404 s (`DISTRO_3000` pesado) y 0.182 s (`SPOTIFY_916` mix pesado) en la
   máquina de referencia. El draft se pinta etiquetado `draft`; export no
   pasa por este camino. Si un caso pesado futuro supera 0.6 s, se permite
   bajar el draft a 2f/240px y se anota en `BASELINE.md`; el objetivo de
   aceptación es <0.6 s en referencia (orientativo, no gate de CI).
2. **Refinado en reposo, no inmediato:** tras pintar el draft no se lanza el
   render completo mientras el usuario siga interactuando. Un temporizador de
   reposo (reutilizar patrón `REFINE_IDLE_MS = 500` de still) lanza el render
   del proxy elegido; cualquier cambio nuevo lo invalida.
3. **Cancelación cooperativa + coalescencia (máquina de estados):**
   - Cada `VideoWorker` recibe un `cancel`/token. Un cambio nuevo **cancela
     inmediatamente** el worker en vuelo (marca cancel + bump de token) y
     guarda el último pedido como pendiente; los iteradores de frames
     (`iter_plain_frames` y el camino `gif_frames` que lo usa) comprueban
     cancelación entre frames y abortan sin pintar. Un resultado obsoleto se
     descarta siempre; al terminar el worker actual se arranca el último
     pedido pendiente (nunca se pierde el cambio más reciente).
   - **Invalidación por cambio de modo/contexto:** apagar Motion, cambiar a
     clip/fuente/proyecto, cerrar imagen o arrancar export/batch/watch
     cancela el worker de Motion, incrementa el token, limpia el pedido
     pendiente y descarta cualquier resultado tardío. Esto corrige también el
     caso actual en que apagar Motion no bumpa `_video_token` y un worker
     viejo podría pintar sobre el preview fijo.
   - No se destruye ningún QThread en vuelo (`retire`); las pruebas usan
     workers/fakes sin esperas largas.
4. **Preview de Motion acotado en interacción:** aunque el combo esté en
   `Full (doc)`/`HD 1080p`, el tier de interacción nunca renderiza a tamaño
   documento; el refinado en reposo respeta la selección del usuario. Se
   mantiene el estado `draft` visible hasta que llegue el refinado.
5. **Preview de still sin refinado a documento por defecto:** el proxy normal
   ya renderiza a la resolución visible (`preview_max_side(win)`, 640–1600,
   con `compensate_preview_params`), así que en el flujo Live normal se
   elimina el `start_refine()` que re-renderizaba a tamaño documento al
   quedar inactivo. `Full` viewport y `100%`/`_full_preview` conservan su
   render full/doc actual (`render_full_or_cpu` + `fit_preview_target`).
   F5 en Live/Still refresca el proxy visible (no doc); F5 en Full mantiene
   full-res. El estado/etiqueta de status distingue proxy visible vs
   full/doc. Actualizar los tests de UI que fijen el contrato anterior de
   `start_refine`.

Criterios de aceptación de fase: cambiar un efecto con Motion activado en
`DISTRO_3000` pesado pinta draft en <0.6 s en la máquina de referencia (medido
0.404 s con el candidato); un drag continuo no dispara renders de documento;
el último cambio siempre se refleja; exports y hashes quedan idénticos.

### Fase 2 — Hot loops byte-idénticos (render/preview)

Solo cambios que pasen paridad byte a byte en los tests existentes y se midan:

1. **Caché de prefijos del stack FX (compartida por previews, nunca
   exports):** helper de caché LRU acotada en `render_service` (misma
   invalidación que `clear_preview_caches()`); reutiliza el resultado
   intermedio de prefijos activos del stack cuando solo cambian efectos
   posteriores/parámetros no usados por el prefijo; clave por contenido de
   base + entradas activas del prefijo; imágenes tratadas como inmutables.
   Lo usan el preview fijo (`render_preview_small`) **y** el de Motion: el
   render de frames acepta un parámetro opcional `fx_cache=None` (o helper
   equivalente) que `VideoWorker` pasa solo en preview; export/batch/CLI
   llaman con `None` y conservan el camino actual byte-idéntico.
2. **`apply_vignette`:** cachear el grid/máscara radial normalizado por
   `(h, w, strength)` (LRU acotada por RAM) para eliminar `np.mgrid` y cálculos
   repetidos por frame; mantener exactamente la aritmética float32 actual.
3. **`apply_grain` / `_sheen` / scanlines:** perfilado ya muestra coste por
   arrays temporales y `astype`; reducir temporales sin cambiar el orden ni el
   RNG (`default_rng(seed)` debe producir los mismos bytes).
4. **Liquid Ink:** atacar los hot spots perfilados (`_resize_float`/
   `_resize_rgb` con 3 canales Lanczos, pasos `_step`, copias `np.array`),
   preservando la paridad del solver y de la caché de continuación. Cualquier
   kernel numba nuevo debe ser bit-idéntico al fallback numpy (patrón
   `accelerate.py` + `tests/test_numba_parity.py`).
5. Si un candidato no da ganancia medida o rompe paridad, se descarta y se
   anota en `docs/perf/BASELINE.md`.

Criterio de aceptación: mejoras medibles en los casos de Fase 0 (objetivo
orientativo ≥15–20% en still/preview pesado 3000px) con `reference_hashes.json`
intacto y presupuestos de `test_perf_budgets.py` verdes.

### Fase 3 — Procesamiento de vídeo

1. **Filmstrip en lote:** `session_frames_at` deja de lanzar un FFmpeg por
   índice; agrupa índices en rangos acotados (p. ej. ventanas ≤120 frames o
   una pasada FFmpeg con selección) y devuelve los mismos píxeles que hoy.
   `clip_strip.build_strip` la usa (si conviene, construcción async con el
   patrón token/worker existente). Objetivo: 10 thumbs del proxy de referencia
   de 1.745 s a ≤0.6 s.
2. **Lector persistente para export largo:** nuevo iterador de frames MP4 en
   `clip_read`/`clip_session` que mantiene un solo reader de imageio-ffmpeg
   sobre un rango continuo (en vez de abrir FFmpeg cada 120 frames en
   `iter_source_frames`), con memoria O(1) y los mismos píxeles/orden. Los
   imports cortos y demás lectores legacy no cambian salvo reutilización
   interna.
3. **Render de frames en paralelo (medido, opcional):** probar un pipeline
   acotado y ordenado para `iter_dither_clip`/`iter_dither_source` (2–4
   workers como máximo, cola de futuros limitada) que preserve semillas,
   orden y los mismos bytes; si no es thread-safe o no compensa, dejarlo
   serial y documentarlo. El encoder ya es rápido: no se toca el default
   libx264; `hw_encode` sigue opt-in.

Criterio de aceptación: paridad de píxeles/frames con los caminos actuales,
MP4/GIF por defecto byte-idénticos, y mediciones antes/después en
`docs/perf/BASELINE.md`.

## Restricciones y riesgos

- Offline, Python ≥3.11 / dev 3.14, sin pip deps nuevas; `flake8` 120 y
  cobertura ≥80 (`docs/QA.md`).
- `tests/reference_hashes.json` byte-idéntico por defecto; cualquier cambio
  accidental de bytes se revierte, no se bendice.
- Hilos Qt: nunca destruir un QThread en vuelo; usar `retire`; los tokens
  deben impedir que resultados viejos pinten; probar cancelación/coalescencia
  con workers falsos sin esperas largas.
- Cachés de preview: límites de RAM (evitar máscaras 3000² ilimitadas) y
  limpieza con `clear_preview_caches()`; nunca compartir objetos mutables con
  exports.
- El draft cambia píxeles solo de forma transitoria y etiquetada; tests
  deben verificar que export/batch/CLI no lo usan y que `Full`/F5 conservan
  el render a documento.
- Los números de rendimiento varían por máquina; los gates son funcionales
  + presupuestos holgados; las cifras finas se documentan como mediciones.

## Qué queda para el plan de implementación

- Orden de commits por fase con tests concretos por archivo (`test_ui_render`,
  `test_preview_draft`, `test_gpu_parity`, `test_anim`, `test_clip`, nuevos
  tests de scheduler/batch) y subconjuntos de `docs/TEST_MAP.md`.
- Extensión exacta de `tools/bench/bench.py` y sección de `BASELINE.md`.
- Decidir en implementación si la cancelación de dissolve requiere tocar
  `iter_dissolve` o basta la ruta no-partícula (dissolve ya mide ≤0.34 s);
  medir antes de optimizar más.
- No hay decisiones abiertas de producto: el dueño ya fijó sin Rust, preview/
  Motion primero, vídeo después y hashes intactos.
