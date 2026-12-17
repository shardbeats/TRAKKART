"""G8: opt-in GPU export (default off = historical CPU bytes)."""

import numpy as np
from PIL import Image


def _img():
    rng = np.random.default_rng(0x60)
    arr = rng.integers(0, 256, (48, 64, 3)).astype(np.uint8)
    return Image.fromarray(arr)


def test_gpu_export_prefs_roundtrip_and_normalize(tmp_path):
    import json

    from app.export_prefs import ExportPrefs, load_prefs, normalize_prefs, save_prefs

    assert ExportPrefs().gpu_export is False
    prefs = normalize_prefs(ExportPrefs(gpu_export="yes"))  # truthy -> bool
    assert prefs.gpu_export is True
    p = save_prefs(ExportPrefs(gpu_export=True), tmp_path / "p.json")
    assert json.loads(p.read_text(encoding="utf-8"))["gpu_export"] is True
    assert load_prefs(p).gpu_export is True
    (tmp_path / "broken.json").write_text('{"gpu_export": 0}', encoding="utf-8")
    assert load_prefs(tmp_path / "broken.json").gpu_export is False


def test_gpu_export_opts_plumbing():
    from app.export_prefs import ExportPrefs
    from app.ui.export_flow_opts import (
        _dialog_kwargs, _gif_opts_from_prefs, _run_kwargs,
    )

    go = _gif_opts_from_prefs(ExportPrefs(gpu_export=True))
    assert go["gpu_export"] is True
    run = _run_kwargs(base="b", out_dir=".", selection=None, gif_opts=go,
                      overwrite="rename", size=100, format="png", quality=90,
                      dpi=300, icc=False)
    assert run["gpu_export"] is True
    dlg = _dialog_kwargs(base="b", out_dir=".", selection=None, gopts=go,
                         vector_cells=None, preset=None, size=100,
                         format="png", quality=90, dpi=300, icc=False)
    assert dlg["gpu_export"] is True
    # Default (no key anywhere) stays off:
    assert _run_kwargs(base="b", out_dir=".", selection=None, gif_opts={},
                       overwrite="rename", size=100, format="png",
                       quality=90, dpi=300, icc=False)["gpu_export"] is False


def test_gpu_export_fallback_is_byte_identical_and_noted(tmp_path, monkeypatch):
    from app import gpu
    from app.presets import Preset
    from app.services.export_service import export_full

    from app.export_estimate import ExportSelection

    monkeypatch.setattr(gpu, "available", lambda: False)
    preset = Preset(name="t")
    sel = ExportSelection(image=True)
    notes_off: list = []
    paths_off, _ = export_full(_img(), preset, tmp_path / "off", base="c",
                               selection=sel, notify=notes_off)
    notes_on: list = []
    paths_on, _ = export_full(_img(), preset, tmp_path / "on", base="c",
                              selection=sel, gpu_export=True, notify=notes_on)
    assert paths_on and all(p.is_file() for p in paths_on.values())
    assert {k: p.read_bytes() for k, p in paths_on.items()} == {
        k: p.read_bytes() for k, p in paths_off.items()}
    assert any("GPU" in n for n in notes_on)
    assert not any("GPU" in n for n in notes_off)


def test_gpu_export_anim_frames_fallback_matches_cpu(monkeypatch):
    from app import gpu
    from app.gif import gif_frames
    from app.presets import Preset

    monkeypatch.setattr(gpu, "available", lambda: False)
    preset = Preset(name="t")
    cpu = gif_frames(_img(), preset, frames=3, mode="both", max_side=64,
                     pingpong=False)
    gpu_frames = gif_frames(_img(), preset, frames=3, mode="both",
                            max_side=64, pingpong=False, gpu_export=True)
    assert len(gpu_frames) == len(cpu) == 3
    for a, b in zip(cpu, gpu_frames):
        assert a.tobytes() == b.tobytes()


def test_gpu_export_real_when_available(tmp_path):
    from app import gpu
    from app.presets import Preset
    from app.render_params import preset_to_render_kwargs
    from app.services.export_service import export_full

    preset = Preset(name="t")
    if not (gpu.available()
            and gpu.supports(preset_to_render_kwargs(preset))):
        import pytest

        pytest.skip("GPU chain not available/supported on this machine")
    from app.export_estimate import ExportSelection

    notes: list = []
    paths, _ = export_full(_img(), preset, tmp_path, base="c",
                           selection=ExportSelection(image=True),
                           gpu_export=True, notify=notes)
    assert paths and all(p.is_file() for p in paths.values())
    assert any("GPU" in n for n in notes)
