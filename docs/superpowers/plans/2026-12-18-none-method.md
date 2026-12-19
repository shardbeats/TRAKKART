# Plan — Método `none` (sin dithering): fases N1–N5

Fecha: 2026-12-18. Base: `main` @ `59b2273` (v2.22.0 sin publicar).
Spec: `docs/superpowers/specs/2026-12-18-none-method-design.md`
(aproach A aprobado; ejecución nativa en sesión, como F/G/H).

Reglas globales (heredadas): tests primero (RED→GREEN); gate por fase =
tests afectados + flake8 (120) + hashes (intactos salvo bendición revisada
de N2); export/batch/CLI/vídeo byte-idénticos para métodos existentes;
sin deps nuevas; sin renombrar claves de preset/schema; commits ES, push
a `main` por fase. Entorno de tests: `C:\venvs\dev\Scripts\python.exe`,
`QT_QPA_PLATFORM=offscreen` (ventanas GL real solo si un test lo exige).

## N1 — Core: passthrough `none` en `apply_method`

`"none"` al final de `METHODS` (`app/dither.py:239`, tras `"edges"`) y rama
temprana en `apply_method` (antes del wrapper `linear_light`): devuelve
`apply_adjust(img.convert("RGB"), adjust)` ignorando palette, pixel_size,
threshold, detail y grain pre-dither. Todo caller (pipeline, motores,
partículas, vector) queda seguro sin tocarlo.
Tests RED en `tests/test_dither.py`: passthrough == imagen ajustada,
idéntico con pixel_size=1 y =8 y con dos paletas; conteos 41→42 y 38→39
y lista ordenada con `"none"` al final.

## N2 — Bendición de hashes y conteos

`BLESS=1 pytest tests/test_reference_hashes.py`: el diff debe ser solo
`+ none: <hash>` (los 41 motores byte-idénticos). Actualizar conteos en
`test_dither.py` (l.55, l.254-255, lista ordenada l.69). Gate:
`test_reference_hashes`, `test_dither`, `test_smoke_matrix` (parametriza
`METHODS`: `none` no debe crashear).

## N3 — Pipeline / preview / GPU (verificación, sin código previsto)

`render()` con `method="none"` + adjust + border/scanlines en stack debe
dar la imagen ajustada con el frame expandido (CPU). GPU: `supports(None)`
es False → fallback CPU por diseño (sin shader para passthrough); lo fija
`test_supports_gate_needs_no_gl`. Si apareciera fricción en `_run_base`,
NO-GO documentado en vez de tocar la ruta GPU. Tests en `test_preview.py`
(proxy con compensación, borde con suelo) y `test_gpu_parity.py` (gate).

## N4 — UI

El combo ya se puebla desde `VISIBLE_METHODS` (sin cambios); idéntico en
stepping (Alt+←/→) y diálogo de motores (thumb passthrough vía
`apply_method`). En `sync_method_widgets` (`app/ui/method_stepping.py`)
añadir gating `method != "none"` para `cmb_pal_preset`, `spn_pal_depth`,
`sld_thr` y `spn_pixel` (serpentine/linear/angle/rosette/LPI ya se apagan
solos). `image_flow.py`: excluir `"none"` del pool aleatorio. Tests: el
loop de `test_ui_render` ya recorre `METHODS`; añadir aserción de gating.

## N5 — Docs y cierre

CHANGELOG: bullet en `[2.22.0]` (sin publicar). Manual: nota corta del
método `none` y sus controles inertes. Estado de este plan al cerrar.
Gate final: subset afectado completo + flake8 + hashes (solo `+none`).

## Estado de cierre (2026-12-18)

Cerrado e implementado (enfoque A, ejecución nativa):
N1 `fde1f01` (core passthrough), N2 `6896a99` (hash `none` bendecido,
+1 línea; conteos 42/39), N3 `1937cff` (pipeline/preview/GPU:
`supports()` False → CPU por diseño, proxy compensado con borde),
N4 `bd42e41` (gating UI + pool aleatorio sin `none`), N5 docs
(CHANGELOG `[2.22.0]` + MANUAL/MANUAL_EN). Gate final verde:
`test_dither`, `test_smoke_matrix`, `test_reference_hashes`,
`test_preview`, `test_gpu_parity`, `test_ui_presets`, `test_ui_render`
+ flake8; `reference_hashes.json` solo crece la línea `none`.
Sigue sin tag ni release: v2.22.0 espera autorización del dueño.
