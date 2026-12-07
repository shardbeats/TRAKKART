"""Delivery 1: `mod` animation mode + Color blend (2026-12-06)."""

import hashlib

import numpy as np
from PIL import Image

from app.anim.frames import GIF_MODE_INFO, mod_threshold
from app.gif import GIF_MODES, gif_frames, mode_desc, mode_label
from app.presets import Preset


def test_new_fields_roundtrip_through_dict():
    p = Preset(name="crt", mod_step=12.0, color_blend=42.0)
    back = Preset.from_dict(p.to_dict())
    assert back.mod_step == 12.0
    assert back.color_blend == 42.0


def test_new_fields_default_off_for_legacy_dicts():
    p = Preset.from_dict({"name": "old", "method": "bayer4", "palette": "SLIME"})
    assert p.mod_step == 6.0
    assert p.color_blend == 0.0


def test_new_fields_validate_inside_schema_ranges():
    Preset(name="a", mod_step=0.0, color_blend=0.0).validate()
    Preset(name="b", mod_step=64.0, color_blend=100.0).validate()
    try:
        Preset(name="c", mod_step=65.0).validate()
    except ValueError:
        pass
    else:
        raise AssertionError("mod_step > 64 must fail validate()")


def _img(size: int = 64) -> Image.Image:
    rng = np.random.default_rng(7)
    return Image.fromarray(rng.integers(0, 256, (size, size, 3), dtype=np.uint8))


def _preset(**over) -> Preset:
    base = dict(name="mod", method="bayer4", palette="SLIME", pixel_size=2,
                gif_size=64, threshold=128)
    base.update(over)
    return Preset(**base)


def _hashes(frames) -> list[str]:
    return [hashlib.sha256(f.convert("RGB").tobytes()).hexdigest() for f in frames]


def test_mod_is_registered():
    assert "mod" in GIF_MODES
    assert mode_label("mod") == "CRT modulation"
    assert "knob" in mode_desc("mod").lower() or "threshold" in mode_desc("mod").lower()
    assert set(GIF_MODE_INFO) == set(GIF_MODES)


def test_mod_threshold_ramp_is_linear():
    assert [mod_threshold(100, 2, 1.0, i, 3) for i in range(3)] == [100.0, 101.0, 102.0]


def test_mod_threshold_clamps():
    assert mod_threshold(1.0, 64, 3.0, 0, 64) == 1.0
    assert mod_threshold(254.0, 64, 3.0, 63, 64) == 255.0


def test_mod_ramp_two_frames():
    assert mod_threshold(128, 6, 1.0, 0, 2) == 128.0
    assert mod_threshold(128, 6, 1.0, 1, 2) == 134.0


def test_mod_ramp_last_frame():
    assert mod_threshold(0, 64, 3.0, 63, 64) == 192.0


def test_mod_motion_zero_freezes():
    frames = gif_frames(_img(), _preset(motion_amount=0.0), frames=4, mode="mod")
    assert len(set(_hashes(frames))) == 1


def test_mod_step_zero_freezes():
    frames = gif_frames(_img(), _preset(mod_step=0.0), frames=4, mode="mod")
    assert len(set(_hashes(frames))) == 1


def test_mod_freezes_drift_liquid_and_grain():
    p = _preset(mod_step=0.0, grain=20.0, drift_pattern="snow",
                drift_amount=30.0, pre_warp=5.0)
    frames = gif_frames(_img(), p, frames=4, mode="mod")
    assert len(set(_hashes(frames))) == 1
    moving = gif_frames(_img(), _preset(mod_step=8.0, grain=20.0,
                                        drift_pattern="snow", drift_amount=30.0,
                                        pre_warp=5.0), frames=4, mode="mod")
    assert len(set(_hashes(moving))) > 1


def test_mod_is_deterministic():
    a = _hashes(gif_frames(_img(), _preset(mod_step=6.0), frames=4, mode="mod"))
    b = _hashes(gif_frames(_img(), _preset(mod_step=6.0), frames=4, mode="mod"))
    assert a == b


MOD_GOLDEN = "ca7f1a6dbb939a4a7f1992cdf4abb4e9d845195dcb20b9ff40da3259da05fa49"


def test_mod_golden_small():
    frames = gif_frames(_img(), _preset(), frames=3, mode="mod")
    assert _hashes(frames)[0] == MOD_GOLDEN
