"""Additional georeferenced rasters, in the active map CRS, below user objects."""
from __future__ import annotations
from copy import deepcopy
from pathlib import Path
import math
import pyproj
from PySide6.QtCore import Qt, QRectF
from PySide6.QtGui import QPixmap, QTransform
from PySide6.QtWidgets import QWidget, QVBoxLayout, QHBoxLayout, QListWidget, QPushButton, QSlider, QLabel, QFileDialog, QDialog, QGraphicsPixmapItem, QMessageBox

from rme_mapper.i18n import tr
from rme_mapper.services.georeference_service import GeoreferenceService


from rme_mapper.ui.map_views import setup_compare, translate_compare, SwipeRaster


class RasterOverlays(QWidget):
    def __init__(self, window):
        super().__init__(window)
        self.window = window
        self.records = []
        self.missing_records = []
        self.items = []
        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 12, 10, 10)
        layout.setSpacing(8)
        self.add_button = QPushButton(tr("ux.raster_add"))
        self.add_button.setObjectName("primaryAccentBtn")
        self.add_button.clicked.connect(self.add_image)
        layout.addWidget(self.add_button)
        self.hint = QLabel()
        self.hint.setObjectName("overlayHint")
        self.hint.setWordWrap(True)
        self.hint.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self.hint, 1)
        self.list = QListWidget()
        self.list.setObjectName("overlayList")
        self.list.setMinimumHeight(44)
        layout.addWidget(self.list, 1)
        self.controls = QWidget()
        controls_layout = QVBoxLayout(self.controls)
        controls_layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.controls)
        self.zoom_button = QPushButton(tr("ux.raster_zoom"))
        controls_layout.addWidget(self.zoom_button)
        setup_compare(self, controls_layout)
        self.zoom_button.clicked.connect(self.zoom_selected)
        self.list.itemDoubleClicked.connect(lambda _: self.zoom_selected())
        self.opacity_label = QLabel(tr("ux.raster_opacity"))
        controls_layout.addWidget(self.opacity_label)
        self.opacity = QSlider(Qt.Orientation.Horizontal)
        self.opacity.setRange(0, 100)
        self.opacity.setValue(100)
        self.opacity.setEnabled(False)
        controls_layout.addWidget(self.opacity)
        row = QHBoxLayout()
        self.up = QPushButton(tr("ux.raster_up"))
        self.down = QPushButton(tr("ux.raster_down"))
        self.remove_button = QPushButton(tr("ux.raster_remove"))
        for button in (self.up, self.down, self.remove_button):
            row.addWidget(button)
            button.setEnabled(False)
        controls_layout.addLayout(row)
        self.up.clicked.connect(lambda: self.move(-1))
        self.down.clicked.connect(lambda: self.move(1))
        self.remove_button.clicked.connect(self.remove_selected)
        self.opacity.valueChanged.connect(self.set_opacity)
        self.list.currentRowChanged.connect(self.select)
        self.list.itemChanged.connect(self.set_visibility)
        self.update_state()

    def update_state(self):
        active = self.window.map_controller.active_profile is not None
        self.add_button.setEnabled(active)
        hint = "ux.raster_drop" if self.window.map_canvas.is_online_map_active() else "ux.raster_hint"
        self.hint.setText(tr(hint if active else "ux.raster_no_map"))
        self.hint.setVisible(not self.records)
        self.list.setVisible(bool(self.records))
        self.controls.setVisible(bool(self.records))

    def retranslate_ui(self):
        translate_compare(self)
        for widget, key in (
            (self.add_button, "raster_add"), (self.zoom_button, "raster_zoom"),
            (self.up, "raster_up"), (self.down, "raster_down"), (self.remove_button, "raster_remove"),
        ):
            widget.setText(tr(f"ux.{key}"))
        self.update_state()
        self.update_opacity_label()

    def clear(self):
        self.compare.setChecked(False)
        import shiboken6
        for item in self.items:
            if shiboken6.isValid(item) and item.scene():
                item.scene().removeItem(item)
        self.items.clear()
        self.records.clear()
        self.missing_records.clear()
        self.list.clear()
        self.update_state()

    def restore(self):
        profile = self.window.map_controller.active_profile
        records = deepcopy(getattr(profile, "raster_overlays", [])) if profile else []
        self.clear()
        failures = []
        for record in reversed(records):
            try:
                self.add_record(record, modified=False)
            except Exception as error:
                self.missing_records.append(record)
                failures.append(f"{record.get('path', '')}: {error}")
        # Preserve missing entries so a save never silently drops references.
        if profile:
            profile.raster_overlays = records
            if profile.source_type == "online_xyz":
                bounds = QRectF()
                for item in self.items:
                    if item.isVisible() and item.opacity() > 0:
                        bounds = bounds.united(item.sceneBoundingRect())
                if bounds.isValid():
                    self.window.map_canvas.zoom_to_extent(bounds)
        if failures:
            from rme_mapper.ui.attachments import error_box, words
            error_box(self.window, words("Не все карты загружены. Откройте «Инструменты» → «Проверить проект».",
                                         "Some overlays did not load. Use Tools → Check project."), "\n".join(failures))

    def add_image(self):
        if self.window.map_controller.active_profile is None:
            QMessageBox.information(self.window, tr("dialog.no_map_title"), tr("dialog.no_map_text"))
            return
        folder = self.window._settings_service.get_last_map_directory(check_exists=True)
        selected, _ = QFileDialog.getOpenFileName(self.window, tr("ux.raster_add"), str(folder or ""), tr("dialog.georef.file_filter"))
        if selected:
            self.add_file(Path(selected))

    def add_file(self, path: Path, *, review=False):
        """Use embedded/sidecar metadata when complete. Never assume the map CRS."""
        from rme_mapper.ui.georeference_dialog import GeoreferenceDialog
        if self.window.map_controller.active_profile is None:
            return
        try:
            binding = None if review else GeoreferenceService.read_image_binding(path)
            if binding and binding["crs"]:
                image, crs, affine = binding["image_path"], binding["crs"], binding["affine"]
            else:
                dialog = GeoreferenceDialog(path, parent=self.window)
                try:
                    if not dialog.image_loaded or dialog.exec() != QDialog.DialogCode.Accepted:
                        return
                    image, crs, affine = dialog.image_path, dialog.get_crs(), dialog.get_affine_transform()
                finally:
                    dialog.deleteLater()
            self.add_record({"path": str(image), "crs": crs, "affine": list(affine),
                             "opacity": 0.8 if self.window.map_canvas.is_online_map_active() else 1.0,
                             "visible": True})
            self.window.navigation_tabs.setCurrentWidget(self)
            self.window._settings_service.set_last_map_directory(str(image))
        except Exception as error:
            QMessageBox.critical(self.window, tr("dialog.error_title"), str(error))

    def zoom_selected(self):
        index = self.list.currentRow()
        if 0 <= index < len(self.items):
            self.window.map_canvas.zoom_to_extent(self.items[index].sceneBoundingRect())

    def add_record(self, record, modified=True):
        self.compare.setChecked(False)
        record = deepcopy(record)
        canvas = self.window.map_canvas
        same_crs = pyproj.CRS(record["crs"]).equals(pyproj.CRS(canvas.active_crs), ignore_axis_order=True)
        affine = record["affine"]
        if len(affine) != 6 or not all(math.isfinite(float(v)) for v in affine):
            raise ValueError(tr("err.georef.degenerate_transform"))
        a, b, c, d, e, f = map(float, affine)
        determinant = a * e - b * d
        if not math.isfinite(determinant) or determinant == 0:
            raise ValueError(tr("err.georef.degenerate_transform"))
        record["affine"] = affine = [a, b, c, d, e, f]
        opacity = float(record.get("opacity", 1))
        if not math.isfinite(opacity) or not 0 <= opacity <= 1:
            raise ValueError(tr("ux.raster_opacity_error"))
        record["opacity"] = opacity
        raw_path = Path(record["path"])
        resolved_path = raw_path
        profile = self.window.map_controller.active_profile
        if not raw_path.is_absolute() and profile and profile.base_dir:
            resolved_path = profile.base_dir / raw_path
        image, (width, height) = GeoreferenceService.load_overlay_image(resolved_path, 4096)
        if not same_crs:
            from rme_mapper.services.raster_warp_service import warp_image
            image, warped_affine = warp_image(image, (width, height), affine, record["crs"], canvas.active_crs)
            width, height = image.width(), image.height()
            a, b, c, d, e, f = warped_affine
        item = SwipeRaster(QPixmap.fromImage(image))
        sx, sy = width / image.width(), height / image.height()
        item.setTransform(QTransform(a*sx, -d*sx, b*sy, -e*sy, c, -f))
        item.setTransformationMode(Qt.TransformationMode.SmoothTransformation)
        item.setOpacity(opacity)
        item.setVisible(bool(record.get("visible", True)))
        if canvas.is_online_map_active() and not canvas.sceneRect().intersects(item.sceneBoundingRect()):
            raise ValueError(tr("ux.raster_outside"))
        canvas.scene().addItem(item)
        if not canvas.is_online_map_active():
            canvas.scene().setSceneRect(canvas.sceneRect().united(item.sceneBoundingRect()))
        self.records.insert(0, record)
        self.items.insert(0, item)
        self.refresh_list()
        self.list.setCurrentRow(0)
        self.sync(modified)
        if modified and item.isVisible():
            self.zoom_selected()

    def refresh_list(self):
        from PySide6.QtWidgets import QListWidgetItem
        self.update_state()
        self.list.blockSignals(True)
        self.list.clear()
        for record in self.records:
            entry = QListWidgetItem(Path(record["path"]).name)
            entry.setToolTip(f"{record['path']}\n{record['crs']}")
            entry.setFlags(entry.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            entry.setCheckState(Qt.CheckState.Checked if record.get("visible", True) else Qt.CheckState.Unchecked)
            self.list.addItem(entry)
        self.list.blockSignals(False)
        # Base map layers end at z=50; user zones/markers start at z=90.
        # This matches export: base map, then overlays, then user objects.
        for index, item in enumerate(self.items):
            item.setZValue(60 + (len(self.items)-index) / (len(self.items)+1))

    def select(self, index):
        import shiboken6
        if not all(shiboken6.isValid(widget) for widget in (self.opacity, self.up, self.down, self.remove_button, self.zoom_button)):
            return
        valid = 0 <= index < len(self.records)
        for control in (self.opacity, self.remove_button, self.zoom_button):
            control.setEnabled(valid)
        self.compare.setEnabled(valid)
        self.up.setEnabled(valid and index > 0)
        self.down.setEnabled(valid and index < len(self.records)-1)
        if valid:
            self.opacity.blockSignals(True)
            self.opacity.setValue(round(self.records[index].get("opacity", 1)*100))
            self.opacity.blockSignals(False)
            self.update_opacity_label()

    def update_opacity_label(self):
        self.opacity_label.setText(f"{tr('ux.raster_opacity')}  {self.opacity.value()}%")

    def set_opacity(self, value):
        index = self.list.currentRow()
        if 0 <= index < len(self.records):
            self.records[index]["opacity"] = value / 100
            self.items[index].setOpacity(value / 100)
            self.update_opacity_label()
            self.sync()

    def set_visibility(self, entry):
        index = self.list.row(entry)
        if 0 <= index < len(self.records):
            visible = entry.checkState() == Qt.CheckState.Checked
            self.records[index]["visible"] = visible
            self.items[index].setVisible(visible)
            self.sync()

    def move(self, direction):
        index = self.list.currentRow()
        other = index + direction
        if index < 0 or not 0 <= other < len(self.records):
            return
        for values in (self.records, self.items):
            values[index], values[other] = values[other], values[index]
        self.refresh_list()
        self.list.setCurrentRow(other)
        self.sync()

    def remove_selected(self):
        index = self.list.currentRow()
        if not 0 <= index < len(self.records):
            return
        self.records.pop(index)
        item = self.items.pop(index)
        if item.scene():
            item.scene().removeItem(item)
        self.refresh_list()
        self.list.setCurrentRow(min(index, len(self.records)-1))
        self.sync()

    def sync(self, modified=True):
        if hasattr(self.window,"drawing"):
            self.window.drawing.tree.schedule()
        profile = self.window.map_controller.active_profile
        if profile:
            profile.raster_overlays = deepcopy(self.records + self.missing_records)
        if modified:
            self.window.project_controller.set_modified(True)
