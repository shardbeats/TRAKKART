"""Still-preview controller: sync render or background worker.

State (`result`, `_preview_worker/_token/_pending`, `_comparing`) and the
`lbl_res` widgets stay on MainWindow; this module holds the behavior.
API on the window (`_show_preview`, `_start_preview_async`,
`_on_preview_done/_error`) is preserved by delegation.
"""

from __future__ import annotations

#: H2: an async proxy renders as draft while the last interaction is this
#: recent (monotonic seconds, stamped by `schedule_refresh`).
DRAFT_WINDOW_MS = 1200


def _interaction_recent(win) -> bool:
    """True when the user interacted within DRAFT_WINDOW_MS (H2 draft gate)."""
    import time

    last = float(getattr(win, "_last_interaction_t", 0.0) or 0.0)
    return last > 0 and (time.monotonic() - last) * 1000.0 < DRAFT_WINDOW_MS


def preview_max_side(win) -> int:
    """Adaptive proxy long side: 640 floor, viewport-sized, 1600 cap.

    A fixed 640px proxy looked soft on a big window. The canvas reports its
    real area; HiDPI multiplies by the device ratio so Fit stays crisp.
    """
    from app.services.render_service import PREVIEW_LONG_SIDE

    try:
        canvas = win.lbl_res
        dpr = float(canvas.devicePixelRatioF())
        side = int(max(canvas.width(), canvas.height()) * max(1.0, dpr))
    except Exception:  # noqa: BLE001
        side = PREVIEW_LONG_SIDE
    return max(PREVIEW_LONG_SIDE, min(1600, side))


def _full_dims(preset, src) -> tuple[int, int]:
    """Full dims without rendering: delegates to the pipeline (`full_render_dims`).

    Same math and roundings as `to_canvas`, including the
    document cap in contain (it used to overestimate the natural canvas).
    """
    from app.services.render_service import full_render_dims

    w, h = src.size
    return full_render_dims(
        w, h, ratio=preset.ratio,
        crop_mode=str(getattr(preset, "crop_mode", "cover") or "cover"),
        focus_x=float(preset.focus_x), focus_y=float(preset.focus_y),
        crop_zoom=float(preset.crop_zoom),
        canvas_w=int(getattr(preset, "canvas_w", 0) or 0),
        canvas_h=int(getattr(preset, "canvas_h", 0) or 0))


def document_target(win, preset) -> tuple[int, int] | None:
    """Doc WxH when the full render has at least that detail; else None.

    None still means a full render (1:1 of the source) — never the proxy.
    """
    try:
        from app.canvas import doc_dimensions

        dw, dh = doc_dimensions(
            preset.ratio, int(getattr(preset, "export_size", 3000) or 3000),
            int(getattr(preset, "canvas_w", 0) or 0),
            int(getattr(preset, "canvas_h", 0) or 0))
        fw, fh = _full_dims(preset, win.src)
    except Exception:  # noqa: BLE001
        return None
    if fw >= dw and fh >= dh:
        return (int(dw), int(dh))
    return None


def render_still(win) -> None:
    """One still render: visible-size proxy, or explicit Full/100% doc.

    Sync when cheap, background thread when heavy. The worker gets the same
    adaptive proxy size, so sync and async previews agree. Live/Still never
    auto-refine to document size; Full and 100% keep their full render.
    """
    import time

    if getattr(win, "src", None) is None:
        return
    from app.services.render_service import should_render_async
    from app.viewport import is_heavy_preset, normalize_mode

    preset = win.current_params()
    full_preview = bool(getattr(win, "_full_preview", False))
    full = normalize_mode(getattr(win, "viewport_mode", "live")) == "full"
    side = preview_max_side(win)
    win._last_preview_side = side
    large = max(win.src.size) > side
    heavy = should_render_async(win.src) or (large and is_heavy_preset(preset))
    target = document_target(win, preset) if full_preview else None
    win._preview_is_proxy = not (full_preview or full)
    if heavy:
        draft = (_interaction_recent(win)
                 and not (full_preview or full))
        start_async(win, full=full_preview, target=target, max_side=side,
                    draft=draft)
        return
    t0 = time.perf_counter()
    from app import gpu as _gpu

    if full_preview:
        win.result, backend = _gpu.render_full_or_cpu(win.src, preset)
        from app.services.render_service import fit_preview_target

        win.result = fit_preview_target(win.result, target)
        label = f"100% · {'doc' if target else 'full'} · {backend}"
    elif full:
        win.result, backend = _gpu.render_full_or_cpu(win.src, preset)
        label = f"full-res · {backend}"
    else:
        win.result, backend = _gpu.render_proxy_or_cpu(win.src, preset,
                                                       max_side=side)
        label = f"{side}px · {backend}"
    ms = (time.perf_counter() - t0) * 1000.0
    show(win, win.src, win.result)
    win._status(f"Preview ready · {label} · {ms:.0f}ms")


def _restore_cursor(win) -> None:
    try:
        win.unsetCursor()
    except Exception:  # noqa: BLE001
        pass


def show(win, orig, res) -> None:
    """Still result display (single router: hold-compare, wipe, safe guides)."""
    from app.ui import compare_controller as _cc

    _cc.redisplay(win)
    try:
        if getattr(win, "btn_empty_open", None) is not None:
            win.btn_empty_open.setVisible(getattr(win, "src", None) is None)
        if getattr(win, "btn_preview_retry", None) is not None:
            win.btn_preview_retry.hide()
        win.lbl_res.setAccessibleDescription("Preview ready")
    except Exception:  # noqa: BLE001
        pass


def start_async(win, *, full: bool = False,
                target: tuple[int, int] | None = None,
                max_side: int | None = None, draft: bool = False) -> None:
    from app.ui.preview_worker import PreviewWorker
    from app.ui.thread_safe import is_running

    # Real guard: if a worker is alive, queue. If one is already queued,
    # don't spawn another. Don't rely on isRunning() alone: it isn't
    # visible right after start() and that opens a race window.
    if is_running(win._preview_worker):
        win._preview_pending = True
        win._status("Rendering heavy preview in the background...")
        return
    if win._preview_pending:
        return
    win._preview_token += 1
    win._preview_worker = PreviewWorker(
        win.src.copy(), win._render_kwargs(), win._preview_token,
        full=full, target=target, draft=bool(draft),
        max_side=int(max_side or preview_max_side(win)),
    )
    win._preview_worker.finished_ok.connect(win._on_preview_done)
    win._preview_worker.finished_err.connect(win._on_preview_error)
    win._preview_worker.finished.connect(win._on_preview_worker_finished)
    win._status("Rendering full preview in the background..." if full
                else "Rendering heavy preview in the background...")
    try:
        from PySide6.QtCore import Qt

        win.setCursor(Qt.WaitCursor)
    except Exception:  # noqa: BLE001
        pass
    win._preview_worker.start()
    try:
        win.lbl_res.setAccessibleDescription("Rendering preview…")
    except Exception:  # noqa: BLE001
        pass


def on_done(win, qimg, pil_img, token: int) -> None:
    from app.ui.thread_safe import is_running, retire

    if token != win._preview_token:
        return  # stale: another render is already on its way
    if getattr(win, "src", None) is None:
        win.result = None
        w = win._preview_worker
        win._preview_worker = None
        win._preview_pending = False
        retire(w)  # never drop a live QThread (hard crash)
        try:
            _restore_cursor(win)
        except Exception:  # noqa: BLE001
            pass
        return
    win.result = pil_img
    from app.ui import compare_controller as _cc

    _cc.redisplay(win)
    win._status("Preview ready")
    try:
        if getattr(win, "btn_empty_open", None) is not None:
            win.btn_empty_open.setVisible(False)
        if getattr(win, "btn_preview_retry", None) is not None:
            win.btn_preview_retry.hide()
    except Exception:  # noqa: BLE001
        pass
    w = win._preview_worker
    win._preview_worker = None
    if w is not None:
        alive = is_running(w)
        retire(w)
        if alive:
            # Still truly alive (or fake-busy in tests): re-queue. The
            # worker's own `finished` drains it (no wait() in the GUI
            # slot: blocking up to 5s would freeze the UI).
            win._preview_pending = True
            return
    if win._preview_pending:
        win._preview_pending = False
        render_still(win)
        return
    _restore_cursor(win)


def on_error(win, msg: str, token: int) -> None:
    from app.ui.thread_safe import is_running, retire

    if token != win._preview_token:
        return
    w = win._preview_worker
    win._preview_worker = None
    if w is not None:
        alive = is_running(w)
        retire(w)
        if alive:
            # Worker still alive (or fake-busy in tests): re-queue; the
            # `finished` hook drains it. Slot untouched. No wait() here.
            win._preview_pending = True
            return
    if win._preview_pending:
        win._preview_pending = False
        render_still(win)
        return
    _restore_cursor(win)
    win._report_error("Preview error", msg)
    try:
        if getattr(win, "btn_preview_retry", None) is not None:
            win.btn_preview_retry.show()
            win.btn_preview_retry.setFocus()
    except Exception:  # noqa: BLE001
        pass


def drain_pending(win) -> None:
    """After a worker finishes, honor the render that was queued behind it."""
    from app.ui.thread_safe import is_running

    if not getattr(win, "_preview_pending", False):
        return
    if is_running(getattr(win, "_preview_worker", None)):
        return
    win._preview_pending = False
    if getattr(win, "src", None) is None:
        return
    try:
        render_still(win)
    except Exception:  # noqa: BLE001
        pass


def cancel(win) -> None:
    """Drop an in-flight preview for a project wipe/settings reset.

    Bumps the token (late results are discarded) and retires the worker
    safely: `new_project` used to null the reference on a running
    thread, which aborts the process.
    """
    from app.ui.thread_safe import retire

    try:
        win._preview_token = int(getattr(win, "_preview_token", 0)) + 1
        win._preview_pending = False
        window_worker = getattr(win, "_preview_worker", None)
        win._preview_worker = None
        retire(window_worker)
        win._preview_is_proxy = False
    except Exception:  # noqa: BLE001
        pass
