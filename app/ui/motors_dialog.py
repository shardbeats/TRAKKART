"""Motors grid: current image rendered with the 38 visible methods; click applies one.

Modal dialog (CropEditorDialog pattern): a single QScrollArea with a grid
of QPushButton cells, one per method in app.dither.VISIBLE_METHODS (the
full METHODS roster minus the shiaufan/sierra/diag literal-duplicate aliases).
Thumbnails fill in progressively (QTimer chunks, ~6 per tick) so the dialog
opens instantly; fill_all() renders everything synchronously for tests.
"""

from __future__ import annotations

from PySide6.QtCore import QSize, Qt, QTimer
from PySide6.QtWidgets import QDialog, QGridLayout, QPushButton, QScrollArea, QVBoxLayout, QWidget

from app.dither import VISIBLE_METHODS

COLUMNS = 5
CHUNK = 6
THUMB_SIDE = 160

__all__ = ["MotorsDialog", "COLUMNS", "CHUNK", "THUMB_SIDE"]


class MotorsDialog(QDialog):
    """Grid of per-method thumbnails; clicking a cell applies that method."""

    def __init__(self, win, parent=None) -> None:
        super().__init__(parent if parent is not None else win)
        src = getattr(win, "src", None)
        if src is None:
            raise ValueError("Sin imagen: abre una imagen antes de ver los motores.")
        self._win = win
        self._src = src
        self._recipe = win.current_params().to_dict()
        self._current = str(self._recipe.get("method", ""))
        self.setWindowTitle("Motors")
        self.setModal(True)
        self.setMinimumSize(560, 480)

        self._cells: dict[str, QPushButton] = {}
        self._pending: list[str] = list(VISIBLE_METHODS)

        col = QVBoxLayout(self)
        scroll = QScrollArea(self)
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        col.addWidget(scroll)
        body = QWidget(scroll)
        scroll.setWidget(body)
        grid = QGridLayout(body)
        for i, method in enumerate(VISIBLE_METHODS):
            btn = QPushButton(method, body)
            btn.setAccessibleName(method)
            btn.setIconSize(QSize(120, 120))
            btn.clicked.connect(lambda _checked=False, m=method: self._apply(m))
            grid.addWidget(btn, i // COLUMNS, i % COLUMNS)
            self._cells[method] = btn
        self._refresh_highlight()

        self._timer = QTimer(self)
        self._timer.timeout.connect(self._fill_chunk)
        self._timer.start(0)

    def _thumb(self, method: str):
        from app.presets import Preset
        from app.services.render_service import render_preview_small
        from app.ui.qt_image import pil_to_pixmap

        preset = Preset.from_dict({**self._recipe, "method": method})
        thumb = render_preview_small(self._src, preset, THUMB_SIDE)
        return pil_to_pixmap(thumb)

    def _fill_one(self, method: str) -> None:
        btn = self._cells.get(method)
        if btn is None:
            return
        try:
            btn.setIcon(self._thumb(method))
        except Exception:  # noqa: BLE001
            pass  # one broken cell does not block the rest of the grid

    def _fill_chunk(self, count: int = CHUNK) -> None:
        for _ in range(min(count, len(self._pending))):
            self._fill_one(self._pending.pop(0))
        if not self._pending:
            self._timer.stop()

    def fill_all(self) -> None:
        try:
            self._timer.stop()
        except Exception:  # noqa: BLE001
            pass
        while self._pending:
            self._fill_one(self._pending.pop(0))

    def _refresh_highlight(self) -> None:
        for method, btn in self._cells.items():
            if method == self._current:
                btn.setStyleSheet("QPushButton { border: 2px solid #4da3ff; font-weight: bold; }")
            else:
                btn.setStyleSheet("")

    def _apply(self, method: str) -> None:
        win = self._win
        win.cmb_method.setCurrentText(method)
        self._current = method
        self._refresh_highlight()
        win._schedule_refresh()
        win._status(f"Method: {method}")
