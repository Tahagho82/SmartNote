"""Interactive single-file HTML exporter with embedded images, search, TOC sidebar, and theme toggle."""

from __future__ import annotations

import base64
import html as html_lib
import mimetypes
from pathlib import Path
from urllib.parse import unquote, urlparse

from bs4 import BeautifulSoup

from smartnote.compiler.notebook_compiler import CompiledNotebook
from smartnote.config import get_resource_dir


def _file_uri_to_path(src: str) -> Path | None:
    if src.startswith("file://"):
        parsed = urlparse(src)
        path_str = unquote(parsed.path)
        if len(path_str) > 2 and path_str[0] == "/" and path_str[2] == ":":
            path_str = path_str[1:]
        p = Path(path_str)
        return p if p.exists() else None
    p = Path(src)
    return p if p.exists() else None


class HtmlExporter:
    """Exports a CompiledNotebook as a portable, interactive single-file HTML document."""

    def export(self, compiled: CompiledNotebook, output_path: Path) -> Path:
        output_path = Path(output_path)
        output_path.parent.mkdir(parents=True, exist_ok=True)

        doc_dir = compiled.direction if compiled.direction in ("ltr", "rtl") else "auto"
        opts = compiled.style_options
        font_stack = f'"{opts.font_family}", "Vazirmatn", "Segoe UI", Tahoma, sans-serif'

        # Embed local KaTeX CSS/JS and Mermaid JS inline for 100% single-file portability
        editor_dir = get_resource_dir() / "editor"
        katex_css_path = editor_dir / "katex" / "katex.min.css"
        katex_js_path = editor_dir / "katex" / "katex.min.js"
        mermaid_js_path = editor_dir / "mermaid.min.js"

        katex_css = katex_css_path.read_text(encoding="utf-8") if katex_css_path.exists() else ""
        fonts_dir = editor_dir / "katex" / "fonts"
        if katex_css and fonts_dir.exists():
            import re
            def _inline_font(m: re.Match[str]) -> str:
                fname = m.group(1)
                fpath = fonts_dir / fname
                if fpath.exists():
                    b64f = base64.b64encode(fpath.read_bytes()).decode("ascii")
                    return f"url(data:font/woff2;base64,{b64f})"
                return m.group(0)
            katex_css = re.sub(r"url\(fonts/([^)]+\.woff2)\)", _inline_font, katex_css)
        katex_js = katex_js_path.read_text(encoding="utf-8") if katex_js_path.exists() else ""
        mermaid_js = mermaid_js_path.read_text(encoding="utf-8") if mermaid_js_path.exists() else ""

        toc_items = "\n".join(
            f'<a class="toc-link toc-l{e.level}" href="#{e.anchor_id}">{html_lib.escape(e.label)}</a>'
            for e in compiled.toc_entries
        )

        chapter_sections: list[str] = []
        for ch in compiled.chapters:
            soup = BeautifulSoup(ch.html, "html.parser")
            for img in soup.find_all("img"):
                src = (img.get("src") or "").strip()
                local = _file_uri_to_path(src)
                if local:
                    mime, _ = mimetypes.guess_type(str(local))
                    mime = mime or "image/png"
                    b64 = base64.b64encode(local.read_bytes()).decode("ascii")
                    img["src"] = f"data:{mime};base64,{b64}"

            ch_dir = ch.direction if ch.direction in ("ltr", "rtl") else doc_dir
            chapter_sections.append(
                f'<section id="{ch.anchor_id}" class="chapter-card" dir="{ch_dir}">'
                f'<h1 class="ch-title">{ch.chapter_number}. {html_lib.escape(ch.title)}</h1>'
                f'<div class="ch-body">{soup}</div>'
                f"</section>"
            )

        page_html = f"""<!DOCTYPE html>
<html dir="{doc_dir}" data-theme="light">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>{html_lib.escape(compiled.title)}</title>
  <style>{katex_css}</style>
  <style>
    :root {{ --bg: #f8fafc; --card: #ffffff; --fg: #0f172a; --muted: #64748b; --border: #e2e8f0; --accent: #2563eb; }}
    html[data-theme="dark"] {{ --bg: #0f172a; --card: #1e293b; --fg: #f1f5f9; --muted: #94a3b8; --border: #334155; --accent: #60a5fa; }}
    * {{ box-sizing: border-box; }}
    body {{ margin: 0; font-family: {font_stack}; font-size: {opts.font_size_pt}pt; background: var(--bg); color: var(--fg); display: flex; min-height: 100vh; }}
    aside {{ width: 280px; background: var(--card); border-inline-end: 1px solid var(--border); padding: 16px; position: sticky; top: 0; height: 100vh; overflow-y: auto; }}
    main {{ flex: 1; padding: 28px 36px; max-width: 960px; margin: 0 auto; }}
    .controls {{ display: flex; gap: 8px; margin-bottom: 12px; }}
    input[type="search"] {{ width: 100%; padding: 7px 10px; border: 1px solid var(--border); border-radius: 6px; background: var(--bg); color: var(--fg); }}
    button {{ padding: 6px 10px; border-radius: 6px; border: 1px solid var(--border); background: var(--bg); color: var(--fg); cursor: pointer; }}
    .toc-link {{ display: block; padding: 5px 6px; color: var(--fg); text-decoration: none; border-radius: 4px; font-size: 0.92em; }}
    .toc-link:hover {{ background: var(--bg); color: var(--accent); }}
    .toc-l2 {{ padding-inline-start: 16px; }}
    .toc-l3 {{ padding-inline-start: 28px; color: var(--muted); }}
    .chapter-card {{ background: var(--card); border: 1px solid var(--border); border-radius: 10px; padding: 24px 28px; margin-bottom: 24px; }}
    .ch-title {{ margin-top: 0; border-bottom: 2px solid var(--border); padding-bottom: 8px; }}
    pre {{ background: var(--bg); border: 1px solid var(--border); border-radius: 6px; padding: 12px; overflow-x: auto; direction: ltr; text-align: left; }}
    table {{ border-collapse: collapse; width: 100%; margin: 12px 0; }}
    th, td {{ border: 1px solid var(--border); padding: 7px 10px; }}
    img {{ max-width: 100%; height: auto; border-radius: 6px; }}
    [data-type="math-inline"], [data-type="math-block"], [data-type="mermaid-block"] {{ direction: ltr; unicode-bidi: isolate; }}
    [data-type="math-block"], [data-type="mermaid-block"] {{ text-align: center; margin: 14px 0; }}
    @media (max-width: 820px) {{ aside {{ display: none; }} }}
  </style>
</head>
<body>
  <aside>
    <div class="controls">
      <button onclick="toggleTheme()">Theme</button>
    </div>
    <input type="search" id="searchBox" placeholder="Search..." oninput="filterChapters(this.value)" />
    <h3>{html_lib.escape(compiled.title)}</h3>
    <nav>{toc_items}</nav>
    <div style="margin-top:24px;padding-top:12px;border-top:1px solid var(--border);font-size:12px;color:var(--muted);">
      SmartNote — Created by <a href="https://github.com/Tahagho82/SmartNote" target="_blank" style="color:var(--accent);">MTahagho</a>
    </div>
  </aside>
  <main>
    {"".join(chapter_sections)}
  </main>
  <script>{katex_js}</script>
  <script>{mermaid_js}</script>
  <script>
    function toggleTheme() {{
      var root = document.documentElement;
      root.setAttribute("data-theme", root.getAttribute("data-theme") === "dark" ? "light" : "dark");
    }}
    function filterChapters(q) {{
      var needle = (q || "").toLowerCase();
      document.querySelectorAll(".chapter-card").forEach(function (card) {{
        card.style.display = !needle || card.textContent.toLowerCase().includes(needle) ? "" : "none";
      }});
    }}
    if (typeof katex !== "undefined") {{
      document.querySelectorAll('[data-type="math-inline"]').forEach(function (el) {{
        katex.render(el.getAttribute("data-latex") || "", el, {{ displayMode: false, throwOnError: false }});
      }});
      document.querySelectorAll('[data-type="math-block"]').forEach(function (el) {{
        katex.render(el.getAttribute("data-latex") || "", el, {{ displayMode: true, throwOnError: false }});
      }});
    }}
    if (typeof mermaid !== "undefined") {{
      mermaid.initialize({{ startOnLoad: false, securityLevel: "strict" }});
      document.querySelectorAll('[data-type="mermaid-block"]').forEach(function (el, idx) {{
        mermaid.render("web-mermaid-" + idx, el.getAttribute("data-code") || "").then(function (res) {{
          el.innerHTML = res.svg;
        }});
      }});
    }}
  </script>
</body>
</html>
"""
        output_path.write_text(page_html, encoding="utf-8")
        return output_path
