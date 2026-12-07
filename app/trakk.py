"""TRAKKART project files (`.trakk`, v1): offline ZIP bundles.

Layout inside the zip:
- `project.json`: format/app/preset (full `Preset.to_dict`), envelopes,
  morph meta, clip ref (source path + trim, never frames), names.
- `source.png`: the working image (ops already applied).
- `morph_{i}.png`: morph-chain extras (B, C, ...).

Load is honest: missing morph PNGs or a dead clip path become
`warnings` (the rest loads); only a bad ZIP/JSON/format raises.
"""

from __future__ import annotations

import io
import json
import zipfile
from pathlib import Path

from PIL import Image

FORMAT_VERSION = 1
PROJECT_JSON = "project.json"
SOURCE_PNG = "source.png"

__version__ = "1"


def _app_version() -> str:
    try:
        from app import __version__ as v

        return str(v)
    except Exception:  # noqa: BLE001
        return "?"


def save_project(path: str | Path, *, src: Image.Image,
                 preset_dict: dict, preset_name: str = "",
                 src_name: str = "", envelopes: dict | None = None,
                 morph: list | None = None,
                 clip_ref: dict | None = None,
                 background: Image.Image | None = None,
                 background_name: str = "") -> Path:
    """Write a `.trakk` bundle. Returns the path. Raises on I/O errors."""
    out = Path(path)
    if out.suffix.lower() != ".trakk":
        out = out.with_suffix(".trakk")
    morph = list(morph or [])
    meta = []
    for i, m in enumerate(morph):
        meta.append({
            "file": f"morph_{i}.png",
            "name": str((m or {}).get("name", f"morph_{i}")),
            "fx": float((m or {}).get("fx", 50.0)),
            "fy": float((m or {}).get("fy", 50.0)),
            "zoom": float((m or {}).get("zoom", 1.0)),
            "repeat": int((m or {}).get("repeat", 1)),
        })
    doc = {
        "format": FORMAT_VERSION,
        "app": _app_version(),
        "preset_name": str(preset_name or ""),
        "src_name": str(src_name or "trakkart_cover"),
        "preset": dict(preset_dict or {}),
        "envelopes": dict(envelopes or {}),
        "morph": meta,
        "clip": dict(clip_ref) if clip_ref else None,
        "background": ({"file": "background.png", "name": str(background_name or "")}
                       if background is not None else None),
    }
    out.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr(PROJECT_JSON, json.dumps(doc, indent=2))
        buf = io.BytesIO()
        src.save(buf, format="PNG")
        z.writestr(SOURCE_PNG, buf.getvalue())
        for i, m in enumerate(morph):
            img = (m or {}).get("img")
            if img is None:
                continue
            mb = io.BytesIO()
            img.save(mb, format="PNG")
            z.writestr(f"morph_{i}.png", mb.getvalue())
        if background is not None:
            bb = io.BytesIO()
            background.convert("RGB").save(bb, format="PNG")
            z.writestr("background.png", bb.getvalue())
    return out


def load_project(path: str | Path) -> dict:
    """Read a `.trakk` bundle. Missing media -> `warnings`, rest loads."""
    src_path = Path(path)
    if not src_path.exists():
        raise FileNotFoundError(f"project not found: {src_path}")
    try:
        zf = zipfile.ZipFile(src_path, "r")
    except zipfile.BadZipFile as e:
        raise ValueError(f"not a .trakk bundle: {src_path}") from e
    with zf:
        try:
            doc = json.loads(zf.read(PROJECT_JSON).decode("utf-8"))
        except (KeyError, ValueError, UnicodeDecodeError) as e:
            raise ValueError(f"bad project.json in {src_path}") from e
        if not isinstance(doc, dict) or doc.get("format") != FORMAT_VERSION:
            raise ValueError(
                f"unsupported .trakk format in {src_path} "
                f"(format={doc.get('format') if isinstance(doc, dict) else '?'}, "
                f"want {FORMAT_VERSION})")
        warnings: list[str] = []
        from app.services.image_io import decode_keep_alpha

        try:
            src = decode_keep_alpha(io.BytesIO(zf.read(SOURCE_PNG)))
            src.load()
        except KeyError as e:
            raise ValueError(f"{src_path} has no {SOURCE_PNG}") from e
        morph = []
        for m in doc.get("morph") or []:
            fname = str((m or {}).get("file", ""))
            try:
                img = Image.open(io.BytesIO(zf.read(fname))).convert("RGB")
                img.load()
            except KeyError:
                warnings.append(f"morph '{(m or {}).get('name', fname)}' missing: skipped")
                continue
            morph.append({
                "img": img,
                "name": str((m or {}).get("name", fname)),
                "fx": float((m or {}).get("fx", 50.0)),
                "fy": float((m or {}).get("fy", 50.0)),
                "zoom": float((m or {}).get("zoom", 1.0)),
                "repeat": int((m or {}).get("repeat", 1)),
            })
        clip_ref = doc.get("clip")
        if clip_ref is not None and not isinstance(clip_ref, dict):
            warnings.append("clip ref malformed: dropped")
            clip_ref = None
        bg_img = None
        bg_name = ""
        bg_ref = doc.get("background")
        if isinstance(bg_ref, dict) and bg_ref.get("file"):
            fname = str(bg_ref.get("file"))
            bg_name = str(bg_ref.get("name") or "")
            try:
                bg_img = decode_keep_alpha(io.BytesIO(zf.read(fname))).convert("RGB")
                bg_img.load()
            except (KeyError, OSError, ValueError):
                warnings.append(f"background '{bg_name or fname}' missing: skipped")
                bg_img = None
        elif bg_ref is not None:
            warnings.append("background ref malformed: dropped")
    return {
        "src": src,
        "preset_dict": dict(doc.get("preset") or {}),
        "preset_name": str(doc.get("preset_name") or ""),
        "src_name": str(doc.get("src_name") or "trakkart_cover"),
        "envelopes": dict(doc.get("envelopes") or {}),
        "morph": morph,
        "clip_ref": clip_ref,
        "bg_img": bg_img,
        "bg_name": bg_name,
        "warnings": warnings,
        "app_version": str(doc.get("app") or "?"),
    }


__all__ = ["FORMAT_VERSION", "load_project", "save_project"]
