"""Compile the vector GeoPoint mark for Qt and Windows."""
from __future__ import annotations

from pathlib import Path
from struct import pack

from PySide6.QtCore import QBuffer, QIODevice, Qt
from PySide6.QtGui import QImage, QPainter
from PySide6.QtSvg import QSvgRenderer

RESOURCES = Path(__file__).resolve().parents[1] / "src" / "rme_mapper" / "resources"
SIZES = (16, 20, 24, 28, 32, 36, 40, 48, 56, 64, 72, 80, 96, 128, 160, 192, 256)


def main():
    source = QSvgRenderer(str(RESOURCES / "icon.svg"))
    if not source.isValid():
        raise ValueError("Invalid SVG")
    header = pack("<HHH", 0, 1, len(SIZES))
    offset = len(header) + 16 * len(SIZES)
    images = []
    for size in SIZES:
        surface = QImage(size * 4, size * 4, QImage.Format_ARGB32_Premultiplied)
        surface.fill(Qt.transparent)
        with QPainter(surface) as painter:
            source.render(painter)
        pix = surface.scaled(size, size, Qt.KeepAspectRatio, Qt.SmoothTransformation)
        buffer = QBuffer()
        buffer.open(QIODevice.WriteOnly)
        if not pix.save(buffer, "PNG"):
            raise OSError("PNG encoding failed")
        png = bytes(buffer.data())
        images.append(png)
        # ICO uses zero for a dimension of 256 pixels.
        header += pack("<BBBBHHII", size % 256, size % 256, 0, 0, 1, 32, len(png), offset)
        offset += len(png)
    (RESOURCES / "icon.png").write_bytes(images[-1])
    (RESOURCES / "icon.ico").write_bytes(header + b"".join(images))


if __name__ == "__main__":
    main()
