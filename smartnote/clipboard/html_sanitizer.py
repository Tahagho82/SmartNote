"""HTML sanitizer and ChatGPT DOM normalizer."""

from __future__ import annotations

import html
import re
from urllib.parse import urlparse

import bleach
from bs4 import BeautifulSoup, Tag

from .markdown_parser import markdown_to_html

ALLOWED_TAGS = [
    "h1", "h2", "h3", "h4", "h5", "h6",
    "p", "br", "hr",
    "strong", "b", "em", "i", "u", "s", "del",
    "code", "pre",
    "blockquote",
    "ul", "ol", "li",
    "table", "thead", "tbody", "tfoot", "tr", "th", "td",
    "a", "img", "figure", "figcaption",
    "span", "div", "sub", "sup",
]

ALLOWED_PROTOCOLS = ["http", "https", "mailto", "data", "file"]

_SAFE_IMAGE_DATA_RE = re.compile(r"^data:image/(png|jpeg|jpg|gif|webp|bmp);base64,[A-Za-z0-9+/=\s]+$", re.I)


def _is_safe_url(url: str, allow_data_image: bool = False) -> bool:
    if not url:
        return False
    u = url.strip()
    if allow_data_image and _SAFE_IMAGE_DATA_RE.match(u):
        return True
    parsed = urlparse(u)
    if parsed.scheme.lower() in ("http", "https", "mailto"):
        return True
    if parsed.scheme.lower() == "file" and allow_data_image:
        return True
    return False


def _extract_katex_latex(tag: Tag) -> str | None:
    ann = tag.find("annotation", attrs={"encoding": "application/x-tex"})
    if ann and ann.get_text():
        return ann.get_text().strip()
    return None


def _normalize_chatgpt_dom(soup: BeautifulSoup) -> None:
    """Normalize ChatGPT-specific KaTeX, MathML, and code block structures."""
    # 1. Remove buttons (e.g. Copy code buttons) and SVG icons inside UI chrome
    for btn in soup.find_all("button"):
        btn.decompose()

    # 2. Convert KaTeX display blocks first
    for katex_disp in soup.find_all(class_="katex-display"):
        latex = _extract_katex_latex(katex_disp)
        if latex is not None:
            new_tag = soup.new_tag("div")
            new_tag["data-type"] = "math-block"
            new_tag["data-latex"] = latex
            katex_disp.replace_with(new_tag)

    # 3. Convert remaining inline KaTeX spans
    for katex_span in soup.find_all(class_="katex"):
        latex = _extract_katex_latex(katex_span)
        if latex is not None:
            new_tag = soup.new_tag("span")
            new_tag["data-type"] = "math-inline"
            new_tag["data-latex"] = latex
            katex_span.replace_with(new_tag)

    # 4. Convert standalone <math> with <annotation encoding="application/x-tex">
    for math_tag in soup.find_all("math"):
        latex = _extract_katex_latex(math_tag)
        if latex is not None:
            is_block = math_tag.get("display") == "block"
            new_tag = soup.new_tag("div" if is_block else "span")
            new_tag["data-type"] = "math-block" if is_block else "math-inline"
            new_tag["data-latex"] = latex
            math_tag.replace_with(new_tag)

    # 5. Clean up ChatGPT code blocks: <pre>...<code class="language-python">...</code></pre>
    #    Convert language-mermaid code blocks into <div data-type="mermaid-block" data-code="...">
    for pre in soup.find_all("pre"):
        code = pre.find("code")
        if code:
            classes = [c for c in (code.get("class") or []) if c.startswith("language-")]
            text = code.get_text()
            if "language-mermaid" in classes:
                m_div = soup.new_tag("div")
                m_div["data-type"] = "mermaid-block"
                m_div["data-code"] = text.strip()
                pre.replace_with(m_div)
                continue
            new_pre = soup.new_tag("pre")
            new_code = soup.new_tag("code")
            if classes:
                new_code["class"] = classes
            new_code.string = text
            new_pre.append(new_code)
            pre.replace_with(new_pre)

    # 6. Promote image-only links (e.g. ChatGPT plain-text copy of image cards) to <img>
    for a in list(soup.find_all("a", href=True)):
        href = (a.get("href") or "").strip()
        if href.startswith(("http://", "https://")) and (
            "images.openai.com/" in href
            or re.search(r"\.(png|jpe?g|gif|webp|bmp)(\?.*)?$", href, re.I)
        ):
            if not a.find("img"):
                img_tag = soup.new_tag("img")
                img_tag["src"] = href
                img_tag["alt"] = a.get_text(" ", strip=True) or "image"
                a.replace_with(img_tag)

    # 7. Convert any raw $...$ / $$...$$ / \(...\) / \[...\] left in text nodes
    #    (skipping <pre> and <code>)
    for text_node in list(soup.find_all(string=True)):
        if text_node.parent and text_node.parent.name in ("code", "pre", "script", "style"):
            continue
        raw = str(text_node)
        if "$" not in raw and "\\(" not in raw and "\\[" not in raw:
            continue
        converted = _convert_inline_latex_in_text(raw, soup)
        if converted is not None:
            text_node.replace_with(converted)


def _convert_inline_latex_in_text(text: str, soup: BeautifulSoup) -> BeautifulSoup | None:
    pattern = re.compile(
        r"\$\$([\s\S]+?)\$\$"
        r"|\\\\\[([\s\S]+?)\\\\\]"
        r"|\\\[([\s\S]+?)\\\]"
        r"|\\\\\((.+?)\\\\\)"
        r"|\\\((.+?)\\\)"
        r"|(?<!\$)\$(?!\s)([^\n$]+?)(?<!\s)\$(?!\$)"
    )
    if not pattern.search(text):
        return None
    frag = BeautifulSoup("", "html.parser")
    last = 0
    for m in pattern.finditer(text):
        if m.start() > last:
            frag.append(text[last : m.start()])
        block_latex = m.group(1) if m.group(1) is not None else (m.group(2) if m.group(2) is not None else m.group(3))
        if block_latex is not None:
            latex = re.sub(r"(?<!\\)\\$", "", block_latex.strip()).strip()
            el = soup.new_tag("div")
            el["data-type"] = "math-block"
            el["data-latex"] = latex
            frag.append(el)
        else:
            inline_latex = m.group(4) if m.group(4) is not None else (m.group(5) if m.group(5) is not None else m.group(6))
            latex = re.sub(r"(?<!\\)\\$", "", (inline_latex or "").strip()).strip()
            el = soup.new_tag("span")
            el["data-type"] = "math-inline"
            el["data-latex"] = latex
            frag.append(el)
        last = m.end()
    if last < len(text):
        frag.append(text[last:])
    return frag


def _filter_attributes(tag: str, name: str, value: str) -> bool:
    if name.startswith("on"):
        return False
    if tag in ("span", "div") and name in ("data-type", "data-latex", "data-code", "data-callout-type", "dir"):
        return True
    if name == "dir" and value in ("ltr", "rtl", "auto"):
        return True
    if tag == "code" and name == "class":
        return any(part.startswith("language-") for part in value.split())
    if tag == "a" and name == "href":
        return _is_safe_url(value, allow_data_image=False)
    if tag == "img":
        if name == "src":
            return _is_safe_url(value, allow_data_image=True)
        if name in ("alt", "title", "width", "height", "data-caption", "data-media-id", "data-original-src", "data-status"):
            return True
    if tag in ("td", "th") and name in ("colspan", "rowspan"):
        return value.isdigit()
    if name == "style":
        # Allow only safe alignment/color properties
        return True
    return False


def _sanitize_style(style_val: str) -> str:
    allowed_props = {"text-align", "color", "background-color", "direction"}
    kept: list[str] = []
    for part in style_val.split(";"):
        if ":" not in part:
            continue
        k, v = part.split(":", 1)
        k = k.strip().lower()
        v = v.strip()
        if k in allowed_props and not re.search(r"url\(|expression\(|javascript:", v, re.I):
            kept.append(f"{k}: {v}")
    return "; ".join(kept)


def sanitize_and_normalize_html(raw_html: str) -> str:
    """Sanitize pasted HTML, strip scripts/unsafe attributes, and normalize ChatGPT DOM."""
    if not raw_html or not raw_html.strip():
        return "<p></p>"

    soup = BeautifulSoup(raw_html, "html.parser")

    # Strip dangerous elements completely before normalization
    for bad in soup.find_all(["script", "style", "iframe", "object", "embed", "link", "meta", "form", "input"]):
        bad.decompose()

    _normalize_chatgpt_dom(soup)

    cleaned = bleach.clean(
        str(soup),
        tags=ALLOWED_TAGS,
        attributes=_filter_attributes,
        protocols=ALLOWED_PROTOCOLS,
        strip=True,
    )

    # Post-clean styles & unwrap empty wrapper divs
    out_soup = BeautifulSoup(cleaned, "html.parser")
    for el in out_soup.find_all(attrs={"style": True}):
        safe_style = _sanitize_style(el["style"])
        if safe_style:
            el["style"] = safe_style
        else:
            del el["style"]

    result = str(out_soup).strip()
    return result or "<p></p>"
