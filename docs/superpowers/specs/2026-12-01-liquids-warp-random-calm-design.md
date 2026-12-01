# Warp full-random calmado — diseño corto

## Intento y porqué
En `Full random` cada frame animado recibe un `warp_seed` nuevo: un campo
**lento** nuevo. Ese campo lleva la ganancia grande (dy ×1.6) — las masas
no fluyen, se teletransportan. Medido sobre imagen estructurada: el salto
inter-frame es 1.5–1.7× mayor en random que en seeded (a 16px/drift 0.5:
2.4 seeded vs 4.1 random). El modo destruye justo lo que el camino calmado
construyó: masas coherentes que suben. Dueño aprueba partir el random.

## Metas / no-metas / anti-metas
- Metas: con `Full random + Rise>0`, lo lento usa la semilla del preset
  (estable, sube coherente) y solo el detalle rápido se re-rola por
  frame; `Twist` manda cuánto baila el random (a 0, random ≡ seeded).
- No-metas: `Rise=0` random intacto (legacy aceptado); goo/caustic random
  intactos; `twist_seed` no es receta (por-frame, como `liquid_progress`).
- Anti-metas: que el still deje de ser el pico seeded; que recetas viejas
  cambien; que `twist_seed` aparezca en meta/preset.

## Restricciones
Offline, determinista salvo el opt-in random (documentado); Pillow+numpy;
loop-perfect en seeded; still = pico; `0 = off`; rama `feat/liquids`;
venv `C:\venvs\dev`; pytest `-p no:cacheprovider --no-cov`; UI offscreen;
flake8 `--max-line-length=120`; docs en español; `git add` explícito
(`M app/liquid_mix.py` ajeno, no tocar).

## Enfoques considerados
- **A — Amortiguar amount en random (descartado):** escala el salto pero
  sigue sin correlación: hierve más bajo, no fluye. No arregla la causa.
- **B — Lento estable + detalle random (elegido):** compone con la
  arquitectura de dos velocidades y con los sliders Drift/Twist que ya
  existen; un parámetro nuevo opcional, sin duplicar caminos.
- **C — Random walk de semillas (descartado):** correlacionar semillas
  sucesivas es más maquinaria para el mismo efecto que B da gratis.

## Lo decidido (dueño: B)
- Motor: `liquid_warp(..., twist_seed: int | None = None)`; bakes rápidos
  usan `twist_seed` si viene, si no `seed`; lo lento siempre `seed`.
- `RenderSpec.twist_seed = None` (por-frame, fuera de meta/preset);
  hook lo pasa al motor.
- `frames.py` + `clip.py`: si `warp_random` y `Rise>0`, no se toca
  `warp_seed`, se sortea `twist_seed`; si `Rise==0`, legacy (se sortea
  `warp_seed`, sin `twist_seed`).
- Tooltip warp: "fresh detail every frame (slow flow stays stable)".
- Tests: determinismo/variedad de `twist_seed`; behavioral (par
  slow-estable salta menos que par fully-fresh, imagen estructurada);
  frames: `twist=0` + random ≡ seeded; reproducibilidad bajo
  `random.seed` (patrón `test_liquid_random_flags_unified`).
- Docs: fila MANUAL + CHANGELOG.

## Queda al constructor (plan)
Nombres exactos arriba; coaccionar `twist_seed` a int defensivo;
dos commits (motor / cableado+docs) o uno si el gate lo pide; puerta final.
