# Plan GPU fases G — resto viable medible + usos fuera del render

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Extender el uso de GPU donde hay ganancia medible: resto de candidatos post-FX (4b completo), pre-FX por píxel (`warp`), spike del solver Jacobi de Liquid Ink, presentación sin readback y export GPU opt-in — siempre preview-only por defecto y con el export CPU byte-idéntico intacto salvo opt-in explícito.

**Architecture:** Mismo patrón 4a/4b: un pase por superficie, gate todo-o-nada (`supports_post` ampliado por fases), geometría sembrada horneada en CPU como LUT/textura (precedente `slice`/`wave` offsets), truncamiento uint8 por etapa espejo del `astype` CPU, fallback CPU silencioso ante cualquier fallo GL. Cada fase es mergeable sola; las que son spike cierran con GO implementado o NO-GO documentado en `docs/perf/BASELINE.md` (precedente F1c/F6-AllSIMD).

**Tech Stack:** Python 3.14, moderngl (GL 330 core, ya en lock), PySide6, numpy/numba (referencia CPU), pytest offscreen.

**Spec:** `ROADMAP.md` §10 (regla física: per-píxel → shader, serial → CPU; grade chain CPU, decisión nov-2026), `docs/srs-gpu-postfx.md` (tabla de candidatos §3), `docs/srs-gpu-preview.md` (4a), `docs/perf/BASELINE.md` (etapas calientes medidas).

## Global Constraints

- Export/batch/CLI/video siguen CPU numpy **byte-idénticos por defecto**; `tests/reference_hashes.json` intacto (sin BLESS) en todas las fases salvo G8 (opt-in, ver abajo).
- Gate de paridad preview: maxdiff ≤ 1 LSB contra CPU en `tests/test_gpu_parity.py` (BW + paleta, por candidato y combos apilados); sin GL → CPU idéntico a hoy.
- Nada de RNG en shader (grain/dust/mosh CPU-locked para siempre), ni ED/pixelsort/JPEG (serial/códec, §10).
- Sin deps pip nuevas; moderngl ya revisado en 4a. Sin renames de preset-keys ni de schema.
- Commit por fase (ES), push por fase con autorización vigente ("push cada fase"); gate por fase: subconjunto afectado verde + `flake8 app tests --max-line-length=120` + hashes limpios.
- Toda superficie nueva sigue preview-only (`Live`/`Still`/`Full`, `render_full_kwargs`); el sufijo de estado sigue reportando el backend de dither como hoy.

## Review Focus

- `border` cambia el tamaño del canvas: efectos posteriores de la pila operan sobre el canvas expandido (letterbox % de la nueva altura, scanlines desplazadas) — un test apilado border+letterbox+scanlines debe pincharlo, no asumir el tamaño original.
- `glow` con Pillow `GaussianBlur`: un blur gaussiano separable GLSL puede no cumplir ≤1 LSB; si el spike G2 no lo logra, glow queda CPU-locked documentado — nunca "casi igual" sin gate.
- Jacobi GPU: la convergencia tras N iteraciones en float32 GPU vs njit CPU puede divergir en píxeles concretos (empates); el gate es ≤1 LSB sobre el campo final post-proyección en el set pinneado, o NO-GO.
- Recetas con líquidos mezclados (warp + goo/caustic/ink): el gate de G4 debe exigir warp como único líquido activo; cualquier mezcla cae a CPU entera (todo-o-nada como en 4b).
- `QOpenGLWidget`: el contexto moderngl actual es standalone/offscreen y no puede presentar en una ventana Qt; compartir contexto o duplicar programas en el contexto Qt es el riesgo — si el spike G7 no demuestra presentación sin regresiones (HiDPI, drivers), se cierra NO-GO sin tocar `preview_canvas`.

---

### G1 — Rolls + halftone + pasteup (candidatos de tamaño fijo)

**Files:** Modify `app/gpu.py` (`GPU_POST_IDS`, `_fx_active`), `app/gpu_shaders.py` (`POSTFX_330`: slots 7..11 + LUT de offsets), `tests/test_gpu_parity.py`.

**Interfaces:**
- Consumes: `supports_post(spec)`, `_gpu_post_pass(img, spec)` de F4; offsets sembrados exactos de `app/glitch.py:slice_shift` (rng `0x6A17`, `linspace` edges) y `wave` (fase `rng.uniform(0, 6.2831853)`, len `max(32, w/6)`, truncamiento `astype(int)`).
- Produces: `GPU_POST_IDS` ampliado con `slice:7, wave:8, chroma:9, halftone:10, pasteup:11`; textura LUT 1D de offsets por fila (`wave`, alto ≤ canvas) y por banda (`slice`, lookup por fila en shader).

- [x] Test de gate: `supports_post` True con cada candidato activo solo y en combo; False si además hay `grain` activo.
- [x] Test de paridad por candidato + apilado (orden de pila respetado, truncamiento por efecto) + reordenada.
- [x] Implementar en shader: `chroma` (roll R/B por canal con wrap, `np.roll` exacto vía `mod`), `halftone` dots/lines (`texture.py:15-37`: c clamp 3..12, `r<lum*1.05`, lines por columna), `pasteup` blend math desde `app/pasteup.py:apply_paste` (leer modos/blends; si un modo/blend no es point-op cerrado, ese modo queda CPU vía `_fx_active`).
- [x] Spike de pasteup dentro de la tarea: enumerar modos de `apply_paste`; los no point-op (si los hay) se excluyen y se documentan. (Todos los modos son point-op con la textura horneada en CPU; sin exclusiones.)
- [x] Commit + push G1. (Pase multi-pase ping-pong: un pase por entrada activa; offsets slice/wave y textura pasteup horneados en CPU, sin RNG en shader.)

**Gate:** paridad ≤1 LSB; `test_fx.py` verde; hashes intactos.

### G2 — Glow (spike de blur, salida binaria)

**Files:** Spike en `tools/gpu_spike_glow.py` (temporal); si GO: Modify `app/gpu.py`, `app/gpu_shaders.py` (pases H/V ping-pong de blur gaussiano separable), `tests/test_gpu_parity.py`; si NO-GO: solo `docs/perf/BASELINE.md` + ROADMAP §10.

- [x] Spike: reproducir `app/fx.py:apply_glow` (blur `GaussianBlur(radius)` + screen blend + umbral smoothstep) con blur separable GLSL; medir maxdiff vs CPU en set pinneado (radios 2/8/20, threshold 0/128). (Peor 5 LSB; ver BASELINE.)
- [x] Decisión: ≤1 LSB alcanzable → implementar como pases previos al pase post (el blur rompe "un pase" pero sigue siendo una subida/lectura); si no, NO-GO documentado y glow sigue CPU-locked. (**NO-GO**: glow CPU-locked.)
- [x] Commit + push. (Solo docs; spike eliminado.)

### G3 — Border (canvas que crece)

**Files:** Modify `app/gpu.py` (`_gpu_post_pass`: FBO expandido), `app/gpu_shaders.py`, `tests/test_gpu_parity.py`.

- [x] Decisión de diseño en el commit: el pase post opera sobre canvas expandido `(w+2b, h+2b)`; uniform de offset `(b, b)` para muestrear la imagen solo dentro del marco; efectos posteriores en la pila usan las dims expandidas (la CPU calcula `letterbox` bar y centros con la altura nueva cuando border precede en la pila).
- [x] Tests: border solo (color parseado, clamp 64 de `texture.py:68`), border+letterbox, border+vignette, border en medio de la pila (antes/después de scanlines).
- [x] Implementar + commit + push. Si la expansión interference con el cache de texturas del dither resulta frágil, alternativa documentada: border como pre-pass CPU→GPU separado manteniendo todo-o-nada (sigue siendo una pasada GPU extra, sin readback intermedio). (Sin fragilidad: slot 12 + FBO expandido en el pase border.)

### G4 — Pre-FX por píxel: warp/twist (y cierre de hue/march solo si salen gratis)

**Files:** Modify `app/gpu.py` (`_run_chain`: pase warp GPU entre canvas y grade, espejo de `render_base`), `app/gpu_shaders.py` (nuevo `WARP_330` o reusar patrón de sampling), `tests/test_gpu_parity.py`; referencia CPU `app/liquid_warp.py:liquid_warp`, cadena en `app/liquids.py:54-70`.

- [x] Gate nuevo `supports_warp(kwargs)`: método dither GPU **y** `pre_warp>0` como **único** líquido activo (goo/caustic/morpho/ink/water_oil a 0); resto de recetas con warp mezclado → cadena actual intacta.
- [x] Spike previo dentro de la fase: el campo de desplazamiento se genera en CPU (ruido sembrado exacto) y se sube como textura LUT; el shader hace el sampling bilineal que hoy hace numpy. Paridad ≤1 LSB sobre el set pinneado; si el sampling difiere, NO-GO documentado. (GO: `liquid_warp.warp_offsets` expone el campo exacto; shader nearest bankers (legacy) / bilinear espejo de `_remap_kernel` (rise); paridad verde.)
- [x] `pre_hue`/march: evaluar en el spike si son point-ops triviales dentro del pase de grade existente; solo entran si no exigen tocar el grade chain (regla §10 intacta). (Evaluado: `pre_hue` sigue en `apply_pre` CPU ya presente en la cadena; march = `u_phase` existente del dither. Sin cambios.)
- [x] Commit + push.

### G5 — Spike Jacobi GPU (Liquid Ink) — decisión, no compromiso

**Files:** Spike `tools/gpu_spike_jacobi.py`; salida: implementación en `app/gpu.py`/`app/gpu_shaders.py` (pase de proyección ping-pong, `PRESSURE_ITERS` iteraciones) **o** NO-GO en `BASELINE.md` + ROADMAP §10.

- [x] Spike: Jacobi (`app/liquid_ink.py:272 project`, kernel CPU `app/accelerate.py:730 jacobi_project`, suma izquierda-a-derecha float32, sin fastmath) en shader con doble buffer; comparar campo `p` final vs njit: maxdiff y nº píxeles >1 (el 1 LSB se aplica sobre el campo normalizado al rango de salida renderizada, vía cadena preview completa con ink). (NO-GO por velocidad antes que por paridad: ver BASELINE.)
- [x] Medir ganancia real en preview 640px y Full: hoy ink base ≈0.66 s (640px) / 1.45 s (3000px) tras F2a. Si el spike no da ≥2× **y** ≤1 LSB, NO-GO (la GPU no compensa frente al njit). (Medido: CPU 0.35 ms/call vs GPU 3.0 ms/call a grid real 128 (0.12x); `project` = 36% del bake warm → ganancia máx. 1.55x < 2x. NO-GO.)
- [x] Si GO: wiring preview-only tras el mismo gate "ink como único líquido" análogo a G4, con fallback CPU; tests `test_liquid.py` intactos (CPU sigue siendo referencia). (No aplica: NO-GO, sin wiring.)
- [x] Commit + push (código o solo docs si NO-GO).

### G6 — Decode HW de entrada: verificación y cierre N/A

**Files:** Solo docs (`BASELINE.md`/ROADMAP) salvo sorpresa.

- [x] Verificar si existe importación de vídeo como fuente (hoy las fuentes son stills; vídeo es solo export). Si no existe superficie, cerrar N/A con evidencia (grep de lectores de vídeo) — sin construir nada. (Premisa desactualizada: SÍ existe superficie — import de clip en `app/clip_read.py` vía imageio-ffmpeg; sin hwaccel en todo `app/`.)
- [x] Si apareciera una superficie (frames de MOTION se renderizan, no se decodifican), reevaluar en ese momento. (Reevaluado y cerrado N/A: decode SW 4K→720p 0.60 s vs ruta CUDA 5.84 s + cadena de filtros frágil; import es one-shot ya optimizado con downscale in-ffmpeg. Ver BASELINE G6.)

### G7 — Presentación sin readback (spike QOpenGLWidget)

**Files:** Spike aislado; si GO: nuevo `app/ui/preview_gl.py`, Modify `app/ui/preview_canvas.py` + `app/ui/qt_image.py` (la conversión PIL→QPixmap deja de ser la ruta Live cuando GL presenta); tests `tests/test_ui_*` afectados.

- [x] Spike: demostrar moderngl en el contexto de un `QOpenGLWidget` (o programas compilados en su contexto) renderizando el FBO final sin `fbo.read()` ni PIL intermedio, con fallback automático a la ruta `QPixmap` actual ante cualquier fallo. (Mecanismo básico probado en plataforma `windows`: programa en contexto Qt dibuja, centro `[128,127,64,255]`. El sharing worker→widget quedó sin probar.)
- [x] Criterios de GO: paridad visual (mismo frame), HiDPI correcto, sin regresión en crop/zoom/pan de `preview_canvas`, y ganancia medida en scrub Live (ms/frame con y sin readback). (NO cumple: ganancia ~1.26 ms/frame a 640px ≈1% del frame Live; HiDPI/pan/zoom no demostrados; offscreen nunca llama `initializeGL` → sin cobertura CI.)
- [x] Si NO-GO: documentar en BASELINE y no tocar la UI. (NO-GO documentado; `preview_canvas`/`qt_image` intactos, spike borrado.)
- [x] Commit + push.

### G8 — Export GPU opt-in + cierre documental

**Files:** Modify `app/export_prefs.py` (pref aditiva `gpu_export=False`, patrón `hw_encode` de F3), `app/services/export_service.py`, `app/ui/export_sections_motion.py` (casilla junto a la de HW encode) u opts equivalentes; docs `MANUAL.md`/`MANUAL_EN.md`/`QA.md`/`ROADMAP.md`/`CHANGELOG.md`.

- [x] `gpu_export=True` → export de stills/animación usa la cadena GPU de preview a tamaño documento (`render_full_kwargs`) con fallback CPU ante fallo GL y **nota honesta** en el resultado (patrón `notify` de F3). Default False: bytes idénticos, `reference_hashes.json` intacto — el gate se verifica con el default, no con la opción. Alcance honesto: still + frames planos (plain) vía `iter_plain_frames(gpu_export=...)`; dissolve/morph quedan CPU con nota. El kwarg solo se pasa cuando está activo (fakes históricos intactos, mismo patrón `_hw_kw`).
- [x] Tests: prefs roundtrip/normalize, plumbing de opts, fallback forzando GL ausente, y default-byte-identical (suite existente sin tocar). `tests/test_gpu_export.py` (5).
- [x] Docs de cierre del plan G: MANUAL (casilla + nota de divergencia posible), QA (gate nuevo), ROADMAP §10 (estado final 4b/G1–G8, NO-GOs), CHANGELOG en la entrada 2.22.0 en curso.
- [x] Commit + push. Fuera de este plan (como en el anterior): bump de versión, builds de release, tag y publicación.

## Orden de ejecución recomendado

G1 → G2 → G3 → G4 → G5 → G6 → G7 → G8. (G1–G3 cierran el 4b con riesgo bajo y reutilizan la maquinaria F4; G4/G5 atacan el coste medido de líquidos con gates todo-o-nada; G6 es cierre documental barato; G7 es el único que toca UI y va tras spike; G8 reutiliza el patrón opt-in ya probado en F3.)

## Riesgos

- Paridad float32 en glow/Jacobi: mitigada con spikes de decisión binaria (GO solo con ≤1 LSB medido, NO-GO documentado si no).
- Border expandiendo canvas en mitad de la pila: el riesgo nº1 de G3; tests apilados obligatorios antes de marcar GO.
- Divergencia preview/export aceptada en G8 solo bajo opt-in explícito y con nota visible; el default nunca diverge.
- El host de referencia (RTX 3060) no representa drivers sin GL: todo spike debe incluir el camino sin GL (fallback) en tests (`monkeypatch available()=False`).
