# Preview, Motion y Vídeo — Plan de Implementación

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Hacer que TRAKKART responda rápido al editar con Motion activado y en previews pesados, y acelerar el procesamiento de vídeo, sin cambiar exports ni hashes por defecto.

**Architecture:** Sin Rust ni dependencias nuevas. Se mantiene el monolito modular: scheduler preview-only en `app/ui/*`, cachés/optimizaciones byte-idénticas en `app/services/render_service.py`, `app/fx*.py`, `app/anim/frames.py` y `app/liquid_ink.py`, y lecturas de vídeo en lote/persistentes en `app/clip_read.py`/`app/clip_session.py`. Exports/batch/CLI/vídeo por defecto no usan draft ni cachés de preview.

**Tech Stack:** Python 3.11+ / dev 3.14, PySide6, Pillow, numpy, numba, imageio-ffmpeg (existente). Tests pytest + pytest-qt.

**Spec:** `docs/superpowers/specs/2026-12-22-preview-motion-video-speed-design.md`

## Global Constraints

- Offline por diseño; sin nuevas dependencias pip; sin Rust.
- Python floor 3.11; entorno de referencia `C:\venvs\dev` (3.14.8, numba 0.68.1, numpy 2.4.6, Pillow 13.0.0).
- `tests/reference_hashes.json` byte-idéntico por defecto; nunca bendecir (`BLESS=1`) en este plan.
- No renombrar claves de preset/esquema; exports/batch/CLI/MP4/GIF por defecto byte-idénticos.
- El draft de Motion es solo preview y se etiqueta `draft`; `Full`/`100%` conservan render full/doc.
- Mantener presupuestos de `tests/test_perf_budgets.py` y cobertura ≥80; flake8 `--max-line-length=120`.
- Nunca destruir un QThread en vuelo: usar `thread_safe.retire`/`stop`; cancelación cooperativa entre frames.
- Mediciones finas en `docs/perf/BASELINE.md`; tests de CI holgados, no gates de tiempo exactos.

## Review Focus

- **Motion apagado / cambio de fuente, clip, proyecto o export en vuelo:** un resultado viejo del `VideoWorker` no debe pintar sobre el still/clip ni impedir el siguiente render; el worker vivo nunca se destruye. Test en Task 3 (`toggle`, `load_pil`, `new_project`, `on_done` stale).
- **Ediciones rápidas con Motion activado:** solo el último cambio debe renderizarse; el draft no queda atascado y el refinado llega tras reposo. Tests en Tasks 2/3 (draft gate, pending drain, timer de refinado, `cancel` en `gif_frames`).
- **1:1 3000px con Liquid Ink/FX:** la interacción nunca dispara un render a tamaño documento; topes Ink del draft se aplican a una copia sin mutar el preset. Tests en Task 2 (`VideoWorker` draft + `Preset` original intacto).
- **Bytes de export/hashes:** caché de prefijos FX, caché de máscara/grids y draft no pueden alterar bytes ni mutar objetos cacheados. Tests en Tasks 4/5/6 (`reference_hashes` + paridad byte a byte y copia de retorno).
- **Clips: índices duplicados/fuera de rango/vacío/sesión GIF y fallos de ffmpeg:** `session_frames_at` en lote devuelve los mismos píxeles y orden que el camino por frame, con una sola apertura de reader para MP4; `iter_source_frames` mantiene paridad con ventanas actuales. Tests en Task 7.

---

### Task 1: Banco de interacción reproducible y baseline

**Files:**
- Modify: `tools/bench/bench.py`
- Modify: `tests/test_bench_smoke.py`
- Modify: `docs/perf/BASELINE.md`

**Interfaces:**
- Consumes: `Preset` de `app.preset_model`, `render_preview_small` de `app.services.render_service`, `gif_frames` de `app.anim.frames`.
- Produces: `interaction_cases() -> dict[str, Preset]`; `time_preview(img, preset, side=640) -> dict` con `{"preview_s": float}`; `time_motion(img, preset, frames=6, mode="mix", side=360) -> dict` con `{"motion_s": float, "frames": int}`; flag CLI `--interaction`.

- [ ] **Step 1: Escribir tests que fallan**

En `tests/test_bench_smoke.py` añadir:

```python
def test_interaction_cases_cover_required_scenarios():
    cases = bench_tool.interaction_cases()
    for name in ("still_bw", "heavy_ink_fx", "motion_dissolve", "motion_mix"):
        assert name in cases, name

def test_interaction_helpers_return_finite_numbers():
    cases = bench_tool.interaction_cases()
    img = bench_tool.synthetic_image(96)
    r = bench_tool.time_preview(img, cases["still_bw"], side=64)
    assert r["preview_s"] >= 0
    m = bench_tool.time_motion(img, cases["motion_mix"], frames=2, mode="both", side=64)
    assert m["motion_s"] >= 0 and m["frames"] == 2
```

- [ ] **Step 2: Ejecutar test para ver fallo**

Run: `C:\venvs\dev\Scripts\python.exe -m pytest tests/test_bench_smoke.py -q --no-cov`
Expected: FAIL (`AttributeError: ... interaction_cases`).

- [ ] **Step 3: Implementar en `tools/bench/bench.py`**

Definir `interaction_cases()` con `Preset` embebidos: `still_bw` (bayer8/BW/pixel 3), `heavy_ink_fx` (mismo + `pre_ink=0.10, grain=20.0, vignette=35.0`), `motion_dissolve` (ratio `9:16`, `export_size=1024`, `gif_mode="dissolve"`, `gif_frames=64`, `gif_fps=30`, `dissolve_hold=1.5`), `motion_mix` (ratio `1:1`, `export_size=1080`, `gif_mode="both"`, `gif_frames=6`, `gif_fps=8`). Implementar `time_preview` vaciando `clear_preview_caches()` antes de medir y `time_motion` llamando `gif_frames(..., pingpong=False, img_b=None, fps=int(getattr(preset, "gif_fps", 8) or 8))`. Añadir `--interaction` en `main()` que ejecute estos casos y respete `--json`.

- [ ] **Step 4: Ejecutar test para ver pasar**

Run: `C:\venvs\dev\Scripts\python.exe -m pytest tests/test_bench_smoke.py -q --no-cov`
Expected: PASS.

- [ ] **Step 5: Añadir sección de baseline medido**

En `docs/perf/BASELINE.md` añadir “Interaction baseline (2026-12-22)” con las tablas ya medidas en el spec (preview normal/pesado, Liquid Ink 1.35s vs FX 0.92s, Motion dissolve 0.09–0.34s vs mix/both pesado 8–38s, draft 4f@320 con topes Ink 0.404s/0.182s, filmstrip 1.745s vs 0.173s) y el comando `python tools/bench/bench.py --interaction`.

- [ ] **Step 6: Commit**

```bash
git add tools/bench/bench.py tests/test_bench_smoke.py docs/perf/BASELINE.md
git commit -m "test(bench): interaction baseline for preview, Motion and video"
```

---

### Task 2: Contrato de draft Motion (4f @320px + topes Ink)

**Files:**
- Modify: `app/ui/video_controller.py`
- Modify: `app/ui/preview_worker.py`
- Modify: `app/services/render_service.py`
- Test: `tests/test_preview_draft.py`, `tests/test_ui_video.py`

**Interfaces:**
- Consumes: `_DRAFT_INK_CAPS`/`draft_preview_params` de `render_service.py`; `Preset` con `pre_ink`, `ink_dye_side`, `ink_vel_side`, `ink_pressure`.
- Produces: `video_controller.DRAFT_FRAMES = 4`, `video_controller.DRAFT_SIDE = 320`, `video_controller._needs_draft(spec: dict) -> bool`; `render_service.apply_draft_ink_caps(preset)` (devuelve copia con topes si `pre_ink > 0`, sin mutar el original).

- [ ] **Step 1: Escribir tests que fallan**

En `tests/test_preview_draft.py` añadir:

```python
def test_video_draft_gate_covers_6f_doc_and_4f_320():
    from app.ui import video_controller as vc
    assert (vc.DRAFT_FRAMES, vc.DRAFT_SIDE) == (4, 320)
    assert vc._needs_draft({"frames": 6, "size": 1024}) is True
    assert vc._needs_draft({"frames": 2, "size": 640}) is True
    assert vc._needs_draft({"frames": 4, "size": 320}) is False

def test_video_worker_draft_caps_frames_side_and_ink(monkeypatch):
    from app import gif as gif_mod
    from app.presets import Preset
    from app.ui.preview_worker import VideoWorker
    seen = {}
    def fake_gif_frames(src, preset, **kw):
        seen.update(preset=preset, **kw)
        return [Image.new("RGB", (8, 8), (1, 2, 3))]
    monkeypatch.setattr(gif_mod, "gif_frames", fake_gif_frames)
    p = Preset(name="t", method="bayer4", pre_ink=5.0,
               ink_dye_side=512, ink_vel_side=128, ink_pressure=24)
    w = VideoWorker(Image.new("RGB", (64, 64)), p, 1024, 8, "mix", False, 7,
                    fps=8, draft_frames=4, draft_side=320)
    w.work()
    assert seen["frames"] == 4 and seen["max_side"] == 320
    assert (seen["preset"].ink_dye_side, seen["preset"].ink_vel_side,
            seen["preset"].ink_pressure) == (256, 96, 12)
    assert (p.ink_dye_side, p.ink_vel_side, p.ink_pressure) == (512, 128, 24)
```

- [ ] **Step 2: Ejecutar tests para ver fallo**

Run: `C:\venvs\dev\Scripts\python.exe -m pytest tests/test_preview_draft.py -q --no-cov -k "video_draft"`
Expected: FAIL (constantes/atributos ausentes o `gif_frames` sin `max_side`/topes).

- [ ] **Step 3: Implementar**

En `render_service.py` añadir `apply_draft_ink_caps(preset)` usando `copy.copy` y `_DRAFT_INK_CAPS` (solo si `float(getattr(preset, "pre_ink", 0) or 0) > 0`; cap con `min(actual, cap)` respetando valores menores del usuario, igual que `draft_preview_params`). En `video_controller.py` cambiar `DRAFT_FRAMES=4`, `DRAFT_SIDE=320` y `_needs_draft` a `or`. En `VideoWorker.work` cuando `draft` y `not full`: usar `self.draft_frames`/`self.draft_side` (los que ya recibe) y pasar `apply_draft_ink_caps(self.preset)` a `gif_frames`. Actualizar tests existentes que fijaban `6/360` (`test_ui_video.py::test_draft_paints_first_then_refine` y `test_preview_draft` si aplica) a `4/320`.

- [ ] **Step 4: Ejecutar tests para ver pasar**

Run: `C:\venvs\dev\Scripts\python.exe -m pytest tests/test_preview_draft.py tests/test_ui_video.py -q --no-cov -k "draft"`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add app/ui/video_controller.py app/ui/preview_worker.py app/services/render_service.py tests/test_preview_draft.py tests/test_ui_video.py
git commit -m "feat(preview): cap Motion draft to 4f/320px with ink grid caps"
```

---

### Task 3: Scheduler Motion: cancelación, coalescencia, refinado en reposo y ciclo de vida

**Files:**
- Modify: `app/anim/frames.py` (`gif_frames`, `iter_plain_frames`: parámetro opcional `cancel=None`)
- Modify: `app/ui/preview_worker.py` (`VideoWorker.request_cancel`, `work` pasa cancel)
- Modify: `app/ui/video_controller.py`
- Modify: `app/ui/main_window.py`, `app/ui/window_state.py`, `app/ui/window_preview.py`, `app/ui/window_assembly.py`
- Modify: `app/ui/project_flow.py`, `app/ui/clip_io.py`, `app/ui/image_flow.py`, `app/ui/export_flow_stills.py`, `app/ui/batch_flow.py`, `app/ui/watch_flow.py`
- Test: `tests/test_motion_scheduler.py` (nuevo), `tests/test_ui_video.py`

**Interfaces:**
- Consumes: `VideoWorker` (Task 2), `thread_safe.retire/is_running`.
- Produces: `iter_plain_frames(..., cancel: Callable[[], bool] | None = None)` y `gif_frames(..., cancel=None)` comprueban `cancel()` entre frames y retornan sin emitir si se cancela; `VideoWorker.request_cancel() -> None` llama `requestInterruption()` y `work()` no emite `finished_ok` si `isInterruptionRequested()`. En `video_controller`: `REFINE_IDLE_MS = 500`, `schedule_refine(win)`, `on_refine_timeout(win)`, `on_worker_finished(win, worker)`, `cancel(win)`, y campo de ventana `_video_pending: bool` + `_video_refine_timer` (QTimer singleShot en `MainWindow.__init__`).

- [ ] **Step 1: Escribir tests que fallan**

Crear `tests/test_motion_scheduler.py` con un `FakeWorker` con `finished = FakeSig()`, `finished_ok`, `finished_err`, `isRunning`, `request_cancel`, `start`. Tests:

```python
def test_new_edit_cancels_inflight_and_coalesces_latest(window, monkeypatch):
    from app.ui import preview_worker as pw
    from app.ui import video_controller as vc
    created = []
    class FakeWorker:  # implementa las señales y request_cancel
        ...
    monkeypatch.setattr(pw, "VideoWorker", FakeWorker)
    window.src = Image.new("RGB", (64, 64), (1, 2, 3))
    window._video_on = True
    vc.start_async(window)
    first = window._video_worker
    vc.start_async(window)            # nueva edición con worker en vuelo
    assert first.cancelled is True
    assert window._video_pending is True
    assert window._video_token > first.token
    first.finished.emit()             # worker viejo termina
    assert window._video_pending is False
    assert len(created) == 2 and created[-1].token == window._video_token

def test_toggle_motion_off_cancels_and_stale_result_never_paints(window, monkeypatch):
    ...
    vc.toggle(window)                 # apaga Motion
    assert window._video_on is False
    assert worker.cancelled is True
    old_token, old_frames = token, list(window._video_frames)
    vc.on_done(window, ["STALE"], old_token - 1)
    assert window._video_frames == old_frames

def test_draft_refines_only_on_idle_timer(window, monkeypatch):
    ...
    vc.on_done(window, draft_frames, window._video_token)
    assert window._video_is_draft is True
    assert window._video_refine_timer.isActive()
    assert created_count == 1            # no arrancó refine inmediato
    vc.on_refine_timeout(window)
    assert created_count == 2

def test_cancel_iterator_stops_between_frames():
    from app.anim.frames import iter_plain_frames
    from app.presets import Preset
    calls = {"n": 0}
    def cancel():
        calls["n"] += 1
        return calls["n"] > 2
    got = list(iter_plain_frames(Image.new("RGB", (32, 32)), Preset(name="t", method="bayer4"),
                                 6, mode="both", max_side=32, cancel=cancel))
    assert 1 <= len(got) < 6
    assert calls["n"] >= 2

def test_source_change_cancels_motion(window, monkeypatch):
    from app.ui import image_flow as imf, video_controller as vc
    calls = []
    monkeypatch.setattr(vc, "cancel", lambda w: calls.append("cancel"))
    imf.load_pil(window, Image.new("RGB", (16, 16)))
    assert calls
```

- [ ] **Step 2: Ejecutar tests para ver fallo**

Run: `C:\venvs\dev\Scripts\python.exe -m pytest tests/test_motion_scheduler.py -q --no-cov`
Expected: FAIL (sin scheduler/cancel/parámetro cancel).

- [ ] **Step 3: Implementar scheduler y ciclo de vida**

En `anim/frames.py`: comprobar `cancel()` al inicio de `iter_plain_frames` y en cada iteración del bucle de frames (y en `gif_frames` antes de disolver); si cancela, `return` sin yield/emit. En `VideoWorker.work`: crear `cancel = self.isInterruptionRequested`, llamar `_gif_frames(..., cancel=cancel)` y retornar sin `finished_ok` si está interrumpido; `request_cancel()` llama `requestInterruption()`.
En `video_controller.py`: `start_async` si hay worker en vuelo llama `request_cancel`, marca `_video_pending=True`, incrementa `_video_token` y retorna; si libre limpia pending, incrementa token, construye worker con draft (Task 2), conecta `finished` a `on_worker_finished`; `on_worker_finished(win, worker)` libera solo si es el worker actual (o si es viejo cancelado con `win._video_worker is worker`), `retire`, y si `_video_pending` arranca el último `start_async`. `on_done`/`on_error` mantienen guard de token y `retire` actual; en draft llaman `schedule_refine(win)` (no `start_async`); `on_error` limpia `_video_is_draft`/timer. `cancel(win)` incrementa token, limpia pending/timer/`_video_is_draft`, toma `_video_worker`, lo pone `None`, llama `request_cancel` y `retire`. `toggle(win)` al apagar llama `cancel(win)` y para timer. Añadir QTimer `_video_refine_timer` y `_video_pending` en `MainWindow.__init__`/`WindowState`; connect a `_on_video_refine_timeout`; métodos en MainWindow delegando a `video_controller`. En `window_assembly.close_event` parar `_video_refine_timer` y limpiar `_video_pending`. Llamar `vc.cancel(win)` en `project_flow._reset_common`, `clip_io.open_path`/`close_clip`, `image_flow.load_pil`, `export_flow_stills.run_export`/`_run_export_sync`, `batch_flow.run_batch`, `watch_flow.watch_start`.

- [ ] **Step 4: Ejecutar tests para ver pasar**

Run: `C:\venvs\dev\Scripts\python.exe -m pytest tests/test_motion_scheduler.py tests/test_ui_video.py tests/test_preview_draft.py tests/test_project.py tests/test_clip_session.py -q --no-cov`
Expected: PASS (actualizar fakes de `tests/test_ui_video.py` con `finished` y `request_cancel`/`requestInterruption`).

- [ ] **Step 5: Commit**

```bash
git add app/anim/frames.py app/ui/preview_worker.py app/ui/video_controller.py app/ui/main_window.py app/ui/window_state.py app/ui/window_preview.py app/ui/window_assembly.py app/ui/project_flow.py app/ui/clip_io.py app/ui/image_flow.py app/ui/export_flow_stills.py app/ui/batch_flow.py app/ui/watch_flow.py tests/test_motion_scheduler.py tests/test_ui_video.py
git commit -m "fix(motion): cancel stale workers, coalesce edits and refine on idle"
```

---

### Task 4: Preview fijo sin refinado automático a documento

**Files:**
- Modify: `app/ui/preview_controller.py`
- Modify: `app/ui/window_preview.py`, `app/ui/main_window.py`, `app/ui/window_assembly.py`
- Test: `tests/test_preview_refine.py` (reescribir al nuevo contrato), `tests/test_ui_video.py`

**Interfaces:**
- Consumes: `render_still`, `start_async`, `render_proxy_or_cpu`, `render_full_or_cpu`.
- Produces: `render_still`/`on_done` ya no llaman `schedule_refine`; se elimina la maquinaria `_refine_timer`/`_refine_worker` de `preview_controller`, `MainWindow` y `window_preview`; `Full` viewport y `_full_preview` mantienen su render actual; `preview_controller.cancel(win)` sigue limpiando preview worker/token.

- [ ] **Step 1: Reescribir tests al nuevo contrato (fallan)**

Sustituir `tests/test_preview_refine.py` por tests como:

```python
def test_live_proxy_does_not_schedule_document_refine(window, monkeypatch):
    from app.ui import preview_controller as pc
    window.src = Image.new("RGB", (1200, 800), (1, 2, 3))
    calls = []
    monkeypatch.setattr("app.ui.preview_controller.start_async", lambda w, **k: calls.append(k))
    pc.render_still(window)
    assert calls and calls[0]["draft"] is False
    assert not hasattr(window, "_refine_worker") or window._refine_worker is None

def test_full_viewport_and_full_preview_keep_full_render(window, monkeypatch):
    from app.ui import preview_controller as pc
    seen = []
    def fake_full(img, preset):
        seen.append((img.size, preset))
        return Image.new("RGB", (32, 32)), "CPU"
    monkeypatch.setattr("app.gpu.render_full_or_cpu", fake_full)
    window.src = Image.new("RGB", (32, 32))
    window.viewport_mode = "full"
    pc.render_still(window)
    window.viewport_mode = "live"
    window._full_preview = True
    pc.render_still(window)
    assert len(seen) == 2
```

Añadir test de F5/refresh en Live/Still llama proxy visible (no full) y `on_done` no arma timer de refine.

- [ ] **Step 2: Ejecutar tests para ver fallo**

Run: `C:\venvs\dev\Scripts\python.exe -m pytest tests/test_preview_refine.py -q --no-cov`
Expected: FAIL (contrato viejo / símbolos aún presentes).

- [ ] **Step 3: Implementar**

En `preview_controller.py`: eliminar `REFINE_IDLE_MS`, `schedule_refine`, `start_refine`, `_refine_stale`, `on_refine_done`, `on_refine_error`, `on_refine_worker_finished` y llamadas en `render_still`/`on_done`; conservar `render_still` proxy/full actual, `start_async`, `on_done`, `on_error`, `drain_pending`, `cancel`. En `window_preview.py` quitar imports/llamadas a `stop_refine`; en `main_window.py` quitar `_refine_timer`, `_start_refine`, `_on_refine_done/error/worker_finished` y atributos `_refine_worker`; en `window_assembly.close_event` quitar referencias a `_refine_timer`/`_refine_worker`; en `main_window`/`window_assembly` mantener parada de `_preview_timer`/`_video_timer`/`_clip_timer`. Actualizar status/labels si mencionan refine.

- [ ] **Step 4: Ejecutar tests para ver pasar**

Run: `C:\venvs\dev\Scripts\python.exe -m pytest tests/test_preview_refine.py tests/test_preview_draft.py tests/test_ui_render.py tests/test_ui_video.py -q --no-cov`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add app/ui/preview_controller.py app/ui/window_preview.py app/ui/main_window.py app/ui/window_assembly.py tests/test_preview_refine.py tests/test_ui_video.py
git commit -m "perf(preview): drop automatic document-size idle refine"
```

---

### Task 5: Caché de prefijos del stack FX (preview fijo y Motion)

**Files:**
- Modify: `app/fx_dispatch.py` (`FX_PARAM_FIELDS`)
- Modify: `app/services/render_service.py` (`preview_fx_cache`, `apply_stack_cached`, `clear_preview_caches`)
- Modify: `app/anim/frames.py` (`fx_cache=None` en `gif_frames`/`iter_plain_frames`)
- Modify: `app/ui/preview_worker.py` (`VideoWorker` pasa `fx_cache` solo preview)
- Test: `tests/test_preview_fx_cache.py` (nuevo)

**Interfaces:**
- Consumes: `APPLY`, `apply_fx`, `PreviewCache`, `normalize_stack`, `apply_stack`.
- Produces: `FX_PARAM_FIELDS: dict[str, tuple[str, ...]]` con claves exactamente iguales a `APPLY`; `preview_fx_cache() -> PreviewCache`; `apply_stack_cached(base: Image.Image, spec, base_key, cache=None) -> Image.Image`; `gif_frames(..., fx_cache=None)` / `iter_plain_frames(..., fx_cache=None)` usan `apply_stack_cached` solo si `fx_cache is not None`; exports/batch/CLI llaman sin `fx_cache` (`None`).

- [ ] **Step 1: Escribir tests que fallan**

Crear `tests/test_preview_fx_cache.py`:

```python
def test_fx_param_fields_covers_apply():
    from app.fx_dispatch import APPLY, FX_PARAM_FIELDS
    assert set(FX_PARAM_FIELDS) == set(APPLY)

def test_prefix_cache_reuses_unchanged_prefix_and_matches_bytes(monkeypatch):
    from PIL import Image
    from app import fx_dispatch
    from app.pipeline import RenderSpec, apply_stack
    from app.services.render_service import apply_stack_cached, preview_fx_cache
    base = Image.new("RGB", (32, 32), (90, 60, 120))
    spec1 = RenderSpec(fx_stack=[{"id": "vignette", "enabled": True},
                                 {"id": "grain", "enabled": True}],
                       vignette=30.0, grain=10.0)
    spec2 = RenderSpec(fx_stack=spec1.fx_stack, vignette=30.0, grain=25.0)
    calls = []
    orig = fx_dispatch.apply_fx
    def wrapped(spec, img, fid):
        calls.append(fid)
        return orig(spec, img, fid)
    monkeypatch.setattr(fx_dispatch, "apply_fx", wrapped)
    cache = preview_fx_cache()
    cache.clear()
    out1 = apply_stack_cached(base, spec1, "base-key", cache)
    assert calls == ["vignette", "grain"]
    calls.clear()
    out2 = apply_stack_cached(base, spec2, "base-key", cache)
    assert calls == ["grain"]
    assert out2.tobytes() == apply_stack(base, spec2).tobytes()

def test_clear_preview_caches_busts_fx_prefix_cache():
    ...  # dos llamadas, clear_preview_caches(), vuelve a ejecutar vignette

def test_motion_worker_uses_preview_fx_cache_but_default_is_none(monkeypatch):
    ...  # monkeypatch app.gif.gif_frames para capturar fx_cache; VideoWorker -> no None;
         # gif_frames(..., fx_cache=None) no llama apply_stack_cached
```

- [ ] **Step 2: Ejecutar tests para ver fallo**

Run: `C:\venvs\dev\Scripts\python.exe -m pytest tests/test_preview_fx_cache.py -q --no-cov`
Expected: FAIL (símbolos ausentes).

- [ ] **Step 3: Implementar**

En `fx_dispatch.py` definir `FX_PARAM_FIELDS` con los campos que lee cada efecto: `split_tone: ("split_tone",)`, `fade`, `gradient_map: ("gradient_stops",)`, `glow: ("glow_radius","glow_intensity","glow_threshold")`, `grain: ("grain","grain_seed","grain_shadows")`, `halftone: ("halftone","halftone_shape")`, `dust: ("dust","dust_seed")`, `vignette`, `scanlines`, `grille`, `border: ("border","border_color")`, `letterbox`, `chroma: ("glitch_chroma",)`, `slice: ("glitch_slice_bands","glitch_slice_max","glitch_slice_seed")`, `pixelsort: ("pixelsort","pixelsort_seed")`, `wave: ("wave","wave_seed")`, `mosh: ("mosh","mosh_mode","mosh_seed","mosh_size")`, `jpeg`, `post_blur`, `post_sharpen`, `pasteup: ("paste_mode","paste_opacity","paste_blend","paste_seed")` (verificar `fx_dispatch.py` en implementación; si algún efecto lee otro campo, añadirlo).
En `render_service.py`: `_FX_CACHE = PreviewCache(8)`, `preview_fx_cache() -> _FX_CACHE`, `clear_preview_caches()` lo limpia; implementar `apply_stack_cached`: `normalize_stack(spec.fx_stack)`, recorrer entradas activas, clave `(base_key, prefix_key)` donde `prefix_key` es tupla de `(fid, tuple((campo, repr(getattr(spec, campo, None))) for campo in FX_PARAM_FIELDS[fid]))`; en hit `out = hit.copy()`, en miss llamar `fx_dispatch.apply_fx(spec, out, fid)` **vía módulo** (para que monkeypatch de test cuente) y guardar `out` en cache; si cache es None usar `pipeline.apply_stack`. `render_preview_small` llama `apply_stack_cached(base, spec, key)`; `clear_preview_caches` limpia `_FX_CACHE`. En `anim/frames.py`: parámetro opcional `fx_cache=None` propagado; en `iter_plain_frames` reemplazar `apply_stack` por `apply_stack_cached` solo cuando `fx_cache is not None`; no usar en dissolve/morph. En `VideoWorker.work` pasar `fx_cache=preview_fx_cache()` a `_gif_frames` (solo preview; exports no pasan).

- [ ] **Step 4: Ejecutar tests para ver pasar**

Run: `C:\venvs\dev\Scripts\python.exe -m pytest tests/test_preview_fx_cache.py tests/test_preview.py tests/test_preview_draft.py tests/test_ui_video.py -q --no-cov`
Expected: PASS; `tests/reference_hashes.json` intacto.

- [ ] **Step 5: Commit**

```bash
git add app/fx_dispatch.py app/services/render_service.py app/anim/frames.py app/ui/preview_worker.py tests/test_preview_fx_cache.py
git commit -m "perf(preview): cache FX stack prefixes for still and Motion previews"
```

---

### Task 6: Micro-optimizaciones byte-idénticas (vignette/grain/sheen + grids Ink)

**Files:**
- Modify: `app/fx.py`
- Modify: `app/anim/frames.py` (`_sheen` in-place)
- Modify: `app/liquid_ink.py`
- Test: `tests/test_fx.py`, `tests/test_liquid.py`

**Interfaces:**
- Consumes: `ensure_rgb`; numpy/PIL actuales.
- Produces: `apply_vignette` usa `_vignette_mask(h, w, strength)` cacheada (LRU ≤4, `threading.Lock`, máscara float32 read-only) con la misma fórmula; `apply_grain`/`_sheen`/`sheen_sweep`/`apply_scanlines`/`scanlines_roll` usan operaciones in-place equivalentes (`arr += noise`, `np.clip(..., out=arr)`, `arr *= mask/lift`); `liquid_ink._grids(h, w) -> tuple[np.ndarray, np.ndarray]` y `_deform_edge(h, w)` cacheadas (≤4 entradas, read-only, limpiadas por `_reset_state_cache()`).

- [ ] **Step 1: Escribir tests de paridad que fallan/piden caché**

En `tests/test_fx.py` añadir referencias numpy con la fórmula actual y comparar bytes:

```python
def test_vignette_cache_matches_reference_bytes():
    from app import fx as F
    import numpy as np
    from PIL import Image
    img = Image.new("RGB", (37, 23), (90, 60, 120))
    out = F.apply_vignette(img, strength=60)
    arr = np.asarray(F.ensure_rgb(img), dtype=np.float32)
    h, w = arr.shape[:2]
    ys, xs = np.mgrid[0:h, 0:w].astype(np.float32)
    dx = (xs - w / 2.0) / (w / 2.0); dy = (ys - h / 2.0) / (h / 2.0)
    d = np.sqrt(dx * dx + dy * dy) / np.sqrt(2.0)
    mask = 1.0 - np.clip(d, 0.0, 1.0) ** 2 * 0.60
    ref = Image.fromarray(np.clip(arr * mask[..., None], 0, 255).astype(np.uint8))
    assert out.tobytes() == ref.tobytes()
```

Añadir equivalentes para `apply_grain` (`rng.uniform(-12,12,arr.shape).astype(np.float32)`), `_sheen`/`sheen_sweep` y `apply_scanlines`/`scanlines_roll`, y en `tests/test_liquid.py`:

```python
def test_liquid_ink_byte_identical_with_grid_cache():
    from app import liquid_ink as li
    from PIL import Image
    img = Image.new("RGB", (32, 24), (90, 60, 120))
    li._reset_state_cache()
    a = li.liquid_ink(img, 0.5, seed=7, progress=None)
    li._reset_state_cache()
    b = li.liquid_ink(img, 0.5, seed=7, progress=None)
    assert a.tobytes() == b.tobytes()
```

- [ ] **Step 2: Ejecutar tests para ver fallo (si pruebas de caché/API)**

Run: `C:\venvs\dev\Scripts\python.exe -m pytest tests/test_fx.py tests/test_liquid.py -q --no-cov -k "vignette or grain or sheen or grid_cache"`
Expected: los de paridad pueden pasar ya; los que comprueben `_vignette_mask`/`_grids`/`_deform_edge` fallan hasta implementar (añadir asserts de reutilización/read-only en los tests).

- [ ] **Step 3: Implementar cache/in-place**

`app/fx.py`: importar `threading`; `_VIGNETTE_MASKS: dict[tuple[int,int,float], np.ndarray] = {}`, `_MASK_LOCK`; `_vignette_mask(h,w,strength)` devuelve máscara cacheada con `np.mgrid`/fórmula actual, `setflags(write=False)`, evicción FIFO ≤4; `apply_vignette` usa la máscara, multiplica y hace `np.clip(..., out=out)` + `astype(np.uint8)`. `apply_grain`: `arr = np.asarray(ensure_rgb(img), dtype=np.float32)`; `noise = rng.uniform(...).astype(np.float32)`; `arr += noise`; `np.clip(arr, 0, 255, out=arr)`; `Image.fromarray(arr.astype(np.uint8))`. `sheen_sweep`/`apply_scanlines`/`scanlines_roll`: mismas operaciones in-place (`arr *= ...`, `np.clip(..., out=arr)`, `astype`). En `anim/frames.py::_sheen` igual in-place.
`liquid_ink.py`: `_GRID_CACHE` + lock para `_grids(h,w)` con arrays `np.mgrid[0:h,0:w].astype(np.float32)` read-only, FIFO ≤4; `_EDGE_CACHE` para `_deform_edge(h,w)`; `_bake` usa `_grids(dh,dw)`/`_grids(vh,vw)`; `_reset_state_cache` limpia ambos caches.

- [ ] **Step 4: Ejecutar tests para ver pasar**

Run: `C:\venvs\dev\Scripts\python.exe -m pytest tests/test_fx.py tests/test_liquid.py tests/test_dither.py tests/test_anim.py -q --no-cov`
Expected: PASS; `python -m pytest tests -q --no-cov -k reference_hash` (o test de hashes) sigue verde.

- [ ] **Step 5: Commit**

```bash
git add app/fx.py app/anim/frames.py app/liquid_ink.py tests/test_fx.py tests/test_liquid.py
git commit -m "perf(engine): cache FX masks and ink grids, remove extra copies"
```

---

### Task 7: Vídeo: filmstrip en lote y lector persistente

**Files:**
- Modify: `app/clip_read.py` (`read_mp4_indices`, `iter_mp4_frames`)
- Modify: `app/clip_session.py` (`session_frames_at`)
- Modify: `app/clip_read.py::iter_source_frames` (usar `iter_mp4_frames` para MP4)
- Test: `tests/test_clip_session.py`, `tests/test_clip.py`

**Interfaces:**
- Consumes: `_probe_meta`, `_proxy_dims`, `_fit_proxy`, `_clamp_fps`, `_hidden_console`, `iio2.get_reader`.
- Produces: `read_mp4_indices(path, indices, max_side=CLIP_PROXY_SIDE, fps=None) -> list[Image.Image]` (índices no negativos ordenados/únicos, una sola apertura de reader); `iter_mp4_frames(path, max_frames=LONG_MP4_MAX_FRAMES, proxy_side=CLIP_PROXY_SIDE, start_s=0.0)` generador con un solo reader; `session_frames_at(session, indices)` agrupa para proxy con `read_mp4_indices` y conserva orden/duplicados/clampeo; `iter_source_frames` usa `iter_mp4_frames` para MP4.

- [ ] **Step 1: Escribir tests que fallan**

En `tests/test_clip_session.py` añadir test de lote con `clip200`:

```python
def test_session_frames_at_batch_matches_single_and_uses_one_reader(clip200, tmp_path, monkeypatch):
    from app.clip_session import open_clip_session, session_frame, session_frames_at
    import imageio.v2 as iio2
    s = open_clip_session(clip200, cache_dir=tmp_path / "proxies")
    idxs = [3, 20, 50, 50, 160, 195, -4, 999]
    expected = [session_frame(s, i).tobytes() for i in idxs]
    assert session_frames_at(s, []) == []
    calls = {"n": 0}
    orig = iio2.get_reader
    def counted(*a, **k):
        calls["n"] += 1
        return orig(*a, **k)
    monkeypatch.setattr(iio2, "get_reader", counted)
    got = session_frames_at(s, idxs)
    assert [f.tobytes() for f in got] == expected
    assert calls["n"] == 1
```

En `tests/test_clip.py` añadir test de `iter_source_frames` MP4 con un solo reader comparando bytes con `_read_mp4` (patrón de `test_mp4_windows_are_contiguous`), y caso `start_s`.

- [ ] **Step 2: Ejecutar tests para ver fallo**

Run: `C:\venvs\dev\Scripts\python.exe -m pytest tests/test_clip_session.py tests/test_clip.py -q --no-cov -k "batch or single_reader or iter_source_frames_mp4"`
Expected: FAIL (funciones ausentes / más de una apertura).

- [ ] **Step 3: Implementar**

En `clip_read.py` implementar `read_mp4_indices` con una sola llamada a `iio2.get_reader` usando `output_params` con `-vf fps={norm},select='eq(n\\,i0)+...'` (índices únicos ordenados) y `size=(pw,ph)` como `_read_mp4`; devolver `Image.fromarray(arr).convert("RGB")` con `_fit_proxy` (mismo pipeline de píxeles que `_read_mp4`); cerrar reader en `finally`. Implementar `iter_mp4_frames` como generador que replica la configuración de `_read_mp4` (probe meta, `norm`, `input_params -ss`, `size`, fallback de reader) pero hace `yield` por frame, parando en `max_frames` y cerrando reader. En `clip_session.session_frames_at`: clampear cada índice; si `not session.is_proxy` mantener camino actual; si proxy, únicos ordenados → `read_mp4_indices(session.read_path, unique, session.proxy_side, session.fps)` → reconstruir lista en orden original (duplicados incluidos). En `iter_source_frames`, para MP4 usar `iter_mp4_frames(p, cap, side, start)` en un bucle con contador `produced`/cap; mantener GIF/WebP igual.

- [ ] **Step 4: Ejecutar tests para ver pasar**

Run: `C:\venvs\dev\Scripts\python.exe -m pytest tests/test_clip_session.py tests/test_clip.py tests/test_motion.py tests/test_ui_clip.py -q --no-cov`
Expected: PASS; bytes de frames/GIF/MP4 por defecto intactos.

- [ ] **Step 5: Commit**

```bash
git add app/clip_read.py app/clip_session.py tests/test_clip_session.py tests/test_clip.py
git commit -m "perf(video): batch filmstrip reads and stream MP4 with one reader"
```

---

### Task 8: Evaluar render de frames en paralelo (spike con decisión GO/NO-GO)

**Files:**
- Modify: `docs/perf/BASELINE.md` (sección de decisión)
- Create (temporal, no commit): script/medición local de 12 frames pesados con `ThreadPoolExecutor(max_workers=4)` vs serial y `ProcessPoolExecutor` si aplica.

**Interfaces:**
- Consumes: `render_spec`/`iter_plain_frames` existentes; `preset` pesado de Task 1.
- Produces: decisión documentada en `BASELINE.md`: GO solo si mediana de 12 frames a 640px mejora ≥20% y los bytes son idénticos; si GO, se implementa en un plan de seguimiento (no en este plan); si NO-GO, se deja serial documentado.

- [ ] **Step 1: Medir serial vs paralelo con paridad**

Script temporal en `F:\TEMP\temp\opencode\` que genere 12 frames con `Preset(heavy)` a 640px, mida serial y con `ThreadPoolExecutor(max_workers=4)` preservando orden, compare `tobytes()` de cada frame y registre tiempos/mediana y memoria aproximada.

- [ ] **Step 2: Documentar decisión**

Añadir en `docs/perf/BASELINE.md` “Parallel frame render evaluation (2026-12-22)” con tiempos serial/paralelo, paridad y veredicto GO/NO-GO; sin cambios de producto si NO-GO.

- [ ] **Step 3: Commit**

```bash
git add docs/perf/BASELINE.md
git commit -m "docs(perf): decide parallel frame render with measured parity"
```

---

### Task 9: Cierre, mediciones finales y gates completos

**Files:**
- Modify: `docs/perf/BASELINE.md`
- Test: suite completa / subsets de `docs/TEST_MAP.md`

**Interfaces:**
- Consumes: todo lo anterior.
- Produces: baseline “after” con los mismos casos de Task 1 y verificación de gates.

- [ ] **Step 1: Re-ejecutar benchmark de interacción**

Run: `C:\venvs\dev\Scripts\python.exe tools/bench/bench.py --interaction --json F:\TEMP\temp\opencode\after.json`
Anotar en `BASELINE.md` la tabla antes/después (preview normal/pesado, draft 4f@320, Motion mix/both, filmstrip 10 thumbs).

- [ ] **Step 2: Verificar hashes intactos**

Run: `git diff --exit-code -- tests/reference_hashes.json`
Expected: exit 0 (sin cambios).

- [ ] **Step 3: Ejecutar gate de tests y lint**

Run:
`C:\venvs\dev\Scripts\python.exe -m pytest tests -m "not slow" -n 4 -q --no-cov`
`C:\venvs\dev\Scripts\python.exe -m flake8 app tests --max-line-length=120`
Expected: todo PASS / sin salida de flake8. Si hay fallos de tests lentos de UI, ejecutar el subset de `docs/TEST_MAP.md` afectado (preview/anim/clip/export) y corregir antes de commit.

- [ ] **Step 4: Commit**

```bash
git add docs/perf/BASELINE.md
git commit -m "docs(perf): record interaction improvements and verification"
```
