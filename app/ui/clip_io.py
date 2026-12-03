"""Clip open/close/range: import dialog, session load, trim wiring."""

from __future__ import annotations


def open_dialog(win) -> None:
    from PySide6.QtWidgets import QFileDialog

    from app.clip import CLIP_EXTS
    from app.ui import clip_controller as _cc

    filt = "Clips (*%s)" % " *".join(CLIP_EXTS)
    path, _ = QFileDialog.getOpenFileName(win, "Open clip", "", filt)
    if path:
        _cc.open_path(win, path)


def open_path(win, path) -> bool:
    from pathlib import Path

    from PySide6.QtWidgets import QMessageBox

    from app.clip import VideoBackendMissing, import_clip
    from app.ui import clip_controller as _cc

    try:
        start_s = max(0.0, float(win.spn_clip_start_s.value()))
    except Exception:  # noqa: BLE001
        start_s = 0.0
    _cc._busy(win, True, "Importing clip...")
    reset_start = False
    try:
        try:
            frames, info = import_clip(Path(path), start_s=start_s)
        except Exception as e:  # noqa: BLE001
            if start_s > 0 and "beyond clip length" in str(e):
                # Stale start from a longer clip: load from 0 and reset
                # the spinner instead of warning (owner nov-2026).
                frames, info = import_clip(Path(path), start_s=0.0)
                reset_start = True
            else:
                raise
    except VideoBackendMissing as e:
        QMessageBox.warning(win, "TRAKKART", str(e))
        return False
    except Exception as e:  # noqa: BLE001
        QMessageBox.warning(win, "TRAKKART", f"Could not open clip:\n{e}")
        return False
    finally:
        _cc._busy(win, False)
    _cc.stop(win)
    win._clip_frames = frames
    win._clip_info = info
    win._clip_start = 0
    win._clip_end = len(frames) - 1
    win._clip_audio = ""
    # New clip = new pixels: a stale cache keyed by frame index would
    # show the previous clip's frames when the recipe is unchanged.
    try:
        if isinstance(getattr(win, "_clip_dither_cache", None), dict):
            win._clip_dither_cache.clear()
    except Exception:  # noqa: BLE001
        pass
    _cc.build_strip(win)
    _cc.set_motion_source(win, "clip")
    if reset_start:
        try:
            win.spn_clip_start_s.blockSignals(True)
            win.spn_clip_start_s.setValue(0.0)
        finally:
            win.spn_clip_start_s.blockSignals(False)
    _cc.sync_ui(win)
    _cc.scrub(win, 0)
    try:
        trunc = " · truncated to 120f" if info.get("truncated") else ""
        start_tag = f" · from {info.get('start_s', 0.0):.1f}s" if info.get("start_s") else ""
        reset_tag = " · start reset to 0 (was beyond clip length)" if reset_start else ""
        win._status(f"Clip: {Path(path).name} · {len(frames)}f"
                    f" @{info.get('fps', 24)}fps{start_tag}{trunc}{reset_tag} (proxy 720p)")
    except Exception:  # noqa: BLE001
        pass
    return True


def close_clip(win) -> None:
    from app.ui import clip_controller as _cc

    _cc.stop(win)
    _cc.clear_strip(win)
    win._clip_frames = []
    win._clip_info = {}
    win._clip_start = 0
    win._clip_end = -1
    win._clip_audio = ""
    try:
        cache = getattr(win, "_clip_dither_cache", None)
        if isinstance(cache, dict):
            cache.clear()
    except Exception:  # noqa: BLE001
        pass
    _cc.set_motion_source(win, "still")
    _cc.sync_ui(win)
    try:
        win._status("Clip closed (session-only, stills untouched)")
    except Exception:  # noqa: BLE001
        pass


def set_range(win) -> None:
    from app.ui import clip_controller as _cc

    if not _cc.has_clip(win):
        return
    n = len(win._clip_frames)
    try:
        s = max(0, min(n - 1, int(win.spn_clip_start.value())))
        e = max(0, min(n - 1, int(win.spn_clip_end.value())))
    except Exception:  # noqa: BLE001
        return
    if s > e:
        e = s
        try:
            win.spn_clip_end.blockSignals(True)
            win.spn_clip_end.setValue(e)
        finally:
            win.spn_clip_end.blockSignals(False)
    win._clip_start, win._clip_end = s, e
    try:
        win.sld_clip.blockSignals(True)
        win.sld_clip.setRange(s, e)
        win.sld_clip.setValue(max(s, min(e, int(win.sld_clip.value()) or s)))
    finally:
        win.sld_clip.blockSignals(False)
    _cc.scrub(win, int(win.sld_clip.value()))
    _cc.sync_info(win)


__all__ = ["open_dialog", "open_path", "close_clip", "set_range"]
