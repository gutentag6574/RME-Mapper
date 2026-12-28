"""Проверка обновлений при сбоях DNS и ограничении запросов GitHub."""
import io
import json
import socket
import ssl
import urllib.error
from unittest.mock import Mock

import pytest
from PySide6.QtCore import QEventLoop, QTimer
from PySide6.QtWidgets import QWidget
from shiboken6 import delete

from rme_mapper.i18n import tr
from rme_mapper.i18n.translations_en import TRANSLATIONS_EN
from rme_mapper.i18n.translations_ru import TRANSLATIONS_RU
from rme_mapper.services import update_service as updates
from rme_mapper.services.app_settings_service import AppSettingsService
from rme_mapper.ui.settings_dialog import SettingsDialog
from rme_mapper.ui.update_controller import UpdateController


def _page(tag="v2.1.0"):
    response = io.BytesIO()
    response.geturl = lambda: f"{updates.RELEASES_HTML_URL}/tag/{tag}"
    return response


def _dns_error():
    return urllib.error.URLError(socket.gaierror(11001, "getaddrinfo failed"))


@pytest.mark.parametrize("messages", [TRANSLATIONS_RU, TRANSLATIONS_EN])
def test_network_messages_are_translated(messages):
    for code in ("network_error", "dns_error", "timeout", "tls_error"):
        assert messages[f"updates.{code}"].strip()
        assert TRANSLATIONS_RU[f"updates.{code}"] != TRANSLATIONS_EN[f"updates.{code}"]


@pytest.mark.parametrize("status", [403, 429, 503])
@pytest.mark.parametrize("mode", [updates.INSTALL_MODE_INSTALLED, updates.INSTALL_MODE_PORTABLE])
def test_fallback_pins_checked_assets(status, mode):
    name = updates.expected_asset_name_for_mode("2.1.0", mode)
    manifest = {"version": "2.1.0", "artifacts": [{"name": name, "size_bytes": 17, "sha256": "a" * 64}]}
    manifest["release_notes"] = {"ru": "Notes 2.1.0", "en": "Notes 2.1.0"}
    opener = Mock(side_effect=[
        urllib.error.HTTPError(updates.RELEASES_API_URL, status, "", {}, None),
        _page(),
        io.BytesIO(json.dumps(manifest).encode()),
    ])
    result = updates.UpdateService(current_version="2.0.0", install_mode=mode, urlopen_func=opener).check_for_updates()
    assert result.status == "update_available"
    base = updates.RELEASES_HTML_URL
    assert [call.args[0].full_url for call in opener.call_args_list] == [
        updates.RELEASES_API_URL, f"{base}/latest", f"{base}/download/v2.1.0/release_manifest.json",
    ]
    assert result.info.target_asset.download_url == f"{base}/download/v2.1.0/{name}"
    assert result.info.expected_sha256 == "a" * 64 and result.info.expected_size == 17
    assert result.info.notes == "Notes 2.1.0"


@pytest.mark.parametrize("language, phrase", [("ru", "Запуск приложения и значки Windows"), ("en", "Starting the app and Windows icons")])
def test_installed_notes_are_available_offline(qapp, language, phrase):
    from PySide6.QtWidgets import QTextBrowser
    from rme_mapper.i18n import get_language, set_language
    from rme_mapper.ui.update_controller import ReleaseNotesDialog

    previous = get_language()
    try:
        set_language(language)
        settings = SettingsDialog(AppSettingsService(), initial_section="updates")
        settings.show()
        opened = []

        def capture():
            dialog = qapp.activeModalWidget()
            if isinstance(dialog, ReleaseNotesDialog):
                opened.append(dialog.findChild(QTextBrowser).toPlainText())
                dialog.accept()

        QTimer.singleShot(0, capture)
        settings.btn_installed_notes.click()
        from pathlib import Path
        from PySide6.QtGui import QTextDocument
        from rme_mapper.app_info import APP_VERSION

        notes = Path(__file__).parents[1] / "src/rme_mapper/resources/notes" / f"{APP_VERSION}.{language}.md"
        expected = QTextDocument()
        expected.setMarkdown(notes.read_text(encoding="utf-8"))
        assert phrase in opened[0] and opened[0] == expected.toPlainText()
        settings.close()
    finally:
        set_language(previous)


def test_transient_dns_and_unavailable_api(monkeypatch):
    monkeypatch.setattr(updates.time, "sleep", lambda _: None)
    for responses in (
        [_dns_error(), io.BytesIO(b'[{"tag_name":"2.1.0"}]')],
        [_dns_error(), _dns_error(), _page("2.1.0")],
    ):
        opener = Mock(side_effect=responses)
        result = updates.UpdateService(current_version="2.1.0", urlopen_func=opener).check_for_updates()
        assert result.status == "up_to_date"
        assert opener.call_count == len(responses)


def test_bad_fallback_tag_and_manifest_are_rejected():
    bad_page = io.BytesIO()
    bad_page.geturl = lambda: "https://example.com/releases/tag/2.1.0"
    for responses, code in (
        ([TimeoutError(), bad_page], "invalid_release"),
        ([TimeoutError(), _page("2.1.0-rc1")], "invalid_release"),
        ([TimeoutError(), _page(), io.BytesIO(b'{"version":"2.0.0"}')], "manifest_version_mismatch"),
        ([urllib.error.URLError(ssl.SSLError())], "tls_error"),
    ):
        svc = updates.UpdateService(current_version="2.0.0", install_mode=updates.INSTALL_MODE_INSTALLED,
                                    urlopen_func=Mock(side_effect=responses))
        assert svc.check_for_updates().error_code == code


def test_offline_retry_in_settings(qapp, monkeypatch):
    monkeypatch.setattr(updates.time, "sleep", lambda _: None)
    settings = AppSettingsService()
    parent = QWidget()
    opener = Mock(side_effect=_dns_error())
    svc = updates.UpdateService(current_version="2.1.0", urlopen_func=opener)
    ctrl = parent.update_controller = UpdateController(settings, svc, parent)
    dialog = SettingsDialog(settings, parent, initial_section="updates")
    loop = QEventLoop()
    ctrl.check_finished.connect(loop.quit)
    try:
        dialog.show()
        for offline in [True, False]:
            if not offline:
                opener.side_effect = [io.BytesIO(b'[{"tag_name":"2.1.0"}]')]
            dialog.btn_check_updates.click()
            assert not dialog.btn_check_updates.isEnabled()
            assert not ctrl.start_check(manual=True)
            QTimer.singleShot(3000, loop, loop.quit)
            loop.exec()
            assert dialog.btn_check_updates.isEnabled()
            if offline:
                assert ctrl.last_check_result.error_code == "dns_error"
                assert dialog.lbl_update_status.text() == tr("updates.dns_error")
                assert "getaddrinfo" not in dialog.lbl_update_status.text()
                assert dialog.btn_check_updates.text() == tr("updates.btn_retry")
                assert not settings.get_last_update_success_utc()
            else:
                assert ctrl.last_check_result.status == "up_to_date"
                assert dialog.btn_check_updates.text() == tr("updates.check_now")
                assert settings.get_last_update_success_utc()
    finally:
        dialog.reject()
        parent.close()


def test_check_can_finish_after_window_deletion(qapp, monkeypatch):
    parent = QWidget()
    svc = updates.UpdateService(urlopen_func=Mock(return_value=io.BytesIO(b'[{"tag_name":"1.0.0"}]')))
    ctrl = UpdateController(update_service=svc, parent=parent)
    thread = Mock()
    monkeypatch.setattr(updates.threading, "Thread", thread)
    ctrl.start_check()
    delete(parent)
    thread.call_args.kwargs["target"]()
