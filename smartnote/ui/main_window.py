"""Main desktop window coordinating sidebars, workspace, Smart Paste, media, and autosave."""

from __future__ import annotations

import logging
from pathlib import Path

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QAction, QKeySequence
from PySide6.QtWidgets import (
    QApplication,
    QFileDialog,
    QInputDialog,
    QMainWindow,
    QMessageBox,
    QSplitter,
)

from smartnote.clipboard import SmartPasteImporter, markdown_to_html, sanitize_and_normalize_html
from smartnote.config import AppSettings, DataPaths
from smartnote.database import DatabaseManager, SmartNoteRepository
from smartnote.exporters import NotebookArchive
from smartnote.i18n import Translator
from smartnote.importers import IpynbImporter
from smartnote.media import MediaManager
from .build_dialog import BuildNotebookDialog
from .dialogs import MediaManagerDialog, NotebookSettingsDialog
from .left_sidebar import LeftSidebar
from .middle_sidebar import MiddleSidebar
from .productivity_dialogs import CommandPaletteDialog, GlobalSearchDialog
from .study_dialog import StudyDialog
from .themes import DARK_QSS, LIGHT_QSS
from .workspace import WorkspaceWidget

logger = logging.getLogger("smartnote.ui")


class MainWindow(QMainWindow):
    """SmartNote primary three-panel Windows desktop window."""

    def __init__(self, paths: DataPaths | None = None) -> None:
        super().__init__()
        self.paths = paths or DataPaths()
        self.settings: AppSettings = self.paths.load_settings()
        self.tr = Translator(self.settings.language)

        self.db = DatabaseManager(self.paths)
        self.repo = SmartNoteRepository(self.db)
        self.media_manager = MediaManager(
            self.repo,
            max_image_size_mb=self.settings.max_image_size_mb,
            timeout_sec=self.settings.download_timeout_sec,
            parent=self,
        )
        self.smart_paste = SmartPasteImporter()

        self._current_notebook_id: str | None = None
        self._current_chapter_id: str | None = None
        self._latest_html: str = "<p></p>"
        self._dirty = False

        self.autosave_timer = QTimer(self)
        self.autosave_timer.setSingleShot(True)
        self.autosave_timer.setInterval(self.settings.autosave_interval_ms)
        self.autosave_timer.timeout.connect(self._autosave_now)

        self._setup_ui()
        self._setup_menus()
        self._connect_signals()
        self._apply_theme(self.settings.theme)
        self._apply_language(self.settings.language)

        geom = self.settings.window_geometry
        if len(geom) == 4:
            self.setGeometry(geom[0], geom[1], geom[2], geom[3])

        self._load_initial_data()

    def _setup_ui(self) -> None:
        self.left_sidebar = LeftSidebar(self.tr, self)
        self.middle_sidebar = MiddleSidebar(self.tr, self)
        self.workspace = WorkspaceWidget(self.tr, self)

        self.splitter = QSplitter(Qt.Orientation.Horizontal, self)
        self.splitter.addWidget(self.left_sidebar)
        self.splitter.addWidget(self.middle_sidebar)
        self.splitter.addWidget(self.workspace)
        self.splitter.setSizes([240, 270, 930])
        self.setCentralWidget(self.splitter)

    def _setup_menus(self) -> None:
        mb = self.menuBar()
        self.file_menu = mb.addMenu("File")
        self.act_import_ipynb = self.file_menu.addAction("Import Jupyter (.ipynb) as Chapter", self._prompt_import_ipynb)
        self.file_menu.addSeparator()
        self.act_export_archive = self.file_menu.addAction("Export Notebook (.smartnote)", self._export_smartnote_archive)
        self.act_import_archive = self.file_menu.addAction("Import Notebook (.smartnote)", self._import_smartnote_archive)
        self.file_menu.addSeparator()
        self.act_backup = self.file_menu.addAction("Backup Now", self._create_backup)
        self.act_integrity = self.file_menu.addAction("Check Data Integrity", self._check_integrity)
        self.file_menu.addSeparator()
        self.act_exit = self.file_menu.addAction("Exit", self.close)

        self.edit_menu = mb.addMenu("Edit")
        self.act_smart_paste = self.edit_menu.addAction("Smart Paste", self._handle_smart_paste)
        self.act_smart_paste.setShortcut(QKeySequence("Ctrl+Shift+V"))
        self.act_save = self.edit_menu.addAction("Save Chapter", self._save_current_chapter)
        self.act_save.setShortcut(QKeySequence.StandardKey.Save)
        self.edit_menu.addSeparator()
        self.act_global_search = self.edit_menu.addAction("Global Search", self._open_global_search)
        self.act_global_search.setShortcut(QKeySequence("Ctrl+Shift+F"))
        self.act_cmd_palette = self.edit_menu.addAction("Command Palette", self._open_command_palette)
        self.act_cmd_palette.setShortcut(QKeySequence("Ctrl+K"))

        self.view_menu = mb.addMenu("View")
        self.act_theme_light = self.view_menu.addAction("Light Theme", lambda: self._apply_theme("light"))
        self.act_theme_dark = self.view_menu.addAction("Dark Theme", lambda: self._apply_theme("dark"))
        self.view_menu.addSeparator()
        self.act_lang_en = self.view_menu.addAction("English", lambda: self._apply_language("en"))
        self.act_lang_fa = self.view_menu.addAction("فارسی (Persian RTL)", lambda: self._apply_language("fa"))

        self.tools_menu = mb.addMenu("Tools")
        self.act_build = self.tools_menu.addAction("Build Complete Notebook", self._open_build_dialog)
        self.act_media = self.tools_menu.addAction("Media Manager", self._open_media_manager)

    def _connect_signals(self) -> None:
        # Left sidebar
        self.left_sidebar.notebook_selected.connect(self._select_notebook)
        self.left_sidebar.create_notebook_requested.connect(self._create_notebook)
        self.left_sidebar.rename_notebook_requested.connect(self._rename_notebook)
        self.left_sidebar.delete_notebook_requested.connect(self._delete_notebook)
        self.left_sidebar.settings_notebook_requested.connect(self._open_notebook_settings)
        self.left_sidebar.search_changed.connect(self._refresh_notebooks)

        # Middle sidebar
        self.middle_sidebar.chapter_selected.connect(self._select_chapter)
        self.middle_sidebar.create_chapter_requested.connect(self._create_chapter)
        self.middle_sidebar.import_ipynb_requested.connect(self._prompt_import_ipynb)
        self.middle_sidebar.rename_chapter_requested.connect(self._rename_chapter)
        self.middle_sidebar.delete_chapters_requested.connect(self._delete_chapters)
        self.middle_sidebar.duplicate_chapters_requested.connect(self._duplicate_chapters)
        self.middle_sidebar.move_chapters_requested.connect(self._move_chapters)
        self.middle_sidebar.status_change_chapters_requested.connect(self._change_chapters_status)
        self.middle_sidebar.chapters_reordered.connect(self._reorder_chapters)
        self.middle_sidebar.search_changed.connect(self._refresh_chapters)

        # Workspace & Editor
        self.workspace.title_edited.connect(self._on_title_edited)
        self.workspace.source_meta_changed.connect(self._on_source_meta_changed)
        self.workspace.mastery_changed.connect(self._on_mastery_changed)
        self.workspace.study_mode_requested.connect(self._open_study_mode)
        self.workspace.save_requested.connect(self._save_current_chapter)
        self.workspace.smart_paste_requested.connect(self._handle_smart_paste)
        self.workspace.media_manager_requested.connect(self._open_media_manager)
        self.workspace.build_notebook_requested.connect(self._open_build_dialog)
        self.workspace.insert_local_image_requested.connect(self._insert_local_image)
        self.workspace.editor.content_changed.connect(self._on_editor_content_changed)
        self.workspace.editor.retry_media_requested.connect(self._retry_media_by_id)
        self.workspace.editor.files_dropped.connect(self._handle_dropped_files)

        # Media manager async updates
        self.media_manager.image_ready.connect(self._on_media_ready)
        self.media_manager.image_failed.connect(self._on_media_failed)
        self.media_manager.queue_changed.connect(self._on_media_queue_changed)

    def _load_initial_data(self) -> None:
        notebooks = self.repo.list_notebooks()
        if not notebooks:
            nb = self.repo.create_notebook("My Study Notebook", subject="General")
            self.repo.create_chapter(nb.id, "Chapter 1: Introduction", "<p></p>")
            notebooks = [nb]

        target_nb = self.settings.last_notebook_id
        if not any(n.id == target_nb for n in notebooks):
            target_nb = notebooks[0].id

        self.left_sidebar.set_notebooks(notebooks, selected_id=target_nb)
        self._select_notebook(target_nb)

    # ------------------------------------------------------------------
    # Theme & Language
    # ------------------------------------------------------------------

    def _apply_theme(self, theme: str) -> None:
        self.settings.theme = theme
        app = QApplication.instance()
        if app:
            app.setStyleSheet(DARK_QSS if theme == "dark" else LIGHT_QSS)
        self.workspace.editor.set_theme(theme)

    def _apply_language(self, lang: str) -> None:
        self.settings.language = lang
        self.tr.language = lang
        direction = Qt.LayoutDirection.RightToLeft if self.tr.is_rtl else Qt.LayoutDirection.LeftToRight
        self.setLayoutDirection(direction)
        self.setWindowTitle(self.tr.t("app_title"))

        # Retranslate top menu bar
        if self.tr.is_rtl:
            self.file_menu.setTitle("فایل")
            self.edit_menu.setTitle("ویرایش")
            self.view_menu.setTitle("نمایش")
            self.tools_menu.setTitle("ابزارها")
        else:
            self.file_menu.setTitle("File")
            self.edit_menu.setTitle("Edit")
            self.view_menu.setTitle("View")
            self.tools_menu.setTitle("Tools")

        nb = self.repo.get_notebook(self._current_notebook_id) if self._current_notebook_id else None
        if nb and nb.default_direction in ("ltr", "rtl"):
            self.workspace.editor.set_default_direction(nb.default_direction)
        else:
            self.workspace.editor.set_default_direction("rtl" if self.tr.is_rtl else "auto")

        self.left_sidebar.retranslate()
        self.middle_sidebar.retranslate()
        self.workspace.retranslate()
        self.workspace.set_save_state("unsaved" if self._dirty else "saved")
        self._refresh_chapters()

    # ------------------------------------------------------------------
    # Notebooks
    # ------------------------------------------------------------------

    def _refresh_notebooks(self, search: str = "") -> None:
        notebooks = self.repo.list_notebooks(search)
        self.left_sidebar.set_notebooks(notebooks, selected_id=self._current_notebook_id)

    def _select_notebook(self, notebook_id: str) -> None:
        if self._dirty and self._current_chapter_id:
            self._save_current_chapter()
        self._current_notebook_id = notebook_id
        self.settings.last_notebook_id = notebook_id
        nb = self.repo.get_notebook(notebook_id)
        if nb:
            self.workspace.editor.set_default_direction(nb.default_direction)

        chapters = self.repo.list_chapters(notebook_id)
        target_ch = self.settings.last_chapter_id
        if not any(c.id == target_ch for c in chapters):
            target_ch = chapters[0].id if chapters else None

        self.middle_sidebar.set_chapters(chapters, selected_id=target_ch)
        if target_ch:
            self._select_chapter(target_ch)
        else:
            self._current_chapter_id = None
            self.workspace.title_input.setText("")
            self.workspace.editor.set_html("<p></p>")

    def _create_notebook(self, title: str) -> None:
        nb = self.repo.create_notebook(title)
        self._refresh_notebooks(self.left_sidebar.search_input.text())
        self.left_sidebar.set_notebooks(self.repo.list_notebooks(), selected_id=nb.id)
        self._select_notebook(nb.id)

    def _rename_notebook(self, nb_id: str, new_title: str) -> None:
        self.repo.update_notebook(nb_id, title=new_title)
        self._refresh_notebooks(self.left_sidebar.search_input.text())

    def _delete_notebook(self, nb_id: str) -> None:
        self.repo.delete_notebook(nb_id)
        notebooks = self.repo.list_notebooks()
        if not notebooks:
            nb = self.repo.create_notebook("My Study Notebook")
            notebooks = [nb]
        self._current_notebook_id = notebooks[0].id
        self.left_sidebar.set_notebooks(notebooks, selected_id=notebooks[0].id)
        self._select_notebook(notebooks[0].id)

    def _open_notebook_settings(self, nb_id: str) -> None:
        nb = self.repo.get_notebook(nb_id)
        if not nb:
            return
        dlg = NotebookSettingsDialog(nb, self.tr, self)
        if dlg.exec():
            vals = dlg.values()
            self.repo.update_notebook(nb_id, **vals)
            self._refresh_notebooks(self.left_sidebar.search_input.text())
            self.workspace.editor.set_default_direction(vals["default_direction"])

    # ------------------------------------------------------------------
    # Chapters
    # ------------------------------------------------------------------

    def _refresh_chapters(self, search: str = "") -> None:
        if not self._current_notebook_id:
            return
        q = search or self.middle_sidebar.search_input.text()
        chapters = self.repo.list_chapters(self._current_notebook_id, q)
        self.middle_sidebar.set_chapters(chapters, selected_id=self._current_chapter_id)

    def _select_chapter(self, chapter_id: str) -> None:
        if self._dirty and self._current_chapter_id and self._current_chapter_id != chapter_id:
            self._save_current_chapter()

        ch = self.repo.get_chapter(chapter_id)
        doc = self.repo.load_chapter_document(chapter_id)
        if not ch or not doc:
            return

        # Crash recovery check
        if ch.has_unsaved_draft:
            draft = self.repo.load_draft(chapter_id)
            if draft:
                ans = QMessageBox.question(
                    self,
                    "Recover Unsaved Work",
                    f"Chapter '{ch.title}' has an unsaved recovery draft from {draft.updated_at}.\nRecover it?",
                )
                if ans == QMessageBox.StandardButton.Yes:
                    doc = draft
                else:
                    self.repo.clear_draft(chapter_id)

        self._current_chapter_id = chapter_id
        self.settings.last_chapter_id = chapter_id
        self._latest_html = doc.html
        self._dirty = False

        self.workspace.title_input.blockSignals(True)
        self.workspace.title_input.setText(doc.title)
        self.workspace.title_input.blockSignals(False)
        self.workspace.set_source_meta(doc.source_pdf, doc.source_pages)
        self.workspace.set_mastery_flags(ch.mastery_flags)
        self.workspace.update_outline(doc.html)
        self.workspace.editor.set_html(doc.html)
        self.workspace.set_save_state("saved")

    def _create_chapter(self, title: str) -> None:
        if not self._current_notebook_id:
            return
        ch = self.repo.create_chapter(self._current_notebook_id, title)
        self._refresh_chapters()
        self.middle_sidebar.set_chapters(
            self.repo.list_chapters(self._current_notebook_id),
            selected_id=ch.id,
        )
        self._select_chapter(ch.id)

    def _rename_chapter(self, ch_id: str, new_title: str) -> None:
        self.repo.rename_chapter(ch_id, new_title)
        if ch_id == self._current_chapter_id:
            self.workspace.title_input.setText(new_title)
        self._refresh_chapters()

    def _delete_chapters(self, ch_ids: list[str]) -> None:
        for ch_id in ch_ids:
            self.repo.delete_chapter(ch_id)
            if ch_id == self._current_chapter_id:
                self._current_chapter_id = None
        if self._current_notebook_id:
            chapters = self.repo.list_chapters(self._current_notebook_id)
            next_id = self._current_chapter_id or (chapters[0].id if chapters else None)
            self.middle_sidebar.set_chapters(chapters, selected_id=next_id)
            if next_id:
                self._select_chapter(next_id)
            else:
                self.workspace.title_input.setText("")
                self.workspace.set_source_meta("", "")
                self.workspace.editor.set_html("<p></p>")

    def _duplicate_chapters(self, ch_ids: list[str]) -> None:
        last_dup = None
        for ch_id in ch_ids:
            dup = self.repo.duplicate_chapter(ch_id)
            if dup:
                last_dup = dup
        self._refresh_chapters()
        if last_dup:
            self._select_chapter(last_dup.id)

    def _move_chapters(self, ch_ids: list[str]) -> None:
        notebooks = [n for n in self.repo.list_notebooks() if n.id != self._current_notebook_id]
        if not notebooks:
            QMessageBox.information(self, self.tr.t("move_chapter"), "Create another notebook first.")
            return
        names = [n.title for n in notebooks]
        chosen, ok = QInputDialog.getItem(self, self.tr.t("move_chapter"), "Target Notebook:", names, 0, False)
        if ok and chosen:
            target = next((n for n in notebooks if n.title == chosen), None)
            if target:
                for ch_id in ch_ids:
                    self.repo.move_chapter(ch_id, target.id)
                    if ch_id == self._current_chapter_id:
                        self._current_chapter_id = None
                self._refresh_chapters()

    def _change_chapters_status(self, ch_ids: list[str], status: str) -> None:
        for ch_id in ch_ids:
            self.repo.save_chapter_document(ch_id, status=status)
        self._refresh_chapters()

    def _reorder_chapters(self, ordered_ids: list[str]) -> None:
        if self._current_notebook_id:
            self.repo.reorder_chapters(self._current_notebook_id, ordered_ids)
            self._refresh_chapters()

    # ------------------------------------------------------------------
    # Editing, Smart Paste, Autosave
    # ------------------------------------------------------------------

    def _on_title_edited(self, new_title: str) -> None:
        if self._current_chapter_id and new_title.strip():
            self.repo.rename_chapter(self._current_chapter_id, new_title.strip())
            self._refresh_chapters()

    def _on_source_meta_changed(self, source_pdf: str, source_pages: str) -> None:
        if self._current_chapter_id:
            self.repo.save_chapter_document(
                self._current_chapter_id,
                source_pdf=source_pdf.strip(),
                source_pages=source_pages.strip(),
            )

    def _on_mastery_changed(self, flags_csv: str) -> None:
        if self._current_chapter_id:
            self.repo.save_chapter_document(self._current_chapter_id, mastery_flags=flags_csv)
            self._refresh_chapters()

    def _open_study_mode(self) -> None:
        if not self._current_chapter_id:
            return
        title = self.workspace.title_input.text().strip() or "Chapter"
        dlg = StudyDialog(title, self._latest_html, self.tr, self)
        dlg.exec()

    def _on_editor_content_changed(self, html: str) -> None:
        self._latest_html = html
        self._dirty = True
        self.workspace.set_save_state("unsaved")
        self.workspace.update_outline(html)
        if self._current_chapter_id:
            self.repo.save_draft(
                self._current_chapter_id,
                self.workspace.title_input.text().strip() or "Untitled",
                html,
            )
        self.autosave_timer.start()

    def _autosave_now(self) -> None:
        if self._dirty and self._current_chapter_id:
            self._save_current_chapter()

    def _save_current_chapter(self) -> None:
        if not self._current_chapter_id:
            return
        self.workspace.set_save_state("saving")
        ch_id = self._current_chapter_id
        title = self.workspace.title_input.text().strip() or "Untitled"

        def _after_html(html: str) -> None:
            self._latest_html = html
            self.repo.save_chapter_document(ch_id, title=title, html=html)
            self._dirty = False
            self.workspace.set_save_state("saved")
            self._refresh_chapters()

        self.workspace.editor.get_html(_after_html)

    def _handle_smart_paste(self) -> None:
        if not self._current_notebook_id:
            return
        if not self._current_chapter_id:
            self._create_chapter("Chapter 1")

        mime = QApplication.clipboard().mimeData()
        result = self.smart_paste.import_mime_data(mime)
        if result.kind == "empty":
            return

        if result.kind == "image" and result.image is not None:
            asset = self.media_manager.save_qimage(
                self._current_notebook_id,
                self._current_chapter_id,
                result.image,
            )
            self.workspace.editor.insert_image(
                src=Path(asset.local_path).as_uri(),
                media_id=asset.id,
                status="ready",
            )
            return

        sections = self.smart_paste.split_html_into_chapters(result.html)
        if sections:
            ans = QMessageBox.question(
                self,
                self.tr.t("split_paste_title"),
                self.tr.t("split_paste_prompt", count=len(sections)),
            )
            if ans == QMessageBox.StandardButton.Yes:
                last_created = None
                for sec_title, sec_html in sections:
                    ch = self.repo.create_chapter(self._current_notebook_id, sec_title, sec_html)
                    processed_sec, _q = self.media_manager.process_html_images(
                        self._current_notebook_id,
                        ch.id,
                        sec_html,
                    )
                    if processed_sec != sec_html:
                        self.repo.save_chapter_document(ch.id, html=processed_sec)
                    last_created = ch
                self._refresh_chapters()
                if last_created:
                    self.middle_sidebar.set_chapters(
                        self.repo.list_chapters(self._current_notebook_id),
                        selected_id=last_created.id,
                    )
                    self._select_chapter(last_created.id)
                return

        processed_html, _queued = self.media_manager.process_html_images(
            self._current_notebook_id,
            self._current_chapter_id,
            result.html,
        )
        self.workspace.editor.insert_html(processed_html)

    def _insert_local_image(self, file_path: Path) -> None:
        if not self._current_notebook_id:
            return
        try:
            asset = self.media_manager.save_local_file(
                self._current_notebook_id,
                self._current_chapter_id,
                file_path,
            )
            self.workspace.editor.insert_image(
                src=Path(asset.local_path).as_uri(),
                media_id=asset.id,
                status="ready",
            )
        except Exception as exc:
            QMessageBox.warning(self, self.tr.t("insert_image"), str(exc))

    def _retry_media_by_id(self, media_id: str) -> None:
        if not self._current_notebook_id:
            return
        assets = self.repo.list_media_for_notebook(self._current_notebook_id)
        for a in assets:
            if a.id == media_id:
                self.workspace.editor.update_media_status(media_id, "downloading", "")
                self.media_manager.retry_download(a)
                break

    def _on_media_ready(self, media_id: str, local_uri: str) -> None:
        self.workspace.editor.update_media_status(media_id, "ready", local_uri)
        self._on_editor_content_changed(self._latest_html)

    def _on_media_failed(self, media_id: str, _url: str, _err: str) -> None:
        self.workspace.editor.update_media_status(media_id, "failed", "")

    def _on_media_queue_changed(self, active: int) -> None:
        if active > 0:
            self.workspace.set_media_status(self.tr.t("downloading_images", count=active), True)
        else:
            self.workspace.set_media_status("", False)

    # ------------------------------------------------------------------
    # Tools & Maintenance
    # ------------------------------------------------------------------

    def _open_media_manager(self) -> None:
        if not self._current_notebook_id:
            return
        dlg = MediaManagerDialog(
            self._current_notebook_id,
            self.repo,
            self.media_manager,
            self.tr,
            self,
        )
        dlg.exec()

    def _open_build_dialog(self) -> None:
        if not self._current_notebook_id:
            return
        if self._dirty and self._current_chapter_id:
            self.repo.save_chapter_document(
                self._current_chapter_id,
                title=self.workspace.title_input.text().strip() or "Untitled",
                html=self._latest_html,
            )
            self._dirty = False
            self.workspace.set_save_state("saved")

        nb = self.repo.get_notebook(self._current_notebook_id)
        if not nb:
            return
        chapters = self.repo.list_chapters(nb.id)
        dlg = BuildNotebookDialog(
            nb,
            chapters,
            self.repo,
            self.tr,
            default_margin_mm=self.settings.pdf_margin_mm,
            parent=self,
        )
        dlg.exec()

    def _create_backup(self) -> None:
        try:
            path = self.db.create_backup("manual")
            QMessageBox.information(self, self.tr.t("backup_now"), f"Backup created at:\n{path}")
        except Exception as exc:
            QMessageBox.critical(self, "Backup Error", str(exc))

    def _export_smartnote_archive(self) -> None:
        if not self._current_notebook_id:
            return
        nb = self.repo.get_notebook(self._current_notebook_id)
        if not nb:
            return
        default_path = self.paths.backups_dir / f"{nb.title}.smartnote"
        out_path, _ = QFileDialog.getSaveFileName(
            self,
            "Export Notebook (.smartnote)",
            str(default_path),
            "SmartNote Archive (*.smartnote)",
        )
        if not out_path:
            return
        try:
            saved = NotebookArchive.export_notebook(self.repo, nb.id, Path(out_path))
            QMessageBox.information(self, "Export Archive", f"Notebook exported to:\n{saved}")
        except Exception as exc:
            QMessageBox.critical(self, "Export Error", str(exc))

    def _import_smartnote_archive(self) -> None:
        in_path, _ = QFileDialog.getOpenFileName(
            self,
            "Import Notebook (.smartnote)",
            str(self.paths.backups_dir),
            "SmartNote Archive (*.smartnote)",
        )
        if not in_path:
            return
        try:
            nb = NotebookArchive.import_notebook(self.repo, Path(in_path))
            self._refresh_notebooks()
            self.left_sidebar.set_notebooks(self.repo.list_notebooks(), selected_id=nb.id)
            self._select_notebook(nb.id)
            QMessageBox.information(self, "Import Archive", f"Imported notebook '{nb.title}' successfully.")
        except Exception as exc:
            QMessageBox.critical(self, "Import Error", str(exc))

    def _check_integrity(self) -> None:
        res = self.db.check_integrity()
        if res["ok"]:
            QMessageBox.information(self, self.tr.t("integrity_check"), "All database and media files passed integrity checks.")
        else:
            issues = "\n".join(res["issues"])  # type: ignore[arg-type]
            QMessageBox.warning(self, self.tr.t("integrity_check"), f"Issues found:\n{issues}")

    def _jump_to_chapter(self, notebook_id: str, chapter_id: str) -> None:
        if notebook_id != self._current_notebook_id:
            self.left_sidebar.set_notebooks(self.repo.list_notebooks(), selected_id=notebook_id)
            self._select_notebook(notebook_id)
        self.middle_sidebar.set_chapters(self.repo.list_chapters(notebook_id), selected_id=chapter_id)
        self._select_chapter(chapter_id)

    def _open_global_search(self) -> None:
        dlg = GlobalSearchDialog(self.repo, self.tr, self)
        if dlg.exec() and dlg.selected_target:
            nb_id, ch_id = dlg.selected_target
            self._jump_to_chapter(nb_id, ch_id)

    def _open_command_palette(self) -> None:
        commands = [
            ("Smart Paste (Ctrl+Shift+V)", self._handle_smart_paste),
            ("Save Chapter (Ctrl+S)", self._save_current_chapter),
            ("Global Search (Ctrl+Shift+F)", self._open_global_search),
            ("Study & Quiz Mode", self._open_study_mode),
            ("Build Complete Notebook", self._open_build_dialog),
            ("Media Manager", self._open_media_manager),
            ("Toggle Outline Sidebar", lambda: self.workspace.outline_btn.toggle()),
            ("Theme: Light", lambda: self._apply_theme("light")),
            ("Theme: Dark", lambda: self._apply_theme("dark")),
            ("Language: English", lambda: self._apply_language("en")),
            ("Language: فارسی (Persian RTL)", lambda: self._apply_language("fa")),
            ("Export Notebook (.smartnote)", self._export_smartnote_archive),
            ("Import Notebook (.smartnote)", self._import_smartnote_archive),
            ("Import Jupyter (.ipynb) as Chapter", self._prompt_import_ipynb),
            ("Backup Now", self._create_backup),
        ]
        for nb in self.repo.list_notebooks():
            for ch in self.repo.list_chapters(nb.id):
                commands.append(
                    (
                        f"Go to: {nb.title} / {ch.title}",
                        lambda n=nb.id, c=ch.id: self._jump_to_chapter(n, c),
                    )
                )
        dlg = CommandPaletteDialog(commands, self.tr, self)
        dlg.exec()

    def _handle_dropped_files(self, paths: list[Path]) -> None:
        if not self._current_notebook_id:
            return
        if not self._current_chapter_id:
            self._create_chapter("Chapter 1")
        image_exts = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp"}
        text_exts = {".md", ".txt"}
        for p in paths:
            ext = p.suffix.lower()
            if ext == ".ipynb" and p.exists():
                self.import_ipynb_files([p])
            elif ext in image_exts:
                self._insert_local_image(p)
            elif ext in text_exts and p.exists():
                raw = p.read_text(encoding="utf-8", errors="replace")
                html = sanitize_and_normalize_html(markdown_to_html(raw))
                processed_html, _q = self.media_manager.process_html_images(
                    self._current_notebook_id,
                    self._current_chapter_id,
                    html,
                )
                self.workspace.editor.insert_html(processed_html)

    def _prompt_import_ipynb(self) -> None:
        if not self._current_notebook_id:
            return
        files, _ = QFileDialog.getOpenFileNames(
            self,
            "Import Jupyter Notebook (.ipynb)",
            "",
            "Jupyter Notebooks (*.ipynb)",
        )
        if files:
            self.import_ipynb_files([Path(f) for f in files])

    def import_ipynb_files(self, paths: list[Path]) -> list[str]:
        if not self._current_notebook_id:
            return []
        created_ids: list[str] = []
        for p in paths:
            try:
                title, html = IpynbImporter.parse_file(p)
                ch = self.repo.create_chapter(self._current_notebook_id, title, html)
                processed_html, _q = self.media_manager.process_html_images(
                    self._current_notebook_id,
                    ch.id,
                    html,
                )
                if processed_html != html:
                    self.repo.save_chapter_document(ch.id, html=processed_html)
                created_ids.append(ch.id)
            except Exception as exc:
                QMessageBox.warning(self, "Import .ipynb Error", f"Failed to import {p.name}:\n{exc}")
        if created_ids:
            self._refresh_chapters()
            self.middle_sidebar.set_chapters(
                self.repo.list_chapters(self._current_notebook_id),
                selected_id=created_ids[-1],
            )
            self._select_chapter(created_ids[-1])
        return created_ids

    def closeEvent(self, event) -> None:
        if self._dirty and self._current_chapter_id:
            self.repo.save_chapter_document(
                self._current_chapter_id,
                title=self.workspace.title_input.text().strip() or "Untitled",
                html=self._latest_html,
            )
        g = self.geometry()
        self.settings.window_geometry = [g.x(), g.y(), g.width(), g.height()]
        self.paths.save_settings(self.settings)
        super().closeEvent(event)
