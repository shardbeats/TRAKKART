# Pausa arriba + warp al final Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Pausa accesible junto al timeline + la geometría del warp siempre visible sobre goo/caustic.

**Architecture:** Botón espejo en `_video_bar` con helper de sincronía en `video_controller` (sin duplicar lógica); bloque warp movido tras caustic en `render_spec` (código idéntico, solo orden).

**Tech Stack:** Python, PySide6, numpy, Pillow, pytest, flake8.

**Spec:** decisiones del dueño en conversación (opción A pausa; warp-last por saturación del goo medida 59%).

## Global Constraints
- Offline, determinista; loop-perfect; still = pico; `0 = off`.
- Rama `main`; venv `C:\venvs\dev`; pytest con `-p no:cacheprovider --no-cov`; UI tests con `$env:QT_QPA_PLATFORM='offscreen'`; flake8 `--max-line-length=120` limpio (solo ficheros trackeados: el scratch ignorado `tools/make_slideshow.py` no cuenta).
- Docs/commits en español; `git add` explícito.
- Sin duplicar lógica: un helper sincroniza ambos botones; el bloque warp se mueve, no se copia.

## Review Focus
- Clip footage activo: el botón de arriba no hace nada (mismo guard que el panel) → pin Task 1.
- Ventana sin video bar construida (tests viejos): helper tolera widget ausente → pin Task 1 (ventana mínima sin el botón no rompe `playpause`).
- Recetas de un solo efecto: byte-idénticas tras el reorden → las cubre el suite existente (goldens + joints), puerta final.
- Recetas viejas sin claves drift/twist con warp+goo: defaults 1.0, solo cambia el orden → pin golden Task 2.
- `twist_seed` por frame + warp-last: el hook pasa `twist_seed` igual tras mover el bloque → pin Task 2 (preset random + stacked golden difiere de old-order).

---

### Task 1: Botón pausa junto al timeline

**Files:**
- Modify: `app/ui/window_assembly.py` (botón en `_video_bar`), `app/ui/video_controller.py` (helper + 3 usos), `app/ui/panels/animate.py` (nada: el botón del panel queda)
- Test: `tests/test_ui_video.py`

**Interfaces:**
- Consumes: `win._on_video_playpause` slot (existe), `_video_bar` layout (existe).
- Produces: `win.btn_video_play_top: QPushButton`; `_sync_play_ui(win)` en `video_controller`.

- [ ] **Step 1: Write the failing tests** (añadir a `tests/test_ui_video.py`):
```python
def test_video_top_pause_mirrors_panel(window):
    from app.ui import video_controller as vc
    window.src = _img()
    window.chk_video.setChecked(True)
    vc.toggle(window)
    assert not window.btn_video_play_top.isHidden()
    assert window.btn_video_play_top.isEnabled()
    assert window.btn_video_play_top.text() == "Pause"
    window.btn_video_play_top.click()
    assert window._video_playing is False
    assert window.btn_video_play_top.text() == "Play"
    assert window.btn_video_play.text() == "Play"
    window.btn_video_play_top.click()
    assert window._video_playing is True
    assert window.btn_video_play_top.text() == "Pause"
    assert window.btn_video_play.text() == "Pause"

def test_video_top_pause_no_crash_without_button(window):
    from app.ui import video_controller as vc
    delattr(window, "btn_video_play_top")
    vc.playpause(window)  # ventana mínima: no rompe
```
- [ ] **Step 2: Run tests to verify they fail**

Run: `C:\venvs\dev\Scripts\python.exe -m pytest tests/test_ui_video.py -q -p no:cacheprovider --no-cov -k "top_pause"`
Expected: FAIL (AttributeError: `btn_video_play_top` no existe).
- [ ] **Step 3: Implement**

`window_assembly.py` en `_video_bar` antes del slider: `win.btn_video_play_top = QPushButton("Pause")`, tooltip "Play / pause motion preview (same as MOTION panel)", `accessibleName` "Play or pause motion preview", `clicked` → `win._on_video_playpause`, `setEnabled(False)` inicial. `video_controller.py`: helper `_sync_play_ui(win)` (texto "Pause"/"Play" en ambos botones + `setEnabled(_video_on)` en ambos; cada acceso con try/except como la casa); usarlo en `toggle()` (sustituye el loop de enable + el setText), `pause()` y `playpause()`.
- [ ] **Step 4: Run tests to verify they pass**

Run: `C:\venvs\dev\Scripts\python.exe -m pytest tests/test_ui_video.py -q -p no:cacheprovider --no-cov`
Expected: PASS. Más: `flake8 --max-line-length=120 app/ui/window_assembly.py app/ui/video_controller.py tests/test_ui_video.py` limpio.
- [ ] **Step 5: Commit**

```bash
git add app/ui/window_assembly.py app/ui/video_controller.py tests/test_ui_video.py
git commit -m "feat(motion): boton pausa junto al timeline (espejo del panel)"
```

### Task 2: Warp deforma al final (goo → caustic → warp)

**Files:**
- Modify: `app/pipeline.py` (mover bloque warp tras caustic), `MANUAL.md` (nota de orden), `CHANGELOG.md` (entrada)
- Test: `tests/test_liquid_warp.py` (golden de orden)

**Interfaces:**
- Consumes: bloques warp/goo/caustic actuales (código intacto).
- Produces: orden goo → caustic → warp en `render_spec`.

- [ ] **Step 1: Write the failing test** (añadir a `tests/test_liquid_warp.py`):
```python
def test_liquid_stack_order_warp_last():
    import numpy as _np
    from PIL import Image as Img
    from app.pipeline import RenderSpec, render_spec
    from app.presets import Preset
    img = Img.fromarray(_grad_img())
    p = Preset(name="s", pre_warp=16.0, pre_warp_scale=2.0,
               pre_goo=0.8, pre_caustic=0.6)
    a = render_spec(img, RenderSpec.from_preset(p, liquid_progress=0.25, liquid_env=1.0))
    b = render_spec(img, RenderSpec.from_preset(p, liquid_progress=0.25, liquid_env=1.0))
    assert a.tobytes() == b.tobytes()  # determinista
    from app.liquid_caustic import liquid_caustic
    from app.liquid_goo import liquid_goo
    from app.liquid_warp import liquid_warp
    base = _np.asarray(img)
    old = liquid_warp(liquid_caustic(liquid_goo(
        base, 0.8, 6, 0.5, 0x607, 0.3), 0.6, 2.0, 0xCA57, 0.3),
        16.0, 2.0, 0x51A7, 0.3, rise=0.0)
    assert a.tobytes() != old.tobytes()  # el orden viejo ya no rinde
```
- [ ] **Step 2: Run test to verify it fails**

Run: `C:\venvs\dev\Scripts\python.exe -m pytest tests/test_liquid_warp.py::test_liquid_stack_order_warp_last -q -p no:cacheprovider --no-cov`
Expected: FAIL (el pipeline aún rinde el orden viejo: `a == old`).
- [ ] **Step 3: Implement en `app/pipeline.py`**

Mover el bloque `if float(getattr(s, "pre_warp", ...))` (hook `liquid_warp` completo, con drift/twist/twist_seed) a después del bloque caustic, sin cambiar ni una línea dentro. Docs: MANUAL fila LIQUID (`...warp deforms last: la geometría queda arriba`); CHANGELOG entrada v2.17 (warp-last: el goo enterraba al warp saturando ~59% px; la geometría deforma ahora todo lo pintado; recetas de un efecto intactas).
- [ ] **Step 4: Docs + puerta final**

Puerta: `$env:QT_QPA_PLATFORM='offscreen'`; `pytest tests -m "not slow" -n auto -p no:cacheprovider --no-cov` (todo PASS), `tools/fuzz_presets.py --cases 120 --seed 7` (`120 ok`), flake8 trackeados (`git ls-files 'app/*.py' 'tests/*.py' 'tools/*.py'`) vacío.
- [ ] **Step 5: Commit + push**

```bash
git add app/pipeline.py tests/test_liquid_warp.py MANUAL.md CHANGELOG.md docs/superpowers/plans/2026-12-01-motion-pause-top-warp-last.md
git commit -m "feat(liquids): warp deforma al final (goo -> caustic -> warp)"
git push origin main
```
