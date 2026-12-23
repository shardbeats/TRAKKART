"""Video-mode controller: animated full-canvas preview + playback.

State (`_video_on/_playing/_frames/_idx/_worker/_token`) and the widgets
stay on MainWindow; this module holds the behavior. The window keeps the
same `window._on_video_*` / `window._show_video_frame` API by delegation.

Perf note: changing FPS only retimes the player (no re-render). A full
re-render at canvas size costs seconds, so `fps_changed` must never
schedule one.
"""

from __future__ import annotations


# Preview-only resolution (video-proxy style): long side per tier.
# Export ALWAYS renders the full document, whatever the preview uses.
PROXY_SIDES = {"Draft 360p": 360, "Draft 720p": 720, "HD 1080p": 1080}


# Draft-first preview: paint <=4f @320px instantly, refine behind it.
# Export ALWAYS renders the full document, whatever the preview uses.
DRAFT_FRAMES = 4
DRAFT_SIDE = 320
REFINE_IDLE_MS = 500


def _request_cancel_worker(worker) -> None:
    if worker is None:
        return
    try:
        fn = getattr(worker, "request_cancel", None) or getattr(
            worker, "requestInterruption", None)
        if callable(fn):
            fn()
    except Exception:  # noqa: BLE001
        pass


def _stop_refine_timer(win) -> None:
    try:
        timer = getattr(win, "_video_refine_timer", None)
        if timer is not None:
            timer.stop()
    except Exception:  # noqa: BLE001
        pass


def _needs_draft(s) -> bool:
    """Two stages when the spec exceeds the draft tier on either axis."""
    try:
        return (int(s["frames"]) > DRAFT_FRAMES
                or int(s["size"]) > DRAFT_SIDE)
    except Exception:  # noqa: BLE001
        return False


def proxy_size(win) -> int:
    """Long side for preview (0 = full doc). Never affects export."""
    try:
        return int(PROXY_SIDES.get(str(win.cmb_video_proxy.currentText()), 0) or 0)
    except Exception:  # noqa: BLE001
        return 0


def preview_size(win) -> int:
    side = proxy_size(win)
    if side > 0:
        return side
    return int(win._gif_anim_size())


def spec(win) -> dict:
    try:
        from app.envelopes import envelopes_signature
        env_sig = envelopes_signature(getattr(win, "_envelopes", {}) or {})
    except Exception:  # noqa: BLE001
        env_sig = "off"
    try:
        from app.modulation import mod_signature
        preset = win.current_params()
        mod_sig = mod_signature(getattr(preset, "mod", None))
    except Exception:  # noqa: BLE001
        mod_sig = "off"
    return {"size": preview_size(win), "mode": win._gif_anim_mode(),
            "frames": win._gif_anim_frames(), "fps": win._gif_anim_fps(),
            "pingpong": win._gif_anim_pingpong(), "envelopes": env_sig,
            "mod": mod_sig}


def proxy_changed(win) -> None:
    """Switching proxy re-renders (cheap in Draft/HD)."""
    win._schedule_refresh()


def _morph_imgs(win) -> list | None:
    """Chain entries (with per-image crop) for morph preview (None = dissolve)."""
    try:
        from app.ui import params_controller as _par

        chain = _par.morph_chain_data(win)
        if chain:
            return chain
        single = getattr(win, "morph_src", None)
        return [single] if single is not None else None
    except Exception:  # noqa: BLE001
        return None


def preview_fingerprint(win) -> str:
    """Fingerprint of the inputs the current preview/MP4 would render from.

    Source thumb + preset meta + chain signature + anim spec. Compared
    against the fingerprint stored when preview frames were built.
    """
    from app.anim.fingerprint import clip_fingerprint
    try:
        src = getattr(win, "src", None)
        preset = win.current_params() if hasattr(win, "current_params") else None
        meta = preset.meta() if preset is not None and hasattr(preset, "meta") else None
    except Exception:  # noqa: BLE001
        src, meta = None, None
    try:
        chain = _morph_imgs(win)
        sig = None if not chain else [
            (str(e.get("name", "?")) if isinstance(e, dict) else "img",
             round(float(e.get("fx", 50.0)), 1) if isinstance(e, dict) else 50.0,
             round(float(e.get("fy", 50.0)), 1) if isinstance(e, dict) else 50.0,
             round(float(e.get("zoom", 1.0)), 2) if isinstance(e, dict) else 1.0,
             int(e.get("repeat", 1) or 1) if isinstance(e, dict) else 1)
            for e in chain]
    except Exception:  # noqa: BLE001
        sig = None
    try:
        s = spec(win)
        s["pingpong"] = bool(win.chk_video_pingpong.isChecked())
    except Exception:  # noqa: BLE001
        s = {}
    return clip_fingerprint(src, meta, sig, s)


def sync_stale_badge(win) -> None:
    """Show the Reprocess badge when preview frames predate current inputs."""
    try:
        lbl = win.lbl_stale
        btn = win.btn_rebuild
    except AttributeError:
        return
    try:
        stale = (bool(getattr(win, "_video_on", False))
                 and bool(getattr(win, "_video_frames", []))
                 and bool(str(getattr(win, "_video_fingerprint", "") or ""))
                 and str(getattr(win, "_video_fingerprint", "")) != preview_fingerprint(win))
    except Exception:  # noqa: BLE001
        stale = False
    try:
        lbl.setVisible(bool(stale))
        btn.setVisible(bool(stale))
        if stale:
            lbl.setText("⚠ Preview predates your edits — export re-renders fresh, or rebuild now.")
    except Exception:  # noqa: BLE001
        pass


def _sync_play_ui(win) -> None:
    """Play/Pause text + enabled on both buttons (panel + timeline top)."""
    text = "Pause" if bool(getattr(win, "_video_playing", False)) else "Play"
    on = bool(getattr(win, "_video_on", False))
    for attr in ("btn_video_play", "btn_video_play_top"):
        try:
            btn = getattr(win, attr)
        except AttributeError:
            continue
        try:
            btn.setText(text)
            btn.setEnabled(on)
        except Exception:  # noqa: BLE001
            pass


def toggle(win) -> None:
    win._video_on = bool(win.chk_video.isChecked())
    win._video_bar_widget.setVisible(win._video_on)
    if win._video_on:
        win._video_playing = True
        try:
            import os

            if os.environ.get("TRAKKART_REDUCED_MOTION") == "1":
                win._video_playing = False  # WCAG 2.2.2: start paused
        except Exception:  # noqa: BLE001
            pass
        try:
            from app.ui import clip_controller as _cc

            _cc.set_motion_source(win, "still")
        except Exception:  # noqa: BLE001
            pass
    else:
        win._video_timer.stop()
        cancel(win)
    try:
        win.chk_video_pingpong.setEnabled(win._video_on)
    except Exception:  # noqa: BLE001
        pass
    _sync_play_ui(win)
    win.refresh()


def fps_changed(win) -> None:
    """FPS retimes the player and re-solves Length (no silent drift).

    Particle: Hold re-solves to the same seconds (slider follows).
    Rest: n = Length x fps recomputes (Frames combo follows). Either way
    the clip keeps its seconds and only gains/loses smoothness.
    """
    try:
        fps = win._anim_combo_int(win.cmb_video_fps, 8, 2, 60)
        win._video_timer.setInterval(max(1, 1000 // fps))
    except Exception:  # noqa: BLE001
        pass
    apply_length(win)


def duration_seconds(win) -> float:
    """Derived total clip length (Length readout, seconds)."""
    try:
        return max(0.0, float(win.spn_duration.value()))
    except Exception:  # noqa: BLE001
        return 5.0


def planned_total(win) -> dict:
    """Mirror of gif.plan_dissolve for honest UI (no render).

    Returns dict(n_trans, hs, he, pad, total, capped, actual_s, target_s,
    fps, segs, particle). Non-particle modes report plain frames/fps
    (Length editable upstream sets n = L x fps, capped at the GIF list max).
    Particle modes derive Length = (transitions + holds) / fps
    (Hold-manda: target_s mirrors actual_s, no sacred target).
    """
    from app.gif import GIF_LIST_MAX, plan_dissolve

    try:
        mode = str(win.cmb_video_mode.currentText())
    except Exception:  # noqa: BLE001
        mode = "both"
    try:
        n_req = int(win._anim_combo_int(win.cmb_video_frames, 6, 2, 900))
        fps = max(1, int(win._anim_combo_int(win.cmb_video_fps, 8, 2, 60)))
        hold = max(0.0, min(3.0, float(win.sld_dissolve_hold.value()) / 10.0))
    except Exception:  # noqa: BLE001
        return {"n_trans": 6, "hs": 0, "he": 0, "pad": 0, "total": 6,
                "capped": False, "actual_s": 1.0, "target_s": 1.0,
                "fps": 8, "segs": 1, "particle": False}
    if mode not in ("dissolve", "morph"):
        capped = n_req > GIF_LIST_MAX
        return {"n_trans": n_req, "hs": 0, "he": 0, "pad": 0, "total": n_req,
                "capped": capped, "actual_s": n_req / fps,
                "target_s": n_req / fps, "fps": fps, "segs": 1, "particle": False}
    try:
        from app.ui import params_controller as _par

        segs = max(1, len(_par.morph_chain_data(win))) if mode == "morph" else 1
    except Exception:  # noqa: BLE001
        segs = 1
    try:
        loop = bool(win.chk_morph_loop.isChecked())
    except Exception:  # noqa: BLE001
        loop = True if mode == "morph" else False
    plan = plan_dissolve(n_req, segs, fps, hold, None, loop=loop if mode == "morph" else False)
    legs = segs + (1 if (loop and mode == "morph") else 0)
    actual = float(plan["total"]) / max(1, fps)
    plan.update({"target_s": actual, "fps": fps, "segs": segs, "legs": legs, "particle": True})
    if mode == "morph":
        # Phase B: per-leg repeats replay transition frames (Length counts them).
        try:
            from app.anim.plan import plan_segments, segment_total
            from app.ui import params_controller as _par2

            reps = [int(e.get("repeat", 1) or 1) for e in _par2.morph_chain_data(win)]
            reps += [1] * (legs - len(reps))
            played = segment_total(plan_segments(plan["n_trans"], legs, reps,
                                                 loop=loop))
            holds_sum = int(sum(plan.get("holds", []) or []))
            plan["n_trans_played"] = played
            plan["total"] = played + holds_sum
            plan["actual_s"] = plan["total"] / max(1, fps)
            plan["target_s"] = plan["actual_s"]
        except Exception:  # noqa: BLE001
            pass
    return plan


def apply_length(win) -> None:
    """Apply the Length spin as the sacred total (all modes).

    Particle (dissolve/morph): solve the Hold needed to reach it
    (clamped 0-3s, honest when short). Non-particle: n = Length x fps
    (capped at the GIF list max, honest). FPS/Frames keep meaning quality: same
    seconds, different frame counts. Ends with a re-render + label sync.
    """
    try:
        from app.gif import GIF_LIST_MAX, solve_hold_for_length
    except Exception:  # noqa: BLE001
        return
    try:
        target = max(0.5, min(60.0, float(win.spn_duration.value())))
        mode = str(win.cmb_video_mode.currentText())
    except Exception:  # noqa: BLE001
        return
    try:
        fps = max(1, int(win._anim_combo_int(win.cmb_video_fps, 8, 2, 60)))
    except Exception:  # noqa: BLE001
        fps = 8
    if mode in ("dissolve", "morph"):
        try:
            from app.ui import params_controller as _par

            segs = max(1, len(_par.morph_chain_data(win))) if mode == "morph" else 1
        except Exception:  # noqa: BLE001
            segs = 1
        try:
            plan = planned_total(win)
            n_req = int(plan["n_trans"])
            loop = bool(plan.get("loop", False))
        except Exception:  # noqa: BLE001
            n_req, loop = 6, False
        try:
            hold, _, fits = solve_hold_for_length(n_req, segs, fps, target, loop=loop)
        except Exception:  # noqa: BLE001
            return
        try:
            w = win.sld_dissolve_hold
            w.blockSignals(True)
            try:
                w.setValue(int(round(hold * 10.0)))
            finally:
                w.blockSignals(False)
        except Exception:  # noqa: BLE001
            pass
        msg = f"= {target:.1f}s target → Hold {hold:.1f}s"
        if not fits:
            msg += " — short: add Frames/chain"
        try:
            win._status(msg)
        except Exception:  # noqa: BLE001
            pass
    else:
        n = max(2, min(GIF_LIST_MAX, int(round(target * fps))))
        capped = int(round(target * fps)) > GIF_LIST_MAX
        try:
            win._set_anim_combo(win.cmb_video_frames, n)
        except Exception:  # noqa: BLE001
            pass
        msg = f"= {target:.1f}s target → {n}f @{fps}fps"
        if capped:
            msg += f" — capped at {GIF_LIST_MAX}f: shorten Length"
        try:
            win._status(msg)
        except Exception:  # noqa: BLE001
            pass
    try:
        win._schedule_refresh()
    except Exception:  # noqa: BLE001
        pass
    sync_duration_ui(win)


def sync_duration_ui(win) -> None:
    """Sync the Length spin (derived seconds). No text readout.

    The duration label was removed 2026-12-01: estimates next to Length
    (loop math, GIF weight guesses) confused more than they helped — the
    spin value is the single source of truth. Honest caps still surface
    as transient status messages from apply_length.
    """
    try:
        plan = planned_total(win)
        try:
            spin = win.spn_duration
            spin.blockSignals(True)
            try:
                spin.setValue(round(plan["total"] / max(1, plan["fps"]), 1))
            finally:
                spin.blockSignals(False)
        except Exception:  # noqa: BLE001
            pass
        try:
            from app.ui import params_controller as _par3

            _par3.update_morph_short_hint(win)
        except Exception:  # noqa: BLE001
            pass
        try:
            sync_stale_badge(win)
        except Exception:  # noqa: BLE001
            pass
    except Exception:  # noqa: BLE001
        pass


def pause(win) -> None:
    """Stop procedural playback, keep the mode (clip takes the canvas)."""
    win._video_playing = False
    _sync_play_ui(win)
    try:
        win._video_timer.stop()
    except Exception:  # noqa: BLE001
        pass


def playpause(win) -> None:
    if _clip_active(win):
        return  # footage owns the canvas: use the clip Play instead
    win._video_playing = not win._video_playing
    _sync_play_ui(win)
    if win._video_playing and win._video_frames and not win._video_timer.isActive():
        win._video_timer.start()


def _clip_active(win) -> bool:
    """True when imported footage owns the canvas right now."""
    try:
        from app.ui import clip_controller as _cc

        return bool(_cc.motion_source(win) == "clip" and _cc.has_clip(win))
    except Exception:  # noqa: BLE001
        return False


def scrub(win, v: int) -> None:
    if _clip_active(win):
        return
    if not win._video_on or not win._video_frames:
        return
    win._video_idx = max(0, min(len(win._video_frames) - 1, int(v)))
    show_frame(win)


def schedule_refine(win) -> None:
    """Arm the idle full-preview refine after a draft painted."""
    if not bool(getattr(win, "_video_on", False)):
        return
    if getattr(win, "src", None) is None:
        return
    timer = getattr(win, "_video_refine_timer", None)
    if timer is None:
        return
    try:
        timer.start(REFINE_IDLE_MS)
    except Exception:  # noqa: BLE001
        pass


def on_refine_timeout(win) -> None:
    """Idle timeout: render the full requested proxy spec (no draft tier)."""
    from app.ui.thread_safe import is_running

    if not bool(getattr(win, "_video_on", False)):
        return
    if getattr(win, "src", None) is None:
        return
    if is_running(getattr(win, "_video_worker", None)):
        return
    if bool(getattr(win, "_video_pending", False)):
        return
    start_async(win, refine=True)


def start_async(win, *, refine: bool = False) -> None:
    from app.ui.preview_worker import VideoWorker

    if win.src is None:
        return
    if win._video_worker is not None and win._video_worker.isRunning():
        # Cancel the stale render immediately and remember the latest edit;
        # when the worker finishes, on_worker_finished drains this pending.
        _request_cancel_worker(win._video_worker)
        win._video_pending = True
        win._video_token += 1
        try:
            win._video_fingerprint_req = preview_fingerprint(win)
        except Exception:  # noqa: BLE001
            win._video_fingerprint_req = ""
        return
    s = spec(win)
    win._video_pending = False
    win._video_token += 1
    win._video_timer.stop()
    _stop_refine_timer(win)
    try:
        win._video_fingerprint_req = preview_fingerprint(win)
    except Exception:  # noqa: BLE001
        win._video_fingerprint_req = ""
    if _needs_draft(s) and not refine:
        draft = DRAFT_FRAMES
        win._status(f"Rendering video draft {DRAFT_FRAMES}f @{DRAFT_SIDE}px…")
    else:
        draft = 0
        win._status(f"Rendering video {s['frames']}f {s['mode']} @{s['size']}px…")
    win._video_worker = VideoWorker(
        win.src.copy(), win.current_params(), s["size"],
        s["frames"], s["mode"], s["pingpong"], win._video_token,
        morph_src=(_morph_imgs(win) if str(s["mode"]) in ("dissolve", "morph") else None),
        fps=int(s.get("fps", 8)),
        envelopes=dict(getattr(win, "_envelopes", {}) or {}),
        draft_frames=draft, draft_side=DRAFT_SIDE,
    )
    win._video_worker.finished_ok.connect(win._on_video_done)
    win._video_worker.finished_err.connect(win._on_video_error)
    try:
        win._video_worker.finished.connect(
            lambda _w=win._video_worker: on_worker_finished(win, _w))
    except Exception:  # noqa: BLE001
        pass
    win._video_worker.start()


def on_worker_finished(win, worker=None) -> None:
    """Release a finished worker and drain the latest pending request."""
    from app.ui.thread_safe import drop

    if worker is None:
        worker = getattr(win, "_video_worker", None)
    if worker is None:
        return
    was_current = getattr(win, "_video_worker", None) is worker
    if was_current:
        win._video_worker = None
    # QThread.finished fires while isRunning() may still be true; drop()
    # (idempotent deleteLater + orphan removal) is the safe release here.
    drop(worker)
    if was_current and bool(getattr(win, "_video_pending", False)):
        win._video_pending = False
        if bool(getattr(win, "_video_on", False)) and getattr(win, "src", None) is not None:
            start_async(win)


def cancel(win) -> None:
    """Drop an in-flight Motion render and any pending request.

    Bumps the token (late results are discarded), asks the worker to stop
    cooperatively and retires it safely (never destroys a live QThread).
    A live worker stays referenced until its finished signal cleans it.
    """
    from app.ui.thread_safe import is_running, retire

    try:
        win._video_token = int(getattr(win, "_video_token", 0) or 0) + 1
        win._video_pending = False
        win._video_is_draft = False
        _stop_refine_timer(win)
        w = getattr(win, "_video_worker", None)
        if w is not None:
            _request_cancel_worker(w)
            if not is_running(w):
                win._video_worker = None
                retire(w)
    except Exception:  # noqa: BLE001
        pass


def on_done(win, frames: list, token: int) -> None:
    if token != win._video_token:
        return
    from app.ui.thread_safe import retire

    w = win._video_worker
    win._video_worker = None
    retire(w)  # never drop a live QThread (hard crash)
    from app.gif import GIF_MAX_FPS, GIF_MIN_FPS

    win._video_frames = list(frames or [])
    win._video_fingerprint = str(getattr(win, "_video_fingerprint_req", "") or "")
    win.result = win._video_frames[0] if win._video_frames else win.result
    s = spec(win)
    fps = max(GIF_MIN_FPS, min(GIF_MAX_FPS, int(s["fps"])))
    win._video_timer.setInterval(1000 // fps)
    win.sld_video.blockSignals(True)
    try:
        win.sld_video.setRange(0, max(0, len(win._video_frames) - 1))
        win.sld_video.setValue(0)
    finally:
        win.sld_video.blockSignals(False)
    win._video_idx = 0
    try:
        is_draft = int(getattr(w, "draft_frames", 0) or 0) > 0
    except Exception:  # noqa: BLE001
        is_draft = False
    if is_draft:  # stage 1 painted: badge on, refine only after idle settle
        win._video_is_draft = bool(win._video_frames)
        show_frame(win)
        if win._video_playing and len(win._video_frames) > 1:
            win._video_timer.start()
        win._status(f"Video draft: {len(win._video_frames)}f @{DRAFT_SIDE}px — refining on idle…")
        schedule_refine(win)
        return
    win._video_is_draft = False
    _stop_refine_timer(win)
    show_frame(win)
    if win._video_playing and len(win._video_frames) > 1:
        win._video_timer.start()
    win._status(f"Video ready: {len(win._video_frames)}f "
                f"{s['mode']} @{win.result.width}×{win.result.height}")


def on_error(win, msg: str, token: int) -> None:
    if token != win._video_token:
        return
    from app.ui.thread_safe import retire

    w = win._video_worker
    win._video_worker = None
    retire(w)  # never drop a live QThread (hard crash)
    win._video_is_draft = False
    _stop_refine_timer(win)
    win._status(f"Video error: {msg}")


def show_frame(win, force: bool = False) -> None:
    if _clip_active(win) and not force:
        return  # single writer: footage owns the canvas right now
    if not win._video_frames:
        return
    if win._comparing and not force:
        win._paint_compare_orig()
        return
    from app.ui.preview_canvas import PREVIEW_MAX_SIDE
    from app.ui.qt_image import pil_to_pixmap

    idx = max(0, min(len(win._video_frames) - 1, int(win._video_idx)))
    frame = win._video_frames[idx]
    try:
        mode = str(win.cmb_video_mode.currentText())
    except Exception:  # noqa: BLE001
        mode = "mix"
    win.lbl_res.set_wipe_mode(False)
    win.lbl_res.setPixmap(pil_to_pixmap(frame, max_side=PREVIEW_MAX_SIDE))
    title = f"MOTION · {frame.width}×{frame.height} · f{idx + 1}/{len(win._video_frames)} ({mode})"
    if bool(getattr(win, "_video_is_draft", False)):
        title += " · draft"  # honest badge: these frames are the draft, refine is coming
    win.lbl_res_title.setText(title)
    win.lbl_video_pos.setText(f"{idx + 1}/{len(win._video_frames)}")
    if win.sld_video.value() != idx:
        win.sld_video.blockSignals(True)
        try:
            win.sld_video.setValue(idx)
        finally:
            win.sld_video.blockSignals(False)


def next_frame(win) -> None:
    if _clip_active(win):
        return
    if not win._video_on or not win._video_playing or not win._video_frames:
        return
    win._video_idx = (win._video_idx + 1) % len(win._video_frames)
    show_frame(win)
