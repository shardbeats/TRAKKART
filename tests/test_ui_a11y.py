"""UI a11y pins (§12 Fase A-C): foco, teclado, buddies, contraste, estados."""

from __future__ import annotations

from PySide6.QtCore import Qt


def test_zoom_badge_is_keyboard_operable(window):
    badge = window.lbl_zoom
    assert badge.focusPolicy() == Qt.StrongFocus
    assert badge.accessibleName()
    fired = []
    badge.onClick(lambda: fired.append(1))
    from PySide6.QtGui import QKeyEvent
    from PySide6.QtCore import QEvent

    ev = QKeyEvent(QEvent.KeyPress, Qt.Key_Return, Qt.NoModifier)
    badge.keyPressEvent(ev)
    assert fired == [1]


def test_value_slider_home_resets(window):
    from app.ui.widgets import ValueSlider

    sld = ValueSlider(Qt.Horizontal)
    sld.setRange(0, 100)
    sld.setValue(80)
    sld.setDefault(20)
    from PySide6.QtGui import QKeyEvent
    from PySide6.QtCore import QEvent

    ev = QKeyEvent(QEvent.KeyPress, Qt.Key_Home, Qt.NoModifier)
    sld.keyPressEvent(ev)
    assert sld.value() == 20
    assert sld.focusPolicy() == Qt.StrongFocus


def test_slider_labels_have_buddies_and_names(window):
    from app.ui.panels.widgets import labeled_slider, seed_row, spin_row
    from PySide6.QtWidgets import QVBoxLayout, QWidget

    host = QWidget()
    lay = QVBoxLayout(host)
    sld, _val = labeled_slider(window, lay, "Grano", 0, 100, 10, "grain tip")
    assert sld.accessibleName() == "Grano"
    assert sld.accessibleDescription() == "grain tip"
    spn = spin_row(lay, "Semilla", 0, 10, 1, "seed tip")
    assert spn.accessibleName() == "Semilla"
    spn2, dice = seed_row(lay, window, "_t_spn", "_t_dice", "Motivo", 5, "tip", "roll tip")
    try:
        assert spn2.accessibleName() == "Motivo"
        assert dice.text() == "Roll"
        assert dice.accessibleName()
    finally:
        host.deleteLater()


def test_disabled_contrast_is_readable():
    from pathlib import Path

    qss = Path("app/ui/theme.qss").read_text(encoding="utf-8")
    assert "#383B40" not in qss
    assert "#6B6E73" in qss


def test_focus_ring_covers_interactives():
    from pathlib import Path

    qss = Path("app/ui/theme.qss").read_text(encoding="utf-8")
    for sel in ("QPushButton:focus", "QCheckBox:focus", "QSlider:focus", "QListWidget:focus"):
        assert sel in qss, sel


def test_empty_state_cta_and_retry(window):
    assert window.btn_empty_open is not None
    assert window.btn_empty_open.accessibleName()
    assert window.btn_preview_retry is not None
    window._report_error("Preview error", "[E0007] boom")
    assert "boom" in window.lbl_status.text().lower() or "preview" in window.lbl_status.text().lower()
    assert window.lbl_res.accessibleDescription()


def test_reduced_motion_envlengthens_timers(monkeypatch, tmp_path):
    import os

    monkeypatch.setenv("TRAKKART_REDUCED_MOTION", "1")
    from pathlib import Path as _P

    from app.ui.main_window import MainWindow

    w = MainWindow(out_dir=_P(str(tmp_path)) / "o", db_path=_P(str(tmp_path)) / "h.db",
                   prefs_path=_P(str(tmp_path)) / "p.json")
    try:
        assert w._preview_timer.interval() >= 700
        assert w._video_timer.interval() >= 500
        assert w.lbl_res._resize_timer.interval() >= 500
    finally:
        w.store.close()
        w.close()
    os.environ.pop("TRAKKART_REDUCED_MOTION", None)


def test_all_value_widgets_have_accessible_names(window):
    from PySide6.QtWidgets import QCheckBox, QComboBox, QDoubleSpinBox, QSlider, QSpinBox
    bad = sorted(f"{type(w).__name__}:{w.objectName() or '?'}"
                 for cls in (QSlider, QSpinBox, QDoubleSpinBox, QComboBox, QCheckBox)
                 for w in window.findChildren(cls)
                 if not w.accessibleName())
    assert bad == []


def test_transport_and_canvas_have_names(window):
    assert window.sld_video.accessibleName()
    assert window.btn_video_play_top.accessibleName()
    assert window.btn_video_play.accessibleName()
    assert window.lbl_res.accessibleName() == "Result preview"


def test_canvas_keyboard_zoom_pan_fit(window):
    from PySide6.QtCore import QEvent, Qt
    from PySide6.QtGui import QKeyEvent
    c = window.lbl_res
    assert c.focusPolicy() == Qt.StrongFocus
    from PySide6.QtGui import QPixmap
    pm = QPixmap(64, 64)
    pm.fill(Qt.gray)
    c.setPixmap(pm)
    c.resize(100, 100)  # deterministic: zoomed image overflows, pan has room
    before = c.effective_scale()
    c.keyPressEvent(QKeyEvent(QEvent.KeyPress, Qt.Key_Plus, Qt.NoModifier))
    assert c.effective_scale() > before
    c.keyPressEvent(QKeyEvent(QEvent.KeyPress, Qt.Key_Plus, Qt.NoModifier))
    pan_before = (c._pan.x(), c._pan.y())
    c.keyPressEvent(QKeyEvent(QEvent.KeyPress, Qt.Key_Right, Qt.NoModifier))
    assert (c._pan.x(), c._pan.y()) != pan_before
    c.keyPressEvent(QKeyEvent(QEvent.KeyPress, Qt.Key_0, Qt.NoModifier))
    assert c.is_fit()


def test_theme_contrast_audit():
    from tools.audit.audit_contrast import PAIRS, ratio
    from pathlib import Path
    qss = Path("app/ui/theme.qss").read_text(encoding="utf-8").lower()
    for fg, bg, use, minimum in PAIRS:
        assert fg.lower() in qss and bg.lower() in qss, (use, fg, bg)
        assert ratio(fg, bg) >= minimum, (use, fg, bg, ratio(fg, bg))


def test_playpause_shortcut_toggles(window):
    from PySide6.QtCore import QEvent, Qt
    from PySide6.QtGui import QKeyEvent
    from app.ui import video_controller as vc
    window.chk_video.setChecked(True)
    vc.toggle(window)
    paused = window._video_playing
    window.keyPressEvent(QKeyEvent(QEvent.KeyPress, Qt.Key_P, Qt.NoModifier))
    assert window._video_playing is not paused


def test_playpause_shortcut_ignores_text_fields(window, monkeypatch):
    from PySide6.QtCore import QEvent, Qt
    from PySide6.QtGui import QKeyEvent
    from PySide6.QtWidgets import QApplication
    from app.ui import video_controller as vc
    window.chk_video.setChecked(True)
    vc.toggle(window)
    before = window._video_playing
    monkeypatch.setattr(QApplication, 'focusWidget',
                        lambda: window.txt_ascii_custom)
    window.keyPressEvent(QKeyEvent(QEvent.KeyPress, Qt.Key_P, Qt.NoModifier))
    assert window._video_playing is before


def test_reduced_motion_starts_paused(window, monkeypatch):
    from app.ui import video_controller as vc
    monkeypatch.setenv("TRAKKART_REDUCED_MOTION", "1")
    window.chk_video.setChecked(True)
    vc.toggle(window)
    assert window._video_playing is False
    assert window.btn_video_play.text() == "Play"


def test_photosensitive_hint(window):
    from app.anim.limits import photosensitive_hint
    assert photosensitive_hint("hue", 30) is not None
    assert photosensitive_hint("phase", 60) is not None
    assert photosensitive_hint("hue", 8) is None
    assert photosensitive_hint("dissolve", 60) is None
    window.cmb_video_mode.setCurrentText("hue")
    window.cmb_video_fps.setCurrentText("30")
    window._sync_photo_hint()
    assert window.lbl_photo_hint.isHidden() is False
    assert "3 flashes" in window.lbl_photo_hint.text()
    window.cmb_video_mode.setCurrentText("dissolve")
    window._sync_photo_hint()
    assert window.lbl_photo_hint.isHidden() is True


def test_icon_buttons_have_accessible_names(window, tmp_path):
    from PySide6.QtWidgets import QPushButton

    def _icon_only(b):
        text = (b.text() or "").strip()
        # Solo-simbolo: <=2 chars no alfanumericos ("X" latina es
        # alfanumerica pero aqui es affordance de limpiar/cancelar).
        return bool(text) and (text == "X" or (len(text) <= 2 and not text[0].isalnum()))

    def _bad_for(root, tag):
        return [f"{tag}:{b.objectName() or b.text()}"
                for b in root.findChildren(QPushButton)
                if _icon_only(b) and not b.accessibleName()]

    bad = _bad_for(window, "win")

    from app.ui.palette_dialog import CustomPaletteDialog

    pal = CustomPaletteDialog([(255, 0, 0), (0, 255, 0), (0, 0, 255)], parent=window)
    try:
        bad += _bad_for(pal, "palette")
    finally:
        pal.close()
        pal.deleteLater()

    from app.ui.export_dialog import ExportDialog

    dlg = ExportDialog(window.src, {"ratio": "1:1"}, base="d", out_dir=str(tmp_path),
                       clip_info={"name": "clip", "span": 12, "frames": 12, "fps": 24,
                                  "start": 0, "end": 11, "duration": 0.5, "path": "",
                                  "size": [320, 240]}, parent=window)
    try:
        bad += _bad_for(dlg, "export")
    finally:
        dlg.close()
        dlg.deleteLater()

    assert bad == []


def test_export_dialog_adapts_to_short_screens(window, tmp_path):
    from app.ui.export_dialog import ExportDialog

    dlg = ExportDialog(window.src, {"ratio": "1:1"}, base="d", out_dir=str(tmp_path))
    try:
        assert dlg.minimumWidth() == 480
        assert dlg.list_files.minimumHeight() >= 140
        assert dlg.list_files.maximumHeight() <= 220
        assert dlg.list_files.accessibleName()
    finally:
        dlg.close()
        dlg.deleteLater()


def test_method_row_tab_order(window):
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication

    window.show()
    window.activateWindow()
    dither_btn = next(b for b, _c in window._accordion_pages if "DITHER" in b.text())
    dither_btn.setChecked(True)
    QApplication.processEvents()
    window.btn_method_prev.setFocus()
    assert QApplication.focusWidget() is window.btn_method_prev
    QTest.keyClick(window.btn_method_prev, Qt.Key_Tab)
    assert QApplication.focusWidget() is window.cmb_method
    QTest.keyClick(window.cmb_method, Qt.Key_Tab)
    assert QApplication.focusWidget() is window.btn_method_next
    QTest.keyClick(window.btn_method_next, Qt.Key_Tab)
    assert QApplication.focusWidget() is window.chk_serpentine


def test_serpentine_defaults_to_ed(window):
    # Startup preset (SLIME_FS) is already floyd: step away first so the
    # first floyd set below actually fires currentTextChanged.
    window.cmb_method.setCurrentText("bayer8")
    window.cmb_method.setCurrentText("floyd")
    assert window.chk_serpentine.isChecked() is True
    window.cmb_method.setCurrentText("bayer8")
    assert window.chk_serpentine.isChecked() is False
    window.cmb_method.setCurrentText("floyd")
    window.chk_serpentine.setChecked(False)  # user touches
    window.cmb_method.setCurrentText("jjn")
    assert window.chk_serpentine.isChecked() is False  # not fought


def test_serpentine_default_on_set_matches_e2(window):
    # E2 (docs/research/dither-e2-serpentine.md): the pre-registered 70%
    # rule added no winner, so only the Task 2 floyd default survives.
    from app.dither import SERP_DEFAULT_ON

    assert SERP_DEFAULT_ON == frozenset({"floyd"})
    for method in sorted(SERP_DEFAULT_ON):
        window._serp_touched = False
        window.cmb_method.setCurrentText("bayer8")
        window.cmb_method.setCurrentText(method)
        assert window.chk_serpentine.isChecked() is True


def test_serpentine_defaults_off_for_e2_non_winners(window):
    # E2 kept every other visible ED engine OFF by default (atkinson,
    # jjn, ostromoukhov, ...): stepping to them must not check the box.
    from app.dither import SERP_DEFAULT_ON, VISIBLE_METHODS
    from app.kernels import ED_METHODS

    others = [m for m in ED_METHODS
              if m in VISIBLE_METHODS and m not in SERP_DEFAULT_ON]
    assert set(others) >= {"atkinson", "jjn", "ostromoukhov"}
    for method in others:
        window._serp_touched = False
        window.cmb_method.setCurrentText("floyd")
        window.cmb_method.setCurrentText(method)
        assert window.chk_serpentine.isChecked() is False


def test_recipe_load_resets_serpentine_touch(window):
    # E2 reviewer note: an explicit recipe load clears the manual touch,
    # so later method steps re-default instead of replaying stale intent.
    from app.presets import Preset

    # Step away first: the startup recipe already sits on floyd, so a lone
    # setCurrentText("floyd") would not fire (same pattern as
    # test_serpentine_defaults_to_ed above).
    window.cmb_method.setCurrentText("bayer8")
    window.cmb_method.setCurrentText("floyd")
    assert window.chk_serpentine.isChecked() is True
    window.chk_serpentine.setChecked(False)  # user touches
    assert window._serp_touched is True
    preset = Preset(name="t", method="bayer8", serpentine=False)
    window._apply_preset_obj(preset, name="t")
    assert window._serp_touched is False
    assert window.chk_serpentine.isChecked() is False
    window.cmb_method.setCurrentText("floyd")
    assert window.chk_serpentine.isChecked() is True  # defaults again
