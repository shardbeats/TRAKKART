# Linear Light Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Opt-in `linear_light` que trama ED/ordered/hilbert en luz lineal (EOTF sRGB exacta), OFF por defecto con todo byte-idéntico.

**Architecture:** EOTF + wrapper en `app/dither.py::apply_method`; campo en `Preset` (FIELDS + schema 1→2) → `RenderSpec` + `BASE_FIELDS` + call-site; `chk_linear` en Document gateado como serpentine.

**Tech Stack:** Python, numpy, Pillow, PySide6, pytest offscreen, flake8.

**Spec:** `docs/superpowers/specs/2026-12-02-linear-light-design.md`

## Global Constraints

- Offline, sin deps nuevas; nada a `requirements.txt`.
- Commits en español; flake8 `--max-line-length=120` limpio antes de cada commit.
- Export intacto con OFF (pines P9 sin re-bless); canonical hashes verdes.
- `git add` explícito; no `.superpowers/`, no scratch.
- Puerta por pieza: `pytest tests -m 'not slow' -n auto -q -p no:cacheprovider --no-cov` con `$env:QT_QPA_PLATFORM='offscreen'` EXIT 0 + `tools/fuzz_presets.py --cases 120 --seed 7` ok + flake8 0 en trackeados; push al final de la pieza.

## Review Focus

- OFF = byte-identical: ningún test existente cambia (P9 incluido, sin re-bless).
- Solo ED + ORDERED + hilbert responden; cmyk/ascii/edges ignoran el flag (pineado).
- La clave de stage-cache incluye el flag (BASE_FIELDS) — cambiarlo re-renderiza, no reusa base gamma.
- Legacy sin clave → False; schema 2 roundtrip.
- EOTF exacta (no gamma 2.2 aproximada), roundtrip pineado.

---

### Task 1: EOTF + wrapper en `dither.py` + tests

**Files:**
- Modify: `app/dither.py` (`_srgb_to_linear`, `_linear_to_srgb`, `apply_method(..., linear_light=False)`)
- Test: `tests/test_dither.py` (añadir `test_linear_*`) o nuevo `tests/test_linear_light.py` (preferido: fichero propio)

**Interfaces:**
- Consumes: `ED_METHODS`, `ORDERED_MAPS`, `error_diffusion`, `ordered`, `hilbert_diffusion`.
- Produces: `apply_method(..., linear_light=False)`; conversores (privados).

- [ ] **Step 1: Write the failing tests**

```python
def test_srgb_linear_roundtrip(): ...  # ida y vuelta 0..255 ≈ identidad (±1)
def test_linear_ed_differs_from_gamma(): ...  # gradiente: floyd linear != floyd gamma, ambos válidos
def test_linear_off_is_default_identical(): ...  # apply_method(m, linear_light=False) == apply_method(m) byte-identical
def test_linear_ignored_by_specials(): ...  # cmyk/ascii/edges: flag no cambia nada (o documenta qué sí)
```

(El implementador fija el canónico: gradiente determinista; `hilbert`/`ordered` incluidos; `cmyk` necesita lpi/dpi — usar defaults.)

- [ ] **Step 2: Run tests to verify they fail** — FAIL (parámetro no existe).

```bash
C:\venvs\dev\Scripts\python.exe -m pytest tests/test_linear_light.py -q -p no:cacheprovider --no-cov
```

- [ ] **Step 3: Implement en `dither.py`**

EOTF sRGB exacta vectorizada (numpy): `lin = c/12.92 if c<=0.04045 else ((c+0.055)/1.055)^2.4`, inversa exacta. En `apply_method`: `if linear_light and method in (ED + ORDERED + hilbert): img2 = lin(img); pal2 = lin(paleta o None→None); thr2 = lin(t/255)*255; out = motor(img2, pal2, thr2, ...mismos args); return delin(out)`. Conversiones en float32, redondeo al volver a uint8.

- [ ] **Step 4: Tests + flake8 + commit**

```bash
C:\venvs\dev\Scripts\python.exe -m pytest tests/test_linear_light.py tests/test_dither.py tests/test_reference_hashes.py -q -p no:cacheprovider --no-cov
C:\venvs\dev\Scripts\flake8 --max-line-length=120 app/dither.py tests/test_linear_light.py
git add app/dither.py tests/test_linear_light.py
git commit -m "feat(dither): luz lineal opt-in (EOTF exacta, OFF identico)"
```

### Task 2: Plumbing preset→spec→cache + UI + schema 2

**Files:**
- Modify: `app/presets.py` (FIELDS + dataclass + SCHEMA 2 + docstring), `app/pipeline.py` (RenderSpec + from_preset + as_kwargs + BASE_FIELDS + call-site), `app/ui/panels/document.py` (`chk_linear`), `app/ui/params_controller.py` (get/set + gate)
- Test: `tests/test_presets.py` (+ `test_linear_schema_*`), `tests/test_ui_a11y.py`? no — test UI en `tests/test_ui_render.py`? (El implementador elige el fichero UI existente que pine toggles; si ninguno encaja, añade al de presets/render.)

**Interfaces:**
- Consumes: `apply_method(..., linear_light)` (Task 1).
- Produces: `Preset.linear_light`, `RenderSpec.linear_light`, UI toggle gateado.

- [ ] **Step 1: Tests**

```python
def test_linear_schema_v2_roundtrip(): ...  # to_dict lleva schema==2 y linear_light; from_dict legacy (sin clave) → False
def test_linear_flag_reaches_render(): ...  # preset con linear True → render difiere de OFF; OFF == baseline
def test_linear_cache_key_includes_flag(): ...  # cambiar el flag bustea la stage-cache (dos renders, o clave distinta)
def test_linear_checkbox_gated(...): ...  # ED → enabled; cmyk → disabled; toggle cambia preset y refresca
```

- [ ] **Step 2: Implementar plumbing + UI** según spec (gate espejo de `_sync_method_gated`: enabled para ED+ORDERED+hilbert; tooltip; orden tab razonable — tras serpentine).

- [ ] **Step 3: Tests + flake8 + commit** (incluye `tests/test_reference_hashes.py` para probar que OFF no mueve píxeles).

```bash
C:\venvs\dev\Scripts\python.exe -m pytest tests/test_presets.py tests/test_linear_light.py tests/test_reference_hashes.py tests/test_ui_render.py -q -p no:cacheprovider --no-cov
C:\venvs\dev\Scripts\flake8 --max-line-length=120 <ficheros>
git add <solo listados>
git commit -m "feat(lineal): preset/spec/cache/UI + schema 2 (OFF intacto)"
```

### Task 3: Docs + puerta + push

**Files:**
- Modify: `MANUAL.md` (línea luz lineal opt-in), `QA.md` (gate: ON cambia ED, OFF idéntico + hashes verdes), `ROADMAP.md` (luz lineal → done), `CHANGELOG.md` (entrada en curso)

- [ ] **Step 1: Docs** — MANUAL dónde vive Serpentine; QA gate; ROADMAP done-note; CHANGELOG.

- [ ] **Step 2: Puerta completa + push**

```bash
$env:QT_QPA_PLATFORM='offscreen'; C:\venvs\dev\Scripts\python.exe -m pytest tests -m 'not slow' -n auto -q -p no:cacheprovider --no-cov
C:\venvs\dev\Scripts\python.exe tools/fuzz_presets.py --cases 120 --seed 7
C:\venvs\dev\Scripts\flake8 --max-line-length=120 $(git ls-files 'app/*.py' 'tests/*.py' 'tools/*.py' | Select-Object)
git add MANUAL.md QA.md ROADMAP.md CHANGELOG.md docs/superpowers/plans/2026-12-02-linear-light.md docs/superpowers/specs/2026-12-02-linear-light-design.md
git commit -m "docs(lineal): luz lineal opt-in + puerta"
git push origin main
```

Si el gate falla por causa ajena: reintentar una vez, con el fallo exacto.
