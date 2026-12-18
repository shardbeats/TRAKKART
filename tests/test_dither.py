import pytest


from PIL import Image


from app.dither import apply_method, floyd_steinberg, ordered_bayer


from app.ordered_maps import BAYER_4X4, _tile_matrix


from app.palettes import get_palette


from app.dither import VISIBLE_METHODS


"""Dither engines + motors grid. (merged dic-2026, 0 tests removed)."""


def _img() -> Image.Image:
    # 64x64 gradient for fast tests
    im = Image.new("RGB", (64, 64))
    px = im.load()
    for y in range(64):
        for x in range(64):
            v = int(x / 63 * 255)
            px[x, y] = (v, v // 2, 255 - v)
    return im


def test_bayer_bw_only_two_colors():
    out = ordered_bayer(_img(), palette=None, matrix="4x4", threshold=128.0)
    colors = set(out.convert("L").get_flattened_data())
    assert colors <= {0, 255}
    assert out.size == (64, 64)


def test_bayer_palette_uses_only_palette_colors():
    pal = get_palette("SLIME")
    assert pal is not None
    out = ordered_bayer(_img(), palette=pal, matrix="4x4")
    assert set(out.get_flattened_data()) <= set(pal)


def test_floyd_bw_only_two_colors():
    out = floyd_steinberg(_img(), palette=None, threshold=128.0)
    assert set(out.convert("L").get_flattened_data()) <= {0, 255}


def test_apply_method_dispatch():
    from app.dither import METHODS

    assert len(METHODS) == 42  # 41 engines + "none" passthrough (N1, FX-only mode)
    for m in METHODS:
        out = apply_method(_img(), method=m, palette=None)
        assert out.size == (64, 64)


def test_none_method_is_adjusted_passthrough():
    # N1: "none" skips palette/pixelation entirely (FX-only mode); only the
    # adjust layer applies, everything dither-shaped stays inert.
    from app.adjust import Adjust, apply_adjust
    from app.dither import apply_method
    from app.palettes import get_palette

    img = _img()
    adjust = Adjust(brightness=1.2)
    expected = apply_adjust(img.convert("RGB"), adjust)
    out = apply_method(img, method="none", palette=get_palette("SLIME"),
                       pixel_size=8, adjust=adjust)
    assert out.size == img.size
    assert list(out.get_flattened_data()) == list(expected.get_flattened_data())
    # Palette/pixel_size/threshold inert: same bytes with other values.
    other = apply_method(img, method="none", palette=None, pixel_size=1,
                         threshold=12.0, adjust=adjust)
    assert list(other.get_flattened_data()) == list(out.get_flattened_data())


def test_engine_roster_frozen_r14():
    # R14 decision: the roster is frozen at 36 (new diffusions add <5%
    # visible for covers, each engine is eternal test/preset surface).
    # Reopened narrowly in v1.9 (owner nov-2026, research-backed):
    # +ostromoukhov (variable-coefficient ED) +dizzy (blue-noise-like ED)
    # + serpentine scan toggle. Roster now at 41 (pin above).
    from app.dither import METHODS

    assert sorted(METHODS) == [
        "ascii", "atkinson", "bayer16", "bayer2", "bayer32", "bayer4",
        "bayer8", "blocks", "bluenoise", "burkes", "checker", "cluster",
        "cmyk", "columns", "cross", "diag", "dizzy", "edges", "filterlite",
        "floyd", "grid", "halftone", "hilbert", "ign", "jjn", "lines",
        "motif", "none", "ostromoukhov", "pattern", "riso", "scan_bayer", "shiaufan", "sierra", "sierra3",
        "sierralite", "stencil", "stevenson", "stucki", "warp_lines", "wave_map", "white_noise",
    ]


def test_v19_engines_deterministic():
    from app.dither import apply_method
    from app.palettes import get_palette

    pal = get_palette("VAPOR")
    for method in ("ostromoukhov", "dizzy"):
        for palette in (None, pal):
            a = apply_method(_img(), method=method, palette=palette)
            b = apply_method(_img(), method=method, palette=palette)
            assert list(a.get_flattened_data()) == list(b.get_flattened_data())
        bw = apply_method(_img(), method=method, palette=None)
        assert set(bw.convert("L").get_flattened_data()) <= {0, 255}
        col = apply_method(_img(), method=method, palette=pal)
        assert set(col.get_flattened_data()) <= set(pal)


def test_v19_engines_distinct():
    from app.dither import apply_method

    floyd = apply_method(_img(), method="floyd", palette=None)
    dizzy = apply_method(_img(), method="dizzy", palette=None)
    assert list(dizzy.get_flattened_data()) != list(floyd.get_flattened_data())
    sierra3 = apply_method(_img(), method="sierra3", palette=None)
    ostro = apply_method(_img(), method="ostromoukhov", palette=None)
    assert list(ostro.get_flattened_data()) != list(sierra3.get_flattened_data())


def test_serpentine_deterministic_and_distinct():
    from app.dither import apply_method

    for method in ("floyd", "ostromoukhov", "dizzy"):
        a = apply_method(_img(), method=method, palette=None, serpentine=True)
        b = apply_method(_img(), method=method, palette=None, serpentine=True)
        assert list(a.get_flattened_data()) == list(b.get_flattened_data())
        plain = apply_method(_img(), method=method, palette=None)
        assert list(a.get_flattened_data()) != list(plain.get_flattened_data())
        assert set(a.convert("L").get_flattened_data()) <= {0, 255}


def test_serpentine_ignored_off_ed():
    from app.dither import apply_method

    a = apply_method(_img(), method="bayer8", palette=None, serpentine=True)
    b = apply_method(_img(), method="bayer8", palette=None)
    assert list(a.get_flattened_data()) == list(b.get_flattened_data())


needs_numba = pytest.mark.skipif(
    not __import__("app.accelerate", fromlist=["has_numba"]).has_numba(),
    reason="numba not installed",
)


@needs_numba
def test_v19_numpy_numba_parity():
    import numpy as np

    from app.kernels import run_kernel

    for method in ("ostromoukhov", "dizzy"):
        for palette in (None, [(0, 0, 0), (255, 255, 255)]):
            a = np.array(run_kernel(_img(), method, palette, 128.0, backend="numpy"))
            b = np.array(run_kernel(_img(), method, palette, 128.0, backend="numba"))
            assert np.array_equal(a, b), method
    for serp in (False, True):
        a = np.array(run_kernel(_img(), "floyd", None, 128.0,
                                backend="numpy", serpentine=serp))
        b = np.array(run_kernel(_img(), "floyd", None, 128.0,
                                backend="numba", serpentine=serp))
        assert np.array_equal(a, b)


def test_serpentine_preset_plumbing():
    from app.pipeline import RenderSpec
    from app.presets import Preset

    p = Preset(name="t", method="floyd", serpentine=True)
    p.validate()
    assert Preset.from_dict(p.to_dict()).serpentine is True
    spec = RenderSpec.from_preset(p)
    assert spec.serpentine is True
    assert spec.meta()["serpentine"] is True
    from app.pipeline import render_preset

    assert p.to_dict()["serpentine"] is True
    out = render_preset(_img(), p)
    assert out.size[0] > 0


def test_ign_deterministic_and_phased():
    from app.dither import ordered

    a = ordered(_img(), palette=None, map_name="ign")
    b = ordered(_img(), palette=None, map_name="ign")
    assert list(a.get_flattened_data()) == list(b.get_flattened_data())
    c = ordered(_img(), palette=None, map_name="ign", phase=7)
    assert list(a.get_flattened_data()) != list(c.get_flattened_data())
    assert set(a.convert("L").get_flattened_data()) <= {0, 255}


def test_checker_exact_pattern():
    from app.dither import ordered

    solid = Image.new("RGB", (4, 4), (200, 200, 200))
    out = ordered(solid, palette=None, map_name="checker", threshold=128)
    px = list(out.convert("L").get_flattened_data())
    # Repeated 2x2 board: opposite corners match, adjacent ones differ.
    assert px[0] == px[1 + 4] != px[1] == px[4]


def test_hilbert_dispatch_and_deterministic():
    from app.dither import apply_method, hilbert_diffusion

    a = apply_method(_img(), method="hilbert", palette=None)
    b = hilbert_diffusion(_img(), palette=None)
    assert list(a.get_flattened_data()) == list(b.get_flattened_data())
    assert set(a.convert("L").get_flattened_data()) <= {0, 255}
    pal = get_palette("SLIME")
    assert pal is not None
    c = apply_method(_img(), method="hilbert", palette=pal)
    assert set(c.get_flattened_data()) <= set(pal)


def test_aliases_resolve_to_canonical():
    from app.dither import canonical
    assert canonical("shiaufan") == "stucki"
    assert canonical("sierra") == "sierralite"
    assert canonical("floyd") == "floyd"


def test_alias_recipe_renders_canonical_bytes():
    from app.dither import apply_method

    pal = get_palette("SLIME")
    assert pal is not None
    for alias, canon in (("shiaufan", "stucki"), ("sierra", "sierralite"), ("diag", "pattern")):
        for palette in (None, pal):
            render_alias = apply_method(_img(), method=alias, palette=palette)
            render_canon = apply_method(_img(), method=canon, palette=palette)
            assert list(render_alias.tobytes()) == list(render_canon.tobytes())


def test_alias_preset_loads_canonical():
    from app.presets import Preset

    p = Preset.from_dict({"method": "shiaufan"})
    assert p.method == "stucki"
    p.validate()
    q = Preset.from_dict({"method": "sierra"})
    assert q.method == "sierralite"
    q.validate()
    r = Preset.from_dict({"method": "diag"})
    assert r.method == "pattern"
    r.validate()


def test_screen_angle_none_is_legacy():
    img = _img()
    assert apply_method(img, method="halftone", screen_angle=None).tobytes() == apply_method(img, method="halftone").tobytes()


def test_screen_angle_zero_is_native():
    img = _img()
    assert apply_method(img, method="halftone", screen_angle=0.0).tobytes() == apply_method(img, method="halftone").tobytes()


def test_diag_alias_is_pattern():
    img = _img()
    assert apply_method(img, method="diag").tobytes() == apply_method(img, method="pattern").tobytes()


def test_visible_methods_hides_aliases():
    from app.dither import METHOD_ALIASES, METHODS, VISIBLE_METHODS

    assert METHOD_ALIASES == {"shiaufan": "stucki", "sierra": "sierralite", "diag": "pattern"}
    assert len(METHODS) == 42
    assert len(VISIBLE_METHODS) == 39
    assert set(VISIBLE_METHODS) == set(METHODS) - set(METHOD_ALIASES)
    assert list(VISIBLE_METHODS) == [m for m in METHODS if m not in METHOD_ALIASES]


def _grain_img() -> Image.Image:
    # Gray gradient: luma spans 0..1 so shadow/light bands are both populated.
    im = Image.new("RGB", (64, 64))
    px = im.load()
    for y in range(64):
        for x in range(64):
            v = int(x / 63 * 255)
            px[x, y] = (v, v, v)
    return im


def _render_grain(g: float) -> Image.Image:
    from app.dither import apply_method

    return apply_method(_grain_img(), method="bayer4", palette=None,
                        grain=30.0, grain_seed=7, grain_shadows=g)


def _band_energy(out: Image.Image) -> tuple:
    import numpy as np

    base = _render_grain(0.0)
    d = (np.asarray(out.convert("L"), dtype=np.float32)
         - np.asarray(base.convert("L"), dtype=np.float32))
    lum = np.asarray(_grain_img().convert("L"), dtype=np.float32) / 255.0
    shadow = d[lum < 0.25]
    light = d[lum > 0.75]
    return float((shadow ** 2).mean()), float((light ** 2).mean())


def test_grain_shadows_zero_is_legacy():
    from app.dither import apply_method

    assert (_render_grain(0.0).tobytes()
            == apply_method(_grain_img(), method="bayer4", palette=None).tobytes())


def test_grain_shadows_moves_energy():
    e_shadow_pos, e_light_pos = _band_energy(_render_grain(1.0))
    e_shadow_neg, e_light_neg = _band_energy(_render_grain(-1.0))
    assert e_shadow_pos > e_light_pos and e_light_neg > e_light_pos


def _render_pipe(g: float, img: Image.Image, grain: float = 30.0) -> Image.Image:
    from app.pipeline import RenderSpec, render_spec

    return render_spec(img, RenderSpec(method="bayer4", grain_seed=7,
                                       grain=grain, grain_shadows=g))


def _pipe_bands(out: Image.Image, img: Image.Image,
                ref: Image.Image) -> tuple:
    import numpy as np

    d = (np.asarray(out.convert("L"), dtype=np.float32)
         - np.asarray(ref.convert("L"), dtype=np.float32))
    lum = np.asarray(img.convert("L"), dtype=np.float32) / 255.0
    return (float((d[lum < 0.25] ** 2).mean()),
            float((d[lum > 0.75] ** 2).mean()))


def test_grain_shadows_flat_tone_mutes_at_extreme():
    # w = max(0, 1+g(1-2L)) floors at 0: white with g=+1 (L=1 -> w=0) and
    # black with g=-1 (L=0 -> w=0) add no pre noise; post grain is skipped
    # while tone is active. So the toned render == the clean render.
    # NOTE: the brief's literal g=1-vs-g=0 flat-mid-gray identity is
    # unsatisfiable (no uint8 gray has L exactly 0.5, and g=0 adds no pre
    # noise by the legacy-bytes rule while g=1 must). This is the exact,
    # satisfiable form of "w=1 at L=0.5" thinking: full mute at the
    # extremes. Fails under double-grain (post noise would remain).
    white = Image.new("RGB", (64, 64), (255, 255, 255))
    black = Image.new("RGB", (64, 64), (0, 0, 0))
    assert (_render_pipe(1.0, white).tobytes()
            == _render_pipe(0.0, white, grain=0.0).tobytes())
    assert (_render_pipe(-1.0, black).tobytes()
            == _render_pipe(0.0, black, grain=0.0).tobytes())


def test_grain_shadows_post_skipped_when_tone_active():
    from app.fx_dispatch import apply_fx
    from app.pipeline import RenderSpec

    img = Image.new("RGB", (64, 64), (128, 128, 128))
    spec = RenderSpec(method="bayer4", grain=30.0, grain_shadows=1.0)
    assert apply_fx(spec, img, "grain").tobytes() == img.tobytes()
    legacy = RenderSpec(method="bayer4", grain=30.0, grain_shadows=0.0)
    assert apply_fx(legacy, img, "grain").tobytes() != img.tobytes()


def test_grain_shadows_redistributes_not_adds():
    img = _grain_img()
    clean = _render_pipe(0.0, img, grain=0.0)
    r0 = _render_pipe(0.0, img)  # legacy: post grain only
    r1 = _render_pipe(1.0, img)  # single toned stage: pre grain only
    e_sh_1, e_li_1 = _pipe_bands(r1, img, clean)
    e_sh_0, e_li_0 = _pipe_bands(r0, img, clean)
    assert e_sh_1 > e_li_1  # energy moves to the shadows
    # The toned stage REPLACES post grain (it does not stack on top):
    # where the weight mutes (lights for g=1) the render is quieter than
    # legacy. Fails under double-grain (the light band keeps full post noise).
    assert e_li_1 < e_li_0
    import numpy as np

    v0 = float(np.asarray(r0.convert("L"), dtype=np.float32).var())
    v1 = float(np.asarray(r1.convert("L"), dtype=np.float32).var())
    assert abs(v1 - v0) / v0 <= 0.25


def _stencil_img(size=64):
    import numpy as np

    x = np.linspace(0, 255, size, dtype=np.float32)
    lum = np.tile(x, (size, 1))
    arr = np.stack([lum, lum / 2.0, 255.0 - lum], axis=-1)
    return Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), mode="RGB")


def _stencil_pal4():
    from app.palettes import get_palette

    return list(get_palette("SLIME"))


def test_stencil_deterministic():
    from app.stencil import stencil_render

    img, pal4 = _stencil_img(), _stencil_pal4()
    assert stencil_render(img, pal4).tobytes() == stencil_render(img, pal4).tobytes()


def test_stencil_phase_moves():
    from app.stencil import stencil_render

    img, pal4 = _stencil_img(), _stencil_pal4()
    assert (stencil_render(img, pal4, phase=0).tobytes()
            != stencil_render(img, pal4, phase=3).tobytes())


def test_stencil_two_inks():
    from app.stencil import stencil_render

    out = stencil_render(_stencil_img(), [(0, 0, 0), (255, 255, 255)])
    assert out.size == (64, 64)
    assert set(out.convert("L").get_flattened_data()) <= {0, 255}


def test_stencil_large_canvas_runs():
    from app.stencil import stencil_render

    out = stencil_render(_stencil_img(1500), _stencil_pal4())
    assert out.size == (1500, 1500)


def test_stencil_box_only_visible_for_stencil(window):
    window.cmb_method.setCurrentText("bayer8")
    assert window._stencil_box.isHidden()
    window.cmb_method.setCurrentText("stencil")
    assert not window._stencil_box.isHidden()
    assert window.step_method(1) != "stencil"  # stepping away hides it again
    assert window._stencil_box.isHidden()


def _riso_img(size=64):
    import numpy as np

    x = np.linspace(0, 255, size, dtype=np.float32)
    lum = np.tile(x, (size, 1))
    arr = np.stack([lum, lum / 2.0, 255.0 - lum], axis=-1)
    return Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), mode="RGB")


def _riso_pal4():
    from app.palettes import get_palette

    return list(get_palette("SLIME"))


def test_riso_deterministic():
    from app.riso import riso_render

    img, pal4 = _riso_img(), _riso_pal4()
    assert riso_render(img, pal4).tobytes() == riso_render(img, pal4).tobytes()


def test_riso_phase_moves():
    from app.riso import riso_render

    img, pal4 = _riso_img(), _riso_pal4()
    assert (riso_render(img, pal4, phase=0).tobytes()
            != riso_render(img, pal4, phase=2).tobytes())


def test_riso_needs_two_inks_falls_back_bw():
    from app.riso import riso_render

    out = riso_render(_riso_img(), [(0, 0, 0)])  # documented BW fallback, no raise
    assert set(out.get_flattened_data()) <= {(0, 0, 0), (255, 255, 255)}


def test_riso_four_inks_no_crash():
    from app.riso import riso_render

    img, pal4 = _riso_img(), _riso_pal4()
    out = riso_render(img, pal4)
    assert out.size == img.size


def test_riso_box_only_visible_for_riso(window):
    window.cmb_method.setCurrentText("bayer8")
    assert window._riso_box.isHidden()
    window.cmb_method.setCurrentText("riso")
    assert not window._riso_box.isHidden()
    assert window.step_method(1) != "riso"  # stepping away hides it again
    assert window._riso_box.isHidden()


def _warp_lines_img(size=64):
    import numpy as np

    x = np.linspace(0, 255, size, dtype=np.float32)
    lum = np.tile(x, (size, 1))
    arr = np.stack([lum, lum / 2.0, 255.0 - lum], axis=-1)
    return Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), mode="RGB")


def _warp_lines_pal4():
    from app.palettes import get_palette

    return list(get_palette("SLIME"))


def test_warp_lines_deterministic():
    from app.warplines import warp_lines_render

    img, pal = _warp_lines_img(), _warp_lines_pal4()
    assert warp_lines_render(img, pal).tobytes() == warp_lines_render(img, pal).tobytes()


def test_warp_lines_amp_moves_away_from_straight():
    from app.warplines import warp_lines_render

    img, pal = _warp_lines_img(), _warp_lines_pal4()
    base = warp_lines_render(img, pal, amp=0.0)
    bent = warp_lines_render(img, pal, amp=0.8)
    assert base.tobytes() != bent.tobytes()


def test_warp_lines_amp_capped():
    from app.warplines import warp_lines_render

    img, pal = _warp_lines_img(), _warp_lines_pal4()
    assert warp_lines_render(img, pal, amp=5.0).tobytes() == warp_lines_render(img, pal, amp=2.0).tobytes()


def test_warp_lines_box_only_visible_for_warp_lines(window):
    window.cmb_method.setCurrentText("bayer8")
    assert window._warp_lines_box.isHidden()
    window.cmb_method.setCurrentText("warp_lines")
    assert not window._warp_lines_box.isHidden()
    assert window.step_method(1) != "warp_lines"  # stepping away hides it again
    assert window._warp_lines_box.isHidden()


def test_warp_modifier_matches_legacy_path():
    img = _img()
    for phase in (0, 1, 2, 3):
        assert apply_method(img, method="scan_bayer", phase=phase).tobytes() == apply_method(img, method="bayer8", warp="scan", phase=phase).tobytes()
        assert apply_method(img, method="wave_map", phase=phase).tobytes() == apply_method(img, method="bayer8", warp="wave", phase=phase).tobytes()


def test_detail_zero_is_legacy():
    assert apply_method(_img(), method="stucki", detail=0.0).tobytes() == apply_method(_img(), method="stucki").tobytes()


def _detail_edge_img(size=64):
    import numpy as np

    # Soft step edge: the unsharp mask bites at the transition.
    x = np.linspace(0, 255, size, dtype=np.float32)
    edge = 255.0 / (1.0 + np.exp(-(x - size / 2.0) / 2.0))
    lum = np.tile(edge, (size, 1))
    arr = np.stack([lum, lum, lum], axis=-1)
    return Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), mode="RGB")


def _highfreq_energy(out: Image.Image) -> float:
    import numpy as np

    lum = np.asarray(out.convert("L"), dtype=np.float32)
    dx = np.diff(lum, axis=1)
    dy = np.diff(lum, axis=0)
    return float((dx ** 2).mean() + (dy ** 2).mean())


def test_detail_raises_highfreq():
    img = _detail_edge_img()
    base = apply_method(img, method="stucki", detail=0.0)
    sharp = apply_method(img, method="stucki", detail=1.0)
    assert sharp.tobytes() != base.tobytes()
    assert _highfreq_energy(sharp) > _highfreq_energy(base)


def test_apply_method_unknown_falls_back_to_bayer4():
    # (moved from test_dither_extra.py, audit dic-2026: único pin del fallback)
    out = apply_method(_img(), method="no-such", palette=None)
    ref = apply_method(_img(), method="bayer4", palette=None)
    assert list(out.get_flattened_data()) == list(ref.get_flattened_data())


def test_tile_matrix_non_multiple():
    # (moved from test_dither_extra.py, audit dic-2026: único unit de _tile_matrix)
    t = _tile_matrix(BAYER_4X4, 6, 10)
    assert t.shape == (6, 10)


# ---- from tests/test_motors_grid.py: Motors grid: one thumbnail per visible method, chunk fill, fill_all, click-applies, opener...


def test_motors_grid_builds_visible_cells(window):
    from app.ui.motors_dialog import MotorsDialog
    from tests.conftest import close_dialog

    dlg = MotorsDialog(window)
    try:
        assert len(dlg._cells) == 39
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
