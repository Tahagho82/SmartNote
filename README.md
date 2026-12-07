# SmartNote — AI-Powered Study Notebook for Windows & macOS

![Version](https://img.shields.io/badge/version-1.0.0--beta.1-blue)
![Platform](https://img.shields.io/badge/platform-Windows%20%7C%20macOS-0078D6)
![Python](https://img.shields.io/badge/python-3.12%2B-3776AB)
![GUI](https://img.shields.io/badge/GUI-PySide6%20%2B%20TipTap%20%2B%20KaTeX-41CD52)
![License](https://img.shields.io/badge/license-MIT-green)

**SmartNote** is a free, offline-first **Windows & macOS desktop study notebook** built for students, researchers, and engineers who study textbooks with **ChatGPT / AI assistants**.

Copy any explanation from ChatGPT—complete with **LaTeX equations, Mermaid diagrams, tables, syntax-highlighted code blocks, images, and Persian/English mixed text**—and paste it directly into SmartNote without losing structure. Organize your notes into chapters, review with built-in flashcards, read your reference PDF side-by-side, and export everything into a publication-ready **PDF**, editable **Microsoft Word (`.docx`)**, **Interactive HTML**, or **Markdown**.

---

## نصب سریع برای کاربران عادی (بدون نیاز به پایتون)

### ویندوز (Windows 10 / 11)
1. از بخش **[Releases](../../releases)** فایل `SmartNote-v1.0.0-beta.1-win64.zip` را دانلود کنید.
2. فایل ZIP را Extract کنید.
3. روی **`SmartNote.exe`** دوبار کلیک کنید.

### مک (macOS)
1. از بخش **[Releases](../../releases)** فایل `SmartNote-v1.0.0-beta.1-macos.dmg` (یا `.zip`) را دانلود کنید.
2. فایل `SmartNote.app` را داخل پوشه **Applications** بکشید.
3. برای اولین اجرا در نسخه بتا (اگر macOS پیام امنیتی داد)، در Terminal دستور زیر را بزنید یا با راست‌کلیک روی برنامه **Open** را انتخاب کنید:
   ```bash
   xattr -cr /Applications/SmartNote.app
   ```

(تمام کتابخانه‌ها، ویرایشگر، فونت‌های ریاضی KaTeX و نمودارهای Mermaid به‌صورت کاملاً آفلاین داخل برنامه قرار دارند.)

---

## Key Features

### Smart Paste (`Ctrl+Shift+V`)
- **Preserves ChatGPT Structure**: Automatically converts ChatGPT HTML & Markdown into structured headings (`H1`–`H3`), bold/italic text, nested lists, blockquotes, tables, and syntax-highlighted code blocks.
- **Editable LaTeX Equations (KaTeX)**: Extracts original LaTeX sources (`$...$`, `$$...$$`, `\(...\)`, `\[...\]`, and `\\(...\\)`) into interactive, click-to-edit KaTeX equations.
- **Auto-Split Long Conversations**: Detects multiple major headings (`H1`/`H2` or Persian/English section headers like `بخش اول: ...` / `Chapter 1: ...`) and offers to split them into separate chapters automatically.
- **Mermaid Diagrams**: Renders ```` ```mermaid ```` flowcharts, sequence diagrams, and state diagrams offline inside the editor, preview, and PDF export.
- **XSS-Safe HTML Sanitization**: Strips unsafe scripts, event handlers, and `javascript:` links before insertion.

### Academic Organization & Media
- **Three-Panel Workspace**: Notebooks sidebar, drag-and-drop reorderable Chapters sidebar (with **multi-chapter selection** for batch move/delete/duplicate/status), and Rich-Text Workspace with **Live Chapter Outline**.
- **Async Image Manager**: Extracts clipboard/Base64 images locally and downloads external image URLs asynchronously with SHA-256 deduplication, content-type validation, size limits, and retry placeholders.
- **Bilingual English & Persian (RTL/LTR)**: Full English and Persian UI with proper RTL layout while keeping English terms, code blocks, and math formulas isolated in LTR.

### Study & Exam Mode
- **Callout Blocks**: Insert color-coded **Exam Tip**, **Definition**, **Worked Example**, and **Warning** boxes that export cleanly to PDF and Word.
- **Auto Flashcards & Quiz Mode**: Automatically generates study flashcards from chapter callouts, headings, bold definitions, and equations with KaTeX rendering and self-grading.
- **Chapter Mastery Checklist**: Track `Review 1`, `Review 2`, and `Mastered` progress per chapter.
- **Split-View PDF Companion**: Attach a reference textbook PDF + page range to each chapter and view it side-by-side inside SmartNote.

### Productivity & Navigation
- **Global Search (`Ctrl+Shift+F`)**: Search across all notebooks, chapter titles, text, and LaTeX formulas.
- **Command Palette (`Ctrl+K`)**: Jump to any chapter or run any command without touching the mouse.
- **Drag & Drop Files**: Drop `.png`, `.jpg`, `.webp`, `.md`, or `.txt` files straight into the editor.

### Build Complete Notebook & Export
- **Combine Chapters**: Select and reorder chapters non-destructively with automatic Table of Contents, cover page, numbered figures/tables/equations, and page breaks.
- **Customizable PDF & Word (`.docx`)**: Choose Persian/English fonts (`Vazirmatn`, `IRANSans`, `B Nazanin`, `Tahoma`, `Segoe UI`), font size, templates (`Academic`, `Book`, `Summary`), custom headers/footers, and page numbers. Word export converts LaTeX to native editable **OMML equations**.
- **Portable Exports**: Export as **Interactive Single-File HTML**, **Markdown + Assets**, or a compressed **`.smartnote` archive** to share notebooks with classmates.

---

## Keyboard Shortcuts

| Shortcut | Action |
| :--- | :--- |
| `Ctrl+Shift+V` | Smart Paste (HTML / Markdown / LaTeX / Image) |
| `Ctrl+S` | Save Chapter |
| `Ctrl+K` | Open Command Palette |
| `Ctrl+Shift+F` | Global Search across all notebooks |

---

## Installation for Developers (Python 3.12+)

```powershell
git clone https://github.com/Tahagho82/SmartNote.git
cd SmartNote
python -m pip install -e .
```

Run SmartNote:
```powershell
smartnote
# or
python main.py
```

Run automated tests:
```powershell
python -m pip install -e ".[dev]"
python -m pytest -v
```

Build standalone Windows executable (`dist\SmartNote\SmartNote.exe`):
```powershell
pyinstaller --noconfirm SmartNote.spec
```

---

## Local Data & Reliability

All data is stored locally in `SmartNoteData/` (SQLite WAL database with automatic migrations, atomic JSON chapter writes, crash draft recovery, backups, and integrity checks). Core editing, math rendering, and exporting work **100% offline**.

## License

MIT License — see [LICENSE](LICENSE).
