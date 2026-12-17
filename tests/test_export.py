from pathlib import Path


from app.exporter import export_bundle


from app.palettes import PALETTES, get_palette, palette_names


import pytest


from app import exporter


from app.anim.fingerprint import clip_fingerprint


import io


from PIL import Image, ImageCms


import inspect


"""Export paths (plan, atomic, hygiene, ICC, unified). (merged dic-2026, 0 tests removed)."""


def _img_export():
    from PIL import Image

    return Image.new("RGB", (128, 128), (200, 50, 90))


def test_palettes_present():
    assert set(PALETTES.keys()) <= set(palette_names())
    assert "SOURCE" in palette_names()  # v1.1 auto-extract mode
    assert get_palette("BW") is None
    assert len(get_palette("SLIME")) == 4


def test_export_bundle_sizes(tmp_path: Path):
    from PIL import Image

    paths = export_bundle(_img_export(), tmp_path, base="t")
    assert paths["cover"].exists()
    assert paths["small"].exists()
    assert paths["thumb_1080p"].exists()
    with Image.open(paths["thumb_1080p"]) as im:
        assert im.size == (1920, 1080)
    with Image.open(paths["cover"]) as im:
        assert im.size == (3000, 3000)


def test_export_bundle_invalid_ratio_falls_back(tmp_path: Path):
    from PIL import Image

    paths = export_bundle(_img_export(), tmp_path, base="x", meta={"ratio": "99:99"})
    with Image.open(paths["cover"]) as im:
        assert im.size == (3000, 3000)


def test_export_bundle_custom_free_dimensions(tmp_path: Path):
    from PIL import Image

    meta = {"ratio": "custom", "canvas": {"w": 1920, "h": 800}}
    paths = export_bundle(_img_export(), tmp_path, base="c", meta=meta)
    with Image.open(paths["cover"]) as im:
        assert im.size == (1920, 800)
    with Image.open(paths["small"]) as im:
        assert im.size == (960, 400)


def test_export_options_icc_roundtrip(tmp_path: Path):
    """P11 Task 2 (TDD): `ExportOptions.icc` cableado a `_save_raster`.

    ON embebe el blob (releido del fichero); OFF == default, byte-identico.
    """
    from PIL import Image

    from app import exporter
    from app.exporter import ExportOptions, ExportSelection, export_with_options

    blob = exporter._srgb_icc_bytes()
    assert blob is not None
    sel = ExportSelection(image=True)
    for fmt in ("png", "jpg"):
        on = ExportOptions(format=fmt, size=128, selection=sel, icc=True)
        paths, _sk = export_with_options(_img_export(), tmp_path / f"on_{fmt}", on,
                                         meta={"ratio": "1:1"})
        with Image.open(paths["image"]) as im:
            assert im.info.get("icc_profile") == blob
        off = ExportOptions(format=fmt, size=128, selection=sel, icc=False)
        p_off, _sk2 = export_with_options(_img_export(), tmp_path / f"off_{fmt}", off,
                                          meta={"ratio": "1:1"})
        default = ExportOptions(format=fmt, size=128, selection=sel)
        assert default.icc is False
        p_def, _sk3 = export_with_options(_img_export(), tmp_path / f"def_{fmt}", default,
                                          meta={"ratio": "1:1"})
        assert p_off["image"].read_bytes() == p_def["image"].read_bytes()


def test_export_prefs_carry_icc(tmp_path: Path):
    """P11 Task 2 (TDD): la opcion persiste igual que DPI (mirror-DPI)."""
    from app.export_prefs import ExportPrefs, load_prefs, normalize_prefs, save_prefs

    prefs = ExportPrefs(icc=True, dpi=150)
    save_prefs(prefs, tmp_path / "p.json")
    back = load_prefs(tmp_path / "p.json")
    assert back.icc is True and back.dpi == 150
    assert ExportPrefs().icc is False
    weird = ExportPrefs(icc="yes")
    normalize_prefs(weird)
    assert weird.icc is True


def test_export_dialog_icc_checkbox(qt_app, tmp_path: Path):
    """P11 Task 2 (TDD): checkbox OFF por defecto, init + options() cableados."""
    from app.ui.export_dialog import ExportDialog

    dlg = ExportDialog(_img_export(), {"ratio": "1:1"}, base="d",
                       out_dir=str(tmp_path))
    try:
        assert dlg.chk_icc.isChecked() is False
        assert dlg.options()[0].icc is False
        dlg2 = ExportDialog(_img_export(), {"ratio": "1:1"}, base="d",
                            out_dir=str(tmp_path), icc=True)
        try:
            assert dlg2.chk_icc.isChecked() is True
            assert dlg2.options()[0].icc is True
        finally:
            dlg2.deleteLater()
        dlg.chk_icc.setChecked(True)
        assert dlg.options()[0].icc is True
    finally:
        dlg.deleteLater()


def test_empty_canvas_export_writes_nothing(tmp_path: Path):
    import pytest
    from PIL import Image

    from app.exporter import ExportOptions, ExportSelection, export_with_options

    blank = Image.new("RGB", (1, 0))
    opts = ExportOptions(
        base="empty",
        selection=ExportSelection(image=True, thumb_1080p=True,
                                  vector=False, anim=False, metadata=False),
    )
    with pytest.raises(ValueError, match="empty render"):
        export_with_options(blank, tmp_path, opts)
    assert not list(tmp_path.iterdir())


# ---- from tests/test_export_atomic.py: P3 Task 1: atomicidad por fichero en `_save_raster` (+ tiff). ----


def _img_atomic(color=(200, 50, 90)):
    return Image.new("RGB", (32, 32), color)


def test_save_raster_failure_leaves_no_partial(tmp_path, monkeypatch):
    monkeypatch.setattr(Image.Image, "save", lambda *a, **k: 1 / 0)
    dest = tmp_path / "cover.png"
    with pytest.raises(ZeroDivisionError):
        exporter._save_raster(Image.new("RGB", (8, 8)), dest, "png", 90, None)
    assert not dest.exists()
    assert list(tmp_path.glob(".tmp_*")) == []


def test_save_raster_partial_write_leaves_no_partial(tmp_path, monkeypatch):
    """Corte a mitad de escritura: deja bytes parciales y luego eleva."""
    real_save = Image.Image.save

    def flaky(self, fp, *a, **k):
        with open(fp, "wb") as fh:
            fh.write(b"partial-bytes")
        raise OSError("simulated cut mid-write")

    monkeypatch.setattr(Image.Image, "save", flaky)
    dest = tmp_path / "cover.png"
    with pytest.raises(OSError, match="simulated cut"):
        exporter._save_raster(_img_atomic(), dest, "png", 90, None)
    assert not dest.exists()
    assert list(tmp_path.glob(".tmp_*")) == []
    assert real_save is not None


def _direct_save(img, path, fmt, quality, dpi):
    kw = {}
    if dpi:
        kw["dpi"] = (int(dpi), int(dpi))
    if fmt == "png":
        img.save(str(path), "PNG", **kw)
    elif fmt == "jpg":
        img.convert("RGB").save(str(path), "JPEG", quality=int(quality), **kw)
    elif fmt == "webp":
        img.convert("RGB").save(str(path), "WebP", quality=int(quality))


def test_save_raster_success_bytes_unchanged(tmp_path):
    """Misma fixture que tests/test_export.py: bytes iguales al save directo."""
    src = Image.new("RGB", (128, 128), (200, 50, 90))
    for fmt, suffix in (("png", ".png"), ("jpg", ".jpg"), ("webp", ".webp")):
        got = tmp_path / f"got{suffix}"
        want = tmp_path / f"want{suffix}"
        exporter._save_raster(src, got, fmt, 90, 300 if fmt != "webp" else None)
        _direct_save(src, want, fmt, 90, 300 if fmt != "webp" else None)
        assert got.read_bytes() == want.read_bytes()
    assert list(tmp_path.glob(".tmp_*")) == []


@pytest.mark.parametrize("fmt", ["png", "jpg", "webp"])
def test_all_raster_formats_roundtrip(fmt, tmp_path):
    dest = tmp_path / f"cover.{fmt}"
    exporter._save_raster(_img_atomic(), dest, fmt, 90, 300 if fmt != "webp" else None)
    assert dest.is_file() and dest.stat().st_size > 0
    with Image.open(dest) as im:
        im.load()
        assert im.size == (32, 32)
    assert list(tmp_path.glob(".tmp_*")) == []


def test_save_tiff_still_keeps_tags_and_bytes(tmp_path):
    src = _img_atomic()
    got = tmp_path / "got.tif"
    exporter.save_tiff_still(src, got, 300)
    assert got.is_file() and got.stat().st_size > 0
    with Image.open(got) as im:
        im.load()
        assert im.size == (32, 32)
        assert im.info.get("dpi") == (300, 300)
        assert im.tag_v2.get(259) == 5  # TIFF Compression=LZW
    # Bytes iguales al comportamiento previo (save directo con mismos kwargs).
    want = tmp_path / "want.tif"
    src.convert("RGB").save(str(want), "TIFF", compression="tiff_lzw",
                            dpi=(300, 300))
    assert got.read_bytes() == want.read_bytes()
    assert list(tmp_path.glob(".tmp_*")) == []


def test_save_tiff_still_clamps_dpi(tmp_path):
    dest = tmp_path / "low.tif"
    exporter.save_tiff_still(_img_atomic(), dest, 10)
    with Image.open(dest) as im:
        im.load()
        assert im.info.get("dpi") == (72, 72)


# ---- from tests/test_export_hygiene.py: Phase C (v1.7): export hygiene tests (fingerprint guard + encoder select). ...


def _img_hygiene(color=(10, 20, 30)):
    return Image.new("RGB", (64, 64), color)


def test_fingerprint_stable_and_sensitive():
    meta = {"method": "bayer8", "dissolve": {"seed": 1}}
    chain = [{"img": _img_hygiene(), "repeat": 1}]
    spec = {"mode": "morph", "frames": 8, "fps": 24}
    a = clip_fingerprint(_img_hygiene(), meta, chain, spec)
    assert clip_fingerprint(_img_hygiene(), meta, chain, spec) == a
    # any input change flips it: src, preset, chain repeat, spec
    assert clip_fingerprint(_img_hygiene((99, 0, 0)), meta, chain, spec) != a
    assert clip_fingerprint(_img_hygiene(), {"method": "floyd"}, chain, spec) != a
    chain2 = [{"img": _img_hygiene(), "repeat": 2}]
    assert clip_fingerprint(_img_hygiene(), meta, chain2, spec) != a
    assert clip_fingerprint(_img_hygiene(), meta, chain, {**spec, "fps": 30}) != a


def test_video_io_defaults_to_libx264():
    import inspect

    from app import video_io

    # F3: hardware probing exists but stays opt-in — `codec` is never a
    # caller knob, and both writers default to historical libx264.
    assert video_io.HW_ENCODERS == ("h264_nvenc", "h264_qsv", "h264_amf")
    assert hasattr(video_io, "available_hw_encoders")
    assert hasattr(video_io, "detect_hw_encoder")
    assert "codec" not in inspect.signature(video_io.write_mp4).parameters
    assert "codec" not in inspect.signature(video_io.write_mp4_iter).parameters
    for fn in (video_io.write_mp4, video_io.write_mp4_iter):
        assert inspect.signature(fn).parameters["hw_encode"].default is False


def test_write_mp4_libx264(tmp_path):
    from app.video_io import has_video, write_mp4, write_mp4_iter

    if not has_video():
        import pytest
        pytest.skip("video backend missing")
    frames = [_img_hygiene((i * 20 % 256, 0, 0)) for i in range(4)]
    out = write_mp4(frames, tmp_path / "a.mp4", fps=8)
    assert out.is_file() and out.stat().st_size > 0
    out2, n = write_mp4_iter(iter(frames), tmp_path / "b.mp4", fps=8)
    assert n == 4 and out2.is_file()


def test_prefs_ignores_legacy_encoder_field(tmp_path):
    import json

    from app.export_prefs import ExportPrefs, load_prefs, normalize_prefs, save_prefs

    # Old prefs JSON may still carry mp4_encoder: loads fine, field is gone.
    (tmp_path / "p.json").write_text(json.dumps({"mp4_encoder": "auto"}),
                                     encoding="utf-8")
    prefs = load_prefs(tmp_path / "p.json")
    assert not hasattr(prefs, "mp4_encoder")
    normalize_prefs(prefs)
    assert not hasattr(prefs, "mp4_encoder")
    save_prefs(ExportPrefs(), tmp_path / "q.json")
    assert "mp4_encoder" not in json.loads(
        (tmp_path / "q.json").read_text(encoding="utf-8"))
    legacy = load_prefs(tmp_path / "nope.json")
    assert not hasattr(legacy, "mp4_encoder")


def test_export_service_writes_mp4(tmp_path):
    from app.presets import Preset
    from app.services.export_service import export_full
    from app.video_io import has_video

    if not has_video():
        import pytest
        pytest.skip("video backend missing")
    preset = Preset(name="t")
    paths, _skipped = export_full(
        _img_hygiene(), preset, tmp_path, base="c",
        mp4=True, mp4_fps=8, mp4_size="720p",
        gif_frames=4, gif_mode="both",
    )
    assert paths["video"].is_file()


def test_stale_badge_logic_without_qt():
    from app.ui import video_controller as vc

    class Win:
        pass

    w = Win()
    w._video_on = False
    w._video_frames = []
    w._video_fingerprint = ""
    # no badge widgets -> no crash
    vc.sync_stale_badge(w)
    # badge widgets but video off -> hidden, no crash

    class Lbl:
        def __init__(self):
            self.text = ""
            self.visible = True

        def setText(self, t):
            self.text = t

        def setVisible(self, v):
            self.visible = v

    w.lbl_stale, w.btn_rebuild = Lbl(), Lbl()
    vc.sync_stale_badge(w)
    assert w.lbl_stale.visible is False


# ---- from tests/test_export_icc.py: P11 Task 1: blob sRGB embebido opt-in en `_save_raster`. ----


def _img_icc(color=(200, 50, 90)):
    return Image.new("RGB", (32, 32), color)


def test_srgb_icc_blob_valid():
    blob = exporter._srgb_icc_bytes()
    assert isinstance(blob, bytes)
    # Sanity del header ICC (no tamaño exacto: varia entre Pillow):
    # 0-3 = tamaño del perfil, 36-39 = firma 'acsp'.
    assert len(blob) >= 128 and int.from_bytes(blob[0:4], "big") == len(blob)
    assert blob[36:40] == b"acsp"
    ImageCms.getOpenProfile(io.BytesIO(blob))


def test_icc_off_identical(tmp_path):
    """`icc=False` == sin flag: bytes identicos (export intacto con OFF)."""
    for fmt, suffix in (("png", ".png"), ("jpg", ".jpg"), ("webp", ".webp"),
                        ("tiff", ".tif")):
        a = tmp_path / f"off_a{suffix}"
        b = tmp_path / f"off_b{suffix}"
        exporter._save_raster(_img_icc(), a, fmt, 90, 300)
        exporter._save_raster(_img_icc(), b, fmt, 90, 300, icc=False)
        assert a.read_bytes() == b.read_bytes()


def test_icc_on_embeds_png_jpg(tmp_path):
    """Con `icc=True`, PNG/JPG reabren con el blob en `info["icc_profile"]`."""
    blob = exporter._srgb_icc_bytes()
    assert blob is not None
    for fmt, suffix in (("png", ".png"), ("jpg", ".jpg"), ("webp", ".webp"),
                        ("tiff", ".tif")):
        dest = tmp_path / f"on{suffix}"
        exporter._save_raster(_img_icc(), dest, fmt, 90, 300, icc=True)
        with Image.open(dest) as reopened:
            assert reopened.info.get("icc_profile") == blob


# ---- from tests/test_export_unified.py: R1 Task 2: firma keyword-only unica + canvas vivo (ruptura D2 aplicada). ----


CANVAS_LIVE = 1080


PREFS_STALE_SIZE = 1024


_PINNED_KEYWORD_PARAMS = ("size", "format", "quality", "dpi", "icc", "social")


_UNIFIED_TAIL = ("size", "format", "quality", "mp4", "mp4_size", "webp",
                 "apng", "tiff", "social", "dpi", "icc", "sep",
                 "sep_trap", "sp404")


def _set_canvas_1080(window):
    for spn in (window.spn_canvas_w, window.spn_canvas_h):
        spn.blockSignals(True)
        spn.setValue(CANVAS_LIVE)
        spn.blockSignals(False)
    window.refresh()
    preset = window.current_params()
    assert preset.export_size == CANVAS_LIVE == max(preset.canvas_w, preset.canvas_h)
    return preset


def _save_stale_prefs(window, base):
    from app.export_prefs import ExportPrefs, save_prefs

    window.src_name = base
    save_prefs(ExportPrefs(out_dir=str(window.out_dir), base=base,
                           image=True, size=PREFS_STALE_SIZE,
                           src_name=base),
               window._prefs_path)


def test_quick_uses_live_canvas_not_prefs_size(window, qt_app, monkeypatch):
    """Quick con canvas cambiado exporta el canvas vivo, no prefs viejas."""
    from app.ui import export_flow as ef

    _set_canvas_1080(window)
    _save_stale_prefs(window, "quick1080")
    captured = {}
    monkeypatch.setattr(window, "_run_export",
                        lambda *a, **k: captured.update(k))
    ef.export(window, quick=True)
    assert captured, "quick debe llamar a _run_export sin abrir dialogo"
    assert captured["size"] == CANVAS_LIVE
    assert captured["size"] != PREFS_STALE_SIZE


def test_dialog_ignores_prefs_size(window, qt_app, monkeypatch):
    """El dialogo propone el canvas vivo aunque prefs.size sea viejo."""
    from PySide6.QtWidgets import QDialog

    from app.ui import export_flow as ef
    from app.ui.export_dialog import ExportDialog

    _set_canvas_1080(window)
    _save_stale_prefs(window, "dlg1080")
    seen = {}

    class _CaptureDialog:
        DialogCode = QDialog.DialogCode

        def __init__(self, *a, **k):
            seen["args"] = a
            seen["kwargs"] = k

        def exec(self):
            return QDialog.DialogCode.Rejected  # solo importa el init

        def deleteLater(self):
            pass

    monkeypatch.setattr("app.ui.export_dialog.ExportDialog", _CaptureDialog)
    ef.export(window, quick=False)
    assert seen, "el dialogo debe construirse"
    assert seen["kwargs"]["size"] == CANVAS_LIVE
    assert seen["kwargs"]["size"] != PREFS_STALE_SIZE

    from PIL import Image

    from tests.conftest import close_dialog

    dlg = ExportDialog(Image.new("RGB", (64, 64), (90, 60, 140)),
                       {"ratio": "1:1"}, size=CANVAS_LIVE)
    try:
        assert f"{CANVAS_LIVE}×{CANVAS_LIVE} (from CANVAS)" in dlg.lbl_dims.text()
    finally:
        close_dialog(dlg)


def _keyword_only_params(fn, names):
    sig = inspect.signature(fn)
    return [name for name in names
            if sig.parameters.get(name) is not None
            and sig.parameters[name].kind is inspect.Parameter.KEYWORD_ONLY]


def _tail_order(fn):
    names = [p.name for p in inspect.signature(fn).parameters.values()]
    return [n for n in names if n in _UNIFIED_TAIL]


def test_no_positional_export_calls():
    """Ruptura D2 aplicada: las 5 firmas son keyword-only tras su prefijo
    y comparten el orden unificado (size ... sp404).

    Prefijos posicionales que se quedan: ``win`` (run_export,
    _run_export_sync), ``src/preset/out_dir`` (export_full,
    ExportWorker) e ``img/meta`` (ExportDialog).
    """
    import app.services.export_service as es
    import app.ui.export_flow as ef
    from app.ui.export_dialog import ExportDialog
    from app.ui.workers import ExportWorker

    targets = {
        "run_export": ef.run_export,
        "_run_export_sync": ef._run_export_sync,
        "export_full": es.export_full,
        "ExportWorker": ExportWorker.__init__,
        "ExportDialog": ExportDialog.__init__,
    }
    not_keyword = {name: [n for n in _PINNED_KEYWORD_PARAMS
                          if n not in _keyword_only_params(fn, _PINNED_KEYWORD_PARAMS)]
                   for name, fn in targets.items()}
    assert not_keyword == {name: [] for name in targets}, (
        "parametros que aun aceptan posicionales: "
        f"{not_keyword} (T2: todo keyword-only)")
    bad_order = {name: _tail_order(fn)
                 for name, fn in targets.items()
                 if _tail_order(fn) != list(_UNIFIED_TAIL)}
    assert bad_order == {}, (
        f"orden unificado roto (size ... sp404): {bad_order}")


def test_export_metadata_has_no_absolute_paths(tmp_path: Path):
    """Hardening W1 Task 2: metadata.json never ships absolute paths.

    Pins the current contract: only names/params go in the bundle, never the
    user's machine layout (Windows drive, macOS home or the tmp dir).
    """
    from app.exporter import ExportOptions, ExportSelection, export_with_options

    opts = ExportOptions(
        base="meta",
        size=128,
        selection=ExportSelection(image=True, thumb_1080p=True, metadata=True),
    )
    paths, skipped = export_with_options(
        _img_export(), tmp_path, opts, meta={"ratio": "1:1"})
    assert skipped == [] and "metadata" in paths
    import json
    import re

    data = json.loads(paths["metadata"].read_text(encoding="utf-8"))

    def _strings(value):
        if isinstance(value, str):
            yield value
        elif isinstance(value, dict):
            for k, v in value.items():
                yield from _strings(k)
                yield from _strings(v)
        elif isinstance(value, (list, tuple)):
            for item in value:
                yield from _strings(item)

    strings = list(_strings(data))
    assert strings, "metadata has no string values"
    drive = re.compile(r"^[A-Za-z]:[\\/]")  # anchored Windows absolute path
    assert not any(drive.match(s) for s in strings), strings
    assert not any("/Users/" in s or "/home/" in s for s in strings), strings
    assert str(tmp_path) not in strings, strings
