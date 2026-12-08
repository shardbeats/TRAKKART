"""Envelope curve editor: 2..32 points in [0, 1] x [0, 1].

Left-click adds a point (or grabs the nearest within 8 px), drag moves it
(endpoints keep t=0/t=1), right-click removes (never below 2).
"""

from __future__ import annotations

from PySide6.QtCore import QPointF, Qt, Signal
from PySide6.QtGui import QMouseEvent, QPaintEvent, QPainter, QPen
from PySide6.QtWidgets import QSizePolicy, QWidget


class CurveEditor(QWidget):
    """Small envelope editor used by the modulation matrix panel."""

    pointsChanged = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._points: list[list[float]] = [[0.0, 0.0], [0.5, 1.0], [1.0, 0.0]]
        self._drag: int | None = None
        self.setMinimumSize(160, 90)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.setFixedHeight(110)
        self.setToolTip("Envelope curve: left-click adds/drags, right-click removes")
        self.setAccessibleName("Envelope curve editor")

    def points(self) -> list[list[float]]:
        """Current points as [[t, v], ...] in [0, 1] x [0, 1]."""
        return [list(p) for p in self._points]

    def set_points(self, points) -> None:
        """Clamp/sort/dedupe and emit pointsChanged only when changed."""
        pts: list[list[float]] = []
        try:
            for p in (points or []):
                try:
                    t = max(0.0, min(1.0, float(p[0])))
                    v = max(0.0, min(1.0, float(p[1])))
                except (TypeError, ValueError, IndexError):
                    continue
                pts.append([t, v])
        except TypeError:
            pts = []
        if not pts:
            pts = [[0.0, 0.0], [1.0, 1.0]]
        if len(pts) == 1:
            t0 = pts[0][0]
            pts.append([1.0, pts[0][1]] if t0 == 0.0 else [0.0, pts[0][1]])
        pts.sort(key=lambda p: p[0])
        dedup: list[list[float]] = []
        for p in pts:
            if dedup and dedup[-1][0] == p[0]:
                dedup[-1] = p
            else:
                dedup.append(p)
        pts = dedup[:32]
        while len(pts) < 2:
            pts.append([1.0, pts[-1][1] if pts else 1.0])
        if pts != self._points:
            self._points = pts
            self._drag = None
            self.update()
            self.pointsChanged.emit()

    def _pos_to_point(self, pos) -> list[float]:
        w = max(1, self.width() - 16)
        h = max(1, self.height() - 16)
        t = max(0.0, min(1.0, (float(pos.x()) - 8) / w))
        v = max(0.0, min(1.0, 1.0 - (float(pos.y()) - 8) / h))
        return [t, v]

    def _point_to_pos(self, t: float, v: float) -> QPointF:
        w = max(1, self.width() - 16)
        h = max(1, self.height() - 16)
        return QPointF(8 + t * w, 8 + (1.0 - v) * h)

    def _nearest(self, pos, max_px: float = 8.0) -> int | None:
        best: int | None = None
        best_d = max_px
        for i, (t, v) in enumerate(self._points):
            q = self._point_to_pos(t, v)
            d = ((q.x() - pos.x()) ** 2 + (q.y() - pos.y()) ** 2) ** 0.5
            if d <= best_d:
                best_d = d
                best = i
        return best

    def mousePressEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        if event.button() == Qt.RightButton:
            idx = self._nearest(event.position(), 8.0)
            if idx is not None and len(self._points) > 2:
                pts = [list(p) for p in self._points]
                del pts[idx]
                self.set_points(pts)
            return
        if event.button() == Qt.LeftButton:
            idx = self._nearest(event.position(), 8.0)
            if idx is not None:
                self._drag = idx
            else:
                pts = [list(p) for p in self._points]
                t, v = self._pos_to_point(event.position())
                if t <= 0.0:
                    t = 0.0
                if t >= 1.0:
                    t = 1.0
                pts.append([t, v])
                self.set_points(pts)
                self._drag = self._nearest(event.position(), 12.0)
            event.accept()

    def mouseMoveEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        if self._drag is None:
            return
        pts = [list(p) for p in self._points]
        t, v = self._pos_to_point(event.position())
        if self._drag == 0:
            t = 0.0
        elif self._drag == len(pts) - 1:
            t = 1.0
        pts[self._drag] = [t, v]
        old_drag = self._drag
        self.set_points(pts)
        if old_drag in (0, len(self._points) - 1):
            self._drag = old_drag if old_drag < len(self._points) else len(self._points) - 1
        else:
            self._drag = self._nearest(event.position(), 24.0)
        event.accept()

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        self._drag = None
        event.accept()

    def paintEvent(self, event: QPaintEvent) -> None:  # noqa: N802
        p = QPainter(self)
        try:
            p.setRenderHint(QPainter.Antialiasing)
            w, h = self.width(), self.height()
            p.fillRect(0, 0, w, h, self.palette().base().color().darker(150))
            grid = QPen(self.palette().mid().color())
            grid.setWidth(1)
            p.setPen(grid)
            for i in (1, 2, 3):
                x = 8 + (w - 16) * i / 4.0
                p.drawLine(int(x), 8, int(x), h - 8)
                y = 8 + (h - 16) * i / 4.0
                p.drawLine(8, int(y), w - 8, int(y))
            line = QPen(self.palette().highlight().color())
            line.setWidth(2)
            p.setPen(line)
            qpts = [self._point_to_pos(t, v) for t, v in self._points]
            for a, b in zip(qpts, qpts[1:]):
                p.drawLine(a, b)
            dot = QPen(self.palette().highlightedText().color())
            dot.setWidth(6)
            p.setPen(dot)
            for q in qpts:
                p.drawPoint(q)
        finally:
            p.end()


__all__ = ["CurveEditor"]
