"""FR-4 parity harness: GPU proxy vs CPU pipeline (skips without GL).

Strict: every covered combo must match within 1 LSB. Combos outside the
v1 gate (ED family, pre kernels, post stack) assert supports() is False
instead of matching pixels.
"""

import numpy as np
import pytest
from PIL import Image, ImageFilter

from app import gpu


def _images() -> dict[str, Image.Image]:
    rng = np.random.default_rng(0x60)
    w, h = 128, 96
    xs = np.tile(np.linspace(0, 255, w, dtype=np.float32), (h, 1))
    ys = np.tile(np.linspace(0, 255, h, dtype=np.float32)[:, None], (1, w))
    grad = np.stack([xs, ys, 255.0 - xs], axis=-1).astype(np.uint8)
    noise = rng.integers(0, 256, (h, w, 3)).astype(np.uint8)
    photo = np.asarray(Image.fromarray(noise).filter(ImageFilter.GaussianBlur(radius=2)))
    flat = np.full((h, w, 3), 128, dtype=np.uint8)
    return {"gradient": Image.fromarray(grad),
            "photo": Image.fromarray(photo),
            "flat": Image.fromarray(flat)}


def _kwargs(method: str = "bayer8", **over) -> dict:
    from app.presets import Preset
    from app.render_params import preset_to_render_kwargs

    base = {"name": "t", "method": method, "palette": "BW", "pixel_size": 1,
            "threshold": 128, "brightness": 1.2, "contrast": 1.3,
            "saturation": 1.4, "midtones": 1.1, "highlights": 20.0,
            "duotone_dark": "#123456", "duotone_light": "#F5A623",
            "duotone_mid": 50.0, "posterize": 4}
    base.update(over)
    return preset_to_render_kwargs(Preset(**{k: v for k, v in base.items()
                                             if k in Preset.__dataclass_fields__}))


def _needs_gl():
    try:
        ok = gpu.available()
    except Exception:  # noqa: BLE001
        ok = False
    if not ok:
        pytest.skip("no GL context")
    return True


def _check(img: Image.Image, kwargs: dict) -> None:
    from app.pipeline import render

    assert gpu.supports(kwargs) is True
    got = gpu.render_proxy_kwargs(img, kwargs)
    ref = render(img, **kwargs)
    assert got.size == ref.size
    d = np.abs(np.asarray(got).astype(int) - np.asarray(ref).astype(int))
    assert d.max() <= 1, f"maxdiff {d.max()} for {kwargs.get('method')}"


def test_supports_gate_needs_no_gl():
    # The gate is method-only: every pre/post effect runs on CPU either
    # way, so only the dither engine decides. ED/hilbert/ascii stay on CPU.
    assert gpu.supports(_kwargs("bayer8")) is True
    assert gpu.supports(_kwargs("cmyk")) is True
    assert gpu.supports(_kwargs("floyd")) is False
    assert gpu.supports(_kwargs("bayer8", color_blend=50.0)) is False
    assert gpu.supports(_kwargs("hilbert")) is False
    assert gpu.supports(_kwargs("ascii")) is False
    assert gpu.supports(_kwargs("none")) is False  # N3: passthrough stays CPU
    assert gpu.supports(_kwargs("bayer8", grain=10.0)) is True
    assert gpu.supports(_kwargs("bayer8", pre_blur=2.0)) is True
    assert gpu.supports(_kwargs("bayer8", drift_pattern="snow", drift_amount=30.0)) is True
    assert gpu.supports(_kwargs("bayer8", pixelsort=100)) is True
    assert gpu.supports(_kwargs("bayer8", jpeg=50.0)) is True


def test_fallback_without_gl(monkeypatch):
    from app.presets import Preset

    monkeypatch.setattr(gpu, "available", lambda: False)
    img = _images()["flat"]
    out, backend = gpu.render_proxy_or_cpu(img, Preset(name="t", method="bayer8"))
    assert backend == "CPU" and out is not None
    out2, backend2 = gpu.render_kwargs_or_cpu(img, _kwargs("bayer8"))
    assert backend2 == "CPU" and out2 is not None


def test_fallback_on_gl_error(monkeypatch):
    """A mid-render GL failure falls back to the CPU proxy, never raises."""
    from app.presets import Preset

    def _boom(*a, **k):
        raise RuntimeError("no GL today")

    monkeypatch.setattr(gpu, "render_proxy_kwargs", _boom)
    img = _images()["flat"]
    out, backend = gpu.render_proxy_or_cpu(img, Preset(name="t", method="bayer8"))
    assert backend == "CPU" and out is not None
    out2, backend2 = gpu.render_kwargs_or_cpu(img, _kwargs("bayer8"))
    assert backend2 == "CPU" and out2 is not None


def test_method_matrix_bw():
    _needs_gl()
    imgs = _images()
    for method in sorted(gpu._GPU_MAPS):
        _check(imgs["gradient"], _kwargs(method))


def test_palette_path_and_posterize_off():
    _needs_gl()
    imgs = _images()
    for method in ("bayer8", "bluenoise", "cmyk", "edges"):
        _check(imgs["photo"], _kwargs(method, palette="SLIME", posterize=0))
    _check(imgs["flat"], _kwargs("bayer4", threshold=200, pixel_size=2))
    _check(imgs["photo"], _kwargs("cluster", palette="SOURCE", posterize=0))


def test_drift_patterns():
    _needs_gl()
    from app.drift import DRIFT_PATTERNS

    img = _images()["photo"]
    for pattern in DRIFT_PATTERNS:
        _check(img, _kwargs("bayer8", drift_pattern=pattern, drift_amount=30.0,
                            drift_position=50.0))


def test_post_fx_tail_matches_cpu():
    """Post-dither FX stay on CPU: the tail must match render() exactly."""
    _needs_gl()
    img = _images()["photo"]
    _check(img, _kwargs("bayer8", grain=25.0, vignette=30.0, scanlines=4,
                        glow_radius=8.0, glow_intensity=40.0,
                        halftone=6, dust=30.0, wave=5,
                        replace_color="#123456"))
    _check(img, _kwargs("bluenoise", posterize=0, pre_blur=1.0,
                        split_tone=40.0, fade=20.0, halftone_shape="lines"))


def test_cmyk_non_multiple_of_8_dims():
    """Angle shifts roll the cropped array: dims % 8 != 0 must match too."""
    _needs_gl()
    from app.pipeline import render

    rng = np.random.default_rng(0xC14)
    img = Image.fromarray(rng.integers(0, 256, (100, 100, 3)).astype(np.uint8))
    kwargs = _kwargs("cmyk")
    got = gpu.render_proxy_kwargs(img, kwargs)
    ref = render(img, **kwargs)
    assert got.size == ref.size == img.size
    d = np.abs(np.asarray(got).astype(int) - np.asarray(ref).astype(int))
    assert d.max() <= 1, f"cmyk 100px maxdiff {d.max()}"


def _big() -> Image.Image:
    """Above the 640px proxy: the Full chain must not downscale."""
    rng = np.random.default_rng(0x60F)
    noise = rng.integers(0, 256, (700, 900, 3)).astype(np.uint8)
    return Image.fromarray(noise)


def _check_full(img: Image.Image, kwargs: dict) -> None:
    from app.pipeline import render

    assert gpu.supports(kwargs) is True
    got = gpu.render_full_kwargs(img, kwargs)
    ref = render(img, **kwargs)
    assert got.size == ref.size
    assert max(got.size) == 700  # doc size, not the 640px proxy
    d = np.abs(np.asarray(got).astype(int) - np.asarray(ref).astype(int))
    assert d.max() <= 1, f"full maxdiff {d.max()} for {kwargs.get('method')}"


def test_full_matches_cpu_within_1lsb():
    _needs_gl()
    img = _big()
    _check_full(img, _kwargs("bayer8", palette="SLIME", posterize=0))
    _check_full(img, _kwargs("bayer8", pixel_size=2))
    _check_full(img, _kwargs("halftone", palette="VAPOR", posterize=0))
    _check_full(img, _kwargs("cmyk"))
    _check_full(img, _kwargs("edges", palette="SLIME", posterize=0))


def test_supports_post_gate_needs_no_gl():
    # F4 all-or-nothing: active candidates pass; any active non-candidate
    # (incl. resize/pattern/RNG effects) keeps the whole tail on CPU.
    assert gpu.supports_post(_kwargs("bayer8")) is True  # legacy neutral
    assert gpu.supports_post(_kwargs("bayer8", vignette=30.0)) is True
    assert gpu.supports_post(_kwargs("bayer8", scanlines=4, grille=3,
                                     letterbox=10, fade=20.0,
                                     split_tone=40.0)) is True
    assert gpu.supports_post(_kwargs(
        "bayer8",
        gradient_stops=[(0.0, "#000000"), (100.0, "#F2F0E8")])) is True
    assert gpu.supports_post(_kwargs("bayer8", grain=10.0)) is False
    assert gpu.supports_post(_kwargs("bayer8", border=5)) is True
    assert gpu.supports_post(_kwargs("bayer8", border=0)) is True  # neutral
    assert gpu.supports_post(_kwargs("bayer8", halftone=6)) is True
    assert gpu.supports_post(_kwargs("bayer8", wave=5)) is True
    assert gpu.supports_post(_kwargs("bayer8", glitch_chroma=3)) is True
    assert gpu.supports_post(_kwargs("bayer8", glitch_slice_bands=6)) is True
    assert gpu.supports_post(_kwargs("bayer8", paste_mode="paper",
                                     paste_opacity=50.0)) is True
    assert gpu.supports_post(_kwargs("bayer8", wave=5, grain=10.0)) is False
    assert gpu.supports_post(_kwargs("bayer8", vignette=30.0, dust=5.0)) is False
    many = [(float(i * 11), "#101010") for i in range(10)]
    assert gpu.supports_post(_kwargs("bayer8", gradient_stops=many)) is False


def test_post_candidates_match_cpu():
    _needs_gl()
    img = _images()["photo"]
    _check(img, _kwargs("bayer8", vignette=55.0))
    _check(img, _kwargs("bayer8", scanlines=3))
    _check(img, _kwargs("bayer8", grille=2))
    _check(img, _kwargs("bayer8", grille=3))
    _check(img, _kwargs("bayer8", letterbox=18))
    _check(img, _kwargs("bayer8", fade=35.0))
    _check(img, _kwargs("bayer8", split_tone=60.0))
    _check(img, _kwargs("bayer8", gradient_stops=[
        (0.0, "#000000"), (45.0, "#7A1F00"), (100.0, "#FFE9C4")]))
    _check(img, _kwargs("bayer8", replace_color="#123456"))


def test_post_candidates_stacked_and_full():
    _needs_gl()
    img = _images()["photo"]
    stacked = dict(vignette=40.0, scanlines=4, grille=3, letterbox=12,
                   fade=25.0, split_tone=50.0, replace_color="#123456")
    _check(img, _kwargs("bayer8", palette="SLIME", **stacked))
    _check(img, _kwargs("bluenoise", palette="BW", posterize=0, **stacked))
    # Reordered stack (same params, different order) still GPU + parity.
    reordered = [{"id": fid, "enabled": True} for fid in
                 ("letterbox", "fade", "vignette", "scanlines")]
    _check(img, _kwargs("bayer8", fx_stack=reordered, vignette=40.0,
                        scanlines=4, letterbox=12, fade=25.0))
    _check_full(_big(), _kwargs("bayer8", palette="SLIME", posterize=0,
                                **stacked))


def test_post_g1_candidates_match_cpu():
    _needs_gl()
    img = _images()["photo"]
    _check(img, _kwargs("bayer8", glitch_chroma=4))
    _check(img, _kwargs("bayer8", glitch_chroma=-3))
    _check(img, _kwargs("bayer8", glitch_slice_bands=7, glitch_slice_max=18))
    _check(img, _kwargs("bayer8", wave=9))
    _check(img, _kwargs("bayer8", halftone=5))
    _check(img, _kwargs("bayer8", halftone=8, halftone_shape="lines"))
    _check(img, _kwargs("bayer8", paste_mode="paper", paste_opacity=60.0))
    _check(img, _kwargs("bayer8", paste_mode="riso", paste_opacity=45.0,
                        paste_blend="multiply"))
    _check(img, _kwargs("bayer8", paste_mode="fiber", paste_opacity=70.0,
                        paste_blend="screen"))


def test_post_g1_stacked_and_reordered():
    _needs_gl()
    img = _images()["photo"]
    stacked = dict(glitch_chroma=3, glitch_slice_bands=5, wave=6, halftone=4,
                   paste_mode="paper", paste_opacity=40.0, vignette=35.0,
                   scanlines=3)
    _check(img, _kwargs("bayer8", palette="SLIME", **stacked))
    # Stack ids map onto params; reordered custom stack must still parity.
    ids = {"wave": "wave", "vignette": "vignette", "slice": "slice",
           "halftone": "halftone", "chroma": "chroma", "pasteup": "pasteup",
           "scanlines": "scanlines"}
    reordered = [{"id": ids[k], "enabled": True} for k in
                 ("pasteup", "scanlines", "chroma", "halftone", "slice",
                  "vignette", "wave")]
    _check(img, _kwargs("bayer8", fx_stack=reordered, **stacked))


def test_post_g3_border_expands_canvas():
    _needs_gl()
    img = _images()["photo"]
    cases = [
        _kwargs("bayer8", border=6),
        _kwargs("bayer8", border=4, border_color="#FF0000"),
        _kwargs("bayer8", border=5, letterbox=10),      # bar % of NEW height
        _kwargs("bayer8", border=5, vignette=40.0),     # center of NEW canvas
        # Border mid-stack: scanlines before AND after the growth.
        _kwargs("bayer8", border=3, scanlines=4,
                fx_stack=[{"id": "scanlines", "enabled": True},
                          {"id": "border", "enabled": True},
                          {"id": "scanlines", "enabled": True}]),
        # Effects after border use expanded dims (paste texture, wave len).
        _kwargs("bayer8", border=4, paste_mode="paper", paste_opacity=50.0,
                wave=5),
    ]
    for kw in cases:
        assert gpu.supports_post(kw) is True
        _check(img, kw)


def test_proxy_tail_uses_compensated_params():
    # Regression: the GPU proxy tail ran on the ORIGINAL (document-px) spec
    # while the base ran on compensated kwargs, so border/scanlines rendered
    # at document thickness on the 640px proxy (border 12 -> +24px instead
    # of the compensated +6px) and disagreed with the CPU proxy.
    _needs_gl()
    from app.presets import Preset
    from app.render_params import preset_to_render_kwargs
    from app.services.render_service import render_preview_small

    img = Image.fromarray(np.full((1800, 2400, 3), 128, np.uint8))
    preset = Preset(name="t", method="bayer8", palette="BW", pixel_size=1,
                    border=12, border_color="#FF0000", scanlines=3)
    kw = preset_to_render_kwargs(preset)
    got = gpu.render_proxy_kwargs(img, kw, max_side=640)
    ref = render_preview_small(img, preset, max_side=640)
    assert got.size == ref.size
    ga = np.asarray(got).astype(int)
    ra = np.asarray(ref).astype(int)
    assert np.abs(ga - ra).max() <= 1


def test_supports_warp_gate_needs_no_gl():
    # G4: warp as the SOLE active liquid on a GPU dither method.
    assert gpu.supports_warp(_kwargs("bayer8", pre_warp=10.0)) is True
    assert gpu.supports(_kwargs("bayer8", pre_warp=10.0)) is True
    assert gpu.supports_warp(_kwargs("bayer8")) is False  # no warp to run
    assert gpu.supports_warp(_kwargs("floyd", pre_warp=10.0)) is False
    assert gpu.supports_warp(_kwargs("bayer8", pre_warp=10.0,
                                     pre_goo=5.0)) is False
    assert gpu.supports_warp(_kwargs("bayer8", pre_warp=10.0,
                                     pre_caustic=5.0)) is False
    assert gpu.supports_warp(_kwargs("bayer8", pre_warp=10.0,
                                     pre_morpho=5.0)) is False
    assert gpu.supports_warp(_kwargs("bayer8", pre_warp=10.0,
                                     pre_ink=5.0)) is False
    assert gpu.supports_warp(_kwargs("bayer8", pre_warp=10.0,
                                     liquid_method="water_oil")) is False
    assert gpu.supports(_kwargs("bayer8", pre_warp=10.0,
                                pre_goo=5.0)) is False


def test_warp_g4_matches_cpu():
    _needs_gl()
    img = _images()["photo"]
    _check(img, _kwargs("bayer8", pre_warp=14.0))               # legacy nearest
    _check(img, _kwargs("bayer8", pre_warp=14.0,
                        pre_warp_rise=0.7))                     # calm bilinear
    _check(img, _kwargs("bayer8", pre_warp=10.0, pre_warp_scale=3.5,
                        warp_seed=0x1234))
    kw = _kwargs("bayer8", pre_warp=12.0)
    kw["liquid_progress"] = 0.3
    _check(img, kw)
    kw2 = _kwargs("bayer8", pre_warp=12.0, pre_warp_rise=0.5)
    kw2["liquid_progress"] = 0.3
    _check(img, kw2)
    # Warp composes with the CPU pre chain and the GPU post tail.
    _check(img, _kwargs("bayer8", pre_warp=9.0, pre_hue=20.0,
                        vignette=30.0))


def test_full_or_cpu_backend_and_fallback(monkeypatch):
    """Full stills: GPU when working, CPU sized identically otherwise."""
    from app.pipeline import render
    from app.presets import Preset

    img = _big()
    preset = Preset(name="t", method="bayer8", palette="SLIME")
    kwargs = _kwargs("bayer8", palette="SLIME", posterize=0)
    if gpu.available():
        out, backend = gpu.render_full_or_cpu(img, preset)
        assert backend == "GPU"
        ref = render(img, **kwargs)
        assert out.size == ref.size
        assert max(out.size) == 700
    monkeypatch.setattr(gpu, "available", lambda: False)
    out, backend = gpu.render_full_or_cpu(img, preset)
    assert backend == "CPU" and max(out.size) == 700

    def _boom(*a, **k):
        raise RuntimeError("no GL today")

    monkeypatch.setattr(gpu, "render_full_kwargs", _boom)
    monkeypatch.setattr(gpu, "available", lambda: True)
    out, backend = gpu.render_full_or_cpu(img, preset)
    assert backend == "CPU" and max(out.size) == 700
