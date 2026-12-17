"""H3: segmented post tail — GPU segments around CPU-locked effects.

`supports_post` stays all-or-nothing (its API), but `_spec_tail` now runs
maximal GPU-eligible stretches on the GPU and only the CPU-locked entries
on the CPU, in stack order. Brand (pinned before the stack) goes first.
GL-free routing is pinned with fakes; real-GL parity lives below.
"""

import numpy as np
import pytest
from PIL import Image

from app import gpu
from app.pipeline import RenderSpec


def _img() -> Image.Image:
    rng = np.random.default_rng(3)
    arr = rng.integers(0, 256, (48, 64, 3)).astype(np.uint8)
    return Image.fromarray(arr)


def _spec(**over) -> RenderSpec:
    base = {"fx_stack": [{"id": "vignette", "enabled": True},
                         {"id": "grain", "enabled": True},
                         {"id": "border", "enabled": True},
                         {"id": "dust", "enabled": True},
                         {"id": "jpeg", "enabled": True}],
            "vignette": 50.0, "grain": 30.0, "grain_seed": 7,
            "border": 4, "border_color": "#112233", "dust": 0.0,
            "jpeg": 40.0}
    base.update(over)
    return RenderSpec(**base)


def test_segmented_tail_routes_in_order(monkeypatch):
    events: list = []

    def fake_post(img, spec, only_ids=None, include_brand=True):
        events.append(("gpu", tuple(only_ids or ()), include_brand))
        return img.copy()

    def fake_fx(spec, img, fid):
        events.append(("cpu", fid))
        return img.copy()

    import app.fx_dispatch as fx_dispatch

    monkeypatch.setattr(gpu, "available", lambda: True)
    monkeypatch.setattr(gpu, "_gpu_post_pass", fake_post)
    monkeypatch.setattr(fx_dispatch, "apply_fx", fake_fx)
    gpu._spec_tail(_spec(replace_color="#102030"), _img())
    assert events == [
        ("gpu", (), True),                # brand pinned before the stack
        ("gpu", ("vignette",), False),
        ("cpu", "grain"),                 # CPU-locked breaks the segment
        ("gpu", ("border",), False),
        ("cpu", "jpeg"),                  # dust=0 is inactive: skipped
    ]


def test_segmented_tail_falls_back_per_segment(monkeypatch):
    seen: list = []

    def boom_post(img, spec, only_ids=None, include_brand=True):
        raise RuntimeError("no GL today")

    def fake_fx(spec, img, fid):
        seen.append(fid)
        return img.copy()

    import app.fx_dispatch as fx_dispatch

    monkeypatch.setattr(gpu, "available", lambda: True)
    monkeypatch.setattr(gpu, "_gpu_post_pass", boom_post)
    monkeypatch.setattr(fx_dispatch, "apply_fx", fake_fx)
    out = gpu._spec_tail(_spec(), _img())
    assert out is not None
    assert seen == ["vignette", "grain", "border", "jpeg"]  # dust inactive


def test_segmented_tail_matches_cpu_with_gl():
    if not gpu.available():
        pytest.skip("no GL on this machine")
    img = _img()
    spec = _spec()
    got = gpu._spec_tail(spec, img)
    ref = gpu._render_spec_tail(spec, img)
    assert got.size == ref.size
    d = np.abs(np.asarray(got).astype(int) - np.asarray(ref).astype(int))
    assert d.max() <= 1, f"segmented tail maxdiff {d.max()}"
