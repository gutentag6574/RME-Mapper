"""Online overlays, with deterministic cached tiles instead of network requests."""
from unittest.mock import patch

import numpy as np
from PIL import Image
import pyproj
import pytest
import rasterio
from PySide6.QtCore import QMimeData, QPointF, Qt, QUrl
from PySide6.QtGui import QColor, QDropEvent, QPixmap
from PySide6.QtWidgets import QDialog, QFileDialog, QMessageBox

from rme_mapper.exporters.map_renderer import MapRenderer
from rme_mapper.exporters.models import ImageExportOptions
from rme_mapper.maps.online_tile_manager import OnlineTileManager
from rme_mapper.models.online_provider import ProviderRegistry
from rme_mapper.services.georeference_service import GeoreferenceService
from rme_mapper.services.project_service import ProjectService
from rme_mapper.ui.georeference_dialog import GeoreferenceDialog
from rme_mapper.ui.main_window import MainWindow


@pytest.fixture
def online(qapp, monkeypatch):
    tile = QPixmap(256, 256)
    tile.fill(QColor("blue"))
    monkeypatch.setattr(OnlineTileManager, "_get_mem_cache", lambda *args: tile)
    window = MainWindow()
    window.resize(1152, 720)
    window.show()
    qapp.processEvents()
    assert not window.add_overlay_action.isEnabled()
    window.map_controller.load_online_map(provider=ProviderRegistry.get_provider("osm_standard"))
    qapp.processEvents()
    yield window
    window.project_controller.set_modified(False)
    window.close()


@pytest.fixture
def plan(tmp_path):
    path = tmp_path / "план.png"
    Image.new("RGB", (240, 160), "red").save(path)
    GeoreferenceService.export_world_file(path, (2, 0, 500000, 0, -2, 6000000), "EPSG:32639")
    return path


def test_add_reproject_blend_and_export(online, plan, qapp):
    panel = online.raster_overlays_panel
    canvas = online.map_canvas
    assert online.navigation_tabs.currentWidget() is panel
    with patch.object(QFileDialog, "getOpenFileName", return_value=(str(plan.with_suffix(".pgw")), "")), \
            patch.object(GeoreferenceDialog, "exec") as dialog:
        online.add_overlay_action.trigger()
        dialog.assert_not_called()
    assert canvas.is_online_map_active()
    assert panel.records[0]["crs"] == "EPSG:32639"
    assert panel.items[0].opacity() == .8
    assert online.project_controller.is_modified
    x, y = pyproj.Transformer.from_crs(32639, 3857, always_xy=True).transform(500240, 5999840)
    assert panel.items[0].sceneBoundingRect().contains(x, -y)
    panel.opacity.setValue(50)
    qapp.processEvents()
    canvas._update_online_tiles_viewport()
    viewport = canvas.viewport()
    center = viewport.rect().center()
    assert (canvas.mapFromScene(x, -y) - center).manhattanLength() < 8
    assert canvas.rect().contains(canvas.attribution_overlay.geometry())
    assert canvas.rect().contains(online.measure_bar.geometry())
    pixel = viewport.grab().toImage().pixelColor(center)
    assert pixel.red() == pytest.approx(128, abs=2)
    assert pixel.blue() == pytest.approx(128, abs=2)
    options = ImageExportOptions(file_path=plan.with_name("export.png"), width_px=512, height_px=512, include_title=False,
        include_scale_bar=False, include_legend=False, include_north_arrow=False, margin_px=0)
    output = MapRenderer.render_map(options, "EPSG:3857", (x-500, y-500, x+500, y+500),
        online_tile_manager=canvas.online_tile_manager(), raster_overlays=panel.records)
    pixel = output.pixelColor(256, 256)
    assert pixel.red() == pytest.approx(128, abs=2)
    assert pixel.blue() == pytest.approx(128, abs=2)
    panel.list.item(0).setCheckState(Qt.CheckState.Unchecked)
    assert viewport.grab().toImage().pixelColor(center) == QColor("blue")


def test_drop_geotiff_switch_provider_and_restore(online, tmp_path, qapp):
    path = tmp_path / "участок.tif"
    with rasterio.open(path, "w", driver="GTiff", width=120, height=80, count=1,
                       dtype="uint8", crs="EPSG:3857", nodata=0,
                       transform=rasterio.transform.from_origin(8100000, 5000000, 3, 3)) as ds:
        band = np.full((80, 120), 155, dtype=np.uint8)
        band[0] = 0
        ds.write(band, 1)
    mime = QMimeData()
    mime.setUrls([QUrl.fromLocalFile(str(path))])
    event = QDropEvent(QPointF(30, 30), Qt.DropAction.CopyAction, mime,
                       Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier)
    online.dropEvent(event)
    assert event.isAccepted()
    canvas = online.map_canvas
    panel = online.raster_overlays_panel
    assert panel.items[0].pixmap().toImage().pixelColor(1, 0).alpha() == 0
    panel.opacity.setValue(37)
    before = canvas.mapToScene(canvas.viewport().rect().center())
    online.map_controller.load_online_map(provider=ProviderRegistry.get_provider("mapbox_hybrid"), api_key="test")
    assert canvas.mapToScene(canvas.viewport().rect().center()) == before
    assert online.map_controller.active_profile.raster_overlays == panel.records
    project = tmp_path / "online.gpmap"
    assert online.project_controller.save_project_as_workflow(project)
    assert ProjectService.load_project(project).map.raster_overlays[0]["path"] == path.name
    online.map_controller.unload_map()
    assert not panel.records
    assert online.project_controller.open_project_workflow(project)
    qapp.processEvents()
    assert canvas.is_online_map_active()
    assert panel.items[0].opacity() == .37
    assert not online.project_controller.is_modified
    assert panel.items[0].sceneBoundingRect().contains(canvas.mapToScene(canvas.viewport().rect().center()))
    canvas.centerOn(0, 0)
    panel.zoom_button.click()
    assert panel.items[0].sceneBoundingRect().contains(canvas.mapToScene(canvas.viewport().rect().center()))


def test_missing_crs_cancel_or_supply(online, plan):
    plan.with_suffix(".prj").unlink()
    panel = online.raster_overlays_panel
    with patch.object(GeoreferenceDialog, "exec", return_value=QDialog.DialogCode.Rejected):
        panel.add_file(plan)
    assert not panel.records
    assert not online.project_controller.is_modified

    def choose(dialog):
        assert not dialog.btn_apply.isEnabled()
        dialog.crs_edit.setText("EPSG:32639")
        dialog._next_step()
        assert dialog.georef_steps.currentIndex() == 2
        return QDialog.DialogCode.Accepted

    with patch.object(GeoreferenceDialog, "exec", choose):
        panel.add_file(plan)
    assert len(panel.records) == 1
    assert panel.records[0]["crs"] == "EPSG:32639"
    plan.with_suffix(".pgw").write_text("bad")
    with patch.object(QMessageBox, "critical") as error:
        panel.add_file(plan)
        error.assert_called_once()
    assert len(panel.records) == 1
    assert online.map_canvas.is_online_map_active()


def test_drop_companions_once_or_review_manually(online, plan):
    mime = QMimeData()
    mime.setUrls([QUrl.fromLocalFile(str(plan.with_suffix(ext))) for ext in (".prj", ".png", ".pgw")])
    event = QDropEvent(QPointF(30, 30), Qt.DropAction.CopyAction, mime,
                       Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier)
    with patch.object(QMessageBox, "warning") as warning:
        online.dropEvent(event)
        warning.assert_not_called()
    assert len(online.raster_overlays_panel.records) == 1
    with patch.object(GeoreferenceDialog, "exec", return_value=QDialog.DialogCode.Accepted) as review:
        online.open_georeference_image_dialog(plan)
        review.assert_called_once()
    assert len(online.raster_overlays_panel.records) == 2
    assert online.map_canvas.is_online_map_active()


def test_fine_resolution_geotiff(online, tmp_path):
    path = tmp_path / "fine.tif"
    with rasterio.open(path, "w", driver="GTiff", width=300, height=180, count=1,
                       dtype="uint8", crs="EPSG:4326",
                       transform=rasterio.transform.from_origin(51, 54, 0.0000005, 0.0000005)) as ds:
        ds.write(np.full((180, 300), 200, dtype=np.uint8), 1)
    with patch.object(GeoreferenceDialog, "exec") as dialog:
        online.raster_overlays_panel.add_file(path)
        dialog.assert_not_called()
    assert online.raster_overlays_panel.records[0]["crs"] == "EPSG:4326"
