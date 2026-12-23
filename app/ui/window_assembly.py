"""Window assembly: frame, panel groups, action bar, preview canvas.

Pure construction: creates widgets on `win`, wires signals to `win.*`
methods (which delegate to controllers). No render/export logic here.
The window keeps `_setup_ui()` / `_setup_control_panel()` /
`_setup_action_bar()` / `_setup_previews()` by delegation.
"""

from __future__ import annotations


def setup_ui(win) -> None:
    from pathlib import Path

    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import (
        QHBoxLayout,
        QLabel,
        QScrollArea,
        QVBoxLayout,
        QWidget,
    )

    from app import __version__

    win.setWindowTitle(f"TRAKKART {__version__}")
    win.resize(1280, 780)
    win.setMinimumSize(960, 600)
    from app.paths import bundle_path, find_app_icon

    icon = find_app_icon("icon.png")
    if icon is not None:
        from PySide6.QtGui import QIcon

        win.setWindowIcon(QIcon(str(icon)))
    try:
        import sys

        from PySide6.QtWidgets import QApplication

        if getattr(sys, "frozen", False):
            # PyInstaller onefile: theme.qss ships at the bundle root (--add-data).
            qss_path = bundle_path("theme.qss")
        else:
            qss_path = Path(__file__).with_name("theme.qss")
        qss = qss_path.read_text(encoding="utf-8") if qss_path.exists() else ""
        if qss:
            try:
                from app.paths import get_data_dir

                from app.ui.icons import ensure_theme_assets

                check = ensure_theme_assets(get_data_dir() / "_theme")
                qss = qss.replace("__CHECK__", check)
            except Exception:  # noqa: BLE001
                qss = qss.replace("__CHECK__", "")
            try:
                app = QApplication.instance()
                if app is not None:
                    app.setStyleSheet(qss)
            except Exception:
                pass
            win.setStyleSheet(qss)
    except Exception:
        pass
    central = QWidget()
    win.setCentralWidget(central)
    col = QVBoxLayout(central)
    col.setContentsMargins(12, 12, 12, 12)
    col.setSpacing(8)

    header = QHBoxLayout()
    title = QLabel("TRAKKART")
    title.setObjectName("titleLabel")
    header.addWidget(title)
    tagline = QLabel("DITHER / HALFTONE STUDIO")
    tagline.setObjectName("subtitleLabel")
    tagline.setContentsMargins(8, 4, 0, 0)
    header.addWidget(tagline)
    header.addStretch()
    col.addLayout(header)

    root = QHBoxLayout()
    root.setSpacing(12)
    col.addLayout(root, 1)

    scroll = QScrollArea()
    scroll.setWidgetResizable(True)
    scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
    scroll.setMinimumWidth(320)
    scroll.setMaximumWidth(460)
    panel_host = QWidget()
    panel = QVBoxLayout(panel_host)
    panel.setContentsMargins(4, 4, 4, 4)
    panel.setSpacing(8)
    scroll.setWidget(panel_host)
    left_col = QVBoxLayout()
    left_col.setSpacing(8)
    left_col.setContentsMargins(0, 0, 0, 0)
    left_col.addWidget(scroll, 1)
    root.addLayout(left_col, 0)
    win._action_bar = QVBoxLayout()
    win._action_bar.setSpacing(8)
    win._action_bar.setContentsMargins(0, 12, 0, 0)
    left_col.addLayout(win._action_bar)

    setup_control_panel(win, panel)
    setup_action_bar(win)
    setup_previews(win, root)

    ver = QLabel(f"v{__version__}")
    ver.setObjectName("subtitleLabel")
    win.statusBar().addPermanentWidget(ver)
    win._sync_crop_label()
    try:
        from app.ui.panels.widgets import backfill_a11y_names

        backfill_a11y_names(win)  # §12 E1: screen-reader names for every value widget
    except Exception:  # noqa: BLE001
        pass


def setup_control_panel(win, panel) -> None:
    """7 accordion pages in the SAME scroll (test_layout: 1 QScrollArea).

    IMAGE = open/ops + canvas/crop · DITHER = preset/method/pixel/motif ·
    COLOR = adjusts + duotone/brand + palette library · FX = pre/grade/
    texture/glitch params next to the stack that orders them · DATAMOSH =
    flavor + amount + size + seed + Signal Drift (still position + anim speed) ·
    MORPH = particle dissolve params + morph image chain (A = canvas) ·
    MOTION = video preview (mode/frames/fps/length). Widget attribute names
    are unchanged, so controllers, presets and tests keep working.
    """
    from app.ui import panels as P
    from app.canvas import CROP_MODES, ratio_names
    from app.dither import METHODS

    add_page, win._accordion_pages = P.make_accordion(panel)

    image = add_page("IMAGE")
    P.build_image_section(win, image)
    P.build_background_section(win, image)
    P.build_canvas_section(win, image, ratio_names(), CROP_MODES)

    dither = add_page("DITHER")
    P.build_preset_section(win, dither)
    P.build_method_section(win, dither, METHODS)
    P.build_pixel_section(win, dither)
    P.build_motif_section(win, dither)
    P.build_ascii_section(win, dither)
    P.build_stencil_section(win, dither)
    P.build_riso_section(win, dither)
    P.build_warp_lines_section(win, dither)

    color = add_page("COLOR")
    P.build_color_section(win, color)
    P.build_tint_section(win, color)
    P.build_custom_palette_section(win, color)

    fx = add_page("FX")
    P.build_pre_section(win, fx)
    P.build_grade_section(win, fx)
    P.build_texture_section(win, fx)
    P.build_glitch_section(win, fx)
    P.build_fx_stack_section(win, fx)

    mosh = add_page("DATAMOSH")
    P.build_mosh_section(win, mosh)
    P.build_drift_section(win, mosh)

    morph = add_page("MORPH")
    P.build_morph_section(win, morph)

    liquid = add_page("LIQUID")
    P.build_liquid_section(win, liquid)

    motion = add_page("MOTION")
    P.build_video_section(win, motion)
    win._sync_motif_visibility()
    panel.addStretch()


def setup_action_bar(win) -> None:
    from PySide6.QtWidgets import (
        QHBoxLayout,
        QLabel,
        QProgressBar,
        QPushButton,
    )

    from app.ui.dialog_fields import build_jobs_spin
    from app.ui.panels.widgets import ROW_SPACING, SPIN_W

    win.btn_export = QPushButton("Export…")
    win.btn_export.setToolTip("Export with options (Ctrl+Shift+S) · Quick export (Ctrl+S)")
    win.btn_export.setObjectName("exportBtn")
    win.btn_export.clicked.connect(lambda: win.export(False))
    win._action_bar.addWidget(win.btn_export)

    batch_row = QHBoxLayout()
    batch_row.setSpacing(ROW_SPACING)
    win.btn_batch = QPushButton("Batch folder...")
    win.btn_batch.setToolTip("Process every image in a folder with the current preset")
    win.btn_batch.clicked.connect(win.run_batch_dialog)
    batch_row.addWidget(win.btn_batch, 1)
    win.btn_cancel = QPushButton("X")
    win.btn_cancel.setToolTip("Cancel batch")
    win.btn_cancel.setAccessibleName("Cancel batch")
    win.btn_cancel.clicked.connect(win.cancel_batch)
    win.btn_cancel.hide()
    batch_row.addWidget(win.btn_cancel)
    from PySide6.QtWidgets import QCheckBox

    win.chk_batch_drop = QCheckBox("Drop = batch")
    win.chk_batch_drop.setToolTip("OFF = dropping only loads images. ON = dropping a folder asks for confirmation and processes it.")
    win.chk_batch_drop.setChecked(False)
    batch_row.addWidget(win.chk_batch_drop)
    batch_row.addWidget(QLabel("Jobs:"))
    win.spn_jobs = build_jobs_spin(1)
    win.spn_jobs.setFixedWidth(SPIN_W)
    batch_row.addWidget(win.spn_jobs)
    win._action_bar.addLayout(batch_row)

    win.progress = QProgressBar()
    win.progress.setRange(0, 100)
    win.progress.setValue(0)
    win.progress.hide()
    win._action_bar.addWidget(win.progress)
    win.lbl_status = QLabel("Open an image to start.")
    win.lbl_status.setWordWrap(True)
    win._action_bar.addWidget(win.lbl_status)


def setup_previews(win, root) -> None:
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import (
        QHBoxLayout,
        QLabel,
        QPushButton,
        QSizePolicy,
        QSlider,
        QVBoxLayout,
        QWidget,
    )

    from app.ui.preview_canvas import PreviewCanvas
    from app.ui.widgets import ClickableLabel

    previews = QHBoxLayout()
    previews.setSpacing(12)
    res_col = QVBoxLayout()
    res_col.setSpacing(8)
    title_row = QHBoxLayout()
    title_row.setSpacing(8)
    win.lbl_res_title = QLabel("COVER")
    win.lbl_res_title.setObjectName("previewTitle")
    win.lbl_res_title.setAlignment(Qt.AlignLeft | Qt.AlignVCenter)
    title_row.addWidget(win.lbl_res_title, 1)
    # Zoom badge: the canvas shows Fit / real 100% / manual %; click toggles.
    win.lbl_zoom = ClickableLabel("Fit")
    win.lbl_zoom.setObjectName("subtitleLabel")
    win.lbl_zoom.setMinimumWidth(48)
    win.lbl_zoom.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
    win.lbl_zoom.setToolTip("Click: Fit / 100% · wheel: zoom · drag: pan · double-click: fit")
    win.lbl_zoom.onClick(lambda: win._toggle_zoom())
    title_row.addWidget(win.lbl_zoom)
    # Hold-to-compare: hold (or Space) = ORIGINAL.
    win.btn_compare = QPushButton("Hold to compare")
    win.btn_compare.setToolTip("Hold to see ORIGINAL (or hold Space). Release to go back.")
    win.btn_compare.setMinimumWidth(140)
    win.btn_compare.pressed.connect(win._compare_pressed)
    win.btn_compare.released.connect(win._compare_released)
    title_row.addWidget(win.btn_compare)
    res_col.addLayout(title_row)
    # Video toolbar: scrub + counter (visible only in Video mode).
    win._video_bar = QHBoxLayout()
    win.btn_video_play_top = QPushButton("Pause")
    win.btn_video_play_top.setToolTip("Play / pause motion preview (same as MOTION panel)")
    win.btn_video_play_top.setAccessibleName("Play or pause motion preview")
    win.btn_video_play_top.setAccessibleDescription("Play / pause motion preview (same as MOTION panel)")
    win.btn_video_play_top.setEnabled(False)
    win.btn_video_play_top.clicked.connect(win._on_video_playpause)
    win._video_bar.addWidget(win.btn_video_play_top)
    win.sld_video = QSlider(Qt.Horizontal)
    win.sld_video.setRange(0, 0)
    win.sld_video.setValue(0)
    win.sld_video.setAccessibleName("Motion timeline")
    win.sld_video.setAccessibleDescription("Scrub the motion preview frames")
    win.sld_video.valueChanged.connect(win._on_video_scrub)
    win._video_bar.addWidget(win.sld_video, 1)
    win.lbl_video_pos = QLabel("0/0")
    win.lbl_video_pos.setMinimumWidth(52)
    win.lbl_video_pos.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
    win.lbl_video_pos.setAccessibleName("Frame position")
    win.lbl_video_pos.setAccessibleDescription("Current frame over total frames")
    win._video_bar.addWidget(win.lbl_video_pos)
    win._video_bar_widget = QWidget()
    win._video_bar_widget.setLayout(win._video_bar)
    win._video_bar_widget.setVisible(False)
    res_col.addWidget(win._video_bar_widget)
    # Clip transport: same slot, same widgets the panel created (moved,
    # not duplicated). Visible only with footage selected + loaded;
    # clip_state.sync_clip_bar is the single visibility owner.
    win._clip_bar = QHBoxLayout()
    win._clip_bar.setSpacing(8)
    for _w, _stretch in ((win.btn_clip_play, 0), (win.sld_clip, 1),
                         (win.lbl_clip_pos, 0)):
        win._clip_bar.addWidget(_w, _stretch)
    win.lbl_clip_pos.setMinimumWidth(52)
    win._clip_bar_widget = QWidget()
    win._clip_bar_widget.setLayout(win._clip_bar)
    win._clip_bar_widget.setVisible(False)
    res_col.addWidget(win._clip_bar_widget)
    win.lbl_res = PreviewCanvas()
    win.lbl_res.setAccessibleName("Result preview")
    win.lbl_res.setAccessibleDescription("Render preview: drag to pan, wheel to zoom, double-click to fit")
    win.lbl_res.setTextFormat(Qt.PlainText)
    win.lbl_res.setText(
        "NO IMAGE\n\n"
        "Drop a file onto the window \u00b7 Ctrl+O to open\n"
        "Help \u2192 Quick tour for the 5-step tour"
    )
    win.lbl_res.setAlignment(Qt.AlignCenter)
    win.lbl_res.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
    win.lbl_res.viewChanged.connect(
        lambda: win.lbl_zoom.setText(win.lbl_res.zoom_text()))
    win.lbl_res.viewportResized.connect(win._on_preview_resized)
    res_col.addWidget(win.lbl_res, 1)
    win.btn_empty_open = QPushButton("Open image… (Ctrl+O)")
    win.btn_empty_open.setObjectName("emptyCta")
    win.btn_empty_open.setToolTip("Open an image to start (Ctrl+O)")
    win.btn_empty_open.setAccessibleName("Open image")
    win.btn_empty_open.setAccessibleDescription("Open an image to start")
    win.btn_empty_open.clicked.connect(win.open_image_dialog)
    res_col.addWidget(win.btn_empty_open)
    win.btn_preview_retry = QPushButton("Retry preview (F5)")
    win.btn_preview_retry.setObjectName("emptyCta")
    win.btn_preview_retry.setToolTip("Re-render the preview (F5)")
    win.btn_preview_retry.setAccessibleName("Retry preview")
    win.btn_preview_retry.setAccessibleDescription("Re-render the preview")
    win.btn_preview_retry.clicked.connect(win.refresh)
    win.btn_preview_retry.hide()
    res_col.addWidget(win.btn_preview_retry)
    try:
        win.btn_empty_open.setVisible(win.src is None)
    except Exception:  # noqa: BLE001
        pass
    # Wipe compare: drag divider (ORIGINAL left, result right). 0 = off.
    wipe_row = QHBoxLayout()
    wipe_row.setSpacing(8)
    wipe_row.addWidget(QLabel("Wipe:"))
    win.sld_wipe = QSlider(Qt.Horizontal)
    win.sld_wipe.setRange(0, 100)
    win.sld_wipe.setValue(0)
    win.sld_wipe.setToolTip("Wipe compare: drag to reveal ORIGINAL on the left (0 = off)")
    win.sld_wipe.valueChanged.connect(win._on_wipe_changed)
    win.lbl_res.wipeDragged.connect(win.sld_wipe.setValue)
    wipe_row.addWidget(win.sld_wipe, 1)
    res_col.addLayout(wipe_row)
    previews.addLayout(res_col, 1)
    root.addLayout(previews, 1)


# ------------------------------------------------------------------
# Runtime chrome + lifecycle (MainWindow facade keeps the names).
# Bodies moved here in R2: status line, error reports, first-run and
# close teardown all belong to the window chrome this module builds.
# Behavior unchanged.
# ------------------------------------------------------------------
def set_status(win, msg: str) -> None:
    """Single status line (action bar). The status bar keeps only the
    viewport/version readouts, so the same text never appears twice."""
    win.lbl_status.setText(msg)
    try:
        win.lbl_status.setAccessibleDescription(msg)
    except Exception:  # noqa: BLE001
        pass


def report_error(win, prefix: str, msg: str) -> None:
    """Show a worker error with its report id + plain-language hint.

    Double-channel format (words + glyph, no new color): the status
    line always carries the word ERROR plus a ✖ glyph so the error
    state never depends on color alone.
    Workers log the full report in-thread and tag the message as
    "[E0007] ..."; here we split the tag and translate the rest.
    """
    from app.log import friendly_message, split_report_tag

    try:
        rid, clean = split_report_tag(msg)
        hint = friendly_message(clean or msg)
        if rid:
            set_status(win, f"\u2716 ERROR \u2014 {prefix} [{rid}]: {hint}")
        else:
            set_status(win, f"\u2716 ERROR \u2014 {prefix}: {hint}")
    except Exception:  # noqa: BLE001
        set_status(win, f"\u2716 ERROR \u2014 {prefix}: {msg}")
    try:
        win.lbl_res.setAccessibleDescription(
            f"{win.lbl_status.text()}. Retry with F5.")
    except Exception:  # noqa: BLE001
        pass


def copy_last_error(win) -> None:
    """Help > Copy last error report: full text to the clipboard."""
    from PySide6.QtWidgets import QApplication

    from app.log import last_report_text

    text = last_report_text()
    if not text:
        set_status(win, "No errors logged yet — nothing to copy.")
        return
    try:
        QApplication.clipboard().setText(text)
        first = text.splitlines()[0] if text else ""
        set_status(win, f"Copied {first} — paste it with your bug report.")
    except Exception as e:  # noqa: BLE001
        set_status(win, f"Copy failed: {e}")


def sync_motif_visibility(win) -> None:
    """MOTIF/ASCII/stencil/riso/warp_lines boxes only matter for their method: hide otherwise."""  # noqa: E501
    try:
        method = win.cmb_method.currentText()
    except Exception:  # noqa: BLE001
        return
    boxes = (
        ("_motif_box", "motif"), ("_ascii_box", "ascii"),
        ("_stencil_box", "stencil"), ("_riso_box", "riso"),
        ("_warp_lines_box", "warp_lines"),
    )
    for attr, want in boxes:
        try:
            getattr(win, attr).setVisible(method == want)
        except Exception:  # noqa: BLE001
            pass


def maybe_first_run(win) -> None:
    """First launch: samples + tour once. Never blocks tests/headless."""
    import os

    if os.environ.get("PYTEST_CURRENT_TEST") or os.environ.get("TRAKKART_SKIP_FIRST_RUN"):
        return
    if getattr(win, "_session_restored", False):
        return  # returning user with a restored session: no tour
    try:
        from app.tutorial import ensure_samples, first_run_needed

        if not first_run_needed():
            return
        ensure_samples()
        win.show_tutorial(manual=False)
    except Exception:  # noqa: BLE001
        pass


def close_event(win, event) -> None:
    """Deterministic cleanup: no orphan timers/slots after closing.

    Without this, a closed window can outlive GC with the debounce
    timer armed and render over dead UI (hunting the E2E tests).
    """
    from PySide6.QtWidgets import QMainWindow

    try:
        win._preview_timer.stop()
    except Exception:  # noqa: BLE001
        pass
    try:
        win._refine_timer.stop()
    except Exception:  # noqa: BLE001
        pass
    try:
        win._video_timer.stop()
    except Exception:  # noqa: BLE001
        pass
    try:
        win._video_refine_timer.stop()
    except Exception:  # noqa: BLE001
        pass
    try:
        win._clip_timer.stop()
    except Exception:  # noqa: BLE001
        pass
    try:
        win._autosave_timer.stop()
    except Exception:  # noqa: BLE001
        pass
    win._batch_cancel[0] = True
    try:
        win._watch_cancel[0] = True
    except Exception:  # noqa: BLE001
        pass
    try:
        from app.ui import watch_flow as _wf

        _wf.watch_stop(win, quiet=True)
    except Exception:  # noqa: BLE001
        pass
    workers = [win._preview_worker, win._batch_worker,
               win._video_worker, getattr(win, "_export_worker", None),
               getattr(win, "_clip_worker", None),
               getattr(win, "_refine_worker", None)]
    try:
        from app.ui import thread_safe as _ts
    except Exception:  # noqa: BLE001
        _ts = None
    win._preview_pending = False
    win._preview_is_proxy = False
    win._video_pending = False
    win._refine_worker = None
    for worker in workers:
        if worker is None:
            continue
        if _ts is not None:
            # Block signals + bounded wait; a stuck render is held
            # referenced (never destroyed alive: that is the 0xC0000409
            # "QThread: Destroyed while thread is still running" abort).
            _ts.stop(worker)
            continue
        try:
            worker.blockSignals(True)  # sus slots nunca tocan UI muerta
        except Exception:  # noqa: BLE001
            pass
    try:
        from app.ui import session_flow as _sess

        _sess.save_on_close(win)
    except Exception:  # noqa: BLE001
        pass
    QMainWindow.closeEvent(win, event)
