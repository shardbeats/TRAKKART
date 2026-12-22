"""Preview/refresh/viewport orchestration for MainWindow (win-first functions).

Owns the last inline preview bodies that R2 left in MainWindow:
viewport-aware scheduling, adaptive resize guard, viewport mode switch,
and the still/clip/video refresh dispatch. Pure orchestration over
preview_controller / clip_controller / video_controller; no widgets built here.
"""

from __future__ import annotations


def schedule_refresh(win) -> None:
    """Viewport-aware re-render: full = now, live = debounced, still = F5 only."""
    from app.viewport import normalize_mode, resolve_interval

    from app.ui.preview_controller import stop_refine

    stop_refine(win)  # any interaction invalidates the idle document refine
    mode = normalize_mode(getattr(win, "viewport_mode", "live"))
    if mode == "still":
        try:
            win._preview_timer.stop()  # cancel any pending auto-refresh
        except Exception:  # noqa: BLE001
            pass
        win._status("Still mode: press Refresh (F5) to update")
        return
    if mode == "full":
        win.refresh()
        return
    try:
        fast = bool(win.sender().property("fast"))
    except Exception:  # noqa: BLE001
        fast = False
    interval = int(resolve_interval("live", fast=fast) or 350)
    try:
        import os

        if os.environ.get("TRAKKART_REDUCED_MOTION") == "1":
            interval = max(interval, 700)
    except Exception:  # noqa: BLE001
        pass
    try:
        import time

        win._last_interaction_t = time.monotonic()  # H2 draft window
    except Exception:  # noqa: BLE001
        pass
    # Restart on every change (H4): start() re-arms a running single-shot
    # timer, so a drag renders once when the gesture settles — not halfway
    # through, under the first change's deadline/interval.
    win._preview_timer.setInterval(interval)
    win._preview_timer.start()


def on_preview_resized(win) -> None:
    """Canvas grew/shrank: re-render only when the adaptive side changes."""
    if win.src is None or getattr(win, "_full_preview", False):
        return
    if (getattr(win, "_export_worker", None) is not None
            or getattr(win, "_batch_worker", None) is not None):
        return  # never steal the status while a background job runs
    last = getattr(win, "_last_preview_side", None)
    if last is None:
        return  # first render has not happened yet
    from app.ui.preview_controller import preview_max_side

    if preview_max_side(win) == last:
        return
    from app.viewport import normalize_mode

    if normalize_mode(getattr(win, "viewport_mode", "live")) == "full":
        return
    schedule_refresh(win)


def set_viewport_mode(win, mode: str) -> None:
    """Switch the viewport mode, refresh action states/labels, re-render."""
    from app.viewport import mode_label, normalize_mode

    from app.ui.preview_controller import stop_refine

    stop_refine(win)
    win._full_preview = False
    win.viewport_mode = normalize_mode(mode)
    for m in ("full", "live", "still"):
        try:
            getattr(win, f"_act_viewport_{m}").setChecked(m == win.viewport_mode)
        except Exception:  # noqa: BLE001
            pass
    try:
        win.lbl_viewport.setText(f"Viewport: {mode_label(win.viewport_mode)}")
    except Exception:  # noqa: BLE001
        pass
    win._status(f"Viewport: {mode_label(win.viewport_mode)}")
    if win.viewport_mode in ("full", "live"):
        win.refresh()


def refresh(win) -> None:
    """Re-render the current source (clip frame, async video, or still)."""
    from app.ui.preview_controller import stop_refine

    stop_refine(win)  # an explicit refresh supersedes the idle refine
    try:
        win._note_recipe()
    except Exception:  # noqa: BLE001
        pass
    try:
        from app.ui import clip_controller as _cc

        _cc.note_preset_changed(win)
    except Exception:  # noqa: BLE001
        pass
    if win.src is None:
        return
    try:
        win._sync_docdims()
    except Exception:  # noqa: BLE001
        pass
    # Single writer: footage owns the canvas while selected, even
    # with procedural mode on (XOR enforced by the Source radios).
    try:
        from app.ui import clip_controller as _cc2

        if _cc2.motion_source(win) == "clip" and _cc2.has_clip(win):
            try:
                _cc2.show_frame(win, int(win.sld_clip.value()))
            except Exception:  # noqa: BLE001
                _cc2.show_frame(win, 0)
            return
    except Exception:  # noqa: BLE001
        pass
    if win._video_on:
        win._start_video_async()
        return
    try:
        from app.ui import preview_controller as _pc

        _pc.render_still(win)
    except Exception as e:  # noqa: BLE001
        from app.log import friendly_message, report_error

        try:
            rid = report_error("still preview",
                               e, {"mode": "still"})
            win._status(f"Error [{rid}]: {friendly_message(e)}")
        except Exception:  # noqa: BLE001
            win._status(f"Error: {e}")
