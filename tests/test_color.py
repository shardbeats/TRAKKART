from __future__ import annotations


import pytest


from PIL import Image


from app.adjust import Adjust, apply_adjust


from app.grade import fade, gradient_map, posterize, split_tone


import json


"""Color/grade pins (adjust, grade, gradient map, access, pro). (merged dic-2026, 0 tests removed)."""


# ---- from tests/test_adjust.py: Tests adjust: identity, real changes, validation. ----


def _img_adjust() -> Image.Image:
    return Image.new("RGB", (32, 32), (100, 120, 140))


def test_identity_returns_same_pixels():
    assert list(apply_adjust(_img_adjust(), Adjust()).get_flattened_data()) == list(_img_adjust().get_flattened_data())
    assert list(apply_adjust(_img_adjust(), None).get_flattened_data()) == list(_img_adjust().get_flattened_data())


def test_brightness_changes_output():
    out = apply_adjust(_img_adjust(), Adjust(brightness=1.5))
    assert list(out.get_flattened_data()) != list(_img_adjust().get_flattened_data())


def test_contrast_and_saturation():
    assert apply_adjust(_img_adjust(), {"contrast": 1.4}).size == (32, 32)
    assert apply_adjust(_img_adjust(), {"saturation": 0.0}).size == (32, 32)


def test_validation_rejects():
    with pytest.raises(ValueError):
        Adjust(brightness=99).validate()
    with pytest.raises(ValueError):
        Adjust.from_dict({"saturation": -1})


def test_adjust_roundtrip_dict():
    a = Adjust(brightness=1.2, contrast=0.8, saturation=1.5)
    assert Adjust.from_dict(a.to_dict()).to_dict() == a.to_dict()


# ---- from tests/test_grade.py: Tests grade pack: duotone, posterize, split-tone, fade. ----


def _img_grade(size: int = 32) -> Image.Image:
    im = Image.new("RGB", (size, size))
    px = im.load()
    for y in range(size):
        for x in range(size):
            px[x, y] = ((x * 8) % 256, (y * 8) % 256, 128)
    return im


def _flat_grade(im: Image.Image) -> list:
    return list(im.get_flattened_data())


def test_duotone_identity_and_maps_ends():
    assert _flat_grade(gradient_map(_img_grade())) == _flat_grade(_img_grade())
    assert _flat_grade(gradient_map(_img_grade(), color_dark="#000000")) == _flat_grade(_img_grade())
    out = gradient_map(_img_grade(), "#000000", "#ffffff")
    assert out.size == (32, 32)
    # Pure black maps to dark, pure white to light.
    assert _flat_grade(gradient_map(Image.new("RGB", (4, 4), (0, 0, 0)), "#112233", "#aabbcc")) == [(17, 34, 51)] * 16
    assert _flat_grade(gradient_map(Image.new("RGB", (4, 4), (255, 255, 255)), "#112233", "#aabbcc")) == [(170, 187, 204)] * 16
    assert _flat_grade(out) != _flat_grade(_img_grade())


def test_posterize_identity_and_levels():
    assert _flat_grade(posterize(_img_grade())) == _flat_grade(_img_grade())
    assert _flat_grade(posterize(_img_grade(), levels=1)) == _flat_grade(_img_grade())
    out = posterize(_img_grade(), levels=2)
    assert out.size == (32, 32)
    assert _flat_grade(out) != _flat_grade(_img_grade())
    assert set(out.get_flattened_data()) == {(0, 0, 255), (0, 255, 255),
                                             (255, 0, 255), (255, 255, 255)}


def test_split_tone_and_fade():
    assert _flat_grade(split_tone(_img_grade())) == _flat_grade(_img_grade())
    assert _flat_grade(fade(_img_grade())) == _flat_grade(_img_grade())
    assert _flat_grade(split_tone(_img_grade(), 50)) != _flat_grade(_img_grade())
    assert _flat_grade(fade(_img_grade(), 50)) != _flat_grade(_img_grade())
    # Fade only lifts (never darkens).
    import numpy as np

    a = np.array(_img_grade(), dtype=np.int16)
    b = np.array(fade(_img_grade(), 100), dtype=np.int16)
    assert bool((b >= a).all())


# ---- from tests/test_gradient_map.py: Pins for v2.x #4: multi-stop gradient-map FX (GRADE, post-dither stack). ----


def _img_gradient_map():
    im = Image.new("RGB", (48, 48))
    px = im.load()
    for y in range(48):
        for x in range(48):
            px[x, y] = ((x * 5) % 256, (y * 5) % 256, ((x + y) * 3) % 256)
    return im


def _flat_gradient_map(im):
    return list(im.get_flattened_data())


def test_off_is_identity():
    from app.grade import gradient_stops

    im = _img_gradient_map()
    for stops in (None, [], [(50.0, "#FF0000")], [(10.0, "junk"), (20.0, "")],
                  "not-a-list"):
        assert gradient_stops(im, stops) is im


def test_deterministic():
    from app.grade import gradient_stops

    im = _img_gradient_map()
    stops = [(0.0, "#000000"), (45.0, "#7A1F00"), (100.0, "#FFE9C4")]
    assert _flat_gradient_map(gradient_stops(im, stops)) == _flat_gradient_map(gradient_stops(im, stops))


def test_two_stop_bw_matches_luminance():
    from app.grade import gradient_stops

    stops = [(0.0, "#000000"), (100.0, "#FFFFFF")]
    black = gradient_stops(Image.new("RGB", (4, 4), (0, 0, 0)), stops)
    white = gradient_stops(Image.new("RGB", (4, 4), (255, 255, 255)), stops)
    mid = gradient_stops(Image.new("RGB", (4, 4), (128, 128, 128)), stops)
    assert black.load()[0, 0] == (0, 0, 0)
    assert white.load()[0, 0] == (255, 255, 255)
    assert all(abs(v - 128) <= 2 for v in mid.load()[0, 0])


def test_mid_stop_hits_its_ink():
    from app.grade import gradient_stops

    stops = [(0.0, "#000000"), (50.0, "#FF0000"), (100.0, "#FFFFFF")]
    mid = gradient_stops(Image.new("RGB", (4, 4), (128, 128, 128)), stops)
    r, g, b = mid.load()[0, 0]
    assert abs(r - 255) <= 3 and g <= 3 and b <= 3


def test_normalize_sorts_clamps_and_dedups():
    from app.grade import normalize_stops

    pts = normalize_stops([(80.0, "#FFFFFF"), (-5.0, "#000000"),
                           (80.0, "#FF0000"), (50.0, "junk"), (None, None)])
    assert pts == [(0.0, (0, 0, 0)), (80.0, (255, 0, 0))]
    assert normalize_stops(None) == []


def test_legacy_preset_renders_byte_identical():
    from app.pipeline import RenderSpec, render_spec

    im = _img_gradient_map()
    base = dict(method="bayer4", palette_name="SLIME", grain=20.0, vignette=30.0)
    assert _flat_gradient_map(render_spec(im, RenderSpec(**base))) == _flat_gradient_map(
        render_spec(im, RenderSpec(**base, gradient_stops=None)))


def test_stack_on_changes_output_and_order_matters():
    from app.pipeline import RenderSpec, render_spec

    im = _img_gradient_map()
    stops = [(0.0, "#000000"), (50.0, "#E8641B"), (100.0, "#FFE9C4")]
    off = render_spec(im, RenderSpec(method="bayer4", palette_name="SLIME",
                                     gradient_stops=None))
    on = render_spec(im, RenderSpec(method="bayer4", palette_name="SLIME",
                                    gradient_stops=stops))
    assert _flat_gradient_map(on) != _flat_gradient_map(off)
    a = render_spec(im, RenderSpec(method="bayer4", palette_name="SLIME",
                                   gradient_stops=stops, grain=40.0,
                                   fx_stack=[{"id": "gradient_map", "enabled": True},
                                             {"id": "grain", "enabled": True}]))
    b = render_spec(im, RenderSpec(method="bayer4", palette_name="SLIME",
                                   gradient_stops=stops, grain=40.0,
                                   fx_stack=[{"id": "grain", "enabled": True},
                                             {"id": "gradient_map", "enabled": True}]))
    assert _flat_gradient_map(a) != _flat_gradient_map(b)


def test_preset_roundtrip_keeps_stops():
    from app.presets import Preset

    stops = [[0.0, "#000000"], [50.0, "#E8641B"], [100.0, "#FFE9C4"]]
    p = Preset(name="g", gradient_stops=stops)
    p.validate()
    q = Preset.from_dict(p.to_dict())
    assert q.gradient_stops == stops
    assert q.meta()["grade"]["gradient_map"] == stops


# ---- from tests/test_color_access.py: v1.9 Fase C: color confidence (daltonism, WCAG contrast, Lospec import). ----


def _img_color_access(w=64, h=64):
    im = Image.new("RGB", (w, h))
    px = im.load()
    for y in range(h):
        for x in range(w):
            px[x, y] = ((x * 4) % 256, (y * 4) % 256, 140)
    return im


def test_cvd_kinds_and_deterministic():
    from app.color_access import CVD_KINDS, simulate_cvd

    assert set(CVD_KINDS) == {"protan", "deutan", "tritan"}
    for kind in CVD_KINDS:
        a = simulate_cvd(_img_color_access(), kind)
        b = simulate_cvd(_img_color_access(), kind)
        assert list(a.get_flattened_data()) == list(b.get_flattened_data())
        assert a.size == _img_color_access().size and a.mode == "RGB"


def test_cvd_kinds_differ_and_not_identity():
    from app.color_access import simulate_cvd

    outs = [list(simulate_cvd(_img_color_access(), k).get_flattened_data())
            for k in ("protan", "deutan", "tritan")]
    assert len({str(o) for o in outs}) == 3  # three distinct simulations
    assert outs[0] != list(_img_color_access().get_flattened_data())


def test_cvd_red_anchor_per_kind():
    from app.color_access import simulate_cvd

    red = Image.new("RGB", (4, 4), (255, 0, 0))
    # Viénot-style matrices: red collapses toward yellow-olive (protan/
    # deutan) but stays red under tritan (blue-axis only).
    assert simulate_cvd(red, "protan").getpixel((0, 0)) == (144, 142, 0)
    assert simulate_cvd(red, "deutan").getpixel((0, 0)) == (159, 178, 0)
    assert simulate_cvd(red, "tritan").getpixel((0, 0)) == (242, 0, 0)


def test_cvd_off_and_unknown():
    from app.color_access import simulate_cvd

    import pytest

    for off in ("off", "none", ""):
        out = simulate_cvd(_img_color_access(), off)
        assert list(out.get_flattened_data()) == list(_img_color_access().get_flattened_data())
        assert out is not _img_color_access()  # display copy, doc untouched
    with pytest.raises(ValueError):
        simulate_cvd(_img_color_access(), "xray")


def test_contrast_black_white_21_and_same_1():
    from app.color_access import contrast_ratio

    assert contrast_ratio((0, 0, 0), (255, 255, 255)) == 21.0
    assert contrast_ratio((120, 120, 120), (120, 120, 120)) == 1.0
    # Order-independent.
    assert (contrast_ratio((0, 0, 0), (200, 30, 30))
            == contrast_ratio((200, 30, 30), (0, 0, 0)))


def test_accessibility_report_ok_and_low():
    from app.color_access import accessibility_report

    ok = accessibility_report([(0, 0, 0), (255, 255, 255)])
    assert ok["min_ratio"] == 21.0
    assert ok["low_pairs"] == [] and not ok["bw_collapse"]
    assert ok["message"].startswith("contrast ok")
    # Two near-identical darks: low contrast + BW-collapse.
    bad = accessibility_report([(10, 10, 10), (16, 16, 16)])
    assert bad["min_ratio"] < 1.5
    assert len(bad["low_pairs"]) == 1 and bad["bw_collapse"]
    assert "BW-collapse" in bad["message"]
    # Dark gray vs black: low but not collapsed.
    mid = accessibility_report([(0, 0, 0), (80, 80, 80)])
    assert 1.5 <= mid["min_ratio"] < 3.0
    assert len(mid["low_pairs"]) == 1 and not mid["bw_collapse"]


def test_accessibility_report_edge_cases():
    from app.color_access import accessibility_report

    assert accessibility_report([])["message"].startswith("need 2+")
    assert accessibility_report([(1, 2, 3)])["min_ratio"] == 0.0
    # Three inks: only adjacent pairs are checked.
    rep = accessibility_report([(0, 0, 0), (255, 255, 255), (250, 250, 250)])
    assert [p[:2] for p in rep["low_pairs"]] == [(1, 2)]
    assert rep["bw_collapse"]


def test_parse_hex_txt_roundtrip_and_junk():
    from app.color_access import parse_hex, parse_txt

    name, colors = parse_hex("#FF0000\n00FF00\n#0000FF\n", "t")
    assert (name, colors) == ("t", [(255, 0, 0), (0, 255, 0), (0, 0, 255)])
    assert parse_txt("ff0000\n00ff00\n0000ff\n", "u")[1] == colors
    # Junk lines skipped, dupes dropped, 3-digit expanded.
    _, colors = parse_hex("\n; comment\n#F00\nnot a color\n#F00\n#0000FF\n", "t")
    assert colors == [(255, 0, 0), (0, 0, 255)]
    import pytest

    with pytest.raises(ValueError):
        parse_hex("#FF0000\n", "t")  # single color: nothing to dither with
    with pytest.raises(ValueError):
        parse_hex("no colors here\n", "t")


def test_parse_pal_jasc_and_bad_header():
    from app.color_access import parse_pal

    name, colors = parse_pal(
        "JASC-PAL\n0100\n3\n255 0 0\n0 255 0\n0 0 255\n", "t")
    assert (name, colors) == ("t", [(255, 0, 0), (0, 255, 0), (0, 0, 255)])
    import pytest

    with pytest.raises(ValueError):
        parse_pal("RIFF....PAL data\n", "t")
    with pytest.raises(ValueError):
        parse_pal("JASC-PAL\n0100\n1\n255 0 0\n", "t")


def test_parse_palette_text_dispatch_and_truncate():
    from app.color_access import parse_palette_text

    n, c = parse_palette_text("GIMP Palette\nName: X\n255 0 0\n0 255 0\n", "gpl")
    assert (n, c) == ("X", [(255, 0, 0), (0, 255, 0)])
    n, c = parse_palette_text(
        json.dumps({"name": "J", "colors": [[1, 2, 3], [4, 5, 6]]}), "json")
    assert (n, c) == ("J", [(1, 2, 3), (4, 5, 6)])
    big = "\n".join(f"{i:02X}0000" for i in range(1, 25))
    _, c = parse_palette_text(big, "hex", name="big")
    assert len(c) == 16  # deterministic truncate to engine cap
    import pytest

    with pytest.raises(ValueError):
        parse_palette_text("whatever", "bmp")


def test_parse_palette_path_all_suffixes(tmp_path):
    from app.palette_library import parse_palette_path

    cases = {
        "a.json": json.dumps({"name": "J", "colors": [[1, 2, 3], [200, 200, 200]]}),
        "b.gpl": "GIMP Palette\nName: G\n10 20 30\n200 200 200\n",
        "c.hex": "#0A141E\n#C8C8C8\n",
        "d.txt": "0A141E\nC8C8C8\n",
        "e.pal": "JASC-PAL\n0100\n2\n10 20 30\n200 200 200\n",
    }
    expected = {
        "a.json": [(1, 2, 3), (200, 200, 200)],
        "b.gpl": [(10, 20, 30), (200, 200, 200)],
        "c.hex": [(10, 20, 30), (200, 200, 200)],
        "d.txt": [(10, 20, 30), (200, 200, 200)],
        "e.pal": [(10, 20, 30), (200, 200, 200)],
    }
    for fname, text in cases.items():
        p = tmp_path / fname
        p.write_text(text, encoding="utf-8")
        _, colors = parse_palette_path(p)
        assert colors == expected[fname], fname


def test_curated_pack_size_and_valid():
    from pathlib import Path

    from app.fx import normalize_custom_palette

    files = sorted(Path("palettes").glob("*.json"))
    assert len(files) >= 20  # ~20 dither-friendly ramps ship offline
    for f in files:
        raw = json.loads(f.read_text(encoding="utf-8"))
        colors = raw.get("colors", raw) if isinstance(raw, dict) else raw
        assert normalize_custom_palette([list(c) for c in colors]) is not None, f


def test_curated_ramps_read_dark_to_light():
    from pathlib import Path

    from app.color_access import relative_luminance

    for f in sorted(Path("palettes").glob("*.json")):
        raw = json.loads(f.read_text(encoding="utf-8"))
        colors = raw.get("colors", raw) if isinstance(raw, dict) else raw
        lums = [relative_luminance(c) for c in colors]
        assert lums == sorted(lums), f"{f.stem} should read dark -> light"


# ---- from tests/test_color_pro.py: v1.1 Color Pro: extract, depth, SOURCE, mid/high, GPL, locks. ----


def _img_half():
    im = Image.new("RGB", (64, 32))
    px = im.load()
    for y in range(32):
        for x in range(64):
            px[x, y] = (255, 0, 0) if x < 32 else (0, 0, 255)
    return im


def test_extract_two_colors():
    from app.palette_extract import extract_palette

    colors = extract_palette(_img_half(), 2)
    assert len(colors) == 2
    assert set(colors) == {(255, 0, 0), (0, 0, 255)}


def test_extract_deterministic_and_sorted():
    from app.palette_extract import extract_palette

    a = extract_palette(_img_half(), 4)
    b = extract_palette(_img_half(), 4)
    assert a == b
    # dark -> light: blue first
    assert a[0] == (0, 0, 255)


def test_source_mode_renders():
    from app.pipeline import RenderSpec, render_spec

    spec = RenderSpec(method="bayer4", palette_name="SOURCE", palette_depth=2)
    out = render_spec(_img_half(), spec)
    assert out.size == (32, 32)


def test_depth_truncates_named_palette():
    from app.render_params import apply_palette_depth

    pal = [(0, 0, 0), (85, 85, 85), (170, 170, 170), (255, 255, 255)]
    assert apply_palette_depth(pal, 0) == pal
    assert len(apply_palette_depth(pal, 2)) == 2
    assert apply_palette_depth(pal, 2)[0] == (0, 0, 0)
    assert apply_palette_depth(pal, 2)[-1] == (255, 255, 255)


def test_mid_high_identity_and_effect():
    from app.adjust import Adjust, apply_adjust

    gray = Image.new("RGB", (32, 32), (100, 120, 140))
    assert apply_adjust(gray, Adjust()).size == gray.size
    out = apply_adjust(gray, Adjust(midtones=1.5))
    assert list(out.get_flattened_data()) != list(gray.get_flattened_data())
    bright = Image.new("RGB", (32, 32), (200, 210, 220))
    out2 = apply_adjust(bright, {"highlights": 50})
    assert list(out2.get_flattened_data()) != list(bright.get_flattened_data())


def test_gpl_roundtrip(tmp_path):
    from app.palette_library import parse_gpl, to_gpl

    gpl = to_gpl("test", [(255, 0, 0), (0, 0, 255)])
    name, colors = parse_gpl(gpl)
    assert name == "test"
    assert colors == [(255, 0, 0), (0, 0, 255)]


def test_old_preset_still_loads():
    from app.presets import Preset

    p = Preset.from_dict({"name": "old", "method": "bayer4", "palette": "SLIME"})
    assert p.midtones == 1.0 and p.highlights == 0.0 and p.palette_depth == 0
    assert p.adjust().midtones == 1.0
    assert p.to_render_kwargs()["palette_depth"] == 0
