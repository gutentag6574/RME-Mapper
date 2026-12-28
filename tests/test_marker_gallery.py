"""Point symbols across editing, storage and export."""
from __future__ import annotations

import json

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QImage, QPainter
from PySide6.QtTest import QTest

from rme_mapper.exporters.decorations import MapDecorationRenderer
from rme_mapper.exporters.map_renderer import MapRenderer
from rme_mapper.importers.import_service import ImportService
from rme_mapper.maps.map_canvas import MapCanvas
from rme_mapper.models.map_point import MapPoint
from rme_mapper.models.marker_catalog import SYMBOLS
from rme_mapper.models.point_style import StyleValidator
from rme_mapper.services.app_settings_service import AppSettingsService
from rme_mapper.services.project_service import ProjectService
from rme_mapper.ui.bulk_point_style_dialog import BulkPointStyleDialog
from rme_mapper.ui.point_dialog import PointDialog
from rme_mapper.ui.settings_dialog import SettingsDialog


def test_search_category_and_keyboard(qapp):
    dlg = PointDialog(point=MapPoint("Test", 56, 47, symbol="tree"))
    dlg.tab_widget.setCurrentIndex(2)
    dlg.show()
    qapp.processEvents()
    combo = dlg.symbol_combo
    try:
        assert combo.currentData() == "tree"
        assert combo.count() == len(SYMBOLS)
        combo.showPopup()
        g = combo.gallery
        g.group.setCurrentIndex(g.group.findData("plants"))
        assert g.grid.count() == 16
        g.search.setText("куст")
        assert g.grid.count() == 1
        QTest.keyClick(g.search, Qt.Key_Return)
        assert not g.isVisible()
        assert combo.currentData() == dlg.preview_widget.symbol == "shrub"
        combo.showPopup()
        g.search.setText("grass")
        qapp.processEvents()
        QTest.mouseClick(g.grid.viewport(), Qt.LeftButton, pos=g.grid.visualItemRect(g.grid.item(0)).center())
        assert combo.currentData() == dlg.preview_widget.symbol == "grass"
        combo.showPopup()
        g.search.setText("missing")
        assert not g.grid.count()
        QTest.keyClick(g.search, Qt.Key_Escape)
        assert combo.currentData() == "grass"
    finally:
        combo.hidePopup()
        dlg.reject()


def test_defaults_and_batch(qapp):
    settings = AppSettingsService()
    settings._set_str("points/defaults", '{"symbol":"plant"}')
    assert settings.get_point_defaults()["symbol"] == "plant"
    prefs = SettingsDialog(settings)
    single = PointDialog()
    bulk = BulkPointStyleDialog(point_count=3)
    try:
        assert prefs.shape.currentData() == single.symbol_combo.currentData() == "plant"
        bulk.chk_symbol.setChecked(True)
        bulk.combo_symbol.setCurrentIndex(bulk.combo_symbol.findData("pine"))
        assert bulk.get_style_changes() == {"symbol": "pine"}
    finally:
        for dialog in (prefs, single, bulk):
            dialog.reject()


def test_project_round_trip_and_csv(tmp_path):
    points = [MapPoint(key, 51, i, symbol=key) for i, key in enumerate(SYMBOLS)]
    for p in points:
        assert StyleValidator.validate_symbol(p.symbol) == p.symbol
    project = ProjectService.build_project_data(points=points, map_path=tmp_path / "test.gpkg")
    file = ProjectService.save_project(project, tmp_path / "plants.gpmap")
    assert [p.symbol for p in ProjectService.load_project(file).points] == list(SYMBOLS)
    legacy_points = json.loads(file.read_text(encoding="utf-8"))["points"]
    assert [p["symbol"] for p in legacy_points] == ["circle", "square", "triangle"] + ["circle"] * (len(points) - 3)
    table = tmp_path / "test.csv"
    for index in (1, 2):
        rows = [f"56;{i};{names[index]}" for i, names in enumerate(SYMBOLS.values())]
        table.write_text("lat;lon;symbol\n" + "\n".join(rows), encoding="utf-8")
        assert [p.symbol for p in ImportService().validate_file(table).points] == list(SYMBOLS)


def test_all_shapes_are_distinct_on_map_and_image(qapp):
    canvas = MapCanvas()
    points = [MapPoint(key, 0, 0, symbol=key, size=34, stroke_width=0) for key in SYMBOLS]
    canvas.add_user_points_batch([(p, i, 0, None) for i, p in enumerate(points)])
    images = set()
    for p in points:
        item = canvas._marker_items[p.id]
        path = item.path()
        assert not path.isEmpty()
        assert item.shape().contains(QPointF())
        assert abs(max(path.boundingRect().width(), path.boundingRect().height()) - p.size) < .05
        image = QImage(48, 48, QImage.Format_ARGB32)
        image.fill(Qt.transparent)
        with QPainter(image) as painter:
            painter.setRenderHint(QPainter.Antialiasing)
            MapRenderer._render_points(painter, [p], "OGC:CRS84", -24, 24, 1, 1)
        images.add(bytes(image.constBits()))
    assert len(images) == len(points)
    canvas.close()
    image = QImage(600, 400, QImage.Format_ARGB32)
    image.fill(Qt.transparent)
    with QPainter(image) as painter:
        rect = MapDecorationRenderer.render_legend(painter, points, False, "bottom_right",
                                                  QRectF(image.rect()), 1, 12)
        assert not rect.isEmpty() and QRectF(image.rect()).contains(rect)
