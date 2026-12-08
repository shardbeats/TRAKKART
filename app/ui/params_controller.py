"""Params/preset controller: thin re-export facade (SIM Task A split).

Single source of truth for reading the panel (build_params) and applying
a preset back to the widgets (apply_preset). State and widgets stay on
MainWindow; behavior now lives in focused modules:

- :mod:`app.ui.params_bindings` — BINDINGS table + widget getters/setters
  (``gif_anim_mode`` moved along: ``_video_mode_get`` reads it).
- :mod:`app.ui.params_build` — pure preset assembly
  (``build_params*``), widget apply (``apply_preset*``), doc/motif/ascii
  readers, canvas + preset management.
- :mod:`app.ui.morph_chain` — morph playlist ops + anim visibility sync.
- :mod:`app.ui.recipe_undo` — recipe undo controller (note/apply/undo/redo).
- :mod:`app.ui.method_stepping` — method stepping + method-gated sync.

This module keeps the same public names by delegation so existing
``params_controller.<name>`` import sites keep working untouched.
"""

from __future__ import annotations

from app.ui.method_stepping import (  # noqa: F401
    step_method,
    sync_method_widgets,
    use_ordered_method,
)
from app.ui.morph_chain import (  # noqa: F401
    _sync_morph_list_ui,
    clear_morph_image,
    ensure_morph_budget,
    morph_chain_data,
    morph_images,
    move_morph_selected,
    on_morph_selected,
    open_morph_crop,
    pick_morph_image,
    remove_morph_selected,
    set_morph_repeat,
    sync_anim_ui,
    update_morph_short_hint,
)
from app.ui.params_binding import anim_combo_int  # noqa: F401
from app.ui.params_bindings import (  # noqa: F401
    _anim_combo,
    _border_color_get,
    _border_color_set,
    _brand_get,
    _brand_set,
    _check,
    _combo,
    _dspin,
    _duo_mid_get,
    _duo_mid_set,
    _glow_radius_get,
    _glow_radius_set,
    _lin_get,
    _lin_set,
    _lpi_get,
    _lpi_set,
    _morph_loop_get,
    _morph_loop_set,
    _norms,
    _pingpong_get,
    _pingpong_set,
    _scan_get,
    _scan_set,
    _serp_get,
    _serp_set,
    _shade_get,
    _shade_set,
    _slider,
    _spin,
    _video_mode_get,
    _video_mode_set,
    BINDINGS,
    gif_anim_mode,
    ratio_value_of,
    set_ratio_label,
)
from app.ui.params_build import (  # noqa: F401
    _coerce_kind,
    _kinds,
    apply_preset,
    apply_preset_obj,
    build_params,
    build_params_dict,
    build_params_from_dict,
    current_adjust,
    doc_dims,
    doc_size,
    gif_anim_fps,
    gif_anim_frames,
    gif_anim_pingpong,
    gif_anim_size,
    import_metadata,
    on_canvas_link,
    on_canvas_wh_changed,
    on_preset_changed,
    on_ratio_preset,
    read_ascii,
    read_motif,
    read_riso,
    read_stencil,
    read_warp,
    refresh_presets,
    save_current_preset,
    set_anim_combo,
    share_export,
    share_import,
    share_pack_export,
    share_pack_import,
    sync_docdims,
    valid_slice_bands,
    write_ascii,
    write_motif,
    write_riso,
    write_stencil,
    write_warp,
)
from app.ui.recipe_undo import (  # noqa: F401
    apply_recipe_state,
    note_recipe,
    redo_recipe,
    undo_recipe,
)
