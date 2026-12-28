"""Searchable point symbol chooser for all point styling dialogs."""
from __future__ import annotations

from functools import lru_cache

from PySide6.QtCore import QEvent, QPoint, QSize, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPixmap
from PySide6.QtWidgets import (
    QComboBox, QFrame, QHBoxLayout, QLabel, QLineEdit, QListWidget,
    QListWidgetItem, QVBoxLayout,
)

from rme_mapper.i18n import get_language, tr
from rme_mapper.maps.marker_paths import marker_path
from rme_mapper.models.marker_catalog import ALIASES, GROUPS, SYMBOLS
from rme_mapper.ui.theme_manager import get_theme_manager


@lru_cache(maxsize=128)
def symbol_icon(key, dark):
    group = SYMBOLS[key][0]
    colors = {
        "basic": ("#5354C6", "#B6B7FF"), "plants": ("#11805A", "#60D5A8"),
        "land": ("#1775B5", "#75C6FF"), "places": ("#8751AF", "#D8ACFF"),
        "outdoors": ("#B65C20", "#FFB982"),
    }
    image = QPixmap(96, 96)
    image.fill(Qt.transparent)
    with QPainter(image) as p:
        p.setRenderHint(QPainter.Antialiasing)
        p.translate(48, 48)
        p.fillPath(marker_path(key, 84), QColor(colors[group][dark]))
    return QIcon(image)


class MarkerCombo(QComboBox):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setIconSize(QSize(21, 21))
        self.gallery = None
        for key in SYMBOLS:
            self.addItem("", key)
        self.retranslate()

    def retranslate(self):
        for i, key in enumerate(SYMBOLS):
            self.setItemText(i, tr(f"shape.{key}"))
            self.setItemIcon(i, symbol_icon(key, get_theme_manager().is_dark_theme()))

    def showPopup(self):
        if self.gallery is None:
            self.gallery = SymbolGallery(self)
        self.gallery.open_gallery()

    def hidePopup(self):
        if self.gallery:
            self.gallery.hide()
        super().hidePopup()


class SymbolGallery(QFrame):
    def __init__(self, combo):
        super().__init__(combo, Qt.Popup)
        self.combo = combo
        self.setObjectName("symbolGallery")
        self.setAttribute(Qt.WA_StyledBackground)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 12, 12, 12)
        top = QHBoxLayout()
        self.search = QLineEdit()
        self.search.setClearButtonEnabled(True)
        self.group = QComboBox()
        top.addWidget(self.search, 1)
        top.addWidget(self.group)
        layout.addLayout(top)
        grid = self.grid = QListWidget()
        grid.setObjectName("markerGrid")
        grid.setViewMode(QListWidget.IconMode)
        grid.setMovement(QListWidget.Static)
        grid.setResizeMode(QListWidget.Adjust)
        grid.setIconSize(QSize(32, 32))
        grid.setUniformItemSizes(True)
        grid.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        grid.setVerticalScrollMode(QListWidget.ScrollPerPixel)
        grid.setMouseTracking(True)
        layout.addWidget(grid, 1)
        self.empty = QLabel(grid.viewport())
        self.empty.setAlignment(Qt.AlignCenter)
        self.empty.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.search.textChanged.connect(self.refresh)
        self.group.currentIndexChanged.connect(self.refresh)
        self.search.installEventFilter(self)
        grid.installEventFilter(self)
        grid.itemClicked.connect(self.choose)

    def open_gallery(self):
        ru = get_language() == "ru"
        pal = get_theme_manager().get_palette()
        self.setStyleSheet(f"""
            QFrame#symbolGallery {{ background: {pal.BG_PANEL}; border: 1px solid {pal.BORDER_HOVER}; }}
            QListWidget#markerGrid {{ background: {pal.BG_PANEL}; border: none; padding: 0; outline: none; }}
            QListWidget#markerGrid::item {{ color: {pal.TEXT_PRIMARY}; padding: 6px 3px;
                border-radius: 8px; border: 1px solid transparent; margin: 2px; }}
            QListWidget#markerGrid::item:hover {{ background: {pal.BG_HOVER}; }}
            QListWidget#markerGrid::item:selected {{ background: {pal.ACCENT_LIGHT};
                color: {pal.SELECTION_TEXT}; border-color: {pal.ACCENT_BORDER}; }}
        """)
        self.search.setPlaceholderText("Найти форму" if ru else "Find a symbol")
        self.search.setAccessibleName(self.search.placeholderText())
        self.group.setAccessibleName("Категория" if ru else "Category")
        self.empty.setText("Ничего не найдено" if ru else "No symbols found")
        self.search.clear()
        self.group.blockSignals(True)
        self.group.clear()
        self.group.addItem("Все категории" if ru else "All categories", "")
        for key, names in GROUPS.items():
            self.group.addItem(names[0 if ru else 1], key)
        self.group.blockSignals(False)
        screen = self.combo.screen().availableGeometry().adjusted(6, 6, -6, -6)
        fm = self.grid.fontMetrics()
        cell = max(108, max(fm.horizontalAdvance(self.combo.itemText(i))
                            for i in range(len(SYMBOLS))) + 22)
        height = max(74, fm.height() + 56)
        width = min(screen.width(), max(4 * cell + 48, self.combo.width()))
        columns = max(1, (width - 48) // cell)
        self.grid.setGridSize(QSize((width - 48) // columns, height))
        self.resize(width, min(screen.height(), 4 * height + 72))
        origin = self.combo.mapToGlobal(QPoint(0, self.combo.height()+3))
        y = origin.y()
        above = y - self.combo.height() - self.height() - 6
        if y + self.height() > screen.bottom() and above >= screen.top():
            y = above
        self.move(max(screen.left(), min(origin.x(), screen.right()-self.width())),
                  max(screen.top(), min(y, screen.bottom()-self.height())))
        self.refresh()
        self.show()
        self.search.setFocus(Qt.PopupFocusReason)
        if self.grid.currentItem():
            self.grid.scrollToItem(self.grid.currentItem())

    def refresh(self):
        query = self.search.text().lower().strip().replace("ё", "е")
        group = self.group.currentData()
        matches = {key for name, key in ALIASES.items() if query in name.replace("ё", "е")}
        self.grid.clear()
        for i in range(self.combo.count()):
            key = self.combo.itemData(i)
            name = self.combo.itemText(i)
            if group and (key not in SYMBOLS or SYMBOLS[key][0] != group):
                continue
            if query and key not in matches and query not in name.lower():
                continue
            item = QListWidgetItem(self.combo.itemIcon(i), name)
            item.setData(Qt.UserRole, i)
            item.setToolTip(name)
            item.setSizeHint(self.grid.gridSize())
            self.grid.addItem(item)
            if i == self.combo.currentIndex():
                self.grid.setCurrentItem(item)
        self.empty.setGeometry(self.grid.viewport().rect())
        self.empty.setVisible(not self.grid.count())
        if self.grid.count() and not self.grid.currentItem():
            self.grid.setCurrentRow(0)
        self.grid.scrollToTop()

    def eventFilter(self, source, event):
        if event.type() == QEvent.KeyPress:
            if event.key() == Qt.Key_Escape:
                self.combo.hidePopup()
                return True
            if event.key() in (Qt.Key_Return, Qt.Key_Enter) or (source is self.grid and event.key() == Qt.Key_Space):
                if self.grid.currentItem():
                    self.choose(self.grid.currentItem())
                return True
            if source is self.search and event.key() == Qt.Key_Down:
                self.grid.setFocus()
                return True
        return super().eventFilter(source, event)

    def choose(self, item):
        index = item.data(Qt.UserRole)
        self.combo.hidePopup()
        self.combo.setCurrentIndex(index)
        self.combo.activated.emit(index)
