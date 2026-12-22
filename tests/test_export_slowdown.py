"""F1b: no-numba ED export slowdown warning (pure helper, no GUI)."""

from app.kernels import ed_slowdown_warning


def test_warns_for_ed_without_numba_at_large_size():
    msg = ed_slowdown_warning("floyd", 3000, numba_available=False)
    assert msg is not None
    assert "numba" in msg


def test_no_warning_with_numba():
    assert ed_slowdown_warning("floyd", 3000, numba_available=True) is None


def test_no_warning_for_non_ed_method():
    assert ed_slowdown_warning("bayer4", 3000, numba_available=False) is None


def test_no_warning_below_threshold_size():
    assert ed_slowdown_warning("floyd", 480, numba_available=False) is None


def test_default_uses_installed_numba_state():
    # On the reference env numba is installed: no warning at any size.
    from app.accelerate import has_numba

    if has_numba():
        assert ed_slowdown_warning("jjn", 3000) is None
