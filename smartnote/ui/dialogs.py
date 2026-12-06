"""Dialogs for Notebook Settings and Media Manager."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPushButton,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from smartnote.database.models import MediaAsset, Notebook
from smartnote.database.repository import SmartNoteRepository
from smartnote.i18n import Translator
from smartnote.media import MediaManager


class NotebookSettingsDialog(QDialog):
    """Edit notebook metadata and default text direction."""

    def __init__(self, notebook: Notebook, tr: Translator, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.notebook = notebook
        self.setWindowTitle(tr.t("notebook_settings"))
        self.setMinimumWidth(420)

        layout = QVBoxLayout(self)
        form = QFormLayout()

        self.title_edit = QLineEdit(notebook.title)
        self.subject_edit = QLineEdit(notebook.subject)
        self.author_edit = QLineEdit(notebook.author)
        self.dir_combo = QComboBox()
        self.dir_combo.addItems(["auto", "rtl", "ltr"])
        idx = self.dir_combo.findText(notebook.default_direction)
        if idx >= 0:
            self.dir_combo.setCurrentIndex(idx)

        self.desc_edit = QTextEdit(notebook.description)
        self.desc_edit.setMaximumHeight(90)

        form.addRow("Title:", self.title_edit)
        form.addRow("Subject / Course:", self.subject_edit)
        form.addRow("Author:", self.author_edit)
        form.addRow("Default Direction:", self.dir_combo)
        form.addRow("Description:", self.desc_edit)
        layout.addLayout(form)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def values(self) -> dict[str, str]:
        return {
            "title": self.title_edit.text().strip() or self.notebook.title,
            "subject": self.subject_edit.text().strip(),
            "author": self.author_edit.text().strip(),
            "default_direction": self.dir_combo.currentText(),
            "description": self.desc_edit.toPlainText().strip(),
        }


class MediaManagerDialog(QDialog):
    """Inspect local & external media assets for the active notebook, retry failed downloads."""

    def __init__(
        self,
        notebook_id: str,
        repo: SmartNoteRepository,
        media_manager: MediaManager,
        tr: Translator,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.notebook_id = notebook_id
        self.repo = repo
        self.media_manager = media_manager
        self.tr = tr

        self.setWindowTitle(tr.t("media_manager"))
        self.resize(640, 440)

        layout = QVBoxLayout(self)
        self.info_label = QLabel("Local images & downloaded media for this notebook:")
        layout.addWidget(self.info_label)

        self.list_widget = QListWidget()
        layout.addWidget(self.list_widget, 1)

        btn_row = QHBoxLayout()
        self.retry_btn = QPushButton("Retry Failed")
        self.import_btn = QPushButton("Import Image...")
        self.delete_btn = QPushButton("Delete Selected")
        self.close_btn = QPushButton(tr.t("close"))

        self.retry_btn.clicked.connect(self._retry_failed)
        self.import_btn.clicked.connect(self._import_image)
        self.delete_btn.clicked.connect(self._delete_selected)
        self.close_btn.clicked.connect(self.accept)

        btn_row.addWidget(self.retry_btn)
        btn_row.addWidget(self.import_btn)
        btn_row.addWidget(self.delete_btn)
        btn_row.addStretch()
        btn_row.addWidget(self.close_btn)
        layout.addLayout(btn_row)

        self.media_manager.image_ready.connect(lambda *_: self.refresh())
        self.media_manager.image_failed.connect(lambda *_: self.refresh())
        self.refresh()

    def refresh(self) -> None:
        self.list_widget.clear()
        assets = self.repo.list_media_for_notebook(self.notebook_id)
        for asset in assets:
            size_kb = asset.size_bytes // 1024
            name = Path(asset.local_path).name if asset.local_path else (asset.source_url or asset.id)
            line = f"[{asset.status.upper()}] {name} ({size_kb} KB)"
            if asset.error_message:
                line += f" — {asset.error_message}"
            item = QListWidgetItem(line)
            item.setData(Qt.ItemDataRole.UserRole, asset)
            self.list_widget.addItem(item)

    def _retry_failed(self) -> None:
        assets = self.repo.list_media_for_notebook(self.notebook_id)
        count = 0
        for asset in assets:
            if asset.status == "failed":
                self.media_manager.retry_download(asset)
                count += 1
        if count == 0:
            QMessageBox.information(self, self.tr.t("media_manager"), "No failed downloads to retry.")
        self.refresh()

    def _import_image(self) -> None:
        file_path, _ = QFileDialog.getOpenFileName(
            self,
            self.tr.t("insert_image"),
            "",
            "Images (*.png *.jpg *.jpeg *.gif *.webp *.bmp)",
        )
        if not file_path:
            return
        try:
            self.media_manager.save_local_file(self.notebook_id, None, Path(file_path))
            self.refresh()
        except Exception as exc:
            QMessageBox.warning(self, "Import Error", str(exc))

    def _delete_selected(self) -> None:
        item = self.list_widget.currentItem()
        if not item:
            return
        asset: MediaAsset = item.data(Qt.ItemDataRole.UserRole)
        self.repo.delete_media_asset(asset.id, delete_file=True)
        self.refresh()
