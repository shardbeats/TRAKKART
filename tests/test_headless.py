"""Shared headless contract (cleanup Task 3)."""

from __future__ import annotations


def test_seed_bundled_idempotent():
    from app.headless import seed_bundled
    from app.presets import list_presets

    seed_bundled()
    first = list_presets()
    assert "SLIME_FS" in first
    seed_bundled()
    assert list_presets() == first


def test_single_bundle_matches_cli_single(tmp_path):
    from pathlib import Path

    from PIL import Image

    from app.cli import _single
    from app.headless import single_bundle
    from app.presets import load_preset

    src = tmp_path / "cover.png"
    Image.new("RGB", (96, 64), (200, 60, 40)).save(src)
    preset = load_preset("SLIME_FS")
    want = _single(Path(src), tmp_path / "cli", preset)
    got = single_bundle(src, tmp_path / "headless", preset)
    assert got["status"] == want["status"] == "ok"
    assert [Path(p).name for p in got["outputs"]] == [Path(p).name for p in want["outputs"]]
    assert all(Path(p).exists() for p in got["outputs"])
