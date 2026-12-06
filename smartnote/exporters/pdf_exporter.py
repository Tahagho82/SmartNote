"""HTML-to-PDF exporter using PySide6 QWebEnginePage.printToPdf (A4, KaTeX, RTL)."""

from __future__ import annotations

import logging
from pathlib import Path

from PySide6.QtCore import QEventLoop, QMarginsF, QObject, QTimer, QUrl
from PySide6.QtGui import QPageLayout, QPageSize
from PySide6.QtWebEngineCore import QWebEnginePage, QWebEngineSettings

from smartnote.compiler.notebook_compiler import CompiledNotebook
from smartnote.config import get_resource_dir

logger = logging.getLogger("smartnote.export.pdf")


class PdfExporter(QObject):
    """Renders a CompiledNotebook to an A4 PDF file offline using Chromium's print engine."""

    def export(
        self,
        compiled: CompiledNotebook,
        output_path: Path,
        *,
        margin_mm: int = 18,
    ) -> Path:
        output_path = Path(output_path)
        output_path.parent.mkdir(parents=True, exist_ok=True)

        page = QWebEnginePage()
        settings = page.settings()
        settings.setAttribute(QWebEngineSettings.WebAttribute.LocalContentCanAccessFileUrls, True)
        settings.setAttribute(QWebEngineSettings.WebAttribute.JavascriptEnabled, True)

        loop = QEventLoop()
        result_holder: dict[str, object] = {"ok": False}

        def _on_pdf_done(file_path: str, success: bool) -> None:
            result_holder["ok"] = success
            result_holder["path"] = file_path
            loop.quit()

        def _on_load_finished(ok: bool) -> None:
            if not ok:
                logger.warning("WebEngine page load reported false during PDF export.")
            # Give KaTeX JS a moment to finish rendering all math nodes
            def _do_print() -> None:
                layout = QPageLayout(
                    QPageSize(QPageSize.PageSizeId.A4),
                    QPageLayout.Orientation.Portrait,
                    QMarginsF(margin_mm, margin_mm, margin_mm, margin_mm),
                    QPageLayout.Unit.Millimeter,
                )
                page.printToPdf(str(output_path), layout)

            QTimer.singleShot(500, _do_print)

        page.loadFinished.connect(_on_load_finished)
        page.pdfPrintingFinished.connect(_on_pdf_done)

        # Timeout safeguard (30 seconds)
        timeout = QTimer()
        timeout.setSingleShot(True)
        timeout.timeout.connect(loop.quit)
        timeout.start(30000)

        base_url = QUrl.fromLocalFile(str(get_resource_dir() / "editor") + "/")
        page.setHtml(compiled.full_html, base_url)
        loop.exec()
        timeout.stop()

        if not result_holder.get("ok") or not output_path.exists():
            raise RuntimeError(f"Failed to export PDF to {output_path}")

        logger.info("Exported PDF to %s", output_path)
        return output_path
