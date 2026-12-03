"""Clip playback: scrub/show, async dither worker, transport, busy cursor."""

from __future__ import annotations


def scrub(win, idx: int) -> None:
    from app.ui import clip_controller as _cc

    if not _cc.has_clip(win):
        return
    n = len(win._clip_frames)
    try:
        s = max(0, min(n - 1, int(win.spn_clip_start.value())))
        e = max(0, min(n - 1, int(win.spn_clip_end.value())))
    except Exception:  # noqa: BLE001
        s, e = 0, n - 1
    i = max(s, min(e, int(idx)))
    _cc.show_frame(win, i)


def show_frame(win, idx: int) -> None:
    """Scrub target: slider + title follow now, dithered pixels async.

    The dithered canvas no longer blocks on ED recipes: a cache hit
    paints sync, otherwise `request_clip_frame` renders in thread and
    the canvas lands on arrival (latest token wins, playback coalesces).
    """
    from app.ui import clip_controller as _cc

    frames = getattr(win, "_clip_frames", []) or []
    if not frames:
        return
    i = max(0, min(len(frames) - 1, int(idx)))
    n = len(frames)
    try:
        if int(win.sld_clip.value()) != i:
            win.sld_clip.blockSignals(True)
            win.sld_clip.setValue(i)
            win.sld_clip.blockSignals(False)
    except Exception:  # noqa: BLE001
        pass
    try:
        src = frames[i]
        win.lbl_res_title.setText(
            f"MOTION · {src.width}×{src.height} · f{i + 1}/{n} (clip)")
        win.lbl_clip_pos.setText(f"{i + 1}/{n}")
    except Exception:  # noqa: BLE001
        pass
    _cc.highlight_strip(win, i)
    _cc.request_clip_frame(win, i)


def _paint_clip_frame(win, image, idx: int) -> None:
    """Blit a dithered frame (GUI thread only)."""
    try:
        from app.ui.preview_canvas import PREVIEW_MAX_SIDE
        from app.ui.qt_image import pil_to_pixmap

        win.lbl_res.set_wipe_mode(False)
        win.lbl_res.setPixmap(pil_to_pixmap(image, max_side=PREVIEW_MAX_SIDE))
        n = len(getattr(win, "_clip_frames", []) or [])
        win.lbl_res_title.setText(
            f"MOTION · {image.width}×{image.height} · f{idx + 1}/{max(1, n)} (clip)")
    except Exception:  # noqa: BLE001
        pass


def _worker_running(win) -> bool:
    try:
        w = getattr(win, "_clip_worker", None)
        return bool(w is not None and callable(getattr(w, "isRunning", None)) and w.isRunning())
    except Exception:  # noqa: BLE001
        return False


def request_clip_frame(win, idx: int) -> str:
    """Paint frame `idx`: cache hit sync, else one in-flight render.

    Returns "hit" | "launched" | "coalesced" | "empty". Rapid scrubbing
    only moves `win._clip_pending`; the done slot drains it, so the GUI
    thread never queues renders and an ED recipe degrades to
    slow-motion instead of a freeze.
    """
    from app.ui import clip_controller as _cc

    frames = list(getattr(win, "_clip_frames", []) or [])
    if not frames:
        return "empty"
    i = max(0, min(len(frames) - 1, int(idx)))
    try:
        key = _cc._recipe_key(win)
    except Exception:  # noqa: BLE001
        key = None
    try:
        cache = getattr(win, "_clip_dither_cache", None)
        if not isinstance(cache, dict):
            cache = {}
            win._clip_dither_cache = cache
        hit = cache.get(i)
        if hit is not None and hit[0] == key:
            _cc._paint_clip_frame(win, hit[1], i)
            return "hit"
    except Exception:  # noqa: BLE001
        pass
    win._clip_pending = i
    if _cc._worker_running(win):
        return "coalesced"
    return _cc._launch_clip_frame(win, i, key)


def _launch_clip_frame(win, idx: int, key) -> str:
    """Start the worker for `idx` (GUI thread; snapshot inputs first)."""
    from app.ui import clip_controller as _cc
    from app.ui.preview_worker import ClipFrameWorker
    from app.ui import thread_safe as _ts

    frames = list(getattr(win, "_clip_frames", []) or [])
    if not frames:
        return "empty"
    i = max(0, min(len(frames) - 1, int(idx)))
    try:
        preset = win.current_params()
    except Exception:  # noqa: BLE001
        return "empty"
    try:
        env = dict(getattr(win, "_envelopes", {}) or {})
    except Exception:  # noqa: BLE001
        env = {}
    try:
        src = frames[i].copy()
    except Exception:  # noqa: BLE001
        return "empty"
    _ts.retire(getattr(win, "_clip_worker", None))
    win._clip_token = int(getattr(win, "_clip_token", 0) or 0) + 1
    worker = ClipFrameWorker(src, preset, i, len(frames), key,
                             win._clip_token, envelopes=env, parent=win)
    win._clip_worker = worker
    try:
        worker.finished_ok.connect(
            lambda image, j, k, t: _cc._on_clip_frame_done(win, image, j, k, t))
        worker.finished_err.connect(
            lambda msg, j, t: _cc._on_clip_frame_error(win, msg, j, t))
    except Exception:  # noqa: BLE001
        pass
    try:
        worker.start()
    except Exception:  # noqa: BLE001
        return "empty"
    return "launched"


def _wanted_index(win) -> int | None:
    try:
        return int(win.sld_clip.value())
    except Exception:  # noqa: BLE001
        return None


def _on_clip_frame_done(win, image, idx: int, key, token: int) -> None:
    """Worker arrival (GUI thread): cache always, paint when current."""
    from app.ui import clip_controller as _cc

    try:
        if int(token) != int(getattr(win, "_clip_token", 0) or 0):
            return  # superseded: never paint stale pixels
    except Exception:  # noqa: BLE001
        return
    try:
        cache = getattr(win, "_clip_dither_cache", None)
        if not isinstance(cache, dict):
            cache = {}
            win._clip_dither_cache = cache
        cache[int(idx)] = (key, image)
        if len(cache) > max(8, len(getattr(win, "_clip_frames", []) or []) + 1):
            cache.pop(next(iter(cache)))
    except Exception:  # noqa: BLE001
        pass
    try:
        if _cc._wanted_index(win) == int(idx):
            _cc._paint_clip_frame(win, image, int(idx))
    except Exception:  # noqa: BLE001
        pass
    try:
        nxt = getattr(win, "_clip_pending", None)
        win._clip_pending = None
        if nxt is not None and int(nxt) != int(idx) and _cc.has_clip(win):
            _cc.request_clip_frame(win, int(nxt))
    except Exception:  # noqa: BLE001
        pass


def _on_clip_frame_error(win, msg: str, idx: int, token: int) -> None:
    """Worker failure (GUI thread): report once, drain pending."""
    from app.ui import clip_controller as _cc

    try:
        if int(token) != int(getattr(win, "_clip_token", 0) or 0):
            return
    except Exception:  # noqa: BLE001
        return
    try:
        win._status(f"Clip preview error: {msg}")
    except Exception:  # noqa: BLE001
        pass
    try:
        nxt = getattr(win, "_clip_pending", None)
        win._clip_pending = None
        if nxt is not None and _cc.has_clip(win):
            _cc.request_clip_frame(win, int(nxt))
    except Exception:  # noqa: BLE001
        pass


def playpause(win) -> None:
    """Toggle trim-range playback (dithered, no audio in-app)."""
    from app.ui import clip_controller as _cc

    if not _cc.has_clip(win):
        return
    try:
        from app.ui import video_controller as _vc

        _vc.pause(win)
    except Exception:  # noqa: BLE001
        pass
    _cc.set_motion_source(win, "clip")
    playing = not bool(getattr(win, "_clip_playing", False))
    win._clip_playing = playing
    try:
        win.btn_clip_play.setText("Pause" if playing else "Play")
    except Exception:  # noqa: BLE001
        pass
    timer = getattr(win, "_clip_timer", None)
    if playing and timer is not None:
        try:
            timer.setInterval(max(33, 1000 // max(1, _cc.clip_fps(win))))
            if not timer.isActive():
                timer.start()
        except Exception:  # noqa: BLE001
            pass
    elif timer is not None:
        try:
            timer.stop()
        except Exception:  # noqa: BLE001
            pass


def next_frame(win) -> None:
    """Timer tick: advance within the trim range, loop at the end."""
    from app.ui import clip_controller as _cc

    if not bool(getattr(win, "_clip_playing", False)):
        return
    if not _cc.has_clip(win):
        _cc.stop(win)
        return
    n = len(win._clip_frames)
    try:
        s = max(0, min(n - 1, int(win._clip_start)))
        e = max(0, min(n - 1, int(win._clip_end)))
    except Exception:  # noqa: BLE001
        s, e = 0, n - 1
    try:
        cur = int(win.sld_clip.value())
    except Exception:  # noqa: BLE001
        cur = s
    nxt = cur + 1 if cur < e else s
    _cc.scrub(win, nxt)


def stop(win) -> None:
    win._clip_playing = False
    try:
        # A late arrival must never paint over the stopped state.
        win._clip_token = int(getattr(win, "_clip_token", 0) or 0) + 1
        win._clip_pending = None
    except Exception:  # noqa: BLE001
        pass
    try:
        from app.ui import thread_safe as _ts

        _ts.retire(getattr(win, "_clip_worker", None))
        win._clip_worker = None
    except Exception:  # noqa: BLE001
        pass
    try:
        timer = getattr(win, "_clip_timer", None)
        if timer is not None:
            timer.stop()
    except Exception:  # noqa: BLE001
        pass
    try:
        win.btn_clip_play.setText("Play")
    except Exception:  # noqa: BLE001
        pass


def _busy(win, on: bool, msg: str = "") -> None:
    """Cursor + status for the synchronous import/export (no worker yet)."""
    from PySide6.QtWidgets import QApplication

    try:
        if on:
            from PySide6.QtCore import Qt

            win.setCursor(Qt.WaitCursor)
            if msg:
                win._status(msg)
        else:
            win.unsetCursor()
        QApplication.processEvents()
    except Exception:  # noqa: BLE001
        pass


__all__ = ["scrub", "show_frame", "_paint_clip_frame", "_worker_running",
           "request_clip_frame", "_launch_clip_frame", "_wanted_index",
           "_on_clip_frame_done", "_on_clip_frame_error", "playpause",
           "next_frame", "stop", "_busy"]
