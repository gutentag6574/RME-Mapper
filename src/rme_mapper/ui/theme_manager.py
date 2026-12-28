"""Менеджер тем оформления приложения (ThemeManager).

Предоставляет единый стиль оформления, цветовую палитру и таблицы стилей (QSS)
для согласованного, современного и быстрого интерфейса на базе Qt.
Подготовлен для поддержки тем Light, Dark и System.
"""
from __future__ import annotations


import logging
from pathlib import Path
from typing import Any

logger = logging.getLogger("rme_mapper.ui.theme")


# Цветовая палитра светлой темы
class LightPalette:
    BG_APP = "#F3F5FA"
    BG_PANEL = "#FFFFFF"
    BG_HOVER = "#F1F3FB"
    BG_ACTIVE = "#E3E7F2"
    BORDER = "#DFE3EE"
    BORDER_HOVER = "#98A1B8"
    BORDER_FOCUS = "#5456C9"
    TEXT_PRIMARY = "#1E2544"
    TEXT_SECONDARY = "#576281"
    TEXT_MUTED = "#707B95"
    TEXT_DISABLED = "#A0AEC0"
    ACCENT = "#5456C9"
    ACCENT_HOVER = "#4546BA"
    PRIMARY_BTN_BG = "#5456C9"
    PRIMARY_BTN_HOVER = "#4546BA"
    ACCENT_PRESSED = "#333587"
    ACCENT_LIGHT = "#EBEDFF"
    DANGER = "#DC2626"
    DANGER_HOVER = "#B91C1C"
    DANGER_LIGHT = "#FEF2F2"
    SELECTION_BG = "#E2E6FF"
    SELECTION_TEXT = "#373B94"
    SPLITTER_HANDLE = "#DFE3EE"
    SPLITTER_HANDLE_HOVER = "#5456C9"
    CANVAS_BG = "#E8EBF3"
    GRIDLINE = "#F1F3FB"
    ACCENT_BORDER = "#B9C1FF"
    ACCENT_HOVER_BG = "#E0E5FF"
    SCROLLBAR_HANDLE = "#CBD5E1"
    SCROLLBAR_HOVER = "#98A1B8"
    HEADER_HIGHLIGHT_BG = "#DCE2FF"
    SECTION_TITLE = "#424D67"
    STATUS_OK = "#15803D"
    STATUS_ERR = "#DC2626"
    STATUS_WARN = "#B45309"


def get_light_stylesheet(palette=None) -> str:
    """Application chrome and standard controls, using one palette per theme."""
    c = palette or LightPalette
    icons = (Path(__file__).resolve().parents[1] / "resources").as_posix()
    return f"""
    QWidget {{
        color: {c.TEXT_PRIMARY}; font-family: "Segoe UI", Arial, sans-serif; font-size: 13px;
        selection-background-color: {c.SELECTION_BG}; selection-color: {c.SELECTION_TEXT};
    }}
    QMainWindow, QDialog, QWizard, QScrollArea, QWidget#settingsPage,
    QWidget#settingsScrollViewport {{ background: {c.BG_APP}; }}
    QMenuBar, QWidget#customTitleBar {{ background: {c.BG_PANEL}; }}
    QMenuBar::item {{ padding: 5px 8px; border-radius: 5px; background: transparent; }}
    QMenuBar::item:selected, QMenuBar::item:pressed {{ background: {c.ACCENT_LIGHT}; color: {c.ACCENT}; }}
    QLabel#titleBarTitleLabel {{ color: {c.TEXT_SECONDARY}; font-size: 12px; }}
    QWidget#customTitleBar QPushButton {{
        background: transparent; border: 0; border-radius: 0; padding: 0; min-height: 0;
    }}
    QWidget#customTitleBar QPushButton:hover {{ background: {c.BG_ACTIVE}; }}
    QWidget#customTitleBar QPushButton#btnTitleClose:hover {{ background: #CF363E; }}
    QMenu, QToolTip {{
        background: {c.BG_PANEL}; color: {c.TEXT_PRIMARY}; border: 1px solid {c.BORDER}; padding: 5px;
    }}
    QMenu::item {{ padding: 7px 20px 7px 12px; border-radius: 5px; }}
    QMenu::item:selected {{ background: {c.ACCENT_LIGHT}; color: {c.ACCENT}; }}
    QMenu::item:disabled {{ color: {c.TEXT_DISABLED}; }}
    QMenu::separator {{ background: {c.BORDER}; height: 1px; margin: 4px 8px; }}
    QToolBar {{
        background: {c.BG_PANEL}; border: none; border-top: 1px solid {c.BG_ACTIVE};
        border-bottom: 1px solid {c.BORDER}; padding: 6px 10px; spacing: 3px;
    }}
    QToolBar::separator {{ width: 1px; background: {c.BORDER}; margin: 6px; }}
    QToolBar QToolButton, QWidget#measurementHUD QToolButton, QFrame#zoomControls QPushButton {{
        background: transparent; border: 1px solid transparent; border-radius: 6px;
        font-weight: 600; padding: 6px 9px; min-height: 20px;
    }}
    QToolBar QToolButton:enabled:hover, QWidget#measurementHUD QToolButton:hover,
    QFrame#zoomControls QPushButton:hover {{ background: {c.BG_HOVER}; }}
    QToolBar QToolButton#pointTool:enabled, QToolBar QToolButton:checked,
    QWidget#measurementHUD QToolButton:checked {{ background: {c.ACCENT_LIGHT}; color: {c.ACCENT}; }}
    QToolBar QToolButton::menu-indicator {{
        image: url("{icons}/down.svg"); subcontrol-origin: padding;
        subcontrol-position: center right; width: 12px; height: 12px; right: 3px;
    }}
    QToolBar QToolButton#pointTool {{ padding-right: 20px; }}
    QToolBar QToolButton#pointTool::menu-button {{
        width: 22px; background: {c.ACCENT_LIGHT}; border: none;
        border-left: 1px solid {c.BORDER}; border-top-right-radius: 6px; border-bottom-right-radius: 6px;
    }}
    QToolBar QToolButton#pointTool::menu-arrow {{
        image: url("{icons}/down.svg"); width: 12px; height: 12px;
    }}
    QToolBar QToolButton#pointTool::menu-button:hover {{ background: {c.BG_HOVER}; }}
    QListView#pointMatches {{
        color: {c.TEXT_PRIMARY}; background: {c.BG_PANEL}; border: 1px solid {c.BORDER};
        padding: 3px; outline: 0;
    }}
    QListView#pointMatches::item {{ padding: 7px; border-radius: 5px; }}
    QListView#pointMatches::item:selected {{ background: {c.ACCENT_LIGHT}; color: {c.ACCENT}; }}
    QToolBar QToolButton:disabled {{ color: {c.TEXT_DISABLED}; }}
    QStatusBar {{ background: {c.BG_PANEL}; border-top: 1px solid {c.BORDER}; }}
    QStatusBar::item {{ border: none; }}
    QStatusBar QLabel {{ font-size: 12px; color: {c.TEXT_SECONDARY}; padding: 3px 8px; }}
    QSplitter::handle {{ background: {c.SPLITTER_HANDLE}; }}
    QSplitter::handle:horizontal {{ width: 3px; }}
    QSplitter::handle:vertical {{ height: 3px; }}
    QSplitter::handle:hover {{ background: {c.ACCENT}; }}
    QDialog QLabel, QCheckBox, QRadioButton {{ color: {c.TEXT_PRIMARY}; spacing: 7px; }}
    QCheckBox:disabled, QRadioButton:disabled {{ color: {c.TEXT_DISABLED}; }}
    QGroupBox {{
        background: {c.BG_PANEL}; border: 1px solid {c.BORDER}; border-radius: 9px;
        margin-top: 12px; padding: 14px 10px 10px; font-weight: 600;
    }}
    QGroupBox::title {{ subcontrol-origin: margin; left: 10px; padding: 0 5px; color: {c.ACCENT}; }}
    QPushButton {{
        min-height: 22px; padding: 5px 12px; border-radius: 7px; border: 1px solid {c.BORDER};
        background: {c.BG_PANEL}; font-weight: 500;
    }}
    QPushButton:enabled:hover {{ background: {c.BG_HOVER}; border-color: {c.BORDER_HOVER}; }}
    QPushButton:pressed, QPushButton:checked {{ background: {c.ACCENT_LIGHT}; color: {c.ACCENT}; }}
    QPushButton:default, QPushButton#primaryAccentBtn, QPushButton#btnOpenMapCanvas {{
        background: {c.PRIMARY_BTN_BG}; border-color: {c.PRIMARY_BTN_BG}; color: white; font-weight: 600;
    }}
    QPushButton:default:hover, QPushButton#primaryAccentBtn:hover, QPushButton#btnOpenMapCanvas:hover {{
        background: {c.PRIMARY_BTN_HOVER}; border-color: {c.PRIMARY_BTN_HOVER};
    }}
    QPushButton:disabled, QPushButton#primaryAccentBtn:disabled, QLineEdit:disabled, QComboBox:disabled,
    QSpinBox:disabled, QDoubleSpinBox:disabled {{
        color: {c.TEXT_DISABLED}; background: {c.BG_APP}; border-color: {c.BORDER};
    }}
    QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox, QPlainTextEdit, QTextEdit {{
        background: {c.BG_PANEL}; color: {c.TEXT_PRIMARY}; border: 1px solid {c.BORDER};
        border-radius: 7px; padding: 5px 9px; min-height: 22px;
    }}
    QLineEdit:focus, QComboBox:focus, QSpinBox:focus, QDoubleSpinBox:focus,
    QPlainTextEdit:focus, QTextEdit:focus, QPushButton:focus, QListWidget:focus {{
        border-color: {c.BORDER_FOCUS};
    }}
    QComboBox::drop-down {{ border: none; width: 23px; }}
    QComboBox::down-arrow, QSpinBox::down-arrow, QDoubleSpinBox::down-arrow {{
        image: url("{icons}/down.svg"); width: 12px; height: 12px;
    }}
    QSpinBox::up-button, QDoubleSpinBox::up-button, QSpinBox::down-button, QDoubleSpinBox::down-button {{
        width: 20px; border: 0;
    }}
    QSpinBox::up-arrow, QDoubleSpinBox::up-arrow {{
        image: url("{icons}/up.svg"); width: 12px; height: 12px;
    }}
    QComboBox QAbstractItemView, QTreeWidget, QListWidget, QTableWidget {{
        background: {c.BG_PANEL}; color: {c.TEXT_PRIMARY}; gridline-color: {c.GRIDLINE};
        border: 1px solid {c.BORDER}; border-radius: 7px; alternate-background-color: {c.BG_HOVER};
    }}
    QHeaderView::section {{
        background: {c.BG_APP}; color: {c.TEXT_SECONDARY}; font-size: 12px; font-weight: 600;
        border: none; border-bottom: 1px solid {c.BORDER}; padding: 6px 7px;
    }}
    QTableWidget::item {{ padding: 2px 6px; }}
    QTreeWidget::item, QListWidget#overlayList::item {{ padding: 6px; }}
    QTreeWidget::item:selected, QTableWidget::item:selected, QListWidget::item:selected {{
        background: {c.SELECTION_BG}; color: {c.SELECTION_TEXT};
    }}
    QTabWidget::pane {{ border: 1px solid {c.BORDER}; background: {c.BG_PANEL}; border-radius: 8px; }}
    QTabBar::tab {{
        color: {c.TEXT_SECONDARY}; background: transparent; padding: 8px 10px;
        border-bottom: 2px solid transparent;
    }}
    QTabBar::tab:hover {{ background: {c.BG_HOVER}; }}
    QTabBar::tab:selected {{ border-bottom-color: {c.ACCENT}; color: {c.ACCENT}; font-weight: 600; }}
    QScrollBar {{ background: {c.BG_APP}; border: none; }}
    QScrollBar:vertical {{ width: 10px; }}
    QScrollBar:horizontal {{ height: 10px; }}
    QScrollBar::handle {{ background: {c.SCROLLBAR_HANDLE}; border: 2px solid {c.BG_APP}; border-radius: 5px; }}
    QScrollBar::handle:vertical {{ min-height: 26px; }}
    QScrollBar::handle:horizontal {{ min-width: 26px; }}
    QScrollBar::handle:hover {{ background: {c.SCROLLBAR_HOVER}; }}
    QScrollBar::add-line, QScrollBar::sub-line {{ width: 0; height: 0; }}
    QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}
    QSlider::groove:horizontal {{ background: {c.BG_ACTIVE}; height: 4px; border-radius: 2px; }}
    QSlider::sub-page:horizontal {{ background: {c.ACCENT}; border-radius: 2px; }}
    QSlider::handle:horizontal {{ background: {c.ACCENT}; width: 14px; margin: -5px 0; border-radius: 7px; }}
    """


class ThemeManager:
    """Менеджер тем оформления приложения."""

    THEME_LIGHT = "light"
    THEME_DARK = "dark"
    THEME_SYSTEM = "system"

    def __init__(self) -> None:
        self._current_theme = self.THEME_LIGHT
        self._theme_target_ref = None
        self._color_scheme_slot = None
        self._cleanup_slot = None

    @property
    def current_theme(self) -> str:
        return self._current_theme

    def get_available_themes(self) -> list[str]:
        return [self.THEME_LIGHT, self.THEME_DARK, self.THEME_SYSTEM]

    def _resolve_theme_name(self, theme: str | None = None) -> str:
        t = (theme or self._current_theme).lower()
        if t == self.THEME_SYSTEM:
            from PySide6.QtGui import QGuiApplication
            from PySide6.QtCore import Qt
            return self.THEME_DARK if QGuiApplication.styleHints().colorScheme() == Qt.ColorScheme.Dark else self.THEME_LIGHT
        return self.THEME_DARK if t == self.THEME_DARK else self.THEME_LIGHT

    def is_dark_theme(self, theme: str | None = None) -> bool:
        """Возвращает True, если активна (или выбрана) тёмная тема."""
        return self._resolve_theme_name(theme) == self.THEME_DARK

    def get_palette(self, theme: str | None = None):
        """Возвращает класс палитры (LightPalette или DarkPalette) для текущей темы."""
        return DarkPalette if self.is_dark_theme(theme) else LightPalette

    def get_stylesheet(self, theme: str | None = None) -> str:
        palette = self.get_palette(theme)
        return get_light_stylesheet(palette) + get_shared_widget_stylesheet(palette) + studio_styles(palette)

    def apply_theme(self, target: Any, theme: str = THEME_LIGHT) -> None:
        """Применить выбранную тему оформления к приложению или окну."""
        import weakref
        self._current_theme = theme
        self._theme_target_ref = weakref.ref(target) if target is not None else None
        is_dark = self.is_dark_theme(theme)
        qss = self.get_stylesheet(theme)
        if hasattr(target, "setStyleSheet"):
            if target.styleSheet() != qss:
                target.setStyleSheet(qss)
            from PySide6.QtWidgets import QApplication
            from rme_mapper.ui.theme_style_filter import ThemeStyleFilter
            app = QApplication.instance()
            if app:
                if not hasattr(self, "_style_filter") or self._style_filter is None:
                    self._style_filter = ThemeStyleFilter(app)
                    app.installEventFilter(self._style_filter)

                    def _cleanup_theme_hooks(*_args):
                        try:
                            import shiboken6
                            style_filter = getattr(self, "_style_filter", None)
                            if style_filter is not None and shiboken6.isValid(app) and shiboken6.isValid(style_filter):
                                app.removeEventFilter(style_filter)
                            if self._color_scheme_slot is not None and shiboken6.isValid(app):
                                try:
                                    app.styleHints().colorSchemeChanged.disconnect(self._color_scheme_slot)
                                except (RuntimeError, TypeError):
                                    pass
                        except Exception:
                            pass
                        finally:
                            self._style_filter = None
                            self._color_scheme_slot = None

                    def _on_system_scheme_changed(*_args):
                        if self.current_theme != self.THEME_SYSTEM:
                            return
                        real_target = self._theme_target_ref() if self._theme_target_ref is not None else app
                        if real_target is not None:
                            self.apply_theme(real_target, self.THEME_SYSTEM)

                    self._color_scheme_slot = _on_system_scheme_changed
                    self._cleanup_slot = _cleanup_theme_hooks
                    app.styleHints().colorSchemeChanged.connect(self._color_scheme_slot)
                    app.aboutToQuit.connect(self._cleanup_slot)
                if getattr(self, "_style_filter", None) is not None:
                    self._style_filter.apply(is_dark)
            logger.info("Тема оформления '%s' успешно применена", theme)


_THEME_MANAGER_INSTANCE: ThemeManager | None = None


def get_theme_manager() -> ThemeManager:
    global _THEME_MANAGER_INSTANCE
    if _THEME_MANAGER_INSTANCE is None:
        _THEME_MANAGER_INSTANCE = ThemeManager()
    return _THEME_MANAGER_INSTANCE


class DarkPalette(LightPalette):
    BORDER_FOCUS = "#ADB7FF"
    BG_APP = "#111827"
    BG_PANEL = "#1C2336"
    BG_HOVER = "#28314A"
    BG_ACTIVE = "#303951"
    BORDER = "#424D67"
    TEXT_PRIMARY = "#F1F3FB"
    TEXT_SECONDARY = "#CBD5E1"
    TEXT_MUTED = "#98A1B8"
    TEXT_DISABLED = "#98A1B8"
    ACCENT = "#ADB7FF"
    PRIMARY_BTN_BG = "#5456C9"
    PRIMARY_BTN_HOVER = "#686ADD"
    ACCENT_LIGHT = "#303960"
    SELECTION_BG = "#333587"
    SELECTION_TEXT = "#FFFFFF"
    DANGER_LIGHT = "#450A0A"
    DANGER = "#FCA5A5"
    SPLITTER_HANDLE = "#424D67"
    CANVAS_BG = "#101629"
    GRIDLINE = "#303951"
    ACCENT_BORDER = "#4546BA"
    ACCENT_HOVER_BG = "#333587"
    SCROLLBAR_HANDLE = "#424D67"
    SCROLLBAR_HOVER = "#64748B"
    HEADER_HIGHLIGHT_BG = "#303960"
    SECTION_TITLE = "#CBD5E1"
    STATUS_OK = "#4ADE80"
    STATUS_ERR = "#FCA5A5"
    STATUS_WARN = "#FCD34D"


def get_shared_widget_stylesheet(c):
    """Start screen, map tools and workspace panels."""
    return f"""
    QFrame#startPaper, QScrollArea#startScroll, QWidget#leftPanel, QWidget#pointsPanel,
    QWidget#propertiesPanel, QWidget#layersContainer {{ background: {c.BG_PANEL}; }}
    QLabel#emptyTitleLabel {{ font-size: 36px; font-weight: 700; color: {c.TEXT_PRIMARY}; }}
    QPushButton#btnOpenMapCanvas, QPushButton#btnOpenProjectEmpty, QPushButton#btnOnline {{
        min-height: 40px; font-size: 15px; font-weight: 600; text-align: left;
        border-radius: 10px; padding: 6px 18px;
    }}
    QPushButton#btnOnline:hover, QPushButton#btnOpenProjectEmpty:hover, QPushButton#recentFileLink:hover {{
        color: {c.ACCENT}; background: {c.ACCENT_LIGHT}; border-color: {c.ACCENT_BORDER};
    }}
    QLabel#emptyHintLabel, QLabel#overlayHint, QLabel#layersEmptyLabel {{
        color: {c.TEXT_SECONDARY}; padding: 5px 0;
    }}
    QLabel#emptySectionLabel {{ color: {c.TEXT_SECONDARY}; font-weight: 600; padding: 6px; }}
    QPushButton#recentFileLink {{
        border-color: transparent; background: transparent; text-align: left; padding: 4px 6px;
    }}
    QScrollArea#propertyScroll, QFrame#propertiesPlaceholder {{ background: {c.BG_PANEL}; border: 0; }}
    QLabel#propertiesTitle {{ font-weight: 700; font-size: 15px; padding: 2px 6px; }}
    QLabel#secCoordsLabel, QLabel#secMarkerLabel, QLabel#secZoneLabel {{
        color: {c.ACCENT}; font-weight: 600; padding: 5px 0; border-bottom: 1px solid {c.BORDER};
    }}
    QLabel#pointName {{ font-weight: 600; }}
    QToolButton#expandTable {{
        border-radius: 6px; background: {c.BG_HOVER}; color: {c.ACCENT}; padding: 4px;
    }}
    QToolButton#expandTable:hover {{ background: {c.ACCENT_LIGHT}; }}
    QTabWidget#navigator::pane {{ border: none; }}
    QTabWidget#navigator QTabBar::tab {{ padding: 8px 7px; }}
    QLabel#mapTitle, QLabel#pointsTitle {{ font-weight: 700; font-size: 14px; padding: 0 4px; }}
    QLabel#pointCountLabel, QLabel#activeToolPill {{
        background: {c.ACCENT_LIGHT}; color: {c.ACCENT}; padding: 4px 10px;
        font-size: 12px; font-weight: 600; border-radius: 10px;
    }}
    QPushButton#btnAddPoint:enabled {{ background: {c.ACCENT_LIGHT}; color: {c.ACCENT}; border-color: {c.ACCENT_BORDER}; }}
    QPushButton#btnDeletePoint:enabled:hover {{ background: {c.DANGER_LIGHT}; color: {c.DANGER}; }}
    QPushButton#btnAddPoint, QPushButton#btnEditPoint, QPushButton#btnDeletePoint {{
        font-size: 12px; padding: 4px 7px;
    }}
    QGraphicsView#mapCanvas {{ background: {c.CANVAS_BG}; border: 0; }}
    QFrame#zoomControls, QWidget#measurementHUD {{
        background: {c.BG_PANEL}; border: 1px solid {c.BORDER}; border-radius: 9px;
    }}
    QFrame#zoomControls QPushButton {{ padding: 0; font-size: 20px; color: {c.ACCENT}; }}
    QWidget#measurementHUD QToolButton {{ padding: 5px; }}
    QListWidget#settingsNavList {{ padding: 5px; }}
    QListWidget#settingsNavList::item {{ padding: 9px; border-radius: 6px; }}
    QListWidget#settingsNavList::item:hover {{ background: {c.BG_HOVER}; }}
    QListWidget#settingsNavList::item:selected {{ background: {c.ACCENT_LIGHT}; color: {c.ACCENT}; }}
    QFrame#updateNotificationBanner {{ background: {c.ACCENT_LIGHT}; border-radius: 6px; }}
    """

def studio_styles(c):
    """Shell, launcher and form controls use the same scale and state colors."""
    return f"""
    QMainWindow, QDialog, QWizard, QWizardPage, QWidget#launcherHost, QFrame#startPaper,
    QScrollArea#startScroll, QFrame#mapCanvasEmptyOverlay {{ background: {c.BG_APP}; }}
    QWidget#customTitleBar, QMenuBar#titleBarMenuBar {{
        background:{c.BG_PANEL}; border:0; border-bottom:1px solid {c.BORDER};
    }}
    QMenuBar#titleBarMenuBar::item {{ font-weight:500; color:{c.TEXT_PRIMARY};
        padding:7px 10px; margin:4px 1px; border-radius:7px; }}
    QMenuBar#titleBarMenuBar::item:selected, QMenuBar#titleBarMenuBar::item:pressed {{
        color:{c.ACCENT}; background:{c.ACCENT_LIGHT}; }}
    QLabel#titleBarTitleLabel {{font-size:12px; color:{c.TEXT_SECONDARY};font-weight:500;}}
    QToolButton#settingsGear {{background:transparent; border:0; border-radius:8px; padding:2px;}}
    QToolButton#settingsGear:hover {{background:{c.BG_ACTIVE};}}
    QMenu {{ border:1px solid {c.BORDER}; padding:6px; border-radius:9px; }}
    QMenu::item {{ min-height:20px; padding:7px 19px 7px 12px; border-radius:6px; }}
    QMenu::separator {{ margin:5px 10px; background:{c.BORDER}; }}
    QToolTip {{padding:6px 10px; background:#19213a; color:#f4f6ff; border:1px solid #343f63;}}
    QToolBar#mainToolBar {{background:#1b2440; padding:10px 7px; spacing:4px; border:0;}}
    QToolBar#mainToolBar::separator {{height:1px; background:#364161; margin:6px 4px;}}
    QToolBar#mainToolBar QToolButton {{padding:0; border:0; border-radius:9px; background:transparent;}}
    QToolBar#mainToolBar QToolButton:hover, QToolBar#mainToolBar QToolButton:pressed {{
        background:#354268; }}
    QToolBar#mainToolBar QToolButton#pointTool, QToolBar#mainToolBar QToolButton:checked {{
        background:#6062df; border:none; }}
    QToolBar#mainToolBar QToolButton#pointTool:hover {{background:#7778ee;}}
    QToolBar#mainToolBar QToolButton::menu-indicator, QToolBar#mainToolBar QToolButton#pointTool::menu-arrow {{
        image:none; width:0px; height:0px; }}
    QToolBar#mainToolBar QToolButton#pointTool::menu-button {{
        width:9px; background:transparent; border:none; }}
    QToolBar#mainToolBar QToolButton#pointTool::menu-button:hover {{background:#8587ed;}}
    QWidget#leftPanel, QWidget#pointsPanel, QWidget#propertiesPanel {{
        background:{c.BG_PANEL}; border:0; }}
    QWidget#centerPanel {{background:{c.BG_APP};}}
    QLabel#panelHeading {{ font-size:17px; font-weight:700; color:{c.TEXT_PRIMARY}; padding:3px 4px; }}
    QLabel#mapTitle {{ font-weight:600; font-size:13px; padding:0 6px; color:{c.TEXT_PRIMARY}; }}
    QFrame#launcherCard {{ background:{c.BG_PANEL}; border:1px solid {c.BORDER}; border-radius:15px; }}
    QLabel#launcherHeading, QLabel#emptySectionLabel {{
        font-size:19px; font-weight:600; color:{c.TEXT_PRIMARY}; padding:0; }}
    QFrame#dropMap {{background:{c.BG_APP}; border:1px dashed {c.ACCENT_BORDER}; border-radius:12px; }}
    QPushButton#notesLink {{ text-align:left; font-weight:600; color:{c.ACCENT}; background:transparent;
        border:0; padding:7px 2px; }}
    QPushButton#notesLink:hover {{color:{c.ACCENT};text-decoration:underline;}}
    QPushButton#btnOpenMapCanvas,QPushButton#btnOpenProjectEmpty,QPushButton#btnOnline {{
        min-height:37px; border-radius:10px; padding:7px 16px; font-weight:600; font-size:14px; }}
    QPushButton#recentFileLink {{border:0; border-radius:9px; padding:3px 6px; color:{c.TEXT_PRIMARY}; }}
    QFrame#zoomControls, QWidget#measurementHUD {{ border-radius:11px; border:1px solid {c.BORDER}; }}
    QFrame#zoomControls QPushButton:hover, QWidget#measurementHUD QToolButton:hover {{
        background:{c.ACCENT_LIGHT}; color:{c.ACCENT}; }}
    QTabWidget::pane {{ border:1px solid {c.BORDER}; border-radius:11px; background:{c.BG_PANEL}; }}
    QTabBar {{background:transparent; border:0;}}
    QTabBar::tab {{ color:{c.TEXT_SECONDARY}; background:transparent; margin:1px 2px 6px 0px;
                    border:1px solid transparent; border-radius:7px; font-weight:500; padding:7px 11px; }}
    QTabBar::tab:hover {{ background:{c.BG_HOVER};color:{c.TEXT_PRIMARY}; }}
    QTabBar::tab:selected {{ border:1px solid {c.ACCENT_BORDER}; background:{c.ACCENT_LIGHT};
                            font-weight:600; color:{c.ACCENT}; }}
    QTabWidget#navigator QTabBar::tab {{ padding:7px 4px; font-size:12px; }}
    QTabWidget#navigator QTabBar::tab:selected {{ border:1px solid transparent; }}
    QSplitter::handle {{ background:{c.BORDER}; }}
    QSplitter::handle:hover {{background:{c.ACCENT_BORDER};}}
    QSplitter::handle:horizontal {{width:2px;}}
    QSplitter::handle:vertical {{height:2px;}}
    QGroupBox {{background:{c.BG_PANEL}; border:1px solid {c.BORDER};
                border-radius:11px; padding:15px 12px 12px; margin-top:14px; font-weight:600; }}
    QGroupBox::title {{color:{c.TEXT_PRIMARY}; padding:1px 6px; left:12px; font-weight:600; }}
    QCheckBox, QRadioButton {{spacing:8px;}}
    QCheckBox::indicator, QRadioButton::indicator, QTreeWidget::indicator, QListWidget::indicator {{
        width:15px;height:15px; }}
    QPushButton {{border-radius:8px; padding:6px 12px; font-weight:600;}}
    QPushButton#newFolder, QPushButton#closeShape {{ padding:0; font-size:17px; }}
    QPushButton#btnCreateGroup, QPushButton#btnResetFilters {{ padding:4px 9px; }}
    QTextBrowser#versionBody, QTextBrowser#versionBody:focus {{
        background:{c.BG_PANEL}; border:1px solid {c.BORDER}; border-radius:12px; padding:4px; }}
    QLabel#releaseVersion {{color:{c.ACCENT};background:{c.ACCENT_LIGHT};padding:5px 10px;
        border-radius:8px; font-weight:600;}}
    QDialog QPushButton:default, QPushButton#primaryAccentBtn:enabled, QPushButton#btnAddPoint:enabled {{
        color:white; background:{c.PRIMARY_BTN_BG}; border:1px solid {c.PRIMARY_BTN_BG}; font-weight:600; }}
    QPushButton#btnAddPoint:enabled:hover, QDialog QPushButton:default:hover {{
        background:{c.PRIMARY_BTN_HOVER}; }}
    QPushButton#lockPoint, QPushButton#btnEditPoint, QPushButton#btnDeletePoint {{
        font-size:12px; padding:2px 8px; }}
    QLabel#pointCountLabel, QLabel#activeToolPill {{font-weight:600; font-size:12px; padding:4px 9px;
        background:{c.ACCENT_LIGHT};color:{c.ACCENT};border-radius:7px;}}
    QDialog QToolButton {{padding:3px; border:1px solid {c.BORDER}; border-radius:6px; background:{c.BG_PANEL}; }}
    QDialog QToolButton:hover {{background:{c.ACCENT_LIGHT};}}
    QKeySequenceEdit, QDateEdit, QTimeEdit, QTextBrowser {{background:{c.BG_PANEL};border:1px solid {c.BORDER};
        border-radius:8px; padding:6px; color:{c.TEXT_PRIMARY};}}
    QLineEdit, QComboBox,QSpinBox,QDoubleSpinBox,QTextEdit,QPlainTextEdit {{border-radius:8px;}}
    QLineEdit:hover, QComboBox:hover,QSpinBox:hover,QDoubleSpinBox:hover,QTextEdit:hover,QPlainTextEdit:hover {{
        border-color:{c.BORDER_HOVER}; }}
    QLineEdit:focus,QComboBox:focus,QSpinBox:focus,QDoubleSpinBox:focus,QTextEdit:focus,QPlainTextEdit:focus {{
        border-color:{c.ACCENT}; }}
    QComboBox {{padding-right:22px;}}
    QLineEdit#locatorInput,QComboBox#locatorMode {{min-height:22px; padding-top:6px; padding-bottom:6px;}}
    QTableView,QTreeView,QListView {{color:{c.TEXT_PRIMARY};background:{c.BG_PANEL}; border:1px solid {c.BORDER};
        border-radius:9px;outline:0; gridline-color:{c.GRIDLINE}; alternate-background-color:{c.BG_APP};}}
    QTreeWidget#objectBrowser {{border:none; padding:0;}}
    QTreeWidget#objectBrowser::item {{padding:6px 2px;}}
    QTreeWidget::item:hover,QTableView::item:hover,QListWidget::item:hover {{ background:{c.BG_HOVER}; }}
    QTreeWidget::item:selected, QTableWidget::item:selected,QListWidget::item:selected {{
        background:{c.SELECTION_BG};color:{c.SELECTION_TEXT};}}
    QHeaderView::section {{background:{c.BG_HOVER}; color:{c.TEXT_SECONDARY}; padding:7px;
        font-weight:600; border:none; border-bottom:1px solid {c.BORDER}; }}
    QHeaderView::section:hover {{ color:{c.ACCENT};background:{c.ACCENT_LIGHT};}}
    QListWidget#settingsNavList {{ padding:7px; border-radius:12px; }}
    QListWidget#settingsNavList::item {{padding:8px; border-radius:8px; margin:1px; }}
    QListWidget#settingsNavList::item:selected {{background:{c.ACCENT_LIGHT};color:{c.ACCENT};font-weight:600;}}
    QProgressBar {{border:0; background:{c.BG_ACTIVE}; text-align:center; min-height:12px;
        border-radius:6px; color:{c.TEXT_PRIMARY}; }}
    QProgressBar::chunk {{background:{c.ACCENT_BORDER}; border-radius:6px; }}
    QStatusBar {{padding:2px 5px; background:{c.BG_PANEL};}}
    """
