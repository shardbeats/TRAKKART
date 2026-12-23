"""Animation section: video preview (mode/frames/fps/length/proxy/play).

Split out of app/ui/panels.py (mechanical move, no logic change).
Dissolve params + morph chain live in the MORPH page (panels/morph.py).
"""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSizePolicy,
    QSlider,
    QSpinBox,
    QVBoxLayout,
)
from app.ui.panels.widgets import tight, labeled_slider, mini_slider, hlab


def _field_label(text: str, buddy=None, tip: str = "") -> QLabel:
    """Field label with buddy + tooltip (screen-reader association)."""
    lab = QLabel(text)
    if buddy is not None:
        lab.setBuddy(buddy)
    if tip:
        lab.setToolTip(tip)
    return lab


def sync_photo_hint(win) -> None:
    """Show the photosensitivity line for risky mode+fps (§12 E4)."""
    from app.anim.limits import photosensitive_hint

    try:
        mode = str(win.cmb_video_mode.currentText() or "")
    except Exception:  # noqa: BLE001
        mode = ""
    try:
        fps = int(float(str(win.cmb_video_fps.currentText() or "0")))
    except (TypeError, ValueError):
        fps = 0
    hint = photosensitive_hint(mode, fps)
    try:
        if hint:
            win.lbl_photo_hint.setText(hint)
        win.lbl_photo_hint.setVisible(hint is not None)
    except Exception:  # noqa: BLE001
        pass


def build_video_section(win, g: QVBoxLayout) -> None:
    """Single place to animate: Mode/Frames/FPS/Ping-pong + preview resolution.

    One Motion line, two sources (XOR): "Animate still" renders the
    still through the recipe; "Clip footage" plays the imported clip.
    Only the selected source is visible and only it writes the canvas.
    Preview = light proxy (Draft/HD/Full); export ALWAYS renders the full
    document, whatever the preview uses."""
    from PySide6.QtWidgets import QRadioButton, QWidget
    g.setSpacing(8)
    src_row = QHBoxLayout()
    src_row.setSpacing(8)
    src_row.addWidget(QLabel("Source:"))
    win.rb_motion_still = QRadioButton("Animate still")
    win.rb_motion_still.setToolTip("Procedural motion from the still (recipe FX, march, dissolve, morph)")
    win.rb_motion_still.setAccessibleName("Motion source: animate still")
    win.rb_motion_still.setChecked(True)
    win.rb_motion_still.toggled.connect(lambda on: on and win._on_motion_source("still"))
    src_row.addWidget(win.rb_motion_still)
    win.rb_motion_clip = QRadioButton("Clip footage")
    win.rb_motion_clip.setToolTip("Imported MP4/GIF/WebP, dithered with the live recipe")
    win.rb_motion_clip.setAccessibleName("Motion source: clip footage")
    win.rb_motion_clip.toggled.connect(lambda on: on and win._on_motion_source("clip"))
    src_row.addWidget(win.rb_motion_clip, 1)
    g.addLayout(src_row)

    win._motion_still_box = QWidget()
    still = QVBoxLayout(win._motion_still_box)
    still.setContentsMargins(0, 0, 0, 0)
    still.setSpacing(8)
    _build_still_source(win, still)
    g.addWidget(win._motion_still_box)

    win._motion_clip_box = QWidget()
    clip_lay = QVBoxLayout(win._motion_clip_box)
    clip_lay.setContentsMargins(0, 0, 0, 0)
    clip_lay.setSpacing(8)
    build_clip_section(win, clip_lay)
    win._motion_clip_box.setVisible(False)
    g.addWidget(win._motion_clip_box)
    win._sync_duration_ui()


def _build_still_source(win, g: QVBoxLayout) -> None:
    from app.gif import GIF_MODES

    g.setSpacing(8)

    win.chk_video = QCheckBox("Animate (motion preview)")
    win.chk_video.setToolTip("OFF = still dither · ON = full motion preview on canvas")
    win.chk_video.setAccessibleName("Animate motion preview")
    win.chk_video.setMinimumHeight(28)
    win.chk_video.setChecked(False)
    win.chk_video.stateChanged.connect(win._on_video_toggle)
    g.addWidget(win.chk_video)
    row = QHBoxLayout()
    row.setSpacing(8)
    from PySide6.QtWidgets import QComboBox

    win.cmb_video_mode = QComboBox()
    win.cmb_video_mode.addItems(list(GIF_MODES))
    tight(win.cmb_video_mode, 8)
    win.cmb_video_mode.setCurrentText("mix")
    win.cmb_video_mode.setToolTip("March needs an ordered method · others move on any method")
    win.cmb_video_mode.setAccessibleName("Motion mode")
    win.cmb_video_mode.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
    win.cmb_video_mode.currentTextChanged.connect(lambda _: win._schedule_refresh())
    win.cmb_video_mode.currentTextChanged.connect(lambda _: win._on_video_mode_changed())
    win.cmb_video_mode.currentTextChanged.connect(lambda _: win._sync_photo_hint())
    row.addWidget(_field_label("Mode:", win.cmb_video_mode))
    row.addWidget(win.cmb_video_mode, 1)
    g.addLayout(row)
    win.lbl_mode_desc = QLabel("")
    win.lbl_mode_desc.setWordWrap(True)
    win.lbl_mode_desc.setObjectName("subtitleLabel")
    g.addWidget(win.lbl_mode_desc)
    win.lbl_photo_hint = QLabel("")
    win.lbl_photo_hint.setWordWrap(True)
    win.lbl_photo_hint.setObjectName("subtitleLabel")
    win.lbl_photo_hint.setAccessibleName("Photosensitivity warning")
    win.lbl_photo_hint.setVisible(False)
    g.addWidget(win.lbl_photo_hint)
    win._sync_photo_hint = lambda: sync_photo_hint(win)
    win.sld_motion, _ = labeled_slider(win, g, "Motion:", 0, 300, 100, "Animation intensity: 0 = freeze · 100 = classic · up to 300", div=100.0, unit="×")
    mod_row = QHBoxLayout()
    mod_row.setSpacing(8)
    win.lbl_mod_step = QLabel("Mod step:")
    win.lbl_mod_step.setMinimumWidth(120)
    win.sld_mod_step, win.lbl_mod_step_value = mini_slider(
        win, 0, 64, 6,
        "Mod mode: total threshold travel across the clip (0 = freeze)",
        label="Mod step")
    win.lbl_mod_step.setBuddy(win.sld_mod_step)
    mod_row.addWidget(win.lbl_mod_step)
    mod_row.addWidget(win.sld_mod_step, 1)
    mod_row.addWidget(win.lbl_mod_step_value)
    g.addLayout(mod_row)
    win._mod_step_widgets = (win.lbl_mod_step, win.sld_mod_step,
                             win.lbl_mod_step_value)
    for w in win._mod_step_widgets:
        w.setVisible(False)  # default mode is "mix"; sync_anim_ui shows them on "mod"
    win.lbl_compat = QLabel("")
    win.lbl_compat.setWordWrap(True)
    win.lbl_compat.setObjectName("subtitleLabel")
    g.addWidget(win.lbl_compat)
    win.btn_use_ordered = QPushButton("Switch to bayer8")
    win.btn_use_ordered.setToolTip("Switch to an ordered method so March becomes visible")
    win.btn_use_ordered.clicked.connect(win._use_ordered_method)
    ordered_row = QHBoxLayout()
    ordered_row.setSpacing(8)
    ordered_row.addStretch()
    ordered_row.addWidget(win.btn_use_ordered)
    g.addLayout(ordered_row)
    from PySide6.QtWidgets import QWidget as _DetailsBox

    win.btn_motion_details = QPushButton("Details ▸")
    win.btn_motion_details.setCheckable(True)
    win.btn_motion_details.setChecked(False)
    win.btn_motion_details.setToolTip("Timing + preview resolution (FPS/Length/proxy)")
    win.btn_motion_details.setAccessibleName("Show timing and preview details")
    win.btn_motion_details.toggled.connect(
        lambda on: win.btn_motion_details.setText(f"Details {'▾' if on else '▸'}"))
    win.btn_motion_details.toggled.connect(win._on_motion_details)
    g.addWidget(win.btn_motion_details)
    win._motion_details_box = _DetailsBox()
    details = QVBoxLayout(win._motion_details_box)
    details.setContentsMargins(0, 0, 0, 0)
    details.setSpacing(8)
    hlab(details, "Timing:")
    row2 = QHBoxLayout()
    row2.setSpacing(8)
    from PySide6.QtWidgets import QComboBox as _Cmb

    from app.gif import GIF_FRAMES_SUGGESTED, GIF_FPS_SUGGESTED

    win.cmb_video_frames = _Cmb()
    tight(win.cmb_video_frames, 6)
    win.cmb_video_frames.setEditable(True)
    win.cmb_video_frames.addItems([str(n) for n in GIF_FRAMES_SUGGESTED])
    win.cmb_video_frames.setCurrentText("6")
    win.cmb_video_frames.setToolTip("Suggested: 4/6/8/12/24/32/48/64/96/128/256/450/900 (editable, 2-900; non-particle modes follow Length)")
    win.cmb_video_frames.setAccessibleName("Frames per loop")
    win.cmb_video_frames.setFixedWidth(72)
    win.cmb_video_frames.currentTextChanged.connect(lambda _: win._schedule_refresh())
    win.cmb_video_frames.currentTextChanged.connect(lambda _: win._sync_duration_ui())
    win.lbl_video_frames = _field_label("Frames:", win.cmb_video_frames)
    row2.addWidget(win.lbl_video_frames)
    row2.addWidget(win.cmb_video_frames)
    win.cmb_video_fps = _Cmb()
    tight(win.cmb_video_fps, 6)
    win.cmb_video_fps.setEditable(True)
    win.cmb_video_fps.addItems([str(n) for n in GIF_FPS_SUGGESTED])
    win.cmb_video_fps.setCurrentText("24")
    win.cmb_video_fps.setToolTip("Suggested: 12/24/30/48/60 (editable, 2-60; GIF stores ~50fps max)")
    win.cmb_video_fps.setAccessibleName("Frames per second")
    win.cmb_video_fps.setFixedWidth(72)
    win.cmb_video_fps.currentTextChanged.connect(win._on_video_fps_changed)
    win.cmb_video_fps.currentTextChanged.connect(lambda _: win._sync_photo_hint())
    win.lbl_video_fps = _field_label("FPS:", win.cmb_video_fps)
    row2.addWidget(win.lbl_video_fps)
    row2.addWidget(win.cmb_video_fps)
    row2.addStretch(1)
    details.addLayout(row2)
    dur_row = QHBoxLayout()
    dur_row.setSpacing(8)
    from PySide6.QtWidgets import QDoubleSpinBox as _DSpin

    win.spn_duration = _DSpin()
    win.spn_duration.setRange(0.5, 60.0)
    win.spn_duration.setSingleStep(0.5)
    win.spn_duration.setDecimals(2)
    win.spn_duration.setValue(5.0)
    win.spn_duration.setSuffix("s")
    win.spn_duration.setMinimumWidth(96)
    win.spn_duration.setMaximumWidth(128)
    win.spn_duration.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Fixed)
    win.spn_duration.setToolTip("Sacred total: edit to retime the clip (particle: solves Hold · rest: n = Length x FPS). Hold/Frames/FPS re-derive it.")
    win.spn_duration.setAccessibleName("Clip length in seconds")
    win.spn_duration.valueChanged.connect(lambda _: win._on_duration_changed())
    dur_row.addWidget(_field_label("Length:", win.spn_duration))
    dur_row.addWidget(win.spn_duration)
    win.lbl_duration = QLabel("")
    win.lbl_duration.setVisible(False)  # removed 2026-12-01: readout clutter
    dur_row.addWidget(win.lbl_duration)
    dur_row.addStretch(1)
    details.addLayout(dur_row)
    hlab(details, "Preview output:")
    row3 = QHBoxLayout()
    row3.setSpacing(8)
    row3.addWidget(QLabel("Size:"))
    win.lbl_video_size = QLabel("canvas")
    win.lbl_video_size.setToolTip("Animation renders at the CANVAS document size")
    win.lbl_video_size.setWordWrap(True)
    win.lbl_video_size.setMinimumWidth(0)
    win.lbl_video_size.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Preferred)
    row3.addWidget(win.lbl_video_size)
    win.cmb_video_proxy = QComboBox()
    win.cmb_video_proxy.addItems(["Draft 360p", "Draft 720p", "HD 1080p", "Full (doc)"])
    win.cmb_video_proxy.setCurrentText("Draft 360p")
    tight(win.cmb_video_proxy, 12)
    win.cmb_video_proxy.setToolTip(
        "Preview resolution only, like video proxies: lighter = instant. "
        "Export always renders at full document size.")
    win.cmb_video_proxy.setAccessibleName("Preview resolution")
    win.cmb_video_proxy.setMinimumWidth(110)
    win.cmb_video_proxy.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
    win.cmb_video_proxy.currentTextChanged.connect(win._on_video_proxy_changed)
    win.lbl_preview = _field_label("Preview:", win.cmb_video_proxy)
    row3.addWidget(win.lbl_preview)
    row3.addWidget(win.cmb_video_proxy, 1)
    details.addLayout(row3)
    from app.ui.mod_controller import build_mod_section

    build_mod_section(win, details)
    win._motion_details_box.setVisible(False)
    g.addWidget(win._motion_details_box)
    play_row = QHBoxLayout()
    play_row.setSpacing(8)
    win.btn_video_play = QPushButton("Pause")
    win.btn_video_play.setToolTip("Play / pause video preview")
    win.btn_video_play.setAccessibleName("Play or pause motion preview")
    win.btn_video_play.setAccessibleDescription("Play / pause video preview")
    win.btn_video_play.setMinimumHeight(32)
    win.btn_video_play.setDefault(True)
    win.btn_video_play.clicked.connect(win._on_video_playpause)
    win.btn_video_play.setEnabled(False)  # no preview until Animate is on
    play_row.addWidget(win.btn_video_play)
    from PySide6.QtWidgets import QCheckBox as _Chk

    win.chk_video_pingpong = _Chk("Ping-pong")
    win.chk_video_pingpong.setChecked(False)
    win.chk_video_pingpong.setToolTip("Forward-backward loop (no jump cut)")
    win.chk_video_pingpong.setAccessibleName("Ping-pong loop")
    win.chk_video_pingpong.setEnabled(False)
    win.chk_video_pingpong.stateChanged.connect(lambda _: win._schedule_refresh())
    win.chk_video_pingpong.stateChanged.connect(lambda _: win._sync_duration_ui())
    play_row.addWidget(win.chk_video_pingpong, 1)
    g.addLayout(play_row)
    stale_row = QHBoxLayout()
    stale_row.setSpacing(8)
    win.lbl_stale = QLabel("")
    win.lbl_stale.setWordWrap(True)
    win.lbl_stale.setObjectName("subtitleLabel")
    win.lbl_stale.setAccessibleName("Preview status")
    win.lbl_stale.setVisible(False)
    stale_row.addWidget(win.lbl_stale, 1)
    win.btn_rebuild = QPushButton("Rebuild")
    win.btn_rebuild.setObjectName("opBtn")
    win.btn_rebuild.setToolTip("Re-render the preview from current canvas + preset (one click, no stale frames)")
    win.btn_rebuild.setAccessibleName("Rebuild stale preview")
    win.btn_rebuild.setVisible(False)
    win.btn_rebuild.clicked.connect(win._on_video_rebuild)
    stale_row.addWidget(win.btn_rebuild)
    g.addLayout(stale_row)


def build_clip_section(win, g: QVBoxLayout) -> None:
    """Clip import + timeline: disk-proxy session, absolute trim, 720p proxy.

    The canvas shows the clip dithered through the live preset recipe
    (no raw/proxy toggle: what you see is what the export renders).
    Export lives in the Export window (File → Export → Clip section);
    batch stays stills-only by design (no clip path there). Only the
    selected Motion source is visible (see the Source radios above).
    """
    open_row = QHBoxLayout()
    open_row.setSpacing(8)
    win.btn_clip_open = QPushButton("Open clip...")
    win.btn_clip_open.setToolTip("Import MP4/GIF/WebP (disk proxy 720p, absolute trim)")
    win.btn_clip_open.setAccessibleName("Open clip file")
    win.btn_clip_open.clicked.connect(win.open_clip_dialog)
    open_row.addWidget(win.btn_clip_open, 1)
    win.btn_clip_close = QPushButton("Close")
    win.btn_clip_close.setToolTip("Drop the session clip (stills untouched)")
    win.btn_clip_close.setAccessibleName("Close session clip")
    win.btn_clip_close.clicked.connect(win.close_clip)
    win.btn_clip_close.setEnabled(False)
    open_row.addWidget(win.btn_clip_close)
    g.addLayout(open_row)
    start_row = QHBoxLayout()
    start_row.setSpacing(8)
    from PySide6.QtWidgets import QDoubleSpinBox
    win.spn_clip_start_s = QDoubleSpinBox()
    win.spn_clip_start_s.setRange(0.0, 36000.0)
    win.spn_clip_start_s.setDecimals(1)
    win.spn_clip_start_s.setSingleStep(1.0)
    win.spn_clip_start_s.setValue(0.0)
    win.spn_clip_start_s.setToolTip("In-point in seconds (fast -ss seek for MP4, frame skip for GIF/WebP); 0 = from the start")
    win.spn_clip_start_s.setAccessibleName("Clip start seconds")
    win.lbl_clip_start_s = _field_label("Start at (s):", win.spn_clip_start_s)
    start_row.addWidget(win.lbl_clip_start_s)
    start_row.addWidget(win.spn_clip_start_s)
    start_row.addStretch(1)
    g.addLayout(start_row)
    win.lbl_clip_info = QLabel("No clip loaded — Open clip… to scrub and trim (720p disk proxy)")
    win.lbl_clip_info.setWordWrap(True)
    win.lbl_clip_info.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
    win.lbl_clip_info.setObjectName("subtitleLabel")
    win.lbl_clip_info.setAccessibleName("Clip information")
    win.lbl_clip_info.setToolTip("Framing follows IMAGE → Crop: the clip cover-fits the still canvas (mode/focus/zoom)")
    g.addWidget(win.lbl_clip_info)
    win.lbl_clip_crop = QLabel("Framing: IMAGE → Crop (cover-fit to the still canvas)")
    win.lbl_clip_crop.setWordWrap(True)
    win.lbl_clip_crop.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
    win.lbl_clip_crop.setObjectName("subtitleLabel")
    win.lbl_clip_crop.setToolTip("No per-clip framing: adjust IMAGE → Crop (Adjust crop...) and the clip follows, preview and export alike")
    g.addWidget(win.lbl_clip_crop)
    trim_row = QGridLayout()
    trim_row.setHorizontalSpacing(8)
    trim_row.setVerticalSpacing(8)
    win.spn_clip_start = QSpinBox()
    win.spn_clip_start.setRange(0, 0)
    win.spn_clip_start.setToolTip("First frame of the range (inclusive)")
    win.spn_clip_start.setAccessibleName("Trim start frame")
    win.spn_clip_start.valueChanged.connect(lambda _: win._on_clip_range())
    win.lbl_clip_trim = _field_label("Trim:", win.spn_clip_start)
    trim_row.addWidget(win.lbl_clip_trim, 0, 0)
    trim_row.addWidget(win.spn_clip_start, 0, 1)
    win.lbl_clip_in_time = QLabel("–")
    win.lbl_clip_in_time.setObjectName("subtitleLabel")
    win.lbl_clip_in_time.setAccessibleName("Trim in timecode")
    win.lbl_clip_in_time.setToolTip("In point as frame · seconds at clip fps")
    trim_row.addWidget(win.lbl_clip_in_time, 0, 2)
    win.btn_clip_in_now = QPushButton("In ←")
    win.btn_clip_in_now.setToolTip("Set trim in at the playhead")
    win.btn_clip_in_now.setAccessibleName("Set trim in at playhead")
    win.btn_clip_in_now.setEnabled(False)
    win.btn_clip_in_now.clicked.connect(win._on_clip_in_now)
    trim_row.addWidget(win.btn_clip_in_now, 0, 3)
    sep = QLabel("–")
    sep.setObjectName("subtitleLabel")
    sep.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
    trim_row.addWidget(sep, 1, 0)
    win.spn_clip_end = QSpinBox()
    win.spn_clip_end.setRange(0, 0)
    win.spn_clip_end.setToolTip("Last frame of the range (inclusive)")
    win.spn_clip_end.setAccessibleName("Trim end frame")
    win.spn_clip_end.valueChanged.connect(lambda _: win._on_clip_range())
    trim_row.addWidget(win.spn_clip_end, 1, 1)
    win.lbl_clip_out_time = QLabel("–")
    win.lbl_clip_out_time.setObjectName("subtitleLabel")
    win.lbl_clip_out_time.setAccessibleName("Trim out timecode")
    win.lbl_clip_out_time.setToolTip("Out point as frame · seconds at clip fps")
    trim_row.addWidget(win.lbl_clip_out_time, 1, 2)
    win.btn_clip_out_now = QPushButton("Out ←")
    win.btn_clip_out_now.setToolTip("Set trim out at the playhead")
    win.btn_clip_out_now.setAccessibleName("Set trim out at playhead")
    win.btn_clip_out_now.setEnabled(False)
    win.btn_clip_out_now.clicked.connect(win._on_clip_out_now)
    trim_row.addWidget(win.btn_clip_out_now, 1, 3)
    trim_row.setColumnStretch(4, 1)
    win.lbl_clip_pos = QLabel("–")
    win.lbl_clip_pos.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
    win.lbl_clip_pos.setObjectName("subtitleLabel")
    win.lbl_clip_pos.setAccessibleName("Timeline position")
    win.lbl_clip_pos.setToolTip("Timeline position (frame / total)")
    g.addLayout(trim_row)
    # Transport (play/scrub/position) lives over the canvas, mirroring
    # the still-motion bar: window_assembly reparents these widgets to
    # `_clip_bar_widget` in setup_previews (same slot as _video_bar).
    win.btn_clip_play = QPushButton("Play")
    win.btn_clip_play.setToolTip("Play / pause the trimmed range, dithered (no audio in-app)")
    win.btn_clip_play.setAccessibleName("Play or pause clip preview")
    win.btn_clip_play.setEnabled(False)
    win.btn_clip_play.clicked.connect(win._on_clip_playpause)
    win.sld_clip = QSlider(Qt.Horizontal)
    win.sld_clip.setRange(0, 0)
    win.sld_clip.setEnabled(False)
    win.sld_clip.setToolTip("Scrub the trimmed range, dithered (visual only, no audio)")
    win.sld_clip.setAccessibleName("Clip scrub")
    win.sld_clip.valueChanged.connect(lambda v: win._on_clip_scrub(v))
    from PySide6.QtWidgets import QWidget as _StripBox

    win._clip_strip = _StripBox()
    strip_lay = QHBoxLayout(win._clip_strip)
    strip_lay.setContentsMargins(0, 2, 0, 0)
    strip_lay.setSpacing(2)
    win._clip_thumb_btns = []
    g.addWidget(win._clip_strip)
