"""Tests for SQLite database, migrations, atomic JSON persistence, backups, and integrity."""

from __future__ import annotations

from pathlib import Path

from smartnote.config import DataPaths
from smartnote.database import DatabaseManager, SmartNoteRepository


def test_notebook_and_chapter_persistence_across_reopen(tmp_path: Path) -> None:
    paths = DataPaths(tmp_path / "SmartNoteData")
    db1 = DatabaseManager(paths)
    repo1 = SmartNoteRepository(db1)

    nb = repo1.create_notebook("Linear Algebra", subject="Math", author="Student")
    created_ids = []
    for i in range(1, 6):
        ch = repo1.create_chapter(nb.id, f"Chapter {i}", f"<p>Content {i}</p>")
        created_ids.append(ch.id)

    # Reopen from disk
    db2 = DatabaseManager(paths)
    repo2 = SmartNoteRepository(db2)
    notebooks = repo2.list_notebooks()
    assert len(notebooks) == 1
    assert notebooks[0].title == "Linear Algebra"

    chapters = repo2.list_chapters(nb.id)
    assert len(chapters) == 5
    for i, ch in enumerate(chapters, start=1):
        doc = repo2.load_chapter_document(ch.id)
        assert doc is not None
        assert f"Content {i}" in doc.html


def test_reorder_duplicate_move_and_draft_recovery(tmp_path: Path) -> None:
    paths = DataPaths(tmp_path / "SmartNoteData")
    db = DatabaseManager(paths)
    repo = SmartNoteRepository(db)

    nb1 = repo.create_notebook("NB1")
    nb2 = repo.create_notebook("NB2")
    c1 = repo.create_chapter(nb1.id, "First", "<p>One</p>")
    c2 = repo.create_chapter(nb1.id, "Second", "<p>Two</p>")

    repo.reorder_chapters(nb1.id, [c2.id, c1.id])
    reordered = repo.list_chapters(nb1.id)
    assert [c.id for c in reordered] == [c2.id, c1.id]

    dup = repo.duplicate_chapter(c1.id)
    assert dup is not None
    assert "Copy" in dup.title

    repo.save_draft(c1.id, "First", "<p>Recovered Draft</p>")
    ch_meta = repo.get_chapter(c1.id)
    assert ch_meta is not None and ch_meta.has_unsaved_draft is True
    draft = repo.load_draft(c1.id)
    assert draft is not None and "Recovered Draft" in draft.html

    moved = repo.move_chapter(c2.id, nb2.id)
    assert moved is not None
    assert moved.notebook_id == nb2.id
    assert len(repo.list_chapters(nb2.id)) == 1

    integrity = db.check_integrity()
    assert integrity["ok"] is True

    backup_dir = db.create_backup("test")
    assert (backup_dir / "smartnote.db").exists()


def test_source_pdf_and_pages_persistence(tmp_path: Path) -> None:
    paths = DataPaths(tmp_path / "SmartNoteData")
    db = DatabaseManager(paths)
    repo = SmartNoteRepository(db)

    nb = repo.create_notebook("Textbook Notes")
    ch = repo.create_chapter(
        nb.id,
        "Chapter 1",
        "<p>Summary</p>",
        source_pdf="C:/Books/Calculus.pdf",
        source_pages="12-19",
    )
    assert ch.source_pdf == "C:/Books/Calculus.pdf"
    assert ch.source_pages == "12-19"

    repo.save_chapter_document(ch.id, source_pages="12-25")
    loaded = repo.load_chapter_document(ch.id)
    assert loaded is not None
    assert loaded.source_pdf == "C:/Books/Calculus.pdf"
    assert loaded.source_pages == "12-25"
