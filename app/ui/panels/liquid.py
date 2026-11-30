"""LIQUID page: pre-dither liquid deformation (warp/goo/caustic).

Pattern of panels/morph.py: widget attribute names feed BINDINGS so
current_params() and presets keep working. The page only orders
controls; the recipe lives in the preset as pre_*.
"""

from __future__ import annotations

from PySide6.QtWidgets import QHBoxLayout, QLabel, QSpinBox, QVBoxLayout

from app.ui.panels.widgets import hlab, labeled_slider, roll_seed, seed_row


def build_liquid_section(win, g: QVBoxLayout) -> None:
    """Warp block (E1). Goo (E2) and caustic (E3) extend below."""
    hlab(g, "Warp (domain warp, ink/marble):")
    win.sld_warp, _ = labeled_slider(win, g, "Warp:", 0, 200, 0,
                                     "Domain-warp displacement in px (0 = off)")
    win.sld_warp_scale, _ = labeled_slider(
        win, g, "Scale:", 5, 80, 20,
        "Warp noise frequency 0.5-8.0 (low = broad marble, high = fine ripple)",
        div=10.0, unit="×")
    seed_row(g, win, "spn_warp_seed", "btn_warp_dice", "Seed:", 0x51A7,
             "Deterministic warp field (same seed = same marble)",
             "Re-roll the warp field",
             lambda: roll_seed(win, "spn_warp_seed", "Warp"))
    hlab(g, "Goo (merging metaballs):")
    win.sld_goo, _ = labeled_slider(win, g, "Goo:", 0, 100, 0,
                                    "Mercury-merge lift 0-1.0 (0 = off)",
                                    div=100.0, unit="×")
    win.sld_goo_thresh, _ = labeled_slider(
        win, g, "Merge:", 0, 100, 50,
        "Merge threshold 0-1.0 (low = everything melts, high = lone drops)",
        div=100.0, unit="×")
    brow = QHBoxLayout()
    _blob_lab = QLabel("Blobs:")
    _blob_lab.setFixedWidth(56)
    brow.addWidget(_blob_lab)
    win.spn_goo_blobs = QSpinBox()
    win.spn_goo_blobs.setRange(1, 24)
    win.spn_goo_blobs.setValue(6)
    win.spn_goo_blobs.setFixedWidth(56)
    win.spn_goo_blobs.setToolTip("Blob count 1-24 (more = livelier merge)")
    win.spn_goo_blobs.valueChanged.connect(lambda _: win._schedule_refresh())
    brow.addWidget(win.spn_goo_blobs)
    brow.addStretch()
    g.addLayout(brow)
    seed_row(g, win, "spn_goo_seed", "btn_goo_dice", "Seed:", 0x607,
             "Deterministic blob layout (same seed = same merge)",
             "Re-roll the blob layout",
             lambda: roll_seed(win, "spn_goo_seed", "Goo"))
    hlab(g, "Caustic (water filaments):")
    win.sld_caustic, _ = labeled_slider(win, g, "Caustic:", 0, 100, 0,
                                        "Water-filament shimmer 0-1.0 (0 = off)",
                                        div=100.0, unit="×")
    win.sld_caustic_scale, _ = labeled_slider(
        win, g, "Scale:", 5, 80, 20,
        "Filament frequency 0.5-8.0 (low = broad webs, high = fine lace)",
        div=10.0, unit="×")
    seed_row(g, win, "spn_caustic_seed", "btn_caustic_dice", "Seed:", 0xCA57,
             "Deterministic wave directions (same seed = same water)",
             "Re-roll the wave directions",
             lambda: roll_seed(win, "spn_caustic_seed", "Caustic"))
