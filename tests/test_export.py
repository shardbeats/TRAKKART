from pathlib import Path

from app.exporter import export_bundle
from app.palettes import PALETTES, get_palette, palette_names


def _img():
    from PIL import Image

    return Image.new("RGB", (128, 128), (200, 50, 90))


def test_palettes_present():
    assert set(PALETTES.keys()) <= set(palette_names())
    assert "SOURCE" in palette_names()  # v1.1 auto-extract mode
    assert get_palette("BW") is None
    assert len(get_palette("SLIME")) == 4


def test_export_bundle_sizes(tmp_path: Path):
    from PIL import Image

    paths = export_bundle(_img(), tmp_path, base="t")
    assert paths["cover"].exists()
    assert paths["small"].exists()
    assert paths["thumb_1080p"].exists()
    with Image.open(paths["thumb_1080p"]) as im:
        assert im.size == (1920, 1080)
    with Image.open(paths["cover"]) as im:
        assert im.size == (3000, 3000)


def test_export_bundle_invalid_ratio_falls_back(tmp_path: Path):
    from PIL import Image

    paths = export_bundle(_img(), tmp_path, base="x", meta={"ratio": "99:99"})
    with Image.open(paths["cover"]) as im:
        assert im.size == (3000, 3000)


def test_export_bundle_custom_free_dimensions(tmp_path: Path):
    from PIL import Image

    meta = {"ratio": "custom", "canvas": {"w": 1920, "h": 800}}
    paths = export_bundle(_img(), tmp_path, base="c", meta=meta)
    with Image.open(paths["cover"]) as im:
        assert im.size == (1920, 800)
    with Image.open(paths["small"]) as im:
        assert im.size == (960, 400)


def test_export_options_icc_roundtrip(tmp_path: Path):
    """P11 Task 2 (TDD): `ExportOptions.icc` cableado a `_save_raster`.

    ON embebe el blob (releido del fichero); OFF == default, byte-identico.
    """
    from PIL import Image

    from app import exporter
    from app.exporter import ExportOptions, ExportSelection, export_with_options

    blob = exporter._srgb_icc_bytes()
    assert blob is not None
    sel = ExportSelection(image=True)
    for fmt in ("png", "jpg"):
        on = ExportOptions(format=fmt, size=128, selection=sel, icc=True)
        paths, _sk = export_with_options(_img(), tmp_path / f"on_{fmt}", on,
                                         meta={"ratio": "1:1"})
        with Image.open(paths["image"]) as im:
            assert im.info.get("icc_profile") == blob
        off = ExportOptions(format=fmt, size=128, selection=sel, icc=False)
        p_off, _sk2 = export_with_options(_img(), tmp_path / f"off_{fmt}", off,
                                          meta={"ratio": "1:1"})
        default = ExportOptions(format=fmt, size=128, selection=sel)
        assert default.icc is False
        p_def, _sk3 = export_with_options(_img(), tmp_path / f"def_{fmt}", default,
                                          meta={"ratio": "1:1"})
        assert p_off["image"].read_bytes() == p_def["image"].read_bytes()


def test_export_prefs_carry_icc(tmp_path: Path):
    """P11 Task 2 (TDD): la opcion persiste igual que DPI (mirror-DPI)."""
    from app.export_prefs import ExportPrefs, load_prefs, normalize_prefs, save_prefs

    prefs = ExportPrefs(icc=True, dpi=150)
    save_prefs(prefs, tmp_path / "p.json")
    back = load_prefs(tmp_path / "p.json")
    assert back.icc is True and back.dpi == 150
    assert ExportPrefs().icc is False
    weird = ExportPrefs(icc="yes")
    normalize_prefs(weird)
    assert weird.icc is True


def test_export_dialog_icc_checkbox(qt_app, tmp_path: Path):
    """P11 Task 2 (TDD): checkbox OFF por defecto, init + options() cableados."""
    from app.ui.export_dialog import ExportDialog

    dlg = ExportDialog(_img(), {"ratio": "1:1"}, base="d",
                       out_dir=str(tmp_path))
    try:
        assert dlg.chk_icc.isChecked() is False
        assert dlg.options()[0].icc is False
        dlg2 = ExportDialog(_img(), {"ratio": "1:1"}, base="d",
                            out_dir=str(tmp_path), icc=True)
        try:
            assert dlg2.chk_icc.isChecked() is True
            assert dlg2.options()[0].icc is True
        finally:
            dlg2.deleteLater()
        dlg.chk_icc.setChecked(True)
        assert dlg.options()[0].icc is True
    finally:
        dlg.deleteLater()


def test_empty_canvas_export_writes_nothing(tmp_path: Path):
    import pytest
    from PIL import Image

    from app.exporter import ExportOptions, ExportSelection, export_with_options

    blank = Image.new("RGB", (1, 0))
    opts = ExportOptions(
        base="empty",
        selection=ExportSelection(image=True, thumb_1080p=True,
                                  vector=False, anim=False, metadata=False),
    )
    with pytest.raises(ValueError, match="empty render"):
        export_with_options(blank, tmp_path, opts)
    assert not list(tmp_path.iterdir())  # no partial main file left behind
