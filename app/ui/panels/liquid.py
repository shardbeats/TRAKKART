"""LIQUID page: pre-dither liquid deformation (warp/goo/caustic).

Pattern of panels/morph.py: widget attribute names feed BINDINGS so
current_params() and presets keep working. The page only orders
controls; the recipe lives in the preset as pre_*.
"""

from __future__ import annotations

from PySide6.QtWidgets import QComboBox, QHBoxLayout, QLabel, QSpinBox, QVBoxLayout

from app.ui.panels.widgets import (
    hlab,
    labeled_slider,
    random_checkbox,
    roll_seed,
    seed_row,
    tight,
)


def build_liquid_section(win, g: QVBoxLayout) -> None:
    """Water chain details (warp/goo/caustic) + liquid timeline.
    Method recipes (water_oil/motor/...) parked 2026-11-30: no Method
    combo, no oil seed — see docs/superpowers/specs/2026-11-30-liquids-parked.md."""
    hlab(g, "Motion (liquid timeline, video/GIF):")
    frow = QHBoxLayout()
    frow.setSpacing(8)
    _flab = QLabel("Flow:")
    _flab.setFixedWidth(56)
    frow.addWidget(_flab)
    win.cmb_liquid_flow = QComboBox()
    win.cmb_liquid_flow.addItems(["sine", "linear", "pingpong"])
    win.cmb_liquid_flow.setToolTip("Timeline envelope: sine (legacy), linear "
                                   "(constant-speed), pingpong (there-and-back) "
                                   "(video/GIF; still shows the peak)")
    _flab.setBuddy(win.cmb_liquid_flow)
    tight(win.cmb_liquid_flow)
    win.cmb_liquid_flow.currentTextChanged.connect(lambda _: win._schedule_refresh())
    frow.addWidget(win.cmb_liquid_flow)
    frow.addStretch()
    g.addLayout(frow)
    srow = QHBoxLayout()
    srow.setSpacing(8)
    _slab = QLabel("Speed:")
    _slab.setFixedWidth(56)
    srow.addWidget(_slab)
    win.spn_liquid_speed = QSpinBox()
    _slab.setBuddy(win.spn_liquid_speed)
    win.spn_liquid_speed.setRange(1, 4)
    win.spn_liquid_speed.setValue(1)
    win.spn_liquid_speed.setFixedWidth(56)
    win.spn_liquid_speed.setToolTip("Traversals per clip 1-4 (integer: the joint stays shut) "
                                    "(video/GIF; still shows the peak)")
    win.spn_liquid_speed.valueChanged.connect(lambda _: win._schedule_refresh())
    srow.addWidget(win.spn_liquid_speed)
    srow.addStretch()
    g.addLayout(srow)
    win.sld_liquid_hold, _ = labeled_slider(win, g, "Hold:", 0, 30, 0,
                                            "Joint stills 0-3.0s (total pause, like MORPH hold) "
                                            "(video/GIF; still shows the peak)",
                                            div=10.0, unit="s")
    hlab(g, "Warp (domain warp, ink/marble):")
    win.sld_warp, _ = labeled_slider(win, g, "Warp:", 0, 200, 0,
                                     "Domain-warp displacement in px (0 = off)")
    win.sld_warp_scale, _ = labeled_slider(
        win, g, "Scale:", 5, 80, 20,
        "Warp noise frequency 0.5-8.0 (low = broad marble, high = fine ripple)",
        div=10.0, unit="×")
    win.sld_warp_rise, _ = labeled_slider(win, g, "Rise:", 0, 100, 0,
                                          "Upward lava drift 0-1.0 (0 = classic marble)",
                                          div=100.0, unit="×")
    win.sld_warp_drift, _ = labeled_slider(
        win, g, "Drift:", 0, 100, 100,
        "Rise slow-flow strength 0-1.0 (how hard it rises; tame per image)",
        div=100.0, unit="×")
    win.sld_warp_twist, _ = labeled_slider(
        win, g, "Twist:", 0, 100, 100,
        "Rise detail-twist strength 0-1.0 (how much it tangles; tame per image)",
        div=100.0, unit="×")
    seed_row(g, win, "spn_warp_seed", "btn_warp_dice", "Seed:", 0x51A7,
             "Deterministic warp field (same seed = same marble)",
             "Re-roll the warp field",
             lambda: roll_seed(win, "spn_warp_seed", "Warp"))
    random_checkbox(g, win, "chk_warp_random", "Full random (fresh detail every frame)",
                    "Opt-in: each animated frame re-rolls the fast detail "
                    "(slow flow stays stable). NOT loop-perfect, NOT reproducible "
                    "(still keeps the seeded peak).")
    hlab(g, "Goo (merging metaballs):")
    win.sld_goo, _ = labeled_slider(win, g, "Goo:", 0, 100, 0,
                                    "Mercury-merge lift 0-1.0 (0 = off)",
                                    div=100.0, unit="×")
    win.sld_goo_thresh, _ = labeled_slider(
        win, g, "Merge:", 0, 100, 50,
        "Merge threshold 0-1.0 (low = everything melts, high = lone drops)",
        div=100.0, unit="×")
    brow = QHBoxLayout()
    brow.setSpacing(8)
    _blob_lab = QLabel("Blobs:")
    _blob_lab.setFixedWidth(56)
    brow.addWidget(_blob_lab)
    win.spn_goo_blobs = QSpinBox()
    _blob_lab.setBuddy(win.spn_goo_blobs)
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
    random_checkbox(g, win, "chk_goo_random", "Full random (fresh blobs every frame)",
                    "Opt-in chaos: each animated frame gets a new blob layout. "
                    "NOT loop-perfect, NOT reproducible (still keeps the seeded peak).")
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
    random_checkbox(g, win, "chk_caustic_random", "Full random (fresh waves every frame)",
                    "Opt-in chaos: each animated frame gets a new wave set. "
                    "NOT loop-perfect, NOT reproducible (still keeps the seeded peak).")
    hlab(g, "Morpho (reaction-diffusion):")
    win.sld_morpho, _ = labeled_slider(win, g, "Morpho:", 0, 100, 0,
                                       "Reaction-diffusion lift 0-1.0 (0 = off)",
                                       div=100.0, unit="×")
    prow = QHBoxLayout()
    prow.setSpacing(8)
    _plab = QLabel("Preset:")
    _plab.setFixedWidth(56)
    prow.addWidget(_plab)
    win.cmb_morpho_preset = QComboBox()
    win.cmb_morpho_preset.addItems(["coral", "mitosis", "labyrinth"])
    win.cmb_morpho_preset.setToolTip("Growth pattern: coral, mitosis or labyrinth "
                                     "(still shows the peak)")
    _plab.setBuddy(win.cmb_morpho_preset)
    tight(win.cmb_morpho_preset)
    win.cmb_morpho_preset.currentTextChanged.connect(lambda _: win._schedule_refresh())
    prow.addWidget(win.cmb_morpho_preset)
    prow.addStretch()
    g.addLayout(prow)
    seed_row(g, win, "spn_morpho_seed", "btn_morpho_dice", "Seed:", 0xBEEF,
             "Deterministic growth pattern (same seed = same coral)",
             "Re-roll the growth pattern",
             lambda: roll_seed(win, "spn_morpho_seed", "Morpho"))
    random_checkbox(g, win, "chk_morpho_random", "Full random (fresh pattern every frame)",
                    "Opt-in chaos: each animated frame gets a new growth pattern. "
                    "NOT loop-perfect, NOT reproducible (still keeps the seeded peak).")
    hlab(g, "Ink (Stable-Fluids):")
    win.sld_ink, _ = labeled_slider(win, g, "Ink:", 0, 100, 0,
                                    "Stable-Fluids ink relief 0-1.0 (0 = off)",
                                    div=100.0, unit="×")
    seed_row(g, win, "spn_ink_seed", "btn_ink_dice", "Seed:", 0x1CE,
             "Deterministic splat layout (same seed = same ink)",
             "Re-roll the splat layout",
             lambda: roll_seed(win, "spn_ink_seed", "Ink"))
    random_checkbox(g, win, "chk_ink_random", "Full random (fresh splats every frame)",
                    "Opt-in chaos: each animated frame gets a new splat layout. "
                    "NOT loop-perfect, NOT reproducible (still keeps the seeded peak).")
