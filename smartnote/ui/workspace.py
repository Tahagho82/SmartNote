"""Main Workspace: Chapter title, save status, formatting toolbar, TipTap editor, preview mode."""

from __future__ import annotations

from pathlib import Path

from bs4 import BeautifulSoup
from PySide6.QtCore import Qt, QUrl, Signal
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QCheckBox,
    QColorDialog,
    QComboBox,
    QFileDialog,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMenu,
    QPushButton,
    QSplitter,
    QToolBar,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from smartnote.editor import RichTextEditorWidget
from smartnote.i18n import Translator
from .pdf_panel import PdfCompanionPanel, parse_first_page


class WorkspaceWidget(QWidget):
    """Center/right workspace containing chapter header, formatting toolbar, and editor."""

    title_edited = Signal(str)
    source_meta_changed = Signal(str, str)  # source_pdf, source_pages
    mastery_changed = Signal(str)  # comma-separated flags
    study_mode_requested = Signal()
    save_requested = Signal()
    smart_paste_requested = Signal()
    media_manager_requested = Signal()
    build_notebook_requested = Signal()
    insert_local_image_requested = Signal(Path)

    def __init__(self, tr: Translator, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("Workspace")
        self.tr = tr
        self._preview_mode = False

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        # Top Action Bar
        top_bar = QWidget()
        top_layout = QHBoxLayout(top_bar)
        top_layout.setContentsMargins(12, 8, 12, 8)
        top_layout.setSpacing(8)

        self.title_input = QLineEdit()
        self.title_input.setStyleSheet("font-size: 16px; font-weight: 700;")
        self.title_input.editingFinished.connect(lambda: self.title_edited.emit(self.title_input.text()))

        self.save_badge = QLabel()
        self.save_badge.setObjectName("SaveBadge")

        self.smart_paste_btn = QPushButton()
        self.smart_paste_btn.setObjectName("AccentButton")
        self.smart_paste_btn.clicked.connect(self.smart_paste_requested)

        self.save_btn = QPushButton()
        self.save_btn.clicked.connect(self.save_requested)

        self.preview_btn = QPushButton()
        self.preview_btn.setCheckable(True)
        self.preview_btn.toggled.connect(self._toggle_preview)

        self.media_btn = QPushButton()
        self.media_btn.clicked.connect(self.media_manager_requested)

        self.study_btn = QPushButton()
        self.study_btn.clicked.connect(self.study_mode_requested)

        self.outline_btn = QPushButton()
        self.outline_btn.setCheckable(True)
        self.outline_btn.setChecked(True)
        self.outline_btn.toggled.connect(lambda on: self.outline_panel.setVisible(on))

        self.build_btn = QPushButton()
        self.build_btn.setObjectName("AccentButton")
        self.build_btn.clicked.connect(self.build_notebook_requested)

        top_layout.addWidget(self.title_input, 1)
        top_layout.addWidget(self.save_badge)
        top_layout.addWidget(self.smart_paste_btn)
        top_layout.addWidget(self.save_btn)
        top_layout.addWidget(self.preview_btn)
        top_layout.addWidget(self.media_btn)
        top_layout.addWidget(self.study_btn)
        top_layout.addWidget(self.outline_btn)
        top_layout.addWidget(self.build_btn)
        layout.addWidget(top_bar)

        # Source PDF & Pages Reference Bar
        source_bar = QWidget()
        source_layout = QHBoxLayout(source_bar)
        source_layout.setContentsMargins(12, 2, 12, 6)
        source_layout.setSpacing(8)
        self.source_label = QLabel()
        self.source_pdf_edit = QLineEdit()
        self.source_pdf_edit.setReadOnly(True)
        self.attach_pdf_btn = QPushButton()
        self.attach_pdf_btn.clicked.connect(self._pick_source_pdf)
        self.open_pdf_btn = QPushButton()
        self.open_pdf_btn.clicked.connect(self._open_source_pdf)
        self.pages_label = QLabel()
        self.source_pages_edit = QLineEdit()
        self.source_pages_edit.setFixedWidth(110)
        self.source_pages_edit.setPlaceholderText("e.g. 12-24")
        self.source_pages_edit.editingFinished.connect(
            lambda: self.source_meta_changed.emit(self.source_pdf_edit.text(), self.source_pages_edit.text())
        )
        source_layout.addWidget(self.source_label)
        source_layout.addWidget(self.source_pdf_edit, 1)
        source_layout.addWidget(self.attach_pdf_btn)
        source_layout.addWidget(self.open_pdf_btn)
        source_layout.addWidget(self.pages_label)
        source_layout.addWidget(self.source_pages_edit)

        # Mastery Checklist
        self.chk_review1 = QCheckBox()
        self.chk_review2 = QCheckBox()
        self.chk_mastered = QCheckBox()
        self.mastery_pct_label = QLabel("0%")
        for cb in (self.chk_review1, self.chk_review2, self.chk_mastered):
            cb.toggled.connect(self._emit_mastery)
            source_layout.addWidget(cb)
        source_layout.addWidget(self.mastery_pct_label)
        layout.addWidget(source_bar)

        # Formatting Toolbar
        self.toolbar = QToolBar()
        self.toolbar.setMovable(False)
        self._build_toolbar()
        layout.addWidget(self.toolbar)

        # Rich Text Editor + Live Outline Sidebar
        self.editor = RichTextEditorWidget(self)
        self.editor.smart_paste_requested.connect(self.smart_paste_requested)

        self.outline_panel = QWidget()
        self.outline_panel.setMinimumWidth(180)
        self.outline_panel.setMaximumWidth(280)
        outline_layout = QVBoxLayout(self.outline_panel)
        outline_layout.setContentsMargins(8, 8, 8, 8)
        outline_layout.setSpacing(6)
        self.outline_header = QLabel()
        self.outline_header.setObjectName("SectionHeader")
        self.outline_list = QListWidget()
        self.outline_list.itemClicked.connect(self._on_outline_clicked)
        outline_layout.addWidget(self.outline_header)
        outline_layout.addWidget(self.outline_list, 1)

        self.pdf_panel = PdfCompanionPanel(self)
        self.pdf_panel.setVisible(False)

        self.editor_splitter = QSplitter(Qt.Orientation.Horizontal, self)
        self.editor_splitter.addWidget(self.editor)
        self.editor_splitter.addWidget(self.pdf_panel)
        self.editor_splitter.addWidget(self.outline_panel)
        self.editor_splitter.setSizes([640, 380, 210])
        layout.addWidget(self.editor_splitter, 1)

        # Bottom Media Status Strip
        self.media_status_label = QLabel()
        self.media_status_label.setContentsMargins(12, 4, 12, 4)
        self.media_status_label.setVisible(False)
        layout.addWidget(self.media_status_label)

        self.retranslate()
        self.set_save_state("saved")

    def _build_toolbar(self) -> None:
        self.act_undo = self.toolbar.addAction("↶", lambda: self.editor.undo())
        self.act_redo = self.toolbar.addAction("↷", lambda: self.editor.redo())
        self.toolbar.addSeparator()

        self.heading_combo = QComboBox()
        self.heading_combo.addItems(["Paragraph", "H1", "H2", "H3"])
        self.heading_combo.currentIndexChanged.connect(lambda idx: self.editor.set_heading(idx))
        self.toolbar.addWidget(self.heading_combo)

        self.font_size_combo = QComboBox()
        self.font_size_combo.addItems(["Default", "12px", "14px", "16px", "18px", "22px", "26px"])
        self.font_size_combo.currentTextChanged.connect(
            lambda txt: self.editor.set_font_size("" if txt == "Default" else txt)
        )
        self.toolbar.addWidget(self.font_size_combo)
        self.toolbar.addSeparator()

        self.toolbar.addAction("B", lambda: self.editor.toggle_bold())
        self.toolbar.addAction("I", lambda: self.editor.toggle_italic())
        self.toolbar.addAction("U", lambda: self.editor.toggle_underline())
        self.toolbar.addAction("S", lambda: self.editor.toggle_strike())
        self.toolbar.addAction("<>", lambda: self.editor.toggle_code())
        self.toolbar.addSeparator()

        self.toolbar.addAction("A🎨", self._pick_text_color)
        self.toolbar.addAction("🖍", self._pick_highlight_color)
        self.toolbar.addSeparator()

        self.toolbar.addAction("≡L", lambda: self.editor.set_align("left"))
        self.toolbar.addAction("≡C", lambda: self.editor.set_align("center"))
        self.toolbar.addAction("≡R", lambda: self.editor.set_align("right"))
        self.toolbar.addAction("≡J", lambda: self.editor.set_align("justify"))
        self.toolbar.addSeparator()

        self.toolbar.addAction("RTL", lambda: self.editor.set_direction("rtl"))
        self.toolbar.addAction("LTR", lambda: self.editor.set_direction("ltr"))
        self.toolbar.addAction("Auto", lambda: self.editor.set_direction("auto"))
        self.toolbar.addSeparator()

        self.toolbar.addAction("• List", lambda: self.editor.toggle_bullet_list())
        self.toolbar.addAction("1. List", lambda: self.editor.toggle_ordered_list())
        self.toolbar.addAction("❝", lambda: self.editor.toggle_blockquote())
        self.act_code_block = self.toolbar.addAction("Code", lambda: self.editor.toggle_code_block())
        self.toolbar.addSeparator()

        self.act_math_inline = self.toolbar.addAction("∑ Inline", lambda: self._prompt_insert_math(False))
        self.act_math_block = self.toolbar.addAction("∑ Block", lambda: self._prompt_insert_math(True))
        self.act_mermaid = self.toolbar.addAction("Mermaid", self._prompt_insert_mermaid)

        self.callout_btn = QToolButton()
        self.callout_btn.setText("Callout ▾")
        self.callout_btn.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        callout_menu = QMenu(self.callout_btn)
        callout_menu.addAction("📝 نکته امتحانی / Exam Tip", lambda: self.editor.insert_callout("exam"))
        callout_menu.addAction("📘 تعریف / Definition", lambda: self.editor.insert_callout("definition"))
        callout_menu.addAction("✅ مثال حل‌شده / Example", lambda: self.editor.insert_callout("example"))
        callout_menu.addAction("⚠️ هشدار / Warning", lambda: self.editor.insert_callout("warning"))
        self.callout_btn.setMenu(callout_menu)
        self.toolbar.addWidget(self.callout_btn)

        self.act_table = self.toolbar.addAction("Table", self._prompt_insert_table)
        self.act_image = self.toolbar.addAction("Image", self._prompt_insert_image)
        self.act_link = self.toolbar.addAction("Link", self._prompt_insert_link)

    def retranslate(self) -> None:
        self.title_input.setPlaceholderText(self.tr.t("chapter_title_placeholder"))
        self.smart_paste_btn.setText(self.tr.t("smart_paste"))
        self.save_btn.setText(self.tr.t("save"))
        self.preview_btn.setText(
            self.tr.t("edit_mode") if self._preview_mode else self.tr.t("preview_mode")
        )
        self.media_btn.setText(self.tr.t("media_manager"))
        self.study_btn.setText("مطالعه و آزمون" if self.tr.is_rtl else "Study & Quiz")
        self.outline_btn.setText("فهرست" if self.tr.is_rtl else "Outline")
        self.outline_header.setText("ساختار فصل" if self.tr.is_rtl else "Chapter Outline")
        self.build_btn.setText(self.tr.t("build_notebook"))
        self.chk_review1.setText("مرور ۱" if self.tr.is_rtl else "Review 1")
        self.chk_review2.setText("مرور ۲" if self.tr.is_rtl else "Review 2")
        self.chk_mastered.setText("مسلط" if self.tr.is_rtl else "Mastered")
        self.callout_btn.setText("کادر نکته ▾" if self.tr.is_rtl else "Callout ▾")
        self.act_undo.setToolTip(self.tr.t("undo"))
        self.act_redo.setToolTip(self.tr.t("redo"))
        self.act_table.setText(self.tr.t("insert_table"))
        self.act_image.setText(self.tr.t("insert_image"))
        self.act_link.setText(self.tr.t("insert_link"))
        self.act_code_block.setText(self.tr.t("insert_code"))
        self.act_mermaid.setText(self.tr.t("insert_mermaid"))
        self.source_label.setText(self.tr.t("source_pdf") + ":")
        self.attach_pdf_btn.setText(self.tr.t("attach_pdf"))
        self.open_pdf_btn.setText(self.tr.t("open_pdf"))
        self.pages_label.setText(self.tr.t("source_pages") + ":")

    def set_save_state(self, state: str) -> None:
        self.save_badge.setText(self.tr.t(state))

    def set_media_status(self, message: str, visible: bool = True) -> None:
        self.media_status_label.setText(message)
        self.media_status_label.setVisible(visible)

    def _toggle_preview(self, checked: bool) -> None:
        self._preview_mode = checked
        self.editor.set_editable(not checked)
        self.toolbar.setEnabled(not checked)
        self.retranslate()

    def _pick_text_color(self) -> None:
        color = QColorDialog.getColor(parent=self)
        if color.isValid():
            self.editor.set_color(color.name())

    def _pick_highlight_color(self) -> None:
        color = QColorDialog.getColor(parent=self)
        if color.isValid():
            self.editor.set_highlight(color.name())

    def _prompt_insert_math(self, is_block: bool) -> None:
        latex, ok = QInputDialog.getMultiLineText(
            self,
            self.tr.t("insert_equation"),
            "LaTeX:",
            r"\frac{a}{b}" if not is_block else r"\int_{0}^{\infty} e^{-x^2} \, dx = \frac{\sqrt{\pi}}{2}",
        )
        if ok and latex.strip():
            self.editor.insert_math(latex.strip(), is_block)

    def _prompt_insert_table(self) -> None:
        rows, ok1 = QInputDialog.getInt(self, self.tr.t("insert_table"), "Rows:", 3, 1, 20)
        if not ok1:
            return
        cols, ok2 = QInputDialog.getInt(self, self.tr.t("insert_table"), "Columns:", 3, 1, 12)
        if ok2:
            self.editor.insert_table(rows, cols)

    def _prompt_insert_image(self) -> None:
        file_path, _ = QFileDialog.getOpenFileName(
            self,
            self.tr.t("insert_image"),
            "",
            "Images (*.png *.jpg *.jpeg *.gif *.webp *.bmp)",
        )
        if file_path:
            self.insert_local_image_requested.emit(Path(file_path))

    def _prompt_insert_link(self) -> None:
        url, ok = QInputDialog.getText(self, self.tr.t("insert_link"), "URL (https://...):")
        if ok:
            self.editor.set_link(url.strip())

    def _prompt_insert_mermaid(self) -> None:
        code, ok = QInputDialog.getMultiLineText(
            self,
            self.tr.t("insert_mermaid"),
            "Mermaid Diagram:",
            "flowchart TD\n    A[Start] --> B[Process]\n    B --> C[End]",
        )
        if ok and code.strip():
            self.editor.insert_mermaid(code.strip())

    def set_source_meta(self, source_pdf: str, source_pages: str) -> None:
        self.source_pdf_edit.blockSignals(True)
        self.source_pages_edit.blockSignals(True)
        self.source_pdf_edit.setText(source_pdf or "")
        self.source_pages_edit.setText(source_pages or "")
        self.source_pdf_edit.blockSignals(False)
        self.source_pages_edit.blockSignals(False)
        self.open_pdf_btn.setEnabled(bool(source_pdf and Path(source_pdf).exists()))
        if self.pdf_panel.isVisible() and source_pdf and Path(source_pdf).exists():
            self.pdf_panel.load_pdf(Path(source_pdf), parse_first_page(source_pages))

    def _pick_source_pdf(self) -> None:
        file_path, _ = QFileDialog.getOpenFileName(
            self,
            self.tr.t("attach_pdf"),
            "",
            "PDF Files (*.pdf)",
        )
        if file_path:
            self.source_pdf_edit.setText(file_path)
            self.open_pdf_btn.setEnabled(True)
            self.source_meta_changed.emit(file_path, self.source_pages_edit.text())

    def _open_source_pdf(self) -> None:
        p = self.source_pdf_edit.text().strip()
        if p and Path(p).exists():
            page = parse_first_page(self.source_pages_edit.text())
            self.pdf_panel.load_pdf(Path(p), page)

    def set_mastery_flags(self, flags_csv: str) -> None:
        flags = {f.strip() for f in (flags_csv or "").split(",") if f.strip()}
        for cb in (self.chk_review1, self.chk_review2, self.chk_mastered):
            cb.blockSignals(True)
        self.chk_review1.setChecked("review1" in flags)
        self.chk_review2.setChecked("review2" in flags)
        self.chk_mastered.setChecked("mastered" in flags)
        for cb in (self.chk_review1, self.chk_review2, self.chk_mastered):
            cb.blockSignals(False)
        self._update_mastery_pct()

    def _emit_mastery(self) -> None:
        flags: list[str] = []
        if self.chk_review1.isChecked():
            flags.append("review1")
        if self.chk_review2.isChecked():
            flags.append("review2")
        if self.chk_mastered.isChecked():
            flags.append("mastered")
        self._update_mastery_pct()
        self.mastery_changed.emit(",".join(flags))

    def _update_mastery_pct(self) -> None:
        done = sum(
            1
            for cb in (self.chk_review1, self.chk_review2, self.chk_mastered)
            if cb.isChecked()
        )
        pct = int((done / 3) * 100)
        self.mastery_pct_label.setText(f"{pct}%")

    def update_outline(self, html: str) -> None:
        self.outline_list.clear()
        if not html or not html.strip():
            return
        soup = BeautifulSoup(html, "html.parser")
        for idx, h in enumerate(soup.find_all(["h1", "h2", "h3"])):
            txt = h.get_text(" ", strip=True)
            if not txt:
                continue
            indent = "" if h.name == "h1" else ("  " if h.name == "h2" else "    ")
            item = QListWidgetItem(f"{indent}{txt}")
            item.setData(Qt.ItemDataRole.UserRole, idx)
            self.outline_list.addItem(item)

    def _on_outline_clicked(self, item: QListWidgetItem) -> None:
        idx = item.data(Qt.ItemDataRole.UserRole)
        if isinstance(idx, int):
            self.editor.scroll_to_heading(idx)
