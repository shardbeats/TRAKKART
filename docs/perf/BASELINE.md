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

## G5 Jacobi spike (2026-12-17, RTX 3060): NO-GO

Ping-pong float-texture Jacobi (24 sweeps, divergence baked on CPU with
the exact `_project_kernel` expression, Neumann walls) vs njit
`jacobi_project`. Speed fails decisively at the real velocity-grid size
(128 side cap, `INK_VEL_SIDE`): CPU 0.35 ms/call vs GPU 3.0 ms/call
(0.12x; launch/upload/readback overhead dominates a 128x96 grid; at
512x384 reference size 3.0 ms CPU vs 16.5 ms GPU, 0.18x). Warm ink bake
measured separately: 55.7 ms total at 128x96 with `project` = 19.8 ms
(36%, 0.33 ms/call) — even a zero-cost projection caps the total ink
gain at 1.55x, below the plan's 2x gate, and the GPU path is slower
than njit before parity is even considered (the spike shader also did
not reach <=1 LSB: float32 sweep ordering plus FBO/upload texture
orientation mismatches). Jacobi projection stays on the njit CPU kernel
(F2a); a GPU win would require moving the whole solver (advect +
vorticity + projection) on-device across all 60 steps, which is out of
the G5 scope. Spike script removed.

## G6 HW decode verification (2026-12-17): N/A, nothing built

The plan premise ("sources are stills; video is export-only") is
outdated: clip import exists (`app/clip.py`/`clip_read.py`/
`clip_probe.py`/`clip_mux.py`, imageio-ffmpeg `get_reader` with
in-ffmpeg proxy downscale and `-vf fps=N` VFR normalization). No
hwaccel usage anywhere in `app/` (grep: only the F3 HW *encoder*
names). Measured on this machine (bundled ffmpeg, 6 s 4K30 testsrc2
clip, decode + fps + scale to 1280x720, null sink): software
**0.60 s**; `-hwaccel cuda -hwaccel_output_format cuda` +
`scale_cuda,hwdownload,format=nv12,fps` **5.84 s** (and plain
`-hwaccel cuda` without the output-format flag fails the filter
graph: fps/scale_cuda cannot consume the delivered nv12/cuda
mismatch). Import is a cold one-shot path already optimized by the
in-ffmpeg downscale (11x per `clip_read` notes); HW decode would add
per-platform hwaccel names, a hwdownload filter chain, and an
F3-style probe/fallback for a slower result. Closed N/A; reopen only
if import time is ever measured hot.

## G7 no-readback presentation spike (2026-12-17, RTX 3060): NO-GO

Basic mechanism proven: `moderngl.create_context()` inside a
`QOpenGLWidget.initializeGL` (platform `windows`) compiles and draws;
`grabFramebuffer` centre pixel `[128,127,64,255]` vs expected
`[128,128,64,255]` (1 LSB orientation/quantization). It fails the
plan's GO criteria, so the UI is untouched:

- **No measured gain worth the risk.** The leg a no-readback path
  would remove is tiny at the 640px Live proxy: PIL->QPixmap
  **1.26 ms/frame** (plus ~0.57 ms `tobytes`) against a Live render
  budget of 120 ms (measured heavy stacks 50 ms at 640px). Saving
  ~1-2 ms/frame cannot pay for a second presentation implementation.
- **Cross-context sharing unproven.** The production GPU chain runs
  on a standalone moderngl context in a worker thread; presenting its
  FBO texture in the Qt widget's context would need cross-context/
  cross-thread texture sharing (or re-running the chain on the GUI
  thread). The spike only drew a quad in one context.
- **Untestable in CI.** Under `QT_QPA_PLATFORM=offscreen` Qt never
  calls `initializeGL` (verified: no context, spike reports FAIL),
  so parity/HiDPI/pan/zoom could not be covered by the offscreen
  test gate; HiDPI device-pixel-ratio handling of `preview_canvas`
  (fit/zoom/pan/crop/compare controllers all drive `setPixmap`) was
  not demonstrated either.

`preview_canvas`/`qt_image` stay as-is; spike script removed.
Reopen only if the presentation leg is ever measured hot (it is
~1% of a Live frame today).

## G8 opt-in GPU export (2026-12-17): implemented, default off

`gpu_export` (pref aditiva, patrón `hw_encode` de F3) rinde el still y
los frames planos de animación con `render_full_kwargs` a tamaño
documento cuando `supports()` pasa; cualquier fallo GL o receta no
soportada cae a CPU por still/frame, con nota honesta vía `notify`
(still GPU/CPU, y "dissolve/morph quedan en CPU" en esos modos).
Dissolve/morph no se tocaron: siguen en el motor de partículas CPU.
El kwarg solo se pasa si está activo (stream MP4 largo incluido), así
los fakes históricos y el default quedan byte-idénticos;
`tests/reference_hashes.json` intacto verificado con el default.
Tests: `tests/test_gpu_export.py` (prefs roundtrip/normalize, plumbing
de opts, fallback byte-idéntico sin GL en still y en frames, y render
real cuando hay GPU). Subsets afectados verdes (export/gif/hw/parity/
ui-export) y flake8 limpio.

## Plan H — preview render optimizations (2026-12-17): implemented

Baseline (640px, this machine): cheap recipe 0.004s; CPU FX stack 0.049s;
Liquid Ink per param change 0.67–0.88s (Live budget 120ms). Ink cProfile
0.727s total: `_step` 0.579s cumulative, `_resize_float` (PIL) 0.212s,
bilinear sample 0.098s, `project` njit 0.032s (F2a).

- H4 debounce restart (`e592c11`): `schedule_refresh` re-arms the single-shot
  timer on every change (removed the `isActive()` guard), so drags render
  once at settle. Stamps `_last_interaction_t` for H2.
- H1 GPU stage cache + final memo (`00a2a1f`): proxy-path base cached
  separately from the CPU `_STAGE_CACHE` (GPU bases differ ≤1 LSB and must
  not poison CPU goldens), keyed on compensated base fields; final-result
  memo (4 entries) makes exact A/B tweaks instant. Export-sized renders
  bypass both.
- H3 segmented post tail (`eb27715`): mixed stacks run maximal GPU stretches
  between CPU-locked entries instead of all-CPU; brand pinned first;
  per-segment CPU replay on GL failure. Parity ≤1 LSB per segment
  (`tests/test_gpu_segmented_tail.py`, real GL).
- H2 draft tier during interactions (`a145e72`): while the last interaction
  is <1200ms old, async proxy renders cap the long side at 480 and (only
  with `pre_ink>0`) Ink grids at dye≤256/vel≤96/pressure≤12; the existing
  500ms idle refine lands document size once settled. `is_heavy_preset`
  includes `pre_ink>0`, so Ink never renders synchronously on the GUI
  thread. Exports never see draft (helper only called from the preview
  worker's draft branch).
- H5 njit bilinear resize for Ink (`844ef64`): **GO**. The Pillow mode-F
  separable model was reverse-engineered exactly (widened support, float64
  accumulation with float32 between passes, reciprocal `*(1/fs)` weight
  argument, vertical-first only when width strictly upscales while height
  strictly downscales): bit-identical to PIL on 24 random shapes plus
  extreme values, and `liquid_ink` output byte-identical kernel vs
  fallback (`tests/test_ink_resize_kernel.py`). Resize itself 1.7–4.2×
  faster at hot shapes; full 640px Ink bake 0.534s vs 0.711s PIL median
  (+24.8%, gate was ≥8%). Default-bilinear `_resize_float` calls only;
  Lanczos stays on PIL.

Gate per phase: affected tests + flake8 (120) + `reference_hashes.json`
intact. Full fast suite still hangs near 96% on this machine (pre-existing;
subset gates per user decision).

## Environment note

`C:\venvs\dev` failed to load Qt after the lock install (incomplete
PySide6-Essentials install; pre-existing, unrelated to F0). Repaired
2026-12-17 with a forced reinstall of PySide6-Essentials/Addons 6.12.1
aligned to the lock; Qt loads again. The repo `.venv` has version drift
vs the lock and is not the reference environment.

## Interaction baseline (2026-12-22)

Measured on Windows 11, Ryzen 16 threads, RTX 3060, `C:\venvs\dev`
(Python 3.14.8, numba 0.68.1, numpy 2.4.6, Pillow 13.0.0). Source:
`ComfyUI_01214.png` 1024² and an upscaled 3000² copy; preview caches
cleared, numba precompiled. Indicative single-shot values, not gates.
Refresh with `python tools/bench/bench.py --interaction --json out.json`.

### Still preview and heavy render (source 3000²)

Heavy variant = `pre_ink=0.10 + grain=20 + vignette=35`.

| Case | Time |
|---|---:|
| Plain preview 640px | 0.046 s |
| Heavy preview 480px | 0.447 s |
| Heavy preview 640px | 0.640 s |
| Heavy preview 1080px | 0.796 s |
| Heavy preview 1600px | 1.031 s |
| Full still 3000², heavy | 2.103 s |

Profile of the heavy 3000² still (2.404 s): Liquid Ink 1.349 s
(`_bake` 0.618 s, 60 `_step` 0.553 s, PIL/RGB resizes ~0.61 s); FX stack
0.919 s (`apply_vignette` 0.599 s, `apply_grain` 0.290 s).
At 640px: plain 0.047 s, FX-only 0.062 s, Ink-only 0.316 s, both 0.353 s.

### Motion (source 3000² unless noted)

| Case | Time |
|---|---:|
| `SPOTIFY_916` preset dissolve 64 trans (154 frames) @360px | 0.087–0.111 s |
| `SPOTIFY_916` dissolve @1024–1200px | 0.26–0.34 s |
| `SPOTIFY_916` forced mix/both 64f heavy @360px | 8.0–12.1 s |
| `SPOTIFY_916` forced mix/both 64f heavy @1024px | 30.8–38.4 s |
| `SPOTIFY_916` forced mix 150f heavy @360px | 24.8–29.0 s |
| `DISTRO_3000` both 6f heavy @1080px | 3.48 s |
| `DISTRO_3000` both 6f heavy @3000px Full doc | 12.11 s |
| `DISTRO_3000` both 6f no effects @3000px | 2.40 s |
| `DISTRO_3000` both 40f heavy @360/720/1080/1200px | 7.37 / 19.47 / 26.04 / 27.62 s |
| Draft candidate 4f @320px + Ink caps, heavy | 0.404 s (`DISTRO_3000`), 0.182 s (`SPOTIFY_916` mix) |

### Video

154 frames @360px: GIF 0.099 s; MP4 libx264 0.281 s; MP4 with HW probe
0.665 s. Filmstrip 10 thumbs on a 15.5 s proxy: 1.745 s with
`session_frames_at` (10 FFmpeg processes) vs 0.173 s reading one 10-frame
window in a single FFmpeg (~10x).

### Parallel frame render evaluation (2026-12-22)

Spike on 12 heavy frames (bayer8 BW + `pre_ink=0.10` + `grain=20` +
`vignette=35`, 640² source, source `ComfyUI_01214.png`, reference
machine/environment):

| Mode | Samples (s) | Median (s) |
|---|---:|---:|
| Serial `render_spec` | 1.794, 1.225 | 1.510 |
| `ThreadPoolExecutor(max_workers=4)` | 0.531, 0.541 | 0.536 |

Per-frame `tobytes()` parity: **True** (all 12 frames byte-identical).
Speedup: **2.81x** (meets the ≥20% GO gate). **Verdict: GO** for a bounded
parallel frame-render follow-up (ordered results, bounded in-flight queue);
not wired into product code in this plan. Memory was not pinned beyond
observing both modes on this 12-frame set; the follow-up must keep the
existing O(window) caps.

## Interaction after (2026-12-22)

Same reference machine/environment and source as the baseline above;
single-shot indicative values (not gates). `tools/bench/bench.py
--interaction` (1024 synthetic gradient) after the changes:

| Case | After |
|---|---:|
| plain preview 640px | 0.014 s |
| heavy preview 640px | 0.654 s |
| Motion dissolve 64f @360px | 0.096 s |
| Motion both 6f @360px | 0.049 s |

Targeted same-source check (`ComfyUI_01214.png`, 3000²; heavy =
`pre_ink=0.10 + grain=20 + vignette=35`):

| Case | Before | After |
|---|---:|---:|
| Heavy preview 640/1080/1600px | 0.640 / 0.796 / 1.031 s | 0.730 / 0.849 / 1.122 s |
| Heavy still 3000² | 2.103 s | 2.006 s |
| Motion draft 4f @320px + Ink caps, heavy | 0.404 s | 0.375 s |
| Motion both 6f @1200px, heavy | 1.979–2.371 s | 2.236 s |
| Filmstrip 10 thumbs on 15.5 s proxy | 1.745 s | **0.102 s** |

Preview micro-optimizations are within single-shot noise on one large still;
the structural win is the interaction scheduler (draft tier, stale-worker
cancellation, idle refine, no document-size still refine) plus the video
filmstrip batch (17x on the reference proxy). FX mask/grid caches target
repeated same-size frames (Motion playback). Parallel frame rendering is a
measured GO for a follow-up plan.
