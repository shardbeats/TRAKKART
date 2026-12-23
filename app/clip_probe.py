"""Clip probe group (SPLIT Task J): backend gate, header probes, dims.

Verbatim slice of `app/clip.py`: entry-point gate (`has_clip_io` /
`_require_clip_io`), fps clamp, GIF/WebP header probe (`_anim_info`),
ffmpeg header probe (`_probe_meta`), native dims (`source_dims`) and
the container/animation extension constants. No logic changed.
"""

from __future__ import annotations

from pathlib import Path

from PIL import Image

from app.video_io import VideoBackendMissing, has_video

#: Video containers go through imageio-ffmpeg (any container it reads
#: frames from); animations go through Pillow (no ffmpeg decode).
CLIP_VIDEO_EXTS = (".mp4", ".mov", ".mkv", ".avi", ".m4v", ".webm")
CLIP_ANIM_EXTS = (".gif", ".webp")
CLIP_EXTS = CLIP_VIDEO_EXTS + CLIP_ANIM_EXTS

MIN_CLIP_FPS = 2
MAX_CLIP_FPS = 60


def has_clip_io() -> bool:
    """True when clip import is available (same video backend as MP4)."""
    return bool(has_video())


def _require_clip_io() -> None:
    # Gate through the `app.clip` facade (deferred: this module loads
    # before the facade finishes): tests patch `app.clip.has_clip_io`,
    # and the pre-split module honored that patch.
    from app.clip import has_clip_io as _gate

    if not _gate():
        raise VideoBackendMissing()


def _clamp_fps(fps) -> int:
    try:
        return max(MIN_CLIP_FPS, min(MAX_CLIP_FPS, int(round(float(fps)))))
    except (TypeError, ValueError):
        return 24


def _anim_info(path: Path) -> tuple[int, int, float]:
    """GIF/WebP header: (total_frames, fps, source_duration), no decode."""
    with Image.open(path) as im:
        total = int(getattr(im, "n_frames", 1) or 1)
        try:
            dur = float(im.info.get("duration", 125) or 125)
            fps = _clamp_fps(1000.0 / max(1.0, dur))
        except (AttributeError, TypeError, ValueError):
            fps = 8
    return total, fps, total / max(1, fps)


_PROBE_CACHE: dict[tuple, dict] = {}
_PROBE_CACHE_MAX = 32


def _probe_cache_key(path: Path):
    try:
        p = Path(path).resolve()
        st = p.stat()
        return (str(p), int(st.st_size), int(st.st_mtime_ns))
    except OSError:
        return None


def _probe_meta(path: Path) -> dict:
    """Cheap metadata probe (ffmpeg parses the header, no frame decode).

    Results are cached by (resolved path, size, mtime_ns) so the header
    probe runs once per unchanged file instead of once per reader/plan.
    """
    import imageio.v2 as iio2

    from app.video_io import _hidden_console

    key = _probe_cache_key(path)
    if key is not None:
        hit = _PROBE_CACHE.get(key)
        if hit is not None:
            return dict(hit)
    try:
        # imageio starts ffmpeg inside get_reader; the --windowed exe must
        # not flash a console there (same shim as the video writers).
        with _hidden_console():
            probe = iio2.get_reader(str(path))
    except Exception:  # noqa: BLE001
        return {}
    try:
        with _hidden_console():
            meta = dict(probe.get_meta_data() or {})
            if key is not None:
                if len(_PROBE_CACHE) >= _PROBE_CACHE_MAX:
                    _PROBE_CACHE.pop(next(iter(_PROBE_CACHE)))
                _PROBE_CACHE[key] = dict(meta)
            return meta
    except Exception:  # noqa: BLE001
        return {}
    finally:
        try:
            probe.close()
        except Exception:  # noqa: BLE001
            pass


def source_dims(path: str | Path) -> tuple[int, int] | None:
    """Native source dims (w, h) without decoding frames (None unknown).

    GIF/WebP via Pillow header; containers via the ffmpeg header probe
    (`source_size` first, `size` fallback). Never raises (plan-only).
    """
    try:
        p = Path(path)
    except Exception:  # noqa: BLE001
        return None
    try:
        if not p.is_file():
            return None
    except Exception:  # noqa: BLE001
        return None
    try:
        if p.suffix.lower() in CLIP_ANIM_EXTS:
            from PIL import Image as _Img

            with _Img.open(p) as im:
                w, h = int(im.width), int(im.height)
            return (w, h) if w > 0 and h > 0 else None
        meta = _probe_meta(p)
        for key in ("source_size", "size"):
            try:
                w, h = meta.get(key)
                w, h = int(w), int(h)
                if w > 0 and h > 0:
                    return (w, h)
            except (TypeError, ValueError):
                continue
    except Exception:  # noqa: BLE001
        return None
    return None


__all__ = ["CLIP_EXTS", "CLIP_VIDEO_EXTS", "CLIP_ANIM_EXTS",
           "MIN_CLIP_FPS", "MAX_CLIP_FPS",
           "VideoBackendMissing", "has_clip_io",
           "_require_clip_io", "_clamp_fps", "_anim_info",
           "_probe_meta", "source_dims"]
