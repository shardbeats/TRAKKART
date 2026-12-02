# Versión de esquema en presets — diseño corto

## Intent
Los presets guardados llevan número de esquema: los viejos migran
sin romperse y los futuros (versión mayor desconocida) cargan lo que
pueden en vez de reventar.

## Why
`FIELDS` valida pero no hay versión: la migración canvas W/H
(`from_dict` sin `canvas_w/h`) es ad hoc y cualquier cambio futuro
de campos rompe presets de usuario, `.trakk` y sesión sin red de
seguridad. Un entero + tolerancia lo cierra por el precio de un campo.

## Goals
- `SCHEMA_VERSION = 1` en `app/presets.py`. `to_dict` añade
  `"schema": 1`; `from_dict` lee `d.get("schema", 0)`: `0` ejecuta
  la migración legacy existente (canvas W/H); `>1` desconocido →
  best-effort (carga campos conocidos, `validate()` manda, nunca
  eleva por la versión en sí).
- Todo lo persistido pasa por `from_dict` (presets usuario, `.trakk`
  `preset_dict`, sesión): el implementador verifica que no haya
  lecturas directas de dicts de preset fuera de `from_dict`.
- Los tests de migración existentes siguen verdes sin tocar
  fixtures (compat: claves extra se ignoran, como hoy).

## Non-goals / anti-goals
- Migraciones de datos de imagen, envelopes o `.trakk` (solo preset).
- UI de "preset antiguo" (silencioso si migra bien).
- Anti-goal: rechazar presets futuros con error (honestidad =
  cargar lo conocido, no bloquear).

## Constraints
- Offline, sin deps; flake8 120; español; export intacto.
- `to_dict` con `"schema"` no debe romper comparaciones de dicts
  en tests existentes (el implementador actualiza asserts exactos,
  no los borra).

## Approaches
- a) Entero `"schema"` + best-effort — ELEGIDA: compatible atrás
  (claves extra ya se ignoran) y adelante (nunca elevar por versión).
- b) String de versión semver: sobre-ingeniería para un solo entero
  de migraciones. Rechazada.
- c) Versión por fichero (no por dict): tres versiones divergentes
  (usuario/trakk/sesión) para el mismo contenido. Rechazada.

## Design (a)
- `app/presets.py`: constante + 3 líneas en `to_dict`/`from_dict`
  (+ docstring de la cadena de migraciones `0 → 1`).
- Tests en `tests/test_presets.py`: roundtrip lleva `schema==1`;
  dict legacy sin `schema` migra canvas igual que hoy; `schema: 99`
  carga sin elevar; `to_dict`→`from_dict` idempotente.
- Docs: nota en `DEVELOPMENT.md` (sección presets) + `CHANGELOG`.
- Builder decide: nombre de la clave (`"schema"`).

## Open
- Ninguna bloqueante.
