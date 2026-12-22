"""Answer sheet: `loesung` expansion, keeping solutions off student pages, school year."""
from __future__ import annotations

import json
import subprocess
import sys
import zipfile
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = REPO_ROOT / "plugin" / "skills" / "at-unterrichtsplanung" / "scripts"
sys.path.insert(0, str(SCRIPTS))

import lesson_common  # noqa: E402
from render_documents import build_doc  # noqa: E402
from render_lesson_html import render as render_html  # noqa: E402

SHARED = {
    "p1": {"student": "**Pizza.** Vergleiche ⟦5/8⟧ und ⟦3/4⟧.", "teacher": "Hinweis.",
           "loesung": {"ergebnis": "GEHEIM-ERGEBNIS", "rechenweg": ["GEHEIM-WEG"],
                       "erwartung": "GEHEIM-ERWARTUNG",
                       "typische_fehler": [{"antwort": "GEHEIM-FALSCH", "deutet_auf": "GEHEIM-X"}],
                       "visual": {"type": "bruchstreifen", "beschreibung": "GEHEIM-BILD",
                                  "streifen": [{"teile": 4, "gefaerbt": 3}]},
                       "pruefung": ["NIE-GEDRUCKT"]}},
    # Shapes that would otherwise be printed as raw values.
    "nur": {"loesung": {"ergebnis": "GEHEIM-NUR"}},
    "block": {"type": "paragraph", "text": "Frage", "loesung": {"ergebnis": "GEHEIM-BLOCK"}},
}
BLOCKS = [{"type": "from_shared", "key": k} for k in SHARED] + [
    {"type": "loesung", "key": "p1", "label": "1"},
    {"type": "columns", "left": [{"type": "loesung", "key": "p1"}], "right": []},
    {"type": "group", "blocks": [{"type": "loesung", "key": "p1"}]},
    {"type": "niveau_spalte",
     "niveaus": [{"label": "auf", "blocks": [{"type": "loesung", "key": "p1"}]}]},
]


def document(audience, blocks=BLOCKS):
    doc = {"title": "T", "shared": SHARED, "sections": [{"heading": "H", "blocks": blocks}]}
    if audience:
        doc["audience"] = audience
    return doc


def docx_xml(tmp_path, data):
    pytest.importorskip("docx")
    from render_lesson_docx import render
    path = tmp_path / "x.docx"
    render(data, str(path))
    with zipfile.ZipFile(path) as z:
        return z.read("word/document.xml").decode("utf-8")


@pytest.mark.parametrize("audience", ["student", None])
def test_no_solution_outside_a_teacher_document(audience, tmp_path):
    for output in (render_html(document(audience)), docx_xml(tmp_path, document(audience))):
        if audience == "student":
            assert "GEHEIM" not in output
        else:  # an undeclared audience still never expands `loesung` blocks
            assert "GEHEIM-ERGEBNIS" not in output and "GEHEIM-BILD" not in output
        assert "NIE-GEDRUCKT" not in output


def test_from_shared_never_emits_the_solution_even_for_teachers():
    html = render_html(document("teacher", BLOCKS[:3]))
    assert "GEHEIM" not in html and "loesung" not in html


def test_teacher_sheet_has_every_part_in_both_formats(tmp_path):
    data = document("teacher", [{"type": "loesung", "key": "p1", "label": "1"}])
    for output in (render_html(data), docx_xml(tmp_path, data)):
        order = [output.index(s) for s in (
            "Pizza.", "GEHEIM-ERGEBNIS", "GEHEIM-WEG", "GEHEIM-BILD", "GEHEIM-ERWARTUNG",
            "GEHEIM-FALSCH", "GEHEIM-X")]
        assert order == sorted(order)
        assert "NIE-GEDRUCKT" not in output


def test_missing_solution_is_visible_to_the_teacher():
    html = render_html(document("teacher", [{"type": "loesung", "key": "weg", "label": "9"}]))
    assert "[Lösung fehlt: weg]" in html


def test_prompt_figure_and_writing_space_are_one_group():
    blocks = [{"type": "paragraph", "text": "Färbe."},
              {"type": "bruchstreifen", "streifen": [{"teile": 2}]},
              {"type": "answer_box", "lineatur": "karo"},
              {"type": "paragraph", "text": "Danach."}]
    out = lesson_common.expand_document(document("student", blocks))["sections"][0]["blocks"]
    assert [b["type"] for b in out] == ["group", "paragraph"]
    assert [b["type"] for b in out[0]["blocks"]] == ["paragraph", "bruchstreifen", "answer_box"]


def test_task_number_is_not_swallowed_by_a_figure():
    shared = {"s": {"type": "bruchstreifen", "label": "Streifen", "streifen": [{"teile": 2}]}}
    out = lesson_common.expand_from_shared("s", shared, "student", {"label": "3"})
    assert out[0] == {"type": "labeled", "label": "3", "text": ""}
    assert out[1]["label"] == "Streifen"


SEK1 = "AT.LP23.SEK1.M.ZAHLEN.K2.01"
PRIM = "AT.LP23.PRIM.M.ZAHLEN.SCH2.01"


@pytest.mark.parametrize("grade,competence,year", [
    ("2. Klasse", SEK1, 6), ("K2", SEK1, 6), ("Klasse 4", SEK1, 8),
    ("2. Klasse", PRIM, 2), ("2. Schulstufe", PRIM, 2), ("6. Schulstufe", SEK1, 6),
    ("K2", "", 2), ("K", "", 0), ("SCH3", PRIM, 3),
])
def test_school_year(grade, competence, year):
    data = {"shared": {"grade": grade},
            "sections": [{"blocks": [{"type": "kompetenzbezug", "kompetenz_id": competence}]}]}
    assert lesson_common.grade_number(data) == year


def test_competence_ids_of_other_documents_reach_a_worksheet():
    sheet = {"eyebrow": "2. Klasse Mathematik", "sections": []}
    source = {"documents": [{"sections": [{"blocks": [{"kompetenz_id": SEK1}]}]}, sheet]}
    assert lesson_common.grade_number(build_doc(source, sheet)) == 6
    assert "_sek1" not in build_doc({"documents": [sheet]}, sheet)


@pytest.mark.parametrize("blocks,marker", [
    ([{"type": "bruchstreifen", "streifen": [{"teile": 99}]}], "[Abbildung fehlerhaft"),
    ([{"type": "loesung", "key": "weg"}], "[Lösung fehlt: weg]"),
    ([{"type": "paragraph", "text": "⟦ABB:x.png⟧",
       "abbildungen": [{"token": "⟦ABB:x.png⟧", "datei": "x.png", "pfad": "nirgends/x.png"}]}],
     "[Abbildung fehlt: x.png]"),
    ([{"type": "paragraph", "text": "Alles gut."}], None),
])
def test_render_documents_fails_loudly_on_visible_markers(blocks, marker, tmp_path):
    source = tmp_path / "s.json"
    source.write_text(json.dumps({"documents": [
        {"id": "blatt", "audience": "teacher", "sections": [{"blocks": blocks}]}]}),
        encoding="utf-8")
    result = subprocess.run(
        [sys.executable, str(SCRIPTS / "render_documents.py"), str(source), "--format", "html",
         "--outdir", str(tmp_path)], capture_output=True, text=True, encoding="utf-8")
    assert (tmp_path / "blatt.html").exists()
    if marker:
        assert result.returncode == 1
        assert result.stderr.count("error: blatt: ") == 1 and marker in result.stderr
    else:
        assert result.returncode == 0 and not result.stderr


def test_unknown_solution_visual_is_never_dropped_silently():
    import lesson_common as lc
    shared = {"a": {"student": "?", "loesung": {"ergebnis": "1", "visual": {"type": "tortendiagramm"}}}}
    text = str(lc.expand_loesung({"type": "loesung", "key": "a", "label": "1"}, shared))
    assert "[Abbildung fehlerhaft" in text


def test_teacher_view_shows_the_stimulus_after_the_numbered_task():
    import lesson_common as lc
    shared = {"a": {"student": "Frage", "teacher": "Hinweis", "stimulus": {"type": "number_line"}}}
    blocks = lc.expand_from_shared("a", shared, "teacher", {"label": "1"})
    assert blocks[0]["label"] == "1" and blocks[-1]["type"] == "number_line"
