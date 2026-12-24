"""Landscape pages and tables with set column widths, for dense tables such as a year plan."""
from __future__ import annotations

import importlib.util
import sys
import zipfile
from pathlib import Path

import pytest

pytest.importorskip("docx", reason="python-docx is optional")
from docx import Document  # noqa: E402
from docx.enum.section import WD_ORIENT  # noqa: E402
from docx.oxml.ns import qn  # noqa: E402

SCRIPTS = Path(__file__).resolve().parents[1] / "plugin/skills/at-unterrichtsplanung/scripts"
sys.path.insert(0, str(SCRIPTS))

import render_lesson_docx as D  # noqa: E402
import render_lesson_html as H  # noqa: E402

HEADERS = ["Zeitraum", "Std.", "Thema"]
ROWS = [["7. 9. – 18. 9.", "8", "Brüche ⟦3/4⟧"], ["21. 9. – 2. 10.", "8", ""]]


def source(fmt=None, **table):
    doc = {"title": "Jahresplanung", "audience": "teacher", "grade": "2. Klasse",
           "sections": [{"heading": "Übersicht", "blocks": [
               {"type": "table", "headers": HEADERS, "rows": ROWS, **table}]}]}
    return {**doc, **({"format": fmt} if fmt else {})}


def docx(tmp_path, data):
    path = tmp_path / "x.docx"
    D.render(data, str(path))
    return Document(str(path))


def widths(table):
    grid = [int(g.get(qn("w:w"))) for g in table._tbl.tblGrid.findall(qn("w:gridCol"))]
    rows = [[int(tc.tcPr.find(qn("w:tcW")).get(qn("w:w"))) for tc in tr.tc_lst]
            for tr in table._tbl.tr_lst]
    return grid, rows


def test_landscape_page_and_full_width_table(tmp_path):
    doc = docx(tmp_path, source("quer", breiten=[3, 1, 4]))
    s = doc.sections[0]
    assert (round(s.page_width.mm), round(s.page_height.mm)) == (297, 210)
    assert s.orientation == WD_ORIENT.LANDSCAPE
    grid, _ = widths(doc.tables[0])
    assert abs(sum(grid) - (s.page_width - s.left_margin - s.right_margin) / 635) <= 3


@pytest.mark.parametrize("fmt", [None, "hoch", 5, ["quer"]])
def test_everything_else_is_portrait(tmp_path, fmt):
    s = docx(tmp_path, source(fmt)).sections[0]
    assert (round(s.page_width.mm), round(s.page_height.mm)) == (210, 297)
    assert "landscape" not in H.render(source(fmt))


def test_widths_are_set_in_grid_and_cells_with_fixed_layout(tmp_path):
    table = docx(tmp_path, source(breiten=[3, 1, 4])).tables[0]
    grid, rows = widths(table)
    assert all(r == grid for r in rows)
    assert [round(8 * w / sum(grid), 2) for w in grid] == [3, 1, 4]
    pr = table._tbl.tblPr
    assert pr.find(qn("w:tblLayout")).get(qn("w:type")) == "fixed"
    assert int(pr.find(qn("w:tblW")).get(qn("w:w"))) == sum(grid)


@pytest.mark.parametrize("bad", [[1, 2], [1, 2, 3, 4], [1, 0, 2], [1, -1, 2], [1, "2", 3], "3,1,4",
                                 [1, True, 2], [1, float("nan"), 2], [1, float("inf"), 2]])
def test_wrong_widths_give_equal_columns_and_a_warning(tmp_path, capsys, bad):
    grid, _ = widths(docx(tmp_path, source(breiten=bad)).tables[0])
    assert max(grid) - min(grid) <= 2
    assert "`breiten` needs 3 positive numbers" in capsys.readouterr().err
    assert H.render(source(breiten=bad)).count("width:33.333%") == 3


def test_header_repeats_and_rows_stay_whole(tmp_path):
    table = docx(tmp_path, source("quer", breiten=[3, 1, 4], kompakt=True)).tables[0]
    trs = table._tbl.tr_lst
    assert trs[0].trPr.find(qn("w:tblHeader")) is not None
    assert all(tr.trPr.find(qn("w:cantSplit")) is not None for tr in trs)
    html = H.render(source("quer", breiten=[3, 1, 4], kompakt=True))
    assert "<thead><tr><th>Zeitraum" in html and "</thead><tbody>" in html


def test_compact_text_is_small_and_empty_cells_take_no_room(tmp_path):
    table = docx(tmp_path, source(kompakt=True)).tables[0]
    sizes = {r.font.size.pt for row in table.rows for c in row.cells
             for p in c.paragraphs for r in p.runs}
    assert sizes == {8.5}
    assert {s.get(qn("w:val")) for m in table._tbl.iter(f"{{{D._M_NS}}}r")
            for s in m.iter(qn("w:sz"))} == {"17"}
    assert all(row.height is None for row in table.rows)
    assert "height:" not in H.render(source(kompakt=True)).split("<tbody>")[1]
    assert docx(tmp_path, source(kompakt=True, row_height_pt=50)).tables[0].rows[2].height.pt == 50


def test_other_documents_keep_their_stylesheet():
    html = H.render(source())
    for new in ("Querformat", "Spaltenbreiten", "<thead", "<colgroup"):
        assert new not in html


def test_format_is_set_per_document(tmp_path):
    spec = importlib.util.spec_from_file_location("rd_quer", SCRIPTS / "render_documents.py")
    rd = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(rd)
    src = {"documents": [source("quer"), source()]}
    found = []
    for i, d in enumerate(src["documents"]):
        path = tmp_path / f"{i}.docx"
        D.render(rd.build_doc(src, d), str(path))
        found.append('w:orient="landscape"' in
                     zipfile.ZipFile(path).read("word/document.xml").decode())
    assert found == [True, False]


# --- lists in cells, heading rows, page numbers -------------------------------

LISTS = [["**Zahlen**"], ["7. 9.", ["Teiler", "Brüche ⟦3/4⟧"], "x"], ["**Figuren**"], ["9. 11.", "4", []]]


def texts(tr):
    return ["".join(t.text or "" for t in p.iter(qn("w:t"))) for p in tr.iter(qn("w:p"))]


def kept(tr):
    return all(p.pPr is not None and p.pPr.find(qn("w:keepNext")) is not None
               for p in tr.iter(qn("w:p")))


def test_list_cells_are_word_bullets(tmp_path):
    cell = docx(tmp_path, source(rows=LISTS, kompakt=True, zwischenzeilen=[0, 2])).tables[0].rows[2].cells[1]
    assert [p.style.name for p in cell.paragraphs] == ["List Bullet"] * 2
    assert cell.paragraphs[0].text == "Teiler" and "•" not in "".join(texts(cell._tc))
    html = H.render(source(rows=LISTS, kompakt=True, zwischenzeilen=[0, 2]))
    assert "<ul class=\"zelle\"><li>Teiler</li><li>Brüche" in html and "<td></td>" in html


def test_heading_rows_span_the_table_and_stay_with_the_next_row(tmp_path):
    for extra in ({}, {"breiten": [3, 1, 4], "kompakt": True}):
        data = source(rows=LISTS, zwischenzeilen=[0, 2], **extra)
        table = docx(tmp_path, data).tables[0]
        trs = table._tbl.tr_lst
        grid, rows = widths(table)
        for i in (1, 3):
            assert len(trs[i].tc_lst) == 1 and trs[i].tc_lst[0].tcPr.gridSpan.val == 3
            assert rows[i] == [sum(grid)] and kept(trs[i])
        assert kept(trs[0]) and not kept(trs[2]) and not kept(trs[4])
        assert H.render(data).count('<tr class="zwischen"><td colspan="3"><strong>') == 2 or \
            H.render(data).count('<tr class="zwischen"><td colspan="3"><b>') == 2


@pytest.mark.parametrize("bad", [[9], ["a"], 7, [True], [[1]]])
def test_wrong_heading_rows_are_ignored_with_a_warning(tmp_path, capsys, bad):
    table = docx(tmp_path, source(zwischenzeilen=bad)).tables[0]
    assert all(len(tr.tc_lst) == 3 for tr in table._tbl.tr_lst)
    assert "`zwischenzeilen`" in capsys.readouterr().err


def test_text_lost_in_a_heading_row_is_reported(tmp_path, capsys):
    docx(tmp_path, source(zwischenzeilen=[0]))
    assert "only its first cell is printed" in capsys.readouterr().err


def test_heading_keeps_the_header_and_two_rows(tmp_path):
    trs = docx(tmp_path, source(breiten=[3, 1, 4])).tables[0]._tbl.tr_lst
    assert [kept(tr) for tr in trs] == [True, True, False]


def test_landscape_pages_are_numbered_and_the_file_has_its_title(tmp_path):
    doc = docx(tmp_path, source("quer"))
    footer = doc.sections[0].footer._element
    assert [f.get(qn("w:instr")) for f in footer.iter(qn("w:fldSimple"))] == ["PAGE", "NUMPAGES"]
    assert doc.core_properties.title == "Jahresplanung" and doc.core_properties.author == ""
    assert "KI-generierter Entwurf" in doc.paragraphs[-1].text
    assert "counter(pages)" in H.render(source("quer"))
    assert docx(tmp_path, source()).sections[0].footer.is_linked_to_previous


def test_line_below_a_table(tmp_path):
    doc = docx(tmp_path, source(unterzeile="Quelle: RIS"))
    line = next(p for p in doc.paragraphs if p.text == "Quelle: RIS")
    assert line.runs[0].font.size.pt == 8
    assert '<p class="unterzeile">Quelle: RIS</p>' in H.render(source(unterzeile="Quelle: RIS"))


def test_landscape_text_is_proofed_as_austrian_german(tmp_path):
    def languages(doc):
        return {e.get(qn("w:val")) for e in doc.styles.element.iter(qn("w:lang"))}
    assert languages(docx(tmp_path, source("quer"))) == {"de-AT"}
    assert languages(docx(tmp_path, source())) == {"en-US"}


def test_introduction_stays_with_its_table_on_landscape_pages(tmp_path):
    data = source("quer")
    section = next(s for s in data["sections"] if any(b["type"] == "table" for b in s["blocks"]))
    section["blocks"].insert(0, {"type": "paragraph", "text": "Einleitung"})
    intro = next(p for p in docx(tmp_path, data).paragraphs if p.text == "Einleitung")
    assert intro.paragraph_format.keep_with_next
