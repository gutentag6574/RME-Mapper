"""Панель отображения свойств выбранной пользовательской точки."""
from __future__ import annotations


import logging
from typing import Any, Callable
from PySide6.QtCore import Qt
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (
    QFormLayout,
    QFrame,
    QScrollArea,
    QHBoxLayout,
    QLabel,
    QVBoxLayout,
    QWidget,
)

from rme_mapper.i18n import get_translation_service, tr
from rme_mapper.models.map_point import MapPoint
from rme_mapper.services.geodesic_service import GeodesicService

logger = logging.getLogger("rme_mapper.ui.panels.properties_panel")

SYMBOL_DISPLAY_NAMES = {
    "circle": "Круг",
    "square": "Квадрат",
    "triangle": "Треугольник",
}


def get_symbol_display_name(symbol: str) -> str:
    """Получение локализованного названия формы маркера."""
    if symbol.startswith("png:"):
        from rme_mapper.ui.attachments import words
        return words("Значок","Icon")
    key = f"shape.{symbol}"
    ts = get_translation_service()
    if ts.has_translation(key):
        return ts.translate(key)
    return SYMBOL_DISPLAY_NAMES.get(symbol, symbol)


class PropertiesPanel(QWidget):
    """Презентационная панель свойств выбранной точки."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("propertiesPanel")

        self._current_point: MapPoint | None = None
        self._group_name_resolver = None
        self._setup_ui()

    def _setup_ui(self) -> None:
        layout = QVBoxLayout(self)
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        layout.setContentsMargins(10, 10, 8, 8)
        layout.setSpacing(6)

        self.title_label = QLabel()
        self.title_label.setObjectName("propertiesTitle")
        title_font = QFont()
        title_font.setBold(True)
        title_font.setPointSize(11)
        self.title_label.setFont(title_font)
        layout.addWidget(self.title_label)

        self.placeholder = QFrame()
        self.placeholder.setObjectName("propertiesPlaceholder")
        self.placeholder.setFrameShape(QFrame.Shape.NoFrame)

        placeholder_layout = QVBoxLayout(self.placeholder)
        placeholder_layout.setContentsMargins(5, 6, 5, 6)
        placeholder_layout.setSpacing(8)

        # Сообщение, если точка не выбрана
        self.prop_empty_label = QLabel()
        self.prop_empty_label.setObjectName("propEmptyLabel")
        self.prop_empty_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.prop_empty_label.setStyleSheet("color: #6B7280; font-size: 12px; padding: 20px 8px;")
        self.prop_empty_label.setWordWrap(True)
        placeholder_layout.addWidget(self.prop_empty_label)

        # Контейнер свойств выбранной точки
        self.prop_container = QWidget()
        self.prop_container.setObjectName("propContainer")
        prop_vbox = QVBoxLayout(self.prop_container)
        prop_vbox.setContentsMargins(0, 0, 0, 0)
        prop_vbox.setSpacing(8)

        # 0. Раздел: Объект (Название, Номер, Категория, Описание, Видимость)
        self.name_form = name_form = QFormLayout()
        name_form.setLabelAlignment(Qt.AlignmentFlag.AlignLeft)

        from rme_mapper.ui.theme_manager import get_theme_manager
        prop_p = get_theme_manager().get_palette()

        self.prop_name_lbl = QLabel()
        self.prop_name_val = QLabel("—")
        self.prop_name_val.setWordWrap(True)
        self.prop_name_val.setObjectName("pointName")
        name_form.addRow(self.prop_name_lbl, self.prop_name_val)

        self.prop_object_number_lbl = QLabel()
        self.prop_object_number_val = QLabel("—")
        self.prop_object_number_val.setWordWrap(True)
        name_form.addRow(self.prop_object_number_lbl, self.prop_object_number_val)

        self.prop_category_lbl = QLabel()
        self.prop_category_val = QLabel("—")
        self.prop_category_val.setWordWrap(True)
        name_form.addRow(self.prop_category_lbl, self.prop_category_val)

        self.prop_group_lbl = QLabel()
        self.prop_group_val = QLabel("—")
        self.prop_group_val.setWordWrap(True)
        name_form.addRow(self.prop_group_lbl, self.prop_group_val)

        self.prop_description_lbl = QLabel()
        self.prop_description_val = QLabel("—")
        self.prop_description_val.setWordWrap(True)
        self.prop_description_val.setWordWrap(True)
        name_form.addRow(self.prop_description_lbl, self.prop_description_val)

        self.prop_visibility_lbl = QLabel()
        self.prop_visibility_val = QLabel("—")
        name_form.addRow(self.prop_visibility_lbl, self.prop_visibility_val)

        prop_vbox.addLayout(name_form)

        # 1. Раздел: Координаты
        self.sec_coords_lbl = QLabel()
        self.sec_coords_lbl.setObjectName("secCoordsLabel")
        prop_vbox.addWidget(self.sec_coords_lbl)

        coords_form = QFormLayout()
        coords_form.setLabelAlignment(Qt.AlignmentFlag.AlignLeft)
        coords_form.setSpacing(4)
        self.prop_lat_lbl = QLabel()
        self.prop_lat_val = QLabel("—")
        coords_form.addRow(self.prop_lat_lbl, self.prop_lat_val)

        self.prop_lon_lbl = QLabel()
        self.prop_lon_val = QLabel("—")
        coords_form.addRow(self.prop_lon_lbl, self.prop_lon_val)
        prop_vbox.addLayout(coords_form)

        # 2. Раздел: Маркер
        self.sec_marker_lbl = QLabel()
        self.sec_marker_lbl.setObjectName("secMarkerLabel")
        prop_vbox.addWidget(self.sec_marker_lbl)

        marker_form = QFormLayout()
        marker_form.setLabelAlignment(Qt.AlignmentFlag.AlignLeft)
        marker_form.setSpacing(4)
        self.prop_shape_lbl = QLabel()
        self.prop_shape_val = QLabel("—")
        marker_form.addRow(self.prop_shape_lbl, self.prop_shape_val)

        self.prop_size_lbl = QLabel()
        self.prop_size_val = QLabel("—")
        marker_form.addRow(self.prop_size_lbl, self.prop_size_val)

        color_row = QHBoxLayout()
        self.prop_color_val = QLabel("—")
        self.prop_color_swatch = QFrame()
        self.prop_color_swatch.setFixedSize(18, 18)
        self.prop_color_swatch.setStyleSheet(f"border: 1px solid {prop_p.BORDER}; border-radius: 3px;")
        color_row.addWidget(self.prop_color_val)
        color_row.addWidget(self.prop_color_swatch)
        color_row.addStretch()
        self.prop_color_lbl = QLabel()
        marker_form.addRow(self.prop_color_lbl, color_row)

        self.prop_opacity_lbl = QLabel()
        self.prop_opacity_val = QLabel("—")
        marker_form.addRow(self.prop_opacity_lbl, self.prop_opacity_val)

        stroke_row = QHBoxLayout()
        self.prop_stroke_val = QLabel("—")
        self.prop_stroke_swatch = QFrame()
        self.prop_stroke_swatch.setFixedSize(18, 18)
        self.prop_stroke_swatch.setStyleSheet(f"border: 1px solid {prop_p.BORDER}; border-radius: 3px;")
        stroke_row.addWidget(self.prop_stroke_val)
        stroke_row.addWidget(self.prop_stroke_swatch)
        stroke_row.addStretch()
        self.prop_stroke_lbl = QLabel()
        marker_form.addRow(self.prop_stroke_lbl, stroke_row)

        prop_vbox.addLayout(marker_form)

        # 3. Раздел: Зона
        self.sec_zone_lbl = QLabel()
        self.sec_zone_lbl.setObjectName("secZoneLabel")
        prop_vbox.addWidget(self.sec_zone_lbl)

        self.zone_form = zone_form = QFormLayout()
        zone_form.setLabelAlignment(Qt.AlignmentFlag.AlignLeft)
        zone_form.setSpacing(4)
        self.prop_zone_lbl = QLabel()
        self.prop_zone_val = QLabel("—")
        zone_form.addRow(self.prop_zone_lbl, self.prop_zone_val)

        self.prop_zone_radius_lbl = QLabel()
        self.prop_zone_radius_val = QLabel("—")
        zone_form.addRow(self.prop_zone_radius_lbl, self.prop_zone_radius_val)

        zone_color_row = QHBoxLayout()
        self.prop_zone_color_val = QLabel("—")
        self.prop_zone_color_swatch = QFrame()
        self.prop_zone_color_swatch.setFixedSize(18, 18)
        self.prop_zone_color_swatch.setStyleSheet("border: 1px solid #999; border-radius: 3px;")
        zone_color_row.addWidget(self.prop_zone_color_val)
        zone_color_row.addWidget(self.prop_zone_color_swatch)
        zone_color_row.addStretch()
        self.prop_zone_color_lbl = QLabel()
        zone_form.addRow(self.prop_zone_color_lbl, zone_color_row)

        self.prop_zone_opacity_lbl = QLabel()
        self.prop_zone_opacity_val = QLabel("—")
        zone_form.addRow(self.prop_zone_opacity_lbl, self.prop_zone_opacity_val)

        zone_border_row = QHBoxLayout()
        self.prop_zone_border_val = QLabel("—")
        self.prop_zone_border_swatch = QFrame()
        self.prop_zone_border_swatch.setFixedSize(18, 18)
        self.prop_zone_border_swatch.setStyleSheet("border: 1px solid #999; border-radius: 3px;")
        zone_border_row.addWidget(self.prop_zone_border_val)
        zone_border_row.addWidget(self.prop_zone_border_swatch)
        zone_border_row.addStretch()
        self.prop_zone_border_lbl = QLabel()
        zone_form.addRow(self.prop_zone_border_lbl, zone_border_row)

        prop_vbox.addLayout(zone_form)

        self.prop_container.setVisible(False)
        placeholder_layout.addWidget(self.prop_container)
        placeholder_layout.addStretch()

        scroll = QScrollArea()
        scroll.setObjectName("propertyScroll")
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setWidgetResizable(True)
        scroll.setWidget(self.placeholder)
        layout.addWidget(scroll, stretch=1)
        for label in self.prop_container.findChildren(QLabel):
            label.setTextFormat(Qt.TextFormat.PlainText)
            label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            if label in (self.prop_color_val, self.prop_stroke_val, self.prop_zone_border_val,
                         self.prop_zone_color_val):
                label.setWordWrap(True)
        self.retranslate_ui()

    def retranslate_ui(self) -> None:
        """Обновление локализованных меток и динамических значений."""
        self.title_label.setText(tr("panel.properties"))
        self.prop_empty_label.setText(tr("properties.empty_hint"))

        self.sec_coords_lbl.setText(tr("properties.section_coords"))
        self.sec_marker_lbl.setText(tr("properties.section_marker"))
        self.sec_zone_lbl.setText(tr("properties.section_zone"))

        self.prop_name_lbl.setText(tr('properties.name'))
        self.prop_object_number_lbl.setText(tr('properties.object_number'))
        self.prop_category_lbl.setText(tr('properties.category'))
        self.prop_group_lbl.setText(tr('properties.group'))
        self.prop_description_lbl.setText(tr('properties.description'))
        self.prop_visibility_lbl.setText(tr('properties.visibility'))

        self.prop_lat_lbl.setText(tr('properties.latitude'))
        self.prop_lon_lbl.setText(tr('properties.longitude'))
        self.prop_shape_lbl.setText(tr('properties.shape'))
        self.prop_size_lbl.setText(tr('properties.size'))
        self.prop_color_lbl.setText(tr('properties.color'))
        self.prop_opacity_lbl.setText(tr('properties.opacity'))
        self.prop_stroke_lbl.setText(tr('properties.stroke'))

        self.prop_zone_lbl.setText(tr('properties.zone'))
        self.prop_zone_radius_lbl.setText(tr('properties.radius'))
        self.prop_zone_color_lbl.setText(tr('properties.zone_color'))
        self.prop_zone_opacity_lbl.setText(tr('properties.zone_opacity'))
        self.prop_zone_border_lbl.setText(tr('properties.zone_border'))

        if self._current_point is not None:
            self._render_point_data(self._current_point)

    def update_properties(self, point: MapPoint | None) -> None:
        """Отображение свойств переданной точки."""
        self._current_point = point
        if point is None:
            self.clear()
            return

        self.prop_empty_label.setVisible(False)
        self.prop_container.setVisible(True)
        self._render_point_data(point)

    def set_group_name_resolver(self, resolver: Any) -> None:
        """Установка функции получения названия группы по ее ID."""
        self._group_name_resolver = resolver
        if self._current_point is not None:
            self._render_point_data(self._current_point)

    def _render_point_data(self, point: MapPoint) -> None:
        for label, value in ((self.prop_object_number_lbl, point.object_number),
                             (self.prop_category_lbl, point.category),
                             (self.prop_description_lbl, point.description)):
            self.name_form.setRowVisible(label, bool(value))
        for row in range(1, self.zone_form.rowCount()):
            self.zone_form.setRowVisible(row, point.zone_enabled)
        self.prop_name_val.setText(point.name or "—")
        self.prop_object_number_val.setText(point.object_number or "—")
        self.prop_category_val.setText(point.category or "—")
        if self._group_name_resolver:
            grp_name = self._group_name_resolver(point.group_id)
        else:
            grp_name = tr("groups.ungrouped") if not point.group_id else point.group_id
        self.prop_group_val.setText(grp_name or tr("groups.ungrouped"))
        self.prop_description_val.setText(point.description or "—")
        self.prop_visibility_val.setText(tr("properties.visible_yes") if point.visible else tr("properties.visible_no"))

        px_unit = tr("unit.px")
        self.prop_lat_val.setText(f"{point.latitude:.6f}")
        self.prop_lon_val.setText(f"{point.longitude:.6f}")
        self.prop_shape_val.setText(get_symbol_display_name(point.symbol))
        self.prop_size_val.setText(f"{point.size:.1f} {px_unit}")
        self.prop_color_val.setText(f"RGB({point.red}, {point.green}, {point.blue})")
        self.prop_color_swatch.setStyleSheet(
            f"background-color: rgb({point.red}, {point.green}, {point.blue}); "
            f"border: 1px solid #777; border-radius: 3px;"
        )
        self.prop_opacity_val.setText(f"{int(point.opacity)}%")
        self.prop_stroke_val.setText(
            f"RGB({point.stroke_red}, {point.stroke_green}, {point.stroke_blue}), {point.stroke_width:.1f} {px_unit}"
        )
        self.prop_stroke_swatch.setStyleSheet(
            f"background-color: rgb({point.stroke_red}, {point.stroke_green}, {point.stroke_blue}); "
            f"border: 1px solid #777; border-radius: 3px;"
        )

        self.prop_zone_val.setText(tr("common.yes") if point.zone_enabled else tr("common.no"))
        if point.zone_enabled:
            self.prop_zone_radius_val.setText(GeodesicService.format_radius(point.radius_m, True))
            self.prop_zone_color_val.setText(f"RGB({point.zone_red}, {point.zone_green}, {point.zone_blue})")
            self.prop_zone_color_swatch.setStyleSheet(
                f"background-color: rgb({point.zone_red}, {point.zone_green}, {point.zone_blue}); "
                f"border: 1px solid #777; border-radius: 3px;"
            )
            self.prop_zone_opacity_val.setText(f"{point.zone_opacity}%")
            b_style_name = tr(f"border_style.{point.zone_border_style}") if get_translation_service().has_translation(f"border_style.{point.zone_border_style}") else point.zone_border_style
            self.prop_zone_border_val.setText(
                f"RGB({point.zone_border_red}, {point.zone_border_green}, {point.zone_border_blue})\n"
                f"{point.zone_border_width:.1f} {px_unit}, {b_style_name}"
            )
            self.prop_zone_border_swatch.setStyleSheet(
                f"background-color: rgb({point.zone_border_red}, {point.zone_border_green}, {point.zone_border_blue}); "
                f"border: 1px solid #777; border-radius: 3px;"
            )
        else:
            self.prop_zone_radius_val.setText("—")
            self.prop_zone_color_val.setText("—")
            self.prop_zone_color_swatch.setStyleSheet(
                "background-color: transparent; border: 1px solid #ccc; border-radius: 3px;"
            )
            self.prop_zone_opacity_val.setText("—")
            self.prop_zone_border_val.setText("—")
            self.prop_zone_border_swatch.setStyleSheet(
                "background-color: transparent; border: 1px solid #ccc; border-radius: 3px;"
            )

    def clear(self) -> None:
        """Очистка панели свойств при отсутствии выбора."""
        self._current_point = None
        self.prop_container.setVisible(False)
        self.prop_empty_label.setVisible(True)
