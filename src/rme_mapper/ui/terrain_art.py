"""Scalable contour illustration for the start and activation screens."""
from __future__ import annotations

from math import cos, sin, tau

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QLinearGradient, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QWidget


class TerrainArt(QWidget):
    """Draw a schematic survey route. No external tiles or network required."""

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        bg = QLinearGradient(0, self.height(), self.width(), 0)
        bg.setColorAt(0, QColor("#0c263e"))
        bg.setColorAt(1, QColor("#126664"))
        p.fillRect(self.rect(), bg)
        p.translate(self.width() / 2, self.height() / 2)
        scale = max(self.width(), self.height()) / 760
        p.scale(scale, scale)
        p.setPen(QPen(QColor(134, 229, 208, 32), 1))
        for i in range(-360, 361, 60):
            p.drawLine(-380, i, 380, i)
            p.drawLine(i, -380, i, 380)

        # Contour lines around two ridges. Vary the interval and orientation
        # gradually to keep adjacent contours flowing together.
        for x, y, angle in [(-223, -218, -38), (234, 224, -45)]:
            p.save()
            p.translate(x, y)
            p.rotate(angle)
            for level in range(37, 0, -1):
                path = QPainterPath()
                radius = 15 + level * 10
                for step in range(161):
                    a = tau * step / 160
                    r = radius * (1 + .14 * sin(3*a + .04*level) + .09*cos(5*a) + .04*sin(8*a))
                    point = QPointF(1.46*r*cos(a), .71*r*sin(a))
                    if step:
                        path.lineTo(point)
                    else:
                        path.moveTo(point)
                major = level % 5 == 0
                p.setPen(QPen(QColor(125, 232, 198, 104 if major else 57), 1.5 if major else 1))
                if major:
                    p.fillPath(path, QColor(67, 210, 170, 15))
                p.drawPath(path)
            p.restore()

        river = QPainterPath(QPointF(-210, 400))
        river.cubicTo(-270, 190, 62, 190, -20, 32)
        river.cubicTo(-82, -105, 290, -127, 210, -400)
        for color, width in [("#12506a", 19), ("#57bfd1", 10)]:
            p.setPen(QPen(QColor(color), width))
            p.drawPath(river)
        route = QPainterPath(QPointF(-242, 193))
        route.cubicTo(-118, 195, -215, 54, -102, 65)
        route.cubicTo(80, 90, 160, -6, 54, -50)
        route.cubicTo(-24, -86, -13, -167, 107, -169)
        pen = QPen(QColor("#ffcc78"), 4, Qt.PenStyle.DashLine, Qt.PenCapStyle.RoundCap)
        pen.setDashPattern([2, 2.2])
        p.setPen(pen)
        p.drawPath(route)
        p.setPen(QPen(QColor("#fff5db"), 4))
        p.setBrush(QColor("#ed9949"))
        for point in (route.pointAtPercent(0), route.pointAtPercent(.333), route.pointAtPercent(.666)):
            p.drawEllipse(point, 8, 8)

        p.translate(route.currentPosition())
        p.setPen(Qt.PenStyle.NoPen)
        for radius in (55, 33, 14):
            p.setBrush(QColor(242, 255, 247, 47))
            p.drawEllipse(QPointF(), radius, radius)
        pin = QPainterPath(QPointF(0, 0))
        pin.cubicTo(-8, -9, -32, -31, -32, -48)
        pin.arcTo(QRectF(-32, -80, 64, 64), 180, -180)
        pin.cubicTo(32, -31, 8, -9, 0, 0)
        p.fillPath(pin, QColor("#ffbe68"))
        p.setBrush(QColor("#16384b"))
        p.drawEllipse(QPointF(0, -48), 13, 13)
        p.end()
