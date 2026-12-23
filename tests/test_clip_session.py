from __future__ import annotations

import pytest

from PIL import Image


def _write_mp4(path, n=200, fps=10, size=(64, 48)):
    import imageio.v2 as iio2
    import numpy as np

    w, h = size
    writer = iio2.get_writer(str(path), fps=fps, codec="libx264",
                             macro_block_size=2)
    for i in range(n):
        writer.append_data(
            np.full((h, w, 3), (i % 256, 40, 90), dtype=np.uint8))
    writer.close()
    return path


def _anim(path, n=8, size=(64, 48)):
    frames = [Image.new("RGB", size, (i * 37 % 256, 40, 90))
              for i in range(n)]
    frames[0].save(str(path), save_all=True, append_images=frames[1:],
                   duration=100, loop=0)
    return path


@pytest.fixture()
def clip200(tmp_path):
    pytest.importorskip("imageio_ffmpeg")
    from app.video_io import has_video

    if not has_video():
        pytest.skip("no video backend")
    return _write_mp4(tmp_path / "c.mp4", n=200, fps=10)


def test_session_total_beyond_120_and_frame(clip200, tmp_path):
    from app.clip_session import open_clip_session, session_frame

    s = open_clip_session(clip200, cache_dir=tmp_path / "proxies")
    assert s.is_proxy and s.proxy_path is not None and s.proxy_path.is_file()
    assert s.total_frames == pytest.approx(200, abs=2)
    assert s.fps == 10
    frame = session_frame(s, 150)
    px = frame.convert("RGB").getpixel((frame.width // 2, frame.height // 2))
    assert abs(px[0] - 150) <= 6  # lossy proxy, close to the source colour


def test_proxy_cache_reuse_and_invalidation(clip200, tmp_path):
    from app.clip_session import open_clip_session, proxy_cache_path

    cache = tmp_path / "proxies"
    s1 = open_clip_session(clip200, cache_dir=cache)
    mtime = s1.proxy_path.stat().st_mtime_ns
    s2 = open_clip_session(clip200, cache_dir=cache)
    assert s2.proxy_path == s1.proxy_path
    assert s2.proxy_path.stat().st_mtime_ns == mtime  # reused, not rebuilt
    p1 = proxy_cache_path(clip200, 720, 10, cache_dir=cache)
    other = _write_mp4(tmp_path / "d.mp4", n=12, fps=10)
    assert proxy_cache_path(other, 720, 10, cache_dir=cache) != p1


def test_build_proxy_never_accepts_partial(tmp_path, monkeypatch):
    from app import clip_session as cs

    monkeypatch.setattr(cs, "_ffmpeg_exe", lambda: str(tmp_path / "nope.exe"))
    dest = tmp_path / "p.mp4"
    with pytest.raises(cs.ClipProxyError):
        cs.build_proxy(tmp_path / "src.mp4", dest, 720, 10)
    assert not dest.exists()
    assert not (tmp_path / "p.part.mp4").exists()


def test_open_session_unknown_duration_raises(tmp_path, clip200, monkeypatch):
    from app import clip_session as cs

    monkeypatch.setattr(cs, "_probe_meta", lambda path: {})
    with pytest.raises(cs.ClipProxyError):
        cs.open_clip_session(clip200, cache_dir=tmp_path / "proxies")


def test_anim_session_is_virtual(tmp_path):
    from app.clip_session import open_clip_session, session_frame

    src = _anim(tmp_path / "a.gif", n=8)
    s = open_clip_session(src, cache_dir=tmp_path / "proxies")
    assert s.proxy_path is None and s.is_proxy is False
    assert s.total_frames == 8 and s.fps == 10
    assert s.read_path == s.source_path
    assert session_frame(s, 3).tobytes() == session_frame(s, 3).tobytes()


def test_session_window_clamps_and_streams(clip200, tmp_path):
    from app.clip_session import (iter_session_frames, open_clip_session,
                                  session_window)

    s = open_clip_session(clip200, cache_dir=tmp_path / "proxies")
    tail = session_window(s, 195, 120)
    assert len(tail) == pytest.approx(5, abs=2)
    assert len(list(iter_session_frames(s, 190, 199))) == pytest.approx(
        10, abs=2)


def test_prune_clip_proxies_evicts_oldest(tmp_path):
    from app.clip_session import prune_clip_proxies

    cache = tmp_path / "proxies"
    cache.mkdir()
    old = cache / "old.mp4"
    new = cache / "new.mp4"
    old.write_bytes(b"x" * 100)
    new.write_bytes(b"y" * 100)
    # Old first, then the newer one (mtime order drives eviction).
    import os

    os.utime(old, (1_000_000, 1_000_000))
    os.utime(new, (2_000_000, 2_000_000))
    removed = prune_clip_proxies(cache, max_bytes=150)
    assert removed == 1 and not old.exists() and new.exists()


def test_vfr_session_total_is_honest_cfr(tmp_path):
    pytest.importorskip("imageio_ffmpeg")
    import subprocess

    from imageio_ffmpeg import get_ffmpeg_exe

    from app.clip_session import open_clip_session
    from app.video_io import has_video

    if not has_video():
        pytest.skip("no video backend")
    cfr = _write_mp4(tmp_path / "cfr.mp4", n=30, fps=10)
    vfr = tmp_path / "vfr.mp4"
    rc = subprocess.run([get_ffmpeg_exe(), "-y", "-i", str(cfr), "-vf",
                         r"setpts=if(gte(N\,10)\,PTS*2\,PTS)",
                         "-fps_mode", "vfr", "-c:v", "libx264",
                         "-pix_fmt", "yuv420p", str(vfr)],
                        capture_output=True).returncode
    assert rc == 0
    s = open_clip_session(vfr, cache_dir=tmp_path / "proxies")
    # Honest CFR: ~duration x fps frames, not the duplicated native count.
    assert s.total_frames == pytest.approx(s.duration_s * s.fps, abs=3)
    assert s.total_frames < 45


def test_session_frames_at_batch_matches_single_and_uses_one_reader(
        clip200, tmp_path, monkeypatch):
    import imageio.v2 as iio2

    from app.clip_session import open_clip_session, session_frame, session_frames_at

    s = open_clip_session(clip200, cache_dir=tmp_path / "proxies")
    idxs = [3, 20, 50, 50, 160, 195, -4, 999]
    expected = [session_frame(s, i).tobytes() for i in idxs]
    assert session_frames_at(s, []) == []
    calls = {"n": 0}
    orig = iio2.get_reader

    def counted(*a, **k):
        calls["n"] += 1
        return orig(*a, **k)

    monkeypatch.setattr(iio2, "get_reader", counted)
    got = session_frames_at(s, idxs)
    assert [f.tobytes() for f in got] == expected
    assert calls["n"] == 1


def test_session_frames_at_falls_back_to_per_frame_when_select_open_fails(
        clip200, tmp_path, monkeypatch):
    import imageio.v2 as iio2

    from app.clip_session import open_clip_session, session_frame, session_frames_at

    s = open_clip_session(clip200, cache_dir=tmp_path / "proxies")
    idxs = [3, 20, 50, 160, 195]
    expected = [session_frame(s, i).tobytes() for i in idxs]
    orig = iio2.get_reader

    def flaky(path, **kw):
        params = " ".join(str(x) for x in kw.get("output_params", []))
        if "select=" in params:
            raise RuntimeError("select filter unsupported")
        return orig(path, **kw)

    monkeypatch.setattr(iio2, "get_reader", flaky)
    got = session_frames_at(s, idxs)
    assert [f.tobytes() for f in got] == expected
