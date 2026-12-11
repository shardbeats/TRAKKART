# GIF Compression Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Vendored gifsicle compresses every exported GIF via presets with honest estimates, Pillow-only fallback included.

**Architecture:** New `app/gif_compress.py` owns binary resolution, the subprocess runner, and the preset ladder; the two physical GIF write sites (`_attach_anim`, clip GIF export) call one choke point. Estimates extend the existing `estimate_gif` family; prefs/UI/build follow repo conventions.

**Tech Stack:** Python, Pillow (existing), gifsicle binary (vendored, subprocess only), PySide6 (existing dialog), Inno Setup (existing installer).

**Spec:** `docs/superpowers/specs/2026-12-10-gif-compression-design.md`

## Global Constraints

- Offline, CPU-local, no new pip/runtime deps; code/docstrings in English, plan/commits in Spanish.
- gifsicle is GPL-2.0-only: separate process at arm's length only, never linked/imported; TRAKKART stays GPL-3.0-only.
- Gate per task: `pytest tests -m "not slow" -n auto` (Qt offscreen) + `flake8 app tests --max-line-length=120`.
- `tests/reference_hashes.json` byte-identical; no schema/preset-key rename; `off` preset reproduces legacy GIF bytes exactly.
- Tooltips/labels in EN (dialog copy); atomic export (tmp+rename, same dir); L1 amended, not deleted.

## Review Focus

- Missing/quarantined gifsicle exe at runtime (SmartScreen strips it) → Task 2 test pins fallback GIF + dialog/status notice.
- Unreachable target (3000px noise can never hit 10 MB) → Task 2 test pins smallest-shipped + miss note.
- Corrupt prefs JSON (`gif_compress: 99`) → Task 4 test pins normalize to `balanced`.
- 900-frame canvas + `-O3` time blowup → Task 5 test pins worker stays responsive via timeout-kill + fallback note.
- Exact-ratio doc (Spotify Canvas 576×1024) through target ladder → Task 2 test pins dims unchanged until final rung, rung reported.

---

### Task 1: Vendored binary + resolver + runner

**Files:**
- Create: `third_party/gifsicle/gifsicle.exe` (binary) + `third_party/gifsicle/BUILD-INFO.txt`
- Create: `app/gif_compress.py`
- Test: `tests/test_gif_compress.py`

**Interfaces:**
- Consumes: `app.paths.bundle_path` (frozen bundle dir), `sys._MEIPASS` fallback.
- Produces: `gifsicle_exe(explicit: str | None = None) -> Path | None`; `GIF_COMPRESS_MODES = ("off", "balanced", "social")`; `run_gifsicle(src: Path, dst: Path, args: list[str], timeout_s: int) -> bool`; `GIFSICLE_VERSION = "1.97"`; `third_party/gifsicle/BUILD-INFO.txt` (version, source URL, SHA-256, license note).

- [ ] **Step 1: Write the failing test**

```python
def test_resolver_prefers_explicit_over_bundle(tmp_path):
    from app import gif_compress
    fake = tmp_path / "gifsicle.exe"
    fake.write_bytes(b"x")
    assert gif_compress.gifsicle_exe(explicit=str(fake)) == fake
    assert gif_compress.gifsicle_exe(explicit=str(tmp_path / "nope.exe")) is None

def test_missing_binary_resolves_none(monkeypatch):
    from app import gif_compress
    monkeypatch.setattr(gif_compress, "_candidates", lambda: iter([]))
    assert gif_compress.gifsicle_exe() is None
```

- [ ] **Step 2: Run test to verify it fails**

Run: `$env:QT_QPA_PLATFORM='offscreen'; python -m pytest tests/test_gif_compress.py -v`
Expected: FAIL with "No module named 'app.gif_compress'"

- [ ] **Step 3: Vendor the exe + write `BUILD-INFO.txt`**

Download a trustworthy Windows build (pinned version `GIFSICLE_VERSION`), verify its SHA-256, commit it as `third_party/gifsicle/gifsicle.exe`, and write `BUILD-INFO.txt` (version, source URL, SHA-256, "GPL-2.0-only, separate process").

- [ ] **Step 4: Implement `gifsicle_exe` + `run_gifsicle` + `GIF_COMPRESS_MODES` in `app/gif_compress.py`**

Resolution order: explicit arg → frozen bundle dir → repo `third_party/gifsicle/` → PATH. `run_gifsicle` runs `[exe, *args, -o tmp, src]` with `subprocess.run(timeout=...)`, returns False (never raises) on missing binary, timeout, or non-zero exit.

- [ ] **Step 5: Run test to verify it passes**

Run: `$env:QT_QPA_PLATFORM='offscreen'; python -m pytest tests/test_gif_compress.py -q`
Expected: PASS (2 passed)

- [ ] **Step 6: Commit**

```bash
git add app/gif_compress.py tests/test_gif_compress.py third_party/gifsicle/
git commit -m "feat: gifsicle vendoreado + resolver y runner (solo subproceso)"
```

### Task 2: Compression pipeline + fallback + target ladder

**Files:**
- Modify: `app/gif_compress.py` (append)
- Test: `tests/test_gif_compress.py` (append)

**Interfaces:**
- Consumes: Task 1 (`gifsicle_exe`, `run_gifsicle`); `app.gif.save_gif`.
- Produces: `compress_gif(path: Path, preset: str, target_mb: int | None, notify: list[str]) -> Path`; `PRESET_FLAGS: dict[str, list[str]]`; `fallback_compress(frames, path, preset, fps) -> Path`; `ladder_steps(preset: str, target_mb: int | None) -> list[LadderStep]` where `LadderStep` is a small namedtuple `(flags: list[str], scale: float | None)` and only the final rung may carry a non-None `scale`.

Define module-level test helpers in `tests/test_gif_compress.py`: `_dithered_frames(n, side)` (dithered RGB frames) and `_write_noisy_gif(path, n=12, side=480)` (heavy noise GIF the ladder can never fit under 1 MB).

- [ ] **Step 1: Write the failing tests**

```python
def test_off_preset_is_byte_identical(tmp_path):
    from app.gif import save_gif
    from app.gif_compress import compress_gif
    frames = _dithered_frames(6, 64, 64)
    a = tmp_path / "a.gif"; save_gif(frames, a)
    notes: list[str] = []
    out = compress_gif(a, "off", None, notes)
    assert out == a and a.read_bytes() == (tmp_path / "a.gif").read_bytes() and notes == []

def test_fallback_without_binary_ships_valid_gif(tmp_path):
    from app.gif_compress import fallback_compress
    out = fallback_compress(_dithered_frames(4, 48, 48), tmp_path / "f.gif", "social", 8)
    from PIL import Image
    assert Image.open(out).n_frames == 4

def test_unreachable_target_reports_miss(tmp_path):
    from app.gif_compress import compress_gif
    big = tmp_path / "big.gif"
    _write_noisy_gif(big)  # helper: 3000px-ish noise the ladder can never fit
    notes: list[str] = []
    out = compress_gif(big, "social", 1, notes)
    assert out.is_file() and any("target" in n.lower() for n in notes)

def test_ladder_never_downscales_before_final_rung():
    from app.gif_compress import ladder_steps
    steps = ladder_steps("social", 10)
    assert all(s.scale is None for s in steps[:-1])
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `$env:QT_QPA_PLATFORM='offscreen'; python -m pytest tests/test_gif_compress.py -q`
Expected: FAIL (names not defined)

- [ ] **Step 3: Implement `compress_gif` + `fallback_compress` + `ladder_steps` in `app/gif_compress.py`**

`off` returns input untouched. Ladder shape (exact flags measured by builder on repo fixtures, starting point: balanced `-O3 --lossy=80`; social `-O3 --lossy=150 --colors=128`, then `--colors=64`, final rung adds downscale cap): try each rung on a same-dir temp file, keep first rung under `target_mb` (or best effort when `target_mb` is None: single social rung); `os.replace` onto the destination. Fallback: collapse exact-duplicate consecutive frames (merge durations) + step palette 128→64 for `social`, then `save_gif`. Every skip/fallback/miss appends an EN note to `notify` (`"GIF compressed 52.1→9.8MB (social)"`, `"GIF target 10MB missed, shipping smallest 14.2MB"`, `"gifsicle unavailable, Pillow fallback used"`).

- [ ] **Step 4: Run tests to verify they pass**

Run: `$env:QT_QPA_PLATFORM='offscreen'; python -m pytest tests/test_gif_compress.py tests/test_gif.py -q`
Expected: PASS, no change to `tests/reference_hashes.json` (`git status --porcelain tests/reference_hashes.json` empty)

- [ ] **Step 5: Commit**

```bash
git add app/gif_compress.py tests/test_gif_compress.py
git commit -m "feat: pipeline de compresion GIF con ladder, fallback y avisos"
```

### Task 3: Honest estimates in the plan line

**Files:**
- Modify: `app/anim/plan.py` (append `estimate_gif_compressed`)
- Modify: `app/gif.py` (re-export), `app/anim/__init__.py` (re-export)
- Modify: `app/export_estimate.py` (`_estimate_bytes` `"anim"` key reads `extra["gif_compress"]`)
- Test: `tests/test_gif_compress.py` (append)

**Interfaces:**
- Consumes: `estimate_gif` (`app/anim/plan.py`); Task 2 preset names.
- Produces: `estimate_gif_compressed(n_trans, w, h, forms, preset: str) -> int`.

- [ ] **Step 1: Write the failing test**

```python
def test_compressed_estimate_is_conservative_upper_bound(tmp_path):
    from app.anim.plan import estimate_gif, estimate_gif_compressed
    from app.gif_compress import compress_gif
    for preset in ("balanced", "social"):
        est = estimate_gif_compressed(12, 480, 480, 0, preset)
        assert est <= estimate_gif(12, 480, 480, 0)
        gif = _write_noisy_gif(tmp_path / f"{preset}.gif", n=12, side=480)
        notes: list[str] = []
        compress_gif(gif, preset, None, notes)
        assert gif.stat().st_size <= est
```

- [ ] **Step 2: Run test to verify it fails**

Run: `$env:QT_QPA_PLATFORM='offscreen'; python -m pytest tests/test_gif_compress.py::test_compressed_estimate_is_conservative_upper_bound -v`
Expected: FAIL with "not defined"

- [ ] **Step 3: Implement `estimate_gif_compressed` + wire `extra["gif_compress"]`**

Ratio table measured by the builder on repo fixtures (dithered + flat), each ratio at/above the observed max so the plan line stays an upper bound, `off`/unknown → `estimate_gif` unchanged. Re-export through `app.gif` + `app.anim` like the rest of the family.

- [ ] **Step 4: Run tests to verify they pass**

Run: `$env:QT_QPA_PLATFORM='offscreen'; python -m pytest tests/test_gif_compress.py tests/test_export.py -q`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add app/anim/plan.py app/gif.py app/anim/__init__.py app/export_estimate.py tests/test_gif_compress.py
git commit -m "feat: estimacion honesta de GIF comprimido en la linea del plan"
```

### Task 4: Prefs plumbing

**Files:**
- Modify: `app/export_prefs.py` (`ExportPrefs` fields + `PREF_CLAMPS` + `normalize_prefs`)
- Test: `tests/test_gif_compress.py` (append)

**Interfaces:**
- Consumes: Task 1 (`GIF_COMPRESS_MODES`).
- Produces: `ExportPrefs.gif_compress: str = "balanced"`; `ExportPrefs.gif_target_mb: int = 10`; clamps `(gif_target_mb, 1, 100, 10)`; enum guard in `normalize_prefs`.

- [ ] **Step 1: Write the failing test**

```python
def test_corrupt_compress_pref_normalizes_to_balanced():
    from app.export_prefs import ExportPrefs, normalize_prefs
    p = normalize_prefs(ExportPrefs(gif_compress="turbo", gif_target_mb=9999))
    assert (p.gif_compress, p.gif_target_mb) == ("balanced", 10)
```

- [ ] **Step 2: Run test to verify it fails**

Run: `$env:QT_QPA_PLATFORM='offscreen'; python -m pytest tests/test_gif_compress.py::test_corrupt_compress_pref_normalizes_to_balanced -v`
Expected: FAIL with TypeError (unexpected keyword)

- [ ] **Step 3: Implement fields + clamp + enum guard (same shape as `gif_mode`/`PREF_CLAMPS`)**

Old JSON without the keys loads with defaults (dataclass fields cover it; `load_prefs` filters unknown keys already).

- [ ] **Step 4: Run tests to verify they pass**

Run: `$env:QT_QPA_PLATFORM='offscreen'; python -m pytest tests/test_gif_compress.py tests/test_export.py -q`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add app/export_prefs.py tests/test_gif_compress.py
git commit -m "feat: prefs gif_compress/gif_target_mb con clamps"
```

### Task 5: Writer integration on every GIF surface

**Files:**
- Modify: `app/export_writers.py` (`_attach_anim` gains `gif_compress: str = "balanced"`, `gif_target_mb: int | None = 10`, `notify: list | None = None`)
- Modify: `app/ui/workers.py` (`ExportWorker` threads the two params from prefs/options)
- Modify: `app/ui/clip_export.py` (`render_clip_export` gains the two params, default from prefs)
- Modify: `app/cli.py` (`--gif-compress`, `--gif-target-mb` flags, defaults `balanced`/`10`)
- Modify: `app/headless.py` (`single_bundle` gains optional kwargs so MCP render can decide)
- Test: `tests/test_gif_compress.py` (append)

**Interfaces:**
- Consumes: Task 2 (`compress_gif`); Task 4 (pref names/defaults).
- Produces: same `compress_gif` params threaded; CLI flags; `single_bundle(..., gif_compress="balanced", gif_target_mb=10)`.

- [ ] **Step 1: Write the failing tests**

```python
def test_attach_anim_off_keeps_legacy_bytes(tmp_path):
    from app.export_writers import _attach_anim
    result, info = {}, {}
    _attach_anim(result, info, tmp_path, "b", "_gif.gif",
                 _dithered_frames(4, 48, 48), 8,
                 gif_compress="off", gif_target_mb=None, notify=[])
    from app.gif import save_gif
    ref = tmp_path / "ref.gif"; save_gif(_dithered_frames(4, 48, 48), ref)
    assert result["anim"].read_bytes() == ref.read_bytes()

def test_timeout_kill_falls_back_with_note(tmp_path, monkeypatch):
    import subprocess
    import app.gif_compress as gc
    from app.export_writers import _attach_anim
    def _hang(*a, **k):
        raise subprocess.TimeoutExpired(cmd="gifsicle", timeout=1)
    monkeypatch.setattr(gc, "run_gifsicle", _hang)
    result, info, notes = {}, {}, []
    _attach_anim(result, info, tmp_path, "b", "_gif.gif",
                 _dithered_frames(4, 48, 48), 8,
                 gif_compress="balanced", gif_target_mb=None, notify=notes)
    assert result["anim"].is_file() and notes != []

def test_attach_anim_missing_binary_still_ships_gif(tmp_path, monkeypatch):
    import app.gif_compress as gc
    from app.export_writers import _attach_anim
    monkeypatch.setattr(gc, "gifsicle_exe", lambda explicit=None: None)
    result, info, notes = {}, {}, []
    _attach_anim(result, info, tmp_path, "b", "_gif.gif",
                 _dithered_frames(4, 48, 48), 8,
                 gif_compress="social", gif_target_mb=10, notify=notes)
    assert result["anim"].is_file() and notes != []
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `$env:QT_QPA_PLATFORM='offscreen'; python -m pytest tests/test_gif_compress.py -q -k "attach_anim or timeout_kill"`
Expected: FAIL with TypeError (unexpected keyword)

- [ ] **Step 3: Thread params through `_attach_anim`, workers, clip export, CLI, headless**

Default path (`off` + binary present/absent) reproduces legacy bytes exactly. Worker timeout: kill the gifsicle subprocess past the builder-chosen timeout, fall back, note it. Social-pack inherits via `_attach_anim` (no separate surface).

- [ ] **Step 4: Run tests to verify they pass**

Run: `$env:QT_QPA_PLATFORM='offscreen'; python -m pytest tests/test_gif_compress.py tests/test_gif.py tests/test_export.py -q`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add app/export_writers.py app/ui/workers.py app/ui/clip_export.py app/cli.py app/headless.py tests/test_gif_compress.py
git commit -m "feat: compresion GIF en dialog/batch/CLI/clip/MCP con decision por salida"
```

### Task 6: Export dialog UI + notification contract

**Files:**
- Modify: `app/ui/export_sections_motion.py` (combo + spin in `build_motion_section`, `gif_opts` reads them)
- Modify: `app/ui/export_plan.py` (pass `gif_compress` into plan `extra`; refresh on combo change)
- Modify: `app/ui/export_flow_opts.py` (carry the two values dialog→worker)
- Modify: `app/ui/export_flow_done.py` (append `notify` notes to the result text) + status call at the call site
- Test: `tests/test_gif_compress.py` (append; Qt offscreen, follows `tests/test_tooltips_english.py` pattern)

**Interfaces:**
- Consumes: Task 3 (plan estimate), Task 4 (pref defaults), Task 5 (`notify` list).
- Produces: `dlg.cmb_gif_compress: QComboBox` (`off|balanced|social`), `dlg.spn_gif_target_mb: QSpinBox` (1–100, enabled only on `social`).

- [ ] **Step 1: Write the failing test**

```python
def test_motion_section_has_compress_combo_english_tooltip(qtbot):
    from app.ui.export_sections_motion import build_motion_section
    dlg = _make_motion_dialog(qtbot)  # helper follows test_tooltips_english.py
    texts = [dlg.cmb_gif_compress.itemText(i) for i in range(dlg.cmb_gif_compress.count())]
    assert texts == ["off", "balanced", "social"]
    assert dlg.cmb_gif_compress.toolTip().isascii()
    assert dlg.spn_gif_target_mb.minimum() == 1 and dlg.spn_gif_target_mb.maximum() == 100
```

- [ ] **Step 2: Run test to verify it fails**

Run: `$env:QT_QPA_PLATFORM='offscreen'; python -m pytest tests/test_gif_compress.py -q -k motion_section`
Expected: FAIL with AttributeError (no `cmb_gif_compress`)

- [ ] **Step 3: Implement combo + spin + `gif_opts` + plan refresh + result notification**

Combo change re-runs the plan refresh (same signal pattern as `cmb_mp4_size`); `notify` notes from the worker land in the export result text and one `win._status(...)` line. Geometry constants from the UI sweep (`LABEL_W/SPIN_W/ROW_SPACING`); tooltips EN.

- [ ] **Step 4: Run tests to verify they pass**

Run: `$env:QT_QPA_PLATFORM='offscreen'; python -m pytest tests/test_gif_compress.py tests/test_ui_geometry.py tests/test_tooltips_english.py -q`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add app/ui/export_sections_motion.py app/ui/export_plan.py app/ui/export_flow_opts.py app/ui/export_flow_done.py tests/test_gif_compress.py
git commit -m "feat: selector de compresion GIF en el dialogo con estimacion y avisos"
```

### Task 7: Build, installer, compliance, docs, L1 amendment

**Files:**
- Modify: `build_portable.py` (bundle `third_party/gifsicle/gifsicle.exe`; write `GIFSICLE-BUILD-INFO.txt` next to `FFMPEG-BUILD-INFO.txt`)
- Modify: `installer/trakkart.iss` (only if the portable glob needs it — it packs `dist/portable/TRAKKART/*` recursively, so likely no change; verify)
- Create: `licenses/GPL-2.0.txt` (gifsicle COPYING text)
- Modify: `THIRD-PARTY-NOTICES.md` (gifsicle section: version, source links, 3-year offer, relink N/A — binary, not library)
- Modify: `app/ui/about_dialog.py` (name the bundled gifsicle as GPL-2.0), `build_portable.py` `LegalCopyright` (append `gifsicle GPL-2.0`)
- Modify: `ROADMAP.md` (amend L1: EXTERNAL ONLY → vendored per owner 2026-12-10), `CHANGELOG.md` (feature entry), `MANUAL.md` + `MANUAL_EN.md` (preset table + what "Redes ≤10 MB" means)
- Test: `tests/test_gif_compress.py` (append: license files ship)

**Interfaces:**
- Consumes: Task 1 (`BUILD-INFO.txt` format), Task 5 (all surfaces use the choke point).
- Produces: portable ZIP + Setup contents include exe + info + license; docs amended.

- [ ] **Step 1: Write the failing test**

```python
def test_compliance_files_present():
    from pathlib import Path
    root = Path(__file__).resolve().parent.parent
    assert (root / "licenses" / "GPL-2.0.txt").is_file()
    assert (root / "third_party" / "gifsicle" / "BUILD-INFO.txt").is_file()
    text = (root / "THIRD-PARTY-NOTICES.md").read_text(encoding="utf-8")
    assert "gifsicle" in text.lower() and "GPL-2.0" in text
```

- [ ] **Step 2: Run test to verify it fails**

Run: `$env:QT_QPA_PLATFORM='offscreen'; python -m pytest tests/test_gif_compress.py -q -k compliance`
Expected: FAIL (files missing)

- [ ] **Step 3a: Build + installer + license files**

Bundle `third_party/gifsicle/gifsicle.exe` in `build_portable.py` (same `--add-data` + copy pattern as the existing licenses) and write `GIFSICLE-BUILD-INFO.txt` next to `FFMPEG-BUILD-INFO.txt` (exe name, SHA-256, `gifsicle --version`, source links, written offer). Verify the installer needs no `.iss` change (it packs `dist/portable/TRAKKART/*` recursively). Ship `licenses/GPL-2.0.txt` (gifsicle COPYING text).

- [ ] **Step 3b: About dialog + exe metadata**

Name the bundled gifsicle as GPL-2.0 in `app/ui/about_dialog.py` (same line style as the FFmpeg entry) and append it to the `LegalCopyright` string in `build_portable.py`.

- [ ] **Step 3c: Docs (L1 amendment + CHANGELOG + manuals)**

`ROADMAP.md`: amend L1 keeping its history line plus the owner-decided note (never silently rewrite a recorded rejection). `CHANGELOG.md`: feature entry. `MANUAL.md` + `MANUAL_EN.md`: preset table + what "Redes ≤10 MB" means.

- [ ] **Step 4: Run tests + full gate to verify**

Run: `$env:QT_QPA_PLATFORM='offscreen'; python -m pytest tests -m "not slow" -n auto -q`
Expected: PASS. Then: `python -m flake8 app tests --max-line-length=120`, expected clean.

- [ ] **Step 5: Commit**

```bash
git add build_portable.py installer/trakkart.iss licenses/GPL-2.0.txt THIRD-PARTY-NOTICES.md app/ui/about_dialog.py ROADMAP.md CHANGELOG.md MANUAL.md MANUAL_EN.md tests/test_gif_compress.py
git commit -m "docs: build, compliance y manuales de compresion GIF + enmienda L1"
```
