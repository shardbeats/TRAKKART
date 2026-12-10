"""TRAKKART export writers: raster, TIFF, bundle and legacy engines.

SPLIT Task K group module: verbatim group moved out of ``app/exporter.py``
(ICC blob, ``_save_raster``, ``save_tiff_still``/``estimate_tiff``,
``export_with_options``, thumb/raster/info/attach helpers, ``_write_bundle``,
legacy ``_write_legacy_bundle``/``export_bundle``).
Byte-identical output; ``app/exporter.py`` stays as a pure re-export facade.
"""

from __future__ import annotations

import json
import os
import tempfile
from dataclasses import replace
from datetime import datetime, timezone
from pathlib import Path

from PIL import Image, ImageFilter

from app import __version__
from app.canvas import CUSTOM_RATIO, RATIOS, doc_dimensions
from app.export_estimate import ExportOptions, _main_dims, _unique_base, bundle_filenames
from app.export_names import SUFFIXES, THUMB_LONG_SIDE, THUMB_SHORT_SIDE, _raster_name, sanitize_base


def save_tiff_still(img: Image.Image, path: str | Path, dpi: int = 300,
                    icc: bool = False) -> None:
    """Full-doc RGB TIFF: LZW compression + resolution tags.

    LZW keeps it lossless for stores that take TIFF; dither noise does
    not compress well, so the file stays heavy on purpose (honest).

    Delega en `_save_raster` (rama `tiff`): mismos bytes, escritura
    atomica tmp + `os.replace`. Con `icc=True` embebe el perfil sRGB.
    """
    dpi = max(72, min(600, int(dpi or 300)))
    _save_raster(img, Path(path), "tiff", 90, dpi, icc)


def estimate_tiff(w: int, h: int) -> int:
    """Rough weight (~): dither noise defeats LZW, ~1 byte/px."""
    return max(1, int(w)) * max(1, int(h))


_SRGB_ICC_BLOB: bytes | None = None
_SRGB_ICC_DONE = False


def _srgb_icc_bytes() -> bytes | None:
    """Blob del perfil sRGB generado offline (Pillow 13: 588 bytes).

    Cacheado a nivel de modulo y perezoso; nunca eleva: si no se
    puede generar (ImageCms roto), devuelve None y no se embebe.
    """
    global _SRGB_ICC_BLOB, _SRGB_ICC_DONE
    if _SRGB_ICC_DONE:
        return _SRGB_ICC_BLOB
    _SRGB_ICC_DONE = True
    try:
        from PIL import ImageCms

        profile = ImageCms.createProfile("sRGB")
        try:
            blob = ImageCms.core.profile_tobytes(profile)
        finally:
            try:
                profile.close()
            except AttributeError:
                pass
        _SRGB_ICC_BLOB = bytes(blob) if blob else None
    except Exception:
        _SRGB_ICC_BLOB = None
    return _SRGB_ICC_BLOB


def _save_raster(img: Image.Image, path: Path, fmt: str, quality: int,
                 dpi: int | None = None, icc: bool = False) -> None:
    """Guarda un raster de forma atomica: tmp en el mismo dir + `os.replace`.

    Un corte a mitad de escritura nunca deja el destino a medias: o
    sigue el fichero anterior o aparece el nuevo completo. En
    excepcion borra el tmp y re-eleva.

    Con `icc=True` embebe el perfil sRGB (`icc_profile`) en
    PNG/JPEG/WebP/TIFF. Con `icc=False` (default) los bytes son
    identicos a no pasar el flag.
    """
    path = Path(path)
    kw: dict = {}
    if dpi:
        kw["dpi"] = (int(dpi), int(dpi))  # PNG/JPEG/TIFF resolution tags
    if icc:
        blob = _srgb_icc_bytes()
        if blob:
            kw["icc_profile"] = blob
    fd, tmp = tempfile.mkstemp(dir=str(path.parent), prefix=".tmp_",
                               suffix=path.suffix)
    os.close(fd)
    try:
        if fmt == "png":
            img.save(tmp, "PNG", **kw)
        elif fmt == "jpg":
            img.convert("RGB").save(tmp, "JPEG", quality=int(quality), **kw)
        elif fmt == "webp":
            webp_kw = {}
            if "icc_profile" in kw:
                webp_kw["icc_profile"] = kw["icc_profile"]
            img.convert("RGB").save(tmp, "WebP", quality=int(quality), **webp_kw)
        elif fmt == "tiff":
            img.convert("RGB").save(tmp, "TIFF", compression="tiff_lzw", **kw)
        else:  # pragma: no cover - validado en ExportOptions
            raise ValueError(f"unsupported format: {fmt}")
        os.replace(tmp, path)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise


def resolve_out(path: str | Path, mode: str = "overwrite",
                suffix_fn=None) -> Path | None:
    """One overwrite policy for a single output path (shared).

    - ``"overwrite"`` (or anything else): return `path` unchanged.
    - ``"skip"``: return None when `path` exists (the caller records its
      skip key), else return `path`.
    - ``"rename"``: return `path` when free, else `suffix_fn(2)`,
      `suffix_fn(3)`, ... until free. `suffix_fn` maps the 1-based index
      to a candidate Path (first tried index is 2, matching the legacy
      `_2` naming); when omitted, `_2`, `_3`, ... go before the suffix.

    Replaces the per-format skip/rename loops in `export_full` (the
    bundle-level base rename in `export_with_options` stays: it is
    atomic per base, a different shape, single site).
    """
    path = Path(path)
    if mode == "skip" and path.exists():
        return None
    if mode != "rename" or not path.exists():
        return path
    if suffix_fn is None:
        suffix_fn = lambda i: path.with_name(  # noqa: E731
            f"{path.stem}_{i}{path.suffix}")
    i = 2
    while True:
        cand = Path(suffix_fn(i))
        if not cand.exists():
            return cand
        i += 1


def export_with_options(
    img: Image.Image,
    out_dir: str | Path,
    options: ExportOptions,
    meta: dict | None = None,
    vector_svg: str | None = None,
    gif_frames: list[Image.Image] | None = None,
    gif_fps: int = 8,
    gif_compress: str = "balanced",
    gif_target_mb: int | None = 10,
    notify: list | None = None,
) -> tuple[dict[str, Path], list[str]]:
    """Exports per options. Returns (written paths, keys skipped by skip)."""
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    names = bundle_filenames(options, has_vector=bool(vector_svg), has_gif=bool(gif_frames))
    keys = list(names)
    base = options.base
    if options.overwrite == "rename" and keys:
        base = _unique_base(out_dir, base, list(names.values()))
        names = bundle_filenames(replace(options, base=base),
                                 has_vector=bool(vector_svg), has_gif=bool(gif_frames))
        keys = list(names)
    if options.overwrite == "skip" and keys and all((out_dir / f).exists() for f in names.values()):
        return {}, keys  # nothing to do: everything exists
    return _write_bundle(img, out_dir, base, keys, options, meta, vector_svg, gif_frames, gif_fps,
                         gif_compress, gif_target_mb, notify), []


# ---------------------------------------------------------------------------
# Shared writers: the new scheme and the legacy one use the same art.
# Each writer is a thin recipe (names + dimensions); how it is written
# lives here exactly once. Byte-identical output to the previous version.
# ---------------------------------------------------------------------------
def _thumb_image(rgb: Image.Image, w: int, h: int) -> Image.Image:
    """Cover fitted over a blur background (shared: same algorithm, same bytes)."""
    if rgb.width < 1 or rgb.height < 1:
        raise ValueError("cannot build a thumbnail from an empty image")
    bg_src = rgb.resize((w, h)).filter(ImageFilter.GaussianBlur(40))
    dim = Image.new("RGB", (w, h), (0, 0, 0))
    bg = Image.blend(bg_src, dim, 0.25)
    r = min(w / rgb.width, h / rgb.height)
    nw, nh = max(1, round(rgb.width * r)), max(1, round(rgb.height * r))
    small_fit = rgb.resize((nw, nh), Image.NEAREST)
    bg.paste(small_fit, ((w - nw) // 2, (h - nh) // 2))
    return bg


def _write_raster(rgb: Image.Image, path: Path, w: int, h: int,
                  fmt: str, quality: int, dpi: int | None = None,
                  icc: bool = False) -> None:
    _save_raster(rgb.resize((w, h), Image.NEAREST), path, fmt, quality, dpi, icc)


def _info_base(base: str, files: list[str], export: dict | None) -> dict:
    info = {
        "app": "TRAKKART",
        "version": __version__,
        "base": base,
        "date": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "files": files,
    }
    if export is not None:
        info["export"] = export
    return info


def _attach_vector(result: dict, info: dict, out_dir: Path, base: str,
                   suffix: str, vector_svg: str) -> None:
    pvec = out_dir / f"{base}{suffix}"
    pvec.write_text(vector_svg, encoding="utf-8")
    info["files"].append(pvec.name)
    result["vector"] = pvec
    info["vector"] = {"bytes": len(vector_svg.encode("utf-8"))}


def _attach_anim(result: dict, info: dict, out_dir: Path, base: str,
                 suffix: str, gif_frames: list, fps: int | None,
                 gif_compress: str = "balanced",
                 gif_target_mb: int | None = 10,
                 notify: list | None = None) -> None:
    """Save the GIF bundle entry, then compress in place (R1 order).

    `save_gif` writes the legacy bytes first; `compress_gif` runs only
    when `gif_compress` is not `"off"` (legacy bytes stay identical).
    `compress_gif` never raises (R4), and this wrapper is defensive too:
    every path still ships a valid GIF. `notify` collects the step notes
    (a throwaway list when None). `info["gif"]["bytes"]` is the final
    on-disk size (post-compression).
    """
    from app.gif import save_gif

    panim = out_dir / f"{base}{suffix}"
    if fps is None:
        save_gif(gif_frames, panim)  # legacy: engine default
    else:
        save_gif(gif_frames, panim, fps=int(fps))
    if str(gif_compress) != "off":
        try:
            from app.gif_compress import compress_gif

            notes = notify if isinstance(notify, list) else []
            compress_gif(panim, str(gif_compress), gif_target_mb, notes)
        except Exception:  # noqa: BLE001 - R4: still ship the valid GIF
            pass
    info["files"].append(panim.name)
    entry: dict = {"bytes": panim.stat().st_size, "frames": len(gif_frames)}
    if fps is not None:
        entry["fps"] = int(fps)
    info["gif"] = entry
    result["anim"] = panim


def _attach_meta(result: dict, info: dict, out_dir: Path, base: str, suffix: str) -> None:
    pmeta = out_dir / f"{base}{suffix}"
    pmeta.write_text(json.dumps(info, indent=2, ensure_ascii=False), encoding="utf-8")
    result["metadata"] = pmeta


def _fit_anim_to_doc(frames: list, w: int, h: int) -> list:
    """GIF/WebP/APNG keep the canvas document dims (the dialog promise).

    The engine caps the long side but never upscales, so small sources
    used to ship short-side GIFs while the still went full canvas.
    NEAREST like the still writer (chunky dots, never smoothed);
    never downscales (the engine fit owns shrinking).
    """
    if not frames:
        return frames
    try:
        tw, th = max(1, int(w)), max(1, int(h))
    except (TypeError, ValueError):
        return frames
    out = []
    for f in frames:
        try:
            fw, fh = f.width, f.height
        except AttributeError:
            out.append(f)
            continue
        if (fw, fh) != (tw, th) and fw <= tw and fh <= th:
            out.append(f.resize((tw, th), Image.NEAREST))
        else:
            out.append(f)
    return out


def _write_bundle(
    img: Image.Image,
    out_dir: Path,
    base: str,
    keys: list[str],
    options: ExportOptions,
    meta: dict | None,
    vector_svg: str | None,
    gif_frames: list[Image.Image] | None,
    gif_fps: int = 8,
    gif_compress: str = "balanced",
    gif_target_mb: int | None = 10,
    notify: list | None = None,
) -> dict[str, Path]:
    """Real writing of the set (every variant goes through here)."""
    main_w, main_h = _main_dims(meta, options.size)
    rgb = img.convert("RGB")
    if rgb.width < 1 or rgb.height < 1:
        # Guard before any write: a zero-pixel canvas used to leave a bogus
        # main file behind and then die building the thumbnail.
        raise ValueError("empty render: canvas produced a 0-pixel image")
    result: dict[str, Path] = {}
    # Build the thumb before writing anything: a failure there must not
    # leave a partial bundle on disk.
    thumb = (_thumb_image(rgb, THUMB_LONG_SIDE, THUMB_SHORT_SIDE)
             if "thumb_1080p" in keys else None)
    if "image" in keys:
        pmain = out_dir / _raster_name(base, "image", options.format)
        _write_raster(rgb, pmain, main_w, main_h, options.format, options.quality,
                      options.dpi, options.icc)
        result["image"] = pmain

    if thumb is not None:
        # 1080p thumb: cover fitted over a blurred background (works for any ratio)
        p1080 = out_dir / _raster_name(base, "thumb_1080p", options.format)
        _save_raster(thumb, p1080, options.format, options.quality, options.dpi,
                     options.icc)
        result["thumb_1080p"] = p1080

    files = [result[k].name for k in ("image", "thumb_1080p") if k in result]

    info = _info_base(base, files, {"size": int(options.size),
                                    "format": str(options.format),
                                    "quality": int(options.quality),
                                    "dpi": int(options.dpi),
                                    "icc": bool(options.icc)})
    if meta:
        info["params"] = meta
    if vector_svg and "vector" in keys:
        _attach_vector(result, info, out_dir, base, SUFFIXES["vector"], vector_svg)
    if gif_frames and "anim" in keys:
        gif_frames = _fit_anim_to_doc(gif_frames, main_w, main_h)
        _attach_anim(result, info, out_dir, base, SUFFIXES["anim"], gif_frames, gif_fps,
                     gif_compress, gif_target_mb, notify)
    if "metadata" in keys:
        _attach_meta(result, info, out_dir, base, SUFFIXES["metadata"])
    return result


# -- legacy engine: byte-identical behavior (tests + compat) --
_LEGACY_SUFFIXES = {
    "cover": "_cover.png",
    "small": "_small.png",
    "thumb_1080p": "_1080p.png",
    "vector": "_vector.svg",
    "anim": "_anim.gif",
    "metadata": "_metadata.json",
}


def _write_legacy_bundle(
    img: Image.Image,
    out_dir: Path,
    base: str,
    keys: list[str],
    meta: dict | None,
    vector_svg: str | None,
    gif_frames: list[Image.Image] | None,
    gif_compress: str = "off",
    gif_target_mb: int | None = None,
    notify: list | None = None,
) -> dict[str, Path]:
    ratio = (meta or {}).get("ratio", "1:1")
    if ratio == CUSTOM_RATIO:
        c = (meta or {}).get("canvas") or {}
        big_w, big_h = doc_dimensions(ratio, 3000, int(c.get("w", 0) or 0),
                                      int(c.get("h", 0) or 0))
        r = min(960 / big_w, 960 / big_h)
        small_w, small_h = max(1, round(big_w * r)), max(1, round(big_h * r))
    elif ratio in RATIOS:
        # Same dims as before (doc_dimensions owns the rounding now), kept
        # as two independent calls: small is NOT a rescale of big.
        c = (meta or {}).get("canvas") or {}
        try:
            cw, ch = int(c.get("w", 0) or 0), int(c.get("h", 0) or 0)
        except (TypeError, ValueError):
            cw, ch = 0, 0
        big_w, big_h = doc_dimensions(ratio, 3000, cw, ch)
        small_w, small_h = doc_dimensions(ratio, 960, cw, ch)
    else:
        big_w, big_h = (3000, 3000)
        small_w, small_h = (960, 960)

    rgb = img.convert("RGB")
    result: dict[str, Path] = {}
    if "cover" in keys:
        pcover = out_dir / f"{base}{_LEGACY_SUFFIXES['cover']}"
        _write_raster(rgb, pcover, big_w, big_h, "png", 90)
        result["cover"] = pcover
    if "small" in keys:
        psmall = out_dir / f"{base}{_LEGACY_SUFFIXES['small']}"
        _write_raster(rgb, psmall, small_w, small_h, "png", 90)
        result["small"] = psmall

    if "thumb_1080p" in keys:
        p1080 = out_dir / f"{base}{_LEGACY_SUFFIXES['thumb_1080p']}"
        _thumb_image(rgb, 1920, 1080).save(str(p1080), "PNG")
        result["thumb_1080p"] = p1080
    files = [result[k].name for k in ("cover", "small", "thumb_1080p") if k in result]

    info = _info_base(base, files, None)
    if meta:
        info["params"] = meta
    if vector_svg and "vector" in keys:
        _attach_vector(result, info, out_dir, base, _LEGACY_SUFFIXES["vector"], vector_svg)
    if gif_frames and "anim" in keys:
        _attach_anim(result, info, out_dir, base, _LEGACY_SUFFIXES["anim"], gif_frames, None,
                     gif_compress, gif_target_mb, notify)
    if "metadata" in keys:
        _attach_meta(result, info, out_dir, base, _LEGACY_SUFFIXES["metadata"])
    return result


def export_bundle(
    img: Image.Image,
    out_dir: str | Path,
    base: str = "cover",
    meta: dict | None = None,
    vector_svg: str | None = None,
    gif_frames: list[Image.Image] | None = None,
    gif_compress: str = "off",
    gif_target_mb: int | None = None,
    notify: list | None = None,
) -> dict[str, Path]:
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    keys = ["cover", "small", "thumb_1080p", "metadata"]
    if vector_svg:
        keys.insert(3, "vector")
    if gif_frames:
        keys.insert(4 if "vector" in keys else 3, "anim")
    return _write_legacy_bundle(out_dir=out_dir, base=sanitize_base(base), keys=keys, meta=meta,
                                img=img, vector_svg=vector_svg, gif_frames=gif_frames,
                                gif_compress=gif_compress, gif_target_mb=gif_target_mb,
                                notify=notify)
