"""Clip export: soundtrack picks, naming policy, render + panel export."""

from __future__ import annotations


def pick_audio(win) -> None:
    from PySide6.QtWidgets import QFileDialog

    path, _ = QFileDialog.getOpenFileName(
        win, "Soundtrack (MP4 only, optional)",
        "", "Audio (*.mp3 *.wav *.ogg *.m4a *.flac *.aac)")
    if path:
        win._clip_audio = str(path)
        try:
            win.txt_clip_audio.setText(str(path))
            win._status(f"Soundtrack: {__import__('pathlib').Path(path).name} (MP4 mux)")
        except Exception:  # noqa: BLE001
            pass


def clear_audio(win) -> None:
    win._clip_audio = ""
    try:
        win.txt_clip_audio.setText("")
        win._status("Soundtrack cleared (MP4 will be silent)")
    except Exception:  # noqa: BLE001
        pass


def _clip_base(win) -> str:
    from app.exporter import sanitize_base

    try:
        stem = __import__("pathlib").Path(
            str(dict(getattr(win, "_clip_info", {}) or {}).get("path", "clip"))).stem
    except Exception:  # noqa: BLE001
        stem = "clip"
    return sanitize_base(stem or "clip")


def _free_path(path):
    """First free name (`base`, `base_2`, `base_3`…) — never overwrite."""
    from pathlib import Path

    p = Path(path)
    if not p.exists():
        return p
    for n in range(2, 1000):
        cand = p.with_name(f"{p.stem}_{n}{p.suffix}")
        if not cand.exists():
            return cand
    return p


def clip_names(base: str) -> dict:
    """Export filenames per kind for a base (dialog plan + collisions)."""
    return {"gif": f"{base}_clip.gif", "zip": f"{base}_frames.zip",
            "mp4": f"{base}_clip.mp4"}


def render_clip_export_long(win, preset, fps: int, out, track: str = "",
                            res: str = "proxy", quality: int = 8):
    """Full-length MP4 from the source file (streaming, O(window) RAM).

    From the session in-point (`_clip_info.start_s`) to the source end,
    capped at 3600f. Same pixels as a full-RAM render over the range
    (global seeds/progress + session envelopes). Trim spins do not apply
    (they drive the 120f preview + short exports); the dialog says so.
    `res` = "proxy" (720p, light) or "source" (native ≤1920, heavy);
    `quality` = imageio 0-10 q. Muxes `track` like the short path
    (video copied, never re-encoded).
    """
    from pathlib import Path

    from app.clip import (
        CLIP_PROXY_SIDE, CLIP_SOURCE_SIDE, _scratch_path, clip_full_length,
        iter_dither_source, mux_soundtrack,
    )
    from app.ui import clip_controller as _cc

    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    try:
        info = dict(getattr(win, "_clip_info", {}) or {})
        src = str(info.get("path", "") or "")
        start_s = float(info.get("start_s", 0.0) or 0.0)
    except Exception:  # noqa: BLE001
        src, start_s = "", 0.0
    if not src or not Path(src).is_file():
        raise ValueError("Clip source missing (re-open the clip)")
    try:
        env = dict(getattr(win, "_envelopes", {}) or {})
    except Exception:  # noqa: BLE001
        env = {}
    try:
        q = max(0, min(10, int(quality)))
    except (TypeError, ValueError):
        q = 8
    side = CLIP_SOURCE_SIDE if str(res or "proxy").lower() == "source" else CLIP_PROXY_SIDE
    plan = clip_full_length(src, start_s)
    stream = iter_dither_source(src, preset, plan["start_s"],
                                total_hint=plan["total_frames"],
                                proxy_side=side,
                                envelopes=env)
    from app.video_io import write_mp4_iter

    silent = _scratch_path(out)
    try:
        _wrote, n = write_mp4_iter(stream, silent, fps=fps, quality=q)
    except Exception:
        try:
            silent.unlink(missing_ok=True)
        except OSError:
            pass
        raise
    track = str(track or "").strip()
    if track and Path(track).is_file():
        try:
            mux_soundtrack(silent, track, out)
        except Exception as mux_exc:  # noqa: BLE001
            _cc._replace(silent, out)
            raise RuntimeError(
                f"soundtrack failed ({mux_exc}); exported silent"
            ) from mux_exc
        finally:
            try:
                silent.unlink(missing_ok=True)
            except OSError:
                pass
    else:
        _cc._replace(silent, out)
    try:
        win._status(f"Clip full-length MP4: {out.name} ({n}f @{fps}fps, streaming)")
    except Exception:  # noqa: BLE001
        pass
    return out


def render_clip_export(win, kind: str, preset, span: list, fps: int,
                       out, track: str = "", res: str = "proxy",
                       quality: int = 8,
                       gif_compress: str = "balanced",
                       gif_target_mb: int | None = 10,
                       notify: list | None = None):
    """Render one clip export (no dialogs; raises on error). Returns the path.

    `out` is the exact destination; callers own the naming policy
    (panel: first-free `_free_path`; Export window: dialog base+rename).
    Envelopes come from the session (`win._envelopes`, drift+grain).
    `res`/`quality` only affect MP4: "source" re-decodes the trim window
    at native size (no proxy upscale); GIF/ZIP stay proxy by design.
    The GIF branch saves via `save_gif` first, then compresses in place
    (same R1 order as the bundle writer); `"off"` ships legacy bytes.
    Defaults match the Task-4 prefs (`balanced`/`10`).
    `notify` collects the GIF compression step notes (throwaway when None).
    """
    from pathlib import Path

    from app.ui import clip_controller as _cc

    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    if not list(span or []):
        raise ValueError("Empty trim range.")
    try:
        env = dict(getattr(win, "_envelopes", {}) or {})
    except Exception:  # noqa: BLE001
        env = {}
    if kind == "gif":
        from app.clip import dither_clip
        from app.gif import save_gif
        from app.gif_compress import compress_gif

        frames = dither_clip(list(span), preset, envelopes=env)
        save_gif(frames, out, fps=fps)
        if str(gif_compress) != "off":
            # R4: compress_gif never raises, but a slow box must never
            # lose the clip: the saved GIF above already ships valid.
            try:
                notes = notify if isinstance(notify, list) else []
                compress_gif(out, str(gif_compress), gif_target_mb, notes)
            except Exception:  # noqa: BLE001
                pass
        return out
    if kind == "zip":
        from app.clip import dither_clip, save_clip_zip

        return save_clip_zip(dither_clip(list(span), preset, envelopes=env), out)
    if kind == "mp4":
        from app.clip import (CLIP_SOURCE_SIDE, _scratch_path,
                              iter_dither_clip, iter_dither_trim_source,
                              mux_soundtrack, write_clip_mp4)

        try:
            q = max(0, min(10, int(quality)))
        except (TypeError, ValueError):
            q = 8
        silent = _scratch_path(out)
        try:
            if str(res or "proxy").lower() == "source":
                try:
                    info = dict(getattr(win, "_clip_info", {}) or {})
                    src = str(info.get("path", "") or "")
                    start_s = float(info.get("start_s", 0.0) or 0.0)
                except Exception:  # noqa: BLE001
                    src, start_s = "", 0.0
                try:
                    skip = int(win._clip_start)
                except Exception:  # noqa: BLE001
                    skip = 0
                if src and Path(src).is_file():
                    stream = iter_dither_trim_source(
                        src, preset, start_s, skip, len(list(span)),
                        CLIP_SOURCE_SIDE, 300, env)
                    write_clip_mp4(stream, silent, fps=fps, quality=q)
                else:
                    write_clip_mp4(iter_dither_clip(list(span), preset, envelopes=env),
                                   silent, fps=fps, quality=q)
            else:
                write_clip_mp4(iter_dither_clip(list(span), preset, envelopes=env),
                               silent, fps=fps, quality=q)
        except Exception:
            # No half-written MP4 left behind (ffmpeg failure).
            try:
                silent.unlink(missing_ok=True)
            except OSError:
                pass
            raise
        track = str(track or "").strip()
        if track and Path(track).is_file():
            try:
                mux_soundtrack(silent, track, out)
            except Exception as mux_exc:  # noqa: BLE001
                # Never lose the encoded video because the track
                # failed: fall back to the silent export.
                _cc._replace(silent, out)
                raise RuntimeError(
                    f"soundtrack failed ({mux_exc}); exported silent"
                ) from mux_exc
            finally:
                try:
                    silent.unlink(missing_ok=True)
                except OSError:
                    pass
        else:
            _cc._replace(silent, out)
        return out
    raise ValueError(f"Unknown clip export: {kind}")


def export_clip(win, kind: str, fps: int | None = None, track: str | None = None,
                base: str | None = None, out_dir=None):
    """Session-clip export: silent GIF, frame ZIP, MP4 (+track when set).

    Panel path (explicit args are for the Export window): dialogs here,
    render in `render_clip_export`. Batch stays stills-only: this path
    never touches batch_flow. Returns the written path (None on cancel).
    """
    from pathlib import Path

    from PySide6.QtWidgets import QMessageBox

    from app.ui import clip_controller as _cc

    if not _cc.has_clip(win):
        QMessageBox.information(win, "TRAKKART", "Open a clip first.")
        return None
    span = _cc.trimmed(win)
    if not span:
        QMessageBox.information(win, "TRAKKART", "Empty trim range.")
        return None
    fps = _cc._export_fps(win, fps)
    base = base or _cc._clip_base(win)
    out_dir = Path(out_dir if out_dir is not None else getattr(win, "out_dir", "."))
    out_dir.mkdir(parents=True, exist_ok=True)
    try:
        preset = win.current_params()
    except Exception as e:  # noqa: BLE001
        QMessageBox.warning(win, "TRAKKART", f"Export error: {e}")
        return None
    if track is None:
        track = str(getattr(win, "_clip_audio", "") or "").strip()
    try:
        _cc._busy(win, True, f"Exporting clip ({kind})... {len(span)}f @{fps}fps")
        notes: list[str] = []
        try:
            out = _cc._free_path(out_dir / _cc.clip_names(base)[kind])
            _cc.render_clip_export(win, kind, preset, span, fps, out, track,
                                   notify=notes)
        finally:
            _cc._busy(win, False)
    except KeyError:
        QMessageBox.warning(win, "TRAKKART", f"Unknown clip export: {kind}")
        return None
    except Exception as e:  # noqa: BLE001
        try:
            from app.video_io import VideoBackendMissing

            if isinstance(e, VideoBackendMissing):
                QMessageBox.warning(win, "TRAKKART", str(e))
                return None
        except ImportError:
            pass
        QMessageBox.warning(win, "TRAKKART", f"Clip export error: {e}")
        return None
    try:
        clean = [str(n) for n in notes if str(n).strip()]
        tail = f" ({' · '.join(clean)})" if clean else ""
        win._status(f"Clip {kind} exported: {out.name} ({len(span)}f @{fps}fps){tail}")
    except Exception:  # noqa: BLE001
        pass
    return out


__all__ = ["pick_audio", "clear_audio", "_clip_base", "_free_path",
           "clip_names", "render_clip_export_long", "render_clip_export",
           "export_clip"]
