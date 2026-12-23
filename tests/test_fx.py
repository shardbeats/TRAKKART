import pytest


from PIL import Image


from app.fx import (
    apply_denoise,
    apply_glow,
    apply_grain,
    apply_hue,
    apply_pre,
    apply_scanlines,
    apply_smooth,
    apply_vignette,
    normalize_custom_palette,
    parse_hex,
    replace_white,
)


"""FX stack pins (fx, hue, stack). (merged dic-2026, 0 tests removed)."""


# ---- from tests/test_fx.py: Tests fx: pre/post, replace, custom palette. ----


def _img_fx(size: int = 64) -> Image.Image:
    im = Image.new("RGB", (size, size), (120, 80, 160))
    px = im.load()
    for y in range(size):
        for x in range(size):
            px[x, y] = ((x * 3) % 256, (y * 3) % 256, 128)
    return im


def _flat(im: Image.Image) -> list:
    return list(im.get_flattened_data())


def test_pre_identity_and_change():
    import random

    assert _flat(apply_pre(_img_fx())) == _flat(_img_fx())
    assert _flat(apply_pre(_img_fx(), blur=1.5)) != _flat(_img_fx())
    assert apply_pre(_img_fx(), sharpen=1).size == (64, 64)
    assert _flat(apply_pre(_img_fx(), hue=60)) != _flat(_img_fx())
    noisy = _img_fx()
    px = noisy.load()
    rng = random.Random(7)
    for y in range(64):
        for x in range(64):
            if rng.random() < 0.1:
                px[x, y] = (255, 255, 255)
    assert _flat(apply_pre(noisy, denoise=2)) != _flat(noisy)
    assert _flat(apply_pre(_img_fx(), smooth=2.0)) != _flat(_img_fx())


def test_hue_determinism_and_range():
    assert _flat(apply_hue(_img_fx(), 0)) == _flat(_img_fx())
    a = apply_hue(_img_fx(), 120)
    b = apply_hue(_img_fx(), 120)
    assert _flat(a) == _flat(b)
    assert all(0 <= v <= 255 for px in a.get_flattened_data() for v in px)


def test_denoise_smooth_identity():
    assert _flat(apply_denoise(_img_fx())) == _flat(_img_fx())
    assert _flat(apply_smooth(_img_fx())) == _flat(_img_fx())


def test_glow_identity_and_change():
    assert _flat(apply_glow(_img_fx())) == _flat(_img_fx())
    out = apply_glow(_img_fx(), radius=4, intensity=60)
    assert _flat(out) != _flat(_img_fx())


def test_grain_deterministic_and_identity():
    assert _flat(apply_grain(_img_fx())) == _flat(_img_fx())
    a = apply_grain(_img_fx(), amount=12)
    b = apply_grain(_img_fx(), amount=12)
    assert _flat(a) == _flat(b)
    assert _flat(a) != _flat(_img_fx())


def test_vignette_identity_and_change():
    assert _flat(apply_vignette(_img_fx())) == _flat(_img_fx())
    out = apply_vignette(_img_fx(), strength=60)
    assert _flat(out) != _flat(_img_fx())
    # center lighter than corner
    px = out.load()
    assert sum(px[32, 32]) > sum(px[0, 0])


def test_scanlines_identity_and_rows():
    assert _flat(apply_scanlines(_img_fx())) == _flat(_img_fx())
    assert _flat(apply_scanlines(_img_fx(), every=1)) == _flat(_img_fx())
    out = apply_scanlines(_img_fx(), every=4, darken=0.5)
    px, ref = out.load(), _img_fx().load()
    assert sum(px[0, 3]) < sum(ref[0, 3])  # row 3 darkened
    assert px[0, 0] == ref[0, 0]


def test_parse_hex():
    assert parse_hex("#FF00AA") == (255, 0, 170)
    assert parse_hex("00ff00") == (0, 255, 0)
    assert parse_hex("") is None
    assert parse_hex("zzz") is None
    assert parse_hex("#12345") is None


def test_replace_white():
    bw = Image.new("RGB", (16, 16), (255, 255, 255))
    out = replace_white(bw, "#112233")
    assert set(out.get_flattened_data()) == {(17, 34, 51)}
    assert replace_white(bw, "").size == (16, 16)
    dark = Image.new("RGB", (16, 16), (10, 10, 10))
    assert _flat(replace_white(dark, "#112233")) == _flat(dark)


def test_normalize_custom_palette():
    assert normalize_custom_palette(None) is None
    assert normalize_custom_palette([]) is None
    assert normalize_custom_palette([[0, 0, 0], [255, 255, 255]]) == [(0, 0, 0), (255, 255, 255)]
    with pytest.raises(ValueError):
        normalize_custom_palette([[0, 0, 0]])
    with pytest.raises(ValueError):
        normalize_custom_palette([[0, 0, 999], [1, 1, 1]])
    with pytest.raises(ValueError):
        normalize_custom_palette([["a", 0, 0], [1, 1, 1]])


# ---- from tests/test_fx_hue.py: Tests hue njit kernel: byte-identical to numpy, fallback without numba. ----


def test_hue_njit_byte_identical():
    import numpy as _np
    from PIL import Image
    from app.fx import apply_hue, _apply_hue_numpy
    rnd = _np.random.RandomState(0)
    img = Image.fromarray((rnd.rand(128, 128, 3) * 255).astype("uint8"))
    for deg in (0.0, 14.0, 90.0, 180.0, 359.9, -45.0):
        assert apply_hue(img, deg).tobytes() == _apply_hue_numpy(img, deg).tobytes()


def test_hue_fallback_without_numba(monkeypatch):
    import numpy as _np
    from PIL import Image
    import app.accelerate as _a
    from app.fx import apply_hue, _apply_hue_numpy
    img = Image.fromarray((_np.random.RandomState(1).rand(32, 32, 3) * 255).astype("uint8"))
    monkeypatch.setattr(_a, "_NUMBA", False)
    assert apply_hue(img, 37.0).tobytes() == _apply_hue_numpy(img, 37.0).tobytes()


# ---- from tests/test_fx_stack.py: v1.2 Stackable FX: deterministic jpeg, ordered stack, byte-identical migration. ----


def _img_stack():
    im = Image.new("RGB", (48, 48))
    px = im.load()
    for y in range(48):
        for x in range(48):
            px[x, y] = ((x * 5) % 256, (y * 5) % 256, ((x + y) * 3) % 256)
    return im


def test_jpeg_deterministic_and_off():
    from app.fx_jpeg import apply_jpeg

    im = _img_stack()
    assert list(apply_jpeg(im, 0).get_flattened_data()) == list(im.get_flattened_data())
    a = apply_jpeg(im, 60)
    b = apply_jpeg(im, 60)
    assert list(a.get_flattened_data()) == list(b.get_flattened_data())
    assert list(a.get_flattened_data()) != list(im.get_flattened_data())


def test_default_stack_byte_identical_to_legacy():
    from app.pipeline import RenderSpec, render_spec

    im = _img_stack()
    spec_new = RenderSpec(method="bayer4", palette_name="SLIME", grain=20.0,
                          vignette=30.0, glitch_chroma=3, jpeg=0.0)
    out_new = render_spec(im, spec_new)
    spec_old = RenderSpec(method="bayer4", palette_name="SLIME", grain=20.0,
                          vignette=30.0, glitch_chroma=3, jpeg=0.0,
                          fx_stack=[{"id": fid, "enabled": True}
                                    for fid in ("split_tone", "fade", "glow", "grain",
                                                "halftone", "dust", "vignette", "scanlines",
                                                "grille", "border", "letterbox", "chroma",
                                                "slice", "pixelsort", "wave", "mosh",
                                                "jpeg", "post_blur", "post_sharpen")])
    out_old = render_spec(im, spec_old)
    assert list(out_new.get_flattened_data()) == list(out_old.get_flattened_data())


def test_reorder_changes_output():
    from app.pipeline import RenderSpec, render_spec

    im = _img_stack()
    base = dict(method="bayer4", palette_name="SLIME", grain=40.0, vignette=60.0)
    a = render_spec(im, RenderSpec(**base, fx_stack=[
        {"id": "grain", "enabled": True}, {"id": "vignette", "enabled": True}]))
    b = render_spec(im, RenderSpec(**base, fx_stack=[
        {"id": "vignette", "enabled": True}, {"id": "grain", "enabled": True}]))
    assert list(a.get_flattened_data()) != list(b.get_flattened_data())


def test_disable_bypasses_effect():
    from app.pipeline import RenderSpec, render_spec

    im = _img_stack()
    on = render_spec(im, RenderSpec(method="bayer4", palette_name="SLIME", grain=50.0,
                                    fx_stack=[{"id": "grain", "enabled": True}]))
    off = render_spec(im, RenderSpec(method="bayer4", palette_name="SLIME", grain=50.0,
                                     fx_stack=[{"id": "grain", "enabled": False}]))
    plain = render_spec(im, RenderSpec(method="bayer4", palette_name="SLIME"))
    assert list(off.get_flattened_data()) == list(plain.get_flattened_data())
    assert list(on.get_flattened_data()) != list(plain.get_flattened_data())


def test_old_preset_migrates_to_default_stack():
    from app.presets import Preset

    p = Preset.from_dict({"name": "old", "method": "bayer4", "palette": "SLIME"})
    assert p.fx_stack is None
    assert p.jpeg == 0.0 and p.post_blur == 0.0 and p.post_sharpen == 0
    spec_kwargs = p.to_render_kwargs()
    assert spec_kwargs["fx_stack"] is None


def test_fx_stack_controller_roundtrip(window):
    from app.fx_stack import normalize_stack
    from app.ui import fx_stack_controller as fx

    fx.set_stack(window, None)  # None -> default order, all enabled
    assert [e["id"] for e in window.fx_stack_data] == [e["id"] for e in normalize_stack(None)]
    assert window.fx_list.count() == len(normalize_stack(None))
    # Disable one via the checklist, ADD combo offers it back.
    fx.set_stack(window, [{"id": "grain", "enabled": False}])
    assert "grain" not in [e["id"] for e in fx.get_stack(window) if e["enabled"]]
    fx.on_add(window, "Grain")
    assert any(e["id"] == "grain" and e["enabled"] for e in window.fx_stack_data)
    # Move selected up/down.
    fx.set_stack(window, [{"id": "grain", "enabled": True},
                          {"id": "vignette", "enabled": True}])
    window.fx_list.setCurrentRow(1)
    fx.move_selected(window, -1)
    assert [e["id"] for e in window.fx_stack_data][:2] == ["vignette", "grain"]
    n = len(window.fx_stack_data)
    window.fx_list.setCurrentRow(n - 1)
    fx.move_selected(window, 1)  # last row: no-op
    fx.move_selected(window, -5)  # out of range: no-op
    assert [e["id"] for e in window.fx_stack_data][:2] == ["vignette", "grain"]
    assert len(window.fx_stack_data) == n
    # Toggle off via checkbox state.
    from PySide6.QtCore import Qt

    window.fx_list.setCurrentRow(0)
    window.fx_list.item(0).setCheckState(Qt.Unchecked)
    fx.on_toggled(window)
    assert window.fx_stack_data[0]["enabled"] is False
    # Empty selection: move/add are no-ops.
    window.fx_list.clearSelection()
    fx.move_selected(window, -1)
    fx.on_add(window, "Not An Effect")
    assert window._palette_base


# ---- Interaction perf: byte-identical cache/in-place optimizations ----

def test_vignette_cache_matches_reference_bytes():
    import numpy as np
    from PIL import Image as _Img
    from app import fx as F

    img = _Img.new("RGB", (37, 23), (90, 60, 120))
    out = F.apply_vignette(img, strength=60)
    arr = np.asarray(F.ensure_rgb(img), dtype=np.float32)
    h, w = arr.shape[:2]
    ys, xs = np.mgrid[0:h, 0:w].astype(np.float32)
    dx = (xs - w / 2.0) / (w / 2.0)
    dy = (ys - h / 2.0) / (h / 2.0)
    d = np.sqrt(dx * dx + dy * dy) / np.sqrt(2.0)
    mask = 1.0 - np.clip(d, 0.0, 1.0) ** 2 * 0.60
    ref = _Img.fromarray(np.clip(arr * mask[..., None], 0, 255).astype(np.uint8))
    assert out.tobytes() == ref.tobytes()
    assert hasattr(F, "_vignette_mask")
    m1 = F._vignette_mask(h, w, 60.0)
    m2 = F._vignette_mask(h, w, 60.0)
    assert m1 is m2 and not m1.flags.writeable


def test_grain_inplace_matches_reference_bytes():
    import numpy as np
    from PIL import Image as _Img
    from app.fx import apply_grain, ensure_rgb

    img = _Img.new("RGB", (37, 23), (90, 60, 120))
    out = apply_grain(img, amount=12, seed=1234)
    rng = np.random.default_rng(1234)
    arr = np.asarray(ensure_rgb(img), dtype=np.float32)
    noise = rng.uniform(-12.0, 12.0, arr.shape).astype(np.float32)
    ref = _Img.fromarray(np.clip(arr + noise, 0, 255).astype(np.uint8))
    assert out.tobytes() == ref.tobytes()


def test_sheen_inplace_matches_reference_bytes():
    import numpy as np
    from PIL import Image as _Img
    from app.fx import ensure_rgb, sheen_sweep

    img = _Img.new("RGB", (37, 23), (90, 60, 120))
    out = sheen_sweep(img, progress=0.3, amount=12.0, loops=1.0)
    arr = np.asarray(ensure_rgb(img), dtype=np.float32)
    h, w = arr.shape[:2]
    ys, xs = np.mgrid[0:h, 0:w].astype(np.float32)
    d = (xs + ys) / float(w + h)
    pos = (0.3 % 1.0) * 1.5 - 0.25
    lift = 1.0 + (12.0 / 100.0) * np.exp(-((d - pos) / 0.18) ** 2)
    ref = _Img.fromarray(np.clip(arr * lift[..., None], 0, 255).astype(np.uint8))
    assert out.tobytes() == ref.tobytes()


def test_scanlines_inplace_matches_reference_bytes():
    import numpy as np
    from PIL import Image as _Img
    from app.fx import apply_scanlines, ensure_rgb, scanlines_roll

    img = _Img.new("RGB", (37, 23), (90, 60, 120))
    out = apply_scanlines(img, every=4, darken=0.5)
    arr = np.array(ensure_rgb(img), dtype=np.float32)
    arr[3::4] *= 1.0 - 0.5
    ref = _Img.fromarray(np.clip(arr, 0, 255).astype(np.uint8))
    assert out.tobytes() == ref.tobytes()
    rolled = scanlines_roll(img, every=4, progress=0.25, darken=0.5)
    arr2 = np.array(ensure_rgb(img), dtype=np.float32)
    rows = (np.arange(arr2.shape[0]) + 1) % 4 == 3
    arr2[rows] *= 0.5
    ref2 = _Img.fromarray(np.clip(arr2, 0, 255).astype(np.uint8))
    assert rolled.tobytes() == ref2.tobytes()
