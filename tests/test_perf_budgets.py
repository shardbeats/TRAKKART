"""Strict interaction budgets (plan 2026-12-22-quality-pipeline).

These guard the GUI contract "no several-second waits while interacting":
preview-sized renders on the CPU path must stay well under a second.
Budgets carry ~10-25x headroom over this machine so CI runners pass,
but a regression that makes preview interaction take seconds fails here
long before it reaches the nightly full suite.

Opt out on very slow/loaded machines with TRAKKART_PERF_BUDGETS=off.
"""

import os
import statistics
import time

import pytest
from PIL import Image

from app.pipeline import render

pytestmark = pytest.mark.perf

BUDGETS = {
    "cheap_bayer8_640": 0.50,
    "floyd_640": 0.50,
    "fx_stack_640": 1.50,
    "slider_drag_5x320": 1.00,
    "bundled_presets_load": 2.00,
}


def _timed(fn, reps=3):
    fn()  # warm-up: numba compile / lazy imports must not count
    samples = []
    for _ in range(reps):
        t0 = time.perf_counter()
        fn()
        samples.append(time.perf_counter() - t0)
    return statistics.median(samples)


@pytest.fixture(autouse=True)
def _budgets_on():
    if os.environ.get("TRAKKART_PERF_BUDGETS") == "off":
        pytest.skip("perf budgets disabled (TRAKKART_PERF_BUDGETS=off)")


def _img(size=640):
    return Image.new("RGB", (size, size), (90, 60, 120))


def test_cheap_bayer_preview_budget():
    dt = _timed(lambda: render(_img(), method="bayer8", palette_name="SLIME"))
    assert dt < BUDGETS["cheap_bayer8_640"], f"bayer8 640px render took {dt:.3f}s"


def test_floyd_preview_budget():
    dt = _timed(lambda: render(_img(), method="floyd", palette_name="BW"))
    assert dt < BUDGETS["floyd_640"], f"floyd 640px render took {dt:.3f}s"


def test_fx_stack_preview_budget():
    dt = _timed(lambda: render(
        _img(), method="bayer8", scanlines=4, grain=6, vignette=20,
    ))
    assert dt < BUDGETS["fx_stack_640"], f"FX stack 640px took {dt:.3f}s"


def test_slider_drag_sequence_budget():
    # Five distinct preview renders = one slider drag burst on a 320px proxy.
    img = _img(320)

    def drag():
        for thr in (96, 112, 128, 144, 160):
            render(img, method="bayer8", threshold=thr)

    dt = _timed(drag, reps=2)
    assert dt < BUDGETS["slider_drag_5x320"], f"5-render drag burst took {dt:.3f}s"


def test_bundled_presets_load_budget():
    from app.preset_store import list_presets, load_preset

    def load_all():
        for name in list_presets():
            load_preset(name)

    dt = _timed(load_all, reps=2)
    assert dt < BUDGETS["bundled_presets_load"], f"loading all presets took {dt:.3f}s"
