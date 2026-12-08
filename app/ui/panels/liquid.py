"""LIQUID page: pre-dither liquid deformation (warp/goo/caustic).

Pattern of panels/morph.py: widget attribute names feed BINDINGS so
current_params() and presets keep working. The page only orders
controls; the recipe lives in the preset as pre_*.
"""

from __future__ import annotations

from PySide6.QtWidgets import QComboBox, QHBoxLayout, QLabel, QSpinBox, QVBoxLayout

from app.ui.panels.widgets import (
    collapsible_group,
    hlab,
    labeled_slider,
    random_checkbox,
    roll_seed,
    seed_row,
    spin_row,
    tight,
)


def _side_row(parent, label_text: str, widget, tip: str = "") -> QHBoxLayout:
    """Compact [120px label | control | stretch] row with buddy wired.

    120px matches `labeled_slider`: every control on the page shares one
    left edge. Only the Splats/Spread double row stays compact (56px):
    at 120px it would exceed the 320px panel.
    """
    row = QHBoxLayout()
    row.setSpacing(8)
    lab = QLabel(label_text)
    lab.setFixedWidth(120)
    lab.setBuddy(widget)
    if tip:
        lab.setToolTip(tip)
    row.addWidget(lab)
    row.addWidget(widget)
    row.addStretch(1)
    parent.addLayout(row)
    return row


def build_liquid_section(win, g: QVBoxLayout) -> None:
    """Water chain details (warp/goo/caustic) + liquid timeline.
    Method recipes (water_oil/motor/...) parked 2026-11-30: no Method
    combo, no oil seed — see docs/superpowers/specs/2026-11-30-liquids-parked.md."""
    try:
        win._liquid_box = g.parentWidget()
    except Exception:  # noqa: BLE001
        pass
    hlab(g, "Motion (liquid timeline, video/GIF):")
    flow_tip = ("Timeline envelope: sine (legacy), linear "
                "(constant-speed), pingpong (there-and-back) "
                "(video/GIF; still shows the peak)")
    win.cmb_liquid_flow = QComboBox()
    win.cmb_liquid_flow.addItems(["sine", "linear", "pingpong"])
    win.cmb_liquid_flow.setToolTip(flow_tip)
    win.cmb_liquid_flow.setAccessibleName("Liquid flow")
    win.cmb_liquid_flow.setAccessibleDescription(flow_tip)
    tight(win.cmb_liquid_flow)
    win.cmb_liquid_flow.currentTextChanged.connect(lambda _: win._schedule_refresh())
    _side_row(g, "Flow:", win.cmb_liquid_flow, flow_tip)
    speed_tip = ("Traversals per clip 1-4 (integer: the joint stays shut) "
                 "(video/GIF; still shows the peak)")
    win.spn_liquid_speed = QSpinBox()
    win.spn_liquid_speed.setRange(1, 4)
    win.spn_liquid_speed.setValue(1)
    win.spn_liquid_speed.setFixedWidth(56)
    win.spn_liquid_speed.setToolTip(speed_tip)
    win.spn_liquid_speed.setAccessibleName("Liquid speed")
    win.spn_liquid_speed.setAccessibleDescription(speed_tip)
    win.spn_liquid_speed.valueChanged.connect(lambda _: win._schedule_refresh())
    _side_row(g, "Speed:", win.spn_liquid_speed, speed_tip)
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
    blobs_tip = "Blob count 1-24 (more = livelier merge)"
    win.spn_goo_blobs = QSpinBox()
    win.spn_goo_blobs.setRange(1, 24)
    win.spn_goo_blobs.setValue(6)
    win.spn_goo_blobs.setFixedWidth(56)
    win.spn_goo_blobs.setToolTip(blobs_tip)
    win.spn_goo_blobs.setAccessibleName("Goo blob count")
    win.spn_goo_blobs.setAccessibleDescription(blobs_tip)
    win.spn_goo_blobs.valueChanged.connect(lambda _: win._schedule_refresh())
    _side_row(g, "Blobs:", win.spn_goo_blobs, blobs_tip)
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
    preset_tip = ("Growth pattern: coral, mitosis or labyrinth "
                  "(still shows the peak)")
    win.cmb_morpho_preset = QComboBox()
    win.cmb_morpho_preset.addItems(["coral", "mitosis", "labyrinth"])
    win.cmb_morpho_preset.setToolTip(preset_tip)
    win.cmb_morpho_preset.setAccessibleName("Morpho preset")
    win.cmb_morpho_preset.setAccessibleDescription(preset_tip)
    tight(win.cmb_morpho_preset)
    win.cmb_morpho_preset.currentTextChanged.connect(lambda _: win._schedule_refresh())
    _side_row(g, "Preset:", win.cmb_morpho_preset, preset_tip)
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
    win.sld_ink_deform, _ = labeled_slider(
        win, g, "Deform:", 0, 100, 50,
        "Drags the photo with the flow 0-1 (0 = pigment only, 1 = deformed image)",
        div=100.0, unit="×")
    win.sld_ink_scale, _ = labeled_slider(
        win, g, "Scale:", 25, 250, 100,
        "Splat size 0.25-2.5× (small buds vs dense masses)",
        div=100.0, unit="×")
    win.sld_ink_flow, _ = labeled_slider(
        win, g, "Flow:", 10, 250, 115,
        "Momentum 0.1-2.5× (how far the ink is dragged and stretched)",
        div=100.0, unit="×")
    win.sld_ink_swirl, _ = labeled_slider(
        win, g, "Swirl:", 0, 250, 100,
        "Tangential curls 0-2.5× (0 = straight bursts, high = volutes)",
        div=100.0, unit="×")
    win.sld_ink_density, _ = labeled_slider(
        win, g, "Density:", 0, 100, 50,
        "Alpha curve: 0 = light veils with white, 100 = dense black masses",
        div=100.0, unit="×")
    irow = QHBoxLayout()
    irow.setSpacing(8)
    for _label, _attr, _lo, _hi, _val, _tip in (
            ("Splats:", "spn_ink_splats", 3, 24, 12,
             "Injection count 3-24 (more = more independent blooms)"),
            ("Spread:", "spn_ink_spread", 4, 60, 30,
             "Injection window in steps 4-60 (short punch vs continuous flow)")):
        _lab = QLabel(_label)
        _lab.setFixedWidth(56)
        _spn = QSpinBox()
        _spn.setRange(_lo, _hi)
        _spn.setValue(_val)
        _spn.setFixedWidth(56)
        _spn.setAccessibleName(_label)
        _spn.setToolTip(_tip)
        _spn.setAccessibleDescription(_tip)
        _lab.setBuddy(_spn)
        _spn.valueChanged.connect(lambda _: win._schedule_refresh())
        setattr(win, _attr, _spn)
        irow.addWidget(_lab)
        irow.addWidget(_spn)
    irow.addStretch()
    g.addLayout(irow)
    win.sld_ink_detail, _ = labeled_slider(
        win, g, "Detail:", 0, 100, 35,
        "Filament sharpness 0-1 (0 = soft dye, 1 = crisp tendrils)",
        div=100.0, unit="×")
    seed_row(g, win, "spn_ink_seed", "btn_ink_dice", "Seed:", 0x1CE,
             "Deterministic splat layout (same seed = same ink)",
             "Re-roll the splat layout",
             lambda: roll_seed(win, "spn_ink_seed", "Ink"))
    random_checkbox(g, win, "chk_ink_random", "Full random (fresh splats every frame)",
                    "Opt-in chaos: each animated frame gets a new splat layout. "
                    "NOT loop-perfect, NOT reproducible (still keeps the seeded peak).")
    adv = collapsible_group(g, "Advanced", expanded=False)
    win.sld_ink_vorticity, _ = labeled_slider(
        win, adv, "Vorticity:", 0, 600, 200,
        "Curl confinement 0-60 (higher keeps more ripples alive)",
        div=10.0)
    win.sld_ink_vel_diss, _ = labeled_slider(
        win, adv, "Velocity fade:", 0, 100, 18,
        "Velocity dissipation per step 0-1 (low = longer momentum)",
        div=100.0)
    win.sld_ink_dye_diss, _ = labeled_slider(
        win, adv, "Dye fade:", 0, 100, 24,
        "Dye dissipation per step 0-1 (low = thin filaments survive)",
        div=100.0)
    win.sld_ink_dye_gain, _ = labeled_slider(
        win, adv, "Dye gain:", 50, 500, 250,
        "Dye mass added per splat 0.5-5 (higher = darker injection)",
        div=100.0)
    win.sld_ink_sigma, _ = labeled_slider(
        win, adv, "Splat size:", 30, 150, 80,
        "Base splat radius 0.3-1.5× of the blob radius",
        div=100.0, unit="×")
    win.spn_ink_pressure = spin_row(
        adv, "Pressure:", 8, 48, 24,
        "Jacobi pressure iterations 8-48 (more = cleaner flow, slower)")
    win.sld_ink_cfl, _ = labeled_slider(
        win, adv, "CFL:", 50, 300, 120,
        "Max displacement per step 0.5-3 in velocity cells (higher = faster)",
        div=100.0)

    def _side_combo(parent, attr, label, items, default, tip):
        row = QHBoxLayout()
        row.setSpacing(8)
        lab = QLabel(label)
        lab.setMinimumWidth(120)
        cmb = QComboBox()
        cmb.addItems(items)
        cmb.setCurrentText(default)
        cmb.setToolTip(tip)
        cmb.setAccessibleName(label)
        cmb.setAccessibleDescription(tip)
        lab.setBuddy(cmb)
        tight(cmb)
        cmb.currentTextChanged.connect(lambda _: win._schedule_refresh())
        row.addWidget(lab)
        row.addWidget(cmb)
        row.addStretch()
        parent.addLayout(row)
        setattr(win, attr, cmb)

    _side_combo(adv, "cmb_ink_vel_side", "Velocity grid:", ["96", "128", "160"], "128",
                "Velocity/pressure grid resolution (higher = finer flow, slower)")
    _side_combo(adv, "cmb_ink_dye_side", "Dye grid:", ["256", "384", "512", "640"], "512",
                "Dye grid cap (higher = finer filaments, slower)")
