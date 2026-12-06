"""Global Search (Ctrl+Shift+F) and Command Palette (Ctrl+K) dialogs."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable

from bs4 import BeautifulSoup
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QVBoxLayout,
    QWidget,
)

from smartnote.database.repository import SmartNoteRepository
from smartnote.i18n import Translator


@dataclass
class SearchHit:
    notebook_id: str
    notebook_title: str
    chapter_id: str
    chapter_title: str
    snippet: str


class GlobalSearchDialog(QDialog):
    """Search across all notebooks, chapters, headings, text, and LaTeX formulas."""

    def __init__(
        self,
        repo: SmartNoteRepository,
        tr: Translator,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.repo = repo
        self.tr = tr
        self.selected_target: tuple[str, str] | None = None

        self.setWindowTitle("جستجوی سراسری" if tr.is_rtl else "Global Search")
        self.resize(620, 460)

        layout = QVBoxLayout(self)
        self.query_input = QLineEdit()
        self.query_input.setPlaceholderText(
            "جستجو در تمام دفترچه‌ها، فصل‌ها و فرمول‌ها..."
            if tr.is_rtl
            else "Search across all notebooks, chapters, and LaTeX formulas..."
        )
        self.query_input.textChanged.connect(self._run_search)
        layout.addWidget(self.query_input)

        self.count_label = QLabel()
        layout.addWidget(self.count_label)

        self.results_list = QListWidget()
        self.results_list.itemActivated.connect(self._accept_item)
        layout.addWidget(self.results_list, 1)

        self._index = self._build_index()
        self._run_search("")

    def _build_index(self) -> list[tuple[str, str, str, str, str, str]]:
        """Build in-memory search index: (nb_id, nb_title, ch_id, ch_title, plain_text, latex_text)."""
        items: list[tuple[str, str, str, str, str, str]] = []
        for nb in self.repo.list_notebooks():
            for ch in self.repo.list_chapters(nb.id):
                doc = self.repo.load_chapter_document(ch.id)
                html = doc.html if doc else ""
                soup = BeautifulSoup(html, "html.parser")
                plain = soup.get_text(" ", strip=True)
                latex_parts = [
                    el.get("data-latex", "")
                    for el in soup.find_all(attrs={"data-latex": True})
                ]
                latex_text = " ".join(p for p in latex_parts if p)
                items.append((nb.id, nb.title, ch.id, ch.title, plain, latex_text))
        return items

    def search_hits(self, query: str) -> list[SearchHit]:
        q = query.strip().lower()
        hits: list[SearchHit] = []
        for nb_id, nb_title, ch_id, ch_title, plain, latex_text in self._index:
            if not q:
                hits.append(SearchHit(nb_id, nb_title, ch_id, ch_title, plain[:100]))
                continue
            combined = f"{ch_title}\n{plain}\n{latex_text}"
            pos = combined.lower().find(q)
            if pos >= 0:
                start = max(0, pos - 35)
                end = min(len(combined), pos + len(q) + 65)
                snippet = combined[start:end].replace("\n", " ")
                hits.append(SearchHit(nb_id, nb_title, ch_id, ch_title, snippet))
        return hits

    def _run_search(self, text: str) -> None:
        self.results_list.clear()
        hits = self.search_hits(text)
        self.count_label.setText(f"{len(hits)} results")
        for hit in hits:
            item = QListWidgetItem(f"[{hit.notebook_title}] {hit.chapter_title}\n    {hit.snippet}")
            item.setData(Qt.ItemDataRole.UserRole, (hit.notebook_id, hit.chapter_id))
            self.results_list.addItem(item)
        if self.results_list.count() > 0:
            self.results_list.setCurrentRow(0)

    def _accept_item(self, item: QListWidgetItem) -> None:
        self.selected_target = item.data(Qt.ItemDataRole.UserRole)
        self.accept()


class CommandPaletteDialog(QDialog):
    """VS Code-style quick Command Palette (Ctrl+K)."""

    def __init__(
        self,
        commands: list[tuple[str, Callable[[], None]]],
        tr: Translator,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._commands = commands
        self.setWindowTitle("Command Palette (Ctrl+K)")
        self.resize(540, 380)

        layout = QVBoxLayout(self)
        self.filter_input = QLineEdit()
        self.filter_input.setPlaceholderText(
            "نام دستور یا فصل را تایپ کنید..."
            if tr.is_rtl
            else "Type a command or chapter name..."
        )
        self.filter_input.textChanged.connect(self._filter)
        self.filter_input.returnPressed.connect(self._run_selected)
        layout.addWidget(self.filter_input)

        self.list_widget = QListWidget()
        self.list_widget.itemActivated.connect(self._execute_item)
        layout.addWidget(self.list_widget, 1)

        self._filter("")

    def _filter(self, text: str) -> None:
        self.list_widget.clear()
        q = text.strip().lower()
        for label, cb in self._commands:
            if not q or q in label.lower():
                item = QListWidgetItem(label)
                item.setData(Qt.ItemDataRole.UserRole, cb)
                self.list_widget.addItem(item)
        if self.list_widget.count() > 0:
            self.list_widget.setCurrentRow(0)

    def _run_selected(self) -> None:
        item = self.list_widget.currentItem()
        if item:
            self._execute_item(item)

    def _execute_item(self, item: QListWidgetItem) -> None:
        cb = item.data(Qt.ItemDataRole.UserRole)
        self.accept()
        if callable(cb):
            cb()
