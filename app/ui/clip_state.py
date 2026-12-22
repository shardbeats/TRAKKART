"""Clip state/query: session presence, fps, motion source, trim span."""

from __future__ import annotations


def _session(win):
    return getattr(win, "_clip_session", None)


def has_clip(win) -> bool:
    sess = _session(win)
    if sess is not None:
        return int(getattr(sess, "total_frames", 0) or 0) > 0
    return bool(getattr(win, "_clip_frames", []))


def session_total(win) -> int:
    """Absolute frame total: disk-session length, else legacy RAM count."""
    sess = _session(win)
    if sess is not None:
        return max(0, int(getattr(sess, "total_frames", 0) or 0))
    return len(getattr(win, "_clip_frames", []) or [])


def trim_range(win) -> tuple[int, int, int]:
    """Absolute (start, end_inclusive, count) trim; (0, -1, 0) if empty."""
    total = session_total(win)
    if total < 1:
        return (0, -1, 0)
    try:
        s = int(getattr(win, "spn_clip_start", None).value())
    except Exception:  # noqa: BLE001
        s = int(getattr(win, "_clip_start", 0) or 0)
    try:
        e = int(getattr(win, "spn_clip_end", None).value())
    except Exception:  # noqa: BLE001
        e = int(getattr(win, "_clip_end", -1) or -1)
    s = max(0, min(total - 1, s))
    e = max(0, min(total - 1, e))
    if s > e:
        e = s
    return (s, e, e - s + 1)


def clip_fps(win) -> int:
    """Playback/export fps: session clip rate, clamped 2–60."""
    sess = _session(win)
    if sess is not None:
        try:
            from app.clip import _clamp_fps

            return _clamp_fps(getattr(sess, "fps", 24))
        except Exception:  # noqa: BLE001
            return 24
    try:
        from app.clip import _clamp_fps

        return _clamp_fps(dict(getattr(win, "_clip_info", {}) or {}).get("fps", 24))
    except Exception:  # noqa: BLE001
        return 24


def _export_fps(win, fps: int | None = None) -> int:
    """Clip fps for export/playback: explicit value wins, then session rate."""
    from app.ui import clip_controller as _cc

    if fps is not None:
        try:
            return max(2, min(60, int(fps)))
        except (TypeError, ValueError):
            pass
    try:
        return max(2, min(60, int(win.spn_clip_fps.value())))
    except Exception:  # noqa: BLE001
        pass
    return _cc.clip_fps(win)


def motion_source(win) -> str:
    """Selected Motion source: "clip" only when its radio is checked."""
    try:
        if bool(win.rb_motion_clip.isChecked()):
            return "clip"
    except Exception:  # noqa: BLE001
        pass
    return "still"


def set_motion_source(win, which: str) -> None:
    """Show one Motion source; the other stops writing the canvas.

    Opening a clip selects footage; enabling procedural motion selects
    the still. Timers of the deselected side stop, so the canvas has a
    single writer again.
    """
    from app.ui import clip_controller as _cc

    which = "clip" if str(which) == "clip" else "still"
    for attr, on in (("rb_motion_still", which == "still"),
                     ("rb_motion_clip", which == "clip")):
        try:
            w = getattr(win, attr)
            w.blockSignals(True)
            w.setChecked(on)
            w.blockSignals(False)
        except Exception:  # noqa: BLE001
            pass
    for attr, on in (("_motion_still_box", which == "still"),
                     ("_motion_clip_box", which == "clip")):
        try:
            getattr(win, attr).setVisible(on)
        except Exception:  # noqa: BLE001
            pass
    if which == "clip":
        try:
            from app.ui import video_controller as _vc

            _vc.pause(win)
        except Exception:  # noqa: BLE001
            pass
        if _cc.has_clip(win):
            try:
                _cc.scrub(win, int(win.sld_clip.value()))
            except Exception:  # noqa: BLE001
                _cc.scrub(win, 0)
    else:
        _cc.stop(win)
        try:
            win.refresh()
        except Exception:  # noqa: BLE001
            pass
    try:
        from app.ui import mod_controller as _mc

        _mc.sync_live_hint(win)
    except Exception:  # noqa: BLE001
        pass
    sync_clip_bar(win)


def sync_clip_bar(win) -> None:
    """Canvas clip transport visibility: clip source + clip loaded.

    Mirror of the still bar (`_video_bar_widget`): exactly one canvas
    transport at a time. Showing the clip bar hides the still bar;
    returning to the still restores it iff motion preview is on.
    """
    bar = getattr(win, "_clip_bar_widget", None)
    if bar is None:
        return
    try:
        from app.ui import clip_controller as _cc

        on = motion_source(win) == "clip" and _cc.has_clip(win)
    except Exception:  # noqa: BLE001
        on = False
    try:
        bar.setVisible(on)
    except Exception:  # noqa: BLE001
        return
    try:
        still_bar = getattr(win, "_video_bar_widget", None)
        if still_bar is not None:
            if on:
                still_bar.setVisible(False)
            elif bool(getattr(win, "_video_on", False)):
                still_bar.setVisible(True)
    except Exception:  # noqa: BLE001
        pass


def trimmed(win) -> list:
    sess = _session(win)
    if sess is not None:
        # Absolute space: materialize the trim from the disk proxy.
        # (P4 routes session export streaming; this stays correct.)
        try:
            from app.clip_session import iter_session_frames

            s, e, count = trim_range(win)
            if count < 1:
                return []
            return list(iter_session_frames(sess, s, e))
        except Exception:  # noqa: BLE001
            return []
    frames = list(getattr(win, "_clip_frames", []) or [])
    if not frames:
        return []
    try:
        s = int(getattr(win, "spn_clip_start", None).value())
    except Exception:  # noqa: BLE001
        s = 0
    try:
        e = int(getattr(win, "spn_clip_end", None).value())
    except Exception:  # noqa: BLE001
        e = len(frames) - 1
    s = max(0, min(len(frames) - 1, s))
    e = max(0, min(len(frames) - 1, e))
    if s > e:
        return []
    return frames[s:e + 1]


__all__ = ["has_clip", "clip_fps", "_export_fps", "motion_source",
           "set_motion_source", "sync_clip_bar", "trimmed", "_session",
           "session_total", "trim_range"]
