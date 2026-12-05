from PIL import Image


from app.canvas import (
    CROP_MODES,
    CUSTOM_RATIO,
    canvas_ratios,
    canvas_size_for,
    doc_dimensions,
    fit_contain,
    ratio_label,
    ratio_names,
    ratio_value,
    to_canvas,
)


from app.exporter import _main_dims


"""Canvas pins (canvas, unified docsize). (merged dic-2026, 0 tests removed)."""


# ---- from tests/test_canvas.py: Canvas tests: exact ratios, clamp, contain, fallbacks + free custom. ----


def _img(w: int = 400, h: int = 300) -> Image.Image:
    return Image.new("RGB", (w, h), (80, 40, 120))


def test_all_ratios_exact():
    assert set(ratio_names()) == {"1:1", "4:3", "3:2", "3:4", "4:5", "16:9", "9:16"}
    assert canvas_size_for("1:1", 3000) == (3000, 3000)
    assert canvas_size_for("16:9", 3000) == (3000, 1688)
    w, h = canvas_size_for("9:16", 3000)
    assert (w, h) == (1688, 3000)
    assert canvas_size_for("4:5", 960) == (768, 960)
    assert canvas_size_for("3:4", 3000) == (2250, 3000)


def test_cover_center_and_focus():
    out = to_canvas(_img(), ratio="1:1")
    assert out.size == (300, 300)
    out = to_canvas(_img(), ratio="16:9", fx=0, fy=0)
    assert out.size == (400, 225)


def test_cover_clamp_out_of_range():
    out = to_canvas(_img(), ratio="9:16", fx=999, fy=-99)
    assert out.size == (169, 300)  # 300*9/16 rounded
    assert out.size[0] > 0 and out.size[1] > 0


def test_fit_contain_square_passthrough():
    from PIL import Image

    sq = Image.new("RGB", (100, 100), (1, 2, 3))
    out = fit_contain(sq, "1:1")
    assert out.size == (100, 100)
    assert list(out.get_flattened_data()) == list(sq.get_flattened_data())


def test_contain_pads_without_cropping():
    out = fit_contain(_img(), "1:1")
    assert out.size == (400, 400)
    out = to_canvas(_img(), ratio="9:16", mode="contain")
    # Long side preserved: no longer pads a landscape photo up to 400x711.
    assert out.size == (225, 400)
    assert out.getpixel((112, 5)) == (0, 0, 0)  # top bar
    assert out.getpixel((112, 200)) == (80, 40, 120)


def test_contain_caps_working_canvas_to_document():
    # A landscape source into 9:16 used to become 3000x5333 (bars included).
    src = _img(3000, 2000)
    out = to_canvas(src, ratio="9:16", mode="contain", canvas_w=1688, canvas_h=3000)
    assert out.size == (1688, 3000)  # document long side, not source inflation
    # Extreme custom canvas: keep the doc, never a 240000x1920 sheet.
    out = to_canvas(_img(1080, 1920), ratio="custom", mode="contain",
                    canvas_w=8000, canvas_h=64)
    assert out.size == (8000, 64)


def test_cover_never_returns_zero_dimensions():
    # 1px sources + extreme custom ratio used to yield (1, 0) / (0, 1).
    out = to_canvas(_img(1, 1), ratio="custom", canvas_w=8000, canvas_h=64)
    assert out.width >= 1 and out.height >= 1
    out = to_canvas(_img(32, 32), ratio="custom", canvas_w=64, canvas_h=8000)
    assert out.width >= 1 and out.height >= 1


def test_invalid_ratio_and_mode_fallback():
    assert to_canvas(_img(), ratio="99:99").size == (300, 300)
    assert to_canvas(_img(), ratio="1:1", mode="weird").size == (300, 300)
    assert set(CROP_MODES) == {"cover", "contain", "stretch", "blur", "mirror"}


def test_stretch_honors_ratio_without_crop():
    out = to_canvas(_img(), ratio="9:16", mode="stretch")
    assert out.size[0] / out.size[1] == 9 / 16
    # Same magnitude as the source: long side preserved.
    assert max(out.size) == 400


def test_blur_fits_whole_image_without_bars():
    out = to_canvas(_img(), ratio="1:1", mode="blur")
    assert out.size == (400, 400)
    # No pure-black bars in the corners: the background is blur, not (0,0,0).
    assert out.getpixel((0, 0)) != (0, 0, 0)
    out169 = to_canvas(_img(), ratio="16:9", mode="blur")
    assert out169.size == (400, 225)


def test_mirror_fits_whole_image_with_reflected_bleed():
    import numpy as np

    out = to_canvas(_img(), ratio="1:1", mode="mirror")
    assert out.size == (400, 400)
    a = np.asarray(out)
    # Top/bottom bars are the fitted image reflected outward (bleed,
    # not black bars and not smear): row 0 mirrors fg row 100.
    assert np.array_equal(a[0, :], a[100, :])
    assert np.array_equal(a[-1, :], a[-101, :])
    assert tuple(out.getpixel((0, 0))) != (0, 0, 0)
    # Exact aspect: mirror is a no-op copy of the fitted frame.
    wide = to_canvas(_img(400, 300), ratio="4:3", mode="mirror")
    assert wide.size == (400, 300)
    assert list(wide.get_flattened_data()) == list(_img(400, 300).get_flattened_data())


def test_crop_zoom_one_matches_classic():
    a = to_canvas(_img(), ratio="9:16", fx=20, fy=80, zoom=1.0)
    b = to_canvas(_img(), ratio="9:16", fx=20, fy=80)
    assert a.size == b.size
    assert list(a.get_flattened_data()) == list(b.get_flattened_data())


def test_crop_zoom_tighter_same_ratio():
    out = to_canvas(_img(), ratio="1:1", zoom=2.0)
    assert out.size == (150, 150)
    assert out.size[0] / out.size[1] == 1.0


def test_custom_ratio_free_dimensions():
    # editor-style: custom = free W/H, no forced 1:1.
    assert CUSTOM_RATIO not in ratio_names()
    assert canvas_ratios() == ratio_names() + ["Custom"]
    assert ratio_label("custom") == "Custom"
    assert ratio_value("Custom") == "custom"
    assert ratio_value("16:9") == "16:9"
    assert doc_dimensions("custom", 3000, 1920, 800) == (1920, 800)
    assert doc_dimensions("1:1", 3000, 0, 0) == (3000, 3000)
    out = to_canvas(_img(), ratio="custom", canvas_w=1920, canvas_h=800)
    assert out.size == (400, 167)  # free aspect at the source scale
    out = to_canvas(_img(), ratio="custom", mode="contain", canvas_w=1920, canvas_h=800)
    assert out.size[0] / out.size[1] == 1920 / 800
    out = to_canvas(_img(), ratio="custom", mode="stretch", canvas_w=1920, canvas_h=800)
    assert (out.width, out.height) == (400, 167)
    out = to_canvas(_img(), ratio="custom", mode="blur", canvas_w=1920, canvas_h=800)
    assert (out.width, out.height) == (400, 167)
    # Without W/H, custom falls back to 1:1 (safe, never crashes).
    assert to_canvas(_img(), ratio="custom").size == (300, 300)


def test_crop_box_for_mirrors_crop_cover():
    from app.canvas import crop_box_for

    box = crop_box_for(400, 300, "1:1", 50, 50, 2.0)
    out = to_canvas(_img(), ratio="1:1", zoom=2.0)
    assert (box[2], box[3]) == out.size
    bx, by, bw, bh = box
    assert 0 <= bx <= 400 - bw and 0 <= by <= 300 - bh


def test_crop_zoom_reaches_corners_not_just_center():
    # fx/fy position the box under zoom: corners and edges, no recentering.
    from app.canvas import crop_box_for

    assert crop_box_for(400, 300, "1:1", 0, 0, 2.0)[:2] == (0, 0)
    bx, by, bw, bh = crop_box_for(400, 300, "1:1", 100, 100, 2.0)
    assert (bx, by) == (400 - bw, 300 - bh)
    mid = crop_box_for(400, 300, "1:1", 50, 50, 2.0)
    assert mid[0] == round((400 - mid[2]) / 2.0)
    # Dialog/pipeline parity: the framed area is what gets cropped.
    halves = Image.new("RGB", (400, 300), (200, 30, 30))
    halves.paste(Image.new("RGB", (200, 300), (30, 30, 200)), (200, 0))
    left = to_canvas(halves, ratio="1:1", fx=0, fy=50, zoom=2.0)
    right = to_canvas(halves, ratio="1:1", fx=100, fy=50, zoom=2.0)
    assert list(left.get_flattened_data()) != list(right.get_flattened_data())


def test_output_budget_flags_only_large_documents():
    from app.canvas import (OUTPUT_MP_BUDGET, output_budget_note,
                            output_megapixels)

    assert OUTPUT_MP_BUDGET == 36
    assert output_megapixels(3000, 3000) == 9.0
    assert output_megapixels(0, 0) == 0.0
    assert output_budget_note(3000, 3000) is None
    note = output_budget_note(8000, 8000)
    assert note is not None and "64 MP" in note and "36 MP" in note


def test_tiny_stretch_keeps_hard_source_colors():
    # A 4px checkerboard stretched no longer blends into intermediate hues.
    src = Image.new("RGB", (4, 4))
    for x in range(4):
        for y in range(4):
            red = (255, 0, 0) if (x + y) % 2 == 0 else (0, 0, 255)
            src.putpixel((x, y), red)
    out = to_canvas(src, ratio="9:16", mode="stretch")
    assert out.size == (2, 4)
    assert set(out.get_flattened_data()) <= {(255, 0, 0), (0, 0, 255)}


def test_tiny_blur_radius_keeps_the_backdrop_readable():
    # Old 8px floor smeared a 16x9 canvas into one purple; radius scales now.
    src = Image.new("RGB", (16, 16), (200, 30, 30))
    src.paste(Image.new("RGB", (8, 16), (30, 30, 200)), (8, 0))
    out = to_canvas(src, ratio="16:9", mode="blur")
    w, h = out.size
    left = out.getpixel((0, h // 2))
    right = out.getpixel((w - 1, h // 2))
    assert left[0] > left[2]  # red half survives behind the foreground
    assert right[2] > right[0]


# ---- from tests/test_docsize_unified.py: R0 Task 1 pinnes: doc-size unification pins (RED antes de mover codigo). ----


def test_main_dims_agrees_with_doc_dimensions_1_1():
    assert doc_dimensions("1:1", 1080) == (1080, 1080)
    assert _main_dims({"ratio": "1:1"}, 1080) == (1080, 1080)
    assert _main_dims({"ratio": "1:1"}, 1080) == doc_dimensions("1:1", 1080)


def test_custom_non_square_keeps_wh():
    assert doc_dimensions("custom", 3000, 1080, 720) == (1080, 720)
    assert _main_dims({"ratio": "custom", "canvas": {"w": 1080, "h": 720}}, 3000) == (1080, 720)


def test_unknown_ratio_fallback_agrees():
    assert doc_dimensions("bogus", 1080) == _main_dims({"ratio": "bogus"}, 1080)


def test_legacy_916_rounding_unchanged():
    # Redondeo legacy intacto: NO "arreglarlo" (1688*16 != 3000*9 a proposito).
    assert canvas_size_for("9:16", 3000) == (1688, 3000)
    assert doc_dimensions("9:16", 3000) == (1688, 3000)
    assert _main_dims({"ratio": "9:16"}, 3000) == (1688, 3000)


def test_export_size_derived_invariant(window):
    for spn in (window.spn_canvas_w, window.spn_canvas_h):
        spn.blockSignals(True)
        spn.setValue(1080)
        spn.blockSignals(False)
    from app.ui import params_controller as par

    p = par.build_params(window)
    assert (p.canvas_w, p.canvas_h) == (1080, 1080)
    assert p.export_size == max(p.canvas_w, p.canvas_h) == 1080


def test_vector_triple_clone_agrees(window):
    from app.mcp import _vector_cells
    from app.ui import export_flow as flow
    from app.vector import vector_bundle

    from app.presets import Preset

    preset = Preset(name="pin", ratio="1:1", canvas_w=256, canvas_h=256,
                    export_size=256, vector_cell=8)
    img = Image.new("RGB", (256, 256), (120, 40, 80))
    window.src = img.copy()
    _, cols, rows = vector_bundle(img, preset)
    assert (cols, rows) == flow.estimate_vector_cells(window, preset) == _vector_cells(preset, 256, 256)
