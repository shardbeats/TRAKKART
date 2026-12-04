"""Motors grid: 38 thumbnails dialog, chunk fill, fill_all, click-applies, opener (offscreen)."""

import pytest

from app.dither import VISIBLE_METHODS


def test_motors_grid_builds_38_cells(window):
    from app.ui.motors_dialog import MotorsDialog
    from tests.conftest import close_dialog

    dlg = MotorsDialog(window)
    try:
        assert len(dlg._cells) == 38
        assert set(dlg._cells.keys()) == set(VISIBLE_METHODS)
        assert list(dlg._pending) == list(VISIBLE_METHODS)
    finally:
        close_dialog(dlg)


def test_motors_grid_fill_all(window):
    from app.ui.motors_dialog import MotorsDialog
    from tests.conftest import close_dialog

    dlg = MotorsDialog(window)
    try:
        dlg.fill_all()
        assert dlg._pending == []
        for method, btn in dlg._cells.items():
            assert not btn.icon().isNull(), f"cell {method} has no thumbnail"
    finally:
        close_dialog(dlg)


def test_motors_grid_click_applies_method(window):
    from app.ui.motors_dialog import MotorsDialog
    from tests.conftest import close_dialog

    if window.cmb_method.currentText() == "floyd":
        window.cmb_method.setCurrentText("bayer4")
    window.refresh()
    window._last_recipe_t -= 5.0  # fuera de la ventana: paso discreto
    dlg = MotorsDialog(window)
    try:
        dlg.fill_all()
        dlg._cells["floyd"].click()
        assert window.cmb_method.currentText() == "floyd"
        assert "Method: floyd" in window.lbl_status.text()
        window.refresh()  # live mode debouncea: vaciar el timer en test
        assert window._recipe_undo.can_undo()
    finally:
        close_dialog(dlg)


def test_motors_grid_no_image_no_open(window):
    from app.ui.motors_dialog import MotorsDialog

    window.src = None
    with pytest.raises(ValueError):
        MotorsDialog(window)


def test_motors_grid_chunk_fills_progressively(window):
    from app.dither import VISIBLE_METHODS
    from app.ui.motors_dialog import CHUNK, MotorsDialog
    from tests.conftest import close_dialog

    methods = list(VISIBLE_METHODS)
    dlg = MotorsDialog(window)
    try:
        dlg._timer.stop()  # sin qtbot en el repo: se avanza manualmente
        assert len(dlg._pending) == len(methods)
        dlg._fill_chunk()
        assert len(dlg._pending) == len(methods) - CHUNK
        for method in methods[:CHUNK]:
            assert not dlg._cells[method].icon().isNull(), f"cell {method} has no thumbnail"
        assert dlg._cells[methods[CHUNK]].icon().isNull()
        while dlg._pending:
            dlg._fill_chunk()
        assert dlg._pending == []
        assert not dlg._timer.isActive()
    finally:
        close_dialog(dlg)


def test_open_motors_grid_from_window(window, monkeypatch):
    from app.ui.motors_dialog import MotorsDialog
    from tests.conftest import close_dialog

    exec_calls = []
    monkeypatch.setattr(MotorsDialog, "exec", lambda self: exec_calls.append(self) or 0)
    try:
        window.open_motors_grid()
        assert len(exec_calls) == 1
        assert isinstance(exec_calls[0], MotorsDialog)
        assert exec_calls[0].parent() is window
    finally:
        for dlg in exec_calls:
            close_dialog(dlg)

    window.src = None
    window.open_motors_grid()
    assert "Open an image first" in window.lbl_status.text()
    assert len(exec_calls) == 1


def _press_m():
    from PySide6.QtCore import QEvent
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QKeyEvent

    return QKeyEvent(QEvent.Type.KeyPress, Qt.Key_M,
                     Qt.KeyboardModifier.NoModifier)


def test_motors_grid_key_opens_grid(window, monkeypatch):
    opened = []
    monkeypatch.setattr(window, "open_motors_grid",
                        lambda: opened.append(True))
    window.keyPressEvent(_press_m())
    assert opened == [True]


def test_motors_key_ignored_while_typing(window, monkeypatch):
    from PySide6.QtWidgets import QApplication, QLineEdit

    opened = []
    monkeypatch.setattr(window, "open_motors_grid",
                        lambda: opened.append(True))
    window.show()
    edit = QLineEdit(window)
    edit.show()
    edit.setFocus()
    QApplication.processEvents()
    try:
        assert QApplication.focusWidget() is edit
        window.keyPressEvent(_press_m())
        assert opened == []
    finally:
        edit.deleteLater()


def test_motors_key_ignored_when_modal(window, monkeypatch, qt_app):
    from PySide6.QtWidgets import QDialog

    opened = []
    monkeypatch.setattr(window, "open_motors_grid",
                        lambda: opened.append(True))
    dlg = QDialog(window)
    dlg.setModal(True)
    dlg.show()
    qt_app.processEvents()
    try:
        window.keyPressEvent(_press_m())
        assert opened == []
    finally:
        dlg.close()
        dlg.deleteLater()


def test_alias_loader_maps_to_canonical(window):
    from app.ui.panels.document import set_method_combo

    window.cmb_method.setCurrentText("bayer4")
    assert set_method_combo(window, "shiaufan") == "stucki"
    assert window.cmb_method.currentText() == "stucki"
    assert "shiaufan is now stucki" in window.lbl_status.text()
    assert set_method_combo(window, "sierra") == "sierralite"
    assert window.cmb_method.currentText() == "sierralite"
    assert "sierra is now sierralite" in window.lbl_status.text()
    assert set_method_combo(window, "diag") == "pattern"
    assert window.cmb_method.currentText() == "pattern"
    assert "diag is now pattern" in window.lbl_status.text()
    assert set_method_combo(window, "floyd") == "floyd"
    assert window.cmb_method.currentText() == "floyd"


def test_alias_recipe_applies_canonical_with_note(window):
    from app.presets import Preset

    p = Preset.from_dict({"method": "sierra"})
    assert p.method == "sierralite"
    window._apply_preset_obj(p)
    assert window.cmb_method.currentText() == "sierralite"
    assert "sierra is now sierralite" in window.lbl_status.text()


def test_step_method_skips_hidden_aliases(window):
    window.cmb_method.setCurrentText("stevenson")
    nxt = window.step_method(1)
    assert nxt not in ("shiaufan", "sierra", "diag")
    assert window.cmb_method.currentText() == nxt
    seen = {window.step_method(1) for _ in range(40)}
    assert "shiaufan" not in seen and "sierra" not in seen and "diag" not in seen
    assert window.cmb_method.currentText() not in ("shiaufan", "sierra", "diag")


def test_surprise_never_picks_hidden_aliases(window):
    for seed in range(25):
        window.spn_chaos_seed.setValue(seed)
        window.randomize()
        assert window.cmb_method.currentText() not in ("shiaufan", "sierra", "diag")
