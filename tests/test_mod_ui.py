from __future__ import annotations


def test_curve_editor_roundtrip_and_clamp(qt_app):
    from app.ui.curve_editor import CurveEditor

    ed = CurveEditor()
    ed.set_points([[0.0, 0.0], [0.5, 1.0], [1.0, 0.0]])
    assert ed.points() == [[0.0, 0.0], [0.5, 1.0], [1.0, 0.0]]
    ed.set_points([[0.0, 0.0], [1.0, 2.0]])
    assert ed.points()[-1] == [1.0, 1.0]


def test_mod_panel_adds_route_and_reads_canonical(window):
    from app.ui import mod_controller as mc

    mc.clear_mod(window)
    assert mc.read_mod(window) == {}
    window.btn_mod_add.click()
    assert len(window._mod_routes) == 1
    row = window._mod_routes[0]
    row["source"].setCurrentText("macro")
    row["target"].setCurrentText("grain")
    row["depth"].setValue(25.0)
    row["curve"].setCurrentText("linear")
    mod = mc.read_mod(window)
    assert mod["routes"] == [{"source": "macro", "target": "grain",
                              "depth": 25.0, "curve": "linear"}]
    assert window.sld_grain.property("modulated") is True


def test_apply_and_clear_mod(window):
    from app.ui import mod_controller as mc

    mc.apply_mod(window, {"routes": [{"source": "lfo1",
                                      "target": "grain", "depth": 40}]})
    assert len(window._mod_routes) == 1
    assert window._mod["routes"][0]["depth"] == 40.0
    mc.clear_mod(window)
    assert window._mod == {}
    assert window._mod_routes == []


def test_mark_modulated_restores_tooltip(window):
    from app.ui import mod_controller as mc

    mc.clear_mod(window)
    before = window.sld_grain.toolTip()
    mc.apply_mod(window, {"routes": [{"source": "lfo1",
                                      "target": "grain", "depth": 40}]})
    assert "lfo1" in window.sld_grain.toolTip()
    assert window.sld_grain.toolTip() != before
    mc.clear_mod(window)
    assert window.sld_grain.toolTip() == before


def test_scrub_sets_session_time(window):
    from app.ui import mod_controller as mc

    mc.set_mod_scrub(window, 0.5)
    assert window._mod_scrub == 0.5
    assert "0.50" in window.lbl_mod_t.text()


def test_every_target_has_a_widget(window):
    from app.modulation import MOD_TARGETS
    from app.ui import mod_controller as mc

    assert set(MOD_TARGETS) == set(mc.MOD_TARGET_WIDGETS)
    for attr in mc.MOD_TARGET_WIDGETS.values():
        assert getattr(window, attr, None) is not None


def test_current_params_carry_mod(window):
    from app.ui import mod_controller as mc

    mc.apply_mod(window, {"routes": [{"source": "lfo1",
                                      "target": "grain", "depth": 30}]})
    p = window.current_params()
    assert p.mod == window._mod
    assert p.meta()["mod"] != "off"


def test_recipe_key_changes_with_mod(window):
    from app.ui import mod_controller as mc
    from app.ui.clip_recipe import _recipe_key

    before = _recipe_key(window)
    mc.apply_mod(window, {"routes": [{"source": "lfo1",
                                      "target": "grain", "depth": 30}]})
    assert _recipe_key(window) != before


def test_apply_preset_obj_replaces_mod(window):
    from app.presets import Preset

    p = Preset(mod={"routes": [{"source": "macro",
                                "target": "grain", "depth": 50}]})
    window._apply_preset_obj(p)
    assert window._mod == p.mod
    assert window.sld_grain.property("modulated") is True


def test_scrub_reaches_render_kwargs(window):
    from app.ui import mod_controller as mc

    mc.apply_mod(window, {
        "sources": {"env1": {"kind": "env", "loop": False,
                             "bipolar": False,
                             "points": [[0, 0], [1, 1]]}},
        "routes": [{"source": "env1", "target": "brightness",
                    "depth": 50}]})
    mc.set_mod_scrub(window, 0.0)
    a = window._render_kwargs()["adjust"].brightness
    mc.set_mod_scrub(window, 1.0)
    assert window._render_kwargs()["adjust"].brightness != a
