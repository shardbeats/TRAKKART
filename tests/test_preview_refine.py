"""Still preview contract: visible-size proxy; Full/100% explicit only.

The old automatic idle document-size refine is gone: the normal Live/Still
proxy already renders at the visible canvas side (preview_max_side).
"""

from PIL import Image


def test_live_proxy_does_not_schedule_document_refine(window):
    from app.ui import preview_controller as pc

    window.src = Image.new("RGB", (32, 32), (1, 2, 3))
    window.viewport_mode = "live"
    window._full_preview = False
    pc.render_still(window)
    assert window.result is not None
    assert not hasattr(window, "_refine_timer")
    assert not hasattr(window, "_refine_worker")


def test_full_viewport_and_full_preview_keep_full_render(window, monkeypatch):
    from app.ui import preview_controller as pc

    seen = []

    def fake_full(img, preset):
        seen.append((img.size, preset))
        return Image.new("RGB", (32, 32)), "CPU"

    monkeypatch.setattr("app.gpu.render_full_or_cpu", fake_full)
    window.src = Image.new("RGB", (32, 32))
    window.viewport_mode = "full"
    window._full_preview = False
    pc.render_still(window)
    window.viewport_mode = "live"
    window._full_preview = True
    pc.render_still(window)
    assert len(seen) == 2


def test_refresh_f5_live_and_still_render_visible_proxy(window, monkeypatch):
    from app.ui import preview_controller as pc

    seen = []

    def fake_proxy(img, preset, max_side=None):
        seen.append(int(max_side))
        return Image.new("RGB", (16, 16)), "CPU"

    monkeypatch.setattr("app.gpu.render_proxy_or_cpu", fake_proxy)
    window.src = Image.new("RGB", (32, 32))
    window._full_preview = False
    window.viewport_mode = "live"
    window.refresh()
    window.viewport_mode = "still"
    window.refresh()
    assert len(seen) == 2
    assert seen == [pc.preview_max_side(window)] * 2


def test_on_done_does_not_schedule_refine(window, monkeypatch):
    from app.ui import preview_controller as pc

    monkeypatch.setattr(pc, "show", lambda win, orig, res: None)
    window.src = Image.new("RGB", (32, 32))
    window._preview_token = 5
    window._preview_is_proxy = True
    window._preview_worker = None
    pc.on_done(window, None, Image.new("RGB", (16, 16)), 5)
    assert not hasattr(window, "_refine_timer")


def test_preview_cancel_clears_worker_and_pending(window):
    from app.ui import preview_controller as pc

    class _W:
        def isRunning(self):  # noqa: N802
            return False

        def deleteLater(self):  # noqa: N802
            pass

    window._preview_worker = _W()
    window._preview_pending = True
    window._preview_token = 3
    window._preview_is_proxy = True
    pc.cancel(window)
    assert window._preview_worker is None
    assert window._preview_pending is False
    assert window._preview_token == 4
    assert not hasattr(window, "_refine_worker")
