"""Repository layer for notebooks, chapters, atomic JSON files, drafts, and media."""

from __future__ import annotations

import json
import logging
import os
import re
import shutil
import sqlite3
import uuid
from pathlib import Path
from typing import Any

from .db import DatabaseManager, utc_now_iso
from .models import Chapter, ChapterDocument, MediaAsset, Notebook

logger = logging.getLogger("smartnote.repo")


def _atomic_write_json(path: Path, payload: dict[str, Any]) -> None:
    """Atomically write JSON to disk using temp file + fsync + os.replace."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = path.with_name(f".{path.name}.{uuid.uuid4().hex[:8]}.tmp")
    data = json.dumps(payload, indent=2, ensure_ascii=False)
    with open(tmp_path, "w", encoding="utf-8") as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp_path, path)


def _count_words_from_html(html: str) -> int:
    text = re.sub(r"<[^>]+>", " ", html)
    tokens = [t for t in text.split() if t.strip()]
    return len(tokens)


class SmartNoteRepository:
    """High-level data access for notebooks, chapters, drafts, and media assets."""

    def __init__(self, db: DatabaseManager) -> None:
        self.db = db
        self.paths = db.paths

    # ------------------------------------------------------------------
    # Notebooks
    # ------------------------------------------------------------------

    def list_notebooks(self, search: str = "") -> list[Notebook]:
        query = "SELECT * FROM notebooks"
        params: tuple[Any, ...] = ()
        if search.strip():
            query += " WHERE title LIKE ? OR subject LIKE ?"
            like = f"%{search.strip()}%"
            params = (like, like)
        query += " ORDER BY updated_at DESC, title ASC"
        with self.db.connect() as conn:
            rows = conn.execute(query, params).fetchall()
        return [self._row_to_notebook(r) for r in rows]

    def get_notebook(self, notebook_id: str) -> Notebook | None:
        with self.db.connect() as conn:
            row = conn.execute("SELECT * FROM notebooks WHERE id = ?", (notebook_id,)).fetchone()
        return self._row_to_notebook(row) if row else None

    def create_notebook(
        self,
        title: str,
        description: str = "",
        subject: str = "",
        author: str = "",
        default_direction: str = "auto",
    ) -> Notebook:
        clean_title = title.strip() or "Untitled Notebook"
        nb_id = f"nb_{uuid.uuid4().hex[:10]}"
        now = utc_now_iso()
        self.paths.notebook_dir(nb_id)
        with self.db.transaction() as conn:
            conn.execute(
                """
                INSERT INTO notebooks (
                    id, title, description, subject, author, default_direction,
                    settings_json, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (nb_id, clean_title, description, subject, author, default_direction, "{}", now, now),
            )
        return Notebook(
            id=nb_id,
            title=clean_title,
            description=description,
            subject=subject,
            author=author,
            default_direction=default_direction,
            settings={},
            created_at=now,
            updated_at=now,
        )

    def update_notebook(
        self,
        notebook_id: str,
        *,
        title: str | None = None,
        description: str | None = None,
        subject: str | None = None,
        author: str | None = None,
        default_direction: str | None = None,
        settings: dict[str, Any] | None = None,
    ) -> Notebook | None:
        existing = self.get_notebook(notebook_id)
        if not existing:
            return None
        new_title = title.strip() if title is not None and title.strip() else existing.title
        new_desc = description if description is not None else existing.description
        new_subj = subject if subject is not None else existing.subject
        new_auth = author if author is not None else existing.author
        new_dir = default_direction if default_direction is not None else existing.default_direction
        new_settings = settings if settings is not None else existing.settings
        now = utc_now_iso()

        with self.db.transaction() as conn:
            conn.execute(
                """
                UPDATE notebooks
                SET title = ?, description = ?, subject = ?, author = ?,
                    default_direction = ?, settings_json = ?, updated_at = ?
                WHERE id = ?
                """,
                (
                    new_title,
                    new_desc,
                    new_subj,
                    new_auth,
                    new_dir,
                    json.dumps(new_settings, ensure_ascii=False),
                    now,
                    notebook_id,
                ),
            )
        return self.get_notebook(notebook_id)

    def delete_notebook(self, notebook_id: str) -> bool:
        with self.db.transaction() as conn:
            cur = conn.execute("DELETE FROM notebooks WHERE id = ?", (notebook_id,))
            deleted = cur.rowcount > 0
        if deleted:
            nb_dir = self.paths.notebooks_dir / self.paths._safe_segment(notebook_id)
            if nb_dir.exists():
                shutil.rmtree(nb_dir, ignore_errors=True)
        return deleted

    # ------------------------------------------------------------------
    # Chapters
    # ------------------------------------------------------------------

    def list_chapters(self, notebook_id: str, search: str = "") -> list[Chapter]:
        query = "SELECT * FROM chapters WHERE notebook_id = ?"
        params: list[Any] = [notebook_id]
        if search.strip():
            query += " AND title LIKE ?"
            params.append(f"%{search.strip()}%")
        query += " ORDER BY sort_order ASC, created_at ASC"
        with self.db.connect() as conn:
            rows = conn.execute(query, tuple(params)).fetchall()
        return [self._row_to_chapter(r) for r in rows]

    def get_chapter(self, chapter_id: str) -> Chapter | None:
        with self.db.connect() as conn:
            row = conn.execute("SELECT * FROM chapters WHERE id = ?", (chapter_id,)).fetchone()
        return self._row_to_chapter(row) if row else None

    def _unique_chapter_title(self, conn: sqlite3.Connection, notebook_id: str, desired: str, exclude_id: str | None = None) -> str:
        base = desired.strip() or "Untitled Chapter"
        candidate = base
        idx = 2
        while True:
            if exclude_id:
                row = conn.execute(
                    "SELECT id FROM chapters WHERE notebook_id = ? AND title = ? AND id != ?",
                    (notebook_id, candidate, exclude_id),
                ).fetchone()
            else:
                row = conn.execute(
                    "SELECT id FROM chapters WHERE notebook_id = ? AND title = ?",
                    (notebook_id, candidate),
                ).fetchone()
            if row is None:
                return candidate
            candidate = f"{base} ({idx})"
            idx += 1

    def create_chapter(
        self,
        notebook_id: str,
        title: str = "New Chapter",
        html: str = "<p></p>",
        direction: str = "auto",
        status: str = "draft",
        source_pdf: str = "",
        source_pages: str = "",
    ) -> Chapter:
        ch_id = f"ch_{uuid.uuid4().hex[:10]}"
        now = utc_now_iso()
        json_path = self.paths.chapter_json_path(notebook_id, ch_id)
        word_count = _count_words_from_html(html)

        with self.db.transaction() as conn:
            unique_title = self._unique_chapter_title(conn, notebook_id, title)
            row = conn.execute(
                "SELECT COALESCE(MAX(sort_order), -1) + 1 AS next_order FROM chapters WHERE notebook_id = ?",
                (notebook_id,),
            ).fetchone()
            next_order = int(row["next_order"]) if row else 0

            _atomic_write_json(
                json_path,
                {
                    "id": ch_id,
                    "notebook_id": notebook_id,
                    "title": unique_title,
                    "html": html,
                    "tiptap_json": None,
                    "direction": direction,
                    "source_pdf": source_pdf,
                    "source_pages": source_pages,
                    "updated_at": now,
                },
            )

            conn.execute(
                """
                INSERT INTO chapters (
                    id, notebook_id, title, sort_order, status, word_count,
                    file_path, has_unsaved_draft, source_pdf, source_pages, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, 0, ?, ?, ?, ?)
                """,
                (
                    ch_id,
                    notebook_id,
                    unique_title,
                    next_order,
                    status,
                    word_count,
                    str(json_path),
                    source_pdf,
                    source_pages,
                    now,
                    now,
                ),
            )
            conn.execute("UPDATE notebooks SET updated_at = ? WHERE id = ?", (now, notebook_id))

        return self.get_chapter(ch_id)  # type: ignore[return-value]

    def load_chapter_document(self, chapter_id: str) -> ChapterDocument | None:
        ch = self.get_chapter(chapter_id)
        if not ch:
            return None
        p = Path(ch.file_path)
        if not p.exists():
            return ChapterDocument(
                id=ch.id,
                notebook_id=ch.notebook_id,
                title=ch.title,
                html="<p></p>",
                tiptap_json=None,
                direction="auto",
                updated_at=ch.updated_at,
            )
        raw = json.loads(p.read_text(encoding="utf-8"))
        return ChapterDocument(
            id=ch.id,
            notebook_id=ch.notebook_id,
            title=raw.get("title", ch.title),
            html=raw.get("html", "<p></p>"),
            tiptap_json=raw.get("tiptap_json"),
            direction=raw.get("direction", "auto"),
            source_pdf=raw.get("source_pdf", ch.source_pdf),
            source_pages=raw.get("source_pages", ch.source_pages),
            updated_at=raw.get("updated_at", ch.updated_at),
        )

    def save_chapter_document(
        self,
        chapter_id: str,
        *,
        title: str | None = None,
        html: str | None = None,
        tiptap_json: dict[str, Any] | None = None,
        direction: str | None = None,
        status: str | None = None,
        source_pdf: str | None = None,
        source_pages: str | None = None,
        mastery_flags: str | None = None,
    ) -> Chapter | None:
        ch = self.get_chapter(chapter_id)
        if not ch:
            return None
        doc = self.load_chapter_document(chapter_id)
        assert doc is not None
        now = utc_now_iso()

        new_html = html if html is not None else doc.html
        new_json = tiptap_json if tiptap_json is not None else doc.tiptap_json
        new_dir = direction if direction is not None else doc.direction
        new_pdf = source_pdf if source_pdf is not None else ch.source_pdf
        new_pages = source_pages if source_pages is not None else ch.source_pages
        new_mastery = mastery_flags if mastery_flags is not None else ch.mastery_flags
        word_count = _count_words_from_html(new_html)

        with self.db.transaction() as conn:
            new_title = (
                self._unique_chapter_title(conn, ch.notebook_id, title, exclude_id=chapter_id)
                if title is not None
                else ch.title
            )
            new_status = status if status is not None else (
                "in_progress" if ch.status == "draft" and word_count > 0 else ch.status
            )
            _atomic_write_json(
                Path(ch.file_path),
                {
                    "id": ch.id,
                    "notebook_id": ch.notebook_id,
                    "title": new_title,
                    "html": new_html,
                    "tiptap_json": new_json,
                    "direction": new_dir,
                    "source_pdf": new_pdf,
                    "source_pages": new_pages,
                    "updated_at": now,
                },
            )
            conn.execute(
                """
                UPDATE chapters
                SET title = ?, status = ?, word_count = ?, has_unsaved_draft = 0,
                    source_pdf = ?, source_pages = ?, mastery_flags = ?, updated_at = ?
                WHERE id = ?
                """,
                (new_title, new_status, word_count, new_pdf, new_pages, new_mastery, now, chapter_id),
            )
            conn.execute("UPDATE notebooks SET updated_at = ? WHERE id = ?", (now, ch.notebook_id))

        draft_path = self.paths.chapter_draft_path(ch.notebook_id, ch.id)
        if draft_path.exists():
            draft_path.unlink(missing_ok=True)

        return self.get_chapter(chapter_id)

    def save_draft(self, chapter_id: str, title: str, html: str, direction: str = "auto") -> None:
        ch = self.get_chapter(chapter_id)
        if not ch:
            return
        draft_path = self.paths.chapter_draft_path(ch.notebook_id, ch.id)
        _atomic_write_json(
            draft_path,
            {
                "id": ch.id,
                "notebook_id": ch.notebook_id,
                "title": title,
                "html": html,
                "direction": direction,
                "updated_at": utc_now_iso(),
            },
        )
        with self.db.transaction() as conn:
            conn.execute("UPDATE chapters SET has_unsaved_draft = 1 WHERE id = ?", (chapter_id,))

    def load_draft(self, chapter_id: str) -> ChapterDocument | None:
        ch = self.get_chapter(chapter_id)
        if not ch:
            return None
        draft_path = self.paths.chapter_draft_path(ch.notebook_id, ch.id)
        if not draft_path.exists():
            return None
        raw = json.loads(draft_path.read_text(encoding="utf-8"))
        return ChapterDocument(
            id=ch.id,
            notebook_id=ch.notebook_id,
            title=raw.get("title", ch.title),
            html=raw.get("html", "<p></p>"),
            direction=raw.get("direction", "auto"),
            updated_at=raw.get("updated_at", ch.updated_at),
        )

    def clear_draft(self, chapter_id: str) -> None:
        ch = self.get_chapter(chapter_id)
        if not ch:
            return
        draft_path = self.paths.chapter_draft_path(ch.notebook_id, ch.id)
        draft_path.unlink(missing_ok=True)
        with self.db.transaction() as conn:
            conn.execute("UPDATE chapters SET has_unsaved_draft = 0 WHERE id = ?", (chapter_id,))

    def rename_chapter(self, chapter_id: str, new_title: str) -> Chapter | None:
        return self.save_chapter_document(chapter_id, title=new_title)

    def delete_chapter(self, chapter_id: str) -> bool:
        ch = self.get_chapter(chapter_id)
        if not ch:
            return False
        with self.db.transaction() as conn:
            cur = conn.execute("DELETE FROM chapters WHERE id = ?", (chapter_id,))
            deleted = cur.rowcount > 0
        if deleted:
            Path(ch.file_path).unlink(missing_ok=True)
            self.paths.chapter_draft_path(ch.notebook_id, ch.id).unlink(missing_ok=True)
        return deleted

    def reorder_chapters(self, notebook_id: str, ordered_chapter_ids: list[str]) -> None:
        now = utc_now_iso()
        with self.db.transaction() as conn:
            for idx, cid in enumerate(ordered_chapter_ids):
                conn.execute(
                    "UPDATE chapters SET sort_order = ?, updated_at = ? WHERE id = ? AND notebook_id = ?",
                    (idx, now, cid, notebook_id),
                )

    def duplicate_chapter(self, chapter_id: str) -> Chapter | None:
        doc = self.load_chapter_document(chapter_id)
        ch = self.get_chapter(chapter_id)
        if not doc or not ch:
            return None
        return self.create_chapter(
            notebook_id=ch.notebook_id,
            title=f"{ch.title} (Copy)",
            html=doc.html,
            direction=doc.direction,
            status="draft",
        )

    def move_chapter(self, chapter_id: str, target_notebook_id: str) -> Chapter | None:
        ch = self.get_chapter(chapter_id)
        doc = self.load_chapter_document(chapter_id)
        if not ch or not doc or ch.notebook_id == target_notebook_id:
            return ch

        # Copy referenced local images from source notebook to target notebook
        src_images_dir = self.paths.media_images_dir(ch.notebook_id)
        dst_images_dir = self.paths.media_images_dir(target_notebook_id)
        updated_html = doc.html
        if src_images_dir.exists():
            src_str = src_images_dir.as_posix()
            dst_str = dst_images_dir.as_posix()
            for img_file in src_images_dir.iterdir():
                if img_file.is_file() and img_file.name in updated_html:
                    shutil.copy2(img_file, dst_images_dir / img_file.name)
            updated_html = updated_html.replace(src_str, dst_str)

        new_ch = self.create_chapter(
            notebook_id=target_notebook_id,
            title=ch.title,
            html=updated_html,
            direction=doc.direction,
            status=ch.status,
        )
        self.delete_chapter(chapter_id)
        return new_ch

    # ------------------------------------------------------------------
    # Media Assets
    # ------------------------------------------------------------------

    def record_media_asset(self, asset: MediaAsset) -> MediaAsset:
        now = utc_now_iso()
        asset.created_at = asset.created_at or now
        asset.updated_at = now
        with self.db.transaction() as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO media_assets (
                    id, notebook_id, chapter_id, source_url, url_hash, file_hash,
                    local_path, mime_type, size_bytes, status, error_message,
                    created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    asset.id,
                    asset.notebook_id,
                    asset.chapter_id,
                    asset.source_url,
                    asset.url_hash,
                    asset.file_hash,
                    asset.local_path,
                    asset.mime_type,
                    asset.size_bytes,
                    asset.status,
                    asset.error_message,
                    asset.created_at,
                    asset.updated_at,
                ),
            )
        return asset

    def find_media_by_url_hash(self, notebook_id: str, url_hash: str) -> MediaAsset | None:
        with self.db.connect() as conn:
            row = conn.execute(
                "SELECT * FROM media_assets WHERE notebook_id = ? AND url_hash = ? AND status = 'ready' LIMIT 1",
                (notebook_id, url_hash),
            ).fetchone()
        return self._row_to_media(row) if row else None

    def find_media_by_file_hash(self, notebook_id: str, file_hash: str) -> MediaAsset | None:
        with self.db.connect() as conn:
            row = conn.execute(
                "SELECT * FROM media_assets WHERE notebook_id = ? AND file_hash = ? AND status = 'ready' LIMIT 1",
                (notebook_id, file_hash),
            ).fetchone()
        return self._row_to_media(row) if row else None

    def list_media_for_notebook(self, notebook_id: str) -> list[MediaAsset]:
        with self.db.connect() as conn:
            rows = conn.execute(
                "SELECT * FROM media_assets WHERE notebook_id = ? ORDER BY created_at DESC",
                (notebook_id,),
            ).fetchall()
        return [self._row_to_media(r) for r in rows]

    def delete_media_asset(self, media_id: str, delete_file: bool = True) -> bool:
        with self.db.connect() as conn:
            row = conn.execute("SELECT local_path FROM media_assets WHERE id = ?", (media_id,)).fetchone()
        if not row:
            return False
        local_path = row["local_path"]
        with self.db.transaction() as conn:
            conn.execute("DELETE FROM media_assets WHERE id = ?", (media_id,))
        if delete_file and local_path:
            Path(local_path).unlink(missing_ok=True)
        return True

    # ------------------------------------------------------------------
    # Row Mappers
    # ------------------------------------------------------------------

    @staticmethod
    def _row_to_notebook(row: sqlite3.Row) -> Notebook:
        try:
            settings = json.loads(row["settings_json"] or "{}")
        except Exception:
            settings = {}
        return Notebook(
            id=row["id"],
            title=row["title"],
            description=row["description"],
            subject=row["subject"],
            author=row["author"],
            default_direction=row["default_direction"],
            settings=settings,
            created_at=row["created_at"],
            updated_at=row["updated_at"],
        )

    @staticmethod
    def _row_to_chapter(row: sqlite3.Row) -> Chapter:
        keys = row.keys()
        return Chapter(
            id=row["id"],
            notebook_id=row["notebook_id"],
            title=row["title"],
            sort_order=int(row["sort_order"]),
            status=row["status"],
            word_count=int(row["word_count"]),
            file_path=row["file_path"],
            has_unsaved_draft=bool(row["has_unsaved_draft"]),
            source_pdf=row["source_pdf"] if "source_pdf" in keys else "",
            source_pages=row["source_pages"] if "source_pages" in keys else "",
            mastery_flags=row["mastery_flags"] if "mastery_flags" in keys else "",
            created_at=row["created_at"],
            updated_at=row["updated_at"],
        )

    @staticmethod
    def _row_to_media(row: sqlite3.Row) -> MediaAsset:
        return MediaAsset(
            id=row["id"],
            notebook_id=row["notebook_id"],
            chapter_id=row["chapter_id"],
            source_url=row["source_url"],
            url_hash=row["url_hash"],
            file_hash=row["file_hash"],
            local_path=row["local_path"],
            mime_type=row["mime_type"],
            size_bytes=int(row["size_bytes"]),
            status=row["status"],
            error_message=row["error_message"],
            created_at=row["created_at"],
            updated_at=row["updated_at"],
        )
