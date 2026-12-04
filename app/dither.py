"""TRAKKART dither engine (GPL-3.0-only).

Ordered: bayer2/4/8/16, halftone/cluster/pattern/checker/ign/cross/bluenoise
(own maps or standard math). Error-diffusion: floyd/atkinson/burkes/sierra/
jjn/stucki/stevenson/shiaufan/filterlite/sierralite/sierra3/ostromoukhov/dizzy
via app/kernels.py (+ serpentine scan toggle for all ED kernels).
Hilbert: error diffusion along a space-filling curve (Riemersma-style).

Numpy + Pillow only. No numba, no opencv, no GPU.
"""

from __future__ import annotations

import numpy as np
from PIL import Image

from app.adjust import Adjust, apply_adjust
from app.kernels import COEFFS, ED_METHODS, run_kernel

from app.ordered_maps import ANALYTIC_SCREENS, threshold_bias


ORDERED_MAPS = ("bayer4", "bayer8", "bayer16", "bayer32", "bayer2", "halftone", "cluster",
                "pattern", "cross", "bluenoise", "checker", "ign",
                "lines", "columns", "diag", "grid",
                "white_noise", "blocks", "scan_bayer", "wave_map", "motif")

GLITCH_DITHER = ("white_noise", "blocks", "scan_bayer", "wave_map")
SPECIAL_RENDER = ("cmyk", "ascii", "edges")


def _srgb_to_linear(arr: np.ndarray) -> np.ndarray:
    """sRGB (0..255) -> luz lineal (0..255), float32 (EOTF sRGB exacta)."""
    c = np.asarray(arr, dtype=np.float32) / 255.0
    lin = np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)
    return (lin * 255.0).astype(np.float32)


def _linear_to_srgb(arr: np.ndarray) -> np.ndarray:
    """Luz lineal (0..255) -> sRGB (0..255), float32 (inversa exacta)."""
    c = np.asarray(arr, dtype=np.float32) / 255.0
    srgb = np.where(c <= 0.0031308, c * 12.92, 1.055 * np.power(c, 1.0 / 2.4) - 0.055)
    return (srgb * 255.0).astype(np.float32)


def _linearize_image(img: Image.Image) -> Image.Image:
    """Pasa una imagen sRGB a luz lineal (uint8, con redondeo)."""
    arr = np.asarray(img.convert("RGB"), dtype=np.float32)
    lin = np.clip(np.rint(_srgb_to_linear(arr)), 0, 255).astype(np.uint8)
    return Image.fromarray(lin, mode="RGB")


def _linearize_palette(palette: list[tuple] | None) -> list[tuple] | None:
    """Pasa una paleta sRGB a luz lineal (None -> None)."""
    if palette is None:
        return None
    out = []
    for col in palette:
        lin = np.clip(np.rint(_srgb_to_linear(np.asarray(col, dtype=np.float32))), 0, 255)
        out.append(tuple(int(v) for v in lin))
    return out


def _delinearize_image(img: Image.Image) -> Image.Image:
    """Devuelve una imagen en luz lineal a sRGB (uint8, con redondeo)."""
    arr = np.asarray(img.convert("RGB"), dtype=np.float32)
    back = np.clip(np.rint(_linear_to_srgb(arr)), 0, 255).astype(np.uint8)
    return Image.fromarray(back, mode="RGB")


def _nearest_palette(lum_or_rgb: np.ndarray, palette: list[tuple]) -> np.ndarray:
    """Map each pixel to the closest color (euclidean RGB).

    In 50k px chunks: the previous version materialized an (N,P,3)
    float32 at once -> 3000x3000 with 4 colors = ~1GB and OOM.
    """
    pal = np.asarray(palette, dtype=np.float32)  # (P, 3)
    flat = lum_or_rgb.reshape(-1, 3).astype(np.float32)
    out = np.empty_like(flat, dtype=np.uint8)
    chunk = 50_000
    for i in range(0, flat.shape[0], chunk):
        block = flat[i:i + chunk]
        # (C, P) distances without sqrt
        diff = block[:, None, :] - pal[None, :, :]
        idx = np.argmin(np.einsum("cpd,cpd->cp", diff, diff), axis=1)
        out[i:i + chunk] = pal[idx]
    return out.reshape(lum_or_rgb.shape).astype(np.uint8)


def ordered(
    img: Image.Image,
    palette: list[tuple] | None = None,
    map_name: str = "bayer4",
    threshold: float = 128.0,
    pixel_size: int = 1,
    adjust: Adjust | dict | None = None,
    phase: int = 0,
    motif: dict | None = None,
    screen_angle: float | None = None,
    warp: str | None = None,
) -> Image.Image:
    """Generic ordered dither. phase rotates the matrix (for animation)."""
    base = apply_adjust(img.convert("RGB"), adjust)
    if pixel_size > 1:
        sw = max(1, base.width // pixel_size)
        sh = max(1, base.height // pixel_size)
        base = base.resize((sw, sh), Image.NEAREST)

    arr = np.array(base, dtype=np.float32)
    h, w = arr.shape[:2]
    bias = threshold_bias(
        map_name if map_name in ORDERED_MAPS else "bayer4",
        h, w, threshold, phase, motif=motif, screen_angle=screen_angle,
        warp=warp,
    )

    if palette is None:
        lum = arr.mean(axis=2)
        out = np.where(lum + bias > float(threshold), 255, 0).astype(np.uint8)
        res = Image.fromarray(out, mode="L").convert("RGB")
    else:
        noisy = np.clip(arr + bias[:, :, None], 0, 255)
        res = Image.fromarray(_nearest_palette(noisy, palette), mode="RGB")

    if pixel_size > 1:
        res = res.resize((res.width * pixel_size, res.height * pixel_size), Image.NEAREST)
    return res


def ordered_bayer(
    img: Image.Image,
    palette: list[tuple] | None = None,
    matrix: str = "4x4",
    threshold: float = 128.0,
    pixel_size: int = 1,
    adjust: Adjust | dict | None = None,
) -> Image.Image:
    """Compat: Bayer 4x4/8x8. Use ordered() for newer maps."""
    name = "bayer8" if matrix == "8x8" else "bayer4"
    return ordered(img, palette=palette, map_name=name, threshold=threshold, pixel_size=pixel_size, adjust=adjust)


def error_diffusion(
    img: Image.Image,
    kernel: str = "floyd",
    palette: list[tuple] | None = None,
    threshold: float = 128.0,
    pixel_size: int = 1,
    adjust: Adjust | dict | None = None,
    backend: str = "auto",
    serpentine: bool = False,
) -> Image.Image:
    """Generic error diffusion (floyd/atkinson/burkes/sierra/jjn/stucki/stevenson + more)."""
    if kernel not in COEFFS:
        kernel = "floyd"
    base = apply_adjust(img.convert("RGB"), adjust)
    if pixel_size > 1:
        sw = max(1, base.width // pixel_size)
        sh = max(1, base.height // pixel_size)
        base = base.resize((sw, sh), Image.NEAREST)
    res = run_kernel(base, kernel, palette, float(threshold), backend=backend,
                     serpentine=serpentine)
    if pixel_size > 1:
        res = res.resize((res.width * pixel_size, res.height * pixel_size), Image.NEAREST)
    return res


def hilbert_diffusion(
    img: Image.Image,
    palette: list[tuple] | None = None,
    threshold: float = 128.0,
    pixel_size: int = 1,
    adjust: Adjust | dict | None = None,
) -> Image.Image:
    """Hilbert-ordered error diffusion (Riemersma-style, no sweep streaks)."""
    from app.kernels import diffuse_hilbert

    base = apply_adjust(img.convert("RGB"), adjust)
    if pixel_size > 1:
        sw = max(1, base.width // pixel_size)
        sh = max(1, base.height // pixel_size)
        base = base.resize((sw, sh), Image.NEAREST)
    if palette is None:
        lum = np.array(base.convert("L"), dtype=np.float32)
        out = diffuse_hilbert(lum, None, threshold=float(threshold))
        res = Image.fromarray(out, mode="L").convert("RGB")
    else:
        arr = np.array(base, dtype=np.float32)
        res = Image.fromarray(
            diffuse_hilbert(arr, palette, threshold=float(threshold)), mode="RGB")
    if pixel_size > 1:
        res = res.resize((res.width * pixel_size, res.height * pixel_size), Image.NEAREST)
    return res


def floyd_steinberg(
    img: Image.Image,
    palette: list[tuple] | None = None,
    threshold: float = 128.0,
    pixel_size: int = 1,
    adjust: Adjust | dict | None = None,
) -> Image.Image:
    """Compat: Floyd-Steinberg (delegates to the generic engine, same output)."""
    return error_diffusion(img, kernel="floyd", palette=palette, threshold=threshold, pixel_size=pixel_size, adjust=adjust)


def edges_dither(
    img: Image.Image,
    palette: list[tuple] | None = None,
    threshold: float = 128.0,
    pixel_size: int = 1,
    adjust: Adjust | dict | None = None,
    phase: int = 0,
) -> Image.Image:
    """Edge-detect + bayer overlay (special): dithered contours over base."""
    from PIL import ImageFilter

    base = apply_adjust(img.convert("RGB"), adjust)
    if pixel_size > 1:
        sw = max(1, base.width // pixel_size)
        sh = max(1, base.height // pixel_size)
        base = base.resize((sw, sh), Image.NEAREST)
    edge = base.convert("L").filter(ImageFilter.FIND_EDGES)
    edge_arr = np.asarray(edge, dtype=np.float32)
    lum = np.array(base.convert("L"), dtype=np.float32)
    h, w = lum.shape
    bias = threshold_bias("bayer8", h, w, threshold, phase)
    dith = np.where(lum + bias > float(threshold), 255.0, 0.0)
    ink = np.clip(edge_arr * 1.5, 0, 255)
    out_lum = np.clip(dith * 0.55 + (255.0 - ink) * 0.45, 0, 255)
    if palette is None:
        res = Image.fromarray(np.where(out_lum > float(threshold), 255, 0).astype(np.uint8),
                              mode="L").convert("RGB")
    else:
        gray3 = np.stack([out_lum, out_lum, out_lum], axis=-1)
        res = Image.fromarray(_nearest_palette(gray3, palette), mode="RGB")
    if pixel_size > 1:
        res = res.resize((res.width * pixel_size, res.height * pixel_size), Image.NEAREST)
    return res


METHODS = (
    "bayer2", "bayer4", "bayer8", "bayer16", "bayer32",
    "halftone", "cluster", "pattern", "cross", "bluenoise",
    "checker", "ign", "lines", "columns", "diag", "grid",
    "white_noise", "blocks", "scan_bayer", "wave_map", "motif",
    "floyd", "atkinson", "burkes", "sierra", "jjn", "stucki", "stevenson",
    "shiaufan", "filterlite", "sierralite", "sierra3",
    "ostromoukhov", "dizzy", "stencil", "riso", "warp_lines",
    "hilbert",
    "cmyk", "ascii", "edges",
)

# Literal-duplicate engines: identical COEFFS tables render byte-identical
# pixels, so the aliases resolve at the load boundary (Preset.from_dict)
# and never appear in the UI. Render code keeps accepting them.
# (redundancy matrix: docs/research/dither-redundancy.md — diag == pattern
# at d = 0.0000 with pattern canonical; lines/columns stayed singleton
# groups, so no lines-merge, only this plain alias.)
METHOD_ALIASES = {"shiaufan": "stucki", "sierra": "sierralite", "diag": "pattern"}


def canonical(method: str) -> str:
    """Map an aliased engine id to its canonical engine (passthrough else)."""
    return METHOD_ALIASES.get(str(method), str(method))


def alias_note(raw: str | object, canon: str | object) -> str | None:
    """Rename note for an aliased engine id (None when nothing renamed)."""
    r, c = str(raw), str(canon)
    return f"{r} is now {c}" if r != c else None


VISIBLE_METHODS = tuple(m for m in METHODS if m not in METHOD_ALIASES)


# Serpentine ON by default (E2 spectral experiment,
# docs/research/dither-e2-serpentine.md): the pre-registered 70% rule
# (mean ON-anisotropy < 70% of mean OFF-anisotropy per ED method) added
# no winner, so only the Task 2 floyd default survives. The Task 2
# touched-flag rule in app/ui/panels/document.py reads this set.
SERP_DEFAULT_ON = frozenset({"floyd"})


def predither_grain_active(grain: float, grain_shadows: float) -> bool:
    """Pre-dither grain runs iff amount > 0 and tone != 0 (single stage).

    Shared guard: `apply_method`'s weighted block, the post-stack grain
    skip and the stage-cache key all read this (never duplicate it).
    """
    try:
        return float(grain) > 0 and float(grain_shadows) != 0.0
    except (TypeError, ValueError):
        return False


def _detail_unsharp(base: Image.Image, amount: float, pixel_size: int) -> Image.Image:
    """Luma unsharp mask (detail): mask = L - blur(L), added equally to RGB.

    The repo has no shared blur helper (warplines notes the same), so the
    small-radius luma blur uses Pillow GaussianBlur inline (sigma follows
    the dither cell: detail sharpens per-cell edges at any pixel_size).
    """
    from PIL import ImageFilter

    sigma = 0.8 + 0.6 * max(1, int(pixel_size or 1))
    arr = np.asarray(base.convert("RGB"), dtype=np.float32)
    lum = 0.299 * arr[..., 0] + 0.587 * arr[..., 1] + 0.114 * arr[..., 2]
    blurred = np.asarray(
        Image.fromarray(np.clip(lum, 0, 255).astype(np.uint8), mode="L").filter(
            ImageFilter.GaussianBlur(radius=float(sigma))),
        dtype=np.float32)
    mask = lum - blurred
    return Image.fromarray(
        np.clip(arr + float(amount) * mask[..., None], 0, 255).astype(np.uint8))


def _tone_weighted_grain(base: Image.Image, amount: float, seed: int,
                         shadows: float) -> Image.Image:
    """Pre-dither grain with tone weighting (`grain_shadows`).

    `shadows` in [-1, 1] (clipped): per-pixel amplitude scale
    `w(L) = max(0, 1 + g * (1 - 2 * L))` with L = luma 0..1 of `base`
    (the adjusted canvas). `shadows == 0` never reaches here: the caller
    skips the block entirely so legacy bytes are untouched.
    """
    g = max(-1.0, min(1.0, float(shadows)))
    if g == 0.0 or float(amount) <= 0:
        return base
    arr = np.asarray(base.convert("RGB"), dtype=np.float32)
    lum = (0.299 * arr[..., 0] + 0.587 * arr[..., 1] + 0.114 * arr[..., 2]) / 255.0
    w = np.maximum(0.0, 1.0 + g * (1.0 - 2.0 * lum)).astype(np.float32)
    rng = np.random.default_rng(int(seed))
    noise = rng.uniform(-float(amount), float(amount), arr.shape).astype(np.float32)
    return Image.fromarray(np.clip(arr + noise * w[..., None], 0, 255).astype(np.uint8))


def apply_method(
    img: Image.Image,
    method: str = "bayer4",
    palette: list[tuple] | None = None,
    threshold: float = 128.0,
    pixel_size: int = 1,
    adjust: Adjust | dict | None = None,
    phase: int = 0,
    motif: dict | None = None,
    ascii: dict | None = None,
    stencil: dict | None = None,
    riso: dict | None = None,
    warp: dict | str | None = None,
    serpentine: bool = False,
    rosette: str = "standard",
    lpi: int = 0,
    dpi: int = 300,
    linear_light: bool = False,
    grain: float = 0.0,
    grain_seed: int = 0x7A4B,
    grain_shadows: float = 0.0,
    detail: float = 0.0,
    screen_angle: float | None = None,
) -> Image.Image:
    if linear_light and (method in ED_METHODS or method in ORDERED_MAPS or method in ("hilbert", "stencil", "warp_lines")):
        # Opt-in wrapper: linearize image + palette + threshold, existing
        # engine with the same args, de-linearize the output.
        # cmyk/ascii/edges excluded (the flag is ignored in them).
        lin_img = _linearize_image(img)
        lin_pal = _linearize_palette(palette)
        thr = float(np.clip(float(threshold), 0.0, 255.0))
        thr_lin = float(_srgb_to_linear(np.array([thr], dtype=np.float32))[0])
        res = apply_method(
            lin_img, method=method, palette=lin_pal, threshold=thr_lin,
            pixel_size=pixel_size, adjust=adjust, phase=phase, motif=motif,
            ascii=ascii, stencil=stencil, riso=riso, warp=warp, serpentine=serpentine, rosette=rosette, lpi=lpi,
            dpi=dpi, linear_light=False,
            grain=grain, grain_seed=grain_seed, grain_shadows=grain_shadows,
            detail=detail, screen_angle=screen_angle,
        )
        return _delinearize_image(res)
    if float(detail or 0.0) > 0:
        # Detail luma-unsharp on the adjusted canvas, before the grain
        # block below and every engine: equal RGB add, final clip.
        # 0.0 skips the block entirely (legacy bytes, no blur cost).
        img = _detail_unsharp(apply_adjust(img.convert("RGB"), adjust),
                              float(detail), pixel_size)
        adjust = None
    if predither_grain_active(grain, grain_shadows):
        # Pre-dither tone-weighted grain on the adjusted canvas (single
        # application point for every engine: adjust runs once here, the
        # dispatch below receives adjust=None). g == 0 skips the block
        # entirely (legacy bytes, no RNG draw).
        img = _tone_weighted_grain(apply_adjust(img.convert("RGB"), adjust),
                                   grain, grain_seed, grain_shadows)
        adjust = None
    if method in ED_METHODS:
        return error_diffusion(img, kernel=method, palette=palette, threshold=threshold, pixel_size=pixel_size, adjust=adjust, serpentine=serpentine)
    if method == "cmyk":
        from app.cmyk import cmyk_halftone

        # CMYK ignores the palette by design (print ink); threshold = dot gain.
        base = apply_adjust(img.convert("RGB"), adjust)
        return cmyk_halftone(base, threshold=float(threshold), phase=int(phase),
                             pixel_size=int(pixel_size), rosette=str(rosette or "standard"),
                             lpi=int(lpi or 0), dpi=int(dpi or 300))
    if method == "ascii":
        from app.ascii import ascii_render

        base = apply_adjust(img.convert("RGB"), adjust)
        return ascii_render(base, palette=palette, threshold=float(threshold),
                            pixel_size=int(pixel_size), phase=int(phase),
                            config=ascii)
    if method == "stencil":
        from app.stencil import stencil_render

        base = apply_adjust(img.convert("RGB"), adjust)
        return stencil_render(base, palette=palette, threshold=float(threshold),
                              pixel_size=int(pixel_size), phase=int(phase),
                              config=stencil)
    if method == "riso":
        from app.riso import riso_render

        base = apply_adjust(img.convert("RGB"), adjust)
        return riso_render(base, palette=palette, threshold=float(threshold),
                           pixel_size=int(pixel_size), phase=int(phase),
                           config=riso)
    if method == "warp_lines":
        from app.warplines import warp_lines_render

        base = apply_adjust(img.convert("RGB"), adjust)
        return warp_lines_render(base, palette=palette, threshold=float(threshold),
                                 pixel_size=int(pixel_size), phase=int(phase),
                                 config=warp if isinstance(warp, dict) else None)
    if method == "edges":
        return edges_dither(img, palette=palette, threshold=threshold,
                            pixel_size=pixel_size, adjust=adjust, phase=phase)
    if method in ORDERED_MAPS:
        # Analytic screens rotate their sampling grid; every other map
        # (Bayer/ED-compat ordered, function masks) silently ignores it.
        angled = screen_angle if method in ANALYTIC_SCREENS else None
        # scan_bayer/wave_map are bayer8 + warp preset internally (same bytes);
        # a str warp on bayer8 selects the same modifier directly. A dict warp
        # is warp_lines config and never reaches the ordered engine.
        warp_mod = warp if isinstance(warp, str) else None
        if method == "scan_bayer":
            method, warp_mod = "bayer8", "scan"
        elif method == "wave_map":
            method, warp_mod = "bayer8", "wave"
        return ordered(img, palette=palette, map_name=method, threshold=threshold, pixel_size=pixel_size, adjust=adjust, phase=phase, motif=motif, screen_angle=angled, warp=warp_mod)
    if method == "hilbert":
        return hilbert_diffusion(img, palette=palette, threshold=threshold, pixel_size=pixel_size, adjust=adjust)
    return ordered_bayer(img, palette=palette, matrix="4x4", threshold=threshold, pixel_size=pixel_size, adjust=adjust)
