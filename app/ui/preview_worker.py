"""TRAKKART preview worker: renders off the GUI thread.

Only the LATEST token is applied; stale renders are discarded.
"""

from __future__ import annotations

import threading

from PIL import Image
from PySide6.QtCore import Signal

from app.ui.base_worker import WorkerBase

PREVIEW_LONG_SIDE = 640


def _copy_morph(morph_src):
    """Deep-ish copy of morph extras (PIL images or {img,...} entries)."""
    if isinstance(morph_src, list):
        out = []
        for m in morph_src:
            if isinstance(m, dict):
                img = m.get("img")
                if img is None:
                    continue
                out.append({**m, "img": img.copy()})
            elif m is not None:
                try:
                    out.append(m.copy())
                except Exception:  # noqa: BLE001
                    pass
        return out or None
    if morph_src is None:
        return None
    try:
        return morph_src.copy()
    except Exception:  # noqa: BLE001
        return morph_src


def preview_params(img: Image.Image, params: dict, max_side: int = PREVIEW_LONG_SIDE) -> tuple[Image.Image, int]:
    """Return (downscaled image, effective pixel) keeping relative size."""
    from app.services.render_service import compensate_preview_params, downscale_for_preview

    small, f = downscale_for_preview(img, max_side)
    return small, int(compensate_preview_params(dict(params), f).get("pixel_size", 1))


class PreviewWorker(WorkerBase):
    finished_ok = Signal(object, object, int)  # QImage, PIL, token
    finished_err = Signal(str, int)

    def __init__(self, src: Image.Image, params: dict, token: int, parent=None,
                 *, full: bool = False, target: tuple[int, int] | None = None,
                 max_side: int = PREVIEW_LONG_SIDE, silent: bool = False,
                 draft: bool = False) -> None:
        super().__init__(parent)
        self.src = src
        self.params = dict(params)
        self.token = int(token)
        self.full = bool(full)
        self.target = target
        self.max_side = int(max_side)
        self.silent = bool(silent)
        self.draft = bool(draft)

    def work(self) -> None:
        from app.ui.qt_image import pil_to_qimage_cached

        params = dict(self.params)
        max_side = self.max_side
        if self.draft and not self.full:
            # H2 interaction tier: capped side/grids; the idle refine that
            # follows lands the full-quality document render.
            from app.services.render_service import draft_preview_params

            params, max_side = draft_preview_params(params, max_side)
        try:
            if self.full:
                from app import gpu as _gpu

                try:
                    out = _gpu.render_full_kwargs(self.src, dict(params))
                except Exception:  # noqa: BLE001
                    from app.pipeline import render as _render

                    out = _render(self.src, **params)
                from app.services.render_service import fit_preview_target

                out = fit_preview_target(out, self.target)
            else:
                from app import gpu as _gpu

                out, _backend = _gpu.render_kwargs_or_cpu(
                    self.src, dict(params), max_side=max_side)
        except Exception:  # noqa: BLE001
            from app.pipeline import render as _render
            from app.services.render_service import (
                compensate_preview_params,
                downscale_for_preview,
            )

            small, f = downscale_for_preview(self.src, max_side=max_side)
            p = compensate_preview_params(dict(params), f)
            out = _render(small, **p)
        rgb = out.convert("RGB")
        self.finished_ok.emit(pil_to_qimage_cached(rgb), rgb.copy(), self.token)

    def _report_error(self, exc: Exception) -> None:
        if self.silent:
            # The refine slot reports on the GUI side: an error must never
            # surface the retry UI, the proxy on screen is still valid.
            self.finished_err.emit(str(exc) or type(exc).__name__, self.token)
            return
        from app.log import report_error

        rid = report_error("still preview", exc,
                           {"max_side": self.max_side, "full": self.full,
                            "target": self.target})
        self.finished_err.emit(f"[{rid}] {exc}" or type(exc).__name__, self.token)


class VideoWorker(WorkerBase):
    """Full-canvas video preview: N frames in thread, no freeze.
    Uses gif_frames() with max_side=video_size (default 1200). Only the
    latest token is applied; old renders are discarded.
    """

    finished_ok = Signal(object, int)  # list[PIL], token
    finished_err = Signal(str, int)

    def __init__(self, src: Image.Image, preset, video_size: int,
                 frames: int, mode: str, pingpong: bool, token: int,
                 morph_src=None, fps: int | None = None,
                 envelopes=None, parent=None,
                 draft_frames: int = 0, draft_side: int = 320) -> None:
        super().__init__(parent)
        self.src = src
        self.preset = preset
        self.video_size = int(video_size)
        self.frames = int(frames)
        self.mode = str(mode)
        self.pingpong = bool(pingpong)
        self.token = int(token)
        self.fps = None if fps is None else int(fps)
        self.morph_src = _copy_morph(morph_src)
        self.envelopes = dict(envelopes or {})
        self.draft_frames = 0 if draft_frames is None else max(0, int(draft_frames))
        self.draft_side = 320 if draft_side is None else max(1, int(draft_side))
        self._cancel_event = threading.Event()

    def request_cancel(self) -> None:
        """Cooperative cancellation (checked between frames in gif_frames)."""
        self._cancel_event.set()
        self.requestInterruption()

    def _cancelled(self) -> bool:
        return bool(self._cancel_event.is_set() or self.isInterruptionRequested())

    def work(self) -> None:
        from app.gif import gif_frames as _gif_frames
        from app.services.render_service import (
            apply_draft_ink_caps,
            preview_fx_cache,
        )

        if self._cancelled():
            return
        n, side = int(self.frames), int(self.video_size)
        preset = self.preset
        if self.draft_frames > 0 and (n > self.draft_frames or side > self.draft_side):
            n, side = min(n, int(self.draft_frames)), min(side, int(self.draft_side))
            preset = apply_draft_ink_caps(preset)
        out = _gif_frames(
            self.src, preset, frames=n, mode=self.mode,
            max_side=side, pingpong=self.pingpong,
            img_b=self.morph_src, fps=self.fps,
            envelopes=self.envelopes,
            cancel=self._cancelled,
            fx_cache=preview_fx_cache(),
        )
        if self._cancelled():
            return
        self.finished_ok.emit(out, self.token)

    def _report_error(self, exc: Exception) -> None:
        from app.log import report_error

        try:
            mode = str(self.mode)
        except Exception:  # noqa: BLE001
            mode = "?"
        rid = report_error("video preview", exc,
                           {"mode": mode, "frames": self.frames,
                            "size": self.video_size, "fps": self.fps})
        self.finished_err.emit(f"[{rid}] {exc}" or type(exc).__name__, self.token)

    @staticmethod
    def current_params_snapshot(preset) -> dict:
        """Convert a Preset to pipeline.render() kwargs (no duplication)."""
        from app.render_params import preset_to_render_kwargs

        d = preset_to_render_kwargs(preset)
        d.pop("phase", None)
        return d


def render_clip_frame(frame: Image.Image, preset, index: int, n: int,
                      envelopes=None, dpi: int = 300) -> Image.Image:
    """One dithered clip frame (worker body + sync fallback share it).

    Pure pixels, no Qt: `preset` is read-only here (snapshot it on the
    GUI thread before handing it to a worker). Deterministic: same
    inputs -> same bytes (global index + recipe + envelopes).
    """
    from app.clip import _spec_for
    from app.pipeline import render_spec

    return render_spec(frame.convert("RGB"),
                       _spec_for(preset, int(index), max(1, int(n)),
                                 int(dpi or 300), envelopes))


class ClipFrameWorker(WorkerBase):
    """One clip preview frame in thread (ED recipes freeze the GUI sync).

    Only the latest token paints; stale results still land in the cache
    when their recipe key matches (never painted, never dropped alive).
    """

    finished_ok = Signal(object, int, object, int)  # PIL, index, key, token
    finished_err = Signal(str, int, int)  # msg, index, token

    def __init__(self, frame: Image.Image, preset, index: int, n: int,
                 key, token: int, envelopes=None, dpi: int = 300,
                 parent=None) -> None:
        super().__init__(parent)
        self.frame = frame
        self.preset = preset
        self.index = int(index)
        self.n = max(1, int(n))
        self.key = key
        self.token = int(token)
        self.envelopes = dict(envelopes or {})
        self.dpi = int(dpi or 300)

    def work(self) -> None:
        out = render_clip_frame(self.frame, self.preset, self.index,
                                self.n, self.envelopes, self.dpi)
        self.finished_ok.emit(out, self.index, self.key, self.token)

    def _report_error(self, exc: Exception) -> None:
        from app.log import report_error

        try:
            idx = int(self.index)
        except Exception:  # noqa: BLE001
            idx = -1
        rid = report_error("clip preview", exc, {"index": idx})
        self.finished_err.emit(f"[{rid}] {exc}" or type(exc).__name__,
                               idx, self.token)
