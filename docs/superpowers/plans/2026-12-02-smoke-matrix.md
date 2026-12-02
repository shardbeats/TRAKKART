# Smoke Matrix Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Cada combinación motor×paleta (más ED con serpentine) renderiza a tamaño pequeño sin reventar, en la puerta de cada pieza.

**Architecture:** Solo tests: nuevo `tests/test_smoke_matrix.py` parametrizado que itera `METHODS` (sin hardcodear) × paletas reales `[None, SLIME, VAPOR, EMBER]` a 32px + fila `ED_METHODS` × `serpentine=True`; asserts de humo (Image, tamaño, `convert("RGB")`); línea de gate en `QA.md`.

**Tech Stack:** pytest (parametrización), Pillow, `app.dither.METHODS`, `app.kernels.ED_METHODS`, `app.palettes.PALETTES`, flake8.

**Spec:** `docs/superpowers/specs/2026-12-02-smoke-matrix-design.md`

## Global Constraints

- Offline, sin deps nuevas; nada a `requirements.txt`.
- Commits en español; flake8 `--max-line-length=120` limpio antes de cada commit.
- Sin cambios en `app/` (pieza solo-tests); export intacto.
- `git add` explícito; no `.superpowers/`.
- Puerta por pieza: `pytest tests -m 'not slow' -n auto -q -p no:cacheprovider --no-cov` con `$env:QT_QPA_PLATFORM='offscreen'` EXIT 0 + `tools/fuzz_presets.py --cases 120 --seed 7` ok + flake8 0 en trackeados; push al final de la pieza.

## Review Focus

- Corre dentro de la puerta (`not slow`): 32px y asserts baratos; si supera ~60s en la máquina de referencia, el plan está mal dimensionado.
- Métodos nuevos entran solos (itera `METHODS`, no lista fija); el pin de conteo sigue en `test_dither.py`.
- Solo paletas built-in: Lospec/usuario y `SOURCE` quedan fuera por diseño (vía de extracción aparte), no por olvido.
- Sin asserts de píxeles: un cambio intencional de look no debe romper el humo (los hashes son la pieza posterior con `--bless`).
- Si algún método exige tamaño mínimo (p. ej. `ascii`/`edges`), el test lo documenta con `xfail` estricto o tamaño adaptado, no con `try/except` silencioso.

---

### Task 1: `tests/test_smoke_matrix.py` (matriz + fila serpentine)

**Files:**
- Create: `tests/test_smoke_matrix.py`
- Test: (el fichero es el test)

**Interfaces:**
- Consumes: `app.dither.METHODS` + `apply_method`, `app.kernels.ED_METHODS`, `app.palettes.PALETTES`.
- Produces: `test_smoke_method_palette[method-palette]`, `test_smoke_ed_serpentine[kernel]`.

- [ ] **Step 1: Write the tests**

```python
import pytest
from PIL import Image
from app.dither import METHODS, apply_method
from app.kernels import ED_METHODS
from app.palettes import PALETTES

PALETTE_CASES = {"none": None, "SLIME": PALETTES["SLIME"],
                 "VAPOR": PALETTES["VAPOR"], "EMBER": PALETTES["EMBER"]}

def _img(size=32): ...  # patrón de tests/test_dither.py::_img adaptado a 32px

@pytest.mark.parametrize("method", list(METHODS))
@pytest.mark.parametrize("pname,pal", list(PALETTE_CASES.items()))
def test_smoke_method_palette(method, pname, pal):
    out = apply_method(_img(), method=method, palette=pal)
    assert isinstance(out, Image.Image)
    assert out.size == (32, 32)
    out.convert("RGB")

@pytest.mark.parametrize("kernel", list(ED_METHODS))
def test_smoke_ed_serpentine(kernel):
    out = apply_method(_img(), method=kernel, palette=PALETTES["SLIME"], serpentine=True)
    assert isinstance(out, Image.Image) and out.size == (32, 32)
```

(El implementador confirma contra `test_dither.py::_img` el tamaño/forma exactos y que todos los métodos preservan tamaño a 32px; si alguno no, documenta el caso en vez de tragárselo.)

- [ ] **Step 2: Run tests to verify they pass** (pieza solo-tests: el "rojo" es el fichero inexistente; se verifica el verde + tiempo)

```bash
$env:QT_QPA_PLATFORM='offscreen'; C:\venvs\dev\Scripts\python.exe -m pytest tests/test_smoke_matrix.py -q -p no:cacheprovider --no-cov
```

Expected: PASS en segundos (medir con `--durations=5`; si >60s, reducir a 24px o revisar).

- [ ] **Step 3: Commit**

```bash
git add tests/test_smoke_matrix.py
git commit -m "test(smoke): matriz motorxpaleta + ED serpentine a 32px"
```

### Task 2: Gate en QA + puerta + push

**Files:**
- Modify: `QA.md`, `ROADMAP.md`, `CHANGELOG.md`

- [ ] **Step 1: Docs** — QA.md línea de gate humo (qué corre: `pytest tests/test_smoke_matrix.py`, dónde en la puerta). ROADMAP: tachar ítem. CHANGELOG entrada en curso.

- [ ] **Step 2: Puerta completa + push** (la puerta ya incluye el humo al ser `not slow`)

```bash
$env:QT_QPA_PLATFORM='offscreen'; C:\venvs\dev\Scripts\python.exe -m pytest tests -m 'not slow' -n auto -q -p no:cacheprovider --no-cov
C:\venvs\dev\Scripts\python.exe tools/fuzz_presets.py --cases 120 --seed 7
C:\venvs\dev\Scripts\flake8 --max-line-length=120 $(git ls-files 'app/*.py' 'tests/*.py' 'tools/*.py' | Select-Object)
git add QA.md ROADMAP.md CHANGELOG.md docs/superpowers/plans/2026-12-02-smoke-matrix.md docs/superpowers/specs/2026-12-02-smoke-matrix-design.md
git commit -m "docs(smoke): gate matriz motorxpaleta"
git push origin main
```
