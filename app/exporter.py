"""TRAKKART export: user-chosen size + format (classic editor style).

New model: ONE main image (configurable long side + format) +
optional extras (1080p thumb, SVG, GIF, metadata). `export_bundle()`
stays as the intact legacy engine (`export_with_options` does NOT use
it; batch migrates to the new one via preset).

Thin re-export facade (SPLIT Task K): the logic lives in focused
group modules (`export_names` = sizes/formats/suffixes/file stems,
`export_estimate` = selection/options/filenames/plan/estimates --
named so to avoid confusion with the existing `app/ui/export_plan.py`
dialog UI, `export_writers` = raster/tiff/bundle/legacy/attach/thumb/icc);
this module keeps every name ever used outside (including the privates
`_main_dims`, `_save_raster`, `_unique_base`, `_raster_keys`,
`_srgb_icc_bytes` and the `ExportSelection`/`ExportOptions` classes) so
no importer or monkeypatch changes behaviour.
"""

from __future__ import annotations

from app.export_estimate import (
    ExportOptions, ExportSelection, _estimate_bytes, _main_dims,
    _raster_keys, _unique_base, bundle_filenames, plan_export,
)
from app.export_names import (
    APNG_SUFFIX, EXPORT_FORMATS, MAX_SIDE, MIN_SIDE, MP4_SUFFIX,
    OVERWRITE_MODES, SIZE_PRESETS, SUFFIXES, THUMB_LONG_SIDE,
    THUMB_SHORT_SIDE, TIFF_SUFFIX, WEBP_SUFFIX, _FORMAT_EXT, _raster_name,
    apng_name, mp4_name, sanitize_base, tiff_name, webp_name,
)
from app.export_writers import (
    _LEGACY_SUFFIXES, _SRGB_ICC_BLOB, _SRGB_ICC_DONE, _attach_anim,
    _attach_meta, _attach_vector, _fit_anim_to_doc, _info_base, _save_raster,
    _srgb_icc_bytes, _thumb_image, _write_bundle, _write_legacy_bundle,
    _write_raster, estimate_tiff, export_bundle, export_with_options,
    resolve_out, save_tiff_still,
)
# Note: `_SRGB_ICC_BLOB`/`_SRGB_ICC_DONE` are import-time snapshots for
# inventory completeness; the live cache lives in `export_writers` and
# every reader goes through `_srgb_icc_bytes()`, so output is unaffected.

__all__ = ["OVERWRITE_MODES", "EXPORT_FORMATS", "SIZE_PRESETS",
           "MIN_SIDE", "MAX_SIDE", "THUMB_LONG_SIDE", "THUMB_SHORT_SIDE",
           "SUFFIXES", "MP4_SUFFIX", "WEBP_SUFFIX", "APNG_SUFFIX",
           "TIFF_SUFFIX", "mp4_name", "webp_name", "apng_name",
           "tiff_name", "save_tiff_still", "estimate_tiff",
           "sanitize_base", "ExportSelection", "ExportOptions",
           "bundle_filenames", "plan_export",
           "export_with_options", "export_bundle", "resolve_out",
           "_FORMAT_EXT", "_raster_name", "_raster_keys",
           "_unique_base", "_estimate_bytes", "_main_dims",
           "_SRGB_ICC_BLOB", "_SRGB_ICC_DONE", "_srgb_icc_bytes",
           "_save_raster", "_thumb_image", "_write_raster",
           "_info_base", "_attach_vector", "_attach_anim",
           "_attach_meta", "_fit_anim_to_doc", "_write_bundle",
           "_LEGACY_SUFFIXES", "_write_legacy_bundle"]
