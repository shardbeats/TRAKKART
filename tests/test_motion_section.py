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
