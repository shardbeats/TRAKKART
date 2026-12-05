"""Clip mux group (SPLIT Task J): MP4 write, audio, mux, full-length.

Verbatim slice of `app/clip.py` (Fase C + long-clip MP4): the silent
clip writer, duration probes, the track-vs-clip note, the scratch-file
guard, the soundtrack mux (video copied, never re-encoded) and the
streaming full-length iterators (`iter_dither_trim_source`,
`iter_dither_source`, `write_clip_mp4_long`). No logic changed.
"""

from __future__ import annotations

from pathlib import Path

from app.clip_dither import _spec_for
from app.clip_read import (
    CLIP_PROXY_SIDE, LONG_MP4_MAX_FRAMES,
    clip_full_length, iter_source_frames,
)

#: Source MP4 size: native frames capped so the pipe never carries
#: absurd pixels (1920 covers 1080p; anything bigger downscales to it).
CLIP_SOURCE_SIDE = 1920
#: Clip MP4 quality presets (imageio 0-10 q, higher = bigger/sharper).
#: Balanced stays the default (what the estimator was calibrated at).
CLIP_QUALITY_Q = {"compact": 5, "balanced": 8, "high": 10}
CLIP_QUALITY_FACTOR = {5: 0.5, 8: 1.0, 10: 1.5}


def write_clip_mp4(frames_or_iter, out_path: str | Path,
                   fps: int = 24, quality: int = 8) -> Path:
    """Silent clip MP4 (software libx264-only, same writer as still MP4)."""
    from app.video_io import write_mp4, write_mp4_iter

    out = Path(out_path)
    q = max(0, min(10, int(quality)))
    if isinstance(frames_or_iter, list):
        return write_mp4(list(frames_or_iter), out, fps=fps, quality=q)
    wrote, _ = write_mp4_iter(frames_or_iter, out, fps=fps, quality=q)
    return wrote


def _mp4_duration(path: str | Path) -> float | None:
    """Duration in seconds from the video stream (None when unknown)."""
    try:
        import math

        import imageio.v2 as iio2

        from app.video_io import _hidden_console

        # get_reader starts ffmpeg (first frame pull), so it must run inside
        # the console shim too: the mux plan calls this under --windowed.
        with _hidden_console():
            reader = iio2.get_reader(str(path))
        with reader:
            d = float((reader.get_meta_data() or {}).get("duration") or 0.0)
        return d if d > 0 and math.isfinite(d) else None
    except Exception:  # noqa: BLE001
        return None


def audio_duration(path: str | Path) -> float | None:
    """Audio length in seconds via the bundled ffmpeg (`-i` header parse).

    Offline, no decode: `ffmpeg -i` prints `Duration: HH:MM:SS.xx` to
    stderr. None when the file is missing, unreadable or has no duration
    line (the mux path already fails clean on a bad track; the Export
    plan uses this only for the honest track-vs-clip note).
    """
    import re
    import subprocess

    p = Path(path)
    if not p.is_file():
        return None
    try:
        from imageio_ffmpeg import get_ffmpeg_exe

        exe = get_ffmpeg_exe()
    except Exception:  # noqa: BLE001
        return None
    from app.video_io import _popen_kwargs_hidden

    try:
        proc = subprocess.run([exe, "-i", str(p)], capture_output=True,
                              text=True, timeout=15,
                              **_popen_kwargs_hidden({}))
    except Exception:  # noqa: BLE001
        return None
    m = re.search(r"Duration:\s*(\d+):(\d+):([\d.]+)", proc.stderr or "")
    if not m:
        return None
    try:
        return int(m.group(1)) * 3600 + int(m.group(2)) * 60 + float(m.group(3))
    except (TypeError, ValueError):
        return None


def track_fit_note(track_s: float | None, video_s: float | None) -> str:
    """One-line track-vs-clip note for the Export plan ("" = nothing to say).

    A shorter track leaves silence at the end (never shortens the video);
    a longer one is cut at the clip end. Within 0.5s they match.
    """
    try:
        t = None if track_s is None else float(track_s)
        v = None if video_s is None else float(video_s)
    except (TypeError, ValueError):
        return ""
    import math as _math

    if t is None or not _math.isfinite(t) or t <= 0:
        return ""
    if v is None or not _math.isfinite(v) or v <= 0:
        return ""
    if abs(t - v) <= 0.5:
        return ""
    if t < v:
        return f"track {t:.1f}s vs clip {v:.1f}s → silence after the track ends"
    return f"track {t:.1f}s vs clip {v:.1f}s → cut at the clip end"


def _scratch_path(out: str | Path) -> Path:
    """Reserve a unique scratch file next to `out` (never clobbers a file).

    Encoders write the silent video / mux output to a temporary sibling
    before the final rename. A fixed `{stem}_silent.mp4` name could sit on
    a user file born in that folder; reserving the name atomically makes
    the "never overwrite" promise hold for the scratch step too.
    """
    import os
    import tempfile

    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(prefix=f".{out.stem}_", suffix=out.suffix,
                                dir=str(out.parent))
    os.close(fd)
    return Path(name)


def mux_soundtrack(silent_mp4: str | Path, audio_path: str | Path,
                   out_path: str | Path) -> Path:
    """Mux a chosen soundtrack (video copied, never re-encoded).

    `-c:v copy -c:a aac` keeps the libx264-only guarantee. The output is
    cut at the *video* duration (`-t`), so a track shorter than the clip
    no longer truncates the video (a 3s song used to turn a 10s clip
    into 3s) and a long track is cut at the clip end. `-af apad` was
    tried first: padding infinite silence with `-shortest` on a copied
    video stream **hangs** ffmpeg, so it is deliberately not used.
    Writes a unique scratch file and renames on success, so a failed mux
    never leaves a half-written export behind and never clobbers a
    same-named file already in the destination.
    """
    import subprocess

    from imageio_ffmpeg import get_ffmpeg_exe

    src = Path(silent_mp4)
    if not src.is_file():
        raise FileNotFoundError(f"silent mp4 not found: {silent_mp4}")
    track = Path(audio_path)
    if not track.is_file():
        raise FileNotFoundError(f"audio not found: {audio_path}")
    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    part = _scratch_path(out)
    duration = _mp4_duration(src)
    cmd = [get_ffmpeg_exe(), "-y", "-i", str(src), "-i", str(track),
           "-map", "0:v:0", "-map", "1:a:0",
           "-c:v", "copy", "-c:a", "aac"]
    if duration is not None:
        cmd += ["-t", f"{duration:.3f}"]
    else:
        cmd += ["-shortest"]
    cmd.append(str(part))
    from app.video_io import _popen_kwargs_hidden

    proc = subprocess.run(cmd, capture_output=True, text=True,
                          **_popen_kwargs_hidden({}))
    if proc.returncode != 0 or not part.is_file() or part.stat().st_size == 0:
        try:
            part.unlink(missing_ok=True)
        except OSError:
            pass
        raise RuntimeError(f"ffmpeg mux failed: {proc.stderr[-500:]}")
    try:
        out.unlink(missing_ok=True)
    except OSError:
        pass
    part.replace(out)
    return out


def iter_dither_trim_source(path: str | Path, preset, start_s: float,
                            skip: int, n: int,
                            proxy_side: int = CLIP_SOURCE_SIDE,
                            dpi: int = 300, envelopes=None):
    """Yield dithered trim frames re-decoded at `proxy_side` (streaming).

    The session holds 720p proxies; picking Source re-decodes the same
    trim window from the file at native size instead of upscaling proxy
    pixels. Seeds/progress match `iter_dither_clip` over the trim (t =
    i/(n-1)), so the look is identical, only sharper. Raises like the
    other iterators on bad input.
    """
    try:
        take = max(1, int(n))
        off = max(0, int(skip))
    except (TypeError, ValueError):
        raise ValueError(f"bad trim window: {skip}+{n}")
    import itertools as _it

    from app.pipeline import render_spec

    src = iter_source_frames(path, start_s, off + take, proxy_side)
    window = list(_it.islice(src, off, off + take))
    if not window:
        raise ValueError(f"no frames: {path}")
    total = len(window)
    for i, frame in enumerate(window):
        yield render_spec(frame.convert("RGB"),
                          _spec_for(preset, i, total, dpi, envelopes))


def iter_dither_source(path: str | Path, preset, start_s: float = 0.0,
                       max_total: int = LONG_MP4_MAX_FRAMES,
                       proxy_side: int = CLIP_PROXY_SIDE, dpi: int = 300,
                       envelopes=None, total_hint: int | None = None):
    """Yield dithered full-length frames (streaming, O(window) RAM).

    Global progress t = i/(n-1) drives seeds + envelopes exactly like
    `iter_dither_clip` would over the same range. `total_hint` (from
    `clip_full_length`) avoids a second probe; unknown lengths fall back
    to per-window progress (still deterministic, envelopes approximate).
    """
    from app.pipeline import render_spec

    n_hint = None
    try:
        if total_hint is not None and int(total_hint) > 0:
            n_hint = int(total_hint)
    except (TypeError, ValueError):
        n_hint = None
    if n_hint is None:
        try:
            plan = clip_full_length(path, start_s, max_total)
            n_hint = plan["total_frames"]
        except Exception:  # noqa: BLE001
            n_hint = None
    try:
        from app.envelopes import frame_values as _env_vals
        from app.envelopes import normalize_envelopes as _norm_env

        _env = _norm_env(envelopes)
    except Exception:  # noqa: BLE001
        _env = {}
    i = 0
    yielded = False
    for frame in iter_source_frames(path, start_s, max_total, proxy_side):
        # Unknown length: progress falls back to the running count (still
        # deterministic per run; envelopes approximate until the end).
        n = n_hint if n_hint else max(2, i + 1)
        progress = float(i) / max(1, n - 1) if n > 1 else 0.0
        spec = _spec_for(preset, i, max(2, n), dpi, None)
        if _env:
            try:
                _v = _env_vals(_env, progress,
                               {"motion_amount": 1.0,
                                "drift_amount": float(getattr(spec, "drift_amount", 0.0) or 0.0),
                                "grain": float(getattr(spec, "grain", 0.0) or 0.0)})
                spec.drift_amount = float(_v["drift_amount"])
                spec.grain = float(_v["grain"])
            except Exception:  # noqa: BLE001
                pass
        yield render_spec(frame.convert("RGB"), spec)
        yielded = True
        i += 1
    if not yielded:
        raise ValueError(f"no frames: {path}")


def write_clip_mp4_long(path: str | Path, out_path: str | Path, preset,
                        start_s: float = 0.0, fps: int = 24,
                        max_total: int = LONG_MP4_MAX_FRAMES,
                        proxy_side: int = CLIP_PROXY_SIDE, dpi: int = 300,
                        envelopes=None, quality: int = 8) -> tuple[Path, int]:
    """Full-length silent MP4 from the source file (streaming, O(window)).

    Returns (path, n_written). Same pixels as a full-RAM render over the
    same range (global seeds/progress), capped at 3600f.
    """
    from app.video_io import write_mp4_iter

    plan = clip_full_length(path, start_s, max_total)
    out = Path(out_path)
    total = plan["total_frames"]
    stream = iter_dither_source(path, preset, plan["start_s"], max_total,
                                proxy_side, dpi, envelopes, total)
    wrote, n = write_mp4_iter(
        stream, out,
        fps=int(plan["fps"] if fps is None else fps or plan["fps"]),
        quality=max(0, min(10, int(quality))))
    return wrote, n


__all__ = ["CLIP_SOURCE_SIDE", "CLIP_QUALITY_Q", "CLIP_QUALITY_FACTOR",
           "write_clip_mp4", "audio_duration", "track_fit_note",
           "mux_soundtrack",
           "iter_dither_trim_source", "iter_dither_source",
           "write_clip_mp4_long",
           "_mp4_duration", "_scratch_path"]
