"""Markdown + Assets exporter for SmartNote."""

from __future__ import annotations

import shutil
from pathlib import Path
from urllib.parse import unquote, urlparse

from bs4 import BeautifulSoup, NavigableString, Tag

from smartnote.compiler.notebook_compiler import CompiledNotebook


def _resolve_local_path(src: str) -> Path | None:
    if src.startswith("file://"):
        parsed = urlparse(src)
        pstr = unquote(parsed.path)
        if len(pstr) > 2 and pstr[0] == "/" and pstr[2] == ":":
            pstr = pstr[1:]
        p = Path(pstr)
        return p if p.exists() else None
    p = Path(src)
    return p if p.exists() else None


class MarkdownExporter:
    """Exports a CompiledNotebook to a .md file alongside an assets/ directory."""

    def export(self, compiled: CompiledNotebook, output_md_path: Path) -> Path:
        output_md_path = Path(output_md_path)
        output_md_path.parent.mkdir(parents=True, exist_ok=True)
        assets_dir = output_md_path.parent / "assets"
        assets_dir.mkdir(parents=True, exist_ok=True)

        lines: list[str] = [f"# {compiled.title}", ""]
        if compiled.subject:
            lines.append(f"**Subject:** {compiled.subject}  ")
        if compiled.author:
            lines.append(f"**Author:** {compiled.author}")
        lines.append("")

        for ch in compiled.chapters:
            lines.append(f"# {ch.chapter_number}. {ch.title}")
            lines.append("")
            soup = BeautifulSoup(ch.html, "html.parser")
            lines.append(self._convert_container(soup, assets_dir))
            lines.append("")

        output_md_path.write_text("\n".join(lines).strip() + "\n", encoding="utf-8")
        return output_md_path

    def _convert_container(self, container: Tag, assets_dir: Path) -> str:
        out: list[str] = []
        for child in container.children:
            if isinstance(child, NavigableString):
                t = str(child).strip()
                if t:
                    out.append(t)
                continue
            if not isinstance(child, Tag):
                continue

            name = child.name.lower()
            if name in ("h1", "h2", "h3", "h4"):
                lvl = int(name[1])
                out.append(f"{'#' * lvl} {child.get_text(' ', strip=True)}\n")
            elif name == "p":
                out.append(self._convert_inline(child) + "\n")
            elif name == "blockquote":
                for line in self._convert_inline(child).splitlines():
                    out.append(f"> {line}")
                out.append("")
            elif name == "pre":
                code = child.find("code")
                lang = ""
                if code:
                    for c in code.get("class") or []:
                        if c.startswith("language-"):
                            lang = c.replace("language-", "")
                out.append(f"```{lang}\n{child.get_text()}\n```\n")
            elif name in ("ul", "ol"):
                for idx, li in enumerate(child.find_all("li", recursive=False), start=1):
                    prefix = f"{idx}." if name == "ol" else "-"
                    out.append(f"{prefix} {self._convert_inline(li)}")
                out.append("")
            elif name == "table":
                out.append(self._convert_table(child))
            elif name == "div" and child.get("data-type") == "callout":
                ctype = (child.get("data-callout-type") or "exam").upper()
                out.append(f"> **[{ctype}]** {child.get_text(' ', strip=True)}\n")
            elif name == "div" and child.get("data-type") == "mermaid-block":
                code = (child.get("data-code") or child.get_text() or "").strip()
                out.append(f"```mermaid\n{code}\n```\n")
            elif name == "div" and (child.get("data-type") == "math-block" or "equation-row" in (child.get("class") or [])):
                mdiv = child if child.get("data-type") == "math-block" else child.find(attrs={"data-type": "math-block"})
                latex = (mdiv.get("data-latex") if mdiv else "") or child.get_text(strip=True)
                out.append(f"$$\n{latex}\n$$\n")
            elif name in ("figure", "img"):
                img = child if name == "img" else child.find("img")
                if img:
                    src = (img.get("src") or "").strip()
                    local = _resolve_local_path(src)
                    if local:
                        dest = assets_dir / local.name
                        if not dest.exists():
                            shutil.copy2(local, dest)
                        ref = f"assets/{local.name}"
                    else:
                        ref = src
                    alt = img.get("data-caption") or img.get("alt") or "image"
                    out.append(f"![{alt}]({ref})\n")
            elif name == "hr":
                out.append("---\n")
            else:
                out.append(self._convert_container(child, assets_dir))
        return "\n".join(out)

    def _convert_inline(self, node: Tag) -> str:
        parts: list[str] = []
        for child in node.children:
            if isinstance(child, NavigableString):
                parts.append(str(child))
                continue
            if not isinstance(child, Tag):
                continue
            name = child.name.lower()
            if name in ("strong", "b"):
                parts.append(f"**{self._convert_inline(child)}**")
            elif name in ("em", "i"):
                parts.append(f"*{self._convert_inline(child)}*")
            elif name == "code":
                parts.append(f"`{child.get_text()}`")
            elif name == "a":
                href = child.get("href") or ""
                parts.append(f"[{child.get_text()}]({href})")
            elif name == "span" and child.get("data-type") == "math-inline":
                latex = child.get("data-latex") or child.get_text()
                parts.append(f"${latex}$")
            else:
                parts.append(self._convert_inline(child))
        return "".join(parts)

    def _convert_table(self, table_tag: Tag) -> str:
        rows = table_tag.find_all("tr")
        if not rows:
            return ""
        md_rows: list[str] = []
        for r_idx, tr in enumerate(rows):
            cells = [self._convert_inline(c).replace("\n", " ").strip() for c in tr.find_all(["th", "td"])]
            md_rows.append("| " + " | ".join(cells) + " |")
            if r_idx == 0:
                md_rows.append("| " + " | ".join(["---"] * len(cells)) + " |")
        return "\n".join(md_rows) + "\n"
