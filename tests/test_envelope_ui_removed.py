"""Envelope UI removal pin (cleanup Task 6, ruling R4).

The envelope ENGINE (`app.envelopes`: normalize/eval/frame_values) is live —
`anim/frames.py`, `clip_dither.py`, `clip_mux.py` call it per frame, and the
session dict `win._envelopes` still round-trips through .trakk projects.
The envelope UI wiring (`app/ui/envelope_controller.py`: builder + widget
sync helpers) was dead: the builder was never called, so no `cmb_env_*` /
`spn_env_*` widgets ever existed and `read_envelopes` always returned {}.
This test pins that split: engine imports fine, UI module is gone.
"""

from __future__ import annotations


def test_envelope_engine_still_live():
    from app.envelopes import frame_values, normalize_envelopes

    env = normalize_envelopes({"grain": {"kind": "flat", "value": 40}})
    assert frame_values(env, 0.5, {"grain": 0.0})["grain"] == 40.0


def test_no_envelope_ui_wiring():
    import importlib

    import pytest

    with pytest.raises(ImportError):
        importlib.import_module("app.ui.envelope_controller")
