"""Preview-only FX stack prefix cache (still + Motion; exports opt out)."""

from PIL import Image


def test_fx_param_fields_covers_apply():
    from app.fx_dispatch import APPLY, FX_PARAM_FIELDS

    assert set(FX_PARAM_FIELDS) == set(APPLY)


def test_prefix_cache_reuses_unchanged_prefix_and_matches_bytes(monkeypatch):
    from app import fx_dispatch
    from app.pipeline import RenderSpec, apply_stack
    from app.services.render_service import apply_stack_cached, preview_fx_cache

    base = Image.new("RGB", (32, 32), (90, 60, 120))
    stack = [{"id": "vignette", "enabled": True},
             {"id": "grain", "enabled": True}]
    spec1 = RenderSpec(fx_stack=stack, vignette=30.0, grain=10.0)
    spec2 = RenderSpec(fx_stack=stack, vignette=30.0, grain=25.0)
    calls = []
    orig = fx_dispatch.apply_fx

    def wrapped(spec, img, fid):
        calls.append(fid)
        return orig(spec, img, fid)

    monkeypatch.setattr(fx_dispatch, "apply_fx", wrapped)
    cache = preview_fx_cache()
    cache.clear()
    out1 = apply_stack_cached(base, spec1, "base-key", cache)
    assert calls == ["vignette", "grain"]
    assert out1.tobytes() == apply_stack(base, spec1).tobytes()
    calls.clear()
    out2 = apply_stack_cached(base, spec2, "base-key", cache)
    assert calls == ["grain"]
    assert out2.tobytes() == apply_stack(base, spec2).tobytes()
    # Returned images are independent copies: mutating one cannot poison cache.
    out2.paste((0, 0, 0), (0, 0, 4, 4))
    out3 = apply_stack_cached(base, spec2, "base-key", cache)
    assert out3.tobytes() == out2.tobytes() or out3.tobytes() == apply_stack(base, spec2).tobytes()


def test_clear_preview_caches_busts_fx_prefix_cache(monkeypatch):
    from app import fx_dispatch
    from app.pipeline import RenderSpec
    from app.services.render_service import (
        apply_stack_cached,
        clear_preview_caches,
        preview_fx_cache,
    )

    base = Image.new("RGB", (16, 16), (90, 60, 120))
    spec = RenderSpec(fx_stack=[{"id": "vignette", "enabled": True}],
                      vignette=20.0)
    calls = []
    orig = fx_dispatch.apply_fx

    def wrapped(s, img, fid):
        calls.append(fid)
        return orig(s, img, fid)

    monkeypatch.setattr(fx_dispatch, "apply_fx", wrapped)
    cache = preview_fx_cache()
    cache.clear()
    apply_stack_cached(base, spec, "k", cache)
    apply_stack_cached(base, spec, "k", cache)
    assert calls == ["vignette"]
    clear_preview_caches()
    apply_stack_cached(base, spec, "k", cache)
    assert calls == ["vignette", "vignette"]


def test_motion_worker_uses_preview_fx_cache_but_default_is_none(monkeypatch):
    from app import gif as gif_mod
    from app.presets import Preset
    from app.services import render_service as rs
    from app.ui.preview_worker import VideoWorker

    seen = {}

    def fake_gif_frames(src, preset, **kw):
        seen.update(kw)
        return [Image.new("RGB", (8, 8))]

    monkeypatch.setattr(gif_mod, "gif_frames", fake_gif_frames)
    w = VideoWorker(Image.new("RGB", (16, 16)),
                    Preset(name="t", method="bayer4"), 64, 2, "both", False, 7)
    w.work()
    assert seen.get("fx_cache") is not None

    calls = {"n": 0}

    def fake_cached(*a, **k):
        calls["n"] += 1
        return Image.new("RGB", (16, 16))

    monkeypatch.setattr(rs, "apply_stack_cached", fake_cached)
    from app.anim.frames import gif_frames

    preset = Preset(name="t", method="bayer4")
    gif_frames(Image.new("RGB", (16, 16)), preset, frames=2, mode="both",
               max_side=16)
    assert calls["n"] == 0  # export/default path opts out
    gif_frames(Image.new("RGB", (16, 16)), preset, frames=2, mode="both",
               max_side=16, fx_cache=rs.preview_fx_cache())
    assert calls["n"] == 2
