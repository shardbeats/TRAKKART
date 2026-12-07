"""Delivery 1: `mod` animation mode + Color blend (2026-12-06)."""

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
