"""Settings dialog — Output section.

Owns the default-folder page (folder row + Reset/Open + hint/error labels)
and its slots/validators. ``SettingsDialog`` calls ``build_output_section``
in order; controls, order, texts and defaults are unchanged.
"""

from __future__ import annotations


def build_output_section(dlg, prefs):
    """Create the Output page: default folder + reset/open + hint."""
    from PySide6.QtWidgets import QGroupBox, QHBoxLayout, QLabel, QPushButton, QVBoxLayout

    from app.ui.dialog_fields import build_folder_row

    out_box = QGroupBox("Output")
    out_col = QVBoxLayout(out_box)
    folder_row, dlg.edit_out, dlg.btn_browse = build_folder_row(
        "Default folder:", str(getattr(prefs, "out_dir", "") or ""), dlg,
        on_browse=dlg._browse)
    dlg.edit_out.setPlaceholderText("System default")
    dlg.edit_out.setAccessibleName("Default export folder")
    dlg.edit_out.setAccessibleDescription(
        "Empty means the system default folder. Must be writable otherwise.")
    dlg.edit_out.textChanged.connect(lambda _t: dlg._refresh_hint())
    try:
        folder_row.itemAt(0).widget().setBuddy(dlg.edit_out)
    except Exception:  # noqa: BLE001
        pass
    out_col.addLayout(folder_row)
    out_btns = QHBoxLayout()
    dlg.btn_reset = QPushButton("Reset to default")
    dlg.btn_reset.setToolTip("Back to the system output folder")
    dlg.btn_reset.clicked.connect(dlg._reset)
    out_btns.addWidget(dlg.btn_reset)
    dlg.btn_open = QPushButton("Open folder")
    dlg.btn_open.setToolTip("Show the current folder in the file manager")
    dlg.btn_open.clicked.connect(dlg._open_folder)
    out_btns.addWidget(dlg.btn_open)
    out_btns.addStretch()
    out_col.addLayout(out_btns)
    dlg.lbl_out_hint = QLabel()
    dlg.lbl_out_hint.setObjectName("subtitleLabel")
    dlg.lbl_out_hint.setWordWrap(True)
    dlg.lbl_out_hint.setAccessibleName("Output folder status")
    out_col.addWidget(dlg.lbl_out_hint)
    dlg.lbl_output_error = QLabel()
    dlg.lbl_output_error.setWordWrap(True)
    dlg.lbl_output_error.setProperty("warning", False)
    dlg.lbl_output_error.setAccessibleName("Output folder error")
    out_col.addWidget(dlg.lbl_output_error)
    return out_box


def refresh_output_hint(dlg) -> None:
    """Refresh the folder hint + error label from the current text."""
    from app.export_prefs import is_writable_dir

    target = dlg.edit_out.text().strip()
    err = validate_output(dlg)
    try:
        dlg.lbl_output_error.setText(err or "")
        dlg.lbl_output_error.setProperty("warning", bool(err))
        dlg.lbl_output_error.setAccessibleDescription(err or "Output folder valid")
        st = dlg.lbl_output_error.style()
        st.unpolish(dlg.lbl_output_error)
        st.polish(dlg.lbl_output_error)
    except Exception:  # noqa: BLE001
        pass
    if not target:
        dlg.lbl_out_hint.setText("Empty = system default (data/out). Quick export reuses this folder.")
        return
    if is_writable_dir(target):
        dlg.lbl_out_hint.setText(f"Exports default to: {target}")
    else:
        dlg.lbl_out_hint.setText("Not writable — pick another folder.")


def validate_output(dlg) -> str | None:
    """Zod-equivalent: non-empty output must be writable."""
    from app.export_prefs import is_writable_dir

    target = dlg.edit_out.text().strip()
    if target and not is_writable_dir(target):
        return "Output folder is not writable — pick another folder or Reset."
    return None


def browse_output(dlg) -> None:
    from pathlib import Path

    from PySide6.QtWidgets import QFileDialog

    start = dlg.edit_out.text().strip() or str(Path.home())
    d = QFileDialog.getExistingDirectory(dlg, "Default export folder", start)
    if d:
        dlg.edit_out.setText(d)
        dlg._refresh_hint()


def reset_output(dlg) -> None:
    from app.paths import get_out_dir

    try:
        dlg.edit_out.setText(str(get_out_dir()))
    except Exception:  # noqa: BLE001
        dlg.edit_out.setText("")
    dlg._refresh_hint()


def open_output_folder(dlg) -> None:
    from PySide6.QtCore import QUrl
    from PySide6.QtGui import QDesktopServices

    target = dlg.edit_out.text().strip() or dlg._data_dir
    if not target:
        return
    try:
        QDesktopServices.openUrl(QUrl.fromLocalFile(target))
    except Exception:  # noqa: BLE001
        pass


__all__ = ["browse_output", "build_output_section", "open_output_folder",
           "refresh_output_hint", "reset_output", "validate_output"]
