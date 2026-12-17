"""Still-preview controller: sync render or background worker.

State (`result`, `_preview_worker/_token/_pending`, `_comparing`) and the
`lbl_res` widgets stay on MainWindow; this module holds the behavior.
API on the window (`_show_preview`, `_start_preview_async`,
`_on_preview_done/_error`) is preserved by delegation.
"""

from __future__ import annotations

#: Idle time after the last change before the proxy refines to document size.
#: Long enough that slider drags never pay a doc render, short enough to feel
#: automatic.
REFINE_IDLE_MS = 500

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


def stop_refine(win) -> None:
    """Cancel the pending idle refine and invalidate any running one.

    Bumping the generation means a late document render (old parameters)
    can never overwrite the fresher proxy the user is about to see.
    """
    try:
        win._refine_gen = int(getattr(win, "_refine_gen", 0)) + 1
    except Exception:  # noqa: BLE001
        pass
    try:
        win._refine_timer.stop()
    except Exception:  # noqa: BLE001
        pass


def schedule_refine(win) -> None:
    """Arm the idle refine when a proxy is on screen and `live` allows it.

    Never starts a document render inline: the timer defers it until the
    user stops interacting, so slider drags keep paying only the proxy.
    """
    if not getattr(win, "_preview_is_proxy", False):
        return
    if getattr(win, "_full_preview", False):
        return
    if getattr(win, "src", None) is None:
        return
    from app.viewport import normalize_mode

    if normalize_mode(getattr(win, "viewport_mode", "live")) != "live":
        return
    try:
        win._refine_timer.start(REFINE_IDLE_MS)
    except Exception:  # noqa: BLE001
        pass


def _busy(win) -> bool:
    """True while any other worker/background job owns the canvas."""
    for attr in ("_preview_worker", "_batch_worker", "_video_worker",
                 "_export_worker", "_clip_worker", "_watch_worker"):
        if getattr(win, attr, None) is not None:
            return True
    return False


def start_refine(win) -> None:
    """Idle timeout: render the same still at document size, silently.

    The proxy stays on screen until the document render lands. It runs in
    its own worker slot so a parameter change can paint a fresh proxy
    without waiting for (or cancelling) the refine.
    """
    import time

    if getattr(win, "src", None) is None:
        return
    if not getattr(win, "_preview_is_proxy", False):
        return
    if getattr(win, "_full_preview", False):
        return
    if getattr(win, "_video_on", False):
        return
    from app.viewport import normalize_mode

    if normalize_mode(getattr(win, "viewport_mode", "live")) != "live":
        return
    from app.ui.thread_safe import is_running

    if _busy(win) or is_running(getattr(win, "_refine_worker", None)):
        return
    from app.ui.preview_worker import PreviewWorker

    preset = win.current_params()
    target = document_target(win, preset)
    win._refine_t0 = time.perf_counter()
    win._refine_gen_started = int(getattr(win, "_refine_gen", 0))
    win._refine_worker = PreviewWorker(
        win.src.copy(), win._render_kwargs(), win._preview_token,
        full=True, target=target, max_side=preview_max_side(win),
        silent=True,
    )
    win._refine_worker.finished_ok.connect(win._on_refine_done)
    win._refine_worker.finished_err.connect(win._on_refine_error)
    win._refine_worker.finished.connect(win._on_refine_worker_finished)
    win._refine_worker.start()
    win._status("Refining preview to document size…")


def _refine_stale(win, token: int) -> bool:
    """Token or generation mismatch: a newer request already owns the canvas."""
    if token != win._preview_token:
        return True
    started = getattr(win, "_refine_gen_started", -1)
    if started is None or int(started) < 0:
        return False  # no refine captured a generation (direct call/tests)
    gen = int(getattr(win, "_refine_gen", 0))
    return gen != int(started)


def on_refine_done(win, qimg, pil_img, token: int) -> None:
    """Document render landed: swap it in without touching zoom/pan."""
    import time

    if _refine_stale(win, token):
        return
    if pil_img is None or getattr(win, "src", None) is None:
        return
    win.result = pil_img
    win._preview_is_proxy = False
    show(win, win.src, pil_img)
    t0 = float(getattr(win, "_refine_t0", 0.0) or 0.0)
    ms = (time.perf_counter() - t0) * 1000.0 if t0 else 0.0
    win._status(f"Preview ready · doc · {ms:.0f}ms")


def on_refine_error(win, msg: str, token: int) -> None:
    """Refine failed: keep the (valid) proxy, log it, never offer retry."""
    if _refine_stale(win, token):
        return
    try:
        from app.log import report_error

        report_error("preview refine", RuntimeError(msg))
    except Exception:  # noqa: BLE001
        pass
    win._preview_is_proxy = True
    try:
        win.btn_preview_retry.hide()
    except Exception:  # noqa: BLE001
        pass
    win._status(
        f"Refine failed · keeping the {preview_max_side(win)}px proxy")


def on_refine_worker_finished(win) -> None:
    """Release the refine worker; re-arm if the proxy is still on screen."""
    from app.ui.thread_safe import retire

    w = getattr(win, "_refine_worker", None)
    win._refine_worker = None
    win._refine_gen_started = -1
    retire(w)
    if getattr(win, "_preview_is_proxy", False):
        schedule_refine(win)


def render_still(win) -> None:
    """One still render: proxy, Full viewport, or 100% full/doc preview.

    Sync when cheap, background thread when heavy. The worker gets the same
    adaptive proxy size, so sync and async previews agree. Every render
    bumps the token (a running refine becomes stale) and only a proxy marks
    the canvas as refinable.
    """
    import time

    if getattr(win, "src", None) is None:
        return
    from app.services.render_service import should_render_async
    from app.viewport import is_heavy_preset, normalize_mode

    stop_refine(win)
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
    if win._preview_is_proxy:
        schedule_refine(win)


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
    if getattr(win, "_preview_is_proxy", False):
        schedule_refine(win)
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

    stop_refine(win)
    try:
        win._preview_token = int(getattr(win, "_preview_token", 0)) + 1
        win._preview_pending = False
        window_worker = getattr(win, "_preview_worker", None)
        win._preview_worker = None
        retire(window_worker)
        refine_worker = getattr(win, "_refine_worker", None)
        win._refine_worker = None
        win._refine_gen_started = -1
        retire(refine_worker)
        win._preview_is_proxy = False
    except Exception:  # noqa: BLE001
        pass
