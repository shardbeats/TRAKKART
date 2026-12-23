"""Motion preview scheduler: cancel, coalesce, idle refine and lifecycle."""

from PIL import Image


class _Sig:
    def __init__(self):
        self.slots = []

    def connect(self, fn):
        self.slots.append(fn)

    def emit(self, *args):
        for fn in list(self.slots):
            fn(*args)


class _FakeVideoWorker:
    made = []

    def __init__(self, src, preset, video_size, frames, mode, pingpong,
                 token, **kwargs):
        self.src = src
        self.preset = preset
        self.video_size = int(video_size)
        self.frames = int(frames)
        self.mode = str(mode)
        self.pingpong = bool(pingpong)
        self.token = int(token)
        self.kwargs = kwargs
        self.draft_frames = int(kwargs.get("draft_frames", 0) or 0)
        self.draft_side = int(kwargs.get("draft_side", 0) or 0)
        self.cancelled = False
        self.running = True
        self.started = False
        self.finished_ok = _Sig()
        self.finished_err = _Sig()
        self.finished = _Sig()
        _FakeVideoWorker.made.append(self)

    def isRunning(self):  # noqa: N802
        return self.running

    def request_cancel(self):
        self.cancelled = True

    def requestInterruption(self):  # noqa: N802
        self.cancelled = True

    def start(self):
        self.started = True

    def deleteLater(self):  # noqa: N802
        pass


def _install_fake(monkeypatch):
    from app.ui import preview_worker as pw

    _FakeVideoWorker.made = []
    monkeypatch.setattr(pw, "VideoWorker", _FakeVideoWorker)
    return _FakeVideoWorker


def test_new_edit_cancels_inflight_and_coalesces_latest(window, monkeypatch):
    fake = _install_fake(monkeypatch)
    from app.ui import video_controller as vc

    window.src = Image.new("RGB", (64, 64), (1, 2, 3))
    window._video_on = True
    window.cmb_video_frames.setCurrentText("8")
    window.cmb_video_proxy.setCurrentText("Draft 360p")
    vc.start_async(window)
    first = window._video_worker
    assert first is not None and first.token == window._video_token
    vc.start_async(window)  # new edit while worker is in flight
    assert first.cancelled is True
    assert window._video_pending is True
    assert window._video_token > first.token
    first.running = False
    first.finished.emit()  # old worker ends -> latest pending request starts
    assert window._video_pending is False
    assert len(fake.made) == 2
    assert fake.made[-1].token == window._video_token


def test_toggle_motion_off_cancels_and_stale_result_never_paints(window, monkeypatch):
    _install_fake(monkeypatch)
    from app.ui import video_controller as vc

    window.src = Image.new("RGB", (64, 64), (1, 2, 3))
    window._video_frames = [Image.new("RGB", (8, 8), (1, 1, 1))]
    window._video_on = True
    window.chk_video.setChecked(True)
    window.cmb_video_frames.setCurrentText("8")
    vc.start_async(window)
    worker = window._video_worker
    old_token = worker.token
    old_frames = list(window._video_frames)
    monkeypatch.setattr(window, "refresh", lambda: None)
    window.chk_video.setChecked(False)
    vc.toggle(window)
    assert window._video_on is False
    assert worker.cancelled is True
    assert window._video_token > old_token
    vc.on_done(window, ["STALE"], old_token)
    assert window._video_frames == old_frames


def test_draft_refines_only_on_idle_timer(window, monkeypatch):
    fake = _install_fake(monkeypatch)
    from app.ui import video_controller as vc

    window.src = Image.new("RGB", (64, 64), (1, 2, 3))
    window._video_on = True
    window._video_is_draft = False
    window.cmb_video_frames.setCurrentText("8")
    window.cmb_video_proxy.setCurrentText("HD 1080p")
    vc.start_async(window)
    assert len(fake.made) == 1
    draft = fake.made[0]
    assert draft.draft_frames == 4 and draft.draft_side == 320
    draft.running = False
    vc.on_done(window, [Image.new("RGB", (8, 8))], window._video_token)
    assert window._video_is_draft is True
    assert window._video_refine_timer.isActive()
    assert len(fake.made) == 1  # no immediate full refine
    vc.on_refine_timeout(window)
    assert len(fake.made) == 2
    assert fake.made[1].draft_frames == 0


def test_cancel_iterator_stops_between_frames():
    from app.anim.frames import iter_plain_frames
    from app.presets import Preset

    calls = {"n": 0}

    def cancel():
        calls["n"] += 1
        return calls["n"] > 2

    got = list(iter_plain_frames(
        Image.new("RGB", (32, 32)), Preset(name="t", method="bayer4"),
        6, mode="both", max_side=32, cancel=cancel))
    assert 1 <= len(got) < 6
    assert calls["n"] >= 2


def test_video_worker_cancel_does_not_emit(monkeypatch):
    from app import gif as gif_mod
    from app.presets import Preset
    from app.ui.preview_worker import VideoWorker

    monkeypatch.setattr(gif_mod, "gif_frames",
                        lambda *a, **k: [Image.new("RGB", (8, 8))])
    w = VideoWorker(Image.new("RGB", (8, 8)), Preset(name="t", method="bayer4"),
                    64, 2, "mix", False, 7)
    got = []
    w.finished_ok.connect(lambda frames, token: got.append((frames, token)))
    w.request_cancel()
    w.work()
    assert got == []


def test_source_change_cancels_motion(window, monkeypatch):
    from app.ui import image_flow as imf, video_controller as vc

    calls = []
    monkeypatch.setattr(vc, "cancel", lambda w: calls.append(w))
    imf.load_pil(window, Image.new("RGB", (16, 16)))
    assert calls


def test_project_reset_cancels_motion(window, monkeypatch):
    from app.ui import project_flow as pf, video_controller as vc

    calls = []
    monkeypatch.setattr(vc, "cancel", lambda w: calls.append(w))
    monkeypatch.setattr(window, "_apply_preset", lambda name: None)
    pf._reset_common(window)
    assert calls
