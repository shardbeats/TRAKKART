"""Motion section structure pins (ui-review fix, Task 1)."""

from __future__ import annotations


def test_motion_details_structure(window):
    from PySide6.QtWidgets import QLabel

    labels = [w.text() for w in window._motion_details_box.findChildren(QLabel)]
    assert any(t == "Timing:" for t in labels)
    assert any(t == "Preview output:" for t in labels)


def test_motion_layout_spacing_and_stretch(window):
    lay = window._motion_still_box.layout()
    assert lay.spacing() == 8
    assert window.cmb_video_frames.minimumWidth() <= 72
    assert window.spn_duration.maximumWidth() <= 128


def test_motion_labels_have_buddies(window):
    assert window.lbl_video_frames.buddy() is window.cmb_video_frames
    assert window.lbl_video_fps.buddy() is window.cmb_video_fps


def test_motion_a11y_names(window):
    assert window.cmb_video_mode.accessibleName() == "Motion mode"
    assert window.cmb_video_frames.accessibleName() == "Frames per loop"
    assert window.cmb_video_fps.accessibleName() == "Frames per second"
    assert window.spn_duration.accessibleName() == "Clip length in seconds"
    assert window.cmb_video_proxy.accessibleName() == "Preview resolution"
    assert window.chk_video_pingpong.accessibleName() == "Ping-pong loop"
    assert window.lbl_stale.accessibleName() == "Preview status"
    assert window.btn_rebuild.accessibleName() == "Rebuild stale preview"


def test_motion_button_roles(window):
    assert window.btn_video_play.isDefault()
    assert window.btn_video_play.minimumHeight() >= 32
    assert window.btn_rebuild.objectName() == "opBtn"
    assert window.btn_motion_details.toolTip() != ""
    assert "Details" in window.btn_motion_details.text()


def test_clip_labels_have_buddies(window):
    from PySide6.QtWidgets import QLabel

    by_text = {w.text(): w for w in window._motion_clip_box.findChildren(QLabel)}
    assert by_text["Start at (s):"].buddy() is window.spn_clip_start_s
    assert by_text["Trim:"].buddy() is window.spn_clip_start


def test_clip_spacing_and_names(window):
    assert window._motion_clip_box.layout().spacing() == 8
    assert window.spn_clip_start_s.accessibleName() != ""
    assert window.sld_clip.accessibleName() != ""
    assert window.btn_clip_play.accessibleName() != ""


def test_clip_transport_on_canvas(window):
    # Clip transport lives over the canvas (same slot as the still
    # motion bar), not inside the MOTION panel: same widgets, moved.
    from app.ui import clip_controller as cc

    bar = window._clip_bar_widget
    assert window.btn_clip_play.parent() is bar
    assert window.sld_clip.parent() is bar
    assert window.lbl_clip_pos.parent() is bar
    assert window.btn_clip_play not in window._motion_clip_box.findChildren(
        type(window.btn_clip_play))
    assert bar.isHidden()  # no clip yet: bar stays away
    # Opening a clip selects footage and raises the canvas transport.
    gif = window.out_dir.parent / "transport.gif"
    from PIL import Image as Img

    frames = [Img.new("RGB", (48, 48), (i * 40 % 256, 30, 90)) for i in range(4)]
    frames[0].save(str(gif), save_all=True, append_images=frames[1:],
                   duration=100, loop=0)
    assert cc.open_path(window, gif) is True
    assert not bar.isHidden()
    assert window._video_bar_widget.isHidden()
    # Back to the still: canvas transport swaps, never both at once.
    cc.set_motion_source(window, "still")
    assert bar.isHidden()
    cc.close_clip(window)
    assert bar.isHidden()


def test_clip_bar_hidden_when_clip_source_without_clip(window):
    from app.ui import clip_controller as cc

    cc.set_motion_source(window, "clip")
    assert window._clip_bar_widget.isHidden()


def test_fix_f1_single_mode_label(window):
    from PySide6.QtWidgets import QLabel

    modes = [w for w in window._motion_still_box.findChildren(QLabel)
             if w.text() == "Mode:"]
    assert len(modes) == 1
    assert modes[0].buddy() is window.cmb_video_mode


def test_fix_f2_size_preview_cedes(window):
    from PySide6.QtWidgets import QSizePolicy

    assert window.lbl_video_size.minimumWidth() == 0
    assert (window.lbl_video_size.sizePolicy().horizontalPolicy()
            == QSizePolicy.Ignored)
