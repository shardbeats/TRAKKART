"""UI presets: apply/save/roundtrip (fixtures in conftest)."""

import pytest

pytestmark = pytest.mark.slow


def test_preset_apply_updates_controls(window, isolated_presets):
    window.cmb_preset.setCurrentText("SLIME_FS")
    window.cmb_preset.setCurrentText("CRT_HARD")
    assert window.spn_pixel.value() == 4
    assert window.sld_thr.value() == 160
    assert window._palette_base == "BW"
    assert window.custom_colors == [(0, 0, 0), (255, 255, 255)]


def test_preset_invalid_name_ignored(window, isolated_presets):
    window._apply_preset("NOPE_XYZ")  # must not crash, keeps state


def test_save_preset(window, isolated_presets, monkeypatch):
    from PySide6.QtWidgets import QInputDialog

    monkeypatch.setattr(QInputDialog, "getText", lambda *a, **k: ("MyStyle", True))
    window.save_current_preset()
    assert (isolated_presets / "MyStyle.json").exists()
    assert "MyStyle" in [window.cmb_preset.itemText(i) for i in range(window.cmb_preset.count())]


def test_save_preset_cancel(window, isolated_presets, monkeypatch):
    from PySide6.QtWidgets import QInputDialog

    from app.presets import BUNDLED

    monkeypatch.setattr(QInputDialog, "getText", lambda *a, **k: ("", False))
    window.save_current_preset()  # cancel: creates nothing
    assert len(list(isolated_presets.glob("*.json"))) == len(BUNDLED)


def test_adjust_roundtrip_ui(window, isolated_presets, monkeypatch):
    from PySide6.QtWidgets import QInputDialog

    from app.presets import load_preset

    window.sld_bri.setValue(140)
    window.sld_sat.setValue(50)
    monkeypatch.setattr(QInputDialog, "getText", lambda *a, **k: ("WithAdjust", True))
    window.save_current_preset()
    back = load_preset("WithAdjust", isolated_presets)
    assert back.brightness == 1.4
    assert back.saturation == 0.5
    window.sld_bri.setValue(100)
    window._apply_preset("WithAdjust")
    assert window.sld_bri.value() == 140


def test_pack_share_roundtrip_ui(window, isolated_presets, tmp_path, monkeypatch):
    import json

    from PySide6.QtWidgets import QFileDialog

    import app.paths as _paths
    from app.presets import Preset, load_preset, save_preset

    pal = tmp_path / "pal"
    pal.mkdir()
    (pal / "Custom9.json").write_text(json.dumps(
        {"name": "Custom9", "colors": [[10, 20, 30], [200, 210, 220]]}),
        encoding="utf-8")
    save_preset(Preset(name="PackMe", method="bayer8", palette="BW"), isolated_presets)
    out_zip = tmp_path / "looks.zip"
    monkeypatch.setattr(QFileDialog, "getSaveFileName",
                        lambda *a, **k: (str(out_zip), ""))
    monkeypatch.setattr(QFileDialog, "getOpenFileName",
                        lambda *a, **k: (str(out_zip), ""))
    monkeypatch.setattr(_paths, "get_presets_dir", lambda: isolated_presets)
    monkeypatch.setattr(_paths, "get_palettes_dir", lambda: pal)
    window.share_pack_export()
    assert out_zip.is_file()

    dst_p, dst_a = tmp_path / "dp", tmp_path / "da"
    monkeypatch.setattr(_paths, "get_presets_dir", lambda: dst_p)
    monkeypatch.setattr(_paths, "get_palettes_dir", lambda: dst_a)
    window.share_pack_import()
    assert load_preset("PackMe", dst_p).method == "bayer8"
    assert (dst_a / "Custom9.json").is_file()


def test_serpentine_ui_roundtrip(window, isolated_presets, monkeypatch):
    from PySide6.QtWidgets import QInputDialog

    from app.presets import load_preset

    window.cmb_method.setCurrentText("floyd")
    assert window.chk_serpentine.isEnabled()
    window.chk_serpentine.setChecked(True)
    monkeypatch.setattr(QInputDialog, "getText", lambda *a, **k: ("Serp", True))
    window.save_current_preset()
    assert load_preset("Serp", isolated_presets).serpentine is True
    window.chk_serpentine.setChecked(False)
    window._apply_preset("Serp")
    assert window.chk_serpentine.isChecked()
    window.cmb_method.setCurrentText("bayer8")
    assert not window.chk_serpentine.isEnabled()


def test_none_method_disables_dither_widgets(window):
    # N4: with method="none" the dither-shaped controls go inert/disabled.
    window.cmb_method.setCurrentText("bayer8")
    for w in (window.cmb_pal_preset, window.spn_pal_depth,
              window.sld_thr, window.spn_pixel):
        assert w.isEnabled()
    window.cmb_method.setCurrentText("none")
    for w in (window.cmb_pal_preset, window.spn_pal_depth,
              window.sld_thr, window.spn_pixel):
        assert not w.isEnabled()
    window.cmb_method.setCurrentText("bayer8")
    for w in (window.cmb_pal_preset, window.spn_pal_depth,
              window.sld_thr, window.spn_pixel):
        assert w.isEnabled()


def test_randomize_never_picks_none(window):
    # N4: seed 37 would pick "none" from the full visible list; the random
    # pool excludes it so FX-only mode never appears by surprise.
    window.spn_chaos_seed.setValue(37)
    window.randomize()
    assert window.cmb_method.currentText() != "none"


def test_rosette_lpi_ui_roundtrip(window, isolated_presets, monkeypatch):
    from PySide6.QtWidgets import QInputDialog

    from app.presets import load_preset

    window.cmb_method.setCurrentText("cmyk")
    assert window.cmb_rosette.isEnabled() and window.spn_lpi.isEnabled()
    window.cmb_rosette.setCurrentText("alt")
    window.spn_lpi.setValue(100)
    monkeypatch.setattr(QInputDialog, "getText", lambda *a, **k: ("Print", True))
    window.save_current_preset()
    back = load_preset("Print", isolated_presets)
    assert (back.rosette, back.cmyk_lpi) == ("alt", 100)
    window.cmb_rosette.setCurrentText("standard")
    window.spn_lpi.setValue(0)
    window._apply_preset("Print")
    assert window.cmb_rosette.currentText() == "alt"
    assert window.spn_lpi.value() == 100
    window.cmb_method.setCurrentText("floyd")
    assert not window.cmb_rosette.isEnabled()
    assert not window.spn_lpi.isEnabled()
    window.cmb_method.setCurrentText("bayer8")
    window.spn_lpi.setValue(20)  # below rulings: snaps to 35 on read
    assert window.spn_lpi.value() == 20
    from app.ui import params_controller as _par

    assert _par._lpi_get(window) == 35


def test_linear_checkbox_gated(window, isolated_presets, monkeypatch):
    # P10: chk_linear gateado como serpentine (ED+ordered+hilbert/stencil/warp_lines); toggle
    # cambia el preset y refresca.
    from PySide6.QtWidgets import QInputDialog

    from app.presets import load_preset

    for method in ("floyd", "bayer8", "hilbert", "stencil", "warp_lines"):
        window.cmb_method.setCurrentText(method)
        assert window.chk_linear.isEnabled()
    for method in ("cmyk", "ascii", "edges", "riso"):
        window.cmb_method.setCurrentText(method)
        assert not window.chk_linear.isEnabled()
    window.cmb_method.setCurrentText("floyd")
    window.chk_linear.setChecked(True)
    monkeypatch.setattr(QInputDialog, "getText", lambda *a, **k: ("Lin", True))
    window.save_current_preset()
    assert load_preset("Lin", isolated_presets).linear_light is True
    window.chk_linear.setChecked(False)
    window._apply_preset("Lin")
    assert window.chk_linear.isChecked()
