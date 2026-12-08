"""Tests for NotebookCompiler, PDF export, and Word (.docx) export with Persian RTL & math."""

from __future__ import annotations

import io
from pathlib import Path

from docx import Document
from PIL import Image
from PySide6.QtWidgets import QApplication

from smartnote.compiler import ExportStyleOptions, NotebookCompiler
from smartnote.config import DataPaths
from smartnote.database import DatabaseManager, SmartNoteRepository
from smartnote.exporters import (
    DocxExporter,
    HtmlExporter,
    MarkdownExporter,
    NotebookArchive,
    PdfExporter,
)


def test_compile_and_export_docx_and_pdf(tmp_path: Path) -> None:
    app = QApplication.instance() or QApplication([])

    paths = DataPaths(tmp_path / "SmartNoteData")
    db = DatabaseManager(paths)
    repo = SmartNoteRepository(db)

    nb = repo.create_notebook("فیزیک کوانتوم", subject="Physics", author="Taha", default_direction="rtl")

    # Create a local image
    img_path = tmp_path / "diagram.png"
    Image.new("RGB", (120, 80), color=(37, 99, 235)).save(img_path, format="PNG")
    img_uri = img_path.as_uri()

    chapters_data = [
        ("فصل اول: مبانی", f'<p dir="rtl">معادله <span data-type="math-inline" data-latex="E = mc^2"></span> بسیار مهم است.</p><img src="{img_uri}" data-caption="نمودار اول"/>'),
        ("فصل دوم: موج", '<div data-type="math-block" data-latex="\\frac{d^2 \\psi}{dx^2} + k^2 \\psi = 0"></div>'),
        ("Chapter 3: Operators", '<table><tr><th>Op</th><th>Symbol</th></tr><tr><td>Hamiltonian</td><td>H</td></tr></table>'),
        ("Chapter 4: Code", '<pre><code class="language-python">x = 42</code></pre>'),
        ("Chapter 5: Links", '<p>See <a href="https://example.com">Reference</a>.</p>'),
    ]

    pairs = []
    for title, html in chapters_data:
        ch = repo.create_chapter(nb.id, title, html)
        doc = repo.load_chapter_document(ch.id)
        assert doc is not None
        pairs.append((ch, doc))

    compiler = NotebookCompiler()
    compiled = compiler.compile(nb, pairs, include_cover=True, include_toc=True, page_breaks=True)

    assert len(compiled.chapters) == 5
    assert compiled.figure_count == 1
    assert compiled.table_count == 1
    assert compiled.equation_count == 1
    assert "Table of Contents" in compiled.full_html or "فهرست مطالب" in compiled.full_html

    # DOCX export
    docx_path = tmp_path / "exports" / "notebook.docx"
    DocxExporter().export(compiled, docx_path)
    assert docx_path.exists() and docx_path.stat().st_size > 5000

    loaded_doc = Document(str(docx_path))
    full_text = "\n".join(p.text for p in loaded_doc.paragraphs)
    assert "فیزیک کوانتوم" in full_text
    assert "فصل اول: مبانی" in full_text
    assert len(loaded_doc.tables) == 1

    # PDF export
    pdf_path = tmp_path / "exports" / "notebook.pdf"
    PdfExporter().export(compiled, pdf_path)
    assert pdf_path.exists() and pdf_path.stat().st_size > 5000
    assert pdf_path.read_bytes()[:4] == b"%PDF"


def test_html_markdown_archive_and_custom_styles(tmp_path: Path) -> None:
    paths = DataPaths(tmp_path / "SmartNoteData")
    db = DatabaseManager(paths)
    repo = SmartNoteRepository(db)

    nb = repo.create_notebook("Algorithms", subject="CS", author="Taha", default_direction="rtl")
    img_dir = paths.media_images_dir(nb.id)
    img_path = img_dir / "fig1.png"
    Image.new("RGB", (64, 64), color=(16, 185, 129)).save(img_path, format="PNG")

    ch = repo.create_chapter(
        nb.id,
        "Stable Matching",
        f'<p>Formula <span data-type="math-inline" data-latex="O(n^2)"></span></p>'
        f'<div data-type="mermaid-block" data-code="flowchart TD\nA-->B"></div>'
        f'<img src="{img_path.as_uri()}" alt="graph"/>',
    )
    doc = repo.load_chapter_document(ch.id)
    assert doc is not None

    opts = ExportStyleOptions(
        template="book",
        font_family="B Nazanin",
        font_size_pt=12.5,
        header_text="Algorithm Design",
        footer_text="University Notes",
        instructor_name="Dr. Smith",
    )
    compiled = NotebookCompiler().compile(nb, [(ch, doc)], style_options=opts)
    assert "B Nazanin" in compiled.full_html
    assert "Algorithm Design" in compiled.full_html
    assert "MTahagho" in compiled.full_html
    assert "https://github.com/Tahagho82/SmartNote" in compiled.full_html

    # Interactive HTML
    html_out = tmp_path / "exports" / "algo.html"
    HtmlExporter().export(compiled, html_out)
    html_text = html_out.read_text(encoding="utf-8")
    assert "data:image/png;base64," in html_text
    assert "filterChapters" in html_text

    # Markdown + Assets
    md_out = tmp_path / "exports" / "md" / "algo.md"
    MarkdownExporter().export(compiled, md_out)
    md_text = md_out.read_text(encoding="utf-8")
    assert "$O(n^2)$" in md_text
    assert "```mermaid" in md_text
    assert (tmp_path / "exports" / "md" / "assets" / "fig1.png").exists()

    # .smartnote Archive export & import
    archive_out = tmp_path / "algo.smartnote"
    NotebookArchive.export_notebook(repo, nb.id, archive_out)
    assert archive_out.exists()

    paths2 = DataPaths(tmp_path / "SmartNoteData2")
    repo2 = SmartNoteRepository(DatabaseManager(paths2))
    imported_nb = NotebookArchive.import_notebook(repo2, archive_out)
    assert imported_nb.title == "Algorithms"
    imported_chapters = repo2.list_chapters(imported_nb.id)
    assert len(imported_chapters) == 1
    assert (paths2.media_images_dir(imported_nb.id) / "fig1.png").exists()
