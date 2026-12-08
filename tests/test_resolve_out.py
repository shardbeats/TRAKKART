"""`resolve_out` matrix (cleanup Task 8): one overwrite policy, zero surprises.

Every extra-file block in `export_full` (mp4/webp/apng/tiff/social/sep/
sp404) used to spell its own skip/rename loop; `resolve_out` owns the
policy now and the call sites only pass their legacy suffix pattern.
"""

from __future__ import annotations


def _touch(path):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"x")
    return path


def test_existing_plus_skip_gives_none(tmp_path):
    from app.export_writers import resolve_out

    target = _touch(tmp_path / "a_vid.mp4")
    assert resolve_out(target, "skip") is None


def test_missing_plus_skip_gives_same_path(tmp_path):
    from app.export_writers import resolve_out

    target = tmp_path / "a_vid.mp4"
    assert resolve_out(target, "skip") == target


def test_overwrite_returns_same_path_even_when_existing(tmp_path):
    from app.export_writers import resolve_out

    target = _touch(tmp_path / "a_vid.mp4")
    assert resolve_out(target, "overwrite") == target


def test_existing_plus_rename_gives_suffixed_path(tmp_path):
    from app.export_writers import resolve_out

    from app.export_names import MP4_SUFFIX

    base = "cover"
    target = _touch(tmp_path / f"{base}{MP4_SUFFIX}")
    got = resolve_out(target, "rename",
                      lambda i: tmp_path / f"{base}_{i}{MP4_SUFFIX}")
    assert got == tmp_path / f"{base}_2{MP4_SUFFIX}"


def test_rename_skips_taken_suffixes(tmp_path):
    from app.export_writers import resolve_out

    base = "cover"
    _touch(tmp_path / f"{base}_anim.webp")
    _touch(tmp_path / f"{base}_2_anim.webp")
    got = resolve_out(tmp_path / f"{base}_anim.webp", "rename",
                      lambda i: tmp_path / f"{base}_{i}_anim.webp")
    assert got == tmp_path / f"{base}_3_anim.webp"


def test_rename_when_free_returns_same_path(tmp_path):
    from app.export_writers import resolve_out

    target = tmp_path / "free.png"
    assert resolve_out(target, "rename",
                       lambda i: tmp_path / f"free_{i}.png") == target


def test_default_suffix_fn_appends_index(tmp_path):
    from app.export_writers import resolve_out

    target = _touch(tmp_path / "still.png")
    assert resolve_out(target, "rename") == tmp_path / "still_2.png"


def test_facade_reexports_resolve_out():
    import app.exporter as facade
    from app.export_writers import resolve_out

    assert facade.resolve_out is resolve_out
