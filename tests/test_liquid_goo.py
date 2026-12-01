"""LIQUID goo: metaball luminance field (E2). Pure numpy, no app.* imports."""

from __future__ import annotations

import numpy as np

from app.liquid_goo import liquid_goo


def _img(h=32, w=32, seed=7):
    return np.random.default_rng(seed).integers(0, 256, (h, w, 3)).astype(np.uint8)


def test_goo_zero_is_identity():
    arr = _img()
    assert liquid_goo(arr, 0.0, 6, 0.5, 99, None).tobytes() == arr.tobytes()


def test_goo_deterministic():
    arr = _img()
    a = liquid_goo(arr, 0.6, 6, 0.5, 99, None)
    b = liquid_goo(arr, 0.6, 6, 0.5, 99, None)
    assert a.tobytes() == b.tobytes()


def test_goo_seed_varies():
    arr = _img()
    a = liquid_goo(arr, 0.6, 6, 0.5, 99, None)
    b = liquid_goo(arr, 0.6, 6, 0.5, 100, None)
    assert a.tobytes() != b.tobytes()


def test_goo_loop():
    arr = _img()
    a = liquid_goo(arr, 0.6, 6, 0.5, 99, 0.0)
    b = liquid_goo(arr, 0.6, 6, 0.5, 99, 1.0)
    assert a.tobytes() == b.tobytes()


def test_goo_none_is_peak():
    arr = _img()
    a = liquid_goo(arr, 0.6, 6, 0.5, 99, None)
    b = liquid_goo(arr, 0.6, 6, 0.5, 99, 0.25)
    assert a.tobytes() == b.tobytes()


def test_goo_extremes_no_crash():
    arr = _img()
    for blobs, thresh in ((1, 0.0), (1, 1.0), (24, 0.0), (24, 1.0)):
        out = liquid_goo(arr, 1.0, blobs, thresh, 99, 0.3)
        assert out.shape == arr.shape and out.dtype == np.uint8
        assert not bool(np.isnan(out.astype(float)).any())


def test_goo_preset_roundtrip():
    from app.presets import Preset
    p = Preset(name="x", pre_goo=0.6, pre_goo_blobs=8, pre_goo_thresh=0.4, goo_seed=41)
    q = Preset.from_dict(p.to_dict())
    assert (q.pre_goo, q.pre_goo_blobs, q.pre_goo_thresh, q.goo_seed) == (0.6, 8, 0.4, 41)


def test_goo_keyless_dict_loads_defaults():
    from app.presets import Preset
    p = Preset.from_dict({"name": "old", "method": "bayer4"})
    assert (p.pre_goo, p.pre_goo_blobs, p.pre_goo_thresh) == (0.0, 6, 0.5)
    assert isinstance(p.goo_seed, int)


def test_goo_metadata_roundtrip():
    from app.presets import Preset, preset_from_metadata
    p = Preset(name="x", pre_goo=0.6, pre_goo_blobs=8, pre_goo_thresh=0.4, goo_seed=41)
    q = preset_from_metadata({"params": p.meta()})
    assert (q.pre_goo, q.pre_goo_blobs, q.pre_goo_thresh, q.goo_seed) == (0.6, 8, 0.4, 41)


def test_goo_changes_render_when_on():
    from PIL import Image as Img
    from app.pipeline import RenderSpec, render_spec
    from app.presets import Preset
    img = Img.fromarray(_img())
    base = render_spec(img, RenderSpec.from_preset(Preset(name="b")))
    p = Preset(name="b", pre_goo=0.6)
    assert p.validate() is None
    assert render_spec(img, RenderSpec.from_preset(p)).tobytes() != base.tobytes()


def test_goo_widgets_drive_params(window):
    window.sld_goo.setValue(60)
    window.spn_goo_blobs.setValue(8)
    window.spn_goo_seed.setValue(41)
    window.chk_goo_random.setChecked(True)
    p = window.current_params()
    assert (p.pre_goo, p.pre_goo_blobs, p.goo_seed) == (0.6, 8, 41)
    assert p.goo_random is True
