"""Export flow dialog orchestration: plan + accept + dispatch.

Group module of the export_flow split (Task H): session-clip summary
for the dialog and the `export` entry point (pro dialog by default,
`quick` repeats the last bundle). `resolve_collision` resolves through
the `export_flow` facade at call time so the existing
`monkeypatch.setattr` pins keep working.
"""

from __future__ import annotations

from app.ui.export_flow_opts import (
    _dialog_kwargs, _gif_opts_from_prefs, _gif_opts_from_preset, _run_kwargs,
)


def _clip_info_for_dialog(win) -> dict | None:
    """Session-clip summary for the Export window (None when no clip)."""
    from app.clip import clip_duration
    from app.ui import clip_controller as _cc

    if not _cc.has_clip(win):
        return None
    try:
        info = dict(getattr(win, "_clip_info", {}) or {})
        n = len(getattr(win, "_clip_frames", []) or [])
        s = max(0, min(n - 1, int(win._clip_start)))
        e = max(0, min(n - 1, int(win._clip_end)))
        fps = _cc.clip_fps(win)
        span = max(0, e - s + 1)
        name = __import__("pathlib").Path(str(info.get("path", "clip"))).stem
        return {"name": name, "frames": n, "fps": fps, "start": s, "end": e,
                "span": span, "duration": clip_duration(span, fps),
                "start_s": float(info.get("start_s", 0.0) or 0.0),
                "truncated": bool(info.get("truncated", False)),
                "path": str(info.get("path", "") or ""),
                "size": list(info.get("size", [0, 0]) or [0, 0])}
    except Exception:  # noqa: BLE001
        return None


def export(win, quick: bool = False) -> None:
    """Export bundle. Pro dialog by default; `quick` repeats the last one."""
    from pathlib import Path

    from PySide6.QtWidgets import QMessageBox

    from app.export_prefs import ExportPrefs, load_prefs, save_prefs
    from app.exporter import ExportSelection
    from app.ui import export_flow as _ef
    from app.ui.export_dialog import ExportDialog

    clip_info = _clip_info_for_dialog(win)
    if win.src is None and clip_info is None:
        QMessageBox.information(win, "TRAKKART", "Open an image first.")
        return
    try:
        preset = win.current_params()
        prefs = load_prefs(win._prefs_path)
        recent_files = list(getattr(prefs, "recent_files", []) or [])
        if win.src is None:
            # Clip-only export (no still open): fresh dialog, no prefs,
            # no quick path (quick repeats still bundles only).
            prefs_match = False
        else:
            # Stale-name guard: prefs belong to the image they were saved for.
            # New image (or untracked old prefs) -> fresh defaults, never the
            # previous name. Quick with a new image falls through to the dialog
            # on purpose: silent writes must not reuse a stale base.
            prefs_match = ((not getattr(prefs, "src_name", ""))
                           or prefs.src_name == win.src_name)
        if quick and prefs.out_dir and prefs_match:
            selection = prefs.to_selection()
            gopts_prefs = _gif_opts_from_prefs(prefs)
            win._run_export(**_run_kwargs(
                base=prefs.base or win.src_name, out_dir=Path(prefs.out_dir),
                selection=selection, gif_opts=gopts_prefs,
                overwrite="rename",  # never lose a file (old prefs may say otherwise)
                size=int(preset.export_size),
                format=prefs.format, quality=prefs.quality,
                dpi=int(getattr(prefs, "dpi", 300) or 300),
                icc=bool(getattr(prefs, "icc", False)),
            ))
            return
        if prefs.out_dir and prefs_match:
            init_sel = prefs.to_selection()
            init_base, init_out = prefs.base, prefs.out_dir
            init_fmt, init_q = prefs.format, prefs.quality
            init_dpi = int(getattr(prefs, "dpi", 300) or 300)
            init_icc = bool(getattr(prefs, "icc", False))
        else:
            init_sel = ExportSelection(vector=bool(preset.vector_export),
                                       anim=bool(preset.gif_export))
            if win.src is None:
                init_base, init_out = str(clip_info.get("name", "clip")), str(win.out_dir)
            else:
                init_base, init_out = win.src_name, str(win.out_dir)
            init_dpi = 300
            init_icc = False
            init_fmt, init_q = (str(preset.export_format), int(preset.export_quality))
        # CANVAS rules the still: live doc size always wins, prefs.size
        # is stale as soon as the canvas changes (e.g. Spotify 1024 ->
        # Social 1080 kept showing 1024). Prefs keep dest/name/format.
        init_size = int(preset.export_size)
        # Animation spec ALWAYS comes from the live VIDEO section (preset),
        # never from stale prefs: the dialog itself says "Edit it in MOTION".
        # Prefs only persist destination/name/format/quality/DPI + MP4 size
        # (size rides along in the JSON but never drives the dialog).
        init_gopts = _gif_opts_from_preset(preset)
        if prefs.out_dir and prefs_match:
            init_gopts["mp4_size"] = getattr(prefs, "mp4_size", "1080p")
            init_gopts["hw_encode"] = bool(getattr(prefs, "hw_encode", False))
            init_gopts["gpu_export"] = bool(getattr(prefs, "gpu_export", False))
            init_gopts["gif_compress"] = getattr(prefs, "gif_compress", "balanced")
            init_gopts["gif_target_mb"] = getattr(prefs, "gif_target_mb", 10)
            for key in ("mp4", "webp", "apng", "tiff", "social", "sep", "sep_trap", "sp404"):
                init_gopts[key] = bool(getattr(prefs, key, False))
        if getattr(win, "_video_on", False):
            # VIDEO preview is ON: the user is watching motion, so the dialog
            # pre-checks Animation GIF (still uncheckable, ~MB plan visible).
            # Quick export above is untouched on purpose: silent big writes, no.
            from dataclasses import replace

            init_sel = replace(init_sel, anim=True)
        dlg = ExportDialog(
            win.src, preset.meta() if win.src is not None else {},
            **_dialog_kwargs(
                base=init_base, out_dir=init_out, selection=init_sel,
                gopts=init_gopts,
                vector_cells=win._estimate_vector_cells(preset),
                preset=preset, size=init_size, format=init_fmt,
                quality=init_q, dpi=int(init_dpi), icc=bool(init_icc),
                clip_info=clip_info,
                clip_fps=int(clip_info["fps"]) if clip_info else None,
                clip_track=str(getattr(win, "_clip_audio", "") or ""),
                still_enabled=win.src is not None, parent=win,
            ),
        )
        if dlg.exec() != dlg.DialogCode.Accepted:
            dlg.deleteLater()  # no hoard hidden dialogs (they linger in topLevelWidgets)
            win._status("Export cancelled")
            return
        options, out_dir, gopts = dlg.options()
        clip = dlg.clip_options()
        if clip and clip.get("track"):
            win._clip_audio = str(clip["track"])  # session persists
        dlg.deleteLater()
        choice = _ef.resolve_collision(win, out_dir, options,
                                       want_mp4=bool(gopts.get("mp4", False)),
                                       want_webp=bool(gopts.get("webp", False)),
                                       want_apng=bool(gopts.get("apng", False)),
                                       want_tiff=bool(gopts.get("tiff", False)),
                                       want_social=bool(gopts.get("social", False)),
                                       want_sep=bool(gopts.get("sep", False)),
                                       want_sp404=bool(gopts.get("sp404", False)),
                                       want_clip=clip)
        if choice is None:
            win._status("Export cancelled")
            return
        win._run_export(**_run_kwargs(
            base=options.base, out_dir=out_dir, selection=options.selection,
            gif_opts=gopts, overwrite=choice,
            size=options.size, format=options.format, quality=options.quality,
            dpi=int(options.dpi), icc=bool(options.icc), clip=clip,
        ))
        # Clip-only runs never touch still prefs (they belong to an image).
        if win.src is not None:
            try:
                _ctmb = gopts.get("gif_target_mb",
                                  getattr(prefs, "gif_target_mb", 10))
                _ctmb = None if _ctmb is None else int(_ctmb)
            except (TypeError, ValueError):
                _ctmb = 10
            save_prefs(ExportPrefs(
                out_dir=str(out_dir), base=options.base,
                image=options.selection.image,
                thumb_1080p=options.selection.thumb_1080p,
                vector=options.selection.vector, anim=options.selection.anim,
                metadata=options.selection.metadata,
                webp=bool(gopts.get("webp", False)),
                apng=bool(gopts.get("apng", False)),
                tiff=bool(gopts.get("tiff", False)),
                social=bool(gopts.get("social", False)),
                sep=bool(gopts.get("sep", False)),
                sep_trap=bool(gopts.get("sep_trap", False)),
                sp404=bool(gopts.get("sp404", False)),
                mp4=bool(gopts.get("mp4", False)),
                hw_encode=bool(gopts.get("hw_encode", False)),
                gpu_export=bool(gopts.get("gpu_export", False)),
                gif_frames=int(gopts["frames"]), gif_mode=str(gopts["mode"]),
                gif_fps=int(gopts["fps"]), gif_size=int(gopts["size"]),
                gif_pingpong=bool(gopts["pingpong"]),
                gif_compress=str(gopts.get("gif_compress",
                                           getattr(prefs, "gif_compress", "balanced"))),
                gif_target_mb=_ctmb,
                mp4_size=str(gopts.get("mp4_size", "1080p")),
                overwrite="rename",  # per-run choice is not persisted (quick is always safe)
                size=options.size, format=options.format, quality=options.quality,
                dpi=int(options.dpi), icc=bool(options.icc),
                recent_files=recent_files, src_name=win.src_name,
            ), win._prefs_path)
    except Exception as e:  # noqa: BLE001
        QMessageBox.warning(win, "TRAKKART", f"Export error: {e}")


__all__ = ["_clip_info_for_dialog", "export"]
