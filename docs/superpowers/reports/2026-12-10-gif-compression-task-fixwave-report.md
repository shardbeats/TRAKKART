# Fix-wave report — final whole-branch review of feat/gif-compression

Branch: `feat/gif-compression`. All 9 verbatim review items applied, nothing else.
Commit message: `fix: ola de revision final (avisos headless/clip, minores)`.

## Per-item changes (file:line, post-edit)

1. **I1a — thread clip compression notes**
   - `app/ui/clip_export.py:139-144` — `render_clip_export(...)` gains `notify: list | None = None`
     (None → internal throwaway; both call sites preserved).
   - `app/ui/clip_export.py:174-182` — GIF branch builds `notes = notify if isinstance(notify, list) else []`
     and passes it to `compress_gif` (was hardcoded `[]`).
   - `app/ui/export_flow_clip.py:10-11,53,68-74` — `_run_clip_exports(...)` gains `notify: list | None = None`,
     resolves the shared/throwaway list once, forwards `notify=notes` to `render_clip_export`.
   - `app/ui/export_flow_stills.py:68` (sync) — bundle-path caller passes its existing `notes` list through.
   - `app/ui/export_flow_stills.py:72-73` (sync clip-only) — `show_exported(..., notify=notes)` so clip-only
     exports surface the notes in the dialog.
   - `app/ui/export_flow_stills.py:211-218,260` (async) — same via local `clip_notes`, merged with worker notes
     (`notify=[*clip_notes, *worker_notes]`) in `on_export_done`; clip-only branch passes `notify=clip_notes`.
   - `app/ui/clip_export.py:285-289,305-308` — standalone `export_clip` collects `notes`, passes `notify=notes`,
     appends them to the status line (`Clip {kind} exported: … (f @fps)(note · note)`).
2. **I1b — surface notes on headless surfaces**
   - `app/cli.py:64,67,71-82` — `_single` result dicts (ok/skipped/error) all carry a `"notes"` key
     (real list on ok, `[]` otherwise); `notify=notes` passed to `export_with_options`.
   - `app/cli.py:148-150` — `run_cli` prints `note {file}: {n}` lines after each `ok` line.
   - `app/batch.py:126-143` — `_render_one` ok/error dicts carry `"notes"`; `notify=notes` passed through.
   - `app/batch.py:219,279-295` — sequential path: skipped row gets `"notes": []`; ok row carries real `notes`
     (`notify=notes` passed); error row gets `"notes": []`. Additive keys only, no schema break.
3. **THIRD-PARTY-NOTICES.md checklist item 2** (`THIRD-PARTY-NOTICES.md:124-125`) — `(FFmpeg GPLv3)` →
   `(FFmpeg GPLv3 + gifsicle GPL-2.0)`.
4. **"Last reviewed" → 2.22.0** (`THIRD-PARTY-NOTICES.md:130`) — `release v2.21.1` → `release v2.22.0`
   (matches unreleased `[2.22.0]` CHANGELOG entry).
5. **MANUAL_EN.md English label** (`MANUAL_EN.md:235`) — `"Redes ≤10 MB" is the` → `"Social ≤10 MB" is the`.
6. **Motion tooltip honesty** (`app/ui/export_sections_motion.py:75`) — `balanced trims weight` →
   `balanced lossy-trims weight` (names the `--lossy=80` step; one word).
7. **`_FINAL_RUNG_CAP_PX` single source** (`app/gif_compress.py:18,164-171`) —
   `480.0` literal → `from app.anim.limits import GIF_MAX_SIDE` + `_FINAL_RUNG_CAP_PX = float(GIF_MAX_SIDE)`
   (verified `GIF_MAX_SIDE = 480`, `app/anim/limits.py:11`; no cycle — leaf module).
8. **`gifsicle_build_info` timeout** (`build_portable.py:133-136`) — `--version` `check_output` gains `timeout=60`.
9. **I2 — staged fallback save** (`app/gif_compress.py:361-380`) — `_fallback_ship` writes via
   `fallback_compress(frames, tmp, …)` to `_scratch_tmp(dest, ".gif")` (Pillow infers GIF from suffix),
   then `os.replace(tmp, dest)`; failure path unlinks tmp and re-raises (outer `compress_gif` still ships
   original + skip note — behavior identical, dest never half-written).

## Covering tests + verification

- Required: `$env:QT_QPA_PLATFORM='offscreen'; C:\venvs\dev\Scripts\python.exe -m pytest
  tests/test_gif_compress.py tests/test_gif.py tests/test_export.py -q` → **98 passed in 19.85s**.
- Required: `flake8 app tests --max-line-length=120` → **clean (exit 0, no output)**.
- Extra sanity (touched clip-flow paths): `pytest tests/test_ui_export.py -k clip` → **7 passed**;
  flake8 on all touched files → clean. `test_export_flow_clip_only_writes_gif` passes unchanged
  (new `notify` params default to None, positional call sites preserved).
