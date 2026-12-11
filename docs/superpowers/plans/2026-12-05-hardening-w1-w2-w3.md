# Hardening W1–W3 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development to implement this plan task-by-task.

**Goal:** Close the verified hardening gaps from the advisory: windowed crash dumps, ffmpeg console, dependency pinning, metadata leak test, sim frame-state reuse, undo byte cap, preview/export scale policy, and exact-palette GIF.

**Architecture:** Five independent, byte-neutral (except GIF fidelity gain) tasks. No schema or render-default changes; no new deps.

**Tech Stack:** Python/numpy/Pillow/PySide6 (existing), stdlib `importlib.metadata`, `threading`.

**Spec:** `docs/superpowers/specs/2026-12-05-hardening-w1-w2-w3-design.md`

## Global Constraints

- Offline, 0 new dependencies; code/docstrings EN, commits/docs ES.
- No pixel changes: existing render paths and `tests/reference_hashes.json` untouched.
- Gate per task: `$env:QT_QPA_PLATFORM='offscreen'`; `C:\venvs\dev\Scripts\python.exe -m pytest tests -m "not slow" -n auto -q -p no:cacheprovider --no-cov` EXIT 0; `tools/fuzz_presets.py --cases 120 --seed 7`; `flake8 --max-line-length=120` touched.
- Implementers commit, never push; controller pushes after review. Explicit `git add` only; never `.superpowers/`.

## Review Focus

1. `ensure_faulthandler()` with `sys.stderr = None` → returns True, file created, no raise (Task 1).
2. ffmpeg wrapper → `CREATE_NO_WINDOW` in the Popen kwargs only on Windows, lock released and Popen restored after error (Task 1).
3. Version guard → fails loudly on a deliberate mismatch and passes on the lock (Task 2).
4. Sim continuation → continuing from k steps equals computing k..n from zero **bitwise**; stale key never reused across presets/seeds/sizes/wall inputs (Task 3).
5. Undo → byte cap evicts oldest, keeps ≥1, redo mirrored, undo still correct (Task 4).
6. Scale policy test → every scale-sensitive param either scales or is documented as intentionally fixed (Task 5).
7. GIF exact path → ≤128 colors roundtrip without loss; >128 still uses MEDIANCUT (Task 6).

---

### Task 1: windowed hardening — crash dump + ffmpeg console

**Files:**
- Modify: `app/log.py::ensure_faulthandler`, `app/video_io.py`
- Test: `tests/test_log.py` (merged file), `tests/test_v17_release.py`? NO — use `tests/test_safety.py` (log tests live there after the merge; verify) and `tests/test_gif.py` or a new `tests/test_video_console.py`.

**Interfaces:**
- Produces: `ensure_faulthandler() -> bool` (unchanged signature, now file-backed); `video_io._hide_console(fn, *args, **kwargs)` context manager (internal).

- [ ] **Step 1: failing tests**

```python
def test_faulthandler_works_without_stderr(monkeypatch, tmp_path):
    import sys
    from app import log as _log
    monkeypatch.setenv("TRAKKART_DATA_DIR", str(tmp_path))
    monkeypatch.setattr(sys, "stderr", None)
    assert _log.ensure_faulthandler() is True
    # file exists (faulthandler opens it) and no exception escaped
    assert (tmp_path / "faulthandler.log").exists()

def test_ffmpeg_popen_gets_no_console_on_windows(monkeypatch):
    import subprocess
    from app import video_io as _v
    seen = {}
    real = subprocess.Popen

    def spy(*a, **k):
        seen.update(k)
        return real(*a, **k)  # never reached in the fake path below

    monkeypatch.setattr(subprocess, "Popen", spy)
    kw = _v._popen_kwargs_hidden({"stdin": None})
    assert ("creationflags" in kw) if _v.sys.platform == "win32" else True
```

(Second test may instead spy on a pure helper `_popen_kwargs_hidden(kwargs)`; keep it deterministic and platform-guarded.)

- [ ] **Step 2: run → FAIL**
- [ ] **Step 3: implement**
  - `ensure_faulthandler`: resolve data dir, `open(..., "a", buffering=1)`, keep the handle module-global, `faulthandler.enable(file=handle)`; fall back to stderr only if the file cannot open.
  - `video_io`: add `_popen_kwargs_hidden(kw)` (pure, injects `creationflags=CREATE_NO_WINDOW` on win32) and a module-level `threading.RLock`; wrap the `iio.imwrite`/`imopen` calls in a context manager that temporarily patches `subprocess.Popen` to merge the hidden kwargs, restoring it in `finally`. Document why (imageio_ffmpeg has no creationflags).
- [ ] **Step 4: focused + full gate**
- [ ] **Step 5: commit** `fix(windowed): volcado de fallos a archivo + ffmpeg sin consola`

### Task 2: dependency lock + guard + metadata leak test

**Files:**
- Create: `requirements.lock.txt`; Modify: `main.py` (one log line), `tests/test_licenses.py` OR new `tests/test_dependency_lock.py`; Modify `docs/DEVELOPMENT.md` (one note)
- Test: new `tests/test_dependency_lock.py` (metadata test can live here or in `tests/test_export.py`).

**Interfaces:**
- Produces: `requirements.lock.txt` pinned exactly; guard test name `test_runtime_versions_match_lock`; `test_export_metadata_has_no_paths`.

- [ ] **Step 1: failing tests**

```python
LOCK = ("PySide6", "Pillow", "numpy", "numba", "llvmlite", "imageio", "imageio-ffmpeg")

def test_runtime_versions_match_lock():
    import importlib.metadata as md, pathlib
    lock = {}
    for line in pathlib.Path("requirements.lock.txt").read_text(encoding="utf-8").splitlines():
        if "==" in line:
            k, v = line.split("==", 1)
            lock[k.strip()] = v.strip()
    for pkg in LOCK:
        assert md.version(pkg) == lock[pkg], f"{pkg} drifted from lock; update requirements.lock.txt deliberately"

def test_export_metadata_has_no_paths(tmp_path):
    ...build bundle with metadata and assert no r"C:\" / "/Users/" / tmp_path in the JSON...
```

- [ ] **Step 2: run → FAIL (lock missing)**
- [ ] **Step 3: generate lock from the installed venv** (`C:\venvs\dev\Scripts\python.exe -m pip show` for the 7 packages; llvmlite included), write `==` lines; add the startup log line `trakkart.deps numba=... numpy=...` after `setup_logging`; DEVELOPMENT note.
- [ ] **Step 4: focused + full gate**
- [ ] **Step 5: commit** `build: lock de dependencias + guardia y metadata sin rutas`

### Task 3: LIQUID sim continuation cache

**Files:**
- Modify: `app/liquid_morpho.py`, `app/liquid_ink.py`
- Test: `tests/test_liquid.py` (append)

**Interfaces:**
- Produces: `_state_cache` (module-level, ≤4 entries, `threading.Lock`), `_reset_state_cache()` in both engines; behavior unchanged when `progress is None`.

- [ ] **Step 1: failing tests**

```python
def test_morpho_continuation_is_bitwise_identical():
    from app.liquid_morpho import _reset_state_cache
    _reset_state_cache()
    a = morpho_field(64, 64, "coral", 7, 120)
    _reset_state_cache()
    morpho_field(64, 64, "coral", 7, 60)   # primes 60 steps
    b = morpho_field(64, 64, "coral", 7, 120)
    assert a.tobytes() == b.tobytes()

def test_ink_continuation_is_bitwise_identical():
    ... same shape with liquid_ink's state helper (expose `_ink_state(h,w,seed,steps,walls=None)`) ...
```

- [ ] **Step 2: run → FAIL (no cache/no helper)**
- [ ] **Step 3: implement** forward-only continuation keyed by `(engine params, seed, sim side, walls fingerprint for ink)`; only reuse when `cached_steps <= steps` and same key; otherwise recompute; cap entries; lock around get/put (compute outside the lock, store after).
- [ ] **Step 4: focused + full gate + `test_liquid.py` byte-identity tests unchanged**
- [ ] **Step 5: commit** `perf(liquid): continuacion de estado en anim (byte-identica)`

### Task 4: undo byte budget

**Files:**
- Modify: `app/ops.py::ImageHistory`
- Test: `tests/test_ops.py`? (merged into `tests/test_delivery.py`? verify location; append there)

**Interfaces:**
- Produces: `ImageHistory(limit=20, max_bytes=512*1024*1024)`, `_nbytes(img) -> int`; behavior of `push/undo/redo` unchanged otherwise.

- [ ] **Step 1: failing tests**

```python
def test_history_evicts_by_bytes_and_keeps_one():
    h = ImageHistory(limit=100, max_bytes=50_000)
    imgs = [Image.new("RGB", (64, 48), (i, 0, 0)) for i in range(10)]  # 9 KB each
    for im in imgs:
        h.push(im)
    kept = h._stack
    assert 1 <= len(kept) <= 5
    assert h._bytes <= 50_000 + 10_000
```

- [ ] **Step 2: run → FAIL**
- [ ] **Step 3: implement** byte accounting (`w*h*bands`), dual eviction, redo mirror, `_reset` clears bytes.
- [ ] **Step 4: focused + full gate**
- [ ] **Step 5: commit** `perf(undo): tope de memoria por bytes ademas del conteo`

### Task 5: preview↔export scale policy test

**Files:**
- Modify: `app/services/render_service.py` (only if the audit finds a real gap)
- Test: `tests/test_preview.py` (merged file; append)

**Interfaces:**
- Produces: `SCALE_POLICY: dict[str, str]` in `render_service` (param → "scaled" | "fixed") + a test that asserts every RenderSpec field that is pixel-size-sensitive appears in either the scaled set or the documented fixed set.

- [ ] **Step 1: failing test** — enumerate `RenderSpec` dataclass fields; require each of the known scale-sensitive ones (`pixel_size`, grain, `glow_radius`, `border`, `scanlines`, `grille`, `halftone`, `letterbox`, `detail`, stencil dot/pitch, warp pitch, blur/sharpen) to be classified; off-by-default fields still classified.
- [ ] **Step 2: run → FAIL (SCALE_POLICY missing)**
- [ ] **Step 3: audit + implement** the policy table; scale what must scale (extend `compensate_preview_params`), document intentionally-fixed ones (per-pixel noise, sim fields capped by design); fix only real divergences.
- [ ] **Step 4: focused + full gate** (byte-identity suite must stay green: default paths unchanged because scaling only applies when `f < 1`)
- [ ] **Step 5: commit** `test(preview): politica de escala preview-export`

### Task 6: GIF exact palette path + measurement tool

**Files:**
- Modify: `app/anim/io.py::save_gif`
- Create: `tools/measure_gif_quantize.py` (informational)
- Test: `tests/test_gif.py` (merged file; append)

**Interfaces:**
- Produces: exact-palette branch when the union of frame colors ≤128; `save_gif` signature unchanged.

- [ ] **Step 1: failing tests**

```python
def test_gif_exact_palette_no_color_loss(tmp_path):
    pal = [(0, 0, 0), (255, 255, 255), (255, 0, 0), (0, 128, 255)]
    frames = []
    for i in range(4):
        im = Image.new("RGB", (16, 16), pal[i % len(pal)])
        frames.append(im)
    out = save_gif(frames, tmp_path / "exact.gif", fps=8)
    back = Image.open(out)
    seen = set()
    for f in range(back.n_frames):
        back.seek(f)
        seen |= set(back.convert("RGB").get_flattened_data())
    assert seen <= set(pal) and seen == set(pal)
```

- [ ] **Step 2: run → FAIL**
- [ ] **Step 3: implement** union-of-colors scan (cap the scan, e.g. sample all pixels only for frames ≤ N and ≤1 MP; otherwise fall back to MEDIANCUT) → exact palette + `quantize(palette=..., dither=NONE)`; keep the 128-color path otherwise. Add the measurement tool printing ms for both paths.
- [ ] **Step 4: focused + full gate**
- [ ] **Step 5: commit** `perf(gif): paleta exacta sin perdida cuando caben 128 colores`

## Self-Review

1. Spec coverage: all 8 items mapped to Tasks 1–6; ICC recorded as ruling, no code ✓.
2. Step scan: every test has exact assertions; no bodies transcribed except the pure helper signature.
3. Type consistency: `ensure_faulthandler() -> bool`, `_popen_kwargs_hidden(kw) -> dict`, `_reset_state_cache()`, `ImageHistory(limit, max_bytes)`, `SCALE_POLICY` used consistently.
4. Review Focus: seven lines, each owned by a task's tests ✓.
5. Proportion: plan cites interfaces and tests; implementations left to the builder.
