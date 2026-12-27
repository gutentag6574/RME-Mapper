"""Viewport-relative raster swipe and map overview."""
from __future__ import annotations

from itertools import islice
from PySide6.QtCore import QEvent, QRectF, Qt, QTimer
from PySide6.QtGui import QPainter, QColor, QPen, QShortcut
from PySide6.QtWidgets import QGraphicsPixmapItem, QWidget, QPushButton, QHBoxLayout
from rme_mapper.ui.attachments import words


class SwipeRaster(QGraphicsPixmapItem):
    divider = None

    def paint(self, painter, option, widget=None):
        bar = self.divider
        if bar is None:
            super().paint(painter, option, widget)
            return
        painter.save()
        # Clip in viewport coordinates, including when a raster is rotated.
        transform = painter.worldTransform()
        painter.resetTransform()
        x = bar.x() + bar.width() / 2
        w = bar.parentWidget().width()
        painter.setClipRect(QRectF(0 if bar.flip else x, 0, x if bar.flip else w-x,
                                  bar.height()), Qt.IntersectClip)
        painter.setWorldTransform(transform)
        super().paint(painter, option, widget)
        painter.restore()


class Divider(QWidget):
    def __init__(self, canvas):
        super().__init__(canvas.viewport())
        self.canvas = canvas
        self.fraction = 0.5
        self.flip = False
        self.setCursor(Qt.SplitHCursor)
        self.hide()
        canvas.viewport().installEventFilter(self)

    def eventFilter(self, obj, event):
        if event.type() == QEvent.Resize:
            self.place()
        return False

    def place(self):
        view = self.parentWidget()
        self.setGeometry(round(view.width()*self.fraction)-10, 0, 20, view.height())
        self.raise_()
        view.update()

    def mouseMoveEvent(self, event):
        if event.buttons() & Qt.LeftButton:
            x = self.x() + event.position().x()
            self.fraction = min(.995, max(.005, x/max(1, self.parentWidget().width())))
            self.place()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(QPen(QColor("#14384b"), 4))
        p.drawLine(10, 0, 10, self.height())
        p.setPen(QPen(QColor("white"), 2))
        p.drawLine(10, 0, 10, self.height())
        p.setBrush(QColor("#00796f"))
        p.drawRoundedRect(1, self.height()//2-24, 18, 48, 9, 9)
        for x in (8, 12):
            p.drawLine(x, self.height()//2-6, x, self.height()//2+6)
        p.end()


def setup_compare(panel, layout):
    row = QHBoxLayout()
    panel.compare = QPushButton()
    panel.compare.setCheckable(True)
    panel.swap = QPushButton()
    panel.swap.setMinimumWidth(64)
    panel.swap.hide()
    row.addWidget(panel.compare)
    row.addWidget(panel.swap)
    layout.addLayout(row)
    panel.divider = Divider(panel.window.map_canvas)
    panel.compare.toggled.connect(lambda enabled: compare(panel, enabled))
    panel.swap.clicked.connect(lambda: swap(panel))
    panel.escape = QShortcut(Qt.Key_Escape, panel.window)
    panel.escape.setEnabled(False)
    panel.escape.activated.connect(lambda: panel.compare.setChecked(False))
    translate_compare(panel)


def translate_compare(panel):
    panel.compare.setText(words("Завершить", "Finish") if panel.compare.isChecked()
                          else words("Сравнить с картой", "Compare with map"))
    panel.swap.setText(words("Сменить", "Swap"))
    panel.swap.setToolTip(words("Поменять стороны", "Swap sides"))


def swap(panel):
    panel.divider.flip = not panel.divider.flip
    panel.window.map_canvas.viewport().update()


def compare(panel, enabled):
    import shiboken6
    index = panel.list.currentRow()
    if enabled and not 0 <= index < len(panel.items):
        panel.compare.setChecked(False)
        return
    if enabled:
        panel.window.map_canvas.set_interaction_mode("navigation")
    for i, (item, record) in enumerate(zip(panel.items, panel.records)):
        if not shiboken6.isValid(item):
            continue
        item.divider = panel.divider if enabled and i == index else None
        item.setVisible(i == index if enabled else record.get("visible", True))
        item.setOpacity(1 if enabled else record.get("opacity", 1))
        item.update()
    for control in (panel.list, panel.add_button, panel.opacity, panel.remove_button, panel.up, panel.down):
        control.setDisabled(enabled)
    if not enabled:
        panel.select(index)
    panel.escape.setEnabled(enabled)
    panel.swap.setVisible(enabled)
    panel.divider.setVisible(enabled)
    panel.divider.place()
    translate_compare(panel)


class Overview(QWidget):
    def __init__(self, canvas):
        super().__init__(canvas.viewport())
        self.canvas = canvas
        self.setFixedSize(180, 122)
        self.setCursor(Qt.CrossCursor)
        self.hide()
        self.timer = QTimer(self, interval=190)
        self.timer.timeout.connect(self.refresh)
        self.bounds = QRectF()
        self.box = QRectF()

    def enable(self, active):
        if active:
            self.timer.start()
            self.refresh()
        else:
            self.timer.stop()
            self.hide()

    def refresh(self):
        c = self.canvas
        self.bounds = c.sceneRect()
        self.setVisible(not self.bounds.isEmpty() and not c.empty_overlay.isVisible() and not getattr(getattr(c,"editor",None),"clean",False))
        self.move(12, max(10, c.viewport().height()-self.height()-16))
        self.update()

    def paintEvent(self, event):
        if self.bounds.isEmpty():
            return
        c = self.canvas
        p = QPainter(self)
        p.fillRect(self.rect(), QColor("#142f41"))
        scale = min((self.width()-8)/self.bounds.width(), (self.height()-8)/self.bounds.height())
        self.box = QRectF(0, 0, self.bounds.width()*scale, self.bounds.height()*scale)
        self.box.moveCenter(QRectF(self.rect()).center())
        p.setClipRect(self.box)
        p.fillRect(self.box, QColor("#c1dbd6"))
        def project(r):
            return QRectF(self.box.x()+(r.x()-self.bounds.x())*scale,
                          self.box.y()+(r.y()-self.bounds.y())*scale,r.width()*scale,r.height()*scale)
        if c._raster_item is not None and hasattr(c, "overview_image"):
            pix, bounds = c.overview_image
            p.drawPixmap(project(bounds), pix, QRectF(pix.rect()))
        p.setPen(QPen(QColor("#006158"), 2))
        for item in islice(c._user_point_items.values(), 1500):
            if item.isVisible():
                pos = item.scenePos()
                p.drawPoint(project(QRectF(pos,pos)).topLeft())
        visible = project(c.mapToScene(c.viewport().rect()).boundingRect())
        p.setBrush(QColor(246, 165, 34, 50))
        p.setPen(QPen(QColor("#c04c00"), 2))
        if visible.width() < 5 or visible.height() < 5:
            p.drawEllipse(visible.center(), 3, 3)
        else:
            p.drawRect(visible.intersected(self.box))
        p.end()

    def mousePressEvent(self, event):
        pos = event.position()
        if self.box.contains(pos):
            self.canvas.centerOn(self.bounds.x()+(pos.x()-self.box.x())*self.bounds.width()/self.box.width(),
                                 self.bounds.y()+(pos.y()-self.box.y())*self.bounds.height()/self.box.height())
            self.update()
