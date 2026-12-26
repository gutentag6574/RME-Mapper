"""Regression coverage for GeoPoint Mapper 1.3 tools with real Qt events."""
from unittest.mock import patch

import pytest
from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QInputDialog

from rme_mapper.maps.online_tile_manager import OnlineTileManager
from rme_mapper.models.map_point import MapPoint
from rme_mapper.services.project_service import ProjectService
from rme_mapper.ui.main_window import MainWindow


@pytest.fixture
def win(qapp):
    with patch.object(OnlineTileManager, "update_viewport"):
        window = MainWindow()
        window.resize(1240, 780)
        window.show()
        assert window.map_controller.load_online_map()
        qapp.processEvents()
        yield window
        if qapp.activePopupWidget():
            qapp.activePopupWidget().hide()
        window.project_controller.set_modified(False)
        window.close()


def series(win, count=3):
    canvas = win.map_canvas
    win.quick_action.trigger()
    assert canvas.interaction_mode == "quick_point"
    assert not win.quick_bar.isHidden()
    for i in range(count):
        pos = canvas.viewport().rect().center() + QPoint((i - 1) * 55, 0)
        QTest.mouseClick(canvas.viewport(), Qt.LeftButton, pos=pos)
    QTest.keyClick(canvas, Qt.Key.Key_Escape)
    assert not win.quick_action.isChecked()
    assert canvas.interaction_mode == "navigation"
    return win._point_service.get_points()


def test_numbered_placement(win):
    group = win._group_service.create_group("Sector")
    win.group_controller.refresh_groups_ui()
    win.prefix_input.setText("Тест")
    with patch.object(win.groups_panel, "active_group_filter", return_value=group.id):
        points = series(win)
    assert [p.name for p in points] == ["Тест 001", "Тест 002", "Тест 003"]
    assert all(p.group_id == group.id for p in points)
    assert win.undo() and len(win._point_service) == 2
    assert win.redo() and len(win._point_service) == 3
    assert series(win, 1)[-1].object_number == "004"


def test_numbering_skips_used_and_start_can_be_changed(win):
    win.point_controller._cmd_add_point(MapPoint("Other", 56, 48, object_number="008"))
    win.quick_action.trigger()
    win.next_number.setValue(7)
    win.place_quick_point(0, 0)
    win.place_quick_point(10, 10)
    assert [p.object_number for p in win._point_service.get_points()] == ["008", "007", "009"]
    win.quick_done.click()
    assert win.quick_bar.isHidden()


def test_frame_selection_and_single_lock_undo(win, qapp):
    points = series(win)
    qapp.processEvents()
    canvas = win.map_canvas
    win.point_controller.toggle_point_visibility(points[1].id)
    def pos(i):
        return canvas.mapFromScene(canvas.marker_position(points[i].id))
    a, b = pos(0) - QPoint(18, 18), pos(2) + QPoint(18, 18)
    QTest.mousePress(canvas.viewport(), Qt.LeftButton, Qt.ShiftModifier, pos=b)
    QTest.mouseMove(canvas.viewport(), a)
    QTest.mouseRelease(canvas.viewport(), Qt.LeftButton, Qt.ShiftModifier, pos=a)
    assert set(win.points_panel.selected_point_ids()) == {points[0].id, points[2].id}
    win.points_panel.btn_lock.click()
    assert [p.locked for p in points] == [True, False, True]
    assert not win.points_panel.btn_delete.isEnabled()
    original = canvas.marker_position(points[0].id)
    origin = pos(0)
    QTest.mousePress(canvas.viewport(), Qt.LeftButton, pos=origin)
    QTest.mouseMove(canvas.viewport(), origin + QPoint(40, 25))
    QTest.mouseRelease(canvas.viewport(), Qt.LeftButton, pos=origin + QPoint(40, 25))
    assert canvas.marker_position(points[0].id) == original
    win.points_panel.select_point_ids([point.id for point in points])
    win.point_controller.delete_point_workflow()
    assert len(win._point_service) == 3
    assert win.undo() and not any(p.locked for p in points)
    assert win.redo() and points[0].locked


def test_mode_switches(win):
    win.quick_action.trigger()
    win.measure_distance_action.setChecked(True)
    assert win.quick_bar.isHidden() and not win.measure_bar.isHidden()
    win.frame_action.trigger()
    assert win.map_canvas.interaction_mode == "frame"
    assert not win.measure_distance_action.isChecked()
    QTest.keyClick(win.map_canvas, Qt.Key.Key_Escape)
    assert not win.frame_action.isChecked()
    assert win.active_mode_label.isHidden()


def test_find_and_tooltip(win):
    first, second, third = series(win)
    first.name = second.name = "Пост контроля"
    first.description = "<img src=x> берег"
    assert "&lt;img" in win.point_controller.marker_tooltip(first.id)
    assert win.point_matches("БЕРЕГ") == [first]
    win.suggest_points("контр")
    assert win.search_results.rowCount() == 2
    win.choose_suggestion(win.search_results.index(1, 0))
    assert win.points_panel.selected_point_ids() == [second.id]
    win.navigate_edit.setText(third.object_number)
    win.navigate_to_input()
    assert win.points_panel.selected_point_ids() == [third.id]


def test_bookmarks_and_locks_roundtrip(win, tmp_path):
    project = win.project_controller
    point = series(win, 1)[0]
    win.point_controller.toggle_lock([point.id])
    with patch.object(QInputDialog, "getText", return_value=("Вышка", True)):
        win.save_view()
    views = win.map_controller.active_profile.bookmarks
    assert len(views) == 1
    assert win.undo() and not views
    assert win.redo() and len(views) == 1
    path = tmp_path / "карта.gpmap"
    assert project.save_project_as_workflow(path)
    assert project.open_project_workflow(path)
    assert win.map_controller.active_profile.bookmarks == views
    assert win._point_service.get_point(point.id).locked
    win.populate_bookmarks()
    with patch.object(win.map_canvas, "zoom_to_extent") as zoom:
        win.bookmark_menu.actions()[2].trigger()
        zoom.assert_called_once()
    win.remove_view(0)
    assert not win.map_controller.active_profile.bookmarks
    assert win.undo() and win.map_controller.active_profile.bookmarks


def test_history_rotation_and_restore(win, tmp_path):
    pc = win.project_controller
    path = tmp_path / "Резерв.gpmap"
    series(win, 1)
    assert pc.save_project_as_workflow(path)
    for i in range(12):
        win.point_controller._cmd_add_point(MapPoint(str(i), 55, 48))
        assert pc.save_project_workflow()
    files = pc.backups(path)
    assert len(files) == 10
    assert len(ProjectService.load_project(files[0]).points) == 12
    assert len(ProjectService.load_project(files[-1]).points) == 3
    assert not pc.backups(tmp_path / "другой.gpmap")
    original = path.read_bytes()
    win.populate_history()
    assert len(win.history_menu.actions()) == 10
    assert pc.restore_backup(files[-1])
    assert len(win._point_service) == 3 and pc.is_modified
    assert path.read_bytes() == original
    series(win, 1)
    assert win.undo() and pc.is_modified


def test_automatic_snapshot_keeps_original(win, tmp_path):
    pc = win.project_controller
    path = tmp_path / "map.gpmap"
    assert pc.save_project_as_workflow(path)
    series(win, 2)
    assert pc._version_timer.isActive()
    pc._save_version()
    assert len(ProjectService.load_project(pc.backups(path)[0]).points) == 2
    assert not ProjectService.load_project(path).points
    assert pc.is_modified
    win._settings_service._set_bool("recovery/enabled", False)
    pc._save_version()
    assert len(pc.backups(path)) == 1
