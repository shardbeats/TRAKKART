from PIL import Image


"""UX pins (ux, polish). (merged dic-2026, 0 tests removed)."""


# ---- from tests/test_ux.py: v1.5 Iteration UX: viewport modes, heavy fast-path, tutorial, static stylesheet. ----


def test_viewport_intervals():
    from app.viewport import MODES, mode_label, normalize_mode, resolve_interval

    assert set(MODES) == {"full", "live", "still"}
    assert normalize_mode("FULL") == "full"
    assert normalize_mode("nope") == "live"
    assert resolve_interval("full") == 0
    assert resolve_interval("still") is None
    assert resolve_interval("live", fast=True) == 120
    assert resolve_interval("live", fast=False) == 350
    assert mode_label("still") == "Still"


def test_heavy_preset_detection():
    from types import SimpleNamespace

    from app.viewport import is_heavy_preset

    assert is_heavy_preset(SimpleNamespace(pre_blur=0.0, pre_denoise=0, pre_smooth=0.0)) is False
    assert is_heavy_preset(SimpleNamespace(pre_blur=2.0, pre_denoise=0, pre_smooth=0.0)) is True
    assert is_heavy_preset(SimpleNamespace(pre_blur=0.0, pre_denoise=3, pre_smooth=0.0)) is True
    assert is_heavy_preset(SimpleNamespace(pre_blur=0.0, pre_denoise=0, pre_smooth=1.0)) is True
    assert is_heavy_preset(SimpleNamespace(pre_blur=0.0, pre_denoise=0, pre_smooth=0.0, method="bayer8")) is False
    assert is_heavy_preset(SimpleNamespace(pre_blur=0.0, pre_denoise=0, pre_smooth=0.0, method="floyd")) is True
    assert is_heavy_preset(SimpleNamespace(pre_blur=0.0, pre_denoise=0, pre_smooth=0.0, method="FLOYD")) is True
    assert is_heavy_preset(SimpleNamespace(pre_blur=0.0, pre_denoise=0, pre_smooth=0.0, method="hilbert")) is True
    assert is_heavy_preset(None) is False


def test_empty_state_placeholder(window):
    assert "NO IMAGE" in window.lbl_res.text()
    assert window.lbl_res.wordWrap() is True


def test_still_preview_uses_proxy_except_full(window):
    from PIL import Image

    from app.ui import preview_controller as pc

    window._apply_preset("VAPOR_BAYER8")  # ordered: sync path even when large
    window.src = Image.new("RGB", (1200, 900), (200, 50, 90))
    window.viewport_mode = "live"
    window._full_preview = False
    pc.render_still(window)  # ordered default: adaptive proxy
    assert window.result is not None
    assert max(window.result.size) <= max(pc.preview_max_side(window), 1200)
    assert "px" in window.lbl_status.text()
    window.viewport_mode = "full"
    pc.render_still(window)  # Full: exact full-res render
    assert max(window.result.size) > 640
    assert "full-res" in window.lbl_status.text()


def test_tutorial_steps_and_samples(tmp_path):
    from app.tutorial import STEPS, ensure_samples, first_run_needed, mark_seen

    assert len(STEPS) == 5
    assert all(title and body for title, body in STEPS)
    assert first_run_needed(tmp_path) is True
    paths = ensure_samples(tmp_path)
    assert len(paths) == 3 and all(p.exists() for p in paths)
    assert first_run_needed(tmp_path) is True  # samples != seen
    mark_seen(tmp_path)
    assert first_run_needed(tmp_path) is False
    # Idempotent: second run keeps the same files.
    assert ensure_samples(tmp_path) == paths


def test_static_stylesheet_loads_with_selectors():
    from pathlib import Path

    css = (Path(__file__).resolve().parent.parent / "app" / "ui" / "theme.qss").read_text(encoding="utf-8")
    assert css
    for sel in ("QGroupBox", "QPushButton#exportBtn", "QSlider::groove:horizontal",
                "QMenuBar", "QStatusBar", "QLabel#previewFrame"):
        assert sel in css, sel


def test_window_viewport_switch(window, qt_app):
    assert window.viewport_mode == "live"
    assert window.lbl_viewport.text() == "Viewport: Live"
    window.set_viewport_mode("still")
    assert window.viewport_mode == "still"
    assert window.lbl_viewport.text() == "Viewport: Still"
    window.set_viewport_mode("full")
    assert window._act_viewport_full.isChecked()


def test_still_mode_skips_auto_refresh(window, qt_app):
    window.set_viewport_mode("still")
    window._preview_timer.stop()  # isolate: init arms it once via preset apply
    window._schedule_refresh()  # must not re-arm the timer
    assert not window._preview_timer.isActive()
    assert "Still mode" in window.lbl_status.text()


def test_no_timeline_leftovers(window):
    """v2.0 guard: session clip widgets exist, but no layer model.

    The old "no clip import" rule is void (owner nov-2026): short
    clips are session-only inputs (<=120f, 720p proxy). What stays
    forbidden is a layer/anim model in presets (anim_layers) and
    drift outside DATAMOSH.
    """
    for attr in ("anim_list", "btn_anim_add", "btn_anim_remove", "cmb_anim_prop",
                 "spn_anim_from", "spn_anim_to", "spn_anim_start", "spn_anim_end",
                 "anim_layers_data"):
        assert not hasattr(window, attr), attr
    for attr in ("btn_clip_open", "btn_clip_close", "spn_clip_start",
                 "spn_clip_end", "sld_clip", "btn_clip_play",
                 "lbl_clip_info", "lbl_clip_pos", "lbl_clip_crop",
                 "rb_motion_still", "rb_motion_clip",
                 "btn_motion_details"):
        assert hasattr(window, attr), attr
    assert window.sld_clip.value() == 0
    assert window.lbl_clip_pos.text() == "–"
    assert window.cmb_drift.count() == 10  # off + 9 Signal Drift patterns
    assert window.sld_drift.value() == 0
    assert window.sld_drift_speed.value() == 100  # 1.0x
    assert window.sld_drift_position.value() == 50  # mid-traverse
    from app.presets import Preset

    assert not hasattr(Preset(name="t"), "anim_layers")


def test_anim_compat_hint(window, qt_app):
    from app.gif import mode_desc, mode_label

    assert mode_label("mix") == "Full mix"
    assert "ordered" in mode_desc("phase").lower()
    # ED method + march mode -> hint + helper button.
    window.cmb_method.setCurrentText("floyd")
    window.cmb_video_mode.setCurrentText("phase")
    window._sync_anim_ui()
    assert "frozen" in window.lbl_compat.text().lower()
    assert not window.btn_use_ordered.isHidden()
    assert "march" in window.lbl_mode_desc.text().lower()
    # Ordered method -> no hint; wobble mode on ED -> no hint either.
    window.cmb_method.setCurrentText("bayer8")
    window._sync_anim_ui()
    assert window.lbl_compat.text() == ""
    assert window.btn_use_ordered.isHidden()
    window.cmb_method.setCurrentText("floyd")
    window.cmb_video_mode.setCurrentText("mix")
    window._sync_anim_ui()
    assert window.lbl_compat.text() == ""
    # Helper jumps to an ordered method.
    window.cmb_video_mode.setCurrentText("both")
    window._sync_anim_ui()
    window._use_ordered_method()
    assert window.cmb_method.currentText() == "bayer8"
    # Motion amount round-trips through the panel.
    window.sld_motion.setValue(200)
    assert abs(window.current_params().motion_amount - 2.0) < 1e-9
    window._apply_preset("SLIME_FS")
    assert abs(window.sld_motion.value() / 100.0 - 1.0) < 1e-9


def test_mod_mode_shows_step_slider(window, qt_app):
    modes = [window.cmb_video_mode.itemText(i)
             for i in range(window.cmb_video_mode.count())]
    assert "mod" in modes
    window.cmb_video_mode.setCurrentText("mod")
    window._sync_anim_ui()
    assert not window.sld_mod_step.isHidden()
    window.cmb_video_mode.setCurrentText("mod")
    window._sync_anim_ui()
    assert not window.sld_liquid_hold.isEnabled()
    assert "not used by mod" in window.sld_liquid_hold.toolTip().lower()
    window.cmb_video_mode.setCurrentText("mix")
    window._sync_anim_ui()
    assert window.sld_mod_step.isHidden()
    assert window.sld_liquid_hold.isEnabled()
    assert "not used by mod" not in window.sld_liquid_hold.toolTip().lower()


def test_color_blend_disabled_for_particle_modes(window, qt_app):
    for mode in ("mix", "mod"):
        window.cmb_video_mode.setCurrentText(mode)
        window._sync_anim_ui()
        assert window.sld_color_blend.isEnabled()
    for mode in ("dissolve", "morph"):
        window.cmb_video_mode.setCurrentText(mode)
        window._sync_anim_ui()
        assert not window.sld_color_blend.isEnabled()


def test_morph_live_pick_enables_video(window, tmp_path, monkeypatch):
    from PIL import Image
    from PySide6.QtWidgets import QFileDialog

    assert window.morph_src is None
    b = tmp_path / "b.png"
    Image.new("RGB", (32, 32), (10, 200, 90)).save(b)
    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *a, **k: (str(b), ""))
    window.cmb_video_mode.setCurrentText("morph")
    assert window._video_on is False
    assert window._on_morph_pick() is True
    assert window.morph_src is not None
    assert len(window.morph_list) == 1
    assert window.morph_list_widget.item(0).text() == "2: b.png"
    assert "1" in window.lbl_morph.text()
    assert window._video_on is True  # live preview turns on by itself
    assert "scrub" in window.lbl_compat.text().lower()
    window._on_morph_clear()
    assert window.morph_src is None
    assert window.morph_list == []
    assert "dissolve" in window.lbl_compat.text().lower()


def test_motion_source_xor_and_details(window):
    """One Motion source at a time; details collapsed by default."""
    from PIL import Image as Img

    from app.ui import clip_controller as cc
    from app.ui import video_controller as vc

    assert cc.motion_source(window) == "still"
    assert window._motion_details_box.isHidden()
    window.btn_motion_details.setChecked(True)
    assert not window._motion_details_box.isHidden()
    window.btn_motion_details.setChecked(False)
    assert window._motion_details_box.isHidden()

    gif = window.out_dir.parent / "m.gif"
    frames = [Img.new("RGB", (32, 24), (i * 60, 0, 0)) for i in range(4)]
    frames[0].save(str(gif), save_all=True, append_images=frames[1:],
                   duration=100, loop=0)
    assert cc.open_path(window, gif) is True
    assert cc.motion_source(window) == "clip"
    assert not window._motion_clip_box.isHidden()
    assert window._motion_still_box.isHidden()
    # Canvas speaks MOTION for footage too.
    cc.show_frame(window, 1)
    assert window.lbl_res_title.text().startswith("MOTION ·")
    assert "(clip)" in window.lbl_res_title.text()

    # Enabling procedural motion hands the canvas back to the still.
    window.chk_video.setChecked(True)
    assert cc.motion_source(window) == "still"
    assert not window._motion_still_box.isHidden()
    assert window._motion_clip_box.isHidden()
    window._video_frames = [Img.new("RGB", (32, 24), (9, 9, 9))]
    vc.show_frame(window, force=True)
    assert window.lbl_res_title.text().startswith("MOTION ·")
    assert "(clip)" not in window.lbl_res_title.text()

    cc.close_clip(window)
    assert cc.motion_source(window) == "still"


def test_clip_framing_follows_still_crop(window):
    """No per-clip framing: the clip cover-fits the still canvas.

    Moving the still focus (IMAGE → Crop) re-frames the dithered clip
    too (cache key includes focus/zoom, so no stale pixels survive).
    """
    from PIL import Image as Img

    from app.ui import clip_controller as cc

    gif = window.out_dir.parent / "wide.gif"
    frames = [Img.new("RGB", (64, 32), (i * 60, 0, 0)) for i in range(4)]
    for i, f in enumerate(frames[1:], 1):
        from PIL import ImageDraw

        d = ImageDraw.Draw(f)
        d.rectangle([i * 8, 0, i * 8 + 10, 31], fill=(0, 200, 0))
    frames[0].save(str(gif), save_all=True, append_images=frames[1:],
                   duration=100, loop=0)
    assert cc.open_path(window, gif) is True
    window.crop_fx = 0.0
    cc.note_preset_changed(window)
    left = cc.dithered_frame(window, 1).tobytes()
    window.crop_fx = 100.0
    cc.note_preset_changed(window)
    right = cc.dithered_frame(window, 1).tobytes()
    assert left != right
    # Same canvas as the still: 1:1 cover of a 64×32 source is square.
    assert cc.dithered_frame(window, 1).size[0] == cc.dithered_frame(window, 1).size[1]
    cc.close_clip(window)


def test_morph_visual_crop_dialog(window, tmp_path, monkeypatch):
    from PIL import Image
    from PySide6.QtWidgets import QDialog, QFileDialog

    from app.canvas import CUSTOM_RATIO
    from app.ui import params_controller as _par
    from app.ui.crop_editor import CropEditorDialog

    b = tmp_path / "wide.png"
    Image.new("RGB", (64, 32), (10, 200, 90)).save(b)
    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *a, **k: (str(b), ""))
    assert window._on_morph_pick() is True
    assert window.morph_list[0]["fx"] == 50.0
    # Fixed-frame dialog: controls locked, values pass through untouched.
    dlg = CropEditorDialog(
        Image.new("RGB", (64, 32)), ratio=CUSTOM_RATIO,
        canvas_w=64, canvas_h=64, fixed_frame=True, parent=None)
    assert dlg.fx == 50.0 and dlg.zoom == 1.0
    assert not dlg.cmb_ratio.isEnabled() and not dlg.cmb_mode.isEnabled()
    assert not dlg.spn_w.isEnabled() and not dlg.spn_h.isEnabled()
    dlg.deleteLater()
    # Accept path: canned user drag writes back to the entry.
    accepted = {"v": False}

    class FakeDlg:
        DialogCode = QDialog.DialogCode
        fx, fy, zoom, turns = 10.0, 80.0, 2.0, 0

        def __init__(self, *a, **k):
            pass

        def exec(self):
            accepted["v"] = True
            return QDialog.DialogCode.Accepted

        def deleteLater(self):
            pass

    monkeypatch.setattr("app.ui.crop_editor.CropEditorDialog", FakeDlg)
    window.morph_list_widget.setCurrentRow(0)
    assert window._on_morph_crop() is True
    assert accepted["v"] is True
    chain = _par.morph_chain_data(window)
    assert (chain[0]["fx"], chain[0]["fy"], chain[0]["zoom"]) == (10.0, 80.0, 2.0)
    assert "wide.png" in window.lbl_morph_crop.text()


def test_morph_playlist_chain_reorders_and_caps(window, tmp_path, monkeypatch):
    from PIL import Image
    from PySide6.QtWidgets import QFileDialog

    from app.disintegrate import MAX_MORPH_IMAGES

    paths = []
    for i, color in enumerate([(10, 200, 90), (200, 40, 90), (90, 90, 200)]):
        p = tmp_path / f"c{i}.png"
        Image.new("RGB", (16, 16), color).save(p)
        paths.append(str(p))
    picks = iter(paths)
    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *a, **k: (next(picks), ""))
    assert window._on_morph_pick() is True
    assert window._on_morph_pick() is True
    assert window._on_morph_pick() is True
    assert [e["name"] for e in window.morph_list] == ["c0.png", "c1.png", "c2.png"]
    window.morph_list_widget.setCurrentRow(0)
    window._on_morph_down()
    assert [e["name"] for e in window.morph_list] == ["c1.png", "c0.png", "c2.png"]
    window._on_morph_up()
    assert [e["name"] for e in window.morph_list] == ["c0.png", "c1.png", "c2.png"]
    window.morph_list_widget.setCurrentRow(1)
    window._on_morph_remove()
    assert [e["name"] for e in window.morph_list] == ["c0.png", "c2.png"]
    # Fill to the cap: further picks are refused.
    from PIL import Image as _Img

    full = [f"f{i}.png" for i in range(MAX_MORPH_IMAGES)]
    for i, name in enumerate(full):
        _Img.new("RGB", (8, 8), (i * 10, 20, 30)).save(tmp_path / name)
    picks = iter([str(tmp_path / n) for n in full])
    window._on_morph_clear()
    added = sum(1 for _ in full if window._on_morph_pick() is True)
    assert added == MAX_MORPH_IMAGES - 1
    assert window._on_morph_pick() is False


def test_morph_budget_grows_with_chain(window, tmp_path, monkeypatch):
    from PIL import Image
    from PySide6.QtWidgets import QFileDialog

    from app.ui import params_controller as _par

    paths = []
    for i in range(3):
        p = tmp_path / f"g{i}.png"
        Image.new("RGB", (16, 16), (i * 40, 100, 90)).save(p)
        paths.append(str(p))
    picks = iter(paths)
    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *a, **k: (next(picks), ""))
    window.cmb_video_fps.setCurrentText("12")
    window.cmb_video_frames.setCurrentText("6")
    window.cmb_video_mode.setCurrentText("morph")
    assert window._on_morph_pick() is True  # 1 seg + loop leg -> max(6, 20) = 20
    assert window._anim_combo_int(window.cmb_video_frames, 6, 2, 64) == 20
    assert window._on_morph_pick() is True  # 2 segs + loop leg -> max(20, 30) = 30
    assert window._anim_combo_int(window.cmb_video_frames, 6, 2, 64) == 30
    assert _par.ensure_morph_budget(window) is False  # already enough
    window.cmb_video_mode.setCurrentText("mix")
    window.cmb_video_mode.setCurrentText("morph")  # switch back re-checks
    assert window._anim_combo_int(window.cmb_video_frames, 6, 2, 64) == 30
    # Short budget warns with per-form time.
    window.cmb_video_frames.setCurrentText("8")
    window._sync_anim_ui()
    assert "per form" in window.lbl_compat.text()


def test_morph_short_hint_warns_per_leg(window):
    from PIL import Image

    from app.ui import params_controller as _par

    window.morph_list = [
        {"img": Image.new("RGB", (16, 16), (10, 200, 90)), "name": "b.png",
         "fx": 50.0, "fy": 50.0, "zoom": 1.0},
        {"img": Image.new("RGB", (16, 16), (200, 40, 90)), "name": "c.png",
         "fx": 50.0, "fy": 50.0, "zoom": 1.0},
    ]
    window.cmb_video_mode.setCurrentText("morph")
    window.cmb_video_frames.setCurrentText("4")
    _par._sync_morph_list_ui(window)
    # 2 segs + loop leg = 3 legs on 6 transition frames -> [2, 2, 2].
    assert "hard cut" in window.lbl_morph_short.text()
    assert "Frames" in window.lbl_morph_short.text()
    window.cmb_video_frames.setCurrentText("64")
    window._sync_duration_ui()
    assert window.lbl_morph_short.text() == ""
    # Chain cleared -> hint cleared too.
    window.morph_list = []
    _par._sync_morph_list_ui(window)
    assert window.lbl_morph_short.text() == ""


def test_tutorial_dialog_walks_all_steps(qt_app):
    from app.tutorial import STEPS
    from app.ui.tutorial_dialog import TutorialDialog

    dlg = TutorialDialog(parent=None)
    assert dlg.lbl_pos.text() == f"1/{len(STEPS)}"
    assert dlg.btn_back.isEnabled() is False
    for _ in range(len(STEPS) - 1):
        dlg.btn_next.click()
    assert dlg.lbl_pos.text() == f"{len(STEPS)}/{len(STEPS)}"
    assert dlg.btn_next.text() == "Done"
    dlg.btn_back.click()
    assert dlg.lbl_pos.text() == f"{len(STEPS) - 1}/{len(STEPS)}"
    dlg.btn_skip.click()
    assert dlg.result() == TutorialDialog.DialogCode.Rejected
    dlg2 = TutorialDialog(parent=None)
    for _ in range(len(STEPS)):
        dlg2.btn_next.click()
    assert dlg2.result() == TutorialDialog.DialogCode.Accepted
    dlg.close()
    dlg2.close()


# ---- from tests/test_polish.py: Polish (R12 safe areas + R13 wipe compare). ----


def _flat(w, h, color):
    return Image.new("RGB", (w, h), color)


def test_safe_geometry():
    from app.ui.safeareas import TOP_FRAC, band_rows, is_916

    assert is_916(1080, 1920) is True
    assert is_916(1080, 1081) is False
    assert is_916(0, 0) is False
    assert band_rows(1920) == (250, 250)
    assert abs(TOP_FRAC - 250 / 1920) < 1e-9


def test_paint_guides_bands_only_916(qt_app):
    from PySide6.QtGui import QImage, QPixmap

    from app.ui.safeareas import paint_guides

    def white(w, h):
        img = QImage(w, h, QImage.Format_RGB888)
        img.fill(0xFFFFFF)
        return QPixmap.fromImage(img.copy())

    guided = paint_guides(white(90, 160))
    back = guided.toImage()
    assert back.pixelColor(45, 2).red() < 200  # inside top chrome
    assert back.pixelColor(45, 80).red() == 255  # middle untouched
    assert back.pixelColor(45, 157).red() < 200  # inside bottom chrome
    plain = paint_guides(white(100, 100))
    assert plain.toImage().pixelColor(50, 2).red() == 255


def test_result_guides_toggle(window, qt_app):
    from app.ui import compare_controller as cc

    window.src = _flat(90, 160, (200, 100, 50))
    window.result = _flat(90, 160, (200, 100, 50))
    window._show_safe = True
    cc.paint_result(window)
    assert "DITHER" in window.lbl_res_title.text()
    px = window.lbl_res.pixmap().toImage()
    assert px.pixelColor(45, 2).red() < 200
    window._show_safe = False
    cc.paint_result(window)
    assert window.lbl_res.pixmap().toImage().pixelColor(45, 2).red() == 200
    assert window.act_safe.isCheckable() is True
    window.act_safe.setChecked(False)
    window.toggle_safe_areas()
    assert window._show_safe is False
    assert "DITHER" in window.lbl_res_title.text()


def test_wipe_divider_and_extremes(window, qt_app):
    from app.ui import compare_controller as cc

    window.src = _flat(64, 64, (255, 0, 0))
    window.result = _flat(64, 64, (0, 0, 255))
    window.sld_wipe.setValue(0)
    cc.paint_wipe(window)
    assert "DITHER" in window.lbl_res_title.text()
    window.sld_wipe.setValue(50)
    window._on_wipe_changed()
    assert window.lbl_res_title.text().startswith("WIPE 50%")
    px = window.lbl_res.pixmap().toImage()
    assert px.pixelColor(5, 32).red() > 200  # ORIGINAL (red) left
    assert px.pixelColor(58, 32).blue() > 200  # result (blue) right
    assert cc.wipe_pos(window) == 50
    # Hold wins over wipe while held; video ignores wipe.
    window._compare_pressed()
    assert "ORIGINAL" in window.lbl_res_title.text()
    cc.wipe(window)
    assert "ORIGINAL" in window.lbl_res_title.text()
    window._compare_released()
    assert window.lbl_res_title.text().startswith("WIPE 50%")  # release returns to wipe
    window._video_on = True
    before = window.lbl_res_title.text()
    cc.paint_wipe(window)
    assert window.lbl_res_title.text() == before  # video ignores wipe
    window._video_on = False


def test_wipe_100_keeps_canvas_geometry_and_guides(window, qt_app):
    from app.canvas import to_canvas
    from app.ui import compare_controller as cc

    window._show_safe = True
    window.cmb_ratio.setCurrentText("9:16")
    window._on_ratio_preset()
    window.src = _flat(90, 120, (255, 0, 0))  # raw 3:4
    window.result = to_canvas(window.src, ratio="9:16")  # framed 9:16
    cc.paint_wipe(window, 99)
    p99 = window.lbl_res.pixmap().size().toTuple()
    cc.paint_wipe(window, 100)
    assert window.lbl_res_title.text().startswith("WIPE 100%")
    p100 = window.lbl_res.pixmap().size().toTuple()
    assert p100 == p99  # framed original, never the raw 90x120 source
    assert p100 != (90, 120)
    top = window.lbl_res.pixmap().toImage().pixelColor(30, 2)
    assert top.red() < 200


def test_aligned_orig_cache_invalidates_on_canvas_change(window):
    from app.ui import compare_controller as cc

    window.cmb_ratio.setCurrentText("9:16")
    window._on_ratio_preset()
    window.src = _flat(90, 120, (255, 0, 0))
    first = cc._aligned_orig(window)
    again = cc._aligned_orig(window)
    assert again is first  # wipe drags reuse the aligned frame
    window.cmb_crop.setCurrentText("contain")
    assert cc._aligned_orig(window) is not first


def test_canvas_wipe_drag_drives_slider(window, qt_app):
    window.src = _flat(64, 64, (255, 0, 0))
    window.result = _flat(64, 64, (0, 0, 255))
    window.sld_wipe.setValue(50)
    window._on_wipe_changed()
    window.lbl_res.wipeDragged.emit(75)
    assert window.sld_wipe.value() == 75
    assert window.lbl_res_title.text().startswith("WIPE 75%")


def test_f1_morph_combos_cover_modes(window, qt_app):
    from app.disintegrate import DISINTEGRATE_MODES, EASE_MODES, STAGGER_MODES
    from app.presets import Preset

    modes = [window.cmb_dissolve_mode.itemText(i) for i in range(window.cmb_dissolve_mode.count())]
    assert modes == list(DISINTEGRATE_MODES) and len(modes) == 14
    assert [window.cmb_dissolve_stagger.itemText(i)
            for i in range(window.cmb_dissolve_stagger.count())] == list(STAGGER_MODES)
    assert [window.cmb_dissolve_ease.itemText(i)
            for i in range(window.cmb_dissolve_ease.count())] == list(EASE_MODES)
    # New fields round-trip through the widgets into a preset.
    window.cmb_dissolve_mode.setCurrentText("vortex")
    window.cmb_dissolve_stagger.setCurrentText("sweep")
    window.cmb_dissolve_ease.setCurrentText("linear")
    from app.ui import params_controller as _par

    p = _par.build_params(window) if hasattr(_par, "build_params") else Preset(name="t")
    assert (p.dissolve_mode, p.dissolve_stagger, p.dissolve_ease) == ("vortex", "sweep", "linear")


def test_crop_dialog_safe_flag(window, qt_app):
    from app.ui.crop_editor import CropEditorDialog

    dlg = CropEditorDialog(_flat(64, 64, (10, 20, 30)), parent=window)
    try:
        assert dlg.view.show_safe is True
    finally:
        dlg.deleteLater()
    dlg2 = CropEditorDialog(_flat(64, 64, (10, 20, 30)), parent=window, show_safe=False)
    try:
        assert dlg2.view.show_safe is False
    finally:
        dlg2.deleteLater()


def test_background_section_modes_toggle(window, qt_app):
    ids = [window.cmb_bg_mode.itemData(i) for i in range(window.cmb_bg_mode.count())]
    assert ids == ["off", "linear", "radial", "image"]
    window.cmb_bg_mode.setCurrentIndex(1)  # linear
    assert window.sld_bg_angle.isEnabled()
    assert not window.sld_bg_scale.isEnabled()
    window.cmb_bg_mode.setCurrentIndex(2)  # radial
    assert window.sld_bg_scale.isEnabled()
    assert not window.sld_bg_angle.isEnabled()
    window.cmb_bg_mode.setCurrentIndex(1)
    window._schedule_refresh = lambda *a, **k: None
    window.refresh = lambda *a, **k: None
    assert window.current_params().bg_mode == "linear"


def test_choose_background_sets_session_state(window, tmp_path, monkeypatch):
    from PySide6.QtWidgets import QFileDialog

    p = tmp_path / "bg.png"
    Image.new("RGB", (10, 10), (5, 6, 7)).save(p)
    monkeypatch.setattr(QFileDialog, "getOpenFileName",
                        lambda *a, **k: (str(p), "Images (*.png *.jpg)"))
    window._schedule_refresh = lambda *a, **k: None
    before = window.bg_seq
    window.choose_background()
    assert window.bg_img is not None and window.bg_name == "bg.png"
    assert window.bg_seq > before
    assert window.current_params().bg_image is window.bg_img


def test_clear_background_resets_session_state(window):
    window.bg_img = Image.new("RGB", (4, 4))
    window.bg_name = "x.png"
    window.bg_seq = 3
    window._schedule_refresh = lambda *a, **k: None
    window.clear_background()
    assert window.bg_img is None and window.bg_name == ""
    assert window.bg_seq == 4
