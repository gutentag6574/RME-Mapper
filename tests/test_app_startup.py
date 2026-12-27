"""Exercise the regular entry point with a fresh profile and no network."""
import os
import subprocess
import sys
from pathlib import Path

import pytest

from rme_mapper.models.project_data import ProjectData, ProjectPointData
from rme_mapper.services.project_service import ProjectService


@pytest.mark.parametrize("with_project", [False, True])
def test_offline_start_without_activation(tmp_path, with_project):
    profile = tmp_path / "settings"
    args = []
    if with_project:
        project = tmp_path / "Тест запуска.gpmap"
        ProjectService.save_project(ProjectData(points=[
            ProjectPointData(id="A", name="Старт", latitude=51, longitude=37)
        ]), project)
        args.append(str(project))
    env = dict(os.environ, RME_MAPPER_SETTINGS_DIR=str(profile),
               RME_MAPPER_CACHE_DIR=str(tmp_path / "cache"),
               RME_DISABLE_AUTO_UPDATE_CHECK="1", QT_QPA_PLATFORM="offscreen")
    env.pop("PYTEST_CURRENT_TEST", None)
    env["PYTHONPATH"] = os.pathsep.join([str(Path(__file__).resolve().parents[1] / "src"),
                                        env.get("PYTHONPATH", "")])
    script = """
import sys
from pathlib import Path
from rme_mapper.main import main, MainWindow, QApplication
from PySide6.QtCore import QTimer
attempts = []
def offline(event, args):
    if event in ("socket.connect", "socket.getaddrinfo"):
        attempts.append(event)
        raise OSError("offline")
sys.addaudithook(offline)
app = QApplication([])
started = []
def inspect_start():
    windows = [w for w in app.topLevelWidgets() if isinstance(w, MainWindow) and w.isVisible()]
    if len(windows) == 1 and app.activeModalWidget() is None:
        window = windows[0]
        if len(sys.argv) == 1 or (window.current_project_path == Path(sys.argv[1])
                                    and window.points_panel.total_count == 1):
            started.append(True)
        window.close()
    app.exit(0)
QTimer.singleShot(900, inspect_start)
assert main() == 0
assert started and not attempts, (started, attempts)
"""
    subprocess.run([sys.executable, "-c", script, *args], env=env, check=True, timeout=45)
