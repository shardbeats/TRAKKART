"""Modulation matrix panel: route rows + per-source editor + scrub.

Session + preset authoring UI for `app.modulation` (Tasks 1-2). Live edits
go through `sync_mod`; only preset/undo/.trakk callers use `apply_mod`.
Every public function tolerates missing widgets (`getattr(..., None)`);
`read_mod` returns {} before the panel exists (safe for `current_params`).
"""

from __future__ import annotations

MOD_SOURCE_LABELS = {"lfo1": "LFO 1", "lfo2": "LFO 2",
                     "env1": "Env 1", "env2": "Env 2",
                     "macro": "Macro", "sh": "S&H"}

MOD_TARGET_WIDGETS = {
    "threshold": "sld_thr", "brightness": "sld_bri",
    "contrast": "sld_con", "saturation": "sld_sat",
    "midtones": "sld_mid", "highlights": "sld_high",
    "pre_blur": "sld_blur", "pre_hue": "sld_hue",
    "pre_smooth": "sld_smooth", "glow_radius": "sld_glowrad",
    "glow_intensity": "sld_glow", "grain": "sld_grain",
    "grain_shadows": "sld_grain_shadows", "detail": "sld_detail",
    "vignette": "sld_vig", "color_blend": "sld_color_blend",
    "duotone_mid": "sld_duo_mid", "split_tone": "sld_split",
    "fade": "sld_fade", "dust": "sld_dust", "jpeg": "sld_jpeg",
    "post_blur": "sld_postblur", "drift_amount": "sld_drift",
    "drift_position": "sld_drift_position", "motion_amount": "sld_motion",
    "paste_opacity": "sld_paste_op", "bg_angle": "sld_bg_angle",
    "bg_scale": "sld_bg_scale",
}

_HINT_BAKED = "Dissolve/Morph bake the matrix at t=0 (the dither is made once)."
_HINT_CLIP = "Clip: matrix is live per frame (motion_amount is still-only)."
_HINT_STILLS = "Stills render at t=0; Scrub previews other times."


def _schedule(win) -> None:
    try:
        win._schedule_refresh()
    except Exception:  # noqa: BLE001
        pass


def init_mod(win) -> None:
    """Ensure session state exists (idempotent; extra calls are harmless)."""
    from app.modulation import normalize_mod

    try:
        win._mod = normalize_mod(getattr(win, "_mod", None))
    except Exception:  # noqa: BLE001
        win._mod = {}
    win._mod_scrub = 0.0
    win._mod_source_cfg = {}
    if getattr(win, "_mod_routes", None) is None:
        win._mod_routes = []
    win._mod_syncing = False
    if getattr(win, "_mod_edit_selected", None) is None:
        win._mod_edit_selected = "lfo1"


def _read_row_routes(win) -> list:
    rows = getattr(win, "_mod_routes", None)
    if not rows:
        return []
    out = []
    for row in rows:
        try:
            src = row.get("source")
            tgt = row.get("target")
            dep = row.get("depth")
            cur = row.get("curve")
            if src is None or tgt is None or dep is None or cur is None:
                continue
            out.append({"source": str(src.currentText()),
                        "target": str(tgt.currentText()),
                        "depth": float(dep.value()),
                        "curve": str(cur.currentText())})
        except Exception:  # noqa: BLE001
            continue
    return out


def read_mod(win) -> dict:
    """Widgets -> canonical matrix. {} before the panel exists. Never raises."""
    try:
        if getattr(win, "_mod_routes", None) is None:
            return {}
        from app.modulation import normalize_mod

        routes = _read_row_routes(win)
        cfg = getattr(win, "_mod_source_cfg", None)
        sources = dict(cfg) if isinstance(cfg, dict) else {}
        return normalize_mod({"routes": routes, "sources": sources})
    except Exception:  # noqa: BLE001
        return {}


def _capture_editor(win, selected: str | None = None) -> None:
    """Store the visible source editor into `win._mod_source_cfg`."""
    try:
        cmb = getattr(win, "cmb_mod_edit_source", None)
        sel = selected or (str(cmb.currentText()) if cmb is not None else None)
        if not sel:
            sel = getattr(win, "_mod_edit_selected", "lfo1") or "lfo1"
        cfg = getattr(win, "_mod_source_cfg", None)
        if not isinstance(cfg, dict):
            cfg = {}
        else:
            cfg = dict(cfg)
        if sel in ("lfo1", "lfo2"):
            shape_cmb = getattr(win, "cmb_mod_shape", None)
            loops = getattr(win, "spn_mod_loops", None)
            phase = getattr(win, "spn_mod_phase", None)
            bipolar = getattr(win, "chk_mod_bipolar", None)
            if shape_cmb is None:
                return
            from app.modulation import LFO_SHAPES, SOURCE_DEFAULTS

            shape = str(shape_cmb.currentText())
            if shape not in LFO_SHAPES:
                shape = SOURCE_DEFAULTS[sel]["shape"]
            entry = {"kind": "lfo", "shape": shape,
                     "loops": float(loops.value()) if loops is not None else 1.0,
                     "phase": float(phase.value()) if phase is not None else 0.0,
                     "bipolar": bool(bipolar.isChecked()) if bipolar is not None else True}
        elif sel in ("env1", "env2"):
            loop = getattr(win, "chk_mod_loop", None)
            bipolar = getattr(win, "chk_mod_bipolar", None)
            curve = getattr(win, "curve_mod_env", None)
            if curve is None:
                return
            entry = {"kind": "env",
                     "loop": bool(loop.isChecked()) if loop is not None else True,
                     "bipolar": bool(bipolar.isChecked()) if bipolar is not None else False,
                     "points": curve.points()}
        elif sel == "macro":
            macro = getattr(win, "sld_mod_macro", None)
            if macro is None:
                return
            entry = {"kind": "macro", "value": float(macro.value()) / 100.0}
        elif sel == "sh":
            seed = getattr(win, "spn_mod_sh_seed", None)
            rate = getattr(win, "spn_mod_sh_rate", None)
            bipolar = getattr(win, "chk_mod_bipolar", None)
            if seed is None:
                return
            entry = {"kind": "sh", "seed": int(seed.value()),
                     "rate": float(rate.value()) if rate is not None else 8.0,
                     "bipolar": bool(bipolar.isChecked()) if bipolar is not None else True}
        else:
            return
        cfg[sel] = entry
        win._mod_source_cfg = cfg
    except Exception:  # noqa: BLE001
        pass


def _refresh_editor(win) -> None:
    """Push `win._mod_source_cfg` (over defaults) into the editor widgets."""
    try:
        from app.modulation import SOURCE_DEFAULTS
    except Exception:  # noqa: BLE001
        return
    try:
        cmb = getattr(win, "cmb_mod_edit_source", None)
        sel = str(cmb.currentText()) if cmb is not None else "lfo1"
        if sel not in SOURCE_DEFAULTS:
            sel = "lfo1"
        win._mod_edit_selected = sel
        cfg = getattr(win, "_mod_source_cfg", None)
        entry = dict(cfg.get(sel, {})) if isinstance(cfg, dict) else {}
        base = dict(SOURCE_DEFAULTS[sel])
        base.update(entry)
        guard = getattr(win, "_mod_syncing", False)
        win._mod_syncing = True
        try:
            shape_cmb = getattr(win, "cmb_mod_shape", None)
            if shape_cmb is not None and str(base.get("shape", "sine")):
                shape_cmb.setCurrentText(str(base.get("shape", "sine")))
            loops = getattr(win, "spn_mod_loops", None)
            if loops is not None:
                loops.setValue(float(base.get("loops", 1.0)))
            phase = getattr(win, "spn_mod_phase", None)
            if phase is not None:
                phase.setValue(float(base.get("phase", 0.0)))
            bipolar = getattr(win, "chk_mod_bipolar", None)
            if bipolar is not None:
                bipolar.setChecked(bool(base.get("bipolar", False)))
            loop = getattr(win, "chk_mod_loop", None)
            if loop is not None:
                loop.setChecked(bool(base.get("loop", True)))
            curve = getattr(win, "curve_mod_env", None)
            if curve is not None and isinstance(base.get("points"), (list, tuple)):
                curve.set_points([list(p) for p in base["points"]])
            macro = getattr(win, "sld_mod_macro", None)
            if macro is not None:
                macro.setValue(int(round(float(base.get("value", 0.5)) * 100.0)))
            seed = getattr(win, "spn_mod_sh_seed", None)
            if seed is not None:
                seed.setValue(int(base.get("seed", 1234)))
            rate = getattr(win, "spn_mod_sh_rate", None)
            if rate is not None:
                rate.setValue(float(base.get("rate", 8.0)))
            is_lfo = sel in ("lfo1", "lfo2")
            is_env = sel in ("env1", "env2")
            is_macro = sel == "macro"
            is_sh = sel == "sh"
            for attr, show in (("cmb_mod_shape", is_lfo), ("spn_mod_loops", is_lfo),
                               ("spn_mod_phase", is_lfo), ("chk_mod_loop", is_env),
                               ("curve_mod_env", is_env), ("sld_mod_macro", is_macro),
                               ("spn_mod_sh_seed", is_sh), ("spn_mod_sh_rate", is_sh)):
                w = getattr(win, attr, None)
                if w is not None:
                    try:
                        w.setVisible(show)
                    except Exception:  # noqa: BLE001
                        pass
            bip = getattr(win, "chk_mod_bipolar", None)
            if bip is not None:
                try:
                    bip.setVisible(not is_macro)
                except Exception:  # noqa: BLE001
                    pass
            title = getattr(win, "lbl_mod_editor", None)
            if title is not None:
                try:
                    title.setText(f"Source: {MOD_SOURCE_LABELS.get(sel, sel)}")
                except Exception:  # noqa: BLE001
                    pass
        finally:
            win._mod_syncing = guard
    except Exception:  # noqa: BLE001
        pass


def _rebuild_routes(win, routes: list) -> None:
    """Clear the routes box and create one row per canonical route."""
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QComboBox, QDoubleSpinBox, QHBoxLayout, QPushButton, QWidget

    from app.modulation import MOD_CURVES, MOD_SOURCES, MOD_TARGETS

    box = getattr(win, "_mod_routes_box", None)
    lay = getattr(win, "_mod_routes_layout", None)
    win._mod_routes = []
    if box is None or lay is None:
        return
    try:
        while lay.count():
            item = lay.takeAt(0)
            w = item.widget()
            if w is not None:
                w.deleteLater()
            sub = item.layout()
            if sub is not None:
                while sub.count():
                    sitem = sub.takeAt(0)
                    sw = sitem.widget()
                    if sw is not None:
                        sw.deleteLater()
    except Exception:  # noqa: BLE001
        pass
    for idx, route in enumerate(routes or []):
        try:
            row_w = QWidget()
            row = QHBoxLayout(row_w)
            row.setContentsMargins(0, 0, 0, 0)
            src = QComboBox()
            src.addItems(list(MOD_SOURCES))
            for i, sid in enumerate(MOD_SOURCES):
                try:
                    src.setItemData(i, MOD_SOURCE_LABELS.get(sid, sid), Qt.ToolTipRole)
                except Exception:  # noqa: BLE001
                    pass
            src.setCurrentText(str(route.get("source", "lfo1")))
            src.setToolTip(f"Source ({MOD_SOURCE_LABELS.get(str(route.get('source', '')), '')})")
            row.addWidget(src)
            tgt = QComboBox()
            tgt.addItems(list(MOD_TARGETS))
            for i, tid in enumerate(MOD_TARGETS):
                try:
                    tgt.setItemData(i, tid.replace("_", " ").title(), Qt.ToolTipRole)
                except Exception:  # noqa: BLE001
                    pass
            tgt.setCurrentText(str(route.get("target", "grain")))
            tgt.setToolTip(str(route.get("target", "")).replace("_", " ").title())
            row.addWidget(tgt, 1)
            dep = QDoubleSpinBox()
            dep.setRange(-100.0, 100.0)
            dep.setDecimals(1)
            dep.setSingleStep(5.0)
            dep.setValue(float(route.get("depth", 0.0)))
            dep.setFixedWidth(64)
            dep.setToolTip("Route depth in % (-100..100)")
            row.addWidget(dep)
            cur = QComboBox()
            cur.addItems(list(MOD_CURVES))
            cur.setCurrentText(str(route.get("curve", "linear")))
            cur.setToolTip("Route curve")
            row.addWidget(cur)
            btn = QPushButton("×")
            btn.setFixedWidth(28)
            btn.setToolTip("Remove this route")
            row.addWidget(btn)
            lay.addWidget(row_w)
            rec = {"source": src, "target": tgt, "depth": dep,
                   "curve": cur, "remove": btn, "box": row_w}
            win._mod_routes.append(rec)
            src.currentTextChanged.connect(lambda _t, _w=win: sync_mod(_w))
            tgt.currentTextChanged.connect(lambda _t, _w=win: sync_mod(_w))
            dep.valueChanged.connect(lambda _v, _w=win: sync_mod(_w))
            cur.currentTextChanged.connect(lambda _t, _w=win: sync_mod(_w))
            btn.clicked.connect(lambda _c=False, _w=win, _i=idx: _on_remove(_w, _i))
        except Exception:  # noqa: BLE001
            continue


def _on_remove(win, index: int) -> None:
    if getattr(win, "_mod_syncing", False):
        return
    win._mod_syncing = True
    try:
        _capture_editor(win)
        routes = _read_row_routes(win)
        if 0 <= index < len(routes):
            del routes[index]
        from app.modulation import normalize_mod

        cfg = getattr(win, "_mod_source_cfg", None)
        sources = dict(cfg) if isinstance(cfg, dict) else {}
        win._mod = normalize_mod({"routes": routes, "sources": sources})
        _rebuild_routes(win, (win._mod or {}).get("routes", []))
        _refresh_editor(win)
        mark_modulated(win)
    finally:
        win._mod_syncing = False
    _schedule(win)


def _on_add(win) -> None:
    if getattr(win, "_mod_syncing", False):
        return
    win._mod_syncing = True
    try:
        _capture_editor(win)
        routes = _read_row_routes(win)
        routes.append({"source": "lfo1", "target": "grain",
                       "depth": 25.0, "curve": "linear"})
        from app.modulation import normalize_mod

        cfg = getattr(win, "_mod_source_cfg", None)
        sources = dict(cfg) if isinstance(cfg, dict) else {}
        win._mod = normalize_mod({"routes": routes, "sources": sources})
        _rebuild_routes(win, (win._mod or {}).get("routes", []))
        _refresh_editor(win)
        mark_modulated(win)
    finally:
        win._mod_syncing = False
    _schedule(win)


def _on_edit_source_changed(win, text: str) -> None:
    if getattr(win, "_mod_syncing", False):
        return
    win._mod_syncing = True
    try:
        prev = getattr(win, "_mod_edit_selected", None)
        if prev and prev != text:
            _capture_editor(win, prev)
        win._mod_edit_selected = text
        _refresh_editor(win)
    finally:
        win._mod_syncing = False
    sync_mod(win)


def sync_mod(win) -> None:
    """Push widgets -> session matrix + badges + preview. Never raises."""
    try:
        if getattr(win, "_mod_syncing", False):
            return
        win._mod_syncing = True
        try:
            _capture_editor(win)
            win._mod = read_mod(win)
            mark_modulated(win)
        finally:
            win._mod_syncing = False
        _schedule(win)
    except Exception:  # noqa: BLE001
        pass


def apply_mod(win, mod) -> None:
    """Canonicalize, always reset scrub to 0, rebuild rows/editor/badges."""
    from app.modulation import normalize_mod

    guard = getattr(win, "_mod_syncing", False)
    win._mod_syncing = True
    try:
        try:
            canonical = normalize_mod(mod)
        except Exception:  # noqa: BLE001
            canonical = {}
        win._mod = canonical
        win._mod_scrub = 0.0
        try:
            win._mod_source_cfg = dict(canonical.get("sources", {}))
        except Exception:  # noqa: BLE001
            win._mod_source_cfg = {}
        _rebuild_routes(win, canonical.get("routes", []))
        _refresh_editor(win)
        mark_modulated(win)
        try:
            sld = getattr(win, "sld_mod_t", None)
            if sld is not None:
                sld.blockSignals(True)
                sld.setValue(0)
                sld.blockSignals(False)
            lbl = getattr(win, "lbl_mod_t", None)
            if lbl is not None:
                lbl.setText("0.00")
        except Exception:  # noqa: BLE001
            pass
    finally:
        win._mod_syncing = guard
    _schedule(win)


def clear_mod(win) -> None:
    """Reset to {} + scrub 0, clear rows/badges. Never raises."""
    guard = getattr(win, "_mod_syncing", False)
    win._mod_syncing = True
    try:
        win._mod = {}
        win._mod_scrub = 0.0
        win._mod_source_cfg = {}
        _rebuild_routes(win, [])
        _refresh_editor(win)
        mark_modulated(win)
        try:
            sld = getattr(win, "sld_mod_t", None)
            if sld is not None:
                sld.blockSignals(True)
                sld.setValue(0)
                sld.blockSignals(False)
            lbl = getattr(win, "lbl_mod_t", None)
            if lbl is not None:
                lbl.setText("0.00")
        except Exception:  # noqa: BLE001
            pass
    finally:
        win._mod_syncing = guard
    _schedule(win)


def mark_modulated(win) -> None:
    """Badge `M` on modulated knobs via MOD_TARGET_WIDGETS. Never raises."""
    try:
        from PySide6.QtWidgets import QLabel
    except Exception:  # noqa: BLE001
        return
    try:
        mod = getattr(win, "_mod", None)
        routes = mod.get("routes", []) if isinstance(mod, dict) else []
        grouped: dict[str, list] = {}
        for r in routes:
            try:
                grouped.setdefault(str(r.get("target")), []).append(r)
            except Exception:  # noqa: BLE001
                continue
        for target, attr in MOD_TARGET_WIDGETS.items():
            try:
                w = getattr(win, attr, None)
                if w is None:
                    continue
                is_mod = target in grouped
                try:
                    w.setProperty("modulated", True if is_mod else False)
                except Exception:  # noqa: BLE001
                    pass
                try:
                    st = w.style()
                    st.unpolish(w)
                    st.polish(w)
                    w.update()
                except Exception:  # noqa: BLE001
                    pass
                badge = None
                try:
                    badge = w.findChild(QLabel, "modBadge")
                except Exception:  # noqa: BLE001
                    badge = None
                if is_mod:
                    if badge is None:
                        try:
                            badge = QLabel("M", w)
                            badge.setObjectName("modBadge")
                        except Exception:  # noqa: BLE001
                            badge = None
                    if badge is not None:
                        try:
                            badge.setText("M")
                            badge.move(max(0, w.width() - 14), max(0, w.height() - 14))
                            badge.setVisible(True)
                        except Exception:  # noqa: BLE001
                            pass
                    try:
                        if w.property("origTip") is None:
                            w.setProperty("origTip", w.toolTip())
                        parts = []
                        for r in grouped[target]:
                            parts.append(f"{r.get('source')} -> "
                                         f"{float(r.get('depth', 0.0)):g}% "
                                         f"{r.get('curve', 'linear')}")
                        w.setToolTip("; ".join(parts))
                    except Exception:  # noqa: BLE001
                        pass
                elif badge is not None:
                    try:
                        badge.setVisible(False)
                    except Exception:  # noqa: BLE001
                        pass
                    try:
                        orig = w.property("origTip")
                        if orig is not None:
                            w.setToolTip(str(orig))
                            w.setProperty("origTip", None)
                    except Exception:  # noqa: BLE001
                        pass
            except Exception:  # noqa: BLE001
                continue
    except Exception:  # noqa: BLE001
        pass


def sync_live_hint(win) -> None:
    """One honest line: stills t=0 vs clip live vs dissolve/morph baked."""
    try:
        hint = getattr(win, "lbl_mod_live_hint", None)
        if hint is None:
            return
        try:
            mode = str(win._gif_anim_mode())
        except Exception:  # noqa: BLE001
            mode = ""
        is_clip = False
        try:
            from app.ui import clip_controller as _cc

            is_clip = _cc.motion_source(win) == "clip"
        except Exception:  # noqa: BLE001
            is_clip = False
        if mode in ("dissolve", "morph"):
            hint.setText(_HINT_BAKED)
        elif is_clip:
            hint.setText(_HINT_CLIP)
        else:
            hint.setText(_HINT_STILLS)
    except Exception:  # noqa: BLE001
        pass


def set_mod_scrub(win, value) -> None:
    """Clamp 0..1, update session time + label, refresh (no preset write)."""
    try:
        v = float(value)
    except (TypeError, ValueError):
        v = 0.0
    try:
        import math as _math

        if _math.isnan(v) or _math.isinf(v):
            v = 0.0
    except Exception:  # noqa: BLE001
        pass
    v = max(0.0, min(1.0, v))
    try:
        win._mod_scrub = v
    except Exception:  # noqa: BLE001
        pass
    try:
        sld = getattr(win, "sld_mod_t", None)
        if sld is not None:
            sld.blockSignals(True)
            sld.setValue(int(round(v * 100.0)))
            sld.blockSignals(False)
        lbl = getattr(win, "lbl_mod_t", None)
        if lbl is not None:
            lbl.setText(f"{v:.2f}")
    except Exception:  # noqa: BLE001
        pass
    _schedule(win)


def build_mod_section(win, layout) -> None:
    """Matrix authoring section inside the Animate details box."""
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import (QCheckBox, QComboBox, QDoubleSpinBox,
                                   QHBoxLayout, QLabel, QPushButton,
                                   QSlider, QVBoxLayout, QWidget)

    from app.modulation import LFO_SHAPES, MOD_SOURCES
    from app.ui.curve_editor import CurveEditor
    from app.ui.panels.widgets import ROW_SPACING, hlab, roll_seed, seed_row

    init_mod(win)
    if getattr(win, "_mod_built", False):
        try:
            _rebuild_routes(win, (getattr(win, "_mod", None) or {}).get("routes", []))
            _refresh_editor(win)
            mark_modulated(win)
            sync_live_hint(win)
        except Exception:  # noqa: BLE001
            pass
        return
    hlab(layout, "Modulation matrix (preset + session scrub):")
    hint = QLabel("")
    hint.setWordWrap(True)
    hint.setObjectName("subtitleLabel")
    layout.addWidget(hint)
    win.lbl_mod_live_hint = hint
    box = QWidget()
    box_lay = QVBoxLayout(box)
    box_lay.setContentsMargins(0, 0, 0, 0)
    layout.addWidget(box)
    win._mod_routes_box = box
    win._mod_routes_layout = box_lay
    win._mod_routes = []
    add = QPushButton("Add route")
    add.setToolTip("Add a source -> target route (depth in %)")
    add.clicked.connect(lambda _c=False, _w=win: _on_add(_w))
    layout.addWidget(add)
    win.btn_mod_add = add
    title = QLabel("Source: LFO 1")
    title.setWordWrap(True)
    title.setObjectName("subtitleLabel")
    layout.addWidget(title)
    win.lbl_mod_editor = title
    edit_row = QHBoxLayout()
    edit_row.setSpacing(ROW_SPACING)
    edit_row.addWidget(QLabel("Edit:"))
    cmb_edit = QComboBox()
    cmb_edit.addItems(list(MOD_SOURCES))
    cmb_edit.setCurrentText("lfo1")
    cmb_edit.setToolTip("Which source the controls below edit")
    edit_row.addWidget(cmb_edit, 1)
    layout.addLayout(edit_row)
    win.cmb_mod_edit_source = cmb_edit
    win._mod_edit_selected = "lfo1"
    shape_row = QHBoxLayout()
    shape_row.setSpacing(ROW_SPACING)
    shape_row.addWidget(QLabel("Shape:"))
    cmb_shape = QComboBox()
    cmb_shape.addItems(list(LFO_SHAPES))
    cmb_shape.setCurrentText("sine")
    cmb_shape.setToolTip("LFO waveform")
    shape_row.addWidget(cmb_shape, 1)
    chk_bip = QCheckBox("Bipolar")
    chk_bip.setChecked(True)
    chk_bip.setToolTip("Signed output (-1..1) vs unipolar (0..1)")
    shape_row.addWidget(chk_bip)
    layout.addLayout(shape_row)
    tune_row = QHBoxLayout()
    tune_row.setSpacing(ROW_SPACING)
    tune_row.addWidget(QLabel("Loops:"))
    spn_loops = QDoubleSpinBox()
    spn_loops.setRange(1.0, 8.0)
    spn_loops.setDecimals(1)
    spn_loops.setSingleStep(0.5)
    spn_loops.setValue(1.0)
    spn_loops.setMinimumWidth(88)
    spn_loops.setToolTip("LFO loops over t=0..1")
    tune_row.addWidget(spn_loops, 1)
    tune_row.addWidget(QLabel("Phase:"))
    spn_phase = QDoubleSpinBox()
    spn_phase.setRange(0.0, 1.0)
    spn_phase.setDecimals(2)
    spn_phase.setSingleStep(0.05)
    spn_phase.setValue(0.0)
    spn_phase.setMinimumWidth(88)
    spn_phase.setToolTip("LFO phase 0..1")
    tune_row.addWidget(spn_phase, 1)
    tune_row.addStretch()
    layout.addLayout(tune_row)
    win.cmb_mod_shape = cmb_shape
    win.spn_mod_loops = spn_loops
    win.spn_mod_phase = spn_phase
    win.chk_mod_bipolar = chk_bip
    env_row = QHBoxLayout()
    env_row.setSpacing(ROW_SPACING)
    chk_loop = QCheckBox("Loop")
    chk_loop.setChecked(True)
    chk_loop.setToolTip("Loop the envelope (last value = first)")
    env_row.addWidget(chk_loop)
    env_row.addStretch()
    layout.addLayout(env_row)
    win.chk_mod_loop = chk_loop
    curve = CurveEditor()
    layout.addWidget(curve)
    win.curve_mod_env = curve
    macro_row = QHBoxLayout()
    macro_row.setSpacing(ROW_SPACING)
    macro_row.addWidget(QLabel("Macro:"))
    sld_macro = QSlider(Qt.Horizontal)
    sld_macro.setRange(0, 100)
    sld_macro.setValue(50)
    sld_macro.setToolTip("Macro knob 0..1 (manual performance control)")
    macro_row.addWidget(sld_macro, 1)
    layout.addLayout(macro_row)
    win.sld_mod_macro = sld_macro
    win.spn_mod_sh_seed, win.btn_mod_sh_dice = seed_row(
        layout, win, "spn_mod_sh_seed", "btn_mod_sh_dice", "S&H seed:", 1234,
        "S&H seed", "Re-roll the S&H seed",
        lambda: roll_seed(win, "spn_mod_sh_seed", "S&H"))
    rate_row = QHBoxLayout()
    rate_row.setSpacing(ROW_SPACING)
    rate_row.addWidget(QLabel("Rate:"))
    spn_rate = QDoubleSpinBox()
    spn_rate.setRange(1.0, 32.0)
    spn_rate.setDecimals(2)
    spn_rate.setSingleStep(1.0)
    spn_rate.setValue(8.0)
    spn_rate.setFixedWidth(72)
    spn_rate.setToolTip("S&H steps over t=0..1")
    rate_row.addWidget(spn_rate)
    rate_row.addStretch()
    layout.addLayout(rate_row)
    win.spn_mod_sh_rate = spn_rate
    scrub_row = QHBoxLayout()
    scrub_row.setSpacing(ROW_SPACING)
    scrub_row.addWidget(QLabel("Scrub t:"))
    sld_t = QSlider(Qt.Horizontal)
    sld_t.setRange(0, 100)
    sld_t.setValue(0)
    sld_t.setToolTip("Session preview time 0..1 (does NOT persist to the preset)")
    scrub_row.addWidget(sld_t, 1)
    lbl_t = QLabel("0.00")
    lbl_t.setObjectName("valueLabel")
    lbl_t.setMinimumWidth(40)
    scrub_row.addWidget(lbl_t)
    layout.addLayout(scrub_row)
    win.sld_mod_t = sld_t
    win.lbl_mod_t = lbl_t
    for w, sig in ((cmb_shape, "currentTextChanged"),
                   (chk_bip, "stateChanged"), (chk_loop, "stateChanged")):
        try:
            getattr(w, sig).connect(lambda *_a, _w=win: sync_mod(_w))
        except Exception:  # noqa: BLE001
            pass
    for w in (spn_loops, spn_phase, win.spn_mod_sh_seed, spn_rate):
        try:
            w.valueChanged.connect(lambda *_a, _w=win: sync_mod(_w))
        except Exception:  # noqa: BLE001
            pass
    try:
        sld_macro.valueChanged.connect(lambda *_a, _w=win: sync_mod(_w))
    except Exception:  # noqa: BLE001
        pass
    try:
        curve.pointsChanged.connect(lambda _w=win: sync_mod(_w))
    except Exception:  # noqa: BLE001
        pass
    try:
        sld_t.valueChanged.connect(lambda v, _w=win: set_mod_scrub(_w, float(v) / 100.0))
    except Exception:  # noqa: BLE001
        pass
    try:
        cmb_edit.currentTextChanged.connect(lambda t, _w=win: _on_edit_source_changed(_w, str(t)))
    except Exception:  # noqa: BLE001
        pass
    win._mod_built = True
    try:
        _rebuild_routes(win, [])
        _refresh_editor(win)
        mark_modulated(win)
        sync_live_hint(win)
    except Exception:  # noqa: BLE001
        pass
    try:
        vm = getattr(win, "cmb_video_mode", None)
        if vm is not None:
            vm.currentTextChanged.connect(lambda _t, _w=win: sync_live_hint(_w))
    except Exception:  # noqa: BLE001
        pass


__all__ = ["MOD_SOURCE_LABELS", "MOD_TARGET_WIDGETS", "init_mod", "read_mod",
           "sync_mod", "clear_mod", "apply_mod", "build_mod_section",
           "set_mod_scrub", "sync_live_hint", "mark_modulated"]
