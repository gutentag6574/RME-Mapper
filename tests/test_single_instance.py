"""Exercise launch handoff in separate processes with an isolated settings profile."""
from __future__ import annotations

import os
from pathlib import Path
import subprocess
import sys
import time

from PySide6.QtTest import QTest
from PySide6.QtWidgets import QDialog, QMainWindow

from rme_mapper.single_instance import SingleInstance


def test_relaunch_and_project_handoff(qapp, tmp_path, monkeypatch):
    monkeypatch.setenv("RME_MAPPER_SETTINGS_DIR", str(tmp_path))
    window = QMainWindow()
    window.current_project_path = tmp_path / "Проект 1.gpmap"
    opened = []
    window.open_project = opened.append
    primary = SingleInstance()
    assert primary.start(None)
    secondary = """
from pathlib import Path
from rme_mapper.single_instance import SingleInstance
from PySide6.QtWidgets import QApplication
import sys
app = QApplication([])
guard = SingleInstance()
assert not guard.start(Path(sys.argv[1]) if len(sys.argv)>1 else None)
"""
    def launch(*args):
        process = subprocess.Popen([sys.executable, "-c", secondary, *args])
        end = time.monotonic() + 15
        while process.poll() is None and time.monotonic() < end:
            QTest.qWait(25)
        assert process.wait(timeout=5) == 0
        QTest.qWait(50)

    dialog = QDialog(window)
    try:
        # A file may arrive before the first window has finished loading.
        launch(str(window.current_project_path))
        window.showMinimized()
        primary.attach(window)
        launch()
        assert window.isVisible() and not window.isMinimized()
        assert not opened
        dialog.setModal(True)
        dialog.show()
        path = tmp_path / "Карта 2.rmeproject"
        launch(str(path))
        assert not opened
        dialog.reject()
        QTest.qWait(350)
        assert opened == [path]
        launch(str(tmp_path / "ignored.txt"))
        assert opened == [path]
    finally:
        primary.close()
        dialog.close()
        window.close()
    next_launch = SingleInstance()
    assert next_launch.start(None)
    next_launch.close()


def test_session_recovers_after_crash(qapp, tmp_path, monkeypatch):
    monkeypatch.setenv("RME_MAPPER_SETTINGS_DIR", str(tmp_path))
    subprocess.run([sys.executable, "-c", """
from rme_mapper.single_instance import SingleInstance
from PySide6.QtWidgets import QApplication
import os
app = QApplication([])
guard = SingleInstance()
assert guard.start(None)
os._exit(0)
"""], check=True, timeout=15)
    next_launch = SingleInstance()
    assert next_launch.start(None)
    next_launch.close()
