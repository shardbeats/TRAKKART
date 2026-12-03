"""TRAKKART SVG vector (GPL-3.0-only). Logos and merch.

Re-render the pipeline to a cell grid WITHOUT post-fx (glow/grain/vignette
would generate thousands of tones) + brand. Each cell -> one <rect>,
with per-row RLE. No external dependencies: SVG is written by hand.
"""

from __future__ import annotations

from PIL import Image

from app.adjust import Adjust
from app.canvas import to_canvas
from app.dither import apply_method
from app.fx import apply_pre, replace_white
from app.pipeline import resolve_palette


def render_cells(
    img: Image.Image,
    cols: int,
    rows: int,
    method: str = "bayer4",
    palette_name: str = "SLIME",
    threshold: float = 128.0,
    adjust: Adjust | dict | None = None,
    ratio: str = "1:1",
    crop_mode: str = "cover",
    focus_x: float = 50.0,
    focus_y: float = 50.0,
    crop_zoom: float = 1.0,
    pre_blur: float = 0.0,
    pre_sharpen: int = 0,
    pre_hue: float = 0.0,
    pre_denoise: int = 0,
    pre_smooth: float = 0.0,
    replace_color: str = "",
    custom_palette: list | None = None,
    duotone_dark: str = "",
    duotone_light: str = "",
    duotone_mid: float = 50.0,
    posterize: int = 0,
    canvas_w: int = 0,
    canvas_h: int = 0,
) -> Image.Image:
    """Small raster (cols x rows) ready to vectorize."""
    canvas = to_canvas(img, ratio=ratio, mode=crop_mode, fx=focus_x, fy=focus_y,
                       zoom=crop_zoom, canvas_w=canvas_w, canvas_h=canvas_h)
    if pre_blur or pre_sharpen or pre_hue or pre_denoise or pre_smooth:
        canvas = apply_pre(canvas, blur=pre_blur, sharpen=pre_sharpen,
                           hue=pre_hue, denoise=pre_denoise, smooth=pre_smooth)
    if duotone_dark or duotone_light:
        from app.grade import gradient_map

        canvas = gradient_map(canvas, color_dark=duotone_dark,
                              color_light=duotone_light, mid=float(duotone_mid))
    if posterize:
        from app.grade import posterize as _posterize

        canvas = _posterize(canvas, levels=int(posterize))
    small = canvas.resize((max(1, int(cols)), max(1, int(rows))), Image.BICUBIC)
    pal, _ = resolve_palette(palette_name, custom_palette)
    dithered = apply_method(small, method=method, palette=pal,
                            threshold=float(threshold), pixel_size=1, adjust=adjust)
    if replace_color:
        dithered = replace_white(dithered, color=replace_color)
    return dithered


def estimate_cells(canvas_w: int, canvas_h: int, cell: int) -> tuple[int, int]:
    """Grid columns x rows for a canvas and cell size."""
    cell = max(1, int(cell))
    return max(1, canvas_w // cell), max(1, canvas_h // cell)


def capped_canvas_dims(canvas_w: int, canvas_h: int,
                       doc_w: int, doc_h: int) -> tuple[int, int]:
    """Working dims for the SVG grid: never vectorize past the document.

    Large sources (or contain's padded canvas) used to exceed the cell
    cap even when the exported document was small. Scale the grid canvas
    down uniformly to the document (small sources stay untouched).
    """
    cw, ch = max(1, int(canvas_w or 1)), max(1, int(canvas_h or 1))
    dw, dh = max(1, int(doc_w or 1)), max(1, int(doc_h or 1))
    s = min(1.0, dw / cw, dh / ch)
    if s >= 1.0:
        return cw, ch
    return max(1, round(cw * s)), max(1, round(ch * s))


def estimate_bytes(cols: int, rows: int) -> int:
    """Rough weight estimate (~60B per cell without RLE) to warn about huge SVGs."""
    return int(cols) * int(rows) * 60


def doc_vector_grid(img: Image.Image, preset, cell: int | None = None) -> tuple[int, int]:
    """SVG grid (cols, rows) for a source image: the single truth behind the
    triple clone (`vector_bundle`, `export_flow.estimate_vector_cells` and
    `mcp._vector_cells` all delegate here, so the dialog plan, the MCP
    estimate and the shipped SVG can never disagree).

    Rounding untouched: the doc comes from `doc_dimensions` (legacy 9:16
    stays 1688x3000). `cell` defaults to the preset's vector_cell; pass a
    clamped one when the renderer needs it.
    """
    from app.canvas import doc_dimensions, to_canvas

    cw = int(getattr(preset, "canvas_w", 0) or 0)
    ch = int(getattr(preset, "canvas_h", 0) or 0)
    canvas = to_canvas(img.convert("RGB"), ratio=preset.ratio, mode=preset.crop_mode,
                       fx=float(preset.focus_x), fy=float(preset.focus_y),
                       zoom=float(preset.crop_zoom), canvas_w=cw, canvas_h=ch)
    try:
        doc_w, doc_h = doc_dimensions(
            preset.ratio, int(preset.export_size or 3000), cw, ch)
    except (KeyError, ValueError):
        doc_w, doc_h = canvas.width, canvas.height
    if cell is None:
        cell = int(preset.vector_cell)
    gw, gh = capped_canvas_dims(canvas.width, canvas.height, doc_w, doc_h)
    return estimate_cells(gw, gh, cell)


def vector_bundle(img: Image.Image, preset) -> tuple[str, int, int]:
    """Build the SVG from a Preset. Returns (svg, cols, rows)."""
    from app.safety import check_vector_cells

    cell = max(4, min(16, int(preset.vector_cell)))
    cw, ch = int(getattr(preset, "canvas_w", 0) or 0), int(getattr(preset, "canvas_h", 0) or 0)
    cols, rows = doc_vector_grid(img, preset, cell=cell)
    check_vector_cells(cols, rows)  # block monstrous SVGs before rendering
    black = bool(getattr(preset, "vector_black", False))
    raster = render_cells(
        img, cols, rows,
        method=preset.method, palette_name=(preset.palette if not black else "BW"),
        threshold=float(preset.threshold), adjust=preset.adjust(),
        ratio=preset.ratio, crop_mode=preset.crop_mode,
        focus_x=float(preset.focus_x), focus_y=float(preset.focus_y),
        crop_zoom=float(preset.crop_zoom), canvas_w=cw, canvas_h=ch,
        pre_blur=float(preset.pre_blur), pre_sharpen=int(preset.pre_sharpen),
        pre_hue=float(preset.pre_hue), pre_denoise=int(preset.pre_denoise),
        pre_smooth=float(preset.pre_smooth),
        replace_color=(preset.replace_color if not black else ""),
        custom_palette=(preset.custom_palette if not black else None),
        duotone_dark=str(getattr(preset, "duotone_dark", "")),
        duotone_light=str(getattr(preset, "duotone_light", "")),
        duotone_mid=float(getattr(preset, "duotone_mid", 50.0)),
        posterize=int(getattr(preset, "posterize", 0)),
    )
    return raster_to_svg(raster, cell, ink_only=black), cols, rows


def raster_to_svg(
    raster: Image.Image,
    cell: int,
    background: tuple[int, int, int] | None = None,
    ink_only: bool = False,
) -> str:
    """Convert a grid-sized raster to SVG with per-row RLE, grouped per ink.

    One <g id="ink-RRGGBB"> layer per ink (first-appearance order), rects
    inside inherit the group fill (no per-rect fill). Display + separation
    reuse: toggle/extract a layer per spot ink. ink_only (v1.3
    black-vector): skips near-white cells (paper) so the SVG is black ink
    on transparent, ready for print (single ink-000000 layer).
    """
    rgb = raster.convert("RGB")
    w, h = rgb.size
    px = rgb.load()
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w * cell} {h * cell}" '
        f'width="{w * cell}" height="{h * cell}" shape-rendering="crispEdges">',
    ]
    if background is not None and not ink_only:
        r, g, b = background
        parts.append(f'<rect width="100%" height="100%" fill="#{r:02x}{g:02x}{b:02x}"/>')
    layers: dict[str, list[str]] = {}
    for y in range(h):
        x = 0
        while x < w:
            color = px[x, y]
            run = 1
            while x + run < w and px[x + run, y] == color:
                run += 1
            if ink_only and min(color) >= 250:
                x += run  # paper: transparent, no rect
                continue
            r, g, b = color
            if ink_only:
                r, g, b = (0, 0, 0)
            key = f"{r:02X}{g:02X}{b:02X}"
            layers.setdefault(key, []).append(
                f'<rect x="{x * cell}" y="{y * cell}" width="{run * cell}" '
                f'height="{cell}"/>'
            )
            x += run
    for key, rects in layers.items():
        parts.append(f'<g id="ink-{key}" fill="#{key.lower()}">{"".join(rects)}</g>')
    parts.append("</svg>")
    return "".join(parts)
