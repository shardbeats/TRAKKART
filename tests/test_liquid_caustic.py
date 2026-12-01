"""LIQUID caustic: traveling-sine filaments (E3). Pure numpy, no app.* imports."""

from __future__ import annotations

import numpy as np

from app.liquid_caustic import liquid_caustic


def _img(h=32, w=32, seed=7):
    return np.random.default_rng(seed).integers(0, 256, (h, w, 3)).astype(np.uint8)


def test_caustic_zero_is_identity():
    arr = _img()
    assert liquid_caustic(arr, 0.0, 2.0, 77, None).tobytes() == arr.tobytes()


def test_caustic_deterministic():
    arr = _img()
    a = liquid_caustic(arr, 0.6, 2.0, 77, None)
    b = liquid_caustic(arr, 0.6, 2.0, 77, None)
    assert a.tobytes() == b.tobytes()


def test_caustic_seed_varies():
    arr = _img()
    a = liquid_caustic(arr, 0.6, 2.0, 77, None)
    b = liquid_caustic(arr, 0.6, 2.0, 78, None)
    assert a.tobytes() != b.tobytes()


def test_caustic_loop():
    arr = _img()
    a = liquid_caustic(arr, 0.6, 2.0, 77, 0.0)
    b = liquid_caustic(arr, 0.6, 2.0, 77, 1.0)
    assert a.tobytes() == b.tobytes()


def test_caustic_none_is_peak():
    arr = _img()
    a = liquid_caustic(arr, 0.6, 2.0, 77, None)
    b = liquid_caustic(arr, 0.6, 2.0, 77, 0.25)
    assert a.tobytes() == b.tobytes()


def test_caustic_flat_no_blowout():
    arr = np.full((32, 32, 3), 128, dtype=np.uint8)
    out = liquid_caustic(arr, 1.0, 2.0, 77, None)
    assert out.shape == arr.shape and out.dtype == np.uint8
    assert abs(float(out.mean()) - 128.0) < 2.0
    assert int(out.min()) >= 0 and int(out.max()) <= 255


def test_caustic_preset_roundtrip():
    from app.presets import Preset
    p = Preset(name="x", pre_caustic=0.6, pre_caustic_scale=3.0, caustic_seed=55)
    q = Preset.from_dict(p.to_dict())
    assert (q.pre_caustic, q.pre_caustic_scale, q.caustic_seed) == (0.6, 3.0, 55)


def test_caustic_keyless_dict_loads_defaults():
    from app.presets import Preset
    p = Preset.from_dict({"name": "old", "method": "bayer4"})
    assert (p.pre_caustic, p.pre_caustic_scale) == (0.0, 2.0)
    assert isinstance(p.caustic_seed, int)


def test_caustic_metadata_roundtrip():
    from app.presets import Preset, preset_from_metadata
    p = Preset(name="x", pre_caustic=0.6, pre_caustic_scale=3.0, caustic_seed=55)
    q = preset_from_metadata({"params": p.meta()})
    assert (q.pre_caustic, q.pre_caustic_scale, q.caustic_seed) == (0.6, 3.0, 55)


def test_caustic_changes_render_when_on():
    from PIL import Image as Img
    from app.pipeline import RenderSpec, render_spec
    from app.presets import Preset
    img = Img.fromarray(_img())
    base = render_spec(img, RenderSpec.from_preset(Preset(name="b")))
    p = Preset(name="b", pre_caustic=0.6)
    assert p.validate() is None
    assert render_spec(img, RenderSpec.from_preset(p)).tobytes() != base.tobytes()


def test_caustic_widgets_drive_params(window):
    window.sld_caustic.setValue(60)
    window.sld_caustic_scale.setValue(30)
    window.spn_caustic_seed.setValue(55)
    window.chk_caustic_random.setChecked(True)
    p = window.current_params()
    assert (p.pre_caustic, p.pre_caustic_scale, p.caustic_seed) == (0.6, 3.0, 55)
    assert p.caustic_random is True
