from __future__ import annotations


import pytest


from PIL import Image


"""Clip/video ingest pins (import, async worker, ingress, long streaming, resquality, strip). (merged dic-2026, 0 tests removed)."""


# ---- from tests/test_clip.py: v2.0 Fase A: clip import (session-only, cap 120f, 720p proxy) + trim. ----


def _anim(path, n=6, size=(64, 48)):
    frames = []
    for i in range(n):
        frames.append(Image.new("RGB", size, (i * 37 % 256, 40, 90)))
    frames[0].save(str(path), save_all=True, append_images=frames[1:],
                   duration=100, loop=0)
    return path


def test_import_gif_proxy_and_caps(tmp_path):
    from app.clip import CLIP_MAX_FRAMES, import_clip

    src = _anim(tmp_path / "c.gif", n=6)
    frames, info = import_clip(src)
    assert len(frames) == 6 and info["frames"] == 6
    assert info["fps"] == 10  # 100ms -> 10fps
    assert info["truncated"] is False
    assert max(frames[0].size) <= 720
    # cap respected: 200-frame gif trims to CLIP_MAX_FRAMES
    big = _anim(tmp_path / "big.gif", n=8)
    f2, i2 = import_clip(big, max_frames=5)
    assert len(f2) == 5 and i2["truncated"] is True
    assert CLIP_MAX_FRAMES == 120


def test_import_rejects_bad_path_and_ext(tmp_path):
    from app.clip import import_clip

    with pytest.raises(FileNotFoundError):
        import_clip(tmp_path / "missing.mp4")
    bad = tmp_path / "x.png"
    Image.new("RGB", (8, 8)).save(bad)
    with pytest.raises(ValueError):
        import_clip(bad)


def test_import_deterministic(tmp_path):
    from app.clip import import_clip

    src = _anim(tmp_path / "d.webp", n=4, size=(48, 32))
    f1, _ = import_clip(src)
    f2, _ = import_clip(src)
    assert len(f1) == len(f2) == 4
    for a, b in zip(f1, f2):
        assert a.tobytes() == b.tobytes()


def test_trim_range_and_errors():
    from app.clip import trim_clip

    frames = [Image.new("RGB", (8, 8), (i, 0, 0)) for i in range(5)]
    sub = trim_clip(frames, 1, 3)
    assert len(sub) == 3
    assert sub[0].getpixel((0, 0)) == (1, 0, 0)
    # clamps to bounds
    assert len(trim_clip(frames, -9, 99)) == 5
    with pytest.raises(ValueError):
        trim_clip(frames, 3, 1)
    with pytest.raises(ValueError):
        trim_clip([], 0, 0)


def test_missing_backend_raises_clean(tmp_path, monkeypatch):
    from app import clip as _clip
    from app.video_io import VideoBackendMissing

    monkeypatch.setattr(_clip, "has_clip_io", lambda: False)
    with pytest.raises(VideoBackendMissing):
        _clip.import_clip(tmp_path / "c.mp4")


def _gradient(w=48, h=32):
    import numpy as np

    x = np.tile(np.linspace(0, 255, w, dtype=np.uint8), (h, 1))
    arr = np.stack([x, x, x], axis=-1)
    return Image.fromarray(arr, "RGB")


def test_dither_deterministic_and_recipe():
    from app.clip import dither_clip
    from app.presets import Preset

    frames = [_gradient(), _gradient()]
    p = Preset(name="t", method="bayer4", palette="BW", grain=8.0)
    a = dither_clip(frames, p)
    b = dither_clip(frames, p)
    assert len(a) == 2
    for x, y in zip(a, b):
        assert x.tobytes() == y.tobytes()
    q = Preset(name="t", method="floyd", palette="BW", grain=8.0)
    c = dither_clip(frames, q)
    assert any(x.tobytes() != y.tobytes() for x, y in zip(a, c))


def test_dither_index_seed_flicker():
    from app.clip import dither_clip
    from app.presets import Preset

    same = [Image.new("RGB", (32, 32), (120, 120, 120))] * 2
    grainy = Preset(name="t", method="bayer4", palette="BW", grain=30.0)
    out = dither_clip(same, grainy)
    assert out[0].tobytes() != out[1].tobytes()  # flicker aesthetic
    clean = Preset(name="t", method="bayer4", palette="BW")
    flat = dither_clip(same, clean)
    assert flat[0].tobytes() == flat[1].tobytes()  # no seeds -> stable
    with pytest.raises(ValueError):
        dither_clip([], clean)


def test_frame_zip_sequence(tmp_path):
    import zipfile

    from app.clip import save_clip_zip

    frames = [Image.new("RGB", (16, 12), (i * 40, 0, 0)) for i in range(3)]
    out = save_clip_zip(frames, tmp_path / "clip_frames.zip")
    assert out.is_file()
    with zipfile.ZipFile(out) as zf:
        assert zf.namelist() == ["frame_0001.png", "frame_0002.png", "frame_0003.png"]
        first = Image.open(__import__("io").BytesIO(zf.read("frame_0001.png")))
        assert first.size == (16, 12)
    with pytest.raises(ValueError):
        save_clip_zip([], tmp_path / "empty.zip")


def _wav_clip(path, secs=1.0, rate=8000):
    import math
    import struct
    import wave

    n = int(secs * rate)
    with wave.open(str(path), "w") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        for i in range(n):
            v = int(12000 * math.sin(2 * math.pi * 440 * i / rate))
            w.writeframes(struct.pack("<h", v))
    return path


def test_mp4_silent_and_mux(tmp_path):
    pytest.importorskip("imageio_ffmpeg")
    from app.clip import mux_soundtrack, write_clip_mp4
    from app.video_io import has_video

    if not has_video():
        pytest.skip("no video backend")
    frames = [Image.new("RGB", (64, 48), (i * 60, 20, 20)) for i in range(4)]
    silent = write_clip_mp4(frames, tmp_path / "clip.mp4", fps=10)
    assert silent.is_file() and silent.stat().st_size > 500
    track = _wav_clip(tmp_path / "track.wav")
    final = mux_soundtrack(silent, track, tmp_path / "clip_music.mp4")
    assert final.is_file() and final.stat().st_size > 500
    with pytest.raises(FileNotFoundError):
        mux_soundtrack(silent, tmp_path / "missing.wav", tmp_path / "x.mp4")
    with pytest.raises(FileNotFoundError):
        mux_soundtrack(tmp_path / "missing.mp4", track, tmp_path / "y.mp4")


def test_import_mp4_when_backend(tmp_path):
    pytest.importorskip("imageio_ffmpeg")
    from app.clip import import_clip
    from app.video_io import has_video

    if not has_video():
        pytest.skip("no video backend")
    import imageio.v2 as iio2

    import numpy as np

    path = str(tmp_path / "c.mp4")
    w = iio2.get_writer(path, fps=10, codec="libx264", macro_block_size=2)
    for i in range(4):
        w.append_data(np.full((48, 64, 3), (i * 50) % 256, dtype=np.uint8))
    w.close()
    frames, info = import_clip(path)
    assert len(frames) == 4 and info["frames"] == 4
    assert max(frames[0].size) <= 720
    assert info["start_s"] == 0.0


def test_inpoint_seek_gif_skips_frames(tmp_path):
    """GIF in-point: start_s skips round(start*fps) frames, stays honest."""
    from app.clip import import_clip

    src = _anim(tmp_path / "s.gif", n=10)  # 10fps, 1.0s long
    base, binfo = import_clip(src)
    assert binfo["source_duration"] == pytest.approx(1.0)
    assert binfo["start_s"] == 0.0 and binfo["truncated"] is False
    # 0.3s @10fps -> skip 3 frames, first pixel differs.
    seek, sinfo = import_clip(src, start_s=0.3)
    assert len(seek) == 7 and sinfo["start_s"] == pytest.approx(0.3)
    assert sinfo["truncated"] is True
    assert seek[0].tobytes() == base[3].tobytes()
    assert seek[0].tobytes() != base[0].tobytes()
    with pytest.raises(ValueError):
        import_clip(src, start_s=99.0)


def test_vfr_normalized_to_honest_cfr(tmp_path):
    """VFR sources must not explode: output is CFR at the rounded rate."""
    pytest.importorskip("imageio_ffmpeg")
    import subprocess

    from imageio_ffmpeg import get_ffmpeg_exe

    from app.clip import import_clip
    from app.video_io import has_video

    if not has_video():
        pytest.skip("no video backend")
    import imageio.v2 as iio2

    import numpy as np

    cfr = str(tmp_path / "cfr.mp4")
    w = iio2.get_writer(cfr, fps=10, codec="libx264", macro_block_size=2)
    for i in range(30):
        w.append_data(np.full((48, 64, 3), (i * 8) % 256, dtype=np.uint8))
    w.close()
    vfr = str(tmp_path / "vfr.mp4")
    rc = subprocess.run([get_ffmpeg_exe(), "-y", "-i", cfr, "-vf",
                         r"setpts=if(gte(N\,10)\,PTS*2\,PTS)",
                         "-fps_mode", "vfr", "-c:v", "libx264",
                         "-pix_fmt", "yuv420p", vfr],
                        capture_output=True).returncode
    assert rc == 0

    # Native imageio pass duplicates: 30 real frames read back as ~57.
    r = iio2.get_reader(vfr)
    assert sum(1 for _ in r) > 40
    r.close()

    # Normalized: ~duration x N frames, no explosion, real-time length.
    frames, info = import_clip(vfr)
    assert info["fps"] == 5  # round(5.36) of the VFR probe
    assert len(frames) == pytest.approx(info["source_duration"] * 5, abs=3)
    assert len(frames) < 40
    assert info["truncated"] is False  # whole short clip fits in the cap

    # CFR sources pass through untouched (same count, same pixels).
    c0, i0 = import_clip(cfr)
    assert (len(c0), i0["fps"]) == (30, 10)
    r = iio2.get_reader(cfr)
    raw = [f.tobytes() for f in r]
    r.close()
    assert [f.tobytes() for f in c0] == raw


def test_inpoint_seek_mp4_uses_input_ss_and_clamps(tmp_path, monkeypatch):
    """MP4 in-point goes through input -ss; past-the-end fails clean."""
    pytest.importorskip("imageio_ffmpeg")
    import numpy as np

    from app import clip as _clip
    from app.video_io import has_video

    if not has_video():
        pytest.skip("no video backend")
    seen = {}

    class FakeReader:
        def __init__(self, **kw):
            seen.update(kw)

        def get_meta_data(self):
            return {"fps": 10, "nframes": 40, "size": (64, 48),
                    "duration": 4.0}

        def __iter__(self):
            for _ in range(40):
                yield np.zeros((48, 64, 3), dtype=np.uint8)

        def close(self):
            pass

    import imageio.v2 as iio2

    monkeypatch.setattr(iio2, "get_reader", lambda *a, **k: FakeReader(**k))
    frames, fps, truncated, start, duration = _clip._read_mp4("x.mp4", 10, 64, 1.5)
    assert seen.get("input_params") == ["-ss", "1.500"]
    assert (start, duration, truncated) == (1.5, 4.0, True)
    assert len(frames) == 10 and fps == 10
    with pytest.raises(ValueError):
        _clip._read_mp4("x.mp4", 10, 64, 99.0)


# ---- from tests/test_clip_async.py: Pins for async clip preview (P0): worker pixels, tokens, coalescing. ----


class _Sig:
    def __init__(self):
        self.cbs = []

    def connect(self, fn):
        self.cbs.append(fn)

    def fire(self, *a):
        for fn in list(self.cbs):
            fn(*a)


class _FakeWorker:
    launched = []

    def __init__(self, frame, preset, index, n, key, token,
                 envelopes=None, dpi=300, parent=None):
        self.captured = {"index": int(index), "n": int(n), "key": key,
                         "token": int(token), "envelopes": dict(envelopes or {})}
        self.finished_ok = _Sig()
        self.finished_err = _Sig()
        self._running = True
        _FakeWorker.launched.append(self)

    def isRunning(self):
        return self._running

    def start(self):
        pass

    def finish(self, image):
        self._running = False
        self.finished_ok.fire(image, self.captured["index"],
                              self.captured["key"], self.captured["token"])


def _fake_env(monkeypatch):
    from app.ui import clip_controller as cc

    _FakeWorker.launched.clear()
    retired = []
    monkeypatch.setattr("app.ui.preview_worker.ClipFrameWorker", _FakeWorker)
    import app.ui.thread_safe as _ts

    monkeypatch.setattr(_ts, "retire", lambda w: retired.append(w))
    return cc, retired


def _open_clip_async(window):
    from PIL import Image as Img

    from app.ui import clip_controller as cc

    gif = window.out_dir.parent / "async.gif"
    frames = [Img.new("RGB", (48, 48), (i * 40 % 256, 30, 90)) for i in range(6)]
    frames[0].save(str(gif), save_all=True, append_images=frames[1:],
                   duration=100, loop=0)
    assert cc.open_path(window, gif) is True
    return gif


def test_worker_pixels_match_sync(window, monkeypatch):
    from app.ui.preview_worker import render_clip_frame

    _open_clip_async(window)
    preset = window.current_params()
    frame = window._clip_frames[2]
    assert (render_clip_frame(frame, preset, 2, 6).tobytes()
            == render_clip_frame(frame, preset, 2, 6).tobytes())
    env = {"grain": {"kind": "ramp", "v0": 0, "v1": 100.0}}
    a = render_clip_frame(frame, preset, 0, 6, env)
    b = render_clip_frame(frame, preset, 5, 6, env)
    assert a.tobytes() != b.tobytes()


def test_recipe_key_includes_envelopes(window):
    from app.ui import clip_controller as cc

    _open_clip_async(window)
    flat = cc._recipe_key(window)
    window._envelopes = {"grain": {"kind": "ramp", "v0": 0, "v1": 100.0}}
    assert cc._recipe_key(window) != flat


def test_preview_applies_envelopes(window):
    from app.ui import clip_controller as cc

    _open_clip_async(window)
    flat = cc.dithered_frame(window, 5)
    window._clip_dither_cache.clear()
    window._envelopes = {"grain": {"kind": "ramp", "v0": 0, "v1": 100.0}}
    curved = cc.dithered_frame(window, 5)
    assert curved.tobytes() != flat.tobytes()


def test_request_coalesces_and_drains(window, monkeypatch):
    from app.ui.preview_worker import render_clip_frame

    cc, _retired = _fake_env(monkeypatch)
    _open_clip_async(window)
    # open_path stops (token bump) then scrubs 0 -> fake#1 in flight.
    t0 = int(window._clip_token)
    assert len(_FakeWorker.launched) == 1
    assert _FakeWorker.launched[0].captured["token"] == t0
    # Rapid scrub: no new thread, pending just moves.
    assert cc.scrub(window, 2) is None
    assert window._clip_pending == 2
    assert cc.scrub(window, 5) is None
    assert len(_FakeWorker.launched) == 1
    assert window._clip_pending == 5
    # Slider follows now (async contract), canvas waits for pixels.
    assert int(window.sld_clip.value()) == 5
    # fake#1 lands: stale index -> cached, not painted; pending drains.
    img0 = render_clip_frame(window._clip_frames[0], window.current_params(),
                             0, 6, window._envelopes)
    _FakeWorker.launched[0].finish(img0)
    assert len(_FakeWorker.launched) == 2  # pending 5 launched (token t0+1)
    assert _FakeWorker.launched[1].captured["token"] == t0 + 1
    assert window.sld_clip.value() == 5
    # fake#2 lands on the wanted index -> painted.
    img5 = render_clip_frame(window._clip_frames[5], window.current_params(),
                             5, 6, window._envelopes)
    _FakeWorker.launched[1].finish(img5)
    assert window.lbl_res.pixmap() is not None
    assert window._clip_pending is None


def test_stale_token_never_paints(window, monkeypatch):
    from PIL import Image as Img

    from app.ui import clip_controller as cc

    painted = []
    monkeypatch.setattr(cc, "_paint_clip_frame",
                        lambda w, image, idx: painted.append(int(idx)))
    _fake_env(monkeypatch)
    _open_clip_async(window)
    w0 = _FakeWorker.launched[0]
    cc.request_clip_frame(window, 4)  # coalesced behind fake#0
    cc.stop(window)  # pause/close bumps the token
    w0.finish(Img.new("RGB", (48, 48), (9, 9, 9)))
    assert painted == []
    assert 4 not in (window._clip_dither_cache or {})


# ---- from tests/test_clip_ingress.py: Pins for video ingress (P1): container whitelist + track probe. ----


def _mov_ingress(path, n=8, size=(160, 90), fps=24):
    pytest_mod = __import__("pytest")
    pytest_mod.importorskip("imageio_ffmpeg")
    import numpy as np
    from PIL import Image as Img
    import imageio.v2 as iio2

    wr = iio2.get_writer(str(path), fps=fps, codec="libx264", quality=8,
                         macro_block_size=2)
    for i in range(n):
        wr.append_data(np.asarray(Img.new("RGB", size, (i * 30 % 256, 40, 90))))
    wr.close()


def _wav_ingress(path, seconds=2.0, rate=8000):
    import math
    import wave

    frames = int(seconds * rate)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(b"".join(
            int(10000 * math.sin(2 * math.pi * 440 * i / rate))
            .to_bytes(2, "little", signed=True)
            for i in range(frames)))


def test_mov_imports_like_mp4(tmp_path):
    pytest_mod = __import__("pytest")
    pytest_mod.importorskip("imageio_ffmpeg")
    from app.clip import import_clip
    from app.video_io import has_video

    if not has_video():
        pytest_mod.skip("no video backend")
    p = tmp_path / "c.mov"
    _mov_ingress(p)
    frames, info = import_clip(p)
    assert len(frames) == 8
    assert info["fps"] == 24
    assert frames[0].size[0] <= 720


def test_bad_container_still_rejected(tmp_path):
    from app.clip import import_clip

    p = tmp_path / "c.txt"
    p.write_text("nope")
    try:
        import_clip(p)
    except ValueError as e:
        assert "clip must be" in str(e)
    else:
        raise AssertionError("expected ValueError")


def test_audio_duration_wav(tmp_path):
    from app.clip import audio_duration

    p = tmp_path / "t.wav"
    _wav_ingress(p, seconds=2.0)
    dur = audio_duration(p)
    assert dur is not None and abs(dur - 2.0) < 0.1
    assert audio_duration(tmp_path / "missing.wav") is None


def test_track_fit_note_cases():
    from app.clip import track_fit_note

    assert track_fit_note(None, 10.0) == ""
    assert track_fit_note(3.0, None) == ""
    assert track_fit_note(10.0, 10.2) == ""
    short = track_fit_note(3.0, 10.0)
    assert "silence" in short and "3.0s" in short and "10.0s" in short
    long = track_fit_note(12.0, 10.0)
    assert "cut at the clip end" in long


# ---- from tests/test_clip_long.py: Pins for long-clip streaming (Fase A): windowed source reads + plan. ----


def _gif(path, n=10, size=48):
    from PIL import Image as Img

    frames = [Img.new("RGB", (size, size), (i * 25 % 256, 40, 90)) for i in range(n)]
    frames[0].save(str(path), save_all=True, append_images=frames[1:],
                   duration=100, loop=0)
    return frames


def test_anim_window_matches_single_read(tmp_path):
    from app.clip import _read_anim_frames, import_clip

    p = tmp_path / "w.gif"
    src = _gif(p, n=10)
    frames, _info = import_clip(p)
    assert len(frames) == 10
    part, fps, total = _read_anim_frames(p, 3, 4, 720)
    assert total == 10
    assert [f.tobytes() for f in part] == [f.tobytes() for f in src[3:7]]
    assert fps == 10


def test_iter_source_frames_streams_gif(tmp_path):
    from app.clip import import_clip, iter_source_frames

    p = tmp_path / "s.gif"
    _gif(p, n=10)
    full, _ = import_clip(p)
    assert [f.tobytes() for f in iter_source_frames(p)] == [f.tobytes() for f in full]
    # Windowed: max_total=4 yields the 4-frame prefix, same bytes.
    assert [f.tobytes() for f in iter_source_frames(p, max_total=4)] == \
        [f.tobytes() for f in full[:4]]
    # In-point: start_s=0.3 skips 3 frames at 10fps.
    assert [f.tobytes() for f in iter_source_frames(p, start_s=0.3)] == \
        [f.tobytes() for f in full[3:]]


def test_clip_full_length_plan_gif(tmp_path):
    from app.clip import clip_full_length

    p = tmp_path / "plan.gif"
    _gif(p, n=10)
    plan = clip_full_length(p)
    assert plan["fps"] == 10
    assert plan["total_frames"] == 10
    assert plan["capped"] is False
    capped = clip_full_length(p, max_total=4)
    assert capped["total_frames"] == 4
    assert capped["capped"] is True


def test_iter_dither_source_matches_ram_render(tmp_path):
    from app.clip import dither_clip, import_clip, iter_dither_source
    from app.presets import Preset

    p = tmp_path / "d.gif"
    _gif(p, n=6)
    preset = Preset(name="l", method="bayer4", palette="BW", grain=30.0)
    frames, _ = import_clip(p)
    ram = dither_clip(list(frames), preset)
    streamed = list(iter_dither_source(p, preset))
    assert [f.tobytes() for f in streamed] == [f.tobytes() for f in ram]
    # Same with a grain ramp: identical to the RAM path over the range.
    env = {"grain": {"kind": "ramp", "v0": 0, "v1": 100.0}}
    ram_e = dither_clip(list(frames), preset, envelopes=env)
    streamed_e = list(iter_dither_source(p, preset, envelopes=env))
    assert [f.tobytes() for f in streamed_e] == [f.tobytes() for f in ram_e]


def test_write_clip_mp4_long_gif(tmp_path):
    pytest_mod = __import__("pytest")
    pytest_mod.importorskip("imageio_ffmpeg")
    from app.clip import write_clip_mp4_long
    from app.presets import Preset
    from app.video_io import has_video

    if not has_video():
        pytest_mod.skip("no video backend")
    p = tmp_path / "m.gif"
    _gif(p, n=6)
    preset = Preset(name="l", method="bayer4", palette="BW")
    out, n = write_clip_mp4_long(p, tmp_path / "long.mp4", preset, fps=10)
    assert n == 6
    assert out.stat().st_size > 500


def test_mp4_windows_are_contiguous(tmp_path):
    """Adjacent 120f `-ss` windows concatenate byte-identical to one read."""
    pytest_mod = __import__("pytest")
    pytest_mod.importorskip("imageio_ffmpeg")
    from app.clip import _read_mp4, iter_source_frames
    from app.video_io import has_video

    if not has_video():
        pytest_mod.skip("no video backend")
    import numpy as np
    from PIL import Image as Img

    p = tmp_path / "contig.mp4"
    import imageio.v2 as iio2

    wr = iio2.get_writer(str(p), fps=24, codec="libx264", quality=8,
                         macro_block_size=2)
    for i in range(200):
        wr.append_data(np.asarray(
            Img.new("RGB", (160, 90), (i * 7 % 256, 100, 30))))
    wr.close()
    gt, fps, *_ = _read_mp4(p, 200, 720, 0.0)
    assert fps == 24
    win = list(iter_source_frames(p, 0.0, 200, 720))
    assert len(win) == len(gt) == 200
    assert [f.tobytes() for f in win] == [f.tobytes() for f in gt]


def test_estimate_clip_mp4_brackets_measured():
    """Estimator brackets the bench points (720x405 bayer4 BW q8).

    Measured: 0.87MB @grain 0, 7.6MB @grain 30 over 120f. The estimate
    is rough (±2x), used for warnings only — pin the bracket, not bytes.
    """
    from app.gif import estimate_clip_mp4

    quiet = estimate_clip_mp4(720, 405, 120, 0.0)
    noisy = estimate_clip_mp4(720, 405, 120, 30.0)
    assert 400_000 < quiet < 1_800_000
    assert 3_800_000 < noisy < 15_200_000
    assert noisy > 5 * quiet
    assert estimate_clip_mp4(720, 405, 0, 30.0) == 0
    assert estimate_clip_mp4(720, 405, 120, "junk") == quiet


# ---- from tests/test_clip_resquality.py: Pins for the clip MP4 resolution/quality selector. ----


def _mov_resquality(path, n=6, size=(320, 240), fps=10):
    pytest_mod = __import__("pytest")
    pytest_mod.importorskip("imageio_ffmpeg")
    import numpy as np
    from PIL import Image as Img
    import imageio.v2 as iio2

    wr = iio2.get_writer(str(path), fps=fps, codec="libx264", quality=8,
                         macro_block_size=2)
    for i in range(n):
        wr.append_data(np.asarray(Img.new("RGB", size, (i * 40 % 256, 30, 90))))
    wr.close()


def test_estimate_scales_with_quality():
    from app.gif import estimate_clip_mp4

    compact = estimate_clip_mp4(720, 405, 10, 30, 5)
    balanced = estimate_clip_mp4(720, 405, 10, 30, 8)
    high = estimate_clip_mp4(720, 405, 10, 30, 10)
    assert 0 < compact < balanced < high
    assert abs(compact / balanced - 0.5) < 0.05
    assert abs(high / balanced - 1.5) < 0.05


def test_source_dims_probe(tmp_path):
    from PIL import Image as Img

    from app.clip import source_dims

    g = tmp_path / "a.gif"
    frames = [Img.new("RGB", (160, 90), (i * 20, 10, 10)) for i in range(3)]
    frames[0].save(str(g), save_all=True, append_images=frames[1:])
    assert source_dims(g) == (160, 90)
    assert source_dims(tmp_path / "missing.mp4") is None


def test_source_dims_mp4(tmp_path):
    pytest_mod = __import__("pytest")
    pytest_mod.importorskip("imageio_ffmpeg")
    from app.video_io import has_video

    if not has_video():
        pytest_mod.skip("no video backend")
    from app.clip import source_dims

    p = tmp_path / "s.mp4"
    _mov_resquality(p)
    assert source_dims(p) == (320, 240)


def test_trim_source_renders_native(tmp_path):
    pytest_mod = __import__("pytest")
    pytest_mod.importorskip("imageio_ffmpeg")
    from app.video_io import has_video

    if not has_video():
        pytest_mod.skip("no video backend")
    from app.clip import (CLIP_PROXY_SIDE, CLIP_SOURCE_SIDE,
                          import_clip, iter_dither_trim_source, iter_source_frames)
    from app.presets import Preset

    p = tmp_path / "s.mp4"
    _mov_resquality(p, n=8, size=(1280, 720))
    frames, info = import_clip(p)
    assert frames[0].width <= CLIP_PROXY_SIDE
    native = list(iter_source_frames(p, 0.0, 2, CLIP_SOURCE_SIDE))
    assert native and native[0].width > frames[0].width
    preset = Preset()
    got = list(iter_dither_trim_source(p, preset, float(info["start_s"] or 0.0),
                                       0, 3, CLIP_SOURCE_SIDE, 300, None))
    from app.clip import iter_dither_clip

    proxy = list(iter_dither_clip(frames[:3], preset))
    assert len(got) == 3
    assert got[0].size == (720, 720)  # canvas 1:1 crop of the 1280x720 native
    assert proxy[0].size == (404, 404)  # same crop of the 720p session proxy
    assert got[0].size[0] > proxy[0].size[0]


def test_video_quality_orders_bytes(tmp_path):
    pytest_mod = __import__("pytest")
    pytest_mod.importorskip("imageio_ffmpeg")
    from app.video_io import has_video

    if not has_video():
        pytest_mod.skip("no video backend")
    import numpy as np
    from PIL import Image as Img

    from app.video_io import write_mp4_iter

    rng = np.random.default_rng(7)
    frames = [Img.fromarray((rng.random((64, 64, 3)) * 255).astype("uint8"))
              for _ in range(3)]
    sizes = {}
    for q in (5, 8, 10):
        out = tmp_path / f"q{q}.mp4"
        write_mp4_iter(iter(frames), out, fps=10, quality=q)
        sizes[q] = out.stat().st_size
    assert sizes[5] < sizes[8] < sizes[10]


def test_dialog_defaults_proxy_balanced(qt_app, tmp_path):
    from app.ui.export_dialog import ExportDialog
    from PIL import Image as Img

    img = Img.new("RGB", (64, 64), (10, 20, 30))
    ci = {"name": "v", "frames": 10, "fps": 10, "start": 0, "end": 9,
          "span": 10, "duration": 1.0, "start_s": 0.0, "truncated": False,
          "path": "", "size": [320, 240]}
    dlg = ExportDialog(img, {"ratio": "1:1"}, base="d", out_dir=str(tmp_path),
                       clip_info=ci, clip_fps=10)
    assert dlg._clip_res() == "proxy"
    assert dlg._clip_q() == 8
    opts = dlg.clip_options()
    assert opts is None  # nothing checked -> no clip export
    dlg.chk_clip_mp4.setChecked(True)
    opts = dlg.clip_options()
    assert opts["res"] == "proxy" and opts["quality"] == 8
    dlg.cmb_clip_q.setCurrentIndex(2)
    assert dlg._clip_q() == 10
    rows = [dlg.list_files.item(i).text() for i in range(dlg.list_files.count())]
    mp4_rows = [r for r in rows if r.startswith("d_clip.mp4")]
    assert len(mp4_rows) == 1
    assert "720p" in mp4_rows[0] and "q10" in mp4_rows[0]


# ---- from tests/test_clip_strip.py: Pins for the clip filmstrip (P2): pure layout + UI wiring. ----


def test_strip_indices_layout():
    from app.ui.clip_controller import STRIP_MAX_THUMBS, strip_indices

    assert strip_indices(0) == []
    assert strip_indices(-4) == []
    assert strip_indices(5) == [0, 1, 2, 3, 4]
    assert strip_indices(10) == list(range(10))
    idx = strip_indices(120)
    assert len(idx) == STRIP_MAX_THUMBS
    assert idx[0] == 0 and idx[-1] == 119
    assert idx == sorted(set(idx))
    # Degenerate cap used to divide by zero (cap - 1).
    assert strip_indices(5, 1) == [0]
    assert strip_indices(5, 0) == [0]


def _open_clip_strip(window, n=6):
    from PIL import Image as Img

    from app.ui import clip_controller as cc

    gif = window.out_dir.parent / "strip.gif"
    frames = [Img.new("RGB", (48, 48), (i * 40 % 256, 30, 90)) for i in range(n)]
    frames[0].save(str(gif), save_all=True, append_images=frames[1:],
                   duration=100, loop=0)
    assert cc.open_path(window, gif) is True


def test_strip_builds_and_click_scrubs(window):
    from app.ui import clip_controller as cc

    _open_clip_strip(window, n=6)
    btns = list(getattr(window, "_clip_thumb_btns", []) or [])
    assert [j for _, j in btns] == [0, 1, 2, 3, 4, 5]
    btns[4][0].click()
    assert int(window.sld_clip.value()) == 4
    assert window.lbl_clip_pos.text() == "5/6"
    cc.close_clip(window)
    assert list(getattr(window, "_clip_thumb_btns", []) or []) == []


def test_mod_hint_rests_on_clip(window):
    from app.ui import clip_controller as cc

    assert cc.motion_source(window) == "still"
    assert "t=0" in window.lbl_mod_live_hint.text()
    _open_clip_strip(window)
    assert cc.motion_source(window) == "clip"
    assert "clip" in window.lbl_mod_live_hint.text().lower()
    cc.close_clip(window)
    assert cc.motion_source(window) == "still"
    assert "t=0" in window.lbl_mod_live_hint.text()


def test_open_path_resets_stale_start_instead_of_warning(window, monkeypatch):
    # Stale "start at" from a longer clip: load from 0 + reset spinner,
    # no modal (owner nov-2026).
    from PIL import Image as Img
    from PySide6.QtWidgets import QMessageBox

    from app.ui import clip_controller as cc

    gif = window.out_dir.parent / "short.gif"
    frames = [Img.new("RGB", (48, 48), (i * 40 % 256, 30, 90)) for i in range(4)]
    frames[0].save(str(gif), save_all=True, append_images=frames[1:],
                   duration=250, loop=0)  # 4f @4fps = 1.0s of footage
    window.spn_clip_start_s.setValue(220.0)

    def _no_warning(*a, **k):
        raise AssertionError("no warning dialog expected")

    monkeypatch.setattr(QMessageBox, "warning", _no_warning)
    assert cc.open_path(window, gif) is True
    assert float(window.spn_clip_start_s.value()) == 0.0
    assert len(window._clip_frames) == 4
    assert "reset to 0" in window.lbl_status.text()
    cc.close_clip(window)


# ---- Clip proxy session UI (P2): absolute trim beyond the 120f window. ----

def _write_mp4_200(path, n=200, fps=10):
    pytest.importorskip("imageio_ffmpeg")
    import numpy as np
    import imageio.v2 as iio2

    w = iio2.get_writer(str(path), fps=fps, codec="libx264", macro_block_size=2)
    for i in range(n):
        w.append_data(np.full((48, 64, 3), (i % 256, 40, 90), dtype=np.uint8))
    w.close()
    return path


def test_session_ui_total_beyond_120_and_trim(window, monkeypatch):
    from app.video_io import has_video

    if not has_video():
        pytest.skip("no video backend")
    from app.ui import clip_controller as cc

    _fake_env(monkeypatch)
    src = _write_mp4_200(window.out_dir.parent / "long.mp4")
    assert cc.open_path(window, src) is True
    total = cc.session_total(window)
    assert total == pytest.approx(200, abs=2)
    assert getattr(window, "_clip_session", None) is not None
    assert cc.has_clip(window)
    assert int(window.spn_clip_end.maximum()) == total - 1
    assert not window.spn_clip_start_s.isEnabled()  # legacy-only with session
    assert "capped at 120f" not in window.lbl_clip_info.text()
    assert f"{total}f" in window.lbl_clip_info.text()

    cc.scrub(window, 150)
    assert int(window.sld_clip.value()) == 150
    assert int(getattr(window, "_clip_window_start", -1)) == 120
    assert window.lbl_clip_pos.text().startswith("151/")

    window.spn_clip_start.setValue(120)
    window.spn_clip_end.setValue(180)
    cc.set_range(window)
    assert cc.trim_range(window) == (120, 180, 61)
    cc.close_clip(window)
    assert getattr(window, "_clip_session", None) is None
    assert not cc.has_clip(window)


def test_clip_empty_state_copy_and_position_alignment(window):
    # Impeccable clarify/layout: actionable empty state + right-anchored
    # position readout with an accessible name.
    from PySide6.QtCore import Qt

    assert "No clip loaded" in window.lbl_clip_info.text()
    assert window.lbl_clip_pos.alignment() & Qt.AlignRight
    assert window.lbl_clip_pos.accessibleName() != ""
    assert window.lbl_clip_info.accessibleName() != ""


def test_session_ui_fallback_to_legacy_on_proxy_failure(window, monkeypatch):
    from app import clip_session as cs
    from app.video_io import has_video

    if not has_video():
        pytest.skip("no video backend")
    from app.ui import clip_controller as cc

    _fake_env(monkeypatch)

    def _boom(*a, **k):
        raise cs.ClipProxyError("boom")

    monkeypatch.setattr(cs, "build_proxy", _boom)
    src = _write_mp4_200(window.out_dir.parent / "long2.mp4")
    assert cc.open_path(window, src) is True
    assert getattr(window, "_clip_session", None) is None
    assert cc.session_total(window) == len(window._clip_frames) <= 120
    cc.close_clip(window)


def test_trim_selector_timecode_and_playhead_buttons(window, monkeypatch):
    from app.video_io import has_video

    if not has_video():
        pytest.skip("no video backend")
    from app.ui import clip_controller as cc

    # No clip: buttons disabled, setters are no-ops.
    assert not window.btn_clip_in_now.isEnabled()
    assert not window.btn_clip_out_now.isEnabled()
    cc.set_in_at_playhead(window)
    cc.set_out_at_playhead(window)
    assert int(window.spn_clip_start.value()) == 0

    _fake_env(monkeypatch)
    src = _write_mp4_200(window.out_dir.parent / "trim.mp4")
    assert cc.open_path(window, src) is True
    fps = cc.clip_fps(window)
    assert window.btn_clip_in_now.isEnabled()
    assert window.btn_clip_out_now.isEnabled()
    assert window.btn_clip_in_now.accessibleName() != ""

    cc.scrub(window, 150)
    cc.set_in_at_playhead(window)
    assert int(window.spn_clip_start.value()) == 150
    assert window.lbl_clip_in_time.text() == f"150 · {150 / fps:.1f}s"

    # Out before in: clamp raises out to in, never inverts the range.
    window.sld_clip.setValue(100)
    cc.set_out_at_playhead(window)
    s, e, _n = cc.trim_range(window)
    assert s == 150 and e == 150
    assert window.lbl_clip_out_time.text() == f"150 · {150 / fps:.1f}s"

    cc.close_clip(window)
    assert not window.btn_clip_in_now.isEnabled()
    assert not window.btn_clip_out_now.isEnabled()
    cc.set_in_at_playhead(window)  # still a no-op without clip
    assert int(window.spn_clip_start.value()) == 150


# ---- Session export (P4): Source byte-identical, proxy streaming, ceilings. ----

def _open_session200(window, monkeypatch, name="exp.mp4"):
    from app.video_io import has_video

    if not has_video():
        pytest.skip("no video backend")
    from app.ui import clip_controller as cc

    _fake_env(monkeypatch)
    src = _write_mp4_200(window.out_dir.parent / name)
    assert cc.open_path(window, src) is True
    assert getattr(window, "_clip_session", None) is not None
    return cc, src


def test_session_export_source_matches_trim_source(window, monkeypatch):
    cc, src = _open_session200(window, monkeypatch)
    from pathlib import Path as _P

    from app.clip import CLIP_SOURCE_SIDE, iter_dither_trim_source

    captured = {}

    def fake_write(stream, out_path, fps=24, quality=8):
        captured["frames"] = [f.copy() for f in stream]
        _P(out_path).write_bytes(b"x")
        return _P(out_path)

    monkeypatch.setattr("app.clip.write_clip_mp4", fake_write)
    preset = window.current_params()
    env = dict(getattr(window, "_envelopes", {}) or {})
    out = window.out_dir / "sess_src.mp4"
    cc.render_clip_export_session(window, "mp4", preset, 120, 61, 10, out,
                                  res="source")
    expected = list(iter_dither_trim_source(src, preset, 0.0, 120, 61,
                                            CLIP_SOURCE_SIDE, 300, env))
    assert len(captured["frames"]) == len(expected) == 61
    for got, want in zip(captured["frames"], expected):
        assert got.size == want.size
        assert got.tobytes() == want.tobytes()
    cc.close_clip(window)


def test_session_export_proxy_mp4_frame_count(window, monkeypatch):
    cc, _src = _open_session200(window, monkeypatch, "exp2.mp4")
    import imageio.v2 as iio2

    out = window.out_dir / "sess_proxy.mp4"
    cc.render_clip_export_session(window, "mp4", window.current_params(),
                                  120, 61, 10, out, res="proxy")
    assert out.is_file() and out.stat().st_size > 0
    reader = iio2.get_reader(str(out))
    try:
        n = sum(1 for _ in reader)
    finally:
        reader.close()
    assert n == 61
    cc.close_clip(window)


def test_session_export_gif_over_900_blocked_before_render(window, monkeypatch):
    cc, _src = _open_session200(window, monkeypatch, "exp3.mp4")
    out = window.out_dir / "too_big.gif"
    with pytest.raises(ValueError, match="900"):
        cc.render_clip_export_session(window, "gif", window.current_params(),
                                      0, 901, 10, out)
    assert not out.exists()
    cc.close_clip(window)


def test_session_export_mp4_over_3600_capped_with_note(window, monkeypatch):
    cc, _src = _open_session200(window, monkeypatch, "exp4.mp4")
    from pathlib import Path as _P

    seen = {}

    from PIL import Image as Img

    def fake_iter2(sess, start, end):
        seen["range"] = (start, end)
        yield Img.new("RGB", (8, 8), (1, 2, 3))

    monkeypatch.setattr("app.clip_session.iter_session_frames", fake_iter2)
    monkeypatch.setattr(
        "app.clip.iter_dither_clip",
        lambda frames, preset, **k: iter(frames))

    def fake_write(stream, out_path, fps=24, quality=8):
        list(stream)
        _P(out_path).write_bytes(b"x")
        return _P(out_path)

    monkeypatch.setattr("app.clip.write_clip_mp4", fake_write)
    notes = []
    out = window.out_dir / "capped.mp4"
    cc.render_clip_export_session(window, "mp4", window.current_params(),
                                  10, 4000, 10, out, res="proxy", notify=notes)
    assert seen["range"] == (10, 10 + 3600 - 1)
    assert any("3600" in n for n in notes)
    cc.close_clip(window)


def test_export_flow_clip_routes_session_without_materializing(window, monkeypatch):
    cc, _src = _open_session200(window, monkeypatch, "exp5.mp4")
    from app.ui.export_flow_clip import _run_clip_exports

    window.spn_clip_start.setValue(0)
    window.spn_clip_end.setValue(9)
    cc.set_range(window)
    orig = cc.render_clip_export_session
    calls = []

    def spy(*a, **k):
        calls.append((a, k))
        return orig(*a, **k)

    monkeypatch.setattr(cc, "render_clip_export_session", spy)
    names = _run_clip_exports(window, "expflow", window.out_dir,
                              {"mp4": True, "fps": 10}, window.current_params())
    assert calls, "Export window must route sessions via the streaming path"
    assert names and names[0].endswith(".mp4")
    assert (window.out_dir / names[0]).is_file()
    # Panel path routes the same way.
    out = cc.export_clip(window, "mp4", fps=10, out_dir=window.out_dir)
    assert out is not None and out.is_file()
    assert len(calls) == 2
    cc.close_clip(window)


def test_iter_source_frames_mp4_single_reader_matches_windows(tmp_path, monkeypatch):
    import imageio.v2 as iio2
    import numpy as np

    from app.clip import _read_mp4, iter_source_frames

    p = tmp_path / "single.mp4"
    wr = iio2.get_writer(str(p), fps=10, codec="libx264", quality=8,
                         macro_block_size=2)
    for i in range(200):
        wr.append_data(np.full((32, 48, 3), (i % 256, 40, 90), dtype=np.uint8))
    wr.close()
    gt = _read_mp4(p, 200, 720, 0.0)[0]
    gt_start = _read_mp4(p, 20, 720, 0.5)[0]
    calls = {"n": 0}
    orig = iio2.get_reader

    def counted(*a, **k):
        calls["n"] += 1
        return orig(*a, **k)

    monkeypatch.setattr(iio2, "get_reader", counted)
    got = list(iter_source_frames(p, 0.0, 200, 720))
    assert len(got) == len(gt) == 200
    assert [f.tobytes() for f in got] == [f.tobytes() for f in gt]
    assert calls["n"] == 1
    calls["n"] = 0
    got_start = list(iter_source_frames(p, 0.5, 20, 720))
    assert [f.tobytes() for f in got_start] == [f.tobytes() for f in gt_start]
    assert calls["n"] == 1


def test_iter_source_frames_reader_open_failure_falls_back_to_windows(
        tmp_path, monkeypatch):
    import imageio.v2 as iio2
    import numpy as np

    from app.clip import _read_mp4, iter_source_frames

    p = tmp_path / "flaky.mp4"
    wr = iio2.get_writer(str(p), fps=10, codec="libx264", quality=8,
                         macro_block_size=2)
    for i in range(200):
        wr.append_data(np.full((32, 48, 3), (i % 256, 40, 90), dtype=np.uint8))
    wr.close()
    expected = [f.tobytes() for f in _read_mp4(p, 60, 720, 0.5)[0]]
    orig = iio2.get_reader
    calls = {"n": 0}

    def flaky_once(path, **kw):
        if kw.get("output_params") and calls["n"] == 0:
            calls["n"] += 1
            raise RuntimeError("reader with filters failed")
        return orig(path, **kw)

    monkeypatch.setattr(iio2, "get_reader", flaky_once)
    got = list(iter_source_frames(p, 0.5, 60, 720))
    assert len(got) == len(expected) == 60
    assert [f.tobytes() for f in got] == expected
