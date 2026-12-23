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
            == QSizePolicy.Preferred)


def _show_motion(window, qt_app, *, details=False, clip=False):
    window.resize(1440, 900)
    window.show()
    for btn, _content in window._accordion_pages:
        if "MOTION" in btn.text().upper():
            btn.setChecked(True)
            break
    if details:
        window.btn_motion_details.setChecked(True)
    if clip:
        window.rb_motion_clip.setChecked(True)
    for _ in range(8):
        qt_app.processEvents()


def _hbox_with(host, widget):
    from PySide6.QtWidgets import QHBoxLayout

    for lay in host.findChildren(QHBoxLayout):
        for i in range(lay.count()):
            item = lay.itemAt(i)
            if item is not None and item.widget() is widget:
                return lay
    return None


def test_duration_row_keeps_spin_next_to_label(window, qt_app):
    from PySide6.QtCore import QPoint
    from PySide6.QtWidgets import QLabel

    _show_motion(window, qt_app, details=True)
    host = window._motion_details_box
    lbl = next(w for w in host.findChildren(QLabel)
               if w.buddy() is window.spn_duration)
    gap = (window.spn_duration.mapTo(host, QPoint(0, 0)).x()
           - lbl.mapTo(host, QPoint(lbl.width(), 0)).x())
    assert gap <= 16


def test_size_row_gives_spare_width_to_preview(window, qt_app):
    from PySide6.QtCore import QPoint

    _show_motion(window, qt_app, details=True)
    host = window._motion_details_box
    size_lbl = window.lbl_video_size
    size_end = (size_lbl.mapTo(host, QPoint(0, 0)).x()
                + size_lbl.fontMetrics().horizontalAdvance(size_lbl.text()))
    preview_x = window.lbl_preview.mapTo(host, QPoint(0, 0)).x()
    assert preview_x - size_end <= 24
    assert window.cmb_video_proxy.width() >= 150


def test_lfo_controls_have_room_and_8px_spacing(window, qt_app):
    _show_motion(window, qt_app, details=True)
    host = window._motion_details_box
    shape_row = _hbox_with(host, window.cmb_mod_shape)
    assert shape_row is not None and shape_row.spacing() == 8
    assert _hbox_with(host, window.chk_mod_bipolar) is shape_row
    tune_row = _hbox_with(host, window.spn_mod_loops)
    assert tune_row is not None and tune_row.spacing() == 8
    assert _hbox_with(host, window.spn_mod_phase) is tune_row
    for spin in (window.spn_mod_loops, window.spn_mod_phase):
        assert spin.width() >= 88
        assert spin.width() >= spin.fontMetrics().horizontalAdvance("8.00") + 40


def test_clip_trim_controls_fit_panel(window, qt_app):
    from PySide6.QtCore import QPoint
    from PySide6.QtWidgets import QScrollArea

    _show_motion(window, qt_app, details=True, clip=True)
    for spin in (window.spn_clip_start, window.spn_clip_end):
        spin.setRange(0, 119)
        spin.setValue(119)
    window.lbl_clip_in_time.setText("119 · 11.9s")
    window.lbl_clip_out_time.setText("119 · 11.9s")
    window.lbl_clip_info.setText(
        "club_with_a_rather_long_name_cover.gif · 120f @10fps · "
        "trim 0-119 (= 12.0s @ 10fps) · disk proxy 720p")
    for _ in range(8):
        qt_app.processEvents()
    box = window._motion_clip_box
    scroll = box.parentWidget()
    while scroll is not None and not isinstance(scroll, QScrollArea):
        scroll = scroll.parentWidget()
    assert scroll is not None
    vp = scroll.viewport().width()
    # The clip box itself must not force horizontal overflow. Other rows
    # (e.g. Source) may widen the scroll content under offscreen fonts.
    assert box.minimumSizeHint().width() <= vp - 8
    assert box.width() <= box.parentWidget().width()
    for w in (window.spn_clip_start, window.lbl_clip_in_time,
              window.btn_clip_in_now, window.spn_clip_end,
              window.lbl_clip_out_time, window.btn_clip_out_now,
              window.lbl_clip_info, window.lbl_clip_crop):
        right = w.mapTo(box, QPoint(w.width(), 0)).x()
        assert right <= box.width(), w.objectName() or type(w).__name__
        assert w.width() >= w.sizeHint().width() or w.wordWrap()
    for spin in (window.spn_clip_start, window.spn_clip_end):
        assert spin.width() >= spin.fontMetrics().horizontalAdvance("119") + 40
