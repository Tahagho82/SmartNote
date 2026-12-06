"""Database and persistence layer for SmartNote."""

from .db import DatabaseManager
from .models import Chapter, ChapterDocument, MediaAsset, Notebook
from .repository import SmartNoteRepository

__all__ = [
    "DatabaseManager",
    "Notebook",
    "Chapter",
    "ChapterDocument",
    "MediaAsset",
    "SmartNoteRepository",
]
