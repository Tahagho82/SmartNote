"""Smart Paste clipboard inspector for HTML, Markdown, and Images."""

from __future__ import annotations

import re
from dataclasses import dataclass

from bs4 import BeautifulSoup
from PySide6.QtCore import QMimeData
from PySide6.QtGui import QImage

from .html_sanitizer import sanitize_and_normalize_html
from .markdown_parser import markdown_to_html

_RICH_HTML_TAGS = {
    "h1", "h2", "h3", "h4", "h5", "h6",
    "ul", "ol", "li", "table", "thead", "tbody", "tr", "th", "td",
    "pre", "code", "blockquote", "strong", "b", "em", "i", "a", "img",
    "math",
}


@dataclass
class ClipboardImportResult:
    kind: str  # "html", "image", "empty"
    html: str = ""
    image: QImage | None = None
    source_format: str = ""  # "html", "markdown", "plain", "image"


class SmartPasteImporter:
    """Inspects QMimeData and converts clipboard content to sanitized TipTap HTML or QImage."""

    @staticmethod
    def has_rich_html_structure(raw_html: str) -> bool:
        if not raw_html or not raw_html.strip():
            return False
        soup = BeautifulSoup(raw_html, "html.parser")
        if soup.find(class_="katex") or soup.find(class_="katex-display"):
            return True
        for tag_name in _RICH_HTML_TAGS:
            if soup.find(tag_name) is not None:
                return True
        # Multiple paragraphs
        if len(soup.find_all("p")) > 1:
            return True
        return False

    @staticmethod
    def looks_like_markdown(text: str) -> bool:
        if not text:
            return False
        patterns = [
            r"^#{1,6}\s+",
            r"```",
            r"^\s*[-*+]\s+",
            r"^\s*\d+\.\s+",
            r"^\s*>\s+",
            r"\|.+\|\s*\n\s*\|[-:\s|]+\|",
            r"\$\$[\s\S]+?\$\$",
            r"\\\[[\s\S]+?\\\]",
            r"\\\(.+?\\\)",
            r"\*\*[^*]+\*\*",
            r"!\[.*?\]\(.*?\)",
            r"\[.*?\]\(https?://.*?\)",
        ]
        for pat in patterns:
            if re.search(pat, text, re.MULTILINE):
                return True
        return False

    def import_mime_data(self, mime: QMimeData | None) -> ClipboardImportResult:
        if mime is None:
            return ClipboardImportResult(kind="empty")

        raw_html = mime.html() if mime.hasHtml() else ""
        plain_text = mime.text() if mime.hasText() else ""

        # 1. Pure image on clipboard (e.g. screenshot or copied image)
        if mime.hasImage() and not raw_html.strip() and not plain_text.strip():
            img = mime.imageData()
            if isinstance(img, QImage) and not img.isNull():
                return ClipboardImportResult(kind="image", image=img, source_format="image")

        # 2. If HTML has genuine rich formatting (and plain text isn't raw Markdown copied inside a <pre>)
        if raw_html.strip() and self.has_rich_html_structure(raw_html):
            soup = BeautifulSoup(raw_html, "html.parser")
            # Sometimes editors copy Markdown inside a single <pre> or <span>
            text_only = soup.get_text()
            is_single_pre = (
                len(soup.find_all(["h1", "h2", "h3", "table", "ul", "ol", "blockquote", "strong", "em", "img"])) == 0
                and self.looks_like_markdown(text_only)
            )
            if not is_single_pre:
                cleaned = sanitize_and_normalize_html(raw_html)
                return ClipboardImportResult(kind="html", html=cleaned, source_format="html")

        # 3. Fallback to Markdown / Plain text
        if plain_text.strip():
            if self.looks_like_markdown(plain_text):
                converted = markdown_to_html(plain_text)
                cleaned = sanitize_and_normalize_html(converted)
                return ClipboardImportResult(kind="html", html=cleaned, source_format="markdown")
            # Plain paragraphs
            converted = markdown_to_html(plain_text)
            cleaned = sanitize_and_normalize_html(converted)
            return ClipboardImportResult(kind="html", html=cleaned, source_format="plain")

        # 4. Fallback image if both html and text were empty/whitespace
        if mime.hasImage():
            img = mime.imageData()
            if isinstance(img, QImage) and not img.isNull():
                return ClipboardImportResult(kind="image", image=img, source_format="image")

        return ClipboardImportResult(kind="empty")

    @staticmethod
    def split_html_into_chapters(html: str) -> list[tuple[str, str]]:
        """
        Split HTML into [(chapter_title, section_html), ...] when 2+ major headings
        (h1/h2/h3) or explicit Persian/English section headers (e.g. 'بخش اول:', 'Chapter 1:')
        are detected. Returns [] otherwise.
        """
        if not html or not html.strip():
            return []
        soup = BeautifulSoup(html, "html.parser")
        # Unwrap generic wrapper divs (like <div class="markdown prose">) so headings are top-level
        for div in list(soup.find_all("div")):
            if not div.get("data-type"):
                div.unwrap()

        split_tag = ""
        for candidate in ("h1", "h2", "h3"):
            if len(soup.find_all(candidate)) >= 2:
                split_tag = candidate
                break

        section_line_re = re.compile(
            r"^(?:"
            r"(?:بخش|فصل|قسمت)\s+(?:اول|دوم|سوم|چهارم|پنجم|ششم|هفتم|هشتم|نهم|دهم|یازدهم|دوازدهم|سیزدهم|چهاردهم|پانزدهم|شانزدهم|هفدهم|هجدهم|نوزدهم|بیستم|\d+|[۰-۹]+)"
            r"|(?:Chapter|Section|Part|Module|Unit)\s+(?:\d+|[IVX]+)"
            r")\s*[:：\-–]",
            re.IGNORECASE,
        )

        def _is_split_node(node) -> str | None:
            name = getattr(node, "name", None)
            if not name:
                return None
            if split_tag:
                if name == split_tag:
                    return node.get_text(" ", strip=True) or "Untitled Section"
                return None
            if name in ("p", "div", "h1", "h2", "h3", "h4"):
                txt = node.get_text(" ", strip=True)
                if len(txt) <= 120 and section_line_re.match(txt):
                    return txt
            return None

        sections: list[tuple[str, str]] = []
        current_title: str | None = None
        current_parts: list[str] = []
        preamble_parts: list[str] = []

        for child in list(soup.children):
            matched_title = _is_split_node(child)
            if matched_title is not None:
                if current_title is not None:
                    body = "".join(current_parts).strip() or "<p></p>"
                    sections.append((current_title, body))
                current_title = matched_title
                current_parts = []
                if preamble_parts and not sections:
                    current_parts.extend(preamble_parts)
                    preamble_parts.clear()
            else:
                part_str = str(child)
                if not part_str.strip():
                    continue
                if current_title is None:
                    preamble_parts.append(part_str)
                else:
                    current_parts.append(part_str)

        if current_title is not None:
            body = "".join(current_parts).strip() or "<p></p>"
            sections.append((current_title, body))

        return sections if len(sections) >= 2 else []
