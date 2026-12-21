# TEST_MAP — per-commit test subset by area

The executable source of truth is `scripts/gate.py --list` (Task 2 of the
repo-structure plan). This table is the human-readable summary; if the two
disagree, `gate.py` wins and this file gets fixed in the same commit.

Rule of thumb: the gate runs the targets for every area touched by the diff,
plus `flake8 app tests --max-line-length=120`. Docs-only diffs run no pytest.
The full suite (`pytest tests -m "not slow" -n 4`) is **not** the per-commit
gate: it hangs near 96% on the dev machine (see `docs/QA.md`).

| Area (paths) | pytest targets |
|---|---|
| `app/gif.py`, `app/gif_compress.py`, `app/anim/` | `tests/test_gif.py`, `tests/test_gif_compress.py` |
| `app/clip*.py`, `app/video_io.py` | `tests/test_clip.py`, `tests/test_clip_session.py` |
| `app/ui/clip*`, `app/ui/video*`, `app/ui/window_video.py` | `tests/test_ui_video.py -k "video_spec or video_toggle or video_top or video_fps or video_on or video_done or video_start or video_worker"` |
| `app/preset*`, `app/presets.py` | `tests/test_presets.py`, `tests/test_pipeline.py`, `tests/test_reference_hashes.py`, `tests/test_meta_map.py` |
| `app/pipeline.py`, `app/render_params.py` | `tests/test_pipeline.py`, `tests/test_preview.py`, `tests/test_smoke_matrix.py` |
| `app/liquid*`, `app/liquids.py`, `app/accelerate.py`, `app/gpu*.py` | `tests/test_liquid.py`, `tests/test_gpu_parity.py`, `tests/test_numba_parity.py`, `tests/test_ink_resize_kernel.py`, `tests/test_accelerate.py` |
| FX/dither/color (`app/fx*.py`, `app/dither.py`, `app/color*.py`, `app/cmyk.py`, `app/riso.py`, `app/grade.py`, `app/adjust.py`, `app/glitch.py`, `app/mosh.py`) | `tests/test_fx.py`, `tests/test_dither.py`, `tests/test_color.py`, `tests/test_pipeline.py`, `tests/test_reference_hashes.py` |
| `app/services/`, `app/headless.py`, `app/cli.py`, `app/mcp.py` | `tests/test_headless.py`, `tests/test_interfaces.py` |
| `app/exporter.py`, `app/export_writers.py`, `app/export_prefs.py` | `tests/test_export.py`, `tests/test_export_sizes.py`, `tests/test_resolve_out.py` |
| rest of `app/ui/` | `tests/test_window.py`, `tests/test_ui_basics.py`, `tests/test_ux.py` |
| changed `tests/test_X.py` | the file itself |
| `scripts/` | `tests/test_repo_scripts.py` |
| `tools/` | `tests/test_bench_smoke.py`, `tests/test_pipeline.py` (fuzz import), `tests/test_ui_a11y.py` (contrast import) |
| `features/` | `tests/test_e2e.py` |
| only `.md`/docs | — (no pytest; flake8 still runs) |
| unknown path | core fallback: `tests/test_smoke_matrix.py`, `tests/test_pipeline.py`, `tests/test_reference_hashes.py` (with a printed notice) |

Notes pinned by experience (do not "fix" without new evidence):

- `tests/test_ui_video.py` as a whole file hangs in this environment around
  the draft/refine timer tests; use the `-k` subset above, never the full file.
- `tests/reference_hashes.json` must stay byte-identical unless a change is
  human-blessed; `scripts/gate.py` refuses to run (exit 2) when that file is
  in the diff without `--allow-hash-bless`.
- Qt tests run offscreen (`QT_QPA_PLATFORM=offscreen`, set by the gate).
