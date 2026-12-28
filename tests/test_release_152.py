"""Regression coverage for the 1.5.2 map and layout fixes."""
from __future__ import annotations

from pathlib import Path
import os

from PySide6.QtCore import QPoint, QRectF
from PySide6.QtGui import QFontDatabase
from PySide6.QtWidgets import QPushButton, QScrollArea, QStyle, QStyleOptionButton

from rme_mapper.maps.map_canvas import MapCanvas
from rme_mapper.maps.measure_label import MeasureLabel
from rme_mapper.maps.scale_overlay import ScaleOverlayWidget
from rme_mapper.services.app_settings_service import AppSettingsService
from rme_mapper.ui.settings_dialog import SettingsDialog
from rme_mapper.ui.theme_manager import get_theme_manager


def test_measure_labels_stay_inside_view_and_clear_on_finish(qapp):
    canvas = MapCanvas()
    canvas.set_active_crs("EPSG:3857")
    canvas.resize(800, 550)
    canvas.setSceneRect(-2000, -2000, 4000, 4000)
    canvas.show()
    try:
        canvas.centerOn(0, 0)
        qapp.processEvents()
        assert canvas._leg_text((0, 0), (100, 0)).endswith("90.0°")
        assert canvas._leg_text((0, 0), (0, -100)).endswith("0.0°")
        assert not canvas._leg_text((0, 0), (0, 0))
        canvas.set_interaction_mode("measure_distance")
        for point in (QPoint(95, 120), QPoint(420, 200), QPoint(650, 400)):
            canvas._add_measurement_vertex(canvas.mapToScene(point))
        assert len(canvas._measure_legs) == 2
        rect = canvas.viewport().rect()
        for corner in (rect.topLeft(), rect.bottomRight(), rect.topRight(), rect.bottomLeft()):
            pos = canvas.mapToScene(corner)
            canvas._measure_temp_pos = (pos.x(), pos.y())
            canvas._update_measure_preview()
            qapp.processEvents()
            live = next(i for i in canvas._measure_active_items if isinstance(i, MeasureLabel))
            assert live.isVisible() and "°" in live.text and "\n" in live.text
            for item in [live, *canvas._measure_legs]:
                if item.isVisible():
                    bounds = item.deviceTransform(canvas.viewportTransform()).mapRect(item.boundingRect())
                    assert QRectF(rect).contains(bounds)
        canvas._finish_measurement(closed=True)
        assert not canvas._measure_legs
        labels = [i for i in canvas.scene().items() if isinstance(i, MeasureLabel)]
        assert len(labels) == 1 and labels[0].isVisible()
        canvas.clear_measurements()
        assert not any(isinstance(i, MeasureLabel) for i in canvas.scene().items())
    finally:
        canvas.close()


def test_scale_retains_actual_pixel_length_and_hides_invalid_values(qapp):
    scale = ScaleOverlayWidget()
    scale.set_map_loaded(True)
    try:
        for px in (42, 89, 190):
            scale.update_scale("50 м", px, 50)
            assert scale.isVisible() and scale.width() > px
            assert scale._bar_width_px == px and scale._ratio_text.startswith("≈1:")
        scale.update_scale("50 м", float("nan"), 50)
        assert not scale.isVisible()
    finally:
        scale.close()


def test_narrow_settings_keep_buttons_and_selected_section(qapp):
    # Qt offscreen on Windows may otherwise use a fixed-width fallback.
    fonts = Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts"
    ids = [QFontDatabase.addApplicationFont(str(font)) for font in
           (fonts / "segoeui.ttf", fonts / "seguisb.ttf", fonts / "segoeuib.ttf") if font.is_file()]
    dialog = SettingsDialog(AppSettingsService(), initial_section="help_about")
    dialog.setStyleSheet(get_theme_manager().get_stylesheet("light"))
    dialog.show()
    try:
        for width in (640, 840):
            dialog.resize(width, 560)
            qapp.processEvents()
            assert dialog.section_picker.isVisible() == (width == 640)
            assert dialog.nav_list.isVisible() == (width == 840)
            assert dialog.section_picker.currentData() == "help_about"
            for key in ("updates", "help_about"):
                dialog.section_picker.setCurrentIndex(dialog.SECTION_KEYS.index(key))
                qapp.processEvents()
                assert dialog.stack.currentIndex() == dialog.nav_list.currentRow() == dialog.SECTION_KEYS.index(key)
                for area in dialog.findChildren(QScrollArea):
                    if area.isVisible():
                        assert area.horizontalScrollBar().maximum() == 0, (key, width)
                for button in dialog.findChildren(QPushButton):
                    if not button.isVisible() or not button.text():
                        continue
                    opt = QStyleOptionButton()
                    button.initStyleOption(opt)
                    rect = button.style().subElementRect(QStyle.SE_PushButtonContents, opt, button)
                    assert rect.width() >= button.fontMetrics().horizontalAdvance(button.text()), button.text()
                    assert rect.height() >= button.fontMetrics().height(), button.text()
    finally:
        dialog.reject()
        for font_id in ids:
            if font_id >= 0:
                QFontDatabase.removeApplicationFont(font_id)
