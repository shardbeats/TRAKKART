# Atomic Export Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Un corte a mitad de escritura nunca deja un fichero con nombre válido y contenido corrupto (o está el anterior o el nuevo completo).

**Architecture:** `tempfile.mkstemp` + `os.replace` dentro de `_save_raster` (`app/exporter.py:266`), único punto por el que pasan todos los raster; `save_tiff_still` delega en él con nueva rama `fmt=="tiff"`; en excepción se borra el tmp y se re-eleva.

**Tech Stack:** Python stdlib (`tempfile`, `os`), Pillow, pytest, flake8.

**Spec:** `docs/superpowers/specs/2026-12-02-atomic-export-design.md`

## Global Constraints

- Offline, sin deps nuevas; nada a `requirements.txt`.
- Commits en español; flake8 `--max-line-length=120` limpio antes de cada commit.
- Bundle byte-identical: la suite de export existente pasa sin re-bendecir.
- `git add` explícito; no `.superpowers/`.
- Puerta por pieza: `pytest tests -m 'not slow' -n auto -q -p no:cacheprovider --no-cov` con `$env:QT_QPA_PLATFORM='offscreen'` EXIT 0 + `tools/fuzz_presets.py --cases 120 --seed 7` ok + flake8 0 en trackeados; push al final de la pieza.

## Review Focus

- El tmp vive en el mismo directorio que el destino — `os.replace` solo es atómico dentro del mismo filesystem.
- Fallo a mitad de `save` → destino ausente (no parcial) + sin restos `.tmp_*` en el dir.
- `save_tiff_still` delegada produce bytes idénticos (misma compresión `tiff_lzw`, mismos tags dpi).
- La lógica `overwrite="rename"/"skip"` no cambia (está por encima, en `export_with_options`).
- Writers con streaming (GIF/MP4 animados) quedan fuera: documentado como no-objetivo, no como olvido.

---

### Task 1: Tmp + replace en `_save_raster` (+ rama tiff y delegación)

**Files:**
- Modify: `app/exporter.py` (`_save_raster`, `save_tiff_still`)
- Test: `tests/test_export_atomic.py` (nuevo)

**Interfaces:**
- Consumes: firma actual `_save_raster(img, path, fmt, quality, dpi)` (se mantiene).
- Produces: misma firma, escritura atómica; `save_tiff_still(img, path, dpi)` delegando.

- [ ] **Step 1: Write the failing tests**

```python
def test_save_raster_failure_leaves_no_partial(tmp_path, monkeypatch):
    from PIL import Image
    from app import exporter
    monkeypatch.setattr(Image.Image, "save", lambda *a, **k: 1/0)
    dest = tmp_path / "cover.png"
    with pytest.raises(ZeroDivisionError):
        exporter._save_raster(Image.new("RGB", (8, 8)), dest, "png", 90, None)
    assert not dest.exists()
    assert list(tmp_path.glob(".tmp_*")) == []

def test_save_raster_success_bytes_unchanged(tmp_path):
    ...  # exporta fixture pequeña y compara bytes contra baseline histórico de tests/test_export.py (el implementador reusa la fixture exacta)

@pytest.mark.parametrize("fmt", ["png", "jpg", "webp"])
def test_all_raster_formats_roundtrip(fmt, tmp_path): ...

def test_save_tiff_still_keeps_tags_and_bytes(tmp_path):
    ...  # dpi=(300,300) en tags (PIL: img.tag / info), LZW; compara con comportamiento previo
```

- [ ] **Step 2: Run tests to verify they fail** — FAIL (fichero/funciones no existen; el test de fallo parcial falla porque el destino parcial sí queda).

```bash
C:\venvs\dev\Scripts\python.exe -m pytest tests/test_export_atomic.py -q -p no:cacheprovider --no-cov
```

- [ ] **Step 3: Implement en `app/exporter.py`**

`_save_raster`: crea tmp con `tempfile.mkstemp(dir=path.parent, prefix=".tmp_", suffix=path.suffix)`; ejecuta el cuerpo actual de `save` contra el tmp (misma rama por formato + nueva `tiff`: `img.save(tmp, "TIFF", compression="tiff_lzw", **kw)`); `os.replace(tmp, path)`; en `except`: `unlink(tmp, missing_ok=True)` y re-elevar. `save_tiff_still(img, path, dpi)` → `return _save_raster(img, Path(path), "tiff", quality=..., dpi=dpi)` verificando antes que los kwargs coinciden con los actuales (el implementador lee `save_tiff_still` líneas ~74-85 y preserva quality/compresión).

- [ ] **Step 4: Run tests to verify they pass** (nuevo fichero + suite de export existente para byte-identidad)

```bash
C:\venvs\dev\Scripts\python.exe -m pytest tests/test_export_atomic.py tests/test_export.py tests/test_export_hygiene.py -q -p no:cacheprovider --no-cov
```

Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add app/exporter.py tests/test_export_atomic.py
git commit -m "feat(export): escritura atomica tmp+replace en raster (tiff incluido)"
```

### Task 2: Docs + puerta + push

**Files:**
- Modify: `MANUAL.md` (nota export: cortes no dejan ficheros corruptos), `CHANGELOG.md`, `ROADMAP.md`

- [ ] **Step 1: Docs** — MANUAL una línea en la sección de export; CHANGELOG entrada en curso; ROADMAP: tachar ítem.

- [ ] **Step 2: Puerta completa + push**

```bash
$env:QT_QPA_PLATFORM='offscreen'; C:\venvs\dev\Scripts\python.exe -m pytest tests -m 'not slow' -n auto -q -p no:cacheprovider --no-cov
C:\venvs\dev\Scripts\python.exe tools/fuzz_presets.py --cases 120 --seed 7
C:\venvs\dev\Scripts\flake8 --max-line-length=120 $(git ls-files 'app/*.py' 'tests/*.py' 'tools/*.py' | Select-Object)
git add MANUAL.md CHANGELOG.md ROADMAP.md docs/superpowers/plans/2026-12-02-atomic-export.md docs/superpowers/specs/2026-12-02-atomic-export-design.md
git commit -m "docs(export): exportacion atomica + puerta"
git push origin main
```
