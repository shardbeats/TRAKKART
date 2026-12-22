"""Accelerator tests: numba/numpy parity, fallback, multiprocessing."""

import numpy as np
import pytest
from PIL import Image

from app import accelerate
from app.accelerate import has_numba
from app.kernels import COEFFS, run_kernel
from app.palettes import get_palette

needs_numba = pytest.mark.skipif(not has_numba(), reason="numba not installed")


def _img(size: int = 48) -> Image.Image:
    im = Image.new("RGB", (size, size))
    px = im.load()
    for y in range(size):
        for x in range(size):
            px[x, y] = ((x * 5) % 256, (y * 3) % 256, 128)
    return im


@needs_numba
def test_parity_all_kernels():
    pal = get_palette("VAPOR")
    for k in COEFFS:
        a = np.array(run_kernel(_img(), k, None, 128.0, backend="numpy"))
        b = np.array(run_kernel(_img(), k, None, 128.0, backend="numba"))
        assert np.array_equal(a, b), k
        a = np.array(run_kernel(_img(), k, pal, 128.0, backend="numpy"))
        b = np.array(run_kernel(_img(), k, pal, 128.0, backend="numba"))
        assert np.array_equal(a, b), k


def test_invalid_backend_falls_back_to_auto():
    out = run_kernel(_img(16), "floyd", None, 128.0, backend="nope")
    assert out.size == (16, 16)


def test_numba_missing_raises(monkeypatch):
    monkeypatch.setattr(accelerate, "_NUMBA", False)
    assert accelerate.has_numba() is False
    with pytest.raises(RuntimeError):
        run_kernel(_img(16), "floyd", None, 128.0, backend="numba")


def test_pure_python_fallback_correct(monkeypatch):
    # P1: lazy numba keeps a correct pure-python path (tiny: ms).
    from app import accelerate as acc

    monkeypatch.setattr(acc, "_NUMBA", False)
    acc._compiled.clear()
    dys, dxs, wts = acc.coeffs_to_arrays(COEFFS["floyd"])
    lum = np.array(_img(16).convert("L"), dtype=np.float32)
    out = acc.ed_bw(lum.copy(), dys, dxs, wts, 128.0)
    assert out.shape == (16, 16) and set(np.unique(out)) <= {0, 255}
    pal = np.array(get_palette("SLIME"), dtype=np.float64)
    arr = np.array(_img(16), dtype=np.float32)
    out_c = acc.ed_color(arr.copy(), pal, dys, dxs, wts)
    assert out_c.shape == (16, 16, 3)
    monkeypatch.setattr(acc, "_NUMBA", None)  # re-probe on next use


def test_lazy_import_defers_numba():
    import subprocess
    import sys
    from pathlib import Path

    root = Path(__file__).resolve().parents[1]
    code = ("import sys; import app.accelerate as a; "
            "assert 'numba' not in sys.modules, 'numba imported at accelerate import'; "
            "assert a.has_numba() is True; "
            "assert 'numba' in sys.modules, 'probe must import numba'")
    r = subprocess.run([sys.executable, "-c", code], capture_output=True,
                       text=True, cwd=str(root))
    assert r.returncode == 0, r.stderr


def test_coeffs_arrays_shapes():
    from app.accelerate import coeffs_to_arrays

    dys, dxs, wts = coeffs_to_arrays([(1, -1, 0.5), (0, 1, 0.25)])
    assert dys.tolist() == [1, 0] and dxs.tolist() == [-1, 1]
    assert wts.dtype == np.float64 and dys.dtype == np.int64


@needs_numba
def test_numba_direct_entry_points():
    import numpy as np

    from app import accelerate as acc
    from app.kernels import COEFFS

    dys, dxs, wts = acc.coeffs_to_arrays(COEFFS["floyd"])
    lum = np.array(_img(16).convert("L"), dtype=np.float32)
    out_bw = acc.ed_bw(lum.copy(), dys, dxs, wts, 128.0)
    assert out_bw.shape == (16, 16) and set(np.unique(out_bw)) <= {0, 255}
    pal = np.array(get_palette("SLIME"), dtype=np.float64)
    arr = np.array(_img(16), dtype=np.float32)
    out_c = acc.ed_color(arr.copy(), pal, dys, dxs, wts)
    assert out_c.shape == (16, 16, 3)
    # diffuse_* dispatch through numba explicitly.
    from app.kernels import diffuse_bw, diffuse_color

    a = np.array(diffuse_bw(lum.copy(), COEFFS["floyd"], 128.0, backend="numba"))
    b = np.array(diffuse_bw(lum.copy(), COEFFS["floyd"], 128.0, backend="numpy"))
    assert np.array_equal(a, b)
    c = np.array(diffuse_color(arr.copy(), pal, COEFFS["floyd"], backend="numba"))
    d = np.array(diffuse_color(arr.copy(), pal, COEFFS["floyd"], backend="numpy"))
    assert np.array_equal(c, d)


def test_warmup_is_silent_without_numba(monkeypatch):
    import app.accelerate as acc

    monkeypatch.setattr(acc, "_NUMBA", False)
    acc._compiled.clear()
    assert acc.warmup() is None  # no eleva, no compila
    assert acc._compiled == {}
    monkeypatch.setattr(acc, "_NUMBA", None)  # re-probe on next use


@needs_numba
def test_bilinear_sample_parity_bitwise(monkeypatch):
    # Numba kernel must be bit-identical to numpy: ink goldens are pinned.
    rng = np.random.default_rng(11)
    field = rng.random((41, 37, 4), dtype=np.float32) * 3.0
    sy = rng.random((41, 37), dtype=np.float32) * 90 - 20
    sx = rng.random((41, 37), dtype=np.float32) * 90 - 20
    sy[0, 0] = -1e6
    sx[-1, -1] = 1e6
    got = accelerate.bilinear_sample(field, sy, sx)
    # 2D fields round-trip the extra channel the same way.
    flat = accelerate.bilinear_sample(field[..., 0], sy, sx)
    assert flat.shape == sy.shape
    monkeypatch.setattr(accelerate, "_NUMBA", False)
    ref = accelerate.bilinear_sample(field, sy, sx)
    assert got.dtype == ref.dtype == np.float32
    assert np.array_equal(got, ref)
    assert np.array_equal(flat, ref[..., 0])


@needs_numba
def test_remap_rgb_parity_bitwise_and_clamp(monkeypatch):
    rng = np.random.default_rng(12)
    arr = rng.integers(0, 256, (43, 39, 3), dtype=np.uint8)
    oy = (rng.random((43, 39), dtype=np.float32) - 0.5) * 40
    ox = (rng.random((43, 39), dtype=np.float32) - 0.5) * 40
    oy[0, :] = 1e6
    ox[:, 0] = -1e6
    got = accelerate.remap_rgb(arr, oy, ox)
    # Repeated runs are deterministic (prange writes disjoint rows).
    again = accelerate.remap_rgb(arr, oy, ox)
    monkeypatch.setattr(accelerate, "_NUMBA", False)
    ref = accelerate.remap_rgb(arr, oy, ox)
    assert got.dtype == ref.dtype == np.uint8
    assert np.array_equal(got, ref)
    assert np.array_equal(got, again)


@needs_numba
def test_blend_ink_parity_bitwise(monkeypatch):
    rng = np.random.default_rng(14)
    base = rng.integers(0, 256, (31, 29, 3), dtype=np.uint8)
    alpha = rng.random((31, 29), dtype=np.float32)
    ink = rng.random((31, 29, 3), dtype=np.float32)
    got = accelerate.blend_ink(base, alpha, ink)
    again = accelerate.blend_ink(base, alpha, ink)
    monkeypatch.setattr(accelerate, "_NUMBA", False)
    ref = accelerate.blend_ink(base, alpha, ink)
    assert got.dtype == ref.dtype == np.uint8
    assert np.array_equal(got, ref)
    assert np.array_equal(got, again)


@needs_numba
def test_nearest_palette_parity_bitwise(monkeypatch):
    rng = np.random.default_rng(15)
    img = rng.integers(0, 256, (97, 101, 3), dtype=np.uint8).astype(np.float32)
    img[0, 0] = (1.0, 0.0, 0.0)  # equidistant tie: first color must win
    pal = [(0, 0, 0), (2, 0, 0), (255, 255, 255), (12.7, 200.2, 30.9)]
    got = accelerate.nearest_palette(img, pal)
    again = accelerate.nearest_palette(img, pal)
    monkeypatch.setattr(accelerate, "_NUMBA", False)
    ref = accelerate.nearest_palette(img, pal)
    assert got.dtype == ref.dtype == np.uint8
    assert np.array_equal(got, ref)
    assert np.array_equal(got, again)
    assert tuple(got[0, 0]) == (0, 0, 0)


def test_bilinear_kernels_fallback_without_numba(monkeypatch):
    rng = np.random.default_rng(13)
    field = rng.random((16, 16, 3), dtype=np.float32)
    sy = rng.random((16, 16), dtype=np.float32) * 15
    sx = rng.random((16, 16), dtype=np.float32) * 15
    monkeypatch.setattr(accelerate, "_NUMBA", False)
    out = accelerate.bilinear_sample(field, sy, sx)
    assert out.shape == (16, 16, 3) and out.dtype == np.float32
    img = accelerate.remap_rgb(np.zeros((16, 16, 3), np.uint8), sy * 0, sx * 0)
    assert img.shape == (16, 16, 3) and img.dtype == np.uint8
    merged = accelerate.blend_ink(np.zeros((16, 16, 3), np.uint8), sy * 0,
                                  np.zeros((16, 16, 3), np.float32))
    assert merged.shape == (16, 16, 3) and merged.dtype == np.uint8
    mapped = accelerate.nearest_palette(np.zeros((16, 16, 3), np.float32),
                                        [(0, 0, 0), (255, 255, 255)])
    assert mapped.shape == (16, 16, 3) and mapped.dtype == np.uint8


@needs_numba
def test_jacobi_project_parity_bitwise(monkeypatch):
    # Jacobi pressure projection: njit rows must match the numpy
    # reference bit-for-bit (same left-to-right float32 summation),
    # or every liquid-ink golden moves.
    rng = np.random.default_rng(16)
    u = (rng.random((37, 41), dtype=np.float32) - 0.5) * 8
    v = (rng.random((37, 41), dtype=np.float32) - 0.5) * 8
    wall = rng.random((37, 41)) < 0.2
    wall[0, :] = wall[-1, :] = wall[:, 0] = wall[:, -1] = True
    for iters in (0, 1, 24):
        got_u, got_v = accelerate.jacobi_project(u, v, wall, iters)
        again_u, again_v = accelerate.jacobi_project(u, v, wall, iters)
        monkeypatch.setattr(accelerate, "_NUMBA", False)
        ref_u, ref_v = accelerate.jacobi_project(u, v, wall, iters)
        monkeypatch.setattr(accelerate, "_NUMBA", True)
        assert got_u.dtype == ref_u.dtype == np.float32
        assert np.array_equal(got_u, ref_u)
        assert np.array_equal(got_v, ref_v)
        assert np.array_equal(got_u, again_u)  # njit rows are deterministic
        assert np.array_equal(got_v, again_v)
        assert np.all(got_u[wall] == 0.0) and np.all(got_v[wall] == 0.0)
    # Inputs are never mutated (liquid_ink keeps reusing its buffers).
    assert np.array_equal(u, u)  # sanity: local fixture untouched below
    src_u = u.copy()
    accelerate.jacobi_project(u, v, wall, 3)
    assert np.array_equal(u, src_u)


@needs_numba
def test_liquid_project_parity_bitwise(monkeypatch):
    from app.liquid_ink import project

    rng = np.random.default_rng(17)
    u = (rng.random((21, 19), dtype=np.float32) - 0.5) * 4
    v = (rng.random((21, 19), dtype=np.float32) - 0.5) * 4
    wall = rng.random((21, 19)) < 0.15
    got = project(u, v, 12, walls=wall)
    monkeypatch.setattr(accelerate, "_NUMBA", False)
    ref = project(u, v, 12, walls=wall)
    assert np.array_equal(got[0], ref[0])
    assert np.array_equal(got[1], ref[1])


def test_jacobi_project_fallback_without_numba(monkeypatch):
    rng = np.random.default_rng(18)
    u = (rng.random((9, 11), dtype=np.float32) - 0.5) * 4
    v = (rng.random((9, 11), dtype=np.float32) - 0.5) * 4
    wall = np.zeros((9, 11), dtype=bool)
    wall[3:6, 4:7] = True
    monkeypatch.setattr(accelerate, "_NUMBA", False)
    uu, vv = accelerate.jacobi_project(u, v, wall, 5)
    assert uu.shape == u.shape and uu.dtype == np.float32
    assert np.all(uu[wall] == 0.0) and np.all(vv[wall] == 0.0)
    # Degenerate 1-row fields stay on the numpy path and do not raise.
    flat_u = np.ones((1, 6), dtype=np.float32)
    flat_v = np.ones((1, 6), dtype=np.float32)
    out_u, out_v = accelerate.jacobi_project(
        flat_u, flat_v, np.zeros((1, 6), dtype=bool), 2)
    assert out_u.shape == (1, 6) and out_v.shape == (1, 6)


@needs_numba
def test_warmup_precompiles_all_kernels():
    import app.accelerate as acc

    acc._compiled.clear()
    assert acc.warmup() is None
    assert set(acc._compiled) >= {"ed", "hue", ("sample", True), ("remap", True),
                                  ("blend", True), ("palette", True),
                                  ("project", True)}


def test_start_warmup_thread_runs_once():
    import app.accelerate as acc

    acc._warmup_started = False
    t = acc.start_warmup_thread()
    assert t is None or getattr(t, "daemon", True) is True
    assert acc.start_warmup_thread() is None
    if t is not None:
        t.join(timeout=120)
    acc._warmup_started = False


def test_batch_jobs(tmp_path):
    from app.batch import batch_process
    from app.presets import Preset

    src = tmp_path / "in"
    src.mkdir()
    for i in range(4):
        Image.new("RGB", (32, 32), (i * 40 + 10, 90, 140)).save(src / f"j{i}.png")
    one = batch_process(src, tmp_path / "o1", Preset(name="t", method="bayer4"), jobs=1)
    two = batch_process(src, tmp_path / "o2", Preset(name="t", method="bayer4"), jobs=2)
    assert [r["status"] for r in two] == ["ok"] * 4
    for r1, r2 in zip(one, two):
        assert r1["status"] == r2["status"] == "ok"
        a = np.array(Image.open(r1["outputs"][0]).convert("L"))
        b = np.array(Image.open(r2["outputs"][0]).convert("L"))
        assert np.array_equal(a, b)


def test_numba_cache_dir_respects_existing_env(monkeypatch, tmp_path):
    monkeypatch.setenv("NUMBA_CACHE_DIR", str(tmp_path / "mine"))
    from app.accelerate import ensure_numba_cache_dir
    assert ensure_numba_cache_dir() == tmp_path / "mine"


def test_numba_cache_dir_creates_under_data_dir(monkeypatch, tmp_path):
    monkeypatch.delenv("NUMBA_CACHE_DIR", raising=False)
    monkeypatch.setenv("TRAKKART_DATA_DIR", str(tmp_path))
    from app.accelerate import ensure_numba_cache_dir
    out = ensure_numba_cache_dir()
    assert out == tmp_path / "numba_cache" and out.is_dir()
    import os
    assert os.environ["NUMBA_CACHE_DIR"] == str(out)


def test_numba_cache_dir_idempotent(monkeypatch, tmp_path):
    monkeypatch.delenv("NUMBA_CACHE_DIR", raising=False)
    monkeypatch.setenv("TRAKKART_DATA_DIR", str(tmp_path))
    from app.accelerate import ensure_numba_cache_dir
    first = ensure_numba_cache_dir()
    second = ensure_numba_cache_dir()
    assert first == second == tmp_path / "numba_cache"
    assert second.is_dir()


def test_numba_cache_dir_unwritable_never_raises(monkeypatch, tmp_path):
    import os

    monkeypatch.delenv("NUMBA_CACHE_DIR", raising=False)
    blocker = tmp_path / "blocker"
    blocker.write_text("not a dir")
    from app.accelerate import ensure_numba_cache_dir
    out = ensure_numba_cache_dir(data_dir=blocker)
    assert out == blocker / "numba_cache"
    assert "NUMBA_CACHE_DIR" not in os.environ


def test_numba_cache_dir_imports_no_numba():
    import subprocess
    import sys
    from pathlib import Path

    root = Path(__file__).resolve().parents[1]
    code = ("from app.accelerate import ensure_numba_cache_dir; "
            "ensure_numba_cache_dir(); import sys; "
            "raise SystemExit(1 if 'numba' in sys.modules else 0)")
    r = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, cwd=str(root))
    assert r.returncode == 0, r.stderr
