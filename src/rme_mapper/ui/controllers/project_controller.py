"""Контроллер управления жизненным циклом проектов (*.gpmap / *.rmeproject)."""
from __future__ import annotations


from collections.abc import Callable
import copy
from datetime import datetime
import hashlib
import re
import shutil
import logging
from pathlib import Path
from typing import Any
import uuid

from PySide6.QtCore import QObject, QTimer

from PySide6.QtWidgets import QFileDialog, QMessageBox, QWidget

from rme_mapper.i18n import tr
from rme_mapper.maps.map_config import get_project_root
from rme_mapper.models.map_profile import MapProfile
from rme_mapper.models.project_data import ProjectData
from rme_mapper.services.map_catalog_service import MapCatalogService
from rme_mapper.services.point_service import PointService
from rme_mapper.services.project_service import ProjectService
from rme_mapper.ui.controllers.map_controller import MapController
from rme_mapper.ui.controllers.point_controller import PointController

logger = logging.getLogger("rme_mapper.ui.controllers.project_controller")


class ProjectController(QObject):
    """Контроллер операций с проектами: создание, сохранение, открытие, dirty state."""

    def __init__(
        self,
        parent_widget: QWidget,
        project_service: ProjectService,
        point_service: PointService,
        map_controller: MapController,
        point_controller: PointController,
        map_catalog_service: MapCatalogService,
        on_title_changed: Callable[[], None],
        set_status_message: Callable[[str, int], None] | None = None,
        settings_service: Any = None,
        group_service: Any = None,
        group_controller: Any = None,
    ) -> None:
        super().__init__(parent_widget)
        self._parent = parent_widget
        self._project_service = project_service
        self._point_service = point_service
        self._map_controller = map_controller
        self._point_controller = point_controller
        self._map_catalog_service = map_catalog_service
        self._on_title_changed = on_title_changed
        self._set_status_message = set_status_message
        self._settings_service = settings_service
        self._group_service = group_service
        self._group_controller = group_controller

        # Владение состоянием проекта
        self._current_project_path: Path | None = None
        self._is_modified: bool = False
        self._project_loaded: bool = False
        self._unsupported_map_data: Any = None
        self.skipped_points = []

        # Таймер аварийного снимка (debounce 3 секунды)
        self._recovery_timer = QTimer(self)
        self._recovery_timer.setSingleShot(True)
        self._recovery_timer.setInterval(3000)
        self._recovery_timer.timeout.connect(self._save_recovery_snapshot_worker)
        self._version_timer = QTimer(self)
        self._version_timer.setSingleShot(True)
        self._version_timer.timeout.connect(self._save_version)

    def set_group_service(self, service: Any) -> None:
        self._group_service = service

    def set_group_controller(self, controller: Any) -> None:
        self._group_controller = controller


    @property
    def current_project_path(self) -> Path | None:
        return self._current_project_path

    @current_project_path.setter
    def current_project_path(self, path: Path | None) -> None:
        self._current_project_path = path
        self._on_title_changed()

    @property
    def is_modified(self) -> bool:
        return self._is_modified

    @is_modified.setter
    def is_modified(self, modified: bool) -> None:
        self.set_modified(modified)

    @property
    def project_loaded(self) -> bool:
        return self._project_loaded

    @project_loaded.setter
    def project_loaded(self, loaded: bool) -> None:
        self._project_loaded = loaded

    @property
    def is_project_active(self) -> bool:
        """Активен ли проект."""
        return self._project_loaded or self._is_modified or self._current_project_path is not None

    def new_project(self) -> bool:
        """Алиас для new_project_workflow."""
        return self.new_project_workflow()

    def open_project_from_path(self, file_path: Path | str) -> bool:
        """Алиас для open_project_workflow с заданным путем."""
        return self.open_project_workflow(file_path=file_path)

    def _set_status(self, text: str, timeout: int = 0) -> None:
        if self._set_status_message:
            self._set_status_message(text, timeout)

    def set_modified(self, modified: bool = True) -> None:
        """Установка флага изменений и уведомление об обновлении заголовка."""
        self._is_modified = modified
        if modified:
            self._project_loaded = True
            if hasattr(self, "_recovery_timer") and (not self._settings_service or self._settings_service._get_bool("recovery/enabled", True)):
                self._recovery_timer.start()
                if self._current_project_path and not self._version_timer.isActive():
                    minutes = self._settings_service.get_integer("recovery/minutes", 5, 1, 120) if self._settings_service else 5
                    self._version_timer.start(minutes * 60000)
        else:
            if hasattr(self, "_recovery_timer"):
                self._recovery_timer.stop()
                self._version_timer.stop()
        self._on_title_changed()

    def _snapshot(self, folder: Path | None) -> ProjectData:
        points = self._point_service.get_points()
        profile = self._map_controller.active_profile
        groups = self._group_service.list_groups() if self._group_service else []
        preserve_map = self._unsupported_map_data if (profile is None and not self._map_controller.map_path) else None
        return self._project_service.build_project_data(
            map_path=self._map_controller.map_path,
            layers=self._map_controller.loaded_layers,
            points=points,
            map_id=profile.id if profile else "",
            map_profile=profile,
            groups=groups,
            preserve_map_data=preserve_map,
            project_dir=folder,
        )

    @staticmethod
    def _history_folder(path: Path) -> Path:
        key = hashlib.sha256(str(path.resolve()).casefold().encode()).hexdigest()
        return ProjectService.get_recovery_snapshot_path().parent / "history" / key

    @classmethod
    def backups(cls, path: Path) -> list[Path]:
        folder = cls._history_folder(path)
        return sorted((p for p in folder.glob("*.gpmap") if re.fullmatch(r"\d{8}-\d{6}-\d{6}", p.stem)), reverse=True)

    def _write_version(self, path: Path, previous: Path | None = None) -> None:
        folder = self._history_folder(path)
        folder.mkdir(parents=True, exist_ok=True)
        name = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
        target = folder / (name + ".gpmap")
        if previous is not None:
            tmp = target.with_suffix(".tmp")
            try:
                shutil.copyfile(previous, tmp)
                tmp.replace(target)
            finally:
                tmp.unlink(missing_ok=True)
        else:
            # Keep all map paths relative to the original project.
            self._project_service.save_project(self._snapshot(path.parent), target, create_backup=False)
        for old in self.backups(path)[10:]:
            old.unlink(missing_ok=True)

    def _archive_previous(self, path: Path) -> bool:
        try:
            self._write_version(path, path.with_name(path.name + ".bak"))
            return True
        except OSError as exc:
            logger.warning("Не удалось сохранить копию: %s", exc)
            return False

    def _save_version(self):
        path = self._current_project_path
        if not path or not self._is_modified:
            return
        if self._settings_service and not self._settings_service._get_bool("recovery/enabled", True):
            return
        try:
            self._write_version(path)
        except (OSError, ValueError, TypeError) as exc:
            logger.warning("Не удалось сохранить версию: %s", exc)
            self._set_status(tr("tools.backup_error"), 6000)

    def restore_backup(self, backup: Path) -> bool:
        path = self._current_project_path
        if not path or backup not in self.backups(path):
            return False
        try:
            project = self._project_service.load_project(backup)
            if not self.maybe_save_prompt(tr("tools.history")):
                return False
            if not self._resolve_and_apply_project(project, path):
                return False
            self._current_project_path = path
            self._point_controller.undo_manager.invalidate_clean_state()
            self.set_modified(True)
            self._set_status(tr("tools.restored"), 6000)
            return True
        except (OSError, ValueError, TypeError) as exc:
            QMessageBox.warning(self._parent, tr("dialog.open_project_error_title"), str(exc))
            return False

    def _save_recovery_snapshot_worker(self) -> None:
        """Фоновое сохранение снимка аварийного восстановления при наличии изменений."""
        if not self._is_modified:
            return
        try:
            project_data = self._snapshot(self._current_project_path.parent if self._current_project_path else None)
            curr_path = str(self._current_project_path) if self._current_project_path else None
            self._project_service.save_recovery_snapshot(project_data, curr_path)
        except Exception as e:
            logger.warning("Не удалось сохранить аварийный снимок: %s", e)

    def cleanup_on_exit(self) -> None:
        """Очистка таймеров и удаление аварийных снимков при штатном завершении работы."""
        if hasattr(self, "_recovery_timer"):
            self._recovery_timer.stop()
            self._version_timer.stop()
        self._project_service.clear_recovery_snapshot()

    def maybe_save_prompt(self, action_name: str | None = None) -> bool:
        """Запрос сохранения при наличии несохраненных изменений.

        Возвращает:
            True — продолжить действие.
            False — отменить действие.
        """
        if not self._is_modified:
            return True

        if action_name is None:
            action_name = tr("dialog.unsaved_action_exit")

        proj_name = self._current_project_path.name if self._current_project_path else tr("project.untitled")
        reply = QMessageBox.question(
            self._parent,
            tr("dialog.unsaved_title"),
            tr("dialog.unsaved_text", name=proj_name, action=action_name),
            QMessageBox.StandardButton.Save | QMessageBox.StandardButton.Discard | QMessageBox.StandardButton.Cancel,
            QMessageBox.StandardButton.Save,
        )

        if reply == QMessageBox.StandardButton.Save:
            return self.save_project_workflow()
        elif reply == QMessageBox.StandardButton.Discard:
            return True
        else:  # Cancel
            return False

    def new_project_workflow(self) -> bool:
        """Сценарий создания нового пустого проекта."""
        if not self.maybe_save_prompt(tr("dialog.unsaved_action_new")):
            return False

        self._point_controller.clear_all_points()
        if self._group_controller:
            self._group_controller.clear_all_groups()
        self._map_controller.unload_map()
        self._current_project_path = None
        self.skipped_points = []
        self._project_loaded = False
        self._unsupported_map_data = None
        self.set_modified(False)
        self._project_service.clear_recovery_snapshot()
        self._set_status(tr("status.no_map"))
        logger.info("Создан новый проект")
        return True

    def save_project_workflow(self) -> bool:
        """Сохранение проекта в текущий файл или вызов Save As."""
        if self._current_project_path is None:
            return self.save_project_as_workflow()
        return self._do_save(self._current_project_path)

    def save_project_as_workflow(self, file_path: Path | str | None = None) -> bool:
        """Сохранение проекта с выбором файла через диалог."""
        if file_path is None:
            initial_dir = (
                str(self._current_project_path.parent)
                if self._current_project_path
                else (self._settings_service.get_last_project_directory(check_exists=True) if self._settings_service else "")
            )
            chosen, _ = QFileDialog.getSaveFileName(
                self._parent,
                tr("dialog.save_project_title"),
                initial_dir,
                tr("filter.project_files"),
            )
            if not chosen:
                return False
            path = Path(chosen)
        else:
            path = Path(file_path)

        if path.suffix.lower() not in (".gpmap", ".rmeproject"):
            path = path.with_suffix(".gpmap")

        return self._do_save(path)

    def _do_save(self, path: Path) -> bool:
        """Сериализация данных проекта и атомарная запись на диск."""
        try:
            if self.skipped_points and path == self._current_project_path:
                from rme_mapper.ui.attachments import words
                if QMessageBox.question(self._parent, words("Пропущенные точки", "Skipped points"),
                    words("При открытии часть точек не загрузилась. Перезаписать проект без них?",
                          "Some points were skipped. Overwrite this project without them?"),
                    QMessageBox.Yes | QMessageBox.No, QMessageBox.No) != QMessageBox.Yes:
                    return False
            project_data = self._snapshot(path.parent)
            previous = path.is_file()
            saved_path = self._project_service.save_project(project_data, path)
            archived = not previous or self._archive_previous(saved_path)
            self._current_project_path = saved_path
            self.skipped_points = []
            if hasattr(self._parent, "extra_actions"):
                from rme_mapper.ui.workspace_actions import remember_view
                remember_view(self._parent, saved_path)
            self._project_loaded = True
            self.set_modified(False)
            if hasattr(self._point_controller, "undo_manager"):
                self._point_controller.undo_manager.mark_clean()
            self._project_service.clear_recovery_snapshot()
            if self._settings_service:
                self._settings_service.add_recent_project(str(saved_path))
                self._settings_service.set_last_project_directory(str(saved_path))
            if archived:
                self._set_status(tr("status.project_saved", path=saved_path.name), 3000)
            else:
                self._set_status(tr("tools.backup_error"), 6000)
            logger.info("Проект успешно сохранен в %s", saved_path)
            return True
        except Exception as e:
            logger.exception("Ошибка при сохранении проекта в %s: %s", path, e)
            QMessageBox.critical(
                self._parent,
                tr("dialog.error_title"),
                tr("msg.save_project_error", err=str(e)),
            )
            return False

    def open_project_workflow(self, file_path: Path | str | None = None) -> bool:
        """Открытие проекта из файла *.gpmap или *.rmeproject."""
        if not self.maybe_save_prompt(tr("dialog.unsaved_action_open")):
            return False

        if not file_path:
            initial_dir = (
                str(self._current_project_path.parent)
                if self._current_project_path
                else (self._settings_service.get_last_project_directory(check_exists=True) if self._settings_service else "")
            )
            selected_file, _ = QFileDialog.getOpenFileName(
                self._parent,
                tr("dialog.open_project_title"),
                initial_dir,
                tr("filter.project_files_all"),
            )
            if not selected_file:
                return False
            path = Path(selected_file)
        else:
            path = Path(file_path)

        try:
            project = self._project_service.load_project(path)
        except Exception as e:
            logger.exception("Ошибка открытия проекта из %s: %s", path, e)
            QMessageBox.critical(
                self._parent,
                tr("dialog.open_project_error_title"),
                tr("msg.open_project_error", path=str(path), err=str(e)),
            )
            return False

        if not self._resolve_and_apply_project(project, path):
            return False

        self._current_project_path = path
        if hasattr(self._parent, "extra_actions"):
            from rme_mapper.ui.workspace_actions import remember_view
            QTimer.singleShot(400, self._parent, lambda: remember_view(self._parent, path, True)
                              if self.current_project_path == path else None)
        self._project_loaded = True
        self.set_modified(False)
        if hasattr(self._point_controller, "undo_manager"):
            self._point_controller.undo_manager.clear()
            self._point_controller.undo_manager.mark_clean()
        self._project_service.clear_recovery_snapshot()
        if self._settings_service:
            self._settings_service.add_recent_project(str(path))
            self._settings_service.set_last_project_directory(str(path))
        if self.skipped_points:
            from rme_mapper.ui.attachments import words
            self._set_status(words("Часть точек пропущена. Откройте «Инструменты» → «Проверить проект».",
                                   "Some points were skipped. Use Tools → Check project."), 12000)
        else:
            self._set_status(tr("status.project_opened", name=path.name), 3000)
        logger.info("Проект открыт: %s (%d точек)", path, len(project.points))
        return True

    def restore_recovery_snapshot(self) -> bool:
        """Восстановление проекта из аварийного снимка."""
        try:
            project, curr_path = self._project_service.load_recovery_snapshot()
            path_obj = Path(curr_path) if curr_path else None
            if not self._resolve_and_apply_project(project, path_obj):
                return False
            self._current_project_path = path_obj
            self._project_loaded = True
            self.set_modified(True)
            self._set_status(tr("dialog.recovery_title"), 3000)
            return True
        except Exception as e:
            logger.exception("Ошибка восстановления из аварийного снимка: %s", e)
            raise

    def _resolve_and_apply_project(self, project: ProjectData, path: Path | None) -> bool:
        """Разрешение связанных слоев карты и применение структуры проекта."""
        from rme_mapper.services.runtime_capabilities import RuntimeCapabilities

        overlay_base = path.parent if path else get_project_root()
        for point in project.points:
            point.attachments = [str(overlay_base / name) for name in point.attachments]
        from rme_mapper.models.project_data import attachment_paths
        for shape in project.map.annotations:
            if "attachments" in shape:
                shape["attachments"] = [str(overlay_base / name) for name in attachment_paths(shape)]
        restored_overlays = copy.deepcopy(project.map.raster_overlays)
        for item in restored_overlays:
            if not item.get("path"):
                continue
            source = Path(item["path"])
            if not source.is_absolute():
                candidate = overlay_base / source
                # Older files may store paths relative to the application.
                if not candidate.is_file() and (get_project_root() / source).is_file():
                    candidate = get_project_root() / source
                item["path"] = str(candidate.resolve())

        if project.map.source_type == "online_xyz":
            if not RuntimeCapabilities.supports_online_maps():
                logger.warning(
                    "Онлайн-карты недоступны в текущей конфигурации (требуется безопасный TLS). "
                    "Проект открыт без базовой подложки, метаданные сохранены."
                )
                self._unsupported_map_data = project.map
                self._map_controller.unload_map()
                self.apply_project_data(project)
                self._set_status(tr("status.online_maps_unsupported"), 5000)
                return True

            online_prof = MapProfile(
                id=project.map.map_id or f"online_{project.map.provider_id or 'osm_standard'}",
                name=project.map.name or "Online Map",
                source_type="online_xyz",
                source_path="",
                crs="EPSG:3857",
                provider_id=project.map.provider_id or "osm_standard",
                map_type=project.map.map_type,
            )
            self._unsupported_map_data = None
            online_prof.raster_overlays = copy.deepcopy(restored_overlays)
            online_prof.bookmarks = copy.deepcopy(project.map.bookmarks)
            online_prof.annotations = copy.deepcopy(project.map.annotations)
            online_prof.drawing_folders = list(project.map.drawing_folders)
            self._map_controller.load_map(online_prof)
            self.apply_project_data(project)
            return True

        if project.map.source_type == "geotiff" and not RuntimeCapabilities.supports_geotiff():
            logger.warning(
                "Растровые карты GeoTIFF недоступны в текущей конфигурации. "
                "Проект открыт без базовой подложки, метаданные сохранены."
            )
            self._unsupported_map_data = project.map
            self._map_controller.unload_map()
            self.apply_project_data(project)
            self._set_status(tr("status.geotiff_unsupported"), 5000)
            return True

        if project.map.source_type == "geopackage" and not RuntimeCapabilities.supports_geopackage():
            logger.warning(
                "Карты GeoPackage недоступны в текущей конфигурации. "
                "Проект открыт без базовой подложки, метаданные сохранены."
            )
            self._unsupported_map_data = project.map
            self._map_controller.unload_map()
            self.apply_project_data(project)
            self._set_status(tr("status.geopackage_unsupported"), 5000)
            return True

        target_map_path: Path | None = None
        target_profile: MapProfile | None = None

        if project.map.map_id:
            catalog_profile = self._map_catalog_service.get_profile(project.map.map_id)
            target_profile = copy.deepcopy(catalog_profile) if catalog_profile is not None else None
            if target_profile:
                target_map_path = target_profile.get_absolute_source_path()

        if not target_map_path and project.map.relative_path:
            p = Path(project.map.relative_path)
            if p.is_absolute() and p.exists():
                target_map_path = p
            elif path and (path.parent / p).exists():
                target_map_path = (path.parent / p).resolve()
            elif (get_project_root() / p).exists():
                target_map_path = (get_project_root() / p).resolve()
            elif p.exists():
                target_map_path = p.resolve()

        has_map_reference = bool(project.map.map_id or project.map.relative_path)

        if has_map_reference and (target_map_path is None or not target_map_path.exists()):
            msg_box = QMessageBox(self._parent)
            msg_box.setWindowTitle(tr("dialog.map_not_found_title"))
            msg_box.setIcon(QMessageBox.Icon.Warning)
            map_name_display = project.map.name or project.map.relative_path or project.map.map_id
            msg_box.setText(tr("dialog.map_not_found_text", name=map_name_display))
            btn_find = msg_box.addButton(tr("dialog.map_not_found_find"), QMessageBox.ButtonRole.ActionRole)
            btn_no_map = msg_box.addButton(tr("dialog.map_not_found_open_without"), QMessageBox.ButtonRole.ActionRole)
            btn_cancel = msg_box.addButton(tr("btn.cancel"), QMessageBox.ButtonRole.RejectRole)
            msg_box.setDefaultButton(btn_find)
            msg_box.exec()

            clicked = msg_box.clickedButton()
            if clicked == btn_cancel:
                return False
            elif clicked == btn_find:
                dir_for_search = str(path.parent) if path else str(get_project_root())
                map_filter = tr("dialog.map.filter_maps") or "Файлы карт (*.gpkg *.tif *.tiff *.png *.jpg *.jpeg);;Все файлы (*.*)"
                chosen, _ = QFileDialog.getOpenFileName(
                    self._parent,
                    tr("dialog.locate_map_title"),
                    dir_for_search,
                    map_filter,
                )
                if not chosen:
                    return False
                target_map_path = Path(chosen)
                target_profile = None
                self._unsupported_map_data = None
            else:  # btn_no_map
                target_map_path = None
                target_profile = None
                self._unsupported_map_data = project.map

        if target_profile:
            target_profile.raster_overlays = copy.deepcopy(restored_overlays)
            target_profile.bookmarks = copy.deepcopy(project.map.bookmarks)
            target_profile.annotations = copy.deepcopy(project.map.annotations)
            target_profile.drawing_folders = list(project.map.drawing_folders)
            self._unsupported_map_data = None
            self._map_controller.load_map(target_profile)
        elif target_map_path and target_map_path.exists():
            self._unsupported_map_data = None
            s_type = project.map.source_type or ("geotiff" if target_map_path.suffix.lower() in (".tif", ".tiff") else "geopackage")
            if project.map.layers or s_type in ("geotiff", "georeferenced_image"):
                runtime_prof = MapProfile(
                    id=project.map.map_id or f"runtime_{uuid.uuid4().hex[:8]}",
                    name=project.map.name or target_map_path.stem,
                    source_type=s_type,
                    source_path=str(target_map_path),
                    base_dir=target_map_path.parent,
                    crs=project.map.crs,
                    boundary_layer=project.map.boundary_layer,
                    layers=project.map.layers,
                    affine_transform=project.map.affine_transform,
                    control_points=project.map.control_points,
                    transformation_type=project.map.transformation_type,
                    raster_overlays=copy.deepcopy(restored_overlays),
                    bookmarks=copy.deepcopy(project.map.bookmarks),
                    annotations=copy.deepcopy(project.map.annotations),
                    drawing_folders=list(project.map.drawing_folders),
                )
                self._map_controller.load_map(runtime_prof)
            else:
                self._map_controller.load_map(target_map_path)
        else:
            self._map_controller.unload_map()

        self.apply_project_data(project)
        return True


    def apply_project_data(self, project: ProjectData) -> None:
        """Восстановление состояния карты, видимости слоев, точек, зон и групп из проекта."""
        self.skipped_points = list(getattr(project, "skipped_points", []))
        # 1. Очищаем существующие точки и группы
        self._point_controller.clear_all_points()
        if self._group_controller:
            self._group_controller.apply_project_groups(project.groups)

        # 2. Восстанавливаем видимость слоев
        for layer in self._map_controller.loaded_layers:
            vis = None
            if layer.id in project.layers:
                vis = project.layers[layer.id]
            elif hasattr(layer, "role") and hasattr(layer.role, "value") and layer.role.value in project.layers:
                vis = project.layers[layer.role.value]

            if vis is not None:
                self._map_controller.set_layer_visibility(layer.id, vis)

        # 3. Восстанавливаем точки и зоны
        if project.points:
            pts_to_add = [pt_data.to_map_point() for pt_data in project.points]
            added_pts = self._point_service.add_points_bulk(pts_to_add)
            self._point_controller.render_points_batch(added_pts)
            self._point_controller.populate_points_table_batch(added_pts)

        if self._group_controller:
            self._group_controller.refresh_groups_ui()
