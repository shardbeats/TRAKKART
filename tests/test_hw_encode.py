"""F3: opt-in hardware MP4 encode (probe -> HW, else libx264 fallback)."""
from __future__ import annotations

import pytest
from PIL import Image


def _frames(n=3, size=64):
    return [Image.new("RGB", (size, size), (i * 40 % 256, 30, 60))
            for i in range(n)]


def test_hw_params_map_quality():
    from app.video_io import _hw_cq, _hw_params

    assert _hw_cq(10) == 1 and _hw_cq(0) == 51 and _hw_cq(8) == 10
    assert _hw_params("h264_nvenc", 8) == ["-preset", "p4", "-cq", "10", "-b:v", "0"]
    assert _hw_params("h264_qsv", 8)[-2:] == ["-global_quality", "10"]
    assert _hw_params("h264_amf", 8)[-2:] == ["-qp", "10"]


def test_detect_off_never_probes(monkeypatch):
    from app import video_io

    monkeypatch.setattr(video_io, "_probe_hw_encoder",
                        lambda *a, **k: (_ for _ in ()).throw(AssertionError("probed")))
    assert video_io.detect_hw_encoder(False) is None


def test_detect_probe_failure_falls_back(monkeypatch):
    from app import video_io

    video_io.reset_hw_cache()
    monkeypatch.setattr(video_io, "_listed_hw_encoders",
                        lambda: ("h264_nvenc", "h264_qsv"))
    monkeypatch.setattr(video_io, "_probe_hw_encoder", lambda e, q, size=None: False)
    assert video_io.detect_hw_encoder(True) is None
    notes = []
    codec, iq, params = video_io._resolve_encode(True, 8, notes)
    assert codec == "libx264" and iq == 8
    assert params == ["-movflags", "+faststart"]
    assert any("unavailable" in t for t in notes)
    video_io.reset_hw_cache()


def test_detect_picks_first_probed(monkeypatch):
    from app import video_io

    video_io.reset_hw_cache()
    monkeypatch.setattr(video_io, "_listed_hw_encoders",
                        lambda: ("h264_nvenc", "h264_qsv"))
    monkeypatch.setattr(video_io, "_probe_hw_encoder",
                        lambda e, q, size=None: e == "h264_qsv")
    assert video_io.detect_hw_encoder(True) == "h264_qsv"
    video_io.reset_hw_cache()


def test_write_mp4_hw_failure_retries_libx264(monkeypatch, tmp_path):
    import imageio.v3 as iio

    from app import video_io

    if not video_io.has_video():
        pytest.skip("video backend missing")
    monkeypatch.setattr(video_io, "detect_hw_encoder",
                        lambda hw, q=8, size=None: "h264_nvenc" if hw else None)
    calls = []

    def fake_imwrite(path, arr, **kw):
        calls.append(kw["codec"])
        if kw["codec"] != "libx264":
            raise RuntimeError("no GPU")
        from pathlib import Path

        Path(path).write_bytes(b"mp4")

    monkeypatch.setattr(iio, "imwrite", fake_imwrite)
    notes = []
    out = video_io.write_mp4(_frames(), tmp_path / "a.mp4", fps=8,
                             hw_encode=True, notes=notes)
    assert out.is_file()
    assert calls == ["h264_nvenc", "libx264"]
    assert any("fallback" in t for t in notes)


def test_write_mp4_hw_silent_empty_retries_libx264(monkeypatch, tmp_path):
    import imageio.v3 as iio

    from app import video_io

    if not video_io.has_video():
        pytest.skip("video backend missing")
    monkeypatch.setattr(video_io, "detect_hw_encoder",
                        lambda hw, q=8, size=None: "h264_nvenc" if hw else None)
    calls = []

    def fake_imwrite(path, arr, **kw):
        calls.append(kw["codec"])
        from pathlib import Path

        # HW path: silent failure -> 0-byte file, no exception.
        Path(path).write_bytes(b"" if kw["codec"] != "libx264" else b"mp4")

    monkeypatch.setattr(iio, "imwrite", fake_imwrite)
    notes = []
    out = video_io.write_mp4(_frames(), tmp_path / "s.mp4", fps=8,
                             hw_encode=True, notes=notes)
    assert out.stat().st_size == 3
    assert calls == ["h264_nvenc", "libx264"]
    assert any("fallback" in t for t in notes)


class _FakeWriter:
    def __init__(self, store):
        self.store = store

    def append_data(self, arr):
        self.store["frames"] += 1

    def close(self):
        self.store["closed"] = True


def test_write_mp4_iter_hw_uses_params(monkeypatch, tmp_path):
    import imageio.v2 as iio2

    from app import video_io

    if not video_io.has_video():
        pytest.skip("video backend missing")
    store = {"frames": 0}

    def fake_get_writer(path, **kw):
        store.update(kw)
        return _FakeWriter(store)

    monkeypatch.setattr(iio2, "get_writer", fake_get_writer)
    monkeypatch.setattr(video_io, "detect_hw_encoder",
                        lambda hw, q=8, size=None: "h264_nvenc" if hw else None)
    notes = []
    out, n = video_io.write_mp4_iter(iter(_frames(2)), tmp_path / "b.mp4",
                                     fps=8, hw_encode=True, notes=notes)
    assert n == 2 and store["codec"] == "h264_nvenc"
    assert store["quality"] is None
    assert "-cq" in store["ffmpeg_params"]
    assert any("h264_nvenc" in t for t in notes)


def test_write_mp4_iter_default_is_libx264(monkeypatch, tmp_path):
    import imageio.v2 as iio2

    from app import video_io

    if not video_io.has_video():
        pytest.skip("video backend missing")
    store = {"frames": 0}

    def fake_get_writer(path, **kw):
        store.update(kw)
        return _FakeWriter(store)

    monkeypatch.setattr(iio2, "get_writer", fake_get_writer)

    def boom(hw, q=8, size=None):
        if hw:
            raise AssertionError("must not probe when hw_encode is off")
        return None

    monkeypatch.setattr(video_io, "detect_hw_encoder", boom)
    out, n = video_io.write_mp4_iter(iter(_frames(2)), tmp_path / "c.mp4", fps=8)
    assert n == 2 and store["codec"] == "libx264" and store["quality"] == 8


def test_hw_encode_prefs_roundtrip_and_normalize(tmp_path):
    import json

    from app.export_prefs import ExportPrefs, load_prefs, normalize_prefs, save_prefs

    assert ExportPrefs().hw_encode is False
    prefs = normalize_prefs(ExportPrefs(hw_encode="yes"))  # truthy string -> bool
    assert prefs.hw_encode is True
    p = save_prefs(ExportPrefs(hw_encode=True), tmp_path / "p.json")
    assert json.loads(p.read_text(encoding="utf-8"))["hw_encode"] is True
    assert load_prefs(p).hw_encode is True
    (tmp_path / "broken.json").write_text('{"hw_encode": 0}', encoding="utf-8")
    assert load_prefs(tmp_path / "broken.json").hw_encode is False


def test_hw_encode_opts_plumbing():
    from app.export_prefs import ExportPrefs
    from app.ui.export_flow_opts import (
        _dialog_kwargs, _gif_opts_from_prefs, _run_kwargs,
    )

    go = _gif_opts_from_prefs(ExportPrefs(hw_encode=True))
    assert go["hw_encode"] is True
    run = _run_kwargs(base="b", out_dir=".", selection=None, gif_opts=go,
                      overwrite="rename", size=100, format="png", quality=90,
                      dpi=300, icc=False)
    assert run["hw_encode"] is True
    dlg = _dialog_kwargs(base="b", out_dir=".", selection=None, gopts=go,
                         vector_cells=None, preset=None, size=100,
                         format="png", quality=90, dpi=300, icc=False)
    assert dlg["hw_encode"] is True
    # Default (no key anywhere) stays off:
    assert _run_kwargs(base="b", out_dir=".", selection=None, gif_opts={},
                       overwrite="rename", size=100, format="png",
                       quality=90, dpi=300, icc=False)["hw_encode"] is False


def test_real_hw_encode_when_available(tmp_path):
    from app import video_io

    if not video_io.has_video():
        pytest.skip("video backend missing")
    enc = video_io.detect_hw_encoder(True)
    if enc is None:
        pytest.skip("no usable hardware encoder on this machine")
    notes = []
    out = video_io.write_mp4(_frames(4, size=256), tmp_path / "hw.mp4", fps=8,
                             hw_encode=True, notes=notes)
    assert out.is_file() and out.stat().st_size > 0
    assert any(enc in t for t in notes)
