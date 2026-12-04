import json


import zipfile


from PIL import Image


from pathlib import Path


from app.batch import batch_process


from app.presets import Preset


"""Delivery bundle pins (preset-pack, batch, distro, licenses, .trakk). (merged dic-2026, 0 tests removed)."""


# ---- from tests/test_pack.py: v1.8 Fase C: preset-pack share + batch bundle-as-ZIP. ----


def _preset_dir(d, name="Mine", palette="BW", custom=None):
    from app.presets import Preset, save_preset

    kw = {"name": name, "palette": palette}
    if custom is not None:
        kw["custom_palette"] = custom
    return save_preset(Preset(**kw), d)


def test_pack_roundtrip_with_palette(tmp_path):
    from app.pack import export_pack, import_pack
    from app.presets import load_preset

    src_p, src_a = tmp_path / "p", tmp_path / "a"
    (src_a).mkdir()
    _preset_dir(src_p, "Mine", palette="BW")
    (src_a / "Custom9.json").write_text(json.dumps(
        {"name": "Custom9", "colors": [[10, 20, 30], [200, 210, 220]]}),
        encoding="utf-8")
    out = export_pack(["Mine"], src_p, src_a, tmp_path / "pack.zip")
    assert out.is_file()
    with zipfile.ZipFile(out) as zf:
        names = sorted(zf.namelist())
    assert names == ["pack.json", "palettes/Custom9.json", "presets/Mine.json"]

    dst_p, dst_a = tmp_path / "q", tmp_path / "b"
    rep = import_pack(out, dst_p, dst_a)
    assert rep == {"presets_imported": ["Mine"], "presets_skipped": [],
                   "palettes_imported": ["Custom9"], "palettes_skipped": []}
    assert load_preset("Mine", dst_p).palette == "BW"
    # second import skips existing, imports nothing
    rep2 = import_pack(out, dst_p, dst_a)
    assert rep2["presets_imported"] == [] and rep2["presets_skipped"] == ["Mine"]
    assert rep2["palettes_skipped"] == ["Custom9"]


def test_pack_rejects_traversal_and_invalid(tmp_path):
    import pytest

    from app.pack import export_pack, import_pack

    src_p = tmp_path / "p"
    _preset_dir(src_p, "Mine")
    with pytest.raises(ValueError):
        export_pack([], src_p, tmp_path / "a", tmp_path / "e.zip")
    with pytest.raises(FileNotFoundError):
        export_pack(["Nope"], src_p, tmp_path / "a", tmp_path / "e.zip")
    evil = tmp_path / "evil.zip"
    with zipfile.ZipFile(evil, "w") as zf:
        zf.writestr("../evil.json", "{}")
    with pytest.raises(ValueError):
        import_pack(evil, tmp_path / "q", tmp_path / "b")
    bad = tmp_path / "bad.zip"
    with zipfile.ZipFile(bad, "w") as zf:
        zf.writestr("presets/X.json", json.dumps({"name": "X", "method": "nope"}))
    with pytest.raises(ValueError):
        import_pack(bad, tmp_path / "q2", tmp_path / "b2")


def test_pack_builtin_palette_needs_no_file(tmp_path):
    from app.pack import export_pack

    src_p = tmp_path / "p"
    _preset_dir(src_p, "Mine", palette="VAPOR")
    out = export_pack(["Mine"], src_p, tmp_path / "a", tmp_path / "pack.zip")
    with zipfile.ZipFile(out) as zf:
        names = sorted(zf.namelist())
    assert names == ["pack.json", "presets/Mine.json"]


def test_pack_blank_names_never_write_empty_stem(tmp_path):
    """A blank preset/palette name must not produce `.json` (empty stem)."""
    from app.pack import _safe_name, import_pack

    assert _safe_name("") == "pack"
    assert _safe_name("!!!") == "___"  # non-empty: never `.json`
    # A palette whose JSON name is blank imports under its member stem.
    pack = tmp_path / "blank.zip"
    with zipfile.ZipFile(pack, "w") as zf:
        zf.writestr("pack.json", "{}")
        zf.writestr("palettes/anon.json", json.dumps(
            {"name": "", "colors": [[10, 20, 30], [200, 210, 220]]}))
    dst_p, dst_a = tmp_path / "q", tmp_path / "b"
    rep = import_pack(pack, dst_p, dst_a)
    assert rep["palettes_imported"] == ["anon"]
    assert (dst_a / "anon.json").exists()


def test_bundle_zip_roundtrip_and_empty(tmp_path):
    import pytest

    from app.pack import bundle_zip

    d = tmp_path / "out"
    d.mkdir()
    Image.new("RGB", (8, 8), (1, 2, 3)).save(d / "a.jpg", "JPEG", quality=90)
    (d / "b.txt").write_text("hi", encoding="utf-8")
    dest = bundle_zip(d)
    assert dest.is_file() and dest.name == "out_bundle.zip"
    with zipfile.ZipFile(dest) as zf:
        assert sorted(zf.namelist()) == ["a.jpg", "b.txt"]
    with pytest.raises(ValueError):
        bundle_zip(tmp_path / "missing")
    e = tmp_path / "e2"
    e.mkdir()
    with pytest.raises(ValueError):
        bundle_zip(e)


# ---- from tests/test_batch.py: Batch tests: 3 temp images, skip_existing, errors. ----


def _make_inputs(d: Path, n: int = 3) -> None:
    for i in range(n):
        Image.new("RGB", (48, 48), (30 * i + 40, 90, 140)).save(d / f"beat{i}.png")


def test_batch_three_images(tmp_path: Path):
    src = tmp_path / "in"
    dst = tmp_path / "out"
    src.mkdir()
    _make_inputs(src)
    seen: list[tuple[int, int, str]] = []
    results = batch_process(src, dst, Preset(name="t", method="bayer4", palette="SLIME"), progress_cb=lambda a, b, c: seen.append((a, b, c)))
    assert len(results) == 3
    assert all(r["status"] == "ok" for r in results)
    assert len(seen) == 3 and seen[-1][0] == 3
    for r in results:
        for o in r["outputs"]:
            assert Path(o).exists()


def test_batch_skip_existing(tmp_path: Path):
    src = tmp_path / "in"
    dst = tmp_path / "out"
    src.mkdir()
    _make_inputs(src, 1)
    preset = Preset(name="t", method="bayer4", palette="BW")
    batch_process(src, dst, preset)
    again = batch_process(src, dst, preset)
    assert again[0]["status"] == "skipped"


def test_batch_bad_input_dir(tmp_path: Path):
    import pytest

    with pytest.raises(NotADirectoryError):
        batch_process(tmp_path / "nodir", tmp_path / "o", Preset(name="t"))


def test_batch_with_vector(tmp_path: Path):
    src = tmp_path / "in"
    dst = tmp_path / "out"
    src.mkdir()
    _make_inputs(src, 1)
    preset = Preset(name="t", method="bayer4", palette="BW", vector_export=True, vector_cell=8)
    results = batch_process(src, dst, preset)
    assert results[0]["status"] == "ok"
    assert any(o.endswith("_vector.svg") for o in results[0]["outputs"])
    again = batch_process(src, dst, preset)
    assert again[0]["status"] == "skipped"


def test_batch_with_gif(tmp_path: Path):
    src = tmp_path / "in"
    dst = tmp_path / "out"
    src.mkdir()
    _make_inputs(src, 1)
    preset = Preset(name="t", method="bayer4", palette="BW", gif_export=True, gif_frames=2)
    results = batch_process(src, dst, preset)
    assert results[0]["status"] == "ok"
    assert any(o.endswith("_gif.gif") for o in results[0]["outputs"])
    again = batch_process(src, dst, preset)
    assert again[0]["status"] == "skipped"


def test_batch_skips_bad_file(tmp_path: Path):
    src = tmp_path / "in"
    dst = tmp_path / "out"
    src.mkdir()
    (src / "fake.png").write_bytes(b"this is not an image")
    Image.new("RGB", (32, 32), (10, 20, 30)).save(src / "ok.png")
    results = batch_process(src, dst, Preset(name="t", method="bayer4", palette="BW"))
    by_name = {r["file"]: r["status"] for r in results}
    assert by_name["fake.png"] == "error"
    assert by_name["ok.png"] == "ok"


def test_batch_jpg_small(tmp_path: Path):
    src = tmp_path / "in"
    dst = tmp_path / "dst"
    src.mkdir()
    _make_inputs(src, 1)
    preset = Preset(name="t", method="bayer4", palette="BW",
                    export_format="jpg", export_quality=80, export_size=64)
    results = batch_process(src, dst, preset)
    assert results[0]["status"] == "ok"
    assert any(o.endswith(".jpg") and Path(o).exists() for o in results[0]["outputs"])
    again = batch_process(src, dst, preset)
    assert again[0]["status"] == "skipped"


def test_batch_same_stem_inputs_do_not_overwrite(tmp_path: Path):
    """cover.png + cover.jpg: same base used to write one bundle twice."""
    src = tmp_path / "in"
    dst = tmp_path / "out"
    src.mkdir()
    Image.new("RGB", (32, 32), (200, 10, 10)).save(src / "cover.png")
    Image.new("RGB", (32, 32), (10, 200, 10)).save(src / "cover.jpg")
    preset = Preset(name="t", method="bayer4", export_format="png")
    results = batch_process(src, dst, preset, jobs=1)
    assert [r["status"] for r in results] == ["ok", "ok"]
    images = sorted(p.name for p in dst.glob("cover*.png") if "thumb" not in p.name)
    assert images == ["cover_jpg.png", "cover_png.png"]
    # Running again must skip both (naming stays stable run to run).
    again = batch_process(src, dst, preset, jobs=1)
    assert [r["status"] for r in again] == ["skipped", "skipped"]


def test_batch_unit_helpers(tmp_path: Path):
    import json

    from app.batch import _outputs_for, _render_one, _sort_results, build_extras, options_from_preset, render_single_image

    preset = Preset(name="t", method="bayer4", palette="SLIME", vector_export=True,
                    gif_export=True, gif_frames=2, export_format="png", export_size=64)
    opts = options_from_preset(preset)
    assert opts.selection.vector is True and opts.selection.anim is True
    outs = _outputs_for(tmp_path, "b", preset)
    assert any(str(o).endswith((".png", ".jpg")) for o in outs)
    img = Image.new("RGB", (48, 48), (90, 100, 140))
    assert render_single_image(img, preset).size == (48, 48)
    svg, frames = build_extras(img, preset)
    assert svg is not None and svg.startswith("<svg")
    assert frames is not None and len(frames) == 2
    plain = Preset(name="t", method="bayer4", palette="BW")
    assert build_extras(img, plain) == (None, None)
    # _render_one error path (bad file) returns an error dict, never raises.
    bad = _render_one((str(tmp_path / "nope.png"), str(tmp_path), "b",
                       json.dumps(plain.to_dict())))
    assert bad["status"] == "error"
    # cancel flag aborts before processing anything.
    src = tmp_path / "in2"
    src.mkdir()
    _make_inputs(src, 2)
    results = batch_process(src, tmp_path / "o2", Preset(name="t", method="bayer4"),
                            cancel=[True])
    assert results == []
    by_name = [{"file": "b.png", "status": "ok"}, {"file": "a.png", "status": "ok"}]
    files = [tmp_path / "b.png", tmp_path / "a.png"]
    _sort_results(by_name, files)  # in place, like input order
    assert [r["file"] for r in by_name] == ["b.png", "a.png"]


# ---- from tests/test_distro.py: v1.8 Fase A: distributor delivery (DISTRO_3000 + validator + TIFF + DPI). ----


def _img_distro(w=64, h=64, color=(10, 20, 30)):
    return Image.new("RGB", (w, h), color)


def test_distro_preset_is_symmetric_and_valid(tmp_path):
    from app.canvas import doc_dimensions
    from app.presets import ensure_bundled, load_preset

    ensure_bundled(tmp_path)
    p = load_preset("DISTRO_3000", tmp_path)
    p.validate()
    assert (p.ratio, p.export_size) == ("1:1", 3000)
    assert (p.export_format, p.export_quality) == ("jpg", 90)
    assert doc_dimensions(p.ratio, p.export_size, p.canvas_w, p.canvas_h) == (3000, 3000)


def test_validate_session_ready():
    from app.distro import distro_summary, validate_session

    checks = validate_session(3000, 3000, "jpg", 3000, 3000, 90)
    assert all(c.ok for c in checks)
    ok, _summary = distro_summary(checks)
    assert ok


def test_validate_session_flags_each_problem():
    from app.distro import validate_session

    def codes(**kw):
        args = {"doc_w": 3000, "doc_h": 3000, "fmt": "jpg",
                "src_w": 3000, "src_h": 3000, "quality": 90}
        args.update(kw)
        return {c.code for c in validate_session(**args) if not c.ok}

    assert codes(doc_h=2000) == {"square"}
    assert codes(doc_w=1080, doc_h=1080) == {"size"}
    assert codes(fmt="png") == {"format"}
    assert codes(quality=70) == {"quality"}
    assert codes(src_w=1000, src_h=800) == {"upscale"}
    # hints are honest (mention the actual numbers)
    from app.distro import validate_session as vs

    bad = [c for c in vs(3000, 2000, "png", 500, 500, 70) if not c.ok]
    assert len(bad) >= 4
    assert all(c.hint for c in bad)


def test_validate_file_roundtrip(tmp_path):
    from app.distro import distro_summary, validate_file

    good = tmp_path / "cover.jpg"
    _img_distro(3000, 3000).save(str(good), "JPEG", quality=90)
    checks = validate_file(good)
    ok, _summary = distro_summary(checks)
    assert ok

    bad = tmp_path / "small.png"
    _img_distro(800, 600).save(str(bad), "PNG")
    codes = {c.code for c in validate_file(bad) if not c.ok}
    assert {"square", "size", "format"} <= codes

    missing = validate_file(tmp_path / "nope.jpg")
    assert missing and not missing[0].ok and missing[0].code == "readable"


def test_validate_file_mode_must_be_rgb(tmp_path):
    from app.distro import validate_file

    gray = tmp_path / "g.jpg"
    Image.new("L", (3000, 3000), 128).save(str(gray), "JPEG", quality=90)
    codes = {c.code for c in validate_file(gray) if not c.ok}
    assert "mode" in codes


def test_tiff_still_roundtrip_with_tags(tmp_path):
    from app.exporter import save_tiff_still

    out = tmp_path / "print.tif"
    save_tiff_still(_img_distro(128, 128), out, dpi=300)
    with Image.open(out) as im:
        im.load()
        assert im.size == (128, 128) and im.mode == "RGB"
        assert im.info.get("compression") == "tiff_lzw"
        assert tuple(im.info.get("dpi", (0, 0))) == (300, 300)


def test_export_options_dpi_validation_and_metadata(tmp_path):
    import pytest

    from app.exporter import ExportOptions, ExportSelection, export_with_options

    assert ExportOptions().dpi == 300
    with pytest.raises(ValueError):
        ExportOptions(dpi=50)
    with pytest.raises(ValueError):
        ExportOptions(dpi=601)
    sel = ExportSelection(image=True, metadata=True)
    opts = ExportOptions(format="jpg", quality=90, dpi=300, size=128, selection=sel)
    paths, _sk = export_with_options(_img_distro(), tmp_path, opts, meta={"ratio": "1:1"})
    with Image.open(paths["image"]) as im:
        assert tuple(im.info.get("dpi", (0, 0))) == (300, 300)
    meta2 = json.loads((tmp_path / "trakkart_cover_metadata.json").read_text(
        encoding="utf-8"))
    assert meta2["export"]["dpi"] == 300


def test_separation_plates_carry_dpi(tmp_path):
    from app.separations import write_separations

    paths = write_separations(_img_distro(64, 64), [(0, 0, 0), (255, 255, 255)],
                              tmp_path, "s", dpi=300)
    assert len(paths) == 2
    with Image.open(paths[0]) as im:
        # PNG stores DPI as float pixels/meter: 300000/0.0254 rounds.
        got = im.info.get("dpi", (0, 0))
        assert all(abs(d - 300) < 0.01 for d in got)


def test_export_service_writes_tiff_extra(tmp_path):
    from app.presets import Preset
    from app.services.export_service import export_full

    preset = Preset(name="t")
    paths, _skipped = export_full(
        _img_distro(), preset, tmp_path, base="c", size=128,
        tiff=True, dpi=300,
        gif_frames=2, gif_mode="both",
    )
    assert paths["tiff"].is_file() and paths["tiff"].suffix == ".tif"
    with Image.open(paths["tiff"]) as im:
        im.load()
        assert tuple(im.info.get("dpi", (0, 0))) == (300, 300)
        assert im.size[0] == im.size[1]


def test_prefs_carry_tiff_and_dpi(tmp_path):
    from app.export_prefs import ExportPrefs, load_prefs, normalize_prefs, save_prefs

    prefs = ExportPrefs(tiff=True, dpi=150)
    save_prefs(prefs, tmp_path / "p.json")
    back = load_prefs(tmp_path / "p.json")
    assert back.tiff is True and back.dpi == 150
    weird = ExportPrefs(dpi=50)
    normalize_prefs(weird)
    assert weird.dpi == 72


# ---- from tests/test_licenses.py: Pines legales Qt/LGPL: oferta escrita + relink frozen + one-dir (P12 Task 1). ----


ROOT = Path(__file__).resolve().parents[1]


NOTICES = ROOT / "THIRD-PARTY-NOTICES.md"


def _notices():
    return NOTICES.read_text(encoding="utf-8")


def test_qt_written_offer():
    # Espejo FFmpeg: corresponding source Qt a peticion via repo, >=3 anios.
    text = _notices()
    assert "corresponding source" in text
    assert "Qt" in text
    low = text.lower()
    assert "at least three years" in low
    assert "https://github.com/shardbeats/TRAKKART" in text
    assert "https://download.qt.io" in text
    assert "https://pypi.org/project/PySide6/" in text


def test_qt_relink_names_frozen_path():
    # Ruta frozen explicita + DLLs reales verificadas + reemplazables.
    text = _notices()
    assert "TRAKKART.exe" in text
    assert "_internal" in text
    assert "PySide6" in text
    assert "Qt6Core.dll" in text
    assert "Qt6Gui.dll" in text
    assert "Qt6Widgets.dll" in text
    assert ".pyd" in text
    low = text.lower()
    assert "relink" in low
    assert "replac" in low


def test_build_stays_onedir():
    # Guarda el relink: un cambio silencioso a onefile lo romperia.
    text = (ROOT / "build_portable.py").read_text(encoding="utf-8")
    assert "--onedir" in text
    assert "--onefile" not in text


# ---- from tests/test_trakk.py: Project (.trakk) round-trip + recipe undo (pure, no UI). ----


def _img_trakk(w=32, h=24, color=(120, 40, 200)):
    return Image.new("RGB", (w, h), color)


def test_recipe_undo_push_undo_redo():
    from app.recipe_undo import RecipeUndo
    u = RecipeUndo(limit=3)
    assert u.push({"grain": 0.0}, "A") is True
    assert u.push({"grain": 0.0}, "A") is False  # duplicado: no-op
    assert u.push({"grain": 30.0}, "A") is True
    got = u.undo({"grain": 30.0}, "A")
    assert got == ({"grain": 30.0}, "A")
    assert u.can_redo()
    got2 = u.redo({"grain": 0.0}, "A")
    assert got2 == ({"grain": 30.0}, "A")
    assert not u.can_redo()


def test_recipe_undo_empty_and_branch():
    from app.recipe_undo import RecipeUndo
    u = RecipeUndo()
    assert u.undo() is None and u.redo() is None
    u.push({"a": 1})
    u.undo({"a": 2})
    assert u.can_redo()
    u.push({"a": 3})  # nueva rama: redo se limpia
    assert not u.can_redo()


def test_recipe_undo_independent_from_image_history():
    from app.ops import ImageHistory
    from app.recipe_undo import RecipeUndo
    ih, ru = ImageHistory(), RecipeUndo()
    ih.push(_img_trakk())
    ru.push({"grain": 5.0})
    assert ih.undo(_img_trakk()) is not None and ru.undo() == ({"grain": 5.0}, "")


def test_trakk_roundtrip(tmp_path):
    from app import trakk
    from app.presets import Preset
    src = _img_trakk()
    preset = Preset(name="t", method="floyd", grain=30.0)
    morph_img = _img_trakk(16, 16, (10, 200, 90))
    p = trakk.save_project(
        tmp_path / "job.trakk", src=src, preset_dict=preset.to_dict(),
        preset_name="t", src_name="job",
        envelopes={"grain": [[0.0, 1.0], [1.0, 0.5]]},
        morph=[{"img": morph_img, "name": "b.png", "fx": 50.0, "fy": 50.0,
                "zoom": 1.0, "repeat": 2}],
        clip_ref={"path": "C:/nope/clip.mp4", "start": 0, "end": -1})
    back = trakk.load_project(p)
    assert list(back["src"].get_flattened_data()) == list(src.get_flattened_data())
    assert Preset.from_dict(back["preset_dict"]).grain == 30.0
    assert back["preset_name"] == "t" and back["src_name"] == "job"
    assert back["envelopes"] == {"grain": [[0.0, 1.0], [1.0, 0.5]]}
    assert len(back["morph"]) == 1 and back["morph"][0]["repeat"] == 2
    assert list(back["morph"][0]["img"].get_flattened_data()) == list(morph_img.get_flattened_data())
    assert back["clip_ref"]["path"] == "C:/nope/clip.mp4"
    assert back["warnings"] == []


def test_trakk_missing_morph_warns_not_fails(tmp_path):
    import zipfile
    from app import trakk
    p = trakk.save_project(tmp_path / "m.trakk", src=_img_trakk(),
                           preset_dict={"method": "floyd"})
    # Romper el zip: quitar el morph del json es válido (lista vacía)...
    back = trakk.load_project(p)
    assert back["warnings"] == [] and back["preset_dict"]["method"] == "floyd"
    # ...y un morph declarado sin png avisa en vez de romper.
    import io
    import json
    doc = json.loads(zipfile.ZipFile(p).read("project.json").decode())
    doc["morph"] = [{"file": "morph_0.png", "name": "ghost",
                     "fx": 50.0, "fy": 50.0, "zoom": 1.0, "repeat": 1}]
    with zipfile.ZipFile(tmp_path / "g.trakk", "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("project.json", json.dumps(doc))
        buf = io.BytesIO()
        _img_trakk().save(buf, format="PNG")
        z.writestr("source.png", buf.getvalue())
    back2 = trakk.load_project(tmp_path / "g.trakk")
    assert back2["morph"] == [] and len(back2["warnings"]) == 1


def test_recipe_undo_ui_roundtrip(window):
    from app.presets import Preset

    window.refresh()
    before = window.current_params().to_dict()
    changed = dict(before)
    changed["grain"] = float(before.get("grain", 0.0)) + 30.0
    window._last_recipe_t -= 5.0  # fuera de la ventana: paso discreto
    window._apply_preset_obj(Preset.from_dict(changed))
    assert window._recipe_undo.can_undo()
    window.undo_recipe()
    assert window.current_params().to_dict() == before
    window.redo_recipe()
    assert window.current_params().to_dict()["grain"] == changed["grain"]


def test_trakk_corrupt_raises(tmp_path):
    import pytest
    from app import trakk
    bad = tmp_path / "bad.trakk"
    bad.write_bytes(b"not a zip")
    with pytest.raises(ValueError):
        trakk.load_project(bad)
    with pytest.raises(FileNotFoundError):
        trakk.load_project(tmp_path / "nope.trakk")


def test_autosave_roundtrip(window, tmp_path):
    from app import trakk
    from app.ui import project_flow as _pf
    assert _pf.autosave_now(window, data_dir=tmp_path) is True
    back = trakk.load_project(tmp_path / "recovery.trakk")
    assert list(back["src"].get_flattened_data()) == list(window.src.get_flattened_data())
    assert back["preset_dict"]["method"] == window.current_params().to_dict()["method"]


def test_autosave_no_image(window, tmp_path):
    from app.ui import project_flow as _pf
    src, window.src = window.src, None
    try:
        assert _pf.autosave_now(window, data_dir=tmp_path) is False
    finally:
        window.src = src
    assert not (tmp_path / "recovery.trakk").exists()


def test_clear_autosave(window, tmp_path):
    from app.ui import project_flow as _pf
    assert _pf.autosave_now(window, data_dir=tmp_path) is True
    _pf.clear_autosave(data_dir=tmp_path)
    assert not (tmp_path / "recovery.trakk").exists()
    _pf.clear_autosave(data_dir=tmp_path)


def _mock_question(monkeypatch, answer):
    from PySide6.QtWidgets import QMessageBox
    monkeypatch.setattr(
        QMessageBox, "question",
        lambda *a, **k: answer)


def test_recover_yes_restores(window, tmp_path, monkeypatch):
    from PySide6.QtWidgets import QMessageBox
    from app.presets import Preset
    from app.ui import project_flow as _pf
    window.refresh()
    saved = dict(window.current_params().to_dict())
    saved["grain"] = float(saved.get("grain", 0.0)) + 30.0
    window._last_recipe_t -= 5.0
    window._apply_preset_obj(Preset.from_dict(saved))
    assert _pf.autosave_now(window, data_dir=tmp_path) is True
    other = dict(saved)
    other["grain"] = 0.0
    window._last_recipe_t -= 5.0
    window._apply_preset_obj(Preset.from_dict(other))
    assert window.current_params().to_dict()["grain"] == 0.0
    _mock_question(monkeypatch, QMessageBox.StandardButton.Ok)
    assert _pf.maybe_recover_crash(window, data_dir=tmp_path) is True
    assert window.current_params().to_dict()["grain"] == saved["grain"]


def test_recover_no_clears(window, tmp_path, monkeypatch):
    from PySide6.QtWidgets import QMessageBox
    from app.ui import project_flow as _pf
    assert _pf.autosave_now(window, data_dir=tmp_path) is True
    _mock_question(monkeypatch, QMessageBox.StandardButton.Cancel)
    assert _pf.maybe_recover_crash(window, data_dir=tmp_path) is False
    assert not (tmp_path / "recovery.trakk").exists()


def test_no_recovery_no_dialog(window, tmp_path, monkeypatch):
    from app.ui import project_flow as _pf
    _mock_question(monkeypatch, None)  # si pregunta, rompe al comparar
    assert _pf.maybe_recover_crash(window, data_dir=tmp_path) is False
