"""Build Complete Notebook dialog: chapter selection, ordering, preview, PDF & DOCX export."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt, QUrl
from PySide6.QtWebEngineWidgets import QWebEngineView
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDoubleSpinBox,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPushButton,
    QSpinBox,
    QSplitter,
    QVBoxLayout,
    QWidget,
)

from smartnote.compiler import CompiledNotebook, ExportStyleOptions, NotebookCompiler
from smartnote.config import get_resource_dir
from smartnote.database.models import Chapter, ChapterDocument, Notebook
from smartnote.database.repository import SmartNoteRepository
from smartnote.exporters import DocxExporter, HtmlExporter, MarkdownExporter, PdfExporter
from smartnote.i18n import Translator


class BuildNotebookDialog(QDialog):
    """Interactive builder to combine chapters, preview the full document, and export PDF/DOCX."""

    def __init__(
        self,
        notebook: Notebook,
        chapters: list[Chapter],
        repo: SmartNoteRepository,
        tr: Translator,
        default_margin_mm: int = 18,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.notebook = notebook
        self.repo = repo
        self.tr = tr
        self.compiler = NotebookCompiler()
        self._last_compiled: CompiledNotebook | None = None

        self.setWindowTitle(f"{tr.t('build_notebook')} — {notebook.title}")
        self.resize(1120, 720)

        root = QVBoxLayout(self)
        splitter = QSplitter(Qt.Orientation.Horizontal)

        # Left control pane
        left = QWidget()
        left_layout = QVBoxLayout(left)
        left_layout.addWidget(QLabel("Select & order chapters (original order is unchanged):"))

        self.chapter_list = QListWidget()
        for ch in chapters:
            item = QListWidgetItem(ch.title)
            item.setData(Qt.ItemDataRole.UserRole, ch)
            item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            item.setCheckState(Qt.CheckState.Checked)
            self.chapter_list.addItem(item)
        left_layout.addWidget(self.chapter_list, 1)

        order_row = QHBoxLayout()
        up_btn = QPushButton("Move Up")
        down_btn = QPushButton("Move Down")
        up_btn.clicked.connect(lambda: self._move_item(-1))
        down_btn.clicked.connect(lambda: self._move_item(1))
        order_row.addWidget(up_btn)
        order_row.addWidget(down_btn)
        left_layout.addLayout(order_row)

        opts = QFormLayout()
        self.cover_cb = QCheckBox("Include Cover Page")
        self.cover_cb.setChecked(True)
        self.toc_cb = QCheckBox("Include Table of Contents")
        self.toc_cb.setChecked(True)
        self.pb_cb = QCheckBox("Page Break Between Chapters")
        self.pb_cb.setChecked(True)
        self.margin_spin = QSpinBox()
        self.margin_spin.setRange(8, 40)
        self.margin_spin.setValue(default_margin_mm)
        self.margin_spin.setSuffix(" mm")

        self.template_combo = QComboBox()
        self.template_combo.addItem("Academic (جزوه دانشگاهی)", "academic")
        self.template_combo.addItem("Book (کتاب)", "book")
        self.template_combo.addItem("Summary (خلاصه‌درس)", "summary")

        self.font_combo = QComboBox()
        self.font_combo.addItems(["Vazirmatn", "IRANSans", "B Nazanin", "Tahoma", "Segoe UI", "Calibri"])
        self.font_size_spin = QDoubleSpinBox()
        self.font_size_spin.setRange(9.0, 18.0)
        self.font_size_spin.setSingleStep(0.5)
        self.font_size_spin.setValue(11.5)
        self.font_size_spin.setSuffix(" pt")

        self.header_edit = QLineEdit()
        self.header_edit.setPlaceholderText(notebook.title)
        self.footer_edit = QLineEdit()
        self.footer_edit.setPlaceholderText(notebook.subject or "Footer text...")
        self.instructor_edit = QLineEdit()
        self.instructor_edit.setPlaceholderText("Instructor / Professor (optional)")
        self.page_num_cb = QCheckBox("Show Page Numbers")
        self.page_num_cb.setChecked(True)

        opts.addRow(self.cover_cb)
        opts.addRow(self.toc_cb)
        opts.addRow(self.pb_cb)
        opts.addRow(self.page_num_cb)
        opts.addRow("Template:", self.template_combo)
        opts.addRow("Font:", self.font_combo)
        opts.addRow("Font Size:", self.font_size_spin)
        opts.addRow("PDF Margin:", self.margin_spin)
        opts.addRow("Header:", self.header_edit)
        opts.addRow("Footer:", self.footer_edit)
        opts.addRow("Instructor:", self.instructor_edit)
        left_layout.addLayout(opts)

        preview_btn = QPushButton("Refresh Preview")
        preview_btn.setObjectName("AccentButton")
        preview_btn.clicked.connect(self._compile_and_preview)
        left_layout.addWidget(preview_btn)

        export_row = QHBoxLayout()
        self.pdf_btn = QPushButton(tr.t("export_pdf"))
        self.docx_btn = QPushButton(tr.t("export_docx"))
        self.pdf_btn.clicked.connect(self._export_pdf)
        self.docx_btn.clicked.connect(self._export_docx)
        export_row.addWidget(self.pdf_btn)
        export_row.addWidget(self.docx_btn)
        left_layout.addLayout(export_row)

        web_export_row = QHBoxLayout()
        self.html_btn = QPushButton("Export HTML")
        self.md_btn = QPushButton("Export Markdown")
        self.html_btn.clicked.connect(self._export_html)
        self.md_btn.clicked.connect(self._export_markdown)
        web_export_row.addWidget(self.html_btn)
        web_export_row.addWidget(self.md_btn)
        left_layout.addLayout(web_export_row)

        self.stats_label = QLabel()
        left_layout.addWidget(self.stats_label)

        # Right preview pane
        self.preview_view = QWebEngineView()
        splitter.addWidget(left)
        splitter.addWidget(self.preview_view)
        splitter.setSizes([340, 780])
        root.addWidget(splitter, 1)

        self._compile_and_preview()

    def _move_item(self, delta: int) -> None:
        row = self.chapter_list.currentRow()
        if row < 0:
            return
        target = row + delta
        if target < 0 or target >= self.chapter_list.count():
            return
        item = self.chapter_list.takeItem(row)
        self.chapter_list.insertItem(target, item)
        self.chapter_list.setCurrentRow(target)

    def _selected_chapter_pairs(self) -> list[tuple[Chapter, ChapterDocument]]:
        pairs: list[tuple[Chapter, ChapterDocument]] = []
        for i in range(self.chapter_list.count()):
            item = self.chapter_list.item(i)
            if item.checkState() != Qt.CheckState.Checked:
                continue
            ch: Chapter = item.data(Qt.ItemDataRole.UserRole)
            doc = self.repo.load_chapter_document(ch.id)
            if doc:
                pairs.append((ch, doc))
        return pairs

    def _style_options(self) -> ExportStyleOptions:
        return ExportStyleOptions(
            template=self.template_combo.currentData() or "academic",
            font_family=self.font_combo.currentText(),
            font_size_pt=self.font_size_spin.value(),
            header_text=self.header_edit.text().strip(),
            footer_text=self.footer_edit.text().strip(),
            include_page_numbers=self.page_num_cb.isChecked(),
            instructor_name=self.instructor_edit.text().strip(),
        )

    def _compile(self) -> CompiledNotebook | None:
        pairs = self._selected_chapter_pairs()
        if not pairs:
            QMessageBox.warning(self, self.tr.t("build_notebook"), "Please select at least one chapter.")
            return None
        compiled = self.compiler.compile(
            self.notebook,
            pairs,
            include_cover=self.cover_cb.isChecked(),
            include_toc=self.toc_cb.isChecked(),
            page_breaks=self.pb_cb.isChecked(),
            margin_mm=self.margin_spin.value(),
            style_options=self._style_options(),
        )
        self._last_compiled = compiled
        self.stats_label.setText(
            f"Chapters: {len(compiled.chapters)} | Figures: {compiled.figure_count} | "
            f"Tables: {compiled.table_count} | Equations: {compiled.equation_count}"
        )
        return compiled

    def _compile_and_preview(self) -> None:
        compiled = self._compile()
        if not compiled:
            return
        base_url = QUrl.fromLocalFile(str(get_resource_dir() / "editor") + "/")
        self.preview_view.setHtml(compiled.full_html, base_url)

    def _export_pdf(self) -> None:
        compiled = self._compile()
        if not compiled:
            return
        default_dir = self.repo.paths.exports_pdf_dir
        default_name = default_dir / f"{self.notebook.title}.pdf"
        out_path, _ = QFileDialog.getSaveFileName(
            self,
            self.tr.t("export_pdf"),
            str(default_name),
            "PDF Files (*.pdf)",
        )
        if not out_path:
            return
        try:
            exporter = PdfExporter(self)
            exporter.export(compiled, Path(out_path), margin_mm=self.margin_spin.value())
            QMessageBox.information(self, self.tr.t("export_pdf"), f"PDF exported successfully:\n{out_path}")
        except Exception as exc:
            QMessageBox.critical(self, "PDF Export Error", str(exc))

    def _export_docx(self) -> None:
        compiled = self._compile()
        if not compiled:
            return
        default_dir = self.repo.paths.exports_docx_dir
        default_name = default_dir / f"{self.notebook.title}.docx"
        out_path, _ = QFileDialog.getSaveFileName(
            self,
            self.tr.t("export_docx"),
            str(default_name),
            "Word Documents (*.docx)",
        )
        if not out_path:
            return
        try:
            exporter = DocxExporter()
            exporter.export(
                compiled,
                Path(out_path),
                include_cover=self.cover_cb.isChecked(),
                include_toc=self.toc_cb.isChecked(),
                page_breaks=self.pb_cb.isChecked(),
            )
            QMessageBox.information(self, self.tr.t("export_docx"), f"Word document exported successfully:\n{out_path}")
        except Exception as exc:
            QMessageBox.critical(self, "DOCX Export Error", str(exc))

    def _export_html(self) -> None:
        compiled = self._compile()
        if not compiled:
            return
        default_name = self.repo.paths.exports_dir / f"{self.notebook.title}.html"
        out_path, _ = QFileDialog.getSaveFileName(
            self,
            "Export Interactive HTML",
            str(default_name),
            "HTML Files (*.html)",
        )
        if not out_path:
            return
        try:
            HtmlExporter().export(compiled, Path(out_path))
            QMessageBox.information(self, "Export HTML", f"HTML exported successfully:\n{out_path}")
        except Exception as exc:
            QMessageBox.critical(self, "HTML Export Error", str(exc))

    def _export_markdown(self) -> None:
        compiled = self._compile()
        if not compiled:
            return
        default_name = self.repo.paths.exports_dir / f"{self.notebook.title}.md"
        out_path, _ = QFileDialog.getSaveFileName(
            self,
            "Export Markdown + Assets",
            str(default_name),
            "Markdown Files (*.md)",
        )
        if not out_path:
            return
        try:
            MarkdownExporter().export(compiled, Path(out_path))
            QMessageBox.information(self, "Export Markdown", f"Markdown exported successfully:\n{out_path}")
        except Exception as exc:
            QMessageBox.critical(self, "Markdown Export Error", str(exc))
