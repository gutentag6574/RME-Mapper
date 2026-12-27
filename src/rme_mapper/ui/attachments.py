"""Local point documents. Project files never launch attachments on load."""
from __future__ import annotations

import shutil
import uuid
from pathlib import Path

from PySide6.QtCore import QSize, Qt, QUrl
from PySide6.QtGui import QDesktopServices, QIcon, QImageReader, QPixmap
from PySide6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QPushButton, QListWidget,
                               QListWidgetItem, QMessageBox, QFileDialog, QDialog)
from rme_mapper.i18n import get_language


def words(ru, en):
    return en if get_language() == "en" else ru


def error_box(parent, title, reason):
    box = QMessageBox(QMessageBox.Warning, title, title, QMessageBox.Ok, parent)
    box.setDetailedText(str(reason))
    box.exec()


def preview_bundle(parent, files):
    if not files:
        return True
    size = sum(path.stat().st_size for path, _ in files)
    title = words("Собрать архив", "Create archive")
    body = words("Файлов помимо проекта", "Files in addition to the project")
    box = QMessageBox(QMessageBox.Question, title, f"{body}: {len(files)}  ({size/1048576:.2f} MB)",
                      QMessageBox.Ok | QMessageBox.Cancel, parent)
    box.button(QMessageBox.Cancel).setText(words("Отмена","Cancel"))
    box.setInformativeText("\n".join(name for _, name in files[:5]) +
                           (f"\n… +{len(files)-5}" if len(files)>5 else ""))
    box.setDetailedText("\n".join(f"{name}   —   {path}" for path, name in files))
    return box.exec() == QMessageBox.Ok


IMAGE = {".png", ".jpg", ".jpeg", ".bmp", ".webp", ".tif", ".tiff"}
DOCUMENT = IMAGE | {".docx", ".xlsx", ".pdf", ".txt", ".odt", ".ods", ".csv", ".pptx"}


class AttachmentPanel(QWidget):
    def __init__(self, parent, paths):
        super().__init__(parent)
        self.paths = paths
        self.pending = {}
        self.files = QListWidget()
        self.files.setIconSize(QSize(72, 52))
        self.files.itemDoubleClicked.connect(self.open_file)
        layout = QVBoxLayout(self)
        layout.addWidget(self.files)
        buttons = QHBoxLayout()
        layout.addLayout(buttons)
        for label, fn in [
            (words("Ссылка…", "Link…"), lambda: self.add(False)),
            (words("Копия в проект…", "Copy to project…"), lambda: self.add(True)),
            (words("Открыть", "Open"), self.open_file),
            (words("Убрать ссылку", "Unlink"), self.unlink),
        ]:
            button = QPushButton(label)
            button.setAutoDefault(False)
            button.clicked.connect(fn)
            buttons.addWidget(button)
        self.refresh()

    def refresh(self):
        self.files.clear()
        for raw in self.paths:
            path = self.pending.get(raw, Path(raw))
            row = QListWidgetItem(path.name)
            row.setToolTip(str(path))
            try:
                size = path.stat().st_size
                suffix = words("Копия", "Copy") if raw in self.pending else ""
                row.setText(f"{path.name}    {size/1024:.1f} KB   {suffix}")
                if path.suffix.lower() in IMAGE:
                    reader = QImageReader(str(path))
                    reader.setAutoTransform(True)
                    if reader.size().isValid():
                        reader.setScaledSize(reader.size().scaled(144, 104, Qt.KeepAspectRatio))
                        row.setIcon(QIcon(QPixmap.fromImage(reader.read())))
            except OSError:
                row.setText(path.name + words(" — файл не найден", " — missing"))
            self.files.addItem(row)

    def add(self, copy):
        project = getattr(getattr(self.window().parent(), "project_controller", None), "_current_project_path", None)
        if copy and not project:
            QMessageBox.information(self, words("Копия", "Copy"), words(
                "Сначала сохраните проект или добавьте ссылку.", "Save the project first or add a link."))
            return
        names, _ = QFileDialog.getOpenFileNames(self, words("Вложения", "Attachments"), "",
                    words("Документы", "Documents") + " (" + " ".join("*"+ext for ext in sorted(DOCUMENT)) + ")")
        for raw in names:
            src = Path(raw).resolve()
            if src.suffix.lower() not in DOCUMENT or not src.is_file():
                continue
            target = src
            if copy:
                target = project.parent / (project.stem + ".files") / uuid.uuid4().hex / src.name
                self.pending[str(target)] = src
            if str(target) not in self.paths:
                self.paths.append(str(target))
        self.refresh()

    def commit(self):
        for raw, src in list(self.pending.items()):
            dest = Path(raw)
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(src, dest)
            del self.pending[raw]

    def unlink(self):
        index = self.files.currentRow()
        if index >= 0:
            self.pending.pop(self.paths.pop(index), None)
            self.refresh()

    def open_file(self, *_):
        index = self.files.currentRow()
        if index < 0:
            return
        raw = self.paths[index]
        path = self.pending.get(raw, Path(raw)).resolve()
        if (path.suffix.lower() not in DOCUMENT or not path.is_file()
                or not QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))):
            error_box(self, words("Не удалось открыть вложение", "Could not open attachment"), path)
