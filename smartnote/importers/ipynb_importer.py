"""Jupyter Notebook (.ipynb) importer: converts markdown, code, LaTeX, outputs, and plot images into a SmartNote chapter."""

from __future__ import annotations

import html as html_lib
import json
from pathlib import Path
from typing import Any

from bs4 import BeautifulSoup

from smartnote.clipboard import markdown_to_html, sanitize_and_normalize_html


def _as_text(val: str | list[str] | None) -> str:
    if val is None:
        return ""
    if isinstance(val, list):
        return "".join(str(x) for x in val)
    return str(val)


class IpynbImporter:
    """Parses a .ipynb JSON file into (chapter_title, sanitized_html)."""

    @staticmethod
    def parse_file(ipynb_path: Path) -> tuple[str, str]:
        ipynb_path = Path(ipynb_path)
        raw = json.loads(ipynb_path.read_text(encoding="utf-8"))
        return IpynbImporter.parse_dict(raw, fallback_title=ipynb_path.stem)

    @staticmethod
    def parse_dict(nb_data: dict[str, Any], fallback_title: str = "Notebook Chapter") -> tuple[str, str]:
        meta = nb_data.get("metadata") or {}
        lang = (
            (meta.get("kernelspec") or {}).get("language")
            or (meta.get("language_info") or {}).get("name")
            or "python"
        )
        lang = "".join(ch for ch in str(lang).lower() if ch.isalnum() or ch in ("-", "_")) or "python"

        html_parts: list[str] = []
        detected_title = ""

        for cell in nb_data.get("cells") or []:
            ctype = cell.get("cell_type")
            source = _as_text(cell.get("source"))

            if ctype == "markdown":
                # Resolve cell attachments if present (attachment:filename)
                attachments = cell.get("attachments") or {}
                for att_name, mime_map in attachments.items():
                    if isinstance(mime_map, dict):
                        for mime, b64 in mime_map.items():
                            if mime.startswith("image/"):
                                b64_str = _as_text(b64).strip().replace("\n", "")
                                source = source.replace(
                                    f"attachment:{att_name}",
                                    f"data:{mime};base64,{b64_str}",
                                )
                                break

                cell_html = sanitize_and_normalize_html(markdown_to_html(source))
                if not detected_title:
                    soup = BeautifulSoup(cell_html, "html.parser")
                    h1 = soup.find("h1")
                    if h1 and h1.get_text(strip=True):
                        detected_title = h1.get_text(" ", strip=True)
                html_parts.append(cell_html)

            elif ctype == "code":
                if source.strip():
                    escaped_code = html_lib.escape(source)
                    html_parts.append(f'<pre><code class="language-{lang}">{escaped_code}</code></pre>')

                for out in cell.get("outputs") or []:
                    otype = out.get("output_type")
                    if otype == "stream":
                        txt = _as_text(out.get("text")).strip()
                        if txt:
                            html_parts.append(
                                f'<div data-type="code-output"><pre><code>{html_lib.escape(txt)}</code></pre></div>'
                            )
                    elif otype in ("execute_result", "display_data"):
                        data = out.get("data") or {}
                        if "image/png" in data:
                            b64 = _as_text(data["image/png"]).strip().replace("\n", "")
                            html_parts.append(f'<img src="data:image/png;base64,{b64}" alt="Notebook Output" />')
                        elif "image/jpeg" in data:
                            b64 = _as_text(data["image/jpeg"]).strip().replace("\n", "")
                            html_parts.append(f'<img src="data:image/jpeg;base64,{b64}" alt="Notebook Output" />')
                        elif "text/html" in data:
                            raw_out_html = _as_text(data["text/html"])
                            html_parts.append(
                                f'<div data-type="code-output">{sanitize_and_normalize_html(raw_out_html)}</div>'
                            )
                        elif "text/plain" in data:
                            txt = _as_text(data["text/plain"]).strip()
                            if txt and not txt.startswith("<Figure size"):
                                html_parts.append(
                                    f'<div data-type="code-output"><pre><code>{html_lib.escape(txt)}</code></pre></div>'
                                )
                    elif otype == "error":
                        ename = html_lib.escape(str(out.get("ename") or "Error"))
                        evalue = html_lib.escape(str(out.get("evalue") or ""))
                        html_parts.append(
                            f'<div data-type="callout" data-callout-type="warning"><p><strong>{ename}:</strong> {evalue}</p></div>'
                        )

            elif ctype == "raw":
                if source.strip():
                    html_parts.append(f"<pre><code>{html_lib.escape(source)}</code></pre>")

        title = detected_title or fallback_title
        combined_html = "\n".join(p for p in html_parts if p.strip()) or "<p></p>"
        return title, combined_html
