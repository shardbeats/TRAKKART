"""Progressive preview: proxy first, then an automatic document refine."""

import pytest
from PIL import Image

from app.presets import Preset


class _Sig:
    def __init__(self):
        self.slots = []

    def connect(self, fn):
        self.slots.append(fn)

    def emit(self, *args):
        for fn in list(self.slots):
            fn(*args)


class _FakeWorker:
    made: list = []
    running = False

    def __init__(self, src, params, token, parent=None, *, full=False,
                 target=None, max_side=640, silent=False, draft=False):
        self.src = src
        self.params = params
        self.token = token
        self.full = full
        self.target = target
        self.max_side = max_side
        self.silent = silent
        self.draft = draft
        self.started = False
        self.finished_ok = _Sig()
        self.finished_err = _Sig()
        self.finished = _Sig()
        _FakeWorker.made.append(self)

    def isRunning(self):  # noqa: N802 (Qt casing)
        return _FakeWorker.running

    def start(self):
        self.started = True

    def requestInterruption(self):  # noqa: N802
        pass

    def wait(self, ms=0):
        return True

    def blockSignals(self, flag):  # noqa: N802
        pass

    def deleteLater(self):  # noqa: N802
        pass


@pytest.fixture
def fake_worker(monkeypatch):
    import app.ui.preview_worker as pw

    _FakeWorker.made = []
    _FakeWorker.running = False
    monkeypatch.setattr(pw, "PreviewWorker", _FakeWorker)
    return _FakeWorker


@pytest.fixture
def doc_preset(monkeypatch):
    p = Preset(name="doc", ratio="9:16", canvas_w=1688, canvas_h=3000,
               export_size=3000, method="bayer4")
    return p


def test_refine_timer_only_in_live_with_proxy(window):
    from app.ui import preview_controller as pc

    window.viewport_mode = "live"
    window._full_preview = False
    window._preview_is_proxy = True
    pc.schedule_refine(window)
    assert window._refine_timer.isActive()
    assert window._refine_timer.interval() == pc.REFINE_IDLE_MS

    pc.stop_refine(window)
    window.viewport_mode = "still"
    pc.schedule_refine(window)
    assert not window._refine_timer.isActive()

    window.viewport_mode = "live"
    window._full_preview = True
    pc.schedule_refine(window)
    assert not window._refine_timer.isActive()

    window._full_preview = False
    window._preview_is_proxy = False
    pc.schedule_refine(window)
    assert not window._refine_timer.isActive()


def test_refine_asks_for_document_size(window, fake_worker, doc_preset,
                                       monkeypatch):
    from app.ui import preview_controller as pc

    window.src = Image.new("RGB", (4000, 3000))
    monkeypatch.setattr(window, "current_params", lambda: doc_preset)
    window.viewport_mode = "live"
    window._full_preview = False
    window._preview_is_proxy = True
    window._preview_worker = None
    window._refine_worker = None

    pc.start_refine(window)

    w = window._refine_worker
    assert w is not None and w.started
    assert w.full is True
    assert w.silent is True
    assert w.target == (1688, 3000)
    assert w.token == window._preview_token
    assert window._preview_is_proxy is True  # still the proxy until it lands


def test_refine_falls_back_to_full_when_source_is_small(window, fake_worker,
                                                        doc_preset,
                                                        monkeypatch):
    from app.ui import preview_controller as pc

    window.src = Image.new("RGB", (2000, 2000))
    monkeypatch.setattr(window, "current_params", lambda: doc_preset)
    window.viewport_mode = "live"
    window._full_preview = False
    window._preview_is_proxy = True
    window._preview_worker = None
    window._refine_worker = None

    pc.start_refine(window)

    w = window._refine_worker
    assert w is not None and w.full is True
    assert w.target is None  # full/source render, never the proxy


def test_stale_refine_result_is_dropped(window):
    from app.ui import preview_controller as pc

    proxy = Image.new("RGB", (8, 8), (9, 9, 9))
    window.result = proxy
    window._preview_token = 5
    window._preview_is_proxy = True
    window._refine_worker = None

    pc.on_refine_done(window, None, Image.new("RGB", (16, 16)), 4)

    assert window.result is proxy
    assert window._preview_is_proxy is True


def test_interaction_invalidates_a_running_refine(window):
    from app.ui import preview_controller as pc

    proxy = Image.new("RGB", (8, 8), (9, 9, 9))
    window.result = proxy
    window._preview_token = 5
    window._preview_is_proxy = True
    window._refine_worker = None
    window._refine_gen = 2
    window._refine_gen_started = 2

    pc.stop_refine(window)  # a new interaction bumps the generation
    pc.on_refine_done(window, None, Image.new("RGB", (16, 16)), 5)

    assert window.result is proxy
    assert window._preview_is_proxy is True


def test_refine_success_swaps_to_document(window, monkeypatch):
    from app.ui import preview_controller as pc

    shown = {}

    def _show(win, orig, res):
        shown["res"] = res

    monkeypatch.setattr(pc, "show", _show)
    doc = Image.new("RGB", (16, 16), (5, 6, 7))
    window.result = Image.new("RGB", (8, 8))
    window._preview_token = 7
    window._preview_is_proxy = True
    window._refine_worker = None
    window._refine_is_doc = True
    window._refine_t0 = 0.0

    pc.on_refine_done(window, None, doc, 7)

    assert window.result is doc
    assert shown["res"] is doc
    assert window._preview_is_proxy is False
    assert "doc" in window.lbl_status.text().lower()


def test_proxy_is_not_blocked_by_a_running_refine(window, fake_worker):
    from app.ui import preview_controller as pc

    window.src = Image.new("RGB", (64, 64))
    window._preview_worker = None
    window._preview_pending = False
    refine = _FakeWorker(window.src, {}, 1)
    window._refine_worker = refine
    _FakeWorker.running = True

    pc.start_async(window)

    assert window._preview_worker is not None
    assert window._preview_worker is not refine
    assert window._preview_pending is False


@pytest.mark.parametrize("attr", ["_export_worker", "_batch_worker",
                                  "_video_worker", "_clip_worker"])
def test_refine_skipped_while_background_jobs_run(window, fake_worker, attr):
    from app.ui import preview_controller as pc

    window.src = Image.new("RGB", (4000, 3000))
    window.viewport_mode = "live"
    window._full_preview = False
    window._preview_is_proxy = True
    window._preview_worker = None
    window._refine_worker = None
    setattr(window, attr, object())

    pc.start_refine(window)

    assert window._refine_worker is None


def test_refine_skipped_in_video_mode(window, fake_worker):
    from app.ui import preview_controller as pc

    window.src = Image.new("RGB", (4000, 3000))
    window.viewport_mode = "live"
    window._full_preview = False
    window._preview_is_proxy = True
    window._preview_worker = None
    window._refine_worker = None
    window._video_on = True

    pc.start_refine(window)

    assert window._refine_worker is None


def test_refine_error_keeps_proxy_and_no_retry(window, monkeypatch):
    from app.ui import preview_controller as pc

    logged = {}

    def _log(context, exc, meta=None):
        logged["context"] = context
        return "E9999"

    monkeypatch.setattr("app.log.report_error", _log)
    proxy = Image.new("RGB", (8, 8), (9, 9, 9))
    window.result = proxy
    window._preview_token = 3
    window._preview_is_proxy = True
    window._refine_worker = None
    window.btn_preview_retry.hide()

    pc.on_refine_error(window, "boom", 3)

    assert window.result is proxy
    assert window._preview_is_proxy is True
    assert window.btn_preview_retry.isHidden()
    assert "proxy" in window.lbl_status.text().lower()
    assert logged["context"] == "preview refine"


def test_mode_switch_stops_the_refine_timer(window):
    from app.ui import preview_controller as pc

    window.viewport_mode = "live"
    window._full_preview = False
    window._preview_is_proxy = True
    pc.schedule_refine(window)
    assert window._refine_timer.isActive()

    window.set_viewport_mode("still")

    assert not window._refine_timer.isActive()


def test_render_still_marks_proxy_and_arms_refine(window, monkeypatch):
    from app import gpu
    from app.ui import preview_controller as pc

    out = Image.new("RGB", (32, 32), (1, 2, 3))
    monkeypatch.setattr(gpu, "render_proxy_or_cpu",
                        lambda src, preset, max_side=640: (out, "cpu"))
    window.src = Image.new("RGB", (64, 64))
    window.viewport_mode = "live"
    window._full_preview = False
    window._refine_timer.stop()

    pc.render_still(window)

    assert window.result is out
    assert window._preview_is_proxy is True
    assert window._refine_timer.isActive()


def test_render_still_at_100_percent_does_not_refine(window, monkeypatch):
    from app import gpu
    from app.ui import preview_controller as pc

    out = Image.new("RGB", (32, 32), (1, 2, 3))
    monkeypatch.setattr(gpu, "render_full_or_cpu",
                        lambda src, preset: (out, "cpu"))
    window.src = Image.new("RGB", (64, 64))
    window._full_preview = True
    window._preview_timer.stop()

    pc.render_still(window)

    assert window.result is out
    assert window._preview_is_proxy is False
    assert not window._refine_timer.isActive()
