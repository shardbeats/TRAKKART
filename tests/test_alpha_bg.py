"""Tests for the alpha / background delivery."""

import base64
import io

from PIL import Image


def _png_bytes(img: Image.Image) -> bytes:
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def test_png_with_transparency_keeps_rgba():
    from app.services.image_io import decode_keep_alpha

    img = Image.new("RGBA", (4, 4), (255, 0, 0, 255))
    img.putpixel((0, 0), (0, 0, 0, 0))
    out = decode_keep_alpha(io.BytesIO(_png_bytes(img)))
    assert out.mode == "RGBA"
    assert out.getpixel((0, 0))[3] == 0


def test_opaque_png_is_rgb():
    from app.services.image_io import decode_keep_alpha

    img = Image.new("RGBA", (4, 4), (10, 20, 30, 255))
    out = decode_keep_alpha(io.BytesIO(_png_bytes(img)))
    assert out.mode == "RGB"
    assert out.getpixel((0, 0)) == (10, 20, 30)


def test_jpeg_is_rgb(tmp_path):
    from app.services.image_io import decode_keep_alpha

    p = tmp_path / "x.jpg"
    Image.new("RGB", (8, 8), (1, 2, 3)).save(p, format="JPEG")
    assert decode_keep_alpha(p).mode == "RGB"


def test_data_url_keeps_alpha():
    from app.services.image_io import decode_data_url

    img = Image.new("RGBA", (4, 4), (0, 255, 0, 255))
    img.putpixel((1, 1), (0, 0, 0, 0))
    url = "data:image/png;base64," + base64.b64encode(_png_bytes(img)).decode()
    out, n = decode_data_url(url)
    assert n > 0 and out.mode == "RGBA"


def test_bg_fields_roundtrip():
    from app.presets import Preset

    p = Preset(name="bg", bg_mode="radial", bg_color="#112233",
               bg_color_b="#445566", bg_angle=90.0, bg_scale=50.0)
    q = Preset.from_dict(p.to_dict())
    assert (q.bg_mode, q.bg_color, q.bg_color_b, q.bg_angle, q.bg_scale) == (
        "radial", "#112233", "#445566", 90.0, 50.0)


def test_old_dict_gets_bg_defaults():
    from app.presets import Preset

    q = Preset.from_dict({"method": "bayer4", "palette": "SLIME"})
    assert q.bg_mode == "off" and q.bg_color == "#000000"
    assert q.bg_color_b == "#FFFFFF" and q.bg_angle == 0.0 and q.bg_scale == 100.0


def test_invalid_bg_mode_falls_back_off():
    from app.presets import Preset

    q = Preset.from_dict({"method": "bayer4", "palette": "SLIME", "bg_mode": "bogus"})
    assert q.bg_mode == "off"
