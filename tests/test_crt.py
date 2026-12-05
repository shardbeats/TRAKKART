from __future__ import annotations


from PIL import Image


import pytest


from app.texture import border, dust, halftone, letterbox


"""Retro-screen FX pins (CRT, texture). (merged dic-2026, 0 tests removed)."""


# ---- from tests/test_crt.py: Pins for v2.x #5: temporal CRT/VHS motion modes (GIF mode "crt"). ----


def _img_crt(w: int = 96, h: int = 96):
    im = Image.new("RGB", (w, h))
    px = im.load()
    for y in range(h):
        for x in range(w):
            px[x, y] = ((x * 5) % 256, (y * 5) % 256, ((x + y) * 3) % 256)
    return im


def _flat_crt(frames):
    return [tuple(f.get_flattened_data()) for f in frames]


def _crt_base(**kw):
    from app.presets import Preset

    base = dict(name="c", method="bayer8", palette="SLIME", scanlines=4,
                glitch_chroma=4, glitch_slice_bands=4, glitch_slice_max=12)
    base.update(kw)
    return Preset(**base)


def test_crt_deterministic_and_moving():
    from app.gif import gif_frames

    im = _img_crt()
    a = _flat_crt(gif_frames(im, _crt_base(), frames=6, mode="crt"))
    b = _flat_crt(gif_frames(im, _crt_base(), frames=6, mode="crt"))
    assert a == b
    assert len(set(a)) > 1


def test_crt_ed_clean_static_but_fx_moves():
    from app.gif import gif_frames

    im = _img_crt()
    clean = _flat_crt(gif_frames(
        im, _crt_base(method="floyd", scanlines=0, glitch_chroma=0,
                      glitch_slice_bands=0, glitch_slice_max=0),
        frames=4, mode="crt"))
    assert len(set(clean)) == 1  # march frozen on ED, no FX -> honest still
    fx = _flat_crt(gif_frames(im, _crt_base(method="floyd"), frames=4, mode="crt"))
    assert len(set(fx)) > 1


def test_crt_no_forced_wobble_matches_phase():
    from app.gif import gif_frames

    im = _img_crt()
    preset = _crt_base(scanlines=0, glitch_chroma=0, glitch_slice_bands=0,
                       glitch_slice_max=0)
    crt = _flat_crt(gif_frames(im, preset, frames=4, mode="crt"))
    phase = _flat_crt(gif_frames(im, preset, frames=4, mode="phase"))
    assert crt == phase


def test_crt_motion_zero_freezes():
    from app.gif import gif_frames

    im = _img_crt()
    still = _flat_crt(gif_frames(im, _crt_base(motion_amount=0.0),
                                 frames=4, mode="crt"))
    assert len(set(still)) == 1


def test_scanlines_roll_loops_and_matches_static():
    from app.fx import apply_scanlines, scanlines_roll

    im = _img_crt()
    assert (list(scanlines_roll(im, 4, 0.0).get_flattened_data())
            == list(apply_scanlines(im, 4).get_flattened_data()))
    assert (list(scanlines_roll(im, 4, 1.0).get_flattened_data())
            == list(scanlines_roll(im, 4, 0.0).get_flattened_data()))
    mid = list(scanlines_roll(im, 4, 0.5).get_flattened_data())
    assert mid != list(apply_scanlines(im, 4).get_flattened_data())
    assert scanlines_roll(im, 0, 0.5) is im
    assert scanlines_roll(im, 1, 0.5) is im


def test_tracking_wobble_loops_and_off():
    from app.glitch import tracking_wobble

    im = _img_crt()
    assert (list(tracking_wobble(im, 8, 1.0).get_flattened_data())
            == list(tracking_wobble(im, 8, 0.0).get_flattened_data()))
    assert (list(tracking_wobble(im, 8, 0.25).get_flattened_data())
            != list(im.get_flattened_data()))
    assert tracking_wobble(im, 0, 0.5) is im
    assert tracking_wobble(im, -3, 0.5) is im


def test_crt_mode_registered():
    from app.gif import GIF_MODES, mode_desc, mode_label

    assert "crt" in GIF_MODES
    assert mode_label("crt") == "CRT drift"
    assert "frozen on error-diffusion" in mode_desc("crt")


# ---- from tests/test_texture.py: Tests texture pack: halftone, dust, border, letterbox. ----


def _img_texture(size: int = 32) -> Image.Image:
    im = Image.new("RGB", (size, size))
    px = im.load()
    for y in range(size):
        for x in range(size):
            px[x, y] = ((x * 8) % 256, (y * 8) % 256, 128)
    return im


def _flat_texture(im: Image.Image) -> list:
    return list(im.get_flattened_data())


def test_halftone_identity_and_dots():
    assert _flat_texture(halftone(_img_texture())) == _flat_texture(_img_texture())
    assert _flat_texture(halftone(_img_texture(), cell=2)) == _flat_texture(_img_texture())  # <3 = off
    out = halftone(_img_texture(), cell=6)
    assert out.size == (32, 32)
    assert _flat_texture(out) != _flat_texture(_img_texture())
    assert _flat_texture(halftone(_img_texture(), cell=6, shape="lines")) != _flat_texture(_img_texture())


def test_dust_deterministic_and_off():
    assert _flat_texture(dust(_img_texture())) == _flat_texture(_img_texture())
    a = dust(_img_texture(), amount=40)
    b = dust(_img_texture(), amount=40)
    assert _flat_texture(a) == _flat_texture(b)
    assert _flat_texture(a) != _flat_texture(_img_texture())


def test_dust_thin_strip_never_crashes():
    # 1-2px tall strips used to raise on the scratch length range.
    for h in (1, 2):
        out = dust(Image.new("RGB", (200, h), (9, 9, 9)), amount=50)
        assert out.size == (200, h)


def test_border_and_letterbox():
    assert border(_img_texture()).size == (32, 32)
    assert border(_img_texture(), px=0).size == (32, 32)
    assert border(_img_texture(), px=4).size == (40, 40)
    assert letterbox(_img_texture()).size == (32, 32)
    out = letterbox(_img_texture(), pct=25)
    px = out.load()
    assert px[0, 0] == (0, 0, 0)
    assert px[0, 31] == (0, 0, 0)
    assert px[16, 16] != (0, 0, 0)
    with pytest.raises(ValueError):
        border(_img_texture(), px=4, color="nope")
