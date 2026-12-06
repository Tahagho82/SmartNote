"""QWebEngineView + QWebChannel wrapper around the offline TipTap + KaTeX editor."""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Callable

from PySide6.QtCore import QEvent, QObject, QUrl, Signal, Slot
from PySide6.QtWebChannel import QWebChannel
from PySide6.QtWebEngineCore import QWebEnginePage, QWebEngineSettings
from PySide6.QtWebEngineWidgets import QWebEngineView
from PySide6.QtWidgets import QInputDialog, QWidget, QVBoxLayout

from smartnote.config import get_resource_dir

logger = logging.getLogger("smartnote.editor")


class EditorBridge(QObject):
    """Bridge exposed to JavaScript as `window.snBridge`."""

    ready = Signal()
    content_changed = Signal(str)
    smart_paste_requested = Signal()
    edit_equation_requested = Signal(int, str, bool)  # pos, latex, is_block
    edit_mermaid_requested = Signal(int, str)  # pos, code
    edit_caption_requested = Signal(int, str)  # pos, current_caption
    retry_media_requested = Signal(str)  # media_id

    @Slot()
    def onEditorReady(self) -> None:
        self.ready.emit()

    @Slot(str)
    def onContentChanged(self, html: str) -> None:
        self.content_changed.emit(html)

    @Slot()
    def handleSmartPaste(self) -> None:
        self.smart_paste_requested.emit()

    @Slot(int, str, bool)
    def requestEditEquation(self, pos: int, latex: str, is_block: bool) -> None:
        self.edit_equation_requested.emit(pos, latex, is_block)

    @Slot(int, str)
    def requestEditMermaid(self, pos: int, code: str) -> None:
        self.edit_mermaid_requested.emit(pos, code)

    @Slot(int, str)
    def requestEditCaption(self, pos: int, caption: str) -> None:
        self.edit_caption_requested.emit(pos, caption)

    @Slot(str)
    def retryMediaDownload(self, media_id: str) -> None:
        self.retry_media_requested.emit(media_id)


class _SafeWebPage(QWebEnginePage):
    """Restricts navigation to local editor files and blocks external page navigation."""

    def acceptNavigationRequest(self, url: QUrl, nav_type: QWebEnginePage.NavigationType, is_main_frame: bool) -> bool:
        if url.scheme() == "file":
            return True
        return False


class RichTextEditorWidget(QWidget):
    """Offline TipTap + KaTeX rich-text editor widget."""

    content_changed = Signal(str)
    smart_paste_requested = Signal()
    retry_media_requested = Signal(str)
    files_dropped = Signal(list)  # list[Path]

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._is_ready = False
        self._pending_calls: list[str] = []

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)

        self.view = QWebEngineView(self)
        self.page = _SafeWebPage(self.view)
        self.view.setPage(self.page)

        settings = self.view.settings()
        settings.setAttribute(QWebEngineSettings.WebAttribute.LocalContentCanAccessFileUrls, True)
        settings.setAttribute(QWebEngineSettings.WebAttribute.LocalContentCanAccessRemoteUrls, False)
        settings.setAttribute(QWebEngineSettings.WebAttribute.JavascriptEnabled, True)

        self.bridge = EditorBridge(self)
        self.channel = QWebChannel(self.page)
        self.channel.registerObject("snBridge", self.bridge)
        self.page.setWebChannel(self.channel)

        self.bridge.ready.connect(self._on_ready)
        self.bridge.content_changed.connect(self.content_changed)
        self.bridge.smart_paste_requested.connect(self.smart_paste_requested)
        self.bridge.edit_equation_requested.connect(self._on_edit_equation)
        self.bridge.edit_mermaid_requested.connect(self._on_edit_mermaid)
        self.bridge.edit_caption_requested.connect(self._on_edit_caption)
        self.bridge.retry_media_requested.connect(self.retry_media_requested)

        layout.addWidget(self.view)
        self.setAcceptDrops(True)
        self.view.setAcceptDrops(True)
        self.view.installEventFilter(self)

        editor_html = get_resource_dir() / "editor" / "editor.html"
        self.view.load(QUrl.fromLocalFile(str(editor_html)))

    def eventFilter(self, obj: QObject, event: QEvent) -> bool:
        if obj is self.view:
            if event.type() == QEvent.Type.DragEnter:
                mime = event.mimeData()  # type: ignore[attr-defined]
                if mime and mime.hasUrls():
                    event.acceptProposedAction()  # type: ignore[attr-defined]
                    return True
            elif event.type() == QEvent.Type.Drop:
                mime = event.mimeData()  # type: ignore[attr-defined]
                if mime and mime.hasUrls():
                    paths = [Path(u.toLocalFile()) for u in mime.urls() if u.isLocalFile()]
                    if paths:
                        self.files_dropped.emit(paths)
                        event.acceptProposedAction()  # type: ignore[attr-defined]
                        return True
        return super().eventFilter(obj, event)

    def _on_ready(self) -> None:
        self._is_ready = True
        for js in self._pending_calls:
            self.page.runJavaScript(js)
        self._pending_calls.clear()

    def _run_js(self, js: str, callback: Callable[[object], None] | None = None) -> None:
        if not self._is_ready:
            self._pending_calls.append(js)
            return
        if callback is not None:
            self.page.runJavaScript(js, callback)
        else:
            self.page.runJavaScript(js)

    def set_html(self, html: str) -> None:
        self._run_js(f"window.SmartNoteEditor && window.SmartNoteEditor.setContent({json.dumps(html)});")

    def insert_html(self, html: str) -> None:
        self._run_js(f"window.SmartNoteEditor && window.SmartNoteEditor.insertContent({json.dumps(html)});")

    def get_html(self, callback: Callable[[str], None]) -> None:
        self._run_js(
            "window.SmartNoteEditor ? window.SmartNoteEditor.getHTML() : '<p></p>'",
            lambda res: callback(str(res or "<p></p>")),
        )

    def set_editable(self, editable: bool) -> None:
        self._run_js(f"window.SmartNoteEditor && window.SmartNoteEditor.setEditable({json.dumps(editable)});")

    def set_theme(self, theme: str) -> None:
        self._run_js(f"window.SmartNoteEditor && window.SmartNoteEditor.setTheme({json.dumps(theme)});")

    def set_default_direction(self, direction: str) -> None:
        self._run_js(f"window.SmartNoteEditor && window.SmartNoteEditor.setDefaultDirection({json.dumps(direction)});")

    def undo(self) -> None:
        self._run_js("window.SmartNoteEditor && window.SmartNoteEditor.undo();")

    def redo(self) -> None:
        self._run_js("window.SmartNoteEditor && window.SmartNoteEditor.redo();")

    def toggle_bold(self) -> None:
        self._run_js("window.SmartNoteEditor && window.SmartNoteEditor.toggleBold();")

    def toggle_italic(self) -> None:
        self._run_js("window.SmartNoteEditor && window.SmartNoteEditor.toggleItalic();")

    def toggle_underline(self) -> None:
        self._run_js("window.SmartNoteEditor && window.SmartNoteEditor.toggleUnderline();")

    def toggle_strike(self) -> None:
        self._run_js("window.SmartNoteEditor && window.SmartNoteEditor.toggleStrike();")

    def toggle_code(self) -> None:
        self._run_js("window.SmartNoteEditor && window.SmartNoteEditor.toggleCode();")

    def toggle_code_block(self) -> None:
        self._run_js("window.SmartNoteEditor && window.SmartNoteEditor.toggleCodeBlock();")

    def toggle_blockquote(self) -> None:
        self._run_js("window.SmartNoteEditor && window.SmartNoteEditor.toggleBlockquote();")

    def toggle_bullet_list(self) -> None:
        self._run_js("window.SmartNoteEditor && window.SmartNoteEditor.toggleBulletList();")

    def toggle_ordered_list(self) -> None:
        self._run_js("window.SmartNoteEditor && window.SmartNoteEditor.toggleOrderedList();")

    def set_heading(self, level: int) -> None:
        self._run_js(f"window.SmartNoteEditor && window.SmartNoteEditor.setHeading({int(level)});")

    def set_align(self, align: str) -> None:
        self._run_js(f"window.SmartNoteEditor && window.SmartNoteEditor.setAlign({json.dumps(align)});")

    def set_direction(self, direction: str) -> None:
        self._run_js(f"window.SmartNoteEditor && window.SmartNoteEditor.setDirection({json.dumps(direction)});")

    def set_font_size(self, size: str) -> None:
        self._run_js(f"window.SmartNoteEditor && window.SmartNoteEditor.setFontSize({json.dumps(size)});")

    def set_color(self, color: str) -> None:
        self._run_js(f"window.SmartNoteEditor && window.SmartNoteEditor.setColor({json.dumps(color)});")

    def set_highlight(self, color: str) -> None:
        self._run_js(f"window.SmartNoteEditor && window.SmartNoteEditor.setHighlight({json.dumps(color)});")

    def insert_table(self, rows: int = 3, cols: int = 3) -> None:
        self._run_js(f"window.SmartNoteEditor && window.SmartNoteEditor.insertTable({int(rows)}, {int(cols)});")

    def set_link(self, href: str) -> None:
        self._run_js(f"window.SmartNoteEditor && window.SmartNoteEditor.setLink({json.dumps(href)});")

    def insert_math(self, latex: str, is_block: bool) -> None:
        self._run_js(
            f"window.SmartNoteEditor && window.SmartNoteEditor.insertMath({json.dumps(latex)}, {json.dumps(is_block)});"
        )

    def insert_mermaid(self, code: str) -> None:
        self._run_js(
            f"window.SmartNoteEditor && window.SmartNoteEditor.insertMermaid({json.dumps(code)});"
        )

    def insert_callout(self, callout_type: str = "exam") -> None:
        self._run_js(
            f"window.SmartNoteEditor && window.SmartNoteEditor.insertCallout({json.dumps(callout_type)});"
        )

    def insert_image(self, src: str, media_id: str = "", alt: str = "", caption: str = "", status: str = "ready") -> None:
        payload = {
            "src": src,
            "mediaId": media_id,
            "alt": alt,
            "caption": caption,
            "status": status,
        }
        self._run_js(f"window.SmartNoteEditor && window.SmartNoteEditor.insertImage({json.dumps(payload)});")

    def update_media_status(self, media_id: str, status: str, new_src: str = "") -> None:
        self._run_js(
            f"window.SmartNoteEditor && window.SmartNoteEditor.updateMediaStatus({json.dumps(media_id)}, {json.dumps(status)}, {json.dumps(new_src)});"
        )

    def scroll_to_heading(self, index: int) -> None:
        self._run_js(
            f"window.SmartNoteEditor && window.SmartNoteEditor.scrollToHeading({int(index)});"
        )

    def _on_edit_equation(self, pos: int, current_latex: str, is_block: bool) -> None:
        new_latex, ok = QInputDialog.getMultiLineText(
            self,
            "Edit LaTeX Equation",
            "LaTeX Source:",
            current_latex,
        )
        if ok and new_latex.strip():
            self._run_js(
                f"window.SmartNoteEditor && window.SmartNoteEditor.updateMathAt({pos}, {json.dumps(new_latex.strip())}, {json.dumps(is_block)});"
            )

    def _on_edit_mermaid(self, pos: int, current_code: str) -> None:
        new_code, ok = QInputDialog.getMultiLineText(
            self,
            "Edit Mermaid Diagram",
            "Mermaid Source:",
            current_code,
        )
        if ok and new_code.strip():
            self._run_js(
                f"window.SmartNoteEditor && window.SmartNoteEditor.updateMermaidAt({pos}, {json.dumps(new_code.strip())});"
            )

    def _on_edit_caption(self, pos: int, current_caption: str) -> None:
        new_cap, ok = QInputDialog.getText(
            self,
            "Image Caption",
            "Caption:",
            text=current_caption,
        )
        if ok:
            self._run_js(
                f"window.SmartNoteEditor && window.SmartNoteEditor.updateCaptionAt({pos}, {json.dumps(new_cap.strip())});"
            )
