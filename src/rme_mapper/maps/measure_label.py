"""Screen-sized measurement labels with scene-managed repaint bounds."""
from __future__ import annotations

import math

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QPainter, QPen
from PySide6.QtWidgets import QGraphicsItem


class MeasureLabel(QGraphicsItem):
    def __init__(self, anchor, text, segment=None):
        super().__init__()
        self.text = text
        self.segment = segment
        self.font = QFont("Segoe UI", 9, QFont.Medium if segment else QFont.DemiBold)
        self._box = QRectF()
        self.setFlag(QGraphicsItem.ItemIgnoresTransformations)
        self.setAcceptedMouseButtons(Qt.NoButton)
        self.setPos(QPointF(*anchor))
        self.setZValue(128 if segment else 130)

    def boundingRect(self):
        return self._box

    def place(self, view, occupied):
        """Keep the text on screen. Prefer the side opposite nearby controls."""
        transform = view.viewportTransform()
        anchor = transform.map(self.pos())
        frame = QRectF(view.viewport().rect()).adjusted(6, 6, -6, -6)
        if not frame.adjusted(-6, -6, 6, 6).contains(anchor) or frame.width() < 60:
            self.hide()
            return
        fm = QFontMetricsF(self.font, view.viewport())
        bounds = fm.boundingRect(QRectF(0, 0, frame.width() - 20, 2000),
                                 Qt.TextWordWrap | Qt.AlignCenter, self.text)
        width = math.ceil(bounds.width()) + 20
        height = math.ceil(bounds.height()) + 10
        if width > frame.width() or height > frame.height():
            self.hide()
            return
        if self.segment:
            a, b = (transform.map(QPointF(*pt)) for pt in self.segment)
            if (a - b).manhattanLength() < 85:
                self.hide()
                return
        x, y = anchor.x(), anchor.y()
        dx = (-width / 2, 12, -width - 12) if self.segment else (12, -width - 12, -width / 2)
        dy = (10, -height - 10) if self.segment else (-height - 14, 14)
        candidates = []
        for sy in dy:
            for sx in dx:
                left = max(frame.left(), min(x + sx, frame.right() - width))
                top = max(frame.top(), min(y + sy, frame.bottom() - height))
                box = QRectF(left, top, width, height)
                overlap = sum(box.intersects(r) for r in occupied)
                candidates.append((overlap * 2 + int(box.contains(anchor)), box))
        # At a corner both offsets can run into the ruler or the zoom buttons.
        if not self.segment and all(score >= 2 for score, _ in candidates):
            for blocked in occupied[:4]:
                left = max(frame.left(), min(x - width / 2, frame.right() - width))
                for top in (blocked.bottom() + 5, blocked.top() - height - 5):
                    alternative = QRectF(left, top, width, height)
                    if frame.contains(alternative) and not any(alternative.intersects(r) for r in occupied):
                        candidates.append((int(alternative.contains(anchor)), alternative))
        score, box = min(candidates, key=lambda pair: pair[0])
        if self.segment and score >= 2:
            self.hide()
            return
        occupied.append(box.adjusted(-3, -3, 3, 3))
        new_box = box.translated(-anchor)
        if self._box != new_box:
            self.prepareGeometryChange()
            self._box = new_box
        self.show()

    def paint(self, painter, option, widget=None):
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setBrush(QColor("#243055" if self.segment else "#4945bc"))
        painter.setPen(QPen(QColor(255, 255, 255, 205), 1))
        painter.drawRoundedRect(self._box.adjusted(.5, .5, -.5, -.5), 7, 7)
        painter.setPen(Qt.white)
        painter.setFont(self.font)
        painter.drawText(self._box.adjusted(8, 3, -8, -3),
                         Qt.TextWordWrap | Qt.AlignCenter, self.text)
