"""Export dialog — Stills section.

Owns the still-output checkboxes (main image, social thumb, vector, black
vector, social pack, print TIFF, metadata) and the "Stills:" grid.
Format-level checkboxes (``chk_lossless`` / ``chk_icc``) are created with the
base section in ``app.ui.export_plan`` and only laid out here.
``ExportDialog`` calls ``build_stills_section`` in order; layout, texts and
defaults are unchanged.
"""

from __future__ import annotations


def build_stills_section(dlg, col, selection, *, social: bool = False,
                         tiff: bool = False) -> None:
    """Create still checkboxes + the "Stills:" grid (no signal wiring)."""
    from PySide6.QtWidgets import QCheckBox, QGridLayout

    from app.ui.panels.widgets import hlab

    dlg.chk_image = QCheckBox("Main image")
    dlg.chk_thumb = QCheckBox("Social thumb (1080p)")
    dlg.chk_vector = QCheckBox("Vector SVG")
    dlg.chk_meta = QCheckBox("Metadata JSON")
    dlg.chk_black = QCheckBox("Black vector (print ink only)")
    dlg.chk_black.setToolTip("SVG with black ink on transparent (no paper rects)")
    dlg.chk_black.setChecked(bool(getattr(selection, "black_vector", False)))
    sel = selection
    dlg.chk_image.setChecked(sel.image)
    dlg.chk_thumb.setChecked(sel.thumb_1080p)
    dlg.chk_vector.setChecked(sel.vector)
    dlg.chk_vector.setToolTip("Vector for logos/merch (no post-fx)")
    dlg.chk_meta.setChecked(sel.metadata)
    dlg.chk_tiff = QCheckBox("Print TIFF (LZW)")
    dlg.chk_tiff.setChecked(bool(tiff))
    dlg.chk_tiff.setToolTip("Full-doc lossless TIFF with DPI tags for stores/print")
    dlg.chk_social = QCheckBox("Social pack (16:9 + 9:16 + 1:1)")
    dlg.chk_social.setChecked(bool(social))
    dlg.chk_social.setToolTip("One click, same render: 1280×720 + 1080×1920 + 1080×1080, center-anchored (grids crop to center)")
    # -- grouped outputs, top to bottom: stills -> motion -> print --
    hlab(col, "Stills:")
    grid = QGridLayout()
    grid.setHorizontalSpacing(12)
    grid.setVerticalSpacing(2)
    stills = (dlg.chk_image, dlg.chk_thumb, dlg.chk_vector,
              dlg.chk_black, dlg.chk_social, dlg.chk_tiff,
              dlg.chk_meta, dlg.chk_lossless, dlg.chk_icc)
    for i, chk in enumerate(stills):
        grid.addWidget(chk, i // 2, i % 2)
    col.addLayout(grid)


def on_lossless(dlg) -> None:
    """Lossless toggle: format widgets off, plan refresh on."""
    on = dlg.chk_lossless.isChecked()
    dlg.cmb_format.setEnabled(not on)
    dlg.spn_quality.setEnabled(not on)
    dlg._refresh_plan()


__all__ = ["build_stills_section", "on_lossless"]
