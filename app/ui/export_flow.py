"""Export flow: dialog orchestration + full-res render + bundle + history.

Classic behavior: Quick export reuses the last config; the first run (no prefs)
always opens the dialog. State and widgets stay on MainWindow; this module
holds the behavior. The window keeps `export()` / `_run_export()` /
`_estimate_vector_cells()` by delegation.

Thin re-export facade (SPLIT Task H): the logic lives in focused
group modules; this module keeps every name ever used outside
(including the privates `_gif_opts_from_prefs`, `_run_kwargs`,
`_clip_info_for_dialog`, `_wants_stills`, `_run_clip_exports` and
`_snapshot_morph`) so no importer or monkeypatch changes behaviour.
"""

from __future__ import annotations

from app.ui.export_flow_clip import _run_clip_exports
from app.ui.export_flow_dialog import _clip_info_for_dialog, export
from app.ui.export_flow_done import (
    _morph_imgs, _snapshot_morph, estimate_vector_cells, morph_src_for_mode,
    on_export_done, on_export_error, resolve_collision, show_exported,
)
from app.ui.export_flow_opts import (
    _dialog_kwargs, _extra_flags, _gif_opts_from_prefs, _gif_opts_from_preset,
    _run_kwargs,
)
from app.ui.export_flow_stills import _run_export_sync, _wants_stills, run_export

__all__ = ["_gif_opts_from_prefs", "_gif_opts_from_preset", "_extra_flags",
           "_run_kwargs", "_dialog_kwargs", "_clip_info_for_dialog",
           "export", "resolve_collision", "show_exported",
           "estimate_vector_cells", "_morph_imgs", "morph_src_for_mode",
           "_snapshot_morph", "on_export_done", "on_export_error",
           "_wants_stills", "_run_clip_exports", "_run_export_sync",
           "run_export"]
