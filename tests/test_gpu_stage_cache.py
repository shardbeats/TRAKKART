"""H1: GPU stage cache (proxy) + final-result memo for A/B toggles.

The CPU preview caches the pre-stack base keyed by `_stage_key`; the GPU
chain used to redo canvas->...->dither on every stack tweak. These tests
pin: stack-only changes hit the stage cache, base changes miss, results
stay byte-identical with/without cache, and exact revisits hit the final
memo. GL-free: `available`/`_dither_pass` are stubbed.
"""

import numpy as np
import pytest
from PIL import Image

from app import gpu


def _img() -> Image.Image:
    rng = np.random.default_rng(7)
    arr = rng.integers(0, 256, (96, 128, 3)).astype(np.uint8)
    return Image.fromarray(arr)


def _kwargs(**over) -> dict:
    from app.presets import Preset
    from app.render_params import preset_to_render_kwargs

    base = {"name": "t", "method": "bayer8", "palette": "BW",
            "pixel_size": 1, "threshold": 128}
    base.update(over)
    return preset_to_render_kwargs(
        Preset(**{k: v for k, v in base.items()
                  if k in Preset.__dataclass_fields__}))


@pytest.fixture(autouse=True)
def _clean_caches():
    gpu.clear_gpu_caches()
    yield
    gpu.clear_gpu_caches()


def test_gpu_stage_cache_hits_on_stack_only_change(monkeypatch):
    calls = {"n": 0}

    def fake_dither(graded, k, pal):
        calls["n"] += 1
        return graded.copy()

    monkeypatch.setattr(gpu, "available", lambda: True)
    monkeypatch.setattr(gpu, "_dither_pass", fake_dither)
    monkeypatch.setattr(gpu, "_spec_tail", lambda spec, im: im.copy())
    img = _img()
    first = gpu.render_proxy_kwargs(img, _kwargs(vignette=0.0))
    assert calls["n"] == 1
    # vignette is a stack param: base (pre-tail dither) must be reused.
    second = gpu.render_proxy_kwargs(img, _kwargs(vignette=80.0))
    assert calls["n"] == 1
    assert first.tobytes() == second.tobytes()
    # threshold is a base field: must miss and recompute.
    gpu.render_proxy_kwargs(img, _kwargs(vignette=80.0, threshold=64))
    assert calls["n"] == 2


def test_gpu_stage_cache_result_matches_uncached(monkeypatch):
    def fake_dither(graded, k, pal):
        return graded.copy()

    monkeypatch.setattr(gpu, "available", lambda: True)
    monkeypatch.setattr(gpu, "_dither_pass", fake_dither)
    monkeypatch.setattr(gpu, "_spec_tail", lambda spec, im: im.copy())
    img = _img()
    cached = gpu.render_proxy_kwargs(img, _kwargs(vignette=80.0))
    gpu.clear_gpu_caches()
    fresh = gpu.render_proxy_kwargs(img, _kwargs(vignette=80.0))
    assert cached.tobytes() == fresh.tobytes()


def test_final_memo_makes_ab_toggles_instant(monkeypatch):
    calls = {"n": 0}

    def fake_proxy(img, kwargs, max_side=None):
        calls["n"] += 1
        return Image.new("RGB", (8, 8), (calls["n"], 0, 0))

    monkeypatch.setattr(gpu, "available", lambda: True)
    monkeypatch.setattr(gpu, "render_proxy_kwargs", fake_proxy)
    img = _img()
    a1, _ = gpu.render_proxy_or_cpu(img, _kwargs(vignette=0.0))
    b1, _ = gpu.render_proxy_or_cpu(img, _kwargs(vignette=10.0))
    a2, _ = gpu.render_proxy_or_cpu(img, _kwargs(vignette=0.0))
    assert calls["n"] == 2  # A rendered once, B once, A again from memo
    assert a1.tobytes() == a2.tobytes()
    assert a1.tobytes() != b1.tobytes()
