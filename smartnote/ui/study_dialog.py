"""Interactive Flashcards & Quiz Mode dialog with KaTeX math and Persian RTL support."""

from __future__ import annotations

import html as html_lib
from pathlib import Path

from PySide6.QtCore import QUrl
from PySide6.QtWebEngineWidgets import QWebEngineView
from PySide6.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from smartnote.config import get_resource_dir
from smartnote.i18n import Translator
from smartnote.study import StudyCard, StudyEngine


class StudyDialog(QDialog):
    """Interactive Flashcard & Self-Quiz study session for a chapter."""

    def __init__(
        self,
        chapter_title: str,
        chapter_html: str,
        tr: Translator,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.tr = tr
        self.chapter_title = chapter_title
        self.cards: list[StudyCard] = StudyEngine.extract_cards(chapter_title, chapter_html)
        self.index = 0
        self.answer_visible = False
        self.known_indices: set[int] = set()
        self.review_indices: set[int] = set()

        title_lbl = "حالت مطالعه و آزمون" if tr.is_rtl else "Study & Quiz Mode"
        self.setWindowTitle(f"{title_lbl} — {chapter_title}")
        self.resize(780, 560)

        layout = QVBoxLayout(self)

        top_row = QHBoxLayout()
        self.progress_label = QLabel()
        self.score_label = QLabel()
        top_row.addWidget(self.progress_label)
        top_row.addStretch()
        top_row.addWidget(self.score_label)
        layout.addLayout(top_row)

        self.card_view = QWebEngineView()
        layout.addWidget(self.card_view, 1)

        btn_row = QHBoxLayout()
        self.prev_btn = QPushButton("◀ قبلی" if tr.is_rtl else "◀ Previous")
        self.flip_btn = QPushButton("نمایش / مخفی پاسخ" if tr.is_rtl else "Show / Hide Answer")
        self.flip_btn.setObjectName("AccentButton")
        self.know_btn = QPushButton("بلدم ✓" if tr.is_rtl else "I Know It ✓")
        self.review_btn = QPushButton("نیاز به مرور ↻" if tr.is_rtl else "Needs Review ↻")
        self.next_btn = QPushButton("بعدی ▶" if tr.is_rtl else "Next ▶")

        self.prev_btn.clicked.connect(self._prev_card)
        self.flip_btn.clicked.connect(self._toggle_answer)
        self.know_btn.clicked.connect(self._mark_known)
        self.review_btn.clicked.connect(self._mark_review)
        self.next_btn.clicked.connect(self._next_card)

        btn_row.addWidget(self.prev_btn)
        btn_row.addWidget(self.flip_btn)
        btn_row.addWidget(self.know_btn)
        btn_row.addWidget(self.review_btn)
        btn_row.addWidget(self.next_btn)
        layout.addLayout(btn_row)

        self._render_card()

    def _prev_card(self) -> None:
        if not self.cards:
            return
        self.index = (self.index - 1) % len(self.cards)
        self.answer_visible = False
        self._render_card()

    def _next_card(self) -> None:
        if not self.cards:
            return
        self.index = (self.index + 1) % len(self.cards)
        self.answer_visible = False
        self._render_card()

    def _toggle_answer(self) -> None:
        self.answer_visible = not self.answer_visible
        self._render_card()

    def _mark_known(self) -> None:
        if not self.cards:
            return
        self.known_indices.add(self.index)
        self.review_indices.discard(self.index)
        self._next_card()

    def _mark_review(self) -> None:
        if not self.cards:
            return
        self.review_indices.add(self.index)
        self.known_indices.discard(self.index)
        self._next_card()

    def _render_card(self) -> None:
        if not self.cards:
            self.progress_label.setText("0 / 0")
            self.score_label.setText("")
            empty_msg = (
                "کارتی برای این فصل پیدا نشد. از تیترها، کادرهای نکته/تعریف یا فرمول‌ها استفاده کنید."
                if self.tr.is_rtl
                else "No study cards found in this chapter yet. Add headings, callouts, or definitions."
            )
            self.card_view.setHtml(f"<body style='font-family:Segoe UI,Vazirmatn;padding:40px;text-align:center;'><h3>{empty_msg}</h3></body>")
            for b in (self.prev_btn, self.flip_btn, self.know_btn, self.review_btn, self.next_btn):
                b.setEnabled(False)
            return

        card = self.cards[self.index]
        self.progress_label.setText(f"{self.index + 1} / {len(self.cards)}  [{card.category}]")
        self.score_label.setText(
            f"✓ {len(self.known_indices)}   |   ↻ {len(self.review_indices)}"
        )

        katex_dir = get_resource_dir() / "editor" / "katex"
        katex_css = (katex_dir / "katex.min.css").as_uri()
        katex_js = (katex_dir / "katex.min.js").as_uri()
        ans_block = (
            f'<div class="answer-box" dir="auto">{card.answer_html}</div>'
            if self.answer_visible
            else '<div class="hidden-box">Click "Show / Hide Answer" to reveal</div>'
        )

        html = f"""<!DOCTYPE html>
<html>
<head>
  <meta charset="UTF-8" />
  <link rel="stylesheet" href="{katex_css}" />
  <script src="{katex_js}"></script>
  <style>
    body {{ font-family: "Vazirmatn", "Segoe UI", Tahoma, sans-serif; padding: 24px; background: #f8fafc; color: #0f172a; line-height: 1.75; }}
    .card {{ background: #fff; border: 1px solid #e2e8f0; border-radius: 12px; padding: 24px; box-shadow: 0 2px 8px rgba(0,0,0,0.04); }}
    .badge {{ display: inline-block; background: #dbeafe; color: #1e40af; padding: 2px 10px; border-radius: 999px; font-size: 12px; font-weight: 600; margin-bottom: 12px; }}
    .question-box {{ font-size: 1.15em; margin-bottom: 18px; unicode-bidi: plaintext; }}
    .answer-box {{ border-top: 2px dashed #cbd5e1; padding-top: 16px; unicode-bidi: plaintext; }}
    .hidden-box {{ border-top: 2px dashed #e2e8f0; padding-top: 18px; color: #64748b; text-align: center; font-style: italic; }}
    [data-type="math-inline"], [data-type="math-block"] {{ direction: ltr !important; unicode-bidi: isolate !important; }}
    [data-type="math-block"] {{ text-align: center; margin: 12px 0; }}
  </style>
</head>
<body>
  <div class="card">
    <span class="badge">{html_lib.escape(card.category)}</span>
    <div class="question-box" dir="auto">{card.question_html}</div>
    {ans_block}
  </div>
  <script>
    if (typeof katex !== "undefined") {{
      document.querySelectorAll('[data-type="math-inline"]').forEach(function (el) {{
        katex.render(el.getAttribute("data-latex") || "", el, {{ displayMode: false, throwOnError: false }});
      }});
      document.querySelectorAll('[data-type="math-block"]').forEach(function (el) {{
        katex.render(el.getAttribute("data-latex") || "", el, {{ displayMode: true, throwOnError: false }});
      }});
    }}
  </script>
</body>
</html>"""
        base_url = QUrl.fromLocalFile(str(get_resource_dir() / "editor") + "/")
        self.card_view.setHtml(html, base_url)
