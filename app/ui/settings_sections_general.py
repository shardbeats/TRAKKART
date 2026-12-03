"""Settings dialog — General section.

Owns the jobs/viewport row, the drop/session checkboxes, the recents
row and the data-folder row. ``SettingsDialog`` calls
``build_general_section`` in order; controls, order, texts and defaults
are unchanged.
"""

from __future__ import annotations


def build_general_section(dlg, prefs, recent_count: int):
    """Create the General page: jobs, drop, viewport, recents, data."""
    from PySide6.QtWidgets import QCheckBox, QComboBox, QGroupBox, QHBoxLayout, QLabel, QPushButton, QVBoxLayout

    from app.ui.dialog_fields import build_jobs_spin

    gen_box = QGroupBox("General")
    gen_col = QVBoxLayout(gen_box)
    jobs_row = QHBoxLayout()
    lbl_jobs = QLabel("Batch jobs:")
    jobs_row.addWidget(lbl_jobs)
    dlg.spn_jobs = build_jobs_spin(getattr(prefs, "jobs", 1))
    lbl_jobs.setBuddy(dlg.spn_jobs)
    dlg.spn_jobs.setAccessibleName("Batch jobs")
    jobs_row.addWidget(dlg.spn_jobs)
    lbl_vp = QLabel("Viewport:")
    jobs_row.addWidget(lbl_vp)
    dlg.cmb_viewport = QComboBox()
    dlg.cmb_viewport.addItems(["full", "live", "still"])
    vp = str(getattr(prefs, "viewport", "live")).lower()
    dlg.cmb_viewport.setCurrentText(vp if vp in ("full", "live", "still") else "live")
    dlg.cmb_viewport.setToolTip("Default preview mode for new windows")
    dlg.cmb_viewport.setAccessibleName("Default viewport mode")
    lbl_vp.setBuddy(dlg.cmb_viewport)
    jobs_row.addWidget(dlg.cmb_viewport)
    jobs_row.addStretch()
    gen_col.addLayout(jobs_row)
    dlg.chk_drop = QCheckBox("Drop folder = Batch")
    dlg.chk_drop.setChecked(bool(getattr(prefs, "drop_batch", False)))
    dlg.chk_drop.setToolTip("OFF = dropping only loads images. ON = dropping a folder asks for batch.")
    dlg.chk_drop.setAccessibleDescription("OFF = dropping only loads images. ON = dropping a folder asks for batch.")
    gen_col.addWidget(dlg.chk_drop)
    dlg.chk_session = QCheckBox("Reopen last image on startup")
    dlg.chk_session.setChecked(bool(getattr(prefs, "restore_session", True)))
    dlg.chk_session.setToolTip("OFF = always start empty. ON = reopen last image + preset.")
    dlg.chk_session.setAccessibleDescription("OFF = always start empty. ON = reopen last image plus preset.")
    gen_col.addWidget(dlg.chk_session)
    recent_row = QHBoxLayout()
    dlg.lbl_recent = QLabel(f"{int(recent_count)} recent file(s)")
    dlg.lbl_recent.setAccessibleName("Recent files count")
    recent_row.addWidget(dlg.lbl_recent, 1)
    dlg.btn_clear_recent = QPushButton("Clear recents")
    dlg.btn_clear_recent.setToolTip("Forget the File > Open recent list")
    dlg.btn_clear_recent.setAccessibleName("Clear recent files")
    dlg.btn_clear_recent.clicked.connect(dlg._clear_recent_label)
    recent_row.addWidget(dlg.btn_clear_recent)
    gen_col.addLayout(recent_row)
    data_row = QHBoxLayout()
    data_row.addWidget(QLabel("Data:"))
    dlg.lbl_data = QLabel(dlg._data_dir)
    dlg.lbl_data.setObjectName("subtitleLabel")
    dlg.lbl_data.setWordWrap(True)
    dlg.lbl_data.setAccessibleName("Data folder path")
    dlg.lbl_data.setTextInteractionFlags(
        dlg.lbl_data.textInteractionFlags() | __import__(
            "PySide6.QtCore", fromlist=["Qt"]).Qt.TextSelectableByMouse)
    data_row.addWidget(dlg.lbl_data, 1)
    dlg.btn_data = QPushButton("Open")
    dlg.btn_data.setToolTip("Open the data folder (prefs, db, samples)")
    dlg.btn_data.setAccessibleName("Open data folder")
    dlg.btn_data.clicked.connect(dlg._open_data)
    data_row.addWidget(dlg.btn_data)
    gen_col.addLayout(data_row)
    return gen_box


def clear_recent_label(dlg) -> None:
    dlg._recents_cleared = True
    dlg.lbl_recent.setText("0 recent file(s) — will clear on Save")


def open_data_folder(dlg) -> None:
    from PySide6.QtCore import QUrl
    from PySide6.QtGui import QDesktopServices

    if not dlg._data_dir:
        return
    try:
        QDesktopServices.openUrl(QUrl.fromLocalFile(dlg._data_dir))
    except Exception:  # noqa: BLE001
        pass


__all__ = ["build_general_section", "clear_recent_label", "open_data_folder"]
