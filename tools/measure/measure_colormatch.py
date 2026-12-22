"""E3 color-match experiment: match space for palette lookup (offline).

Renders a synthetic Oklch sweep (L 0.1 -> 0.95 vertical, hue horizontal,
C ~= 0.12) through ordered bayer8 with the VAPOR/EMBER palettes, matching
the palette in sRGB vs linear-light vs Oklab, plus a luma-ordered index
variant (space-free baseline). Metrics per render:

- mean Delta-E in Oklab after a blur (Gaussian radius 2 on both sides),
- count of pixels with hue flip > 60 deg vs the local mean (blurred
  original), restricted to pixels where both sides have chroma > 0.02.

Pre-registered decision (applied by the operator, never by this tool):
if Oklab mean-dE < 60% of RGB mean-dE AND hue-flip pixels drop ->
implement `match_space` (default "rgb", v3 migration, UI combo).
Else record the negative result and change no product code.

Usage (from the repo root, offline, numpy + Pillow only):

    C:\\venvs\\dev\\Scripts\\python.exe tools/measure/measure_colormatch.py > docs/research/dither-e3-colormatch.md
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageFilter

ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(ROOT))

from app.ordered_maps import threshold_bias  # noqa: E402
from app.palettes import PALETTES  # noqa: E402

SWEEP_W = 360
SWEEP_H = 120
SWEEP_C = 0.12
L_TOP = 0.10
L_BOT = 0.95
BLUR_R = 2.0
HUE_FLIP_DEG = 60.0
CHROMA_MIN = 0.02
PALETTES_UNDER_TEST = ("VAPOR", "EMBER")
SPACES = ("rgb", "linear", "oklab")

# Linear sRGB -> LMS (Ottosson Oklab matrices) and back.
_M1 = np.array(
    [
        [0.4122214708, 0.5363325363, 0.0514459929],
        [0.2119034982, 0.6806995451, 0.1073969566],
        [0.0883024619, 0.2817188376, 0.6299787005],
    ],
    dtype=np.float64,
)
_M1_INV = np.linalg.inv(_M1)
_M2 = np.array(
    [
        [0.2104542553, 0.7936177850, -0.0040720468],
        [1.9779984951, -2.4285922050, 0.4505937099],
        [0.0259040371, 0.7827717662, -0.8086757660],
    ],
    dtype=np.float64,
)
_M2_INV = np.linalg.inv(_M2)


def _srgb_to_linear01(arr: np.ndarray) -> np.ndarray:
    c = np.asarray(arr, dtype=np.float64) / 255.0
    return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)


def _linear01_to_srgb(arr: np.ndarray) -> np.ndarray:
    c = np.asarray(arr, dtype=np.float64)
    return np.where(
        c <= 0.0031308, c * 12.92, 1.055 * np.power(np.maximum(c, 0.0), 1.0 / 2.4) - 0.055
    )


def _srgb_to_oklab(arr: np.ndarray) -> np.ndarray:
    """sRGB 0..255 (H,W,3) -> Oklab float64 (H,W,3)."""
    lin = _srgb_to_linear01(arr)
    lms = lin @ _M1.T
    lms_c = np.cbrt(np.maximum(lms, 0.0))
    return lms_c @ _M2.T


def _oklab_to_srgb(lab: np.ndarray) -> np.ndarray:
    """Oklab float (H,W,3) -> sRGB 0..255 uint8 (clipped to gamut)."""
    lms_c = lab @ _M2_INV.T
    lms = lms_c ** 3
    lin = np.clip(lms @ _M1_INV.T, 0.0, 1.0)
    return np.clip(np.rint(_linear01_to_srgb(lin) * 255.0), 0, 255).astype(np.uint8)


def _srgb_to_linear255(arr: np.ndarray) -> np.ndarray:
    return (_srgb_to_linear01(arr) * 255.0).astype(np.float64)


def sweep_image() -> Image.Image:
    """Oklch sweep: L vertical, hue horizontal, C ~= 0.12."""
    hue = np.linspace(0.0, 2 * np.pi, SWEEP_W, endpoint=False)[None, :].repeat(SWEEP_H, axis=0)
    light = np.linspace(L_TOP, L_BOT, SWEEP_H)[:, None].repeat(SWEEP_W, axis=1)
    lab = np.stack(
        [light, np.cos(hue) * SWEEP_C, np.sin(hue) * SWEEP_C], axis=-1
    )
    return Image.fromarray(_oklab_to_srgb(lab), mode="RGB")


def _to_space(arr255: np.ndarray, space: str) -> np.ndarray:
    if space == "rgb":
        return np.asarray(arr255, dtype=np.float64)
    if space == "linear":
        return _srgb_to_linear255(arr255)
    if space == "oklab":
        return _srgb_to_oklab(arr255).reshape(arr255.shape)
    raise ValueError(space)


def nearest_in_space(noisy_srgb: np.ndarray, palette: list[tuple], space: str) -> np.ndarray:
    """Nearest palette entry to each pixel, distance in `space`."""
    pal = np.asarray(palette, dtype=np.float64)
    pal_s = _to_space(pal[None, :, :].repeat(1, axis=0).reshape(-1, 3), space)
    flat = _to_space(noisy_srgb, space).reshape(-1, 3)
    out = np.empty_like(flat)
    chunk = 20_000
    for i in range(0, flat.shape[0], chunk):
        block = flat[i : i + chunk]
        diff = block[:, None, :] - pal_s[None, :, :]
        idx = np.argmin(np.einsum("cpd,cpd->cp", diff, diff), axis=1)
        out[i : i + chunk] = np.asarray(palette, dtype=np.float64)[idx]
    return np.clip(np.rint(out), 0, 255).astype(np.uint8).reshape(noisy_srgb.shape)


def luma_index_match(noisy_srgb: np.ndarray, palette: list[tuple], bias: np.ndarray) -> np.ndarray:
    """Luma-ordered index: palette sorted by luma, index from biased luma."""
    pal = np.asarray(palette, dtype=np.float64)
    luma = (0.2126 * pal[:, 0] + 0.7152 * pal[:, 1] + 0.0722 * pal[:, 2])
    order = np.argsort(luma)
    ranked = pal[order]
    p = len(palette)
    pix_luma = (
        0.2126 * noisy_srgb[..., 0] + 0.7152 * noisy_srgb[..., 1] + 0.0722 * noisy_srgb[..., 2]
    )
    idx = np.clip(np.rint(pix_luma / 255.0 * (p - 1)), 0, p - 1).astype(np.int32)
    _ = bias  # bias already folded into noisy_srgb by the caller
    return np.clip(np.rint(ranked[idx]), 0, 255).astype(np.uint8)


def blurred_oklab(img: Image.Image) -> np.ndarray:
    b = img.filter(ImageFilter.GaussianBlur(BLUR_R))
    return _srgb_to_oklab(np.asarray(b, dtype=np.float64))


def metrics(orig: Image.Image, out: Image.Image) -> tuple[float, int, float]:
    """(mean dEok after blur, hue-flip pixel count, flip share)."""
    lab_o = blurred_oklab(orig)
    lab_d = blurred_oklab(out)
    de = np.sqrt(np.sum((lab_d - lab_o) ** 2, axis=-1))
    mean_de = float(de.mean())
    co, cd = np.hypot(lab_o[..., 1], lab_o[..., 2]), np.hypot(lab_d[..., 1], lab_d[..., 2])
    ho = np.degrees(np.arctan2(lab_o[..., 2], lab_o[..., 1]))
    hd = np.degrees(np.arctan2(lab_d[..., 2], lab_d[..., 1]))
    diff = np.abs((hd - ho + 180.0) % 360.0 - 180.0)
    flips = (diff > HUE_FLIP_DEG) & (co > CHROMA_MIN) & (cd > CHROMA_MIN)
    n = int(flips.sum())
    return mean_de, n, float(n) / float(flips.size)


def main() -> None:
    orig = sweep_image()
    arr = np.asarray(orig, dtype=np.float64)
    bias = threshold_bias("bayer8", SWEEP_H, SWEEP_W, 128.0, 0)
    noisy = np.clip(arr + bias[:, :, None], 0, 255)

    # rows: (palette, variant, space, mean_dE, flips, share)
    rows: list[tuple[str, str, str, float, int, float]] = []
    for pname in PALETTES_UNDER_TEST:
        pal = [tuple(int(v) for v in c) for c in PALETTES[pname]]
        for space in SPACES:
            out = Image.fromarray(nearest_in_space(noisy, pal, space), mode="RGB")
            de, n, s = metrics(orig, out)
            rows.append((pname, "per-channel", space, de, n, s))
        out_li = Image.fromarray(luma_index_match(noisy, pal, bias), mode="RGB")
        de, n, s = metrics(orig, out_li)
        rows.append((pname, "luma-index", "-", de, n, s))

    by_pal: dict[str, dict[str, tuple[float, int]]] = {}
    for pname, variant, space, de, n, _ in rows:
        if variant == "per-channel":
            by_pal.setdefault(pname, {})[space] = (de, n)

    rule_lines: list[str] = []
    wins = 0
    for pname in PALETTES_UNDER_TEST:
        de_rgb, n_rgb = by_pal[pname]["rgb"]
        de_ok, n_ok = by_pal[pname]["oklab"]
        ratio = de_ok / de_rgb if de_rgb > 0 else 1.0
        ok = ratio < 0.60 and n_ok < n_rgb
        wins += 1 if ok else 0
        rule_lines.append(
            f"| {pname} | {de_rgb:.4f} | {de_ok:.4f} | {ratio:.3f} | "
            f"{n_rgb} | {n_ok} | {'PASS' if ok else 'fail'} |"
        )
    mean_rgb = float(np.mean([by_pal[p]["rgb"][0] for p in PALETTES_UNDER_TEST]))
    mean_ok = float(np.mean([by_pal[p]["oklab"][0] for p in PALETTES_UNDER_TEST]))
    mean_ratio = mean_ok / mean_rgb if mean_rgb > 0 else 1.0
    n_rgb_tot = sum(by_pal[p]["rgb"][1] for p in PALETTES_UNDER_TEST)
    n_ok_tot = sum(by_pal[p]["oklab"][1] for p in PALETTES_UNDER_TEST)
    fire = mean_ratio < 0.60 and n_ok_tot < n_rgb_tot

    L: list[str] = []
    A = L.append
    A("# Dither E3 color-match experiment (match space)")
    A("")
    A("Offline measuring tool: `tools/measure/measure_colormatch.py` (numpy + Pillow only).")
    A(f"Config: synthetic Oklch sweep {SWEEP_W}x{SWEEP_H} (L {L_TOP}->{L_BOT} vertical, "
      f"hue horizontal, C~={SWEEP_C}), ordered bayer8 bias (threshold 128), "
      f"palettes VAPOR/EMBER, match in sRGB vs linear vs Oklab (per-channel) "
      f"+ luma-ordered index baseline.")
    A(f"Metrics: mean dE (Oklab distance) after Gaussian blur r={BLUR_R} + "
      f"pixels with hue flip > {HUE_FLIP_DEG:.0f} deg vs local mean "
      f"(chroma > {CHROMA_MIN} on both sides).")
    A("")
    A("## Per palette x variant x space")
    A("")
    A("| palette | variant | space | mean dEok | hue flips | flip share |")
    A("| --- | --- | --- | --- | --- | --- |")
    for pname, variant, space, de, n, s in rows:
        A(f"| {pname} | {variant} | {space} | {de:.4f} | {n} | {s:.4f} |")
    A("")
    A("## Pre-registered rule (Oklab mean-dE < 60% of RGB mean-dE AND hue flips drop)")
    A("")
    A("| palette | dE_rgb | dE_oklab | ratio | flips_rgb | flips_oklab | branch |")
    A("| --- | --- | --- | --- | --- | --- | --- |")
    A("\n".join(rule_lines))
    A("")
    A(f"Mean over palettes: dE_rgb={mean_rgb:.4f} dE_oklab={mean_ok:.4f} "
      f"ratio={mean_ratio:.3f} flips {n_rgb_tot} -> {n_ok_tot}.")
    A("")
    A("## Pre-registered branch outcome")
    A("")
    if fire:
        A(f"- Rule FIRES ({wins}/{len(PALETTES_UNDER_TEST)} palettes pass, mean ratio "
          f"{mean_ratio:.3f} < 0.60, flips {n_rgb_tot} -> {n_ok_tot}): implement "
          f"`match_space` (default `\"rgb\"`, v3 migration, UI combo).")
    else:
        A(f"- Rule does NOT fire (mean ratio {mean_ratio:.3f}, flips "
          f"{n_rgb_tot} -> {n_ok_tot}): NEGATIVE result. No product code changes; "
          f"the default ordered/ED/ascii path stays byte-identical sRGB euclidean.")
    print("\n".join(L))


if __name__ == "__main__":
    main()
