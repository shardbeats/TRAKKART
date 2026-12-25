# STRUCTURE — where things live in TRAKKART

The one map that answers "where does this go?" without guesswork. Layers and
composition rules themselves live in `docs/ARCHITECTURE.md`; this file only
owns *placement* and *naming*. If the two disagree, `ARCHITECTURE.md` wins
for code and this file gets fixed in the same commit.

## Zones

| Zone | Lives there | Notes |
|---|---|---|
| Repo root | `README.md`, `CHANGELOG.md`, `MANUAL.md`, `MANUAL_EN.md`, `LICENSE`, `LICENSING.md`, `THIRD-PARTY-NOTICES.md`, `NOTICE.md`, `TRADEMARK.md`, `main.py`, `run.bat`, `start.bat`, build/test config (`pyproject.toml`, `pytest.ini`, `.flake8`, `requirements*.txt`) | Root is for end users and licenses. `app/paths.py:bundle_path` also looks up manuals/icons at the root in frozen builds, so manuals stay put. |
| `app/` | The application (see layers below). | Never rename/move existing modules without an explicit task. |
| `app/ui/` | Presentation: windows, dialogs, panels, flows, workers. ~70 flat modules + `panels/`. | Prefixes are the sub-packages in practice (see Naming). |
| `app/services/` | Qt-free application services (render, export, image IO). | Never imports Qt. |
| `app/*.py` (flat) | Core engines and platform infra, grouped by family prefix. | Flat by decision (`ARCHITECTURE.md` non-goal: no `domain/` migration). |
| `tests/` | pytest suite (77 test modules) + `reference_hashes.json`. | Per-commit subset selection lives in `docs/TEST_MAP.md`. |
| `features/` | pytest-bdd scenarios (`.feature` files). QA surface, not app code. | Searched by `tests/test_e2e.py`. |
| `docs/` | Internal governance: this file, `ARCHITECTURE.md`, `ENVIRONMENTS.md`, `SECURITY.md`, `DEVELOPMENT.md`, `TEST_MAP.md`, `QA.md`, `MAINTENANCE.md`, `ROADMAP.md`, `QUALITY_METRICS.md`. | `QA.md`/`MAINTENANCE.md`/`ROADMAP.md`/`QUALITY_METRICS.md` moved here in stage 3; root files of those names are redirect stubs. `DESIGN.md`/`PRODUCT.md` stay at root (design tooling reads them there). |
| `docs/superpowers/specs/`, `docs/superpowers/plans/`, `docs/superpowers/reports/` | Dated design specs, implementation plans, and preserved SDD reports. | Immutable history; append a closing-state section, never rewrite. |
| `docs/research/`, `docs/perf/` | Measured knowledge and baselines (GO/NO-GO verdicts). | |
| `docs/animations/` | Reference animation snippets (TSX/Tailwind) used when designing motion. | Not part of the Qt app; do not wire into builds. |
| `presets/`, `palettes/` (repo root) | **Seed assets shipped with the repo**, copied into the user data dir on startup. | Not user data. See Data dirs below. |
| `third_party/` | Vendored binaries + build info (gifsicle). Subprocess only. | Never link; GPL-2.0 stays isolated. |
| `tools/` | Dev utilities in `bench/` (bench, numba parity), `measure/` (`measure_*` research probes), `audit/` (contrast, quality gates, preset fuzz), `spikes/` (GPU spike). Root keeps helpers: `capture_readme_shots.py`, `make_icon.py`, `release_check.bat`. | Each subfolder is a package (`__init__.py`); scripts resolve the repo root as `parents[2]`. Historical docs (CHANGELOG, dated plans/specs) keep the old flat paths on purpose. |
| `scripts/` | Deterministic repo scripts: `gate.py`, `check_secrets.py`, `check_release.py`. | Stdlib only. |
| `installer/` | Inno Setup script + signing notes. | |
| `.github/` | CI workflow + dependabot. | |
| `.superpowers/` | Harness scratch (SDD ledgers, briefs). Git-ignored except historical strays. | Never treat as project documentation; decisions land in `docs/superpowers/`. |
| `data/`, `out/`, `dist/`, `build/` (working tree) | Runtime/build output. All git-ignored. | See Data dirs; never commit, never use as source. |

## Naming conventions (already in force, now written down)

### `app/ui/` — the prefix *is* the sub-package

| Prefix/suffix | Meaning | Examples |
|---|---|---|
| `window_*` | MainWindow composition/mixins and window state | `window_assembly.py`, `window_state.py`, `window_clip.py` |
| `*_flow.py`, `*_flow_*.py` | One dialog/window pass (orchestration, no widgets) | `export_flow.py`, `export_flow_clip.py`, `session_flow.py` |
| `*_sections_*.py` | Form sections inside a dialog | `settings_sections_export.py`, `export_sections_clip.py` |
| `clip_*` | Clip session facades split by concern | `clip_controller.py` (facade), `clip_state.py`, `clip_playback.py`, `clip_export.py` |
| `params_*` | Preset params ⇄ widget binding | `params_bindings.py`, `params_controller.py`, `params_build.py` |
| `*_controller.py` | Facade re-exporting one feature area | `clip_controller.py`, `preview_controller.py`, `mod_controller.py` |
| `*_dialog.py` | QDialog classes | `export_dialog.py`, `settings_dialog.py` |
| `*_worker.py` / `workers.py` / `base_worker.py` | Background preview/export workers | `preview_worker.py` |
| `panels/` package | Settings panels, one module per panel | `app/ui/panels/animate.py` |

New UI module: pick a prefix from this table first. A new prefix needs a row
here in the same commit.

### `app/` flat core — family prefixes

`liquid_*` (liquid ink stages), `fx*`/`glitch`/`mosh` (effects), `clip_*` +
`video_io` (clip/video), `preset_*`/`presets` (preset model/schema/store/metadata/meta builder),
`gpu*` (optional GPU), `export*` (exporters/writers/prefs). A new engine
joins its family prefix; a new family gets a row here.

### Elsewhere

- Test modules: `tests/test_<area>.py`, area named after the code under test.
- Tools: `tools/<verb>_<thing>.py` (`measure_*`, `audit_*`, `gpu_spike_*`).
- Specs/plans: `docs/superpowers/{specs,plans}/YYYY-MM-DD-<slug>.md`.
- Commits: Spanish, imperative, scoped (see `AGENTS.md`).

## Data dirs: repo assets vs user data

Runtime paths come only from `app/paths.py` (`get_data_dir()`:
`TRAKKART_DATA_DIR` env → frozen `data/` → `%APPDATA%/TRAKKART` → `~/.trakkart`):

| Under data dir | What | Repo counterpart |
|---|---|---|
| `trakkart.db` | History/projects DB | — |
| `out/` | User exports | — (never the repo's `out/` build scratch) |
| `clip_proxies/` | Disk-proxy cache for clip sessions | — |
| `presets/` | User presets (writable) | seeded from repo `presets/` |
| `palettes/` | User palettes (writable) | seeded from repo `palettes/` |

## Prohibitions

- Never write runtime output into the repo tree (root logs, stray `*.log` /
  `.coverage` at root are build scratch: git-ignored and disposable).
- Logs/scratch policy: `*.log`, `.coverage*`, `data/`, `out/`, `build/`,
  `dist/` are git-ignored by design (`.gitignore`) — delete freely, never
  force-add. `.superpowers/` is agent/SDD tooling state, git-ignored
  wholesale since stage 5; anything there that must survive as project
  history moves verbatim into `docs/superpowers/reports/` (the gif-compression
  fix-wave report is the precedent).
- Never move/rename flat `app/*.py` or `app/ui/` modules into sub-packages
  without an explicit task (`ARCHITECTURE.md` non-goal).
- Never touch `tests/reference_hashes.json` without a human-reviewed BLESS.
- Never add a new flat script under `tools/` root for bench/measure/audit/spike
  work: it goes in the matching subfolder (stage 4 layout).
- Never add a root-level `.md` for internal governance: new internal docs go
  in `docs/` and get linked from `AGENTS.md` (index policy).

## Where a new change goes (one line each)

Engine in the core family module → preset wiring additive only → FX slot if
applicable → UI panel + `params_bindings.py` → IO-heavy work in
`app/services/` → tests per `docs/TEST_MAP.md` + manuals. The detailed six
steps are in `docs/ARCHITECTURE.md` ("Where new features go"); this map does
not duplicate them.
