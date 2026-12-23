"""Clip read group (SPLIT Task J): proxy/frames import + full-length plan.

Verbatim slice of `app/clip.py`: proxy geometry, GIF/WebP window reads,
the imageio-ffmpeg MP4 reader (in-ffmpeg downscale + VFR normalization),
the session entry point (`import_clip`), trim/duration helpers, the
streaming window reader (`iter_source_frames`) and its header-only plan
(`clip_full_length`). No logic changed.
"""

from __future__ import annotations

from pathlib import Path

from PIL import Image

from app.clip_probe import (
    CLIP_ANIM_EXTS, CLIP_EXTS, _anim_info, _clamp_fps, _probe_meta,
    _require_clip_io,
)

CLIP_MAX_FRAMES = 120
CLIP_PROXY_SIDE = 720
LONG_MP4_MAX_FRAMES = 3600


def _proxy_dims(w: int, h: int, proxy_side: int) -> tuple[int, int]:
    """Proxy dimensions for a source frame (long side <= proxy_side)."""
    side = max(64, min(1920, int(proxy_side or CLIP_PROXY_SIDE)))
    w, h = int(w or 0), int(h or 0)
    if w <= 0 or h <= 0:
        return 0, 0
    r = side / max(w, h)
    if r >= 1.0:
        return w, h
    return max(1, round(w * r)), max(1, round(h * r))


def _fit_proxy(img: Image.Image, proxy_side: int) -> Image.Image:
    w, h = _proxy_dims(img.width, img.height, proxy_side)
    if (w, h) == (img.width, img.height):
        return img.copy()
    return img.resize((max(1, w), max(1, h)), Image.BICUBIC)


def _read_anim_frames(path: Path, skip_frames: int, n: int,
                      proxy_side: int) -> tuple[list, int, int]:
    """Raw window read for GIF/WebP: `n` proxy frames from `skip_frames`.

    No time math, no errors past the end (returns what exists, possibly
    empty). The public entry points keep their clamps and clean errors;
    the long-clip iterator builds on this.
    """
    frames: list[Image.Image] = []
    with Image.open(path) as im:
        total = int(getattr(im, "n_frames", 1) or 1)
        try:
            dur = float(im.info.get("duration", 125) or 125)
            fps = _clamp_fps(1000.0 / max(1.0, dur))
        except (AttributeError, TypeError, ValueError):
            fps = 8
        skip = max(0, min(total, int(skip_frames)))
        want = max(0, min(int(n), total - skip))
        for i in range(skip, skip + want):
            try:
                im.seek(i)
            except EOFError:
                break
            frames.append(_fit_proxy(im.convert("RGB"), proxy_side))
    return frames, fps, total


def _read_anim_pil(path: Path, max_frames: int, proxy_side: int,
                   start_s: float = 0.0) -> tuple[list, int, bool, float, float]:
    """Read .gif/.webp via Pillow (offline, no ffmpeg frames needed).

    `start_s` skips the first `round(start_s * fps)` frames via `im.seek`
    (Pillow has no time seek; frame-accurate by construction).
    Returns (frames, fps, truncated, start_s, source_duration).
    """
    start = max(0.0, float(start_s or 0.0))
    total, fps, source_duration = _anim_info(path)
    if start >= source_duration:
        raise ValueError(f"start {start:.2f}s beyond clip length {source_duration:.2f}s: {path}")
    skip = min(total - 1, int(start * fps))
    n = min(int(total - skip), max(1, int(max_frames)))
    frames, _, _ = _read_anim_frames(path, skip, n, proxy_side)
    truncated = bool(skip > 0 or total > skip + n)
    if not frames:
        raise ValueError(f"no frames: {path}")
    return frames, fps, truncated, start, source_duration


def _read_mp4(path: Path, max_frames: int, proxy_side: int,
              start_s: float = 0.0) -> tuple[list, int, bool, float, float | None]:
    """Read .mp4 via imageio-ffmpeg (first N frames from `start_s`, session proxy).

    The proxy downscale happens *inside* ffmpeg (`size=` -> `-s`), not in
    Python: a 4K 452MB source went from 12.9s to 1.2s (11x) because the
    pipe never carries 24MB native frames. A header probe (no decode)
    gives the source size first; anything unexpected falls back to the
    native-size reader.

    In-point seek uses a fast input `-ss` (`input_params`, before `-i`):
    frame-accurate on ffmpeg 7.1 (frame 10/30 reads back exact gray).
    Returns (frames, fps, truncated, start_s, source_duration).

    VFR normalization: phone captures are VFR and imageio's native pass
    **duplicates frames** (a 30-real-frame VFR test read back 57), so
    120 imported frames would cover less real time than the label says.
    The reader always gets `-vf fps=N` (N = rounded source fps, clamped
    2–60): a no-op passthrough on CFR sources (verified: 30/30 frames
    identical), and on VFR it outputs an honest CFR (57 → 29 frames ≈
    duration × N). The returned fps is the *effective* CFR.
    """
    import imageio.v2 as iio2

    from app.video_io import _hidden_console

    frames: list[Image.Image] = []
    fps = 24
    truncated = False
    start = max(0.0, float(start_s or 0.0))
    meta = _probe_meta(path)
    try:
        fps = _clamp_fps(meta.get("fps", 24))
    except Exception:  # noqa: BLE001
        fps = 24
    norm = _clamp_fps(round(fps))
    source_duration: float | None = None
    try:
        import math as _math

        d = float(meta.get("duration") or 0.0)
        if d > 0 and _math.isfinite(d):
            source_duration = d
    except (TypeError, ValueError):
        source_duration = None
    if source_duration is not None and start >= source_duration:
        raise ValueError(f"start {start:.2f}s beyond clip length {source_duration:.2f}s: {path}")
    total = meta.get("nframes", None)
    src = meta.get("size")
    kw: dict = {"output_params": ["-vf", f"fps={norm}"]}
    if start > 0:
        kw["input_params"] = ["-ss", f"{start:.3f}"]
    if isinstance(src, (tuple, list)) and len(src) == 2:
        try:
            sw, sh = int(src[0]), int(src[1])
            pw, ph = _proxy_dims(sw, sh, proxy_side)
        except (TypeError, ValueError):
            pw = ph = 0
        if pw and ph and (pw, ph) != (sw, sh):
            kw["size"] = (pw, ph)
    try:
        # imageio starts ffmpeg inside get_reader; hide that console under
        # the --windowed exe (reads only drain the pipe after that).
        with _hidden_console():
            reader = iio2.get_reader(str(path), **kw)
    except Exception:  # noqa: BLE001
        with _hidden_console():
            reader = iio2.get_reader(str(path))
    try:
        n = 0
        cap = max(1, int(max_frames))
        for arr in reader:
            if n >= cap:
                truncated = True
                break
            frames.append(_fit_proxy(Image.fromarray(arr).convert("RGB"), proxy_side))
            n += 1
        if start > 0:
            truncated = True  # frames exist before the window
        if total is not None:
            try:
                import math as _math

                t = float(total)
                # imageio reports inf for many MP4s (no index): that is
                # "unknown", never "not truncated" — the cap flag set
                # above must survive.
                if _math.isfinite(t):
                    truncated = truncated or int(t) > len(frames) + int(start * norm)
            except (TypeError, ValueError, OverflowError):
                pass
    finally:
        try:
            reader.close()
        except Exception:  # noqa: BLE001
            pass
    if not frames:
        raise ValueError(f"no frames: {path}")
    return frames, norm, truncated, start, source_duration


def _mp4_size_kw(meta: dict, max_side: int, kw: dict) -> None:
    """Add ffmpeg `size=` downscale like `_read_mp4` (in-place on kw)."""
    src = meta.get("size")
    if not (isinstance(src, (tuple, list)) and len(src) == 2):
        return
    try:
        sw, sh = int(src[0]), int(src[1])
        pw, ph = _proxy_dims(sw, sh, max_side)
    except (TypeError, ValueError):
        return
    if pw and ph and (pw, ph) != (sw, sh):
        kw["size"] = (pw, ph)


def read_mp4_indices(path: str | Path, indices, max_side: int = CLIP_PROXY_SIDE,
                     fps: int | None = None) -> list[Image.Image]:
    """Read selected proxy frames from one MP4 in a single FFmpeg pass.

    `indices` are non-negative source-frame indices (sorted unique inside);
    returned frames follow that sorted unique order and match the per-frame
    `_read_mp4` path byte for byte (same fps/size/_fit_proxy pipeline).
    """
    import imageio.v2 as iio2

    from app.video_io import _hidden_console

    idxs = sorted({int(i) for i in indices})
    if not idxs:
        return []
    meta = _probe_meta(Path(path)) or {}
    try:
        fps_v = int(fps) if fps is not None else _clamp_fps(meta.get("fps", 24))
    except (TypeError, ValueError):
        fps_v = 24
    norm = _clamp_fps(round(fps_v))
    expr = "eq(n\\,%s)" % ")+eq(n\\,".join(str(i) for i in idxs)
    kw: dict = {
        "output_params": [
            "-vf", f"fps={norm},select='{expr}'",
            "-fps_mode", "passthrough",
        ],
    }
    _mp4_size_kw(meta, max_side, kw)
    # No bare-reader fallback here: without the select filter a plain reader
    # would return the first N frames as if they were the requested indices.
    # Let the caller fall back to the proven per-frame path instead.
    with _hidden_console():
        reader = iio2.get_reader(str(path), **kw)
    frames: list[Image.Image] = []
    try:
        for arr in reader:
            frames.append(_fit_proxy(Image.fromarray(arr).convert("RGB"), max_side))
            if len(frames) >= len(idxs):
                break
    finally:
        try:
            reader.close()
        except Exception:  # noqa: BLE001
            pass
    return frames


def _iter_mp4_windows(path: Path, cap: int, proxy_side: int,
                      start: float, fps: float):
    """Windowed `_read_mp4` fallback that honors start/cap/fps/size."""
    produced = 0
    while produced < cap:
        want = min(CLIP_MAX_FRAMES, cap - produced)
        t = start + produced / max(1.0, float(fps or 24))
        try:
            batch, *_ = _read_mp4(path, want, proxy_side, t)
        except ValueError:
            break
        if not batch:
            break
        for frame in batch:
            if produced >= cap:
                return
            yield frame
            produced += 1
        if len(batch) < want:
            break


def iter_mp4_frames(path: str | Path, max_frames: int = LONG_MP4_MAX_FRAMES,
                    proxy_side: int = CLIP_PROXY_SIDE, start_s: float = 0.0):
    """Yield MP4 proxy frames from a single persistent imageio reader."""
    import imageio.v2 as iio2

    from app.video_io import _hidden_console

    p = Path(path)
    meta = _probe_meta(p) or {}
    try:
        fps = _clamp_fps(meta.get("fps", 24))
    except (TypeError, ValueError):
        fps = 24
    norm = _clamp_fps(round(fps))
    try:
        start = max(0.0, float(start_s or 0.0))
    except (TypeError, ValueError):
        start = 0.0
    cap = max(1, int(max_frames or LONG_MP4_MAX_FRAMES))
    kw: dict = {"output_params": ["-vf", f"fps={norm}"]}
    if start > 0:
        kw["input_params"] = ["-ss", f"{start:.3f}"]
    _mp4_size_kw(meta, proxy_side, kw)
    try:
        with _hidden_console():
            reader = iio2.get_reader(str(p), **kw)
    except Exception:  # noqa: BLE001 — preserve start/fps/size, not a bare reader
        yield from _iter_mp4_windows(p, cap, proxy_side, start, fps)
        return
    n = 0
    try:
        for arr in reader:
            if n >= cap:
                break
            yield _fit_proxy(Image.fromarray(arr).convert("RGB"), proxy_side)
            n += 1
    finally:
        try:
            reader.close()
        except Exception:  # noqa: BLE001
            pass


def import_clip(path: str | Path, max_frames: int = CLIP_MAX_FRAMES,
                proxy_side: int = CLIP_PROXY_SIDE,
                start_s: float = 0.0) -> tuple[list[Image.Image], dict]:
    """Import a short clip (session-only proxy frames + info).

    `start_s` is the in-point in seconds (fast input `-ss` for MP4,
    frame skip for GIF/WebP); clamped to the source duration, clean
    ValueError past the end. Returns (frames, info) with info {path,
    frames, fps, truncated, size, start_s, source_duration}.
    Raises VideoBackendMissing without the video extra,
    FileNotFoundError for missing paths, ValueError for bad ext/empty.
    """
    _require_clip_io()
    p = Path(path)
    if not p.is_file():
        raise FileNotFoundError(f"clip not found: {path}")
    ext = p.suffix.lower()
    if ext not in CLIP_EXTS:
        raise ValueError(f"clip must be {CLIP_EXTS}: {path}")
    try:
        start = max(0.0, float(start_s or 0.0))
    except (TypeError, ValueError):
        start = 0.0
    cap = max(1, min(CLIP_MAX_FRAMES, int(max_frames or CLIP_MAX_FRAMES)))
    side = max(64, min(1920, int(proxy_side or CLIP_PROXY_SIDE)))
    if ext in CLIP_ANIM_EXTS:
        frames, fps, truncated, start, duration = _read_anim_pil(p, cap, side, start)
    else:
        frames, fps, truncated, start, duration = _read_mp4(p, cap, side, start)
    info = {"path": str(p), "frames": len(frames), "fps": int(fps),
            "truncated": bool(truncated), "size": [frames[0].width, frames[0].height],
            "start_s": float(start), "source_duration": duration}
    return frames, info


def trim_clip(frames: list[Image.Image], start: int, end: int) -> list[Image.Image]:
    """Trim to the inclusive [start, end] range (clamped, deterministic)."""
    n = len(frames or [])
    if n == 0:
        raise ValueError("no frames")
    try:
        s = int(start)
    except (TypeError, ValueError):
        s = 0
    try:
        e = int(end)
    except (TypeError, ValueError):
        e = n - 1
    s = max(0, min(n - 1, s))
    e = max(0, min(n - 1, e))
    if s > e:
        raise ValueError(f"empty range: {start}-{end}")
    return list(frames[s:e + 1])


def clip_duration(frames: int, fps: int) -> float:
    """Derived clip length in seconds (frames / fps, preview math)."""
    return max(0.0, float(int(frames or 0)) / max(1, _clamp_fps(fps)))


def clip_full_length(path: str | Path, start_s: float = 0.0,
                     max_total: int = LONG_MP4_MAX_FRAMES) -> dict:
    """Plan a full-length export without decoding (header probe only).

    Returns {fps, source_duration, start_s, total_frames|None, capped}.
    `total_frames=None` means the header gave no duration (MP4 with
    unknown length): the iterator then decodes until exhausted or capped.
    GIF/WebP always know their frame count. Never raises for unknown
    lengths; errors only on missing path/bad ext/past-the-end start.
    """
    _require_clip_io()
    p = Path(path)
    if not p.is_file():
        raise FileNotFoundError(f"clip not found: {path}")
    ext = p.suffix.lower()
    if ext not in CLIP_EXTS:
        raise ValueError(f"clip must be {CLIP_EXTS}: {path}")
    try:
        start = max(0.0, float(start_s or 0.0))
    except (TypeError, ValueError):
        start = 0.0
    cap = max(1, min(LONG_MP4_MAX_FRAMES, int(max_total or LONG_MP4_MAX_FRAMES)))
    if ext in CLIP_ANIM_EXTS:
        total, fps, duration = _anim_info(p)
        if start >= duration:
            raise ValueError(f"start {start:.2f}s beyond clip length {duration:.2f}s: {path}")
        skip = min(total, int(start * fps))
        remaining = max(0, total - skip)
        n = min(remaining, cap)
        return {"fps": fps, "source_duration": duration, "start_s": start,
                "total_frames": n, "capped": remaining > n}
    meta = _probe_meta(p)
    try:
        fps = _clamp_fps(meta.get("fps", 24))
    except Exception:  # noqa: BLE001
        fps = 24
    duration: float | None = None
    try:
        import math as _math

        d = float(meta.get("duration") or 0.0)
        if d > 0 and _math.isfinite(d):
            duration = d
    except (TypeError, ValueError):
        duration = None
    if duration is not None:
        if start >= duration:
            raise ValueError(f"start {start:.2f}s beyond clip length {duration:.2f}s: {path}")
        import math as _math

        remaining = max(0, int(_math.floor((duration - start) * fps)))
        n = min(remaining, cap)
        return {"fps": fps, "source_duration": duration, "start_s": start,
                "total_frames": n, "capped": remaining > n}
    return {"fps": fps, "source_duration": None, "start_s": start,
            "total_frames": None, "capped": True}


def iter_source_frames(path: str | Path, start_s: float = 0.0,
                       max_total: int = LONG_MP4_MAX_FRAMES,
                       proxy_side: int = CLIP_PROXY_SIDE):
    """Yield source proxy frames across 120f windows (O(window) RAM).

    Stops at the source end or `max_total` (3600). Deterministic: window
    reads reuse the exact single-window code paths, so frames match
    `import_clip` byte for byte over the same range.
    """
    _require_clip_io()
    p = Path(path)
    if not p.is_file():
        raise FileNotFoundError(f"clip not found: {path}")
    ext = p.suffix.lower()
    if ext not in CLIP_EXTS:
        raise ValueError(f"clip must be {CLIP_EXTS}: {path}")
    try:
        start = max(0.0, float(start_s or 0.0))
    except (TypeError, ValueError):
        start = 0.0
    cap = max(1, min(LONG_MP4_MAX_FRAMES, int(max_total or LONG_MP4_MAX_FRAMES)))
    side = max(64, min(1920, int(proxy_side or CLIP_PROXY_SIDE)))
    produced = 0
    if ext in CLIP_ANIM_EXTS:
        _, fps, duration = _anim_info(p)
        if start >= duration:
            raise ValueError(f"start {start:.2f}s beyond clip length {duration:.2f}s: {path}")
        skip = min(int(_anim_info(p)[0]), int(start * fps))
        while produced < cap:
            want = min(CLIP_MAX_FRAMES, cap - produced)
            batch, _, _ = _read_anim_frames(p, skip + produced, want, side)
            if not batch:
                break
            for frame in batch:
                yield frame
                produced += 1
                if produced >= cap:
                    break
        return
    try:
        clip_full_length(p, start, cap)
    except ValueError:
        raise
    except Exception:  # noqa: BLE001
        pass
    try:
        for frame in iter_mp4_frames(
                p, max_frames=cap, proxy_side=side, start_s=start):
            if produced >= cap:
                break
            yield frame
            produced += 1
    except ValueError:
        return


__all__ = ["CLIP_MAX_FRAMES", "CLIP_PROXY_SIDE", "LONG_MP4_MAX_FRAMES",
           "import_clip", "trim_clip", "clip_duration",
           "clip_full_length", "iter_source_frames",
           "read_mp4_indices", "iter_mp4_frames",
           "_proxy_dims", "_fit_proxy",
           "_read_anim_frames", "_read_anim_pil", "_read_mp4"]
