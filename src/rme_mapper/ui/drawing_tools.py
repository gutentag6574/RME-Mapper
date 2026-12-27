"""Drawing commands and integration with point workflows."""
from __future__ import annotations

from copy import deepcopy
from dataclasses import replace
import json
from pathlib import Path
from uuid import uuid4

from PySide6.QtCore import Qt,QPointF,QRectF,QTimer
from PySide6.QtGui import QKeySequence,QPainter,QImage,QAction,QColor
from PySide6.QtWidgets import (QMenu,QInputDialog,QMessageBox,QDialog,QDialogButtonBox,
    QLabel,QWidget,QPushButton,QFormLayout,QPlainTextEdit,QVBoxLayout,QHBoxLayout,QApplication,
    QComboBox,QLineEdit,QListWidget,QListWidgetItem,QKeySequenceEdit,QCheckBox,QFileDialog,QProgressDialog)
from shapely.geometry import Polygon,Point
from shapely.prepared import prep

from rme_mapper.services.drawing import (GEOD,STYLE,make,ring,vertices,validate,metrics,spaced,
    boundary,destination,circle,affine)
from rme_mapper.models.map_point import MapPoint
from rme_mapper.services.project_service import MAX_PROJECT_POINTS
from rme_mapper.ui import point_tools
from .drawing_forms import (t,Color,buttons,spin,details,summary,ShapeForm,distance,unit_options)


class DrawingTools:
    def setup_commands(self):
        from .drawing_editor import TOOLS,icon
        w=self.w
        self.clean=False
        self.menu=QMenu(w)
        w.menuBar().insertMenu(w.tools_menu.menuAction(),self.menu)
        self.names={}
        self.favorites=self.menu.addMenu("")
        self.menu.addSeparator()
        def command(key,ru,en,fn,menu=None,shortcut=None,toggle=None):
            a=QAction(t(ru,en),w)
            self.names[key]=(ru,en)
            self.actions[key]=a
            a.setObjectName("draw_"+key)
            a.setIconVisibleInMenu(False)
            if toggle is not None:
                a.setCheckable(True)
                a.setChecked(toggle)
            (menu or self.menu).addAction(a)
            if shortcut:
                a.setShortcut(shortcut)
            a.triggered.connect(lambda checked=False:self.run(fn))
            return a
        for key,(ru,en) in TOOLS.items():
            a=command(key,ru,en,lambda k=key:self.activate(k),toggle=False)
            a.setIcon(icon(key))
        self.menu.addSeparator()
        command("bearing","По азимуту и длине…","Bearing and length…",lambda:self.construct(False))
        command("radius","По заданному радиусу…","Circle by radius…",lambda:self.construct(True))
        command("snap","Привязка к вершинам","Snap to vertices",lambda:None,toggle=True)
        command("rail","Панель рисования","Drawing toolbar",self.place,toggle=self.settings._get_bool("drawing/rail",False))
        self.menu.addSeparator()
        command("layers","Дерево объектов","Object tree",self.show_tree)
        command("find","Найти объект…","Find object…",self.find,shortcut="Ctrl+Shift+F")
        command("copy","Копировать объекты","Copy objects",self.copy)
        command("paste","Вставить объекты","Paste objects",self.paste)
        command("duplicate","Дублировать","Duplicate",self.duplicate,shortcut="Ctrl+D")
        command("delete","Удалить фигуры","Delete shapes",self.remove)
        command("preferences","Избранное и клавиши…","Favorites and shortcuts…",self.configure)
        w.point_tools.addSeparator()
        for key,ru,en,fn in [
            ("route_pts","Соединить в маршрут","Connect as route",lambda:self.connect_points(False)),
            ("hull","Построить границу","Build boundary",lambda:self.connect_points(True)),
            ("nearest","Ближайшая точка","Nearest point",self.nearest),
            ("icons","Значки и стили точек…","Point symbols and styles…",self.point_symbols)]:
            w.point_tools.addAction(command(key,ru,en,fn,w.tools_menu))
        command("stats","Статистика проекта","Project statistics",self.statistics,w.tools_menu)
        command("measure","Результаты измерения…","Measurement details…",self.measure,w.tools_menu)
        w.measure_tools.addAction(self.actions["measure"])
        command("import","Импорт объектов…","Import objects…",self.import_file,w.import_menu)
        command("export","Экспорт фигур и точек…","Export shapes and points…",self.export_file,w.export_menu)
        command("snapshot","Снимок карты…","Map snapshot…",self.snapshot,w.export_menu)
        command("north","Север","North indicator",self.c.viewport().update,w.view_menu,toggle=self.settings._get_bool("drawing/north",True))
        command("grid","Сетка, масштаб и единицы…","Grid, scale and units…",self.map_style,w.view_menu)
        command("clean","Скрыть элементы карты","Hide map controls",self.toggle_clean,w.view_menu,shortcut="F10",toggle=False)
        self.apply_map_style()
        self.translate()
        self.shortcuts=json.loads(self.settings._get_str("drawing/shortcuts","{}"))
        for k,seq in self.shortcuts.items():
            if k in self.actions:
                self.actions[k].setShortcut(seq)

    def translate(self):
        self.menu.setTitle(t("Рисование","Draw"))
        self.favorites.setTitle(t("Избранное","Favorites"))
        for key,pair in self.names.items():
            self.actions[key].setText(t(*pair))
        self.favorites.clear()
        for key in self.settings._get_string_list("drawing/favorites") or ["route","polygon","layers"]:
            if key in self.actions:
                self.favorites.addAction(self.actions[key])
        self.w.navigation_tabs.setTabText(self.w.navigation_tabs.indexOf(self.w.annotation_panel),t("Объекты","Objects"))
        self.tree.search.setPlaceholderText(t("Найти слой или объект","Find layer or object"))

    def run(self,fn):
        try:
            if not self.w.map_controller.active_profile and fn not in (self.configure,self.map_style,self.place,self.toggle_clean,self.c.viewport().update):
                self.status(t("Сначала откройте карту","Open a map first"))
                for key in ("line","route","polygon","rectangle","circle","text","free","arrow","lasso"):
                    self.actions[key].setChecked(False)
                return
            fn()
            for k in ("north","rail"):
                self.settings._set_str("drawing/"+k,"true" if self.actions[k].isChecked() else "false")
        except Exception as exc:
            from .attachments import error_box
            error_box(self.w,t("Не удалось выполнить действие","Action failed"),str(exc))

    def show_tree(self):
        self.w.set_left_panel_visible(True)
        self.w.navigation_tabs.setCurrentWidget(self.w.annotation_panel)
        self.tree.refresh()

    def alter(self,keys,**props):
        changes={r["id"]:dict(r,**props) for r in self.records() if r["id"] in keys and
            (not r.get("locked") or "locked" in props or "visible" in props)}
        if changes:
            self.commit(changes)

    def zoom(self,key):
        if key not in self.shapes:
            return
        r,item=self.shapes[key]
        rect=item.sceneBoundingRect()
        if rect.width()>0 and rect.height()>0:
            self.c.zoom_to_extent(rect,.22)
        else:
            self.c.centerOn(self.to_scene(r["coordinates"][0]))
        self.choose([key])

    def remove(self):
        ids={r["id"] for r in self.selected() if not r.get("locked")}
        if ids:
            self.w.change_annotations([r for r in self.records() if r["id"] not in ids])
        else:
            self.status(t("Нет доступных фигур","No editable shapes"))

    def room(self,count):
        if len(self.w._point_service.get_points())+count>MAX_PROJECT_POINTS:
            raise ValueError(t("Превышено допустимое число точек","Point limit exceeded"))

    def copy(self):
        if self.selection:
            self.clip=(deepcopy(self.selected()),[])
        else:
            pts=point_tools.selected(self.w)
            if not pts:
                return
            groups={g.id:g.name for g in self.w._group_service.list_groups()}
            self.clip=([],[(deepcopy(p),groups.get(p.group_id)) for p in pts])
        self.status(t("Скопировано","Copied")+f" · {sum(map(len,self.clip))}")

    def paste(self,offset=0):
        if not self.clip or not self.profile:
            return
        records,points=deepcopy(self.clip)
        def move(p):
            if not offset:
                return p
            delta=self.c.mapToScene(offset,offset)-self.c.mapToScene(0,0)
            return self.inverse(self.to_scene(p)+delta)
        for r in records:
            r["coordinates"]=[move(p) for p in vertices(r)]
            r["locked"]=False
            validate(r)
        self.room(len(points))
        added=[]
        for p,group in points:
            g=self.w._group_service.find_group_by_name(group) if group else None
            x,y=move([p.longitude,p.latitude])
            added.append(replace(p,id=str(uuid4()),longitude=x,latitude=y,group_id=g.id if g else None,locked=False))
        self.w.add_annotation_batch(records,added)
        if records:
            self.choose([r["id"] for r in self.records()[-len(records):]])
        else:
            self.w.points_panel.select_point_ids([p.id for p in added])

    def duplicate(self):
        old=self.clip
        self.clip=None
        try:
            self.copy()
            self.paste(18)
        finally:
            self.clip=old

    def context(self,pos,global_pos):
        menu=QMenu(self.w)
        r=self.current()
        if not r:
            return
        if not r.get("locked"):
            idx,seg=self.handles(r,pos)
            pts=vertices(r)
            if idx is not None and len(pts)>(3 if ring(r) else 2):
                menu.addAction(t("Удалить вершину","Remove vertex"),
                    lambda:self.run(lambda:self.commit({r["id"]:dict(r,coordinates=pts[:idx]+pts[idx+1:])})))
            elif seg:
                index,point=seg
                menu.addAction(t("Вставить вершину","Insert vertex"),
                    lambda:self.run(lambda:self.commit({r["id"]:dict(r,coordinates=pts[:index]+[point]+pts[index:])})))
        self.object_menu(menu)
        menu.exec(global_pos)

    def object_menu(self,menu):
        r=self.current()
        def action(ru,en,fn):
            menu.addAction(t(ru,en),lambda:self.run(fn))
        editable=not r.get("locked")
        if editable:
            action("Свойства…","Properties…",self.edit)
            action("Оформление выделенных…","Style selection…",self.multi_style)
            if r["kind"]!="text":
                action("Повернуть или изменить размер…","Rotate or resize…",self.transform)
        locked=all(obj.get("locked") for obj in self.selected())
        action("Разблокировать" if locked else "Заблокировать","Unlock" if locked else "Lock",lambda:self.alter(self.selection,locked=not locked))
        action("Копировать оформление","Copy style",lambda:setattr(self,"copied",{k:r.get(k,v) for k,v in STYLE.items()}))
        if self.copied:
            action("Вставить оформление","Paste style",lambda:self.alter(self.selection,**self.copied))
        menu.addSeparator()
        if r["kind"]!="text":
            action("Расставить точки по шагу…","Place points at interval…",self.distribute)
            action("Измерения…","Measurements…",lambda:self.show_report(details(r,self.unit)))
            if ring(r):
                action("Выбрать точки внутри","Select points inside",lambda:self.select_area(vertices(r)))
        for key in ("copy","duplicate","export","delete"):
            menu.addAction(self.actions[key])

    def multi_style(self):
        form=ShapeForm(self,self.current())
        form.tabs.setCurrentIndex(1)
        for i in range(form.tabs.count()):
            form.tabs.setTabVisible(i,i==1)
        if form.exec():
            self.alter(self.selection,**form.style_data())

    def transform(self):
        angle,ok=QInputDialog.getDouble(self.w,t("Поворот","Rotate"),t("По часовой стрелке, °","Clockwise, °"),0,-360,360,2)
        if not ok:
            return
        scale,ok=QInputDialog.getDouble(self.w,t("Размер","Scale"),t("Масштаб, %","Scale, %"),100,.01,10000,2)
        if ok:
            self.commit({r["id"]:dict(r,coordinates=affine(vertices(r),angle,scale/100))
                for r in self.selected() if not r.get("locked")})

    def select_area(self,pts):
        poly=Polygon(pts)
        if not poly.is_valid:
            raise ValueError(t("Проверьте границы выделения","Invalid selection boundary"))
        area=prep(poly)
        ids=[p.id for p in self.w._point_service.get_points() if area.covers(Point(p.longitude,p.latitude))]
        self.choose([])
        self.w.points_panel.select_point_ids(ids)
        self.status(t("Выбрано точек","Points selected")+f" · {len(ids)}")

    def connect_points(self,hull):
        pts=[[p.longitude,p.latitude] for p in point_tools.selected(self.w)]
        self.add(make("polygon" if hull else "route",boundary(pts) if hull else pts,
            t("Граница","Boundary") if hull else t("Маршрут","Route")))

    def anchor(self):
        pts=point_tools.selected(self.w)
        if pts:
            return [pts[0].longitude,pts[0].latitude]
        return self.geo(self.c.viewport().rect().center())

    def construct(self,radial):
        origin=self.anchor()
        title=t("Окружность","Circle") if radial else t("Линия","Line")
        dlg=QDialog(self.w)
        dlg.setWindowTitle(title)
        layout=QVBoxLayout(dlg)
        form=QFormLayout()
        layout.addLayout(form)
        x,y=spin(-180,180,origin[0],8),spin(-90,90,origin[1],8)
        d=spin(.01,10000000,100,2)
        az=spin(0,360,0,3)
        form.addRow(t("Широта","Latitude"),y)
        form.addRow(t("Долгота","Longitude"),x)
        form.addRow(t("Радиус, м","Radius, m") if radial else t("Длина, м","Length, m"),d)
        if not radial:
            form.addRow(t("Азимут, °","Bearing, °"),az)
        buttons(dlg,layout)
        if dlg.exec():
            center=[x.value(),y.value()]
            pts=circle(center,d.value()) if radial else [center,destination(center,az.value(),d.value())]
            self.add(make("circle" if radial else "line",pts,title))

    def nearest(self):
        selected={p.id for p in point_tools.selected(self.w)}
        a=self.anchor()
        pair=min(((GEOD.inv(*a,p.longitude,p.latitude)[2],p) for p in self.w._point_service.get_points()
            if p.id not in selected),key=lambda obj:obj[0],default=None)
        if pair:
            length,point=pair
            self.w._select_and_center_found_point(point)
            self.status(point.name+"  ·  "+distance(length))

    def distribute(self):
        step,ok=QInputDialog.getDouble(self.w,t("Точки вдоль линии","Points along line"),t("Шаг, м","Interval, m"),100,.01,1e7,2)
        if not ok:
            return
        pts=spaced(self.current(),step,MAX_PROJECT_POINTS)
        self.room(len(pts))
        if QMessageBox.question(self.w,t("Добавление","Add"),t("Добавить точек","Add points")+f" · {len(pts)}?")==QMessageBox.Yes:
            self.w.add_annotation_batch([], [MapPoint(str(i),y,x) for i,(x,y) in enumerate(pts,1)])

    def point_symbols(self):
        from .point_symbols import choose_symbol
        choose_symbol(self.w)

    def show_report(self,content):
        dlg=QDialog(self.w)
        dlg.setWindowTitle(t("Результаты","Results"))
        layout=QVBoxLayout(dlg)
        box=QPlainTextEdit(content)
        box.setReadOnly(True)
        layout.addWidget(box)
        btn=QPushButton(t("Скопировать","Copy"))
        btn.clicked.connect(lambda:QApplication.clipboard().setText(content))
        layout.addWidget(btn)
        dlg.resize(440,340)
        dlg.exec()

    def measure(self):
        r=self.w._last_measurement
        if not r:
            self.status(t("Сначала завершите измерение","Finish a measurement first"))
            return
        self.show_report(details(r,self.unit))

    def statistics(self):
        items=self.records()
        sizes=[metrics(r) for r in items if r.get("id") in self.shapes]
        value=lambda kind:sum(1 for r in items if r.get("kind")==kind)
        f,u=unit_options()[self.unit]
        self.show_report("\n".join([t("Статистика проекта","Project statistics"),"",
            t("Точки","Points")+f"    {len(self.w._point_service.get_points())}",
            t("Маршруты","Routes")+f"    {value('line')}",
            t("Территории","Areas")+f"    {value('polygon')}",
            t("Надписи","Text")+f"    {value('text')}",
            t("Длина маршрутов","Route length")+"    "+distance(sum(d for d,a in sizes if not a)),
            t("Сумма площадей","Total area")+f"    {sum(a for d,a in sizes)/f:,.4f} {u}"]))

    def find(self):
        dlg=QDialog(self.w)
        dlg.setWindowTitle(t("Поиск по проекту","Search project"))
        layout=QVBoxLayout(dlg)
        query=QLineEdit()
        results=QListWidget()
        layout.addWidget(query)
        layout.addWidget(results)
        points=self.w._point_service.get_points()
        def update():
            q=query.text().strip().casefold()
            results.clear()
            for group,pool in [(True,self.records()),(False,points)]:
                for r in pool:
                    if results.count()>=500:
                        break
                    if group:
                        name=r["name"]
                        text=name+" "+r.get("description","")+" "+r.get("folder","")
                    else:
                        name=r.name
                        text=f"{r.name} {r.description} {r.object_number} {r.category}"
                    if q in text.casefold():
                        row=QListWidgetItem((t("Объект","Object") if group else t("Точка","Point"))+"   ·   "+name,results)
                        row.setData(Qt.UserRole,(group,r["id"] if group else r.id))
            results.setCurrentRow(0)
        query.textChanged.connect(update)
        results.itemDoubleClicked.connect(lambda *_:dlg.accept())
        buttons(dlg,layout)
        dlg.resize(480,480)
        update()
        if dlg.exec() and results.currentItem():
            group,key=results.currentItem().data(Qt.UserRole)
            if group:
                self.zoom(key)
            else:
                self.w._select_and_center_found_point(self.w._point_service.get_point(key))

    def configure(self):
        dlg=QDialog(self.w)
        dlg.setWindowTitle(t("Избранное и сочетания клавиш","Favorites and shortcuts"))
        layout=QVBoxLayout(dlg)
        layout.addWidget(QLabel(t("Отметьте избранные команды. Выберите строку для назначения клавиш.",
            "Check favorites. Select a row to edit its shortcut.")))
        items=QListWidget()
        layout.addWidget(items)
        keys=QKeySequenceEdit()
        layout.addWidget(keys)
        values={k:a.shortcut().toString() for k,a in self.actions.items()}
        for k,a in self.actions.items():
            row=QListWidgetItem(a.text(),items)
            row.setData(Qt.UserRole,k)
            row.setCheckState(Qt.Checked if a in self.favorites.actions() else Qt.Unchecked)
        def select(i):
            keys.setKeySequence(QKeySequence(values[items.item(i).data(Qt.UserRole)]))
        def update():
            values[items.currentItem().data(Qt.UserRole)]=keys.keySequence().toString()
        items.currentRowChanged.connect(select)
        keys.editingFinished.connect(update)
        items.setCurrentRow(0)
        buttons(dlg,layout)
        dlg.resize(510,500)
        while dlg.exec():
            update()
            others=[a.shortcut().toString() for a in self.w.findChildren(QAction) if a not in self.actions.values()]
            used=[v for v in values.values() if v]
            if len(set(used))!=len(used) or set(used)&set(others):
                QMessageBox.warning(dlg,dlg.windowTitle(),t("Такое сочетание уже используется","Shortcut already in use"))
                continue
            for k,seq in values.items():
                self.actions[k].setShortcut(seq)
            self.settings._set_str("drawing/shortcuts",json.dumps(values))
            self.settings._set_string_list("drawing/favorites",[items.item(i).data(Qt.UserRole) for i in range(items.count()) if items.item(i).checkState()==Qt.Checked] or ["-"])
            self.translate()
            break

    def toggle_clean(self):
        self.clean=self.actions["clean"].isChecked()
        if self.clean:
            self.hidden=[widget for widget in (self.c.zoom_controls,self.c._scale_overlay,self.w.measure_bar,
                self.w.overview,self.w.navigation_bar) if not widget.isHidden()]
            for widget in self.hidden:
                widget.hide()
        else:
            for widget in getattr(self,"hidden",[]):
                widget.show()
        self.place()
        self.choose(self.selection)
        self.c.viewport().update()

    def apply_map_style(self):
        self.c.grid_color=self.settings._get_str("drawing/grid","#8294a3b8")
        self.c.grid_width=self.settings.get_integer("drawing/width",1,1,6)
        self.c._scale_overlay.ink=self.settings._get_str("drawing/ink","#0f172a")
        self.c._scale_overlay.update()
        if self.c._show_coordinate_grid:
            self.c._grid_debounce_timer.start()

    def map_style(self):
        dlg=QDialog(self.w)
        dlg.setWindowTitle(t("Оформление карты","Map style"))
        layout=QVBoxLayout(dlg)
        form=QFormLayout()
        layout.addLayout(form)
        ink=Color(self.c._scale_overlay.ink)
        color=Color(self.c.grid_color)
        width=spin(1,6,self.c.grid_width)
        visible=QCheckBox()
        visible.setChecked(self.w.toggle_grid_action.isChecked())
        units=QComboBox()
        units.addItems([u for f,u in unit_options()])
        units.setCurrentIndex(self.unit)
        form.addRow(t("Площадь","Area"),units)
        form.addRow(t("Масштабная линейка","Scale bar"),ink)
        form.addRow(t("Показывать сетку","Show grid"),visible)
        form.addRow(t("Цвет сетки","Grid color"),color)
        form.addRow(t("Толщина, пикс.","Width, px"),width)
        buttons(dlg,layout)
        if dlg.exec():
            self.unit=units.currentIndex()
            for key,v in (("unit",self.unit),("grid","#a0"+color.text()[1:]),("ink",ink.text()),("width",width.value())):
                self.settings._set_str("drawing/"+key,str(v))
            self.w.toggle_grid_action.setChecked(visible.isChecked())
            self.apply_map_style()
            self.w.restore_annotations()

    def snapshot(self):
        path,_=QFileDialog.getSaveFileName(self.w,t("Снимок","Snapshot"),"map.png","PNG (*.png)")
        if not path:
            return
        image=QImage(self.c.viewport().size(),QImage.Format_RGB32)
        image.fill(Qt.white)
        painter=QPainter(image)
        old=self.clean
        self.clean=True
        try:
            self.c.render(painter)
            credit=getattr(self.c,"_attribution_overlay",None)
            if credit and credit.isVisible():
                painter.drawPixmap(credit.pos(),credit.grab())
        finally:
            self.clean=old
            painter.end()
        if not image.save(path,"PNG"):
            raise OSError(t("Не удалось сохранить снимок","Could not save snapshot"))

    def transfer(self,fn):
        from concurrent.futures import ThreadPoolExecutor
        progress=QProgressDialog(t("Обработка файла…","Processing file…"),t("Отмена","Cancel"),0,0,self.w)
        progress.setWindowModality(Qt.WindowModal)
        progress.setMinimumDuration(0)
        pool=ThreadPoolExecutor(1)
        future=pool.submit(fn)
        timer=QTimer(progress)
        timer.timeout.connect(lambda:progress.accept() if future.done() else None)
        timer.start(50)
        progress.exec()
        timer.stop()
        pool.shutdown(wait=False)
        if future.done():
            return future.result()
        future.cancel()
        return None

    def import_file(self,path=None):
        from rme_mapper.services.drawing_io import read_vectors
        if not path:
            path,_=QFileDialog.getOpenFileName(self.w,t("Открыть","Open"),"","GeoJSON / SHP / KML / GPX (*.json *.geojson *.shp *.kml *.kmz *.gpx)")
        if not path:
            return
        data=self.transfer(lambda:read_vectors(path))
        if not data:
            return
        points,records=data
        existing={(p.longitude,p.latitude) for p in self.w._point_service.get_points()}
        lines={tuple(map(tuple,vertices(r,True))) for r in self.records()}
        def unique(pool,known,key):
            result=[]
            for obj in pool:
                k=key(obj)
                if k not in known:
                    known.add(k)
                    result.append(obj)
            return result
        clean_points=unique(points,existing,lambda p:(p.longitude,p.latitude))
        clean_records=unique(records,lines,lambda r:tuple(map(tuple,vertices(r,True))))
        duplicates=len(points)+len(records)-len(clean_points)-len(clean_records)
        dlg=QDialog(self.w)
        dlg.setWindowTitle(t("Импорт","Import"))
        layout=QVBoxLayout(dlg)
        layout.addWidget(QLabel(t("Точки / фигуры","Points / shapes")+f"    {len(points)} / {len(records)}"))
        skip=QCheckBox(t("Пропустить совпадения","Skip duplicates")+f"  ({duplicates})")
        skip.setChecked(True)
        skip.setVisible(bool(duplicates))
        layout.addWidget(skip)
        buttons(dlg,layout)
        if dlg.exec():
            if skip.isChecked():
                records,points=clean_records,clean_points
            self.room(len(points))
            if points or records:
                self.w.add_annotation_batch(records,points)
                self.show_tree()
                if records:
                    self.zoom(self.records()[-len(records)]["id"])
                elif points:
                    self.c.zoom_to_group(points)

    def export_file(self):
        from rme_mapper.services.drawing_io import export_vectors
        path,fmt=QFileDialog.getSaveFileName(self.w,t("Экспорт","Export"),"",
            "GeoJSON (*.geojson);;GPX (*.gpx);;KML (*.kml);;KMZ (*.kmz);;SHP (*.shp);;CSV (*.csv);;Excel (*.xlsx)")
        if not path:
            return
        if not Path(path).suffix:
            path+=fmt.split("*")[-1].strip(")")
        dlg=QDialog(self.w)
        dlg.setWindowTitle(t("Параметры экспорта","Export settings"))
        layout=QVBoxLayout(dlg)
        choice=QComboBox()
        if self.selection:
            choice.addItem(t("Выбранные фигуры","Selected shapes"),"shapes")
        if point_tools.selected(self.w):
            choice.addItem(t("Выбранные точки","Selected points"),"points")
        choice.addItem(t("Все объекты","All objects"),"all")
        choice.addItem(t("Все фигуры","All shapes"),"drawings")
        choice.addItem(t("Все точки","All points"),"markers")
        for group in self.w._group_service.list_groups():
            choice.addItem(group.name,"group:"+group.id)
        layout.addWidget(choice)
        msg=t("Формат может не сохранить оформление, блокировки и вложения.","The format may discard styling, locks and attachments.")
        if path.lower().endswith(".gpx"):
            msg+=t(" Границы станут треками, надписи — путевыми точками."," Areas become tracks and labels become waypoints.")
        if path.lower().endswith(".shp"):
            msg+=t(" Выберите один тип геометрии и новое имя."," Pick one geometry type and a new filename.")
        label=QLabel(msg)
        label.setWordWrap(True)
        layout.addWidget(label)
        files=QCheckBox(t("Добавить вложения в KMZ","Include attachments in KMZ"))
        files.setVisible(path.lower().endswith(".kmz"))
        layout.addWidget(files)
        buttons(dlg,layout)
        if dlg.exec():
            scope=choice.currentData()
            points=point_tools.selected(self.w) if scope=="points" else self.w._point_service.get_points() if scope in ("all","markers") else []
            if scope.startswith("group:"):
                points=self.w._point_service.get_points_by_group(scope[6:])
            records=self.selected() if scope=="shapes" else self.records() if scope in ("all","drawings") else []
            include=files.isChecked()
            if include:
                paths=sorted({str(f) for group in [p.attachments for p in points]+[r.get("attachments",[]) for r in records] for f in group})
                if paths and QMessageBox.question(self.w,"KMZ",t("Включить файлы?","Include files?")+"\n"+"\n".join(paths))!=QMessageBox.Yes:
                    return
            export_vectors(path,points,records,include)
            self.status(t("Сохранено","Saved")+" · "+path)
