"""End-to-end tests for drawing, measurement closure, markers and interchange."""
import zipfile
import pytest
from PIL import Image
from PySide6.QtCore import Qt,QPoint,QTimer
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QDialog
from rme_mapper.models.map_point import MapPoint
from rme_mapper.models.map_profile import MapProfile
from rme_mapper.services.project_service import ProjectService
from rme_mapper.services.drawing_io import export_vectors,read_vectors
from rme_mapper.services.drawing import make,validate,metrics,spaced,vertices,GEOD,affine,boundary
from rme_mapper.ui.main_window import MainWindow
from rme_mapper.ui.drawing_forms import ShapeForm
from rme_mapper.ui.point_symbols import load_icon,pixmap,built_in
from rme_mapper.ui.about_dialog import AboutDialog


@pytest.fixture
def win(qapp,tmp_path):
    base=tmp_path/"основа.png"
    Image.new("RGB",(800,480),"#148879").save(base)
    window=MainWindow(map_profile=MapProfile(id="local",name="План",source_type="georeferenced_image",
        source_path=str(base),crs="EPSG:3857",affine_transform=[2,0,-800,0,-2,480]))
    window.resize(1360,820)
    window.show()
    qapp.processEvents()
    yield window
    window.project_controller.set_modified(False)
    window.close()


def click(win,x,y):
    QTest.mouseClick(win.map_canvas.viewport(),Qt.LeftButton,pos=QPoint(x,y))


@pytest.mark.parametrize("area",[False,True])
def test_close_once(win,tmp_path,area):
    canvas=win.map_canvas
    (win.measure_area_action if area else win.measure_distance_action).trigger()
    for pos in [(205,142),(510,144),(530,312),(208,145)]:
        click(win,*pos)
    r=win._last_measurement
    assert r["closed"] and len(r["coordinates"])==3
    assert canvas.interaction_mode=="navigation"
    pts=r["coordinates"]
    d=sum(GEOD.inv(*a,*b)[2] for a,b in zip(pts,pts[1:]+pts[:1]))
    assert metrics(r)[0]==pytest.approx(d)
    if not area:
        from rme_mapper.services.geodesic_service import GeodesicService
        assert GeodesicService.format_distance(d) in r["name"]
    win.save_measurement_button.click()
    assert not canvas.has_measurements()
    assert not win.save_measurement_button.isEnabled()
    target=tmp_path/"saved.gpmap"
    assert win.save_project_as(target)
    obj=ProjectService.load_project(target).map.annotations[0]
    assert obj["closed"] and obj["coordinates"]==pts
    assert win.drawing.shapes[obj["id"]][1].path().elementCount()==4


@pytest.mark.parametrize("tool",["line","route","arrow","polygon","rectangle","circle","text","free"])
def test_shapes(win,tool,qapp):
    ed=win.drawing
    c=win.map_canvas
    ed.actions[tool].trigger()
    if tool=="free":
        QTest.mousePress(c.viewport(),Qt.LeftButton,pos=QPoint(240,150))
        for i in range(10):
            QTest.mouseMove(c.viewport(),QPoint(250+i*10,160+i))
        QTest.mouseRelease(c.viewport(),Qt.LeftButton,pos=QPoint(345,170))
    elif tool=="text":
        def accept():
            d=qapp.activeModalWidget()
            d.setTextValue("Пост")
            d.accept()
        QTimer.singleShot(60,accept)
        click(win,240,150)
    else:
        click(win,240,150)
        click(win,405,305)
        if tool in ("route","polygon"):
            click(win,300,364)
            click(win,242,152)
    assert len(ed.records())==1 and ed.current()["tool"]==tool
    assert not ed.tool
    assert ed.current()["id"] in ed.shapes
    ed.duplicate()
    assert len(ed.records())==2
    assert win.undo() and len(ed.records())==1
    assert win.undo() and not ed.records()


def test_vertex_drag_lock_cancel_and_save(win,qapp,tmp_path):
    ed=win.drawing
    c=win.map_canvas
    ed.activate("polygon")
    for p in [(150,100),(450,110),(450,350),(160,330)]:
        click(win,*p)
    QTest.keyClick(c,Qt.Key_Return)
    r=ed.current()
    original=vertices(r)
    def drag(cancel):
        QTest.mousePress(c.viewport(),Qt.LeftButton,pos=QPoint(150,100))
        QTest.mouseMove(c.viewport(),QPoint(210,160))
        if cancel:
            QTest.keyClick(c,Qt.Key_Escape)
        QTest.mouseRelease(c.viewport(),Qt.LeftButton,pos=QPoint(210,160))
    drag(True)
    assert ed.records()[0]["coordinates"]==original
    drag(False)
    moved=ed.records()[0]["coordinates"]
    assert moved[0]!=original[0] and moved[1:]==original[1:]
    assert win.undo()
    assert ed.records()[0]["coordinates"]==original
    ed.alter([r["id"]],locked=True)
    ed.remove()
    assert ed.records()[0]["locked"]
    ed.alter([r["id"]],locked=False)
    form=ShapeForm(ed,ed.current())
    form.name.setText("Участок")
    form.folder.setCurrentText("Район/Планы")
    form.accept()
    ed.alter([r["id"]],**form.changes)
    path=tmp_path/"project.gpmap"
    assert win.save_project_as(path)
    assert win.open_project(path)
    assert ed.records()[0]["name"]=="Участок"
    assert ed.records()[0]["id"]==r["id"]
    assert ed.tree.topLevelItem(0).text(0)=="Район"


def test_icons(win,tmp_path):
    svg=tmp_path/"icon.svg"
    svg.write_text('<svg xmlns="http://www.w3.org/2000/svg" width="32" height="32"><circle cx="16" cy="16" r="13" fill="red"/></svg>')
    png=tmp_path/"icon.png"
    Image.new("RGB",(40,30),"red").save(png)
    symbols=[load_icon(str(svg)),load_icon(str(png)),built_in(0),built_in(4)]
    for symbol in symbols:
        assert not pixmap(symbol).isNull()
    win.point_controller._cmd_add_points([MapPoint(str(i),0,i*.0001,symbol=sym) for i,sym in enumerate(symbols)])
    file=tmp_path/"symbols.gpmap"
    assert win.save_project_as(file)
    restored=ProjectService.load_project(file)
    assert [p.symbol for p in restored.points]==symbols
    assert win.open_project(file)
    assert all(item.data(3) for item in win.map_canvas._marker_items.values())


coords=[[37,55],[37.01,55.01],[37.02,55.0]]


@pytest.mark.parametrize("ext",["geojson","shp","kml","kmz","gpx","csv","xlsx"])
def test_exchange(tmp_path,ext):
    poly=make("polygon",coords,"Площадь")
    file=tmp_path/("обмен."+ext)
    export_vectors(file,[],[poly])
    assert file.stat().st_size>30
    if ext in ("csv","xlsx"):
        return
    pts,records=read_vectors(file)
    assert not pts and len(records)==1
    assert records[0]["name"]==poly["name"]
    assert metrics(records[0])[0]==pytest.approx(metrics(poly)[0],rel=1e-6)
    if ext!="gpx":
        assert metrics(records[0])[1]==pytest.approx(metrics(poly)[1],rel=1e-6)


def test_analysis_and_style(win):
    points=[MapPoint(str(i),y,x) for i,(x,y) in enumerate(coords)]
    win.point_controller._cmd_add_points(points)
    win.points_panel.select_point_ids([p.id for p in points])
    ed=win.drawing
    ed.connect_points(True)
    assert metrics(ed.current())[1]>0
    ed.select_area(vertices(ed.current()))
    assert set(win.points_panel.selected_point_ids())=={p.id for p in points}
    r=make("route",coords,"A")
    locations=spaced(r,100)
    assert GEOD.inv(*locations[0],*locations[1])[2]==pytest.approx(100.)
    assert metrics(make("route",affine(coords,50,2),"B"))[0]==pytest.approx(2*metrics(r)[0],rel=.0001)
    with pytest.raises(ValueError):
        validate(make("polygon",[[0,0],[1,1],[1,0],[0,1]],"Bad"))
    ed.actions["rail"].setChecked(True)
    ed.actions["clean"].trigger()
    assert not ed.bar.isVisible()
    ed.actions["clean"].trigger()
    assert ed.bar.isVisible()


def test_about(win,qapp):
    d=AboutDialog(win)
    d.show()
    qapp.processEvents()
    assert not d.grab().isNull() and d.close_btn.isVisible()
    d.close()



def test_workspace_navigation(win):
    assert [a.menu() for a in win.menuBar().actions() if a.menu()] == [
        win.file_menu, win.edit_menu, win.map_menu, win.tools_menu, win.view_menu
    ]
    assert win.main_toolbar.orientation() == Qt.Vertical
    assert win.title_bar.settings.defaultAction() == win.preferences_action
    assert not win.title_bar.settings.icon().isNull()
    assert win.navigation_tabs.elideMode() == Qt.ElideNone
    assert win.import_menu.menuAction() in win.file_menu.actions()
    assert win.export_menu.menuAction() in win.file_menu.actions()
    assert win.measure_tools.menuAction() in win.map_menu.actions()
    assert win.drawing.menu.menuAction() in win.tools_menu.actions()
    assert win.coords_menu.menuAction() in win.tools_menu.actions()
    assert win.settings_menu.menuAction() in win.view_menu.actions()
    assert win.about_action in win.settings_menu.actions()


def test_application_mark_matches_windows_and_title_bar(win):
    from pathlib import Path
    from PySide6.QtGui import QIcon
    resources = Path(__file__).resolve().parents[1] / "src" / "rme_mapper" / "resources"
    with Image.open(resources / "icon.ico") as ico, Image.open(resources / "icon.png") as png:
        assert {(n, n) for n in (16, 20, 24, 32, 40, 48, 64, 96, 128, 256)} <= ico.ico.sizes()
        assert ico.ico.getimage((256, 256)).convert("RGBA").tobytes() == png.convert("RGBA").tobytes()
    logo = win.title_bar.icon_label.pixmap()
    assert not logo.isNull()
    assert logo.toImage() == QIcon(str(resources / "icon.png")).pixmap(25, 25).toImage()
