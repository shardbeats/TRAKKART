"""Smoke tests for tools/bench/bench.py (F0 harness): cases exist and time in mini."""

import importlib.util
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
_spec = importlib.util.spec_from_file_location("bench_tool", ROOT / "tools" / "bench" / "bench.py")
bench_tool = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(bench_tool)


def test_render_cases_cover_required_families():
    cases = bench_tool.render_cases()
    for name in ("bw_ed", "color_ed", "ordered", "liquid_ink", "datamosh", "fx_stack_only"):
        assert name in cases, name



def test_synthetic_image_is_deterministic_and_fast_to_build():
    a = bench_tool.synthetic_image(32)
    b = bench_tool.synthetic_image(32)
    assert a.size == (32, 32)
    assert a.tobytes() == b.tobytes()


def test_time_render_returns_stage_split():
    img = bench_tool.synthetic_image(64)
    preset = bench_tool.render_cases()["ordered"]
    row = bench_tool.time_render(img, preset)
    assert set(row) >= {"base_s", "stack_s", "total_s"}
    assert row["base_s"] >= 0 and row["stack_s"] >= 0
    assert row["total_s"] == pytest.approx(row["base_s"] + row["stack_s"], abs=0.001)


def test_bench_kernel_alias_still_available():
    # Legacy numpy-vs-numba kernel bench must keep working (tiny size).
    pal = bench_tool.get_palette("SLIME")
    secs = bench_tool.bench_kernel(48, "floyd", pal, "numpy")
    assert secs >= 0


def test_interaction_cases_cover_required_scenarios():
    cases = bench_tool.interaction_cases()
    for name in ("still_bw", "heavy_ink_fx", "motion_dissolve", "motion_mix"):
        assert name in cases, name


def test_interaction_helpers_return_finite_numbers():
    cases = bench_tool.interaction_cases()
    img = bench_tool.synthetic_image(96)
    r = bench_tool.time_preview(img, cases["still_bw"], side=64)
    assert r["preview_s"] >= 0
    m = bench_tool.time_motion(img, cases["motion_mix"], frames=2, mode="both", side=64)
    assert m["motion_s"] >= 0 and m["frames"] == 2
