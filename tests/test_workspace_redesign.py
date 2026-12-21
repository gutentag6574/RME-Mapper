"""Regression coverage for the start screen and responsive map controls."""
from __future__ import annotations

from unittest.mock import patch

import pytest

from rme_mapper.maps.online_tile_manager import OnlineTileManager
from rme_mapper.models.map_point import MapPoint
from rme_mapper.ui.main_window import MainWindow


@pytest.fixture
def workspace(qapp):
    with patch.object(OnlineTileManager, "update_viewport"):
        window = MainWindow()
        window.resize(1080, 670)
        window.show()
        qapp.processEvents()
        yield window
        window.project_controller.set_modified(False)
        window.close()


def test_welcome_and_zoom_controls(workspace, qapp):
    canvas = workspace.map_canvas
    workspace.set_toolbar_visible(True)
    assert canvas.empty_overlay.isVisible()
    assert canvas.empty_overlay.geometry() == workspace.workspace_splitter.geometry()
    assert not workspace.main_toolbar.isVisible()
    workspace.map_controller.load_online_map()
    qapp.processEvents()
    assert not canvas.empty_overlay.isVisible()
    assert workspace.main_toolbar.isVisible()
    assert workspace.main_toolbar.widgetForAction(workspace.add_overlay_action).isEnabled()
    assert canvas.btn_fit.isVisible()
    zoom = canvas.transform().m11()
    anchor = canvas.transformationAnchor()
    canvas.btn_zoom_in.click()
    assert canvas.transform().m11() > zoom
    canvas.btn_zoom_out.click()
    assert canvas.transform().m11() == pytest.approx(zoom)
    assert canvas.transformationAnchor() == anchor
    workspace.close_map(prompt=False)
    assert canvas.empty_overlay.isVisible()
    workspace.save_ui_state()
    assert workspace._settings_service.get_toolbar_visible()


def test_table_without_basemap_and_compact_properties(workspace, qapp):
    point = MapPoint(name="<b>Точка</b>", latitude=56.63, longitude=47.89)
    panel = workspace.points_panel
    workspace.set_points_bottom(True)
    workspace.point_controller._cmd_add_points([point])
    qapp.processEvents()
    assert panel.points_table.isVisible()
    panel.select_point_ids([point.id])
    qapp.processEvents()
    assert workspace.minimumSizeHint().height() <= 670
    assert workspace.properties_panel.prop_name_val.text() == point.name
    assert workspace.properties_panel.prop_category_lbl.isHidden()
    panel.expand_button.click()
    assert not panel.points_table.isVisible()
    panel.expand_button.click()
    assert panel.points_table.isVisible()
    assert panel.selected_point_ids() == [point.id]
