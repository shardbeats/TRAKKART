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


def test_nonzero_exit_cleans_tmp_and_leaves_dst_untouched(tmp_path, monkeypatch):
    import sys
    from pathlib import Path

    from app import gif_compress

    stub = tmp_path / "fail_gifsicle.py"
    stub.write_text(
        "import sys\n"
        "out = sys.argv[sys.argv.index('-o') + 1]\n"
        "open(out, 'wb').write(b'partial-junk')\n"
        "sys.exit(1)\n"
    )
    monkeypatch.setattr(gif_compress, "gifsicle_exe", lambda: Path(sys.executable))
    src = tmp_path / "in.gif"
    src.write_bytes(b"GIF89a")
    dst = tmp_path / "out.gif"
    dst.write_bytes(b"ORIGINAL")
    assert gif_compress.run_gifsicle(src, dst, [str(stub)], 60) is False
    assert list(tmp_path.glob("*.tmp")) == []
    assert dst.read_bytes() == b"ORIGINAL"
