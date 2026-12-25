"""TRAKKART presets — JSON in presets/ (bundled + user).

Thin re-export facade (SPLIT F): the schema lives in app.preset_schema,
the Preset model in app.preset_model, the store IO in app.preset_store
and the metadata mapping in app.preset_metadata.
This module holds no logic; every name below is the same object
(identity preserved: `isinstance`/`is` safe).

Format: {"name", "method", "palette", "pixel_size", "threshold"}.
Bundled ones are created if missing (never overwrite user edits).
"""

from __future__ import annotations

from app.preset_model import Preset as Preset
from app.preset_schema import FIELDS as FIELDS
from app.preset_schema import SCHEMA_VERSION as SCHEMA_VERSION
from app.preset_schema import _DYNAMIC_CHOICES as _DYNAMIC_CHOICES
from app.preset_schema import _Field as _Field
from app.preset_schema import _canvas_ratios as _canvas_ratios
from app.preset_schema import _coerce as _coerce
from app.preset_schema import _field_default as _field_default
from app.preset_store import BUNDLED as BUNDLED
from app.preset_store import PRESETS_DIR as PRESETS_DIR
from app.preset_store import _BUNDLED_DIR as _BUNDLED_DIR
from app.preset_store import _default_dir as _default_dir
from app.preset_store import _safe_name as _safe_name
from app.preset_store import _seam as _seam  # noqa: F401 — canonical patch point: tests patch PRESETS_DIR here, never in preset_store
from app.preset_store import _stems as _stems
from app.preset_store import _user_dir as _user_dir
from app.preset_store import delete_preset as delete_preset
from app.preset_store import ensure_bundled as ensure_bundled
from app.preset_store import list_presets as list_presets
from app.preset_store import load_preset as load_preset
from app.preset_store import preset_from_metadata as preset_from_metadata
from app.preset_store import save_preset as save_preset

__all__ = [
    "BUNDLED",
    "FIELDS",
    "PRESETS_DIR",
    "SCHEMA_VERSION",
    "Preset",
    "_BUNDLED_DIR",
    "_DYNAMIC_CHOICES",
    "_Field",
    "_canvas_ratios",
    "_coerce",
    "_default_dir",
    "_field_default",
    "_safe_name",
    "_stems",
    "_user_dir",
    "delete_preset",
    "ensure_bundled",
    "list_presets",
    "load_preset",
    "preset_from_metadata",
    "save_preset",
]
