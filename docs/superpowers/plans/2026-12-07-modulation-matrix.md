# Matriz de modulación por preset Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Añadir una matriz de modulación guardada en el preset (2 LFO, 2 envelopes de puntos, 1 macro, 1 S&H → parámetros continuos) con profundidad y curva por ruta, apagada por defecto y byte-idéntica cuando está vacía.

**Architecture:** Un módulo puro nuevo (`app/modulation.py`) normaliza el modelo, evalúa fuentes en `t`/`u` y resuelve rutas a overrides de `RenderSpec`/kwargs. El preset gana `mod` (schema 4); stills aplican `t=0` (o scrub), clip/animación plana resuelven por frame, y Dissolve/Morph hornean `t=0` sobre una copia del preset. La UI reemplaza las tres filas de envelopes por una lista de rutas + editor de fuente + scrub.

**Tech Stack:** Python 3.14, Pillow, numpy, PySide6, pytest.

**Spec:** `docs/superpowers/specs/2026-12-07-modulation-matrix-design.md`

## Global Constraints

- Offline, CPU, sin dependencias nuevas.
- Código y docstrings en inglés; CHANGELOG, docs y commits en español.
- Gate antes de cada commit: `& 'C:\venvs\dev\Scripts\python.exe' -m pytest tests -m "not slow" -n auto -q -p no:cacheprovider --no-cov`, `& 'C:\venvs\dev\Scripts\python.exe' tools/fuzz_presets.py --cases 120 --seed 7`, `& 'C:\venvs\dev\Scripts\python.exe' -m flake8 app tests --max-line-length=120`.
- Tests Qt con `$env:QT_QPA_PLATFORM="offscreen"`.
- Sin dependencias nuevas; una sola imagen por render (sin capas).
- Defaults apagados: `mod=None`/`{}` ⇒ `None` canónico (matriz vacía) y bytes idénticos; `tests/reference_hashes.json` intacto.
- No tocar morpho, warp, goo, caustic, orden LIQUID, goldens de tinta ni `tests/reference_hashes.json`.
- Salida siempre RGB opaca; `MAX_SIDE=8000`, `MAX_MP=50`.
- `FIELDS` contiene todos los campos de `Preset` más el derivado `export_size` (sin duplicados); todo campo de `RenderSpec` clasificado en `SCALE_POLICY`/`NON_SIZE_FIELDS`; todo campo leído por `render_base` en `BASE_FIELDS`.
- `SCHEMA_VERSION` 3 → 4; `.trakk` mantiene `FORMAT_VERSION=1` (el preset viaja dentro).
- Animación determinista y loop-perfect (`t=0 == t=1` en fuentes looped); sin audio-rate real: un valor por frame.
- Presets/.trakk viejos sin `mod` cargan `mod=None` y sin warnings nuevos.

## Review Focus

- Matriz vacía, `None` o con todas las rutas inválidas: el render debe quedar byte-idéntico al de hoy, sin tocar la caché ni los hashes de referencia.
- Fuentes looped en el borde `t=0`/`t=1` y envelopes one-shot: el loop no debe saltar y el one-shot no debe envolver; `t=i/n` (nunca 1) es la regla del clip.
- Varias rutas al mismo destino, profundidad negativa o fuera de rango: la suma debe clampearse al rango del destino y nunca producir un `RenderSpec` inválido ni un crash.
- Presets v3 o `mod` corrupto (target/source desconocido, NaN/inf, puntos vacíos): cargar `None`/rutas descartadas, sin excepción y sin romper `.trakk`.
- Scrub y UI: mover el scrub no debe persistirse en el preset; aplicar un preset/undo/.trakk debe reemplazar rutas y badges; `clear` debe volver a `{}` y a bytes base.
- Dissolve/Morph: la matriz se hornea a `t=0` (el dither se hace una vez) y la UI debe avisar de que no es live, para que nadie espere animación de `brightness` ahí.

---

### Task 1: Núcleo de normalización y firma

**Files:**
- Create: `app/modulation.py`
- Create: `tests/test_modulation.py`

**Interfaces:**
- Consumes: nothing (pure Python; no Qt/PIL).
- Produces:
  - `MOD_SOURCES: tuple[str, ...] = ("lfo1", "lfo2", "env1", "env2", "macro", "sh")`
  - `LFO_SHAPES = ("sine", "triangle", "saw", "square")`
  - `MOD_CURVES = ("linear", "exp", "log")`
  - `MOD_TARGETS: dict[str, tuple[float, float]]`
  - `ADJUST_TARGETS = ("brightness", "contrast", "saturation", "midtones", "highlights")`
  - `SOURCE_DEFAULTS: dict[str, dict]`
  - `normalize_mod(raw) -> dict`
  - `mod_signature(raw) -> str`

- [ ] **Step 1: Write the failing tests**

```python
# tests/test_modulation.py
from __future__ import annotations


def test_empty_and_garbage_normalize_to_empty():
    from app.modulation import normalize_mod

    assert normalize_mod(None) == {}
    assert normalize_mod({}) == {}
    assert normalize_mod("junk") == {}
    assert normalize_mod({"sources": {}, "routes": []}) == {}


def test_unknown_source_or_target_is_dropped():
    from app.modulation import normalize_mod

    raw = {"routes": [
        {"source": "nope", "target": "grain", "depth": 10},
        {"source": "lfo1", "target": "nope", "depth": 10},
    ]}
    assert normalize_mod(raw) == {}


def test_route_canonical_clamps_depth_and_curve():
    from app.modulation import normalize_mod

    raw = {"routes": [{"source": "lfo1", "target": "grain",
                       "depth": 999, "curve": "nope"}]}
    mod = normalize_mod(raw)
    assert mod["routes"] == [{"source": "lfo1", "target": "grain",
                              "depth": 100.0, "curve": "linear"}]
    assert mod["sources"]["lfo1"]["kind"] == "lfo"


def test_only_referenced_sources_are_kept_and_defaults_fill():
    from app.modulation import normalize_mod

    raw = {"sources": {"macro": {"value": 2.0}},
           "routes": [{"source": "sh", "target": "grain", "depth": 5}]}
    mod = normalize_mod(raw)
    assert set(mod["sources"]) == {"sh"}
    assert mod["sources"]["sh"]["kind"] == "sh"
    assert 0.0 <= mod["sources"]["sh"]["seed"] <= 999999


def test_envelope_points_sort_and_loop_close():
    from app.modulation import normalize_mod

    raw = {"sources": {"env1": {"kind": "env", "loop": True,
                                "points": [[1.0, 0.0], [0.0, 1.0],
                                           [0.5, 0.2]]}},
           "routes": [{"source": "env1", "target": "grain", "depth": 10}]}
    pts = normalize_mod(raw)["sources"]["env1"]["points"]
    assert [p[0] for p in pts] == [0.0, 0.5, 1.0]
    assert pts[0][1] == pts[-1][1] == 1.0


def test_signature_is_stable_and_off_when_empty():
    from app.modulation import mod_signature, normalize_mod

    assert mod_signature(None) == "off"
    assert mod_signature({}) == "off"
    a = {"routes": [{"source": "lfo1", "target": "grain", "depth": 25}]}
    b = {"routes": [{"depth": 25, "target": "grain", "source": "lfo1"}]}
    assert mod_signature(a) == mod_signature(b) != "off"
    assert mod_signature(normalize_mod(a)) == mod_signature(a)
    assert mod_signature(a) != mod_signature(
        {"routes": [{"source": "lfo1", "target": "grain", "depth": 30}]})


def test_targets_and_sources_are_closed_sets():
    from dataclasses import fields

    from app.modulation import (ADJUST_TARGETS, MOD_CURVES, MOD_SOURCES,
                                MOD_TARGETS)
    from app.preset_model import Preset

    assert set(MOD_SOURCES) == {"lfo1", "lfo2", "env1", "env2", "macro", "sh"}
    assert set(MOD_CURVES) == {"linear", "exp", "log"}
    preset_fields = {f.name for f in fields(Preset)}
    assert set(MOD_TARGETS) <= preset_fields | set(ADJUST_TARGETS)
    assert "crop_zoom" not in MOD_TARGETS
    assert "pre_morpho" not in MOD_TARGETS
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `& 'C:\venvs\dev\Scripts\python.exe' -m pytest tests/test_modulation.py -q -p no:cacheprovider --no-cov`
Expected: FAIL with `ModuleNotFoundError: No module named 'app.modulation'`.

- [ ] **Step 3: Implement the model in `app/modulation.py`**

Use this exact shape:

```python
"""Preset modulation matrix: pure normalization + stable signature."""
from __future__ import annotations

MOD_SOURCES = ("lfo1", "lfo2", "env1", "env2", "macro", "sh")
LFO_SHAPES = ("sine", "triangle", "saw", "square")
MOD_CURVES = ("linear", "exp", "log")
ADJUST_TARGETS = ("brightness", "contrast", "saturation", "midtones",
                  "highlights")

MOD_TARGETS = {
    "threshold": (1.0, 254.0),
    "brightness": (0.0, 3.0), "contrast": (0.0, 3.0),
    "saturation": (0.0, 3.0), "midtones": (0.0, 2.0),
    "highlights": (-100.0, 100.0),
    "pre_blur": (0.0, 5.0), "pre_hue": (-180.0, 180.0),
    "pre_smooth": (0.0, 5.0),
    "glow_radius": (0.0, 50.0), "glow_intensity": (0.0, 100.0),
    "grain": (0.0, 100.0), "grain_shadows": (-1.0, 1.0),
    "detail": (0.0, 2.0), "vignette": (0.0, 100.0),
    "color_blend": (0.0, 100.0), "duotone_mid": (0.0, 100.0),
    "split_tone": (0.0, 100.0), "fade": (0.0, 100.0),
    "dust": (0.0, 100.0), "jpeg": (0.0, 100.0),
    "post_blur": (0.0, 5.0),
    "drift_amount": (0.0, 100.0), "drift_position": (0.0, 100.0),
    "motion_amount": (0.0, 3.0),
    "paste_opacity": (0.0, 100.0),
    "bg_angle": (0.0, 360.0), "bg_scale": (25.0, 200.0),
}
```

Then:

- `_clamp(v, lo, hi)` / `_num(v, default)` reject NaN/inf and non-numeric.
- `SOURCE_DEFAULTS`: `lfo1`/`lfo2` sine, 1 loop, phase 0.0/0.25, bipolar True;
  `env1` `[[0,0],[1,1]]`, loop True, unipolar; `env2`
  `[[0,1],[0.5,0],[1,1]]`, loop True, unipolar; `macro` value 0.5;
  `sh` seed 1234, rate 8, bipolar True.
- `_norm_source(sid, raw)` dispatches by `sid`; coerce exact keys, clamp
  points to `[0,1]x[0,1]`, sort by `t`, dedupe equal `t` keeping the
  last, insert endpoints `[0, first_v]` / `[1, last_v]` when missing,
  keep 2..32 points, and for `loop=True` set the last value equal to the
  first.
- `normalize_mod(raw)`:
  - `raw` not a dict or no valid routes → `{}`.
  - route valid only if source in `MOD_SOURCES` and target in
    `MOD_TARGETS`; depth clamped `-100..100`; curve in `MOD_CURVES` else
    `linear`.
  - collapse exact duplicate routes; sort by
    `(source, target, curve, depth)`.
  - `sources` = only referenced ids, normalized with defaults.
  - return `{"sources": ..., "routes": ...}`.
- `mod_signature(raw)`: `json.dumps(normalize_mod(raw), sort_keys=True,
  separators=(",", ":"))`; `"off"` if empty; md5 hex first 12 chars.

- [ ] **Step 4: Run tests to verify they pass**

Run: `& 'C:\venvs\dev\Scripts\python.exe' -m pytest tests/test_modulation.py -q -p no:cacheprovider --no-cov`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add app/modulation.py tests/test_modulation.py
git commit -m "feat: núcleo de normalización de la matriz de modulación"
```

---

### Task 2: Evaluación de fuentes y resolución de rutas

**Files:**
- Modify: `app/modulation.py`
- Modify: `tests/test_modulation.py`

**Interfaces:**
- Consumes: Task 1 constants and `normalize_mod`.
- Produces:
  - `eval_source(source: dict, t: float, u: float) -> float`
  - `eval_lfo(cfg: dict, t: float) -> float`
  - `eval_env(cfg: dict, t: float, u: float) -> float`
  - `eval_sh(cfg: dict, t: float) -> float`
  - `resolve_modulation(mod, base: dict, t: float = 0.0, u: float = 0.0) -> dict[str, float]`
  - `base_from_spec(spec) -> dict[str, float]`
  - `base_from_kwargs(kwargs: dict) -> dict[str, float]`
  - `apply_modulation_to_spec(spec, mod, t: float = 0.0, u: float = 0.0) -> object`
  - `apply_modulation_to_kwargs(kwargs: dict, mod, t: float = 0.0, u: float = 0.0) -> dict`
  - `apply_values_to_kwargs(kwargs: dict, vals: dict[str, float]) -> dict`
  - `resolve_preset(preset, t: float = 0.0, u: float = 0.0) -> object` (returns the same object when the matrix is empty)

- [ ] **Step 1: Write the failing tests**

```python
def test_lfo_shapes_close_the_loop():
    from app.modulation import eval_source

    for shape in ("sine", "triangle", "saw", "square"):
        cfg = {"kind": "lfo", "shape": shape, "loops": 3,
               "phase": 0.0, "bipolar": True}
        assert eval_source(cfg, 0.0, 0.0) == eval_source(cfg, 1.0, 1.0)


def test_lfo_bipolar_and_unipolar():
    from app.modulation import eval_source

    uni = {"kind": "lfo", "shape": "sine", "loops": 1,
           "phase": 0.0, "bipolar": False}
    assert eval_source(uni, 0.0, 0.0) == 0.5
    assert eval_source(dict(uni, bipolar=True), 0.0, 0.0) == 0.0


def test_envelope_loop_and_one_shot_time():
    from app.modulation import eval_source

    loop = {"kind": "env", "loop": True, "bipolar": False,
            "points": [[0.0, 0.0], [0.5, 1.0], [1.0, 0.0]]}
    assert eval_source(loop, 0.25, 0.25) == 0.5
    one = {"kind": "env", "loop": False, "bipolar": False,
           "points": [[0.0, 0.0], [1.0, 1.0]]}
    assert eval_source(one, 0.0, 0.25) == 0.25
    assert eval_source(one, 0.9, 1.0) == 1.0


def test_sh_is_deterministic_per_step():
    from app.modulation import eval_source

    cfg = {"kind": "sh", "seed": 7, "rate": 4, "bipolar": True}
    assert eval_source(cfg, 0.1, 0.0) == eval_source(cfg, 0.2, 0.0)
    assert eval_source(cfg, 0.1, 0.0) != eval_source(cfg, 0.4, 0.0)


def test_routes_sum_curve_and_clamp():
    from app.modulation import resolve_modulation

    mod = {"sources": {"macro": {"value": 0.5},
                       "lfo1": {"kind": "lfo", "shape": "sine", "loops": 1,
                                "phase": 0.0, "bipolar": False}},
           "routes": [
               {"source": "macro", "target": "grain", "depth": 50},
               {"source": "lfo1", "target": "grain", "depth": 50}]}
    assert resolve_modulation(mod, {"grain": 0.0})["grain"] == 50.0

    exp = {"sources": {"macro": {"value": 0.25}},
           "routes": [{"source": "macro", "target": "grain",
                       "depth": 100, "curve": "exp"}]}
    assert resolve_modulation(exp, {"grain": 0.0})["grain"] == 6.25

    neg = {"sources": {"macro": {"value": 1.0}},
           "routes": [{"source": "macro", "target": "grain", "depth": -30}]}
    assert resolve_modulation(neg, {"grain": 50.0})["grain"] == 20.0


def test_empty_matrix_returns_no_overrides():
    from app.modulation import resolve_modulation

    assert resolve_modulation({}, {"grain": 40.0}) == {}
    assert resolve_modulation(None, {"grain": 40.0}) == {}


def test_kwargs_apply_keeps_adjust_immutable():
    from app.adjust import Adjust
    from app.modulation import apply_modulation_to_kwargs

    kw = {"grain": 0.0, "adjust": Adjust(brightness=1.0)}
    mod = {"sources": {"macro": {"value": 1.0}},
           "routes": [{"source": "macro", "target": "brightness",
                       "depth": 50}]}
    out = apply_modulation_to_kwargs(kw, mod)
    assert out["adjust"].brightness == 2.5
    assert kw["adjust"].brightness == 1.0
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `& 'C:\venvs\dev\Scripts\python.exe' -m pytest tests/test_modulation.py -q -p no:cacheprovider --no-cov`
Expected: FAIL with `ImportError`/`AttributeError` for `eval_source`.

- [ ] **Step 3: Implement evaluation and application**

- `eval_lfo(cfg, t)`: `frac = (clamp(t) * loops + phase) % 1.0`; shapes:
  sine `0.5+0.5*sin(2π frac)`, triangle `1-abs(2*frac-1)`,
  saw `frac`, square `1.0 if frac < 0.5 else 0.0`; return signed by
  `bipolar`.
- `_eval_points(points, t)`: linear interpolation, clamp to endpoints
  (points already span `[0,1]`; loop close is baked in normalization).
- `eval_env(cfg, t, u)`: use `t` when `loop` else `u`.
- `eval_sh(cfg, t)`: `step = floor(clamp(t)*rate)`;
  `hashlib.md5(f"{seed}:{step}".encode()).digest()[:4]` → uint32 /
  `2**32 - 1`; signed by `bipolar`.
- `eval_source` dispatches on `kind`; macro returns `value` (unipolar,
  ignores time).
- `_curve(x, curve)`: apply `x*x` (exp) / `sqrt(|x|)` (log) to the
  magnitude, restore the sign.
- `resolve_modulation`: normalize; accumulate
  `curve(eval_source(...)) * depth/100 * (hi-lo)` per target; return
  `base.get(target, 0.0) + sum` clamped, only for targets with routes.
- `base_from_spec(spec)`: `MOD_TARGETS` attrs that actually exist on the
  spec (so `motion_amount` is skipped: it is preset/anim-only), plus
  `spec.adjust.to_dict()` when `Adjust`/dict.
- `base_from_kwargs(kwargs)`: same over `kwargs` and `kwargs["adjust"]`.
- `apply_values_to_kwargs(kwargs, vals)`: return a shallow-copied dict;
  skip keys absent from `kwargs`; for `ADJUST_TARGETS` build a copied
  `Adjust` from the current value (`Adjust(**{**adj.to_dict(), **vals})`,
  accepting `Adjust`, dict or `None` = `Adjust()` defaults) and assign it
  to `kwargs["adjust"]`; never mutate the caller's `Adjust`.
- `apply_modulation_to_spec`: resolve against `base_from_spec`, mutate the
  spec once, and skip values with no matching spec field/attribute
  (`motion_amount`). For `ADJUST_TARGETS` assign a copied `Adjust`
  (`spec.adjust` may be `None`: start from `Adjust()`), never the
  caller's object.
- `apply_modulation_to_kwargs`: `apply_values_to_kwargs(kwargs,
  resolve_modulation(mod, base_from_kwargs(kwargs), t, u))`.
- `resolve_preset`: return `preset` unchanged when `normalize_mod` is
  empty; else `copy.copy(preset)`, build the base from
  `{t: getattr(preset, t) for t in MOD_TARGETS}` (all targets are real
  `Preset` fields, including `motion_amount` and the adjust grades),
  `setattr` the resolved values, then set `p.mod = None` on the copy so
  a later `to_render_kwargs()` does not apply the matrix a second time.

- [ ] **Step 4: Run tests to verify they pass**

Run: `& 'C:\venvs\dev\Scripts\python.exe' -m pytest tests/test_modulation.py -q -p no:cacheprovider --no-cov`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add app/modulation.py tests/test_modulation.py
git commit -m "feat: evaluación y resolución de rutas de modulación"
```

---

### Task 3: Preset schema v4

**Files:**
- Modify: `app/preset_model.py` (dataclass field + `__post_init__`)
- Modify: `app/preset_schema.py` (`FIELDS`, `SCHEMA_VERSION`)
- Modify: `tests/test_presets.py:335-390`
- Modify: `tests/test_modulation.py`

**Interfaces:**
- Consumes: Tasks 1-2 (`normalize_mod`, `mod_signature`).
- Produces: `Preset.mod: dict | None`, `SCHEMA_VERSION == 4`, canonical
  roundtrip; `mod` is stack-kind passthrough in `FIELDS`.

- [ ] **Step 1: Write the failing tests**

```python
def test_schema_v4_mod_roundtrip():
    from app.presets import SCHEMA_VERSION, Preset

    assert SCHEMA_VERSION == 4
    p = Preset(name="t", mod={"routes": [
        {"source": "lfo1", "target": "grain", "depth": 25}]})
    d = p.to_dict()
    assert d["schema"] == 4
    assert d["mod"]["routes"][0]["depth"] == 25.0
    assert Preset.from_dict(d).mod == p.mod


def test_legacy_v3_without_mod_loads_none():
    from app.presets import Preset

    d = Preset(name="t").to_dict()
    d["schema"] = 3
    d.pop("mod")
    assert Preset.from_dict(d).mod is None


def test_garbage_mod_canonicalizes_to_none():
    from app.presets import Preset

    assert Preset(mod={"routes": [{"source": "nope",
                                   "target": "nope"}]}).mod is None
    assert Preset(mod={}).mod is None
    assert Preset.from_dict({"schema": 4, "name": "t",
                             "mod": "junk"}).mod is None
```

Also update the five assertions (three tests) that pin schema 3:
`tests/test_presets.py` lines 338, 365, 369, 381, 385. Keep the
legacy-migration assertions meaningful: v1→`linear_light`, v2→
`grain_shadows`, v3→`mod is None`.

- [ ] **Step 2: Run tests to verify they fail**

Run: `& 'C:\venvs\dev\Scripts\python.exe' -m pytest tests/test_presets.py tests/test_modulation.py -q -p no:cacheprovider --no-cov`
Expected: FAIL (schema still 3; `Preset` has no `mod`).

- [ ] **Step 3: Implement the schema change**

- In `Preset` add `mod: dict | None = None` as the last dataclass field.
- In `FIELDS` add `_Field("mod", "stack")` as the last entry.
- In `__post_init__`, make this the **first** statement of the method,
  before `if self.ratio == CUSTOM_RATIO: return` (otherwise custom-ratio
  presets keep an un-normalized `mod`):
  ```python
  from app.modulation import normalize_mod
  self.mod = normalize_mod(self.mod) or None
  ```
- In `SCHEMA_VERSION`, set `4` and append to the chain comment:
  `4: adds mod (preset modulation matrix, default None = off); missing key -> None`.
- `to_dict`/`from_dict` need no special case: `stack` is deep-copied and
  passed through; `__post_init__` canonicalizes.

- [ ] **Step 4: Run tests to verify they pass**

Run: `& 'C:\venvs\dev\Scripts\python.exe' -m pytest tests/test_presets.py tests/test_modulation.py -q -p no:cacheprovider --no-cov`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add app/preset_model.py app/preset_schema.py tests/test_presets.py tests/test_modulation.py
git commit -m "feat: campo mod en el preset (schema v4)"
```

---

### Task 4: Stills en t=0, scrub y fingerprints

**Files:**
- Modify: `app/pipeline.py` (`RenderSpec.from_preset`, `render_preset`)
- Modify: `app/render_params.py` (`preset_to_render_kwargs`)
- Modify: `app/preset_model.py` (`to_render_kwargs`, `meta`)
- Modify: `app/ui/video_controller.py` (`spec`)
- Modify: `app/ui/clip_recipe.py` (`_recipe_key`)
- Modify: `tests/test_ui_video.py:25`
- Modify: `tests/test_modulation.py`

**Interfaces:**
- Consumes: Task 2 `apply_modulation_to_spec`, `mod_signature`.
- Produces:
  - `RenderSpec.from_preset(..., mod_t: float | None = 0.0)`
  - `preset_to_render_kwargs(preset, phase=0, dpi=300, mod_t=0.0)`
  - `Preset.to_render_kwargs(phase=0, mod_t=0.0)`
  - `Preset.meta()["mod"] == mod_signature(self.mod)`
  - `video_controller.spec(win)["mod"] == mod_signature(preset.mod)`
  - `_recipe_key` ends with `|mod=<signature>`

- [ ] **Step 1: Write the failing tests**

```python
def test_still_applies_matrix_at_t0():
    from app.pipeline import RenderSpec
    from app.presets import Preset

    p = Preset(method="bayer4", palette="SLIME", brightness=1.0,
               mod={"sources": {"macro": {"value": 1.0}},
                    "routes": [{"source": "macro", "target": "brightness",
                                "depth": 50}]})
    kw = p.to_render_kwargs()
    assert kw["adjust"].brightness == 2.5
    plain = RenderSpec.from_preset(p, mod_t=None)
    assert plain.adjust.brightness == 1.0


def test_empty_matrix_is_byte_identical():
    from PIL import Image

    from app.pipeline import render_preset
    from app.presets import Preset

    img = Image.new("RGB", (48, 48), (120, 40, 200))
    a = render_preset(img, Preset(method="bayer4", palette="SLIME"))
    b = render_preset(img, Preset(method="bayer4", palette="SLIME", mod={}))
    assert a.tobytes() == b.tobytes()


def test_meta_carries_mod_signature():
    from app.modulation import mod_signature
    from app.presets import Preset

    p = Preset(mod={"routes": [{"source": "lfo1",
                                "target": "grain", "depth": 25}]})
    assert p.meta()["mod"] == mod_signature(p.mod) != "off"
    assert Preset().meta()["mod"] == "off"
```

Also update `tests/test_ui_video.py`:

```python
assert set(s) == {"size", "mode", "frames", "fps", "pingpong",
                  "envelopes", "mod"}
assert s["mod"] == "off"
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `& 'C:\venvs\dev\Scripts\python.exe' -m pytest tests/test_modulation.py tests/test_ui_video.py -q -p no:cacheprovider --no-cov`
Expected: FAIL (`brightness` unchanged; `mod` key missing).

- [ ] **Step 3: Implement the plumbing**

- Refactor `RenderSpec.from_preset` to build `spec = RenderSpec(...)`,
  then:
  ```python
  if mod_t is not None:
      from app.modulation import apply_modulation_to_spec
      apply_modulation_to_spec(spec, getattr(preset, "mod", None),
                               t=float(mod_t), u=float(mod_t))
  return spec
  ```
  `mod_t=None` disables matrix application (used by per-frame callers).
  Append `mod_t` as the **last** parameter: `render_preset` and other
  callers pass `phase`/`dpi` positionally.
- Still/default callers (`render_preset`, `batch`, `cli`, `render_preview_small`)
  keep `mod_t=0.0`, so they bake the matrix at `t=0` with no extra
  plumbing.
- `render_params.preset_to_render_kwargs` forwards `mod_t` into
  `from_preset` and keeps `bg_image`/`bg_image_id`.
- `Preset.to_render_kwargs` forwards `mod_t`.
- `Preset.meta()` adds `m["mod"] = mod_signature(self.mod)` just before
  the final `return m` (import inside the method to avoid cycles).
- `video_controller.spec` reads `preset = win.current_params()` inside a
  `try/except` and adds `"mod": mod_signature(getattr(preset, "mod",
  None))` (fallback `"off"`); keep the existing `envelopes` key.
- `clip_recipe._recipe_key` computes
  `mod = mod_signature(getattr(preset, "mod", None))` and returns
  `json.dumps(meta, ...) + "|env=" + env + "|mod=" + mod`.

- [ ] **Step 4: Run tests to verify they pass**

Run: `& 'C:\venvs\dev\Scripts\python.exe' -m pytest tests/test_modulation.py tests/test_ui_video.py tests/test_clip.py -q -p no:cacheprovider --no-cov`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add app/pipeline.py app/render_params.py app/preset_model.py app/ui/video_controller.py app/ui/clip_recipe.py tests/test_ui_video.py tests/test_modulation.py
git commit -m "feat: modulación en stills y fingerprints"
```

---

### Task 5: Clip, animación plana y partículas

**Files:**
- Modify: `app/anim/frames.py` (`iter_plain_frames`, `iter_dissolve_frames`, `iter_morph_frames`, `gif_dissolve_frames`, `gif_morph_frames`)
- Modify: `app/clip_dither.py` (`_spec_for`)
- Modify: `tests/test_modulation.py`

**Interfaces:**
- Consumes: Task 2 `resolve_modulation`, `apply_modulation_to_spec`,
  `resolve_preset`; Task 4 `mod_t=None`.
- Produces: per-frame `t=i/n`, `u=i/(n-1)` in plain frames and clip;
  particle paths bake `t=u=0` on a preset copy.

- [ ] **Step 1: Write the failing tests**

```python
def _mod_preset(**kwargs):
    from app.presets import Preset

    return Preset(method="bayer4", palette="SLIME", **kwargs)


def test_plain_frames_apply_mod_per_frame():
    from PIL import Image

    from app.gif import gif_frames

    img = Image.new("RGB", (48, 48), (120, 40, 200))
    mod = {"sources": {"lfo1": {"kind": "lfo", "shape": "sine", "loops": 1,
                                "phase": 0.0, "bipolar": False}},
           "routes": [{"source": "lfo1", "target": "grain", "depth": 100}]}
    a = gif_frames(img, _mod_preset(grain=0.0), frames=4, mode="both",
                   max_side=48)
    b = gif_frames(img, _mod_preset(grain=0.0, mod=mod), frames=4,
                   mode="both", max_side=48)
    assert [f.tobytes() for f in a] != [f.tobytes() for f in b]


def test_clip_spec_uses_loop_time_and_is_deterministic():
    from app.clip import _spec_for

    p = _mod_preset(grain=0.0, mod={
        "sources": {"lfo1": {"kind": "lfo", "shape": "sine", "loops": 1,
                             "phase": 0.0, "bipolar": False}},
        "routes": [{"source": "lfo1", "target": "grain", "depth": 100}]})
    s0 = _spec_for(p, 0, 4)
    s1 = _spec_for(p, 1, 4)
    assert s0.grain != s1.grain
    assert _spec_for(p, 1, 4).grain == s1.grain


def test_empty_matrix_clip_byte_identical():
    from PIL import Image

    from app.clip import dither_clip

    frames = [Image.new("RGB", (32, 32), (30, 200, 90)) for _ in range(4)]
    a = dither_clip(frames, _mod_preset())
    b = dither_clip(frames, _mod_preset(mod={}))
    assert [f.tobytes() for f in a] == [f.tobytes() for f in b]


def test_particle_mode_bakes_matrix_at_t0():
    from PIL import Image

    from app.gif import gif_frames

    img = Image.new("RGB", (32, 32), (120, 40, 200))
    mod = {"sources": {"macro": {"value": 1.0}},
           "routes": [{"source": "macro", "target": "brightness",
                       "depth": 50}]}
    a = gif_frames(img, _mod_preset(), frames=4, mode="dissolve",
                   max_side=32)
    b = gif_frames(img, _mod_preset(mod=mod), frames=4, mode="dissolve",
                   max_side=32)
    assert [f.tobytes() for f in a] != [f.tobytes() for f in b]
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `& 'C:\venvs\dev\Scripts\python.exe' -m pytest tests/test_modulation.py -q -p no:cacheprovider --no-cov`
Expected: FAIL (frames/clip identical; particle ignores `mod`).

- [ ] **Step 3: Implement per-frame application**

- `iter_plain_frames`:
  - `base_kwargs = preset_to_render_kwargs(preset, mod_t=None)`.
  - Right after `base_kwargs` is built, capture
    `mod_base = base_from_kwargs(base_kwargs)` (before `grain`/`dust`/
    `glitch` are neutralized). Once `base_amt` exists, do
    `mod_base["motion_amount"] = base_amt` (`motion_amount` is
    `Preset`-only, not in `RenderSpec`/kwargs).
  - `_mod = normalize_mod(getattr(preset, "mod", None))`.
  - Inside `_one(i)` compute `t=i/n`, `u=i/(n-1) if n > 1 else 0.0`,
    `mv = resolve_modulation(_mod, mod_base, t, u) if _mod else {}`.
  - Immediately after the `amt`/`drift_amt`/`grain_base` block (before
    `kwargs = dict(base_kwargs)` and `march_offset`), override the locals
    from `mv`: `amt = mv.get("motion_amount", amt)`,
    `drift_amt = mv.get("drift_amount", drift_amt)`,
    `grain_base = mv.get("grain", grain_base)`,
    `dust_base = mv.get("dust", base_dust)` (add the `dust_base = base_dust`
    local and use it in both the `mix` and `elif` grain/dust blocks) and
    `hue_base = mv.get("pre_hue", base_hue)`; use `hue_base` in the
    `want_hue` expression. The legacy `want_mod` (`mode == "mod"`) branch
    keeps reading `base_grain`/`base_dust` exactly like envelopes do
    today (that mode is not a matrix destination).
  - Build `vals = {k: v for k, v in mv.items() if k not in
    ("motion_amount", "drift_amount", "grain", "dust") and not
    (want_hue and k == "pre_hue")}` (when `want_hue` is on, `hue_base`
    already carries the modulated value; otherwise `pre_hue` lands in
    `kwargs`).
  - Immediately before `render(small, **kwargs)`, after the hue block,
    do `kwargs = apply_values_to_kwargs(kwargs, vals)`. This copies
    `adjust` when needed and skips keys absent from `kwargs`; do **not**
    use `kwargs.update(mv)` (e.g. `brightness` is not a `RenderSpec`
    field and `render()` does `RenderSpec(**kwargs)`).
- `_spec_for`:
  - `spec = RenderSpec.from_preset(..., mod_t=None)`.
  - Keep seeds/envelopes as today.
  - After them, `apply_modulation_to_spec(spec, getattr(preset, "mod",
    None), t=float(index)/max(1, int(n)), u=progress)`.
- Particle functions: at the top of `iter_dissolve_frames`,
  `iter_morph_frames`, `gif_dissolve_frames`, `gif_morph_frames`, do
  `preset = resolve_preset(preset, 0.0, 0.0)` when `preset is not
  None`. `resolve_preset` is a no-op for empty matrices and sets
  `mod=None` on its copy, so bytes stay identical and the matrix is
  baked exactly once.

- [ ] **Step 4: Run tests to verify they pass**

Run: `& 'C:\venvs\dev\Scripts\python.exe' -m pytest tests/test_modulation.py tests/test_motion.py tests/test_clip.py tests/test_gif.py -q -p no:cacheprovider --no-cov`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add app/anim/frames.py app/clip_dither.py tests/test_modulation.py
git commit -m "feat: modulación por frame en clip y animación"
```

---

### Task 6: Editor de curva y panel de matriz

**Files:**
- Create: `app/ui/curve_editor.py`
- Create: `app/ui/mod_controller.py`
- Modify: `app/ui/panels/animate.py:217-219`
- Modify: `app/ui/main_window.py` (`__init__`: `_mod` state)
- Modify: `app/ui/theme.qss` (badge rule)
- Create: `tests/test_mod_ui.py`

**Interfaces:**
- Consumes: Tasks 1-2.
- Produces:
  - `CurveEditor(QWidget)` with `points()`, `set_points(points)`,
    `pointsChanged` signal; 2..32 points in `[0,1]x[0,1]`.
  - `init_mod(win)`, `read_mod(win) -> dict`, `sync_mod(win)`,
    `clear_mod(win)`, `apply_mod(win, mod)`,
    `build_mod_section(win, layout)`, `set_mod_scrub(win, value)`,
    `sync_live_hint(win)`.
  - Widgets: `btn_mod_add`, `sld_mod_t`, `lbl_mod_t`,
    `lbl_mod_live_hint`, `cmb_mod_edit_source`, `cmb_mod_shape`,
    `spn_mod_loops`, `spn_mod_phase`, `chk_mod_bipolar`, `chk_mod_loop`,
    `curve_mod_env`, `sld_mod_macro`, `spn_mod_sh_seed`,
    `spn_mod_sh_rate`; per route row `cmb_mod_source_N`,
    `cmb_mod_target_N`, `spn_mod_depth_N`, `cmb_mod_curve_N`,
    `btn_mod_remove_N`.
  - `MOD_SOURCE_LABELS = {"lfo1": "LFO 1", "lfo2": "LFO 2",
    "env1": "Env 1", "env2": "Env 2", "macro": "Macro", "sh": "S&H"}`
    (module constant in `mod_controller`).
  - `MOD_TARGET_WIDGETS: dict[str, str]` mapping each `MOD_TARGETS` key
    to its bound widget attribute (`sld_grain`, `sld_bri`, `sld_motion`,
    `spn_glowrad`, `sld_grain_shadows`, `sld_duo_mid`, …; every target
    has a widget, verified against `params_build.BINDINGS`).
  - `win._mod_routes: list[dict]` of row widgets, `win._mod_source_cfg`,
    `win._mod_scrub: float`.

- [ ] **Step 1: Write the failing tests**

```python
# tests/test_mod_ui.py
from __future__ import annotations


def test_curve_editor_roundtrip_and_clamp(qt_app):
    from app.ui.curve_editor import CurveEditor

    ed = CurveEditor()
    ed.set_points([[0.0, 0.0], [0.5, 1.0], [1.0, 0.0]])
    assert ed.points() == [[0.0, 0.0], [0.5, 1.0], [1.0, 0.0]]
    ed.set_points([[0.0, 0.0], [1.0, 2.0]])
    assert ed.points()[-1] == [1.0, 1.0]


def test_mod_panel_adds_route_and_reads_canonical(window):
    from app.ui import mod_controller as mc

    mc.clear_mod(window)
    assert mc.read_mod(window) == {}
    window.btn_mod_add.click()
    assert len(window._mod_routes) == 1
    row = window._mod_routes[0]
    row["source"].setCurrentText("macro")
    row["target"].setCurrentText("grain")
    row["depth"].setValue(25.0)
    row["curve"].setCurrentText("linear")
    mod = mc.read_mod(window)
    assert mod["routes"] == [{"source": "macro", "target": "grain",
                              "depth": 25.0, "curve": "linear"}]
    assert window.sld_grain.property("modulated") is True


def test_apply_and_clear_mod(window):
    from app.ui import mod_controller as mc

    mc.apply_mod(window, {"routes": [{"source": "lfo1",
                                      "target": "grain", "depth": 40}]})
    assert len(window._mod_routes) == 1
    assert window._mod["routes"][0]["depth"] == 40.0
    mc.clear_mod(window)
    assert window._mod == {}
    assert window._mod_routes == []


def test_scrub_sets_session_time(window):
    from app.ui import mod_controller as mc

    mc.set_mod_scrub(window, 0.5)
    assert window._mod_scrub == 0.5
    assert "0.50" in window.lbl_mod_t.text()


def test_every_target_has_a_widget(window):
    from app.modulation import MOD_TARGETS
    from app.ui import mod_controller as mc

    assert set(MOD_TARGETS) == set(mc.MOD_TARGET_WIDGETS)
    for attr in mc.MOD_TARGET_WIDGETS.values():
        assert getattr(window, attr, None) is not None
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `$env:QT_QPA_PLATFORM="offscreen"; & 'C:\venvs\dev\Scripts\python.exe' -m pytest tests/test_mod_ui.py -q -p no:cacheprovider --no-cov`
Expected: FAIL (`app.ui.curve_editor` missing; `window.btn_mod_add` missing).

- [ ] **Step 3: Implement the curve editor and controller**

- `CurveEditor`: paint a grid and polyline; mouse press adds a point
  (or grabs the nearest within 8 px), drag moves it (endpoints keep
  `t=0`/`t=1`), right-click removes (never below 2). `set_points`
  clamps/sorts/dedupes and emits `pointsChanged` only when changed.
- Use this exact `MOD_TARGET_WIDGETS` mapping (verified against
  `params_build.BINDINGS`; custom getters included):
  ```python
  MOD_TARGET_WIDGETS = {
      "threshold": "sld_thr", "brightness": "sld_bri",
      "contrast": "sld_con", "saturation": "sld_sat",
      "midtones": "sld_mid", "highlights": "sld_high",
      "pre_blur": "sld_blur", "pre_hue": "sld_hue",
      "pre_smooth": "sld_smooth", "glow_radius": "spn_glowrad",
      "glow_intensity": "sld_glow", "grain": "sld_grain",
      "grain_shadows": "sld_grain_shadows", "detail": "sld_detail",
      "vignette": "sld_vig", "color_blend": "sld_color_blend",
      "duotone_mid": "sld_duo_mid", "split_tone": "sld_split",
      "fade": "sld_fade", "dust": "sld_dust", "jpeg": "sld_jpeg",
      "post_blur": "sld_postblur", "drift_amount": "sld_drift",
      "drift_position": "sld_drift_position", "motion_amount": "sld_motion",
      "paste_opacity": "sld_paste_op", "bg_angle": "sld_bg_angle",
      "bg_scale": "sld_bg_scale",
  }
  ```
- `mod_controller`:
  - Every public function tolerates missing widgets (`getattr(...,
    None)`); `read_mod` returns `{}` before the panel exists, because
    `current_params()` can run headless/early.
  - `init_mod`: `win._mod = normalize_mod(getattr(win, "_mod", None))`,
    `win._mod_scrub = 0.0`, `win._mod_source_cfg = {}`; `build_mod_section`
    calls it first (idempotent, so an early/extra call is harmless).
  - `read_mod`: route rows → `routes`; `sources = dict(win._mod_source_cfg)`
    (only referenced ids survive); `normalize_mod`. No widget mutation
    and no scrub reset (safe to call from `current_params()` on every
    render).
  - `_rebuild_routes(win, routes)`: clear `win._mod_routes_box`, create
    one row per route; connect each widget to `sync_mod`; store row
    dicts.
  - `sync_mod`: guard `_mod_syncing`; capture the visible source editor
    into `win._mod_source_cfg[selected]` first, then
    `win._mod = read_mod(win)`, call `mark_modulated(win)` and
    `win._schedule_refresh()`.
  - `apply_mod`: canonicalize, **always** reset scrub to 0, populate
    `_mod_source_cfg`, rebuild rows, refresh the editor and badges under
    a `_mod_syncing` guard so widget signals do not re-capture stale
    values. Only preset/undo/.trakk callers use `apply_mod`; live edits
    go through `sync_mod`.
  - `clear_mod`: set `{}`, reset scrub, clear `_mod_source_cfg`, rebuild
    empty rows, clear badges, refresh.
  - `build_mod_section`: header, `lbl_mod_live_hint`, routes box,
    `btn_mod_add`, source editor row, `curve_mod_env` (hidden unless
    env selected), macro slider, S&H seed/rate, scrub row. ComboBox item
    text is the canonical id (`lfo1`, `grain`, `linear`, …) so
    `setCurrentText` works; `MOD_SOURCE_LABELS`/`target.replace("_", "
    ").title()` feed tooltips, badges and the editor header. Call
    `sync_live_hint(win)` once and
    connect `win.cmb_video_mode.currentTextChanged` to
    `sync_live_hint(win)` (inside `try/except`) so switching to
    dissolve/morph updates the hint.
  - `mark_modulated`: derive targets from `win._mod["routes"]`; for
    each target resolve its widget via `MOD_TARGET_WIDGETS`, set
    `widget.setProperty("modulated", True/False)` + repolish, and
    add/update a child `QLabel("M")` with objectName `modBadge` at the
    widget's bottom-right (skip missing widgets with `getattr(...,
    None)`). Remove badges when a target is no longer routed. Set a
    tooltip listing `source -> depth% curve`.
  - `sync_live_hint`: read `mode = win._gif_anim_mode()` and
    `clip = clip_controller.motion_source(win) == "clip"`. If `mode` is
    `dissolve`/`morph` → "Dissolve/Morph bake the matrix at t=0 (the
    dither is made once)."; elif `clip` → "Clip: matrix is live per
    frame (motion_amount is still-only)."; else → "Stills render at
    t=0; Scrub previews other times."
  - `set_mod_scrub`: clamp 0..1, update `win._mod_scrub` and
    `lbl_mod_t`, `win._schedule_refresh()`.
- In `MainWindow.__init__`, next to `self._envelopes: dict = {}`, add
  `self._mod: dict = {}`, `self._mod_scrub: float = 0.0` and
  `self._mod_source_cfg: dict = {}` (so `current_params()` and
  `_render_kwargs` are safe before the panel is built).
- In `animate.py`, replace `build_envelope_section(win, details)` with
  `build_mod_section(win, details)` (the legacy builder stays exported
  and unused; its widget readers already tolerate missing widgets).
- Add to `theme.qss`:
  ```css
  QLabel#modBadge { color: #E8A33D; font-weight: 700; font-size: 9px;
                    background: transparent; }
  ```

- [ ] **Step 4: Run tests to verify they pass**

Run: `$env:QT_QPA_PLATFORM="offscreen"; & 'C:\venvs\dev\Scripts\python.exe' -m pytest tests/test_mod_ui.py -q -p no:cacheprovider --no-cov`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add app/ui/curve_editor.py app/ui/mod_controller.py app/ui/panels/animate.py app/ui/main_window.py app/ui/theme.qss tests/test_mod_ui.py
git commit -m "feat: panel de matriz de modulación y editor de curva"
```

---

### Task 7: Estado de UI, persistencia y avisos por modo

**Files:**
- Modify: `app/ui/params_build.py` (`build_params_dict`,
  `build_params_from_dict`, `apply_preset_obj`)
- Modify: `app/ui/project_flow.py` (reset + snapshot)
- Modify: `app/ui/main_window.py` (`_render_kwargs`)
- Modify: `app/ui/clip_state.py` (call `mod_controller.sync_live_hint`)
- Modify: `tests/test_mod_ui.py`
- Modify: `tests/test_motion.py:384-399`
- Modify: `tests/test_clip.py:845-855`

**Interfaces:**
- Consumes: Task 6 controller; Task 4 `mod_t`.
- Produces: `current_params().mod` roundtrip, preset apply/undo/.trakk,
  recipe key, scrub-driven still preview, mode hint.

- [ ] **Step 1: Write the failing tests**

```python
def test_current_params_carry_mod(window):
    from app.ui import mod_controller as mc

    mc.apply_mod(window, {"routes": [{"source": "lfo1",
                                      "target": "grain", "depth": 30}]})
    p = window.current_params()
    assert p.mod == window._mod
    assert p.meta()["mod"] != "off"


def test_recipe_key_changes_with_mod(window):
    from app.ui import mod_controller as mc
    from app.ui.clip_recipe import _recipe_key

    before = _recipe_key(window)
    mc.apply_mod(window, {"routes": [{"source": "lfo1",
                                      "target": "grain", "depth": 30}]})
    assert _recipe_key(window) != before


def test_apply_preset_obj_replaces_mod(window):
    from app.presets import Preset
    from app.ui import mod_controller as mc

    p = Preset(mod={"routes": [{"source": "macro",
                                "target": "grain", "depth": 50}]})
    window._apply_preset_obj(p)
    assert window._mod == p.mod
    assert window.sld_grain.property("modulated") is True


def test_scrub_reaches_render_kwargs(window):
    from app.ui import mod_controller as mc

    mc.apply_mod(window, {
        "sources": {"env1": {"kind": "env", "loop": False,
                             "bipolar": False,
                             "points": [[0, 0], [1, 1]]}},
        "routes": [{"source": "env1", "target": "brightness",
                    "depth": 50}]})
    mc.set_mod_scrub(window, 0.0)
    a = window._render_kwargs()["adjust"].brightness
    mc.set_mod_scrub(window, 1.0)
    assert window._render_kwargs()["adjust"].brightness != a
```

Update the two old widget pins:

```python
# tests/test_motion.py (replace test_envelope_widgets_session_only)
def test_mod_widgets_are_preset_state(window):
    from app.ui import mod_controller as mc

    assert mc.read_mod(window) == {}
    assert window.current_params().meta()["mod"] == "off"
    # Session envelopes stay out of the preset metadata.
    assert "envelopes" not in window.current_params().meta()
    mc.apply_mod(window, {"routes": [{"source": "lfo1",
                                      "target": "grain", "depth": 30}]})
    assert window.current_params().mod["routes"][0]["depth"] == 30.0
    mc.clear_mod(window)
    assert mc.read_mod(window) == {}

# tests/test_clip.py (replace test_motion_envelope_rests_on_clip)
def test_mod_hint_rests_on_clip(window):
    from app.ui import clip_controller as cc

    assert cc.motion_source(window) == "still"
    assert "t=0" in window.lbl_mod_live_hint.text()
    _open_clip_strip(window)
    assert cc.motion_source(window) == "clip"
    assert "clip" in window.lbl_mod_live_hint.text().lower()
    cc.close_clip(window)
    assert cc.motion_source(window) == "still"
    assert "t=0" in window.lbl_mod_live_hint.text()
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `$env:QT_QPA_PLATFORM="offscreen"; & 'C:\venvs\dev\Scripts\python.exe' -m pytest tests/test_mod_ui.py tests/test_motion.py tests/test_clip.py -q -p no:cacheprovider --no-cov`
Expected: FAIL (`current_params().mod` is `None`, recipe key unchanged,
old envelope widgets gone).

- [ ] **Step 3: Wire the state**

- `build_params_dict`: add `"mod": read_mod(win)` (local import of
  `mod_controller`).
- `build_params_from_dict`: pass `mod=data.get("mod")` to `Preset(...)`.
- `apply_preset_obj` (defined in `params_build.py`; re-exported by
  `params_controller` and called through `MainWindow._apply_preset_obj`):
  before `win.refresh()`, call
  `mod_controller.apply_mod(win, getattr(p, "mod", None))` (import inside
  the function to avoid a cycle).
- `project_flow` reset path: call `mod_controller.clear_mod(win)`
  alongside the legacy `_env.clear_envelopes(win)`.
- `_project_snapshot`: `preset_dict` already carries `mod`. Keep the
  legacy `envelopes` key for `.trakk` v1 but read it from
  `dict(getattr(win, "_envelopes", {}) or {})`: after the widget rows are
  gone, `read_envelopes` always returns `{}` and would silently drop
  envelopes restored from an old `.trakk` on re-save.
- `MainWindow._render_kwargs`: return
  `self.current_params().to_render_kwargs(mod_t=float(getattr(self,
  "_mod_scrub", 0.0) or 0.0))`.
- `clip_state`: after `_env.sync_envelope_source(win)` call
  `mod_controller.sync_live_hint(win)`; import inside `try/except`.
- `video_controller.spec` already includes `mod` from Task 4; confirm
  the test key set.

- [ ] **Step 4: Run tests to verify they pass**

Run: `$env:QT_QPA_PLATFORM="offscreen"; & 'C:\venvs\dev\Scripts\python.exe' -m pytest tests/test_mod_ui.py tests/test_motion.py tests/test_clip.py tests/test_ui_video.py tests/test_delivery.py -q -p no:cacheprovider --no-cov`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add app/ui/params_build.py app/ui/project_flow.py app/ui/main_window.py app/ui/clip_state.py tests/test_mod_ui.py tests/test_motion.py tests/test_clip.py
git commit -m "feat: persistencia y preview de la matriz de modulación"
```

---

### Task 8: Documentación, CHANGELOG y gate completo

**Files:**
- Modify: `CHANGELOG.md` (new `## [2.21.0] (sin publicar)`)
- Modify: `app/__init__.py` (`__version__ = "2.21.0"`)
- Modify: `docs/superpowers/specs/2026-12-07-modulation-matrix-design.md` (mark implemented after the gate)
- Test: full suite, fuzz, flake8

**Interfaces:**
- Consumes: Tasks 1-7.
- Produces: release note in Spanish, version bump, clean gate.

- [ ] **Step 1: Write the CHANGELOG entry**

Add above `## [2.20.0]`:

```markdown
## [2.21.0] (sin publicar) — Matriz de modulación por preset
- Matriz de modulación guardada en el preset (schema 4): 2 LFO (forma,
  1-8 ciclos, fase, bipolar/unipolar), 2 envelopes de puntos
  (loop/one-shot), 1 macro y 1 random S&H con semilla. Rutas
  origen → destino con profundidad % y curva lineal/exp/log; varias
  rutas al mismo destino se suman y se clampean. Defaults apagados:
  `mod=None`/`{}` produce bytes idénticos y no toca
  `tests/reference_hashes.json`.
- Stills se renderizan en t=0 (scrub de autoría solo para preview); el
  clip y la animación plana resuelven `t=i/n` por frame; Dissolve/Morph
  hornean t=0 porque el dither se hace una vez (la UI lo avisa). La
  matriz viaja en `.trakk`, batch, presets y undo; `meta()` y las
  fingerprints incluyen su firma.
- UI: panel de rutas + editor de curva + scrub en MOTION → Details,
  badge `M` en cada destino modulado, y el hint honesto por modo. Las
  tres filas de envelopes legacy siguen existiendo en el motor por
  compatibilidad, pero la UI deja de editarlas. Pines en
  `tests/test_modulation.py` y `tests/test_mod_ui.py`; diseño en
  `docs/superpowers/specs/2026-12-07-modulation-matrix-design.md`.
```

- [ ] **Step 2: Bump the version**

Change `app/__init__.py` to `__version__ = "2.21.0"`.

- [ ] **Step 3: Run the full gate**

```powershell
$env:QT_QPA_PLATFORM="offscreen"
& 'C:\venvs\dev\Scripts\python.exe' -m pytest tests -m "not slow" -n auto -q -p no:cacheprovider --no-cov
& 'C:\venvs\dev\Scripts\python.exe' tools/fuzz_presets.py --cases 120 --seed 7
& 'C:\venvs\dev\Scripts\python.exe' -m flake8 app tests --max-line-length=120
```

Expected: pytest green (2 skips allowed), fuzz `120/120 ok`, flake8
0 issues. If `tests/reference_hashes.json` changes, stop: the empty
matrix path is not byte-identical.

- [ ] **Step 4: Mark the spec implemented**

Change the spec status line to `**Estado:** implementado (dic-2026).`
Do not rewrite the design.

- [ ] **Step 5: Commit**

```bash
git add CHANGELOG.md app/__init__.py docs/superpowers/specs/2026-12-07-modulation-matrix-design.md
git commit -m "docs: matriz de modulación 2.21.0"
```

---

## Self-Review Notes

- **Spec coverage:** model (§Task 1), sources/time (§Task 2), destinations
  and adjust targets (§Tasks 1-2), preset/schema (§Task 3), still/t=0/
  scrub/fingerprints (§Task 4), clip/plain/particles (§Task 5), UI/routes/
  curve/badge/scrub (§Task 6), persistence/mode hints (§Task 7), docs/gate
  (§Task 8).
- **Type consistency:** `mod` is `dict | None`; `mod_t: float | None`
  (None = disabled); `resolve_modulation` returns only targets with
  routes; `resolve_preset` returns the same object when empty.
- **Review Focus coverage:** empty matrix bytes (Tasks 4-5), loop edges
  (Task 2), sum/clamp (Task 2), legacy/corrupt mod (Task 3), scrub/preset
  apply (Tasks 6-7), particle bake/hint (Tasks 5 and 7).
- **Implementation invariants that are easy to get wrong:** `mod` is
  normalized at the very top of `__post_init__` (before the custom-ratio
  early return); `motion_amount` is a `Preset` field but **not** a
  `RenderSpec` field, so spec/kwargs application skips it; `resolve_preset`
  clears `mod` on its copy to avoid double application; per-frame plain
  animation applies through `apply_values_to_kwargs`, never
  `kwargs.update`; `MOD_TARGET_WIDGETS` covers all 28 targets;
  `apply_preset_obj` is defined in `params_build.py` (params_controller
  only re-exports it); `.trakk` save reads `win._envelopes` because the
  legacy envelope widgets no longer exist.
- **Proportion:** tests carry exact values; implementation is specified by
  signatures and invariants, not full bodies.
