"""Direct map editing, search and project view bookmarks."""
from __future__ import annotations

from datetime import datetime
import math
from PySide6.QtCore import QModelIndex, QRectF, QSignalBlocker, Qt
from PySide6.QtGui import QColor, QShortcut, QStandardItem, QStandardItemModel
from PySide6.QtWidgets import (
    QCompleter, QHBoxLayout, QInputDialog, QLabel, QLineEdit, QMenu,
    QPushButton, QSpinBox, QWidget,
)

from rme_mapper.i18n import tr
from rme_mapper.models.map_point import MapPoint
from rme_mapper.services.undo_manager import AddPointCommand, UndoCommand


class BookmarkChange(UndoCommand):
    def __init__(self, profile, bookmarks, title):
        super().__init__(title)
        self.items = profile.bookmarks
        self.before = list(self.items)
        self.after = bookmarks

    def execute(self):
        self.items[:] = self.after

    def undo(self):
        self.items[:] = self.before


class MapToolsMixin:
    def setup_map_tools(self):
        self.points_panel.btn_add.hide()
        self.coords_menu.addAction(self.quick_action)
        self.coords_menu.addAction(self.frame_action)
        self.map_canvas.mode_changed.connect(self.sync_map_tools)
        self.map_canvas.quick_point_clicked.connect(self.place_quick_point)
        self.history_menu = QMenu(self)
        self.history_action = self.file_menu.insertMenu(self.bundle_action, self.history_menu)
        self.history_menu.aboutToShow.connect(self.populate_history)

        self._active_map_tool = "navigation"
        self.quick_bar = QWidget(self.center_panel)
        layout = QHBoxLayout(self.quick_bar)
        layout.setContentsMargins(2, 0, 2, 0)
        self.prefix_label = QLabel()
        self.prefix_input = QLineEdit()
        self.prefix_input.setMaxLength(60)
        self.prefix_input.setMaximumWidth(185)
        self.prefix_input.setText(self._settings_service._get_str("points/quick_prefix", ""))
        self.prefix_input.textEdited.connect(lambda text: self._settings_service._set_str("points/quick_prefix", text))
        self.number_label = QLabel()
        self.next_number = QSpinBox()
        self.next_number.setRange(1, 999999999)
        self.next_number.setMinimumWidth(94)
        self.quick_done = QPushButton()
        self.quick_done.setObjectName("primaryAccentBtn")
        self.quick_done.clicked.connect(lambda: self.quick_action.setChecked(False))
        for widget in (self.prefix_label, self.prefix_input, self.number_label, self.next_number):
            layout.addWidget(widget)
        layout.addStretch()
        layout.addWidget(self.quick_done)
        self.quick_bar.hide()
        cancel = QShortcut(Qt.Key.Key_Escape, self.quick_bar)
        cancel.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
        cancel.activated.connect(self.quick_done.click)
        self.center_panel.layout().insertWidget(1, self.quick_bar)

        self.search_results = QStandardItemModel(self)
        self.suggestions = QCompleter(self.search_results, self)
        self.suggestions.setCompletionMode(QCompleter.CompletionMode.UnfilteredPopupCompletion)
        self.suggestions.setWidget(self.navigate_edit)
        self.suggestions.popup().setObjectName("pointMatches")
        self.suggestions.popup().setMinimumWidth(335)
        self.suggestions.setMaxVisibleItems(8)
        self.suggestions.activated[QModelIndex].connect(self.choose_suggestion)
        self.navigate_edit.textEdited.connect(self.suggest_points)
        self.translate_map_tools()

    def translate_map_tools(self):
        if not hasattr(self, "quick_bar"):
            return
        self.open_tools.setTitle(tr("tools.open"))
        self.measure_tools.setTitle(tr("tools.measure"))
        self.bookmark_menu.setTitle(tr("tools.bookmarks"))
        self.quick_action.setText(tr("tools.quick"))
        self.frame_action.setText(tr("tools.frame_action"))
        self.prefix_label.setText(tr("tools.prefix"))
        self.prefix_input.setPlaceholderText(tr("point.default_name_prefix"))
        self.number_label.setText(tr("tools.next"))
        self.quick_done.setText(tr("tools.done"))
        self.history_menu.setTitle(tr("tools.history"))

    def sync_map_tools(self, mode):
        quick = mode == "quick_point"
        ended_tool = self._active_map_tool in ("quick_point", "frame")
        self._active_map_tool = mode
        with QSignalBlocker(self.quick_action), QSignalBlocker(self.frame_action):
            self.quick_action.setChecked(quick)
            self.frame_action.setChecked(mode == "frame")
        self.quick_bar.setVisible(quick)
        self.points_panel.keep_table_size = quick
        self.navigation_bar.setVisible(not quick and self.fit_map_action.isEnabled())
        self._update_active_mode_indicator()
        if quick or mode == "frame":
            self.map_canvas.setFocus()
            self.statusBar().showMessage(tr("tools.quick_hint") if quick else tr("tools.frame_hint"))
        elif ended_tool:
            self.statusBar().clearMessage()

    def toggle_frame(self, enabled):
        if enabled:
            self.add_pt_map_action.setChecked(False)
            self.map_canvas.set_interaction_mode("frame")
        elif self.map_canvas.interaction_mode == "frame":
            self.map_canvas.set_interaction_mode("navigation")

    def toggle_quick(self, enabled):
        if enabled:
            self.add_pt_map_action.setChecked(False)
            self.next_number.setValue(self.free_number(1))
            self.map_canvas.set_interaction_mode("quick_point")
        elif self.map_canvas.interaction_mode == "quick_point":
            self.map_canvas.set_interaction_mode("navigation")

    def quick_name(self, number):
        prefix = self.prefix_input.text().strip() or tr("point.default_name_prefix")
        return f"{prefix} {number:03d}"

    def free_number(self, start):
        points = self._point_service.get_points()
        used = {p.name.casefold() for p in points}
        numbers = {p.object_number.lstrip("0") for p in points if p.object_number}
        while self.quick_name(start).casefold() in used or str(start) in numbers:
            start += 1
        return start

    def place_quick_point(self, x, y):
        if not self.quick_action.isEnabled() or self.map_canvas.interaction_mode != "quick_point":
            return
        pc = self.point_controller
        location = pc.coordinates_at(x, y)
        if location is None:
            return
        number = self.free_number(self.next_number.value())
        defaults = self._settings_service.get_point_defaults()
        color = QColor(defaults.pop("color", "#dc1e1e"))
        group = self.groups_panel.active_group_filter()
        point = MapPoint(self.quick_name(number), *location, object_number=f"{number:03d}",
                         group_id=group if group and self._group_service.get_group(group) else None,
                         red=color.red(), green=color.green(), blue=color.blue(), **defaults)
        pc.undo_manager.push(AddPointCommand(
            point=point, add_fn=pc._cmd_add_point, remove_fn=pc._cmd_remove_point,
            description=f"{tr('action.add_point')} · {point.name}"), execute=True)
        self.next_number.setValue(min(self.next_number.maximum(), self.free_number(number + 1)))
        self.statusBar().showMessage(tr("status.point_added", name=point.name), 2000)

    def point_matches(self, query):
        query = query.strip().casefold()
        if not query:
            return []
        exact, prefix, partial = [], [], []
        for point in self._point_service.get_points():
            fields = (point.name.casefold(), point.object_number.casefold())
            if query in fields:
                exact.append(point)
            elif fields[0].startswith(query) or fields[1].startswith(query):
                prefix.append(point)
            elif query in fields[0] or query in fields[1] or query in point.description.casefold():
                partial.append(point)
        return (exact + prefix + partial)[:30]

    def suggest_points(self, query):
        self.search_results.clear()
        for p in self.point_matches(query):
            label = f"{p.object_number}  ·  {p.name}" if p.object_number else p.name
            group = self._group_service.get_group(p.group_id) if p.group_id else None
            if group:
                label += f"  —  {group.name}"
            item = QStandardItem(f"{label}    {p.latitude:.5f}, {p.longitude:.5f}")
            item.setData(p.id, Qt.ItemDataRole.UserRole)
            self.search_results.appendRow(item)
        if self.search_results.rowCount():
            self.suggestions.complete()
        else:
            self.suggestions.popup().hide()

    def choose_suggestion(self, index):
        point = self._point_service.get_point(index.data(Qt.ItemDataRole.UserRole))
        if point:
            self.navigate_edit.setText(point.name)
            self.focus_found_point(point)

    def focus_found_point(self, point):
        self.points_panel.select_point_ids([point.id])
        self.map_canvas.center_on_coordinates(point.longitude, point.latitude, source_crs=point.source_crs)
        self.statusBar().showMessage(tr("audit.centered"), 2500)

    def populate_bookmarks(self):
        menu = self.bookmark_menu
        menu.clear()
        profile = self.map_controller.active_profile
        if not profile:
            return
        menu.addAction(tr("tools.save_view")).triggered.connect(self.save_view)
        if not profile.bookmarks:
            return
        menu.addSeparator()
        remove = QMenu(tr("tools.remove_view"), menu)
        for i, item in enumerate(profile.bookmarks):
            text = str(item.get("name", "")).replace("&", "&&")
            menu.addAction(text).triggered.connect(lambda checked=False, v=item: self.restore_view(v))
            remove.addAction(text).triggered.connect(lambda checked=False, row=i: self.remove_view(row))
        menu.addSeparator()
        menu.addMenu(remove)

    def save_view(self):
        profile = self.map_controller.active_profile
        if not profile:
            return
        rect = self.map_canvas.mapToScene(self.map_canvas.viewport().rect()).boundingRect()
        name, ok = QInputDialog.getText(self, tr("tools.save_view"), tr("ux.name"))
        if not ok or not name.strip():
            return
        name = name.strip()[:120]
        if any(v.get("name") == name for v in profile.bookmarks):
            self.statusBar().showMessage(tr("tools.duplicate_view"), 3500)
            return
        view = dict(name=name, extent=list(rect.getRect()), crs=self.map_canvas.active_crs)
        self.point_controller.undo_manager.push(BookmarkChange(
            profile, [*profile.bookmarks, view], tr("tools.save_view")), execute=True)

    def remove_view(self, row):
        profile = self.map_controller.active_profile
        views = list(profile.bookmarks)
        views.pop(row)
        self.point_controller.undo_manager.push(BookmarkChange(profile, views, tr("tools.remove_view")), execute=True)

    def restore_view(self, view):
        try:
            values = [float(v) for v in view["extent"]]
            if len(values) != 4 or not all(math.isfinite(v) for v in values):
                raise ValueError
            rect = QRectF(*values)
            if not rect.isValid() or view["crs"] != self.map_canvas.active_crs:
                raise ValueError
            self.map_canvas.zoom_to_extent(rect, margin_ratio=0)
        except (ValueError, KeyError, TypeError, OverflowError):
            self.statusBar().showMessage(tr("tools.invalid_view"), 4000)

    def populate_history(self):
        menu = self.history_action.menu()
        menu.clear()
        controller = self.project_controller
        path = controller.current_project_path
        backups = controller.backups(path) if path else []
        for backup in backups:
            try:
                label = datetime.strptime(backup.stem, "%Y%m%d-%H%M%S-%f").strftime("%d.%m.%Y    %H:%M:%S")
            except ValueError:
                continue
            menu.addAction(label).triggered.connect(
                lambda checked=False, file=backup: controller.restore_backup(file))
        if menu.isEmpty():
            menu.addAction(tr("tools.no_versions")).setEnabled(False)
