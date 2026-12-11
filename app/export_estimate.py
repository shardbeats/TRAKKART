"""TRAKKART export plan: selection, options, filenames and estimates.

SPLIT Task K group module: verbatim group moved out of ``app/exporter.py``
(``ExportSelection``/``ExportOptions``, ``bundle_filenames``,
``_unique_base``, ``_estimate_bytes``, ``_main_dims``, ``plan_export``).

Name note: called ``export_estimate`` and NOT ``export_plan`` because
``app/ui/export_plan.py`` already owns the export-dialog plan UI; this
module owns the pure plan/estimate math (no Qt), so a second
``export_plan`` at ``app/`` level would confuse the two.
No behavior change; ``app/exporter.py`` stays as a pure re-export facade.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from PIL import Image

from app.canvas import CUSTOM_RATIO, MAX_DIM, MIN_DIM, RATIOS, doc_dimensions
from app.export_names import (
    EXPORT_FORMATS, MAX_SIDE, MIN_SIDE, OVERWRITE_MODES, SUFFIXES,
    THUMB_LONG_SIDE, THUMB_SHORT_SIDE, _raster_name, sanitize_base,
)


def _raster_keys() -> tuple[str, ...]:
    return ("image", "thumb_1080p")


@dataclass
class ExportSelection:
    image: bool = False
    thumb_1080p: bool = False
    vector: bool = False
    anim: bool = False
    metadata: bool = False
    black_vector: bool = False  # v1.3: modifier (not a file)

    def keys(self) -> list[str]:
        return [k for k in ("image", "thumb_1080p", "vector", "anim", "metadata")
                if getattr(self, k)]


@dataclass
class ExportOptions:
    base: str = "trakkart_cover"
    selection: ExportSelection = field(default_factory=ExportSelection)
    overwrite: str = "overwrite"  # overwrite | skip | rename
    size: int = 3000  # long side px of the main image
    format: str = "png"  # png | jpg | webp
    quality: int = 90  # jpg/webp only, 1-100
    dpi: int = 300  # resolution tags (print) + metadata + separations, 72-600
    icc: bool = False  # embed sRGB profile (PNG/JPG/WebP/TIFF); OFF = byte-identical

    def __post_init__(self) -> None:
        self.base = sanitize_base(self.base)
        if self.overwrite not in OVERWRITE_MODES:
            raise ValueError(f"overwrite must be {OVERWRITE_MODES}: {self.overwrite!r}")
        if not MIN_SIDE <= int(self.size) <= MAX_SIDE:
            raise ValueError(f"size out of {MIN_SIDE}-{MAX_SIDE}: {self.size}")
        if str(self.format) not in EXPORT_FORMATS:
            raise ValueError(f"format must be {EXPORT_FORMATS}: {self.format!r}")
        if not 1 <= int(self.quality) <= 100:
            raise ValueError(f"quality out of 1-100: {self.quality}")
        if not 72 <= int(self.dpi) <= 600:
            raise ValueError(f"dpi out of 72-600: {self.dpi}")
        self.size = int(self.size)
        self.quality = int(self.quality)
        self.icc = bool(self.icc)
        self.dpi = int(self.dpi)
        self.format = str(self.format)


def bundle_filenames(
    options: ExportOptions,
    has_vector: bool = False,
    has_gif: bool = False,
) -> dict[str, str]:
    """{key: filename} of the set, without writing. For skip/rename and batch."""
    names: dict[str, str] = {}
    for key in options.selection.keys():
        if key == "vector" and not has_vector:
            continue
        if key == "anim" and not has_gif:
            continue
        if key in _raster_keys():
            names[key] = _raster_name(options.base, key, options.format)
        else:
            names[key] = f"{options.base}{SUFFIXES[key]}"
    return names


def _unique_base(out_dir: Path, base: str, filenames: list[str]) -> str:
    """rename: base -> base_2, _3… until the set is free (atomic per base)."""
    if not any((out_dir / f).exists() for f in filenames):
        return base
    i = 2
    while True:
        cand = f"{base}_{i}"
        # Names derive from the base: re-suffix with the candidate.
        remapped = [f.replace(base, cand, 1) for f in filenames]
        if not any((out_dir / f).exists() for f in remapped):
            return cand
        i += 1


def _estimate_bytes(key: str, w: int, h: int, fmt: str, quality: int, extra: dict | None = None) -> int:
    """Rough estimate (~) for the dialog preview."""
    extra = extra or {}
    if key in _raster_keys():
        bpp = {"png": 0.35, "jpg": 0.05 + 0.002 * quality, "webp": 0.04 + 0.001 * quality}[fmt]
        return int(w * h * bpp)
    if key == "vector":
        cols, rows = extra.get("vector_cells", (0, 0))
        from app.vector import estimate_bytes

        return estimate_bytes(cols, rows)
    if key == "anim":
        from app.anim.plan import estimate_gif_compressed

        # Binding ruling R2: .get() so the plan line works before/after the
        # dialog wiring and for callers that never set the key (CLI/MCP).
        preset = extra.get("gif_compress", "off")
        n = max(1, int(extra.get("gif_frames", 1)))
        t = extra.get("gif_trans", None)
        f = extra.get("gif_forms", None)
        if t is None or f is None:
            return estimate_gif_compressed(n, w, h, 0, preset)
        # R8 hold-collapse aware: transitions full cost + 1 frame per form.
        return estimate_gif_compressed(int(t), w, h, int(f), preset)
    if key == "metadata":
        return 2048
    return 0


def _main_dims(meta: dict | None, size: int) -> tuple[int, int]:
    """Document dims for a meta dict: thin wrapper over doc_dimensions.

    Rounding untouched (doc_dimensions owns it; legacy 9:16 stays 1688x3000).
    Unknown ratios keep the legacy (size, size) fallback unclamped; custom
    with degenerate canvas keeps the legacy square-long-side fallback.
    """
    meta = meta or {}
    ratio = meta.get("ratio", "1:1")
    c = meta.get("canvas") or {}
    try:
        cw, ch = int(c.get("w", 0) or 0), int(c.get("h", 0) or 0)
    except (TypeError, ValueError):
        cw, ch = 0, 0
    if ratio == CUSTOM_RATIO:
        if MIN_DIM <= cw <= MAX_DIM and MIN_DIM <= ch <= MAX_DIM:
            return (cw, ch)
        s = max(MIN_DIM, min(MAX_DIM, int(size)))  # degenerate: square long side
        return (s, s)
    if ratio not in RATIOS:
        return (int(size), int(size))
    return doc_dimensions(ratio, int(size), cw, ch)


def plan_export(
    img: Image.Image,
    options: ExportOptions,
    meta: dict | None = None,
    has_vector: bool = False,
    has_gif: bool = False,
    extra: dict | None = None,
) -> list[tuple[str, str, int]]:
    """[(key, filename, ~bytes)] without writing anything. What you see is what ships."""
    main_w, main_h = _main_dims(meta, options.size)
    # The writer upscales anim frames to the document (_fit_anim_to_doc),
    # so the ~MB estimate uses the doc dims it will actually ship.
    dims = {"image": (main_w, main_h), "thumb_1080p": (THUMB_LONG_SIDE, THUMB_SHORT_SIDE),
            "anim": (main_w, main_h),
            "vector": (0, 0), "metadata": (0, 0)}
    plan: list[tuple[str, str, int]] = []
    for key, fname in bundle_filenames(options, has_vector, has_gif).items():
        w, h = dims[key]
        plan.append((key, fname, _estimate_bytes(key, w, h, options.format, options.quality, extra)))
    return plan
