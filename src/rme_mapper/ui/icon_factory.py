"""One 24-unit outline grid for the application tools, independent of OS icons."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer


# All endpoints use round caps. Redo is the same curve as undo, reflected
# around x=12, so the two arrows always have identical weight and alignment.
_PATHS = {
    "pencil": "M4 16L16 4Q18 2 20 4Q22 6 20 8L8 20L3 21Z M14 6L18 10 M4 16L8 20 M13 21H21",
    "settings": "M10 2H14L14.8 4.7L17 5.7L19.6 4.8L21.8 8.5L19.9 10.4V13.6L21.8 15.5L19.6 19.2L17 18.3L14.8 19.3L14 22H10L9.2 19.3L7 18.3L4.4 19.2L2.2 15.5L4.1 13.6V10.4L2.2 8.5L4.4 4.8L7 5.7L9.2 4.7Z M15.5 12A3.5 3.5 0 1 1 8.5 12A3.5 3.5 0 1 1 15.5 12Z",
    "lock": "M5 10H19V21H5Z M8 10V7A4 4 0 0 1 16 7V10 M12 14V17",
    "bookmark": "M5 4Q5 2 7 2H17Q19 2 19 4V22L12 17L5 22Z M9 9H15 M12 6V12",
    "open_map": "M2 5 9 2.5 15 5 22 2.5V19L15 21.5 9 19 2 21.5Z M9 2.5V19 M15 5V21.5",
    "open_project": "M2 6Q2 4 4 4H9L12 7H20Q22 7 22 9V18Q22 20 20 20H4Q2 20 2 18Z M2 10H22",
    "globe": "M22 12A10 10 0 1 1 2 12A10 10 0 1 1 22 12Z M2 12H22 "
             "M12 2C6 7 6 17 12 22C18 17 18 7 12 2Z",
    "save": "M5 3H16L21 8V19Q21 21 19 21H5Q3 21 3 19V5Q3 3 5 3Z M8 3V9H15V3 M7 21V14H17V21",
    "undo": "M9 3.5 3 9.5 9 15.5 M3 9.5H13C18.5 9.5 21 13 21 18.5V20",
    "layers": "M2 7 12 2 22 7 12 12Z M2 12 12 17 22 12 M2 17 12 22 22 17",
    "add_point": "M20 10C20 15.5 12 22 12 22S4 15.5 4 10A8 8 0 0 1 20 10Z M9 10H15 M12 7V13",
    "fit_map": "M3 9V3H9 M15 3H21V9 M21 15V21H15 M9 21H3V15 M8 8H16V16H8Z",
    "focus_map": "M3 9V3H9 M3 3 10 10 M15 3H21V9 M21 3 14 10 M21 15V21H15 M21 21 14 14 "
                 "M9 21H3V15 M3 21 10 14",
    "export": "M12 15V3 M6.5 8.5 12 3 17.5 8.5 M3 14V19Q3 21 5 21H19Q21 21 21 19V14",
    "measure_distance": "M2 16 16 2 22 8 8 22Z M6 12 8.5 14.5 M10 8 12.5 10.5 M14 4 16.5 6.5",
    "measure_area": "M5 3H9V7H5Z M17 6H21V10H17Z M15 17H19V21H15Z M2 15H6V19H2Z "
                    "M9 5 17 7 M19 10 18 17 M15 19 6 17 M4 15 6 7",
    "clear": "M3 6H21 M9 6V3H15V6 M5 6 6 19Q6 21 8 21H16Q18 21 18 19L19 6 M10 10V17 M14 10V17",
    "search": "M17 10A7 7 0 1 1 3 10A7 7 0 1 1 17 10Z M15 15 21 21",
    "zoom_in": "M4 12H20 M12 4V20",
    "zoom_out": "M4 12H20",
}


def render_toolbar_icon(kind: str, color_hex: str, *, size: int = 20, disabled: str | None = None) -> QIcon:
    """Rasterize each state at native sizes, including fractional Windows scaling."""
    path = _PATHS["undo" if kind == "redo" else kind]
    mirror = ' transform="translate(24 0) scale(-1 1)"' if kind == "redo" else ""
    icon = QIcon()
    for mode, color in ((QIcon.Mode.Normal, color_hex), (QIcon.Mode.Disabled, disabled)):
        if not color:
            continue
        svg = (
            '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24">'
            f'<path d="{path}"{mirror} fill="none" stroke="{QColor(color).name()}" '
            'stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/></svg>'
        )
        renderer = QSvgRenderer(svg.encode("ascii"))
        for scale in (1, 1.25, 1.5, 2):
            pixels = round(size * scale)
            pixmap = QPixmap(pixels, pixels)
            pixmap.fill(Qt.GlobalColor.transparent)
            with QPainter(pixmap) as painter:
                renderer.render(painter)
            pixmap.setDevicePixelRatio(pixels / size)
            icon.addPixmap(pixmap, mode)
    return icon
