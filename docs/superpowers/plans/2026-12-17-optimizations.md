# Optimizaciones TRAKKART — Plan maestro por fases

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Ejecutar las 8 optimizaciones auditadas (medición, motor, animación, encode, GPU, bundle, arranque, CI) en secuencia con gates, sin cambiar píxeles por defecto.

**Architecture:** Monolito intacto (ver `docs/ARCHITECTURE.md`). Cada fase es un plan ejecutable independiente con su propio merge; F0 (medición) abre y sus números deciden F1c y F6. Las fases de motor (F2) son byte-idénticas: `tests/reference_hashes.json` no se toca salvo BLESS humano revisado.

**Tech Stack:** Python 3.11+ (ref 3.14), PySide6, Pillow, numpy, numba/llvmlite, imageio-ffmpeg, moderngl (preview), PyInstaller, GitHub Actions.

**Spec:** auditoría en conversación (2026-12-17) + `ROADMAP.md` §5/§10/§11 + `docs/srs-gpu-postfx.md` (F4).

## Global Constraints

- Offline, CPU-local; **sin dependencias pip nuevas** salvo decisión explícita registrada en la fase (única candidata: Pillow-AllSIMD en F6, solo si los datos mandan).
- Lock exacto instalable en 3.11 y 3.14 (`requirements.lock.txt`); CI instala el lock.
- `tests/reference_hashes.json` byte-idéntico por defecto; BLESS solo con diff revisado y decisión humana (`QA.md`).
- Sin renames de schema/claves de preset; campos nuevos aditivos (la preferencia de encoder HW vive en export prefs, no en presets).
- Código y docstrings en inglés; planes y commits en español.
- Gate por fase: `pytest tests -m "not slow" -n 4` + `flake8 app tests --max-line-length=120` (Qt offscreen).
- Trabajo en `main` (checkout primario) con rama/worktree por fase; sin push/tag/publicar sin autorización por fase.
- gifsicle/ffmpeg: subproceso externo vendorizado, nunca enlazados; TRAKKART sigue GPL-3.0-only.

## Review Focus

- **Sin numba** (máquina limpia): ED color debe degradar a numpy correcto y lento, nunca a error; el aviso de F1b lo explica.
- **Sin GPU/sin contexto GL**: preview GPU cae a CPU con bytes idénticos a hoy (paridad pinneada en `tests/test_gpu_parity.py`).
- **Encoder HW ausente o que falla a mitad**: fallback a libx264 software o error claro pre-encode; nunca exportador corrupto etiquetado como OK.
- **Imagen límite** (8000px/50MP/40MB, `app/safety.py`): los caminos streaming (GIF F2, MP4 F3) respetan caps y presupuestos de memoria; nada materializa la lista entera en silencio.
- **Presets históricos** (liquid/DATAMOSH incluidos): mismos bytes con el motor nuevo; cualquier diff de hash bloquea el merge hasta revisión humana.

---

## Secuencia (dependencias primero)

`F0 medición → F1 victorias baratas → F2 motor byte-idéntico → F3 encode HW → F4 GPU post-FX → F5 CI → F6 cierre condicional`

F0 alimenta a F1c/F5/F6. F4 es la fase larga y va tras lo seguro. Se puede parar tras cualquier fase: cada una deja el árbol verde por sí sola.

### F0 — Harness de medición (sin cambio de comportamiento)

**Files:** Modify `tools/bench.py`; Create `docs/perf/BASELINE.md` (números, no gate); Test: `tests/test_bench_smoke.py` (el harness corre en mini).

**Tasks:**
- [x] Extender `tools/bench.py`: renders completos con presets reales (B&W ED, color ED, ordered, liquid ink, DATAMOSH, stack solo-FX) a 640/1080/3000px, con tiempos por etapa donde la API lo permita (`render_base` vs `apply_stack` en `app/pipeline.py:566,650`).
- [x] Medir arranque en frío: fuente (`import main` ya lazy, 0.04s medido) y exe frozen tras el rebuild de F1a.
- [x] Baseline de CI: `--durations=25` en job nightly (solo artefacto/logs, sin tocar el job fast todavía).
- [x] Escribir `docs/perf/BASELINE.md` con los números y decidir con ellos: ¿F1c (paneles perezosos) sí/no? ¿F6 AllSIMD sí/no? → F1c y F6: NO-GO con datos (ver BASELINE).

**Gate:** harness corre en verde local; `test_bench_smoke` en la puerta rápida; hashes intactos.

### F1 — Victorias baratas sin píxeles

**Files:** Modify `build_portable.py` (exclusiones PyInstaller); Modify UI de export (aviso/progreso sin numba); Test: `tests/test_dependency_lock.py` + smoke de arranque frozen.

- [x] **F1a Bundle actual:** rebuild con el lock unificado; medir `_internal` real (el `dist/` actual es pre-lock: trae `av.libs`/numpy 2.5.4 muertos). Excluir `opengl32sw.dll` (~20MB) solo tras verificar que `app/gpu.py` cae a CPU sin GL software. → `_internal` 425.8→359.1 MB; zip 187.8→159.1 MB (strip GL + `--exclude-module av`); smoke frozen OK (ver BASELINE).
- [x] **F1b Sin numba, sin susto:** si `has_numba()` es False al exportar ED color, aviso + progreso cancelable visible (el coste numpy está medido: ~45s a 3000px, ROADMAP §5). → `ed_slowdown_warning` en `app/kernels.py`, cableado en export sync/async (notas de fin + status).
- [x] **F1c Arranque:** SOLO si F0 supera el umbral acordado: construcción perezosa de paneles en `window_assembly` (al abrir el acordeón). Si F0 dice que no duele, se cierra sin tocar. → NO-GO: construcción warm 0.57s, pico en frío es caché del SO.

**Gate:** portable rehecho arranca y pasa smoke; cero píxeles tocados.

### F2 — Motor byte-idéntico (Jacobi + streaming GIF)

**Files:** Modify `app/accelerate.py` (impl `project` njit), `app/liquid_ink.py:273,428`; Modify `app/anim/frames.py` (GIF stream sobre `iter_plain_frames:274`, reuso de base vía stage-cache); Test: goldens de ink/anim existentes + `tests/test_accelerate.py`.

- [x] **F2a Jacobi njit:** kernel paralelo por filas para la proyección de presión; misma ordenación de suma que la referencia numpy (patrón ya usado en `_sample_kernel`/`_remap_kernel`, `accelerate.py:302,366`). Paralelo sí, `fastmath` no. Hecho: `jacobi_project` en `accelerate.py` (referencia numpy movida tal cual a `_project_numpy`, kernel njit bit-idéntico, `liquid_ink.project` delega); Liquid Ink 3000px 1.70s→1.45s, 1080px 1.02s→0.78s, 640px 0.89s→0.66s (bench F0).
- [x] **F2b GIF streaming:** `gif_frames` deja de materializar la lista cuando el caller acepta stream; presupuesto de memoria visible antes de alocar (patrón F4 de `docs/SECURITY.md`). Hecho: `iter_gif_frames` (mismos píxeles, presupuesto GIF antes del primer frame, pingpong rechazado por necesitar la lista); la ruta MP4 larga ya streameaba vía `iter_plain_frames`.
- [x] **F2c Reuso de base en anim:** cuando solo varía el stack/post, una sola `render_base` por export (hoy cada frame paga pipeline completo). Hecho: stage-cache de un slot en `iter_plain_frames` con la clave de `base_key_fields` (precedente `services/render_service.py`) y enmascarado de campos drift/líquido inertes según los guards de `render_base`/`apply_liquids`; fase/hue en movimiento rompen la clave y re-renderizan.

**Gate:** `reference_hashes.json` intacto (sin BLESS); paridad njit↔numpy bit a bit en tests; MANUAL sin cambios (superficie igual).

### F3 — Encode de vídeo HW opt-in

**Files:** Spike previo (¿qué encoders trae el ffmpeg de imageio-ffmpeg? `ffmpeg -encoders`); Modify `app/export_prefs.py` (preferencia aditiva `hw_encode` off por defecto), ruta MP4; Test: detección mockeada + fallback x264.

- [x] Spike con evidencia: NVENC/QSV/AMF presentes o no en el binario bundled; si no están, F3 se reduce a documentar y cerrar (sin deps nuevas). Hecho: ffmpeg 9.0.2 de imageio-ffmpeg lista `h264_nvenc`/`h264_qsv`/`h264_amf` en esta máquina (RTX 3060; NVENC probado en vivo). Lección: NVENC rechaza frames bajo su mínimo y puede fallar en silencio (fichero 0 bytes sin excepción) → el probe se hace al tamaño real del frame.
- [x] Si hay HW: detección en runtime, preferencia explícita del usuario, x264 como default histórico (determinismo byte a byte intacto por defecto). Hecho: `hw_encode=False` por defecto en prefs/UI/servicio; detección = `-encoders` + probe real de 1 frame cacheado por (encoder, calidad, tamaño); `write_mp4` reintenta con libx264 ante fallo (incl. salida vacía); `write_mp4_iter` sondea antes de consumir el iterador; la nota del encoder usado va a la lista `notify` visible al usuario.
- [x] Progreso/estima honesta iguales que hoy (`ROADMAP.md:382,926`). Sin cambios: el probe es previo y rápido; el progreso sigue por frames escritos.

**Gate:** sin la preferencia activada, MP4 byte-idéntico a hoy; con ella, vídeo válido y fallback probado.

### F4 — GPU post-FX (ROADMAP §10 paso 4b)

**Files:** Spec existente `docs/srs-gpu-postfx.md`; Modify `app/gpu.py`/`app/gpu_shaders.py`; Test: extender `tests/test_gpu_parity.py` (gate ≤1 LSB).

- [x] GO explícito del owner registrado en el commit de arranque (el SRS lo exige; "hacemos todas" = GO, se deja constancia).
- [x] Subset + regla todo-o-nada de la cola post según SRS; grade sigue en CPU (decisión nov-2026, no reabrir). Hecho: `supports_post()` en `app/gpu.py` — candidatos v1 = brand + {vignette, scanlines, grille, letterbox, fade, split_tone, gradient_map (≤8 stops)}; border/halftone/slice/wave/chroma/pasteup quedan CPU por resize/patrón/rolls; RNG/codec/blur CPU-locked. Truncamiento uint8 por efecto en shader (espejo del `astype` CPU).
- [x] Cableado solo en preview Live/Still tras el dither GPU/CPU actual; export sigue CPU. Hecho: `_spec_tail` solo dentro de la cadena GPU de preview (`render_proxy/full_kwargs`); export/batch/CLI/video intactos.

**Gate:** paridad ≤1 LSB en el set pinneado; sin GL → CPU idéntico a hoy.

### F5 — CI rápida de verdad

**Files:** Modify `.github/workflows/ci.yml`; sin tocar `tools/` salvo artefactos.

- [x] Sharding del job fast (matriz 2–3 runners partida por fichero de test) usando el `--durations` de F0. Hecho: matriz de 3 shards con bin-pack voraz por tamaño de fichero en el propio workflow (76 ficheros, cargas ~8.7k líneas/shard), `--durations=10` por shard, lint en job propio, fuzzer solo en shard 0.
- [x] Cachés: pip (`setup-python@v7` cache) y, si compensa, numba_cache entre corridas. Hecho: caché pip en los tres jobs (clave: lock + dev) y `actions/cache` sobre `.numba_cache` (`NUMBA_CACHE_DIR` del workspace, clave con hash del lock).
- [ ] Nightly sigue completo; el fast por push debe bajar del tiempo de la corrida mala de referencia (2h08m). Nightly intacto (job `full` sin cambios de alcance); el tiempo por shard se verifica en la corrida del propio push de F5.

**Gate:** push a rama → fast verde con tiempos por shard en el log; nightly intacto.

### F6 — Cierre condicional y docs

- [x] AllSIMD: solo si F0/F2 muestran resize/blur dominantes. Modo `exact` (`PILLOW_ALLSIMD_FAST=0`), variante de build, revalidación de paridad estilo `test_gpu_parity`. Si no, se descarta con los datos en `BASELINE.md`. Hecho: NO-GO registrado en `BASELINE.md` (sin etapa resize/blur dominante medida) + ROADMAP M4.
- [x] Docs: `MANUAL.md`/`MANUAL_EN.md` (solo superficie nueva: preferencia HW, avisos), `QA.md` (gate), `ROADMAP.md` (§5/§10 actualizados), entrada CHANGELOG. Hecho en el commit de cierre F6.
- [ ] **Fuera de este plan:** bump a 2.22.0, builds de release, tag y publicación — siguen necesitando su propio go-ahead.

## Orden de ejecución recomendado

F0 → F1 → F2 → F5 → F3 → F4 → F6. (F5 adelanta a F3/F4 por barato y porque acelera todas las verificaciones siguientes; F4 última por ser la única con superficie visual nueva en preview.)

## Riesgos

- Paridad float32 GPU/CPU en F4: mitigada por el gate ≤1 LSB ya existente y la regla todo-o-nada.
- Optimizaciones fantasma: prohibido optimizar sin fila en `BASELINE.md` que lo respalde.
- El `dist/` local está stale (pre-lock): ningún número de bundle se cita hasta F1a.
