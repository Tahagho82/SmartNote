"""Markdown to structured HTML converter with LaTeX equation protection."""

from __future__ import annotations

import html
import re
import uuid

from markdown_it import MarkdownIt

_FENCE_RE = re.compile(r"(```[\s\S]*?```|~~~[\s\S]*?~~~|`[^`\n]+`)")

# Display math: $$...$$ or \\[...\\] or \[...\]
_DISPLAY_MATH_RE = re.compile(r"\$\$([\s\S]+?)\$\$|\\\\\[([\s\S]+?)\\\\\]|\\\[([\s\S]+?)\\\]")

# Inline math: $...$ or \\(...\\) or \(...\)
_INLINE_MATH_RE = re.compile(
    r"\\\\\((.+?)\\\\\)|\\\((.+?)\\\)|(?<!\$)\$(?!\s)([^\n$]+?)(?<!\s)\$(?!\$)"
)

_SECTION_HEADING_RE = re.compile(
    r"^(?:"
    r"(?:بخش|فصل|قسمت)\s+(?:اول|دوم|سوم|چهارم|پنجم|ششم|هفتم|هشتم|نهم|دهم|یازدهم|دوازدهم|سیزدهم|چهاردهم|پانزدهم|شانزدهم|هفدهم|هجدهم|نوزدهم|بیستم|\d+|[۰-۹]+)"
    r"|(?:Chapter|Section|Part|Module|Unit)\s+(?:\d+|[IVX]+)"
    r")\s*[:：\-–].{1,100}$",
    re.IGNORECASE,
)


def _promote_plain_section_headings(text: str) -> str:
    """Promote standalone plain-text section lines (e.g. 'بخش اول: ...') to Markdown H2."""
    parts = _FENCE_RE.split(text)
    out: list[str] = []
    for idx, part in enumerate(parts):
        if idx % 2 == 1:
            out.append(part)
            continue
        lines = part.splitlines()
        new_lines: list[str] = []
        for line in lines:
            stripped = line.strip()
            if stripped and not stripped.startswith("#") and _SECTION_HEADING_RE.match(stripped):
                new_lines.append(f"\n## {stripped}\n")
            else:
                new_lines.append(line)
        out.append("\n".join(new_lines))
    return "".join(out)


def _protect_math_outside_code(text: str) -> tuple[str, dict[str, tuple[str, bool]]]:
    """Replace LaTeX math outside code spans/fences with unique placeholders."""
    placeholders: dict[str, tuple[str, bool]] = {}
    parts = _FENCE_RE.split(text)
    out: list[str] = []

    for idx, part in enumerate(parts):
        if idx % 2 == 1:
            # Inside code fence or inline code: do not touch
            out.append(part)
            continue

        def _repl_display(m: re.Match[str]) -> str:
            raw_l = m.group(1) if m.group(1) is not None else (m.group(2) if m.group(2) is not None else m.group(3))
            latex = re.sub(r"(?<!\\)\\$", "", (raw_l or "").strip()).strip()
            token = f"SMARTNOTEMATHBLOCK{uuid.uuid4().hex}END"
            placeholders[token] = (latex, True)
            return f"\n\n{token}\n\n"

        def _repl_inline(m: re.Match[str]) -> str:
            raw_l = m.group(1) if m.group(1) is not None else (m.group(2) if m.group(2) is not None else m.group(3))
            latex = re.sub(r"(?<!\\)\\$", "", (raw_l or "").strip()).strip()
            token = f"SMARTNOTEMATHINLINE{uuid.uuid4().hex}END"
            placeholders[token] = (latex, False)
            return token

        segment = _DISPLAY_MATH_RE.sub(_repl_display, part)
        segment = _INLINE_MATH_RE.sub(_repl_inline, segment)
        out.append(segment)

    return "".join(out), placeholders


def _restore_math_placeholders(rendered_html: str, placeholders: dict[str, tuple[str, bool]]) -> str:
    for token, (latex, is_block) in placeholders.items():
        escaped_latex = html.escape(latex, quote=True)
        if is_block:
            node = f'<div data-type="math-block" data-latex="{escaped_latex}"></div>'
            rendered_html = rendered_html.replace(f"<p>{token}</p>", node)
            rendered_html = rendered_html.replace(token, node)
        else:
            node = f'<span data-type="math-inline" data-latex="{escaped_latex}"></span>'
            rendered_html = rendered_html.replace(token, node)
    return rendered_html


def markdown_to_html(markdown_text: str) -> str:
    """Convert Markdown (with GFM tables & LaTeX) into clean TipTap-ready HTML."""
    if not markdown_text or not markdown_text.strip():
        return "<p></p>"

    normalized = _promote_plain_section_headings(markdown_text)
    protected, placeholders = _protect_math_outside_code(normalized)

    md = MarkdownIt("gfm-like", {"html": False, "linkify": False, "typographer": False})
    md.enable(["table", "strikethrough"])
    rendered = md.render(protected)
    rendered = _restore_math_placeholders(rendered, placeholders)

    # Normalize language classes on <pre><code>
    return rendered.strip() or "<p></p>"
