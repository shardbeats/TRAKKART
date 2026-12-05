from __future__ import annotations


from pathlib import Path


import os


import sys


"""UI basics pins (layout, theme, polish, extras). (merged dic-2026, 0 tests removed)."""


# ---- from tests/test_layout.py: Layout regression: the control panel must fit its scroll viewport. ----


PANEL_BUDGET = 480


def test_panel_fits_viewport(window):
    window.resize(1280, 780)
    window.show()
    from PySide6.QtWidgets import QScrollArea

    scrolls = window.findChildren(QScrollArea)
    assert len(scrolls) == 1
    sc = scrolls[0]
    inner = sc.widget()
    assert inner is not None
    content_w = inner.minimumSizeHint().width()
    assert content_w <= PANEL_BUDGET, f"panel overflows: {content_w}px"


def test_no_empty_combos(window):
    from PySide6.QtWidgets import QComboBox

    empties = [c for c in window.findChildren(QComboBox) if c.count() == 0]
    assert empties == []


def test_menus_complete(window):
    names = [a.text() for a in window.menuBar().actions()]
    assert names == ["File", "Edit", "View", "Help"]

    def items(menu_name):
        for a in window.menuBar().actions():
            if a.text() == menu_name and a.menu():
                return [x.text() for x in a.menu().actions()]
        return []

    view = items("View")
    assert "Refresh preview" in view
    assert "Viewport" in view and "Theme" not in view
    file_items = items("File")
    assert "Settings..." in file_items
    assert items("Help") == ["Quick tour...", "Open samples folder",
                             "Keyboard shortcuts...", "User manual...",
                             "Show logs folder", "Copy last error report",
                             "About TRAKKART..."]


def test_viewport_actions_synced(window):
    window.set_viewport_mode("still")
    assert window._act_viewport_still.isChecked()
    assert not window._act_viewport_live.isChecked()


# ---- from tests/test_theme.py: Static dark stylesheet tests (no theme switching). ----


THEME_FILE = Path(__file__).resolve().parent.parent / "app" / "ui" / "theme.qss"


def test_stylesheet_loads_with_suite_tokens():
    assert THEME_FILE.exists()
    css = THEME_FILE.read_text(encoding="utf-8")
    assert css
    for token in ("#151617", "#F5A623", "#E5E5E5", "#45474A", "Segoe UI", "#exportBtn"):
        assert token in css, token


def test_stylesheet_covers_selectors():
    css = THEME_FILE.read_text(encoding="utf-8")
    for sel in ("QGroupBox", "QPushButton#exportBtn", "QSlider::groove:horizontal",
                "QMenuBar", "QStatusBar", "QLabel#previewFrame",
                "QLabel#sectionLabel", "QPushButton#accordion",
                "QRadioButton", "QListWidget", "QDoubleSpinBox"):
        assert sel in css, sel


def test_stylesheet_covers_focus_and_disabled():
    css = THEME_FILE.read_text(encoding="utf-8")
    for sel in ("QPushButton:focus",
                "QComboBox:disabled",
                "QSlider::handle:horizontal:disabled",
                "QCheckBox:disabled"):
        assert sel in css, sel
    css = THEME_FILE.read_text(encoding="utf-8")
    for sel in ("QGroupBox", "QPushButton#exportBtn", "QSlider::groove:horizontal",
                "QMenuBar", "QStatusBar", "QLabel#previewFrame",
                "QLabel#sectionLabel", "QPushButton#accordion",
                "QRadioButton", "QListWidget", "QDoubleSpinBox"):
        assert sel in css, sel


def test_window_applies_stylesheet(tmp_path):
    import os

    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    from app.ui.main_window import MainWindow

    QApplication.instance() or QApplication([])
    w = MainWindow(out_dir=tmp_path / "o", db_path=tmp_path / "h.db")
    assert "151617" in w.styleSheet()
    assert w.statusBar() is not None
    w.close()


# ---- from tests/test_ui_polish.py: UI polish pins: readability of values, navigation and export grouping. ----


def test_normalized_values_keep_a_decimal():
    from app.ui.panels.widgets import value_text

    assert value_text(100, 100.0, "×") == "1.0×"
    assert value_text(125, 100.0) == "1.25"
    assert value_text(50, None, "%") == "50%"
    assert value_text(0, 10.0) == "0.0"
    assert value_text(3, 1.0) == "3"
    assert value_text(-40) == "-40"


def test_accordion_reads_as_navigation(window):
    pages = window._accordion_pages
    assert pages[0][0].text().startswith("▾")
    assert all(btn.text().startswith("▸") for btn, _ in pages[1:])
    pages[1][0].setChecked(True)
    assert pages[1][0].text().startswith("▾")
    assert pages[0][0].text().startswith("▸")
    assert pages[0][1].isHidden()


def test_canvas_link_uses_drawn_icon(window):
    assert not window.btn_canvas_link.icon().isNull()
    assert "__CHECK__" not in window.styleSheet()


def test_export_groups_and_scroll(window, tmp_path):
    from PySide6.QtWidgets import QLabel

    from app.ui.export_dialog import ExportDialog

    dlg = ExportDialog(window.src, {"ratio": "1:1"}, base="d", out_dir=str(tmp_path))
    try:
        assert dlg._scroll.widgetResizable() is True
        heads = [lbl.text() for lbl in dlg.findChildren(QLabel)
                 if lbl.objectName() == "sectionLabel"]
        for head in ("Stills:", "Motion:", "Print & device:", "Files to write:"):
            assert head in heads, head
    finally:
        dlg.close()


# ---- from tests/test_extras.py: Extras tests: detection (pure) + Settings group (Qt). ----


os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


def test_extras_detection_pure():
    from app import extras as _ex

    assert _ex.is_frozen() is False  # pytest never runs frozen
    accel_ok, accel_txt = _ex.accel_status()
    assert isinstance(accel_ok, bool) and accel_txt
    video_ok, video_txt = _ex.video_status()
    assert isinstance(video_ok, bool) and video_txt
    assert _ex.missing_packages("accel") == ("numba",)
    assert _ex.missing_packages("video") == ("imageio", "imageio-ffmpeg")
    assert _ex.pip_install_cmd(("numba",)) == [sys.executable, "-m", "pip", "install", "numba"]
    import pytest

    with pytest.raises(ValueError):
        _ex.missing_packages("nope")


def test_settings_extras_group_dev(qt_app, monkeypatch):
    import app.extras as _ex
    from app.export_prefs import ExportPrefs
    from app.ui.settings_dialog import SettingsDialog

    monkeypatch.setattr(_ex, "is_frozen", lambda: False)
    monkeypatch.setattr(_ex, "accel_status", lambda: (False, "numpy fallback"))
    monkeypatch.setattr(_ex, "video_status", lambda: (False, "MP4 disabled"))
    dlg = SettingsDialog(ExportPrefs(), data_dir="/tmp", recent_count=0)
    try:
        assert "numpy fallback" in dlg.lbl_accel.text()
        assert "MP4 disabled" in dlg.lbl_video.text()
        assert dlg.btn_accel.isEnabled() and dlg.btn_video.isEnabled()
        assert "Restart" in dlg.lbl_extra_note.text() or "restart" in dlg.lbl_extra_note.text()
    finally:
        from tests.conftest import close_dialog

        close_dialog(dlg)


def test_settings_extras_group_frozen(qt_app, monkeypatch):
    import app.extras as _ex
    from app.export_prefs import ExportPrefs
    from app.ui.settings_dialog import SettingsDialog

    monkeypatch.setattr(_ex, "is_frozen", lambda: True)
    dlg = SettingsDialog(ExportPrefs(), data_dir="/tmp", recent_count=0)
    try:
        assert not dlg.btn_accel.isEnabled() and not dlg.btn_video.isEnabled()
        assert "included" in dlg.lbl_extra_note.text() or "official" in dlg.lbl_extra_note.text()
    finally:
        from tests.conftest import close_dialog

        close_dialog(dlg)
