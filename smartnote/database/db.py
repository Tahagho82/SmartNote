"""SQLite database manager with migrations, backups, and integrity checks."""

from __future__ import annotations

import logging
import shutil
import sqlite3
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterator

from smartnote.config import DataPaths

logger = logging.getLogger("smartnote.db")

MIGRATIONS: list[tuple[int, str]] = [
    (
        1,
        """
        CREATE TABLE IF NOT EXISTS notebooks (
            id TEXT PRIMARY KEY,
            title TEXT NOT NULL,
            description TEXT NOT NULL DEFAULT '',
            subject TEXT NOT NULL DEFAULT '',
            author TEXT NOT NULL DEFAULT '',
            default_direction TEXT NOT NULL DEFAULT 'auto',
            settings_json TEXT NOT NULL DEFAULT '{}',
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS chapters (
            id TEXT PRIMARY KEY,
            notebook_id TEXT NOT NULL REFERENCES notebooks(id) ON DELETE CASCADE,
            title TEXT NOT NULL,
            sort_order INTEGER NOT NULL DEFAULT 0,
            status TEXT NOT NULL DEFAULT 'draft',
            word_count INTEGER NOT NULL DEFAULT 0,
            file_path TEXT NOT NULL,
            has_unsaved_draft INTEGER NOT NULL DEFAULT 0,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            UNIQUE(notebook_id, title)
        );

        CREATE INDEX IF NOT EXISTS idx_chapters_notebook_order
            ON chapters(notebook_id, sort_order);

        CREATE TABLE IF NOT EXISTS media_assets (
            id TEXT PRIMARY KEY,
            notebook_id TEXT NOT NULL REFERENCES notebooks(id) ON DELETE CASCADE,
            chapter_id TEXT REFERENCES chapters(id) ON DELETE SET NULL,
            source_url TEXT NOT NULL DEFAULT '',
            url_hash TEXT NOT NULL DEFAULT '',
            file_hash TEXT NOT NULL DEFAULT '',
            local_path TEXT NOT NULL DEFAULT '',
            mime_type TEXT NOT NULL DEFAULT '',
            size_bytes INTEGER NOT NULL DEFAULT 0,
            status TEXT NOT NULL DEFAULT 'ready',
            error_message TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );

        CREATE INDEX IF NOT EXISTS idx_media_notebook
            ON media_assets(notebook_id);
        CREATE INDEX IF NOT EXISTS idx_media_url_hash
            ON media_assets(notebook_id, url_hash);
        CREATE INDEX IF NOT EXISTS idx_media_file_hash
            ON media_assets(notebook_id, file_hash);

        CREATE TABLE IF NOT EXISTS backups (
            id TEXT PRIMARY KEY,
            backup_path TEXT NOT NULL,
            created_at TEXT NOT NULL,
            note TEXT NOT NULL DEFAULT ''
        );
        """,
    ),
    (
        2,
        """
        ALTER TABLE chapters ADD COLUMN source_pdf TEXT NOT NULL DEFAULT '';
        ALTER TABLE chapters ADD COLUMN source_pages TEXT NOT NULL DEFAULT '';
        """,
    ),
    (
        3,
        """
        ALTER TABLE chapters ADD COLUMN mastery_flags TEXT NOT NULL DEFAULT '';
        """,
    ),
]


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class DatabaseManager:
    """Manages SQLite connections, schema migrations, backups, and integrity."""

    def __init__(self, paths: DataPaths) -> None:
        self.paths = paths
        self.paths.ensure_dirs()
        self.initialize()

    def connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.paths.db_path), timeout=15.0)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON;")
        conn.execute("PRAGMA journal_mode = WAL;")
        conn.execute("PRAGMA synchronous = NORMAL;")
        return conn

    @contextmanager
    def transaction(self) -> Iterator[sqlite3.Connection]:
        conn = self.connect()
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def initialize(self) -> None:
        with self.transaction() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS schema_migrations (
                    version INTEGER PRIMARY KEY,
                    applied_at TEXT NOT NULL
                );
                """
            )
            applied = {
                row["version"]
                for row in conn.execute("SELECT version FROM schema_migrations").fetchall()
            }
            for version, sql in MIGRATIONS:
                if version not in applied:
                    logger.info("Applying database migration v%d", version)
                    conn.executescript(sql)
                    conn.execute(
                        "INSERT INTO schema_migrations (version, applied_at) VALUES (?, ?)",
                        (version, utc_now_iso()),
                    )

    def create_backup(self, note: str = "manual", max_keep: int = 15) -> Path:
        """Create an atomic SQLite backup + copy of chapter JSONs."""
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        backup_dir = self.paths.backups_dir / f"backup_{stamp}_{uuid.uuid4().hex[:6]}"
        backup_dir.mkdir(parents=True, exist_ok=True)
        db_backup_path = backup_dir / "smartnote.db"

        src = self.connect()
        dst = sqlite3.connect(str(db_backup_path))
        try:
            src.backup(dst)
        finally:
            dst.close()
            src.close()

        if self.paths.notebooks_dir.exists():
            shutil.copytree(
                self.paths.notebooks_dir,
                backup_dir / "notebooks",
                dirs_exist_ok=True,
            )

        with self.transaction() as conn:
            conn.execute(
                "INSERT INTO backups (id, backup_path, created_at, note) VALUES (?, ?, ?, ?)",
                (uuid.uuid4().hex, str(backup_dir), utc_now_iso(), note),
            )

        self._prune_old_backups(max_keep=max_keep)
        logger.info("Backup created at %s", backup_dir)
        return backup_dir

    def _prune_old_backups(self, max_keep: int) -> None:
        if not self.paths.backups_dir.exists():
            return
        dirs = sorted(
            [p for p in self.paths.backups_dir.iterdir() if p.is_dir() and p.name.startswith("backup_")],
            key=lambda p: p.stat().st_mtime,
            reverse=True,
        )
        for old in dirs[max_keep:]:
            shutil.rmtree(old, ignore_errors=True)

    def check_integrity(self) -> dict[str, object]:
        """Run SQLite PRAGMA integrity_check and verify chapter/media files."""
        issues: list[str] = []
        with self.connect() as conn:
            row = conn.execute("PRAGMA integrity_check;").fetchone()
            sqlite_ok = row is not None and row[0] == "ok"
            if not sqlite_ok:
                issues.append(f"SQLite integrity check failed: {row[0] if row else 'unknown'}")

            chapters = conn.execute("SELECT id, notebook_id, title, file_path FROM chapters").fetchall()
            for ch in chapters:
                p = Path(ch["file_path"])
                if not p.exists():
                    issues.append(f"Missing chapter file for '{ch['title']}': {p}")

            media_rows = conn.execute(
                "SELECT id, local_path, status FROM media_assets WHERE status = 'ready'"
            ).fetchall()
            for m in media_rows:
                if m["local_path"] and not Path(m["local_path"]).exists():
                    issues.append(f"Missing local media file ({m['id']}): {m['local_path']}")

        return {
            "ok": len(issues) == 0,
            "sqlite_ok": sqlite_ok,
            "issues": issues,
        }
