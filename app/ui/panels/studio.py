"""Studio sections: motif, FX stack, custom palette.

Split out of app/ui/panels.py (mechanical move, no logic change).
"""

from __future__ import annotations

from PySide6.QtWidgets import (
    QComboBox,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)
from app.ui.panels.widgets import (
    ROW_SPACING,
    SPIN_W,
    hlab,
    labeled_slider,
    roll_seed,
    seed_row,
    spin_row,
    tight,
)


def build_motif_section(win, g: QVBoxLayout) -> None:
    """Motif: 4 luminance bands -> shape + size.

    Kept simple on purpose. The `motif` method reads this config;
    every other method ignores it.
    """
    from app.motif import BAND_NAMES, SHAPES

    box = QWidget()
    lay = QVBoxLayout(box)
    lay.setSpacing(ROW_SPACING)
    lay.setContentsMargins(0, 0, 0, 0)
    hlab(lay, "Bands → shape/size (method `motif`):")
    for i, band in enumerate(BAND_NAMES):
        row = QHBoxLayout()
        row.setSpacing(ROW_SPACING)
        row.addWidget(QLabel(f"{band}:"))
        cmb = QComboBox()
        tight(cmb, 8)
        cmb.addItems(list(SHAPES))
        cmb.setCurrentText(["dot", "line", "cross", "square"][i])
        cmb.setToolTip(f"Shape for {band} band")
        cmb.currentTextChanged.connect(lambda _: win._schedule_refresh())
        row.addWidget(cmb, 1)
        setattr(win, f"cmb_motif_{i}", cmb)
        spn = QSpinBox()
        spn.setRange(1, 4)
        spn.setValue(2)
        spn.setFixedWidth(SPIN_W)
        spn.setToolTip(f"Size 1-4 for {band}")
        spn.valueChanged.connect(lambda _: win._schedule_refresh())
        row.addWidget(spn)
        setattr(win, f"spn_motif_{i}", spn)
        lay.addLayout(row)
    g.addWidget(box)
    win._motif_box = box


def build_fx_stack_section(win, g: QVBoxLayout) -> None:
    """Reorderable FX STACK (v1.2): order + on/off. Params live in the
    existing sliders (single source); here only order and toggle."""
    from PySide6.QtWidgets import QListWidget

    hlab(g, "FX stack (order matters):")
    win.fx_list = QListWidget()
    win.fx_list.setMinimumHeight(150)
    win.fx_list.setMaximumHeight(220)
    win.fx_list.setToolTip("Uncheck to bypass · select + ▲/▼ to reorder · params in sliders below")
    win.fx_list.itemChanged.connect(lambda _item: win._on_fx_toggled())
    win.fx_list.itemSelectionChanged.connect(lambda: None)
    g.addWidget(win.fx_list)
    row = QHBoxLayout()
    row.setSpacing(ROW_SPACING)
    win.btn_fx_up = QPushButton("▲")
    win.btn_fx_up.setFixedWidth(40)
    win.btn_fx_up.setToolTip("Move selected FX up")
    win.btn_fx_up.setAccessibleName("Move selected FX up")
    win.btn_fx_up.clicked.connect(win._on_fx_move_up)
    row.addWidget(win.btn_fx_up)
    win.btn_fx_down = QPushButton("▼")
    win.btn_fx_down.setFixedWidth(40)
    win.btn_fx_down.setToolTip("Move selected FX down")
    win.btn_fx_down.setAccessibleName("Move selected FX down")
    win.btn_fx_down.clicked.connect(win._on_fx_move_down)
    row.addWidget(win.btn_fx_down)
    row.addWidget(QLabel("Add:"))
    win.cmb_fx_add = QComboBox()
    tight(win.cmb_fx_add, 14)
    win.cmb_fx_add.setToolTip("Re-enable a bypassed FX")
    win.cmb_fx_add.currentTextChanged.connect(win._on_fx_add)
    row.addWidget(win.cmb_fx_add, 1)
    g.addLayout(row)
    win.sld_jpeg, _ = labeled_slider(win, g, "JPEG:", 0, 100, 0, "JPEG glitch 0=off")
    win.sld_postblur, _ = labeled_slider(win, g, "Post blur:", 0, 50, 0, "Post-dither blur 0.0-5.0", div=10.0)
    win.spn_postsharp = spin_row(g, "Post sharp:", 0, 3, 0, "Post-dither sharpen 0-3")
    win.spn_postsharp.valueChanged.connect(lambda _: win._schedule_refresh())
    hlab(g, "Paste-Up (paper texture):")
    paste_row = QHBoxLayout()
    paste_row.setSpacing(ROW_SPACING)
    paste_row.addWidget(QLabel("Paper:"))
    win.cmb_paste = QComboBox()
    win.cmb_paste.addItems(["off", "paper", "riso", "fiber"])
    tight(win.cmb_paste, 8)
    win.cmb_paste.setToolTip("Procedural paper overlay (post-dither stack FX)")
    win.cmb_paste.currentTextChanged.connect(lambda _: win._schedule_refresh())
    paste_row.addWidget(win.cmb_paste, 1)
    paste_row.addWidget(QLabel("Blend:"))
    win.cmb_paste_blend = QComboBox()
    win.cmb_paste_blend.addItems(["overlay", "multiply", "screen"])
    tight(win.cmb_paste_blend, 10)
    win.cmb_paste_blend.setToolTip("Paste-Up blend mode")
    win.cmb_paste_blend.currentTextChanged.connect(lambda _: win._schedule_refresh())
    paste_row.addWidget(win.cmb_paste_blend, 1)
    g.addLayout(paste_row)
    win.sld_paste_op, _ = labeled_slider(win, g, "Paste:", 0, 100, 0, "Paste-Up opacity 0=off", unit="%")
    seed_row(g, win, "spn_paste_seed", "btn_paste_dice", "Seed:", 0x9A57,
             "Paper fiber pattern 0-999999 (same seed = same fibers)",
             "Re-roll the paper fibers",
             lambda: roll_seed(win, "spn_paste_seed", "Paste-Up"))
    win.fx_stack_data: list = []


def build_mosh_section(win, g: QVBoxLayout) -> None:
    """DATAMOSH page: flavor + amount + feature size + seed variation.

    Params live here; order lives in the FX STACK (v1.2 rule). Amount 0
    disables every flavor (off-safe). The dice re-rolls the seed.
    """
    from app.mosh import MOSH_MODES

    mode_row = QHBoxLayout()
    mode_row.setSpacing(ROW_SPACING)
    mode_row.addWidget(QLabel("Mode:"))
    win.cmb_mosh_mode = QComboBox()
    tight(win.cmb_mosh_mode, 10)
    win.cmb_mosh_mode.addItems(list(MOSH_MODES))
    win.cmb_mosh_mode.setToolTip("Datamosh flavor: blocks/smear/ghost/rows/chroma/crush/speckle/bleed/hold/tear/vsort/drip/prism")
    win.cmb_mosh_mode.currentTextChanged.connect(lambda _: win._schedule_refresh())
    mode_row.addWidget(win.cmb_mosh_mode, 1)
    g.addLayout(mode_row)
    win.sld_mosh, _ = labeled_slider(win, g, "Amount:", 0, 100, 0, "Datamosh amount 0=off", unit="%")
    win.sld_mosh_size, _ = labeled_slider(
        win, g, "Size:", 10, 200, 100, "Feature scale % (100 = classic)", unit="%")
    seed_row(g, win, "spn_mosh_seed", "btn_mosh_dice", "Variation:", 0,
             "Seed variation 0-999999: re-rolls the damage",
             "Re-roll the damage pattern",
             lambda: roll_seed(win, "spn_mosh_seed", "Datamosh"))
    hlab(g, "Pixel Sort:")
    win.spn_pixelsort = spin_row(g, "Sort:", 0, 255, 0, "Pixel sort threshold 0=off")
    win.spn_pixelsort.valueChanged.connect(lambda _: win._schedule_refresh())
    seed_row(g, win, "spn_pixelsort_seed", "btn_pixelsort_dice", "Sort seed:", 0x9150,
             "Pixel-sort pattern 0-999999 (same seed = same streaks)",
             "Re-roll the pixel-sort pattern",
             lambda: roll_seed(win, "spn_pixelsort_seed", "Sort"))


def build_drift_section(win, g: QVBoxLayout) -> None:
    """Signal Drift in DATAMOSH: same Preset fields as MOTION had.

    Single source (Preset drift_*): pattern/amount/speed shared with
    animation, position freezes the still (50 = mid-traverse, visible).
    Animation ignores position and sweeps 0->1 with speed.
    """
    hlab(g, "Signal Drift (pre-dither noise):")
    drow = QHBoxLayout()
    drow.setSpacing(ROW_SPACING)
    win.cmb_drift = QComboBox()
    win.cmb_drift.addItems(["off", "hum_bar", "roll", "crawl", "snow",
                            "weave", "flicker", "moire", "sweep", "jitter"])
    tight(win.cmb_drift, 10)
    win.cmb_drift.setToolTip("Retro-screen noise, full traverse per clip (loop-perfect)")
    win.cmb_drift.currentTextChanged.connect(lambda _: win._schedule_refresh())
    drow.addWidget(win.cmb_drift, 1)
    g.addLayout(drow)
    win.sld_drift, _ = labeled_slider(win, g, "Drift:", 0, 100, 0, "Signal Drift amount 0=off", unit="%")
    win.sld_drift_speed, _ = labeled_slider(win, g, "Speed:", 25, 400, 100,
                                            "Drift traversals per clip 0.25-4.0x (1 = full sweep)",
                                            div=100.0, unit="×")
    win.sld_drift_position, _ = labeled_slider(win, g, "Position:", 0, 100, 50,
                                               "Still freeze 0-100 (50 = mid-traverse, visible)", unit="%")
    seed_row(g, win, "spn_drift_seed", "btn_drift_dice", "Seed:", 0xD81F,
             "Drift mask pattern 0-999999 (same seed = same noise)",
             "Re-roll the drift pattern",
             lambda: roll_seed(win, "spn_drift_seed", "Drift"))


def build_custom_palette_section(win, g: QVBoxLayout) -> None:
    # Library: a loaded named palette = editable starting point.
    hlab(g, "Palette (editable swatches):")
    lib_row = QHBoxLayout()
    lib_row.setSpacing(ROW_SPACING)
    lib_row.addWidget(QLabel("Palette:"))
    win.cmb_pal_preset = QComboBox()
    tight(win.cmb_pal_preset, 14)
    win.cmb_pal_preset.setToolTip("Load a named palette as editable swatches")
    win.cmb_pal_preset.currentTextChanged.connect(win._on_palette_preset_changed)
    lib_row.addWidget(win.cmb_pal_preset, 1)
    win.btn_palette_save = QPushButton("Save...")
    win.btn_palette_save.setToolTip("Save current swatches as a named palette")
    win.btn_palette_save.clicked.connect(win.save_palette_preset)
    lib_row.addWidget(win.btn_palette_save)
    g.addLayout(lib_row)
    row = QHBoxLayout()
    row.setSpacing(ROW_SPACING)
    win.btn_custom_add = QPushButton("+ color")
    win.btn_custom_add.setToolTip("Quick-add one color")
    win.btn_custom_add.clicked.connect(win.add_custom_color)
    row.addWidget(win.btn_custom_add)
    win.btn_pal_gen = QPushButton("🎲")
    win.btn_pal_gen.setToolTip("Surprise palette: fresh random seed + generate (seed shown below, edit it to replay)")
    win.btn_pal_gen.setAccessibleName("Surprise palette: fresh random seed + generate (seed shown below, edit it to replay)")
    win.btn_pal_gen.clicked.connect(lambda: roll_seed(win, "spn_pal_seed", "Palette", win.gen_palette))
    row.addWidget(win.btn_pal_gen)
    win.cmb_palgen = QComboBox()
    tight(win.cmb_palgen, 8)
    win.cmb_palgen.addItems(["Ramp", "Harmony"])
    win.cmb_palgen.setToolTip("Ramp: shading gradient (best for dither) · Harmony: analogous/complementary/triadic")
    row.addWidget(win.cmb_palgen)
    win.btn_palette_edit = QPushButton("Edit...")
    win.btn_palette_edit.setToolTip("Editor: see, edit, reorder and sort colors")
    win.btn_palette_edit.clicked.connect(win.edit_custom_palette)
    row.addWidget(win.btn_palette_edit)
    win.custom_colors: list[tuple[int, int, int]] = []
    g.addLayout(row)
    row2 = QHBoxLayout()
    row2.setSpacing(ROW_SPACING)
    win.btn_pal_extract = QPushButton("From image")
    win.btn_pal_extract.setToolTip("Auto-extract palette from current image (median-cut, offline)")
    win.btn_pal_extract.clicked.connect(win.extract_palette_from_image)
    row2.addWidget(win.btn_pal_extract)
    win.btn_custom_clear = QPushButton("Clear")
    win.btn_custom_clear.clicked.connect(win.clear_custom_colors)
    row2.addWidget(win.btn_custom_clear)
    win.lbl_custom = QLabel("0 colors")
    row2.addWidget(win.lbl_custom, 1)
    g.addLayout(row2)
    win.spn_pal_seed, win.btn_pal_dice = seed_row(
        g, win, "spn_pal_seed", "btn_pal_dice", "Palette seed:", 0,
        "Palette seed 0-999999: edit + Roll to replay that exact result",
        "Re-roll the palette seed",
        lambda: roll_seed(win, "spn_pal_seed", "Palette", win.gen_palette))
    depth_row = QHBoxLayout()
    depth_row.setSpacing(ROW_SPACING)
    depth_row.addWidget(QLabel("Depth:"))
    win.spn_pal_depth = QSpinBox()
    win.spn_pal_depth.setRange(0, 16)
    win.spn_pal_depth.setValue(0)
    win.spn_pal_depth.setFixedWidth(SPIN_W)
    win.spn_pal_depth.setToolTip("0 = full palette · 2-16 = limit shades")
    win.spn_pal_depth.valueChanged.connect(lambda _: win._schedule_refresh())
    depth_row.addWidget(win.spn_pal_depth)
    win.btn_pal_shuffle = QPushButton("🔀")
    win.btn_pal_shuffle.setFixedWidth(36)
    win.btn_pal_shuffle.setToolTip("Shuffle unlocked swatches with a fresh seed (locked stay)")
    win.btn_pal_shuffle.setAccessibleName("Shuffle unlocked swatches with a fresh seed (locked stay)")
    win.btn_pal_shuffle.clicked.connect(lambda: roll_seed(win, "spn_pal_seed", "Palette shuffle", win.shuffle_palette))
    depth_row.addWidget(win.btn_pal_shuffle)
    depth_row.addStretch()
    g.addLayout(depth_row)
    io_row = QHBoxLayout()
    io_row.setSpacing(ROW_SPACING)
    win.btn_pal_import = QPushButton("Import")
    win.btn_pal_import.setToolTip("Import palette .json / .gpl / .hex / .txt / .pal (offline, local files)")
    win.btn_pal_import.clicked.connect(win.import_palette_file)
    io_row.addWidget(win.btn_pal_import)
    win.btn_pal_export = QPushButton("Export")
    win.btn_pal_export.setToolTip("Export current swatches .json / .gpl (offline share)")
    win.btn_pal_export.clicked.connect(win.export_palette_file)
    io_row.addWidget(win.btn_pal_export)
    io_row.addStretch()
    g.addLayout(io_row)
    # Swatch strip: each color visible, click removes it.
    strip_host = QWidget()
    win.palette_strip = QHBoxLayout(strip_host)
    win.palette_strip.setContentsMargins(0, 2, 0, 2)
    win.palette_strip.setSpacing(4)
    g.addWidget(strip_host)
    win.lbl_palette_hint = QLabel("")
    win.lbl_palette_hint.setWordWrap(True)
    win.lbl_palette_hint.setObjectName("subtitleLabel")
    g.addWidget(win.lbl_palette_hint)


def build_stencil_section(win, g) -> None:
    """Stencil config box: visible only for method `stencil` (like motif).

    k (Sauvola sensitivity, x100: 20-35, 0 = from the threshold slider)
    + grain (print noise 0-30, 0 = clean local threshold).
    """
    from app.stencil import STENCIL_DEFAULTS
    from app.ui.panels.widgets import labeled_slider

    box = __import__("PySide6.QtWidgets", fromlist=["QWidget"]).QWidget()
    lay = __import__("PySide6.QtWidgets", fromlist=["QVBoxLayout"]).QVBoxLayout(box)
    lay.setSpacing(ROW_SPACING)
    lay.setContentsMargins(0, 0, 0, 0)
    hlab(lay, "Stencil (Sauvola local threshold):")
    win.sld_stencil_k, _ = labeled_slider(win, lay, "k:", 0, 35, 0,
                                          "Sauvola k x100 (0 = from threshold, else 20-35)",
                                          div=100.0)
    win.sld_stencil_grain, _ = labeled_slider(win, lay, "Grain:", 0, 30,
                                              int(float(STENCIL_DEFAULTS["grain"])),
                                              "Print grain 0-30 (0 = clean)")
    g.addWidget(box)
    win._stencil_box = box


def build_riso_section(win, g) -> None:
    """Riso info box: visible only for method `riso` (like motif).

    The engine has no panel knobs yet (RISO_DEFAULTS apply); the box
    states the ink contract: needs >= 2 inks, else a BW fallback.
    """
    from PySide6.QtWidgets import QLabel

    box = __import__("PySide6.QtWidgets", fromlist=["QWidget"]).QWidget()
    lay = __import__("PySide6.QtWidgets", fromlist=["QVBoxLayout"]).QVBoxLayout(box)
    lay.setSpacing(ROW_SPACING)
    lay.setContentsMargins(0, 0, 0, 0)
    hlab(lay, "Riso (overprint, misregistered inks):")
    lbl = QLabel("Paper = lightest ink + up to 3 overprints. Needs \u22652 inks, else BW.")
    lbl.setWordWrap(True)
    lbl.setObjectName("subtitleLabel")
    lay.addWidget(lbl)
    g.addWidget(box)
    win._riso_box = box


def build_warp_lines_section(win, g) -> None:
    """Warp-lines config box: visible only for method `warp_lines` (like motif).

    pitch_scale (line pitch x100: 25-400, 100 = 4 px per pixel_size)
    + amp (tone bend x100: 0-200, engine hard-caps at 2.0).
    """
    from app.warplines import WARP_LINES_DEFAULTS
    from app.ui.panels.widgets import labeled_slider

    box = __import__("PySide6.QtWidgets", fromlist=["QWidget"]).QWidget()
    lay = __import__("PySide6.QtWidgets", fromlist=["QVBoxLayout"]).QVBoxLayout(box)
    lay.setSpacing(ROW_SPACING)
    lay.setContentsMargins(0, 0, 0, 0)
    hlab(lay, "Warp lines (tone-bent lines):")
    win.sld_warp_pitch, _ = labeled_slider(win, lay, "Pitch:", 25, 400,
                                           int(float(WARP_LINES_DEFAULTS["pitch_scale"]) * 100),
                                           "Line pitch x100 (100 = 4 px per pixel_size)",
                                           div=100.0)
    win.sld_warp_amp, _ = labeled_slider(win, lay, "Amp:", 0, 200,
                                         int(float(WARP_LINES_DEFAULTS["amp"]) * 100),
                                         "Tone bend x100 (0 = straight, cap 200 = 2.0)",
                                         div=100.0)
    g.addWidget(box)
    win._warp_lines_box = box


def build_ascii_section(win, g) -> None:
    """ASCII config box: visible only for method `ascii` (like motif)."""
    from PySide6.QtWidgets import QCheckBox, QComboBox, QLineEdit
    from app.ascii import ASCII_DEFAULTS, CHARSET_PRESETS
    from app.ui.panels.widgets import labeled_slider, spin_row

    box = __import__("PySide6.QtWidgets", fromlist=["QWidget"]).QWidget()
    lay = __import__("PySide6.QtWidgets", fromlist=["QVBoxLayout"]).QVBoxLayout(box)
    lay.setSpacing(ROW_SPACING)
    lay.setContentsMargins(0, 0, 0, 0)
    hlab(lay, "ASCII (columns rule; pixel_size ignored):")
    win.cmb_ascii_preset = QComboBox()
    tight(win.cmb_ascii_preset, 12)
    win.cmb_ascii_preset.addItems(list(CHARSET_PRESETS))
    win.cmb_ascii_preset.setToolTip("Charset preset (dark to light)")
    lay.addWidget(win.cmb_ascii_preset)
    win.txt_ascii_custom = QLineEdit()
    win.txt_ascii_custom.setPlaceholderText("Custom charset (dark to light, overrides preset)")
    win.txt_ascii_custom.setToolTip("Custom charset, dark glyphs first")
    lay.addWidget(win.txt_ascii_custom)
    win.spn_ascii_cols = spin_row(lay, "Columns:", 20, 300, int(ASCII_DEFAULTS["columns"]),
                                  "Density in columns (preview = export)")
    win.sld_ascii_gamma, _ = labeled_slider(win, lay, "Gamma:", 50, 250,
                                            int(float(ASCII_DEFAULTS["gamma"]) * 100),
                                            "Luminance gamma x100", div=100.0)
    win.cmb_ascii_color = QComboBox()
    tight(win.cmb_ascii_color, 10)
    win.cmb_ascii_color.addItems(["mono", "source", "palette"])
    win.cmb_ascii_color.setToolTip("mono = ink | source = cell color | palette = nearest")
    lay.addWidget(win.cmb_ascii_color)
    win.txt_ascii_ink = QLineEdit(str(ASCII_DEFAULTS["ink"]))
    win.txt_ascii_ink.setToolTip("Ink #RRGGBB (mono mode)")
    lay.addWidget(win.txt_ascii_ink)
    win.txt_ascii_bg = QLineEdit(str(ASCII_DEFAULTS["bg"]))
    win.txt_ascii_bg.setToolTip("Background #RRGGBB")
    lay.addWidget(win.txt_ascii_bg)
    win.chk_ascii_invert = QCheckBox("Invert ramp")
    lay.addWidget(win.chk_ascii_invert)
    win.sld_ascii_dither, _ = labeled_slider(win, lay, "Dither:", 0, 100, 0,
                                             "Bayer 4x4 between glyphs 0-100")
    win.lbl_ascii_warn = __import__("PySide6.QtWidgets", fromlist=["QLabel"]).QLabel("")
    win.lbl_ascii_warn.setWordWrap(True)
    lay.addWidget(win.lbl_ascii_warn)
    win.lbl_ascii_ramp = __import__("PySide6.QtWidgets", fromlist=["QLabel"]).QLabel("")
    lay.addWidget(win.lbl_ascii_ramp)

    def _refresh(*_a):
        try:
            from app.ascii import CHARSET_PRESETS as _P, unsupported_glyphs as _ug
            name = win.cmb_ascii_preset.currentText()
            custom = win.txt_ascii_custom.text().strip()
            cs = custom or _P.get(name, "")
            bad = _ug(cs) if cs else []
            win.lbl_ascii_warn.setText(
                ("Unsupported glyphs fall back to '?': " + "".join(bad)) if bad else "")
            win.lbl_ascii_ramp.setText("Ramp: " + (cs or ""))
        except Exception:
            pass
        try:
            win._schedule_refresh()
        except Exception:
            pass

    for w in (win.cmb_ascii_preset, win.cmb_ascii_color):
        w.currentTextChanged.connect(_refresh)
    for w in (win.txt_ascii_custom, win.txt_ascii_ink, win.txt_ascii_bg):
        w.textChanged.connect(_refresh)
    win.chk_ascii_invert.toggled.connect(_refresh)
    try:
        win.cmb_ascii_preset.setCurrentText("Classic")
        win.cmb_ascii_color.setCurrentText("mono")
    except Exception:
        pass
    g.addWidget(box)
    win._ascii_box = box
    _refresh()
