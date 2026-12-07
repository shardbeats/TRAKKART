"""Export service: render full-res + optional SVG/GIF + bundle + history.

Extracted from MainWindow.export() (which mixed UI + pipeline + IO).
The UI only shows dialogs; this does the testable work.
"""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING

from PIL import Image

from app.exporter import ExportOptions, ExportSelection, export_with_options
from app.export_estimate import _main_dims
from app.services.render_service import render_full

if TYPE_CHECKING:
    from app.presets import Preset


def _morph_chain_for_export(morph_src) -> list:
    """Count chain segments for the MP4 streaming plan (no UI import)."""
    if not morph_src:
        return []
    if isinstance(morph_src, list):
        return [m for m in morph_src if m is not None]
    return [morph_src]


def _list_budget_over(preset, size, size_eff: int, n_req: int, fps: int,
                      pingpong: bool, mode: str, morph_src=None) -> bool:
    """True when GIF/WebP/APNG cannot build their frame list in RAM.

    The writer fits the list to the document dims before saving
    (`_fit_anim_to_doc`), so an upscaled list is the real peak: the
    estimate must use those dims, never only the size the frames happen
    to render at (a small source used to pass the engine guard and then
    blow up at save time). Checked before `gif_frames` allocates
    anything, so an over-budget export can skip the list formats and
    still ship the still + MP4 instead of failing with E0001 after the
    whole render.
    """
    from app.gif import (GIF_LIST_MAX, GIF_MIN_FRAMES, MAX_GIF_PIXELS,
                         MAX_TOTAL_FRAMES, plan_dissolve)

    doc_size = int(size if size is not None else getattr(preset, "export_size", 3000))
    try:
        dw, dh = _main_dims(preset.meta(), doc_size)
    except Exception:  # noqa: BLE001
        dw = dh = max(1, int(size_eff))
    scale = int(size_eff) / max(1, max(dw, dh))
    lw = max(int(dw), max(1, round(dw * scale)))
    lh = max(int(dh), max(1, round(dh * scale)))
    try:
        fps_v = max(1, int(fps))
    except (TypeError, ValueError):
        fps_v = 8
    mode_v = str(mode or "both")
    if mode_v in ("dissolve", "morph"):
        chain = _morph_chain_for_export(morph_src)
        segs = max(1, len(chain)) if chain else 1
        loop = bool(getattr(preset, "dissolve_loop", False)) if (
            mode_v == "morph" and chain) else False
        plan = plan_dissolve(
            int(n_req), segs, fps_v,
            float(getattr(preset, "dissolve_hold", 0.0) or 0.0),
            None, cap=MAX_TOTAL_FRAMES, loop=loop)
        n = int(plan["total"])
    else:
        if int(n_req) > int(GIF_LIST_MAX):
            return True
        n = max(GIF_MIN_FRAMES, min(int(GIF_LIST_MAX), int(n_req)))
        # `mod` is a pure threshold ramp: gif_frames ignores liquid_hold there.
        hold_s = 0.0 if mode_v == "mod" else max(
            0.0, min(3.0, float(getattr(preset, "liquid_hold", 0.0) or 0.0)))
        if hold_s > 0.0:
            n += min(int(round(hold_s * fps_v)), max(0, int(GIF_LIST_MAX) - n))
    if bool(pingpong) and n > 2:
        n = n * 2 - 2  # ping-pong transient peak (mirror of gif_frames)
    return n * lw * lh > int(MAX_GIF_PIXELS)


def export_full(
    src: Image.Image,
    preset: Preset,
    out_dir: str | Path,
    *,
    base: str = "trakkart_cover",
    store=None,
    preset_name: str = "",
    selection: ExportSelection | None = None,
    overwrite: str = "overwrite",
    gif_frames: int | None = None,
    gif_mode: str | None = None,
    gif_fps: int | None = None,
    gif_size: int | None = None,
    gif_pingpong: bool | None = None,
    size: int | None = None,
    format: str | None = None,
    quality: int | None = None,
    mp4: bool = False,
    mp4_size: str | int | None = None,
    mp4_fps: int | None = None,
    webp: bool = False,
    apng: bool = False,
    tiff: bool = False,
    social: bool = False,
    dpi: int = 300,
    icc: bool = False,
    sep: bool = False,
    sep_trap: bool = False,
    sp404: bool = False,
    morph_src: Image.Image | None = None,
    envelopes=None,
    progress=None,
) -> tuple[dict[str, Path], list[str]]:
    """Render, generate SVG/GIF/MP4/WebP/separations on request, write bundle and log.

    Returns (written paths, keys skipped). Without `selection` it equals
    the classic full bundle. size/format/quality/dpi override the preset
    (chosen by the dialog); None = preset value.
    MP4 is written as an extra `{base}_vid.mp4` file outside the bundle
    (single-export; batch keeps the GIF route). Stills stay full-doc;
    MP4 renders at `mp4_size` (Canvas/1080p/720p, default 1080p) so a
    3000px doc at 60fps doesn't ship hundreds of MB. ~9:16 docs snap
    to bit-exact even dims (Spotify rejects 608x1080); other ratios
    render byte-identical to `mp4_dims`. Long plain clips stream at
    that size too: frames never render at the full doc only to be
    downscaled for every one of them.
    WebP is written as an extra `{base}_anim.webp` with the same frames
    as the GIF (~1/3 the weight, full color). Dialog-only like MP4.
    APNG is written as `{base}_anim.png` with the same frames (full
    color like WebP, heavier on dither noise; first frame doubles as
    the still for viewers without APNG). Dialog-only like MP4/WebP.
    GIF/WebP/APNG share one frame list at document size; when it would
    exceed the RAM budget (count or pixels) those formats are skipped
    and reported in `skipped` — the still and the MP4 still ship.
    TIFF is written as an extra `{base}.tif` (full-doc RGB, LZW + DPI
    tags) for stores/print. Dialog-only like MP4/WebP.
    Social pack writes `{base}_social_{yt,916,11}` (1280x720 + 1080x1920
    + 1080x1080, center-anchored from the same render, same format as
    the main image). Dialog-only, one click.
    Separations write one `{base}_sep_{NN}_{RRGGBB}.png` plate per
    palette ink (RISO/screen print) + registration marks. Dialog-only.
    SP-404MKII single file writes `{base}_sp404.bmp` (128x64 1-bit,
    the current still). Dialog-only.
    `progress(stage, done, total)` (optional) reports long renders:
    stage is "still" ("done"/"total" = 1) or "video" (frames written).
    """
    sel = selection or ExportSelection(
        vector=bool(preset.vector_export), anim=bool(preset.gif_export),
    )
    # The selection (dialog or prefs) wins; the preset provides parameters
    # (cell, ratio, default frames/mode). Batch uses the preset directly.
    want_vector = bool(sel.vector)
    want_gif = bool(sel.anim)
    want_mp4 = bool(mp4)
    want_webp = bool(webp)
    want_apng = bool(apng)
    want_tiff = bool(tiff)
    want_social = bool(social)
    want_sep = bool(sep)
    want_trap = bool(sep_trap)
    want_sp404 = bool(sp404)
    if progress is not None:
        progress("still", 0, 1)
    res = render_full(src, preset, dpi=int(dpi if dpi is not None else 300))
    if progress is not None:
        progress("still", 1, 1)

    svg = None
    if want_vector:
        from app.vector import vector_bundle

        svg = vector_bundle(src, preset)[0]

    frames: list[Image.Image] | None = None
    fps = int(gif_fps if gif_fps is not None else getattr(preset, "gif_fps", 8))
    mode_eff = str(gif_mode if gif_mode is not None else preset.gif_mode)
    size_eff = int(gif_size if gif_size is not None else getattr(preset, "gif_size", 480))
    n_req = int(gif_frames if gif_frames is not None else preset.gif_frames)
    pp_eff = bool(gif_pingpong if gif_pingpong is not None
                  else getattr(preset, "gif_pingpong", False))
    mp4_stream_info: dict | None = None
    mp4_plain_stream = False
    gif_over = False
    list_skipped: list[str] = []
    mp4_size_eff = str(mp4_size) if mp4_size not in (None, "") else "1080p"
    # Target MP4 dims are resolved before the frames: the plain stream
    # renders at its output size (see `mp4_side`), not at the doc.
    mp4_w = mp4_h = 0
    if want_mp4:
        from app.gif import mp4_dims_exact as _mp4_dims_early

        try:
            mp4_w, mp4_h = _mp4_dims_early(res.width, res.height, mp4_size_eff)
        except Exception:  # noqa: BLE001
            mp4_w, mp4_h = res.width, res.height
    list_formats = bool(want_gif or want_webp or want_apng)
    # A frame renders at the resolution it ships at. MP4-only clips used
    # to render full-doc frames (3000px) just to downscale every one to
    # 1080p: 7.7x the pixels and ~8x the clip time with LIQUID INK.
    # GIF/WebP/APNG keep the document size by design.
    mp4_side = (min(int(size_eff), max(int(mp4_w), int(mp4_h)))
                if (mp4_w and mp4_h) else int(size_eff))
    list_side = int(size_eff) if list_formats else mp4_side
    if want_gif or want_mp4 or want_webp or want_apng or want_sp404:
        from app.gif import GIF_LIST_MAX, MAX_GIF_PIXELS
        from app.gif import gif_frames as _gif_frames  # alias: no shadowing of the parameter

        # Over the list budget (count or RAM) the GIF/WebP/APNG list is
        # impossible: skip those formats before allocating it. The still
        # and the MP4 keep their own routes (the MP4 streams), instead of
        # rendering everything and failing at save time with E0001.
        if (want_gif or want_webp or want_apng) and _list_budget_over(
                preset, size, size_eff, n_req, fps, pp_eff, mode_eff, morph_src):
            list_skipped = [k for k, on in (("anim", want_gif),
                                            ("webp", want_webp),
                                            ("apng", want_apng)) if on]
            want_gif = want_webp = want_apng = False
            list_formats = False
            list_side = mp4_side

        mp4_only = bool(want_mp4) and not (want_gif or want_webp or want_apng or want_sp404)
        plain_over = str(mode_eff) not in ("dissolve", "morph") and (
            int(n_req) > int(GIF_LIST_MAX)
            or bool(list_skipped)
            or (mp4_only and int(n_req) * int(size_eff) * int(size_eff) > int(MAX_GIF_PIXELS)))
        if plain_over:
            mp4_plain_stream = bool(want_mp4)
            gif_over = bool(want_gif or want_webp or want_apng)
            frames = None
        elif (want_gif or want_webp or want_apng or want_mp4) and not list_skipped:
            # GIF (and short MP4s) keep the capped list path (<=GIF_LIST_MAX,
            # ping-pong intact). Long particle MP4s stream below without it.
            frames = _gif_frames(
                src, preset,
                frames=n_req,
                mode=mode_eff,
                max_side=list_side,
                pingpong=pp_eff,
                img_b=morph_src,
                fps=int(fps),
                envelopes=envelopes,
            )
        if want_mp4 and mode_eff in ("dissolve", "morph"):
            from app.gif import MAX_MP4_FRAMES, MAX_TOTAL_FRAMES, plan_dissolve

            segs = 1
            if mode_eff == "morph":
                chain = _morph_chain_for_export(morph_src)
                segs = max(1, len(chain)) if chain else 1
            loop_eff = bool(getattr(preset, "dissolve_loop", False)) if mode_eff == "morph" else False
            hold = float(getattr(preset, "dissolve_hold", 0.0) or 0.0)
            # Hold-manda: no Length target (derived total = trans + holds).
            plan_mp4 = plan_dissolve(n_req, segs, int(fps), hold,
                                     None, cap=MAX_MP4_FRAMES, loop=loop_eff)
            if int(plan_mp4["total"]) > int(MAX_TOTAL_FRAMES) or list_skipped:
                # Long clip: GIF keeps its capped list; MP4 streams the full
                # clip forward-only (ping-pong a 3600f list = 7k frames in
                # RAM, so it is intentionally off here).
                from app.gif import mp4_dims_exact

                try:
                    mw, mh = mp4_dims_exact(res.width, res.height, mp4_size_eff)
                    mp4_long = max(mw, mh)
                except Exception:  # noqa: BLE001
                    mp4_long = 1080
                mp4_stream_info = {"plan": plan_mp4, "mode": mode_eff,
                                   "fps": int(fps), "size": int(mp4_long),
                                   "frames_req": n_req, "segs": segs,
                                   "loop": loop_eff}

    options = ExportOptions(
        base=base, selection=sel, overwrite=overwrite,
        size=int(size if size is not None else preset.export_size),
        format=str(format if format is not None else preset.export_format),
        quality=int(quality if quality is not None else preset.export_quality),
        dpi=int(dpi if dpi is not None else 300),
        icc=bool(icc),
    )
    paths, skipped = export_with_options(
        res, out_dir, options, meta=preset.meta(),
        vector_svg=svg, gif_frames=frames if want_gif else None, gif_fps=fps,
    )
    if list_skipped:
        skipped = [*list_skipped, *skipped]
    if want_mp4 and (frames or mp4_stream_info or mp4_plain_stream):
        from app.exporter import MP4_SUFFIX, mp4_name as _mp4_name

        name = _mp4_name(options.base)
        mp4_path = Path(out_dir) / name
        if overwrite == "skip" and mp4_path.exists():
            skipped = [*skipped, "video"]
        else:
            if overwrite == "rename":
                i = 2
                while mp4_path.exists():
                    mp4_path = Path(out_dir) / f"{options.base}_{i}{MP4_SUFFIX}"
                    i += 1
            mp4_fps_eff = int(mp4_fps if mp4_fps is not None else fps)
            mp4_w = int(mp4_w or res.width)
            mp4_h = int(mp4_h or res.height)

            def _with_progress(frame_iter, total: int):
                """Report streamed frames without buffering the clip."""
                if progress is None:
                    yield from frame_iter
                    return
                total = max(1, int(total))
                for i, frame in enumerate(frame_iter):
                    if i % 10 == 0 or i + 1 >= total:
                        progress("video", i + 1, total)
                    yield frame

            if mp4_stream_info is not None:
                from app.gif import iter_dissolve_frames, iter_morph_frames
                from app.video_io import write_mp4_iter

                if str(mp4_stream_info["mode"]) == "morph" and morph_src:
                    stream = iter_morph_frames(
                        src, morph_src, preset,
                        frames=int(mp4_stream_info["frames_req"]),
                        max_side=int(mp4_stream_info["size"]),
                        fps=mp4_fps_eff, cap=3600,
                        loop=bool(mp4_stream_info.get("loop", False)),
                    )
                else:
                    stream = iter_dissolve_frames(
                        src, preset,
                        frames=int(mp4_stream_info["frames_req"]),
                        max_side=int(mp4_stream_info["size"]),
                        fps=mp4_fps_eff, cap=3600,
                    )
                write_mp4_iter(
                    _with_progress(stream, int(mp4_stream_info["frames_req"])),
                    mp4_path, fps=mp4_fps_eff)
            elif mp4_plain_stream:
                # Long plain clip: forward-only stream (no ping-pong
                # expansion, same long-clip precedent as dissolve/morph),
                # delivered at MP4 dims like every other MP4 path. The
                # frames render at `mp4_side` (output size), never at the
                # full doc, so a 1080p export pays 1080p pixels.
                from app.anim.frames import iter_plain_frames
                from app.video_io import write_mp4_iter

                def _plain_at_mp4_dims():
                    for _f in iter_plain_frames(
                            src, preset, n=int(n_req), mode=mode_eff,
                            max_side=mp4_side, fps=int(fps), envelopes=envelopes):
                        if (_f.width, _f.height) != (mp4_w, mp4_h):
                            yield _f.resize((mp4_w, mp4_h), Image.BILINEAR)
                        else:
                            yield _f

                write_mp4_iter(
                    _with_progress(_plain_at_mp4_dims(), int(n_req)),
                    mp4_path, fps=mp4_fps_eff)
            else:
                from app.video_io import write_mp4

                shrunk = frames or []
                if (mp4_w, mp4_h) != (res.width, res.height) and shrunk:
                    # BILINEAR: ~2x faster than bicubic on long clips, no
                    # visible difference on downscaled dither (both alias).
                    shrunk = [f.resize((mp4_w, mp4_h), Image.BILINEAR)
                              if (f.width, f.height) != (mp4_w, mp4_h) else f
                              for f in shrunk]
                write_mp4(shrunk, mp4_path, fps=mp4_fps_eff)
                if progress is not None and shrunk:
                    progress("video", len(shrunk), len(shrunk))
            paths["video"] = mp4_path
    if gif_over:
        # The MP4 (if any) already streamed above; list formats have no
        # stream path: fail honest with the engine's own message (same
        # call the list path would have made, before allocating).
        from app.gif import gif_frames as _gif_frames_raise

        _gif_frames_raise(src, preset, frames=n_req, mode=mode_eff,
                          max_side=size_eff, pingpong=pp_eff, img_b=morph_src,
                          fps=int(fps), envelopes=envelopes)
    if want_webp and frames:
        from app.exporter import WEBP_SUFFIX, webp_name as _webp_name
        from app.gif import save_webp

        webp_path = Path(out_dir) / _webp_name(options.base)
        if overwrite == "skip" and webp_path.exists():
            skipped = [*skipped, "webp"]
        else:
            if overwrite == "rename":
                i = 2
                while webp_path.exists():
                    webp_path = Path(out_dir) / f"{options.base}_{i}{WEBP_SUFFIX}"
                    i += 1
            save_webp(frames, webp_path, fps=fps)
            paths["webp"] = webp_path
    if want_apng and frames:
        from app.exporter import APNG_SUFFIX, apng_name as _apng_name
        from app.gif import save_apng

        apng_path = Path(out_dir) / _apng_name(options.base)
        if overwrite == "skip" and apng_path.exists():
            skipped = [*skipped, "apng"]
        else:
            if overwrite == "rename":
                i = 2
                while apng_path.exists():
                    apng_path = Path(out_dir) / f"{options.base}_{i}{APNG_SUFFIX}"
                    i += 1
            save_apng(frames, apng_path, fps=fps)
            paths["apng"] = apng_path
    if want_tiff:
        from app.exporter import TIFF_SUFFIX, save_tiff_still, tiff_name as _tiff_name

        tiff_path = Path(out_dir) / _tiff_name(options.base)
        if overwrite == "skip" and tiff_path.exists():
            skipped = [*skipped, "tiff"]
        else:
            if overwrite == "rename":
                i = 2
                while tiff_path.exists():
                    tiff_path = Path(out_dir) / f"{options.base}_{i}{TIFF_SUFFIX}"
                    i += 1
            save_tiff_still(res, tiff_path, dpi=options.dpi, icc=options.icc)
            paths["tiff"] = tiff_path
    if want_social:
        from app.exporter import _save_raster
        from app.social import build_pack as _build_pack
        from app.social import pack_names as _pack_names

        for stem, packed in _build_pack(res).items():
            social_path = Path(out_dir) / _pack_names(
                options.base, options.format)[stem]
            if overwrite == "skip" and social_path.exists():
                skipped = [*skipped, f"social_{stem}"]
                continue
            if overwrite == "rename":
                i = 2
                while social_path.exists():
                    social_path = Path(out_dir) / (
                        f"{options.base}_{stem}_{i}.{options.format}")
                    i += 1
            _save_raster(packed, social_path, options.format,
                         options.quality, options.dpi, options.icc)
            paths[f"social_{stem}"] = social_path
    if want_sep:
        from app.separations import (add_registration_marks,
                                     effective_palette, sep_name,
                                     separation_plates)

        colors = effective_palette(preset, res)
        plates = separation_plates(res, colors, trap_px=1 if want_trap else 0)
        for i, (hexcode, plate) in enumerate(plates):
            sep_path = Path(out_dir) / sep_name(options.base, i, hexcode)
            if overwrite == "skip" and sep_path.exists():
                skipped = [*skipped, f"sep_{hexcode}"]
                continue
            if overwrite == "rename":
                stem = f"{options.base}_sep_{i + 1:02d}_{hexcode}"
                j = 2
                while sep_path.exists():
                    sep_path = Path(out_dir) / f"{stem}_{j}.png"
                    j += 1
            add_registration_marks(plate).save(
                str(sep_path), dpi=(options.dpi, options.dpi))
            paths[f"sep_{hexcode}"] = sep_path
    if want_sp404:
        from app.sp404 import sp404_frame

        sp404_name = f"{options.base}_sp404.bmp"
        sp404_path = Path(out_dir) / sp404_name
        if overwrite == "skip" and sp404_path.exists():
            skipped = [*skipped, "sp404"]
        else:
            if overwrite == "rename":
                j = 2
                while sp404_path.exists():
                    sp404_path = Path(out_dir) / f"{options.base}_sp404_{j}.bmp"
                    j += 1
            frame = sp404_frame(res)
            frame.save(str(sp404_path), "BMP")
            paths["sp404"] = sp404_path
    if store is not None and paths:
        try:
            store.log_export(options.base, preset_name, preset.meta(),
                             [str(p) for p in paths.values()])
        except Exception:
            pass
    return paths, skipped


__all__ = ["export_full"]
