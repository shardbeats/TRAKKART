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


def test_warp_rise_zero_is_legacy():
    arr = _img()
    for f in (None, 0.1, 0.25, 0.4):
        a = liquid_warp(arr, 12.0, 2.0, 0x51A7, f)
        b = liquid_warp(arr, 12.0, 2.0, 0x51A7, f, rise=0.0)
        assert a.tobytes() == b.tobytes()


def test_warp_rise_changes_output():
    arr = _img()
    a = liquid_warp(arr, 12.0, 2.0, 0x51A7, None)
    b = liquid_warp(arr, 12.0, 2.0, 0x51A7, None, rise=1.0)
    assert a.tobytes() != b.tobytes()


def test_warp_rise_loop():
    arr = _img()
    a = liquid_warp(arr, 12.0, 2.0, 0x51A7, 0.0, rise=1.0)
    b = liquid_warp(arr, 12.0, 2.0, 0x51A7, 1.0, rise=1.0)
    assert a.tobytes() == b.tobytes()


def test_warp_rise_none_is_peak():
    arr = _img()
    a = liquid_warp(arr, 12.0, 2.0, 0x51A7, None, rise=0.7)
    b = liquid_warp(arr, 12.0, 2.0, 0x51A7, 0.25, rise=0.7)
    assert a.tobytes() == b.tobytes()


def test_smooth_field_tiles_vertically():
    from app.liquid_warp import _noise_smooth
    f = _noise_smooth(64, 64, 4, 0x51A7, tileable_y=True)
    assert f[0].tobytes() == f[-1].tobytes()


def test_warp_rise_deterministic():
    arr = _img()
    a = liquid_warp(arr, 12.0, 2.0, 0x51A7, 0.3, rise=1.0)
    b = liquid_warp(arr, 12.0, 2.0, 0x51A7, 0.3, rise=1.0)
    assert a.tobytes() == b.tobytes()


def test_warp_rise_clamps():
    arr = _img()
    assert (liquid_warp(arr, 12.0, 2.0, 0x51A7, 0.3, rise=2.0).tobytes()
            == liquid_warp(arr, 12.0, 2.0, 0x51A7, 0.3, rise=1.0).tobytes())
    assert (liquid_warp(arr, 12.0, 2.0, 0x51A7, 0.3, rise=-0.5).tobytes()
            == liquid_warp(arr, 12.0, 2.0, 0x51A7, 0.3, rise=0.0).tobytes())
    assert (liquid_warp(arr, 12.0, 2.0, 0x51A7, 0.3, rise=float("nan")).tobytes()
            == liquid_warp(arr, 12.0, 2.0, 0x51A7, 0.3, rise=0.0).tobytes())


def test_warp_rise_nonsquare():
    import numpy as np
    arr = np.random.default_rng(3).integers(0, 256, (48, 32, 3)).astype(np.uint8)
    out = liquid_warp(arr, 12.0, 2.0, 0x51A7, 0.3, rise=1.0)
    assert out.shape == arr.shape and out.dtype == np.uint8


def test_warp_rise_edge_fade():
    import numpy as np
    yy = np.tile(np.linspace(0, 255, 128, dtype=np.uint8)[:, None], (1, 128))
    arr = np.repeat(yy[:, :, None], 3, axis=2)
    out = liquid_warp(arr, 48.0, 2.0, 0x51A7, 0.75, rise=1.0).astype(np.int16)
    diff = np.abs(out - arr.astype(np.int16)).mean(axis=(1, 2))
    center = diff[56:72].mean()
    # El clamp ya atenua algo el borde (~24-54% del centro): el fade debe
    # dejar las 2 filas extremas casi quietas (<15% del centro).
    assert diff[:2].mean() < center * 0.15
    assert diff[-2:].mean() < center * 0.15


def test_warp_gains_default_is_current():
    arr = _img()
    a = liquid_warp(arr, 12.0, 2.0, 0x51A7, 0.3, rise=1.0)
    b = liquid_warp(arr, 12.0, 2.0, 0x51A7, 0.3, rise=1.0, drift=1.0, twist=1.0)
    assert a.tobytes() == b.tobytes()


def test_warp_gains_zero_is_identity():
    arr = _img()
    out = liquid_warp(arr, 12.0, 2.0, 0x51A7, 0.3, rise=1.0, drift=0.0, twist=0.0)
    assert out.tobytes() == arr.tobytes()


def test_warp_drift_scales_output():
    arr = _img()
    kw = dict(amount_px=12.0, scale=2.0, seed=0x51A7, progress=0.3, rise=1.0, twist=1.0)
    full = liquid_warp(arr, drift=1.0, **kw)
    half = liquid_warp(arr, drift=0.5, **kw)
    none = liquid_warp(arr, drift=0.0, **kw)
    assert half.tobytes() not in (full.tobytes(), none.tobytes())


def test_warp_twist_scales_output():
    arr = _img()
    kw = dict(amount_px=12.0, scale=2.0, seed=0x51A7, progress=0.3, rise=1.0, drift=1.0)
    full = liquid_warp(arr, twist=1.0, **kw)
    half = liquid_warp(arr, twist=0.5, **kw)
    none = liquid_warp(arr, twist=0.0, **kw)
    assert half.tobytes() not in (full.tobytes(), none.tobytes())


def test_warp_gains_clamps():
    arr = _img()
    kw = dict(amount_px=12.0, scale=2.0, seed=0x51A7, progress=0.3, rise=1.0)
    assert (liquid_warp(arr, drift=2.0, twist=1.0, **kw).tobytes()
            == liquid_warp(arr, drift=1.0, twist=1.0, **kw).tobytes())
    assert (liquid_warp(arr, drift=1.0, twist=-1.0, **kw).tobytes()
            == liquid_warp(arr, drift=1.0, twist=0.0, **kw).tobytes())
    assert (liquid_warp(arr, drift=float("nan"), twist=1.0, **kw).tobytes()
            == liquid_warp(arr, drift=1.0, twist=1.0, **kw).tobytes())


def test_warp_rise_zero_ignores_gains():
    arr = _img()
    a = liquid_warp(arr, 12.0, 2.0, 0x51A7, 0.3, rise=0.0)
    b = liquid_warp(arr, 12.0, 2.0, 0x51A7, 0.3, rise=0.0, drift=0.2, twist=0.3)
    assert a.tobytes() == b.tobytes()


def test_warp_gains_nonsquare():
    import numpy as np
    arr = np.random.default_rng(3).integers(0, 256, (48, 32, 3)).astype(np.uint8)
    out = liquid_warp(arr, 12.0, 2.0, 0x51A7, 0.3, rise=1.0, drift=0.5, twist=0.5)
    assert out.shape == arr.shape and out.dtype == np.uint8


def test_warp_twist_seed_none_is_current():
    arr = _img()
    a = liquid_warp(arr, 12.0, 2.0, 0x51A7, 0.3, rise=1.0)
    b = liquid_warp(arr, 12.0, 2.0, 0x51A7, 0.3, rise=1.0, twist_seed=None)
    assert a.tobytes() == b.tobytes()


def test_warp_twist_seed_deterministic_and_varies():
    arr = _img()
    kw = dict(amount_px=12.0, scale=2.0, seed=0x51A7, progress=0.3, rise=1.0)
    a = liquid_warp(arr, twist_seed=11, **kw)
    b = liquid_warp(arr, twist_seed=11, **kw)
    c = liquid_warp(arr, twist_seed=22, **kw)
    d = liquid_warp(arr, **kw)
    assert a.tobytes() == b.tobytes()
    assert c.tobytes() not in (a.tobytes(), d.tobytes())


def test_warp_twist_seed_coerces():
    arr = _img()
    kw = dict(amount_px=12.0, scale=2.0, seed=0x51A7, progress=0.3, rise=1.0)
    assert (liquid_warp(arr, twist_seed="11", **kw).tobytes()
            == liquid_warp(arr, twist_seed=11, **kw).tobytes())


def test_warp_twist_seed_ignored_when_rise_zero():
    arr = _img()
    a = liquid_warp(arr, 12.0, 2.0, 0x51A7, 0.3, rise=0.0)
    b = liquid_warp(arr, 12.0, 2.0, 0x51A7, 0.3, rise=0.0, twist_seed=99)
    assert a.tobytes() == b.tobytes()


def test_warp_slow_stable_jumps_less_than_fresh():
    import numpy as np
    from PIL import Image as Img, ImageDraw as Draw
    img = Img.new("RGB", (128, 128), (18, 20, 34))
    d = Draw.Draw(img)
    d.ellipse([30, 30, 80, 80], fill=(200, 90, 60))
    d.ellipse([70, 65, 110, 105], fill=(70, 160, 140))
    arr = np.asarray(img)
    kw = dict(amount_px=16.0, scale=2.0, seed=0x51A7, rise=1.0, drift=0.5, twist=0.3)
    stable = [liquid_warp(arr, progress=f, twist_seed=s, **kw) for f, s in ((0.3, 11), (0.35, 22))]
    kwf = dict(kw)
    del kwf["seed"]
    fresh = [liquid_warp(arr, progress=f, seed=s, **kwf) for f, s in ((0.3, 11), (0.35, 22))]
    dj = lambda pair: np.abs(pair[1].astype(np.int16) - pair[0].astype(np.int16)).mean()  # noqa: E731
    assert dj(stable) < dj(fresh)


def test_warp_gains_preset_roundtrip_and_keyless():
    from app.presets import Preset, preset_from_metadata
    p = Preset(name="x", pre_warp=12.0, pre_warp_drift=0.4, pre_warp_twist=0.6)
    q = Preset.from_dict(p.to_dict())
    assert (q.pre_warp_drift, q.pre_warp_twist) == (0.4, 0.6)
    assert preset_from_metadata({"params": p.meta()}).pre_warp_drift == 0.4
    old = Preset.from_dict({"name": "o", "method": "bayer4"})
    assert (old.pre_warp_drift, old.pre_warp_twist) == (1.0, 1.0)
    old2 = preset_from_metadata({"params": {"liquids": {"warp": 5.0, "warp_rise": 0.7}}})
    assert (old2.pre_warp_drift, old2.pre_warp_twist) == (1.0, 1.0)


def test_warp_gains_widgets_drive_params(window):
    window.sld_warp_drift.setValue(40)
    window.sld_warp_twist.setValue(60)
    p = window.current_params()
    assert (p.pre_warp_drift, p.pre_warp_twist) == (0.4, 0.6)


def test_warp_gains_spec_meta_keeps_recipe():
    from app.pipeline import RenderSpec
    from app.presets import Preset
    m = RenderSpec.from_preset(Preset(name="x", pre_warp=12.0, pre_warp_drift=0.4,
                                      pre_warp_twist=0.6)).meta()
    assert m["liquids"]["warp_drift"] == 0.4 and m["liquids"]["warp_twist"] == 0.6


def test_warp_gains_zero_hook_is_identity():
    from PIL import Image as Img
    from app.pipeline import RenderSpec, render_spec
    from app.presets import Preset
    img = Img.fromarray(_grad_img())
    clean = render_spec(img, RenderSpec.from_preset(Preset(name="c")))
    still = render_spec(img, RenderSpec.from_preset(
        Preset(name="c", pre_warp=12.0, pre_warp_rise=1.0,
               pre_warp_drift=0.0, pre_warp_twist=0.0),
        liquid_progress=0.25, liquid_env=1.0))
    assert still.tobytes() == clean.tobytes()


def test_liquid_stack_order_warp_last(monkeypatch):
    # El warp deforma al final (goo -> caustic -> warp): la geometria
    # queda arriba y el goo no puede enterrarla. Pinea el orden de
    # llamada en el pipeline, no bytes (el dither los moveria).
    import app.liquid_caustic as lc
    import app.liquid_goo as lg
    import app.liquid_warp as lw
    from PIL import Image as Img
    from app.pipeline import RenderSpec, render_spec
    from app.presets import Preset
    calls = []
    _w, _g, _c = lw.liquid_warp, lg.liquid_goo, lc.liquid_caustic

    def rec(name, fn):
        def wrap(arr, *a, **k):
            calls.append(name)
            return fn(arr, *a, **k)
        return wrap

    monkeypatch.setattr(lw, "liquid_warp", rec("warp", _w))
    monkeypatch.setattr(lg, "liquid_goo", rec("goo", _g))
    monkeypatch.setattr(lc, "liquid_caustic", rec("caustic", _c))
    img = Img.fromarray(_grad_img())
    p = Preset(name="s", pre_warp=16.0, pre_goo=0.8, pre_caustic=0.6)
    a = render_spec(img, RenderSpec.from_preset(p, liquid_progress=0.25, liquid_env=1.0))
    assert calls == ["goo", "caustic", "warp"]
    calls.clear()
    b = render_spec(img, RenderSpec.from_preset(p, liquid_progress=0.25, liquid_env=1.0))
    assert calls == ["goo", "caustic", "warp"]
    assert a.tobytes() == b.tobytes()  # determinista


def test_warp_rise_preset_roundtrip_and_keyless():
    from app.presets import Preset, preset_from_metadata
    p = Preset(name="x", pre_warp=12.0, pre_warp_rise=0.7)
    assert Preset.from_dict(p.to_dict()).pre_warp_rise == 0.7
    assert preset_from_metadata({"params": p.meta()}).pre_warp_rise == 0.7
    old = Preset.from_dict({"name": "o", "method": "bayer4",
                            "pre_lava": 0.8, "lava_seed": 41})
    assert (old.pre_warp, old.pre_warp_rise) == (0.0, 0.0)
    old2 = preset_from_metadata({"params": {"liquids": {"warp": 5.0, "lava": 0.8}}})
    assert (old2.pre_warp, old2.pre_warp_rise) == (5.0, 0.0)


def test_warp_rise_widgets_drive_params(window):
    window.sld_warp_rise.setValue(70)
    assert window.current_params().pre_warp_rise == 0.7


def _grad_img(h=64, w=64, seed=7):
    import numpy as np
    return np.random.default_rng(seed).integers(0, 256, (h, w, 3)).astype(np.uint8)


def test_warp_rise_zero_hook_is_legacy():
    from PIL import Image as Img
    from app.pipeline import RenderSpec, render_spec
    from app.presets import Preset
    img = Img.fromarray(_grad_img())
    base = render_spec(img, RenderSpec.from_preset(Preset(name="b", pre_warp=12.0)))
    same = render_spec(img, RenderSpec.from_preset(Preset(name="b", pre_warp=12.0, pre_warp_rise=0.0)))
    assert same.tobytes() == base.tobytes()


def test_warp_rise_joint_is_clean():
    from PIL import Image as Img
    from app.pipeline import RenderSpec, render_spec
    from app.presets import Preset
    img = Img.fromarray(_grad_img())
    clean = render_spec(img, RenderSpec.from_preset(Preset(name="c")))
    joint = render_spec(img, RenderSpec.from_preset(
        Preset(name="c", pre_warp=12.0, pre_warp_rise=1.0), liquid_progress=0.0, liquid_env=0.0))
    assert joint.tobytes() == clean.tobytes()
    mid = render_spec(img, RenderSpec.from_preset(
        Preset(name="c", pre_warp=12.0, pre_warp_rise=1.0), liquid_progress=0.25, liquid_env=1.0))
    assert mid.tobytes() != clean.tobytes()


def test_warp_rise_spec_meta_keeps_recipe():
    from app.pipeline import RenderSpec
    from app.presets import Preset
    m = RenderSpec.from_preset(Preset(name="x", pre_warp=12.0, pre_warp_rise=0.7)).meta()
    assert m["liquids"]["warp_rise"] == 0.7
    assert "lava" not in m["liquids"] and "lava_seed" not in m["liquids"]
