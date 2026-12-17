"""Dedicated QThread workers — batch without freezing the UI."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Signal

from app.batch import batch_process
from app.presets import Preset
from app.ui.base_worker import WorkerBase


class BatchWorker(WorkerBase):
    """Run batch_process on a worker thread with progress."""

    progress = Signal(int, int, str)  # done, total, filename
    finished = Signal(list)           # results
    error = Signal(str)

    def __init__(
        self,
        input_dir: str | Path,
        out_dir: str | Path,
        preset: Preset,
        skip_existing: bool = True,
        store=None,
        jobs: int = 1,
        cancel: list | None = None,
        parent=None,
        seed_mode: str = "off",
    ) -> None:
        super().__init__(parent)
        self.input_dir = Path(input_dir)
        self.out_dir = Path(out_dir)
        self.preset = preset
        self.skip_existing = skip_existing
        self.store = store
        self.jobs = jobs
        self.cancel = cancel
        self.seed_mode = seed_mode

    def work(self) -> None:
        results = batch_process(
            self.input_dir,
            self.out_dir,
            self.preset,
            skip_existing=self.skip_existing,
            progress_cb=self.progress.emit,
            store=self.store,
            jobs=self.jobs,
            cancel=self.cancel,
            seed_mode=self.seed_mode,
        )
        self.finished.emit(results)

    def _report_error(self, exc: Exception) -> None:
        from app.log import report_error

        try:
            preset_name = str(getattr(self.preset, "name", "?"))
        except Exception:  # noqa: BLE001
            preset_name = "?"
        rid = report_error("batch", exc,
                           {"preset": preset_name,
                            "input": getattr(self.input_dir, "name", "?"),
                            "output": getattr(self.out_dir, "name", "?"),
                            "jobs": self.jobs})
        self.error.emit(f"[{rid}] {exc}")


class ExportWorker(WorkerBase):
    """Run export_full on a worker thread (no GUI freeze on GIF/MP4).

    Snapshots (src copy, preset, morph_src copies) are taken by the
    caller; the worker never touches live widgets. Emits paths dict
    on success plus the skipped-key list (budget/exists).
    """

    finished_ok = Signal(object, object)  # paths dict, skipped keys
    error = Signal(str)
    progress = Signal(str, int, int)  # stage ("still"/"video"), done, total

    def __init__(self, src, preset, out_dir, *,
                 base: str = "trakkart",
                 store=None, preset_name: str = "", selection=None,
                 overwrite: str = "rename",
                 gif_frames: int = 6, gif_mode: str = "both",
                 gif_fps: int = 8, gif_size: int = 1200,
                 gif_pingpong: bool = False,
                 gif_compress: str = "balanced",
                 gif_target_mb: int | None = 10,
                 size: int = 3000, format: str = "png", quality: int = 90,
                 mp4: bool = False, mp4_size: str = "1080p",
                 hw_encode: bool = False, gpu_export: bool = False,
                 mp4_fps: int = 8,
                 webp: bool = False,
                 apng: bool = False,
                 tiff: bool = False,
                 social: bool = False,
                 dpi: int = 300, icc: bool = False,
                 sep: bool = False, sep_trap: bool = False,
                 sp404: bool = False,
                 morph_src=None, envelopes=None, parent=None) -> None:
        super().__init__(parent)
        self.src = src
        self.preset = preset
        self.out_dir = Path(out_dir)
        self.base = str(base)
        self.store = store
        self.preset_name = str(preset_name)
        self.selection = selection
        self.overwrite = str(overwrite)
        self.gif_frames = int(gif_frames)
        self.gif_mode = str(gif_mode)
        self.gif_fps = int(gif_fps)
        self.gif_size = int(gif_size)
        self.gif_pingpong = bool(gif_pingpong)
        self.gif_compress = str(gif_compress)
        try:
            self.gif_target_mb = None if gif_target_mb is None else int(gif_target_mb)
        except (TypeError, ValueError):
            self.gif_target_mb = 10
        self.size = int(size)
        self.format = str(format)
        self.quality = int(quality)
        self.mp4 = bool(mp4)
        self.hw_encode = bool(hw_encode)
        self.gpu_export = bool(gpu_export)
        self.mp4_fps = int(mp4_fps)
        self.mp4_size = str(mp4_size)
        self.webp = bool(webp)
        self.apng = bool(apng)
        self.tiff = bool(tiff)
        self.social = bool(social)
        self.dpi = int(dpi or 300)
        self.icc = bool(icc)
        self.sep = bool(sep)
        self.sep_trap = bool(sep_trap)
        self.sp404 = bool(sp404)
        self.morph_src = morph_src
        self.envelopes = dict(envelopes or {})
        self.notes: list[str] = []  # compression notes for the done dialog + status

    def work(self) -> None:
        from app.services.export_service import export_full

        def _progress(stage, done, total):
            self.progress.emit(str(stage), int(done), int(total))

        paths, skipped = export_full(
            self.src, self.preset, self.out_dir, base=self.base,
            store=self.store, preset_name=self.preset_name,
            selection=self.selection, overwrite=self.overwrite,
            gif_frames=self.gif_frames, gif_mode=self.gif_mode,
            gif_fps=self.gif_fps, gif_size=self.gif_size,
            gif_pingpong=self.gif_pingpong,
            gif_compress=self.gif_compress, gif_target_mb=self.gif_target_mb,
            size=self.size,
            format=self.format, quality=self.quality, mp4=self.mp4,
            hw_encode=self.hw_encode, gpu_export=self.gpu_export,
            mp4_fps=self.mp4_fps, mp4_size=self.mp4_size,
            webp=self.webp, tiff=self.tiff, social=self.social, dpi=self.dpi,
            icc=self.icc,
            apng=self.apng,
            sep=self.sep, sep_trap=self.sep_trap, morph_src=self.morph_src,
            sp404=self.sp404, envelopes=self.envelopes,
            progress=_progress, notify=self.notes,
        )
        self.finished_ok.emit(dict(paths), list(skipped))

    def _report_error(self, exc: Exception) -> None:
        from app.log import report_error

        try:
            base = str(getattr(self, "base", "?"))
        except Exception:  # noqa: BLE001
            base = "?"
        rid = report_error("export", exc, {"base": base})
        self.error.emit(f"[{rid}] {exc}")
