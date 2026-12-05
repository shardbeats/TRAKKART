from __future__ import annotations


from PIL import Image


from app.presets import Preset


from app.vector import estimate_bytes, estimate_cells, raster_to_svg, render_cells, vector_bundle


"""Vector/SVG pins (vector, layers). (merged dic-2026, 0 tests removed)."""


# ---- from tests/test_vector.py: Vector SVG tests: RLE, grid, background, estimate. ----


def _img(size: int = 64) -> Image.Image:
    im = Image.new("RGB", (size, size), (200, 50, 90))
    px = im.load()
    for y in range(size):
        for x in range(size):
            px[x, y] = ((x * 5) % 256, (y * 5) % 256, 128)
    return im


def test_estimate_cells():
    assert estimate_cells(960, 960, 8) == (120, 120)
    assert estimate_cells(100, 100, 0) == (100, 100)
    assert estimate_bytes(120, 120) == 120 * 120 * 60


def test_rle_merges_runs():
    flat = Image.new("RGB", (8, 2), (255, 0, 0))
    svg = raster_to_svg(flat, 4)
    assert svg.startswith("<svg")
    assert svg.count("<rect") == 2  # one row = 1 rect
    assert 'fill="#ff0000"' in svg
    assert "crispEdges" in svg


def test_rle_respects_runs():
    im = Image.new("RGB", (4, 1))
    im.putdata([(255, 0, 0), (255, 0, 0), (0, 0, 255), (0, 0, 255)])
    svg = raster_to_svg(im, 10)
    assert svg.count("<rect") == 2
    assert 'width="20"' in svg


def test_background_rect():
    flat = Image.new("RGB", (2, 2), (1, 2, 3))
    svg = raster_to_svg(flat, 4, background=(255, 255, 255))
    assert 'width="100%"' in svg


def test_render_cells_size():
    out = render_cells(_img(), 16, 16, method="bayer4", palette_name="SLIME")
    assert out.size == (16, 16)


def test_vector_bundle_end_to_end(tmp_path):
    from app.exporter import export_bundle

    p = Preset(name="v", method="bayer4", palette="SLIME", vector_export=True, vector_cell=8)
    svg, cols, rows = vector_bundle(_img(), p)
    assert svg.startswith("<svg") and svg.endswith("</svg>")
    assert (cols, rows) == (8, 8)
    paths = export_bundle(_img(), tmp_path, base="vec", meta=p.meta(), vector_svg=svg)
    assert paths["vector"].exists()
    assert paths["vector"].stat().st_size > 100
    import json

    info = json.loads(paths["metadata"].read_text(encoding="utf-8"))
    assert "vector" in info and info["vector"]["bytes"] > 100
    assert info["params"]["vector_export"] is True


def test_vector_large_source_caps_grid_to_document():
    # 3000x4500 -> 9:16 cover used to be 2531x4500 (316x562 cells > cap)
    # even though the exported document is only 1688x3000.
    src = Image.new("RGB", (3000, 4500), (80, 40, 120))
    p = Preset(name="v", ratio="9:16", crop_mode="cover",
               canvas_w=1688, canvas_h=3000, export_size=3000,
               method="bayer4", palette="BW", vector_cell=8, vector_export=True)
    svg, cols, rows = vector_bundle(src, p)
    assert (cols, rows) == (210, 375)  # doc grid, not source scale
    assert cols * rows <= 160_000
    assert svg.startswith("<svg")


def test_capped_canvas_dims_keep_small_sources():
    from app.vector import capped_canvas_dims

    assert capped_canvas_dims(64, 64, 3000, 3000) == (64, 64)
    assert capped_canvas_dims(4000, 7111, 1688, 3000) == (1688, 3000)


def test_vector_invalid_cell_clamped():
    p = Preset(name="v", vector_cell=99)
    p.vector_cell = 99
    import pytest

    with pytest.raises(ValueError):
        p.validate()


# ---- from tests/test_svg_layers.py: Pins for v2.x #6: SVG color-region export (one layer per ink). ----


def _two_colors():
    im = Image.new("RGB", (16, 16))
    px = im.load()
    for y in range(16):
        for x in range(16):
            px[x, y] = (255, 0, 0) if x < 8 else (0, 0, 255)
    return im


def test_two_inks_two_layers_rect_count_kept():
    from app.vector import raster_to_svg

    svg = raster_to_svg(_two_colors(), 8)
    assert svg.startswith("<svg") and svg.endswith("</svg>")
    assert svg.count("<rect") == 32  # 16 rows x 2 runs (RLE unchanged)
    assert svg.count("<g ") == 2
    assert 'id="ink-FF0000"' in svg and 'id="ink-0000FF"' in svg


def test_rects_inherit_group_fill():
    from app.vector import raster_to_svg

    svg = raster_to_svg(_two_colors(), 8)
    assert svg.count('fill="#ff0000"') == 1  # group fill, not per-rect
    assert svg.count('fill="#0000ff"') == 1
    body = svg.split(">", 1)[1]
    assert body.count("<rect") == 32
    # layer order = first appearance (red row-start first)
    assert svg.index('id="ink-FF0000"') < svg.index('id="ink-0000FF"')


def test_ink_only_single_black_layer():
    from app.vector import raster_to_svg

    im = Image.new("RGB", (8, 4), (255, 255, 255))
    px = im.load()
    for y in range(4):
        for x in range(4):
            px[x, y] = (0, 0, 0)
    svg = raster_to_svg(im, 8, ink_only=True)
    assert "#000000" in svg
    assert svg.count("<rect") == 4  # ink only, no paper
    assert svg.count("<g ") == 1
    assert 'id="ink-000000"' in svg
    full = raster_to_svg(im, 8, ink_only=False)
    assert full.count("<rect") == 8
    assert full.count("<g ") == 2


def test_layered_deterministic_and_byte_sane():
    from app.vector import estimate_bytes, raster_to_svg

    a = raster_to_svg(_two_colors(), 8)
    b = raster_to_svg(_two_colors(), 8)
    assert a == b
    raw = len(a.encode("utf-8"))
    assert 0 < raw < estimate_bytes(16, 16)  # RLE + shared fills beat ~60B/cell
    # grouped shares fills: strictly smaller than one fill per rect
    assert raw < a.count("<rect") * 60


def test_background_stays_outside_layers():
    from app.vector import raster_to_svg

    svg = raster_to_svg(_two_colors(), 8, background=(255, 255, 255))
    assert svg.count("<rect") == 33  # bg full-bleed + 32 runs
    assert svg.index('width="100%"') < svg.index("<g ")


def test_vector_bundle_layers_integration():
    from app.presets import Preset
    from app.vector import vector_bundle

    im = Image.new("RGB", (64, 64), (255, 255, 255))
    px = im.load()
    for y in range(64):
        for x in range(64):
            px[x, y] = (0, 0, 0) if x < 32 else (255, 255, 255)
    p = Preset(name="t", method="bayer4", palette="BW", vector_cell=8)
    svg, cols, rows = vector_bundle(im, p)
    assert svg.startswith("<svg") and svg.endswith("</svg>")
    assert 1 <= svg.count("<g ") <= 2
    assert svg.count("<rect") >= 1
    assert cols >= 1 and rows >= 1
