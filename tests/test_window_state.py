"""WindowState defaults pin (cleanup Task 11): dataclass is the single source.

`WindowState()` defaults must equal a fresh `MainWindow`'s session
fields for representative attrs; every `win.*` name keeps working
(API-stable: real attributes copied from the state).
"""

from __future__ import annotations


def test_state_defaults_match_window(qt_app, tmp_path):
    from pathlib import Path as _P

    from app.export_prefs import ExportPrefs, save_prefs
    from app.ui.main_window import MainWindow
    from app.ui.window_state import WindowState

    save_prefs(ExportPrefs(restore_session=False), _P(str(tmp_path)) / "prefs.json")
    win = MainWindow(out_dir=_P(str(tmp_path)) / "out",
                     db_path=_P(str(tmp_path)) / "h.db",
                     prefs_path=_P(str(tmp_path)) / "prefs.json")
    try:
        st = WindowState()
        for attr in (
            "src_name",
            "crop_fx",
            "_canvas_link",
            "_gif_frames",
            "_gif_mode",
            "_export_size",
            "border_color",
            "_palette_base",
            "viewport_mode",
            "_clip_end",
        ):
            assert getattr(st, attr) == getattr(win, attr), attr
    finally:
        win.store.close()
        win.close()


def test_mutable_defaults_not_shared():
    from app.ui.window_state import WindowState

    a, b = WindowState(), WindowState()
    a.fx_stack_data.append("x")
    a._palette_locks.append(True)
    a._envelopes["k"] = 1
    assert b.fx_stack_data == []
    assert b._palette_locks == []
    assert b._envelopes == {}
