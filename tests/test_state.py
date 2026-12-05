from pathlib import Path


from app.history import HistoryStore


from app.paths import get_data_dir, get_db_path, get_out_dir


import os


from PySide6.QtCore import Qt


from PySide6.QtGui import QKeyEvent


"""App-state pins (history, session, settings, shortcuts). (merged dic-2026, 0 tests removed)."""


# ---- from tests/test_history.py: History + portable paths tests. ----


def test_history_roundtrip(tmp_path: Path):
    s = HistoryStore(tmp_path / "h.db")
    rid = s.log_export("beat1", "SLIME_FS", {"method": "floyd"}, ["a.png", "b.png"])
    assert rid == 1
    rows = s.list_exports()
    assert len(rows) == 1
    assert rows[0]["base"] == "beat1"
    assert rows[0]["preset"] == "SLIME_FS"
    assert "floyd" in rows[0]["params_json"]
    s.close()


def test_history_limit(tmp_path: Path):
    s = HistoryStore(tmp_path / "h.db")
    for i in range(3):
        s.log_export(f"b{i}", "P", {}, [])
    assert len(s.list_exports(limit=2)) == 2
    s.close()


def test_paths_override_env(tmp_path: Path, monkeypatch):
    import os

    monkeypatch.setenv("TRAKKART_DATA_DIR", str(tmp_path / "custom"))
    assert get_data_dir() == tmp_path / "custom"
    assert get_db_path().name == "trakkart.db"
    assert get_out_dir().name == "out"
    assert os.path.isdir(tmp_path / "custom" / "out")


def test_batch_logs_history(tmp_path: Path):
    from PIL import Image

    from app.batch import batch_process
    from app.presets import Preset

    src = tmp_path / "in"
    dst = tmp_path / "out"
    src.mkdir()
    Image.new("RGB", (32, 32), (9, 9, 9)).save(src / "a.png")
    s = HistoryStore(tmp_path / "h.db")
    batch_process(src, dst, Preset(name="SLIME_FS", method="bayer4"), store=s)
    assert len(s.list_exports()) == 1
    s.close()


# ---- from tests/test_session.py: Session restore + settings backup tests. ----


os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


def _shot(tmp_path, name="cover.png"):
    from PIL import Image as _Image

    p = tmp_path / name
    _Image.new("RGB", (32, 32), (10, 200, 90)).save(p)
    return p


def test_remember_image_persists(window, tmp_path):
    from app.export_prefs import load_prefs
    from app.ui import session_flow as _sf

    p = _shot(tmp_path)
    _sf.remember_image(window, p)
    assert load_prefs(window._prefs_path).last_image == str(p)


def test_restore_reopens_image_and_preset(window, tmp_path):
    from app.export_prefs import load_prefs, save_prefs
    from app.ui import session_flow as _sf

    p = _shot(tmp_path)
    prefs = load_prefs(window._prefs_path)
    prefs.restore_session = True
    prefs.last_image = str(p)
    prefs.last_preset = window.cmb_preset.currentText()
    save_prefs(prefs, window._prefs_path)
    window.src = None
    assert _sf.restore(window) is True
    assert window.src is not None
    assert window.src_name == "cover"
    assert "Session restored" in window.lbl_status.text()


def test_restore_disabled_or_missing(window, tmp_path):
    from app.export_prefs import load_prefs, save_prefs
    from app.ui import session_flow as _sf

    prefs = load_prefs(window._prefs_path)
    prefs.restore_session = False
    prefs.last_image = str(tmp_path / "ghost.png")
    save_prefs(prefs, window._prefs_path)
    before = window.src
    assert _sf.restore(window) is False
    assert window.src is before
    prefs.restore_session = True  # missing file also refuses
    save_prefs(prefs, window._prefs_path)
    assert _sf.restore(window) is False


def test_save_on_close_stores_preset_and_clears_stale(window):
    from app.export_prefs import load_prefs
    from app.ui import session_flow as _sf

    _sf.save_on_close(window)
    assert load_prefs(window._prefs_path).last_preset == window.cmb_preset.currentText()
    window.src = None
    _sf.save_on_close(window)
    assert load_prefs(window._prefs_path).last_image == ""


def test_load_path_records_session(window, tmp_path):
    from app.export_prefs import load_prefs

    p = _shot(tmp_path, "shot.png")
    window._load_path(p)
    assert load_prefs(window._prefs_path).last_image == str(p)
    assert window.src_name == "shot"


def test_backup_roundtrip_and_invalid(tmp_path, qt_app, monkeypatch):
    from PySide6.QtWidgets import QFileDialog, QMessageBox

    from app.export_prefs import apply_dialog_values, load_backup_file, load_prefs, save_prefs
    from app.ui.settings_dialog import SettingsDialog

    monkeypatch.setattr(QMessageBox, "warning", lambda *a, **k: None)
    src = tmp_path / "prefs.json"
    save_prefs(load_prefs(src), src)  # defaults file
    dlg = SettingsDialog(load_prefs(src), data_dir="/tmp", recent_count=0, prefs_path=src)
    try:
        dlg.cmb_format.setCurrentText("webp")
        dlg.spn_jobs.setValue(6)
        dlg.chk_session.setChecked(False)
        # drive the real slots with stubbed file dialogs
        backup = tmp_path / "backup.json"
        monkeypatch.setattr(QFileDialog, "getSaveFileName",
                            staticmethod(lambda *a, **k: (str(backup), "")))
        monkeypatch.setattr(QFileDialog, "getOpenFileName",
                            staticmethod(lambda *a, **k: (str(backup), "")))
        dlg._on_export_backup()
        assert backup.is_file()
        back = load_backup_file(backup)
        assert (back.format, back.jobs, back.restore_session) == ("webp", 6, False)
        # corrupt the dialog, then import the backup back in
        dlg.cmb_format.setCurrentText("png")
        dlg._on_import_backup()
        assert dlg.cmb_format.currentText() == "webp"
        assert dlg.values()["restore_session"] is False
        # invalid file warns instead of resetting
        bad = tmp_path / "bad.json"
        bad.write_text("{no json", encoding="utf-8")
        monkeypatch.setattr(QFileDialog, "getOpenFileName",
                            staticmethod(lambda *a, **k: (str(bad), "")))
        import pytest

        with pytest.raises(Exception):
            load_backup_file(bad)
        dlg._on_import_backup()  # warning path, dialog keeps values
        assert dlg.cmb_format.currentText() == "webp"
    finally:
        from tests.conftest import close_dialog

        close_dialog(dlg)
    # pure helper: unknown keys ignored, clear_recents honored
    prefs = apply_dialog_values(load_prefs(src), {"jobs": 99, "nope": 1, "clear_recents": True})
    assert prefs.jobs == 99 and prefs.recent_files == []


# ---- from tests/test_settings.py: Settings: default output + export defaults + general behavior. ----


os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


def test_prefs_new_fields_roundtrip(tmp_path):
    from app.export_prefs import load_prefs, save_prefs

    p = tmp_path / "p.json"
    prefs = load_prefs(p)
    assert prefs.jobs == 1 and prefs.drop_batch is False and prefs.viewport == "live"
    prefs.jobs = 4
    prefs.drop_batch = True
    prefs.viewport = "still"
    prefs.out_dir = str(tmp_path / "out")
    save_prefs(prefs, p)
    back = load_prefs(p)
    assert (back.jobs, back.drop_batch, back.viewport) == (4, True, "still")
    assert back.out_dir.endswith("out")


def test_prefs_non_dict_json_falls_back(tmp_path):
    """Valid JSON that is not an object must not crash startup."""
    from app.export_prefs import ExportPrefs, load_prefs

    for payload in ("[]", "null", "\"text\"", "42"):
        p = tmp_path / "p.json"
        p.write_text(payload, encoding="utf-8")
        back = load_prefs(p)
        assert back.jobs == ExportPrefs().jobs
        assert back.base == ExportPrefs().base


def test_prefs_normalizes_bad_values(tmp_path):
    import json

    from app.export_prefs import load_prefs

    p = tmp_path / "p.json"
    p.write_text(json.dumps({"jobs": 99, "viewport": "nope", "format": "bmp"}), encoding="utf-8")
    back = load_prefs(p)
    assert back.jobs == 8
    assert back.viewport == "live"
    assert back.format == "png"


def test_prefs_normalizes_all_numeric_and_enums(tmp_path):
    import json

    from app.export_prefs import load_prefs

    p = tmp_path / "p.json"
    p.write_text(json.dumps({
        "gif_frames": "abc", "gif_fps": 999, "gif_size": -5,
        "quality": 0, "size": 10**9, "gif_mode": "nope",
        "base": "   ", "overwrite": "overwrite",
        "recent_files": [" a ", "", None, 42],
    }), encoding="utf-8")
    back = load_prefs(p)
    assert (back.gif_frames, back.gif_fps, back.gif_size) == (6, 60, 64)
    assert (back.quality, back.size) == (1, 8000)  # clamped, not defaulted
    assert back.gif_mode == "both"
    assert back.base == "trakkart_cover"
    assert back.overwrite == "rename"
    assert back.recent_files == [" a ", "None", "42"]


def test_resolve_out_dir_fallbacks(tmp_path):
    from app.export_prefs import is_writable_dir, resolve_out_dir

    assert is_writable_dir(tmp_path) is True
    assert is_writable_dir("") is False
    assert is_writable_dir(None) is False
    # missing nested path under a writable parent counts as creatable
    assert is_writable_dir(tmp_path / "new" / "sub") is True
    # unwritable preferred -> falls back to a real dir, never raises
    target = resolve_out_dir(tmp_path / "chosen", fallback=tmp_path / "fb")
    assert target == tmp_path / "chosen" and target.is_dir()
    target2 = resolve_out_dir(None, fallback=tmp_path / "fb2")
    assert target2.is_dir()


def test_dialog_fields_normalize_and_summary():
    from app.ui.dialog_fields import gif_summary, normalize_gif_spec

    assert normalize_gif_spec(300, "nope", 0, True) == {
        "frames": 256, "mode": "both", "fps": 2, "pingpong": True}
    assert normalize_gif_spec("abc", "hue", None, False)["frames"] == 6
    spec = normalize_gif_spec(6, "phase", 8, True)
    assert gif_summary(spec, "canvas px") == "6f · phase · 8fps · 0.8s · ping-pong · canvas px"
    assert gif_summary(spec) == "6f · phase · 8fps · 0.8s · ping-pong"


def test_dialog_fields_widgets(qt_app):
    from app.ui.dialog_fields import build_folder_row, build_format_quality, build_jobs_spin

    cmb, spn = build_format_quality("bmp", 999)
    assert cmb.currentText() == "png" and spn.value() == 100
    jobs = build_jobs_spin(99)
    assert jobs.value() == 8
    _row, edit, btn = build_folder_row("Input folder:", "", None)
    assert edit.isReadOnly() and btn.text() == "Browse..."
    _row2, edit2, _b2 = build_folder_row("Output folder:", "", None, editable=True)
    assert not edit2.isReadOnly()


def test_settings_dialog_values(qt_app):
    from app.export_prefs import ExportPrefs
    from app.ui.settings_dialog import SettingsDialog

    prefs = ExportPrefs(out_dir="", format="jpg", quality=80, size=2000,
                        image=True, thumb_1080p=False, vector=True,
                        jobs=3, drop_batch=True, viewport="full")
    dlg = SettingsDialog(prefs, data_dir="/tmp", recent_count=2)
    try:
        v = dlg.values()
        assert v["format"] == "jpg" and v["quality"] == 80 and v["size"] == 2000
        assert v["jobs"] == 3 and v["drop_batch"] is True and v["viewport"] == "full"
        assert v["thumb_1080p"] is False and v["vector"] is True
        assert v["clear_recents"] is False
        dlg.btn_clear_recent.click()
        assert dlg.values()["clear_recents"] is True
    finally:
        from tests.conftest import close_dialog

        close_dialog(dlg)


def test_open_settings_applies_and_saves(window, qt_app, tmp_path, monkeypatch):
    from app.export_prefs import load_prefs
    from app.ui import settings_dialog as _sd

    out = tmp_path / "custom_out"
    captured = {}

    class FakeDlg:
        DialogCode = type("C", (), {"Accepted": 1, "Rejected": 0})

        def __init__(self, *a, **k):
            pass

        def exec(self):
            return 1

        def deleteLater(self):
            pass

        def values(self):
            return {"out_dir": str(out), "format": "webp", "quality": 77,
                    "size": 1500, "image": True, "thumb_1080p": True,
                    "vector": False, "anim": False, "metadata": True,
                    "jobs": 5, "drop_batch": True, "viewport": "still",
                    "clear_recents": True}

    monkeypatch.setattr(_sd, "SettingsDialog", FakeDlg)
    # recent to clear
    from app.recent import remember_recent

    remember_recent(tmp_path / "f.png", window._prefs_path)
    window.open_settings()
    assert window.out_dir == out and out.is_dir()
    assert window.spn_jobs.value() == 5
    assert window.chk_batch_drop.isChecked() is True
    assert window.viewport_mode == "still"
    back = load_prefs(window._prefs_path)
    assert (back.format, back.quality, back.size) == ("webp", 77, 1500)
    assert (back.jobs, back.drop_batch, back.viewport) == (5, True, "still")
    assert back.recent_files == []
    assert "Settings saved" in window.lbl_status.text()
    captured["ok"] = True


def test_open_settings_cancel_keeps_state(window, qt_app, monkeypatch):
    from app.ui import settings_dialog as _sd

    before_out = str(window.out_dir)
    before_jobs = window.spn_jobs.value()

    class CancelDlg:
        DialogCode = type("C", (), {"Accepted": 1, "Rejected": 0})

        def __init__(self, *a, **k):
            pass

        def exec(self):
            return 0

        def deleteLater(self):
            pass

    monkeypatch.setattr(_sd, "SettingsDialog", CancelDlg)
    window.open_settings()
    assert str(window.out_dir) == before_out
    assert window.spn_jobs.value() == before_jobs
    assert "cancelled" in window.lbl_status.text().lower()


# ---- from tests/test_shortcuts.py: User-customizable shortcuts: registry, persistence, matching, apply. ----


def _press(key, modifiers=Qt.KeyboardModifier.NoModifier, auto=False):
    from PySide6.QtCore import QEvent

    return QKeyEvent(QEvent.Type.KeyPress, key, modifiers, "", auto)


def test_registry_unique_and_parsable(qt_app):
    from app import shortcuts as S

    ids = S.action_ids()
    assert len(ids) == len(set(ids)) > 10
    from PySide6.QtGui import QKeySequence

    for aid in ids:
        default = S.default_keys(aid)
        if default:
            seq = QKeySequence(default)
            assert not seq.isEmpty() and seq.count() == 1, aid


def test_labels_cover_actions(qt_app):
    from app import shortcuts as S

    for aid in S.action_ids():
        assert S.action_label(aid) and S.action_label(aid) != aid


def test_roundtrip_and_validation(tmp_path):
    from app import shortcuts as S

    assert S.load_custom(tmp_path) == {}
    assert S.save_custom({"file_open": "Ctrl+Shift+O",
                          "nope": "Ctrl+X",
                          "edit_undo": "not a shortcut!!!"}, tmp_path)
    back = S.load_custom(tmp_path)
    assert back == {"file_open": "Ctrl+Shift+O"}
    # Invalid files and payloads fall back to {}.
    (tmp_path / "shortcuts.json").write_text("{oops", encoding="utf-8")
    assert S.load_custom(tmp_path) == {}
    (tmp_path / "shortcuts.json").write_text("[1,2]", encoding="utf-8")
    assert S.load_custom(tmp_path) == {}
    # Explicit unbind ("") beats the default.
    S.save_custom({"file_open": ""}, tmp_path)
    assert S.load_custom(tmp_path) == {"file_open": ""}
    assert S.effective_keys("file_open", {"file_open": ""}) == ""
    S.reset_custom(tmp_path)
    assert S.load_custom(tmp_path) == {}


def test_conflicts():
    from app import shortcuts as S

    assert S.find_conflicts({}) == {}
    dupes = S.find_conflicts({"file_open": "Ctrl+S", "file_quick_export": "Ctrl+S"})
    assert set(dupes) == {"Ctrl+S"}
    assert sorted(dupes["Ctrl+S"]) == ["file_open", "file_quick_export"]


def test_event_matches():
    from app import shortcuts as S

    assert S.event_matches(_press(Qt.Key_Space), "Space")
    assert not S.event_matches(_press(Qt.Key_Space), "Ctrl+Space")
    assert S.event_matches(_press(Qt.Key_O, Qt.ControlModifier), "Ctrl+O")
    assert not S.event_matches(_press(Qt.Key_O), "Ctrl+O")
    assert not S.event_matches(_press(Qt.Key_O, Qt.ControlModifier), "Ctrl+P")
    assert not S.event_matches(_press(Qt.Key_O, Qt.ControlModifier, auto=True), "Ctrl+O")
    assert not S.event_matches(_press(Qt.Key_O), "")
    assert not S.event_matches(_press(Qt.Key_O), "nope")
    assert S.event_matches(_press(Qt.Key_Left, Qt.AltModifier), "Alt+Left")


def test_event_to_text_roundtrip():
    from app import shortcuts as S

    assert S.event_to_text(_press(Qt.Key_E, Qt.ControlModifier)) == "Ctrl+E"
    assert S.event_to_text(_press(Qt.Key_Space)) == "Space"
    assert S.event_to_text(_press(Qt.Key_E, Qt.ControlModifier, auto=True)) == ""


def test_apply_shortcuts_stub(qt_app):
    from types import SimpleNamespace

    from app import shortcuts as S

    seen = {}

    class Fake:
        def setShortcut(self, keys):
            seen["keys"] = keys

    win = SimpleNamespace(_shortcut_actions={"file_open": [Fake()]},
                          _shortcuts_custom={"file_open": "Ctrl+Shift+O"})
    S.apply_shortcuts(win)
    assert seen["keys"] == "Ctrl+Shift+O"
    S.apply_shortcuts(win, {"file_open": "Ctrl+Alt+O"})
    assert seen["keys"] == "Ctrl+Alt+O"
    assert win._shortcuts_custom == {"file_open": "Ctrl+Alt+O"}
    S.apply_shortcuts(win, {"file_open": ""})
    assert seen["keys"] == ""


def test_shortcut_editor_assign_and_reset(window, qt_app):
    from app import shortcuts as S
    from app.ui import shortcuts_dialog as D

    dlg = D.build_shortcuts_dialog(window)
    assert dlg is not None
    ok, msg = D.assign_binding(window, "file_open", "Ctrl+Shift+O")
    assert ok, msg
    assert S.effective_for(window, "file_open") == "Ctrl+Shift+O"
    ok, msg = D.assign_binding(window, "edit_undo", "Ctrl+Shift+O")
    assert not ok and "already used" in msg
    assert S.effective_for(window, "edit_undo") == "Ctrl+Z"
    ok, msg = D.assign_binding(window, "file_open", "not a shortcut!!!")
    assert not ok
    ok, msg = D.assign_binding(window, "file_open", "")
    assert ok and S.effective_for(window, "file_open") == ""
    S.reset_custom()
    window._shortcuts_custom = {}
    S.apply_shortcuts(window)
    assert S.effective_for(window, "file_open") == "Ctrl+O"
    dlg.deleteLater()


def test_compare_key_follows_registry(window):
    from PIL import Image

    from app import shortcuts as S

    window.src = Image.new("RGB", (16, 16))
    ev = _press(Qt.Key_Space)
    window.keyPressEvent(ev)
    assert window._comparing is True
    window.keyReleaseEvent(_press(Qt.Key_Space))
    assert window._comparing is False
    # Rebind compare to H: space stops working, H works.
    window._shortcuts_custom = {"view_compare_hold": "H"}
    S.apply_shortcuts(window)
    window.keyPressEvent(_press(Qt.Key_Space))
    assert window._comparing is False
    window.keyPressEvent(_press(Qt.Key_H))
    assert window._comparing is True
    window.keyReleaseEvent(_press(Qt.Key_H))
    assert window._comparing is False
    window._shortcuts_custom = {}
    S.apply_shortcuts(window)


def test_motors_grid_shortcut_default(window):
    from app import shortcuts as S

    assert S.effective_for(window, "view_motors_grid") == "M"
    assert "view_motors_grid" not in S.find_conflicts()
