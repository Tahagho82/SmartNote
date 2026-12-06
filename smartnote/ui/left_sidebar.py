"""Left Sidebar: Notebook list, search, create, rename, delete, settings."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMenu,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from smartnote.database.models import Notebook
from smartnote.i18n import Translator


class LeftSidebar(QWidget):
    """Notebook management panel."""

    notebook_selected = Signal(str)
    create_notebook_requested = Signal(str)
    rename_notebook_requested = Signal(str, str)
    delete_notebook_requested = Signal(str)
    settings_notebook_requested = Signal(str)
    search_changed = Signal(str)

    def __init__(self, tr: Translator, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("LeftSidebar")
        self.tr = tr
        self.setMinimumWidth(220)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 10, 10, 10)
        layout.setSpacing(8)

        header_row = QHBoxLayout()
        self.header_label = QLabel()
        self.header_label.setObjectName("SectionHeader")
        self.add_btn = QPushButton("+")
        self.add_btn.setObjectName("AccentButton")
        self.add_btn.setFixedWidth(34)
        self.add_btn.clicked.connect(self._prompt_create)
        header_row.addWidget(self.header_label)
        header_row.addStretch()
        header_row.addWidget(self.add_btn)
        layout.addLayout(header_row)

        self.search_input = QLineEdit()
        self.search_input.setClearButtonEnabled(True)
        self.search_input.textChanged.connect(self.search_changed)
        layout.addWidget(self.search_input)

        self.list_widget = QListWidget()
        self.list_widget.currentItemChanged.connect(self._on_current_changed)
        self.list_widget.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.list_widget.customContextMenuRequested.connect(self._show_context_menu)
        layout.addWidget(self.list_widget, 1)

        btn_row = QHBoxLayout()
        self.rename_btn = QPushButton()
        self.settings_btn = QPushButton()
        self.delete_btn = QPushButton()
        self.rename_btn.clicked.connect(self._prompt_rename)
        self.settings_btn.clicked.connect(self._request_settings)
        self.delete_btn.clicked.connect(self._prompt_delete)
        btn_row.addWidget(self.rename_btn)
        btn_row.addWidget(self.settings_btn)
        btn_row.addWidget(self.delete_btn)
        layout.addLayout(btn_row)

        self.retranslate()

    def retranslate(self) -> None:
        self.header_label.setText(self.tr.t("notebooks"))
        self.add_btn.setToolTip(self.tr.t("new_notebook"))
        self.search_input.setPlaceholderText(self.tr.t("search_notebooks"))
        self.rename_btn.setText(self.tr.t("rename_notebook"))
        self.settings_btn.setText(self.tr.t("settings"))
        self.delete_btn.setText(self.tr.t("delete_notebook"))

    def set_notebooks(self, notebooks: list[Notebook], selected_id: str | None = None) -> None:
        self.list_widget.blockSignals(True)
        self.list_widget.clear()
        target_row = -1
        for idx, nb in enumerate(notebooks):
            item = QListWidgetItem(nb.title)
            item.setData(Qt.ItemDataRole.UserRole, nb.id)
            if nb.subject:
                item.setToolTip(f"{nb.title} — {nb.subject}")
            self.list_widget.addItem(item)
            if nb.id == selected_id:
                target_row = idx
        if target_row >= 0:
            self.list_widget.setCurrentRow(target_row)
        self.list_widget.blockSignals(False)

    def current_notebook_id(self) -> str | None:
        item = self.list_widget.currentItem()
        return item.data(Qt.ItemDataRole.UserRole) if item else None

    def _on_current_changed(self, current: QListWidgetItem | None, _prev: QListWidgetItem | None) -> None:
        if current:
            self.notebook_selected.emit(current.data(Qt.ItemDataRole.UserRole))

    def _prompt_create(self) -> None:
        title, ok = QInputDialog.getText(
            self,
            self.tr.t("create_notebook_title"),
            self.tr.t("create_notebook_prompt"),
        )
        if ok and title.strip():
            self.create_notebook_requested.emit(title.strip())

    def _prompt_rename(self) -> None:
        item = self.list_widget.currentItem()
        if not item:
            return
        nb_id = item.data(Qt.ItemDataRole.UserRole)
        title, ok = QInputDialog.getText(
            self,
            self.tr.t("rename_notebook_title"),
            self.tr.t("rename_notebook_prompt"),
            text=item.text(),
        )
        if ok and title.strip():
            self.rename_notebook_requested.emit(nb_id, title.strip())

    def _request_settings(self) -> None:
        nb_id = self.current_notebook_id()
        if nb_id:
            self.settings_notebook_requested.emit(nb_id)

    def _prompt_delete(self) -> None:
        item = self.list_widget.currentItem()
        if not item:
            return
        nb_id = item.data(Qt.ItemDataRole.UserRole)
        ans = QMessageBox.question(
            self,
            self.tr.t("delete_notebook"),
            self.tr.t("delete_notebook_confirm", name=item.text()),
        )
        if ans == QMessageBox.StandardButton.Yes:
            self.delete_notebook_requested.emit(nb_id)

    def _show_context_menu(self, pos) -> None:
        item = self.list_widget.itemAt(pos)
        if not item:
            return
        menu = QMenu(self)
        act_rename = menu.addAction(self.tr.t("rename_notebook"))
        act_settings = menu.addAction(self.tr.t("notebook_settings"))
        menu.addSeparator()
        act_delete = menu.addAction(self.tr.t("delete_notebook"))
        chosen = menu.exec(self.list_widget.mapToGlobal(pos))
        if chosen == act_rename:
            self._prompt_rename()
        elif chosen == act_settings:
            self._request_settings()
        elif chosen == act_delete:
            self._prompt_delete()
