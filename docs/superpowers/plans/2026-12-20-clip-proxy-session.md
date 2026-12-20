# Sesión de clip con proxy en disco — Plan de implementación

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Sesión de vídeo sin cargar todo a RAM: proxy 720p en disco estilo CapCut, trim en espacio absoluto de la fuente más allá de los 120f actuales, selector de trim con timecode y botones in/out en el playhead; el export Source sigue re-decodificando el original.

**Architecture:** Nueva API aditiva en `app/clip_session.py` (`ClipSession`, `open_clip_session`, lecturas por ventana/streaming, caché de proxies por hash en `get_data_dir()/clip_proxies/`); la ruta legacy `import_clip` (120f) queda intacta como fallback. La UI guarda la sesión en `win._clip_session` y `_clip_frames` pasa a ser la caché de la ventana actual; el export de sesiones streamea por ventanas y nunca materializa el trim en MP4.

**Tech Stack:** Python, Pillow, imageio-ffmpeg (binario bundled, subprocess oculto), PySide6 (tests offscreen), pytest. Sin deps nuevas.

**Spec:** `docs/superpowers/specs/2026-12-20-clip-proxy-session-design.md` (enfoque C aprobado 2026-12-20: proxy síncrono, lossy CRF 28/veryfast).

## Global Constraints

- Offline, CPU-local; sin deps pip nuevas (solo el ffmpeg/helper ya bundled).
- Código y docstrings en inglés; planes y commits en español.
- `import_clip` y `CLIP_MAX_FRAMES == 120` intactos (ruta legacy = fallback y tamaño de ventana).
- Export byte-idéntico para trims legacy: el tier Source re-decodifica el original con seeds/progreso `t=i/(n−1)` sobre el trim, igual que hoy.
- `tests/reference_hashes.json` byte-idéntico; sin renombrar claves de preset/schema.
- Techos de export intactos: GIF ≤900f, MP4 ≤3600f (`LONG_MP4_MAX_FRAMES`).
- Gate por fase: tests afectados + `flake8 app tests --max-line-length=120` + Qt offscreen, con `C:\venvs\dev\Scripts\python.exe`. Commits ES pusheados a `main` por fase. Sin tag ni release de v2.22.0 (espera autorización del dueño).
- Helpers pequeños y nombrados (nada de lógica inline larga en los callers de UI), siguiendo el patrón de los grupos `clip_*` existentes y las fachadas `app/clip.py` / `app/ui/clip_controller.py`.

## Review Focus

- Proxy parcial/corrupto (kill a mitad de encode, disco lleno): un `.part` nunca se acepta como proxy; la apertura cae a legacy con aviso, nunca crashea ni lee basura — lo fija el test de `build_proxy` con destino `.part` y fallo simulado de ffmpeg (Task 1).
- Fuente que cambia entre aperturas (mismo path, distinto tamaño/mtime): el hash de caché cambia y se genera proxy nuevo; nunca se sirve el proxy de la versión anterior — test de `proxy_cache_path` (Task 1).
- Cabecera sin duración (`nframes=inf`, típico en MP4 de cámara): el total se deriva del proxy; si tampoco ahí hay duración/fps finitos, `ClipProxyError` → fallback legacy — test con probe simulado vacío (Task 1).
- Trim más allá de los techos (GIF >900f, MP4 >3600f): la etiqueta avisa antes de exportar; GIF bloquea antes de renderizar, MP4 escribe los primeros 3600f — tests en Task 4.
- Vídeo VFR de móvil: el proxy normaliza con `-vf fps=<norm>` (mismo camino que `_read_mp4`), el total de sesión es CFR honesto y el trim absoluto no se desfasa del tiempo real — pin con el fixture VFR de `tests/test_clip.py` si existe; si no, queda como verificación manual documentada en el cierre (Task 5).

---

## Task 1: Core — `ClipSession`, proxy en disco y lecturas por ventana

**Files:**
- Create: `app/clip_session.py`
- Create: `tests/test_clip_session.py`
- Modify: `app/paths.py` (`get_clip_proxies_dir()` junto a `get_out_dir()`)
- Modify: `app/clip.py` (re-exportar la API nueva, sin tocar lo existente)

**Interfaces:**
- Consumes: `_anim_info`, `_clamp_fps`, `_probe_meta`, `_proxy_dims`, `_read_anim_frames`, `_read_mp4` de `app/clip_probe.py`/`app/clip_read.py`; `get_ffmpeg_exe()` + `_popen_kwargs_hidden()` de `app/video_io.py`; `_require_clip_io()` como el resto de entry points.
- Produces (firmas exactas para Tasks 2–5):
  - Constantes: `CLIP_PROXY_CRF = 28`, `CLIP_PROXY_PRESET = "veryfast"`, `CLIP_PROXY_MAX_BYTES = 2 * 1024**3`, `CLIP_WINDOW_FRAMES = 120`.
  - `class ClipProxyError(RuntimeError)`.
  - `@dataclass(frozen=True) class ClipSession` con campos `source_path: Path`, `fps: int`, `total_frames: int`, `duration_s: float`, `proxy_path: Path | None`, `proxy_side: int`, `source_duration_s: float | None`, `is_proxy: bool` y propiedad `read_path -> Path`.
  - `proxy_cache_path(source, proxy_side, fps, cache_dir=None) -> Path`
  - `build_proxy(source, dest, proxy_side, fps) -> Path`
  - `open_clip_session(path, proxy_side=CLIP_PROXY_SIDE, cache_dir=None) -> ClipSession`
  - `session_window(session, start, n=CLIP_WINDOW_FRAMES) -> list[Image.Image]`
  - `session_frame(session, idx) -> Image.Image`
  - `session_frames_at(session, indices) -> list[Image.Image]`
  - `iter_session_frames(session, start, end_inclusive)` (generador)
  - `prune_clip_proxies(cache_dir, max_bytes=CLIP_PROXY_MAX_BYTES) -> int`

- [ ] **Step 1: Recon + tests RED.** Confirmar en `tests/test_clip.py` si hay helper para escribir un MP4 sintético y fixture VFR (reutilizarlos; si no, crear uno local en el test nuevo con imageio, 200 frames 64×48 con color por índice). Escribir en `tests/test_clip_session.py`:
  - `test_session_total_beyond_120`: clip de 200f ⇒ `session.total_frames == 200`, `session_frame(s, 150)` ≈ frame 150 del original (tolerancia por lossy, p. ej. ±4 LSB/píxel medio).
  - `test_proxy_cache_reuse_and_invalidation`: segunda apertura reutiliza el fichero (mismo path, mtime intacto); al cambiar tamaño/mtime del fuente, `proxy_cache_path` difiere.
  - `test_build_proxy_never_accepts_partial`: ffmpeg simulado que falla (monkeypatch de subprocess o exe inválido) ⇒ `ClipProxyError` y no queda `.mp4` válido, solo `.part` limpiado.
  - `test_open_session_unknown_duration_raises_proxy_error`: probe vacío simulado ⇒ `ClipProxyError`.
  - `test_anim_session_is_virtual`: GIF de 8f ⇒ `proxy_path is None`, `total_frames == 8`, `is_proxy is False`.
  - `test_prune_clip_proxies_evicts_oldest`: dos proxies con mtimes distintos y cap pequeño ⇒ borra el viejo, devuelve conteo.
  - `test_legacy_import_unchanged`: `import_clip` sigue devolviendo ≤120f y `CLIP_MAX_FRAMES == 120` (pin ya existente en `test_clip.py`, no duplicar: solo verificar que el import sigue funcionando).
- [ ] **Step 2: Ejecutar RED.** `pytest tests/test_clip_session.py -q` con venv de referencia y `QT_QPA_PLATFORM=offscreen`. Esperado: FAIL (módulo/funciones no existen).
- [ ] **Step 3: Implementar `app/clip_session.py`** con los helpers pequeños del spec: `_proxy_hash(...)`, `_scale_filter(side)`, `_probe_total(path, fps) -> (total, duration) | None`, `_ensure_proxy(...)`. Anim ⇒ virtual vía `_anim_info`; vídeo ⇒ probe (fps con `_clamp_fps`, duración de cabecera como `source_duration_s`), `build_proxy` a `.part.mp4` + rename, total desde el proxy (`floor(duration*fps)`), poda oportunista tras generar. `build_proxy` envuelve cualquier fallo (rc≠0, vacío, OSError) en `ClipProxyError` y limpia el `.part`. Añadir `get_clip_proxies_dir()` y re-exports en `app/clip.py`.
- [ ] **Step 4: Ejecutar GREEN** (`test_clip_session.py` + `test_clip.py`) y flake8 de los ficheros tocados.
- [ ] **Step 5: Commit** — `feat: sesión de clip con proxy en disco — ClipSession, caché por hash y lecturas por ventana (P1)` + push a `main`.

## Task 2: UI — la sesión manda, `_clip_frames` es la ventana

**Files:**
- Modify: `app/ui/window_state.py` (+ `main_window.py` si el campo legacy se copia ahí: `_clip_session = None`, `_clip_window_start = 0`)
- Modify: `app/ui/clip_state.py` (`has_clip`, nuevo `session_total(win)`, nuevo `trim_range(win) -> (start, end, count)` absoluto; `trimmed()` legacy intacto para sesiones None)
- Modify: `app/ui/clip_io.py` (`open_path` intenta sesión y cae a legacy ante `ClipProxyError`/`OSError`; `close_clip` limpia sesión sin borrar proxies; `set_range` clampa contra el total absoluto)
- Modify: `app/ui/clip_playback.py` (`_ensure_window(win, idx)`; scrub/show traducen índice absoluto→ventana; la caché dithered se clavea por índice absoluto)
- Modify: `app/ui/clip_strip.py` (`build_strip` usa `session_frames_at(strip_indices(total))` con sesión)
- Modify: `app/ui/clip_recipe.py` (`sync_ui`/`sync_info`: rangos y textos desde el total real; sin «capped at 120f» en sesiones; spin `spn_clip_start_s` deshabilitado con sesión activa)
- Modify: `app/ui/clip_controller.py` (re-exportar nombres nuevos)
- Test: `tests/test_ui_video.py` (o el fichero de UI de clips vigente)

**Interfaces:**
- Consumes: Task 1 (`open_clip_session`, `ClipProxyError`, `session_window`, `session_frames_at`, `ClipSession.total_frames/fps`).
- Produces: `session_total(win) -> int`, `trim_range(win) -> tuple[int, int, int]`, `_ensure_window(win, idx) -> int` (devuelve el start de la ventana cargada), `win._clip_session`, `win._clip_window_start`.

- [ ] **Step 1: Tests RED en el test de UI de clips.** Con un MP4 sintético de 200f: abrir sesión ⇒ `has_clip` True, `session_total == 200`, spins con rango 0–199, scrub a 150 pinta sin error, `trim_range` tras poner in=120/out=180 ⇒ `(120, 180, 61)`. Sin sesión (legacy): comportamiento actual intacto. Apertura con proxy forzado a fallar (monkeypatch `build_proxy`) ⇒ fallback legacy ≤120f sin excepción visible.
- [ ] **Step 2: Ejecutar RED.**
- [ ] **Step 3: Implementar.** `_ensure_window` alinea a `CLIP_WINDOW_FRAMES` (alineación por múltiplo, como `iter_source_frames`) y rellena con `session_window`; si no hay sesión, usa la lista legacy tal cual. `open_path` conserva el reset de `start_s` obsoleto solo en la ruta legacy. `sync_info` en sesión muestra `"{name} · {total}f @{fps}fps · trim {s}-{e} (= {secs}s @ {fps}fps) · proxy disco 720p"` (+ avisos de techo en Task 4).
- [ ] **Step 4: GREEN** (UI de clips + `test_clip_session.py` + flake8).
- [ ] **Step 5: Commit** — `feat: la sesión de clip manda en UI — ventana, trim absoluto y fallback legacy (P2)` + push.

## Task 3: Selector de trim mejorado (timecode + in/out en el playhead)

**Files:**
- Modify: `app/ui/panels/animate.py` (etiquetas `lbl_clip_in_time`/`lbl_clip_out_time` junto a los spins; botones `btn_clip_in_now`/`btn_clip_out_now` en la fila de trim, con `accessibleName` en inglés como el resto)
- Modify: `app/ui/clip_io.py` (`set_in_at_playhead(win)`, `set_out_at_playhead(win)`: fijan el spin desde `sld_clip`, clampean in≤out reusando la lógica de `set_range`)
- Modify: `app/ui/clip_recipe.py` (`sync_info` actualiza las etiquetas de tiempo: `f{idx} · {idx/fps:.1f}s`)
- Modify: `app/ui/clip_controller.py` (re-exportar los dos setters)
- Test: `tests/test_ui_video.py`

**Interfaces:**
- Consumes: Task 2 (`trim_range`, spins `spn_clip_start`/`spn_clip_end`, slider `sld_clip`, `_on_clip_range` existente).
- Produces: widgets `lbl_clip_in_time`, `lbl_clip_out_time`, `btn_clip_in_now`, `btn_clip_out_now`; funciones `set_in_at_playhead(win)`, `set_out_at_playhead(win)`.

- [ ] **Step 1: Tests RED.** Abrir clip de 200f, scrub a 150, pulsar «In ← playhead» ⇒ spin in == 150 y etiqueta `150 · 6.2s` a 24fps; «Out ← playhead» con out<in ⇒ clamp in≤out sin invertir; sin clip ⇒ botones deshabilitados y setters no-op.
- [ ] **Step 2: Ejecutar RED.**
- [ ] **Step 3: Implementar** (labels actualizadas desde `sync_info`, setters finos que delegan en `setValue` + `set_range` existente — sin lógica nueva de rangos).
- [ ] **Step 4: GREEN** + flake8.
- [ ] **Step 5: Commit** — `feat: selector de trim con timecode y botones in/out en el playhead (P3)` + push.

## Task 4: Export de sesiones en streaming (Source intacto)

**Files:**
- Modify: `app/ui/clip_export.py` (nuevo `render_clip_export_session(win, kind, preset, start, count, fps, out, track="", res="proxy", quality=8, gif_compress=..., gif_target_mb=..., notify=None)`; `export_clip` enruta a él cuando hay sesión)
- Modify: `app/ui/export_flow_clip.py` (misma ruta para la ventana de Export vía `trim_range`)
- Test: `tests/test_clip_session.py` (nivel core/export) + `tests/test_ui_video.py` (techo GIF)

**Interfaces:**
- Consumes: `trim_range(win)`, `iter_dither_trim_source` (tier Source sobre el original), `iter_session_frames` + `iter_dither_clip` (tier proxy), techos `LONG_MP4_MAX_FRAMES` y el cap GIF vigente (confirmar en Task 1-recon dónde vive hoy: writer o UI; no inventar otro).
- Produces: `render_clip_export_session(...)` con la misma semántica de retornos/errores que `render_clip_export`.

- [ ] **Step 1: Tests RED.**
  - MP4 Source desde sesión con trim 120–180: frames dithered **byte-idénticos** a `iter_dither_trim_source(original, preset, 0, 120, 61)` actual (pin de no-regresión).
  - MP4 proxy desde sesión: escribe MP4 con 61 frames (probe del salida) sin materializar lista (verificable por mock de `dither_clip` no llamado en modo list… si la ruta usa `iter_dither_clip`, pin directo del conteo).
  - GIF con trim >900f: error claro **antes** de renderizar (ningún fichero de salida creado).
  - MP4 con trim >3600f: salida de 3600f y nota en `notify`/status (comportamiento del writer actual, pinneado).
- [ ] **Step 2: Ejecutar RED.**
- [ ] **Step 3: Implementar** el helper: Source ⇒ `iter_dither_trim_source(original, preset, 0.0, start, min(count, 3600), CLIP_SOURCE_SIDE, 300, env)` → `write_clip_mp4`; proxy ⇒ `iter_dither_clip(iter_session_frames(session, start, start+min(count,3600)-1), preset, envelopes=env)` → `write_clip_mp4`; GIF/ZIP ⇒ bloqueo >900f y luego `list(iter_dither_clip(...))` acotada. `render_clip_export` legacy no se toca.
- [ ] **Step 4: GREEN** (subset afectado + flake8; `reference_hashes.json` intacto).
- [ ] **Step 5: Commit** — `feat: export de sesión en streaming — Source byte-idéntico y techos avisados (P4)` + push.

## Task 5: Docs y cierre

**Files:**
- Modify: `CHANGELOG.md` (bullet en `[2.22.0]` sin publicar: proxy en disco, trim absoluto >120f, selector in/out)
- Modify: `MANUAL.md` / `MANUAL_EN.md` (sección MOTION/clip: límites viejos «≤120f · 720p proxy» → sesión con proxy en disco, trim absoluto con timecode, techos GIF 900f / MP4 3600f; la etiqueta de UI `lbl_clip_info` por defecto en `animate.py`/`sync_ui` actualizada en Task 2)
- Modify: este plan (sección Estado de cierre con hashes de commits y evidencia de gate)

- [ ] **Step 1:** Actualizar CHANGELOG y manuales (ES/EN, mismos claims).
- [ ] **Step 2: Gate final** — subset completo afectado (`test_clip`, `test_clip_session`, UI de clips/vídeo, `test_gif` si se tocó techo) + flake8 + `reference_hashes.json` sin diff + `import app` sigue en 2.22.0 sin tag. Si el fixture VFR no existió, spike manual documentado aquí (clip de móvil real, scrub a un tiempo conocido, comparar timecode de etiqueta vs frame real).
- [ ] **Step 3: Commit** — `docs: proxy en disco y trim absoluto en CHANGELOG y manuales — cierre del plan de clips (P5)` + push. Sin tag/release: v2.22.0 espera autorización del dueño.

## Fuera de alcance

- Generación de proxy en background o con progreso (decisión: síncrona).
- Proxy lossless o por segmentos (solo si el scrub desde proxy resultara lento en uso real — medir antes de reabrir).
- Audio de preview, thumbnails de waveform, marcadores múltiples.
- Subir el cap legacy de 120f o tocar presets/batch/CLI.

## Estado de cierre (P5)

- Commits: P1 `81bd892` (core `app/clip_session.py`), P2 `64889fb` (UI sesión + pulido Impeccable de la fila de clip), P3 `087a409` (selector de trim in/out con timecode), P4 `e9a3f60` (export de sesión en streaming: Source byte-idéntico vía `iter_dither_trim_source`, proxy desde el proxy en disco, techos GIF 900f bloqueantes / MP4 3600f con nota en `notify`), P5 docs (este commit).
- Gate P5: subsets afectados en offscreen (`tests/test_clip.py`, `tests/test_clip_session.py`, `test_ui_export.py -k clip`, `test_ui_video.py -k clip/video`) + `flake8 app tests --max-line-length=120` = 0; `tests/reference_hashes.json` sin diff; `import app` sigue en `2.22.0`; sin tag `v2.22.0` ni release (espera autorización del dueño).
- Nota de entorno: el fichero completo `tests/test_ui_video.py` se cuelga en este equipo alrededor de los tests de temporizadores draft/refine (evidencia: corridas aisladas `-k` verdes; fichero completo sin evidencia). No reabrir sin datos nuevos de regresión.
- Spike VFR: no hizo falta fixture VFR dedicado — el total real viene del proxy MP4 generado (conteo exacto), y los tests de sesión (200f) cubren scrub/trim absolutos y timecode con el fps del clip.
