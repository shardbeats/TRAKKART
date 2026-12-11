# GIF compression for export — design (2026-12-10)

## Intent & why

Long GIFs (+5 s) currently ship at 50 MB or more, which locks them out
of most social-network uploads. The owner confirmed: (1) bundling one
more native binary is fine if it makes a more solid tool, and
(2) the goal is social-upload compatibility, not saving disk space.
So this version buys maximum size reduction with a vendored optimizer
binary, exposed as export presets with honest weight estimates.

## How it works today

- `save_gif` (`app/anim/io.py`) writes every frame **complete** at
  **document size** (canvas-size GIFs since 2.17.2) with a shared
  128-color palette (exact-union path or first-frame MEDIANCUT).
  Pillow `optimize=True` does NOT do inter-frame diffing, so a
  150-frame canvas GIF is ~150 full frames of LZW dither noise.
- Frame budget: `GIF_LIST_MAX = 900` (`app/anim/limits.py`); RAM guard
  `MAX_GIF_PIXELS`.
- Estimate precedent: `estimate_gif`/`estimate_webp`/`estimate_mp4`
  (`app/anim/plan.py`) are conservative upper bounds for the plan
  list, marked `~`, never promises. WebP anim (~1/3 of GIF) and MP4
  already exist as lighter alternatives.
- Export runs on a worker thread (`app/ui/workers.py`); prefs clamp
  via `PREF_CLAMPS` (`app/export_prefs.py`); tooltips in EN.

## Goals

1. A 5–15 s canvas GIF fits social limits: preset "Redes" targets
   ≤10 MB, plus a target-size mode (1–100 MB) that steps settings
   down until the output fits (or reports it honestly can't).
2. One-click presets in the export dialog with a `~MB` plan-line
   estimate that follows the existing conservative-estimate
   convention.
3. Zero new pip/runtime deps; offline-first intact (vendored blob,
   no network at build or run).
4. Legacy path byte-identical when compression is off
   (`tests/reference_hashes.json` untouched).

## Non-goals / anti-goals

- No changes to MP4/WebP/APNG writers or their estimates.
- No reimplementation of per-region frame-diff in Pillow (on dithered
  grain nearly every pixel changes per frame, so the win is marginal;
  gifsicle covers this class).
- No network at runtime; no silent quality loss (every reduction is
  an explicit preset or an explicit target size).
- Failure of the compressor must never fail the export: fallback
  always ships a valid GIF.

## Constraints

- **gifsicle is GPL-2.0-only** (README/COPYING, E. Kohler). It must
  NOT be linked or combined: run it as a separate process at arm's
  length (same pattern as the bundled FFmpeg, see
  `THIRD-PARTY-NOTICES.md`). TRAKKART code stays GPL-3.0-only; the
  distribution is an aggregate of separate programs.
- Upstream offers no official Windows builds; binary provenance
  (source URL, version, SHA-256) must be recorded like
  `FFMPEG-BUILD-INFO.txt`.
- Offline, CPU-local, no new pip deps; code/docstrings in English.

## Approaches considered

**A. Vendor gifsicle + post-process presets (picked).** Post-pass
`-O3 --lossy --colors` over the `save_gif` output; 50–70% typical
reduction; the standard tool behind every web GIF compressor.
Cost: vendor a Windows exe (~a few hundred KB), add license text +
source offer, wire into portable + installer builds.

**B. Pure-Pillow frame-diff (fallback).** Changed-region frames with
transparency, zero new binaries. Rejected as primary: on our
dithered aesthetic most pixels change every frame, so expected
savings are only 20–40% and we'd reimplement gifsicle badly.
Kept as the offline fallback in lite form (below).

**C. GIF via bundled FFmpeg palettegen/paletteuse (rejected).**
Zero new binaries, but ffmpeg's GIF muxer has no gifsicle-level
frame-diff: worse size/quality ratio plus subprocess plumbing for
less gain. WebP/MP4 already cover the "use another codec" answer.

## The design (approach A + B-fallback, as approved)

1. **Vendored binary.** `third_party/gifsicle/gifsicle.exe` committed
   to the repo + `third_party/gifsicle/BUILD-INFO.txt` (version,
   source URL, SHA-256, license note). `build_portable.py` bundles it
   next to the exe and writes `GIFSICLE-BUILD-INFO.txt` beside
   `FFMPEG-BUILD-INFO.txt`; the installer picks it up automatically
   (it packs `dist/portable/TRAKKART/*`). Resolution helper
   `app/gif_compress.py::gifsicle_exe()` (frozen bundle path first,
   repo path for dev). My call.
2. **Pipeline.** `save_gif` keeps writing the current output
   untouched; new `compress_gif(path, preset)` runs gifsicle as a
   subprocess onto a temp file and atomically replaces the output
   (tmp+rename, the project's atomic-export convention). Presets:
   `off` (skip, byte-identical), `balanced` (`-O3`, moderate lossy,
   128 colors), `social` (stronger lossy, 64–128 colors; downscale
   only as the final target-ladder rung, always reported — owner
   decision) + `gif_target_mb`
   (modifier of `social` only: the spin is enabled only with that
   preset; my call). The tuner retries with stronger settings until
   under N MB or exhausts the ladder, then ships the smallest and
   reports it explicitly (see notification rule below).
3. **Fallback (B-lite).** If the binary is missing or exits
   non-zero: log a warning, collapse exact-duplicate consecutive
   frames (merging durations, which Pillow already fuses cheaply),
   step the shared palette down per preset, save via the current
   path. Export never fails because of compression.
   Notification rule (my call, follows the "no silent quality loss"
   anti-goal): every skip, fallback, or missed target surfaces in
   the export result dialog AND the status bar — never log-only.
4. **Prefs & UI.** New export prefs `gif_compress`
   (`off|balanced|social`, default `balanced` — my call, say so if
   you want `off`) clamped in `PREF_CLAMPS`, and `gif_target_mb`
   (int, 1–100, default 10, modifier of `social` only; my call).
   Owner decision 2026-12-10: **every GIF-emitting path routes
   through the same compression choke point and exposes its own
   choice** (dialog combo + target-MB spin, batch option, CLI
   `--gif-compress` / `--gif-target-mb`, clip export, social-pack,
   headless/MCP render). Each caller passes explicit params
   defaulting to the global pref; exact widget per surface follows
   that surface's conventions (builder). Tooltips EN; plan line
   shows `~MB` via `estimate_gif_compressed()` (conservative ratio
   table measured by the builder, upper bound, never a promise).
5. **Compliance.** `THIRD-PARTY-NOTICES.md`: new gifsicle section
   (GPL-2.0-only, separate-process, source links + 3-year offer);
   ship `licenses/GPL-2.0.txt` (COPYING) with the app; About dialog
   names it; release notes carry the written source offer (same
   pattern as FFmpeg). No `win.*` renames, no schema/preset-key
   changes.
6. **Tests & gates.** New `tests/test_gif_compress.py`: preset→flags
   mapping, fallback with binary hidden, estimate bounds, one
   pinned end-to-end (small fixture, deterministic for a pinned
   binary). Legacy GIF bytes unchanged; per-commit gate stays
   `pytest -m "not slow" -n auto` + `flake8 --max-line-length=120`,
   Qt offscreen.
7. **Docs.** MANUAL ES/EN export section (preset table + what
   "Redes ≤10 MB" means), CHANGELOG entry, THIRD-PARTY-NOTICES as
   above.

## Left to the builder

- Exact CLI flags per preset and the estimate ratio table
  (measure on repo fixtures, dithered + flat).
- Which trustworthy Windows build to vendor (record provenance).
- Widget placement details in the motion section, timeout/kill
  values for the subprocess, temp-file naming.
- Anything else the repo's conventions already answer
  (worker pattern, atomic replace, estimate style).

## Open questions for the owner (builder check 2026-12-10)

RESOLVED 2026-12-10 by the owner:

1. **ROADMAP L1 superseded.** Owner confirmed L1 no longer stands;
   gifsicle ships vendored. The implementation plan amends
   ROADMAP L1 (EXTERNAL ONLY → vendored, arms-length subprocess,
   same aggregate pattern as FFmpeg).
2. **Scope: all GIF outputs, each with its own choice.** Dialog,
   batch, CLI, clip export, social-pack, headless/MCP — every
   GIF-emitting path routes through the choke point and exposes
   on/off (+ preset/target where the surface allows).
3. **Downscale allowed as last ladder rung only (option b).**
   Fixed presets never change dimensions (canvas-size guarantee
   intact); the target-size tuner may downscale as its final step
   and must report it in the export result.
