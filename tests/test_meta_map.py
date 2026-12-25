"""META_MAP coverage pin (cleanup Task 12): every FIELDS key mapped or exempt.

`preset_from_metadata` is driven by `META_MAP` rows
`(preset_key, section, key, default)`; keys needing call-site
normalization (validation, nested fallbacks, str-or/bool wrappers)
or absent from metadata live in `META_EXEMPT` with a comment.
"""

from __future__ import annotations


def test_every_field_mapped_or_exempt():
    from app.preset_schema import FIELDS
    from app.preset_store import META_EXEMPT, META_MAP

    rows = {r[0] for r in META_MAP}
    missing = [f.name for f in FIELDS if f.name not in rows and f.name not in META_EXEMPT]
    assert missing == []


def test_row_shape():
    from app.preset_store import META_MAP

    for row in META_MAP:
        assert len(row) == 4
        key, section, mkey, _default = row
        assert isinstance(key, str) and isinstance(section, str) and isinstance(mkey, str)


def test_metadata_module_is_reexported_from_store_and_facade():
    import app.preset_metadata as pm
    import app.preset_store as ps
    import app.presets as facade

    assert ps.META_MAP is pm.META_MAP
    assert ps.META_EXEMPT is pm.META_EXEMPT
    assert ps.preset_from_metadata is pm.preset_from_metadata
    assert facade.preset_from_metadata is pm.preset_from_metadata


def test_metadata_sections_land_on_preset():
    from app.preset_store import preset_from_metadata

    data = {
        "params": {
            "method": "bayer8",
            "pixel_size": 4,
            "palette": "SLIME",
            "adjust": {"brightness": 2.0},
            "liquids": {"goo": 0.5},
            "glitch": {"chroma": 7},
        }
    }
    p = preset_from_metadata(data, name="t")
    assert p.pixel_size == 4
    assert p.brightness == 2.0
    assert p.pre_goo == 0.5
    assert p.glitch_chroma == 7
    assert p.method == "bayer8"
