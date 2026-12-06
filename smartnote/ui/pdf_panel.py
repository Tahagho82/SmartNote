"""Split-View PDF Companion panel using QtWebEngine's built-in PDF viewer."""

from __future__ import annotations

import re
from pathlib import Path

from PySide6.QtCore import QUrl, Signal
from PySide6.QtWebEngineCore import QWebEngineSettings
from PySide6.QtWebEngineWidgets import QWebEngineView
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)


def parse_first_page(pages_str: str) -> int:
    m = re.search(r"\d+", pages_str or "")
    if m:
        return max(1, int(m.group(0)))
    return 1


class PdfCompanionPanel(QWidget):
    """Side-by-side PDF reader panel inside SmartNote."""

    closed = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setMinimumWidth(320)
        self._current_pdf: Path | None = None

        layout = QVBoxLayout(self)
        layout.setContentsMargins(6, 6, 6, 6)
        layout.setSpacing(6)

        bar = QHBoxLayout()
        self.title_label = QLabel("PDF")
        self.title_label.setObjectName("SectionHeader")
        self.page_spin = QSpinBox()
        self.page_spin.setRange(1, 9999)
        self.page_spin.setPrefix("p. ")
        self.go_btn = QPushButton("Go")
        self.go_btn.clicked.connect(self._reload_at_page)
        self.close_btn = QPushButton("✕")
        self.close_btn.setFixedWidth(30)
        self.close_btn.clicked.connect(self._on_close)

        bar.addWidget(self.title_label, 1)
        bar.addWidget(self.page_spin)
        bar.addWidget(self.go_btn)
        bar.addWidget(self.close_btn)
        layout.addLayout(bar)

        self.view = QWebEngineView(self)
        settings = self.view.settings()
        settings.setAttribute(QWebEngineSettings.WebAttribute.PluginsEnabled, True)
        settings.setAttribute(QWebEngineSettings.WebAttribute.PdfViewerEnabled, True)
        settings.setAttribute(QWebEngineSettings.WebAttribute.LocalContentCanAccessFileUrls, True)
        layout.addWidget(self.view, 1)

    def load_pdf(self, pdf_path: Path, page: int = 1) -> None:
        self._current_pdf = Path(pdf_path)
        self.title_label.setText(self._current_pdf.name)
        self.page_spin.setValue(max(1, page))
        url = QUrl.fromLocalFile(str(self._current_pdf.resolve()))
        url.setFragment(f"page={max(1, page)}")
        self.view.load(url)
        self.setVisible(True)

    def _reload_at_page(self) -> None:
        if not self._current_pdf or not self._current_pdf.exists():
            return
        self.load_pdf(self._current_pdf, self.page_spin.value())

    def _on_close(self) -> None:
        self.setVisible(False)
        self.closed.emit()
