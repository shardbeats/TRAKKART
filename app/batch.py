"""Offline batch: input folder -> one bundle per file with a preset.

Skip if outputs exist and are newer than the source.
"""

from __future__ import annotations

from pathlib import Path
from typing import Callable

from PIL import Image

from app.exporter import ExportOptions, ExportSelection, bundle_filenames, export_with_options
from app.presets import Preset
from app.vector import vector_bundle

__all__ = ["EXTS", "SEED_FIELDS", "batch_process", "render_single_image", "build_extras"]

EXTS = (".png", ".jpg", ".jpeg", ".webp", ".bmp")

#: Preset seed fields varied by batch seed_mode (per-file variation).
SEED_FIELDS = ("grain_seed", "dust_seed", "glitch_slice_seed", "pixelsort_seed",
               "wave_seed", "mosh_seed", "drift_seed", "paste_seed",
               "dissolve_seed", "pal_seed", "chaos_seed", "warp_seed", "goo_seed",
               "caustic_seed", "mix_seed")


def seeded_preset(preset: Preset, index: int, mode: str) -> Preset:
    """Per-file preset copy for batch seed modes.

    mode "increment": every seed field +index (mod 1000000), so each file
    gets a different but reproducible variation. mode "randomize": fresh
    random seeds per file. Anything else returns the preset unchanged.
    """
    if mode not in ("increment", "randomize"):
        return preset
    import random as _random
    from dataclasses import replace as _replace

    if mode == "randomize":
        values = {f: _random.randint(0, 999999) for f in SEED_FIELDS}
    else:
        values = {f: (int(getattr(preset, f, 0) or 0) + int(index)) % 1000000
                  for f in SEED_FIELDS}
    try:
        return _replace(preset, **values)
    except Exception:  # noqa: BLE001
        return preset


def options_from_preset(preset: Preset) -> ExportOptions:
    """Batch bundle: image+thumb+meta always, SVG/GIF per preset."""
    return ExportOptions(
        base="batch",
        selection=ExportSelection(
            image=True, thumb_1080p=True,
            vector=bool(preset.vector_export), anim=bool(preset.gif_export),
            metadata=True,
        ),
        overwrite="overwrite",
        size=int(preset.export_size), format=str(preset.export_format),
        quality=int(preset.export_quality),
    )


def _outputs_for(out_dir: Path, base: str, preset) -> list[Path]:
    opts = options_from_preset(preset)
    opts.base = base
    return [out_dir / f for f in
            bundle_filenames(opts, has_vector=bool(preset.vector_export),
                             has_gif=bool(preset.gif_export)).values()]


def render_single_image(img: Image.Image, preset: Preset) -> Image.Image:
    """One render (sequential and multiprocess share it)."""
    from app.pipeline import render_preset

    return render_preset(img, preset)


def build_extras(img: Image.Image, preset: Preset) -> tuple[str | None, list | None]:
    """Optional SVG + GIF frames per preset. Returns (svg, frames)."""
    svg = None
    if preset.vector_export:
        svg, _, _ = vector_bundle(img, preset)
    frames = None
    if preset.gif_export:
        from app.gif import gif_frames

        frames = gif_frames(img, preset, frames=int(preset.gif_frames), mode=preset.gif_mode,
                            max_side=int(getattr(preset, "gif_size", 480)),
                            pingpong=bool(getattr(preset, "gif_pingpong", False)),
                            fps=int(getattr(preset, "gif_fps", 8)))
    return svg, frames


def _bg_warning(preset) -> str:
    """Batch cannot carry a session background image: fall back to color."""
    if str(getattr(preset, "bg_mode", "off") or "off") == "image":
        return "background image not available in batch: using bg_color"
    return ""


def _render_one(args: tuple) -> dict:
    """Top-level worker (multiprocess): (path_str, out_str, base, preset_dict[, compress, target]).

    The trailing compression pair is optional (older in-flight tuples):
    it defaults to the Task-4 prefs (`"balanced"`/`10`).
    """
    import json as _json

    from app.exporter import export_with_options as _export_with_options
    from app.presets import Preset as _Preset
    from app.services.image_io import load_path as _load_path

    path_str, out_str, base, preset_dict = args[:4]
    gif_compress = args[4] if len(args) > 4 else "balanced"
    gif_target_mb = args[5] if len(args) > 5 else 10
    try:
        p = _Preset.from_dict(_json.loads(preset_dict))
        img = _load_path(Path(path_str))
        res = render_single_image(img, p)
        svg, frames = build_extras(img, p)
        opts = options_from_preset(p)
        opts.base = base
        notes: list[str] = []
        paths, _ = _export_with_options(res, out_str, opts, meta=p.meta(),
                                        vector_svg=svg, gif_frames=frames,
                                        gif_fps=int(getattr(p, "gif_fps", 8)),
                                        gif_compress=str(gif_compress),
                                        gif_target_mb=gif_target_mb,
                                        notify=notes)
        out = {"file": Path(path_str).name, "status": "ok",
               "outputs": [str(x) for x in paths.values()],
               "notes": notes,
               "seeds": (p.meta().get("seeds", {}) or {})}
        warn = _bg_warning(p)
        if warn:
            out["warning"] = warn
        return out
    except Exception as e:  # noqa: BLE001
        return {"file": Path(path_str).name, "status": "error", "error": str(e),
                "notes": []}


def batch_process(
    input_dir: str | Path,
    out_dir: str | Path,
    preset: Preset,
    skip_existing: bool = True,
    progress_cb: Callable[[int, int, str], None] | None = None,
    store=None,
    jobs: int = 1,
    cancel: list | None = None,
    seed_mode: str = "off",
    gif_compress: str = "balanced",
    gif_target_mb: int | None = 10,
) -> list[dict]:
    """Process every image in input_dir. jobs>1 uses multiprocessing.
    cancel=[True] stops between files (Cancel button).
    seed_mode: "off" (same seeds everywhere) | "increment" (seeds +i per
    file, reproducible) | "randomize" (fresh seeds per file).
    `gif_compress`/`gif_target_mb` (Task-4 prefs defaults, R3 keys) decide
    the GIF surface per bundle; `"off"` ships legacy bytes."""
    import json as _json
    from concurrent.futures import ProcessPoolExecutor

    preset.validate()
    src = Path(input_dir)
    dst = Path(out_dir)
    if not src.is_dir():
        raise NotADirectoryError(f"input is not a folder: {src}")
    dst.mkdir(parents=True, exist_ok=True)
    gif_compress = str(gif_compress)
    try:
        gif_target_mb = None if gif_target_mb is None else int(gif_target_mb)
    except (TypeError, ValueError):
        gif_target_mb = 10

    files = sorted(p for p in src.iterdir() if p.is_file() and p.suffix.lower() in EXTS)
    total = len(files)
    results: list[dict] = []

    # Same-stem inputs (`cover.png` + `cover.jpg`) used to write the same
    # bundle and silently overwrite each other. Keep the plain stem when it
    # is unique; disambiguate duplicates by extension (and `_2` only for the
    # pathological case where that still collides). Deterministic: computed
    # once, before the pool/sequential split.
    stem_counts: dict[str, int] = {}
    for f in files:
        stem_counts[f.stem] = stem_counts.get(f.stem, 0) + 1
    used_bases: dict[str, int] = {}

    def _base_for(f: Path) -> str:
        base = f.stem
        if stem_counts.get(f.stem, 0) > 1:
            base = f"{f.stem}_{f.suffix.lstrip('.').lower()}"
        seen = used_bases.get(base, 0) + 1
        used_bases[base] = seen
        return base if seen == 1 else f"{base}_{seen}"

    base_by_name = {f.name: _base_for(f) for f in files}

    def _log(base: str, r: dict, meta=None) -> None:
        if store is not None and r["status"] == "ok":
            try:
                store.log_export(base, preset.name, meta if meta is not None else preset.meta(), r.get("outputs", []))
            except Exception:
                pass

    pending: list[tuple] = []
    for i, f in enumerate(files):
        base = base_by_name[f.name]
        outs = _outputs_for(dst, base, preset)
        if cancel and cancel[0]:
            break
        if skip_existing and all(o.exists() and o.stat().st_mtime >= f.stat().st_mtime for o in outs):
            results.append({"file": f.name, "status": "skipped", "outputs": [str(o) for o in outs],
                            "notes": []})
            if progress_cb:
                progress_cb(len(results), total, f.name)
            continue
        per = seeded_preset(preset, i, seed_mode)
        pending.append((str(f), str(dst), base,
                        _json.dumps(per.to_dict(), ensure_ascii=False),
                        gif_compress, gif_target_mb))

    if jobs and int(jobs) > 1 and pending:
        pool_ok = False
        try:
            from concurrent.futures import as_completed

            with ProcessPoolExecutor(max_workers=int(jobs)) as ex:
                futs = {}
                for item in pending:
                    if cancel and cancel[0]:
                        break
                    futs[ex.submit(_render_one, item)] = item[0]
                for fut in as_completed(futs):
                    if cancel and cancel[0]:
                        for g in futs:
                            g.cancel()
                        break
                    r = fut.result()
                    results.append(r)
                    _m = preset.meta()
                    try:
                        if isinstance(r.get("seeds"), dict) and r["seeds"]:
                            _m["seeds"] = dict(r["seeds"])
                    except Exception:  # noqa: BLE001
                        pass
                    _log(base_by_name.get(r["file"], Path(r["file"]).stem), r, _m)
                    if progress_cb:
                        progress_cb(len(results), total, r["file"])
            pool_ok = True
        except (RuntimeError, OSError):
            # No __main__ guard (scripts) or no resources: fall back to sequential.
            pass
        if pool_ok or (cancel and cancel[0]):
            _sort_results(results, files)
            return results

    for path_str, _, base, preset_json, file_compress, file_target in pending:
        if cancel and cancel[0]:
            break
        f = src / Path(path_str).name
        try:
            import json as _json2

            from app.presets import Preset as _Preset2
            from app.services.image_io import load_path as _load_path

            per = _Preset2.from_dict(_json2.loads(preset_json))
            img = _load_path(f)
            res = render_single_image(img, per)
            svg, frames = build_extras(img, per)
            opts = options_from_preset(per)
            opts.base = base
            notes: list[str] = []
            paths, _ = export_with_options(res, dst, opts, meta=per.meta(),
                                           vector_svg=svg, gif_frames=frames,
                                           gif_fps=int(getattr(per, "gif_fps", 8)),
                                           gif_compress=str(file_compress),
                                           gif_target_mb=file_target,
                                           notify=notes)
            row = {"file": f.name, "status": "ok",
                   "outputs": [str(p) for p in paths.values()],
                   "notes": notes}
            warn = _bg_warning(per)
            if warn:
                row["warning"] = warn
            results.append(row)
            _log(base, results[-1], per.meta())
        except Exception as e:  # noqa: BLE001
            results.append({"file": f.name, "status": "error", "error": str(e), "notes": []})
        if progress_cb:
            progress_cb(len(results), total, f.name)
    return results


def _sort_results(results: list[dict], files: list[Path]) -> None:
    """Sort results like files (the pool does not guarantee order)."""
    order = {f.name: i for i, f in enumerate(files)}
    results.sort(key=lambda r: order.get(r.get("file", ""), 0))
