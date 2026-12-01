"""BDD steps: dither looks (fx, flow, palettes, stacks, engines, motion).

Split out of test_steps_media.py (mechanical move, no logic change).
"""

from pytest_bdd import given, scenarios, then, when

scenarios(
    "../../features/fx.feature",
    "../../features/flow.feature",
    "../../features/color_pro.feature",
    "../../features/fx_stack.feature",
    "../../features/engines3.feature",
    "../../features/motion.feature",
    "../../features/liquids.feature",
)


# -- fx.feature --
@given("a test image with marked rows")
def marked_rows(ctx):
    from PIL import Image as Img

    im = Img.new("RGB", (32, 32), (120, 80, 160))
    ctx["img"] = im
    return im


@when("I apply scanlines every 4 rows")
def scanlines_4(ctx):
    from app.fx import apply_scanlines

    ctx["out"] = apply_scanlines(ctx["img"], every=4, darken=0.5)


@then("row 3 ends up darkened and row 0 intact")
def rows_ok(ctx):
    from PIL import Image as Img2

    ref = Img2.new("RGB", (32, 32), (120, 80, 160))
    px, refpx = ctx["out"].load(), ref.load()
    assert sum(px[0, 3]) < sum(refpx[0, 3])
    assert px[0, 0] == refpx[0, 0]


@given("a fully white test image")
def all_white(ctx):
    from PIL import Image as Img

    ctx["img"] = Img.new("RGB", (16, 16), (255, 255, 255))
    return ctx["img"]


@when("I replace white with #112233")
def replace_white_bdd(ctx):
    from app.fx import replace_white

    ctx["out"] = replace_white(ctx["img"], "#112233")


@then("the whole image ends up in that color")
def all_branded(ctx):
    assert set(ctx["out"].get_flattened_data()) == {(17, 34, 51)}


@when("I apply duotone black to white")
def duotone_bw(ctx):
    from app.grade import gradient_map

    ctx["out"] = gradient_map(ctx["img"], "#000000", "#ffffff")


@then("darks stay dark and lights stay light")
def duotone_order(ctx):
    dark = gradient_map_for(ctx, (0, 0, 0))
    light = gradient_map_for(ctx, (255, 255, 255))
    assert sum(dark) < 128 * 3
    assert sum(light) > 128 * 3


def gradient_map_for(ctx, rgb):
    """Apply the same duotone as the step to a flat color (helper, not a step)."""
    from PIL import Image as Img

    from app.grade import gradient_map

    return gradient_map(Img.new("RGB", (4, 4), rgb), "#000000", "#ffffff").load()[0, 0]


@when("I apply halftone dots of size 6")
def halftone_6(ctx):
    from app.texture import halftone

    ctx["out"] = halftone(ctx["img"], cell=6)


@then("the image keeps its size and changes")
def size_kept_changed(ctx):
    assert ctx["out"].size == ctx["img"].size
    assert list(ctx["out"].get_flattened_data()) != list(ctx["img"].get_flattened_data())


# -- flow.feature --
@given("a test image with gradient")
def gradient_flow(ctx):
    from PIL import Image as Img

    im = Img.new("RGB", (32, 32))
    px = im.load()
    for y in range(32):
        for x in range(32):
            px[x, y] = ((x * 8) % 256, (y * 8) % 256, 128)
    ctx["img"] = im
    return im


@when("I apply chromatic aberration dx 4")
def chroma_4(ctx):
    from app.glitch import chromatic_aberration

    ctx["out"] = chromatic_aberration(ctx["img"], dx=4)


@then("the R channel shifts and the G channel stays intact")
def channels_ok(ctx):
    px, ref = ctx["out"].load(), ctx["img"].load()
    assert px[4, 0][0] == ref[0, 0][0]
    assert px[0, 0][1] == ref[0, 0][1]


@when("I apply slice shift twice")
def slice_twice(ctx):
    from app.glitch import slice_shift

    ctx["out_a"] = slice_shift(ctx["img"], bands=4, max_offset=8)
    ctx["out_b"] = slice_shift(ctx["img"], bands=4, max_offset=8)


@when("I apply pixel sort with threshold 128")
def pixelsort_128(ctx):
    from app.glitch import pixel_sort

    ctx["out"] = pixel_sort(ctx["img"], threshold=128)


@when("I apply every mosh mode twice")
def mosh_all_twice(ctx):
    from app.mosh import MOSH_MODES, apply_mosh

    ctx["pairs"] = {m: (apply_mosh(ctx["img"], mode=m, amount=60),
                        apply_mosh(ctx["img"], mode=m, amount=60))
                    for m in MOSH_MODES}


@then("each mode is deterministic and modes differ")
def mosh_modes_ok(ctx):
    outs = {}
    for mode, (a, b) in ctx["pairs"].items():
        assert list(a.get_flattened_data()) == list(b.get_flattened_data())
        outs[mode] = list(a.get_flattened_data())
    assert len({str(v) for v in outs.values()}) == len(outs)


# -- color_pro.feature (v1.1) --
@when("I extract 2 colors twice")
def extract_twice(ctx):
    from app.palette_extract import extract_palette

    ctx["out_a"] = extract_palette(ctx["img"], n=2)
    ctx["out_b"] = extract_palette(ctx["img"], n=2)


@then("both extractions are identical")
def extractions_same(ctx):
    assert ctx["out_a"] == ctx["out_b"]
    assert len(ctx["out_a"]) == 2


@when("I render with SOURCE palette and depth 2")
def render_source(ctx):
    from app.pipeline import RenderSpec, render_spec

    ctx["out"] = render_spec(ctx["img"], RenderSpec(method="bayer4", palette_name="SOURCE", palette_depth=2))


@then("the image keeps its canvas size")
def keeps_canvas(ctx):
    assert ctx["out"].size == ctx["img"].size


@when("I simulate protanopia twice")
def simulate_protan_twice(ctx):
    from app.color_access import simulate_cvd

    ctx["out_a"] = simulate_cvd(ctx["img"], "protan")
    ctx["out_b"] = simulate_cvd(ctx["img"], "protan")


@then("both simulations are identical")
def simulations_same(ctx):
    assert (list(ctx["out_a"].get_flattened_data())
            == list(ctx["out_b"].get_flattened_data()))


# -- fx_stack.feature (v1.2) --
@given("a 48x48 gradient image")
def gradient_48(ctx):
    from PIL import Image as Img

    im = Img.new("RGB", (48, 48))
    px = im.load()
    for y in range(48):
        for x in range(48):
            px[x, y] = ((x * 5) % 256, (y * 5) % 256, ((x + y) * 3) % 256)
    ctx["img"] = im
    return im


@when("I render grain-then-vignette and vignette-then-grain")
def render_both_orders(ctx):
    from app.pipeline import RenderSpec, render_spec

    base = dict(method="bayer4", palette_name="SLIME", grain=40.0, vignette=60.0)
    ctx["out_a"] = render_spec(ctx["img"], RenderSpec(**base, fx_stack=[
        {"id": "grain", "enabled": True}, {"id": "vignette", "enabled": True}]))
    ctx["out_b"] = render_spec(ctx["img"], RenderSpec(**base, fx_stack=[
        {"id": "vignette", "enabled": True}, {"id": "grain", "enabled": True}]))


@then("the two outputs differ")
def outputs_differ(ctx):
    assert list(ctx["out_a"].get_flattened_data()) != list(ctx["out_b"].get_flattened_data())


@when("I apply JPEG glitch twice with amount 60")
def jpeg_twice(ctx):
    from app.fx_jpeg import apply_jpeg

    ctx["out_a"] = apply_jpeg(ctx["img"], 60)
    ctx["out_b"] = apply_jpeg(ctx["img"], 60)


@then("both JPEG outputs are identical")
def jpeg_same(ctx):
    assert list(ctx["out_a"].get_flattened_data()) == list(ctx["out_b"].get_flattened_data())
    assert list(ctx["out_a"].get_flattened_data()) != list(ctx["img"].get_flattened_data())


@when("I apply a 3-stop gradient map twice")
def gradient_twice(ctx):
    from app.grade import gradient_stops

    stops = [(0.0, "#000000"), (50.0, "#E8641B"), (100.0, "#FFE9C4")]
    ctx["out_a"] = gradient_stops(ctx["img"], stops)
    ctx["out_b"] = gradient_stops(ctx["img"], stops)
    ctx["out_off"] = gradient_stops(ctx["img"], [])


@then("both gradient outputs are identical and off is the input")
def gradient_same(ctx):
    assert (list(ctx["out_a"].get_flattened_data())
            == list(ctx["out_b"].get_flattened_data()))
    assert list(ctx["out_a"].get_flattened_data()) != list(ctx["img"].get_flattened_data())
    assert ctx["out_off"] is ctx["img"]


# -- engines3.feature (v1.3) --
@when("I render bayer32, lines and grid in B&W")
def render_new_ordered(ctx):
    from app.dither import ordered

    ctx["outs"] = [ordered(ctx["img"], palette=None, map_name=m)
                   for m in ("bayer32", "lines", "grid")]


@then("every result keeps the 48x48 size and is B&W")
def new_ordered_ok(ctx):
    for o in ctx["outs"]:
        assert o.size == (48, 48)
        assert set(o.convert("L").get_flattened_data()) <= {0, 255}


@when("I render CMYK twice with phase 0 and once with phase 4")
def render_cmyk_phases(ctx):
    from app.cmyk import cmyk_halftone

    ctx["out_a"] = cmyk_halftone(ctx["img"], phase=0)
    ctx["out_b"] = cmyk_halftone(ctx["img"], phase=0)
    ctx["out_c"] = cmyk_halftone(ctx["img"], phase=4)


@then("the phase 0 outputs match and the phase 4 differs")
def cmyk_phase_ok(ctx):
    assert list(ctx["out_a"].get_flattened_data()) == list(ctx["out_b"].get_flattened_data())
    assert list(ctx["out_a"].get_flattened_data()) != list(ctx["out_c"].get_flattened_data())


@when("I render motif default and motif ring custom")
def render_motif_both(ctx):
    from app.dither import apply_method

    ctx["out_a"] = apply_method(ctx["img"], method="motif", palette=None, motif=None)
    ctx["out_b"] = apply_method(ctx["img"], method="motif", palette=None, motif={
        "bands": [{"shape": "ring", "size": 4}] * 4})


@then("the two motif outputs differ")
def motif_differs(ctx):
    assert list(ctx["out_a"].get_flattened_data()) != list(ctx["out_b"].get_flattened_data())


# -- liquids.feature: LIQUID pre-dither effects (E1: warp) --
@when("I warp twice with progress 0.3 and once with progress 1.3")
def warp_fracs(ctx):
    import numpy as _np

    from app.liquid_warp import liquid_warp

    arr = _np.asarray(ctx["img"])
    ctx["out_a"] = liquid_warp(arr, 12.0, 2.0, 0x51A7, 0.3)
    ctx["out_b"] = liquid_warp(arr, 12.0, 2.0, 0x51A7, 0.3)
    ctx["out_c"] = liquid_warp(arr, 12.0, 2.0, 0x51A7, 1.3)


@then("the 0.3 warps match and the loop closes")
def warp_loop_ok(ctx):
    assert ctx["out_a"].tobytes() == ctx["out_b"].tobytes()
    assert ctx["out_a"].tobytes() == ctx["out_c"].tobytes()


@when("I goo twice with amount 0.6 and once with amount 0")
def goo_amounts(ctx):
    import numpy as _np

    from app.liquid_goo import liquid_goo

    arr = _np.asarray(ctx["img"])
    ctx["out_a"] = liquid_goo(arr, 0.6, 6, 0.5, 99, None)
    ctx["out_b"] = liquid_goo(arr, 0.6, 6, 0.5, 99, None)
    ctx["out_c"] = liquid_goo(arr, 0.0, 6, 0.5, 99, None)


@then("the 0.6 goos match and amount 0 is the input")
def goo_amount_ok(ctx):
    import numpy as _np

    assert ctx["out_a"].tobytes() == ctx["out_b"].tobytes()
    assert ctx["out_c"].tobytes() == _np.asarray(ctx["img"]).tobytes()


@when("I caustic twice with amount 0.6 and once on flat gray")
def caustic_amounts(ctx):
    import numpy as _np

    from app.liquid_caustic import liquid_caustic

    arr = _np.asarray(ctx["img"])
    flat = _np.full((48, 48, 3), 128, dtype=_np.uint8)
    ctx["out_a"] = liquid_caustic(arr, 0.6, 2.0, 77, None)
    ctx["out_b"] = liquid_caustic(arr, 0.6, 2.0, 77, None)
    ctx["flat"] = liquid_caustic(flat, 1.0, 2.0, 77, None)


@then("the 0.6 caustics match and flat gray barely moves")
def caustic_amount_ok(ctx):
    assert ctx["out_a"].tobytes() == ctx["out_b"].tobytes()
    assert abs(float(ctx["flat"].mean()) - 128.0) < 2.0


# -- liquids.feature: LIQUID two-phase method + timeline (v2.17) --
@when("I mix twice with the Water+Oil recipe and once with amount 0")
def mix_amounts(ctx):
    import numpy as _np

    from app.liquid_mix import WATER_OIL, liquid_mix

    arr = _np.asarray(ctx["img"])
    amount = float(WATER_OIL["amount"])
    kw = {k: v for k, v in WATER_OIL.items()
          if k in ("blobs", "thresh", "edge")}  # optics stay frozen in the recipe
    ctx["out_a"] = liquid_mix(arr, amount, progress=None, seed=21, **kw)
    ctx["out_b"] = liquid_mix(arr, amount, progress=None, seed=21, **kw)
    ctx["out_c"] = liquid_mix(arr, 0.0, progress=None, seed=21, **kw)
    gray = _np.full((48, 48, 3), 128, dtype=_np.uint8)
    ctx["flat"] = liquid_mix(gray, amount, progress=None, seed=21, **kw)


@then("the mixes match, amount 0 is the input, and gray stays gray")
def mix_amount_ok(ctx):
    import numpy as _np

    assert ctx["out_a"].tobytes() == ctx["out_b"].tobytes()
    assert ctx["out_c"].tobytes() == _np.asarray(ctx["img"]).tobytes()
    assert (ctx["flat"][..., 0] == ctx["flat"][..., 1]).all()
    assert (ctx["flat"][..., 1] == ctx["flat"][..., 2]).all()


@when("I render the Water+Oil still with lens and with zero bend")
def lens_bend(ctx):
    import numpy as _np

    import app.liquid_mix as _mx
    from app.liquid_mix import WATER_OIL, liquid_mix

    arr = _np.asarray(ctx["img"])
    amount = float(WATER_OIL["amount"])
    kw = {k: v for k, v in WATER_OIL.items() if k in ("blobs", "thresh", "edge")}
    ctx["lens"] = liquid_mix(arr, amount, progress=None, seed=21, **kw)
    old_k = _mx.WATER_OIL["k"]
    _mx.WATER_OIL["k"] = 0.0
    try:
        ctx["flat_bend"] = liquid_mix(arr, amount, progress=None, seed=21, **kw)
    finally:
        _mx.WATER_OIL["k"] = old_k
    gray = _np.full((48, 48, 3), 128, dtype=_np.uint8)
    ctx["lens_gray"] = liquid_mix(gray, amount, progress=None, seed=21, **kw)


@then("lens differs from no-bend inside the mask and gray stays gray")
def lens_bend_ok(ctx):
    import numpy as _np

    assert ctx["lens"].tobytes() != ctx["flat_bend"].tobytes()
    peak = _np.abs(ctx["lens"].astype(_np.int32)
                   - ctx["flat_bend"].astype(_np.int32)).max()
    assert peak >= 2  # bend displaces pixels (smooth gradient: mean stays low)
    assert (ctx["lens_gray"][..., 0] == ctx["lens_gray"][..., 1]).all()
    assert (ctx["lens_gray"][..., 1] == ctx["lens_gray"][..., 2]).all()


@when("I map progress with default, speed 3 and pingpong flow")
def frac_variants(ctx):
    from app.liquid_fields import liquid_frac

    ctx["frac_default"] = [liquid_frac(i / 8.0) for i in range(9)]
    ctx["frac_speed"] = [liquid_frac(i / 8.0, speed=3) for i in range(9)]
    ctx["frac_pingpong"] = [liquid_frac(i / 8.0, flow="pingpong") for i in range(9)]


@then("defaults match the raw progress and all variants loop")
def frac_loop_ok(ctx):
    assert ctx["frac_default"] == [(i / 8.0) % 1.0 for i in range(9)]
    assert ctx["frac_speed"][0] == ctx["frac_speed"][-1]
    assert ctx["frac_pingpong"][0] == ctx["frac_pingpong"][-1]
    assert len(set(ctx["frac_speed"][:-1])) > 1


@when("I render 4 frames with hold 1s at 2fps")
def hold_frames(ctx):
    from app.anim.frames import gif_frames
    from app.presets import Preset

    base = dict(name="h", method="bayer8", palette="SLIME",
                liquid_method="water_oil", liquid_hold=1.0)
    ctx["held"] = gif_frames(ctx["img"], Preset(**base), frames=4,
                             mode="both", fps=2)


@then("I get 6 frames and the tail matches the head")
def hold_frames_ok(ctx):
    assert len(ctx["held"]) == 6
    assert ctx["held"][4].tobytes() == ctx["held"][0].tobytes()
    assert ctx["held"][5].tobytes() == ctx["held"][0].tobytes()


# -- motion.feature: still-image animation (no layers, no clip import) --
@when("I apply snow drift twice with phase 0 and once with phase 3")
def drift_phases(ctx):
    from app.drift import apply_drift

    ctx["out_a"] = apply_drift(ctx["img"], "snow", 60, phase=0)
    ctx["out_b"] = apply_drift(ctx["img"], "snow", 60, phase=0)
    ctx["out_c"] = apply_drift(ctx["img"], "snow", 60, phase=3)


@then("the phase 0 drifts match and the phase 3 differs")
def drift_phase_ok(ctx):
    assert list(ctx["out_a"].get_flattened_data()) == list(ctx["out_b"].get_flattened_data())
    assert list(ctx["out_a"].get_flattened_data()) != list(ctx["out_c"].get_flattened_data())


@when("I render with paste-up off and paste-up paper at 0")
def pasteup_neutral(ctx):
    from app.pasteup import apply_paste

    ctx["out_a"] = apply_paste(ctx["img"], "off", 80)
    ctx["out_b"] = apply_paste(ctx["img"], "paper", 0)


@then("both outputs match the plain render")
def pasteup_neutral_ok(ctx):
    flat = list(ctx["img"].get_flattened_data())
    assert list(ctx["out_a"].get_flattened_data()) == flat
    assert list(ctx["out_b"].get_flattened_data()) == flat


@when("I render mix frames with motion 0 and motion 1")
def render_motion_levels(ctx):
    from app.gif import gif_frames
    from app.presets import Preset

    base = dict(name="m", method="bayer8", palette="SLIME")
    ctx["out_a"] = gif_frames(ctx["img"], Preset(**base, motion_amount=0.0),
                              frames=3, mode="mix")
    ctx["out_b"] = gif_frames(ctx["img"], Preset(**base, motion_amount=1.0),
                              frames=3, mode="mix")


@then("the motion-0 frames match and the motion-1 frames move")
def motion_levels_ok(ctx):
    flat = lambda frames: [tuple(f.get_flattened_data()) for f in frames]  # noqa: E731
    assert len(set(flat(ctx["out_a"]))) == 1
    assert len(set(flat(ctx["out_b"]))) > 1


@when("I render crt frames twice and roll scanlines round-trip")
def render_crt_twice(ctx):
    from app.fx import scanlines_roll
    from app.gif import gif_frames
    from app.presets import Preset

    base = dict(name="c", method="bayer8", palette="SLIME", scanlines=4,
                glitch_chroma=4, glitch_slice_bands=4, glitch_slice_max=12)
    ctx["out_a"] = gif_frames(ctx["img"], Preset(**base), frames=4, mode="crt")
    ctx["out_b"] = gif_frames(ctx["img"], Preset(**base), frames=4, mode="crt")
    ctx["roll_0"] = scanlines_roll(ctx["img"], 4, 0.0)
    ctx["roll_1"] = scanlines_roll(ctx["img"], 4, 1.0)


@then("both crt renders match and the roll loop closes")
def crt_loop_ok(ctx):
    flat = lambda frames: [tuple(f.get_flattened_data()) for f in frames]  # noqa: E731
    assert flat(ctx["out_a"]) == flat(ctx["out_b"])
    assert len(set(flat(ctx["out_a"]))) > 1
    assert (list(ctx["roll_1"].get_flattened_data())
            == list(ctx["roll_0"].get_flattened_data()))


@given("no video backend installed")
def no_backend(ctx):
    import pytest

    from app.video_io import has_video

    if has_video():
        pytest.skip("video extra installed: missing-backend path not testable")
    return True


@when("I try to write an MP4")
def write_mp4_attempt(ctx):
    from PIL import Image

    from app.video_io import VideoBackendMissing, write_mp4

    try:
        write_mp4([Image.new("RGB", (16, 16))], "whatever.mp4")
        ctx["err"] = None
    except VideoBackendMissing as e:
        ctx["err"] = e


@then("it raises VideoBackendMissing with pip instructions")
def backend_error_ok(ctx):
    from app.video_io import VideoBackendMissing

    assert isinstance(ctx["err"], VideoBackendMissing)
    assert "requirements.txt" in str(ctx["err"])
