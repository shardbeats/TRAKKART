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
