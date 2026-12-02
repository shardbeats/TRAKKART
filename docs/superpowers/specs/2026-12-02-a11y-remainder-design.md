# Resto a11y: nombres en botones-símbolo + tab order — diseño corto

## Intent
Cerrar los huecos que quedaron tras Fase E: todo botón operable
tiene nombre para lector de pantalla y el orden de tabulación de la
fila clave está pineado.

## Why
La auditoría (grep dic-2026) muestra cobertura buena (E1 + backfill
`backfill_a11y_names`, steppers con nombre, canvas/vídeo con nombre,
HiDPI backing en `pil_to_pixmap` con pin en `test_ui_render.py:410`)
pero con un agujero sistemático: `backfill_a11y_names` no toca
`QPushButton`, y hay ~10 botones solo-símbolo sin `accessibleName`
(▲▼ subir/bajar FX y morph, 🎲 generar y 🔀 mezclar paleta, 🔓/🔒
locks B/C/S/M/H, ▲▼✕ del diálogo de paleta, X limpiar pista y X
cancelar). Un lector anuncia "botón" a secas. Tab order: Qt usa
orden de creación (razonable) pero sin pin puede degradarse en
silencio.

## Goals
- Test auditoría en `tests/test_ui_a11y.py`: recorre los
  `QPushButton` de la ventana y exige `accessibleName` no vacío
  cuando el texto es solo-símbolo (≤2 chars no alfanuméricos) —
  falla listando los culpables.
- Nombres en todos ellos (espejo de sus tooltips): FX up/down, morph
  up/down, paleta gen/shuffle, locks (dinámico 🔓/🔒 → nombre fijo
  "Lock {label}"), palette-dlg up/down/del, track-clear, cancel X.
- `setTabOrder` explícito en la fila del stepper (prev → combo →
  next → motors) + test offscreen que Tab mueve el foco en ese orden.
- HiDPI: veredicto sin código (backing DPR existe + pin existe +
  Qt6 auto-escala widgets); se documenta como verificado en MANUAL.

## Non-goals / anti-goals
- Mapa tab-order global explícito (frágil; se pinea la fila que
  más se usa y el resto sigue orden de creación).
- Cambiar el backfill para cubrir QPushButton (nombraría "X"/"▲"
  desde texto inútil; los nombres se ponen a mano donde importan).
- Anti-goal: renombrar botones con texto válido (ya los anuncia Qt).

## Constraints
- Offline, sin deps; flake8 120; español; export intacto.
- Tests offscreen (`QTest.keyClick` Tab / `focusNextPrevChild`).

## Approaches
- a) Nombres a mano + pin de auditoría + tab order en 1 fila — ELEGIDA:
  quirúrgico, testeable, cero riesgo visual.
- b) Extender el backfill a QPushButton: generaría nombres basura
  desde "▲"/"X". Rechazada.
- c) setTabOrder global: ~50 widgets, se pudre al primer panel nuevo.
  Rechazada.

## Design (a)
- `panels/studio.py` (fx_up/down, pal_gen/shuffle),
  `panels/document.py` (locks: nombre fijo al crear, no cambia con
  🔓/🔒), `panels/morph.py`, `palette_dialog.py`,
  `export_dialog.py`, `window_assembly.py`: `setAccessibleName`
  espejo del tooltip.
- Audit test: `test_icon_buttons_have_accessible_names(window)` —
  `findChildren(QPushButton)`, filtra texto solo-símbolo, exige
  nombre; mensaje de fallo con la lista.
- `document.py`: `setTabOrder(prev, combo)`, `(combo, next)`,
  `(next, motors)` tras crear los 4; test: foco en prev + Tab ×3 →
  combo, next, motors.
- Docs: MANUAL (línea a11y: nombres + tab), QA gate, ROADMAP
  done-note, CHANGELOG.
- Builder decide: textos exactos (espejo de tooltip).

## Open
- Ninguna bloqueante.
