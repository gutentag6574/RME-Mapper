"""Interactive editing of project annotations. Drafts never mutate the project."""
from __future__ import annotations
from copy import deepcopy
from functools import lru_cache
import math
import re
from uuid import uuid4

import pyproj
from PySide6.QtCore import Qt, QObject, QEvent, QPointF, QPoint, QRectF, QRect, QTimer
from PySide6.QtGui import (QColor,QBrush,QPen,QFont,QPainterPath,QPolygonF,QPainter,QIcon,QPixmap,
    QKeySequence,QAction,QCursor,QTransform)
from PySide6.QtWidgets import (QApplication,QGraphicsItem,QGraphicsSimpleTextItem,QGraphicsPathItem,
    QToolButton,QMenu,QFrame,QVBoxLayout,QHBoxLayout,QLabel,QInputDialog,QMessageBox,QScrollArea,
    QWidget,QPushButton,QLineEdit)
from rme_mapper.services.drawing import (STYLE,GEOD,make,ring,vertices,validate,affine,circle,metrics)
from rme_mapper.services.annotation_service import annotation_path
from .drawing_forms import ShapeForm,summary,distance,t
from .drawing_tools import DrawingTools
from .drawing_tree import DrawingTree

TOOLS={
    "line":("Линия","Line"), "route":("Маршрут","Route"),
    "polygon":("Полигон","Polygon"),"rectangle":("Прямоугольник","Rectangle"),
    "circle":("Окружность","Circle"),"arrow":("Стрелка","Arrow"),
    "text":("Текст","Text"),"free":("От руки","Freehand"),"lasso":("Лассо","Lasso")
}
MODES={"solid":Qt.SolidLine,"dash":Qt.DashLine,"dashdot":Qt.DashDotLine}


@lru_cache(maxsize=32)
def projectors(crs):
    return tuple(pyproj.Transformer.from_crs(a,b,always_xy=True) for a,b in
                 ((4326,crs),(crs,4326)))


def icon(tool,active=False):
    from .theme_manager import get_theme_manager
    ink=get_theme_manager().get_palette().ACCENT
    pix=QPixmap(48,48)
    pix.setDevicePixelRatio(2)
    pix.fill(Qt.transparent)
    p=QPainter(pix)
    p.setRenderHint(QPainter.Antialiasing)
    p.setPen(QPen(QColor("#ffffff" if active else ink),1.8,Qt.SolidLine,Qt.RoundCap,Qt.RoundJoin))
    if tool=="rectangle":
        p.drawRect(4,5,16,14)
    elif tool=="circle":
        p.drawEllipse(4,4,16,16)
        p.drawLine(12,12,19,9)
    elif tool=="lasso":
        p.drawEllipse(3,4,18,12)
        p.drawEllipse(5,13,4,4)
        p.drawArc(6,14,9,7,160*16,160*16)
    elif tool=="text":
        p.drawLine(5,5,19,5)
        p.drawLine(12,5,12,19)
        p.drawLine(9,19,15,19)
    elif tool=="free":
        a=QPainterPath(QPointF(3,17))
        a.cubicTo(17,-12,6,36,21,6)
        p.drawPath(a)
    elif tool=="arrow":
        p.drawLine(5,19,19,5)
        p.drawLine(19,5,9,5)
        p.drawLine(19,5,19,15)
    else:
        pts=[(5,18),(19,5)] if tool=="line" else [(4,16),(7,6),(17,4),(20,17)] if tool=="polygon" else [(4,17),(9,7),(15,15),(20,5)]
        poly=QPolygonF([QPointF(x,y) for x,y in pts])
        if tool=="polygon":
            p.drawPolygon(poly)
        else:
            p.drawPolyline(poly)
        p.setBrush(QColor(ink if active else "white"))
        for pt in poly:
            p.drawEllipse(pt,1.8,1.8)
    p.end()
    return QIcon(pix)


class MapLabel(QGraphicsSimpleTextItem):
    """Keep object titles readable across light and dark imagery."""

    def paint(self, painter, option, widget=None):
        ink = self.brush().color()
        dark = 0.299 * ink.red() + 0.587 * ink.green() + 0.114 * ink.blue() < 145
        painter.save()
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setBrush(QColor(255,255,255,225) if dark else QColor(15,23,42,225))
        painter.setPen(Qt.NoPen)
        painter.drawRoundedRect(self.boundingRect(), 4, 4)
        painter.restore()
        super().paint(painter, option, widget)


class DrawingEditor(DrawingTools,QObject):
    def __init__(self,w):
        super().__init__(w)
        self.w=w
        self.c=w.map_canvas
        self.settings=w._settings_service
        self.unit=self.settings.get_integer("drawing/unit",0,0,3)
        self.tool=""
        self.draft=[]
        self.hover=self.snap=None
        self.selection=[]
        self.drag=None
        self.shapes={}
        self.profile=None
        self.clip=None
        self.copied=None
        self.error=None
        self.actions={}
        self.btns={}
        self.suppress_release=False
        self.tree=DrawingTree(self)
        self.tree.installEventFilter(self)
        self.setup_commands()
        self.make_palette()
        self.c.editor=self
        self.attach()
        self.c.mode_changed.connect(self.mode)
        w.points_panel.points_table.itemSelectionChanged.connect(self.point_chosen)
        self.refresh()

    def attach(self):
        self.tree.installEventFilter(self)
        self.c.viewport().installEventFilter(self)
        self.c.installEventFilter(self)

    def detach(self):
        self.tree.timer.stop()
        self.tree.removeEventFilter(self)
        self.c.viewport().removeEventFilter(self)
        self.c.removeEventFilter(self)
        self.cancel()

    def records(self):
        return getattr(self.w.map_controller.active_profile,"annotations",[])

    def folders(self):
        return set(self.tree.empty)|{r.get("folder","") for r in self.records()}

    def mode(self,m):
        if m!="navigation":
            self.cancel()
            self.choose([])

    def point_chosen(self):
        if self.selection and self.w.points_panel.selected_point_ids():
            self.choose([])

    def status(self,text):
        self.w.statusBar().showMessage(text,6000)

    def make_palette(self):
        self.bar=QFrame(self.c.viewport())
        self.bar.setObjectName("drawRail")
        self.bar.setStyleSheet("#drawRail{background:#f8fffe;border:1px solid #b5d7d2;border-radius:9px;} "
            "#drawRail QToolButton{padding:0px;border:none;border-radius:5px;background:transparent}"
            "#drawRail QToolButton:hover{background:#d7f0eb} #drawRail QToolButton:checked{background:#087f78}")
        layout=QVBoxLayout(self.bar)
        layout.setContentsMargins(4,4,4,4)
        layout.setSpacing(2)
        for key in TOOLS:
            button=QToolButton()
            button.setDefaultAction(self.actions[key])
            button.setAutoRaise(True)
            button.setFixedSize(30,30)
            self.btns[key]=button
            layout.addWidget(button)
        self.sidebar=QFrame(self.c.viewport())
        self.sidebar.setObjectName("shapeQuick")
        self.sidebar.setStyleSheet("#shapeQuick{background:#f8fffe;border:1px solid #b5d7d2;border-radius:9px;} "
            "#shapeQuick QLabel{color:#163d4b;background:transparent;} #shapeQuick QPushButton{padding:3px 7px;min-height:21px}")
        box=QVBoxLayout(self.sidebar)
        box.setContentsMargins(10,9,10,9)
        row=QHBoxLayout()
        self.heading=QLabel()
        self.heading.setStyleSheet("font-weight:600")
        self.heading.setTextFormat(Qt.PlainText)
        row.addWidget(self.heading,1)
        close=QPushButton("×")
        close.setFixedWidth(27)
        close.clicked.connect(lambda:self.choose([]))
        row.addWidget(close)
        box.addLayout(row)
        self.stat=QLabel()
        self.stat.setWordWrap(True)
        box.addWidget(self.stat)
        row=QHBoxLayout()
        for title,fn in [(t("Стиль","Style"),lambda:self.edit(1)),(t("Свойства","Properties"),self.edit)]:
            b=QPushButton(title)
            b.clicked.connect(lambda _,f=fn:f())
            row.addWidget(b)
        box.addLayout(row)
        self.sidebar.hide()
        self.place()

    def palette_changed(self,c):
        self.bar.setStyleSheet(f"""
            #drawRail {{background:{c.BG_PANEL}; border:1px solid {c.BORDER}; border-radius:12px}}
            #drawRail QToolButton {{border:0; border-radius:6px; padding:0; background:transparent}}
            #drawRail QToolButton:hover {{background:{c.ACCENT_LIGHT}}}
            #drawRail QToolButton:checked {{background:{c.PRIMARY_BTN_BG}}}
        """)
        self.sidebar.setStyleSheet(f"""
            #shapeQuick {{background:{c.BG_PANEL}; border:1px solid {c.BORDER}; border-radius:12px}}
            #shapeQuick QLabel {{color:{c.TEXT_PRIMARY};background:transparent}}
            #shapeQuick QPushButton {{padding:3px 7px;min-height:21px}}
        """)
        for key in TOOLS:
            self.actions[key].setIcon(icon(key,key==self.tool))

    def place(self):
        rect=self.c.viewport().rect()
        self.bar.setVisible(bool(self.w.map_controller.active_profile and self.actions["rail"].isChecked()
            and not self.clean and rect.height()>220))
        size=min(30,max(16,(rect.height()-96)//len(TOOLS)-2))
        for b in self.btns.values():
            b.setFixedSize(30,size)
        self.bar.adjustSize()
        self.bar.move(11,max(60,(rect.height()-self.bar.height())//2))
        self.sidebar.setFixedWidth(210)
        self.sidebar.adjustSize()
        self.sidebar.move(max(0,rect.width()-222),max(0,rect.height()-self.sidebar.height()-24))

    def to_scene(self,p):
        x,y=projectors(str(self.c.active_crs))[0].transform(*p,errcheck=True)
        return QPointF(x,-y)

    def geo(self,pos):
        pt=self.c.mapToScene(pos)
        return self.inverse(pt)

    def inverse(self,p):
        return list(projectors(str(self.c.active_crs))[1].transform(p.x(),-p.y(),errcheck=True))

    def screen(self,p):
        return self.c.viewportTransform().map(self.to_scene(p))

    def refresh(self):
        profile=self.w.map_controller.active_profile
        if self.profile is not profile:
            self.profile=profile
            self.cancel()
            self.tree.empty=set(getattr(profile,"drawing_folders",[]))
            self.selection=[]
        self.shapes.clear()
        for index,r in enumerate(self.records()):
            if not r.get("id") or not isinstance(r["id"],str) or r["id"] in self.shapes:
                r["id"]=uuid4().hex
            try:
                self.render(r,index)
            except (TypeError,KeyError,ValueError,OverflowError,IndexError,pyproj.exceptions.ProjError):
                self.status(t("Не удалось показать объект","Could not render object"))
        self.tree.refresh()
        self.choose(self.selection)
        self.place()

    def render(self,r,index):
        style={**STYLE,**r}
        path=QPainterPath()
        text=r["kind"]=="text"
        if not text:
            path=annotation_path(r,self.c.active_crs)
        center=self.to_scene(r["coordinates"][0]) if text else path.boundingRect().center()
        color=QColor(style["color"])
        pen=QPen(color,float(style["width"]),MODES.get(style["dash"],Qt.SolidLine),Qt.RoundCap,Qt.RoundJoin)
        pen.setCosmetic(True)
        item=QGraphicsPathItem(path)
        item.setPen(pen)
        if r["kind"]=="polygon":
            fill=QColor(style["fill"])
            fill.setAlphaF(max(0,min(1,style["alpha"]/100)))
            item.setBrush(QBrush(fill,Qt.BDiagPattern if style["hatch"] else Qt.SolidPattern))
        key=r["id"]
        item.setData(2,key)
        item.setZValue(85+1/(index+1))
        item.setOpacity(max(.01,style["opacity"]/100))
        item.setVisible(bool(r.get("visible",True)))
        item.setToolTip(r.get("name",""))
        title=r.get("name","") if text or (style["label"] and r.get("tool")) else ""
        if style["metrics"]:
            title+="  "+summary(r,self.unit)
        if title:
            label=MapLabel(" " + title[:256] + " ",item)
            label.setFont(QFont("Segoe UI",min(72,max(6,style["font"])),QFont.DemiBold))
            label.setFlag(QGraphicsItem.ItemIgnoresTransformations)
            label.setBrush(color)
            label.setPos(center if not text else QPointF())
            if not text:
                bounds=label.boundingRect()
                label.setTransform(QTransform.fromTranslate(-bounds.width()/2,-bounds.height()/2))
            label.setData(2,key)
            if text:
                item.setPos(center)
        if r.get("tool")=="arrow" and not path.isEmpty():
            head=QPainterPath()
            head.moveTo(0,0)
            head.lineTo(-15,-6)
            head.lineTo(-12,0)
            head.lineTo(-15,6)
            head.closeSubpath()
            arrow=QGraphicsPathItem(head,item)
            arrow.setBrush(color)
            arrow.setPen(QPen(Qt.NoPen))
            arrow.setPos(path.currentPosition())
            arrow.setFlag(QGraphicsItem.ItemIgnoresTransformations)
            arrow.setRotation(-path.angleAtPercent(1))
            arrow.setData(2,key)
        self.c.scene().addItem(item)
        self.shapes[key]=(r,item)
        self.w._annotation_items.append(item)
        if not self.c.is_online_map_active() and not self.c.sceneRect().contains(item.sceneBoundingRect()):
            self.c.scene().setSceneRect(self.c.sceneRect().united(item.sceneBoundingRect()))

    def selected(self):
        return [self.shapes[k][0] for k in self.selection if k in self.shapes]

    def current(self):
        return self.shapes[self.selection[0]][0] if self.selection else None

    def choose(self,ids):
        self.selection=list(dict.fromkeys(k for k in ids if k in self.shapes))
        if self.selection:
            self.w.points_panel.points_table.clearSelection()
            r=self.current()
            name=r.get("name","") if len(self.selection)==1 else t("Объектов","Objects")+f" · {len(self.selection)}"
            self.heading.setText(self.heading.fontMetrics().elidedText(name,Qt.ElideRight,144))
            self.stat.setText(t("Заблокировано","Locked") if r.get("locked") else summary(r,self.unit))
            self.stat.setVisible(bool(self.stat.text()))
            self.place()
        self.sidebar.setVisible(bool(self.selection) and not self.clean and self.c.viewport().width()>=480)
        self.c.viewport().update()

    def commit(self,changed):
        for r in changed.values():
            validate(r)
        self.w.change_annotations([changed.get(r["id"],r) for r in self.records()])

    def add(self,r):
        validate(r)
        self.w.change_annotations([r]+self.records())
        self.choose([r["id"]])

    def edit(self,tab=0):
        r=self.current()
        if r is None:
            return
        if r.get("locked"):
            self.status(t("Сначала разблокируйте объект через ПКМ","Unlock via right-click first"))
            return
        form=ShapeForm(self,r)
        form.tabs.setCurrentIndex(tab)
        if form.exec():
            new=dict(r,**form.changes)
            self.commit({r["id"]:new})

    def activate(self,key):
        if not self.w.map_controller.active_profile:
            self.status(t("Сначала откройте карту","Open a map first"))
            self.actions[key].setChecked(False)
            return
        same=self.tool==key
        self.cancel()
        if same:
            return
        self.c.set_interaction_mode("navigation")
        self.choose([])
        self.c.setFocus()
        self.tool=key
        self.actions[key].setChecked(True)
        self.actions[key].setIcon(icon(key,True))
        self.c.viewport().setCursor(Qt.CrossCursor)
        self.status(t(*TOOLS[key])+"   ·   "+t("Enter — готово, Esc — отмена, Alt — без привязки","Enter to finish, Esc to cancel, Alt disables snapping"))

    def cancel(self):
        if self.tool:
            self.w.statusBar().clearMessage()
            self.actions[self.tool].setChecked(False)
            self.actions[self.tool].setIcon(icon(self.tool))
            self.c.viewport().unsetCursor()
        self.tool=""
        self.draft=[]
        self.drag=self.snap=self.hover=self.error=None
        self.c.viewport().update()

    def shape(self,preview=False):
        pts=self.draft[:]
        if preview and self.hover and self.hover!=pts[-1]:
            pts.append(self.hover)
        if self.tool=="rectangle" and len(pts)>=2:
            a,b=map(self.to_scene,pts[:2])
            pts=[pts[0],self.inverse(QPointF(a.x(),b.y())),pts[1],self.inverse(QPointF(b.x(),a.y()))]
        if self.tool=="circle" and len(pts)>=2:
            pts=circle(pts[0],GEOD.inv(*pts[0],*pts[1])[2])
        return make(self.tool,pts,t(*TOOLS[self.tool])+" "+str(len(self.records())+1))

    def finish(self,closed=False):
        if not self.tool or not self.draft:
            return
        r=self.shape()
        if self.tool in ("circle","rectangle","arrow","line") and len(self.draft)<2:
            self.status(t("Укажите вторую точку","Place the second point"))
            return
        if self.tool=="lasso":
            if len(self.draft)>=3:
                self.select_area(self.draft)
            self.cancel()
            return
        if closed and r["kind"]=="line":
            r["closed"]=True
        if self.tool=="text":
            text,ok=QInputDialog.getText(self.w,t("Надпись","Text"),t("Текст","Text"))
            if not ok or not text.strip():
                self.cancel()
                return
            r["name"]=text.strip()[:256]
        try:
            self.add(r)
        except ValueError as exc:
            self.invalid(exc)
            return
        self.cancel()

    def invalid(self,exc):
        self.status(str(exc))
        match=re.search(r"\[([^ ]+) ([^\]]+)\]",str(exc))
        if match:
            self.error=list(map(float,match.groups()))
        self.c.viewport().update()

    def hit(self,pos):
        for item in self.c.items(QRect(pos-QPoint(5,5),pos+QPoint(5,5))):
            key=item.data(2)
            if isinstance(key,str) and key in self.shapes:
                return key
        return None

    def handles(self,r,pos):
        pts=[self.screen(p) for p in vertices(r)]
        q=QPointF(pos)
        for i,p in enumerate(pts):
            if (p-q).manhattanLength()<=11:
                return i,None
        nearest=(9,None,None)
        for i,(a,b) in enumerate(zip(pts,pts[1:]+(pts[:1] if ring(r) else []))):
            ab=b-a
            t0=QPointF.dotProduct(q-a,ab)/max(.001,QPointF.dotProduct(ab,ab))
            if 0<t0<1:
                point=a+ab*t0
                d=(point-q).manhattanLength()
                if d<nearest[0]:
                    nearest=(d,i+1,self.geo(point.toPoint()))
        return None,nearest[1:] if nearest[1] else None

    def snapped(self,pos,modifiers):
        self.snap=None
        if not (modifiers & Qt.AltModifier) and self.actions["snap"].isChecked():
            pid=self.c.marker_at(pos)
            if pid:
                p=self.w._point_service.get_point(pid)
                if p:
                    self.snap=[p.longitude,p.latitude]
            if not self.snap:
                for item in self.c.items(QRect(pos-QPoint(10,10),pos+QPoint(10,10))):
                    key=item.data(2)
                    if isinstance(key,str) and key in self.shapes and not (self.drag and key==self.drag["key"]):
                        r=self.shapes[key][0]
                        for pt in r["coordinates"]:
                            if (self.screen(pt)-QPointF(pos)).manhattanLength()<11:
                                self.snap=list(pt)
                                break
                    if self.snap:
                        break
        if self.tool in ("route","polygon") and len(self.draft)>=3 and (self.screen(self.draft[0])-QPointF(pos)).manhattanLength()<13:
            self.snap=self.draft[0]
        return self.snap or self.geo(pos)

    def press(self,e,pos):
        self.error=None
        if self.tool:
            if e.button()==Qt.RightButton:
                self.finish() if self.draft else self.cancel()
                return True
            if e.button()!=Qt.LeftButton:
                return False
            pt=self.snapped(pos,e.modifiers())
            if self.tool in ("route","polygon") and len(self.draft)>=3 and pt==self.draft[0]:
                self.finish(True)
                return True
            if not self.draft or pt!=self.draft[-1]:
                self.draft.append(pt)
            if self.tool=="text" or (len(self.draft)==2 and self.tool in ("line","rectangle","arrow","circle")):
                self.finish()
            return True
        r=self.current()
        vertex=None
        if r and not r.get("locked") and self.shapes[r["id"]][1].isVisible():
            vertex,_=self.handles(r,pos)
        if vertex is None and self.c.marker_at(pos):
            self.choose([])
            return False
        key=r["id"] if vertex is not None else self.hit(pos)
        if not key:
            self.choose([])
            return False
        if e.modifiers() & Qt.ControlModifier and e.button()==Qt.LeftButton:
            self.choose([k for k in self.selection if k!=key] if key in self.selection else self.selection+[key])
            return True
        if key not in self.selection:
            self.choose([key])
        if e.button()==Qt.RightButton:
            self.context(pos,e.globalPosition().toPoint())
            return True
        r=self.shapes[key][0]
        if e.button()==Qt.LeftButton and not r.get("locked"):
            self.drag=dict(key=key,start=pos,pts=vertices(r),vertex=vertex,preview=None)
        return True

    def move(self,e,pos):
        if self.drag:
            d=self.drag
            if (pos-d["start"]).manhattanLength()<4 and not d["preview"]:
                return True
            pts=d["pts"][:]
            if d["vertex"] is None:
                delta=self.c.mapToScene(pos)-self.c.mapToScene(d["start"])
                pts=[self.inverse(self.to_scene(p)+delta) for p in pts]
            else:
                pts[d["vertex"]]=self.snapped(pos,e.modifiers())
            d["preview"]=dict(self.shapes[d["key"]][0],coordinates=pts)
            return True
        if not self.tool:
            return False
        if self.tool in ("free","lasso"):
            if self.draft and e.buttons() & Qt.LeftButton and (self.screen(self.draft[-1])-QPointF(pos)).manhattanLength()>=4:
                self.draft.append(self.geo(pos))
        else:
            self.hover=self.snapped(pos,e.modifiers())
        return True

    def release(self,e,pos):
        if self.drag:
            if (pos-self.drag["start"]).manhattanLength()>=4:
                self.move(e,pos)
            d=self.drag
            self.drag=self.snap=None
            if d["preview"]:
                try:
                    self.commit({d["key"]:d["preview"]})
                except ValueError as exc:
                    self.invalid(exc)
            return True
        if self.tool in ("free","lasso") and self.draft:
            self.finish()
            if self.tool:
                self.cancel()
            return True
        return bool(self.tool)

    def eventFilter(self,obj,e):
        import shiboken6
        if not shiboken6.isValid(self.c) or not shiboken6.isValid(self.w):
            return False
        typ=e.type()
        if typ==QEvent.Resize and obj is self.c.viewport():
            self.place()
        if typ in (QEvent.KeyPress,QEvent.ShortcutOverride):
            k=e.key()
            ctrl=e.modifiers() & Qt.ControlModifier
            callback=None
            if k==Qt.Key_Escape and (self.tool or self.selection or self.drag):
                callback=self.cancel if self.tool or self.drag else lambda:self.choose([])
            elif self.tool and k in (Qt.Key_Enter,Qt.Key_Return):
                callback=self.finish
            elif self.tool and k==Qt.Key_Backspace:
                callback=lambda:self.draft.pop() if self.draft else None
            elif self.selection and k==Qt.Key_Delete:
                callback=self.remove
            elif ctrl and k==Qt.Key_C and (self.selection or self.w.points_panel.selected_point_ids()):
                callback=self.copy
            elif ctrl and k==Qt.Key_V and self.clip:
                callback=self.paste
            if callback:
                e.accept()
                if typ==QEvent.KeyPress:
                    callback()
                    self.c.viewport().update()
                return True
        if obj is not self.c.viewport() or not self.w.map_controller.active_profile:
            return False
        if typ not in (QEvent.MouseButtonPress,QEvent.MouseButtonRelease,QEvent.MouseMove,QEvent.MouseButtonDblClick):
            return False
        if typ==QEvent.MouseButtonRelease and self.suppress_release:
            self.suppress_release=False
            return True
        if self.c.interaction_mode!="navigation" or e.buttons() & Qt.MiddleButton or e.button()==Qt.MiddleButton:
            return False
        if self.c._is_dragging_point or (e.modifiers() & Qt.ShiftModifier and not self.tool and not self.drag):
            return False
        pos=e.position().toPoint()
        try:
            if typ==QEvent.MouseButtonDblClick:
                self.drag=None
                if self.tool:
                    self.finish()
                elif self.hit(pos) and not self.c.marker_at(pos):
                    self.choose([self.hit(pos)])
                    self.edit()
                else:
                    return False
                self.suppress_release=True
                return True
            if typ==QEvent.MouseButtonPress:
                self.suppress_release=False
                handled=self.press(e,pos)
                if handled:
                    self.c.setFocus()
                    self.suppress_release=not self.drag and self.tool not in ("free","lasso")
            elif typ==QEvent.MouseButtonRelease:
                handled=self.release(e,pos)
            else:
                handled=self.move(e,pos)
            if handled:
                self.c.viewport().update()
            return handled
        except (ValueError,OverflowError,pyproj.exceptions.ProjError) as err:
            self.cancel()
            self.status(str(err))
            return True

    def paint(self,p):
        if not self.w.map_controller.active_profile:
            return
        p.save()
        p.resetTransform()
        try:
            p.setRenderHint(QPainter.Antialiasing)
            if self.actions["north"].isChecked() and not self.clean:
                x,y=self.c.viewport().width()-32,129
                p.setPen(QPen(QColor("#c1d5d4"),1))
                p.setBrush(QColor(255,255,255,235))
                p.drawEllipse(QPointF(x,y),18,18)
                p.setPen(QColor("#16455a"))
                p.setFont(QFont("Segoe UI",8,QFont.Bold))
                p.drawText(QRect(x-9,y-17,18,14),Qt.AlignCenter,"N")
                p.setBrush(QColor("#087f78"))
                p.drawPolygon(QPolygonF([QPointF(x,y-2),QPointF(x+6,y+11),QPointF(x,y+8),QPointF(x-6,y+11)]))
            if self.clean:
                return
            preview=self.drag and self.drag["preview"]
            if self.tool and self.draft:
                preview=self.shape(True)
            for r in ([preview] if preview else self.selected()):
                if not preview and not self.shapes[r["id"]][1].isVisible():
                    continue
                pts=[self.screen(x) for x in vertices(r)]
                if not pts:
                    continue
                p.setPen(QPen(QColor("#057975"),2,Qt.DashLine))
                p.setBrush(QColor(0,158,142,40) if ring(r) or self.tool=="lasso" else Qt.NoBrush)
                if ring(r) or self.tool=="lasso":
                    p.drawPolygon(QPolygonF(pts))
                else:
                    p.drawPolyline(QPolygonF(pts))
                p.setPen(QPen(QColor("#00796f"),1.7))
                p.setBrush(Qt.white)
                for q in pts[::max(1,len(pts)//500)]:
                    p.drawEllipse(q,4,4)
                if preview and len(pts)>1:
                    self.badge(p,pts[-1],summary(r,self.unit))
                    if self.tool in ("line","route","arrow","polygon"):
                        self.segments(p,r,pts)
            if self.snap or self.error:
                p.setPen(QPen(QColor("#dc423d" if self.error else "#ff9f3c"),3))
                p.setBrush(Qt.NoBrush)
                p.drawEllipse(self.screen(self.error or self.snap),9,9)
            if self.c._measure_points:
                pts=[self.c.viewportTransform().map(QPointF(*x)) for x in self.c._measure_points]
                if len(pts)>=3:
                    p.setPen(QPen(QColor("#087f78"),2))
                    p.setBrush(Qt.NoBrush)
                    p.drawEllipse(pts[0],9,9)
                if len(pts)>1:
                    self.segments(p,make("route",[self.inverse(QPointF(*pt)) for pt in self.c._measure_points],""),pts)
        except (ValueError,IndexError,pyproj.exceptions.ProjError):
            pass
        finally:
            p.restore()

    def segments(self,p,r,pts):
        for i in range(max(1,len(pts)-40),len(pts)):
            if (pts[i]-pts[i-1]).manhattanLength()>85:
                az,_,d=GEOD.inv(*r["coordinates"][i-1],*r["coordinates"][i])
                self.badge(p,(pts[i]+pts[i-1])*.5,f"{distance(d)}  {az%360:.1f}°")

    def badge(self,p,pos,text):
        p.setFont(QFont("Segoe UI",9))
        box=QRectF(pos.x()+9,pos.y()+8,p.fontMetrics().horizontalAdvance(text)+16,23)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#13394b"))
        p.drawRoundedRect(box,5,5)
        p.setPen(Qt.white)
        p.drawText(box,Qt.AlignCenter,text)
