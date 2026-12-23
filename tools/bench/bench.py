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


def interaction_cases() -> dict:
    """Built-in presets for the interaction bench (no user profile needed)."""
    return {
        "still_bw": Preset(name="bench-still-bw", method="bayer8",
                           palette="BW", pixel_size=3),
        "heavy_ink_fx": Preset(name="bench-heavy-ink-fx", method="bayer8",
                               palette="BW", pixel_size=3, pre_ink=0.10,
                               grain=20.0, vignette=35.0),
        "motion_dissolve": Preset(
            name="bench-motion-dissolve", method="bayer8", palette="BW",
            pixel_size=3, ratio="9:16", export_size=1024,
            gif_mode="dissolve", gif_frames=64, gif_fps=30,
            dissolve_hold=1.5),
        "motion_mix": Preset(
            name="bench-motion-mix", method="bayer8", palette="BW",
            pixel_size=3, ratio="1:1", export_size=1080,
            gif_mode="both", gif_frames=6, gif_fps=8),
    }


def time_preview(img: Image.Image, preset, side: int = 640) -> dict:
    """Cold preview render timing (preview caches cleared first)."""
    from app.services.render_service import (
        clear_preview_caches,
        render_preview_small,
    )

    clear_preview_caches()
    t0 = time.perf_counter()
    render_preview_small(img, preset, max_side=int(side))
    return {"preview_s": round(time.perf_counter() - t0, 4)}


def time_motion(img: Image.Image, preset, frames: int = 6,
                mode: str = "mix", side: int = 360) -> dict:
    """Motion preview frames timing (gif_frames, no ping-pong)."""
    from app.anim.frames import gif_frames

    fps = int(getattr(preset, "gif_fps", 8) or 8)
    t0 = time.perf_counter()
    out = gif_frames(img, preset, frames=int(frames), mode=str(mode),
                     max_side=int(side), pingpong=False, img_b=None, fps=fps)
    return {"motion_s": round(time.perf_counter() - t0, 4),
            "frames": len(out)}


def interaction_rows(size: int = 1024) -> list:
    """Representative interaction rows for BASELINE.md."""
    cases = interaction_cases()
    img = synthetic_image(int(size))
    warm = synthetic_image(64)
    for preset in cases.values():
        time_preview(warm, preset, side=64)
    side = min(640, int(size))
    mside = min(360, int(size))
    rows = []
    for name in ("still_bw", "heavy_ink_fx"):
        rows.append({"case": f"preview.{name}.{side}",
                     **time_preview(img, cases[name], side=side)})
    rows.append({"case": f"motion.dissolve.64f.{mside}",
                 **time_motion(img, cases["motion_dissolve"], frames=64,
                               mode="dissolve", side=mside)})
    rows.append({"case": f"motion.both.6f.{mside}",
                 **time_motion(img, cases["motion_mix"], frames=6,
                               mode="both", side=mside)})
    return rows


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
    ap.add_argument("--interaction", action="store_true",
                    help="preview/Motion interaction bench (built-in presets)")
    ap.add_argument("--startup", action="store_true",
                    help="also time cold source startup (import main)")
    ap.add_argument("--json", default=None, help="write rows as JSON here")
    args = ap.parse_args(argv)

    rows: list = []
    if args.kernel_only:
        rows = _kernel_rows()
    elif args.interaction:
        size = 128 if args.quick else 1024
        print(f"numba available: {has_numba()}")
        rows = interaction_rows(size)
        for row in rows:
            print(row)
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
