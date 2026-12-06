"""Tests for StudyEngine, StudyDialog, Callout blocks, and Chapter Mastery Checklist."""

from __future__ import annotations

from pathlib import Path

from docx import Document
from PySide6.QtWidgets import QApplication

from smartnote.compiler import NotebookCompiler
from smartnote.config import DataPaths
from smartnote.database import DatabaseManager, SmartNoteRepository
from smartnote.exporters import DocxExporter
from smartnote.i18n import Translator
from smartnote.study import StudyEngine
from smartnote.ui.study_dialog import StudyDialog


def test_study_engine_extracts_cards_and_dialog_works() -> None:
    app = QApplication.instance() or QApplication([])
    html = """
    <h2>Stable Matching</h2>
    <p>A matching with no unstable pair.</p>
    <div data-type="callout" data-callout-type="exam"><p>Check both parties for unstable pair!</p></div>
    <p><strong>Unstable Pair</strong>: A pair that prefers each other over current partners.</p>
    <p>Complexity bound:</p>
    <div data-type="math-block" data-latex="T(n) \\le n^2"></div>
    """
    cards = StudyEngine.extract_cards("Chapter 1", html)
    assert len(cards) >= 4
    categories = {c.category for c in cards}
    assert "Exam Tip" in categories
    assert "Section" in categories
    assert "Definition" in categories
    assert "Equation" in categories

    dlg = StudyDialog("Chapter 1", html, Translator("fa"))
    assert len(dlg.cards) == len(cards)
    dlg._toggle_answer()
    assert dlg.answer_visible is True
    dlg._mark_known()
    assert 0 in dlg.known_indices
    dlg.close()


def test_mastery_flags_and_callout_export(tmp_path: Path) -> None:
    paths = DataPaths(tmp_path / "SmartNoteData")
    repo = SmartNoteRepository(DatabaseManager(paths))
    nb = repo.create_notebook("Study NB")
    ch = repo.create_chapter(
        nb.id,
        "Ch1",
        '<div data-type="callout" data-callout-type="definition"><p>تعریف پایداری</p></div>',
    )
    repo.save_chapter_document(ch.id, mastery_flags="review1,review2")
    loaded_ch = repo.get_chapter(ch.id)
    assert loaded_ch is not None and loaded_ch.mastery_flags == "review1,review2"

    doc = repo.load_chapter_document(ch.id)
    assert doc is not None
    compiled = NotebookCompiler().compile(nb, [(loaded_ch, doc)])
    assert 'data-callout-type="definition"' in compiled.full_html

    docx_out = tmp_path / "study.docx"
    DocxExporter().export(compiled, docx_out)
    assert docx_out.exists()
    word_doc = Document(str(docx_out))
    text = "\n".join(p.text for p in word_doc.paragraphs)
    assert "تعریف پایداری" in text
