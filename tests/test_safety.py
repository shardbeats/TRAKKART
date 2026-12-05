import logging


import sys


import pytest


from PIL import Image


from app.safety import MAX_VECTOR_CELLS, TooBigError, check_image, check_path, check_vector_cells


"""Infra guard pins (log, safety). (merged dic-2026, 0 tests removed)."""


# ---- from tests/test_log.py: File logging + crash hook (stdlib only, rotating, offscreen-safe). ----


def test_setup_logging_writes_file(tmp_path, monkeypatch):
    import app.log as _log

    monkeypatch.setattr(_log, "_INITIALIZED", False)
    path = _log.setup_logging(tmp_path)
    assert path == tmp_path / "trakkart.log"
    logging.getLogger("trakkart").info("hello-log")
    for h in logging.getLogger("trakkart").handlers:
        try:
            h.flush()
        except Exception:  # noqa: BLE001
            pass
    assert "hello-log" in path.read_text(encoding="utf-8")
    n = len(logging.getLogger("trakkart").handlers)
    _log.setup_logging(tmp_path)  # idempotent: no duplicate handler
    assert len(logging.getLogger("trakkart").handlers) == n


def test_crash_hook_logs_and_shows_dialog(tmp_path, monkeypatch, qt_app):
    import app.log as _log

    monkeypatch.setattr(_log, "_INITIALIZED", False)
    log_file = _log.setup_logging(tmp_path)
    import main as _main

    seen = {}
    monkeypatch.setattr(
        "PySide6.QtWidgets.QMessageBox.critical",
        lambda *a, **k: seen.setdefault("text", str(a[2]) if len(a) > 2 else ""))
    hook = _main.install_crash_hook(log_file)
    try:
        raise ValueError("boom-test")
    except ValueError:
        hook(*sys.exc_info())
    for h in logging.getLogger("trakkart").handlers:
        try:
            h.flush()
        except Exception:  # noqa: BLE001
            pass
    assert "boom-test" in log_file.read_text(encoding="utf-8")
    assert "boom-test" in seen.get("text", "") and str(tmp_path) in seen.get("text", "")


def test_report_error_block_and_remember(tmp_path, monkeypatch):
    import app.log as _log

    monkeypatch.setattr(_log, "_INITIALIZED", False)
    monkeypatch.setattr(_log, "_REPORT_SEQ", 0)
    monkeypatch.setattr(_log, "LAST_REPORT", None)
    log_file = _log.setup_logging(tmp_path)
    try:
        1 / 0
    except ZeroDivisionError as e:
        rid = _log.report_error("video preview", e, {"mode": "morph", "frames": 8})
    assert rid == "E0001"
    text = _log.last_report_text()
    assert "E0001" in text
    assert "video preview" in text and "morph" in text
    assert "ZeroDivisionError" in text and "Traceback" in text
    for h in logging.getLogger("trakkart").handlers:
        try:
            h.flush()
        except Exception:  # noqa: BLE001
            pass
    assert "E0001" in log_file.read_text(encoding="utf-8")
    rid2 = _log.report_error("still", ValueError("x"))
    assert rid2 == "E0002"


def test_friendly_messages():
    from app.log import friendly_message

    assert "internal bug" in friendly_message(
        ValueError("The truth value of an array with more than one "
                   "element is ambiguous. Use a.any() or a.all()"))
    assert "Out of memory" in friendly_message(MemoryError("nope"))
    assert "Out of memory" in friendly_message(
        Exception("GIF needs ~9GB transient (budget 1200MP)"))
    assert "too large" in friendly_message(Exception("TooBig 9000px"))
    assert "backend missing" in friendly_message(
        Exception("VideoBackendMissing: imageio"))
    assert "not found" in friendly_message(FileNotFoundError("x.json"))
    assert "corrupt" in friendly_message(Exception("cannot identify image file"))
    assert friendly_message(ValueError("weird xyz")) == "weird xyz"
    assert friendly_message("") == "Unknown error"


def test_split_report_tag():
    from app.log import split_report_tag

    assert split_report_tag("[E0012] boom") == ("E0012", "boom")
    assert split_report_tag("plain") == (None, "plain")
    assert split_report_tag("") == (None, "")


def test_dep_versions_survive_missing_metadata(monkeypatch, caplog):
    # One unreadable package must not drop the whole dependency line.
    import importlib.metadata as md
    import logging

    import main as _main

    real = md.version

    def version(name):
        if name == "numpy":
            raise md.PackageNotFoundError("numpy")
        return real(name)

    monkeypatch.setattr(md, "version", version)
    versions = _main._dep_versions()
    assert versions["numpy"] == "?"
    assert versions["numba"] != "?" and versions["Pillow"] != "?"
    with caplog.at_level(logging.INFO, logger="trakkart"):
        _main.log_dependency_versions()
    text = caplog.text
    assert "numpy=?" in text
    assert versions["numba"] in text and versions["Pillow"] in text


def test_worker_report_error_logs_in_thread(tmp_path, monkeypatch):
    import app.log as _log
    from app.ui.preview_worker import VideoWorker

    monkeypatch.setattr(_log, "_INITIALIZED", False)
    monkeypatch.setattr(_log, "LAST_REPORT", None)
    _log.setup_logging(tmp_path)
    from PIL import Image

    w = VideoWorker(Image.new("RGB", (8, 8)), None, 64, 4, "morph", False, 1)
    w._report_error(ValueError("truth value of an array is ambiguous"))
    text = _log.last_report_text()
    assert "video preview" in text and "morph" in text
    assert "ValueError" in text and "traceback:" in text


def test_ensure_faulthandler_enabled(monkeypatch, tmp_path):
    import faulthandler
    from app import log as _log
    monkeypatch.setenv("TRAKKART_DATA_DIR", str(tmp_path))
    try:
        assert _log.ensure_faulthandler() is True
        assert faulthandler.is_enabled()
    finally:
        _drop_faulthandler_handle(_log)


def _drop_faulthandler_handle(_log):
    """Reset the module-global handle so no tmp-file handle leaks across tests."""
    handle = _log._FAULTHANDLER_FILE
    _log._FAULTHANDLER_FILE = None
    _log._FAULTHANDLER_PATH = None
    if handle is not None:
        try:
            handle.close()
        except Exception:  # noqa: BLE001
            pass


def test_faulthandler_works_without_stderr(monkeypatch, tmp_path):
    # --windowed exe: sys.stderr is None, so enable() must target a file.
    import sys
    from app import log as _log
    monkeypatch.setenv("TRAKKART_DATA_DIR", str(tmp_path))
    monkeypatch.setattr(sys, "stderr", None)
    try:
        assert _log.ensure_faulthandler() is True
        assert (tmp_path / "faulthandler.log").exists()
    finally:
        _drop_faulthandler_handle(_log)


def test_faulthandler_reuses_handle(monkeypatch, tmp_path):
    import sys
    from app import log as _log
    monkeypatch.setenv("TRAKKART_DATA_DIR", str(tmp_path))
    monkeypatch.setattr(sys, "stderr", None)
    try:
        assert _log.ensure_faulthandler() is True
        h1 = _log._FAULTHANDLER_FILE
        assert h1 is not None
        assert _log.ensure_faulthandler() is True
        assert _log._FAULTHANDLER_FILE is h1  # same path -> no second open
    finally:
        _drop_faulthandler_handle(_log)


def test_format_report_has_env_block():
    from app.log import format_report
    _, text = format_report("test-action", ValueError("boom"))
    for needle in ("platform:", "python:", "frozen:", "numba:", "cpus:"):
        assert needle in text


def test_format_report_numba_missing(monkeypatch):
    import importlib.util
    monkeypatch.setattr(importlib.util, "find_spec", lambda *a, **k: None)
    from app.log import format_report
    _, text = format_report("test-action", ValueError("boom"))
    assert "numba: missing" in text


def test_format_report_env_never_breaks_report(monkeypatch):
    import platform
    monkeypatch.setattr(platform, "platform", lambda: 1/0)
    from app.log import format_report
    _, text = format_report("test-action", ValueError("boom"))
    assert "platform: unknown" in text and "ValueError: boom" in text


# ---- from tests/test_safety.py: Safety/stability tests: limits, cancel, prune, debounce. ----


def _img(w: int = 64, h: int = 64) -> Image.Image:
    return Image.new("RGB", (w, h), (10, 20, 30))


def test_check_image_ok():
    check_image(_img())


def test_check_image_side_limit():
    with pytest.raises(TooBigError):
        check_image(Image.new("RGB", (9000, 10)))


def test_check_image_mp_limit(monkeypatch):
    import app.safety as S

    monkeypatch.setattr(S, "MAX_MP", 0)
    with pytest.raises(TooBigError):
        check_image(_img())


def test_check_path_valid_and_invalid(tmp_path):
    p = tmp_path / "ok.png"
    _img().save(p)
    assert check_path(p) == (64, 64)
    bad = tmp_path / "x.png"
    bad.write_bytes(b"not an image")
    with pytest.raises(ValueError):
        check_path(bad)


def test_check_vector_cells_cap():
    check_vector_cells(100, 100)
    with pytest.raises(TooBigError):
        check_vector_cells(750, 750)
    assert 750 * 750 > MAX_VECTOR_CELLS


def test_vector_bundle_blocks_huge():
    from app.presets import Preset
    from app.vector import vector_bundle

    big = Image.new("RGB", (2000, 2000), (1, 2, 3))
    p = Preset(name="v", vector_cell=4)
    with pytest.raises(TooBigError):
        vector_bundle(big, p)


def test_batch_cancel_before_start(tmp_path):
    from app.batch import batch_process
    from app.presets import Preset

    src = tmp_path / "in"
    src.mkdir()
    _img(32, 32).save(src / "a.png")
    _img(32, 32).save(src / "b.png")
    out = batch_process(src, tmp_path / "o", Preset(name="t"), cancel=[True])
    assert out == []


def test_history_prune(tmp_path):
    import sqlite3

    from app.history import SCHEMA, HistoryStore

    # Seed 500 rows in ONE transaction (fsync-bound disks feel every
    # commit; the point under test is the cap, not 505 slow inserts).
    db = tmp_path / "h.db"
    conn = sqlite3.connect(str(db))
    conn.execute(SCHEMA)
    conn.executemany(
        "INSERT INTO exports (base, preset, params_json, files_json, created_at)"
        " VALUES (?, ?, ?, ?, ?)",
        [(f"b{i}", "P", "{}", "[]", "2026-01-01T00:00:00+00:00") for i in range(500)],
    )
    conn.commit()
    conn.close()
    s = HistoryStore(db)
    for i in range(5):
        s.log_export(f"c{i}", "P", {}, [])
    assert len(s.list_exports(limit=1000)) == 500
    s.close()
