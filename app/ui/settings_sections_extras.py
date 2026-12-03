"""Settings dialog — Extras section.

Owns the acceleration/MP4 page and its pip-install worker. ``_PipWorker``
travels with this section (it only exists for the installer buttons);
``SettingsDialog`` calls ``build_extras_section`` in order and delegates
the refresh/install/done slots here. Controls, order, texts and defaults
are unchanged.
"""

from __future__ import annotations

from PySide6.QtCore import QThread, Signal


class _PipWorker(QThread):
    """pip install in background (minutes for numba): never block the UI."""

    done = Signal(str, bool, str)  # kind, ok, log tail

    def __init__(self, kind: str, parent=None) -> None:
        super().__init__(parent)
        self._kind = kind

    def run(self) -> None:  # noqa: N802 (Qt override)
        from app.extras import missing_packages, run_pip_install

        try:
            ok, log = run_pip_install(missing_packages(self._kind))
        except Exception as e:  # noqa: BLE001
            ok, log = False, str(e)
        self.done.emit(self._kind, ok, log)


def build_extras_section(dlg):
    """Create the Extras page: acceleration + MP4 state, 1-click install."""
    from PySide6.QtWidgets import QGroupBox, QHBoxLayout, QLabel, QPushButton, QVBoxLayout

    from app import extras as _ex

    box = QGroupBox("Extras")
    col = QVBoxLayout(box)
    dlg.lbl_accel = QLabel()
    dlg.lbl_accel.setWordWrap(True)
    dlg.lbl_accel.setAccessibleName("Acceleration status")
    col.addWidget(dlg.lbl_accel)
    row_a = QHBoxLayout()
    row_a.addWidget(QLabel("Acceleration:"))
    dlg.btn_accel = QPushButton("Install acceleration")
    dlg.btn_accel.setToolTip("pip install numba (dev version only)")
    dlg.btn_accel.setAccessibleName("Install acceleration")
    dlg.btn_accel.clicked.connect(lambda: dlg._install_extra("accel"))
    row_a.addWidget(dlg.btn_accel)
    row_a.addStretch()
    col.addLayout(row_a)
    dlg.lbl_video = QLabel()
    dlg.lbl_video.setWordWrap(True)
    dlg.lbl_video.setAccessibleName("MP4 video status")
    col.addWidget(dlg.lbl_video)
    row_v = QHBoxLayout()
    row_v.addWidget(QLabel("MP4 video:"))
    dlg.btn_video = QPushButton("Install video")
    dlg.btn_video.setToolTip("pip install imageio imageio-ffmpeg (dev only)")
    dlg.btn_video.setAccessibleName("Install MP4 video support")
    dlg.btn_video.clicked.connect(lambda: dlg._install_extra("video"))
    row_v.addWidget(dlg.btn_video)
    row_v.addStretch()
    col.addLayout(row_v)
    dlg.lbl_extra_note = QLabel()
    dlg.lbl_extra_note.setObjectName("subtitleLabel")
    dlg.lbl_extra_note.setWordWrap(True)
    dlg.lbl_extra_note.setAccessibleName("Extras installer status")
    col.addWidget(dlg.lbl_extra_note)
    dlg._frozen = bool(_ex.is_frozen())
    dlg._installing_extra = False
    refresh_extras(dlg)
    return box


def refresh_extras(dlg) -> None:
    from app import extras as _ex

    accel_ok, accel_txt = _ex.accel_status()
    video_ok, video_txt = _ex.video_status()
    dlg.lbl_accel.setText(f"Acceleration: {accel_txt}")
    dlg.lbl_video.setText(f"MP4 video: {video_txt}")
    if dlg._frozen:
        dlg.btn_accel.setEnabled(False)
        dlg.btn_video.setEnabled(False)
        if accel_ok and video_ok:
            dlg.lbl_extra_note.setText(
                "All extras included in this build (acceleration + MP4).")
        else:
            dlg.lbl_extra_note.setText(
                "Extras missing from this build. Use the official "
                "TRAKKART.exe or the dev version with pip packages.")
    else:
        dlg.btn_accel.setEnabled(not accel_ok)
        dlg.btn_video.setEnabled(not video_ok)
        dlg.lbl_extra_note.setText(
            "Installation takes minutes (numba) and needs internet. "
            "Restart the app to apply.")


def install_extra(dlg, kind: str) -> None:
    if dlg._frozen or getattr(dlg, "_installing_extra", False):
        return
    dlg._installing_extra = True
    for btn in (dlg.btn_accel, dlg.btn_video):
        btn.setEnabled(False)
    dlg.lbl_extra_note.setText(f"Installing {kind} with pip… do not close Settings.")
    dlg.lbl_extra_note.setAccessibleDescription(f"Installing {kind}, please wait")
    try:
        dlg.btn_ok.setEnabled(False)
    except Exception:  # noqa: BLE001
        pass
    dlg._pip_worker = _PipWorker(kind, dlg)
    dlg._pip_worker.done.connect(dlg._on_extra_done)
    dlg._pip_worker.start()


def on_extra_done(dlg, kind: str, ok: bool, log: str) -> None:
    dlg._installing_extra = False
    dlg._refresh_extras()
    if ok:
        dlg.lbl_extra_note.setText(
            f"{kind} installed. Restart the app to use it.")
    else:
        dlg.lbl_extra_note.setText(f"Failed to install {kind}: {log} — retry below.")
    try:
        dlg.lbl_extra_note.setAccessibleDescription(dlg.lbl_extra_note.text())
    except Exception:  # noqa: BLE001
        pass
    try:
        dlg.btn_ok.setEnabled(True)
    except Exception:  # noqa: BLE001
        pass
    try:
        from app.ui.thread_safe import retire

        w = getattr(dlg, "_pip_worker", None)
        dlg._pip_worker = None
        retire(w)  # emit happens inside run(): never drop a live QThread
    except Exception:  # noqa: BLE001
        pass


__all__ = ["_PipWorker", "build_extras_section", "install_extra",
           "on_extra_done", "refresh_extras"]
