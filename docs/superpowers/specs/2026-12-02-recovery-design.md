# Autoguardado + recuperación tras crash — diseño corto

## Intent
Un cierre inesperado ya no pierde el trabajo: autoguardado periódico
al formato `.trakk` y oferta de recuperar al arrancar.

## Why
Hoy `session_flow` guarda path+preset (imagen+ajuste base vuelven),
pero receta live, envelopes, chain y clip se pierden. El `.trakk` (P)
ya contiene todo: R es el temporizador + la oferta.

## Goals
- `recovery.trakk` en el data dir: `autosave_now(win)` guarda src +
  receta + envelopes + morph + clip-ref (igual que Save, sin diálogo),
  atómico (tmp + replace). QTimer 60s, solo con imagen, silencioso.
- Cierre limpio (`save_on_close`) borra el recovery: si existe al
  arrancar = crash → `QMessageBox` Ok/Cancel ("Recover unsaved work?"),
  Sí = aplica (mismo core que Open), No = borra y sigue con sesión.
- `apply_project_dict(win, back)` extraído de `open_project_dialog`:
  un solo core de aplicación para Open y Recover.

## Non-goals / anti-goals
- Versionado de autoguardados (uno solo, el último).
- Recuperar historial undo (imagen o receta): documento, no memoria.
- Anti-goal: preguntar en cada arranque (solo si hay recovery =
  solo tras crash); anti-goal: bloquear el arranque (todo try/except).

## Constraints
- Offline, sin deps; 60s fijos (sin settings nuevas); flake8 120;
  español; export intacto.
- El diálogo de recover no aparece en tests (data dir aislado sin
  recovery) ni frena el arranque.

## Approaches
- a) Timer + fichero marcador implícito (existe = crash) — ELEGIDA:
  sin campos nuevos en prefs, sin migraciones.
- b) Flag `clean_exit` en prefs: un campo + migración por lo mismo.
  Rechazada.
- c) Restaurar en silencio sin preguntar: pisa la sesión sin aviso.
  Rechazada (honestidad).

## Design (a)
- `project_flow.py`: `recovery_path()`, `autosave_now(win) -> bool`,
  `clear_autosave()`, `apply_project_dict(win, back) -> warnings`,
  `maybe_recover_crash(win) -> bool`; `open_project_dialog` delega en
  `apply_project_dict`.
- `MainWindow`: `_autosave_timer` (QTimer 60s) + `_autosave_tick`;
  arranque: `maybe_recover_crash` tras el restore de sesión;
  `closeEvent`: para el timer; `save_on_close` (session_flow):
  `clear_autosave()`.
- Builder decide: textos exactos del diálogo y del status.

## Open
- Ninguna bloqueante.
