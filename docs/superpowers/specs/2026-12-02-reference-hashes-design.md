# Hashes de referencia por motor + `--bless` — diseño corto

## Intent
Detectar cambios de píxeles involuntarios: cada motor tiene un hash
bendecido de su salida canónica y la suite falla si un cambio de
código compartido altera un solo byte.

## Why
Las salidas son deterministas (hue byte-identical numpy/njit; ED con
semilla y tablas fijas), pero hoy nada lo pinea: un retoque en
`pipeline`/`dither`/`ordered_maps` puede mover píxeles en 38 motores
y la suite seguiría verde (el humo solo exige "no revienta"). El hash
convierte el cambio silencioso en fallo visible; `--bless` lo
convierte en decisión humana explícita.

## Goals
- `tests/reference_hashes.json`: `{method: sha256}` de `apply_method`
  sobre imagen fija 32px + paleta fija (`SLIME`), modo fijo
  (los mismos que el humo pero con 1 configuración canónica por
  motor; serpentine canónico = False).
- `tests/test_reference_hashes.py`: renderiza, hashea (`tobytes` de
  la imagen RGB convertida), compara; falla listando motores
  cambiados. Rápido (`not slow`, ~2s como el humo).
- Bless: `BLESS=1 pytest tests/test_reference_hashes.py` regenera el
  JSON (imprime diff métodos cambiados) y pasa; sin `BLESS`
  compara. El JSON commiteado es la bendición vigente.
- Determinismo cross-backend: mismo hash con y sin numba (bit-identical
  por contrato de `accelerate`; si un backend difiere, el test lo
  revela y se investiga, no se bendicen dos hashes).

## Non-goals / anti-goals
- Juzgar si el cambio es bueno (eso lo hace un humano mirando).
- Hashes por paleta/serpentine/tamaño (explosión combinatoria; el
  canónico cubre el camino compartido).
- Anti-goal: bendecir a ciegas en la puerta (el CI/dev nunca pone
  `BLESS=1` solo; el JSON se commitea a mano tras mirar el diff).

## Constraints
- Offline, sin deps; flake8 120; español; export intacto.
- El test no depende del motor de numba instalado (mismo hash ambos).
- Cambios de versión Pillow/numpy pueden mover bytes: documentado
  (re-bless tras upgrade de deps, mirando el diff).

## Approaches
- a) JSON commiteado + env `BLESS=1` — ELEGIDA: sin opciones de
  pytest nuevas, sin plugins, el JSON viaja con el repo.
- b) `--bless` como flag pytest real: requiere `conftest` +
  `pytest_addoption`; más piezas móviles para lo mismo. Rechazada.
- c) Hashes en código (dict en el test): el JSON se difunde mejor en
  review que un dict gigante en Python. Rechazada.

## Design (a)
- `tests/test_reference_hashes.py`: fixture imagen 32px determinista
  (mismo patrón que humo/dither, semilla fija), `METHODS` iterado
  (sin hardcodear), `apply_method(img, method=m, palette=SLIME)`,
  `sha256(out.convert("RGB").tobytes())`. `os.environ.get("BLESS")`
  → escribe JSON + `pytest.skip("blessed N methods")`? No: con BLESS
  regenera y PASA (el diff impreso es la evidencia); sin BLESS compara
  y falla con la lista.
- `tests/reference_hashes.json`: creado por el primer bless (TDD
  adaptado: el implementador genera, verifica estabilidad
  doble-pasada, commitea).
- Docs: DEVELOPMENT (dónde viven, cómo bendecir, cuándo re-bless:
  cambio intencional de píxeles o upgrade Pillow/numpy) + QA gate
  (el test corre en la puerta) + ROADMAP done-note + CHANGELOG.
- Builder decide: forma exacta del JSON (`{method: hex}` plano) y
  mensaje de fallo.

## Open
- Ninguna bloqueante.
