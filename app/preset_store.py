"""Preset store: bundled/user preset JSON IO (moved verbatim from app/presets.py).

Owns PRESETS_DIR/_BUNDLED_DIR, BUNDLED, ensure/save/load/list/delete.
Metadata mapping lives in app.preset_metadata and is re-exported here.
The model lives in app.preset_model, the schema in app.preset_schema;
app.presets re-exports everything.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

from app.preset_metadata import META_EXEMPT, META_MAP, preset_from_metadata  # noqa: F401
from app.preset_model import Preset


PRESETS_DIR = Path(__file__).resolve().parent.parent / "presets"

_BUNDLED_DIR = PRESETS_DIR  # repo copy (frozen: _MEIPASS, read-only seed)


def _user_dir() -> Path:
    """Writable user dir (data/presets). Frozen-safe; explicit arg wins."""
    from app.paths import get_presets_dir

    return get_presets_dir()


def _default_dir() -> Path:
    # Test seam: a monkeypatched PRESETS_DIR keeps working as the default.
    # Values are read through the app.presets facade (see _seam).
    _presets_dir, _bundled_dir = _seam()
    if _presets_dir != _bundled_dir:
        return Path(_presets_dir)
    return _user_dir()


BUNDLED: dict[str, dict] = {
    "SLIME_FS": {"method": "floyd", "palette": "SLIME", "pixel_size": 2, "threshold": 128},
    "VAPOR_BAYER8": {"method": "bayer8", "palette": "VAPOR", "pixel_size": 3, "threshold": 128},
    "EMBER_BW": {"method": "floyd", "palette": "BW", "pixel_size": 2, "threshold": 128},
    "CRT_HARD": {"method": "bayer4", "palette": "BW", "pixel_size": 4, "threshold": 160},
    "ASH_WIND": {"method": "bayer8", "palette": "BW", "pixel_size": 3, "threshold": 128,
                 "dissolve_mode": "wind", "dissolve_amount": 1.0, "dissolve_seed": 53596,
                 "dissolve_wind_x": 140.0, "dissolve_wind_y": -50.0, "dissolve_speed": 1.0},
    "DUST_RANDOM": {"method": "floyd", "palette": "BW", "pixel_size": 2, "threshold": 128,
                    "dissolve_mode": "random", "dissolve_amount": 1.0, "dissolve_seed": 12345,
                    "dissolve_speed": 1.0},
    "CANVAS_916": {"method": "bayer8", "palette": "BW", "pixel_size": 3, "threshold": 128,
                   "ratio": "9:16", "export_size": 1920,
                   "gif_mode": "dissolve", "gif_frames": 64, "gif_fps": 30,
                   "dissolve_hold": 2.7, "dissolve_loop": True},
    "SPOTIFY_916": {"method": "bayer8", "palette": "BW", "pixel_size": 3, "threshold": 128,
                    "ratio": "9:16", "export_size": 1024,
                    "gif_mode": "dissolve", "gif_frames": 64, "gif_fps": 30,
                    "dissolve_hold": 1.5, "dissolve_loop": True},
    "YT_THUMB": {"method": "bayer8", "palette": "BW", "pixel_size": 3, "threshold": 128,
                 "ratio": "16:9", "export_size": 1280},
    "DISTRO_3000": {"method": "bayer8", "palette": "BW", "pixel_size": 3, "threshold": 128,
                    "ratio": "1:1", "export_size": 3000,
                    "export_format": "jpg", "export_quality": 90},
    "APPLE_MOTION": {"method": "bayer8", "palette": "BW", "pixel_size": 3, "threshold": 128,
                     "ratio": "1:1", "export_size": 4000,
                     "gif_mode": "dissolve", "gif_frames": 64, "gif_fps": 24,
                     "dissolve_loop": True},
    "APPLE_MOTION_TALL": {"method": "bayer8", "palette": "BW", "pixel_size": 3, "threshold": 128,
                          "ratio": "3:4", "export_size": 3000,
                          "gif_mode": "dissolve", "gif_frames": 64, "gif_fps": 24,
                          "dissolve_loop": True},
    "SQUARE_11": {"method": "bayer8", "palette": "BW", "pixel_size": 3, "threshold": 128,
                  "ratio": "1:1", "export_size": 1080},
    "PORTRAIT_45": {"method": "bayer8", "palette": "BW", "pixel_size": 3, "threshold": 128,
                    "ratio": "4:5", "export_size": 1350},
    "EMBER_RISE": {"method": "floyd", "palette": "BW", "pixel_size": 2, "threshold": 128,
                   "dissolve_mode": "rise", "dissolve_amount": 1.0, "dissolve_seed": 53596,
                   "dissolve_speed": 1.0},
    "GRAVITY_DROP": {"method": "bayer8", "palette": "BW", "pixel_size": 3, "threshold": 128,
                     "dissolve_mode": "rain", "dissolve_amount": 1.0, "dissolve_seed": 53596,
                     "dissolve_speed": 1.0},
    "POUR_FAKE": {"method": "bayer8", "palette": "BW", "pixel_size": 3, "threshold": 128,
                  "dissolve_mode": "flow", "dissolve_stagger": "rank",
                  "dissolve_amount": 0.5, "dissolve_seed": 777,
                  "dissolve_speed": 1.0},
    "POUR_ARC": {"method": "bayer8", "palette": "BW", "pixel_size": 3, "threshold": 128,
                 "dissolve_mode": "wind", "dissolve_stagger": "sweep",
                 "dissolve_amount": 0.8, "dissolve_seed": 53596,
                 "dissolve_speed": 1.0, "dissolve_travel": 1.0,
                 "dissolve_path": "arc"},
    "INK_SWIRL": {"method": "bayer8", "palette": "SLIME", "pixel_size": 3, "threshold": 128,
                  "dissolve_mode": "flow", "dissolve_stagger": "rank",
                  "dissolve_amount": 0.8, "dissolve_seed": 777,
                  "dissolve_speed": 1.0, "dissolve_travel": 1.0,
                  "dissolve_path": "swirl", "dissolve_tint": 1.0},
    "GHOST_BRAID": {"method": "bayer8", "palette": "BW", "pixel_size": 3, "threshold": 128,
                    "dissolve_mode": "stream", "dissolve_stagger": "rank",
                    "dissolve_amount": 0.8, "dissolve_seed": 4242,
                    "dissolve_speed": 1.0, "dissolve_travel": 1.0,
                    "dissolve_path": "braid", "dissolve_trail": 6},
    "HECKEL_SHADE": {"method": "bayer8", "palette": "BW", "pixel_size": 3, "threshold": 128,
                     "dissolve_mode": "spiral", "dissolve_stagger": "radial",
                     "dissolve_amount": 0.8, "dissolve_seed": 53596,
                     "dissolve_speed": 1.0, "dissolve_travel": 1.0,
                     "dissolve_path": "pour", "dissolve_dotsize": 3,
                     "dissolve_shade": True},
}


def _safe_name(name: str) -> str:
    from app.names import safe_stem

    return safe_stem(name, "preset")


def _seam():
    """(PRESETS_DIR, _BUNDLED_DIR) honoring facade-level test patches.

    Tests patch `app.presets.PRESETS_DIR` (the facade re-exports the
    canonical values defined here), so the store reads them back through
    the facade module at call time instead of its own globals.
    Unpatched, both bindings are the same objects defined below.
    """
    _facade = sys.modules.get("app.presets")
    if _facade is None:
        return PRESETS_DIR, _BUNDLED_DIR
    return (getattr(_facade, "PRESETS_DIR", PRESETS_DIR),
            getattr(_facade, "_BUNDLED_DIR", _BUNDLED_DIR))


def ensure_bundled(presets_dir: Path | None = None) -> list[str]:
    """Create missing bundled presets. Returns created names."""
    d = Path(presets_dir) if presets_dir else _default_dir()
    d.mkdir(parents=True, exist_ok=True)
    created: list[str] = []
    for name, params in BUNDLED.items():
        path = d / f"{name}.json"
        if not path.exists():
            p = Preset(name=name, **params)
            p.validate()
            path.write_text(json.dumps(p.to_dict(), indent=2), encoding="utf-8")
            created.append(name)
    return created


def save_preset(preset: Preset, presets_dir: Path | None = None) -> Path:
    preset.validate()
    if not preset.name.strip():
        raise ValueError("preset needs a name")
    d = Path(presets_dir) if presets_dir else _default_dir()
    d.mkdir(parents=True, exist_ok=True)
    path = d / f"{_safe_name(preset.name)}.json"
    path.write_text(json.dumps(preset.to_dict(), indent=2), encoding="utf-8")
    return path


def load_preset(name: str, presets_dir: Path | None = None) -> Preset:
    base = name[:-5] if name.endswith(".json") else name
    if presets_dir is not None:
        d = Path(presets_dir)
        path = d / f"{base}.json"
        if not path.exists():
            raise FileNotFoundError(f"preset does not exist: {name}")
        return Preset.from_dict(json.loads(path.read_text(encoding="utf-8")))
    # User dir first (own edits shadow bundled), repo copy as fallback.
    _presets_dir, _bundled_dir = _seam()
    if _presets_dir != _bundled_dir:
        search = [Path(_presets_dir)]  # test seam
    else:
        search = [_user_dir(), _presets_dir]
    for d in search:
        path = d / f"{base}.json"
        if path.exists():
            return Preset.from_dict(json.loads(path.read_text(encoding="utf-8")))
    raise FileNotFoundError(f"preset does not exist: {name}")


def _stems(d: Path) -> list[str]:
    if not d.exists():
        return []
    return sorted(p.stem for p in d.glob("*.json"))


def list_presets(presets_dir: Path | None = None) -> list[str]:
    if presets_dir is not None:
        return _stems(Path(presets_dir))
    _presets_dir, _bundled_dir = _seam()
    if _presets_dir != _bundled_dir:
        return _stems(Path(_presets_dir))  # test seam
    return sorted(set(_stems(_user_dir())) | set(_stems(_presets_dir)))


def delete_preset(name: str, presets_dir: Path | None = None) -> bool:
    base = name[:-5] if name.endswith(".json") else name
    _presets_dir, _bundled_dir = _seam()
    if presets_dir is not None:
        dirs = [Path(presets_dir)]
    elif _presets_dir != _bundled_dir:
        dirs = [Path(_presets_dir)]  # test seam
    else:
        dirs = [_user_dir(), _presets_dir]
    for d in dirs:
        path = d / f"{base}.json"
        if path.exists():
            path.unlink()
            return True
    return False
