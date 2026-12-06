"""Data models for SmartNote."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class Notebook:
    id: str
    title: str
    description: str = ""
    subject: str = ""
    author: str = ""
    default_direction: str = "auto"  # "auto", "ltr", "rtl"
    settings: dict[str, Any] = field(default_factory=dict)
    created_at: str = ""
    updated_at: str = ""


@dataclass
class Chapter:
    id: str
    notebook_id: str
    title: str
    sort_order: int = 0
    status: str = "draft"  # "draft", "in_progress", "completed"
    word_count: int = 0
    file_path: str = ""
    has_unsaved_draft: bool = False
    source_pdf: str = ""
    source_pages: str = ""
    mastery_flags: str = ""  # comma-separated: review1,review2,mastered
    created_at: str = ""
    updated_at: str = ""


@dataclass
class ChapterDocument:
    id: str
    notebook_id: str
    title: str
    html: str = "<p></p>"
    tiptap_json: dict[str, Any] | None = None
    direction: str = "auto"
    source_pdf: str = ""
    source_pages: str = ""
    updated_at: str = ""


@dataclass
class MediaAsset:
    id: str
    notebook_id: str
    chapter_id: str | None = None
    source_url: str = ""
    url_hash: str = ""
    file_hash: str = ""
    local_path: str = ""
    mime_type: str = ""
    size_bytes: int = 0
    status: str = "ready"  # "pending", "downloading", "ready", "failed"
    error_message: str = ""
    created_at: str = ""
    updated_at: str = ""
