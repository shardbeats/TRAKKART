"""Dither-engine redundancy matrix (offline measuring tool, no product change).

Renders every engine in ``app.dither.METHODS`` over 3 synthetic 512x512
images x 2 canonical palettes (BW, SLIME) with ``pixel_size=1`` and
``serpentine=False``, then clusters engines by a blur-tolerant distance::

    d(a, b) = MSE(blur(sigma, linear(a)), blur(sigma, linear(b)))

``linear`` is the exact sRGB EOTF reused from ``app.dither``; ``blur`` is a
small separable gaussian (sigma=1.5, numpy only) since the repo has no
gaussian helper. The perceptual floor is::

    floor = max(median over engines of the mean-over-configs self-shift MSE, d(seedA, seedB))

i.e. no two engines may group if they differ more than a typical engine
differs from its own 1px shift, or more than two fixed noise seeds differ
from each other. The shift term uses the median over engines (not the max):
1px-period structured maps (``columns``/``lines``/``pattern``/``diag``) flip
entirely under a 1px roll, so their self-shift MSE (659.9059 measured)
would lump all ED and Bayer engines into one group; the median
(93.7030 measured) reflects a typical engine. Grouping is single-link
agglomerative below the floor. OWNER WAIVER (2026-12-04): the median
deviates from the brief's spec-literal max deliberately — max is
degenerate here; the measured values above are authoritative.

Sanity self-check: ``shiaufan``/``stucki`` and ``sierra``/``sierralite``
must land in shared groups, else the metric is broken (exit 1).

Usage (from the repo root, offline, numpy + Pillow only)::

    C:\\venvs\\dev\\Scripts\\python.exe tools/measure/measure_redundancy.py > docs/research/dither-redundancy.md
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(ROOT))

from app.dither import METHODS, _srgb_to_linear, apply_method  # noqa: E402
from app.palettes import PALETTES  # noqa: E402

SIZE = 512
SIGMA = 1.5
THRESHOLD = 128.0
SEED_A = 0x5EED
SEED_B = 0x5EED + 1
PALETTE_NAMES = ("BW", "SLIME")


def _palette(name: str) -> list[tuple[int, int, int]] | None:
    if name == "BW":
        return None
    return [tuple(int(v) for v in col) for col in PALETTES[name]]


def make_gradient(size: int = SIZE) -> Image.Image:
    row = np.linspace(0, 255, size, dtype=np.float32)
    gray = np.tile(row, (size, 1)).astype(np.uint8)
    return Image.fromarray(np.stack([gray, gray, gray], axis=-1), mode="RGB")


def make_text(size: int = SIZE) -> Image.Image:
    img = Image.new("RGB", (size, size), (255, 255, 255))
    draw = ImageDraw.Draw(img)
    for i in range(16):
        y = 12 + i * 30
        draw.rectangle([12, y, size - 12, y + 14], outline=(0, 0, 0), width=1)
        draw.text((18, y + 1), "TRAKKART dither %02d Agjqy R@" % i, fill=(0, 0, 0))
    draw.rectangle([12, 12, size - 12, size - 12], outline=(0, 0, 0), width=2)
    draw.line([0, 0, size, size], fill=(0, 0, 0), width=1)
    return img


def make_noise(seed: int, size: int = SIZE) -> Image.Image:
    rng = np.random.default_rng(int(seed))
    arr = rng.integers(0, 256, (size, size, 3)).astype(np.uint8)
    return Image.fromarray(arr, mode="RGB")


def _gauss_kernel(sigma: float = SIGMA) -> np.ndarray:
    radius = int(3.0 * float(sigma))
    xs = np.arange(-radius, radius + 1, dtype=np.float64)
    kernel = np.exp(-0.5 * (xs / float(sigma)) ** 2)
    return kernel / kernel.sum()


def blur(arr: np.ndarray, sigma: float = SIGMA) -> np.ndarray:
    """Separable gaussian blur, float64 HxWx3, edge-clamped (numpy only)."""
    kernel = _gauss_kernel(sigma)
    radius = len(kernel) // 2
    h, w, _ = arr.shape
    tmp = np.zeros_like(arr)
    padded = np.pad(arr, ((0, 0), (radius, radius), (0, 0)), mode="edge")
    for i, weight in enumerate(kernel):
        tmp += float(weight) * padded[:, i:i + w, :]
    out = np.zeros_like(arr)
    padded = np.pad(tmp, ((radius, radius), (0, 0), (0, 0)), mode="edge")
    for i, weight in enumerate(kernel):
        out += float(weight) * padded[i:i + h, :, :]
    return out


def linearize(img: Image.Image) -> np.ndarray:
    """sRGB render -> linearized float64 array (exact EOTF via repo helper)."""
    arr = np.asarray(img.convert("RGB"), dtype=np.float32)
    return _srgb_to_linear(arr).astype(np.float64)


def feature(img: Image.Image) -> np.ndarray:
    """Blurred-linear perceptual feature used by the distance."""
    return blur(linearize(img))


def mse(a: np.ndarray, b: np.ndarray) -> float:
    diff = a - b
    return float(np.mean(diff * diff))


def render(method: str, img: Image.Image, palette: list | None) -> Image.Image:
    return apply_method(img, method=method, palette=palette,
                        pixel_size=1, serpentine=False, threshold=THRESHOLD)


def group_of(groups: list[list[str]], method: str) -> int:
    for i, group in enumerate(groups):
        if method in group:
            return i
    return -1


def main() -> int:
    engines = list(METHODS)
    palettes = {name: _palette(name) for name in PALETTE_NAMES}
    images = {
        "gradient": make_gradient(),
        "text": make_text(),
        "noiseA": make_noise(SEED_A),
    }
    noise_b = make_noise(SEED_B)
    configs = [(iname, pname) for iname in images for pname in PALETTE_NAMES]

    # Per-config distance accumulation: render all engines, blur once each,
    # accumulate pairwise MSE. Peak ~500MB at 512px (stack + one delta).
    n = len(engines)
    total = np.zeros((n, n), dtype=np.float64)
    shift_sums = np.zeros(n, dtype=np.float64)
    for iname, pname in configs:
        palette = palettes[pname]
        feats = [feature(render(m, images[iname], palette)) for m in engines]
        stack = np.stack(feats)  # (n, H, W, C)
        for i in range(n):
            delta = stack[i] - stack
            total[i] += np.einsum("hwck,hwck->h", delta, delta) / float(stack[i].size)
        # Shift term: each engine vs its own 1px roll (roll the render, then feature).
        for i in range(n):
            out = render(engines[i], images[iname], palette)
            shifted = Image.fromarray(np.roll(np.asarray(out), shift=1, axis=(0, 1)), mode="RGB")
            shift_sums[i] += mse(feats[i], feature(shifted))
    total /= float(len(configs))
    dist = total

    # Seed floor: raw-image distance between the two fixed noise seeds.
    seed_floor = mse(feature(images["noiseA"]), feature(noise_b))
    shift_means = shift_sums / float(len(configs))
    shift_floor = float(np.median(shift_means))
    shift_max = float(np.max(shift_means))
    floor = max(shift_floor, seed_floor)

    # Single-link agglomerative grouping below the floor (numpy argmin loops).
    clusters: list[set[int]] = [{i} for i in range(n)]
    while len(clusters) > 1:
        best = np.inf
        best_pair: tuple[int, int] | None = None
        for a in range(len(clusters)):
            members_a = sorted(clusters[a])
            for b in range(a + 1, len(clusters)):
                members_b = sorted(clusters[b])
                sub = dist[np.ix_(members_a, members_b)]
                gap = float(np.min(sub))
                if gap < best:
                    best = gap
                    best_pair = (a, b)
        if best_pair is None or best >= floor:
            break
        a, b = best_pair
        clusters[a] = clusters[a] | clusters[b]
        del clusters[b]

    groups = [sorted(engines[i] for i in sorted(c)) for c in clusters]
    groups.sort(key=lambda g: (-len(g), g[0]))

    # Sanity self-check: known-duplicate pairs must share a group.
    problems = []
    for first, second in (("shiaufan", "stucki"), ("sierra", "sierralite")):
        if group_of(groups, first) != group_of(groups, second):
            problems.append("%s/%s split across groups" % (first, second))

    masked = np.where(np.eye(n, dtype=bool), np.inf, dist)
    closest = float(np.min(masked))
    print("# Dither engine redundancy matrix")
    print("")
    print("Offline measuring tool: `tools/measure/measure_redundancy.py` (numpy + Pillow only).")
    print("Config: 3 synthetic %dpx images (gradient, ImageDraw text, fixed-seed noise)" % SIZE)
    print("x 2 canonical palettes (BW, SLIME); `pixel_size=1`, `serpentine=False`.")
    print("Distance `d(a,b) = MSE(blur(sigma=%.1f, linear(a)), blur(sigma=%.1f, linear(b)))`" % (SIGMA, SIGMA))
    print("averaged over the %d renders per engine; linearize = exact sRGB EOTF" % len(configs))
    print("(`app.dither._srgb_to_linear`), blur = separable gaussian (repo has no helper).")
    print("")
    print("## Floor")
    print("")
    print("- shift term `median_m(mean_cfg(d(m, shift1px(m))))` = %.4f" % shift_floor)
    print("  (max over engines = %.4f, dominated by 1px-period maps" % shift_max)
    print("  `columns`/`lines`/`pattern`/`diag`; median used, see header)")
    print("- seed term `d(seedA, seedB)` (raw noise images) = %.4f" % seed_floor)
    print("- floor = max(...) = %.4f; closest engine pair = %.4f" % (floor, closest))
    print("- engines: %d, groups below floor: %d" % (n, len(groups)))
    print("")
    print("## Groups (one per line)")
    print("")
    for i, group in enumerate(groups, 1):
        print("- Group %02d (%d engines): %s" % (i, len(group), ", ".join(group)))
    print("")
    print("## Alias / hide proposal for the owner")
    print("")
    print("Reading guide: the blur (sigma=%.1f) makes every tone-faithful engine look" % SIGMA)
    print("alike, so Group 01 is tone-equivalence, NOT a hide list. Do not remove")
    print("engines on its basis alone: `bayer4` vs `floyd` vs `hilbert` are visibly")
    print("different at full resolution. Only the near-identical pairs below (d < 1.0,")
    print("i.e. byte-identical or per-pixel-equal renders) are alias/hide candidates.")
    print("")
    pairs = []
    for a in range(n):
        for b in range(a + 1, n):
            if dist[a, b] < 1.0:
                pairs.append((float(dist[a, b]), engines[a], engines[b]))
    pairs.sort()
    if pairs:
        for value, first, second in pairs:
            print("- hide/alias `%s` -> `%s` (d = %.4f)." % (second, first, value))
    else:
        print("- No near-identical pairs: nothing to alias or hide.")
    print("")
    print("Multi-engine blur groups are informational only (shared tone behavior).")
    for i, group in enumerate(groups, 1):
        if len(group) == 1:
            continue
        print("- Group %02d shares tone behavior: %s." % (i, ", ".join(group)))
    print("")
    print("## Sanity")
    print("")
    if problems:
        for problem in problems:
            print("- FAIL: %s" % problem)
    else:
        print("- PASS: `shiaufan`/`stucki` share a group; `sierra`/`sierralite` share a group.")
    if problems:
        print("", file=sys.stderr)
        print("SANITY FAILED: %s (fix the metric, not the engines)." % "; ".join(problems), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
