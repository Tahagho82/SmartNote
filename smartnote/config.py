"""Configuration and local data directory management for SmartNote."""

from __future__ import annotations

import json
import logging
import os
import sys
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any


def get_resource_dir() -> Path:
    """Return the base directory for bundled assets (works in dev and PyInstaller)."""
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        return Path(sys._MEIPASS) / "smartnote" / "assets"
    return Path(__file__).resolve().parent / "assets"


def get_default_data_dir() -> Path:
    """Return the default local data directory for SmartNote."""
    env_dir = os.environ.get("SMARTNOTE_DATA_DIR")
    if env_dir:
        return Path(env_dir)
    if getattr(sys, "frozen", False):
        if sys.platform == "darwin":
            return Path.home() / "Library" / "Application Support" / "SmartNote"
        return Path(sys.executable).resolve().parent / "SmartNoteData"
    return Path.cwd() / "SmartNoteData"


@dataclass
class AppSettings:
    """Persistent user settings stored in settings/config.json."""

    language: str = "en"  # "en" or "fa"
    theme: str = "light"  # "light" or "dark"
    default_direction: str = "auto"  # "auto", "ltr", "rtl"
    autosave_interval_ms: int = 2500
    max_image_size_mb: int = 15
    download_timeout_sec: int = 20
    pdf_margin_mm: int = 18
    last_notebook_id: str | None = None
    last_chapter_id: str | None = None
    window_geometry: list[int] = field(default_factory=lambda: [120, 80, 1440, 900])


class DataPaths:
    """Manages the local SmartNote directory architecture."""

    def __init__(self, root: Path | None = None) -> None:
        self.root = Path(root) if root else get_default_data_dir()
        self.database_dir = self.root / "database"
        self.db_path = self.database_dir / "smartnote.db"
        self.notebooks_dir = self.root / "notebooks"
        self.exports_dir = self.root / "exports"
        self.exports_pdf_dir = self.exports_dir / "pdf"
        self.exports_docx_dir = self.exports_dir / "docx"
        self.cache_dir = self.root / "cache"
        self.logs_dir = self.root / "logs"
        self.settings_dir = self.root / "settings"
        self.backups_dir = self.root / "backups"
        self.settings_file = self.settings_dir / "config.json"

    def ensure_dirs(self) -> None:
        for d in (
            self.root,
            self.database_dir,
            self.notebooks_dir,
            self.exports_dir,
            self.exports_pdf_dir,
            self.exports_docx_dir,
            self.cache_dir,
            self.logs_dir,
            self.settings_dir,
            self.backups_dir,
        ):
            d.mkdir(parents=True, exist_ok=True)

    def notebook_dir(self, notebook_id: str) -> Path:
        safe_id = self._safe_segment(notebook_id)
        d = self.notebooks_dir / safe_id
        (d / "chapters").mkdir(parents=True, exist_ok=True)
        (d / "media" / "images").mkdir(parents=True, exist_ok=True)
        (d / "media" / "attachments").mkdir(parents=True, exist_ok=True)
        return d

    def chapter_json_path(self, notebook_id: str, chapter_id: str) -> Path:
        nb_dir = self.notebook_dir(notebook_id)
        safe_cid = self._safe_segment(chapter_id)
        return nb_dir / "chapters" / f"{safe_cid}.json"

    def chapter_draft_path(self, notebook_id: str, chapter_id: str) -> Path:
        nb_dir = self.notebook_dir(notebook_id)
        safe_cid = self._safe_segment(chapter_id)
        return nb_dir / "chapters" / f"{safe_cid}.draft.json"

    def media_images_dir(self, notebook_id: str) -> Path:
        return self.notebook_dir(notebook_id) / "media" / "images"

    def media_attachments_dir(self, notebook_id: str) -> Path:
        return self.notebook_dir(notebook_id) / "media" / "attachments"

    @staticmethod
    def _safe_segment(value: str) -> str:
        cleaned = "".join(ch for ch in value if ch.isalnum() or ch in ("-", "_"))
        if not cleaned:
            raise ValueError(f"Invalid path segment: {value!r}")
        return cleaned

    def load_settings(self) -> AppSettings:
        self.ensure_dirs()
        if not self.settings_file.exists():
            settings = AppSettings()
            self.save_settings(settings)
            return settings
        try:
            raw: dict[str, Any] = json.loads(self.settings_file.read_text(encoding="utf-8"))
            valid_keys = {f.name for f in AppSettings.__dataclass_fields__.values()}
            filtered = {k: v for k, v in raw.items() if k in valid_keys}
            return AppSettings(**filtered)
        except Exception:
            logging.getLogger("smartnote").warning("Failed to load settings, using defaults.", exc_info=True)
            return AppSettings()

    def save_settings(self, settings: AppSettings) -> None:
        self.ensure_dirs()
        tmp = self.settings_file.with_suffix(".tmp")
        tmp.write_text(json.dumps(asdict(settings), indent=2, ensure_ascii=False), encoding="utf-8")
        os.replace(tmp, self.settings_file)


def setup_logging(logs_dir: Path) -> logging.Logger:
    logs_dir.mkdir(parents=True, exist_ok=True)
    log_file = logs_dir / "smartnote.log"
    logger = logging.getLogger("smartnote")
    if logger.handlers:
        return logger
    logger.setLevel(logging.INFO)
    fmt = logging.Formatter("%(asctime)s [%(levelname)s] %(name)s: %(message)s")
    fh = logging.FileHandler(log_file, encoding="utf-8")
    fh.setFormatter(fmt)
    sh = logging.StreamHandler(sys.stdout)
    sh.setFormatter(fmt)
    logger.addHandler(fh)
    logger.addHandler(sh)
    return logger
