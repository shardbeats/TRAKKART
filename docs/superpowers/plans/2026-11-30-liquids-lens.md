# LIQUID lente v2 — refracción + especular en `mix` — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Ship la receta lente v2 de `water_oil` en `feat/liquids`: el aceite refracta (remap bilineal por gradiente de fase + fondo borroso por espesor + absorción neutra) y refleja (Schlick F0 = 0.05 + entorno gris analítico + glint + menisco), con `remap_bilinear` como infra compartida. Sin cambios de preset/UI/timeline/BINDINGS (la receta cambia por dentro). Spike P1 aprobado por el dueño ("me parece mejor").

**Architecture:** `liquid_mix.py` suma la óptica tras la fase (mismo contrato, mismos campos); `liquid_fields.py` gana `remap_bilinear` puro numpy (listo para warp después, no ahora). Hook `pipeline` intacto (mismo nombre de método). `water` = legacy byte-idéntico.

**Tech Stack:** Python, numpy, Pillow (engine I/O at the boundary only), pytest + pytest-bdd.

**Spec:** `docs/superpowers/specs/2026-11-30-liquids-lens-design.md` (lente analítica aprobada; absorción neutra; receta congelada k 18.0 / s 3.0 / F0 0.05 / blur 6.0·0.55 / σ 0.08 / glint 180·1.2 / menisco 0.30). Prior art: `docs/research/liquids/14-lens-specular.md` (receta P1); spike `F:\TEMP\temp\opencode\spike_p1lens.py` (comparativas + GIFs juzgados).

## Global Constraints

- Offline, Pillow+numpy only in engines (+imageio-ffmpeg only where video already uses it — not here).
- Deterministic: seeded RNG only, no wall-clock, no `random` in render paths.
- Strict `0 = off` (byte-identity); loop-perfect (`frac 0 == frac 1`); still = peak (`None`).
- Branch `feat/liquids` (kept, never deleted); engines import nothing from `app.*`.
- No hardcoded color in `mix` (ley sin-tinte): absorción neutra por canal, entorno en grises, F0 físico. Pinned by test.
- `warp`/`caustic`/`goo` files NEVER touched; `Length` NEVER touched.
- Spanish commits; code/comments in English (repo convention).
- 5/5 gates (`tools/quality_metrics.py`) + fuzzer + `flake8 --max-line-length=120` clean before each task's commit.
- Batch stays stills-only (inherits peak); GPU fallback intact (lente cae a CPU como water_oil).

## Review Focus

1. Lens tints the image → `test_lens_no_tint` (gray in → R==G==B per pixel out; entorno gris, absorción neutra).
2. Refraction is a no-op (k dead, nearest instead of bilinear) → `test_lens_refracts` (píxel en gota ≠ base más allá de umbral; compara contra remap identidad k=0).
3. Timeline/legacy breaks → all existing mix/fields/warp/goo/caustic pins stay green; `water` render byte-identical before/after.
4. Perf blows the budget → `test_lens_budget` (lente a documento ≤ 2× mix-v1 medido, pin de regresión con margen).
5. Revert breaks the branch → revert drill on scratch worktree (lens commit revertido, suite verde salvo el módulo).

---

### Task 1: `remap_bilinear` en `liquid_fields` (infra compartida)

**Files:**
- Modify: `app/liquid_fields.py` (+`remap_bilinear`)
- Test: extend `tests/test_liquid_fields.py`

**Interfaces:**
- Consumes: nothing from `app.*` (numpy only).
- Produces:
  ```python
  def remap_bilinear(arr: np.ndarray, oy: np.ndarray, ox: np.ndarray) -> np.ndarray
  """Bilinear resample of H×W×3 uint8 at (yy+oy, xx+ox), edge-clamped.
  oy/ox float32 H×W in px. Pure numpy, no app.* imports."""
  ```

- [ ] **Step 1: Write failing tests**: `test_remap_identity` (oy=ox=0 → bytes iguales), `test_remap_shift` (oy=ox=1 en interior 32×32 → coincide con slice desplazado ±1px), `test_remap_clamps_edges` (offsets gigantes: sin crash, shape uint8, bordes = clamp, no wrap), `test_remap_subpixel_smooth` (offset 0.5 en degradado → valor intermedio, NO igual a nearest).
- [ ] **Step 2: Run to verify they fail** — `C:\venvs\dev\Scripts\python.exe -m pytest tests/test_liquid_fields.py -q -p no:cacheprovider --no-cov` (FAIL: nombre missing).
- [ ] **Step 3: Implement** `remap_bilinear` en `app/liquid_fields.py` (bilineal manual + clip, como el spike).
- [ ] **Step 4: Run** mismo comando (green) + flake8 en el fichero.
- [ ] **Step 5: Commit** (`git add app/liquid_fields.py tests/test_liquid_fields.py`, message `feat(liquids/fields): shared bilinear remap (lens infra)`).

### Task 2: receta lente v2 en `liquid_mix` (refracción + especular)

**Files:**
- Modify: `app/liquid_mix.py` (receta `WATER_OIL` v2 + óptica), `app/pipeline.py` (nada: mismo hook; solo si la firma interna cambia, espejar).
- Test: extend `tests/test_liquid_mix.py`

**Interfaces:**
- Consumes: `remap_bilinear`, `phase_mask`, `meniscus_edge` de fields (Task 1).
- Produces:
  ```python
  WATER_OIL: dict = {"amount": 0.7, "blobs": 4, "thresh": 0.55, "edge": 0.30,
                     "k": 18.0, "slope": 3.0, "f0": 0.05, "blur": 6.0,
                     "blur_mix": 0.55, "absorb": 0.08, "glint_pow": 180.0, "glint_gain": 1.2}
  """Frozen lens v2 recipe (spike P1 approved). Custom (v2.18) will expose these."""

  def liquid_mix(arr, amount, blobs, thresh, edge, seed, progress) -> np.ndarray
  """Mismo contrato: amount 0 = identity; frac None→0.25. Óptica por spike
  (refr bilineal k·∇h + fondo borroso por t + absorción neutra + Schlick +
  entorno gris + glint, menisco). Sin ops de color."""
  ```
  (La firma pública NO cambia: los 5 params congelados viajan dentro de la receta; el hook espeja igual que hoy.)

- [ ] **Step 1: Write failing tests**: `test_lens_refracts` (receta v2 en 48×48 foto: media |out−in| en máscara > umbral Y out con k=0 ≈ base borrosa — prueba que k trabaja), `test_lens_glint_present` (hay píxeles ≥ 250 que el mix-v1 no producía con misma seed — pin suave: cuenta > 0), `test_lens_no_tint` (gris 128 in → R==G==B), `test_lens_loop` (0.0 == 1.0), `test_lens_none_is_peak`, `test_lens_zero_is_identity`, `test_lens_deterministic`, `test_lens_budget` (48×48 ×3 corridas: mediana ≤ 2× baseline mix-v1 medido en la misma máquina, impreso en el assert).
- [ ] **Step 2: Run, expect FAIL** (receta/óptica missing).
- [ ] **Step 3: Implement** óptica en `app/liquid_mix.py` per Interfaces (algoritmo del spike; blur vía Pillow en el borde del motor — I/O permitida solo ahí, como hoy no hay: el motor es numpy puro… DECISIÓN: el blur vive FUERA del motor, en el hook `pipeline` (foto borrosa precomputada una vez por render), el motor recibe `blurred` como arg opcional. Si complica el hook, alternativa: blur numpy 3×3 separable ×N dentro del motor. El constructor elige; el test no distingue.).
- [ ] **Step 4: Run** `pytest tests/test_liquid_mix.py tests/test_liquid_fields.py -q` + flake8, expect green + 0. Si algún pin viejo de mix cae (loop/peak/identity/no-tint), stop y report.
- [ ] **Step 5: Commit** (`feat(liquids/mix): lens v2 recipe (refraction + specular, no tint)`).

### Task 3: Gherkin + MANUAL/QA + CHANGELOG/ROADMAP + docs research

**Files:**
- Modify: `features/liquids.feature`, `tests/bdd/test_steps_looks.py`, `MANUAL.md` (LIQUID row), `QA.md`, `CHANGELOG.md` ([2.17.0]), `ROADMAP.md` (v2.17 lente v2)
- Add (already written, uncommitted): `docs/superpowers/specs/2026-11-30-liquids-lens-design.md`, `docs/research/liquids/14-lens-specular.md`

**Interfaces:**
- Consumes: Tasks 1-2.
- Produces: 1 escenario (el aceite refracta: still con k>0 ≠ still con k=0; gris sigue gris) + step defs + filas doc + notas.

- [ ] **Step 1: Append escenario**:
  ```gherkin
  Scenario: Oil refracts instead of lifting
    Given a 48x48 gradient image
    When I render the Water+Oil still with lens and with zero bend
    Then lens differs from no-bend inside the mask and gray stays gray
  ```
  + step defs (mirror mix steps); MANUAL LIQUID row: `Water+Oil` = lente (refracción + especular + menisco, sin tinte); QA.md gate lente; CHANGELOG [2.17.0] += entrada lente v2; ROADMAP v2.17 += lente (archivos + receta + coste).
- [ ] **Step 2: Run** fast gate (`pytest tests -q -m "not slow"`) + flake8, expect green + 0.
- [ ] **Step 3: Commit** (`docs(liquids/lens): Gherkin + MANUAL/QA + research note 14 + lens design`).

### Task 4: full gates + closeout (merge-ready, NO merge)

**Files:**
- Modify: `ROADMAP.md` (lente v2 → DONE) if needed.

**Interfaces:**
- Consumes: Tasks 1-3 on `feat/liquids`.
- Produces: proven-revertible branch + full gates green.

- [ ] **Step 1: Revert drill** en scratch worktree: revert del commit lente (newest→oldest), `pytest tests/test_liquid_mix.py tests/test_liquid_fields.py -q` esperando errores de colección solo si se borra módulo + resto verde; luego `worktree remove --force`.
- [ ] **Step 2: Run FULL gates**: `tools/quality_metrics.py` (5/5), `tools/fuzz_presets.py --cases 120 --seed 7` (120 ok), flake8 línea equiv-CI.
- [ ] **Step 3: Commit** (`feat(liquids): lens v2 closeout`) y push `feat/liquids`. Do NOT merge, do NOT delete the branch.

## Self-Review

1. Spec coverage: lente analítica (T2+receta) ✓; sin-tinte (T2 no-tint + k=0 control) ✓; still=peak/loop/0=off (T2) ✓; fields compartido, warp/caustic/goo intactos (T1) ✓; preset/UI/timeline intactos (sin tarea = sin cambio) ✓; perf pineado (T2 budget) ✓; revert drill (T4) ✓. Non-goals respected (no sheen, no solver, no warp-bilinear, no Length) ✓.
2. Step scan: cada paso nombra un artefacto o un comando; firmas definidas en Interfaces; tests solo referencian esas.
3. Type consistency: `progress: float | None` en todas; `WATER_OIL` con claves del diseño verbatim; orden warp→goo→caustic→mix intacto.
4. Review Focus: los 5 pineados a sus tareas ✓.
5. Proportion: firmas + nombres de test, no cuerpos (la óptica queda del spike bajo los contratos).
