"""Export flow options: gif-opts builders + kwargs assemblies.

Group module of the export_flow split (Task H): pure dict builders
shared by the quick path and the dialog path. No Qt, no execution.
"""

from __future__ import annotations


def _gif_opts_from_prefs(prefs) -> dict:
    return {"frames": prefs.gif_frames, "mode": prefs.gif_mode,
            "fps": getattr(prefs, "gif_fps", 8),
            "size": getattr(prefs, "gif_size", 1200),
            "pingpong": getattr(prefs, "gif_pingpong", False),
            "gif_compress": getattr(prefs, "gif_compress", "balanced"),
            "gif_target_mb": getattr(prefs, "gif_target_mb", 10),
            "mp4_size": getattr(prefs, "mp4_size", "1080p"),
            "hw_encode": getattr(prefs, "hw_encode", False),
            "gpu_export": getattr(prefs, "gpu_export", False),
            "mp4": getattr(prefs, "mp4", False),
            "webp": getattr(prefs, "webp", False),
            "apng": getattr(prefs, "apng", False),
            "tiff": getattr(prefs, "tiff", False),
            "social": getattr(prefs, "social", False),
            "sep": getattr(prefs, "sep", False),
            "sep_trap": getattr(prefs, "sep_trap", False),
            "sp404": getattr(prefs, "sp404", False)}


def _gif_opts_from_preset(preset) -> dict:
    return {"frames": int(preset.gif_frames), "mode": preset.gif_mode,
            "fps": int(getattr(preset, "gif_fps", 8)),
            "size": int(getattr(preset, "gif_size", 1200)),
            "pingpong": bool(getattr(preset, "gif_pingpong", False)),
            "gif_compress": str(getattr(preset, "gif_compress", "balanced")),
            "gif_target_mb": getattr(preset, "gif_target_mb", 10),
            "mp4_size": "1080p", "hw_encode": False, "gpu_export": False,
            "mp4": False, "webp": False, "apng": False, "tiff": False, "social": False,
            "sep": False, "sep_trap": False, "sp404": False}


def _extra_flags(gopts: dict) -> dict:
    """Shared export tail flags in unified order (quick + dialog agree here).

    `gopts` carries the motion/extra toggles; dpi/icc travel separately
    (prefs on quick, dialog choice after Accept).
    """
    gopts = gopts if isinstance(gopts, dict) else {}
    return {
        "mp4": bool(gopts.get("mp4", False)),
        "hw_encode": bool(gopts.get("hw_encode", False)),
        "gpu_export": bool(gopts.get("gpu_export", False)),
        "mp4_size": str(gopts.get("mp4_size", "1080p")),
        "webp": bool(gopts.get("webp", False)),
        "apng": bool(gopts.get("apng", False)),
        "tiff": bool(gopts.get("tiff", False)),
        "social": bool(gopts.get("social", False)),
        "sep": bool(gopts.get("sep", False)),
        "sep_trap": bool(gopts.get("sep_trap", False)),
        "sp404": bool(gopts.get("sp404", False)),
    }


def _run_kwargs(*, base, out_dir, selection, gif_opts, overwrite, size,
                format, quality, dpi, icc, clip=None) -> dict:
    """Single assembly for `win._run_export`: quick + dialog share it.

    Keys follow the unified order (base ... clip); `gif_opts` keeps the
    full motion spec, the tail flags mirror it for the worker/service.
    """
    flags = _extra_flags(gif_opts)
    go = dict(gif_opts) if isinstance(gif_opts, dict) else gif_opts
    go_get = go if isinstance(go, dict) else {}
    try:
        gif_target_mb = None if go_get.get("gif_target_mb") is None else int(go_get.get("gif_target_mb"))
    except (TypeError, ValueError):
        gif_target_mb = 10
    return {
        "base": base, "out_dir": out_dir, "selection": selection,
        "gif_opts": go, "overwrite": overwrite,
        "size": int(size), "format": str(format), "quality": int(quality),
        "mp4": flags["mp4"], "hw_encode": flags["hw_encode"],
        "gpu_export": flags["gpu_export"],
        "mp4_size": flags["mp4_size"],
        "webp": flags["webp"], "apng": flags["apng"],
        "tiff": flags["tiff"], "social": flags["social"],
        "dpi": int(dpi or 300), "icc": bool(icc),
        "sep": flags["sep"], "sep_trap": flags["sep_trap"],
        "sp404": flags["sp404"], "clip": clip,
        "gif_compress": str(go_get.get("gif_compress", "balanced")),
        "gif_target_mb": gif_target_mb,
    }


def _dialog_kwargs(*, base, out_dir, selection, gopts, vector_cells,
                   preset, size, format, quality, dpi, icc,
                   clip_info=None, clip_fps=None, clip_track="",
                   still_enabled=True, parent=None) -> dict:
    """Single assembly for `ExportDialog`: one ordered dict, unified tail."""
    flags = _extra_flags(gopts)
    try:
        gif_target_mb = gopts.get("gif_target_mb", 10)
        gif_target_mb = None if gif_target_mb is None else int(gif_target_mb)
    except (TypeError, ValueError):
        gif_target_mb = 10
    return {
        "base": base, "out_dir": out_dir, "selection": selection,
        "gif_frames": int(gopts["frames"]), "gif_mode": str(gopts["mode"]),
        "gif_fps": int(gopts["fps"]),
        "gif_pingpong": bool(gopts["pingpong"]),
        "gif_compress": str(gopts.get("gif_compress", "balanced")),
        "gif_target_mb": gif_target_mb,
        "vector_cells": vector_cells, "preset": preset,
        "size": int(size), "format": str(format), "quality": int(quality),
        "mp4": flags["mp4"], "mp4_size": flags["mp4_size"],
        "hw_encode": flags["hw_encode"], "gpu_export": flags["gpu_export"],
        "webp": flags["webp"], "apng": flags["apng"],
        "tiff": flags["tiff"], "social": flags["social"],
        "dpi": int(dpi or 300), "icc": bool(icc),
        "sep": flags["sep"], "sep_trap": flags["sep_trap"],
        "sp404": flags["sp404"],
        "clip_info": clip_info, "clip_fps": clip_fps,
        "clip_track": clip_track, "still_enabled": still_enabled,
        "parent": parent,
    }


__all__ = ["_gif_opts_from_prefs", "_gif_opts_from_preset", "_extra_flags",
           "_run_kwargs", "_dialog_kwargs"]
