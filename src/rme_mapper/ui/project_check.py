"""Review missing dependencies and confirm path changes before applying them."""
from __future__ import annotations
from collections import defaultdict
from pathlib import Path
from itertools import islice
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QPushButton, QFileDialog, QHBoxLayout, QLabel
from rme_mapper.services.point_operations import valid_position, duplicate_pairs
from rme_mapper.ui.attachments import words as t
from rme_mapper.ui.point_tools import dialog, grid, fill, buttons


def project_issues(w):
    for row in w.project_controller.skipped_points:
        yield t("Пропущена запись. Проверьте координаты и поля", "Skipped record. Check coordinates and fields") + f" (#{row})", "", None
    profile = w.map_controller.active_profile
    missing = w.project_controller._unsupported_map_data
    path = w.project_controller.current_project_path
    base = path.parent if path else Path.cwd()
    source = w.map_controller.map_path
    if missing and missing.relative_path:
        source = base / missing.relative_path
    if source and not Path(source).is_file():
        yield t("Карта", "Map"), str(source), None
    for overlay in getattr(profile or missing, "raster_overlays", []):
        file = Path(overlay["path"])
        if not (base / file).is_file():
            yield t("Наложение", "Overlay"), str(file), None
    for r in getattr(profile or missing, "annotations", []):
        for raw in r.get("attachments",[]):
            if not (base / raw).is_file():
                yield t("Вложение","Attachment")+" — "+r.get("name",""), raw, None
    points = w._point_service.get_points()
    for p in points:
        if not valid_position(p):
            yield t("Координаты", "Coordinates"), "", p
        for raw in p.attachments:
            if not (base / raw).is_file():
                yield t("Вложение", "Attachment"), raw, p
    for a,b,dist in islice(duplicate_pairs(points,2), 500):
        yield t("Возможный дубль", "Possible duplicate") + f" ({dist:.2f} m) — {b.name}", "", a


def find_replacements(folder, paths):
    by_name = defaultdict(list)
    wanted = {Path(p).name.casefold() for p in paths if p}
    for path in Path(folder).rglob("*"):
        if path.name.casefold() in wanted and path.is_file():
            by_name[path.name.casefold()].append(path)
    return {p:str(matches[0]) for p in paths if p and len(matches:=by_name[Path(p).name.casefold()])==1}


def relink(w, changes):
    if not changes:
        return
    pc = w.project_controller
    mc = w.map_controller
    unsupported = pc._unsupported_map_data
    profile = mc.active_profile
    base = pc.current_project_path.parent if pc.current_project_path else Path.cwd()
    source = str(base / unsupported.relative_path) if unsupported and unsupported.relative_path else str(mc.map_path)
    for p in w._point_service.get_points():
        p.attachments = tuple(changes.get(raw, raw) for raw in p.attachments)
    for r in getattr(profile or unsupported, "annotations", []):
        if r.get("attachments"):
            r["attachments"] = [changes.get(raw,raw) for raw in r["attachments"]]
    for layer in getattr(profile or unsupported, "raster_overlays", []):
        layer["path"] = changes.get(layer["path"],layer["path"])
    if source in changes:
        snapshot = pc._snapshot(base)
        snapshot.map.relative_path = changes[source]
        snapshot.map.map_id = ""
        pc._resolve_and_apply_project(snapshot, pc.current_project_path)
    elif profile:
        w.raster_overlays_panel.restore()
    # Discard snapshots with stale file references after explicit path repair.
    w.point_controller.undo_manager.clear()
    w.point_controller.undo_manager.invalidate_clean_state()
    pc.set_modified(True)


def inspect_project(w):
    d,layout = dialog(w,t("Проверить проект", "Check project"))
    issues = list(project_issues(w))
    d.resize(830,460)
    layout.addWidget(QLabel(t("Отметьте замены. Применение сбросит историю действий.",
                              "Check replacements. Applying resets the undo history.") if issues else
                            t("Проблем не найдено", "No issues found")))
    table = grid(layout, [t("Объект", "Object"),t("Ссылка", "Reference"),t("Новый путь", "New path")])
    fill(table, [(label + (f" — {point.name}" if point else ""), path, "") for label,path,point in issues])
    def offer(row, replacement):
        cell = table.item(row,2)
        cell.setText(replacement)
        cell.setToolTip(replacement)
        cell.setCheckState(Qt.Checked)
    def folder():
        directory = QFileDialog.getExistingDirectory(d)
        if directory:
            candidates = find_replacements(directory,[item[1] for item in issues])
            for i,(_,path,_) in enumerate(issues):
                if path in candidates:
                    offer(i,candidates[path])
    def file():
        i = table.currentRow()
        if i >= 0 and issues[i][1]:
            chosen,_ = QFileDialog.getOpenFileName(d, t("Укажите файл", "Locate file"))
            if chosen:
                for j,(_,raw,_) in enumerate(issues):
                    if raw == issues[i][1]:
                        offer(j,chosen)
    def locate():
        i = table.currentRow()
        if i >= 0 and issues[i][2]:
            w.focus_found_point(issues[i][2])
            d.reject()
    row = QHBoxLayout()
    layout.addLayout(row)
    for label, fn in [(t("На карте","Locate"),locate), (t("Выбрать файл…","Choose file…"),file),
                      (t("Найти в папке…","Find in folder…"),folder)]:
        btn = QPushButton(label)
        btn.clicked.connect(fn)
        row.addWidget(btn)
    buttons(d,layout,t("Применить","Apply"))
    if d.exec():
        replacements = {raw:cell.text() for i,(_,raw,_) in enumerate(issues)
                        if raw and (cell:=table.item(i,2)).checkState()==Qt.Checked}
        relink(w,replacements)
