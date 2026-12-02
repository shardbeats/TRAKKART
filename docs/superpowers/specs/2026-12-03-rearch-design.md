# Re-arquitectura TRAKKART — diseño

## Intent + por qué
Código simple, sin duplicidad, mantenible y limpio, sin romper lo que ya funciona (P1-P12, export byte-idéntico, puerta verde). El mapeo en 4 partes muestra 3 raíces: tamaño de documento calculado en 5 sitios, export con 3 caminos y firmas inconsistentes, UI gorda imposible de testear sin Qt.

## Goals
- Un solo cálculo de dims autoritativo (canvas vivo manda, adiós 1080→1024).
- Un solo camino de export con firma keyword-only.
- UI separada: widgets puros + receta pura + orquestación fina.
- Preview/render/anim con un solo `to_canvas` + una sola caché coherente.
- Todo verificado por partes con la puerta existente.

## Non-goals / anti-goals
- No nuevas features ni cambios de UX.
- No nuevas deps, no red, no CI nuevo.
- Anti-goal: reescribir todo de golpe sin pinnes (fallaría aunque compile).

## Constraints
- Offline, sin deps nuevas; commits en español; export intacto (byte-idéntico donde aplique).
- Puerta por parte: `pytest tests -m 'not slow' -n auto -q -p no:cacheprovider --no-cov` con `QT_QPA_PLATFORM=offscreen` + `tools/fuzz_presets.py --cases 120 --seed 7` + flake8 120 en trackeados.
- `git add` explícito; copia de seguridad ya hecha por el dueño.

## Approaches
- a) Solo limpieza segura (muertos, formato, helpers locales). Descartada: no mata la duplicidad raíz.
- b) Unificar helpers sin tocar arquitectura. Descartada: las firmas inconsistentes volverían.
- c) **Re-arquitectura por partes (ELEGIDA)**: núcleo → export → UI → preview/anim → verificación. Cada parte con pinnes antes de mover código.

## Partes (lo decidido)
- **R0 núcleo doc-size**: `doc_dimensions()` única verdad; `_main_dims`, `_full_dims/document_target`, triple clon vector (`vector_bundle`/`estimate_vector_cells`/`mcp`) y `_write_legacy_bundle` delegan a ella. `Preset.export_size` deja de ser campo redundante (derivado de `max(canvas_w,h)`) o se sincroniza en un solo sitio. `custom` vs preset con regla única.
- **R1 export unificado**: `run_export`/`_run_export_sync`/`export_full`/`ExportWorker` con firma keyword-only única (`size, format, quality, dpi, icc, social...` en el mismo orden). `init_size` siempre de `preset.export_size`; prefs guardan destino/nombre/formato pero nunca el tamaño. Quick y diálogo comparten el mismo assembly.
- **R2 UI**: `MainWindow` como fachada (sigue existiendo la API, cuerpo en controllers). `params_controller` parte en `build` puro (sin Qt) + `apply` fino. `panels/document.py` one-clicks a un solo `_apply_canvas_preset`. Sin ViewModel completo: dataclass receta como frontera testeable sin `QApplication`.
- **R3 preview/anim**: un solo `to_canvas` + `document_target`; `mp4_dims`/`mp4_dims_exact` y `snap_to_exact` con redondeo único; cachés (`_DOWNSCALE`, `_STAGE`, `_QIMAGE`, `_LUT`) con claves coherentes o una sola fachada.
- **R4 verificación**: pinnes de regresión (1080→1080, firmas, dims) + puerta por parte + push por parte.

## Aclaraciones tras builder-check (calls del autor marcadas)
- Byte-idéntico: rasters iguales a igualdad de params con flags OFF (P10 luz lineal OFF, P11 ICC OFF); verificación = `reference_hashes.json` (38 motores) + suite + fuzz + flake8. [doc ya lo exigía; precisado aquí]
- Regla canónica dims: `custom` usa W/H explícitos; preset usa `canvas_size_for(ratio, long_side)` con `long_side = max(canvas_w, canvas_h)` (lado largo, NO cuadrado). Sin cambiar redondeos legacy. [call del autor]
- `MainWindow` fachada: se mantienen nombres de métodos usados por tests/flows; el cuerpo delega. Inventario exacto en el plan R2. [call del autor]
- Receta frontera: es el `Preset` existente (sin dataclass nueva); dueño de canvas+preset. [call del autor]
- Redondeo/cachés R3: no se cambia ningún redondeo (legacy intacto, exact solo donde ya se usa en mp4); cachés con fachada de claves coherentes. [call del autor]
- R4: pinnes ANTES de cada parte + verificación final; push por parte a `origin/main` tras puerta verde; si una puerta falla se para. [call del autor]
- P1-P12 = piezas cerradas (fiabilidad 1-5, P6 rejilla, P7 one-clicks, P8 a11y, P9 hashes, P10 luz lineal, P11 ICC, P12 Qt/LGPL); puerta verde = suite `not slow` + fuzz 120/seed 7 + flake8 120. [precisado]

## Abierto (decidido por el dueño 2026-12-03)
- D1 `Preset.export_size`: PROPIEDAD DERIVADA (`max(canvas_w,h)`). Aprobado.
- D2 R1 firmas: RUPTURA con migración en un commit por parte, sin shims. Aprobado.
