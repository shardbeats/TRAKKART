"""Clip recipe/dither sync: cache key, sync frame, info labels."""

from __future__ import annotations


def _replace(src, dst) -> None:
    """Move an export into place (Windows-safe over an existing file)."""
    from pathlib import Path

    s, d = Path(src), Path(dst)
    d.parent.mkdir(parents=True, exist_ok=True)
    try:
        d.unlink(missing_ok=True)
    except OSError:
        pass
    s.replace(d)


def _recipe_key(win):
    """Current preset recipe fingerprint (cache key; None = unknown).

    Session envelopes ride along: a curve change must invalidate the
    cache exactly like a preset change (same pixels rule as export).
    """
    try:
        preset = win.current_params() if hasattr(win, "current_params") else None
        meta = preset.meta() if preset is not None and hasattr(preset, "meta") else None
    except Exception:  # noqa: BLE001
        return None
    try:
        import json

        from app.envelopes import envelopes_signature
        from app.modulation import mod_signature

        env = envelopes_signature(getattr(win, "_envelopes", {}) or {})
        mod = mod_signature(getattr(preset, "mod", None))
        return json.dumps(meta, sort_keys=True, default=str) + "|env=" + env + "|mod=" + mod
    except (TypeError, ValueError):
        return None


def dithered_frame(win, idx: int):
    """Frame `idx` through the live preset (cached per recipe; sync).

    Session envelopes apply here exactly like in export: preview ==
    pixels. The async path (`request_clip_frame`) shares the pixels
    via `render_clip_frame`; this stays sync for tests and fallback.
    """
    from app.ui import clip_controller as _cc
    from app.ui.preview_worker import render_clip_frame

    total = _cc.session_total(win)
    if total < 1:
        return None
    i = max(0, min(total - 1, int(idx)))
    key = _cc._recipe_key(win)
    cache = getattr(win, "_clip_dither_cache", None)
    if not isinstance(cache, dict):
        cache = {}
        win._clip_dither_cache = cache
    hit = cache.get(i)
    if hit is not None and hit[0] == key:
        return hit[1]
    src = _cc._src_frame(win, i)
    if src is None:
        return None
    try:
        preset = win.current_params()
    except Exception:  # noqa: BLE001
        return src
    try:
        env = dict(getattr(win, "_envelopes", {}) or {})
    except Exception:  # noqa: BLE001
        env = {}
    out = render_clip_frame(src, preset, i, total, env)
    cache[i] = (key, out)
    if len(cache) > max(8, _cc._cache_cap(win)):
        cache.pop(next(iter(cache)))
    return out


def note_preset_changed(win) -> None:
    """Refresh hook: stale dither cache drops, live frame re-renders async.

    Called at the top of refresh(); cheap when no clip (one hasattr).
    The re-render coalesces: an ED recipe no longer freezes the slider
    that changed it.
    """
    from app.ui import clip_controller as _cc

    if not _cc.has_clip(win):
        return
    cache = getattr(win, "_clip_dither_cache", None)
    key = _cc._recipe_key(win)
    keys = [v[0] for v in cache.values()] if isinstance(cache, dict) else []
    if keys and all(k == key for k in keys):
        return  # recipe untouched: cache stays
    if isinstance(cache, dict):
        cache.clear()
    try:
        cur = int(win.sld_clip.value())
    except Exception:  # noqa: BLE001
        return
    _cc.request_clip_frame(win, cur)


def sync_info(win) -> None:
    from app.ui import clip_controller as _cc

    try:
        from app.clip import clip_duration

        info = dict(getattr(win, "_clip_info", {}) or {})
        sess = _cc._session(win)
        n = _cc.session_total(win)
        s = int(win.spn_clip_start.value())
        e = int(win.spn_clip_end.value())
        fps = _cc._export_fps(win)
        cfps = _cc.clip_fps(win) or fps
        try:
            win.lbl_clip_in_time.setText(f"{s} · {s / cfps:.1f}s")
            win.lbl_clip_out_time.setText(f"{e} · {e / cfps:.1f}s")
        except Exception:  # noqa: BLE001 - stub windows in tests
            pass
        if sess is not None:
            name = __import__("pathlib").Path(
                str(getattr(sess, "source_path", info.get("path", "clip")))).name
            span = max(0, e - s + 1)
            sfps = int(getattr(sess, "fps", info.get("fps", 24)) or 24)
            win.lbl_clip_info.setText(
                f"{name} · {n}f @{sfps}fps · trim {s}-{e}"
                f" (= {clip_duration(span, fps):.1f}s @ {fps}fps)"
                " · disk proxy 720p")
            return
        name = __import__("pathlib").Path(str(info.get("path", "clip"))).name
        trunc = " · capped at 120f" if info.get("truncated") else ""
        start_tag = f" · from {info.get('start_s', 0.0):.1f}s" if info.get("start_s") else ""
        span = max(0, e - s + 1)
        win.lbl_clip_info.setText(
            f"{name} · {n}f @{info.get('fps', 24)}fps{start_tag} · trim {s}-{e}"
            f" (= {clip_duration(span, fps):.1f}s @ {fps}fps){trunc} · 720p proxy")
    except Exception:  # noqa: BLE001
        pass


def sync_ui(win) -> None:
    from app.ui import clip_controller as _cc

    on = _cc.has_clip(win)
    try:
        _cc.sync_clip_bar(win)
    except Exception:  # noqa: BLE001
        pass
    n = _cc.session_total(win)
    for attr in ("btn_clip_close", "spn_clip_start", "spn_clip_end",
                 "sld_clip", "btn_clip_play", "btn_clip_in_now",
                 "btn_clip_out_now"):
        try:
            getattr(win, attr).setEnabled(on)
        except Exception:  # noqa: BLE001
            pass
    try:
        # "Start at (s)" is legacy-only: no reimport to change zone.
        win.spn_clip_start_s.setEnabled(_cc._session(win) is None)
    except Exception:  # noqa: BLE001
        pass
    if on:
        try:
            for spn in (win.spn_clip_start, win.spn_clip_end):
                spn.blockSignals(True)
                spn.setRange(0, max(0, n - 1))
            win.spn_clip_start.setValue(0)
            win.spn_clip_end.setValue(max(0, n - 1))
            for spn in (win.spn_clip_start, win.spn_clip_end):
                spn.blockSignals(False)
            win.sld_clip.blockSignals(True)
            win.sld_clip.setRange(0, max(0, n - 1))
            win.sld_clip.setValue(0)
            win.sld_clip.blockSignals(False)
        except Exception:  # noqa: BLE001
            pass
    else:
        try:
            win.lbl_clip_info.setText(
                "No clip loaded — Open clip… to scrub and trim (720p disk proxy)")
            win.lbl_clip_pos.setText("–")
            win.lbl_clip_in_time.setText("–")
            win.lbl_clip_out_time.setText("–")
        except Exception:  # noqa: BLE001
            pass
        return
    _cc.sync_info(win)


__all__ = ["_replace", "_recipe_key", "dithered_frame",
           "note_preset_changed", "sync_info", "sync_ui"]
