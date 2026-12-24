#!/usr/bin/env python3
# Copyright 2026 Anthropic, PBC
# Copyright 2026 Learning Commons
# SPDX-License-Identifier: Apache-2.0

"""Render lesson JSON -> an editable .docx (the teacher-editable deliverable).

Same input schema and block vocabulary as render_lesson_html.py; consumes the same
expand_document() / theme / alias / callout-kind helpers from lesson_common, so the two
formats stay in sync by construction. Styling follows the same visual design principles:
minimal color, icon-prefixed callouts (no fill), B+W-safe.

Usage:
    python render_lesson_docx.py lesson.json -o unterrichtsplanung.docx
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from xml.sax.saxutils import escape as xml_escape, quoteattr

sys.path.insert(0, str(Path(__file__).resolve().parent))
from lesson_common import (  # noqa: E402
    Theme, CALLOUT_KINDS, FILL_IN_CHARS, btype as _btype,
    resolve_callout_kind, answer_profile, build_header, expand_document,
    md_tokens, workspace_height, label_text, label_sep, table_row_height, preamble_blocks,
    coerce_headers, coerce_rows, kompetenz_citation, resolve_niveau_kind, resolve_herkunft,
    split_abbildungen, resolve_abbildung_path, abbildung_missing_marker, ABB_HEIGHT_RATIO,
    render_with_abbildungen, footer_text, ki_anzeige, resolve_lesetext, resolve_aufgabengitter,
    resolve_foto,
    LESETEXT_MARKER, LESETEXT_NUMMER, LESETEXT_RAND,
    split_fractions, lineatur_kind, is_quer, table_shares,
    cell_items, cell_blank, table_zwischenzeilen,
)
from visuals import (  # noqa: E402
    VISUAL_TYPES, INK, build_drawing, lineatur_drawing, error_marker, clean, plain,
)

try:
    from docx import Document
    from docx.shared import Pt, RGBColor, Inches, Mm
    from docx.enum.text import WD_TAB_ALIGNMENT, WD_BREAK
    from docx.enum.section import WD_ORIENT
    from docx.enum.table import WD_ROW_HEIGHT_RULE
    from docx.oxml.ns import qn
    from docx.oxml import OxmlElement, parse_xml
    from docx.text.paragraph import Paragraph
except ImportError:  # pragma: no cover
    print("error: python-docx is required — pip install \"python-docx==1.1.2\"",
          file=sys.stderr)
    sys.exit(1)


# ---- styles ------------------------------------------------------------------

def _hex_rgb(hex_str: str) -> RGBColor:
    h = hex_str.lstrip("#")
    if len(h) in (3, 4):  # expand short hex (#1a7 -> #11aa77); HEX in lesson_common accepts 3-8 chars
        h = "".join(c * 2 for c in h[:3])
    h = (h + "000000")[:6]
    return RGBColor(int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16))


def setup_styles(doc, theme: Theme):
    body = float(theme.raw.get("body_size", 10.5))
    s = doc.styles
    s["Normal"].font.name = "Helvetica"
    s["Normal"].font.size = Pt(body)
    # Pin Normal to the html stylesheet's 8pt-after; otherwise Word's template
    # default of 10pt-after leaks into every plain paragraph.
    s["Normal"].paragraph_format.space_before = Pt(0)
    s["Normal"].paragraph_format.space_after = Pt(8)
    for name, size, bold, color, before, after in [
        ("LC Eyebrow", 9, True, theme.safe("primary"), 0, 2),
        ("LC Title", float(theme.raw.get("title_size", 22)), True, theme.safe("text"), 2, 2),
        ("LC Meta", 9, False, theme.safe("muted"), 0, 12),
        ("LC H1", 14, True, theme.safe("text"), 18, 8),
        ("LC H2", 12, True, theme.safe("primary"), 12, 4),
        ("LC H3", body, True, theme.safe("text"), 8, 4),
        ("LC Instr", body, False, theme.safe("text"), 4, 6),
        ("LC Muted", 8.5, False, theme.safe("muted"), 4, 0),
        ("LC Spacer", 2, False, theme.safe("muted"), 4, 0),
    ]:
        st = s.add_style(name, 1)  # 1 = WD_STYLE_TYPE.PARAGRAPH
        st.base_style = s["Normal"]
        st.font.size = Pt(size)
        st.font.bold = bold
        st.font.color.rgb = _hex_rgb(color)
        st.paragraph_format.space_before = Pt(before)
        st.paragraph_format.space_after = Pt(after)
    s["LC Eyebrow"].font.all_caps = True
    # A heading never strands at the foot of a page (html twin: page-break-after:avoid).
    s["LC H2"].paragraph_format.keep_with_next = True
    s["LC H3"].paragraph_format.keep_with_next = True
    # The structural paragraph dropped after every table-rendered block (callout,
    # cards, workspace, table) — OOXML wants a paragraph between consecutive
    # tables. Exact 2pt line height keeps it from reading as a blank line.
    s["LC Spacer"].paragraph_format.line_spacing = Pt(2)


# ---- inline runs -------------------------------------------------------------

_W_NS = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
_M_NS = "http://schemas.openxmlformats.org/officeDocument/2006/math"
_MC_NS = "http://schemas.openxmlformats.org/markup-compatibility/2006"


def _math_run(text: str, bold: bool, size) -> str:
    props = "<w:b/>" if bold else ""
    if size:
        props += f'<w:sz w:val="{int(round(size * 2))}"/>'
    return (f'<m:r><m:rPr><m:sty m:val="{"b" if bold else "p"}"/></m:rPr>'
            '<w:rPr><w:rFonts w:ascii="Cambria Math" w:hAnsi="Cambria Math"/>'
            f'{props}</w:rPr><m:t xml:space="preserve">{xml_escape(text)}</m:t></m:r>')


def add_fraction(para, num: str, den: str, bold=False, size=None):
    """Append a native, editable Office math fraction. An empty part is a box to fill in."""
    num_xml, den_xml = (_math_run(v or "\u25a1", bold, size) for v in (num, den))
    para._p.append(parse_xml(
        f'<m:oMath xmlns:m="{_M_NS}" xmlns:w="{_W_NS}"><m:f>'
        f'<m:num>{num_xml}</m:num><m:den>{den_xml}</m:den></m:f></m:oMath>'))


def add_rich(para, text, bold=False, size=None) -> list:
    """Plain text (no markdown) in which fraction tokens become math. Returns the text
    runs so callers can format them; without a token this is exactly add_run(text)."""
    runs = []
    for kind, part in split_fractions(text) or [("text", "")]:
        if kind == "text":
            runs.append(para.add_run(part))
        else:
            add_fraction(para, *part, bold=bold, size=size)
    return runs


def add_md(para, text, bold=False, italic=False, size=None):
    """Add mini-markdown text to a paragraph as runs."""
    for t, attrs in md_tokens(text):
        if attrs.get("break"):
            para.add_run().add_break()
            continue
        for kind, part in split_fractions(t):
            if kind == "frac":
                add_fraction(para, *part, bold=bold or attrs.get("bold", False), size=size)
                continue
            r = para.add_run(part)
            r.bold = bold or attrs.get("bold", False)
            r.italic = italic or attrs.get("italic", False)


def add_md_abb(para, text, abbildungen, theme, bold=False, italic=False):
    """add_md(), but first resolving any ⟦ABB:datei⟧ tokens in `text` into inline
    picture runs via the shared render_with_abbildungen()/split_abbildungen() helpers,
    when the carrying block supplies an `abbildungen` array. Markdown-rendered text
    runs (through add_md, unchanged) and image runs (through _add_abbildung_run)
    compose in the token's exact position — this is the general-block counterpart of
    add_verbatim(), which stays the no-markdown path reserved for kompetenzbezug's
    quoted competence text.

    Identical to add_md(text) when `abbildungen` is falsy, so every block that carries
    no `abbildungen` (every block in today's goldens) renders byte-identically."""
    if not abbildungen:
        add_md(para, text, bold=bold, italic=italic)
        return
    render_with_abbildungen(
        text, abbildungen,
        lambda part: add_md(para, part, bold=bold, italic=italic),
        lambda meta: _add_abbildung_run(para, meta, theme),
    )


def add_verbatim(para, text, abbildungen=None, theme=None):
    """Add text to a paragraph with NO markdown parsing and no reflow — real newlines
    become line breaks, nothing else is interpreted. Used for kompetenzbezug's quoted
    competence text, which must reproduce the published wording exactly (a literal '*'
    in a legal citation must never be read as a bold marker).

    `abbildungen`, if given, resolves ⟦ABB:datei⟧ tokens in `text` to inline embedded
    images at their exact sentence position via split_abbildungen() — the helper shared
    with render_lesson_html.py, so the two formats can never disagree about run order.
    Text on either side of an image is added through this same no-parsing loop, so it
    never leaves the paragraph the image sits in and never touches add_md()."""
    for kind, part in split_abbildungen(text, abbildungen):
        if kind == "text":
            lines = str(part).split("\n")
            for i, line in enumerate(lines):
                if i:
                    para.add_run().add_break()
                if line:
                    para.add_run(line)
        else:
            _add_abbildung_run(para, part, theme)


def _add_abbildung_run(para, meta, theme):
    """Embed one inline formula image as a run in `para` (run.add_picture), or — if the
    referenced file is absent (data pipeline not finished, partial install) or fails to
    load — a visible '[Abbildung fehlt: ...]' run. Never raises."""
    path = resolve_abbildung_path((meta or {}).get("pfad", ""))
    if not path.is_file():
        para.add_run(abbildung_missing_marker(meta))
        return
    body_size = float(getattr(theme, "raw", {}).get("body_size", 10.5)) if theme else 10.5
    run = para.add_run()
    try:
        run.add_picture(str(path), height=Pt(body_size * ABB_HEIGHT_RATIO))
    except Exception:
        para.add_run(abbildung_missing_marker(meta))


# Word expects the children of these elements in exactly this order (ISO 29500, wml.xsd).
# LibreOffice does not mind, Word may ignore a misplaced one or call the file damaged.
_BORDER_ORDER = "top left start bottom right end insideH insideV tl2br tr2bl"
_CHILD_ORDER = {tag: {name: i for i, name in enumerate(names.split())} for tag, names in {
    "pPr": "pStyle keepNext keepLines pageBreakBefore framePr widowControl numPr "
           "suppressLineNumbers pBdr shd tabs suppressAutoHyphens kinsoku wordWrap overflowPunct "
           "topLinePunct autoSpaceDE autoSpaceDN bidi adjustRightInd snapToGrid spacing ind "
           "contextualSpacing mirrorIndents suppressOverlap jc textDirection textAlignment "
           "textboxTightWrap outlineLvl divId cnfStyle rPr sectPr pPrChange",
    "rPr": "rStyle rFonts b bCs i iCs caps smallCaps strike dstrike outline shadow emboss imprint "
           "noProof snapToGrid vanish webHidden color spacing w kern position sz szCs highlight u "
           "effect bdr shd fitText vertAlign rtl cs em lang eastAsianLayout specVanish oMath",
    "tblPr": "tblStyle tblpPr tblOverlap bidiVisual tblStyleRowBandSize tblStyleColBandSize tblW "
             "jc tblCellSpacing tblInd tblBorders shd tblLayout tblCellMar tblLook tblCaption "
             "tblDescription",
    "tcPr": "cnfStyle tcW gridSpan hMerge vMerge tcBorders shd noWrap tcMar textDirection "
            "tcFitText vAlign hideMark",
    "tblBorders": _BORDER_ORDER, "tcBorders": _BORDER_ORDER, "pBdr": "top left bottom right",
    "tblCellMar": _BORDER_ORDER, "tcMar": _BORDER_ORDER,
}.items()}


def _schema_order(doc):
    """Sort property elements into schema order, in the body, styles, headers and footers."""
    roots = [doc.element, doc.styles.element]
    roots += [rel.target_part.element for rel in doc.part.rels.values()
              if rel.reltype.endswith(("/header", "/footer"))]
    for root in roots:
        for tag, order in _CHILD_ORDER.items():
            for el in root.iter(qn(f"w:{tag}")):
                kids = list(el)
                ranked = sorted(kids, key=lambda k: order.get(k.tag.split("}")[-1], 99))
                if ranked != kids:
                    el[:] = ranked
    for zoom in doc.settings.element.iter(qn("w:zoom")):  # python-docx's template lacks it
        if zoom.get(qn("w:percent")) is None:
            zoom.set(qn("w:percent"), "100")


# ---- table primitives --------------------------------------------------------

def _set_borders(tbl, color="CBD2D8", sides=("top", "bottom", "left", "right",
                                             "insideH", "insideV")):
    pr = tbl._tbl.tblPr
    borders = pr.find(qn("w:tblBorders"))
    if borders is None:
        borders = OxmlElement("w:tblBorders")
        pr.append(borders)
    for side in sides:
        el = OxmlElement(f"w:{side}")
        el.set(qn("w:val"), "single")
        el.set(qn("w:sz"), "6")
        el.set(qn("w:color"), color)
        borders.append(el)


def _set_cell_margins(tbl, vertical=100, horizontal=120):
    """Internal cell padding (twips; 100 twips = 5pt). Word's default top/bottom is 0,
    which makes cell text sit flush against the top border in most viewers."""
    pr = tbl._tbl.tblPr
    mar = OxmlElement("w:tblCellMar")
    for side, val in (("top", vertical), ("bottom", vertical),
                      ("left", horizontal), ("right", horizontal)):
        el = OxmlElement(f"w:{side}")
        el.set(qn("w:w"), str(val))
        el.set(qn("w:type"), "dxa")
        mar.append(el)
    pr.append(mar)


def _cant_split(tbl):
    """Mark every row as non-splitting so a table (callout, card row, data row) never
    breaks across a page boundary mid-row."""
    for row in tbl.rows:
        trpr = row._tr.get_or_add_trPr()
        trpr.append(OxmlElement("w:cantSplit"))


def _shade_cell(cell, fill="F6F8F9"):
    pr = cell._tc.get_or_add_tcPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:fill"), fill)
    pr.append(shd)


def _shade_run(run, fill="F0F4F2"):
    """Character-level shading (w:shd on rPr) — the docx analog of a CSS chip
    background, used for uebergreifende_themen_tag's inline tag row."""
    rpr = run._r.get_or_add_rPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:fill"), fill)
    rpr.append(shd)


def _list_number_abstract_id(doc) -> str | None:
    """Return the abstractNumId that the built-in 'List Number' style binds to."""
    try:
        # _Cell has no .styles; resolve via the part (cell.part is the DocumentPart).
        styles = doc.styles if hasattr(doc, "styles") else doc.part.document.styles
        st = styles["List Number"].element
        nid = st.find(qn("w:pPr")).find(qn("w:numPr")).find(qn("w:numId")).get(qn("w:val"))
        for n in doc.part.numbering_part.element.findall(qn("w:num")):
            if n.get(qn("w:numId")) == nid:
                return n.find(qn("w:abstractNumId")).get(qn("w:val"))
    except (AttributeError, KeyError):
        pass
    return None


def _restart_numbering(doc, paras: list):
    """Give an ordered list its own numId so it restarts at 1 instead of continuing
    the previous one (python-docx's built-in 'List Number' style shares one numId
    document-wide). Stamps EVERY paragraph in the list."""
    abstract_id = _list_number_abstract_id(doc)
    if abstract_id is None:
        return
    numbering = doc.part.numbering_part.element
    nums = numbering.findall(qn("w:num"))
    new_id = max(int(n.get(qn("w:numId"))) for n in nums) + 1
    new = OxmlElement("w:num")
    new.set(qn("w:numId"), str(new_id))
    abst = OxmlElement("w:abstractNumId")
    abst.set(qn("w:val"), abstract_id)
    new.append(abst)
    ovr = OxmlElement("w:lvlOverride")
    ovr.set(qn("w:ilvl"), "0")
    start = OxmlElement("w:startOverride")
    start.set(qn("w:val"), "1")
    ovr.append(start)
    new.append(ovr)
    numbering.append(new)
    for p in paras:
        npr = p._p.get_or_add_pPr().get_or_add_numPr()
        npr.get_or_add_ilvl().val = 0
        npr.get_or_add_numId().val = new_id


def _keep_with_next(para):
    para.paragraph_format.keep_with_next = True
    para.paragraph_format.keep_together = True


def _box(doc, theme: Theme):
    """A 1x1 bordered table used for callouts."""
    t = _add_table(doc, 1, 1, theme)
    t.autofit = True
    _set_borders(t, color=theme.safe("border").lstrip("#"),
                 sides=("top", "bottom", "left", "right"))
    _set_cell_margins(t)
    _cant_split(t)
    cell = t.rows[0].cells[0]
    cell.paragraphs[0].text = ""
    return cell


def _add_table(doc, rows, cols, theme: Theme):
    """A table as wide as the text around it. python-docx makes a table inside a cell as wide as
    that cell with its padding, so its right edge, and the text there, was cut off."""
    tbl = doc.add_table(rows=rows, cols=cols)
    if hasattr(doc, "_tc"):
        for col in tbl.columns:
            col.width = Pt(theme.avail / cols)
            for cell in col.cells:
                cell.width = Pt(theme.avail / cols)
    return tbl


def _content_width(doc) -> float:
    """Usable text width in inches (page width minus margins)."""
    s = doc.sections[0]
    return (s.page_width - s.left_margin - s.right_margin) / 914400  # EMU per inch


# ---- drawings ----------------------------------------------------------------
# A visual block becomes one inline DrawingML group of native shapes (editable in Word).
# The geometry comes from visuals.py; this only serialises it.

_EMU = 12700  # per point
_DRAWING_NS = " ".join(f'xmlns:{p}="{u}"' for p, u in (
    ("w", _W_NS), ("mc", _MC_NS),
    ("wp", "http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing"),
    ("a", "http://schemas.openxmlformats.org/drawingml/2006/main"),
    ("wpg", "http://schemas.microsoft.com/office/word/2010/wordprocessingGroup"),
    ("wps", "http://schemas.microsoft.com/office/word/2010/wordprocessingShape")))


def _emu(v: float) -> int:
    return int(round(v * _EMU))


def _xfrm(x, y, w, h, flip_v=False) -> str:
    flip = ' flipV="1"' if flip_v else ""
    return (f'<a:xfrm{flip}><a:off x="{_emu(x)}" y="{_emu(y)}"/>'
            f'<a:ext cx="{_emu(w)}" cy="{_emu(h)}"/></a:xfrm>')


def _paint(stroke, width, fill) -> str:
    f = f'<a:solidFill><a:srgbClr val="{fill}"/></a:solidFill>' if fill else "<a:noFill/>"
    ln = (f'<a:ln w="{_emu(width)}"><a:solidFill><a:srgbClr val="{stroke}"/></a:solidFill></a:ln>'
          if stroke else "<a:ln><a:noFill/></a:ln>")
    return f + ln


def _preset(name: str) -> str:
    return f'<a:prstGeom prst="{name}"><a:avLst/></a:prstGeom>'


def _shape(prim: tuple, sid: int) -> str:
    kind = prim[0]
    text = ""
    non_visual = "<wps:cNvSpPr/>"
    body = "<wps:bodyPr/>"
    if kind == "line":
        _, x1, y1, x2, y2, width, color = prim
        non_visual = "<wps:cNvCnPr/>"
        geom = (_xfrm(min(x1, x2), min(y1, y2), abs(x2 - x1), abs(y2 - y1),
                      (x2 - x1) * (y2 - y1) < 0)
                + _preset("line") + _paint(color if width else None, width, None))
    elif kind in ("rect", "ellipse"):
        _, x, y, w, h, stroke, width, fill = prim
        geom = _xfrm(x, y, w, h) + _preset(kind) + _paint(stroke, width, fill)
    elif kind == "polygon":
        _, pts, stroke, width, fill = prim
        x0, y0 = min(p[0] for p in pts), min(p[1] for p in pts)
        w, h = max(p[0] for p in pts) - x0, max(p[1] for p in pts) - y0
        path = "".join(
            f'<a:{op}><a:pt x="{_emu(px - x0)}" y="{_emu(py - y0)}"/></a:{op}>'
            for op, (px, py) in zip(["moveTo"] + ["lnTo"] * (len(pts) - 1), pts))
        geom = (_xfrm(x0, y0, w, h)
                + '<a:custGeom><a:avLst/><a:gdLst/><a:rect l="0" t="0" r="0" b="0"/><a:pathLst>'
                + f'<a:path w="{_emu(w)}" h="{_emu(h)}">{path}<a:close/></a:path>'
                + "</a:pathLst></a:custGeom>" + _paint(stroke, width, fill))
    elif kind == "path":
        _, cmds, stroke, width, fill = prim
        xs = [v for c in cmds for v in c[1::2]]
        ys = [v for c in cmds for v in c[2::2]]
        x0, y0 = min(xs), min(ys)
        w, h = max(xs) - x0, max(ys) - y0
        tags = {"M": "moveTo", "L": "lnTo", "C": "cubicBezTo"}
        path = "".join("<a:close/>" if c[0] == "Z" else f"<a:{tags[c[0]]}>" + "".join(
            f'<a:pt x="{_emu(c[i] - x0)}" y="{_emu(c[i + 1] - y0)}"/>'
            for i in range(1, len(c), 2)) + f"</a:{tags[c[0]]}>" for c in cmds)
        # A zero extent (a straight stroke) is a valid frame but not a valid path size.
        geom = (_xfrm(x0, y0, w, h)
                + '<a:custGeom><a:avLst/><a:gdLst/><a:rect l="0" t="0" r="0" b="0"/><a:pathLst>'
                + f'<a:path w="{max(1, _emu(w))}" h="{max(1, _emu(h))}"'
                + f'{"" if fill else " fill=" + chr(34) + "none" + chr(34)}>{path}</a:path>'
                + "</a:pathLst></a:custGeom>" + _paint(stroke, width, fill).replace(
                    "</a:solidFill></a:ln>", "</a:solidFill><a:round/></a:ln>").replace(
                    "<a:ln w=", '<a:ln cap="rnd" w='))
    else:
        _, x, y, w, h, string, size, bold, *left = prim
        non_visual = '<wps:cNvSpPr txBox="1"/>'
        # A little slack so a substituted font never wraps or clips the label.
        geom = _xfrm(x + 1 if left else x - 3, y, w + 6, h) + _preset("rect") + _paint(None, 0, None)
        half = int(round(size * 2))
        text = ('<wps:txbx><w:txbxContent><w:p><w:pPr>'
                '<w:spacing w:before="0" w:after="0" w:line="240" w:lineRule="auto"/>'
                f'<w:jc w:val="{"left" if left else "center"}"/></w:pPr><w:r><w:rPr>'
                '<w:rFonts w:ascii="Arial" w:hAnsi="Arial" w:cs="Arial"/>'
                + ("<w:b/>" if bold else "")
                + f'<w:color w:val="{INK}"/><w:sz w:val="{half}"/></w:rPr>'
                f'<w:t xml:space="preserve">{xml_escape(clean(string))}</w:t>'
                '</w:r></w:p></w:txbxContent></wps:txbx>')
        body = ('<wps:bodyPr wrap="none" lIns="0" tIns="0" rIns="0" bIns="0" anchor="ctr">'
                '<a:noAutofit/></wps:bodyPr>')
    return (f'<wps:wsp><wps:cNvPr id="{sid}" name="Form {sid}"/>{non_visual}'
            f'<wps:spPr>{geom}</wps:spPr>{text}{body}</wps:wsp>')


def _add_drawing(doc, drawing):
    """Append `drawing` as its own paragraph to a document or table cell."""
    p = doc.add_paragraph()
    # Ids continue after every id already in the part: unique and deterministic.
    first = p.part.next_id
    cx, cy = _emu(drawing.width), _emu(drawing.height)
    # An invisible frame first pins the group's bounds; without it LibreOffice can derive
    # them from a zero-width line and draw a tall grid rotated by 90 degrees.
    frame = ("rect", 0, 0, drawing.width, drawing.height, None, 0, None)
    shapes = "".join(_shape(prim, first + 1 + i)
                     for i, prim in enumerate([frame] + drawing.items))
    alt = quoteattr(drawing.alt)
    run = parse_xml(
        f'<w:r {_DRAWING_NS}><mc:AlternateContent><mc:Choice Requires="wpg"><w:drawing>'
        '<wp:inline distT="0" distB="0" distL="0" distR="0">'
        f'<wp:extent cx="{cx}" cy="{cy}"/>'
        f'<wp:docPr id="{first}" name="Abbildung {first}" descr={alt}/><wp:cNvGraphicFramePr/>'
        '<a:graphic><a:graphicData '
        'uri="http://schemas.microsoft.com/office/word/2010/wordprocessingGroup">'
        '<wpg:wgp><wpg:cNvGrpSpPr/><wpg:grpSpPr><a:xfrm><a:off x="0" y="0"/>'
        f'<a:ext cx="{cx}" cy="{cy}"/><a:chOff x="0" y="0"/><a:chExt cx="{cx}" cy="{cy}"/>'
        f'</a:xfrm></wpg:grpSpPr>{shapes}</wpg:wgp></a:graphicData></a:graphic></wp:inline>'
        '</w:drawing></mc:Choice>'
        f'<mc:Fallback><w:t>{xml_escape(drawing.alt)}</w:t></mc:Fallback>'
        '</mc:AlternateContent></w:r>')
    p._p.append(run)
    return p


# ---- per-block emitters ------------------------------------------------------

def _emit_paragraph(doc, blk, theme):
    add_md_abb(doc.add_paragraph(), blk.get("text", ""), blk.get("abbildungen"), theme)


def _emit_labeled(doc, blk, theme):
    p = doc.add_paragraph()
    lbl = label_text(blk)
    add_md(p, f"{lbl}{label_sep(lbl)} ", bold=True)
    add_md_abb(p, blk.get("text", ""), blk.get("abbildungen"), theme)


def _emit_heading(style):
    def _f(doc, blk, theme):
        add_rich(doc.add_paragraph(style=style), str(blk.get("text", "")), bold=True)
    return _f


def _emit_instructions(doc, blk, theme):
    add_md_abb(doc.add_paragraph(style="LC Instr"), blk.get("text", ""),
               blk.get("abbildungen"), theme)


def _label_para(doc, blk):
    # Hug the block it introduces (html .listlabel: 2pt below).
    lp = doc.add_paragraph()
    add_md(lp, label_text(blk), bold=True)
    lp.paragraph_format.space_before = Pt(2)
    lp.paragraph_format.space_after = Pt(2)
    lp.paragraph_format.keep_with_next = True


def _emit_list(doc, blk, theme, *, checklist=False):
    if blk.get("label"):
        _label_para(doc, blk)
    ordered = bool(blk.get("ordered"))
    style = "List Number" if ordered else "List Bullet"
    paras = []
    for item in blk.get("items", []):
        if checklist:  # the box is the bullet
            p = doc.add_paragraph()
            p.paragraph_format.left_indent = Pt(18)
            p.paragraph_format.first_line_indent = Pt(-18)
            p.paragraph_format.space_after = Pt(3)
            p.add_run("☐  ")
        else:
            p = doc.add_paragraph(style=style)
        add_md_abb(p, item, blk.get("abbildungen"), theme)
        paras.append(p)
    if checklist and paras:
        paras[-1].paragraph_format.space_after = Pt(8)
    if ordered and paras:
        _restart_numbering(doc, paras)


def _emit_callout(doc, blk, theme):
    kind = resolve_callout_kind(blk)
    icon, _ = CALLOUT_KINDS[kind]
    cell = _box(doc, theme)
    lp = cell.paragraphs[0]
    lp.add_run(icon + "  ")
    if blk.get("label"):
        add_md(lp, label_text(blk), bold=True)
    text = blk.get("text") or blk.get("body") or blk.get("content") or ""
    if text:
        add_md_abb(cell.add_paragraph(), text, blk.get("abbildungen"), theme)
    doc.add_paragraph(style="LC Spacer")


def _emit_kompetenzbezug(doc, blk, theme):
    """Legally load-bearing block: the quoted competence text and its legal citation.
    Reuses the callout box (_box) and icon machinery — same visual language as an
    ordinary callout — rather than new OOXML geometry. The quote itself goes through
    add_verbatim(), never add_md(), so it is reproduced exactly: no markdown parsing,
    no reflow, no gender-reforming of the published wording."""
    icon, _ = CALLOUT_KINDS["kompetenz"]
    cell = _box(doc, theme)
    lp = cell.paragraphs[0]
    lp.add_run(icon + "  ")
    lp.add_run("Kompetenzbezug").bold = True
    kid = blk.get("kompetenz_id")
    if kid:
        lp.add_run(f"  {kid}")
    text = blk.get("text", "")
    if text:
        qp = cell.add_paragraph()
        qp.add_run("„")
        add_verbatim(qp, text, blk.get("abbildungen"), theme)
        qp.add_run("“")
    cite = kompetenz_citation(blk.get("quelle"))
    if cite:
        cp = cell.add_paragraph()
        r = cp.add_run(f"Quelle: {cite}")
        r.italic = True
        r.font.size = Pt(8.5)
        r.font.color.rgb = _hex_rgb(theme.safe("muted"))
    doc.add_paragraph(style="LC Spacer")


def _emit_themen_tags(doc, blk, theme):
    """Compact inline chip row for cross-cutting curriculum themes. Closest analog is
    `labeled` (bold label + content) extended with shaded runs standing in for chips —
    docx has no rounded-pill primitive, so a run-level w:shd (_shade_run) is the nearest
    equivalent to the html .tag-chip pill."""
    label = label_text(blk) or "Übergreifende Themen"
    p = doc.add_paragraph()
    add_md(p, f"{label}: ", bold=True)
    themen = blk.get("themen") or []
    for i, th in enumerate(themen):
        r = p.add_run(f" {th} ")
        _shade_run(r)
        if i < len(themen) - 1:
            p.add_run("  ")


def _emit_cards(doc, blk, theme):
    items = blk.get("items", [])
    if not items:
        return
    tbl = _add_table(doc, 1, len(items), theme)
    _set_borders(tbl, color=theme.safe("border").lstrip("#"))
    _set_cell_margins(tbl)
    _cant_split(tbl)
    for i, c in enumerate(items):
        c = c if isinstance(c, dict) else {"title": str(c), "text": ""}
        cell = tbl.rows[0].cells[i]
        add_md(cell.paragraphs[0], c.get("title", ""), bold=True)
        add_md_abb(cell.add_paragraph(), c.get("text", ""), blk.get("abbildungen"), theme)
    doc.add_paragraph(style="LC Spacer")


def _emit_fill_in(doc, blk, theme):
    n = FILL_IN_CHARS.get(str(blk.get("size", "med")).lower(), FILL_IN_CHARS["med"])
    p = doc.add_paragraph()
    if blk.get("label"):
        add_md(p, label_text(blk) + ": ", bold=True)
    p.add_run("_" * n)


def _emit_phase_header(doc, blk, theme):
    p = doc.add_paragraph(style="LC H2")
    p.paragraph_format.keep_with_next = True
    p.paragraph_format.tab_stops.add_tab_stop(Inches(theme.content_width),
                                              WD_TAB_ALIGNMENT.RIGHT)
    add_rich(p, str(blk.get("name", "")), bold=True)
    if blk.get("minutes") is not None:
        r = p.add_run(f"\t{blk['minutes']} min")
        r.font.bold = False
        r.font.color.rgb = _hex_rgb(theme.safe("muted"))


def _emit_group(doc, blk, theme):
    # A prompt or label never strands from the surface below it: text-bearing
    # paragraphs keep with what follows. Spacers do NOT chain — a multi-surface
    # question (two number lines + a box, 400pt+) as one atomic unit forces Word
    # to jump whole questions to fresh pages, stranding half-blank pages.
    before = len(doc.paragraphs) if hasattr(doc, "paragraphs") else None
    blocks = blk.get("blocks", [])
    # A figure must stay with its prompt and writing space even when the prompt is a
    # boxed (table) callout or the paragraph carries no plain text.
    figures = any(_btype(b) in (*VISUAL_TYPES, "table", "fill_table") or lineatur_kind(b)
                  for b in blocks)
    container = doc._body._body if hasattr(doc, "_body") else doc._tc
    old = set(container.iterchildren()) if figures else set()
    head = set()
    for i, b in enumerate(blocks):
        if figures and i == len(blocks) - 1:
            head = set(container.iterchildren()) - old
        emit_block(doc, b, theme)
    if before is not None:
        for p in doc.paragraphs[before:-1]:
            if p.text.strip() or _has_art(p):
                _keep_with_next(p)
    if blocks and _btype(blocks[-1]) in ("table", "fill_table"):
        # A grouped table that ends the group: all of its rows but the last one.
        last = [e for e in container.iterchildren()
                if e not in old and e not in head and e.tag == qn("w:tbl")]
        for row in (r for t in last for r in t.findall(qn("w:tr"))[:-1]):
            for p in row.iter(qn("w:p")):
                _keep_with_next(Paragraph(p, None))
    for element in (e for e in container.iterchildren() if e in head):
        paras = [element] if element.tag == qn("w:p") else element.iter(qn("w:p"))
        for p in paras:
            _keep_with_next(Paragraph(p, None))


def _has_art(para) -> bool:
    """True if the paragraph holds a drawing or a formula, which `.text` cannot see."""
    return any(True for _ in para._p.iter(f"{{{_MC_NS}}}AlternateContent", f"{{{_M_NS}}}oMath"))


def _add_foto(doc, foto: dict):
    p = doc.add_paragraph()
    if not foto["error"]:
        try:
            shape = p.add_run().add_picture(str(foto["path"]), width=Pt(foto["width"]))
        except Exception:  # python-docx raises several types for damaged files
            foto["error"] = f"Bilddatei „{foto['path'].name}“ ist nicht lesbar"
    if foto["error"]:
        p.add_run(error_marker(foto["error"])).bold = True
        return
    shape._inline.docPr.set("descr", foto["alt"])
    p.paragraph_format.keep_with_next = True
    credit = doc.add_paragraph(style="LC Muted")
    add_md(credit, "Foto: " + foto["quelle"])
    for r in credit.runs:
        r.font.size = Pt(7.5)


def _emit_visual(doc, blk, theme):
    if blk.get("label"):
        _label_para(doc, blk)
        doc.paragraphs[-1].paragraph_format.keep_with_next = True
    if blk.get("type") == "foto":
        _add_foto(doc, resolve_foto(blk, theme.avail))
        return
    drawing = build_drawing(blk, theme.avail)
    if drawing.error:
        doc.add_paragraph().add_run(error_marker(drawing.error)).bold = True
    else:
        _add_drawing(doc, drawing)


def _emit_workspace(doc, blk, theme, *, labeled=False):
    kind = lineatur_kind(blk)
    if labeled and blk.get("label"):
        _label_para(doc, blk)
        if kind in ("karo", "volksschule"):
            doc.paragraphs[-1].paragraph_format.keep_with_next = True
    h = workspace_height(blk, theme)
    if kind in ("karo", "volksschule"):
        _add_drawing(doc, lineatur_drawing(kind, theme.avail, h, theme.school_year))
        return
    if kind == "linien" or blk.get("ruled", theme.ruled_default):
        # Ruled handwriting lines: one bottom-bordered table row per line — the
        # same border mechanism the number lines use. Paragraph borders (pBdr)
        # never rendered reliably in Word: property-order sensitive, and
        # adjacent identically-bordered paragraphs merge into one box.
        gap = float(theme.answer_gap)
        n = max(2, int(round(h / gap)))
        tbl = _add_table(doc, n, 1, theme)
        tbl.autofit = False
        _cant_split(tbl)
        for row in tbl.rows:
            row.height = Pt(gap)
            row.height_rule = WD_ROW_HEIGHT_RULE.AT_LEAST
            _cell_borders(row.cells[0], ["bottom"], color="8A9299", sz="6")
        if h <= 620:  # what fits one page stays on one page
            for row in tbl.rows[:-1]:
                _keep_with_next(row.cells[0].paragraphs[0])
    else:
        tbl = _add_table(doc, 1, 1, theme)
        tbl.rows[0].height = Pt(h)
        tbl.rows[0].height_rule = WD_ROW_HEIGHT_RULE.AT_LEAST
        _set_borders(tbl, color="FFFFFF")
    doc.add_paragraph(style="LC Spacer")


def _emit_page_break(doc, blk, theme):
    if hasattr(doc, "_tc"):
        doc.add_paragraph().add_run().add_break(WD_BREAK.PAGE)
        return
    # Only a marker: _place_page_breaks() hands the break on to what follows.
    doc.add_paragraph(style="LC Spacer").paragraph_format.page_break_before = True


def _place_page_breaks(doc):
    """Attach every page break to the paragraph after it. In a paragraph of its own it no longer
    fits on a full page, moves to the next one and leaves that page blank. Before a table the tiny
    marker stays: a table cannot carry a break itself."""
    for p in doc.paragraphs:
        marker = p._p
        if marker.style != "LCSpacer" or not p.paragraph_format.page_break_before:
            continue
        before, after = marker.getprevious(), marker.getnext()
        if after.tag in (qn("w:p"), qn("w:tbl")) and before.tag == qn("w:p") \
                and before.style == "LCSpacer":
            before.getparent().remove(before)  # the spacer below a table has the same problem
        if after.tag == qn("w:p"):
            Paragraph(after, None).paragraph_format.page_break_before = True
        if after.tag != qn("w:tbl"):
            marker.getparent().remove(marker)


_KOMPAKT_PT = 8.5


def _fix_columns(tbl, shares):
    """Fixed column widths. Word follows the cell widths and LibreOffice the grid, so set both."""
    grid = tbl._tbl.tblGrid.findall(qn("w:gridCol"))
    total = sum(int(g.get(qn("w:w"))) for g in grid)
    widths = [round(total * s) for s in shares]
    widths[-1] += total - sum(widths)
    tbl.autofit = False
    width = tbl._tbl.tblPr.find(qn("w:tblW"))
    if width is None:
        width = OxmlElement("w:tblW")
        tbl._tbl.tblPr.append(width)
    width.set(qn("w:type"), "dxa")
    width.set(qn("w:w"), str(total))
    for g, w in zip(grid, widths):
        g.set(qn("w:w"), str(w))
    for row in tbl._tbl.tr_lst:
        for tc, w in zip(row.tc_lst, widths):
            cell_width = tc.get_or_add_tcPr().get_or_add_tcW()
            cell_width.set(qn("w:type"), "dxa")
            cell_width.set(qn("w:w"), str(w))


def _shrink_text(tbl):
    """Type size and spacing of a dense table (`kompakt`)."""
    for p in tbl._tbl.iter(qn("w:p")):
        para = Paragraph(p, None)
        para.paragraph_format.space_after = Pt(0)
        para.paragraph_format.line_spacing = 1.0
        for run in para.runs:
            run.font.size = Pt(_KOMPAKT_PT)
        if p.style == "ListBullet":  # the bullet follows the paragraph mark
            mark = OxmlElement("w:rPr")
            size = OxmlElement("w:sz")
            size.set(qn("w:val"), str(round(_KOMPAKT_PT * 2)))
            mark.append(size)
            p.pPr.append(mark)
        for math_run in p.iter(f"{{{_M_NS}}}r"):
            size = OxmlElement("w:sz")
            size.set(qn("w:val"), str(round(_KOMPAKT_PT * 2)))
            math_run.find(qn("w:rPr")).append(size)


def _list_cell(cell, items, blk, theme):
    """Real bullets in a table cell, so that Enter in Word starts the next one."""
    for n, item in enumerate(items):
        p = cell.paragraphs[0] if n == 0 else cell.add_paragraph()
        p.style = cell.part.document.styles["List Bullet"]
        p.paragraph_format.left_indent = Pt(9)
        p.paragraph_format.first_line_indent = Pt(-9)
        p.paragraph_format.space_after = Pt(2)
        add_md_abb(p, item, blk.get("abbildungen"), theme)


def _span_row(tr, ncols):
    """Turn a row into one shaded cell over all columns."""
    first, *others = tr._tr.tc_lst
    widths = [tc.tcPr.find(qn("w:tcW")) for tc in tr._tr.tc_lst]
    total = sum(int(w.get(qn("w:w"))) for w in widths)
    for tc in others:
        tr._tr.remove(tc)
    widths[0].set(qn("w:w"), str(total))
    if ncols > 1:
        first.get_or_add_tcPr().get_or_add_gridSpan().val = ncols
    _shade_cell(tr.cells[0], "E9EEF1")


def _keep_rows(tbl, zwischen, n_head):
    """The rows that must not end a page: a Zwischenzeile, and the header with the first row, so
    that a heading before the table keeps two rows with it."""
    trs = tbl._tbl.tr_lst
    keep = {n_head + i for i in zwischen} | set(range(n_head + 1))
    for i in keep:
        if i < len(trs) - 1:
            for p in trs[i].iter(qn("w:p")):
                Paragraph(p, None).paragraph_format.keep_with_next = True


def _emit_table(doc, blk, theme):
    headers = coerce_headers(blk.get("headers"))
    rows = coerce_rows(blk.get("rows"))
    ncols = max(len(headers), max((len(r) for r in rows), default=1), 1)
    tbl = _add_table(doc, 0, ncols, theme)
    _set_borders(tbl, color=theme.safe("border").lstrip("#"))
    kompakt = bool(blk.get("kompakt"))
    _set_cell_margins(tbl, *((40, 70) if kompakt else ()))
    if headers:
        hr = tbl.add_row()
        hr._tr.get_or_add_trPr().append(OxmlElement("w:tblHeader"))
        for i, h in enumerate(headers):
            _shade_cell(hr.cells[i])
            add_md(hr.cells[i].paragraphs[0], str(h).rstrip(": "), bold=True)
    large = blk.get("display") == "large"
    zwischen = table_zwischenzeilen(blk, rows)
    for n, r in enumerate(rows):
        tr = tbl.add_row()
        if n in zwischen:
            add_md_abb(tr.cells[0].paragraphs[0], str(r[0]) if r else "", blk.get("abbildungen"), theme)
            continue
        lists = {i: cell_items(c) for i, c in enumerate(r) if isinstance(c, list)}
        for i, items in lists.items():
            _list_cell(tr.cells[i], items, blk, theme)
        r = ["•" if lists.get(i) else "" if i in lists else c for i, c in enumerate(r)]
        cells = [str(r[i]) if i < len(r) else "" for i in range(ncols)]
        # Underscore runs are write-in blanks, not text.
        cells = ["" if c.strip().strip("_") == "" and "_" in c else c for c in cells]
        full_blank = not any(c.strip() for c in cells)
        for i, v in enumerate(cells):
            if lists.get(i):
                continue
            p = tr.cells[i].paragraphs[0]
            add_md_abb(p, v, blk.get("abbildungen"), theme,
                       bold=(large and v.strip() != "")
                       or (not headers and i == 0 and v.strip() != ""))
            if large:
                from docx.enum.text import WD_ALIGN_PARAGRAPH
                p.alignment = WD_ALIGN_PARAGRAPH.CENTER
                for run in p.runs:
                    run.font.size = Pt(18)
                for math_run in p._p.iter(f"{{{_M_NS}}}r"):
                    size = OxmlElement("w:sz")
                    size.set(qn("w:val"), "36")
                    math_run.find(qn("w:rPr")).append(size)
        # An empty cell of a dense table is no writing space, unless a height is asked for.
        if any(not c.strip() for c in cells) and not (
                kompakt and not (blk.get("empty_row_height_pt") or blk.get("row_height_pt"))):
            tr.height = Pt(table_row_height(blk, theme, full_blank=full_blank))
            tr.height_rule = WD_ROW_HEIGHT_RULE.AT_LEAST
    shares = table_shares(blk, ncols)
    if shares:
        _fix_columns(tbl, shares)
    for i in zwischen:
        _span_row(tbl.rows[i + bool(headers)], ncols)
    if kompakt:
        _shrink_text(tbl)
    if shares or zwischen:
        _keep_rows(tbl, zwischen, int(bool(headers)))
    _cant_split(tbl)
    if blk.get("unterzeile"):
        p = doc.add_paragraph(style="LC Muted")
        for run in add_rich(p, str(blk["unterzeile"]), size=Pt(8)):
            run.font.size = Pt(8)
    doc.add_paragraph(style="LC Spacer")


def _emit_columns(doc, blk, theme):
    tbl = _add_table(doc, 1, 2, theme)
    _set_borders(tbl, color="FFFFFF")
    # A side-by-side comparison is one visual unit — never let Word split the row
    # across a page boundary (a number line half on each page is unreadable).
    _cant_split(tbl)
    with theme.narrowed(theme.avail / 2 - 12):
        for side, cell in (("left", tbl.rows[0].cells[0]), ("right", tbl.rows[0].cells[1])):
            for b in blk.get(side, []):
                emit_block(cell, b, theme)


def _emit_niveau_spalte(doc, blk, theme):
    """Differentiation tiers side by side (unter/auf/über), one table cell per tier — same
    N-panel structure as _emit_columns, generalized from a fixed left/right pair to however
    many tiers `niveaus` carries, plus a label+titel head per cell. A colored left border
    (docx analog of the html .niveau-unter/-auf/-ueber accent) marks the tier; the label
    text itself carries the distinction in B+W print. Nested tier blocks render through the
    normal emit_block() dispatch into the cell, so official curriculum blocks (e.g.
    kompetenzbezug) keep their own visual treatment inside a tier."""
    niveaus = blk.get("niveaus") or []
    if not niveaus:
        return
    tbl = _add_table(doc, 1, len(niveaus), theme)
    _set_borders(tbl, color=theme.safe("border").lstrip("#"))
    _set_cell_margins(tbl)
    # The row may split: three full tiers rarely fit the rest of a page, and an unsplittable
    # row would leave that rest blank.
    for cell, n in zip(tbl.rows[0].cells, niveaus):
        disp, _slug, color = resolve_niveau_kind(n.get("label"))
        _cell_borders(cell, ["left"], color=color.lstrip("#"), sz="24")
        lp = cell.paragraphs[0]
        r = lp.add_run(disp.upper())
        r.bold = True
        r.font.size = Pt(8)
        r.font.color.rgb = _hex_rgb(theme.safe("muted"))
        if n.get("titel"):
            tp = cell.add_paragraph()
            for r in add_rich(tp, str(n["titel"]), bold=True):
                r.bold = True
        with theme.narrowed(theme.avail / len(niveaus) - 17):
            for b in n.get("blocks", []):
                emit_block(cell, b, theme)
    doc.add_paragraph(style="LC Spacer")


def _emit_herkunftsblock(doc, blk, theme):
    """Origin-marking wrapper: visually distinguishes verbatim official-RIS content
    from teacher-supplied `docs/` material (plan §6.6). Reuses the callout box; a
    colored left border (same mechanism as niveau_spalte's tier accents) is a second,
    color-based signal on top of the icon + label text that already carries the
    distinction in B+W print. The official branch's citation reuses kompetenz_citation()
    — the one legal citation format the project ships, never a second invented one."""
    amtlich, label, icon, _slug, accent = resolve_herkunft(blk)
    cell = _box(doc, theme)
    _cell_borders(cell, ["left"], color=accent.lstrip("#"), sz="24")
    lp = cell.paragraphs[0]
    lp.add_run(icon + "  ")
    lp.add_run(label).bold = True
    with theme.narrowed(theme.avail - 17):
        for b in blk.get("blocks", []):
            emit_block(cell, b, theme)
    foot = ""
    if amtlich:
        cite = kompetenz_citation(blk.get("quelle"))
        if cite:
            foot = f"Quelle: {cite}"
    else:
        hinweis = blk.get("quelle_hinweis")
        if hinweis:
            foot = f"Herkunft: {hinweis}"
    if foot:
        cp = cell.add_paragraph()
        r = cp.add_run(foot)
        r.italic = True
        r.font.size = Pt(8.5)
        r.font.color.rgb = _hex_rgb(theme.safe("muted"))
    doc.add_paragraph(style="LC Spacer")


def _emit_ki_einsatz(doc, blk, theme):
    """Per-task AI-use rule (KI-Strategie, Perspektive 6): icon + bold label + rule text,
    then the permitted steps as bullets. Plain paragraphs rather than a callout box — it
    sits next to every task and must not outweigh the task itself. Never more permissive
    than written: resolve_ki_einsatz() maps anything missing or unknown to "ohne KI"."""
    ki = ki_anzeige(blk, theme.student_doc)
    p = doc.add_paragraph()
    if ki["icon"]:
        p.add_run(ki["icon"] + "  ")
    p.add_run(f"{ki['label']}: ").bold = True
    add_md(p, ki["text"])
    for s in ki["schritte"]:
        add_md(doc.add_paragraph(style="List Bullet"), s)
    if ki["hinweis"]:
        add_md(doc.add_paragraph(), ki["hinweis"])
    if ki["doku"]:
        r = doc.add_paragraph().add_run(ki["doku"])
        r.italic = True
        r.font.size = Pt(8.5)
        r.font.color.rgb = _hex_rgb(theme.safe("muted"))


def _emit_aufgabengitter(doc, blk, theme):
    """Many short exercises in columns, as ordinary editable text."""
    items, cols, size, row_h = resolve_aufgabengitter(blk, theme)
    if not items:
        return
    tbl = _add_table(doc, -(-len(items) // cols), cols, theme)
    tbl.autofit = False
    _cant_split(tbl)
    for i, item in enumerate(items):
        cell = tbl.rows[i // cols].cells[i % cols]
        p = cell.paragraphs[0]
        p.paragraph_format.space_after = Pt(0)
        add_md(p, item, size=size)
        for r in p.runs:
            r.font.size = Pt(size)
    for row in tbl.rows:
        row.height, row.height_rule = Pt(row_h), WD_ROW_HEIGHT_RULE.AT_LEAST
        for cell in row.cells:
            cell.width = Pt(theme.avail / cols)
    doc.add_paragraph(style="LC Spacer")


def _emit_lesetext(doc, blk, theme):
    """Reading text: one table row per paragraph, so its number and note space stay beside it."""
    lt = resolve_lesetext(blk, theme)
    if not lt["absaetze"]:
        doc.add_paragraph().add_run(LESETEXT_MARKER).bold = True
        return
    size, muted = lt["size"], _hex_rgb(theme.safe("muted"))
    if lt["titel"]:
        p = doc.add_paragraph()
        p.paragraph_format.keep_with_next = True
        for r in add_rich(p, lt["titel"], bold=True, size=size * 1.15):
            r.bold = True
            r.font.size = Pt(size * 1.15)
    widths = ([LESETEXT_NUMMER] if lt["nummern"] else []) + [0.0] \
        + ([LESETEXT_RAND] if lt["rand"] else [])
    text_col = 1 if lt["nummern"] else 0
    widths[text_col] = max(120.0, theme.avail - sum(widths))
    tbl = doc.add_table(rows=len(lt["absaetze"]), cols=len(widths))
    tbl.autofit = False
    _cant_split(tbl)
    for col, width in zip(tbl.columns, widths):
        col.width = Pt(width)
    for i, row in enumerate(tbl.rows):
        for cell, width in zip(row.cells, widths):
            cell.width = Pt(width)
        if lt["rand"]:
            _cell_borders(row.cells[-1], ["left"], color="9AA2A9", sz="6")
            if i == 0:
                r = row.cells[-1].paragraphs[0].add_run("Notizen")
                r.font.size, r.font.color.rgb = Pt(9), muted
        if lt["nummern"]:
            p = row.cells[0].paragraphs[0]
            p.paragraph_format.line_spacing = lt["leading"] / 1.15
            r = p.add_run(str(i + 1))
            r.bold, r.font.size, r.font.color.rgb = True, Pt(size), muted
        p = row.cells[text_col].paragraphs[0]
        # Relative to the font's own line height (about 1.15 em), so formulas are not clipped.
        p.paragraph_format.line_spacing = lt["leading"] / 1.15
        add_md(p, lt["absaetze"][i], size=size)
        for r in p.runs:
            r.font.size = Pt(size)
    if lt["fuss"]:
        r = doc.add_paragraph().add_run(lt["fuss"])
        r.font.size, r.font.color.rgb = Pt(8.5), muted
    else:
        doc.add_paragraph(style="LC Spacer")


def _emit_source_card(doc, blk, theme):
    head = " · ".join(str(blk.get(k))
                      for k in ("title", "author", "date", "origin") if blk.get(k))
    _emit_callout(doc, {"kind": "student-task", "label": head,
                        "text": blk.get("excerpt") or blk.get("text") or "",
                        "abbildungen": blk.get("abbildungen")}, theme)


def _emit_fill_table(doc, blk, theme):
    headers = coerce_headers(blk.get("headers"))
    try:
        cols = max(1, len(headers) or int(blk.get("cols") or 2))
    except (TypeError, ValueError):
        cols = 2
    cols = min(cols, 12)
    rows_val = blk.get("rows")
    if isinstance(rows_val, list):
        # Mixed rows: a non-empty list renders its cells (a worked example);
        # an empty list [] renders a blank write-in row.
        rows = []
        for r in coerce_rows(rows_val[:50]):
            cells = r[:cols]
            rows.append(cells + [""] * (cols - len(cells)))
    else:
        try:
            n = int(blk.get("blank_rows") or rows_val or 3)
        except (TypeError, ValueError):
            n = 3
        rows = [[""] * cols for _ in range(min(max(1, n), 50))]
    fwd = {"headers": headers, "rows": rows}
    for k in ("row_height_pt", "empty_row_height_pt", "abbildungen"):
        if blk.get(k):
            fwd[k] = blk[k]
    _emit_table(doc, fwd, theme)


def _cell_borders(cell, sides, color="3A4046", sz="12"):
    """Per-cell borders (the table-level helper paints every cell the same)."""
    pr = cell._tc.get_or_add_tcPr()
    borders = pr.find(qn("w:tcBorders"))
    if borders is None:
        borders = OxmlElement("w:tcBorders")
        pr.append(borders)
    for side in sides:
        el = OxmlElement(f"w:{side}")
        el.set(qn("w:val"), "single")
        el.set(qn("w:sz"), sz)
        el.set(qn("w:color"), color)
        borders.append(el)


# Adding a block type or text field? Render it in render_lesson_html.py in the
# same commit — the html and docx renderers must emit the same text.
_EMITTERS = {
    "paragraph": _emit_paragraph,
    "labeled": _emit_labeled,
    "h2": _emit_heading("LC H2"),
    "h3": _emit_heading("LC H3"),
    "instructions": _emit_instructions,
    "list": _emit_list,
    "checklist": lambda d, b, t: _emit_list(d, b, t, checklist=True),
    "callout": _emit_callout,
    "cards": _emit_cards,
    "fill_in": _emit_fill_in,
    "phase_header": _emit_phase_header,
    "group": _emit_group,
    "workspace": _emit_workspace,
    "labeled_box": lambda d, b, t: _emit_workspace(d, b, t, labeled=True),
    "page_break": _emit_page_break,
    "table": _emit_table,
    "columns": _emit_columns,
    "source_card": _emit_source_card,
    "fill_table": _emit_fill_table,
    **{kind: _emit_visual for kind in VISUAL_TYPES},
    "kompetenzbezug": _emit_kompetenzbezug,
    "uebergreifende_themen_tag": _emit_themen_tags,
    "niveau_spalte": _emit_niveau_spalte,
    "herkunftsblock": _emit_herkunftsblock,
    "ki_einsatz": _emit_ki_einsatz,
    "lesetext": _emit_lesetext,
    "aufgabengitter": _emit_aufgabengitter,
}


def emit_block(doc, blk: dict, theme: Theme):
    fn = _EMITTERS.get(_btype(blk))
    if fn is not None:
        return fn(doc, blk, theme)
    if blk.get("text"):
        add_md_abb(doc.add_paragraph(), blk["text"], blk.get("abbildungen"), theme)
    elif blk.get("items"):
        for item in blk["items"]:
            add_md_abb(doc.add_paragraph(style="List Bullet"), item,
                       blk.get("abbildungen"), theme)


def _page_footer(doc, note: str, theme: Theme):
    """Note and page number in the real page footer: on every sheet of a copied worksheet, and
    never the one line that spills onto an extra page."""
    section = doc.sections[0]
    section.footer_distance = Inches(0.3)
    p = section.footer.paragraphs[0]
    p.style = doc.styles["LC Muted"]
    p.paragraph_format.space_before = Pt(0)
    for stop in list(p.paragraph_format.tab_stops):
        stop.clear()
    p.paragraph_format.tab_stops.add_tab_stop(Inches(theme.content_width),
                                              WD_TAB_ALIGNMENT.RIGHT)
    add_rich(p, note)
    p.add_run("\tSeite ")
    for i, name in enumerate(("PAGE", "NUMPAGES")):
        if i:
            p.add_run(" von ")
        field = OxmlElement("w:fldSimple")
        field.set(qn("w:instr"), name)
        run = OxmlElement("w:r")
        text = OxmlElement("w:t")
        text.text = "1"
        run.append(text)
        field.append(run)
        p._p.append(field)


# ---- document assembly -------------------------------------------------------

def render(data: dict, out_path: str) -> int:
    data = expand_document(data, data.get("audience", "teacher"))
    theme = Theme(data.get("theme"))
    (theme.answer_height, theme.answer_gap,
     theme.answer_row, theme.ruled_default) = answer_profile(data)
    theme.set_audience(data)

    doc = Document()
    for s in doc.sections:
        s.page_width, s.page_height = Mm(210), Mm(297)  # A4; python-docx defaults to US Letter
        if is_quer(data):
            s.orientation = WD_ORIENT.LANDSCAPE
            s.page_width, s.page_height = s.page_height, s.page_width
        s.left_margin = s.right_margin = Inches(0.7)
        s.top_margin = s.bottom_margin = Inches(0.6)
    theme.content_width = _content_width(doc)
    theme.avail = theme.content_width * 72
    setup_styles(doc, theme)

    hdr = build_header(data)
    def header_line(text, style, bold=False):
        p = doc.add_paragraph(style=style)
        if str(text):
            add_rich(p, str(text), bold=bold)

    if hdr["eyebrow"]:
        header_line(hdr["eyebrow"], "LC Eyebrow", bold=True)
    header_line(hdr["title"], "LC Title", bold=True)
    if hdr["meta"]:
        header_line(hdr["meta"], "LC Meta")
    if hdr["name_line"]:
        p = doc.add_paragraph()
        add_md(p, hdr["name_line"])
        for r in p.runs:
            r.font.size = Pt(10.5)  # sized to fit one line whatever the worksheet's type size
        p.paragraph_format.space_after = Pt(16)

    for blk in preamble_blocks(data):
        emit_block(doc, blk, theme)

    for section in data.get("sections", []):
        heading = str(section.get("heading") or "").rstrip(": ")
        if heading:
            h1 = doc.add_paragraph(style="LC H1")
            h1.paragraph_format.keep_with_next = True
            add_rich(h1, heading, bold=True)
        for blk in section.get("blocks", []):
            emit_block(doc, blk, theme)

    if is_quer(data):  # a table over several pages: name and page number on each of them
        doc.core_properties.title = plain(str(data.get("title") or "")).replace("**", "")
        doc.core_properties.author = ""
        for lang in doc.styles.element.iter(qn("w:lang")):  # or Word marks every German word as wrong
            lang.set(qn("w:val"), "de-AT")
        for table in doc.tables:  # an introduction stays with its table
            before = table._tbl.getprevious()
            if before is not None and before.tag == qn("w:p"):
                before.get_or_add_pPr().get_or_add_keepNext()
    if theme.student_doc:
        _page_footer(doc, footer_text(data), theme)
    else:
        if is_quer(data):
            _page_footer(doc, str(data.get("title") or ""), theme)
        add_rich(doc.add_paragraph(style="LC Muted"), footer_text(data))

    _place_page_breaks(doc)
    _schema_order(doc)
    doc.save(out_path)
    # Post-expansion count, so multi-document sources report accurately.
    return len(data.get("sections", []))


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("input", help="lesson JSON file")
    ap.add_argument("-o", "--output", default="unterrichtsplanung.docx")
    args = ap.parse_args()
    data = json.loads(Path(args.input).read_text(encoding="utf-8"))
    render(data, args.output)
    print(f"wrote {args.output}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
