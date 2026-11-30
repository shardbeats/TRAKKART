"""LIQUID page: pre-dither liquid deformation (warp/goo/caustic).

Pattern of panels/morph.py: widget attribute names feed BINDINGS so
current_params() and presets keep working. The page only orders
controls; the recipe lives in the preset as pre_*.
"""

from __future__ import annotations

from PySide6.QtWidgets import QVBoxLayout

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
