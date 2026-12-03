"""Settings dialog: default output + export defaults + general behavior.

Single place to configure what File > Export/Batch reuse:
- Output: default export folder (Browse / Reset / Open).
- Export defaults: format, quality, size + which outputs are on by default.
- General: batch jobs, Drop=Batch, default viewport, recents, data folder.

Pure Qt here; persistence lives in app.export_prefs (same JSON, new fields
are backward-compatible). Orchestration (load/show/save/apply) lives in
app.ui.settings_flow; section builders live in app.ui.settings_sections_*
(one module per page) and keep __init__ flat. This module is the thin
assembly: same class name, signature, controls, order, texts and defaults.
"""

from __future__ import annotations

from pathlib import Path

from PySide6.QtWidgets import (
    QDialog,
    QGroupBox,
    QHBoxLayout,
    QPushButton,
    QVBoxLayout,
)

from app.ui.settings_sections_extras import _PipWorker  # noqa: F401 (re-export: worker travels with Extras)


class SettingsDialog(QDialog):
    """Edit defaults. `values()` only valid after Accept.

    Layout (design/shadcn mapping): sidebar nav (QListWidget#settingsNav)
    + stacked section pages (QStackedWidget). Each page is one form
    section sharing a single Save mutation — the Qt equivalent of
    RHF+Zod per-section forms posting to one Server Action
    (`apply_dialog_values` + `normalize_prefs` + `save_prefs`).
    """

    SECTIONS = ("Output", "Export defaults", "General", "Extras")

    def __init__(self, prefs, data_dir: str | Path | None = None,
                 recent_count: int = 0, parent=None, prefs_path=None) -> None:
        from app.exporter import MAX_SIDE, MIN_SIDE

        super().__init__(parent)
        self.setWindowTitle("Settings")
        self.setMinimumWidth(640)
        self.resize(680, 540)
        self._min_side = int(MIN_SIDE)
        self._max_side = int(MAX_SIDE)
        self._data_dir = str(data_dir or "")
        self._recents_cleared = False
        self._prefs_path = prefs_path

        col = QVBoxLayout(self)
        body = QHBoxLayout()
        from PySide6.QtWidgets import QListWidget, QStackedWidget

        self.nav_sections = QListWidget(self)
        self.nav_sections.setObjectName("settingsNav")
        self.nav_sections.addItems(list(self.SECTIONS))
        self.nav_sections.setFixedWidth(160)
        self.nav_sections.setAccessibleName("Settings sections")
        self.nav_sections.setAccessibleDescription(
            "Choose a settings section: Output, Export defaults, General, Extras")
        self.nav_sections.setToolTip("Settings sections (Up/Down to move)")
        body.addWidget(self.nav_sections)
        self.stack_sections = QStackedWidget(self)
        self.stack_sections.setAccessibleName("Settings section content")
        self.stack_sections.addWidget(self._build_output(prefs))
        self.stack_sections.addWidget(self._build_export(prefs))
        self.stack_sections.addWidget(self._build_general(prefs, recent_count))
        self.stack_sections.addWidget(self._build_extras())
        self.nav_sections.currentRowChanged.connect(self.stack_sections.setCurrentIndex)
        self.nav_sections.setCurrentRow(0)
        body.addWidget(self.stack_sections, 1)
        col.addLayout(body, 1)
        col.addLayout(self._build_buttons())
        self._refresh_hint()
        self._refresh_export_state()

    # -- section builders (own modules, one per page) --
    def _build_output(self, prefs) -> QGroupBox:
        """Output group: default folder + reset/open + hint."""
        from app.ui.settings_sections_output import build_output_section

        return build_output_section(self, prefs)

    def _build_export(self, prefs) -> QGroupBox:
        """Export defaults group: format/quality/size + output checks."""
        from app.ui.settings_sections_export import build_export_section

        return build_export_section(self, prefs)

    def _build_general(self, prefs, recent_count: int) -> QGroupBox:
        """General group: jobs, drop, viewport, recents, data folder."""
        from app.ui.settings_sections_general import build_general_section

        return build_general_section(self, prefs, recent_count)

    def _build_extras(self) -> QGroupBox:
        """Extras group: acceleration + MP4 state, 1-click install on dev."""
        from app.ui.settings_sections_extras import build_extras_section

        return build_extras_section(self)

    def _refresh_extras(self) -> None:
        from app.ui.settings_sections_extras import refresh_extras

        refresh_extras(self)

    def _install_extra(self, kind: str) -> None:
        from app.ui.settings_sections_extras import install_extra

        install_extra(self, kind)

    def _on_extra_done(self, kind: str, ok: bool, log: str) -> None:
        from app.ui.settings_sections_extras import on_extra_done

        on_extra_done(self, kind, ok, log)

    def _build_buttons(self) -> QHBoxLayout:
        """Dialog buttons row (backup left, Cancel/Save right)."""
        bar = QHBoxLayout()
        self.btn_backup_export = QPushButton("Export...")
        self.btn_backup_export.setToolTip("Save all settings to a .json backup file")
        self.btn_backup_export.setAccessibleName("Export settings backup")
        self.btn_backup_export.clicked.connect(self._on_export_backup)
        bar.addWidget(self.btn_backup_export)
        self.btn_backup_import = QPushButton("Import...")
        self.btn_backup_import.setToolTip("Restore settings from a .json backup file")
        self.btn_backup_import.setAccessibleName("Import settings backup")
        self.btn_backup_import.clicked.connect(self._on_import_backup)
        bar.addWidget(self.btn_backup_import)
        bar.addStretch()
        self.btn_cancel = QPushButton("Cancel")
        self.btn_cancel.setAccessibleName("Cancel without saving")
        self.btn_cancel.clicked.connect(self.reject)
        bar.addWidget(self.btn_cancel)
        self.btn_ok = QPushButton("Save")
        self.btn_ok.setObjectName("exportBtn")
        self.btn_ok.setToolTip("Validate and save all sections (Enter)")
        self.btn_ok.setAccessibleName("Save settings")
        self.btn_ok.setAccessibleDescription("Validates every section, then saves")
        self.btn_ok.setDefault(True)
        self.btn_ok.clicked.connect(self._on_save)
        bar.addWidget(self.btn_ok)
        return bar

    # -- slots (delegating to their section module) --
    def _browse(self) -> None:
        from app.ui.settings_sections_output import browse_output

        browse_output(self)

    def _reset(self) -> None:
        from app.ui.settings_sections_output import reset_output

        reset_output(self)

    def _open_folder(self) -> None:
        from app.ui.settings_sections_output import open_output_folder

        open_output_folder(self)

    def _open_data(self) -> None:
        from app.ui.settings_sections_general import open_data_folder

        open_data_folder(self)

    def _clear_recent_label(self) -> None:
        from app.ui.settings_sections_general import clear_recent_label

        clear_recent_label(self)

    def _refresh_hint(self) -> None:
        from app.ui.settings_sections_output import refresh_output_hint

        refresh_output_hint(self)

    def _validate_output(self) -> str | None:
        from app.ui.settings_sections_output import validate_output

        return validate_output(self)

    def _refresh_export_state(self) -> None:
        from app.ui.settings_sections_export import refresh_export_state

        refresh_export_state(self)

    def _validate_export(self) -> str | None:
        from app.ui.settings_sections_export import validate_export

        return validate_export(self)

    def validate_all(self) -> list:
        """All section errors (blocking first). Only output blocks Save."""
        errs = []
        out_err = self._validate_output()
        if out_err:
            errs.append(("Output", out_err))
        return errs

    def _focus_section(self, name: str) -> None:
        try:
            idx = list(self.SECTIONS).index(name)
        except ValueError:
            return
        try:
            self.nav_sections.setCurrentRow(idx)
            self.stack_sections.setCurrentIndex(idx)
        except Exception:  # noqa: BLE001
            pass

    def _on_save(self) -> None:
        errs = self.validate_all()
        if errs:
            section, msg = errs[0]
            self._focus_section(section)
            try:
                self.edit_out.setFocus()
            except Exception:  # noqa: BLE001
                pass
            return
        if self._validate_export():
            self.chk_image.setChecked(True)
            self._refresh_export_state()
        self.accept()

    def _on_export_backup(self) -> None:
        """Save dialog values + stored prefs to a .json backup file."""
        from PySide6.QtWidgets import QFileDialog

        from app.export_prefs import apply_dialog_values, load_prefs, normalize_prefs, save_prefs

        path, _ = QFileDialog.getSaveFileName(
            self, "Export settings", "trakkart-settings.json", "JSON (*.json)")
        if not path:
            return
        try:
            prefs = apply_dialog_values(load_prefs(self._prefs_path), self.values())
            normalize_prefs(prefs)
            save_prefs(prefs, path)
            self.lbl_out_hint.setText(f"Backup saved: {path}")
            self.lbl_out_hint.setAccessibleDescription(f"Backup saved: {path}")
        except Exception as e:  # noqa: BLE001
            self.lbl_out_hint.setText(f"Backup failed: {e}")
            self.lbl_out_hint.setAccessibleDescription(f"Backup failed: {e}")
        try:
            self._focus_section("Output")
        except Exception:  # noqa: BLE001
            pass

    def _on_import_backup(self) -> None:
        """Load a .json backup file into the dialog (Save to apply)."""
        from PySide6.QtWidgets import QFileDialog, QMessageBox

        from app.export_prefs import load_backup_file

        path, _ = QFileDialog.getOpenFileName(
            self, "Import settings", "", "JSON (*.json)")
        if not path:
            return
        try:
            prefs = load_backup_file(path)
        except ValueError as e:
            QMessageBox.warning(self, "Settings", f"Could not import:\n{e}")
            return
        self._set_values(prefs)
        self._refresh_hint()
        self._refresh_export_state()

    def _set_values(self, prefs) -> None:
        """Refresh every widget from prefs (backup import)."""
        self.edit_out.setText(str(getattr(prefs, "out_dir", "") or ""))
        self.cmb_format.setCurrentText(str(getattr(prefs, "format", "png")))
        self.spn_quality.setValue(max(1, min(100, int(getattr(prefs, "quality", 90)))))
        size = max(self._min_side, min(self._max_side, int(getattr(prefs, "size", 3000))))
        self.spn_size.setValue(size)
        self.chk_image.setChecked(bool(getattr(prefs, "image", True)))
        self.chk_thumb.setChecked(bool(getattr(prefs, "thumb_1080p", True)))
        self.chk_vector.setChecked(bool(getattr(prefs, "vector", False)))
        self.chk_anim.setChecked(bool(getattr(prefs, "anim", False)))
        self.chk_meta.setChecked(bool(getattr(prefs, "metadata", True)))
        self.spn_jobs.setValue(max(1, min(8, int(getattr(prefs, "jobs", 1)))))
        self.chk_drop.setChecked(bool(getattr(prefs, "drop_batch", False)))
        vp = str(getattr(prefs, "viewport", "live")).lower()
        self.cmb_viewport.setCurrentText(vp if vp in ("full", "live", "still") else "live")
        self.chk_session.setChecked(bool(getattr(prefs, "restore_session", True)))
        try:
            self._refresh_hint()
            self._refresh_export_state()
        except Exception:  # noqa: BLE001
            pass

    # -- result --
    def values(self) -> dict:
        """Validated settings dict. Only valid after Accept."""
        return {
            "out_dir": self.edit_out.text().strip(),
            "format": self.cmb_format.currentText(),
            "quality": int(self.spn_quality.value()),
            "size": int(self.spn_size.value()),
            "image": self.chk_image.isChecked(),
            "thumb_1080p": self.chk_thumb.isChecked(),
            "vector": self.chk_vector.isChecked(),
            "anim": self.chk_anim.isChecked(),
            "metadata": self.chk_meta.isChecked(),
            "jobs": int(self.spn_jobs.value()),
            "drop_batch": bool(self.chk_drop.isChecked()),
            "viewport": str(self.cmb_viewport.currentText()),
            "restore_session": bool(self.chk_session.isChecked()),
            "clear_recents": bool(self._recents_cleared),
        }


__all__ = ["SettingsDialog"]
