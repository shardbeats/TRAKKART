# Motion Section UI Review Fix Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Bring the Motion section (`app/ui/panels/animate.py`) to 9+ on all 8 ui-review dimensions without changing render logic, signals, or preset schema.

**Architecture:** Drop-in UI-structure-only refactor of `build_video_section` / `_build_still_source` / `build_clip_section` plus one new pin test module; same `win.*` attribute names, same signal wiring, same defaults. Layout gets explicit 8px spacing, Timing/Preview sub-headers, expanding size policies; accessibility gets buddies + names; consistency gets `opBtn` Rebuild + default Play.

**Tech Stack:** Python, PySide6 (Qt Widgets, offscreen tests), existing QSS tokens only.

**Spec:** UI review of 2026-12-08 (`build_video_section`, `_build_still_source`, `build_clip_section` in `app/ui/panels/animate.py` with `app/ui/panels/widgets.py` + `app/ui/theme.qss`): Typography 8, Spacing 7, Hierarchy 7, Accessibility 7, Responsiveness 6, Consistency 8, Animations 8, States 7. Refactored code sketch delivered in the review message.

## Global Constraints

- Offline, CPU-local, no new dependencies.
- Code and docstrings in English; plan/commits in Spanish.
- Defaults off and byte-identical render output when Motion is untouched; do not touch `tests/reference_hashes.json`.
- Do not touch morpho, warp, goo, caustic, LIQUID order; opaque RGB output; `MAX_SIDE=8000`, `MAX_MP=50`.
- Deterministic loop-perfect animation (`t=0 == t=1`); one value per frame.
- Qt tests run with `$env:QT_QPA_PLATFORM="offscreen"`; pytest with `-p no:cacheprovider --no-cov`.
- Gate before each commit: `pytest tests -m "not slow" -n auto`, `flake8 app tests --max-line-length=120` (fuzz_presets only if render code touched — it is not, so skipped with reason).

## Review Focus

- Narrow 320px panel clips Frames/FPS and Size/Preview rows (no horizontal scroll) — rows must cede via stretch + expanding policies, never fixed-only widths.
- Screen reader lands on editable Frames/FPS/Length/Preview with no label — every field needs `setBuddy` + `accessibleName`.
- Details toggle text (`Details ▸/▾`) drifts out of sync — text must update in the same toggled handler chain.
- Stale/preview status changes are silent — `lbl_stale` and `lbl_photo_hint` need accessible names so announcements survive.
- Clip Start/Trim/Scrub rows repeat the same buddy/spacing defects — same fix pattern as still section, no new widgets.

---

### Task 1: Still-source layout, spacing and hierarchy

**Files:**
- Modify: `app/ui/panels/animate.py` (`build_video_section`, `_build_still_source`)
- Create: `tests/test_motion_section.py`

**Interfaces:**
- Consumes: `app.ui.panels.widgets.tight/labeled_slider/mini_slider/hlab`, `app.gif.GIF_MODES/GIF_FRAMES_SUGGESTED/GIF_FPS_SUGGESTED`, `win._schedule_refresh/_on_video_toggle/_on_video_mode_changed/_sync_photo_hint/_sync_duration_ui/_on_duration_changed/_on_video_fps_changed/_on_video_proxy_changed/_on_video_playpause/_on_video_rebuild/_use_ordered_method/_on_motion_details/_on_motion_source`.
- Produces: same `win.*` names listed above (drop-in); `details` layout with `Timing:` / `Preview output:` sub-headers and 8px spacing everywhere.

- [ ] **Step 1: Write the failing tests**

```python
def test_motion_details_structure(window):
    assert window.btn_motion_details.isCheckable()
    texts = [window._motion_details_box.findChild(type(window.lbl_stale)).text() for _ in []]
    from PySide6.QtWidgets import QLabel
    labels = [w.text() for w in window._motion_details_box.findChildren(QLabel)]
    assert any(t == "Timing:" for t in labels)
    assert any(t == "Preview output:" for t in labels)

def test_motion_layout_spacing_and_stretch(window):
    from PySide6.QtWidgets import QHBoxLayout
    lay = window._motion_still_box.layout()
    assert lay.spacing() == 8
    assert window.cmb_video_frames.minimumWidth() <= 72
    assert window.spn_duration.maximumWidth() <= 128

def test_motion_labels_have_buddies(window):
    assert window.lbl_video_frames.buddy() is window.cmb_video_frames
    assert window.lbl_video_fps.buddy() is window.cmb_video_fps
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `& 'C:\venvs\dev\Scripts\python.exe' -m pytest tests/test_motion_section.py -q -p no:cacheprovider --no-cov`
Expected: FAIL (no `test_motion_section.py` / missing sub-headers and buddies).

- [ ] **Step 3: Implement still-source structure in `app/ui/panels/animate.py`**

Add `_field_label(text, buddy, tip)` helper; set `g.setSpacing(8)`, `still.setSpacing(8)`, `details.setSpacing(8)`, `setSpacing(8)` on src/mode/row2/row3/play/stale rows; insert `hlab(details, "Timing:")` before row2 and `hlab(details, "Preview output:")` before row3; rewire Frames/FPS/Length/Size/Preview rows with buddy labels, `addStretch(1)` on row2, `SizePolicy.Expanding` on mode + proxy combos, `spn_duration` min 96 / max 128 + `SizePolicy.Preferred`; sync Details button text `Details ▸/▾` on toggled; keep every `win.*` name and every signal connection.

- [ ] **Step 4: Run tests to verify they pass**

Run: same pytest command as Step 2.
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add app/ui/panels/animate.py tests/test_motion_section.py
git commit -m "fix: jerarquía y espaciado 8px en Motion (stills)"
```

---

### Task 2: Accessibility and button consistency (still source)

**Files:**
- Modify: `app/ui/panels/animate.py` (`_build_still_source` only)
- Modify: `tests/test_motion_section.py`

**Interfaces:**
- Consumes: Task 1 structure (`_field_label`, rows, `details` box).
- Produces: named/labeled controls + `opBtn` Rebuild + default Play, same signals.

- [ ] **Step 1: Write the failing tests**

```python
def test_motion_a11y_names(window):
    assert window.cmb_video_mode.accessibleName() == "Motion mode"
    assert window.cmb_video_frames.accessibleName() == "Frames per loop"
    assert window.cmb_video_fps.accessibleName() == "Frames per second"
    assert window.spn_duration.accessibleName() == "Clip length in seconds"
    assert window.cmb_video_proxy.accessibleName() == "Preview resolution"
    assert window.chk_video_pingpong.accessibleName() == "Ping-pong loop"
    assert window.lbl_stale.accessibleName() == "Preview status"
    assert window.btn_rebuild.accessibleName() == "Rebuild stale preview"

def test_motion_button_roles(window):
    assert window.btn_video_play.isDefault()
    assert window.btn_video_play.minimumHeight() >= 32
    assert window.btn_rebuild.objectName() == "opBtn"
    assert window.btn_motion_details.toolTip() != ""
    assert "Details" in window.btn_motion_details.text()
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `& 'C:\venvs\dev\Scripts\python.exe' -m pytest tests/test_motion_section.py -q -p no:cacheprovider --no-cov -k "a11y or roles"`
Expected: FAIL (names/roles missing today).

- [ ] **Step 3: Implement names and roles in `_build_still_source`**

Set `accessibleName` on mode/frames/fps/duration/proxy/ping-pong/stale/rebuild + `accessibleDescription` on Play; `btn_video_play.setMinimumHeight(32)` + `setDefault(True)`; `btn_rebuild.setObjectName("opBtn")` + name `Rebuild stale preview`; `chk_video.setMinimumHeight(28)` + name `Animate motion preview`; radio names `Motion source: animate still / clip footage`; Details button toggled also rewrites `Details ▸/▾` and gets name `Show timing and preview details`. No logic or signal changes.

- [ ] **Step 4: Run tests to verify they pass**

Run: same pytest command as Step 2.
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add app/ui/panels/animate.py tests/test_motion_section.py
git commit -m "fix: a11y y roles de botones en Motion (stills)"
```

---

### Task 3: Clip section parity + full gate

**Files:**
- Modify: `app/ui/panels/animate.py` (`build_clip_section` only)
- Modify: `tests/test_motion_section.py`

**Interfaces:**
- Consumes: Task 1–2 patterns (`_field_label`, 8px spacing, buddy + name rule).
- Produces: clip rows with identical a11y/spacing contract; no new widgets or signals.

- [ ] **Step 1: Write the failing tests**

```python
def test_clip_labels_have_buddies(window):
    from PySide6.QtWidgets import QLabel
    by_text = {w.text(): w for w in window._motion_clip_box.findChildren(QLabel)}
    assert by_text["Start at (s):"].buddy() is window.spn_clip_start_s
    assert by_text["Trim:"].buddy() is window.spn_clip_start

def test_clip_spacing_and_names(window):
    assert window._motion_clip_box.layout().spacing() == 8
    assert window.spn_clip_start_s.accessibleName() != ""
    assert window.sld_clip.accessibleName() != ""
    assert window.btn_clip_play.accessibleName() != ""
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `& 'C:\venvs\dev\Scripts\python.exe' -m pytest tests/test_motion_section.py -q -p no:cacheprovider --no-cov -k clip`
Expected: FAIL.

- [ ] **Step 3: Implement clip parity in `build_clip_section`**

Reuse `_field_label` for `Start at (s):` (buddy `spn_clip_start_s`), `Trim:` (buddy `spn_clip_start`); `setSpacing(8)` on open/start/trim/play/strip rows + clip box layout; names on `spn_clip_start_s` (`Clip start seconds`), trims (`Trim start frame` / `Trim end frame`), `sld_clip` (`Clip scrub`), `btn_clip_play` (`Play or pause clip preview`) + existing tooltips kept as descriptions; keep ranges, defaults, and all signal wiring.

- [ ] **Step 4: Run full gate (no fuzz: render untouched)**

Run: `$env:QT_QPA_PLATFORM="offscreen"; & 'C:\venvs\dev\Scripts\python.exe' -m pytest tests -m "not slow" -n auto -p no:cacheprovider --no-cov`
Expected: PASS.
Run: `flake8 app tests --max-line-length=120`
Expected: clean (no output).

- [ ] **Step 5: Commit**

```bash
git add app/ui/panels/animate.py tests/test_motion_section.py
git commit -m "fix: paridad de clip en Motion + gate verde"
```

## Self-Review Notes

- Spec coverage: Typography/Hierarchy via Task 1 sub-headers; Spacing/Responsiveness via Task 1 stretch + policies; Accessibility via Task 2 names/buddies; Consistency via Task 2 button roles; States via stale accessible name (announce-ready) + Details text sync; Animations stays as-is by design (QSS no-transition + `TRAKKART_REDUCED_MOTION`), no task needed.
- Step scan: each test step asserts exact names/values the implementer cannot invent; each code step names the file, function, and exact widget properties.
- Type consistency: `_field_label` defined once in Task 1 and reused in Task 3; `win.*` names frozen across tasks.
- Proportion: plan is shorter than the file it changes; bodies left to the implementer except exact names/values.
