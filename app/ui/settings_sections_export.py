"""Settings dialog — Export defaults section.

Owns the format/quality/size row, the output checkboxes and the
at-least-one-output validator. ``SettingsDialog`` calls
``build_export_section`` in order; controls, order, texts and defaults
are unchanged.
"""

from __future__ import annotations


def build_export_section(dlg, prefs):
    """Create the Export defaults page: format/quality/size + checks."""
    from PySide6.QtWidgets import QCheckBox, QGroupBox, QHBoxLayout, QLabel, QSpinBox, QVBoxLayout

    from app.ui.dialog_fields import build_format_quality

    exp_box = QGroupBox("Export defaults")
    exp_col = QVBoxLayout(exp_box)
    fmt_row = QHBoxLayout()
    lbl_fmt = QLabel("Format:")
    fmt_row.addWidget(lbl_fmt)
    dlg.cmb_format, dlg.spn_quality = build_format_quality(
        str(getattr(prefs, "format", "png")), getattr(prefs, "quality", 90))
    lbl_fmt.setBuddy(dlg.cmb_format)
    dlg.cmb_format.setAccessibleName("Export format")
    fmt_row.addWidget(dlg.cmb_format)
    lbl_q = QLabel("Quality:")
    fmt_row.addWidget(lbl_q)
    dlg.spn_quality.setToolTip("Quality for JPG/WebP (PNG ignores it)")
    lbl_q.setBuddy(dlg.spn_quality)
    dlg.spn_quality.setAccessibleName("Export quality")
    fmt_row.addWidget(dlg.spn_quality)
    lbl_size = QLabel("Size:")
    fmt_row.addWidget(lbl_size)
    dlg.spn_size = QSpinBox()
    dlg.spn_size.setRange(dlg._min_side, dlg._max_side)
    try:
        dlg.spn_size.setValue(max(dlg._min_side, min(dlg._max_side, int(getattr(prefs, "size", 3000)))))
    except (TypeError, ValueError):
        dlg.spn_size.setValue(3000)
    # R2: display-only (R1 record-only prefs.size: nothing reads it, the
    # canvas rules the export). Disabled, not removed: values() still
    # carries the record for old-JSON/backups and tests read it.
    dlg.spn_size.setEnabled(False)
    dlg.spn_size.setToolTip("Display-only: the canvas rules the export size")
    dlg.spn_size.setAccessibleName("Export size (display-only, canvas rules)")
    dlg.spn_size.setAccessibleDescription(
        "Last exported canvas size, read-only. The canvas rules the export.")
    lbl_size.setBuddy(dlg.spn_size)
    fmt_row.addWidget(dlg.spn_size)
    exp_col.addLayout(fmt_row)
    dlg.lbl_size_note = QLabel("Size is display-only — the canvas rules the export.")
    dlg.lbl_size_note.setObjectName("subtitleLabel")
    dlg.lbl_size_note.setWordWrap(True)
    dlg.lbl_size_note.setAccessibleName("Export size note")
    dlg.lbl_size_note.setAccessibleDescription(
        "Size is display-only: the canvas rules the export size.")
    exp_col.addWidget(dlg.lbl_size_note)
    dlg.chk_image = QCheckBox("Main image")
    dlg.chk_image.setChecked(bool(getattr(prefs, "image", True)))
    dlg.chk_thumb = QCheckBox("Social thumb 1080p")
    dlg.chk_thumb.setChecked(bool(getattr(prefs, "thumb_1080p", True)))
    dlg.chk_vector = QCheckBox("Vector SVG")
    dlg.chk_vector.setChecked(bool(getattr(prefs, "vector", False)))
    dlg.chk_anim = QCheckBox("Animation GIF")
    dlg.chk_anim.setChecked(bool(getattr(prefs, "anim", False)))
    dlg.chk_meta = QCheckBox("Metadata JSON")
    dlg.chk_meta.setChecked(bool(getattr(prefs, "metadata", True)))
    for chk in (dlg.chk_image, dlg.chk_thumb, dlg.chk_vector,
                dlg.chk_anim, dlg.chk_meta):
        chk.setAccessibleDescription("Export output toggle")
        try:
            chk.toggled.connect(lambda _c: dlg._refresh_export_state())
        except Exception:  # noqa: BLE001
            pass
        exp_col.addWidget(chk)
    dlg.lbl_export_error = QLabel()
    dlg.lbl_export_error.setWordWrap(True)
    dlg.lbl_export_error.setProperty("warning", False)
    dlg.lbl_export_error.setAccessibleName("Export outputs error")
    exp_col.addWidget(dlg.lbl_export_error)
    return exp_box


def refresh_export_state(dlg) -> None:
    """Refresh the at-least-one-output error label."""
    err = validate_export(dlg)
    try:
        dlg.lbl_export_error.setText(err or "")
        dlg.lbl_export_error.setProperty("warning", bool(err))
        dlg.lbl_export_error.setAccessibleDescription(err or "Export outputs valid")
        st = dlg.lbl_export_error.style()
        st.unpolish(dlg.lbl_export_error)
        st.polish(dlg.lbl_export_error)
    except Exception:  # noqa: BLE001
        pass


def validate_export(dlg) -> str | None:
    """At least one output must stay on (Save auto-fixes, this warns first)."""
    if not dlg.chk_image.isChecked() and not dlg.chk_thumb.isChecked() \
            and not dlg.chk_vector.isChecked() and not dlg.chk_anim.isChecked() \
            and not dlg.chk_meta.isChecked():
        return "All outputs are off — Save will re-enable Main image."
    return None


__all__ = ["build_export_section", "refresh_export_state", "validate_export"]
