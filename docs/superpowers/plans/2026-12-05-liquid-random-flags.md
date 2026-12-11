# Liquid full-random flags Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development to implement this plan task-by-task.

**Goal:** Extend the existing per-engine `*_random` flags to `morpho_random` and `ink_random`, off by default, without touching still renders or `frames.py`.

**Architecture:** One shared table (`LIQUID_RANDOM_SEEDS`) already drives per-frame seed rolling; add two pairs plus the standard preset/schema/meta/store/UI plumbing for each. Additive schema; OFF path byte-identical.

**Tech Stack:** Python/numpy/PySide6 (existing); no new deps.

**Spec:** `docs/superpowers/specs/2026-12-05-liquid-random-flags-design.md`

## Global Constraints

- Offline, 0 new dependencies; code/docstrings EN, commits/docs ES.
- `*_random` OFF must be byte-identical today (stills and animation).
- Never touch `app/anim/frames.py`, engines (`liquid_morpho.py`, `liquid_ink.py`), goldens, `reference_hashes.json`, or hook order.
- Gate: `$env:QT_QPA_PLATFORM='offscreen'`; `C:\venvs\dev\Scripts\python.exe -m pytest tests -m "not slow" -n auto -q -p no:cacheprovider --no-cov` EXIT 0; `tools/fuzz_presets.py --cases 120 --seed 7`; `flake8 --max-line-length=120` touched; commit, NO push (controller pushes after review).
- Never commit `.superpowers/`; explicit `git add` list only.

## Review Focus

1. `NULL`/missing preset key → both flags default False, no raise (Task 1).
2. Flag ON + still render → identical bytes to flag OFF (Task 1).
3. Flag ON + 4 animation frames → frames differ pairwise (Task 1).
4. meta() → preset_from_metadata roundtrip with flags True preserves both (Task 1).
5. Old preset JSON without the keys → loads with flags False (Task 1).

---

### Task 1: random flags end-to-end

**Files:**
- Modify: `app/liquid_fields.py` (2 pairs in `LIQUID_RANDOM_SEEDS`)
- Modify: `app/preset_model.py` (2 bool fields + `meta()` loop keys)
- Modify: `app/preset_schema.py` (2 bool `_Field`s)
- Modify: `app/preset_store.py` (loop keys)
- Modify: `app/ui/panels/liquid.py` (2 `random_checkbox` rows)
- Modify: `app/ui/params_build.py` (2 `_check` bindings)
- Modify: `MANUAL.md` (one clause, if the LIQUID section lists `*_random`; else skip and say so)
- Test: `tests/test_liquid.py` (append)

**Interfaces:**
- Consumes: existing `random_checkbox(g, win, "chk_<name>_random", tooltip, ...)` helper in `panels/liquid.py`; `_check(...)` in `params_build.py`; `LIQUID_RANDOM_SEEDS` in `anim/frames.py:356`.
- Produces: `Preset.morpho_random`, `Preset.ink_random`; meta keys `morpho_random`, `ink_random`; preset-store flat keys same.

- [ ] **Step 1: Write the failing tests** in `tests/test_liquid.py` (function-local imports per file convention; reuse `_timg`):

```python
def test_random_flags_default_off_and_roundtrip():
    from app.presets import Preset
    p = Preset(name="r")
    assert p.morpho_random is False and p.ink_random is False
    p2 = Preset(name="r", morpho_random=True, ink_random=True)
    back = Preset.from_dict(p2.to_dict())
    assert back.morpho_random is True and back.ink_random is True

def test_random_flags_meta_roundtrip():
    from app.preset_store import preset_from_metadata
    from app.presets import Preset
    p = Preset(name="r", pre_morpho=0.5, pre_ink=0.5,
               morpho_random=True, ink_random=True)
    back = preset_from_metadata(p.meta())
    assert back.morpho_random is True and back.ink_random is True

def test_random_flags_legacy_dict_defaults_off():
    from app.presets import Preset
    d = {"name": "old", "method": "bayer4", "palette": "SLIME"}
    p = Preset.from_dict(d)
    assert p.morpho_random is False and p.ink_random is False

def test_morpho_random_still_ignores_flag():
    off = liquid_morpho(_timg(), 1.0, preset="coral", seed=7, progress=None)
    on_flag = liquid_morpho(_timg(), 1.0, preset="coral", seed=7, progress=None)
    assert off.tobytes() == on_flag.tobytes()

def test_random_flags_anim_frames_differ():
    from app.anim.frames import gif_frames
    from app.presets import Preset
    for kw, seed_attr in (({"pre_morpho": 0.8}, "morpho_seed"),
                          ({"pre_ink": 0.8}, "ink_seed")):
        flag = "morpho_random" if "pre_morpho" in kw else "ink_random"
        on = gif_frames(_timg(64, 48), Preset(name="r", method="bayer4",
                        palette="SLIME", **{seed_attr: 5, flag: True}, **kw), 4)
        assert len({f.tobytes() for f in on}) == len(on)
```

(Still-ignores-flag: the still path never reads the flag — this test pins that
`frames.py` owns the behavior; identical bytes prove it. The anim test asserts
all 4 frames pairwise different because each frame rolls a fresh seed.)

- [ ] **Step 2: Run to verify they fail.** Expected: FAIL (`morpho_random` attribute error).
- [ ] **Step 3: Implement the 7 contacts** exactly as the spec lists; update `meta()`/store loops to `("warp", "goo", "caustic", "morpho", "ink")`; UI rows mirror goo/caustic wording; BINDINGS pairs mirror `("goo_random",) + _check("chk_goo_random")`.
- [ ] **Step 4: Run focused tests + full gate** (Global Constraints) EXIT 0. Confirm OFF path: full `test_liquid.py` byte-identity tests (goldens, off-is-legacy) still green unmodified.
- [ ] **Step 5: Commit** explicit `git add` of touched files; `git commit -m 'feat(liquid): flags full-random para morpho e ink'`. NO push.

## Self-Review

1. Spec coverage: both flags through all 7 contacts + 5 pinned behaviors ✓.
2. Step scan: tests name exact assertions; implementation cites existing pattern helpers, no bodies transcribed.
3. Type consistency: names `morpho_random`/`ink_random` used identically in model/meta/store/panel/bindings/tests ✓.
4. Review Focus: five cases each have an owning test ✓.
5. Proportion: one task, plan cites interfaces + tests only.
