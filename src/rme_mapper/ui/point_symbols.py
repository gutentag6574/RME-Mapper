"""Store small rasterized icons inside point styles so projects are portable."""
from __future__ import annotations

import base64
from dataclasses import replace
from functools import lru_cache
import json
from pathlib import Path
import math
from PySide6.QtCore import QBuffer,QByteArray,QIODevice,Qt,QSize,QPointF,QRectF
from PySide6.QtGui import QPixmap,QPainter,QPen,QColor,QPolygonF,QIcon,QImageReader,QBrush,QTransform
from PySide6.QtWidgets import (QDialog,QFormLayout,QPushButton,QComboBox,QVBoxLayout,QLabel,QHBoxLayout,
    QFileDialog,QInputDialog,QMessageBox)
from .drawing_forms import buttons,Color,spin,t
from .point_tools import selected,apply_group

def encode(pixmap):
    data=QByteArray()
    buf=QBuffer(data)
    buf.open(QIODevice.WriteOnly)
    if not pixmap.save(buf,"PNG"):
        raise ValueError("PNG")
    return "png:"+base64.b64encode(bytes(data)).decode("ascii")


@lru_cache(maxsize=128)
def pixmap(symbol):
    px=QPixmap()
    try:
        raw=base64.b64decode(symbol[4:65540],validate=True)
        if raw[:8]==b"\x89PNG\r\n\x1a\n" and max(int.from_bytes(raw[i:i+4],"big") for i in [16,20])<=128:
            px.loadFromData(raw,"PNG")
    except ValueError:
        pass
    return px


def decorate(item,point):
    if not point.symbol.startswith("png:"):
        if item.data(3):
            item.setOpacity(1.)
            item.setData(3,None)
        return
    px=pixmap(point.symbol)
    if not px.isNull():
        item.setData(3,True)
        item.setPen(QPen(Qt.NoPen))
        brush=QBrush(px)
        size=point.size
        transform=QTransform.fromTranslate(-size/2,-size/2)
        transform.scale(size/px.width(),size/px.height())
        brush.setTransform(transform)
        item.setBrush(brush)
        item.setOpacity(point.opacity/100)


def load_icon(path):
    if Path(path).stat().st_size>4*1024*1024:
        raise ValueError(t("Максимум 4 МБ","Maximum 4 MB"))
    px=QPixmap(96,96)
    px.fill(Qt.transparent)
    if Path(path).suffix.lower()==".svg":
        from PySide6.QtSvg import QSvgRenderer
        raw=Path(path).read_bytes()
        if any(tag in raw.lower() for tag in [b"<!entity",b"<!doctype",b"<image",b"href=",b"<script"]):
            raise ValueError(t("Выберите автономный SVG без внешних ссылок","Choose a self-contained SVG"))
        renderer=QSvgRenderer(raw)
        if not renderer.isValid():
            raise ValueError("SVG")
        painter=QPainter(px)
        renderer.render(painter)
        painter.end()
    else:
        reader=QImageReader(path,"png".encode())
        size=reader.size()
        if not size.isValid() or max(size.width(),size.height())>4096:
            raise ValueError("PNG ≤ 4096 × 4096")
        size.scale(96,96,Qt.KeepAspectRatio)
        reader.setScaledSize(size)
        img=reader.read()
        if img.isNull():
            raise ValueError("PNG")
        painter=QPainter(px)
        painter.drawImage((96-size.width())//2,(96-size.height())//2,img)
        painter.end()
    return encode(px)


def built_in(i):
    px=QPixmap(96,96)
    px.fill(Qt.transparent)
    p=QPainter(px)
    p.setRenderHint(QPainter.Antialiasing)
    p.scale(4,4)
    p.setPen(QPen(Qt.white,1.3,Qt.SolidLine,Qt.RoundCap,Qt.RoundJoin))
    p.setBrush(QColor(["#dc5434","#0b8277","#387cc6","#d58b23","#7a50a4","#b43a51"][i]))
    if i==0:
        p.drawPolygon(QPolygonF([QPointF(5,12),QPointF(19,12),QPointF(12,23)]))
        p.drawEllipse(4,1,16,16)
        p.setBrush(Qt.white)
        p.drawEllipse(9,6,6,6)
    elif i==1:
        p.drawPolygon(QPolygonF([QPointF(12,1),QPointF(23,12),QPointF(12,23),QPointF(1,12)]))
    elif i==2:
        p.drawRoundedRect(2,2,20,20,4,4)
        p.setPen(QPen(Qt.white,3))
        p.drawLine(6,12,18,12)
        p.drawLine(12,6,12,18)
    elif i==3:
        p.drawPolygon(QPolygonF([QPointF(12+(11 if j%2==0 else 5)*math.sin(j*math.pi/5),
            12-(11 if j%2==0 else 5)*math.cos(j*math.pi/5)) for j in range(10)]))
    elif i==4:
        p.drawEllipse(2,2,20,20)
        p.drawEllipse(6,6,12,12)
        p.drawLine(12,0,12,24)
        p.drawLine(0,12,24,12)
    else:
        p.drawPolygon(QPolygonF([QPointF(3,2),QPointF(22,2),QPointF(18,8),QPointF(22,14),QPointF(3,14)]))
        p.setPen(QPen(QColor("#263848"),2))
        p.drawLine(3,2,3,22)
    p.end()
    return encode(px)


def choose_symbol(w):
    pts=selected(w)
    if not pts or any(p.locked for p in pts):
        QMessageBox.information(w,t("Значки","Symbols"),t("Выберите незаблокированные точки","Select unlocked points"))
        return
    dlg=QDialog(w)
    title=t("Значки и стили","Symbols and styles")
    dlg.setWindowTitle(title)
    layout=QVBoxLayout(dlg)
    form=QFormLayout()
    layout.addLayout(form)
    combo=QComboBox()
    combo.setIconSize(QSize(26,26))
    for label,key in [(t("Круг","Circle"),"circle"),(t("Квадрат","Square"),"square"),(t("Треугольник","Triangle"),"triangle")]:
        combo.addItem(label,key)
    def insert(label,key):
        if combo.findData(key)<0:
            combo.addItem(QIcon(pixmap(key)),label,key)
        combo.setCurrentIndex(combo.findData(key))
    for i,pair in enumerate([("Метка","Pin"),("Ромб","Diamond"),("Крест","Cross"),("Звезда","Star"),("Цель","Target"),("Флаг","Flag")]):
        insert(t(*pair),built_in(i))
    first=pts[0]
    insert(t("Свой значок","Custom"),first.symbol)
    size=spin(4,50,round(first.size))
    color=Color(QColor(first.red,first.green,first.blue).name())
    form.addRow(t("Символ","Symbol"),combo)
    form.addRow(t("Размер","Size"),size)
    form.addRow(t("Цвет простых фигур","Basic shape color"),color)
    saved=json.loads(w._settings_service._get_str("drawing/markers","{}"))
    favorites=QComboBox()
    favorites.addItem(t("Выбрать стиль","Select style"))
    favorites.addItems(list(saved))
    def select(i):
        if i:
            k,s,c=saved[favorites.itemText(i)]
            insert(favorites.itemText(i),k)
            size.setValue(s)
            color.set_color(c)
    favorites.activated.connect(select)
    save=QPushButton(t("В избранное","Save favorite"))
    def favorite():
        key,ok=QInputDialog.getText(dlg,title,t("Название","Name"))
        if ok and key.strip():
            if key not in saved:
                favorites.addItem(key)
            saved[key]=[combo.currentData(),size.value(),color.text()]
            w._settings_service._set_str("drawing/markers",json.dumps(saved))
    save.clicked.connect(favorite)
    form.addRow(favorites,save)
    load=QPushButton(t("Загрузить PNG или SVG…","Load PNG or SVG…"))
    def open_file():
        path,_=QFileDialog.getOpenFileName(dlg,title,"","PNG / SVG (*.png *.svg)")
        if path:
            try:
                insert(Path(path).name,load_icon(path))
                size.setValue(max(24,size.value()))
            except (OSError,ValueError) as err:
                QMessageBox.warning(dlg,title,str(err))
    load.clicked.connect(open_file)
    layout.addWidget(load)
    buttons(dlg,layout)
    if dlg.exec():
        c=QColor(color.text())
        after=[replace(p,symbol=combo.currentData(),size=size.value(),red=c.red(),green=c.green(),blue=c.blue()) for p in pts]
        apply_group(w,pts,after,title)
