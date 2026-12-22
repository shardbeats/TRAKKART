"""Integration chain: preset store -> pipeline -> file IO -> reopen.

Characterization tests (existing behavior pinned end to end across
modules): a bundled preset renders a synthetic source, the result
round-trips through PNG on disk, and rendering is deterministic —
same preset and source, same bytes. Persistence in TRAKKART is the
filesystem (preset JSON + data dir), so reloaded pixels are the
"database read back" of this chain.
"""

from PIL import Image

from app.pipeline import render_preset
from app.preset_store import list_presets, load_preset


def _source(path):
    img = Image.new("RGB", (96, 64), (70, 60, 110))
    for x in range(96):
        for y in range(64):
            if (x // 8 + y // 8) % 2:
                img.putpixel((x, y), (180, 140, 90))
    img.save(path)
    return path


def test_bundled_preset_chain_roundtrip_deterministic(tmp_path):
    names = list_presets()
    assert names, "no bundled presets found"
    preset = load_preset(names[0])

    src = _source(tmp_path / "src.png")
    img = Image.open(src).convert("RGB")

    out1 = render_preset(img.copy(), preset)
    out2 = render_preset(img.copy(), preset)
    assert out1.tobytes() == out2.tobytes(), "preset render is not deterministic"

    dst = tmp_path / "out.png"
    out1.save(dst)
    reopened = Image.open(dst)
    reopened.load()
    assert reopened.size == out1.size
    assert reopened.convert("RGB").tobytes() == out1.convert("RGB").tobytes()


def test_every_bundled_preset_renders_small_source():
    img = Image.new("RGB", (32, 32), (40, 90, 160))
    for name in list_presets():
        out = render_preset(img.copy(), load_preset(name))
        assert out.size[0] > 0 and out.size[1] > 0, name
