from PIL import Image


from app.canvas import (
    canvas_size_for,
    exact_canvas_size_for,
    is_exact_ratio,
    snap_to_exact_ratio,
)


import numpy as np


"""Export size/format pins (print, social, spotify, sp404, separations). (merged dic-2026, 0 tests removed)."""


# ---- from tests/test_print.py: v1.9 Fase B: print-shop (rosettes, LPI tied to DPI, trap, mirror). ----


def _img_print(w=64, h=64):
    im = Image.new("RGB", (w, h))
    px = im.load()
    for y in range(h):
        for x in range(w):
            px[x, y] = ((x * 4) % 256, (y * 4) % 256, 140)
    return im


def test_rosette_tables_and_fallback():
    from app.cmyk import ROSETTES, rosette_shifts

    assert set(ROSETTES) == {"standard", "alt", "single"}
    assert rosette_shifts("standard") == (0, 13, 29, 47)
    assert rosette_shifts("nope") == rosette_shifts("standard")
    assert rosette_shifts("SINGLE") == (0, 0, 0, 0)


def test_rosette_deterministic_and_distinct():
    from app.cmyk import cmyk_halftone

    a = cmyk_halftone(_img_print())
    b = cmyk_halftone(_img_print())
    assert list(a.get_flattened_data()) == list(b.get_flattened_data())
    for r in ("alt", "single"):
        other = cmyk_halftone(_img_print(), rosette=r)
        assert list(other.get_flattened_data()) != list(a.get_flattened_data())


def test_rosette_standard_is_legacy():
    from app.cmyk import cmyk_halftone

    a = cmyk_halftone(_img_print(), threshold=100, phase=3, pixel_size=1)
    b = cmyk_halftone(_img_print(), threshold=100, phase=3, pixel_size=1,
                      rosette="standard", lpi=0, dpi=300)
    assert list(a.get_flattened_data()) == list(b.get_flattened_data())


def test_cell_for_lpi():
    from app.cmyk import cell_for_lpi

    assert cell_for_lpi(0) == 8  # legacy fixed cell
    assert cell_for_lpi(-5) == 8
    assert cell_for_lpi(100) == 3  # 300/100 at reference DPI
    assert cell_for_lpi(150) == 2
    assert cell_for_lpi(35, dpi=600) == 17
    assert cell_for_lpi(1000, dpi=300) == 2  # clamped: no 1px mush
    assert cell_for_lpi(1, dpi=600) == 64


def test_lpi_changes_dot_pitch_and_ties_to_dpi():
    from app.cmyk import cmyk_halftone

    ref = cmyk_halftone(_img_print())
    coarse = cmyk_halftone(_img_print(), lpi=35)
    assert list(coarse.get_flattened_data()) != list(ref.get_flattened_data())
    d150 = cmyk_halftone(_img_print(), lpi=100, dpi=150)
    d300 = cmyk_halftone(_img_print(), lpi=100, dpi=300)
    assert list(d150.get_flattened_data()) != list(d300.get_flattened_data())
    same = cmyk_halftone(_img_print(), lpi=100, dpi=300)
    assert list(same.get_flattened_data()) == list(d300.get_flattened_data())


def test_preset_plumbing_rosette_lpi():
    from app.pipeline import RenderSpec
    from app.presets import Preset

    p = Preset(name="t", method="cmyk", rosette="alt", cmyk_lpi=100)
    p.validate()
    back = Preset.from_dict(p.to_dict())
    assert (back.rosette, back.cmyk_lpi) == ("alt", 100)
    spec = RenderSpec.from_preset(p, dpi=150)
    assert (spec.rosette, spec.cmyk_lpi, spec.dpi) == ("alt", 100, 150)
    assert spec.meta()["rosette"] == "alt"
    import pytest

    with pytest.raises(ValueError):
        Preset(name="t", rosette="nope").validate()
    with pytest.raises(ValueError):
        Preset(name="t", cmyk_lpi=20).validate()
    assert Preset(name="t", cmyk_lpi=0).cmyk_lpi == 0


def test_render_cmyk_uses_rosette_and_lpi():
    from app.pipeline import render_preset
    from app.presets import Preset

    base = render_preset(_img_print(), Preset(name="t", method="cmyk"))
    alt = render_preset(_img_print(), Preset(name="t", method="cmyk", rosette="alt"))
    assert list(alt.get_flattened_data()) != list(base.get_flattened_data())
    lpi = render_preset(_img_print(), Preset(name="t", method="cmyk", cmyk_lpi=35))
    assert list(lpi.get_flattened_data()) != list(base.get_flattened_data())
    d150 = render_preset(
        _img_print(), Preset(name="t", method="cmyk", cmyk_lpi=100), dpi=150)
    d300 = render_preset(
        _img_print(), Preset(name="t", method="cmyk", cmyk_lpi=100), dpi=300)
    assert list(d150.get_flattened_data()) != list(d300.get_flattened_data())


def test_cmyk_ignores_serpentine_and_palette():
    from app.dither import apply_method

    a = apply_method(_img_print(), method="cmyk", palette=[(0, 0, 0)], serpentine=True)
    b = apply_method(_img_print(), method="cmyk")
    assert list(a.get_flattened_data()) == list(b.get_flattened_data())


# ---- from tests/test_social.py: v1.8 Fase B: social pack + Apple Motion + text safe-areas. ----


def _img_social(w=64, h=64, color=(10, 20, 30)):
    return Image.new("RGB", (w, h), color)


def test_pack_stems_sizes_and_names():
    from app.social import SOCIAL_SIZES, build_pack, estimate_pack, pack_names

    assert set(SOCIAL_SIZES) == {"social_yt", "social_916", "social_11"}
    names = pack_names("cover", "jpg")
    assert names == {
        "social_yt": "cover_social_yt.jpg",
        "social_916": "cover_social_916.jpg",
        "social_11": "cover_social_11.jpg",
    }
    pack = build_pack(_img_social(3000, 3000, (200, 100, 50)))
    assert pack["social_yt"].size == (1280, 720)
    assert pack["social_916"].size == (1080, 1920)
    assert pack["social_11"].size == (1080, 1080)
    assert estimate_pack("jpg", 90) > 0


def test_anchor_is_centered():
    from app.social import build_pack

    # left half red, right half blue: a centered crop keeps both sides.
    img = Image.new("RGB", (3000, 3000), (255, 0, 0))
    img.paste(Image.new("RGB", (1500, 3000), (0, 0, 255)), (1500, 0))
    pack = build_pack(img)
    tall = pack["social_916"]
    assert tall.getpixel((10, 960))[0] > 200  # left edge still red
    assert tall.getpixel((1069, 960))[2] > 200  # right edge still blue
    wide = pack["social_yt"]
    assert wide.getpixel((100, 10))[0] > 200  # red side survives
    assert wide.getpixel((1180, 709))[2] > 200  # blue side survives
    sq = pack["social_11"]
    assert sq.getpixel((10, 540))[0] > 200 and sq.getpixel((1069, 540))[2] > 200


def test_apple_motion_presets(tmp_path):
    from app.canvas import doc_dimensions
    from app.presets import ensure_bundled, load_preset

    ensure_bundled(tmp_path)
    m = load_preset("APPLE_MOTION", tmp_path)
    m.validate()
    assert (m.ratio, m.export_size) == ("1:1", 4000)
    assert doc_dimensions(m.ratio, m.export_size, m.canvas_w, m.canvas_h) == (4000, 4000)
    assert (m.gif_mode, m.gif_frames, m.gif_fps) == ("dissolve", 64, 24)
    assert bool(m.dissolve_loop) is True
    t = load_preset("APPLE_MOTION_TALL", tmp_path)
    t.validate()
    assert (t.ratio, t.export_size) == ("3:4", 3000)
    assert doc_dimensions(t.ratio, t.export_size, t.canvas_w, t.canvas_h) == (2250, 3000)
    assert bool(t.dissolve_loop) is True


def test_grid_and_title_rows():
    from app.ui.safeareas import band_rows, grid11_rows, title_rows

    assert grid11_rows(1920) == (420, 1500)  # centered 1080 square
    top, bottom = band_rows(1920)
    assert (top, bottom) == (250, 250)
    ttop = title_rows(1920, "top")
    tbot = title_rows(1920, "bottom")
    assert ttop[0] >= top and tbot[1] <= 1920 - bottom  # inside chrome-free zone
    assert ttop[1] <= tbot[0]  # bands do not overlap
    assert title_rows(1920, "TOP") == ttop


def test_export_service_writes_social_pack(tmp_path):
    from app.presets import Preset
    from app.services.export_service import export_full

    preset = Preset(name="t")
    paths, _skipped = export_full(
        _img_social(), preset, tmp_path, base="c", size=128,
        social=True, format="jpg",
        gif_frames=2, gif_mode="both",
    )
    assert len([k for k in paths if k.startswith("social_")]) == 3
    from PIL import Image as _I

    for stem, dims in (("social_yt", (1280, 720)),
                       ("social_916", (1080, 1920)),
                       ("social_11", (1080, 1080))):
        p = paths[f"social_{stem}"]
        assert p.is_file()
        with _I.open(p) as im:
            assert im.size == dims


def test_export_full_social_skip_and_rename(tmp_path):
    from app.presets import Preset
    from app.services.export_service import export_full

    preset = Preset(name="t")
    kw = {"size": 64, "social": True, "format": "jpg",
          "gif_frames": 2, "gif_mode": "both"}
    paths1, _ = export_full(_img_social(), preset, tmp_path, base="c", **kw)
    assert len([k for k in paths1 if k.startswith("social_")]) == 3
    _p2, skipped = export_full(_img_social(), preset, tmp_path, base="c",
                               overwrite="skip", **kw)
    assert any(str(s).startswith("social_") for s in skipped)


def test_prefs_carry_social(tmp_path):
    from app.export_prefs import ExportPrefs, load_prefs, save_prefs

    prefs = ExportPrefs(social=True)
    save_prefs(prefs, tmp_path / "p.json")
    assert load_prefs(tmp_path / "p.json").social is True


# ---- from tests/test_spotify_exact.py: Spotify Canvas strictness: exact 9:16 helpers + preset + export snap. ----


def _exact_916(w: int, h: int) -> bool:
    return w % 2 == 0 and h % 2 == 0 and w * 16 == h * 9


def test_legacy_default_untouched():
    # The default never moves (presets/docs/7+ tests pin it).
    assert canvas_size_for("9:16", 3000) == (1688, 3000)
    assert not _exact_916(1688, 3000)


def test_is_exact_ratio():
    assert is_exact_ratio(576, 1024, "9:16")
    assert is_exact_ratio(1080, 1920, "9:16")
    assert not is_exact_ratio(1688, 3000, "9:16")
    assert not is_exact_ratio(608, 1080, "9:16")
    assert is_exact_ratio(1080, 1080, "1:1")
    assert not is_exact_ratio(0, 0, "9:16")
    assert not is_exact_ratio(100, 100, "nope")


def test_exact_canvas_size_for():
    # Nearest exact even pair; 3000 is not a multiple of 32 so exact
    # neighbours are 1674x2976 (m=93) and 1692x3008 (m=94, nearer).
    assert exact_canvas_size_for("9:16", 3000) == (1692, 3008)
    assert exact_canvas_size_for("9:16", 1024) == (576, 1024)
    assert exact_canvas_size_for("9:16", 1920) == (1080, 1920)
    assert exact_canvas_size_for("1:1", 3000) == (3000, 3000)
    for long in (720, 1024, 1080, 1920, 3000):
        w, h = exact_canvas_size_for("9:16", long)
        assert _exact_916(w, h), (long, w, h)
    # over=False never grows the request (720p/1080p budgets).
    assert exact_canvas_size_for("9:16", 1080, over=False) == (594, 1056)
    assert exact_canvas_size_for("9:16", 720, over=False) == (396, 704)
    w, h = exact_canvas_size_for("9:16", 1080, over=False)
    assert max(w, h) <= 1080


def test_snap_to_exact_ratio():
    # Exact docs pass through; inexact ~9:16 snaps; far ratios untouched.
    assert snap_to_exact_ratio(576, 1024, "9:16") == (576, 1024)
    assert snap_to_exact_ratio(1080, 1920, "9:16") == (1080, 1920)
    assert snap_to_exact_ratio(1688, 3000, "9:16") == (1692, 3008)
    assert snap_to_exact_ratio(1000, 1000, "9:16") == (1000, 1000)
    assert snap_to_exact_ratio(3000, 3000, "1:1") == (3000, 3000)


def test_mp4_dims_legacy_untouched_and_exact_variant():
    from app.gif import mp4_dims, mp4_dims_exact

    # Legacy keeps its rounding (even, usually inexact) everywhere.
    assert mp4_dims(1080, 1920, "Canvas") == (1080, 1920)
    assert mp4_dims(1688, 3000, "1080p") == (608, 1080)
    assert not _exact_916(*mp4_dims(1688, 3000, "1080p"))
    # Exact variant: Canvas snaps nearest, budgets snap down, rest intact.
    assert mp4_dims_exact(1688, 3000, "Canvas") == (1692, 3008)
    assert mp4_dims_exact(1688, 3000, "1080p") == (594, 1056)
    assert mp4_dims_exact(1688, 3000, "720p") == (396, 704)
    assert mp4_dims_exact(1080, 1920, "Canvas") == (1080, 1920)
    assert mp4_dims_exact(576, 1024, "Canvas") == (576, 1024)
    assert mp4_dims_exact(3000, 3000, "1080p") == (1080, 1080)
    assert mp4_dims_exact(3000, 2000, "1080p") == mp4_dims(3000, 2000, "1080p")
    for w, h in (mp4_dims_exact(1688, 3000, "Canvas"),
                 mp4_dims_exact(1688, 3000, "1080p")):
        assert _exact_916(w, h)


def test_spotify_preset_recipe():
    # 576x1024 exact + mid-window 3-8s loop (uploads where 1080x1920 fails).
    import tempfile
    from pathlib import Path

    from app.gif import plan_dissolve
    from app.presets import ensure_bundled, load_preset

    with tempfile.TemporaryDirectory() as d:
        ensure_bundled(Path(d))
        p = load_preset("SPOTIFY_916", Path(d))
        p.validate()
        assert (p.ratio, p.export_size) == ("9:16", 1024)
        from app.canvas import doc_dimensions

        assert doc_dimensions(p.ratio, p.export_size, p.canvas_w, p.canvas_h) == (576, 1024)
        assert (p.gif_mode, p.gif_frames, p.gif_fps) == ("dissolve", 64, 30)
        plan = plan_dissolve(p.gif_frames, 1, p.gif_fps, p.dissolve_hold, None)
        assert 3.0 <= plan["actual_s"] <= 7.9


def test_export_service_mp4_ships_exact_916(tmp_path):
    import pytest

    from app.exporter import ExportSelection
    from app.presets import Preset
    from app.services.export_service import export_full
    from app.video_io import has_video

    if not has_video():
        pytest.skip("video extra not installed (imageio + imageio-ffmpeg)")
    import imageio.v3 as iio
    from PIL import Image

    # 422x750 is ~9:16 but inexact (422*16 != 750*9); the MP4 must ship
    # the nearest exact even pair (414x736), not legacy even-down.
    src = Image.new("RGB", (422, 750), (90, 40, 140))
    preset = Preset(name="t", method="bayer4", palette="SLIME",
                    gif_export=True, gif_frames=2,
                    ratio="9:16", export_size=3000)
    sel = ExportSelection(image=False, thumb_1080p=False, vector=False,
                          anim=False, metadata=False)
    paths, _ = export_full(src, preset, tmp_path / "o", base="sp",
                           selection=sel, mp4=True, gif_frames=2,
                           gif_size=64, mp4_size="Canvas")
    frame = iio.imread(str(paths["video"]), index=0)
    h, w = int(frame.shape[0]), int(frame.shape[1])
    assert (w, h) == (414, 736)
    assert w * 16 == h * 9


# ---- from tests/test_sp404.py: Unit tests for the Roland SP-404MKII still export (128x64 1-bit BMP). ----


def _art(w=200, h=100):
    im = Image.new("RGB", (w, h))
    px = im.load()
    for y in range(h):
        for x in range(w):
            px[x, y] = ((x * 5) % 256, (y * 5) % 256, 128)
    return im


def test_sp404_frame_exact_size_and_mode():
    from app.sp404 import SP_H, SP_W, sp404_frame

    f = sp404_frame(_art())
    assert (f.width, f.height) == (SP_W, SP_H) == (128, 64)
    assert f.mode == "1"
    # Tall source also cover-fits (no bars, no distortion assert: full bleed).
    assert sp404_frame(_art(60, 300)).size == (128, 64)
    inv = sp404_frame(_art(), invert=True)
    assert inv.tobytes() != f.tobytes()
    import pytest

    with pytest.raises(ValueError):
        sp404_frame(_art().crop((0, 0, 0, 0)))


def test_sp404_frame_threshold_direction():
    from app.sp404 import sp404_frame

    dark = Image.new("RGB", (200, 100), (10, 10, 10))
    light = Image.new("RGB", (200, 100), (250, 250, 250))
    assert set(sp404_frame(dark).get_flattened_data()) == {0}
    assert set(sp404_frame(light).get_flattened_data()) == {255}


def test_sp404_install_hint():
    from app.sp404 import install_hint

    hint = install_hint()
    assert "screen_saver_N" in hint and "SHIFT + PAD 14" in hint


def test_sp404_oled_preview_toggle(window, qt_app):
    from app.ui import compare_controller as _cc

    window.src = _art(200, 100)
    window.result = _art(200, 100)
    assert bool(getattr(window, "_sp404_preview", False)) is False
    window.act_sp404.setChecked(True)
    window.toggle_sp404_preview()
    assert window._sp404_preview is True
    _cc.paint_result(window)
    pm = window.lbl_res.pixmap()
    assert pm is not None and pm.width() == 128 and pm.height() == 64
    assert "SP-404" in window.lbl_res_title.text()
    window.act_sp404.setChecked(False)
    window.toggle_sp404_preview()
    assert window._sp404_preview is False
    _cc.paint_result(window)
    assert "SP-404" not in window.lbl_res_title.text()


def test_sp404_canvas_button(window, qt_app):
    window.btn_sp404_canvas.click()
    assert int(window.spn_canvas_w.value()) == 128
    assert int(window.spn_canvas_h.value()) == 64
    assert str(window.cmb_ratio.currentText()) == "Custom"
    # Decoupled (v1.6.0): the canvas preset is document-only, preview unchanged.
    assert window._sp404_preview is False
    assert window.act_sp404.isChecked() is False


def test_sp404_preview_toggle_button(window, qt_app):
    assert window._sp404_preview is False
    window.btn_sp404_preview.click()
    assert window._sp404_preview is True
    assert window.act_sp404.isChecked() is True
    assert "ON" in window.btn_sp404_preview.text()
    window.btn_sp404_preview.click()
    assert window._sp404_preview is False
    assert window.act_sp404.isChecked() is False
    assert "OFF" in window.btn_sp404_preview.text()


def test_sp404_frame_deterministic():
    from app.sp404 import sp404_frame

    assert sp404_frame(_art()).tobytes() == sp404_frame(_art()).tobytes()


def test_export_full_sp404_single(tmp_path):
    from app.exporter import ExportSelection
    from app.presets import Preset
    from app.services.export_service import export_full

    preset = Preset(name="t", method="bayer8", palette="BW", export_size=64)
    sel = ExportSelection(
        image=True, thumb_1080p=False, vector=False, anim=False, metadata=False)
    paths, skipped = export_full(
        _art(64, 64), preset, tmp_path / "os", base="m",
        selection=sel, sp404=True)
    singles = [p for p in paths.values() if str(p).endswith("_sp404.bmp")]
    assert len(singles) == 1 and singles[0].name == "m_sp404.bmp"
    assert skipped == []
    from PIL import Image as _Image

    with _Image.open(singles[0]) as im:
        assert im.size == (128, 64) and im.mode == "1"


def test_export_dialog_sp404_checkbox(window, qt_app, tmp_path):
    from app.presets import Preset
    from app.ui.export_dialog import ExportDialog
    from tests.conftest import close_dialog

    window.src = _art(64, 64)
    preset = Preset(name="t", method="bayer8", palette="BW", export_size=64)
    dlg = ExportDialog(window.src, preset.meta(), base="m", out_dir=str(tmp_path),
                       preset=preset, gif_frames=2)
    try:
        assert dlg.chk_sp404.isChecked() is False
        assert dlg._gif_opts()["sp404"] is False
        dlg.chk_sp404.setChecked(True)
        assert dlg._gif_opts()["sp404"] is True
        assert any("_sp404.bmp" in dlg.list_files.item(i).text()
                   for i in range(dlg.list_files.count()))
    finally:
        close_dialog(dlg)


# ---- from tests/test_separations.py: Ink separations (R9): spot plates + registration marks + export hook. ----


def _img_separations(w=64, h=64):
    im = Image.new("RGB", (w, h))
    px = im.load()
    for y in range(h):
        for x in range(w):
            px[x, y] = ((x * 5) % 256, (y * 7) % 256, 140)
    return im


def test_plates_nearest_disjoint_covering():
    from app.separations import separation_plates

    im = Image.new("RGB", (64, 64), (255, 0, 0))
    px = im.load()
    for y in range(64):
        for x in range(32, 64):
            px[x, y] = (0, 0, 255)
    plates = separation_plates(im, [(255, 0, 0), (0, 0, 255)])
    assert [h for h, _ in plates] == ["FF0000", "0000FF"]
    assert all(p.size == (64, 64) and p.mode == "L" for _, p in plates)
    a = np.asarray(plates[0][1])
    b = np.asarray(plates[1][1])
    assert (a[:, :32] == 0).all() and (a[:, 32:] == 255).all()
    assert ((a == 0) | (b == 0)).all()  # every pixel prints on exactly one plate
    assert ((a == 0) & (b == 0)).sum() == 0


def test_plates_deterministic_and_marked(tmp_path):
    from app.separations import add_registration_marks, separation_plates, write_separations

    plates = separation_plates(_img_separations(), [(0, 0, 0), (255, 255, 255)])
    p1 = write_separations(_img_separations(), [(0, 0, 0), (255, 255, 255)], tmp_path / "a", base="m")
    p2 = write_separations(_img_separations(), [(0, 0, 0), (255, 255, 255)], tmp_path / "b", base="m")
    assert [p.name for p in p1] == ["m_sep_01_000000.png", "m_sep_02_FFFFFF.png"]
    assert p1[0].read_bytes() == p2[0].read_bytes()
    for _, plate in plates:
        marked = add_registration_marks(plate.copy())
        assert marked.size == plate.size
        m = min(marked.size)
        inset = max(4, m // 25)
        corner = np.asarray(marked)[inset - 2:inset + 3, inset - 2:inset + 3]
        assert (corner == 0).any()


def test_effective_palette_and_count():
    from app.presets import Preset
    from app.separations import effective_palette, plate_count

    assert effective_palette(Preset(name="t", palette="BW")) == [(0, 0, 0), (255, 255, 255)]
    assert plate_count(Preset(name="t", palette="BW")) == 2
    slime = effective_palette(Preset(name="t", palette="SLIME"))
    assert len(slime) == 4 and plate_count(Preset(name="t", palette="SLIME")) == 4
    custom = [[10, 0, 0], [0, 20, 0], [0, 0, 30]]
    assert effective_palette(Preset(name="t", custom_palette=custom)) == [(10, 0, 0), (0, 20, 0), (0, 0, 30)]
    assert plate_count(Preset(name="t", custom_palette=custom)) == 3
    src = effective_palette(Preset(name="t", palette="SOURCE"), _img_separations())
    assert len(src) == 6  # extracted default depth
    assert plate_count(Preset(name="t", palette="SOURCE")) == 6
    from app.separations import estimate_sep, sep_name

    assert sep_name("beat", 0, "FF0000") == "beat_sep_01_FF0000.png"
    assert estimate_sep(1080, 1920, 4) == 1080 * 1920 * 4 // 8


def test_trap_expands_ink_by_one_pixel():
    import numpy as np

    from app.separations import separation_plates

    bg = Image.new("RGB", (32, 32), (0, 0, 255))
    bg.paste(Image.new("RGB", (8, 8), (255, 0, 0)), (12, 12))
    cols = [(255, 0, 0), (0, 0, 255)]
    plain = np.asarray(separation_plates(bg, cols)[0][1])
    trapped = np.asarray(separation_plates(bg, cols, trap_px=1)[0][1])
    assert int((plain == 0).sum()) == 64
    assert int((trapped == 0).sum()) == 100  # 8x8 -> 10x10
    # Blue plate shrinks where red overprints (trap overlaps, no white gap):
    # blue dilates into the red square's border ring (28px), so both
    # inks cover the ring (overprint hides misregistration).
    blue = np.asarray(separation_plates(bg, cols, trap_px=1)[1][1])
    assert int((blue == 0).sum()) == 32 * 32 - 64 + 28
    overlap = int(((trapped == 0) & (blue == 0)).sum())
    assert overlap == 100 - 64 + 28  # red ring + blue ring share ink
    # trap_px clamps to 4 and stays deterministic.
    big = separation_plates(bg, cols, trap_px=99)[0][1]
    ref = separation_plates(bg, cols, trap_px=4)[0][1]
    assert list(big.get_flattened_data()) == list(ref.get_flattened_data())


def test_export_full_separations_with_trap(tmp_path):
    from app.exporter import ExportSelection
    from app.presets import Preset
    from app.services.export_service import export_full
    from PIL import Image as _I

    preset = Preset(name="t", method="bayer4", palette="BW", export_size=64)
    sel = ExportSelection(
        image=True, thumb_1080p=False, vector=False, anim=False, metadata=False)
    _, _ = export_full(_img_separations(64, 64), preset, tmp_path / "a", base="m",
                       selection=sel, sep=True)
    paths, skipped = export_full(
        _img_separations(64, 64), preset, tmp_path / "b", base="m",
        selection=sel, sep=True, sep_trap=True)
    assert skipped == []
    for p in paths.values():
        if "_sep_" not in str(p):
            continue
        with _I.open(p) as im:
            assert im.size == (64, 64)
    assert any("_sep_" in str(p) for p in paths.values())


def test_export_full_separations(tmp_path):
    from app.exporter import ExportSelection
    from app.presets import Preset
    from app.services.export_service import export_full

    preset = Preset(name="t", method="bayer4", palette="SLIME", export_size=64)
    sel = ExportSelection(
        image=True, thumb_1080p=False, vector=False, anim=False, metadata=False)
    paths, skipped = export_full(
        _img_separations(64, 64), preset, tmp_path / "os", base="m",
        selection=sel, sep=True)
    seps = sorted(str(p) for p in paths.values() if "_sep_" in str(p))
    assert len(seps) == 4
    assert all(p.endswith(".png") for p in seps)
    assert skipped == []


def test_export_dialog_sep_checkbox(window, qt_app, tmp_path):
    from app.presets import Preset
    from app.ui.export_dialog import ExportDialog
    from tests.conftest import close_dialog

    window.src = _img_separations(64, 64)
    preset = Preset(name="t", method="bayer4", palette="SLIME", export_size=64)
    dlg = ExportDialog(window.src, preset.meta(), base="m", out_dir=str(tmp_path),
                       preset=preset, gif_frames=2)
    try:
        assert dlg.chk_sep.isChecked() is False
        assert dlg._gif_opts()["sep"] is False
        dlg.chk_sep.setChecked(True)
        assert dlg._gif_opts()["sep"] is True
        assert any("_sep_" in dlg.list_files.item(i).text()
                   for i in range(dlg.list_files.count()))
        assert dlg.chk_trap.isChecked() is False
        assert dlg._gif_opts()["sep_trap"] is False
        dlg.chk_trap.setChecked(True)
        assert dlg._gif_opts()["sep_trap"] is True
        assert any("trap" in dlg.list_files.item(i).text()
                   for i in range(dlg.list_files.count()))
    finally:
        close_dialog(dlg)
