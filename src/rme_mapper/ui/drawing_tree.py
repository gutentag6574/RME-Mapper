"""Layer navigator for vectors, raster overlays and point groups."""
from __future__ import annotations
from pathlib import Path
from PySide6.QtCore import Qt,QTimer,QSignalBlocker
from PySide6.QtWidgets import (QTreeWidget,QTreeWidgetItem,QLineEdit,QPushButton,QHBoxLayout,QMenu,
    QInputDialog,QAbstractItemView,QHeaderView)
from .drawing_forms import t,summary
from . import point_tools

ROLE=Qt.UserRole


class DrawingTree(QTreeWidget):
    def __init__(self,ed):
        w=ed.w
        super().__init__(w.annotation_panel)
        self.ed=ed
        self.empty=set()
        self.expanded=set()
        self.setColumnCount(2)
        self.setHeaderHidden(True)
        self.setIndentation(13)
        self.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.setDragDropMode(QAbstractItemView.InternalMove)
        self.setDefaultDropAction(Qt.MoveAction)
        self.setContextMenuPolicy(Qt.CustomContextMenu)
        self.header().setStretchLastSection(False)
        self.header().setSectionResizeMode(0,QHeaderView.Stretch)
        self.header().setSectionResizeMode(1,QHeaderView.ResizeToContents)
        self.itemSelectionChanged.connect(self.pick)
        self.itemChanged.connect(self.toggle)
        self.itemDoubleClicked.connect(self.open_row)
        self.customContextMenuRequested.connect(self.menu)
        layout=w.annotation_panel.layout()
        layout.setContentsMargins(2,5,2,2)
        w.annotation_list.hide()
        w.remove_annotation_button.hide()
        row=QHBoxLayout()
        self.search=QLineEdit()
        self.search.setClearButtonEnabled(True)
        self.search.setPlaceholderText(t("Найти слой или объект","Find layer or object"))
        self.search.textChanged.connect(self.filter)
        row.addWidget(self.search)
        b=QPushButton("+")
        b.setObjectName("newFolder")
        b.setFixedSize(34, 34)
        b.setToolTip(t("Создать папку","New folder"))
        b.clicked.connect(self.new_folder)
        row.addWidget(b)
        layout.addLayout(row)
        layout.addWidget(self)
        self.timer=QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self.refresh)
        w.navigation_tabs.currentChanged.connect(lambda *_: self.schedule())
        w.points_panel.count_changed.connect(lambda *_:self.schedule())

    def schedule(self):
        if self.ed.w.navigation_tabs.currentWidget() is self.ed.w.annotation_panel:
            self.timer.start(65)

    def add(self,parent,title,kind,key=None,visible=None,stat=""):
        item=QTreeWidgetItem(parent,[title,stat])
        item.setData(0,ROLE,(kind,key))
        item.setToolTip(0,title+"  "+stat)
        if visible is not None:
            item.setCheckState(0,Qt.Checked if visible else Qt.Unchecked)
        if kind not in ("shape","overlay"):
            font=item.font(0)
            font.setBold(True)
            item.setFont(0,font)
        item.setExpanded((kind,key) not in self.expanded)
        return item

    def refresh(self):
        ed=self.ed
        w=ed.w
        self.expanded={item.data(0,ROLE) for item in self.walk() if item.childCount() and not item.isExpanded()}
        with QSignalBlocker(self):
            self.clear()
            profile=w.map_controller.active_profile
            if not profile:
                return
            folders={}
            def folder(path):
                if path not in folders:
                    base,_,title=path.rpartition("/")
                    parent=folder(base) if base else self
                    folders[path]=self.add(parent,title,"folder",path)
                return folders[path]
            for key,(r,item) in ed.shapes.items():
                group=str(r.get("folder") or self.category(r))[:250]
                text=(t("[Блок.] ","[Locked] ") if r.get("locked") else "")+r.get("name","")
                self.add(folder(group),text,"shape",key,item.isVisible(),summary(r,ed.unit).split("  ·")[0])
            for path in sorted(self.empty):
                folder(path)
            for path,item in folders.items():
                ids=self.ids(item)
                if ids:
                    states={ed.shapes[k][1].isVisible() for k in ids}
                    item.setCheckState(0,Qt.PartiallyChecked if len(states)>1 else Qt.Checked if True in states else Qt.Unchecked)
            counts=w._point_service.count_points_by_groups()
            points=self.add(self,t("Точки","Points"),"points",None,w.show_points_action.isChecked(),str(sum(counts.values())))
            for g in w._group_service.list_groups():
                self.add(points,g.name,"group",g.id,g.visible,str(counts.get(g.id,0)))
            panel=w.raster_overlays_panel
            if panel.records:
                group=self.add(self,t("Наложения","Overlays"),"rasters")
                for i,r in enumerate(panel.records):
                    self.add(group,Path(r["path"]).name,"overlay",i,r.get("visible",True),f'{r.get("opacity",1)*100:.0f}%')
            base=self.add(self,t("Подложка","Basemap") if w.map_controller.loaded_layers else profile.name,"base")
            for layer in w.map_controller.loaded_layers:
                self.add(base,layer.display_name,"base_layer",layer.id,layer.visible)
            self.filter()

    @staticmethod
    def category(r):
        return {"line":t("Маршруты","Routes"),"polygon":t("Территории","Areas"),"text":t("Надписи","Text")}[r["kind"]]

    def walk(self,item=None):
        root=item or self.invisibleRootItem()
        for i in range(root.childCount()):
            row=root.child(i)
            yield row
            yield from self.walk(row)

    def ids(self,row):
        return [v[1] for child in [row,*self.walk(row)] if (v:=child.data(0,ROLE)) and v[0]=="shape"]

    def filter(self,*_):
        text=self.search.text().casefold()
        for item in reversed(list(self.walk())):
            item.setHidden(text not in item.text(0).casefold() and
                all(item.child(i).isHidden() for i in range(item.childCount())))

    def pick(self):
        self.ed.choose([k for row in self.selectedItems() for k in self.ids(row)])

    def open_row(self,item,*_):
        kind,key=item.data(0,ROLE)
        if kind=="shape":
            self.ed.zoom(key)
        elif kind=="overlay":
            p=self.ed.w.raster_overlays_panel
            p.list.setCurrentRow(key)
            p.zoom_selected()
        elif kind=="group":
            self.ed.w.group_controller.zoom_to_group_workflow(key)
        elif kind=="points":
            self.ed.w.point_controller.show_all_points()

    def toggle(self,item,column):
        kind,key=item.data(0,ROLE)
        visible=item.checkState(0)==Qt.Checked
        w=self.ed.w
        if kind in ("shape","folder"):
            ids=self.ids(item)
            # Delay tree rebuilding until the Qt checkbox event has returned.
            QTimer.singleShot(0,self,lambda:self.ed.alter(ids,visible=visible))
        elif kind=="overlay":
            panel=w.raster_overlays_panel
            if not panel.compare.isChecked() and key<len(panel.records):
                panel.list.item(key).setCheckState(item.checkState(0))
        elif kind=="points":
            w.show_points_action.setChecked(visible)
            w._toggle_show_points(visible)
        elif kind=="group":
            w.group_controller.set_group_visibility_workflow(key,visible)
        elif kind=="base_layer":
            w.map_controller.set_layer_visibility(key,visible)
        self.schedule()

    def persist(self):
        profile=self.ed.w.map_controller.active_profile
        if profile:
            profile.drawing_folders=sorted(self.empty)
            self.ed.w.project_controller.set_modified(True)

    def new_folder(self):
        row=self.currentItem()
        prefix=""
        if row:
            kind,path=row.data(0,ROLE)
            if kind=="folder":
                prefix=path+"/"
        title,ok=QInputDialog.getText(self,t("Новая папка","New folder"),t("Путь через /","Path separated by /"),text=prefix)
        if ok and title.strip(" /"):
            self.empty.add(title.strip(" /")[:250])
            self.persist()
            self.refresh()

    def menu(self,pos):
        row=self.itemAt(pos)
        if not row:
            return
        kind,key=row.data(0,ROLE)
        menu=QMenu(self)
        ed=self.ed
        w=ed.w
        if kind in ("shape","folder"):
            if not row.isSelected():
                self.setCurrentItem(row)
            self.pick()
            if kind=="folder":
                menu.addAction(t("Новая подпапка","New subfolder"),self.new_folder)
                menu.addAction(t("Переименовать","Rename"),lambda:self.rename(key))
                if not row.childCount():
                    menu.addAction(t("Удалить пустую папку","Remove empty folder"),lambda:self.drop_folder(key))
            if ed.selection:
                ed.object_menu(menu)
        elif kind=="overlay":
            p=w.raster_overlays_panel
            def opacity():
                value,ok=QInputDialog.getInt(self,t("Наложение","Overlay"),t("Видимость, %","Opacity, %"),round(p.records[key]["opacity"]*100),0,100)
                if ok:
                    p.list.setCurrentRow(key)
                    p.opacity.setValue(value)
                    self.refresh()
            menu.addAction(t("Изменить видимость…","Opacity…"),opacity)
            menu.setEnabled(not p.compare.isChecked())
        elif kind in ("group","points"):
            def group_action(method):
                points=w._point_service.get_points() if key is None else w._point_service.get_points_by_group(key)
                w.points_panel.select_point_ids([p.id for p in points])
                method()
            menu.addAction(t("Выделить точки","Select points"),lambda:group_action(lambda:None))
            menu.addAction(t("Оформление","Style"),lambda:group_action(w.point_controller.bulk_edit_style_workflow))
            menu.addAction(t("Блокировка","Toggle lock"),lambda:group_action(lambda:w.point_controller.toggle_lock(w.points_panel.selected_point_ids())))
        if menu.actions():
            menu.exec(self.viewport().mapToGlobal(pos))

    def drop_folder(self,key):
        self.empty.discard(key)
        self.persist()
        self.refresh()

    def rename(self,key):
        name,ok=QInputDialog.getText(self,t("Папка","Folder"),t("Название","Name"),text=key)
        if not ok or not name.strip(" /"):
            return
        name=name.strip(" /")[:250]
        self.empty={name+v[len(key):] if v==key or v.startswith(key+"/") else v for v in self.empty}
        self.persist()
        changes={}
        for k,(r,_) in self.ed.shapes.items():
            path=r.get("folder") or self.category(r)
            if (path==key or path.startswith(key+"/")) and not r.get("locked"):
                changes[k]=dict(r,folder=name+path[len(key):])
        if changes:
            self.ed.commit(changes)
        else:
            self.empty.add(name)
            self.persist()
            self.refresh()

    def dropEvent(self,e):
        e.ignore()
        source=self.currentItem()
        dest=self.itemAt(e.position().toPoint())
        if not source or not dest or source is dest:
            return
        kind,key=source.data(0,ROLE)
        target,into=dest.data(0,ROLE)
        ed=self.ed
        if kind==target=="overlay":
            panel=ed.w.raster_overlays_panel
            if panel.compare.isChecked():
                return
            for values in (panel.records,panel.items):
                values.insert(into,values.pop(key))
            panel.refresh_list()
            panel.sync()
            self.refresh()
        elif kind in ("folder","shape") and target in ("folder","shape"):
            ids=set(self.ids(source))
            if into in ids or not ids:
                return
            if any(ed.shapes[k][0].get("locked") for k in ids):
                return
            profile=ed.records()
            group=into if target=="folder" else (ed.shapes[into][0].get("folder") or self.category(ed.shapes[into][0]))
            moved=[dict(r,folder=group) if kind=="shape" else r for r in profile if r["id"] in ids]
            rest=[r for r in profile if r["id"] not in ids]
            destids=set(self.ids(dest))
            index=next((i for i,r in enumerate(rest) if r["id"] in destids),len(rest))
            if self.dropIndicatorPosition()==QAbstractItemView.BelowItem:
                index=max((i+1 for i,r in enumerate(rest) if r["id"] in destids),default=index)
            ed.w.change_annotations(rest[:index]+moved+rest[index:])
