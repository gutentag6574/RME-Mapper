"""Application navigation and visual hierarchy shared by all workspaces."""
from __future__ import annotations

from PySide6.QtCore import Qt,QSize
from PySide6.QtWidgets import QToolButton,QLabel
from rme_mapper.ui.attachments import words as t
from .icon_factory import render_toolbar_icon
from .theme_manager import get_theme_manager


def assemble(w):
    # Reuse the commands (including shortcuts and undo state) across menus.
    bar=w.menuBar()
    draw=w.drawing
    for submenu in (w.coords_menu,w.import_menu,w.export_menu,draw.menu,w.settings_menu):
        bar.removeAction(submenu.menuAction())
    w.file_menu.insertMenu(w.bundle_action,w.import_menu)
    w.file_menu.insertMenu(w.bundle_action,w.export_menu)
    w.file_menu.insertSeparator(w.import_menu.menuAction())
    w.import_menu.removeAction(w.field_import_action)
    w.map_menu.addSeparator()
    w.map_menu.addMenu(w.measure_tools)
    w.map_menu.addMenu(w.bookmark_menu)
    w.map_menu.addMenu(w.point_labels_menu)
    w.measure_tools.menuAction().setIconVisibleInMenu(False)
    w.bookmark_menu.menuAction().setIconVisibleInMenu(False)
    w.point_labels_menu.menuAction().setIconVisibleInMenu(False)
    for act in list(w.tools_menu.actions()):
        w.tools_menu.removeAction(act)
    w.tools_menu.addMenu(w.coords_menu)
    w.tools_menu.addMenu(draw.menu)
    w.tools_menu.addSeparator()
    for key in ("layers","find","copy","paste","duplicate","delete"):
        a=draw.actions[key]
        draw.menu.removeAction(a)
        w.tools_menu.addAction(a)
    for k in ("route_pts","hull","nearest","icons"):
        if draw.actions[k] not in w.coords_menu.actions():
            w.coords_menu.addAction(draw.actions[k])
    for a in (w.number_action,w.shift_action,w.duplicates_action):
        if a not in w.coords_menu.actions():
            w.coords_menu.addAction(a)
    w.tools_menu.addSeparator()
    w.tools_menu.addAction(w.inspect_action)
    w.tools_menu.addAction(draw.actions["stats"])
    w.view_menu.addSeparator()
    w.settings_menu.addSeparator()
    w.settings_menu.addAction(w.help_about_action)
    w.settings_menu.addAction(w.about_action)
    w.view_menu.addMenu(w.settings_menu)
    w.map_canvas.launcher_notes.clicked.connect(w._show_release_notes)
    w.draw_menu_action=draw.menu.menuAction()
    w.draw_menu_action.setIconVisibleInMenu(False)
    w.main_toolbar.insertAction(w.measure_tools_action if w.measure_tools_action in w.main_toolbar.actions()
        else w.toolbar_spacer,w.draw_menu_action)
    w.toolbar_keys["draw_menu_action"]=w.draw_menu_action
    w.toolbar_defaults.append(w.draw_menu_action)
    if w._settings_service._get_string_list("ui/tool_order"):
        from .workspace_actions import apply_toolbar
        apply_toolbar(w)
    w.title_bar.settings.setDefaultAction(w.preferences_action)
    w.title_bar.settings.setToolButtonStyle(Qt.ToolButtonIconOnly)
    w.title_bar.settings.setCursor(Qt.PointingHandCursor)
    w.navigation_bar.setObjectName("locatorBar")
    w.navigate_edit.setObjectName("locatorInput")
    w.navigate_mode.setObjectName("locatorMode")
    w.navigation_bar.layout().setContentsMargins(2,1,2,4)
    w.navigation_bar.layout().setSpacing(8)
    w.navigate_edit.setMinimumWidth(85)
    w.navigate_mode.setMinimumWidth(212)
    w.map_title_label.setMaximumWidth(210)
    w.left_panel.layout().setContentsMargins(9,10,9,10)
    w.navigation_tabs.tabBar().setExpanding(True)
    w.navigation_tabs.setDocumentMode(True)
    w.navigation_tabs.tabBar().setDrawBase(False)
    w.navigation_tabs.setUsesScrollButtons(True)
    w.navigation_tabs.setElideMode(Qt.ElideNone)
    w.map_canvas.setFrameShape(w.map_canvas.Shape.NoFrame)
    w.drawing.tree.setObjectName("objectBrowser")
    w.drawing.tree.setAlternatingRowColors(False)
    w.points_panel.points_table.setShowGrid(False)
    w.points_panel.points_table.setAlternatingRowColors(True)
    w.points_panel.points_table.verticalHeader().setDefaultSectionSize(32)
    w.points_panel.btn_lock.setObjectName("lockPoint")
    w.navigation_bar.layout().insertWidget(0,w.active_mode_label)
    w.project_heading=QLabel()
    w.project_heading.setObjectName("panelHeading")
    w.left_panel.layout().insertWidget(0,w.project_heading)
    w.left_panel.layout().setSpacing(9)
    w.navigation_tabs.currentChanged.connect(w._refresh_panel_title)
    localize(w)
    recolor(w)
    style_tools(w)


def localize(w):
    w.tools_menu.setTitle(t("Объекты","Objects"))
    w.measure_tools.setTitle(t("Измерить","Measure"))
    w.point_labels_menu.setTitle(t("Подписи точек","Point labels"))
    w.map_canvas.launcher_notes.setToolTip(t("История изменений","Release notes"))
    w.title_bar.settings.setToolTip(t("Настройки","Settings")+"   Ctrl+,")
    w.drawing.actions["import"].setText(t("Треки и фигуры…","Tracks and shapes…"))
    w._refresh_panel_title()
    style_tools(w)


def style_tools(w):
    if not hasattr(w,"drawing"):
        return
    tb=w.main_toolbar
    for a in tb.actions():
        btn=tb.widgetForAction(a)
        if not isinstance(btn,QToolButton):
            continue
        btn.setToolButtonStyle(Qt.ToolButtonIconOnly)
        btn.setCursor(Qt.PointingHandCursor)
        btn.setFixedSize(40,38)
        btn.setIconSize(QSize(20,20))
        if a.menu():
            btn.setPopupMode(QToolButton.InstantPopup)
        if a==w.add_pt_action:
            btn.setMenu(w.point_tools)
            btn.setPopupMode(QToolButton.MenuButtonPopup)
        label=a.text().replace("&","") or a.iconText()
        keys=a.shortcut().toString()
        btn.setToolTip(label+("   "+keys if keys else ""))
        btn.setAccessibleName(label)
    tb.updateGeometry()


def recolor(w):
    c=get_theme_manager().get_palette()
    w.title_bar.settings.setIcon(render_toolbar_icon("settings",c.TEXT_SECONDARY))
    w.draw_menu_action.setIcon(render_toolbar_icon("pencil","#e4e9ff"))
    w.drawing.palette_changed(c)
    w.map_canvas.refresh_control_icons(c.ACCENT)
