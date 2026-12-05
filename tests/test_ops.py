"""Image ops + undo tests."""

from PIL import Image

from app.ops import ImageHistory, flip_h, flip_v, invert, rotate_left, rotate_right


def _img() -> Image.Image:
    im = Image.new("RGB", (40, 20))
    px = im.load()
    for y in range(20):
        for x in range(40):
            px[x, y] = (x * 6 % 256, y * 12 % 256, 100)
    return im


def _bytes(img: Image.Image) -> int:
    return img.width * img.height * len(img.getbands())


def test_rotate_swaps_dims():
    assert rotate_left(_img()).size == (20, 40)
    assert rotate_right(_img()).size == (20, 40)


def test_flip_mirrors():
    im = _img()
    assert flip_h(im).load()[0, 0] == im.load()[39, 0]
    assert flip_v(im).load()[0, 0] == im.load()[0, 19]


def test_invert():
    out = invert(Image.new("RGB", (4, 4), (10, 20, 30)))
    assert set(out.get_flattened_data()) == {(245, 235, 225)}


def test_history_undo_cap_clear():
    h = ImageHistory(limit=3)
    assert h.undo() is None
    assert h.redo() is None
    base = _img()
    h.push(base)
    assert len(h) == 1
    h.push(flip_h(base))
    h.push(flip_v(base))
    h.push(invert(base))
    assert len(h) == 3  # cap
    back = h.undo()
    assert back is not None and back.size == (40, 20)
    h.clear()
    assert len(h) == 0 and h.undo() is None


def test_history_redo_roundtrip_and_branch():
    h = ImageHistory(limit=5)
    a, b = _img(), flip_h(_img())
    h.push(a)
    h.push(b)
    assert h.can_undo and not h.can_redo
    cur = _img()
    assert h.undo(cur) is not None  # pops b, stashes cur for redo
    assert h.can_redo
    assert h.redo() is not None  # replays the stashed cur
    assert not h.can_redo  # consumed
    # new branch clears redo
    h.undo(cur)
    h.push(invert(_img()))
    assert not h.can_redo
    assert h.redo(cur) is None


def test_history_evicts_by_bytes_keeping_one():
    h = ImageHistory(limit=100, max_bytes=50_000)
    for i in range(10):
        h.push(Image.new("RGB", (64, 48), (i, 0, 0)))  # 64*48*3 = 9216 B
    # 5*9216 = 46_080 fits; a 6th (55_296) would not.
    assert len(h) == 5
    assert h._stack_bytes == 46_080


def test_history_bytes_cap_keeps_oversized_single_entry():
    h = ImageHistory(limit=100, max_bytes=1)
    h.push(Image.new("RGB", (64, 48), (0, 0, 0)))
    assert len(h) == 1  # soft cap: one entry always survives
    assert h._stack_bytes == 9_216


def test_history_bytes_survive_undo_redo():
    h = ImageHistory(limit=100, max_bytes=50_000)
    cur = Image.new("RGB", (64, 48), (1, 2, 3))
    for i in range(6):
        h.push(Image.new("RGB", (64, 48), (i, 0, 0)))
    h.undo(cur)
    h.undo(cur)
    assert h._stack_bytes == sum(_bytes(img) for img in h._stack)
    assert h._redo_bytes == sum(_bytes(img) for img in h._redo)
    h.redo()
    h.redo()
    assert h._stack_bytes == sum(_bytes(img) for img in h._stack)


def test_history_redo_stash_evicts_by_bytes():
    h = ImageHistory(limit=100, max_bytes=20_000)
    for i in range(10):
        h.push(Image.new("RGB", (10, 10), (i, 0, 0)))  # 300 B each
    assert len(h) == 10 and h._stack_bytes == 3_000
    cur = Image.new("RGB", (64, 48), (1, 2, 3))  # 9_216 B per stash
    for _ in range(3):
        h.undo(cur)
    # 3*9_216 would exceed 20_000; oldest stash is evicted, 2 remain.
    assert len(h._redo) == 2
    assert h._redo_bytes == 18_432
    assert h._redo_bytes == sum(_bytes(img) for img in h._redo)
    for _ in range(len(h._redo)):
        assert h.redo() is not None
    assert h.redo() is None  # drained
    assert h._redo_bytes == 0
    assert h._stack_bytes == sum(_bytes(img) for img in h._stack)


def test_history_clear_resets_byte_accounting():
    h = ImageHistory(limit=100, max_bytes=50_000)
    for i in range(3):
        h.push(Image.new("RGB", (64, 48), (i, 0, 0)))
    h.undo(Image.new("RGB", (64, 48), (9, 9, 9)))
    assert h._stack_bytes > 0 and h._redo_bytes > 0
    h.clear()
    assert len(h) == 0
    assert h._stack_bytes == 0
    assert h._redo_bytes == 0


def test_history_redo_cap():
    h = ImageHistory(limit=2)
    imgs = [_img() for _ in range(4)]
    for im in imgs:
        h.push(im)
    cur = _img()
    h.undo(cur)
    h.undo(cur)
    assert len(h) == 0  # undo stack drained, redo holds 2 (cap)
    assert h.redo() is not None and h.redo() is not None
    assert h.redo() is None
