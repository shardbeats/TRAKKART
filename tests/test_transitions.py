from __future__ import annotations


import numpy as np
from PIL import Image


from app.glitch import (
    chromatic_aberration,
    datamosh,
    pixel_sort,
    rgb_grille,
    slice_shift,
    wave,
)


"""Transition FX pins (glitch, mosh, xfade). (merged dic-2026, 0 tests removed)."""


# ---- from tests/test_glitch.py: Tests glitch pack: chromatic aberration, slice shift, pixel sort, wave, mosh, grill...


def _img_glitch(size: int = 32) -> Image.Image:
    im = Image.new("RGB", (size, size))
    px = im.load()
    for y in range(size):
        for x in range(size):
            px[x, y] = ((x * 8) % 256, (y * 8) % 256, 128)
    return im


def _flat_glitch(im: Image.Image) -> list:
    return list(im.get_flattened_data())


def test_chroma_identity_and_shift():
    assert _flat_glitch(chromatic_aberration(_img_glitch())) == _flat_glitch(_img_glitch())
    out = chromatic_aberration(_img_glitch(), dx=4)
    assert _flat_glitch(out) != _flat_glitch(_img_glitch())
    # R channel shifted right relative to the original
    assert out.load()[4, 0][0] == _img_glitch().load()[0, 0][0]
    # G channel intact
    assert out.load()[0, 0][1] == _img_glitch().load()[0, 0][1]


def test_slice_identity_and_deterministic():
    assert _flat_glitch(slice_shift(_img_glitch(), bands=0)) == _flat_glitch(_img_glitch())
    assert _flat_glitch(slice_shift(_img_glitch(), bands=1)) == _flat_glitch(_img_glitch())
    a = slice_shift(_img_glitch(), bands=4, max_offset=8)
    b = slice_shift(_img_glitch(), bands=4, max_offset=8)
    assert _flat_glitch(a) == _flat_glitch(b)
    assert _flat_glitch(a) != _flat_glitch(_img_glitch())
    assert a.size == (32, 32)


def test_pixelsort_identity_and_sorts():
    assert _flat_glitch(pixel_sort(_img_glitch())) == _flat_glitch(_img_glitch())
    assert _flat_glitch(pixel_sort(Image.new("RGB", (8, 8), (9, 9, 9)), threshold=128)) == [(9, 9, 9)] * 64
    out = pixel_sort(_img_glitch(), threshold=128)
    assert out.size == (32, 32)
    assert _flat_glitch(out) != _flat_glitch(_img_glitch())
    assert _flat_glitch(pixel_sort(_img_glitch(), threshold=128)) == _flat_glitch(out)


def test_pixelsort_move_byte_identical():
    from app.glitch import pixel_sort as legacy
    from app.mosh import pixel_sort as moved
    out_moved = moved(_img_glitch(), threshold=200)
    assert _flat_glitch(out_moved) == _flat_glitch(legacy(_img_glitch(), threshold=200))
    assert _flat_glitch(moved(_img_glitch(), threshold=200, seed=7)) != _flat_glitch(moved(_img_glitch(), threshold=200))


def test_wave_identity_and_moves():
    assert _flat_glitch(wave(_img_glitch())) == _flat_glitch(_img_glitch())
    assert wave(_img_glitch(), amplitude=99).size == (32, 32)  # clamp a 30
    out = wave(_img_glitch(), amplitude=8)
    assert _flat_glitch(out) != _flat_glitch(_img_glitch())


def test_mosh_and_grille():
    assert _flat_glitch(datamosh(_img_glitch())) == _flat_glitch(_img_glitch())
    a = datamosh(_img_glitch(), amount=50)
    assert _flat_glitch(a) != _flat_glitch(_img_glitch())
    assert _flat_glitch(datamosh(_img_glitch(), amount=50)) == _flat_glitch(a)  # deterministic
    assert _flat_glitch(rgb_grille(_img_glitch())) == _flat_glitch(_img_glitch())
    assert _flat_glitch(rgb_grille(_img_glitch(), every=1)) == _flat_glitch(_img_glitch())
    assert _flat_glitch(rgb_grille(_img_glitch(), every=3)) != _flat_glitch(_img_glitch())


def test_grille_every2_no_crash_and_tints():
    # Regression: mask[:, bool, [0, 2]] used to crash numpy
    # "shape mismatch ... shapes (160,) (2,)".
    for w in (2, 3, 31, 320):
        im = Image.new("RGB", (w, 16), (200, 100, 50))
        out = rgb_grille(im, every=2)
        assert out.size == (w, 16)
        assert list(out.get_flattened_data()) != list(im.get_flattened_data())
    # Even columns reddish (G,B attenuated), odd ones greenish (R,B attenuated).
    im = Image.new("RGB", (4, 1), (200, 100, 50))
    px = list(rgb_grille(im, every=2).get_flattened_data())
    assert px[0][0] == 200 and px[0][1] < 100 and px[0][2] < 50
    assert px[1][1] == 100 and px[1][0] < 200 and px[1][2] < 50
    # Deterministic.
    a = rgb_grille(_img_glitch(), every=2)
    assert _flat_glitch(rgb_grille(_img_glitch(), every=2)) == _flat_glitch(a)


def test_slice_nonpositive_offset_identity():
    # Regression: negative max_offset crashed numpy
    # "ValueError: low >= high"; zero/negative now means no shift.
    assert _flat_glitch(slice_shift(_img_glitch(), bands=4, max_offset=0)) == _flat_glitch(_img_glitch())
    assert _flat_glitch(slice_shift(_img_glitch(), bands=4, max_offset=-5)) == _flat_glitch(_img_glitch())


# ---- from tests/test_mosh.py: Datamosh module: 10 modes (identity/determinism/distinct) + wiring. ----


def _img_mosh(w: int = 160, h: int = 120) -> Image.Image:
    im = Image.new("RGB", (w, h))
    px = im.load()
    for y in range(h):
        for x in range(w):
            px[x, y] = (x % 256, y % 256, (x + y) % 256)
    return im


def _flat_mosh(im) -> list:
    return list(im.get_flattened_data())


def test_modes_off_identity_and_deterministic():
    from app.mosh import MOSH_MODES, apply_mosh

    solid = Image.new("RGB", (64, 48), (90, 100, 140))
    for mode in MOSH_MODES:
        assert apply_mosh(solid, mode=mode, amount=0) is solid
        a = apply_mosh(_img_mosh(), mode=mode, amount=60)
        b = apply_mosh(_img_mosh(), mode=mode, amount=60)
        assert _flat_mosh(a) == _flat_mosh(b)
        assert a.size == (160, 120)


def test_modes_differ_on_content():
    from app.mosh import MOSH_MODES, apply_mosh

    outs = {m: _flat_mosh(apply_mosh(_img_mosh(), mode=m, amount=60)) for m in MOSH_MODES}
    assert all(v != _flat_mosh(_img_mosh()) for v in outs.values())
    assert len({str(v) for v in outs.values()}) == len(outs)
    assert _flat_mosh(apply_mosh(_img_mosh(), mode="nope", amount=60)) == outs["blocks"]


def test_seed_and_size_vary_deterministically():
    from app.mosh import MOSH_MODES, apply_mosh

    for mode in MOSH_MODES:
        a = apply_mosh(_img_mosh(), mode=mode, amount=60, seed=7, size=150)
        b = apply_mosh(_img_mosh(), mode=mode, amount=60, seed=7, size=150)
        assert _flat_mosh(a) == _flat_mosh(b)
        ref = _flat_mosh(apply_mosh(_img_mosh(), mode=mode, amount=60))
        assert _flat_mosh(a) != ref  # seed/size move every flavor
        assert _flat_mosh(apply_mosh(_img_mosh(), mode=mode, amount=60, size=100)) == ref


def test_legacy_wrapper_byte_identical():
    from app.glitch import datamosh as legacy
    from app.mosh import apply_mosh, mosh_blocks

    assert _flat_mosh(legacy(_img_mosh(), amount=50)) == _flat_mosh(mosh_blocks(_img_mosh(), amount=50))
    assert _flat_mosh(legacy(_img_mosh(), amount=50, seed=99)) == _flat_mosh(
        apply_mosh(_img_mosh(), mode="blocks", amount=50, seed=99 - 0x405))


def test_preset_roundtrip_and_old_default():
    from app.presets import Preset

    p = Preset(name="M", mosh=40.0, mosh_mode="smear", mosh_seed=7, mosh_size=150)
    p.validate()
    back = Preset.from_dict(p.to_dict())
    assert (back.mosh, back.mosh_mode, back.mosh_seed, back.mosh_size) == (40.0, "smear", 7, 150)
    old = Preset.from_dict({"name": "old"})
    assert (old.mosh_mode, old.mosh_seed, old.mosh_size) == ("blocks", 0, 100)
    for bad in ({"mosh_mode": "nope"}, {"mosh_seed": 1000000}, {"mosh_size": 9}):
        try:
            Preset(name="x", **bad).validate()
        except ValueError:
            pass
        else:
            raise AssertionError(f"validation must reject {bad}")


def test_pipeline_carries_mode_and_meta():
    import dataclasses

    from app.pipeline import RenderSpec, render_spec
    from app.presets import Preset

    base = Preset(name="t", mosh=50.0, mosh_mode="blocks")
    other = dataclasses.replace(base, mosh_mode="smear")
    assert RenderSpec.from_preset(other).mosh_mode == "smear"
    assert RenderSpec.from_preset(other).meta()["glitch"]["mosh_mode"] == "smear"
    assert RenderSpec.from_preset(other).meta()["glitch"]["mosh_seed"] == 0
    assert RenderSpec.from_preset(other).meta()["glitch"]["mosh_size"] == 100
    assert _flat_mosh(render_spec(_img_mosh(), RenderSpec.from_preset(base))) != _flat_mosh(
        render_spec(_img_mosh(), RenderSpec.from_preset(other)))


def test_mode_combo_defaults_and_binds(window, qt_app):
    assert window.cmb_mosh_mode.currentText() == "blocks"
    assert window.current_params().mosh_mode == "blocks"
    window.cmb_mosh_mode.setCurrentText("rows")
    assert window.current_params().mosh_mode == "rows"
    window.spn_mosh_seed.setValue(42)
    window.sld_mosh_size.setValue(150)
    p = window.current_params()
    assert (p.mosh_seed, p.mosh_size) == (42, 150)
    window.btn_mosh_dice.click()
    assert 0 <= window.spn_mosh_seed.value() <= 999999
    assert "seed" in window.lbl_status.text()


def test_gif_animates_per_mode_deterministically():
    from app.gif import gif_frames
    from app.presets import Preset

    p = Preset(name="t", mosh=30.0, mosh_mode="ghost", motion_amount=1.0)
    a = gif_frames(_img_mosh(64, 48), p, frames=3, mode="mix")
    b = gif_frames(_img_mosh(64, 48), p, frames=3, mode="mix")
    assert len(a) == 3
    assert [_flat_mosh(f) for f in a] == [_flat_mosh(f) for f in b]


def test_new_modes_identity_and_determinism():
    from app.mosh import MOSH_MODES, apply_mosh
    for mode in ("vsort", "drip", "prism"):
        assert mode in MOSH_MODES
        assert apply_mosh(_img_mosh(), mode=mode, amount=0) is not None
        a = apply_mosh(_img_mosh(), mode=mode, amount=60)
        assert _flat_mosh(a) == _flat_mosh(apply_mosh(_img_mosh(), mode=mode, amount=60))
        assert _flat_mosh(a) != _flat_mosh(_img_mosh())


def test_vsort_is_columnar():
    from app.mosh import apply_mosh
    img = Image.fromarray((np.arange(64 * 48).reshape(48, 64) % 256).astype(np.uint8), mode="L").convert("RGB")
    assert _flat_mosh(apply_mosh(img, mode="vsort", amount=80)) != _flat_mosh(apply_mosh(img, mode="smear", amount=80))


def test_prism_moves_grayscale_blocks():
    from app.mosh import apply_mosh
    gray = Image.new("RGB", (64, 48), (120, 120, 120))
    assert _flat_mosh(apply_mosh(gray, mode="prism", amount=80)) != _flat_mosh(gray)


def test_new_modes_small_canvas_safe():
    from app.mosh import apply_mosh
    tiny = _img_mosh(32, 32)
    for mode in ("vsort", "drip", "prism"):
        assert apply_mosh(tiny, mode=mode, amount=100, size=200).size == (32, 32)
    big = _img_mosh(540, 960)
    assert apply_mosh(big, mode="vsort", amount=100).size == (540, 960)


# ---- from tests/test_xfade.py: Pins for v2.x #7: cross-dissolve frame interpolation (numpy-only). ----


def _red():
    return Image.new("RGB", (16, 16), (255, 0, 0))


def _blue():
    return Image.new("RGB", (16, 16), (0, 0, 255))


def _flat_xfade(frames):
    return [tuple(f.get_flattened_data()) for f in frames]


def test_zero_is_identity():
    from app.xfade import xfade_frames

    frames = [_red(), _blue()]
    assert xfade_frames(frames, amount=0.0) == frames
    assert xfade_frames(frames, amount=0.0, steps=8) == frames
    assert xfade_frames(frames, amount=1.0, steps=0) == frames
    out = xfade_frames(frames)
    assert len(out) == 2 and all(a is b for a, b in zip(out, frames))
    assert xfade_frames([], amount=1.0) == []
    assert xfade_frames([_red()], amount=1.0) == [_red()]


def test_midpoint_and_spacing():
    from app.xfade import xfade_frames, xfade_pair

    mid = xfade_pair(_red(), _blue(), 0.5)
    assert mid.getpixel((0, 0)) == (128, 0, 128)
    assert xfade_pair(_red(), _blue(), 0.0).getpixel((0, 0)) == (255, 0, 0)
    assert xfade_pair(_red(), _blue(), 1.0).getpixel((0, 0)) == (0, 0, 255)
    out = xfade_frames([_red(), _blue()], amount=1.0, steps=2)
    assert len(out) == 4
    assert out[0].getpixel((0, 0)) == (255, 0, 0)
    assert out[-1].getpixel((0, 0)) == (0, 0, 255)
    assert out[1].getpixel((0, 0)) == (170, 0, 85)  # t=1/3
    assert out[2].getpixel((0, 0)) == (85, 0, 170)


def test_deterministic():
    from app.xfade import xfade_frames

    frames = [_red(), _blue()]
    assert _flat_xfade(xfade_frames(frames, amount=1.0, steps=2)) == _flat_xfade(
        xfade_frames(frames, amount=1.0, steps=2))


def test_cap_clamps_blends_never_drops():
    from app.xfade import xfade_frames

    frames = [_red(), _blue()]
    assert len(xfade_frames(frames, amount=1.0, steps=8, cap=3)) == 3
    assert len(xfade_frames(frames, amount=1.0, steps=8, cap=2)) == 2
    assert xfade_frames(frames, amount=1.0, steps=8, cap=1) == frames
    out = xfade_frames([_red(), _blue(), _red()], amount=1.0, steps=2, cap=5)
    assert len(out) == 5


def test_loop_closes_and_stream_matches():
    from app.xfade import xfade_frames, xfade_stream

    frames = [_red(), _blue()]
    looped = xfade_frames(frames, amount=1.0, steps=1, loop=True)
    assert len(looped) == 4
    assert looped[3].getpixel((0, 0)) == (128, 0, 128)  # blue->red wrap
    streamed = list(xfade_stream(iter(frames), amount=1.0, steps=1))
    plain = xfade_frames(frames, amount=1.0, steps=1)
    assert len(streamed) == len(plain) == 3
    assert _flat_xfade(streamed) == _flat_xfade(plain)


def test_engine_off_is_legacy_and_on_expands():
    from app.disintegrate import dissolve_frames, iter_dissolve, morph_frames

    im = Image.new("RGB", (32, 32))
    px = im.load()
    for y in range(32):
        for x in range(32):
            px[x, y] = ((x * 8) % 256, (y * 8) % 256, 128)
    im2 = Image.new("RGB", (32, 32), (0, 0, 255))
    assert _flat_xfade(dissolve_frames(im, method="bayer4", frames=6)) == _flat_xfade(
        dissolve_frames(im, method="bayer4", frames=6, xfade=0.0))
    assert _flat_xfade(list(iter_dissolve(im, method="bayer4", frames=6))) == _flat_xfade(
        list(iter_dissolve(im, method="bayer4", frames=6, xfade=0.0)))
    assert _flat_xfade(morph_frames(im, im2, method="bayer4", frames=6)) == _flat_xfade(
        morph_frames(im, im2, method="bayer4", frames=6, xfade=0.0))
    assert len(dissolve_frames(im, method="bayer4", frames=6,
                               xfade=1.0, xfade_steps=1)) == 12
    base = morph_frames(im, im2, method="bayer4", frames=6)
    assert len(morph_frames(im, im2, method="bayer4", frames=6,
                            xfade=1.0, xfade_steps=1)) == len(base) * 2 - 1


def test_normalizers_reject_garbage():
    from app.xfade import normalize_xfade, normalize_xfade_steps

    assert normalize_xfade(None) == 0.0
    assert normalize_xfade("junk") == 0.0
    assert normalize_xfade(9.0) == 1.0
    assert normalize_xfade_steps(None) == 0
    assert normalize_xfade_steps("junk") == 0
    assert normalize_xfade_steps(99) == 8
