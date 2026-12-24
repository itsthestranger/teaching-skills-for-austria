"""Layout faults seen in real documents: text cut off at a column edge, blank pages."""
from __future__ import annotations

import re
import sys
from pathlib import Path

import pytest

pytest.importorskip("docx", reason="python-docx is optional")
from docx import Document  # noqa: E402
from docx.oxml.ns import qn  # noqa: E402

SCRIPTS = Path(__file__).resolve().parents[1] / "plugin/skills/at-unterrichtsplanung/scripts"
sys.path.insert(0, str(SCRIPTS))

import render_lesson_docx as D  # noqa: E402
import render_lesson_html as H  # noqa: E402

KID = "AT.LP23.PRIM.M.OPERATIONEN.SCH1.01"
TEXT = {"type": "paragraph", "text": "Text"}
TABLE = {"type": "table", "headers": ["a", "b"], "rows": [["1", "2"]]}
BREAK = {"type": "page_break"}


def source(*blocks, audience="teacher", **section):
    return {"title": "Titel", "audience": audience, "grade": "1. Schulstufe",
            "sections": [{"heading": "", "blocks": list(blocks), **section}]}


def docx(tmp_path, data):
    path = tmp_path / "x.docx"
    D.render(data, str(path))
    return Document(str(path))


# --- competence IDs in narrow columns -------------------------------------------

def words(el):
    return "".join(t.text for t in el.iter(qn("w:t")))


def three_levels():
    quote = {"type": "kompetenzbezug", "kompetenz_id": KID, "text": "Wortlaut", "quelle": {}}
    official = {"type": "herkunftsblock", "amtlich": True, "blocks": [
        {"type": "labeled", "label": f"Stützung ({KID})", "text": "Zahlen bis 10"}, TABLE]}
    drill = {"type": "aufgabengitter", "items": ["1 + 1 =", "1 + 2 ="], "spalten": 2}
    blocks = [quote, official, {"type": "cards", "items": ["a", "b"]}, TABLE, drill,
              {"type": "workspace", "ruled": True, "height_pt": 60}]
    return source({"type": "niveau_spalte", "niveaus": [
        {"label": n, "titel": n, "blocks": blocks} for n in ("unter", "auf", "über")]},
        {"type": "table", "headers": ["ID", "b", "c"], "rows": [[KID, "x", KID]]})


def test_tables_in_a_cell_do_not_reach_over_its_edge(tmp_path):
    body = docx(tmp_path, three_levels()).element.body
    nested = [t for tc in body.iter(qn("w:tc")) for t in tc.findall(qn("w:tbl"))]
    assert len(nested) == 3 * 7
    for table in nested:
        cell = table.getparent()
        room = int(cell.tcPr.find(qn("w:tcW")).get(qn("w:w"))) - 240  # padding of 120 on each side
        assert sum(int(g.get(qn("w:w"))) for g in table.tblGrid) <= room
        for row in table.tr_lst:
            assert sum(int(tc.tcPr.find(qn("w:tcW")).get(qn("w:w"))) for tc in row.tc_lst) <= room


def test_word_keeps_the_exact_competence_id(tmp_path):
    body = docx(tmp_path, three_levels()).element.body
    assert sum(words(p).count(KID) for p in body.iter(qn("w:p"))) == 8


def test_html_breaks_the_competence_id_without_changing_the_copied_text():
    html = H.render(three_levels())
    page = html.split("</style>")[1]
    assert page.count(KID.replace(".", ".<wbr>")) == 8 and KID not in page
    assert page.replace("<wbr>", "").count(KID) == 8
    assert not re.search("[\u00ad\u200b-\u200d\u2060\ufeff]|&shy;|&#", page)
    # The ID moves below the word "Kompetenzbezug" when the box is too narrow for both.
    assert ".co.kompetenz>.co-label{flex-wrap:wrap}" in html


def test_html_breaks_the_ids_of_every_curriculum():
    assert H.md("(AT.AHS27.SEK1.M.ZAHLEN.K1.01)") == "(" + "AT.AHS27.SEK1.M.ZAHLEN.K1.01".replace(".", ".<wbr>") + ")"


# --- page breaks ----------------------------------------------------------------

def broken(el):
    return el.tag == qn("w:p") and el.pPr is not None and el.pPr.find(qn("w:pageBreakBefore")) is not None


@pytest.mark.parametrize("before", [TEXT, TABLE], ids=["text", "table"])
@pytest.mark.parametrize("after", [
    TEXT, {"type": "h2", "text": "Text"}, {"type": "number_line", "min": 0, "max": 10}],
    ids=["paragraph", "heading", "picture"])
def test_page_break_belongs_to_what_follows(tmp_path, before, after):
    """An own paragraph for the break moves to the next page if the page before is full."""
    body = docx(tmp_path, source(before, BREAK, after)).element.body
    assert not list(body.iter(qn("w:br")))
    at = [el for el in body if broken(el)]
    assert len(at) == 1 and (words(at[0]) or list(at[0].iter(qn("w:drawing"))))
    previous = at[0].getprevious()  # nothing empty in between, not even the spacer of the table
    assert previous.tag == qn("w:tbl") or words(previous) == "Text"


@pytest.mark.parametrize("after", [TABLE, {"type": "callout", "kind": "student-task", "text": "x"}])
def test_page_break_before_a_table_sits_in_the_tiny_spacer(tmp_path, after):
    body = docx(tmp_path, source(TABLE, BREAK, after)).element.body
    (at,) = [el for el in body if broken(el)]
    assert at.style == "LCSpacer"
    assert at.getprevious().tag == at.getnext().tag == qn("w:tbl")


def test_page_break_before_the_heading_of_the_next_section(tmp_path):
    data = source(TEXT, BREAK)
    data["sections"].append({"heading": "Zeig, was du kannst", "blocks": [TEXT]})
    (at,) = [p for p in docx(tmp_path, data).paragraphs if p.paragraph_format.page_break_before]
    assert at.text == "Zeig, was du kannst"
    assert H.render(data).count('<hr class="pagebreak">') == 1


@pytest.mark.parametrize("audience", ["teacher", "student"])
@pytest.mark.parametrize("blocks, breaks", [
    ([TEXT, BREAK, BREAK, TEXT], 1), ([TEXT, BREAK], 0), ([TABLE, BREAK, BREAK], 0),
    ([TEXT, BREAK, TEXT, BREAK, TEXT], 2)], ids=["double", "last", "double last", "two"])
def test_page_break_without_anything_after_it_is_dropped(tmp_path, blocks, breaks, audience):
    data = source(*blocks, audience=audience)
    body = docx(tmp_path, data).element.body
    assert sum(map(broken, body)) == breaks and not list(body.iter(qn("w:br")))
    html = H.render(data)
    assert html.count('<hr class="pagebreak">') == breaks
    assert ".pagebreak{page-break-before:always" in html


def test_page_break_at_the_end_of_a_group(tmp_path):
    group = {"type": "group", "blocks": [TEXT, BREAK]}
    doc = docx(tmp_path, source(group, group, audience="student"))
    assert [p.paragraph_format.page_break_before for p in doc.paragraphs if p.text == "Text"] == [None, True]
    assert sum(map(broken, doc.element.body)) == 1
