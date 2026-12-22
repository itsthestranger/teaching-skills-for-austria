"""Worksheets: age-appropriate type, one-line AI rule, short footer, reading texts."""
from __future__ import annotations

import sys
import zipfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "plugin/skills/at-unterrichtsplanung/scripts"))
sys.path.insert(0, str(ROOT / "plugin/scripts"))
import lesson_common as LC  # noqa: E402
import pruefe_aufgaben as P  # noqa: E402
import render_lesson_html as H  # noqa: E402

ABS = ["Der Igel frisst im Herbst.", "Im Winter schläft er."]
TEXT = {"type": "lesetext", "titel": "Der Igel", "absaetze": ABS}


def _doc(*blocks, audience="student", grade="2. Schulstufe", **extra):
    return {"audience": audience, "title": "T", "shared": {"grade": grade, "subject": "Deutsch"},
            "sections": [{"heading": "S", "blocks": list(blocks)}], **extra}


def _docx(data, tmp_path):
    pytest.importorskip("docx")
    import render_lesson_docx as D
    from docx import Document
    out = tmp_path / "x.docx"
    D.render(data, str(out))
    return Document(str(out)), out


def test_worksheet_footer_labels_ai_without_the_legal_notice(tmp_path):
    html = H.render(_doc())
    assert LC.STUDENT_FOOTER_NOTE in html and "Bundesgesetzblatt" not in html
    doc, _ = _docx(_doc(), tmp_path)
    footer = doc.sections[0].footer.paragraphs[0]
    assert footer.text.startswith(LC.STUDENT_FOOTER_NOTE) and "PAGE" in footer._p.xml
    assert LC.STUDENT_FOOTER_NOTE not in [p.text for p in doc.paragraphs]


@pytest.mark.parametrize("block", [
    {"type": "kompetenzbezug", "text": "x"},
    {"type": "group", "blocks": [{"type": "herkunftsblock", "amtlich": True, "blocks": []}]},
])
def test_worksheet_quoting_official_text_keeps_the_legal_notice(block):
    assert LC.DEFAULT_FOOTER_NOTE in H.render(_doc(block))


def test_only_an_explicit_student_document_gets_the_short_footer():
    assert LC.DEFAULT_FOOTER_NOTE in H.render(_doc(audience="teacher"))
    assert LC.DEFAULT_FOOTER_NOTE in H.render(_doc(audience="Student?"))


def test_ki_rule_is_one_line_for_pupils_and_never_hides_a_condition():
    nein = {"type": "ki_einsatz", "regel": "nicht", "hinweis": "Grundkompetenz."}
    html = H.render(_doc(nein))
    assert "Arbeite hier ohne KI." in html
    assert "Grundkompetenz." not in html and LC.KI_ICON not in html
    assert "Grundkompetenz." in H.render(_doc(nein, audience="teacher"))
    ja = {"type": "ki_einsatz", "regel": "unterstuetzend", "hinweis": "Nur die Schul-App."}
    assert "Nur die Schul-App." in H.render(_doc(ja))
    assert LC.KI_DOKUMENTIEREN_SCHUELER in H.render(_doc(ja))
    assert "Arbeite hier ohne KI." in H.render(_doc({"type": "ki_einsatz", "regel": "?"}))


@pytest.mark.parametrize("grade,size", [("2. Schulstufe", 14), ("4. Schulstufe", 13),
                                        ("6. Schulstufe", 11)])
def test_type_size_follows_the_school_year(grade, size):
    assert f"--body-size:{size:.1f}pt" in H.render(_doc(grade=grade))
    assert "--body-size:10.5pt" in H.render(_doc(grade=grade, audience="teacher"))
    assert "--body-size:12.0pt" in H.render(_doc(grade=grade, theme={"body_size": 12}))


def test_lesetext_same_content_in_both_formats(tmp_path):
    data = _doc({**TEXT, "rand": True, "quelle": "Text der Lehrkraft"})
    html = H.render(data)
    doc, _ = _docx(data, tmp_path)
    rows = [[c.text for c in r.cells] for r in doc.tables[0].rows]
    assert rows == [["1", ABS[0], "Notizen"], ["2", ABS[1], ""]]
    for s in (*ABS, "Notizen", "Quelle: Text der Lehrkraft", "font-size:16pt"):
        assert s in html
    assert "Wörter" not in html


def test_lesetext_in_the_plan_shows_length_and_fact_check_reminder():
    html = H.render(_doc(TEXT, audience="teacher"))
    assert "9 Wörter" in html and "Sachangaben vor dem Einsatz prüfen" in html
    assert "Quelle: Buch" in H.render(_doc({**TEXT, "quelle": "Buch"}, audience="teacher"))


def test_empty_lesetext_is_visible_and_fails_the_render(tmp_path):
    import render_documents as R
    path = tmp_path / "x.html"
    path.write_text(H.render(_doc({"type": "lesetext"})), encoding="utf-8")
    assert R.find_markers(path) == [LC.LESETEXT_MARKER]


@pytest.mark.parametrize("lineatur,erwartet", [
    ("linien", 5 * 24.0), ("karo", 25 * 72 / 25.4)])
def test_zeilen_sets_the_writing_space(lineatur, erwartet):
    theme = LC.Theme({})
    theme.answer_gap = 24.0
    blk = {"type": "answer_box", "zeilen": 5, "lineatur": lineatur}
    assert LC.workspace_height(blk, theme) == pytest.approx(erwartet)
    assert LC.workspace_height({**blk, "zeilen": 0}, theme) == theme.answer_height


def test_zeilen_draws_exactly_that_many_handwriting_lines():
    from visuals import lineatur_drawing
    theme = LC.Theme({})
    for year in (1, 2):
        theme.school_year = year
        h = LC.workspace_height({"zeilen": 6, "lineatur": "volksschule"}, theme)
        bands = [p for p in lineatur_drawing("volksschule", 400, h, year).items if p[0] == "rect"]
        assert len(bands) == 6


def _checker(text, aufgabe):
    return [v.regel for v in P.pruefe_daten({
        "shared": {"t": text, "a": {"student": aufgabe, "loesung": {"erwartung": "x"}}},
        "documents": [
            {"id": "blatt", "audience": "student", "sections": [{"heading": "S", "blocks": [
                {"type": "from_shared", "key": "t"}, {"type": "from_shared", "key": "a"},
                {"type": "answer_box"}]}]},
            {"id": "loesungen", "audience": "teacher", "sections": [{"heading": "L", "blocks": [
                {"type": "loesung", "key": "a"}]}]}]})]


@pytest.mark.parametrize("text,aufgabe,fehler", [
    (TEXT, "Lies Absatz 1 bis 2.", False),
    (TEXT, "Lies Absatz 1 bis 3.", True),
    ({**TEXT, "nummerieren": False}, "Lies Absatz 2.", True),
    ({"type": "lesetext", "absaetze": []}, "Lies.", True),
    ({"type": "paragraph", "text": "x"}, "Lies Absatz 7 im Buch.", False),
])
def test_checker_reading_text(text, aufgabe, fehler):
    assert _checker(text, aufgabe) == ([P.REGEL_LESETEXT] if fehler else [])


def test_blind_sheet_contains_the_numbered_text():
    sheet = P.aufgabenblatt({"shared": {"t": TEXT}, "documents": [
        {"id": "b", "audience": "student", "sections": [
            {"heading": "S", "blocks": [{"type": "from_shared", "key": "t"}]}]}]})
    assert "Der Igel\n(1) " + ABS[0] in sheet


def test_ruled_lines_stay_on_one_page(tmp_path):
    doc, _ = _docx(_doc({"type": "answer_box", "zeilen": 10, "lineatur": "linien"}), tmp_path)
    rows = doc.tables[0].rows
    assert len(rows) == 10
    assert [bool(r.cells[0].paragraphs[0].paragraph_format.keep_with_next) for r in rows] \
        == [True] * 9 + [False]


def test_grouped_table_stays_together_and_checklist_has_one_marker(tmp_path):
    table = {"type": "table", "headers": ["Wort", "Bedeutung"], "rows": [["a", "b"], ["c", "d"]]}
    doc, _ = _docx(_doc({"type": "group", "blocks": [{"type": "h3", "text": "Wörter"}, table]},
                        {"type": "checklist", "items": ["Punkt gesetzt?"]}), tmp_path)
    keep = [bool(r.cells[0].paragraphs[0].paragraph_format.keep_with_next)
            for r in doc.tables[0].rows]
    assert keep == [True, True, False]
    box = next(p for p in doc.paragraphs if "Punkt gesetzt?" in p.text)
    assert box.text.startswith("☐") and box.style.name == "Normal"
