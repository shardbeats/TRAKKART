"""TRAKKART video I/O (ships in the bundle since v1).

MP4 export of still-based animation via imageio + imageio-ffmpeg (H.264
software, libx264 — single encoder by design, no hardware probing).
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


def write_mp4(frames: list[Image.Image], path: str | Path, fps: int = 24,
              quality: int = 8) -> Path:
    """Write RGB frames to MP4 (H.264 software via imageio-ffmpeg)."""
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
    # No explicit -pix_fmt: imageio adds yuv420p itself (passing it twice
    # only spams ffmpeg's "Multiple -pix_fmt options specified" warning).
    with _hidden_console():
        iio.imwrite(str(out), arr, fps=fps, codec="libx264", quality=q,
                    macro_block_size=2,
                    ffmpeg_params=["-movflags", "+faststart"])
    return out


def write_mp4_iter(frame_iter, path: str | Path, fps: int = 24,
                   quality: int = 8) -> tuple[Path, int]:
    """Stream frames to MP4 without holding the list in RAM (O(1) memory).

    `frame_iter` yields PIL images. Returns (path, n_written). Lets
    long hold-heavy dissolve/morph clips export on full-doc canvas:
    3600 frames stream at ~27MB where a list would need ~38GB at 3000px.
    `quality` is the imageio 0-10 q (higher = bigger = sharper grain).
    """
    _require_video()
    import imageio.v2 as iio2
    import numpy as np

    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)
    fps = max(MIN_MP4_FPS, min(MAX_MP4_FPS, int(fps)))
    q = max(0, min(10, int(quality)))
    n = 0
    with _hidden_console():
        writer = iio2.get_writer(str(out), fps=fps, codec="libx264", quality=q,
                                 macro_block_size=2,
                                 ffmpeg_params=["-movflags", "+faststart"])
    try:
        for frame in frame_iter:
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
    return out, n


__all__ = [
    "VideoBackendMissing",
    "has_video",
    "write_mp4",
    "write_mp4_iter",
]
