"""Combines multiple chapters into a single numbered academic document with TOC."""

from __future__ import annotations

import html as html_lib
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from bs4 import BeautifulSoup

from smartnote.config import get_resource_dir
from smartnote.database.models import Chapter, ChapterDocument, Notebook


@dataclass
class TocEntry:
    level: int
    label: str
    anchor_id: str


@dataclass
class CompiledChapter:
    chapter_number: int
    chapter_id: str
    title: str
    anchor_id: str
    html: str
    direction: str
    source_pdf: str = ""
    source_pages: str = ""


@dataclass
class ExportStyleOptions:
    """Advanced formatting, font, template, and header/footer options."""

    template: str = "academic"  # "academic" (جزوه دانشگاهی), "book" (کتاب), "summary" (خلاصه‌درس)
    font_family: str = "Vazirmatn"
    font_size_pt: float = 11.5
    header_text: str = ""
    footer_text: str = ""
    include_page_numbers: bool = True
    instructor_name: str = ""


@dataclass
class CompiledNotebook:
    notebook_id: str
    title: str
    subject: str
    author: str
    direction: str
    chapters: list[CompiledChapter] = field(default_factory=list)
    toc_entries: list[TocEntry] = field(default_factory=list)
    figure_count: int = 0
    table_count: int = 0
    equation_count: int = 0
    full_html: str = ""
    style_options: ExportStyleOptions = field(default_factory=ExportStyleOptions)


class NotebookCompiler:
    """Compiles selected chapters in a user-chosen order without mutating originals."""

    def compile(
        self,
        notebook: Notebook,
        chapter_pairs: list[tuple[Chapter, ChapterDocument]],
        *,
        include_cover: bool = True,
        include_toc: bool = True,
        page_breaks: bool = True,
        margin_mm: int = 18,
        style_options: ExportStyleOptions | None = None,
    ) -> CompiledNotebook:
        opts = style_options or ExportStyleOptions()
        compiled_chapters: list[CompiledChapter] = []
        toc_entries: list[TocEntry] = []
        total_figures = 0
        total_tables = 0
        total_equations = 0

        for ch_idx, (ch, doc) in enumerate(chapter_pairs, start=1):
            anchor = f"chapter-{ch_idx}"
            toc_entries.append(TocEntry(level=1, label=f"{ch_idx}. {ch.title}", anchor_id=anchor))

            soup = BeautifulSoup(doc.html or "<p></p>", "html.parser")

            # Number subheadings for TOC
            sub_idx = 0
            for h in soup.find_all(["h1", "h2", "h3"]):
                sub_idx += 1
                h_anchor = f"{anchor}-sec-{sub_idx}"
                h["id"] = h_anchor
                level = 2 if h.name == "h1" else 3
                text = h.get_text(strip=True)
                if text:
                    toc_entries.append(TocEntry(level=level, label=text, anchor_id=h_anchor))

            # Number figures
            fig_num = 0
            for img in soup.find_all("img"):
                fig_num += 1
                total_figures += 1
                cap_text = (img.get("data-caption") or img.get("alt") or "").strip()
                figure_tag = soup.new_tag("figure", attrs={"class": "compiled-figure"})
                img_clone = BeautifulSoup(str(img), "html.parser").find("img")
                if img_clone:
                    figure_tag.append(img_clone)
                figcaption = soup.new_tag("figcaption")
                figcaption.string = (
                    f"Figure {ch_idx}.{fig_num}: {cap_text}"
                    if cap_text
                    else f"Figure {ch_idx}.{fig_num}"
                )
                figure_tag.append(figcaption)
                img.replace_with(figure_tag)

            # Number tables
            tbl_num = 0
            for tbl in soup.find_all("table"):
                tbl_num += 1
                total_tables += 1
                cap = soup.new_tag("div", attrs={"class": "table-caption"})
                cap.string = f"Table {ch_idx}.{tbl_num}"
                tbl.insert_before(cap)

            # Number display equations
            eq_num = 0
            for eq in soup.find_all("div", attrs={"data-type": "math-block"}):
                eq_num += 1
                total_equations += 1
                wrapper = soup.new_tag("div", attrs={"class": "equation-row", "dir": "ltr"})
                eq_clone = BeautifulSoup(str(eq), "html.parser").find("div")
                num_span = soup.new_tag("span", attrs={"class": "equation-number"})
                num_span.string = f"({ch_idx}.{eq_num})"
                if eq_clone:
                    wrapper.append(eq_clone)
                wrapper.append(num_span)
                eq.replace_with(wrapper)

            compiled_chapters.append(
                CompiledChapter(
                    chapter_number=ch_idx,
                    chapter_id=ch.id,
                    title=ch.title,
                    anchor_id=anchor,
                    html=str(soup),
                    direction=doc.direction or notebook.default_direction or "auto",
                    source_pdf=doc.source_pdf or ch.source_pdf,
                    source_pages=doc.source_pages or ch.source_pages,
                )
            )

        full_html = self._render_full_html(
            notebook=notebook,
            chapters=compiled_chapters,
            toc_entries=toc_entries,
            include_cover=include_cover,
            include_toc=include_toc,
            page_breaks=page_breaks,
            margin_mm=margin_mm,
            style_options=opts,
        )

        return CompiledNotebook(
            notebook_id=notebook.id,
            title=notebook.title,
            subject=notebook.subject,
            author=notebook.author,
            direction=notebook.default_direction or "auto",
            chapters=compiled_chapters,
            toc_entries=toc_entries,
            figure_count=total_figures,
            table_count=total_tables,
            equation_count=total_equations,
            full_html=full_html,
            style_options=opts,
        )

    def _render_full_html(
        self,
        *,
        notebook: Notebook,
        chapters: list[CompiledChapter],
        toc_entries: list[TocEntry],
        include_cover: bool,
        include_toc: bool,
        page_breaks: bool,
        margin_mm: int,
        style_options: ExportStyleOptions | None = None,
    ) -> str:
        opts = style_options or ExportStyleOptions()
        katex_dir = get_resource_dir() / "editor" / "katex"
        katex_css = (katex_dir / "katex.min.css").as_uri()
        katex_js = (katex_dir / "katex.min.js").as_uri()
        mermaid_js = (get_resource_dir() / "editor" / "mermaid.min.js").as_uri()
        doc_dir = notebook.default_direction if notebook.default_direction in ("ltr", "rtl") else "auto"

        font_stack = f'"{opts.font_family}", "Vazirmatn", "Geeza Pro", "SF Pro Text", "Segoe UI", Tahoma, Arial, sans-serif'
        line_height = "1.85" if opts.template == "book" else ("1.5" if opts.template == "summary" else "1.7")
        header_txt = html_lib.escape(opts.header_text or notebook.title)
        footer_txt = html_lib.escape(opts.footer_text or (notebook.subject or ""))
        page_counter_css = 'content: counter(page) " / " counter(pages);' if opts.include_page_numbers else 'content: "";'

        cover_html = ""
        if include_cover:
            date_str = datetime.now().strftime("%Y-%m-%d")
            inst_html = f"<span>•</span><span>{html_lib.escape(opts.instructor_name)}</span>" if opts.instructor_name else ""
            cover_html = f"""
            <section class="cover-page cover-{opts.template}" dir="{doc_dir}">
              <div class="cover-inner">
                <div class="cover-subject">{html_lib.escape(notebook.subject or 'Study Notebook')}</div>
                <h1 class="cover-title">{html_lib.escape(notebook.title)}</h1>
                <p class="cover-desc">{html_lib.escape(notebook.description)}</p>
                <div class="cover-meta">
                  <span>{html_lib.escape(notebook.author or 'SmartNote')}</span>
                  {inst_html}
                  <span>•</span>
                  <span>{date_str}</span>
                </div>
                <div class="cover-credit">
                  Generated by <strong>SmartNote</strong> — Created by
                  <a href="https://github.com/Tahagho82/SmartNote">MTahagho</a>
                </div>
              </div>
            </section>
            """

        toc_html = ""
        if include_toc and toc_entries:
            items = "\n".join(
                f'<li class="toc-lvl-{e.level}"><a href="#{e.anchor_id}">{html_lib.escape(e.label)}</a></li>'
                for e in toc_entries
            )
            toc_title = "فهرست مطالب" if doc_dir == "rtl" else "Table of Contents"
            toc_html = f"""
            <section class="toc-page" dir="{doc_dir}">
              <h1 class="toc-heading">{toc_title}</h1>
              <ul class="toc-list">{items}</ul>
            </section>
            """

        chapters_html_parts: list[str] = []
        for idx, ch in enumerate(chapters):
            pb_class = " chapter-page-break" if (page_breaks and (include_cover or include_toc or idx > 0)) else ""
            ch_dir = ch.direction if ch.direction in ("ltr", "rtl") else doc_dir
            ref_parts: list[str] = []
            if ch.source_pdf:
                ref_parts.append(Path(ch.source_pdf).name)
            if ch.source_pages:
                ref_parts.append(f"pp. {ch.source_pages}")
            ref_html = (
                f'<div class="chapter-source-ref">Source: {html_lib.escape(" — ".join(ref_parts))}</div>'
                if ref_parts
                else ""
            )
            chapters_html_parts.append(
                f"""
                <article id="{ch.anchor_id}" class="compiled-chapter{pb_class}" dir="{ch_dir}">
                  <h1 class="chapter-title">{ch.chapter_number}. {html_lib.escape(ch.title)}</h1>
                  {ref_html}
                  <div class="chapter-body">{ch.html}</div>
                </article>
                """
            )

        return f"""<!DOCTYPE html>
<html dir="{doc_dir}">
<head>
  <meta charset="UTF-8" />
  <title>{html_lib.escape(notebook.title)}</title>
  <link rel="stylesheet" href="{katex_css}" />
  <script src="{katex_js}"></script>
  <script src="{mermaid_js}"></script>
  <style>
    @page {{
      size: A4;
      margin: {margin_mm}mm;
      @top-center {{
        content: "{header_txt}";
        font-size: 8.5pt;
        color: #64748b;
      }}
      @bottom-left {{
        content: "{footer_txt}";
        font-size: 8.5pt;
        color: #64748b;
      }}
      @bottom-right {{
        {page_counter_css}
        font-size: 8.5pt;
        color: #64748b;
      }}
    }}
    * {{ box-sizing: border-box; }}
    body {{
      font-family: {font_stack};
      font-size: {opts.font_size_pt}pt;
      line-height: {line_height};
      color: #111827;
      margin: 0;
      padding: 24px;
      background: #ffffff;
    }}
    @media print {{
      body {{ padding: 0; }}
    }}
    .cover-page {{
      min-height: 85vh;
      display: flex;
      align-items: center;
      justify-content: center;
      text-align: center;
      border: 2px solid #e5e7eb;
      border-radius: 12px;
      padding: 48px;
      page-break-after: always;
      break-after: page;
    }}
    .cover-subject {{
      font-size: 13pt;
      color: #2563eb;
      font-weight: 600;
      text-transform: uppercase;
      letter-spacing: 0.08em;
      margin-bottom: 12px;
    }}
    .cover-title {{
      font-size: 28pt;
      font-weight: 800;
      margin: 0 0 16px 0;
      color: #0f172a;
    }}
    .cover-desc {{
      font-size: 12pt;
      color: #475569;
      max-width: 560px;
      margin: 0 auto 28px auto;
    }}
    .cover-meta {{
      font-size: 11pt;
      color: #64748b;
    }}
    .cover-credit {{
      margin-top: 28px;
      font-size: 9.5pt;
      color: #64748b;
    }}
    .cover-credit a {{
      color: #2563eb;
      text-decoration: none;
      font-weight: 600;
    }}
    .toc-page {{
      page-break-after: always;
      break-after: page;
    }}
    .toc-heading {{
      font-size: 18pt;
      border-bottom: 2px solid #2563eb;
      padding-bottom: 6px;
      margin-bottom: 16px;
    }}
    .toc-list {{
      list-style: none;
      padding: 0;
      margin: 0;
    }}
    .toc-list li {{
      margin: 6px 0;
    }}
    .toc-lvl-1 {{ font-weight: 700; font-size: 12pt; margin-top: 10px; }}
    .toc-lvl-2 {{ padding-inline-start: 20px; font-size: 11pt; }}
    .toc-lvl-3 {{ padding-inline-start: 40px; font-size: 10.5pt; color: #475569; }}
    .toc-list a {{ color: inherit; text-decoration: none; }}
    .chapter-page-break {{
      page-break-before: always;
      break-before: page;
    }}
    .chapter-title {{
      font-size: 20pt;
      font-weight: 800;
      color: #0f172a;
      border-bottom: 2px solid #e2e8f0;
      padding-bottom: 8px;
      margin-top: 0;
    }}
    p, h1, h2, h3, li, blockquote {{
      unicode-bidi: plaintext;
    }}
    pre {{
      background: #f8fafc;
      border: 1px solid #e2e8f0;
      border-radius: 6px;
      padding: 12px;
      font-family: "Cascadia Code", Consolas, monospace;
      font-size: 9.5pt;
      direction: ltr;
      text-align: left;
      white-space: pre-wrap;
      word-break: break-word;
      page-break-inside: avoid;
    }}
    code {{
      font-family: "Cascadia Code", Consolas, monospace;
      background: #f1f5f9;
      padding: 1px 4px;
      border-radius: 3px;
      direction: ltr;
      unicode-bidi: isolate;
    }}
    pre code {{ background: none; padding: 0; }}
    blockquote {{
      border-inline-start: 4px solid #2563eb;
      background: #f8fafc;
      padding: 8px 14px;
      margin: 12px 0;
    }}
    table {{
      border-collapse: collapse;
      width: 100%;
      margin: 10px 0 16px 0;
      page-break-inside: avoid;
    }}
    th, td {{
      border: 1px solid #cbd5e1;
      padding: 6px 10px;
      text-align: start;
    }}
    th {{ background: #f1f5f9; font-weight: 700; }}
    .table-caption {{
      font-size: 10pt;
      font-weight: 600;
      color: #475569;
      margin-top: 10px;
    }}
    .compiled-figure {{
      text-align: center;
      margin: 14px 0;
      page-break-inside: avoid;
    }}
    .compiled-figure img {{
      max-width: 92%;
      height: auto;
      border-radius: 4px;
    }}
    .compiled-figure figcaption {{
      font-size: 9.5pt;
      color: #475569;
      margin-top: 6px;
      font-style: italic;
    }}
    [data-type="math-inline"] {{
      direction: ltr;
      unicode-bidi: isolate;
      display: inline-block;
    }}
    .equation-row {{
      display: flex;
      align-items: center;
      justify-content: space-between;
      margin: 12px 0;
      page-break-inside: avoid;
    }}
    .equation-row [data-type="math-block"] {{
      flex: 1;
      text-align: center;
    }}
    .equation-number {{
      color: #475569;
      font-size: 10pt;
      margin-left: 12px;
    }}
    .chapter-source-ref {{
      font-size: 9.5pt;
      color: #64748b;
      margin: -4px 0 12px 0;
    }}
    [data-type="mermaid-block"] {{
      text-align: center;
      margin: 14px 0;
      padding: 10px;
      background: #f8fafc;
      border: 1px solid #e2e8f0;
      border-radius: 6px;
      direction: ltr;
      page-break-inside: avoid;
    }}
    [data-type="mermaid-block"] svg {{
      max-width: 100%;
      height: auto;
    }}
    [data-type="callout"] {{
      margin: 12px 0;
      padding: 10px 14px;
      border-radius: 6px;
      border-inline-start: 4px solid #2563eb;
      background: #eff6ff;
      page-break-inside: avoid;
    }}
    [data-type="callout"]::before {{
      display: block;
      font-weight: 700;
      font-size: 9.5pt;
      margin-bottom: 4px;
    }}
    [data-callout-type="exam"] {{ border-inline-start-color: #d97706; background: #fffbeb; }}
    [data-callout-type="exam"]::before {{ content: "📝 نکته امتحانی / Exam Tip"; color: #b45309; }}
    [data-callout-type="definition"] {{ border-inline-start-color: #2563eb; background: #eff6ff; }}
    [data-callout-type="definition"]::before {{ content: "📘 تعریف / Definition"; color: #1d4ed8; }}
    [data-callout-type="example"] {{ border-inline-start-color: #16a34a; background: #f0fdf4; }}
    [data-callout-type="example"]::before {{ content: "✅ مثال حل‌شده / Worked Example"; color: #15803d; }}
    [data-callout-type="warning"] {{ border-inline-start-color: #dc2626; background: #fef2f2; }}
    [data-callout-type="warning"]::before {{ content: "⚠️ هشدار / Warning"; color: #b91c1c; }}
    [data-type="code-output"] {{
      margin: -4px 0 14px 0;
      padding: 8px 12px;
      border-radius: 0 0 6px 6px;
      border: 1px dashed #cbd5e1;
      border-left: 4px solid #10b981;
      background: #f0fdf4;
      direction: ltr;
      text-align: left;
      page-break-inside: avoid;
    }}
    [data-type="code-output"]::before {{
      content: "▶ Output";
      display: block;
      font-size: 8.5pt;
      font-weight: 700;
      color: #059669;
      margin-bottom: 4px;
    }}
    [data-type="code-output"] pre {{
      background: transparent;
      border: none;
      padding: 0;
      margin: 0;
    }}
  </style>
</head>
<body>
  {cover_html}
  {toc_html}
  {"".join(chapters_html_parts)}
  <script>
    (function renderAllMath() {{
      if (typeof katex === "undefined") return;
      document.querySelectorAll('[data-type="math-inline"]').forEach(function (el) {{
        var latex = el.getAttribute("data-latex") || el.textContent || "";
        katex.render(latex, el, {{ displayMode: false, throwOnError: false, strict: false }});
      }});
      document.querySelectorAll('[data-type="math-block"]').forEach(function (el) {{
        var latex = el.getAttribute("data-latex") || el.textContent || "";
        katex.render(latex, el, {{ displayMode: true, throwOnError: false, strict: false }});
      }});
      if (typeof mermaid !== "undefined") {{
        mermaid.initialize({{ startOnLoad: false, securityLevel: "strict", theme: "default" }});
        document.querySelectorAll('[data-type="mermaid-block"]').forEach(function (el, idx) {{
          var code = el.getAttribute("data-code") || el.textContent || "";
          mermaid.render("compiled-mermaid-" + idx, code).then(function (res) {{
            el.innerHTML = res.svg;
          }}).catch(function () {{
            el.textContent = code;
          }});
        }});
      }}
      window.__SMARTNOTE_RENDERED__ = true;
    }})();
  </script>
</body>
</html>
"""
