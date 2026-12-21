"""Manual TRAKKART benchmark (not a gate, data-driven decisions only).

Two modes:
- kernel bench (legacy): numpy vs numba error-diffusion kernels.
- render bench (F0): full renders with real presets at several sizes,
  split into render_base (canvas->liquids->pre->grade->dither) and
  apply_stack (post-dither FX) so optimizations target the hot stage.

Usage:
    python tools/bench/bench.py                      # renders at 640/1080/3000
    python tools/bench/bench.py --quick              # renders at 128/256 (smoke)
    python tools/bench/bench.py --kernel-only        # legacy mode
    python tools/bench/bench.py --startup            # cold source startup timing
    python tools/bench/bench.py --json out.json      # machine-readable rows too
"""

import argparse
import json
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import numpy as np  # noqa: E402
from PIL import Image  # noqa: E402

from app.accelerate import has_numba  # noqa: E402
from app.kernels import run_kernel  # noqa: E402
from app.palettes import get_palette  # noqa: E402
from app.preset_model import Preset  # noqa: E402


def synthetic_image(size: int) -> Image.Image:
    """Deterministic RGB gradient test image (numpy-built, no pixel loops)."""
    y, x = np.mgrid[0:size, 0:size].astype(np.float32)
    arr = np.empty((size, size, 3), dtype=np.uint8)
    arr[..., 0] = ((x * 255.0 / max(size - 1, 1)) % 256).astype(np.uint8)
    arr[..., 1] = ((y * 255.0 / max(size - 1, 1)) % 256).astype(np.uint8)
    arr[..., 2] = (((x + y) * 128.0 / max(size - 1, 1)) % 256).astype(np.uint8)
    return Image.fromarray(arr, "RGB")


def _img(size: int) -> Image.Image:
    return synthetic_image(size)


def render_cases() -> dict:
    """Real-preset families the optimization plan budgets (F0)."""
    return {
        "bw_ed": Preset(name="bench-bw-ed", method="floyd", palette="BW",
                        pixel_size=2),
        "color_ed": Preset(name="bench-color-ed", method="floyd",
                           palette="SLIME", pixel_size=2),
        "ordered": Preset(name="bench-ordered", method="bayer4",
                          palette="SLIME", pixel_size=2),
        "liquid_ink": Preset(name="bench-liquid-ink", method="bayer4",
                             palette="SLIME", pixel_size=2, pre_ink=0.10),
        "datamosh": Preset(name="bench-datamosh", method="bayer4",
                           palette="SLIME", pixel_size=2, mosh=50.0,
                           mosh_mode="smear", mosh_seed=7, mosh_size=100),
        "fx_stack_only": Preset(
            name="bench-fx-stack", method="bayer4", palette="SLIME",
            pixel_size=2, grain=20.0, vignette=35.0, jpeg=30.0,
            fx_stack=[{"id": "grain", "enabled": True},
                      {"id": "vignette", "enabled": True},
                      {"id": "jpeg", "enabled": True}]),
    }


def time_render(img: Image.Image, preset) -> dict:
    """Time one full render split by stage: render_base vs apply_stack."""
    from app.pipeline import RenderSpec, apply_stack, render_base

    spec = RenderSpec.from_preset(preset)
    spec.bg_image = getattr(preset, "bg_image", None)
    spec.bg_image_id = int(getattr(preset, "bg_image_id", 0) or 0)
    t0 = time.perf_counter()
    base = render_base(img, spec)
    t1 = time.perf_counter()
    apply_stack(base, spec)
    t2 = time.perf_counter()
    base_s = t1 - t0
    stack_s = t2 - t1
    return {"base_s": round(base_s, 4), "stack_s": round(stack_s, 4),
            "total_s": round(base_s + stack_s, 4)}


def bench_kernel(size: int, kernel: str, palette, backend: str) -> float:
    run_kernel(_img(size), kernel, palette, 128.0, backend=backend)  # warmup/compile
    t = time.time()
    run_kernel(_img(size), kernel, palette, 128.0, backend=backend)
    return time.time() - t


# Legacy name kept for any external caller.
bench = bench_kernel


def measure_startup_source() -> float:
    """Cold `import main` time in a fresh interpreter (source checkout)."""
    code = "import time; t=time.perf_counter(); import main; print(time.perf_counter()-t)"
    out = subprocess.run([sys.executable, "-c", code], cwd=str(ROOT),
                         capture_output=True, text=True, timeout=120,
                         check=True)
    return round(float(out.stdout.strip().splitlines()[-1]), 4)


def _kernel_rows() -> list:
    pal = get_palette("SLIME")
    rows = []
    print(f"numba available: {has_numba()}")
    for size in (480, 960):
        for kernel in ("floyd", "jjn"):
            row = {"size": size, "kernel": kernel}
            row["numpy_BW"] = round(bench_kernel(size, kernel, None, "numpy"), 2)
            row["numpy_color"] = round(bench_kernel(size, kernel, pal, "numpy"), 2)
            if has_numba():
                row["numba_BW"] = round(bench_kernel(size, kernel, None, "numba"), 2)
                row["numba_color"] = round(bench_kernel(size, kernel, pal, "numba"), 2)
            print(row)
            rows.append(row)
    return rows


def _render_rows(sizes, repeats: int) -> list:
    cases = render_cases()
    # Warmup/compile once per case on a mini image so JIT cost is not
    # billed to the first real size.
    warm = synthetic_image(128)
    for preset in cases.values():
        time_render(warm, preset)
    rows = []
    for size in sizes:
        img = synthetic_image(size)
        for name, preset in cases.items():
            best = None
            for _ in range(max(1, repeats)):
                row = time_render(img, preset)
                if best is None or row["total_s"] < best["total_s"]:
                    best = row
            out = {"case": name, "size": size, **best}
            print(out)
            rows.append(out)
    return rows


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--quick", action="store_true",
                    help="smoke sizes 128/256 instead of 640/1080/3000")
    ap.add_argument("--sizes", default=None,
                    help="comma-separated pixel sizes, e.g. 640,1080")
    ap.add_argument("--repeats", type=int, default=1)
    ap.add_argument("--kernel-only", action="store_true",
                    help="legacy numpy-vs-numba kernel bench only")
    ap.add_argument("--startup", action="store_true",
                    help="also time cold source startup (import main)")
    ap.add_argument("--json", default=None, help="write rows as JSON here")
    args = ap.parse_args(argv)

    rows: list = []
    if args.kernel_only:
        rows = _kernel_rows()
    else:
        if args.sizes:
            sizes = [int(s) for s in args.sizes.split(",") if s.strip()]
        elif args.quick:
            sizes = [128, 256]
        else:
            sizes = [640, 1080, 3000]
        print(f"numba available: {has_numba()}")
        rows = _render_rows(sizes, args.repeats)
    if args.startup:
        row = {"case": "startup_import_main", "total_s": measure_startup_source()}
        print(row)
        rows.append(row)
    if args.json:
        Path(args.json).write_text(json.dumps(rows, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
