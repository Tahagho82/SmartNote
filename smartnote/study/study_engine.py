"""Automatic Flashcard & Quiz card extractor from chapter HTML."""

from __future__ import annotations

import html as html_lib
from dataclasses import dataclass

from bs4 import BeautifulSoup, Tag


@dataclass
class StudyCard:
    question_html: str
    answer_html: str
    category: str = "Concept"  # "Definition", "Exam Tip", "Equation", "Section", "Example"


class StudyEngine:
    """Extracts structured study flashcards and quiz items from a chapter's HTML."""

    @staticmethod
    def extract_cards(chapter_title: str, html_content: str) -> list[StudyCard]:
        if not html_content or not html_content.strip():
            return []
        soup = BeautifulSoup(html_content, "html.parser")
        cards: list[StudyCard] = []
        seen_q: set[str] = set()

        def _add(q_html: str, a_html: str, cat: str) -> None:
            q_key = BeautifulSoup(q_html, "html.parser").get_text(" ", strip=True)
            a_txt = BeautifulSoup(a_html, "html.parser").get_text(" ", strip=True)
            has_math = 'data-type="math-' in a_html
            if not q_key or (not a_txt and not has_math) or q_key in seen_q:
                return
            seen_q.add(q_key)
            cards.append(StudyCard(question_html=q_html, answer_html=a_html, category=cat))

        # 1. Callout blocks
        callout_labels = {
            "exam": ("Exam Tip", "نکته امتحانی"),
            "definition": ("Definition", "تعریف"),
            "example": ("Example", "مثال حل‌شده"),
            "warning": ("Warning", "هشدار / تذکر"),
        }
        for cdiv in soup.find_all("div", attrs={"data-type": "callout"}):
            ctype = cdiv.get("data-callout-type") or "exam"
            cat_en, cat_fa = callout_labels.get(ctype, ("Note", "نکته"))
            first_p = cdiv.find(["p", "strong"])
            hint = first_p.get_text(" ", strip=True)[:80] if first_p else chapter_title
            _add(
                f"<p><strong>{cat_fa} ({cat_en}):</strong> {html_lib.escape(hint)}...</p>",
                "".join(str(x) for x in cdiv.contents),
                cat_en,
            )

        # 2. Headings + following content
        for h in soup.find_all(["h1", "h2", "h3"]):
            q_txt = h.get_text(" ", strip=True)
            if not q_txt:
                continue
            ans_parts: list[str] = []
            sib = h.find_next_sibling()
            while sib is not None:
                if isinstance(sib, Tag) and sib.name in ("h1", "h2", "h3"):
                    break
                if isinstance(sib, Tag):
                    ans_parts.append(str(sib))
                if len(ans_parts) >= 3:
                    break
                sib = sib.find_next_sibling()
            if ans_parts:
                _add(f"<h3>{html_lib.escape(q_txt)}</h3>", "".join(ans_parts), "Section")

        # 3. Bold term definitions: <p><strong>Term</strong>: explanation</p>
        for p in soup.find_all("p"):
            strong = p.find("strong")
            if not strong:
                continue
            term = strong.get_text(" ", strip=True)
            full_txt = p.get_text(" ", strip=True)
            if term and len(term) < 70 and len(full_txt) > len(term) + 8:
                if full_txt.startswith(term) and (":" in full_txt[: len(term) + 3] or "：" in full_txt[: len(term) + 3]):
                    _add(f"<p><strong>{html_lib.escape(term)}</strong> چیست؟</p>", str(p), "Definition")

        # 4. Display Equations with preceding context
        for eq in soup.find_all("div", attrs={"data-type": "math-block"}):
            prev = eq.find_previous_sibling("p")
            if prev:
                prev_txt = prev.get_text(" ", strip=True)
                if prev_txt:
                    _add(f"<p>{html_lib.escape(prev_txt)}</p>", str(eq), "Equation")

        return cards
