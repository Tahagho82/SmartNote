"""Middle Sidebar: Chapters list, drag-and-drop reordering, status, search, duplicate/move."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QAbstractItemView,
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

from smartnote.database.models import Chapter
from smartnote.i18n import Translator


class _ReorderableChapterList(QListWidget):
    order_changed = Signal(list)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.setDragDropMode(QAbstractItemView.DragDropMode.InternalMove)
        self.setDefaultDropAction(Qt.DropAction.MoveAction)

    def dropEvent(self, event) -> None:
        super().dropEvent(event)
        ordered = [
            self.item(i).data(Qt.ItemDataRole.UserRole)
            for i in range(self.count())
        ]
        self.order_changed.emit(ordered)


class MiddleSidebar(QWidget):
    """Chapter management panel."""

    chapter_selected = Signal(str)
    create_chapter_requested = Signal(str)
    import_ipynb_requested = Signal()
    rename_chapter_requested = Signal(str, str)
    delete_chapters_requested = Signal(list)
    duplicate_chapters_requested = Signal(list)
    move_chapters_requested = Signal(list)
    status_change_chapters_requested = Signal(list, str)
    chapters_reordered = Signal(list)
    search_changed = Signal(str)

    def __init__(self, tr: Translator, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("MiddleSidebar")
        self.tr = tr
        self.setMinimumWidth(240)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 10, 10, 10)
        layout.setSpacing(8)

        header_row = QHBoxLayout()
        self.header_label = QLabel()
        self.header_label.setObjectName("SectionHeader")
        self.ipynb_btn = QPushButton(".ipynb")
        self.ipynb_btn.clicked.connect(self.import_ipynb_requested)
        self.add_btn = QPushButton("+")
        self.add_btn.setObjectName("AccentButton")
        self.add_btn.setFixedWidth(34)
        self.add_btn.clicked.connect(self._prompt_create)
        header_row.addWidget(self.header_label)
        header_row.addStretch()
        header_row.addWidget(self.ipynb_btn)
        header_row.addWidget(self.add_btn)
        layout.addLayout(header_row)

        self.search_input = QLineEdit()
        self.search_input.setClearButtonEnabled(True)
        self.search_input.textChanged.connect(self.search_changed)
        layout.addWidget(self.search_input)

        self.list_widget = _ReorderableChapterList()
        self.list_widget.currentItemChanged.connect(self._on_current_changed)
        self.list_widget.itemClicked.connect(self._on_item_clicked)
        self.list_widget.order_changed.connect(self.chapters_reordered)
        self.list_widget.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.list_widget.customContextMenuRequested.connect(self._show_context_menu)
        layout.addWidget(self.list_widget, 1)

        btn_row = QHBoxLayout()
        self.rename_btn = QPushButton()
        self.dup_btn = QPushButton()
        self.delete_btn = QPushButton()
        self.rename_btn.clicked.connect(self._prompt_rename)
        self.dup_btn.clicked.connect(self._request_duplicate)
        self.delete_btn.clicked.connect(self._prompt_delete)
        btn_row.addWidget(self.rename_btn)
        btn_row.addWidget(self.dup_btn)
        btn_row.addWidget(self.delete_btn)
        layout.addLayout(btn_row)

        self.retranslate()

    def retranslate(self) -> None:
        self.header_label.setText(self.tr.t("chapters"))
        self.add_btn.setToolTip(self.tr.t("new_chapter"))
        self.ipynb_btn.setToolTip("افزودن فایل Jupyter (.ipynb)" if self.tr.is_rtl else "Import Jupyter Notebook (.ipynb)")
        self.search_input.setPlaceholderText(self.tr.t("search_chapters"))
        self.rename_btn.setText(self.tr.t("rename_chapter"))
        self.dup_btn.setText(self.tr.t("duplicate_chapter"))
        self.delete_btn.setText(self.tr.t("delete_chapter"))

    def set_chapters(self, chapters: list[Chapter], selected_id: str | None = None) -> None:
        self.list_widget.blockSignals(True)
        self.list_widget.clear()
        target_row = -1
        for idx, ch in enumerate(chapters):
            status_label = self.tr.t(f"status_{ch.status}")
            unit = "کلمه" if self.tr.is_rtl else "w"
            flags = [f for f in (ch.mastery_flags or "").split(",") if f.strip()]
            pct = int((len(flags) / 3) * 100) if flags else 0
            pct_str = f" • {pct}%" if pct > 0 else ""
            display = f"{idx + 1}. {ch.title}\n[{status_label} • {ch.word_count} {unit}{pct_str}]"
            item = QListWidgetItem(display)
            item.setData(Qt.ItemDataRole.UserRole, ch.id)
            item.setData(Qt.ItemDataRole.UserRole + 1, ch.title)
            self.list_widget.addItem(item)
            if ch.id == selected_id:
                target_row = idx
        if target_row >= 0:
            self.list_widget.setCurrentRow(target_row)
        self.list_widget.blockSignals(False)

    def current_chapter_id(self) -> str | None:
        item = self.list_widget.currentItem()
        return item.data(Qt.ItemDataRole.UserRole) if item else None

    def selected_chapter_ids(self) -> list[str]:
        return [
            item.data(Qt.ItemDataRole.UserRole)
            for item in self.list_widget.selectedItems()
            if item.data(Qt.ItemDataRole.UserRole)
        ]

    def _on_current_changed(self, current: QListWidgetItem | None, _prev: QListWidgetItem | None) -> None:
        if current:
            self.chapter_selected.emit(current.data(Qt.ItemDataRole.UserRole))

    def _on_item_clicked(self, item: QListWidgetItem) -> None:
        if item and len(self.list_widget.selectedItems()) <= 1:
            self.chapter_selected.emit(item.data(Qt.ItemDataRole.UserRole))

    def _prompt_create(self) -> None:
        title, ok = QInputDialog.getText(
            self,
            self.tr.t("create_chapter_title"),
            self.tr.t("create_chapter_prompt"),
        )
        if ok and title.strip():
            self.create_chapter_requested.emit(title.strip())

    def _prompt_rename(self) -> None:
        item = self.list_widget.currentItem()
        if not item:
            return
        ch_id = item.data(Qt.ItemDataRole.UserRole)
        raw_title = item.data(Qt.ItemDataRole.UserRole + 1) or ""
        title, ok = QInputDialog.getText(
            self,
            self.tr.t("rename_chapter_title"),
            self.tr.t("rename_chapter_prompt"),
            text=raw_title,
        )
        if ok and title.strip():
            self.rename_chapter_requested.emit(ch_id, title.strip())

    def _request_duplicate(self) -> None:
        ids = self.selected_chapter_ids()
        if not ids:
            cid = self.current_chapter_id()
            if cid:
                ids = [cid]
        if ids:
            self.duplicate_chapters_requested.emit(ids)

    def _prompt_delete(self) -> None:
        items = self.list_widget.selectedItems()
        if not items:
            cur = self.list_widget.currentItem()
            if cur:
                items = [cur]
        if not items:
            return
        ids = [it.data(Qt.ItemDataRole.UserRole) for it in items]
        if len(ids) == 1:
            raw_title = items[0].data(Qt.ItemDataRole.UserRole + 1) or items[0].text()
            msg = self.tr.t("delete_chapter_confirm", name=raw_title)
        else:
            msg = self.tr.t("delete_chapters_confirm", count=len(ids))
        ans = QMessageBox.question(self, self.tr.t("delete_chapter"), msg)
        if ans == QMessageBox.StandardButton.Yes:
            self.delete_chapters_requested.emit(ids)

    def _show_context_menu(self, pos) -> None:
        item = self.list_widget.itemAt(pos)
        if not item:
            return
        ids = self.selected_chapter_ids()
        if not ids:
            ids = [item.data(Qt.ItemDataRole.UserRole)]

        suffix = f" ({len(ids)})" if len(ids) > 1 else ""
        menu = QMenu(self)
        act_rename = menu.addAction(self.tr.t("rename_chapter")) if len(ids) == 1 else None
        act_dup = menu.addAction(self.tr.t("duplicate_chapter") + suffix)
        act_move = menu.addAction(self.tr.t("move_chapter") + suffix)

        status_menu = menu.addMenu("Status" + suffix)
        act_draft = status_menu.addAction(self.tr.t("status_draft"))
        act_prog = status_menu.addAction(self.tr.t("status_in_progress"))
        act_done = status_menu.addAction(self.tr.t("status_completed"))

        menu.addSeparator()
        act_delete = menu.addAction(self.tr.t("delete_chapter") + suffix)

        chosen = menu.exec(self.list_widget.mapToGlobal(pos))
        if chosen is None:
            return
        if act_rename and chosen == act_rename:
            self._prompt_rename()
        elif chosen == act_dup:
            self.duplicate_chapters_requested.emit(ids)
        elif chosen == act_move:
            self.move_chapters_requested.emit(ids)
        elif chosen == act_draft:
            self.status_change_chapters_requested.emit(ids, "draft")
        elif chosen == act_prog:
            self.status_change_chapters_requested.emit(ids, "in_progress")
        elif chosen == act_done:
            self.status_change_chapters_requested.emit(ids, "completed")
        elif chosen == act_delete:
            self._prompt_delete()
