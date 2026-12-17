"""TRAKKART video I/O (ships in the bundle since v1).

MP4 export of still-based animation via imageio + imageio-ffmpeg. The
default encoder is libx264 (software) — byte-identical to the historical
output. An opt-in hardware encoder (F3: `hw_encode=True`) is probed with
a real 1-frame encode before use and falls back to libx264 whenever the
bundled ffmpeg lists it but the machine cannot run it (no GPU/driver).
A dev install without them still works: every entry point checks
`has_video()` first and raises `VideoBackendMissing` with install
instructions instead of an ImportError traceback.
"""

from __future__ import annotations

import subprocess
import sys
import threading
from contextlib import contextmanager
from pathlib import Path

from PIL import Image

MIN_MP4_FPS = 2
MAX_MP4_FPS = 60

#: subprocess.CREATE_NO_WINDOW (kept literal so non-Windows imports work).
_CREATE_NO_WINDOW = 0x08000000

#: Serializes the temporary subprocess.Popen shim across threads.
_POPEN_LOCK = threading.RLock()


def _popen_kwargs_hidden(kwargs: dict | None = None) -> dict:
    """Copy of `kwargs` that hides the console window on Windows.

    On other platforms `kwargs` is returned unchanged (as a copy).
    """
    kw = dict(kwargs or {})
    if sys.platform == "win32":
        kw["creationflags"] = kw.get("creationflags", 0) | _CREATE_NO_WINDOW
    return kw


@contextmanager
def _hidden_console():
    """Make ffmpeg subprocesses spawned inside the block console-free.

    imageio-ffmpeg (0.6) calls bare `subprocess.Popen` and exposes no
    creationflags hook, so a PyInstaller --windowed build can flash a
    console window while exporting. Patching the module attribute is
    process-global: the RLock serializes concurrent users and `finally`
    always restores the previous object (monkeypatch-safe).
    """
    if sys.platform != "win32":
        yield
        return
    with _POPEN_LOCK:
        original = subprocess.Popen

        def _popen(*args, **kwargs):
            return original(*args, **_popen_kwargs_hidden(kwargs))

        subprocess.Popen = _popen
        try:
            yield
        finally:
            subprocess.Popen = original


class VideoBackendMissing(RuntimeError):
    """Raised when video I/O is requested without the video backend."""

    def __init__(self) -> None:
        super().__init__(
            "Video support needs imageio + imageio-ffmpeg: "
            "pip install -r requirements.txt"
        )


def has_video() -> bool:
    """True if imageio + a real ffmpeg binary are available. No network."""
    try:
        import imageio  # noqa: F401
        import imageio_ffmpeg
    except ImportError:
        return False
    try:
        exe = imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:  # noqa: BLE001 — binary missing/broken must be "no backend"
        return False
    return bool(exe) and Path(str(exe)).is_file()


def _require_video() -> None:
    if not has_video():
        raise VideoBackendMissing()


#: Hardware H.264 encoders in preference order (Windows/GPU vendors).
HW_ENCODERS = ("h264_nvenc", "h264_qsv", "h264_amf")

#: (listed encoders, {(encoder, quality): probed_ok}) process caches.
_HW_CACHE: dict = {"listed": None, "probed": {}}


def reset_hw_cache() -> None:
    """Forget listed/probed encoder results (tests, backend changes)."""
    _HW_CACHE["listed"] = None
    _HW_CACHE["probed"] = {}


def _ffmpeg_exe() -> str | None:
    try:
        import imageio_ffmpeg

        exe = str(imageio_ffmpeg.get_ffmpeg_exe())
    except Exception:  # noqa: BLE001 — same "no backend" policy as has_video
        return None
    return exe if Path(exe).is_file() else None


def _listed_hw_encoders() -> tuple[str, ...]:
    """HW encoders the bundled ffmpeg *lists* (says nothing about GPUs)."""
    exe = _ffmpeg_exe()
    if not exe:
        return ()
    try:
        proc = subprocess.run(
            [exe, "-hide_banner", "-encoders"],
            capture_output=True, text=True, timeout=15,
            **_popen_kwargs_hidden({}))
    except Exception:  # noqa: BLE001 — probe failure means no HW option
        return ()
    found = set()
    for line in (proc.stdout or "").splitlines():
        parts = line.split()
        if len(parts) >= 2 and parts[1] in HW_ENCODERS:
            found.add(parts[1])
    return tuple(e for e in HW_ENCODERS if e in found)


def available_hw_encoders() -> tuple[str, ...]:
    """Cached `_listed_hw_encoders` (one ffmpeg call per process)."""
    if _HW_CACHE["listed"] is None:
        _HW_CACHE["listed"] = _listed_hw_encoders()
    return _HW_CACHE["listed"]


def _hw_cq(quality: int) -> int:
    """imageio 0-10 quality -> constant-quality scale ~1..51 (1 = best)."""
    q = max(0, min(10, int(quality)))
    return max(1, min(51, int((1 - q / 10.0) * 51)))


def _hw_params(encoder: str, quality: int) -> list[str]:
    """ffmpeg output params for a constant-quality HW encode."""
    cq = str(_hw_cq(quality))
    if encoder == "h264_nvenc":
        return ["-preset", "p4", "-cq", cq, "-b:v", "0"]
    if encoder == "h264_qsv":
        return ["-preset", "medium", "-global_quality", cq]
    if encoder == "h264_amf":
        return ["-quality", "speed", "-rc", "cqp", "-qp", cq]
    return ["-qscale:v", cq]


def _probe_hw_encoder(encoder: str, quality: int,
                      size: tuple[int, int] | None = None) -> bool:
    """Real 1-frame encode: listed encoders still fail without a GPU.

    Cached per (encoder, quality, size); any failure (nonzero exit,
    empty file, timeout) means "not usable here" and the caller falls
    back to libx264 before touching the user's frames. The probe runs
    at the real frame size when known: NVENC rejects frames below its
    minimum dimension even when the encoder itself works.
    """
    w, h = (256, 256) if size is None else (max(2, int(size[0]) // 2 * 2),
                                            max(2, int(size[1]) // 2 * 2))
    key = (str(encoder), int(quality), (w, h))
    probed = _HW_CACHE["probed"]
    if key in probed:
        return probed[key]
    ok = False
    exe = _ffmpeg_exe()
    if exe:
        import tempfile

        tmp = None
        try:
            with tempfile.NamedTemporaryFile(
                    suffix=".mp4", delete=False) as fh:
                tmp = Path(fh.name)
            cmd = [exe, "-y", "-hide_banner", "-loglevel", "error",
                   "-f", "lavfi", "-i", f"color=c=black:s={w}x{h}:d=0.04",
                   "-frames:v", "1", "-c:v", str(encoder),
                   *_hw_params(str(encoder), int(quality)),
                   "-pix_fmt", "yuv420p", str(tmp)]
            proc = subprocess.run(
                cmd, capture_output=True, text=True, timeout=30,
                **_popen_kwargs_hidden({}))
            ok = proc.returncode == 0 and tmp.is_file() and tmp.stat().st_size > 0
        except Exception:  # noqa: BLE001 — every probe failure is a "no"
            ok = False
        finally:
            if tmp is not None:
                try:
                    tmp.unlink(missing_ok=True)
                except OSError:
                    pass
    probed[key] = ok
    return ok


def detect_hw_encoder(hw_encode: bool, quality: int = 8,
                      size: tuple[int, int] | None = None) -> str | None:
    """First listed HW encoder that really encodes here, else None.

    `hw_encode=False` (the default) never probes: libx264 stays the
    historical byte-identical path. `size` is the real frame size when
    known (NVENC rejects sub-minimum frames even on a working GPU).
    """
    if not hw_encode:
        return None
    for enc in available_hw_encoders():
        if _probe_hw_encoder(enc, int(quality), size):
            return enc
    return None


def _note(notes: list | None, text: str) -> None:
    if notes is not None:
        try:
            notes.append(text)
        except Exception:  # noqa: BLE001 — notes must never break an export
            pass


def _resolve_encode(hw_encode: bool, quality: int,
                    notes: list | None,
                    size: tuple[int, int] | None = None
                    ) -> tuple[str, int | None, list[str]]:
    """(codec, imageio quality, ffmpeg_params) for one MP4 write."""
    params = ["-movflags", "+faststart"]
    enc = detect_hw_encoder(bool(hw_encode), int(quality), size)
    if enc:
        _note(notes, f"MP4: hardware encoder {enc}")
        return enc, None, _hw_params(enc, int(quality)) + params
    if hw_encode:
        _note(notes, "MP4: hardware encoder unavailable, software H.264")
    return "libx264", int(quality), params


def write_mp4(frames: list[Image.Image], path: str | Path, fps: int = 24,
              quality: int = 8, hw_encode: bool = False,
              notes: list | None = None) -> Path:
    """Write RGB frames to MP4 (H.264 via imageio-ffmpeg).

    `hw_encode=True` opts into a probed hardware encoder; if that encode
    still fails, the (retained) frame list is rewritten with libx264.
    Default (`hw_encode=False`) is the historical libx264 call, unchanged.
    """
    _require_video()
    import imageio.v3 as iio
    import numpy as np

    if not frames:
        raise ValueError("no frames")
    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)
    fps = max(MIN_MP4_FPS, min(MAX_MP4_FPS, int(fps)))
    q = max(0, min(10, int(quality)))
    arr = [np.asarray(f.convert("RGB"), dtype=np.uint8) for f in frames]
    size = tuple(frames[0].size) if frames else None
    codec, iq, params = _resolve_encode(bool(hw_encode), q, notes, size)

    def _write(cdc: str, iqv, prm: list[str]) -> None:
        # No explicit -pix_fmt: imageio adds yuv420p itself (passing it
        # twice only spams ffmpeg's "Multiple -pix_fmt" warning).
        with _hidden_console():
            iio.imwrite(str(out), arr, fps=fps, codec=cdc, quality=iqv,
                        macro_block_size=2, ffmpeg_params=prm)

    def _hw_failed() -> bool:
        # imageio/ffmpeg can fail silently (0-byte file, no exception).
        try:
            return not (out.is_file() and out.stat().st_size > 0)
        except OSError:
            return True

    try:
        _write(codec, iq, params)
        if codec != "libx264" and _hw_failed():
            raise RuntimeError("hardware encoder produced no output")
    except Exception:  # noqa: BLE001 — HW failure retries on software
        if codec == "libx264":
            raise
        _note(notes, "MP4: hardware encode failed, software H.264 fallback")
        _write("libx264", q, ["-movflags", "+faststart"])
    return out


def write_mp4_iter(frame_iter, path: str | Path, fps: int = 24,
                   quality: int = 8, hw_encode: bool = False,
                   notes: list | None = None) -> tuple[Path, int]:
    """Stream frames to MP4 without holding the list in RAM (O(1) memory).

    `frame_iter` yields PIL images. Returns (path, n_written). Lets
    long hold-heavy dissolve/morph clips export on full-doc canvas:
    3600 frames stream at ~27MB where a list would need ~38GB at 3000px.
    `quality` is the imageio 0-10 q (higher = bigger = sharper grain).

    `hw_encode=True` probes the encoder *before* the iterator is
    consumed (a stream cannot be rewound for a retry), so an unusable
    GPU encoder falls back to libx264 up front instead of mid-clip.
    """
    _require_video()
    import imageio.v2 as iio2
    import numpy as np

    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)
    fps = max(MIN_MP4_FPS, min(MAX_MP4_FPS, int(fps)))
    q = max(0, min(10, int(quality)))
    # Peek the first real frame so the HW probe runs at the actual size
    # (NVENC rejects sub-minimum frames); a stream cannot be rewound.
    _it = iter(frame_iter)
    _first = None
    for _f in _it:
        if _f is not None:
            _first = _f
            break
    _size = tuple(_first.size) if _first is not None else None
    codec, iq, params = _resolve_encode(bool(hw_encode), q, notes, _size)

    def _chained():
        if _first is not None:
            yield _first
        yield from _it

    n = 0
    with _hidden_console():
        writer = iio2.get_writer(str(out), fps=fps, codec=codec, quality=iq,
                                 macro_block_size=2,
                                 ffmpeg_params=params)
    try:
        for frame in _chained():
            if frame is None:
                continue
            arr = np.asarray(frame.convert("RGB"), dtype=np.uint8)
            if n == 0:
                # imageio starts ffmpeg on the first append, so only that
                # call (and close) needs the hidden-console shim; keeping
                # the global patch narrow avoids blocking other threads.
                with _hidden_console():
                    writer.append_data(arr)
            else:
                writer.append_data(arr)
            n += 1
            # Defensive: never write past the 60s cap even if the caller
            # mis-plans (3600 = 60s * 60fps).
            if n >= 3600:
                break
    finally:
        with _hidden_console():
            try:
                writer.close()
            except Exception:  # noqa: BLE001
                pass
    if n == 0:
        raise ValueError("no frames")
    if codec != "libx264":
        # No retry possible (stream consumed): surface a silent HW
        # failure (0-byte file) loudly instead of reporting success.
        try:
            empty = out.is_file() and out.stat().st_size == 0
        except OSError:
            empty = False
        if empty:
            _note(notes, "MP4: hardware encode produced no output")
            raise RuntimeError("hardware encoder produced no output")
    return out, n


__all__ = [
    "HW_ENCODERS",
    "VideoBackendMissing",
    "available_hw_encoders",
    "detect_hw_encoder",
    "has_video",
    "reset_hw_cache",
    "write_mp4",
    "write_mp4_iter",
]
