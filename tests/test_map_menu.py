"""Mouse interactions on a Web Mercator map with no network access."""
from __future__ import annotations

from unittest.mock import patch

import pytest
from pyproj import Transformer
from PySide6.QtCore import QPoint, Qt, QTimer
from PySide6.QtGui import QIcon
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QMessageBox

from rme_mapper.maps.online_tile_manager import OnlineTileManager
from rme_mapper.models.map_point import MapPoint
from rme_mapper.ui.main_window import MainWindow
from rme_mapper.ui.point_dialog import PointDialog


@pytest.fixture
def window(qapp):
    with patch.object(OnlineTileManager, "update_viewport"):
        win = MainWindow()
        win.resize(1280, 800)
        win.show()
        win.map_controller.load_online_map()
        qapp.processEvents()
        yield win
        if qapp.activePopupWidget():
            qapp.activePopupWidget().close()
        win.project_controller.set_modified(False)
        win.close()


def click_menu(canvas, pos, key):
    QTest.mouseClick(canvas.viewport(), Qt.MouseButton.RightButton, pos=pos)
    popup = QApplication.activePopupWidget()
    assert popup is not None and popup.objectName() == "mapContextMenu"
    action = next(a for a in popup.actions() if a.objectName() == key)
    QTest.mouseClick(popup, Qt.MouseButton.LeftButton, pos=popup.actionGeometry(action).center())


@pytest.fixture
def marker(window, qapp):
    canvas = window.map_canvas
    center = canvas.mapToScene(canvas.viewport().rect().center())
    lon, lat = Transformer.from_crs(3857, 4326, always_xy=True).transform(center.x(), -center.y())
    point = MapPoint(name="Station", latitude=lat, longitude=lon, zone_enabled=True, radius_m=100)
    window.point_controller._cmd_add_point(point)
    qapp.processEvents()
    return point.id


def test_direct_drag_preserves_grab_offset_and_undo(window, marker):
    canvas = window.map_canvas
    assert canvas.interaction_mode == "navigation"
    start = canvas.marker_position(marker)
    pos = canvas.mapFromScene(start) + QPoint(4, 1)
    end = pos + QPoint(43, -28)
    delta = canvas.mapToScene(end) - canvas.mapToScene(pos)
    viewport = canvas.viewport()
    QTest.mousePress(viewport, Qt.MouseButton.LeftButton, pos=pos)
    QTest.mouseMove(viewport, end)
    assert canvas._user_zone_items[marker].pos() == delta
    QTest.mouseRelease(viewport, Qt.MouseButton.LeftButton, pos=end)
    assert canvas._user_zone_items[marker].pos().isNull()
    assert (canvas.marker_position(marker) - start - delta).manhattanLength() < 1e-5
    assert canvas.interaction_mode == "navigation"
    window.undo_action.trigger()
    assert (canvas.marker_position(marker) - start).manhattanLength() < 1e-5
    window.redo_action.trigger()
    assert (canvas.marker_position(marker) - start - delta).manhattanLength() < 1e-5


def test_double_click_opens_only_hit_marker_editor(window, marker):
    canvas = window.map_canvas
    before = canvas.marker_position(marker)
    other = MapPoint(name="Other", latitude=40, longitude=50)
    window.point_controller._cmd_add_point(other)
    window.points_panel.select_point_ids([other.id, marker])
    pos = canvas.mapFromScene(canvas.marker_position(marker))
    opened = []

    def rename():
        dialog = QApplication.activeModalWidget()
        if isinstance(dialog, PointDialog):
            opened.append(dialog.name_edit.text())
            dialog.name_edit.setText("Renamed")
            dialog.accept()

    QTest.mouseClick(canvas.viewport(), Qt.MouseButton.LeftButton, pos=pos)
    QTimer.singleShot(0, rename)
    QTest.mouseDClick(canvas.viewport(), Qt.MouseButton.LeftButton, pos=pos)
    assert opened == ["Station"]
    assert window._point_service.get_point(marker).name == "Renamed"
    assert canvas.marker_position(marker) == before
    assert window._point_service.get_point(other.id).name == "Other"
    assert not canvas._is_dragging_point
    window.undo_action.trigger()
    assert window._point_service.get_point(marker).name == "Station"
    assert not window.undo_action.isEnabled()


def test_jitter_and_escape_leave_marker_unchanged(window, marker):
    canvas = window.map_canvas
    start = canvas.marker_position(marker)
    pos = canvas.mapFromScene(start)
    viewport = canvas.viewport()
    for delta in (QPoint(1, 0), QPoint(30, 20)):
        QTest.mousePress(viewport, Qt.MouseButton.LeftButton, pos=pos)
        QTest.mouseMove(viewport, pos + delta)
        if delta.x() > 1:
            QTest.keyClick(viewport, Qt.Key.Key_Escape)
        QTest.mouseRelease(viewport, Qt.MouseButton.LeftButton, pos=pos + delta)
        assert canvas.marker_position(marker) == start
        assert canvas._user_zone_items[marker].pos().isNull()
        assert not window.undo_action.isEnabled()


def test_drag_on_background_pans_and_measurement_takes_priority(window, marker):
    canvas = window.map_canvas
    viewport = canvas.viewport()
    start = canvas.marker_position(marker)
    pos = viewport.rect().center() + QPoint(72, 0)
    before = canvas.mapToScene(pos)
    QTest.mousePress(viewport, Qt.MouseButton.LeftButton, pos=pos)
    QTest.mouseMove(viewport, pos + QPoint(24, 0))
    QTest.mouseRelease(viewport, Qt.MouseButton.LeftButton, pos=pos + QPoint(24, 0))
    assert before != canvas.mapToScene(pos)
    window.measure_distance_action.setChecked(True)
    QTest.mouseClick(viewport, Qt.MouseButton.LeftButton, pos=canvas.mapFromScene(start))
    assert len(canvas._measure_vertices) == 1
    assert canvas.marker_position(marker) == start


def test_add_at_click_with_undo_and_redo(window):
    canvas = window.map_canvas
    click = canvas.viewport().rect().center() + QPoint(67, -39)
    loc = canvas.mapToScene(click)
    lon, lat = Transformer.from_crs(3857, 4326, always_xy=True).transform(loc.x(), -loc.y())

    def submit(dialog):
        dialog.accept()
        return dialog.result()

    with patch.object(PointDialog, "exec", submit):
        click_menu(canvas, click, "map_context.add")
    point, = window._point_service.get_points()
    assert point.latitude == pytest.approx(lat, abs=1e-6)
    assert point.longitude == pytest.approx(lon, abs=1e-6)
    assert canvas.has_user_point(point.id)
    window.undo_action.trigger()
    assert not canvas.has_user_point(point.id)
    window.redo_action.trigger()
    assert canvas.has_user_point(point.id)


def test_marker_menu_targets_only_hit_point(window, qapp):
    canvas = window.map_canvas
    loc = canvas.mapToScene(canvas.viewport().rect().center())
    lon, lat = Transformer.from_crs(3857, 4326, always_xy=True).transform(loc.x(), -loc.y())
    first = MapPoint(name="A", latitude=lat, longitude=lon)
    other = MapPoint(name="B", latitude=lat, longitude=lon + 1)
    window.point_controller._cmd_add_points([first, other])
    window.points_panel.select_point_ids([first.id, other.id])
    qapp.processEvents()
    pos = canvas.mapFromScene(canvas.marker_position(first.id))
    with patch.object(window.point_controller, "copy_coordinates_dd") as copy:
        click_menu(canvas, pos, "action.copy_coordinates")
        copy.assert_called_once_with(first)
    assert len(window.points_panel.selected_point_ids()) == 2
    click_menu(canvas, pos, "map_context.hide")
    assert canvas.marker_at(pos) is None
    window.undo_action.trigger()
    pos = canvas.mapFromScene(canvas.marker_position(first.id))
    with patch.object(QMessageBox, "question", return_value=QMessageBox.StandardButton.Yes):
        click_menu(canvas, pos, "map_context.delete")
    assert not canvas.has_user_point(first.id)
    assert canvas.has_user_point(other.id)


@pytest.mark.parametrize("key, extra", [("distance", 1), ("area", 2)])
def test_measurement_starts_here_and_right_click_finishes(window, key, extra):
    canvas = window.map_canvas
    click = canvas.viewport().rect().center()
    loc = canvas.mapToScene(click)
    click_menu(canvas, click, "map_context." + key)
    assert canvas._measure_vertices == [loc]
    for offset in (QPoint(40, 20), QPoint(0, 60))[:extra]:
        QTest.mouseClick(canvas.viewport(), Qt.MouseButton.LeftButton, pos=click + offset)
    QTest.mouseClick(canvas.viewport(), Qt.MouseButton.RightButton, pos=click)
    assert QApplication.activePopupWidget() is None
    assert canvas.interaction_mode == "navigation"
    assert canvas.has_measurements()


@pytest.mark.parametrize("theme", ["light", "dark"])
def test_toolbar_icons_stay_out_of_menus(window, theme):
    window.set_workspace_theme(theme)
    for menu in (window.file_menu, window.edit_menu, window.map_menu, window.tools_menu):
        assert all(a.icon().isNull() or not a.isIconVisibleInMenu() for a in menu.actions())
    for mode in (QIcon.Mode.Normal, QIcon.Mode.Disabled):
        for action in (window.undo_action, window.redo_action):
            image = action.icon().pixmap(20, 20, mode).toImage()
            assert not image.isNull()
            assert sum(image.pixelColor(x, y).alpha() > 0 for x in range(20) for y in range(20)) > 30
