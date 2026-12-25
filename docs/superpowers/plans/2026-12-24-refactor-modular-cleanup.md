# Refactor modular y limpieza (2026-12-24)

Brief de las 4 pasadas pedidas: dos de análisis de alcance, una de plan y
una de implementación TDD. Sin cambios de comportamiento, sin Rust, sin
dependencias nuevas, sin tocar `tests/reference_hashes.json`, sin push.

## Pasada 1 — alcance (mapa `path:line`)

- `app/presets.py:14-38` es fachada fina sobre `preset_schema`,
  `preset_model` y `preset_store`; `preset_store.py:208-530` mezcla IO JSON
  con el mapeo de metadata (`META_MAP`/`META_EXEMPT`/`preset_from_metadata`).
- `app/preset_model.py:326-510` (`Preset.meta`, 185 líneas) es un builder
  de diccionario grande dentro del modelo.
- `app/palette_library.py:15-39` y `app/preset_store.py:17-36` tienen
  seams de test distintos (`PALETTES_DIR` local vs `_seam()` sobre la
  fachada `app.presets`); `_safe_name` ya delega en `app/names.safe_stem`.
- `app/ui/export_flow_done.py:184-195` y `app/ui/video_controller.py:95-106`
  duplican `_morph_imgs`; ambos leen `params_controller.morph_chain_data`.
- `app/liquid_ink.py:195-229` y `app/liquid_morpho.py:48-60` envuelven el
  mismo `ContinuationCache`; `_reset_state_cache` tiene semántica extra en
  ink (limpia grids/edges) y tests importan el alias privado.
- `app/ui/batch_flow.py:14-20,78-82` y `app/ui/watch_flow.py:24-34`
  duplican resolución de clases vía `main_window`; seam de monkeypatch.
- `app/ui/export_plan.py:226-620` (`refresh_plan`, 395 líneas) concentra
  el plan de todas las familias de salida y notas de colisión.
- `app/dither.py:34-70` y `app/palette_gen.py` tienen conversiones sRGB
  con rangos/precisión distintos: no se unifican (riesgo de bits).

## Pasada 2 — decisión de alcance

Se implementan extracciones limpias con seams preservados y bodies
verbatim donde aplica:

1. Separar metadata de presets en `app/preset_metadata.py` (mismo prefijo
   `preset_*`); `preset_store` re-exporta las mismas identidades.
2. Extraer el builder de `Preset.meta()` a `app/preset_meta.py`
   (`build_meta(self)` verbatim); el método queda como delegación.
3. Unificar `_morph_imgs` en `morph_chain.morph_entries` conservando los
   re-exports/wrappers `_morph_imgs` existentes.
4. Descomponer `refresh_plan` en helpers privados cohesores dentro de
   `export_plan.py` (misma salida, mismo orden de filas/notas).

Descartados con rationale: unificar helpers de `preset_store`/
`palette_library` (seams distintos y helpers triviales), wrappers de caché
líquida (alias privados y semántica extra en ink), `_worker_cls` de
watch/batch (4 líneas y acoplamiento innecesario), helpers sRGB (bits
distintos), y splits parked en `docs/QA.md`.

## Pasada 3 — tareas TDD

Cada tarea: test/pin primero, verlo fallar, implementar, verificar.

### T1 — `app/preset_metadata.py`
- Test: en `tests/test_meta_map.py`, pin de identidad
  `app.presets.preset_from_metadata is app.preset_store.preset_from_metadata
  is app.preset_metadata.preset_from_metadata`, `META_MAP`/`META_EXEMPT`.
- Implementación: mover `META_MAP`, `META_EXEMPT`, `preset_from_metadata`
  verbatim a `app/preset_metadata.py`; `preset_store.py` re-exporta
  (`as` para identidad); actualizar docstrings y `docs/STRUCTURE.md`
  (ejemplos de familia `preset_*`).

### T2 — `app/preset_meta.py`
- Test: en `tests/test_presets.py`, pin `app.preset_meta.build_meta` y
  `Preset(...).meta() == build_meta(p)` (con campos por defecto y no
  default); antes falla por import inexistente.
- Implementación: mover el cuerpo de `Preset.meta()` verbatim a
  `build_meta(self)` en `app/preset_meta.py`; `Preset.meta()` delega;
  quitar imports muertos en `preset_model.py`; actualizar docstrings y
  `docs/STRUCTURE.md`.

### T3 — `morph_chain.morph_entries`
- Test: en `tests/test_ux.py` (o `tests/test_gaps.py` si encaja mejor),
  pin de prioridad cadena > `morph_src` > `None` y de que
  `export_flow_done._morph_imgs` y `video_controller._morph_imgs`
  devuelven lo mismo que `morph_chain.morph_entries`.
- Implementación: `morph_entries(win)` en `app/ui/morph_chain.py` con la
  lógica actual; `export_flow_done._morph_imgs` y
  `video_controller._morph_imgs` delegan; conservar `_morph_imgs` en
  `export_flow.py` y `export_flow_done.__all__`.

### T4 — descomposición de `refresh_plan`
- Caracterización: tests existentes de plan (`tests/test_ui_export.py`,
  `tests/test_gif.py`) y nueva prueba de filas/notas para combinaciones
  de checkboxes (stills + mp4 + webp + apng + tiff + social + sep + sp404
  + clip) antes de dividir.
- Implementación: extraer helpers privados en `app/ui/export_plan.py`
  para (a) plan de GIF partículas, (b) filas MP4 y notas Spotify, (c)
  filas WebP/APNG/TIFF, (d) filas social/sep/sp404, (e) bloque clip,
  (f) conteo de colisiones y (g) notas finales. Preservar exactamente
  filas, orden, contadores y textos.

## Verificación (por tarea y final)

- `scripts/gate.py` sobre los archivos tocados.
- `.venv\Scripts\python.exe -m flake8 app tests --max-line-length=120`
- `git diff -- tests/reference_hashes.json` vacío.
- Tests de UI en lotes cortos si el gate incluye archivos que cuelgan.
- Commit(s) en `main` en español, imperativo, sin push.

## Criterios de cierre

- Módulos nuevos dentro de familias existentes (`preset_*`), fachadas y
  aliases privados intactos, seams de monkeypatch intactos.
- Cero cambios en bytes de export/batch/CLI/MP4/GIF por defecto.
- Documentación de estructura actualizada en el mismo commit.
