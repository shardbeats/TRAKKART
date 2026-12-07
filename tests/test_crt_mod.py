"""Delivery 1: `mod` animation mode + Color blend (2026-12-06)."""

import hashlib

import numpy as np
from PIL import Image

from app.anim.frames import GIF_MODE_INFO, mod_threshold
from app.fx import apply_color_blend
from app.gif import GIF_MODES, gif_frames, mode_desc, mode_label
from app.pipeline import BASE_FIELDS, RenderSpec, render
from app.presets import Preset, preset_from_metadata
from app.services.render_service import NON_SIZE_FIELDS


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


def test_mod_ignores_liquid_hold():
    # `mod` is an n-frame ramp: liquid hold pauses would insert copies of
    # frame 0 and break the monotonic threshold travel.
    base = _hashes(gif_frames(_img(), _preset(mod_step=8.0, liquid_hold=0.0),
                              frames=4, mode="mod", fps=8))
    held = _hashes(gif_frames(_img(), _preset(mod_step=8.0, liquid_hold=1.0),
                              frames=4, mode="mod", fps=8))
    assert len(base) == 4 and base == held


MOD_GOLDEN = (
    "ca7f1a6dbb939a4a7f1992cdf4abb4e9d845195dcb20b9ff40da3259da05fa49",
    "85f37c69ce32bcfcaa49c99aba9c4af7a6093ce6d4c9de90f99323aecf0ccb72",
    "096638844f7dfe1092fc6e6e0760576292b79f17320cee85a2cd0b71d4d3ce6f",
)


def test_mod_golden_small():
    frames = gif_frames(_img(), _preset(), frames=3, mode="mod")
    assert _hashes(frames) == list(MOD_GOLDEN)


def test_export_budget_ignores_mod_holds():
    from app.services.export_service import _list_budget_over

    p = _preset(liquid_hold=3.0)
    assert _list_budget_over(p, 1180, 1180, 850, 8, False, "mod") is False
    assert _list_budget_over(p, 1180, 1180, 850, 8, False, "both") is True


def _luma(arr: np.ndarray) -> np.ndarray:
    a = arr.astype(np.float32)
    return a[..., 0] * 0.299 + a[..., 1] * 0.587 + a[..., 2] * 0.114


def test_color_blend_clipping_documents_gamut_limit():
    # Saturated source over mid gray: chroma clips at 255, so the output
    # luma shifts (Photoshop Color behaves the same). Pinned as a limit.
    base = Image.new("RGB", (4, 4), (128, 128, 128))
    src = Image.new("RGB", (4, 4), (255, 0, 0))
    out = apply_color_blend(base, src, 100.0)
    assert out.getpixel((0, 0)) == (255, 52, 52)
    assert abs(float(_luma(np.asarray(out))[0, 0]) - 112.7) < 0.2


def test_color_blend_zero_is_identity():
    base = _img()
    src = Image.new("RGB", base.size, (255, 0, 0))
    assert apply_color_blend(base, src, 0.0) is base
    assert render(base, method="bayer4", palette_name="SLIME", color_blend=0.0).tobytes() == \
        render(base, method="bayer4", palette_name="SLIME").tobytes()


def test_color_blend_preserves_luma():
    # Mid gray base + source whose offsets stay inside 0-255 (no clip):
    # the Rec.601 luma of the output must equal the base luma.
    base = Image.new("RGB", (32, 32), (100, 100, 100))
    src = Image.new("RGB", (32, 32), (180, 20, 60))
    out = apply_color_blend(base, src, 100.0)
    assert np.max(np.abs(_luma(np.asarray(out)) - _luma(np.asarray(base)))) <= 1.0


def test_color_blend_gray_source_keeps_gray_base():
    base = Image.new("RGB", (32, 32), (128, 128, 128))
    src = Image.new("RGB", (32, 32), (90, 90, 90))
    out = apply_color_blend(base, src, 100.0)
    assert np.asarray(out).tolist() == np.asarray(base).tolist()


def test_color_blend_half_mixes_exactly():
    base = Image.new("RGB", (1, 1), (100, 150, 200))
    src = Image.new("RGB", (1, 1), (255, 0, 0))
    out = np.asarray(apply_color_blend(base, src, 50.0)).astype(int)[0, 0]
    yb = 0.299 * 100 + 0.587 * 150 + 0.114 * 200
    ys = 0.299 * 255
    tinted = np.clip(np.array([yb, yb, yb]) + np.array([255 - ys, -ys, -ys]), 0, 255)
    expected = np.clip(np.array([100, 150, 200]) * 0.5 + tinted * 0.5, 0, 255)
    assert np.max(np.abs(out - expected)) <= 1.5


def test_color_blend_accepts_l_and_mismatched_source():
    base = _img(32)
    src = Image.new("L", (16, 16), 128)
    out = apply_color_blend(base, src, 100.0)
    assert out.size == base.size and out.mode == "RGB"


def test_color_blend_ignores_non_finite_opacity():
    base = _img()
    src = Image.new("RGB", base.size, (255, 0, 0))
    assert apply_color_blend(base, src, float("nan")) is base
    assert apply_color_blend(base, src, float("inf")) is base


def test_color_blend_plumbing():
    assert "color_blend" in BASE_FIELDS
    assert "color_blend" in NON_SIZE_FIELDS
    spec = RenderSpec.from_preset(Preset(name="x", color_blend=25.0))
    assert spec.color_blend == 25.0


def test_metadata_roundtrip_keeps_new_fields():
    p = Preset(name="meta", mod_step=9.0, color_blend=55.0)
    q = preset_from_metadata({"params": p.meta()})
    assert q.mod_step == 9.0
    assert q.color_blend == 55.0


def test_metadata_without_new_keys_uses_defaults():
    q = preset_from_metadata({"params": {"method": "bayer4", "palette": "SLIME"}})
    assert q.mod_step == 6.0
    assert q.color_blend == 0.0
