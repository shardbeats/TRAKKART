"""E1 transfer experiment: threshold mean-shift + linear-light error (offline).

Renders a 0-255 ramp (1024x64) and five flats (5/12/50/88/95%) through
floyd/atkinson/ostromoukhov/bayer8/hilbert in BW (palette None), crossing
linear_light off/on x noise 0/high (fixed seed), plus a threshold sweep
(64/128/192) on the 50% flat. Transfer is measured per 32px window: the
output is linearized with the exact sRGB EOTF and its window mean is
compared against the linearized source window mean (error in levels,
0-255 scale). A float32-pure adjust->grain repeat checks determinism.

Pre-registered decisions (applied by the operator, never by this tool):
- Rule T: max ED mean-shift across the sweep < 1.0 level -> threshold
  slider hidden/disabled for the ED family, else keep + relabel.
- Rule L: linear-ON error <= 1 level AND OFF error >= 3 levels -> new
  recipes build with linear ON (legacy model default stays False).

Usage (from the repo root, offline, numpy + Pillow only):

    C:\\venvs\\dev\\Scripts\\python.exe tools/measure/measure_transfer.py > docs/research/dither-e1-transfer.md
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(ROOT))

from app.adjust import Adjust, apply_adjust  # noqa: E402
from app.dither import _srgb_to_linear, _tone_weighted_grain, apply_method  # noqa: E402

METHODS = ("floyd", "atkinson", "ostromoukhov", "bayer8", "hilbert")
ED_METHODS = ("floyd", "atkinson", "ostromoukhov")
FLATS_PCT = (5, 12, 50, 88, 95)
THRESHOLDS = (64, 128, 192)
SEED = 0xE1
GRAIN_HIGH = 12.0
WIN = 32


def _ramp(w: int = 1024, h: int = 64) -> Image.Image:
    cols = np.rint(np.arange(w, dtype=np.float32) / (w - 1) * 255).astype(np.uint8)
    arr = np.tile(cols[None, :], (h, 1))
    rgb = np.stack([arr, arr, arr], axis=-1)
    return Image.fromarray(rgb, mode="RGB")


def _flat(pct: float, w: int = 256, h: int = 64) -> Image.Image:
    g = int(round(pct / 100.0 * 255))
    return Image.new("RGB", (w, h), (g, g, g))


def _render(img: Image.Image, method: str, linear: bool, noisy: bool,
            threshold: float = 128.0) -> Image.Image:
    grain = GRAIN_HIGH if noisy else 0.0
    shadows = 1.0 if noisy else 0.0
    return apply_method(
        img, method=method, palette=None, threshold=float(threshold),
        pixel_size=1, adjust=None, linear_light=bool(linear),
        grain=float(grain), grain_seed=int(SEED),
        grain_shadows=float(shadows),
    )


def _window_errors(src: Image.Image, out: Image.Image) -> tuple[float, float]:
    """(mean, max) absolute error of linearized window means (levels)."""
    s = _srgb_to_linear(np.asarray(src.convert("RGB"), dtype=np.float32))
    o = _srgb_to_linear(np.asarray(out.convert("RGB"), dtype=np.float32))
    h, w = s.shape[:2]
    errs = []
    for x0 in range(0, w, WIN):
        s_lin = float(s[:, x0:x0 + WIN].mean())
        o_lin = float(o[:, x0:x0 + WIN].mean())
        errs.append(abs(o_lin - s_lin))
    e = np.asarray(errs, dtype=np.float64)
    return float(e.mean()), float(e.max())


def _window_mean_srgb(out: Image.Image) -> float:
    o = np.asarray(out.convert("L"), dtype=np.float32)
    h, w = o.shape
    means = [float(o[:, x0:x0 + WIN].mean()) for x0 in range(0, w, WIN)]
    return float(np.mean(means))


def main() -> None:
    ramp = _ramp()
    flats = {p: _flat(p) for p in FLATS_PCT}
    flat50 = flats[50]

    # -- transfer matrix: method x linear x noise over ramp + flats --
    transfer: dict[tuple[str, bool, bool], dict[str, tuple[float, float]]] = {}
    for method in METHODS:
        for linear in (False, True):
            for noisy in (False, True):
                per: dict[str, tuple[float, float]] = {}
                per["ramp"] = _window_errors(
                    ramp, _render(ramp, method, linear, noisy))
                for p, img in flats.items():
                    per[f"flat{p}"] = _window_errors(
                        img, _render(img, method, linear, noisy))
                transfer[(method, linear, noisy)] = per

    # -- threshold sweep on the 50% flat (mean sRGB gray per threshold) --
    sweep: dict[tuple[str, bool, bool], dict[int, float]] = {}
    for method in METHODS:
        for linear in (False, True):
            for noisy in (False, True):
                sweep[(method, linear, noisy)] = {
                    t: _window_mean_srgb(_render(flat50, method, linear, noisy, t))
                    for t in THRESHOLDS
                }

    # -- Rule T value: max ED mean-shift, base slice (noise 0, linear OFF) --
    shifts = {}
    for method in ED_METHODS:
        vals = [sweep[(method, False, False)][t] for t in THRESHOLDS]
        shifts[method] = max(vals) - min(vals)
    max_shift = max(shifts.values())

    # -- Rule L values: mean window error over methods x images, noise 0 --
    imgs = ["ramp"] + [f"flat{p}" for p in FLATS_PCT]
    err_off = float(np.mean([transfer[(m, False, False)][k][0]
                             for m in METHODS for k in imgs]))
    err_on = float(np.mean([transfer[(m, True, False)][k][0]
                            for m in METHODS for k in imgs]))
    max_off = max(transfer[(m, False, False)][k][1]
                  for m in METHODS for k in imgs)
    max_on = max(transfer[(m, True, False)][k][1]
                 for m in METHODS for k in imgs)

    # -- float32-pure repeat: adjust -> grain twice, same seed --
    probe = _ramp(256, 64)
    adj = Adjust(brightness=1.2, contrast=1.1, saturation=0.9,
                 midtones=1.1, highlights=10.0)
    g1 = _tone_weighted_grain(apply_adjust(probe, adj), 12.0, SEED, 1.0)
    g2 = _tone_weighted_grain(apply_adjust(probe, adj), 12.0, SEED, 1.0)
    pure_repeat = g1.tobytes() == g2.tobytes()
    p1 = _render(probe, "floyd", False, True)
    p2 = _render(probe, "floyd", False, True)
    pipe_repeat = p1.tobytes() == p2.tobytes()

    rule_t = max_shift < 1.0
    rule_l = err_on <= 1.0 and err_off >= 3.0

    L = []
    A = L.append
    A("# Dither E1 transfer experiment (threshold / linear light)")
    A("")
    A("BW renders (palette None): ramp 0-255 1024x64 + flats "
      + ", ".join(f"{p}% (gray {round(p / 100 * 255)})" for p in FLATS_PCT)
      + " 256x64; methods floyd/atkinson/ostromoukhov/bayer8/hilbert; "
      "noise high = grain 12.0 + shadows 1.0 (tone-weighted, fixed seed "
      f"0x{SEED:X}); windows of 32px, error vs linearized source in levels.")
    A("")
    A("## Transfer error: mean (max) window error per config, noise 0")
    A("")
    A("| method | OFF mean (max) | ON mean (max) |")
    A("| --- | --- | --- |")
    for method in METHODS:
        off = [transfer[(method, False, False)][k] for k in imgs]
        on = [transfer[(method, True, False)][k] for k in imgs]
        A(f"| {method} | {np.mean([v[0] for v in off]):.2f} ({max(v[1] for v in off):.2f})"
          f" | {np.mean([v[0] for v in on]):.2f} ({max(v[1] for v in on):.2f}) |")
    A("")
    A("## Transfer error with noise high (mean window error, ramp only)")
    A("")
    A("| method | OFF | ON |")
    A("| --- | --- | --- |")
    for method in METHODS:
        A(f"| {method} | {transfer[(method, False, True)]['ramp'][0]:.2f}"
          f" | {transfer[(method, True, True)]['ramp'][0]:.2f} |")
    A("")
    A("## Threshold sweep on the 50% flat (mean output gray, sRGB levels)")
    A("")
    A("| method | lin/noise | 64 | 128 | 192 | shift |")
    A("| --- | --- | --- | --- | --- | --- |")
    for method in METHODS:
        for linear in (False, True):
            for noisy in (False, True):
                vals = [sweep[(method, linear, noisy)][t] for t in THRESHOLDS]
                tag = f"{'ON' if linear else 'OFF'}/{'hi' if noisy else '0'}"
                A(f"| {method} | {tag} | {vals[0]:.2f} | {vals[1]:.2f} | "
                  f"{vals[2]:.2f} | {max(vals) - min(vals):.2f} |")
    A("")
    A("## Aggregate decision values")
    A("")
    A(f"- MAXSHIFT_ED (base slice, noise 0, linear OFF): {max_shift:.3f} levels "
      f"({', '.join(f'{m} {shifts[m]:.3f}' for m in ED_METHODS)})")
    A(f"- ERR_ON (mean over methods x ramp+flats, noise 0): {err_on:.3f} "
      f"(max {max_on:.3f})")
    A(f"- ERR_OFF (same, linear OFF): {err_off:.3f} (max {max_off:.3f})")
    A(f"- float32-pure adjust->grain repeat identical: {pure_repeat}")
    A(f"- pipeline repeat with fixed seed identical: {pipe_repeat}")
    A("")
    A("## Pre-registered branch outcome")
    A("")
    A(f"- Rule T (MAXSHIFT_ED < 1.0 -> hide threshold for ED): "
      f"{max_shift:.3f} -> {'HIDE' if rule_t else 'KEEP + relabel'} branch.")
    A(f"- Rule L (ON <= 1.0 AND OFF >= 3.0 -> new recipes linear ON): "
      f"ON {err_on:.3f} / OFF {err_off:.3f} -> "
      f"{'APPLY linear-ON default' if rule_l else 'record negative, no code'} branch.")
    print("\n".join(L))


if __name__ == "__main__":
    main()
