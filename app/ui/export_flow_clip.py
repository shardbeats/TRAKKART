"""Export flow clip pass: clip files for the Export window.

Group module of the export_flow split (Task H): sync, first-free
names, never overwrite. Stills execution lives in export_flow_stills.
"""

from __future__ import annotations


def _run_clip_exports(win, base: str, out_dir, clip: dict | None,
                      preset, notify: list | None = None) -> list[str]:
    """Clip files for the Export window (sync, first-free names, never overwrite).

    `notify` collects the GIF compression step notes (throwaway when None).
    """
    from pathlib import Path

    from PySide6.QtWidgets import QMessageBox

    from app.ui import clip_controller as _cc
    from app.ui.clip_controller import _busy, _free_path, clip_names

    if not clip or not _cc.has_clip(win):
        return []
    sess = _cc._session(win)
    span = None
    start, count = 0, 0
    if sess is not None:
        start, _e, count = _cc.trim_range(win)
        if count < 1:
            return []
        span_len = count
    else:
        span = _cc.trimmed(win)
        if not span:
            return []
        span_len = len(span)
    try:
        fps = _cc._export_fps(win, clip.get("fps"))
    except Exception:  # noqa: BLE001
        fps = 24
    track = str(clip.get("track", "") or "").strip()
    try:
        res = str(clip.get("res", "proxy") or "proxy").lower()
        res = "source" if res == "source" else "proxy"
    except Exception:  # noqa: BLE001
        res = "proxy"
    try:
        quality = max(0, min(10, int(clip.get("quality", 8))))
    except (TypeError, ValueError):
        quality = 8
    gif_compress = str(clip.get("gif_compress", "balanced"))
    try:
        gif_target_mb = clip.get("gif_target_mb", 10)
        gif_target_mb = None if gif_target_mb is None else int(gif_target_mb)
    except (TypeError, ValueError):
        gif_target_mb = 10
    names: list[str] = []
    full_mp4 = bool(clip.get("mp4") and clip.get("full"))
    short_span = span_len
    try:
        label = f"{short_span}f @{fps}fps" + (" + full-length MP4" if full_mp4 else "")
    except Exception:  # noqa: BLE001
        label = ""
    _busy(win, True, f"Exporting clip... {label}")
    notes = notify if isinstance(notify, list) else []
    try:
        for kind in ("gif", "zip", "mp4"):
            if not clip.get(kind):
                continue
            out = _free_path(Path(out_dir) / clip_names(base)[kind])
            if kind == "mp4" and full_mp4:
                try:
                    _cc.render_clip_export_long(win, preset, fps, out, track,
                                                res, quality)
                except Exception as e:  # noqa: BLE001
                    QMessageBox.warning(win, "TRAKKART", f"Clip export error ({kind}): {e}")
                    continue
                names.append(out.name)
                continue
            try:
                if sess is not None:
                    _cc.render_clip_export_session(
                        win, kind, preset, start, count, fps, out, track,
                        res, quality, gif_compress, gif_target_mb,
                        notify=notes)
                else:
                    _cc.render_clip_export(win, kind, preset, span, fps, out,
                                           track, res, quality, gif_compress,
                                           gif_target_mb, notify=notes)
            except Exception as e:  # noqa: BLE001
                QMessageBox.warning(win, "TRAKKART", f"Clip export error ({kind}): {e}")
                continue
            names.append(out.name)
    finally:
        _busy(win, False)
    if names:
        try:
            win._status(f"Clip exported: {', '.join(names)} ({span_len}f @{fps}fps)")
        except Exception:  # noqa: BLE001
            pass
    return names


__all__ = ["_run_clip_exports"]
