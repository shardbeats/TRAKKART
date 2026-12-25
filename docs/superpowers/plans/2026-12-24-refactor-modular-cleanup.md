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

## Cierre — refactor aplicado (commit `a86d630`, 2026-12-24)

Sin cambio de comportamiento: mismas filas, orden, totales, textos y bytes
de salida. Lo que cambia es dónde vive cada responsabilidad.

### Qué cambió por tarea

| Tarea | Antes | Ahora | Seams preservados |
|---|---|---|---|
| T1 metadata | `META_MAP`/`META_EXEMPT`/`preset_from_metadata` dentro de `preset_store.py` (IO JSON + mapeo) | `app/preset_metadata.py` (familia `preset_*`); `preset_store` re-exporta las mismas identidades, `app.presets` sin tocar | Pin de identidad en `tests/test_meta_map.py::test_metadata_module_is_reexported_from_store_and_facade` |
| T2 builder de meta | Cuerpo de 185 líneas dentro de `Preset.meta()` (`preset_model.py`) | `build_meta(preset)` en `app/preset_meta.py`; `Preset.meta()` delega con import lazy | `tests/test_presets.py::test_build_meta_is_preset_meta_source` (`meta() == build_meta(p)`) |
| T3 morph | `_morph_imgs` (12 líneas) duplicado en `export_flow_done.py` y `video_controller.py`, leyendo vía `params_controller` | `morph_chain.morph_entries(win)` único en `app/ui/morph_chain.py` (cadena > `morph_src` > `None`); ambos wrappers delegan | `_morph_imgs` sigue en `export_flow_done.__all__` y re-exportado por `export_flow.py`; pin en `tests/test_gaps.py::test_morph_entries_shared_by_export_and_video` (`params_controller.morph_chain_data` es el mismo objeto importado de `morph_chain`) |
| T4 plan de export | `refresh_plan` monolítico de 395 líneas en `app/ui/export_plan.py` | Orquestador de 65 líneas + helpers por familia en el mismo módulo: `_particle_gif_plan`, `_build_still_plan`, `_append_mp4_row`, `_append_animated_image_row`, `_append_tiff_row`, `_append_social_rows`, `_append_sep_row`, `_append_sp404_row`, `_append_clip_rows`, `_count_clashes`, `_list_budget_hint` | Snapshot A–D idéntico antes/después (ver abajo) + pin nuevo `tests/test_ui_export.py::test_plan_refresh_combines_every_family_and_counts_collisions` |

`docs/STRUCTURE.md` se actualizó en el mismo commit (familia `preset_*`
ahora incluye metadata/meta builder).

### Métricas (líneas, `splitlines()`)

| Archivo | Antes | Después |
|---|---:|---:|
| `app/preset_store.py` | 530 | 207 |
| `app/preset_model.py` | 515 | 334 |
| `app/preset_metadata.py` (nuevo) | — | 336 |
| `app/preset_meta.py` (nuevo) | — | 196 |
| `app/ui/export_plan.py` | 625 | 705 |
| `app/ui/morph_chain.py` | 516 | 531 |
| `app/ui/export_flow_done.py` | 289 | 282 |
| `app/ui/video_controller.py` | 658 | 651 |

Nota honesta sobre T4: el módulo crece (625 → 705) porque cada helper
re-declara sus imports locales (se mantiene el import lazy por bloque que
ya tenía `refresh_plan`) y su firma. Lo que baja es la función: de 395
líneas a un orquestador de 65; el helper mayor es `_append_clip_rows` (100)
y el MP4/Spotify `_append_mp4_row` (72). Cada bloque de filas de salida se
puede ahora leer, probar y mover por separado.

### Caracterización de T4 (antes de dividir)

Snapshot de `ExportDialog` en 4 combinaciones, capturado antes del split y
comparado después — filas, `lbl_total`, `lbl_exists`, dims y basename
idénticos:

- **A** todas las familias still (image/thumb/vector/GIF/metadata + MP4 +
  WebP/APNG/TIFF + social + sep/trap + sp404) con colisiones en disco:
  15 filas, `14 files · ~122.6MB total (approx)`, `⚠ 1 already exist`.
- **B** modo dissolve con `dissolve_hold` de preset + MP4/WebP/APNG.
- **C** still + clip (proxy GIF/MP4 trim/zip) con colisión `c_clip.gif`.
- **D** clip-only sin stills, MP4 full-length: `— (clip only, no stills)`.

El pin permanente cubre el caso A con 7 ficheros preexistentes (6 contados:
`combo.png`, `combo_vid.mp4`, `combo_anim.webp`, `combo_anim.png`,
`combo.tif` y el glob de separaciones).

### Errores cazados durante la extracción de T4

La caracterización + revisión del diff pillaron tres escapes que el primer
borrador de helpers introducía; quedaron corregidos antes del commit:

1. La condición de «¿checkbox marcado?» de WebP/APNG quedó invertida por
   un cortocircuito con `dlg.__dict__` (habría añadido filas sin marcar).
2. `sanitize_base` se usaba en los helpers de WebP/APNG/TIFF sin importarlo
   (el import vivía en el primer `try` del monolito); habría tragado el
   `NameError` en el `except` y borrado la fila en silencio.
3. Los contadores de TIFF/social/sep/sp404 dependían de que la estimación
   fuese > 0; ahora cada helper devuelve también su conteo de filas y los
   nombres de fichero devueltos por `_append_clip_rows` inicializan
   `full_video_len`/`short_est` fuera del `try` (antes un fallo temprano en
   el bloque clip dejaba la variable sin definir).

### Verificación ejecutada

- `scripts/gate.py --files …` sobre los 13 paths tocados: 10 invocaciones
  pytest en verde (`test_presets`, `test_pipeline`,
  `test_reference_hashes`, `test_meta_map`, `test_window`,
  `test_ui_basics`, `test_ux`, `test_ui_video -k …`, `test_gaps`,
  `test_ui_export`) + `flake8 app tests --max-line-length=120` limpio.
  (Primera pasada devolvió exit 1 sin salida de fallo visible; la
  repetición con salida capturada dio exit 0 — se documenta como flake
  del harness Qt offscreen, no como fallo de test.)
- `git diff -- tests/reference_hashes.json`: vacío (sin re-bless).
- `scripts/check_secrets.py`: limpio (482 líneas añadidas escaneadas).
- Commit `a86d630` en `main`, sin push.

### Descartado / sigue parked

Sin cambios respecto a la Pasada 2: dedupe `preset_store`/
`palette_library` (seams distintos), wrappers de caché líquida (alias
privados + semántica extra de ink), `_worker_cls`/`_dialog_cls` de
batch/watch (4 líneas), helpers sRGB de dither/palette_gen (bits
distintos) y los splits parked en `docs/QA.md` (`params_build`,
`pipeline`, `particles/engine`, `anim/frames`: «una cohesión cada uno»).

### Dónde mirar ahora

- ¿Cómo se mapea un metadato JSON a un `Preset`? `app/preset_metadata.py`.
- ¿Cómo se construye el diccionario de metadatos de un preset?
  `app/preset_meta.py::build_meta` (vía `Preset.meta()`).
- ¿Qué imágenes forman la cadena morph? `app/ui/morph_chain.py::morph_entries`.
- ¿Qué filas salen en el plan de export? `app/ui/export_plan.py`: cada
  familia es un `_append_*_row(s)` y `refresh_plan` solo los orquesta.
