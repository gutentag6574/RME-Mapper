"""Экранный оверлей масштабной линейки (ScaleOverlayWidget) в левом верхнем углу холста карты."""
from __future__ import annotations


import math
from typing import Any

from PySide6.QtCore import QPointF, QRectF, QSize, Qt
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QPainter, QPen
from PySide6.QtWidgets import QWidget




class ScaleOverlayWidget(QWidget):
    """Компактный экранный виджет масштаба в левом верхнем углу холста карты."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("scaleOverlayWidget")
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)

        self._label_text: str = ""
        self._ratio_text: str = ""
        self._bar_width_px: float = 100.0
        self._distance_m: float = 0.0
        self._is_map_loaded: bool = False
        self._indicator_visible: bool = True

        self._primary = QFont("Segoe UI", 10, QFont.DemiBold)
        self._secondary = QFont("Segoe UI", 9, QFont.Normal)
        self.ink = "#0f172a"
        self.hide()

    @property
    def distance_m(self) -> float:
        """Текущее геодезическое расстояние линейки в метрах."""
        return self._distance_m

    def text(self) -> str:
        """Текст подписи масштаба."""
        return self._label_text

    def set_map_loaded(self, loaded: bool) -> None:
        """Обновление флага наличия загруженной карты."""
        self._is_map_loaded = loaded
        self._update_visibility()

    def set_indicator_visible(self, visible: bool) -> None:
        """Переключение видимости пользователем (через меню Вид)."""
        self._indicator_visible = visible
        self._update_visibility()

    def is_indicator_visible(self) -> bool:
        """Проверка флага видимости индикатора."""
        return self._indicator_visible

    def _update_visibility(self) -> None:
        """Синхронизация видимости виджета."""
        if self._is_map_loaded and self._indicator_visible and bool(self._label_text):
            self.show()
        else:
            self.hide()

    def update_scale(self, label_text: str, bar_width_px: float, distance_m: float = 0.0) -> None:
        """Обновление параметров масштаба и перерисовка."""
        if not all(math.isfinite(v) for v in (bar_width_px, distance_m)) or bar_width_px <= 0:
            self._label_text = ""
            self._ratio_text = ""
            self._update_visibility()
            return
        self._label_text = label_text
        if distance_m > 0.0:
            dpi = max(1.0, self.logicalDpiX())
            denominator = (distance_m / max(bar_width_px, 1.0)) * dpi / 0.0254
            rounded = round(denominator, -max(0, int(math.log10(max(denominator, 1))) - 2))
            self._ratio_text = "≈1:" + f"{max(1, round(rounded)):,}".replace(",", " ")
        else:
            self._ratio_text = ""
        self._bar_width_px = float(bar_width_px)
        self._distance_m = distance_m
        self._update_geometry()
        self._update_visibility()
        self.update()

    def _update_geometry(self) -> None:
        main = QFontMetricsF(self._primary, self)
        small = QFontMetricsF(self._secondary, self)
        self._row_h = math.ceil(max(main.height(), small.height())) + 2
        text_width = main.horizontalAdvance(self._label_text)
        if self._ratio_text:
            text_width += small.horizontalAdvance(self._ratio_text) + 18
        self.resize(math.ceil(max(self._bar_width_px, text_width)) + 26, self._row_h + 27)
        self.setAccessibleName("  ".join((self._label_text, self._ratio_text)).strip())

    def sizeHint(self) -> QSize:
        return self.size()

    def paintEvent(self, event: Any) -> None:
        if not self._label_text or not self._is_map_loaded:
            return

        from rme_mapper.ui.theme_manager import get_theme_manager
        palette = get_theme_manager().get_palette()
        background = QColor(palette.BG_PANEL)
        background.setAlpha(248)
        ink = QColor(self.ink)
        if not ink.isValid() or abs(ink.lightness() - background.lightness()) < 80:
            ink = QColor(palette.TEXT_PRIMARY)
        accent = QColor(palette.ACCENT)
        with QPainter(self) as painter:
            painter.setRenderHint(QPainter.Antialiasing)
            painter.setBrush(background)
            painter.setPen(QPen(QColor(palette.BORDER), 1))
            painter.drawRoundedRect(QRectF(self.rect()).adjusted(.5, .5, -.5, -.5), 11, 11)
            row = QRectF(12, 6, self.width() - 24, self._row_h)
            painter.setFont(self._primary)
            painter.setPen(ink)
            painter.drawText(row, Qt.AlignVCenter | (Qt.AlignLeft if self._ratio_text else Qt.AlignHCenter),
                             self._label_text)
            if self._ratio_text:
                painter.setFont(self._secondary)
                painter.setPen(QColor(palette.TEXT_SECONDARY))
                painter.drawText(row, Qt.AlignRight | Qt.AlignVCenter, self._ratio_text)

            # The tick centres span the actual ground distance, independent of text width.
            start = (self.width() - self._bar_width_px) / 2
            y = self.height() - 12
            painter.setPen(QPen(accent, 2.5, Qt.SolidLine, Qt.RoundCap))
            painter.drawLine(QPointF(start, y), QPointF(start + self._bar_width_px, y))
            painter.setPen(QPen(accent, 2, Qt.SolidLine, Qt.RoundCap))
            for i, size in enumerate((6, 2, 4, 2, 6)):
                x = start + i * self._bar_width_px / 4
                painter.drawLine(QPointF(x, y), QPointF(x, y - size))
