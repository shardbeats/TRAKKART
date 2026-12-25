"""Presets tests: roundtrip, bundled, validation, delete."""

from pathlib import Path

import pytest

from app.presets import (
    BUNDLED,
    Preset,
    delete_preset,
    ensure_bundled,
    list_presets,
    load_preset,
    save_preset,
)


@pytest.fixture
def pdir(tmp_path: Path) -> Path:
    d = tmp_path / "presets"
    d.mkdir()
    return d


def test_build_meta_is_preset_meta_source():
    from app.preset_meta import build_meta

    p = Preset(name="meta", method="floyd", palette="VAPOR",
               pixel_size=3, threshold=100, export_size=1080)
    assert p.meta() == build_meta(p)


def test_roundtrip(pdir: Path):
    p = Preset(name="My Test", method="floyd", palette="VAPOR", pixel_size=3, threshold=100)
    path = save_preset(p, pdir)
    assert path.exists()
    back = load_preset("My Test", pdir)
    assert back.to_dict() == p.to_dict()


def test_ensure_bundled_no_overwrite(pdir: Path):
    created = ensure_bundled(pdir)
    assert set(created) == set(BUNDLED.keys())
    # edit one and re-ensure: never overwrites
    custom = pdir / "SLIME_FS.json"
    custom.write_text('{"custom": true}', encoding="utf-8")
    assert ensure_bundled(pdir) == []
    assert custom.read_text(encoding="utf-8") == '{"custom": true}'


def test_delete(pdir: Path):
    save_preset(Preset(name="DeleteMe", method="bayer4"), pdir)
    assert "DeleteMe" in list_presets(pdir)
    assert delete_preset("DeleteMe", pdir) is True
    assert delete_preset("DeleteMe", pdir) is False


def test_validation_rejects():
    with pytest.raises(ValueError):
        Preset(name="x", method="nope").validate()
    with pytest.raises(ValueError):
        Preset(name="x", palette="NOPE").validate()
    with pytest.raises(ValueError):
        Preset(name="x", pixel_size=99).validate()
    with pytest.raises(ValueError):
        Preset(name="x", threshold=999).validate()
    with pytest.raises(ValueError):
        save_preset(Preset(name="   "), Path("/tmp"))
    with pytest.raises(FileNotFoundError):
        load_preset("nope-xyz", Path("/tmp/nope_trakkart_123"))


def test_bundled_all_valid():
    for name, params in BUNDLED.items():
        Preset(name=name, **params).validate()


def test_bundled_dissolve_presets():
    from app.presets import load_preset

    import tempfile
    from pathlib import Path

    with tempfile.TemporaryDirectory() as d:
        from app.presets import ensure_bundled

        ensure_bundled(Path(d))
        ash = load_preset("ASH_WIND", Path(d))
        dust = load_preset("DUST_RANDOM", Path(d))
        assert (ash.dissolve_mode, ash.dissolve_amount) == ("wind", 1.0)
        assert dust.dissolve_mode == "random"
        ash.validate()
        dust.validate()


def test_bundled_canvas_recipe():
    # R1: 9:16 + 1080x1920 + ~7.5s dissolve loop (Spotify Canvas shaped).
    import tempfile
    from pathlib import Path

    from app.gif import plan_dissolve

    with tempfile.TemporaryDirectory() as d:
        ensure_bundled(Path(d))
        p = load_preset("CANVAS_916", Path(d))
        p.validate()
        assert (p.ratio, p.export_size) == ("9:16", 1920)
        from app.canvas import doc_dimensions

        assert doc_dimensions(p.ratio, p.export_size, p.canvas_w, p.canvas_h) == (1080, 1920)
        assert (p.gif_mode, p.gif_frames, p.gif_fps) == ("dissolve", 64, 30)
        plan = plan_dissolve(p.gif_frames, 1, p.gif_fps, p.dissolve_hold, None)
        assert 3.0 <= plan["actual_s"] <= 7.9


def test_bundled_social_recipes():
    # R4: still-image delivery canvases resolve exact social dims.
    import tempfile
    from pathlib import Path

    with tempfile.TemporaryDirectory() as d:
        ensure_bundled(Path(d))
        from app.canvas import doc_dimensions

        for name, dims in (("YT_THUMB", (1280, 720)),
                           ("SQUARE_11", (1080, 1080)),
                           ("PORTRAIT_45", (1080, 1350))):
            p = load_preset(name, Path(d))
            p.validate()
            assert doc_dimensions(p.ratio, p.export_size, p.canvas_w, p.canvas_h) == dims


def test_roundtrip_extended_fields(pdir: Path):
    p = Preset(name="Full", method="bayer8", palette="EMBER", pixel_size=3, threshold=150,
               brightness=1.2, contrast=0.9, saturation=1.3,
               ratio="9:16", crop_mode="contain", focus_x=20, focus_y=80)
    back = load_preset(save_preset(p, pdir).stem, pdir)
    assert back.to_dict() == p.to_dict()
    assert back.meta()["ratio"] == "9:16"


def test_custom_canvas_validates_and_roundtrips(pdir: Path):
    p = Preset(name="Wide", ratio="custom", canvas_w=1920, canvas_h=800)
    p.validate()
    back = load_preset(save_preset(p, pdir).stem, pdir)
    assert (back.canvas_w, back.canvas_h) == (1920, 800)
    assert back.meta()["canvas"] == {"w": 1920, "h": 800}
    assert back.meta()["ratio"] == "custom"
    with pytest.raises(ValueError):
        Preset(name="x", ratio="custom").validate()  # custom requires concrete W/H
    with pytest.raises(ValueError):
        Preset(name="x", ratio="custom", canvas_w=1920, canvas_h=10).validate()


def test_old_json_without_canvas_migrates(pdir: Path):
    import json

    (pdir / "Legacy.json").write_text(
        json.dumps({"name": "Legacy", "method": "floyd", "ratio": "9:16",
                    "export_size": 3000}), encoding="utf-8")
    back = load_preset("Legacy", pdir)
    assert (back.canvas_w, back.canvas_h) == (1688, 3000)
    assert back.meta()["ratio"] == "9:16"


def test_old_format_loads_with_defaults(pdir: Path):
    import json

    (pdir / "Oldie.json").write_text(json.dumps({"name": "Oldie", "method": "floyd"}), encoding="utf-8")
    back = load_preset("Oldie", pdir)
    assert (back.palette, back.brightness, back.ratio) == ("SLIME", 1.0, "1:1")
    # v0.12 presets with title still load (field ignored, no crash)
    (pdir / "Withtitle.json").write_text(
        json.dumps({"name": "Withtitle", "method": "floyd", "title": "X", "title_position": "top"}),
        encoding="utf-8",
    )
    back2 = load_preset("Withtitle", pdir)
    assert back2.method == "floyd" and not hasattr(back2, "title")


def test_list_presets_missing_dir(tmp_path: Path):
    assert list_presets(tmp_path / "nodir") == []


def test_roundtrip_crop_zoom(pdir: Path):
    p = Preset(name="Zoomy", method="floyd", crop_zoom=2.5,
               ratio="9:16", focus_x=20, focus_y=80)
    back = load_preset(save_preset(p, pdir).stem, pdir)
    assert back.to_dict() == p.to_dict()
    assert back.meta()["zoom"] == 2.5


def test_old_preset_defaults_crop_zoom(pdir: Path):
    import json

    (pdir / "Nozoom.json").write_text(json.dumps({"name": "Nozoom", "method": "floyd"}), encoding="utf-8")
    assert load_preset("Nozoom", pdir).crop_zoom == 1.0


def test_validation_rejects_crop_zoom():
    with pytest.raises(ValueError):
        Preset(name="x", crop_zoom=9).validate()
    with pytest.raises(ValueError):
        Preset(name="x", crop_zoom=0.5).validate()


def test_validation_rejects_extended():
    with pytest.raises(ValueError):
        Preset(name="x", brightness=9).validate()
    with pytest.raises(ValueError):
        Preset(name="x", ratio="99:99").validate()
    with pytest.raises(ValueError):
        Preset(name="x", crop_mode="weird").validate()
    with pytest.raises(ValueError):
        Preset(name="x", focus_x=999).validate()
    with pytest.raises(ValueError):
        Preset(name="x", pre_blur=99).validate()
    with pytest.raises(ValueError):
        Preset(name="x", pre_sharpen=9).validate()
    with pytest.raises(ValueError):
        Preset(name="x", glow_radius=99).validate()
    with pytest.raises(ValueError):
        Preset(name="x", grain=101).validate()
    with pytest.raises(ValueError):
        Preset(name="x", scanlines=5).validate()
    with pytest.raises(ValueError):
        Preset(name="x", pre_hue=999).validate()
    with pytest.raises(ValueError):
        Preset(name="x", scanlines=5).validate()
    with pytest.raises(ValueError):
        Preset(name="x", pre_denoise=9).validate()
    with pytest.raises(ValueError):
        Preset(name="x", pre_smooth=99).validate()
    with pytest.raises(ValueError):
        Preset(name="x", vector_cell=3).validate()
    with pytest.raises(ValueError):
        Preset(name="x", glitch_chroma=99).validate()
    with pytest.raises(ValueError):
        Preset(name="x", glitch_slice_bands=5).validate()
    with pytest.raises(ValueError):
        Preset(name="x", glitch_slice_max=999).validate()
    with pytest.raises(ValueError):
        Preset(name="x", gif_frames=901).validate()
    with pytest.raises(ValueError):
        Preset(name="x", gif_fps=61).validate()
    with pytest.raises(ValueError):
        Preset(name="x", gif_mode="nope").validate()
    Preset(name="x", gif_frames=64, gif_fps=60).validate()  # new caps
    with pytest.raises(ValueError):
        Preset(name="x", replace_color="red").validate()
    with pytest.raises(ValueError):
        Preset(name="x", custom_palette=[[0, 0, 0]]).validate()
    with pytest.raises(ValueError):
        Preset(name="x", export_size=10).validate()
    with pytest.raises(ValueError):
        Preset(name="x", export_format="bmp").validate()
    with pytest.raises(ValueError):
        Preset(name="x", export_quality=0).validate()


def test_export_fields_roundtrip(pdir: Path):
    p = Preset(name="x", export_size=1080, export_format="jpg", export_quality=80)
    p.validate()
    save_preset(p, pdir)
    back = load_preset("x", pdir)
    assert (back.export_size, back.export_format, back.export_quality) == (1080, "jpg", 80)
    assert back.meta()["export"] == {"size": 1080, "format": "jpg", "quality": 80}


def test_safe_name_fallback(pdir: Path):
    path = save_preset(Preset(name="!!!", method="bayer4"), pdir)
    assert path.name == "preset.json"


def test_preset_from_metadata_maps_nested_params():
    import pytest

    from app.presets import preset_from_metadata

    raw = {"params": {"method": "halftone", "palette": "custom",
                      "custom_palette": [[10, 18, 12], [200, 30, 40]],
                      "threshold": 254, "pixel_size": 1,
                      "adjust": {"brightness": 0.98},
                      "glitch": {"mosh": 36.0, "mosh_mode": "chroma", "mosh_seed": 62},
                      "gif": {"export": False, "frames": 64, "mode": "mix",
                              "fps": 12, "pingpong": True, "motion_amount": 0.84}}}
    p = preset_from_metadata(raw, "pasted_demo")
    assert (p.method, p.threshold, p.mosh, p.mosh_mode) == ("halftone", 254, 36.0, "chroma")
    assert (p.gif_frames, p.gif_mode, p.gif_fps) == (64, "mix", 12)
    assert p.gif_pingpong is True and p.motion_amount == 0.84
    assert len(p.custom_palette or []) == 2
    p.validate()
    with pytest.raises(ValueError):
        preset_from_metadata({"no": "params"})


def test_metadata_roundtrip_keeps_pixel_recipe_fields():
    # Revision final: preset con no-defaults en cada campo pixel-afectante
    # -> meta -> preset_from_metadata -> campos iguales (sin caidas).
    from app.ascii import normalize_config
    from app.presets import Preset, preset_from_metadata

    p = Preset(name="recipe", method="stencil", serpentine=True, linear_light=True,
               grain=5.0, grain_shadows=0.5, detail=1.0, screen_angle=33.0,
               stencil={"k": 100, "grain": 2.0}, riso={"period": 6, "shift": 2},
               warp={"mode": "x"}, motif={"cells": 4},
               ascii=normalize_config({"columns": 80}),
               rosette="alt", cmyk_lpi=85, replace_color="#ff0000")
    p.validate()
    q = preset_from_metadata({"params": p.meta()})
    for f in ("serpentine", "linear_light", "grain", "grain_shadows", "detail",
              "screen_angle", "stencil", "riso", "warp", "motif", "ascii",
              "rosette", "cmyk_lpi", "replace_color"):
        assert getattr(q, f, None) == getattr(p, f, None), f


def test_safe_stem_single_home():
    from app.exporter import sanitize_base
    from app.names import safe_stem
    from app.palette_library import _safe_name as lib_name
    from app.presets import _safe_name as preset_name

    assert safe_stem("A B!", "preset") == preset_name("A B!") == "A B"
    assert lib_name("!!!") == "palette" and preset_name("") == "preset"
    assert sanitize_base("Mi Beat v2.0 (final)") == "Mi_Beat_v2_0_final"
    assert sanitize_base("../../evil") == "evil"


def test_windows_reserved_names_get_suffix():
    """CON/NUL/... cannot be file stems on Windows (extension included)."""
    from app.exporter import sanitize_base
    from app.names import is_reserved, safe_stem

    assert is_reserved("CON") and is_reserved("nul.") and is_reserved(" LPT9 ")
    assert not is_reserved("CONSOLE") and not is_reserved("COM10")
    for name in ("CON", "nul", "AUX", "PRN", "COM1", "LPT9"):
        assert safe_stem(name, "preset") == f"{name}_"
        assert sanitize_base(name) == f"{name}_"
    # The suffix must not undo the no-edge-underscore rule for normal names.
    assert sanitize_base("mix") == "mix"


def test_preset_schema_roundtrip():
    from app.presets import Preset, SCHEMA_VERSION
    d = Preset().to_dict()
    assert d["schema"] == SCHEMA_VERSION == 4
    assert Preset.from_dict(d).to_dict() == d  # idempotente


def test_preset_schema_legacy_migrates():
    from app.presets import Preset
    d = Preset().to_dict()
    d.pop("schema")
    d.pop("canvas_w")
    d.pop("canvas_h")
    p = Preset.from_dict(d)  # no eleva; canvas_w/h reconstruidos como hoy
    assert p.canvas_w > 0 and p.canvas_h > 0


def test_preset_schema_future_best_effort():
    from app.presets import Preset
    d = Preset().to_dict()
    d["schema"] = 99
    p = Preset.from_dict(d)  # carga lo conocido, no eleva
    p.validate()  # validate() manda: lo conocido sano -> sin error
    assert (p.method, p.palette) == (Preset().method, Preset().palette)


def test_linear_schema_v2_roundtrip():
    # P10: schema 2 lleva linear_light; legacy (v1, sin clave) -> False.
    from app.presets import SCHEMA_VERSION, Preset

    assert SCHEMA_VERSION == 4
    p = Preset(name="t", method="floyd", linear_light=True)
    p.validate()
    d = p.to_dict()
    assert d["schema"] == 4 and d["linear_light"] is True
    assert Preset.from_dict(d).linear_light is True
    legacy = dict(d)
    legacy["schema"] = 1
    del legacy["linear_light"]  # preset v1 sin la clave
    assert Preset.from_dict(legacy).linear_light is False


def test_grain_shadows_schema_v3_roundtrip():
    # Task 4: schema 3 lleva grain_shadows; legacy (v2, sin clave) -> 0.0.
    from app.presets import SCHEMA_VERSION, Preset

    assert SCHEMA_VERSION == 4
    p = Preset(name="t", method="bayer4", grain_shadows=-0.5)
    p.validate()
    d = p.to_dict()
    assert d["schema"] == 4 and d["grain_shadows"] == -0.5
    assert Preset.from_dict(d).grain_shadows == -0.5
    legacy = dict(d)
    legacy["schema"] = 2
    del legacy["grain_shadows"]  # preset v2 sin la clave
    assert Preset.from_dict(legacy).grain_shadows == 0.0


def test_schema_v4_mod_roundtrip():
    from app.presets import SCHEMA_VERSION, Preset

    assert SCHEMA_VERSION == 4
    p = Preset(name="t", mod={"routes": [
        {"source": "lfo1", "target": "grain", "depth": 25}]})
    d = p.to_dict()
    assert d["schema"] == 4
    assert d["mod"]["routes"][0]["depth"] == 25.0
    assert Preset.from_dict(d).mod == p.mod


def test_legacy_v3_without_mod_loads_none():
    from app.presets import Preset

    d = Preset(name="t").to_dict()
    d["schema"] = 3
    d.pop("mod")
    assert Preset.from_dict(d).mod is None


def test_garbage_mod_canonicalizes_to_none():
    from app.presets import Preset

    assert Preset(mod={"routes": [{"source": "nope",
                                   "target": "nope"}]}).mod is None
    assert Preset(mod={}).mod is None
    assert Preset.from_dict({"schema": 4, "name": "t",
                             "mod": "junk"}).mod is None


def _linear_gradient(size=64):
    from PIL import Image

    im = Image.new("RGB", (size, size))
    px = im.load()
    for y in range(size):
        for x in range(size):
            v = int(x / (size - 1) * 255)
            px[x, y] = (v, v // 2, 255 - v)
    return im


def test_linear_flag_reaches_render():
    # P10: preset con linear True -> render difiere; OFF == baseline.
    from app.pipeline import render_preset
    from app.presets import Preset

    img = _linear_gradient()
    base = render_preset(img, Preset(name="t", method="floyd", palette="SLIME",
                                     export_size=64))
    off = render_preset(img, Preset(name="t", method="floyd", palette="SLIME",
                                    export_size=64, linear_light=False))
    assert list(off.get_flattened_data()) == list(base.get_flattened_data())
    on = render_preset(img, Preset(name="t", method="floyd", palette="SLIME",
                                   export_size=64, linear_light=True))
    assert list(on.get_flattened_data()) != list(base.get_flattened_data())


def test_linear_cache_key_includes_flag(monkeypatch):
    # P10: cambiar el flag bustea la stage-cache (dos bases, no reuso).
    from PIL import Image

    from app import pipeline as _pl
    from app.presets import Preset
    from app.services import render_service as _rs
    calls = {"n": 0}
    orig = _pl.apply_method

    def counting(*a, **k):
        calls["n"] += 1
        return orig(*a, **k)

    monkeypatch.setattr(_pl, "apply_method", counting)
    _rs.clear_stage_cache()
    _rs._DOWNSCALE_CACHE.clear()
    img = Image.new("RGB", (96, 64), (120, 40, 200))
    _rs.render_preview_small(img, Preset(name="t", method="floyd"))
    _rs.render_preview_small(img, Preset(name="t", method="floyd", linear_light=True))
    assert calls["n"] == 2
