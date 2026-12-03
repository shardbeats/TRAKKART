"""Export dialog — Print & device section.

Owns the print checkboxes (ink separations, RISO trap, SP-404 still) and the
"Print & device:" grid. ``ExportDialog`` calls ``build_print_section`` in
order; layout, texts and defaults are unchanged.
"""

from __future__ import annotations


def build_print_section(dlg, col, *, sep: bool = False,
                        sep_trap: bool = False, sp404: bool = False) -> None:
    """Create print checkboxes + the "Print & device:" grid."""
    from PySide6.QtWidgets import QCheckBox, QGridLayout

    from app.ui.panels.widgets import hlab

    dlg.chk_sep = QCheckBox("Ink separations (print)")
    dlg.chk_sep.setChecked(bool(sep))
    dlg.chk_sep.setToolTip("One PNG per palette ink + registration marks (RISO/screen print)")
    dlg.chk_trap = QCheckBox("RISO trap (1px ink expand)")
    dlg.chk_trap.setChecked(bool(sep_trap))
    dlg.chk_trap.setToolTip("Expand every ink area by 1px so small misregistrations don't show white hairlines")
    dlg.chk_sp404 = QCheckBox("SP-404MKII BMP (128×64 1-bit)")
    dlg.chk_sp404.setChecked(bool(sp404))
    dlg.chk_sp404.setToolTip("Roland SP-404MKII still: one 128×64 1-bit BMP of the current image (rename it to startup_N/screen_saver_N yourself)")
    hlab(col, "Print & device:")
    print_grid = QGridLayout()
    print_grid.setHorizontalSpacing(12)
    print_grid.setVerticalSpacing(2)
    print_grid.addWidget(dlg.chk_sep, 0, 0)
    print_grid.addWidget(dlg.chk_trap, 0, 1)
    print_grid.addWidget(dlg.chk_sp404, 1, 0, 1, 2)
    col.addLayout(print_grid)


__all__ = ["build_print_section"]
