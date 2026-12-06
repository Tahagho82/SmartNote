"""Tests for Smart Paste, ChatGPT HTML normalization, Markdown conversion, LaTeX, and XSS security."""

from __future__ import annotations

from PySide6.QtCore import QMimeData

from smartnote.clipboard import SmartPasteImporter, markdown_to_html, sanitize_and_normalize_html


def test_chatgpt_html_preserves_structure_and_katex_latex() -> None:
    chatgpt_html = """
    <div class="markdown prose">
      <h1>Quantum Mechanics</h1>
      <p>Here is the <strong>Schrödinger equation</strong> and an inline formula:
        <span class="katex"><span class="katex-mathml"><math><semantics><mrow><mi>E</mi></mrow>
          <annotation encoding="application/x-tex">E = mc^2</annotation>
        </semantics></math></span><span class="katex-html">E=mc2</span></span>.
      </p>
      <div class="katex-display"><span class="katex"><span class="katex-mathml"><math><semantics><mrow></mrow>
        <annotation encoding="application/x-tex">\\int_{0}^{\\infty} e^{-x^2} dx = \\frac{\\sqrt{\\pi}}{2}</annotation>
      </semantics></math></span></span></div>
      <ul><li>First item</li><li>Second item</li></ul>
      <pre><div><span>python</span><button>Copy code</button></div><code class="language-python">def f(x):
    return x ** 2</code></pre>
    </div>
    """
    mime = QMimeData()
    mime.setHtml(chatgpt_html)
    mime.setText("Quantum Mechanics")

    importer = SmartPasteImporter()
    res = importer.import_mime_data(mime)
    assert res.kind == "html"
    assert res.source_format == "html"
    assert "<h1>Quantum Mechanics</h1>" in res.html
    assert "<strong>Schrödinger equation</strong>" in res.html
    assert 'data-type="math-inline"' in res.html
    assert 'data-latex="E = mc^2"' in res.html
    assert 'data-type="math-block"' in res.html
    assert r"\frac{\sqrt{\pi}}{2}" in res.html
    assert "Copy code" not in res.html
    assert 'class="language-python"' in res.html


def test_markdown_fallback_with_tables_code_and_persian_math() -> None:
    md = """# مقدمه به جبر خطی

فرمول $A x = b$ در فضای برداری تعریف می‌شود.

\\[
M = \\begin{pmatrix} 1 & 2 \\\\ 3 & 4 \\end{pmatrix}
\\]

| Name | Value |
| :--- | :---: |
| Alpha | 0.5 |

```python
import numpy as np
print(np.eye(2))
```
"""
    mime = QMimeData()
    mime.setText(md)

    importer = SmartPasteImporter()
    res = importer.import_mime_data(mime)
    assert res.kind == "html"
    assert res.source_format == "markdown"
    assert "مقدمه به جبر خطی" in res.html
    assert 'data-type="math-inline"' in res.html
    assert 'data-latex="A x = b"' in res.html
    assert 'data-type="math-block"' in res.html
    assert "<table>" in res.html
    assert "Alpha" in res.html
    assert "import numpy as np" in res.html


def test_html_sanitizer_strips_xss_scripts_and_unsafe_links() -> None:
    unsafe = (
        '<p onclick="alert(1)">Hello</p>'
        '<script>evil()</script>'
        '<iframe src="https://evil.com"></iframe>'
        '<a href="javascript:alert(2)">Click</a>'
    )
    cleaned = sanitize_and_normalize_html(unsafe)
    assert "<script" not in cleaned
    assert "<iframe" not in cleaned
    assert "onclick" not in cleaned
    assert "javascript:" not in cleaned
    assert "Hello" in cleaned


def test_mermaid_block_normalization_and_chapter_splitting() -> None:
    md = """# Chapter One: Overview

Intro paragraph.

```mermaid
flowchart TD
    A[Input] --> B[Output]
```

# Chapter Two: Details

Second chapter text.
"""
    mime = QMimeData()
    mime.setText(md)

    importer = SmartPasteImporter()
    res = importer.import_mime_data(mime)
    assert res.kind == "html"
    assert 'data-type="mermaid-block"' in res.html
    assert "flowchart TD" in res.html

    sections = importer.split_html_into_chapters(res.html)
    assert len(sections) == 2
    assert sections[0][0] == "Chapter One: Overview"
    assert sections[1][0] == "Chapter Two: Details"
    assert "Second chapter text" in sections[1][1]


def test_persian_plain_text_sections_split_into_chapters() -> None:
    text = """آموزش فصل اول: Stable Matching
بخش اول: مسئله تطبیق پایدار چیست؟
توضیحات بخش اول.
بخش دوم: ورودی مسئله (Input)
توضیحات بخش دوم.
بخش سوم: آیا همیشه Stable Matching وجود دارد؟
توضیحات بخش سوم.
"""
    mime = QMimeData()
    mime.setText(text)
    importer = SmartPasteImporter()
    res = importer.import_mime_data(mime)
    sections = importer.split_html_into_chapters(res.html)
    assert len(sections) == 3
    assert sections[0][0].startswith("بخش اول:")
    assert sections[1][0].startswith("بخش دوم:")
    assert sections[2][0].startswith("بخش سوم:")


def test_double_backslashed_latex_in_html_and_markdown() -> None:
    raw_html = r"<p>Algorithm takes \\(n^2\\) steps:</p><p>\\[ |M|=|H|=|S|=n \\]</p>"
    cleaned = sanitize_and_normalize_html(raw_html)
    assert r'data-latex="n^2"' in cleaned
    assert r'data-latex="|M|=|H|=|S|=n"' in cleaned
    assert r"n^2\\" not in cleaned
