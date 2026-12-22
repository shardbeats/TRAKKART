"""E2 spectral experiment: serpentine anisotropy per engine (offline).

Renders 1/2, 1/3, 1/8, 1/16 flats (512x512) through
floyd/atkinson/ostromoukhov/jjn/hilbert/bluenoise/ign in BW (palette None),
serpentine off/on, and measures per render:

- radial power spectrum (8 rings over |FFT|^2 of the zero-mean luma),
- anisotropy energy A = E_axis / E_diag, where E_axis sums spectral
  energy within 22.5 deg of 0/90/180/270 deg and E_diag within 22.5 deg of
  45/135/225/315 deg (DC excluded). High A = directional streaks/worms
  along the scan axes; serpentine should lower it for wormy kernels.
- run-length histogram along rows (mean run, share of runs >= 8px).

Pre-registered decision (applied by the operator, never by this tool):
for each ED method, if mean_over_flats(A_ON) < 70% of
mean_over_flats(A_OFF) -> the method joins SERP_DEFAULT_ON
(floyd stays: Task 2 default). Non-ED engines ignore the serpentine
flag (byte-identical either way), so their ratio is 1.0 by construction
and they cannot win.

Usage (from the repo root, offline, numpy + Pillow only):

    C:\\venvs\\dev\\Scripts\\python.exe tools/measure/measure_spectrum.py > docs/research/dither-e2-serpentine.md
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(ROOT))

from app.dither import apply_method  # noqa: E402

SIZE = 512
FLATS = (("1/2", 128), ("1/3", 85), ("1/8", 32), ("1/16", 16))
METHODS = ("floyd", "atkinson", "ostromoukhov", "jjn",
           "hilbert", "bluenoise", "ign")
ED_METHODS = ("floyd", "atkinson", "ostromoukhov", "jjn")
AXIS_TOL_DEG = 22.5
RINGS = 8


def _flat(gray: int, size: int = SIZE) -> Image.Image:
    return Image.new("RGB", (size, size), (int(gray), int(gray), int(gray)))


def _luma(img: Image.Image) -> np.ndarray:
    return np.asarray(img.convert("L"), dtype=np.float64)


def spectrum(lum: np.ndarray) -> np.ndarray:
    """Power spectrum |FFT|^2 of the zero-mean luma, DC-shifted."""
    z = lum - float(lum.mean())
    f = np.fft.fftshift(np.fft.fft2(z))
    return (f.real ** 2 + f.imag ** 2)


def anisotropy(power: np.ndarray) -> float:
    """A = E_axis / E_diag (22.5-deg sectors tile the full circle).

    Axis sectors reach 22.5 deg from 0/90/180 deg, diagonal sectors
    22.5 deg from 45/135 deg, so every non-DC bin counts toward exactly
    one side; isotropic spectra score 1.0 and sparse-dot spectra cannot
    fall through a gap (an earlier 15-deg version returned a degenerate
    fallback 1.0 for those). DC excluded.
    """
    h, w = power.shape
    fy = np.fft.fftshift(np.fft.fftfreq(h))[:, None]
    fx = np.fft.fftshift(np.fft.fftfreq(w))[None, :]
    r = np.sqrt(fx ** 2 + fy ** 2)
    ang = (np.degrees(np.arctan2(fy, fx)) + 360.0) % 180.0  # 0..180
    mask = r > (1.5 / max(h, w))
    dist_axis = np.minimum(ang, np.abs(90.0 - ang))
    dist_axis = np.minimum(dist_axis, 180.0 - ang)
    dist_diag = np.minimum(np.abs(ang - 45.0), np.abs(ang - 135.0))
    tol = float(AXIS_TOL_DEG)
    e_axis = float(power[mask & (dist_axis <= tol)].sum())
    e_diag = float(power[mask & (dist_diag <= tol)].sum())
    if e_diag <= 0.0:
        return float("inf") if e_axis > 0.0 else 1.0
    return e_axis / e_diag


def radial(power: np.ndarray, rings: int = RINGS) -> list[float]:
    """Energy share per radial ring (ring 0 = lowest frequencies)."""
    h, w = power.shape
    fy = np.fft.fftshift(np.fft.fftfreq(h))[:, None]
    fx = np.fft.fftshift(np.fft.fftfreq(w))[None, :]
    r = np.sqrt(fx ** 2 + fy ** 2)
    rmax = float(r.max())
    total = float(power.sum())
    shares = []
    for i in range(rings):
        lo, hi = rmax * i / rings, rmax * (i + 1) / rings
        sel = (r >= lo) & (r < hi) if i < rings - 1 else (r >= lo) & (r <= hi)
        shares.append(float(power[sel].sum()) / total if total > 0 else 0.0)
    return shares


def runlength(lum: np.ndarray) -> tuple[float, float]:
    """(mean run length, share of runs >= 8px) along rows, binary luma."""
    b = (lum > 127.5).astype(np.uint8)
    change = np.diff(b, axis=1) != 0
    lengths = []
    for row, ch in zip(b, change):
        edges = np.nonzero(ch)[0] + 1
        bounds = np.concatenate(([0], edges, [row.size]))
        lengths.extend((bounds[1:] - bounds[:-1]).tolist())
    arr = np.asarray(lengths, dtype=np.float64)
    mean = float(arr.mean()) if arr.size else 0.0
    share = float((arr >= 8).mean()) if arr.size else 0.0
    return mean, share


def main() -> None:
    flats = [(name, _flat(gray)) for name, gray in FLATS]
    # method -> flat -> serp -> metrics
    aniso: dict[str, dict[str, dict[str, float]]] = {}
    rad: dict[str, list[float]] = {}
    runs: dict[str, dict[str, tuple[float, float]]] = {}
    for method in METHODS:
        aniso[method] = {}
        runs[method] = {}
        for name, img in flats:
            out_off = apply_method(img, method=method, palette=None,
                                   pixel_size=1, serpentine=False)
            lum_off = _luma(out_off)
            pow_off = spectrum(lum_off)
            a_off = anisotropy(pow_off)
            if method in ED_METHODS:
                out_on = apply_method(img, method=method, palette=None,
                                      pixel_size=1, serpentine=True)
                a_on = anisotropy(spectrum(_luma(out_on)))
            else:
                # Non-ED engines ignore the flag (byte-identical by
                # construction; also asserted in tests/test_dither.py).
                a_on = a_off
            aniso[method][name] = {"off": a_off, "on": a_on}
        # Radial + run-length fingerprints from the 1/2 flat, serp OFF.
        lum = _luma(apply_method(flats[0][1], method=method, palette=None,
                                 pixel_size=1, serpentine=False))
        rad[method] = radial(spectrum(lum))
        runs[method] = {"off": runlength(lum)}
        if method in ED_METHODS:
            lum_on = _luma(apply_method(flats[0][1], method=method, palette=None,
                                        pixel_size=1, serpentine=True))
            runs[method]["on"] = runlength(lum_on)

    winners: list[str] = []
    ratios: dict[str, float] = {}
    for method in ED_METHODS:
        off = float(np.mean([aniso[method][n]["off"] for n, _ in FLATS]))
        on = float(np.mean([aniso[method][n]["on"] for n, _ in FLATS]))
        ratio = on / off if off > 0 else 1.0
        ratios[method] = ratio
        if ratio < 0.70:
            winners.append(method)

    L: list[str] = []
    A = L.append
    A("# Dither E2 spectral experiment (serpentine anisotropy)")
    A("")
    A("Offline measuring tool: `tools/measure/measure_spectrum.py` (numpy + Pillow only).")
    A("Config: flats 1/2 (128), 1/3 (85), 1/8 (32), 1/16 (16), 512x512, BW")
    A("(palette None), `pixel_size=1`, threshold 128; methods")
    A("floyd/atkinson/ostromoukhov/jjn/hilbert/bluenoise/ign x serpentine off/on.")
    A("Metrics: radial power spectrum (8 rings), anisotropy A = E_axis/E_diag")
    A("(22.5-deg sectors around 0/90 vs 45/135 deg, DC excluded), run-length histogram along rows.")
    A("")
    A("## Anisotropy per method x flat (OFF vs ON)")
    A("")
    A("| method | flat | A_OFF | A_ON | ON/OFF |")
    A("| --- | --- | --- | --- | --- |")
    for method in METHODS:
        for name, _ in FLATS:
            a_off = aniso[method][name]["off"]
            a_on = aniso[method][name]["on"]
            ratio = a_on / a_off if a_off > 0 else 1.0
            A(f"| {method} | {name} | {a_off:.3f} | {a_on:.3f} | {ratio:.3f} |")
    A("")
    A("## Mean anisotropy + pre-registered rule (ON < 70% of OFF)")
    A("")
    A("| method | ED | mean A_OFF | mean A_ON | ratio | verdict |")
    A("| --- | --- | --- | --- | --- | --- |")
    for method in METHODS:
        off = float(np.mean([aniso[method][n]["off"] for n, _ in FLATS]))
        on = float(np.mean([aniso[method][n]["on"] for n, _ in FLATS]))
        if method in ED_METHODS:
            ratio = ratios[method]
            verdict = "WINNER -> SERP_DEFAULT_ON" if method in winners else "keep OFF default"
            A(f"| {method} | yes | {off:.3f} | {on:.3f} | {ratio:.3f} | {verdict} |")
        else:
            A(f"| {method} | no (flag ignored) | {off:.3f} | {off:.3f} | 1.000 | n/a |")
    A("")
    A("## Radial spectrum (1/2 flat, serpentine OFF): energy share per ring")
    A("")
    A("| method | " + " | ".join(f"ring{i}" for i in range(RINGS)) + " |")
    A("| --- | " + " | ".join("---" for _ in range(RINGS)) + " |")
    for method in METHODS:
        A(f"| {method} | " + " | ".join(f"{v:.4f}" for v in rad[method]) + " |")
    A("")
    A("## Run-length on the 1/2 flat (mean run, share >= 8px)")
    A("")
    A("| method | mean_OFF | p8_OFF | mean_ON | p8_ON |")
    A("| --- | --- | --- | --- | --- |")
    for method in METHODS:
        m_off, p_off = runs[method]["off"]
        if "on" in runs[method]:
            m_on, p_on = runs[method]["on"]
            A(f"| {method} | {m_off:.2f} | {p_off:.4f} | {m_on:.2f} | {p_on:.4f} |")
        else:
            A(f"| {method} | {m_off:.2f} | {p_off:.4f} | = | = |")
    A("")
    A("## Pre-registered branch outcome")
    A("")
    if winners:
        A(f"- Winners (ratio < 0.70): {', '.join(winners)} "
          f"({', '.join(f'{m} {ratios[m]:.3f}' for m in winners)}).")
    else:
        A("- Winners (ratio < 0.70): none.")
    A("- `SERP_DEFAULT_ON` = floyd (Task 2 default, kept regardless)"
      + (f" + {', '.join(winners)}" if winners else " + no additions")
      + ".")
    A("- Cross-check vs Task 5 redundancy groups (record only, do not act):")
    A("  near-identical pairs (d < 1.0) are `sierra`/`sierralite` and")
    A("  `shiaufan`/`stucki`; none of the E2 winners is in those pairs,")
    A("  so no alias candidate arises from this experiment.")
    A("  (If a future winner ever lands in a d < 1.0 pair, record it here.)")
    print("\n".join(L))


if __name__ == "__main__":
    main()
