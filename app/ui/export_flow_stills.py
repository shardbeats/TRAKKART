"""Export flow stills execution: sync/async stills + clip-first order.

Group module of the export_flow split (Task H): `_wants_stills` gate,
blocking `_run_export_sync` (tests + fallback) and async-by-default
`run_export`. `show_exported` resolves through the `export_flow`
facade at call time so the existing `monkeypatch.setattr` pins keep
working. Execution order (clip files first, stills after) untouched.
"""

from __future__ import annotations

from app.ui.export_flow_clip import _run_clip_exports
from app.ui.export_flow_done import (
    _snapshot_morph, morph_src_for_mode, on_export_done, on_export_error,
    status_tail,
)


def _slowdown_note(preset, size) -> str:
    """No-numba ED warning for the done-notes/status (F1b), '' if N/A."""
    try:
        from app.kernels import ed_slowdown_warning

        msg = ed_slowdown_warning(getattr(preset, "method", ""), size)
    except Exception:  # noqa: BLE001 - warning must never block export
        return ""
    if msg:
        import logging

        logging.getLogger("trakkart").warning(msg)
    return msg or ""


def _wants_stills(selection, mp4: bool, webp: bool,
                  apng: bool,
                  tiff: bool, social: bool, sep: bool, sp404: bool) -> bool:
    """Any still output on (image/thumb/vector/anim/meta + extras)."""
    try:
        sel = selection
        if any((sel.image, sel.thumb_1080p, sel.vector, sel.anim,
                sel.metadata, bool(getattr(sel, "black_vector", False)))):
            return True
    except Exception:  # noqa: BLE001
        return True
    try:
        if any((mp4, webp, apng, tiff, social, sep, sp404)):
            return True
    except Exception:  # noqa: BLE001
        return True
    return False


def _run_export_sync(win, *, base: str, out_dir, selection, gif_opts: dict,
                     overwrite: str, size: int, format: str,
                     quality: int, mp4: bool = False,
                     mp4_size: str = "1080p", hw_encode: bool = False,
                     gpu_export: bool = False,
                     webp: bool = False,
                     apng: bool = False,
                     tiff: bool = False, social: bool = False,
                     dpi: int = 300, icc: bool = False,
                     sep: bool = False, sep_trap: bool = False,
                     sp404: bool = False,
                     gif_compress: str = "balanced",
                     gif_target_mb: int | None = 10,
                     clip: dict | None = None) -> None:
    """Blocking export (tests + fallback): the pre-worker behavior, intact."""
    from dataclasses import replace
    from pathlib import Path

    from PySide6.QtWidgets import QMessageBox

    from app.services.export_service import export_full
    from app.ui import export_flow as _ef
    from app.ui import video_controller as _vc
    from app.ui.export_flow_done import skipped_note
    from app.video_io import VideoBackendMissing

    _vc.cancel(win)
    preset = win.current_params()
    if bool(getattr(selection, "black_vector", False)):
        preset = replace(preset, vector_black=True)
    go = dict(gif_opts) if isinstance(gif_opts, dict) else {"frames": gif_opts}
    mode_go = str(go.get("mode", "both"))
    notes: list[str] = []  # compression notes: dialog text + one status line
    slow = _slowdown_note(preset, size)
    if slow:
        notes.append(slow)
    clip_names = _run_clip_exports(win, base, out_dir, clip, preset, notify=notes)
    if not _wants_stills(selection, mp4, webp, apng, tiff, social, sep, sp404):
        # Clip-only export (no still open): still bundle skipped.
        if clip_names:
            _ef.show_exported(win, Path(out_dir).resolve(), clip_names,
                              notify=notes)
        else:
            QMessageBox.information(win, "TRAKKART", "Nothing selected to export.")
        return
    try:
        env = dict(getattr(win, "_envelopes", {}) or {})
    except Exception:  # noqa: BLE001
        env = {}
    try:
        paths, skipped = export_full(
            win.src, preset, out_dir, base=base, store=win.store,
            preset_name=win.cmb_preset.currentText(), selection=selection,
            overwrite=overwrite,
            gif_frames=int(go.get("frames", 6)), gif_mode=mode_go,
            gif_fps=int(go.get("fps", 8)), gif_size=int(go.get("size", 1200)),
            gif_pingpong=bool(go.get("pingpong", False)),
            gif_compress=str(gif_compress), gif_target_mb=gif_target_mb,
            size=int(size), format=str(format), quality=int(quality),
            mp4=bool(mp4),
            hw_encode=bool(hw_encode or go.get("hw_encode", False)),
            gpu_export=bool(gpu_export or go.get("gpu_export", False)),
            mp4_fps=int(go.get("fps", 8)),
            mp4_size=str(go.get("mp4_size", mp4_size)),
            webp=bool(webp),
            apng=bool(apng),
            tiff=bool(tiff),
            dpi=int(dpi or 300), icc=bool(icc),
            social=bool(social),
            sep=bool(sep),
            sep_trap=bool(sep_trap),
            sp404=bool(sp404),
            morph_src=morph_src_for_mode(win, mode_go),
            envelopes=env,
            notify=notes,
        )
    except VideoBackendMissing as e:
        QMessageBox.warning(win, "TRAKKART", str(e))
        win._status("MP4 needs the video extra (still exports skipped)")
        return
    if skipped and not paths:
        QMessageBox.information(
            win, "TRAKKART",
            f"Skipped: {base} already exists (policy: skip).")
        win._status(f"Export skipped (exists): {base}")
        return
    note = skipped_note(skipped)
    _ef.show_exported(win, Path(out_dir).resolve(),
                      [p.name for p in paths.values()] + list(clip_names), note,
                      notify=notes)
    win._status(f"Exported to {Path(out_dir).resolve()}{status_tail(note, notes)}")


def _on_export_progress(win, stage: str, done: int, total: int) -> None:
    """Background export progress on the shared action-bar (GUI thread)."""
    import time

    total = max(1, int(total))
    done = max(0, min(int(done), total))
    try:
        win.progress.setRange(0, total)
        win.progress.setValue(done)
        win.progress.show()
    except Exception:  # noqa: BLE001
        pass
    if str(stage) != "video":
        win._export_progress_t0 = time.time()
        win._status("Rendering still...")
        return
    # Export ETA from the stage start (worker emits every 10 frames).
    start = getattr(win, "_export_progress_t0", None) or time.time()
    win._export_progress_t0 = start
    elapsed = max(1e-6, time.time() - start)
    fps = done / elapsed
    eta = (total - done) / fps if fps > 0 else 0.0
    m, s = divmod(int(eta), 60)
    h, m = divmod(m, 60)
    eta_str = f"{h}h {m}m {s}s" if h > 0 else f"{m}m {s}s"
    win._status(f"Rendering video {done}/{total} frames · ETA {eta_str}")


def run_export(win, *, base: str, out_dir, selection, gif_opts: dict,
               overwrite: str, size: int, format: str,
               quality: int, mp4: bool = False,
               mp4_size: str = "1080p", hw_encode: bool = False,
               gpu_export: bool = False,
               webp: bool = False,
               apng: bool = False,
               tiff: bool = False, social: bool = False,
               dpi: int = 300, icc: bool = False,
               sep: bool = False, sep_trap: bool = False,
               sp404: bool = False,
               gif_compress: str = "balanced",
               gif_target_mb: int | None = 10,
               clip: dict | None = None,
               _sync: bool = False) -> None:
    """Render full-res + bundle (+MP4/WebP/seps) per options. Stills always full-res;
    MP4 uses its own size (Canvas/1080p/720p) so 3000px docs don't ship GBs;
    WebP reuses the GIF frames at ~1/3 the weight; seps write one PNG per ink.
    Clip files (Export window section) render synchronously first.

    Async by default (ExportWorker, no GUI freeze); `_sync=True` or
    `win._export_sync` keeps the blocking path (tests).
    """
    import copy
    from dataclasses import replace

    from PySide6.QtWidgets import QMessageBox

    from app.ui import export_flow as _ef
    from app.ui import video_controller as _vc
    from app.video_io import VideoBackendMissing

    _vc.cancel(win)
    if bool(_sync) or bool(getattr(win, "_export_sync", False)):
        _run_export_sync(win, base=base, out_dir=out_dir, selection=selection,
                         gif_opts=gif_opts, overwrite=overwrite,
                         size=size, format=format, quality=quality, mp4=mp4,
                         mp4_size=mp4_size, hw_encode=hw_encode,
                         gpu_export=gpu_export,
                         webp=webp, apng=apng, tiff=tiff,
                         social=social, dpi=dpi, icc=icc, sep=sep,
                         sep_trap=sep_trap, sp404=sp404,
                         gif_compress=gif_compress, gif_target_mb=gif_target_mb,
                         clip=clip)
        return
    running = getattr(win, "_export_worker", None)
    try:
        is_running = bool(running is not None and running.isRunning())
    except Exception:  # noqa: BLE001
        is_running = False
    if is_running:
        win._status("Export already running...")
        return
    if win.src is None and not clip:
        QMessageBox.information(win, "TRAKKART", "Open an image first.")
        return
    try:
        preset = win.current_params()
    except Exception as e:  # noqa: BLE001
        QMessageBox.warning(win, "TRAKKART", f"Export error: {e}")
        return
    if bool(getattr(selection, "black_vector", False)):
        preset = replace(preset, vector_black=True)
    # Clip files render synchronously first (same pass as the dialog plan);
    # stills follow on the worker (or not at all when clip-only).
    clip_notes: list[str] = []
    slow = _slowdown_note(preset, size)
    if slow:
        clip_notes.append(slow)
    clip_names = _run_clip_exports(win, base, out_dir, clip, preset,
                                   notify=clip_notes)
    if not _wants_stills(selection, mp4, webp, apng, tiff, social, sep, sp404):
        from pathlib import Path as _P

        _ef.show_exported(win, _P(out_dir).resolve(), clip_names,
                          notify=clip_notes)
        return
    go = dict(gif_opts) if isinstance(gif_opts, dict) else {"frames": gif_opts}
    mode_go = str(go.get("mode", "both"))
    try:
        src_snapshot = win.src.copy()
    except Exception:  # noqa: BLE001
        src_snapshot = win.src
    try:
        preset_snapshot = copy.deepcopy(preset)
    except Exception:  # noqa: BLE001
        preset_snapshot = preset
    morph_snapshot = _snapshot_morph(morph_src_for_mode(win, mode_go))
    try:
        preset_name = win.cmb_preset.currentText()
    except Exception:  # noqa: BLE001
        preset_name = ""
    from app.ui.workers import ExportWorker

    try:
        env_snapshot = dict(getattr(win, "_envelopes", {}) or {})
    except Exception:  # noqa: BLE001
        env_snapshot = {}
    worker = ExportWorker(
        src_snapshot, preset_snapshot, out_dir, base=base, store=win.store,
        preset_name=preset_name, selection=selection, overwrite=overwrite,
        gif_frames=int(go.get("frames", 6)), gif_mode=mode_go,
        gif_fps=int(go.get("fps", 8)), gif_size=int(go.get("size", 1200)),
        gif_pingpong=bool(go.get("pingpong", False)),
        gif_compress=str(gif_compress), gif_target_mb=gif_target_mb,
        size=int(size), format=str(format), quality=int(quality),
        mp4=bool(mp4), mp4_fps=int(go.get("fps", 8)),
        hw_encode=bool(hw_encode or go.get("hw_encode", False)),
        gpu_export=bool(gpu_export or go.get("gpu_export", False)),
        mp4_size=str(go.get("mp4_size", mp4_size)),
        webp=bool(webp), apng=bool(apng), tiff=bool(tiff), dpi=int(dpi or 300),
        icc=bool(icc), social=bool(social),
        sep=bool(sep), sep_trap=bool(sep_trap), morph_src=morph_snapshot,
        sp404=bool(sp404), envelopes=env_snapshot,
        parent=win,
    )
    worker.finished_ok.connect(
        lambda paths, skipped, _w=worker: on_export_done(
            win, paths, skipped, base, out_dir,
            notify=[*clip_notes, *list(getattr(_w, "notes", []) or [])]))
    worker.error.connect(lambda msg: on_export_error(win, msg))
    worker.progress.connect(
        lambda stage, done, total: _on_export_progress(win, stage, done, total))
    win._export_worker = worker
    win._status(f"{slow} Exporting in background..." if slow
                else "Exporting in background...")
    try:
        worker.start()
    except VideoBackendMissing as e:
        win._export_worker = None
        QMessageBox.warning(win, "TRAKKART", str(e))
        win._status("MP4 needs the video extra (still exports skipped)")


__all__ = ["_wants_stills", "_run_export_sync", "run_export"]
