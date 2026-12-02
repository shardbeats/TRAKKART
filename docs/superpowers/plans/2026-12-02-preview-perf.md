# Preview rápido (A+B+C por fases) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Still y preview de vídeo se sienten instantáneos (draft <100 ms, ticks de slider sin re-trabajo) sin cambiar un píxel del export.

**Architecture:** Tres fases independientes y commiteables: A cachea lo repetido en still (downscale + QImage, clave por contenido); B pinta un draft 360p (primeros 6f) y refina detrás con los tokens ya existentes; C saca del loop por-frame lo invariante (prefijo canvas→grade→paleta + grilla de sheen) y acelera el hue con njit bit-identical.

**Tech Stack:** Python, Pillow, numpy, numba (ya dep), PySide6, moderngl (intacto).

**Spec:** `docs/superpowers/specs/2026-12-02-preview-perf-design.md`

## Global Constraints

- Offline, sin deps nuevas; Pillow+numpy (+ffmpeg donde vídeo ya usa).
- Export behavior intacto: A y B no tocan píxeles; C optimiza el iterador compartido in-place con pines byte-identical (el código se toca, el comportamiento del export no cambia).
- El draft nunca se presenta como final (badge hasta el refine).
- Tests con `$env:QT_QPA_PLATFORM='offscreen'`, `C:\venvs\dev\Scripts\python.exe -m pytest -p no:cacheprovider --no-cov`; flake8 `--max-line-length=120` en cada task.
- Docs/commits en español; `git add` explícito; no commitear `.superpowers/`.
- venv `C:\venvs\dev`; intérprete `C:\venvs\dev\Scripts\python.exe`.

## Review Focus

- Colisión de la clave por muestreo (dos imágenes distintas, mismo tamaño y mismos 256 samples) → preview stale. Test en Task A (`test_downscale_cache_key_distinguishes_recolor`).
- Draft que nunca refina (refine con error) → badge "draft" eterno sin salida. Test en Task B2 (`test_draft_badge_clears_or_errors_honest`).
- Clip largo (900f): el refine sigue tardando segundos → la UI debe seguir respondiendo y el stale descartarse. Test en Task B2 (`test_long_refine_stays_cancellable`).
- Paridad float32 del kernel njit (`%`, división, `astype(int32)`) → 1 bit distinto rompe el export. Test en Task C2 (`test_hue_njit_byte_identical`, varios grados + imagen aleatoria).
- Cambio del default de proxy sorprende a usuarios/tests que pinean el combo. Test en Task B1 (`test_proxy_combo_lists_draft_first`) + actualizar pines afectados.

---

### Task A: caché de downscale + QImage en still

**Files:**
- Modify: `app/services/render_service.py`
- Modify: `app/ui/qt_image.py`
- Modify: `app/ui/preview_worker.py` (una línea: `pil_to_qimage` → cached)
- Test: `tests/test_preview_perf.py` (nuevo)

**Interfaces:**
- Consumes: nada (primera task).
- Produces: `_downscale_cache_key(img, max_side) -> tuple` y `downscale_for_preview` con hit por contenido (mismo objeto en hit); `pil_to_qimage_cached(img) -> QImage` con hit de 1 entrada (mismo objeto en hit).

- [ ] **Step 1: Write the failing test**

```python
def test_downscale_cache_hits_and_matches():
    from PIL import Image
    from app.services import render_service as _rs
    src = Image.new("RGB", (1920, 1080), (90, 40, 140))
    _rs._DOWNSCALE_CACHE.clear()
    a, fa = _rs.downscale_for_preview(src, 640)
    b, fb = _rs.downscale_for_preview(src.copy(), 640)  # copia: otro objeto, mismo contenido
    assert a is b and fa == fb  # hit por contenido, no por identidad
    ref = src.resize((640, 360), Image.BICUBIC)
    assert list(a.getdata()) == list(ref.getdata())

def test_downscale_cache_key_distinguishes_recolor():
    from PIL import Image
    from app.services.render_service import _downscale_cache_key as key
    red = Image.new("RGB", (64, 64), (200, 10, 10))
    blue = Image.new("RGB", (64, 64), (10, 10, 200))
    assert key(red, 640) != key(blue, 640)

def test_qimage_cached_hits():
    from PIL import Image
    from app.ui.qt_image import pil_to_qimage_cached as conv
    a = Image.new("RGB", (64, 64), (10, 20, 30))
    assert conv(a) is conv(a.copy())
```

- [ ] **Step 2: Run test to verify it fails**

Run: `$env:QT_QPA_PLATFORM='offscreen'; C:\venvs\dev\Scripts\python.exe -m pytest tests/test_preview_perf.py -q -p no:cacheprovider --no-cov`
Expected: FAIL (nombres no existen).

- [ ] **Step 3: Implement `_downscale_cache_key(img, max_side)` + caché (máx 4 entradas, evict oldest) en `app/services/render_service.py`; `pil_to_qimage_cached(img)` + caché de 1 entrada en `app/ui/qt_image.py`; usa la variante cached en `PreviewWorker.work`**

Clave = `(img.size, img.mode, max_side, tuple de 256 píxeles muestreados uniformes)`. Mismo contenido → mismo downscale (correcto aunque colisione: a igual contenido, igual resultado; el test de recolor pincha lo contrario).

- [ ] **Step 4: Run tests to verify they pass**

Run: `$env:QT_QPA_PLATFORM='offscreen'; C:\venvs\dev\Scripts\python.exe -m pytest tests/test_preview_perf.py tests/test_gif.py tests/test_motion.py -q -p no:cacheprovider --no-cov`
Expected: PASS (paridad: los tests de gif/motion existentes no se mueven un píxel).

- [ ] **Step 5: flake8 + Commit**

Run: `C:\venvs\dev\Scripts\flake8 --max-line-length=120 app/services/render_service.py app/ui/qt_image.py app/ui/preview_worker.py tests/test_preview_perf.py`
```bash
git add app/services/render_service.py app/ui/qt_image.py app/ui/preview_worker.py tests/test_preview_perf.py
git commit -m "perf(preview): cachea downscale + QImage por contenido (still)"
```

### Task B1: proxy Draft 360p (plomería)

**Files:**
- Modify: `app/ui/video_controller.py` (`PROXY_SIDES`)
- Modify: `app/ui/panels/animate.py` (combo items + default)
- Test: `tests/test_ui_video.py` (añadir)

**Interfaces:**
- Consumes: nada de Task A.
- Produces: `PROXY_SIDES["Draft 360p"] == 360`; `preview_size(win) == 360` con el combo en Draft; combo lista Draft primero y defaultea a él (solo display, export intacto).

- [ ] **Step 1: Write the failing test**

```python
def test_proxy_combo_lists_draft_first(window):
    items = [window.cmb_video_proxy.itemText(i) for i in range(window.cmb_video_proxy.count())]
    assert items[0] == "Draft 360p"
    assert window.cmb_video_proxy.currentText() == "Draft 360p"

def test_preview_size_draft_360(window):
    from app.ui.video_controller import preview_size
    assert preview_size(window) == 360
```

- [ ] **Step 2: Run test to verify it fails**

Run: `$env:QT_QPA_PLATFORM='offscreen'; C:\venvs\dev\Scripts\python.exe -m pytest tests/test_ui_video.py -q -p no:cacheprovider --no-cov -k "draft"`
Expected: FAIL.

- [ ] **Step 3: Implement `PROXY_SIDES = {"Draft 360p": 360, "Draft 720p": 720, "HD 1080p": 1080}` en `app/ui/video_controller.py`; combo + default en `app/ui/panels/animate.py:190-192`; actualiza pines afectados que listen el combo**

Solo display del preview; `export_full` y presets ni se tocan.

- [ ] **Step 4: Run tests to verify they pass**

Run: `$env:QT_QPA_PLATFORM='offscreen'; C:\venvs\dev\Scripts\python.exe -m pytest tests/test_ui_video.py tests/test_layout.py -q -p no:cacheprovider --no-cov`
Expected: PASS (layout budget 480px: el combo no crece; si el texto ensancha la fila, el budget manda y se acorta el label, no la fila).

- [ ] **Step 5: flake8 + Commit**

Run: `C:\venvs\dev\Scripts\flake8 --max-line-length=120 app/ui/video_controller.py app/ui/panels/animate.py tests/test_ui_video.py`
```bash
git add app/ui/video_controller.py app/ui/panels/animate.py tests/test_ui_video.py
git commit -m "perf(preview): proxy Draft 360p por defecto (solo display)"
```

### Task B2: draft-first en VideoWorker + badge

**Files:**
- Modify: `app/ui/preview_worker.py` (`VideoWorker`)
- Modify: `app/ui/video_controller.py` (`start_async`, `on_done`, flag `_video_is_draft`)
- Test: `tests/test_ui_video.py` (añadir; renders reales chicos, 64px)

**Interfaces:**
- Consumes: `preview_size()` de Task B1 (el refine usa el proxy vigente).
- Produces: flujo draft→refine con tokens; título con "· draft" hasta el refine; `win._video_is_draft: bool`.

- [ ] **Step 1: Write the failing test**

```python
def test_draft_paints_first_then_refine(window):
    # worker draft: 6f a 360; refine: cuenta spec al proxy vigente
    assert window._video_is_draft is True  # tras pintar el draft
    assert "draft" in window.lbl_res_title.text()
    # tras el refine:
    assert window._video_is_draft is False
    assert "draft" not in window.lbl_res_title.text()

def test_draft_badge_clears_or_errors_honest(window):
    # si el refine falla, el badge no queda eterno: hay status de error
    assert "draft" not in window.lbl_res_title.text() or "error" in window.lbl_status.text().lower()

def test_long_refine_stays_cancellable(window):
    # con un refine stale en vuelo, un token nuevo lo descarta sin tocar frames
    from app.ui import video_controller as _vc
    window._video_frames = ["OLD"]
    window._video_token = 7
    _vc.on_done(window, ["STALE"], token=6)
    assert window._video_frames == ["OLD"]
```

- [ ] **Step 2: Run test to verify it fails**

Run: `$env:QT_QPA_PLATFORM='offscreen'; C:\venvs\dev\Scripts\python.exe -m pytest tests/test_ui_video.py -q -p no:cacheprovider --no-cov -k "draft"`
Expected: FAIL (`_video_is_draft` no existe).

- [ ] **Step 3: Implement `VideoWorker(..., draft_frames: int = 0, draft_side: int = 360)`; `start_async` en dos etapas (draft primeros 6f a 360 → pinta + flag; refine cuenta spec completa al proxy con token nuevo); `on_done` distingue por flag para el badge**

El stale se descarta con los tokens ya existentes; sin hilos nuevos ni señales nuevas (reusa `finished_ok`).

- [ ] **Step 4: Run tests to verify they pass**

Run: `$env:QT_QPA_PLATFORM='offscreen'; C:\venvs\dev\Scripts\python.exe -m pytest tests/test_ui_video.py tests/test_ui_render.py -q -p no:cacheprovider --no-cov`
Expected: PASS.

- [ ] **Step 5: flake8 + Commit**

Run: `C:\venvs\dev\Scripts\flake8 --max-line-length=120 app/ui/preview_worker.py app/ui/video_controller.py tests/test_ui_video.py`
```bash
git add app/ui/preview_worker.py app/ui/video_controller.py tests/test_ui_video.py
git commit -m "perf(preview): draft 360p primero, refine detrás (badge honesto)"`
```

### Task C1: hoist del prefijo invariante en `iter_plain_frames`

**Files:**
- Modify: `app/anim/frames.py` (`iter_plain_frames`, `_one`)
- Test: `tests/test_gif.py` (añadir pines de conteo + paridad)

**Interfaces:**
- Consumes: nada de A/B (mismo iterador que el export usa; por eso los pines son de conteo, no de valores).
- Produces: `_one(i)` reutiliza prefijo (canvas + grade + paleta) y grilla `d` de sheen computados una vez por llamada; salida byte-identical.

- [ ] **Step 1: Write the failing test**

```python
def test_plain_prefix_reused_once_per_call(monkeypatch):
    from PIL import Image
    import app.anim.frames as _f
    from app.gif import gif_frames
    from app.presets import Preset
    tiny = Image.new("RGB", (64, 64), (10, 20, 30))
    calls = {"canvas": 0}
    real_canvas = _f._canvas_a
    def counting(img, preset, side):
        calls["canvas"] += 1
        return real_canvas(img, preset, side)
    monkeypatch.setattr(_f, "_canvas_a", counting)
    gif_frames(tiny, Preset(name="t", method="bayer4", palette="SLIME"),
               frames=6, mode="both", max_side=64)
    assert calls["canvas"] == 1

def test_both_mix_deterministic_two_sizes():
    from PIL import Image
    from app.gif import gif_frames
    from app.presets import Preset
    tiny = Image.new("RGB", (64, 64), (90, 40, 140))
    p = Preset(name="t", method="bayer4", palette="SLIME")
    for mode in ("both", "mix"):
        for side in (64, 128):
            a = gif_frames(tiny, p, frames=6, mode=mode, max_side=side)
            b = gif_frames(tiny, p, frames=6, mode=mode, max_side=side)
            assert [x.tobytes() for x in a] == [x.tobytes() for x in b]
```

- [ ] **Step 2: Run test to verify it fails**

Run: `$env:QT_QPA_PLATFORM='offscreen'; C:\venvs\dev\Scripts\python.exe -m pytest tests/test_gif.py -q -p no:cacheprovider --no-cov -k "prefix_reused or deterministic_two"`
Expected: FAIL (conteo >1 hoy).

- [ ] **Step 3: Implement prefijo una vez por llamada en `iter_plain_frames` (canvas + grade + paleta + grilla `d` de sheen); `_one(i)` solo aplica lo que varía (drift/liquid/hue/phase/dither/sheen-lift)**

Mismas funciones, menos llamadas: la salida es idéntica por construcción; el test de conteo lo prueba.

- [ ] **Step 4: Run tests to verify they pass**

Run: `$env:QT_QPA_PLATFORM='offscreen'; C:\venvs\dev\Scripts\python.exe -m pytest tests/test_gif.py tests/test_motion.py tests/test_spotify_exact.py -q -p no:cacheprovider --no-cov`
Expected: PASS (byte-identical: ningún pin existente se mueve).

- [ ] **Step 5: flake8 + Commit**

Run: `C:\venvs\dev\Scripts\flake8 --max-line-length=120 app/anim/frames.py tests/test_gif.py`
```bash
git add app/anim/frames.py tests/test_gif.py
git commit -m "perf(anim): hoist del prefijo invariante por llamada (identical)"`
```

### Task C2: kernel hue njit byte-identical

**Files:**
- Modify: `app/fx.py` (`apply_hue`: usa kernel njit si numba, si no numpy actual)
- Test: `tests/test_fx_hue.py` (nuevo; o pines en test existente si ya hay archivo de fx)

**Interfaces:**
- Consumes: prefijo de Task C1 (menos presión sobre el resto, el hue queda como dominante).
- Produces: `apply_hue(img, degrees)` mismo bytes, ~10x menos tiempo en 720px; fallback numpy sin numba.

- [ ] **Step 1: Write the failing test**

```python
def test_hue_njit_byte_identical():
    import numpy as _np
    from PIL import Image
    from app.fx import apply_hue, _apply_hue_numpy
    rnd = _np.random.RandomState(0)
    img = Image.fromarray((rnd.rand(128, 128, 3) * 255).astype("uint8"))
    for deg in (0.0, 14.0, 90.0, 180.0, 359.9, -45.0):
        assert apply_hue(img, deg).tobytes() == _apply_hue_numpy(img, deg).tobytes()

def test_hue_fallback_without_numba(monkeypatch):
    import numpy as _np
    from PIL import Image
    import app.accelerate as _a
    from app.fx import apply_hue, _apply_hue_numpy
    img = Image.fromarray((_np.random.RandomState(1).rand(32, 32, 3) * 255).astype("uint8"))
    monkeypatch.setattr(_a, "_NUMBA", False)
    assert apply_hue(img, 37.0).tobytes() == _apply_hue_numpy(img, 37.0).tobytes()
```

- [ ] **Step 2: Run test to verify it fails**

Run: `C:\venvs\dev\Scripts\python.exe -m pytest tests/test_fx_hue.py -q -p no:cacheprovider --no-cov`
Expected: FAIL (`_apply_hue_numpy` no existe: hoy el cuerpo es el numpy).

- [ ] **Step 3: Implement: renombra el cuerpo actual a `_apply_hue_numpy(img, degrees)`; `apply_hue` despacha a kernel njit (single-pass por píxel, misma aritmética float32 y mismo orden) cuando `has_numba()`, si no al numpy**

Si el pin byte-identical muerde en algún grado, NO se relaja el test: se ajusta el kernel hasta que pase; si no hay forma, C2 se revierte y C1 queda como ganancia (decisión documentada en el commit, no test debilitado).

- [ ] **Step 4: Run tests to verify they pass**

Run: `$env:QT_QPA_PLATFORM='offscreen'; C:\venvs\dev\Scripts\python.exe -m pytest tests/test_fx_hue.py tests/test_gif.py tests/test_motion.py -q -p no:cacheprovider --no-cov`
Expected: PASS.

- [ ] **Step 5: Medir, flake8 + Commit**

Run: `C:\venvs\dev\Scripts\python.exe F:/TEMP/temp/opencode/prof_video.py` y anota el antes/después de `both 6f@720` en el mensaje del commit.
Run: `C:\venvs\dev\Scripts\flake8 --max-line-length=120 app/fx.py tests/test_fx_hue.py`
```bash
git add app/fx.py tests/test_fx_hue.py
git commit -m "perf(fx): kernel hue njit byte-identical (both 6f@720: Xms -> Yms)"`
```

### Task D (cierre): puerta completa + docs + push

**Files:**
- Modify: `MANUAL.md`, `QA.md`, `CHANGELOG.md` (una línea por fase, español)

**Interfaces:**
- Consumes: A+B+C commiteados.
- Produces: `main` en sync con `origin/main`, puerta verde registrada.

- [ ] **Step 1: Puerta completa**

Run: `$env:QT_QPA_PLATFORM='offscreen'; C:\venvs\dev\Scripts\python.exe -m pytest tests -m 'not slow' -n auto -q -p no:cacheprovider --no-cov` → EXIT 0; `tools/fuzz_presets.py --cases 120 --seed 7` → 120 ok; `flake8` trackeados → 0.

- [ ] **Step 2: Docs (una línea por fase) + Commit + Push**

```bash
git add MANUAL.md QA.md CHANGELOG.md
git commit -m "docs(preview): A+B+C + puerta verde"
git push origin main
```
