"""Export dialog — classic editor style: name, destination, outputs, collision.

The engine (`export_bundle`/`export_with_options`) never asks;
this dialog asks everything and previews what will be written.

Thin assembly: `ExportDialog` keeps its name, module and `__init__`
signature; every section is built by a focused module and every
section helper delegates there. Same layout, texts, order, defaults,
outputs and plan.
"""

from __future__ import annotations

from pathlib import Path

from PIL import Image
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog,
    QFileDialog,
    QHBoxLayout,
    QPushButton,
    QVBoxLayout,
)

from app.exporter import (
    ExportOptions,
    ExportSelection,
)
from app.ui.export_plan import (
    build_base_section,
    build_results_section,
    current_selection,
    current_size,
    doc_wh,
    fmt_size,
    refresh_plan,
    sync_distro_label,
)
from app.ui.export_sections_clip import (
    build_clip_section,
    clip_est_wh,
    clip_noise,
    clip_options as _clip_options,
    clip_q,
    clip_res,
    clip_short_mp4_est,
    clip_track_warn,
    clip_wh,
)
from app.ui.export_sections_motion import (
    build_motion_section,
    gif_opts,
    sync_gifspec_label,
)
from app.ui.export_sections_print import build_print_section
from app.ui.export_sections_stills import build_stills_section, on_lossless

_fmt_size = fmt_size


class ExportDialog(QDialog):
    """What, where and under which name. `options()` only valid after Accept."""

    def __init__(
        self,
        img: Image.Image,
        meta: dict | None,
        *,
        base: str = "trakkart_cover",
        out_dir: str | Path = ".",
        selection: ExportSelection | None = None,
        gif_frames: int = 6,
        gif_mode: str = "both",
        gif_fps: int = 8,
        gif_pingpong: bool = False,
        gif_compress: str = "balanced",
        gif_target_mb: int | None = 10,
        vector_cells: tuple[int, int] | None = None,
        preset=None,
        size: int = 3000,
        format: str = "png",
        quality: int = 90,
        mp4: bool = False,
        mp4_size: str = "1080p",
        hw_encode: bool = False,
        gpu_export: bool = False,
        webp: bool = False,
        apng: bool = False,
        tiff: bool = False,
        social: bool = False,
        dpi: int = 300,
        icc: bool = False,
        sep: bool = False,
        sep_trap: bool = False,
        sp404: bool = False,
        clip_info: dict | None = None,
        clip_fps: int | None = None,
        clip_track: str = "",
        still_enabled: bool = True,
        parent=None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("Export")
        self.setMinimumWidth(480)
        self.resize(560, 720)
        try:
            from PySide6.QtWidgets import QApplication

            scr = QApplication.primaryScreen()
            avail = scr.availableGeometry().height() if scr is not None else 900
            if avail < 800:
                self.resize(560, max(560, int(avail * 0.9)))
        except Exception:  # noqa: BLE001
            pass
        self._img = img
        self._meta = meta or {}
        self._vector_cells = vector_cells
        self._preset = preset  # kept for compat; preview lives in Video mode
        self._gif_count = max(1, int(gif_frames))
        self._ready = False  # __init__ signals paint nothing yet
        self._track_dur_cache: dict = {}  # audio probe memo (plan-only)
        self._still_enabled = bool(still_enabled) and img is not None
        self._clip_info = dict(clip_info) if clip_info else None

        col = QVBoxLayout(self)
        # Content scrolls on short screens; the action bar stays pinned.
        from PySide6.QtWidgets import QFrame, QScrollArea, QWidget

        outer = col
        scroll = QScrollArea(self)
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        body = QWidget()
        col = QVBoxLayout(body)
        col.setContentsMargins(0, 0, 0, 0)
        scroll.setWidget(body)
        outer.addWidget(scroll, 1)
        self._scroll = scroll
        sel = selection or ExportSelection()
        build_base_section(self, col, base=base, out_dir=out_dir, size=size,
                           format=format, quality=quality, dpi=dpi, icc=icc)
        build_stills_section(self, col, sel, social=social, tiff=tiff)
        build_motion_section(self, col, sel, mp4=mp4, mp4_size=mp4_size,
                             hw_encode=hw_encode, gpu_export=gpu_export,
                             webp=webp, apng=apng, gif_frames=gif_frames,
                             gif_mode=gif_mode, gif_fps=gif_fps,
                             gif_pingpong=gif_pingpong,
                             gif_compress=gif_compress,
                             gif_target_mb=gif_target_mb)
        build_print_section(self, col, sep=sep, sep_trap=sep_trap, sp404=sp404)
        for chk in (self.chk_image, self.chk_thumb,
                    self.chk_vector, self.chk_anim, self.chk_webp, self.chk_apng, self.chk_tiff, self.chk_social, self.chk_sep, self.chk_trap, self.chk_meta,
                    self.chk_black, self.chk_mp4, self.chk_sp404, self.chk_icc):
            chk.stateChanged.connect(self._refresh_plan)
        if not self._still_enabled:
            # Clip-only export (no still open): still outputs stay off.
            for chk in (self.chk_image, self.chk_thumb,
                        self.chk_vector, self.chk_anim, self.chk_webp, self.chk_apng, self.chk_tiff, self.chk_social, self.chk_sep, self.chk_trap, self.chk_meta,
                        self.chk_black, self.chk_mp4, self.chk_sp404, self.chk_lossless, self.chk_icc):
                try:
                    chk.setChecked(False)
                    chk.setEnabled(False)
                except Exception:  # noqa: BLE001
                    pass
            self.cmb_format.setEnabled(False)
            self.spn_quality.setEnabled(False)
            self.spn_dpi.setEnabled(False)
        build_clip_section(self, col, clip_fps=clip_fps, clip_track=clip_track)
        build_results_section(self, col)
        # -- buttons --
        bar = QHBoxLayout()
        bar.addStretch()
        self.btn_cancel = QPushButton("Cancel")
        self.btn_cancel.clicked.connect(self.reject)
        bar.addWidget(self.btn_cancel)
        self.btn_export = QPushButton("Export")
        self.btn_export.setObjectName("exportBtn")
        self.btn_export.setDefault(True)
        self.btn_export.clicked.connect(self._on_export)
        bar.addWidget(self.btn_export)
        outer.addLayout(bar)

        self._ready = True
        self._refresh_plan()

    def _on_lossless(self) -> None:
        on_lossless(self)

    # -- live plan --
    def _current_selection(self) -> ExportSelection:
        return current_selection(self)

    def _current_size(self) -> int:
        return current_size(self)

    def _doc_wh(self) -> tuple[int, int]:
        return doc_wh(self)

    def _clip_wh(self) -> tuple[int, int]:
        return clip_wh(self)

    def _clip_res(self) -> str:
        return clip_res(self)

    def _clip_q(self) -> int:
        return clip_q(self)

    def _clip_est_wh(self) -> tuple[int, int]:
        return clip_est_wh(self)

    def _clip_noise(self) -> float:
        return clip_noise(self)

    def _clip_short_mp4_est(self) -> int:
        return clip_short_mp4_est(self)

    def _clip_track_warn(self, full_video_len: float | None = None) -> str:
        return clip_track_warn(self, full_video_len)

    def _refresh_plan(self) -> None:
        refresh_plan(self)

    def _browse(self) -> None:
        d = QFileDialog.getExistingDirectory(self, "Export folder", self.edit_dir.text())
        if d:
            self.edit_dir.setText(d)

    def _browse_track(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self, "Soundtrack (MP4 only, optional)",
            "", "Audio (*.mp3 *.wav *.ogg *.m4a *.flac *.aac)")
        if path:
            self.edit_track.setText(path)

    def clip_options(self) -> dict | None:
        """Clip export choice (None when no clip or nothing checked).

        {gif, mp4, zip, fps, track}: consumed by export_flow, which owns
        the render + naming (dialog base, first-free per file).
        """
        return _clip_options(self)

    def _sync_distro_label(self) -> None:
        sync_distro_label(self)

    # -- animation: spec comes from VIDEO (shown here, not edited) --
    def _sync_gifspec_label(self) -> None:
        sync_gifspec_label(self)

    def _gif_opts(self) -> dict:
        return gif_opts(self)

    def _on_export(self) -> None:
        if not self.edit_base.text().strip():
            self.edit_base.setText("cover")
        self.accept()

    # -- result --
    def options(self) -> tuple[ExportOptions, Path, dict]:
        """(options, destination, gif_opts). Only valid after Accept.

        gif_opts = {frames, mode, fps, size, pingpong}. Old callers
        unpacking (opts, out, frames, mode) still work
        via GifOpts (tuple + dict at once).
        """
        fmt = "png" if self.chk_lossless.isChecked() else self.cmb_format.currentText()
        opts = ExportOptions(
            base=self.edit_base.text().strip() or "cover",
            selection=self._current_selection(),
            overwrite="rename",
            size=self._current_size(),
            format=fmt,
            quality=int(self.spn_quality.value()),
            dpi=int(self.spn_dpi.value()),
            icc=bool(self.chk_icc.isChecked()),
        )
        return opts, Path(self.edit_dir.text()), self._gif_opts()

    # -- compat: (opts, out, frames, mode) for old code/tests --
    def legacy_options(self) -> tuple[ExportOptions, Path, int, str]:
        opts, out, g = self.options()
        return opts, out, int(g["frames"]), str(g["mode"])


__all__ = ["ExportDialog"]
