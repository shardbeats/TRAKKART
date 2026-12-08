"""BINDINGS split pin (cleanup Task 9): table moved, object identity kept.

`app/ui/params_bindings.py` owns the BINDINGS table + its widget
getters/setters; `app/ui/params_build.py` imports it for the
build/apply/read/write paths. Identity (not equality) proves the move
is pure: every consumer reads the same tuple object.
"""

from __future__ import annotations


def test_bindings_is_same_object():
    from app.ui import params_bindings as b
    from app.ui import params_build as p

    assert b.BINDINGS is p.BINDINGS


def test_facade_still_exports_bindings():
    from app.ui import params_bindings as b
    from app.ui import params_controller as pc

    assert pc.BINDINGS is b.BINDINGS
    assert pc.build_params_dict is not None
    assert pc.gif_anim_mode is b.gif_anim_mode
