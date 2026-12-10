"""Tests for the vendored gifsicle resolver and runner (Task 1)."""


def test_resolver_prefers_explicit_over_bundle(tmp_path):
    from app import gif_compress
    fake = tmp_path / "gifsicle.exe"
    fake.write_bytes(b"x")
    assert gif_compress.gifsicle_exe(explicit=str(fake)) == fake
    assert gif_compress.gifsicle_exe(explicit=str(tmp_path / "nope.exe")) is None


def test_missing_binary_resolves_none(monkeypatch):
    from app import gif_compress
    monkeypatch.setattr(gif_compress, "_candidates", lambda: iter([]))
    assert gif_compress.gifsicle_exe() is None
