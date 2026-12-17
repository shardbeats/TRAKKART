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

## Bundle and frozen exe (F1a, 2026-12-17)

Rebuilt with the unified lock (`build_portable.py --skip-tests`, measurement
build, not a release). Two strips applied by the build:

- `opengl32sw.dll` removed after build (`strip_software_gl`): safe because
  `app/gpu.py:available()` falls back to CPU on any GL-context failure and
  the frozen GUI smoke passed without it (see below).
- PyAV excluded at PyInstaller level (`--exclude-module av`): `av` is
  ambient in the dev venv but not in `requirements.lock.txt` and never
  imported by the app (imageio's pyav plugin is optional at runtime).

| metric | before | after |
|---|---|---|
| `_internal` total | 425.8 MB | 359.1 MB (-66.7 MB) |
| portable zip | 187.8 MB | 159.1 MB (-28.7 MB) |
| `av.libs` / `av` | 64.1 + 2.7 MB | absent |

Remaining payload is dominated by llvmlite (114.8 MB), the bundled ffmpeg
(100.5 MB) and PySide6 (73.6 MB) — all load-bearing, none strippable
without a product decision.

Frozen smoke (offscreen): `--cli --list-presets` exits 0 in 1.02s; the GUI
exe is alive and responding 6s after launch with `opengl32sw.dll` absent.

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
- Frozen-exe startup and bundle size measured in F1a (section above):
  CLI smoke 1.02s, GUI alive at 6s, construction does not dominate —
  **F1c stays NO-GO** confirmed.

## F4 GPU post-FX spike (2026-12-17, RTX 3060)

Full still, 3000x2000 random noise in (2000x2000 doc out), SLIME+bayer8
with the full candidate stack (vignette+scanlines+grille+letterbox+
fade+split_tone+brand): GPU chain **278ms** vs CPU `render` **1190ms**
(~4.3x). Above the 120ms Live budget at doc size — expected: the budget
targets the 640px proxy; F4 pays on Full stills (FR-5 = report, no
assert). Parity gate ≤1 LSB holds on the pinned harness
(`tests/test_gpu_parity.py`, 13 passed). Note: with seed-7 noise at
3000px/900px, 153/11 isolated pixels exceed 1 LSB **on HEAD too**
(verified by stash A/B, identical counts with/without F4) — a
pre-existing 4a dither-parity edge, not introduced by the post pass.

## G2 glow spike (2026-12-17, RTX 3060): NO-GO

Separable GLSL gaussian (sigma=radius, trunc 3sigma, edge clamp, H/V
FBO passes with uint8 quantization between) + screen composite vs
`app/fx.py:apply_glow` (Pillow `GaussianBlur`) on the pinned harness
(gradient/photo/flat, radii 2/8/20, thresholds 0/128, intensity 60):
worst maxdiff **5 LSB** (gradient r=20 t=0); photo r=8/20 t=0 = 3;
only flat matches exactly. A float64 numpy separable gaussian (upper
bound for any shader version) also exceeds the gate (glow maxdiff 2-3),
because Pillow's blur kernel is not a plain discrete gaussian at
sigma=radius. Glow stays **CPU-locked**; spike script removed.

## Environment note

`C:\venvs\dev` failed to load Qt after the lock install (incomplete
PySide6-Essentials install; pre-existing, unrelated to F0). Repaired
2026-12-17 with a forced reinstall of PySide6-Essentials/Addons 6.12.1
aligned to the lock; Qt loads again. The repo `.venv` has version drift
vs the lock and is not the reference environment.
