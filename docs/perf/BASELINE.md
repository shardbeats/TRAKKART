# TRAKKART performance baseline (F0, 2026-12-17)

Measured with `tools/bench.py` on the reference machine (Windows 11,
AMD Ryzen, Python 3.14.8, lock versions, numba available, JIT caches
warm). Numbers are single-shot (best-of-1) indicative wall times, not
gates. Re-run `python tools/bench.py --startup --json out.json` to
refresh them on other hardware.

## Full renders by stage (seconds)

`base_s` = canvas -> liquids -> pre -> grade -> dither (`render_base`);
`stack_s` = post-dither FX stack (`apply_stack`).

| case | 640 total (base/stack) | 1080 total (base/stack) | 3000 total (base/stack) |
|---|---|---|---|
| bw_ed | 0.003 (0.003/0.000) | 0.008 (0.008/0.000) | 0.066 (0.066/0.000) |
| color_ed | 0.004 (0.004/0.000) | 0.010 (0.010/0.000) | 0.087 (0.087/0.000) |
| ordered | 0.004 (0.004/0.000) | 0.011 (0.011/0.000) | 0.091 (0.091/0.000) |
| liquid_ink | 0.891 (0.891/0.000) | 1.017 (1.017/0.000) | 1.702 (1.702/0.000) |
| datamosh | 0.014 (0.004/0.010) | 0.031 (0.014/0.018) | 0.213 (0.116/0.098) |
| fx_stack_only | 0.057 (0.004/0.052) | 0.148 (0.013/0.134) | 0.950 (0.099/0.851) |

Readings:

- Error diffusion is a non-issue **with numba**: color ED at 3000px is
  0.087s. Without numba (kernel bench below) the same work is tens of
  seconds — that cliff is what F1b's warning covers.
- Liquid Ink dominates the base stage at every size (1.7s at 3000px,
  ~19x ordered). Its cost is size-insensitive (640->3000 only doubles),
  which points at the fixed coarse-grid solver (Jacobi pressure
  projection, `liquid_ink.py:273`), i.e. F2a's target.
- The FX stack dominates only when heavy post FX is on (jpeg+grain+
  vignette: 0.85s of 0.95s at 3000px) but is cheap at preview size
  (0.05s at 640px). F4 (GPU post-FX) therefore helps large-preview /
  heavy-stack iteration, not the common 640px Live path.

## ED kernels: numpy vs numba (seconds, legacy bench)

| size | kernel | numpy BW | numpy color | numba BW | numba color |
|---|---|---|---|---|---|
| 480 | floyd | 0.30 | 3.75 | 0.02 | 0.02 |
| 480 | jjn | 0.80 | 7.93 | 0.02 | 0.02 |
| 960 | floyd | 1.24 | 15.30 | 0.06 | 0.07 |
| 960 | jjn | 3.54 | 31.68 | 0.08 | 0.08 |

## Startup

- `import main` (fresh interpreter, source): **0.010s** — entry point
  stays lazy, no Qt/numba at import.
- `MainWindow` construction (repo `.venv`, offscreen, OS cache warm):
  QApplication 0.11s + import 0.12s + construct 0.57s = **0.80s** total.
  A fully cold first run measured 6.1s, dominated by DLL paging /
  antivirus scanning, not by panel construction.

## Decisions taken from this baseline

- **F1c (lazy panels): NO-GO.** Warm construction is 0.57s and the cold
  spike is OS-level caching, which lazy panels cannot fix. Revisit only
  if the frozen exe (F1a) shows construction dominating its startup.
- **F6 (Pillow-AllSIMD): NO-GO for now.** No measured stage is
  resize/blur-dominated (all bench presets run with pre-effects off;
  the hot stages are the ink solver and the FX stack). AllSIMD would
  need a resize/blur-heavy profile first. Revisit with data, per plan.
- **F2a (Jacobi njit) confirmed as the top engine win** (liquid_ink
  base stage, size-insensitive cost).
- **F1b (no-numba warning) confirmed necessary**: numpy color ED at
  960px is 15-32s vs 0.07-0.08s with numba (~200-400x).
- Frozen-exe startup and bundle size are **not** in this baseline:
  they are measured in F1a after the rebuild with the unified lock.

## Environment note

`C:\venvs\dev` currently fails to load Qt (`PySide6/__init__.py`
missing after the lock install; pre-existing, unrelated to F0). The
repo `.venv` loads Qt correctly and was used for the window timing.
Repairing the dev venv is a local-environment task, not a repo change.
