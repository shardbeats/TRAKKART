"""Tests for the vendored gifsicle resolver and runner (Task 1)."""

import numpy as np
from PIL import Image


def _dithered_frames(n, side):
    """Small-palette dithered RGB frames (union fits 128, all distinct)."""
    n_v = max(1, int(n))
    side_v = max(1, int(side))
    yy, xx = np.mgrid[0:side_v, 0:side_v]
    base = (xx * 2 + yy) % 128
    frames = []
    for k in range(n_v):
        v = ((base + k * 13) % 128).astype(np.uint8)
        v16 = v.astype(np.uint16)
        arr = np.stack([v, ((v16 * 2) % 128).astype(np.uint8),
                        ((v16 * 3) % 128).astype(np.uint8)], axis=-1)
        frames.append(Image.fromarray(arr, "RGB"))
    return frames


def _write_noisy_gif(path, n=12, side=480):
    """Heavy seeded-RGB-noise GIF the ladder can never fit under 1 MB."""
    from pathlib import Path

    from app.gif import save_gif

    out = Path(path)
    rng = np.random.default_rng(0xC0FFEE)
    frames = [Image.fromarray(rng.integers(0, 256, (int(side), int(side), 3), dtype=np.uint8), "RGB")
              for _ in range(max(1, int(n)))]
    save_gif(frames, out, fps=8)
    return out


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


def test_off_preset_is_byte_identical(tmp_path):
    from app.gif import save_gif
    from app.gif_compress import compress_gif
    frames = _dithered_frames(6, 64)
    a = tmp_path / "a.gif"
    save_gif(frames, a)
    notes: list[str] = []
    out = compress_gif(a, "off", None, notes)
    assert out == a and a.read_bytes() == (tmp_path / "a.gif").read_bytes() and notes == []


def test_fallback_without_binary_ships_valid_gif(tmp_path):
    from app.gif_compress import fallback_compress
    out = fallback_compress(_dithered_frames(4, 48), tmp_path / "f.gif", "social", 8)
    from PIL import Image
    assert Image.open(out).n_frames == 4


def test_unreachable_target_reports_miss(tmp_path):
    from app.gif_compress import compress_gif
    big = tmp_path / "big.gif"
    _write_noisy_gif(big)  # helper: 3000px-ish noise the ladder can never fit
    notes: list[str] = []
    out = compress_gif(big, "social", 1, notes)
    assert out.is_file() and any("target" in n.lower() for n in notes)


def test_ladder_never_downscales_before_final_rung():
    from app.gif_compress import ladder_steps
    steps = ladder_steps("social", 10)
    assert all(s.scale is None for s in steps[:-1])


def test_final_rung_downscales_large_input(tmp_path, monkeypatch):
    """Extra: the final rung resizes oversized inputs via a Pillow copy."""
    import shutil
    from pathlib import Path

    from PIL import Image

    from app import gif_compress

    big = tmp_path / "big.gif"
    _write_noisy_gif(big, n=4, side=960)
    seen: list[tuple[int, int]] = []

    def spy(src, dst, args, timeout_s):
        with Image.open(src) as im:
            seen.append(im.size)
        shutil.copy2(src, Path(dst))
        return True

    monkeypatch.setattr(gif_compress, "run_gifsicle", spy)
    notes: list[str] = []
    out = gif_compress.compress_gif(big, "social", 2, notes)
    assert out.is_file()
    assert seen and seen[-1][0] <= 480 and seen[-1][1] <= 480
    with Image.open(out) as im:
        assert max(im.size) <= 480
    assert any("downscaled" in n.lower() for n in notes)


def test_compressed_estimate_is_conservative_upper_bound(tmp_path):
    # Calibration scope: dithered + flat art (Step 3). White noise
    # (_write_noisy_gif) is out of scope on purpose: palette-quantized
    # noise carries ~7 bits/px entropy, above the 4 bits/px estimate_gif
    # assumes, so no ratio <= 1 can bound it (measured 3.46MB compressed
    # vs 1.38MB base with the vendored binary). Dithered art is the
    # worst realistic case the ratio table was measured on.
    from app.anim.plan import estimate_gif, estimate_gif_compressed
    from app.gif import save_gif
    from app.gif_compress import compress_gif
    for preset in ("balanced", "social"):
        est = estimate_gif_compressed(12, 480, 480, 0, preset)
        assert est <= estimate_gif(12, 480, 480, 0)
        gif = tmp_path / f"{preset}.gif"
        save_gif(_dithered_frames(12, 480), gif)
        notes: list[str] = []
        compress_gif(gif, preset, None, notes)
        assert gif.stat().st_size <= est


def test_corrupt_compress_pref_normalizes_to_balanced():
    from app.export_prefs import ExportPrefs, normalize_prefs
    p = normalize_prefs(ExportPrefs(gif_compress="turbo", gif_target_mb=9999))
    assert (p.gif_compress, p.gif_target_mb) == ("balanced", 100)


def test_attach_anim_off_keeps_legacy_bytes(tmp_path):
    from app.export_writers import _attach_anim
    result, info = {}, {"files": []}
    _attach_anim(result, info, tmp_path, "b", "_gif.gif",
                 _dithered_frames(4, 48), 8,
                 gif_compress="off", gif_target_mb=None, notify=[])
    from app.gif import save_gif
    ref = tmp_path / "ref.gif"
    save_gif(_dithered_frames(4, 48), ref)
    assert result["anim"].read_bytes() == ref.read_bytes()


def test_attach_anim_missing_binary_still_ships_gif(tmp_path, monkeypatch):
    import app.gif_compress as gc
    from app.export_writers import _attach_anim
    monkeypatch.setattr(gc, "gifsicle_exe", lambda explicit=None: None)
    result, info, notes = {}, {"files": []}, []
    _attach_anim(result, info, tmp_path, "b", "_gif.gif",
                 _dithered_frames(4, 48), 8,
                 gif_compress="social", gif_target_mb=10, notify=notes)
    assert result["anim"].is_file() and notes != []


def test_timeout_kill_falls_back_with_note(tmp_path, monkeypatch):
    import subprocess
    import app.gif_compress as gc
    from app.export_writers import _attach_anim

    def _hang(*a, **k):
        raise subprocess.TimeoutExpired(cmd="gifsicle", timeout=1)
    monkeypatch.setattr(gc, "run_gifsicle", _hang)
    result, info, notes = {}, {"files": []}, []
    _attach_anim(result, info, tmp_path, "b", "_gif.gif",
                 _dithered_frames(4, 48), 8,
                 gif_compress="balanced", gif_target_mb=None, notify=notes)
    assert result["anim"].is_file() and notes != []


def test_cli_folder_forwards_gif_compress_off(tmp_path, monkeypatch):
    import app.batch as batch_mod
    import app.cli as cli_mod
    from app.presets import Preset
    seen: dict = {}

    def _spy(input_dir, out_dir, preset, **kw):
        seen.update(kw)
        return []
    monkeypatch.setattr(batch_mod, "batch_process", _spy)
    monkeypatch.setattr("app.presets.load_preset",
                        lambda name: Preset(name="t", method="bayer4"))
    src = tmp_path / "in"
    src.mkdir()
    Image.new("RGB", (32, 32), (10, 20, 30)).save(src / "a.png")
    rc = cli_mod.run_cli(["--preset", "t", "--in", str(src),
                          "--out", str(tmp_path / "o"),
                          "--gif-compress", "off"])
    assert rc == 0
    assert seen.get("gif_compress") == "off"


def test_batch_folder_off_keeps_legacy_bytes(tmp_path):
    from pathlib import Path
    from app.batch import batch_process, build_extras
    from app.gif import save_gif
    from app.presets import Preset
    from app.services.image_io import load_path
    src = tmp_path / "in"
    src.mkdir()
    Image.new("RGB", (32, 32), (10, 20, 30)).save(src / "a.png")
    preset = Preset(name="t", method="bayer4", palette="BW",
                    gif_export=True, gif_frames=2)
    results = batch_process(src, tmp_path / "off", preset, jobs=1,
                            gif_compress="off", gif_target_mb=None)
    assert results[0]["status"] == "ok"
    (gif,) = [o for o in results[0]["outputs"] if o.endswith("_gif.gif")]
    ref = tmp_path / "ref.gif"
    from app.export_estimate import _main_dims
    from app.export_writers import _fit_anim_to_doc
    frames = build_extras(load_path(src / "a.png"), preset)[1]
    main_w, main_h = _main_dims(preset.meta(), preset.export_size)
    save_gif(_fit_anim_to_doc(frames, main_w, main_h), ref)
    assert Path(gif).read_bytes() == ref.read_bytes()


def _make_motion_dialog(qt_app, tmp_path, **kw):
    """Minimal ExportDialog for the motion-section tests.

    No qtbot in the repo (offscreen `qt_app` + direct construction is the
    house pattern, e.g. `test_export_dialog_warns_list_budget_before_render`).
    """
    from PIL import Image

    from app.ui.export_dialog import ExportDialog
    return ExportDialog(Image.new("RGB", (64, 64)), {"ratio": "1:1"},
                        base="d", out_dir=str(tmp_path), **kw)


def test_motion_section_has_compress_combo_english_tooltip(qt_app, tmp_path):
    from tests.conftest import close_dialog

    dlg = _make_motion_dialog(qt_app, tmp_path)
    try:
        texts = [dlg.cmb_gif_compress.itemText(i)
                 for i in range(dlg.cmb_gif_compress.count())]
        assert texts == ["off", "balanced", "social"]
        assert dlg.cmb_gif_compress.toolTip().isascii()
        assert dlg.cmb_gif_compress.toolTip().strip() != ""
        assert dlg.spn_gif_target_mb.toolTip().isascii()
        assert dlg.spn_gif_target_mb.minimum() == 1
        assert dlg.spn_gif_target_mb.maximum() == 100
    finally:
        close_dialog(dlg)


def test_motion_section_compress_drives_opts_and_spin(qt_app, tmp_path):
    from tests.conftest import close_dialog

    dlg = _make_motion_dialog(qt_app, tmp_path)
    try:
        gopts = dlg._gif_opts()
        assert (gopts["gif_compress"], gopts["gif_target_mb"]) == ("balanced", 10)
        assert dlg.spn_gif_target_mb.isEnabled() is False
        dlg.cmb_gif_compress.setCurrentText("social")
        assert dlg.spn_gif_target_mb.isEnabled() is True
        dlg.spn_gif_target_mb.setValue(25)
        gopts = dlg.options()[2]
        assert (gopts["gif_compress"], gopts["gif_target_mb"]) == ("social", 25)
        dlg.cmb_gif_compress.setCurrentText("off")
        assert dlg.spn_gif_target_mb.isEnabled() is False
        assert dlg._gif_opts()["gif_compress"] == "off"
    finally:
        close_dialog(dlg)


def test_export_done_surfaces_notify_in_dialog_and_status(qt_app, tmp_path, monkeypatch):
    from app.ui import export_flow as _ef

    seen: dict = {}
    monkeypatch.setattr(_ef, "show_exported",
                        lambda *a, **k: seen.update(args=a, kwargs=k))
    status: list[str] = []
    win = type("W", (), {"_export_worker": None,
                         "_status": lambda self, m: status.append(m)})()
    note = "GIF target 10MB missed, shipping smallest 12.0MB"
    _ef.on_export_done(win, {"anim": tmp_path / "a.gif"}, [], "b",
                       str(tmp_path), notify=[note])
    assert seen["args"][2] == ["a.gif"]  # names reach the dialog
    assert note in seen["kwargs"].get("notify", [""])[0]
    assert any(note in m for m in status)  # one status line, never log-only


def test_motion_section_compress_moves_plan_estimate(qt_app, tmp_path):
    import re

    from tests.conftest import close_dialog

    dlg = _make_motion_dialog(qt_app, tmp_path)
    try:
        dlg.chk_anim.setChecked(True)
        totals: dict[str, float] = {}
        for preset in ("off", "social"):
            dlg.cmb_gif_compress.setCurrentText(preset)
            m = re.search(r"~([\d.]+)(MB|KB|B)", dlg.lbl_total.text())
            assert m, dlg.lbl_total.text()
            mult = {"B": 1, "KB": 1024, "MB": 1024 * 1024}[m.group(2)]
            totals[preset] = float(m.group(1)) * mult
        assert totals["social"] < totals["off"]
    finally:
        close_dialog(dlg)


def test_compliance_files_present():
    from pathlib import Path
    root = Path(__file__).resolve().parent.parent
    assert (root / "licenses" / "GPL-2.0.txt").is_file()
    assert (root / "third_party" / "gifsicle" / "BUILD-INFO.txt").is_file()
    text = (root / "THIRD-PARTY-NOTICES.md").read_text(encoding="utf-8")
    assert "gifsicle" in text.lower() and "GPL-2.0" in text
