"""LaTeX -> MathML -> Word OMML converter for native editable Word equations."""

from __future__ import annotations

import logging
from typing import Optional

from latex2mathml.converter import convert as latex_to_mathml
from lxml import etree

logger = logging.getLogger("smartnote.export.omml")

MATH_NS = "http://schemas.openxmlformats.org/officeDocument/2006/math"
WORD_NS = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"

_M = f"{{{MATH_NS}}}"
_W = f"{{{WORD_NS}}}"


def _make_m_run(text: str) -> etree._Element:
    r = etree.Element(f"{_M}r")
    rpr = etree.SubElement(r, f"{_W}rPr")
    fonts = etree.SubElement(rpr, f"{_W}rFonts")
    fonts.set(f"{_W}ascii", "Cambria Math")
    fonts.set(f"{_W}hAnsi", "Cambria Math")
    t = etree.SubElement(r, f"{_M}t")
    t.text = text
    return r


def _convert_mathml_node(node: etree._Element) -> list[etree._Element]:
    tag = etree.QName(node).localname

    if tag in ("math", "mrow", "mstyle", "mpadded", "mphantom", "semantics"):
        out: list[etree._Element] = []
        for child in node:
            if etree.QName(child).localname == "annotation":
                continue
            out.extend(_convert_mathml_node(child))
        return out

    if tag in ("mi", "mn", "mo", "mtext", "ms"):
        txt = "".join(node.itertext())
        return [_make_m_run(txt)] if txt else []

    if tag == "mfrac":
        children = list(node)
        if len(children) >= 2:
            f = etree.Element(f"{_M}f")
            num = etree.SubElement(f, f"{_M}num")
            den = etree.SubElement(f, f"{_M}den")
            for el in _convert_mathml_node(children[0]):
                num.append(el)
            for el in _convert_mathml_node(children[1]):
                den.append(el)
            return [f]

    if tag == "msqrt":
        rad = etree.Element(f"{_M}rad")
        rad_pr = etree.SubElement(rad, f"{_M}radPr")
        deg_hide = etree.SubElement(rad_pr, f"{_M}degHide")
        deg_hide.set(f"{_M}val", "1")
        etree.SubElement(rad, f"{_M}deg")
        e = etree.SubElement(rad, f"{_M}e")
        for child in node:
            for el in _convert_mathml_node(child):
                e.append(el)
        return [rad]

    if tag == "mroot":
        children = list(node)
        if len(children) >= 2:
            rad = etree.Element(f"{_M}rad")
            deg = etree.SubElement(rad, f"{_M}deg")
            e = etree.SubElement(rad, f"{_M}e")
            for el in _convert_mathml_node(children[1]):
                deg.append(el)
            for el in _convert_mathml_node(children[0]):
                e.append(el)
            return [rad]

    if tag == "msup":
        children = list(node)
        if len(children) >= 2:
            ssup = etree.Element(f"{_M}sSup")
            e = etree.SubElement(ssup, f"{_M}e")
            sup = etree.SubElement(ssup, f"{_M}sup")
            for el in _convert_mathml_node(children[0]):
                e.append(el)
            for el in _convert_mathml_node(children[1]):
                sup.append(el)
            return [ssup]

    if tag == "msub":
        children = list(node)
        if len(children) >= 2:
            ssub = etree.Element(f"{_M}sSub")
            e = etree.SubElement(ssub, f"{_M}e")
            sub = etree.SubElement(ssub, f"{_M}sub")
            for el in _convert_mathml_node(children[0]):
                e.append(el)
            for el in _convert_mathml_node(children[1]):
                sub.append(el)
            return [ssub]

    if tag == "msubsup":
        children = list(node)
        if len(children) >= 3:
            ssubsup = etree.Element(f"{_M}sSubSup")
            e = etree.SubElement(ssubsup, f"{_M}e")
            sub = etree.SubElement(ssubsup, f"{_M}sub")
            sup = etree.SubElement(ssubsup, f"{_M}sup")
            for el in _convert_mathml_node(children[0]):
                e.append(el)
            for el in _convert_mathml_node(children[1]):
                sub.append(el)
            for el in _convert_mathml_node(children[2]):
                sup.append(el)
            return [ssubsup]

    if tag == "mfenced":
        d = etree.Element(f"{_M}d")
        dpr = etree.SubElement(d, f"{_M}dPr")
        beg = etree.SubElement(dpr, f"{_M}begChr")
        beg.set(f"{_M}val", node.get("open", "("))
        end = etree.SubElement(dpr, f"{_M}endChr")
        end.set(f"{_M}val", node.get("close", ")"))
        e = etree.SubElement(d, f"{_M}e")
        for child in node:
            for el in _convert_mathml_node(child):
                e.append(el)
        return [d]

    if tag == "mtable":
        m = etree.Element(f"{_M}m")
        for row in node:
            if etree.QName(row).localname != "mtr":
                continue
            mr = etree.SubElement(m, f"{_M}mr")
            for cell in row:
                e = etree.SubElement(mr, f"{_M}e")
                for el in _convert_mathml_node(cell):
                    e.append(el)
        return [m]

    # Fallback: flatten children or text
    out_fb: list[etree._Element] = []
    for child in node:
        out_fb.extend(_convert_mathml_node(child))
    if not out_fb:
        txt = "".join(node.itertext())
        if txt:
            out_fb.append(_make_m_run(txt))
    return out_fb


def latex_to_omml_element(latex: str, display_mode: bool = False) -> Optional[etree._Element]:
    """Convert a LaTeX expression into an <m:oMath> or <m:oMathPara> XML element."""
    try:
        mathml_str = latex_to_mathml(latex)
        root = etree.fromstring(mathml_str.encode("utf-8"))
        omath = etree.Element(f"{_M}oMath", nsmap={"m": MATH_NS, "w": WORD_NS})
        for el in _convert_mathml_node(root):
            omath.append(el)
        if display_mode:
            para = etree.Element(f"{_M}oMathPara", nsmap={"m": MATH_NS, "w": WORD_NS})
            para.append(omath)
            return para
        return omath
    except Exception as exc:
        logger.debug("OMML conversion fallback for %r: %s", latex, exc)
        return None
