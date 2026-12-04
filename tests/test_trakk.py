"""Project (.trakk) round-trip + recipe undo (pure, no UI)."""

from PIL import Image


def _img(w=32, h=24, color=(120, 40, 200)):
    return Image.new("RGB", (w, h), color)


def test_recipe_undo_push_undo_redo():
    from app.recipe_undo import RecipeUndo
    u = RecipeUndo(limit=3)
    assert u.push({"grain": 0.0}, "A") is True
    assert u.push({"grain": 0.0}, "A") is False  # duplicado: no-op
    assert u.push({"grain": 30.0}, "A") is True
    got = u.undo({"grain": 30.0}, "A")
    assert got == ({"grain": 30.0}, "A")
    assert u.can_redo()
    got2 = u.redo({"grain": 0.0}, "A")
    assert got2 == ({"grain": 30.0}, "A")
    assert not u.can_redo()


def test_recipe_undo_empty_and_branch():
    from app.recipe_undo import RecipeUndo
    u = RecipeUndo()
    assert u.undo() is None and u.redo() is None
    u.push({"a": 1})
    u.undo({"a": 2})
    assert u.can_redo()
    u.push({"a": 3})  # nueva rama: redo se limpia
    assert not u.can_redo()


def test_recipe_undo_independent_from_image_history():
    from app.ops import ImageHistory
    from app.recipe_undo import RecipeUndo
    ih, ru = ImageHistory(), RecipeUndo()
    ih.push(_img())
    ru.push({"grain": 5.0})
    assert ih.undo(_img()) is not None and ru.undo() == ({"grain": 5.0}, "")


def test_trakk_roundtrip(tmp_path):
    from app import trakk
    from app.presets import Preset
    src = _img()
    preset = Preset(name="t", method="floyd", grain=30.0)
    morph_img = _img(16, 16, (10, 200, 90))
    p = trakk.save_project(
        tmp_path / "job.trakk", src=src, preset_dict=preset.to_dict(),
        preset_name="t", src_name="job",
        envelopes={"grain": [[0.0, 1.0], [1.0, 0.5]]},
        morph=[{"img": morph_img, "name": "b.png", "fx": 50.0, "fy": 50.0,
                "zoom": 1.0, "repeat": 2}],
        clip_ref={"path": "C:/nope/clip.mp4", "start": 0, "end": -1})
    back = trakk.load_project(p)
    assert list(back["src"].get_flattened_data()) == list(src.get_flattened_data())
    assert Preset.from_dict(back["preset_dict"]).grain == 30.0
    assert back["preset_name"] == "t" and back["src_name"] == "job"
    assert back["envelopes"] == {"grain": [[0.0, 1.0], [1.0, 0.5]]}
    assert len(back["morph"]) == 1 and back["morph"][0]["repeat"] == 2
    assert list(back["morph"][0]["img"].get_flattened_data()) == list(morph_img.get_flattened_data())
    assert back["clip_ref"]["path"] == "C:/nope/clip.mp4"
    assert back["warnings"] == []


def test_trakk_missing_morph_warns_not_fails(tmp_path):
    import zipfile
    from app import trakk
    p = trakk.save_project(tmp_path / "m.trakk", src=_img(),
                           preset_dict={"method": "floyd"})
    # Romper el zip: quitar el morph del json es válido (lista vacía)...
    back = trakk.load_project(p)
    assert back["warnings"] == [] and back["preset_dict"]["method"] == "floyd"
    # ...y un morph declarado sin png avisa en vez de romper.
    import io
    import json
    doc = json.loads(zipfile.ZipFile(p).read("project.json").decode())
    doc["morph"] = [{"file": "morph_0.png", "name": "ghost",
                     "fx": 50.0, "fy": 50.0, "zoom": 1.0, "repeat": 1}]
    with zipfile.ZipFile(tmp_path / "g.trakk", "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("project.json", json.dumps(doc))
        buf = io.BytesIO()
        _img().save(buf, format="PNG")
        z.writestr("source.png", buf.getvalue())
    back2 = trakk.load_project(tmp_path / "g.trakk")
    assert back2["morph"] == [] and len(back2["warnings"]) == 1


def test_recipe_undo_ui_roundtrip(window):
    from app.presets import Preset

    window.refresh()
    before = window.current_params().to_dict()
    changed = dict(before)
    changed["grain"] = float(before.get("grain", 0.0)) + 30.0
    window._last_recipe_t -= 5.0  # fuera de la ventana: paso discreto
    window._apply_preset_obj(Preset.from_dict(changed))
    assert window._recipe_undo.can_undo()
    window.undo_recipe()
    assert window.current_params().to_dict() == before
    window.redo_recipe()
    assert window.current_params().to_dict()["grain"] == changed["grain"]


def test_trakk_corrupt_raises(tmp_path):
    import pytest
    from app import trakk
    bad = tmp_path / "bad.trakk"
    bad.write_bytes(b"not a zip")
    with pytest.raises(ValueError):
        trakk.load_project(bad)
    with pytest.raises(FileNotFoundError):
        trakk.load_project(tmp_path / "nope.trakk")


def test_autosave_roundtrip(window, tmp_path):
    from app import trakk
    from app.ui import project_flow as _pf
    assert _pf.autosave_now(window, data_dir=tmp_path) is True
    back = trakk.load_project(tmp_path / "recovery.trakk")
    assert list(back["src"].get_flattened_data()) == list(window.src.get_flattened_data())
    assert back["preset_dict"]["method"] == window.current_params().to_dict()["method"]


def test_autosave_no_image(window, tmp_path):
    from app.ui import project_flow as _pf
    src, window.src = window.src, None
    try:
        assert _pf.autosave_now(window, data_dir=tmp_path) is False
    finally:
        window.src = src
    assert not (tmp_path / "recovery.trakk").exists()


def test_clear_autosave(window, tmp_path):
    from app.ui import project_flow as _pf
    assert _pf.autosave_now(window, data_dir=tmp_path) is True
    _pf.clear_autosave(data_dir=tmp_path)
    assert not (tmp_path / "recovery.trakk").exists()
    _pf.clear_autosave(data_dir=tmp_path)  # idempotente


def _mock_question(monkeypatch, answer):
    from PySide6.QtWidgets import QMessageBox
    monkeypatch.setattr(
        QMessageBox, "question",
        lambda *a, **k: answer)


def test_recover_yes_restores(window, tmp_path, monkeypatch):
    from PySide6.QtWidgets import QMessageBox
    from app.presets import Preset
    from app.ui import project_flow as _pf
    window.refresh()
    saved = dict(window.current_params().to_dict())
    saved["grain"] = float(saved.get("grain", 0.0)) + 30.0
    window._last_recipe_t -= 5.0
    window._apply_preset_obj(Preset.from_dict(saved))
    assert _pf.autosave_now(window, data_dir=tmp_path) is True
    other = dict(saved)
    other["grain"] = 0.0
    window._last_recipe_t -= 5.0
    window._apply_preset_obj(Preset.from_dict(other))
    assert window.current_params().to_dict()["grain"] == 0.0
    _mock_question(monkeypatch, QMessageBox.StandardButton.Ok)
    assert _pf.maybe_recover_crash(window, data_dir=tmp_path) is True
    assert window.current_params().to_dict()["grain"] == saved["grain"]


def test_recover_no_clears(window, tmp_path, monkeypatch):
    from PySide6.QtWidgets import QMessageBox
    from app.ui import project_flow as _pf
    assert _pf.autosave_now(window, data_dir=tmp_path) is True
    _mock_question(monkeypatch, QMessageBox.StandardButton.Cancel)
    assert _pf.maybe_recover_crash(window, data_dir=tmp_path) is False
    assert not (tmp_path / "recovery.trakk").exists()


def test_no_recovery_no_dialog(window, tmp_path, monkeypatch):
    from app.ui import project_flow as _pf
    _mock_question(monkeypatch, None)  # si pregunta, rompe al comparar
    assert _pf.maybe_recover_crash(window, data_dir=tmp_path) is False
