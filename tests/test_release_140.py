"""Release 1.4: Qt actions, undo, geographic edge cases and portable files."""
import zipfile
from pathlib import Path
from unittest.mock import patch

import pytest
from PIL import Image
from PySide6.QtCore import Qt, QPoint, QTimer
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QSpinBox
from rme_mapper.models.map_point import MapPoint
from rme_mapper.models.map_profile import MapProfile
from rme_mapper.models.online_provider import ProviderRegistry, OSM_STANDARD
from rme_mapper.services.project_bundle_service import create_project_bundle
from rme_mapper.services.project_service import ProjectService
from rme_mapper.services.point_operations import duplicate_pairs, distance_azimuth, renumber
from rme_mapper.services.offline_maps import AreaStore, permitted_source, area_ranges, tiles
from rme_mapper.ui.main_window import MainWindow
from rme_mapper.ui.project_check import find_replacements, project_issues, relink
from rme_mapper.ui.workspace_actions import apply_toolbar, restore
from rme_mapper.ui.point_dialog import PointDialog


@pytest.fixture
def win(qapp, tmp_path):
    base = tmp_path / "основа.png"
    Image.new("RGB",(300,200),"#008080").save(base)
    profile = MapProfile(id="local", name="Local", source_type="georeferenced_image",
        source_path=str(base), crs="EPSG:3857", affine_transform=[2,0,-300,0,-2,200])
    w = MainWindow(map_profile=profile)
    w.resize(1350,810)
    w.show()
    qapp.processEvents()
    yield w
    w.project_controller.set_modified(False)
    w.close()


def add_pair(win,app):
    pts = [MapPoint("West",0,-0.0005),MapPoint("East",0,0.0005)]
    win.point_controller._cmd_add_points(pts)
    win.points_panel.select_point_ids([point.id for point in pts])
    app.processEvents()
    return pts


def test_geo_operations():
    a,b,c = MapPoint("A",0,179.999995),MapPoint("B",0,-179.999995),MapPoint("C",0,0)
    c.object_number = "008"
    assert len(list(duplicate_pairs([a,b,c],2))) == 1
    assert len(list(duplicate_pairs([a,b,c],1))) == 0
    assert distance_azimuth(a,a)==(0,None)
    assert distance_azimuth(a,b)[1]==pytest.approx(90)
    assert distance_azimuth(b,a)[1]==pytest.approx(270)
    assert [p.name for p in renumber([a,b,c],[a,b],7,3,"Пост")] == ["Пост 007","Пост 009"]
    b.locked=True
    with pytest.raises(ValueError):
        renumber([a,b],[a,b],1,3)


def test_swipe_pixels_and_overview(win,tmp_path,qapp):
    image = tmp_path / "test.png"
    Image.new("RGB",(300,200),"red").save(image)
    panel = win.raster_overlays_panel
    panel.add_record(dict(path=str(image),crs="EPSG:3857",affine=[2,0,-300,0,-2,200],opacity=.3))
    canvas = win.map_canvas
    panel.compare.click()
    qapp.processEvents()
    def colors():
        img = canvas.viewport().grab().toImage()
        center = img.rect().center()
        return [img.pixelColor(center+QPoint(dx,0)).red() for dx in (-55,55)]
    left,right = colors()
    assert left < 50 and right > 245
    panel.swap.click()
    assert colors() == [right,left]
    QTest.keyClick(canvas,Qt.Key_Escape)
    assert not panel.compare.isChecked() and panel.items[0].opacity()==.3
    win.overview_action.trigger()
    win.overview.refresh()
    assert not win.overview.grab().isNull()
    win.overview_action.setChecked(False)


def test_group_gesture_and_history(win,qapp):
    a,b = add_pair(win,qapp)
    canvas = win.map_canvas
    pos = canvas.mapFromScene(canvas.marker_position(a.id))
    assert win.shift_action.isEnabled() and win.pair_action.isEnabled()
    def drag(cancel):
        win.shift_action.trigger()
        QTest.mousePress(canvas.viewport(), Qt.LeftButton,pos=pos)
        QTest.mouseMove(canvas.viewport(),pos+QPoint(40,25))
        if cancel:
            QTest.keyClick(canvas, Qt.Key_Escape)
        QTest.mouseRelease(canvas.viewport(),Qt.LeftButton,pos=pos+QPoint(40,25))
    drag(True)
    assert canvas.mapFromScene(canvas.marker_position(a.id))==pos
    drag(False)
    moved = win._point_service.get_points()
    assert all(p.latitude != 0 for p in moved)
    assert distance_azimuth(*moved)[0] == pytest.approx(distance_azimuth(a,b)[0])
    manager = win.point_controller.undo_manager
    assert manager.history()[1]==1
    assert manager.seek(0)
    assert win._point_service.get_points()==[a,b]
    assert manager.seek(1) and win._point_service.get_points()==moved


def test_number_action_and_toolbar(win,qapp):
    a,b = add_pair(win,qapp)
    def accept():
        d = qapp.activeModalWidget()
        d.findChildren(QSpinBox)[0].setValue(12)
        d.accept()
    QTimer.singleShot(100,accept)
    win.number_action.trigger()
    assert [p.object_number for p in win._point_service.get_points()]==["012","013"]
    assert win.undo()
    assert len(win.toolbar_keys)>=8
    win._settings_service._set_string_list("ui/tool_hidden",["open_tools_action"])
    apply_toolbar(win)
    qapp.processEvents()
    assert win.main_toolbar.widgetForAction(win.open_tools_action) is None
    restore(win)
    qapp.processEvents()
    assert win.main_toolbar.widgetForAction(win.add_pt_action).menu()==win.point_tools
    win.focus_map_action.trigger()
    assert win.isFullScreen()
    win.focus_map_action.trigger()
    assert not win.isFullScreen()


def test_attachment_roundtrip_bundle_and_repair(win,tmp_path,qapp):
    a,b = add_pair(win,qapp)
    project = tmp_path / "поле.gpmap"
    pc = win.project_controller
    assert pc.save_project_as_workflow(project)
    for i,point in enumerate((a,b)):
        folder = tmp_path / str(i)
        folder.mkdir()
        source = folder / "одинаковое.txt"
        source.write_text(str(i))
        d = PointDialog(parent=win,point=point)
        with patch("PySide6.QtWidgets.QFileDialog.getOpenFileNames",return_value=([str(source)],"")):
            d.attachment_panel.add(True)
        d.attachment_panel.commit()
        point.attachments = tuple(d.attachment_paths)
        assert point.attachments[0]!=str(source)
        d.reject()
    assert pc.save_project_workflow()
    assert pc.open_project_workflow(project)
    assert all(Path(pt.attachments[0]).is_file() for pt in win._point_service.get_points())
    data = ProjectService.load_project(project)
    bundle = create_project_bundle(data,tmp_path/"copy.zip",base_dir=tmp_path)
    with zipfile.ZipFile(bundle) as z:
        z.extractall(tmp_path/"check")
    out = ProjectService.load_project(tmp_path/"check"/"project.gpmap")
    assert [(tmp_path/"check"/pt.attachments[0]).read_text() for pt in out.points]==["0","1"]
    old = win._point_service.get_points()[0].attachments[0]
    new = tmp_path / "moved" / Path(old).name
    new.parent.mkdir()
    Path(old).rename(new)
    assert any(issue[1]==old for issue in project_issues(win))
    assert not find_replacements(tmp_path,[old])
    relink(win,find_replacements(new.parent,[old]))
    assert not list(project_issues(win))


def test_offline_store_and_source_isolation(tmp_path):
    assert not permitted_source(OSM_STANDARD)
    src = ProviderRegistry.create_custom_provider(name="Office",url_template="https://example.test/{z}/{x}/{y}.png")
    assert permitted_source(src)
    db = AreaStore(src,tmp_path)
    bounds=(-1200,-1300,1200,1300)
    keys = list(tiles(area_ranges(bounds,2,3)))
    assert len(keys)==8
    i=db.add("Field",bounds,2,3)
    db.put(i,keys[0],b"part")
    db.close()
    db=AreaStore(src,tmp_path)
    assert db.saved(i)=={keys[0]} and db.read(*keys[0])==b"part"
    db.remove(i)
    assert not db.read(*keys[0])
    db.close()


def test_offline_download_pause_resume_and_viewport(win, tmp_path, qapp, monkeypatch):
    from rme_mapper.ui.offline_dialog import OfflineDialog
    from rme_mapper.services.tile_loader import TileLoader
    from rme_mapper.ui.workspace_actions import local
    from PySide6.QtWidgets import QGraphicsPixmapItem
    from PySide6.QtCore import QRectF
    from rme_mapper.services.tile_math import TileMath
    from io import BytesIO
    monkeypatch.setenv("RME_MAPPER_SETTINGS_DIR", str(tmp_path))
    provider = ProviderRegistry.create_custom_provider(name="Field",
        url_template="https://test.example/{z}/{x}/{y}.png")
    requests = []
    def fetch(loader, pid,z,x,y,url,**kwargs):
        requests.append((loader,pid,z,x,y))
    monkeypatch.setattr(TileLoader,"request_tile",fetch)
    assert win.map_controller.load_online_map(provider=provider)
    canvas = win.map_canvas
    canvas.zoom_to_extent(QRectF(-10000,-10000,20000,20000))
    manager = canvas._online_tile_manager
    d = OfflineDialog(win)
    d.low.setValue(3)
    d.high.setValue(3)
    assert not d.start.isEnabled()
    d.permission.setChecked(True)
    d.start.click()
    stream=BytesIO()
    Image.new("RGB",(256,256),"#215478").save(stream,format="PNG")
    def respond():
        loader,pid,z,x,y = requests[-1]
        loader.tile_loaded.emit(pid,z,x,y,stream.getvalue())
        return (z,x,y)
    first=respond()
    d.pause()
    assert len(manager.areas.saved(d.records[0][0]))==1
    d.resume()
    assert requests[-1][2:]!=first
    respond()
    QTest.qWait(120)
    assert d.progress.value()==2
    d.reject()
    requests.clear()
    local(win,True)
    manager.update_viewport(TileMath.tile_to_scene_rect(first[1],first[2],first[0]),156543.03392804097/8)
    assert isinstance(manager._visible_tile_items[first],QGraphicsPixmapItem)
    assert not requests
    manager.set_provider(None)
