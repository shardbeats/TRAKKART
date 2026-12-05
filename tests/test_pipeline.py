from PIL import Image


from app.adjust import Adjust


from app.pipeline import meta_dict, render


"""Core pipeline pins (pipeline, preset fuzz). (merged dic-2026, 0 tests removed)."""


# ---- from tests/test_pipeline.py: Tests pipeline: full render + meta_dict. ----


def _img_pipeline() -> Image.Image:
    return Image.new("RGB", (64, 64), (90, 60, 120))


def test_render_full_pipeline():
    out = render(
        _img_pipeline(), method="bayer4", palette_name="SLIME", threshold=128,
        pixel_size=2, adjust=Adjust(brightness=1.2),
    )
    assert out.size == (64, 64)


def test_render_without_title_and_adjust():
    out = render(_img_pipeline(), method="floyd", palette_name="BW")
    assert out.size == (64, 64)


def test_render_with_ratio():
    out = render(Image.new("RGB", (400, 300), (10, 20, 30)), ratio="9:16", crop_mode="cover")
    assert abs(out.size[0] / out.size[1] - 9 / 16) < 0.02


def test_render_with_replace_and_custom_palette():
    out = render(
        _img_pipeline(), method="bayer4",
        custom_palette=[[0, 0, 0], [255, 255, 255], [255, 0, 0]],
        replace_color="#112233",
    )
    assert out.size == (64, 64)
    assert set(out.get_flattened_data()) <= {(0, 0, 0), (255, 255, 255), (255, 0, 0), (17, 34, 51)}


def test_render_with_post_fx_runs():
    out = render(
        _img_pipeline(), method="bayer8", scanlines=4, glow_intensity=40, glow_radius=4,
        grain=6, vignette=20, pre_blur=1.0, pre_sharpen=1,
    )
    assert out.size == (64, 64)
    m = meta_dict("floyd", "VAPOR", 128, 2, Adjust())
    assert m["method"] == "floyd"
    assert m["adjust"]["brightness"] == 1.0
    assert "title" not in m


def test_render_with_glitch():
    out = render(_img_pipeline(), method="bayer4", glitch_chroma=4, glitch_slice_bands=4, glitch_slice_max=8)
    assert out.size == (64, 64)
    plain = render(_img_pipeline(), method="bayer4")
    assert list(out.get_flattened_data()) != list(plain.get_flattened_data())


def test_render_with_grade_and_texture():
    from app.presets import Preset

    p = Preset(
        name="t", method="bayer4", palette="SLIME",
        duotone_dark="#101020", duotone_light="#f0e0c0", duotone_mid=50.0,
        posterize=4, split_tone=30.0, fade=10.0, glow_radius=8.0,
        glow_intensity=20.0, glow_threshold=200,
        halftone=6, halftone_shape="dots", dust=10.0, vignette=20.0,
        scanlines=4, grille=3, border=4, border_color="#ffffff", letterbox=10,
        pixelsort=100, wave=4, mosh=20.0,
    )
    p.validate()
    out = render(_img_pipeline(), **p.to_render_kwargs())
    assert out.size == (64 + 8, 64 + 8)  # 4px border per side
    plain = render(_img_pipeline(), method="bayer4", palette_name="SLIME")
    assert list(out.get_flattened_data()) != list(plain.get_flattened_data())


# ---- from tests/test_preset_fuzz.py: Preset fuzzer pins (v2.x #10): deterministic seeds, crash-freedom. ----


def _img_preset_fuzz():
    im = Image.new("RGB", (64, 64))
    px = im.load()
    for y in range(64):
        for x in range(64):
            px[x, y] = ((x * 4) % 256, (y * 4) % 256, (x + y) % 256)
    return im


def test_fuzz_deterministic():
    import sys
    from pathlib import Path

    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
    from fuzz_presets import mutate

    p1, m1 = mutate(7, 3)
    p2, m2 = mutate(7, 3)
    assert m1 == m2 and p1 == p2


def test_fuzz_mutated_presets_validate_and_render():
    import sys
    from pathlib import Path

    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
    from fuzz_presets import run_case

    img = _img_preset_fuzz()
    for seed in (7, 99, 1234):
        for case in range(4):
            try:
                run_case(seed, case, img)
            except ValueError:
                pass
