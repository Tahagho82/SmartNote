"""Microsoft Word (.docx) exporter using python-docx with RTL, tables, images, links, TOC, and OMML."""

from __future__ import annotations

import logging
import re
from pathlib import Path
from urllib.parse import unquote, urlparse

from bs4 import BeautifulSoup, NavigableString, Tag
from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.opc.constants import RELATIONSHIP_TYPE
from docx.oxml import OxmlElement, parse_xml
from docx.oxml.ns import nsdecls, qn
from docx.shared import Inches, Pt, RGBColor

from smartnote.compiler.notebook_compiler import CompiledNotebook
from .math_omml import latex_to_omml_element

logger = logging.getLogger("smartnote.export.docx")

_PERSIAN_ARABIC_RE = re.compile(r"[\u0600-\u06FF\u0750-\u077F\uFB50-\uFDFF\uFE70-\uFEFF]")


def _has_rtl_text(text: str) -> bool:
    return bool(_PERSIAN_ARABIC_RE.search(text or ""))


def _set_paragraph_rtl(paragraph, is_rtl: bool) -> None:
    ppr = paragraph._p.get_or_add_pPr()
    bidi = OxmlElement("w:bidi")
    bidi.set(qn("w:val"), "1" if is_rtl else "0")
    ppr.append(bidi)
    if is_rtl:
        paragraph.alignment = WD_ALIGN_PARAGRAPH.RIGHT


def _set_run_rtl(run, is_rtl: bool) -> None:
    if not is_rtl:
        return
    rpr = run._r.get_or_add_rPr()
    rtl = OxmlElement("w:rtl")
    rtl.set(qn("w:val"), "1")
    rpr.append(rtl)


def _add_word_toc_field(doc: Document, title: str, is_rtl: bool) -> None:
    h = doc.add_heading(title, level=1)
    _set_paragraph_rtl(h, is_rtl)

    p = doc.add_paragraph()
    _set_paragraph_rtl(p, is_rtl)
    run = p.add_run()
    fld_begin = OxmlElement("w:fldChar")
    fld_begin.set(qn("w:fldCharType"), "begin")
    fld_begin.set(qn("w:dirty"), "true")

    instr = OxmlElement("w:instrText")
    instr.set(qn("xml:space"), "preserve")
    instr.text = 'TOC \\o "1-3" \\h \\z \\u'

    fld_sep = OxmlElement("w:fldChar")
    fld_sep.set(qn("w:fldCharType"), "separate")

    fld_end = OxmlElement("w:fldChar")
    fld_end.set(qn("w:fldCharType"), "end")

    run._r.append(fld_begin)
    run._r.append(instr)
    run._r.append(fld_sep)
    run._r.append(fld_end)


def _add_hyperlink(paragraph, url: str, text: str) -> None:
    part = paragraph.part
    r_id = part.relate_to(url, RELATIONSHIP_TYPE.HYPERLINK, is_external=True)

    hyperlink = OxmlElement("w:hyperlink")
    hyperlink.set(qn("r:id"), r_id)

    new_run = OxmlElement("w:r")
    rpr = OxmlElement("w:rPr")
    color = OxmlElement("w:color")
    color.set(qn("w:val"), "2563EB")
    u = OxmlElement("w:u")
    u.set(qn("w:val"), "single")
    rpr.append(color)
    rpr.append(u)
    new_run.append(rpr)

    t = OxmlElement("w:t")
    t.text = text
    new_run.append(t)
    hyperlink.append(new_run)
    paragraph._p.append(hyperlink)


def _resolve_local_image(src: str) -> Path | None:
    if not src:
        return None
    if src.startswith("file://"):
        parsed = urlparse(src)
        path_str = unquote(parsed.path)
        if len(path_str) > 2 and path_str[0] == "/" and path_str[2] == ":":
            path_str = path_str[1:]
        p = Path(path_str)
        return p if p.exists() else None
    p = Path(src)
    return p if p.exists() else None


class DocxExporter:
    """Exports a CompiledNotebook to an editable Microsoft Word (.docx) document."""

    def export(
        self,
        compiled: CompiledNotebook,
        output_path: Path,
        *,
        include_cover: bool = True,
        include_toc: bool = True,
        page_breaks: bool = True,
    ) -> Path:
        output_path = Path(output_path)
        output_path.parent.mkdir(parents=True, exist_ok=True)

        opts = compiled.style_options
        doc = Document()
        normal_style = doc.styles["Normal"]
        normal_style.font.name = opts.font_family or "Vazirmatn"
        normal_style.font.size = Pt(opts.font_size_pt or 11)

        # Configure Header & Footer
        section = doc.sections[0]
        if opts.header_text or compiled.title:
            hp = section.header.paragraphs[0]
            hp.text = opts.header_text or compiled.title
            hp.alignment = WD_ALIGN_PARAGRAPH.CENTER
            for r in hp.runs:
                r.font.size = Pt(9)
                r.font.color.rgb = RGBColor(100, 116, 139)

        fp = section.footer.paragraphs[0]
        fp.alignment = WD_ALIGN_PARAGRAPH.CENTER
        if opts.footer_text:
            fr = fp.add_run(f"{opts.footer_text}   |   ")
            fr.font.size = Pt(9)
            fr.font.color.rgb = RGBColor(100, 116, 139)
        if opts.include_page_numbers:
            r_pg = fp.add_run()
            r_pg.font.size = Pt(9)
            fld_begin = OxmlElement("w:fldChar")
            fld_begin.set(qn("w:fldCharType"), "begin")
            instr = OxmlElement("w:instrText")
            instr.set(qn("xml:space"), "preserve")
            instr.text = "PAGE"
            fld_end = OxmlElement("w:fldChar")
            fld_end.set(qn("w:fldCharType"), "end")
            r_pg._r.append(fld_begin)
            r_pg._r.append(instr)
            r_pg._r.append(fld_end)

        doc_is_rtl = compiled.direction == "rtl"

        if include_cover:
            if compiled.subject:
                sub_p = doc.add_paragraph(compiled.subject)
                sub_p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            title_p = doc.add_heading(compiled.title, level=0)
            title_p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            if compiled.author:
                auth_p = doc.add_paragraph(compiled.author)
                auth_p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            credit_p = doc.add_paragraph()
            credit_p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            r_cr = credit_p.add_run("Generated by SmartNote — Created by ")
            r_cr.font.size = Pt(9.5)
            r_cr.font.color.rgb = RGBColor(100, 116, 139)
            _add_hyperlink(credit_p, "https://github.com/Tahagho82/SmartNote", "MTahagho")
            doc.add_page_break()

        if include_toc:
            toc_title = "فهرست مطالب" if doc_is_rtl else "Table of Contents"
            _add_word_toc_field(doc, toc_title, doc_is_rtl)
            for entry in compiled.toc_entries:
                indent = "    " * max(0, entry.level - 1)
                tp = doc.add_paragraph(f"{indent}{entry.label}")
                _set_paragraph_rtl(tp, doc_is_rtl or _has_rtl_text(entry.label))
            doc.add_page_break()

        for idx, ch in enumerate(compiled.chapters):
            if page_breaks and idx > 0:
                doc.add_page_break()
            ch_rtl = ch.direction == "rtl" or (ch.direction == "auto" and _has_rtl_text(ch.title))
            h = doc.add_heading(f"{ch.chapter_number}. {ch.title}", level=1)
            _set_paragraph_rtl(h, ch_rtl)

            soup = BeautifulSoup(ch.html, "html.parser")
            self._render_children(doc, soup, default_rtl=(ch.direction == "rtl"))

        doc.save(str(output_path))
        logger.info("Exported DOCX to %s", output_path)
        return output_path

    def _render_children(self, doc: Document, container: Tag, default_rtl: bool = False) -> None:
        for child in container.children:
            if isinstance(child, NavigableString):
                txt = str(child).strip()
                if txt:
                    p = doc.add_paragraph(txt)
                    _set_paragraph_rtl(p, default_rtl or _has_rtl_text(txt))
                continue

            if not isinstance(child, Tag):
                continue

            name = child.name.lower()

            if name in ("h1", "h2", "h3", "h4"):
                level = min(4, int(name[1]) + 1)
                txt = child.get_text(" ", strip=True)
                if txt:
                    h = doc.add_heading(txt, level=level)
                    is_rtl = child.get("dir") == "rtl" or (child.get("dir") != "ltr" and (default_rtl or _has_rtl_text(txt)))
                    _set_paragraph_rtl(h, is_rtl)

            elif name == "p":
                p = doc.add_paragraph()
                raw_txt = child.get_text()
                is_rtl = child.get("dir") == "rtl" or (child.get("dir") != "ltr" and (default_rtl or _has_rtl_text(raw_txt)))
                _set_paragraph_rtl(p, is_rtl)
                self._render_inline(p, child, default_rtl=is_rtl)

            elif name == "blockquote":
                p = doc.add_paragraph()
                raw_txt = child.get_text()
                is_rtl = child.get("dir") == "rtl" or (default_rtl or _has_rtl_text(raw_txt))
                _set_paragraph_rtl(p, is_rtl)
                p.paragraph_format.left_indent = Inches(0.4)
                self._render_inline(p, child, default_rtl=is_rtl, italic=True)

            elif name == "pre":
                code_text = child.get_text()
                p = doc.add_paragraph()
                _set_paragraph_rtl(p, False)
                p.paragraph_format.left_indent = Inches(0.25)
                pPr = p._p.get_or_add_pPr()
                shd = parse_xml(f'<w:shd {nsdecls("w")} w:fill="F1F5F9"/>')
                pPr.append(shd)
                r = p.add_run(code_text)
                r.font.name = "Consolas"
                r.font.size = Pt(9.5)

            elif name in ("ul", "ol"):
                self._render_list(doc, child, ordered=(name == "ol"), level=0, default_rtl=default_rtl)

            elif name == "table":
                self._render_table(doc, child, default_rtl=default_rtl)

            elif name == "figure":
                self._render_figure(doc, child)

            elif name == "img":
                self._insert_image(doc, child)

            elif name == "div" and (child.get("data-type") == "math-block" or "equation-row" in (child.get("class") or [])):
                self._render_math_block(doc, child)

            elif name == "div" and child.get("data-type") == "callout":
                ctype = child.get("data-callout-type") or "exam"
                labels = {
                    "exam": ("نکته امتحانی / Exam Tip", "FFFBEB"),
                    "definition": ("تعریف / Definition", "EFF6FF"),
                    "example": ("مثال حل‌شده / Worked Example", "F0FDF4"),
                    "warning": ("هشدار / Warning", "FEF2F2"),
                }
                title_lbl, fill_hex = labels.get(ctype, ("نکته", "F8FAFC"))
                p_hdr = doc.add_paragraph()
                _set_paragraph_rtl(p_hdr, default_rtl or _has_rtl_text(title_lbl))
                pPr = p_hdr._p.get_or_add_pPr()
                pPr.append(parse_xml(f'<w:shd {nsdecls("w")} w:fill="{fill_hex}"/>'))
                r_hdr = p_hdr.add_run(title_lbl)
                r_hdr.bold = True
                r_hdr.font.size = Pt(10.5)
                body_txt = child.get_text(" ", strip=True)
                p_body = doc.add_paragraph()
                _set_paragraph_rtl(p_body, default_rtl or _has_rtl_text(body_txt))
                pPr_b = p_body._p.get_or_add_pPr()
                pPr_b.append(parse_xml(f'<w:shd {nsdecls("w")} w:fill="{fill_hex}"/>'))
                self._render_inline(p_body, child, default_rtl=default_rtl or _has_rtl_text(body_txt))

            elif name == "div" and child.get("data-type") == "code-output":
                p_lbl = doc.add_paragraph()
                _set_paragraph_rtl(p_lbl, False)
                r_lbl = p_lbl.add_run("▶ Output:")
                r_lbl.bold = True
                r_lbl.font.size = Pt(9)
                r_lbl.font.color.rgb = RGBColor(5, 150, 105)
                p = doc.add_paragraph()
                _set_paragraph_rtl(p, False)
                p.paragraph_format.left_indent = Inches(0.25)
                pPr = p._p.get_or_add_pPr()
                pPr.append(parse_xml(f'<w:shd {nsdecls("w")} w:fill="F0FDF4"/>'))
                r = p.add_run(child.get_text())
                r.font.name = "Consolas"
                r.font.size = Pt(9)

            elif name == "div" and child.get("data-type") == "mermaid-block":
                code_text = (child.get("data-code") or child.get_text() or "").strip()
                p_lbl = doc.add_paragraph("Mermaid Diagram:")
                for r in p_lbl.runs:
                    r.bold = True
                    r.font.size = Pt(9.5)
                p = doc.add_paragraph()
                _set_paragraph_rtl(p, False)
                pPr = p._p.get_or_add_pPr()
                shd = parse_xml(f'<w:shd {nsdecls("w")} w:fill="F8FAFC"/>')
                pPr.append(shd)
                r = p.add_run(code_text)
                r.font.name = "Consolas"
                r.font.size = Pt(9)

            elif name == "hr":
                p = doc.add_paragraph("―" * 30)
                p.alignment = WD_ALIGN_PARAGRAPH.CENTER

            else:
                self._render_children(doc, child, default_rtl=default_rtl)

    def _render_inline(
        self,
        paragraph,
        node: Tag,
        *,
        default_rtl: bool = False,
        bold: bool = False,
        italic: bool = False,
        underline: bool = False,
        strike: bool = False,
        code: bool = False,
    ) -> None:
        for child in node.children:
            if isinstance(child, NavigableString):
                txt = str(child)
                if not txt:
                    continue
                r = paragraph.add_run(txt)
                r.bold = bold
                r.italic = italic
                r.underline = underline
                r.font.strike = strike
                if code:
                    r.font.name = "Consolas"
                    r.font.size = Pt(9.5)
                _set_run_rtl(r, default_rtl and _has_rtl_text(txt))
                continue

            if not isinstance(child, Tag):
                continue

            name = child.name.lower()
            if name == "br":
                paragraph.add_run().add_break()
            elif name in ("strong", "b"):
                self._render_inline(paragraph, child, default_rtl=default_rtl, bold=True, italic=italic, underline=underline, strike=strike, code=code)
            elif name in ("em", "i"):
                self._render_inline(paragraph, child, default_rtl=default_rtl, bold=bold, italic=True, underline=underline, strike=strike, code=code)
            elif name == "u":
                self._render_inline(paragraph, child, default_rtl=default_rtl, bold=bold, italic=italic, underline=True, strike=strike, code=code)
            elif name in ("s", "del"):
                self._render_inline(paragraph, child, default_rtl=default_rtl, bold=bold, italic=italic, underline=underline, strike=True, code=code)
            elif name == "code":
                self._render_inline(paragraph, child, default_rtl=False, bold=bold, italic=italic, underline=underline, strike=strike, code=True)
            elif name == "a":
                href = (child.get("href") or "").strip()
                txt = child.get_text() or href
                if href.startswith(("http://", "https://", "mailto:")):
                    _add_hyperlink(paragraph, href, txt)
                else:
                    paragraph.add_run(txt)
            elif name == "span" and child.get("data-type") == "math-inline":
                latex = child.get("data-latex") or child.get_text()
                omml = latex_to_omml_element(latex, display_mode=False)
                if omml is not None:
                    paragraph._p.append(omml)
                else:
                    r = paragraph.add_run(f" {latex} ")
                    r.font.name = "Cambria Math"
            else:
                self._render_inline(paragraph, child, default_rtl=default_rtl, bold=bold, italic=italic, underline=underline, strike=strike, code=code)

    def _render_list(self, doc: Document, list_tag: Tag, *, ordered: bool, level: int, default_rtl: bool) -> None:
        style_name = "List Number" if ordered else "List Bullet"
        for li in list_tag.find_all("li", recursive=False):
            p = doc.add_paragraph(style=style_name)
            if level > 0:
                p.paragraph_format.left_indent = Inches(0.25 * (level + 1))
            raw_txt = li.get_text()
            is_rtl = li.get("dir") == "rtl" or (default_rtl or _has_rtl_text(raw_txt))
            _set_paragraph_rtl(p, is_rtl)

            # Render inline parts of <li>, then recurse nested <ul>/<ol>
            for child in li.children:
                if isinstance(child, Tag) and child.name.lower() in ("ul", "ol"):
                    continue
                if isinstance(child, NavigableString):
                    txt = str(child)
                    if txt.strip():
                        r = p.add_run(txt)
                        _set_run_rtl(r, is_rtl and _has_rtl_text(txt))
                elif isinstance(child, Tag):
                    if child.name.lower() == "p":
                        self._render_inline(p, child, default_rtl=is_rtl)
                    else:
                        temp_wrap = BeautifulSoup(f"<span>{child}</span>", "html.parser").find("span")
                        if temp_wrap:
                            self._render_inline(p, temp_wrap, default_rtl=is_rtl)

            for nested in li.find_all(["ul", "ol"], recursive=False):
                self._render_list(doc, nested, ordered=(nested.name.lower() == "ol"), level=level + 1, default_rtl=default_rtl)

    def _render_table(self, doc: Document, table_tag: Tag, *, default_rtl: bool) -> None:
        rows = table_tag.find_all("tr")
        if not rows:
            return
        max_cols = max(len(r.find_all(["th", "td"])) for r in rows)
        if max_cols == 0:
            return
        tbl = doc.add_table(rows=len(rows), cols=max_cols)
        tbl.style = "Table Grid"
        for r_idx, tr in enumerate(rows):
            cells = tr.find_all(["th", "td"])
            for c_idx, cell_tag in enumerate(cells):
                cell = tbl.cell(r_idx, c_idx)
                cell.text = ""
                p = cell.paragraphs[0]
                txt = cell_tag.get_text(" ", strip=True)
                is_rtl = default_rtl or _has_rtl_text(txt)
                _set_paragraph_rtl(p, is_rtl)
                self._render_inline(p, cell_tag, default_rtl=is_rtl, bold=(cell_tag.name.lower() == "th"))

    def _render_figure(self, doc: Document, figure_tag: Tag) -> None:
        img = figure_tag.find("img")
        if img:
            self._insert_image(doc, img)
        cap = figure_tag.find("figcaption")
        if cap and cap.get_text(strip=True):
            p = doc.add_paragraph(cap.get_text(strip=True))
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            for r in p.runs:
                r.italic = True
                r.font.size = Pt(9.5)
                r.font.color.rgb = RGBColor(100, 116, 139)

    def _insert_image(self, doc: Document, img_tag: Tag) -> None:
        src = (img_tag.get("src") or "").strip()
        local = _resolve_local_image(src)
        if local:
            p = doc.add_paragraph()
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            run = p.add_run()
            run.add_picture(str(local), width=Inches(5.2))
        else:
            orig = img_tag.get("data-original-src") or src
            p = doc.add_paragraph(f"[Image unavailable: {orig}]")
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER

    def _render_math_block(self, doc: Document, tag: Tag) -> None:
        math_div = tag if tag.get("data-type") == "math-block" else tag.find(attrs={"data-type": "math-block"})
        num_span = tag.find(class_="equation-number")
        eq_num = num_span.get_text(strip=True) if num_span else ""
        latex = (math_div.get("data-latex") if math_div else "") or tag.get_text(strip=True)

        p = doc.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        omml = latex_to_omml_element(latex, display_mode=True)
        if omml is not None:
            p._p.append(omml)
        else:
            r = p.add_run(latex)
            r.font.name = "Cambria Math"
        if eq_num:
            p.add_run(f"   {eq_num}")
