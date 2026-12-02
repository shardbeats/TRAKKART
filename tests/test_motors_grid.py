"""Motors grid: 38 thumbnails dialog, fill_all, click-applies (offscreen)."""

import pytest

from app.dither import METHODS

pytestmark = pytest.mark.slow


def test_motors_grid_builds_38_cells(window):
    from app.ui.motors_dialog import MotorsDialog
    from tests.conftest import close_dialog

    dlg = MotorsDialog(window)
    try:
        assert len(dlg._cells) == 38
        assert set(dlg._cells.keys()) == set(METHODS)
        assert list(dlg._pending) == list(METHODS)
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
