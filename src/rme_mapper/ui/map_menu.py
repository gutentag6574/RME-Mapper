"""Actions for one map location. Opening the menu leaves table selection intact."""
from __future__ import annotations

from typing import TYPE_CHECKING

from PySide6.QtCore import QPoint
from PySide6.QtWidgets import QMenu

from rme_mapper.i18n import tr

if TYPE_CHECKING:
    from rme_mapper.ui.main_window import MainWindow


def show_map_menu(window: MainWindow, pos: QPoint) -> None:
    canvas = window.map_canvas
    if not canvas.isEnabled() or not window.fit_map_action.isEnabled():
        return

    controller = window.point_controller
    marker_id = canvas.marker_at(pos)
    point = window._point_service.get_point(marker_id) if marker_id else None
    # Freeze the location before opening a dialog or revealing the properties
    # panel. Both can change the viewport and move the cursor relative to it.
    scene_pos = canvas.mapToScene(pos)
    if point is not None:
        scene_pos = canvas.marker_position(point.id)
    x, y = scene_pos.x(), -scene_pos.y()
    menu = QMenu(canvas)
    menu.setObjectName("mapContextMenu")
    menu.aboutToHide.connect(menu.deleteLater)

    def command(key, callback):
        action = menu.addAction(tr(key))
        action.setObjectName(key)
        action.triggered.connect(callback)
        return action

    def copy_coordinates():
        if point is not None:
            controller.copy_coordinates_dd(point)
        else:
            location = controller.coordinates_at(x, y)
            if location is not None:
                controller.copy_location(*location)

    def marker_action(callback):
        # Never route a marker command to an unrelated multi-selection.
        if window._point_service.get_point(point.id) is None:
            return
        window.points_panel.select_point_ids([point.id])
        if window.points_panel.selected_point_ids() == [point.id]:
            callback()

    def move_marker():
        window.add_pt_map_action.setChecked(False)
        window.move_pt_action.trigger()

    def measure(action):
        if action.isEnabled():
            action.setChecked(True)
            canvas.begin_measurement_at(x, y)

    if point is None:
        add = command("map_context.add", lambda: canvas.map_point_clicked.emit(x, y))
        add.setEnabled(window.add_pt_map_action.isEnabled())
    else:
        command("tools.unlock" if point.locked else "tools.lock", lambda: controller.toggle_lock([point.id]))
        command("map_context.edit", lambda: controller.edit_marker(point.id)).setEnabled(not point.locked)
        command("action.move_point", lambda: marker_action(move_marker)).setEnabled(not point.locked)
    if point and len(window.points_panel.selected_point_ids()) > 1 and point.id in window.points_panel.selected_point_ids():
        menu.addAction(window.shift_action)
        if window.pair_action.isEnabled():
            menu.addAction(window.pair_action)
    command("action.copy_coordinates", copy_coordinates)
    command("map_context.center", lambda: canvas.center_on_map_coordinates(x, y))
    menu.addSeparator()
    command("map_context.distance", lambda: measure(window.measure_distance_action))
    command("map_context.area", lambda: measure(window.measure_area_action))
    menu.addSeparator()
    if point is None:
        menu.addAction(window.fit_map_action)
    else:
        command("map_context.hide", lambda: controller.toggle_point_visibility(point.id))
        menu.addSeparator()
        command("map_context.delete", lambda: marker_action(lambda: controller.delete_point_workflow(confirm=False))).setEnabled(not point.locked)
    menu.popup(canvas.viewport().mapToGlobal(pos))
