"""One interactive window per user profile and desktop session."""
from __future__ import annotations

import hashlib
import json
import logging
import os
from pathlib import Path
import sys
import time

from PySide6.QtCore import QLockFile, QObject, Qt, QTimer
from PySide6.QtNetwork import QLocalServer, QLocalSocket
from PySide6.QtWidgets import QApplication

log = logging.getLogger(__name__)
MAX_REQUEST = 256 * 1024


def _session() -> str:
    if sys.platform == "win32":
        import ctypes
        session = ctypes.c_uint()
        if ctypes.windll.kernel32.ProcessIdToSessionId(os.getpid(), ctypes.byref(session)):
            return str(session.value)
    return os.environ.get("XDG_SESSION_ID") or os.environ.get("DISPLAY", "")


def _grant_foreground(socket: QLocalSocket) -> None:
    # Only the foreground process can normally transfer focus on Windows.
    if sys.platform == "win32":
        import ctypes
        pid = ctypes.c_uint()
        handle = ctypes.c_void_p(int(socket.socketDescriptor()))
        if ctypes.windll.kernel32.GetNamedPipeServerProcessId(handle, ctypes.byref(pid)):
            ctypes.windll.user32.AllowSetForegroundWindow(pid.value)


class SingleInstance(QObject):
    def __init__(self) -> None:
        super().__init__()
        profile = Path(os.environ.get("RME_MAPPER_SETTINGS_DIR") or
                       os.environ.get("LOCALAPPDATA") or Path.home() / ".local" / "share")
        directory = profile.resolve() / "GeoPointMapper" / "run"
        directory.mkdir(parents=True, exist_ok=True)
        key = os.path.normcase(str(directory)) + "|" + _session()
        self.name = "GeoPointMapper-" + hashlib.sha256(key.encode()).hexdigest()[:24]
        # Named pipes can have multiple listeners on Windows. Elect one before
        # creating the server, including when two shortcuts start simultaneously.
        self.lock = QLockFile(str(directory / (self.name + ".lock")))
        self.lock.setStaleLockTime(0)
        self.server = QLocalServer(self)
        self.server.setSocketOptions(QLocalServer.UserAccessOption)
        self.server.newConnection.connect(self._receive)
        self.window = None
        self.pending: list[Path] = []
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self._open_next)

    def start(self, project: Path | None) -> bool:
        """Return True only for the process that owns the window."""
        deadline = time.monotonic() + 3
        while not self.lock.tryLock(0):
            if self.lock.error() != QLockFile.LockFailedError:
                raise OSError("Cannot create GeoPoint Mapper session lock")
            client = QLocalSocket()
            client.connectToServer(self.name)
            if client.waitForConnected(250):
                _grant_foreground(client)
                path = str(project.absolute()) if project else None
                data = json.dumps(path, ensure_ascii=False).encode("utf-8") + b"\n"
                if client.write(data) == len(data):
                    client.flush()
                    if client.bytesAvailable() or client.waitForReadyRead(1500):
                        client.readAll()
                client.disconnectFromServer()
                return False
            if time.monotonic() >= deadline:
                log.warning("The active GeoPoint Mapper window is not responding")
                return False
            time.sleep(0.05)
        if sys.platform != "win32":
            QLocalServer.removeServer(self.name)
        if not self.server.listen(self.name):
            self.lock.unlock()
            raise OSError(self.server.errorString())
        return True

    def attach(self, window) -> None:
        self.window = window
        if self.pending:
            self.timer.start(0)

    def _receive(self) -> None:
        while self.server.hasPendingConnections():
            client = self.server.nextPendingConnection()
            client.setReadBufferSize(MAX_REQUEST)
            client.disconnected.connect(client.deleteLater)
            client.readyRead.connect(self._read)
            timeout = QTimer(client)
            timeout.setSingleShot(True)
            timeout.timeout.connect(client.abort)
            timeout.start(5000)
            self._request(client)

    def _read(self) -> None:
        self._request(self.sender())

    def _request(self, client: QLocalSocket) -> None:
        if not client.canReadLine():
            if client.bytesAvailable() >= MAX_REQUEST:
                client.abort()
            return
        try:
            path = json.loads(bytes(client.readLine()).decode("utf-8"))
            if path is not None:
                if not isinstance(path, str) or "\0" in path:
                    return
                project = Path(path)
                if not project.is_absolute() or project.suffix.lower() not in (".gpmap", ".rmeproject"):
                    return
                if project not in self.pending:
                    self.pending.append(project)
        except (ValueError, RecursionError):
            return
        finally:
            client.write(b"ok")
            client.disconnectFromServer()
        window = self.window
        if window is not None and window.isMinimized():
            window.setWindowState(window.windowState() & ~Qt.WindowMinimized)
        target = QApplication.activeModalWidget() or window
        if target is not None:
            target.show()
            target.raise_()
            target.activateWindow()
        if self.pending and window is not None:
            self.timer.start(0)

    def _open_next(self) -> None:
        if not self.pending or self.window is None:
            return
        if QApplication.activeModalWidget() is not None:
            self.timer.start(200)
            return
        project = self.pending.pop(0)
        if project != self.window.current_project_path:
            # Reuse the normal save/discard/cancel prompt for modified projects.
            self.window.open_project(project)
        if self.pending:
            self.timer.start(0)

    def close(self) -> None:
        self.timer.stop()
        self.window = None
        self.server.close()
        if self.lock.isLocked():
            self.lock.unlock()
