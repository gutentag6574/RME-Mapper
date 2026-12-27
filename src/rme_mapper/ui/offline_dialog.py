"""Download an explicitly permitted current map view using the normal Qt loader."""
from __future__ import annotations

import shutil
import sqlite3

from PySide6.QtCore import QRectF, QTimer
from PySide6.QtWidgets import (QCheckBox, QDialog, QFormLayout, QHBoxLayout, QLabel, QLineEdit,
                               QListWidget, QMessageBox, QPushButton, QProgressBar, QSpinBox, QVBoxLayout)
from rme_mapper.services.offline_maps import area_ranges, tile_count, tiles, permitted_source
from rme_mapper.services.tile_loader import TileLoader
from rme_mapper.ui.attachments import words as t, error_box


class OfflineDialog(QDialog):
    def __init__(self, window):
        super().__init__(window)
        self.setWindowTitle(t("Участки без интернета", "Offline areas"))
        self.resize(550, 510)
        self.canvas = window.map_canvas
        self.manager = self.canvas._online_tile_manager
        self.provider = self.manager.provider
        self.store = self.manager.areas
        rect = self.canvas.mapToScene(self.canvas.viewport().rect()).boundingRect().intersected(self.canvas.sceneRect())
        self.bounds = (rect.left(), -rect.bottom(), rect.right(), -rect.top())
        self.active = None
        self.loader = None
        layout = QVBoxLayout(self)
        form = QFormLayout()
        layout.addLayout(form)
        self.name = QLineEdit(t("Участок карты", "Map area"))
        self.name.setMaxLength(100)
        form.addRow(t("Видимая область", "Current view"), self.name)
        levels = QHBoxLayout()
        self.low, self.high = QSpinBox(), QSpinBox()
        for spin, delta in ((self.low,0), (self.high,1)):
            spin.setRange(self.provider.min_zoom, self.provider.max_zoom)
            spin.setValue(self.manager.current_zoom+delta)
            levels.addWidget(spin)
        form.addRow(t("Масштабы", "Zoom levels"), levels)
        self.stats = QLabel()
        self.stats.setWordWrap(True)
        layout.addWidget(self.stats)
        self.permission = QCheckBox(t("Источник разрешает загрузку карт для работы без сети",
                                      "This source allows downloading maps for offline use"))
        layout.addWidget(self.permission)
        self.start = QPushButton(t("Сохранить видимую область", "Save visible area"))
        self.start.clicked.connect(self.create)
        layout.addWidget(self.start)
        self.entries = QListWidget()
        layout.addWidget(self.entries)
        self.progress = QProgressBar()
        self.progress.hide()
        layout.addWidget(self.progress)
        self.message = QLabel()
        self.message.setWordWrap(True)
        layout.addWidget(self.message)
        row = QHBoxLayout()
        layout.addLayout(row)
        self.controls = []
        for label, fn in [(t("Продолжить", "Resume"), self.resume), (t("Пауза", "Pause"), self.pause),
                          (t("К участку", "Show area"), self.focus_area), (t("Удалить", "Remove"), self.remove)]:
            btn = QPushButton(label)
            btn.clicked.connect(fn)
            row.addWidget(btn)
            self.controls.append(btn)
        self.entries.currentRowChanged.connect(self.update_state)
        for signal in (self.permission.toggled, self.low.valueChanged, self.high.valueChanged, self.name.textChanged):
            signal.connect(self.update_state)
        self.reload()

    def reload(self):
        self.entries.clear()
        self.records = self.store.areas()
        for i,name,bounds,lo,hi in self.records:
            total = tile_count(area_ranges(bounds,lo,hi))
            self.entries.addItem(f"{name}     z{lo}–{hi}     {len(self.store.saved(i))} / {total}")
        self.entries.setCurrentRow(0 if self.records else -1)
        self.update_state()

    def update_state(self, *_):
        idle = self.active is None
        selected = self.entries.currentRow() >= 0
        count = tile_count(area_ranges(self.bounds,self.low.value(),self.high.value()))
        free = shutil.disk_usage(self.store.path.parent).free
        self.stats.setText(t("Фрагментов", "Tiles") + f": {count}    ≈ {count*0.06:.1f} MB    "
            + t("Свободно", "Available") + f": {free/1048576:.0f} MB\n"
            + t("До 10 000 фрагментов за один раз. Область выбирается на карте до открытия окна.",
                "Up to 10,000 tiles per area. Set the view on the map before opening this window."))
        allowed = self.permission.isChecked() and permitted_source(self.provider)
        self.start.setEnabled(idle and allowed and bool(self.name.text().strip()) and
                              0 < count <= 10000 and count*65536 < free)
        for btn, enabled in zip(self.controls, (idle and selected and allowed, not idle,
                                                idle and selected, idle and selected)):
            btn.setEnabled(enabled)
        for obj in (self.low,self.high,self.entries,self.permission,self.name):
            obj.setEnabled(idle)

    def create(self):
        if not self.start.isEnabled():
            return
        self.store.add(self.name.text().strip(), self.bounds,self.low.value(),self.high.value())
        self.reload()
        self.resume()

    def resume(self):
        if not self.controls[0].isEnabled():
            return
        i,name,bounds,lo,hi = self.records[self.entries.currentRow()]
        self.active = i
        ranges = area_ranges(bounds, lo, hi)
        done = self.store.saved(i)
        self.remaining = iter(k for k in tiles(ranges) if k not in done)
        self.progress.show()
        self.progress.setRange(0, tile_count(ranges))
        self.progress.setValue(len(done))
        self.loader = TileLoader(parent=self, max_concurrency=1)
        self.loader.tile_loaded.connect(self.received)
        self.loader.tile_failed.connect(self.failed)
        self.message.setText(name)
        self.update_state()
        self.fetch()

    def fetch(self):
        if self.active is None:
            return
        self.key = next(self.remaining, None)
        if self.key is None:
            self.pause()
            self.message.setText(t("Участок сохранён", "Area saved"))
            return
        try:
            url = self.provider.build_tile_url(*self.key, api_key=self.manager.api_key)
            self.loader.request_tile(self.provider.id,*self.key,url)
        except (ValueError, RuntimeError) as exc:
            self.pause()
            error_box(self, t("Проверьте источник", "Check source"), exc)

    def received(self, provider,z,x,y,data):
        if self.active is None or self.key != (z,x,y):
            return
        try:
            self.store.put(self.active,self.key,data)
        except sqlite3.Error as exc:
            self.pause()
            error_box(self,t("Ошибка записи", "Write failed"),exc)
            return
        self.progress.setValue(self.progress.value()+1)
        QTimer.singleShot(60, self.loader, self.fetch)

    def failed(self, *_):
        if self.active is not None:
            self.pause()
            self.message.setText(t("Загрузка остановлена. Проверьте сеть и доступ к картам, затем продолжите.",
                                   "Download paused. Check network and map access, then resume."))

    def pause(self):
        self.active = None
        if self.loader:
            self.loader.clear_all()
            self.loader.deleteLater()
            self.loader = None
        self.reload()

    def focus_area(self):
        _,_,(x1,y1,x2,y2),_,_ = self.records[self.entries.currentRow()]
        self.canvas.zoom_to_extent(QRectF(x1,-y2,x2-x1,y2-y1), margin_ratio=0)
        self.accept()

    def remove(self):
        if QMessageBox.question(self,self.windowTitle(),t("Удалить участок с диска?", "Delete area from disk?"),
                QMessageBox.Yes | QMessageBox.No, QMessageBox.No) == QMessageBox.Yes:
            self.store.remove(self.records[self.entries.currentRow()][0])
            self.reload()

    def done(self, result):
        self.pause()
        super().done(result)
