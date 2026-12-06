"""Smoke test for MainWindow UI initialization, themes, and bilingual RTL switching."""

from __future__ import annotations

from pathlib import Path

from PIL import Image
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication

from smartnote.config import DataPaths
from smartnote.i18n import Translator
from smartnote.ui import MainWindow
from smartnote.ui.productivity_dialogs import CommandPaletteDialog, GlobalSearchDialog


def test_main_window_initializes_and_switches_language_and_theme(tmp_path: Path) -> None:
    app = QApplication.instance() or QApplication([])
    paths = DataPaths(tmp_path / "SmartNoteData")
    win = MainWindow(paths=paths)
    win.show()
    app.processEvents()

    assert win.left_sidebar.list_widget.count() >= 1
    assert win.middle_sidebar.list_widget.count() >= 1

    win._apply_theme("dark")
    assert win.settings.theme == "dark"

    win._apply_language("fa")
    assert win.layoutDirection() == Qt.LayoutDirection.RightToLeft

    win._apply_language("en")
    assert win.layoutDirection() == Qt.LayoutDirection.LeftToRight

    # Multi-chapter selection & batch operations
    nb_id = win._current_notebook_id
    assert nb_id is not None
    c2 = win.repo.create_chapter(nb_id, "Ch 2")
    c3 = win.repo.create_chapter(nb_id, "Ch 3")
    win._refresh_chapters()
    for i in range(win.middle_sidebar.list_widget.count()):
        win.middle_sidebar.list_widget.item(i).setSelected(True)
    selected = win.middle_sidebar.selected_chapter_ids()
    assert len(selected) >= 3

    win._change_chapters_status([c2.id, c3.id], "completed")
    assert win.repo.get_chapter(c2.id).status == "completed"  # type: ignore[union-attr]
    assert win.repo.get_chapter(c3.id).status == "completed"  # type: ignore[union-attr]

    win._delete_chapters([c2.id, c3.id])
    assert win.repo.get_chapter(c2.id) is None
    assert win.repo.get_chapter(c3.id) is None

    # Outline Sidebar
    win.workspace.update_outline("<h1>Part 1</h1><h2>Sub 1.1</h2><h3>Detail</h3>")
    assert win.workspace.outline_list.count() == 3

    # Global Search (including LaTeX)
    c4 = win.repo.create_chapter(
        nb_id,
        "Quantum",
        '<p>Energy formula</p><span data-type="math-inline" data-latex="E = mc^2"></span>',
    )
    gs = GlobalSearchDialog(win.repo, Translator("en"), win)
    hits = gs.search_hits("mc^2")
    assert any(h.chapter_id == c4.id for h in hits)

    # Command Palette
    ran = {"ok": False}
    cp = CommandPaletteDialog([("Run Test Action", lambda: ran.__setitem__("ok", True))], Translator("en"), win)
    cp._filter("Test")
    cp._run_selected()
    assert ran["ok"] is True

    # Drag & Drop .md and .png files
    md_file = tmp_path / "dropped.md"
    md_file.write_text("# Dropped Heading\nBody text", encoding="utf-8")
    png_file = tmp_path / "dropped.png"
    Image.new("RGB", (24, 24), color=(37, 99, 235)).save(png_file, format="PNG")
    win._handle_dropped_files([md_file, png_file])
    assert len(win.repo.list_media_for_notebook(nb_id)) >= 1

    # Split-View PDF Companion
    from smartnote.ui.pdf_panel import parse_first_page
    assert parse_first_page("12-24") == 12
    assert parse_first_page("") == 1
    dummy_pdf = tmp_path / "book.pdf"
    dummy_pdf.write_bytes(b"%PDF-1.4\n%%EOF\n")
    win.workspace.set_source_meta(str(dummy_pdf), "15-20")
    win.workspace._open_source_pdf()
    assert win.workspace.pdf_panel.isVisible() is True
    assert win.workspace.pdf_panel.page_spin.value() == 15
    win.workspace.pdf_panel._on_close()
    assert win.workspace.pdf_panel.isVisible() is False

    win.close()
