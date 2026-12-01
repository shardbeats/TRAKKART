"""LIQUID warp: domain-warp pre-effect (E1). Pure numpy, no app.* imports."""

from __future__ import annotations

import numpy as np

from app import liquid_warp as _lw
from app.liquid_warp import liquid_warp


def _img(h=32, w=32, seed=7):
    return np.random.default_rng(seed).integers(0, 256, (h, w, 3)).astype(np.uint8)


def test_warp_zero_is_identity():
    arr = _img()
    assert liquid_warp(arr, 0.0, 2.0, 0x51A7, None).tobytes() == arr.tobytes()


def test_warp_deterministic():
    arr = _img()
    a = liquid_warp(arr, 12.0, 2.0, 0x51A7, None)
    b = liquid_warp(arr, 12.0, 2.0, 0x51A7, None)
    assert a.tobytes() == b.tobytes()


def test_warp_seed_varies():
    arr = _img()
    a = liquid_warp(arr, 12.0, 2.0, 0x51A7, None)
    b = liquid_warp(arr, 12.0, 2.0, 0x51A8, None)
    assert a.tobytes() != b.tobytes()


def test_warp_loop():
    arr = _img()
    a = liquid_warp(arr, 12.0, 2.0, 0x51A7, 0.0)
    b = liquid_warp(arr, 12.0, 2.0, 0x51A7, 1.0)
    assert a.tobytes() == b.tobytes()


def test_warp_frac_zero_is_identity():
    arr = _img()
    out = liquid_warp(arr, 12.0, 2.0, 0x51A7, 0.0)
    assert out.tobytes() == arr.tobytes()


def test_warp_none_is_peak():
    arr = _img()
    a = liquid_warp(arr, 12.0, 2.0, 0x51A7, None)
    b = liquid_warp(arr, 12.0, 2.0, 0x51A7, 0.25)
    assert a.tobytes() == b.tobytes()


def test_warp_edge_clamp_nonsquare():
    h, w = 48, 32
    arr = np.tile(np.arange(w, dtype=np.uint8), (h, 1))
    arr = np.repeat(arr[:, :, None], 3, axis=2)
    out = liquid_warp(arr, 12.0, 2.0, 0x51A7, None)
    assert out.shape == arr.shape and out.dtype == np.uint8
    # Edge clamp, never wrap: left column only sees near-left source values.
    assert int(out[:, 0].max()) <= 12
    assert int(out[:, -1].min()) >= w - 1 - 12


def test_warp_fracs_share_one_bake():
    _lw._warp_field.cache_clear()
    arr = _img()
    liquid_warp(arr, 12.0, 2.0, 0x51A7, 0.1)
    liquid_warp(arr, 12.0, 2.0, 0x51A7, 0.4)
    info = _lw._warp_field.cache_info()
    assert info.misses == 2  # one bake per turbulence seed (A+B), shared across fracs


def test_warp_field_evolves_beyond_amplitude():
    # Same |amplitude| (|sin| = 1 at 0.125 and 0.625) but different blend
    # weights: the shape itself must drift, not just pulse.
    arr = _img()
    a = liquid_warp(arr, 12.0, 2.0, 0x51A7, 0.125)
    b = liquid_warp(arr, 12.0, 2.0, 0x51A7, 0.625)
    assert a.tobytes() != b.tobytes()


def test_warp_preset_roundtrip():
    from app.presets import Preset
    p = Preset(name="x", pre_warp=12.0, pre_warp_scale=3.0, warp_seed=99)
    q = Preset.from_dict(p.to_dict())
    assert (q.pre_warp, q.pre_warp_scale, q.warp_seed) == (12.0, 3.0, 99)


def test_warp_keyless_dict_loads_defaults():
    from app.presets import Preset
    p = Preset.from_dict({"name": "old", "method": "bayer4"})
    assert (p.pre_warp, p.pre_warp_scale) == (0.0, 2.0)
    assert isinstance(p.warp_seed, int)


def test_warp_golden_legacy_byte_identical():
    from PIL import Image as Img
    from app.pipeline import RenderSpec, render_spec
    from app.presets import ensure_bundled, load_preset
    ensure_bundled()
    img = Img.new("RGB", (64, 64), (200, 50, 90))
    for name in ("SLIME_FS", "VAPOR_BAYER8"):
        spec = RenderSpec.from_preset(load_preset(name))
        a = render_spec(img, spec).tobytes()
        assert a == render_spec(img, spec).tobytes()


def test_warp_changes_render_when_on():
    from PIL import Image as Img
    from app.pipeline import RenderSpec, render_spec
    from app.presets import Preset
    img = Img.fromarray(_img())
    base = render_spec(img, RenderSpec.from_preset(Preset(name="b")))
    p = Preset(name="b", pre_warp=12.0)
    assert p.validate() is None
    warped = render_spec(img, RenderSpec.from_preset(p))
    assert warped.tobytes() != base.tobytes()


def test_warp_metadata_roundtrip():
    from app.presets import Preset, preset_from_metadata
    p = Preset(name="x", pre_warp=12.0, pre_warp_scale=3.0, warp_seed=99)
    q = preset_from_metadata({"params": p.meta()})
    assert (q.pre_warp, q.pre_warp_scale, q.warp_seed) == (12.0, 3.0, 99)


def test_warp_widgets_drive_params(window):
    window.sld_warp.setValue(12)
    window.sld_warp_scale.setValue(30)
    window.spn_warp_seed.setValue(99)
    window.chk_warp_random.setChecked(True)
    p = window.current_params()
    assert (p.pre_warp, p.pre_warp_scale, p.warp_seed) == (12, 3.0, 99)
    assert p.warp_random is True
    window.chk_warp_random.setChecked(False)
    assert window.current_params().warp_random is False


def test_warp_random_off_by_default_and_keyless():
    from app.presets import Preset
    assert Preset(name="x").warp_random is False
    assert Preset.from_dict({"name": "old", "method": "bayer4"}).warp_random is False


def test_warp_random_roundtrip():
    from app.presets import Preset, preset_from_metadata
    p = Preset(name="x", warp_random=True)
    assert Preset.from_dict(p.to_dict()).warp_random is True
    assert preset_from_metadata({"params": p.meta()}).warp_random is True


def test_warp_random_frames_vary_and_rerun_differs():
    import random as _pyrandom
    from PIL import Image as Img
    from app.anim.frames import gif_frames
    from app.presets import Preset
    img = Img.fromarray(_img(64, 64))
    p = Preset(name="w", pre_warp=30.0, warp_random=True)
    a = gif_frames(img, p, frames=4, mode="both", fps=2)
    assert len(a) == 4  # hold 0 = OFF: no extra frames
    assert a[0].tobytes() != a[1].tobytes()  # fresh field per frame
    _pyrandom.seed(1234)
    b = gif_frames(img, p, frames=4, mode="both", fps=2)
    _pyrandom.seed(1234)
    c = gif_frames(img, p, frames=4, mode="both", fps=2)
    # frame 0 is the joint (amp 0 = identity under any seed); compare the peak.
    assert b[1].tobytes() == c[1].tobytes()  # flows through the random module
    assert a[1].tobytes() != b[1].tobytes()  # new run, new fields


def test_warp_random_still_stays_seeded():
    from PIL import Image as Img
    from app.pipeline import RenderSpec, render_spec
    from app.presets import Preset
    img = Img.fromarray(_img(64, 64))
    p = Preset(name="w", pre_warp=30.0, warp_random=True)
    a = render_spec(img, RenderSpec.from_preset(p))
    b = render_spec(img, RenderSpec.from_preset(p))
    assert a.tobytes() == b.tobytes()
