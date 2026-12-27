"""Диалоговое окно 'О программе' (AboutDialog) приложения GeoPoint Mapper."""
from __future__ import annotations


import logging
from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QDesktopServices, QFont
from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from rme_mapper.app_info import (
    APP_NAME,
    APP_VERSION,
    AUTHOR_EMAIL,
    AUTHOR_NAME,
    AUTHOR_TELEGRAM,
    COPYRIGHT_TEXT,
    format_telegram_url,
    get_app_description,
)
from rme_mapper.i18n import tr

logger = logging.getLogger("rme_mapper.ui.about")


class AboutDialog(QDialog):
    """Информационное диалоговое окно со сведениями о версии, описании и авторе программы.

    Работает полностью автономно (оффлайн), не требуя подключения к интернету.
    При наличии корректной ссылки на Telegram позволяет открыть профиль в браузере.
    """

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.resize(552, 406)
        self.setModal(True)

        self._setup_ui()
        self.retranslate_ui()

    def _setup_ui(self) -> None:
        from rme_mapper.ui.atlas_art import Panorama
        from rme_mapper.ui.attachments import words
        from PySide6.QtWidgets import QGridLayout
        from PySide6.QtGui import QIcon
        from pathlib import Path
        self.setWindowIcon(QIcon(str(Path(__file__).parents[1]/"resources/icon.png")))
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0,0,0,0)
        outer.setSpacing(0)
        banner = Panorama(self,rounded=False)
        banner.setFixedHeight(118)
        header = QVBoxLayout(banner)
        header.setContentsMargins(26,22,22,20)
        self.title_label = QLabel(APP_NAME)
        self.title_label.setStyleSheet("font: bold 23px 'Segoe UI'; color: white; background: transparent")
        self.version_label = QLabel()
        self.version_label.setStyleSheet("font-weight:600; color:#d5ddff; background:transparent")
        header.addWidget(self.title_label)
        header.addWidget(self.version_label)
        outer.addWidget(banner)
        body = QVBoxLayout()
        body.setContentsMargins(26,18,26,18)
        body.setSpacing(15)
        outer.addLayout(body)
        self.desc_label = QLabel()
        self.desc_label.setWordWrap(True)
        body.addWidget(self.desc_label)
        card = QFrame()
        card.setObjectName("contactCard")
        card.setStyleSheet("#contactCard {border:1px solid rgba(125,155,168,95);border-radius:10px;}")
        grid = QGridLayout(card)
        grid.setContentsMargins(15,13,15,13)
        grid.setSpacing(10)
        self.author_title_label, self.author_val_label = QLabel(), QLabel(AUTHOR_NAME)
        self.author_val_label.setStyleSheet("font-weight:600")
        self.tg_title_label, self.email_title_label = QLabel(), QLabel()
        accent = "#abb4ff" if self.palette().window().color().lightness()<128 else "#4b50bd"
        self.tg_label = QLabel(f'<a style="color:{accent}" href="{format_telegram_url(AUTHOR_TELEGRAM)}">{AUTHOR_TELEGRAM}</a>')
        self.tg_label.linkActivated.connect(self._open_telegram_url)
        self.email_label = QLabel(f'<a style="color:{accent}" href="mailto:{AUTHOR_EMAIL}">{AUTHOR_EMAIL}</a>')
        self.email_label.setOpenExternalLinks(True)
        for i,(label,value) in enumerate(((self.author_title_label,self.author_val_label),
                (self.tg_title_label,self.tg_label),(self.email_title_label,self.email_label))):
            grid.addWidget(label,i,0)
            grid.addWidget(value,i,1)
            value.setTextInteractionFlags(Qt.TextBrowserInteraction)
        body.addWidget(card)
        self.copyright_label = QLabel(COPYRIGHT_TEXT)
        self.copyright_label.setStyleSheet("font-size:11px")
        body.addWidget(self.copyright_label)
        body.addStretch()
        footer = QHBoxLayout()
        notes = QPushButton(words("Что нового","What's new"))
        notes.clicked.connect(self.show_notes)
        footer.addWidget(notes)
        footer.addStretch()
        self.close_btn = QPushButton()
        self.close_btn.setDefault(True)
        self.close_btn.clicked.connect(self.accept)
        footer.addWidget(self.close_btn)
        body.addLayout(footer)

    def show_notes(self):
        from rme_mapper.ui.update_controller import ReleaseNotesDialog
        dlg=ReleaseNotesDialog(parent=self)
        dlg.exec()
        dlg.deleteLater()

    def retranslate_ui(self) -> None:
        """Обновление локализованных надписей диалога при переключении языка."""
        self.setWindowTitle(tr("dialog.about.title", app_name=APP_NAME))
        if hasattr(self, "version_label"):
            self.version_label.setText(tr("dialog.about.version", version=APP_VERSION))
        if hasattr(self, "desc_label"):
            self.desc_label.setText(get_app_description())
        if hasattr(self, "author_title_label"):
            self.author_title_label.setText(tr("dialog.about.author"))
        if hasattr(self, "tg_title_label"):
            self.tg_title_label.setText(tr("dialog.about.telegram"))
        if hasattr(self, "email_title_label"):
            self.email_title_label.setText(tr("dialog.about.email"))
        if hasattr(self, "close_btn") and self.close_btn is not None:
            self.close_btn.setText(tr("dialog.about.close"))

    def _open_telegram_url(self, url_str: str) -> None:
        """Безопасное открытие Telegram ссылки во внешнем браузере."""
        valid_url = format_telegram_url(url_str)
        if valid_url:
            logger.info("Открытие Telegram ссылки: %s", valid_url)
            QDesktopServices.openUrl(QUrl(valid_url))
        else:
            logger.warning("Попытка открытия некорректной ссылки Telegram: %s", url_str)
