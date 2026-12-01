# LIQUID Motor — aceite de motor iridiscente sobre lente v2 — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Ship el método `motor_oil` en `feat/liquids`: la lente v2 con aceite oscurecido (shade por luminancia, sin tinte) + anillo iridiscente en el borde (LUT física espesor→tono, 2 ciclos). Mismo contrato, timeline y UI pattern; el combo `Method` gana la tercera entrada.

**Architecture:** `liquid_mix.py` gana receta `MOTOR_OIL` + función `liquid_motor_oil` (reusa la óptica de la lente v2 por composición interna, no duplicación); `pipeline.py` despacha por nombre; preset/hook/GPU `oneof` extendidos a mano (mismo fallback CPU). `water`/`water_oil` byte-idénticos.

**Tech Stack:** Python, numpy, Pillow (borde del motor), PySide6 (combo existente), pytest + pytest-bdd.

**Spec:** `docs/superpowers/specs/2026-11-30-liquids-motor-design.md` (+ delta lente v2). Prior art: spike `F:\TEMP\temp\opencode\spike_motor.py` (sheen) + `spike_p1lens.py` (lente).

## Global Constraints

- Offline, Pillow+numpy only in engines (+imageio-ffmpeg only where video already uses it — not here).
- Deterministic: seeded RNG only, no wall-clock, no `random` in render paths.
- Strict `0 = off` (byte-identity); loop-perfect (`frac 0 == frac 1`); still = peak (`None`).
- Branch `feat/liquids` (kept, never deleted); engines import nothing from `app.*`.
- No hardcoded color: shade por luminancia, iri por LUT física sobre espesor (no tono fijo), entorno gris. Pinned by test.
- `warp`/`caustic`/`goo`/`fields` files NEVER touched; `Length` NEVER touched.
- Spanish commits; code/comments in English (repo convention).
- 5/5 gates + fuzzer + `flake8 --max-line-length=120` clean antes de cada commit.
- Veredicto de look del dueño tras la Tarea 1 (demos en GIF): sin GO no hay cableado.

## Review Focus

1. Sheen tiñe fuera del anillo → pin: peso == 0 fuera de la máscara (borde×sheen acotado por `mask`).
2. Motor rompe water/water_oil → pins legacy verdes + hook water/water_oil byte-idéntico.
3. `oneof` sin extender deja `motor_oil` como `water` silencioso → test de sanitización.
4. Gris in → gris out (shade e iri son modulaciones, no tintes).

---

### Task 1: receta `MOTOR_OIL` + `liquid_motor_oil` + demos (VEREDICTO AQUÍ)

**Files:**
- Modify: `app/liquid_mix.py` (+`MOTOR_OIL`, +`liquid_motor_oil`)
- Test: extend `tests/test_liquid_mix.py`
- Scratch (NO repo): `F:\TEMP\temp\opencode\demo_motor.py` → GIFs en `.superpowers/motor_spike/`

**Interfaces:**
- Consumes: óptica lente v2 (misma unidad) + `liquid_fields` (sin cambios).
- Produces:
  ```python
  MOTOR_OIL: dict = {"amount": 0.7, "blobs": 3, "thresh": 0.6, "shade": 0.55,
                     "sheen": 1.0, "cycles": 2.0, ...lente v2 (k, slope, f0, blur, absorb, glint, edge)}
  """Frozen Motor recipe (spike sheen sobre lente v2 aprobada)."""

  def liquid_motor_oil(arr, amount, blobs, thresh, edge, seed, progress) -> np.ndarray
  """Mismo contrato que liquid_mix: amount 0 = identidad; None = pico.
  Lente v2 + aceite oscurecido por luminancia + anillo iri (LUT arcoíris
  por espesor, peso = anillo·sheen·máscara)."""
  ```

- [ ] **Step 1: Write failing tests**: `test_motor_keys_frozen` (MOTOR_OIL con blobs 3/thresh 0.6/shade 0.55/sheen 1.0), `test_motor_zero_is_identity`, `test_motor_deterministic`, `test_motor_loop`, `test_motor_none_is_peak`, `test_motor_no_tint` (gris in → canales iguales; el anillo iri sobre gris = gris modulado, tolerancia ±2 por redondeo de la LUT), `test_motor_sheen_bounded` (fuera de la máscara, out == base ±1), `test_motor_differs_water_oil` (misma seed, recetas distintas).
- [ ] **Step 2: Run, expect FAIL** (nombres missing).
- [ ] **Step 3: Implement** (óptica v2 compuesta + shade + anillo; LUT `0.5+0.5·cos(2π·(espesor·cycles + desfase RGB))`).
- [ ] **Step 4: Run** + flake8, expect green + 0.
- [ ] **Step 5: Demos** `demo_motor.py` (fotos 0 y 3, 16f, sine): `0_motor_lens.gif`, `3_motor_lens.gif` + stills; mostrar al dueño.
- [ ] **Step 6: VEREDICTO**: sin "se lee aceite de motor" no se sigue. Si el dueño pide ajuste (ancho de anillo, shade), se itera SOLO la receta+tests en esta tarea.
- [ ] **Step 7: Commit** (`feat(liquids/motor): Motor recipe over lens v2 (dark oil + sheen ring)`).

### Task 2: cableado (preset/hook/UI/BINDINGS + pin)

**Files:**
- Modify: `app/presets.py` (oneof + default), `app/pipeline.py` (RenderSpec oneof + from_preset sanitize + hook dispatch motor_oil + meta), `app/gpu.py` (method check), `app/batch.py` (si lista métodos: extender), `app/ui/panels/liquid.py` (combo += motor_oil), `app/ui/params_controller.py` (nada: BINDINGS por nombre, el combo ya existe)
- Test: extend `tests/test_liquid_mix.py`

**Interfaces:**
- Consumes: Task 1.
- Produces: `motor_oil` seleccionable, persiste (roundtrip/meta), batch lo hereda (peak), GPU cae a CPU; hook: `elif method == "motor_oil": canvas = motor_oil(...)`.

- [ ] **Step 1: Extender** oneofs + combo + hook (espejo water_oil).
- [ ] **Step 2: Tests**: `test_motor_wiring_roundtrip` (preset motor_oil sobrevive `to_dict/from_dict` + `meta()`), `test_motor_invalid_method_sanitized` (from_preset con `"lava"` → water; hook water byte-idéntico), `test_motor_hook_changes_render` (water_oil ≠ motor_oil ≠ water con misma seed), `test_motor_widgets_drive_params` (combo → current_params).
- [ ] **Step 3: Run** mix suite + presets + flake8, expect green.
- [ ] **Step 4: Commit** (`feat(liquids/motor): motor_oil wiring (preset/hook/UI)`).

### Task 3: Gherkin + MANUAL/QA + CHANGELOG/ROADMAP

**Files:**
- Modify: `features/liquids.feature`, `tests/bdd/test_steps_looks.py`, `MANUAL.md`, `QA.md`, `CHANGELOG.md` ([2.17.0]), `ROADMAP.md`
- Add: este plan (ya escrito)

**Interfaces:**
- Consumes: Tasks 1-2.
- Produces: 1 escenario (motor determinista + anillo acotado + gris modulado) + filas doc.

- [ ] **Step 1**: escenario + steps + filas MANUAL/QA + CHANGELOG + ROADMAP (método nº 2).
- [ ] **Step 2**: fast gate + flake8 green.
- [ ] **Step 3: Commit** (`docs(liquids/motor): Gherkin + docs`).

### Task 4: full gates + closeout (merge-ready, NO merge)

- [ ] **Step 1: Revert drill** scratch (commits motor newest→oldest), mix suite green.
- [ ] **Step 2: FULL gates** (quality 5/5, fuzz 120, flake8).
- [ ] **Step 3: Commit** (`feat(liquids): Motor closeout`) + push. Do NOT merge, do NOT delete the branch.

## Self-Review

1. Spec: Motor sobre lente (T1) ✓; sin tinte (T1 no-tint + sheen acotado) ✓; still=peak/loop/0=off (T1) ✓; cableado completo (T2) ✓; veredicto antes de cablear ✓. Non-goals: resto carta, Custom, Length ✓.
2. Step scan: cada paso un artefacto o un comando; firmas en Interfaces; tests solo referencian esas.
3. Type consistency: `progress: float | None`; receta con claves del diseño; hook water→water_oil→motor_oil.
4. Review Focus: los 4 pineados (T1: 1,4; T1+T2: 2,3) ✓.
5. Proportion: firmas + nombres, no cuerpos (óptica = spike+composición).
