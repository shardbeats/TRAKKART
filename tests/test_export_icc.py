"""P11 Task 1: blob sRGB embebido opt-in en `_save_raster`.

- Blob valido: 588 bytes, parseable por ImageCms.
- OFF por defecto: `icc=False` byte-identico a no pasar el flag.
- ON: PNG/JPG reabren con `info["icc_profile"]` igual al blob.
"""

import io

from PIL import Image, ImageCms

from app import exporter


def _img(color=(200, 50, 90)):
    return Image.new("RGB", (32, 32), color)


def test_srgb_icc_blob_valid():
    blob = exporter._srgb_icc_bytes()
    assert isinstance(blob, bytes)
    # Sanity del header ICC (no tamaño exacto: varia entre Pillow):
    # 0-3 = tamaño del perfil, 36-39 = firma 'acsp'.
    assert len(blob) >= 128 and int.from_bytes(blob[0:4], "big") == len(blob)
    assert blob[36:40] == b"acsp"
    ImageCms.getOpenProfile(io.BytesIO(blob))  # no eleva: perfil parseable


def test_icc_off_identical(tmp_path):
    """`icc=False` == sin flag: bytes identicos (export intacto con OFF)."""
    for fmt, suffix in (("png", ".png"), ("jpg", ".jpg"), ("webp", ".webp"),
                        ("tiff", ".tif")):
        a = tmp_path / f"off_a{suffix}"
        b = tmp_path / f"off_b{suffix}"
        exporter._save_raster(_img(), a, fmt, 90, 300)
        exporter._save_raster(_img(), b, fmt, 90, 300, icc=False)
        assert a.read_bytes() == b.read_bytes()


def test_icc_on_embeds_png_jpg(tmp_path):
    """Con `icc=True`, PNG/JPG reabren con el blob en `info["icc_profile"]`."""
    blob = exporter._srgb_icc_bytes()
    assert blob is not None
    for fmt, suffix in (("png", ".png"), ("jpg", ".jpg"), ("webp", ".webp"),
                        ("tiff", ".tif")):
        dest = tmp_path / f"on{suffix}"
        exporter._save_raster(_img(), dest, fmt, 90, 300, icc=True)
        with Image.open(dest) as reopened:
            assert reopened.info.get("icc_profile") == blob
