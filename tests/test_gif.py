from __future__ import annotations


from PIL import Image


from app.gif import GIF_MODES, estimate_gif, gif_frames, save_gif


from app.presets import Preset


"""Animated-image pins (GIF, APNG). (merged dic-2026, 0 tests removed)."""


# ---- from tests/test_gif.py: Tests for animated GIF: frames, determinism, anim cap (1200), modes. ----


def _preset(**kw) -> Preset:
    base = dict(method="bayer4", palette="SLIME", pixel_size=2)
    base.update(kw)
    return Preset(name="g", **base)


def _img(size: int = 128) -> Image.Image:
    im = Image.new("RGB", (size, size), (90, 60, 140))
    px = im.load()
    for y in range(size):
        for x in range(size):
            px[x, y] = ((x * 3) % 256, (y * 3) % 256, 128)
    return im


def test_format_caps_are_independent():
    from app.anim.limits import GIF_LIST_MAX, MAX_MP4_FRAMES, MAX_TOTAL_FRAMES
    assert GIF_LIST_MAX == 900
    assert MAX_MP4_FRAMES == 3600
    assert MAX_TOTAL_FRAMES == 256


def test_plain_frames_reach_900_and_refuse_901():
    import pytest
    from app.anim.frames import gif_frames
    from app.presets import Preset
    tiny = Image.new("RGB", (32, 32), (10, 20, 30))
    p = Preset(name="len", method="bayer4", palette="SLIME", pixel_size=2)
    frames = gif_frames(tiny, p, frames=900, mode="both", max_side=64)
    assert len(frames) == 900
    with pytest.raises(ValueError, match="[Gg][Ii][Ff]"):
        gif_frames(tiny, p, frames=901, mode="both", max_side=64)


def test_iter_plain_frames_streams_beyond_gif_cap():
    # El MP4 largo no depende de la lista GIF: itera sin cargarla.
    from app.anim.frames import iter_plain_frames
    from app.presets import Preset
    tiny = Image.new("RGB", (32, 32), (10, 20, 30))
    p = Preset(name="len", method="bayer4", palette="SLIME", pixel_size=2)
    it = iter_plain_frames(tiny, p, n=901, mode="both", max_side=64)
    first = next(it)
    assert first.size == (32, 32)
    assert 1 + sum(1 for _ in it) == 901


def test_mp4_long_plain_streams_without_gif_list(tmp_path):
    import pytest
    from app.video_io import has_video

    if not has_video():
        pytest.skip("video extra not installed (imageio + imageio-ffmpeg)")
    import imageio.v3 as iio
    from PIL import Image

    from app.exporter import ExportSelection
    from app.presets import Preset
    from app.services.export_service import export_full

    src = Image.new("RGB", (64, 48), (90, 40, 140))
    preset = Preset(name="t", method="bayer4", palette="SLIME",
                    gif_export=False, gif_frames=6, ratio="1:1", export_size=64)
    sel = ExportSelection(image=False, thumb_1080p=False, vector=False,
                          anim=False, metadata=False)
    paths, _ = export_full(src, preset, tmp_path / "o", base="lng",
                           selection=sel, mp4=True, gif_frames=1200,
                           gif_mode="both", gif_size=64, mp4_size="Canvas")
    assert paths["video"].exists()
    frames = iio.imread(str(paths["video"]), index=None)
    assert int(frames.shape[0]) == 1200


def test_mp4_long_plain_uses_mp4_dims(tmp_path):
    # El MP4 largo sale a dims de MP4 (Canvas), no al size del GIF.
    import pytest
    from app.video_io import has_video

    if not has_video():
        pytest.skip("video extra not installed (imageio + imageio-ffmpeg)")
    import imageio.v3 as iio
    from PIL import Image

    from app.exporter import ExportSelection
    from app.presets import Preset
    from app.services.export_service import export_full

    src = Image.new("RGB", (96, 64), (90, 40, 140))
    preset = Preset(name="t", method="bayer4", palette="SLIME",
                    gif_export=False, gif_frames=6, ratio="1:1", export_size=64)
    sel = ExportSelection(image=False, thumb_1080p=False, vector=False,
                          anim=False, metadata=False)
    paths, _ = export_full(src, preset, tmp_path / "o2", base="lng2",
                           selection=sel, mp4=True, gif_frames=1200,
                           gif_mode="both", gif_size=32, mp4_size="Canvas")
    frame = iio.imread(str(paths["video"]), index=0)
    assert (int(frame.shape[1]), int(frame.shape[0])) == (64, 64)


def test_iter_plain_stream_keeps_hold_over_gif_cap():
    # En streaming el hold no se evapora al pasar el tope GIF.
    from app.anim.frames import iter_plain_frames
    from app.presets import Preset
    tiny = Image.new("RGB", (32, 32), (10, 20, 30))
    p = Preset(name="len", method="bayer4", palette="SLIME", pixel_size=2,
               liquid_hold=1.5)
    got = list(iter_plain_frames(tiny, p, n=901, mode="both", max_side=64, fps=60))
    assert len(got) > 901


def test_combined_gif_mp4_over_cap_skips_gif_and_streams_mp4(tmp_path):
    # Independencia real: el MP4 sale streameado y el GIF se omite (no error).
    import pytest
    from app.video_io import has_video

    if not has_video():
        pytest.skip("video extra not installed (imageio + imageio-ffmpeg)")
    from PIL import Image

    from app.exporter import ExportSelection
    from app.presets import Preset
    from app.services.export_service import export_full

    src = Image.new("RGB", (64, 48), (90, 40, 140))
    preset = Preset(name="t", method="bayer4", palette="SLIME",
                    gif_export=True, gif_frames=6, ratio="1:1", export_size=64)
    sel = ExportSelection(image=False, thumb_1080p=False, vector=False,
                          anim=True, metadata=False)
    paths, skipped = export_full(src, preset, tmp_path / "o3", base="cmb",
                                 selection=sel, mp4=True, gif_frames=1200,
                                 gif_mode="both", gif_size=64, mp4_size="Canvas")
    assert "anim" in skipped and "video" in paths
    assert paths["video"].is_file()


def test_list_ram_budget_skips_lists_keeps_mp4(monkeypatch, tmp_path):
    # E0001: 526f a 3000² piden ~19GB. Se omiten GIF/WebP/APNG antes de
    # construir la lista (el estirado a dims de documento es el pico real)
    # y el MP4 sigue saliendo por streaming, sin MemoryError.
    from PIL import Image

    from app.exporter import ExportSelection
    from app.presets import Preset
    from app.services import export_service as es

    monkeypatch.setattr("app.gif.MAX_GIF_PIXELS", 1000)
    monkeypatch.setattr(
        "app.gif.gif_frames",
        lambda *a, **k: (_ for _ in ()).throw(AssertionError("list built")))

    captured = {}

    def fake_export(img, out_dir, options, **kw):
        captured.update(kw)
        assert kw.get("gif_frames") is None
        return {}, []

    def fake_write(it, path, fps=24, quality=8):
        written["n"] = sum(1 for _ in it)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"mp4")
        return path, written["n"]

    written = {}
    monkeypatch.setattr(es, "render_full",
                        lambda src, preset, dpi=300: Image.new("RGB", (64, 64)))
    monkeypatch.setattr(es, "export_with_options", fake_export)
    monkeypatch.setattr("app.video_io.write_mp4_iter", fake_write)

    preset = Preset(name="t", method="bayer4", palette="SLIME",
                    ratio="1:1", export_size=64, liquid_hold=0.0)
    sel = ExportSelection(image=False, thumb_1080p=False, vector=False,
                          anim=True, metadata=False)
    paths, skipped = es.export_full(
        Image.new("RGB", (64, 64)), preset, tmp_path / "ram", base="ram",
        selection=sel, mp4=True, gif_frames=6, gif_mode="both",
        gif_size=64, mp4_size="Canvas", webp=True, apng=True)
    assert set(skipped) == {"anim", "webp", "apng"}
    assert paths["video"].is_file() and written["n"] == 6
    assert captured.get("gif_frames") is None


def test_pingpong_guard_counts_doubled_total(monkeypatch):
    # 6f con ping-pong = 10f en RAM: el guard cuenta el total doblado.
    import pytest
    import app.anim.plan as _plan
    from app.anim.frames import gif_frames
    from app.presets import Preset
    monkeypatch.setattr(_plan, "MAX_GIF_PIXELS", 8000)
    tiny = Image.new("RGB", (32, 32), (10, 20, 30))
    p = Preset(name="len", method="bayer4", palette="SLIME", pixel_size=2)
    with pytest.raises(MemoryError, match="GIF"):
        gif_frames(tiny, p, frames=6, mode="both", max_side=64, pingpong=True)
    assert len(gif_frames(tiny, p, frames=6, mode="both", max_side=64,
                          pingpong=False)) == 6


def test_legacy_preset_frames_between_256_and_900_load():
    from app.presets import Preset
    Preset(name="x", gif_frames=300).validate()


def test_short_mp4_reuses_gif_list(tmp_path):
    import pytest
    from app.video_io import has_video

    if not has_video():
        pytest.skip("video extra not installed (imageio + imageio-ffmpeg)")
    import imageio.v3 as iio
    from PIL import Image

    from app.exporter import ExportSelection
    from app.presets import Preset
    from app.services.export_service import export_full

    src = Image.new("RGB", (64, 64), (90, 40, 140))
    preset = Preset(name="t", method="bayer4", palette="SLIME",
                    gif_export=True, gif_frames=4, ratio="1:1", export_size=64)
    sel = ExportSelection(image=False, thumb_1080p=False, vector=False,
                          anim=True, metadata=False)
    paths, _ = export_full(src, preset, tmp_path / "o4", base="sh",
                           selection=sel, mp4=True, gif_frames=4,
                           gif_mode="both", gif_size=64, mp4_size="Canvas")
    vid = iio.imread(str(paths["video"]), index=None)
    assert int(vid.shape[0]) == 4  # reuso: los mismos 4, sin streaming
    assert (int(vid.shape[2]), int(vid.shape[1])) == (64, 64)


def test_gif_refuses_3600_upfront():
    import pytest
    from app.anim.frames import gif_frames
    from app.presets import Preset
    tiny = Image.new("RGB", (32, 32), (10, 20, 30))
    p = Preset(name="len", method="bayer4", palette="SLIME", pixel_size=2)
    with pytest.raises(ValueError, match="[Gg][Ii][Ff]"):
        gif_frames(tiny, p, frames=3600, mode="both", max_side=64)


def test_frames_count_and_size_cap():
    # Single-anim default 1200: a 1200x800 stays as is, a larger one shrinks to 1200.
    big = Image.new("RGB", (1200, 800), (10, 20, 30))
    frames = gif_frames(big, _preset(), frames=4, mode="phase")
    assert len(frames) == 4
    for f in frames:
        assert max(f.size) <= 1200
    huge = Image.new("RGB", (2400, 2400), (10, 20, 30))
    capped = gif_frames(huge, _preset(), frames=2, mode="phase")
    assert max(capped[0].size) == 1200


def test_frames_deterministic():
    a = gif_frames(_img(), _preset(), frames=3, mode="both")
    b = gif_frames(_img(), _preset(), frames=3, mode="both")
    for fa, fb in zip(a, b):
        assert list(fa.get_flattened_data()) == list(fb.get_flattened_data())


def test_modes_differ_and_invalid_falls_back():
    base = gif_frames(_img(), _preset(), frames=3, mode="phase")
    hue = gif_frames(_img(), _preset(), frames=3, mode="hue")
    assert any(
        list(a.get_flattened_data()) != list(b.get_flattened_data()) for a, b in zip(base, hue)
    )
    fallback = gif_frames(_img(), _preset(), frames=2, mode="nope")
    assert len(fallback) == 2
    assert set(GIF_MODES) == {"phase", "hue", "both", "glitch", "mix", "crt",
                              "dissolve", "morph", "mod"}


def test_glitch_and_mix_animate_ed_static():
    # Floyd ignores phase: glitch/mix move via FX/DATAMOSH post-fx.
    # Strict 0=off: motion needs explicit values (no forced slices).
    p = _preset(method="floyd", glitch_chroma=8, mosh=30.0)
    a = gif_frames(_img(), p, frames=3, mode="glitch")
    b = gif_frames(_img(), p, frames=3, mode="mix")
    assert any(
        list(x.get_flattened_data()) != list(y.get_flattened_data())
        for x, y in zip(a[1:], a[:-1])
    )
    assert any(
        list(x.get_flattened_data()) != list(y.get_flattened_data())
        for x, y in zip(b[1:], b[:-1])
    )


def test_mix_strict_respects_zero():
    # Clean preset + glitch mode on ED still: no forced slices/chroma.
    p = _preset(method="floyd")
    frames = gif_frames(_img(), p, frames=3, mode="glitch")
    assert all(
        list(x.get_flattened_data()) == list(y.get_flattened_data())
        for x, y in zip(frames[1:], frames[:-1])
    )


def test_pingpong_and_size_and_fps():
    p = _preset(gif_size=320, gif_pingpong=True)
    frames = gif_frames(_img(64), p, frames=4, mode="mix")
    assert len(frames) == 4 + 2  # ping-pong expands
    assert max(frames[0].size) <= 320
    out_frames = gif_frames(_img(64), _preset(), frames=3, mode="phase",
                            max_side=240, pingpong=False)
    assert len(out_frames) == 3
    assert max(out_frames[0].size) <= 240
    import tempfile

    with tempfile.TemporaryDirectory() as d:
        from pathlib import Path

        o = save_gif(out_frames, Path(d) / "x.gif", fps=12)
        assert o.exists()
        with __import__("PIL.Image", fromlist=["open"]).open(o) as im:
            assert im.n_frames == 3


def test_video_defaults_1200():
    from app.gif import VIDEO_DEFAULT_SIZE, VIDEO_MAX_SIZE, VIDEO_MIN_SIZE

    assert VIDEO_DEFAULT_SIZE == 1200
    assert (VIDEO_MIN_SIZE, VIDEO_MAX_SIZE) == (480, 1920)
    # Full canvas at 1200: a 1600px one shrinks to 1200, a small one is not upscaled.
    big = Image.new("RGB", (1600, 1600), (10, 20, 30))
    frames = gif_frames(big, _preset(), frames=2, mode="phase", max_side=1200)
    assert max(frames[0].size) == 1200
    small = gif_frames(_img(256), _preset(), frames=2, mode="phase", max_side=1200)
    assert max(small[0].size) == 256


def test_save_gif_valid(tmp_path):
    frames = gif_frames(_img(), _preset(), frames=3, mode="phase")
    out = save_gif(frames, tmp_path / "a_anim.gif", fps=8)
    assert out.exists() and out.stat().st_size > 100
    with Image.open(out) as im:
        assert im.n_frames == 3
        assert im.format == "GIF"


def test_save_gif_empty_raises(tmp_path):
    import pytest

    from app.gif import save_gif

    with pytest.raises(ValueError):
        save_gif([], tmp_path / "x.gif")


def test_estimate():
    assert estimate_gif(6, 120, 120) == 6 * 120 * 120 // 2


def test_solve_hold_for_length():
    from app.gif import solve_hold_for_length

    hold, plan, fits = solve_hold_for_length(64, 1, 30, 7.5)
    assert (round(hold, 2), round(plan["actual_s"], 2), fits) == (2.7, 7.53, True)
    assert plan["total"] == 64 + 81 + 81  # transitions + equal holds
    assert plan["pad"] == 0  # never pads, Hold mandates
    hold, plan, fits = solve_hold_for_length(64, 1, 30, 60.0)
    assert hold == 3.0 and fits is False  # clamped: add Frames/chain
    hold, plan, fits = solve_hold_for_length(64, 1, 30, 0.5)
    assert hold == 0.0 and fits is False  # transitions alone overshoot
    hold, plan, fits = solve_hold_for_length(6, 1, 24, 4.0)
    assert abs(plan["actual_s"] - 4.0) < 0.01 and fits is True
    # Same target, higher fps: same seconds, more frames (quality only).
    hold2, plan2, fits2 = solve_hold_for_length(6, 1, 48, 4.0)
    assert abs(plan2["actual_s"] - 4.0) < 0.05 and fits2 is True
    assert plan2["total"] > plan["total"]


def test_plain_frames_frame_canvas_aspect():
    # Wide source + square doc: the canvas cover happens at full magnitude,
    # not on the side-fitted image (which used to shrink to the short side).
    wide = Image.new("RGB", (4000, 3000), (10, 20, 30))
    frames = gif_frames(wide, _preset(ratio="1:1"), frames=2, mode="both",
                        max_side=3000)
    assert frames[0].size == (3000, 3000)


def test_plain_frames_crop_applied_once():
    # Adjust crop used to be applied twice in the plain anim modes: `_canvas_a`
    # framed the still, then the pipeline `to_canvas` framed the framed copy
    # (zoom^2 plus a second focus shift -> tighter, off-center frames than the
    # editor box). `_canvas_a` also coerced focus 0 (a real edge position) to
    # 50. Frames must match the editor box: one crop, followed exactly.
    import numpy as np

    from app.canvas import crop_box_for

    # (source size, fx, fy): focus 0 is the reported case (top/left edge).
    cases = [((800, 1000), 43.0, 0.0), ((1000, 800), 0.0, 43.0)]
    for size, fx, fy in cases:
        src = Image.new("RGB", size, (0, 0, 0))
        bx, by, bw, bh = crop_box_for(*size, "custom", fx, fy, 1.7, 3000, 3000)
        mx, my = bx + bw // 2, by + bh // 2
        src.paste((255, 255, 255), (mx - 30, my - 30, mx + 30, my + 30))
        p = _preset(ratio="custom", crop_mode="cover", focus_x=fx, focus_y=fy,
                    crop_zoom=1.7, canvas_w=3000, canvas_h=3000, palette="BW")
        frames = gif_frames(src, p, frames=2, mode="phase", max_side=300)
        assert frames[0].size == (300, 300)  # not side/zoom (double crop)
        lum = np.asarray(frames[0].convert("L"), dtype=np.float32)
        ys, xs = np.mgrid[0:lum.shape[0], 0:lum.shape[1]]
        mask = lum > 128.0
        assert int(mask.sum()) > 200  # the subject actually made it in
        cx = float((xs * mask).sum() / mask.sum())
        cy = float((ys * mask).sum() / mask.sum())
        assert abs(cx - 150.0) < 8.0 and abs(cy - 150.0) < 8.0


def test_export_gif_matches_canvas_size(tmp_path):
    # Dialog promise ("{w}x{h}px (canvas)"): GIF == still dims end to end.
    from app.exporter import ExportSelection
    from app.services.export_service import export_full
    from PIL import Image as _I

    src = Image.new("RGB", (1200, 300), (200, 50, 90))
    p = _preset(ratio="1:1", export_size=600, gif_export=True,
                gif_frames=2, gif_size=600)
    sel = ExportSelection(image=True, anim=True, metadata=False)
    paths, _ = export_full(src, p, tmp_path, base="c", selection=sel,
                           gif_frames=2, gif_mode="both", gif_size=600, gif_fps=8)
    still = _I.open(paths["image"])
    gif = _I.open(paths["anim"])
    assert still.size == (600, 600)
    assert gif.size == still.size


def test_gif_end_to_end_bundle(tmp_path):
    from app.exporter import export_bundle

    p = _preset(gif_export=True, gif_frames=3)
    frames = gif_frames(_img(), p, frames=3, mode="both")
    paths = export_bundle(_img(), tmp_path, base="g", meta=p.meta(), gif_frames=frames)
    assert paths["anim"].exists()
    assert paths["anim"].suffix == ".gif"
    import json

    info = json.loads(paths["metadata"].read_text(encoding="utf-8"))
    assert info["gif"]["frames"] == 3
    assert info["params"]["gif"]["export"] is True


def test_plain_prefix_reused_once_per_call(monkeypatch):
    from PIL import Image
    import app.anim.frames as _f
    from app.gif import gif_frames
    from app.presets import Preset
    tiny = Image.new("RGB", (64, 64), (10, 20, 30))
    calls = {"canvas": 0}
    real_canvas = _f._canvas_a

    def counting(img, preset, side):
        calls["canvas"] += 1
        return real_canvas(img, preset, side)
    monkeypatch.setattr(_f, "_canvas_a", counting)
    gif_frames(tiny, Preset(name="t", method="bayer4", palette="SLIME"),
               frames=6, mode="both", max_side=64)
    assert calls["canvas"] == 1


def test_both_mix_deterministic_two_sizes():
    from PIL import Image
    from app.gif import gif_frames
    from app.presets import Preset
    tiny = Image.new("RGB", (64, 64), (90, 40, 140))
    p = Preset(name="t", method="bayer4", palette="SLIME")
    for mode in ("both", "mix"):
        for side in (64, 128):
            a = gif_frames(tiny, p, frames=6, mode=mode, max_side=side)
            b = gif_frames(tiny, p, frames=6, mode=mode, max_side=side)
            assert [x.tobytes() for x in a] == [x.tobytes() for x in b]


def test_sheen_off_and_loop_perfect():
    from app.fx import sheen_sweep

    img = _img()
    flat = list(img.get_flattened_data())
    assert list(sheen_sweep(img, progress=0.37, amount=0.0).get_flattened_data()) == flat
    a = sheen_sweep(img, progress=0.0, amount=8.0)
    b = sheen_sweep(img, progress=1.0, amount=8.0)
    assert list(a.get_flattened_data()) == list(b.get_flattened_data())
    mid = sheen_sweep(img, progress=0.5, amount=8.0)
    assert list(mid.get_flattened_data()) != flat


def test_hue_freezes_with_zero_motion():
    frozen = gif_frames(_img(), _preset(motion_amount=0.0), frames=3, mode="hue")
    assert all(
        list(x.get_flattened_data()) == list(y.get_flattened_data())
        for x, y in zip(frozen[1:], frozen[:-1])
    )
    moving = gif_frames(_img(), _preset(), frames=4, mode="hue")
    assert any(
        list(x.get_flattened_data()) != list(y.get_flattened_data())
        for x, y in zip(moving[1:], moving[:-1])
    )


# ---- from tests/test_apng.py: Pins for v2.x #8: animated APNG (Pillow-native, dialog-only extra). ----


def _frames():
    return [Image.new("RGB", (64, 64), (i * 40, 100, 150)) for i in range(3)]


def test_apng_roundtrip(tmp_path):
    # v2.x #8: same frames in, same frames out; first frame = still.
    from app.gif import save_apng

    out = save_apng(_frames(), tmp_path / "anim.png", fps=12)
    assert out.exists() and out.stat().st_size > 100
    back = Image.open(out)
    assert back.n_frames == 3
    assert getattr(back, "is_animated", False) is True
    for i, want in enumerate([(0, 100, 150), (40, 100, 150), (80, 100, 150)]):
        back.seek(i)
        assert back.convert("RGB").getpixel((0, 0)) == want


def test_apng_empty_raises(tmp_path):
    import pytest

    from app.gif import save_apng

    with pytest.raises(ValueError, match="no frames"):
        save_apng([], tmp_path / "empty.png")


def test_apng_estimate_and_name():
    # Size note: ~4x the GIF on dithered noise (measured 240px: 4.1x),
    # plan-only upper bound like the rest of the family.
    from app.exporter import APNG_SUFFIX, apng_name
    from app.gif import estimate_apng, estimate_gif

    assert apng_name("cover") == "cover_anim.png"
    assert APNG_SUFFIX == "_anim.png"
    assert estimate_apng(12, 3000, 3000) == estimate_gif(12, 3000, 3000) * 4
    assert estimate_apng(0, 64, 64) == 0


def test_export_service_apng(window, qt_app, tmp_path):
    # Dialog-only extra rides the GIF frames ({base}_anim.png).
    from app.exporter import ExportSelection, apng_name
    from app.presets import Preset
    from app.services.export_service import export_full

    def _img(w, h):
        im = Image.new("RGB", (w, h))
        px = im.load()
        for y in range(h):
            for x in range(w):
                px[x, y] = ((x * 3) % 256, (y * 3) % 256, 128)
        return im

    window.src = _img(64, 64)
    preset = Preset(
        name="t", method="bayer4", palette="SLIME", gif_export=False,
        gif_frames=2, export_size=64)
    sel = ExportSelection(
        image=True, thumb_1080p=False, vector=False, anim=False, metadata=False)
    paths, skipped = export_full(
        window.src, preset, tmp_path / "oa", base="m",
        selection=sel, apng=True, gif_frames=2, gif_size=64)
    assert paths["apng"].name == apng_name("m")
    assert paths["apng"].exists() and paths["apng"].stat().st_size > 100
    back = Image.open(paths["apng"])
    assert back.n_frames == 2


# ---- GIF exact palette path (hardening 2026-12): no color loss when union <= 128. ----


def test_gif_exact_palette_no_color_loss(tmp_path):
    from app.anim.io import save_gif
    pal = [(0, 0, 0), (255, 255, 255), (255, 0, 0), (0, 128, 255)]
    frames = [Image.new("RGB", (16, 16), pal[i % len(pal)]) for i in range(4)]
    out = save_gif(frames, tmp_path / "exact.gif", fps=8)
    back = Image.open(out)
    seen = set()
    for f in range(back.n_frames):
        back.seek(f)
        seen |= set(back.convert("RGB").get_flattened_data())
    assert seen == set(pal)


def test_gif_many_colors_still_uses_mediancut(tmp_path):
    # >128 colors: the exact path must bail and MEDIANCUT stays in charge.
    # Frames are deterministic noise (a solid frame 0 would make every
    # MEDIANCUT-mapped frame identical and Pillow would merge them).
    import random

    from app.anim.io import save_gif
    frames = [Image.frombytes("RGB", (32, 32), random.Random(i).randbytes(32 * 32 * 3))
              for i in range(200)]
    out = save_gif(frames, tmp_path / "many.gif", fps=8)
    back = Image.open(out)
    assert back.n_frames == len(frames)
    seen = set()
    for f in range(back.n_frames):
        back.seek(f)
        seen |= set(back.convert("RGB").get_flattened_data())
    assert len(seen) <= 128  # lossy fallback: not the exact union
    # Honest selection check: the fallback output equals the old MEDIANCUT path.
    base = frames[0].quantize(colors=128, method=Image.MEDIANCUT, dither=Image.NONE)
    ref = [base] + [f.quantize(palette=base, dither=Image.NONE) for f in frames[1:]]
    for i, want in enumerate(ref):
        back.seek(i)
        assert back.convert("RGB").tobytes() == want.convert("RGB").tobytes()


def test_gif_exact_palette_pixel_budget(monkeypatch):
    # Over budget: no scan, straight to the MEDIANCUT fallback.
    import app.anim.io as io

    frame = Image.new("RGB", (16, 16), (1, 2, 3))
    monkeypatch.setattr(io, "_GIF_EXACT_PIXELS", 100)
    assert io._exact_gif_palette([frame], 16, 16) is None
    monkeypatch.setattr(io, "_GIF_EXACT_PIXELS", 256)
    assert io._exact_gif_palette([frame], 16, 16) is not None


def test_gif_exact_palette_union_cap_across_frames():
    # Each frame fits 128, but the union does not: fallback (no silent loss).
    import app.anim.io as io

    a = Image.new("RGB", (16, 8))
    b = Image.new("RGB", (16, 8))
    a.putdata([(i, 0, 0) for i in range(128)])
    b.putdata([(0, i, 0) for i in range(128)])
    assert io._exact_gif_palette([a], 16, 8) is not None
    assert io._exact_gif_palette([a, b], 16, 8) is None


def test_gif_exact_palette_keeps_near_colors(tmp_path):
    # Pillow's palette quantize uses a ~6-bit/channel cache in 13.x: (100,100,100)
    # and (101,101,101) used to collapse into one index. Exact lookup must keep both.
    from app.anim.io import save_gif
    colors = [(100, 100, 100), (101, 101, 101)]
    frame = Image.new("RGB", (8, 8))
    frame.putdata([colors[i % 2] for i in range(64)])
    out = save_gif([frame], tmp_path / "near.gif", fps=8)
    back = Image.open(out)
    seen = set(back.convert("RGB").get_flattened_data())
    assert seen == set(colors)


def test_gif_exact_palette_128_gray_ramp(tmp_path):
    # 128 steps of 2: the whole palette must survive, not a cached approximation.
    from app.anim.io import save_gif
    ramp = [(v, v, v) for v in range(0, 256, 2)]
    frame = Image.new("RGB", (16, 8))
    frame.putdata([ramp[i % len(ramp)] for i in range(128)])
    out = save_gif([frame], tmp_path / "ramp.gif", fps=8)
    back = Image.open(out)
    seen = set(back.convert("RGB").get_flattened_data())
    assert seen == set(ramp)
    assert len(seen) == 128


def test_gif_exact_palette_preserves_asymmetric_layout(tmp_path):
    # Exact path must be pixel-exact, not just color-set-equal: an
    # asymmetric 8x4 pattern must come back in the same positions.
    from app.anim.io import save_gif
    colors = [(0, 0, 0), (255, 255, 255), (255, 0, 0), (0, 128, 255)]
    frame = Image.new("RGB", (8, 4))
    frame.putdata([colors[(3 * x + y) % len(colors)]
                   for y in range(4) for x in range(8)])
    out = save_gif([frame], tmp_path / "asym.gif", fps=8)
    back = Image.open(out)
    assert (back.convert("RGB").get_flattened_data()
            == frame.get_flattened_data())


def test_gif_exact_miss_falls_back_to_mediancut(monkeypatch, tmp_path):
    # If the index map ever sees a color outside the union, the whole save
    # must take the MEDIANCUT fallback (compare against that reference).
    import app.anim.io as io
    from app.anim.io import save_gif

    real = io._exact_gif_palette

    def drop_last(frames, w, h):
        got = real(frames, w, h)
        if got is None:
            return None
        pal, keys = got
        return pal, keys[:-1]

    monkeypatch.setattr(io, "_exact_gif_palette", drop_last)
    frame0 = Image.new("RGB", (16, 8))
    frame0.putdata([(i % 127, 0, 0) for i in range(128)])
    frame1 = frame0.copy()
    frame1.putpixel((0, 0), (255, 255, 255))  # last sorted key: dropped above
    frames = [frame0, frame1]
    out = save_gif(frames, tmp_path / "miss.gif", fps=8)
    base = frame0.quantize(colors=128, method=Image.MEDIANCUT, dither=Image.NONE)
    ref = [base, frame1.quantize(palette=base, dither=Image.NONE)]
    back = Image.open(out)
    assert back.n_frames == len(frames)
    for i, want in enumerate(ref):
        back.seek(i)
        assert back.convert("RGB").tobytes() == want.convert("RGB").tobytes()


def test_mp4_only_stream_renders_at_mp4_side(monkeypatch, tmp_path):
    # A long MP4-only clip renders at its output size, not at the doc:
    # a 3000px doc at 720p used to pay every frame at 3000px.
    from PIL import Image

    from app.exporter import ExportSelection
    from app.presets import Preset
    from app.services import export_service as es

    calls = {}

    def fake_iter(img, preset, n, mode="both", max_side=None, fps=None,
                  envelopes=None):
        calls["max_side"] = max_side
        for _ in range(3):
            yield Image.new("RGB", (8, 8))

    monkeypatch.setattr("app.anim.frames.iter_plain_frames", fake_iter)
    monkeypatch.setattr(es, "render_full",
                        lambda src, preset, dpi=300: Image.new("RGB", (3000, 3000)))
    monkeypatch.setattr(es, "export_with_options", lambda *a, **k: ({}, []))
    written = {}

    def fake_write(it, path, fps=24, quality=8):
        written["n"] = sum(1 for _ in it)
        return path, written["n"]

    monkeypatch.setattr("app.video_io.write_mp4_iter", fake_write)

    preset = Preset(name="t", method="bayer4", palette="SLIME")
    sel = ExportSelection(image=False, thumb_1080p=False, vector=False,
                          anim=False, metadata=False)
    es.export_full(Image.new("RGB", (64, 64)), preset, tmp_path / "o", base="v",
                   selection=sel, mp4=True, gif_frames=1200, gif_mode="both",
                   gif_size=3000, mp4_size="720p")
    assert calls["max_side"] == 720
    assert written["n"] == 3


def test_mp4_only_list_renders_at_mp4_side(monkeypatch, tmp_path):
    # Short MP4-only clips (list path) also render at the MP4 size.
    from PIL import Image

    from app.exporter import ExportSelection
    from app.presets import Preset
    from app.services import export_service as es

    calls = {}

    def fake_gif(img, preset, frames=6, mode="both", max_side=None,
                 pingpong=None, img_b=None, fps=None, envelopes=None):
        calls["max_side"] = max_side
        return [Image.new("RGB", (8, 8)) for _ in range(int(frames))]

    monkeypatch.setattr("app.gif.gif_frames", fake_gif)
    monkeypatch.setattr(es, "render_full",
                        lambda src, preset, dpi=300: Image.new("RGB", (3000, 3000)))
    monkeypatch.setattr(es, "export_with_options", lambda *a, **k: ({}, []))
    monkeypatch.setattr("app.video_io.write_mp4",
                        lambda frames, path, fps=24, quality=8: path)

    preset = Preset(name="t", method="bayer4", palette="SLIME")
    sel = ExportSelection(image=False, thumb_1080p=False, vector=False,
                          anim=False, metadata=False)
    es.export_full(Image.new("RGB", (64, 64)), preset, tmp_path / "o", base="v2",
                   selection=sel, mp4=True, gif_frames=4, gif_mode="both",
                   gif_size=3000, mp4_size="720p")
    assert calls["max_side"] == 720


def test_list_formats_keep_doc_side_for_mp4(monkeypatch, tmp_path):
    # GIF/WebP/APNG share the frame list: it must stay at the doc size.
    from PIL import Image

    from app.exporter import ExportSelection
    from app.presets import Preset
    from app.services import export_service as es

    calls = {}

    def fake_gif(img, preset, frames=6, mode="both", max_side=None,
                 pingpong=None, img_b=None, fps=None, envelopes=None):
        calls["max_side"] = max_side
        return [Image.new("RGB", (8, 8)) for _ in range(int(frames))]

    monkeypatch.setattr("app.gif.gif_frames", fake_gif)
    monkeypatch.setattr(es, "render_full",
                        lambda src, preset, dpi=300: Image.new("RGB", (3000, 3000)))
    monkeypatch.setattr(es, "export_with_options", lambda *a, **k: ({}, []))
    monkeypatch.setattr("app.video_io.write_mp4",
                        lambda frames, path, fps=24, quality=8: path)

    preset = Preset(name="t", method="bayer4", palette="SLIME")
    sel = ExportSelection(image=False, thumb_1080p=False, vector=False,
                          anim=True, metadata=False)
    es.export_full(Image.new("RGB", (64, 64)), preset, tmp_path / "o", base="v3",
                   selection=sel, mp4=True, gif_frames=4, gif_mode="both",
                   gif_size=3000, mp4_size="720p")
    assert calls["max_side"] == 3000


def test_export_progress_reports_still_and_video(monkeypatch, tmp_path):
    from PIL import Image

    from app.exporter import ExportSelection
    from app.presets import Preset
    from app.services import export_service as es

    def fake_iter(img, preset, n, mode="both", max_side=None, fps=None,
                  envelopes=None):
        for _ in range(3):
            yield Image.new("RGB", (8, 8))

    monkeypatch.setattr("app.anim.frames.iter_plain_frames", fake_iter)
    monkeypatch.setattr(es, "render_full",
                        lambda src, preset, dpi=300: Image.new("RGB", (1080, 1080)))
    monkeypatch.setattr(es, "export_with_options", lambda *a, **k: ({}, []))
    monkeypatch.setattr("app.video_io.write_mp4_iter",
                        lambda it, path, fps=24, quality=8: (path, sum(1 for _ in it)))

    events = []
    preset = Preset(name="t", method="bayer4", palette="SLIME")
    sel = ExportSelection(image=False, thumb_1080p=False, vector=False,
                          anim=False, metadata=False)
    es.export_full(Image.new("RGB", (64, 64)), preset, tmp_path / "o", base="v4",
                   selection=sel, mp4=True, gif_frames=1200, gif_mode="both",
                   gif_size=1080, mp4_size="1080p",
                   progress=lambda stage, done, total: events.append((stage, done, total)))
    assert ("still", 1, 1) in events
    assert any(stage == "video" and total == 1200 for stage, _d, total in events)


def test_list_budget_note_flags_count_and_ram():
    # The dialog warns before the render: GIF/WebP/APNG build one list at
    # document size, so over the count/RAM budget they are skipped while
    # the MP4 still streams. The note must say so up front.
    from app.ui.export_plan import _list_budget_note

    count_note = _list_budget_note(1200, 3000, 3000)
    assert "1200f" in count_note and "will be skipped" in count_note
    ram_note = _list_budget_note(500, 3000, 3000)
    assert "List formats" in ram_note and "GB" in ram_note and "will be skipped" in ram_note
    assert _list_budget_note(120, 1080, 1080) == ""


def test_iter_gif_frames_matches_list_path():
    # F2b streaming: same pixels as gif_frames, no list materialized.
    import inspect

    from app.anim.frames import iter_gif_frames
    p = _preset(motion_amount=1.0)
    stream = iter_gif_frames(_img(64), p, frames=4, mode="both", max_side=64)
    assert inspect.isgenerator(stream)
    got = [f.tobytes() for f in stream]
    listed = [f.tobytes() for f in gif_frames(
        _img(64), p, frames=4, mode="both", max_side=64, pingpong=False)]
    assert got == listed


def test_iter_gif_frames_rejects_pingpong_and_over_cap_before_frames():
    import pytest

    from app.anim.frames import iter_gif_frames
    p = _preset()
    stream = iter_gif_frames(_img(64), p, frames=4, mode="both",
                             max_side=64, pingpong=True)
    with pytest.raises(ValueError, match="[Pp]ing"):
        next(stream)
    # Over the list cap the budget refuses before any frame is yielded.
    stream = iter_gif_frames(_img(64), p, frames=901, mode="both", max_side=64)
    with pytest.raises(ValueError, match="[Gg][Ii][Ff]"):
        next(stream)


def test_plain_frames_reuse_base_when_only_post_varies(monkeypatch):
    # F2c: motion_amount=0 freezes phase/hue, so every frame shares one
    # base; the FX stack still applies per frame on the cached base.
    from app.anim.frames import iter_plain_frames
    import app.pipeline as pipeline

    calls = {"n": 0}
    real_base = pipeline.render_base

    def counting(img, spec):
        calls["n"] += 1
        return real_base(img, spec)

    monkeypatch.setattr(pipeline, "render_base", counting)
    p = _preset(motion_amount=0.0, vignette=70.0,
                fx_stack=[{"id": "vignette", "enabled": True}])
    frames = list(iter_plain_frames(_img(64), p, n=3, mode="hue", max_side=64))
    assert calls["n"] == 1
    # Stack never mutates the cached base: all frames byte-identical.
    assert frames[0].tobytes() == frames[1].tobytes() == frames[2].tobytes()


def test_plain_frames_base_busts_when_phase_or_hue_moves(monkeypatch):
    from app.anim.frames import iter_plain_frames
    import app.pipeline as pipeline

    calls = {"n": 0}
    real_base = pipeline.render_base

    def counting(img, spec):
        calls["n"] += 1
        return real_base(img, spec)

    monkeypatch.setattr(pipeline, "render_base", counting)
    # Marching phase changes the base every frame.
    p = _preset(motion_amount=1.0)
    frames = list(iter_plain_frames(_img(64), p, n=4, mode="phase", max_side=64))
    assert calls["n"] == 4
    assert len({f.tobytes() for f in frames}) > 1
    # Hue swing changes pre_hue (a base field) every frame.
    calls["n"] = 0
    list(iter_plain_frames(_img(64), p, n=4, mode="hue", max_side=64))
    assert calls["n"] == 4


def test_export_dialog_warns_list_budget_before_render(qt_app, tmp_path):
    from PIL import Image

    from app.ui.export_dialog import ExportDialog
    from tests.conftest import close_dialog

    dlg = ExportDialog(Image.new("RGB", (64, 64)), {"ratio": "1:1"},
                       base="d", out_dir=str(tmp_path), gif_frames=1200)
    try:
        dlg.chk_anim.setChecked(True)
        dlg._refresh_plan()
        text = dlg.lbl_exists.text()
        assert "will be skipped" in text and "MP4 still exports" in text
    finally:
        close_dialog(dlg)
