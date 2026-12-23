"""H2: draft tier during interaction (async proxy only).

While the user is mid-gesture (recent `_last_interaction_t`) the async
proxy renders at <=480px with capped Ink grids; the existing 500ms idle
refine then lands the document-size render. Settled/one-shot renders and
full previews keep full quality. Export paths never see draft params.
"""

import time
from types import SimpleNamespace

from PIL import Image

from app.services.render_service import draft_preview_params
from app.viewport import is_heavy_preset


def test_draft_caps_side_and_ink_grids():
    kw = {"pre_ink": 10.0, "ink_dye_side": 512, "ink_vel_side": 128,
          "ink_pressure": 24, "pixel_size": 2}
    out, side = draft_preview_params(kw, 1600)
    assert side == 480
    assert out["ink_dye_side"] == 256
    assert out["ink_vel_side"] == 96
    assert out["ink_pressure"] == 12
    assert out["pixel_size"] == 2  # untouched
    assert kw["ink_dye_side"] == 512  # input not mutated


def test_draft_never_raises_user_values_and_skips_non_ink():
    out, side = draft_preview_params(
        {"pre_ink": 10.0, "ink_dye_side": 128, "ink_vel_side": 64,
         "ink_pressure": 4}, 320)
    assert (out["ink_dye_side"], out["ink_vel_side"], out["ink_pressure"]) == (128, 64, 4)
    assert side == 320
    out2, side2 = draft_preview_params(
        {"pre_ink": 0.0, "ink_dye_side": 512, "ink_vel_side": 128,
         "ink_pressure": 24}, 1600)
    assert out2["ink_dye_side"] == 512 and out2["ink_vel_side"] == 128
    assert out2["ink_pressure"] == 24 and side2 == 480


def test_is_heavy_preset_includes_ink():
    on = SimpleNamespace(method="bayer8", pre_blur=0.0, pre_denoise=0,
                         pre_smooth=0.0, pre_ink=5.0)
    off = SimpleNamespace(method="bayer8", pre_blur=0.0, pre_denoise=0,
                          pre_smooth=0.0, pre_ink=0.0)
    assert is_heavy_preset(on) is True
    assert is_heavy_preset(off) is False


def test_worker_draft_reduces_side_and_ink(qt_app, monkeypatch):
    from app import gpu
    from app.ui.preview_worker import PreviewWorker

    seen: dict = {}

    def fake_render(img, params, max_side=None):
        seen.update(params=dict(params), max_side=max_side)
        return Image.new("RGB", (16, 16), (1, 2, 3)), "CPU"

    monkeypatch.setattr(gpu, "render_kwargs_or_cpu", fake_render)
    w = PreviewWorker(Image.new("RGB", (1200, 800)), {
        "method": "bayer8", "pre_ink": 10.0, "ink_dye_side": 512,
        "ink_vel_side": 128, "ink_pressure": 24,
    }, token=3, max_side=1600, draft=True)
    got: dict = {}
    w.finished_ok.connect(lambda q, p, t: got.update(pil=p, token=t))
    w.run()
    assert got.get("token") == 3
    assert seen["max_side"] == 480
    assert seen["params"]["ink_dye_side"] == 256
    assert seen["params"]["ink_vel_side"] == 96
    assert seen["params"]["ink_pressure"] == 12


def _fake_win(monkeypatch, recent: bool) -> dict:
    from app.ui import preview_controller as pc

    seen: dict = {}

    def fake_start_async(win, *, full=False, target=None, max_side=None,
                         draft=False):
        seen.update(full=full, target=target, max_side=max_side, draft=draft)

    monkeypatch.setattr(pc, "start_async", fake_start_async)
    preset = SimpleNamespace(method="bayer8", pre_blur=0.0, pre_denoise=0,
                             pre_smooth=0.0, pre_ink=5.0)
    win = SimpleNamespace(
        src=Image.new("RGB", (1200, 800)),
        current_params=lambda: preset,
        _full_preview=False, viewport_mode="live",
        _preview_is_proxy=False, _last_preview_side=None,
        _refine_gen=0, _refine_timer=SimpleNamespace(stop=lambda: None),
        _last_interaction_t=(time.monotonic() if recent
                             else time.monotonic() - 30.0),
    )
    return {"win": win, "seen": seen, "module": pc}


def test_controller_drafts_only_on_recent_interaction(monkeypatch):
    ctx = _fake_win(monkeypatch, recent=True)
    ctx["module"].render_still(ctx["win"])
    assert ctx["seen"]["draft"] is True
    assert ctx["seen"]["full"] is False

    ctx = _fake_win(monkeypatch, recent=False)
    ctx["module"].render_still(ctx["win"])
    assert ctx["seen"]["draft"] is False


def test_video_draft_gate_covers_6f_doc_and_4f_320():
    from app.ui import video_controller as vc

    assert (vc.DRAFT_FRAMES, vc.DRAFT_SIDE) == (4, 320)
    assert vc._needs_draft({"frames": 6, "size": 1024}) is True
    assert vc._needs_draft({"frames": 2, "size": 640}) is True
    assert vc._needs_draft({"frames": 4, "size": 320}) is False


def test_video_worker_draft_caps_frames_side_and_ink(monkeypatch):
    from app import gif as gif_mod
    from app.presets import Preset
    from app.ui.preview_worker import VideoWorker

    seen = {}

    def fake_gif_frames(src, preset, **kw):
        seen.update(preset=preset, **kw)
        return [Image.new("RGB", (8, 8), (1, 2, 3))]

    monkeypatch.setattr(gif_mod, "gif_frames", fake_gif_frames)
    p = Preset(name="t", method="bayer4", pre_ink=5.0,
               ink_dye_side=512, ink_vel_side=128, ink_pressure=24)
    w = VideoWorker(Image.new("RGB", (64, 64)), p, 1024, 8, "mix", False, 7,
                    fps=8, draft_frames=4, draft_side=320)
    w.work()
    assert seen["frames"] == 4 and seen["max_side"] == 320
    assert (seen["preset"].ink_dye_side, seen["preset"].ink_vel_side,
            seen["preset"].ink_pressure) == (256, 96, 12)
    assert (p.ink_dye_side, p.ink_vel_side, p.ink_pressure) == (512, 128, 24)


def test_draft_ink_caps_respect_lower_user_values():
    from app.presets import Preset
    from app.services.render_service import apply_draft_ink_caps

    p = Preset(name="t", method="bayer4", pre_ink=5.0,
               ink_dye_side=128, ink_vel_side=64, ink_pressure=4)
    out = apply_draft_ink_caps(p)
    assert (out.ink_dye_side, out.ink_vel_side, out.ink_pressure) == (128, 64, 4)
    off = Preset(name="o", method="bayer4", pre_ink=0.0,
                 ink_dye_side=512, ink_vel_side=128, ink_pressure=24)
    out2 = apply_draft_ink_caps(off)
    assert out2.ink_dye_side == 512 and out2 is off
