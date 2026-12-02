"""P3 Task 1: atomicidad por fichero en `_save_raster` (+ tiff).

- Fallo a mitad de escritura -> sin destino parcial ni restos `.tmp_*`.
- Exito -> bytes identicos al comportamiento previo (direct `save`).
- `save_tiff_still` delega en `_save_raster` (tags DPI + LZW intactos).
"""

import pytest
from PIL import Image

from app import exporter


def _img(color=(200, 50, 90)):
    return Image.new("RGB", (32, 32), color)


def test_save_raster_failure_leaves_no_partial(tmp_path, monkeypatch):
    monkeypatch.setattr(Image.Image, "save", lambda *a, **k: 1 / 0)
    dest = tmp_path / "cover.png"
    with pytest.raises(ZeroDivisionError):
        exporter._save_raster(Image.new("RGB", (8, 8)), dest, "png", 90, None)
    assert not dest.exists()
    assert list(tmp_path.glob(".tmp_*")) == []


def test_save_raster_partial_write_leaves_no_partial(tmp_path, monkeypatch):
    """Corte a mitad de escritura: deja bytes parciales y luego eleva."""
    real_save = Image.Image.save

    def flaky(self, fp, *a, **k):
        with open(fp, "wb") as fh:
            fh.write(b"partial-bytes")
        raise OSError("simulated cut mid-write")

    monkeypatch.setattr(Image.Image, "save", flaky)
    dest = tmp_path / "cover.png"
    with pytest.raises(OSError, match="simulated cut"):
        exporter._save_raster(_img(), dest, "png", 90, None)
    assert not dest.exists()
    assert list(tmp_path.glob(".tmp_*")) == []
    assert real_save is not None  # evita lint de variable sin uso


def _direct_save(img, path, fmt, quality, dpi):
    kw = {}
    if dpi:
        kw["dpi"] = (int(dpi), int(dpi))
    if fmt == "png":
        img.save(str(path), "PNG", **kw)
    elif fmt == "jpg":
        img.convert("RGB").save(str(path), "JPEG", quality=int(quality), **kw)
    elif fmt == "webp":
        img.convert("RGB").save(str(path), "WebP", quality=int(quality))


def test_save_raster_success_bytes_unchanged(tmp_path):
    """Misma fixture que tests/test_export.py: bytes iguales al save directo."""
    src = Image.new("RGB", (128, 128), (200, 50, 90))
    for fmt, suffix in (("png", ".png"), ("jpg", ".jpg"), ("webp", ".webp")):
        got = tmp_path / f"got{suffix}"
        want = tmp_path / f"want{suffix}"
        exporter._save_raster(src, got, fmt, 90, 300 if fmt != "webp" else None)
        _direct_save(src, want, fmt, 90, 300 if fmt != "webp" else None)
        assert got.read_bytes() == want.read_bytes()
    assert list(tmp_path.glob(".tmp_*")) == []


@pytest.mark.parametrize("fmt", ["png", "jpg", "webp"])
def test_all_raster_formats_roundtrip(fmt, tmp_path):
    dest = tmp_path / f"cover.{fmt}"
    exporter._save_raster(_img(), dest, fmt, 90, 300 if fmt != "webp" else None)
    assert dest.is_file() and dest.stat().st_size > 0
    with Image.open(dest) as im:
        im.load()
        assert im.size == (32, 32)
    assert list(tmp_path.glob(".tmp_*")) == []


def test_save_tiff_still_keeps_tags_and_bytes(tmp_path):
    src = _img()
    got = tmp_path / "got.tif"
    exporter.save_tiff_still(src, got, 300)
    assert got.is_file() and got.stat().st_size > 0
    with Image.open(got) as im:
        im.load()
        assert im.size == (32, 32)
        assert im.info.get("dpi") == (300, 300)
        assert im.tag_v2.get(259) == 5  # TIFF Compression=LZW
    # Bytes iguales al comportamiento previo (save directo con mismos kwargs).
    want = tmp_path / "want.tif"
    src.convert("RGB").save(str(want), "TIFF", compression="tiff_lzw",
                            dpi=(300, 300))
    assert got.read_bytes() == want.read_bytes()
    assert list(tmp_path.glob(".tmp_*")) == []


def test_save_tiff_still_clamps_dpi(tmp_path):
    dest = tmp_path / "low.tif"
    exporter.save_tiff_still(_img(), dest, 10)
    with Image.open(dest) as im:
        im.load()
        assert im.info.get("dpi") == (72, 72)
