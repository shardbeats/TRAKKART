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


def _spec(**kw):
    from types import SimpleNamespace

    base = dict(bg_mode="off", bg_color="#000000", bg_color_b="#FFFFFF",
                bg_angle=0.0, bg_scale=100.0, bg_image_id=0,
                ratio="1:1", crop_mode="cover", focus_x=50.0, focus_y=50.0,
                crop_zoom=1.0, canvas_w=0, canvas_h=0)
    base.update(kw)
    return SimpleNamespace(**base)


def test_has_alpha_detects_transparency():
    from app.compose import has_alpha

    opaque = Image.new("RGBA", (4, 4), (1, 2, 3, 255))
    clear = Image.new("RGBA", (4, 4), (1, 2, 3, 0))
    assert not has_alpha(opaque)
    assert has_alpha(clear)
    assert not has_alpha(Image.new("RGB", (4, 4)))


def test_linear_gradient_left_to_right():
    from app.compose import build_background

    bg = build_background((64, 8), _spec(bg_mode="linear",
                                         bg_color="#000000", bg_color_b="#FFFFFF"))
    assert bg.getpixel((0, 4))[0] <= 4
    assert bg.getpixel((63, 4))[0] >= 251


def test_linear_90_is_top_to_bottom():
    from app.compose import build_background

    bg = build_background((8, 64), _spec(bg_mode="linear", bg_angle=90.0,
                                         bg_color="#000000", bg_color_b="#FFFFFF"))
    assert bg.getpixel((4, 0))[0] <= 4
    assert bg.getpixel((4, 63))[0] >= 251


def test_radial_center_and_corner_scale():
    from app.compose import build_background

    bg = build_background((65, 65), _spec(bg_mode="radial",
                                          bg_color="#000000", bg_color_b="#FFFFFF"))
    assert bg.getpixel((32, 32))[0] <= 4
    assert bg.getpixel((0, 0))[0] >= 251
    tight = build_background((65, 65), _spec(bg_mode="radial", bg_scale=25.0))
    assert tight.getpixel((32, 32))[0] <= 4
    assert tight.getpixel((0, 0))[0] > bg.getpixel((0, 0))[0] - 1


def test_image_background_covers_and_falls_back():
    from app.compose import build_background

    wide = Image.new("RGB", (80, 20), (255, 0, 0))
    bg = build_background((40, 40), _spec(bg_mode="image", bg_color="#00FF00"), wide)
    assert bg.size == (40, 40) and bg.getpixel((20, 20)) == (255, 0, 0)
    fallback = build_background((4, 4), _spec(bg_mode="image", bg_color="#00FF00"), None)
    assert fallback.getpixel((0, 0)) == (0, 255, 0)


def test_compose_opaque_is_identity():
    from app.canvas import to_canvas
    from app.compose import compose_canvas

    img = Image.new("RGB", (37, 23), (12, 34, 56))
    a = compose_canvas(img, _spec())
    b = to_canvas(img, ratio="1:1")
    assert a.tobytes() == b.tobytes()


def test_compose_off_fills_transparency_with_bg_color():
    from app.compose import compose_canvas

    img = Image.new("RGBA", (8, 8), (0, 0, 0, 0))
    out = compose_canvas(img, _spec(bg_color="#FF0000"))
    assert out.mode == "RGB" and out.getpixel((4, 4)) == (255, 0, 0)


def test_contain_bars_use_background():
    from app.compose import compose_canvas

    img = Image.new("RGBA", (40, 20), (255, 0, 0, 255))
    out = compose_canvas(img, _spec(crop_mode="contain", bg_color="#0000FF"))
    assert out.getpixel((0, 0)) == (0, 0, 255)
    assert out.getpixel((out.width // 2, out.height // 2))[0] > 200


def test_resize_premultiplied_has_no_dark_halo():
    from app.compose import resize_premultiplied

    img = Image.new("RGBA", (64, 64), (255, 255, 255, 255))
    for y in range(64):
        for x in range(32):
            img.putpixel((x, y), (255, 255, 255, 0))
    small = resize_premultiplied(img, (16, 16))
    edge = [small.getpixel((x, 8)) for x in range(6, 10)]
    assert all(p[3] < 250 or min(p[:3]) > 200 for p in edge)


def test_bg_fields_reach_render_spec():
    from app.pipeline import RenderSpec
    from app.presets import Preset

    spec = RenderSpec.from_preset(Preset(name="s", bg_mode="linear", bg_color="#010203",
                                         bg_color_b="#040506", bg_angle=45.0, bg_scale=75.0))
    assert (spec.bg_mode, spec.bg_color, spec.bg_color_b, spec.bg_angle, spec.bg_scale) == (
        "linear", "#010203", "#040506", 45.0, 75.0)
    assert spec.bg_image is None and spec.bg_image_id == 0


def test_bg_fields_are_base_and_non_size():
    from app.pipeline import BASE_FIELDS
    from app.services.render_service import NON_SIZE_FIELDS

    for field in ("bg_mode", "bg_color", "bg_color_b", "bg_angle",
                  "bg_scale", "bg_image", "bg_image_id"):
        assert field in NON_SIZE_FIELDS
    for field in ("bg_mode", "bg_color", "bg_color_b", "bg_angle",
                  "bg_scale", "bg_image_id"):
        assert field in BASE_FIELDS


def test_background_metadata_roundtrip():
    from app.presets import Preset, preset_from_metadata

    p = Preset(name="m", bg_mode="radial", bg_color="#101010",
               bg_color_b="#F0F0F0", bg_angle=12.5, bg_scale=80.0)
    q = preset_from_metadata({"params": p.meta()})
    assert (q.bg_mode, q.bg_color, q.bg_color_b, q.bg_angle, q.bg_scale) == (
        "radial", "#101010", "#F0F0F0", 12.5, 80.0)


def test_old_metadata_gets_bg_defaults():
    from app.presets import preset_from_metadata

    q = preset_from_metadata({"params": {"method": "bayer4", "palette": "SLIME"}})
    assert q.bg_mode == "off" and q.bg_scale == 100.0


def test_runtime_bg_image_reaches_render_kwargs():
    from app.presets import Preset
    from app.render_params import preset_to_render_kwargs

    p = Preset(name="rt", bg_mode="image")
    p.bg_image = Image.new("RGB", (4, 4), (9, 9, 9))
    p.bg_image_id = 7
    kwargs = preset_to_render_kwargs(p)
    assert kwargs["bg_image"] is p.bg_image and kwargs["bg_image_id"] == 7


def test_bg_image_not_serialized():
    from app.presets import Preset

    p = Preset(name="rt2", bg_mode="image")
    p.bg_image = Image.new("RGB", (4, 4))
    assert "bg_image" not in p.to_dict()


def test_bg_image_id_changes_stage_key():
    from types import SimpleNamespace

    from app.services.render_service import _stage_key

    img = Image.new("RGB", (16, 16))
    a = _stage_key(img, 16, SimpleNamespace(bg_image_id=1))
    b = _stage_key(img, 16, SimpleNamespace(bg_image_id=2))
    assert a != b


def test_preview_downscale_keeps_alpha():
    from app.services.render_service import downscale_for_preview

    img = Image.new("RGBA", (256, 128), (255, 255, 255, 255))
    for y in range(128):
        for x in range(128):
            img.putpixel((x, y), (255, 255, 255, 0))
    small, f = downscale_for_preview(img, max_side=64)
    assert small.mode == "RGBA" and small.size == (64, 32)


def _anim_cutout(hidden_rgb):
    """Opaque square on a fully transparent field (hidden RGB set on purpose)."""
    img = Image.new("RGBA", (64, 64), tuple(hidden_rgb) + (0,))
    img.paste((255, 255, 255, 255), (16, 16, 48, 48))
    return img


def _anim_preset(**kw):
    from app.presets import Preset

    base = dict(name="anim", ratio="1:1", method="bayer4", gif_size=64,
                motion_amount=1.0, bg_mode="radial", bg_color="#FF0000",
                bg_color_b="#FF0000", bg_scale=100.0)
    base.update(kw)
    return Preset(**base)


def test_compose_none_geometry_uses_defaults():
    from app.compose import compose_canvas

    spec = _spec(focus_x=None, focus_y=None, crop_zoom=None)
    out = compose_canvas(Image.new("RGB", (8, 8), (1, 2, 3)), spec)
    assert out.size == (8, 8)


def test_anim_canvas_composes_background_for_alpha():
    from app.anim.frames import _canvas_a

    a = _canvas_a(_anim_cutout((0, 255, 0)), _anim_preset(), 64)
    assert a.mode == "RGB"
    assert a.getpixel((0, 0)) == (255, 0, 0)

    p = _anim_preset(bg_mode="image")
    p.bg_image = Image.new("RGB", (8, 8), (0, 0, 255))
    p.bg_image_id = 1
    b = _canvas_a(_anim_cutout((0, 255, 0)), p, 64)
    assert b.getpixel((0, 0)) == (0, 0, 255)


def test_anim_ignores_hidden_rgb_under_alpha():
    from app.gif import gif_frames

    p = _anim_preset()
    for mode in ("crt", "dissolve"):
        green = gif_frames(_anim_cutout((0, 255, 0)), p, frames=2,
                           mode=mode, max_side=64)
        magenta = gif_frames(_anim_cutout((255, 0, 255)), p, frames=2,
                             mode=mode, max_side=64)
        assert green[0].tobytes() == magenta[0].tobytes()


def test_flatten_over_shows_background_through_cutout():
    from app.compose import flatten_over

    bg = Image.new("RGB", (8, 8), (255, 0, 0))
    cut = Image.new("RGBA", (8, 8), (0, 255, 0, 0))
    cut.paste((255, 255, 255, 255), (2, 2, 6, 6))
    out = flatten_over(cut, bg)
    assert out.mode == "RGB"
    assert out.getpixel((0, 0)) == (255, 0, 0)
    assert out.getpixel((4, 4)) == (255, 255, 255)

    opaque = Image.new("RGB", (8, 8), (1, 2, 3))
    assert flatten_over(opaque, bg).tobytes() == opaque.tobytes()


def test_anim_morph_chain_ignores_hidden_rgb_under_alpha():
    from app.gif import gif_frames

    p = _anim_preset()
    a = Image.new("RGB", (64, 64), (0, 0, 0))
    green = gif_frames(a, p, frames=6, mode="morph", max_side=64,
                       img_b=[_anim_cutout((0, 255, 0))])
    magenta = gif_frames(a, p, frames=6, mode="morph", max_side=64,
                         img_b=[_anim_cutout((255, 0, 255))])
    assert [f.tobytes() for f in green] == [f.tobytes() for f in magenta]


def test_anim_rgb_canvas_matches_to_canvas():
    from app.anim.frames import _canvas_a
    from app.canvas import to_canvas

    img = Image.new("RGB", (100, 60), (10, 20, 30))
    p = _anim_preset(bg_mode="linear", bg_color_b="#00FF00")
    a = _canvas_a(img, p, 48)
    ref = to_canvas(img, ratio="1:1", mode="cover", fx=50.0, fy=50.0,
                    zoom=1.0)
    r = 48 / max(ref.size)
    if r < 1.0:
        ref = ref.resize((max(1, round(ref.width * r)),
                          max(1, round(ref.height * r))), Image.BICUBIC)
    assert a.tobytes() == ref.tobytes()


def _trakk_args(**kw):
    base = dict(src=Image.new("RGB", (8, 8), (1, 2, 3)), preset_dict={},
                preset_name="p", src_name="s")
    base.update(kw)
    return base


def test_project_roundtrip_keeps_background(tmp_path):
    from app import trakk

    p = trakk.save_project(tmp_path / "b.trakk", background=Image.new("RGB", (6, 6), (9, 8, 7)),
                           background_name="room.png", **_trakk_args())
    back = trakk.load_project(p)
    assert back["bg_name"] == "room.png"
    assert back["bg_img"].getpixel((0, 0)) == (9, 8, 7)
    assert not back["warnings"]


def test_project_roundtrip_keeps_source_alpha(tmp_path):
    from app import trakk

    src = Image.new("RGBA", (8, 8), (1, 2, 3, 255))
    src.putpixel((0, 0), (0, 0, 0, 0))
    p = trakk.save_project(tmp_path / "a.trakk", **_trakk_args(src=src))
    back = trakk.load_project(p)
    assert back["src"].mode == "RGBA"
    assert back["src"].getpixel((0, 0))[3] == 0


def test_old_project_without_background_loads(tmp_path):
    from app import trakk

    p = trakk.save_project(tmp_path / "old.trakk", **_trakk_args())
    back = trakk.load_project(p)
    assert back["bg_img"] is None and back["bg_name"] == ""
    assert not back["warnings"]


def test_project_missing_background_file_warns(tmp_path):
    import json
    import zipfile

    from app import trakk

    p = trakk.save_project(tmp_path / "m.trakk", **_trakk_args())
    with zipfile.ZipFile(p) as z:
        doc = json.loads(z.read(trakk.PROJECT_JSON))
        files = {n: z.read(n) for n in z.namelist()}
    doc["background"] = {"file": "background.png", "name": "gone.png"}
    with zipfile.ZipFile(p, "w") as z:
        for name, data in files.items():
            if name != trakk.PROJECT_JSON:
                z.writestr(name, data)
        z.writestr(trakk.PROJECT_JSON, json.dumps(doc))
    back = trakk.load_project(p)
    assert back["bg_img"] is None
    assert any("background" in w.lower() for w in back["warnings"])


def test_batch_reads_alpha_and_falls_back_to_color(tmp_path, monkeypatch):
    from app.batch import batch_process
    from app.presets import Preset

    src = tmp_path / "in"
    out = tmp_path / "out"
    src.mkdir()
    img = Image.new("RGBA", (16, 16), (255, 0, 0, 255))
    img.putpixel((0, 0), (0, 0, 0, 0))
    img.save(src / "cut.png")
    p = Preset(name="bg", bg_mode="image", bg_color="#000000", gif_export=False)
    results = batch_process(src, out, p, jobs=1)
    ok = [r for r in results if r["status"] == "ok"]
    assert ok and ok[0]["warning"].startswith("background image")
    assert any(out.iterdir())


def test_batch_summary_reports_background_fallback():
    from app.ui.batch_flow import _batch_warning

    warn = "background image not available in batch: using bg_color"
    assert _batch_warning([{"status": "ok", "warning": warn}]) == warn
    assert _batch_warning([{"status": "ok"}]) == ""
    assert _batch_warning([]) == ""


def test_batch_summary_shows_warning_once(monkeypatch):
    from PySide6.QtWidgets import QMessageBox

    from app.ui import batch_flow

    shown = []
    monkeypatch.setattr(QMessageBox, "information",
                        lambda *a, **k: shown.append(a[-1]))

    class _Btn:
        def setEnabled(self, _on):
            pass

        def hide(self):
            pass

    class _Win:
        _batch_cancel = [False]
        _batch_out = None
        _batch_zip = False
        btn_batch = _Btn()
        btn_cancel = _Btn()
        progress = _Btn()

        def _status(self, msg):
            self.status = msg

    win = _Win()
    warn = "background image not available in batch: using bg_color"
    results = [{"status": "ok", "warning": warn} for _ in range(3)]
    batch_flow.on_finished(win, results)
    assert shown[-1].count("Warning:") == 1
    assert win.status.count(warn) == 1
