"""Shared actions and layout preferences for the map workspace."""
from __future__ import annotations

from pathlib import Path
from datetime import datetime
import hashlib
from PySide6.QtCore import Qt, QTimer, QSize
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import (QAbstractItemView, QToolButton, QListWidget, QListWidgetItem, QPushButton,
    QFileDialog, QMessageBox, QWidgetAction)
from rme_mapper.ui.attachments import words as t
from rme_mapper.ui import point_tools as pt
from rme_mapper.ui.map_views import Overview
from rme_mapper.services.offline_maps import data_folder


def setup(w):
    w.extra_actions = {}
    def action(key, menu, ru, en, callback, toggle=False):
        a = menu.addAction(t(ru,en))
        a.setObjectName(key)
        a.setCheckable(toggle)
        if toggle:
            a.toggled.connect(callback)
        else:
            a.triggered.connect(lambda: callback(w))
        w.extra_actions[key] = (a,ru,en)
        setattr(w,key,a)
        return a

    action("steps_action", w.edit_menu, "История действий…", "Action history…",pt.history)
    action("number_action", w.edit_menu, "Перенумеровать…", "Renumber…",pt.numbering)
    action("shift_action", w.edit_menu, "Переместить выделенные", "Move selection",pt.start_move)
    action("pair_action", w.tools_menu, "Измерить между точками", "Measure between points",pt.ruler)
    w.measure_tools.addAction(w.pair_action)
    w.point_tools.addSeparator()
    w.point_tools.addActions([w.number_action, w.shift_action])
    action("duplicates_action", w.tools_menu, "Найти дубликаты…", "Find duplicates…",pt.duplicates)
    from rme_mapper.ui.project_check import inspect_project
    action("inspect_action", w.tools_menu, "Проверить проект…", "Check project…", inspect_project)
    w.map_menu.addSeparator()
    action("areas_action", w.map_menu, "Сохранить участок без интернета…", "Offline areas…",offline)
    action("local_action", w.map_menu, "Только сохранённые участки", "Use saved areas only",
           lambda active: local(w,active), True)
    w.overview = Overview(w.map_canvas)
    w.view_menu.addSeparator()
    action("overview_action", w.view_menu, "Мини-карта", "Overview map",
           lambda active: set_overview(w,active), True)
    w.overview_action.setChecked(w._settings_service._get_bool("ui/overview", False))
    action("toolbar_options", w.view_menu, "Настроить панель инструментов…", "Customize toolbar…", customize)
    action("layout_reset", w.view_menu, "Вернуть стандартное расположение", "Reset layout", restore)
    w.map_canvas.group_dragged.connect(lambda *args: pt.finish_move(w, *args))
    w.map_canvas._online_tile_manager.error_occurred.connect(lambda msg: w.statusBar().showMessage(msg,5500))
    w._on_selection_changed_for_actions()
    w.map_canvas.mode_changed.connect(lambda mode: w.raster_overlays_panel.compare.setChecked(False)
                                      if mode != "navigation" else None)
    w.toolbar_defaults = [a for a in w.main_toolbar.actions() if not isinstance(a, QWidgetAction)
                          and a != w.focus_map_action and not a.isSeparator()]
    w.toolbar_spacer = next(a for a in w.main_toolbar.actions() if isinstance(a,QWidgetAction))
    w.toolbar_keys = {name:a for name,a in vars(w).items() if name.endswith("_action")
                      and any(a is item for item in w.toolbar_defaults)}
    w.toolbar_keys = {key:a for a in w.toolbar_defaults for key,value in w.toolbar_keys.items() if value is a}
    if w._settings_service._get_string_list("ui/tool_order"):
        apply_toolbar(w)
    w.undo_hint = QPushButton()
    w.undo_hint.setFlat(True)
    w.statusBar().addPermanentWidget(w.undo_hint)
    w.undo_hint.hide()
    w.undo_hint.clicked.connect(w.undo)
    w.undo_timer = QTimer(w, singleShot=True, interval=5000)
    w.undo_timer.timeout.connect(w.undo_hint.hide)
    w.point_controller.undo_manager.add_on_state_changed(lambda: show_undo(w))


def show_undo(w):
    import shiboken6
    if not shiboken6.isValid(w.undo_hint):
        return
    manager = w.point_controller.undo_manager
    w.undo_hint.setVisible(manager.can_undo and not manager.is_clean)
    w.undo_hint.setText(t("Отменить", "Undo") + "  Ctrl+Z")
    w.undo_hint.setToolTip(manager.undo_description)
    w.undo_timer.start()


def set_overview(w,active):
    w._settings_service._set_bool("ui/overview", active)
    w.overview.enable(active)


def translate(w):
    if hasattr(w, "extra_actions"):
        w.point_controller.on_table_selection_changed()
    for act, ru, en in getattr(w, "extra_actions", {}).values():
        act.setText(t(ru,en))


def local(w, enabled):
    manager = w.map_canvas._online_tile_manager
    manager.offline_only = enabled
    manager.clear()
    if manager.is_active:
        w.map_canvas._update_online_tiles_viewport()


def offline(w):
    from rme_mapper.ui.offline_dialog import OfflineDialog
    manager = w.map_canvas._online_tile_manager
    if not manager.is_active or manager.areas is None:
        QMessageBox.information(w, w.areas_action.text(), t(
            "Откройте свою карту XYZ или WMS с разрешением на загрузку. Встроенные источники доступны только онлайн.",
            "Open a custom XYZ or WMS source that permits downloads. Built-in sources are online only."))
        return
    d = OfflineDialog(w)
    d.exec()
    d.deleteLater()
    local(w, manager.offline_only)


def restore(w):
    w.focus_map_action.setChecked(False)
    w.set_left_panel_visible(True)
    w.set_right_panel_visible(True)
    w.set_toolbar_visible(True)
    w.set_statusbar_visible(True)
    w.bottom_points_action.setChecked(True)
    w.auto_properties_action.setChecked(True)
    w.overview_action.setChecked(False)
    w.splitter.setSizes([310,780,310])
    w.workspace_splitter.setSizes([640,190])
    w._settings_service._set_string_list("ui/workspace_sizes", ["640","190"])
    w._settings_service._set_string_list("ui/tool_order", [])
    w._settings_service._set_string_list("ui/tool_hidden", [])
    apply_toolbar(w)


def order(w):
    saved = w._settings_service._get_string_list("ui/tool_order")
    return list(dict.fromkeys([k for k in saved if k in w.toolbar_keys] + list(w.toolbar_keys)))


def customize(w):
    d,layout = pt.dialog(w,w.toolbar_options.text())
    entries = QListWidget()
    entries.setDragDropMode(QAbstractItemView.InternalMove)
    hidden = set(w._settings_service._get_string_list("ui/tool_hidden"))
    def populate(keys, skip):
        entries.clear()
        for key in keys:
            a = w.toolbar_keys[key]
            row = QListWidgetItem(a.icon(), a.text().replace("&","") or a.iconText())
            row.setData(Qt.UserRole,key)
            row.setCheckState(Qt.Unchecked if key in skip else Qt.Checked)
            entries.addItem(row)
    populate(order(w),hidden)
    layout.addWidget(entries)
    reset = QPushButton(t("По умолчанию", "Defaults"))
    reset.clicked.connect(lambda: populate(w.toolbar_keys, []))
    layout.addWidget(reset)
    pt.buttons(d,layout)
    if d.exec():
        rows = [entries.item(i) for i in range(entries.count())]
        w._settings_service._set_string_list("ui/tool_order",[row.data(Qt.UserRole) for row in rows])
        w._settings_service._set_string_list("ui/tool_hidden",[row.data(Qt.UserRole) for row in rows if row.checkState()==Qt.Unchecked])
        apply_toolbar(w)


def apply_toolbar(w):
    toolbar = w.main_toolbar
    hidden = w._settings_service._get_string_list("ui/tool_hidden")
    for a in toolbar.actions():
        if a in w.toolbar_defaults or a.isSeparator():
            toolbar.removeAction(a)
    for key in order(w):
        a = w.toolbar_keys[key]
        if key in hidden:
            continue
        toolbar.insertAction(w.toolbar_spacer,a)
        btn = toolbar.widgetForAction(a)
        if a == w.add_pt_action:
            btn.setObjectName("pointTool")
            btn.setMenu(w.point_tools)
            btn.setPopupMode(QToolButton.MenuButtonPopup)
        elif a.menu():
            btn.setPopupMode(QToolButton.InstantPopup)
        elif a in (w.undo_action,w.redo_action,w.fit_map_action):
            btn.setToolButtonStyle(Qt.ToolButtonIconOnly)
    w._fit_toolbar(w.width())


def thumb_path(path):
    return data_folder() / (hashlib.sha256(str(Path(path).resolve()).encode()).hexdigest() + ".png")


def remember_view(w, path, opened=False):
    if not path or not w.map_canvas.viewport().isVisible() or w._on_start_page:
        return
    try:
        target = thumb_path(path)
        key = "recentDates/" + target.stem
        if opened or not w._settings_service._get_str(key, ""):
            w._settings_service._set_str(key,datetime.now().strftime("%d.%m.%Y"))
        pix = w.map_canvas.viewport().grab()
        pix.scaled(144,90,Qt.KeepAspectRatio,Qt.SmoothTransformation).save(str(target))
    except OSError:
        pass


def decorate_recent(w,button,path):
    try:
        thumb = thumb_path(path)
    except OSError:
        return
    if thumb.is_file():
        button.setIcon(QIcon(str(thumb)))
        button.setIconSize(QSize(56,36))
    date = w._settings_service._get_str("recentDates/" + thumb.stem,"")
    detail = "   ".join(filter(None,[date,Path(path).parent.name]))
    button.setText(button.text() + "\n" + button.fontMetrics().elidedText(detail,Qt.ElideMiddle,260).replace("&","&&"))
    button.setMinimumHeight(52)


def missing_recent(w, path, project):
    box = QMessageBox(w)
    box.setWindowTitle(t("Файл перемещён", "Missing file"))
    box.setTextFormat(Qt.PlainText)
    box.setText(str(path))
    find = box.addButton(t("Найти…", "Locate…"), QMessageBox.ActionRole)
    remove = box.addButton(t("Убрать из списка", "Remove from list"), QMessageBox.DestructiveRole)
    box.addButton(QMessageBox.Cancel).setText(t("Отмена","Cancel"))
    box.exec()
    if box.clickedButton() not in (find,remove):
        return
    if box.clickedButton() == find:
        chosen,_ = QFileDialog.getOpenFileName(w,box.windowTitle(),"","*"+Path(path).suffix)
        if not chosen:
            return
        if not (w.open_project if project else w.open_map)(Path(chosen)):
            return
    (w._settings_service.remove_recent_project if project else w._settings_service.remove_recent_map)(str(path))
    w._refresh_empty_state_recent_files()
