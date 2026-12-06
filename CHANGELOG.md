# Changelog

## v1.0.0-beta.1 (2026-12-06)

### Added
- **Three-Panel Windows Desktop App** (PySide6 + offline TipTap + KaTeX + highlight.js + Mermaid).
- **Smart Paste (`Ctrl+Shift+V`)**: ChatGPT HTML & Markdown normalization, editable LaTeX math (`$...$`, `$$...$$`, `\(...\)`, `\[...\]`, `\\(...\\)`), auto-split into chapters, XSS sanitization.
- **Async Media Manager**: Base64/clipboard image extraction, background HTTP/HTTPS image downloads with Pillow validation, SHA-256 deduplication, and retry placeholders.
- **Bilingual English & Persian (RTL/LTR)** UI and editor direction isolation.
- **Multi-Chapter Selection**: Batch move, delete, duplicate, status update, and drag-and-drop reordering.
- **Study & Exam Mode**: Callout blocks (Exam Tip, Definition, Example, Warning), auto-generated Flashcards & Quiz dialog, and per-chapter Mastery Checklist.
- **Split-View PDF Companion**: Side-by-side reference PDF reader with page jumping.
- **Productivity**: Global Search (`Ctrl+Shift+F`), Command Palette (`Ctrl+K`), Live Outline Sidebar, and file Drag & Drop.
- **Build Complete Notebook & Exporters**: A4 PDF, editable Word (`.docx` with native OMML equations), Interactive Single-File HTML, Markdown + Assets, and `.smartnote` ZIP archives with custom templates and Persian fonts.
- **Packaging**: PyInstaller `.spec`, Inno Setup `installer.iss`, and `pyproject.toml`.
