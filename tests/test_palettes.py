import time


import pytest


from pathlib import Path


"""Palette pins (gen, library). (merged dic-2026, 0 tests removed)."""


# ---- from tests/test_palette_gen.py: Palette generator: determinism, validity and perceptual quality. ----


pytestmark = pytest.mark.slow


def test_seed_deterministic():
    from app.palette_gen import generate_palette

    for style in ("ramp", "harmony"):
        assert generate_palette(6, style, seed=7) == generate_palette(6, style, seed=7)
        assert generate_palette(6, style, seed=7) != generate_palette(6, style, seed=8)


def test_valid_and_clamped():
    from app.palette_gen import MAX_COLORS, MIN_COLORS, generate_palette

    assert len(generate_palette(1, seed=1)) == MIN_COLORS
    assert len(generate_palette(99, seed=1)) == MAX_COLORS
    for style in ("ramp", "harmony", "weird"):
        pal = generate_palette(8, style, seed=3)
        assert len(pal) == 8
        assert len(set(pal)) == 8  # no duplicates
        for c in pal:
            assert len(c) == 3 and all(isinstance(v, int) and 0 <= v <= 255 for v in c)


def test_ramp_spread_and_order():
    import numpy as np

    from app.palette_gen import _luminance_spread, generate_palette, rgb_to_oklch

    pal = generate_palette(6, "ramp", seed=11)
    assert _luminance_spread(np.array(pal)) > 0.35  # dithering needs range
    lum = rgb_to_oklch(np.array(pal))[:, 0]
    assert bool((np.diff(lum) >= -0.02).all())


def test_harmony_separation_and_hues():
    import numpy as np

    from app.palette_gen import MIN_DIST, _min_pairwise_dist, generate_palette, rgb_to_oklch

    pal = generate_palette(6, "harmony", seed=5)
    assert _min_pairwise_dist(np.array(pal)) >= MIN_DIST
    hues = rgb_to_oklch(np.array(pal))[:, 2]
    assert float(hues.std()) > 10.0


def test_oklch_roundtrip_stable():
    import numpy as np

    from app.palette_gen import oklch_to_rgb, rgb_to_oklch

    rgb = np.array([(200, 50, 90), (10, 18, 12), (245, 230, 190)])
    back = oklch_to_rgb(rgb_to_oklch(rgb))
    assert np.abs(back.astype(int) - rgb.astype(int)).max() <= 2


def test_generation_is_fast():
    t = time.time()
    from app.palette_gen import generate_palette

    for style in ("ramp", "harmony"):
        generate_palette(16, style, seed=9)
    assert time.time() - t < 2.0


def test_gen_button_fills_and_marks_dirty(window, qt_app):
    assert window.cmb_palgen.currentText() == "Ramp"
    window._set_custom_colors([(1, 2, 3), (4, 5, 6)], dirty=False)
    window.cmb_palgen.setCurrentText("Harmony")
    window.gen_palette()
    assert len(window.custom_colors) == 2
    assert len(set(window.custom_colors)) == 2
    assert window.cmb_pal_preset.currentText() == "(Custom)"
    assert window.lbl_custom.text() == "2/16"
    # an empty strip still yields 4
    window._set_custom_colors([], dirty=False)
    window.gen_palette()
    assert len(window.custom_colors) == 4


# ---- from tests/test_palette_library.py: Palette library: JSON bundle, dirty tracking, BW fast path (fixtures in co...


def test_bundled_palettes_created_once(tmp_path: Path):
    from app.palette_library import ensure_bundled_palettes, list_palettes

    created = ensure_bundled_palettes(tmp_path)
    assert set(created) == {"BW", "SLIME", "VAPOR", "EMBER"}
    assert list_palettes(tmp_path) == ["BW", "EMBER", "SLIME", "VAPOR"]
    assert ensure_bundled_palettes(tmp_path) == []


def test_user_palette_overrides_builtin(tmp_path: Path):
    from app.palette_library import palette_colors, save_palette

    save_palette("SLIME", [(1, 2, 3), (4, 5, 6)], tmp_path)
    assert palette_colors("SLIME", tmp_path) == [(1, 2, 3), (4, 5, 6)]
    assert palette_colors("VAPOR", tmp_path)[0] == (12, 10, 28)


def test_save_palette_validates(tmp_path: Path):
    import pytest as _pt

    from app.palette_library import save_palette

    with _pt.raises(ValueError):
        save_palette("one", [(1, 2, 3)], tmp_path)
    with _pt.raises(ValueError):
        save_palette("   ", [(1, 2, 3), (4, 5, 6)], tmp_path)
    with _pt.raises(ValueError):
        save_palette("bad", [["x"]], tmp_path)


def test_is_bw_equivalence():
    from app.palette_library import is_bw

    assert is_bw([(0, 0, 0), (255, 255, 255)]) is True
    assert is_bw([(255, 255, 255), (0, 0, 0)]) is True  # order does not matter
    assert is_bw([(0, 0, 0), (255, 255, 254)]) is False
    assert is_bw([]) is False
    assert is_bw(None) is False


def test_resolve_palette_bw_fast_path():
    from app.pipeline import resolve_palette

    pal, label = resolve_palette("SLIME", [(0, 0, 0), (255, 255, 255)])
    assert pal is None and label == "BW"
    pal, label = resolve_palette("SLIME", [(1, 2, 3), (4, 5, 6)])
    assert pal == [(1, 2, 3), (4, 5, 6)] and label == "custom"


def test_combo_loads_editable_copy(window, qt_app, monkeypatch, tmp_path: Path):
    import app.palette_library as PL

    monkeypatch.setattr(PL, "PALETTES_DIR", tmp_path / "pal")
    PL.ensure_bundled_palettes(tmp_path / "pal")
    window.refresh_palette_list()
    assert "SLIME" in [window.cmb_pal_preset.itemText(i) for i in range(window.cmb_pal_preset.count())]
    window._on_palette_preset_changed("VAPOR")
    assert window.custom_colors[0] == (12, 10, 28)
    assert window._palette_dirty is False
    assert "Custom" not in window.cmb_pal_preset.currentText()
    # touching a swatch marks it dirty
    window._set_custom_colors([*window.custom_colors[:3], (1, 1, 1)])
    assert window._palette_dirty is True
    assert window.cmb_pal_preset.currentText() == "(Custom)"


def test_save_palette_flow(window, qt_app, monkeypatch, tmp_path: Path):
    from PySide6.QtWidgets import QInputDialog

    import app.palette_library as PL

    monkeypatch.setattr(PL, "PALETTES_DIR", tmp_path / "pal2")
    window._set_custom_colors([(10, 20, 30), (40, 50, 60)], dirty=False)
    monkeypatch.setattr(QInputDialog, "getText", lambda *a, **k: ("Mine", True))
    window.save_palette_preset()
    assert (tmp_path / "pal2" / "Mine.json").exists()
    assert window.cmb_pal_preset.currentText() == "Mine"
    assert window._palette_dirty is False
    # non-builtin base: current_params uses SLIME but keeps the custom one
    assert window._palette_base == "Mine"
    assert window.current_params().palette == "SLIME"
    assert window.current_params().custom_palette == [[10, 20, 30], [40, 50, 60]]


def test_bw_loads_two_cells(window, qt_app, monkeypatch, tmp_path: Path):
    import app.palette_library as PL

    monkeypatch.setattr(PL, "PALETTES_DIR", tmp_path / "pal3")
    window._on_palette_preset_changed("BW")
    assert window.custom_colors == [(0, 0, 0), (255, 255, 255)]
