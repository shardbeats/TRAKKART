"""Video controller + workers: playback state without real threads."""

from PIL import Image


def _img(size=32):
    im = Image.new("RGB", (size, size))
    px = im.load()
    for y in range(size):
        for x in range(size):
            px[x, y] = ((x * 7) % 256, (y * 11) % 256, 140)
    return im


def _frames(n=3, size=32):
    return [_img(size) for _ in range(n)]


def test_video_spec_and_proxy(window):
    from app.ui import video_controller as vc

    assert vc.proxy_size(window) == 360  # Draft 360p default
    assert vc.preview_size(window) == 360
    s = vc.spec(window)
    assert set(s) == {"size", "mode", "frames", "fps", "pingpong",
                      "envelopes", "mod"}
    assert s["mod"] == "off"
    window.cmb_video_proxy.setCurrentText("Full (doc)")
    assert vc.proxy_size(window) == 0
    # Full doc falls back to the gif anim size (canvas long side).
    assert vc.preview_size(window) == window._gif_anim_size()


def test_video_toggle_playpause_scrub(window):
    from app.ui import video_controller as vc

    window.src = _img()
    window.chk_video.setChecked(True)
    vc.toggle(window)
    assert window._video_on is True
    assert not window._video_bar_widget.isHidden()
    vc.playpause(window)
    assert window._video_playing is False
    assert "Play" in window.btn_video_play.text()
    vc.playpause(window)
    assert window._video_playing is True
    window._video_frames = _frames()
    window._video_idx = 0
    vc.show_frame(window)
    assert window.lbl_video_pos.text() == "1/3"
    vc.scrub(window, 2)
    assert window._video_idx == 2
    assert window.lbl_video_pos.text() == "3/3"
    vc.next_frame(window)  # wraps to 0
    assert window._video_idx == 0
    vc.scrub(window, 99)  # clamps, no crash
    assert window._video_idx == 2
    window.chk_video.setChecked(False)
    vc.toggle(window)
    assert window._video_on is False


def test_video_top_pause_mirrors_panel(window):
    from app.ui import video_controller as vc

    window.src = _img()
    window.chk_video.setChecked(True)
    vc.toggle(window)
    assert not window.btn_video_play_top.isHidden()
    assert window.btn_video_play_top.isEnabled()
    assert window.btn_video_play_top.text() == "Pause"
    window.btn_video_play_top.click()
    assert window._video_playing is False
    assert window.btn_video_play_top.text() == "Play"
    assert window.btn_video_play.text() == "Play"
    window.btn_video_play_top.click()
    assert window._video_playing is True
    assert window.btn_video_play_top.text() == "Pause"
    assert window.btn_video_play.text() == "Pause"


def test_video_top_pause_no_crash_without_button(window):
    from app.ui import video_controller as vc

    delattr(window, "btn_video_play_top")
    vc.playpause(window)  # ventana minima: no rompe


def test_video_fps_changed_only_retimes(window):
    from app.ui import video_controller as vc

    window.cmb_video_fps.setCurrentText("30")
    vc.fps_changed(window)
    assert window._video_timer.interval() == 1000 // 30


def test_video_on_done_and_error(window):
    from app.ui import video_controller as vc

    window._video_token = 4
    vc.on_done(window, _frames(), 999)  # stale token: ignored
    assert window._video_frames == []
    vc.on_done(window, _frames(), 4)
    assert len(window._video_frames) == 3
    assert window.result is not None
    assert window.sld_video.maximum() == 2
    assert "MOTION" in window.lbl_res_title.text()
    vc.on_error(window, "boom", 999)  # stale: silent
    assert "boom" not in window.lbl_status.text()
    vc.on_error(window, "boom", 4)
    assert "boom" in window.lbl_status.text()


def test_video_done_and_error_retire_worker(window):
    # Regression: on_done/on_error never retired the finished
    # VideoWorker (finished QThreads piled up instead of deleteLater).
    from app.ui import video_controller as vc

    retired = {"n": 0}

    class _DoneWorker:
        def isRunning(self):
            return False

        def deleteLater(self):
            retired["n"] += 1

    window._video_token = 7
    window._video_worker = _DoneWorker()
    vc.on_done(window, _frames(), 7)
    assert window._video_worker is None
    assert retired["n"] == 1
    window._video_worker = _DoneWorker()
    vc.on_error(window, "boom", 7)
    assert window._video_worker is None
    assert retired["n"] == 2
    window._video_worker = _DoneWorker()
    vc.on_done(window, [], 999)  # stale token: worker untouched
    assert window._video_worker is not None
    assert retired["n"] == 2


def test_video_start_async_and_pending(window, monkeypatch):
    from app.ui import preview_controller as pc
    from app.ui import preview_worker as pw
    from app.ui import video_controller as vc

    window.src = _img(48)
    window._video_on = True

    calls = {}

    class FakeSig:
        def __init__(self):
            self.slot = None

        def connect(self, slot):
            self.slot = slot

    class FakeWorker:
        finished_ok = FakeSig()
        finished_err = FakeSig()

        def __init__(self, *a, **k):
            calls["created"] = True
            self.finished_ok = FakeSig()
            self.finished_err = FakeSig()

        def isRunning(self):
            return calls.get("busy", False)

        def start(self):
            calls["started"] = True

    monkeypatch.setattr(pw, "VideoWorker", FakeWorker)
    calls["busy"] = True
    window._video_worker = FakeWorker()
    vc.start_async(window)  # worker busy -> returns, constructs nothing new
    assert calls == {"busy": True, "created": True}
    assert window.result is None  # nothing rendered yet
    calls.clear()
    window._video_worker = None
    vc.start_async(window)  # free -> constructs, connects, starts
    assert calls.get("created") is True and calls.get("started") is True

    # Still preview: async path with a busy worker marks pending.
    window._preview_worker = FakeWorker()
    calls["busy"] = True
    pc.start_async(window)
    assert window._preview_pending is True
    # ...and error with pending retries (fake still busy -> pending again, no loop).
    pc.on_error(window, "x", window._preview_token)
    assert window._preview_pending is True


def test_video_worker_work_direct():
    from app.presets import Preset
    from app.ui.preview_worker import VideoWorker

    got = []
    w = VideoWorker(_img(48), Preset(name="t", method="bayer4"), 64, 2, "mix", False, 7)
    w.finished_ok.connect(lambda frames, token: got.append((frames, token)))
    w.work()
    assert len(got) == 1
    frames, token = got[0]
    assert token == 7 and len(frames) == 2
    assert all(f.size[0] <= 64 and f.size[1] <= 64 for f in frames)


def test_preview_worker_work_and_params():
    from app.presets import Preset
    from app.ui.preview_worker import PreviewWorker, preview_params

    small, pixel = preview_params(_img(600), {"pixel_size": 4}, max_side=640)
    assert max(small.size) <= 640 and pixel >= 1
    got = []
    preset = Preset(name="t", method="bayer4", palette="SLIME", pixel_size=1)
    w = PreviewWorker(_img(48), preset.to_render_kwargs(), 3)
    w.finished_ok.connect(lambda qimg, pil, token: got.append((pil, token)))
    w.finished_err.connect(lambda msg, token: got.append(("err", msg)))
    w.work()
    assert len(got) == 1 and got[0][1] == 3
    assert got[0][0].size == (48, 48)


def test_preview_controller_branches(window):
    from app.ui import preview_controller as pc

    window.src = _img(32)
    pc.render_still(window)  # small -> sync path
    assert window.result is not None
    # Compare mode shows ORIGINAL.
    window._comparing = True
    pc.show(window, window.src, window.result)
    assert "ORIGINAL" in window.lbl_res_title.text()
    window._comparing = False
    pc.show(window, window.src, window.result)
    assert "DITHER" in window.lbl_res_title.text()
    # Done with stale token / pending / error paths.
    pc.on_done(window, None, None, window._preview_token + 1)
    from app.ui.qt_image import pil_to_qimage

    pc.on_done(window, pil_to_qimage(window.result), window.result.copy(),
               window._preview_token)
    assert window.lbl_status.text() == "Preview ready"
    window._preview_pending = True
    pc.on_error(window, "e", window._preview_token)  # pending -> retries, no crash
    pc.on_error(window, "e2", window._preview_token + 5)  # stale token: silent


def test_duration_label_follows_frames_and_fps(window):
    from app.ui import video_controller as vc

    assert vc.duration_seconds(window) >= 0.0
    window.cmb_video_frames.setCurrentText("8")
    window.cmb_video_fps.setCurrentText("24")
    # Sacred Length: fps change keeps seconds (8f@8fps = 1.0s),
    # Frames re-solves to 24f @24fps.
    assert window.cmb_video_frames.currentText() == "24"
    assert window.spn_duration.value() == 1.0
    window.cmb_video_fps.setCurrentText("12")
    assert window.cmb_video_frames.currentText() == "12"
    assert window.spn_duration.value() == 1.0


def test_length_spin_solves_hold_in_dissolve(window):
    from app.ui import video_controller as vc

    window.cmb_video_mode.setCurrentText("dissolve")
    window.cmb_video_frames.setCurrentText("6")
    window.cmb_video_fps.setCurrentText("24")
    window.spn_duration.setValue(4.0)
    vc.apply_length(window)
    # 6 trans + solved holds hit ~4.0s @24fps (slider ticks are 0.1s);
    # slider moved, Length kept.
    assert window.sld_dissolve_hold.value() == 19
    assert window.spn_duration.value() == 4.1  # solved plan lands on 4.1s
    assert "target" in window.lbl_status.text()


def test_length_spin_sets_frames_in_mix(window):
    from app.ui import video_controller as vc

    window.cmb_video_mode.setCurrentText("mix")
    window.cmb_video_fps.setCurrentText("30")
    window.spn_duration.setValue(5.0)
    vc.apply_length(window)
    assert window.cmb_video_frames.currentText() == "150"
    assert window.spn_duration.value() == 5.0


def test_hold_drag_updates_length_readout(window):
    window.cmb_video_mode.setCurrentText("dissolve")
    window.cmb_video_frames.setCurrentText("6")
    window.cmb_video_fps.setCurrentText("24")
    window.sld_dissolve_hold.setValue(10)  # 1.0s per form x2 forms + 6 trans
    window._sync_duration_ui()
    assert window.spn_duration.value() == 2.2  # 54f @24fps


def test_fps_change_keeps_seconds(window):
    window.cmb_video_mode.setCurrentText("mix")
    window.cmb_video_frames.setCurrentText("48")  # 48f @8fps = 6.0s
    window.cmb_video_fps.setCurrentText("24")  # re-solves to 144f, same 6.0s
    assert window.cmb_video_frames.currentText() == "144"
    assert window.spn_duration.value() == 6.0
    window.cmb_video_fps.setCurrentText("60")  # 360f: under GIF_LIST_MAX now
    assert window.cmb_video_frames.currentText() == "360"
    assert window.spn_duration.value() == 6.0
    assert "capped" not in window.lbl_status.text()


def test_length_cap_is_honest_and_keeps_fps(window):
    from app.ui.video_controller import planned_total
    window.cmb_video_mode.setCurrentText("mix")
    window.cmb_video_fps.setCurrentText("60")
    window.spn_duration.setValue(60.0)  # 60s @60fps = 3600f > 900
    assert window.cmb_video_frames.currentText() == "900"
    msg = window.lbl_status.text()
    assert "capped at 900f" in msg
    assert "FPS" not in msg  # nunca sugiere bajar FPS
    window.cmb_video_frames.setCurrentText("900")  # el tope legal no es "capped"
    assert planned_total(window)["capped"] is False


def test_anim_combo_inserts_sorted_without_dupes(window):
    from app.ui.params_binding import set_anim_combo

    items = [window.cmb_video_fps.itemText(i) for i in range(window.cmb_video_fps.count())]
    assert items[0] == "8"  # preset default is a first-class entry, not a stray
    set_anim_combo(window.cmb_video_fps, 25)
    items = [window.cmb_video_fps.itemText(i) for i in range(window.cmb_video_fps.count())]
    assert items == sorted(items, key=int) and items.count("25") == 1
    set_anim_combo(window.cmb_video_fps, 25)
    items = [window.cmb_video_fps.itemText(i) for i in range(window.cmb_video_fps.count())]
    assert items.count("25") == 1


def test_spotify_button_leaves_canvas_ready(window):
    from app.ui.params_controller import doc_dims
    from app.ui.video_controller import planned_total
    before = (window.current_params().method, window.current_params().palette)
    window.btn_spotify_canvas.click()
    assert doc_dims(window) == (576, 1024)
    assert window.cmb_ratio.currentText() == "9:16"
    assert float(window.spn_duration.value()) == 5.0
    assert 3.0 <= float(planned_total(window)["actual_s"]) <= 8.0
    after = (window.current_params().method, window.current_params().palette)
    assert after == before  # receta intacta


def test_social_button_leaves_recipe_and_length(window):
    from app.ui.params_controller import doc_dims
    before_recipe = (window.current_params().method, window.current_params().palette)
    before_dur = float(window.spn_duration.value())
    window.btn_social_canvas.click()
    assert doc_dims(window) == (1080, 1080)
    assert window.cmb_ratio.currentText() == "1:1"
    assert (window.current_params().method, window.current_params().palette) == before_recipe
    assert float(window.spn_duration.value()) == before_dur


def test_bandcamp_button_leaves_recipe_and_length(window):
    from app.ui.params_controller import doc_dims
    before_recipe = (window.current_params().method, window.current_params().palette)
    before_dur = float(window.spn_duration.value())
    window.btn_bandcamp_canvas.click()
    assert doc_dims(window) == (1400, 1400)
    assert window.cmb_ratio.currentText() == "1:1"
    assert (window.current_params().method, window.current_params().palette) == before_recipe
    assert float(window.spn_duration.value()) == before_dur


def test_preset_apply_syncs_duration(window):
    window._apply_preset("SLIME_FS")
    frames = window._anim_combo_int(window.cmb_video_frames, 6, 2, 64)
    fps = window._anim_combo_int(window.cmb_video_fps, 8, 2, 60)
    assert window.spn_duration.value() == round(frames / max(1, fps), 1)


def test_duration_readout_stays_hidden(window):
    # Removed 2026-12-01: estimates next to Length confused more than helped.
    window._sync_duration_ui()
    assert window.lbl_duration.isHidden()


def test_report_error_display_format(window):
    window._report_error("Video error",
                         "[E0042] The truth value of an array is ambiguous")
    assert "E0042" in window.lbl_status.text()
    assert "internal bug" in window.lbl_status.text()
    window._report_error("Video error", "plain boom")
    assert "plain boom" in window.lbl_status.text()


def test_report_error_double_channel(window):
    window._report_error("Video error", "[E0042] The truth value of an array is ambiguous")
    text = window.lbl_status.text()
    assert "ERROR" in text and "✖" in text and "E0042" in text
    window._report_error("Video error", "plain boom")
    assert "ERROR" in window.lbl_status.text() and "plain boom" in window.lbl_status.text()


def test_copy_last_error_report(window, monkeypatch):
    from PySide6.QtWidgets import QApplication

    from app import log as _log

    monkeypatch.setattr(_log, "LAST_REPORT", None)
    window.copy_last_error()
    assert "No errors" in window.lbl_status.text()
    try:
        raise RuntimeError("copy-me")
    except RuntimeError as e:
        rid = _log.report_error("video preview", e, {"mode": "mix"})
    window.copy_last_error()
    assert rid in (QApplication.clipboard().text() or "")
    assert "Copied" in window.lbl_status.text()


def test_frames_row_only_visible_for_particle_modes(window):
    # Length + FPS stay on screen (FPS is user-editable). Frames is an
    # independent input (the transition budget) only in dissolve/morph,
    # so it only shows there.
    window._sync_anim_ui()  # baseline (default mode mix: hidden)
    window.cmb_video_mode.setCurrentText("mix")
    assert window.cmb_video_frames.isHidden()
    assert window.lbl_video_frames.isHidden()
    assert not window.cmb_video_fps.isHidden()
    assert not window.lbl_video_fps.isHidden()
    window.cmb_video_mode.setCurrentText("dissolve")
    assert not window.cmb_video_frames.isHidden()
    assert not window.cmb_video_fps.isHidden()
    window.cmb_video_mode.setCurrentText("morph")
    assert not window.cmb_video_frames.isHidden()
    assert not window.cmb_video_fps.isHidden()
    window.cmb_video_mode.setCurrentText("both")
    assert window.cmb_video_frames.isHidden()
    assert not window.cmb_video_fps.isHidden()
    assert not window.lbl_video_fps.isHidden()


def test_proxy_combo_lists_draft_first(window):
    items = [window.cmb_video_proxy.itemText(i) for i in range(window.cmb_video_proxy.count())]
    assert items[0] == "Draft 360p"
    assert window.cmb_video_proxy.currentText() == "Draft 360p"


def test_preview_size_draft_360(window):
    from app.ui.video_controller import preview_size
    assert preview_size(window) == 360


def test_draft_paints_first_then_refine(window, monkeypatch):
    # worker draft: 6f a 360; refine: cuenta spec completa al proxy vigente.
    # Sin QThreads: start_async con worker falso + work() real en hilo principal.
    from app.ui import preview_worker as pw
    from app.ui import video_controller as vc
    from app.ui.preview_worker import VideoWorker as RealWorker

    window._video_on = True
    window._video_is_draft = False
    window.cmb_video_proxy.setCurrentText("HD 1080p")
    window.cmb_video_frames.setCurrentText("8")
    s = vc.spec(window)
    assert s["frames"] > 4 and s["size"] > 320

    created = []

    class FakeSig:
        def __init__(self):
            self.slot = None

        def connect(self, slot):
            self.slot = slot

    class FakeWorker:
        def __init__(self, *a, **k):
            created.append((a, k))
            self.draft_frames = int(k.get("draft_frames", 0))
            self.finished_ok = FakeSig()
            self.finished_err = FakeSig()

        def isRunning(self):
            return False

        def start(self):
            pass

    monkeypatch.setattr(pw, "VideoWorker", FakeWorker)
    vc.start_async(window)  # etapa 1: draft (spec completa, worker rinde 4f @320)
    assert len(created) == 1
    (args, kw) = created[0]
    assert int(kw.get("draft_frames", 0)) == 4 and int(kw.get("draft_side", 0)) == 320
    assert int(args[2]) == s["size"] and int(args[3]) == s["frames"]

    # Draft real chico (4f a 64px) pintado en el hilo principal.
    got = {}
    draft = RealWorker(window.src.copy(), window.current_params(), s["size"],
                       s["frames"], s["mode"], s["pingpong"], window._video_token,
                       fps=int(s.get("fps", 8)), draft_frames=4, draft_side=64)
    draft.finished_ok.connect(lambda frames, token: got.update(frames=frames, token=token))
    draft.work()
    assert len(got["frames"]) == 4
    assert all(f.size[0] <= 64 and f.size[1] <= 64 for f in got["frames"])
    vc.on_done(window, got["frames"], got["token"])
    assert window._video_is_draft is True  # tras pintar el draft
    assert "draft" in window.lbl_res_title.text()
    # El refine espera al timer de reposo (no se lanza en el acto).
    assert len(created) == 1
    assert window._video_refine_timer.isActive()
    vc.on_refine_timeout(window)
    assert len(created) == 2
    (r_args, r_kw) = created[1]
    assert int(r_kw.get("draft_frames", 0)) == 0
    assert int(r_args[2]) == s["size"] and int(r_args[3]) == s["frames"]
    assert window._video_token == got["token"] + 1

    # Refine real chico (cuenta spec completa) en el hilo principal.
    done = {}
    refine = RealWorker(window.src.copy(), window.current_params(), 64,
                        s["frames"], s["mode"], s["pingpong"], window._video_token,
                        fps=int(s.get("fps", 8)))
    refine.finished_ok.connect(lambda frames, token: done.update(frames=frames, token=token))
    refine.work()
    assert len(done["frames"]) == s["frames"]
    vc.on_done(window, done["frames"], done["token"])
    assert window._video_is_draft is False  # tras el refine
    assert "draft" not in window.lbl_res_title.text()


def test_draft_badge_clears_or_errors_honest(window):
    # si el refine falla, el badge no queda eterno: hay status de error
    from app.ui import video_controller as vc

    window._video_frames = _frames()
    window._video_idx = 0
    window._video_is_draft = True
    vc.show_frame(window)
    assert "draft" in window.lbl_res_title.text()
    vc.on_error(window, "boom", window._video_token)
    assert "draft" not in window.lbl_res_title.text() or "error" in window.lbl_status.text().lower()


def test_long_refine_stays_cancellable(window):
    # con un refine stale en vuelo, un token nuevo lo descarta sin tocar frames
    from app.ui import video_controller as _vc
    window._video_frames = ["OLD"]
    window._video_token = 7
    _vc.on_done(window, ["STALE"], token=6)
    assert window._video_frames == ["OLD"]
