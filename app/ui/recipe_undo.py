"""Recipe undo controller: note/apply/undo/redo over the preset recipe."""

from __future__ import annotations


# ------------------------------------------------------------------
# Recipe undo + method stepping (MainWindow facade keeps the names).
# Bodies moved here in R2: the recipe IS the preset, the method combo
# lives in the DITHER page this module already owns. Behavior unchanged.
# ------------------------------------------------------------------
def note_recipe(win) -> None:
    """Snapshot the recipe into undo (2s coalescing: one drag = one step)."""
    import time

    if getattr(win, "_applying_recipe", False):
        return  # undo/redo/load itself applies: do not version that
    if win.src is None:
        return
    cur = win.current_params().to_dict()
    try:
        name = str(win.cmb_preset.currentText())
    except Exception:  # noqa: BLE001
        name = ""
    if win._last_recipe is not None and win._last_recipe == cur:
        return
    now = time.monotonic()
    if win._last_recipe is not None and now - win._last_recipe_t < 2.0:
        return  # inside the drag: pre-drag kept in last
    if win._last_recipe is not None:
        win._recipe_undo.push(win._last_recipe, getattr(win, "_last_recipe_name", ""))
    win._last_recipe = cur
    win._last_recipe_name = name
    win._last_recipe_t = now


def apply_recipe_state(win, state: dict, name: str) -> None:
    from app.presets import Preset

    win._applying_recipe = True
    try:
        win._apply_preset_obj(Preset.from_dict(state), name=name or None)
    finally:
        win._applying_recipe = False
    win._last_recipe = win.current_params().to_dict()
    try:
        win._last_recipe_name = str(win.cmb_preset.currentText())
    except Exception:  # noqa: BLE001
        win._last_recipe_name = ""
    import time

    win._last_recipe_t = time.monotonic()


def undo_recipe(win) -> None:
    """Undo the last recipe change (Ctrl+Shift+Z)."""
    try:
        cur = win.current_params().to_dict()
        name = str(win.cmb_preset.currentText())
    except Exception:  # noqa: BLE001
        return
    try:
        got = win._recipe_undo.undo(cur, name)
    except Exception:  # noqa: BLE001
        return
    if got is None:
        win._status("Nothing to undo (recipe)")
        return
    state, nm = got
    try:
        apply_recipe_state(win, state, nm)
    except Exception:  # noqa: BLE001
        return
    win._status("Undone recipe change (Ctrl+Shift+Y to redo)")


def redo_recipe(win) -> None:
    """Redo the recipe change (Ctrl+Shift+Y)."""
    try:
        cur = win.current_params().to_dict()
        name = str(win.cmb_preset.currentText())
    except Exception:  # noqa: BLE001
        return
    try:
        got = win._recipe_undo.redo(cur, name)
    except Exception:  # noqa: BLE001
        return
    if got is None:
        win._status("Nothing to redo (recipe)")
        return
    state, nm = got
    try:
        apply_recipe_state(win, state, nm)
    except Exception:  # noqa: BLE001
        return
    win._status("Redone recipe change")
