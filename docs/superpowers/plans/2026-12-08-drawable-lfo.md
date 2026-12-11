# LFO dibujables (shape `custom`) — plan BACKLOG, no planificado

> **Estado: BACKLOG (dic-2026). No ejecutar sin orden explícita del owner.**
> Ruling dic-2026: los envelopes en loop ya cubren el ~90% del valor
> (curva custom periódica, loop-perfect, dibujable). El LFO custom solo
> añade multi-ciclo (`loops` 1–8 + `phase`) sobre una forma dibujada.
> Si el multi-ciclo custom se vuelve necesario, sale más barato añadir
> `repeats` al envelope en loop que este plan entero — reevaluar entonces.

**Goal:** LFO 1/2 con forma dibujable (`shape: "custom"` + `points`),
evaluada `loops` veces por clip con `phase`, loop-perfect, reutilizando
`CurveEditor` y la matemática de envelopes.

**Architecture:** Extensión de `app/modulation.py` (una forma más + puntos
opcionales en la fuente LFO) y de `app/ui/mod_controller.py` (el combo de
shape gana `custom`; el editor de curva se muestra también para LFO-custom
con stash por fuente). Sin cambios de schema (`mod` ya es opaco),
sin cambios en pipeline/clip/stills/fingerprints.

**Tech Stack:** Python 3.14, Pillow, numpy, PySide6, pytest.

**Spec:** `docs/superpowers/specs/2026-12-07-modulation-matrix-design.md`
(§ Rangos LFO; añadir subsección `custom` al implementar).

## Global Constraints

- Offline, CPU, sin dependencias nuevas.
- Código y docstrings en inglés; CHANGELOG, docs y commits en español.
- Defaults apagados: sin `custom` todo byte-idéntico a 2.21.0;
  `tests/reference_hashes.json` intacto.
- No tocar morpho, warp, goo, caustic, orden LIQUID.
- Salida RGB opaca; `MAX_SIDE=8000`, `MAX_MP=50`.
- Determinista y loop-perfect (`t=0 == t=1`); un valor por frame.
- Tests Qt con `$env:QT_QPA_PLATFORM="offscreen"`;
  pytest con `-p no:cacheprovider --no-cov`.
- Gate antes de cada commit: `pytest tests -m "not slow" -n auto`,
  `tools/fuzz_presets.py --cases 120 --seed 7`,
  `flake8 app tests --max-line-length=120`.

## Review Focus

- Puntos custom: ordenados, clamp `[0,1]²`, cierre `last==first`,
  2..32, sin elevar nunca.
- `custom` sin puntos válidos → `sine` (fallback silencioso).
- Formas fijas con `points` entrante → se descartan (canónico sin puntos;
  la firma no cambia).
- Cierre de loop en `eval` aunque los puntos vengan degenerados.
- El dibujo sobrevive a cambiar de forma y volver (stash por fuente).
- Forward-compat: código 2.21.0 lee `custom` como shape desconocida →
  `sine` (gracia degradada, documentarlo).

## Design contract (valores exactos)

- `LFO_SHAPES = ("sine", "triangle", "saw", "square", "custom")`
  (`custom` último).
- LFO canónico custom: `{kind, shape, loops, phase, bipolar, points}`;
  `points = _norm_points(raw, _SINE8, loop=True)`.
- `_SINE8 = [[i/7, 0.5+0.5*sin(2πi/7)] for i in range(8)]`
  (cierra solo: `v(0)==v(1)==0.5`).
- `eval_lfo` con `shape == "custom"`: interpolación lineal por tramos
  sobre `points` en `frac` (reutilizar `_eval_points`); bipolar vía `_signed`
  como las demás formas.
- UI: `cmb_mod_shape` ya itera `LFO_SHAPES` (verificar que `custom`
  aparece solo); mostrar `curve_mod_env` cuando
  `is_lfo and shape == "custom"`; al elegir `custom` sin puntos,
  precargar `_SINE8`; el cfg por fuente (`_mod_source_cfg`) conserva
  los puntos al alternar formas.
- Versión al implementar: `2.22.0` (CHANGELOG + `__version__`);
  `SCHEMA_VERSION` se queda en `4`.

---

### Task 1: Motor custom (normalización + evaluación)

**Files:**
- Modify: `app/modulation.py`
- Modify: `tests/test_modulation.py`

**Interfaces:**
- Consumes: `_norm_points`, `_eval_points`, `_signed`, `LFO_SHAPES`.
- Produces: LFO `custom` canónico + `eval_lfo` custom.

- [ ] **Step 1: Write the failing tests**

```python
def test_lfo_custom_points_normalize():
    from app.modulation import normalize_mod

    raw = {"sources": {"lfo1": {"kind": "lfo", "shape": "custom", "loops": 2,
                                "phase": 0.0, "bipolar": False,
                                "points": [[1.0, 0.9], [0.0, 0.1],
                                           [0.5, 0.9]]}},
           "routes": [{"source": "lfo1", "target": "grain", "depth": 50}]}
    pts = normalize_mod(raw)["sources"]["lfo1"]["points"]
    assert [p[0] for p in pts] == [0.0, 0.5, 1.0]
    assert pts[0][1] == pts[-1][1]


def test_lfo_custom_fallback_to_sine():
    from app.modulation import normalize_mod

    for bad in (None, [], [[0.0, 0.0]], "junk"):
        raw = {"sources": {"lfo1": {"kind": "lfo", "shape": "custom",
                                    "points": bad}},
               "routes": [{"source": "lfo1", "target": "grain",
                           "depth": 10}]}
        src = normalize_mod(raw)["sources"]["lfo1"]
        assert src["shape"] == "sine" and "points" not in src


def test_lfo_custom_eval_loop_close():
    from app.modulation import eval_lfo

    cfg = {"kind": "lfo", "shape": "custom", "loops": 3, "phase": 0.0,
           "bipolar": False,
           "points": [[0.0, 0.0], [0.5, 1.0], [1.0, 0.0]]}
    assert eval_lfo(cfg, 0.0) == eval_lfo(cfg, 1.0) == 0.0
    assert 0.0 < eval_lfo(cfg, 0.25 / 3) < 1.0


def test_lfo_fixed_shapes_drop_points():
    from app.modulation import normalize_mod

    raw = {"sources": {"lfo1": {"kind": "lfo", "shape": "saw",
                                "points": [[0.0, 0.0], [1.0, 1.0]]}},
           "routes": [{"source": "lfo1", "target": "grain", "depth": 10}]}
    assert "points" not in normalize_mod(raw)["sources"]["lfo1"]
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `& 'C:\venvs\dev\Scripts\python.exe' -m pytest tests/test_modulation.py -q -p no:cacheprovider --no-cov -k "custom or fallback or drop_points"`
Expected: FAIL (4 tests, `shape`/`points` desconocidos hoy).

- [ ] **Step 3: Implement** (append `custom` a `LFO_SHAPES`; `_norm_source`
  LFO acepta `points` solo con `shape == "custom"` vía `_norm_points`
  con `_SINE8`; fallback a `sine` sin `points`; `eval_lfo` interpola
  con `_eval_points` cuando hay `points`).
- [ ] **Step 4: Run tests to verify they pass** (mismo comando).
- [ ] **Step 5: Commit**

```bash
git add app/modulation.py tests/test_modulation.py
git commit -m "feat: LFO con forma dibujable (shape custom)"
```

---

### Task 2: Editor custom en el panel

**Files:**
- Modify: `app/ui/mod_controller.py`
- Modify: `tests/test_mod_ui.py`

**Interfaces:**
- Consumes: Task 1 (`custom` canónico + `_SINE8`).
- Produces: combo con `custom`, curva visible para LFO-custom, stash.

- [ ] **Step 1: Write the failing tests**

```python
def test_mod_ui_custom_lfo_roundtrip(window):
    from app.ui import mod_controller as mc

    mc.apply_mod(window, {"sources": {"lfo1": {
        "kind": "lfo", "shape": "custom", "loops": 2, "phase": 0.0,
        "bipolar": False,
        "points": [[0.0, 0.0], [0.5, 1.0], [1.0, 0.0]]}},
        "routes": [{"source": "lfo1", "target": "grain", "depth": 40}]})
    mod = mc.read_mod(window)
    assert mod["sources"]["lfo1"]["shape"] == "custom"
    assert len(mod["sources"]["lfo1"]["points"]) == 3
    assert window.current_params().meta()["mod"] != "off"


def test_mod_ui_custom_lfo_drawing_survives_toggle(window):
    from app.ui import mod_controller as mc

    mc.apply_mod(window, {"sources": {"lfo1": {
        "kind": "lfo", "shape": "custom", "loops": 1, "phase": 0.25,
        "bipolar": True,
        "points": [[0.0, 0.2], [0.5, 0.8], [1.0, 0.2]]}},
        "routes": [{"source": "lfo1", "target": "grain", "depth": 40}]})
    before = mc.read_mod(window)["sources"]["lfo1"]["points"]
    window.cmb_mod_shape.setCurrentText("sine")
    window.cmb_mod_shape.setCurrentText("custom")
    assert mc.read_mod(window)["sources"]["lfo1"]["points"] == before
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `& 'C:\venvs\dev\Scripts\python.exe' -m pytest tests/test_mod_ui.py -q -p no:cacheprovider --no-cov -k custom` con `$env:QT_QPA_PLATFORM="offscreen"`
Expected: FAIL.

- [ ] **Step 3: Implement** (visibilidad `curve_mod_env` para LFO-custom;
  captura de puntos al leer; stash en `_mod_source_cfg`; precarga
  `_SINE8` al elegir `custom` vacío).
- [ ] **Step 4: Run tests to verify they pass** (mismo comando).
- [ ] **Step 5: Commit**

```bash
git add app/ui/mod_controller.py tests/test_mod_ui.py
git commit -m "feat: editor de LFO dibujable en el panel"
```

---

### Task 3: Docs 2.22.0 + gate completo

**Files:**
- Modify: `MANUAL.md`, `MANUAL_EN.md` (párrafo LFO dibujable en la
  sección de la matriz)
- Modify: `CHANGELOG.md` (`## [2.22.0] (sin publicar)`)
- Modify: `app/__init__.py` (`__version__ = "2.22.0"`)
- Modify: `docs/superpowers/specs/2026-12-07-modulation-matrix-design.md`
  (subsección `custom` en § Rangos LFO + forward-compat)
- Test: suite, fuzz, flake8

- [ ] **Step 1:** Párrafos ES/EN + subsección del spec.
- [ ] **Step 2:** `__version__ = "2.22.0"` + entrada CHANGELOG.
- [ ] **Step 3: Run gate completo**

Run: `pytest tests -m "not slow" -n auto`, `tools/fuzz_presets.py --cases 120 --seed 7`, `flake8 app tests --max-line-length=120`
Expected: PASS todo.

- [ ] **Step 4: Commit**

```bash
git add MANUAL.md MANUAL_EN.md CHANGELOG.md app/__init__.py docs/superpowers/specs/2026-12-07-modulation-matrix-design.md
git commit -m "docs: LFO dibujable 2.22.0"
```

## Self-Review Notes

- Tras Task 1, `normalize_mod({"sources": {"lfo1": {"shape": "custom"}}...})`
  sin puntos debe dar `sine` (el test lo pinea).
- El combo ya itera `LFO_SHAPES`: si Task 2 encuentra que `custom` no
  aparece solo, el bug está en el orden de construcción del panel.
- `mod_signature` no cambia: los puntos ya entran al JSON canónico.
- Si al implementar `repeats` en envelopes parece más barato, archivar
  este plan y escribir el alternativo (ruling del header).
