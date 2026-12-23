"""Clip session with an on-disk proxy (CapCut model, beyond 120 frames).

`import_clip` (legacy) imports at most 120 proxy frames into RAM. A
session instead keeps only metadata plus a 720p proxy MP4 on disk:
the trim lives in absolute source-frame space, scrub/play read one
120-frame window at a time, and the Source export tier still
re-decodes the original file. Proxy generation is synchronous (the
caller shows a busy cursor) and lossy (CRF 28 preview proxy); any
proxy failure raises `ClipProxyError` so the caller can fall back to
the legacy import. GIF/WebP sessions are virtual (Pillow seeks by
frame already; transcoding them would lose pixels).
"""

from __future__ import annotations

import hashlib
import math
import subprocess
from dataclasses import dataclass
from pathlib import Path

from app.clip_probe import (
    CLIP_ANIM_EXTS, CLIP_EXTS, _anim_info, _clamp_fps, _probe_meta,
    _require_clip_io,
)
from app.clip_read import (
    CLIP_PROXY_SIDE, _proxy_dims, _read_anim_frames, _read_mp4,
)
from app.paths import get_clip_proxies_dir
from app.video_io import _ffmpeg_exe, _popen_kwargs_hidden

CLIP_PROXY_CRF = 28
CLIP_PROXY_PRESET = "veryfast"
CLIP_PROXY_MAX_BYTES = 2 * 1024 ** 3
CLIP_WINDOW_FRAMES = 120


class ClipProxyError(RuntimeError):
    """The on-disk proxy could not be built or probed (fallback signal)."""


@dataclass(frozen=True)
class ClipSession:
    """Open clip: source metadata + (optional) disk proxy. No frames held."""

    source_path: Path
    fps: int
    total_frames: int
    duration_s: float
    proxy_path: Path | None
    proxy_side: int
    source_duration_s: float | None
    is_proxy: bool

    @property
    def read_path(self) -> Path:
        """File session reads come from: the proxy, else the source."""
        return self.proxy_path or self.source_path


def _finite_positive(value) -> float | None:
    try:
        d = float(value or 0.0)
    except (TypeError, ValueError):
        return None
    return d if d > 0 and math.isfinite(d) else None


def proxy_cache_path(source, proxy_side, fps, cache_dir=None) -> Path:
    """Cache file for a source: hash of path|size|mtime|side|fps."""
    p = Path(source)
    st = p.stat()
    key = f"{p.resolve()}|{st.st_size}|{st.st_mtime_ns}|{int(proxy_side)}|{int(fps)}"
    digest = hashlib.sha256(key.encode("utf-8")).hexdigest()[:16]
    base = Path(cache_dir) if cache_dir is not None else get_clip_proxies_dir()
    return base / f"{digest}.mp4"


def _scale_filter(source, proxy_side: int) -> str:
    """ffmpeg scale args: probed dims when known, quoted expression else."""
    meta = _probe_meta(source) or {}
    src = meta.get("source_size") or meta.get("size")
    if isinstance(src, (tuple, list)) and len(src) == 2:
        try:
            pw, ph = _proxy_dims(int(src[0]), int(src[1]), proxy_side)
        except (TypeError, ValueError):
            pw = ph = 0
        if pw and ph:
            ew = max(2, pw // 2 * 2) if pw != int(src[0]) else max(2, pw - (pw % 2))
            eh = max(2, ph // 2 * 2) if ph != int(src[1]) else max(2, ph - (ph % 2))
            return f"scale={ew}:{eh}"
    side = int(proxy_side)
    return (f"scale='if(gt(iw,ih),min({side},iw),-2)'"
            f":'if(gt(iw,ih),-2,min({side},ih))'")


def build_proxy(source, dest, proxy_side, fps) -> Path:
    """Encode the preview proxy to `dest` via a `.part` file + rename.

    Raises ClipProxyError on any failure; a partial file is never
    accepted as a proxy.
    """
    exe = _ffmpeg_exe()
    src = Path(source)
    out = Path(dest)
    if not exe or not src.is_file():
        raise ClipProxyError(f"cannot build proxy for: {source}")
    out.parent.mkdir(parents=True, exist_ok=True)
    part = out.with_name(out.stem + ".part.mp4")
    vf = f"fps={int(fps)},{_scale_filter(src, int(proxy_side))}"
    cmd = [exe, "-y", "-hide_banner", "-loglevel", "error",
           "-i", str(src), "-vf", vf, "-an",
           "-c:v", "libx264", "-preset", CLIP_PROXY_PRESET,
           "-crf", str(CLIP_PROXY_CRF), "-pix_fmt", "yuv420p", str(part)]
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True,
                              **_popen_kwargs_hidden({}))
    except Exception as e:  # noqa: BLE001 — any spawn failure is a proxy failure
        part.unlink(missing_ok=True)
        raise ClipProxyError(f"proxy encode failed: {e}") from e
    if proc.returncode != 0 or not part.is_file() or part.stat().st_size == 0:
        part.unlink(missing_ok=True)
        err = (proc.stderr or "")[-300:]
        raise ClipProxyError(f"proxy encode failed: {err}")
    part.replace(out)
    return out


def _probe_total(path, fps: int) -> tuple[int, float, int] | None:
    """(total_frames, duration_s, fps) from a header probe, or None."""
    meta = _probe_meta(path) or {}
    duration = _finite_positive(meta.get("duration"))
    if duration is None:
        return None
    real_fps = _clamp_fps(meta.get("fps", fps))
    total = int(math.floor(duration * real_fps))
    if total < 1:
        return None
    return total, duration, real_fps


def prune_clip_proxies(cache_dir, max_bytes: int = CLIP_PROXY_MAX_BYTES) -> int:
    """Evict oldest proxy files (by mtime) until under `max_bytes`."""
    base = Path(cache_dir) if cache_dir is not None else get_clip_proxies_dir()
    if not base.is_dir():
        return 0
    files = sorted((p for p in base.glob("*.mp4") if p.is_file()),
                   key=lambda p: p.stat().st_mtime)
    total = sum(p.stat().st_size for p in files)
    removed = 0
    for p in files:
        if total <= int(max_bytes):
            break
        try:
            size = p.stat().st_size
            p.unlink()
        except OSError:
            continue
        total -= size
        removed += 1
    return removed


def open_clip_session(path, proxy_side: int = CLIP_PROXY_SIDE,
                      cache_dir=None) -> ClipSession:
    """Open a clip session (disk proxy for video, virtual for GIF/WebP).

    Raises like `import_clip` for missing/bad files and the missing
    backend; raises ClipProxyError when the proxy cannot be built or
    probed (the caller falls back to the legacy import).
    """
    _require_clip_io()
    p = Path(path)
    if not p.is_file():
        raise FileNotFoundError(f"clip not found: {path}")
    ext = p.suffix.lower()
    if ext not in CLIP_EXTS:
        raise ValueError(f"clip must be {CLIP_EXTS}: {path}")
    side = max(64, min(1920, int(proxy_side or CLIP_PROXY_SIDE)))
    if ext in CLIP_ANIM_EXTS:
        total, fps, duration = _anim_info(p)
        return ClipSession(source_path=p, fps=int(fps),
                           total_frames=int(total), duration_s=float(duration),
                           proxy_path=None, proxy_side=side,
                           source_duration_s=float(duration), is_proxy=False)
    meta = _probe_meta(p) or {}
    fps = _clamp_fps(meta.get("fps", 24))
    source_duration = _finite_positive(meta.get("duration"))
    dest = proxy_cache_path(p, side, fps, cache_dir=cache_dir)
    if not (dest.is_file() and dest.stat().st_size > 0):
        build_proxy(p, dest, side, fps)
        try:
            prune_clip_proxies(dest.parent)
        except OSError:
            pass
    probed = _probe_total(dest, fps)
    if probed is None:
        dest.unlink(missing_ok=True)  # never cache an unprobable proxy
        raise ClipProxyError(f"proxy has no duration/fps: {dest}")
    total, duration, real_fps = probed
    return ClipSession(source_path=p, fps=int(real_fps),
                       total_frames=int(total), duration_s=float(duration),
                       proxy_path=dest, proxy_side=side,
                       source_duration_s=source_duration, is_proxy=True)


def _clamp_index(session: ClipSession, idx: int) -> int:
    return max(0, min(session.total_frames - 1, int(idx)))


def session_window(session: ClipSession, start: int,
                   n: int = CLIP_WINDOW_FRAMES) -> list:
    """Up to `n` frames from absolute `start` (clamped at both ends)."""
    if session.total_frames < 1:
        return []
    s = _clamp_index(session, start)
    want = max(1, min(int(n), session.total_frames - s))
    if not session.is_proxy:
        frames, _, _ = _read_anim_frames(session.read_path, s, want,
                                         session.proxy_side)
        return frames
    t = s / max(1, session.fps)
    frames, *_ = _read_mp4(session.read_path, want, session.proxy_side, t)
    return frames


def session_frame(session: ClipSession, idx: int):
    """Single frame at absolute `idx` (clamped to the session range)."""
    i = _clamp_index(session, idx)
    frames = session_window(session, i, 1)
    if frames:
        return frames[0]
    return session_window(session, session.total_frames - 1, 1)[0]


def session_frames_at(session: ClipSession, indices) -> list:
    """Frames at absolute `indices` (the filmstrip sampling path).

    Proxy sessions read all requested unique indices in one FFmpeg pass and
    rebuild the caller's order (duplicates/clamps preserved). Non-proxy
    (GIF/WebP) keeps the per-frame Pillow seek path.
    """
    if session.total_frames < 1:
        return []
    idxs = list(indices)
    if not idxs:
        return []
    clamped = [_clamp_index(session, i) for i in idxs]
    if not session.is_proxy:
        return [session_frame(session, i) for i in clamped]
    from app.clip_read import read_mp4_indices

    unique = sorted(set(clamped))
    try:
        frames = read_mp4_indices(session.read_path, unique,
                                  session.proxy_side, session.fps)
    except Exception:  # noqa: BLE001 — fallback to proven per-frame path
        frames = []
    if len(frames) == len(unique):
        by_idx = dict(zip(unique, frames))
        return [by_idx[i] for i in clamped]
    return [session_frame(session, i) for i in clamped]


def iter_session_frames(session: ClipSession, start: int, end_inclusive: int):
    """Yield frames over the absolute inclusive range, window by window."""
    if session.total_frames < 1:
        return
    s = _clamp_index(session, start)
    e = _clamp_index(session, end_inclusive)
    if s > e:
        return
    pos = s
    while pos <= e:
        batch = session_window(session, pos,
                               min(CLIP_WINDOW_FRAMES, e - pos + 1))
        if not batch:
            break
        yield from batch
        pos += len(batch)


__all__ = ["CLIP_PROXY_CRF", "CLIP_PROXY_PRESET", "CLIP_PROXY_MAX_BYTES",
           "CLIP_WINDOW_FRAMES", "ClipProxyError", "ClipSession",
           "open_clip_session", "build_proxy", "proxy_cache_path",
           "prune_clip_proxies", "session_window", "session_frame",
           "session_frames_at", "iter_session_frames"]
