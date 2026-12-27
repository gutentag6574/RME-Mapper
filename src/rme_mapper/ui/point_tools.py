"""Tools sharing the existing table selection and undo stack."""
from __future__ import annotations
from itertools import islice
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QDialogButtonBox, QDoubleSpinBox,
    QFormLayout, QHBoxLayout, QLabel, QLineEdit, QListWidget, QMessageBox, QPushButton, QSpinBox,
    QTableWidget, QTableWidgetItem, QVBoxLayout, QHeaderView, QAbstractItemView)
from rme_mapper.ui.attachments import words as t
from rme_mapper.services.geodesic_service import GeodesicService
from rme_mapper.services.point_operations import duplicate_pairs, distance_azimuth, renumber, move_group
from rme_mapper.services.undo_manager import BulkEditStyleCommand


def dialog(parent, title):
    d = QDialog(parent)
    d.setWindowTitle(title)
    d.resize(660, 440)
    return d, QVBoxLayout(d)


def buttons(d, layout, label=None):
    box = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
    box.button(QDialogButtonBox.Cancel).setText(t("Отмена", "Cancel"))
    if label:
        box.button(QDialogButtonBox.Ok).setText(label)
    box.accepted.connect(d.accept)
    box.rejected.connect(d.reject)
    layout.addWidget(box)
    return box


def grid(layout, headers):
    table = QTableWidget(0, len(headers))
    table.setHorizontalHeaderLabels(headers)
    table.setEditTriggers(QAbstractItemView.NoEditTriggers)
    table.setSelectionBehavior(QAbstractItemView.SelectRows)
    table.setSelectionMode(QAbstractItemView.SingleSelection)
    table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
    table.verticalHeader().hide()
    layout.addWidget(table)
    return table


def fill(table, values):
    table.setUpdatesEnabled(False)
    table.setRowCount(len(values))
    for i, row in enumerate(values):
        for j, text in enumerate(row):
            cell = QTableWidgetItem(text)
            cell.setToolTip(text)
            table.setItem(i, j, cell)
    table.setUpdatesEnabled(True)


def selected(w):
    return [p for pid in w.points_panel.selected_point_ids() if (p := w._point_service.get_point(pid))]


def apply_group(w, before, after, label):
    if not before or any(p.locked for p in before):
        return
    pc = w.point_controller

    def apply(points):
        rows = {pid: i for i, pid in enumerate(pc.table_point_ids)}
        w.points_panel.batch_editing = True
        try:
            with w.map_canvas.defer_labels_layout():
                for point in points:
                    if point.id in rows and w._point_service.get_point(point.id):
                        w._point_service.update_point_object(point)
                        pc.update_point_in_table(rows[point.id], point)
                        pc._render_point_on_canvas(point, is_update=True)
        finally:
            w.points_panel.batch_editing = False
            w.points_panel._update_counter()
        w.points_panel.select_point_ids([point.id for point in points])
        pc.on_table_selection_changed()

    pc.undo_manager.push(BulkEditStyleCommand(before, after, apply, f"{label} ({len(before)})"), execute=True)


def numbering(w):
    points = selected(w)
    if not points or w.point_controller._protected([p.id for p in points]):
        return
    title = t("Перенумеровать", "Renumber")
    d, layout = dialog(w, f"{title} ({len(points)})")
    form = QFormLayout()
    order = QComboBox()
    order.addItems([t("По таблице", "Table order"), t("По названию", "Name"),
                    t("С севера на юг", "North to south"), t("С запада на восток", "West to east")])
    start, digits = QSpinBox(), QSpinBox()
    start.setRange(0, 999999999)
    start.setValue(1)
    digits.setRange(1, 12)
    digits.setValue(3)
    name = QCheckBox(t("Изменить названия", "Rename"))
    prefix = QLineEdit(t("Точка", "Point"))
    prefix.setMaxLength(75)
    prefix.setEnabled(False)
    name.toggled.connect(prefix.setEnabled)
    form.addRow(t("Порядок", "Order"), order)
    form.addRow(t("Первый номер", "Start"), start)
    form.addRow(t("Число цифр", "Digits"), digits)
    form.addRow(name, prefix)
    layout.addLayout(form)
    view = grid(layout, [t("Было", "Before"), t("Станет", "After")])
    all_points = w._point_service.get_points()

    def update():
        key = [None, lambda p:p.name.casefold(), lambda p:-p.latitude, lambda p:p.longitude][order.currentIndex()]
        d.before = sorted(points, key=key) if key else points
        d.after = renumber(all_points, d.before, start.value(), digits.value(), prefix.text() if name.isChecked() else None)
        fill(view, [(f"{a.object_number}  {a.name}", f"{b.object_number}  {b.name}")
                    for a, b in zip(d.before, d.after)])

    for sig in (order.currentIndexChanged, start.valueChanged, digits.valueChanged, prefix.textChanged, name.toggled):
        sig.connect(update)
    update()
    buttons(d, layout, t("Применить", "Apply"))
    if d.exec():
        apply_group(w, d.before, d.after, title)


def start_move(w):
    points = selected(w)
    if any(p.locked for p in points):
        if QMessageBox.question(w, t("Блокировка", "Locked"),
                t("Исключить заблокированные точки?", "Exclude locked points?")) != QMessageBox.Yes:
            return
        points = [p for p in points if not p.locked]
        w.points_panel.select_point_ids([p.id for p in points])
    if not points:
        return
    w.raster_overlays_panel.compare.setChecked(False)
    c = w.map_canvas
    c.set_interaction_mode("navigation")
    c.group_drag_ids = {p.id for p in points}
    c.setFocus()
    w.statusBar().showMessage(t("Перетащите выбранную точку. Esc — отмена", "Drag a selected point. Esc cancels")
                              + f" ({len(points)})", 6500)


def finish_move(w, ids, pid, x, y):
    points = [w._point_service.get_point(key) for key in ids]
    if any(p is None or p.locked for p in points):
        return
    location = w.point_controller.coordinates_at(x, y)
    if location:
        moved = move_group(points, w._point_service.get_point(pid), *location)
        apply_group(w, points, moved, t("Перемещение", "Move"))


def ruler(w):
    points = selected(w)
    if len(points) != 2:
        return
    d, layout = dialog(w, t("Измерить между точками", "Measure between points"))
    value = QLabel()
    value.setTextFormat(Qt.PlainText)
    value.setWordWrap(True)
    layout.addWidget(value)
    swap = QPushButton(t("Поменять направление", "Reverse direction"))
    layout.addWidget(swap)

    def update():
        dist, az = distance_azimuth(*points)
        az_text = t("не определён", "undefined") if az is None else f"{az:.2f}°"
        value.setText(f"{points[0].name}  →  {points[1].name}\n\n"
                      + GeodesicService.format_distance(dist) + "     " + t("Азимут", "Azimuth") + "  " + az_text)

    def reverse():
        points.reverse()
        update()
    swap.clicked.connect(reverse)
    update()
    d.resize(390, 160)
    d.exec()


def history(w):
    manager = w.point_controller.undo_manager
    labels, index = manager.history()
    d, layout = dialog(w, t("История действий", "Action history"))
    entries = QListWidget()
    entries.addItems([t("Начало сеанса", "Start of session")] + labels)
    entries.setCurrentRow(index)
    layout.addWidget(entries)
    entries.itemDoubleClicked.connect(d.accept)
    buttons(d, layout, t("Перейти к шагу", "Go to step"))
    if d.exec():
        manager.seek(entries.currentRow())


def duplicates(w):
    d, layout = dialog(w, t("Найти дубликаты", "Find duplicates"))
    group = QComboBox()
    group.addItem(t("Весь проект", "Entire project"), None)
    for g in w._group_service.list_groups():
        group.addItem(g.name, g.id)
    limit = QDoubleSpinBox()
    limit.setRange(0, 100000)
    limit.setValue(2)
    limit.setSuffix(t(" м", " m"))
    search = QPushButton(t("Найти", "Find"))
    bar = QHBoxLayout()
    for control in (group, limit, search):
        bar.addWidget(control)
    layout.addLayout(bar)
    table = grid(layout, [t("Точка A", "Point A"),t("Точка B", "Point B"),t("Расстояние", "Distance")])
    status = QLabel()
    layout.addWidget(status)
    actions = QHBoxLayout()
    layout.addLayout(actions)
    pairs = []

    def info(p):
        g = w._group_service.get_group(p.group_id) if p.group_id else None
        return f"{p.object_number} {p.name}  ·  {g.name if g else '—'}"

    def run():
        pool = (p for p in w._point_service.get_points() if not group.currentData() or p.group_id == group.currentData())
        pairs[:] = islice(duplicate_pairs(pool, limit.value()), 1001)
        fill(table, [(info(a),info(b),f"{dist:.3f} m") for a,b,dist in pairs[:1000]])
        status.setText(t("Первые 1000 пар", "First 1000 pairs") if len(pairs)>1000 else
                       t("Найдено пар", "Pairs found") + f": {len(pairs)}")
        table.clearSelection()
        table.setCurrentCell(-1,-1)

    def open_pair(which):
        row = table.currentRow()
        if row < 0:
            status.setText(t("Выберите пару в таблице", "Select a pair first"))
            return
        a, b, _ = pairs[row]
        if which == -1:
            w.points_panel.select_point_ids([a.id, b.id])
            w.map_canvas.zoom_to_group([a,b])
            d.accept()
        else:
            p = (a,b)[which]
            if p.locked:
                status.setText(t("Точка заблокирована", "Point locked"))
                return
            prompt = QMessageBox(QMessageBox.Question, t("Удалить точку?", "Remove point?"),
                info(p), QMessageBox.Yes | QMessageBox.No, d)
            prompt.setTextFormat(Qt.PlainText)
            prompt.setInformativeText(f"{p.latitude:.7f}, {p.longitude:.7f}\n{p.description}\n" + "\n".join(p.attachments))
            prompt.setDefaultButton(QMessageBox.No)
            if prompt.exec() == QMessageBox.Yes:
                w.points_panel.select_point_ids([p.id])
                if w.points_panel.selected_point_ids() == [p.id]:
                    w.point_controller.delete_point_workflow()
                run()
    for index, label in enumerate([t("Показать на карте", "Show on map"), t("Удалить A", "Remove A"), t("Удалить B", "Remove B")]):
        button = QPushButton(label)
        button.clicked.connect(lambda checked=False, i=index: open_pair(i-1))
        actions.addWidget(button)
    search.clicked.connect(run)
    group.currentIndexChanged.connect(run)
    limit.editingFinished.connect(run)
    table.cellDoubleClicked.connect(lambda *_: open_pair(-1))
    run()
    d.exec()
