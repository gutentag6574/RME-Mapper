"""Vector point symbols in a 24-unit design grid, centred at the map point."""
from __future__ import annotations

import base64
from functools import lru_cache
from math import cos, pi, sin

from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QImage, QPainterPath, QTransform
from PySide6.QtWidgets import QGraphicsPathItem


def poly(*xy):
    p = QPainterPath(QPointF(*xy[:2]))
    for x, y in zip(xy[2::2], xy[3::2]):
        p.lineTo(x, y)
    p.closeSubpath()
    return p


def oval(x, y, rx, ry=None):
    p = QPainterPath()
    p.addEllipse(QPointF(x, y), rx, ry or rx)
    return p


def box(x, y, w, h, radius=0):
    p = QPainterPath()
    p.addRoundedRect(x, y, w, h, radius, radius)
    return p


def turn(p, angle):
    return QTransform().translate(12, 12).rotate(angle).translate(-12, -12).map(p)


def fir():
    return poly(12,0, 20,10, 17,10, 22,16, 18,16, 23,21, 14,21,
                14,24, 10,24, 10,21, 1,21, 6,16, 2,16, 7,10, 4,10)


def silhouette(key):
    if key == "diamond":
        return poly(12,0, 24,12, 12,24, 0,12)
    if key == "pin":
        p = QPainterPath(QPointF(12, 24))
        p.cubicTo(-18, -8, 42, -8, 12, 24)
        return p - oval(12, 8, 4)
    if key == "star":
        coords = []
        for i in range(10):
            r = 12 if i % 2 == 0 else 5.6
            coords.extend((12 + r*sin(i*pi/5), 12 - r*cos(i*pi/5)))
        return poly(*coords)
    if key == "cross":
        return box(8,0,8,24) | box(0,8,24,8)
    if key == "flag":
        return poly(2,0, 5,0, 5,2, 23,2, 18,8, 23,14, 5,14, 5,24, 2,24)
    if key == "plant":
        p = QPainterPath(QPointF(10, 24))
        p.lineTo(10, 16)
        p.quadTo(0, 16, 0, 5)
        p.quadTo(11, 5, 12, 14)
        p.quadTo(11, 1, 24, 0)
        p.quadTo(24, 13, 14, 14)
        p.lineTo(14, 24)
        p.closeSubpath()
        return p
    if key == "grass":
        p = QPainterPath(QPointF(4, 22))
        p.quadTo(4, 15, 0, 10)
        p.quadTo(5, 11, 7, 16)
        p.quadTo(7, 9, 3, 5)
        p.quadTo(10, 7, 10, 16)
        p.quadTo(9, 7, 14, 1)
        p.quadTo(12, 9, 14, 16)
        p.quadTo(14, 8, 21, 5)
        p.quadTo(17, 11, 17, 17)
        p.quadTo(19, 12, 24, 11)
        p.quadTo(20, 15, 20, 22)
        p.closeSubpath()
        return p
    if key == "shrub":
        return oval(6,14,6) | oval(18,14,6) | oval(12,10,7) | box(6,12,12,8)
    if key == "tree":
        crown = oval(12,7,7) | oval(7,11,6) | oval(17,11,6)
        return crown | poly(10,14, 14,14, 15,24, 9,24)
    if key == "pine":
        return fir()
    if key == "forest":
        return (poly(7,1, 14,13, 11,13, 15,20, 9,20, 9,24, 5,24, 5,20, 0,20, 4,13, 1,13)
                | poly(17,5, 24,19, 19,19, 19,23, 16,23, 16,19, 10,19))
    if key == "leaf":
        p = QPainterPath(QPointF(4, 19))
        p.cubicTo(-2, 2, 13, 6, 23, 0)
        p.quadTo(25, 22, 7, 21)
        p.lineTo(17, 8)
        p.lineTo(3, 24)
        p.lineTo(0, 22)
        p.closeSubpath()
        return p
    if key == "flower":
        p = oval(12,12,7)
        for angle in range(0, 360, 60):
            p |= turn(oval(12,4,4.2), angle)
        return p - oval(12,12,3.8)
    if key == "wheat":
        p = box(11,6,2,18) | oval(12,4,2.6,4)
        for y in (0, 6, 12):
            p |= poly(4,2+y, 11,5+y, 12,10+y, 6,8+y)
            p |= poly(20,2+y, 13,5+y, 12,10+y, 18,8+y)
        return p
    if key == "reeds":
        return (box(6,1,5,10,2.5) | box(7.5,9,2,14) | box(14,5,5,10,2.5) |
                box(15.5,14,2,9) | poly(0,12, 9,20, 16,21, 24,13, 20,24, 4,24))
    if key == "cactus":
        return (box(9,0,6,27,3) | box(1,5,5,12,2.5) | box(18,3,5,12,2.5)
                | box(3,12,8,5) | box(13,10,8,5)) & box(0,0,24,24)
    if key == "palm":
        p = poly(11,7, 14,7, 12,24, 7,24)
        for angle in (-125, -64, 0, 64, 125):
            blade = QPainterPath(QPointF(12,12))
            blade.quadTo(12,2, 5,2)
            blade.quadTo(16,-1, 12,12)
            p |= turn(blade, angle).translated(0,-3)
        return p
    if key == "mushroom":
        return (oval(12,14,12,13) & box(0,0,24,14)) | poly(10,12, 14,12, 17,23, 7,23)
    if key == "stump":
        return (poly(5,6, 19,6, 19,12, 24,10, 22,16, 19,17, 23,23, 1,23, 5,16)
                | oval(12,6,7,4)) - oval(12,6,4,1.5)
    if key == "orchard":
        return (oval(12,10,11,10) | box(10,16,4,8)) - oval(7,11,2) - oval(13,6,2) - oval(16,14,2)
    if key == "clover":
        return (oval(12,6,6) | oval(6,14,6) | oval(18,14,6) | poly(11,10, 13,10, 16,24, 12,24))
    if key == "water":
        p = QPainterPath(QPointF(12,0))
        p.cubicTo(9,5, 2,11, 3,16)
        p.cubicTo(4,27, 20,27, 21,16)
        p.cubicTo(22,11, 15,5, 12,0)
        return p
    if key in ("waves", "spring"):
        wave = poly(0,5, 6,2, 12,5, 18,2, 24,5, 24,9, 18,6, 12,9, 6,6, 0,9)
        if key == "spring":
            return wave.translated(0,15) | QTransform.fromScale(.6,.6).map(silhouette("water")).translated(5,0)
        return wave | wave.translated(0,7) | wave.translated(0,14)
    if key == "river":
        p = QPainterPath(QPointF(11,0))
        p.cubicTo(30,10, -5,12, 22,24)
        p.lineTo(6,24)
        p.cubicTo(-10,11, 25,8, 7,0)
        p.closeSubpath()
        return p
    if key == "mountain":
        return poly(12,1, 24,22, 0,22) - poly(12,6, 17,15, 12,12, 7,15)
    if key == "hills":
        return poly(0,21, 7,8, 10,12, 15,2, 24,21)
    if key == "rock":
        return poly(0,16, 4,7, 13,3, 20,8, 24,18, 19,21, 4,21) - poly(5,15, 7,9, 14,6, 9,12)
    if key == "cave":
        return (oval(12,22,12,19) - oval(12,22,5,10)) & box(0,0,24,22)

    if key == "house":
        return poly(0,11, 12,0, 24,11, 21,11, 21,23, 15,23, 15,15, 9,15, 9,23, 3,23, 3,11)
    if key == "building":
        p = box(3,0,18,24) - box(10,18,4,6)
        for y in (3, 10):
            for x in (6, 14):
                p -= box(x,y,4,4)
        return p
    if key == "factory":
        return poly(0,23, 0,11, 8,6, 8,11, 16,6, 16,11, 18,11, 18,1, 23,1, 24,23) - box(4,15,16,4)
    if key == "tower":
        return (poly(3,24, 11,0, 13,0, 21,24, 17,24, 12,8, 7,24)
                | box(3,5,18,3) | box(0,11,24,3) | box(7,18,10,2))
    if key == "bridge":
        return (box(0,8,24,13) - oval(12,21,8,9)) | box(3,4,3,6) | box(18,4,3,6)
    if key == "well":
        return (poly(0,8, 12,0, 24,8) | box(3,7,3,11) | box(18,7,3,11)
                | box(1,16,22,8) | box(10,6,4,7))
    if key == "fence":
        p = box(0,8,24,3) | box(0,16,24,3)
        for x in (1, 9, 17):
            p |= poly(x,23, x,5, x+3,1, x+6,5, x+6,23)
        return p
    if key == "windmill":
        p = poly(11,10, 13,10, 16,24, 8,24)
        for angle in range(0, 360, 90):
            p |= turn(poly(10,12, 14,12, 17,1, 10,2), angle+45).translated(0,-3)
        return p
    if key == "tent":
        return poly(0,22, 10,5, 8,2, 10,0, 12,3, 14,0, 16,2, 14,5, 24,22, 17,22, 12,12, 7,22)
    if key == "fire":
        p = QPainterPath(QPointF(9,24))
        p.cubicTo(-1,20, 1,13, 6,8)
        p.lineTo(7,14)
        p.quadTo(13,9, 10,0)
        p.quadTo(18,4, 17,13)
        p.lineTo(20,9)
        p.quadTo(26,21, 15,24)
        p.quadTo(17,19, 12,14)
        p.quadTo(8,19, 9,24)
        return p
    if key == "camera":
        return (box(0,5,24,17,3) | box(7,2,10,6,2)) - oval(12,13,5)
    if key == "signpost":
        return box(10,0,4,24) | poly(2,2, 20,2, 24,6, 20,9, 2,9) | poly(0,15, 4,12, 22,12, 22,19, 4,19)
    if key == "bench":
        return (box(0,12,24,4) | box(2,2,20,7,1) | box(4,6,3,16) | box(17,6,3,16))
    if key == "boat":
        return poly(0,17, 24,17, 19,23, 5,23) | poly(11,0, 11,15, 1,15) | poly(14,4, 23,15, 14,15)
    if key == "fish":
        return (oval(14,12,10,7) | poly(0,4, 10,12, 0,20)) - oval(19,11,1.8)
    if key == "paw":
        return (oval(12,17,6) | oval(8,19,4) | oval(16,19,4) | oval(3,10,2.7,3.8)
                | oval(8.5,5,2.7,3.8) | oval(15.5,5,2.7,3.8) | oval(21,10,2.7,3.8))
    return oval(12,12,12)


@lru_cache(maxsize=256)
def _path(key: str, size: float) -> QPainterPath:
    if key == "square":
        return box(-size/2, -size/2, size, size)
    if key == "triangle":
        return poly(0, -size/2, size/2, size/2, -size/2, size/2)
    if key == "circle":
        return oval(0, 0, size/2)
    p = silhouette(key)
    rect = p.boundingRect()
    factor = size / max(rect.width(), rect.height())
    return QTransform.fromScale(factor, factor).map(p.translated(-rect.center()))


def marker_path(symbol: str, size: float) -> QPainterPath:
    key = "square" if (symbol or "").startswith("png:") else (symbol or "circle").strip().lower()
    return QPainterPath(_path(key, size))


def draw_marker(painter, path, symbol):
    # Keep narrow stems visible even when the pen is wider than the stem.
    if symbol in ("circle", "square", "triangle"):
        painter.drawPath(path)
        return
    pen = painter.pen()
    if pen.style() != Qt.NoPen:
        pen.setJoinStyle(Qt.RoundJoin)
        painter.strokePath(path, pen)
    painter.fillPath(path, painter.brush())


@lru_cache(maxsize=128)
def marker_image(symbol):
    image = QImage()
    try:
        raw = base64.b64decode(symbol[4:65540], validate=True)
        if raw[:8] == b"\x89PNG\r\n\x1a\n" and max(int.from_bytes(raw[i:i+4], "big") for i in [16,20]) <= 128:
            image.loadFromData(raw, "PNG")
    except ValueError:
        pass
    return image


class SymbolItem(QGraphicsPathItem):
    """Keep the centre clickable for hollow and disconnected symbols."""

    def paint(self, painter, option, widget=None):
        if self.data(4) in ("circle", "square", "triangle", "png"):
            return super().paint(painter, option, widget)
        painter.setBrush(self.brush())
        painter.setPen(self.pen())
        draw_marker(painter, self.path(), self.data(4))

    def shape(self):
        path = super().shape()
        if path.contains(QPointF(0, 0)):
            return path
        return path.united(oval(0, 0, min(4, self.path().boundingRect().width()/2)))
