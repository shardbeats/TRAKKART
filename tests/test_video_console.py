"""ffmpeg subprocesses must stay invisible under the --windowed exe."""


def test_hidden_popen_kwargs_on_windows():
    import sys

    from app import video_io as _v

    src = {"stdin": None}
    kw = _v._popen_kwargs_hidden(src)
    if sys.platform == "win32":
        assert kw.get("creationflags", 0) & 0x08000000  # CREATE_NO_WINDOW
        assert kw["stdin"] is None
    else:
        assert kw == {"stdin": None}
    assert src == {"stdin": None}  # input dict never mutated


def test_hidden_popen_restores_after_error(monkeypatch):
    import subprocess

    from app import video_io as _v

    real = subprocess.Popen

    def boom(*a, **k):
        raise OSError("ffmpeg missing")

    monkeypatch.setattr(subprocess, "Popen", boom)
    try:
        with _v._hidden_console():
            assert subprocess.Popen is not real
            raise OSError("inside")
    except OSError:
        pass
    assert subprocess.Popen is boom  # monkeypatch owns restoration; wrapper leaves it


def test_clip_probe_enters_hidden_console(monkeypatch):
    """The clip probe must spawn its ffmpeg reader inside the hidden shim."""
    from contextlib import contextmanager
    from pathlib import Path

    import imageio.v2 as iio2

    import app.clip_probe as _cp
    from app import video_io as _v

    entered: list[bool] = []
    real = _v._hidden_console

    @contextmanager
    def spy():
        entered.append(True)
        with real():
            yield

    class _FakeReader:
        def get_meta_data(self):
            return {"fps": 24, "size": (8, 6)}

        def close(self):
            pass

    monkeypatch.setattr(_v, "_hidden_console", spy)
    monkeypatch.setattr(iio2, "get_reader", lambda *a, **k: _FakeReader())
    assert _cp._probe_meta(Path("clip.mp4"))["fps"] == 24
    assert entered, "clip probe never entered _hidden_console"
